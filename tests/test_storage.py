"""Saving and reading back (AC1.2, AC1.3, AC4.6, AC7.1 to AC7.3, AC9.3)."""

import csv
import sqlite3
from dataclasses import astuple
from decimal import Decimal

import pytest
from conftest import document, link, part

from change_impact.storage import (
    APPLICATION_ID,
    SCHEMA_VERSION,
    StorageError,
    list_imports,
    read_current_import,
    read_import,
    save_import,
)
from change_impact.validation import Counts, validate_files


@pytest.fixture
def database(tmp_path):
    return tmp_path / "test.db"


def save(database, files):
    return save_import(database, validate_files(files.parts, files.bom, files.documents))


def file_rows(path):
    with path.open(encoding="utf-8", newline="") as file:
        return sorted(tuple(row) for row in list(csv.reader(file))[1:])


def test_ac1_2_and_ac1_3_every_value_is_read_back(database, sample):
    assert save(database, sample).number == 1
    data = read_current_import(database)
    assert [astuple(part) for part in data.parts] == file_rows(sample.parts)
    assert [
        (link.parent_part, link.child_part, str(link.quantity), link.unit) for link in data.links
    ] == file_rows(sample.bom)
    assert [
        (doc.document_id, doc.title, doc.type, doc.revision, *doc.part_numbers)
        for doc in data.documents
    ] == file_rows(sample.documents)

    quantities = {(link.parent_part, link.child_part): link.quantity for link in data.links}
    assert quantities["FG-1001", "PK-6001"] == Decimal("0.0004")
    assert "MC-4002" in {part.part_number for part in data.parts}


def test_ac4_6_document_with_several_parts_is_stored_once(database, make_files):
    save(database, make_files(documents=[document("D1", "B"), document("D1", "A")]))
    [stored] = read_current_import(database).documents
    assert stored.part_numbers == ("A", "B")
    assert list_imports(database)[0].counts == Counts(parts=3, links=2, documents=1)


def test_ac7_1_and_ac7_2_new_import_replaces_the_current_one(database, make_files):
    save(database, make_files())
    first = read_current_import(database)
    changed = make_files(
        parts=[part("A", revision="B"), part("NEW")],
        bom=[link("A", "NEW", "2.50")],
        documents=[document("DOC-2", "NEW")],
    )
    assert save(database, changed).number == 2

    current = read_current_import(database)
    assert current.number == 2
    assert [(p.part_number, p.revision) for p in current.parts] == [("A", "B"), ("NEW", "A")]
    assert [astuple(item) for item in current.links] == [("A", "NEW", Decimal("2.50"), "each")]
    assert [item.document_id for item in current.documents] == ["DOC-2"]
    assert read_import(database, 1) == first
    assert read_import(database, 2) == current
    assert read_import(database, 3) is None


def test_ac7_3_error_partway_through_saving_changes_nothing(database, make_files):
    save(database, make_files())
    before = read_current_import(database)
    connection = sqlite3.connect(database)
    connection.execute(
        "CREATE TRIGGER fail BEFORE INSERT ON document_parts "
        "BEGIN SELECT RAISE(ABORT, 'simulated failure'); END"
    )
    connection.close()

    with pytest.raises(StorageError, match="simulated failure"):
        save(database, make_files(parts=[part("A"), part("B"), part("C"), part("D")]))
    assert [item.number for item in list_imports(database)] == [1]
    assert read_current_import(database) == before
    connection = sqlite3.connect(database)
    for table in ("parts", "bom_links", "documents", "document_parts"):
        query = f"SELECT count(*) FROM {table} WHERE import_number <> 1"  # noqa: S608
        assert connection.execute(query).fetchone() == (0,)
    connection.close()


def test_ac7_3_failed_first_import_leaves_no_file(database, make_files, monkeypatch):
    monkeypatch.setattr("change_impact.storage._SCHEMA", ("CREATE TABLE broken (",))
    with pytest.raises(StorageError):
        save(database, make_files())
    assert not database.exists()


def test_files_with_errors_cannot_be_saved(database, make_files):
    with pytest.raises(ValueError, match="errors"):
        save(database, make_files(bom=[link("A", "UNKNOWN")]))
    assert not database.exists()


def test_ac9_3_paths_that_cannot_be_opened(tmp_path, make_files):
    files = make_files()
    for path in (tmp_path, tmp_path / "missing" / "test.db"):
        with pytest.raises(StorageError):
            save(path, files)
    assert not (tmp_path / "missing").exists()


@pytest.mark.parametrize("kind", ["text", "other database", "damaged"])
def test_ac9_3_other_files_stay_unchanged(database, make_files, kind):
    if kind == "text":
        database.write_text("part_number,revision\n")
    elif kind == "other database":
        connection = sqlite3.connect(database)
        connection.execute("CREATE TABLE notes (text)")
        connection.close()
    else:
        save(database, make_files())
        database.write_bytes(database.read_bytes()[:3000])
    before = database.read_bytes()
    for action in (list_imports, read_current_import):
        with pytest.raises(StorageError):
            action(database)
    with pytest.raises(StorageError):
        save(database, make_files(parts=[part("A"), part("B"), part("C"), part("D")]))
    assert database.read_bytes() == before


def test_ac9_3_database_in_use_gives_a_clear_error(database, make_files, monkeypatch):
    save(database, make_files())
    real_connect = sqlite3.connect
    blocker = real_connect(database, isolation_level=None)
    blocker.execute("BEGIN IMMEDIATE")
    monkeypatch.setattr(
        sqlite3, "connect", lambda *args, **kwargs: real_connect(*args, timeout=0, **kwargs)
    )
    with pytest.raises(StorageError, match="locked"):
        save(database, make_files(documents=[]))
    blocker.close()


def test_reading_without_a_database_creates_no_file(database):
    assert list_imports(database) == []
    assert read_current_import(database) is None
    assert not database.exists()


def test_empty_file_is_treated_as_a_new_database(database, make_files):
    database.touch()
    assert list_imports(database) == []
    assert save(database, make_files()).number == 1


def test_marked_database_without_tables_can_be_used(database, make_files):
    connection = sqlite3.connect(database)
    connection.execute(f"PRAGMA application_id = {APPLICATION_ID}")
    connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    connection.close()
    assert list_imports(database) == []
    assert read_current_import(database) is None
    assert save(database, make_files()).number == 1
