"""The strict format of the model's answer, and the check of its evidence.

The answer is untrusted. It has no field for free text or for an approval, and every quote and
part number in it must be in the text of the request.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict

from change_impact.evidence import Quote, RequestText
from change_impact.impact import ChangeKind

TextStatus = Literal["stated", "unclear", "not_stated"]
FactStatus = Literal["stated", "everywhere", "unclear", "not_stated"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class TextAnswer(_Strict):
    status: TextStatus
    quote: str | None


class PartAnswer(_Strict):
    status: TextStatus
    part_number: str | None
    quote: str | None


class AssemblyAnswer(_Strict):
    status: FactStatus
    part_number: str | None
    quote: str | None


class ChangeAnswer(_Strict):
    kind: ChangeKind
    quote: str
    part: PartAnswer
    replacement: PartAnswer
    assembly: AssemblyAnswer


class ModelAnswer(_Strict):
    changes: list[ChangeAnswer]
    reason: TextAnswer
    effectivity: TextAnswer
    existing_stock: TextAnswer
    other_changes: list[str]


class UnusableAnswerError(Exception):
    """The answer breaks a rule. The message has no text from the request or the answer."""


@dataclass(frozen=True, slots=True)
class Fact:
    status: FactStatus
    part_number: str | None = None
    quote: Quote | None = None


@dataclass(frozen=True, slots=True)
class RequestChange:
    number: int
    kind: ChangeKind
    quote: Quote
    part: Fact
    replacement: Fact
    assembly: Fact


@dataclass(frozen=True, slots=True)
class CheckedAnswer:
    """The answer with every quote found in the original text."""

    changes: list[RequestChange]
    reason: Fact
    effectivity: Fact
    existing_stock: Fact
    other_changes: list[Quote]


def check_answer(answer: ModelAnswer, text: RequestText) -> CheckedAnswer:
    """Find all evidence in the text, or raise UnusableAnswerError if any of it is false."""
    return CheckedAnswer(
        changes=[
            _check_change(number, change, text)
            for number, change in enumerate(answer.changes, start=1)
        ],
        reason=_check_text(answer.reason, text),
        effectivity=_check_text(answer.effectivity, text),
        existing_stock=_check_text(answer.existing_stock, text),
        other_changes=[_find(quote, text.find) for quote in answer.other_changes],
    )


def _check_change(number: int, change: ChangeAnswer, text: RequestText) -> RequestChange:
    if change.kind != "replace" and change.replacement.status != "not_stated":
        raise UnusableAnswerError("a replacement was given for another kind of change")
    return RequestChange(
        number=number,
        kind=change.kind,
        quote=_find(change.quote, text.find),
        part=_check_part(change.part, text),
        replacement=_check_part(change.replacement, text),
        assembly=_check_part(change.assembly, text),
    )


def _check_text(fact: TextAnswer, text: RequestText) -> Fact:
    if fact.status == "not_stated":
        _require_nothing(fact.quote)
        return Fact("not_stated")
    if fact.status == "unclear" and not fact.quote:
        return Fact("unclear")
    return Fact(fact.status, quote=_find(fact.quote, text.find))


def _check_part(fact: PartAnswer | AssemblyAnswer, text: RequestText) -> Fact:
    if fact.status == "stated":
        number = fact.part_number
        if not number:
            raise UnusableAnswerError("a stated part has no part number")
        quote = _find(fact.quote, lambda quote: text.find_with_part(quote, number))
        return Fact("stated", number, quote)
    if fact.status != "unclear":  # a part number with an unclear fact is ignored
        _require_nothing(fact.part_number)
    if fact.status == "not_stated":
        _require_nothing(fact.quote)
        return Fact("not_stated")
    if fact.status == "unclear" and not fact.quote:
        return Fact("unclear")
    return Fact(fact.status, quote=_find(fact.quote, text.find))


def _find(quote: str | None, search: Callable[[str], Quote | None]) -> Quote:
    found = search(quote) if quote else None
    if found is None:
        raise UnusableAnswerError("a quote is missing, or it does not prove the fact")
    return found


def _require_nothing(value: str | None) -> None:
    if value:
        raise UnusableAnswerError("a fact has a value that its status does not allow")
