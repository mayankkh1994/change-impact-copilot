"""The import command (AC1.1, AC6.2, AC7.4, AC9.2 to AC9.4, exit codes in R2 to R5 and R8)."""

import os
import sqlite3
from dataclasses import replace
from pathlib import Path

import pytest
from conftest import BOM_HEADER, document, link, part

from change_impact.formats import BOM, MAX_FILE_BYTES
from change_impact.storage import list_imports, read_current_import, save_import
from change_impact.validation import validate_files

DEFAULT_DATABASE = Path("change_impact.db")


def test_ac1_1_and_ac9_2_sample_data_in_the_default_database(run_import, sample):
    result = run_import(sample)
    assert result.code == 0
    assert result.out == "Saved import 1: 15 parts, 16 BOM links, 11 documents.\n"
    assert result.err == ""
    assert read_current_import(DEFAULT_DATABASE).number == 1


def test_ac9_2_given_database(run_import, sample, tmp_path):
    database = tmp_path / "other.db"
    assert run_import(sample, "--db", database).code == 0
    assert len(list_imports(database)) == 1
    assert not DEFAULT_DATABASE.exists()


def test_ac1_6_and_ac1_7_warnings_do_not_stop_the_import(run_import, make_files):
    files = make_files(documents=[])
    files.bom.write_text(f"{BOM_HEADER},colour\nA,B,1,each,red\n")
    result = run_import(files)
    assert result.code == 0
    assert 'BOM file bom.csv: the unknown column "colour"' in result.err
    assert "no documents were loaded" in result.err


def _missing(files):
    files.bom.unlink()


def _not_text(files):
    files.bom.write_bytes(b"PK\x03\x04\0")


def _missing_column(files):
    files.bom.write_text("parent_part\nA\n")


def _no_data(files):
    files.bom.write_text(f"{BOM_HEADER}\n")


def _too_many_rows(files):
    files.bom.write_text(f"{BOM_HEADER}\n" + "A,B,1,each\n" * (BOM.max_rows + 1))


def _too_large(files):
    os.truncate(files.bom, MAX_FILE_BYTES + 1)


def _bom_rows(*rows):
    return lambda files: files.bom.write_text("\n".join([BOM_HEADER, *rows]))


@pytest.mark.parametrize(
    ("break_file", "expected"),
    [
        pytest.param(_missing, "not found", id="ac2_1"),
        pytest.param(_not_text, "not a UTF-8 CSV file", id="ac2_2"),
        pytest.param(_missing_column, "child_part is missing", id="ac2_3"),
        pytest.param(_no_data, "no data", id="ac2_4"),
        pytest.param(_bom_rows('A,"B,1,g'), "row 2", id="ac2_5"),
        pytest.param(_bom_rows("A,B,,g"), "column quantity", id="ac3_1"),
        pytest.param(_bom_rows("A,B,1,inch"), "each, mg", id="ac3_2"),
        pytest.param(_bom_rows("A,B,1e3,g"), '"1e3"', id="ac3_3"),
        pytest.param(_bom_rows("A,X,1,g"), '"X"', id="ac4_3"),
        pytest.param(_bom_rows("A,B,1,g", "A,B,2,g"), "row 3", id="ac4_5"),
        pytest.param(_bom_rows("A,A,1,g"), "own child", id="ac5_1"),
        pytest.param(_bom_rows("A,B,1,g", "B,A,1,g"), "A > B > A", id="ac5_2"),
        pytest.param(_too_many_rows, "500,000", id="ac8_2"),
        pytest.param(_too_large, "50 MB", id="ac8_3"),
    ],
)
def test_errors_exit_with_1_and_save_nothing(run_import, make_files, break_file, expected):
    assert run_import(make_files()).code == 0
    before = DEFAULT_DATABASE.read_bytes()
    broken = make_files(folder="broken")
    break_file(broken)
    result = run_import(broken)
    assert result.code == 1
    assert "BOM file bom.csv" in result.err
    assert expected in result.err
    assert "Nothing was saved" in result.err
    assert result.out == ""
    assert DEFAULT_DATABASE.read_bytes() == before


