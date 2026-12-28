"""The strict format of the answer and the check of its evidence (AC2.2, AC2.3, AC6.15, AC7.3)."""

import copy

import pytest
from pydantic import ValidationError
from sample_answers import (
    ECR_001,
    NOT_STATED,
    SAMPLE_ANSWERS,
    answer,
    change,
    everywhere,
    named,
    request_text,
    said,
    unclear,
)

from change_impact.evidence import RequestText
from change_impact.model_answer import Fact, ModelAnswer, UnusableAnswerError, check_answer

TEXT = "Remove X-1 everywhere. Old stock: scrap X-12."


def check(value, text=TEXT):
    return check_answer(ModelAnswer.model_validate(value), RequestText(text, {"X-1"}))


def remove(part=None, assembly=NOT_STATED, replacement=NOT_STATED, quote="Remove X-1"):
    return answer(change("remove", quote, part or named("X-1"), replacement, assembly))


@pytest.mark.parametrize("name", SAMPLE_ANSWERS)
def test_sample_answers_are_usable(name):
    checked = check(SAMPLE_ANSWERS[name], request_text(name))
    assert len(checked.changes) == 1
    assert checked.reason.status == "stated"


def test_ac1_2_facts_have_their_lines():
    checked = check(ECR_001, request_text("ECR-001"))
    [found] = checked.changes
    assert (found.part.part_number, found.part.quote.first_line) == ("WB-4201", 4)
    assert (found.replacement.part_number, found.assembly.part_number) == ("WB-4202", "AS-1100")
    assert [checked.reason.quote.first_line, checked.existing_stock.quote.first_line] == [5, 7]


@pytest.mark.parametrize(
    "value",
    [
        pytest.param(remove(quote="Remove X-2"), id="ac2_2_false_change_quote"),
        pytest.param(remove(quote=""), id="ac2_2_empty_change_quote"),
        pytest.param(remove(named("X-1", "Delete X-1")), id="ac2_2_false_part_quote"),
        pytest.param(remove(named("X-1") | {"quote": None}), id="ac2_2_part_without_quote"),
        pytest.param(remove(named("X-1") | {"part_number": None}), id="part_without_number"),
        pytest.param(remove(named("X-1", "scrap X-12")), id="ac2_3_longer_number"),
        pytest.param(remove(named("X-1", "scrap X-1")), id="ac2_3_cut_number"),
        pytest.param(remove(named("X-1", "Remove X-")), id="ac2_3_quote_cuts_the_number_off"),
        pytest.param(remove(named("X-1", "everywhere")), id="ac2_3_number_outside_its_quote"),
        pytest.param(remove(NOT_STATED | {"quote": "Remove"}), id="not_stated_with_quote"),
        pytest.param(remove(NOT_STATED | {"part_number": "X-1"}), id="not_stated_with_number"),
        pytest.param(remove(unclear("the part")), id="ac2_2_false_unclear_quote"),
        pytest.param(remove(assembly=everywhere("in all")), id="ac2_2_false_everywhere_quote"),
        pytest.param(remove(assembly=everywhere(None)), id="everywhere_without_quote"),
        pytest.param(
            remove(assembly=everywhere("everywhere") | {"part_number": "X-1"}),
            id="everywhere_with_number",
        ),
        pytest.param(remove(replacement=named("X-1")), id="replacement_for_another_kind"),
        pytest.param(remove(replacement=unclear()), id="unclear_replacement_for_another_kind"),
        pytest.param(answer(reason=said("cheaper")), id="ac2_2_false_reason"),
        pytest.param(answer(reason=said(None)), id="ac2_2_reason_without_quote"),
        pytest.param(answer(effectivity=said("soon", "unclear")), id="ac2_2_false_effectivity"),
        pytest.param(answer(existing_stock=said("scrap", "not_stated")), id="stock_with_quote"),
        pytest.param(answer(other=["Quantity 5"]), id="ac2_2_false_other_change"),
        pytest.param(answer(other=[""]), id="ac2_2_empty_other_change"),
    ],
)
def test_ac6_15_one_false_fact_refuses_the_whole_answer(value):
    with pytest.raises(UnusableAnswerError) as refused:
        check(value)
    assert "X-1" not in str(refused.value)


def test_unclear_facts_and_everywhere_are_usable():
    value = remove(unclear("scrap X-12", part_number="X-9"), everywhere("everywhere"))
    [found] = check(value).changes
    assert found.part == Fact("unclear", None, found.part.quote)
    assert found.assembly.status == "everywhere"
    assert check(remove(unclear())).changes[0].part == Fact("unclear")


def broken(edit):
    value = copy.deepcopy(ECR_001)
    edit(value)
    return value


@pytest.mark.parametrize(
    "value",
    [
        pytest.param(broken(lambda v: v.update(approved=True)), id="ac7_3_approved"),
        pytest.param(
            broken(lambda v: v["changes"][0].update(note="x")), id="ac7_3_extra_in_change"
        ),
        pytest.param(broken(lambda v: v["reason"].update(note="x")), id="ac7_3_extra_in_fact"),
        pytest.param(broken(lambda v: v.pop("reason")), id="missing_field"),
        pytest.param(broken(lambda v: v["reason"].pop("quote")), id="missing_quote"),
        pytest.param(broken(lambda v: v["changes"][0].update(kind="approve")), id="unknown_kind"),
        pytest.param(broken(lambda v: v["reason"].update(status="maybe")), id="unknown_status"),
        pytest.param(
            broken(lambda v: v["reason"].update(status="everywhere")), id="everywhere_as_reason"
        ),
        pytest.param(broken(lambda v: v.update(changes=None)), id="changes_not_a_list"),
        pytest.param(broken(lambda v: v.update(other_changes=[1])), id="quote_not_text"),
    ],
)
def test_ac7_3_strict_format(value):
    with pytest.raises(ValidationError):
        ModelAnswer.model_validate(value)
