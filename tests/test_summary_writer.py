"""The optional AI paragraph without the command line (AC7.1 to AC7.4, AC7.6, AC11.2)."""

import dataclasses
import logging

import pytest
from conftest import product
from sample_answers import SUMMARY_USAGE, WORDED, FakeClient, answer

from change_impact.assessment import assess_impact, assess_reading
from change_impact.impact import Change, find_impact
from change_impact.model_client import ModelError
from change_impact.model_settings import SUMMARY_HIGHEST_INPUT_TOKENS
from change_impact.request_reader import read_request
from change_impact.summary_wording import INSTRUCTIONS
from change_impact.summary_writer import add_ai_summary, describe_sending_summary, list_facts

FACTS = """\
F1: replace WB-4201 with WB-4202 in AS-1100
F2: 3 affected parts: 2 finished goods, 1 assembly
F3: affected finished goods: FG-1001, FG-1002
F4: 8 affected documents: 1 drawing, 1 process specification, 2 datasheets, 1 qualification \
document, 1 material declaration, 2 material specifications
F5: 3 open questions"""


@pytest.fixture
def assessment(sample_import):
    change = Change("replace", "WB-4201", "WB-4202", "AS-1100")
    return assess_impact(find_impact(sample_import, [change]).impact)


def test_ac7_1_and_ac11_2_a_paragraph(assessment, sample_import, capsys, caplog):
    caplog.set_level(logging.INFO)
    client = FakeClient(WORDED)
    result = add_ai_summary(assessment, sample_import, client)
    assert client.facts == [FACTS]
    assert result.assessment == dataclasses.replace(assessment, ai_summary=WORDED)
    assert (result.error, result.usage) == (None, SUMMARY_USAGE)
    assert capsys.readouterr() == ("", "")
    assert "req_fake" in caplog.text
    for secret in ("WB-4201", "proposal", "affected parts:"):
        assert secret not in caplog.text


def test_ac7_2_the_notice(assessment):
    notice = describe_sending_summary(assessment)
    assert "paragraph for the summary:\n  F1: " in notice  # the list follows in the command
    for line in FACTS.splitlines():
        assert f"\n  {line}\n" in notice
    for words in (
        "sent to Anthropic (api.anthropic.com)",
        "claude-opus-5-6",
        "product data: part numbers and counts",
        "30 days",
        "usually about $0.03, at most about $0.23",
    ):
        assert words in notice


@pytest.mark.parametrize("text", [f"{WORDED} It is approved.", "[F1]", "WB-4201"])
def test_ac7_6_a_refused_text(assessment, sample_import, text):
    client = FakeClient(text)
    result = add_ai_summary(assessment, sample_import, client)
    assert result.assessment is assessment
    assert result.error.startswith("The AI's wording was discarded, because it ")
    assert result.error.endswith("Request ID: req_fake")
    assert result.usage == SUMMARY_USAGE  # AC7.8
    assert len(client.facts) == 1


def test_ac7_6_a_failed_call(assessment, sample_import):
    client = FakeClient(ModelError("cut_off", "It was cut off.", SUMMARY_USAGE, "req_9"))
    result = add_ai_summary(assessment, sample_import, client)
    assert result.assessment is assessment
    assert result.error == "It was cut off. Request ID: req_9"
    assert result.usage == SUMMARY_USAGE


def test_nothing_is_sent_without_an_impact_or_with_other_data(assessment, sample_import):
    client = FakeClient()
    reading = read_request("x", sample_import, FakeClient(answer())).reading
    with pytest.raises(ValueError, match="incomplete"):
        add_ai_summary(assess_reading(reading, "x"), sample_import, client)
    with pytest.raises(ValueError, match="not the import"):
        add_ai_summary(assessment, dataclasses.replace(sample_import, number=2), client)
    assert client.facts == []


def test_the_largest_facts_fit_the_highest_cost():
    """20 changes with the longest part numbers, and as many finished goods as are named."""

    def name(start, number):
        return f"{start}{number:063}"

    pairs = [(name("P", i), name("C", i)) for i in range(20)]
    data = product(pairs, more_parts=[name("R", i) for i in range(20)])
    data = dataclasses.replace(
        data, parts=[dataclasses.replace(part, type="finished_good") for part in data.parts]
    )
    changes = [Change("replace", name("C", i), name("R", i), name("P", i)) for i in range(20)]
    facts = list_facts(assess_impact(find_impact(data, changes).impact))
    spare = 700  # for longer counts and more types
    assert 4_000 < len(facts) + spare
    # At most one token for each character of the facts, and one for two in the instructions.
    assert len(facts) + spare + len(INSTRUCTIONS) / 2 <= SUMMARY_HIGHEST_INPUT_TOKENS
