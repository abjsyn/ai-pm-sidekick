---
name: validate-idea
display_name: "Idea & Hypothesis Validator"
category: ideation
icon: fact_check
color: text-red-400
description: >-
  Validates product ideas, feature concepts, and business hypotheses using
  Strategyzer 4-Risk Analysis, Osterwalder's 44-Experiment Selector, The Mom Test
  customer interview framework, TAM/SAM/SOM market sizing, and Pre-mortem risk identification.
paths:
  - ".context/product.md"
  - ".context/discovery.md"
  - "frameworks/discovery/experiment-selector.md"
  - "frameworks/discovery/assumption-mapping.md"
  - "templates/validation/*.md"
requires:
  context_files:
    - ".context/product.md"
---

# 🧪 Idea & Hypothesis Validation Skill

## Overview
Evaluates product ideas, market opportunities, and unvetted feature requests before engineering investment. Combines Strategyzer 4-Risk scoring, Bland & Osterwalder's 44-experiment catalog, *The Mom Test*, Pre-Mortem failure modes, and a strict Epistemic State Ledger grounded in `.context/`.

---

## ⚙️ Supported Validation Tiers & Template Binding
Bind every validation report to [`templates/validation/idea-validation.md`](../../templates/validation/idea-validation.md) at the `default_tier` depth from `.context/harness-config.yaml` (or explicit PM override):
1. **⚡ Lean Mode (`lean` — Rapid 1-Page Hypothesis Triage):**
   - Condensed [`templates/validation/idea-validation.md`](../../templates/validation/idea-validation.md): Concept Summary, Epistemic State Ledger, Top 3 Dealbreaker Assumptions (`S × U`), 3 Mom Test past-behavior probes, **1 fastest `$0` / $\le 5$-day RAT experiment** from [`frameworks/discovery/experiment-selector.md`](../../frameworks/discovery/experiment-selector.md) with a hard kill threshold, and `GO / PIVOT / NO-GO` signal (omit full TAM/SAM/SOM unless requested).
2. **🎯 Standard Agile Mode (`standard`, Default — Full Evidence & Sequencing Blueprint):**
   - Complete [`templates/validation/idea-validation.md`](../../templates/validation/idea-validation.md): Epistemic State Ledger (citing `.context/discovery.md` `OUT-*`/`OPP-*`), Strategyzer 4-Risk Matrix (flagging scores $\ge 15$ as Dealbreakers), Mom Test probes, bottom-up TAM/SAM/SOM check, 12-month Pre-Mortem, and a **2-to-3 step Osterwalder Experiment Sequencing Chain** (Discovery ➔ Behavioral Validation ➔ Viability Proof) with pass/kill thresholds.
3. **🏢 Enterprise Mode (`enterprise` — Investment Committee & Governance Rigor):**
   - All `standard` sections PLUS unit-economics sensitivity (CAC/LTV/margin bounds in `.context/strategy-and-constraints.md`), Security/Privacy/Compliance feasibility gate (`GDPR`, `SOC2`, data residency, legal sign-off for smoke tests/LOIs), architectural blast-radius check against `.context/architecture.md`, and executive sign-off gates.

---

## 🛠️ Standardized 4-Stage Execution Protocol

### Step 0: Mechanical Context Pre-Flight Gate (Mandatory)

Before asking questions or drafting, run:
`python3 scripts/verify-context-gate.py --mode pre-skill --skill validate-idea --context-dir .context`
If `"decision": "block"` is returned, **STOP immediately**, surface `violations`, and offer `/ingest-context`.

### Stage 1: Context Hydration
1. Ingest `.context/harness-config.yaml` (`mode`, `default_tier`, `operating_model`) and `.context/conventions.md`.
2. Ingest `.context/product.md` (personas, value loops, North Star, OKRs), `.context/discovery.md` (`OUT-*` outcomes, `OPP-*` nodes, Mom Test quotes), `.context/strategy-and-constraints.md` (non-goals, Wardley stage, ToC bottleneck, hard constraints), and `.context/decisions.md` (`PDR-*` commitments).
3. **Embedded Codebase Inspection** *(if `mode: embedded`)*: Read `.context/architecture.md` and inspect relevant modules to verify technical feasibility against real stack limits.

