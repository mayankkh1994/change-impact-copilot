# Change Impact Copilot

Give it a bill of materials (BOM) and an engineering change request (ECR). It finds the affected parts and documents, points out missing information, and drafts an impact assessment for an engineer to review.

**[Try the idea in your browser](https://claude.ai/artifact/HuteMw6Yn6b2KVt7mMaBuC)**: change a part of a sample product and see what it affects. There is nothing to install.

Good to know before you use it:

- The result is a draft for an engineer to check. It never approves a change, and it does not judge technical risk.
- The app runs on your own computer. Checking part numbers needs no account and sends nothing. Reading written requests uses the Claude API, with your own key and at your own cost.
- The AI steps are tested with hand-written answers only. They have not been tried with the real model yet.
- All data in this repo is synthetic. Any match with real part numbers is accidental.

It is built by a team of Claude Code agents, defined in `.claude/`.

## Use it

You need Python 3.12 or later. Get the code with Git, or choose **Code > Download ZIP** on GitHub and unpack it:

```
git clone https://github.com/mayankkh1994/change-impact-copilot.git
cd change-impact-copilot
```

Run every command in the folder of this README.

**1. Install.** On Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install .
```

On macOS or Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
```

If PowerShell refuses to run the activation script, skip that line and write `.venv\Scripts\python` instead of `python` in the other commands.

If the installation stops on Windows with `exit code: 3221225477`, run the last command again. This is a [known bug in Python](https://github.com/python/cpython/issues/163380) that can show when the computer is very busy.

**2. Import the product data.** This checks the three files and saves them in `change_impact.db` in the current folder:

```
python -m change_impact import --parts sample-data/parts.csv --bom sample-data/bom.csv --documents sample-data/documents.csv
```

**3. Check a change.** This is `sample-data/change-requests/ECR-001.md`, which replaces gold wire with copper wire in one assembly:

```
python -m change_impact impact --replace WB-4201 WB-4202 --in AS-1100
```

The result lists 3 affected parts, each with the BOM path that explains it, and 8 affected documents (`DOC-001` to `DOC-008`):

```
Affected parts: 3
  AS-1100, revision C, "Packaged die QFN48", released
    Path: AS-1100 > WB-4201 (change 1)
  FG-1001, revision B, "Sensor controller QFN48", released
    Path: FG-1001 > AS-1100 > WB-4201 (change 1)
  FG-1002, revision A, "Sensor controller QFN48 automotive", released
    Path: FG-1002 > AS-1100 > WB-4201 (change 1)
```

One check can combine up to 20 changes:

| Option | Meaning |
|---|---|
| `--replace OLD NEW` | Replace a part everywhere, or in one assembly with `--in` |
| `--remove PART` | Remove a part everywhere, or from one assembly with `--in` |
| `--add PART --in ASSEMBLY` | Add a part to an assembly |
| `--revise PART` | Revise a part everywhere it is used |

Each `--in ASSEMBLY` belongs to the change just before it. The check uses the newest import and never changes it. `python -m change_impact imports` lists the imports, and `--db FILE` uses another database file.

## Read a written change request

`read` takes a change request as a UTF-8 text file of at most 20,000 bytes. An AI model from Anthropic finds the changes in it. Code then checks every quote and part number, lists what is missing as questions for the requester, and shows the impact if every change is clear.

> **Use synthetic data only.** The complete text of the file leaves your computer. Never send real part numbers, customer names or employer documents.

**1. Get a key.** Create an API key in the [Claude Console](https://platform.claude.com/), with some credit on the account. Copy `.env.example` to `.env` and write your key after `ANTHROPIC_API_KEY=`. Git ignores `.env`; never commit or share it. If the environment variable `ANTHROPIC_API_KEY` is set, it is used instead.

**2. Read a request.** Import the product data first, as described above.

```
python -m change_impact read sample-data/change-requests/ECR-001.md
```

Before anything is sent, the command shows this notice and asks. Only `y` or `yes`, in upper or lower case, sends the text; `--yes` agrees without the question.

| | |
|---|---|
| What is sent | The complete text of the file, with fixed instructions. Not the product data and not the file name |
| To whom | Anthropic (`api.anthropic.com`), which keeps the data for 30 days |
| Model | `claude-opus-5-6` |
| Cost | Usually about $0.05 for each request, at most about $0.85. These are estimates; the tokens used and their estimated cost are shown after each answer |

The result is a draft. The code proves that each quote is in the request, but the model can misunderstand it or overlook a change, so check the meaning yourself.

**3. Check the real model (optional).** The tests use hand-written answers and never call the API, so they do not show how well the model reads. This script sends the three sample requests once each, compares the results with `sample-data/expected/`, and prints every difference, the tokens and the cost:

```
python scripts/live_check.py
```

It also asks first. All three calls together usually cost about $0.15, at most about $2.50. Three requests are a small sample, not a measure of accuracy.

## Write a draft assessment

`assess` writes the impact assessment as Markdown, for you to edit and send to the approver. Code writes it from the computed results, so it is complete, and the same input always gives the same document. Import the product data first, as described above.

**From part numbers.** This needs no key and sends nothing. The options for the changes are those of `impact`:

```
python -m change_impact assess --replace WB-4201 WB-4202 --in AS-1100 --output draft-ecr-001.md
```

The document has a summary, the changes, the open questions, points for the approver, and the full lists of affected parts and documents. Part numbers alone give no reason, effectivity or stock instruction, so these are listed as questions. Add the answers to the draft yourself.

**From a written request.** An AI reads the request first. The key, the notice, the question and the costs are those of `read`:

```
python -m change_impact assess --request sample-data/change-requests/ECR-001.md --output draft-ecr-001-request.md
```

If the request is too unclear to find the impact, you still get a document. Its title says that it is incomplete, and it lists the questions for the requester.

**Saving.** `--output` always makes a new file. It never overwrites one, because that could hold your edits: choose another name instead. Without `--output`, the document is printed. To keep it, use `--output` and not `>`: Windows PowerShell changes special characters such as `°` and `Ω` when it redirects output.

**A paragraph worded by AI (optional).** With `--ai-summary`, an AI model adds one paragraph below the fixed summary. The rest of the document stays the same. The command first shows exactly what it will send, and asks:

| | |
|---|---|
| What is sent | The facts of the summary: the changes, the first 10 finished goods, and counts. This is product data: it contains part numbers. No descriptions, titles, paths or text of the request |
| To whom | Anthropic (`api.anthropic.com`), which keeps the data for 30 days |
| Cost | Usually about $0.03, at most about $0.23. These are estimates |
| Checked by code | Each fact is there exactly once and is filled in by code. The words around the facts have no digits, no part numbers, and no word from a list about approval, assurance, negation or quantity. If any check fails, the paragraph is left out |
| Not checked | What the words around the facts mean. They can still mislead, so compare them with the list above the paragraph, which counts if they differ |

If you refuse, or if the call fails, you still get the complete assessment without the paragraph. The tests use hand-written answers: no live check is recorded, so it is not known whether the real model writes useful wording that passes the checks.

The assessment is a draft and not a decision. It does not judge technical risk, and it does not look at parts below a changed part.

## Use the web page

The web page does the same as the commands, in a browser: import the data, describe a change, look at the result, and download the draft assessment.

**1. Start it** in the folder of this README, after the installation above:

```
python -m change_impact serve
```

Open the address it prints, normally `http://127.0.0.1:8000`. If another program uses that port, choose one with `--port 8001`, or a free one with `--port 0`. The page uses `change_impact.db` in the current folder, as the commands do; `--db` chooses another file.

**2. Import the product data.** Choose `parts.csv`, `bom.csv` and `documents.csv` from `sample-data/`, then "Import the three files". If you already did the import above, go on with the next step.

**3. Check a change by part numbers.** This needs no key and sends nothing. For ECR-001, choose "Replace", enter `WB-4201`, `WB-4202` and the assembly `AS-1100`, then "Find what is affected". The result has 3 affected parts and 8 documents. "Download the draft" gives the same file as `assess`.

**4. Or give a written request.** An AI reads it, so this needs the key described in "Read a written change request" and has the same costs. Choose `ECR-001.md` from `sample-data/change-requests/`, or paste its text. Use synthetic data only.

| | |
|---|---|
| When something is sent | Only when you choose "Send" on the page "Check what will be sent". It shows the complete text first |
| Written request | The complete text goes to Anthropic. The product data does not |
| "Add a paragraph worded by AI" | Optional. The facts of the summary go to Anthropic. They contain part numbers |
| Everything else | Stays on this computer |

**5. Stop it** with Ctrl+C in the terminal.

Good to know:

- **Results are lost when the server stops**, and only the 10 newest are kept until then. Download what you need. Imports stay in the database.
- Only this computer can open the page. It has no login, so **anyone who uses this computer at the same time can open it**, see the results, and send texts with your key. Do not run it on a shared computer.
- If the server is ended by force instead of with Ctrl+C, uploaded files can stay in the temporary folder of your system, in a folder named `change-impact-...`.

**Try it without a key.** The demo runs the real page with hand-written answers for the three sample requests, and sends nothing. It uses a new temporary database, so import the sample files first:

```
python scripts/demo_web.py
```

## Checks on GitHub

GitHub runs these checks on every pull request to `main`, again after each new commit there, and on every push to `main`. They are in `.github/workflows/checks.yml`:

| Check | Finds | Runs on |
|---|---|---|
| `pytest` | Broken behaviour | Windows with Python 3.13, and Linux with Python 3.12 |
| `ruff check` | Mistakes in the code | Linux with Python 3.13 |
| `ruff format --check` | Wrongly formatted code | Linux with Python 3.13 |
| `pip-audit` | Packages with a known vulnerability | Linux with Python 3.13 |
| `gitleaks` | Secrets, also in earlier commits | Linux |

Three things they do not do:

- **A failed check does not block a merge by itself.** Look at the result before you merge.
- They leave out the performance tests (`tests/test_performance.py`), because the time limits are for one known computer. **Run these on your computer before each merge**, as shown below.
- They never call the Claude API. The live check (`scripts/live_check.py`) is only for your computer.

### Run the same checks on Windows

You need Python 3.13, and an environment as in step 1 of "Use it": create and activate `.venv`, but do not install yet. These commands install the exact versions that GitHub uses:

```powershell
python -m pip install --constraint requirements-dev.txt pip
python -m pip install --no-deps -r requirements-dev.txt
python -m pip install --no-index --no-build-isolation --check-build-dependencies -e ".[dev]"
```

The last one fails if a package is missing from the list, or differs from `pyproject.toml`. Then run the checks:

```powershell
python -m pytest --ignore=tests/test_performance.py
python -m ruff check .
python -m ruff format --check .
python -m pip_audit --strict --no-deps --disable-pip -r requirements-dev.txt
```

The performance tests, which also show their times:

```powershell
python -m pytest tests/test_performance.py -s
```

`gitleaks` is not a Python package. Download `gitleaks_8.30.1_windows_x64.zip` from its [official release](https://github.com/gitleaks/gitleaks/releases/tag/v8.30.1). Compare the result of `Get-FileHash gitleaks_8.30.1_windows_x64.zip` with the line for this file in `gitleaks_8.30.1_checksums.txt` on the same page. Unpack it outside this folder, and write the path of your `gitleaks.exe` in this command:

```powershell
& "C:\path\to\gitleaks.exe" git .git --gitleaks-ignore-path=.git --ignore-gitleaks-allow --log-opts="--text --diff-merges=first-parent HEAD" --redact --verbose --no-banner
```

It scans only what is committed. The options make it ignore everything in a commit that could exempt a secret: `gitleaks:allow` comments, `.gitleaks.toml`, `.gitleaksignore` and `.gitattributes`. Any exception therefore means changing the command in `checks.yml`, and needs the owner's approval.

### Change a dependency

`requirements-dev.txt` lists every package with its exact version, also those that our packages need themselves.

1. Change the version in `pyproject.toml`, unless only another package needs it.
2. See what the new version needs, here for version 1.2.3 of a package: `python -m pip install --dry-run --ignore-installed "package==1.2.3"`. The last line, "Would install", names every package with its version.
3. Change these lines in `requirements-dev.txt`. Add new packages, and remove those that nothing needs any more. Keep a version that is already listed if it still fits.
4. Run the three installation commands above. If the last one names a missing or different package, correct the list and repeat them. Then run the checks.

### If a security check fails

- **`pip-audit` fails although nothing was changed:** a vulnerability in a listed package became known. Update that package, as described above. If it failed because it could not reach its data source, run it again.
- **`gitleaks` finds a secret:** revoke it first, where it was issued, and create a new one. Deleting it from the files is not enough, because it stays in the history. The check also stays red until the history is cleaned or the owner approves an exception.

## How a feature gets built

1. Describe the feature in `features/NNN-name/request.md`.
2. Open this folder in Claude Code and run `/build-feature NNN-name`.
3. Answer the open questions and approve the spec.
4. Review the result and approve the merge.

| Role | Defined in | Can change |
|---|---|---|
| Orchestrator | `.claude/skills/build-feature` | Status, review records, git branches |
| Requirement analyst | `.claude/agents/requirement-analyst.md` | Spec, tasks, questions |
| Implementer | `.claude/agents/implementer.md` | Code and tests |
| Reviewer | `.claude/agents/reviewer.md` | Nothing: read-only tools |

See `docs/product-brief.md` for the product scope and feature backlog.

## Licence

[MIT](LICENSE). You may use, change and share it, also commercially, if you keep the licence text. It comes without any warranty.
