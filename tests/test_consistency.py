"""Rows that contradict each other (AC1.3, AC6.3, R4)."""

from change_impact.consistency import (
    check_bom,
    check_documents,
    check_parts,
    known_part_numbers,
)
from change_impact.values import CheckedRow


def parts(*numbers):
    return [
        CheckedRow(row, {"part_number": number, "revision": f"R{row}"})
        for row, number in enumerate(numbers, start=2)
    ]


def links(*pairs):
    return [
        CheckedRow(row, {"parent_part": parent, "child_part": child})
        for row, (parent, child) in enumerate(pairs, start=2)
    ]


def documents(*rows):
    columns = ("document_id", "title", "type", "revision", "part_number")
    return [
        CheckedRow(row, dict(zip(columns, values, strict=True)))
        for row, values in enumerate(rows, start=2)
    ]


def test_ac4_1_repeated_part_number():
    errors = check_parts(parts("A", "B", "A", "A"), "parts.csv")
    assert [error.row for error in errors] == [4, 5]
    for error in errors:
        assert '"A"' in error.message
        assert "row 2" in error.message


def test_ac4_2_part_numbers_that_differ_only_in_case():
    [error] = check_parts(parts("ab-1", "B", "AB-1"), "parts.csv")
    assert error.row == 4
    assert '"AB-1"' in error.message
    assert '"ab-1" on row 2' in error.message


def test_ac4_1_and_ac4_2_together_give_one_error_per_row():
    errors = check_parts(parts("a", "A", "A", "a"), "parts.csv")
    assert [error.row for error in errors] == [3, 4, 5]
    assert "case" in errors[0].message
    assert "already on row 3" in errors[1].message
    assert "already on row 2" in errors[2].message


def test_ac4_3_unknown_parent_and_child():
    errors = check_bom(links(("A", "B"), ("X", "Y")), {"A", "B"}, "bom.csv")
    assert [(e.kind, e.file_name, e.row, e.column) for e in errors] == [
        ("bom", "bom.csv", 3, "parent_part"),
        ("bom", "bom.csv", 3, "child_part"),
    ]
    assert '"X"' in errors[0].message
    assert '"Y"' in errors[1].message


def test_part_numbers_are_case_sensitive():
    [error] = check_bom(links(("A", "b")), {"A", "B"}, "bom.csv")
    assert error.column == "child_part"


def test_ac1_3_part_without_a_bom_row_is_not_an_error():
    assert check_bom(links(("A", "B")), {"A", "B", "UNUSED"}, "bom.csv") == []


def test_ac4_4_document_with_unknown_part():
    [error] = check_documents(documents(("D1", "T", "drawing", "A", "X")), {"A"}, "docs.csv")
    assert (error.kind, error.file_name, error.row) == ("documents", "docs.csv", 2)
    assert '"X"' in error.message


def test_ac4_5_repeated_parent_and_child():
    [error] = check_bom(links(("A", "B"), ("B", "A"), ("A", "B")), {"A", "B"}, "bom.csv")
    assert error.row == 4
    assert "row 2" in error.message


def test_ac4_6_document_with_several_parts():
    rows = documents(("D1", "T", "drawing", "A", "A"), ("D1", "T", "drawing", "A", "B"))
    assert check_documents(rows, {"A", "B"}, "docs.csv") == []


def test_ac4_7_document_rows_that_differ():
    rows = documents(
        ("D1", "T", "drawing", "A", "A"),
        ("D1", "Other", "drawing", "A", "B"),
        ("D1", "T", "datasheet", "A", "C"),
        ("D1", "T", "drawing", "B", "D"),
    )
    errors = check_documents(rows, {"A", "B", "C", "D"}, "docs.csv")
    assert [(e.row, e.column) for e in errors] == [(3, "title"), (4, "type"), (5, "revision")]
    for error in errors:
        assert '"D1"' in error.message
        assert "row 2" in error.message


def test_ac4_7_document_repeats_a_part():
    rows = documents(("D1", "T", "drawing", "A", "A"), ("D1", "T", "drawing", "A", "A"))
    [error] = check_documents(rows, {"A"}, "docs.csv")
    assert error.row == 3
    assert '"D1"' in error.message
    assert "row 2" in error.message


def test_ac6_3_invalid_values_are_not_reported_again():
    part_rows = [CheckedRow(2, {"part_number": "A B"}, frozenset({"part_number"}))]
    assert check_parts(part_rows * 2, "parts.csv") == []
    known = known_part_numbers(part_rows)
    assert check_bom(links(("A B", "A B")), known, "bom.csv") == []

    empty = CheckedRow(2, {"parent_part": "", "child_part": "A"}, frozenset({"parent_part"}))
    assert check_bom([empty, empty._replace(row=3)], {"A"}, "bom.csv") == []

    first, second = documents(("D1", "", "drawing", "A", "A"), ("D1", "T", "drawing", "A", "B"))
    first = first._replace(invalid=frozenset({"title"}))
    assert check_documents([first, second], {"A", "B"}, "docs.csv") == []


def test_ac6_4_unknown_parts_are_not_checked_without_a_parts_file():
    assert check_bom(links(("A", "B")), None, "bom.csv") == []
    rows = documents(("D1", "T", "drawing", "A", "A"))
    assert check_documents(rows, None, "docs.csv") == []
