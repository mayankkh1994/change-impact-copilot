# Impact engine
Status: READY

## Goal
A change analyst names the parts a change touches and gets every part and document it affects, each with the reason. Code works this out from the imported BOM, so the answer is complete and repeatable. Features 003, 004 and 005 use the same result as structured data.

## Out of scope
- Reading a change request text and finding missing information (feature 003), and writing an assessment (feature 004). ECR-002 and the `missing_information` field in `sample-data/expected/` belong to feature 003.
- Parts below a changed part: offered to the owner and not chosen
- Listing every BOM path to an affected part. With shared parts there can be more paths than could ever be listed.
- Changes of quantity or unit, the new revision's name, effectivity dates and stock
- Running on an older import, a JSON or file export option, and saving results
- Changing the imported data

## Impact rule
Confirmed by the owner on 2026-12-26 (`questions.md`, Q1).

A change is one of these. "Assembly" means any part that is a parent in the BOM, or becomes one through the change.

| Change | Needs | Assembly |
|---|---|---|
| Replace | old part, new part | Optional |
| Remove | part | Optional |
| Add | part | Required |
| Revise | part | Not allowed |

- **Start part:** the assembly if one is given. Otherwise the old, removed or revised part.
- **Changed parts:** a replaced part counts as removed, and its replacement as added. Removed, added and revised parts have their own lists.
- **Affected parts:** the assembly if one is given, and every parent above the start part, up to the parts that have no parent. Changed parts are not repeated here.
- **Affected documents:** every document linked to an affected part or a changed part.
- A replacement or added part's other parents are not affected.
- With several changes, the result combines the results of each one.

## Requirements

"Sample data" is an import of the three files in `sample-data/`. Paths are written from parent to child, as in feature 001.

### R1: Find the affected parts
- AC1.1: Given the sample data, when I replace `WB-4201` with `WB-4202` in `AS-1100`, then the start part and the removed, added, revised and affected parts equal those in `expected/ECR-001.json`.
- AC1.2: Given the sample data, when I revise `PK-6001`, then the same fields equal those in `expected/ECR-003.json`.
- AC1.3: Given the sample data, when I replace `MC-4001` with `MC-4002` without an assembly, then the affected parts are `AS-1100`, `AS-2100`, `FG-1001`, `FG-1002` and `FG-2001`. With the assembly `AS-2100`, they are only `AS-2100` and `FG-2001`.
- AC1.4: Given the sample data, when I add `SB-3001` in `AS-2100`, then the affected parts are `AS-2100` and `FG-2001`.
- AC1.5: Given the sample data, when I remove `DA-4101` in `AS-1100`, then the affected parts are `AS-1100`, `FG-1001` and `FG-1002`.
- AC1.6: Given the sample data, when I revise `FG-1001`, which has no parent, then the run succeeds, there are no affected parts, and the output says so.
- AC1.7: Given an affected part in any lifecycle state, including `obsolete`, when I run the check, then it is listed with its state, and the parents above it are listed too.

### R2: Explain each affected part
- AC2.1: Given any result, then each affected part has one path. It begins with the affected part, ends with the changed part (the old part, for a replacement), and names the number of the change that caused it. Each step is a link in the imported BOM, except the last step to an added part, which is the proposed link.
- AC2.2: Given AC1.1, then the path of `FG-1001` is `FG-1001 > AS-1100 > WB-4201` and that of `AS-1100` is `AS-1100 > WB-4201`. Given AC1.4, then the path of `FG-2001` is `FG-2001 > AS-2100 > SB-3001`.
- AC2.3: Given several possible paths, then the one with the fewest links is shown. If several are equally short, it is the one from the earliest change, and then the first in ASCII order, comparing part by part from the left.

### R3: Find the affected documents
- AC3.1: Given AC1.1 and AC1.2, then the affected documents equal those in the matching `expected/` file.
- AC3.2: Given a document linked to several parts, when at least one of them is affected or changed, then the document is listed once, with only those of its parts that are affected or changed.
- AC3.3: Given the sample data, when I revise `FG-1001`, then the affected documents are `DOC-003` and `DOC-006`, each belonging to `FG-1001`.
- AC3.4: Given a result with no affected documents, then the output says so.

