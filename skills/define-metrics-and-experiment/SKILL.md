---
name: define-metrics-and-experiment
display_name: "Metrics & Experiment Plan"
category: specification
icon: query_stats
color: text-emerald-400
description: >-
  Defines feature success metrics (North Star, Primary, Guardrail), event tracking taxonomy
  (events + properties), and A/B test or rollout hypotheses before engineering begins building.
paths:
  - ".context/*.md"
  - "templates/prd/*.md"
  - "templates/user-stories/*.md"
  - "templates/design/*.md"
requires:
  context_files:
    - ".context/product.md"
    - ".context/strategy-and-constraints.md"
---

# 📈 Define Metrics & Experiment Plan Skill

## Overview & Scopes
Defines measurable value-action metrics (rejecting vanity metrics), mandatory counter-metric guardrails, event instrumentation taxonomy, and pre-committed decision rules before code is written:
- **Quantitative A/B Experiment:** Sample size, MDE, variants, 95% confidence threshold ($\ge 1,000$ weekly conversions).
- **Phased Canary Rollout:** $10\% \rightarrow 50\% \rightarrow 100\%$ health-gated rollout for 0-to-1 / low-volume B2B features.
- **Event Tracking Dictionary:** `object_action` event schemas and typed payloads (PostHog, Amplitude, Mixpanel, Segment).

## 🛠️ Standardized 4-Stage Execution Protocol

### Stage 1: Context Hydration
Ingest [`.context/product.md`](../../.context/product.md) (North Star, OKRs, baselines), [`.context/strategy-and-constraints.md`](../../.context/strategy-and-constraints.md) (telemetry/privacy limits), and the target PRD in `docs/`.

### Stage 2: Socratic Clarifying Gate
Ask up to 2 targeted questions if ambiguous: (1) primary completed customer value action, (2) counter-metric guardrail against degradation/gaming, and (3) traffic volume for A/B split vs. canary rollout.

### Stage 3: Deliverable Schema Contract
Generate the measurement plan using this structure:

```markdown
# 📈 Measurement & Experiment Plan: [Feature Name]
## 1. 🎯 Metric Hierarchy
| Level | Metric | Definition / Formula | Baseline | Target | Instrument |
| :--- | :--- | :--- | :---: | :---: | :--- |
| **North Star / Primary / Secondary / 🛡️ Guardrails** | [Name] | [Exact formula] | [Val] | [Goal] | [Tool] |
## 2. 📡 Event Dictionary & 3. 🧪 Experiment / Rollout Rules
| Event (`object_action`) | Trigger | Properties & Types | Notes |
- **Mechanism, Hypothesis & Window:** [A/B or Canary %] | [Falsifiable statement] | [Min sample & days]
- **Decision Matrix:** **Ship** [criteria] | **Iterate** [criteria] | **Rollback/Kill** [guardrail breach]
```

### Stage 4: Knowledge Compounding & `.inbox/` Governance
1. Save to `docs/specs/metrics_[feature].md` (or embed in the active PRD in `docs/`).
2. **Protected Write-Back:** Stage newly established metric baselines and OKR targets for [`.context/product.md`](../../.context/product.md) via `python3 scripts/manage-inbox.py stage --target .context/product.md --skill define-metrics-and-experiment`.

## 🔄 Suggested Next Skills
- `create-prd` (embed metrics) · `create-user-stories` (telemetry ACs) · `evaluate-launch` (post-launch review)
