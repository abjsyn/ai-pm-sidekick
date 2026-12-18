# 🤝 Contributing to AI PM Sidekick

Welcome to the **AI PM Sidekick** contributor community! This repository provides an extensible, local-first product management command center and multi-agent harness for Google Antigravity (AGY), Claude Code, and Cursor IDE.

We welcome contributions of new **modular frameworks** (`frameworks/`) and **AI skills** (`skills/`).

---

## 🏛️ Core Architectural Principles

1. **Strict Asset Separation**:
   - Internal Sidekick application assets (HTML views, Stitch design tokens, internal specs) reside strictly in `ui/`.
   - Never write internal harness documentation into `docs/` or `mockups/` — those directories are reserved exclusively for PM user deliverables.
2. **Zero External Python Dependencies**:
   - All build and exporter scripts in `scripts/` must run on Python standard library only (`os`, `sys`, `re`, `json`, `pathlib`, `shutil`, `urllib`, `http.server`). Do not introduce `pip` dependencies.
3. **Plugin Root vs. Workspace Root Isolation (`scripts/_paths.py`)**:
   - Because AI PM Sidekick can be installed as a read-only plugin in Claude Code, Google Antigravity (`agy`), and Cursor, workspace-facing scripts (`init-workspace.py`, `verify-context-gate.py`, `manage-inbox.py`, `setup-mcp.py`, `launch-ui.py`) must resolve read-only harness assets via `get_plugin_root()` and user project files (`.context/`, `docs/`, `mockups/`, `BACKLOG.md`, `.env`) via `get_workspace_dir()` (`--workspace` $\rightarrow$ `PM_SIDEKICK_WORKSPACE` $\rightarrow$ `cwd`).
4. **Multi-Tool & Plugin Manifest Adaptation via Canonical Source**:
   - Never edit compiled adapter outputs or generated plugin manifests (`.agents/`, `.claude/`, `.cursor/rules/`, `.cursor/hooks.json`, `.gemini/agents/`, `.vibe/`, `AGENTS.md`, `CLAUDE.md`, `.cursorrules`, `dist/*`, `plugin.json`, `.antigravity-plugin/plugin.json`, `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`, `.cursor-plugin/plugin.json`, `mcp_config.json`, `hooks.json`) directly. Always edit canonical files in `skills/`, `frameworks/`, or `agents/` (or generator logic in `scripts/export-skills.py`), and run `python3 scripts/export-skills.py` to compile adapters.

---

## 🧠 1. Contributing a New Framework (`frameworks/<category>/<name>.md`)

All frameworks live under `frameworks/` inside one of four categories:
- `frameworks/strategy/`: Value chain evolution, competitive moats, system constraints.
- `frameworks/discovery/`: Continuous customer discovery, interview evidence, problem validation.
- `frameworks/prioritization/`: Quantitative and qualitative trade-off models.
- `frameworks/operations/`: Delivery cycles, sprint pacing, appetite budgeting, planning layers.

### Required YAML Frontmatter Schema
Every framework file **must start with YAML frontmatter** containing these diagnostic fields:

```yaml
---
id: [kebab-case-identifier, e.g. wardley-mapping]
name: [Human Readable Name, e.g. Wardley Value Chain Evolution Mapping]
category: strategy | discovery | prioritization | operations
problem_signatures:
  - "[Real-world PM pain point 1 that triggers this framework]"
  - "[Real-world PM pain point 2 that triggers this framework]"
best_for_stage:
  - 0-to-1     # Include applicable stages
  - growth
  - scale
  - enterprise
data_maturity_required: low | medium | high
when_not_to_use:
  - "[Explicit anti-pattern 1: Where this framework causes waste or false precision]"
  - "[Explicit anti-pattern 2: Circumstance where an alternative is better]"
paired_skills:
  - [skill-name-1, e.g. create-prd]
  - [skill-name-2, e.g. validate-idea]
write_back_target: .context/[target-file].md
---
```

### Required 5-Section Markdown Body
The body must strictly implement the standard 5-part specification:

1. `## 1. 🧠 Mental Model & Trigger Conditions`
   - Theoretical foundation, author origin, core thesis.
   - Primary PM problem solved.
   - Explicit trigger conditions.
