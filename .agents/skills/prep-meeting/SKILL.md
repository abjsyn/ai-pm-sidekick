---
name: prep-meeting
display_name: "Meeting Prep & Defense Brief"
category: communication
icon: forum
color: text-blue-400
description: >-
  Prepares a 1-page briefing doc before a tough stakeholder review, board meeting, or customer call,
  pulling past decisions, anticipated objections, trade-off options, and talking points.
paths:
  - ".context/*.md"
  - "docs/**/*.md"
requires:
  context_files:
    - ".context/product.md"
    - ".context/decisions.md"
    - ".context/strategy-and-constraints.md"
---

# 🛡️ Meeting Prep & Stakeholder Defense Brief Skill

## Overview & Contexts
Equips PMs with a strict 1-page defense brief grounded in historical Product Decision Records (`decisions.md`) before high-stakes meetings:
- **Executive / Board (`executive`):** ROI, OKR alignment, defensibility, resource allocation.
- **Engineering Architecture (`architecture`):** Tech debt, scalability, schemas, delivery feasibility.
- **Customer / Sales (`sales-customer`):** Contract timelines, tier gating, custom scope pushback.

## 🛠️ Standardized 4-Stage Execution Protocol

### Stage 1: Context Hydration
Ingest [`.context/product.md`](../../.context/product.md) (North Star, OKRs), [`.context/decisions.md`](../../.context/decisions.md) (settled PDRs & rejected alternatives), and [`.context/strategy-and-constraints.md`](../../.context/strategy-and-constraints.md) (capacity, bottlenecks, compliance).

### Stage 2: Socratic Clarifying Gate
Ask 1–2 concise questions if missing: who is in the room (roles/skeptics) and the central proposal or point of contention.

### Stage 3: Deliverable Schema Contract (1-Page Limit)
Synthesize into this compact 1-page format:

```markdown
# 🛡️ Stakeholder Defense Brief: [Topic]
- **Date:** [YYYY-MM-DD] | **Stakeholders:** [Roles] | **Single Objective:** [Firm decision goal]
## ⚡ 60-Second Opening Frame
[Anchor on OKR/North Star commitment and recommended option]
## 🥊 Top 3 Anticipated Hostile Objections
- **Objection:** "[Hostile question]" -> **Flaw:** [Root fallacy] -> **Answer:** [PDR-cited response]
## ⚖️ 3-Option Trade-Off Decision Box & Closing Ask
| Option | Scope & Deliverable | Date / Cost | Strategic Risk & Trade-Off |
- **Closing Ask:** [Binary decision required from the room today]
```

### Stage 4: Knowledge Compounding & `.inbox/` Governance
1. Save brief to `docs/meetings/defense_brief_[meeting_name].md`.
2. **Protected Write-Back:** Post-meeting, stage agreed trade-offs and outcomes for [`.context/decisions.md`](../../.context/decisions.md) via `python3 scripts/manage-inbox.py stage --target .context/decisions.md --skill prep-meeting`.

## 🔄 Suggested Next Skills
- `create-stakeholder-update` (send post-meeting digest) · `refine-user-stories` (adjust sprint scope)
