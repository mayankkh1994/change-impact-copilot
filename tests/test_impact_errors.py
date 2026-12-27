"""Changes that are refused (AC4.3, R5, AC7.2) or give a warning (R6)."""

import pytest
from conftest import product

from change_impact.impact import Change, find_impact


def errors_of(data, *changes):
    result = find_impact(data, changes)
    assert result.impact is None  # AC7.2
    assert result.errors
    return result.errors


def only_error(data, change):
    [error] = errors_of(data, change)
    assert error.change_number == 1
    assert change.part in error.message
    return error.field, error.message


def test_ac4_3_limit_on_changes():
    data = product([("TOP", f"P{i}") for i in range(21)])
    changes = [Change("revise", f"P{i}") for i in range(21)]
    assert len(find_impact(data, [*changes[:20], changes[0]]).impact.changes) == 20
    [error] = errors_of(data, *changes)
    assert (error.change_number, error.field) == (None, None)
    assert "the limit is 20" in error.message


def test_no_change_is_an_error_and_not_an_empty_impact(sample_import):
    [error] = errors_of(sample_import)
    assert (error.change_number, error.message) == (None, "no change was given")


@pytest.mark.parametrize(
    ("change", "field", "shown"),
    [
        (Change("revise", "NO-1"), "part", 'part "NO-1"'),
        (Change("revise", "wb-4201"), "part", 'part "wb-4201"'),
        (Change("revise", " WB-4201"), "part", 'part " WB-4201"'),
        (Change("revise", ""), "part", 'part ""'),
        (Change("replace", "WB-4201", "NO-2"), "replacement", 'replacement "NO-2"'),
        (Change("remove", "WB-4201", assembly="NO-3"), "assembly", 'assembly "NO-3"'),
        (Change("remove", "WB-4201", assembly=""), "assembly", 'assembly ""'),
    ],
)
def test_ac5_1_unknown_part_numbers(sample_import, change, field, shown):
    found_field, message = only_error(sample_import, change)
    assert found_field == field
    assert message.startswith(shown)
    assert "not in the current import" in message


def test_ac5_1_each_unknown_value_is_reported(sample_import):
    errors = errors_of(sample_import, Change("replace", "X", "Y", assembly="Z"))
    assert [error.field for error in errors] == ["part", "replacement", "assembly"]


@pytest.mark.parametrize("kind", ["replace", "remove"])
def test_ac5_2_part_not_used_in_the_assembly(sample_import, kind):
    replacement = "WB-4202" if kind == "replace" else None
    change = Change(kind, "MC-4001", replacement, assembly="FG-1001")  # used, but not directly
    field, message = only_error(sample_import, change)
    assert field == "part"
    assert 'not used directly in assembly "FG-1001"' in message
    assert message.endswith('used directly in "AS-1100", "AS-2100"')


def test_ac5_2_names_at_most_10_assemblies():
    users = [f"A{i:02}" for i in range(11)]
    data = product([(user, "LOW") for user in users], more_parts=["B"])
    _, message = only_error(data, Change("remove", "LOW", assembly="B"))
    assert ", ".join(f'"{user}"' for user in users[:10]) in message
    assert "A10" not in message
    assert "the first 10 of 11" in message
    data = product([(user, "LOW") for user in users[:10]], more_parts=["B"])
    _, message = only_error(data, Change("remove", "LOW", assembly="B"))
    assert message.endswith('"A09"')


def test_ac5_2_part_that_no_assembly_uses(sample_import):
    _, message = only_error(sample_import, Change("remove", "MC-4002", assembly="AS-1100"))
    assert "no assembly uses it" in message


@pytest.mark.parametrize(
    "change", [Change("remove", "FG-1001"), Change("replace", "MC-4002", "MC-4001")]
)
def test_ac5_3_part_that_is_not_used_anywhere(sample_import, change):
    field, message = only_error(sample_import, change)
    assert field == "part"
    assert "not used in any assembly" in message


def test_ac5_4_assembly_missing_or_not_allowed(sample_import):
    field, message = only_error(sample_import, Change("add", "SB-3001"))
    assert field == "assembly"
    assert "also give the assembly" in message
    field, message = only_error(sample_import, Change("revise", "WB-4201", assembly="AS-1100"))
    assert field == "assembly"
    assert 'leave out assembly "AS-1100"' in message


@pytest.mark.parametrize("assembly", [None, "AS-1100"])
def test_ac5_5_replacement_is_the_old_part(sample_import, assembly):
    change = Change("replace", "WB-4201", "WB-4201", assembly=assembly)
    field, message = only_error(sample_import, change)
    assert field == "replacement"
    assert "use a revision" in message


