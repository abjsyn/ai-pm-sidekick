#!/usr/bin/env python3
"""
Mechanical epistemic & repository verification gate for AI PM Sidekick.
Supports four modes:
  1. --mode pre-skill : Verifies required .context/* files (loaded dynamically from
                        dist/harness-manifest.json and SKILL.md frontmatter) exist, are
                        initialized past starter templates, and checks 300-line / token ceilings.
  2. --mode verify-stop: Verifies generated PRD/User Story artifacts do not contain unresolved
                         placeholder tokens ([TBD], TODO:, [INSERT ...], ???), enforces Gherkin
                         Given/When/Then scenarios on user stories, and grounding citations on PRDs.
  3. --mode hook       : Multi-runtime prompt-submission hook adapter (Claude Code UserPromptSubmit,
                         Antigravity PreInvocation, Cursor beforeSubmitPrompt). Reads hook JSON from
                         stdin, checks required .context/* files when a gated skill is invoked, and
                         emits runtime-native JSON with exit code 0.
  4. --mode check-repo : Deterministic CI & repository parity linter checking multi-runtime export
                         parity, hardcoded developer paths (/home/...), broken relative Markdown
                         links, and references to deleted legacy sync-* skills.
  5. --mode post-turn  : Post-turn / Stop lifecycle guard checking populated .context/*.md ceilings
                         and scanning recently modified docs/**/*.md deliverables for placeholders.
                         Supports Claude Code Stop, Antigravity Stop, Cursor stop, and CLI/Vibe.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import sys
import time

_SCRIPTS_DIR = str(pathlib.Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from _paths import add_workspace_arg, get_plugin_root, get_workspace_dir

PLUGIN_ROOT = get_plugin_root()
SCRIPT_ROOT = PLUGIN_ROOT  # backwards-compatible alias

FORBIDDEN_ARTIFACT_PATTERNS: list[tuple[str, str]] = [
    (r"\[TBD\]", "Unresolved [TBD] placeholder found"),
    (r"\bTODO:", "Unresolved TODO: marker found"),
    (r"\[INSERT\s+[^\]]+\]", "Unfilled template bracket [INSERT ...] found"),
    (r"\?\?\?+", "Unresolved '???' placeholder marker found"),
    (r"CONTEXT_STATUS:\s*UNINITIALIZED", "Uninitialized context template marker found"),
]

DEPRECATED_SYNC_SKILLS: tuple[str, ...] = tuple(
    f"sync-{suffix}" for suffix in ("jira", "confluence", "github-issues", "figma", "miro", "notion", "linear")
)


def _parse_frontmatter_context_files(skill_md_path: pathlib.Path) -> list[str]:
    try:
        text = skill_md_path.read_text(encoding="utf-8")
    except Exception:
        return []
    fm_match = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.DOTALL)
    if not fm_match:
        return []
    yaml_text = fm_match.group(1)
    req_block = re.search(
        r"^requires:\s*\n(?:\s+context_files:\s*\n)((?:\s*-\s*[^\n]+\n?)+)",
        yaml_text,
        re.MULTILINE,
    )
    if not req_block:
        return []
    files: list[str] = []
    for line in req_block.group(1).splitlines():
        m = re.match(r"^\s*-\s*(.+)$", line)
        if m:
            files.append(m.group(1).strip().strip("'\""))
    return files


def load_skill_requirements(plugin_root: pathlib.Path | None = None) -> dict[str, list[str]]:
    """Loads per-skill required context files dynamically from manifest + SKILL.md frontmatter."""
    roots: list[pathlib.Path] = []
    if plugin_root is not None:
        roots.append(plugin_root.resolve())
    if PLUGIN_ROOT not in roots:
        roots.append(PLUGIN_ROOT)

    reqs: dict[str, list[str]] = {}

    # 1. Load from dist/harness-manifest.json if available
    for root in roots:
        manifest_path = root / "dist" / "harness-manifest.json"
        if manifest_path.is_file():
            try:
                data = json.loads(manifest_path.read_text(encoding="utf-8"))
                for s in data.get("skills", []):
                    sid = s.get("id")
                    if not sid:
                        continue
                    ctx_files = (
                        (s.get("requires") or {}).get("context_files")
                        or s.get("required_context_files")
                        or []
                    )
                    if isinstance(ctx_files, list):
                        reqs[sid] = [str(x) for x in ctx_files]
                break
            except Exception:
                pass

    # 2. Overlay direct frontmatter requires.context_files from skills/*/SKILL.md (or .agents/skills/)
    for root in roots:
        skills_dir = root / "skills"
        if not skills_dir.is_dir():
            skills_dir = root / ".agents" / "skills"
        if skills_dir.is_dir():
            for sf in sorted(skills_dir.glob("*/SKILL.md")):
                sid = sf.parent.name
                if sid == "project-harness":
                    continue
                fm_files = _parse_frontmatter_context_files(sf)
                if fm_files:
                    reqs[sid] = fm_files
            break

    return reqs


def _read_compaction_limits(context_dir: pathlib.Path) -> tuple[int, int, int]:
    """Returns (max_lines, max_tokens_per_file, chars_per_token_estimate)."""
    max_lines = 300
    max_tokens = 4000
    chars_per_token = 4
    cfg_file = context_dir / "harness-config.yaml"
    if cfg_file.is_file():
        try:
            txt = cfg_file.read_text(encoding="utf-8")
            m_tok = re.search(r"max_tokens_per_file:\s*(\d+)", txt)
            m_cpt = re.search(r"chars_per_token_estimate:\s*(\d+)", txt)
            if m_tok:
                max_tokens = int(m_tok.group(1))
            if m_cpt and int(m_cpt.group(1)) > 0:
                chars_per_token = int(m_cpt.group(1))
        except Exception:
            pass
    return max_lines, max_tokens, chars_per_token


def inspect_context_file(
    file_path: pathlib.Path,
    min_chars: int = 80,
    max_lines: int = 300,
    max_tokens: int = 4000,
    chars_per_token: int = 4,
    strict_ceiling: bool = False,
) -> tuple[bool, str, str | None]:
    if not file_path.exists():
        return False, f"Missing required context file: {file_path}", None

    content = file_path.read_text(encoding="utf-8").strip()
    if not content:
        return False, f"Context file '{file_path}' is empty.", None

    # YAML config files (.context/harness-config.yaml)
    if file_path.suffix in (".yaml", ".yml"):
        active_lines = [
            ln for ln in content.splitlines() if ln.strip() and not ln.lstrip().startswith("#")
        ]
        if len(active_lines) < 3:
            return False, f"Configuration file '{file_path}' has insufficient active settings.", None
        return True, "OK", None

    # Reject uninitialized starter templates
    if re.search(r"CONTEXT_STATUS:\s*UNINITIALIZED", content, re.IGNORECASE):
        return (
            False,
            f"Context file '{file_path}' is still an uninitialized starter template "
            f"(CONTEXT_STATUS: UNINITIALIZED). Run /ingest-context to populate real product data.",
            None,
        )

    fm_match = re.match(r"^---\s*\n(.*?)\n---\s*\n", content, re.DOTALL)
    if fm_match and re.search(r"^initialized:\s*false\b", fm_match.group(1), re.MULTILINE | re.IGNORECASE):
        return (
            False,
            f"Context file '{file_path}' has frontmatter 'initialized: false'. Run /ingest-context first.",
            None,
        )

    # Check for unfilled placeholders outside fenced code blocks
    without_fences = re.sub(r"```.*?```", "", content, flags=re.DOTALL)
    for pat, label in (
        (r"\[INSERT\s+[^\]]+\]", "unfilled [INSERT ...] template placeholder"),
        (r"\[TBD\]", "unresolved [TBD] placeholder"),
        (r"\bTODO:", "unresolved TODO: marker"),
    ):
        if re.search(pat, without_fences, flags=re.IGNORECASE):
            return (
                False,
                f"Context file '{file_path}' contains {label}. Complete or remove placeholders first.",
                None,
            )

    # Strip frontmatter, HTML comments, and Markdown headings to measure actual substance
    body_only = content[fm_match.end():] if fm_match else content
    stripped = re.sub(r"<!--.*?-->", "", body_only, flags=re.DOTALL)
    stripped = re.sub(r"^#+\s+.*$", "", stripped, flags=re.MULTILINE).strip()
    if len(stripped) < min_chars:
        return (
            False,
            f"Context file '{file_path}' has insufficient content ({len(stripped)} chars < {min_chars}). "
            f"Run /ingest-context or /validate-idea first.",
            None,
        )

    line_count = len(content.splitlines())
    est_tokens = len(content) // max(1, chars_per_token)
    warning: str | None = None
    if line_count > max_lines or est_tokens > max_tokens:
        warning = (
            f"Context ceiling exceeded in '{file_path}' ({line_count} lines / ~{est_tokens} tokens; "
            f"soft limit: {max_lines} lines / {max_tokens} tokens). Run /compact-context."
        )
        if strict_ceiling:
            return False, warning, warning

    return True, "OK", warning


def is_context_populated(file_path: pathlib.Path, min_chars: int = 80) -> tuple[bool, str]:
    """Backwards-compatible 2-tuple helper."""
    ok, msg, _ = inspect_context_file(file_path, min_chars=min_chars)
    return ok, msg


def check_missing_context(
    skill: str,
    context_dir: pathlib.Path,
    strict_ceiling: bool = False,
) -> tuple[list[str], list[str]]:
    skill_reqs = load_skill_requirements(PLUGIN_ROOT)
    required_files = skill_reqs.get(skill, [])
    max_lines, max_tokens, chars_per_token = _read_compaction_limits(context_dir)

    failures: list[str] = []
    warnings: list[str] = []
    for rel_path in required_files:
        clean_name = rel_path[len(".context/"):] if rel_path.startswith(".context/") else rel_path
        target = context_dir / clean_name
        ok, msg, warn = inspect_context_file(
            target,
            max_lines=max_lines,
            max_tokens=max_tokens,
            chars_per_token=chars_per_token,
            strict_ceiling=strict_ceiling,
        )
        if not ok:
            failures.append(msg)
        elif warn:
            warnings.append(warn)
    return failures, warnings


def check_pre_skill(skill: str, context_dir: pathlib.Path, strict_ceiling: bool = False) -> int:
    failures, warnings = check_missing_context(skill, context_dir, strict_ceiling=strict_ceiling)
    if failures:
        payload: dict[str, object] = {
            "decision": "block",
            "skill": skill,
            "reason": "Epistemic Gate Blocked Execution: Required product context is missing or uninitialized.",
            "violations": failures,
            "remediation": "Populate the required .context/ files via /ingest-context before invoking this skill.",
        }
        if warnings:
            payload["warnings"] = warnings
        print(json.dumps(payload, indent=2))
        return 2

    out: dict[str, object] = {"decision": "allow", "skill": skill, "status": "Context verified"}
    if warnings:
        out["warnings"] = warnings
    print(json.dumps(out))
    return 0


def read_hook_payload() -> dict[str, object]:
    if sys.stdin.isatty():
        return {}
    raw = sys.stdin.read().strip()
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        return {}


def extract_invoked_skills(prompt: str, known_skills: dict[str, list[str]]) -> list[str]:
    if not prompt:
        return []
    matched: list[str] = []
    for skill in sorted(known_skills.keys()):
        pattern = rf"(?:^|[^a-zA-Z0-9_-])/{re.escape(skill)}(?![a-zA-Z0-9_-])"
        if re.search(pattern, prompt, flags=re.IGNORECASE):
            matched.append(skill)
    return matched


def detect_hook_runtime(
    payload: dict[str, object],
    mode: str,
    explicit_runtime: str = "auto",
) -> str:
    """Determines hook runtime protocol ('claude', 'agy', 'cursor', or 'cli')."""
    if explicit_runtime and explicit_runtime != "auto":
        return explicit_runtime

    if payload:
        agy_keys = {
            "hookEventName",
            "conversationId",
            "workspacePaths",
            "invocationNum",
            "lastUserInput",
            "continuationActive",
            "terminationReason",
        }
        if any(k in payload for k in agy_keys):
            return "agy"

        hook_event = payload.get("hook_event_name")
        cursor_keys = {"cursor_version", "workspace_roots", "generation_id", "loop_count"}
        if any(k in payload for k in cursor_keys) or hook_event in ("beforeSubmitPrompt", "stop"):
            return "cursor"

        claude_keys = {"stop_hook_active", "session_id", "transcript_path"}
        if any(k in payload for k in claude_keys) or hook_event in ("UserPromptSubmit", "Stop"):
            return "claude"

    if (os.environ.get("CLAUDE_PLUGIN_ROOT") or "").strip():
        return "claude"
    if (os.environ.get("CURSOR_PLUGIN_ROOT") or "").strip():
        return "cursor"

    return "claude" if mode == "hook" else "cli"


def _extract_payload_cwd(payload: dict[str, object]) -> str | None:
    cwd = payload.get("cwd")
    if isinstance(cwd, str) and cwd.strip():
        return cwd.strip()
    for list_key in ("workspacePaths", "workspace_roots"):
        roots = payload.get(list_key)
        if isinstance(roots, list):
            for entry in roots:
                if isinstance(entry, str) and entry.strip():
                    return entry.strip()
    return None


def _resolve_hook_workspace_and_context(
    payload: dict[str, object],
    context_dir: pathlib.Path | None = None,
    workspace_arg: str | None = None,
) -> tuple[pathlib.Path, pathlib.Path]:
    hook_cwd = _extract_payload_cwd(payload)
    has_env_ws = bool((os.environ.get("PM_SIDEKICK_WORKSPACE") or "").strip())

    if workspace_arg is not None or has_env_ws:
        ws_dir = get_workspace_dir(workspace_arg)
    elif hook_cwd:
        ws_dir = pathlib.Path(hook_cwd).expanduser().resolve()
    else:
        ws_dir = get_workspace_dir(None)

    if context_dir is None:
        resolved_ctx = (ws_dir / ".context").resolve()
    elif context_dir.is_absolute():
        resolved_ctx = context_dir.resolve()
    elif workspace_arg is not None or has_env_ws:
        resolved_ctx = (ws_dir / context_dir).resolve()
    elif hook_cwd:
        candidate = pathlib.Path(hook_cwd).expanduser() / context_dir
        if candidate.exists() or not context_dir.exists():
            resolved_ctx = candidate.resolve()
        else:
            resolved_ctx = context_dir.resolve()
    else:
        resolved_ctx = context_dir.resolve()

    return ws_dir, resolved_ctx


def check_hook(
    context_dir: pathlib.Path | None = None,
    explicit_skill: str = "",
    workspace_arg: str | None = None,
    runtime: str = "auto",
    hook_payload: dict[str, object] | None = None,
) -> int:
    payload = read_hook_payload() if hook_payload is None else hook_payload
    active_runtime = detect_hook_runtime(payload, mode="hook", explicit_runtime=runtime)
    _, resolved_context_dir = _resolve_hook_workspace_and_context(
        payload,
        context_dir=context_dir,
        workspace_arg=workspace_arg,
    )

    # Antigravity PreInvocation fires before every model call; only gate at turn start (invocationNum == 0).
    if active_runtime == "agy":
        inv_num = payload.get("invocationNum")
        if isinstance(inv_num, int) and inv_num != 0:
            print(json.dumps({}))
            return 0

    known_skills = load_skill_requirements(PLUGIN_ROOT)

    if explicit_skill:
        skills_to_check = [explicit_skill] if explicit_skill in known_skills else []
    else:
        if active_runtime == "agy":
            raw_prompt = payload.get("lastUserInput")
            if not isinstance(raw_prompt, str):
                raw_prompt = payload.get("prompt", "")
        else:
            raw_prompt = payload.get("prompt", "")
        skills_to_check = extract_invoked_skills(raw_prompt if isinstance(raw_prompt, str) else "", known_skills)

    if not skills_to_check:
        if active_runtime == "agy":
            print(json.dumps({}))
        elif active_runtime == "cursor":
            print(json.dumps({"continue": True}))
        else:
            print(json.dumps({"decision": "approve"}))
        return 0

    blocked_skills: list[str] = []
    all_failures: list[str] = []
    for skill in skills_to_check:
        failures, _ = check_missing_context(skill, resolved_context_dir)
        if failures:
            blocked_skills.append(skill)
            all_failures.extend(failures)

    if all_failures:
        block_reason = (
            f"Epistemic Gate Blocked Execution ({', '.join(blocked_skills)}): "
            + "; ".join(all_failures)
            + " Populate the missing .context/ files or run /ingest-context before invoking this skill."
        )
        if active_runtime == "agy":
            print(
                json.dumps(
                    {
                        "injectSteps": [
                            {
                                "errorMessage": {
                                    "userMessage": block_reason,
                                }
                            }
                        ],
                        "terminationBehavior": "terminate",
                    }
                )
            )
        elif active_runtime == "cursor":
            print(
                json.dumps(
                    {
                        "continue": False,
                        "user_message": block_reason,
                    }
                )
            )
        else:
            print(
                json.dumps(
                    {
                        "decision": "block",
                        "reason": block_reason,
                    }
                )
            )
        return 0

    if active_runtime == "agy":
        print(json.dumps({}))
    elif active_runtime == "cursor":
        print(json.dumps({"continue": True}))
    else:
        print(
            json.dumps(
                {
                    "decision": "approve",
                    "reason": f"Context verified for {', '.join(skills_to_check)}",
                }
            )
        )
    return 0


def _infer_artifact_type(artifact_path: pathlib.Path, text: str, requested_type: str = "auto") -> str:
    if requested_type in ("prd", "stories", "generic"):
        return requested_type
    name_low = artifact_path.name.lower()
    parts_low = [p.lower() for p in artifact_path.parts]
    if "stor" in name_low or "stories" in parts_low:
        return "stories"
    if "prd" in name_low or "prds" in parts_low:
        return "prd"
    if re.search(r"\bAs a\b.+\bI want\b", text, re.IGNORECASE | re.DOTALL):
        return "stories"
    if re.search(r"^##+\s+.*Functional Requirements", text, re.MULTILINE | re.IGNORECASE) or re.search(r"\bFR-0?1\b", text):
        return "prd"
    return "generic"


def check_verify_stop(artifact_path: pathlib.Path, artifact_type: str = "auto") -> int:
    if not artifact_path.exists():
        print(json.dumps({"decision": "block", "reason": f"Artifact not found: {artifact_path}"}))
        return 2

    text = artifact_path.read_text(encoding="utf-8")
    if len(text.strip()) < 40:
        print(json.dumps({"decision": "block", "artifact": str(artifact_path), "reason": "Artifact is empty or under 40 characters."}))
        return 2

    violations: list[str] = []
    for pattern, label in FORBIDDEN_ARTIFACT_PATTERNS:
        matches = re.findall(pattern, text, flags=re.IGNORECASE)
        if matches:
            violations.append(f"{label} ({len(matches)}x)")

    detected_type = _infer_artifact_type(artifact_path, text, artifact_type)
    is_lean_tier = bool(re.search(r"(?:tier|mode)\s*[:=]\s*\*?\*?lean\b", text, re.IGNORECASE))

    if detected_type == "stories" and not is_lean_tier:
        missing_gherkin = [
            kw for kw in ("Given", "When", "Then")
            if not re.search(rf"\b{kw}\b", text)
        ]
        if missing_gherkin:
            violations.append(
                f"User Stories artifact missing Gherkin BDD keywords: {', '.join(missing_gherkin)}"
            )

    if detected_type == "prd":
        has_grounding_citation = bool(
            re.search(r"\.context/[a-zA-Z0-9_.-]+\.md", text)
            or re.search(r"\b(?:OUT|OPP|PDR|FR)-\d+\b", text)
        )
        has_problem_section = bool(
            re.search(r"^##+\s+.*(?:Problem|Context|Summary|Objective|Goal)", text, re.MULTILINE | re.IGNORECASE)
        )
        if not has_grounding_citation:
            violations.append(
                "PRD lacks traceability citations (expected at least one .context/*.md reference or OUT-/OPP-/PDR-/FR- ID)"
            )
        if not has_problem_section:
            violations.append("PRD is missing a Problem / Objective section heading")

    if violations:
        print(
            json.dumps(
                {
                    "decision": "block",
                    "artifact": str(artifact_path),
                    "artifact_type": detected_type,
                    "reason": "Verify-on-Stop Guard Vetoed Completion: Artifact failed quality or placeholder checks.",
                    "violations": violations,
                },
                indent=2,
            )
        )
        return 2

    print(
        json.dumps(
            {
                "decision": "allow",
                "artifact": str(artifact_path),
                "artifact_type": detected_type,
                "status": "Artifact verified",
            }
        )
    )
    return 0


def check_post_turn(
    context_dir: pathlib.Path | None = None,
    artifact_path: pathlib.Path | None = None,
    artifact_type: str = "auto",
    recent_seconds: int = 30,
    workspace_dir: pathlib.Path | None = None,
    runtime: str = "cli",
    workspace_arg: str | None = None,
    hook_payload: dict[str, object] | None = None,
) -> int:
    """Post-turn / Stop lifecycle guard checking populated context ceilings and recent deliverables."""
    if hook_payload is not None:
        payload = hook_payload
    elif runtime != "cli":
        payload = read_hook_payload()
    else:
        payload = {}

    active_runtime = detect_hook_runtime(payload, mode="post-turn", explicit_runtime=runtime)

    # Guard against infinite Stop/continuation loops and aborted/canceled turns
    if active_runtime == "claude" and bool(payload.get("stop_hook_active")):
        print(json.dumps({}))
        return 0
    if active_runtime == "agy":
        term_reason = payload.get("terminationReason")
        if bool(payload.get("continuationActive")) or (
            isinstance(term_reason, str) and term_reason and term_reason != "NO_TOOL_CALL"
        ):
            print(json.dumps({"decision": "allow"}))
            return 0
    if active_runtime == "cursor":
        loop_count = payload.get("loop_count", 0)
        status = payload.get("status")
        if (isinstance(loop_count, int) and loop_count >= 1) or (
            isinstance(status, str) and status and status != "completed"
        ):
            print(json.dumps({}))
            return 0

    if active_runtime != "cli":
        ws_dir, resolved_context_dir = _resolve_hook_workspace_and_context(
            payload,
            context_dir=context_dir,
            workspace_arg=workspace_arg,
        )
        workspace_root = ws_dir
    else:
        if context_dir is None:
            ws_dir = workspace_dir.resolve() if workspace_dir is not None else get_workspace_dir(workspace_arg)
            resolved_context_dir = (ws_dir / ".context").resolve()
        else:
            if not context_dir.is_absolute() and workspace_dir is not None:
                resolved_context_dir = (workspace_dir.resolve() / context_dir).resolve()
            else:
                resolved_context_dir = context_dir.resolve()
            ws_dir = workspace_dir.resolve() if workspace_dir is not None else resolved_context_dir.parent
        workspace_root = ws_dir

    max_lines, max_tokens, chars_per_token = _read_compaction_limits(resolved_context_dir)
    warnings: list[str] = []
    if resolved_context_dir.is_dir():
        for ctx_file in sorted(resolved_context_dir.glob("*.md")):
            try:
                raw = ctx_file.read_text(encoding="utf-8")
            except Exception:
                continue
            if re.search(r"CONTEXT_STATUS:\s*UNINITIALIZED", raw, re.IGNORECASE):
                continue
            _, _, warn = inspect_context_file(
                ctx_file,
                min_chars=0,
                max_lines=max_lines,
                max_tokens=max_tokens,
                chars_per_token=chars_per_token,
                strict_ceiling=False,
            )
            if warn:
                warnings.append(warn)

    if artifact_path is not None:
        return check_verify_stop(artifact_path, artifact_type=artifact_type)

    docs_dir = workspace_root / "docs"
    checked_artifacts: list[str] = []
    violations: list[str] = []
    now = time.time()

    if docs_dir.is_dir():
        for md_file in sorted(docs_dir.rglob("*.md")):
            try:
                st = md_file.stat()
            except Exception:
                continue
            if recent_seconds > 0 and (now - st.st_mtime) > recent_seconds:
                continue
            checked_artifacts.append(str(md_file.relative_to(workspace_root)))
            text = md_file.read_text(encoding="utf-8")
            for pattern, label in FORBIDDEN_ARTIFACT_PATTERNS:
                matches = re.findall(pattern, text, flags=re.IGNORECASE)
                if matches:
                    violations.append(f"{md_file.relative_to(workspace_root)}: {label} ({len(matches)}x)")

    if active_runtime == "claude":
        if violations:
            claude_block: dict[str, object] = {
                "decision": "block",
                "reason": (
                    "Post-Turn Guard Vetoed: Recently modified deliverable contains unresolved placeholders: "
                    + "; ".join(violations)
                    + ". Resolve all placeholders before finishing."
                ),
            }
            if warnings:
                claude_block["systemMessage"] = "Context ceiling warning: " + " ".join(warnings)
            print(json.dumps(claude_block))
            return 0
        claude_pass: dict[str, object] = {}
        if warnings:
            claude_pass["systemMessage"] = "Context ceiling warning: " + " ".join(warnings)
        print(json.dumps(claude_pass))
        return 0

    if active_runtime == "agy":
        if violations:
            print(
                json.dumps(
                    {
                        "decision": "continue",
                        "reason": (
                            "Post-Turn Guard Vetoed: Recently modified deliverable contains unresolved placeholders: "
                            + "; ".join(violations)
                            + ". Resolve all placeholders before finishing."
                        ),
                    }
                )
            )
            return 0
        print(json.dumps({"decision": "allow"}))
        return 0

    if active_runtime == "cursor":
        if violations:
            print(
                json.dumps(
                    {
                        "followup_message": (
                            "Post-Turn Guard Vetoed: Recently modified deliverable contains unresolved placeholders: "
                            + "; ".join(violations)
                            + ". Please resolve all placeholders before finishing."
                        )
                    }
                )
            )
            return 0
        print(json.dumps({}))
        return 0

    if violations:
        cli_block: dict[str, object] = {
            "decision": "block",
            "mode": "post-turn",
            "checked_artifacts": checked_artifacts,
            "reason": "Post-Turn Guard Vetoed: Recently modified deliverable contains unresolved placeholders.",
            "violations": violations,
        }
        if warnings:
            cli_block["warnings"] = warnings
        print(json.dumps(cli_block, indent=2))
        return 2

    out: dict[str, object] = {
        "decision": "allow",
        "mode": "post-turn",
        "checked_artifacts": checked_artifacts,
        "status": "Post-turn checks passed",
    }
    if warnings:
        out["warnings"] = warnings
    print(json.dumps(out))
    return 0


def check_repo_integrity(repo_root: pathlib.Path) -> int:
    """Deterministic CI check for export parity, hardcoded local paths, broken links, and stale skills."""
    root = repo_root.resolve()
    export_drift: list[str] = []
    hardcoded_paths: list[str] = []
    broken_links: list[str] = []
    stale_refs: list[str] = []
    inbox_governance: list[str] = []

    # 1. Canonical skills vs compiled targets
    canonical_skills = {sf.parent.name: sf for sf in sorted((root / "skills").glob("*/SKILL.md"))}
    for sid, sf in canonical_skills.items():
        src_txt = sf.read_text(encoding="utf-8")
        agy_f = root / ".agents" / "skills" / sid / "SKILL.md"
        if not agy_f.is_file():
            export_drift.append(f"Missing AGY export: .agents/skills/{sid}/SKILL.md")
        elif agy_f.read_text(encoding="utf-8") != src_txt:
            export_drift.append(f"Content drift: skills/{sid}/SKILL.md != .agents/skills/{sid}/SKILL.md")

        if not (root / ".claude" / "commands" / f"{sid}.md").is_file():
            export_drift.append(f"Missing Claude command export: .claude/commands/{sid}.md")
        if not (root / ".cursor" / "rules" / f"{sid}.mdc").is_file():
            export_drift.append(f"Missing Cursor rule export: .cursor/rules/{sid}.mdc")

    # Sub-agents parity
    canonical_agents = {af.stem: af for af in sorted((root / "agents").glob("*.md"))}
    expected_cursor_stems = set(canonical_skills.keys()) | {f"agent-{aid}" for aid in canonical_agents}

    # Check stale extra compiled files
    if (root / ".agents" / "skills").is_dir():
        for d in sorted((root / ".agents" / "skills").iterdir()):
            if d.is_dir() and d.name not in canonical_skills and d.name != "project-harness":
                export_drift.append(f"Stale AGY skill directory: .agents/skills/{d.name}")
    if (root / ".claude" / "commands").is_dir():
        for f in sorted((root / ".claude" / "commands").glob("*.md")):
            if f.stem not in canonical_skills:
                export_drift.append(f"Stale Claude command file: .claude/commands/{f.name}")
    if (root / ".cursor" / "rules").is_dir():
        for f in sorted((root / ".cursor" / "rules").glob("*.mdc")):
            if f.stem not in expected_cursor_stems:
                export_drift.append(f"Stale Cursor rule file: .cursor/rules/{f.name}")

    for aid in canonical_agents:
        for td in (".agents/agents", ".claude/agents", ".gemini/agents"):
            tf = root / td / f"{aid}.md"
            if not tf.is_file():
                export_drift.append(f"Missing sub-agent export: {td}/{aid}.md")
        cursor_agent_rule = root / ".cursor" / "rules" / f"agent-{aid}.mdc"
        if not cursor_agent_rule.is_file():
            export_drift.append(f"Missing Cursor sub-agent rule: .cursor/rules/agent-{aid}.mdc")

    for td in (".agents/agents", ".claude/agents", ".gemini/agents"):
        tdir = root / td
        if tdir.is_dir():
            for f in sorted(tdir.glob("*.md")):
                if f.stem not in canonical_agents:
                    export_drift.append(f"Stale sub-agent export: {td}/{f.name}")

    manifest_path = root / "dist" / "harness-manifest.json"
    if not manifest_path.is_file():
        export_drift.append("Missing dist/harness-manifest.json")
    else:
        try:
            m_data = json.loads(manifest_path.read_text(encoding="utf-8"))
            m_skills = {s.get("id") for s in m_data.get("skills", [])}
            if m_skills != set(canonical_skills.keys()):
                export_drift.append(
                    f"Manifest skill set mismatch: diff={sorted(m_skills ^ set(canonical_skills.keys()))}"
                )
            m_agents = {a.get("name") for a in m_data.get("agents", [])}
            if m_agents != set(canonical_agents.keys()):
                export_drift.append(
                    f"Manifest agent set mismatch: diff={sorted(m_agents ^ set(canonical_agents.keys()))}"
                )
        except Exception as exc:
            export_drift.append(f"Invalid JSON in dist/harness-manifest.json: {exc}")

    # 2. Scan harness files for hardcoded user machine paths & stale sync-* skill names
    scan_roots = [
        root / "skills",
        root / "frameworks",
        root / "agents",
        root / "scripts",
        root / "templates",
        root / "ui" / "views",
        root / ".context",
        root / "examples",
        root / ".agents",
        root / ".claude",
        root / ".cursor",
        root / ".gemini",
        root / ".vibe",
        root / "dist",
        root / "README.md",
        root / "AI_SDLC.md",
        root / "BACKLOG.md",
        root / "CONTRIBUTING.md",
        root / "AGENTS.md",
        root / "CLAUDE.md",
        root / ".cursorrules",
    ]
    self_path = pathlib.Path(__file__).resolve()
    files_to_scan: list[pathlib.Path] = []
    for sr in scan_roots:
        if sr.is_file():
            files_to_scan.append(sr)
        elif sr.is_dir():
            files_to_scan.extend(p for p in sorted(sr.rglob("*")) if p.is_file())

    local_path_re = re.compile(r"(?:/home/[a-zA-Z0-9_.-]+/|file:///Users/[a-zA-Z0-9_.-]+/)")
    stale_re = re.compile(r"\b(?:" + "|".join(re.escape(s) for s in DEPRECATED_SYNC_SKILLS) + r")\b")

    for fp in files_to_scan:
        if fp.resolve() == self_path:
            continue
        try:
            txt = fp.read_text(encoding="utf-8")
        except Exception:
            continue
        rel_str = str(fp.relative_to(root))
        for idx, line in enumerate(txt.splitlines(), 1):
            if local_path_re.search(line):
                hardcoded_paths.append(f"{rel_str}:{idx}")
            if stale_re.search(line):
                stale_refs.append(f"{rel_str}:{idx}")

    # 3. Check Markdown links outside fenced code blocks
    md_targets = [
        root / "README.md",
        root / "AI_SDLC.md",
        root / "BACKLOG.md",
        root / "CONTRIBUTING.md",
        *sorted((root / "skills").glob("*/SKILL.md")),
        *sorted((root / "frameworks").glob("**/*.md")),
        *sorted((root / ".context").glob("*.md")),
        *sorted((root / "examples").glob("**/*.md")),
    ]
    for mf in md_targets:
        if not mf.is_file():
            continue
        txt = mf.read_text(encoding="utf-8")
        no_code = re.sub(r"```.*?```", "", txt, flags=re.DOTALL)
        rel_mf = str(mf.relative_to(root))
        for m in re.finditer(r"\[([^\]]+)\]\(([^)]+)\)", no_code):
            url = m.group(2).strip()
            if url.startswith(("http://", "https://", "mailto:", "#")):
                continue
            if url.startswith("file://"):
                target_p = pathlib.Path(url[len("file://"):].split("#")[0])
            else:
                clean_u = url.split("#")[0].strip()
                if not clean_u:
                    continue
                target_p = (mf.parent / clean_u).resolve()
            if not target_p.exists():
                broken_links.append(f"{rel_mf} -> {url}")

    # 4. Check .inbox/ governance & collision-safe naming across skills, agents, README & initializer
    direct_write_re = re.compile(
        r"\b(?:write|writes|overwrite|update|append|log|record|archive|save)\b"
        r"[^\n]*\.context/(?:product|strategy-and-constraints|decisions)\.md",
        re.IGNORECASE,
    )
    safe_guard_re = re.compile(
        r"(?:\.inbox|manage-inbox\.py|\bnever\b|\bdo not\b|\bdon't\b|\bstag(?:e|ed|ing)\b|\bpatch(?:es)?\b)",
        re.IGNORECASE,
    )
    legacy_inbox_re = re.compile(r"\.inbox/YYYYMMDD-HHMM-(?!SS)")

    gov_targets = [
        *sorted((root / "skills").glob("*/SKILL.md")),
        *sorted((root / "agents").glob("*.md")),
        root / ".context" / ".inbox" / "README.md",
        root / "scripts" / "init-workspace.py",
    ]
    for gf in gov_targets:
        if not gf.is_file():
            continue
        rel_gf = str(gf.relative_to(root))
        lines = gf.read_text(encoding="utf-8").splitlines()
        check_direct = gf.parent.parent.name == "skills" and gf.parent.name != "compact-context"
        check_direct = check_direct or gf.parent.name == "agents"
        for idx, line in enumerate(lines, 1):
            if check_direct and direct_write_re.search(line) and not safe_guard_re.search(line):
                inbox_governance.append(f"{rel_gf}:{idx} (direct write to protected file)")
            if legacy_inbox_re.search(line):
                inbox_governance.append(f"{rel_gf}:{idx} (legacy YYYYMMDD-HHMM- inbox pattern)")

    total_violations = len(export_drift) + len(hardcoded_paths) + len(broken_links) + len(stale_refs) + len(inbox_governance)
    report = {
        "decision": "allow" if total_violations == 0 else "block",
        "total_violations": total_violations,
        "counts": {
            "export_parity": len(export_drift),
            "hardcoded_paths": len(hardcoded_paths),
            "broken_links": len(broken_links),
            "stale_skill_refs": len(stale_refs),
            "inbox_governance": len(inbox_governance),
        },
        "samples": {
            "export_parity": export_drift[:15],
            "hardcoded_paths": hardcoded_paths[:15],
            "broken_links": broken_links[:15],
            "stale_skill_refs": stale_refs[:15],
            "inbox_governance": inbox_governance[:15],
        },
    }
    print(json.dumps(report, indent=2))
    return 0 if total_violations == 0 else 2


def _resolve_in_workspace(raw_path: str, workspace_dir: pathlib.Path) -> pathlib.Path:
    p = pathlib.Path(raw_path).expanduser()
    if p.is_absolute():
        return p.resolve()
    return (workspace_dir / p).resolve()


def main() -> int:
    parser = argparse.ArgumentParser(description="AI PM Sidekick Mechanical Context, Stop & Repo Gate")
    parser.add_argument("--mode", choices=["pre-skill", "verify-stop", "hook", "check-repo", "post-turn"], required=True)
    parser.add_argument("--skill", type=str, default="", help="Skill name for pre-skill or hook check")
    add_workspace_arg(parser)
    parser.add_argument("--context-dir", type=str, default=None, help="Path to .context directory (default: <workspace>/.context)")
    parser.add_argument("--artifact", type=str, default="", help="Artifact file path for verify-stop or post-turn check")
    parser.add_argument("--artifact-type", choices=["auto", "prd", "stories", "generic"], default="auto",
                        help="Artifact type override for verify-stop check")
    parser.add_argument("--repo-root", type=str, default=None, help="Repository root for check-repo mode (defaults to PLUGIN_ROOT)")
    parser.add_argument("--recent-seconds", type=int, default=30,
                        help="Time window (seconds) for scanning recent docs/**/*.md artifacts in post-turn mode")
    parser.add_argument("--runtime", choices=["auto", "cli", "claude", "agy", "cursor"], default="auto",
                        help="Hook output runtime schema for hook/post-turn modes (default: auto)")
    parser.add_argument("--strict-ceiling", action="store_true",
                        help="Block pre-skill when context files exceed 300-line / token soft ceilings")
    args = parser.parse_args()

    if args.mode == "check-repo":
        if args.workspace is not None:
            target_repo = get_workspace_dir(args.workspace)
        elif args.repo_root is not None:
            target_repo = pathlib.Path(args.repo_root).expanduser().resolve()
        else:
            target_repo = PLUGIN_ROOT
        return check_repo_integrity(target_repo)

    workspace_dir = get_workspace_dir(args.workspace)
    context_dir = (
        (workspace_dir / ".context").resolve()
        if args.context_dir is None
        else _resolve_in_workspace(args.context_dir, workspace_dir)
    )

    if args.mode == "pre-skill":
        if not args.skill:
            print("ERROR: --skill is required when --mode=pre-skill", file=sys.stderr)
            return 1
        return check_pre_skill(args.skill, context_dir, strict_ceiling=args.strict_ceiling)

    if args.mode == "verify-stop":
        if not args.artifact:
            print("ERROR: --artifact is required when --mode=verify-stop", file=sys.stderr)
            return 1
        return check_verify_stop(_resolve_in_workspace(args.artifact, workspace_dir), artifact_type=args.artifact_type)

    if args.mode == "hook":
        raw_ctx = pathlib.Path(args.context_dir).expanduser() if args.context_dir is not None else None
        return check_hook(raw_ctx, args.skill, workspace_arg=args.workspace, runtime=args.runtime)

    if args.mode == "post-turn":
        art = _resolve_in_workspace(args.artifact, workspace_dir) if args.artifact else None
        raw_ctx = pathlib.Path(args.context_dir).expanduser() if args.context_dir is not None else None
        return check_post_turn(
            raw_ctx,
            artifact_path=art,
            artifact_type=args.artifact_type,
            recent_seconds=args.recent_seconds,
            workspace_dir=workspace_dir,
            runtime=args.runtime,
            workspace_arg=args.workspace,
        )

    return 0


if __name__ == "__main__":
    sys.exit(main())
