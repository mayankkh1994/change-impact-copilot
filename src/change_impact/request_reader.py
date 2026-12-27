"""Reads a written change request: what changes, what is missing, and what it affects.

The model only finds and quotes facts. This module, which is code only, checks them, decides
what is missing and whether the impact is shown. It does not print and does not open a database.
"""

import logging
from collections.abc import Iterator, Set
from dataclasses import dataclass, replace
from typing import Literal

from change_impact.evidence import Quote, RequestText
from change_impact.impact import Change, ChangeKind, Impact, find_impact
from change_impact.model_answer import (
    CheckedAnswer,
    Fact,
    RequestChange,
    UnusableAnswerError,
    check_answer,
)
from change_impact.model_client import ErrorKind, ModelClient, ModelError, Usage
from change_impact.problems import escape_text, show_text
from change_impact.storage import ImportData

logger = logging.getLogger(__name__)

RequestField = Literal[
    "change",
    "current_part",
    "added_part",
    "replacement_part",
    "affected_assembly",
    "reason",
    "effectivity",
    "existing_stock",
]
Cause = Literal["not_stated", "unclear", "unknown_part", "refused"]

# In the order of `missing_information`.
_QUESTIONS: dict[RequestField, str] = {
    "change": "What exactly should change? Please name the part numbers.",
    "current_part": "Which part number is being replaced, removed or revised?",
    "added_part": "Which part number should be added?",
    "replacement_part": "Which part number is the replacement?",
    "affected_assembly": "In which assembly does this apply, or does it apply everywhere the part "
    "is used?",
    "reason": "Why is this change needed?",
    "effectivity": "From which date, lot or shipment does the change apply?",
    "existing_stock": "What should happen to the existing stock: use up, rework, return or scrap?",
}
_SHORT_ASSEMBLY_QUESTION = "In which assembly does this apply?"

_NEEDED_FACTS: dict[ChangeKind, tuple[str, ...]] = {
    "replace": ("part", "replacement", "assembly"),
    "remove": ("part", "assembly"),
    "add": ("part", "assembly"),
    "revise": ("part",),
}


@dataclass(frozen=True, slots=True)
class OpenQuestion:
    """Something the requester must answer. `message` and `question` are safe to display."""

    field: RequestField
    change_number: int | None
    cause: Cause
    message: str | None
    """The reason of the impact engine, if it refused the change."""
    question: str


@dataclass(frozen=True, slots=True)
class Reading:
    """What the request says. This is a draft: the analyst must check it."""

    import_number: int
    changes: list[RequestChange]
    reason: Fact
    effectivity: Fact
    existing_stock: Fact
    other_changes: list[Quote]
    """Proposed changes that the impact does not cover."""
    open_questions: list[OpenQuestion]
    missing_information: list[RequestField]
    unused_part_numbers: list[str]
    """Imported parts that the text names, but no change does. A change may be overlooked."""
    impact: Impact | None


@dataclass(frozen=True, slots=True)
class ReadError:
    """The reason why there is no reading. `message` is safe to display."""

    kind: ErrorKind
    message: str


@dataclass(frozen=True, slots=True)
class ReadResult:
    """Either a reading or an error, and the tokens used if they are known."""

    reading: Reading | None
    error: ReadError | None
    usage: Usage | None


def read_request(text: str, data: ImportData, client: ModelClient) -> ReadResult:
    """Read a change request with the model, and check it against the imported data.

    This sends the text to the model without asking. The caller must first show the notice from
    `model_settings.describe_sending` and get the user's agreement.
    """
    try:
        reply = client.read(text)
    except ModelError as error:
        return _fail(error)

    known = {part.part_number for part in data.parts}
    source = RequestText(text, known)
    try:
        answer = check_answer(reply.answer, source)
    except UnusableAnswerError as error:
        message = (
            f"The AI's answer is unusable: {error}. Nothing from it is shown. Please try again."
        )
        return _fail(ModelError("unusable", message, reply.usage, reply.request_id))

    reading = _build_reading(answer, source, data, known)
    logger.info(
        "Request read on import %d: %d changes, %d open questions, impact found: %s, request %s",
        reading.import_number,
        len(reading.changes),
        len(reading.open_questions),
        reading.impact is not None,
        show_text(reply.request_id or "unknown"),
    )
    return ReadResult(reading, None, reply.usage)


def _fail(error: ModelError) -> ReadResult:
    message = error.message
    request_id = show_text(error.request_id or "unknown")
    if error.request_id:
        message += f" Request ID: {request_id}"
    logger.info("Request not read: %s, request %s", error.kind, request_id)
    return ReadResult(None, ReadError(error.kind, message), error.usage)


