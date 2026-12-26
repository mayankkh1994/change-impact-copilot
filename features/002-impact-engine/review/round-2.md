Verdict: PASS

Round 2, feature 002-impact-engine, checks at commit bb2029f. There are no findings, and both round 1 findings are resolved. I read the code, tests and check results with Read, Grep and Glob only, and ran nothing.

## Criteria
Code is in `src/change_impact/`, tests in `tests/`.

| ID | Met? | Code | Test |
|---|---|---|---|
| AC1.1, AC1.2 | Yes | `impact.py` `_walk_up`, `_combine` | `test_impact.py::test_ac1_1_and_ac1_2_expected_parts` (compares with `expected/`) |
| AC1.3 to AC1.5 | Yes | same | `test_ac1_3_to_ac1_6_affected_parts` |
| AC1.6 | Yes | same, plus `impact_report.py` `_heading` | same test, plus `test_impact_command.py::test_ac1_6_no_affected_parts` |
| AC1.7 | Yes | No filter on state; `_describe_part` prints it | `test_ac1_7_every_lifecycle_state_is_reported` (engine level) |
| AC2.1 | Yes | `_walk_up`, `_path` | two `test_ac2_1_*` tests, plus 40 random BOMs compared with a search of every path |
| AC2.2 | Yes | same | `test_ac2_2_paths_in_the_sample_data` |
| AC2.3 | Yes | `_keep_first` | three `test_ac2_3_*` tests, plus the same random comparison (length, change number and path) |
| AC3.1 to AC3.3 | Yes | `_select_documents` | `test_ac3_1_*`, `test_ac3_2_*`, `test_ac3_3_*` |
| AC3.4 | Yes | `_heading` | `test_ac3_4_no_affected_documents` |
| AC4.1, AC4.2 | Yes | `_combine`, `find_impact` | `test_ac4_1_*`, `test_ac4_2_*` |
| AC4.3 | Yes | `_check_count`, after repeats are removed | `test_impact_errors.py::test_ac4_3_limit_on_changes`, plus a command test |
| AC5.1 | Yes | `_check_change` | `test_ac5_1_*` |
| AC5.2, AC5.3 | Yes | `_check_use`, `list_assemblies` | `test_ac5_2_*` (10 and 11 assemblies), `test_ac5_3_*` |
| AC5.4, AC5.5 | Yes | `_check_change` | `test_ac5_4_*`, `test_ac5_5_*` |
| AC5.6 | Yes | `_check_circular`, `_find_contained` | `test_ac5_6_*` (refused and accepted cases) |
| AC5.7 | Yes | `cli.py` `_run_impact` | `test_ac5_7_no_import` |
| R5 general | Yes | `find_impact`, `_run_impact` | `test_r5_wrong_changes_exit_with_1`, `test_r5_all_errors_in_the_order_of_the_changes` |
| AC6.1, AC6.2 | Yes | `_find_warnings` | `test_ac6_1_*`, `test_ac6_2_*`, `test_r6_warnings_do_not_change_the_result` |
| AC7.1, AC7.2 | Yes | `Impact`, `ImpactResult` | the engine tests; `errors_of` asserts that there is no impact object |
| AC7.3 | Yes | Sorted output, no reliance on set order | `test_ac7_3_*` (two processes, different hash seeds) |
| AC7.4 | Yes | Read-only path | `test_ac7_4_the_database_does_not_change` |
| AC8.1 | Yes | `impact_report.py` | `test_ac8_1_full_output` (whole output compared) |
| AC8.2 | Yes | `_AddChange`, `_SetAssembly` | `test_ac8_2_*` |
| AC8.3 | Yes | `main`, `build_parser` (`usage_error`) | `test_ac8_3_wrong_options_show_usage`, `test_cli.py::test_unknown_words_show_the_usage_of_the_command` |
| AC8.4 | Yes | `describe_impact` | `test_ac8_4_*` (1,500 parts and documents) |
| AC8.5 | Yes | `main`, `_run_impact`, `_write_output`, `_discard_output` | `test_ac8_5_*`, `test_failed_output.py` |
| AC9.1 | Yes | `_walk_up` | 4.0 s, limit 10 s; 73,040 affected parts |
| AC9.2 | Yes | `_walk_up`, `_find_contained` | 6.4 s, limit 30 s; 81,482 affected parts |
| AC9.3 | Yes | `_walk_up` | 0.4 s, limit 5 s; 99 affected parts |
| AC10.1 | Yes by reading; see "Not verified" | `README.md` | Manual only. The README output matches the string in `test_ac8_1_full_output` |

## Round 1 findings
1. **An unknown option showed the general usage: resolved.** `main` now uses `parse_known_args` and reports leftover words through the chosen subcommand's own `error`. Each word goes through `show_value`, so it is escaped and cut to 50 characters. The AC8.3 test now requires `usage: python -m change_impact impact [-h]`, so it would fail on the old behaviour. A second test covers `import`, `imports` and `impact` with hostile and 5,000-character words.
2. **A failed write gave an extra Python message and exit code 120: resolved.**
   - `_write_output` writes and flushes inside the error handling, and turns an `OSError` into one clear message.
   - `_discard_output` then points standard output at the null device, so Python's flush at exit cannot fail again.
   - Subprocess tests close the pipe and require exactly one line on standard error and exit code 1. They cover a failure during the write and one at the flush.

**Effect of the fixes on feature 001:** the `import` and `imports` commands now also use `_write_output`.
- Their normal text is unchanged.
- If the output fails after a save, the exit code is 1, but the message still says what was saved. A test covers this.

I found no new problem in the fixes.

## Security, scope and tests
- **Security checklist:** no problem found. There is no new SQL or dependency. Printed values are escaped, and known IDs are never cut. Logs hold only counts, the import number and error types. The upward walks are not recursive and visit each part once. Malformed, oversized and hostile values are tested.
- **Scope:** `sample-data/expected/` is not in the diff. The feature 001 performance test was restructured, but its 60-second limit and count check remain. The change to `import` and `imports` output goes slightly beyond this spec, but follows from the round 1 fixes. "Owner decisions" in `docs/product-brief.md` records process choices only.
- **Tests:** none weakened; the AC8.3 test is stricter than in round 1.

## Findings
None.

## Not verified
- **README install step (AC10.1):** the README says `python -m pip install .`, but `round-1-followup.md` records the fresh-clone run as "install (editable)". So there is no record of the exact README command being run. From `pyproject.toml` I expect it to work. One run of that exact command would settle it.
- **macOS and Linux:** the README steps were not run there, as the follow-up says. The checks ran on the owner's laptop with Python 3.13.7. Python 3.12, the stated minimum, was not tested.
- **Failed writes:** the tests cover a closed pipe and a missing standard output. A full disk takes the same `OSError` path but was not tested.
- **Orchestrator's brute-force comparison:** I have only its summary in `round-1-followup.md`, not the script or its output. My verdict does not rely on it.
- **Checks:** pytest (326 tests in three groups, plus 4 performance tests), ruff check, ruff format, pip-audit and gitleaks all passed. I saw no failed check. No other check is listed.
- **Owner confirmation:** the spec's nine assumptions are still marked "Not yet confirmed by the owner". `status.md` says they go to the owner at the merge gate. The first four matter most.
