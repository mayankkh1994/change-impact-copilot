# Request: Web page

As a change analyst who does not use the command line, I want to do everything in my browser, so that I can go from my files to a finished draft assessment in one place.

- Start it with one command and open it in the browser. It runs only on my own computer. No accounts.
- Import the three CSV files, and see the errors with file and row if something is wrong. See which import is in use.
- Check a change by entering part numbers. **This must work without an AI key.** I can enter several changes together.
- Upload or paste a written change request. Without a key, tell me what I need, and that entering part numbers works without one.
- See the affected parts and documents, the paths, the warnings, the open questions and what the approver should look at. This must stay usable when thousands of parts are affected.
- Download the draft assessment as a Markdown file.
- Before anything is sent to the AI, show what is sent, to whom and the cost, and ask me. The same rules as in features 003 and 004 apply.
- Another website that I have open must not be able to use the app or read my data.
- It should look clean and professional, work with the keyboard, and be readable in a narrow window.

## Decided
- FastAPI, local only, no accounts (see `docs/product-brief.md`).
- The owner does not want to pay for runs against the real API for now. Tests run offline.
