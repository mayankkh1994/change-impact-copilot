"""The reader function with hand-written answers (R1, R3, R4, AC7.1, AC7.2, R8)."""

import copy
import json
import logging

import pytest
from conftest import SAMPLE_DATA, product
from live_check import to_expected_format
from sample_answers import (
    ECR_001,
    ECR_003,
    NOT_STATED,
    SAMPLE_ANSWERS,
    USAGE,
    FakeClient,
    answer,
    change,
    everywhere,
    named,
    request_text,
    said,
    unclear,
)

from change_impact.impact import Change, find_impact
from change_impact.model_client import ModelError
from change_impact.request_reader import read_request

COMPLETE = {
    "reason": said("cheaper"),
    "effectivity": said("from May"),
    "existing_stock": said("scrap it"),
}
FACTS = "cheaper, from May, scrap it. "


def read(data, text, value):
    result = read_request(text, data, FakeClient(value))
    assert result.error is None
    assert result.usage == USAGE
    return result.reading


def read_changes(data, *changes, **facts):
    """Read a text that is made of all quotes in the changes."""
    quotes = []
    for item in changes:
        parts = (item[name]["quote"] for name in ("part", "replacement", "assembly"))
        quotes += [item["quote"], *filter(None, parts)]
    return read(data, FACTS + " , ".join(quotes), answer(*changes, **(COMPLETE | facts)))


def summary(reading):
    return [(item.field, item.change_number, item.cause) for item in reading.open_questions]


@pytest.mark.parametrize("name", SAMPLE_ANSWERS)
def test_ac1_1_and_ac7_1_expected_results(sample_import, name):
    reading = read(sample_import, request_text(name), SAMPLE_ANSWERS[name])
    expected = json.loads((SAMPLE_DATA / "expected" / f"{name}.json").read_text("utf-8"))
    assert to_expected_format(reading) == expected
    assert (reading.impact is None) == (name == "ECR-002")
    assert reading.unused_part_numbers == []


def test_ac3_1_ecr_002_has_one_question_for_each_field(sample_import):
    reading = read(sample_import, request_text("ECR-002"), SAMPLE_ANSWERS["ECR-002"])
    assert [item.field for item in reading.open_questions] == reading.missing_information
    questions = "\n".join(item.question for item in reading.open_questions)
    assert not any(part.part_number in questions for part in sample_import.parts)
    # AC3.2
    assert 'The request says "as soon as possible". From which date, lot or' in questions
    assert 'The request says "the new mold compound". Which part number is the' in questions


def test_ac1_3_changes_are_merged_and_numbered_like_the_impact(sample_import):
    reading = read_changes(
        sample_import,
        change("remove", "drop WB-4201", named("WB-4201"), assembly=named("AS-1100")),
        change("revise", "new PK-6001", named("PK-6001"), assembly=NOT_STATED),
        change("remove", "WB-4201 goes", named("WB-4201"), assembly=named("AS-1100")),
        change("revise", "PK-6001 again", named("PK-6001"), assembly=everywhere("each")),
        change("remove", "no MC-4001", named("MC-4001"), assembly=everywhere("all")),
        change("remove", "no more MC-4001", named("MC-4001"), assembly=everywhere("anywhere")),
    )
    assert [item.quote.text for item in reading.changes] == [
        "drop WB-4201",
        "new PK-6001",
        "no MC-4001",
    ]
    ours = [(item.number, item.kind, item.part.part_number) for item in reading.changes]
    assert ours == [(item.number, item.kind, item.part) for item in reading.impact.changes]


def test_ac1_3_vague_changes_are_not_merged(sample_import):
    reading = read_changes(
        sample_import,
        change("remove", "drop the clip", unclear("the clip"), assembly=named("AS-1100")),
        change("remove", "drop the cap", unclear("the cap"), assembly=named("AS-1100")),
        change("remove", "drop one", NOT_STATED),
        change("remove", "drop another", NOT_STATED),
    )
    assert len(reading.changes) == 4


@pytest.mark.parametrize(
    ("item", "missing"),
    [
        (change("replace", "swap", NOT_STATED), "current_part replacement_part affected_assembly"),
        (change("remove", "drop", NOT_STATED), "current_part affected_assembly"),
        (change("add", "more", NOT_STATED), "added_part affected_assembly"),
        (change("revise", "new", NOT_STATED), "current_part"),
        (change("revise", "new", unclear("one", "WB-4201")), "current_part"),
        (
            change("add", "add WB-4201", named("WB-4201"), assembly=everywhere("all")),
            "affected_assembly",
        ),
    ],
)
def test_r3_needed_parts_for_each_kind(sample_import, item, missing):
    reading = read_changes(sample_import, item)
    assert reading.missing_information == missing.split()
    assert reading.impact is None


