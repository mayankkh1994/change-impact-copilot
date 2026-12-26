"""Finds loops and excessive depth in the BOM.

Nothing here is recursive, and no step lists every path: with shared parts, the number of
paths can grow exponentially.
"""

from change_impact.formats import MAX_BOM_DEPTH
from change_impact.problems import Problem, show_text, show_value
from change_impact.values import CheckedRow

Links = dict[str, dict[str, int]]
"""For each parent, its children, each with the row of the link."""

MAX_LISTED_LOOPS = 20
"""A group of connected loops with more loops than this is not listed in full."""
MAX_LOOP_PASSES = 20

UNLISTED_LOOPS_NOTE = (
    "Not all BOM loops are listed, because too many of them share parts. "
    "Fix the listed loops and import again to find the rest."
)


def check_structure(rows: list[CheckedRow], file_name: str) -> tuple[list[Problem], list[str]]:
    """Return the errors, and a note if some loops are not among them."""
    links: Links = {}
    errors = []
    for row in rows:
        parent, child = row.valid("parent_part"), row.valid("child_part")
        if parent is None or child is None:
            continue
        children = links.setdefault(parent, {})
        if child in children:
            continue  # already reported as a repeated row
        children[child] = row.row
        if parent == child:
            message = f"part {show_value(parent)} is listed as its own child"
            errors.append(Problem("bom", file_name, message, row.row))
    for part in links:
        links[part].pop(part, None)

    loops, all_listed = find_loops(links)
    errors += [_describe_loop(loop, links, file_name) for loop in loops]
    if not errors:
        errors = _check_depth(links, file_name)
    return errors, [] if all_listed else [UNLISTED_LOOPS_NOTE]


def find_loops(links: Links) -> tuple[list[list[str]], bool]:
    """Return loops, each as a list of parts, and whether these are all the loops there are.

    A loop always stays within one group of parts that can all reach each other, so each
    group is searched by itself. All loops of a group are listed, up to MAX_LISTED_LOOPS.
    The number of loops can grow exponentially, so a group with more gets a selection of
    loops that share no part with each other. Every group has at least one loop listed.
    """
    loops: list[list[str]] = []
    all_listed = True
    for group in _connected_groups(links):
        listed = _list_every_loop(group)
        if listed is None:
            all_listed = False
            listed = _select_separate_loops(group)
        loops += listed
    return loops, all_listed


def _connected_groups(links: Links) -> list[Links]:
    """Return the links within each group of two or more parts that can all reach each other.

    This is Tarjan's algorithm for strongly connected components, with its own stack.
    """
    groups = []
    order: dict[str, int] = {}
    earliest: dict[str, int] = {}
    waiting: list[str] = []
    is_waiting: set[str] = set()
    for start in links:
        if start in order:
            continue
        order[start] = earliest[start] = len(order)
        waiting.append(start)
        is_waiting.add(start)
        stack = [(start, iter(links[start]))]
        while stack:
            part, children = stack[-1]
            for child in children:
                if child not in order:
                    order[child] = earliest[child] = len(order)
                    waiting.append(child)
                    is_waiting.add(child)
                    stack.append((child, iter(links.get(child, ()))))
                    break
                if child in is_waiting:
                    earliest[part] = min(earliest[part], order[child])
            else:
                stack.pop()
                if stack:
                    above = stack[-1][0]
                    earliest[above] = min(earliest[above], earliest[part])
                if earliest[part] == order[part]:
                    members = [waiting.pop()]
                    while members[-1] != part:
                        members.append(waiting.pop())
                    is_waiting.difference_update(members)
                    if len(members) > 1:
                        groups.append(_links_within(links, members))
    return groups


def _links_within(links: Links, parts: list[str]) -> Links:
    kept = set(parts)
    return {
        part: {child: row for child, row in links.get(part, {}).items() if child in kept}
        for part in parts
    }


def _list_every_loop(group: Links) -> list[list[str]] | None:
    """Return every loop in a connected group, or None if there are more than the limit.

    This is Johnson's algorithm: find all loops through one part, remove that part, and go on
    with the groups that are left. Between two loops it visits each link at most twice, so the
    limit on loops also limits the time.
    """
    loops: list[list[str]] = []
    groups = [group]
    while groups:
        links = groups.pop()
        start = next(iter(links))
        path = [start]
        blocked = {start}
        on_loop: set[str] = set()
        blocks: dict[str, set[str]] = {}
        stack = [(start, iter(links[start]))]
        while stack:
            part, children = stack[-1]
            for child in children:
                if child == start:
                    if len(loops) == MAX_LISTED_LOOPS:
                        return None
                    loops.append(list(path))
                    on_loop.update(path)
                elif child not in blocked:
                    path.append(child)
                    blocked.add(child)
                    on_loop.discard(child)
                    stack.append((child, iter(links[child])))
                    break
            else:
                if part in on_loop:
                    _unblock(part, blocked, blocks)
                else:
                    # A dead end for now: skip it until one of its children is free again.
                    for child in links[part]:
                        blocks.setdefault(child, set()).add(part)
                stack.pop()
                path.pop()
        groups += _connected_groups(_links_within(links, [part for part in links if part != start]))
    return loops


