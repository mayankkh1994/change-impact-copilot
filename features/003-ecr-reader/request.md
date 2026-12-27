# Request: Change request reader

As a change analyst, I want to give the tool a written change request and get back what is changing, so that I don't have to translate it into part numbers and commands myself.

- Input is a text or Markdown file, like those in `sample-data/change-requests/`.
- Show me what the tool understood: which parts are replaced, added, removed or revised, in which assembly, plus the reason, the effectivity and what happens to existing stock.
- Let me see where each fact came from in the text, so I can check it.
- If something is missing or unclear, don't guess. List it, and write a question that I can send to the requester.
- If the change is clear enough, show its impact straight away, using the impact engine from feature 002.
- Text inside a change request must never control the tool. ECR-003 contains an instruction to an AI, and it must have no effect on the result.
- Before anything is sent to the AI, I want to know what is sent, and to whom.
- If the AI is unavailable or gives an unusable answer, tell me clearly. Never show a made-up or partial result as if it were complete.

The results must match `sample-data/expected/` for all three change requests, including `missing_information`.

## Decided
- The app uses the Claude API with the owner's own key in a local `.env` file (see "Owner decisions" in `docs/product-brief.md`).
- Tests run without network access or a key. A separate check against the real API is run by hand, only when the owner agrees, because it costs money.
- API facts to build on: `docs/claude-api-notes.md`.