@pytest.mark.parametrize(
    "contents",
    [
        pytest.param({"parts": [part("A B")]}, id="ac3_4"),
        pytest.param({"parts": [part("A"), part("A")]}, id="ac4_1"),
        pytest.param({"parts": [part("A"), part("a")]}, id="ac4_2"),
        pytest.param({"documents": [document("D", "X")]}, id="ac4_4"),
        pytest.param({"documents": [document("D", "A")] * 2}, id="ac4_7"),
        pytest.param(
            {
                "parts": [part(f"P{i}") for i in range(52)],
                "bom": [link(f"P{i}", f"P{i + 1}") for i in range(51)],
                "documents": [],
            },
            id="ac5_4",
        ),
    ],
)
def test_errors_in_a_first_import_create_no_database(run_import, make_files, contents):
    result = run_import(make_files(**contents))
    assert result.code == 1
    assert "Error: " in result.err
    assert not DEFAULT_DATABASE.exists()


def test_ac5_3_output_says_when_not_all_loops_are_listed(run_import, make_files):
    names = [f"P{i}" for i in range(8)]
    files = make_files(
        parts=[part(name) for name in names],
        bom=[link(a, b) for a in names for b in names if a != b],
        documents=[],
    )
    result = run_import(files)
    assert result.code == 1
    assert "Note: Not all BOM loops are listed" in result.err


def test_ac6_2_first_100_errors_and_the_total(run_import, make_files):
    result = run_import(
        make_files(
            parts=[part(f"P{i}", kind="wrong") for i in range(250)],
            bom=[link("P0", "P1")],
            documents=[],
        )
    )
    assert result.code == 1
    lines = result.err.splitlines()
    errors = [line for line in lines if line.startswith("Error: ")]
    assert len(errors) == 100
    assert "row 101," in errors[-1]
    assert lines[-1].endswith("Total errors: 250")


def test_ac7_4_identical_files_are_not_imported_again(run_import, make_files):
    files = make_files()
    run_import(files)
    result = run_import(make_files(folder="copy"))
    assert result.code == 0
    assert "already loaded as import 1" in result.out
    assert len(list_imports(DEFAULT_DATABASE)) == 1

    # Only the current import counts: going back to older files is a new import.
    assert "Saved import 2" in run_import(make_files(documents=[], folder="new")).out
    assert "Saved import 3" in run_import(files).out


def test_ac9_3_database_that_cannot_be_used(run_import, make_files, tmp_path):
    files = make_files()
    other = tmp_path / "notes.db"
    connection = sqlite3.connect(other)
    connection.execute("CREATE TABLE notes (text)")
    connection.close()
    before = other.read_bytes()
    result = run_import(files, "--db", other)
    assert result.code == 1
    assert "not a Change Impact Copilot database" in result.err
    assert other.read_bytes() == before

    for path in (tmp_path, tmp_path / "missing" / "x.db"):
        result = run_import(files, "--db", path)
        assert result.code == 1
        assert result.err.startswith("Error: The ")


def test_ac9_3_input_file_given_as_database_is_not_overwritten(run_import, make_files):
    files = make_files()
    before = files.parts.read_bytes()
    assert run_import(files, "--db", files.parts).code == 1
    assert files.parts.read_bytes() == before


def test_ac9_4_unexpected_problem_shows_no_stack_trace(run_import, make_files, monkeypatch):
    def fail(*_):
        raise RuntimeError("internal detail")

    monkeypatch.setattr("change_impact.importer.validate_files", fail)
    result = run_import(make_files())
    assert result.code == 1
    assert result.err == "Error: Unexpected problem (RuntimeError).\n"


class InterruptedRows(list):
    """Rows that act like Ctrl+C pressed after they have been written."""

    def __iter__(self):
        yield from super().__iter__()
        raise KeyboardInterrupt


@pytest.mark.parametrize("moment", ["checking", "saving", "after the commit"])
def test_ctrl_c_gives_a_true_message(run, run_import, make_files, monkeypatch, moment):
    def interrupted_check(*paths):
        if moment == "checking":
            raise KeyboardInterrupt
        files = validate_files(*paths)
        return replace(files, bom=replace(files.bom, rows=InterruptedRows(files.bom.rows)))

    def interrupted_save(*arguments):
        save_import(*arguments)
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        if moment == "after the commit":
            patch.setattr("change_impact.importer.save_import", interrupted_save)
        else:
            patch.setattr("change_impact.importer.validate_files", interrupted_check)
        result = run_import(make_files())
    assert result.code == 130
    assert result.out == ""
    [message] = result.err.splitlines()
    assert message.startswith("Cancelled.")
    assert "saved completely or not at all" in message

    listed = run("imports")
    assert listed.code == 0
    assert ("Import 1 (current)" in listed.out) == (moment == "after the commit")
