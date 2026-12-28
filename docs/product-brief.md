# Product brief

## Problem
When an engineer proposes a change, someone has to work out what else it touches: parent assemblies, finished products, drawings, specs and qualification reports. This is slow by hand, and items get missed. Vague requests make it worse.

## Users
- **Change analyst:** prepares the impact assessment.
- **Change requester:** answers questions about the request.
- **Approver:** reads the assessment and decides. The tool never approves a change.

## MVP
Upload a BOM and an ECR, then get a report with:
1. Affected parts, each with the BOM path that explains why.
2. Affected documents.
3. Missing information, written as questions to the requester.
4. A draft assessment that cites part numbers and document IDs.

Out of scope: writing back to a PLM system, approval workflow, multiple companies, user accounts. Until accounts exist, the app runs on localhost only.

## Architecture
| Step | Done by | Why |
|---|---|---|
| Import and validate data | Code | Must be exact |
| Extract the proposed change from ECR text | LLM, checked against known parts | Input is free text |
| Find affected parts and documents | Code | Must be complete and repeatable |
| Find missing information | Code for required fields, LLM for ambiguity | Needs both |
| Write the draft assessment | Code, from the computed results | Must be complete and repeatable |
| Add one optional paragraph to its summary | LLM, on request, around facts that code fills in and checks | Easier to read |

Default stack: Python, FastAPI, Pydantic, SQLite, pytest, ruff. The LLM sits behind a small interface so tests run without network access. Choose the provider and model in the spec for feature 003.

## Backlog
| ID | Feature | Done when |
|---|---|---|
| 001 | BOM import | Sample files load, bad files give clear errors |
| 002 | Impact engine | Matches the parts and documents in `sample-data/expected/` |
| 003 | ECR reader | Extracts the change and asks about what is missing |
| 004 | Draft assessment | Every claim cites a computed result |
| 005 | Web page | A user can go from upload to report |
| 006 | CI on GitHub | Tests and security scans run on each pull request |

## Owner decisions (2026-12-26)
- **Goal:** finish the whole backlog so that the app works from upload to report.
- **Approvals for 002 to 006:** the owner approves each merge. The orchestrator approves a spec that has no blocking question, and lists its assumptions at the merge gate. Questions where a wrong guess would matter still go to the owner.
- **Impact rule:** confirmed as written in `sample-data/README.md`: every parent up to the finished goods, and the documents linked to those parts or to the changed parts.
- **AI model:** the Claude API, with the owner's own key in a local `.env` file.
