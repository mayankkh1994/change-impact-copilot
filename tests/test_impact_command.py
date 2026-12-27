"""The impact command (AC1.6, AC3.4, R5 exit codes, AC5.7, AC7.3, AC7.4, R8)."""

import logging
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import link, part

from change_impact.cli import main

DATABASE = Path("change_impact.db")
ECR_001 = ["--replace", "WB-4201", "WB-4202", "--in", "AS-1100"]

ECR_001_OUTPUT = """\
Impact on import 1

Changes: 1
  1. replace WB-4201 with WB-4202 in AS-1100 (start part AS-1100)

Removed parts: 1
  WB-4201, revision A, "Bond wire gold 25um", released

Added parts: 1
  WB-4202, revision A, "Bond wire copper 25um", released

Revised parts: 0
  There are no revised parts.

Affected parts: 3
  AS-1100, revision C, "Packaged die QFN48", released
    Path: AS-1100 > WB-4201 (change 1)
  FG-1001, revision B, "Sensor controller QFN48", released
    Path: FG-1001 > AS-1100 > WB-4201 (change 1)
  FG-1002, revision A, "Sensor controller QFN48 automotive", released
    Path: FG-1002 > AS-1100 > WB-4201 (change 1)

Affected documents: 8
  DOC-001, revision C, "QFN48 assembly drawing"
    Parts: AS-1100
  DOC-002, revision B, "QFN48 wire bond process specification"
    Parts: AS-1100
  DOC-003, revision B, "Sensor controller datasheet"
    Parts: FG-1001
  DOC-004, revision A, "Sensor controller automotive datasheet"
    Parts: FG-1002
  DOC-005, revision A, "Sensor controller automotive qualification report"
    Parts: FG-1002
  DOC-006, revision B, "Sensor controller material declaration"
    Parts: FG-1001
  DOC-007, revision A, "Gold wire material specification"
    Parts: WB-4201
  DOC-008, revision A, "Copper wire material specification"
    Parts: WB-4202
"""


@pytest.fixture
def impact(run, run_import, sample):
    """Import the sample data and return a function that runs the impact command on it."""
    assert run_import(sample).code == 0
    return lambda *options: run("impact", *options)


def test_ac8_1_full_output(impact):
    result = impact(*ECR_001)
    assert (result.code, result.err) == (0, "")
    assert result.out == ECR_001_OUTPUT


def test_ac1_6_no_affected_parts(impact):
    result = impact("--revise", "FG-1001")
    assert (result.code, result.err) == (0, "")
    assert "Affected parts: 0\n  There are no affected parts.\n" in result.out
    assert "Affected documents: 2\n" in result.out


def test_ac3_4_no_affected_documents(run, run_import, make_files):
    run_import(make_files(documents=[]))
    result = run("impact", "--revise", "C")
    assert result.code == 0
    assert "Affected documents: 0\n  There are no affected documents.\n" in result.out


def test_ac8_2_each_in_belongs_to_the_change_before_it(impact):
    result = impact(
        *("--remove", "MC-4001", "--in", "AS-2100", "--revise", "PK-6001"),
        *("--add", "SB-3001", "--db", DATABASE, "--in", "AS-2100"),
    )
    assert result.code == 0
    changes = re.findall(r"^  \d\. .*", result.out, re.MULTILINE)
    assert changes == [
        "  1. remove MC-4001 in AS-2100 (start part AS-2100)",
        "  2. revise PK-6001 (start part PK-6001)",
        "  3. add SB-3001 in AS-2100 (start part AS-2100)",
    ]


@pytest.mark.parametrize(
    ("options", "message"),
    [
        ([], "give at least one"),
        (["--db", "x.db"], "give at least one"),
        (["--revise", "A", "--force"], "--force"),
        (["--rev", "A"], "--rev"),
        (["--in", "A"], "must follow the change"),
        (["--in", "A", "--remove", "B"], "must follow the change"),
        (["--remove", "B", "--in", "A", "--in", "C"], "only once"),
        (["--remove", "B", "--in", "", "--in", "C"], "only once"),
        (["--replace", "A"], "--replace"),
        (["--remove"], "--remove"),
        (["--remove", "A", "B"], "B"),
        (["--remove", "A", "--in"], "--in"),
    ],
)
def test_ac8_3_wrong_options_show_usage(options, message, capsys):
    with pytest.raises(SystemExit) as stopped:
        main(["impact", *options])
    assert stopped.value.code == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("usage: python -m change_impact impact [-h]")
    assert message in captured.err.splitlines()[-1]


