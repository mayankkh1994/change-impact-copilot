"""The import itself, independent of the command line so a web page can use it too."""

import logging
from collections.abc import Sequence
from dataclasses import dataclass

from change_impact.problems import Problem
from change_impact.storage import StorageError, check_database, save_import
from change_impact.validation import Counts, PathLike, validate_files

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ImportResult:
    """What happened. If there are errors, nothing was saved and `number` is None."""

    number: int | None
    already_loaded: bool
    errors: list[Problem]
    warnings: list[Problem]
    notes: list[str]
    counts: Counts


def import_files(
    parts_path: PathLike,
    bom_path: PathLike,
    documents_path: PathLike,
    database: PathLike,
    display_names: Sequence[str] | None = None,
) -> ImportResult:
    """Check three files and save them as a new import, or save nothing.

    `display_names` are shown and saved in place of the names in the paths, in the same order.
    Raise StorageError if the database cannot be used.
    """
    try:
        check_database(database)  # before the files, which can take a while to check
        files = validate_files(parts_path, bom_path, documents_path, display_names)
        saved = None if files.errors else save_import(database, files)
    except StorageError as error:
        logger.info("Import failed: %s", type(error).__name__)
        raise
    counts = files.counts
    if saved is None:
        logger.info("Import refused: %d errors", len(files.errors))
    else:
        logger.info(
            "Import %d %s: %d parts, %d BOM links, %d documents",
            saved.number,
            "already loaded" if saved.already_loaded else "saved",
            counts.parts,
            counts.links,
            counts.documents,
        )
    return ImportResult(
        number=saved.number if saved else None,
        already_loaded=saved.already_loaded if saved else False,
        errors=files.errors,
        warnings=files.warnings,
        notes=files.notes,
        counts=counts,
    )
