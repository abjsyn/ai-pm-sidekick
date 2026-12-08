---
name: compact-context
display_name: "Compact Context & Memory Inbox"
category: knowledge
icon: compress
color: text-emerald-400
description: Merges staged .context/.inbox/ patches with SHA-256 conflict detection after human review and compacts over-budget .context/*.md files while preserving per-file schemas and immutable decisions.
paths:
  - ".context/*.md"
  - ".context/.inbox/*.md"
requires:
  context_files:
    - ".context/harness-config.yaml"
---

# Compact Context & Memory Inbox Manager

## Purpose

Prevent context rot, silent strategy drift, and schema collapse across long-running product lifecycles. This skill coordinates two deterministic operations backed by `scripts/manage-inbox.py`:

1. **Inbox Triage & SHA-Verified Merge (`--apply-inbox`):** Lists pending `.context/.inbox/` patches, checks `base_sha256` staleness, obtains explicit PM confirmation, merges approved diffs into target sections, and deletes consumed patch files.
2. **Schema-Preserving Incremental Compaction (`--compact`):** Compacts only `.context/*.md` files exceeding `max_tokens_per_file` (default `4,000` tokens) while strictly preserving each file's canonical headings and exempting `.context/decisions.md` from summarization.

## Required Inputs

Always inspect before modifying context:

- [`.context/harness-config.yaml`](../../.context/harness-config.yaml) (`memory_governance.mode`, `max_tokens_per_file`, `preserve_recent_entries`)
- Pending patches via `python3 scripts/manage-inbox.py list` and token budgets via `python3 scripts/manage-inbox.py status`

## Interactive Workflow

### Phase 1: Deterministic Inbox Triage & Merge (`--apply-inbox`)

1. Run `python3 scripts/manage-inbox.py list` and `python3 scripts/manage-inbox.py status` to inspect staged patches (`YYYYMMDD-HHMMSS-<skill>-<shortid>.md`) and detect `conflict` (`base_sha256` mismatch) entries.
2. If pending patches exist, render a numbered table:
   `# | Patch ID | Target & Section | Originating Skill | Base SHA Status | Summary`
3. Ask the PM: *"Which patches should I apply or discard? (e.g., 'apply 1, discard 2')"*
4. **STOP and wait for user approval.** Never mutate `.context/product.md`, `.context/strategy-and-constraints.md`, or `.context/decisions.md` without explicit PM sign-off.
5. Execute approved actions deterministically:
   - Apply: `python3 scripts/manage-inbox.py apply <patch-id>` (exits `2` with `"status": "conflict"` if the target changed after staging—report the SHA diff and re-stage or obtain explicit confirmation before `--force`).
   - Discard: `python3 scripts/manage-inbox.py discard <patch-id>`.

### Phase 2: Schema-Preserving Incremental Compaction (`--compact`)

1. Inspect `python3 scripts/manage-inbox.py status` against `max_tokens_per_file` (`4,000` tokens) and the 300-line soft ceiling. Skip files within budget unless explicitly asked.
2. **Immutable PDR Ledger Exemption ([`.context/decisions.md`](../../.context/decisions.md)):**
   - **NEVER summarize, paraphrase, or rewrite Product Decision Records (`### PDR-XXX`).** Decisions are append-only historical commitments.
   - When `decisions.md` exceeds budget, ask permission and run:
     `python3 scripts/manage-inbox.py archive-decisions --keep-recent 5`
     This relocates older PDR blocks **verbatim** into `.context/decisions-archive.md` while retaining `PDR Record Schema`, `Product Decision Records (PDRs)`, and the newest `preserve_recent_entries` (default `5`) PDRs untouched.
3. **Strict Per-File Schema Preservation:** Never collapse `product.md`, `discovery.md`, `strategy-and-constraints.md`, `architecture.md`, or `conventions.md` into a generic 5-heading summary. Deduplicate or trim older prose strictly **within each file's own canonical numbered `##` sections**, keeping `preserve_recent_entries` (default `5`) newest entries/rows verbatim:
   - [`product.md`](../../.context/product.md): `1. Product Vision & Mission`, `2. Target Personas`, `3. Core Value Loops`, `4. North Star Metric & Input Metrics`, `5. Objectives & Key Results (OKRs)`
   - [`discovery.md`](../../.context/discovery.md): `1. Active Outcomes` (`OUT-*`), `2. Opportunity Solution Tree (OST)` (`OPP-*`), `3. The Mom Test — Customer Interview Evidence`, `4. Jobs to Be Done (JTBD) Canvas`
   - [`strategy-and-constraints.md`](../../.context/strategy-and-constraints.md): `1. Wardley Map: Value Chain Evolution`, `2. Theory of Constraints (ToC) & Explicit Non-Goals`, `3. Business & Resource Constraints`, `4. Security, Privacy & Regulatory Constraints`
   - [`architecture.md`](../../.context/architecture.md) & [`conventions.md`](../../.context/conventions.md): Preserve all numbered canonical sections while deduplicating stale endpoints or resolved rules.
4. **Post-Compaction Schema Verification (Mandatory):** Run:
   `python3 scripts/manage-inbox.py validate-schema --file .context/<filename>.md`
   and `python3 scripts/manage-inbox.py status` to confirm schema validity (`decision: allow`) and display the before/after token delta.
