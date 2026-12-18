#!/usr/bin/env python3
"""
AI PM Sidekick — Workspace Initializer
Initializes either:
  1. Standalone Mode: Dedicated PM workspace with .context/ core and launches GUI via scripts/launch-ui.py.
  2. Embedded Mode: Scans repo manifest files (package.json, pyproject.toml, Cargo.toml, go.mod, etc.)
     to pre-populate .context/architecture.md and anchor the PM harness to the existing codebase.

Usage:
  python3 scripts/init-workspace.py [--mode standalone|embedded] [--tier lean|standard|enterprise] [--no-gui]
"""

import os
import sys
import json
import re
import shutil
import argparse
import subprocess
from pathlib import Path
from datetime import datetime

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from _paths import add_workspace_arg, get_plugin_root, get_workspace_dir

PLUGIN_ROOT = get_plugin_root()
ROOT_DIR = PLUGIN_ROOT  # backwards-compatible alias
LAUNCHER_SCRIPT = PLUGIN_ROOT / "scripts" / "launch-ui.py"
TEMPLATES_CONTEXT_DIR = PLUGIN_ROOT / "templates" / "context"
DOGFOOD_CONTEXT_DIR = PLUGIN_ROOT / "examples" / "dogfood-context"

# ==============================================================================
# MANIFEST SCANNERS (Embedded Mode)
# ==============================================================================

def scan_package_json(target_dir: Path) -> dict:
    pkg_file = target_dir / "package.json"
    if not pkg_file.exists():
        return {}
    try:
        data = json.loads(pkg_file.read_text(encoding="utf-8"))
        deps = list(data.get("dependencies", {}).keys())
        dev_deps = list(data.get("devDependencies", {}).keys())
        scripts = data.get("scripts", {})
        
        # Categorize frameworks
        frameworks = []
        ui_libs = []
        testing = []
        backend = []
        db_orm = []
        
        all_deps = set(deps + dev_deps)
        
        # Frontend / Fullstack
        if "next" in all_deps: frameworks.append("Next.js")
        elif "react" in all_deps: frameworks.append("React")
        if "vue" in all_deps or "nuxt" in all_deps: frameworks.append("Vue / Nuxt")
        if "svelte" in all_deps or "@sveltejs/kit" in all_deps: frameworks.append("Svelte / SvelteKit")
        if "astro" in all_deps: frameworks.append("Astro")
        if "tailwindcss" in all_deps: ui_libs.append("Tailwind CSS")
        if "@mui/material" in all_deps or "@chakra-ui/react" in all_deps: ui_libs.append("Component UI Library")
        
        # Backend
        if "express" in all_deps: backend.append("Express.js")
        if "@nestjs/core" in all_deps: backend.append("NestJS")
        if "fastify" in all_deps: backend.append("Fastify")
        if "koa" in all_deps: backend.append("Koa")
        if "hono" in all_deps: backend.append("Hono")
        
        # DB / ORM
        if "prisma" in all_deps or "@prisma/client" in all_deps: db_orm.append("Prisma ORM")
        if "drizzle-orm" in all_deps: db_orm.append("Drizzle ORM")
        if "typeorm" in all_deps: db_orm.append("TypeORM")
        if "mongoose" in all_deps: db_orm.append("Mongoose (MongoDB)")
        if "pg" in all_deps: db_orm.append("PostgreSQL client (pg)")
        
        # Testing
        if "jest" in all_deps: testing.append("Jest")
        if "vitest" in all_deps: testing.append("Vitest")
        if "cypress" in all_deps: testing.append("Cypress")
        if "@playwright/test" in all_deps: testing.append("Playwright")
        
        return {
            "name": data.get("name", target_dir.name),
            "version": data.get("version", "0.1.0"),
            "description": data.get("description", "Node/TypeScript application"),
            "runtime": "Node.js / TypeScript" if (target_dir / "tsconfig.json").exists() or "typescript" in all_deps else "Node.js (JavaScript)",
            "frameworks": frameworks,
            "ui_libs": ui_libs,
            "backend": backend,
            "db_orm": db_orm,
            "testing": testing,
            "scripts": scripts,
            "raw_dependencies_count": len(deps),
            "raw_dev_dependencies_count": len(dev_deps)
        }
    except Exception as e:
        return {"error": f"Failed to parse package.json: {e}"}

