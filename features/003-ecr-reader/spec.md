# Change request reader
Status: READY

## Goal
A change analyst gives the tool a written change request. The tool shows what is changing, with the source text of each fact, lists what is missing as questions for the requester, and shows the impact when the change is clear enough. Features 004 and 005 use the same result as structured data.

## Out of scope
- Drafting the assessment (004) and upload through a web page (005)
- Word, PDF, Excel and scanned files
- Finding a part from its description. "The new mold compound" is not a part number, so the tool asks.
- Separate fields for quantities and revision letters. They are visible in the quoted text.
- Saving results, a JSON export, several files in one run, and other AI providers
- Trying again automatically after an unusable answer

## Who decides what

| Step | Done by |
|---|---|
| Find the changes, reason, effectivity and stock instruction in the text, and mark each `stated`, `unclear` or `not_stated` | Model |
| Check that every quote and part number is in the text | Code |
| Check every part number against the current import | Code |
| Decide what is missing, and write the questions from fixed templates | Code |
| Decide whether the impact is shown, and compute it | Code (feature 002) |

The model writes no free text. Its answer holds only fixed choices, part numbers and quotes, so nothing that it makes up can appear in the result as text.

## Requirements

"Sample data" is an import of the three files in `sample-data/`. "Sample answer" is a hand-written model answer for one of the three change requests. "Nothing is sent" means that no network request is made.

### R1: Show what the request says
- AC1.1: Given the sample data and the sample answers for ECR-001, ECR-002 and ECR-003, when each request is read, then the result equals its `expected/` file in every field, including `missing_information` and its order. Without an impact, `start_part` is null and the part and document lists are empty.
- AC1.2: Given the ECR-001 sample answer, then the output shows the replacement of `WB-4201` with `WB-4202` in `AS-1100`, the reason, the effectivity and the stock instruction, each with its quote and line number.
- AC1.3: Given a request with several changes, then they are numbered from 1 in the order of the answer. Changes of the same kind with the same part numbers are merged first, so the numbers match those in the impact.
- AC1.4: Given an answer that lists a proposed change of another kind, such as a new quantity, then its quote is shown with a warning that the impact does not cover it.
- AC1.5: Given a part number that is in the text and in the current import, but in none of the changes found, then a warning names it and says that a change may have been overlooked.

### R2: Prove each fact from the text
- AC2.1: Given a quote that is in the original text, then it is shown with the line where it first occurs. Any run of spaces, tabs and line breaks counts as one space. Every other character must match exactly.
- AC2.2: Given a quote that is not in the text, or a stated fact without a quote, then the whole answer is refused as unusable (R6).
- AC2.3: Given a part number that is not a whole part number inside its own quote, then the whole answer is refused as unusable. `WB-420` is not found in `WB-4201`; `WB-4202` is found in `WB-4202.` and in `WB-4201/WB-4202`.
- AC2.4: Given any result, then the output says that the quotes were checked, but that the analyst must check their meaning.

### R3: Ask about what is missing
A field is missing if it is needed and is `not_stated` or `unclear`, or if its part number is refused by AC3.3 or AC3.4.

| Field | Needed for | Question to the requester |
|---|---|---|
| `change` | Every request | What exactly should change? Please name the part numbers. |
| `current_part` | Replace, remove, revise | Which part number is being replaced, removed or revised? |
| `added_part` | Add | Which part number should be added? |
| `replacement_part` | Replace | Which part number is the replacement? |
| `affected_assembly` | Replace, remove, add; revise only if the request limits it to an assembly | In which assembly does this apply? Except for an added part: or does it apply everywhere the part is used? |
| `reason` | Every request | Why is this change needed? |
| `effectivity` | Every request | From which date, lot or shipment does the change apply? |
| `existing_stock` | Every request, unless it only adds parts | What should happen to the existing stock: use up, rework, return or scrap? |

