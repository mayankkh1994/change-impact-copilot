"""Works out what a change affects, by walking the BOM upwards from the changed parts.

This is code only: the same changes on the same import always give the same result. Nothing
here is recursive, and no step lists every path: with shared parts, the number of paths can
grow exponentially.
"""

import logging
from collections.abc import Iterable, Sequence, Set
from dataclasses import dataclass, replace
from typing import Literal

from change_impact.storage import Document, ImportData, Part

logger = logging.getLogger(__name__)

ChangeKind = Literal["replace", "remove", "add", "revise"]


@dataclass(frozen=True, slots=True)
class Change:
    """One proposed change. The part numbers can be anything: `find_impact` checks them."""

    kind: ChangeKind
    part: str
    replacement: str | None = None
    assembly: str | None = None

    def __post_init__(self) -> None:
        if self.kind not in ("replace", "remove", "add", "revise"):
            raise ValueError("unknown kind of change")
        if (self.replacement is not None) != (self.kind == "replace"):
            raise ValueError("a replacement belongs to a replace change, and only to that")

    @property
    def added_part(self) -> str | None:
        """The part that is new in the assembly, if there is one."""
        return self.part if self.kind == "add" else self.replacement


@dataclass(frozen=True, slots=True)
class NumberedChange:
    number: int
    kind: ChangeKind
    part: str
    replacement: str | None
    assembly: str | None
    start_part: str


@dataclass(frozen=True, slots=True)
class AffectedPart:
    part: Part
    path: tuple[str, ...]
    """From this part down to the changed part."""
    change_number: int
    """The change that the path leads to."""


@dataclass(frozen=True, slots=True)
class Impact:
    """Everything the changes affect. Lists are sorted by part number or document ID."""

    import_number: int
    changes: list[NumberedChange]
    removed_parts: list[Part]
    added_parts: list[Part]
    revised_parts: list[Part]
    affected_parts: list[AffectedPart]
    affected_documents: list[Document]
    """Each with only those of its parts that are affected or changed."""


@dataclass(frozen=True, slots=True)
class _Step:
    """The first step of the shortest path from a part down to a changed part."""

    distance: int
    change_number: int
    next_part: str


class _Product:
    """The imported data, arranged for walking upwards."""

    def __init__(self, data: ImportData) -> None:
        self.parts = {part.part_number: part for part in data.parts}
        self.parents: dict[str, list[str]] = {}
        for link in data.links:
            self.parents.setdefault(link.child_part, []).append(link.parent_part)

    def select(self, part_numbers: Iterable[str]) -> list[Part]:
        return [self.parts[number] for number in sorted(part_numbers)]


def find_impact(data: ImportData, changes: Sequence[Change]) -> Impact:
    product = _Product(data)
    changes = list(dict.fromkeys(changes))  # a repeated change counts once
    numbered = list(enumerate(changes, start=1))

    removed = {change.part for change in changes if change.kind in ("replace", "remove")}
    added = {change.added_part for change in changes if change.added_part is not None}
    revised = {change.part for change in changes if change.kind == "revise"}
    changed = removed | added | revised

    steps = _walk_up(product, numbered)
    affected = sorted(steps.keys() - changed)
    return Impact(
        import_number=data.number,
        changes=[
            NumberedChange(
                number,
                change.kind,
                change.part,
                change.replacement,
                change.assembly,
                start_part=change.part if change.assembly is None else change.assembly,
            )
            for number, change in numbered
        ],
        removed_parts=product.select(removed),
        added_parts=product.select(added),
        revised_parts=product.select(revised),
        affected_parts=[
            AffectedPart(product.parts[part], _path(part, steps), steps[part].change_number)
            for part in affected
        ],
        affected_documents=_select_documents(data.documents, steps.keys() | changed),
    )


def _select_documents(documents: list[Document], parts: Set[str]) -> list[Document]:
    selected = []
    for document in documents:
        linked = tuple(number for number in document.part_numbers if number in parts)
        if linked:
            selected.append(replace(document, part_numbers=linked))
    return selected


def _walk_up(product: _Product, numbered: list[tuple[int, Change]]) -> dict[str, _Step]:
    """Return the start parts and every part above them, each with its step towards a change.

    This goes up one level at a time from all changes together and visits each link once, so a
    part is first reached by its shortest path. Of equally short paths, the one from the
    earliest change wins, and then the one with the first part number in ASCII order.
    """
    level: dict[str, tuple[int, str]] = {}
    assemblies: dict[str, tuple[int, str]] = {}
    for number, change in numbered:
        # An assembly is already one link above the changed part.
        start, found = (
            (change.part, level) if change.assembly is None else (change.assembly, assemblies)
        )
        _keep_first(found, start, (number, change.part))

    steps: dict[str, _Step] = {}
    distance = 0
    while level or distance == 0:
        for part, (number, next_part) in level.items():
            steps[part] = _Step(distance, number, next_part)
        above: dict[str, tuple[int, str]] = {}
        if distance == 0:
            above = {part: step for part, step in assemblies.items() if part not in steps}
        for part, (number, _) in level.items():
            for parent in product.parents.get(part, ()):
                if parent not in steps:
                    _keep_first(above, parent, (number, part))
        level = above
        distance += 1
    return steps


def _keep_first(found: dict[str, tuple[int, str]], part: str, candidate: tuple[int, str]) -> None:
    if part not in found or candidate < found[part]:
        found[part] = candidate


def _path(part: str, steps: dict[str, _Step]) -> tuple[str, ...]:
    # Count the links: the changed part at the end can have a step of its own, if another
    # change is below it.
    path = [part]
    for _ in range(steps[part].distance):
        path.append(steps[path[-1]].next_part)
    return tuple(path)