### R4: Combine several changes
- AC4.1: Given the sample data, when I replace `WB-4201` with `WB-4202` in `AS-1100` and also revise `AS-1100`, then `AS-1100` is only in the revised list, the affected parts are `FG-1001` and `FG-1002`, the path of `FG-1001` is `FG-1001 > AS-1100` from change 2, and the documents are `DOC-001` to `DOC-008`.
- AC4.2: Given the same change twice in one run, then it is counted once. Changes are numbered from 1 in the order given, after repeats are left out.
- AC4.3: Given 20 different changes, then they are accepted. Given 21, then the run is refused with an error that states the limit.

### R5: Refuse wrong input
In each case no impact is reported, the command exits with code 1, and the error names the change number and the part. All errors in the changes are reported in one run, in the order of the changes.
- AC5.1: Given a part, replacement or assembly that is not in the current import, then the error says which of the three it is and shows the value. Part numbers are case-sensitive.
- AC5.2: Given a part to replace or remove that is not a direct child of the given assembly, then the error says so and names the assemblies that do use it directly: the first 10 in ASCII order, and the total if there are more.
- AC5.3: Given a part to replace or remove, without an assembly, that no assembly uses, then the error says so.
- AC5.4: Given an added part without an assembly, or a revised part with one, then the error says what to change.
- AC5.5: Given a replacement that is the same as the old part, then the error suggests a revision instead.
- AC5.6: Given a replacement or added part that is the assembly itself or already contains it at any level, such as adding `FG-1001` in `AS-1100`, then the error says that the change would make the BOM circular. For a replacement without an assembly, this applies to every assembly that uses the old part.
- AC5.7: Given no import, or no database file, then the error says to import data first, and no file is created.

### R6: Warn about doubtful input
A warning does not change the result or the exit code.
- AC6.1: Given a replacement or added part whose state is not `released`, such as `MC-4002`, then a warning names the part and its state.
- AC6.2: Given a replacement or added part that an assembly being changed already uses directly, then a warning names the part and those assemblies, with the same limit of 10 as AC5.2.

### R7: Return a reusable, repeatable result
- AC7.1: Given valid changes, when another module calls the engine function, then it gets every field in the table under "Result" without reading printed text.
- AC7.2: Given invalid changes, when another module calls the function, then it gets the errors and no impact object, so that a refused change cannot be mistaken for one with no impact.
- AC7.3: Given the same changes in the same order on the same import, when I run the command in two separate processes, then the output is identical, byte for byte.
- AC7.4: Given a run, successful or refused, then the imported data is the same as before.

### R8: Run from the command line
- AC8.1: Given `impact --replace WB-4201 WB-4202 --in AS-1100` on the sample data, then the command exits with code 0 and prints the import number, the numbered change, the changed parts, the affected parts and the affected documents, with a count for each list. Each part is shown with its revision, description and lifecycle state, each affected part also with its path, and each document with its revision, title and parts.
- AC8.2: Given several change options, then each `--in` applies to the change just before it.
- AC8.3: Given no change, an unknown option, an `--in` with no change before it, or a second `--in` for the same change, then the command exits with code 2 and shows how to use it.
- AC8.4: Given a long result, then every affected part and document is printed. The list is never cut short.
- AC8.5: Given a database that cannot be used, then the command exits with code 1 with a clear message. No failure in R5 or R8 shows a stack trace. Results go to standard output; errors and warnings go to standard error.

### R9: Stay quick on the largest data
Times are for the whole command on the owner's laptop, from start to exit, with the output written to a file. The data is the generated set from AC8.1 of feature 001: 100,000 parts, 500,000 BOM rows and 100,000 document rows.
- AC9.1: Given one revised part that affects at least 50,000 parts, when I run the command, then it finishes within 10 seconds.
- AC9.2: Given 20 changes that each replace a part and together affect at least 50,000 parts, when I run the command, then it finishes within 30 seconds.
- AC9.3: Given a BOM with 50 levels of two parts below one top part, where both parts on a level use both parts on the next (about 2^49 paths), when I revise a part on the lowest level, then the command finishes within 5 seconds with 99 affected parts.

