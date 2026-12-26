"""Problems found in the input files, and safe display of untrusted text."""

from dataclasses import dataclass
from typing import Literal

FileKind = Literal["parts", "bom", "documents"]

FILE_LABELS: dict[FileKind, str] = {"parts": "parts", "bom": "BOM", "documents": "documents"}
FILE_ORDER: dict[FileKind, int] = {"parts": 0, "bom": 1, "documents": 2}

MAX_SHOWN_CHARACTERS = 50


def escape_text(text: str) -> str:
    """Replace control and other invisible characters, so text cannot manipulate a terminal."""
    if text.isprintable():
        return text
    return "".join(
        character if character.isprintable() else character.encode("unicode_escape").decode()
        for character in text
    )


def show_text(text: str) -> str:
    """Cut a value from a file to a safe length and escape it."""
    cut = escape_text(text[:MAX_SHOWN_CHARACTERS])
    return f"{cut}..." if len(text) > MAX_SHOWN_CHARACTERS else cut


def show_value(value: str) -> str:
    return f'"{show_text(value)}"'


@dataclass(frozen=True, slots=True)
class Problem:
    """An error or warning about one input file. `message` is already safe to display."""

    kind: FileKind
    file_name: str
    message: str
    row: int | None = None
    column: str | None = None

    def __str__(self) -> str:
        place = f"{FILE_LABELS[self.kind]} file {escape_text(self.file_name)}"
        if self.row is not None:
            place += f", row {self.row}"
        if self.column is not None:
            place += f", column {self.column}"
        return f"{place}: {self.message}"
