---
name: connect-mcp
display_name: "MCP Integration Manager"
category: sync
icon: cable
color: text-emerald-400
description: >-
  Establishes, tests, and manages Model Context Protocol (MCP) integrations for external PM tools:
  Atlassian (Jira & Confluence), Linear, GitHub Issues, Figma, Miro, Notion, and Google Stitch across AGY, Claude Code, and Cursor IDEs.
paths:
  - ".context/*.md"
  - ".context/harness-config.yaml"
  - "mcp.json"
requires:
  context_files:
    - ".context/harness-config.yaml"
---

# 🔌 MCP External Tool Connection Skill

## Overview
Configures and verifies live MCP connections across AGY (`.agents/mcp.json`), Claude Code (`.claude/mcp.json`), Cursor (`.cursor/mcp.json`), and workspace root (`mcp.json`) using `scripts/setup-mcp.py` and `.env` (reference template: [`.env.example`](../../.env.example)).

## ⚙️ Supported Tool Integrations

| Integration | MCP Server Package | Required `.env` Keys | Primary Sync Skill |
| :--- | :--- | :--- | :--- |
| **Atlassian (Jira)** | `@modelcontextprotocol/server-atlassian` | `ATLASSIAN_HOST`, `ATLASSIAN_EMAIL`, `ATLASSIAN_API_TOKEN` | [`sync-backlog`](../sync-backlog/SKILL.md) |
| **Atlassian (Confluence)** | `@modelcontextprotocol/server-atlassian` | `ATLASSIAN_HOST`, `ATLASSIAN_EMAIL`, `ATLASSIAN_API_TOKEN` | [`sync-docs-design`](../sync-docs-design/SKILL.md) |
| **GitHub Issues** | `@modelcontextprotocol/server-github` | `GITHUB_PERSONAL_ACCESS_TOKEN`, `GITHUB_OWNER`, `GITHUB_REPO` | [`sync-backlog`](../sync-backlog/SKILL.md) |
| **Linear** | `mcp-server-linear` | `LINEAR_API_KEY` | [`sync-backlog`](../sync-backlog/SKILL.md) |
| **Figma** | `@figma/mcp` | `FIGMA_ACCESS_TOKEN` | [`sync-docs-design`](../sync-docs-design/SKILL.md) |
| **Miro** | `mcp-server-miro` | `MIRO_ACCESS_TOKEN` | [`sync-docs-design`](../sync-docs-design/SKILL.md) |
| **Notion** | `@notionhq/notion-mcp-server` | `NOTION_API_TOKEN`, `NOTION_ROOT_PAGE_ID` | [`sync-docs-design`](../sync-docs-design/SKILL.md) |
| **Google Stitch** | `@_davideast/stitch-mcp` | `STITCH_API_KEY` | [`gui-run`](../gui-run/SKILL.md) |

## 🛠️ CLI Delegation Workflow

1. **Configure Credentials & IDE Configs:** Run `python3 scripts/setup-mcp.py --interactive` (or `--tool <provider> --interactive`), then sync adapters with `python3 scripts/setup-mcp.py --target all` (keeps `${VAR}` placeholders by default; see [`.env.example`](../../.env.example) for variable names).
2. **Verify Readiness:** Run `python3 scripts/setup-mcp.py --check` to audit Node.js, `npx`, and `.env` token completeness without exposing secrets.

## 🔄 Suggested Next Skills
- `sync-backlog` (Jira, GitHub Issues, or Linear issues/cycles) · `sync-docs-design` (Confluence, Notion, Figma, or Miro) · `gui-run` (manage integrations in browser UI)
