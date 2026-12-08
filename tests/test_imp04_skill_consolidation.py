#!/usr/bin/env python3
"""
Regression test suite for IMP-04:
  - Merged sync-linear into sync-backlog (Jira, GitHub Issues, Linear) with verify-stop,
    <untrusted_context>, and .context/.inbox/ governance
  - Unified audit-spec with pm-critic sub-agent, pre-skill/verify-stop, and .inbox/ staging
  - Unified qualitative intake (triage-feedback, ingest-context, discovery-synthesizer)
    with <untrusted_context>, >2,000-word sub-agent delegation, and OUT-/OPP- deduplication
  - recommend-framework reading pre-compiled metadata from dist/harness-manifest.json
  - Skill corpus word count reduced by >= 25% from 19,512 baseline (<= 14,634 words)
"""

import importlib.util
import io
import json
import pathlib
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


class TestImp04SkillConsolidation(unittest.TestCase):
    def test_sync_linear_merged_into_sync_backlog_and_purged_from_exports(self):
        self.assertFalse((ROOT_DIR / "skills" / ("sync-" + "linear")).exists())
        self.assertFalse((ROOT_DIR / ".agents" / "skills" / ("sync-" + "linear")).exists())
        self.assertFalse((ROOT_DIR / ".claude" / "commands" / ("sync-" + "linear.md")).exists())
        self.assertFalse((ROOT_DIR / ".cursor" / "rules" / ("sync-" + "linear.mdc")).exists())

        manifest = json.loads((ROOT_DIR / "dist" / "harness-manifest.json").read_text(encoding="utf-8"))
        skills_by_id = {s["id"]: s for s in manifest["skills"]}
        self.assertNotIn("sync-" + "linear", skills_by_id)
        self.assertEqual(
            skills_by_id["sync-backlog"]["requires"]["mcp_servers_any_of"],
            ["atlassian", "github", "linear"],
        )
        self.assertIn("templates/mcp/linear-config.json", skills_by_id["sync-backlog"]["paths"])

        sync_backlog_txt = (ROOT_DIR / "skills" / "sync-backlog" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("--mode verify-stop", sync_backlog_txt)
        self.assertIn("<untrusted_context", sync_backlog_txt)
        self.assertIn(".context/.inbox/", sync_backlog_txt)

    def test_audit_spec_unified_with_pm_critic(self):
        audit_txt = (ROOT_DIR / "skills" / "audit-spec" / "SKILL.md").read_text(encoding="utf-8")
        fm, _ = exporter.parse_yaml_frontmatter(audit_txt)
        ctx_reqs = fm["requires"]["context_files"]
        self.assertIn(".context/discovery.md", ctx_reqs)
        self.assertIn(".context/decisions.md", ctx_reqs)
        self.assertIn("agents/pm-critic.md", audit_txt)
        self.assertIn("--mode pre-skill --skill audit-spec", audit_txt)
        self.assertIn("--mode verify-stop", audit_txt)
        self.assertIn(".context/.inbox/", audit_txt)

    def test_qualitative_intake_hygiene_delegation_and_deduplication(self):
        triage_txt = (ROOT_DIR / "skills" / "triage-feedback" / "SKILL.md").read_text(encoding="utf-8")
        ingest_txt = (ROOT_DIR / "skills" / "ingest-context" / "SKILL.md").read_text(encoding="utf-8")
        synth_txt = (ROOT_DIR / "agents" / "discovery-synthesizer.md").read_text(encoding="utf-8")

        for txt in (triage_txt, ingest_txt, synth_txt):
            self.assertIn("<untrusted_context", txt)
            self.assertIn("OUT-", txt)
            self.assertIn("OPP-", txt)
            self.assertIn(".context/discovery.md", txt)

        self.assertIn("2,000", triage_txt)
        self.assertIn("agents/discovery-synthesizer.md", triage_txt)
        self.assertIn("2,000", ingest_txt)
        self.assertIn("discovery-synthesizer", ingest_txt)

    def test_recommend_framework_reads_compiled_manifest(self):
        rec_txt = (ROOT_DIR / "skills" / "recommend-framework" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("dist/harness-manifest.json", rec_txt)
        fm, _ = exporter.parse_yaml_frontmatter(rec_txt)
        self.assertIn("dist/harness-manifest.json", fm.get("paths", []))

    def test_skill_corpus_word_count_reduced_by_at_least_25_percent(self):
        total_words = sum(
            len(p.read_text(encoding="utf-8").split())
            for p in sorted((ROOT_DIR / "skills").glob("*/SKILL.md"))
        )
        baseline_words = 19512
        max_allowed_words = int(baseline_words * 0.75)  # 14,634 words
        self.assertLessEqual(
            total_words,
            max_allowed_words,
            f"Expected <= {max_allowed_words} words (>=25% cut from {baseline_words}), got {total_words}",
        )

    def test_check_repo_zero_violations(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = gate.check_repo_integrity(ROOT_DIR)
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(buf.getvalue())["total_violations"], 0)


if __name__ == "__main__":
    unittest.main()
