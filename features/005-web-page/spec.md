# Web page
Status: READY

## Goal
A change analyst who does not use the command line goes from three CSV files and a change to a finished draft assessment in the browser. The web layer only collects input, calls the functions of features 001 to 004 and shows their results. It adds no impact logic, question or wording rule of its own.

## Out of scope
- Accounts, use from another computer, HTTPS, and several analysts at once
- Entering or storing the API key in the page
- Listing, comparing, deleting or reactivating older imports
- Keeping results after the server stops, and editing the assessment in the page
- Suggesting part numbers while typing
- Cancelling an AI call that has started
- Scripts in the browser. Forms, links and page reloads are enough.

## Pages

| Page | Purpose |
|---|---|
| Start | The import in use, the import form, the form for part numbers, the form for a written request, recent results |
| Import result | What was saved, or the errors |
| Before sending | Exactly what goes to the AI, the notice, and "Send" or "Do not send" |
| Working | Shown while a job runs; moves on by itself |
| Result | The assessment, with long lists in pages, and the download |
| Error | One layout for every failure |

Path: Start > (Before sending) > (Working) > Result > download.

## Requirements

"Sample data" and "sample answer" are as in feature 003. "Nothing is sent" means that no request leaves the computer. "Import N" is the import that a result was made with. A "job" is an import, a check or an AI call. "Own address" is `http://127.0.0.1:<port>` or `http://localhost:<port>` with the port in use.

### R1: Start with one command
- AC1.1: Given an installation as described in `README.md`, when I run `python -m change_impact serve`, then it prints the address `http://127.0.0.1:8000`, and that address shows the start page with its style.
- AC1.2: Given `--port` or `--db`, then that port or database is used. No option or setting makes the server listen on another address than `127.0.0.1`.
- AC1.3: Given a port that is in use, or a database path that cannot be used, then the command exits with code 1 and a clear message. For the port, the message suggests `--port`.
- AC1.4: Given Ctrl+C, also during a job, then the command stops within 5 seconds with code 130. If an AI call was running, it says that the data may already have been sent. A running import is saved completely or not at all.
- AC1.5: Given an import, then the start page shows its number, UTC date and time, file names and counts. Given none, then it says to import first, and the other two forms are not offered.

### R2: Import the three files
- AC2.1: Given the sample files, when I import them, then the page says that import 1 was saved with 15 parts, 16 BOM links and 11 documents, and links to the start page, which shows import 1.
- AC2.2: Given files with errors, then the page says that nothing was saved, names the import that is still in use, and shows the same errors, warnings and notes as the `import` command: file, row, column and message, the first 100 and the total.
- AC2.3: Given one or more files that were not chosen, then the page names each one and nothing is imported.
- AC2.4: Given the same files as the current import, then the page says that they are already loaded as import N.
- AC2.5: Given an uploaded file, then messages and the import show its base name, whatever path or characters the browser sent. The name is never part of a path on disk.

### R3: Check a change by part numbers, without AI
- AC3.1: Given the sample data and no key, when I enter the replacement of `WB-4201` with `WB-4202` in `AS-1100`, then the result page shows the parts and documents of `expected/ECR-001.json`, and nothing is sent.
- AC3.2: Given the form, then I can enter up to 20 changes in one go, each with its kind, part, replacement and assembly. Rows that are completely empty are ignored.
- AC3.3: Given errors in the form or from the engine, then no result is made. The form is shown again with all my input, and each error names the row as I see it, also when I left rows empty or entered a change twice.
- AC3.4: Given a row without a part, a replace without a replacement, a replacement for another kind, or no filled row at all, then that is such an error.
- AC3.5: Given a result made from part numbers, when I choose "Edit these changes", then the start page opens with them filled in. The address contains no part number.

### R4: Give a written request
- AC4.1: Given a key, when I upload a file or paste text, then the checks of AC6.1 of feature 003 apply to either. Giving both or neither is an error. If a check fails, nothing is sent.
- AC4.2: Given no usable key, then the start page shows the message of AC6.3 of feature 003 in place of the request form, and says that entering part numbers works without a key. After I add the key to `.env` and reload, the form is there.
- AC4.3: Given the sample answers for ECR-001, ECR-002 and ECR-003, when I send each request, then the result page shows the changes, quotes, questions, parts and documents of the reading.
- AC4.4: Given a failure of AC6.4 to AC6.15 of feature 003, then the page shows its message, and the tokens and cost if known. It offers to prepare the same text again, which leads to a new page before sending.

