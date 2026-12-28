"""The form for part numbers (R3, AC14.2)."""

import json

import pytest
from conftest import SAMPLE_DATA

from web.conftest import WIRE


def submit(web, changes, page=None):
    return web.browser.submit(page or web.browser.get("/"), "Find what is affected", changes)


def error_links(page):
    box = page.root.one("div", id="errors")
    return {link.attributes["href"]: link.text for link in box.all("a")}


def test_ac3_1_the_sample_change_without_a_key(ready, no_network):
    web = ready(key=None)
    page = submit(web, WIRE)
    expected = json.loads((SAMPLE_DATA / "expected" / "ECR-001.json").read_text("utf-8"))
    assert sorted(shown_part_numbers(page)) == sorted(expected["affected_parts"])
    documents = [
        entry.all("code").__next__().text
        for entry in page.section("documents").all("li")
        if entry.attributes.get("id", "").startswith("document-")
    ]
    assert sorted(documents) == sorted(expected["affected_documents"])
    assert not web.sent()


def shown_part_numbers(page):
    return [
        next(entry.all("code")).text
        for entry in page.section("parts").all("li")
        if entry.attributes.get("id", "").startswith("part-")
    ]


def test_ac3_2_twenty_changes_with_empty_rows_between(ready):
    web = ready()
    start = web.browser.get("/")
    assert len(list(start.main.all("fieldset"))) == 20
    hidden = [box for box in start.main.all("details") if box.one("summary").text[:4] == "More"]
    assert len(list(hidden[0].all("fieldset"))) == 17  # assumption 7
    assert "open" not in hidden[0].attributes
    numbers = [line.split(",")[0] for line in (SAMPLE_DATA / "parts.csv").read_text().split()]
    known = [number for number in numbers if "-" in number][:13]
    fields = {}
    for row, number in enumerate(known, start=1):
        fields |= {f"kind-{row}": "revise", f"part-{row}": number}
    fields |= {"kind-15": "remove", "part-15": " WB-4201 ", "assembly-15": "AS-1100"}
    fields |= {"kind-20": "add", "part-20": "PK-6001", "assembly-20": "AS-1100", "part-16": "  "}
    page = submit(web, fields)
    assert page.heading == "Draft impact assessment", page.text
    assert "Change 15: add PK-6001 to AS-1100" in page.section("changes").text
    assert "Change 14: remove WB-4201 from AS-1100" in page.section("changes").text


def test_ac3_3_and_ac14_2_errors_name_the_row_and_keep_the_input(ready):
    web = ready()
    fields = {
        "kind-2": "replace",
        "part-2": "WB-4201",
        "replacement-2": "WB-4202",
        "kind-3": "replace",
        "part-3": "WB-4201",
        "replacement-3": "WB-4202",
        "kind-5": "revise",
        "part-5": "NO-1",
        "kind-7": "revise",
        "part-7": "NO-1",
        "kind-9": "remove",
        "part-9": "WB-4201",
        "assembly-9": "NO-2",
    }
    page = submit(web, fields)
    assert page.status == 422
    links = error_links(page)
    assert list(links) == ["#part-5", "#part-7", "#assembly-9"]
    assert links["#part-7"] == 'Change 7: part "NO-1" is not in the current import.'
    assert not web.workspace.list_results()
    for name, value in fields.items():
        field = page.root.one("input", "select", id=name)
        if field.tag == "input":
            assert field.attributes["value"] == value
        else:
            assert [one.attributes["value"] for one in field.all("option", selected="")] == [value]
        invalid = f"#{name}" in links
        assert (field.attributes.get("aria-invalid") == "true") == invalid
        if invalid:
            message = page.root.one(id=field.attributes["aria-describedby"])
            assert message.text == links[f"#{name}"]
    box = page.root.one("div", id="errors")
    assert "autofocus" in box.attributes and box.attributes["tabindex"] == "-1"
    assert "open" in list(page.main.all("details"))[-1].attributes

    corrected = submit(
        web, {"part-5": "PK-6001", "part-7": "PK-6001", "assembly-9": "AS-1100"}, page
    )
    assert corrected.heading == "Draft impact assessment"


@pytest.mark.parametrize(
    ("row", "field", "message"),
    [
        ({"kind": "remove"}, "part", "enter the part number"),
        ({"assembly": "AS-1100"}, "part", "enter the part number"),
        ({"part": "WB-4201"}, "kind", "choose what happens"),
        ({"kind": "replace", "part": "WB-4201"}, "replacement", "enter the replacement"),
        (
            {"kind": "remove", "part": "WB-4201", "replacement": "WB-4202"},
            "replacement",
            'only "Replace" has a replacement',
        ),
    ],
)
def test_ac3_4_incomplete_rows(ready, row, field, message):
    web = ready()
    page = submit(web, {f"{name}-4": value for name, value in row.items()})
    assert page.status == 422
    links = error_links(page)
    assert f"Change 4: {message}" in links[f"#{field}-4"]
    assert "open" in list(page.main.all("details"))[-1].attributes
    assert not web.workspace.list_results()


@pytest.mark.parametrize("fields", [{}, {"part-2": "   "}])
def test_ac3_4_no_change_at_all(ready, fields):
    page = submit(ready(), fields)
    assert page.status == 422
    assert error_links(page) == {"#kind-1": "Enter at least one change."}


def test_ac3_4_errors_of_the_engine(ready):
    page = submit(ready(), {"kind-3": "add", "part-3": "PK-6001"})
    assert "also give the assembly" in error_links(page)["#assembly-3"]


def test_ac3_5_edit_these_changes(ready):
    web = ready()
    fields = {f"{name.split('-')[0]}-4": value for name, value in WIRE.items()}
    result = submit(web, fields)
    address = result.link("Edit these changes")
    page = web.browser.get(address)
    assert page.heading == "Assess an engineering change"
    for name, value in fields.items():
        if not name.startswith("kind"):
            assert page.root.one("input", id=name).attributes["value"] == value
    assert not any(value in address for value in fields.values())
    assert submit(web, {}, page).heading == "Draft impact assessment"


def test_a_change_without_an_import(ready):
    web = ready()
    start = web.browser.get("/")
    web.database.unlink()
    page = submit(web, WIRE, start)
    assert page.status == 409 and "There is no import yet" in page.text
