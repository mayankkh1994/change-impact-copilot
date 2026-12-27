"""Problems found in the input files, and safe display of untrusted text."""

import re
from dataclasses import dataclass
from typing import Literal

FileKind = Literal["parts", "bom", "documents"]

FILE_LABELS: dict[FileKind, str] = {"parts": "parts", "bom": "BOM", "documents": "documents"}
FILE_ORDER: dict[FileKind, int] = {"parts": 0, "bom": 1, "documents": 2}

MAX_SHOWN_CHARACTERS = 50

# Characters that show nothing, although `str.isprintable` accepts some of them.
# The first part is the Unicode property Default_Ignorable_Code_Point, as in the file
# DerivedCoreProperties.txt of Unicode 17.0. Python does not offer it. The regex engines of
# Node.js (Unicode 17.0) and of pydantic-core both give exactly this list.
# The second part looks blank without having the property: the empty Braille pattern, two
# Egyptian blanks, the Khitan filler and the musical null notehead.
_INVISIBLE = re.compile(
    "[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180f\u200b-\u200f\u202a-\u202e"
    "\u2060-\u206f\u3164\ufe00-\ufe0f\ufeff\uffa0\ufff0-\ufff8"
    "\U0001bca0-\U0001bca3\U0001d173-\U0001d17a\U000e0000-\U000e0fff"
    "\u2800\U00013441\U00013442\U00016fe4\U0001d159]"
)


def escape_text(text: str) -> str:
    """Replace control and other invisible characters, so text cannot hide or fake anything."""
    if text.isprintable() and (text.isascii() or not _INVISIBLE.search(text)):
        return text
    return "".join(
        character
        if character.isprintable() and not _INVISIBLE.match(character)
        else character.encode("unicode_escape").decode()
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

    @property
    def place(self) -> str:
        """The file, row and column, safe to display."""
        place = f"{FILE_LABELS[self.kind]} file {escape_text(self.file_name)}"
        if self.row is not None:
            place += f", row {self.row}"
        if self.column is not None:
            place += f", column {self.column}"
        return place

    def __str__(self) -> str:
        return f"{self.place}: {self.message}"
