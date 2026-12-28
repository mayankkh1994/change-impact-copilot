"""The assessment as structured data (AC1.2, AC2.2, AC2.4, AC2.5, R3, AC11.1)."""

import dataclasses
import json
import logging

import pytest
from conftest import SAMPLE_DATA, product
from live_check import to_expected_format
from sample_answers import (
    NOT_STATED,
    SAMPLE_ANSWERS,
    FakeClient,
    answer,
    change,
    everywhere,
    named,
    request_text,
)

from change_impact.assessment import assess_impact, assess_reading, count_types, name_type
from change_impact.formats import DOCUMENT_TYPES, PART_TYPES
from change_impact.impact import Change, find_impact
from change_impact.request_reader import read_request

ECR_001 = Change("replace", "WB-4201", "WB-4202", "AS-1100")


@pytest.fixture
def assess(sample_import):
    def run(*changes, data=sample_import):
        result = find_impact(data, changes)
        assert result.errors == []
        return assess_impact(result.impact)

    return run


@pytest.fixture
def assess_request(sample_import):
    def run(text, value, name="request.md"):
        result = read_request(text, sample_import, FakeClient(value))
        assert result.error is None
        return assess_reading(result.reading, name)

    return run


def points(assessment):
    return {
        point.kind: [(item.text, item.detail) for item in point.items]
        for point in assessment.review_points
    }


def names(assessment, kind):
    return [text for text, _ in points(assessment)[kind]]


@pytest.mark.parametrize("name", SAMPLE_ANSWERS)
def test_ac1_2_and_ac11_1_from_a_reading(assess_request, name):
    assessment = assess_request(request_text(name), SAMPLE_ANSWERS[name], f"C:\\x/{name}.md")
    expected = json.loads((SAMPLE_DATA / "expected" / f"{name}.json").read_text("utf-8"))
    assert to_expected_format(assessment.reading) == expected
    assert assessment.impact is assessment.reading.impact
    assert assessment.complete == (assessment.impact is not None) == (name != "ECR-002")
    assert (assessment.import_number, assessment.source_name) == (1, f"{name}.md")
    assert list(assessment.open_questions) == assessment.reading.open_questions  # AC2.4
    assert assessment.ai_summary is None


def test_ac11_1_from_part_numbers(assess, capsys):
    assessment = assess(ECR_001)
    assert (assessment.source_name, assessment.reading, assessment.complete) == (None, None, True)
    assert [str(fact) for fact in assessment.facts] == [
        "replace WB-4201 with WB-4202 in AS-1100",
        "3 affected parts: 2 finished goods, 1 assembly",
        "affected finished goods: FG-1001, FG-1002",
        "8 affected documents: 1 drawing, 1 process specification, 2 datasheets, "
        "1 qualification document, 1 material declaration, 2 material specifications",
        "3 open questions",
    ]
    assert [fact.mark for fact in assessment.facts] == ["F1", "F2", "F3", "F4", "F5"]
    assert capsys.readouterr() == ("", "")
    with pytest.raises(dataclasses.FrozenInstanceError):
        assessment.complete = False


def test_ac2_2_questions_for_part_numbers(assess):
    questions = assess(ECR_001).open_questions
    assert [question.field for question in questions] == ["reason", "effectivity", "existing_stock"]
    assert {question.cause for question in questions} == {"not_stated"}
    adds = Change("add", "SB-3001", assembly="AS-2100")
    fields = [question.field for question in assess(adds).open_questions]
    assert fields == ["reason", "effectivity"]
    mixed = assess(adds, Change("revise", "PK-6001")).open_questions
    assert mixed[-1].field == "existing_stock"


def test_ac2_5_a_reading_without_an_impact(assess_request):
    assessment = assess_request(request_text("ECR-002"), SAMPLE_ANSWERS["ECR-002"])
    assert not assessment.complete
    assert [str(fact) for fact in assessment.facts] == [
        "1 change found in the request",
        "5 open questions",
    ]
    assert points(assessment).keys() == {"open_questions", "limits"}
    nothing = assess_request("Synthetic text.", answer())
    assert str(nothing.facts[0]) == "no changes found in the request"


