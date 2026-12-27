"""The impact engine on valid changes (R1 to R4, AC7.1, AC9.3)."""

import json
import random
from itertools import product as combinations

import pytest
from conftest import SAMPLE_DATA, product

from change_impact.impact import Change, find_impact

WIRE_CHANGE = Change("replace", "WB-4201", "WB-4202", assembly="AS-1100")


def expected(name):
    return json.loads((SAMPLE_DATA / "expected" / f"{name}.json").read_text("utf-8"))


def impact_of(data, *changes):
    result = find_impact(data, changes)
    assert result.errors == []
    return result.impact


def numbers(parts):
    return [part.part_number for part in parts]


def affected(impact):
    return [item.part.part_number for item in impact.affected_parts]


def paths(impact):
    return {item.part.part_number: " > ".join(item.path) for item in impact.affected_parts}


@pytest.mark.parametrize(
    ("name", "change"),
    [
        pytest.param("ECR-001", WIRE_CHANGE, id="ac1_1"),
        pytest.param("ECR-003", Change("revise", "PK-6001"), id="ac1_2"),
    ],
)
def test_ac1_1_and_ac1_2_expected_parts(sample_import, name, change):
    impact = impact_of(sample_import, change)
    answer = expected(name)
    assert [item.start_part for item in impact.changes] == [answer["start_part"]]
    assert numbers(impact.removed_parts) == answer["removed_parts"]
    assert numbers(impact.added_parts) == answer["added_parts"]
    assert numbers(impact.revised_parts) == answer["revised_parts"]
    assert affected(impact) == answer["affected_parts"]


@pytest.mark.parametrize(
    ("change", "answer"),
    [
        pytest.param(
            Change("replace", "MC-4001", "MC-4002"),
            ["AS-1100", "AS-2100", "FG-1001", "FG-1002", "FG-2001"],
            id="ac1_3_everywhere",
        ),
        pytest.param(
            Change("replace", "MC-4001", "MC-4002", assembly="AS-2100"),
            ["AS-2100", "FG-2001"],
            id="ac1_3_one_assembly",
        ),
        pytest.param(
            Change("add", "SB-3001", assembly="AS-2100"), ["AS-2100", "FG-2001"], id="ac1_4"
        ),
        pytest.param(
            Change("remove", "DA-4101", assembly="AS-1100"),
            ["AS-1100", "FG-1001", "FG-1002"],
            id="ac1_5",
        ),
        pytest.param(Change("revise", "FG-1001"), [], id="ac1_6"),
    ],
)
def test_ac1_3_to_ac1_6_affected_parts(sample_import, change, answer):
    assert affected(impact_of(sample_import, change)) == answer


def test_ac1_7_every_lifecycle_state_is_reported():
    states = {"MID": "obsolete", "TOP": "in_work"}
    data = product([("TOP", "MID"), ("MID", "LOW")], states=states)
    impact = impact_of(data, Change("revise", "LOW"))
    found = {item.part.part_number: item.part.lifecycle_state for item in impact.affected_parts}
    assert found == states


def test_a_part_without_parents_can_become_an_assembly():
    data = product([("TOP", "OLD")], more_parts=["NEW"])
    impact = impact_of(data, Change("add", "NEW", assembly="OLD"))
    assert paths(impact) == {"OLD": "OLD > NEW", "TOP": "TOP > OLD > NEW"}


def test_ac2_2_paths_in_the_sample_data(sample_import):
    impact = impact_of(sample_import, WIRE_CHANGE)
    assert paths(impact)["FG-1001"] == "FG-1001 > AS-1100 > WB-4201"
    assert paths(impact)["AS-1100"] == "AS-1100 > WB-4201"
    assert {item.change_number for item in impact.affected_parts} == {1}
    impact = impact_of(sample_import, Change("add", "SB-3001", assembly="AS-2100"))
    assert paths(impact)["FG-2001"] == "FG-2001 > AS-2100 > SB-3001"


def test_ac2_1_path_goes_through_the_given_assembly():
    # TOP also uses OLD directly, but that use does not change.
    data = product([("TOP", "OLD"), ("TOP", "SUB"), ("SUB", "OLD")], more_parts=["NEW"])
    impact = impact_of(data, Change("replace", "OLD", "NEW", assembly="SUB"))
    assert paths(impact) == {"SUB": "SUB > OLD", "TOP": "TOP > SUB > OLD"}


def test_ac2_1_path_ends_at_its_own_change():
    # OLD is itself above the part of change 2, but the path of SUB explains change 1.
    data = product([("TOP", "SUB"), ("SUB", "OLD"), ("OLD", "LOW")])
    impact = impact_of(data, Change("remove", "OLD", assembly="SUB"), Change("revise", "LOW"))
    assert paths(impact) == {"SUB": "SUB > OLD", "TOP": "TOP > SUB > OLD"}


def test_ac2_3_fewest_links_first():
    data = product([("TOP", "A"), ("A", "B"), ("B", "LOW"), ("TOP", "Z"), ("Z", "LOW")])
    assert paths(impact_of(data, Change("revise", "LOW")))["TOP"] == "TOP > Z > LOW"


