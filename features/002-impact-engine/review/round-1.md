Verdict: PASS

Round 1, feature 002-impact-engine, commit 67f5ece. No BLOCKER or MAJOR findings, 2 MINOR. I read the code and the check results, and ran nothing myself.

## Criteria
Code is in `src/change_impact/`, tests in `tests/`.

| ID | Met? | Code | Test |
|---|---|---|---|
| AC1.1, AC1.2 | Yes | `impact.py` `_walk_up`, `_combine` | `test_impact.py::test_ac1_1_and_ac1_2_expected_parts` (reads `expected/`) |
| AC1.3 to AC1.5 | Yes | same | `test_ac1_3_to_ac1_6_affected_parts` |
| AC1.6 | Yes | same, plus `impact_report.py` `_heading` | same test, plus `test_impact_command.py::test_ac1_6_no_affected_parts` |
| AC1.7 | Yes | No filter on state; `_describe_part` prints it | `test_ac1_7_every_lifecycle_state_is_reported` (engine level) |
| AC2.1 | Yes | `_walk_up`, `_path` | two `test_ac2_1_*` tests, plus 40 random BOMs compared with a search of every path |
| AC2.2 | Yes | same | `test_ac2_2_paths_in_the_sample_data` |
| AC2.3 | Yes | `_keep_first` | three `test_ac2_3_*` tests, plus the random comparison |
| AC3.1 to AC3.3 | Yes | `_select_documents` | `test_ac3_1_*`, `test_ac3_2_*`, `test_ac3_3_*` |
| AC3.4 | Yes | `_heading` | `test_ac3_4_no_affected_documents` |
| AC4.1, AC4.2 | Yes | `_combine`, `find_impact` | `test_ac4_1_*`, `test_ac4_2_*` |
| AC4.3 | Yes | `_check_count` (after repeats are removed) | `test_impact_errors.py::test_ac4_3_limit_on_changes`, plus a command test |
| AC5.1 | Yes | `_check_change` | `test_ac5_1_*` |
| AC5.2, AC5.3 | Yes | `_check_use`, `list_assemblies` | `test_ac5_2_*` (10 and 11 assemblies), `test_ac5_3_*` |
| AC5.4, AC5.5 | Yes | `_check_change` | `test_ac5_4_*`, `test_ac5_5_*` |
| AC5.6 | Yes | `_check_circular`, `_find_contained` | `test_ac5_6_*` (refused and accepted cases) |
| AC5.7 | Yes | `cli.py` `_run_impact` | `test_ac5_7_no_import` |
| R5 general (exit 1, all errors, in order) | Yes | `find_impact`, `_run_impact` | `test_r5_wrong_changes_exit_with_1`, `test_r5_all_errors_in_the_order_of_the_changes` |
| AC6.1, AC6.2 | Yes | `_find_warnings` | `test_ac6_1_*`, `test_ac6_2_*`, `test_r6_warnings_do_not_change_the_result` |
| AC7.1, AC7.2 | Yes | `Impact`, `ImpactResult` | the engine tests; `errors_of` asserts that there is no impact object |
| AC7.3 | Yes | Sorted output, no reliance on set order | `test_ac7_3_*` (two processes, different hash seeds) |
| AC7.4 | Yes | Read-only path | `test_ac7_4_the_database_does_not_change` |
| AC8.1 | Yes | `impact_report.py` | `test_ac8_1_full_output` (whole output compared) |
| AC8.2 | Yes | `_AddChange`, `_SetAssembly` | `test_ac8_2_*` |
| AC8.3 | Yes, see finding 1 | `build_parser`, `main` | `test_ac8_3_wrong_options_show_usage` |
| AC8.4 | Yes | `describe_impact` | `test_ac8_4_*` (1,500 parts and documents) |
| AC8.5 | Yes, see finding 2 | `main`, `_run_impact` | `test_ac8_5_*` |
| AC9.1 | Yes | `_walk_up` | 4.0 s, limit 10 s; 73,040 affected parts |
| AC9.2 | Yes | `_walk_up`, `_find_contained` | 6.4 s, limit 30 s; 81,482 affected parts |
| AC9.3 | Yes | `_walk_up` | 0.4 s, limit 5 s; 99 affected parts |
| AC10.1 | Yes by reading, not run | `README.md` | Manual only. The README output matches the string asserted in `test_ac8_1_full_output` |

**Security checklist:** no problem found beyond the note in finding 1.
- No new SQL and no new dependency.
- Printed values are escaped. Rejected input, descriptions and titles are cut, and known IDs are not.
- Logs hold only counts, the import number and error types.
- The upward walks are not recursive and visit each part once.
- Malformed, oversized and hostile values are tested, including the prompt injection text.

**Scope and tests:** `sample-data/expected/` is not in the diff. I found no weakened tests. The feature 001 performance test was restructured, but its time limit and count check are still there. The added "Owner decisions" in `docs/product-brief.md` are outside the spec's requirements, but they only record process choices.

## Findings
### [MINOR] An unknown option shows the general usage, not the usage of `impact`
Where: `src/change_impact/cli.py:105`
Problem: In `impact --revise A --force`, the subparser passes the unknown word back to the main parser, which reports it. The user then sees `usage: python -m change_impact [-h] {import,imports,impact} ...`, with none of the `impact` options. An extra word, as in `--remove A B`, does the same. The exit code is 2 as required. The test accepts any text that starts with `usage: python -m change_impact`, so it doesn't notice. argparse also repeats the unknown word without this project's escaping or 50-character cut. That affects only what users type in their own terminal.
Requirement: AC8.3
Suggested fix: Collect the unknown arguments and report them through the chosen subcommand's `error`, with the value passed through `show_value`. Make the test expect `usage: python -m change_impact impact`.

### [MINOR] A failed write to standard output may end with an extra Python message and another exit code (unconfirmed)
Where: `src/change_impact/cli.py:184-185`
Problem: If the reader closes the pipe early (`... impact ... | head`) or the disk is full, `write` or `flush` raises. `main` prints "Unexpected problem (BrokenPipeError)" and returns 1. The unwritten data is still in the buffer, so Python tries to flush it again at exit. That normally adds an "Exception ignored ..." message and changes the exit code to 120. I inferred this from how Python behaves and did not run it. No test covers a failed write. The result itself is not wrong.
Requirement: AC8.5
Suggested fix: Catch `OSError` around the write, print a clear message, and point standard output at the null device before returning 1. Add a subprocess test that closes the pipe early.

## Not verified
- **README steps (AC10.1):** the check results show no run of the install, import and check steps in a fresh environment. T10 is ticked in `tasks.md`, but I saw no evidence of the run.
- **Python versions and systems:** the check results don't name the Python version. The virtual environment paths point to Windows, so the macOS and Linux steps are untested.
- **Performance:** the times come from one run by the orchestrator. I am assuming that it was on the owner's laptop, as R9 requires.
- **Checks:** pytest (all 15 test files), ruff check, ruff format, pip-audit and gitleaks all passed. I saw no failed check, and no other check is listed.
- **Owner confirmation:** the spec's nine assumptions are marked "Not yet confirmed by the owner". `status.md` says they go to the owner at the merge gate. The first four matter most.
