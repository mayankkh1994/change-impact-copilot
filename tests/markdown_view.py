"""Shows what a Markdown renderer makes of a text, with web address detection turned on."""

from markdown_it import MarkdownIt

_PARSER = MarkdownIt("gfm-like")
assert _PARSER.options["linkify"] and _PARSER.options["html"]
HARMLESS = {"text", "code_inline", "softbreak", "strong_open", "strong_close"}
HARMLESS |= {f"{name}_{end}" for end in ("open", "close") for name in ("paragraph", "heading")}
HARMLESS |= {f"{name}_{end}" for end in ("open", "close") for name in ("bullet_list", "list_item")}
HARMLESS |= {"ordered_list_open", "ordered_list_close", "inline"}


def tokens(text):
    """Return all tokens as (type, content), those inside a line included."""
    found = []
    for token in _PARSER.parse(text):
        found.append((token.type, token.content))
        found += [(child.type, child.content) for child in token.children or ()]
    return found


def headings(text):
    parsed = _PARSER.parse(text)
    return [
        (token.tag, parsed[index + 1].content)
        for index, token in enumerate(parsed)
        if token.type == "heading_open"
    ]


def code_spans(text):
    return [content for kind, content in tokens(text) if kind == "code_inline"]


def plain_text(text):
    """Return the text outside code spans, which are the words of the tool itself."""
    return " ".join(content for kind, content in tokens(text) if kind == "text")


def check_harmless(text):
    """Fail if there is anything except headings, lists, paragraphs, bold text and code spans."""
    assert {kind for kind, _ in tokens(text)} <= HARMLESS


def entries(text, word):
    """Return the names of the list entries that start with this word, such as "Part"."""
    parsed = [token for token in _PARSER.parse(text) if token.type == "inline"]
    return [
        token.children[1].content
        for token in parsed
        if token.content.startswith(f"{word} `") and token.children[1].type == "code_inline"
    ]
