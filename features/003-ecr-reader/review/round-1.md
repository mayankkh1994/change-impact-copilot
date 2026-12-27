Verdict: CHANGES_REQUIRED

This is review round 1 of feature 003 at 6786c45. There is no BLOCKER. Two MAJOR findings need a fix, and there are five MINOR findings. I found no way to send text without agreement or to another host, no leak of the key or the request text, and no invented fact shown as proven.

## Criteria
| ID | Met? | Code | Test |
|---|---|---|---|
| AC1.1 to AC1.5 | Yes | request_reader.py, request_report.py | test_request_reader.py, test_request_report.py |
| AC2.1, AC2.2, AC2.4 | Yes | evidence.py, model_answer.py, request_report.py | test_evidence.py, test_model_answer.py, test_request_report.py |
| AC2.3 | Yes, with one untested branch (see MINOR) | evidence.py `find_with_part` | test_evidence.py |
| AC3.1 to AC3.7 | Yes | request_reader.py | test_request_reader.py |
| AC4.1 to AC4.4 | Yes | request_reader.py, request_report.py | test_request_reader.py, test_request_report.py |
| AC5.1 to AC5.3 | Yes | model_settings.py, cli.py | test_read_command.py; I also ran a real process with piped input |
| AC5.4, AC5.5 | Yes | anthropic_client.py | test_anthropic_client.py |
| AC6.1 to AC6.3 | Yes | request_file.py, cli.py, api_key.py | test_request_file.py, test_read_command.py |
| AC6.4, AC6.5, AC6.7, AC6.9 to AC6.15 | Yes | anthropic_client.py | test_anthropic_client.py |
| AC6.6, AC6.8 | Partly: the message is right but can arrive hours late (MAJOR 1) | anthropic_client.py | The test replaces `time.sleep`, so it cannot see this |
| AC6.16 | Yes, but the ID can belong to an earlier attempt (see MINOR) | anthropic_client.py `_read_request_id` | test_anthropic_client.py |
| AC6.17 | Yes | cli.py | test_read_command.py |
| AC7.1 to AC7.4 | Yes | request_reader.py, model_answer.py, anthropic_client.py | test_request_reader.py, test_model_answer.py, test_anthropic_client.py |
| AC7.5 | **No**, for some invisible characters (MAJOR 2) | problems.py `escape_text` | Tests cover only ESC, BEL and U+202E |
| AC8.1 to AC8.3 | Yes | request_reader.py, model_settings.py, request_file.py | test_request_reader.py, test_read_command.py |
| AC9.1 to AC9.4 | Yes | cli.py, api_key.py | test_read_command.py |
| AC10.1 to AC10.3 | Yes; the real live check was not run | conftest.py, live_check.py, README.md | test_anthropic_client.py, test_live_check.py |

## Findings

### [MAJOR] A rate limit or overload can make the command hang silently for hours
Where: src/change_impact/anthropic_client.py, `_connect` (`max_retries=MAX_RETRIES`). The cause is in the SDK's `_base_client.py`, lines 1022 to 1026 and 1662.
Problem: Before its one retry, SDK 2.25.0 sleeps for whatever `retry-after` the server sends. Its only cap is 4,294,967 seconds.
- With a stubbed transport, the sleep requested was:

| Reply | `retry-after` | Sleep requested |
|---|---|---|
| 429 | 3600 | 3600 s |
| 429 | 432000 | 432000 s (5 days) |
| 529 | 900 | 900 s |

- I also ran the real `main` with the real `time.sleep` and a 429 with `retry-after: 25`. It printed the notice, stayed silent for 25 seconds, and only then showed "The limit … was reached".
- The user should be told straight away to wait and try again, but sees nothing. The live check has the same problem for each of its calls.
- The tests hide this, because the `service` fixture replaces `time.sleep`.

Requirement: AC6.6, AC6.8, and "A call can therefore take about 6 minutes at most" in the technical approach.
Suggested fix: Limit the wait. For example, do not retry when `retry-after` is above a small limit, and show the error at once. Add a test that checks the requested sleep time.

### [MAJOR] Some invisible characters in quotes are shown without being escaped
Where: src/change_impact/problems.py, `escape_text`. It is used by `Quote.__str__` in evidence.py and by request_report.py.
Problem: The function relies on `str.isprintable()`, which is true for several characters that display as nothing or as a blank.
- Not escaped: U+3164, U+FFA0, U+115F, U+2800, U+034F, U+180B, U+17B4, U+FE0F and U+E0100 (variation selectors).
- Escaped correctly: U+200B, U+202E, U+00AD, U+FEFF and U+E0041.
- I ran a request with `WB-4201`, U+3164, `5`, and then the word "approved" encoded as eight variation selectors. The change quote was printed with all nine characters raw. The analyst cannot see that the quote contains hidden content.