### R10: Explain how to use it
- AC10.1: Given a fresh copy of the repository and Python 3.12 or later, when I follow the main `README.md`, then I can install the tool, import the sample data and run the ECR-001 check, and I see the affected parts that the README says to expect.

## Result
The function returns either errors or an impact object. Each error has the change number (empty when it is about the whole run), the field it is about (`part`, `replacement`, `assembly` or empty) and a message that is safe to display.

| Impact field | Contents |
|---|---|
| `import_number` | The import that was used |
| `changes` | For each change: number, kind, part, replacement, assembly, start part |
| `removed_parts`, `added_parts`, `revised_parts` | Parts, with all their imported columns |
| `affected_parts` | For each: the part with all its imported columns, the path as a list of part numbers, the change number |
| `affected_documents` | For each: ID, title, type, revision, and its affected or changed part numbers |
| `warnings` | Messages that are safe to display |

Lists of parts and documents have no repeats and are in ASCII order of part number or document ID. The path runs from the affected part down to the changed part.

## Security and data rules
- Change input is untrusted, because feature 003 will fill it from request text. Only an exact match with an imported part number is accepted.
- Text in descriptions and titles is data. It never changes the result, whatever it says.
- Control characters in printed values are escaped. Descriptions, titles and rejected input are cut to 50 characters as in feature 001. Known part numbers and document IDs are never cut, because a cut ID could name another part.
- Use the existing read functions. Any new SQL is parameterised.
- Log counts, the import number and error types, not part numbers or file contents.
- No network access and no LLM. Tests use synthetic data only.

## Assumptions
Accepted by the owner at gate 2 (2026-12-27). The first four matter most.
1. Lifecycle states never hide anything. They are shown next to each part, and a replacement or added part that is not `released` gives a warning.
2. A new part must be in the imported parts file before it can be used as a replacement or an addition. It does not need to be in the BOM.
3. A revision applies everywhere the part is used, because an import holds one revision per part. Limiting it to one assembly is refused, so that no parent is missed. For a change in one assembly, use a replacement.
4. One path per affected part is enough to explain it. The shortest is shown.
5. One run can describe up to 20 changes, because a change request often touches several parts.
6. A part that is both changed and affected by another change is shown only as changed, as the rule in `sample-data/README.md` says. Its parents and documents are still included.
7. Each change is checked against the imported BOM, not against the BOM after the other changes. Loops that only a combination of changes would cause, and changes that contradict each other, are not detected.
8. "In an assembly" means directly in it, not further down.
9. The check always uses the current import, and its number is shown.

## Technical approach
- Command: `python -m change_impact impact <changes> [--db <file>]`. The changes are one or more of `--replace OLD NEW`, `--remove PART`, `--add PART` and `--revise PART`, each optionally followed by `--in ASSEMBLY`. AC5.4 is checked by the engine, not the parser, so feature 003 gets the same errors.
- Put the engine in its own module, as a function that takes an `ImportData` and a list of changes. It does no printing and no database access. The command calls `read_current_import`, then the engine, then prints. Use frozen dataclasses, as in the rest of the package.
- Build a map from child to parents once, then walk upwards breadth first from all changes together, visiting each link a fixed number of times and without recursion. Keep one next step for each part instead of whole paths, and build the paths at the end. For equally short routes, choose the next step by change number, then part number. The start point is the changed part, or the assembly one step above it.
- The loop check in AC5.6 needs a walk for each change. The limit of 20 changes bounds that time.
- Never depend on set order: Python changes it between processes.
- Reuse `StorageError`, `escape_text`, `show_text` and `show_value`, the `--db` option and exit codes 0, 1 and 2. The message for Ctrl+C now speaks only of imports, so adapt it for this command.
- No new dependency and no change to the database schema.
