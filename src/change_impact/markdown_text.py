"""Puts untrusted text into Markdown so that it is shown literally and cannot format anything."""

import re

from change_impact.problems import escape_text

_GAP = re.compile(r"[ \t\r\n]+")
_BACKTICKS = re.compile("`+")


def code_span(text: str) -> str:
    """Return the text as one CommonMark code span, on one line and with nothing left out.

    Put it after other words on the same line: a long fence at the start of a line could open a
    code block.
    """
    text = escape_text(_GAP.sub(" ", text))
    if not text:
        return "(empty)"  # Markdown has no empty code span
    if "`" not in text and text[0] != " ":
        return f"`{text}`"
    fence = "`" * (1 + max(map(len, _BACKTICKS.findall(text)), default=0))
    # A renderer removes one space from both ends if both have one, so this one is lost again.
    ends = text[0] + text[-1]
    padding = " " if "`" in ends or (ends == "  " and text != " ") else ""
    return f"{fence}{padding}{text}{padding}{fence}"