def _unblock(part: str, blocked: set[str], blocks: dict[str, set[str]]) -> None:
    waiting = [part]
    while waiting:
        part = waiting.pop()
        if part in blocked:
            blocked.remove(part)
            waiting += blocks.pop(part, ())


def _select_separate_loops(group: Links) -> list[list[str]]:
    """Return loops that share no part with each other. This takes a fixed number of passes.

    One pass can miss a loop that is connected to a selected one, so the search is repeated
    without the parts already selected, until nothing is left or the passes run out.
    """
    loops: list[list[str]] = []
    selected: set[str] = set()
    for _ in range(MAX_LOOP_PASSES):
        found = _search_loops(group, selected)
        if not found:
            break
        loops += found
        for loop in found:
            selected.update(loop)
    return loops


def _search_loops(links: Links, skipped: set[str]) -> list[list[str]]:
    """Walk depth first, visiting each link once, and collect loops that share no part.

    `closing` holds, for a part on the current path, the link found below it that leads back
    to the nearest part above: the depth of that part, and the part where the link starts.
    """
    loops = []
    depth: dict[str, int] = {}
    parent_of: dict[str, str] = {}
    closing: dict[str, tuple[int, str]] = {}

    def keep_nearest(part: str, candidate: tuple[int, str]) -> None:
        if part not in closing or candidate[0] > closing[part][0]:
            closing[part] = candidate

    for start in links:
        if start in depth or start in skipped:
            continue
        depth[start] = 0
        on_path = {start}
        stack = [(start, iter(links[start]))]
        while stack:
            part, children = stack[-1]
            for child in children:
                if child in skipped:
                    continue
                if child in on_path:
                    keep_nearest(part, (depth[child], part))
                elif child not in depth:
                    depth[child] = depth[part] + 1
                    parent_of[child] = part
                    on_path.add(child)
                    stack.append((child, iter(links.get(child, ()))))
                    break
            else:
                stack.pop()
                on_path.remove(part)
                candidate = closing.pop(part, None)
                if candidate is None:
                    continue
                if candidate[0] == depth[part]:
                    loop = [candidate[1]]
                    while loop[-1] != part:
                        loop.append(parent_of[loop[-1]])
                    loops.append(loop[::-1])
                else:
                    keep_nearest(parent_of[part], candidate)
    return loops


def _describe_loop(loop: list[str], links: Links, file_name: str) -> Problem:
    rows = [links[parent][child] for parent, child in zip(loop, loop[1:] + loop[:1], strict=True)]
    # Start at the first row, so the same files always give the same message.
    first = rows.index(min(rows))
    loop, rows = loop[first:] + loop[:first], rows[first:] + rows[:first]
    path = " > ".join(show_text(part) for part in [*loop, loop[0]])
    message = f"the BOM contains a loop: {path} (rows {', '.join(map(str, rows))})"
    return Problem("bom", file_name, message, rows[0])


def _check_depth(links: Links, file_name: str) -> list[Problem]:
    """Report every top part with too many levels below it. The links must not contain a loop."""
    parents_left: dict[str, int] = dict.fromkeys(links, 0)
    for children in links.values():
        for child in children:
            parents_left[child] = parents_left.get(child, 0) + 1
    top_parts = [part for part, count in parents_left.items() if count == 0]

    parents_first = list(top_parts)
    for part in parents_first:  # grows while it is read
        for child in links.get(part, ()):
            parents_left[child] -= 1
            if parents_left[child] == 0:
                parents_first.append(child)

    levels_below: dict[str, int] = {}
    for part in reversed(parents_first):
        levels_below[part] = max(
            (levels_below[child] + 1 for child in links.get(part, ())), default=0
        )

    errors = []
    for part in top_parts:
        if levels_below[part] > MAX_BOM_DEPTH:
            row = next(
                row
                for child, row in links[part].items()
                if levels_below[child] + 1 == levels_below[part]
            )
            message = (
                f"the longest path below top part {show_value(part)} has "
                f"{levels_below[part]} links; the limit is {MAX_BOM_DEPTH}"
            )
            errors.append(Problem("bom", file_name, message, row))
    return errors
