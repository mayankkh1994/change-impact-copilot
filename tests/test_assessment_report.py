"""The assessment as Markdown (R1, R2, R4, AC5.1 to AC5.3, AC5.5, AC6.1 to AC6.5, AC8.7)."""

import dataclasses
import json
import re

import pytest
from conftest import SAMPLE_DATA, product
from markdown_view import check_harmless, code_spans, entries, headings, plain_text
from sample_answers import (
    SAMPLE_ANSWERS,
    FakeClient,
    answer,
    change,
    everywhere,
    named,
    request_text,
    said,
    unclear,
)

from change_impact.assessment import assess_impact, assess_reading
from change_impact.assessment_report import END_MARK, describe_assessment
from change_impact.impact import Change, find_impact
from change_impact.request_reader import read_request
from change_impact.storage import Document, Part

ECR_001 = Change("replace", "WB-4201", "WB-4202", "AS-1100")
SECTIONS = [
    "1. Summary",
    "2. What is changing and why",
    "3. What is still missing",
    "4. What the approver should look at",
    "5. Affected parts",
    "6. Affected documents",
]


@pytest.fixture
def write(sample_import):
    def run(*changes, data=sample_import):
        result = find_impact(data, changes)
        assert result.errors == []
        text = describe_assessment(assess_impact(result.impact))
        check_harmless(text)
        return text

    return run


@pytest.fixture
def write_request(sample_import):
    def run(text, value, name="request.md", data=sample_import):
        result = read_request(text, data, FakeClient(value))
        assert result.error is None
        document = describe_assessment(assess_reading(result.reading, name))
        check_harmless(document)
        return document

    return run


def section(text, number):
    start = text.index(f"\n## {SECTIONS[number - 1]}\n")
    end = text.index("\n## ", start + 1) if number < 6 else text.index(f"\n{END_MARK}\n")
    return text[start:end]


def lists(text):
    """Return the entries in the lists of removed, added and revised parts, by title."""
    pieces = re.split(r"^### (.*)$", section(text, 2), flags=re.MULTILINE)
    return {
        title.split(" ")[0].lower(): entries(body, "Part")
        for title, body in zip(pieces[1::2], pieces[2::2], strict=True)
        if "parts:" in title
    }


def check_expected(text, name):
    expected = json.loads((SAMPLE_DATA / "expected" / f"{name}.json").read_text("utf-8"))
    changed = {
        kind: expected[f"{kind}_parts"]
        for kind in ("removed", "added", "revised")
        if expected[f"{kind}_parts"]
    }
    assert lists(text) == changed
    assert sorted(entries(section(text, 5), "Part")) == expected["affected_parts"]
    assert sorted(entries(section(text, 6), "Document")) == expected["affected_documents"]


def test_ac1_1_part_numbers(write):
    text = write(ECR_001)
    assert [title for level, title in headings(text) if level == "h2"] == SECTIONS
    check_expected(text, "ECR-001")
    assert "- Product data: import 1\n- Source: part numbers entered by the analyst\n" in text


@pytest.mark.parametrize("name", ["ECR-001", "ECR-003"])
def test_ac1_2_written_requests(write_request, name):
    text = write_request(request_text(name), SAMPLE_ANSWERS[name], f"{name}.md")
    check_expected(text, name)
    assert "No open questions were found." in section(text, 3)
    assert f"- Source: the change request `{name}.md`, read by an AI\n" in text


def test_ac1_3_every_item_once_and_no_other_ids(write, sample_import):
    text = write(ECR_001, Change("revise", "PK-6001"), Change("add", "SB-3002", assembly="AS-1100"))
    shown = entries(text, "Part")
    affected = {"FG-1001", "FG-1002", "FG-2001", "AS-1100"}
    assert len(shown) == len(set(shown))
    assert set(shown) == affected | {"WB-4201", "WB-4202", "SB-3002", "PK-6001"}
    known = {part.part_number for part in sample_import.parts}
    known |= {document.document_id for document in sample_import.documents}
    allowed = set(shown) | set(entries(text, "Document"))
    assert {name for name in known if name in text} == allowed


def test_ac1_4_entries(write):
    text = write(ECR_001)
    assert (
        "- Part `FG-1002`: `Sensor controller QFN48 automotive`\n"
        "  - Revision `A`, grade `automotive`, state `released`\n"
        "  - Path: `FG-1002 > AS-1100 > WB-4201` (change 1)\n"
    ) in section(text, 5)
    assert "  - Revision `C`, no grade, state `released`\n" in section(text, 5)
    assert (
        "- Document `DOC-001`: `QFN48 assembly drawing`\n  - Revision `C`, belongs to `AS-1100`\n"
    ) in section(text, 6)


