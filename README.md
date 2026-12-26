# Change Impact Copilot

Give it a bill of materials (BOM) and an engineering change request (ECR). It finds the affected parts and documents, points out missing information, and drafts an impact assessment for an engineer to review.

It is built by a team of Claude Code agents, defined in `.claude/`. All data in this repo is synthetic.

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
