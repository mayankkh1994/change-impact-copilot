"""The file formats: columns, allowed values and limits, all in one place."""

from dataclasses import dataclass
from typing import Annotated, Literal, TypedDict

from pydantic import AfterValidator, StringConstraints, TypeAdapter

from change_impact.problems import FileKind

PART_TYPES = ("finished_good", "assembly", "die", "component", "material", "packing")
GRADES = ("", "industrial", "automotive")
LIFECYCLE_STATES = ("in_work", "in_review", "released", "obsolete")
UNITS = ("each", "mg", "g", "kg", "mm", "m", "ml", "l")
DOCUMENT_TYPES = (
    "drawing",
    "process_spec",
    "datasheet",
    "qualification",
    "material_declaration",
    "material_spec",
)

MAX_FILE_MEGABYTES = 50
MAX_FILE_BYTES = MAX_FILE_MEGABYTES * 1024 * 1024
MAX_BOM_DEPTH = 50

NO_CONTROL_CHARACTERS = r"^[^\p{Cc}]*$"


def _above_zero(quantity: str) -> str:
    if not quantity.strip("0."):
        raise ValueError("must be above 0")
    return quantity


Identifier = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9\-_./]{0,63}$")]
Text = Annotated[
    str, StringConstraints(min_length=1, max_length=200, pattern=NO_CONTROL_CHARACTERS)
]
Revision = Annotated[
    str, StringConstraints(min_length=1, max_length=20, pattern=NO_CONTROL_CHARACTERS)
]
Quantity = Annotated[
    str,
    StringConstraints(pattern=r"^[0-9]{1,9}(\.[0-9]{1,9})?$"),
    AfterValidator(_above_zero),
]
# A reference only has to be present here. The check against the parts file covers the rest.
PartReference = Annotated[str, StringConstraints(min_length=1)]


class PartValues(TypedDict):
    part_number: Identifier
    revision: Revision
    description: Text
    type: Literal[*PART_TYPES]
    grade: Literal[*GRADES]
    lifecycle_state: Literal[*LIFECYCLE_STATES]


class BomValues(TypedDict):
    parent_part: PartReference
    child_part: PartReference
    quantity: Quantity
    unit: Literal[*UNITS]


class DocumentValues(TypedDict):
    document_id: Identifier
    title: Text
    type: Literal[*DOCUMENT_TYPES]
    revision: Revision
    part_number: PartReference


_IDENTIFIER_RULE = (
    "1 to 64 characters: an ASCII letter or digit, then ASCII letters, digits, -, _, . or /"
)
_TEXT_RULE = "1 to 200 characters without control characters"
_REVISION_RULE = "1 to 20 characters without control characters"
_QUANTITY_RULE = (
    "a number above 0, written as digits with an optional decimal point, "
    "with at most 9 digits on each side"
)
_REFERENCE_RULE = "a part number from the parts file"


def _one_of(values: tuple[str, ...]) -> str:
    return "one of: " + ", ".join(value or "(empty)" for value in values)


@dataclass(frozen=True)
class FileFormat:
    kind: FileKind
    columns: dict[str, str]
    """Column names, each with the rule shown to the analyst when a value breaks it."""
    adapter: TypeAdapter
    max_rows: int
    may_be_empty: bool = False


PARTS = FileFormat(
    kind="parts",
    columns={
        "part_number": _IDENTIFIER_RULE,
        "revision": _REVISION_RULE,
        "description": _TEXT_RULE,
        "type": _one_of(PART_TYPES),
        "grade": _one_of(GRADES),
        "lifecycle_state": _one_of(LIFECYCLE_STATES),
    },
    adapter=TypeAdapter(PartValues),
    max_rows=100_000,
)
BOM = FileFormat(
    kind="bom",
    columns={
        "parent_part": _REFERENCE_RULE,
        "child_part": _REFERENCE_RULE,
        "quantity": _QUANTITY_RULE,
        "unit": _one_of(UNITS),
    },
    adapter=TypeAdapter(BomValues),
    max_rows=500_000,
)
DOCUMENTS = FileFormat(
    kind="documents",
    columns={
        "document_id": _IDENTIFIER_RULE,
        "title": _TEXT_RULE,
        "type": _one_of(DOCUMENT_TYPES),
        "revision": _REVISION_RULE,
        "part_number": _REFERENCE_RULE,
    },
    adapter=TypeAdapter(DocumentValues),
    max_rows=100_000,
    may_be_empty=True,
)