def scan_python_manifests(target_dir: Path) -> dict:
    pyproject = target_dir / "pyproject.toml"
    reqs = target_dir / "requirements.txt"
    pipfile = target_dir / "Pipfile"
    
    if not (pyproject.exists() or reqs.exists() or pipfile.exists()):
        return {}
        
    content = ""
    if pyproject.exists():
        content += "\n" + pyproject.read_text(encoding="utf-8", errors="ignore")
    if reqs.exists():
        content += "\n" + reqs.read_text(encoding="utf-8", errors="ignore")
    if pipfile.exists():
        content += "\n" + pipfile.read_text(encoding="utf-8", errors="ignore")
        
    lower_content = content.lower()
    
    frameworks = []
    if "fastapi" in lower_content: frameworks.append("FastAPI")
    if "django" in lower_content: frameworks.append("Django")
    if "flask" in lower_content: frameworks.append("Flask")
    if "tornado" in lower_content: frameworks.append("Tornado")
    
    db_orm = []
    if "sqlalchemy" in lower_content: db_orm.append("SQLAlchemy")
    if "tortoise-orm" in lower_content: db_orm.append("Tortoise ORM")
    if "alembic" in lower_content: db_orm.append("Alembic (Migrations)")
    if "psycopg" in lower_content or "asyncpg" in lower_content: db_orm.append("PostgreSQL Driver")
    if "redis" in lower_content: db_orm.append("Redis Driver")
    if "pydantic" in lower_content: db_orm.append("Pydantic (Data Validation)")
    
    ai_ml = []
    if "torch" in lower_content: ai_ml.append("PyTorch")
    if "transformers" in lower_content: ai_ml.append("HuggingFace Transformers")
    if "langchain" in lower_content: ai_ml.append("LangChain")
    if "openai" in lower_content: ai_ml.append("OpenAI SDK")
    if "google-genai" in lower_content or "google-generativeai" in lower_content: ai_ml.append("Google GenAI SDK")
    
    testing = []
    if "pytest" in lower_content: testing.append("Pytest")
    if "unittest" in lower_content: testing.append("Unittest")
    
    # Try extracting name from pyproject.toml
    name_match = re.search(r'name\s*=\s*["\']([^"\']+)["\']', content)
    proj_name = name_match.group(1) if name_match else target_dir.name
    
    desc_match = re.search(r'description\s*=\s*["\']([^"\']+)["\']', content)
    proj_desc = desc_match.group(1) if desc_match else "Python project"

    return {
        "name": proj_name,
        "description": proj_desc,
        "runtime": "Python 3",
        "frameworks": frameworks,
        "db_orm": db_orm,
        "ai_ml": ai_ml,
        "testing": testing
    }

def scan_cargo(target_dir: Path) -> dict:
    cargo = target_dir / "Cargo.toml"
    if not cargo.exists():
        return {}
    content = cargo.read_text(encoding="utf-8", errors="ignore")
    name_match = re.search(r'name\s*=\s*["\']([^"\']+)["\']', content)
    frameworks = []
    if "actix" in content.lower(): frameworks.append("Actix Web")
    if "axum" in content.lower(): frameworks.append("Axum")
    if "tokio" in content.lower(): frameworks.append("Tokio Async Runtime")
    if "serde" in content.lower(): frameworks.append("Serde Serialization")
    if "diesel" in content.lower(): frameworks.append("Diesel ORM")
    if "sqlx" in content.lower(): frameworks.append("SQLx")
    
    return {
        "name": name_match.group(1) if name_match else target_dir.name,
        "runtime": "Rust",
        "frameworks": frameworks
    }

def scan_go_mod(target_dir: Path) -> dict:
    gomod = target_dir / "go.mod"
    if not gomod.exists():
        return {}
    content = gomod.read_text(encoding="utf-8", errors="ignore")
    mod_match = re.search(r'module\s+([^\s\n]+)', content)
    frameworks = []
    if "gin-gonic/gin" in content: frameworks.append("Gin Web Framework")
    if "labstack/echo" in content: frameworks.append("Echo")
    if "gofiber/fiber" in content: frameworks.append("Fiber")
    if "gorm.io/gorm" in content: frameworks.append("GORM")
    
    return {
        "name": mod_match.group(1).split("/")[-1] if mod_match else target_dir.name,
        "runtime": "Go",
        "frameworks": frameworks
    }

def scan_docker(target_dir: Path) -> dict:
    compose_files = [target_dir / "docker-compose.yml", target_dir / "docker-compose.yaml", target_dir / "compose.yaml"]
    services = []
    for cf in compose_files:
        if cf.exists():
            text = cf.read_text(encoding="utf-8", errors="ignore")
            # simple regex to find top-level service names
            svc_matches = re.findall(r"^[ \t]{2}([a-zA-Z0-9_-]+):", text, re.MULTILINE)
            services.extend(svc_matches)
    
    has_dockerfile = (target_dir / "Dockerfile").exists()
    return {
        "has_dockerfile": has_dockerfile,
        "services": list(set(services))
    }