### R5: Ask before each AI call, and send exactly what was shown
- AC5.1: Given a valid request text, then the page before sending shows the complete text, the notice of AC5.1 of feature 003 and the import that will be used. Nothing has been sent at that point.
- AC5.2: Given text with control or other invisible characters, then these are shown escaped, except line breaks and tabs, and the page says how many there are.
- AC5.3: Given that page, when I choose "Send", then the text that reaches the AI client is identical to the text that the server stored for that page. The form carries only a random reference, so changing the form cannot change what is sent.
- AC5.4: Given one page before sending, when "Send" is submitted several times, also at the same moment or from two tabs, then there is one call. Every submission leads to that job or its result.
- AC5.5: Given "Do not send", then the stored text is deleted and a later "Send" for it sends nothing.
- AC5.6: Given an AI call that is still running, when I send another one, then nothing is sent, the page says why, and I can send it later from the same page.
- AC5.7: Given that the current import changed after the page was shown, when I choose "Send", then nothing is sent. A new page before sending names the new import.
- AC5.8: Given a server that was restarted, or a reference that is unknown, then nothing is sent and the page says to start again.

### R6: Show the result
- AC6.1: Given any result, then the page shows, in this order: the draft notice, import N and source; the summary; the changes with reason, effectivity, stock and quotes; the open questions; the warnings; the points for the approver; the affected parts; the affected documents. Their contents are those of the assessment object of feature 004.
- AC6.2: Given an affected part, then its entry shows its number, revision, description, type, grade, state, path and change number. A document shows its ID, title, type, revision and parts.
- AC6.3: Given a reading without an impact, such as ECR-002, then the page says that it is incomplete and that the affected parts and documents are not known yet. It shows no count of them, not even zero.
- AC6.4: Given a result with no affected parts or documents, then the page says that none were found in import N, and does not say that the change has no effect.
- AC6.5: Given any result, including ECR-003, then AC4.2 of feature 004 (no word of approval outside quoted data) holds for the page too.

### R7: Stay usable with tens of thousands of parts
- AC7.1: Given a list with more than 100 entries, then it is shown in pages of 100, in the order of the assessment (by type, then ASCII). Each page states the total and which entries it shows, and has links to the first, previous, next and last page and to the start of each type with its count.
- AC7.2: Given any result, when I go through all pages of a list, then every entry of the assessment appears exactly once.
- AC7.3: Given a part number or document ID, when I use "Find in this result", then the page with that entry opens at the entry. If it is only a changed part, or is not in the result, the page says so. The address contains no part number.
- AC7.4: Given a document with more than 10 affected or changed parts, then its entry shows the first 10, the total, and a link to all of them, in pages of 100. For a point for the approver with more than 10, AC5.1 of feature 004 applies.
- AC7.5: Given the large data set of feature 002 and a change that affects at least 50,000 parts, on the owner's laptop, then the result is ready within 20 seconds of submitting, each result page is smaller than 1 MB and arrives within 2 seconds, and the start page answers within 2 seconds while the check runs.

### R8: Download the assessment
- AC8.1: Given any result, when I download it, then I get a UTF-8 Markdown file with the same bytes as the `assess` command gives for the same input and import.
- AC8.2: Given a download, then its name is `draft-assessment-import-<N>.md`, or `incomplete-draft-assessment-import-<N>.md` for a reading without an impact. The name contains no text from the data.

### R9: Improve the summary with AI, only on request
- AC9.1: Given a result with an impact and a key, when I ask for an AI paragraph, then the page before sending shows the exact facts and the notice of AC7.2 of feature 004. R5 applies in the same way.
- AC9.2: Given a paragraph that passes the checks of feature 004, then the result page shows it below the fixed summary, with the label of AC8.7 of feature 004, and the download contains it. Nothing else in the result changes.
- AC9.3: Given a refusal or any failure, then the result stays as it was and can be downloaded. After a failure, the page says why, and that the assessment is complete without the paragraph.
- AC9.4: Given no key, then the page says that the paragraph needs one and that the assessment is complete without it. Given no impact, or a result that already has a paragraph, it is not offered.

### R10: Cope with waiting, tabs and newer imports
- AC10.1: Given a job that takes longer than about a second, then a page says what is running and since when, checks again by itself every few seconds, has a link to check now, and moves to the outcome when it is there. For an AI call it says that this can take several minutes.
- AC10.2: Given that I close the tab during a job, then the job continues, and the start page lists it. The start page lists every running job and the kept results, newest first, with time, kind and import.
- AC10.3: Given two tabs, then imports and checks run one after the other, and each tab gets its own outcome. At most 5 can wait. The next one is refused with a message, and a form with part numbers keeps its input.
- AC10.4: Given a result made with import N, when a newer import becomes current, then the page still shows the same result, and says that it was made with import N and that import M is now in use. The download still works. An AI paragraph is no longer offered, and sending one that was already prepared sends nothing.
- AC10.5: Given more than 10 finished results, then the oldest is dropped. Its address then says that only the 10 newest are kept until the server stops. The result page says this too, and advises to download.
- AC10.6: Given a page that I reload, or open again with the Back button, then nothing is imported, checked or sent again.

