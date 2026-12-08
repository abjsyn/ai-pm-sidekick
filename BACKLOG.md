# 📋 AI PM Sidekick — Extended Backlog & Roadmap

This document outlines prioritized future capabilities ("Product Manager Must-Haves") planned for AI PM Sidekick.

---

## ✅ Completed Capabilities & Canonical Skills

### 🔌 Model Context Protocol (MCP) Integrations
* **`connect-mcp`**: Unified MCP connection & verification wizard for Atlassian, GitHub, Linear, Figma, Miro, Notion, and Google Stitch across AGY, Claude, and Cursor.
* **`sync-backlog`**: Bi-directional Epic, Cycle, Triage, & INVEST User Story sync with **Atlassian Jira, GitHub Issues, and Linear** via MCP.
* **`sync-docs-design`**: Synchronizes PRDs, documentation, discovery maps, and design briefs with **Confluence, Notion, Figma, & Miro** via MCP.

### 🚀 Core PM Workflow Skills (26 Canonical Skills + 2 Isolated Sub-Agents)
* **`create-stakeholder-update`**: Synthesizes git & backlog into Executive digests, team updates, or release notes.
* **`prepare-user-interview`**: Non-leading Mom Test guides, screener questions, & assumption probes.
* **`define-metrics-and-experiment`**: Defines North Star hierarchies, event telemetry schemas, & A/B rollout gates.
* **`audit-spec`**: VP Product + Staff Eng review auditing scope creep, edge cases, & architecture.
* **`plan-launch`**: Tier 1/2/3 launch playbook with positioning copy, enablement FAQ, & kill switches.
* **`create-roadmap`**: Transforms backlog into Now/Next/Later or Quarterly OKR outcome horizons.
* **`prep-meeting`**: 1-page defense brief with decision history, hostile questions, & trade-off boxes.
* **`analyze-competitor`**: Feature parity matrix, positioning teardowns, & Sales/PM battlecards.
* **`triage-feedback`**: Clusters raw support/NPS/transcript feedback by frequency & severity.
* **`evaluate-launch`**: Evaluates telemetry against PRD targets and logs lessons to decisions.md.
* **`create-prd`**: Generates structured PRDs across Lean, Standard, and Enterprise tiers.
* **`create-user-stories`**: Breaks down features into INVEST stories + Gherkin BDD AC.
* **`refine-user-stories`**: Refines & splits stories using SPIDR with Readiness Score.
* **`create-mockup`**: Generates self-contained, interactive Tailwind HTML wireframes.
* **`create-design-brief`**: Bridges PM and UI/UX design specs with WCAG 2.1 AA accessibility.
* **`create-documentation`**: Dual tech spec & user guide generator (OpenAPI 3.0, Mermaid).
* **`validate-idea`**: Evaluates raw concepts & hypotheses (4-Risk, Mom Test, Pre-mortem).
* **`brainstorm`**: Generates innovative solution angles (SCAMPER, HMW, 6 Hats).
* **`ingest-context`**: Distills raw notes, calls, & Slack dumps into `.context/` & `.context/.inbox/`.
* **`compact-context`**: Merges reviewed `.context/.inbox/` patches & compacts bloated `.context/*.md` files without losing foundational decisions.
* **`apply-framework`**: Runs 24 strategic, discovery, prioritization, & operational models.
* **`recommend-framework`**: Diagnoses bottlenecks & uncertainty, recommends the optimal framework & skill.
* **`gui-run`**: SaaS web studio, Product Brain manager, & REST server on `localhost:3000`.

---

## 🎯 Next Horizon / Future Capabilities

### B1. `bug-triage` — Bug Severity & RCA Processor
* **Goal:** Triage inbound bug reports and analyze system root causes.
* **Outputs:**
  * Bug Severity Classifier (P0 Critical, P1 High, P2 Medium, P3 Low)
  * Customer Blast Radius & Impact Estimate
  * Root Cause Analysis (RCA) draft template