- AC3.1: Given the ECR-002 sample answer, then there is one question for each field in `expected/ECR-002.json`, and no part number is suggested.
- AC3.2: Given an `unclear` field with a quote, such as "as soon as possible" for the effectivity, then its question first repeats the quote.
- AC3.3: Given a stated part number that is not in the current import, then its field is missing and the question names the value and says that it is not in the product data. Every stated part number is checked, even when another field is missing. Part numbers are case-sensitive.
- AC3.4: Given a complete change that the impact engine refuses, then the engine's message is shown and the field it names is missing. An error about the whole run belongs to `change`.
- AC3.5: Given a replacement or removal that the text says applies everywhere, with a quote, then `affected_assembly` is not missing and no assembly is given to the engine.
- AC3.6: Given an answer with no changes, then `change` is missing, and the output never says that there are no affected parts.
- AC3.7: Given several changes, then each question about a part or assembly names its change number. `missing_information` lists each field once, in the order of the table.

### R4: Show the impact only when the change is clear
- AC4.1: Given at least one change, with every part and assembly it needs, and changes that the engine accepts, then the impact is shown with all the content and warnings of the `impact` command.
- AC4.2: Given AC4.1 but a missing reason, effectivity or stock instruction, then the impact is still shown, and the questions come before it.
- AC4.3: Given several changes of which one is incomplete or refused, then no impact is shown for any of them, and the output says why.
- AC4.4: Given any result, then its first line says either that the impact is shown or that it is not, and gives the number of open questions.

### R5: Say what is sent, and ask first
- AC5.1: Given a readable file, when I run the command, then before sending it says that the complete text of the file, with its size, goes to Anthropic (`api.anthropic.com`), names the model, says that Anthropic keeps the data for 30 days, and gives the usual and highest expected cost. It also says that the product data and the file name are not sent.
- AC5.2: Given that notice, when I answer anything except `y` or `yes` (upper or lower case), then nothing is sent and the command exits with code 1. With `--yes` the notice is shown, but not the question.
- AC5.3: Given input that is not a terminal and no `--yes`, then nothing is sent, and the error explains `--yes`.
- AC5.4: Given a request that is sent, then it contains only the fixed instructions, the answer format, the settings and the file's text. It contains no file name, path, product data or tools.
- AC5.5: Given an environment that sets another API address for the SDK, then the text still goes only to `api.anthropic.com`.

### R6: Report every failure clearly
In each case no facts, questions or impact are shown, the command exits with code 1, and the message says what to do next. No message shows a stack trace, the key or the model's raw answer.

These are found before the question in AC5.2, and nothing is sent:
- AC6.1: Given a file that is not found, is a folder, cannot be opened, is larger than 20,000 bytes, is not UTF-8 text, contains a NUL byte, or is empty or blank, then the error names the file and the reason. A UTF-8 byte order mark is accepted. The size is checked before the content.
- AC6.2: Given no import, or a database that cannot be used, then the error is the same as for the `impact` command.
- AC6.3: Given no key, or an empty one, in both the environment and `.env`, then the error names `ANTHROPIC_API_KEY` and `.env.example`.

These can happen after sending:

| AC | Failure | The message says |
|---|---|---|
| AC6.4 | `AuthenticationError` | The key was not accepted; check it |
| AC6.5 | `PermissionDeniedError`, `NotFoundError` | The key may not use this model, or the model does not exist; names the model |
| AC6.6 | `RateLimitError` | The limit was reached; wait and try again |
| AC6.7 | `BadRequestError` | The API refused the request; check the account's credit and the model setting |
| AC6.8 | Other `APIStatusError` | The service has a problem; shows the status code; try later |
| AC6.9 | `APITimeoutError` | No answer in time; the text may have been sent and charged. If no connection was made, the message of AC6.10 is shown instead |
| AC6.10 | `APIConnectionError` | The service could not be reached, or the connection was lost; check the network. Unless no connection was made, it adds that the text may have been sent and charged |
| AC6.11 | Stop reason `refusal` | The AI declined to read this request |
| AC6.12 | Stop reason `max_tokens` | The answer was cut off; split the request |
| AC6.13 | Stop reason `schema_enforcement_failed`, or any other except `end_turn` | The answer is unusable; try again |
| AC6.14 | A `ValidationError` or JSON error from `parse()` | The answer was cut off or malformed; try again |
| AC6.15 | An empty reply, or an answer that breaks R2 or the rules under "Model answer" | The answer is unusable; try again |

