# Tasks: BOM import

Do not start until the owner has approved `spec.md` and `status.md` records the approval.

- [x] T1: The package installs, and both commands exist with their options and usage errors; pytest and ruff run (R9: AC9.1) - verify: `pytest tests/test_cli.py` and `ruff check`
- [x] T2: The three files are read into rows with correct row numbers; unreadable, oversized and malformed files give errors (R1: AC1.4, AC1.6; R2; R8: AC8.2, AC8.3) - verify: `pytest tests/test_reader.py`
- [x] T3: Every value is checked against the file format table, and each error names file, row, column, value and expectation (R1: AC1.5; R3) - verify: `pytest tests/test_values.py`
- [x] T4: Duplicates, conflicts and unknown parts are found across rows and files (R1: AC1.3; R4) - verify: `pytest tests/test_consistency.py`
- [x] T5: Loops and excessive depth are found without recursion (R5) - verify: `pytest tests/test_bom_structure.py`
- [x] T6: All checks run together and return one ordered result with errors, warnings and counts (R1: AC1.7; R6: AC6.1, AC6.3, AC6.4) - verify: `pytest tests/test_validation.py`
- [ ] T7: A valid set is saved in one transaction and can be read back, as the current import or by number; a document with several parts is stored once; a failed save changes nothing (R1: AC1.2, AC1.3; R4: AC4.6; R7: AC7.1, AC7.2, AC7.3; R9: AC9.3) - verify: `pytest tests/test_storage.py`
- [ ] T8: The `import` command loads the sample files, prints the summary or the errors, returns the right exit code for each kind of error, and recognises files that are already loaded (R1: AC1.1; exit codes in R2 to R5 and R8; R6: AC6.2; R7: AC7.4; R9: AC9.2, AC9.3, AC9.4) - verify: `pytest tests/test_import_command.py`
- [ ] T9: The `imports` command lists imports and marks the current one (R7: AC7.5) - verify: `pytest tests/test_imports_command.py`
- [ ] T10: Hostile content is saved unchanged, and hostile values are shown safely in messages: instruction text, formulas, SQL, HTML and terminal control codes; logs contain no file contents (R1: AC1.2; R3: AC3.4; security rules) - verify: `pytest tests/test_hostile_input.py`
- [ ] T11: A generated set at the size limits imports within the time limit (R8: AC8.1) - verify: `pytest tests/test_performance.py`, with the measured time in the implementer's report
