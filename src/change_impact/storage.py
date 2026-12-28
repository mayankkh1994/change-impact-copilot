"""Saves imports in SQLite and reads them back.

Every import is complete and is never changed. The one with the highest number is current.
"""

import os
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager, suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from change_impact.problems import escape_text
from change_impact.validation import Counts, PathLike, ValidatedFiles

APPLICATION_ID = 0x43494331  # "CIC1", marks a database as this tool's own
SCHEMA_VERSION = 1

_SQLITE_HEADER = b"SQLite format 3\0"

_SCHEMA = (
    """CREATE TABLE imports (
        number INTEGER PRIMARY KEY,
        imported_at TEXT NOT NULL,
        parts_file TEXT NOT NULL,
        bom_file TEXT NOT NULL,
        documents_file TEXT NOT NULL,
        parts_sha256 TEXT NOT NULL,
        bom_sha256 TEXT NOT NULL,
        documents_sha256 TEXT NOT NULL,
        part_count INTEGER NOT NULL,
        link_count INTEGER NOT NULL,
        document_count INTEGER NOT NULL
    )""",
    """CREATE TABLE parts (
        import_number INTEGER NOT NULL REFERENCES imports,
        part_number TEXT NOT NULL,
        revision TEXT NOT NULL,
        description TEXT NOT NULL,
        type TEXT NOT NULL,
        grade TEXT NOT NULL,
        lifecycle_state TEXT NOT NULL,
        PRIMARY KEY (import_number, part_number)
    ) WITHOUT ROWID""",
    """CREATE TABLE bom_links (
        import_number INTEGER NOT NULL REFERENCES imports,
        parent_part TEXT NOT NULL,
        child_part TEXT NOT NULL,
        quantity TEXT NOT NULL, -- decimal text, so it stays exact
        unit TEXT NOT NULL,
        PRIMARY KEY (import_number, parent_part, child_part),
        FOREIGN KEY (import_number, parent_part) REFERENCES parts (import_number, part_number),
        FOREIGN KEY (import_number, child_part) REFERENCES parts (import_number, part_number)
    ) WITHOUT ROWID""",
    "CREATE INDEX bom_links_by_child ON bom_links (import_number, child_part)",
    """CREATE TABLE documents (
        import_number INTEGER NOT NULL REFERENCES imports,
        document_id TEXT NOT NULL,
        title TEXT NOT NULL,
        type TEXT NOT NULL,
        revision TEXT NOT NULL,
        PRIMARY KEY (import_number, document_id)
    ) WITHOUT ROWID""",
    """CREATE TABLE document_parts (
        import_number INTEGER NOT NULL REFERENCES imports,
        document_id TEXT NOT NULL,
        part_number TEXT NOT NULL,
        PRIMARY KEY (import_number, document_id, part_number),
        FOREIGN KEY (import_number, document_id)
            REFERENCES documents (import_number, document_id),
        FOREIGN KEY (import_number, part_number) REFERENCES parts (import_number, part_number)
    ) WITHOUT ROWID""",
)


class StorageError(Exception):
    """The database cannot be used. The message is safe to display."""


class DatabaseLockedError(StorageError):
    """Another program is using the database at the moment, so a later try can succeed."""


@dataclass(frozen=True, slots=True)
class Part:
    part_number: str
    revision: str
    description: str
    type: str
    grade: str
    lifecycle_state: str


@dataclass(frozen=True, slots=True)
class BomLink:
    parent_part: str
    child_part: str
    quantity: Decimal
    unit: str


@dataclass(frozen=True, slots=True)
class Document:
    document_id: str
    title: str
    type: str
    revision: str
    part_numbers: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ImportId:
    """Tells imports apart, also two with the same number because the database was replaced."""

    number: int
    imported_at: str
    sha256s: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ImportSummary:
    number: int
    imported_at: datetime
    parts_file: str
    bom_file: str
    documents_file: str
    counts: Counts
    id: ImportId


@dataclass(frozen=True, slots=True)
class ImportData:
    """Everything in one import, sorted by part number or document ID."""

    number: int
    parts: list[Part]
    links: list[BomLink]
    documents: list[Document]
    id: ImportId | None = None
    """None only for data that is not from a database."""


@dataclass(frozen=True, slots=True)
class SaveResult:
    number: int
    already_loaded: bool


