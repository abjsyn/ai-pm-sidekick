#!/usr/bin/env python3
"""
AI PM Sidekick — PM Command Center Web Server & REST API
Launches a local HTTP server with full REST API support for managing skills,
generating deliverables, inspecting artifacts, and testing MCP integrations.

Usage:
  python3 scripts/launch-ui.py [--workspace <dir>] [--port 3000] [--open]
"""

from __future__ import annotations

import os
import sys
import json
import re
import hmac
import secrets
import argparse
import importlib.util
import shutil
import subprocess
import webbrowser
from pathlib import Path
from datetime import datetime
from http.server import SimpleHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from _paths import add_workspace_arg, get_plugin_root, get_plugin_version, get_workspace_dir

# Read-only harness / plugin assets live strictly under PLUGIN_ROOT
PLUGIN_ROOT = get_plugin_root()
UI_DIR = PLUGIN_ROOT / "ui"
UI_VIEWS_DIR = UI_DIR / "views"
UI_STITCH_DIR = UI_DIR / "stitch"
UI_SPECS_DIR = UI_DIR / "specs"
UI_MAIN_FILE = UI_VIEWS_DIR / "pm-command-center.html"
MOCKUP_FILE = UI_MAIN_FILE  # Backwards compatibility alias
ASSETS_DIR = PLUGIN_ROOT / "assets"
SKILLS_DIR = PLUGIN_ROOT / "skills"
TEMPLATES_DIR = PLUGIN_ROOT / "templates"
FRAMEWORKS_DIR = PLUGIN_ROOT / "frameworks"
DIST_DIR = PLUGIN_ROOT / "dist"

# Mutable user workspace state lives strictly under WORKSPACE_DIR
WORKSPACE_DIR = get_workspace_dir()
_CONFIGURED_WORKSPACE_DIR = WORKSPACE_DIR
ROOT_DIR = WORKSPACE_DIR  # Legacy workspace root alias
DOCS_DIR = WORKSPACE_DIR / "docs"
MOCKUPS_DIR = WORKSPACE_DIR / "mockups"
CONTEXT_DIR = WORKSPACE_DIR / ".context"
ENV_FILE = WORKSPACE_DIR / ".env"
ENV_EXAMPLE = WORKSPACE_DIR / ".env.example"

CURRENT_HOST = "127.0.0.1"
CURRENT_PORT = 3000
SESSION_TOKEN = secrets.token_urlsafe(32)
ALLOW_UNSAFE_CLI_EXEC = False
_INBOX_MANAGER = None


def configure_workspace(workspace: Path | str | None = None) -> Path:
    """Bind mutable workspace globals to the resolved target workspace directory."""
    global WORKSPACE_DIR, _CONFIGURED_WORKSPACE_DIR, ROOT_DIR
    global DOCS_DIR, MOCKUPS_DIR, CONTEXT_DIR, ENV_FILE, ENV_EXAMPLE
    ws = (
        Path(workspace).expanduser().resolve()
        if workspace is not None and str(workspace).strip() != ""
        else get_workspace_dir()
    )
    WORKSPACE_DIR = ws
    _CONFIGURED_WORKSPACE_DIR = ws
    ROOT_DIR = ws
    DOCS_DIR = ws / "docs"
    MOCKUPS_DIR = ws / "mockups"
    CONTEXT_DIR = ws / ".context"
    ENV_FILE = ws / ".env"
    ENV_EXAMPLE = ws / ".env.example"
    return ws


def _active_workspace_dir() -> Path:
    if WORKSPACE_DIR != _CONFIGURED_WORKSPACE_DIR:
        return Path(WORKSPACE_DIR).expanduser().resolve()
    if ROOT_DIR != _CONFIGURED_WORKSPACE_DIR:
        return Path(ROOT_DIR).expanduser().resolve()
    return _CONFIGURED_WORKSPACE_DIR


def _active_context_dir() -> Path:
    if CONTEXT_DIR != (_CONFIGURED_WORKSPACE_DIR / ".context"):
        return Path(CONTEXT_DIR).expanduser().resolve()
    return (_active_workspace_dir() / ".context").resolve()


def _active_inbox_workspace_dir() -> Path:
    if CONTEXT_DIR != (_CONFIGURED_WORKSPACE_DIR / ".context"):
        return Path(CONTEXT_DIR).expanduser().resolve().parent
    return _active_workspace_dir()


def _active_docs_dir() -> Path:
    if DOCS_DIR != (_CONFIGURED_WORKSPACE_DIR / "docs"):
        return Path(DOCS_DIR).expanduser().resolve()
    return (_active_workspace_dir() / "docs").resolve()


def _active_mockups_dir() -> Path:
    if MOCKUPS_DIR != (_CONFIGURED_WORKSPACE_DIR / "mockups"):
        return Path(MOCKUPS_DIR).expanduser().resolve()
    return (_active_workspace_dir() / "mockups").resolve()


def _active_env_file() -> Path:
    if ENV_FILE != (_CONFIGURED_WORKSPACE_DIR / ".env"):
        return Path(ENV_FILE).expanduser().resolve()
    return (_active_workspace_dir() / ".env").resolve()


def _active_env_example() -> Path:
    if ENV_EXAMPLE != (_CONFIGURED_WORKSPACE_DIR / ".env.example"):
        return Path(ENV_EXAMPLE).expanduser().resolve()
    ws_example = (_active_workspace_dir() / ".env.example").resolve()
    if ws_example.exists():
        return ws_example
    return (PLUGIN_ROOT / ".env.example").resolve()


