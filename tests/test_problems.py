"""Safe display of untrusted text (003 AC7.5). Every command uses it."""

import re
import sys
import time
from typing import Annotated

import pytest
from pydantic import StringConstraints, TypeAdapter

from change_impact.problems import escape_text, show_value

BLANK = "\u2800\U00013441\U00013442\U00016fe4\U0001d159"
CHARACTERS = [
    character for character in map(chr, range(sys.maxunicode + 1)) if character.isprintable()
]


@pytest.mark.parametrize(
    "text",
    [
        "\u3164",
        "\uffa0",
        "\u115f",
        "\u2800",
        "\u034f",
        "\u180b",
        "\u17b4",
        "\ufe0f",
        "\U000e0100",
        "\u200b",
        "\u202e",
        "\u00ad",
        "\u00a0",
        "\x1b",
        "\n",
    ],
)
def test_ac7_5_invisible_characters_are_escaped(text):
    escaped = text.encode("unicode_escape").decode()
    assert escape_text(f"WB-4201{text}5") == f"WB-4201{escaped}5"
    assert show_value(f"é{text}") == f'"é{escaped}"'


@pytest.mark.parametrize(
    "text",
    [
        "Größe, naïve, Ångström, 25 µm ± 5 %",
        "e\u0301",  # an accent as a character of its own
        "金ワイヤ 변경 요청",
        "स्थिति и تغيير שינוי เปลี่ยน",
        "ok 😀 → C:\\temp",
        "",
    ],
)
def test_ac7_5_other_text_stays_readable(text):
    assert escape_text(text) == text


def test_ac7_5_the_list_is_the_unicode_property():
    """Compare with the regex engine of Pydantic, which knows the property."""
    escaped = {character for character in CHARACTERS if escape_text(character) != character}
    ignorable = r"\p{Default_Ignorable_Code_Point}"

    def matches(pattern, characters):
        rule = Annotated[str, StringConstraints(pattern=pattern)]
        text = "".join(characters)
        return TypeAdapter(rule).validate_python(text) == text

    assert escaped > set(BLANK)
    assert matches(f"^{ignorable}+$", sorted(escaped - set(BLANK)))
    assert matches(f"^[^{ignorable}]+$", [item for item in CHARACTERS if item not in escaped])


def test_escaping_is_fast():
    start = time.perf_counter()
    for _ in range(1_000_000):
        escape_text("P-19-04999")
    for _ in range(100_000):
        escape_text("Synthetic part für Größe 25 µm")
    assert time.perf_counter() - start < 5
    assert not re.search("[^ -~]", escape_text("".join(BLANK) * 1000))
