# Tasks: Draft assessment

Do not start until `status.md` records that the spec is approved and feature 003 is finished.

- [ ] T1: The assessment function builds the structured result from an impact or a reading, with facts and open questions, and marks a reading without an impact as incomplete (R1: AC1.2; R2: AC2.2, AC2.4, AC2.5; R11: AC11.1) - verify: `pytest tests/test_assessment.py`
- [ ] T2: The points for the approver follow the fixed rules, each tested with and without its cause (R3) - verify: `pytest tests/test_assessment.py`
- [ ] T3: One function turns any untrusted text into a safe code span, checked with a Markdown parser (R6: AC6.1, AC6.3 to AC6.5) - verify: `pytest tests/test_markdown_text.py`
- [ ] T4: The Markdown document has all sections, complete grouped lists, the draft notice and the end mark; hostile data cannot change its headings (R1: AC1.1 to AC1.5; R2: AC2.1 to AC2.5; R4; R5: AC5.1 to AC5.3, AC5.5; R6: AC6.2) - verify: `pytest tests/test_assessment_report.py`
- [ ] T5: The document is saved to a new file only, and a failed write loses nothing (R9: AC9.1 to AC9.3, AC9.5) - verify: `pytest tests/test_assessment_file.py`
- [ ] T6: The `assess` command works with part numbers, without a key or network, and gives the same bytes in two processes (R1: AC1.6, AC1.7; R9: AC9.1; R10: AC10.1 to AC10.3, AC10.6, AC10.7) - verify: `pytest tests/test_assess_command.py`
- [ ] T7: The `assess` command works with a written request, with the notice, question and failures of the `read` command, and finds a bad output path first (R1: AC1.2; R9: AC9.4; R10: AC10.4, AC10.5) - verify: `pytest tests/test_assess_command.py` with a fake client
- [ ] T8: The largest case is complete and fast enough (R5: AC5.4) - verify: `pytest tests/test_performance.py`
- [ ] T9: The AI wording is checked, and any broken rule discards all of it (R8: AC8.1 to AC8.6) - verify: `pytest tests/test_summary_wording.py`, with one accepted text and at least one refused text for each rule
- [ ] T10: The Anthropic client serves both kinds of call; the summary call sends only the facts, and `read` behaves as before (R7: AC7.3; R11: AC11.2, AC11.3) - verify: `pytest tests/test_anthropic_client.py tests/test_read_command.py`
- [ ] T11: `--ai-summary` shows the facts and the notice, asks, and adds the labelled paragraph; a refusal or failure still delivers the assessment (R7: AC7.1, AC7.2, AC7.4 to AC7.8; R8: AC8.7; R10: AC10.5, AC10.6) - verify: `pytest tests/test_assess_command.py`
- [ ] T12: The main `README.md` explains the command, saving, and the AI paragraph with its limits; the whole test suite passes without a key and network (R12) - verify: follow it with the ECR-001 part numbers, then run `pytest`

## Manual check, only when the owner agrees
Run `assess` with `--ai-summary` for the ECR-001 part numbers and the owner's key. It makes one call with synthetic data, for about $0.03. Record the date, the wording, whether it passed the checks, tokens and cost in the review records. If it was not run, report it at the merge gate as NOT RUN: until then, it is not shown that the real model writes useful wording that passes the checks.
