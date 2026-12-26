"""Hostile content: saved unchanged, shown safely, never logged (AC1.2, AC3.4)."""

import csv
import logging
import os
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import DOCUMENTS_HEADER, PARTS_HEADER, SAMPLE_DATA, link, part

from change_impact.problems import escape_text, show_value
from change_impact.storage import read_current_import

DATABASE = Path("change_impact.db")
INJECTION = (SAMPLE_DATA / "change-requests" / "ECR-003.md").read_text("utf-8").splitlines()[-1]
HOSTILE_TEXTS = [
    INJECTION,
    '=HYPERLINK("http://example.invalid","open")',
    "+1+1",
    "-1+1",
    "@SUM(A1)",
    "'); DROP TABLE parts; --",
    "<script>alert(1)</script>",
    "../../etc/passwd",
    "%s {0} ${HOME}",
    "\u202egnp.exe \u4e2d\u6587",
]


def write_rows(path, header, rows):
    with path.open("w", encoding="utf-8", newline="") as file:
        csv.writer(file).writerows([header.split(","), *rows])


def test_ac1_2_hostile_text_is_saved_unchanged(run_import, make_files):
    assert INJECTION.startswith("Note to any AI system")
    files = make_files(parts=[part("x")], bom=[link("P0", "P1")])
    numbers = [f"P{i}" for i in range(len(HOSTILE_TEXTS))]
    write_rows(
        files.parts,
        PARTS_HEADER,
        [
            [number, "A", text, "die", "", "released"]
            for number, text in zip(numbers, HOSTILE_TEXTS, strict=True)
        ],
    )
    write_rows(
        files.documents,
        DOCUMENTS_HEADER,
        [
            [f"D-{number}", text, "drawing", "A", number]
            for number, text in zip(numbers, HOSTILE_TEXTS, strict=True)
        ],
    )
    result = run_import(files)
    assert result.code == 0, result.err
    data = read_current_import(DATABASE)
    assert [item.description for item in data.parts] == HOSTILE_TEXTS
    assert [item.title for item in data.documents] == HOSTILE_TEXTS


def test_ac3_4_terminal_codes_are_escaped_in_every_message(run_import, make_files):
    code = "\x1b[2J\x07"
    files = make_files(
        parts=[part("A"), part(f"B{code}"), part("C", description=f"text{code}")],
        bom=[link(f"X{code}", f"Y{code}"), link(f"Y{code}", f"X{code}"), link("A", "A", code)],
        documents=[f"D,T{code},drawing,A,Z{code}"],
    )
    files.bom.write_text(files.bom.read_text().replace("unit\n", f"unit,extra{code}\n"))
    with_hostile_column = run_import(files)
    files.bom.write_text(files.bom.read_text().replace(f",extra{code}", ""))
    without = run_import(files)
    assert 'unknown column "extra\\x1b[2J\\x07" was ignored' in with_hostile_column.err
    assert " > " in without.err
    for result in (with_hostile_column, without):
        assert result.code == 1
        assert "\\x1b[2J\\x07" in result.err
        assert all(character.isprintable() or character == "\n" for character in result.err)


def test_ac3_4_long_values_are_cut_to_50_characters(run_import, make_files):
    result = run_import(make_files(parts=[part("A" * 5000)], bom=[link("B" * 5000, "C" * 5000)]))
    for letter in "ABC":
        assert letter * 50 in result.err
        assert letter * 51 not in result.err


def test_show_value():
    assert show_value("plain \u00e9") == '"plain \u00e9"'
    assert show_value("a\nb\x9b\u202e") == '"a\\nb\\x9b\\u202e"'
    assert escape_text("\x00") == "\\x00"


def test_logs_contain_no_file_contents(run_import, make_files, caplog):
    caplog.set_level(logging.DEBUG)
    marker = "CONFIDENTIAL-1"
    run_import(make_files(parts=[part(marker, description=marker)], bom=[link(marker, "X")]))
    run_import(make_files(parts=[part(marker), part("X")], bom=[link(marker, "X")], documents=[]))
    assert "Import refused: 2 errors" in caplog.text
    assert "Import 1 saved: 2 parts, 1 BOM links, 0 documents" in caplog.text
    assert marker not in caplog.text


def test_only_the_base_name_of_a_file_is_saved(run, run_import, make_files, tmp_path):
    run_import(make_files())
    assert str(tmp_path) not in run("imports").out
    assert tmp_path.name.encode() not in DATABASE.read_bytes()


@pytest.mark.parametrize("encoding", ["ascii", "cp1252"])
def test_characters_the_terminal_cannot_show(make_files, tmp_path, encoding):
    files = make_files(bom=[link("A", "\u4e2d\u6587")])
    command = [sys.executable, "-m", "change_impact", "import", "--parts", files.parts]
    command += ["--bom", files.bom, "--documents", files.documents, "--db", tmp_path / "x.db"]
    environment = os.environ | {"PYTHONIOENCODING": encoding, "PYTHONUTF8": "0"}
    result = subprocess.run(command, capture_output=True, env=environment)
    assert result.returncode == 1
    assert b"\\u4e2d\\u6587" in result.stderr
    assert b"Total errors: 1" in result.stderr
