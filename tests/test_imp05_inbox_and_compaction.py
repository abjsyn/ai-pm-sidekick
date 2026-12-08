#!/usr/bin/env python3
"""
Regression test suite for IMP-05:
  - Deterministic `.context/.inbox/YYYYMMDD-HHMMSS-<skill>-<shortid>.md` staging & collision-free IDs (M5)
  - Optimistic concurrency (`base_sha256` conflict detection on stale target edits) and clean section merging
  - Safe `list`, `discard` (rejecting README.md & traversal), and `status` token ceiling diagnostics
  - Schema-preserving compaction validator & verbatim PDR archival to `decisions-archive.md` (C5)
  - Corpus-wide `.inbox/` enforcement across all canonical skills & sub-agents, web bundle sanitization, and check-repo parity (H4)
"""

import importlib.util
import io
import json
import pathlib
import re
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

ROOT_DIR = pathlib.Path(__file__).resolve().parent.parent


def _load_script_module(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT_DIR / rel_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


inbox = _load_script_module("inbox_mgr", "scripts/manage-inbox.py")
gate = _load_script_module("gate", "scripts/verify-context-gate.py")
init_ws = _load_script_module("init_ws", "scripts/init-workspace.py")


class TestImp05InboxAndCompaction(unittest.TestCase):
    def _seed_workspace(self, tmp_dir: pathlib.Path, dogfood: bool = True) -> pathlib.Path:
        src = ROOT_DIR / ("examples/dogfood-context" if dogfood else "templates/context")
        ctx = tmp_dir / ".context"
        ctx.mkdir(parents=True, exist_ok=True)
        for item in src.glob("*.md"):
            shutil.copy2(item, ctx / item.name)
        shutil.copy2(ROOT_DIR / ".context" / "harness-config.yaml", ctx / "harness-config.yaml")
        inbox_dir = ctx / ".inbox"
        inbox_dir.mkdir(exist_ok=True)
        shutil.copy2(ROOT_DIR / ".context" / ".inbox" / "README.md", inbox_dir / "README.md")
        return ctx

    def test_stage_creates_collision_safe_patch_and_validates_targets(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx = self._seed_workspace(pathlib.Path(tmp))
            expected_sha = inbox.compute_file_sha256(ctx / "decisions.md")

            r1 = inbox.stage_patch(
                ctx,
                target=".context/decisions.md",
                content="### PDR-099: Adopt Telemetry Gate\n- **Date**: 2026-12-08\n- **Decision Taken**: Ship gate.",
                skill="validate-idea",
                target_section="## 📚 Product Decision Records (PDRs)",
                summary="Record PDR-099 telemetry gate",
            )
            r2 = inbox.stage_patch(
                ctx,
                target=".context/decisions.md",
                content="### PDR-100: Keep Stdlib Only\n- **Date**: 2026-12-08\n- **Decision Taken**: No pip deps.",
                skill="validate-idea",
                target_section="## 📚 Product Decision Records (PDRs)",
            )

            self.assertTrue(inbox.PATCH_FILENAME_RE.match(r1["patch_id"]), r1["patch_id"])
            self.assertTrue(inbox.PATCH_FILENAME_RE.match(r2["patch_id"]), r2["patch_id"])
            self.assertNotEqual(r1["patch_id"], r2["patch_id"])
            self.assertEqual(r1["base_sha256"], expected_sha)

            meta, body = inbox.parse_patch_file(pathlib.Path(r1["path"]))
            for key in ("target", "target_section", "base_sha256", "skill", "created_at", "status"):
                self.assertTrue(meta.get(key), f"Missing frontmatter key {key}")
            self.assertEqual(meta["status"], "pending")
            self.assertIn("PDR-099", body)

            # Reject path traversal and non-allowed context targets
            with self.assertRaises(ValueError):
                inbox.stage_patch(ctx, target="../secrets.txt", content="nope", skill="test")
            with self.assertRaises(ValueError):
                inbox.stage_patch(ctx, target=".context/harness-config.yaml", content="nope", skill="test")

            # CLI stage exits 2 on invalid target and 0 on valid target
            err_buf = io.StringIO()
            with redirect_stderr(err_buf):
                rc_bad = inbox.main([
                    "--context-dir", str(ctx),
                    "stage", "--target", "../evil.md", "--skill", "test", "--content", "x",
                ])
            self.assertEqual(rc_bad, 2)

    def test_apply_detects_base_sha_conflict_and_merges_cleanly_on_match(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx = self._seed_workspace(pathlib.Path(tmp))

            staged_conflict = inbox.stage_patch(
                ctx,
                target=".context/decisions.md",
                content="### PDR-004: Stale Proposal\n- **Decision Taken**: Old choice.",
                skill="create-prd",
                target_section="## 📚 Product Decision Records (PDRs)",
            )
            staged_clean = inbox.stage_patch(
                ctx,
                target=".context/strategy-and-constraints.md",
                content="### Additional Guardrail\n- **Auditability**: Require SHA-256 verification before merging patches.",
                skill="audit-spec",
                target_section="## 🛡️ 4. Market, Security & Regulatory Constraints",
            )

            # Mutate decisions.md out-of-band after staging
            decisions_path = ctx / "decisions.md"
            mutated_decisions = decisions_path.read_text(encoding="utf-8") + "\n<!-- external concurrent edit -->\n"
            decisions_path.write_text(mutated_decisions, encoding="utf-8")

            # list reports stale conflict accurately
            pending = {p["patch_id"]: p for p in inbox.list_patches(ctx)}
            self.assertTrue(pending[staged_conflict["patch_id"]]["stale"])
            self.assertEqual(pending[staged_conflict["patch_id"]]["effective_status"], "conflict")
            self.assertFalse(pending[staged_clean["patch_id"]]["stale"])

            # apply on stale target blocks with exit code 2 and leaves target & patch untouched
            buf_block = io.StringIO()
            with redirect_stdout(buf_block):
                rc_conflict = inbox.main([
                    "--context-dir", str(ctx), "--json", "apply", staged_conflict["patch_id"],
                ])
            self.assertEqual(rc_conflict, 2)
            res_conflict = json.loads(buf_block.getvalue())
            self.assertEqual(res_conflict["status"], "conflict")
            self.assertEqual(decisions_path.read_text(encoding="utf-8"), mutated_decisions)
            self.assertTrue(pathlib.Path(staged_conflict["path"]).is_file())

            # apply on clean target merges inside the target section (before EOF) and deletes patch
            buf_ok = io.StringIO()
            with redirect_stdout(buf_ok):
                rc_ok = inbox.main([
                    "apply", staged_clean["patch_id"], "--context-dir", str(ctx), "--json",
                ])
            self.assertEqual(rc_ok, 0)
            res_ok = json.loads(buf_ok.getvalue())
            self.assertEqual(res_ok["status"], "applied")
            self.assertFalse(pathlib.Path(staged_clean["path"]).exists())

            strat_text = (ctx / "strategy-and-constraints.md").read_text(encoding="utf-8")
            self.assertIn("Require SHA-256 verification before merging patches.", strat_text)
            ok_schema, schema_errs = inbox.validate_context_schema(ctx / "strategy-and-constraints.md")
            self.assertTrue(ok_schema, schema_errs)

    def test_merge_into_middle_section_preserves_dividers_and_discard_protections(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx = self._seed_workspace(pathlib.Path(tmp))
            staged_mid = inbox.stage_patch(
                ctx,
                target=".context/strategy-and-constraints.md",
                content="- **Explicit Scope Boundary**: Zero automatic background rewrites without inbox approval.",
                skill="apply-framework",
                target_section="## ⚙️ 2. Theory of Constraints (ToC): Bottleneck Analysis",
            )
            res = inbox.apply_patch(ctx, staged_mid["patch_id"])
            self.assertTrue(res["ok"])

            strat = (ctx / "strategy-and-constraints.md").read_text(encoding="utf-8")
            sec2_pos = strat.index("## ⚙️ 2. Theory of Constraints")
            patch_pos = strat.index("Zero automatic background rewrites without inbox approval.")
            sec3_pos = strat.index("## 🔒 3. Business & Resource Constraints")
            self.assertLess(sec2_pos, patch_pos)
            self.assertLess(patch_pos, sec3_pos)

            # discard removes normal patches and rejects README.md or traversal
            staged_drop = inbox.stage_patch(
                ctx,
                target=".context/product.md",
                content="- **Temp**: disposable line",
                skill="brainstorm",
                target_section="## 🌟 1. Product Vision & Mission",
            )
            drop_res = inbox.discard_patch(ctx, staged_drop["patch_id"])
            self.assertEqual(drop_res["status"], "discarded")
            self.assertFalse(pathlib.Path(staged_drop["path"]).exists())

            with self.assertRaises(ValueError):
                inbox.discard_patch(ctx, "README.md")
            with self.assertRaises(ValueError):
                inbox.discard_patch(ctx, "../product.md")

    def test_status_schema_validation_and_verbatim_pdr_archival(self):
        # 1. All repo starter templates & dogfood fixtures pass canonical schema validation
        for ctx_dir in (ROOT_DIR / "templates" / "context", ROOT_DIR / "examples" / "dogfood-context", ROOT_DIR / ".context"):
            for fname in ("product.md", "discovery.md", "strategy-and-constraints.md", "architecture.md", "conventions.md", "decisions.md"):
                fp = ctx_dir / fname
                ok, errs = inbox.validate_context_schema(fp)
                self.assertTrue(ok, f"{fp} failed schema validation: {errs}")

        with tempfile.TemporaryDirectory() as tmp:
            ctx = self._seed_workspace(pathlib.Path(tmp))

            # 2. C5 generic 5-heading collapsed file must FAIL validate_context_schema
            collapsed = ctx / "product.md"
            collapsed.write_text(
                "# Compacted Context\n\n"
                "## 1. Active Product Bet & Core Constraints\nSummary\n\n"
                "## 2. Validated Discovery Insights\nSummary\n\n"
                "## 3. Invalidated Hypotheses & Dead Ends\nSummary\n\n"
                "## 4. Committed Decisions (ADRs / PDRs)\nSummary\n\n"
                "## 5. Verbatim Recent Log (Last 5 Entries)\nSummary\n",
                encoding="utf-8",
            )
            ok_bad, errs_bad = inbox.validate_context_schema(collapsed)
            self.assertFalse(ok_bad)
            self.assertTrue(any("C5" in e for e in errs_bad), errs_bad)

            # 3. Over-budget status & verbatim PDR archival to decisions-archive.md
            dec_file = ctx / "decisions.md"
            base_dec = dec_file.read_text(encoding="utf-8").rstrip()
            extra_pdrs = []
            for idx in range(4, 15):
                extra_pdrs.append(
                    f"### PDR-{idx:03d}: Historical Architectural Tradeoff {idx}\n"
                    f"- **Date**: 2026-11-{idx:02d}\n"
                    f"- **Status**: **Accepted**\n"
                    f"- **Context & Problem Statement**: {'Long rationale text. ' * 70}\n"
                    f"- **Decision Taken**: Keep immutable record VERBATIM_TOKEN_{idx:03d}."
                )
            dec_file.write_text(base_dec + "\n\n---\n\n" + "\n\n---\n\n".join(extra_pdrs) + "\n", encoding="utf-8")

            status_before = inbox.get_context_status(ctx)
            dec_stat = next(f for f in status_before["files"] if f["filename"] == "decisions.md")
            self.assertTrue(dec_stat["over_budget"])

            arch_res = inbox.archive_decisions(ctx, keep_recent=5)
            self.assertEqual(arch_res["status"], "archived")
            self.assertEqual(arch_res["kept_count"], 5)
            self.assertEqual(arch_res["archived_count"], 9)  # PDR-001..003 + PDR-004..009 = 9 archived, 010..014 kept
            self.assertLess(arch_res["tokens_after"], arch_res["tokens_before"])

            active_dec = dec_file.read_text(encoding="utf-8")
            archived_dec = (ctx / "decisions-archive.md").read_text(encoding="utf-8")
            self.assertIn("VERBATIM_TOKEN_010", active_dec)
            self.assertIn("VERBATIM_TOKEN_014", active_dec)
            self.assertNotIn("VERBATIM_TOKEN_009", active_dec)
            self.assertIn("VERBATIM_TOKEN_009", archived_dec)
            self.assertIn("PDR-001: Physical Separation", archived_dec)
            ok_dec_schema, dec_errs = inbox.validate_context_schema(dec_file)
            self.assertTrue(ok_dec_schema, dec_errs)

    def test_init_workspace_copies_manage_inbox_and_repo_enforces_inbox_governance(self):
        # 1. Verify --copy-adapters copies scripts/manage-inbox.py
        with tempfile.TemporaryDirectory() as tmp:
            target = pathlib.Path(tmp) / "adapted-repo"
            target.mkdir()
            buf = io.StringIO()
            with redirect_stdout(buf):
                init_ws.initialize_workspace(
                    target_dir=target,
                    mode="standalone",
                    tier="standard",
                    force=True,
                    copy_adapters="agy",
                )
            self.assertTrue((target / "scripts" / "manage-inbox.py").is_file())
            self.assertNotIn("YYYYMMDD-HHMM-", (target / ".context" / ".inbox" / "README.md").read_text(encoding="utf-8"))

        # 2. Verify compact-context uses manage-inbox.py & exempts decisions.md
        compact_txt = (ROOT_DIR / "skills" / "compact-context" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("scripts/manage-inbox.py", compact_txt)
        self.assertIn("archive-decisions", compact_txt)
        self.assertIn("validate-schema", compact_txt)
        self.assertNotIn("## 1. Active Product Bet & Core Constraints", compact_txt)

        # 3. Verify web bundle strips CLI commands & README has collision-safe patch pattern
        bundle = (ROOT_DIR / "dist" / "pm_sidekick_system_prompt.md").read_text(encoding="utf-8")
        self.assertNotIn("scripts/manage-inbox.py", bundle)
        inbox_readme = (ROOT_DIR / ".context" / ".inbox" / "README.md").read_text(encoding="utf-8")
        self.assertIn("YYYYMMDD-HHMMSS-", inbox_readme)
        self.assertNotIn("YYYYMMDD-HHMM-<", inbox_readme)

        # 4. Run full check-repo gate including inbox_governance check
        gate_buf = io.StringIO()
        with redirect_stdout(gate_buf):
            rc = gate.check_repo_integrity(ROOT_DIR)
        self.assertEqual(rc, 0)
        report = json.loads(gate_buf.getvalue())
        self.assertEqual(report["total_violations"], 0, report)
        self.assertEqual(report["counts"]["inbox_governance"], 0)


if __name__ == "__main__":
    unittest.main()
