"""Reads one CSV file into rows, without judging the values in them."""

import csv
import hashlib
import io
import os
from dataclasses import dataclass, field
from pathlib import Path

from change_impact.formats import MAX_FILE_BYTES, MAX_FILE_MEGABYTES, FileFormat
from change_impact.problems import Problem, show_value

RawRow = tuple[int, dict[str, str]]
"""A row number as shown in a spreadsheet (the header is row 1), and the values by column."""


@dataclass
class FileContent:
    name: str
    sha256: str = ""
    rows: list[RawRow] = field(default_factory=list)
    errors: list[Problem] = field(default_factory=list)
    warnings: list[Problem] = field(default_factory=list)

    @property
    def is_complete(self) -> bool:
        """Whether every row could be read. If not, a missing row proves nothing."""
        return not self.errors


def read_file(
    path: str | os.PathLike[str], file_format: FileFormat, display_name: str | None = None
) -> FileContent:
    """Read the file. `display_name` is shown and stored in place of the name in the path."""
    name = Path(path).name if display_name is None else display_name
    # Only for display. A name that is not valid Unicode could not be stored or printed.
    name = name.encode("utf-8", "backslashreplace").decode("utf-8")
    content = FileContent(name=name)

    def fail(message: str, row: int | None = None) -> None:
        content.errors.append(Problem(file_format.kind, name, message, row))

    if not os.path.isfile(path):
        fail("the file was not found")
        return content
    too_large = f"the file is larger than the limit of {MAX_FILE_MEGABYTES} MB"
    try:
        with open(path, "rb") as file:
            if os.fstat(file.fileno()).st_size > MAX_FILE_BYTES:
                fail(too_large)
                return content
            data = file.read(MAX_FILE_BYTES + 1)
    except OSError as error:
        fail(f"the file could not be opened ({type(error).__name__})")
        return content
    if len(data) > MAX_FILE_BYTES:  # it grew after the size check
        fail(too_large)
        return content

    content.sha256 = hashlib.sha256(data).hexdigest()
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = None
    if text is None or "\0" in text:
        fail("this is not a UTF-8 CSV file")
        return content

    _read_rows(text, file_format, content, fail)
    return content


def _is_blank(record: list[str]) -> bool:
    return not any(value.strip(" ") for value in record)


def _read_rows(text: str, file_format: FileFormat, content: FileContent, fail) -> None:
    # The reader returns one record per spreadsheet row, and an empty one for a blank line.
    records = enumerate(csv.reader(io.StringIO(text, newline=""), strict=True), start=1)
    row = 0
    positions: dict[str, int] | None = None
    width = 0
    data_rows = 0
    try:
        for row, record in records:  # noqa: B007 - row is used after an error
            if _is_blank(record):
                continue
            if positions is None:
                positions = _read_header(record, file_format, content, fail)
                if positions is None:
                    return
                width = len(record)
                continue
            data_rows += 1
            if data_rows > file_format.max_rows:
                content.rows.clear()
                content.errors.clear()
                fail(f"the file has more than the limit of {file_format.max_rows:,} data rows")
                return
            if len(record) != width:
                fail(f"the row has {len(record)} values, but the header has {width}", row)
                continue
            content.rows.append((row, {name: record[i] for name, i in positions.items()}))
    except csv.Error as error:
        # The rest of the file cannot be trusted, because row boundaries are unknown.
        fail(_explain(error), row + 1)
        return
    if positions is None:
        _read_header([], file_format, content, fail)
    elif data_rows == 0 and not file_format.may_be_empty:
        fail("the file has a header but no data")


def _read_header(
    header: list[str], file_format: FileFormat, content: FileContent, fail
) -> dict[str, int] | None:
    for column in file_format.columns:
        count = header.count(column)
        if count == 0:
            fail(f"the required column {column} is missing")
        elif count > 1:
            fail(f"the required column {column} appears {count} times in the header")
    for column in dict.fromkeys(header):
        if column not in file_format.columns:
            message = f"the unknown column {show_value(column)} was ignored"
            content.warnings.append(Problem(file_format.kind, content.name, message))
    if content.errors:
        return None
    return {column: header.index(column) for column in file_format.columns}


def _explain(error: csv.Error) -> str:
    reason = str(error)
    if "field limit" in reason:
        return "a value is far too long; check for a quote that is not closed"
    if "unexpected end of data" in reason:
        return "a quote is opened but not closed"
    return "the quotes in this row are not valid CSV"