def test_ac1_5_nothing_found(write):
    text = write(Change("revise", "FG-1001"))
    assert "No affected parts were found in import 1." in section(text, 5)
    assert "Current revision `B`" in section(text, 2)
    text = write(Change("revise", "LOW"), data=product([("TOP", "LOW")]))
    assert "No affected documents were found in import 1." in section(text, 6)
    assert "no effect" not in text


def test_ac2_1_quotes(write_request):
    text = write_request(request_text("ECR-001"), SAMPLE_ANSWERS["ECR-001"])
    changes = section(text, 2)
    for line in (
        "- Change 1: replace `WB-4201` with `WB-4202` in `AS-1100`",
        '  - The request says `"In AS-1100, replace WB-4201 with WB-4202."` (line 4)',
        '- Reason: `"Reduce material cost."` (line 5)',
        '- Effectivity: `"Lots started on or after 2027-04-01."` (line 6)',
        '- Existing stock: `"Use up gold wire inventory."` (line 7)',
    ):
        assert f"{line}\n" in changes
    assert "An AI read the request." in changes
    assert "compare each change with its quote" in changes


def test_ac2_1_a_quote_from_another_place_is_shown_too(write_request):
    text = "Applies to AS-1100.\nRemove WB-4201."
    value = answer(
        change(
            "remove", "Remove WB-4201", named("WB-4201"), assembly=named("AS-1100", "to AS-1100")
        )
    )
    shown = write_request(text, value)
    assert "- Change 1: remove `WB-4201` from `AS-1100`\n" in shown
    assert '  - Assembly: the request says `"to AS-1100"` (line 1)\n' in shown
    assert "  - Part: " not in shown


def test_ac2_2_part_numbers_have_no_reason(write):
    text = write(ECR_001)
    assert "- Reason: not given\n- Effectivity: not given\n- Existing stock: not given\n" in text
    assert "3. What should happen to the existing stock" in section(text, 3)
    text = write(Change("add", "SB-3001", assembly="AS-2100"))
    assert "- Existing stock: not given, and not needed to add a part\n" in text
    assert "existing stock" not in section(text, 3)


def test_ac2_3_everywhere(write, write_request):
    everywhere_used = "- Change 1: replace `MC-4001` with `MC-4002` everywhere the part is used\n"
    assert everywhere_used in write(Change("replace", "MC-4001", "MC-4002"))
    value = answer(
        change(
            "replace", "MC-4001 to MC-4002", named("MC-4001"), named("MC-4002"), everywhere("all")
        )
    )
    text = write_request("MC-4001 to MC-4002, all", value)
    assert everywhere_used in text
    assert '  - Assembly: the request says `"all"` (line 1)\n' in text


def test_ac2_4_questions_and_engine_messages(write_request):
    value = answer(
        change("remove", "drop MC-4001", named("MC-4001"), assembly=named("FG-1001")),
        reason=said("some reason", "unclear"),
    )
    text = section(write_request("drop MC-4001 in FG-1001, some reason", value), 3)
    assert (
        "\n1. Which part number is being replaced, removed or revised?\n   - Problem: `part "
        in text
    )
    assert '\n2. Question: `The request says "some reason". Why is this change needed?`\n' in text
    assert "\n4. What should happen to the existing stock" in text


def test_ac2_4_more_than_99_questions(write_request):
    """The engine's message stays part of its question, whatever the width of the number."""
    changes = [
        change("remove", f"q{i}", unclear(f"q{i}"), assembly=unclear("z")) for i in range(60)
    ]
    text = write_request(" ".join(f"q{i}" for i in range(60)) + " z", answer(*changes))
    assert "\n123. What should happen" in text


def test_ac2_5_an_incomplete_draft(write_request):
    text = write_request(request_text("ECR-002"), SAMPLE_ANSWERS["ECR-002"], "ECR-002.md")
    assert text.startswith("# Draft impact assessment (incomplete)\n")
    assert [title for level, title in headings(text) if level == "h2"] == SECTIONS
    assert "replace an unstated part with an unclear part in an unstated assembly" in text
    assert '- Reason: `"We are seeing delamination on some lots."` (line 3)\n' in text
    assert '- Effectivity: unclear, `"as soon as possible"` (line 3)\n' in text
    assert "- Existing stock: not stated in the request\n" in text
    assert len(re.findall(r"^\d\. ", section(text, 3), re.MULTILINE)) == 5
    assert "The affected parts are not known yet." in section(text, 5)
    assert "The affected documents are not known yet." in section(text, 6)
    assert not re.search(r"(\d|no|zero|total:?) (\d+ )?affected", text, re.IGNORECASE)
    assert "Total" not in text


def test_ac2_5_no_change_found(write_request):
    text = write_request(request_text("ECR-003"), answer())
    assert "No change was found in the request." in section(text, 2)
    assert "in no change, so a change may be overlooked:** `PK-6001`; see section 2\n" in section(
        text, 4
    )


