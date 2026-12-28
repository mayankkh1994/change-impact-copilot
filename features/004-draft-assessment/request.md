# Request: Draft assessment

As a change analyst, I want a written impact assessment that I can edit and send to the approver, so that I don't have to write it from the lists myself.

- It covers: what is changing and why, the affected parts and documents, what is still missing, and what the approver should look at.
- Every statement about parts, documents or paths comes from the computed result and names the part number or document ID, so that I can check it.
- It must never leave out an affected part or document, or name one that is not in the result.
- It is clearly marked as a draft. It never says that a change is approved, safe or risk-free.
- I can get it for a change entered as part numbers (feature 002) as well as for a written change request (feature 003).
- **It must also work without an AI key.** Without one, I get a complete assessment built from fixed wording. With a key, and only if I ask for it, the AI improves the readability of a summary.
- I can save it as a Markdown file.
- The same rules as in feature 003 apply before anything is sent to the AI: tell me what is sent and ask first.

## Decided
- The owner does not want to pay for test runs against the real API for now. Tests run offline, and a manual live check is optional.
- API facts to build on: `docs/claude-api-notes.md`.
