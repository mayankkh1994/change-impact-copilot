"""Writes the draft assessment as Markdown.

The parts that people read first come first; the full lists follow. Everything that can hold text
from the data, the request or the AI goes through `code_span`, or was checked by code before.
"""

from collections.abc import Callable, Iterable, Iterator
from itertools import groupby

from change_impact.assessment import (
    MAX_NAMED,
    Assessment,
    ReviewPoint,
    SummaryFact,
    assembly_word,
    count_types,
    name_type,
)
from change_impact.evidence import Quote
from change_impact.formats import DOCUMENT_TYPES, PART_TYPES
from change_impact.impact import AffectedPart, NumberedChange
from change_impact.markdown_text import code_span
from change_impact.model_answer import Fact, RequestChange
from change_impact.request_reader import OpenQuestion
from change_impact.storage import Document, Part
from change_impact.summary_wording import fill_marks

Show = Callable[[str], str]
"""Makes text from the data, the request or the AI safe for the format of the document."""

END_MARK = "End of the draft assessment"

# "Everywhere" is here for an added part, because it must be added to one assembly.
_UNKNOWN = {"not_stated": "unstated", "unclear": "unclear", "everywhere": "unclear"}
_FACT_LABELS = {"change": "Proposed change: "}
_NOT_KNOWN = "not known yet. First, the open questions in section 3 need answers."

# Where the document has the full list of a point that names only its first items.
_FULL_LISTS = {
    "finished_goods": "sections 2 and 5 list them all",
    "automotive_parts": "sections 2 and 5 list them all",
    "parts_not_released": "sections 2 and 5 list them all",
    "qualification_documents": "section 6 lists them all",
    "unused_part_numbers": "section 2 lists them all",
}


def describe_assessment(assessment: Assessment) -> str:
    return "\n".join(_lines(assessment)) + "\n"


def _lines(assessment: Assessment) -> Iterator[str]:
    yield from _describe_header(assessment)
    yield from _heading("1. Summary")
    yield from _describe_summary(assessment)
    yield from _heading("2. What is changing and why")
    yield from _describe_changes(assessment)
    yield from _heading("3. What is still missing")
    yield from _describe_questions(assessment.open_questions)
    yield from _heading("4. What the approver should look at")
    for point in assessment.review_points:
        yield from _describe_point(point)
    yield from _heading("5. Affected parts")
    yield from _list_parts(assessment)
    yield from _heading("6. Affected documents")
    yield from _list_documents(assessment)
    yield ""
    yield END_MARK


def _heading(text: str, level: int = 2) -> Iterator[str]:
    """`text` must be fixed words and counts only, so that data can never change a heading."""
    yield ""
    yield f"{'#' * level} {text}"
    yield ""


def _describe_header(assessment: Assessment) -> Iterator[str]:
    yield f"# Draft impact assessment{'' if assessment.complete else ' (incomplete)'}"
    yield ""
    yield "**This is a draft. It must be checked, and it is not a decision.**"
    yield ""
    yield f"- Product data: import {assessment.import_number}"
    if assessment.source_name is None:
        yield "- Source: part numbers entered by the analyst"
    elif assessment.pasted:
        yield "- Source: the pasted text of a change request, read by an AI"
    else:
        yield f"- Source: the change request {code_span(assessment.source_name)}, read by an AI"
    yield ""
    yield f'If the last line is not "{END_MARK}", this document is cut off.'


def _describe_summary(assessment: Assessment) -> Iterator[str]:
    for fact in assessment.facts:
        yield f"- {describe_summary_line(fact, assessment.complete)}"
    if not assessment.complete:
        yield f"- The affected parts and documents are {_NOT_KNOWN}"
    if assessment.ai_summary is not None:
        filled = fill_marks(
            assessment.ai_summary,
            {fact.mark: f"**{fact.fill(code_span)}**" for fact in assessment.facts},
        )
        yield ""
        yield f"AI wording: {filled}"
        yield ""
        yield (
            "An AI worded the paragraph above. Code filled in the facts in bold and checked them, "
            "but not the meaning of the words around them. If the paragraph and the list above it "
            "differ, the list counts."
        )


def describe_summary_line(fact: SummaryFact, complete: bool, show: Show = code_span) -> str:
    """Return a fact as a line of its own. Inside the AI paragraph it stays as it is."""
    words = fact.fill(show)
    label = _FACT_LABELS.get(fact.kind) if complete else None
    return f"{label}{words}" if label else f"{words[0].upper()}{words[1:]}"


