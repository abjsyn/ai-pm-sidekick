---
name: create-prd
display_name: "PRD Generator"
category: specification
icon: description
color: text-amber-500
description: >-
  Generates comprehensive Product Requirements Documents (PRDs) across 3 modes:
  Lean (Startup/MVP), Standard Agile (Growth/Mid-size), and Enterprise (Compliance/Scale).
paths:
  - ".context/*.md"
  - "templates/prd/*.md"
  - "templates/user-stories/*.md"
  - "templates/design/*.md"
requires:
  context_files:
    - ".context/product.md"
    - ".context/discovery.md"
    - ".context/strategy-and-constraints.md"
    - ".context/conventions.md"
---

# 📝 Product Requirements Document (PRD) Skill

## Overview
Translates validated discovery outcomes into unambiguous Product Requirements Documents grounded in `.context/`—challenging unvalidated solution-first requests and adapting delivery structure to both deliverable tier (`lean`, `standard`, `enterprise`) and `operating_model`.

---

## ⚙️ Supported Deliverable Tiers & Quality Standards
Select tier from `.context/harness-config.yaml` (`default_tier`) or PM override:
1. **⚡ Lean Mode (`lean`):** 1-page MVP spec (`templates/prd/lean.md`) covering problem, persona, core scope, and key metrics.
2. **🎯 Standard Agile Mode (`standard`)** *(Default)*: Full PRD (`templates/prd/standard.md`) with OKRs, end-to-end flows, Functional Requirements (`FR-XX`), NFRs, and edge cases.
3. **🏢 Enterprise Mode (`enterprise`):** Full PRD (`templates/prd/enterprise.md`) plus RBAC, security/compliance matrix (SOC2/GDPR), data governance, SLAs, and sign-off gates.

- **Non-Negotiable Standards:** Uniquely numbered `FR-01`..`FR-NN` tagged Must/Should/Could; baseline + target metrics linked to `.context/product.md` OKRs; mandatory negative/error/empty/timeout states; outputs strictly in `docs/` (`ui/specs/` untouched).

---

## 🛠️ Standardized 4-Stage Execution Protocol

### Step 0: Mechanical Context Pre-Flight Gate (Mandatory)

Before asking questions or drafting, run:
`python3 scripts/verify-context-gate.py --mode pre-skill --skill create-prd --context-dir .context`
If `"decision": "block"`, **STOP immediately**, surface `violations`, and offer `/ingest-context` or `/validate-idea`.

### Stage 1: Context Hydration
1. **Harness Config:** Ingest `.context/harness-config.yaml` to retrieve `default_tier`, `operating_model` (`scrum` | `shape-up` | `kanban` | `gist`), and `active_frameworks`.
2. **Core Context:** Ingest `.context/product.md` (personas, value loops, North Star, OKRs), `.context/discovery.md` (`OUT-*` outcomes, `OPP-*` nodes, Mom Test quotes), `.context/strategy-and-constraints.md` (Wardley stage, ToC bottleneck, Explicit Strategic Non-Goals, capacity/compliance limits), `.context/decisions.md` (`PDR-*` commitments), and `.context/conventions.md` (DoR & tier conventions).
3. **Architecture & Embedded Codebase:** Ingest `.context/architecture.md`; if `mode: embedded`, inspect relevant source directories (`src/`, `api/`, `models/`) to align specs with real schemas and endpoints.

### Stage 2: Front-Door Solution-First Pushback & Epistemic State Ledger
Never jump straight from a vague feature prompt into PRD generation:
1. **Solution-First & Non-Goal Cross-Check (Mandatory Before Drafting):**
   - Cross-check the request against `.context/discovery.md` (`OUT-*`/`OPP-*` evidence), `.context/strategy-and-constraints.md` (**Explicit Strategic Non-Goals** & ToC bottleneck), and `.context/decisions.md` (`PDR-*`).
   - **Pushback Rule:** If the prompt is solution-first (*"Build feature X"*) with zero supporting `OUT-*`/`OPP-*` problem evidence in `.context/discovery.md`, do **NOT** rubber-stamp it—challenge the unvalidated premise, ask what observable user struggle or metric gap justifies building it now, and recommend [`validate-idea`](../validate-idea/SKILL.md) first (unless the PM explicitly overrides and accepts logging it as an unvalidated bet). Escalate any collision with Explicit Non-Goals or settled `PDR-*` rules immediately under `Conflicting`.