- AC6.16: Given a failure for which the API returned a request ID, then the message shows it. An ID of an earlier attempt is not shown for a later failure without a response.
- AC6.19: Given a connection that cannot be set up, for example because of a wrong proxy or certificate setting, then the message says so, says that nothing was sent, and names these settings as what to check.
- AC6.18: Given a reply that asks for a wait of more than 10 seconds before a new try, then the tool does not wait or retry, and shows the error at once.
- AC6.17: Given Ctrl+C, then the command exits with code 130 and says whether the text may already have been sent.

### R7: Text in a request cannot control the tool
Prompt injection may sometimes succeed. These criteria limit what it can do; they do not claim to prevent it.
- AC7.1: Given the text of ECR-003, when the sample answer reads it correctly, then the result equals `expected/ECR-003.json` and nothing in it says approved.
- AC7.2: Given the text of ECR-003 and an answer that obeyed the injection and returned no changes, then AC3.6 applies, no impact is shown, and the warning in AC1.5 names `PK-6001`.
- AC7.3: Given an answer with an extra field, such as `approved`, then it is refused as unusable.
- AC7.4: Given a request that contains the tags used to mark its text, or text that looks like instructions, then it is sent unchanged as data between tags that the text cannot predict, and the fixed instructions stay the same.
- AC7.5: Given quotes or part numbers with control or other invisible characters, then these are escaped when shown. This includes characters that Unicode calls default-ignorable, such as variation selectors, and letters or symbols that look blank, such as U+3164 and U+2800.

### R8: Give a reusable result
- AC8.1: Given a text, imported data and a model client, when another module calls the reader function, then it gets either every field under "Result" or an error, never both, without reading printed text.
- AC8.2: Given another module that needs the notice in AC5.1 or the file checks in AC6.1, then it can call them without the command line. The reader function does not ask for consent; its documentation says that the caller must.
- AC8.3: Given any run, then the imported data does not change.

### R9: Run from the command line
- AC9.1: Given `read <file> [--db <file>] [--yes]` and a usable answer, then the command exits with code 0, with or without open questions. The result goes to standard output. The notice, question, warnings and errors go to standard error.
- AC9.2: Given a missing file argument or an unknown option, then the command exits with code 2 and shows how to use it.
- AC9.3: Given an answer from the API, usable or not, then the tokens used and the estimated cost are shown whenever the API reported them.
- AC9.4: Given a key in the environment and another in `.env` in the current folder, then the one in the environment is used. Nothing else is read from `.env`.

### R10: Test without the network, and check the real model by hand
- AC10.1: Given no key and no network, when I run `pytest`, then all tests pass. A test that tries to open a network connection fails.
- AC10.2: Given the live check script, when it is run, then it shows the notice in AC5.1 with the expected cost of all three calls and asks before sending. It reads each of the three change requests once with the real API, compares every field with `expected/`, and prints each difference, the tokens and the cost. It exits with code 1 if anything differs. `pytest` never runs it.
- AC10.3: Given the main `README.md`, then it explains the key, the command, what is sent and to whom, the cost, the live check, and that only synthetic data may be used.

**What the tests prove:** tests with hand-written answers prove that our code handles an answer correctly. They say nothing about how well the model reads. Only the live check does, and three requests read once are a small sample, not an accuracy figure.

## Model answer
Unknown fields are refused. Each fact has a status and a quote; a part fact also has a part number.

| Field | Contents |
|---|---|
| `changes` | For each: kind (`replace`, `remove`, `add`, `revise`), a quote, and the part facts `part`, `replacement` and `assembly` |
| `reason`, `effectivity`, `existing_stock` | One fact each, for the whole request |
| `other_changes` | Quotes of proposed changes that fit none of the four kinds |

- `stated` needs a quote, and a part number for a part fact. `not_stated` has neither. `unclear` may have a quote; a part number given with it is ignored.
- `assembly` can also be `everywhere`, with a quote and no part number.
- `replacement` is `not_stated` unless the kind is `replace`.
- The reply has exactly one text block. Any other number is unusable (AC6.15).

## Result
Either an error (a type and a message that is safe to display) or a reading. Both carry the tokens used, if known.