def scan_workspace(target_dir: Path) -> dict:
    scan = {
        "root": str(target_dir),
        "folder_name": target_dir.name,
        "project_name": target_dir.name,
        "runtimes": [],
        "frameworks": [],
        "databases": [],
        "testing": [],
        "docker_services": [],
        "scripts": {},
        "description": "Codebase scanned by AI PM Sidekick"
    }
    
    # 1. Node.js / TS
    pkg = scan_package_json(target_dir)
    if pkg:
        if pkg.get("name"):
            scan["project_name"] = pkg["name"]
        scan["runtimes"].append(pkg.get("runtime", "Node.js"))
        scan["frameworks"].extend(pkg.get("frameworks", []))
        scan["frameworks"].extend(pkg.get("backend", []))
        scan["frameworks"].extend(pkg.get("ui_libs", []))
        scan["databases"].extend(pkg.get("db_orm", []))
        scan["testing"].extend(pkg.get("testing", []))
        scan["scripts"].update(pkg.get("scripts", {}))
        if pkg.get("description"):
            scan["description"] = pkg["description"]
            
    # 2. Python
    py = scan_python_manifests(target_dir)
    if py:
        if py.get("name") and scan["project_name"] == target_dir.name:
            scan["project_name"] = py["name"]
        scan["runtimes"].append(py.get("runtime", "Python"))
        scan["frameworks"].extend(py.get("frameworks", []))
        scan["frameworks"].extend(py.get("ai_ml", []))
        scan["databases"].extend(py.get("db_orm", []))
        scan["testing"].extend(py.get("testing", []))
        if py.get("description") and scan["description"] == "Codebase scanned by AI PM Sidekick":
            scan["description"] = py["description"]

    # 3. Rust
    cargo = scan_cargo(target_dir)
    if cargo:
        if cargo.get("name") and scan["project_name"] == target_dir.name:
            scan["project_name"] = cargo["name"]
        scan["runtimes"].append(cargo["runtime"])
        scan["frameworks"].extend(cargo.get("frameworks", []))

    # 4. Go
    go = scan_go_mod(target_dir)
    if go:
        if go.get("name") and scan["project_name"] == target_dir.name:
            scan["project_name"] = go["name"]
        scan["runtimes"].append(go["runtime"])
        scan["frameworks"].extend(go.get("frameworks", []))

    # 5. Docker
    docker = scan_docker(target_dir)
    if docker.get("has_dockerfile"):
        scan["docker_services"].append("Dockerfile (Containerized App)")
    scan["docker_services"].extend(docker.get("services", []))

    # De-duplicate
    scan["runtimes"] = list(dict.fromkeys(scan["runtimes"]))
    scan["frameworks"] = list(dict.fromkeys(scan["frameworks"]))
    scan["databases"] = list(dict.fromkeys(scan["databases"]))
    scan["testing"] = list(dict.fromkeys(scan["testing"]))
    scan["docker_services"] = list(dict.fromkeys(scan["docker_services"]))

    # Detect top-level structure
    subdirs = [d.name for d in target_dir.iterdir() if d.is_dir() and not d.name.startswith(".")]
    scan["top_level_directories"] = sorted(subdirs)

    return scan

# ==============================================================================
# ARCHITECTURE GENERATOR (Embedded vs Standalone)
# ==============================================================================

def generate_embedded_architecture_md(scan_data: dict, target_dir: Path) -> str:
    runtimes_str = ", ".join(scan_data["runtimes"]) if scan_data["runtimes"] else "General Polyglot / Scripting"
    frameworks_str = ", ".join(scan_data["frameworks"]) if scan_data["frameworks"] else "Native Standard Library"
    db_str = ", ".join(scan_data["databases"]) if scan_data["databases"] else "File-based / API integration"
    test_str = ", ".join(scan_data["testing"]) if scan_data["testing"] else "Standard test runner"
    docker_str = ", ".join(scan_data["docker_services"]) if scan_data["docker_services"] else "Host Native"
    dirs_str = ", ".join([f"`{d}/`" for d in scan_data["top_level_directories"][:12]])

    scripts_md = ""
    if scan_data.get("scripts"):
        scripts_md = "### Available Repository Scripts\n| Command | Script Definition |\n| :--- | :--- |\n"
        for k, v in list(scan_data["scripts"].items())[:8]:
            scripts_md += f"| `npm run {k}` | `{v}` |\n"
        scripts_md += "\n"

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    proj_name = scan_data.get("project_name") or scan_data["folder_name"]

    return f"""# 🏛️ Product Knowledge Core — Architecture & Technical Context (`architecture.md`)

> **Auto-scanned & Pre-populated in Embedded Mode**  
> *Last Scanned: {now_str} | Host Directory: `{scan_data['root']}`*

This document anchors AI PM Sidekick skills (PRDs, User Stories, Design Briefs, Mockups) directly to the technical reality of this repository. When generating stories, the AI will reference these real frameworks, databases, and directories to prevent hallucinated architecture.

---

## ⚙️ 1. Codebase Overview & Operating Mode

- **Operating Mode**: `embedded` (Codebase Integrated)
- **Project Name**: `{proj_name}`
- **Description**: {scan_data['description']}
- **Primary Runtimes**: {runtimes_str}
- **Frameworks & Core Libraries**: {frameworks_str}
- **Data Persistence & ORM**: {db_str}
- **Testing Suites**: {test_str}
- **Container / Services**: {docker_str}

---

## 📂 2. Repository Layout & Module Boundaries

The primary structural directories identified in this repository:
{dirs_str}

### Component & Architecture Guidelines for PM Deliverables:
- When writing **User Stories**, ensure technical tasks map to existing directories (e.g., frontend components vs backend controllers).
- When specifying **Data Models**, align entity properties with detected ORMs ({db_str}).
- When defining **Non-Functional Requirements**, respect runtime characteristics ({runtimes_str}).

---

## 💻 3. Technology Stack Reference Table

| Architectural Layer | Detected Technology | Purpose / Notes |
| :--- | :--- | :--- |
| **Runtime & Language** | {runtimes_str} | Primary execution environment |
| **Web & App Frameworks** | {frameworks_str} | Client UI & API service routing |
| **Database & Caching** | {db_str} | State management & storage |
| **Testing & Quality** | {test_str} | Automated verification suites |
| **Infrastructure / DevOps** | {docker_str} | Local orchestration & deployment |

---

{scripts_md}## 🌐 4. API Boundaries & External Integrations

*PM Note: Document high-level API boundaries, external microservices, and 3rd-party webhook endpoints below:*

- **Primary API Style**: REST / JSON / GraphQL
- **Authentication**: JWT / Session / OAuth2 Bearer Tokens
- **External Dependencies & Webhooks**:
  - Payment Gateways (Stripe, etc.)
  - Communication (Email, SMS, Webhooks)
  - Tool Ecosystem (Jira, Confluence, Figma via MCP)

---

## 🛡️ 5. Security, Access Control & Compliance

- **Environment Secrets**: Managed via `.env` (never committed to git).
- **Compliance Constraints**: Adhere to conventions outlined in `.context/conventions.md`.
"""

