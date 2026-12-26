# BOM import
Status: READY

## Goal
A change analyst loads three CSV files (parts, BOM, documents) with one command. The tool either saves a complete, consistent picture of how the products are built, or saves nothing and lists what to fix and where. Feature 002 uses the saved data to compute impact, so a missing or wrong link here would become a missed part later.

## Out of scope
- Finding affected parts or documents (feature 002)
- Upload through a web page (feature 005)
- More than one revision of the same part in a load, and BOM links to a specific revision
- Alternates, substitutes and effectivity dates: the files have no columns for them
- Comparing two imports, and deleting or reactivating an old one
- Excel files, PLM connections, and correcting mistakes automatically

## Owner decisions
Confirmed on 2026-12-26; the full questions and answers are in `questions.md`.
- Each load is a complete new version. The latest is current; older ones are kept unchanged and can be listed.
- A part number appears once per load, at its current revision.
- One document can cover several parts, with one row per part.
- This feature is used from the command line. The web upload follows in feature 005.
- Limits: 100,000 parts, 500,000 BOM rows, 100,000 document rows and 50 MB per file, imported within 60 seconds.
- The same parent and child on two BOM rows is an error; the quantities are not added up.
- A document without a part is an error, because impact analysis could never find it.
- Accepted at gate 2 (2026-12-26): the 20-loop limit in AC5.3.

## Requirements

"Read back" means through the read functions described under "Technical approach"; there is no command for it.

"Nothing is saved" means that no new import is recorded and the import that was current before stays current and unchanged.

"Row" is the row number shown in a spreadsheet: the header is row 1, and blank rows count.

### R1: Load a valid set of files
- AC1.1: Given an empty database, when I import the three files in `sample-data/`, then the command exits with code 0 and reports import 1 with 15 parts, 16 BOM links and 11 documents.
- AC1.2: Given that import, when the current data is read back, then every column of every row matches the files, including the empty `grade` values, and quantity `0.0004` is returned as exactly 0.0004.
- AC1.3: Given a part that no BOM row uses (`MC-4002` in the sample), when I import, then it is saved without an error.
- AC1.4: Given files whose columns are in a different order, that start with a UTF-8 byte order mark, use Windows line endings or contain blank rows, when I import, then they load with the same result as the plain files.
- AC1.5: Given values with spaces at the start or end, when I import, then those spaces are removed before checking and saving. A part number such as `00123` keeps its leading zeros.
- AC1.6: Given a file with a column the tool does not know, when I import otherwise valid files, then the import succeeds and a warning names the file and the ignored column.
- AC1.7: Given a documents file with only a header, when I import otherwise valid files, then the import succeeds and a warning says that no documents were loaded.

### R2: Refuse files that cannot be read
In each case the command exits with code 1, nothing is saved, and the error names the file.
- AC2.1: Given a path that does not exist or is a folder, when I import, then the error says the file was not found.
- AC2.2: Given a file that is not UTF-8 text, or that contains a NUL byte (for example an Excel file renamed to `.csv`), when I import, then the error says it is not a UTF-8 CSV file.
- AC2.3: Given a file with a required column missing or repeated in the header, when I import, then the error names each such column. A completely empty file reports all its columns as missing.
- AC2.4: Given a parts or BOM file with a header but no data rows, when I import, then the error says the file has no data.
- AC2.5: Given an unclosed quote or a row with more or fewer values than the header, when I import, then the error names the row where the faulty record starts.

### R3: Report wrong values
In each case the command exits with code 1, nothing is saved, and the error names the file, row and column, shows the value, and says what is expected. The rules are in the table under "File formats".
- AC3.1: Given an empty required value, when I import, then it is reported.
- AC3.2: Given a value outside its list of allowed values, such as type `asembly`, when I import, then the error also lists the allowed values.
- AC3.3: Given a quantity of `0`, `-1`, `abc`, `1,5`, `1e3` or `NaN`, when I import, then it is reported.
- AC3.4: Given a value longer than its limit, containing a control character, or breaking the ID format, when I import, then it is reported.

