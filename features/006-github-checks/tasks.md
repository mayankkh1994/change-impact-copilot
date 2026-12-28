# Tasks: Checks on GitHub

T1 to T3 are done locally by the implementer. T4 needs the pushed branch and an open pull request, which the orchestrator provides.

- [x] T1: One package list with exact versions installs everything for development, and an incomplete or contradicting list fails; `pip-audit` is in the `dev` extra (R3: AC3.2, AC3.3) - verify: install in a new environment and run `pytest`; then remove one indirect package from a copy of the list, change one version in another copy, and see the installation fail for both
- [x] T2: The workflow runs the five checks in three jobs, pinned, read-only and without secrets (R1; R2; R3: AC3.1, AC3.4, AC3.5; R4: AC4.1, AC4.3; R5) - verify: compare the file with each criterion; run each check command locally on a temporary copy with one deliberate problem of its kind and see a non-zero exit code (for `gitleaks`, a new temporary repository outside the project with an invented secret that is added and then removed); see the checksum step fail with a wrong SHA-256
- [x] T3: The README explains the checks and how to run them locally (R7) - verify: follow it in a fresh clone on Windows with Python 3.13
- [x] T4: A complete run on the pull request passes on both systems, with every problem it found fixed, and its time and billed minutes reported (R1: AC1.1, AC1.3; R2: AC2.1, AC2.3; R4: AC4.1, AC4.2; R6) - verify: the run on GitHub, and the full local suite with `pytest`, including the performance tests; one commit for each problem

After the merge, the orchestrator confirms that the push to `main` started a run and that it passed (AC1.2).
