"""Writes the result of an impact check as text. The list of lines is never cut short."""

from collections.abc import Iterator, Sequence

from change_impact.impact import Impact, NumberedChange
from change_impact.problems import escape_text, show_value
from change_impact.storage import Document, Part


def describe_impact(impact: Impact) -> str:
    return "\n".join(_lines(impact)) + "\n"


def _lines(impact: Impact) -> Iterator[str]:
    yield f"Impact on import {impact.import_number}"
    yield ""
    yield f"Changes: {len(impact.changes)}"
    for change in impact.changes:
        yield f"  {change.number}. {_describe_change(change)}"

    for title, parts in (
        ("Removed parts", impact.removed_parts),
        ("Added parts", impact.added_parts),
        ("Revised parts", impact.revised_parts),
    ):
        yield from _heading(title, parts)
        for part in parts:
            yield f"  {_describe_part(part)}"

    yield from _heading("Affected parts", impact.affected_parts)
    for item in impact.affected_parts:
        yield f"  {_describe_part(item.part)}"
        path = " > ".join(map(escape_text, item.path))
        yield f"    Path: {path} (change {item.change_number})"

    yield from _heading("Affected documents", impact.affected_documents)
    for document in impact.affected_documents:
        yield f"  {_describe_document(document)}"
        yield f"    Parts: {', '.join(map(escape_text, document.part_numbers))}"


def _heading(title: str, items: Sequence) -> Iterator[str]:
    yield ""
    yield f"{title}: {len(items)}"
    if not items:
        yield f"  There are no {title.lower()}."


def _describe_change(change: NumberedChange) -> str:
    # The part numbers are known here, so they are not cut.
    text = f"{change.kind} {escape_text(change.part)}"
    if change.replacement is not None:
        text += f" with {escape_text(change.replacement)}"
    if change.assembly is not None:
        text += f" in {escape_text(change.assembly)}"
    return f"{text} (start part {escape_text(change.start_part)})"


def _describe_part(part: Part) -> str:
    return (
        f"{escape_text(part.part_number)}, revision {escape_text(part.revision)}, "
        f"{show_value(part.description)}, {escape_text(part.lifecycle_state)}"
    )


def _describe_document(document: Document) -> str:
    return (
        f"{escape_text(document.document_id)}, revision {escape_text(document.revision)}, "
        f"{show_value(document.title)}"
    )