2. `## 2. 📥 Required .context/ Inputs & Socratic Questions`
   - Mandatory `.context/*.md` files read prior to execution.
   - 3–4 provocative diagnostic questions the AI must ask the PM to challenge assumptions.
3. `## 3. ⚙️ Step-by-Step Execution & Scoring Rubric`
   - Concrete phased algorithm, formulas, or classification matrices.
   - Explicit anti-gaming rules to prevent inflated scoring or cognitive bias.
4. `## 4. 📊 Output Format (Markdown Table / Mermaid Diagram)`
   - Concrete sample deliverable (Mermaid diagram, Gherkin blocks, or Markdown tables).
5. `## 5. ✍️ .context/ Write-Back Target`
   - Exact path and section in `.context/` updated upon completion.

---

## ⚡ 2. Contributing a New Skill (`skills/<name>/SKILL.md`)

Each AI skill lives in its own canonical folder: `skills/<name>/SKILL.md`.

### Required Skill YAML Frontmatter
```yaml
---
name: [kebab-case-name, matching folder name]
display_name: "[Human-Readable UI Title]"
category: ideation | specification | knowledge | sync | gui | communication | discovery | operations | strategy
icon: [Material Symbols icon name]
color: [Tailwind color class, e.g. text-amber-500]
description: >-
  [Action-oriented summary explaining what the skill accomplishes, input sources, and output deliverables.]
paths:
  - ".context/*.md"
  - "[relevant-workspace-glob]"
requires:
  context_files:
    - ".context/product.md"
  mcp_servers_any_of:    # Optional — include only for external MCP sync skills
    - "atlassian"
---
```

### The 4-Stage Execution Protocol & Mechanical Gates
Every skill must implement the standard 4-Stage Protocol alongside mechanical verification and `.inbox/` governance:

1. **Mechanical Pre-Flight Gate (`Step 0`)**:
   - Definition, strategy, and validation skills gate execution with `python3 scripts/verify-context-gate.py --mode pre-skill --skill <name> --context-dir .context`.
2. **Stage 1: Context Hydration**:
   - Instruct the agent to read relevant files from `.context/` (`harness-config.yaml`, `product.md`, `conventions.md`, etc.) using repo-relative links (`../../.context/...`).
3. **Stage 2: Socratic Clarifying Gate**:
   - If user requirements lack necessary context for the requested deliverable tier, the agent must pause and ask 2–4 targeted clarifying questions.
4. **Stage 3: Generation & Formatting**:
   - Save user deliverables to `docs/` (`.md` specs) or `mockups/` (`.html` prototypes).
   - Follow the deliverable tier (`lean`, `standard`, `enterprise`) defined in `.context/harness-config.yaml`.
5. **Stage 4: Knowledge Compounding Write-Back & Verify-on-Stop**:
   - **Protected Files (`product.md`, `strategy-and-constraints.md`, `decisions.md`):** Never overwrite directly; stage proposed updates as timestamped patch files in `.context/.inbox/` for human review via `/compact-context`.
   - **Additive Discovery Logs (`discovery.md`) & Backlog (`BACKLOG.md`):** Propose explicit user-confirmed additions and recommend 2–3 logical next skills.
   - Run `python3 scripts/verify-context-gate.py --mode verify-stop --artifact <output.md>` before finalizing authored deliverables.

---

## 🤖 3. AI Contributor Prompt Template

Contributors can copy and paste this prompt to their AI agent to author a compliant framework from any methodology, article, or book:

```markdown
Act as a Principal Product Architect for the `ai-pm-sidekick` repository.
Read CONTRIBUTING.md, frameworks/README.md, and frameworks/strategy/wardley-mapping.md.

Convert the following methodology into a fully compliant framework file:
[PASTE METHODOLOGY / BOOK SUMMARY / ARTICLE HERE]

Requirements:
1. Target path: `frameworks/<category>/<framework-id>.md`
   (category must be one of: strategy, discovery, prioritization, operations).
2. Include complete YAML frontmatter:
   - id, name, category
   - problem_signatures (2-3 real-world PM pain points)
   - best_for_stage (subset of [0-to-1, growth, scale, enterprise])
   - data_maturity_required (low | medium | high)
   - when_not_to_use (2-3 explicit anti-patterns)
   - paired_skills (skills in skills/)
   - write_back_target (target file in .context/)
3. Strictly implement all 5 standard sections:
   - ## 1. 🧠 Mental Model & Trigger Conditions
   - ## 2. 📥 Required .context/ Inputs & Socratic Questions
   - ## 3. ⚙️ Step-by-Step Execution & Scoring Rubric (with anti-gaming checks)
   - ## 4. 📊 Output Format (Markdown Table & Mermaid diagram)
   - ## 5. ✍️ .context/ Write-Back Target
```

