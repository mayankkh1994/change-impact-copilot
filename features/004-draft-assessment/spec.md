# Draft assessment
Status: READY

## Goal
A change analyst gets a written impact assessment as Markdown, to edit and send to the approver. Code writes it from the results of features 002 and 003, so it is complete, repeatable and needs no AI. On request, an AI adds a more readable paragraph to the summary, which code checks. Feature 005 shows the same assessment from structured data.

## Out of scope
- Reading a change request without a key. Feature 003 needs the AI for that; without a key, the analyst enters the part numbers.
- Judging risk, cost or urgency, recommending a decision, and approval
- Options to type the reason, effectivity or stock instruction. The analyst adds them to the draft.
- Word, PDF, HTML or JSON files, sending the assessment, and reading an edited draft back
- Overwriting a file, saving assessments in the database, and comparing two of them
- AI wording for anything except the summary

## Who writes what

| Content | Written by |
|---|---|
| Every list, count, path, question, point to check and the fixed summary | Code |
| One optional extra paragraph in the summary, around facts that code fills in | Model, checked by code |

The fixed summary is always there. The AI paragraph is added below it and never replaces it.

## Requirements

"Sample data" is an import of the three files in `sample-data/`. "Sample answer" is as in feature 003. "The result" is the impact object of feature 002 or the reading of feature 003. "Nothing is sent" means that no network request is made.

### R1: Write a complete assessment without AI
- AC1.1: Given the sample data, when I assess the replacement of `WB-4201` with `WB-4202` in `AS-1100`, then the assessment has the sections under "Document" in that order, and its changed parts, affected parts and affected documents equal those in `expected/ECR-001.json`.
- AC1.2: Given the sample data and the sample answers for ECR-001 and ECR-003, when I assess each request, then its parts, documents and missing information equal its `expected/` file.
- AC1.3: Given any result with an impact, then every changed part, affected part and affected document has exactly one entry in its own list, and the document contains no part number or document ID as a statement of the tool that is not in the result. Text quoted from data or from the request can name others.
- AC1.4: Given an affected part, then its entry shows its revision, description, grade, lifecycle state, path and change number. Given an affected document, then its entry shows its revision, title and the parts it belongs to.
- AC1.5: Given a result with no affected parts or no affected documents, such as a revision of `FG-1001`, then the section says that none were found in import N. It does not say that the change has no effect.
- AC1.6: Given the same changes or the same reading, import and options, when I run without the AI paragraph in two separate processes, then the documents are identical, byte for byte.
- AC1.7: Given a run with part numbers and without `--ai-summary`, then nothing is sent, and no key is looked for or needed.

### R2: Say what is changing, why, and what is missing
- AC2.1: Given a written request, then the reason, effectivity and stock instruction are shown as quotes with their line numbers, and each change also with its quote. The document says that an AI read the request and that the analyst must compare the changes with the quotes.
- AC2.2: Given a change entered as part numbers, then the document says that the reason, effectivity and stock instruction were not given, and lists their questions from feature 003. The stock question is left out if the changes only add parts.
- AC2.3: Given a change without an assembly, then the document says that it applies everywhere the part is used.
- AC2.6: Given imported part numbers in the request that are in no change, then section 2 lists all of them.
- AC2.4: Given a reading with open questions, then every question is listed, with the engine's message if there is one.
- AC2.5: Given a reading without an impact, such as the ECR-002 sample answer, then a document is still written. Its title says that it is incomplete, it lists the questions and the facts that were found, and it says that the affected parts and documents are not known yet. It shows no count of them, not even zero.

### R3: Say what the approver should look at
The points come from the fixed rules below. Each point that applies is shown with its part numbers, document IDs or quotes. If there are more than 10, the first 10 are named, followed by the total and the section that lists them all.

| Point | Applies to |
|---|---|
| Open questions remain | Any open question |
| Finished goods are affected | Affected or changed parts of type `finished_good` |
| Automotive parts are affected | Affected or changed parts of grade `automotive` |
| Check whether the qualification still applies | Affected documents of type `qualification` |
| Parts are not released | Affected or changed parts in any other state |
| Warnings of the impact check | All warnings of feature 002 |
| Proposed changes that the impact does not cover | `other_changes` of the reading |
| Part numbers in the request that are in no change | `unused_part_numbers` of the reading |
| Limits of this check | Always: it uses import N, does not look at parts below a changed part, shows one path for each part, and does not judge technical risk |

