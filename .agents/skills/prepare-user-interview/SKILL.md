---
name: prepare-user-interview
display_name: "User Interview Script & Guide"
category: discovery
icon: record_voice_over
color: text-teal-400
description: >-
  Generates non-leading Mom Test interview guides, screener questions, and assumption probes tailored
  to a specific target persona and hypothesis before user discovery sessions.
paths:
  - ".context/product.md"
  - ".context/discovery.md"
  - "templates/validation/*.md"
requires:
  context_files:
    - ".context/product.md"
---

# 🎙️ User Interview Script & Research Guide Skill

## Overview & Standards
Creates non-leading 30-minute discovery guides grounded in *The Mom Test* and Jobs-to-be-Done across **Problem Discovery** (workflows/workarounds), **Prototype Feedback** (`create-mockup` without *"Do you like this?"*), and **Churn / Win-Loss** sessions.
- **Strict Mom Test Rules:** Never pitch solutions or ask hypothetical *"Would you buy?"* questions; probe concrete past episodes, existing workarounds, and quantified time/cost loss (listen 80% of the call).

## 🛠️ Standardized 4-Stage Execution Protocol

### Stage 1: Context Hydration
Ingest [`.context/product.md`](../../.context/product.md) (personas, value prop), [`.context/discovery.md`](../../.context/discovery.md) (`OUT-*` outcomes, past quotes), [`jtbd-and-mom-test.md`](../../frameworks/discovery/jtbd-and-mom-test.md), and [`assumption-mapping.md`](../../frameworks/discovery/assumption-mapping.md).

### Stage 2: Socratic Clarifying Gate
If target persona or core Zone-1 RAT assumption is ambiguous, ask 2 concise clarifying questions before drafting.

### Stage 3: Deliverable Schema Contract
Generate the script using this structure:

```markdown
# 🎙️ Discovery Research Guide: [Topic]
## 🎯 Target Persona, Disqualifiers & Screener
- **Ideal Profile & Disqualifiers:** [Role/stack + exclusion criteria] | **Screener:** [Past frequency question]
## ⏱️ 30-Minute Non-Leading Script
- **1. Warm-Up (3m) & 2. Past Behavior Walk-Through (15m):** [Anti-pitch opening + last-time step-by-step & workaround probes]
- **3. Economic Pain (7m), 4. RAT Stress-Test (3m) & 5. Referral Close (2m):** [Cost of failure, missed questions, introductions]
```

### Stage 4: Knowledge Compounding
1. Save guide to `docs/research/interview_guide_[topic].md`.
2. Remind the user to process completed transcripts via [`ingest-context`](../ingest-context/SKILL.md) (or [`triage-feedback`](../triage-feedback/SKILL.md) for batch sessions) into [`.context/discovery.md`](../../.context/discovery.md).

## 🔄 Suggested Next Skills
- `ingest-context` (distill transcripts) · `apply-framework` (`assumption-mapping`) · `validate-idea` / `create-prd`
