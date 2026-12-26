"""A set at the size limits imports within the time limit (AC8.1). Run with -s to see the time."""

import subprocess
import sys
import time

from conftest import document, link, part

from change_impact.formats import BOM, DOCUMENTS, PARTS

LEVELS = 20
TIME_LIMIT_SECONDS = 60


def test_ac8_1_full_size_import(make_files, tmp_path):
    per_level = PARTS.max_rows // LEVELS
    links_per_part = BOM.max_rows // (PARTS.max_rows - per_level) + 1

    # Every part uses parts from the next level, so many are shared and the BOM is 19 links deep.
    links = [
        link(f"P-{level:02}-{i:05}", f"P-{level + 1:02}-{(i * 7 + step * 13) % per_level:05}")
        for step in range(links_per_part)
        for level in range(LEVELS - 1)
        for i in range(per_level)
    ][: BOM.max_rows]
    files = make_files(
        parts=[
            part(f"P-{level:02}-{i:05}", description=f"Synthetic part {i} on level {level}")
            for level in range(LEVELS)
            for i in range(per_level)
        ],
        bom=links,
        documents=[
            document(f"DOC-{i:06}", f"P-{i % LEVELS:02}-{i // LEVELS:05}")
            for i in range(DOCUMENTS.max_rows)
        ],
    )
    command = [sys.executable, "-m", "change_impact", "import", "--parts", files.parts]
    command += ["--bom", files.bom, "--documents", files.documents, "--db", tmp_path / "x.db"]
    start = time.perf_counter()
    result = subprocess.run(command, capture_output=True, text=True)
    seconds = time.perf_counter() - start

    print(f"\nFull-size import: {seconds:.1f} seconds")
    assert result.returncode == 0, result.stderr
    assert "100000 parts, 500000 BOM links, 100000 documents" in result.stdout
    assert seconds < TIME_LIMIT_SECONDS
