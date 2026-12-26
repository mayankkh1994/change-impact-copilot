"""Finds loops and excessive depth in the BOM.

Nothing here is recursive, and no step lists every path: with shared parts, the number of
paths can grow exponentially.
"""

from change_impact.formats import MAX_BOM_DEPTH
from change_impact.problems import Problem, show_text, show_value
from change_impact.values import CheckedRow

Links = dict[str, dict[str, int]]
"""For each parent, its children, each with the row of the link."""

MAX_LOOP_PASSES = 20


def check_structure(rows: list[CheckedRow], file_name: str) -> list[Problem]:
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

    for loop in find_loops(links):
        errors.append(_describe_loop(loop, links, file_name))
    if not errors:
        errors = _check_depth(links, file_name)
    return errors


def find_loops(links: Links) -> list[list[str]]:
    """Return loops that share no part with each other, each as a list of parts.

    One pass can hide a loop that is connected to a reported one, so the search is repeated
    without the parts already reported, until nothing is left. The number of passes is capped
    to keep the work proportional to the number of links. Loops that overlap a reported one
    are left for the next import, after the reported loop has been fixed.
    """
    loops: list[list[str]] = []
    reported: set[str] = set()
    for _ in range(MAX_LOOP_PASSES):
        found = _search_loops(links, reported)
        if not found:
            break
        loops += found
        for loop in found:
            reported.update(loop)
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
