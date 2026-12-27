"""Hostile content: saved unchanged, shown safely, never logged, no effect on an impact check.

The IDs in the first half belong to feature 001 (AC1.2, AC3.4). The impact tests cover the
security rules of feature 002.
"""

import csv
import logging
import os
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import DOCUMENTS_HEADER, PARTS_HEADER, SAMPLE_DATA, document, link, part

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


def test_impact_hostile_texts_do_not_change_the_result(run, run_import, make_files):
    """Every part and document carries a hostile text, and only the shown text differs."""
    numbers = [f"P{i}" for i in range(len(HOSTILE_TEXTS))]
    bom = [link(parent, child) for parent, child in zip(numbers, numbers[1:], strict=False)]
    outputs = []
    for texts in ([f"Plain text {number}" for number in numbers], HOSTILE_TEXTS):
        files = make_files(bom=bom)
        rows = list(zip(numbers, texts, strict=True))
        write_rows(files.parts, PARTS_HEADER, [[n, "A", t, "die", "", "released"] for n, t in rows])
        write_rows(
            files.documents, DOCUMENTS_HEADER, [[f"D-{n}", t, "drawing", "A", n] for n, t in rows]
        )
        run_import(files)
        result = run("impact", "--revise", numbers[-1])
        assert (result.code, result.err) == (0, "")
        for text in texts:
            assert result.out.count(show_value(text)) >= 2  # as a description and as a title
            result.out = result.out.replace(show_value(text), "TEXT")
        assert all(character.isprintable() or character == "\n" for character in result.out)
        outputs.append(result.out.split("\n", 1)[1])  # the first line has the import number
    assert f"Affected parts: {len(numbers) - 1}\n" in outputs[0]
    assert outputs[0] == outputs[1]


@pytest.mark.parametrize(
    "value",
    ["\x1b[2J\x07", "A\nError: none", "'); DROP TABLE parts; --", "\u202eA", "\ud800", INJECTION],
)
def test_impact_hostile_part_numbers_are_refused_and_escaped(run, run_import, make_files, value):
    run_import(make_files())
    before = DATABASE.read_bytes()
    result = run("impact", "--replace", value, value + "2", "--in", value + "3")
    assert (result.code, result.out) == (1, "")
    assert len(result.err.splitlines()) == 4  # three errors and the total
    assert show_value(value) in result.err
    assert all(character.isprintable() or character == "\n" for character in result.err)
    assert DATABASE.read_bytes() == before


def test_impact_long_unknown_values_are_cut(run, run_import, make_files):
    run_import(make_files())
    result = run("impact", "--replace", "X" * 5000, "Y" * 5000, "--in", "Z" * 5000)
    for letter in "XYZ":
        assert letter * 50 in result.err
        assert letter * 51 not in result.err


def test_impact_known_ids_are_never_cut(run, run_import, make_files):
    # These differ only in the last of 64 characters, so a cut ID would be ambiguous.
    low, old, top, other = ("N" * 63 + letter for letter in "ABCD")
    texts = {"description": "T" * 60, "state": "in_work"}
    run_import(
        make_files(
            parts=[part(number, **texts) for number in (low, old, top, other)],
            bom=[link(top, old), link(top, low), link(old, low)],
            documents=[document("M" * 64, top, title="U" * 60)],
        )
    )
    result = run("impact", "--replace", old, low)
    assert result.code == 0
    assert f"replace {old} with {low}" in result.out
    assert f"Path: {top} > {old} (change 1)" in result.out
    assert f"  {'M' * 64}, revision" in result.out
    assert f"Parts: {top}\n" in result.out
    for letter in "TU":
        assert f'"{letter * 50}..."' in result.out
        assert letter * 51 not in result.out
    assert result.err.count(f'"{low}"') == 2  # not released, and already used
    assert f'"{top}"' in result.err

    result = run("impact", "--remove", low, "--in", other, "--add", top, "--in", low)
    assert result.code == 1
    for number in (low, old, top, other):
        assert f'"{number}"' in result.err


def test_impact_logs_contain_no_part_numbers(run, run_import, make_files, caplog):
    marker = "CONFIDENTIAL-1"
    rows = {"parts": [part(marker, description=marker), part("X")], "bom": [link(marker, "X")]}
    run_import(make_files(**rows, documents=[document(marker, marker, title=marker)]))
    caplog.set_level(logging.DEBUG)
    assert marker in run("impact", "--revise", "X").out
    run("impact", "--remove", marker, "--revise", f"{marker}-2")
    assert "Impact on import 1: 1 changes, 1 affected parts, 1 affected documents" in caplog.text
    assert "Impact check refused: 2 errors" in caplog.text
    assert marker not in caplog.text
