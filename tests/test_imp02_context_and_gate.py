#!/usr/bin/env python3
"""
Regression test suite for IMP-02:
  - Clean starter templates in templates/context/*.md free of dogfood ("Paula"/"TVRS") pollution (C4)
  - init-workspace.py scaffolding clean templates, embedded manifest scanning, --seed-dogfood, and --copy-adapters (C4)
  - verify-context-gate.py dynamic 27-skill requirement loading (H6)
  - verify-context-gate.py rejecting CONTEXT_STATUS: UNINITIALIZED & [INSERT ...] and enforcing 300-line/token ceilings
  - verify-context-gate.py verify-stop enforcing Gherkin Given/When/Then on stories and grounding citations on PRDs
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


init_ws = _load_script_module("init_ws", "scripts/init-workspace.py")
gate = _load_script_module("gate", "scripts/verify-context-gate.py")


class TestImp02ContextAndGate(unittest.TestCase):
    def test_starter_templates_and_repo_context_have_no_dogfood_contamination(self):
        legacy_sync_skill = "sync-" + "jira"
        forbidden_dogfood_terms = ("Paula (Lead Product Manager)", "Time-to-Validated-Ready-Story", "TVRS", legacy_sync_skill)
        for folder in (ROOT_DIR / "templates" / "context", ROOT_DIR / ".context"):
            for md_file in sorted(folder.glob("*.md")):
                txt = md_file.read_text(encoding="utf-8")
                for term in forbidden_dogfood_terms:
                    self.assertNotIn(term, txt, f"Dogfood term {term!r} leaked into {md_file}")

        harness_txt = (ROOT_DIR / ".context" / "harness-config.yaml").read_text(encoding="utf-8")
        self.assertNotIn("sync-" + "jira", harness_txt)
        self.assertIn("sync-backlog", harness_txt)

    def test_init_workspace_external_embedded_and_copy_adapters(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = pathlib.Path(tmp) / "my-saas-app"
            target.mkdir()
            (target / "package.json").write_text(
                json.dumps({
                    "name": "acme-billing",
                    "description": "Acme multi-currency billing platform",
                    "dependencies": {"next": "14.2.0", "react": "18.3.0", "prisma": "5.0.0"},
                    "devDependencies": {"vitest": "1.6.0", "typescript": "5.4.0"},
                }),
                encoding="utf-8",
            )

            buf = io.StringIO()
            with redirect_stdout(buf):
                init_ws.initialize_workspace(
                    target_dir=target,
                    mode="embedded",
                    tier="standard",
                    operating_model="shape-up",
                    force=True,
                    copy_adapters="claude",
                )

            # Embedded architecture.md is auto-populated (no UNINITIALIZED marker)
            arch_txt = (target / ".context" / "architecture.md").read_text(encoding="utf-8")
            self.assertIn("acme-billing", arch_txt)
            self.assertIn("Next.js", arch_txt)
            self.assertNotIn("CONTEXT_STATUS: UNINITIALIZED", arch_txt)

            # Product & discovery files are clean uninitialized templates (NOT Paula/TVRS dogfood)
            prod_txt = (target / ".context" / "product.md").read_text(encoding="utf-8")
            self.assertIn("CONTEXT_STATUS: UNINITIALIZED", prod_txt)
            self.assertNotIn("Paula", prod_txt)

            # Copy-adapters copied verify-context-gate.py, manifest, and Claude adapters
            self.assertTrue((target / "scripts" / "verify-context-gate.py").is_file())
            self.assertTrue((target / "dist" / "harness-manifest.json").is_file())
            self.assertTrue((target / "CLAUDE.md").is_file())
            self.assertTrue((target / ".claude" / "commands" / "create-prd.md").is_file())

            # Gate blocks create-prd on fresh workspace (exit 2) and allows ingest-context (exit 0)
            out_block = io.StringIO()
            with redirect_stdout(out_block):
                rc_block = gate.check_pre_skill("create-prd", target / ".context")
            self.assertEqual(rc_block, 2)
            self.assertEqual(json.loads(out_block.getvalue())["decision"], "block")

            out_allow = io.StringIO()
            with redirect_stdout(out_allow):
                rc_allow = gate.check_pre_skill("ingest-context", target / ".context")
            self.assertEqual(rc_allow, 0)
            self.assertEqual(json.loads(out_allow.getvalue())["decision"], "allow")

    def test_dynamic_skill_requirements_and_dogfood_fixture_allow(self):
        reqs = gate.load_skill_requirements(ROOT_DIR)
        self.assertGreaterEqual(len(reqs), 26)
        # Previously ungated skills like validate-idea and create-roadmap are now dynamically gated
        for skill_id in ("create-prd", "validate-idea", "create-roadmap", "audit-spec"):
            out_b = io.StringIO()
            with redirect_stdout(out_b):
                rc_b = gate.check_pre_skill(skill_id, ROOT_DIR / ".context")
            self.assertEqual(rc_b, 2, f"Expected {skill_id} to block on uninitialized .context")

            out_a = io.StringIO()
            with redirect_stdout(out_a):
                rc_a = gate.check_pre_skill(skill_id, ROOT_DIR / "examples" / "dogfood-context")
            self.assertEqual(rc_a, 0, f"Expected {skill_id} to allow on populated dogfood-context")

    def test_ceiling_warnings_and_strict_ceiling_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx = pathlib.Path(tmp) / ".context"
            ctx.mkdir()
            bloated_lines = ["# Product Context"] + [f"- Fact line {i}: verified customer workflow insight." for i in range(320)]
            (ctx / "product.md").write_text("\n".join(bloated_lines), encoding="utf-8")

            ok, _, warn = gate.inspect_context_file(ctx / "product.md", strict_ceiling=False)
            self.assertTrue(ok)
            self.assertIsNotNone(warn)
            self.assertIn("321 lines", warn)

            ok_strict, msg_strict, _ = gate.inspect_context_file(ctx / "product.md", strict_ceiling=True)
            self.assertFalse(ok_strict)
            self.assertIn("Context ceiling exceeded", msg_strict)

    def test_verify_stop_enforces_gherkin_on_stories_and_citations_on_prds(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = pathlib.Path(tmp)

            # 1. Story without Gherkin -> block (exit 2)
            bad_stories = tmp_dir / "checkout_user_stories.md"
            bad_stories.write_text(
                "# Checkout User Stories\n\nAs a shopper, I want fast checkout so that I save time.\n- Must be fast.\n",
                encoding="utf-8",
            )
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = gate.check_verify_stop(bad_stories)
            self.assertEqual(rc, 2)
            self.assertIn("Gherkin", buf.getvalue())

            # 2. Story with Gherkin Given/When/Then -> allow (exit 0)
            good_stories = tmp_dir / "checkout_stories_valid.md"
            good_stories.write_text(
                "# Checkout User Stories\n\nAs a shopper, I want 1-click checkout so that cart abandonment drops.\n\n"
                "```gherkin\nScenario: Successful checkout\n  Given an authenticated shopper with a valid card\n"
                "  When they click Complete Purchase\n  Then an order confirmation is displayed within 500ms\n```\n",
                encoding="utf-8",
            )
            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc2 = gate.check_verify_stop(good_stories)
            self.assertEqual(rc2, 0)

            # 3. PRD without grounding citations -> block (exit 2)
            bad_prd = tmp_dir / "billing_prd.md"
            bad_prd.write_text(
                "# Billing Feature PRD\n\n## Problem Statement\nUsers want a billing dashboard to download invoices.\n",
                encoding="utf-8",
            )
            buf3 = io.StringIO()
            with redirect_stdout(buf3):
                rc3 = gate.check_verify_stop(bad_prd)
            self.assertEqual(rc3, 2)
            self.assertIn("traceability citations", buf3.getvalue())

            # 4. PRD with .context/ / OUT-01 / FR-01 citations & no placeholders -> allow (exit 0)
            good_prd = tmp_dir / "billing_prd_valid.md"
            good_prd.write_text(
                "# Billing Feature PRD\n\n## Problem Statement\nAddresses `OPP-01` (`OUT-01`) from `.context/discovery.md`.\n\n"
                "## Functional Requirements\n- **FR-01**: Export PDF invoices with VAT breakdown.\n",
                encoding="utf-8",
            )
            buf4 = io.StringIO()
            with redirect_stdout(buf4):
                rc4 = gate.check_verify_stop(good_prd)
            self.assertEqual(rc4, 0)


if __name__ == "__main__":
    unittest.main()
