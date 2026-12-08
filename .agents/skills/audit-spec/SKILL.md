---
name: audit-spec
display_name: "Spec Auditor & Pre-Mortem Critique"
category: specification
icon: fact_check
color: text-rose-400
description: >-
  Audits draft PRDs and User Stories against .context/ single source of truth, flagging scope creep,
  missing edge cases, unvalidated assumptions, and architectural conflicts.
paths:
  - ".context/*.md"
  - "templates/prd/*.md"
  - "templates/user-stories/*.md"
  - "templates/design/*.md"
requires:
  context_files:
    - ".context/product.md"
    - ".context/discovery.md"
    - ".context/decisions.md"
    - ".context/strategy-and-constraints.md"
    - ".context/architecture.md"
    - ".context/conventions.md"
---

# 🧐 Audit Spec & Pre-Mortem Critique Skill

## Overview
Acts as a VP of Product and Staff Engineer auditing draft PRDs, specs, or user stories against `.context/` to expose scope creep, unvalidated assumptions, architectural conflicts, and missing negative flows before sprint commitment.

## 🛠️ Standardized 4-Stage Execution Protocol

### Step 0: Mechanical Context Pre-Flight Gate (Mandatory)
Run: `python3 scripts/verify-context-gate.py --mode pre-skill --skill audit-spec --context-dir .context`
If `"decision": "block"`, **STOP immediately**, surface `violations`, and offer `/ingest-context` or `/validate-idea`.

### Stage 1: Context Hydration
1. Ingest [`.context/product.md`](../../.context/product.md), [`.context/discovery.md`](../../.context/discovery.md), [`.context/decisions.md`](../../.context/decisions.md), [`.context/strategy-and-constraints.md`](../../.context/strategy-and-constraints.md), [`.context/architecture.md`](../../.context/architecture.md), and [`.context/conventions.md`](../../.context/conventions.md).
2. Ingest the target PRD or User Stories draft from `docs/` or the prompt.

### Stage 2: Scope & Mode Gate
1. Confirm target draft is $\ge 50$ words; otherwise request the complete spec or `docs/` path.
2. Ask the user to choose scope: **Standard Spec Audit** (`prd` or `stories` INVEST/Gherkin DoR check) vs. **Pre-Mortem Stress Test** (assuming launch failure via [`pre-mortem-tigers.md`](../../frameworks/operations/pre-mortem-tigers.md)).

### Stage 3: Delegated `pm-critic` Audit & Report Contract
Delegate the 5-point adversarial rubric to the isolated read-only `pm-critic` sub-agent ([`agents/pm-critic.md`](../../agents/pm-critic.md))—or run its 5 checks inline if sub-agent invocation is unavailable—and synthesize into this output schema:

```markdown
# 🧐 Spec Audit: [Document Name]
- **PM Critic Verdict:** [PASS | REVISION REQUIRED | BLOCK]
- **Spec Health Score:** [0–100] (`Completeness /25`, `Edge & Failure States /25`, `Architecture Fit /25`, `Discovery & Strategy Grounding /25`)
## 🚨 Redlines & Concrete Fixes
- [Section / FR-XX]: [Flagged unvalidated leak, non-goal conflict, schema mismatch, or missing error state] -> [Replacement spec or Gherkin Given/When/Then scenario]
## 🐅 Pre-Mortem Matrix (If Selected)
| Bucket | Risk | Failure Mechanism | Mitigation / Escalation |
## ✅ Pre-Sprint Action Checklist
- [ ] [Ordered fixes required before engineering commitment]
```

### Stage 4: Write-Back, `verify-stop` & `.inbox/` Governance
1. Save report to `docs/reviews/audit_[spec_name].md` and run:
   `python3 scripts/verify-context-gate.py --mode verify-stop --artifact docs/reviews/audit_[spec_name].md`
2. Offer to rewrite the draft spec with accepted redlines applied.
3. **Protected Context Write-Back:** Never overwrite `strategy-and-constraints.md` or `decisions.md` directly; stage newly surfaced constraints or risk decisions into `.context/.inbox/` via `python3 scripts/manage-inbox.py stage --target .context/<filename>.md --skill audit-spec` for `/compact-context` review.

## 🔄 Suggested Next Skills
- `refine-user-stories` (SPIDR split) · `create-prd` (apply redlines) · `plan-launch` (when Health Score $\ge 85$)
