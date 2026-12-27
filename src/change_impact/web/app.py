"""The pages. Each address collects input, calls the workspace, and shows a page or redirects."""

import asyncio
from collections.abc import Callable
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.responses import FileResponse, HTMLResponse, RedirectResponse, Response

from change_impact.api_key import ApiKeyError, find_api_key
from change_impact.assessment_report import describe_assessment
from change_impact.impact import MAX_CHANGES
from change_impact.model_client import ModelClient
from change_impact.problems import escape_text
from change_impact.request_file import RequestFileError, check_request
from change_impact.storage import StorageError
from change_impact.web.forms import (
    ROW_FIELDS,
    FieldError,
    RefusedFormError,
    check_rows,
    clean_name,
    is_chosen,
    place_errors,
    read_form,
    read_rows,
    read_searched_number,
    row_field_names,
    save_upload,
)
from change_impact.web.jobs import Job
from change_impact.web.lists import cut_page, page_of
from change_impact.web.rendering import Renderer, list_notice, show_request_text
from change_impact.web.request_checks import (
    IMPORT_PATH,
    MAX_FORM_BYTES,
    STYLESHEET_PATH,
    UNEXPECTED,
    RequestChecks,
)
from change_impact.web.workspace import (
    MAX_RESULTS,
    MAX_WAITING_JOBS,
    NO_IMPORT,
    ChangeRow,
    ChangesRefused,
    Failed,
    ImportChanged,
    ImportEnded,
    Preparation,
    Result,
    ResultReady,
    Workspace,
    delete_files,
)

STYLESHEET = Path(__file__).parent / "static" / "style.css"
WAIT_SECONDS = 1.0
"""How long a form waits for its job, before the working page is shown."""
REFRESH_SECONDS = 3
VISIBLE_ROWS = 3

FILES = {"parts": "parts file", "bom": "BOM file", "documents": "documents file"}
PASTED = "pasted text"
_NO_PAGE = ("There is no page at this address.", "Check the address, or begin at the start page.")
_TOO_MANY_JOBS = (
    f"Nothing was started, because {MAX_WAITING_JOBS} other jobs are already waiting. Wait until "
    "one has finished, then try again."
)


class MissingPageError(HTTPException):
    """There is nothing at this address, or not any more. The texts are safe to display."""

    def __init__(self, message: str, advice: str) -> None:
        super().__init__(status_code=404, detail=message)
        self.advice = advice


def make_anthropic_client(key: str) -> ModelClient:
    # Imported here, because the SDK takes a second to load and most work does not need it.
    from change_impact.anthropic_client import AnthropicClient

    return AnthropicClient(key)


def create_app(
    database: str,
    port: int,
    find_key: Callable[[], str] = find_api_key,
    make_client: Callable[[str], ModelClient] = make_anthropic_client,
    banner: str | None = None,
) -> tuple[RequestChecks, Workspace]:
    """Return the app, and its workspace, which the caller must close at the end.

    `find_key` raises ApiKeyError if there is no key. `banner` is shown on every page.
    """
    workspace = Workspace(database, find_key, make_client)
    renderer = Renderer(banner)
    app = FastAPI(
        openapi_url=None,  # this also removes the documentation pages
        docs_url=None,
        redoc_url=None,
        redirect_slashes=False,
        telemetry={
            "tracing": False,
            "metrics": False,
            "logs": False,
            "operation_spans": False,
            "auto_configure": False,
        },
    )

    def error_page(status: int, message: str, advice: str, **more: object) -> bytes:
        context = {"usage": None, "again": None, **more}
        page = renderer.render(
            "error.html", status=status, message=message, advice=advice, **context
        )
        return page.encode()

    _add_error_pages(app, error_page)
    _add_pages(app, _Pages(workspace, renderer, error_page))
    return RequestChecks(app, port, error_page), workspace


