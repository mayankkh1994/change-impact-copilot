"""Quotes and whole part numbers in the original text (AC2.1, AC2.3)."""

import time

import pytest

from change_impact.evidence import Quote, RequestText


def request(text, *known):
    return RequestText(text, set(known))


@pytest.mark.parametrize(
    ("text", "quote", "expected"),
    [
        ("one\ntwo\nthree", "two", Quote("two", 2, 2)),
        ("a b\na b", "a b", Quote("a b", 1, 1)),
        ("Use  up\t\r\n  the stock", "Use up the stock", Quote("Use  up\t\r\n  the stock", 1, 2)),
        ("Use up", " Use\n\nup ", Quote("Use up", 1, 1)),
        ("a\r\nb\rc\nd", "d", Quote("d", 4, 4)),
        ("\n\n  x\n", "x", Quote("x", 3, 3)),
        ("Größe 😀 ok", "😀 ok", Quote("😀 ok", 1, 1)),
    ],
)
def test_ac2_1_quote_with_its_lines(text, quote, expected):
    assert request(text).find(quote) == expected


@pytest.mark.parametrize(
    "quote", ["Use Up", "Use up.", "Use\u00a0up", "", " \n", "Useup", "Usé up"]
)
def test_ac2_1_other_characters_must_match(quote):
    assert request("Use up the stock").find(quote) is None


@pytest.mark.parametrize(
    ("text", "part_number", "found"),
    [
        ("replace WB-4201 now", "WB-4201", True),
        ("replace WB-4201 now", "WB-420", False),
        ("replace WB-4201 now", "B-4201", False),
        ("replace WB-4201 now", "wb-4201", False),
        ("with WB-4202.", "WB-4202", True),
        ("-WB-4202--.", "WB-4202", True),
        ("-WB-4202--.", "WB-4202--", True),
        ("**WB-4202**, _WB-4203_", "WB-4203", True),
        ("WB-4201/WB-4202", "WB-4201", True),
        ("WB-4201/WB-4202.", "WB-4202", True),
        ("WB-4201/WB-4202", "WB-420", False),
        ("the old part", "WB-4201", False),
        ("WB-4201-X", "WB-4201", False),
    ],
)
def test_ac2_3_whole_part_numbers(text, part_number, found):
    assert (request(text).find_with_part(text, part_number) is not None) == found


def test_ac2_3_slash_inside_an_imported_part_number():
    text = "replace AB/1. now"
    assert request(text, "AB/1").find_with_part(text, "AB/1")
    assert request(text, "AB/1", "AB").find_with_part(text, "AB") is None
    assert request(text, "AB").find_with_part(text, "AB")


def test_ac2_3_the_text_decides_what_is_whole_and_not_the_cut_of_the_quote():
    source = request("replace WB-4201\nremove WB-420 too")
    assert source.find("WB-420") == Quote("WB-420", 1, 1)
    assert source.find_with_part("replace WB-420", "WB-420") is None
    assert source.find_with_part("WB-420", "WB-420") == Quote("WB-420", 2, 2)


@pytest.mark.parametrize("quote", ["replace WB-42", "replace WB-420", "replace", "-4201 now"])
def test_ac2_3_a_quote_that_cuts_off_the_part_number_does_not_prove_it(quote):
    source = request("replace WB-4201 now")
    assert source.find(quote) is not None
    assert source.find_with_part(quote, "WB-4201") is None


def test_known_parts_in_the_order_of_the_text():
    source = request("B-2 then A-1/C-3, B-2 and D-4x", "A-1", "B-2", "C-3", "D-4", "E-5")
    assert source.list_known_parts() == ["B-2", "A-1", "C-3"]


@pytest.mark.parametrize(
    "text", ["-" * 20_000, "A" + "-" * 19_999, "A/" * 10_000, "A " * 10_000, "\r\n" * 10_000]
)
def test_hostile_text_is_fast(text):
    start = time.perf_counter()
    source = request(text, "A", "B")
    source.find_with_part(text[:10_000], "A")
    source.find("A A A B")
    assert time.perf_counter() - start < 2


def test_ac7_5_a_shown_quote_is_on_one_line_and_escaped():
    source = request("a\r\n\x1b[31m\u202eb")
    assert str(source.find("a \x1b[31m\u202eb")) == '"a \\x1b[31m\\u202eb"'