def generate_harness_config(mode: str, tier: str, operating_model: str = "scrum") -> str:
    return f"""# ==============================================================================
# AI PM Sidekick — Harness Configuration
# Single Source of Truth for Workspace Context, Operating Mode, and Tooling
# ==============================================================================

# Operating Mode:
#   - standalone: Dedicated PM command workspace (isolated product deliverables in docs/ & mockups/)
#   - embedded: Integrated directly within a software repository / monorepo
mode: {mode}

# Default Artifact Tier for PRDs, User Stories, and Technical Specs:
#   - lean: Rapid 1-page specs, bullet ACs, MVP focus (Hackathons / Early-stage)
#   - standard: Full INVEST criteria, Gherkin BDD, Fibonacci points, DoD (Growth / Mid-size Agile)
#   - enterprise: Traceability matrix, SOC2/GDPR compliance tags, SLAs, audit logs (Enterprise scale)
default_tier: {tier}

# Operating Model:
#   - scrum: Iterative sprint planning, user stories, Fibonacci points, sprint velocity (Default)
#   - shape-up: 6-week cycles, shaped pitches, appetite budgeting, hill charts, no-gos
#   - kanban: Continuous pull flow, WIP limits, cycle-time optimization, backlog queue
#   - gist: High-uncertainty iterative planning (Goals, Ideas, Step-projects, Tasks)
operating_model: {operating_model}

# Favorite / Pinned Skills for Quick Launcher in PM Command Center & Sidepanel:
favorite_skills:
  - create-prd
  - create-user-stories
  - refine-user-stories
  - create-mockup
  - recommend-framework
  - sync-backlog

# Active Product Strategy, Discovery, Prioritization, and Operations Frameworks:
#   Strategy:
#     - wardley: Wardley Value Chain Evolution Mapping
#     - toc: Theory of Constraints (Goldratt bottleneck identification)
#   Discovery:
#     - ost: Opportunity Solution Tree (Teresa Torres continuous discovery)
#     - jtbd-and-mom-test: Jobs-to-be-Done & The Mom Test customer interviews
#   Prioritization:
#     - rice: Reach, Impact, Confidence, Effort scoring
#     - wsjf: Weighted Shortest Job First (Cost of Delay / Duration)
#     - kano-model: Kano Customer Delight & Hygiene analysis
#   Operations:
#     - scrum-sprint-delivery: Sprint Goal, INVEST Stories & Velocity Slicing
#     - shape-up: Basecamp Shaped Pitches, Appetite Budgeting & Hill Charts
#     - gist-planning: Goals, Ideas, Step-projects, Tasks
active_frameworks:
  - ost
  - wardley
  - toc
  - rice
  - wsjf
  - shape-up
  - scrum-sprint-delivery
  - gist-planning

# Enabled MCP (Model Context Protocol) Integration Targets:
mcp_enabled:
  - atlassian  # Jira & Confluence
  - github     # GitHub Issues, PRs, & Milestones
  - linear     # Linear Issues, Cycles, Projects & Triage
  - figma      # UI design files & comments
  - miro       # Visual whiteboards & sticky notes
  - notion     # Product wikis & database sync
  - stitch     # Google Stitch Atelier UI

# Memory Governance & Context Compaction:
memory_governance:
  mode: "inbox" # Options: "inbox" (human-gated staging) | "direct" (auto-overwrite)
  inbox_dir: ".context/.inbox"
  protected_files:
    - ".context/product.md"
    - ".context/strategy-and-constraints.md"
    - ".context/decisions.md"
  direct_append_files:
    - ".context/discovery.md"
    - ".context/architecture.md"
    - ".context/conventions.md"
  compaction:
    max_tokens_per_file: 4000
    chars_per_token_estimate: 4
    preserve_recent_entries: 5
"""

# ==============================================================================
# INITIALIZATION RUNNER
# ==============================================================================

def generate_starter_backlog_md(operating_model: str = "scrum") -> str:
    """Return a clean starter BACKLOG.md scaffold for a newly initialized workspace."""
    return (
        "# Product Backlog (`BACKLOG.md`)\n\n"
        f"> **Operating Model:** `{operating_model}`  \n"
        "> **Source of Truth:** Prioritized outcomes and user stories synced with `.context/discovery.md`.\n\n"
        "---\n\n"
        "## Now (Active Cycle / Sprint)\n\n"
        "*No active items staged yet. Run `/ingest-context` and `/create-user-stories` to populate.*\n\n"
        "## Next (Validated & Ready for Shaping)\n\n"
        "*No upcoming items queued yet.*\n\n"
        "## Later (Discovery & Opportunity Candidates)\n\n"
        "*Capture discovery opportunities in `.context/discovery.md` before promoting items here.*\n"
    )


