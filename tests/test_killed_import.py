"""A first import that is killed while saving (AC7.3, AC9.3)."""

import subprocess
import sys
import time
from pathlib import Path

from conftest import part

# Runs a real save, but stops for good once all parts and BOM rows are written.
STALLED_SAVE = """
import sys, time
from dataclasses import replace
from change_impact.storage import save_import
from change_impact.validation import validate_files

class StallingRows(list):
    def __iter__(self):
        yield from super().__iter__()
        time.sleep(120)

files = validate_files(*sys.argv[2:])
stalling = replace(files, bom=replace(files.bom, rows=StallingRows(files.bom.rows)))
save_import(sys.argv[1], stalling)
"""
DATABASE = Path("change_impact.db")
PAST_THE_CACHE = 1_000_000  # bytes; SQLite writes to the file early once its cache is full


def test_ac7_3_killed_first_import_does_not_block_the_path(run, run_import, make_files):
    large = make_files(parts=[part(f"P{i}", description="x" * 200) for i in range(20_000)])
    large.bom.write_text("parent_part,child_part,quantity,unit\nP0,P1,1,each\n")
    large.documents.write_text("document_id,title,type,revision,part_number\n")
    process = subprocess.Popen(
        [sys.executable, "-c", STALLED_SAVE, DATABASE, large.parts, large.bom, large.documents]
    )
    try:
        deadline = time.monotonic() + 60
        while not DATABASE.exists() or DATABASE.stat().st_size < PAST_THE_CACHE:
            assert process.poll() is None, "the save ended early"
            assert time.monotonic() < deadline, "the save did not start"
            time.sleep(0.01)
    finally:
        process.kill()
        process.wait()
    assert Path("change_impact.db-journal").exists()  # it was in the middle of a transaction

    listed = run("imports")
    assert (listed.code, listed.out) == (0, "There are no imports yet.\n"), listed.err
    result = run_import(make_files(folder="next"))
    assert (result.code, result.out[:14]) == (0, "Saved import 1"), result.err