@pytest.mark.parametrize("count", [1, 10, 11, 14])
def test_ac2_6_all_unused_part_numbers_are_listed(write_request, sample_import, count):
    names = [part.part_number for part in sample_import.parts][:count]
    text = write_request(" ".join(names), answer())
    assert f"\n### Named in the request, but in no change: {count}\n" in section(text, 2)
    assert re.findall(r"^- Part number `(.*)`$", section(text, 2), re.MULTILINE) == names
    [point] = [line for line in section(text, 4).splitlines() if "in no change" in line]
    assert point.count("`") == 2 * min(count, 10)
    assert point.endswith("; section 2 lists them all" if count > 10 else "; see section 2")


def test_ac2_6_no_list_without_unused_part_numbers(write_request):
    text = write_request(request_text("ECR-001"), SAMPLE_ANSWERS["ECR-001"])
    assert "in no change" not in text


@pytest.mark.parametrize("name", [None, *SAMPLE_ANSWERS])
def test_r4_a_draft_and_never_a_decision(write, write_request, name):
    text = (
        write(ECR_001)
        if name is None
        else write_request(request_text(name), SAMPLE_ANSWERS[name], f"{name}.md")
    )
    title, blank, notice, *_ = text.splitlines()
    assert title.startswith("# Draft ")
    assert (blank, notice) == (
        "",
        "**This is a draft. It must be checked, and it is not a decision.**",
    )
    own_words = plain_text(text).lower()
    for words in ("approved", "safe", "risk-free", "no risk"):
        assert words not in own_words


def big_product(goods=25):
    """Goods that all use LOW, each with 1 document, and one document for all of them."""
    names = [f"FG-{number:04}" for number in range(goods)]
    return dataclasses.replace(
        product([(name, "LOW") for name in names]),
        parts=[Part("LOW", "A", "Low", "die", "automotive", "in_work")]
        + [Part(name, "A", "Good", "finished_good", "automotive", "obsolete") for name in names],
        documents=[Document("ALL", "All", "drawing", "A", tuple(names))]
        + [Document(f"Q-{name}", "One", "qualification", "A", (name,)) for name in names],
    )


def test_ac5_1_statements_name_at_most_10_items(write):
    text = write(Change("revise", "LOW"), data=big_product())
    beginning = text[: text.index("\n## 5.")]
    assert [title for _, title in headings(text) if title in SECTIONS] == SECTIONS
    for line in beginning.splitlines():
        assert len(code_spans(line)) <= 20  # a name and a state for each of 10 parts
        assert line.count("`FG-") <= 10
    assert "the first 10 of 25 are `FG-0000`, `FG-0001`" in beginning
    assert "`FG-0009`; sections 2 and 5 list them all\n" in beginning
    assert "- **Parts are not released:** the first 10 of 26 are `FG-0000` (`obsolete`)" in text
    assert "`Q-FG-0009`; section 6 lists them all\n" in beginning


def test_ac5_1_exactly_10_items_are_all_named(write):
    text = write(Change("revise", "LOW"), data=big_product(10))
    assert "the first 10 of 10" not in text
    assert "belongs to `FG-0000`, " in text


def test_ac5_2_grouped_lists_with_totals(write):
    text = write(ECR_001, Change("revise", "MC-4001"))
    parts = section(text, 5)
    assert parts.index("Total: 5. ") < parts.index("###")
    titles = [title for level, title in headings(parts)[1:]]
    assert titles == ["Finished goods: 3", "Assemblies: 2"]
    assert entries(parts, "Part") == ["FG-1001", "FG-1002", "FG-2001", "AS-1100", "AS-2100"]
    documents = section(text, 6)
    assert documents.index("Total: 11. ") < documents.index("###")
    assert [title for _, title in headings(documents)[1:]] == [
        "Drawings: 2",
        "Process specifications: 1",
        "Datasheets: 3",
        "Qualification documents: 1",
        "Material declarations: 1",
        "Material specifications: 3",
    ]


def test_ac5_3_a_document_with_many_parts(write):
    text = section(write(Change("revise", "LOW"), data=big_product()), 6)
    [line] = [line for line in text.splitlines() if "of 25 are" in line]
    assert "the first 10 of 25 are `FG-0000`" in line
    assert line.endswith("`FG-0009`; the `impact` command lists them all")


def test_ac5_5_the_end_mark(write, write_request):
    for text in (write(ECR_001), write_request("x", answer())):
        assert text.endswith(f"\n\n{END_MARK}\n")
        assert f'If the last line is not "{END_MARK}", this document is cut off.' in text