def test_ac2_3_then_the_earliest_change():
    data = product([("TOP", "A"), ("A", "LOW-1"), ("TOP", "Z"), ("Z", "LOW-2")])
    impact = impact_of(data, Change("revise", "LOW-2"), Change("revise", "LOW-1"))
    top = impact.affected_parts[-2]
    assert (top.path, top.change_number) == (("TOP", "Z", "LOW-2"), 1)


def test_ac2_3_then_ascii_order_from_the_left():
    # "B" comes before "a" in ASCII, and the first difference from the left decides.
    links = [("TOP", "a"), ("TOP", "B"), ("a", "A1"), ("B", "Z1"), ("A1", "LOW"), ("Z1", "LOW")]
    assert paths(impact_of(product(links), Change("revise", "LOW")))["TOP"] == "TOP > B > Z1 > LOW"


def _every_path(links, part):
    children = [child for parent, child in links if parent == part]
    return [(part,)] + [(part, *rest) for child in children for rest in _every_path(links, child)]


@pytest.mark.parametrize("seed", range(40))
def test_ac2_1_and_ac2_3_same_as_comparing_every_path(seed):
    """Small random BOMs, compared with a simple search that lists every path."""
    source = random.Random(seed)  # noqa: S311
    names = source.sample([a + b for a, b in combinations("aBcD", "12")], 8)
    pairs = [(a, b) for i, a in enumerate(names) for b in names[i + 1 :]]
    links = sorted(source.sample(pairs, 12))
    changes = []
    for parent, child in source.sample(links, 3):
        assembly = source.choice([None, parent])
        changes.append(Change("remove", child, assembly=assembly))
    changes = list(dict.fromkeys(changes))

    best = {}
    for part in names:
        for path in _every_path(links, part):
            for number, change in enumerate(changes, start=1):
                through = change.assembly is None or path[-2:-1] == (change.assembly,)
                if path[-1] == change.part and through:
                    candidate = (len(path), number, path)
                    best[part] = min(best.get(part, candidate), candidate)
    changed = {change.part for change in changes}
    impact = impact_of(product(links, more_parts=names), *changes)
    assert [(i.part.part_number, i.change_number, i.path) for i in impact.affected_parts] == [
        (part, *best[part][1:]) for part in sorted(best) if part not in changed
    ]


@pytest.mark.parametrize(
    ("name", "change"), [("ECR-001", WIRE_CHANGE), ("ECR-003", Change("revise", "PK-6001"))]
)
def test_ac3_1_expected_documents(sample_import, name, change):
    documents = impact_of(sample_import, change).affected_documents
    assert [item.document_id for item in documents] == expected(name)["affected_documents"]


def test_ac3_2_document_with_several_parts():
    data = product(
        [("TOP", "LOW"), ("OTHER", "NEW")],
        documents=[("D1", "TOP", "OTHER", "NEW", "LOW"), ("D2", "OTHER"), ("D3", "NEW")],
    )
    impact = impact_of(data, Change("replace", "LOW", "NEW"))
    assert [(item.document_id, item.part_numbers) for item in impact.affected_documents] == [
        ("D1", ("LOW", "NEW", "TOP")),
        ("D3", ("NEW",)),
    ]


def test_ac3_3_documents_of_a_part_without_parents(sample_import):
    documents = impact_of(sample_import, Change("revise", "FG-1001")).affected_documents
    assert [(item.document_id, item.part_numbers) for item in documents] == [
        ("DOC-003", ("FG-1001",)),
        ("DOC-006", ("FG-1001",)),
    ]


def test_ac4_1_changed_and_affected_part(sample_import):
    impact = impact_of(sample_import, WIRE_CHANGE, Change("revise", "AS-1100"))
    assert numbers(impact.removed_parts) == ["WB-4201"]
    assert numbers(impact.added_parts) == ["WB-4202"]
    assert numbers(impact.revised_parts) == ["AS-1100"]
    assert paths(impact) == {"FG-1001": "FG-1001 > AS-1100", "FG-1002": "FG-1002 > AS-1100"}
    assert {item.change_number for item in impact.affected_parts} == {2}
    documents = [item.document_id for item in impact.affected_documents]
    assert documents == [f"DOC-00{i}" for i in range(1, 9)]


def test_ac4_2_repeated_changes_count_once(sample_import):
    revise = Change("revise", "PK-6001")
    impact = impact_of(sample_import, WIRE_CHANGE, WIRE_CHANGE, revise, WIRE_CHANGE)
    assert [(item.number, item.kind) for item in impact.changes] == [(1, "replace"), (2, "revise")]
    assert impact == impact_of(sample_import, WIRE_CHANGE, revise)


def test_ac9_3_a_huge_number_of_paths():
    pairs = [(f"L{level:02}-A", f"L{level:02}-B") for level in range(1, 51)]
    links = [("TOP", part) for part in pairs[0]]
    for above, below in zip(pairs, pairs[1:], strict=False):
        links += combinations(above, below)
    impact = impact_of(product(links), Change("revise", "L50-B"))
    assert len(impact.affected_parts) == 99
    assert impact.affected_parts[-1].path == (
        "TOP",
        *(above for above, _ in pairs[:-1]),
        "L50-B",
    )
