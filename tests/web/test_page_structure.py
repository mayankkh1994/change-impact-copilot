"""Every page has a sound structure, enough contrast and nothing from elsewhere (R14, AC11.6)."""

import re

import pytest

from change_impact.web.app import STYLESHEET
from web.all_pages import open_all

FIELDS = ("input", "select", "textarea")
CSS = STYLESHEET.read_text(encoding="utf-8")


@pytest.fixture
def pages(start_app, tmp_path):
    return open_all(start_app, tmp_path, "some text", "file.csv")


def test_ac14_1_structure(pages):
    for name, page in pages.items():
        root = page.root
        assert root.one("html").attributes["lang"] == "en", name
        levels = [int(item.tag[1]) for item in root.all("h1", "h2", "h3", "h4", "h5", "h6")]
        assert levels[0] == 1 and levels.count(1) == 1, name
        assert all(below <= above + 1 for above, below in zip(levels, levels[1:], strict=False))
        ids = [item.attributes["id"] for item in root.all() if "id" in item.attributes]
        assert len(ids) == len(set(ids)), name
        first = next(root.one("body").all("a"))
        assert first.attributes["href"] == "#main" and page.main.attributes["id"] == "main"
        for link in root.all("a"):
            assert link.text, name
            if link.attributes["href"].startswith("#"):
                assert link.attributes["href"][1:] in ids, (name, link.attributes)
        for item in root.all():
            for reference in item.attributes.get("aria-describedby", "").split():
                assert reference in ids, (name, reference)
        labels = {label.attributes["for"]: label.text for label in root.all("label")}
        for field in root.all(*FIELDS):
            assert labels[field.attributes["id"]], name
        for table in root.all("table"):
            assert any(table.all("th")), name


def test_ac14_1_titles(pages):
    titles = {name: page.root.one("title").text for name, page in pages.items()}
    assert all(title.endswith(" - Change Impact Copilot") for title in titles.values())
    kinds = (
        *("start", "errors in the changes", "import", "import with errors", "result"),
        *("incomplete", "parts", "documents", "parts of a document", "before sending"),
        *("working", "unknown address"),
    )
    assert len({titles[name] for name in kinds}) == len(kinds)


def test_ac14_6_shared_layout(pages):
    for name, page in pages.items():
        sheets = [link.attributes for link in page.root.all("link")]
        assert sheets == [{"rel": "stylesheet", "href": "/style.css"}], name
        assert page.root.one("header").text == "Change Impact Copilot"
        for button in page.root.all("button"):
            assert button.attributes.get("class", "second") == "second", name
    assert CSS.count("font:") == CSS.count("font: inherit") + 1


def test_ac11_6_nothing_from_elsewhere(pages):
    for name, page in pages.items():
        for item in page.root.all():
            assert item.tag not in ("script", "style", "iframe", "img", "object", "base"), name
            assert "style" not in item.attributes, name
            assert not [one for one in item.attributes if one.startswith("on")], name
            for attribute in ("href", "src", "action", "formaction"):
                address = item.attributes.get(attribute, "/")
                assert re.match(r"/(?!/)|#", address), (name, address)
    assert "url(" not in CSS and "@import" not in CSS and "://" not in CSS


@pytest.mark.parametrize("address", ["/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"])
def test_ac11_6_no_documentation_pages(ready, address):
    assert ready().browser.get(address).status == 404


def test_every_page_with_a_banner(start_app, tmp_path):
    pages = open_all(start_app, tmp_path, "some text", "file.csv", banner="Sample answers <b>")
    for name, page in pages.items():
        assert page.root.one("p", **{"class": "banner"}).text == "Sample answers <b>", name
        # It lines up with the content, because it is the first thing in it, with the same width.
        assert next(page.main.all()).attributes == {"class": "banner"}, name
    rules = re.findall(r"([^{}]*\.banner[^{}]*)\{([^}]*)\}", CSS)
    assert [selector.strip() for selector, _ in rules] == [".banner"]
    assert not re.search(r"width|margin(-left|-right)?:", rules[0][1])


def luminance(colour):
    channels = [int(colour[at : at + 2], 16) / 255 for at in (1, 3, 5)]
    linear = [one / 12.92 if one <= 0.04045 else ((one + 0.055) / 1.055) ** 2.4 for one in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(one, other):
    high, low = sorted((luminance(one), luminance(other)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def test_contrast_is_computed_as_in_wcag():
    assert contrast("#000000", "#ffffff") == pytest.approx(21)
    assert contrast("#777777", "#ffffff") == pytest.approx(4.48, abs=0.01)


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_ac14_5_contrast(scheme):
    light, dark = re.findall(r":root \{(.*?)\}", CSS, re.DOTALL)
    colours = dict(re.findall(r"--([\w-]+): (#[0-9a-f]{6});", light))
    if scheme == "dark":
        changed = dict(re.findall(r"--([\w-]+): (#[0-9a-f]{6});", dark))
        assert changed.keys() == colours.keys()
        colours = changed
    backgrounds = ("page", "surface", "note", "problem")
    pairs = [(text, back, 4.5) for text in ("text", "accent") for back in backgrounds]
    pairs += [("muted", back, 4.5) for back in backgrounds]
    pairs += [("error", back, 4.5) for back in ("page", "surface", "problem")]
    pairs += [("on-accent", "accent", 4.5)]
    pairs += [(line, back, 3) for line in ("field", "problem-line") for back in ("page", "surface")]
    for text, back, least in pairs:
        ratio = contrast(colours[text], colours[back])
        assert ratio >= least, f"{text} on {back}: {ratio:.2f}"


def test_ac14_5_every_colour_is_a_checked_one():
    rules = re.sub(r":root \{.*?\}", "", CSS, flags=re.DOTALL)
    assert not re.search(r"#[0-9a-f]{3,8}\b|rgb|hsl|opacity", rules)
    used = set(re.findall(r"(?<!-)color: ([^;]+);", rules)) - {"inherit"}
    assert used == {f"var(--{name})" for name in ("text", "muted", "accent", "error", "on-accent")}


def test_ac14_3_and_ac14_4_rules_in_the_stylesheet():
    """What a rule can show without a browser. The manual check looks at the pages."""
    removed = re.findall(r"([^{}]+)\{[^}]*outline: none", CSS)
    assert [rule.strip() for rule in removed] == ["main:focus", "section:target"]
    assert ":focus-visible" in CSS and "outline: 3px solid var(--accent)" in CSS
    assert "overflow-wrap: anywhere" in CSS and "white-space: pre-wrap" in CSS
    assert "nowrap" not in CSS
    assert not re.search(r"(?<!max-)(?<!min-)width: \d+(px|rem)", CSS)
