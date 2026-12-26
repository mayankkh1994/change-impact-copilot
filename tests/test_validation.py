"""All checks together (AC1.7, AC6.1, AC6.3, AC6.4)."""

from conftest import document, link, part

from change_impact.validation import Counts, validate_files


def validate(files):
    return validate_files(files.parts, files.bom, files.documents)


def places(result):
    return [(error.kind, error.row, error.column) for error in result.errors]


def test_valid_files_have_no_errors(sample):
    result = validate(sample)
    assert (result.errors, result.warnings, result.notes) == ([], [], [])
    assert result.counts == Counts(parts=15, links=16, documents=11)


def test_ac1_7_no_documents_gives_a_warning(make_files):
    result = validate(make_files(documents=[]))
    assert result.errors == []
    [warning] = result.warnings
    assert "no documents were loaded" in str(warning)


def test_ac6_1_all_problems_in_one_run_in_order(make_files):
    files = make_files(
        parts=[part("A"), part("B"), part("C", kind="asembly")],
        bom=[link("A", "UNKNOWN"), link("A", "B"), link("B", "C", quantity="0")],
        documents=[document("DOC-1", "A", kind="poster")],
    )
    assert places(validate(files)) == [
        ("parts", 4, "type"),
        ("bom", 2, "child_part"),
        ("bom", 4, "quantity"),
        ("documents", 2, "type"),
    ]


def test_ac6_1_loops_and_unreadable_files_are_reported_together(make_files):
    files = make_files(bom=[link("A", "B"), link("B", "A")])
    files.documents.unlink()
    assert places(validate(files)) == [("bom", 2, None), ("documents", None, None)]


def test_ac6_3_part_with_another_wrong_value_is_known(make_files):
    files = make_files(parts=[part("A"), part("B", kind="asembly"), part("C")])
    assert places(validate(files)) == [("parts", 3, "type")]


def test_ac6_4_unreadable_parts_file_skips_the_unknown_part_check(make_files):
    files = make_files(bom=[link("A", "X"), link("A", "B", unit="inch")])
    files.parts.unlink()
    result = validate(files)
    assert places(result) == [("parts", None, None), ("bom", 3, "unit")]
    [note] = result.notes
    assert "unknown parts was skipped" in note


def test_ac6_4_partly_readable_parts_file_skips_the_unknown_part_check(make_files):
    files = make_files(parts=[part("A"), "B,too,few", part("C")])
    result = validate(files)
    assert places(result) == [("parts", 3, None)]
    assert len(result.notes) == 1