def _describe_changes(assessment: Assessment) -> Iterator[str]:
    reading, impact = assessment.reading, assessment.impact
    if reading is not None:
        yield (
            "An AI read the request. Code checked that every quote is in the request, but not "
            "what it means: compare each change with its quote."
        )
        yield ""
        if not reading.changes:
            yield "No change was found in the request."
        for change in reading.changes:
            yield f"- Change {change.number}: {describe_requested_change(change)}"
            yield from _describe_evidence(change)
    else:
        for change in impact.changes:
            yield f"- Change {change.number}: {describe_change(change)}"

    if impact is not None:
        for label, parts in (
            ("Removed", impact.removed_parts),
            ("Added", impact.added_parts),
            ("Revised", impact.revised_parts),
        ):
            if parts:
                yield from _heading(f"{label} parts: {len(parts)}", level=3)
            word = "Current revision" if label == "Revised" else "Revision"
            for part in parts:
                yield from _describe_part(part, word)
    if reading is not None and reading.unused_part_numbers:
        numbers = reading.unused_part_numbers
        yield from _heading(f"Named in the request, but in no change: {len(numbers)}", level=3)
        for number in numbers:
            yield f"- Part number {code_span(number)}"

    yield from _heading("Reason, effectivity and existing stock", level=3)
    if reading is None:
        yield "These were not given with the part numbers. Add them here:"
        yield ""
        only_adds = all(change.kind == "add" for change in impact.changes)
        yield "- Reason: not given"
        yield "- Effectivity: not given"
        yield f"- Existing stock: not given{', and not needed to add a part' if only_adds else ''}"
        return
    yield f"- Reason: {describe_fact(reading.reason)}"
    yield f"- Effectivity: {describe_fact(reading.effectivity)}"
    yield f"- Existing stock: {describe_fact(reading.existing_stock)}"


def describe_change(change: NumberedChange, show: Show = code_span) -> str:
    """Return the change as one phrase. `show` makes a part number safe for the format."""
    replacement = None if change.replacement is None else show(change.replacement)
    place = "everywhere the part is used"
    if change.assembly is not None:
        place = f"{assembly_word(change.kind)} {show(change.assembly)}"
    return _join_change(change.kind, show(change.part), replacement, place)


def describe_requested_change(change: RequestChange, show: Show = code_span) -> str:
    """Return a change that was read from a request, as `describe_change` does."""
    word = assembly_word(change.kind)
    status = change.assembly.status
    if status == "stated":
        place = f"{word} {show(change.assembly.part_number)}"
    elif status == "everywhere" or (change.kind == "revise" and status == "not_stated"):
        place = "everywhere the part is used"
    else:
        place = f"{word} an {_UNKNOWN[status]} assembly"
    replacement = _name_part(change.replacement, show) if change.kind == "replace" else None
    return _join_change(change.kind, _name_part(change.part, show), replacement, place)


def _join_change(kind: str, part: str, replacement: str | None, place: str) -> str:
    return f"{kind} {part}{f' with {replacement}' if replacement else ''} {place}"


def _name_part(fact: Fact, show: Show) -> str:
    if fact.status == "stated":
        return show(fact.part_number)
    return f"an {_UNKNOWN[fact.status]} part"


def _describe_evidence(change: RequestChange) -> Iterator[str]:
    yield f"  - The request says {show_quote(change.quote)}"
    for label, quote in list_other_evidence(change):
        yield f"  - {label}: the request says {show_quote(quote)}"


def list_other_evidence(change: RequestChange) -> Iterator[tuple[str, Quote]]:
    """Return the quotes of the parts that are not in the quote of the change, with a label."""
    shown = str(change.quote)
    for label, fact in (
        ("Part", change.part),
        ("Replacement", change.replacement),
        ("Assembly", change.assembly),
    ):
        if fact.quote is not None and str(fact.quote)[1:-1] not in shown:
            yield label, fact.quote


def describe_fact(fact: Fact, show: Show = code_span) -> str:
    """Return what the request says about the whole change. `show` is for the quote."""
    if fact.quote is None:
        return "unclear" if fact.status == "unclear" else "not stated in the request"
    prefix = "unclear, " if fact.status == "unclear" else ""
    return f"{prefix}{show_quote(fact.quote, show)}"


def show_quote(quote: Quote, show: Show = code_span) -> str:
    return f"{show(str(quote))} ({quote.lines})"


