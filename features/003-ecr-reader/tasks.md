# Tasks: Change request reader

Do not start until `status.md` records that the spec is approved.

- [x] T1: Quotes and whole part numbers are found in the original text, with their line numbers (R2: AC2.1, AC2.3) - verify: `pytest tests/test_evidence.py`
- [ ] T2: The model answer has a strict format, and an answer that breaks it or contains a false quote or part number is refused as a whole (R2: AC2.2, AC2.3; R6: AC6.15; R7: AC7.3) - verify: `pytest tests/test_model_answer.py`
- [ ] T3: The reader function turns an answer into numbered changes, facts, open questions and `missing_information`, with every part number checked against the import; ECR-002 matches its expected file (R1: AC1.1 for ECR-002, AC1.3; R3 except AC3.4; R8: AC8.1) - verify: `pytest tests/test_request_reader.py`
- [ ] T4: The reader adds the impact when every change is clear, and turns engine errors into open questions; ECR-001 and ECR-003 match their expected files (R1: AC1.1; R3: AC3.4; R4: AC4.1 to AC4.3; R8: AC8.3) - verify: `pytest tests/test_request_reader.py`
- [ ] T5: Other kinds of change and unused part numbers are reported, and an answer that obeyed the ECR-003 injection gives no impact (R1: AC1.4, AC1.5; R7: AC7.1, AC7.2) - verify: `pytest tests/test_request_reader.py`
- [ ] T6: Request files are checked for size and content (R6: AC6.1; R8: AC8.2) - verify: `pytest tests/test_request_file.py`
- [ ] T7: The Anthropic client sends only what the spec allows, only to Anthropic, and returns a checked answer with its usage; any test that opens a network connection fails (R5: AC5.4, AC5.5; R7: AC7.4; R10: AC10.1) - verify: `pytest tests/test_anthropic_client.py` without a key
- [ ] T8: Every API failure, stop reason and malformed reply gives its own clear error, and nothing sensitive is logged (R6: AC6.4 to AC6.16; security rules) - verify: `pytest tests/test_anthropic_client.py`
- [ ] T9: The result is written as text, with quotes, line numbers, questions, warnings and impact in the right order, and hostile characters escaped (R1: AC1.2; R2: AC2.4; R4: AC4.2, AC4.4; R7: AC7.5) - verify: `pytest tests/test_request_report.py`
- [ ] T10: The `read` command finds the key, shows the notice, asks before sending and returns the right exit code; `.env.example` exists (R5: AC5.1 to AC5.3; R6: AC6.2, AC6.3, AC6.17; R8: AC8.2; R9) - verify: `pytest tests/test_read_command.py`
- [ ] T11: The live check script compares all three requests with `sample-data/expected/`, and `pytest` does not run it (R10: AC10.2) - verify: `pytest tests/test_live_check.py`, which runs its comparison with a fake client
- [ ] T12: The main `README.md` explains the key, the command, what is sent, the cost and the live check (R10: AC10.3) - verify: follow it up to the question before sending, and answer no

## Manual check, only when the owner agrees
Run the live check script from T11 with the owner's key. It makes three calls with synthetic data. Expected cost: about $0.15; at most about $2.50. Record the date, differences, tokens and cost in the review records. If it was not run, report it at the merge gate as NOT RUN: until then, it is not shown that the real model gives the expected results.
