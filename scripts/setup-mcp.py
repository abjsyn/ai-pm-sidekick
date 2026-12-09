#!/usr/bin/env python3
"""
AI PM Sidekick — MCP Connection & Setup Utility
Configures MCP (Model Context Protocol) servers for external PM tools:
  - Atlassian (Jira & Confluence)
  - GitHub Issues & Milestones
  - Linear (Issues, Cycles, Projects & Triage)
  - Figma
  - Miro
  - Notion
  - Google Stitch

Target AI environments:
  - AGY / Antigravity (.agents/mcp.json)
  - Claude Code (.claude/mcp.json)
  - Cursor (.cursor/mcp.json)
  - Workspace Root (mcp.json)
"""

from __future__ import annotations

import os
import sys
import json
import argparse
import shutil
from pathlib import Path

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

try:
    from _paths import add_workspace_arg, get_plugin_root, get_workspace_dir
except ImportError:
    def get_plugin_root() -> Path:
        return Path(__file__).resolve().parent.parent

    def get_workspace_dir(cli_arg: str | None = None) -> Path:
        if cli_arg is not None and str(cli_arg).strip() != "":
            return Path(str(cli_arg).strip()).expanduser().resolve()
        env_workspace = os.environ.get("PM_SIDEKICK_WORKSPACE")
        if env_workspace is not None and env_workspace.strip() != "":
            return Path(env_workspace.strip()).expanduser().resolve()
        return Path.cwd().resolve()

    def add_workspace_arg(parser: argparse.ArgumentParser) -> argparse.Action:
        return parser.add_argument(
            "--workspace",
            type=str,
            default=None,
            help="Target user workspace directory (overrides PM_SIDEKICK_WORKSPACE; defaults to current working directory).",
        )

PLUGIN_ROOT = get_plugin_root()
ROOT_DIR = PLUGIN_ROOT  # Preserved for backward compatibility with legacy callers/tests

DEFAULT_CONFIG = {
    "mcpServers": {
        "atlassian": {
            "command": "npx",
            "args": ["-y", "@modelcontextprotocol/server-atlassian"],
            "env": {
                "ATLASSIAN_HOST": "${ATLASSIAN_HOST}",
                "ATLASSIAN_EMAIL": "${ATLASSIAN_EMAIL}",
                "ATLASSIAN_API_TOKEN": "${ATLASSIAN_API_TOKEN}"
            }
        },
        "github": {
            "command": "npx",
            "args": ["-y", "@modelcontextprotocol/server-github"],
            "env": {
                "GITHUB_PERSONAL_ACCESS_TOKEN": "${GITHUB_PERSONAL_ACCESS_TOKEN}",
                "GITHUB_OWNER": "${GITHUB_OWNER}",
                "GITHUB_REPO": "${GITHUB_REPO}"
            }
        },
        "linear": {
            "command": "npx",
            "args": ["-y", "mcp-server-linear"],
            "env": {
                "LINEAR_API_KEY": "${LINEAR_API_KEY}"
            }
        },
        "figma": {
            "command": "npx",
            "args": ["-y", "@figma/mcp"],
            "env": {
                "FIGMA_ACCESS_TOKEN": "${FIGMA_ACCESS_TOKEN}"
            }
        },
        "miro": {
            "command": "npx",
            "args": ["-y", "mcp-server-miro"],
            "env": {
                "MIRO_ACCESS_TOKEN": "${MIRO_ACCESS_TOKEN}"
            }
        },
        "notion": {
            "command": "npx",
            "args": ["-y", "@notionhq/notion-mcp-server"],
            "env": {
                "NOTION_API_TOKEN": "${NOTION_API_TOKEN}",
                "NOTION_ROOT_PAGE_ID": "${NOTION_ROOT_PAGE_ID}"
            }
        },
        "stitch": {
            "command": "npx",
            "args": ["-y", "@_davideast/stitch-mcp", "proxy"],
            "env": {
                "STITCH_API_KEY": "${STITCH_API_KEY}"
            }
        }
    }
}

