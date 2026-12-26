"""A closed pipe gives one clear message and exit code 1 (001 AC9.4, 002 AC8.5)."""

import os
import subprocess
import sys

import pytest
from conftest import link, part

from change_impact.storage import list_imports

PARTS = 1500  # enough for an impact result that is larger than the output buffer


@pytest.fixture
def run_closed(tmp_path):
    """Run a command in its own process, with nobody reading its standard output."""

    def run_command(*arguments):
        read_end, write_end = os.pipe()
        os.close(read_end)
        try:
            return subprocess.run(
                [sys.executable, "-m", "change_impact", *arguments, "--db", tmp_path / "x.db"],
                stdout=write_end,
                stderr=subprocess.PIPE,
                text=True,
            )
        finally:
            os.close(write_end)

    return run_command


def check_message(result):
    [message] = result.stderr.splitlines()
    assert message.startswith("Error: The output could not be written completely (")
    assert result.returncode == 1
    return message


@pytest.fixture
def import_arguments(make_files):
    files = make_files(
        parts=[part("LOW"), *(part(f"P{i:04}") for i in range(PARTS))],
        bom=[link(f"P{i:04}", "LOW") for i in range(PARTS)],
        documents=[f"D,Title,drawing,A,P{PARTS - 1}"],
    )
    return ["import", "--parts", files.parts, "--bom", files.bom, "--documents", files.documents]


def test_import_says_what_was_saved(run_closed, import_arguments, tmp_path):
    message = check_message(run_closed(*import_arguments))
    assert message.endswith("Saved import 1: 1501 parts, 1500 BOM links, 1 documents.")
    assert len(list_imports(tmp_path / "x.db")) == 1
    message = check_message(run_closed(*import_arguments))
    assert message.endswith("already loaded as import 1. No new import was made.")


def test_imports_and_impact(run_closed, import_arguments, tmp_path):
    check_message(run_closed("imports"))  # without a database there is still one line to print
    command = [sys.executable, "-m", "change_impact", *import_arguments]
    subprocess.run([*command, "--db", tmp_path / "x.db"], check=True, capture_output=True)
    check_message(run_closed("imports"))
    check_message(run_closed("impact", "--revise", f"P{PARTS - 1}"))  # fails when flushed
    check_message(run_closed("impact", "--revise", "LOW"))  # fails during the write


def test_no_standard_output_at_all(run, run_import, make_files, monkeypatch):
    run_import(make_files())
    monkeypatch.setattr(sys, "stdout", None)
    result = run("impact", "--revise", "B")
    assert result.code == 1
    assert result.err.startswith("Error: The output could not be written completely")
