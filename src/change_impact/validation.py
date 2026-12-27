"""Runs every check on the three files and collects the results."""

import os
from collections.abc import Sequence
from dataclasses import dataclass

from change_impact.bom_structure import check_structure
from change_impact.consistency import (
    check_bom,
    check_documents,
    check_parts,
    known_part_numbers,
)
from change_impact.formats import BOM, DOCUMENTS, PARTS
from change_impact.problems import FILE_ORDER, Problem
from change_impact.reader import read_file
from change_impact.values import CheckedRow, check_values

PathLike = str | os.PathLike[str]


@dataclass(frozen=True)
class Counts:
    parts: int
    links: int
    documents: int


@dataclass(frozen=True)
class InputFile:
    name: str
    sha256: str
    rows: list[CheckedRow]


@dataclass(frozen=True)
class ValidatedFiles:
    """The result of all checks. The rows may be saved only if `errors` is empty."""

    parts: InputFile
    bom: InputFile
    documents: InputFile
    errors: list[Problem]
    warnings: list[Problem]
    notes: list[str]

    @property
    def counts(self) -> Counts:
        document_ids = {row.values["document_id"] for row in self.documents.rows}
        return Counts(len(self.parts.rows), len(self.bom.rows), len(document_ids))


def validate_files(
    parts_path: PathLike,
    bom_path: PathLike,
    documents_path: PathLike,
    display_names: Sequence[str] | None = None,
) -> ValidatedFiles:
    """Check the files. `display_names` replace the names in the paths, in the same order."""
    errors: list[Problem] = []
    warnings: list[Problem] = []
    notes: list[str] = []
    files: list[InputFile] = []
    complete: list[bool] = []

    paths = (parts_path, bom_path, documents_path)
    names = display_names or (None, None, None)
    for path, name, file_format in zip(paths, names, (PARTS, BOM, DOCUMENTS), strict=True):
        content = read_file(path, file_format, name)
        rows, value_errors = check_values(content.rows, file_format, content.name)
        errors += content.errors + value_errors
        warnings += content.warnings
        files.append(InputFile(content.name, content.sha256, rows))
        complete.append(content.is_complete)
    parts, bom, documents = files

    if complete[2] and not documents.rows:
        warnings.append(Problem("documents", documents.name, "no documents were loaded"))
    known_parts = None
    if complete[0]:
        known_parts = known_part_numbers(parts.rows)
    else:
        notes.append(
            "The check for unknown parts was skipped, because the parts file could not be read."
        )

    errors += check_parts(parts.rows, parts.name)
    errors += check_bom(bom.rows, known_parts, bom.name)
    errors += check_documents(documents.rows, known_parts, documents.name)
    structure_errors, structure_notes = check_structure(bom.rows, bom.name)
    errors += structure_errors
    notes += structure_notes

    # Problems about a whole file come before those about its rows.
    errors.sort(key=lambda error: (FILE_ORDER[error.kind], error.row or 0))
    return ValidatedFiles(parts, bom, documents, errors, warnings, notes)