@pytest.mark.parametrize(
    ("change", "field", "reason"),
    [
        (Change("add", "FG-1001", assembly="AS-1100"), "part", "already contains"),
        (Change("add", "AS-1100", assembly="AS-1100"), "part", "is that assembly"),
        (Change("add", "FG-1001", assembly="WB-4201"), "part", "already contains"),
        (
            Change("replace", "WB-4201", "FG-1001", assembly="AS-1100"),
            "replacement",
            "already contains",
        ),
        (
            Change("replace", "WB-4201", "AS-1100", assembly="AS-1100"),
            "replacement",
            "is that assembly",
        ),
        (Change("replace", "MC-4001", "AS-2100"), "replacement", "is that assembly"),
        (Change("replace", "MC-4001", "FG-2001"), "replacement", "already contains"),
    ],
)
def test_ac5_6_change_that_makes_the_bom_circular(sample_import, change, field, reason):
    found_field, message = only_error(sample_import, change)
    assert found_field == field
    assert reason in message
    assert "circular" in message


def test_ac5_6_parts_below_or_beside_the_assembly_are_accepted(sample_import):
    for change in (
        Change("add", "WB-4201", assembly="FG-1001"),
        Change("replace", "MC-4001", "FG-2001", assembly="AS-1100"),
        Change("replace", "PK-6001", "AS-2100", assembly="FG-1001"),
    ):
        assert find_impact(sample_import, [change]).errors == []


def test_r5_all_errors_in_the_order_of_the_changes(sample_import):
    good = Change("revise", "PK-6001")
    errors = errors_of(
        sample_import,
        Change("add", "NO-1"),
        good,
        good,  # left out, so it takes no number
        Change("remove", "FG-1001"),
        Change("replace", "WB-4201", "FG-1001", assembly="AS-2100"),
    )
    assert [(error.change_number, error.field) for error in errors] == [
        (1, "part"),
        (1, "assembly"),
        (3, "part"),
        (4, "part"),
    ]


@pytest.mark.parametrize(
    "arguments",
    [
        ("delete", "A"),
        ("replace", "A"),
        ("remove", "A", "B"),
        ("add", "A", "B"),
        ("revise", "A", "B"),
    ],
)
def test_a_change_with_the_wrong_shape_cannot_be_made(arguments):
    with pytest.raises(ValueError, match="change"):
        Change(*arguments)


def warnings_of(data, *changes):
    result = find_impact(data, changes)
    assert result.errors == []
    assert result.impact.affected_parts  # a warning does not hide the result
    return result.impact.warnings


def test_ac6_1_added_part_that_is_not_released(sample_import):
    replaced = Change("replace", "MC-4001", "MC-4002")
    [warning] = warnings_of(sample_import, replaced)
    assert warning == 'replacement "MC-4002" is not released: its state is in_review'
    in_one = Change("replace", "MC-4001", "MC-4002", assembly="AS-1100")
    assert warnings_of(sample_import, replaced, in_one) == [warning]
    [warning] = warnings_of(sample_import, Change("add", "MC-4002", assembly="AS-1100"))
    assert warning == 'added part "MC-4002" is not released: its state is in_review'


def test_ac6_1_only_added_parts_give_a_warning():
    data = product([("TOP", "OLD")], states={"TOP": "in_work", "OLD": "obsolete"}, more_parts=["N"])
    assert warnings_of(data, Change("replace", "OLD", "N"), Change("revise", "OLD")) == []


def test_ac6_2_added_part_is_already_used(sample_import):
    [warning] = warnings_of(sample_import, Change("add", "WB-4202", assembly="AS-2100"))
    assert warning == 'added part "WB-4202" is already used directly in "AS-2100"'
    # Only assemblies that change count: here WB-4202 is used elsewhere.
    assert warnings_of(sample_import, Change("add", "WB-4202", assembly="AS-1100")) == []
    # DA-4101 is replaced in both assemblies, and only one of them uses WB-4201 already.
    [warning] = warnings_of(sample_import, Change("replace", "DA-4101", "WB-4201"))
    assert warning == 'replacement "WB-4201" is already used directly in "AS-1100"'


def test_ac6_2_names_at_most_10_assemblies():
    links = [(f"A{i:02}", child) for i in range(12) for child in ("OLD", "NEW")]
    [warning] = warnings_of(product(links), Change("replace", "OLD", "NEW"))
    assert '"A09" (the first 10 of 12)' in warning
    assert "A10" not in warning
