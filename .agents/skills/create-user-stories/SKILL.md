---
name: create-user-stories
display_name: "INVEST User Stories"
category: specification
icon: splitscreen
color: text-blue-400
description: >-
  Generates user stories adhering to INVEST criteria, Concur format (As a/I want/So that),
  Gherkin Given-When-Then Acceptance Criteria, Fibonacci story points, and Definition of Done across Lean, Standard Agile, and Enterprise modes.
paths:
  - ".context/*.md"
  - "templates/prd/*.md"
  - "templates/user-stories/*.md"
  - "templates/design/*.md"
requires:
  context_files:
    - ".context/product.md"
    - ".context/discovery.md"
    - ".context/conventions.md"
---

# 📖 User Story Generation Skill

## Overview
Decomposes grounded PRDs and validated opportunities into engineering-ready work items adapted to the workspace deliverable tier (`lean`, `standard`, `enterprise`) and `operating_model`, enforcing INVEST criteria and mandatory 4-way Gherkin BDD scenarios.

---

## ⚙️ Supported Deliverable Tiers & BDD Standards
Inherit tier from `.context/harness-config.yaml` (`default_tier`) or PM override:
1. **⚡ Lean Mode (`lean`):** Short narrative + concise bullet acceptance criteria (`templates/user-stories/lean.md`).
2. **🎯 Standard Agile Mode (`standard`)** *(Default)*: Full INVEST validation + Gherkin `Given/When/Then` Acceptance Criteria + sizing + DoD checklist (`templates/user-stories/standard.md`).
3. **🏢 Enterprise Mode (`enterprise`):** Gherkin BDD + RBAC/OIDC security assertions + compliance tags (`[SOC2]`, `[GDPR]`) + telemetry payloads + audit logging (`templates/user-stories/enterprise.md`).

- **Mandatory 4-Way Scenario Coverage (`standard` & `enterprise`):** Every work item includes explicit `Given/When/Then` scenarios covering **(1) Happy Path**, **(2) Boundary/Empty States**, **(3) Negative/Error & Timeout Paths**, and **(4) Asynchronous/Loading States**.

---

## 🛠️ Standardized 4-Stage Execution Protocol

### Step 0: Mechanical Context Pre-Flight Gate (Mandatory)

Before asking questions or drafting, run:
`python3 scripts/verify-context-gate.py --mode pre-skill --skill create-user-stories --context-dir .context`
If `"decision": "block"`, **STOP immediately**, surface `violations`, and offer `/ingest-context` or `/validate-idea`.

### Stage 1: Context Hydration
1. **Harness Config:** Ingest `.context/harness-config.yaml` to retrieve `default_tier` and `operating_model` (`scrum` | `shape-up` | `kanban` | `gist`).
2. **Core Context:** Ingest `.context/product.md` (personas, journeys), `.context/discovery.md` (`OUT-*` outcomes, `OPP-*` evidence), `.context/strategy-and-constraints.md` (Explicit Strategic Non-Goals & ToC bottleneck), `.context/decisions.md` (`PDR-*` rules), `.context/conventions.md` (DoR & Gherkin rules), and `.context/architecture.md` (data models, APIs, auth).
3. **Embedded Codebase Inspection** *(if `mode: embedded`)*: Inspect repository modules (`src/`, `services/`, migrations) so technical tasks reference real code boundaries.

### Stage 2: Front-Door Solution-First Pushback & Epistemic State Ledger
Never slice unvetted wishes directly into sprint tickets:
1. **Solution-First & Non-Goal Cross-Check (Mandatory Before Slicing):**
   - Cross-check the request against `.context/discovery.md` (`OUT-*`/`OPP-*` problem evidence), `.context/strategy-and-constraints.md` (**Explicit Strategic Non-Goals** & ToC bottleneck), and `.context/decisions.md` (`PDR-*`).
   - **Pushback Rule:** If asked to write tickets for a solution-first feature wish lacking a parent PRD or `OUT-*`/`OPP-*` discovery evidence, challenge the premature build jump—ask what validated problem justifies engineering capacity now and recommend [`validate-idea`](../validate-idea/SKILL.md) or [`create-prd`](../create-prd/SKILL.md) first (unless the PM explicitly overrides). Flag any collision with Explicit Non-Goals or settled `PDR-*` rules under `Conflicting`.