@pytest.mark.parametrize(
    ("change", "words"),
    [
        (Change("replace", "MC-4001", "MC-4002"), "replace MC-4001 with MC-4002 everywhere"),
        (Change("remove", "MC-4001", assembly="AS-2100"), "remove MC-4001 from AS-2100"),
        (Change("add", "SB-3001", assembly="AS-2100"), "add SB-3001 to AS-2100"),
        (Change("revise", "PK-6001"), "revise PK-6001 everywhere the part is used"),
    ],
)
def test_facts_for_each_kind_of_change(assess, change, words):
    assert str(assess(change).facts[0]).startswith(words)


def test_facts_without_affected_parts(assess):
    facts = [str(fact) for fact in assess(Change("revise", "FG-1001")).facts]
    assert facts[1] == "no affected parts found in import 1"
    assert facts[2] == "changed or affected finished good: FG-1001"


def test_facts_with_many_finished_goods(assess):
    goods = [f"FG-{number:04}" for number in range(1200)]
    data = product([(good, "LOW") for good in goods])
    data = dataclasses.replace(
        data,
        parts=[
            dataclasses.replace(part, type="finished_good") if part.part_number != "LOW" else part
            for part in data.parts
        ],
    )
    assessment = assess(Change("revise", "LOW"), data=data)
    [fact] = [fact for fact in assessment.facts if fact.kind == "finished_goods"]
    assert fact.names == tuple(goods[:10])
    assert str(fact).startswith("the first 10 of 1,200 affected finished goods: FG-0000, FG-0001,")
    assert names(assessment, "finished_goods") == goods  # AC11.1: never cut


def test_ac3_1_points_for_ecr_001(assess):
    assessment = assess(ECR_001)
    assert names(assessment, "finished_goods") == ["FG-1001", "FG-1002"]
    assert names(assessment, "automotive_parts") == ["FG-1002"]
    assert names(assessment, "qualification_documents") == ["DOC-005"]
    assert "parts_not_released" not in points(assessment)


def test_ac3_2_a_part_that_is_not_released(assess):
    found = points(assess(Change("replace", "MC-4001", "MC-4002")))
    assert found["parts_not_released"] == [("MC-4002", "in_review")]
    assert found["impact_warnings"] == [
        ('replacement "MC-4002" is not released: its state is in_review', None)
    ]


CLIPS = "Revise PK-6001. Use 5 clips. See DA-4101."


def test_ac3_3_points_with_a_cause(assess, assess_request):
    changed = points(assess(Change("revise", "FG-1002")))  # a changed part counts too
    assert changed["finished_goods"] == changed["automotive_parts"] == [("FG-1002", None)]
    value = answer(change("revise", "Revise PK-6001.", named("PK-6001")), other=["Use 5 clips."])
    found = points(assess_request(CLIPS, value))
    assert found["other_changes"] == [('"Use 5 clips."', "line 1")]
    assert found["unused_part_numbers"] == [("DA-4101", None)]
    assert "open_questions" in found


def test_ac3_3_points_without_a_cause(assess, assess_request):
    data = product([("TOP", "LOW")], [("D-1", "TOP")])
    assert points(assess(Change("revise", "LOW"), data=data)).keys() == {"open_questions", "limits"}
    complete = assess_request(request_text("ECR-001"), SAMPLE_ANSWERS["ECR-001"])
    assert points(complete).keys() == {
        "finished_goods",
        "automotive_parts",
        "qualification_documents",
        "limits",
    }


def test_ac3_3_limits_always_name_the_import(assess, assess_request):
    data = dataclasses.replace(product([("TOP", "LOW")]), number=7)
    assert "import 7" in assess(Change("revise", "LOW"), data=data).review_points[-1].text
    unclear = answer(change("remove", "drop it", NOT_STATED, assembly=everywhere("all")))
    point = assess_request("drop it, all", unclear).review_points[-1]
    assert point.kind == "limits"
    for words in ("import 1", "parts below", "one path for each part", "not judge technical risk"):
        assert words in point.text


def test_every_type_has_a_name():
    types = (*PART_TYPES, *DOCUMENT_TYPES)
    assert len({name_type(kind, count) for kind in types for count in (1, 2)}) == 2 * len(types)
    assert count_types(reversed(types)) == [(kind, 1) for kind in types]


def test_no_product_data_in_the_log(assess, caplog):
    caplog.set_level(logging.INFO)
    assess(ECR_001)
    assert "Assessment on import 1" in caplog.text
    assert "WB-4201" not in caplog.text
