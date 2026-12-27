"""Arranges the long lists of a result in pages, in the order of the written assessment."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from change_impact.assessment import count_types
from change_impact.formats import DOCUMENT_TYPES, PART_TYPES
from change_impact.impact import AffectedPart
from change_impact.storage import Document

PAGE_SIZE = 100


@dataclass(frozen=True, slots=True)
class TypeGroup:
    kind: str
    count: int
    first: int
    """The position of its first entry in the whole list, from 1."""

    @property
    def page(self) -> int:
        return page_of(self.first)


@dataclass(frozen=True, slots=True)
class Page[Entry]:
    number: int
    page_count: int
    total: int
    first: int
    """The position of the first entry on this page, from 1."""
    entries: Sequence[Entry]

    @property
    def last(self) -> int:
        return self.first + len(self.entries) - 1


def page_of(position: int) -> int:
    return (position - 1) // PAGE_SIZE + 1


def cut_page[Entry](entries: Sequence[Entry], number: int) -> Page[Entry] | None:
    """Return one page, from 1, or None if there is no such page."""
    page_count = page_of(max(1, len(entries)))
    if not 1 <= number <= page_count:
        return None
    start = (number - 1) * PAGE_SIZE
    return Page(number, page_count, len(entries), start + 1, entries[start : number * PAGE_SIZE])


class EntryList[Entry]:
    """All affected parts or documents of a result, grouped by type."""

    def __init__(
        self,
        entries: Sequence[Entry],
        types: tuple[str, ...],
        type_of: Callable[[Entry], str],
        id_of: Callable[[Entry], str],
    ) -> None:
        """`entries` must be in ASCII order. They keep it within each type."""
        self.entries = sorted(entries, key=lambda entry: types.index(type_of(entry)))
        self.groups: list[TypeGroup] = []
        first = 1
        for kind, count in count_types(map(type_of, self.entries)):
            self.groups.append(TypeGroup(kind, count, first))
            first += count
        self._positions = {
            id_of(entry): position for position, entry in enumerate(self.entries, start=1)
        }

    def __len__(self) -> int:
        return len(self.entries)

    def find(self, entry_id: str) -> int | None:
        """Return the position of an entry, from 1, or None if it is not in the list."""
        return self._positions.get(entry_id)

    def page(self, number: int) -> Page[Entry] | None:
        return cut_page(self.entries, number)

    def groups_on(self, page: Page[Entry]) -> list[tuple[TypeGroup, list[tuple[int, Entry]]]]:
        """Return the groups on a page, each with its entries there and their positions."""
        found = []
        for group in self.groups:
            first = max(page.first, group.first)
            last = min(page.last, group.first + group.count - 1)
            if first <= last:
                positions = range(first, last + 1)
                found.append((group, [(at, self.entries[at - 1]) for at in positions]))
        return found


def list_parts(parts: Sequence[AffectedPart]) -> EntryList[AffectedPart]:
    return EntryList(
        parts, PART_TYPES, lambda item: item.part.type, lambda item: item.part.part_number
    )


def list_documents(documents: Sequence[Document]) -> EntryList[Document]:
    return EntryList(
        documents, DOCUMENT_TYPES, lambda item: item.type, lambda item: item.document_id
    )
