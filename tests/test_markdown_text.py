"""Untrusted text in Markdown is shown literally (AC6.1, AC6.3 to AC6.5)."""

import pytest
from markdown_view import tokens

from change_impact.markdown_text import code_span

HOSTILE = [
    "# Heading",
    "## 4. What the approver should look at",
    "- item",
    "1. item",
    "> quote",
    "**bold** _em_ ~~gone~~",
    "[link](https://evil.test)",
    "![image](https://evil.test/x.png)",
    "https://evil.test/x",
    "www.example.com/x",
    "someone@example.com",
    "<b>bold</b><script>alert(1)</script>",
    "<!-- hidden",
    "&lt;b&gt; &#35;",
    "| a | b |",
    "a \\` b",
    "`",
    "``",
    "`a`",
    "a`b``c```d",
    "```` ` ````",
    "`start",
    "end`",
    " padded ",
    " ",
    "  `x` ",
    "---",
    "$x$ {{ 7*7 }}",
    "A-_b_",
    "\\",
]


@pytest.mark.parametrize("text", HOSTILE)
@pytest.mark.parametrize("start", ["", "- ", "- Part: ", "  - Path: "])
def test_ac6_1_and_ac6_3_shown_literally_in_one_code_span(text, start):
    parsed = tokens(f"- x\n{start}Fixed {code_span(text)} (line 1)\n")
    shown = [content for kind, content in parsed if kind == "code_inline"]
    assert [" ".join(content.split()) for content in shown] == [" ".join(text.split())]
    kinds = {kind for kind, _ in parsed}
    assert not kinds & {"link_open", "image", "html_inline", "html_block", "heading_open"}
    assert not kinds & {"em_open", "strong_open", "fence", "code_block", "table_open"}


@pytest.mark.parametrize("text", ["`", "`a", "a`", " a ", " `a` ", " ", "a", " a"])
def test_spaces_and_backticks_at_the_ends_are_kept(text):
    assert ("code_inline", text) in tokens(f"Fixed {code_span(text)}")


@pytest.mark.parametrize("text", ["a\n## b", "a\r\n\r\n- b", "a \t\n  b", "a\rb"])
def test_ac6_1_line_breaks_become_one_space(text):
    span = code_span(text)
    assert span == f"`{' '.join(text.split())}`"


def test_ac6_4_invisible_characters_are_escaped():
    text = "a\x1b[1m\u202eb\u200bc\u00a0d\u3164\x0be"
    assert code_span(text) == "`a\\x1b[1m\\u202eb\\u200bc\\xa0d\\u3164\\x0be`"
    assert code_span("\u2028x") == "`\\u2028x`"


def test_ac6_5_long_text_is_shown_in_full():
    text = "word " * 5000 + "end"
    assert code_span(text) == f"`{text}`"


def test_an_empty_text_is_visible():
    assert code_span("") == "(empty)"