def check_database(path: PathLike) -> bool:
    """Return whether the database exists. Raise StorageError if the path cannot be used.

    Only the file header is read, so a file that belongs to something else is never touched.
    An empty file counts as a database that does not exist yet.
    """
    shown = escape_text(str(path))
    if not os.path.lexists(path):
        if not os.path.isdir(os.path.dirname(os.path.abspath(path))):
            raise StorageError(f"The folder of the database {shown} does not exist.")
        return False
    if not os.path.isfile(path):
        raise StorageError(f"The database path {shown} is not a file.")
    try:
        with open(path, "rb") as file:
            header = file.read(100)
    except OSError as error:
        raise StorageError(
            f"The database {shown} cannot be opened ({type(error).__name__})."
        ) from error
    if not header:
        return False
    # Offsets from the SQLite file format: 60 is the user version, 68 the application ID.
    if (
        not header.startswith(_SQLITE_HEADER)
        or int.from_bytes(header[68:72], "big") != APPLICATION_ID
    ):
        raise StorageError(f"The file {shown} is not a Change Impact Copilot database.")
    if int.from_bytes(header[60:64], "big") != SCHEMA_VERSION:
        raise StorageError(f"The database {shown} was made by another version of this tool.")
    return True


@contextmanager
def _connect(path: PathLike, lock_seconds: float | None = None) -> Iterator[sqlite3.Connection]:
    try:
        # The absolute path keeps SQLite from giving names like ":memory:" a special meaning.
        options = {} if lock_seconds is None else {"timeout": lock_seconds}
        connection = sqlite3.connect(os.path.abspath(path), isolation_level=None, **options)
        with closing(connection):
            connection.execute("PRAGMA foreign_keys = ON")
            yield connection
    except sqlite3.Error as error:
        code = getattr(error, "sqlite_errorcode", 0) & 0xFF  # without the details in higher bits
        kind = DatabaseLockedError if code == sqlite3.SQLITE_BUSY else StorageError
        raise kind(f"The database {escape_text(str(path))} cannot be used ({error}).") from error


def save_import(path: PathLike, files: ValidatedFiles) -> SaveResult:
    """Save files that passed all checks as the new current import, or change nothing.

    The empty tables are saved first, in their own short transaction. If a first import is
    killed later, the file is then already marked as this tool's database, so the next command
    accepts it and SQLite removes the unfinished data.
    """
    if files.errors:
        raise ValueError("files with errors must not be saved")
    check_database(path)
    is_new_file = not os.path.lexists(path)
    try:
        with _connect(path) as connection:
            with _transaction(connection):
                _create_tables(connection)
            with _transaction(connection):
                return _save(connection, files)
    except BaseException:
        if is_new_file:
            _remove_if_empty(path)
        raise


@contextmanager
def _transaction(connection: sqlite3.Connection) -> Iterator[None]:
    connection.execute("BEGIN IMMEDIATE")
    try:
        yield
        connection.execute("COMMIT")
    except BaseException:
        if connection.in_transaction:
            connection.execute("ROLLBACK")
        raise


def _remove_if_empty(path: PathLike) -> None:
    with suppress(OSError):
        if os.path.getsize(path) == 0:
            os.unlink(path)


def _has_tables(connection: sqlite3.Connection) -> bool:
    """Whether the tables exist. They do not if creating them was itself interrupted."""
    return connection.execute("SELECT 1 FROM sqlite_master").fetchone() is not None