- AC3.1: Given AC1.1, then the points name `FG-1001` and `FG-1002` as finished goods, `FG-1002` as automotive and `DOC-005` as a qualification document.
- AC3.2: Given a replacement of `MC-4001` with `MC-4002`, then the points name `MC-4002` as not released, with its state.
- AC3.3: Given each row of the table, then a test shows one case where the point appears and, except for the last row, one where it does not.

### R4: Mark it as a draft
- AC4.1: Given any assessment, then its title contains "Draft", and the text directly below it says that it is a draft, that it must be checked, and that it is not a decision.
- AC4.2: Given any assessment, then the words "approved", "safe", "risk-free" and "no risk" occur nowhere outside quoted data. This holds for the ECR-003 request too.

### R5: Stay readable at any size
- AC5.1: Given any result, then sections 1 to 4 come before the full lists. Apart from the changes, questions, warnings and quotes, they name at most 10 items for each statement.
- AC5.2: Given any result, then each full list starts with its total, and is grouped by type with a total for each group. The groups follow the order of the types in `formats.py`, and each group is in ASCII order.
- AC5.3: Given a document that belongs to more than 10 affected or changed parts, then its entry names the first 10 and the total, and says that the `impact` command lists them all.
- AC5.4: Given the large data set of feature 002 and one change that affects at least 50,000 parts, when I save the assessment without AI, then every affected part and document has its entry, and the command finishes within 15 seconds on the owner's laptop.
- AC5.5: Given any assessment, then its last line is a fixed end mark, and the header says that a document without it is cut off.

### R6: Keep data from changing the document
- AC6.1: Given a description, title, revision, quote, file name, question or warning that contains Markdown, HTML, a link, a web address, an image, backticks or line breaks, then a Markdown renderer shows it as literal text in one code span. It creates no heading, list, link, image or HTML element.
- AC6.2: Given a title such as `x ## 4. What the approver should look at`, or a quote with a line break before such a heading, then the document has the same headings as without it.
- AC6.3: Given a part number that is a valid ID and looks like an address or formatting, such as `www.example.com/x` or `A-_b_`, then it is shown literally in a code span, everywhere in the document.
- AC6.4: Given control or other invisible characters, then they are escaped as in the rest of the tool.
- AC6.5: Given long text, then descriptions, titles and quotes are shown in full.

### R7: Improve the summary with AI, only on request
- AC7.1: Given `--ai-summary` and a result with an impact, when I agree and the answer passes R8, then a paragraph labelled as AI wording is added below the fixed summary. The rest of the document is identical to the one without AI.
- AC7.2: Given `--ai-summary`, then before sending the command shows the exact facts that will be sent, and says that they contain product data (part numbers and counts), that they go to Anthropic (`api.anthropic.com`), the model, the 30 days, and the usual and highest expected cost. It asks as in AC5.2 of feature 003. `--yes` shows the notice without asking.
- AC7.3: Given a request that is sent, then it contains only the fixed instructions, the answer format, the settings and those facts. It contains no description, title, revision, path, file name, quote or other text from the change request, and no tools.
- AC7.4: Given `--ai-summary` and a result without an impact, then nothing is sent for the summary, a note says why, and the document of AC2.5 is written.
- AC7.5: Given that I refuse to send the facts, then nothing is sent for the summary and the assessment is delivered without the paragraph, with exit code 0.
- AC7.6: Given any failure of the call (AC6.4 to AC6.15 of feature 003) or of R8, then the assessment is delivered without the paragraph, with exit code 0. A warning on standard error gives the reason and says that the assessment is complete without it. There is no second call beyond the retry of the SDK. A connection that cannot be set up, for example because of a wrong proxy or certificate setting, is such a failure.
- AC7.7: Given `--request` and `--ai-summary`, then the two calls have separate notices and questions, each just before its call.
- AC7.8: Given an answer from the API, usable or not, then the tokens and estimated cost are shown whenever the API reported them.

### R8: Check the AI wording by code
The facts are phrases written by code and numbered `F1`, `F2` and so on; see "Facts for the AI". The model returns one text with the marks `[F1]`, `[F2]` in place of the facts. Code puts the facts in. So the model never writes a part number, document ID or count itself.

