"""Builds the draft assessment as structured data, from an impact or from a reading.

This is code only, and repeatable: the same input always gives the same assessment. It does not
print, open a database or use the network. Text that comes from the data or the request is not
Markdown or HTML: whoever shows it must escape it for that format.
"""

import logging
import re
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, replace
from typing import Literal

from change_impact.formats import DOCUMENT_TYPES, PART_TYPES
from change_impact.impact import ChangeKind, Impact, NumberedChange
from change_impact.model_answer import Fact
from change_impact.request_reader import OpenQuestion, Reading, ask_about_request
from change_impact.storage import Part

logger = logging.getLogger(__name__)

MAX_NAMED = 10
"""How many items a statement names, if a full list of them is somewhere else."""

FactKind = Literal[
    "change", "affected_parts", "finished_goods", "affected_documents", "open_questions"
]
PointKind = Literal[
    "open_questions",
    "finished_goods",
    "automotive_parts",
    "qualification_documents",
    "parts_not_released",
    "impact_warnings",
    "other_changes",
    "unused_part_numbers",
    "limits",
]

# One and several, for each type in formats.py.
_TYPE_NAMES = {
    "finished_good": ("finished good", "finished goods"),
    "assembly": ("assembly", "assemblies"),
    "die": ("die", "dies"),
    "component": ("component", "components"),
    "material": ("material", "materials"),
    "packing": ("packing item", "packing items"),
    "drawing": ("drawing", "drawings"),
    "process_spec": ("process specification", "process specifications"),
    "datasheet": ("datasheet", "datasheets"),
    "qualification": ("qualification document", "qualification documents"),
    "material_declaration": ("material declaration", "material declarations"),
    "material_spec": ("material specification", "material specifications"),
}
_ASSEMBLY_WORDS: dict[ChangeKind, str] = {
    "replace": "in",
    "remove": "from",
    "add": "to",
    "revise": "in",
}


@dataclass(frozen=True, slots=True)
class SummaryFact:
    """A phrase written by code. Only the names in it come from the imported data."""

    mark: str
    """`F1`, `F2` and so on, which stands for this fact in the AI paragraph."""
    kind: FactKind
    words: str
    """With `{}` for each name."""
    names: tuple[str, ...] = ()

    def fill(self, show: Callable[[str], str]) -> str:
        """Return the phrase, with each name as `show` returns it."""
        return self.words.format(*map(show, self.names))

    def __str__(self) -> str:
        return self.fill(str)


@dataclass(frozen=True, slots=True)
class PointItem:
    text: str
    """A part number, a document ID, a warning, or a quote with its quotation marks."""
    detail: str | None = None
    """The state of a part that is not released, or the lines of a quote."""


@dataclass(frozen=True, slots=True)
class ReviewPoint:
    """Something the approver should look at. The items are never cut."""

    kind: PointKind
    text: str
    items: tuple[PointItem, ...] = ()


@dataclass(frozen=True, slots=True)
class Assessment:
    import_number: int
    source_name: str | None
    """The base name of the request file, or None if the change was entered as part numbers."""
    complete: bool
    """False if the affected parts and documents are not known."""
    impact: Impact | None
    reading: Reading | None
    facts: tuple[SummaryFact, ...]
    open_questions: tuple[OpenQuestion, ...]
    review_points: tuple[ReviewPoint, ...]
    ai_summary: str | None = None
    """Checked AI wording with the marks of the facts, such as `[F1]`, still in it."""
    pasted: bool = False
    """Whether the request was pasted. Its `source_name` is then not the name of a file."""


def assess_impact(impact: Impact) -> Assessment:
    """Return the assessment of changes that were entered as part numbers."""
    unknown = Fact("not_stated")
    only_adds = all(change.kind == "add" for change in impact.changes)
    questions = ask_about_request(unknown, unknown, unknown, only_adds)
    return _build(impact.import_number, None, impact, None, tuple(questions))


def assess_reading(reading: Reading, source_name: str, pasted: bool = False) -> Assessment:
    """Return the assessment of a written request, also if its impact is not known."""
    base_name = re.split(r"[\\/]", source_name)[-1]
    questions = tuple(reading.open_questions)
    assessment = _build(reading.import_number, base_name, reading.impact, reading, questions)
    return replace(assessment, pasted=pasted)


def count_types(types: Iterable[str]) -> list[tuple[str, int]]:
    """Return each type that occurs with its count, in the order of formats.py."""
    order = (*PART_TYPES, *DOCUMENT_TYPES)
    return sorted(Counter(types).items(), key=lambda item: order.index(item[0]))


def name_type(kind: str, count: int = 2) -> str:
    return _TYPE_NAMES[kind][count != 1]


def _build(
    import_number: int,
    source_name: str | None,
    impact: Impact | None,
    reading: Reading | None,
    questions: tuple[OpenQuestion, ...],
) -> Assessment:
    if impact is not None:
        phrases = list(_describe_impact(impact))
    else:
        phrases = [("change", f"{_count(len(reading.changes), 'change')} found in the request", ())]
    if questions:
        phrases.append(("open_questions", _count(len(questions), "open question"), ()))
    facts = tuple(
        SummaryFact(f"F{number}", *phrase) for number, phrase in enumerate(phrases, start=1)
    )
    points = tuple(_find_points(import_number, impact, reading, questions))
    logger.info(
        "Assessment on import %d: complete: %s, %d open questions, %d points",
        import_number,
        impact is not None,
        len(questions),
        len(points),
    )
    return Assessment(
        import_number=import_number,
        source_name=source_name,
        complete=impact is not None,
        impact=impact,
        reading=reading,
        facts=facts,
        open_questions=questions,
        review_points=points,
    )


