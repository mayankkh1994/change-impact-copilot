# Change Impact Copilot

Give it a bill of materials (BOM) and an engineering change request (ECR). It finds the affected parts and documents, points out missing information, and drafts an impact assessment for an engineer to review.

It is built by a team of Claude Code agents, defined in `.claude/`. All data in this repo is synthetic.

## Use it

You need Python 3.12 or later. Run every command in the folder of this README.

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
