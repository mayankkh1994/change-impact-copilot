"""Everything the running server remembers, and the work it does in the background.

All of it is in memory, except for uploaded files, which are in a private temporary folder until
their import ends. Nothing here knows about HTTP or HTML.
"""

import logging
import shutil
import tempfile
import threading
import time
from collections.abc import Callable, Sequence
from contextlib import suppress
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path

from change_impact.api_key import ApiKeyError
from change_impact.assessment import Assessment, assess_impact, assess_reading
from change_impact.impact import AffectedPart, Change, ChangeError, find_impact
from change_impact.importer import ImportResult, import_files
from change_impact.model_client import ModelClient, Usage
from change_impact.request_reader import read_request
from change_impact.storage import (
    DatabaseLockedError,
    Document,
    ImportData,
    ImportId,
    ImportSummary,
    StorageError,
    list_imports,
    read_current_import,
)
from change_impact.summary_writer import add_ai_summary, list_facts
from change_impact.web.jobs import Job, JobQueue, new_reference
from change_impact.web.lists import EntryList, list_documents, list_parts

logger = logging.getLogger(__name__)

MAX_RESULTS = 10
MAX_WAITING_JOBS = 5
MAX_REMEMBERED = 50
"""How many finished jobs, and how many texts that were not sent, are remembered."""
MAX_SHOWN_PROBLEMS = 100
PAGE_LOCK_SECONDS = 10.0
"""How long a page waits for a locked database. The `import` command locks it for more than 4
seconds while it saves the largest files."""
_LOCK_TRY_SECONDS = 0.1
_LOCK_PAUSE_SECONDS = 0.02

NO_IMPORT = "There is no import yet. Import data first."
_SAVED_OR_NOT = "An import is saved completely or not at all: the start page shows what is in use."


def wait_for_imports(database: str, stopping: threading.Event) -> list[ImportSummary]:
    """Return all imports, newest first. If the database is locked, wait for it.

    The wait ends early when the server stops: Python waits at exit for the threads that make the
    pages, and SQLite cannot be interrupted. So this makes many short tries.
    """
    end = time.monotonic() + PAGE_LOCK_SECONDS
    while True:
        try:
            return list_imports(database, _LOCK_TRY_SECONDS)
        except DatabaseLockedError:
            if stopping.wait(_LOCK_PAUSE_SECONDS) or time.monotonic() > end:
                raise


@dataclass(frozen=True, slots=True)
class ChangeRow:
    """One row of the form for part numbers, exactly as it was entered."""

    kind: str = ""
    part: str = ""
    replacement: str = ""
    assembly: str = ""


@dataclass(eq=False)
class Result:
    """A finished assessment. Only the AI paragraph can still be added to it."""

    assessment: Assessment
    rows: tuple[ChangeRow, ...] | None
    """The form it was made from, or None for a written request."""
    import_id: ImportId
    """The import it was made with. Its number alone could be that of another database."""
    reference: str = field(default_factory=new_reference)
    finished_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    usage: Usage | None = None
    """What reading the request cost."""
    paragraph_problem: str | None = None
    """Why the last try for an AI paragraph gave none."""
    paragraph_usage: Usage | None = None
    parts: EntryList[AffectedPart] = field(init=False)
    documents: EntryList[Document] = field(init=False)

    def __post_init__(self) -> None:
        # Arranged once, in the background: sorting them for each page would be slow.
        impact = self.assessment.impact
        self.parts = list_parts(impact.affected_parts if impact else [])
        self.documents = list_documents(impact.affected_documents if impact else [])


@dataclass(eq=False)
class Preparation:
    """A text that is shown before it is sent. Only this object decides what is sent."""

    text: str
    import_id: ImportId
    """The import that was in use when it was prepared."""
    source_name: str = ""
    pasted: bool = False
    result: Result | None = None
    """The result to add a paragraph to, or None if the text is a change request."""
    replaced_import: int | None = None
    """The import that was in use when the same text was prepared before."""
    reference: str = field(default_factory=new_reference)
    job: Job | None = None
    """The one call for this text."""
    was_busy: bool = False
    """Whether it was not sent at the last try, because another AI call was running."""

    @property
    def import_number(self) -> int:
        return self.import_id.number


