---
name: secure-coding
description: Security rules for this project, covering file uploads, LLM calls, secrets, storage, the web layer and dependencies. Use when writing or reviewing code.
---
# Secure coding

Apply the sections that match the code being changed.

## Uploaded files
- Limit file size and row count before parsing. Check the content, not only the extension.
- Never build a path from an uploaded filename. Generate the storage name.
- Validate every row against a schema. Import all of a file or none of it.
- When exporting CSV, neutralise cells that start with `=`, `+`, `-`, `@`, tab or carriage return, because spreadsheets run them as formulas.
- Walking a BOM must stop on circular references and excessive depth.

## LLM calls
- ECR text and file contents are untrusted. Pass them as clearly delimited data, separate from the instructions.
- Assume prompt injection will sometimes succeed. The model gets no tools and no power to approve, delete or send anything.
- Validate output against a schema. Reject part numbers and document IDs that are not in the database.
- Send only the fields the task needs. Set timeouts, output limits and a retry cap.
- Show model text as a draft, and escape it like any other user input.

## Secrets and logs
- Read secrets from environment variables. Commit only `.env.example`, with no real values.
- Do not log secrets, whole uploads or full prompts. Log IDs, counts and error types.

## Storage and web
- Use parameterised queries only.
- Bind to `127.0.0.1` until the app has authentication.
- Validate request bodies with Pydantic. Return clear errors without stack traces.
- Keep template auto-escaping on. Protect state-changing browser requests against CSRF.

## Dependencies
- Pin versions, and add a package only when it clearly earns its place.
- Never use `eval`, `exec`, `pickle` or `shell=True` on data from outside the program.

## Tests to include
For each input the change touches, test at least one malformed value, one oversized value and one hostile value. `sample-data/change-requests/ECR-003.md` contains a prompt injection for this purpose.
