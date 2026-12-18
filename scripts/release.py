#!/usr/bin/env python3
"""
AI PM Sidekick — Automated SemVer Release Planner & Rolling Release PR Helper

Stdlib-only release utility supporting the Rolling Release PR workflow (Model 2):
  - plan                 Analyze commits since the latest v*.*.* tag and compute next SemVer + notes
  - apply                Bump VERSION, update CHANGELOG.md, re-export manifests, and validate
  - notes                Extract release notes for a given version from CHANGELOG.md
  - check-release-commit Determine whether HEAD has an untagged VERSION (i.e. merged Release PR)
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from _paths import SEMVER_RE, get_plugin_root, get_plugin_version

CONVENTIONAL_RE = re.compile(
    r"^(?P<type>[a-zA-Z]+)(?:\((?P<scope>[^)]+)\))?(?P<breaking>!)?:\s+(?P<desc>.+)$"
)
BREAKING_BODY_RE = re.compile(r"^BREAKING[ -]CHANGE:\s*(.+)$", re.MULTILINE)
RELEASE_SUBJECT_RE = re.compile(r"^chore\(release\):\s*", re.IGNORECASE)

BUMP_ORDER = {"none": 0, "patch": 1, "minor": 2, "major": 3}

MINOR_TYPES = {"feat"}
PATCH_TYPES = {"fix", "perf", "refactor", "revert"}
NO_BUMP_TYPES = {"docs", "chore", "ci", "test", "style", "build"}

PLUGIN_RUNTIME_PREFIXES = (
    "skills/",
    "frameworks/",
    "agents/",
    "templates/",
    ".claude/",
    ".claude-plugin/",
    ".antigravity-plugin/",
    ".cursor-plugin/",
    "ui/",
    "scripts/",
)
PLUGIN_RUNTIME_FILES = {"mcp.json", "mcp_config.json", "hooks.json", "plugin.json"}
IGNORED_RUNTIME_FILES = {"scripts/release.py"}

CHANGELOG_HEADER = (
    "# Changelog\n\n"
    "All notable changes to **AI PM Sidekick** are documented in this file.\n\n"
    "This project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html) "
    "and is maintained via automated Rolling Release PRs.\n"
)


def parse_semver(version: str) -> tuple[int, int, int]:
    """Parse a strict MAJOR.MINOR.PATCH string into an integer tuple."""
    clean = version.strip().lstrip("v")
    match = SEMVER_RE.fullmatch(clean)
    if not match:
        raise ValueError(f"Invalid SemVer string: {version!r} (expected MAJOR.MINOR.PATCH)")
    return int(match.group(1)), int(match.group(2)), int(match.group(3))


def bump_semver(version: str, bump: str) -> str:
    """Apply a SemVer bump ('none', 'patch', 'minor', 'major') to version."""
    major, minor, patch = parse_semver(version)
    if bump == "none":
        return f"{major}.{minor}.{patch}"
    if bump == "patch":
        return f"{major}.{minor}.{patch + 1}"
    if bump == "minor":
        return f"{major}.{minor + 1}.0"
    if bump == "major":
        return f"{major + 1}.0.0"
    raise ValueError(f"Unsupported bump level: {bump!r}")


def _run_git(args: list[str], repo_root: Path, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        check=check,
    )


def tag_exists(tag: str, repo_root: Path) -> bool:
    res = _run_git(["rev-parse", "-q", "--verify", f"refs/tags/{tag}"], repo_root, check=False)
    return res.returncode == 0


def find_latest_semver_tag(repo_root: Path) -> str | None:
    """Return the highest reachable vMAJOR.MINOR.PATCH tag, or None if none exist."""
    res = _run_git(["tag", "--list", "v*.*.*", "--merged", "HEAD"], repo_root, check=False)
    if res.returncode != 0:
        return None
    semver_tags: list[tuple[tuple[int, int, int], str]] = []
    for line in res.stdout.splitlines():
        tag = line.strip()
        if not tag.startswith("v"):
            continue
        candidate = tag[1:]
        if SEMVER_RE.fullmatch(candidate):
            semver_tags.append((parse_semver(candidate), tag))
    if not semver_tags:
        return None
    semver_tags.sort(key=lambda item: item[0], reverse=True)
    return semver_tags[0][1]


def _commit_touched_plugin_runtime(sha: str, repo_root: Path) -> bool:
    res = _run_git(["diff-tree", "--no-commit-id", "--name-only", "-r", sha], repo_root, check=False)
    if res.returncode != 0:
        return False
    for raw_path in res.stdout.splitlines():
        rel = raw_path.strip()
        if not rel or rel in IGNORED_RUNTIME_FILES:
            continue
        if rel in PLUGIN_RUNTIME_FILES or any(rel.startswith(prefix) for prefix in PLUGIN_RUNTIME_PREFIXES):
            return True
    return False


def collect_commits(repo_root: Path, since_tag: str | None) -> list[dict[str, str]]:
    """Collect non-merge commits since since_tag (or full history if None)."""
    rev_range = f"{since_tag}..HEAD" if since_tag else "HEAD"
    res = _run_git(
        ["log", rev_range, "--no-merges", "--format=%H%x1f%h%x1f%s%x1f%b%x1e"],
        repo_root,
        check=False,
    )
    if res.returncode != 0:
        return []
    commits: list[dict[str, str]] = []
    for record in res.stdout.split("\x1e"):
        record = record.strip()
        if not record:
            continue
        parts = record.split("\x1f")
        if len(parts) < 3:
            continue
        sha = parts[0].strip()
        short_sha = parts[1].strip()
        subject = parts[2].strip()
        body = parts[3].strip() if len(parts) > 3 else ""
        if not sha or not subject:
            continue
        commits.append({
            "sha": sha,
            "short_sha": short_sha,
            "subject": subject,
            "body": body,
        })
    return commits


def classify_commit(
    subject: str,
    body: str = "",
    touched_plugin_runtime: bool = False,
) -> dict[str, object]:
    """Classify a single commit into SemVer bump impact and changelog category."""
    if RELEASE_SUBJECT_RE.match(subject):
        return {
            "bump": "none",
            "category": "ignored",
            "scope": "",
            "description": subject,
            "breaking": False,
            "breaking_note": "",
        }

    breaking_match = BREAKING_BODY_RE.search(body or "")
    breaking_note = breaking_match.group(1).strip() if breaking_match else ""

    match = CONVENTIONAL_RE.match(subject)
    if match:
        ctype = match.group("type").lower()
        scope = (match.group("scope") or "").strip()
        desc = match.group("desc").strip()
        is_breaking = bool(match.group("breaking")) or bool(breaking_match)

        if is_breaking:
            bump = "major"
        elif ctype in MINOR_TYPES:
            bump = "minor"
        elif ctype in PATCH_TYPES:
            bump = "patch"
        elif ctype in NO_BUMP_TYPES:
            bump = "none"
        else:
            bump = "patch" if touched_plugin_runtime else "none"

        if is_breaking:
            category = "breaking"
        elif ctype in MINOR_TYPES:
            category = "feat"
        elif ctype in PATCH_TYPES:
            category = "fix"
        else:
            category = "other"

        return {
            "bump": bump,
            "category": category,
            "scope": scope,
            "description": desc,
            "breaking": is_breaking,
            "breaking_note": breaking_note,
        }

    if touched_plugin_runtime:
        return {
            "bump": "patch",
            "category": "other_shipped",
            "scope": "",
            "description": subject,
            "breaking": False,
            "breaking_note": "",
        }

    return {
        "bump": "none",
        "category": "other",
        "scope": "",
        "description": subject,
        "breaking": False,
        "breaking_note": "",
    }


def _format_bullet(entry: dict[str, object]) -> str:
    scope = str(entry.get("scope") or "").strip()
    desc = str(entry.get("description") or "").strip()
    short_sha = str(entry.get("short_sha") or "").strip()
    prefix = f"**{scope}:** " if scope else ""
    suffix = f" (`{short_sha}`)" if short_sha else ""
    return f"- {prefix}{desc}{suffix}"


def build_release_notes(classified_commits: list[dict[str, object]]) -> str:
    """Format classified commits into grouped Markdown release notes."""
    breaking: list[str] = []
    feats: list[str] = []
    fixes: list[str] = []
    other_shipped: list[str] = []

    for item in classified_commits:
        cat = item["category"]
        bullet = _format_bullet(item)
        if cat == "breaking":
            note = str(item.get("breaking_note") or "").strip()
            breaking.append(f"{bullet} — {note}" if note else bullet)
        elif cat == "feat":
            feats.append(bullet)
        elif cat == "fix":
            fixes.append(bullet)
        elif cat == "other_shipped":
            other_shipped.append(bullet)

    sections: list[str] = []
    if breaking:
        sections.append("### Breaking Changes\n" + "\n".join(breaking))
    if feats:
        sections.append("### Features\n" + "\n".join(feats))
    if fixes:
        sections.append("### Bug Fixes & Improvements\n" + "\n".join(fixes))
    if other_shipped:
        sections.append("### Other Plugin Updates\n" + "\n".join(other_shipped))

    if not sections:
        return "### Maintenance\n- Version bump and manifest synchronization."
    return "\n\n".join(sections)


def plan_release(
    repo_root: Path,
    since_tag: str | None = None,
    bump_override: str = "auto",
    explicit_version: str | None = None,
) -> dict[str, object]:
    """Compute the next release version, bump level, and formatted notes."""
    current_version = get_plugin_version(repo_root)
    base_tag = since_tag if since_tag is not None else find_latest_semver_tag(repo_root)

    commits = collect_commits(repo_root, base_tag)
    classified: list[dict[str, object]] = []
    computed_bump = "none"

    for c in commits:
        # Only inspect git diff-tree when a commit has no conventional prefix
        needs_path_check = (
            not RELEASE_SUBJECT_RE.match(c["subject"])
            and CONVENTIONAL_RE.match(c["subject"]) is None
        )
        touched_runtime = _commit_touched_plugin_runtime(c["sha"], repo_root) if needs_path_check else False
        info = classify_commit(c["subject"], c["body"], touched_plugin_runtime=touched_runtime)
        info["sha"] = c["sha"]
        info["short_sha"] = c["short_sha"]
        classified.append(info)
        if BUMP_ORDER[str(info["bump"])] > BUMP_ORDER[computed_bump]:
            computed_bump = str(info["bump"])

    if explicit_version:
        next_version = ".".join(str(x) for x in parse_semver(explicit_version))
        final_bump = "explicit"
        should_release = next_version != current_version
    elif bump_override != "auto":
        final_bump = bump_override
        next_version = bump_semver(current_version, bump_override)
        should_release = next_version != current_version
    else:
        final_bump = computed_bump
        next_version = bump_semver(current_version, computed_bump)
        should_release = computed_bump != "none"

    notes = build_release_notes(classified)
    pr_title = f"chore(release): v{next_version}"
    pr_body = (
        f"## Release `v{next_version}`\n\n"
        f"This rolling Release PR prepares **`v{next_version}`** (from `v{current_version}`) "
        f"and synchronizes all multi-provider plugin manifests (`Claude Code`, `Antigravity`, `Cursor`, `agent-plugins.org`), "
        f"`dist/harness-manifest.json`, and the PM Command Center UI badge.\n\n"
        f"{notes}\n\n"
        f"---\n"
        f"### What happens when you merge this PR?\n"
        f"1. The Release workflow detects untagged `VERSION` (`{next_version}`) on `main`.\n"
        f"2. It automatically pushes git tag `v{next_version}` and publishes a GitHub Release.\n"
        f"3. Claude Code / Claude UI users with auto-update enabled (or clicking **Update** in `/plugin`) receive `v{next_version}` cleanly without cache conflicts.\n"
    )

    return {
        "current_version": current_version,
        "base_tag": base_tag,
        "bump": final_bump,
        "next_version": next_version,
        "should_release": should_release,
        "commit_count": len(commits),
        "notes": notes,
        "pr_title": pr_title,
        "pr_body": pr_body,
    }


def update_changelog(changelog_path: Path, version: str, notes: str, release_date: str | None = None) -> None:
    """Insert or replace the section for version at the top of CHANGELOG.md."""
    date_str = release_date or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    new_section = f"## [v{version}] - {date_str}\n\n{notes.strip()}\n"

    if changelog_path.is_file():
        existing = changelog_path.read_text(encoding="utf-8")
    else:
        existing = CHANGELOG_HEADER + "\n"

    # Replace an existing section for the same version if present (idempotent rolling PR updates)
    same_ver_re = re.compile(
        rf"^## \[v{re.escape(version)}\][^\n]*\n.*?(?=^## \[|\Z)",
        re.MULTILINE | re.DOTALL,
    )
    if same_ver_re.search(existing):
        updated = same_ver_re.sub(new_section + "\n", existing, count=1)
        changelog_path.write_text(updated.rstrip() + "\n", encoding="utf-8")
        return

    first_heading = re.search(r"^## \[", existing, re.MULTILINE)
    if first_heading:
        idx = first_heading.start()
        prefix = existing[:idx].rstrip()
        suffix = existing[idx:].lstrip()
        updated = f"{prefix}\n\n{new_section}\n{suffix}"
    else:
        updated = f"{existing.rstrip()}\n\n{new_section}"

    changelog_path.write_text(updated.rstrip() + "\n", encoding="utf-8")


def extract_changelog_notes(changelog_path: Path, version: str) -> str | None:
    """Extract the Markdown body for a specific version from CHANGELOG.md."""
    if not changelog_path.is_file():
        return None
    content = changelog_path.read_text(encoding="utf-8")
    pattern = re.compile(
        rf"^## \[v{re.escape(version)}\][^\n]*\n(?P<body>.*?)(?=^## \[|\Z)",
        re.MULTILINE | re.DOTALL,
    )
    match = pattern.search(content)
    if not match:
        return None
    body = match.group("body").strip()
    return body or None


def check_release_commit(repo_root: Path) -> dict[str, object]:
    """Check whether current VERSION lacks a corresponding vMAJOR.MINOR.PATCH git tag."""
    version = get_plugin_version(repo_root)
    tag = f"v{version}"
    exists = tag_exists(tag, repo_root)
    return {
        "needs_tag": not exists,
        "version": version,
        "tag": tag,
    }


def apply_release(
    repo_root: Path,
    bump_override: str = "auto",
    explicit_version: str | None = None,
    since_tag: str | None = None,
    skip_export: bool = False,
    skip_validate: bool = False,
) -> dict[str, object]:
    """Write bumped VERSION, update CHANGELOG.md, re-export manifests, and validate."""
    plan = plan_release(
        repo_root=repo_root,
        since_tag=since_tag,
        bump_override=bump_override,
        explicit_version=explicit_version,
    )
    if not plan["should_release"]:
        return plan

    next_version = str(plan["next_version"])
    (repo_root / "VERSION").write_text(f"{next_version}\n", encoding="utf-8")
    update_changelog(repo_root / "CHANGELOG.md", next_version, str(plan["notes"]))

    exporter = repo_root / "scripts" / "export-skills.py"
    if not skip_export:
        subprocess.run([sys.executable, str(exporter)], cwd=str(repo_root), check=True)
    if not skip_validate:
        subprocess.run([sys.executable, str(exporter), "--validate"], cwd=str(repo_root), check=True)

    return plan


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="AI PM Sidekick release planner and Rolling Release PR helper."
    )
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=None,
        help="Repository root directory (defaults to plugin root).",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    p_plan = subparsers.add_parser("plan", help="Calculate next version and release notes.")
    p_plan.add_argument("--since-tag", default=None, help="Override base git tag.")
    p_plan.add_argument(
        "--bump",
        choices=("auto", "patch", "minor", "major"),
        default="auto",
        help="Override SemVer bump level.",
    )
    p_plan.add_argument("--version", default=None, help="Explicit target MAJOR.MINOR.PATCH version.")
    p_plan.add_argument("--format", choices=("text", "json"), default="text")

    p_apply = subparsers.add_parser(
        "apply",
        help="Bump VERSION, update CHANGELOG.md, re-export manifests, and validate.",
    )
    p_apply.add_argument("--since-tag", default=None, help="Override base git tag.")
    p_apply.add_argument(
        "--bump",
        choices=("auto", "patch", "minor", "major"),
        default="auto",
        help="Override SemVer bump level.",
    )
    p_apply.add_argument("--version", default=None, help="Explicit target MAJOR.MINOR.PATCH version.")
    p_apply.add_argument("--skip-export", action="store_true", help="Skip running scripts/export-skills.py.")
    p_apply.add_argument("--skip-validate", action="store_true", help="Skip running export-skills.py --validate.")
    p_apply.add_argument("--format", choices=("text", "json"), default="text")

    p_notes = subparsers.add_parser("notes", help="Print release notes for a specific version.")
    p_notes.add_argument("--version", default=None, help="Version (defaults to VERSION file).")

    p_check = subparsers.add_parser(
        "check-release-commit",
        help="Check whether HEAD's VERSION needs a new git tag and GitHub Release.",
    )
    p_check.add_argument("--format", choices=("text", "json"), default="json")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    repo_root = args.repo_root.resolve() if args.repo_root else get_plugin_root()

    if args.command == "plan":
        plan = plan_release(
            repo_root=repo_root,
            since_tag=args.since_tag,
            bump_override=args.bump,
            explicit_version=args.version,
        )
        if args.format == "json":
            print(json.dumps(plan, indent=2))
        else:
            print(f"Current version : {plan['current_version']}")
            print(f"Base tag        : {plan['base_tag'] or '(none)'}")
            print(f"Bump level      : {plan['bump']}")
            print(f"Next version    : {plan['next_version']}")
            print(f"Should release  : {plan['should_release']}")
            print(f"\n{plan['notes']}")
        return 0

    if args.command == "apply":
        plan = apply_release(
            repo_root=repo_root,
            bump_override=args.bump,
            explicit_version=args.version,
            since_tag=args.since_tag,
            skip_export=args.skip_export,
            skip_validate=args.skip_validate,
        )
        if args.format == "json":
            print(json.dumps(plan, indent=2))
        elif plan["should_release"]:
            print(f"✅ Applied release bump: v{plan['current_version']} -> v{plan['next_version']}")
        else:
            print(f"ℹ️  No release bump needed (current version: v{plan['current_version']}).")
        return 0

    if args.command == "notes":
        ver = args.version.lstrip("v") if args.version else get_plugin_version(repo_root)
        notes = extract_changelog_notes(repo_root / "CHANGELOG.md", ver)
        if notes:
            print(notes)
        else:
            print(f"Release v{ver}")
        return 0

    if args.command == "check-release-commit":
        status = check_release_commit(repo_root)
        if args.format == "json":
            print(json.dumps(status, indent=2))
        else:
            print(f"version={status['version']} tag={status['tag']} needs_tag={status['needs_tag']}")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
