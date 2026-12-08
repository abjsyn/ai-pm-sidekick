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
Executes any modular methodology in [`frameworks/`](../../frameworks/) (indexed in [`dist/harness-manifest.json`](../../dist/harness-manifest.json)) against a raw concept, [`BACKLOG.md`](../../BACKLOG.md), PRD in [`docs/`](../../docs/), or delivery bottleneck, enforcing Epistemic State Ledger grounding, anti-gaming rules, and `.inbox/` compounding.

## 📚 Supported Framework Categories

| Category | Directory | Included Frameworks |
| :--- | :--- | :--- |
| **1. Strategy** | [`frameworks/strategy/`](../../frameworks/strategy/) | `wardley-mapping`, `theory-of-constraints`, `working-backwards-prfaq`, `north-star-metric-tree`, `product-positioning`, `seven-powers-moats`, `pricing-and-packaging` |
| **2. Discovery** | [`frameworks/discovery/`](../../frameworks/discovery/) | `opportunity-solution-tree`, `jtbd-and-mom-test`, `assumption-mapping`, `experiment-selector`, `aarrr-and-growth-loops` |
| **3. Prioritization** | [`frameworks/prioritization/`](../../frameworks/prioritization/) | `rice`, `wsjf-cost-of-delay`, `kano-model`, `ice-and-value-effort`, `opportunity-scoring`, `moscow-scope-negotiation` |
| **4. Operations** | [`frameworks/operations/`](../../frameworks/operations/) | `shape-up`, `scrum-sprint-delivery`, `gist-planning`, `user-story-mapping`, `pre-mortem-tigers`, `kanban-continuous-flow` |

## 🛠️ Step-by-Step Execution Workflow

### Step 0: Mechanical Context Pre-Flight Gate (Mandatory)

Before asking questions or scoring, run:
`python3 scripts/verify-context-gate.py --mode pre-skill --skill apply-framework --context-dir .context`
If `"decision": "block"`, **STOP immediately**, surface `violations`, and offer `/ingest-context`.

### 1. Framework Selection & Target Ingestion
- **No Framework Named? Delegate to Dispatcher:** If the PM describes a problem or goal without naming a framework, immediately invoke [`recommend-framework`](../recommend-framework/SKILL.md) (which reads [`dist/harness-manifest.json`](../../dist/harness-manifest.json)) to issue a 4-part Diagnostic Prescription.
- Otherwise confirm the target `<framework-id>` and ingest the target input (prompt, [`BACKLOG.md`](../../BACKLOG.md), or [`docs/`](../../docs/) artifact).

### 2. Context Hydration
- Read [`.context/harness-config.yaml`](../../.context/harness-config.yaml) (`default_tier`, `operating_model`, `active_frameworks`) and the single target file `frameworks/<category>/<framework-id>.md`.
- Ingest its mandatory `.context/` inputs (`product.md`, `discovery.md`, `strategy-and-constraints.md`, `decisions.md`, `architecture.md`, `conventions.md`).

### 3. Epistemic State Ledger & Anti-Gaming Interrogation Gate
1. **Pre-Execution Epistemic State Ledger:** Before scoring or rendering matrices, classify inputs across 4 buckets:
   - **Known:** Verified metrics, outcomes, and constraints with exact `.context/` citations (e.g., `OUT-*`, `OPP-*`, `PDR-*`).
   - **Assumed:** Unverified estimates or unvalidated hypotheses lacking empirical backing.
   - **Missing:** Required framework variables not yet provided (reach baseline, cost of delay, appetite, or evidence strength).
   - **Conflicting:** Contradictions against `.context/strategy-and-constraints.md` non-goals/bottlenecks or `.context/decisions.md` PDRs.
2. **Anti-Gaming Rules:** Cap RICE Confidence $< 80\%$ whenever supporting claims sit in `Assumed` instead of `Known` `.context/discovery.md` evidence; reject OST opportunities phrased as solution wishes.
3. **Socratic Resolution & Escape Hatch:** If `Conflicting` entries or critical `Missing` variables exist, **STOP** and ask 2–4 framework-specific Socratic questions; on *"proceed with assumptions"*, label every `Assumed` input explicitly inside the output tables.

### 4. Methodological Execution & Output Generation
- Execute the framework's formulas, matrices, or causal trees and render the canonical Markdown tables and Mermaid diagrams from Section 4 of the framework file (persisting formal outputs to `docs/<topic>_<framework-id>.md` when saving artifacts).

### 5. Knowledge Compounding & `.inbox/` Governance
- Summarize newly derived insights and ask permission to sync to the framework's `.context/` `write_back_target`.
- **Additive Logs (`discovery.md`, `conventions.md`):** Append confirmed entries cleanly.
- **Protected Files (`product.md`, `strategy-and-constraints.md`, `decisions.md`):** Never overwrite directly; stage proposed patches into `.context/.inbox/` via `python3 scripts/manage-inbox.py stage --target .context/<filename>.md --skill apply-framework` (`YYYYMMDD-HHMMSS-apply-framework-<shortid>.md` with `base_sha256`) for `/compact-context` review.

### Final Step: Verify-on-Stop Guard
When persisting a framework output artifact to disk, run:
`python3 scripts/verify-context-gate.py --mode verify-stop --artifact <path-to-generated-file.md>`
Resolve any flagged `[TBD]` or `TODO:` placeholders before presenting the final response.

## 🔄 Suggested Next Skills
- `create-prd` (draft spec) · `create-user-stories` (slice work items) · `sync-backlog` (export to Jira/GitHub/Linear)
