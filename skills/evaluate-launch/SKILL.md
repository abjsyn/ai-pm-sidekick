---
name: evaluate-launch
display_name: "Post-Launch Retrospective"
category: operations
icon: published_with_changes
color: text-cyan-400
description: >-
  Evaluates post-launch performance data against the PRD's original success metrics,
  logs whether the bet succeeded/failed/iterated, and stages lessons learned via .context/.inbox/ for .context/decisions.md.
paths:
  - ".context/*.md"
  - "docs/**/*.md"
requires:
  context_files:
    - ".context/product.md"
    - ".context/decisions.md"
---

# 📊 Post-Launch Impact Retrospective Skill

## Overview & Horizons
Benchmarks observed post-launch telemetry against the original pre-build PRD / `define-metrics-and-experiment` targets (never shifting goalposts), separating **Problem Failure** vs. **Execution Failure** and staging permanent institutional learnings via `.context/.inbox/` for [`.context/decisions.md`](../../.context/decisions.md).
- **Day-14 Canary Check (`day-14`):** Early adoption velocity, error rates, support tickets, and drop-offs.
- **Day-60 OKR Impact (`day-60`):** Sustained retention, North Star lift, unit economics, and expansion.

## 🛠️ Standardized 4-Stage Execution Protocol

### Stage 1: Context Hydration
Ingest the original PRD / metrics spec in `docs/`, [`.context/product.md`](../../.context/product.md) (OKRs/baselines), [`.context/decisions.md`](../../.context/decisions.md) (past PDRs), and observed telemetry or qualitative feedback.

### Stage 2: Socratic Clarifying Gate
If post-launch numbers are incomplete, ask 2 targeted questions on observed Primary/Guardrail metric values and unexpected support spikes, rollbacks, or user friction.

### Stage 3: Deliverable Schema Contract
Generate the retrospective using this structure:

```markdown
# 📊 Post-Launch Retrospective: [Feature Name]
- **Window:** [Day-14 | Day-60 | Dates] | **PRD Ref:** `docs/...` | **Bet Verdict:** [SUCCESS | PARTIAL / ITERATE | FAILED / ROLLBACK]
| Metric Level | Metric | Baseline | PRD Target | Actual | Variance | Verdict |
## 🔍 Root-Cause Attribution & Surprises
- **Outperformed / Missed:** [Observed behavior + Problem vs. Execution Failure diagnosis]
## 🧠 Institutional Lessons (PDR Candidate) & Follow-Up Actions
- [ ] [Permanent learning staged in `.context/.inbox/` for `.context/decisions.md` + next backlog/roadmap actions]
```

### Stage 4: Knowledge Compounding & `.inbox/` Governance
1. Save retrospective to `docs/retrospectives/retro_[feature]_[date].md`.
2. **Protected Write-Back:** Stage the new Product Decision Record (PDR) for [`.context/decisions.md`](../../.context/decisions.md) and updated metric baselines for [`.context/product.md`](../../.context/product.md) via `python3 scripts/manage-inbox.py stage --target .context/<filename>.md --skill evaluate-launch` for `/compact-context` review.

## 🔄 Suggested Next Skills
- `create-stakeholder-update` (broadcast results) · `refine-user-stories` (follow-up iterations) · `create-roadmap` (adjust bets)
