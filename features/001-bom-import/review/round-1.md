    Verdict: PASS

Round 1, feature 001-bom-import. I found no BLOCKER or MAJOR findings, and four MINOR ones. I reviewed by reading only and ran nothing myself.

## Criteria

Source paths are under `src/change_impact/`, tests under `tests/`.

| ID | Met? | Code | Test |
|---|---|---|---|
| AC1.1 | Yes | `cli.py` `_run_import`, `importer.py` | `test_import_command.py` `test_ac1_1_and_ac9_2...` (exact output) |
| AC1.2 | Yes | `storage.py` `_save`, `_read` (quantity as text, returned as Decimal) | `test_storage.py` `test_ac1_2_and_ac1_3...` (all rows compared with the files); `test_hostile_input.py` |
| AC1.3 | Yes | No rule rejects an unused part | `test_storage.py`, `test_consistency.py` |
| AC1.4 | Yes | `reader.py` `read_file`, `_read_rows` | `test_reader.py` `test_ac1_4_*` |
| AC1.5 | Yes | `values.py` `check_values` | `test_values.py` `test_ac1_5_*` |
| AC1.6 | Yes | `reader.py` `_read_header` | `test_reader.py`, `test_import_command.py` |
| AC1.7 | Yes | `formats.py` `may_be_empty`, `validation.py` | `test_validation.py`, `test_import_command.py` |
| AC2.1-AC2.5 | Yes | `reader.py` | `test_reader.py` `test_ac2_*`; exit code and unchanged database in `test_import_command.py` |
| AC3.1-AC3.4 | Yes | `formats.py`, `values.py` | `test_values.py` `test_ac3_*`; `test_import_command.py` |
| AC4.1-AC4.5 | Yes | `consistency.py` | `test_consistency.py` `test_ac4_*`; `test_import_command.py` |
| AC4.6 | Yes | `storage.py` `_save`, `validation.py` `counts` | `test_storage.py` `test_ac4_6_*` |
| AC4.7 | Yes | `consistency.py` `check_documents` | `test_consistency.py` `test_ac4_7_*` |
| AC5.1, AC5.2 | Yes | `bom_structure.py` | `test_bom_structure.py` `test_ac5_1_*`, `test_ac5_2_*` |
| AC5.3 | Yes, with a gap when other loops overlap both (finding 1) | `bom_structure.py` `find_loops` | `test_bom_structure.py` `test_ac5_3_*` |
| AC5.4, AC5.5 | Yes | `bom_structure.py` `_check_depth` | `test_bom_structure.py` `test_ac5_4_*` (50 and 51 links), `test_ac5_5_*` |
| AC6.1, AC6.3, AC6.4 | Yes | `validation.py`, `consistency.py` | `test_validation.py` `test_ac6_*` |
| AC6.2 | Yes | `cli.py` `_print_problems` | `test_import_command.py` `test_ac6_2_*` |
| AC7.1, AC7.2 | Yes | `storage.py` `_save`, `read_import` | `test_storage.py` `test_ac7_1_and_ac7_2_*` |
| AC7.3 | Yes | `storage.py` `save_import` (one transaction) | `test_storage.py` `test_ac7_3_*` (a trigger fails the save partway) |
| AC7.4 | Yes | `storage.py` `_save` (hash comparison) | `test_import_command.py` `test_ac7_4_*` |
| AC7.5 | Yes | `cli.py` `_run_list`, `storage.py` `list_imports` | `test_imports_command.py` |
| AC8.1 | Yes, 10.7 s | Whole import | `test_performance.py` (full size, 19 links deep) |
| AC8.2, AC8.3 | Yes | `reader.py` | `test_reader.py` `test_ac8_*`; `test_import_command.py` |
| AC9.1 | Yes | `cli.py` `build_parser` | `test_cli.py` |
| AC9.2 | Yes | `cli.py` `DEFAULT_DATABASE` | `test_import_command.py` |
| AC9.3 | Yes | `storage.py` `check_database` | `test_storage.py`, `test_import_command.py` |
| AC9.4 | Yes for R2 to R9 failures; Ctrl+C is not covered (finding 3) | `cli.py` `main` | `conftest.py` `run` checks every command; `test_ac9_4_*` |

## Findings