### Stage 2: Epistemic State Ledger & Socratic Gate
Before evaluating or recommending GO/PIVOT/NO-GO, construct a concise pre-draft **Epistemic State Ledger**:
1. **Classify Inputs Strictly Across 4 Buckets:**
   - **Known:** Verified pains, baselines, and constraints with exact citations (e.g., `.context/discovery.md` `OPP-01`, `.context/product.md` OKRs, `.context/decisions.md` `PDR-002`). Never treat unverified opinion or AI plausibility as `Known`.
   - **Assumed:** Working beliefs lacking empirical behavioral proof (default candidates for Zone-1 RAT testing).
   - **Missing:** Blocking evidence gaps (target persona, current workaround spend, fatal `D/V/F/U` risk, budget/timeline).
   - **Conflicting:** Contradictions against `.context/strategy-and-constraints.md` non-goals/bottlenecks or `.context/decisions.md` PDRs.
2. **Socratic Inquiry:** If `Conflicting` entries or critical `Missing` gaps exist, **STOP** and ask **2 to 4 sharp clarifying questions** tied directly to those ledger items (probing concrete past behavior and current workarounds, never hypothetical *"Would you buy?"*).
3. **Fast-Draft Escape Hatch:** If the user replies *"proceed with assumptions"*, advance to Stage 3 and record all `Assumed` beliefs explicitly in Section 2 (`Epistemic State Ledger`) of the report.

### Stage 3: Grounded Generation
Produce the report using [`templates/validation/idea-validation.md`](../../templates/validation/idea-validation.md) at the active tier (`lean`, `standard`, or `enterprise`):
1. Execute `frameworks/discovery/assumption-mapping.md` and `frameworks/discovery/jtbd-and-mom-test.md` to score `D/V/F/U` risks (flagging `S × U >= 15` as Dealbreakers).
2. Execute `frameworks/discovery/experiment-selector.md` to prescribe the tier-appropriate experiment blueprint (1 fastest RAT for `lean`; 2-to-3 step Discovery ➔ Validation chain for `standard`/`enterprise`) with quantitative target metrics and kill thresholds.
3. Issue a decisive **GO**, **PIVOT**, or **NO-GO** signal backed by the Epistemic State Ledger and save to `docs/<feature-name>_idea_validation.md`.

### Stage 4: Knowledge Compounding (`.inbox/` Governance)
1. **Propose Write-Back Updates:** Summarize validated/invalidated assumptions and ask:
   *"Would you like me to append verified evidence to `.context/discovery.md` and stage a Go/Pivot/No-Go PDR patch in `.context/.inbox/` for `.context/decisions.md`?"*
2. **Additive Discovery Logs:** On confirmation, append verified interview notes or test outcomes to `.context/discovery.md`.
3. **Protected Files:** Never overwrite `.context/product.md`, `.context/strategy-and-constraints.md`, or `.context/decisions.md` directly; stage patches via `python3 scripts/manage-inbox.py stage --target .context/<filename>.md --skill validate-idea` for `/compact-context` review.

### Final Step: Verify-on-Stop Guard & Optional `pm-critic` Review
After writing the validation report to disk, run:
`python3 scripts/verify-context-gate.py --mode verify-stop --artifact docs/<feature-name>_idea_validation.md`
Fix any flagged `[TBD]` or `TODO:` markers before finalizing. Optionally invoke `agents/pm-critic.md` on high-stakes bets to audit assumptions against `.context/strategy-and-constraints.md` and `.context/discovery.md`.

---

## 🔄 Flow Handling & Suggested Next Skills
- **If GO**: Run `brainstorm` (solution angles) or `create-prd` (grounded PRD).
- **If PIVOT**: Run `brainstorm` or `apply-framework` (Wardley Mapping / Assumption Mapping).
- **If NO-GO**: Stage a No-Go PDR patch via `.context/.inbox/` for `.context/decisions.md` and inspect another `OPP-*` in `.context/discovery.md`.