def _describe_impact(impact: Impact) -> Iterator[tuple[FactKind, str, tuple[str, ...]]]:
    for change in impact.changes:
        yield "change", *_describe_change(change)

    parts = [item.part for item in impact.affected_parts]
    yield "affected_parts", _describe_total("part", parts, impact.import_number), ()

    goods = [part for part in _all_parts(impact) if part.type == "finished_good"]
    if goods:
        # A changed part is not in the count of affected parts, so say it if one is in here.
        changed = len(goods) > sum(part.type == "finished_good" for part in parts)
        label = "changed or affected" if changed else "affected"
        named = tuple(part.part_number for part in goods[:MAX_NAMED])
        words = f"{label} {name_type('finished_good', len(goods))}: "
        if len(goods) > MAX_NAMED:
            words = f"the first {MAX_NAMED} of {len(goods):,} {words}"
        yield "finished_goods", words + ", ".join(["{}"] * len(named)), named

    documents = impact.affected_documents
    yield "affected_documents", _describe_total("document", documents, impact.import_number), ()


def _describe_change(change: NumberedChange) -> tuple[str, tuple[str, ...]]:
    names = [change.part]
    words = f"{change.kind} {{}}"
    if change.replacement is not None:
        names.append(change.replacement)
        words += " with {}"
    if change.assembly is None:
        words += " everywhere the part is used"
    else:
        names.append(change.assembly)
        words += f" {assembly_word(change.kind)} {{}}"
    return words, tuple(names)


def assembly_word(kind: ChangeKind) -> str:
    """Return the word before the assembly, such as "from" in "remove A from B"."""
    return _ASSEMBLY_WORDS[kind]


def _describe_total(noun: str, items: list, import_number: int) -> str:
    if not items:
        return f"no affected {noun}s found in import {import_number}"
    types = count_types(item.type for item in items)
    listed = ", ".join(f"{count:,} {name_type(kind, count)}" for kind, count in types)
    return f"{_count(len(items), f'affected {noun}')}: {listed}"


def _count(count: int, noun: str) -> str:
    return f"{count:,} {noun}{'' if count == 1 else 's'}" if count else f"no {noun}s"


def _all_parts(impact: Impact) -> list[Part]:
    """Return every changed and affected part once, in ASCII order."""
    parts = {
        part.part_number: part
        for group in (
            impact.removed_parts,
            impact.added_parts,
            impact.revised_parts,
            [item.part for item in impact.affected_parts],
        )
        for part in group
    }
    return [parts[number] for number in sorted(parts)]


def _find_points(
    import_number: int,
    impact: Impact | None,
    reading: Reading | None,
    questions: tuple[OpenQuestion, ...],
) -> Iterator[ReviewPoint]:
    """Apply the fixed rules. Only points with a cause are returned, except for the limits."""
    if questions:
        yield ReviewPoint("open_questions", f"Open questions remain: {len(questions)}")
    if impact is not None:
        yield from _find_impact_points(impact)
    if reading is not None and reading.other_changes:
        yield ReviewPoint(
            "other_changes",
            "Proposed changes that the impact does not cover",
            tuple(PointItem(str(quote), quote.lines) for quote in reading.other_changes),
        )
    if reading is not None and reading.unused_part_numbers:
        yield ReviewPoint(
            "unused_part_numbers",
            "Part numbers in the request that are in no change, so a change may be overlooked",
            tuple(map(PointItem, reading.unused_part_numbers)),
        )
    yield ReviewPoint(
        "limits",
        f"Limits of this check: it uses import {import_number}, does not look at parts below a "
        "changed part, shows one path for each part, and does not judge technical risk",
    )


def _find_impact_points(impact: Impact) -> Iterator[ReviewPoint]:
    parts = _all_parts(impact)
    points: tuple[tuple[PointKind, str, Iterable[PointItem]], ...] = (
        (
            "finished_goods",
            "Finished goods are changed or affected",
            (PointItem(part.part_number) for part in parts if part.type == "finished_good"),
        ),
        (
            "automotive_parts",
            "Automotive parts are changed or affected",
            (PointItem(part.part_number) for part in parts if part.grade == "automotive"),
        ),
        (
            "qualification_documents",
            "Check whether the qualification still applies",
            (
                PointItem(document.document_id)
                for document in impact.affected_documents
                if document.type == "qualification"
            ),
        ),
        (
            "parts_not_released",
            "Parts are not released",
            (
                PointItem(part.part_number, part.lifecycle_state)
                for part in parts
                if part.lifecycle_state != "released"
            ),
        ),
        ("impact_warnings", "Warnings of the impact check", map(PointItem, impact.warnings)),
    )
    for kind, text, found in points:
        items = tuple(found)
        if items:
            yield ReviewPoint(kind, text, items)