def _describe_questions(questions: tuple[OpenQuestion, ...]) -> Iterator[str]:
    if not questions:
        yield "No open questions were found."
        return
    yield "Ask the requester:"
    yield ""
    for number, question in enumerate(questions, start=1):
        # Only these causes add a part number or a quote to the fixed question.
        may_hold_data = question.cause in ("unknown_part", "unclear")
        shown = f"Question: {code_span(question.question)}" if may_hold_data else question.question
        start = f"{number}. "
        yield f"{start}{shown}"
        if question.message is not None:
            yield f"{' ' * len(start)}- Problem: {code_span(question.message)}"


def _describe_point(point: ReviewPoint) -> Iterator[str]:
    if point.kind == "open_questions":
        yield f"- **{point.text}.** See section 3."
    elif point.kind == "limits":
        yield f"- {point.text}."
    elif point.kind in ("impact_warnings", "other_changes"):
        yield f"- **{point.text}:**"
        label = "Warning" if point.kind == "impact_warnings" else "The request says"
        for item in point.items:
            detail = "" if item.detail is None else f" ({item.detail})"
            yield f"  - {label} {code_span(item.text)}{detail}"
    else:
        named = ", ".join(
            code_span(item.text) + ("" if item.detail is None else f" ({code_span(item.detail)})")
            for item in point.items[:MAX_NAMED]
        )
        if len(point.items) > MAX_NAMED:
            named = (
                f"the first {MAX_NAMED} of {len(point.items):,} are {named}; "
                f"{_FULL_LISTS[point.kind]}"
            )
        elif point.kind == "unused_part_numbers":
            named += "; see section 2"
        yield f"- **{point.text}:** {named}"


def _list_parts(assessment: Assessment) -> Iterator[str]:
    if assessment.impact is None:
        yield f"The affected parts are {_NOT_KNOWN}"
        return
    items = assessment.impact.affected_parts
    if not items:
        yield f"No affected parts were found in import {assessment.import_number}."
        return
    yield (
        f"Total: {len(items):,}. Each path shows why the part is affected: it goes from that part "
        "down to a changed part."
    )
    items = sorted(items, key=lambda item: PART_TYPES.index(item.part.type))  # keeps ASCII order
    counts = dict(count_types(item.part.type for item in items))
    for kind, group in groupby(items, key=lambda item: item.part.type):
        yield from _group_heading(kind, counts[kind])
        for item in group:
            yield from _describe_affected_part(item)


def _list_documents(assessment: Assessment) -> Iterator[str]:
    if assessment.impact is None:
        yield f"The affected documents are {_NOT_KNOWN}"
        return
    items: Iterable[Document] = assessment.impact.affected_documents
    if not items:
        yield f"No affected documents were found in import {assessment.import_number}."
        return
    yield f"Total: {len(items):,}. Each document belongs to an affected or changed part."
    items = sorted(items, key=lambda item: DOCUMENT_TYPES.index(item.type))
    counts = dict(count_types(item.type for item in items))
    for kind, group in groupby(items, key=lambda item: item.type):
        yield from _group_heading(kind, counts[kind])
        for item in group:
            yield from _describe_document(item)


def _group_heading(kind: str, count: int) -> Iterator[str]:
    name = name_type(kind)
    yield from _heading(f"{name[0].upper()}{name[1:]}: {count:,}", level=3)


def _describe_part(part: Part, revision_word: str = "Revision") -> Iterator[str]:
    grade = f"grade {code_span(part.grade)}" if part.grade else "no grade"
    yield f"- Part {code_span(part.part_number)}: {code_span(part.description)}"
    yield (
        f"  - {revision_word} {code_span(part.revision)}, {grade}, "
        f"state {code_span(part.lifecycle_state)}"
    )


def _describe_affected_part(item: AffectedPart) -> Iterator[str]:
    yield from _describe_part(item.part)
    yield f"  - Path: {code_span(' > '.join(item.path))} (change {item.change_number})"


def _describe_document(document: Document) -> Iterator[str]:
    numbers = document.part_numbers
    parts = ", ".join(map(code_span, numbers[:MAX_NAMED]))
    if len(numbers) > MAX_NAMED:
        parts = (
            f"the first {MAX_NAMED} of {len(numbers):,} are {parts}; "
            "the `impact` command lists them all"
        )
    yield f"- Document {code_span(document.document_id)}: {code_span(document.title)}"
    yield f"  - Revision {code_span(document.revision)}, belongs to {parts}"