def _build_reading(
    answer: CheckedAnswer, source: RequestText, data: ImportData, known: Set[str]
) -> Reading:
    changes = _merge(answer.changes)
    questions = list(_ask_about_changes(changes, known))
    impact = None
    if not questions:
        result = find_impact(data, [_to_engine(change) for change in changes])
        impact = result.impact
        for error in result.errors:
            change = None if error.change_number is None else changes[error.change_number - 1]
            field = "change" if error.field is None else _field_of(change, error.field)
            questions.append(_ask(field, "refused", change, changes, message=error.message))
    only_adds = bool(changes) and all(change.kind == "add" for change in changes)
    questions += ask_about_request(
        answer.reason, answer.effectivity, answer.existing_stock, only_adds
    )

    named = {
        fact.part_number
        for change in changes
        for fact in (change.part, change.replacement, change.assembly)
    }
    missing = {question.field for question in questions}
    return Reading(
        import_number=data.number,
        changes=changes,
        reason=answer.reason,
        effectivity=answer.effectivity,
        existing_stock=answer.existing_stock,
        other_changes=answer.other_changes,
        open_questions=questions,
        missing_information=[field for field in _QUESTIONS if field in missing],
        unused_part_numbers=[part for part in source.list_known_parts() if part not in named],
        impact=impact,
    )


def _merge(changes: list[RequestChange]) -> list[RequestChange]:
    """Keep the first of the changes that are the same, and number them from 1.

    Complete changes are the same here exactly if they are the same for the impact engine, which
    also leaves out repeats. The numbers of both therefore match.
    """
    kept: dict[tuple, RequestChange] = {}
    for change in changes:
        kept.setdefault(_identity(change), change)
    return [replace(change, number=number) for number, change in enumerate(kept.values(), start=1)]


def _identity(change: RequestChange) -> tuple:
    identity: list = [change.kind]
    for name in ("part", "replacement", "assembly"):
        fact = getattr(change, name)
        if fact.status == "stated":
            identity.append(fact.part_number)
        elif name in _NEEDED_FACTS[change.kind] or fact.status == "unclear":
            # Two vague descriptions can mean two parts.
            identity.append((fact.status, fact.quote if fact.status == "unclear" else None))
        else:
            identity.append(None)
    if not any(isinstance(value, str) for value in identity[1:]):
        identity.append(change.quote)  # nothing shows that these are the same
    return tuple(identity)


def _to_engine(change: RequestChange) -> Change:
    return Change(
        change.kind,
        change.part.part_number,
        change.replacement.part_number,
        change.assembly.part_number,
    )


def _field_of(change: RequestChange, name: str) -> RequestField:
    if name == "part":
        return "added_part" if change.kind == "add" else "current_part"
    return "replacement_part" if name == "replacement" else "affected_assembly"


def _ask_about_changes(changes: list[RequestChange], known: Set[str]) -> Iterator[OpenQuestion]:
    if not changes:
        yield _ask("change", "not_stated")
    for change in changes:
        for name in ("part", "replacement", "assembly"):
            fact: Fact = getattr(change, name)
            if fact.status == "stated":
                cause = None if fact.part_number in known else "unknown_part"
            elif name not in _NEEDED_FACTS[change.kind]:
                # A revision needs no assembly, but a vague limit to one must not be ignored.
                cause = "unclear" if fact.status == "unclear" else None
            elif fact.status == "everywhere":
                # A part is added to one assembly, so "everywhere" does not answer the question.
                cause = "unclear" if change.kind == "add" else None
            else:
                cause = fact.status
            if cause is not None:
                yield _ask(_field_of(change, name), cause, change, changes, fact=fact)


def ask_about_request(
    reason: Fact, effectivity: Fact, existing_stock: Fact, only_adds: bool
) -> Iterator[OpenQuestion]:
    """Ask for what is missing about the whole change. Only adding parts needs no stock answer."""
    for field, fact in (
        ("reason", reason),
        ("effectivity", effectivity),
        ("existing_stock", existing_stock),
    ):
        if fact.status != "stated" and not (field == "existing_stock" and only_adds):
            yield _ask(field, fact.status, fact=fact)


def _ask(
    field: RequestField,
    cause: Cause,
    change: RequestChange | None = None,
    changes: list[RequestChange] | None = None,
    fact: Fact | None = None,
    message: str | None = None,
) -> OpenQuestion:
    """Write a question from the fixed templates. Only a quote or a part number is added."""
    question = _QUESTIONS[field]
    if field == "affected_assembly" and change.kind == "add":
        question = _SHORT_ASSEMBLY_QUESTION
    if cause == "unknown_part":
        named = escape_text(fact.part_number)
        question = f'The request names "{named}", which is not in the product data. {question}'
    elif cause == "unclear" and fact.quote is not None:
        question = f"The request says {fact.quote}. {question}"
    if change is not None and len(changes) > 1:
        question = f"Change {change.number}: {question}"
    return OpenQuestion(field, None if change is None else change.number, cause, message, question)