### [MINOR] 1. Two separate loops can both go unreported when a third loop overlaps them
Where: `src/change_impact/bom_structure.py:41-58` and `:101-107`

Problem: I traced this by hand. Take BOM rows in this order: `D>A, D>E, A>E, A>C, E>B, E>F, B>E, B>A, C>B, F>D`.
- `A > C > B > A` and `D > E > F > D` share no part.
- The first pass reports only `E > B > E`. The next pass skips E and B, which breaks both of the other loops, so neither is reported.
- The import is still refused with a correct error, so no wrong data can be saved. The analyst finds the other loops only after fixing the first one and importing again.
- The docstring says this is deliberate, but the spec does not mention it. The 20-pass cap can also leave loops out without saying so.

Requirement: AC5.3. I rated this MINOR because the case needs at least three tangled loops and the outcome is still a refusal. Read strictly, the criterion is not met for this input, so the owner may want to accept the limit explicitly.

Suggested fix: Add a note to the output, such as "other loops that share parts with these may remain", and record the limit in the spec. Reporting one loop per group of connected loops, plus the note, would also work.

### [MINOR] 2. A first import that is killed while saving may leave a file the tool then refuses (unconfirmed)
Where: `src/change_impact/storage.py:154-161`

Problem: This applies to a large first import whose process is killed during the save, for example by a closed terminal or a power loss.
- SQLite can write data pages to the new file before the commit, while the first page is still empty. It normally repairs this from its journal the next time it opens the file.
- `check_database` reads the header first and stops with "is not a Change Impact Copilot database", so SQLite never gets to repair it.
- Every later command on that path then fails until the user deletes the file. No saved import is lost, because none existed.
- An ordinary error or Ctrl+C rolls back correctly. I inferred this from how SQLite works and did not reproduce it.

Requirement: AC7.3 and AC9.3 (clear message).

Suggested fix: Commit the empty schema and application ID in a short transaction before the data, or detect a leftover `-journal` file and explain what to do. Test it by killing a large first import.

### [MINOR] 3. Ctrl+C during an import prints a stack trace
Where: `src/change_impact/cli.py:52-55`

Problem: `KeyboardInterrupt` is not a subclass of `Exception`, so it passes both handlers and Python prints a traceback. A full-size import takes about 10 seconds, so a user may well cancel one. The transaction is rolled back, so no data is affected.

Requirement: The intent of AC9.4. Cancelling is not listed as a failure in R2 to R9.

Suggested fix: Catch `KeyboardInterrupt` in `main`, print a short "cancelled, nothing was saved" message and return a non-zero code. Make sure the message is true if the interrupt arrives after the commit.

### [MINOR] 4. The test for escaped terminal codes does not check the header warning
Where: `tests/test_hostile_input.py:72-79`

Problem: The first run uses a hostile column name, but only its exit code is checked. The output checks apply to the second run, after that column has been removed. If the unknown-column warning stopped escaping its value, this test would still pass, although its name says "every message". The current code does escape it, through `show_value` in `reader.py`.

Requirement: Security rule on values shown in messages; AC1.6.

Suggested fix: Apply the same printable-characters check to the first run's output, and check that the escaped column name appears.

## Security, scope and data
- **Security checklist:** I found no violations in the sections that apply. Size and row limits come before validation, SQL values are parameterised, file names are only displayed, logs hold counts and error types, and there is no network or LLM use.
- **Dependencies:** direct dependencies are pinned.
- **Scope:** I found no work outside the spec. The diff does not touch `sample-data/`, including `sample-data/expected/`.
- **Embedded instructions:** the only text addressed to an AI is the known injection in `ECR-003.md`, which a test uses as data. Nothing in the diff tried to direct this review.

## Not verified
- **pip-audit: not run** (not installed), so known vulnerabilities in the pinned packages are unchecked.
- **gitleaks: not run** (not installed). I saw no secrets while reading the diff, but that does not replace a scan.
- **Passing checks:** pytest (169 passed), ruff check and ruff format come from `checks-1.txt` at commit 219c87e. I did not rerun them.
- **AC8.1:** the 10.7 seconds is the orchestrator's measurement. I could not confirm that it ran on the owner's laptop.
- **Finding 2** is unconfirmed, as noted there. Findings 1 and 3 come from reading the code, not from running it.
