Verdict: PASS

Review round 2, feature 005. No BLOCKER or MAJOR findings, 4 MINOR. All 5 findings of round 1 and browser points 1 to 4 are fixed. I ran real servers from the copy (`change_impact.__file__` checked) with a stub AI client and the demo script, over raw sockets and HTTP. For comparison I also ran the code from before the fixes (0006c05), exported to my own folder.

My run of `tests/web` plus 5 related test files gave 391 passed and **1 failed**, exit code 1. The failure is a test that depends on speed (finding 3), not a fault in the product. The orchestrator's run in checks-2.txt passed completely.

"Own" means I reproduced it myself.

## Criteria
| ID | Met? | Code | Test |
|---|---|---|---|
| AC1.4 | Yes | workspace.PAGE_LOCK_SECONDS, storage._connect | test_serve_command. Own: with the database locked, stopping took 1.4 s with 1 waiting page, 1.6 s with 30 and 3.1 s with 60; 2.3 s with a half-sent form. Always code 130, folder gone |
| AC5.7, AC10.4 | Yes | storage.ImportId, workspace, app._can_add_paragraph | test_sending, test_kept_results. Own: newer import, same files twice, files of import 1 again as import 3, database deleted and replaced. Notices were right and nothing was sent for old data. Importing the same files twice does not mark a result as outdated |
| AC6.1, AC9.1, AC13.1 (wording) | Yes | assessment_report.py, model_settings.py, request_file.py | test_result, test_readings, test_ai_paragraph. Own: pasted text, a file, a NUL character, the notice for the facts |
| AC8.1 | Yes | assessment_report.py | test_serve_command. Own: download identical to the output of `assess` |
| R11 | Yes | request_checks.py | test_request_checks. Own: 17 cases of smuggling, pipelining and `Expect`; no request hidden in a body was carried out |
| AC12.1 | Yes | forms.store_files, request_checks.read_body | test_body_limits. Own: details below |
| AC12.3 | Yes | forms._StoringParser | test_body_limits. Own: 36 odd bodies, each with a length and with two chunk sizes, and 10 content types |
| AC12.4 | Yes, except when the disk is full (finding 1) | forms.store_files | test_import (finding 3). Own: 48 broken connections (closed, reset, half closed) left no file and started no import |
| AC13.3 | Yes | storage, workspace | Own: locked and deleted database; nothing half saved, and the server went on |
| AC14.6 (banner) | Yes, from the code and test | base.html, style.css | test_page_structure |

More on the points you asked about:
- **Upload size:** three files of 50 MB peaked at 150 MB on disk, and one of 149 MB at 149 MB, so there is no second copy. Uploads of 160 and 180 MB got 413 and peaked at 149 MB or less.
- **Complete files:** the import always read complete files. With 30 parallel uploads, 7 were imported with their own content and 23 were refused because the queue was full. No file was left.
- **Other bodies:** 8 addresses, 4 content types and 3 ways of sending over 100 KB all gave 413 without an effect. A body cut off during "Send" sent nothing. With 60 slow bodies open, the start page took 0.07 s.
- **Facts and assessments:** for up to 400 random change sets and the three readings, assessments, facts and notices from the old and new code were byte for byte the same.
- **Pages during a large import in the same server** (100,000 parts, 300,000 links): no error page in any run, slowest page 0.82 s.

I found no weakened test, no edit to `sample-data/expected/`, and no work outside the fixes.

## Findings

### [MINOR] Uploaded files stay on disk if the disk fills up at the wrong moment
Where: src/change_impact/web/forms.py:123 (`finally` in `store_files`) and `close_files`
Problem: if a file still has unwritten data, `close()` raises the "disk full" error again. The files after it are then not closed, and `delete_files` is never reached. On a real server with a simulated full disk (parts file of 20 MB, disk full at the small BOM file), the answer was 500 and the 20 MB file stayed. The temporary folder could not be removed at the stop either; the message named it. If the disk fills in the middle of a large file, everything was usually deleted. I rated it MINOR because it needs a full disk at one of the last small writes. Strictly, AC12.4 is not met in that case. I did not compare this with round 1.
Requirement: AC12.4
Suggested fix: close each file on its own, ignore errors there, and always delete. Add a test with a file whose `close` fails.

### [MINOR] A page can fail while the `import` command saves into the same database
Where: src/change_impact/web/workspace.py:43 (`PAGE_LOCK_SECONDS`)
Problem: while the command saved 100,000 parts from another window, one start page got 503 "database is locked" in both runs that completed an import. The old code waited up to 2.6 s and showed no error in its one run. The page says to try again, and that works. `check_changes` reads the database in the same way, so a form sent at that moment gets the error page instead of the form with its input (read from the code, not tried).
Requirement: side effect of the fix for AC1.4
Suggested fix: accept it and mention it in the README, or wait about 2 s. My longest stop was 3.1 s, so measure again.

### [MINOR] A test for left files fails on a busy computer
Where: tests/web/test_import.py:127 to 133
Problem: `short_wait` shows the working page after 0.05 s, but the test checks the folder without waiting for the import to finish. It failed once in my large run. It passed 20 times alone, and failed again when I delayed the import by 0.15 s. The fixes did not change this test.
Requirement: AC15.1
Suggested fix: use `wait_for_outcome` before the first check of the folder.

### [MINOR] On Windows, a connection that is reset at once stops the server from accepting any other
Where: src/change_impact/web/server.py:86 (`loop="asyncio"`)
Problem: after 12 connections that were opened and reset immediately, every new connection was refused, while the process kept running. Results in memory can then no longer be reached. The cause is in Python: its Windows event loop closes the listening socket when accepting a connection fails. The old code does the same, so the fixes did not cause it. 400 connections closed normally, and 400 closed after a request, did no harm. I know of no browser action that causes it; a port scanner or security program could.
Requirement: the server should keep running (compare AC13.3)
Suggested fix: use the selector event loop on Windows, and test with reset connections.

## Not verified
- Checks against the real API: not run, by the owner's decision. The tab icon was left on purpose. Neither is a finding.
- **Unexplained:** in 3 runs under heavy load, a new connection to my server got no answer for 21 s. Two of these were on two separate servers at about the same moment, and the next try worked. That points to the computer rather than the app, but I could not prove it.
- A really full disk: I simulated the error in the file layer.
- The new banner position in a real browser.
- Not re-run by me: performance tests, ruff, pip-audit, gitleaks and the rest of the suite. I read their results in checks-2.txt.
- macOS and Linux.

Clean-up: `git status` in the copy shows no changes, my servers are stopped, and my large test data is deleted. My scripts (about 100 KB) are in `C:\Users\palak\AppData\Local\Temp\claude\s\795535366045\scratchpad\rv5c00b65126cb`.
