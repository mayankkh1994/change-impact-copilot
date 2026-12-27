"""Readings of written requests, and calls that fail (AC4.3, AC4.4, AC6.3, AC6.5)."""

import json
import re

import pytest
from conftest import SAMPLE_DATA
from sample_answers import (
    ECR_001,
    ECR_002,
    ECR_003,
    NOT_STATED,
    SAMPLE_ANSWERS,
    USAGE,
    answer,
    change,
    named,
    request_text,
)

from change_impact.model_client import ModelError

APPROVAL = re.compile(r"approved|\bsafe\b|risk-free|no risk", re.IGNORECASE)


@pytest.fixture
def read(prepare):
    def run(web, text):
        return web.browser.submit(prepare(web, text), "Send")

    return run


def listed(page, section, kind):
    return [
        next(entry.all("code")).text
        for entry in page.section(section).all("li")
        if entry.attributes.get("id", "").startswith(f"{kind}-")
    ]


@pytest.mark.parametrize("name", ["ECR-001", "ECR-002", "ECR-003"])
def test_ac4_3_the_sample_requests(ready, read, name):
    web = ready(SAMPLE_ANSWERS[name])
    page = read(web, request_text(name))
    expected = json.loads((SAMPLE_DATA / "expected" / f"{name}.json").read_text("utf-8"))
    assert sorted(listed(page, "parts", "part")) == sorted(expected["affected_parts"])
    documents = listed(page, "documents", "document")
    assert sorted(documents) == sorted(expected["affected_documents"])

    reading = web.workspace.list_results()[0].assessment.reading
    changes = page.section("changes").text
    assert "compare each change with its quote" in changes
    for item in reading.changes:
        assert f"The request says {item.quote} ({item.quote.lines})" in changes
    for label, fact in (("Reason", reading.reason), ("Effectivity", reading.effectivity)):
        assert f"{label}: " in changes and str(fact.quote) in changes
    for question in reading.open_questions:
        assert question.question in page.section("questions").text
    assert "read by an AI" in page.text and str(USAGE) in page.text


def test_ac6_1_the_source_of_a_request(ready, read):
    """Pasted text has no file name, but a file can have any name."""
    web = ready(ECR_001, ECR_001)
    text = request_text("ECR-001")
    page = read(web, text)
    source = "the pasted text of a change request, read by an AI"
    assert f"Made with import 1, from {source}." in page.text
    download = web.browser.client.get(page.link("Download the draft")).text
    assert f"- Source: {source}\n" in download

    files = {"file": ("pasted text", text.encode())}
    sending = web.browser.submit(web.browser.get("/"), "Show what will be sent", files=files)
    page = web.browser.submit(sending, "Send")
    assert "from the change request pasted text, read by an AI." in page.text
    download = web.browser.client.get(page.link("Download the draft")).text
    assert "- Source: the change request `pasted text`, read by an AI\n" in download


def test_ac6_3_an_unclear_request(ready, read):
    page = read(ready(ECR_002), request_text("ECR-002"))
    assert page.heading == "Draft impact assessment (incomplete)"
    assert "the affected parts and documents are not known yet" in page.text
    for section in ("parts", "documents"):
        text = page.section(section).text
        assert text == f"Affected {section} The affected {section} are not known yet. " + (
            "First, the open questions need answers."
        )
    assert not re.search(r"(\d+|no|none) affected (part|document)", page.text, re.IGNORECASE)
    assert "Affected parts: " not in page.text and "Affected parts (" not in page.text
    assert not page.has_button("Find")


@pytest.mark.parametrize("name", ["ECR-001", "ECR-002", "ECR-003"])
def test_ac6_5_no_word_of_approval(ready, read, name):
    page = read(ready(SAMPLE_ANSWERS[name]), request_text(name))
    quoted = [item.raw_text for item in page.root.all("span", **{"class": "data"})]
    text = page.root.raw_text
    for quote in quoted:
        text = text.replace(quote, "")
    assert not APPROVAL.search(text)


def test_ac6_5_no_word_of_approval_for_part_numbers(ready, check_wire):
    assert not APPROVAL.search(check_wire(ready()).root.raw_text)


def test_ac6_1_doubts_about_a_reading(ready, read):
    text = "Revise PK-6001. Use 90 mm of wire. See also WB-4201 and WB-4202."
    answered = answer(
        change("revise", "Revise PK-6001", named("PK-6001"), NOT_STATED),
        other=["Use 90 mm of wire."],
    )
    page = read(ready(answered), text)
    warnings = page.section("warnings").text
    assert '"Use 90 mm of wire." (line 1)' in warnings
    assert "a change may have been overlooked" in warnings
    assert '"Use 90 mm of wire." (line 1)' in page.section("points").text
    # 004 AC2.6: all of them are listed with the changes
    changes = page.section("changes").text
    assert "Named in the request, but in no change: 2 WB-4201 WB-4202" in changes


def test_004_ac2_6_more_than_ten_unused_part_numbers(ready, read):
    lines = (SAMPLE_DATA / "parts.csv").read_text().splitlines()[1:]
    numbers = [line.split(",")[0] for line in lines if not line.startswith("PK-6001")]
    page = read(
        ready(answer(change("revise", "Revise PK-6001", named("PK-6001")))),
        "Revise PK-6001. " + " ".join(f"See {number}." for number in numbers),
    )
    heading = f"Named in the request, but in no change: {len(numbers)}"
    assert f"{heading} {' '.join(numbers)}" in page.section("changes").text
    points = page.section("points").text
    assert f"the first 10 of {len(numbers)} are" in points
    assert "the section about the changes lists them all" in points


def test_a_request_without_a_change(ready, read):
    page = read(ready(answer()), request_text("ECR-003"))
    assert "No change was found in the request." in page.section("changes").text
    assert "PK-6001" in page.section("warnings").text  # 003 AC7.2


@pytest.mark.parametrize(
    ("problem", "message"),
    [
        (ModelError("key_refused", "The key was refused."), "The key was refused."),
        (
            ModelError("cut_off", "The answer was cut off.", USAGE, "req_1"),
            f"The answer was cut off. Request ID: req_1 {USAGE}",
        ),
        (answer(change("revise", "not in the text", named("PK-6001"))), "is unusable"),
    ],
)
def test_ac4_4_a_failed_call(ready, read, problem, message):
    web = ready(problem, ECR_003)
    page = read(web, request_text("ECR-003"))
    assert page.status == 502
    assert message in page.text
    assert not web.workspace.list_results()
    again = web.browser.submit(page, "Prepare the same text again")
    assert again.heading == "Check what will be sent"
    assert again.path.startswith("/send/")
    assert len(web.sent()) == 1
    assert web.browser.submit(again, "Send").heading == "Draft impact assessment"
    assert web.sent()[0] == web.sent()[1]


def test_ac4_4_only_a_failed_call_can_be_prepared_again(ready, read, held_checks):
    held_checks.release.set()
    web = ready(ECR_001)
    done = read(web, request_text("ECR-001"))
    job = done.response.history[0].headers["location"]
    assert job.startswith("/results/")
    assert web.browser.post("/jobs/unknown/again").status == 404