def _add_error_pages(app: FastAPI, error_page: Callable[..., bytes]) -> None:
    def respond(status: int, message: str, advice: str) -> HTMLResponse:
        return HTMLResponse(error_page(status, message, advice), status)

    async def show_http_error(request: Request, error: HTTPException) -> HTMLResponse:
        if isinstance(error, MissingPageError):
            return respond(404, error.detail, error.advice)
        if error.status_code == 404:
            return respond(404, *_NO_PAGE)
        if error.status_code == 405:
            advice = "Go to the start page, and use the forms and links there."
            return respond(405, "This address cannot be opened in this way.", advice)
        refused = error if isinstance(error, RefusedFormError) else RefusedFormError()
        advice = "Nothing was changed or sent. Go to the start page and fill in the form again."
        return respond(error.status_code, refused.detail, advice)

    async def show_wrong_address(request: Request, error: RequestValidationError) -> HTMLResponse:
        return respond(404, *_NO_PAGE)

    async def show_storage_error(request: Request, error: StorageError) -> HTMLResponse:
        advice = "Correct the problem, then try again. The server is still running."
        return respond(503, str(error), advice)

    async def show_unexpected(request: Request, error: Exception) -> HTMLResponse:
        return respond(500, *UNEXPECTED)

    app.add_exception_handler(HTTPException, show_http_error)
    app.add_exception_handler(RequestValidationError, show_wrong_address)
    app.add_exception_handler(StorageError, show_storage_error)
    app.add_exception_handler(Exception, show_unexpected)


def _add_pages(app: FastAPI, pages: "_Pages") -> None:
    for path, name, page in (
        ("/", "start page", pages.show_start),
        (STYLESHEET_PATH, "stylesheet", pages.show_stylesheet),
        ("/jobs/{reference}", "job page", pages.show_job),
        ("/send/{reference}", "page before sending", pages.show_preparation),
        ("/results/{reference}", "result page", pages.show_result),
        ("/results/{reference}/edit", "form with changes", pages.edit_changes),
        ("/results/{reference}/parts", "list of parts", pages.show_parts),
        ("/results/{reference}/documents", "list of documents", pages.show_documents),
        (
            "/results/{reference}/documents/{position}",
            "list of parts of a document",
            pages.show_document_parts,
        ),
        ("/results/{reference}/download", "download", pages.download),
    ):
        app.add_api_route(path, page, methods=["GET"], name=name, response_model=None)
    for path, name, action in (
        (IMPORT_PATH, "import", pages.import_files),
        ("/changes", "check", pages.check_changes),
        ("/requests", "request", pages.prepare_request),
        ("/jobs/{reference}/again", "prepare again", pages.prepare_again),
        ("/send/{reference}", "send", pages.send),
        ("/send/{reference}/discard", "do not send", pages.discard),
        ("/results/{reference}/find", "find", pages.find),
        ("/results/{reference}/paragraph", "prepare paragraph", pages.prepare_paragraph),
    ):
        app.add_api_route(path, action, methods=["POST"], name=name, response_model=None)


