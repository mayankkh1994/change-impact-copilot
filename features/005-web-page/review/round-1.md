Verdict: PASS

Review round 1, feature 005. No BLOCKER or MAJOR findings, 5 MINOR. I ran real servers from the copy (`change_impact.__file__` checked) and talked to them over raw sockets and HTTP with a stub AI client. I also re-ran 322 tests: all of `tests/web`, plus test_request_file, test_problems, test_reader, test_no_network and test_no_wmi. All passed.

"Own" below means I reproduced it myself. "Repo test" means I rely on the named test or on checks-1.txt.

## Criteria
| ID | Met? | Code | Test |
|---|---|---|---|
| R1 | Yes; AC1.4 has an exception, finding 1 | web/server.py, cli.py | test_serve_command. Own: listens on 127.0.0.1 only; port in use and bad database give code 1; stop during an AI call, an import and an open upload took 0.25 to 2.3 s, code 130 |
| R2 | Yes | app.import_files, workspace._import | test_import. Own: 12 odd file names, missing files, errors, already full queue |
| R3 | Yes | forms.py, workspace.start_check | test_changes. Own: 16 random change sets (1 to 20 changes) on random data in random form rows; "Edit" returned the same part, replacement and assembly values |
| R4 | Yes | app._prepare_request, workspace._read_request | test_sending, test_readings. Own: both, neither, too large, not UTF-8, empty, no key, key added back |
| R5 | Yes | workspace.send, discard | test_sending. Own: 20 simultaneous sends gave 1 call; the text sent equalled the stored text; busy, discard, newer import, forgotten text and restart sent nothing |
| R6 | Yes | result.html, rendering.py | test_result, test_readings. Own: read the ECR-003 page and an unclear reading in full |
| R7 | Yes | lists.py, app._find | test_lists, test_performance. Own: every entry once and in order, paths, change numbers and document parts equal to the engine; type links and Find land on the entry. AC7.5 times are from checks-1.txt |
| R8 | Yes | app.download | test_download. Own: 16 of 16 downloads byte-identical to `assess --output`. For written requests I rely on the repo test |
| R9 | Yes | workspace._add_paragraph | test_ai_paragraph. Own: exact facts sent, label shown, only the paragraph added to the download, no second call |
| R10 | Yes | jobs.py, workspace.py | test_jobs, test_kept_results. Own: queue limit 1 + 5, input kept on refusal, dropped results, older import |
| R11 | Yes | request_checks.py | test_request_checks. Own: about 20 Host and Sec-Fetch-Site variants, 10 Origin variants, 7 methods, request smuggling (CL+TE, double CL, request inside a body); no refused request had an effect |
| R12 | Yes; see findings 2 and 3 | request_checks.py, forms.py | test_body_limits, test_escaping. Own: 160 and 310 MB bodies, broken and aborted uploads; no files left on disk |
| R13 | Yes | app error pages, _SafeFormatter | test_errors. Own: crash in an AI call, corrupt, locked and deleted database; logs searched for part numbers, names, texts, references and traces, none found |
| R14 | AC14.1, 14.2, 14.5: yes. AC14.3, 14.4: stylesheet rules only | templates, style.css | test_page_structure, test_changes. The browser part is the orchestrator's |
| R15 | Yes | demo_web.py, README, conftest | test_demo, test_no_network. Own: ran the demo with all three requests, the paragraph and another text |

Shared modules of 001 to 004: the changes only add optional arguments or split functions. I found no change in behaviour, no weakened test, no edit to `sample-data/expected/`, and no work outside the spec. The network guard now allows only the literal loopback addresses, as the spec says.

## Findings

### [MINOR] Stopping takes over 5 seconds if a page waits for a locked database
Where: src/change_impact/web/server.py:82, storage.py:168
Problem: another program holds an exclusive lock on the database, and a start page or check request is waiting for it. After Ctrl+C the command took 7.3 s in three of three runs. The likely cause is that Python waits for the web library's worker thread, which sits in SQLite's own lock timeout; I did not trace that. The exit code and clean-up are still right. It needs a lock from outside the server, so I did not rate it higher.
Requirement: AC1.4
Suggested fix: a shorter lock timeout for page reads, or do not wait for those threads at exit.

### [MINOR] Uploads are on disk twice for a moment
Where: src/change_impact/web/forms.py:90, app.import_files
Problem: the form parser stores each large file, and `save_upload` then copies it. Three files of 49 MB (allowed) peaked at 196 MB. One file of 149 MB, which can never be imported, peaked at 298 MB. An upload over 151 MB stayed at 149 MB and was refused, so I read AC12.1 as met. Everything is deleted afterwards.
Requirement: AC12.1, "No more than the limit is ever kept in memory or on disk"
Suggested fix: refuse a file above 50 MB before copying it, and move or reuse the stored file.

### [MINOR] An oversized body is accepted by forms without fields if it is not form data
Where: src/change_impact/web/app.py:444 (also 397, 452 and the paragraph form), request_checks.py
Problem: a POST to `/send/<reference>` with our own Origin, `Content-Type: text/plain`, chunked, with a 200,000-byte body got 303, and the prepared text was sent. The body is never read, so it is never counted. With a `Content-Length` it is refused. Another website cannot do this, because the Origin check comes first, and only the text that was shown is sent.
Requirement: AC12.1 (413 for any other form over 100 KB)
Suggested fix: refuse other content types for POST, or read the body to its end before acting.

### [MINOR] A replaced database file is not noticed, because import numbers start again at 1
Where: src/change_impact/web/app.py:425, 500 and 504; workspace._read_request, _add_paragraph
Problem: I made a result with import 1, deleted the database while the server ran, and imported different files, which became import 1 again. The old result showed no notice, still offered the AI paragraph, and sent one prepared before. The checks then use the wrong data. It needs a deleted file during a run.
Requirement: the purpose of AC5.7 and AC10.4
Suggested fix: compare the import time or file hashes as well as the number.

### [MINOR] Misleading message for pasted text with a NUL character
Where: src/change_impact/request_file.py, check_request
Problem: the page says "The pasted text is not a UTF-8 text file; save it as plain text in UTF-8." There is no file to save.
Requirement: AC13.1 (says what to do next)
Suggested fix: a separate wording for pasted text.

Reading as a first-time user: the path from import to download is clear, each page says what to do next, and what is sent, to whom and the cost are easy to understand. I have no finding there.

## Not verified
- Checks against the real API: not run, by the owner's decision.
- Real browser behaviour: keyboard order, 320 pixels, 200% zoom, console, and the double-click on "Send" (I tested simultaneous requests instead).
- Not re-run by me: the performance tests, ruff, pip-audit, gitleaks, `pip install .` in a new environment, and the rest of the test suite. I read their results in checks-1.txt.
- macOS and Linux.

Clean-up: `git status` in the copy shows no changes, and my servers are stopped. My scripts and outputs (about 100 KB) are in `C:\Users\palak\AppData\Local\Temp\claude\s\795535366045\scratchpad\rv5f9e69e23f`; my large test data is deleted.
