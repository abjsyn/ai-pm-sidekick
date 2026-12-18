#!/usr/bin/env python3
"""Unit and integration tests for VERSION single-source-of-truth and Rolling Release PR automation."""

from __future__ import annotations

import importlib.util
import pathlib
import subprocess
import sys
import tempfile
import unittest

PLUGIN_ROOT = pathlib.Path(__file__).resolve().parent.parent


def _load_module(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, PLUGIN_ROOT / rel_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


class TestReleaseAutomation(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        scripts_dir = str(PLUGIN_ROOT / "scripts")
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        cls.paths = _load_module("paths_release_test", "scripts/_paths.py")
        cls.release = _load_module("release_test", "scripts/release.py")
        cls.exporter = _load_module("exporter_release_test", "scripts/export-skills.py")

    def test_root_version_file_and_loader(self):
        ver = self.paths.get_plugin_version(PLUGIN_ROOT)
        self.assertRegex(ver, r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")
        self.assertEqual(self.exporter.PLUGIN_METADATA["version"], ver)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = pathlib.Path(tmp)
            with self.assertRaises(FileNotFoundError):
                self.paths.get_plugin_version(tmp_path)
            (tmp_path / "VERSION").write_text("not-semver\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                self.paths.get_plugin_version(tmp_path)
            (tmp_path / "VERSION").write_text("1.2.3\n", encoding="utf-8")
            self.assertEqual(self.paths.get_plugin_version(tmp_path), "1.2.3")

    def test_bump_semver(self):
        self.assertEqual(self.release.bump_semver("0.2.0", "none"), "0.2.0")
        self.assertEqual(self.release.bump_semver("0.2.0", "patch"), "0.2.1")
        self.assertEqual(self.release.bump_semver("0.2.5", "minor"), "0.3.0")
        self.assertEqual(self.release.bump_semver("0.2.5", "major"), "1.0.0")
        with self.assertRaises(ValueError):
            self.release.bump_semver("0.2.0", "invalid")

    def test_classify_commit_rules(self):
        fix_info = self.release.classify_commit("fix(hooks): align Stop hook schema")
        self.assertEqual(fix_info["bump"], "patch")
        self.assertEqual(fix_info["category"], "fix")
        self.assertEqual(fix_info["scope"], "hooks")

        feat_info = self.release.classify_commit("feat(skills): add new roadmap skill")
        self.assertEqual(feat_info["bump"], "minor")
        self.assertEqual(feat_info["category"], "feat")

        breaking_bang = self.release.classify_commit("feat(api)!: change hook output contract")
        self.assertEqual(breaking_bang["bump"], "major")
        self.assertEqual(breaking_bang["category"], "breaking")

        breaking_body = self.release.classify_commit(
            "refactor(hooks): rename hook flag",
            body="BREAKING CHANGE: --legacy-mode was removed",
        )
        self.assertEqual(breaking_body["bump"], "major")
        self.assertEqual(breaking_body["category"], "breaking")

        docs_info = self.release.classify_commit("docs(readme): clarify installation steps")
        self.assertEqual(docs_info["bump"], "none")

        ci_info = self.release.classify_commit("ci(release): add rolling release PR workflow")
        self.assertEqual(ci_info["bump"], "none")

        rel_info = self.release.classify_commit("chore(release): v0.2.1")
        self.assertEqual(rel_info["bump"], "none")
        self.assertEqual(rel_info["category"], "ignored")

        unprefixed_runtime = self.release.classify_commit(
            "Update skill prompt", touched_plugin_runtime=True
        )
        self.assertEqual(unprefixed_runtime["bump"], "patch")
        self.assertEqual(unprefixed_runtime["category"], "other_shipped")

        unprefixed_docs = self.release.classify_commit(
            "Typo in notes", touched_plugin_runtime=False
        )
        self.assertEqual(unprefixed_docs["bump"], "none")

    def test_changelog_insert_prepend_and_idempotent_replace(self):
        with tempfile.TemporaryDirectory() as tmp:
            cl = pathlib.Path(tmp) / "CHANGELOG.md"
            self.release.update_changelog(cl, "0.2.1", "### Bug Fixes & Improvements\n- **hooks:** fix A", "2026-12-18")
            first_notes = self.release.extract_changelog_notes(cl, "0.2.1")
            self.assertIn("fix A", first_notes)

            # Replacing same version updates in place without duplicating headings
            self.release.update_changelog(
                cl,
                "0.2.1",
                "### Bug Fixes & Improvements\n- **hooks:** fix A\n- **plugin:** fix B",
                "2026-12-18",
            )
            content = cl.read_text(encoding="utf-8")
            self.assertEqual(content.count("## [v0.2.1]"), 1)
            self.assertIn("fix B", self.release.extract_changelog_notes(cl, "0.2.1"))

            # Adding newer version prepends above 0.2.1
            self.release.update_changelog(cl, "0.3.0", "### Features\n- **skills:** new skill", "2026-12-19")
            content2 = cl.read_text(encoding="utf-8")
            self.assertLess(content2.index("## [v0.3.0]"), content2.index("## [v0.2.1]"))
            self.assertIn("new skill", self.release.extract_changelog_notes(cl, "0.3.0"))
            self.assertIn("fix B", self.release.extract_changelog_notes(cl, "0.2.1"))

    def test_sync_ui_version_badge(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = pathlib.Path(tmp)
            ui_file = tmp_path / "ui" / "views" / "pm-command-center.html"
            ui_file.parent.mkdir(parents=True, exist_ok=True)
            ui_file.write_text(
                '<span id="app-version-badge" class="badge">v0.2.0</span>\n',
                encoding="utf-8",
            )
            self.exporter.sync_ui_version_badge(tmp_path, "0.2.1")
            self.assertIn(">v0.2.1</span>", ui_file.read_text(encoding="utf-8"))

    def test_end_to_end_git_release_lifecycle(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = pathlib.Path(tmp)

            def git(*args: str) -> None:
                subprocess.run(["git", *args], cwd=str(repo), check=True, capture_output=True, text=True)

            git("init")
            git("config", "user.name", "Test Bot")
            git("config", "user.email", "test@example.com")

            (repo / "VERSION").write_text("0.2.0\n", encoding="utf-8")
            (repo / "README.md").write_text("# Test\n", encoding="utf-8")
            git("add", ".")
            git("commit", "-m", "chore(release): v0.2.0")
            git("tag", "-a", "v0.2.0", "-m", "Release v0.2.0")

            # Initial state: tagged, no new commits -> no release needed
            self.assertFalse(self.release.check_release_commit(repo)["needs_tag"])
            plan0 = self.release.plan_release(repo)
            self.assertFalse(plan0["should_release"])
            self.assertEqual(plan0["next_version"], "0.2.0")

            # Docs-only commit -> still no release needed
            (repo / "README.md").write_text("# Test updated\n", encoding="utf-8")
            git("add", "README.md")
            git("commit", "-m", "docs(readme): clarify usage")
            self.assertFalse(self.release.plan_release(repo)["should_release"])

            # Fix commit -> patch bump to 0.2.1
            (repo / "fix.txt").write_text("fixed\n", encoding="utf-8")
            git("add", "fix.txt")
            git("commit", "-m", "fix(hooks): resolve Stop hook schema issue")
            plan_patch = self.release.plan_release(repo)
            self.assertTrue(plan_patch["should_release"])
            self.assertEqual(plan_patch["bump"], "patch")
            self.assertEqual(plan_patch["next_version"], "0.2.1")

            # Feature commit -> rolling release upgrades to minor bump 0.3.0
            (repo / "feat.txt").write_text("feature\n", encoding="utf-8")
            git("add", "feat.txt")
            git("commit", "-m", "feat(skills): add release skill")
            plan_minor = self.release.plan_release(repo)
            self.assertTrue(plan_minor["should_release"])
            self.assertEqual(plan_minor["bump"], "minor")
            self.assertEqual(plan_minor["next_version"], "0.3.0")
            self.assertIn("### Features", plan_minor["notes"])
            self.assertIn("### Bug Fixes & Improvements", plan_minor["notes"])

            # Apply release (simulating Release PR commit merged to main)
            applied = self.release.apply_release(repo, skip_export=True, skip_validate=True)
            self.assertEqual(applied["next_version"], "0.3.0")
            self.assertEqual((repo / "VERSION").read_text(encoding="utf-8").strip(), "0.3.0")
            git("add", "VERSION", "CHANGELOG.md")
            git("commit", "-m", "chore(release): v0.3.0")

            # Post-merge check: VERSION 0.3.0 lacks tag v0.3.0 -> needs_tag True
            check = self.release.check_release_commit(repo)
            self.assertTrue(check["needs_tag"])
            self.assertEqual(check["tag"], "v0.3.0")

            # Notes extraction matches CHANGELOG.md
            extracted = self.release.extract_changelog_notes(repo / "CHANGELOG.md", "0.3.0")
            self.assertIn("add release skill", extracted)
            self.assertIn("resolve Stop hook schema issue", extracted)

    def test_release_workflow_yaml_contract(self):
        wf = PLUGIN_ROOT / ".github" / "workflows" / "release-pr.yml"
        self.assertTrue(wf.is_file(), "Missing .github/workflows/release-pr.yml")
        raw = wf.read_text(encoding="utf-8")
        self.assertIn("fetch-depth: 0", raw)
        self.assertIn("contents: write", raw)
        self.assertIn("pull-requests: write", raw)
        self.assertIn("scripts/release.py", raw)
        self.assertIn("release/next", raw)


if __name__ == "__main__":
    unittest.main()