### R4: Report rows that contradict each other
Whenever one of these errors is reported, the command exits with code 1 and nothing is saved.
- AC4.1: Given a part number that appears twice in the parts file, with the same or a different revision, when I import, then the error names the part number and both rows.
- AC4.2: Given part numbers that differ only in upper and lower case, when I import, then the error names both rows.
- AC4.3: Given a BOM row whose parent or child is not in the parts file, when I import, then the error names the file, row, column and part number.
- AC4.4: Given a document row whose part is not in the parts file, when I import, then the error names the file, row and part number.
- AC4.5: Given two BOM rows with the same parent and child, when I import, then the error names both rows.
- AC4.6: Given a document ID on several rows with different parts and the same title, type and revision, when I import valid files, then it is saved as one document linked to all those parts and counted once in the summary.
- AC4.7: Given a document ID on several rows whose title, type or revision differ, or that repeat the same part, when I import, then the error names the document ID and the rows.

### R5: Refuse circular and extremely deep BOMs
Whenever one of these errors is reported, the command exits with code 1 and nothing is saved.
- AC5.1: Given a part listed as its own child, when I import, then the error names the row and the part.
- AC5.2: Given a loop through several parts, when I import, then the error shows the loop as a path, such as `A > B > C > A`, with the BOM row of each link.
- AC5.3: Given two loops that share no part, when I import, then both are reported. If a group of connected loops contains more than 20 loops, a selection is listed and the output says that some are missing.
- AC5.4: Given a BOM whose longest path has 50 links, when I import, then it loads. With 51 links, the error states the limit and names the top part of a path that is too long.
- AC5.5: Given a part used by several parents, with no loop, when I import, then it loads without an error.

### R6: Report all problems in one run
- AC6.1: Given files with one wrong value in each of the three files and one unknown BOM child, when I import, then all four problems are reported in one run, ordered by file (parts, BOM, documents) and then row.
- AC6.2: Given 250 errors, when I import, then the first 100 are shown, followed by the total of 250.
- AC6.3: Given a parts row with a valid part number and another value that is wrong, when a BOM row uses that part, then only the wrong value is reported, not an unknown part.
- AC6.4: Given a parts file that cannot be read (R2), when I import, then the BOM and document rows are not reported as having unknown parts, and a note says that this check was skipped.

### R7: Load a newer version
- AC7.1: Given import 1 is current, when I import a changed, valid set, then it is saved as import 2 and becomes current. The current data contains only what is in the new files: a part, link or document missing from them is no longer present.
- AC7.2: Given import 2 is current, when import 1 is read back by its number, then its data is unchanged.
- AC7.3: Given import 1 is current, when an import fails for any reason, including an error partway through saving, then nothing is saved.
- AC7.4: Given three files whose contents are identical to those of the current import, when I import them, then the command exits with code 0, says the data is already loaded as that import, and creates no new import.
- AC7.5: Given one or more imports, when I list the imports, then each is shown with its number, UTC date and time, file names and counts, and the current one is marked. With no imports, or no database file yet, the command says so, exits with code 0 and creates no file.

### R8: Cope with realistic sizes
- AC8.1: Given a generated, valid set of 100,000 parts, 500,000 BOM rows and 100,000 document rows, at least 10 levels deep, when I import it on the owner's laptop, then it finishes within 60 seconds.
- AC8.2: Given a file with more data rows than its limit in AC8.1, when I import, then the command exits with code 1, nothing is saved, and the error names the file and the limit.
- AC8.3: Given a file larger than 50 MB, when I import, then it is refused before its contents are parsed, with code 1 and an error that names the file and the limit, and nothing is saved.

### R9: Run from the command line
- AC9.1: Given a missing or unknown option, when I run the command, then it exits with code 2 and shows how to use it.
- AC9.2: Given no `--db` option, when I import, then `change_impact.db` in the current folder is used, and created if needed. With `--db`, the given path is used.
- AC9.3: Given a database path that cannot be opened, or an existing file that is not this tool's database, when I import, then the command exits with code 1 with a clear message, and the existing file is unchanged.
- AC9.4: Given any failure in R2 to R9, when the message is shown, then it contains no stack trace.