2. **Pre-Draft Epistemic State Ledger:**
   Output a concise 4-bucket ledger before drafting:
   - **Known:** Verified facts, personas, `OUT-*`/`OPP-*` problems, baselines, and constraints with exact `.context/<file>.md` citations. Never treat assumptions as `Known`.
   - **Assumed:** Unverified beliefs or default behaviors not yet backed by discovery or architecture docs.
   - **Missing:** Blocking gaps for the active tier and `operating_model` (e.g., metric targets, appetite/scope boundaries, error/empty states, compliance scope).
   - **Conflicting:** Contradictions with `.context/strategy-and-constraints.md` non-goals/bottlenecks or `.context/decisions.md` PDRs.
3. **Socratic Resolution & Escape Hatch:**
   - If `Conflicting` entries or critical `Missing` gaps exist, **STOP** and ask **2 to 4 sharp clarifying questions** tied directly to those ledger items before generating the PRD.
   - If the PM replies *"proceed with assumptions"*, advance to Stage 3 and carry every `Assumed` entry verbatim into `## Assumptions & Open Questions` (never presenting `Assumed` claims as `Known` facts).

### Stage 3: Grounded Generation (`operating_model`-Branched)
Populate `templates/prd/<mode>.md`, citing `OUT-*`/`OPP-*` and `.context/` sources while shaping delivery framing to `operating_model` from `.context/harness-config.yaml`:
- **`scrum`** *(Default)*: Structure `FR-01`..`FR-NN` for sprint slicing, incremental milestone releases, Sprint Goal alignment, and Definition of Ready handoff.
- **`shape-up`**: Apply [`frameworks/operations/shape-up.md`](../../frameworks/operations/shape-up.md) pitch framing—state a **Fixed Appetite** (`1-2 wk` Small Batch or `6 wk` Big Batch; fixed time, variable scope), breadboarded core elements, patched **Rabbit Holes**, and explicit **No-Gos** (circuit-breaker default).
- **`kanban`**: Apply [`frameworks/operations/kanban-continuous-flow.md`](../../frameworks/operations/kanban-continuous-flow.md) framing—define **Service Level Expectation (SLE)** flow targets, Class of Service (`Standard`, `Fixed-Date`, `Expedite`), and independently deployable flow slices.
- **`gist`**: Apply [`frameworks/operations/gist-planning.md`](../../frameworks/operations/gist-planning.md) framing—tie Goal metrics to ICE-scored Ideas and scope a time-boxed **Step-Project ($\le 2$ weeks)** with an explicit empirical validation gate before scaling.

Save the completed PRD strictly to `docs/<feature-name>_prd.md` (leaving `ui/specs/` untouched).

### Stage 4: Knowledge Compounding (Write-Back)
1. Summarize newly established product metrics, scope bounds, or architectural/strategic decisions.
2. Ask permission: *"Would you like me to stage updates for `.context/product.md` and `.context/decisions.md` in `.context/.inbox/`?"*
3. **Persist on Approval:**
   - **Additive Discovery Logs:** Append new interview notes or hypothesis test results directly to `.context/discovery.md`.
   - **Protected Strategy & Decision Files:** Never overwrite `.context/product.md`, `.context/strategy-and-constraints.md`, or `.context/decisions.md` directly. Stage proposed patches via `python3 scripts/manage-inbox.py stage --target .context/<filename>.md --skill create-prd` (`YYYYMMDD-HHMMSS-create-prd-<shortid>.md` with `base_sha256`) and review via `/compact-context` or the UI Command Center.

### Final Step: Verify-on-Stop Guard & Optional `pm-critic` Review
After writing the PRD Markdown file to disk, run:
`python3 scripts/verify-context-gate.py --mode verify-stop --artifact docs/<feature-name>_prd.md`
Fix all flagged `[TBD]`, `TODO:`, or missing traceability citations before completing. Offer to invoke `agents/pm-critic.md` on high-stakes PRDs for an isolated adversarial review against `.context/`.

---

## 🔄 Flow Handling & Suggested Next Skills
- **Decompose & Sync**: Break down into work items via `create-user-stories` or sync via `sync-backlog` / `sync-docs-design`.
- **Metrics, Design & Prototype**: Instrument telemetry with `define-metrics-and-experiment`, draft UX specs with `create-design-brief`, or prototype via `create-mockup`.