### R11: Keep other websites out
A refused request changes nothing, sends nothing, and gets an answer without product data. It is refused before its body is read.
- AC11.1: Given a `Host` header that is missing, repeated or anything except `127.0.0.1:<port>` or `localhost:<port>`, then the request is refused with code 403. This stops a website whose name is made to point to this computer.
- AC11.2: Given a request that changes something, then it must be a POST with an `Origin` that equals `http://` plus its own `Host`. Without `Origin`, with `null`, or with another one, including another port, it is refused with code 403.
- AC11.3: Given a request of any kind with a `Sec-Fetch-Site` header other than `same-origin` or `none`, then it is refused with code 403.
- AC11.4: Given a GET request, then it never imports, checks, sends or deletes anything.
- AC11.5: Given any response, including errors and the download, then it has the headers under "Response headers", and no header that allows another origin.
- AC11.6: Given any page and the stylesheet, then they contain no script, inline style, form target or resource from another address. The API documentation pages of FastAPI are not available.

### R12: Handle uploads and text as untrusted
- AC12.1: Given an import upload of more than 151 MB in total, or any other form of more than 100 KB, with or without a truthful `Content-Length`, then it is refused with code 413 and the limit is named. No more than the limit is ever kept in memory or on disk.
- AC12.2: Given one file above 50 MB or its row limit within that total, then the errors of feature 001 are shown.
- AC12.3: Given a form with extra files or fields, repeated fields, wrong types, values over 1,000 characters in a change row, or broken multipart data, then it is refused with a clear error page.
- AC12.4: Given an import that finished, failed or was refused, then its uploaded files are gone from disk. Given a normal stop of the server, then its temporary folder is gone too, or named in a message if it could not be removed.
- AC12.5: Given HTML, a script, quotes or template syntax such as `{{ 7*7 }}` in a description, title, file name, part number, error, quote or request text, then every page shows it as literal text and gets no extra element or attribute. Invisible characters are escaped as in the rest of the tool.

### R13: Fail clearly
- AC13.1: Given an unknown address, a wrong method, an expired reference, a refused request or an unexpected failure, then the page has a fitting status code, says what happened and what to do next, and links to the start page. It shows no stack trace, file path of the code, key or raw answer.
- AC13.2: Given an unexpected failure in a job, then the job ends with such a page, later jobs still run, and the page says whether data may have been sent.
- AC13.3: Given a database that becomes unusable while the server runs, then the message of feature 001 is shown and the server keeps running.
- AC13.4: Given any run, including failures, then the log on standard error has only the kind of page, status code, duration, counts, import number, request ID, tokens and error type. It has no part number, file name, text, facts, reference, key, address query or exception message.

### R14: Accessible, and readable in a narrow window
- AC14.1: Given any page, then it has a language, a title of its own, one main heading, headings without skipped levels, and a link that skips to the main content. Every field has a visible label, and every table has header cells.
- AC14.2: Given a form with errors, then a summary at the top gets the focus and links to each wrong field, and each such field refers to its message.
- AC14.3: Given only a keyboard, then the whole path from import to download works in a logical order, and the focused element always has a visible outline.
- AC14.4: Given a window 320 pixels wide, or 200% zoom, then every page can be read and used without scrolling sideways, also with a 64-character part number, a 200-character word and a 50-step path.
- AC14.5: Given the colours in the stylesheet, then normal text has a contrast of at least 4.5:1, and outlines and field borders at least 3:1. No meaning depends on colour alone.
- AC14.6: Given all pages, then they share one stylesheet, header, system font and button style. Whether it looks clean and professional is the owner's judgement, from screenshots at the merge gate.

### R15: Test offline, and explain the use
- AC15.1: Given no key and no internet, when I run `pytest`, then all tests pass. A test that connects to anything except this computer fails.
- AC15.2: Given the demo script, when it is started without a key, then the real app runs with a new temporary database and hand-written sample answers for the three change requests and for the ECR-001 summary. Every page says that these are sample answers and that nothing is sent. Another text gives a clear error. The installed package does not contain the script.
- AC15.3: Given the demo script and a real browser, then the orchestrator can carry out the manual check in `tasks.md`, and records the result in the review records.
- AC15.4: Given `README.md`, then it explains the start and stop, the whole path with the sample data, the key, what is sent and when, that results are lost when the server stops, and that anyone who uses the same computer at that time can open the page.
- AC15.5: Given the changes made for this feature, then the existing commands behave as before.

**What the tests prove:** the page handles hand-written answers correctly. They say nothing about how well the real model reads.

## Response headers

| Header | Value |
|---|---|
| `Content-Security-Policy` | `default-src 'none'; style-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'` |
| `X-Content-Type-Options` | `nosniff` |
| `Referrer-Policy` | `same-origin`. Not `no-referrer`: browsers would then send `Origin: null` with our own forms. |
| `Cross-Origin-Resource-Policy`, `Cross-Origin-Opener-Policy` | `same-origin` |
| `Cache-Control` | `no-store`, except for the stylesheet |

