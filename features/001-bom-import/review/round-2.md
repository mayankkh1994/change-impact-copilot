    Verdict: PASS

Round 2, feature 001-bom-import. I found no BLOCKER or MAJOR findings, and one MINOR finding. All four round 1 findings are resolved. I reviewed by reading only and ran nothing myself.

## Criteria

Source paths are under `src/change_impact/`, tests under `tests/`.

| ID | Met? | Code | Test |
|---|---|---|---|
| AC1.1 | Yes | `cli.py` `_run_import`, `importer.py` | `test_import_command.py` `test_ac1_1_and_ac9_2_*` (exact output) |
| AC1.2, AC1.3 | Yes | `storage.py` `_save`, `_read` | `test_storage.py` `test_ac1_2_and_ac1_3_*` (every row compared with the files); `test_hostile_input.py` |
| AC1.4 | Yes | `reader.py` `read_file`, `_read_rows` | `test_reader.py` `test_ac1_4_*` |
| AC1.5 | Yes | `values.py` `check_values` | `test_values.py` `test_ac1_5_*` |
| AC1.6 | Yes | `reader.py` `_read_header` | `test_reader.py`, `test_import_command.py`, `test_hostile_input.py` |
| AC1.7 | Yes | `validation.py`, `formats.py` `may_be_empty` | `test_validation.py`, `test_import_command.py` |
| AC2.1-AC2.5 | Yes | `reader.py` | `test_reader.py` `test_ac2_*`; exit code and unchanged database in `test_import_command.py` |
| AC3.1-AC3.4 | Yes | `formats.py`, `values.py` | `test_values.py` `test_ac3_*`; `test_import_command.py` |
| AC4.1-AC4.5, AC4.7 | Yes | `consistency.py` | `test_consistency.py`, `test_import_command.py` |
| AC4.6 | Yes | `storage.py` `_save`, `validation.py` `counts` | `test_storage.py` `test_ac4_6_*` |
| AC5.1, AC5.2 | Yes | `bom_structure.py` `check_structure`, `_describe_loop` | `test_bom_structure.py` `test_ac5_1_*`, `test_ac5_2_*` |
| AC5.3 | Yes, with a disclosed limit for heavily tangled loops (finding 1) | `bom_structure.py` `find_loops` | `test_bom_structure.py` `test_ac5_3_*`, including 300 random graphs compared with a brute-force list |
| AC5.4, AC5.5 | Yes | `bom_structure.py` `_check_depth` | `test_bom_structure.py` `test_ac5_4_*` (50 and 51 links), `test_ac5_5_*` |
| AC6.1, AC6.3, AC6.4 | Yes | `validation.py`, `consistency.py` | `test_validation.py` `test_ac6_*` |
| AC6.2 | Yes | `cli.py` `_print_problems` | `test_import_command.py` `test_ac6_2_*` |
| AC7.1, AC7.2 | Yes | `storage.py` `_save`, `read_import` | `test_storage.py` `test_ac7_1_and_ac7_2_*` |
| AC7.3 | Yes | `storage.py` `save_import`, `_transaction` | `test_storage.py` `test_ac7_3_*`; `test_killed_import.py` |
| AC7.4 | Yes | `storage.py` `_save` (hash comparison) | `test_import_command.py` `test_ac7_4_*` |
| AC7.5 | Yes | `cli.py` `_run_list`, `storage.py` `list_imports` | `test_imports_command.py` |
| AC8.1 | Yes, 10.5 s | Whole import | `test_performance.py` (full size, 19 links deep) |
| AC8.2, AC8.3 | Yes | `reader.py` | `test_reader.py` `test_ac8_*`; `test_import_command.py` |
| AC9.1 | Yes | `cli.py` `build_parser` | `test_cli.py` |
| AC9.2 | Yes | `cli.py` `DEFAULT_DATABASE` | `test_import_command.py` |
| AC9.3 | Yes | `storage.py` `check_database`, `_connect` | `test_storage.py`, `test_import_command.py` |
| AC9.4 | Yes | `cli.py` `main` | `conftest.py` `run` checks every in-process command; `test_ac9_4_*` |

## Round 1 findings

| # | Status | Evidence |
|---|---|---|
| 1. Overlapping loops hide separate ones | Resolved for up to 20 loops in a connected group; disclosed above that | Each connected group is searched for all its loops. I checked the grouping and listing algorithms by reading and found no error. The round 1 example is now a test. Above 20 loops, a note tells the analyst that some are missing. |
| 2. Killed first import blocks the path | Resolved | The empty tables and application ID are committed before the data, so the header check accepts the file and SQLite can roll back. `_has_tables` covers a kill during that first short transaction. The test kills a real process mid-save, then lists and imports on the same path. |
| 3. Ctrl+C prints a stack trace | Resolved | `main` catches it and returns 130. The message is also true if the interrupt arrives after the commit; three moments are tested. Ctrl+C in the brief start-up, while modules load and before `main` runs, can still print a trace. No criterion covers that and no data is involved. |
| 4. Header warning not checked for escaping | Resolved | The test now checks the escaped column name and the printable-characters rule on both runs. |

**Side effects of the fixes:**
- A first import that fails after the tables are committed now leaves a database with empty tables, where it previously left no file. This fits the spec's definition of "nothing is saved", and `imports` then reports that there are none.
- One wrong BOM row can now produce up to 20 loop errors when parts are shared. They are all true loops and count towards the 100 shown.

## Findings

### [MINOR] 1. Two separate loops can still go unlisted in a group with more than 20 loops
Where: `src/change_impact/bom_structure.py:59-64` and `:172-187`

Problem: When a connected group has more than 20 loops, the code falls back to the round 1 selection method. That method can pick a loop that crosses two separate loops, and then lists neither of them. I inferred this from the code and did not build a failing example, so the exact input is unconfirmed. The import is still refused, at least one loop per group is found, and the output says "Not all BOM loops are listed", so nothing wrong is saved and the analyst is not misled.

Requirement: AC5.3, read strictly. It sets no limit on how tangled the loops may be. I count it as met because the gap needs more than 20 connected loops and is stated in the output.

Suggested fix: No code change needed. Ask the owner to accept the limit, and record it in AC5.3 or the assumptions in `spec.md`.

## Security, scope and data
- **Security checklist:** I found no violations in the sections that apply. Size and row limits come before validation, SQL values are parameterised, file names are only displayed, shown values are escaped and cut, and logs hold counts and error types. There is no network or LLM use.
- **Tests:** none were weakened. The changed loop assertions are stricter than before.
- **Scope:** the fixes stay within the four findings. The diff does not touch `sample-data/`, including `sample-data/expected/`.
- **Embedded instructions:** the only text addressed to an AI is the known injection in `ECR-003.md`, which a test uses as data. Nothing in the diff tried to direct this review.

## Not verified
- **Check results:** pytest (178 passed across four runs that cover all 12 test files), ruff check, ruff format, pip-audit and gitleaks all pass in `checks-2.txt` at commit 0db1328. No check is listed as not run. I did not rerun any of them.
- **AC8.1:** the 10.5 seconds is the orchestrator's measurement. I could not confirm that it ran on the owner's laptop.
- **Real Ctrl+C:** the tests raise the interrupt inside Python; no check sends an actual Ctrl+C from a terminal.
- **Power loss:** the kill test covers a stopped process, not a power cut during the first write to a new file.
