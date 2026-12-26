"""Works out what a change affects, by walking the BOM upwards from the changed parts.

This is code only: the same changes on the same import always give the same result. Nothing
here is recursive, and no step lists every path: with shared parts, the number of paths can
grow exponentially.
"""

import logging
from collections.abc import Iterable, Iterator, Sequence, Set
from dataclasses import dataclass, replace
from typing import Literal

from change_impact.problems import escape_text, show_value
from change_impact.storage import Document, ImportData, Part

logger = logging.getLogger(__name__)

MAX_CHANGES = 20
MAX_LISTED_ASSEMBLIES = 10

ChangeKind = Literal["replace", "remove", "add", "revise"]
ChangeField = Literal["part", "replacement", "assembly"]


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
    warnings: list[str]
    """Doubts about the changes. They are already safe to display."""


@dataclass(frozen=True, slots=True)
class ChangeError:
    """A reason to refuse the changes. `message` is already safe to display."""

    change_number: int | None
    """None if the error is about the whole run."""
    field: ChangeField | None
    message: str


@dataclass(frozen=True, slots=True)
class ImpactResult:
    """Either the impact, or the errors that explain why there is none."""

    impact: Impact | None
    errors: list[ChangeError]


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

    def show(self, part_number: str) -> str:
        """Quote a part number. A known one is never cut: a cut one could name another part."""
        if part_number in self.parts:
            return f'"{escape_text(part_number)}"'
        return show_value(part_number)

    def list_assemblies(self, assemblies: list[str]) -> str:
        listed = ", ".join(map(self.show, assemblies[:MAX_LISTED_ASSEMBLIES]))
        if len(assemblies) > MAX_LISTED_ASSEMBLIES:
            listed += f" (the first {MAX_LISTED_ASSEMBLIES} of {len(assemblies)})"
        return listed


def find_impact(data: ImportData, changes: Sequence[Change]) -> ImpactResult:
    """Return everything the changes affect, or all errors if any change is wrong.

    Changes are numbered from 1 in the given order, after repeats are left out.
    """
    changes = list(dict.fromkeys(changes))
    errors = _check_count(changes)
    if not errors:
        product = _Product(data)
        numbered = list(enumerate(changes, start=1))
        errors = [
            ChangeError(number, field, message)
            for number, change in numbered
            for field, message in _check_change(product, change)
        ]
    if errors:
        logger.info("Impact check refused: %d errors", len(errors))
        return ImpactResult(None, errors)

    impact = _combine(data, product, numbered)
    logger.info(
        "Impact on import %d: %d changes, %d affected parts, %d affected documents, %d warnings",
        impact.import_number,
        len(impact.changes),
        len(impact.affected_parts),
        len(impact.affected_documents),
        len(impact.warnings),
    )
    return ImpactResult(impact, [])


def _check_count(changes: list[Change]) -> list[ChangeError]:
    if not changes:
        return [ChangeError(None, None, "no change was given")]
    if len(changes) > MAX_CHANGES:
        message = f"{len(changes)} different changes were given; the limit is {MAX_CHANGES}"
        return [ChangeError(None, None, message)]
    return []


def _check_change(product: _Product, change: Change) -> Iterator[tuple[ChangeField, str]]:
    part = product.show(change.part)
    assembly = None if change.assembly is None else product.show(change.assembly)

    if change.part not in product.parts:
        yield "part", f"part {part} is not in the current import"
    if change.replacement is not None and change.replacement not in product.parts:
        replacement = product.show(change.replacement)
        message = f"replacement {replacement} for part {part} is not in the current import"
        yield "replacement", message
    if change.assembly is not None and change.assembly not in product.parts:
        yield "assembly", f"assembly {assembly} for part {part} is not in the current import"

    if change.kind == "add" and assembly is None:
        yield "assembly", f"to add part {part}, also give the assembly it is added to"
    if change.kind == "revise" and assembly is not None:
        message = (
            f"a revision of part {part} applies everywhere the part is used: leave out assembly "
            f"{assembly}, or replace the part in that assembly instead"
        )
        yield "assembly", message
    if change.replacement == change.part:
        message = f"part {part} cannot be replaced with itself: use a revision instead"
        yield "replacement", message
    if change.kind in ("replace", "remove") and change.part in product.parts:
        yield from _check_use(product, change)
    yield from _check_circular(product, change)


def _check_use(product: _Product, change: Change) -> Iterator[tuple[ChangeField, str]]:
    part = product.show(change.part)
    users = sorted(product.parents.get(change.part, ()))
    if change.assembly is None:
        if not users:
            yield "part", f"part {part} is not used in any assembly"
    elif change.assembly in product.parts and change.assembly not in users:
        used_in = (
            f"it is used directly in {product.list_assemblies(users)}"
            if users
            else "no assembly uses it"
        )
        assembly = product.show(change.assembly)
        yield "part", f"part {part} is not used directly in assembly {assembly}; {used_in}"


def _check_circular(product: _Product, change: Change) -> Iterator[tuple[ChangeField, str]]:
    added = change.added_part
    if added not in product.parts or change.replacement == change.part:
        return
    assembly = _find_contained(product, added, _changed_assemblies(product, change))
    if assembly is None:
        return
    reason = "it is that assembly" if assembly == added else "it already contains that assembly"
    subject = f"part {product.show(added)}"
    if change.kind == "replace":
        subject = f"replacement {product.show(added)} for part {product.show(change.part)}"
    message = (
        f"{subject} cannot be used in assembly {product.show(assembly)}, because {reason}: "
        "the change would make the BOM circular"
    )
    yield "part" if change.kind == "add" else "replacement", message


def _changed_assemblies(product: _Product, change: Change) -> list[str]:
    """The assemblies that get a different list of children."""
    if change.assembly is not None:
        return [change.assembly]
    return sorted(product.parents.get(change.part, ())) if change.kind != "add" else []


def _find_contained(product: _Product, part: str, assemblies: list[str]) -> str | None:
    """Return one of the assemblies that is the part or is below it, or None."""
    came_from = {assembly: assembly for assembly in assemblies}
    waiting = list(came_from)
    for current in waiting:  # grows while it is read
        if current == part:
            return came_from[current]
        for parent in product.parents.get(current, ()):
            if parent not in came_from:
                came_from[parent] = came_from[current]
                waiting.append(parent)
    return None


def _combine(data: ImportData, product: _Product, numbered: list[tuple[int, Change]]) -> Impact:
    changes = [change for _, change in numbered]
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
        warnings=_find_warnings(product, changes),
    )


def _find_warnings(product: _Product, changes: list[Change]) -> list[str]:
    warnings = []
    for change in changes:
        added = change.added_part
        if added is None:
            continue
        subject = f"{'added part' if change.kind == 'add' else 'replacement'} {product.show(added)}"
        state = product.parts[added].lifecycle_state
        if state != "released":
            warnings.append(f"{subject} is not released: its state is {escape_text(state)}")
        users = set(product.parents.get(added, ()))
        already = [part for part in _changed_assemblies(product, change) if part in users]
        if already:
            assemblies = product.list_assemblies(already)
            warnings.append(f"{subject} is already used directly in {assemblies}")
    return list(dict.fromkeys(warnings))  # several changes can add the same part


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