## Security and data rules
- There is no login. The protection is the address `127.0.0.1` and R11. Another program or person on the same computer is not kept out.
- References to texts, jobs and results are random, with at least 128 bits, and are never derived from data.
- Texts, results and jobs are only in memory. Imported data is in the database, as before.
- The key is read by the existing function when it is needed. It is never shown, logged or put in a page.
- If the server is killed, uploaded files can stay in the temporary folder of the system. The README says so.
- Tests and the demo use synthetic data only.

## Assumptions
Not yet confirmed by the owner. None blocks the work. The first five matter most.
1. The computer is used by one person at a time. Another user who is logged in at the same time could open the page and use the key. A secret in the start address would stop this, and can be added later.
2. Results are lost when the server stops, also one that was paid for, and only the 10 newest are kept. The page advises to download.
3. An AI call that has started cannot be cancelled. Only one runs at a time.
4. After a newer import, old results stay visible with a notice, but nothing more is sent for them.
5. There are no scripts in the browser. So there is no live search, and waiting pages reload themselves every few seconds.
6. The command prints the address but does not open the browser.
7. The form shows 3 change rows. The other 17 are in a section that can be opened.
8. The page shows the first 100 import errors, as the command does.
9. The download names at most 10 parts for each document and refers to the `impact` command for the rest, as feature 004 decided. The page lists all of them.
10. A link to the app on another website is refused too; the analyst types the address or uses a bookmark.
11. Times are shown in UTC, and the pages are in English.
12. A current version of Edge, Chrome, Firefox or Safari is used.

## Technical approach
- **Dependencies:** `fastapi`, `uvicorn` (without extras), `jinja2` and `python-multipart`, pinned, plus for development only what FastAPI's test client needs. Look up the newest stable versions and their documentation; do not use memory. Templates and the stylesheet must be part of the installed package, because the README installs with `pip install .`.
- **Modules:** a package `src/change_impact/web/` with the app, the request checks, the jobs and stored state, the view data for lists, templates and one stylesheet. A function creates the app from the database path, the port, a function that finds the key, one that makes the AI client, and an optional banner text. Tests and the demo script use that function.
- **Request checks:** a plain ASGI middleware around everything. Order: host, `Sec-Fetch-Site`, method and origin, then the body limit, counted while the body arrives. A browser that is still sending shows no answer if the connection closes, so read and discard up to 300 MB in total before closing. It also adds the headers and turns unexpected exceptions into the error page, because the server would otherwise log them with their message.
- **Forms:** read them with limits on files, fields and part size, then validate with Pydantic. Replace FastAPI's JSON errors with the error page. After each successful POST, redirect with code 303.
- **Uploads:** copy each file to a generated name in a private temporary folder made for this server run. Let `import_files` and the functions below it accept display names as an optional argument; without it they behave as now. Cut a display name to its base name (both `/` and `\`) and 255 characters.
- **Request text:** split `read_request_file` so that its checks also accept bytes with a display name. For pasted text, turn the line ends that a browser sends (`\r\n`) into `\n` before the size check, and use "pasted text" as the source name. Adapt the word "file" in `describe_sending` where it would be wrong.
- **Changes:** drop empty rows, build `Change` objects, and keep a map from the engine's change numbers to the form rows, because the engine leaves out repeats.
- **Jobs:** one thread for imports and checks with a queue, and one for AI calls. Use daemon threads: Python waits at exit for the threads of a `ThreadPoolExecutor`, up to 6 minutes here. Wait about one second for the outcome before showing the working page. Reload that page with `<meta http-equiv="refresh">`.
- **Sending:** keep the text or facts with import number and state in one object, and change its state under a lock. The job reads the current import and compares its number, finds the key, and only then calls `read_request` or the function for the AI paragraph.
- **State:** keep the assessment object, not the `ImportData`, which is large. Create Markdown when it is downloaded. All state is in one process, so run one worker without reload.
- **Server:** open the listening socket first, so that a port in use is found early and `--port 0` can choose a free port for tests; pass the real port to the host check. On Windows, open it for exclusive use, so that another program cannot share the port. Turn off uvicorn's access log, proxy headers and server header.
- **Find:** a POST that redirects to the list page with an anchor based on the position, not the part number.
- **Tests:** on Windows, asyncio connects to itself on `127.0.0.1` when a loop starts, which the `no_network` fixture now refuses. Allow only the literal loopback addresses there, and keep refusing everything else, including name lookups. Test structure and escaping with an HTML parser. Test one whole path over real HTTP against the command in its own process.
- No change to the database schema, and none to the results of features 001 to 004.
