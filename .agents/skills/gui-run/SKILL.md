---
name: gui-run
display_name: "PM Command Center GUI"
category: gui
icon: open_in_browser
color: text-amber-500
description: >-
  Launches the PM Command Center visual web application (GUI) locally on port 3000 and automatically opens it in your default web browser.
paths:
  - ".context/*.md"
  - ".context/harness-config.yaml"
  - "mcp.json"
requires:
  context_files:
    - ".context/harness-config.yaml"
---

# 🚀 Launch PM Command Center Web GUI

## 🛠️ CLI Execution
Start the local PM Command Center web studio and REST server (`http://127.0.0.1:3000`):
```bash
python3 scripts/launch-ui.py --open
```
Provides interactive Skill Studio wizards, Product Brain `.context/` management, Deliverable Hub previews (`docs/` & `mockups/`), and MCP status diagnostics.

## 🏛️ Strict Asset Isolation
Internal Sidekick UI assets (`ui/views/`, `ui/stitch/`, `ui/specs/`) remain strictly separated from user deliverables (`docs/` for Markdown specs and `mockups/` for interactive HTML prototypes).

## 🔄 Suggested Next Skills
- `create-prd` (author PRD) · `create-user-stories` (generate INVEST stories) · `sync-backlog` (export to Jira/GitHub/Linear)
