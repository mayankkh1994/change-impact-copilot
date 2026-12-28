"""Reads the forms that the browser sends. All of it is untrusted, also the file names."""

import re
import secrets
from collections.abc import AsyncGenerator, AsyncIterator, Collection, Sequence
from contextlib import asynccontextmanager, nullcontext, suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, BinaryIO, Literal

from fastapi import Request
from pydantic import BaseModel, ConfigDict, StringConstraints, ValidationError
from python_multipart.multipart import parse_options_header
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers, UploadFile
from starlette.exceptions import HTTPException
from starlette.formparsers import MultiPartException, MultiPartParser

from change_impact.impact import MAX_CHANGES, Change, ChangeError
from change_impact.web.request_checks import MAX_FORM_BYTES
from change_impact.web.workspace import ChangeRow, ChangesRefused, delete_files

MAX_VALUE_LENGTH = 1_000
MAX_NAME_LENGTH = 255
ROW_FIELDS = ("kind", "part", "replacement", "assembly")

Value = Annotated[str, StringConstraints(max_length=MAX_VALUE_LENGTH)]


class RefusedFormError(HTTPException):
    """The form is not one of ours, or it is damaged. `detail` is safe to display."""

    def __init__(self, detail: str = "The form was damaged or incomplete.") -> None:
        super().__init__(status_code=400, detail=detail)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class _RowValues(_Strict):
    kind: Literal["", "replace", "remove", "add", "revise"]
    part: Value
    replacement: Value
    assembly: Value


class _FindValues(_Strict):
    number: Value


@dataclass(frozen=True, slots=True)
class FieldError:
    """Something to correct in a form. `message` is safe to display."""

    field: str
    """The id of the field."""
    message: str


@asynccontextmanager
async def read_form(
    request: Request, fields: Collection[str] = (), files: Collection[str] = ()
) -> AsyncIterator[dict[str, str | UploadFile]]:
    """Read a form that must have exactly these fields and files, each once."""
    async with request.form(
        max_files=len(files), max_fields=len(fields), max_part_size=MAX_FORM_BYTES
    ) as form:
        pairs = form.multi_items()
        values = dict(pairs)
        if len(pairs) != len(values) or values.keys() != {*fields, *files}:
            raise RefusedFormError
        if any(isinstance(value, UploadFile) != (name in files) for name, value in pairs):
            raise RefusedFormError
        yield values


def is_chosen(upload: UploadFile) -> bool:
    """Return whether the user chose a file. Browsers send an empty one without a name if not."""
    return bool(upload.filename or upload.size)


def clean_name(filename: str | None) -> str:
    """Return the base name of an uploaded file. It is only for display, never for a path."""
    return re.split(r"[\\/]", filename or "")[-1][:MAX_NAME_LENGTH] or "file without a name"


@dataclass(frozen=True, slots=True)
class StoredFile:
    path: Path
    name: str
    """For display."""
    is_chosen: bool


async def store_files(
    request: Request, names: Collection[str], folder: Path
) -> dict[str, StoredFile]:
    """Read a form that must have exactly these files, each once, and store them in the folder.

    The caller must delete them. If this raises an exception, there is nothing to delete.
    """
    kind, _ = parse_options_header(request.headers.get("Content-Type"))
    if kind != b"multipart/form-data":
        async for _ in request.stream():  # so that a body that is too large gets its own answer
            pass
        raise RefusedFormError
    parser = _StoringParser(request.headers, request.stream(), folder, max_files=len(names))
    is_stored = False
    try:
        pairs = (await parser.parse()).multi_items()
        await run_in_threadpool(parser.close_files)
        uploads = dict(pairs)
        if len(pairs) != len(uploads) or uploads.keys() != set(names):
            raise RefusedFormError
        stored = {
            name: StoredFile(Path(upload.file.name), clean_name(upload.filename), is_chosen(upload))
            for name, upload in uploads.items()
        }
        is_stored = True
        return stored
    except MultiPartException:
        raise RefusedFormError from None
    finally:
        if not is_stored:
            parser.close_files(ignore_errors=True)
            delete_files([Path(file.name) for file in parser.files])