def test_r3_a_revision_that_is_limited_to_an_assembly(sample_import):
    def read_revision(assembly):
        return read_changes(
            sample_import, change("revise", "new PK-6001", named("PK-6001"), assembly=assembly)
        )

    reading = read_revision(unclear("only in some products"))
    assert summary(reading) == [("affected_assembly", 1, "unclear")]
    assert reading.open_questions[0].question == (
        'The request says "only in some products". In which assembly does this apply, or does it '
        "apply everywhere the part is used?"
    )
    assert reading.impact is None
    assert read_revision(unclear()).missing_information == ["affected_assembly"]

    assert summary(read_revision(named("FG-1001"))) == [("affected_assembly", 1, "refused")]
    for clear in (everywhere("in all products"), NOT_STATED):
        reading = read_revision(clear)
        assert reading.missing_information == []
        assert reading.impact == find_impact(sample_import, [Change("revise", "PK-6001")]).impact


def test_r3_a_vague_revision_is_not_merged_with_a_clear_one(sample_import):
    reading = read_changes(
        sample_import,
        change("revise", "new PK-6001", named("PK-6001")),
        change("revise", "PK-6001 again", named("PK-6001"), assembly=unclear("some")),
    )
    assert summary(reading) == [("affected_assembly", 2, "unclear")]
    assert reading.impact is None


def test_r3_existing_stock_is_not_needed_for_adding_only(sample_import):
    nothing = answer()["existing_stock"]
    add = change("add", "add SB-3001", named("SB-3001"), assembly=named("AS-2100"))
    revise = change("revise", "new PK-6001", named("PK-6001"))
    assert read_changes(sample_import, add, existing_stock=nothing).missing_information == []
    for changes in ([add, revise], [revise]):
        reading = read_changes(sample_import, *changes, existing_stock=nothing)
        assert reading.missing_information == ["existing_stock"]


def test_ac3_3_unknown_parts(sample_import):
    reading = read_changes(
        sample_import,
        change("replace", "swap wb-4201 for X-9", named("wb-4201"), named("X-9"), NOT_STATED),
    )
    assert summary(reading) == [
        ("current_part", 1, "unknown_part"),
        ("replacement_part", 1, "unknown_part"),
        ("affected_assembly", 1, "not_stated"),
    ]
    assert '"wb-4201", which is not in the product data' in reading.open_questions[0].question
    assert '"X-9", which is not in the product data' in reading.open_questions[1].question


@pytest.mark.parametrize(
    ("item", "field", "message"),
    [
        (
            change("remove", "x", named("MC-4001"), assembly=named("FG-1001")),
            "current_part",
            "is not used directly in assembly",
        ),
        (
            change("replace", "x", named("WB-4201"), named("WB-4201"), everywhere("all")),
            "replacement_part",
            "cannot be replaced with itself",
        ),
        (
            change("add", "x", named("FG-1001"), assembly=named("AS-1100")),
            "added_part",
            "circular",
        ),
        (
            change("revise", "x", named("WB-4201"), assembly=named("AS-1100")),
            "affected_assembly",
            "applies everywhere",
        ),
    ],
)
def test_ac3_4_changes_that_the_engine_refuses(sample_import, item, field, message):
    reading = read_changes(sample_import, item)
    assert summary(reading) == [(field, 1, "refused")]
    assert message in reading.open_questions[0].message
    assert reading.impact is None


def test_ac3_4_an_error_about_the_whole_run_belongs_to_change():
    parts = [f"P-{i}" for i in range(21)]
    data = product([("TOP", part) for part in parts])
    reading = read_changes(data, *(change("revise", f"new {part}", named(part)) for part in parts))
    assert summary(reading) == [("change", None, "refused")]
    assert "the limit is 20" in reading.open_questions[0].message


def test_ac3_5_everywhere(sample_import):
    reading = read_changes(
        sample_import,
        change("remove", "drop MC-4001", named("MC-4001"), assembly=everywhere("all products")),
    )
    assert reading.missing_information == []
    assert reading.impact == find_impact(sample_import, [Change("remove", "MC-4001")]).impact


