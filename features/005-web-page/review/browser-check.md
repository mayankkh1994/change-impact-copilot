# Manual check in a real browser

Done by the orchestrator on 2026-12-27 at 0006c05, in the built-in browser of the Claude desktop app (Chromium) on Windows 11, with `scripts/demo_web.py` and without a key. No call to the real API. Screenshots are in `screenshots/`.

| Step | Result | What was seen |
|---|---|---|
| 1 Start page | PASS | Says that sample answers are used and that the data must be imported first |
| 2 Wrong parts file | PASS | 6 errors, each naming `bom.csv`; nothing saved |
| 3 Correct files | PASS | Import 1: 15 parts, 16 links, 11 documents |
| 4 Replacement, by keyboard | PASS | 3 parts, 8 documents; focus visible on each stop looked at (link, field, button). A missing choice is marked, and the typed values are kept |
| 5 Download | PASS | Ends with the end mark; identical to the document of the `assess` command. Fetched with curl, not saved through the browser |
| 6 Send once | PASS | Double click gave one send in the log; going back shows "Already sent" without a button |
| 7 AI paragraph | PASS | Facts shown first, then the labelled paragraph on the page. The new download was not opened |
| 8 ECR-002 and ECR-003 | PASS | ECR-002 incomplete with 5 questions and no counts; ECR-003 has no word about approval except the two headings for the approver |
| 9 320 pixels wide | PASS | Start, before sending and result page: scroll width 320; light colours |
| 10 Other website | PASS | Posts to `/`, `/import` and `/changes` refused with 403; the frame stays empty |
| 11 Console and network | PASS | Only addresses of the app; the console errors are the 422 pages and a fetch by the checker, which the policy blocked |
| 12 Ctrl+C | PASS | Stops at once with a message; both temporary folders are gone |

Small things to improve:
1. "from the change request pasted text, read by an AI" reads badly for pasted text.
2. On the page before sending the facts, "writes a paragraph for the summary:" ends with a colon, but no list follows.
3. The demo notice is wider than the content below it.
4. The third line of the summary starts with a small letter: "affected finished goods".
5. An open start page asks for a tab icon each time, which fills the log with "unknown address: 404".
