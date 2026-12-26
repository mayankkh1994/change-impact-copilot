"""Loops and depth in the BOM (R5)."""

import random
from itertools import permutations

from change_impact.bom_structure import (
    MAX_LISTED_LOOPS,
    UNLISTED_LOOPS_NOTE,
    _select_separate_loops,
    check_structure,
    find_loops,
)
from change_impact.values import CheckedRow


def check(*pairs):
    return check_with_notes(*pairs)[0]


def check_with_notes(*pairs):
    rows = [
        CheckedRow(row, {"parent_part": parent, "child_part": child})
        for row, (parent, child) in enumerate(pairs, start=2)
    ]
    return check_structure(rows, "bom.csv")


def chain(length, prefix="P"):
    return [(f"{prefix}{i}", f"{prefix}{i + 1}") for i in range(length)]


def test_ac5_1_part_as_its_own_child():
    [error] = check(("A", "B"), ("B", "B"))
    assert error.row == 3
    assert '"B"' in error.message


def test_ac5_2_loop_is_shown_as_a_path_with_rows():
    [error] = check(("TOP", "A"), ("A", "B"), ("A", "X"), ("B", "C"), ("C", "A"))
    assert "A > B > C > A (rows 3, 5, 6)" in error.message
    assert error.row == 3
    assert error.file_name == "bom.csv"


def test_ac5_3_two_separate_loops():
    errors = check(("A", "B"), ("B", "A"), ("C", "D"), ("D", "E"), ("E", "C"))
    assert len(errors) == 2
    assert "A > B > A (rows 2, 3)" in errors[0].message
    assert "C > D > E > C (rows 4, 5, 6)" in errors[1].message


def test_ac5_3_connected_loops_that_share_no_part():
    # V > W > U > V and X > Y > X, connected by V > X and X > U.
    errors = check(
        ("V", "X"), ("X", "U"), ("V", "W"), ("W", "U"), ("U", "V"), ("X", "Y"), ("Y", "X")
    )
    text = "\n".join(error.message for error in errors)
    assert len(errors) == 3
    assert "V > X > U > V (rows 2, 3, 6)" in text
    assert "V > W > U > V (rows 4, 5, 6)" in text
    assert "X > Y > X (rows 7, 8)" in text


def test_ac5_3_short_loops_inside_a_long_one():
    errors = check(
        ("S", "A"), ("A", "B"), ("B", "C"), ("C", "D"), ("D", "S"), ("B", "A"), ("D", "C")
    )
    text = "\n".join(error.message for error in errors)
    assert "A > B > A" in text
    assert "C > D > C" in text
    assert "S > A > B > C > D > S" in text


def test_ac5_3_separate_loops_are_not_hidden_by_loops_that_cross_them():
    pairs = "DA DE AE AC EB EF BE BA CB FD".split()
    text = "\n".join(error.message for error in check(*pairs))
    assert "A > C > B > A (rows 5, 10, 9)" in text
    assert "D > E > F > D (rows 3, 7, 11)" in text


def test_ac5_3_own_child_and_a_loop():
    errors = check(("A", "A"), ("B", "C"), ("C", "B"))
    assert len(errors) == 2


def random_links(generator, parts, count):
    links = {}
    for _ in range(count):
        parent, child = generator.sample(parts, 2)
        links.setdefault(parent, {})[child] = 1
    return links


def every_loop(links):
    """Try every order of every choice of parts. Each loop starts at its lowest part."""
    parts = sorted({*links, *(child for children in links.values() for child in children)})
    return {
        order
        for size in range(2, len(parts) + 1)
        for order in permutations(parts, size)
        if order[0] == min(order)
        and all(b in links.get(a, {}) for a, b in zip(order, order[1:] + order[:1], strict=True))
    }


