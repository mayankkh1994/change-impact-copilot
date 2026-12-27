Verdict: PASS

This is review round 2 of feature 004. All four findings of round 1 are fixed; I checked each one by running it. There is no BLOCKER or MAJOR finding. There are three MINOR findings. MINOR 1 was introduced by the round 2 fix and is worth correcting before the merge, because it is small and affects `read` too.

## Round 1 findings
| Finding | Fixed? | What I tried |
|---|---|---|
| MAJOR: a connection that cannot be set up loses the assessment | Yes | 31 proxy, certificate and SDK settings in real processes, for `assess --ai-summary` and `read`. `assess` always gave exit code 0, a warning and the same document as without AI. `read` always gave exit code 1 and a clear message. No proxy password, key or stack trace was shown. |
| MINOR: words of approval and negation pass | Yes | The groups I retried, such as "go-ahead" and "signed, off", are refused; the project's tests cover the rest of the round 1 list. 12 ordinary paragraphs that I wrote all passed, so the longer list does not make the feature useless. |
| MINOR: unused part numbers are not all listed | Yes | With 12 unused parts, section 2 lists all 12. Section 4 names 10 and points to section 2. |
| MINOR: redirected output is not UTF-8 | Yes | In Git Bash, `>` and a pipe give exactly the bytes of `--output`, including °, µ, Ω and a Chinese character. PowerShell 5.1 still changes them itself (MINOR 3). |

## Criteria
| ID | Met? | Code | Test |
|---|---|---|---|
| AC1.1 to AC1.7 | Yes | assessment.py, assessment_report.py, cli.py | test_assessment.py, test_assessment_report.py, test_assess_command.py |
| AC2.1 to AC2.6 | Yes | assessment_report.py, request_reader.py | test_assessment_report.py, test_assessment.py |
| AC3.1 to AC3.3 | Yes | assessment.py `_find_points` | test_assessment.py |
| AC4.1, AC4.2 | Yes | assessment_report.py | test_assessment_report.py |
| AC5.1 to AC5.5 | Yes | assessment_report.py | test_assessment_report.py, test_performance.py |
| AC6.1 to AC6.5 | Yes | markdown_text.py | test_markdown_text.py, test_assessment_report.py |
| AC7.1 to AC7.8 | Yes | cli.py, summary_writer.py, anthropic_client.py | test_assess_command.py, test_summary_writer.py, test_anthropic_client.py |
| AC8.1 to AC8.7 | Yes | summary_wording.py, assessment_report.py | test_summary_wording.py, test_assessment_report.py |
| AC9.1 to AC9.5 | Yes | assessment_file.py, cli.py | test_assessment_file.py, test_assess_command.py |
| AC10.1 to AC10.7 | Yes | cli.py | test_assess_command.py |
| AC11.1, AC11.2 | Yes | assessment.py, summary_writer.py | test_assessment.py, test_summary_writer.py |
| AC11.3 | Yes, except one certificate setting (MINOR 1) | anthropic_client.py, cli.py | `read` and `impact` tests; this setting has no test |
| AC12.1, AC12.2 | Yes; no live check was run | conftest.py, README.md | whole suite |
| 003: AC6.9 | Yes | anthropic_client.py `_explain` | test_anthropic_client.py |
| 003: AC6.10, AC6.19 | Yes, except a malformed proxy host name (MINOR 2) | anthropic_client.py `_open_http_client`, `_explain` | test_anthropic_client.py; this case has no test |

## Findings

### [MINOR] A working `SSL_CERT_DIR` with several folders is now refused
Where: src/change_impact/anthropic_client.py:298, `_check_certificate_folder`

Problem: `SSL_CERT_DIR` can name several folders, and OpenSSL skips one that does not exist. The new check calls `os.listdir` on each folder, so one missing folder raises an error and the call is refused.

I tested this with a local certificate and an in-memory TLS handshake, using the same function that the HTTP library uses:

