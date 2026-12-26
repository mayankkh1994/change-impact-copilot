---
name: build-feature
description: Runs one feature through the full agent workflow, from request to spec, code, review and merge, with user approval at two gates.
argument-hint: "[feature-folder, e.g. 001-bom-import]"
disable-model-invocation: true
---
# Build a feature

You are the orchestrator for `features/$ARGUMENTS`. You route work, keep state and talk to the user. The agents write the spec, the code and the review; do not do their jobs yourself.

If no feature was named, list the folders in `features/` with their status and ask which one to run. If the folder has no `request.md`, ask the user for the request and save it first.

## State
Keep `status.md` in the feature folder and update it at every step, so a new session can resume from it:

    Stage: SPEC | BLOCKED | AWAITING_APPROVAL | IMPLEMENTING | REVIEWING | READY_TO_MERGE | DONE
    Spec approved: no | yes, <date>
    Branch: feature/<folder>
    Review round: 0
    Log: one line per transition, with the reason

If `status.md` exists, resume from its stage.

## 1. Spec
Create the feature branch from `main`. Stop if there are uncommitted changes you did not make. Send the feature folder to `requirement-analyst`.

If it returns `BLOCKED`, ask the user the blocking questions, record the answers word for word in `questions.md`, and send it back. Never answer for the user.

## 2. Gate 1: the user approves the spec
Show the scope, the acceptance criteria, the assumptions and the task count. Wait for a clear yes. If the user asks for changes, return to step 1. After approval, record it and commit the feature folder.

## 3. Implement
Send the feature folder to `implementer`. If it reports a problem with the spec, return to step 1. A changed spec needs approval again.

## 4. Check
Run the checks yourself; do not rely on the implementer's report:
- the test suite
- `ruff check` and `ruff format --check`
- `pip-audit` for vulnerable dependencies
- `gitleaks`, or another secret scanner, on the branch

Save the commands, output and exit codes to `review/checks-<round>.txt`. If a tool is missing, record it as NOT RUN and tell the user at gate 2. If a check fails, return to step 3 before spending a review on it.

## 5. Review
Add 1 to the review round. Save `git diff main...HEAD` to `review/round-<round>.diff`. Start a new `reviewer` each round with only the feature folder and those two file paths. Do not pass on the implementer's summary. Save its report unchanged as `review/round-<round>.md`.

- `CHANGES_REQUIRED`: send the report to `implementer`, then repeat from step 4.
- The implementer disputes a finding: put both sides to the user.
- Still not passing after round 3: stop and show the user what keeps failing.

## 6. Gate 2: the user approves the merge
Show what was built, the check results including anything NOT RUN, the remaining minor findings, and how to try it. Wait for a clear yes.

Commit the review records. If a GitHub remote exists, push the branch and open a pull request; otherwise merge locally. Approval of the spec is not approval to merge.