def _assert_target_in_workspace(path: Path, workspace_dir: Path) -> None:
    """Ensure every write target resolves inside workspace_dir and never leaks into PLUGIN_ROOT."""
    resolved_target = path.resolve()
    resolved_ws = workspace_dir.resolve()
    resolved_plugin = PLUGIN_ROOT.resolve()
    if not resolved_target.is_relative_to(resolved_ws):
        raise RuntimeError(f"Refusing to write outside workspace ({resolved_ws}): {resolved_target}")
    if (
        resolved_ws != resolved_plugin
        and not resolved_ws.is_relative_to(resolved_plugin)
        and resolved_target.is_relative_to(resolved_plugin)
    ):
        raise RuntimeError(f"Refusing to write into PLUGIN_ROOT ({resolved_plugin}): {resolved_target}")


def _copy_tree_safe(src: Path, dst: Path, force: bool = False):
    if not src.exists():
        return False
    if src.is_file():
        if not dst.exists() or force:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            return True
        return False
    copied_any = False
    for item in sorted(src.rglob("*")):
        if item.is_dir():
            continue
        rel = item.relative_to(src)
        target_item = dst / rel
        if not target_item.exists() or force:
            target_item.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, target_item)
            copied_any = True
    return copied_any


def copy_runtime_adapters(target_dir: Path, adapter_target: str = "all", force: bool = False, dry_run: bool = False) -> list:
    actions = []
    if target_dir.resolve() == PLUGIN_ROOT.resolve():
        return actions

    base_assets = [
        ("scripts/_paths.py", "scripts/_paths.py"),
        ("scripts/verify-context-gate.py", "scripts/verify-context-gate.py"),
        ("scripts/manage-inbox.py", "scripts/manage-inbox.py"),
        ("dist/harness-manifest.json", "dist/harness-manifest.json"),
        ("frameworks", "frameworks"),
        ("templates", "templates"),
    ]
    adapter_map = {
        "agy": [
            (".agents/skills", ".agents/skills"),
            (".agents/agents", ".agents/agents"),
            (".gemini/agents", ".gemini/agents"),
            ("AGENTS.md", "AGENTS.md"),
        ],
        "claude": [
            (".claude/commands", ".claude/commands"),
            (".claude/agents", ".claude/agents"),
            (".claude/settings.json", ".claude/settings.json"),
            ("CLAUDE.md", "CLAUDE.md"),
        ],
        "cursor": [
            (".cursor/rules", ".cursor/rules"),
            (".cursor/hooks.json", ".cursor/hooks.json"),
            (".cursorrules", ".cursorrules"),
        ],
    }

    selected_pairs = list(base_assets)
    if adapter_target == "all":
        for grp in ("agy", "claude", "cursor"):
            selected_pairs.extend(adapter_map[grp])
    elif adapter_target in adapter_map:
        selected_pairs.extend(adapter_map[adapter_target])

    for src_rel, dst_rel in selected_pairs:
        src_p = PLUGIN_ROOT / src_rel
        dst_p = target_dir / dst_rel
        if not src_p.exists():
            continue
        _assert_target_in_workspace(dst_p, target_dir)
        if dry_run:
            actions.append(f"[dry-run] Would copy {src_rel} -> {dst_rel}")
        else:
            if _copy_tree_safe(src_p, dst_p, force=force):
                actions.append(f"Copied harness adapter asset: {dst_rel}")
    return actions


