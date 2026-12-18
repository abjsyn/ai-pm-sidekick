# 📘 AI-Powered Software Development Lifecycle (AI-SDLC) Playbook

> **The Operational Guide for Modern Product Management: From Messy Customer Discovery to Codebase-Grounded Execution.**

---

## 📑 Table of Contents
1. [Executive Summary & Mental Model](#1-executive-summary--mental-model)
2. [Quickstart Onboarding](#2-quickstart-onboarding)
3. [Workflow A: Standalone PM Command Center (Product-Led & Non-Technical PMs)](#3-workflow-a-standalone-pm-command-center)
4. [Workflow B: Embedded Codebase Harness (Technical PMs & Full-Stack Leads)](#4-workflow-b-embedded-codebase-harness)
5. [How to Add a New Framework in 2 Minutes](#5-how-to-add-a-new-framework-in-2-minutes)
6. [Context Hygiene & Long-Term Memory Governance](#6-context-hygiene--long-term-memory-governance)
7. [Cross-Tool Operations Matrix](#7-cross-tool-operations-matrix)

---

## 1. Executive Summary & Mental Model

Traditional product management tools suffer from two crippling failure modes:
1. **The Feature Factory Anti-Pattern**: Brainstorms and PRDs disconnected from business bottlenecks, strategic evolution, and verified customer struggle.
2. **Context Contamination & Hallucination**: AI assistants inventing imaginary APIs, ignoring real architectural constraints, or confusing internal UI instructions with user product requirements.

**AI PM Sidekick** solves this by establishing a **dual-mode operational harness** powered by a persistent, version-controlled **Product Knowledge Core (`.context/`)** and an extensible **Modular Framework Engine (`frameworks/`)**.

```mermaid
flowchart TD
    subgraph Core ["🧠 Product Knowledge Core (.context/)"]
        direction TB
        CFG[harness-config.yaml]
        PROD[product.md<br/>Vision, Personas & OKRs]
        DISC[discovery.md<br/>OST, Mom Test, JTBD]
        STRAT[strategy-and-constraints.md<br/>Wardley Map & Bottleneck]
        ARCH[architecture.md<br/>Tech Stack, APIs & Models]
        CONV[conventions.md<br/>DoR, Tier Rules, BDD]
        DEC[decisions.md<br/>Product Decision Log]
        INBOX[.inbox/<br/>Human-Gated Patch Staging]
    end

    subgraph Modes ["⚙️ Dual Operating Modes"]
        MODE_A["🚀 Standalone Mode<br/>(PM Command Center GUI)"]
        MODE_B["💻 Embedded Mode<br/>(Integrated in Code Repository)"]
    end

    subgraph Gate ["🛡️ The 4-Stage Socratic Execution Gate"]
        S1["Stage 1: Context Hydration<br/>Read .context/ & manifest"]
        S2["Stage 2: Socratic Clarifying Gate<br/>Halt & ask 2-4 sharp questions"]
        S3["Stage 3: Grounded Generation<br/>Apply frameworks & tier standards"]
        S4["Stage 4: Knowledge Compounding<br/>Write discoveries back to .context/"]
        S1 --> S2 --> S3 --> S4
    end

    Modes --> Gate
    Core <--> Gate
```

### The 4-Stage Socratic Execution Gate
Every generative skill in this harness strictly follows a non-negotiable 4-stage protocol:
1. **Context Hydration**: The agent reads `.context/harness-config.yaml`, `.context/product.md`, `.context/conventions.md`, and active domain files. It never drafts in a vacuum.
2. **Socratic Clarifying Gate**: If critical inputs are missing, vague, or contradictory, the agent **pauses** and asks 2 to 4 concrete clarifying questions. Users who want immediate speed can say *"proceed with assumptions"*, which explicitly documents those working assumptions.
3. **Grounded Generation**: Output is drafted to the requested tier (`lean`, `standard`, or `enterprise`) and filtered through the chosen lens in `frameworks/`.
4. **Knowledge Compounding (Write-Back & Memory Inbox)**: Additive evidence updates `.context/discovery.md` and `BACKLOG.md`, while proposed changes to protected files (`product.md`, `strategy-and-constraints.md`, `decisions.md`) are staged in `.context/.inbox/` (`python3 scripts/manage-inbox.py stage`) for human review and SHA-256 conflict-checked merging via `/compact-context`.

---

## 2. Quickstart Onboarding

Get up and running in under 2 minutes—either by installing **AI PM Sidekick as a native plugin** (recommended) or running directly from a local clone.

### Step 0 (Recommended): Install as a Native Plugin
Install Sidekick once so its 26 skills, 24 frameworks, 2 isolated sub-agents, and lifecycle hooks are available in any repository without copying harness files into your project:

```bash
# Claude Code (CLI or /plugin inside an interactive session):
claude plugin marketplace add abjsyn/ai-pm-sidekick
claude plugin install ai-pm-sidekick@ai-pm-sidekick

# Google Antigravity (agy CLI):
agy plugin install https://github.com/abjsyn/ai-pm-sidekick

# Cursor IDE:
# Install via Cursor -> Customize / Plugins, or clone/symlink into ~/.cursor/plugins/local/ai-pm-sidekick
```

### Step 1: Initialize the Workspace Harness
Run the zero-dependency Python initialization script (pass `--workspace /path/to/your-project` or run directly from your project root so user deliverables stay isolated from the read-only plugin directory):

```bash
# Option A: Standalone PM Command Center with browser GUI:
python3 scripts/init-workspace.py --mode standalone --open

# Option B: Standalone workspace without launching web server:
python3 scripts/init-workspace.py --mode standalone --no-gui

# Option C: Embedded in an existing codebase (auto-scans package.json, pyproject.toml, Cargo.toml, go.mod, Docker):
python3 scripts/init-workspace.py --workspace /path/to/my-application --mode embedded --tier standard
```

### Step 2: Configure External MCP Integrations
Connect your tool ecosystem (Atlassian Jira/Confluence, Linear, GitHub Issues, Figma, Miro, Notion, Google Stitch):

```bash
# Launch interactive terminal setup wizard (supports --workspace <dir>):
python3 scripts/setup-mcp.py --interactive

# Check connection readiness and safe ${VAR} credential placeholders:
python3 scripts/setup-mcp.py --check

# Export configs across all AI environments (.agents, .claude, .cursor, root):
python3 scripts/setup-mcp.py --target all
```

### Step 3: Export Multi-Tool Adapters & Plugin Manifests (Contributors)
When modifying canonical `skills/`, `frameworks/`, or `agents/`, compile all runtime adapters, plugin manifests, and the UI manifest:

```bash
python3 scripts/export-skills.py
```

This single command automatically compiles and validates:
- **Multi-Provider Plugin Manifests**: `plugin.json`, `.antigravity-plugin/plugin.json`, `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`, `.cursor-plugin/plugin.json`, `mcp_config.json`, `hooks.json` (AGY), `.claude/hooks.json` (Claude Code), and `.cursor/hooks.json` (Cursor).
- **Google Antigravity / Gemini**: Native skills in `.agents/skills/`, sub-agents in `.agents/agents/` & `.gemini/agents/`, native lifecycle hooks in `hooks.json`, and root `AGENTS.md`.
- **Cursor IDE**: Scoped rules in `.cursor/rules/*.mdc`, lifecycle hooks in `.cursor/hooks.json`, and global instructions in `.cursorrules`.
- **Claude Code**: Slash commands in `.claude/commands/*.md`, sub-agents in `.claude/agents/*.md`, lifecycle hooks in `.claude/hooks.json` & `.claude/settings.json`, and `CLAUDE.md`.
- **Mistral Vibe**: Post-turn lifecycle hook in `.vibe/hooks.toml`.
- **Universal Prompt Bundle**: `dist/pm_sidekick_system_prompt.md` for ChatGPT, Claude Projects, or Gemini Web.
- **GUI Manifest**: `dist/harness-manifest.json` for live dynamic sidepanel navigation.

---

## 3. Workflow A: Standalone PM Command Center

**Ideal for**: Product-led PMs, Group PMs, Founders, and Strategy Leads operating independently of immediate repository code.

```mermaid
sequenceDiagram
    autonumber
    actor PM as Product Manager
    participant UI as PM Command Center
    participant Ingest as /ingest-context
    participant Fw as /apply-framework
    participant Val as /validate-idea
    participant PRD as /create-prd & /create-mockup
    participant Stories as /create-user-stories
    participant Sync as MCP Sync (Jira/Linear/GitHub/Confluence/Notion)

    PM->>Ingest: Paste customer interview notes or Slack dumps
    Ingest->>UI: Filter through Mom Test & update .context/discovery.md
    PM->>Fw: Run Opportunity Solution Tree (OST) or Wardley Mapping
    Fw->>UI: Link Desired Outcomes to Opportunities & write back
    PM->>Val: Validate high-risk hypothesis (Strategyzer 4-Risk)
    Val->>UI: Generate pre-mortem & go/no-go score
    PM->>PRD: Generate PRD (Lean/Standard/Enterprise) & interactive wireframe
    PRD->>UI: Output PRD in docs/ and HTML prototype in mockups/
    PM->>Stories: Break down into INVEST stories with Given/When/Then AC
    Stories->>UI: Output stories with Fibonacci points & DoD
    PM->>Sync: One-click export to Jira, Linear, GitHub, Confluence, Notion, Miro, Figma
```

### Step-by-Step Walkthrough

#### 1. Ingest Raw Discovery Notes (`/ingest-context`)
Paste raw customer interview transcripts, win/loss sales debriefs, or unstructured stakeholder Slack threads.
- **What happens**: The agent applies The Mom Test filter (extracting verifiable past behavior, real spend, and active workarounds while discarding polite hypothetical praise), delegating large raw transcripts (> 2,000 words) to the isolated `discovery-synthesizer` sub-agent.
- **Result**: Structured outcomes and pain points are routed into `.context/discovery.md`, while proposed shifts to protected files (`product.md`, `strategy-and-constraints.md`, `decisions.md`) are staged in `.context/.inbox/` for review via `/compact-context`.

#### 2. Strategic & Opportunity Mapping (`/apply-framework`)
Do not jump straight to building features. Frame the problem first:
```bash
/apply-framework
# Target: .context/discovery.md
# Framework: opportunity-solution-tree
```
- **What happens**: The agent builds an OST linking Business Outcomes $\rightarrow$ Customer Opportunities $\rightarrow$ Candidate Solutions $\rightarrow$ Fastest Assumption Tests.
- **Alternative**: Run `wardley-mapping` to evaluate whether components belong in Genesis, Custom, Product, or Utility, enforcing Build-vs-Buy discipline.

#### 3. Hypothesis & Market Risk Validation (`/validate-idea`)
Pressure-test candidate concepts against Strategyzer's 4 Core Risks:
- **Desirability**: Do customers genuinely care?
- **Feasibility**: Can our engineering team deliver it?
- **Viability**: Does the unit economics model scale?
- **Usability**: Can the target persona adopt it without friction?
- **Pre-mortem**: Pinpoints 3 realistic ways this initiative could fail before a single line of code is written.

#### 4. Specification & Clickable Prototyping (`/create-prd` & `/create-mockup`)
Draft the definitive Product Requirements Document:
```bash
/create-prd
# Choose Mode: lean | standard | enterprise
# Feature: Team Workspace Billing Controls
```
- The agent halts at the **Socratic Clarifying Gate** to resolve edge cases (e.g., handling mid-cycle seat additions or invoice defaults).
- Once confirmed, the PRD is generated in `docs/` adhering to the chosen tier.
- Pair immediately with `/create-mockup` to create a self-contained, clickable HTML wireframe with Tailwind CSS in `mockups/`.

#### 5. Engineering Story Breakdown & Refinement (`/create-user-stories` & `/refine-user-stories`)
Transform the approved PRD into backlog-ready sprint stories:
- Formats in INVEST-compliant user stories (`As a... / I want... / So that...`).
- Generates Gherkin BDD Acceptance Criteria (`Given [precondition] / When [action] / Then [observable result]`).
- Assigns Fibonacci story points ($1, 2, 3, 5, 8$) and Definition of Done (DoD).
- Run `/refine-user-stories` to detect ambiguity, apply SPIDR story splitting, and verify the Grooming Readiness Score reaches $\ge 85\%$.

#### 6. Backlog Prioritization (`/apply-framework`)
Prioritize your candidate backlog using mathematical or qualitative models:
- **RICE Scoring**: $\frac{\text{Reach} \times \text{Impact} \times \text{Confidence}}{\text{Effort}}$ with anti-gaming confidence controls.
- **WSJF**: $\frac{\text{Cost of Delay}}{\text{Job Size}}$ for maximum economic flow velocity.
- **Kano Model**: Prune indifferent features while balancing Must-be, Performance, and Delighters.

#### 7. Multi-System Production Sync
Publish with zero manual copy-pasting:
- `/sync-backlog`: Create Epics, cycles, and user stories with Gherkin acceptance criteria in **Jira**, **GitHub Issues**, or **Linear**, and pull triage/backlog queues locally.
- `/sync-docs-design`: Publish PRDs and specs to **Confluence** or **Notion**, push design briefs and WCAG specs to **Figma**, and export brainstorm stickies and OST diagrams to **Miro**.

---

## 4. Workflow B: Embedded Codebase Harness

**Ideal for**: Technical PMs, Staff/Principal Engineers, and Full-Stack Tech Leads operating directly inside a Git repository.

```mermaid
flowchart LR
    REPO["📦 Codebase Repo"] -->|Scan Manifests| INIT["init-workspace.py --mode embedded"]
    INIT --> ARCH[".context/architecture.md<br/>Live Schemas, Tech Stack & APIs"]
    ARCH --> PRD["/create-prd<br/>Feasibility Grounded"]
    PRD --> TEST["Edge-Case & DB Feasibility Check"]
    TEST --> STORIES["/create-user-stories<br/>Schema-Aligned BDD"]
    STORIES --> GH["/sync-backlog<br/>Push Jira / GitHub / Linear"]
```

### Step-by-Step Walkthrough

#### 1. Initialize the Harness in Your Repository
Install AI PM Sidekick as a plugin (Claude Code, Antigravity `agy`, or Cursor) and initialize `.context/` inside your software repository:
```bash
cd /path/to/my-application
python3 <plugin-or-clone-dir>/scripts/init-workspace.py --mode embedded
```
*(Or pass `--workspace /path/to/my-application` from anywhere without changing directories.)*
- **What happens**: The script scans the repo root for manifest files (`package.json`, `pyproject.toml`, `requirements.txt`, `Pipfile`, `Cargo.toml`, `go.mod`, `Dockerfile`, `docker-compose.yml` / `compose.yaml`).
- It extracts detected runtimes, frameworks (e.g., Next.js, FastAPI, PostgreSQL), test runners, and top-level directories, pre-populating `.context/architecture.md` inside your workspace while leaving the plugin installation completely untouched.

#### 2. Live Architectural Grounding
When running `/create-prd` or `/create-documentation`, the agent reads `.context/architecture.md`:
- Technical feasibility is verified *during* drafting: the agent checks whether proposed features fit current data models and API endpoints.
- Avoids drafting PRDs that demand architectural overhauls without explicit flagging.
- Non-functional requirements (rate limits, p99 latency SLAs, database indexing, auth middleware) are automatically embedded.

#### 3. Schema-Aligned User Stories
When breaking down features with `/create-user-stories`:
- Acceptance criteria cite real database fields and API status codes (`Given authenticated user with org_role: admin... When POST /api/v1/workspaces... Then returns 201 Created`).
- Definition of Done incorporates real test suites (e.g., `pytest`, `npm test`, `playwright`, database migrations).

#### 4. Native GitHub, Jira & Linear Engineering Handoff (`/sync-backlog`)
Push sprint deliverables directly to your issue tracker:
- Run `/sync-backlog` to export refined user stories as Jira tickets, GitHub Issues, or Linear issues with milestone/epic/cycle assignments, difficulty labels (`tier:lean`, `points:5`), and task checklists.
- Bi-directionally pull open issues back into `BACKLOG.md` to run `/apply-framework` prioritization during sprint grooming.

---

## 5. How to Add a New Framework in 2 Minutes

The framework engine is 100% modular and decoupled from skill logic. You can add any strategy, discovery, or prioritization model in under 2 minutes.

### The 5-Part Framework Schema
Create a new Markdown file in the appropriate directory:
- `frameworks/strategy/<framework-name>.md`
- `frameworks/discovery/<framework-name>.md`
- `frameworks/prioritization/<framework-name>.md`
- `frameworks/operations/<framework-name>.md`

Every framework file must include the standardized diagnostic YAML frontmatter followed by the 5-part body structure:

```markdown
---
id: <framework-id>
name: <Framework Display Name>
category: strategy | discovery | prioritization | operations
problem_signatures:
  - "<Real-world PM pain point 1>"
  - "<Real-world PM pain point 2>"
best_for_stage:
  - 0-to-1
  - growth
data_maturity_required: low | medium | high
when_not_to_use:
  - "<Explicit anti-pattern where this framework fails>"
paired_skills:
  - create-prd
  - validate-idea
write_back_target: .context/<target-file>.md
---

# 🏷️ [Category] Framework: [Framework Display Name]

## 1. 🧠 Mental Model & Trigger Conditions
### Theoretical Foundation
[Who invented it, core principles, and the key mental model]

### Primary Purpose
[1-2 sentences on what failure mode this framework prevents]

### Trigger Conditions
[Bullet list of when a PM should reach for this framework]

---

## 2. 📥 Required `.context/` Inputs & Socratic Questions
### Mandatory Context Inputs
- [`.context/product.md`](../../.context/product.md): [Required fields]
- [`.context/strategy-and-constraints.md`](../../.context/strategy-and-constraints.md): [Required fields]

### Socratic Inquiry
[2-4 sharp, probing questions the agent must ask before running the model]

---

## 3. ⚙️ Step-by-Step Execution & Scoring Rubric
### Step 1: [Initial Step]
### Step 2: [Scoring / Evaluation / Classification]
### Step 3: [Edge Cases & Anti-Gaming Rules]

---

## 4. 📊 Output Format
[Markdown table schema or Mermaid diagram format]

---

## 5. 💾 `.context/` Write-Back Target
[Specify which file in .context/ is updated and the exact markdown section to update]
```

### Deploying the New Framework
Once your file is saved, run:
```bash
python3 scripts/export-skills.py
```
**Done!** The exporter will automatically:
1. Index the new framework in `dist/harness-manifest.json`.
2. Add the framework to `dist/pm_sidekick_system_prompt.md`.
3. Make it immediately available to `/apply-framework` and the web GUI.

---

## 6. Context Hygiene & Long-Term Memory Governance

Large Language Models degrade significantly when bombarded with stale documentation, circular changelogs, and 10,000-line context dumps. AI PM Sidekick implements strict **Context Hygiene Rules**:

```
                       THE CONTEXT CEILING
┌────────────────────────────────────────────────────────┐
│  .context/*.md files: Max 300 lines (~4,000 tokens)    │
│  Protected updates staged in .context/.inbox/ first    │
└────────────────────────────────────────────────────────┘
                           │
                           ▼
┌────────────────────────────────────────────────────────┐
│  Merge & compact via /compact-context                  │
│  Old PRDs & Specs move to: docs/archive/               │
└────────────────────────────────────────────────────────┘
```

### The 5 Golden Hygiene Rules

1. **The 300-Line / 4,000-Token Soft Ceiling & `/compact-context`**:
   - Every file in `.context/` (`product.md`, `discovery.md`, `strategy-and-constraints.md`, `architecture.md`, `conventions.md`, `decisions.md`) is monitored against a **300-line / 4,000-token** soft ceiling by `scripts/verify-context-gate.py`.
   - When files exceed the ceiling or patches await review in `.context/.inbox/`, run `/compact-context` to merge approved SHA-256-verified patches and summarize older entries while preserving schemas and immutable PDRs.

2. **Zero Context Contamination (Internal UI vs User Product)**:
   - **Internal Sidekick UI Specs (`ui/specs/`) and Views (`ui/views/`)**: Reserved strictly for the Sidekick's own frontend screens. Never reference them when drafting user product PRDs.
   - **User Product Artifacts (`docs/` and `mockups/`)**: All product manager deliverables belong exclusively in `docs/` (PRDs, specs, stories) and `mockups/` (wireframes, prototypes).

3. **Human-Gated Protected Files & Append-Only Decision Log (`.context/.inbox/`)**:
   - Protected files (`product.md`, `strategy-and-constraints.md`, `decisions.md`) are never overwritten silently by skills or sub-agents; proposed updates are staged via `python3 scripts/manage-inbox.py stage` into `.context/.inbox/`.
   - Never rewrite historical product decisions in `decisions.md`; append immutable PDR records (`Date | Decision | Rationale | Alternatives Rejected | Impacted OKRs`) via reviewed inbox patches.

4. **Archiving Superseded Specs**:
   - When a feature is shipped and verified in production, move its PRD from `docs/` to `docs/archive/YYYY-QX-feature-name.md`.
   - Distill the final data schema into `.context/architecture.md` and retire the temporary specification from the active context.

5. **Anti-Hallucination Triangulation**:
   - If a proposed feature contradicts a constraint in `.context/strategy-and-constraints.md` or `.context/conventions.md`, the agent is instructed to **raise a blocker**, not quietly generate fantasy specs.

---

## 7. Cross-Tool Operations Matrix (All 26 Canonical Skills)

| Command / Tool | Category | Input Sources | Primary Output Target | Write-Back / Sync Destination |
| :--- | :--- | :--- | :--- | :--- |
| `/gui-run` | GUI | `.env`, `dist/harness-manifest.json`, `.context/` | Web GUI (`localhost:3000`) | Workspace `.env` & `.context/harness-config.yaml` |
| `/ingest-context` | Knowledge | Raw notes, transcripts, Slack dumps, MCP pages | Structured summary | `.context/discovery.md`, staged `.context/.inbox/` patches |
| `/compact-context` | Knowledge | `.context/.inbox/*.md`, `.context/*.md` | Merged & compacted `.context/` files | `.context/product.md`, `strategy-and-constraints.md`, `decisions.md` |
| `/apply-framework` | Knowledge | `frameworks/`, `.context/`, ideas, PRDs | Strategy / Priority Matrix (`docs/`) | `.context/discovery.md`, staged `.context/.inbox/` patches |
| `/recommend-framework` | Knowledge | Bottleneck description, `.context/`, `frameworks/` | Diagnostic recommendation & anti-patterns | Active framework selection for `/apply-framework` |
| `/validate-idea` | Ideation | Raw concepts, hypotheses, `.context/discovery.md` | 4-Risk & Experiment Validation Brief (`docs/`) | `.context/discovery.md`, staged `.context/.inbox/` PDR |
| `/brainstorm` | Ideation | Problem statement, `.context/product.md`, `discovery.md` | SCAMPER / HMW / 6-Hats Opportunity Doc (`docs/`) | `.context/discovery.md`, Miro sticky notes |
| `/prepare-user-interview` | Discovery | Target persona, hypothesis, `.context/discovery.md` | Mom Test Interview Guide & Screener (`docs/research/`) | Assumption probes linked to `.context/discovery.md` |
| `/triage-feedback` | Discovery | Support tickets, NPS verbatims, call notes | Clustered Feedback Ledger (`docs/discovery/`) | Opportunity evidence counts in `.context/discovery.md` |
| `/analyze-competitor` | Strategy | Competitor URLs, release notes, `.context/` | Parity Matrix & 1-Page Battlecard (`docs/competitive/`) | Staged positioning patch in `.context/.inbox/` |
| `/create-roadmap` | Strategy | `BACKLOG.md`, `.context/discovery.md`, scores | Now/Next/Later or Quarterly OKR Roadmap (`docs/roadmap/`) | `BACKLOG.md`, staged `.context/.inbox/` strategy patch |
| `/create-prd` | Specification | Validated opportunities, `.context/` | Tiered PRD (`docs/`) | Staged PDR patch in `.context/.inbox/` |
| `/audit-spec` | Specification | Draft PRD / User Stories, `.context/` | Adversarial Audit Report (`docs/reviews/`) | Concrete revision checklist (`pm-critic` rubric) |
| `/define-metrics-and-experiment` | Specification | PRD, `.context/product.md` | Metric Hierarchy, Event Schema & A/B Spec (`docs/specs/`) | Staged metric updates in `.context/.inbox/` |
| `/create-mockup` | Specification | PRD, UI requirements, `.context/` | Clickable Tailwind HTML Prototype (`mockups/`) | Component & state notes in `docs/` |
| `/create-design-brief`| Specification | PRD, wireframe, user flows | WCAG 2.1 AA UI/UX Design Brief (`docs/`) | Design conventions in `.context/conventions.md` |
| `/create-user-stories`| Specification | Approved PRD, `.context/conventions.md` | INVEST Stories + Gherkin BDD AC (`docs/`) | `BACKLOG.md` & Jira / GitHub / Linear via `/sync-backlog` |
| `/refine-user-stories`| Specification | Existing user stories, `BACKLOG.md` | SPIDR-Split Stories + Readiness Score (`docs/`) | Updated story slices in `docs/` & `BACKLOG.md` |
| `/create-documentation`| Specification| PRD, tech stack, `.context/architecture.md` | OpenAPI 3.0 Spec, Mermaid & User Manual (`docs/`) | Schema & endpoint updates in `.context/architecture.md` |
| `/plan-launch` | Operations | Approved PRD, `.context/` | Tier 1/2/3 GTM Playbook & Rollback Plan (`docs/gtm/`) | Launch checklist & rollback triggers in `docs/gtm/` |
| `/evaluate-launch` | Operations | Post-launch telemetry, original PRD metrics | Launch Retrospective (`docs/retrospectives/`) | Staged outcome & lessons PDR in `.context/.inbox/` |
| `/create-stakeholder-update` | Communication | `BACKLOG.md`, `.context/decisions.md`, `docs/` | Exec Digest, Eng Update, or Release Notes (`docs/updates/`) | Published status artifact in `docs/updates/` |
| `/prep-meeting` | Communication | Topic, `.context/decisions.md`, `docs/` | 1-Page Briefing & Objection Defense Doc (`docs/meetings/`) | Trade-off options & talking points in `docs/meetings/` |
| `/connect-mcp` | Sync | API tokens in `.env`, `.context/harness-config.yaml` | Verified MCP Server Configs | `mcp.json`, `.agents/mcp.json`, `.cursor/mcp.json`, `.claude/mcp.json` |
| `/sync-backlog` | Sync | Stories in `docs/` or `BACKLOG.md` | Jira Epics/Issues, GitHub Issues/Milestones, & Linear Issues/Cycles | Synced Issue Keys / `#` links in `BACKLOG.md` |
| `/sync-docs-design` | Sync | PRD, Design Brief, or OST in `docs/` | Confluence, Notion, Figma, & Miro | Page/Board/Node URLs recorded in `docs/` |

---

*AI PM Sidekick — Built with ❤️ for Product Managers who demand strategic rigor, architectural grounding, and zero busywork.*
