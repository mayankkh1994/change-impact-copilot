Verdict: PASS (for review round 1, before the push)

There is no BLOCKER or MAJOR finding. This is not approval to merge: T4 is open, so AC4.1, AC4.2 and R6 are unproven. One of them, the 5-minute limit on Windows, will probably be missed (first finding).

## Criteria
| ID | Met? | Code | Test / evidence |
|---|---|---|---|
| AC1.1, AC1.2 | By reading; run open | `.github/workflows/checks.yml:5-9` | Default pull request events, no path filter; pushes to `main` only |
| AC1.3 | By reading; run open | `checks.yml:16-18` | Grouped by pull request number; each push to `main` has its own group |
| AC2.1 | Open (T4) | `checks.yml:53-54` | All five checks pass locally; Linux and Python 3.12 not run |
| AC2.2 | Yes locally, one gap (finding 2) | `checks.yml:77-105` | I saw exit 1 for a failing test, a style error, a badly formatted file and a vulnerable Jinja2 3.1.2. The secret case is the orchestrator's result |
| AC2.3 | By reading; run open | `checks.yml:28, 78-104` | `fail-fast: false`, `!cancelled()`; gitleaks does not depend on the installation |
| AC2.4 | Yes | `checks.yml:85` | All 59 listed packages audited; exit 1 with no network and an empty cache; exit 1 for a version unknown to PyPI |
| AC2.5 | By reading, plus the orchestrator's run | `checks.yml:64, 105` | Full history; `HEAD` only; value redacted. In the gitleaks 8.30.1 source, any unexpected git error gives exit 1 |
| AC3.1 | Yes | `checks.yml:40, 43, 61, 65` | `git ls-remote`: checkout v7.0.1 = `3d3c42e5…`, setup-python v7.1.0 = `6d4fd22b…`; both are the newest v7 tags |
| AC3.2 | Yes | `requirements-dev.txt` | See "Can the list drift?" |
| AC3.3 | Yes | `checks.yml:51, 74` | Installation fails without h11, without colorama (on Windows), with another ruff, and with another setuptools |
| AC3.4 | Yes | `checks.yml:93-100` | SHA-256 equals the official checksum file; a wrong file stops the step before unpacking |
| AC3.5 | Yes | `checks.yml:32, 35, 58` | Both labels are in GitHub's current image list; Python 3.12 and 3.13 are preinstalled on the images that need them |
| AC4.1 | Probably not on Windows | `checks.yml:38, 59` | Finding 1 |
| AC4.2 | Open (T4) | - | - |
| AC4.3 | Yes | `checks.yml:54`, `README.md:187` | Performance test file unchanged |
| AC5.1 to AC5.3 | Yes | `checks.yml:6, 11-12, 42, 63` | No secrets, no text from the pull request in a command, no live check |
| AC6.1 to AC6.5 | Open (T4) | - | `sample-data/expected/` is not in the diff |
| AC7.1 to AC7.3 | Yes | `README.md:172-235` | Installation, ruff, audit and tests ran in a fresh clone, from Git Bash. The gitleaks command passes its arguments correctly from PowerShell. I did not run gitleaks or the performance tests |

## Findings

### [MINOR, unconfirmed] The Windows job will probably exceed 5 minutes, and could reach the 10-minute stop
Where: `.github/workflows/checks.yml:38`, `spec.md` AC4.1
Problem: On the owner's laptop the tests alone take 217 s (implementer) or 263 s (my run without other load). The three installation steps took 73 s, including creating the environment. Together that is about 290 to 336 s, already at the limit. GitHub gives private repositories 2 processors and 8 GB. If that machine is twice as slow, the job is stopped at 10 minutes and AC6.5 cannot be met. A package cache would save little, because the tests dominate.
One cheap lever: the six cases of `test_ac7_6_a_connection_that_cannot_be_set_up` in `tests/test_assess_command.py` take about 15 s each, about 90 s in total. The same command run directly took about 5 s. I did not trace the difference.
Requirement: AC4.1
Suggested fix: Measure on the first run. If it is too slow, speed up these six cases first. If that is not enough, ask for a change of the limit in the spec; do not remove tests.

