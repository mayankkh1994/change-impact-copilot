"""Runs imports, checks and AI calls in the background, one after the other in each queue.

The threads are daemon threads, because Python waits at exit for all others, and an AI call can
take minutes.
"""

import logging
import queue
import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal

logger = logging.getLogger(__name__)

JobKind = Literal["import", "check", "reading", "paragraph"]


def new_reference() -> str:
    """Return an address part that nobody can guess. It has nothing from the data."""
    return secrets.token_urlsafe(24)  # 192 bits


@dataclass(eq=False)
class Job[Outcome]:
    kind: JobKind
    import_number: int | None = None
    """The import that the job uses, if it is known yet."""
    reference: str = field(default_factory=new_reference)
    submitted_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    started: bool = False
    may_be_sent: bool = False
    """Whether data may have been sent to the AI service."""
    outcome: Outcome | None = None
    """What happened, or None while the job waits or runs."""

    @property
    def uses_ai(self) -> bool:
        return self.kind in ("reading", "paragraph")


class JobQueue[Outcome]:
    """One thread that runs jobs in the order in which they were added."""

    def __init__(
        self, name: str, max_waiting: int, explain_failure: Callable[[Job, Exception], Outcome]
    ) -> None:
        """`explain_failure` makes the outcome of a job that raised an exception."""
        self._name = name
        self._max_unfinished = 1 + max_waiting
        self._explain_failure = explain_failure
        self._waiting: queue.SimpleQueue[tuple[Job, Callable[[Job], Outcome]]] = queue.SimpleQueue()
        self._lock = threading.Lock()
        self._unfinished = 0
        self._thread: threading.Thread | None = None

    def submit(self, job: Job[Outcome], work: Callable[[Job[Outcome]], Outcome]) -> bool:
        """Add the job, or return False if too many are waiting."""
        with self._lock:
            if self._unfinished >= self._max_unfinished:
                return False
            self._unfinished += 1
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, name=self._name, daemon=True)
                self._thread.start()
        self._waiting.put((job, work))
        return True

    @property
    def is_busy(self) -> bool:
        return self._unfinished > 0

    def _run(self) -> None:
        while True:
            job, work = self._waiting.get()
            job.started = True
            start = time.monotonic()
            try:
                outcome = work(job)
            except Exception as error:  # one failed job must not stop the others
                outcome = self._explain_failure(job, error)
            seconds = time.monotonic() - start
            logger.info("Job %s: %s in %.1f s", job.kind, type(outcome).__name__, seconds)
            with self._lock:  # first, so that whoever sees the outcome can start the next job
                self._unfinished -= 1
            job.outcome = outcome
            del job, work, outcome  # they can be large, and the next job can be hours away
