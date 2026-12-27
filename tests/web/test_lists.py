"""Long lists in pages, and finding an entry (AC7.1 to AC7.4)."""

import re

import pytest
from conftest import (
    BOM_HEADER,
    DOCUMENTS_HEADER,
    PARTS_HEADER,
    csv_text,
    document,
    link,
    part,
)

from change_impact.assessment_report import describe_assessment
from change_impact.importer import import_files

GOODS = [f"FG-{number:03}" for number in range(130)]
ASSEMBLIES = [f"AS-{number:03}" for number in range(125)]
DOCUMENTS = [f"DOC-{number:03}" for number in range(201)]


@pytest.fixture
def large(start_app, tmp_path):
    """The result of a change below 255 parts, with 202 documents; one has all the parts."""
    rows = [part("BASE"), part("OTHER")]
    rows += [part(number, kind="finished_good") for number in GOODS]
    rows += [part(number, kind="assembly") for number in ASSEMBLIES]
    papers = [document(number, GOODS[index % 130]) for index, number in enumerate(DOCUMENTS)]
    papers += [document("DOC-ALL", number, kind="qualification") for number in GOODS + ASSEMBLIES]
    files = {
        "parts": csv_text(PARTS_HEADER, rows),
        "bom": csv_text(BOM_HEADER, [link(number, "BASE") for number in GOODS + ASSEMBLIES]),
        "documents": csv_text(DOCUMENTS_HEADER, papers),
    }
    for name, text in files.items():
        (tmp_path / name).write_text(text)
    web = start_app()
    assert not import_files(*(tmp_path / name for name in files), web.database).errors
    web.page = web.browser.submit(
        web.browser.get("/"), "Find what is affected", {"kind-1": "revise", "part-1": "BASE"}
    )
    web.assessment = web.workspace.list_results()[0].assessment
    return web


def entries(page, kind):
    return [
        (entry.attributes["id"], next(entry.all("code")).text)
        for entry in page.main.all("li")
        if re.fullmatch(rf"{kind}-\d+", entry.attributes.get("id", ""))
    ]


@pytest.mark.parametrize("kind", ["part", "document"])
def test_ac7_1_and_ac7_2_all_pages(large, kind):
    markdown = describe_assessment(large.assessment)
    expected = re.findall(rf"^- {kind.title()} `(.*?)`", markdown, re.MULTILINE)
    if kind == "part":
        expected.remove("BASE")  # it is in the section about the changes
    total = len(expected)
    found = entries(large.page, kind)
    assert len(found) == 100
    page = large.page
    number = 1
    while True:
        first = 100 * (number - 1) + 1
        text = page.section(f"{kind}s").text if page is large.page else page.text
        assert f"Total: {total}. This page shows {first} to {min(first + 99, total)}." in text
        assert f"Page {number} of 3" in text
        scope = page.section(f"{kind}s") if page is large.page else page.main
        links = {item.text: item.attributes["href"] for item in scope.all("a")}
        assert ("Previous" in links, "First" in links) == (number > 1,) * 2
        assert ("Next" in links, "Last" in links) == (number < 3,) * 2
        if number == 3:
            break
        if number == 1:
            assert links["Last"].endswith(f"/{kind}s?page=3")
        page = large.browser.get(links["Next"])
        found += entries(page, kind)
        number += 1
    assert found == [(f"{kind}-{at}", name) for at, name in enumerate(expected, start=1)]
    first_page = large.browser.get(links["First"])
    assert entries(first_page, kind) == found[:100]


def test_ac7_1_links_to_each_type(large):
    page = large.browser.get(large.page.link("Next"))
    assert page.link("Finished goods (130)").endswith("/parts?page=1#part-1")
    address = page.link("Assemblies (125)")
    assert address.endswith("/parts?page=2#part-131")
    assert dict(entries(large.browser.get(address), "part"))["part-131"] == "AS-000"
    headings = [heading.text for heading in page.main.all("h2")]
    assert headings == ["Finished goods: 130 (continued)", "Assemblies: 125"]


@pytest.mark.parametrize(
    ("number", "address"),
    [
        ("FG-000", "parts?page=1#part-1"),
        ("FG-129", "parts?page=2#part-130"),
        (" AS-124 ", "parts?page=3#part-255"),
        ("DOC-ALL", "documents?page=3#document-202"),
    ],
)
def test_ac7_3_find(large, number, address):
    page = large.browser.submit(large.page, "Find", {"number": number})
    location = page.response.history[0].headers["location"]
    assert location.endswith(f"/{address}")
    assert number.strip() not in location
    target = address.partition("#")[2]
    assert dict(entries(page, target.partition("-")[0]))[target] == number.strip()


def test_ac7_3_not_in_the_lists(large):
    changed = large.browser.submit(large.page, "Find", {"number": "BASE"})
    box = changed.root.one("div", id="found")
    assert box.text == (
        "BASE is in this result as changed part. "
        "It is not in the lists of affected parts and documents."
    )
    assert box.one("a").attributes["href"] == "#changes"
    for number in ("OTHER", "fg-000", "nonsense <b>"):
        missing = large.browser.submit(large.page, "Find", {"number": number})
        assert missing.root.one("div", id="found").text == f"{number} is not in this result."
        assert missing.root.one("input", id="number").attributes["value"] == number
    empty = large.browser.submit(large.page, "Find")
    assert "Enter a complete part number" in empty.root.one("div", id="found").text


def test_ac7_4_a_document_with_many_parts(large):
    page = large.browser.submit(large.page, "Find", {"number": "DOC-ALL"})
    entry = page.root.one("li", id="document-202")
    names = [code.text for code in entry.all("code")]
    assert names == ["DOC-ALL", *ASSEMBLIES[:10]]
    assert "255 parts. The first 10 are" in entry.text
    found = []
    address = page.link("All 255 parts of this document")
    while address:
        page = large.browser.get(address)
        found += [
            next(item.all("code")).text for item in page.main.all("li") if any(item.all("code"))
        ]
        address = next(
            (one.attributes["href"] for one in page.main.all("a") if one.text == "Next"), None
        )
    assert found == sorted(GOODS + ASSEMBLIES)
    points = large.page.section("points").text
    assert "the first 10 of 130 are FG-000" in points and "FG-010" not in points
    assert "the changes and the affected parts below include them all" in points