def _get_inbox_manager():
    """Loads scripts/manage-inbox.py deterministically from PLUGIN_ROOT."""
    global _INBOX_MANAGER
    if _INBOX_MANAGER is None:
        spec = importlib.util.spec_from_file_location("manage_inbox", PLUGIN_ROOT / "scripts" / "manage-inbox.py")
        if spec is None or spec.loader is None:
            raise RuntimeError("Unable to load scripts/manage-inbox.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _INBOX_MANAGER = mod
    return _INBOX_MANAGER


def resolve_skill_template(skill_id: str, tier: str = "standard"):
    """Resolves explicit skill-to-template mappings without cross-domain globbing."""
    sid = str(skill_id or "").strip()
    t = str(tier or "standard").strip().lower()
    safe_tier = t if t in ("lean", "standard", "enterprise") else "standard"

    template_map = {
        "create-prd": TEMPLATES_DIR / "prd" / f"{safe_tier}.md",
        "create-user-stories": TEMPLATES_DIR / "user-stories" / f"{safe_tier}.md",
        "refine-user-stories": TEMPLATES_DIR / "user-stories" / f"{safe_tier}.md",
        "create-design-brief": TEMPLATES_DIR / "design" / "design-brief.md",
        "validate-idea": TEMPLATES_DIR / "validation" / "idea-validation.md",
    }
    candidate = template_map.get(sid)
    if candidate is not None and candidate.is_file():
        return candidate
    return None

PLACEHOLDER_TOKENS = (
    "your_atlassian_api_token_here",
    "your_github_personal_access_token_here",
    "your_linear_api_key_here",
    "your_figma_personal_access_token_here",
    "your_miro_access_token_here",
    "your_notion_api_token_here",
    "your_stitch_api_key_here",
)

def _is_configured_secret(val):
    if not val or not isinstance(val, str):
        return False
    s = val.strip()
    if not s or "••••" in s or s.endswith("..."):
        return False
    low = s.lower()
    if low.startswith("your_") or s in PLACEHOLDER_TOKENS or (s.startswith("${") and s.endswith("}")):
        return False
    return True

def _read_env_path(target):
    env_vars = {}
    if target.exists():
        with open(target, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if "=" in line:
                    k, v = line.split("=", 1)
                    env_vars[k.strip()] = v.strip().strip("'\"")
    return env_vars

def parse_env_file():
    env_file = _active_env_file()
    if env_file.exists():
        return _read_env_path(env_file)
    return _read_env_path(_active_env_example())

def write_env_file(data):
    env_file = _active_env_file()
    current = _read_env_path(env_file)
    example_defaults = _read_env_path(_active_env_example())
    clear_secrets = set(data.get("clear_secrets") or [])

    def pick_value(payload_key, env_key, fallback=""):
        if payload_key in data and data[payload_key] is not None:
            return str(data[payload_key]).strip()
        if env_key in current:
            return current[env_key]
        return example_defaults.get(env_key, fallback)

    def pick_secret(payload_keys, env_key):
        if isinstance(payload_keys, str):
            payload_keys = (payload_keys,)
        if env_key in clear_secrets or any(
            pk in clear_secrets or bool(data.get(f"clear_{pk}")) for pk in payload_keys
        ):
            return ""
        for pk in payload_keys:
            if pk in data and isinstance(data[pk], str):
                candidate = data[pk].strip()
                # Ignore empty password inputs, masked previews, or truncated/dummy tokens
                if _is_configured_secret(candidate):
                    return candidate
        existing = current.get(env_key, "")
        return existing if _is_configured_secret(existing) else ""

    user_name = pick_value("user_name", "USER_NAME", "Paula (Lead PM)")
    user_email = pick_value("user_email", "USER_EMAIL", "paula.pm@company.com")
    persona = pick_value("persona", "DEFAULT_PERSONA", "paula")
    prd_mode = pick_value("prd_mode", "DEFAULT_PRD_MODE", "standard")
    ac_format = pick_value("ac_format", "DEFAULT_AC_FORMAT", "gherkin")
    story_scale = pick_value("story_scale", "DEFAULT_STORY_SCALE", "fibonacci")
    ui_theme = pick_value("ui_theme", "DEFAULT_UI_THEME", "stitch")

    atlassian_host = pick_value("atlassian_host", "ATLASSIAN_HOST", "")
    atlassian_email = pick_value("atlassian_email", "ATLASSIAN_EMAIL", "")
    atlassian_token = pick_secret("atlassian_token", "ATLASSIAN_API_TOKEN")
    github_token = pick_secret("github_token", "GITHUB_PERSONAL_ACCESS_TOKEN")
    github_owner = pick_value("github_owner", "GITHUB_OWNER", "")
    github_repo = pick_value("github_repo", "GITHUB_REPO", "")
    linear_key = pick_secret(("linear_token", "linear_api_key"), "LINEAR_API_KEY")
    figma_token = pick_secret("figma_token", "FIGMA_ACCESS_TOKEN")
    miro_token = pick_secret("miro_token", "MIRO_ACCESS_TOKEN")
    notion_token = pick_secret("notion_token", "NOTION_API_TOKEN")
    notion_page = pick_value("notion_page", "NOTION_ROOT_PAGE_ID", "")
    stitch_token = pick_secret("stitch_token", "STITCH_API_KEY")

    gemini_key = pick_secret("gemini_api_key", "GEMINI_API_KEY")
    anthropic_key = pick_secret("anthropic_api_key", "ANTHROPIC_API_KEY")
    openai_key = pick_secret("openai_api_key", "OPENAI_API_KEY")
    default_llm_provider = pick_value("default_llm_provider", "DEFAULT_LLM_PROVIDER", "gemini")
    active_engine = pick_value("active_engine", "ACTIVE_ENGINE", "")

    managed_keys = {
        "ACTIVE_ENGINE", "GEMINI_API_KEY", "ANTHROPIC_API_KEY", "OPENAI_API_KEY",
        "DEFAULT_LLM_PROVIDER", "ATLASSIAN_HOST", "ATLASSIAN_EMAIL", "ATLASSIAN_API_TOKEN",
        "GITHUB_PERSONAL_ACCESS_TOKEN", "GITHUB_OWNER", "GITHUB_REPO", "LINEAR_API_KEY",
        "FIGMA_ACCESS_TOKEN", "MIRO_ACCESS_TOKEN", "NOTION_API_TOKEN", "NOTION_ROOT_PAGE_ID",
        "STITCH_API_KEY", "USER_NAME", "USER_EMAIL", "DEFAULT_PERSONA",
        "DEFAULT_PRD_MODE", "DEFAULT_AC_FORMAT", "DEFAULT_STORY_SCALE", "DEFAULT_UI_THEME",
    }

    lines = [
        "# AI PM Sidekick — Credentials & User Preferences",
        "# Saved via PM Command Center UI",
        "",
        "# --- AI Execution Engine (Local CLI or SaaS API Keys) ---",
        f"ACTIVE_ENGINE={active_engine}",
        f"GEMINI_API_KEY={gemini_key}",
        f"ANTHROPIC_API_KEY={anthropic_key}",
        f"OPENAI_API_KEY={openai_key}",
        f"DEFAULT_LLM_PROVIDER={default_llm_provider}",
        "",
        "# --- Atlassian (Jira & Confluence) ---",
        f"ATLASSIAN_HOST={atlassian_host}",
        f"ATLASSIAN_EMAIL={atlassian_email}",
        f"ATLASSIAN_API_TOKEN={atlassian_token}",
        "",
        "# --- GitHub Issues & Milestones ---",
        f"GITHUB_PERSONAL_ACCESS_TOKEN={github_token}",
        f"GITHUB_OWNER={github_owner}",
        f"GITHUB_REPO={github_repo}",
        "",
        "# --- Linear (Cycles, Projects & Issues) ---",
        f"LINEAR_API_KEY={linear_key}",
        "",
        "# --- Figma ---",
        f"FIGMA_ACCESS_TOKEN={figma_token}",
        "",
        "# --- Miro ---",
        f"MIRO_ACCESS_TOKEN={miro_token}",
        "",
        "# --- Notion (Product Wiki & Databases) ---",
        f"NOTION_API_TOKEN={notion_token}",
        f"NOTION_ROOT_PAGE_ID={notion_page}",
        "",
        "# --- Google Stitch ---",
        f"STITCH_API_KEY={stitch_token}",
        "",
        "# --- User Profile & PM Persona ---",
        f"USER_NAME={user_name}",
        f"USER_EMAIL={user_email}",
        f"DEFAULT_PERSONA={persona}",
        "",
        "# --- Skill Execution Defaults ---",
        f"DEFAULT_PRD_MODE={prd_mode}",
        f"DEFAULT_AC_FORMAT={ac_format}",
        f"DEFAULT_STORY_SCALE={story_scale}",
        f"DEFAULT_UI_THEME={ui_theme}",
    ]

    extra_items = [(k, v) for k, v in current.items() if k not in managed_keys]
    if extra_items:
        lines.append("")
        lines.append("# --- Custom Workspace Variables ---")
        for k, v in extra_items:
            lines.append(f"{k}={v}")

    lines.append("")
    env_file.parent.mkdir(parents=True, exist_ok=True)
    with open(env_file, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

DEFAULT_MEMORY_GOVERNANCE = {
    "mode": "inbox",
    "inbox_dir": ".context/.inbox",
    "protected_files": [
        ".context/product.md",
        ".context/strategy-and-constraints.md",
        ".context/decisions.md",
    ],
    "direct_append_files": [
        ".context/discovery.md",
        ".context/architecture.md",
        ".context/conventions.md",
    ],
    "compaction": {
        "max_tokens_per_file": 4000,
        "chars_per_token_estimate": 4,
        "preserve_recent_entries": 5,
    },
}

def _strip_yaml_scalar(raw_val):
    val = raw_val.split("#")[0].strip()
    if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
        val = val[1:-1]
    if val.isdigit():
        return int(val)
    return val

def parse_harness_config():
    config_file = _active_context_dir() / "harness-config.yaml"
    config = {
        "mode": "standalone",
        "default_tier": "standard",
        "operating_model": "scrum",
        "favorite_skills": ["create-prd", "create-user-stories", "refine-user-stories", "create-mockup", "recommend-framework", "sync-backlog"],
        "active_frameworks": ["ost", "wardley", "toc", "rice", "wsjf", "shape-up", "scrum-sprint-delivery", "gist-planning"],
        "mcp_enabled": ["atlassian", "github", "linear", "figma", "miro", "notion", "stitch"],
        "memory_governance": json.loads(json.dumps(DEFAULT_MEMORY_GOVERNANCE)),
    }
    if not config_file.exists():
        return config

    content = config_file.read_text(encoding="utf-8")
    top_key = None
    nested_section = None
    nested_subkey = None

    for raw_line in content.splitlines():
        if not raw_line.strip() or raw_line.lstrip().startswith("#"):
            continue
        indent = len(raw_line) - len(raw_line.lstrip(" "))
        stripped = raw_line.strip()

        if indent == 0:
            nested_section = None
            nested_subkey = None
            if ":" in stripped and not stripped.startswith("-"):
                k, v = stripped.split(":", 1)
                k = k.strip()
                val_clean = v.split("#")[0].strip()
                if val_clean:
                    config[k] = _strip_yaml_scalar(v)
                    top_key = None
                else:
                    top_key = k
                    if k == "memory_governance":
                        nested_section = "memory_governance"
                        if not isinstance(config.get("memory_governance"), dict):
                            config["memory_governance"] = json.loads(json.dumps(DEFAULT_MEMORY_GOVERNANCE))
                    else:
                        config[k] = []
        elif nested_section == "memory_governance":
            mg = config["memory_governance"]
            if stripped.startswith("-"):
                item_val = _strip_yaml_scalar(stripped[1:])
                if item_val != "" and nested_subkey and isinstance(mg.get(nested_subkey), list):
                    mg[nested_subkey].append(str(item_val))
            elif ":" in stripped:
                k, v = stripped.split(":", 1)
                k = k.strip()
                val_clean = v.split("#")[0].strip()
                if indent == 2:
                    if val_clean:
                        mg[k] = _strip_yaml_scalar(v)
                        nested_subkey = None
                    else:
                        nested_subkey = k
                        mg[k] = {} if k == "compaction" else []
                elif indent >= 4 and nested_subkey == "compaction":
                    if not isinstance(mg.get("compaction"), dict):
                        mg["compaction"] = {}
                    if val_clean:
                        mg["compaction"][k] = _strip_yaml_scalar(v)
        else:
            if stripped.startswith("-") and top_key and isinstance(config.get(top_key), list):
                item_val = _strip_yaml_scalar(stripped[1:])
                if item_val != "":
                    config[top_key].append(str(item_val))

    return config

def serialize_harness_config(config):
    mg = config.get("memory_governance")
    if not isinstance(mg, dict):
        mg = DEFAULT_MEMORY_GOVERNANCE
    comp = mg.get("compaction") if isinstance(mg.get("compaction"), dict) else DEFAULT_MEMORY_GOVERNANCE["compaction"]

    lines = [
        "# ==============================================================================",
        "# AI PM Sidekick — Harness Configuration",
        "# Single Source of Truth for Workspace Context, Operating Mode, and Tooling",
        "# ==============================================================================",
        "",
        "# Operating Mode:",
        "#   - standalone: Dedicated PM command workspace (isolated product deliverables in docs/ & mockups/)",
        "#   - embedded: Integrated directly within a software repository / monorepo",
        f"mode: {config.get('mode', 'standalone')}",
        "",
        "# Default Artifact Tier for PRDs, User Stories, and Technical Specs:",
        "#   - lean: Rapid 1-page specs, bullet ACs, MVP focus (Hackathons / Early-stage)",
        "#   - standard: Full INVEST criteria, Gherkin BDD, Fibonacci points, DoD (Growth / Mid-size Agile)",
        "#   - enterprise: Traceability matrix, SOC2/GDPR compliance tags, SLAs, audit logs (Enterprise scale)",
        f"default_tier: {config.get('default_tier', 'standard')}",
        "",
        "# Operating Model:",
        "#   - scrum: Iterative sprint planning, user stories, Fibonacci points, sprint velocity (Default)",
        "#   - shape-up: 6-week cycles, shaped pitches, appetite budgeting, hill charts, no-gos",
        "#   - kanban: Continuous pull flow, WIP limits, cycle-time optimization, backlog queue",
        "#   - gist: High-uncertainty iterative planning (Goals, Ideas, Step-projects, Tasks)",
        f"operating_model: {config.get('operating_model', 'scrum')}",
        "",
        "# Favorite / Pinned Skills for Quick Launcher in PM Command Center & Sidepanel:",
        "favorite_skills:"
    ]
    for s in config.get("favorite_skills", []):
        lines.append(f"  - {s}")
    lines.append("")
    lines.append("# Active Product Strategy, Discovery, Prioritization, and Operations Frameworks (24 Modular Frameworks):")
    lines.append("#   Strategy:")
    lines.append("#     - wardley: Wardley Value Chain Evolution Mapping")
    lines.append("#     - toc: Theory of Constraints (Goldratt bottleneck identification)")
    lines.append("#     - working-backwards-prfaq: Amazon PR/FAQ Press Release & FAQs")
    lines.append("#     - north-star-metric-tree: North Star & Input Metric Tree")
    lines.append("#     - product-positioning: April Dunford 5-component positioning engine")
    lines.append("#     - seven-powers-moats: Hamilton Helmer structural defensibility analysis")
    lines.append("#     - pricing-and-packaging: Van Westendorp & Good-Better-Best tiering")
    lines.append("#   Discovery:")
    lines.append("#     - ost: Opportunity Solution Tree (Teresa Torres continuous discovery)")
    lines.append("#     - jtbd-and-mom-test: Jobs-to-be-Done & The Mom Test customer interviews")
    lines.append("#     - assumption-mapping: 4 Lenses (Desirability, Feasibility, Viability, Usability) & RAT")
    lines.append("#     - experiment-selector: Osterwalder 44-Experiment Selector & Sequencing Engine")
    lines.append("#     - aarrr-and-growth-loops: Pirate metrics funnel diagnostics & compounding growth loops")
    lines.append("#   Prioritization:")
    lines.append("#     - rice: Reach, Impact, Confidence, Effort scoring")
    lines.append("#     - wsjf: Weighted Shortest Job First (Cost of Delay / Duration)")
    lines.append("#     - kano-model: Kano Customer Delight & Hygiene analysis")
    lines.append("#     - ice-and-value-effort: ICE Scoring + 2x2 Value vs Effort matrix")
    lines.append("#     - opportunity-scoring: Ulwick / Olsen Opportunity formula (Importance vs Satisfaction)")
    lines.append("#     - moscow-scope-negotiation: Must/Should/Could/Won't boundaries & Buy-a-Feature")
    lines.append("#   Operations:")
    lines.append("#     - scrum-sprint-delivery: Sprint Goal, INVEST Stories & Velocity Slicing")
    lines.append("#     - shape-up: Basecamp Shaped Pitches, Appetite Budgeting & Hill Charts")
    lines.append("#     - gist-planning: Goals, Ideas, Step-projects, Tasks")
    lines.append("#     - user-story-mapping: Jeff Patton narrative backbone & Walking Skeleton release slices")
    lines.append("#     - pre-mortem-tigers: Shreyas Doshi failure simulation (Tigers, Paper Tigers, Elephants)")
    lines.append("#     - kanban-continuous-flow: Little's Law continuous flow, WIP limits & SLE")
    lines.append("active_frameworks:")
    for f in config.get("active_frameworks", []):
        lines.append(f"  - {f}")
    lines.append("")
    lines.append("# Enabled MCP (Model Context Protocol) Integration Targets:")
    lines.append("mcp_enabled:")
    mcp_comments = {
        "atlassian": "Jira & Confluence",
        "github": "GitHub Issues, PRs, & Milestones",
        "linear": "Linear Issues, Cycles, Projects & Triage",
        "figma": "UI design files & comments",
        "miro": "Visual whiteboards & sticky notes",
        "notion": "Product wikis & database sync",
        "stitch": "Google Stitch Atelier UI"
    }
    for m in config.get("mcp_enabled", []):
        comment = mcp_comments.get(m, "")
        if comment:
            lines.append(f"  - {m}  # {comment}")
        else:
            lines.append(f"  - {m}")

    lines.append("")
    lines.append("# Memory Governance & Context Compaction:")
    lines.append("memory_governance:")
    lines.append(f'  mode: "{mg.get("mode", "inbox")}" # Options: "inbox" (human-gated staging) | "direct" (auto-overwrite)')
    lines.append(f'  inbox_dir: "{mg.get("inbox_dir", ".context/.inbox")}"')
    lines.append("  protected_files:")
    for pf in mg.get("protected_files", DEFAULT_MEMORY_GOVERNANCE["protected_files"]):
        lines.append(f'    - "{pf}"')
    lines.append("  direct_append_files:")
    for df in mg.get("direct_append_files", DEFAULT_MEMORY_GOVERNANCE["direct_append_files"]):
        lines.append(f'    - "{df}"')
    lines.append("  compaction:")
    lines.append(f'    max_tokens_per_file: {comp.get("max_tokens_per_file", 4000)}')
    lines.append(f'    chars_per_token_estimate: {comp.get("chars_per_token_estimate", 4)}')
    lines.append(f'    preserve_recent_entries: {comp.get("preserve_recent_entries", 5)}')
    lines.append("")
    return "\n".join(lines)

def write_harness_config(updates):
    current = parse_harness_config()
    if "mode" in updates and updates["mode"] in ("standalone", "embedded"):
        current["mode"] = updates["mode"]
    if "default_tier" in updates and updates["default_tier"] in ("lean", "standard", "enterprise"):
        current["default_tier"] = updates["default_tier"]
    if "operating_model" in updates and updates["operating_model"] in ("scrum", "shape-up", "kanban", "gist"):
        current["operating_model"] = updates["operating_model"]
    if "favorite_skills" in updates and isinstance(updates["favorite_skills"], list):
        current["favorite_skills"] = [str(x) for x in updates["favorite_skills"]]
    if "active_frameworks" in updates and isinstance(updates["active_frameworks"], list):
        current["active_frameworks"] = [str(x) for x in updates["active_frameworks"]]
    if "mcp_enabled" in updates and isinstance(updates["mcp_enabled"], list):
        current["mcp_enabled"] = [str(x) for x in updates["mcp_enabled"]]
    if "memory_governance" in updates and isinstance(updates["memory_governance"], dict):
        merged_mg = current.get("memory_governance", json.loads(json.dumps(DEFAULT_MEMORY_GOVERNANCE)))
        for k, v in updates["memory_governance"].items():
            if k == "compaction" and isinstance(v, dict):
                merged_mg.setdefault("compaction", {}).update(v)
            else:
                merged_mg[k] = v
        current["memory_governance"] = merged_mg

    yaml_text = serialize_harness_config(current)
    ctx_dir = _active_context_dir()
    ctx_dir.mkdir(parents=True, exist_ok=True)
    config_file = ctx_dir / "harness-config.yaml"
    config_file.write_text(yaml_text, encoding="utf-8")
    return current

def get_mcp_status():
    env_vars = parse_env_file()
    mcp_file = _active_workspace_dir() / "mcp.json"
    mcp_servers = {}
    if mcp_file.exists():
        try:
            mcp_data = json.loads(mcp_file.read_text(encoding="utf-8"))
            mcp_servers = mcp_data.get("mcpServers", {})
        except Exception:
            pass

    atl_host = env_vars.get("ATLASSIAN_HOST", "")
    atl_token = env_vars.get("ATLASSIAN_API_TOKEN", "")
    gh_token = env_vars.get("GITHUB_PERSONAL_ACCESS_TOKEN", "")
    lin_token = env_vars.get("LINEAR_API_KEY", "")
    fig_token = env_vars.get("FIGMA_ACCESS_TOKEN", "")
    miro_token = env_vars.get("MIRO_ACCESS_TOKEN", "")
    not_token = env_vars.get("NOTION_API_TOKEN", "")
    sti_token = env_vars.get("STITCH_API_KEY", "")

    return {
        "atlassian": {
            "configured": bool(atl_host and "your-domain" not in atl_host and _is_configured_secret(atl_token)),
            "host": atl_host or "Not configured",
            "email": env_vars.get("ATLASSIAN_EMAIL", "Not configured"),
            "has_token": _is_configured_secret(atl_token),
            "in_mcp_json": "atlassian" in mcp_servers
        },
        "github": {
            "configured": _is_configured_secret(gh_token),
            "has_token": _is_configured_secret(gh_token),
            "owner": env_vars.get("GITHUB_OWNER", ""),
            "repo": env_vars.get("GITHUB_REPO", ""),
            "in_mcp_json": "github" in mcp_servers
        },
        "linear": {
            "configured": _is_configured_secret(lin_token),
            "has_token": _is_configured_secret(lin_token),
            "in_mcp_json": "linear" in mcp_servers
        },
        "figma": {
            "configured": _is_configured_secret(fig_token),
            "has_token": _is_configured_secret(fig_token),
            "in_mcp_json": "figma" in mcp_servers
        },
        "miro": {
            "configured": _is_configured_secret(miro_token),
            "has_token": _is_configured_secret(miro_token),
            "in_mcp_json": "miro" in mcp_servers
        },
        "notion": {
            "configured": _is_configured_secret(not_token),
            "has_token": _is_configured_secret(not_token),
            "root_page_id": env_vars.get("NOTION_ROOT_PAGE_ID", ""),
            "in_mcp_json": "notion" in mcp_servers
        },
        "stitch": {
            "configured": _is_configured_secret(sti_token),
            "has_token": _is_configured_secret(sti_token),
            "in_mcp_json": "stitch" in mcp_servers
        },
        "local_daemon": {
            "configured": True,
            "endpoint": f"ws://127.0.0.1:{CURRENT_PORT}/bridge"
        }
    }

def get_context_overview():
    config = parse_harness_config()
    files = {}
    
    context_titles = {
        "product.md": "Product Vision, Personas & OKRs",
        "discovery.md": "Active Outcomes & Opportunity Solution Tree (OST)",
        "strategy-and-constraints.md": "Wardley Value Chain & Bottlenecks",
        "architecture.md": "Architecture, Tech Stack & Data Models",
        "conventions.md": "Conventions, DoR & Gherkin Standards",
        "decisions.md": "Product Decision Log (PDR/ADR)",
        "harness-config.yaml": "Harness Configuration"
    }
    
    cli_prompts = {
        "product.md": "/ingest-context Ingest product vision, personas, and OKRs into .context/product.md",
        "discovery.md": "/apply-framework opportunity-solution-tree Map outcomes to customer opportunities",
        "strategy-and-constraints.md": "/apply-framework wardley-mapping Evaluate build-vs-buy and bottlenecks",
        "architecture.md": "/ingest-context Ingest database schemas and API boundaries into .context/architecture.md",
        "conventions.md": "/create-prd Ground PRD with team Definition of Ready and Gherkin BDD criteria",
        "decisions.md": "/validate-idea Record key product decisions and trade-offs into .context/decisions.md"
    }

    ctx_dir = _active_context_dir()
    ws_dir = _active_inbox_workspace_dir()
    if ctx_dir.exists():
        for p in sorted(ctx_dir.glob("*")):
            if p.name.startswith("."):
                continue
            content = p.read_text(encoding="utf-8")
            stat = p.stat()
            lines = len(content.splitlines())
            words = len(content.split())
            
            if p.suffix == ".md":
                has_h1 = bool(re.search(r"^#\s+", content, re.MULTILINE))
                has_h2 = len(re.findall(r"^##\s+", content, re.MULTILINE)) >= 2
                score = min(100, int((words / 350.0) * 50) + (30 if has_h1 else 0) + (20 if has_h2 else 0))
                if re.search(r"CONTEXT_STATUS:\s*UNINITIALIZED", content, re.IGNORECASE):
                    score = min(score, 15)
                    status = "Needs Hydration"
                    color = "red"
                elif score >= 80:
                    status = "Complete"
                    color = "emerald"
                elif score >= 50:
                    status = "In Progress"
                    color = "amber"
                else:
                    status = "Needs Hydration"
                    color = "red"
            else:
                score = 100 if lines > 10 else 50
                status = "Configured"
                color = "blue"
                
            files[p.name] = {
                "name": p.name,
                "filename": p.name,
                "title": context_titles.get(p.name, p.name),
                "description": context_titles.get(p.name, p.name),
                "content": content,
                "lines": lines,
                "words": words,
                "bytes": stat.st_size,
                "modified_iso": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M"),
                "score": score,
                "completeness_score": score,
                "status": status,
                "color": color,
                "suggested_prompt": cli_prompts.get(p.name, f"/ingest-context Update .context/{p.name}"),
                "cli_prompt": cli_prompts.get(p.name, f"/ingest-context Update .context/{p.name}")
            }
            
    mcp_status = get_mcp_status()
    inbox_patches = []
    try:
        inbox_patches = _get_inbox_manager().list_patches(ctx_dir, workspace_dir=ws_dir)
    except Exception:
        inbox_patches = []
    stale_inbox_count = sum(1 for p in inbox_patches if p.get("stale"))

    return {
        "config": config,
        "files": files,
        "files_list": list(files.values()),
        "mcp_status": mcp_status,
        "inbox": {
            "pending_count": len(inbox_patches),
            "stale_count": stale_inbox_count,
        },
        "summary": {
            "total_files": len(files),
            "total_words": sum(f["words"] for f in files.values()),
            "average_completeness": int(sum(f["score"] for f in files.values()) / max(1, len(files))),
            "mode": config.get("mode", "standalone"),
            "default_tier": config.get("default_tier", "standard")
        }
    }

def get_all_skills():
    manifest_file = DIST_DIR / "harness-manifest.json"
    if manifest_file.is_file():
        try:
            manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
            manifest_skills = manifest.get("skills", [])
            if manifest_skills:
                skills = []
                for entry in manifest_skills:
                    sid = entry.get("id", "")
                    if not sid:
                        continue
                    skills.append({
                        "id": sid,
                        "name": entry.get("name", sid.replace("-", " ").title()),
                        "description": entry.get("description") or f"Canonical skill {sid}",
                        "category": entry.get("category", "knowledge"),
                        "icon": entry.get("icon", "extension"),
                        "color": entry.get("color", "text-zinc-400"),
                        "path": f"skills/{sid}/SKILL.md",
                    })
                return skills
        except Exception:
            pass

    skills = []
    if SKILLS_DIR.exists():
        for skill_file in sorted(SKILLS_DIR.glob("*/SKILL.md")):
            folder_name = skill_file.parent.name
            content = skill_file.read_text(encoding="utf-8")
            frontmatter_match = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", content, re.DOTALL)
            skill_id = folder_name
            display_name = ""
            category = "knowledge"
            icon = "extension"
            color = "text-zinc-400"
            desc = ""
            if frontmatter_match:
                yaml_text = frontmatter_match.group(1)
                for key in ("name", "display_name", "category", "icon", "color"):
                    m = re.search(rf"^{key}:\s*(.+)$", yaml_text, re.MULTILINE)
                    if m:
                        val = m.group(1).strip().strip("'\"")
                        if key == "name":
                            skill_id = val
                        elif key == "display_name":
                            display_name = val
                        elif key == "category":
                            category = val
                        elif key == "icon":
                            icon = val
                        elif key == "color":
                            color = val
                desc_match = re.search(r"^description:\s*(?:>[-+]?|\|[-+]?)\s*\n((?:\s+[^\n]*\n?)+)", yaml_text, re.MULTILINE)
                if not desc_match:
                    desc_match = re.search(r"^description:\s*(.+)$", yaml_text, re.MULTILINE)
                if desc_match:
                    desc = re.sub(r"\s+", " ", desc_match.group(1)).strip().strip("'\"")

            skills.append({
                "id": skill_id,
                "name": display_name or skill_id.replace("-", " ").title(),
                "description": desc or f"Canonical skill {skill_id}",
                "category": category,
                "icon": icon,
                "color": color,
                "path": str(skill_file.relative_to(PLUGIN_ROOT)).replace("\\", "/")
            })
    return skills

def resolve_skill_file(skill_id):
    if not isinstance(skill_id, str) or not skill_id.strip():
        raise ValueError("Missing 'skill' parameter")
    skill_id = skill_id.strip()
    if any(token in skill_id for token in ("/", "\\", "..")) or skill_id.startswith("."):
        raise ValueError("Invalid skill id")

    target = (SKILLS_DIR / skill_id / "SKILL.md").resolve()
    skills_root = SKILLS_DIR.resolve()
    if skills_root not in target.parents or target.name != "SKILL.md":
        raise ValueError("Invalid skill id")
    if not target.is_file():
        raise FileNotFoundError(f"Skill not found: {skill_id}")
    return target

def read_skill_content(skill_id):
    target = resolve_skill_file(skill_id)
    content = target.read_text(encoding="utf-8")
    return {
        "skill": skill_id.strip(),
        "path": str(target.relative_to(PLUGIN_ROOT)).replace("\\", "/"),
        "content": content
    }

def save_skill_content(data):
    if _active_workspace_dir() != PLUGIN_ROOT.resolve():
        raise PermissionError("Cannot modify read-only plugin skills from an external workspace")
    skill_id = data.get("skill", "")
    content = data.get("content")
    if not isinstance(content, str):
        raise ValueError("Missing 'content' parameter")
    target = resolve_skill_file(skill_id)
    target.write_text(content, encoding="utf-8")
    rel_skill = str(target.relative_to(PLUGIN_ROOT)).replace("\\", "/")
    return {
        "success": True,
        "skill": skill_id.strip(),
        "path": rel_skill,
        "message": f"Saved {rel_skill}"
    }

def get_all_artifacts():
    artifacts = []
    ws_dir = _active_workspace_dir()
    docs_dir = _active_docs_dir()
    mockups_dir = _active_mockups_dir()
    
    # 1. Scan docs/**/*.md
    if docs_dir.exists():
        for p in sorted(docs_dir.rglob("*")):
            if p.is_dir() or p.name.startswith(".") or p.name in (".gitkeep", "README.md"):
                continue
            if p.suffix in (".md", ".txt", ".json", ".html"):
                stat = p.stat()
                rel_path = "docs/" + str(p.relative_to(docs_dir)).replace("\\", "/")
                
                # Classify type
                if "prds" in rel_path.lower() or "prd" in p.name.lower():
                    ftype = "PRD"
                elif "stories" in rel_path.lower() or "stor" in p.name.lower():
                    ftype = "User Stories"
                elif "validation" in rel_path.lower() or "validat" in p.name.lower():
                    ftype = "Validation"
                elif p.suffix == ".html":
                    ftype = "Mockup"
                else:
                    ftype = "Product Spec"
                    
                artifacts.append({
                    "filename": p.name,
                    "path": rel_path,
                    "size_bytes": stat.st_size,
                    "size_kb": round(stat.st_size / 1024, 1),
                    "modified_iso": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M"),
                    "type": ftype,
                    "is_html": p.suffix == ".html"
                })

    # 2. Scan mockups/**/*.html
    if mockups_dir.exists():
        for p in sorted(mockups_dir.rglob("*.html")):
            if p.is_dir() or p.name.startswith("."):
                continue
            stat = p.stat()
            rel_path = "mockups/" + str(p.relative_to(mockups_dir)).replace("\\", "/")
            artifacts.append({
                "filename": p.name,
                "path": rel_path,
                "size_bytes": stat.st_size,
                "size_kb": round(stat.st_size / 1024, 1),
                "modified_iso": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M"),
                "type": "Mockup",
                "is_html": True
            })

    # 3. BACKLOG.md in workspace root
    backlog_file = ws_dir / "BACKLOG.md"
    if backlog_file.exists():
        stat = backlog_file.stat()
        artifacts.append({
            "filename": "BACKLOG.md",
            "path": "BACKLOG.md",
            "size_bytes": stat.st_size,
            "size_kb": round(stat.st_size / 1024, 1),
            "modified_iso": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M"),
            "type": "Backlog",
            "is_html": False
        })
        
    artifacts.sort(key=lambda x: x["modified_iso"], reverse=True)
    return artifacts

def is_allowed_artifact_path(target_path: Path) -> bool:
    ws_res = _active_workspace_dir()
    docs_res = _active_docs_dir()
    mockups_res = _active_mockups_dir()
    backlog_res = (ws_res / "BACKLOG.md").resolve()
    try:
        target_res = target_path.resolve()
    except OSError:
        return False

    try:
        ws_rel = target_res.relative_to(ws_res)
        if not ws_rel.parts or any(part.startswith(".") for part in ws_rel.parts):
            return False
    except ValueError:
        pass

    if target_res == backlog_res:
        return True

    for allowed_root in (docs_res, mockups_res):
        try:
            rel = target_res.relative_to(allowed_root)
        except ValueError:
            continue
        if rel.parts and not any(part.startswith(".") for part in rel.parts):
            return True
    return False


def save_artifact(data):
    filepath = data.get("path") or data.get("filepath")
    filename = data.get("filename")
    content = data.get("content", "")
    art_type = data.get("type", "Spec")

    if not filepath and filename:
        if filename.endswith(".html"):
            filepath = f"mockups/{filename}"
        elif "prd" in filename.lower():
            filepath = f"docs/prds/{filename}"
        elif "stor" in filename.lower():
            filepath = f"docs/stories/{filename}"
        elif "validat" in filename.lower():
            filepath = f"docs/validation/{filename}"
        else:
            filepath = f"docs/{filename}"

    if not filepath:
        raise ValueError("Missing 'path' or 'filename' parameter")

    ws_dir = _active_workspace_dir()
    target = (ws_dir / filepath).resolve()
    if not is_allowed_artifact_path(target):
        raise PermissionError("Writing outside docs/, mockups/, or BACKLOG.md is prohibited")
    try:
        rel_str = str(target.relative_to(ws_dir)).replace("\\", "/")
    except ValueError:
        docs_res = _active_docs_dir()
        mockups_res = _active_mockups_dir()
        if docs_res in target.parents:
            rel_str = "docs/" + str(target.relative_to(docs_res)).replace("\\", "/")
        elif mockups_res in target.parents:
            rel_str = "mockups/" + str(target.relative_to(mockups_res)).replace("\\", "/")
        else:
            rel_str = target.name

    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    stat = target.stat()

    return {
        "success": True,
        "path": rel_str,
        "filename": target.name,
        "size_kb": round(stat.st_size / 1024, 1),
        "type": art_type,
        "message": f"Saved {rel_str} ({round(stat.st_size / 1024, 1)} KB)"
    }

def compile_prompt_payload(data):
    skill_id = data.get("skill_id", "create-prd")
    user_input = data.get("user_input", "").strip()
    tier = data.get("tier", "standard").lower()
    framework_id = data.get("framework_id", "")
    context_files = data.get("context_files", ["product.md", "conventions.md"])
    stage = data.get("stage", "generate")  # "clarify" or "generate"
    answers = data.get("answers", [])  # list of {question, answer}

    # 1. Read Skill (from read-only PLUGIN_ROOT)
    skill_body = f"Execute product management skill: {skill_id}"
    skill_name = skill_id
    if not any(tok in str(skill_id) for tok in ("/", "\\", "..")) and not str(skill_id).startswith("."):
        skill_file = SKILLS_DIR / skill_id / "SKILL.md"
        if skill_file.exists():
            skill_text = skill_file.read_text(encoding="utf-8")
            fm_match = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", skill_text, re.DOTALL)
            if fm_match:
                skill_body = fm_match.group(2).strip()
                name_m = re.search(r"^name:\s*(.+)$", fm_match.group(1), re.MULTILINE)
                if name_m:
                    skill_name = name_m.group(1).strip()
            else:
                skill_body = skill_text.strip()

    # 2. Read Framework (from read-only PLUGIN_ROOT)
    framework_info = ""
    if (
        framework_id
        and framework_id not in ("none", "direct")
        and not any(tok in str(framework_id) for tok in ("/", "\\", ".."))
    ):
        fw_matches = list(FRAMEWORKS_DIR.glob(f"*/{framework_id}.md"))
        if fw_matches:
            fw_path = fw_matches[0]
            fw_text = fw_path.read_text(encoding="utf-8")
            framework_info = f"\n\n### 🗺️ Active Thinking Lens: Framework `{framework_id}`\n{fw_text}"

    # 3. Read Skill-Specific Template Guidelines (explicit mapping; never cross-domain globbing)
    template_info = ""
    tpl_file = resolve_skill_template(skill_id, tier)
    template_rel_path = None
    if tpl_file is not None:
        template_rel_path = str(tpl_file.relative_to(PLUGIN_ROOT)).replace("\\", "/")
        template_info = f"\n\n### 📐 Artifact Tier Template Guidelines (`{tier.upper()}` — `{template_rel_path}`)\n{tpl_file.read_text(encoding='utf-8')}"

    # 4. Hydrate Context Files (from active WORKSPACE_DIR)
    hydrated_context_blocks = []
    context_summary = []
    ctx_dir = _active_context_dir()
    if ctx_dir.exists():
        harness_cfg_file = ctx_dir / "harness-config.yaml"
        if harness_cfg_file.exists():
            h_text = harness_cfg_file.read_text(encoding="utf-8")
            hydrated_context_blocks.append(f"#### `.context/harness-config.yaml`\n```yaml\n{h_text}\n```")

        for cf in context_files:
            if cf == "harness-config.yaml":
                continue
            if not isinstance(cf, str) or "/" in cf or "\\" in cf or ".." in cf or cf.startswith("."):
                continue
            cf_path = ctx_dir / cf
            if cf_path.exists():
                c_text = cf_path.read_text(encoding="utf-8")
                hydrated_context_blocks.append(f"#### `.context/{cf}`\n{c_text}")
                context_summary.append({"filename": cf, "words": len(c_text.split()), "lines": len(c_text.splitlines())})

    context_str = "\n\n".join(hydrated_context_blocks)

    # 5. Build System Prompt & User Prompt
    system_prompt = f"""You are AI PM Sidekick, an elite principal product management AI partner.
You operate within a local product repository with strict context isolation.

### 🧭 Operating Directives
1. Hydrate Grounded Reality: Strictly reference real product personas, constraints, and architecture provided in context. Never hallucinate fake enterprise constraints when real ones exist.
2. Zero Context Contamination: Internal UI files in ui/ are quarantined. Only generate user-facing product deliverables for docs/ or mockups/.
3. Tier Adherence: Produce deliverables strictly matching the active tier ({tier.upper()}).
4. INVEST & Gherkin Standard: User stories must satisfy INVEST criteria and include Gherkin Given-When-Then BDD scenarios.
5. Memory Inbox Governance: Never overwrite protected `.context/product.md`, `.context/strategy-and-constraints.md`, or `.context/decisions.md` directly; propose updates as staged `.context/.inbox/` patches for human review.

### 🛠️ Active Skill Instructions: `{skill_name}`
{skill_body}
{framework_info}
{template_info}"""

    if stage == "clarify":
        user_prompt = f"""## 🎯 Product Task Briefing
{user_input if user_input else f"Execute {skill_id} based on active product context."}

---

## 🏛️ Grounding Product Context (.context/)
{context_str}

---

## 🛑 Socratic Clarifying Gate Execution
Analyze the task briefing and the product context above.
Identify 2 to 4 critical missing requirements, unvalidated assumptions, or architecture ambiguities.
Output them as a JSON array of questions, formatted exactly as:
```json
[
  {{
    "id": 1,
    "question": "Specific, actionable question for the PM",
    "why_it_matters": "Why this decision impacts scope, architecture, or customer value"
  }}
]
```
If requirements are completely clear with no missing gaps, return an empty array `[]`."""
    else:  # stage == "generate"
        answers_str = ""
        if answers:
            answers_str = "### 💬 Clarifications & Decisions from PM:\n"
            for idx, a in enumerate(answers, 1):
                q = a.get("question", f"Question {idx}")
                ans = a.get("answer", "Assumed default")
                answers_str += f"- **Q**: {q}\n  **A**: {ans}\n"
            answers_str += "\n"

        user_prompt = f"""## 🎯 Product Task Briefing
{user_input if user_input else f"Execute {skill_id} based on active product context."}

{answers_str}---

## 🏛️ Grounding Product Context (.context/)
{context_str}

---

## 🚀 Execution Instructions
Generate the complete, production-grade deliverable adhering strictly to the {tier.upper()} tier format.
Adhere to INVEST criteria, Gherkin BDD scenarios, and concrete acceptance criteria.

At the very end of your response, output a distinct section formatted as:
---
## 🧠 Proposed Compounding Knowledge Write-Back
- **Staged Protected Patch (`.context/.inbox/`)**: (Proposed update for `.context/decisions.md`, `.context/product.md`, or `.context/strategy-and-constraints.md` — staged in `.context/.inbox/` via `scripts/manage-inbox.py stage`, never overwritten directly)
- **Discovery Insight (`.context/discovery.md`)**: (Verified customer or market evidence to append to `.context/discovery.md`)
- **Architecture / Convention Rule (`.context/architecture.md` / `.context/conventions.md`)**: (Technical constraint or team convention to append after confirmation)
"""

    full_bundle = f"""# 🚀 AI PM Sidekick Hydrated Prompt Bundle
# Skill: {skill_name} | Tier: {tier.upper()} | Stage: {stage.upper()}

## System Instructions
{system_prompt}

---

## Task & Grounded Context
{user_prompt}
"""

    return {
        "success": True,
        "skill_id": skill_id,
        "skill_name": skill_name,
        "tier": tier,
        "template_path": template_rel_path,
        "framework_id": framework_id,
        "stage": stage,
        "system_prompt": system_prompt,
        "user_prompt": user_prompt,
        "full_bundle": full_bundle,
        "context_summary": context_summary
    }

def detect_local_clis():
    """
    Detect installed local AI CLIs on system PATH in priority order:
      1. agy (Antigravity CLI)
      2. gemini (Gemini CLI)
      3. claude (Claude Code CLI)
      4. cursor / agent (Cursor CLI)
    """
    specs = [
        ("agy", "Antigravity CLI", True),
        ("gemini", "Gemini CLI", True),
        ("claude", "Claude Code CLI", True),
        ("cursor", "Cursor CLI", False),
        ("agent", "Cursor Agent CLI", False),
    ]
    detected = []
    seen_cursor = False
    for bin_name, display_name, can_exec in specs:
        if bin_name in ("cursor", "agent") and seen_cursor:
            continue
        p = shutil.which(bin_name)
        if p:
            if bin_name in ("cursor", "agent"):
                seen_cursor = True
            detected.append({
                "id": bin_name,
                "name": display_name,
                "path": p,
                "can_execute": can_exec,
                "type": "cli" if can_exec else "ide",
                "label": f"{display_name} ({bin_name})"
            })
    return detected

def resolve_active_engine(env_vars=None, detected=None):
    """
    Resolves the active AI engine based on saved preference, installed local CLIs, or API keys.
    Returns: 'cli:agy' | 'cli:gemini' | 'cli:claude' | 'companion:cursor' | 'api:gemini' | 'bundle_only'
    """
    if env_vars is None:
        env_vars = parse_env_file()
    if detected is None:
        detected = detect_local_clis()

    saved_engine = env_vars.get("ACTIVE_ENGINE", "").strip()
    exec_ids = [c["id"] for c in detected if c.get("can_execute")]
    ide_ids = [c["id"] for c in detected if not c.get("can_execute")]

    gemini_key = bool(env_vars.get("GEMINI_API_KEY") or os.environ.get("GEMINI_API_KEY"))
    anthropic_key = bool(env_vars.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_API_KEY"))
    openai_key = bool(env_vars.get("OPENAI_API_KEY") or os.environ.get("OPENAI_API_KEY"))
    default_llm = env_vars.get("DEFAULT_LLM_PROVIDER", "gemini")

    # If user explicitly configured an engine in .env, honor it if valid
    if saved_engine:
        if saved_engine.startswith("cli:") and saved_engine[4:] in exec_ids:
            return saved_engine
        if saved_engine == "companion:cursor" and ide_ids:
            return saved_engine
        if saved_engine == "bundle_only":
            return saved_engine
        if saved_engine == "api:gemini" and gemini_key:
            return saved_engine
        if saved_engine == "api:anthropic" and anthropic_key:
            return saved_engine
        if saved_engine == "api:openai" and openai_key:
            return saved_engine

    # Priority 1: Local authenticated CLIs (agy > gemini > claude)
    for cid in ("agy", "gemini", "claude"):
        if cid in exec_ids:
            return f"cli:{cid}"

    # Priority 2: Configured .env REST API keys
    if default_llm == "gemini" and gemini_key: return "api:gemini"
    if default_llm == "anthropic" and anthropic_key: return "api:anthropic"
    if default_llm == "openai" and openai_key: return "api:openai"
    if gemini_key: return "api:gemini"
    if anthropic_key: return "api:anthropic"
    if openai_key: return "api:openai"

    # Priority 3: Cursor / Terminal Companion
    if ide_ids:
        return "companion:cursor"

    # Fallback: Smart Prompt Bundle
    return "bundle_only"

def execute_ai_call(data):
    payload = compile_prompt_payload(data)
    stage = data.get("stage", "generate")
    selected_engine = data.get("engine") or data.get("active_engine")
    provider = data.get("provider")

    env_vars = parse_env_file()
    detected = detect_local_clis()
    executable_map = {c["id"]: c for c in detected if c.get("can_execute")}

    gemini_key = env_vars.get("GEMINI_API_KEY") or os.environ.get("GEMINI_API_KEY")
    anthropic_key = env_vars.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_API_KEY")
    openai_key = env_vars.get("OPENAI_API_KEY") or os.environ.get("OPENAI_API_KEY")
    default_provider = env_vars.get("DEFAULT_LLM_PROVIDER", "gemini")

    # Determine execution target
    target_type = None  # "cli" or "api"
    target_id = None    # e.g., "agy", "gemini"

    if selected_engine:
        if selected_engine.startswith("cli:"):
            cid = selected_engine[4:]
            if cid in executable_map:
                target_type = "cli"
                target_id = cid
        elif selected_engine.startswith("api:"):
            p = selected_engine[4:]
            if (p == "gemini" and gemini_key) or (p == "anthropic" and anthropic_key) or (p == "openai" and openai_key):
                target_type = "api"
                target_id = p
        elif selected_engine in ("companion:cursor", "bundle_only"):
            return {
                "mode": "bundle_only",
                "message": "IDE Companion Mode active. Copy the hydrated prompt to run in your terminal or Cursor, then paste the output below.",
                "bundle": payload["full_bundle"],
                "system_prompt": payload["system_prompt"],
                "user_prompt": payload["user_prompt"],
                "payload": payload
            }

    # If no target specified, check Priority 1: Local CLI (agy > gemini > claude)
    if not target_type:
        for cid in ("agy", "gemini", "claude"):
            if cid in executable_map:
                target_type = "cli"
                target_id = cid
                break

    # Priority 2: Configured REST API keys
    if not target_type:
        if provider == "gemini" and gemini_key: target_type, target_id = "api", "gemini"
        elif provider == "anthropic" and anthropic_key: target_type, target_id = "api", "anthropic"
        elif provider == "openai" and openai_key: target_type, target_id = "api", "openai"
        elif default_provider == "gemini" and gemini_key: target_type, target_id = "api", "gemini"
        elif default_provider == "anthropic" and anthropic_key: target_type, target_id = "api", "anthropic"
        elif default_provider == "openai" and openai_key: target_type, target_id = "api", "openai"
        elif gemini_key: target_type, target_id = "api", "gemini"
        elif anthropic_key: target_type, target_id = "api", "anthropic"
        elif openai_key: target_type, target_id = "api", "openai"

    # If neither local CLI nor API key is available:
    if not target_type:
        return {
            "mode": "bundle_only",
            "message": "No local CLI (agy/gemini/claude) or .env API key detected. Switch to Smart Prompt Bundle mode.",
            "bundle": payload["full_bundle"],
            "system_prompt": payload["system_prompt"],
            "user_prompt": payload["user_prompt"],
            "payload": payload
        }

    system_prompt = payload["system_prompt"]
    user_prompt = payload["user_prompt"]
    combined_prompt = f"{system_prompt}\n\n---\n\n{user_prompt}"

    try:
        response_text = ""
        active_engine_name = f"{target_type}:{target_id}"

        if target_type == "cli":
            cli_info = executable_map[target_id]
            cmd = [cli_info["path"]]
            if ALLOW_UNSAFE_CLI_EXEC:
                if target_id in ("agy", "claude"):
                    cmd.append("--dangerously-skip-permissions")
                elif target_id == "gemini":
                    cmd.append("-y")
            cmd.extend(["-p", combined_prompt])
            res = subprocess.run(
                cmd,
                cwd=_active_workspace_dir(),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                timeout=120
            )
            if res.returncode != 0:
                err_msg = res.stderr.strip() or res.stdout.strip() or f"CLI exited with code {res.returncode}"
                # If a REST API key is available and was not explicitly pinned, attempt fallback to API
                if (gemini_key or anthropic_key or openai_key) and not selected_engine:
                    if gemini_key: target_type, target_id = "api", "gemini"
                    elif anthropic_key: target_type, target_id = "api", "anthropic"
                    elif openai_key: target_type, target_id = "api", "openai"
                else:
                    raise RuntimeError(err_msg)
            else:
                response_text = res.stdout.strip()
                if not response_text and res.stderr.strip():
                    response_text = res.stderr.strip()

        if target_type == "api":
            if target_id == "gemini":
                url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={gemini_key}"
                req_body = {
                    "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                    "systemInstruction": {"parts": [{"text": system_prompt}]},
                    "generationConfig": {"temperature": 0.4, "maxOutputTokens": 8192}
                }
                req = Request(url, data=json.dumps(req_body).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
                with urlopen(req, timeout=60) as res:
                    res_data = json.loads(res.read().decode("utf-8"))
                    candidates = res_data.get("candidates", [])
                    if candidates and "content" in candidates[0]:
                        parts = candidates[0]["content"].get("parts", [])
                        response_text = "".join(p.get("text", "") for p in parts)

            elif target_id == "openai":
                url = "https://api.openai.com/v1/chat/completions"
                req_body = {
                    "model": "gpt-4o",
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt}
                    ],
                    "temperature": 0.4
                }
                req = Request(url, data=json.dumps(req_body).encode("utf-8"), headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {openai_key}"
                }, method="POST")
                with urlopen(req, timeout=60) as res:
                    res_data = json.loads(res.read().decode("utf-8"))
                    response_text = res_data["choices"][0]["message"]["content"]

            elif target_id == "anthropic":
                url = "https://api.anthropic.com/v1/messages"
                req_body = {
                    "model": "claude-3-5-sonnet-20241022",
                    "max_tokens": 4096,
                    "system": system_prompt,
                    "messages": [{"role": "user", "content": user_prompt}],
                    "temperature": 0.4
                }
                req = Request(url, data=json.dumps(req_body).encode("utf-8"), headers={
                    "Content-Type": "application/json",
                    "x-api-key": anthropic_key,
                    "anthropic-version": "2023-06-01"
                }, method="POST")
                with urlopen(req, timeout=60) as res:
                    res_data = json.loads(res.read().decode("utf-8"))
                    response_text = "".join(b.get("text", "") for b in res_data.get("content", []))

        if stage == "clarify":
            questions = []
            json_m = re.search(r"```(?:json)?\s*(\[\s*\{.*?\}\s*\])\s*```", response_text, re.DOTALL)
            if json_m:
                try:
                    questions = json.loads(json_m.group(1))
                except Exception:
                    pass
            if not questions:
                q_matches = re.findall(r"(?:^|\n)\s*(?:\d+[\.\)]|\-|\*)\s*(.+?)(?=\n\s*(?:\d+[\.\)]|\-|\*)|\Z)", response_text, re.DOTALL)
                for idx, qm in enumerate(q_matches[:4], 1):
                    clean_q = qm.strip().split("\n")[0]
                    questions.append({"id": idx, "question": clean_q, "why_it_matters": "Clarifies scope before execution"})
                    
            return {
                "mode": "ai_executed",
                "stage": "clarify",
                "engine": active_engine_name,
                "provider": active_engine_name,
                "questions": questions,
                "raw_text": response_text
            }
        else:
            artifact_content = response_text
            write_back_snippet = ""
            wb_match = re.search(r"(?:---|\n)\s*##\s*🧠\s*Proposed Compounding Knowledge Write-Back\s*\n(.*)$", response_text, re.DOTALL | re.IGNORECASE)
            if wb_match:
                write_back_snippet = wb_match.group(1).strip()
                artifact_content = response_text[:wb_match.start()].strip()
                
            return {
                "mode": "ai_executed",
                "stage": "generate",
                "engine": active_engine_name,
                "provider": active_engine_name,
                "artifact": artifact_content,
                "write_back": write_back_snippet,
                "artifact_content": artifact_content,
                "write_back_snippet": write_back_snippet,
                "raw_text": response_text
            }

    except Exception as e:
        return {
            "mode": "bundle_only",
            "error": str(e),
            "message": f"AI execution error ({target_type}:{target_id}): {e}. Switched to Smart Prompt Bundle mode.",
            "bundle": payload["full_bundle"],
            "system_prompt": payload["system_prompt"],
            "user_prompt": payload["user_prompt"],
            "payload": payload
        }

def get_git_version():
    """Returns canonical plugin version from VERSION file, falling back to git tags if missing."""
    try:
        return f"v{get_plugin_version(PLUGIN_ROOT)}"
    except Exception:
        pass
    try:
        res = subprocess.run(
            ["git", "describe", "--tags", "--abbrev=0"],
            cwd=str(PLUGIN_ROOT),
            capture_output=True,
            text=True,
            check=True
        )
        tag = res.stdout.strip()
        if tag:
            return tag
    except Exception:
        pass
    try:
        res = subprocess.run(
            ["git", "describe", "--tags", "--always"],
            cwd=str(PLUGIN_ROOT),
            capture_output=True,
            text=True,
            check=True
        )
        tag = res.stdout.strip()
        if tag:
            return tag
    except Exception:
        pass
    return "v0.0.0"

def get_env_status():
    env_vars = parse_env_file()
    detected = detect_local_clis()
    active_engine = resolve_active_engine(env_vars, detected)
    version = get_git_version()

    def get_valid_llm_key(k):
        v = env_vars.get(k, "") or os.environ.get(k, "")
        return v if _is_configured_secret(v) else ""

    def mask_key(k):
        v = get_valid_llm_key(k)
        if not v:
            return ""
        if len(v) <= 8:
            return "••••••••"
        return v[:4] + "••••" + v[-4:]

    return {
        "version": version,
        "detected_clis": detected,
        "active_engine": active_engine,
        "llm": {
            "gemini": {
                "configured": bool(get_valid_llm_key("GEMINI_API_KEY")),
                "preview": mask_key("GEMINI_API_KEY")
            },
            "anthropic": {
                "configured": bool(get_valid_llm_key("ANTHROPIC_API_KEY")),
                "preview": mask_key("ANTHROPIC_API_KEY")
            },
            "openai": {
                "configured": bool(get_valid_llm_key("OPENAI_API_KEY")),
                "preview": mask_key("OPENAI_API_KEY")
            },
            "default_provider": env_vars.get("DEFAULT_LLM_PROVIDER", "gemini")
        },
        "mcp": get_mcp_status()
    }

def append_context_entry(data):
    raw_target = str(data.get("target_file", "decisions.md") or "").strip().replace("\\", "/")
    if raw_target.startswith(".context/"):
        raw_target = raw_target[len(".context/"):]
    entry = str(data.get("entry", "") or "").strip()
    if not entry:
        return {"error": "Entry content cannot be empty"}

    allowed_files = (
        "product.md",
        "discovery.md",
        "strategy-and-constraints.md",
        "architecture.md",
        "conventions.md",
        "decisions.md",
    )
    if raw_target not in allowed_files:
        return {"error": f"Target file must be one of: {', '.join(allowed_files)}"}

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    if entry.lstrip().startswith("### "):
        formatted_entry = entry
    else:
        formatted_entry = f"### 💡 Session Entry ({now_str})\n{entry}"

    norm_target = f".context/{raw_target}"
    ctx_dir = _active_context_dir()
    ws_dir = _active_inbox_workspace_dir()
    inbox_mgr = _get_inbox_manager()
    gov_cfg = inbox_mgr.load_governance_config(ctx_dir, workspace_dir=ws_dir)
    protected_set = set(gov_cfg.get("protected_files", inbox_mgr.PROTECTED_TARGETS))

    if gov_cfg.get("mode", "inbox") == "inbox" and norm_target in protected_set:
        target_section = str(data.get("target_section", "") or "").strip()
        if not target_section and raw_target == "decisions.md":
            target_section = "## 📚 Product Decision Records (PDRs)"
        staged = inbox_mgr.stage_patch(
            ctx_dir,
            target=norm_target,
            content=formatted_entry,
            skill=str(data.get("skill") or "ui-quick-append"),
            target_section=target_section,
            summary=str(data.get("summary", "") or ""),
            workspace_dir=ws_dir,
        )
        return {
            "success": True,
            "staged": True,
            "patch_id": staged["patch_id"],
            "target": norm_target,
            "message": f"Staged patch {staged['patch_id']} in .context/.inbox/ for {norm_target} (awaiting approval).",
        }

    ctx_dir.mkdir(parents=True, exist_ok=True)
    tf = ctx_dir / raw_target
    new_text = f"\n\n{formatted_entry}\n"
    if tf.exists():
        existing = tf.read_text(encoding="utf-8")
        tf.write_text(existing.rstrip() + new_text, encoding="utf-8")
    else:
        tf.write_text(f"# {raw_target}\n" + new_text, encoding="utf-8")

    return {
        "success": True,
        "staged": False,
        "target": norm_target,
        "message": f"Successfully appended entry to {norm_target}",
    }

def _build_csrf_head_snippet(token: str) -> str:
    return (
        f'\n  <meta name="sidekick-csrf-token" content="{token}"/>\n'
        "  <script>\n"
        "    (function() {\n"
        f'      var token = "{token}";\n'
        "      window.__SIDEKICK_CSRF_TOKEN__ = token;\n"
        "      var origFetch = window.fetch;\n"
        "      if (origFetch) {\n"
        "        window.fetch = function(input, init) {\n"
        "          try {\n"
        "            var url = (typeof input === 'string') ? input : (input && input.url ? input.url : '');\n"
        "            var isLocal = url.startsWith('/') || (window.location && url.startsWith(window.location.origin)) || (!url.includes('://'));\n"
        "            if (isLocal) {\n"
        "              init = Object.assign({}, init || {});\n"
        "              var hdrs = new Headers(init.headers || (typeof input !== 'string' && input && input.headers) || {});\n"
        "              if (!hdrs.has('X-Sidekick-Token')) {\n"
        "                hdrs.set('X-Sidekick-Token', token);\n"
        "              }\n"
        "              init.headers = hdrs;\n"
        "            }\n"
        "          } catch (e) {}\n"
        "          return origFetch.call(this, input, init);\n"
        "        };\n"
        "      }\n"
        "    })();\n"
        "  </script>\n"
    )


class PMCommandCenterApiHandler(SimpleHTTPRequestHandler):
    def _allowed_hostnames(self):
        return {"127.0.0.1", "localhost", "::1", "[::1]", CURRENT_HOST}

    def _is_valid_host(self):
        host_hdr = (self.headers.get("Host") or "").strip()
        if not host_hdr:
            return False
        parsed = urlparse(f"http://{host_hdr}")
        hostname = (parsed.hostname or "").lower()
        return hostname in self._allowed_hostnames()

    def _validated_same_origin(self):
        sec_site = (self.headers.get("Sec-Fetch-Site") or "").strip().lower()
        if sec_site == "cross-site":
            return False, None

        origin = (self.headers.get("Origin") or "").strip()
        if not origin:
            return True, None
        if origin.lower() == "null":
            return False, None

        parsed = urlparse(origin)
        hostname = (parsed.hostname or "").lower()
        port = parsed.port
        if parsed.scheme not in ("http", "https"):
            return False, None
        if hostname not in self._allowed_hostnames():
            return False, None
        if port is not None and port != CURRENT_PORT:
            return False, None
        return True, origin

    def _has_valid_csrf_token(self):
        req_token = (self.headers.get("X-Sidekick-Token") or "").strip()
        return bool(req_token) and hmac.compare_digest(req_token, SESSION_TOKEN)

    def send_json(self, data, status=200):
        body = json.dumps(data, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        ok_origin, origin_val = self._validated_same_origin()
        if ok_origin and origin_val:
            self.send_header("Access-Control-Allow-Origin", origin_val)
            self.send_header("Vary", "Origin")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def serve_ui_html(self, view_file: Path):
        if not view_file.is_file():
            return self.send_json({"error": "UI view not found"}, status=404)
        raw_html = view_file.read_text(encoding="utf-8")
        snippet = _build_csrf_head_snippet(SESSION_TOKEN)
        if "<head>" in raw_html:
            injected = raw_html.replace("<head>", "<head>" + snippet, 1)
        else:
            injected = snippet + raw_html
        body = injected.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def serve_whitelisted_static(self, rel_path: str):
        clean_rel = rel_path.lstrip("/")
        if not clean_rel or "\\" in clean_rel:
            return self.send_json({"error": "Forbidden"}, status=403)
        parts = [seg for seg in clean_rel.split("/") if seg]
        if not parts or any(seg == ".." or seg.startswith(".") for seg in parts):
            return self.send_json({"error": "Access to hidden or parent paths is forbidden"}, status=403)

        if parts[:2] == ["ui", "stitch"] and len(parts) > 2:
            allowed_root = UI_STITCH_DIR.resolve()
            sub_parts = parts[2:]
        elif parts[0] == "assets" and len(parts) > 1:
            allowed_root = ASSETS_DIR.resolve()
            sub_parts = parts[1:]
        elif parts[0] == "mockups" and len(parts) > 1:
            allowed_root = _active_mockups_dir()
            sub_parts = parts[1:]
        elif parts[0] == "docs" and len(parts) > 1:
            allowed_root = _active_docs_dir()
            sub_parts = parts[1:]
        else:
            return self.send_json({"error": "Static path not permitted"}, status=403)

        target = allowed_root.joinpath(*sub_parts).resolve()
        if allowed_root not in target.parents:
            return self.send_json({"error": "Static path not permitted"}, status=403)
        if not target.is_file():
            return self.send_json({"error": "File not found"}, status=404)

        ctype = self.guess_type(str(target))
        data = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def do_GET(self):
        if not self._is_valid_host():
            return self.send_json({"error": "Forbidden: invalid Host header"}, status=403)
        ok_origin, _ = self._validated_same_origin()
        if not ok_origin:
            return self.send_json({"error": "Forbidden: cross-origin access denied"}, status=403)

        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)

        ui_route_map = {
            "/": UI_VIEWS_DIR / "pm-command-center.html",
            "/index.html": UI_VIEWS_DIR / "pm-command-center.html",
            "/gui": UI_VIEWS_DIR / "pm-command-center.html",
            "/dashboard": UI_VIEWS_DIR / "pm-command-center.html",
            "/mockups/pm-command-center.html": UI_VIEWS_DIR / "pm-command-center.html",
            "/ui/views/pm-command-center.html": UI_VIEWS_DIR / "pm-command-center.html",
            "/sidepanel-skills-navigation.html": UI_VIEWS_DIR / "sidepanel-skills-navigation.html",
            "/ui/views/sidepanel-skills-navigation.html": UI_VIEWS_DIR / "sidepanel-skills-navigation.html",
            "/user-profile-settings.html": UI_VIEWS_DIR / "user-profile-settings.html",
            "/ui/views/user-profile-settings.html": UI_VIEWS_DIR / "user-profile-settings.html",
        }
        if path in ui_route_map:
            return self.serve_ui_html(ui_route_map[path])

        if path.startswith("/stitch/"):
            return self.serve_whitelisted_static("ui/stitch/" + path[len("/stitch/"):])

        if path.startswith("/mockups/stitch/"):
            return self.serve_whitelisted_static("ui/stitch/" + path[len("/mockups/stitch/"):])

        if path == "/api/version":
            return self.send_json({"version": get_git_version()})

        # All other API and manifest endpoints require the per-boot CSRF token
        if path.startswith("/api/") or path == "/dist/harness-manifest.json":
            if not self._has_valid_csrf_token():
                return self.send_json({"error": "Forbidden: missing or invalid X-Sidekick-Token"}, status=403)

        if path in ("/api/manifest", "/dist/harness-manifest.json"):
            manifest_file = DIST_DIR / "harness-manifest.json"
            if manifest_file.exists():
                data = json.loads(manifest_file.read_text(encoding="utf-8"))
                data["version"] = get_git_version()
                return self.send_json(data)
            return self.send_json({"error": "Manifest not found. Run scripts/export-skills.py first."}, status=404)

        if path == "/api/inbox":
            try:
                ctx_dir = _active_context_dir()
                ws_dir = _active_inbox_workspace_dir()
                inbox_mgr = _get_inbox_manager()
                patches = inbox_mgr.list_patches(ctx_dir, workspace_dir=ws_dir)
                ctx_status = inbox_mgr.get_context_status(ctx_dir, workspace_dir=ws_dir)
                stale_count = sum(1 for p in patches if p.get("stale"))
                return self.send_json({
                    "count": len(patches),
                    "stale_count": stale_count,
                    "governance_mode": ctx_status.get("governance_mode", "inbox"),
                    "patches": patches,
                    "context_status": ctx_status,
                })
            except Exception as e:
                return self.send_json({"error": str(e)}, status=500)

        if path == "/api/context":
            return self.send_json(get_context_overview())

        if path.startswith("/api/context/"):
            filename = path[len("/api/context/"):].strip()
            if not filename or "/" in filename or "\\" in filename or ".." in filename or filename.startswith("."):
                return self.send_json({"error": "Invalid filename parameter"}, status=400)
            target = _active_context_dir() / filename
            if not target.exists():
                return self.send_json({"error": f"Context file not found: {filename}"}, status=404)
            content = target.read_text(encoding="utf-8")
            stat = target.stat()
            return self.send_json({
                "filename": filename,
                "content": content,
                "lines": len(content.splitlines()),
                "words": len(content.split()),
                "bytes": stat.st_size,
                "modified_iso": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M")
            })

        if path == "/api/config":
            return self.send_json({"config": parse_harness_config()})

        if path == "/api/skills":
            return self.send_json({"skills": get_all_skills()})

        if path == "/api/skill-content":
            skill_id = query.get("skill", [""])[0]
            try:
                result = read_skill_content(skill_id)
                return self.send_json(result)
            except ValueError as e:
                return self.send_json({"error": str(e)}, status=400)
            except FileNotFoundError as e:
                return self.send_json({"error": str(e)}, status=404)

        if path == "/api/artifacts":
            return self.send_json({"artifacts": get_all_artifacts()})

        if path == "/api/artifact-content":
            file_param = query.get("file", [""])[0].strip()
            if not file_param:
                return self.send_json({"error": "Missing 'file' parameter"}, status=400)
            if "\\" in file_param or any(
                seg == ".." or seg.startswith(".") for seg in file_param.split("/") if seg
            ):
                return self.send_json({"error": "Access denied: hidden or parent path prohibited"}, status=403)

            ws_res = _active_workspace_dir()
            docs_res = _active_docs_dir()
            mockups_res = _active_mockups_dir()
            candidates = [ws_res / file_param, docs_res / file_param, mockups_res / file_param]
            target_path = None
            has_disallowed_match = False
            for cand in candidates:
                resolved = cand.resolve()
                if is_allowed_artifact_path(resolved):
                    if resolved.is_file():
                        target_path = resolved
                        break
                elif resolved.exists():
                    has_disallowed_match = True

            if target_path is None:
                if has_disallowed_match or not is_allowed_artifact_path((ws_res / file_param).resolve()):
                    return self.send_json({"error": "Access denied: path outside allowed deliverable directories"}, status=403)
                return self.send_json({"error": f"File not found: {file_param}"}, status=404)

            content = target_path.read_text(encoding="utf-8")
            try:
                rel_out = str(target_path.relative_to(ws_res)).replace("\\", "/")
            except ValueError:
                if docs_res in target_path.parents:
                    rel_out = "docs/" + str(target_path.relative_to(docs_res)).replace("\\", "/")
                elif mockups_res in target_path.parents:
                    rel_out = "mockups/" + str(target_path.relative_to(mockups_res)).replace("\\", "/")
                else:
                    rel_out = target_path.name
            return self.send_json({
                "filename": target_path.name,
                "path": rel_out,
                "content": content,
                "is_html": target_path.name.endswith(".html")
            })

        if path == "/api/mcp-status":
            return self.send_json(get_mcp_status())

        if path in ("/api/env-status", "/api/env"):
            return self.send_json(get_env_status())

        if path in ("/api/context-health", "/api/context-overview"):
            return self.send_json(get_context_overview())

        if path == "/api/user-settings":
            env_vars = parse_env_file()
            cfg = parse_harness_config()
            env_status = get_env_status()
            mcp_stat = env_status["mcp"]
            return self.send_json({
                "version": env_status.get("version", get_git_version()),
                "user_name": env_vars.get("USER_NAME", "Paula (Lead PM)"),
                "user_email": env_vars.get("USER_EMAIL", "paula.pm@company.com"),
                "persona": env_vars.get("DEFAULT_PERSONA", "paula"),
                "prd_mode": cfg.get("default_tier") or env_vars.get("DEFAULT_PRD_MODE", "standard"),
                "ac_format": env_vars.get("DEFAULT_AC_FORMAT", "gherkin"),
                "story_scale": env_vars.get("DEFAULT_STORY_SCALE", "fibonacci"),
                "ui_theme": env_vars.get("DEFAULT_UI_THEME", "stitch"),
                "mode": cfg.get("mode", "standalone"),
                "default_tier": cfg.get("default_tier", "standard"),
                "operating_model": cfg.get("operating_model", "scrum"),
                "favorite_skills": cfg.get("favorite_skills", []),
                "active_frameworks": cfg.get("active_frameworks", []),
                "workspace_path": str(_active_workspace_dir()),
                "detected_clis": env_status["detected_clis"],
                "active_engine": env_status["active_engine"],
                "llm_status": env_status["llm"],
                "gemini_api_key": env_status["llm"]["gemini"]["preview"],
                "anthropic_api_key": env_status["llm"]["anthropic"]["preview"],
                "openai_api_key": env_status["llm"]["openai"]["preview"],
                "default_llm_provider": env_vars.get("DEFAULT_LLM_PROVIDER", "gemini"),
                "atlassian_host": env_vars.get("ATLASSIAN_HOST", ""),
                "atlassian_email": env_vars.get("ATLASSIAN_EMAIL", ""),
                "has_atlassian_token": mcp_stat["atlassian"]["has_token"],
                "has_github_token": mcp_stat["github"]["has_token"],
                "github_owner": env_vars.get("GITHUB_OWNER", ""),
                "github_repo": env_vars.get("GITHUB_REPO", ""),
                "has_linear_token": mcp_stat["linear"]["has_token"],
                "has_figma_token": mcp_stat["figma"]["has_token"],
                "has_miro_token": mcp_stat["miro"]["has_token"],
                "has_notion_token": mcp_stat["notion"]["has_token"],
                "notion_root_page_id": env_vars.get("NOTION_ROOT_PAGE_ID", ""),
                "has_stitch_token": mcp_stat["stitch"]["has_token"]
            })

        return self.serve_whitelisted_static(path)

    def do_OPTIONS(self):
        if not self._is_valid_host():
            return self.send_json({"error": "Forbidden: invalid Host header"}, status=403)
        ok_origin, origin_val = self._validated_same_origin()
        if not ok_origin:
            return self.send_json({"error": "Forbidden: cross-origin preflight denied"}, status=403)
        self.send_response(204)
        if origin_val:
            self.send_header("Access-Control-Allow-Origin", origin_val)
            self.send_header("Vary", "Origin")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Sidekick-Token")
        self.end_headers()

    def do_POST(self):
        if not self._is_valid_host():
            return self.send_json({"error": "Forbidden: invalid Host header"}, status=403)
        ok_origin, _ = self._validated_same_origin()
        if not ok_origin:
            return self.send_json({"error": "Forbidden: cross-origin access denied"}, status=403)
        if not self._has_valid_csrf_token():
            return self.send_json({"error": "Forbidden: missing or invalid X-Sidekick-Token"}, status=403)

        parsed = urlparse(self.path)
        path = parsed.path
        length = int(self.headers.get("Content-Length", 0))
        body_bytes = self.rfile.read(length) if length > 0 else b"{}"
        
        try:
            data = json.loads(body_bytes.decode("utf-8"))
        except Exception:
            data = {}

        if path == "/api/set-engine":
            engine_val = data.get("engine", "") or data.get("active_engine", "")
            write_env_file({"active_engine": engine_val})
            return self.send_json({
                "success": True,
                "active_engine": engine_val,
                "message": f"Active AI engine updated to '{engine_val}'",
                "env_status": get_env_status()
            })

        if path in ("/api/artifacts", "/api/save-artifact"):
            try:
                res = save_artifact(data)
                return self.send_json(res)
            except PermissionError as e:
                return self.send_json({"error": str(e)}, status=403)
            except Exception as e:
                return self.send_json({"error": str(e)}, status=400)

        if path == "/api/compile-prompt":
            try:
                res = compile_prompt_payload(data)
                return self.send_json(res)
            except Exception as e:
                return self.send_json({"error": str(e)}, status=500)

        if path == "/api/execute-ai":
            try:
                res = execute_ai_call(data)
                return self.send_json(res)
            except Exception as e:
                return self.send_json({"error": str(e)}, status=500)

        if path in ("/api/env-config", "/api/save-credentials", "/api/user-settings"):
            write_env_file(data)
            write_harness_config(data)
            return self.send_json({
                "success": True,
                "message": "User settings and credentials saved to .env & harness-config.yaml!",
                "env_status": get_env_status()
            })

        if path == "/api/context-append":
            try:
                res = append_context_entry(data)
                status_code = 400 if "error" in res else 200
                return self.send_json(res, status=status_code)
            except Exception as e:
                return self.send_json({"error": str(e)}, status=500)

        if path == "/api/inbox/apply":
            try:
                ctx_dir = _active_context_dir()
                ws_dir = _active_inbox_workspace_dir()
                inbox_mgr = _get_inbox_manager()
                patch_id = str(data.get("patch_id") or data.get("patch") or "").strip()
                force = bool(data.get("force", False))
                res = inbox_mgr.apply_patch(ctx_dir, patch_id, force=force, workspace_dir=ws_dir)
                if not res.get("ok"):
                    return self.send_json(res, status=409)
                remaining = len(inbox_mgr.list_patches(ctx_dir, workspace_dir=ws_dir))
                return self.send_json({"success": True, **res, "remaining_count": remaining})
            except ValueError as e:
                return self.send_json({"error": str(e)}, status=400)
            except FileNotFoundError as e:
                return self.send_json({"error": str(e)}, status=404)
            except Exception as e:
                return self.send_json({"error": str(e)}, status=500)

        if path == "/api/inbox/discard":
            try:
                ctx_dir = _active_context_dir()
                ws_dir = _active_inbox_workspace_dir()
                inbox_mgr = _get_inbox_manager()
                patch_id = str(data.get("patch_id") or data.get("patch") or "").strip()
                res = inbox_mgr.discard_patch(ctx_dir, patch_id, workspace_dir=ws_dir)
                remaining = len(inbox_mgr.list_patches(ctx_dir, workspace_dir=ws_dir))
                return self.send_json({"success": True, **res, "remaining_count": remaining})
            except ValueError as e:
                return self.send_json({"error": str(e)}, status=400)
            except FileNotFoundError as e:
                return self.send_json({"error": str(e)}, status=404)
            except Exception as e:
                return self.send_json({"error": str(e)}, status=500)

        if path in ("/api/config", "/api/harness-config"):
            updated_cfg = write_harness_config(data)
            if any(k in data for k in ("user_name", "user_email", "persona", "prd_mode", "ac_format", "story_scale", "ui_theme")):
                write_env_file(data)
            return self.send_json({
                "success": True,
                "config": updated_cfg,
                "message": "Configuration successfully saved to .context/harness-config.yaml!"
            })

        if path.startswith("/api/context/"):
            filename = path[len("/api/context/"):].strip()
            if not filename or "/" in filename or "\\" in filename or ".." in filename or filename.startswith("."):
                return self.send_json({"error": "Invalid filename parameter"}, status=400)
            ctx_dir = _active_context_dir()
            ctx_dir.mkdir(parents=True, exist_ok=True)
            target = ctx_dir / filename
            new_content = data.get("content", "")
            target.write_text(new_content, encoding="utf-8")
            lines = len(new_content.splitlines())
            words = len(new_content.split())
            return self.send_json({
                "success": True,
                "filename": filename,
                "lines": lines,
                "words": words,
                "message": f"Successfully updated .context/{filename} ({lines} lines, {words} words)."
            })

        if path == "/api/test-mcp":
            target = data.get("target", "atlassian")
            mcp_stat = get_mcp_status()
            if target in mcp_stat and target != "local_daemon":
                has_key = bool(mcp_stat[target].get("configured"))
            else:
                return self.send_json({"target": target, "connected": False, "status": f"Unknown MCP target: {target}"}, status=400)

            return self.send_json({
                "target": target,
                "connected": has_key,
                "status": "200 OK (Active)" if has_key else "Missing Credentials in .env"
            })

        if path == "/api/skill-content":
            try:
                result = save_skill_content(data)
                return self.send_json(result)
            except PermissionError as e:
                return self.send_json({"error": str(e), "success": False}, status=403)
            except ValueError as e:
                return self.send_json({"error": str(e), "success": False}, status=400)
            except FileNotFoundError as e:
                return self.send_json({"error": str(e), "success": False}, status=404)

        if path == "/api/generate-deliverable":
            env_vars = parse_env_file()
            skill = data.get("skill", "create-prd")
            feature_name = data.get("feature_name", "New Feature")
            mode = data.get("mode", "standard").lower()
            persona = data.get("persona") or env_vars.get("USER_NAME", "Marcin (Lead PM)")
            requirements = data.get("requirements", "High priority feature requirements.")
            today_str = datetime.now().strftime("%Y-%m-%d")

            # Determine skill-specific template file
            template_path = resolve_skill_template(skill, mode)

            if template_path is not None:
                template_content = template_path.read_text(encoding="utf-8")
            else:
                template_content = f"# 🎯 {feature_name} — {skill.upper()}\n\n**Author:** {persona} | **Date:** {today_str}\n\n## Requirements\n{requirements}\n"

            # Replace placeholders with real user inputs
            content = template_content.replace("[Product/Feature Name]", feature_name)
            content = content.replace("[Feature Name]", feature_name)
            content = content.replace("[PM Name]", persona)
            content = content.replace("[YYYY-MM-DD]", today_str)
            content = content.replace("[Primary Persona]", persona)
            
            if "Problem Statement" in content or "Executive Summary" in content:
                content = content.replace("Detailed description of the problem backed by data, user feedback, or research quotes.", requirements)

            safe_name = re.sub(r"[^\w\-_]", "_", feature_name.lower().replace(" ", "_"))
            filename = f"{safe_name}_{skill.replace('-', '_')}.md"
            docs_dir = _active_docs_dir()
            output_file = docs_dir / filename
            docs_dir.mkdir(parents=True, exist_ok=True)
            output_file.write_text(content, encoding="utf-8")

            return self.send_json({
                "success": True,
                "filename": filename,
                "path": f"docs/{filename}",
                "content": content,
                "message": f"Successfully generated deliverable '{filename}' and written to disk!"
            })

        return self.send_json({"error": "Endpoint not found"}, status=404)

def run_server(host="127.0.0.1", port=3000, open_browser=False, allow_unsafe_cli_exec=False, workspace_dir=None):
    global CURRENT_HOST, CURRENT_PORT, ALLOW_UNSAFE_CLI_EXEC
    CURRENT_HOST = host
    ALLOW_UNSAFE_CLI_EXEC = bool(allow_unsafe_cli_exec)
    ws_dir = configure_workspace(workspace_dir)
    ws_dir.mkdir(parents=True, exist_ok=True)
    os.chdir(ws_dir)
    server_address = (host, port)
    try:
        httpd = HTTPServer(server_address, PMCommandCenterApiHandler)
    except OSError as e:
        if e.errno == 98 or "Address already in use" in str(e):
            original_port = port
            for candidate in range(port + 1, port + 20):
                try:
                    server_address = (host, candidate)
                    httpd = HTTPServer(server_address, PMCommandCenterApiHandler)
                    port = candidate
                    print(f"\n⚠️  Port {original_port} is already in use; automatically switched to port {port}.")
                    break
                except OSError:
                    continue
            else:
                raise e
        else:
            raise e

    CURRENT_PORT = port
    url = f"http://{host}:{port}"

    print(f"\n=======================================================")
    print(f"🚀 AI PM Sidekick — PM Command Center UI & REST API")
    print(f"=======================================================")
    print(f"  • Interface:      Google Stitch Atelier Workspace")
    print(f"  • Plugin Root:    {PLUGIN_ROOT}")
    print(f"  • Workspace:      {ws_dir}")
    print(f"  • Local URL:      {url}")
    print(f"  • REST API:       {url}/api/skills | {url}/api/artifacts")
    print(f"  • Security:       Same-Origin + Per-Boot CSRF Token Active")
    print(f"  • CLI Permissions:{' ⚠️ UNSAFE (--allow-unsafe-cli-exec)' if ALLOW_UNSAFE_CLI_EXEC else ' Standard (non-elevated -p prompt mode)'}")
    print(f"  • Status:         Active Backend Server Listening")
    print(f"=======================================================\n")

    if open_browser:
        webbrowser.open(url)

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down PM Command Center server. Goodbye!")
        sys.exit(0)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Launch AI PM Sidekick Web GUI & Backend Server")
    add_workspace_arg(parser)
    parser.add_argument("--host", default="127.0.0.1", help="Host address (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=3000, help="Port to listen on (default: 3000)")
    parser.add_argument("--open", action="store_true", help="Automatically open browser")
    parser.add_argument("--allow-unsafe-cli-exec", action="store_true",
                        help="Opt in to passing --dangerously-skip-permissions / -y when invoking local AI CLIs")
    args = parser.parse_args()

    run_server(
        host=args.host,
        port=args.port,
        open_browser=args.open,
        allow_unsafe_cli_exec=args.allow_unsafe_cli_exec,
        workspace_dir=args.workspace,
    )