## File formats
All values are text except quantity. Header names must match exactly.

| File | Column | Rule |
|---|---|---|
| Parts | `part_number` | Required, ID format, unique |
| | `revision` | Required, up to 20 characters |
| | `description` | Required, up to 200 characters |
| | `type` | `finished_good`, `assembly`, `die`, `component`, `material`, `packing` |
| | `grade` | Empty, `industrial`, `automotive` |
| | `lifecycle_state` | `in_work`, `in_review`, `released`, `obsolete` |
| BOM | `parent_part`, `child_part` | Required, in the parts file, pair is unique |
| | `quantity` | Above 0; digits with an optional decimal point, at most 9 digits on each side |
| | `unit` | `each`, `mg`, `g`, `kg`, `mm`, `m`, `ml`, `l` |
| Documents | `document_id` | Required, ID format |
| | `title` | Required, up to 200 characters |
| | `type` | `drawing`, `process_spec`, `datasheet`, `qualification`, `material_declaration`, `material_spec` |
| | `revision` | Required, up to 20 characters |
| | `part_number` | Required, in the parts file |

ID format: 1 to 64 characters, starting with an ASCII letter or digit, then ASCII letters, digits, `-`, `_`, `.` or `/`.

## Security and data rules
- File contents are untrusted data. Text that looks like an instruction, a formula, SQL or HTML in a description or title is saved unchanged and never acted on.
- Check the file size before reading and the row count before validating rows.
- Values shown in messages are cut to 50 characters, with control characters escaped, so a file cannot manipulate the terminal.
- Save only the base name of an input file, for display. Never use it to build a path.
- Use parameterised SQL only. Input files are opened read-only.
- Log counts, import numbers and error types, not file contents. Error messages for the analyst may show the faulty value.
- No network access and no LLM in this feature.
- Tests and generated files use synthetic data only.

## Assumptions
Not yet confirmed by the owner. None of them blocks the work, and each is cheap to change. The first three matter most.
1. One mistake stops the whole import; there is no option to load only the good rows.
2. The allowed values are those in the sample data, plus `in_work` and `obsolete` for lifecycle state and some common units. They are kept in one place in the code.
3. All three files are supplied on every import, and are comma-separated UTF-8.
4. Any lifecycle state may be used in a BOM. An obsolete part is not an import error.
5. Part numbers and document IDs are case-sensitive.
6. 50 levels is far deeper than a real BOM, so a deeper one is treated as a data error.
7. Old imports are kept until the database file is deleted.
8. Python 3.12 or later is available.

## Technical approach
- Package `src/change_impact/`, tests in `tests/`, project settings in `pyproject.toml`. Runtime dependency: Pydantic. Development: pytest and ruff. FastAPI waits until a feature needs it.
- Commands:
  - `python -m change_impact import --parts <file> --bom <file> --documents <file> [--db <file>]`
  - `python -m change_impact imports [--db <file>]`
- The import is a function that takes three files and a database and returns a result with errors, warnings and counts. The command only prints that result, so feature 005 can reuse the function.
- Order of checks: read each file (R2, size and row limits), check values (R3), check across rows and files (R4), then loops and depth (R5). A stage uses whatever the earlier ones could read, so that R6 holds. Depth is checked only when there is no loop.
- Read with the standard `csv` module in strict mode, and turn its errors, including its field size limit, into AC2.5 errors.
- Find loops and depth without recursion, visiting each link a fixed number of times. Shared parts make listing every path too slow.
- Store in SQLite through `sqlite3`: `imports`, `parts`, `bom_links`, `documents` and `document_parts`, each data table keyed by import number, with foreign keys on. Index BOM links by child, because feature 002 walks upwards. Store quantity as decimal text, never as a float.
- Save in one transaction, after all checks pass. The current import is the one with the highest number. Keep a SHA-256 hash of each file for AC7.4.
- Provide read functions for the current import and for an import by number. Feature 002 will use them.