class _StoringParser(MultiPartParser):
    """Writes each file where the import reads it.

    The parser of the library writes to temporary files without a name, which would have to be
    copied. Uploads would then be on disk twice.
    """

    def __init__(
        self, headers: Headers, stream: AsyncGenerator[bytes], folder: Path, max_files: int
    ) -> None:
        super().__init__(headers, stream, max_files=max_files, max_fields=0)
        self.files: list[BinaryIO] = []
        self._folder = folder

    def on_headers_finished(self) -> None:
        super().on_headers_finished()
        upload = self._current_part.file  # None if the part is not a file
        if upload is not None:
            upload.file.close()  # still empty, and only in memory
            upload.file = (self._folder / secrets.token_hex(16)).open("xb+")
            self.files.append(upload.file)

    def close_files(self, ignore_errors: bool = False) -> None:
        """Close all files. On a full disk this fails, because it writes the rest of a file."""
        for file in self.files:
            with suppress(OSError) if ignore_errors else nullcontext():
                file.close()


# The form for part numbers


def row_field_names() -> list[str]:
    return [f"{name}-{number}" for number in range(1, MAX_CHANGES + 1) for name in ROW_FIELDS]


def read_rows(values: dict[str, str]) -> tuple[ChangeRow, ...]:
    try:
        checked = [
            _RowValues(**{name: values[f"{name}-{number}"] for name in ROW_FIELDS})
            for number in range(1, MAX_CHANGES + 1)
        ]
    except ValidationError:
        raise RefusedFormError(
            "A value in the form is not allowed. A part number can have at most 64 characters."
        ) from None
    return tuple(ChangeRow(**row.model_dump()) for row in checked)


def read_searched_number(values: dict[str, str]) -> str:
    try:
        return _FindValues(**values).number.strip()
    except ValidationError:
        raise RefusedFormError("The text to find is too long.") from None


def check_rows(rows: Sequence[ChangeRow]) -> tuple[list[Change], list[FieldError]]:
    """Return the changes in the rows, or what is wrong with them. Empty rows are ignored."""
    changes: list[Change] = []
    errors: list[FieldError] = []
    for number, row in enumerate(rows, start=1):
        change = _to_change(row)
        if isinstance(change, Change):
            changes.append(change)
        elif change:
            errors += [
                FieldError(f"{name}-{number}", f"Change {number}: {message}")
                for name, message in change
            ]
    if not changes and not errors:
        errors.append(FieldError("kind-1", "Enter at least one change."))
    return changes, errors


def _to_change(row: ChangeRow) -> Change | list[tuple[str, str]]:
    """Return the change of a row, or a list of field names and messages. It is empty for no row."""
    part, replacement, assembly = (
        value.strip() for value in (row.part, row.replacement, row.assembly)
    )
    if not (row.kind or part or replacement or assembly):
        return []
    problems = []
    if not row.kind:
        problems.append(("kind", "choose what happens to the part."))
    if not part:
        problems.append(("part", "enter the part number."))
    if row.kind == "replace" and not replacement:
        problems.append(("replacement", "enter the replacement for the part."))
    if row.kind not in ("", "replace") and replacement:
        problems.append(
            ("replacement", 'only "Replace" has a replacement. Clear this field, or choose it.')
        )
    return problems or Change(row.kind, part, replacement or None, assembly or None)


def place_errors(refused: ChangesRefused) -> list[FieldError]:
    """Put the errors of the engine at the rows, which it numbers without repeats and gaps."""
    return [
        error
        for number, row in enumerate(refused.rows, start=1)
        for error in _errors_of_row(number, _to_change(row), refused)
    ] + [
        FieldError("kind-1", f"{_as_sentence(error.message)}")
        for error in refused.errors
        if error.change_number is None
    ]


def _errors_of_row(number: int, change: Change | list, refused: ChangesRefused) -> list[FieldError]:
    def concerns(error: ChangeError) -> bool:
        at = error.change_number
        return at is not None and refused.changes[at - 1] == change

    return [
        FieldError(
            f"{error.field or 'part'}-{number}", f"Change {number}: {_as_sentence(error.message)}"
        )
        for error in refused.errors
        if concerns(error)
    ]


def _as_sentence(message: str) -> str:
    return message if message.endswith(".") else f"{message}."