### [MINOR] A secret can be exempted from the scan without any sign in the log
Where: `.github/workflows/checks.yml:105`
Problem: gitleaks 8.30.1 skips a line that contains the comment `gitleaks:allow`, and logs this only at trace level. It also obeys a `.gitleaks.toml` or `.gitleaksignore` in the checked commit. A `.gitattributes` line such as `*.txt -diff` makes git report these files as binary, and gitleaks skips binary files. In each case the check is green although a secret was committed. None of these files exists today.
Requirement: AC2.2 (no silent failure), and the rule that an exception needs the owner's approval
Suggested fix: Add `--ignore-gitleaks-allow` here and in the README. Fail or warn if one of the exception files appears, or name them in the README as changes that need the owner's approval.

### [MINOR] An existing test fails when the temporary path contains "49"
Where: `tests/web/test_escaping.py:31` (from feature 005, not changed here)
Problem: The test asserts that the page text has no "49" (the result of `7*7`), but one page shows the database path. pytest numbers its folders, so a local run in `pytest-49` fails. I confirmed this with that folder name. A new GitHub machine starts at `pytest-0`, so it should not fail there. The README now asks for local runs before each merge, so it will be met.
Requirement: AC2.1, AC7.2
Suggested fix: Use a product that cannot occur in a path, or remove the path before the check. Pass this to the work on 005.

## What was asked in particular

**Can the list drift from `pyproject.toml`?** Not for anything that is needed. I evaluated the dependency conditions for Windows and Linux with 3.12 and 3.13: nothing is missing, contradictory or superfluous. Every package has a ready-made file for all four combinations. Two limits:
- A package that is no longer needed can stay in the list unnoticed. It is still audited.
- A package needed only on Windows, such as colorama, is missed only by the Windows job. That job exists.

**What could a malicious pull request or package do?** It can run code on the machine and read the repository contents. It finds no stored token, no repository secret and no cache to poison. It could also fake the results of later steps in the same job. A pull request from someone with write access can change the workflow itself, including its permissions, so changes to `.github/` need the owner's eye.

**Runner risks:**
- With Linux line endings and a short Windows folder name together, 1391 of 1392 tests passed. The one failure is finding 3.
- No tracked file names differ only in case.
- A scan of the syntax and library calls found nothing newer than Python 3.12.
- Several tests have fixed time limits outside the performance file and could fail on a slow machine: 2 s in `test_evidence.py`, 5 s in `test_problems.py`, and 5 s for stopping the server in `tests/web`.

## Not verified
- **Linux and Python 3.12:** neither is available here.
- **gitleaks itself:** I did not run it, because downloading and running it was not allowed. I read its source and rely on `checks-1.txt`, which has 111 commits; the branch now has 112.
- **Performance tests:** not run.
- **Free minutes:** not looked up. GitHub's price page lists $0.006 per minute for Linux and $0.010 for Windows with 2 processors, and rounds each job up to a whole minute.

**The first run on GitHub must show:**
1. All three jobs start on the pull request and pass, and the test logs show the Python version and the number of tests.
2. The time of each job, above all Windows, and the billed minutes.
3. gitleaks scans the full history, not one commit.
4. A second push cancels the older run.
5. One failed check does not hide the others.
6. After the merge, the push to `main` starts its own run.

**When no run starts:** GitHub starts none if the pull request conflicts with `main`, if the commit message contains `[skip ci]`, or if only the target branch of an open pull request changes to `main`. If this pull request is first opened against the 005 branch, it needs a new commit after the switch. Missing checks are not passed checks.

**Side effects:** One of my helper scripts kept restarting itself for about two minutes. I stopped it and confirmed that none of its processes remained. My review folder is deleted and the copy is unchanged. Its output log (over 7 MB) may remain in the session's `tasks` folder.