2. **Pre-Draft Epistemic State Ledger:**
   Output a concise 4-bucket ledger before slicing stories:
   - **Known:** Verified personas, `OUT-*`/`OPP-*` pains, API endpoints, and DoR rules with exact `.context/` or PRD citations.
   - **Assumed:** Unspecified UI states, error copy, or permission defaults pending confirmation.
   - **Missing:** Blocking behavioral gaps (role boundaries, HTTP error/timeout recovery, empty states, appetite/size limits).
   - **Conflicting:** Contradictions against `.context/strategy-and-constraints.md` non-goals, `.context/decisions.md` PDRs, or `.context/architecture.md` schemas.
3. **Socratic Resolution & Escape Hatch:**
   - If `Conflicting` entries or critical `Missing` gaps exist, **STOP** and ask **2 to 4 sharp clarifying questions** tied directly to those ledger items.
   - If the PM replies *"proceed with assumptions"*, advance to Stage 3 and label every `Assumed` error/state rule explicitly inside the stories' assumptions and acceptance notes.

### Stage 3: Grounded Generation (`operating_model`-Branched)
Generate work items using `templates/user-stories/<mode>.md` (`As a [persona from product.md], I want [action], So that [outcome]`) with complete 4-way Gherkin `Given/When/Then` scenarios (`standard`/`enterprise`), adapting unit framing to `operating_model` from `.context/harness-config.yaml`:
- **`scrum`** *(Default)*: **INVEST Sprint Stories** estimated in **Fibonacci Story Points ($1, 2, 3, 5, 8$)**; split any story $> 5$–$8$ points via SPIDR (`refine-user-stories`) and include Sprint Goal & DoD checklists.
- **`shape-up`**: **Integrated Vertical Scopes** ([`frameworks/operations/shape-up.md`](../../frameworks/operations/shape-up.md)) bounded by the pitch's **Fixed Appetite** (`1-2 wk` or `6 wk`), tagging **Hill Chart** uphill unknowns vs. downhill execution, patched Rabbit Holes, hard No-Gos, and Gherkin `Given/When/Then` proofs per scope.
- **`kanban`**: **Flow-Ready Work Items** ([`frameworks/operations/kanban-continuous-flow.md`](../../frameworks/operations/kanban-continuous-flow.md)) sliced to clear the team's **Service Level Expectation (SLE)** cycle-time bound, specifying Class of Service, WIP pull preconditions, and Gherkin `Given/When/Then` scenarios.
- **`gist`**: **Step-Project Tasks ($\le 2$-week horizon)** ([`frameworks/operations/gist-planning.md`](../../frameworks/operations/gist-planning.md)) ranked by **ICE (Impact, Confidence, Ease)**, pairing Gherkin `Given/When/Then` scenarios with the metric validation gate required to unlock the next Step-Project.

Save the deliverable strictly to `docs/<feature-name>_user_stories.md`.

### Stage 4: Knowledge Compounding (Write-Back)
1. Summarize newly resolved API schemas, data entities, or permission rules discovered while slicing.
2. Prompt: *"Would you like me to update `.context/architecture.md` with these API/data boundaries and stage a decision record in `.context/.inbox/` for `.context/decisions.md`?"*
3. **Persist on Approval:** Update `.context/architecture.md` directly upon confirmation; NEVER overwrite protected files (`product.md`, `strategy-and-constraints.md`, `decisions.md`) directly—stage patches via `python3 scripts/manage-inbox.py stage --target .context/decisions.md --skill create-user-stories` for `/compact-context` review.

### Final Step: Verify-on-Stop Guard
After writing the output Markdown artifact to disk, run:
`python3 scripts/verify-context-gate.py --mode verify-stop --artifact docs/<feature-name>_user_stories.md`
Fix any missing Gherkin `Given/When/Then` scenarios or `[TBD]`/`TODO:` placeholders before finalizing.

---

## 🔄 Flow Handling & Suggested Next Skills
- **Sync to Backlog (`sync-backlog`):** Push verified work items to Jira, GitHub Issues, or Linear.
- **Refine / Docs / Mockup:** Run `refine-user-stories` (SPIDR readiness check), `create-documentation`, or `create-mockup`.
