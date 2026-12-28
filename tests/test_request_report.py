"""The reading as text (AC1.2, AC1.4, AC1.5, AC2.4, AC4.2 to AC4.4, AC7.5)."""

import pytest
from sample_answers import (
    ECR_001,
    NOT_STATED,
    SAMPLE_ANSWERS,
    FakeClient,
    answer,
    change,
    everywhere,
    named,
    request_text,
    said,
)

from change_impact.impact_report import describe_impact
from change_impact.request_reader import read_request
from change_impact.request_report import describe_reading, list_warnings

ECR_001_OUTPUT = """\
The impact is shown. Open questions: 0
Checked against import 1

Changes found in the request: 1
  1. replace: "In AS-1100, replace WB-4201 with WB-4202." (line 4)
    Part: WB-4201, "replace WB-4201" (line 4)
    Replacement: WB-4202, "with WB-4202" (line 4)
    Assembly: AS-1100, "In AS-1100" (line 4)

Reason: "Reduce material cost." (line 5)
Effectivity: "Lots started on or after 2027-04-01." (line 6)
Existing stock: "Use up gold wire inventory." (line 7)

Open questions for the requester: 0

This is a draft made by an AI. Every quote was found in the request, but you must check that it \
means what is shown here.

Impact on import 1
"""


@pytest.fixture
def read(sample_import):
    def run(text, value):
        result = read_request(text, sample_import, FakeClient(value))
        assert result.error is None
        return result.reading

    return run


def test_ac1_2_full_output(read):
    reading = read(request_text("ECR-001"), ECR_001)
    text = describe_reading(reading)
    assert text.startswith(ECR_001_OUTPUT)
    assert text.endswith(describe_impact(reading.impact))  # AC4.1
    assert list_warnings(reading) == []


def test_ac4_4_and_ac3_6_no_impact(read):
    lines = describe_reading(read(request_text("ECR-002"), SAMPLE_ANSWERS["ECR-002"])).splitlines()
    assert lines[0] == "The impact is not shown. Open questions: 5"
    assert "about change 1." in lines[1]
    assert "  1. Which part number is being replaced, removed or revised?" in lines
    assert 'Effectivity: unclear, "as soon as possible" (line 3)' in lines
    assert "Existing stock: not stated" in lines

    text = describe_reading(read(request_text("ECR-003"), answer()))
    assert text.startswith("The impact is not shown. Open questions: 4\nWhy: no change was found")
    assert "no affected" not in text


@pytest.mark.parametrize("name", SAMPLE_ANSWERS)
def test_ac2_4_and_ac7_1_a_draft_and_never_approved(read, name):
    text = describe_reading(read(request_text(name), SAMPLE_ANSWERS[name]))
    assert "Every quote was found in the request, but you must check" in text
    assert "approved" not in text.lower()


def test_ac4_2_questions_come_before_the_impact(read):
    value = ECR_001 | {"reason": answer()["reason"]}
    text = describe_reading(read(request_text("ECR-001"), value))
    assert text.startswith("The impact is shown. Open questions: 1\n")
    assert text.index("Why is this change needed?") < text.index("Impact on import 1")


def test_ac4_3_says_which_changes_are_in_the_way(read):
    value = answer(
        change("revise", "new PK-6001", named("PK-6001")),
        change("remove", "drop it", NOT_STATED, assembly=everywhere("all")),
        change("remove", "drop MC-4001", named("MC-4001"), assembly=named("FG-1001")),
        change("remove", "drop X-1", named("X-1"), assembly=everywhere("all")),
    )
    text = describe_reading(
        read("new PK-6001, drop it, drop MC-4001 FG-1001, drop X-1, all", value)
    )
    assert "about change 2, 4.\n" in text
    assert "Assembly: everywhere the part is used, " in text
    assert "Impact on" not in text


def test_ac3_4_shows_the_message_of_the_engine(read):
    value = answer(change("remove", "drop", named("MC-4001"), assembly=named("FG-1001")))
    text = describe_reading(read("drop MC-4001 in FG-1001", value))
    assert '    Problem: part "MC-4001" is not used directly in assembly "FG-1001"' in text


def test_ac1_4_and_ac1_5_and_ac4_1_warnings(read):
    text = "Replace MC-4001 by MC-4002 everywhere. Use 5 clips. See DA-4101."
    value = answer(
        change(
            "replace",
            "Replace MC-4001 by MC-4002",
            named("MC-4001"),
            named("MC-4002"),
            everywhere("everywhere"),
        ),
        other=["Use 5 clips."],
    )
    reading = read(text, value)
    assert list_warnings(reading) == [
        "the request also proposes a change of another kind, which the impact does not cover: "
        '"Use 5 clips." (line 1)',
        'the request names part "DA-4101", but none of the changes found does: '
        "a change may have been overlooked",
        *reading.impact.warnings,
    ]
    assert len(reading.impact.warnings) == 1
    assert 'not covered by the impact: 1\n  "Use 5 clips." (line 1)\n' in describe_reading(reading)


def test_ac7_5_hostile_characters_are_escaped(read):
    hostile = "a\x1b[2J\u202e\nb\x07"
    value = answer(
        change("remove", hostile, NOT_STATED, assembly=NOT_STATED),
        reason=said(hostile),
        effectivity=said(hostile, "unclear"),
        other=[hostile],
    )
    reading = read(hostile, value)
    shown = describe_reading(reading) + "\n".join(list_warnings(reading))
    assert shown.replace("\n", "").isprintable()
    assert shown.count('"a\\x1b[2J\\u202e b\\x07"') == 6
    assert "(lines 1 to 2)" in shown


def test_quotes_are_shown_in_full(read):
    long = "word " * 1000 + "end"
    assert f'Reason: "{long}"' in describe_reading(read(long, answer(reason=said(long))))