def test_ac5_3_random_graphs_list_every_loop():
    generator = random.Random(1)  # noqa: S311 - repeatable test data
    complete = 0
    for _ in range(300):
        links = random_links(generator, "ABCDEF", generator.randint(1, 18))
        loops, all_listed = find_loops(links)
        found = {
            tuple(loop[loop.index(min(loop)) :] + loop[: loop.index(min(loop))]) for loop in loops
        }
        assert len(found) == len(loops)
        expected = every_loop(links)
        if all_listed:
            complete += 1
            assert found == expected
        else:
            assert found < expected
            assert len(expected) > MAX_LISTED_LOOPS
    assert 200 < complete < 300


def test_ac5_3_selection_shares_no_part_and_leaves_no_separate_loop():
    generator = random.Random(1)  # noqa: S311 - repeatable test data
    for _ in range(500):
        links = random_links(generator, "ABCDEFGH", generator.randint(1, 16))
        loops = _select_separate_loops(links)
        for loop in loops:
            for parent, child in zip(loop, loop[1:] + loop[:1], strict=True):
                assert child in links[parent]
        selected = [part for loop in loops for part in loop]
        assert len(selected) == len(set(selected))
        assert not has_loop(links, set(selected))


def test_ac5_3_note_when_not_all_loops_are_listed():
    # Every part uses every other part, which gives far more loops than can be listed.
    tangle = [(a, b) for a in "ABCDEFGHIJKL" for b in "ABCDEFGHIJKL" if a != b]
    errors, notes = check_with_notes(*tangle, ("X", "Y"), ("Y", "X"))
    assert notes == [UNLISTED_LOOPS_NOTE]
    assert len(errors) >= 2
    assert any("X > Y > X" in error.message for error in errors)

    # The limit itself: loops that all go through one part.
    for count, expected_notes in (
        (MAX_LISTED_LOOPS, []),
        (MAX_LISTED_LOOPS + 1, [UNLISTED_LOOPS_NOTE]),
    ):
        pairs = [pair for i in range(count) for pair in (("TOP", f"P{i}"), (f"P{i}", "TOP"))]
        errors, notes = check_with_notes(*pairs)
        assert notes == expected_notes
        assert len(errors) == (count if not notes else 1)


def has_loop(links, skipped):
    """Remove parts without children until nothing changes. What is left contains a loop."""
    left = {
        parent: {child for child in children if child not in skipped}
        for parent, children in links.items()
        if parent not in skipped
    }
    while True:
        kept = {
            parent: {child for child in children if child in left}
            for parent, children in left.items()
            if children
        }
        if kept == left:
            return bool(left)
        left = kept


def test_ac5_4_depth_limit():
    assert check(*chain(50)) == []
    [error] = check(*chain(51))
    assert '"P0"' in error.message
    assert "51 links" in error.message
    assert "limit is 50" in error.message


def test_ac5_4_depth_uses_the_longest_path():
    shortcut = ("P0", "P51")
    [error] = check(shortcut, *chain(51), ("OTHER", "P40"))
    assert '"P0"' in error.message
    assert error.row == 3


def test_ac5_4_depth_is_not_checked_when_there_is_a_loop():
    [error] = check(*chain(60), ("X", "Y"), ("Y", "X"))
    assert "loop" in error.message


def test_ac5_5_shared_parts_are_not_a_loop():
    assert check(("A", "B"), ("A", "C"), ("B", "D"), ("C", "D"), ("X", "C")) == []


def test_many_shared_parts_do_not_slow_the_check_down():
    # 40 levels of two parts, each using both parts below: over a million million paths.
    pairs = [
        (f"L{level}-{parent}", f"L{level + 1}-{child}")
        for level in range(40)
        for parent in "AB"
        for child in "AB"
    ]
    assert check(*pairs) == []


def test_very_long_chains_do_not_exhaust_the_stack():
    [error] = check(*chain(100_000))
    assert "100000 links" in error.message
    [error] = check(*chain(20_000), ("P20000", "P0"))
    assert "loop" in error.message


def test_repeated_and_empty_links_are_ignored():
    assert check(("A", "B"), ("A", "B")) == []
    row = CheckedRow(2, {"parent_part": "", "child_part": ""}, frozenset({"parent_part"}))
    assert check_structure([row], "bom.csv") == ([], [])
