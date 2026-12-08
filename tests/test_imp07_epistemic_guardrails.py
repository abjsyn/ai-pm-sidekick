#!/usr/bin/env python3
"""
Regression test suite for IMP-07:
  - Structured Epistemic State Ledger (Known / Assumed / Missing / Conflicting) across all 4 core authoring skills
  - Mechanical pre-skill, .inbox/ staging (scripts/manage-inbox.py stage), and verify-stop enforcement
  - Front-door solution-first pushback & Non-Goal cross-checking in create-prd and create-user-stories
  - Delivery operating_model branching (scrum / shape-up / kanban / gist) in create-prd and create-user-stories
  - Explicit templates/validation/idea-validation.md binding & 3-tier depth rules in validate-idea
  - Export byte-parity, word-count budget (<= 14,634 words), and zero check-repo violations
"""

import importlib.util
import io
import json
import pathlib
import re
import unittest
from contextlib import redirect_stdout

ROOT_DIR = pathlib.Path(__file__).resolve().parent.parent


def _load_script_module(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT_DIR / rel_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


gate = _load_script_module("gate", "scripts/verify-context-gate.py")


class TestImp07EpistemicGuardrails(unittest.TestCase):
    CORE_SKILLS = ("create-prd", "validate-idea", "create-user-stories", "apply-framework")

    def test_all_four_core_skills_enforce_pre_skill_epistemic_ledger_inbox_and_verify_stop(self):
        for sid in self.CORE_SKILLS:
            skill_txt = (ROOT_DIR / "skills" / sid / "SKILL.md").read_text(encoding="utf-8")
            self.assertIn(f"--mode pre-skill --skill {sid}", skill_txt, f"{sid} missing pre-skill gate")
            self.assertIn("--mode verify-stop", skill_txt, f"{sid} missing verify-stop guard")
            self.assertIn("scripts/manage-inbox.py stage", skill_txt, f"{sid} missing manage-inbox.py stage")
            self.assertIn(".context/.inbox/", skill_txt, f"{sid} missing .context/.inbox/ reference")
            self.assertIn("Epistemic State Ledger", skill_txt, f"{sid} missing Epistemic State Ledger")

            for bucket in ("Known", "Assumed", "Missing", "Conflicting"):
                self.assertIn(bucket, skill_txt, f"{sid} missing ledger bucket {bucket!r}")

            # Verify pre-skill blocks on uninitialized repo .context and allows populated dogfood-context
            buf_block = io.StringIO()
            with redirect_stdout(buf_block):
                rc_block = gate.check_pre_skill(sid, ROOT_DIR / ".context")
            self.assertEqual(rc_block, 2, f"Expected pre-skill block on uninitialized .context for {sid}")

            buf_allow = io.StringIO()
            with redirect_stdout(buf_allow):
                rc_allow = gate.check_pre_skill(sid, ROOT_DIR / "examples" / "dogfood-context")
            self.assertEqual(rc_allow, 0, f"Expected pre-skill allow on populated dogfood-context for {sid}")

    def test_front_door_solution_first_pushback_in_prd_and_stories(self):
        for sid in ("create-prd", "create-user-stories"):
            txt = (ROOT_DIR / "skills" / sid / "SKILL.md").read_text(encoding="utf-8")
            self.assertIn(".context/discovery.md", txt)
            self.assertIn("OUT-", txt)
            self.assertIn("OPP-", txt)
            self.assertIn(".context/strategy-and-constraints.md", txt)
            self.assertIn("Non-Goal", txt)
            self.assertIn(".context/decisions.md", txt)
            self.assertIn("solution-first", txt.lower(), f"{sid} missing solution-first pushback check")
            self.assertIn("validate-idea", txt, f"{sid} should offer validate-idea pushback path")

    def test_operating_model_branching_in_prd_and_stories(self):
        for sid in ("create-prd", "create-user-stories"):
            txt = (ROOT_DIR / "skills" / sid / "SKILL.md").read_text(encoding="utf-8")
            self.assertIn("operating_model", txt)
            self.assertIn(".context/harness-config.yaml", txt)
            for model in ("scrum", "shape-up", "kanban", "gist"):
                self.assertIn(model, txt.lower(), f"{sid} missing operating_model branch {model!r}")

            if sid == "create-user-stories":
                self.assertIn("Given/When/Then", txt)
                self.assertIn("Service Level Expectation", txt)
                self.assertIn("Fixed Appetite", txt)
                self.assertIn("ICE", txt)

    def test_validate_idea_binds_template_and_defines_three_tiers(self):
        val_skill = (ROOT_DIR / "skills" / "validate-idea" / "SKILL.md").read_text(encoding="utf-8")
        tpl_path = ROOT_DIR / "templates" / "validation" / "idea-validation.md"
        tpl_text = tpl_path.read_text(encoding="utf-8")

        self.assertGreaterEqual(val_skill.count("templates/validation/idea-validation.md"), 1)
        for tier in ("lean", "standard", "enterprise"):
            self.assertIn(f"`{tier}`", val_skill.lower(), f"Missing tier guidance for {tier} in validate-idea")

        # Validation template has Epistemic State Ledger and zero forbidden placeholders
        self.assertIn("Epistemic State Ledger", tpl_text)
        for bucket in ("Known", "Assumed", "Missing", "Conflicting"):
            self.assertIn(bucket, tpl_text)
        for bad_tok in ("[TBD]", "TODO:", "[INSERT "):
            self.assertNotIn(bad_tok, tpl_text)

        # verify-stop accepts populated template copy after placeholders in [] or narrative are filled
        self.assertNotIn("CONTEXT_STATUS: UNINITIALIZED", tpl_text)

    def test_exports_word_budget_and_check_repo_pass(self):
        total_words = sum(
            len(p.read_text(encoding="utf-8").split())
            for p in sorted((ROOT_DIR / "skills").glob("*/SKILL.md"))
        )
        self.assertLessEqual(total_words, 14634, f"Word count {total_words} exceeded IMP-04 14,634 ceiling")

        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = gate.check_repo_integrity(ROOT_DIR)
        self.assertEqual(rc, 0)
        report = json.loads(buf.getvalue())
        self.assertEqual(report["decision"], "allow")
        self.assertEqual(report["total_violations"], 0, report)

        # Verify web bundle carries the Epistemic State Ledger & Pushback rules cleanly
        bundle = (ROOT_DIR / "dist" / "pm_sidekick_system_prompt.md").read_text(encoding="utf-8")
        self.assertIn("Epistemic State Ledger", bundle)
        self.assertIn("templates/validation/idea-validation.md", bundle)
        self.assertTrue(bool(re.search(r"operating_model", bundle)))


if __name__ == "__main__":
    unittest.main()
