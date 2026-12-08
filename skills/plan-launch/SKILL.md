---
name: plan-launch
display_name: "GTM Launch Plan"
category: operations
icon: rocket_launch
color: text-amber-500
description: >-
  Generates a tiered launch plan (Tier 1 Major, Tier 2 Standard, Tier 3 Silent) from a PRD,
  including positioning messaging, internal enablement FAQs, rollout checklists, and rollback triggers.
paths:
  - ".context/*.md"
  - "docs/**/*.md"
requires:
  context_files:
    - ".context/product.md"
    - ".context/strategy-and-constraints.md"
---

# 🚀 Plan Go-To-Market (GTM) Launch Skill

## Overview & Launch Tiers
Translates an approved PRD in `docs/` into a Go-To-Market rollout plan aligned with [`product-positioning.md`](../../frameworks/strategy/product-positioning.md), Sales/Support enablement FAQs, readiness checklists, and quantitative rollback triggers:
- **Tier 1 (Major Strategic):** New product or monetization shift—full press, landing page, webinar, Sales/CS training.
- **Tier 2 (Standard Feature):** Significant addition—in-app modal, changelog, KB docs, social announcement.
- **Tier 3 (Silent / Canary):** Infra/perf rollout—internal notes, feature flags, telemetry monitoring only.

## 🛠️ Standardized 4-Stage Execution Protocol

### Stage 1: Context Hydration
Ingest [`.context/product.md`](../../.context/product.md) (personas, value prop, brand voice), [`.context/strategy-and-constraints.md`](../../.context/strategy-and-constraints.md) (positioning pillars, competitive constraints), and the target PRD in `docs/`.

### Stage 2: Socratic Clarifying Gate
Ask the user to confirm **Launch Tier** (`Tier 1`, `Tier 2`, or `Tier 3`) and any target launch dates or external dependencies.

### Stage 3: Deliverable Schema Contract
Generate the launch plan using this structure:

```markdown
# 🚀 GTM Launch Plan: [Feature / Product]
- **Tier:** [Tier 1 | Tier 2 | Tier 3] | **Launch Date:** [YYYY-MM-DD] | **Audience:** [Segment] | **Lead:** [Owner]
## 1. 🧭 Positioning & Proof Points
- **Hook & Value Prop:** [Why now + 10x alternative advantage] | **Proof Points:** [Quantitative metrics]
## 2. 👥 Internal Enablement FAQ & 3. 🗓️ Checklist (`T-2w` / `Launch Day` / `T+1w`)
- **Sales & Support Q&As:** [Pricing/gating, Day-1 error triage, competitor differentiation]
- [ ] [Staging QA, telemetry verified, canary 10%->100%, release notes, Day-14 retro]
## 4. 🛑 Quantitative Circuit Breakers & Rollback Triggers
- **Auto-Abort Thresholds:** [Exact HTTP 5xx %, P95 latency delta, and support/security incident caps]
```

### Stage 4: Knowledge Compounding & `.inbox/` Governance
1. Save launch plan to `docs/gtm/launch_plan_[feature].md`.
2. **Protected Write-Back:** Stage launch dates, positioning copy, and rollback triggers for [`.context/decisions.md`](../../.context/decisions.md) via `python3 scripts/manage-inbox.py stage --target .context/decisions.md --skill plan-launch`.

## 🔄 Suggested Next Skills
- `create-stakeholder-update` (release notes) · `apply-framework` (`pre-mortem-tigers`) · `evaluate-launch` (post-launch retro)
