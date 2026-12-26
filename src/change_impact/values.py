"""Checks each value against the rule for its column."""

from collections.abc import Iterable
from typing import NamedTuple

from pydantic import ValidationError

from change_impact.formats import FileFormat
from change_impact.problems import Problem, show_value
from change_impact.reader import RawRow


class CheckedRow(NamedTuple):
    row: int
    values: dict[str, str]
    invalid: frozenset[str] = frozenset()
    """The columns whose value breaks its rule."""

    def valid(self, column: str) -> str | None:
        return None if column in self.invalid else self.values[column]


def check_values(
    raw_rows: Iterable[RawRow], file_format: FileFormat, file_name: str
) -> tuple[list[CheckedRow], list[Problem]]:
    rows: list[CheckedRow] = []
    errors: list[Problem] = []
    for row, raw_values in raw_rows:
        values = {column: value.strip(" ") for column, value in raw_values.items()}
        try:
            file_format.adapter.validate_python(values)
        except ValidationError as error:
            details = error.errors(include_url=False, include_context=False, include_input=False)
            invalid = frozenset(str(detail["loc"][0]) for detail in details)
        else:
            rows.append(CheckedRow(row, values))
            continue
        rows.append(CheckedRow(row, values, invalid))
        for column, rule in file_format.columns.items():
            if column in invalid:
                fault = "is not valid" if values[column] else "is empty"
                message = f"{show_value(values[column])} {fault}; expected {rule}"
                errors.append(Problem(file_format.kind, file_name, message, row, column))
    return rows, errors
