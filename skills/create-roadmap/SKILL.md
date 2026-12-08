---
name: create-roadmap
display_name: "Outcome Roadmap Generator"
category: strategy
icon: timeline
color: text-indigo-400
description: >-
  Transforms BACKLOG.md, .context/discovery.md, and prioritization scores into a stakeholder-ready
  Now / Next / Later or Quarterly OKR Outcome Roadmap.
paths:
  - ".context/strategy-and-constraints.md"
  - "frameworks/**/*.md"
requires:
  context_files:
    - ".context/product.md"
    - ".context/discovery.md"
    - ".context/strategy-and-constraints.md"
---

# 🗺️ Generate Outcome Roadmap Skill

## Overview & Formats
Replaces rigid feature Gantt charts with outcome-anchored horizons grounded in `BACKLOG.md`, `.context/discovery.md`, and prioritization scores (RICE, ICE, WSJF, Opportunity Scoring).
- **Now / Next / Later (`now-next-later`, default):** `Now` (~90% certainty, approved specs) -> `Next` (~60% certainty, shaping/RATs) -> `Later` (~30% certainty, open discovery).
- **Quarterly OKR (`quarterly-okr`):** Quarter-grouped themes tied strictly to measurable OKRs, explicit capacity limits, and dependencies.

## 🛠️ Standardized 4-Stage Execution Protocol

### Stage 1: Context Hydration
Ingest [`.context/product.md`](../../.context/product.md) (North Star, OKRs), [`.context/strategy-and-constraints.md`](../../.context/strategy-and-constraints.md) (bottlenecks, capacity), [`.context/discovery.md`](../../.context/discovery.md) (scored opportunities/RATs), and [`BACKLOG.md`](../../BACKLOG.md).

### Stage 2: Socratic Clarifying Gate
Confirm preferred format (**Now / Next / Later** vs. **Quarterly OKR**) and any non-negotiable contractual or board deadlines.

### Stage 3: Deliverable Schema Contract
Every initiative must state a measurable customer/business outcome (not output-only titles), spec status, and dependencies:

```markdown
# 🗺️ Product Outcome Roadmap — [Product / Horizon]
- **North Star Metric:** [Metric] | **Confidence Gradient:** Now (~90%) -> Next (~60%) -> Later (~30%)
## ⏳ Horizon Breakdown (NOW / NEXT / LATER or Q1 / Q2 / Q3)
- **[Horizon] — [Initiative]:** Outcome: [Target metric delta] | Spec/Status: [`docs/...` / RAT] | Risks/Deps: [Blockers & capacity]
## 📊 Visual Progression
```mermaid
flowchart LR
    NOW["🟢 NOW: [Committed Initiatives]"] --> NEXT["🟡 NEXT: [Shaping & Validation]"] --> LATER["🔵 LATER: [Discovery Bets]"]
```
```

### Stage 4: Knowledge Compounding (Write-Back)
1. Save roadmap to `docs/roadmap/outcome_roadmap_[current_period].md`.
2. On user confirmation, align horizon tags in [`.context/discovery.md`](../../.context/discovery.md) and [`BACKLOG.md`](../../BACKLOG.md); stage any `product.md`, `strategy-and-constraints.md`, or `decisions.md` updates via `python3 scripts/manage-inbox.py stage --target .context/<filename>.md --skill create-roadmap`.

## 🔄 Suggested Next Skills
- `prep-meeting` (executive defense brief) · `create-user-stories` / [`user-story-mapping.md`](../../frameworks/operations/user-story-mapping.md) · [`assumption-mapping.md`](../../frameworks/discovery/assumption-mapping.md)
