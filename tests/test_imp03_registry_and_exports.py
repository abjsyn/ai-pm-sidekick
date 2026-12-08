#!/usr/bin/env python3
"""
Regression test suite for IMP-03:
  - Single metadata source of truth in skills/*/SKILL.md (no SKILL_CONFIG or category_map) (H6, M3)
  - Nested YAML frontmatter parsing (requires.context_files & requires.mcp_servers_any_of) (M3)
  - Cursor progressive disclosure (globs list + alwaysApply: false; zero globs: "*") (H1)
  - Runtime-native sub-agent compilation (.claude, .agents, .gemini, .cursor/rules/agent-*.mdc) (H2)
  - .vibe/hooks.toml using --mode post-turn + post-turn gate behavior (H6)
  - Self-contained Tier 1 web prompt bundle without dead local paths and with all 6 context slots (H5)
  - Zero hardcoded /home/marcin paths, zero stale sync-* refs, and check-repo passing (H7, H8, M4)
"""

import importlib.util
import io
import json
import pathlib
import tempfile
import unittest
from contextlib import redirect_stdout

ROOT_DIR = pathlib.Path(__file__).resolve().parent.parent


def _load_script_module(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT_DIR / rel_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


exporter = _load_script_module("exporter", "scripts/export-skills.py")
gate = _load_script_module("gate", "scripts/verify-context-gate.py")


class TestImp03RegistryAndExports(unittest.TestCase):
    def test_single_metadata_source_and_nested_requires_in_manifest(self):
        self.assertFalse(hasattr(exporter, "SKILL_CONFIG"))
        launch_ui_txt = (ROOT_DIR / "scripts" / "launch-ui.py").read_text(encoding="utf-8")
        self.assertNotIn("category_map", launch_ui_txt)

        manifest = json.loads((ROOT_DIR / "dist" / "harness-manifest.json").read_text(encoding="utf-8"))
        skills_by_id = {s["id"]: s for s in manifest["skills"]}
        self.assertEqual(len(skills_by_id), 26)
        self.assertEqual(len(manifest["frameworks"]), 24)
        self.assertEqual(len(manifest["agents"]), 2)

        self.assertEqual(
            skills_by_id["sync-backlog"]["requires"]["mcp_servers_any_of"],
            ["atlassian", "github", "linear"],
        )
        self.assertEqual(
            skills_by_id["sync-docs-design"]["requires"]["mcp_servers_any_of"],
            ["atlassian", "notion", "figma", "miro"],
        )
        self.assertNotIn("sync-linear", skills_by_id)
        self.assertIn(".context/conventions.md", skills_by_id["sync-backlog"]["requires"]["context_files"])

    def test_cursor_rules_use_scoped_globs_and_always_apply_false(self):
        cursor_rules = sorted((ROOT_DIR / ".cursor" / "rules").glob("*.mdc"))
        self.assertEqual(len(cursor_rules), 28)  # 26 skills + 2 sub-agent companion rules
        context_only_rules = {"compact-context.mdc", "agent-discovery-synthesizer.mdc"}
        for mdc in cursor_rules:
            txt = mdc.read_text(encoding="utf-8")
            self.assertNotIn('globs: "*"', txt, f"Wildcard glob found in {mdc.name}")
            self.assertNotIn("docs/**", txt, f"Broad docs/** glob found in {mdc.name}")
            fm, _ = exporter.parse_yaml_frontmatter(txt)
            self.assertIs(fm.get("alwaysApply"), False, f"Expected alwaysApply: false in {mdc.name}")
            desc = fm.get("description", "")
            self.assertIsInstance(desc, str)
            self.assertTrue(desc.strip(), f"Expected non-empty description in {mdc.name}")
            self.assertLessEqual(len(desc), 220, f"Description too long in {mdc.name}")
            if mdc.name in context_only_rules:
                globs = fm.get("globs")
                self.assertIsInstance(globs, list, f"Expected list globs in {mdc.name}")
                self.assertGreaterEqual(len(globs), 1, f"Expected non-empty globs in {mdc.name}")
                self.assertTrue(all(str(g).startswith(".context/") for g in globs), globs)
            else:
                self.assertNotIn("globs", fm, f"Expected Agent-Requested mode (no globs) in {mdc.name}")

    def test_multi_runtime_subagent_translation(self):
        for aid in ("pm-critic", "discovery-synthesizer"):
            claude_fm, _ = exporter.parse_yaml_frontmatter(
                (ROOT_DIR / ".claude" / "agents" / f"{aid}.md").read_text(encoding="utf-8")
            )
            agy_fm, _ = exporter.parse_yaml_frontmatter(
                (ROOT_DIR / ".agents" / "agents" / f"{aid}.md").read_text(encoding="utf-8")
            )
            gemini_fm, _ = exporter.parse_yaml_frontmatter(
                (ROOT_DIR / ".gemini" / "agents" / f"{aid}.md").read_text(encoding="utf-8")
            )
            cursor_txt = (ROOT_DIR / ".cursor" / "rules" / f"agent-{aid}.mdc").read_text(encoding="utf-8")
            cursor_fm, cursor_body = exporter.parse_yaml_frontmatter(cursor_txt)

            self.assertIn("Read", claude_fm["tools"])
            self.assertIn("disallowedTools", claude_fm)
            self.assertIn("maxTurns", claude_fm)

            self.assertIs(agy_fm["subagent"], True)
            self.assertIs(agy_fm["mainAgent"], False)
            self.assertIn("read_file", agy_fm["tools"])
            self.assertNotIn("disallowedTools", agy_fm)

            self.assertEqual(gemini_fm["kind"], "local")
            self.assertIn("read_file", gemini_fm["tools"])
            self.assertIn("grep_search", gemini_fm["tools"])
            self.assertIn("max_turns", gemini_fm)

            self.assertIs(cursor_fm["alwaysApply"], False)
            self.assertIn("Sub-Agent Permission Scope", cursor_body)

        agy_synth_fm, _ = exporter.parse_yaml_frontmatter(
            (ROOT_DIR / ".agents" / "agents" / "discovery-synthesizer.md").read_text(encoding="utf-8")
        )
        self.assertIn("write_file", agy_synth_fm["tools"])

    def test_vibe_post_turn_hook_and_gate_behavior(self):
        vibe_toml = (ROOT_DIR / ".vibe" / "hooks.toml").read_text(encoding="utf-8")
        self.assertIn("--mode post-turn", vibe_toml)
        self.assertNotIn("--skill create-prd", vibe_toml)

        with tempfile.TemporaryDirectory() as tmp:
            ws = pathlib.Path(tmp)
            ctx = ws / ".context"
            docs = ws / "docs"
            ctx.mkdir()
            docs.mkdir()
            (ctx / "harness-config.yaml").write_text("mode: standalone\ndefault_tier: standard\n", encoding="utf-8")
            (ctx / "product.md").write_text("<!-- CONTEXT_STATUS: UNINITIALIZED -->\n", encoding="utf-8")

            clean_doc = docs / "clean_prd.md"
            clean_doc.write_text("# Billing PRD\n\n## Objective\nGrounded in .context/discovery.md.\n", encoding="utf-8")
            buf_ok = io.StringIO()
            with redirect_stdout(buf_ok):
                rc_ok = gate.check_post_turn(ctx, recent_seconds=60)
            self.assertEqual(rc_ok, 0)
            self.assertEqual(json.loads(buf_ok.getvalue())["decision"], "allow")

            bad_doc = docs / "draft_prd.md"
            bad_doc.write_text("# Draft PRD\n\nScope: [TBD]\n", encoding="utf-8")
            buf_blk = io.StringIO()
            with redirect_stdout(buf_blk):
                rc_blk = gate.check_post_turn(ctx, recent_seconds=60)
            self.assertEqual(rc_blk, 2)
            self.assertEqual(json.loads(buf_blk.getvalue())["decision"], "block")

    def test_web_prompt_bundle_is_self_contained_with_all_six_context_slots(self):
        bundle = (ROOT_DIR / "dist" / "pm_sidekick_system_prompt.md").read_text(encoding="utf-8")
        self.assertIn("<!-- SYSTEM_PROMPT_DYNAMIC_BOUNDARY -->", bundle)
        self.assertIn("Adversarial PM Critic", bundle)
        self.assertIn("Discovery Synthesizer", bundle)
        self.assertNotIn(".agents/skills/", bundle)
        self.assertNotIn("scripts/verify-context-gate.py", bundle)
        self.assertNotRegex(bundle, r"(?<!`)``[a-zA-Z0-9_-]+")

        for ctx_name in (
            "## .context/product.md",
            "## .context/discovery.md",
            "## .context/strategy-and-constraints.md",
            "## .context/architecture.md",
            "## .context/conventions.md",
            "## .context/decisions.md",
        ):
            self.assertIn(ctx_name, bundle)

    def test_check_repo_passes_with_zero_violations(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = gate.check_repo_integrity(ROOT_DIR)
        self.assertEqual(rc, 0)
        report = json.loads(buf.getvalue())
        self.assertEqual(report["decision"], "allow")
        self.assertEqual(report["total_violations"], 0)


if __name__ == "__main__":
    unittest.main()
