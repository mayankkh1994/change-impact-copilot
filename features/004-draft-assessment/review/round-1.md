Verdict: CHANGES_REQUIRED

This is review round 1 of feature 004. One MAJOR finding blocks the merge, and there are three MINOR ones. The document content, the escaping, the file saving and the unchanged `read`/`impact` behaviour held up against everything I tried.

## Criteria
| ID | Met? | Code | Test |
|---|---|---|---|
| AC1.1 to AC1.7 | Yes | assessment.py, assessment_report.py, cli.py | test_assessment.py, test_assessment_report.py, test_assess_command.py |
| AC2.1 to AC2.5 | Yes | assessment_report.py, request_reader.py | test_assessment_report.py, test_assessment.py |
| R3 text, AC3.1 to AC3.3 | Yes, except more than 10 unused part numbers (MINOR 2) | assessment.py `_find_points`, assessment_report.py `_FULL_LISTS` | test_assessment.py |
| AC4.1, AC4.2 | Yes | assessment_report.py | test_assessment_report.py |
| AC5.1 to AC5.5 | Yes | assessment_report.py | test_assessment_report.py, test_performance.py |
| AC6.1 to AC6.5 | Yes | markdown_text.py | test_markdown_text.py, test_assessment_report.py |
| AC7.1 to AC7.5, AC7.7, AC7.8 | Yes | cli.py, summary_writer.py, anthropic_client.py | test_assess_command.py, test_summary_writer.py, test_anthropic_client.py |
| AC7.6 | **No**, if the connection cannot be set up (MAJOR) | anthropic_client.py `_ask`, summary_writer.py | API errors and bad answers are tested, a failed setup is not |
| AC8.1 to AC8.4, AC8.6, AC8.7 | Yes | summary_wording.py, assessment_report.py | test_summary_wording.py, test_assessment_report.py |
| AC8.5 | Yes for the listed words; the list has gaps (MINOR 1) | summary_wording.py | test_summary_wording.py |
| AC9.1 to AC9.5 | Yes | assessment_file.py, cli.py | test_assessment_file.py, test_assess_command.py |
| AC10.1 to AC10.7 | Yes | cli.py | test_assess_command.py |
| AC11.1 to AC11.3 | Yes | assessment.py, summary_writer.py, cli.py | test_assessment.py, test_summary_writer.py, existing `read` and `impact` tests |
| AC12.1, AC12.2 | Yes; no live check was run | conftest.py, README.md | whole suite |

The last finding of feature 003 is fixed. Two connect timeouts now give "could not be reached", without the warning about being sent and charged. A read timeout still has that warning.

## Findings

### [MAJOR] With `--ai-summary`, a connection that cannot be set up loses the whole assessment
Where: src/change_impact/anthropic_client.py, `_ask` (its `except` clauses) and `_connect`; src/change_impact/summary_writer.py, `add_ai_summary`

Problem: `_ask` catches only `AnthropicError`, `ValueError`, `TypeError` and `AttributeError`. Creating the HTTP client can raise other errors. These reach the general handler in `main`, so the analyst gets one "Unexpected problem" line, no document and exit code 1.

I ran `assess --replace WB-4201 WB-4202 --in AS-1100 --ai-summary --yes` in a real process with a fake key and only dead local proxies:

| Environment | Result |
|---|---|
| `HTTPS_PROXY=socks5://127.0.0.1:9` | exit 1, no document, `Unexpected problem (ImportError)` (`socksio` is not installed) |
| `SSL_CERT_FILE` names a missing file | exit 1, no document, `Unexpected problem (FileNotFoundError)` |
| `SSL_CERT_FILE` names a file that is not a certificate | exit 1, no document, `Unexpected problem (SSLError)` |
| `HTTPS_PROXY=foo:bar:baz` | exit 1, no document, `Unexpected problem (InvalidURL)` |
| `HTTPS_PROXY=ftp://127.0.0.1:9` | exit 0, document written, but the warning wrongly says that the AI's answer "was cut off or malformed" |
| Dead HTTP proxy, for comparison | exit 0, document written, correct warning |

- **How likely:** the docstring of `_connect` says that proxies from the environment are supported because many companies need one, so these settings are realistic.
- **What limits it:** nothing is sent or charged, and running again without `--ai-summary` works. The message does not say so.
- **Also affected:** `read` gives the same unclear message with a missing `SSL_CERT_FILE`.

Requirement: AC7.6 (any failure of the call still delivers the assessment with exit code 0 and a warning), and AC6.10 of feature 003

Suggested fix: Turn any error while creating the client into a `ModelError` that says that the connection could not be set up, nothing was sent, and the proxy and certificate settings need a check. Add tests for a SOCKS proxy and a bad `SSL_CERT_FILE`.

### [MINOR] Plain words of approval and negation pass the wording check
Where: src/change_impact/summary_wording.py, `REFUSED_STEMS` and `REFUSED_WORDS`

