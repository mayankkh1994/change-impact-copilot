"""Time limits on data at the size limits (001 AC8.1, 002 R9, 004 AC5.4, 005 AC7.5).

Run with -s to see the times.
"""

import re
import subprocess
import sys
import time
from itertools import product
from types import SimpleNamespace

import pytest
from conftest import BOM_HEADER, DOCUMENTS_HEADER, PARTS_HEADER, csv_text, document, link, part
from web.server_process import run_server, serve

from change_impact.formats import BOM, DOCUMENTS, PARTS

LEVELS = 20
PER_LEVEL = PARTS.max_rows // LEVELS
LOWEST = f"P-{LEVELS - 1:02}"
TIME_LIMIT_SECONDS = 60


def run_timed(name, output, *arguments):
    """Run a command in its own process, with its output in a file, and measure all of it."""
    command = [sys.executable, "-m", "change_impact", *arguments]
    with output.open("w", encoding="utf-8") as file:
        start = time.perf_counter()
        result = subprocess.run(command, stdout=file, stderr=subprocess.PIPE, text=True)
        seconds = time.perf_counter() - start
    print(f"\n{name}: {seconds:.1f} seconds")
    assert result.returncode == 0, result.stderr
    return SimpleNamespace(seconds=seconds, out=output.read_text(encoding="utf-8"))


def count_affected(result):
    """Return the stated number of affected parts, after checking that all are listed."""
    count = int(re.search(r"^Affected parts: (\d+)$", result.out, re.MULTILINE)[1])
    assert result.out.count("\n    Path: ") == count
    return count


@pytest.fixture(scope="session")
def full_size_import(tmp_path_factory):
    """The largest data the import accepts, imported once for all tests here."""
    folder = tmp_path_factory.mktemp("full_size")
    links_per_part = BOM.max_rows // (PARTS.max_rows - PER_LEVEL) + 1

    # Every part uses parts from the next level, so many are shared and the BOM is 19 links deep.
    links = [
        link(f"P-{level:02}-{i:05}", f"P-{level + 1:02}-{(i * 7 + step * 13) % PER_LEVEL:05}")
        for step in range(links_per_part)
        for level in range(LEVELS - 1)
        for i in range(PER_LEVEL)
    ][: BOM.max_rows]
    contents = {
        "parts": csv_text(
            PARTS_HEADER,
            [
                part(f"P-{level:02}-{i:05}", description=f"Synthetic part {i} on level {level}")
                for level in range(LEVELS)
                for i in range(PER_LEVEL)
            ],
        ),
        "bom": csv_text(BOM_HEADER, links),
        "documents": csv_text(
            DOCUMENTS_HEADER,
            [
                document(f"DOC-{i:06}", f"P-{i % LEVELS:02}-{i // LEVELS:05}")
                for i in range(DOCUMENTS.max_rows)
            ],
        ),
    }
    arguments = ["import"]
    for name, text in contents.items():
        path = folder / f"{name}.csv"
        path.write_text(text, encoding="utf-8", newline="")
        arguments += [f"--{name}", path]
    database = folder / "x.db"
    result = run_timed("Full-size import", folder / "out.txt", *arguments, "--db", database)
    return SimpleNamespace(database=database, seconds=result.seconds, out=result.out)


def test_ac8_1_full_size_import(full_size_import):
    assert "100000 parts, 500000 BOM links, 100000 documents" in full_size_import.out
    assert full_size_import.seconds < TIME_LIMIT_SECONDS


def test_002_ac9_1_one_change_with_many_affected_parts(full_size_import, tmp_path):
    result = run_timed(
        "One revised part (002 AC9.1)",
        tmp_path / "out.txt",
        *("impact", "--revise", f"{LOWEST}-00000", "--db", full_size_import.database),
    )
    count = count_affected(result)
    print(f"{count} affected parts")
    assert count >= 50_000
    assert result.seconds < 10