def initialize_workspace(
    target_dir: Path | None = None,
    mode: str = "standalone",
    tier: str = "standard",
    operating_model: str = "scrum",
    force: bool = False,
    dry_run: bool = False,
    seed_dogfood: bool = False,
    copy_adapters: str | None = None,
    workspace_dir: Path | None = None,
) -> dict:
    chosen_arg = workspace_dir if workspace_dir is not None else target_dir
    ws_dir = get_workspace_dir(str(chosen_arg)) if chosen_arg is not None else get_workspace_dir()
    target_dir = ws_dir

    context_dir = target_dir / ".context"
    inbox_dir = context_dir / ".inbox"
    docs_dir = target_dir / "docs"
    mockups_dir = target_dir / "mockups"
    backlog_file = target_dir / "BACKLOG.md"
    for candidate in (context_dir, inbox_dir, docs_dir, mockups_dir, backlog_file):
        _assert_target_in_workspace(candidate, target_dir)

    source_context = DOGFOOD_CONTEXT_DIR if seed_dogfood else TEMPLATES_CONTEXT_DIR
    source_label = "dogfood example" if seed_dogfood else "clean starter template"
    
    actions_taken = []
    
    print(f"\n=======================================================")
    print(f"🚀 AI PM Sidekick — Workspace Initializer")
    print(f"=======================================================")
    print(f"  • Target Path:        {target_dir.resolve()}")
    print(f"  • Selected Mode:      {mode.upper()}")
    print(f"  • Artifact Tier:      {tier.upper()}")
    print(f"  • Operating Model:    {operating_model.upper()}")
    print(f"  • Context Template:   {'Dogfood Example (AI PM Sidekick)' if seed_dogfood else 'Clean Uninitialized Starter'}")
    print(f"  • Overwrite:          {'FORCED' if force else 'Safe (Preserve Existing)'}")
    print(f"=======================================================\n")

    if not dry_run:
        context_dir.mkdir(parents=True, exist_ok=True)
        inbox_dir.mkdir(parents=True, exist_ok=True)
        docs_dir.mkdir(parents=True, exist_ok=True)
        mockups_dir.mkdir(parents=True, exist_ok=True)

    # 0. Ensure .context/.inbox/ has .gitkeep and README.md
    inbox_keep = inbox_dir / ".gitkeep"
    inbox_readme = inbox_dir / "README.md"
    if not inbox_keep.exists() and not dry_run:
        inbox_keep.write_text("", encoding="utf-8")
        actions_taken.append(f"Created {inbox_keep.relative_to(target_dir)}")
    if not inbox_readme.exists() and not dry_run:
        inbox_readme_text = (
            "# Context Memory Inbox (`.context/.inbox/`)\n\n"
            "Proposed changes to protected context files (`product.md`, `strategy-and-constraints.md`, `decisions.md`) are staged here as Markdown patch files (`YYYYMMDD-HHMMSS-<skill>-<shortid>.md`) with frontmatter (`target`, `target_section`, `base_sha256`, `skill`, `created_at`, `status`).\n\n"
            "## Deterministic CLI (`scripts/manage-inbox.py`)\n\n"
            "- `python3 scripts/manage-inbox.py list`\n"
            "- `python3 scripts/manage-inbox.py stage --target .context/<file>.md --skill <skill-id>`\n"
            "- `python3 scripts/manage-inbox.py apply <patch-id>`\n"
            "- `python3 scripts/manage-inbox.py discard <patch-id>`\n"
            "- `python3 scripts/manage-inbox.py status`\n\n"
            "## How to Review\n\n"
            "1. **Via UI:** Open `pm-command-center.html` and click **Approve & Merge** or **Discard** in the Context Inbox panel.\n\n"
            "2. **Via CLI / Agent:** Run `/compact-context --apply-inbox` or invoke `python3 scripts/manage-inbox.py` directly after PM confirmation.\n"
        )
        inbox_readme.write_text(inbox_readme_text, encoding="utf-8")
        actions_taken.append(f"Created {inbox_readme.relative_to(target_dir)}")

    # 1. Ensure clean docs/ and mockups/ with .gitkeep & README.md
    for fldr, label in [(docs_dir, "Product Deliverables & Specifications (`docs/`)"), (mockups_dir, "Product UI Mockups & Prototypes (`mockups/`)")]:
        keep_file = fldr / ".gitkeep"
        readme_file = fldr / "README.md"
        if not keep_file.exists() and not dry_run:
            keep_file.write_text("# Keep directory in git tracking\n", encoding="utf-8")
            actions_taken.append(f"Created {keep_file.relative_to(target_dir)}")
        if not readme_file.exists() and not dry_run:
            readme_text = f"# 📄 {label}\n\nReserved exclusively for PM product deliverables generated by AI PM Sidekick.\nInternal Sidekick UI assets are safely quarantined in `ui/` to prevent LLM context contamination.\n"
            readme_file.write_text(readme_text, encoding="utf-8")
            actions_taken.append(f"Created {readme_file.relative_to(target_dir)}")

    # 2. Write harness-config.yaml
    config_file = context_dir / "harness-config.yaml"
    if not config_file.exists() or force:
        if not dry_run:
            config_file.write_text(generate_harness_config(mode, tier, operating_model), encoding="utf-8")
        actions_taken.append(f"Configured .context/harness-config.yaml (operating_model: {operating_model})")
    else:
        # Update mode, tier, and operating_model inside existing config without wiping comments
        current_text = config_file.read_text(encoding="utf-8")
        updated_text = re.sub(r"^mode:\s*.*$", f"mode: {mode}", current_text, flags=re.MULTILINE)
        updated_text = re.sub(r"^default_tier:\s*.*$", f"default_tier: {tier}", updated_text, flags=re.MULTILINE)
        legacy_sync_pat = "^(\\s*-\\s*)sync-(?:" + "jira|github-issues|" + "linear)\\b"
        updated_text = re.sub(legacy_sync_pat, r"\1sync-backlog", updated_text, flags=re.MULTILINE)
        
        # Preserve or update operating_model
        if re.search(r"^operating_model:\s*.*$", updated_text, flags=re.MULTILINE):
            updated_text = re.sub(r"^operating_model:\s*.*$", f"operating_model: {operating_model}", updated_text, flags=re.MULTILINE)
        else:
            op_block = f"\n# Operating Model:\n#   - scrum: Iterative sprint planning (Default)\n#   - shape-up: 6-week cycles, shaped pitches, appetite budgeting\n#   - kanban: Continuous pull flow, WIP limits\n#   - gist: High-uncertainty iterative planning\noperating_model: {operating_model}\n"
            updated_text = re.sub(r"(^default_tier:\s*.*$)", rf"\1\n{op_block}", updated_text, flags=re.MULTILINE)
            
        # Ensure recommend-framework is in favorite_skills
        if "recommend-framework" not in updated_text:
            updated_text = re.sub(
                r"(favorite_skills:\s*\n(?:\s*-\s*[^\n]+\n)*)",
                r"\g<1>  - recommend-framework\n",
                updated_text
            )
            
        if not dry_run:
            config_file.write_text(updated_text, encoding="utf-8")
        actions_taken.append(f"Updated .context/harness-config.yaml (mode: {mode}, tier: {tier}, operating_model: {operating_model})")

    # 3. Handle architecture.md
    arch_file = context_dir / "architecture.md"
    if mode == "embedded" and not seed_dogfood:
        print("🔍 Scanning repository manifests for embedded codebase context...")
        scan_data = scan_workspace(target_dir)
        print(f"   • Runtimes detected:    {', '.join(scan_data['runtimes']) or 'None'}")
        print(f"   • Frameworks detected:  {', '.join(scan_data['frameworks']) or 'None'}")
        print(f"   • Databases / ORMs:     {', '.join(scan_data['databases']) or 'None'}")
        print(f"   • Testing frameworks:   {', '.join(scan_data['testing']) or 'None'}")
        if scan_data.get("docker_services"):
            print(f"   • Containers / Services:{', '.join(scan_data['docker_services'])}")
        
        if not arch_file.exists() or force:
            arch_content = generate_embedded_architecture_md(scan_data, target_dir)
            if not dry_run:
                arch_file.write_text(arch_content, encoding="utf-8")
            actions_taken.append("Pre-populated .context/architecture.md from repo manifests")
        else:
            actions_taken.append("Preserved existing .context/architecture.md (use --force to overwrite)")
    else:
        source_arch = source_context / "architecture.md"
        if (not arch_file.exists() or force) and source_arch.exists():
            if not dry_run:
                arch_file.write_text(source_arch.read_text(encoding="utf-8"), encoding="utf-8")
            actions_taken.append(f"Scaffolded .context/architecture.md ({source_label})")

    # 4. Scaffold the 5 core context files from clean templates (or dogfood fixture if --seed-dogfood)
    core_files = ["product.md", "discovery.md", "strategy-and-constraints.md", "conventions.md", "decisions.md"]
    for cf in core_files:
        dest_file = context_dir / cf
        if (not dest_file.exists() or force) and source_context.exists():
            src_file = source_context / cf
            if src_file.exists():
                if not dry_run:
                    dest_file.write_text(src_file.read_text(encoding="utf-8"), encoding="utf-8")
                actions_taken.append(f"Scaffolded .context/{cf} ({source_label})")
        elif dest_file.exists() and cf == "conventions.md":
            conv_text = dest_file.read_text(encoding="utf-8")
            if "operating_model" not in conv_text:
                sec5_text = r"""
## 🔄 5. Operating Model Conventions (`operating_model`)

AI PM Sidekick supports 4 delivery operating models configured via `operating_model` in `.context/harness-config.yaml`. Each model shapes how backlogs, cycles, estimation, and handoffs are executed:

| Operating Model | Core Cadence | Unit of Work | Estimation & Sizing | Primary Delivery Gate |
| :--- | :--- | :--- | :--- | :--- |
| **`scrum`** *(Default)* | 1–2 week sprints | INVEST User Stories + Gherkin ACs | Fibonacci story points ($\le 5$ pts) | Definition of Ready ($\ge 85\%$) & Sprint Goal |
| **`shape-up`** | 6-week cycles + 2-week cooldown | Shaped Pitches & Scopes | Fixed Appetite (Small = 1–2 wks, Big = 6 wks) | Betting Table approval & Circuit Breaker |
| **`kanban`** | Continuous pull flow | Backlog items with WIP limits | Cycle time & throughput metrics | WIP column limits & SLA throughput |
| **`gist`** | Iterative experiment loops | Step-projects ($\le 2$ weeks) & Tasks | ICE scoring (Impact, Confidence, Ease) | Metric validation gate to unlock next step |
"""
                if not dry_run:
                    dest_file.write_text(conv_text.rstrip() + "\n" + sec5_text, encoding="utf-8")
                actions_taken.append("Preserved and synced Section 5 Operating Model in .context/conventions.md")

    # 5. Scaffold starter BACKLOG.md inside workspace if absent (preserve existing backlog)
    if not backlog_file.exists() and not dry_run:
        _assert_target_in_workspace(backlog_file, target_dir)
        backlog_file.write_text(generate_starter_backlog_md(operating_model), encoding="utf-8")
        actions_taken.append("Created BACKLOG.md")

    # 6. Optionally copy verification gate & runtime adapters into external workspace
    if copy_adapters:
        adapter_actions = copy_runtime_adapters(
            target_dir=target_dir,
            adapter_target=copy_adapters,
            force=force,
            dry_run=dry_run,
        )
        actions_taken.extend(adapter_actions)

    print("\n✅ Initialization Summary:")
    for a in actions_taken:
        print(f"   ✔ {a}")

    return {
        "status": "success",
        "workspace_dir": str(target_dir),
        "mode": mode,
        "tier": tier,
        "operating_model": operating_model,
        "actions": actions_taken
    }

