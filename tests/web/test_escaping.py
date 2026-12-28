"""Hostile text is shown as it is, on every page (AC12.5)."""

import pytest

from web.all_pages import open_all

HOSTILE = "<script>alert(1)</script><b title=\"x\" onclick='y'>{{ 70001*70003 }}{% raw %}&amp;</p>"
HARMLESS = "x" * len(HOSTILE)
HOSTILE_NAME = "<img src=x onerror=y>{{ 70001*70003 }}&amp;'.csv"
HARMLESS_NAME = f"{'x' * (len(HOSTILE_NAME) - 4)}.csv"


@pytest.fixture
def both(start_app, tmp_path):
    return (
        open_all(start_app, tmp_path, HOSTILE, HOSTILE_NAME),
        open_all(start_app, tmp_path, HARMLESS, HARMLESS_NAME),
    )


def structure(page):
    """Every element with the names of its attributes."""
    return [(element.tag, *element.attributes) for element in page.root.all()]


def test_ac12_5_the_text_adds_no_element_and_no_attribute(both):
    hostile, harmless = both
    for name, page in hostile.items():
        assert structure(page) == structure(harmless[name]), name
        assert page.status == harmless[name].status, name
        assert str(70001 * 70003) not in page.html, name  # too long to be in a path by chance


def test_ac12_5_the_text_is_there_as_it_is(both):
    pages, _ = both
    for name in ("result", "reading", "incomplete", "parts", "documents", "parts of a document"):
        assert HOSTILE in pages[name].root.raw_text, name
    for name in ("before sending", "already sent"):
        assert HOSTILE in pages[name].root.one("pre").raw_text, name
    assert "<b>&amp;" in pages["import with errors"].text
    for name in ("start", "import with errors", "unreadable request", "reading"):
        assert HOSTILE_NAME in pages[name].text, name
    assert HOSTILE not in pages["failed reading"].text  # AC13.1: never the raw answer
    assert HOSTILE in pages["not found"].root.one("div", id="found").text
    assert pages["not found"].root.one("input", id="number").attributes["value"] == HOSTILE
    assert pages["errors in the changes"].root.one(id="part-1").attributes["value"] == HOSTILE
    assert pages["incomplete change"].root.one(id="replacement-4").attributes["value"] == HOSTILE
    assert pages["request errors"].root.one("textarea").raw_text == HOSTILE


def test_ac12_5_invisible_characters_are_codes(start_app, tmp_path):
    pages = open_all(start_app, tmp_path, "a\u202eb\u200bc", "d\u202ee.csv")
    for name, page in pages.items():
        # A field keeps what was typed, so that it is sent back unchanged.
        for field in ("input", "textarea"):
            for element in page.root.all(field):
                element.children.clear()
        assert not set("\u202e\u200b") & set(page.root.raw_text), name
    for name in ("result", "reading", "parts", "documents", "before sending"):
        assert r"a\u202eb\u200bc" in pages[name].text, name
    assert r"d\u202ee.csv" in pages["start"].text