---

## 🧪 4. Linting & Validation

Before submitting a Pull Request, validate that all skills, frameworks, sub-agents, and plugin manifests conform to schemas:

```bash
# Run schema, frontmatter, permission, and plugin manifest validator
python3 scripts/export-skills.py --validate

# Compile multi-tool adapters and multi-provider plugin manifests
python3 scripts/export-skills.py

# Run repository parity, link, inbox-governance, and stale-reference checks
python3 scripts/verify-context-gate.py --mode check-repo

# Run the zero-dependency regression test suite
python3 -m unittest discover -s tests -p "test_*.py" -v
```

*(If you have the Claude Code or Antigravity CLI installed locally, also run `claude plugin validate .` and `agy plugin validate --strict .` when modifying plugin manifest logic.)*

Check `git status` to verify that `.agents/`, `.cursor/rules/`, `.cursor/hooks.json`, `.claude/`, `.gemini/agents/`, `.vibe/`, root router files (`AGENTS.md`, `CLAUDE.md`, `.cursorrules`), plugin manifests (`plugin.json`, `.antigravity-plugin/`, `.claude-plugin/`, `.cursor-plugin/`, `mcp_config.json`, `hooks.json`), and `dist/` have been cleanly regenerated.

---

## 🚀 5. Versioning & Automated Rolling Release PRs

The root [`VERSION`](VERSION) file is the single source of truth for the published SemVer (`MAJOR.MINOR.PATCH`). All multi-provider plugin manifests (`plugin.json`, `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`, `.antigravity-plugin/plugin.json`, `.cursor-plugin/plugin.json`), `dist/harness-manifest.json`, and the PM Command Center UI badge read from `VERSION` automatically via `scripts/export-skills.py` and `scripts/_paths.py`.

### How Releases Work (`.github/workflows/release-pr.yml`)
1. **Merge feature/fix PRs into `main`** using Conventional Commits:
   - `fix:`, `perf:`, `refactor:`, `revert:` $\rightarrow$ **patch** bump (`0.2.0` $\rightarrow$ `0.2.1`)
   - `feat:` $\rightarrow$ **minor** bump (`0.2.0` $\rightarrow$ `0.3.0`)
   - `feat!:` or `BREAKING CHANGE:` in commit body $\rightarrow$ **major** bump (`0.2.0` $\rightarrow$ `1.0.0`)
   - `docs:`, `chore:`, `ci:`, `test:`, `style:` $\rightarrow$ no release bump
2. **Rolling Release PR (`release/next` $\rightarrow$ `main`)**: On every push to `main`, `.github/workflows/release-pr.yml` runs `scripts/release.py`, updates `VERSION`, `CHANGELOG.md`, and all generated manifests, runs full validation and unit tests, and opens/updates a single rolling PR titled `chore(release): vX.Y.Z`.
3. **1-Click Publish**: Whenever you are ready to ship (immediately after a hotfix or after batching multiple PRs), click **Merge** on the Release PR. The workflow automatically detects the untagged `VERSION` on `main`, pushes git tag `vX.Y.Z`, and publishes the GitHub Release so Claude UI / Cursor / Antigravity users receive the new version cleanly.

> ⚙️ **One-Time GitHub Repository Setting:** Ensure **Settings → Actions → General → Workflow permissions → "Allow GitHub Actions to create and approve pull requests"** is enabled so the workflow can open and update the rolling Release PR.

### Local Release Preview / Manual Bump
```bash
# Preview what version and changelog notes would be generated from commits since the last tag
python3 scripts/release.py plan

# Manually apply a bump locally (updates VERSION, CHANGELOG.md, manifests, and runs --validate)
python3 scripts/release.py apply --bump patch
```
