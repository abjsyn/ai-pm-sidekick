# Context Memory Inbox (`.context/.inbox/`)

Proposed changes to protected context files (`product.md`, `strategy-and-constraints.md`, `decisions.md`) are staged here as Markdown patch files (`YYYYMMDD-HHMMSS-<skill>-<shortid>.md`) with frontmatter (`target`, `target_section`, `base_sha256`, `skill`, `created_at`, `status`).

## Deterministic CLI (`scripts/manage-inbox.py`)

- **List pending patches:** `python3 scripts/manage-inbox.py list`
- **Stage a new patch:** `python3 scripts/manage-inbox.py stage --target .context/<file>.md --skill <skill-id> --section "<heading>"`
- **Verify SHA-256 & merge:** `python3 scripts/manage-inbox.py apply <patch-id>`
- **Discard a patch:** `python3 scripts/manage-inbox.py discard <patch-id>`
- **Token budget & schema status:** `python3 scripts/manage-inbox.py status`

## How to Review

1. **Via UI:** Open `pm-command-center.html` and click **Approve & Merge** or **Discard** in the Context Inbox panel.
2. **Via CLI / Agent:** Run `/compact-context --apply-inbox` or invoke `python3 scripts/manage-inbox.py` directly after PM confirmation.
