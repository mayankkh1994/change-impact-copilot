# Checks on GitHub
Status: READY

## Goal
The owner sees on each pull request, before merging, whether the tests, the code style or a security check fails. Nothing is sent to the Claude API, and the checks can only read the repository.

## Out of scope
- Changing repository settings. "Settings for the owner" lists the ones to consider.
- The live check, and any test that needs an AI key
- Releases, deployment, scheduled runs, automatic updates, coverage reports and macOS
- Performance measurements on GitHub (R4)

## Requirements

"The checks" are the five in R2. "The workflow" is the one file that runs them.

### R1: Run at the right moments
- AC1.1: Given a pull request to `main`, when it is opened or gets a new commit, then all checks run on it, including when only documents changed.
- AC1.2: Given a push to `main`, including a merge, then all checks run on it. A push to another branch without a pull request starts nothing.
- AC1.3: Given a run that is still going for a pull request, when a newer commit arrives there, then the older run is cancelled. A run for `main` is never cancelled this way.

### R2: Run five checks
Three jobs keep the number of started machines low:

| Job | Computer and Python | Checks |
|---|---|---|
| Tests, Windows | Windows, 3.13 (the owner's version) | `pytest`, without the performance tests |
| Tests, Linux | Linux, 3.12 (the oldest supported) | `pytest`, without the performance tests |
| Style and security | Linux, 3.13 | `ruff check`, `ruff format --check`, `pip-audit`, `gitleaks` |

- AC2.1: Given a commit without problems, then all three jobs pass, and the log of each test job shows the Python version and the number of tests.
- AC2.2: Given a failing test, a style error, a wrongly formatted file, a package with a known vulnerability, or a secret in a commit, then that check and its job are shown as failed. No check is allowed to fail silently.
- AC2.3: Given one failed check, then the others still run and show their own result, unless they depend on an installation that failed.
- AC2.4: Given `pip-audit`, then it checks every package in the package list (R3), including indirect ones. If it cannot reach its data source, it fails.
- AC2.5: Given a secret that an earlier commit added and a later one removed, then `gitleaks` still fails. It scans the full history of the commit being checked, and hides the secret's value in the log.

### R3: Pin what is downloaded
- AC3.1: Given an action used by the workflow, then it is one of GitHub's own (`actions/...`), pinned to a full commit hash with its version in a comment.
- AC3.2: Given the Python packages, direct and indirect, including `pip`, `setuptools` and `pip-audit`, then one committed list gives the exact version of each, and both systems and Python versions install from it.
- AC3.3: Given a needed package that is missing from the list, or a version that differs from `pyproject.toml`, then the installation fails.
- AC3.4: Given `gitleaks` 8.30.1, then it is downloaded from its official release, and the job fails before running it if its SHA-256 differs from the value in the workflow.
- AC3.5: Given the runner images, then the workflow names a fixed system version, not `latest`.

### R4: Keep it fast and cheap
- AC4.1: Given a normal run, then each job finishes within 5 minutes. A job that hangs is stopped after 10.
- AC4.2: Given the first complete run, then the implementer's or orchestrator's report gives the minutes billed for it, and how many such runs fit in the free monthly minutes. Both use GitHub's current official figures, including the higher rate for Windows if there is one.
- AC4.3: Given `tests/test_performance.py`, then GitHub does not run it, its limits stay as they are, and the README says that it must be run locally before a merge.

Why AC4.3: the limits are for the owner's laptop. On a shared machine of unknown speed they would fail at random, and higher limits would prove little. The build workflow already runs the full suite locally before each merge.

### R5: Give no more access than needed
- AC5.1: Given the workflow, then its only permission is reading the repository contents, and the checkout does not keep its access token for later steps.
- AC5.2: Given the workflow, then it uses no repository secret and sets no variable whose name starts with `ANTHROPIC_`. It does not run `scripts/live_check.py`.
- AC5.3: Given a pull request, then the workflow starts through `pull_request`, never `pull_request_target`. No text from a pull request, such as its title or branch name, is put into a command.

### R6: Get the first run to pass honestly
The project has never run on Linux or Python 3.12, so the first run may find real problems.
- AC6.1: Given a failure caused by the product code, then the code is fixed in this feature, with a test that fails without the fix.
- AC6.2: Given a failure because a test assumes Windows or Python 3.13, then the test is corrected and still checks the same rule. A test may be skipped on one system only if its rule exists only on the other; the skip states the reason.
- AC6.3: Given a fix that would change an acceptance criterion of another feature or the stored data, then work stops and the problem goes back to the orchestrator.
- AC6.4: Given any fix, then no check, system or Python version is removed or made optional to get a pass, and `sample-data/expected/` does not change.
- AC6.5: Given the end of this feature, then a complete run on its pull request has passed before the owner is asked to approve the merge. The report lists each problem that the runs found and its fix.

### R7: Explain the checks
- AC7.1: Given the `README.md`, then it says what is checked, when and on which systems, that performance and the live check are not included, and that a failed check does not block a merge by itself.
- AC7.2: Given the `README.md` and a Windows computer with Python 3.13, when I follow it, then I can install the listed package versions and run the same five checks and the performance tests. It says where to get `gitleaks`.
- AC7.3: Given the `README.md`, then it says how to update the package list when a dependency changes, and what to do when `pip-audit` fails without a code change (update the package) or a secret is found (revoke it first, because deleting it does not remove it from the history).

## Security and data rules
- Code in a pull request runs on GitHub's machine. It must find nothing there worth stealing: no secrets, and a read-only token.
- `pip-audit` sends package names and versions to its public data source. The project itself is installed in editable mode and skipped, so its name is not looked up there.
- Never commit a real or realistic secret to prove that the scan works, not even on a temporary branch.
- Do not add an exception for a vulnerability or a found secret without the owner's approval.

## Settings for the owner
Nothing here is changed by this feature. Whether each one exists for a private repository on the owner's plan must be checked in GitHub's documentation, and the result goes into the merge summary.
1. Require the three jobs to pass before a merge to `main`. Without this, a failed check only warns.
2. Make the default access token read-only, and allow only GitHub's own actions, pinned to a full commit hash.
3. Keep the spending limit for Actions at zero, so that using up the free minutes stops the checks and costs nothing.
4. Turn on alerts for vulnerable dependencies, which also work between pull requests.

## Assumptions
Not yet confirmed by the owner. The first three matter most.
1. Two combinations of system and Python are enough: each requested system and version is covered once. The other two (Windows with 3.12, Linux with 3.13) are not tested, which saves about half of the test minutes.
2. Performance is checked locally only, so GitHub does not notice a change that makes the tool slow.
3. The new Linux and Python 3.12 problems are fixed in this feature, if there are any. Their number is unknown until the first run.
4. This feature is built after 005 is merged, so that the package list includes its packages. If it is built earlier, each later feature that adds a package must update the list.
5. Exact versions are enough for Python packages. Hashes for each file would protect better against a changed download, but need another tool to maintain.
6. Python is pinned to 3.12 and 3.13, not to a patch version, so security fixes arrive by themselves.
7. A new vulnerability can turn an unrelated pull request red. That is wanted.

## To take from official sources
Not known when this spec was written. Do not guess them; record the source in the report.
- Current versions of `actions/checkout` and `actions/setup-python`, and their full commit hashes
- Names of the current fixed Windows and Linux runner images
- SHA-256 of the Linux file of `gitleaks` 8.30.1, from the checksum file of its release
- Free minutes for a private repository, and the rate for each system

## Technical approach
- One file: `.github/workflows/checks.yml`. No package cache; add one only if AC4.1 is not met.
- Add `pip-audit` to the `dev` extra in `pyproject.toml`, with an exact version. The owner's `.venv` has 2.10.1.
- Package list: `requirements-dev.txt`, without system-specific conditions if possible, so that the audit on Linux also covers packages needed only on Windows, such as `colorama`. If a package cannot be installed on one system, audit it on the other.
- Installation: install the pinned `pip`, then the list with `--no-deps`, then the project with `--no-index --no-build-isolation -e ".[dev]"`. The last step has no access to a package index, so it fails if the list is incomplete or contradicts `pyproject.toml`. The README uses the same commands.
- Use one command per step, or a shell that stops at the first error. In PowerShell, a failed command that is not the last one can be missed. Let each check run even if an earlier check failed.
- Fetch the full history for `gitleaks`, and scan the history of the checked commit, not of all branches. Otherwise a problem on another branch fails this one.
- Likely problems on the first run, found by reading and not by running: line endings (there is no `.gitattributes`), process and pipe behaviour in `tests/test_killed_import.py` and `tests/test_failed_output.py`, and rules about reserved Windows names in feature 004 (AC9.3), where `NUL` is a normal file name on Linux.
- The workflow can only be proven on GitHub. The branch must therefore be pushed and its pull request opened before the merge gate, earlier than in the usual order. This does not merge anything. The login used for pushing may need an extra permission to change workflow files.