ENV_TEMPLATE = """# AI PM Sidekick — Credentials & User Preferences Template
# Copy to .env and fill in your API credentials below. Do NOT commit real secrets to Git.

# --- AI Execution Engine (Local CLI or Optional SaaS API Keys) ---
ACTIVE_ENGINE=
GEMINI_API_KEY=
ANTHROPIC_API_KEY=
OPENAI_API_KEY=
DEFAULT_LLM_PROVIDER=gemini

# --- Atlassian (Jira & Confluence) ---
ATLASSIAN_HOST=https://your-domain.atlassian.net
ATLASSIAN_EMAIL=user@company.com
ATLASSIAN_API_TOKEN=your_atlassian_api_token_here

# --- GitHub Issues & Milestones ---
GITHUB_PERSONAL_ACCESS_TOKEN=your_github_personal_access_token_here
GITHUB_OWNER=your_github_username_or_org
GITHUB_REPO=your_github_repo_name

# --- Linear (Cycles, Projects & Issues) ---
LINEAR_API_KEY=your_linear_api_key_here

# --- Figma ---
FIGMA_ACCESS_TOKEN=your_figma_personal_access_token_here

# --- Miro ---
MIRO_ACCESS_TOKEN=your_miro_access_token_here

# --- Notion (Product Wiki & Databases) ---
NOTION_API_TOKEN=your_notion_api_token_here
NOTION_ROOT_PAGE_ID=your_notion_root_page_id_here

# --- Google Stitch ---
STITCH_API_KEY=your_stitch_api_key_here

# --- User Profile & PM Persona ---
USER_NAME=Paula (Lead PM)
USER_EMAIL=paula.pm@company.com
DEFAULT_PERSONA=paula

# --- Skill Execution Defaults ---
DEFAULT_PRD_MODE=standard
DEFAULT_AC_FORMAT=gherkin
DEFAULT_STORY_SCALE=fibonacci
DEFAULT_UI_THEME=stitch
"""