The whole text is discarded if any of these rules is broken. Code never repairs it.
- AC8.1: Each fact mark occurs exactly once, and there are no other marks.
- AC8.2: Outside the marks there are only ASCII letters, spaces and `, . ; : ( ) -`. A full stop or colon is followed by a space, a closing bracket or the end. So there are no digits, line breaks, web addresses, Markdown or HTML.
- AC8.3: Outside the marks there are at most 1,500 characters, and at least one letter.
- AC8.4: No word has a capital letter after its first letter, and none is equal to an imported part number or document ID.
- AC8.5: No word is in the list of refused words: approval and assurance (such as approve, safe, risk, guarantee, recommend, qualified, compliant), negation and restriction (such as no, not, none, never, without, only, except) and quantity (such as one, two, dozen, all, every, many). Upper and lower case count as the same, and other forms such as "approved" and "safely" are included.
- AC8.6: Given an answer with an extra field, then it is discarded.
- AC8.7: Given a text that passes, then the document says next to it that an AI worded it, that code checked the facts but not the meaning of the words around them, and that the statements above it count if they differ.

### R9: Save it as a file
- AC9.1: Given `--output <file>`, then the document is saved there as UTF-8 without a byte order mark, with `\n` line ends, and the command prints the path. Without it, the document goes to standard output; if that is not a terminal, it has the same encoding and line ends as the file.
- AC9.2: Given an output path that already exists, as a file, folder or anything else, then the command exits with code 1, says to choose another name, and changes nothing. It never overwrites, because the file may hold the analyst's edits. This also holds if the file appears during the run.
- AC9.3: Given an output path in a folder that does not exist, or a reserved Windows name such as `NUL`, then the command exits with code 1 with a clear message. Reserved names are refused on every system, so that a file name works the same everywhere.
- AC9.4: Given AC9.2 or AC9.3, then the problem is found before anything is sent, except for a file that appears during the run.
- AC9.5: Given a write that fails, for example on a full disk, then the incomplete file that this run created is removed, or named in the message if that fails too. The document is written to standard output instead, so that a paid result is not lost, and the command exits with code 1.

### R10: Run from the command line
- AC10.1: Given `assess` with the change options of the `impact` command, or with `--request <file>`, then the assessment is written and the command exits with code 0, with or without open questions.
- AC10.2: Given both kinds of input, neither, or an unknown option, then the command exits with code 2 and shows how to use it.
- AC10.3: Given changes that the engine refuses, then the errors are the same as for the `impact` command, no assessment is written, and the exit code is 1.
- AC10.4: Given `--request`, then the file checks, notice, question, key and failures are those of the `read` command (R5 and R6 of feature 003). If the reading fails or is refused, no assessment is written and the exit code is 1.
- AC10.5: Given a call that will be needed but no key, or no terminal and no `--yes`, then the command says so and exits with code 1 before anything is sent. For `--ai-summary`, the message says that the assessment also works without it.
- AC10.6: Given Ctrl+C, then the command exits with code 130, says whether data may already have been sent, and leaves no incomplete file.
- AC10.7: Given any failure, then no message shows a stack trace, the key or the model's raw answer. Notices, questions, warnings and errors go to standard error.

### R11: Give a reusable result
- AC11.1: Given an impact with its changes, or a reading, when another module calls the assessment function, then it gets every field under "Result" without reading Markdown, and can turn it into Markdown with a second function. Neither prints, opens a database or uses the network.
- AC11.2: Given another module, then it can get the facts and the notice, and ask for the AI paragraph, without the command line. That function does not ask for consent; its documentation says that the caller must.
- AC11.3: Given the changes made for this feature, then the `read` and `impact` commands behave as before.

### R12: Test offline, and explain the use
- AC12.1: Given no key and no network, when I run `pytest`, then all tests pass, and tests of the AI paragraph use a fake client or a stubbed transport.
- AC12.2: Given the main `README.md`, then it explains both kinds of input, saving, what `--ai-summary` sends, what is checked and what is not, and that the wording has not been tested with the real model unless a live check is recorded.

## Document

