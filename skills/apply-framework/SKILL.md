---
name: apply-framework
display_name: "Modular Framework Runner"
category: knowledge
icon: hub
color: text-indigo-400
description: >-
  Executes modular strategic, discovery, or prioritization frameworks from frameworks/ over an idea, backlog, or PRD, and synchronizes results back to .context/.
paths:
  - ".context/strategy-and-constraints.md"
  - "frameworks/**/*.md"
requires:
  context_files:
    - ".context/harness-config.yaml"
    - ".context/product.md"
    - ".context/strategy-and-constraints.md"
---

# 🧠 Apply Framework Skill

## Overview
Executes any modular methodology in [`frameworks/`](../../frameworks/) (indexed in [`dist/harness-manifest.json`](../../dist/harness-manifest.json)) against a raw concept, [`BACKLOG.md`](../../BACKLOG.md), PRD in [`docs/`](../../docs/), or delivery bottleneck, enforcing anti-gaming rules and compounding results into `.context/`.

## 📚 Supported Framework Categories

| Category | Directory | Included Frameworks |
| :--- | :--- | :--- |
| **1. Strategy** | [`frameworks/strategy/`](../../frameworks/strategy/) | `wardley-mapping`, `theory-of-constraints`, `working-backwards-prfaq`, `north-star-metric-tree`, `product-positioning`, `seven-powers-moats`, `pricing-and-packaging` |
| **2. Discovery** | [`frameworks/discovery/`](../../frameworks/discovery/) | `opportunity-solution-tree`, `jtbd-and-mom-test`, `assumption-mapping`, `experiment-selector`, `aarrr-and-growth-loops` |
| **3. Prioritization** | [`frameworks/prioritization/`](../../frameworks/prioritization/) | `rice`, `wsjf-cost-of-delay`, `kano-model`, `ice-and-value-effort`, `opportunity-scoring`, `moscow-scope-negotiation` |
| **4. Operations** | [`frameworks/operations/`](../../frameworks/operations/) | `shape-up`, `scrum-sprint-delivery`, `gist-planning`, `user-story-mapping`, `pre-mortem-tigers`, `kanban-continuous-flow` |

## 🛠️ Step-by-Step Execution Workflow

### 1. Framework Selection & Target Ingestion
- **No Framework Named? Delegate to Dispatcher:** If the PM describes a problem or goal without naming a framework, immediately invoke [`recommend-framework`](../recommend-framework/SKILL.md) (which reads [`dist/harness-manifest.json`](../../dist/harness-manifest.json)) to issue a 4-part Diagnostic Prescription.
- Otherwise confirm the target `<framework-id>` and ingest the target input (prompt, [`BACKLOG.md`](../../BACKLOG.md), or [`docs/`](../../docs/) artifact).

### 2. Context Hydration
- Read the single target framework file `frameworks/<category>/<framework-id>.md`.
- Ingest its mandatory `.context/` inputs (`product.md`, `discovery.md`, `strategy-and-constraints.md`, `architecture.md`, `conventions.md`).

### 3. Socratic Interrogation Gate
- Ask the framework's Socratic Questions and enforce anti-gaming checks (e.g., reject $\ge 80\%$ RICE confidence without empirical evidence; reject OST opportunities phrased as solutions). Allow user adjustments or explicit assumption logging.

### 4. Methodological Execution & Output Generation
- Execute the framework's formulas, matrices, or causal trees and render the canonical Markdown tables and Mermaid diagrams specified in Section 4 of the framework file.

### 5. Knowledge Compounding & `.inbox/` Governance
- Summarize newly derived insights and ask permission to sync to the framework's `.context/` `write_back_target`.
- **Additive Logs (`discovery.md`, `conventions.md`):** Append confirmed entries cleanly.
- **Protected Files (`product.md`, `strategy-and-constraints.md`, `decisions.md`):** Never overwrite directly; write a timestamped patch to `.context/.inbox/YYYYMMDD-HHMM-apply-framework.md` with `target: .context/<filename>.md` frontmatter for `/compact-context` review.

## 🔄 Suggested Next Skills
- `create-prd` (draft spec) · `create-user-stories` (slice tickets) · `sync-backlog` (export to Jira/GitHub/Linear)
