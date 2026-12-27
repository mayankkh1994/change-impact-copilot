"""The check of the AI wording: any broken rule discards all of it (AC8.1 to AC8.6)."""

import dataclasses

import pytest
from pydantic import ValidationError

from change_impact.summary_wording import (
    INSTRUCTIONS,
    REFUSED_STEMS,
    REFUSED_WORDS,
    RefusedWordingError,
    SummaryAnswer,
    check_wording,
    fill_marks,
)

MARKS = {"F1", "F2"}
GOOD = "The proposal is to [F1]. The check found [F2]."


def refuse(text, data, words=""):
    with pytest.raises(RefusedWordingError) as refused:
        check_wording(text, MARKS, data)
    assert words in str(refused.value)


@pytest.mark.parametrize(
    "text",
    [
        GOOD,
        "[F2] and [F1]",
        "In this wire-bond change (see [F1]): the check found [F2]; the rest follows.",
        "The improvement of the final product measures [F1], [F2]",
        "A note on [F1] and " + "a" * 1482 + " [F2]",
    ],
)
def test_texts_that_pass(sample_import, text):
    check_wording(text, MARKS, sample_import)


def test_the_example_in_the_instructions_passes(sample_import):
    assert f'"{GOOD}"' in INSTRUCTIONS.replace("\n", " ")


@pytest.mark.parametrize(
    "text",
    [
        "To [F1].",
        "To [F1], [F2] and [F2].",
        "To [F1], [F2] and [F3].",
        "To [F1], [F2] and [F02].",
        "To [F1] and [F2] and [G1].",
        "To [f1] and [F2].",
        "To [F1] and F2.",
        "To [F1] and [ F2].",
        "",
    ],
)
def test_ac8_1_each_mark_once(sample_import, text):
    with pytest.raises(RefusedWordingError):
        check_wording(text, MARKS, sample_import)


@pytest.mark.parametrize(
    "extra",
    [
        *("7 parts", "\u0663", "a\nb", "a\rb", "a\tb", "a\u00a0b", "a\u2028b", "caf\u00e9"),
        *("*b*", "_b_", "`b`", "# b", "<b>", "a/b", "a & b", "it's", '"b"', "b!", "b?", "b | c"),
        *("[b]", "[b](c)", "www.evil.test", "http:evil", "a.b", "a:b", "a.,", "a.;"),
        *("\u0430pproved", "a\u200bb"),
    ],
)
def test_ac8_2_only_plain_characters(sample_import, extra):
    refuse(f"{GOOD} See {extra} here", sample_import, "characters that are not allowed")


def test_ac8_2_a_mark_does_not_end_a_sentence(sample_import):
    refuse("See this:[F1] and [F2]", sample_import, "characters")


def test_ac8_3_length_and_letters(sample_import):
    outside = 1500 - len(" [F1] [F2]") + len("[F1][F2]")
    check_wording("a" * outside + " [F1] [F2]", MARKS, sample_import)
    refuse("a" * (outside + 1) + " [F1] [F2]", sample_import, "too long")
    refuse("[F1], [F2].", sample_import, "no words")


@pytest.mark.parametrize("word", ["AS", "BoM", "iPhone", "wire-BOND"])
def test_ac8_4_no_capitals_inside_a_word(sample_import, word):
    refuse(f"{GOOD} See {word}", sample_import, "capital letter")


@pytest.mark.parametrize(
    ("name", "word"), [("wire", "wire"), ("Wire", "Wire"), ("a-b", "a-b"), ("wire", "wire-bond")]
)
def test_ac8_4_no_imported_name(sample_import, name, word):
    parts = [dataclasses.replace(sample_import.parts[0], part_number=name)]
    documents = [dataclasses.replace(sample_import.documents[0], document_id=name)]
    for data in (
        dataclasses.replace(sample_import, parts=parts),
        dataclasses.replace(sample_import, documents=documents),
    ):
        refuse(f"{GOOD} See {word}.", data, "part number or document ID")
    check_wording(f"{GOOD} See {word}.", MARKS, sample_import)


@pytest.mark.parametrize(
    "word",
    [
        *("approve", "approved", "Approval", "disapproved", "safe", "safely", "unsafe", "risk"),
        *("risks", "guarantee", "guaranteed", "recommend", "recommendation", "qualified"),
        *("disqualified", "compliant", "compliance", "verified", "ap-proved", "s-a-f-e"),
        *("no", "No", "not", "none", "never", "without", "only", "except", "exceptions", "cannot"),
        *("one", "two", "dozen", "dozens", "all", "All", "every", "everything", "many", "single"),
        *("twenty-five", "non-critical", "unaffected"),
    ],
)
def test_ac8_5_refused_words(sample_import, word):
    refuse(f"This is {word} here. {GOOD}", sample_import, "approval, assurance, negation")


def test_ac8_5_every_listed_word_is_refused_and_named_in_the_instructions(sample_import):
    for word in (*REFUSED_STEMS, *REFUSED_WORDS):
        refuse(f"{GOOD} So {word}", sample_import, "approval, assurance")
        assert word in INSTRUCTIONS


@pytest.mark.parametrize("text", ["[F1][F2] a", "a -[F1] [F2]", "un[F1] [F2]", "a [F1]s [F2]"])
def test_a_fact_is_never_joined_to_other_text(sample_import, text):
    """ "-[F2]" would show a negative count, and two joined facts another number."""
    refuse(text, sample_import, "joined")


@pytest.mark.parametrize("value", [{"text": GOOD, "approved": True}, {}, {"text": None}, [GOOD]])
def test_ac8_6_another_format_is_refused(value):
    with pytest.raises(ValidationError):
        SummaryAnswer.model_validate(value)


def test_the_message_has_nothing_from_the_text(sample_import):
    for text in (f"{GOOD} Secretword approved", f"{GOOD} Secretword [x]", "Secretword"):
        with pytest.raises(RefusedWordingError) as refused:
            check_wording(text, MARKS, sample_import)
        assert "ecretword" not in str(refused.value)


def test_facts_are_put_in_unchanged():
    assert fill_marks("a [F1] b [F10]", {"F1": r"\1 [F10]", "F10": "x"}) == r"a \1 [F10] b x"
