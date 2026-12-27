"""Writes the reading of a change request as text. Quotes and lists are never cut short."""

from collections.abc import Iterator

from change_impact.evidence import Quote
from change_impact.impact_report import describe_impact
from change_impact.model_answer import Fact, RequestChange
from change_impact.problems import escape_text
from change_impact.request_reader import Reading


def describe_reading(reading: Reading) -> str:
    text = "\n".join(_lines(reading)) + "\n"
    if reading.impact is not None:
        text += f"\n{describe_impact(reading.impact)}"
    return text


def list_warnings(reading: Reading) -> list[str]:
    """Return the doubts about the reading and its impact. They are safe to display."""
    warnings = [
        "the request also proposes a change of another kind, which the impact does not cover: "
        f"{_show(quote)}"
        for quote in reading.other_changes
    ]
    warnings += [
        f'the request names part "{escape_text(part)}", but none of the changes found does: '
        "a change may have been overlooked"
        for part in reading.unused_part_numbers
    ]
    if reading.impact is not None:
        warnings += reading.impact.warnings
    return warnings


def _lines(reading: Reading) -> Iterator[str]:
    shown = "not shown" if reading.impact is None else "shown"
    yield f"The impact is {shown}. Open questions: {len(reading.open_questions)}"
    if reading.impact is None:
        yield _explain_no_impact(reading)
    yield f"Checked against import {reading.import_number}"

    yield ""
    yield f"Changes found in the request: {len(reading.changes)}"
    for change in reading.changes:
        yield from _describe_change(change)

    yield ""
    yield f"Reason: {_describe_fact(reading.reason)}"
    yield f"Effectivity: {_describe_fact(reading.effectivity)}"
    yield f"Existing stock: {_describe_fact(reading.existing_stock)}"

    if reading.other_changes:
        yield ""
        yield f"Other changes, not covered by the impact: {len(reading.other_changes)}"
        for quote in reading.other_changes:
            yield f"  {_show(quote)}"

    yield ""
    yield f"Open questions for the requester: {len(reading.open_questions)}"
    for number, question in enumerate(reading.open_questions, start=1):
        yield f"  {number}. {question.question}"
        if question.message is not None:
            yield f"    Problem: {question.message}"

    yield ""
    yield (
        "This is a draft made by an AI. Every quote was found in the request, "
        "but you must check that it means what is shown here."
    )


def _explain_no_impact(reading: Reading) -> str:
    if not reading.changes:
        return "Why: no change was found in the request, so its effect is not known."
    numbers = sorted(
        {
            question.change_number
            for question in reading.open_questions
            if question.change_number is not None
        }
    )
    if not numbers:
        return "Why: the changes were refused, see the open questions."
    listed = ", ".join(map(str, numbers))
    return (
        "Why: the impact is shown only if every change is clear and possible. "
        f"See the open questions about change {listed}."
    )


def _describe_change(change: RequestChange) -> Iterator[str]:
    yield f"  {change.number}. {change.kind}: {_show(change.quote)}"
    yield f"    Part: {_describe_fact(change.part)}"
    if change.kind == "replace":
        yield f"    Replacement: {_describe_fact(change.replacement)}"
    if change.kind != "revise" or change.assembly.status != "not_stated":
        yield f"    Assembly: {_describe_fact(change.assembly)}"


def _describe_fact(fact: Fact) -> str:
    label = {
        "stated": escape_text(fact.part_number or ""),
        "everywhere": "everywhere the part is used",
        "unclear": "unclear",
        "not_stated": "not stated",
    }[fact.status]
    return ", ".join(filter(None, (label, fact.quote and _show(fact.quote))))


def _show(quote: Quote) -> str:
    lines = f"line {quote.first_line}"
    if quote.last_line != quote.first_line:
        lines = f"lines {quote.first_line} to {quote.last_line}"
    return f"{quote} ({lines})"