The practical harm is low: these characters cannot control a terminal or fake a line, and the part number is shown separately. I rate it MAJOR because AC7.5 says "control or other invisible characters" and is demonstrably not met. The function comes from an earlier feature, but this criterion depends on it.
Requirement: AC7.5
Suggested fix: Also escape default-ignorable characters and blank-looking fillers, and add them to the AC7.5 test. Check that ordinary accented text and emoji stay readable.

### [MINOR] A connection lost after sending is reported as "could not be reached"
Where: src/change_impact/anthropic_client.py, `_explain`, `APIConnectionError`
Problem: `ReadError` (the connection drops while waiting for the answer), and a timeout followed by a failed retry, both give "Anthropic's service … could not be reached". In both cases the text may already have been sent and charged, but only the timeout message says so. The wording follows AC6.10, so this is a gap in the spec as well.
Requirement: AC6.10, and the intent of AC6.9
Suggested fix: Add "The text may have been sent and charged", unless the connection was never made.

### [MINOR] The request ID can belong to an earlier attempt
Where: src/change_impact/anthropic_client.py, `_read_request_id`
Problem: With a 500 reply (request ID "old") followed by a timeout, the timeout error shows "old". That ID belongs to the failed first attempt, so it would mislead a support request.
Requirement: AC6.16
Suggested fix: For a timeout or connection error, leave the ID out or label it as the earlier attempt's.

### [MINOR] An answer with two text blocks is accepted, and the second is ignored
Where: src/change_impact/anthropic_client.py, `read` (`.parsed_output`)
Problem: I sent a reply whose first text block was an empty answer and whose second was the full ECR-001 answer. It was accepted as a normal reply, with no sign that anything was dropped. `parsed_output` appears to use only the first block. I have no evidence that the real API sends this with a fixed answer format.
Requirement: R6, "Never show a partial result as if it were complete"
Suggested fix: Treat anything except exactly one text block as unusable.

### [MINOR] An unclear limit on a revision raises no question
Where: src/change_impact/request_reader.py, `_ask_about_changes` and `_to_engine`
Problem: For "Revise PK-6001 only in some products", with the assembly marked `unclear`, the impact is shown for every use of the part. The output prints "Assembly: unclear", but there is no question or warning about it. If the assembly is named, the engine refuses the change. So a vague limit gets less attention than a clear one. This follows the R3 table, where revise does not need an assembly, so it is a decision for the spec owner.
Requirement: R3 (gap in the spec), and "If something is missing or unclear, don't guess" in the request
Suggested fix: Ask about `affected_assembly` when a revision's assembly is `unclear`, or record the current behaviour as an assumption.

### [MINOR] No test covers a quote that cuts off the claimed part number
Where: tests/test_evidence.py and tests/test_model_answer.py, for `find_with_part` in evidence.py
Problem: In a copy of the project, I removed the check that the part number ends inside the quote. All 153 tests in the five related files still passed. The current code is correct, but a later change could accept part `WB-4201` with the quote "replace WB-42" unnoticed.
Requirement: AC2.3
Suggested fix: Add that case.

## What I ran
- **Tests:** the eight test files for this feature pass in my own run (128 + 51 + 33 = 212, all exit 0), and so does ruff. For the full suite of 542 tests, pip-audit and gitleaks I rely on `checks-1.txt`, which reports them all passing.
- **Changes to the tests' subject:** I made six deliberate code changes in scratch copies. Tests caught four: following redirects, not silencing the SDK log, ignoring the stop reason, and allowing a quote on a `not_stated` fact. The part-number change above was missed. The sixth, running the engine despite unknown parts, was also missed; from reading the code it would only add repeated questions, so I do not count it.
- **Hostile replies:** about 20 malformed, partial or unexpected API replies. Two gave an exception instead of a `ModelError`: JSON nested 200,000 levels deep, and a token count of 10^400. `cli.main` has a catch-all for exceptions, and only Anthropic's own server could send these, so I do not count them as findings.
- **Scope:** no change to `sample-data/expected/`, no weakened tests and no unrequested features. The WMI workaround in `__init__.py` is explained and tested.

## Not verified
- **Live check against the real API:** NOT RUN, by the owner's decision. It is not shown that the real model gives the expected results.
- **Real network behaviour:** proxies, TLS and real timeouts were not tested. The 180-second timeout looks like a limit for each network operation, not for the whole call, so a reply that trickles in could take longer than 6 minutes. I did not confirm this.
- **Interactive use:** Ctrl+C and the y/yes question were checked only through the tests' stand-in terminal, not in a real console.
- **Other systems:** I tested only on Windows with Python 3.13.7.

My test scripts are in C:\Users\palak\AppData\Local\Temp\claude\s\795535366045\scratchpad\review003r1 (`attack.py`, `reader.py`, `wait.py`, `inv.py`). I changed no project file and made no call to the real API.
