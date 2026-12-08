---
name: recommend-framework
display_name: "Framework Dispatcher"
category: knowledge
icon: auto_awesome
color: text-emerald-400
description: >-
  Diagnoses PM bottlenecks, uncertainty, or prioritization challenges, recommends the optimal framework & skill with a lightweight alternative and anti-pattern warning, and guides execution.
paths:
  - ".context/strategy-and-constraints.md"
  - "frameworks/**/*.md"
  - "dist/harness-manifest.json"
requires:
  context_files:
    - ".context/harness-config.yaml"
    - ".context/product.md"
---

# 🧭 Framework Dispatcher & Recommendation Skill

## Overview
Diagnoses PM uncertainty, prioritization friction, or delivery bottlenecks and prescribes the best-fit framework, a 15-minute lightweight alternative, and an anti-pattern warning without reading all 24 framework specs upfront.

## ⚙️ Framework Decision Categories

| Category | Core Problem Space | Representative Frameworks |
| :--- | :--- | :--- |
| **Strategy** | Build-vs-buy, bottlenecks, pricing, positioning, moats, NSM | `wardley-mapping`, `theory-of-constraints`, `working-backwards-prfaq`, `north-star-metric-tree`, `product-positioning`, `seven-powers-moats`, `pricing-and-packaging` |
| **Discovery** | Unvalidated ideas, interview hygiene, growth leaks | `opportunity-solution-tree`, `jtbd-and-mom-test`, `assumption-mapping`, `experiment-selector`, `aarrr-and-growth-loops` |
| **Prioritization** | Backlog ranking, cost of delay, delighters, scope cuts | `rice`, `wsjf-cost-of-delay`, `kano-model`, `ice-and-value-effort`, `opportunity-scoring`, `moscow-scope-negotiation` |
| **Operations** | Delivery cadence, appetites, failure simulation, flow | `shape-up`, `scrum-sprint-delivery`, `gist-planning`, `user-story-mapping`, `pre-mortem-tigers`, `kanban-continuous-flow` |

## 🛠️ Step-by-Step Diagnostic Protocol

### Step 1: Hydrate Context & Pre-Compiled Manifest Metadata
1. Read [`.context/harness-config.yaml`](../../.context/harness-config.yaml) (`mode`, `default_tier`, `operating_model`, `active_frameworks`) and [`.context/product.md`](../../.context/product.md) (stage, target outcomes).
2. Read the pre-compiled `frameworks[]` registry in [`dist/harness-manifest.json`](../../dist/harness-manifest.json) (`id`, `name`, `category`, `problem_signatures`, `best_for_stage`, `data_maturity_required`, `when_not_to_use`, `paired_skills`, `write_back_target`) instead of parsing all 24 [`frameworks/`](../../frameworks/) files upfront. *(Fall back to scanning `frameworks/*/*.md` only if the manifest is missing; read only the chosen framework file after selection.)*

### Step 2: Diagnostic Clarification Gate
If **Product Stage** (`0-to-1` vs `growth/scale`), **Data Maturity** (analytics/interviews vs intuition), or **Time Horizon** (this sprint vs quarterly strategy) is ambiguous, ask **1–2 concise multiple-choice questions**.

### Step 3: Diagnostic Prescription Schema Contract
Match against `problem_signatures`, `best_for_stage`, `data_maturity_required`, and `when_not_to_use`, then output using this structure:

```markdown
### 🩺 Product Diagnostic Prescription
1. 🏆 **Best-Fit:** [Framework Name] (`frameworks/<cat>/<id>.md`) | **Paired Skill:** `/<skill>` | **Why:** [Link user bottleneck to model] | **Run:** `/apply-framework framework=<id>`
2. ⚡ **15-Min Lightweight Alternative:** [Low-friction heuristic + framework path]
3. ⚠️ **Anti-Pattern Warning (Avoid `<misfit-id>`):** [Reason from `when_not_to_use`—e.g., false precision without data]
👉 **Reply `'1'` to run [Best-Fit], or `'2'` for [Lightweight Alternative].**
```

### Step 4: Dynamic Execution
- **On `'1'`:** Read the single selected `frameworks/<cat>/<id>.md` file and invoke [`apply-framework`](../apply-framework/SKILL.md) (or its paired skill).
- **On `'2'`:** Immediately execute the lightweight alternative.
