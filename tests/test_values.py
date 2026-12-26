"""Checking single values (AC1.5, R3)."""

import pytest

from change_impact.formats import (
    BOM,
    DOCUMENT_TYPES,
    DOCUMENTS,
    LIFECYCLE_STATES,
    PART_TYPES,
    PARTS,
    UNITS,
)
from change_impact.values import check_values

VALID = {
    "parts": {
        "part_number": "A-1",
        "revision": "B",
        "description": "Bond wire",
        "type": "material",
        "grade": "",
        "lifecycle_state": "released",
    },
    "bom": {"parent_part": "A", "child_part": "B", "quantity": "1", "unit": "each"},
    "documents": {
        "document_id": "DOC-1",
        "title": "Drawing",
        "type": "drawing",
        "revision": "A",
        "part_number": "A",
    },
}


def check(file_format, **changes):
    values = VALID[file_format.kind] | changes
    [row], errors = check_values([(7, values)], file_format, "input.csv")
    return row, errors


def assert_reported(file_format, column, value):
    row, [error] = check(file_format, **{column: value})
    assert row.valid(column) is None
    assert (error.kind, error.file_name, error.row, error.column) == (
        file_format.kind,
        "input.csv",
        7,
        column,
    )
    assert "expected" in error.message
    return error.message


def test_ac1_5_outer_spaces_are_removed_and_leading_zeros_kept():
    row, errors = check(PARTS, part_number="  00123 ", description=" two  words ", grade="  ")
    assert errors == []
    assert row.values["part_number"] == "00123"
    assert row.values["description"] == "two  words"
    assert row.values["grade"] == ""


@pytest.mark.parametrize("file_format", [PARTS, BOM, DOCUMENTS])
def test_ac3_1_empty_required_value(file_format):
    for column in file_format.columns:
        if column != "grade":
            for value in ("", "   "):
                assert '"" is empty' in assert_reported(file_format, column, value)


@pytest.mark.parametrize(
    ("file_format", "column", "allowed"),
    [
        (PARTS, "type", PART_TYPES),
        (PARTS, "grade", ("(empty)", "industrial", "automotive")),
        (PARTS, "lifecycle_state", LIFECYCLE_STATES),
        (BOM, "unit", UNITS),
        (DOCUMENTS, "type", DOCUMENT_TYPES),
    ],
)
def test_ac3_2_value_outside_the_list(file_format, column, allowed):
    message = assert_reported(file_format, column, "asembly")
    assert '"asembly"' in message
    assert ", ".join(allowed) in message
    assert_reported(file_format, column, allowed[-1].upper())


@pytest.mark.parametrize(
    "quantity",
    ["0", "0.000", "-1", "+1", "abc", "1,5", "1e3", "NaN", "inf", ".5", "5.", "1 0", "\u0661"]
    + ["1234567890", "0.1234567890", "1.2.3", "1\n"],
)
def test_ac3_3_wrong_quantity(quantity):
    assert_reported(BOM, "quantity", quantity)


@pytest.mark.parametrize("quantity", ["1", "0.0004", "10", "007", "999999999.999999999"])
def test_ac3_3_valid_quantity(quantity):
    row, errors = check(BOM, quantity=quantity)
    assert errors == []
    assert row.values["quantity"] == quantity


@pytest.mark.parametrize(
    ("file_format", "column", "limit"),
    [
        (PARTS, "part_number", 64),
        (PARTS, "revision", 20),
        (PARTS, "description", 200),
        (DOCUMENTS, "document_id", 64),
        (DOCUMENTS, "title", 200),
        (DOCUMENTS, "revision", 20),
    ],
)
def test_ac3_4_length_and_control_characters(file_format, column, limit):
    assert check(file_format, **{column: "x" * limit})[1] == []
    message = assert_reported(file_format, column, "x" * (limit + 1))
    assert "x" * 51 not in message
    for character in "\t\n\r\x1b\x7f\x85":
        assert character not in assert_reported(file_format, column, f"A{character}B")
        assert_reported(file_format, column, f"A{character}")


@pytest.mark.parametrize("value", ["-A", ".A", "/A", "A B", "A;B", "\u00c9-1", "A\u0660", "=A1"])
def test_ac3_4_id_format(value):
    assert_reported(PARTS, "part_number", value)
    assert_reported(DOCUMENTS, "document_id", value)


def test_ac3_4_valid_ids():
    for value in ("A", "0", "a-B_c.d/e", "00123"):
        assert check(PARTS, part_number=value)[1] == []


def test_every_wrong_value_in_a_row_is_reported():
    _, errors = check(BOM, quantity="0", unit="inch")
    assert [error.column for error in errors] == ["quantity", "unit"]
