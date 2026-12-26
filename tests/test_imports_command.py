"""The imports command (AC7.5)."""

import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

DEFAULT_DATABASE = Path("change_impact.db")


def test_ac7_5_no_database_file(run, tmp_path):
    for options in ([], ["--db", tmp_path / "other.db"]):
        result = run("imports", *options)
        assert result.code == 0
        assert result.out == "There are no imports yet.\n"
    assert not DEFAULT_DATABASE.exists()
    assert not (tmp_path / "other.db").exists()


def test_ac7_5_imports_are_listed_and_the_current_one_is_marked(run, run_import, make_files):
    run_import(make_files())
    run_import(make_files(documents=[]))
    result = run("imports")
    assert result.code == 0
    newest, oldest = result.out.splitlines()
    assert newest.startswith("Import 2 (current): ")
    assert oldest.startswith("Import 1: ")
    assert "3 parts, 2 BOM links, 0 documents" in newest
    assert "3 parts, 2 BOM links, 1 documents" in oldest
    for line in (newest, oldest):
        assert line.endswith("from parts.csv, bom.csv, documents.csv")
        time = re.search(r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) UTC", line)[1]
        age = datetime.now(UTC) - datetime.fromisoformat(f"{time}+00:00")
        assert timedelta(0) <= age < timedelta(minutes=1)


def test_file_that_is_not_a_database(run, tmp_path):
    path = tmp_path / "notes.txt"
    path.write_text("hello")
    result = run("imports", "--db", path)
    assert result.code == 1
    assert "not a Change Impact Copilot database" in result.err
    assert path.read_text() == "hello"
