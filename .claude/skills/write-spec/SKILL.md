---
name: write-spec
description: Turns a rough requirement into a testable spec, a task list and clear questions for the owner. Use when a feature or change is requested, or when open questions have been answered.
---
# Write a spec

## 1. Understand
Restate the problem, who has it, and what changes for them. Check what already exists before specifying something new.

## 2. Look for gaps
Check each area, and skip the ones that don't apply:
- **Data:** required fields, formats, duplicates, size limits, what happens on re-import
- **Behaviour:** empty input, partial failure, conflicts, undo
- **Security:** untrusted input, sensitive data, who can access it
- **Quality:** speed, accuracy and how it is measured, audit trail
- **PLM:** revisions, lifecycle states, effectivity, alternates, circular BOMs, documents with no owner part

Words such as "fast", "realistic" and "user-friendly" need a number or an example.

## 3. Sort the gaps
- **Blocking:** a wrong guess would change the data model or the user-visible result, or create a security risk. Ask.
- **Not blocking:** a sensible default is cheap to change later. Choose it and list it as an assumption.

Ask at most five blocking questions at a time, most important first. Each one says why it matters and offers a recommended answer, so the owner can reply quickly.

## 4. Write the files

`spec.md`:

    # <Feature>
    Status: READY | BLOCKED
    ## Goal
    ## Out of scope
    ## Requirements
    ### R1: <one behaviour>
    - AC1.1: Given <state>, when <action>, then <observable result>
    ## Security and data rules
    ## Assumptions
    ## Technical approach

`tasks.md`:

    - [ ] T1: <outcome> (R1) - verify: <test or command>

`questions.md`:

    ## Q1: <question>
    Why it matters: ...
    Recommended: ...
    Answer: OPEN

Keep the old answers when you update `questions.md`.

## 5. Check before finishing
- Could someone else test every criterion without asking you what it means?
- Do error cases have criteria, as well as the normal path?
- Does every requirement have a task, and every task a requirement?
- Is each task small enough for one commit, and ordered so that the tests pass after each?
- Does it stay within the product brief?

Set `READY` only when no blocking question is open.

## Example
Weak: "The import should handle bad files."

Testable: "AC2.1: Given a BOM row whose child part is not in the parts file, when I import, then nothing is saved and the error names the file, the row number and the part number."
