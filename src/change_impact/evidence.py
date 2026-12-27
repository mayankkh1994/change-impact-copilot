"""Finds quotes and whole part numbers in the original text of a change request."""

import re
from bisect import bisect_left, bisect_right
from collections.abc import Iterator, Set
from dataclasses import dataclass

from change_impact.problems import escape_text

_GAP = re.compile(r"[ \t\r\n]+")
_LINE_BREAK = re.compile(r"\r\n|\r|\n")
# These follow the Identifier rule in formats.py. An ID starts with a letter or digit.
_ID_CHARACTERS = re.compile(r"[A-Za-z0-9\-_./]+")
_ID_PUNCTUATION = "-_./"
_MAX_ID_LENGTH = 64


@dataclass(frozen=True, slots=True)
class Quote:
    """A piece of the original text, and the lines it is on. The first line is 1."""

    text: str
    first_line: int
    last_line: int

    def __str__(self) -> str:
        """The full quote on one line, safe to display."""
        return f'"{escape_text(_GAP.sub(" ", self.text))}"'

    @property
    def lines(self) -> str:
        if self.first_line == self.last_line:
            return f"line {self.first_line}"
        return f"lines {self.first_line} to {self.last_line}"


class RequestText:
    """The original text, arranged so that quotes and part numbers are found quickly."""

    def __init__(self, text: str, known_parts: Set[str]) -> None:
        self._text = text
        self._known_parts = known_parts
        self._line_starts = [0, *(match.end() for match in _LINE_BREAK.finditer(text))]

        # The text with one space for each gap, and the original position of each character.
        self._flat = _GAP.sub(" ", text)
        self._positions: list[int] = []
        end = 0
        for gap in _GAP.finditer(text):
            self._positions.extend(range(end, gap.start() + 1))
            end = gap.end()
        self._positions.extend(range(end, len(text)))

        self._part_numbers: dict[str, list[int]] = {}
        """Everything that can be a whole part number, with its positions in the flat text."""
        for run in _ID_CHARACTERS.finditer(self._flat):
            for start, name in _split_run(run[0], known_parts):
                self._part_numbers.setdefault(name, []).append(run.start() + start)

    def find(self, quote: str) -> Quote | None:
        """Return the first place with this quote, in the words of the original text."""
        return next(map(self._cut, self._find_all(quote)), None)

    def find_with_part(self, quote: str, part_number: str) -> Quote | None:
        """Return the first place with this quote where it contains the whole part number.

        The original text decides what is whole: the quote "WB-420" cut from "WB-4201" does
        not contain part WB-420.
        """
        starts = self._part_numbers.get(part_number, [])
        for start, end in self._find_all(quote) if starts else ():
            nearest = bisect_left(starts, start)
            if nearest < len(starts) and starts[nearest] + len(part_number) <= end:
                return self._cut((start, end))
        return None

    def list_known_parts(self) -> list[str]:
        """Return the imported part numbers in the text, in the order they first appear."""
        return [number for number in self._part_numbers if number in self._known_parts]

    def _find_all(self, quote: str) -> Iterator[tuple[int, int]]:
        flat = _GAP.sub(" ", quote).strip(" ")
        start = self._flat.find(flat) if flat else -1
        while start >= 0:
            yield start, start + len(flat)
            start = self._flat.find(flat, start + 1)

    def _cut(self, place: tuple[int, int]) -> Quote:
        first, last = self._positions[place[0]], self._positions[place[1] - 1]
        return Quote(self._text[first : last + 1], self._line_of(first), self._line_of(last))

    def _line_of(self, position: int) -> int:
        return bisect_right(self._line_starts, position)


def _split_run(run: str, known_parts: Set[str]) -> list[tuple[int, str]]:
    """Return what can be a part number in a run of ID characters, with the positions."""
    names = list(_trim(run, 0))
    if "/" in run and not any(name in known_parts for _, name in names):
        start = 0
        for piece in run.split("/"):
            names += _trim(piece, start)
            start += len(piece) + 1
    return names


def _trim(piece: str, start: int) -> Iterator[tuple[int, str]]:
    """Yield the piece with and without the punctuation at its end."""
    name = piece.lstrip(_ID_PUNCTUATION)
    start += len(piece) - len(name)
    shortest = len(name.rstrip(_ID_PUNCTUATION))
    if shortest:
        for length in range(shortest, min(len(name), _MAX_ID_LENGTH) + 1):
            yield start, name[:length]