@dataclass(frozen=True, slots=True)
class ImportEnded:
    """What an import did. Long lists are cut, with their totals."""

    result: ImportResult
    error_count: int
    warning_count: int
    in_use: int | None
    """The current import after it."""


@dataclass(frozen=True, slots=True)
class ChangesRefused:
    rows: tuple[ChangeRow, ...]
    changes: tuple[Change, ...]
    """The changes as the engine numbers them, from 1."""
    errors: list[ChangeError]


@dataclass(frozen=True, slots=True)
class ResultReady:
    result: Result


@dataclass(frozen=True, slots=True)
class ImportChanged:
    """Nothing was sent, because a newer import is in use. The text is prepared again."""

    preparation: Preparation


@dataclass(frozen=True, slots=True)
class Failed:
    """`message` is safe to display."""

    message: str
    status: int
    usage: Usage | None = None
    preparation: Preparation | None = None
    """The text that can be prepared again."""


Outcome = ImportEnded | ChangesRefused | ResultReady | ImportChanged | Failed


class Workspace:
    def __init__(
        self,
        database: str,
        find_key: Callable[[], str],
        make_client: Callable[[str], ModelClient],
    ) -> None:
        self._database = database
        self.find_key = find_key
        self._make_client = make_client
        self.upload_folder = Path(tempfile.mkdtemp(prefix="change-impact-"))

        self._stopping = threading.Event()
        self._lock = threading.Lock()  # for the fields below; held only for moments
        self._jobs: dict[str, Job[Outcome]] = {}
        self._results: dict[str, Result] = {}
        self._preparations: dict[str, Preparation] = {}
        self._import_before: ImportSummary | None = None
        self._saving = False

        self._reading_or_saving = threading.Lock()  # an import locks the database for a long time
        self._local_queue = JobQueue("local jobs", MAX_WAITING_JOBS, self._explain_failure)
        self._ai_queue = JobQueue("AI calls", 0, self._explain_failure)

    def stop_waiting(self) -> None:
        """Let no page wait for a locked database any more, because the server stops."""
        self._stopping.set()

    def close(self) -> Path | None:
        """Remove the temporary folder. Return it if that is not possible."""
        self.stop_waiting()
        shutil.rmtree(self.upload_folder, ignore_errors=True)
        return self.upload_folder if self.upload_folder.exists() else None

    # What is there

    def current_import(self) -> ImportSummary | None:
        """Return the import in use. Raise StorageError if the database cannot be used."""
        with self._lock:
            if self._saving:  # reading would wait for the import
                return self._import_before
        return next(iter(wait_for_imports(self._database, self._stopping)), None)

    def has_key(self) -> bool:
        try:
            return bool(self.find_key())
        except ApiKeyError:
            return False

    def find_job(self, reference: str) -> Job[Outcome] | None:
        return self._jobs.get(reference)

    def find_result(self, reference: str) -> Result | None:
        return self._results.get(reference)

    def find_preparation(self, reference: str) -> Preparation | None:
        return self._preparations.get(reference)

    def list_running_jobs(self) -> list[Job[Outcome]]:
        """Return the jobs that wait or run, newest first."""
        with self._lock:
            return [job for job in reversed(self._jobs.values()) if job.outcome is None]

    def list_results(self) -> list[Result]:
        """Return the kept results, newest first."""
        with self._lock:
            return list(reversed(self._results.values()))

    def ai_data_may_be_sent(self) -> bool:
        """Return whether an unfinished AI call may already have sent its data."""
        return any(job.may_be_sent for job in self.list_running_jobs())

    # Imports and checks

    def start_import(self, paths: Sequence[Path], names: Sequence[str]) -> Job[Outcome] | None:
        """Import uploaded files, and delete them afterwards. Return None if too many jobs wait."""

        def work(job: Job[Outcome]) -> Outcome:
            try:
                with self._reading_or_saving:
                    return self._import(paths, names)
            finally:
                delete_files(paths)

        job = self._start_local(Job("import"), work)
        if job is None:
            delete_files(paths)
        return job

    def _import(self, paths: Sequence[Path], names: Sequence[str]) -> Outcome:
        before = self.current_import()
        with self._lock:
            self._import_before, self._saving = before, True
        try:
            result = import_files(*paths, self._database, display_names=names)
        finally:
            with self._lock:
                self._saving = False
        in_use = result.number or (before and before.number)
        return ImportEnded(
            replace(
                result,
                errors=result.errors[:MAX_SHOWN_PROBLEMS],
                warnings=result.warnings[:MAX_SHOWN_PROBLEMS],
            ),
            error_count=len(result.errors),
            warning_count=len(result.warnings),
            in_use=in_use,
        )

    def start_check(
        self, rows: tuple[ChangeRow, ...], changes: Sequence[Change], import_number: int
    ) -> Job[Outcome] | None:
        """Find what the changes affect. Return None if too many jobs wait."""

        def work(job: Job[Outcome]) -> Outcome:
            data = self._read_data()
            job.import_number = data.number
            found = find_impact(data, changes)
            if found.impact is None:
                return ChangesRefused(rows, tuple(dict.fromkeys(changes)), found.errors)
            return self._keep(Result(assess_impact(found.impact), rows, data.id))

        return self._start_local(Job("check", import_number), work)

    def _start_local(
        self, job: Job[Outcome], work: Callable[[Job[Outcome]], Outcome]
    ) -> Job[Outcome] | None:
        with self._lock:
            if not self._local_queue.submit(job, work):
                return None
            self._remember(job)
        return job

    def _read_data(self) -> ImportData:
        data = read_current_import(self._database)
        if data is None:
            raise StorageError(NO_IMPORT)
        return data

    # AI calls

    def prepare_request(
        self,
        text: str,
        source_name: str,
        pasted: bool,
        import_id: ImportId,
        replaced_import: int | None = None,
    ) -> Preparation:
        """Store the text of a change request, to show it before it is sent."""
        return self._store(
            Preparation(text, import_id, source_name, pasted, replaced_import=replaced_import)
        )

    def prepare_paragraph(self, result: Result) -> Preparation:
        """Store the facts of a result, to show them before they are sent."""
        return self._store(
            Preparation(list_facts(result.assessment), result.import_id, result=result)
        )

    def prepare_again(self, preparation: Preparation, import_id: ImportId) -> Preparation:
        """Store the text of a request once more, for another call."""
        return self.prepare_request(
            preparation.text, preparation.source_name, preparation.pasted, import_id
        )

    def _store(self, preparation: Preparation) -> Preparation:
        with self._lock:
            self._preparations[preparation.reference] = preparation
            _forget_oldest(self._preparations, MAX_REMEMBERED)
        return preparation

    def discard(self, reference: str) -> Preparation | None:
        """Forget a text that was not sent, so that it cannot be sent any more."""
        with self._lock:
            preparation = self._preparations.get(reference)
            if preparation is not None and preparation.job is None:
                del self._preparations[reference]
            return preparation

    def send(self, reference: str) -> Job[Outcome] | None:
        """Start the one call for a prepared text, or return the call that was started before.

        Return None if nothing is sent: the text is unknown, or another AI call is running.
        """
        with self._lock:
            preparation = self._preparations.get(reference)
            if preparation is None:
                return None
            if preparation.job is None:
                is_request = preparation.result is None
                job = Job("reading" if is_request else "paragraph", preparation.import_number)
                work = self._read_request if is_request else self._add_paragraph
                started = self._ai_queue.submit(job, lambda job: work(job, preparation))
                preparation.was_busy = not started
                if not started:
                    return None
                preparation.job = job
                self._remember(job)
            return preparation.job

    def is_ai_busy(self) -> bool:
        return self._ai_queue.is_busy

    def _read_request(self, job: Job[Outcome], preparation: Preparation) -> Outcome:
        try:
            with self._reading_or_saving:
                data = self._read_data()
            if data.id != preparation.import_id:
                return ImportChanged(
                    self.prepare_request(
                        preparation.text,
                        preparation.source_name,
                        preparation.pasted,
                        data.id,
                        replaced_import=preparation.import_number,
                    )
                )
            client = self._make_client(self.find_key())
        except (StorageError, ApiKeyError) as error:
            return Failed(f"{error} Nothing was sent.", 503, preparation=preparation)
        job.may_be_sent = True
        try:
            found = read_request(preparation.text, data, client)
        except Exception as error:
            return replace(self._explain_failure(job, error), preparation=preparation)
        if found.reading is None:
            return Failed(found.error.message, 502, found.usage, preparation)
        assessment = assess_reading(found.reading, preparation.source_name, preparation.pasted)
        return self._keep(Result(assessment, None, data.id, usage=found.usage))

    def _add_paragraph(self, job: Job[Outcome], preparation: Preparation) -> Outcome:
        result = preparation.result
        if result.assessment.ai_summary is not None:  # prepared twice, and sent before
            return ResultReady(result)
        result.paragraph_problem = result.paragraph_usage = None
        try:
            with self._reading_or_saving:
                data = self._read_data()
            if data.id != preparation.import_id:
                reason = f"import {data.number} is now in use"
                if data.number == preparation.import_number:
                    reason = f"the database was replaced, and has another import {data.number}"
                result.paragraph_problem = f"Nothing was sent, because {reason}."
                return ResultReady(result)
            client = self._make_client(self.find_key())
        except (StorageError, ApiKeyError) as error:
            result.paragraph_problem = f"{error} Nothing was sent."
            return ResultReady(result)
        job.may_be_sent = True
        try:
            worded = add_ai_summary(result.assessment, data, client)
        except Exception as error:
            result.paragraph_problem = self._explain_failure(job, error).message
            return self._keep(result)
        result.assessment = worded.assessment
        result.paragraph_problem = worded.error
        result.paragraph_usage = worded.usage
        return self._keep(result)  # it can have been dropped during the call

    # What is remembered

    def _keep(self, result: Result) -> ResultReady:
        with self._lock:
            self._results[result.reference] = result
            while len(self._results) > MAX_RESULTS:
                del self._results[next(iter(self._results))]
        return ResultReady(result)

    def _remember(self, job: Job[Outcome]) -> None:
        self._jobs[job.reference] = job
        _forget_oldest(self._jobs, MAX_REMEMBERED)

    def _explain_failure(self, job: Job[Outcome], error: Exception) -> Failed:
        """Return the outcome of a job that raised an exception. Its message is never shown."""
        if isinstance(error, StorageError):
            return Failed(str(error), 503)
        logger.error("Job %s failed: %s", job.kind, type(error).__name__)
        message = f"There was an unexpected problem ({type(error).__name__})."
        if job.kind == "import":
            message += f" {_SAVED_OR_NOT}"
        elif job.uses_ai and job.may_be_sent:
            message += " The data may already have been sent to Anthropic and charged."
        else:
            message += " Nothing was sent."
        return Failed(message, 500)


def _forget_oldest(items: dict[str, Job[Outcome] | Preparation], limit: int) -> None:
    """Drop the oldest items above the limit, but none with a job that still runs."""
    for reference in list(items)[: max(0, len(items) - limit)]:
        item = items[reference]
        job = item if isinstance(item, Job) else item.job
        if job is None or job.outcome is not None:
            del items[reference]


def delete_files(paths: Sequence[Path]) -> None:
    for path in paths:
        with suppress(OSError):  # the folder is deleted when the server stops
            path.unlink(missing_ok=True)