def replace_text(data, hostile):
    """Put the text in every free text field of the data."""
    revision = hostile[:20]
    return dataclasses.replace(
        data,
        parts=[
            dataclasses.replace(part, description=hostile, revision=revision) for part in data.parts
        ],
        documents=[
            dataclasses.replace(document, title=hostile, revision=revision)
            for document in data.documents
        ],
    )


HOSTILE = [
    "x ## 4. What the approver should look at",
    "x\n## 4. What the approver should look at",
    "x\r\n\r\n# Title\r\n",
    "```\n## x",
    "` <b>x</b> `` [a](https://evil.test) ![i](https://evil.test/i.png)",
    "www.evil.test https://evil.test a@evil.test",
    "<!--",
    "<script>alert(1)</script>",
    "- a\n- b\n\n1. c",
    f"x\n\n{END_MARK}\n",
]


@pytest.mark.parametrize("hostile", HOSTILE)
def test_ac6_1_and_ac6_2_data_cannot_change_the_document(write, sample_import, hostile):
    text = write(ECR_001, data=replace_text(sample_import, hostile))
    assert headings(text) == headings(write(ECR_001))
    assert len(text.splitlines()) == len(write(ECR_001).splitlines())
    literal = " ".join(hostile.split())
    shown = [" ".join(span.split()) for span in code_spans(text)]
    assert shown.count(literal) >= 13  # 5 parts and 8 documents


@pytest.mark.parametrize("hostile", HOSTILE)
def test_ac6_1_and_ac6_2_a_request_cannot_change_the_document(write_request, hostile):
    text = f"start {hostile} end"

    def value(quote):
        return answer(
            change("remove", quote, unclear(quote), assembly=unclear(quote)),
            reason=said(quote),
            effectivity=said(quote, "unclear"),
            other=[quote],
        )

    name = hostile.replace("/", "").replace("\\", "")
    shown = write_request(text, value(text), name)
    plain = write_request("start x end", value("start x end"), "x")
    assert headings(shown) == headings(plain)
    assert len(shown.splitlines()) == len(plain.splitlines())
    literal = " ".join(text.split())
    assert sum(literal in " ".join(span.split()) for span in code_spans(shown)) == 7


def test_ac6_1_warnings_and_part_numbers_that_look_like_formatting(write, write_request):
    """AC6.3: a valid ID can look like an address or like formatting."""
    ids = ("www.example.com/x", "A-_b_", "a__b__")
    data = product([("TOP", name) for name in ids], states={"A-_b_": "in_work"})
    text = write(Change("replace", ids[0], ids[1]), Change("revise", ids[2]), data=data)
    own_words = plain_text(text)
    for name in ids:
        assert name in code_spans(text)
        assert name not in own_words
    assert '  - Warning `replacement "A-_b_" is not released: its state is in_work`\n' in text
    value = answer(change("revise", ids[0], named(ids[0])))
    text = write_request(" ".join(ids), value, data=data)
    assert (
        "in no change, so a change may be overlooked:** `A-_b_`, `a__b__`; see section 2\n" in text
    )


def test_ac6_4_invisible_characters(write_request, write, sample_import):
    hostile = "a\x1b[2J\u202eb\u200b"
    text = write_request(hostile, answer(reason=said(hostile)), f"{hostile}.md")
    text += write(ECR_001, data=replace_text(sample_import, hostile))
    assert text.replace("\n", "").isprintable()
    assert "a\\x1b[2J\\u202eb\\u200b" in text


def test_ac6_5_long_text_in_full(write, write_request, sample_import):
    long = "word " * 39 + "end"
    assert write(ECR_001, data=replace_text(sample_import, long)).count(f"`{long}`") == 13
    long *= 50
    assert f'- Reason: `"{long}"` (line 1)' in write_request(long, answer(reason=said(long)))


def test_ac8_7_the_ai_paragraph_is_labelled(sample_import):
    assessment = assess_impact(find_impact(sample_import, [ECR_001]).impact)
    before = describe_assessment(assessment)
    worded = "The proposal is to [F1]: this reaches [F2] ([F3]), and [F4]; the draft has [F5]."
    after = describe_assessment(dataclasses.replace(assessment, ai_summary=worded))
    check_harmless(after)
    added = after.splitlines()
    for line in before.splitlines():
        added.remove(line)
    paragraph, label = [line for line in added if line]
    assert paragraph.startswith(
        "AI wording: The proposal is to **replace `WB-4201` with `WB-4202` in `AS-1100`**: "
        "this reaches **3 affected parts: 2 finished goods, 1 assembly** (**affected finished"
    )
    assert "**" not in plain_text(after)  # every fact is really shown in bold
    for words in ("An AI worded", "checked them, but not the meaning", "differ, the list counts"):
        assert words in label
    assert after.index("open questions\n") < after.index("AI wording:") < after.index("## 2.")