@pytest.mark.parametrize(
    ("options", "expected"),
    [
        pytest.param(["--revise", "NO-1"], 'part "NO-1"', id="ac5_1"),
        pytest.param(["--remove", "MC-4001", "--in", "FG-1001"], '"AS-2100"', id="ac5_2"),
        pytest.param(["--remove", "FG-1001"], "not used in any", id="ac5_3"),
        pytest.param(["--add", "SB-3001"], "also give the assembly", id="ac5_4_add"),
        pytest.param(["--revise", "WB-4201", "--in", "AS-1100"], "leave out", id="ac5_4_revise"),
        pytest.param(["--replace", "WB-4201", "WB-4201"], "use a revision", id="ac5_5"),
        pytest.param(["--add", "FG-1001", "--in", "AS-1100"], "circular", id="ac5_6"),
    ],
)
def test_r5_wrong_changes_exit_with_1(impact, options, expected):
    result = impact("--revise", "PK-6001", *options)
    assert (result.code, result.out) == (1, "")
    [error, total] = result.err.splitlines()
    assert error.startswith("Error: change 2: ")
    assert expected in error
    assert total == "No impact is reported. Total errors: 1"


def test_ac4_3_more_than_20_changes(impact):
    result = impact(*(word for i in range(21) for word in ("--revise", f"P{i}")))
    assert (result.code, result.out) == (1, "")
    assert "the limit is 20" in result.err


def test_ac5_7_no_import(run, tmp_path):
    for options in ([], ["--db", tmp_path / "other.db"]):
        result = run("impact", *ECR_001, *options)
        assert (result.code, result.out) == (1, "")
        assert "Import data first" in result.err
    assert not DATABASE.exists()
    assert not (tmp_path / "other.db").exists()


def test_r6_warnings_do_not_change_the_result(impact):
    result = impact("--replace", "MC-4001", "MC-4002")
    assert result.code == 0
    assert result.err == 'Warning: replacement "MC-4002" is not released: its state is in_review\n'
    assert "Affected parts: 5\n" in result.out
    assert "Warning" not in result.out


def test_ac7_3_two_processes_give_the_same_output(impact):
    command = [sys.executable, "-m", "change_impact", "impact", *ECR_001]
    command += ["--revise", "PK-6001", "--replace", "MC-4001", "MC-4002"]
    results = [
        subprocess.run(command, capture_output=True, env=os.environ | {"PYTHONHASHSEED": seed})
        for seed in ("1", "2")
    ]
    assert results[0].returncode == 0
    assert b"Affected parts: 5" in results[0].stdout
    assert results[0].stdout == results[1].stdout
    assert results[0].stderr == results[1].stderr


def test_ac7_4_the_database_does_not_change(impact):
    before = DATABASE.read_bytes()
    assert impact(*ECR_001).code == 0
    assert impact("--revise", "NO-1").code == 1
    assert DATABASE.read_bytes() == before
    assert os.listdir() == [DATABASE.name]


def test_the_current_import_is_used(impact, run_import, make_files):
    run_import(make_files())
    result = impact("--revise", "B")
    assert result.out.startswith("Impact on import 2\n")
    assert impact(*ECR_001).code == 1


def test_ac8_4_long_results_are_printed_in_full(run, run_import, make_files):
    count = 1500
    files = make_files(
        parts=[part("LOW"), *(part(f"P{i:04}") for i in range(count))],
        bom=[link(f"P{i:04}", "LOW") for i in range(count)],
        documents=[f"D{i:04},Title,drawing,A,P{i:04}" for i in range(count)],
    )
    run_import(files)
    result = run("impact", "--revise", "LOW")
    assert f"Affected parts: {count}\n" in result.out
    assert result.out.count(" > LOW (change 1)\n") == count
    assert len(re.findall(r"^  D\d{4}, ", result.out, re.MULTILINE)) == count


def test_ac8_5_database_that_cannot_be_used(run, tmp_path, caplog):
    caplog.set_level(logging.INFO)
    other = tmp_path / "notes.txt"
    other.write_text("hello")
    for path in (other, tmp_path, tmp_path / "missing" / "x.db"):
        result = run("impact", *ECR_001, "--db", path)
        assert (result.code, result.out) == (1, "")
        assert result.err.startswith("Error: The ")
    assert other.read_text() == "hello"
    assert "Impact check failed: StorageError" in caplog.text


@pytest.mark.parametrize("problem", [KeyboardInterrupt, RuntimeError])
def test_ac8_5_interrupted_or_unexpected(impact, monkeypatch, problem):
    def fail(*_):
        raise problem("internal detail")

    monkeypatch.setattr("change_impact.cli.find_impact", fail)
    result = impact(*ECR_001)
    assert result.out == ""
    if problem is KeyboardInterrupt:
        assert result.code == 130
        assert result.err.startswith("Cancelled. The impact check did not finish.")
        assert "saved" not in result.err
    else:
        assert result.code == 1
        assert result.err == "Error: Unexpected problem (RuntimeError).\n"