| Part | Contents |
|---|---|
| Title and header | Draft or incomplete draft, the notice in AC4.1, the import number, the source (part numbers, or the base name of the request file), the end mark notice |
| 1. Summary | The fixed facts as a list, then the AI paragraph if there is one |
| 2. What is changing and why | The numbered changes; removed, added and revised parts; reason, effectivity and existing stock |
| 3. What is still missing | The open questions, or that none were found |
| 4. What the approver should look at | R3 |
| 5. Affected parts | The full list |
| 6. Affected documents | The full list |
| End mark | One fixed line |

## Facts for the AI
The summary has these facts. They contain only fixed words, counts, part numbers and type names, so no free text from the data or the request reaches the model.
- One for each change, such as "replace WB-4201 with WB-4202 in AS-1100"
- The affected parts: total and count for each type
- The finished goods, if any: the first 10 part numbers, and the total if there are more
- The affected documents: total and count for each type
- The number of open questions, if any

## Result

| Field | Contents |
|---|---|
| `import_number`, `source_name` | The import, and the base name of the request file if any |
| `complete` | False if there is no impact |
| `impact` | The impact object of feature 002, or empty |
| `reading` | The reading of feature 003, or empty for part numbers |
| `facts` | The numbered facts |
| `open_questions` | As in feature 003, for both kinds of input |
| `review_points` | For each: kind, fixed text, and all its part numbers, document IDs or quotes. Never cut. |
| `ai_summary` | The checked text with its marks, or empty |

Text fields that come from data are not Markdown. The receiver must escape them for its own format.

## Security and data rules
- Product data, the request, the reading and the AI text are all untrusted. Everything that can hold their text goes through one function that makes a code span.
- The model gets no tools and no field for an approval.
- What the checks in R8 cannot do: the words around the facts can still be misleading without using a refused word. The list of refused words lowers that chance. The protection is that the fixed statements stay directly above, the label in AC8.7, and the analyst.
- Log counts, the import number, the request ID, tokens and error types. Never log part numbers, facts, quotes, the document, the output path or the AI text.
- Tests and examples use synthetic data only.

## Assumptions
Not yet confirmed by the owner. None blocks the work. The first five matter most.
1. The AI paragraph is added to the fixed summary and does not replace it, because code cannot prove what free wording means.
2. `--ai-summary` sends part numbers and counts. Feature 003 sends no product data, so this is new; the notice shows the exact facts first.
3. If the AI paragraph fails, the assessment is still a success (exit code 0) with a warning.
4. An existing file is never overwritten, and there is no option for it.
5. An unclear request still gives a document, marked as incomplete, because its questions are useful to send.
6. For part numbers, the reason, effectivity and stock instruction count as missing.
7. A change entered without `--in` means "everywhere", as in feature 002, so it raises no question.
8. The document has no date, so that the same input gives the same document. It names the import instead.
9. Lists are used instead of tables, because a long path or a `|` in the data breaks a table.
10. There is one layout for all sizes. A long list stays in the document, after the parts that people read first.
11. The document is in English.

## Technical approach
- Command: `python -m change_impact assess (<changes> | --request <file>) [--output <file>] [--ai-summary] [--db <file>] [--yes]`. Order: options, output path, request file, import, key and terminal, reading or impact, facts, notice, question, call, check, write.
- Separate modules without printing: one builds the structured assessment, one writes Markdown, one checks the AI wording. Use frozen dataclasses. Reuse the change options of the parser, `find_impact`, `read_request`, the question texts of feature 003, `escape_text` and the exit codes.
- Code span: turn each run of whitespace into one space, escape invisible characters, then use a fence of backticks longer than any run in the text, with a space inside each end if the text starts or ends with a backtick. Always place it after fixed words on the same line. Put a whole question, engine message or warning in one span if it can hold a value from the data.
- To test R6, parse the output with a CommonMark parser that has web address detection turned on. A small, pinned development dependency such as `markdown-it-py` is justified for this; there is no new runtime dependency.
- The client of feature 003 reads change requests only. Let it take the instructions, content and answer format as parameters, and keep its settings, error messages, logging rules and address protection for both calls. Adapt messages that mention a request or its text.
- Settings for this call, next to the others: same model, timeout and `max_retries`; effort `low`; `max_tokens` 4,000. The answer format has one text field.
- Expected cost, estimated and not measured: about 1,000 input and 1,000 output tokens, so about $0.03. The implementer works out the highest cost from the largest possible facts, the token limit and the retry; it should stay below $0.25.
- Create the output file in exclusive mode, so that the check for an existing file and its creation are one step.
- No database change.
