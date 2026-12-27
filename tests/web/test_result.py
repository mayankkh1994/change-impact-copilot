"""The result page of a check by part numbers (AC6.1, AC6.2, AC6.4)."""

import pytest
from conftest import BOM_HEADER, DOCUMENTS_HEADER, PARTS_HEADER, csv_text, link

from change_impact.importer import import_files
from web.conftest import WIRE

SECTIONS = ["summary", "changes", "questions", "warnings", "points", "parts", "documents"]


def test_ac6_1_the_order_and_the_contents(ready, check_wire):
    web = ready()
    page = check_wire(web)
    assert [section.attributes["id"] for section in page.main.all("section")] == SECTIONS
    before, _, _ = page.text.partition("Summary")
    assert "This is a draft. It must be checked, and it is not a decision." in before
    assert "Made with import 1, from part numbers entered by the analyst" in before

    assessment = web.workspace.list_results()[0].assessment
    lines = [item.text for item in page.section("summary").all("li")]
    words = [str(fact) for fact in assessment.facts]
    assert lines[1:] == [text[0].upper() + text[1:] for text in words[1:]]
    assert lines[0] == f"Proposed change: {words[0]}"
    assert lines[2] == "Affected finished goods: FG-1001, FG-1002"
    assert words[2].startswith("affected")  # as it is sent, and stands in the AI paragraph
    changes = page.section("changes").text
    assert "Change 1: replace WB-4201 with WB-4202 in AS-1100" in changes
    assert "Removed parts: 1 WB-4201" in changes and "Added parts: 1 WB-4202" in changes
    for name in ("Reason", "Effectivity", "Existing stock"):
        assert f"{name}: not given" in changes
    asked = [item.text for item in page.section("questions").all("li")]
    assert asked == [question.question for question in assessment.open_questions]
    points = page.section("points").text
    for point in assessment.review_points:
        assert point.text in points
    assert "Finished goods are changed or affected: FG-1001, FG-1002" in points


def test_ac6_1_warnings(ready):
    web = ready()
    fields = {"kind-1": "replace", "part-1": "MC-4001", "replacement-1": "MC-4002"}
    page = web.browser.submit(web.browser.get("/"), "Find what is affected", fields)
    warning = 'Replacement "MC-4002" is not released'
    assert warning in page.section("warnings").text
    assert "Parts are not released: MC-4002 (" in page.section("points").text
    assert "not released:" in page.section("changes").text  # in words, not only as a colour


def test_ac6_2_entries(ready, check_wire):
    page = check_wire(ready())
    parts = {
        entry.attributes["id"]: entry.text
        for entry in page.section("parts").all("li")
        if entry.attributes.get("id")
    }
    assert parts["part-2"] == (
        "FG-1002 Sensor controller QFN48 automotive Finished good, revision A, grade automotive, "
        "released Path: FG-1002 > AS-1100 > WB-4201 (change 1)"
    )
    documents = {
        entry.attributes["id"]: entry.text
        for entry in page.section("documents").all("li")
        if entry.attributes.get("id")
    }
    assert len(documents) == 8
    for line in documents.values():
        assert "revision" in line and "Belongs to" in line
    headings = [heading.text for heading in page.section("parts").all("h3")]
    assert headings == ["Finished goods: 2", "Assemblies: 1"]


def test_ac6_4_nothing_is_affected(ready):
    web = ready()
    fields = {"kind-1": "revise", "part-1": "FG-1001"}
    page = web.browser.submit(web.browser.get("/"), "Find what is affected", fields)
    assert page.section("parts").text == "Affected parts No affected parts were found in import 1."
    assert "no effect" not in page.text


def test_ac6_4_no_documents(start_app, tmp_path):
    files = {
        "parts": csv_text(PARTS_HEADER, ["A,A,Test,assembly,,released", "B,A,T,die,,released"]),
        "bom": csv_text(BOM_HEADER, [link("A", "B")]),
        "documents": csv_text(DOCUMENTS_HEADER, []),
    }
    for name, text in files.items():
        (tmp_path / name).write_text(text)
    web = start_app()
    import_files(*(tmp_path / name for name in files), web.database)
    page = web.browser.submit(
        web.browser.get("/"), "Find what is affected", {"kind-1": "revise", "part-1": "B"}
    )
    assert "No affected documents were found in import 1." in page.section("documents").text
    assert "Assemblies: 1" in page.section("parts").text


@pytest.mark.parametrize("kind", ["add", "replace"])
def test_ac6_1_adding_a_part_needs_no_stock_answer(ready, kind):
    web = ready()
    fields = {"kind-1": "add", "part-1": "PK-6001", "assembly-1": "AS-1100"} | (
        {} if kind == "add" else {f"{name[:-1]}2": value for name, value in WIRE.items()}
    )
    page = web.browser.submit(web.browser.get("/"), "Find what is affected", fields)
    assert ("not needed to add a part" in page.text) == (kind == "add")
    assert ("existing stock: use up" in page.section("questions").text) == (kind != "add")