Problem: This text passes `check_wording`: "The change was signed off and is good to go: [F1]. The check is free of problems and the goods passed, apart from [F2]. It wasnt found to touch [F3], [F4]." An approver would read that as an approval, and as a denial of affected parts. These also pass:
- **Approval and assurance:** cleared, granted, sanctioned, ratified, agreed, consent, "green light", "go ahead", "ready for use", passes, tested, harm, trustworthy
- **Negation and restriction:** wasnt, werent, didnt, wouldnt, havent (although isnt, doesnt, dont and wont are refused), absent, avoids, "free from", "other than", "aside from", "limited to", impossible, untouched, unrelated
- **Quantity:** billion, first, second, third, various, countless, plenty, handful

The spec accepts that the list cannot be complete, and the label and the fixed list above the paragraph still protect the reader. So this does not block the merge.

Requirement: AC8.5; the request ("never says that a change is approved, safe or risk-free")

Suggested fix: Add these words, and all contractions without an apostrophe. Phrases such as "signed off" and "good to go" need a check for word groups.

### [MINOR] More than 10 unused part numbers are listed nowhere
Where: src/change_impact/assessment_report.py, `_FULL_LISTS["unused_part_numbers"]`

Problem: I used a request that names 14 imported parts which no change covers. The document shows 10 and says "the request itself has them all". `SB-3001`, `SB-3002`, `WB-4201` and `WB-4202` appear nowhere in it, and `assess` does not print them either, although `read` lists all 14. R3 asks for the section that lists them all, but there is none. This point warns about overlooked changes, and the approver may not have the request.

Requirement: R3 (first 10, total, and the section with the full list)

Suggested fix: Show all of them, or add a full list in section 2. If the current text is intended, change the spec.

### [MINOR] A document redirected from standard output is not UTF-8 on Windows and can change descriptions
Where: src/change_impact/cli.py, `main` (`reconfigure(errors="backslashreplace")`) and `_write_output`

Problem: I imported a part described as "Sensor 125°C 10µF 4Ω" and ran `assess --revise FG-1001 > r.md` in Git Bash. The file has Windows line ends and Windows-1252 bytes for "°" and "µ". The "Ω" became the literal text `\u03a9`, with no warning. A Markdown editor that expects UTF-8 shows it wrongly. With `--output`, the same document is correct. The fallback after a failed write (AC9.5) uses the same path. The other commands have always worked like this, but here the output is a document to keep.

Requirement: AC6.5 (descriptions in full); AC9.1 promises UTF-8 only for `--output`

Suggested fix: Write the assessment as UTF-8 when standard output is not a terminal, or say in the README to use `--output` instead of `>`.

## What I ran
- **Tests:** 1,029 tests pass in three groups that all exited with 0. The large assessment test also passes when run alone (73,040 affected parts and 73,041 documents). ruff check and format pass.
- **Hostile data:** about 510 random products and 900 readings had Markdown, HTML, links, backticks, line breaks, fake headings and end marks, invisible characters and part numbers such as `www.example.com/x`. A CommonMark parser with link detection found the same six main headings each time and nothing except lists, bold text and code spans. In the products, each changed part, affected part and affected document had exactly one entry in its own list.
- **AI call:** I ran the whole command through the real SDK with a stubbed transport, for 27 replies and failures such as refusals, cut-off or malformed answers, extra fields, HTTP errors and timeouts. All delivered the document with exit code 0. The request contained only the instructions, the answer format, the settings and the facts shown in the notice. Apart from the paragraph and its label, the document was identical to the one without AI.
- **Questions:** refusing the second question, or giving no reply to it, still delivered the document that was paid for.
- **Files:** I tried 31 output paths, including reserved names, data streams, trailing dots and spaces, other letter case, and missing folders. No existing file was changed and no incomplete file was left.
- **Test strength:** I made 20 effective code changes in scratch copies. The tests caught all 20, and an unchanged copy passed.
- **Scope:** no change to `sample-data/expected/`, no weakened tests, no new runtime dependency and no unrequested features.

**Reading it as the analyst and the approver:** the document is clear. The summary comes first, each path explains why a part is affected, and the ECR-002 draft clearly says that it is incomplete and shows no count of affected items.

## Not verified
- **Live check against the real API:** NOT RUN, by the owner's decision. It is not shown that the real model writes useful wording that passes the checks.
- **Taken from `checks-1.txt`, not run by me:** the other four performance tests, `test_killed_import.py`, pip-audit and gitleaks. All are reported as passing.
- **Ctrl+C and the question:** checked only with stand-ins for the terminal, not with real key presses.
- **Full disk and files that appear during the run:** checked only through the project's own tests.
- **Other systems:** tested only on Windows.

My scripts are in C:\Users\palak\AppData\Local\Temp\claude\s\795535366045\scratchpad\review004r1 (`gen.py`, `fuzz.py`, `word.py`, `save.py`, `sdk.py`, `unused.py`, `mut.py`). I changed no project file and made no call to the real API.