def load_env_file(env_path):
    env_vars = {}
    if not env_path.exists():
        return env_vars
    with open(env_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" in line:
                k, v = line.split("=", 1)
                env_vars[k.strip()] = v.strip().strip("'\"")
    return env_vars


def is_placeholder_value(val):
    if not val:
        return True
    s = val.strip()
    lower = s.lower()
    return (
        lower.startswith("your_")
        or "your-domain" in lower
        or lower == "user@company.com"
        or s.endswith("...")
        or (s.startswith("${") and s.endswith("}"))
    )


def substitute_env(val, env_map):
    if isinstance(val, str) and val.startswith("${") and val.endswith("}"):
        var_name = val[2:-1]
        resolved = env_map.get(var_name, os.environ.get(var_name, ""))
        if resolved and not is_placeholder_value(resolved):
            return resolved
    return val


def resolve_config(config, env_map, inline_secrets=False):
    resolved = json.loads(json.dumps(config))
    if not inline_secrets:
        return resolved
    for _server_name, server_cfg in resolved.get("mcpServers", {}).items():
        if "env" in server_cfg:
            for k, v in server_cfg["env"].items():
                server_cfg["env"][k] = substitute_env(v, env_map)
    return resolved


def _resolve_workspace_dir(
    workspace_dir: Path | str | None = None,
    cli_arg: str | None = None,
) -> Path:
    """Resolve the user workspace directory while preserving legacy ROOT_DIR overrides."""
    if workspace_dir is not None:
        return Path(workspace_dir).expanduser().resolve()
    if cli_arg is not None and str(cli_arg).strip() != "":
        return get_workspace_dir(cli_arg)
    if os.environ.get("PM_SIDEKICK_WORKSPACE", "").strip():
        return get_workspace_dir(None)
    if ROOT_DIR != PLUGIN_ROOT:
        return Path(ROOT_DIR).expanduser().resolve()
    return get_workspace_dir(None)


def _sanitize_template_server_cfg(srv_cfg: dict) -> dict:
    """Normalize any template server env values to safe `${VAR}` placeholder references."""
    sanitized = json.loads(json.dumps(srv_cfg))
    env_block = sanitized.get("env")
    if isinstance(env_block, dict):
        for k, v in list(env_block.items()):
            if not (isinstance(v, str) and v.startswith("${") and v.endswith("}")):
                env_block[k] = f"${{{k}}}"
    return sanitized


def load_mcp_templates(plugin_root: Path | None = None) -> dict:
    """Load MCP server templates from `PLUGIN_ROOT/templates/mcp/*.json` safely."""
    merged = json.loads(json.dumps(DEFAULT_CONFIG))
    root = Path(plugin_root).expanduser().resolve() if plugin_root is not None else PLUGIN_ROOT
    template_dir = root / "templates" / "mcp"
    if not template_dir.is_dir():
        return merged

    for tpl_path in sorted(template_dir.glob("*.json")):
        try:
            data = json.loads(tpl_path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(data, dict):
            continue
        if isinstance(data.get("mcpServers"), dict):
            for srv_name, srv_cfg in data["mcpServers"].items():
                if isinstance(srv_cfg, dict):
                    merged["mcpServers"][srv_name] = _sanitize_template_server_cfg(srv_cfg)
        elif "command" in data:
            srv_name = tpl_path.stem
            if srv_name.endswith("-config"):
                srv_name = srv_name[: -len("-config")]
            merged["mcpServers"][srv_name] = _sanitize_template_server_cfg(data)
    return merged


def get_target_paths(target, workspace_dir: Path | None = None):
    ws_dir = _resolve_workspace_dir(workspace_dir)
    paths = []
    if target in ("agy", "all"):
        paths.append(ws_dir / ".agents" / "mcp.json")
    if target in ("claude", "all"):
        paths.append(ws_dir / ".claude" / "mcp.json")
    if target in ("cursor", "all"):
        paths.append(ws_dir / ".cursor" / "mcp.json")
    if target in ("root", "all"):
        paths.append(ws_dir / "mcp.json")
    return paths


def ensure_env_example(force_sync=False, workspace_dir: Path | None = None):
    ws_dir = _resolve_workspace_dir(workspace_dir)
    ws_dir.mkdir(parents=True, exist_ok=True)
    env_example_path = ws_dir / ".env.example"
    if not env_example_path.exists() or force_sync:
        env_example_path.write_text(ENV_TEMPLATE, encoding="utf-8")
        print(f"📄 Synced template environment file: {env_example_path}")
        return

    existing_vars = load_env_file(env_example_path)
    template_vars = {}
    for line in ENV_TEMPLATE.splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            k, v = stripped.split("=", 1)
            template_vars[k.strip()] = v.strip()

    missing_keys = [k for k in template_vars if k not in existing_vars]
    if missing_keys:
        with open(env_example_path, "a", encoding="utf-8") as f:
            f.write("\n# --- Added by scripts/setup-mcp.py ---\n")
            for k in missing_keys:
                f.write(f"{k}={template_vars[k]}\n")
        print(f"📄 Added missing keys to .env.example: {', '.join(missing_keys)}")


def detect_inlined_secrets(mcp_path):
    if not mcp_path.exists():
        return []
    try:
        data = json.loads(mcp_path.read_text(encoding="utf-8"))
    except Exception:
        return []
    leaked = []
    for srv_name, srv_cfg in data.get("mcpServers", {}).items():
        for k, v in (srv_cfg.get("env") or {}).items():
            if isinstance(v, str) and v.strip() and not (v.startswith("${") and v.endswith("}")):
                if any(tok in k.upper() for tok in ("TOKEN", "KEY", "SECRET", "PASSWORD")):
                    leaked.append(f"{srv_name}.{k}")
    return leaked


def check_status(workspace_dir: Path | None = None):
    ws_dir = _resolve_workspace_dir(workspace_dir)
    print("🔍 Checking MCP Environment Readiness...\n")

    npx_path = shutil.which("npx")
    node_path = shutil.which("node")
    print(f"  • Node.js executable: {'✅ ' + node_path if node_path else '❌ Not found (Required for MCP servers)'}")
    print(f"  • NPX executable:     {'✅ ' + npx_path if npx_path else '❌ Not found (Required for MCP servers)'}")

    env_path = ws_dir / ".env"
    env_vars = load_env_file(env_path) if env_path.exists() else {}

    req_vars = {
        "Atlassian": ["ATLASSIAN_HOST", "ATLASSIAN_EMAIL", "ATLASSIAN_API_TOKEN"],
        "GitHub": ["GITHUB_PERSONAL_ACCESS_TOKEN", "GITHUB_OWNER", "GITHUB_REPO"],
        "Linear": ["LINEAR_API_KEY"],
        "Figma": ["FIGMA_ACCESS_TOKEN"],
        "Miro": ["MIRO_ACCESS_TOKEN"],
        "Notion": ["NOTION_API_TOKEN"],
        "Google Stitch": ["STITCH_API_KEY"]
    }

    print("\n🔐 Credential Check (.env / environment):")
    for tool, vars_list in req_vars.items():
        missing = []
        for v in vars_list:
            val = env_vars.get(v) or os.environ.get(v, "")
            if is_placeholder_value(val):
                missing.append(v)
        if not missing:
            print(f"  • {tool:<14}: ✅ All credentials configured")
        else:
            print(f"  • {tool:<14}: ⚠️  Missing or default: {', '.join(missing)}")

    print("\n📁 Checking Target Configuration Files:")
    for p in get_target_paths("all", workspace_dir=ws_dir):
        rel = p.relative_to(ws_dir)
        if p.exists():
            leaked = detect_inlined_secrets(p)
            if leaked:
                print(f"  • {rel}: ⚠️  Present, WARNING: literal secret values detected in {', '.join(leaked)} (re-run setup-mcp.py without --inline-secrets)")
            else:
                print(f"  • {rel}: ✅ Present (safe ${{VAR}} references)")
        else:
            print(f"  • {rel}: ❌ Not created yet")


def main(argv: list[str] | None = None):
    parser = argparse.ArgumentParser(description="Configure MCP integrations for AI PM Sidekick.")
    add_workspace_arg(parser)
    parser.add_argument("--target", choices=["agy", "claude", "cursor", "root", "all"], default="all",
                        help="Target AI environment configuration file (default: all)")
    parser.add_argument("--tool", choices=["atlassian", "github", "linear", "figma", "miro", "notion", "stitch", "all"], default="all",
                        help="Specific tool integration to enable (default: all)")
    parser.add_argument("--check", action="store_true", help="Check setup readiness and credentials")
    parser.add_argument("--interactive", action="store_true", help="Prompt interactively for credentials")
    parser.add_argument("--inline-secrets", action="store_true",
                        help="Inline plaintext .env credentials into mcp.json (NOT recommended for git-tracked files)")
    parser.add_argument("--sync-env-example", action="store_true",
                        help="Force rewrite .env.example from canonical template")
    args = parser.parse_args(argv)

    workspace_dir = _resolve_workspace_dir(cli_arg=args.workspace)

    if args.check:
        if args.sync_env_example:
            ensure_env_example(force_sync=True, workspace_dir=workspace_dir)
        check_status(workspace_dir=workspace_dir)
        return

    ensure_env_example(force_sync=args.sync_env_example, workspace_dir=workspace_dir)

    env_path = workspace_dir / ".env"
    env_vars = load_env_file(env_path) if env_path.exists() else {}

    if args.interactive:
        print("\n⚙️  Interactive MCP Connection Setup\n")

        if args.tool in ("atlassian", "all"):
            print("--- Atlassian (Jira & Confluence) Setup ---")
            host = input(f"Atlassian Host [{env_vars.get('ATLASSIAN_HOST', 'https://your-domain.atlassian.net')}]: ").strip()
            if host:
                env_vars["ATLASSIAN_HOST"] = host
            email = input(f"Atlassian Email [{env_vars.get('ATLASSIAN_EMAIL', 'user@company.com')}]: ").strip()
            if email:
                env_vars["ATLASSIAN_EMAIL"] = email
            token = input("Atlassian API Token [leave blank to keep existing]: ").strip()
            if token:
                env_vars["ATLASSIAN_API_TOKEN"] = token

        if args.tool in ("github", "all"):
            print("\n--- GitHub (Issues & Milestones) Setup ---")
            gh_token = input("GitHub Personal Access Token [leave blank to keep existing]: ").strip()
            if gh_token:
                env_vars["GITHUB_PERSONAL_ACCESS_TOKEN"] = gh_token
            gh_owner = input(f"GitHub Owner/Org [{env_vars.get('GITHUB_OWNER', '')}]: ").strip()
            if gh_owner:
                env_vars["GITHUB_OWNER"] = gh_owner
            gh_repo = input(f"GitHub Repo Name [{env_vars.get('GITHUB_REPO', '')}]: ").strip()
            if gh_repo:
                env_vars["GITHUB_REPO"] = gh_repo

        if args.tool in ("linear", "all"):
            print("\n--- Linear (Cycles, Projects & Issues) Setup ---")
            linear_key = input("Linear API Key [leave blank to keep existing]: ").strip()
            if linear_key:
                env_vars["LINEAR_API_KEY"] = linear_key

        if args.tool in ("figma", "all"):
            print("\n--- Figma Setup ---")
            figma_token = input("Figma Personal Access Token [leave blank to keep existing]: ").strip()
            if figma_token:
                env_vars["FIGMA_ACCESS_TOKEN"] = figma_token

        if args.tool in ("miro", "all"):
            print("\n--- Miro Setup ---")
            miro_token = input("Miro Access Token [leave blank to keep existing]: ").strip()
            if miro_token:
                env_vars["MIRO_ACCESS_TOKEN"] = miro_token

        if args.tool in ("notion", "all"):
            print("\n--- Notion (Product Wiki & Databases) Setup ---")
            notion_token = input("Notion Integration Token [leave blank to keep existing]: ").strip()
            if notion_token:
                env_vars["NOTION_API_TOKEN"] = notion_token
            notion_page = input(f"Notion Root Page/Database ID [{env_vars.get('NOTION_ROOT_PAGE_ID', '')}]: ").strip()
            if notion_page:
                env_vars["NOTION_ROOT_PAGE_ID"] = notion_page

        if args.tool in ("stitch", "all"):
            print("\n--- Google Stitch Setup ---")
            stitch_key = input("Google Stitch API Key [leave blank to keep existing]: ").strip()
            if stitch_key:
                env_vars["STITCH_API_KEY"] = stitch_key

        env_content = "\n".join([f"{k}={v}" for k, v in env_vars.items()])
        env_path.parent.mkdir(parents=True, exist_ok=True)
        env_path.write_text(env_content + "\n", encoding="utf-8")
        print(f"\n✅ Credentials saved locally to {env_path} (git-ignored)\n")

    config = load_mcp_templates(PLUGIN_ROOT)
    if args.tool != "all":
        config["mcpServers"] = {k: v for k, v in config["mcpServers"].items() if k == args.tool}

    if args.inline_secrets:
        print("⚠️  WARNING: --inline-secrets enabled. Plaintext secrets from .env will be written into target mcp.json files.")
        print("   Do NOT commit inlined mcp.json files to Git!\n")

    output_config = resolve_config(config, env_vars, inline_secrets=args.inline_secrets)

    target_paths = get_target_paths(args.target, workspace_dir=workspace_dir)
    for p in target_paths:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(output_config, indent=2) + "\n", encoding="utf-8")
        print(f"🚀 Exported MCP config to: {p}")

    print("\n🎉 MCP Configuration Complete!")
    print("Run `python3 scripts/setup-mcp.py --check` anytime to inspect connection status.")


if __name__ == "__main__":
    main()