def test_002_ac9_2_twenty_replacements(full_size_import, tmp_path):
    changes = []
    for i in range(20):
        changes += ["--replace", f"{LOWEST}-{i:05}", f"{LOWEST}-{i + 100:05}"]
    result = run_timed(
        "20 replaced parts (002 AC9.2)",
        tmp_path / "out.txt",
        *("impact", *changes, "--db", full_size_import.database),
    )
    count = count_affected(result)
    print(f"{count} affected parts")
    assert "Changes: 20\n" in result.out
    assert count >= 50_000
    assert result.seconds < 30


def test_004_ac5_4_a_large_assessment(full_size_import, tmp_path):
    options = ("--revise", f"{LOWEST}-00000", "--db", full_size_import.database)
    saved = tmp_path / "draft.md"
    result = run_timed(
        "Large assessment (004 AC5.4)",
        tmp_path / "out.txt",
        *("assess", *options, "--output", saved),
    )
    text = saved.read_text(encoding="utf-8")
    impact = run_timed("The same impact", tmp_path / "impact.txt", "impact", *options).out
    affected = re.findall(r"^  (P-\S+), revision .*\n    Path: ", impact, re.MULTILINE)
    documents = re.findall(r"^  (DOC-\S+), revision ", impact, re.MULTILINE)
    assert len(affected) >= 50_000
    assert re.findall(r"^- Part `(.*?)`", text, re.MULTILINE) == [f"{LOWEST}-00000", *affected]
    assert re.findall(r"^- Document `(.*?)`", text, re.MULTILINE) == documents
    assert text.endswith("\nEnd of the draft assessment\n")
    print(f"{len(affected)} affected parts, {len(documents)} documents, {len(text)} characters")
    assert result.seconds < 15


def test_002_ac9_3_huge_number_of_paths(run_import, make_files, tmp_path):
    levels = [(f"L{level:02}-A", f"L{level:02}-B") for level in range(1, 51)]
    pairs = [("TOP", child) for child in levels[0]]
    for above, below in zip(levels, levels[1:], strict=False):
        pairs += product(above, below)
    files = make_files(
        parts=[part("TOP"), *(part(number) for level in levels for number in level)],
        bom=[link(*pair) for pair in pairs],
        documents=[],
    )
    database = tmp_path / "paths.db"
    assert run_import(files, "--db", database).code == 0
    result = run_timed(
        "Huge number of paths (002 AC9.3)",
        tmp_path / "out.txt",
        *("impact", "--revise", "L50-A", "--db", database),
    )
    assert count_affected(result) == 99
    assert result.seconds < 5


def test_005_ac7_5_the_web_page(full_size_import, tmp_path):
    rows = {
        f"{name}-{number}": ""
        for number in range(1, 21)
        for name in ("kind", "part", "replacement", "assembly")
    } | {"kind-1": "revise", "part-1": f"{LOWEST}-00000"}
    with run_server(tmp_path, *serve("--db", full_size_import.database)) as server:

        def get(address, limit=2):
            start = time.perf_counter()
            response = server.request("GET", address)
            seconds = time.perf_counter() - start
            assert seconds < limit, address
            assert len(response.content) < 1_000_000, address
            return SimpleNamespace(
                seconds=seconds,
                location=response.getheader("Location"),
                html=response.content.decode(),
            )

        get("/")
        start = time.perf_counter()
        job = server.send_form("/changes", rows.items()).getheader("Location")
        slowest = 0
        while not (address := job if job.startswith("/results/") else get(job).location):
            slowest = max(slowest, get("/").seconds)
            time.sleep(0.05)
        seconds = time.perf_counter() - start
        print(f"\nWeb check (005 AC7.5): {seconds:.1f} seconds, start page {slowest:.2f} at most")
        assert seconds < 20
        assert slowest > 0, "the check was too fast to see the start page during it"

        times = []
        for page in (
            *(address, f"{address}/parts?page=2", f"{address}/documents?page=2"),
            *re.findall(rf'href="({address}/\w+\?page=\d+)">Last<', get(address).html),
        ):
            times.append(get(page).seconds)
        assert len(times) >= 5
        print(f"Slowest of {len(times)} result pages: {max(times):.2f} seconds")
        total = int(re.search(r"Total: ([\d,]+)", get(address).html)[1].replace(",", ""))
        assert total >= 50_000