| `SSL_CERT_DIR` | TLS handshake | Tool |
|---|---|---|
| good folder | works | accepted |
| good folder; missing folder | works | refused, "could not be set up" |
| missing folder; good folder | works | refused, "could not be set up" |

- **Effect:** `read`, `assess --request` and `--ai-summary` cannot be used with this setting, although they worked before this round.
- **Why only MINOR:** the setting is uncommon, mainly on Linux. Nothing is sent, and the message names `SSL_CERT_DIR`. `assess` from part numbers still works.

Requirement: AC11.3; AC6.19 of feature 003

Suggested fix: Skip folders that cannot be listed, and refuse only if no folder has a certificate. Add a test with one good and one missing folder. Also test a bad `SSL_CERT_DIR` together with a good `SSL_CERT_FILE`: when I removed that exception from the code, no test failed.

### [MINOR] A typing error in the proxy host name gives a false warning about being sent and charged
Where: src/change_impact/anthropic_client.py, `_NOT_CONNECTED` and `_Exchange.attempt`

Problem: With `HTTPS_PROXY=http://proxy..invalid:8080` (two dots), the message says that the connection "was lost" and that the text "may have been sent and charged". The same happens with a leading dot or a very long host name. No connection was made, because the name cannot be looked up. The underlying error is not in `_NOT_CONNECTED`; I expect it is a `UnicodeError`, but did not trace it. The message also does not name the proxy setting. The assessment is still delivered.

Requirement: AC6.10 and AC6.19 of feature 003

Suggested fix: Treat this error as "not connected", or check the proxy host name during setup.

### [MINOR] In Windows PowerShell 5.1, `>` still garbles special characters, and the README does not say so
Where: README.md:117

Problem: The README gives its Windows steps for PowerShell. There, `assess ... > file.md` turned `125°C 10µF 4Ω` into `125┬░C 10┬╡F 4╬⌐`, saved as UTF-16. The tool writes correct UTF-8; PowerShell 5.1 decodes and re-encodes it. The tool cannot prevent this, and it is not new, but the README only says that the document "is printed".

Requirement: AC12.2 (explain saving); AC6.5

Suggested fix: Say in the README to use `--output` and not `>`.

## What I ran
- **Tests:** 1,117 tests pass in three groups, all with exit code 0. The large assessment test and `test_killed_import.py` also pass. ruff check and format pass.
- **Hostile data:** 481 random products and 900 readings with Markdown, HTML, links, backticks, fake headings and invisible characters gave no error. Headings, list entries and code spans were right each time.
- **AI call:** I ran the whole command through the real SDK with a stubbed transport for 30 replies, failures and answers to the question. Every failure of the summary call still gave the full document and exit code 0. The message to the model held only the facts shown in the notice, and the request had no tools.
- **Redirected output and errors:** I also tried a closed output and an existing file. Both gave exit code 1 with a clear message.
- **Test strength:** I made 12 changes to the code of this round. The tests caught 10. The two they missed are the `SSL_CERT_FILE` exception (MINOR 1) and the terminal check in `_write_document`, so no test shows that output to a terminal keeps its encoding.
- **Scope:** no change to `sample-data/expected/`, no weakened test that I found, no new runtime dependency and no unrequested feature.

## Not verified
- **Live check against the real API:** NOT RUN, by the owner's decision. It is not shown that the real model writes useful wording that passes the checks.
- **Taken from `checks-2.txt`, not run by me:** the other four performance tests, pip-audit and gitleaks. All are reported as passing.
- **MINOR 1 on Linux or macOS:** I confirmed it on Windows only. The code is the same on every system.
- **Ctrl+C, a full disk and a file that appears during the run:** checked only through the project's own tests.
- **Output to a real terminal window:** not checked.

My scripts are in C:\Users\palak\AppData\Local\Temp\claude\s\795535366045\scratchpad\review004r2 (`env.py`, `cert.py`, `prox.py`, `words.py`, `un.py`, `mut.py`). I changed no file in the copy and made no call to the real API.
