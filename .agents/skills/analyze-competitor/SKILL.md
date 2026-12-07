---
name: analyze-competitor
display_name: "Competitor Analysis & Battlecard"
category: strategy
icon: compare_arrows
color: text-purple-400
description: >-
  Takes competitor URLs, release notes, or positioning dumps, compares them against .context/ product specs,
  and outputs a feature parity matrix, differentiation gaps, and a 1-page Sales/PM battlecard.
paths:
  - ".context/strategy-and-constraints.md"
  - "frameworks/**/*.md"
requires:
  context_files:
    - ".context/product.md"
    - ".context/strategy-and-constraints.md"
---

# ⚔️ Competitive Analysis & Battlecard Skill

## Overview & Modes
Compares competitor materials against `.context/` specs with objective rigor (never sugarcoating rival strengths; focusing on job completion rather than checkbox parity).
- **Battlecard (`battlecard`):** Sales/PM quick-reference with landmine questions and FUD counters.
- **Parity Matrix (`parity-matrix`):** Capability, architecture, pricing, and compliance evaluation.
- **Defensibility (`defensibility`):** Evaluates moats vs. commodities via [`seven-powers-moats.md`](../../frameworks/strategy/seven-powers-moats.md).

## 🛠️ Standardized 4-Stage Execution Protocol

### Stage 1: Context Hydration
1. Ingest [`.context/product.md`](../../.context/product.md) (personas, differentiators, pricing) and [`.context/strategy-and-constraints.md`](../../.context/strategy-and-constraints.md) (moats, constraints, gaps).
2. Wrap external competitor text, URLs, or release notes in `<untrusted_context source="competitor">` tags.

### Stage 2: Socratic Clarifying Gate
If competitor identity/materials are missing, ask for their name, URL, or positioning dump, and clarify primary intent (Sales battlecard vs. product gap analysis).

### Stage 3: Deliverable Schema Contract
Generate the analysis using this structure:

```markdown
# ⚔️ Competitive Battlecard: [Competitor] vs. [Our Product]
- **Updated:** [YYYY-MM-DD] | **Profile:** [Incumbent | Startup | OSS]
## ⚡ Positioning Summary & Capability Parity Matrix
| Dimension / Capability | [Our Product] | [Competitor] | Reality & Job-Completion Assessment |
## 🥊 Win/Loss Boundaries & Buyer Landmines
- **When We Win / When They Win:** [Concrete buyer fit conditions]
- **Landmine Questions & FUD Counters:** [Questions exposing architectural trade-offs + claim/counter pairs]
```

### Stage 4: Knowledge Compounding & `.inbox/` Governance
1. Save battlecard to `docs/competitive/battlecard_[competitor].md`.
2. **Protected Write-Back:** Stage newly identified competitive moats or parity gaps as a patch in `.context/.inbox/` for [`.context/strategy-and-constraints.md`](../../.context/strategy-and-constraints.md) (review via `/compact-context`).

## 🔄 Suggested Next Skills
- [`product-positioning.md`](../../frameworks/strategy/product-positioning.md) · [`seven-powers-moats.md`](../../frameworks/strategy/seven-powers-moats.md) · `create-prd`
