# Request: Checks on GitHub

As the owner, I want GitHub to run the tests and security checks on every pull request, so that I can see before I merge whether something is broken.

- Run the tests, `ruff check`, `ruff format --check`, a check of the dependencies for known vulnerabilities, and a scan for committed secrets.
- Run on each pull request to `main` and on each push to `main`.
- Cover Windows, which the owner uses, and Linux. Cover the oldest supported Python version and the one in use.
- No AI key and no call to the Claude API. The live check never runs there.
- Give the checks no more access than they need, and pin what they download.
- Keep it fast and within GitHub's free minutes for a private repository. The performance tests have limits set for the owner's laptop, so decide how to treat them.
- The README says what is checked and how to run the same checks locally.

## Decided
- The repository is private. Do not change repository settings; list any that the owner should consider.
