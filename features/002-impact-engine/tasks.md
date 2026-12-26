# Tasks: Impact engine

Do not start until `status.md` records that the spec is approved.

- [x] T1: The engine finds the changed and affected parts for one change of each kind, and its result matches the part lists of ECR-001 and ECR-003 (R1; R7: AC7.1) - verify: `pytest tests/test_impact.py`
- [x] T2: Each affected part has its shortest path, with the fixed order for equal ones, and a BOM with a huge number of paths works (R2; R9: AC9.3, at engine level) - verify: `pytest tests/test_impact.py`
- [x] T3: The engine finds the affected documents, each with its affected or changed parts, matching ECR-001 and ECR-003 (R3: AC3.1, AC3.2, AC3.3) - verify: `pytest tests/test_impact.py`
- [x] T4: Several changes are numbered, repeats are left out and the results are combined (R4: AC4.1, AC4.2) - verify: `pytest tests/test_impact.py`
- [ ] T5: Wrong changes, including more than 20, return all errors and no impact object (R4: AC4.3; R5: AC5.1 to AC5.6; R7: AC7.2) - verify: `pytest tests/test_impact_errors.py`
- [ ] T6: Doubtful changes return warnings along with the full result (R6) - verify: `pytest tests/test_impact_errors.py`
- [ ] T7: The `impact` command reads the current import, prints the full result, warnings or errors, and returns the right exit code (R1: AC1.6; R3: AC3.4; R5: exit codes, AC5.7; R7: AC7.3, AC7.4; R8) - verify: `pytest tests/test_impact_command.py`
- [ ] T8: Hostile descriptions, titles and part numbers do not change the result, are printed safely and are not logged; known IDs are never cut (security rules) - verify: `pytest tests/test_hostile_input.py`
- [ ] T9: The command meets the time limits on the full-size data and the BOM with a huge number of paths (R9) - verify: `pytest tests/test_performance.py -s`, with the measured times in the implementer's report
- [ ] T10: The main `README.md` explains installing, importing and running an impact check (R10) - verify: follow it in a new virtual environment and compare the result with `sample-data/expected/ECR-001.json`