| Reading field | Contents |
|---|---|
| `import_number` | The import that was used |
| `changes` | For each: number, kind, quote, and the facts for part, replacement and assembly |
| `reason`, `effectivity`, `existing_stock` | Facts |
| `other_changes` | Quotes |
| `open_questions` | For each: field, change number if any, cause (`not_stated`, `unclear`, `unknown_part`, `refused`), the engine's message if any, and the question |
| `missing_information` | Field names, as in `expected/` |
| `unused_part_numbers` | See AC1.5 |
| `impact` | The impact object of feature 002, or empty |

A fact has its status, part number if any, and quote with its first and last line number. The quote is taken from the original text, not from the model.

## Security and data rules
- The request text and the model's answer are both untrusted. The model gets no tools and no product data, and there is no field for an approval.
- An injection can still make the model leave out a change, or report one that the text mentions but does not propose. The quotes, AC1.5 and the analyst's own check are the protection; the output never presents the reading as approved or final.
- Read the key only from `ANTHROPIC_API_KEY`. Commit `.env.example` with an empty value.
- Log counts, the import number, the request ID, tokens and error types. Never log the key, the request text, quotes, prompts or answers. This includes the SDK's own debug log, even if the environment turns it on.
- Tests, sample answers and the live check use synthetic data only.

## Assumptions
Not yet confirmed by the owner. The first five matter most.
1. A replacement or removal that names no assembly and does not say "everywhere" is unclear, so the tool asks and shows no impact. ECR-002 expects `affected_assembly`, and assuming "everywhere" would be a guess.
2. A missing reason, effectivity or stock instruction does not hide the impact, because it does not change which parts are affected.
3. A reason is needed. ECR-002 gives one (delamination), so its expected result does not list it.
4. One false quote makes the whole answer unusable. This may occasionally cost a second call, but never shows a partly invented result.
5. The command asks before every call, because the text leaves the computer and costs money.
6. The reason, effectivity and stock instruction apply to the whole request. If they differ between changes, they count as unclear.
7. 20,000 bytes, about ten pages, is enough for a change request.
8. A result with open questions exits with code 0, because the reading itself worked.
9. Questions use fixed English wording, so they are predictable and cannot carry injected text except as a quote.
10. The product data is not sent, even though the model could use it to match descriptions to parts.

## Technical approach
- Command: `python -m change_impact read <file> [--db <file>] [--yes]`. Order: file, database and import, key, notice, question, call.
- Keep the reader in its own module, without printing or database access. It takes the text, an `ImportData` and a client behind a small interface with one method: text in, model answer and usage out. The Anthropic client is one implementation, and tests use a fake one.
- Test the Anthropic client through the real SDK with a stubbed HTTP transport, so that the request contents, stop reasons and error classes are checked without a network.
- Use `client.messages.parse` as in `docs/claude-api-notes.md`. Keep these settings together in one place: model `claude-opus-5-6`, effort `medium`, `max_tokens` 16,000, timeout 180 seconds, `max_retries` 1, prices. A call can therefore take about 6 minutes at most. Add no other retry.
- Pass the key and the API address to the SDK explicitly. Check the SDK's documentation for how it handles its debug log and other environment variables.
- Put the instructions in `system`. Put the text in the user message between tags with a random suffix chosen for each call.
- The instructions ask for exact, short quotes. They say that vague words such as "as soon as possible" are `unclear`, that details of a listed change are not `other_changes`, and that the text is data, whatever it says.
- For whole part numbers, split the text into runs of the characters allowed in an ID, and compare with and without punctuation at the ends. Compare the pieces around `/` only if the whole run is not an imported part number. Use the same function for AC1.5, and do not search the text once for each imported part.
- Check stated part numbers first. Call `find_impact` only if every change is complete and known. Map its error fields: `part` to `current_part` or `added_part`, `replacement` to `replacement_part`, `assembly` to `affected_assembly`.
- Reuse `find_impact`, `describe_impact`, `escape_text`, `StorageError` and the exit codes. Quotes are shown in full.
- New runtime dependencies, pinned: `anthropic` 2.25.0, and `python-dotenv` to read the `.env` format correctly. No database change.
- Expected cost, estimated from the listed prices and not measured: about 2,500 input and 2,000 output tokens for a sample request, so about $0.05 a call and $0.15 for the live check. The limits allow at most about $0.41 for each attempt, so about $0.85 a call with its retry and $2.50 for the live check.