class _Pages:
    """The functions without `async` run in a thread, so that slow ones do not stop the server."""

    def __init__(
        self, workspace: Workspace, renderer: Renderer, error_page: Callable[..., bytes]
    ) -> None:
        self._workspace = workspace
        self._renderer = renderer
        self._error_page = error_page

    def _show(self, template: str, status: int = 200, **context: object) -> HTMLResponse:
        return HTMLResponse(self._renderer.render(template, **context), status)

    # Start

    def show_start(self) -> Response:
        return self._start_page()

    def _start_page(
        self,
        status: int = 200,
        rows: tuple[ChangeRow, ...] = (),
        import_errors: list[FieldError] | None = None,
        change_errors: list[FieldError] | None = None,
        request_errors: list[FieldError] | None = None,
        pasted: str = "",
    ) -> Response:
        workspace = self._workspace
        try:
            workspace.find_key()
            key_problem = None
        except ApiKeyError as error:
            key_problem = str(error)
        errors = [*(import_errors or ()), *(change_errors or ()), *(request_errors or ())]
        rows = rows or (ChangeRow(),) * MAX_CHANGES
        messages: dict[str, list[str]] = {}
        for error in errors:
            messages.setdefault(error.field, []).append(error.message)
        return self._show(
            "start.html",
            status,
            current=workspace.current_import(),
            jobs=workspace.list_running_jobs(),
            results=workspace.list_results(),
            key_problem=key_problem,
            errors=errors,
            messages=messages,
            import_is_open=bool(import_errors),
            rows=rows,
            visible_rows=VISIBLE_ROWS,
            more_is_open=any(
                row != ChangeRow() or any(f"{name}-{number}" in messages for name in ROW_FIELDS)
                for number, row in enumerate(rows, start=1)
                if number > VISIBLE_ROWS
            ),
            pasted=pasted,
        )

    def show_stylesheet(self) -> Response:
        return FileResponse(STYLESHEET, media_type="text/css")

    # Import

    async def import_files(self, request: Request) -> Response:
        async with read_form(request, files=FILES) as form:
            errors = [
                FieldError(f"{name}-file", f"Choose the {label}.")
                for name, label in FILES.items()
                if not is_chosen(form[name])
            ]
            if errors:
                return await run_in_threadpool(self._start_page, 422, import_errors=errors)
            names = [clean_name(form[name].filename) for name in FILES]
            paths: list[Path] = []
            try:
                for name in FILES:
                    paths.append(
                        await run_in_threadpool(
                            save_upload, form[name], self._workspace.upload_folder
                        )
                    )
                    await form[name].close()  # so that no file is there twice
            except BaseException:
                delete_files(paths)
                raise
        job = self._workspace.start_import(paths, names)
        if job is None:
            errors = [FieldError("parts-file", _TOO_MANY_JOBS)]
            return await run_in_threadpool(self._start_page, 503, import_errors=errors)
        return await self._wait_for(job)

    # Changes by part numbers

    async def check_changes(self, request: Request) -> Response:
        async with read_form(request, fields=row_field_names()) as form:
            rows = read_rows(form)
        changes, errors = check_rows(rows)
        if errors:
            return await run_in_threadpool(self._start_page, 422, rows, change_errors=errors)
        current = await run_in_threadpool(self._workspace.current_import)
        if current is None:
            return await run_in_threadpool(self._start_page, 409, rows)
        job = self._workspace.start_check(rows, changes, current.number)
        if job is None:
            errors = [FieldError("kind-1", _TOO_MANY_JOBS)]
            return await run_in_threadpool(self._start_page, 503, rows, change_errors=errors)
        return await self._wait_for(job)

    def edit_changes(self, reference: str) -> Response:
        rows = self._get_result(reference).rows
        if rows is None:
            raise HTTPException(404)
        return self._start_page(rows=rows)

    # Jobs

    async def _wait_for(self, job: Job) -> Response:
        loop = asyncio.get_running_loop()
        end = loop.time() + WAIT_SECONDS
        while job.outcome is None and loop.time() < end:
            await asyncio.sleep(0.02)
        return self._go_to_job(job)

    @staticmethod
    def _go_to_job(job: Job) -> Response:
        match job.outcome:
            case ResultReady(result):
                return _redirect(f"/results/{result.reference}")
            case ImportChanged(preparation):
                return _redirect(f"/send/{preparation.reference}")
            case _:
                return _redirect(f"/jobs/{job.reference}")

    def show_job(self, reference: str) -> Response:
        job = self._get_job(reference)
        match job.outcome:
            case None:
                return self._show("working.html", job=job, refresh=REFRESH_SECONDS)
            case ResultReady() | ImportChanged():
                return self._go_to_job(job)
            case ChangesRefused() as refused:
                return self._start_page(422, refused.rows, change_errors=place_errors(refused))
            case ImportEnded() as ended:
                status = 422 if ended.error_count else 200
                return self._show("import.html", status, ended=ended, files=FILES)
            case Failed() as failed:
                advice = "Go to the start page to see what is there, and try again."
                if failed.preparation is not None:
                    advice = "Prepare the same text again, or go to the start page."
                page = self._error_page(
                    failed.status,
                    failed.message,
                    advice,
                    usage=failed.usage,
                    again=None if failed.preparation is None else job.reference,
                )
                return HTMLResponse(page, failed.status)

    def _get_job(self, reference: str) -> Job:
        job = self._workspace.find_job(reference)
        if job is None:
            raise MissingPageError(
                "This page has expired. Nothing was started or sent.",
                "Go to the start page, which lists what is running and the kept results.",
            )
        return job

    # Written requests, and everything that is sent

    async def prepare_request(self, request: Request) -> Response:
        async with read_form(request, fields=["text"], files=["file"]) as form:
            upload = form["file"]
            pasted = form["text"].replace("\r\n", "\n")
            has_file = is_chosen(upload)
            name = clean_name(upload.filename)
            content = await upload.read(MAX_FORM_BYTES)
        return await run_in_threadpool(
            self._prepare_request, pasted, name if has_file else None, content
        )

    def _prepare_request(self, pasted: str, file_name: str | None, content: bytes) -> Response:
        def refuse(field: str, message: str) -> Response:
            errors = [FieldError(field, message)]
            return self._start_page(422, request_errors=errors, pasted=pasted)

        if file_name is not None and pasted.strip():
            return refuse("request-file", "Choose a file or paste text, but not both.")
        if file_name is None and not pasted.strip():
            return refuse("request-file", "Choose a file, or paste the text of the request.")
        try:
            if file_name is None:
                text = check_request(pasted.encode(), "The pasted text")
            else:
                text = check_request(content, f"The change request {escape_text(file_name)}")
        except RequestFileError as error:
            return refuse("request-text" if file_name is None else "request-file", str(error))
        current = self._workspace.current_import()
        if current is None or not self._workspace.has_key():
            return self._start_page(409, pasted=pasted)  # which says what is missing
        return self._go_to_preparation(
            self._workspace.prepare_request(
                text, file_name or PASTED, file_name is None, current.number
            )
        )

    async def prepare_again(self, request: Request, reference: str) -> Response:
        async with read_form(request):
            pass
        outcome = self._get_job(reference).outcome
        if not isinstance(outcome, Failed) or outcome.preparation is None:
            raise HTTPException(404)
        current = await run_in_threadpool(self._workspace.current_import)
        if current is None:
            raise StorageError(NO_IMPORT)
        return self._go_to_preparation(
            self._workspace.prepare_again(outcome.preparation, current.number)
        )

    async def prepare_paragraph(self, request: Request, reference: str) -> Response:
        async with read_form(request):
            pass
        result = self._get_result(reference)
        if not await run_in_threadpool(self._can_add_paragraph, result):
            return _redirect(f"/results/{reference}")  # which says why
        return self._go_to_preparation(self._workspace.prepare_paragraph(result))

    def _can_add_paragraph(self, result: Result) -> bool:
        assessment = result.assessment
        current = self._workspace.current_import()
        return (
            assessment.complete
            and assessment.ai_summary is None
            and current is not None
            and current.number == assessment.import_number
            and self._workspace.has_key()
        )

    @staticmethod
    def _go_to_preparation(preparation: Preparation) -> Response:
        return _redirect(f"/send/{preparation.reference}")

    def show_preparation(self, reference: str) -> Response:
        preparation = self._get_preparation(reference)
        text, hidden = show_request_text(preparation.text)
        return self._show(
            "sending.html",
            preparation=preparation,
            text=text,
            hidden=hidden,
            notice=list(list_notice(preparation)),
        )

    async def send(self, request: Request, reference: str) -> Response:
        async with read_form(request):
            pass
        job = self._workspace.send(reference)
        if job is None:
            return self._go_to_preparation(self._get_preparation(reference))  # it says why
        return await self._wait_for(job)

    async def discard(self, request: Request, reference: str) -> Response:
        async with read_form(request):
            pass
        preparation = self._workspace.discard(reference)
        if preparation is not None and preparation.job is not None:
            return self._go_to_preparation(preparation)  # it says that the text was sent
        if preparation is not None and preparation.result is not None:
            return _redirect(f"/results/{preparation.result.reference}")
        return _redirect("/")

    def _get_preparation(self, reference: str) -> Preparation:
        preparation = self._workspace.find_preparation(reference)
        if preparation is None:
            raise MissingPageError(
                "Nothing was sent. This text is not kept any more: you chose not to send it, it "
                "is too old, or the server was started again.",
                "Go to the start page and start again.",
            )
        return preparation

    # Results

    def _get_result(self, reference: str) -> Result:
        result = self._workspace.find_result(reference)
        if result is None:
            raise MissingPageError(
                f"This result is not here. Only the {MAX_RESULTS} newest results are kept, until "
                "the server stops.",
                "Go to the start page to see the kept results, or to do the check again.",
            )
        return result

    def show_result(self, reference: str) -> Response:
        return self._result_page(self._get_result(reference))

    def _result_page(
        self, result: Result, searched: str = "", found: list[tuple[str, str]] | None = None
    ) -> Response:
        """`found` has the text and address of each place with the searched number, if any."""
        try:
            current, problem = self._workspace.current_import(), None
        except StorageError as error:  # the result itself does not need the database
            current, problem = None, str(error)
        assessment = result.assessment
        return self._show(
            "result.html",
            result=result,
            assessment=assessment,
            newer_import=current.number
            if current is not None and current.number != assessment.import_number
            else None,
            database_problem=problem,
            is_current=current is not None and current.number == assessment.import_number,
            has_key=self._workspace.has_key(),
            parts_page=result.parts.page(1),
            documents_page=result.documents.page(1),
            searched=searched,
            found=found,
        )

    def show_parts(self, reference: str, page: int = 1) -> Response:
        return self._list_page(self._get_result(reference), "parts", page)

    def show_documents(self, reference: str, page: int = 1) -> Response:
        return self._list_page(self._get_result(reference), "documents", page)

    def _list_page(self, result: Result, kind: str, number: int) -> Response:
        entries = result.parts if kind == "parts" else result.documents
        page = entries.page(number)
        if page is None or not result.assessment.complete:
            raise HTTPException(404)
        return self._show("list.html", result=result, kind=kind, entries=entries, page=page)

    def show_document_parts(self, reference: str, position: int, page: int = 1) -> Response:
        result = self._get_result(reference)
        if not 1 <= position <= len(result.documents):
            raise HTTPException(404)
        document = result.documents.entries[position - 1]
        shown = cut_page(document.part_numbers, page)
        if shown is None:
            raise HTTPException(404)
        return self._show(
            "document_parts.html", result=result, document=document, position=position, page=shown
        )

    async def find(self, request: Request, reference: str) -> Response:
        async with read_form(request, fields=["number"]) as form:
            number = read_searched_number(form)
        return await run_in_threadpool(self._find, self._get_result(reference), number)

    def _find(self, result: Result, number: str) -> Response:
        found = []
        for kind, entries in (("part", result.parts), ("document", result.documents)):
            position = entries.find(number)
            if position is not None:
                address = f"/results/{result.reference}/{kind}s?page={page_of(position)}"
                found.append((f"affected {kind}", f"{address}#{kind}-{position}"))
        impact = result.assessment.impact
        if impact is not None and any(
            part.part_number == number
            for part in (*impact.removed_parts, *impact.added_parts, *impact.revised_parts)
        ):
            found.append(("changed part", "#changes"))
        if len(found) == 1 and not found[0][1].startswith("#"):
            return _redirect(found[0][1])
        return self._result_page(result, number, found)

    def download(self, reference: str) -> Response:
        assessment = self._get_result(reference).assessment
        name = f"draft-assessment-import-{assessment.import_number}.md"
        if not assessment.complete:
            name = f"incomplete-{name}"
        return Response(
            describe_assessment(assessment).encode(),
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{name}"'},
        )


def _redirect(address: str) -> RedirectResponse:
    return RedirectResponse(address, status_code=303)