def prompt_operating_model(default: str = "scrum") -> str:
    """Interactively prompts the user to select an operating delivery model."""
    print("\nSelect delivery operating model:")
    print("  1. scrum     — Iterative sprints, INVEST stories, Fibonacci points (Default)")
    print("  2. shape-up  — 6-week cycles, shaped pitches, appetite budgeting, hill charts")
    print("  3. kanban    — Continuous pull flow, WIP limits, cycle-time optimization")
    print("  4. gist      — High-uncertainty iterative planning (Goals, Ideas, Step-projects, Tasks)")
    try:
        val = input(f"Enter operating model [1-4 or name] (default: {default}): ").strip().lower()
        model_map = {
            "1": "scrum", "scrum": "scrum",
            "2": "shape-up", "shape-up": "shape-up", "shapeup": "shape-up",
            "3": "kanban", "kanban": "kanban",
            "4": "gist", "gist": "gist"
        }
        return model_map.get(val, default) if val else default
    except (EOFError, KeyboardInterrupt):
        return default

def main():
    parser = argparse.ArgumentParser(
        description="Initialize AI PM Sidekick in Standalone or Embedded Mode",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Initialize standalone workspace and launch GUI:
  python3 scripts/init-workspace.py --mode standalone --open

  # Initialize standalone workspace without starting GUI:
  python3 scripts/init-workspace.py --mode standalone --no-gui

  # Initialize embedded mode in current repository:
  python3 scripts/init-workspace.py --mode embedded

  # Initialize embedded mode with enterprise compliance tier:
  python3 scripts/init-workspace.py --mode embedded --tier enterprise

  # Initialize with Shape Up operating model:
  python3 scripts/init-workspace.py --operating-model shape-up

  # Interactively configure workspace options:
  python3 scripts/init-workspace.py --interactive
        """
    )
    parser.add_argument("--mode", choices=["standalone", "embedded"], default="standalone",
                        help="Operating mode: 'standalone' (PM command center) or 'embedded' (codebase-integrated). Default: standalone")
    parser.add_argument("--tier", choices=["lean", "standard", "enterprise"], default="standard",
                        help="Default deliverable tier (lean, standard, enterprise). Default: standard")
    parser.add_argument("--operating-model", choices=["scrum", "shape-up", "kanban", "gist"], default=None,
                        help="Operating delivery model: 'scrum' (default), 'shape-up', 'kanban', or 'gist'")
    parser.add_argument("-i", "--interactive", action="store_true",
                        help="Prompt interactively for workspace options (mode, tier, operating model)")
    add_workspace_arg(parser)
    parser.add_argument("--target-dir", default=None,
                        help="Alias for --workspace (target workspace directory to initialize).")
    parser.add_argument("--no-gui", action="store_true",
                        help="Do not launch the web GUI after initializing (standalone mode only)")
    parser.add_argument("--open", action="store_true",
                        help="Automatically open browser tab when launching web GUI")
    parser.add_argument("--port", type=int, default=3000,
                        help="Port for the PM Command Center GUI server. Default: 3000")
    parser.add_argument("--force", action="store_true",
                        help="Force overwrite existing .context/ templates")
    parser.add_argument("--seed-dogfood", action="store_true",
                        help="Seed AI PM Sidekick's own dogfood example context instead of clean uninitialized templates")
    parser.add_argument("--copy-adapters", nargs="?", const="all", choices=["all", "agy", "claude", "cursor"], default=None,
                        help="When initializing an external --target-dir, copy verify-context-gate.py and runtime adapters (all|agy|claude|cursor)")
    parser.add_argument("--dry-run", action="store_true",
                        help="Show initialization actions without writing to disk")

    args = parser.parse_args()
    cli_ws = args.workspace if args.workspace is not None else args.target_dir
    target_path = get_workspace_dir(cli_ws)

    mode = args.mode
    tier = args.tier
    operating_model = args.operating_model

    if args.interactive:
        print("\n🚀 AI PM Sidekick — Interactive Workspace Setup")
        print("--------------------------------------------------")
        try:
            mode_input = input(f"Select operating mode [standalone | embedded] (default: {mode}): ").strip().lower()
            if mode_input in ["standalone", "embedded"]:
                mode = mode_input
                
            tier_input = input(f"Select artifact tier [lean | standard | enterprise] (default: {tier}): ").strip().lower()
            if tier_input in ["lean", "standard", "enterprise"]:
                tier = tier_input
        except (EOFError, KeyboardInterrupt):
            pass
            
        operating_model = prompt_operating_model(default=operating_model or "scrum")
    elif operating_model is None:
        operating_model = "scrum"

    result = initialize_workspace(
        target_dir=target_path,
        mode=mode,
        tier=tier,
        operating_model=operating_model,
        force=args.force,
        dry_run=args.dry_run,
        seed_dogfood=args.seed_dogfood,
        copy_adapters=args.copy_adapters,
    )

    if args.dry_run:
        print("\n🔍 Dry run complete. No files written.")
        return

    # In standalone mode, launch the GUI when --open is specified (unless --no-gui is set)
    if mode == "standalone" and args.open and not args.no_gui:
        if LAUNCHER_SCRIPT.exists():
            print(f"\n🚀 Launching PM Command Center GUI on port {args.port}...")
            cmd = [sys.executable, str(LAUNCHER_SCRIPT), "--port", str(args.port)]
            if args.open:
                cmd.append("--open")
            try:
                subprocess.run(cmd, env={**os.environ, "PM_SIDEKICK_WORKSPACE": str(target_path)})
            except KeyboardInterrupt:
                print("\nPM Command Center stopped.")
        else:
            print(f"\n⚠️  Launcher script not found at {LAUNCHER_SCRIPT}. Start manually with python3 scripts/launch-ui.py")
    else:
        print(f"\n✨ Workspace initialized in {mode.upper()} mode ({tier.upper()} tier, {operating_model.upper()} model).")
        if mode == "embedded":
            print("💡 The Product Knowledge Core (.context/) is now anchored to this codebase.")
            print("   You can start generating PRDs and User Stories with full architectural context!")
        else:
            print("💡 Start the PM Command Center anytime by running: python3 scripts/launch-ui.py --open")

if __name__ == "__main__":
    main()
