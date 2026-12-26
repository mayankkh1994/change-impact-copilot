---
name: review-against-spec
description: Reviews a code diff against an approved spec and gives a pass or fail verdict with evidence. Use when judging whether a feature is ready to merge.
---
# Review against the spec

## Steps
1. Read `spec.md` first and note what you expect to find before you open the diff.
2. For each acceptance criterion, find the code that delivers it and the test that proves it. Ask whether that test would fail if the code were wrong.
3. Read the diff for bugs: edge cases, error handling, partial writes, wrong results. Open the surrounding code when the diff isn't enough.
4. Apply the secure-coding checklist.
5. Read the check results. A failed check blocks the merge. List any check that was not run.
6. Look for work the spec didn't ask for, weakened tests, and edits to `sample-data/expected/`.

## Severity
- **BLOCKER:** a criterion is not met, a result is wrong, data can be lost, a vulnerability can be exploited, or a check fails.
- **MAJOR:** likely to fail in realistic use, or a criterion has no meaningful test.
- **MINOR:** worth improving, but safe to merge.

Report a finding only if you can describe how it goes wrong. Mark it as unconfirmed if you could not trace it fully. Leave out style preferences that the linter doesn't enforce.

## Verdict
`PASS` needs every criterion met and no BLOCKER or MAJOR findings. Otherwise the verdict is `CHANGES_REQUIRED`. A clean review with no findings is a valid result.

## Report format

    Verdict: PASS | CHANGES_REQUIRED

    ## Criteria
    | ID | Met? | Code | Test |

    ## Findings
    ### [BLOCKER] <title>
    Where: path:line
    Problem: <input or state, then the wrong result>
    Requirement: <ID or security rule>
    Suggested fix: <direction, not a full patch>

    ## Not verified
    <checks not run, and anything you could not confirm>