def _create_tables(connection: sqlite3.Connection) -> None:
    if not _has_tables(connection):
        for statement in _SCHEMA:
            connection.execute(statement)
        connection.execute(f"PRAGMA application_id = {APPLICATION_ID}")
        connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def _save(connection: sqlite3.Connection, files: ValidatedFiles) -> SaveResult:
    inputs = (files.parts, files.bom, files.documents)
    hashes = tuple(file.sha256 for file in inputs)
    current = connection.execute(
        "SELECT number, parts_sha256, bom_sha256, documents_sha256 "
        "FROM imports ORDER BY number DESC LIMIT 1"
    ).fetchone()
    if current and current[1:] == hashes:
        return SaveResult(current[0], already_loaded=True)

    number = current[0] + 1 if current else 1
    counts = files.counts
    connection.execute(
        "INSERT INTO imports VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            number,
            datetime.now(UTC).isoformat(timespec="seconds"),
            *(file.name for file in inputs),
            *hashes,
            counts.parts,
            counts.links,
            counts.documents,
        ),
    )
    connection.executemany(
        "INSERT INTO parts VALUES (:import_number, :part_number, :revision, :description, "
        ":type, :grade, :lifecycle_state)",
        ({"import_number": number, **row.values} for row in files.parts.rows),
    )
    connection.executemany(
        "INSERT INTO bom_links VALUES (:import_number, :parent_part, :child_part, "
        ":quantity, :unit)",
        ({"import_number": number, **row.values} for row in files.bom.rows),
    )
    documents = {row.values["document_id"]: row.values for row in files.documents.rows}
    connection.executemany(
        "INSERT INTO documents VALUES (:import_number, :document_id, :title, :type, :revision)",
        ({"import_number": number, **values} for values in documents.values()),
    )
    connection.executemany(
        "INSERT INTO document_parts VALUES (:import_number, :document_id, :part_number)",
        ({"import_number": number, **row.values} for row in files.documents.rows),
    )
    return SaveResult(number, already_loaded=False)


def list_imports(path: PathLike, lock_seconds: float | None = None) -> list[ImportSummary]:
    """Return all imports, newest first. The first one is current.

    `lock_seconds` is how long to wait for a database that another program has locked. SQLite counts
    only the pauses between its tries, so the real time can be about 1.5 times as long.
    """
    if not check_database(path):
        return []
    with _connect(path, lock_seconds) as connection:
        if not _has_tables(connection):
            return []
        rows = connection.execute(
            "SELECT number, imported_at, parts_file, bom_file, documents_file, "
            "part_count, link_count, document_count, parts_sha256, bom_sha256, documents_sha256 "
            "FROM imports ORDER BY number DESC"
        ).fetchall()
    return [
        ImportSummary(
            row[0],
            datetime.fromisoformat(row[1]),
            *row[2:5],
            Counts(*row[5:8]),
            ImportId(row[0], row[1], row[8:]),
        )
        for row in rows
    ]


def read_current_import(path: PathLike) -> ImportData | None:
    """Return the current import, or None if there is none."""
    return _read(path, "SELECT max(number) FROM imports", ())


def read_import(path: PathLike, number: int) -> ImportData | None:
    """Return the import with this number, or None if it does not exist."""
    return _read(path, "SELECT number FROM imports WHERE number = ?", (number,))


def _read(path: PathLike, find_number: str, parameters: tuple[int, ...]) -> ImportData | None:
    if not check_database(path):
        return None
    with _connect(path) as connection:
        connection.execute("BEGIN")  # all queries see the same state
        if not _has_tables(connection):
            return None
        found = connection.execute(find_number, parameters).fetchone()
        if not found or found[0] is None:
            return None
        number = found[0]
        imported_at, *hashes = connection.execute(
            "SELECT imported_at, parts_sha256, bom_sha256, documents_sha256 "
            "FROM imports WHERE number = ?",
            (number,),
        ).fetchone()
        parts = [
            Part(*row)
            for row in connection.execute(
                "SELECT part_number, revision, description, type, grade, lifecycle_state "
                "FROM parts WHERE import_number = ? ORDER BY part_number",
                (number,),
            )
        ]
        links = [
            BomLink(parent, child, Decimal(quantity), unit)
            for parent, child, quantity, unit in connection.execute(
                "SELECT parent_part, child_part, quantity, unit "
                "FROM bom_links WHERE import_number = ? ORDER BY parent_part, child_part",
                (number,),
            )
        ]
        document_parts: dict[str, list[str]] = {}
        for document_id, part_number in connection.execute(
            "SELECT document_id, part_number FROM document_parts "
            "WHERE import_number = ? ORDER BY document_id, part_number",
            (number,),
        ):
            document_parts.setdefault(document_id, []).append(part_number)
        documents = [
            Document(*row, part_numbers=tuple(document_parts[row[0]]))
            for row in connection.execute(
                "SELECT document_id, title, type, revision "
                "FROM documents WHERE import_number = ? ORDER BY document_id",
                (number,),
            )
        ]
    return ImportData(number, parts, links, documents, ImportId(number, imported_at, tuple(hashes)))
