#!/usr/bin/env python3
"""
Regression test suite for IMP-08 Slice 8A-1 (Plugin Root vs. Workspace Root Decoupling):
  - scripts/_paths.py path resolution & precedence (--workspace > PM_SIDEKICK_WORKSPACE > cwd)
  - External workspace isolation for init-workspace.py and verify-context-gate.py
  - Zero unintended writes to PLUGIN_ROOT when operating against an external workspace
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

PLUGIN_ROOT = pathlib.Path(__file__).resolve().parent.parent


def _load_paths_module():
    spec = importlib.util.spec_from_file_location("_paths", PLUGIN_ROOT / "scripts" / "_paths.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


paths = _load_paths_module()


def _git_status(repo_root: pathlib.Path, *extra_paths: str) -> str:
    cmd = ["git", "status", "--porcelain"]
    if extra_paths:
        cmd.append("--")
        cmd.extend(extra_paths)
    proc = subprocess.run(
        cmd,
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout


def _populated_context_bodies() -> dict[str, str]:
    return {
        "product.md": (
            "# Product Vision & Metrics\n\n"
            "Acme Invoice Workspace helps finance teams reconcile multi-currency invoices, "
            "automate VAT validation, and export audit-ready monthly ledger packages across EU entities.\n"
        ),
        "discovery.md": (
            "# Continuous Discovery & Evidence\n\n"
            "## OUT-01: Reduce manual invoice reconciliation time by 40%\n"
            "- **OPP-01**: Finance controllers spent 3.5 hours weekly fixing CSV FX rounding errors "
            "across twelve customer discovery interviews in Q1.\n"
        ),
        "strategy-and-constraints.md": (
            "# Strategy & Hard Constraints\n\n"
            "All invoice exports must remain deterministic, support multi-tenant isolation, "
            "and preserve immutable ledger snapshots for seven years under EU audit retention rules.\n"
        ),
        "architecture.md": (
            "# Technical Architecture\n\n"
            "Stateless Python API service backed by PostgreSQL ledger tables, REST JSON endpoints, "
            "and deterministic background reconciliation workers.\n"
        ),
        "conventions.md": (
            "# Team Conventions\n\n"
            "Every deliverable references verified `.context/discovery.md` evidence and uses Gherkin "
            "Given-When-Then acceptance criteria for Scrum sprint readiness.\n"
        ),
        "decisions.md": (
            "# Product Decision Records\n\n"
            "## PDR-001: Adopt deterministic CSV and PDF invoice exports\n"
            "Selected strict schema versioning to guarantee reproducible quarterly finance audits.\n"
        ),
    }


class TestPathsHelper(unittest.TestCase):
    def test_get_plugin_root_points_to_repo_root(self):
        root = paths.get_plugin_root()
        self.assertTrue(root.is_absolute())
        self.assertEqual(root, PLUGIN_ROOT)
        self.assertTrue((root / "scripts").is_dir())
        self.assertTrue((root / "templates").is_dir())
        self.assertTrue((root / "dist").is_dir())

    def test_get_workspace_dir_precedence(self):
        with tempfile.TemporaryDirectory() as cli_tmp, \
             tempfile.TemporaryDirectory() as env_tmp, \
             tempfile.TemporaryDirectory() as cwd_tmp:
            cli_dir = pathlib.Path(cli_tmp).resolve()
            env_dir = pathlib.Path(env_tmp).resolve()
            cwd_dir = pathlib.Path(cwd_tmp).resolve()

            # 1. cli_arg overrides PM_SIDEKICK_WORKSPACE and cwd
            with mock.patch.dict(os.environ, {"PM_SIDEKICK_WORKSPACE": str(env_dir)}, clear=False), \
                 mock.patch.object(pathlib.Path, "cwd", return_value=cwd_dir):
                self.assertEqual(paths.get_workspace_dir(str(cli_dir)), cli_dir)

            # 2. PM_SIDEKICK_WORKSPACE overrides cwd when cli_arg is None or blank
            with mock.patch.dict(os.environ, {"PM_SIDEKICK_WORKSPACE": str(env_dir)}, clear=False), \
                 mock.patch.object(pathlib.Path, "cwd", return_value=cwd_dir):
                self.assertEqual(paths.get_workspace_dir(None), env_dir)
                self.assertEqual(paths.get_workspace_dir("   "), env_dir)

            # 3. Falls back to cwd when both cli_arg and PM_SIDEKICK_WORKSPACE are unset
            clean_env = {k: v for k, v in os.environ.items() if k != "PM_SIDEKICK_WORKSPACE"}
            with mock.patch.dict(os.environ, clean_env, clear=True), \
                 mock.patch.object(pathlib.Path, "cwd", return_value=cwd_dir):
                self.assertEqual(paths.get_workspace_dir(None), cwd_dir)

    def test_get_plugin_data_dir_precedence(self):
        with tempfile.TemporaryDirectory() as tmp:
            custom_data = pathlib.Path(tmp).resolve()
            with mock.patch.dict(os.environ, {"PLUGIN_DATA": str(custom_data)}, clear=False):
                self.assertEqual(paths.get_plugin_data_dir(), custom_data)

            clean_env = {k: v for k, v in os.environ.items() if k != "PLUGIN_DATA"}
            with mock.patch.dict(os.environ, clean_env, clear=True):
                self.assertEqual(paths.get_plugin_data_dir(), (pathlib.Path.home() / ".ai-pm-sidekick").resolve())

    def test_add_workspace_arg_registers_optional_flag(self):
        parser = argparse.ArgumentParser()
        paths.add_workspace_arg(parser)

        default_args = parser.parse_args([])
        self.assertIsNone(default_args.workspace)

        explicit_args = parser.parse_args(["--workspace", "/tmp/example-ws"])
        self.assertEqual(explicit_args.workspace, "/tmp/example-ws")


class TestExternalWorkspaceIsolation(unittest.TestCase):
    def test_external_workspace_init_and_gate_lifecycle_without_plugin_writes(self):
        status_before = _git_status(PLUGIN_ROOT)
        self.assertEqual(_git_status(PLUGIN_ROOT, ".context", "BACKLOG.md"), "")

        with tempfile.TemporaryDirectory() as tmp:
            ws_dir = pathlib.Path(tmp).resolve()
            self.assertFalse(ws_dir.is_relative_to(PLUGIN_ROOT))

            env_clean = {k: v for k, v in os.environ.items() if k != "PM_SIDEKICK_WORKSPACE"}

            # 1. Initialize external workspace via CLI --workspace
            init_proc = subprocess.run(
                [sys.executable, str(PLUGIN_ROOT / "scripts" / "init-workspace.py"), "--workspace", str(ws_dir), "--no-gui"],
                cwd=str(PLUGIN_ROOT),
                env=env_clean,
                capture_output=True,
                text=True,
            )
            self.assertEqual(init_proc.returncode, 0, init_proc.stdout + init_proc.stderr)

            self.assertTrue((ws_dir / ".context" / "product.md").is_file())
            self.assertTrue((ws_dir / ".context" / "harness-config.yaml").is_file())
            self.assertTrue((ws_dir / "docs").is_dir())
            self.assertTrue((ws_dir / "mockups").is_dir())
            self.assertTrue((ws_dir / "BACKLOG.md").is_file())
            self.assertFalse((ws_dir / "dist").exists())
            self.assertFalse((ws_dir / "skills").exists())

            # 2. Gate blocks create-prd on uninitialized starter context (exit 2)
            block_proc = subprocess.run(
                [
                    sys.executable,
                    str(PLUGIN_ROOT / "scripts" / "verify-context-gate.py"),
                    "--workspace",
                    str(ws_dir),
                    "--mode",
                    "pre-skill",
                    "--skill",
                    "create-prd",
                ],
                cwd=str(PLUGIN_ROOT),
                env=env_clean,
                capture_output=True,
                text=True,
            )
            self.assertEqual(block_proc.returncode, 2, block_proc.stdout + block_proc.stderr)
            block_payload = json.loads(block_proc.stdout)
            self.assertEqual(block_payload["decision"], "block")

            # 3. Populate required .context/ files in external workspace
            for filename, body in _populated_context_bodies().items():
                (ws_dir / ".context" / filename).write_text(body, encoding="utf-8")

            # 4. Re-run gate -> allow (exit 0)
            allow_proc = subprocess.run(
                [
                    sys.executable,
                    str(PLUGIN_ROOT / "scripts" / "verify-context-gate.py"),
                    "--workspace",
                    str(ws_dir),
                    "--mode",
                    "pre-skill",
                    "--skill",
                    "create-prd",
                ],
                cwd=str(PLUGIN_ROOT),
                env=env_clean,
                capture_output=True,
                text=True,
            )
            self.assertEqual(allow_proc.returncode, 0, allow_proc.stdout + allow_proc.stderr)
            allow_payload = json.loads(allow_proc.stdout)
            self.assertEqual(allow_payload["decision"], "allow")

            # 5. Verify verify-stop and post-turn resolve relative artifact inside WORKSPACE_DIR
            prd_file = ws_dir / "docs" / "sample-prd.md"
            prd_file.write_text(
                "# Invoice Export PRD\n\n"
                "## Problem Statement\n"
                "Addresses `OPP-01` (`OUT-01`) from `.context/discovery.md`.\n\n"
                "## Functional Requirements\n"
                "- **FR-01**: Export deterministic VAT breakdown CSV and PDF reports.\n",
                encoding="utf-8",
            )

            stop_proc = subprocess.run(
                [
                    sys.executable,
                    str(PLUGIN_ROOT / "scripts" / "verify-context-gate.py"),
                    "--workspace",
                    str(ws_dir),
                    "--mode",
                    "verify-stop",
                    "--artifact",
                    "docs/sample-prd.md",
                ],
                cwd=str(PLUGIN_ROOT),
                env=env_clean,
                capture_output=True,
                text=True,
            )
            self.assertEqual(stop_proc.returncode, 0, stop_proc.stdout + stop_proc.stderr)
            self.assertEqual(json.loads(stop_proc.stdout)["decision"], "allow")

            post_proc = subprocess.run(
                [
                    sys.executable,
                    str(PLUGIN_ROOT / "scripts" / "verify-context-gate.py"),
                    "--workspace",
                    str(ws_dir),
                    "--mode",
                    "post-turn",
                ],
                cwd=str(PLUGIN_ROOT),
                env=env_clean,
                capture_output=True,
                text=True,
            )
            self.assertEqual(post_proc.returncode, 0, post_proc.stdout + post_proc.stderr)
            post_payload = json.loads(post_proc.stdout)
            self.assertEqual(post_payload["decision"], "allow")
            self.assertIn("docs/sample-prd.md", post_payload["checked_artifacts"])

            # 6. check-repo without --workspace still inspects PLUGIN_ROOT even if PM_SIDEKICK_WORKSPACE is set
            env_with_ws = {**env_clean, "PM_SIDEKICK_WORKSPACE": str(ws_dir)}
            repo_proc = subprocess.run(
                [
                    sys.executable,
                    str(PLUGIN_ROOT / "scripts" / "verify-context-gate.py"),
                    "--mode",
                    "check-repo",
                ],
                cwd=str(ws_dir),
                env=env_with_ws,
                capture_output=True,
                text=True,
            )
            self.assertEqual(repo_proc.returncode, 0, repo_proc.stdout + repo_proc.stderr)
            self.assertEqual(json.loads(repo_proc.stdout)["decision"], "allow")

        status_after = _git_status(PLUGIN_ROOT)
        self.assertEqual(status_after, status_before)
        self.assertEqual(_git_status(PLUGIN_ROOT, ".context", "BACKLOG.md"), "")

    def test_init_workspace_supports_env_var_and_legacy_target_dir(self):
        status_before = _git_status(PLUGIN_ROOT)
        with tempfile.TemporaryDirectory() as env_tmp, tempfile.TemporaryDirectory() as target_tmp:
            env_ws = pathlib.Path(env_tmp).resolve()
            target_ws = pathlib.Path(target_tmp).resolve()

            env_proc = subprocess.run(
                [sys.executable, str(PLUGIN_ROOT / "scripts" / "init-workspace.py"), "--no-gui"],
                cwd=str(PLUGIN_ROOT),
                env={**os.environ, "PM_SIDEKICK_WORKSPACE": str(env_ws)},
                capture_output=True,
                text=True,
            )
            self.assertEqual(env_proc.returncode, 0, env_proc.stdout + env_proc.stderr)
            self.assertTrue((env_ws / ".context" / "product.md").is_file())
            self.assertTrue((env_ws / "BACKLOG.md").is_file())

            clean_env = {k: v for k, v in os.environ.items() if k != "PM_SIDEKICK_WORKSPACE"}
            target_proc = subprocess.run(
                [
                    sys.executable,
                    str(PLUGIN_ROOT / "scripts" / "init-workspace.py"),
                    "--target-dir",
                    str(target_ws),
                    "--no-gui",
                ],
                cwd=str(PLUGIN_ROOT),
                env=clean_env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(target_proc.returncode, 0, target_proc.stdout + target_proc.stderr)
            self.assertTrue((target_ws / ".context" / "product.md").is_file())
            self.assertTrue((target_ws / "BACKLOG.md").is_file())

        self.assertEqual(_git_status(PLUGIN_ROOT), status_before)


if __name__ == "__main__":
    unittest.main()
