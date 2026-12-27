# Tasks: Web page

Do not start until `status.md` records that the spec is approved and features 003 and 004 are finished. Test files for this feature are in `tests/web/`.

- [x] T1: The app answers with a start page and error pages in one layout, refuses requests from other hosts and origins, and sends the response headers; tests may use only the loopback address (R1: AC1.5; R11; R13: AC13.1, AC13.4; R15: AC15.1) - verify: `pytest tests/web/test_request_checks.py tests/web/test_errors.py`
- [x] T2: `serve` starts the app from a normal installation, reports a port in use, and stops cleanly (R1: AC1.1 to AC1.4) - verify: `pytest tests/web/test_serve_command.py`, which requests a page over real HTTP; then `pip install .` in a new environment and open the start page with its style
- [x] T3: Body limits hold while the body arrives, and bad forms are refused (R12: AC12.1, AC12.3) - verify: `pytest tests/web/test_body_limits.py`
- [x] T4: Jobs run in the background with a queue, a working page and a list on the start page; a failed job does not stop the others (R10: AC10.1 to AC10.3, AC10.6; R13: AC13.2) - verify: `pytest tests/web/test_jobs.py`
- [x] T5: The three files can be imported, with display names, errors and clean-up (R2; R12: AC12.2, AC12.4; R13: AC13.3; R15: AC15.5) - verify: `pytest tests/web/test_import.py tests/test_import_command.py`
- [x] T6: A change by part numbers gives a result page without a key, and form errors keep the input and name the right row (R3; R6: AC6.1, AC6.2, AC6.4; R14: AC14.2) - verify: `pytest tests/web/test_changes.py tests/web/test_result.py`
- [x] T7: Long lists are shown in complete pages with "Find in this result", and the largest case is fast enough (R7) - verify: `pytest tests/web/test_lists.py tests/test_performance.py`
- [x] T8: The assessment can be downloaded with the same bytes as from the command; old results are marked and dropped as specified (R8; R10: AC10.4, AC10.5) - verify: `pytest tests/web/test_download.py tests/web/test_kept_results.py`
- [x] T9: A written request can be uploaded or pasted, is shown before sending, and is sent once and unchanged (R4: AC4.1, AC4.2; R5) - verify: `pytest tests/web/test_sending.py` with a fake client, including simultaneous submissions and a newer import
- [x] T10: Readings and failed calls are shown completely, also without an impact (R4: AC4.3, AC4.4; R6: AC6.3, AC6.5) - verify: `pytest tests/web/test_readings.py`
- [x] T11: The AI paragraph can be requested from a result, with its own page before sending (R9; R10: AC10.4) - verify: `pytest tests/web/test_ai_paragraph.py`
- [x] T12: Hostile text is literal on every page, and every page has a sound structure and enough contrast (R12: AC12.5; R14: AC14.1, AC14.5, AC14.6) - verify: `pytest tests/web/test_escaping.py tests/web/test_page_structure.py`, both over all pages in "Pages"
- [x] T13: The demo script runs the real app with sample answers, and `README.md` explains the use (R15: AC15.2, AC15.4) - verify: `pytest tests/web/test_demo.py`; follow the README with the sample data
- [x] T14: The whole suite passes, and the implementer has looked at every page in a browser at 320 pixels if a browser is available, or reports that this was not done (R14: AC14.3, AC14.4; R15: AC15.1, AC15.5) - verify: `pytest`

## Manual check in a real browser
Done by the orchestrator before gate 2, with the demo script and without a key. No call to the real API. Record each step as PASS, FAIL or NOT RUN in the review records, with screenshots of steps 2, 4, 6 and 9 for the owner.

1. Start the demo script and open the address it prints. The page says that sample answers are used and that data must be imported first.
2. Import `sample-data/bom.csv` as the parts file, with the other two correct. The errors name the file, and nothing is saved. (AC2.2)
3. Import the three correct files. Import 1 has 15 parts, 16 links and 11 documents. (AC2.1)
4. Enter the replacement of `WB-4201` with `WB-4202` in `AS-1100`, using only the keyboard. The result has 3 affected parts and 8 documents. The focus is always visible. (AC3.1, AC14.3)
5. Download the assessment and open it. Its last line is the end mark. (AC8.1)
6. Paste the text of `ECR-001.md`. Check the text and notice on the page before sending, double-click "Send", and see one result. Go back and send again: no second call in the log. (AC5.1, AC5.4)
7. Ask for the AI paragraph, check the facts, send, and see the labelled paragraph on the page and in a new download. (R9)
8. Upload `ECR-002.md` and `ECR-003.md`. The first is incomplete and shows no counts. The second says nothing about approval outside its quotes. (AC6.3, AC6.5)
9. Set the window to 320 pixels wide, and view the start, before sending and result pages. Nothing scrolls sideways. (AC14.4)
10. Save an HTML page with a form that posts to `/` of the app and to its import address, plus a frame of the start page. Serve it from another port. Both posts are refused and the frame stays empty. (R11)
11. Look at the browser's console and network list. There are no blocked resources that the page needs, and no request to another address. The missing tab icon is not a problem. (AC11.6)
12. Press Ctrl+C. The server stops within 5 seconds, and its temporary folder is gone. (AC1.4, AC12.4)

At the merge gate, report that the page has not been used with the real model, unless the owner has agreed to a paid check.
