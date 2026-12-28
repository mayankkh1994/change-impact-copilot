"""Shared helpers. All data here is synthetic."""

import os
import socket
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from change_impact.cli import main
from change_impact.storage import (
    BomLink,
    Document,
    ImportData,
    Part,
    read_current_import,
    save_import,
)
from change_impact.validation import validate_files

SAMPLE_DATA = Path(__file__).parent.parent / "sample-data"

PARTS_HEADER = "part_number,revision,description,type,grade,lifecycle_state"
BOM_HEADER = "parent_part,child_part,quantity,unit"
DOCUMENTS_HEADER = "document_id,title,type,revision,part_number"


def part(number, revision="A", description="Test part", kind="component", state="released"):
    return f"{number},{revision},{description},{kind},,{state}"


def link(parent, child, quantity="1", unit="each"):
    return f"{parent},{child},{quantity},{unit}"


def document(number, part_number, title="Test document", kind="drawing", revision="A"):
    return f"{number},{title},{kind},{revision},{part_number}"


def csv_text(header, rows):
    return "\n".join([header, *rows]) + "\n"


def product(links, documents=(), states=None, more_parts=()):
    """Build imported data from (parent, child) pairs and (document ID, *part numbers)."""
    states = states or {}
    numbers = sorted({number for pair in links for number in pair} | set(more_parts))
    return ImportData(
        number=1,
        parts=[
            Part(number, "A", "Test part", "component", "", states.get(number, "released"))
            for number in numbers
        ],
        links=[BomLink(parent, child, Decimal(1), "each") for parent, child in sorted(links)],
        documents=[
            Document(number, "Test document", "drawing", "A", tuple(sorted(parts)))
            for number, *parts in sorted(documents)
        ],
    )


@pytest.fixture(autouse=True)
def no_network():
    """Fail every test that tries to use the network, even if the code hides the error (AC10.1).

    Only the literal addresses of this computer are allowed (005 AC15.1): asyncio connects to
    itself on Windows, and some tests start the web page. Looking up any name is refused.
    A key or an SDK setting of the person who runs the tests is also hidden.
    """
    attempts = []

    def guard(original, host_of):
        def check(*arguments, **options):
            if host_of(*arguments) in ("127.0.0.1", "::1"):
                return original(*arguments, **options)
            attempts.append(arguments[-1:])
            raise OSError("tests must not use the network")

        return check

    def host_of_address(_, address):
        return address[0] if isinstance(address, tuple) else None

    with pytest.MonkeyPatch.context() as patch:
        for name in [name for name in os.environ if name.upper().startswith("ANTHROPIC_")]:
            patch.delenv(name)
        for name in ("connect", "connect_ex"):
            original = getattr(socket.socket, name)
            patch.setattr(socket.socket, name, guard(original, host_of_address))
        patch.setattr(socket, "getaddrinfo", guard(socket.getaddrinfo, lambda host, *_: host))
        yield attempts
    assert not attempts, "the test tried to use the network"


@pytest.fixture(scope="session")
def sample_import(tmp_path_factory):
    """The sample data as the engine gets it: saved and read back."""
    database = tmp_path_factory.mktemp("sample") / "sample.db"
    names = ("parts.csv", "bom.csv", "documents.csv")
    save_import(database, validate_files(*(SAMPLE_DATA / name for name in names)))
    return read_current_import(database)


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
