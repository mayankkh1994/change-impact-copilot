"""Finds rows that contradict each other, within a file or between files.

Values already reported as invalid are left out, so one mistake gives one error.
"""

from collections.abc import Set

from change_impact.problems import Problem, show_value
from change_impact.values import CheckedRow


def known_part_numbers(parts: list[CheckedRow]) -> set[str]:
    """All part numbers in the parts file. An invalid one is included: it is already reported."""
    return {part.values["part_number"] for part in parts}


def check_parts(parts: list[CheckedRow], file_name: str) -> list[Problem]:
    errors = []
    first_rows: dict[str, int] = {}
    first_spellings: dict[str, tuple[str, int]] = {}
    for part in parts:
        number = part.valid("part_number")
        if number is None:
            continue
        spelling, spelling_row = first_spellings.setdefault(number.lower(), (number, part.row))
        if number in first_rows:
            message = f"part number {show_value(number)} is already on row {first_rows[number]}"
        elif spelling != number:
            message = (
                f"part number {show_value(number)} differs only in upper and lower case "
                f"from {show_value(spelling)} on row {spelling_row}"
            )
        else:
            message = None
        first_rows.setdefault(number, part.row)
        if message:
            errors.append(Problem("parts", file_name, message, part.row, "part_number"))
    return errors


def check_bom(
    links: list[CheckedRow], known_parts: Set[str] | None, file_name: str
) -> list[Problem]:
    """Check the BOM rows. `known_parts` is None if the parts file could not be read."""
    errors = []
    first_rows: dict[tuple[str, str], int] = {}
    for link in links:
        for column in ("parent_part", "child_part"):
            errors += _check_reference(link, column, known_parts, "bom", file_name)
        parent, child = link.valid("parent_part"), link.valid("child_part")
        if parent is None or child is None:
            continue
        first_row = first_rows.setdefault((parent, child), link.row)
        if first_row != link.row:
            message = (
                f"parent {show_value(parent)} and child {show_value(child)} "
                f"are already on row {first_row}"
            )
            errors.append(Problem("bom", file_name, message, link.row))
    return errors


def check_documents(
    documents: list[CheckedRow], known_parts: Set[str] | None, file_name: str
) -> list[Problem]:
    """Check the document rows. `known_parts` is None if the parts file could not be read."""
    errors = []
    first_values: dict[tuple[str, str], tuple[str, int]] = {}
    first_part_rows: dict[tuple[str, str], int] = {}
    for document in documents:
        errors += _check_reference(document, "part_number", known_parts, "documents", file_name)
        number = document.valid("document_id")
        if number is None:
            continue
        for column in ("title", "type", "revision"):
            value = document.valid(column)
            if value is None:
                continue
            first_value, first_row = first_values.setdefault(
                (number, column), (value, document.row)
            )
            if value != first_value:
                message = (
                    f"document {show_value(number)} has {column} {show_value(value)} here, "
                    f"but {show_value(first_value)} on row {first_row}"
                )
                errors.append(Problem("documents", file_name, message, document.row, column))
        part = document.valid("part_number")
        if part is None:
            continue
        first_row = first_part_rows.setdefault((number, part), document.row)
        if first_row != document.row:
            message = (
                f"document {show_value(number)} is already linked to part "
                f"{show_value(part)} on row {first_row}"
            )
            errors.append(Problem("documents", file_name, message, document.row, "part_number"))
    return errors


def _check_reference(row, column, known_parts, kind, file_name) -> list[Problem]:
    number = row.valid(column)
    if number is None or known_parts is None or number in known_parts:
        return []
    message = f"part {show_value(number)} is not in the parts file"
    return [Problem(kind, file_name, message, row.row, column)]
