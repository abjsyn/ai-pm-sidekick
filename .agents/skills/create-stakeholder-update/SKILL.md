---
name: create-stakeholder-update
display_name: "Stakeholder Update & Release Notes"
category: communication
icon: campaign
color: text-sky-400
description: >-
  Synthesizes recent changes in BACKLOG.md, .context/decisions.md, and docs/ into tailored communications:
  Executive Weekly Digest, Engineering/Cross-Functional Update, or Customer-Facing Release Notes.
paths:
  - ".context/*.md"
  - "BACKLOG.md"
requires:
  context_files:
    - ".context/product.md"
    - ".context/decisions.md"
---

# 📢 Stakeholder Update & Release Notes Skill

## Overview & Modes
Synthesizes sprint activity, [`BACKLOG.md`](../../BACKLOG.md), [`.context/decisions.md`](../../.context/decisions.md), `docs/`, and recent git commits into honest, audience-tailored updates with clear traceability and actionable asks:
- **Executive Weekly Digest (`executive`):** TL;DR, OKR status, risks/blockers, and explicit decisions needed (`who / what / by when`).
- **Cross-Functional Sync (`cross-functional`):** Shipped tickets, architectural dependencies, DoD completions, and blockers.
- **Customer Release Notes (`release-notes`):** Customer-value highlights, improvements, and bug fixes (zero raw commit noise).

## 🛠️ Standardized 4-Stage Execution Protocol

### Stage 1: Context Hydration
Ingest [`.context/product.md`](../../.context/product.md), [`.context/decisions.md`](../../.context/decisions.md), [`BACKLOG.md`](../../BACKLOG.md), recently updated `docs/` files, and `git log -n 15 --oneline` (if in a git repo).

### Stage 2: Socratic Clarifying Gate
If format is unspecified, ask the user to choose (`Executive Digest`, `Cross-Functional Sync`, or `Customer Release Notes`) and check for unlogged wins or off-tracker blockers.

### Stage 3: Deliverable Schema Contract
Generate the selected format using these compact schemas:

```markdown
# 📊 [Executive Digest | Cross-Functional Sync] — [Date / Sprint]
- **TL;DR & Confidence:** [Shipped milestone] | [🟢 On Track | 🟡 At Risk | 🔴 Blocked]
| Objective / Epic | Status | Metric / DoD Progress | Risks / Dependencies |
- **Critical Asks:** [Owner] to decide [Question] by [Date]

# 🚀 Release Notes: [Product] — [Version / Date]
- **✨ Highlights:** [Feature -> customer benefit & time saved]
- **🛠️ Improvements & 🐛 Fixes:** [Workflow enhancements and resolved user symptoms]
```

### Stage 4: Knowledge Compounding & `.inbox/` Governance
1. Offer to save to `docs/updates/update_[YYYY-MM-DD].md` or `docs/release_notes_[vX.X.X].md`.
2. **Protected Write-Back:** Stage any newly articulated strategic decisions for [`.context/decisions.md`](../../.context/decisions.md) via `python3 scripts/manage-inbox.py stage --target .context/decisions.md --skill create-stakeholder-update`.

## 🔄 Suggested Next Skills
- `sync-docs-design` (publish to Confluence/Notion) · `refine-user-stories` (groom slipped items)
