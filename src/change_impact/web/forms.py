"""Reads the forms that the browser sends. All of it is untrusted, also the file names."""

import re
import secrets
import shutil
from collections.abc import AsyncIterator, Collection, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Request
from pydantic import BaseModel, ConfigDict, StringConstraints, ValidationError
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException

from change_impact.impact import MAX_CHANGES, Change, ChangeError
from change_impact.web.request_checks import MAX_FORM_BYTES
from change_impact.web.workspace import ChangeRow, ChangesRefused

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


def save_upload(upload: UploadFile, folder: Path) -> Path:
    """Copy an uploaded file to a generated name in the folder."""
    path = folder / secrets.token_hex(16)
    with path.open("xb") as target:
        shutil.copyfileobj(upload.file, target)
    return path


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
