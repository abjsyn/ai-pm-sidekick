#!/usr/bin/env python3
"""
Deterministic Context Memory Inbox & Schema-Preserving Compactor Helper for AI PM Sidekick.

Standardizes `.context/.inbox/YYYYMMDD-HHMMSS-<skill>-<shortid>.md` patch files with:
  - Target path allowlist validation and base SHA-256 optimistic concurrency checking
  - Section-aware Markdown merging into `.context/*.md`
  - Token / line ceiling measurement against `.context/harness-config.yaml`
  - Per-file `.context/` schema validation (blocking legacy C5 generic collapsed summaries)
  - Verbatim PDR archival to `.context/decisions-archive.md` (no destructive summarization)

Importable as a library module (e.g., by `scripts/launch-ui.py`) and executable as a stdlib CLI.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import re
import secrets
import sys
from datetime import datetime, timezone

_SCRIPTS_DIR = str(pathlib.Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

try:
    from _paths import add_workspace_arg, get_plugin_root, get_workspace_dir
except ImportError:
    def get_plugin_root() -> pathlib.Path:
        return pathlib.Path(__file__).resolve().parent.parent

    def get_workspace_dir(cli_arg: str | None = None) -> pathlib.Path:
        if cli_arg is not None and str(cli_arg).strip() != "":
            return pathlib.Path(str(cli_arg).strip()).expanduser().resolve()
        env_workspace = os.environ.get("PM_SIDEKICK_WORKSPACE")
        if env_workspace is not None and env_workspace.strip() != "":
            return pathlib.Path(env_workspace.strip()).expanduser().resolve()
        return pathlib.Path.cwd().resolve()

    def add_workspace_arg(parser: argparse.ArgumentParser) -> argparse.Action:
        return parser.add_argument(
            "--workspace",
            type=str,
            default=None,
            help="Target user workspace directory (overrides PM_SIDEKICK_WORKSPACE; defaults to current working directory).",
        )

PLUGIN_ROOT = get_plugin_root()

PROTECTED_TARGETS: tuple[str, ...] = (
    ".context/product.md",
    ".context/strategy-and-constraints.md",
    ".context/decisions.md",
)

DIRECT_APPEND_TARGETS: tuple[str, ...] = (
    ".context/discovery.md",
    ".context/architecture.md",
    ".context/conventions.md",
)

ALLOWED_TARGETS: tuple[str, ...] = PROTECTED_TARGETS + DIRECT_APPEND_TARGETS

PATCH_FILENAME_RE = re.compile(r"^\d{8}-\d{6}-[a-z0-9-]+-[a-f0-9]{6}\.md$")

# Legacy destructive C5 collapsed summary markers that MUST be blocked by schema validation
FORBIDDEN_COLLAPSED_HEADINGS: tuple[str, ...] = (
    "active product bet & core constraints",
    "invalidated hypotheses & dead ends",
    "committed decisions (adrs / pdrs)",
    "verbatim recent log",
)

# Canonical section keys expected per `.context/<filename>` (matched substring-wise after normalization)
CANONICAL_SCHEMA_RULES: dict[str, dict[str, object]] = {
    "product.md": {
        "required_any_groups": [
            ("product vision", "vision"),
            ("target personas", "personas"),
            ("core value loops", "value loops"),
            ("north star metric", "north star"),
            ("objectives & key results", "okrs"),
        ],
    },
    "discovery.md": {
        "required_any_groups": [
            ("active outcomes",),
            ("opportunity solution tree", "ost"),
            ("mom test", "interview evidence"),
            ("jobs to be done", "jtbd"),
        ],
    },
    "strategy-and-constraints.md": {
        "required_any_groups": [
            ("wardley map", "wardley"),
            ("theory of constraints", "non-goals"),
            ("business & resource constraints", "resource constraints"),
            ("security", "regulatory"),
        ],
    },
    "decisions.md": {
        "required_any_groups": [
            ("pdr record schema",),
            ("product decision records",),
        ],
    },
    "conventions.md": {
        "required_any_groups": [
            ("definition of ready", "dor"),
            ("acceptance criteria", "gherkin"),
            ("template tier selection", "tier selection"),
            ("definition of done", "dod"),
        ],
    },
    "architecture.md": {
        "required_any_groups": [
            ("overview",),
            ("api boundaries",),
        ],
        "min_optional_matches": 2,
        "optional_keywords": (
            "repository",
            "technology stack",
            "data models",
            "security",
            "isolation",
        ),
    },
}


def compute_sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def compute_file_sha256(file_path: pathlib.Path) -> str:
    if not file_path.is_file():
        return "MISSING"
    return compute_sha256_bytes(file_path.read_bytes())


def normalize_target(target: str) -> str:
    """Normalizes and validates a target path against the `.context/*.md` allowlist."""
    cleaned = str(target or "").strip().strip("'\"").replace("\\", "/")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    if not cleaned or ".." in cleaned.split("/"):
        raise ValueError(f"Invalid target path: {target!r}")
    if "/" not in cleaned:
        cleaned = f".context/{cleaned}"
    if cleaned not in ALLOWED_TARGETS:
        raise ValueError(
            f"Unsupported target {cleaned!r}. Must be one of: {', '.join(ALLOWED_TARGETS)}"
        )
    return cleaned


def _resolve_target_path(context_dir: pathlib.Path, norm_target: str) -> pathlib.Path:
    return context_dir / pathlib.Path(norm_target).name


def _resolve_context_dir(
    context_dir: pathlib.Path | str | None = None,
    workspace_dir: pathlib.Path | str | None = None,
) -> pathlib.Path:
    """Resolve `.context` path strictly inside the active workspace directory."""
    ws = (
        pathlib.Path(workspace_dir).expanduser().resolve()
        if workspace_dir is not None
        else get_workspace_dir()
    )
    if context_dir is None:
        return (ws / ".context").resolve()
    ctx_path = pathlib.Path(context_dir).expanduser()
    if ctx_path.is_absolute():
        return ctx_path.resolve()
    return (ws / ctx_path).resolve()


def _strip_yaml_scalar(raw_val: str) -> object:
    val = raw_val.strip()
    if not val:
        return ""
    if val[0] in ("'", '"'):
        quote = val[0]
        chars: list[str] = []
        escaped = False
        for ch in val[1:]:
            if quote == '"' and escaped:
                chars.append(ch)
                escaped = False
                continue
            if quote == '"' and ch == "\\":
                escaped = True
                continue
            if ch == quote:
                return "".join(chars)
            chars.append(ch)
        return val[1:]
    if "#" in val:
        val = val.split("#", 1)[0].strip()
    low = val.lower()
    if low == "true":
        return True
    if low == "false":
        return False
    if val.isdigit():
        return int(val)
    return val


def load_governance_config(
    context_dir: pathlib.Path | None = None,
    workspace_dir: pathlib.Path | None = None,
) -> dict[str, object]:
    """Reads `memory_governance` configuration from `<context_dir>/harness-config.yaml`."""
    ctx_dir = _resolve_context_dir(context_dir, workspace_dir)
    cfg: dict[str, object] = {
        "mode": "inbox",
        "inbox_dir": ctx_dir / ".inbox",
        "protected_files": list(PROTECTED_TARGETS),
        "direct_append_files": list(DIRECT_APPEND_TARGETS),
        "max_tokens_per_file": 4000,
        "chars_per_token_estimate": 4,
        "preserve_recent_entries": 5,
    }
    cfg_file = ctx_dir / "harness-config.yaml"
    if not cfg_file.is_file():
        return cfg

    try:
        lines = cfg_file.read_text(encoding="utf-8").splitlines()
    except Exception:
        return cfg

    in_gov = False
    gov_indent = -1
    subkey: str | None = None
    in_compaction = False
    compaction_indent = -1
    parsed_protected: list[str] = []
    parsed_direct: list[str] = []

    for raw in lines:
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        stripped = raw.strip()

        if not in_gov:
            if stripped.startswith("memory_governance:"):
                in_gov = True
                gov_indent = indent
            continue

        if indent <= gov_indent and not stripped.startswith("-"):
            break

        if in_compaction and indent <= compaction_indent and not stripped.startswith("-"):
            in_compaction = False

        if stripped.startswith("- "):
            item = str(_strip_yaml_scalar(stripped[2:].strip()))
            if subkey == "protected_files" and item:
                parsed_protected.append(item)
            elif subkey == "direct_append_files" and item:
                parsed_direct.append(item)
            continue

        if ":" in stripped:
            k, v = stripped.split(":", 1)
            k = k.strip()
            v_str = v.strip()
            if in_compaction:
                val = _strip_yaml_scalar(v_str)
                if k in ("max_tokens_per_file", "chars_per_token_estimate", "preserve_recent_entries") and isinstance(val, int) and val > 0:
                    cfg[k] = val
                continue

            subkey = k
            if k == "compaction" and not v_str:
                in_compaction = True
                compaction_indent = indent
            elif k == "mode" and v_str:
                cfg["mode"] = str(_strip_yaml_scalar(v_str)) or "inbox"
            elif k == "inbox_dir" and v_str:
                raw_inbox = str(_strip_yaml_scalar(v_str)).replace("\\", "/").strip("/")
                if raw_inbox.startswith(".context/"):
                    rel_part = raw_inbox[len(".context/"):]
                    cfg["inbox_dir"] = ctx_dir / rel_part if rel_part else ctx_dir / ".inbox"
                elif raw_inbox == ".context":
                    cfg["inbox_dir"] = ctx_dir / ".inbox"
                elif raw_inbox:
                    p = pathlib.Path(raw_inbox)
                    cfg["inbox_dir"] = p if p.is_absolute() else ctx_dir / raw_inbox

    if parsed_protected:
        cfg["protected_files"] = parsed_protected
    if parsed_direct:
        cfg["direct_append_files"] = parsed_direct
    return cfg


def _dump_patch_frontmatter(meta: dict[str, str]) -> str:
    keys = ("target", "target_section", "base_sha256", "skill", "created_at", "status", "summary")
    lines = ["---"]
    for k in keys:
        val = str(meta.get(k, "")).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ").strip()
        lines.append(f'{k}: "{val}"')
    lines.append("---")
    return "\n".join(lines)


def parse_patch_file(patch_path: pathlib.Path) -> tuple[dict[str, str], str]:
    """Parses YAML frontmatter and body from an inbox patch file."""
    text = patch_path.read_text(encoding="utf-8")
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", text, re.DOTALL)
    meta: dict[str, str] = {}
    body = text
    if m:
        fm_raw, body = m.groups()
        for ln in fm_raw.splitlines():
            s = ln.strip()
            if not s or s.startswith("#") or ":" not in s:
                continue
            k, v = s.split(":", 1)
            meta[k.strip()] = str(_strip_yaml_scalar(v.strip()))
    return meta, body.strip()


def _normalize_heading_key(heading_text: str) -> str:
    no_hashes = re.sub(r"^#+\s*", "", heading_text.strip())
    lowered = no_hashes.lower()
    # Keep ASCII letters, digits, whitespace; collapse whitespace and strip leading outline numbering
    cleaned = re.sub(r"[^a-z0-9\s]+", " ", lowered)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    cleaned = re.sub(r"^\d+\s+", "", cleaned).strip()
    return cleaned


def _extract_headings(lines: list[str]) -> list[tuple[int, int, str, str]]:
    """Returns [(line_idx, level, raw_heading_text, normalized_key)] outside fenced code blocks."""
    headings: list[tuple[int, int, str, str]] = []
    in_fence = False
    for idx, line in enumerate(lines):
        stripped = line.lstrip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        hm = re.match(r"^(#{1,6})\s+(.+?)\s*$", line)
        if hm:
            level = len(hm.group(1))
            raw_text = hm.group(2).strip()
            headings.append((idx, level, raw_text, _normalize_heading_key(raw_text)))
    return headings


def _find_target_heading(
    headings: list[tuple[int, int, str, str]],
    target_section: str,
) -> tuple[int, int, str, str] | None:
    query_raw = re.sub(r"^#+\s*", "", target_section.strip()).strip().lower()
    if not query_raw:
        return None
    for entry in headings:
        if entry[2].lower() == query_raw:
            return entry
    query_key = _normalize_heading_key(target_section)
    if not query_key:
        return None
    for entry in headings:
        if entry[3] == query_key:
            return entry
    if len(query_key) >= 4:
        for entry in headings:
            if query_key in entry[3] or (len(entry[3]) >= 4 and entry[3] in query_key):
                return entry
    return None


def merge_into_section(
    existing_text: str,
    patch_body: str,
    target_section: str = "",
    target_rel: str = "",
) -> str:
    """
    Merges `patch_body` into the matched `target_section` of `existing_text` (outside code fences),
    preserving section ordering, `---` dividers, and existing content.
    """
    body = patch_body.strip()
    if not body:
        raise ValueError("Patch body is empty; nothing to merge.")

    sec = target_section.strip()
    if not sec and target_rel == ".context/decisions.md" and "Product Decision Records" in existing_text:
        sec = "## 📚 Product Decision Records (PDRs)"

    base = existing_text.rstrip("\n")
    if not base:
        heading_line = ""
        if sec:
            heading_line = sec if sec.startswith("#") else f"## {sec}"
            body_first = body.splitlines()[0].strip()
            if _normalize_heading_key(body_first) != _normalize_heading_key(heading_line):
                return f"{heading_line}\n\n{body}\n"
        return f"{body}\n"

    lines = base.splitlines()
    headings = _extract_headings(lines)
    matched = _find_target_heading(headings, sec) if sec else None

    if matched is not None:
        h_idx, h_level, _raw_title, h_key = matched
        patch_lines = body.splitlines()
        if patch_lines and re.match(r"^#{1,6}\s+", patch_lines[0].strip()):
            if _normalize_heading_key(patch_lines[0]) == h_key:
                patch_lines = patch_lines[1:]
                while patch_lines and not patch_lines[0].strip():
                    patch_lines.pop(0)
        trimmed_patch = "\n".join(patch_lines).strip()

        next_h_idx = len(lines)
        for cand_idx, cand_level, _, _ in headings:
            if cand_idx > h_idx and cand_level <= h_level:
                next_h_idx = cand_idx
                break

        # Detect trailing `---` horizontal rule immediately before next_h_idx
        scan_idx = next_h_idx - 1
        while scan_idx > h_idx and not lines[scan_idx].strip():
            scan_idx -= 1
        has_divider = scan_idx > h_idx and lines[scan_idx].strip() == "---"
        insert_idx = scan_idx if has_divider else next_h_idx

        before = list(lines[:insert_idx])
        after = list(lines[insert_idx:])

        # Strip single placeholder HTML comment like `<!-- Append accepted PDRs below ... -->` if present at insertion tail? Keep or leave cleanly:
        while before and not before[-1].strip():
            before.pop()
        while after and not after[0].strip():
            after.pop(0)

        parts: list[str] = []
        if before:
            parts.append("\n".join(before))
        if trimmed_patch:
            parts.append(trimmed_patch)
        if after:
            parts.append("\n".join(after))
        merged = "\n\n".join(parts) + "\n"
    elif sec:
        heading_line = sec if sec.startswith("#") else f"## {sec}"
        first_line = body.splitlines()[0].strip()
        if re.match(r"^#{1,6}\s+", first_line) and _normalize_heading_key(first_line) == _normalize_heading_key(heading_line):
            merged = f"{base}\n\n---\n\n{body}\n"
        else:
            merged = f"{base}\n\n---\n\n{heading_line}\n\n{body}\n"
    else:
        merged = f"{base}\n\n{body}\n"

    # Remove CONTEXT_STATUS: UNINITIALIZED marker only if no [INSERT ...] placeholders remain outside fences
    no_fences = re.sub(r"```.*?```", "", merged, flags=re.DOTALL)
    if not re.search(r"\[INSERT\s+[^\]]+\]", no_fences, flags=re.IGNORECASE):
        merged = re.sub(r"<!--\s*CONTEXT_STATUS:\s*UNINITIALIZED\s*-->\s*\n?", "", merged, flags=re.IGNORECASE)

    return merged


def _generate_patch_filename(inbox_dir: pathlib.Path, skill: str, now_utc: datetime | None = None) -> str:
    dt = now_utc or datetime.now(timezone.utc)
    stamp = dt.strftime("%Y%m%d-%H%M%S")
    safe_skill = re.sub(r"[^a-z0-9-]+", "-", (skill or "manual").lower()).strip("-") or "manual"
    for _ in range(16):
        shortid = secrets.token_hex(3)
        candidate = f"{stamp}-{safe_skill}-{shortid}.md"
        if not (inbox_dir / candidate).exists():
            return candidate
    raise RuntimeError("Unable to allocate unique inbox patch filename.")


def stage_patch(
    context_dir: pathlib.Path | None = None,
    target: str = "",
    content: str = "",
    skill: str = "manual",
    target_section: str = "",
    summary: str = "",
    workspace_dir: pathlib.Path | None = None,
) -> dict[str, object]:
    """Stages a candidate Markdown patch in `.context/.inbox/` with `base_sha256`."""
    ctx_dir = _resolve_context_dir(context_dir, workspace_dir)
    cfg = load_governance_config(ctx_dir)
    inbox_dir = pathlib.Path(cfg["inbox_dir"])
    inbox_dir.mkdir(parents=True, exist_ok=True)

    norm_target = normalize_target(target)
    body = content.strip()
    if not body:
        raise ValueError("Cannot stage an empty patch payload.")

    # If the user passed a full patch containing frontmatter, unwrap inner body & inherit missing metadata
    fm_match = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", body, re.DOTALL)
    if fm_match:
        inner_body = fm_match.group(2).strip()
        if inner_body:
            body = inner_body

    target_file = _resolve_target_path(ctx_dir, norm_target)
    base_sha256 = compute_file_sha256(target_file)
    now_utc = datetime.now(timezone.utc)
    created_at = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")

    if not summary.strip():
        first_line = next((ln.strip().lstrip("#").strip() for ln in body.splitlines() if ln.strip()), "")
        summary_val = (first_line[:117] + "...") if len(first_line) > 120 else first_line
    else:
        summary_val = summary.strip()

    safe_skill = re.sub(r"[^a-z0-9-]+", "-", (skill or "manual").lower()).strip("-") or "manual"
    meta = {
        "target": norm_target,
        "target_section": target_section.strip(),
        "base_sha256": base_sha256,
        "skill": safe_skill,
        "created_at": created_at,
        "status": "pending",
        "summary": summary_val,
    }

    filename = _generate_patch_filename(inbox_dir, safe_skill, now_utc=now_utc)
    patch_path = inbox_dir / filename
    patch_path.write_text(f"{_dump_patch_frontmatter(meta)}\n\n{body}\n", encoding="utf-8")

    return {
        "ok": True,
        "patch_id": filename,
        "path": str(patch_path),
        "target": norm_target,
        "target_section": meta["target_section"],
        "base_sha256": base_sha256,
        "skill": safe_skill,
        "created_at": created_at,
        "status": "pending",
        "summary": summary_val,
    }


def _resolve_patch_file(inbox_dir: pathlib.Path, patch_ref: str) -> pathlib.Path:
    raw = str(patch_ref or "").strip()
    if not raw:
        raise ValueError("Patch identifier is required.")
    candidate_name = pathlib.Path(raw).name
    if raw != candidate_name and raw.replace("\\", "/") not in (f".inbox/{candidate_name}", f".context/.inbox/{candidate_name}"):
        raise ValueError(f"Invalid patch reference (path traversal rejected): {patch_ref!r}")
    if not candidate_name.endswith(".md"):
        candidate_name = f"{candidate_name}.md"
    if candidate_name.startswith(".") or candidate_name.lower() == "readme.md":
        raise ValueError(f"Protected inbox file cannot be modified: {candidate_name}")

    inbox_resolved = inbox_dir.resolve()
    resolved = (inbox_resolved / candidate_name).resolve()
    if resolved.parent != inbox_resolved:
        raise ValueError(f"Patch escapes inbox directory: {patch_ref!r}")
    if not resolved.is_file():
        raise FileNotFoundError(f"Patch not found in inbox: {candidate_name}")
    return resolved


def list_patches(
    context_dir: pathlib.Path | None = None,
    workspace_dir: pathlib.Path | None = None,
) -> list[dict[str, object]]:
    """Lists pending patches in `.context/.inbox/` along with base SHA-256 staleness state."""
    ctx_dir = _resolve_context_dir(context_dir, workspace_dir)
    cfg = load_governance_config(ctx_dir)
    inbox_dir = pathlib.Path(cfg["inbox_dir"])
    if not inbox_dir.is_dir():
        return []

    patches: list[dict[str, object]] = []
    for p in sorted(inbox_dir.glob("*.md")):
        if p.name.startswith(".") or p.name.lower() == "readme.md":
            continue
        meta, body = parse_patch_file(p)
        raw_target = meta.get("target", "")
        valid_target = True
        norm_target = raw_target
        current_sha = "UNKNOWN"
        target_exists = False
        stale = False

        try:
            norm_target = normalize_target(raw_target)
            tf = _resolve_target_path(ctx_dir, norm_target)
            target_exists = tf.is_file()
            current_sha = compute_file_sha256(tf)
            base_sha = meta.get("base_sha256", "").strip()
            stale = bool(base_sha and base_sha != current_sha)
        except ValueError:
            valid_target = False

        summary = meta.get("summary", "").strip()
        if not summary:
            first_line = next((ln.strip().lstrip("#").strip() for ln in body.splitlines() if ln.strip()), "")
            summary = (first_line[:117] + "...") if len(first_line) > 120 else first_line

        status = meta.get("status", "pending") or "pending"
        effective_status = "conflict" if stale else ("invalid" if not valid_target else status)

        patches.append({
            "patch_id": p.name,
            "path": str(p),
            "target": norm_target,
            "target_section": meta.get("target_section", ""),
            "skill": meta.get("skill", "unknown"),
            "created_at": meta.get("created_at", ""),
            "status": status,
            "effective_status": effective_status,
            "base_sha256": meta.get("base_sha256", ""),
            "current_sha256": current_sha,
            "stale": stale,
            "valid_target": valid_target,
            "target_exists": target_exists,
            "summary": summary,
            "content": body,
            "bytes": len(body.encode("utf-8")),
        })
    return patches


def apply_patch(
    context_dir: pathlib.Path | None = None,
    patch_ref: str = "",
    force: bool = False,
    workspace_dir: pathlib.Path | None = None,
) -> dict[str, object]:
    """Applies a staged patch if `base_sha256` matches the current target file (or `force=True`)."""
    ctx_dir = _resolve_context_dir(context_dir, workspace_dir)
    cfg = load_governance_config(ctx_dir)
    inbox_dir = pathlib.Path(cfg["inbox_dir"])
    patch_path = _resolve_patch_file(inbox_dir, patch_ref)
    meta, body = parse_patch_file(patch_path)

    norm_target = normalize_target(meta.get("target", ""))
    target_file = _resolve_target_path(ctx_dir, norm_target)
    current_sha = compute_file_sha256(target_file)
    expected_sha = meta.get("base_sha256", "").strip()

    if expected_sha and expected_sha != current_sha and not force:
        return {
            "ok": False,
            "decision": "block",
            "status": "conflict",
            "patch_id": patch_path.name,
            "target": norm_target,
            "expected_sha256": expected_sha,
            "current_sha256": current_sha,
            "reason": (
                f"Base SHA-256 mismatch on {norm_target}: patch expected {expected_sha[:12]}..., "
                f"found {current_sha[:12]}... Target file changed since patch was staged."
            ),
        }

    existing_text = target_file.read_text(encoding="utf-8") if target_file.is_file() else ""
    merged_text = merge_into_section(
        existing_text,
        body,
        target_section=meta.get("target_section", ""),
        target_rel=norm_target,
    )
    target_file.parent.mkdir(parents=True, exist_ok=True)
    target_file.write_text(merged_text, encoding="utf-8")
    new_sha = compute_file_sha256(target_file)
    patch_path.unlink()

    return {
        "ok": True,
        "decision": "allow",
        "status": "applied",
        "patch_id": patch_path.name,
        "target": norm_target,
        "target_section": meta.get("target_section", ""),
        "previous_sha256": current_sha,
        "new_sha256": new_sha,
        "forced": bool(force and expected_sha and expected_sha != current_sha),
    }


def discard_patch(
    context_dir: pathlib.Path | None = None,
    patch_ref: str = "",
    workspace_dir: pathlib.Path | None = None,
) -> dict[str, object]:
    """Deletes a pending patch from `.context/.inbox/` without altering target `.context/` files."""
    ctx_dir = _resolve_context_dir(context_dir, workspace_dir)
    cfg = load_governance_config(ctx_dir)
    inbox_dir = pathlib.Path(cfg["inbox_dir"])
    patch_path = _resolve_patch_file(inbox_dir, patch_ref)
    meta, _ = parse_patch_file(patch_path)
    patch_path.unlink()
    return {
        "ok": True,
        "status": "discarded",
        "patch_id": patch_path.name,
        "target": meta.get("target", ""),
    }


def validate_context_schema(file_path: pathlib.Path) -> tuple[bool, list[str]]:
    """
    Verifies a `.context/*.md` file retains its canonical per-file structure
    and has not been collapsed into a generic 5-heading summary (C5 failure mode).
    """
    if not file_path.is_file():
        return False, [f"File not found: {file_path}"]

    text = file_path.read_text(encoding="utf-8")
    headings = _extract_headings(text.splitlines())
    norm_keys = [h[3] for h in headings]
    raw_lower = [h[2].lower() for h in headings]

    violations: list[str] = []
    for forbidden in FORBIDDEN_COLLAPSED_HEADINGS:
        if any(forbidden in raw or _normalize_heading_key(forbidden) == nk for raw, nk in zip(raw_lower, norm_keys)):
            violations.append(
                f"Detected destructive C5 generic collapsed heading matching {forbidden!r}"
            )

    rule = CANONICAL_SCHEMA_RULES.get(file_path.name)
    if rule:
        req_groups = rule.get("required_any_groups", [])
        for group in req_groups:  # type: ignore[attr-defined]
            if not any(any(kw in nk or kw in raw for kw in group) for raw, nk in zip(raw_lower, norm_keys)):
                violations.append(
                    f"{file_path.name} missing canonical section matching one of: {group}"
                )
        opt_kws = rule.get("optional_keywords", ())
        min_opt = int(rule.get("min_optional_matches", 0))  # type: ignore[arg-type]
        if opt_kws and min_opt > 0:
            matched_opt = sum(
                1 for kw in opt_kws if any(kw in nk or kw in raw for raw, nk in zip(raw_lower, norm_keys))
            )
            if matched_opt < min_opt:
                violations.append(
                    f"{file_path.name} matched only {matched_opt}/{min_opt} canonical structural sections ({opt_kws})"
                )

    return len(violations) == 0, violations


def get_context_status(
    context_dir: pathlib.Path | None = None,
    workspace_dir: pathlib.Path | None = None,
) -> dict[str, object]:
    """Computes token budgets, ceiling status, schema validity, and inbox backlog summary."""
    ctx_dir = _resolve_context_dir(context_dir, workspace_dir)
    cfg = load_governance_config(ctx_dir)
    max_tokens = int(cfg["max_tokens_per_file"])
    chars_per_token = max(1, int(cfg["chars_per_token_estimate"]))
    protected_names = {pathlib.Path(p).name for p in cfg["protected_files"]}

    files_report: list[dict[str, object]] = []
    target_names = [pathlib.Path(t).name for t in ALLOWED_TARGETS]
    # Also include decisions-archive.md if present
    if (ctx_dir / "decisions-archive.md").is_file():
        target_names.append("decisions-archive.md")

    for fname in target_names:
        fp = ctx_dir / fname
        if not fp.is_file():
            files_report.append({
                "filename": fname,
                "rel_path": f".context/{fname}",
                "exists": False,
                "protected": fname in protected_names,
                "initialized": False,
                "lines": 0,
                "chars": 0,
                "estimated_tokens": 0,
                "max_tokens": max_tokens,
                "utilization_pct": 0.0,
                "over_budget": False,
                "over_line_limit": False,
                "schema_valid": False,
                "schema_violations": ["File does not exist"],
                "sha256": "MISSING",
            })
            continue

        raw = fp.read_text(encoding="utf-8")
        lines = len(raw.splitlines())
        chars = len(raw)
        est_tokens = chars // chars_per_token
        uninitialized = bool(re.search(r"CONTEXT_STATUS:\s*UNINITIALIZED", raw, re.IGNORECASE))
        if fname == "decisions-archive.md":
            schema_ok, schema_errs = True, []
        else:
            schema_ok, schema_errs = validate_context_schema(fp)

        files_report.append({
            "filename": fname,
            "rel_path": f".context/{fname}",
            "exists": True,
            "protected": fname in protected_names,
            "initialized": not uninitialized,
            "lines": lines,
            "chars": chars,
            "estimated_tokens": est_tokens,
            "max_tokens": max_tokens,
            "utilization_pct": round((est_tokens / max(1, max_tokens)) * 100.0, 1),
            "over_budget": est_tokens > max_tokens,
            "over_line_limit": lines > 300,
            "schema_valid": schema_ok,
            "schema_violations": schema_errs,
            "sha256": compute_sha256_bytes(fp.read_bytes()),
        })

    patches = list_patches(ctx_dir)
    stale_count = sum(1 for p in patches if p.get("stale"))
    return {
        "context_dir": str(ctx_dir),
        "governance_mode": cfg["mode"],
        "max_tokens_per_file": max_tokens,
        "chars_per_token_estimate": chars_per_token,
        "preserve_recent_entries": cfg["preserve_recent_entries"],
        "inbox": {
            "dir": str(cfg["inbox_dir"]),
            "pending_count": len(patches),
            "stale_count": stale_count,
        },
        "files": files_report,
    }


def archive_decisions(
    context_dir: pathlib.Path | None = None,
    keep_recent: int | None = None,
    force: bool = False,
    dry_run: bool = False,
    workspace_dir: pathlib.Path | None = None,
) -> dict[str, object]:
    """
    Moves older PDR entries **verbatim** from `.context/decisions.md` into `.context/decisions-archive.md`,
    preserving the newest `keep_recent` PDRs intact without summarizing or rewriting history.
    """
    ctx_dir = _resolve_context_dir(context_dir, workspace_dir)
    cfg = load_governance_config(ctx_dir)
    keep_n = int(cfg["preserve_recent_entries"]) if keep_recent is None else max(1, int(keep_recent))
    max_tokens = int(cfg["max_tokens_per_file"])
    chars_per_token = max(1, int(cfg["chars_per_token_estimate"]))

    dec_file = ctx_dir / "decisions.md"
    if not dec_file.is_file():
        raise FileNotFoundError(f"Missing decisions file: {dec_file}")

    raw_text = dec_file.read_text(encoding="utf-8")
    tokens_before = len(raw_text) // chars_per_token
    if tokens_before <= max_tokens and not force:
        return {
            "ok": True,
            "status": "skipped_within_budget",
            "archived_count": 0,
            "kept_count": 0,
            "tokens_before": tokens_before,
            "tokens_after": tokens_before,
            "max_tokens": max_tokens,
        }

    # Locate the Product Decision Records section heading
    lines = raw_text.splitlines()
    headings = _extract_headings(lines)
    pdr_section = _find_target_heading(headings, "Product Decision Records")
    if pdr_section is None:
        raise ValueError("Could not locate 'Product Decision Records' heading in decisions.md")

    sec_line_idx = pdr_section[0]
    prefix_text = "\n".join(lines[: sec_line_idx + 1]).rstrip()
    section_body = "\n".join(lines[sec_line_idx + 1 :])

    # Split verbatim PDR blocks starting with `### PDR-...`
    pdr_matches = list(re.finditer(r"(?m)^###\s+PDR-[^\n]+", section_body))
    if len(pdr_matches) <= keep_n:
        return {
            "ok": True,
            "status": "nothing_to_archive",
            "archived_count": 0,
            "kept_count": len(pdr_matches),
            "tokens_before": tokens_before,
            "tokens_after": tokens_before,
            "max_tokens": max_tokens,
        }

    preamble = section_body[: pdr_matches[0].start()].strip()
    raw_blocks: list[str] = []
    for i, match in enumerate(pdr_matches):
        start = match.start()
        end = pdr_matches[i + 1].start() if i + 1 < len(pdr_matches) else len(section_body)
        block = section_body[start:end].strip()
        # Strip trailing standalone horizontal rule separator inside block if we will rejoin with ---
        block = re.sub(r"\n+\s*---\s*$", "", block).strip()
        raw_blocks.append(block)

    split_idx = len(raw_blocks) - keep_n
    to_archive = raw_blocks[:split_idx]
    to_keep = raw_blocks[split_idx:]

    archive_file = ctx_dir / "decisions-archive.md"
    archive_header = (
        "# 📦 Product Decision Archive (`decisions-archive.md`)\n\n"
        "> **Immutable Verbatim PDR Archive:** Older Product Decision Records relocated verbatim "
        "from `.context/decisions.md` without summarization.\n\n---\n\n"
    )
    existing_archive = archive_file.read_text(encoding="utf-8").strip() if archive_file.is_file() else ""
    archived_payload = "\n\n---\n\n".join(to_archive)
    if existing_archive:
        new_archive_text = f"{existing_archive}\n\n---\n\n{archived_payload}\n"
    else:
        new_archive_text = f"{archive_header}{archived_payload}\n"

    kept_parts = [prefix_text]
    if preamble:
        kept_parts.append(preamble)
    kept_parts.append("\n\n---\n\n".join(to_keep))
    new_decisions_text = "\n\n".join(kept_parts).rstrip() + "\n"
    tokens_after = len(new_decisions_text) // chars_per_token

    if not dry_run:
        archive_file.write_text(new_archive_text, encoding="utf-8")
        dec_file.write_text(new_decisions_text, encoding="utf-8")

    return {
        "ok": True,
        "status": "dry_run" if dry_run else "archived",
        "archived_count": len(to_archive),
        "kept_count": len(to_keep),
        "tokens_before": tokens_before,
        "tokens_after": tokens_after,
        "max_tokens": max_tokens,
        "archive_path": str(archive_file),
    }


def _print_list_table(patches: list[dict[str, object]]) -> None:
    if not patches:
        print("Inbox is clean (0 pending patches).")
        return
    print(f"Pending Context Inbox Patches ({len(patches)}):")
    print("-" * 100)
    print(f"{'#':<3} {'Patch ID':<42} {'Target':<32} {'Skill':<18} {'Status':<10}")
    print("-" * 100)
    for idx, p in enumerate(patches, 1):
        print(
            f"{idx:<3} {str(p['patch_id']):<42} {str(p['target']):<32} "
            f"{str(p['skill']):<18} {str(p['effective_status']):<10}"
        )
        if p.get("summary"):
            print(f"    Summary: {p['summary']}")
        if p.get("target_section"):
            print(f"    Section: {p['target_section']}")


def _print_status_table(report: dict[str, object]) -> None:
    inbox_info = report["inbox"]
    print(
        f"Context Knowledge Core Status (mode={report['governance_mode']}, "
        f"budget={report['max_tokens_per_file']} tokens, "
        f"inbox={inbox_info['pending_count']} pending / {inbox_info['stale_count']} stale):"
    )
    print("-" * 102)
    print(f"{'File':<32} {'Protected':<10} {'Lines':<7} {'Tokens':<8} {'Budget%':<9} {'Schema':<8} {'State'}")
    print("-" * 102)
    for f in report["files"]:  # type: ignore[attr-defined]
        prot = "yes" if f["protected"] else "no"
        schema = "OK" if f["schema_valid"] else "INVALID"
        flags: list[str] = []
        if not f["exists"]:
            flags.append("MISSING")
        elif not f["initialized"]:
            flags.append("UNINITIALIZED")
        if f["over_budget"]:
            flags.append("OVER_TOKENS")
        if f["over_line_limit"]:
            flags.append("OVER_300L")
        state = ", ".join(flags) if flags else "OK"
        print(
            f"{str(f['filename']):<32} {prot:<10} {str(f['lines']):<7} "
            f"{str(f['estimated_tokens']):<8} {str(f['utilization_pct']) + '%':<9} {schema:<8} {state}"
        )


def _emit(payload: dict[str, object], as_json: bool) -> None:
    if as_json:
        print(json.dumps(payload, indent=2))
        return
    for key, val in payload.items():
        if isinstance(val, (list, dict)):
            print(f"{key}: {json.dumps(val)}")
        else:
            print(f"{key}: {val}")


def main(argv: list[str] | None = None) -> int:
    common = argparse.ArgumentParser(add_help=False)
    ws_action = add_workspace_arg(common)
    ws_action.default = argparse.SUPPRESS
    common.add_argument("--context-dir", type=str, default=argparse.SUPPRESS, help="Path to .context directory (default: <workspace>/.context)")
    common.add_argument("--format", choices=["table", "json"], default=argparse.SUPPRESS, help="Output format (default: table)")
    common.add_argument("--json", action="store_true", dest="as_json", default=argparse.SUPPRESS, help="Emit JSON output")

    parser = argparse.ArgumentParser(
        description="Deterministic Context Memory Inbox & Schema-Preserving Compactor",
        parents=[common],
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", parents=[common], help="List staged patches in .context/.inbox/")

    p_stage = sub.add_parser("stage", parents=[common], help="Stage a new patch into .context/.inbox/")
    p_stage.add_argument("--target", required=True, help="Target .context file (e.g. .context/decisions.md)")
    p_stage.add_argument("--skill", default="manual", help="Originating skill ID")
    p_stage.add_argument("--section", default="", help="Target Markdown heading/section")
    p_stage.add_argument("--summary", default="", help="One-sentence summary of the patch")
    p_stage.add_argument("--content", default=None, help="Markdown patch content")
    p_stage.add_argument("--content-file", default=None, help="File path containing Markdown patch content")

    p_apply = sub.add_parser("apply", parents=[common], help="Verify base SHA-256 and merge a staged patch")
    p_apply.add_argument("patch", help="Patch filename or ID inside .context/.inbox/")
    p_apply.add_argument("--force", action="store_true", help="Apply even if base_sha256 differs from current file")

    p_discard = sub.add_parser("discard", parents=[common], help="Discard a staged patch without modifying context")
    p_discard.add_argument("patch", help="Patch filename or ID inside .context/.inbox/")

    sub.add_parser("status", parents=[common], help="Report token counts, ceilings, schema validity & inbox state")

    p_val = sub.add_parser("validate-schema", parents=[common], help="Verify .context/*.md per-file canonical schemas")
    p_val.add_argument("--file", default="", help="Single context file to validate (defaults to all .context/*.md)")

    p_arch = sub.add_parser("archive-decisions", parents=[common], help="Archive older PDRs verbatim to decisions-archive.md")
    p_arch.add_argument("--keep-recent", type=int, default=None, help="Newest PDR count to retain in decisions.md")
    p_arch.add_argument("--force", action="store_true", help="Archive even if decisions.md is under max_tokens_per_file")
    p_arch.add_argument("--dry-run", action="store_true", help="Preview archival counts without writing files")

    args = parser.parse_args(argv)
    as_json = bool(getattr(args, "as_json", False) or getattr(args, "format", "table") == "json")
    workspace_dir = get_workspace_dir(getattr(args, "workspace", None))
    ctx_dir = _resolve_context_dir(getattr(args, "context_dir", None), workspace_dir=workspace_dir)

    try:
        if args.command == "list":
            patches = list_patches(ctx_dir)
            if as_json:
                stale_count = sum(1 for p in patches if p.get("stale"))
                print(json.dumps({"count": len(patches), "stale_count": stale_count, "patches": patches}, indent=2))
            else:
                _print_list_table(patches)
            return 0

        if args.command == "stage":
            if args.content is not None:
                raw_content = args.content
            elif args.content_file is not None:
                cf_path = pathlib.Path(args.content_file).expanduser()
                if not cf_path.is_absolute():
                    ws_cf = (workspace_dir / cf_path).resolve()
                    cf_path = ws_cf if ws_cf.is_file() else cf_path.resolve()
                raw_content = cf_path.read_text(encoding="utf-8")
            elif not sys.stdin.isatty():
                raw_content = sys.stdin.read()
            else:
                raise ValueError("Provide --content, --content-file, or piped stdin for stage.")
            res = stage_patch(
                ctx_dir,
                target=args.target,
                content=raw_content,
                skill=args.skill,
                target_section=args.section,
                summary=args.summary,
            )
            _emit(res, as_json)
            return 0

        if args.command == "apply":
            res = apply_patch(ctx_dir, args.patch, force=bool(args.force))
            _emit(res, as_json)
            return 0 if res.get("ok") else 2

        if args.command == "discard":
            res = discard_patch(ctx_dir, args.patch)
            _emit(res, as_json)
            return 0

        if args.command == "status":
            report = get_context_status(ctx_dir)
            if as_json:
                print(json.dumps(report, indent=2))
            else:
                _print_status_table(report)
            return 0

        if args.command == "validate-schema":
            if args.file:
                f_path = pathlib.Path(args.file).expanduser()
                if not f_path.is_absolute():
                    ws_f = (workspace_dir / f_path).resolve()
                    ctx_f = (ctx_dir / f_path).resolve()
                    f_path = ws_f if ws_f.is_file() else (ctx_f if ctx_f.is_file() else ws_f)
                targets = [f_path]
            else:
                targets = [ctx_dir / pathlib.Path(t).name for t in ALLOWED_TARGETS if (ctx_dir / pathlib.Path(t).name).is_file()]
            all_ok = True
            results: list[dict[str, object]] = []
            for tf in targets:
                ok, errs = validate_context_schema(tf)
                if not ok:
                    all_ok = False
                results.append({"file": str(tf), "valid": ok, "violations": errs})
            payload = {"ok": all_ok, "decision": "allow" if all_ok else "block", "results": results}
            _emit(payload, as_json)
            return 0 if all_ok else 2

        if args.command == "archive-decisions":
            res = archive_decisions(
                ctx_dir,
                keep_recent=args.keep_recent,
                force=bool(args.force),
                dry_run=bool(args.dry_run),
            )
            _emit(res, as_json)
            return 0

    except (ValueError, FileNotFoundError, RuntimeError) as exc:
        err_payload = {"ok": False, "decision": "block", "error": str(exc)}
        if as_json:
            print(json.dumps(err_payload, indent=2))
        else:
            print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    return 0


if __name__ == "__main__":
    sys.exit(main())