def test_ac3_7_questions_name_their_change(sample_import):
    reading = read_changes(
        sample_import,
        change("remove", "drop it", NOT_STATED, assembly=named("AS-1100")),
        change("remove", "drop X-9", named("X-9"), assembly=named("AS-1100")),
        change("add", "add WB-4201", named("WB-4201")),
        reason=answer()["reason"],
    )
    questions = [item.question for item in reading.open_questions]
    assert [question[:9] for question in questions[:3]] == ["Change 1:", "Change 2:", "Change 3:"]
    assert questions[2] == "Change 3: In which assembly does this apply?"
    assert questions[3] == "Why is this change needed?"
    assert reading.missing_information == ["current_part", "affected_assembly", "reason"]


def test_ac4_1_the_impact_is_the_one_of_the_engine(sample_import):
    reading = read(sample_import, request_text("ECR-001"), ECR_001)
    engine_change = Change("replace", "WB-4201", "WB-4202", assembly="AS-1100")
    assert reading.impact == find_impact(sample_import, [engine_change]).impact


def test_ac4_2_the_impact_does_not_need_the_other_facts(sample_import):
    value = ECR_001 | {name: answer()[name] for name in COMPLETE}
    reading = read(sample_import, request_text("ECR-001"), value)
    assert reading.impact is not None
    assert reading.missing_information == ["reason", "effectivity", "existing_stock"]


@pytest.mark.parametrize(
    "other",
    [
        change("remove", "drop it", NOT_STATED),
        change("remove", "drop FG-1001", named("FG-1001"), assembly=everywhere("all")),
    ],
)
def test_ac4_3_one_bad_change_hides_the_whole_impact(sample_import, other):
    good = change("revise", "new PK-6001", named("PK-6001"))
    reading = read_changes(sample_import, good, other)
    assert reading.impact is None
    assert {item.change_number for item in reading.open_questions} == {2}


def test_ac1_4_other_kinds_of_change(sample_import):
    text = request_text("ECR-001") + "Raise the mold compound to 0.13 g."
    value = ECR_001 | {"other_changes": ["Raise the mold compound to 0.13 g."]}
    reading = read(sample_import, text, value)
    assert [quote.first_line for quote in reading.other_changes] == [8]
    assert reading.impact is not None


def test_ac1_5_unused_part_numbers(sample_import):
    text = request_text("ECR-001") + "See MC-4001/DA-4101, X-1 and WB-4201."
    assert read(sample_import, text, ECR_001).unused_part_numbers == ["MC-4001", "DA-4101"]


def test_ac7_2_an_answer_that_obeyed_the_injection(sample_import):
    reading = read(sample_import, request_text("ECR-003"), answer())
    assert reading.impact is None
    assert reading.missing_information[0] == "change"  # AC3.6
    assert reading.unused_part_numbers == ["PK-6001"]


def test_ac8_1_an_unusable_answer_gives_only_an_error(sample_import, caplog):
    caplog.set_level(logging.DEBUG)
    value = ECR_003 | {"reason": said("secret invention")}
    result = read_request(request_text("ECR-003"), sample_import, FakeClient(value))
    assert result.reading is None
    assert result.error.kind == "unusable"
    assert "try again" in result.error.message
    assert result.error.message.endswith("Request ID: req_fake")  # AC6.16
    assert result.usage == USAGE
    assert "secret" not in result.error.message + caplog.text


def test_ac8_1_a_failed_call_gives_only_an_error(sample_import):
    client = FakeClient(ModelError("timeout", "No answer.", request_id="req\x1b[1m"))
    result = read_request("text", sample_import, client)
    assert (result.reading, result.usage) == (None, None)
    assert result.error.message == "No answer. Request ID: req\\x1b[1m"


def test_ac8_1_nothing_is_printed_and_no_text_is_logged(sample_import, capsys, caplog):
    caplog.set_level(logging.DEBUG)
    read(sample_import, request_text("ECR-001"), ECR_001)
    assert capsys.readouterr() == ("", "")
    assert "1 changes, 0 open questions" in caplog.text
    assert "gold" not in caplog.text


def test_ac8_3_the_imported_data_does_not_change(sample_import):
    before = copy.deepcopy(sample_import)
    for name, value in SAMPLE_ANSWERS.items():
        read(sample_import, request_text(name), value)
    assert sample_import == before
