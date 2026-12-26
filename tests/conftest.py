"""Shared helpers. All data here is synthetic."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from change_impact.cli import main

SAMPLE_DATA = Path(__file__).parent.parent / "sample-data"

PARTS_HEADER = "part_number,revision,description,type,grade,lifecycle_state"
BOM_HEADER = "parent_part,child_part,quantity,unit"
DOCUMENTS_HEADER = "document_id,title,type,revision,part_number"


def part(number, revision="A", description="Test part", kind="component"):
    return f"{number},{revision},{description},{kind},,released"


def link(parent, child, quantity="1", unit="each"):
    return f"{parent},{child},{quantity},{unit}"


def document(number, part_number, title="Test document", kind="drawing", revision="A"):
    return f"{number},{title},{kind},{revision},{part_number}"


def csv_text(header, rows):
    return "\n".join([header, *rows]) + "\n"


@pytest.fixture
def sample():
    return SimpleNamespace(
        parts=SAMPLE_DATA / "parts.csv",
        bom=SAMPLE_DATA / "bom.csv",
        documents=SAMPLE_DATA / "documents.csv",
    )


@pytest.fixture
def make_files(tmp_path):
    """Write three files from lists of rows. The defaults are a small valid set."""

    def make(parts=None, bom=None, documents=None, folder="input"):
        target = tmp_path / folder
        target.mkdir(exist_ok=True)
        contents = {
            "parts": csv_text(PARTS_HEADER, parts or [part("A"), part("B"), part("C")]),
            "bom": csv_text(BOM_HEADER, bom or [link("A", "B"), link("B", "C")]),
            "documents": csv_text(
                DOCUMENTS_HEADER, [document("DOC-1", "A")] if documents is None else documents
            ),
        }
        files = SimpleNamespace()
        for name, text in contents.items():
            path = target / f"{name}.csv"
            path.write_text(text, encoding="utf-8", newline="")
            setattr(files, name, path)
        return files

    return make


@pytest.fixture
def run(tmp_path, monkeypatch, capsys):
    """Run a command in an empty folder and return its exit code, output and error output."""
    folder = tmp_path / "work"
    folder.mkdir()
    monkeypatch.chdir(folder)

    def run_command(*arguments):
        code = main([str(argument) for argument in arguments])
        captured = capsys.readouterr()
        assert "Traceback" not in captured.out + captured.err  # AC9.4
        return SimpleNamespace(code=code, out=captured.out, err=captured.err)

    return run_command


@pytest.fixture
def run_import(run):
    def run_with_files(files, *options):
        return run(
            *("import", "--parts", files.parts, "--bom", files.bom),
            *("--documents", files.documents, *options),
        )

    return run_with_files
