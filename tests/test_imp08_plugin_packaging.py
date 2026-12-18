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
import io
import json
import os
import pathlib
import re
import shutil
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


def _load_script_module(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, PLUGIN_ROOT / rel_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


paths = _load_paths_module()


def _snapshot_tree_bytes(root: pathlib.Path) -> dict[str, bytes]:
    if not root.exists():
        return {}
    return {
        str(p.relative_to(root)): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


class _MockSocket:
    def __init__(self, raw_request: bytes):
        self._rfile = io.BytesIO(raw_request)
        self._wfile = io.BytesIO()

    def makefile(self, mode: str, *args, **kwargs):
        if "r" in mode:
            return self._rfile
        return self._wfile

    def sendall(self, data: bytes):
        self._wfile.write(data)

    def close(self):
        pass


def _dispatch_ui_http(ui_mod, method: str, path: str, headers: dict | None = None, body: dict | None = None):
    hdrs = {"Host": f"127.0.0.1:{ui_mod.CURRENT_PORT}"}
    if headers:
        hdrs.update(headers)

    body_bytes = b""
    if body is not None:
        body_bytes = json.dumps(body).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")
        hdrs["Content-Length"] = str(len(body_bytes))

    req_lines = [f"{method} {path} HTTP/1.1"]
    for k, v in hdrs.items():
        if v is not None:
            req_lines.append(f"{k}: {v}")
    raw_req = ("\r\n".join(req_lines) + "\r\n\r\n").encode("utf-8") + body_bytes

    sock = _MockSocket(raw_req)
    server_stub = mock.MagicMock()
    ui_mod.PMCommandCenterApiHandler(sock, ("127.0.0.1", 54321), server_stub)

    raw_resp = sock._wfile.getvalue()
    head_bytes, _, resp_body = raw_resp.partition(b"\r\n\r\n")
    head_lines = head_bytes.decode("iso-8859-1").split("\r\n")
    status_code = int(head_lines[0].split(" ")[1])
    resp_headers = {}
    for hl in head_lines[1:]:
        if ":" in hl:
            hk, hv = hl.split(":", 1)
            resp_headers[hk.strip().lower()] = hv.strip()
    return status_code, resp_headers, resp_body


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

    def test_external_workspace_manage_inbox_lifecycle_without_plugin_writes(self):
        status_before = _git_status(PLUGIN_ROOT)
        plugin_ctx_before = _snapshot_tree_bytes(PLUGIN_ROOT / ".context")
        inbox_mod = _load_script_module("manage_inbox_ext", "scripts/manage-inbox.py")

        with tempfile.TemporaryDirectory() as tmp:
            ws_dir = pathlib.Path(tmp).resolve()
            self.assertFalse(ws_dir.is_relative_to(PLUGIN_ROOT))
            env_clean = {k: v for k, v in os.environ.items() if k != "PM_SIDEKICK_WORKSPACE"}

            # 1. Initialize external workspace
            init_proc = subprocess.run(
                [sys.executable, str(PLUGIN_ROOT / "scripts" / "init-workspace.py"), "--workspace", str(ws_dir), "--no-gui"],
                cwd=str(PLUGIN_ROOT),
                env=env_clean,
                capture_output=True,
                text=True,
            )
            self.assertEqual(init_proc.returncode, 0, init_proc.stdout + init_proc.stderr)

            # 2. Stage a patch using CLI --workspace
            stage_proc = subprocess.run(
                [
                    sys.executable,
                    str(PLUGIN_ROOT / "scripts" / "manage-inbox.py"),
                    "--workspace",
                    str(ws_dir),
                    "--json",
                    "stage",
                    "--target",
                    ".context/decisions.md",
                    "--skill",
                    "validate-idea",
                    "--section",
                    "## 📚 Product Decision Records (PDRs)",
                    "--summary",
                    "External workspace PDR-901",
                    "--content",
                    "### PDR-901: External Workspace Isolation\n- **Date**: 2026-12-08\n- **Decision Taken**: Keep inbox in workspace.",
                ],
                cwd=str(PLUGIN_ROOT),
                env=env_clean,
                capture_output=True,
                text=True,
            )
            self.assertEqual(stage_proc.returncode, 0, stage_proc.stdout + stage_proc.stderr)
            staged = json.loads(stage_proc.stdout)
            self.assertTrue(staged["ok"])
            patch_path = pathlib.Path(staged["path"]).resolve()
            self.assertTrue(patch_path.is_file())
            self.assertTrue(patch_path.is_relative_to(ws_dir / ".context" / ".inbox"))

            # 3. Verify `list` (both --workspace before and after subcommand) and `status`
            for list_cmd in (
                [
                    sys.executable,
                    str(PLUGIN_ROOT / "scripts" / "manage-inbox.py"),
                    "--workspace",
                    str(ws_dir),
                    "--json",
                    "list",
                ],
                [
                    sys.executable,
                    str(PLUGIN_ROOT / "scripts" / "manage-inbox.py"),
                    "list",
                    "--workspace",
                    str(ws_dir),
                    "--json",
                ],
            ):
                list_proc = subprocess.run(
                    list_cmd,
                    cwd=str(PLUGIN_ROOT),
                    env=env_clean,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(list_proc.returncode, 0, list_proc.stdout + list_proc.stderr)
                list_payload = json.loads(list_proc.stdout)
                self.assertEqual(list_payload["count"], 1)
                self.assertEqual(list_payload["stale_count"], 0)
                self.assertEqual(list_payload["patches"][0]["patch_id"], staged["patch_id"])

            status_proc = subprocess.run(
                [
                    sys.executable,
                    str(PLUGIN_ROOT / "scripts" / "manage-inbox.py"),
                    "--workspace",
                    str(ws_dir),
                    "--json",
                    "status",
                ],
                cwd=str(PLUGIN_ROOT),
                env=env_clean,
                capture_output=True,
                text=True,
            )
            self.assertEqual(status_proc.returncode, 0, status_proc.stdout + status_proc.stderr)
            status_payload = json.loads(status_proc.stdout)
            self.assertEqual(pathlib.Path(status_payload["context_dir"]).resolve(), (ws_dir / ".context").resolve())
            self.assertEqual(status_payload["inbox"]["pending_count"], 1)

            # 4. Apply staged patch cleanly in external workspace
            apply_proc = subprocess.run(
                [
                    sys.executable,
                    str(PLUGIN_ROOT / "scripts" / "manage-inbox.py"),
                    "--workspace",
                    str(ws_dir),
                    "--json",
                    "apply",
                    staged["patch_id"],
                ],
                cwd=str(PLUGIN_ROOT),
                env=env_clean,
                capture_output=True,
                text=True,
            )
            self.assertEqual(apply_proc.returncode, 0, apply_proc.stdout + apply_proc.stderr)
            apply_payload = json.loads(apply_proc.stdout)
            self.assertTrue(apply_payload["ok"])
            self.assertEqual(apply_payload["status"], "applied")
            self.assertFalse(patch_path.exists())
            decisions_text = (ws_dir / ".context" / "decisions.md").read_text(encoding="utf-8")
            self.assertIn("PDR-901: External Workspace Isolation", decisions_text)

            # 5. Exercise library-level workspace_dir API without passing context_dir
            lib_staged = inbox_mod.stage_patch(
                target=".context/decisions.md",
                content="### PDR-902: Discardable Library Draft\n- **Decision Taken**: Test discard.",
                skill="validate-idea",
                target_section="## 📚 Product Decision Records (PDRs)",
                workspace_dir=ws_dir,
            )
            self.assertTrue(pathlib.Path(lib_staged["path"]).resolve().is_relative_to(ws_dir / ".context" / ".inbox"))
            self.assertEqual(len(inbox_mod.list_patches(workspace_dir=ws_dir)), 1)
            lib_status = inbox_mod.get_context_status(workspace_dir=ws_dir)
            self.assertEqual(pathlib.Path(lib_status["context_dir"]).resolve(), (ws_dir / ".context").resolve())
            discarded = inbox_mod.discard_patch(patch_ref=lib_staged["patch_id"], workspace_dir=ws_dir)
            self.assertEqual(discarded["status"], "discarded")
            self.assertEqual(len(inbox_mod.list_patches(workspace_dir=ws_dir)), 0)

        self.assertEqual(_snapshot_tree_bytes(PLUGIN_ROOT / ".context"), plugin_ctx_before)
        self.assertEqual(_git_status(PLUGIN_ROOT), status_before)

    def test_external_workspace_setup_mcp_status_and_export_without_plugin_writes(self):
        status_before = _git_status(PLUGIN_ROOT)

        with tempfile.TemporaryDirectory() as tmp:
            ws_dir = pathlib.Path(tmp).resolve()
            self.assertFalse(ws_dir.is_relative_to(PLUGIN_ROOT))
            env_clean = {
                k: v for k, v in os.environ.items()
                if k not in ("PM_SIDEKICK_WORKSPACE", "LINEAR_API_KEY")
            }

            # 1. --check on empty external workspace is read-only and succeeds
            check_empty = subprocess.run(
                [sys.executable, str(PLUGIN_ROOT / "scripts" / "setup-mcp.py"), "--workspace", str(ws_dir), "--check"],
                cwd=str(PLUGIN_ROOT),
                env=env_clean,
                capture_output=True,
                text=True,
            )
            self.assertEqual(check_empty.returncode, 0, check_empty.stdout + check_empty.stderr)
            self.assertIn("Checking MCP Environment Readiness", check_empty.stdout)
            self.assertIn("Not created yet", check_empty.stdout)
            self.assertEqual(list(ws_dir.iterdir()), [])

            # 2. Write .env in external workspace and generate configs strictly inside ws_dir
            secret_token = "lin_api_test_secret_999"
            (ws_dir / ".env").write_text(f"LINEAR_API_KEY={secret_token}\n", encoding="utf-8")

            export_proc = subprocess.run(
                [sys.executable, str(PLUGIN_ROOT / "scripts" / "setup-mcp.py"), "--workspace", str(ws_dir), "--target", "all"],
                cwd=str(PLUGIN_ROOT),
                env=env_clean,
                capture_output=True,
                text=True,
            )
            self.assertEqual(export_proc.returncode, 0, export_proc.stdout + export_proc.stderr)

            expected_files = (
                ws_dir / ".env.example",
                ws_dir / "mcp.json",
                ws_dir / ".agents" / "mcp.json",
                ws_dir / ".claude" / "mcp.json",
                ws_dir / ".cursor" / "mcp.json",
            )
            for fp in expected_files:
                self.assertTrue(fp.is_file(), f"Missing exported workspace file: {fp}")

            root_mcp_raw = (ws_dir / "mcp.json").read_text(encoding="utf-8")
            self.assertNotIn(secret_token, root_mcp_raw)
            root_mcp = json.loads(root_mcp_raw)
            servers = root_mcp.get("mcpServers", {})
            for tool_name in ("atlassian", "github", "linear", "figma", "miro", "notion", "stitch"):
                self.assertIn(tool_name, servers)
            self.assertEqual(servers["linear"]["env"]["LINEAR_API_KEY"], "${LINEAR_API_KEY}")

            # 3. Re-run --check against external workspace and confirm safe ${VAR} + Linear credential detection
            check_after = subprocess.run(
                [sys.executable, str(PLUGIN_ROOT / "scripts" / "setup-mcp.py"), "--workspace", str(ws_dir), "--check"],
                cwd=str(PLUGIN_ROOT),
                env=env_clean,
                capture_output=True,
                text=True,
            )
            self.assertEqual(check_after.returncode, 0, check_after.stdout + check_after.stderr)
            self.assertIn("Present (safe ${VAR} references)", check_after.stdout)
            self.assertIn("Linear", check_after.stdout)
            self.assertIn("All credentials configured", check_after.stdout)

        self.assertEqual(_git_status(PLUGIN_ROOT), status_before)

    def test_external_workspace_launch_ui_isolation_and_security_controls(self):
        status_before = _git_status(PLUGIN_ROOT)
        plugin_ctx_before = _snapshot_tree_bytes(PLUGIN_ROOT / ".context")
        ui_mod = _load_script_module("launch_ui_ext", "scripts/launch-ui.py")

        with tempfile.TemporaryDirectory() as tmp:
            ws_dir = pathlib.Path(tmp).resolve()
            self.assertFalse(ws_dir.is_relative_to(PLUGIN_ROOT))
            env_clean = {k: v for k, v in os.environ.items() if k != "PM_SIDEKICK_WORKSPACE"}

            # 1. Initialize external workspace and seed workspace-unique context & .env secret
            init_proc = subprocess.run(
                [sys.executable, str(PLUGIN_ROOT / "scripts" / "init-workspace.py"), "--workspace", str(ws_dir), "--no-gui"],
                cwd=str(PLUGIN_ROOT),
                env=env_clean,
                capture_output=True,
                text=True,
            )
            self.assertEqual(init_proc.returncode, 0, init_proc.stdout + init_proc.stderr)

            product_md = ws_dir / ".context" / "product.md"
            product_md.write_text(
                product_md.read_text(encoding="utf-8") + "\n\nEXT_WS_PRODUCT_MARKER_8A3\n",
                encoding="utf-8",
            )
            (ws_dir / ".env").write_text("LINEAR_API_KEY=lin_api_ui_ext_secret_123\n", encoding="utf-8")

            ui_mod.configure_workspace(ws_dir)
            self.assertEqual(ui_mod.PLUGIN_ROOT, PLUGIN_ROOT)
            self.assertEqual(ui_mod.WORKSPACE_DIR, ws_dir)
            auth = {"X-Sidekick-Token": ui_mod.SESSION_TOKEN}

            # 2. UI HTML and /api/manifest serve from PLUGIN_ROOT (even though ws_dir has no ui/ or dist/)
            self.assertFalse((ws_dir / "ui").exists())
            self.assertFalse((ws_dir / "dist").exists())

            st_html, _, raw_html = _dispatch_ui_http(ui_mod, "GET", "/")
            self.assertEqual(st_html, 200)
            self.assertIn(ui_mod.SESSION_TOKEN, raw_html.decode("utf-8"))

            st_man_noauth, _, _ = _dispatch_ui_http(ui_mod, "GET", "/api/manifest")
            self.assertEqual(st_man_noauth, 403)

            st_man, _, raw_man = _dispatch_ui_http(ui_mod, "GET", "/api/manifest", headers=auth)
            self.assertEqual(st_man, 200)
            manifest = json.loads(raw_man.decode("utf-8"))
            self.assertEqual(len(manifest["skills"]), 26)

            # 3. Settings & context APIs read/write strictly inside WORKSPACE_DIR
            st_set, _, raw_set = _dispatch_ui_http(ui_mod, "GET", "/api/user-settings", headers=auth)
            self.assertEqual(st_set, 200)
            settings_data = json.loads(raw_set.decode("utf-8"))
            self.assertEqual(pathlib.Path(settings_data["workspace_path"]).resolve(), ws_dir)
            self.assertTrue(settings_data["has_linear_token"])

            st_save_set, _, _ = _dispatch_ui_http(
                ui_mod,
                "POST",
                "/api/user-settings",
                headers=auth,
                body={"user_name": "External PM", "default_tier": "enterprise"},
            )
            self.assertEqual(st_save_set, 200)
            env_after = (ws_dir / ".env").read_text(encoding="utf-8")
            self.assertIn("USER_NAME=External PM", env_after)
            self.assertIn("LINEAR_API_KEY=lin_api_ui_ext_secret_123", env_after)
            cfg_after = (ws_dir / ".context" / "harness-config.yaml").read_text(encoding="utf-8")
            self.assertIn("default_tier: enterprise", cfg_after)
            self.assertIn("memory_governance:", cfg_after)

            st_ctx_f, _, raw_ctx_f = _dispatch_ui_http(ui_mod, "GET", "/api/context/product.md", headers=auth)
            self.assertEqual(st_ctx_f, 200)
            self.assertIn("EXT_WS_PRODUCT_MARKER_8A3", json.loads(raw_ctx_f.decode("utf-8"))["content"])

            st_comp, _, raw_comp = _dispatch_ui_http(
                ui_mod,
                "POST",
                "/api/compile-prompt",
                headers=auth,
                body={"skill_id": "create-prd", "tier": "standard", "user_input": "External UI test", "stage": "generate"},
            )
            self.assertEqual(st_comp, 200)
            comp_data = json.loads(raw_comp.decode("utf-8"))
            self.assertEqual(comp_data["template_path"], "templates/prd/standard.md")
            self.assertIn("EXT_WS_PRODUCT_MARKER_8A3", comp_data["user_prompt"])

            # 4. Inbox REST routes stage, list, apply, and discard strictly in ws_dir/.context/.inbox
            st_app, _, raw_app = _dispatch_ui_http(
                ui_mod,
                "POST",
                "/api/context-append",
                headers=auth,
                body={
                    "target_file": "decisions.md",
                    "entry": "### PDR-803: External Web UI Inbox\n- **Decision Taken**: Route UI patches to workspace inbox.",
                },
            )
            self.assertEqual(st_app, 200)
            app_data = json.loads(raw_app.decode("utf-8"))
            self.assertTrue(app_data["staged"])
            patch_id = app_data["patch_id"]

            st_in, _, raw_in = _dispatch_ui_http(ui_mod, "GET", "/api/inbox", headers=auth)
            self.assertEqual(st_in, 200)
            in_data = json.loads(raw_in.decode("utf-8"))
            self.assertEqual(in_data["count"], 1)
            self.assertEqual(in_data["patches"][0]["patch_id"], patch_id)
            self.assertTrue(pathlib.Path(in_data["patches"][0]["path"]).resolve().is_relative_to(ws_dir / ".context" / ".inbox"))

            st_apply, _, raw_apply = _dispatch_ui_http(
                ui_mod, "POST", "/api/inbox/apply", headers=auth, body={"patch_id": patch_id}
            )
            self.assertEqual(st_apply, 200)
            self.assertEqual(json.loads(raw_apply.decode("utf-8"))["remaining_count"], 0)
            self.assertIn("PDR-803: External Web UI Inbox", (ws_dir / ".context" / "decisions.md").read_text(encoding="utf-8"))

            st_app2, _, raw_app2 = _dispatch_ui_http(
                ui_mod,
                "POST",
                "/api/context-append",
                headers=auth,
                body={"target_file": "strategy-and-constraints.md", "entry": "Keep UI writes strictly scoped to workspace."},
            )
            self.assertEqual(st_app2, 200)
            patch_id2 = json.loads(raw_app2.decode("utf-8"))["patch_id"]

            st_disc, _, raw_disc = _dispatch_ui_http(
                ui_mod, "POST", "/api/inbox/discard", headers=auth, body={"patch_id": patch_id2}
            )
            self.assertEqual(st_disc, 200)
            self.assertEqual(json.loads(raw_disc.decode("utf-8"))["remaining_count"], 0)

            # 5. Deliverable writes & reads stay inside ws_dir/docs/
            st_art_save, _, raw_art_save = _dispatch_ui_http(
                ui_mod,
                "POST",
                "/api/artifacts",
                headers=auth,
                body={"filename": "external-spec.md", "content": "# External Spec\nSaved in workspace."},
            )
            self.assertEqual(st_art_save, 200)
            self.assertEqual(json.loads(raw_art_save.decode("utf-8"))["path"], "docs/external-spec.md")
            self.assertTrue((ws_dir / "docs" / "external-spec.md").is_file())

            st_art_get, _, raw_art_get = _dispatch_ui_http(
                ui_mod, "GET", "/api/artifact-content?file=docs/external-spec.md", headers=auth
            )
            self.assertEqual(st_art_get, 200)
            self.assertIn("Saved in workspace.", json.loads(raw_art_get.decode("utf-8"))["content"])

            # 6. IMP-01 security controls remain strictly enforced when WORKSPACE_DIR != PLUGIN_ROOT
            for blocked_get in ("/.env", "/.context/product.md", "/../.env", "/docs/../.env", "/mcp.json"):
                st_b, _, _ = _dispatch_ui_http(ui_mod, "GET", blocked_get)
                self.assertEqual(st_b, 403, f"Expected 403 for GET {blocked_get}")

            for blocked_art in (".env", "../.env", ".context/product.md", "mcp.json"):
                st_ba, _, _ = _dispatch_ui_http(ui_mod, "GET", f"/api/artifact-content?file={blocked_art}", headers=auth)
                self.assertEqual(st_ba, 403, f"Expected 403 for artifact-content?file={blocked_art}")

            for bad_write in ("../evil.md", ".env"):
                st_bw, _, _ = _dispatch_ui_http(
                    ui_mod, "POST", "/api/artifacts", headers=auth, body={"path": bad_write, "content": "nope"}
                )
                self.assertEqual(st_bw, 403, f"Expected 403 for POST /api/artifacts {bad_write}")

            st_ro_skill, _, _ = _dispatch_ui_http(
                ui_mod, "POST", "/api/skill-content", headers=auth, body={"skill": "create-prd", "content": "tamper"}
            )
            self.assertEqual(st_ro_skill, 403)

            st_miss_static, _, _ = _dispatch_ui_http(ui_mod, "GET", "/docs/missing-from-workspace.md")
            self.assertEqual(st_miss_static, 404)

            st_miss_art, _, _ = _dispatch_ui_http(
                ui_mod, "GET", "/api/artifact-content?file=docs/missing-from-workspace.md", headers=auth
            )
            self.assertEqual(st_miss_art, 404)

            # 7. Smoke-test scripts/gui-run wrapper from external workspace cwd
            gui_help = subprocess.run(
                [str(PLUGIN_ROOT / "scripts" / "gui-run"), "--help"],
                cwd=str(ws_dir),
                env=env_clean,
                capture_output=True,
                text=True,
            )
            self.assertEqual(gui_help.returncode, 0, gui_help.stdout + gui_help.stderr)
            self.assertIn("--workspace", gui_help.stdout)

        self.assertEqual(_snapshot_tree_bytes(PLUGIN_ROOT / ".context"), plugin_ctx_before)
        self.assertEqual(_git_status(PLUGIN_ROOT), status_before)


class TestMultiProviderPluginManifests(unittest.TestCase):
    @staticmethod
    def _seed_manifest_validation_fixture(tmp_root: pathlib.Path, manifest_paths: tuple[str, ...]) -> None:
        (tmp_root / "assets").mkdir(parents=True, exist_ok=True)
        shutil.copy2(PLUGIN_ROOT / "assets" / "logo.svg", tmp_root / "assets" / "logo.svg")
        (tmp_root / "skills").mkdir(parents=True, exist_ok=True)
        shutil.copy2(PLUGIN_ROOT / "mcp.json", tmp_root / "mcp.json")
        claude_agents_dst = tmp_root / ".claude" / "agents"
        claude_agents_dst.mkdir(parents=True, exist_ok=True)
        for agent_md in sorted((PLUGIN_ROOT / ".claude" / "agents").glob("*.md")):
            shutil.copy2(agent_md, claude_agents_dst / agent_md.name)
        for rel in (*manifest_paths, "mcp_config.json", "hooks.json", ".claude/hooks.json", ".cursor/hooks.json"):
            dest = tmp_root / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(PLUGIN_ROOT / rel, dest)

    def test_plugin_metadata_and_generated_manifests_schema_and_version_parity(self):
        exporter = _load_script_module("exporter_imp08", "scripts/export-skills.py")
        meta = exporter.PLUGIN_METADATA
        self.assertEqual(meta["name"], "ai-pm-sidekick")
        self.assertEqual(meta["displayName"], "AI PM Sidekick")
        expected_version = (PLUGIN_ROOT / "VERSION").read_text(encoding="utf-8").strip()
        self.assertRegex(expected_version, r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")
        self.assertEqual(meta["version"], expected_version)
        self.assertEqual(meta["license"], "MIT")
        self.assertEqual(meta["repository"], "https://github.com/abjsyn/ai-pm-sidekick")
        self.assertEqual(meta["logo"], "assets/logo.svg")
        self.assertGreaterEqual(len(meta["description"]), 120)
        self.assertLessEqual(len(meta["description"]), 160)
        self.assertTrue((PLUGIN_ROOT / meta["logo"]).is_file())

        manifest_paths = (
            "plugin.json",
            ".antigravity-plugin/plugin.json",
            ".claude-plugin/plugin.json",
            ".claude-plugin/marketplace.json",
            ".cursor-plugin/plugin.json",
        )
        parsed = {}
        for rel in (*manifest_paths, "mcp_config.json", "hooks.json", ".claude/hooks.json", ".cursor/hooks.json"):
            fp = PLUGIN_ROOT / rel
            self.assertTrue(fp.is_file(), f"Missing generated manifest: {rel}")
            raw = fp.read_text(encoding="utf-8")
            self.assertNotIn("/home/", raw)
            self.assertNotIn("/Users/", raw)
            self.assertNotIn(str(PLUGIN_ROOT), raw)
            self.assertIsNone(re.search(r"[A-Za-z]:\\\\", raw))
            parsed[rel] = json.loads(raw)

        for rel in manifest_paths:
            self.assertEqual(parsed[rel]["name"], meta["name"], f"name mismatch in {rel}")
            self.assertEqual(parsed[rel]["version"], meta["version"], f"version mismatch in {rel}")

        self.assertEqual(
            parsed["plugin.json"]["$schema"],
            "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json",
        )

        agy = parsed[".antigravity-plugin/plugin.json"]
        self.assertEqual(agy["$schema"], "https://antigravity.google/schemas/v1/plugin.json")
        self.assertEqual(agy["displayName"], meta["displayName"])
        self.assertEqual(agy["logo"], meta["logo"])
        self.assertEqual(agy["mcpConfig"], "mcp_config.json")
        self.assertEqual(agy["hooks"], "hooks.json")
        self.assertEqual(len(agy["suggestedPrompts"]), 3)
        for prompt, prefix in zip(agy["suggestedPrompts"], ("/pm-navigator", "/validate-idea", "/create-prd")):
            self.assertTrue(prompt.startswith(prefix), f"Prompt {prompt!r} did not start with {prefix!r}")

        mkt = parsed[".claude-plugin/marketplace.json"]
        self.assertEqual(mkt["plugins"][0]["source"], "./")
        self.assertNotIn("version", mkt["plugins"][0])

        cur = parsed[".cursor-plugin/plugin.json"]
        self.assertEqual(cur["skills"], "skills/")
        self.assertEqual(cur["agents"], "agents/")
        self.assertEqual(cur["rules"], ".cursor/rules/")
        self.assertEqual(cur["hooks"], ".cursor/hooks.json")
        self.assertEqual(cur["mcpServers"], "mcp.json")

        mcp_cfg = parsed["mcp_config.json"]
        self.assertIn("mcpServers", mcp_cfg)
        for srv_name, srv_cfg in mcp_cfg["mcpServers"].items():
            for env_k, env_v in (srv_cfg.get("env") or {}).items():
                self.assertRegex(
                    str(env_v),
                    r"^\$\{[A-Za-z_][A-Za-z0-9_]*\}$",
                    f"Non-placeholder value in mcp_config.json {srv_name}.{env_k}",
                )

        agy_hooks_cfg = parsed["hooks.json"]
        self.assertIn("pm-sidekick-gates", agy_hooks_cfg)
        self.assertIn("PreInvocation", agy_hooks_cfg["pm-sidekick-gates"])
        self.assertIn("Stop", agy_hooks_cfg["pm-sidekick-gates"])

        claude_hooks_cfg = parsed[".claude/hooks.json"]
        self.assertIn("UserPromptSubmit", claude_hooks_cfg["hooks"])
        self.assertIn("Stop", claude_hooks_cfg["hooks"])

        cursor_hooks_cfg = parsed[".cursor/hooks.json"]
        self.assertEqual(cursor_hooks_cfg["version"], 1)
        self.assertIn("beforeSubmitPrompt", cursor_hooks_cfg["hooks"])
        self.assertIn("stop", cursor_hooks_cfg["hooks"])

        # Negative test: version mismatch in one manifest is caught by validate_plugin_manifests
        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = pathlib.Path(tmp)
            self._seed_manifest_validation_fixture(tmp_root, manifest_paths)
            self.assertEqual(exporter.validate_plugin_manifests(tmp_root), [])

            cur_copy = json.loads((tmp_root / ".cursor-plugin" / "plugin.json").read_text(encoding="utf-8"))
            cur_copy["version"] = "9.9.9"
            (tmp_root / ".cursor-plugin" / "plugin.json").write_text(json.dumps(cur_copy), encoding="utf-8")
            errs = exporter.validate_plugin_manifests(tmp_root)
            self.assertTrue(any("version" in e.lower() for e in errs), errs)

    def test_claude_code_plugin_and_marketplace_schema_rules(self):
        exporter = _load_script_module("exporter_claude_schema", "scripts/export-skills.py")
        claude_p = json.loads((PLUGIN_ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        mkt = json.loads((PLUGIN_ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
        resolved_root = PLUGIN_ROOT.resolve()
        id_pattern = r"^[A-Za-z0-9][A-Za-z0-9._-]*$"

        # 1. agents field (if present) must contain './'-prefixed '.md' file paths existing on disk
        self.assertEqual(
            claude_p.get("agents"),
            [
                "./.claude/agents/discovery-synthesizer.md",
                "./.claude/agents/pm-critic.md",
            ],
        )
        if "agents" in claude_p:
            raw_agents = claude_p["agents"]
            agent_items = [raw_agents] if isinstance(raw_agents, str) else raw_agents
            self.assertIsInstance(agent_items, list)
            self.assertGreater(len(agent_items), 0)
            for item in agent_items:
                self.assertIsInstance(item, str)
                self.assertTrue(item.startswith("./"), f"Agent path must start with './': {item!r}")
                self.assertTrue(item.endswith(".md"), f"Agent path must end with '.md': {item!r}")
                self.assertNotIn("..", item.replace("\\", "/").split("/"))
                target = (PLUGIN_ROOT / item).resolve()
                self.assertTrue(target.is_relative_to(resolved_root))
                self.assertTrue(target.is_file(), f"Agent markdown file missing on disk: {item!r}")

        # 2. All path fields in .claude-plugin/plugin.json start with './', contain no '..', and exist on disk
        path_fields = ("skills", "agents", "commands", "hooks", "mcpServers", "outputStyles", "lspServers", "logo")
        for field in path_fields:
            if field not in claude_p:
                continue
            raw_val = claude_p[field]
            items = [raw_val] if isinstance(raw_val, str) else raw_val
            self.assertIsInstance(items, list)
            self.assertGreater(len(items), 0)
            for item in items:
                self.assertIsInstance(item, str)
                self.assertTrue(item.startswith("./"), f"{field} path must start with './': {item!r}")
                self.assertNotIn("..", item.replace("\\", "/").split("/"))
                target = (PLUGIN_ROOT / item).resolve()
                self.assertTrue(target.is_relative_to(resolved_root))
                self.assertTrue(target.exists(), f"{field} path does not exist on disk: {item!r}")

        self.assertEqual(claude_p["skills"], "./skills")
        self.assertTrue((PLUGIN_ROOT / claude_p["skills"]).is_dir())
        self.assertEqual(claude_p["hooks"], "./.claude/hooks.json")
        self.assertIn(claude_p["mcpServers"], ("./mcp.json", "./.claude/mcp.json"))
        self.assertNotIn("commands", claude_p)

        # 3. marketplace.json ID format, alignment with plugin.json, source containment, no version/strict conflicts
        self.assertRegex(claude_p["name"], id_pattern)
        self.assertRegex(mkt["name"], id_pattern)
        self.assertNotIn("..", mkt["name"])
        self.assertIsInstance(mkt.get("plugins"), list)
        self.assertGreaterEqual(len(mkt["plugins"]), 1)

        entry_component_keys = ("commands", "agents", "skills", "hooks", "outputStyles", "themes")
        for entry in mkt["plugins"]:
            self.assertRegex(entry["name"], id_pattern)
            self.assertNotIn("..", entry["name"])
            self.assertEqual(entry["name"], claude_p["name"])
            if isinstance(entry.get("source"), str):
                src = entry["source"]
                self.assertTrue(src.startswith("./"))
                self.assertNotIn("..", src.replace("\\", "/").split("/"))
                src_dir = (PLUGIN_ROOT / src).resolve()
                self.assertTrue(src_dir.is_relative_to(resolved_root))
                self.assertTrue(src_dir.is_dir())
            self.assertNotIn("version", entry)
            if entry.get("strict") is False:
                for comp_key in entry_component_keys:
                    self.assertNotIn(comp_key, entry)

        # 4. Negative schema checks via validate_plugin_manifests
        manifest_paths = (
            "plugin.json",
            ".antigravity-plugin/plugin.json",
            ".claude-plugin/plugin.json",
            ".claude-plugin/marketplace.json",
            ".cursor-plugin/plugin.json",
        )
        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = pathlib.Path(tmp)
            self._seed_manifest_validation_fixture(tmp_root, manifest_paths)
            claude_p_path = tmp_root / ".claude-plugin" / "plugin.json"
            mkt_path = tmp_root / ".claude-plugin" / "marketplace.json"

            # Reject directory path in 'agents'
            bad_agents = json.loads(claude_p_path.read_text(encoding="utf-8"))
            bad_agents["agents"] = "./.claude/agents"
            claude_p_path.write_text(json.dumps(bad_agents), encoding="utf-8")
            errs_agents = exporter.validate_plugin_manifests(tmp_root)
            self.assertTrue(any("agents" in e and ".md" in e for e in errs_agents), errs_agents)

            # Reject traversal or missing './' prefix
            bad_prefix = dict(claude_p, skills="skills")
            claude_p_path.write_text(json.dumps(bad_prefix), encoding="utf-8")
            errs_prefix = exporter.validate_plugin_manifests(tmp_root)
            self.assertTrue(any("start with './'" in e for e in errs_prefix), errs_prefix)
            claude_p_path.write_text(json.dumps(claude_p), encoding="utf-8")

            # Reject conflicting/duplicate version in marketplace.json entry
            bad_ver_mkt = json.loads(mkt_path.read_text(encoding="utf-8"))
            bad_ver_mkt["plugins"][0]["version"] = "9.9.9"
            mkt_path.write_text(json.dumps(bad_ver_mkt), encoding="utf-8")
            errs_mkt_ver = exporter.validate_plugin_manifests(tmp_root)
            self.assertTrue(any("conflicts" in e for e in errs_mkt_ver), errs_mkt_ver)

            # Reject strict: false alongside component fields when plugin.json exists
            bad_strict_mkt = json.loads(json.dumps(mkt))
            bad_strict_mkt["plugins"][0]["strict"] = False
            bad_strict_mkt["plugins"][0]["skills"] = ["./skills"]
            mkt_path.write_text(json.dumps(bad_strict_mkt), encoding="utf-8")
            errs_strict = exporter.validate_plugin_manifests(tmp_root)
            self.assertTrue(any("strict: false" in e for e in errs_strict), errs_strict)

    def test_claude_cli_plugin_validate_if_available(self):
        claude_bin = shutil.which("claude")
        if not claude_bin:
            self.skipTest("claude CLI is not installed in PATH")
        proc = subprocess.run(
            [claude_bin, "plugin", "validate", "."],
            cwd=str(PLUGIN_ROOT),
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_export_skills_validate_cli_passes(self):
        proc = subprocess.run(
            [sys.executable, str(PLUGIN_ROOT / "scripts" / "export-skills.py"), "--validate"],
            cwd=str(PLUGIN_ROOT),
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("Checking Multi-Provider Plugin Manifests", proc.stdout)
        self.assertIn("Checking Executable Script Permissions (0755)", proc.stdout)


class TestMultiRuntimeLifecycleHooks(unittest.TestCase):
    """End-to-end subprocess tests for Claude Code, Antigravity (AGY), and Cursor lifecycle hooks."""

    @staticmethod
    def _clean_env() -> dict[str, str]:
        return {
            k: v
            for k, v in os.environ.items()
            if k not in ("PM_SIDEKICK_WORKSPACE", "CLAUDE_PLUGIN_ROOT", "CURSOR_PLUGIN_ROOT", "PLUGIN_ROOT")
        }

    def _run_gate(self, args: list[str], stdin_payload: dict | None = None, extra_env: dict[str, str] | None = None):
        env = self._clean_env()
        if extra_env:
            env.update(extra_env)
        stdin_text = json.dumps(stdin_payload) if stdin_payload is not None else ""
        return subprocess.run(
            [sys.executable, str(PLUGIN_ROOT / "scripts" / "verify-context-gate.py"), *args],
            cwd=str(PLUGIN_ROOT),  # simulate plugin hook executing from plugin root, not user workspace
            env=env,
            input=stdin_text,
            capture_output=True,
            text=True,
        )

    def _setup_workspace(self, tmp_path: pathlib.Path, populated: bool = True) -> pathlib.Path:
        ws = tmp_path / "user-project"
        (ws / ".context").mkdir(parents=True)
        (ws / "docs").mkdir(parents=True)
        (ws / ".context" / "harness-config.yaml").write_text(
            "mode: standalone\ndefault_tier: standard\noperating_model: scrum\n",
            encoding="utf-8",
        )
        if populated:
            _populate_context(ws / ".context")
        else:
            (ws / ".context" / "product.md").write_text(
                "<!-- CONTEXT_STATUS: UNINITIALIZED -->\n# Product\n",
                encoding="utf-8",
            )
        return ws

    def test_claude_code_stop_and_prompt_hooks_strict_schema_and_loop_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = self._setup_workspace(pathlib.Path(tmp), populated=False)

            # 1. UserPromptSubmit blocks uninitialized workspace and approves non-gated prompt
            p_blk = self._run_gate(
                ["--mode", "hook", "--runtime", "claude"],
                stdin_payload={"hook_event_name": "UserPromptSubmit", "cwd": str(ws), "prompt": "/create-prd checkout"},
            )
            self.assertEqual(p_blk.returncode, 0, p_blk.stderr)
            p_blk_json = json.loads(p_blk.stdout)
            self.assertEqual(p_blk_json["decision"], "block")
            self.assertIn("create-prd", p_blk_json["reason"])

            p_ok = self._run_gate(
                ["--mode", "hook", "--runtime", "claude"],
                stdin_payload={"hook_event_name": "UserPromptSubmit", "cwd": str(ws), "prompt": "hello"},
            )
            self.assertEqual(p_ok.returncode, 0, p_ok.stderr)
            self.assertEqual(json.loads(p_ok.stdout), {"decision": "approve"})

            # 2. Stop hook pass -> {} with exit 0 (never "allow", no extra non-schema keys)
            (ws / "docs" / "clean_prd.md").write_text(
                "# Clean PRD\n\n## Objective\nGrounded in `.context/discovery.md` (`OUT-01`).\n",
                encoding="utf-8",
            )
            s_ok = self._run_gate(
                ["--mode", "post-turn", "--runtime", "claude"],
                stdin_payload={"hook_event_name": "Stop", "cwd": str(ws), "stop_hook_active": False},
            )
            self.assertEqual(s_ok.returncode, 0, s_ok.stderr)
            s_ok_json = json.loads(s_ok.stdout)
            self.assertEqual(s_ok_json, {})
            self.assertNotIn("decision", s_ok_json)

            # 3. Auto-detection without --runtime also selects Claude schema from stdin Stop payload
            s_auto = self._run_gate(
                ["--mode", "post-turn"],
                stdin_payload={"hook_event_name": "Stop", "cwd": str(ws), "stop_hook_active": False},
            )
            self.assertEqual(s_auto.returncode, 0, s_auto.stderr)
            self.assertEqual(json.loads(s_auto.stdout), {})

            # 4. Stop hook block -> {"decision": "block", "reason": "..."} with exit 0 (NOT exit 2)
            (ws / "docs" / "draft_prd.md").write_text("# Draft PRD\n\nOwner: [TBD]\n", encoding="utf-8")
            s_blk = self._run_gate(
                ["--mode", "post-turn", "--runtime", "claude"],
                stdin_payload={"hook_event_name": "Stop", "cwd": str(ws), "stop_hook_active": False},
            )
            self.assertEqual(s_blk.returncode, 0, s_blk.stderr)
            s_blk_json = json.loads(s_blk.stdout)
            self.assertEqual(set(s_blk_json.keys()), {"decision", "reason"})
            self.assertEqual(s_blk_json["decision"], "block")
            self.assertIn("[TBD]", s_blk_json["reason"])

            # 5. Infinite-loop guard: stop_hook_active=True allows stopping immediately
            s_loop = self._run_gate(
                ["--mode", "post-turn", "--runtime", "claude"],
                stdin_payload={"hook_event_name": "Stop", "cwd": str(ws), "stop_hook_active": True},
            )
            self.assertEqual(s_loop.returncode, 0, s_loop.stderr)
            self.assertEqual(json.loads(s_loop.stdout), {})

            # 6. Ceiling warning surfaces via standard systemMessage field on pass
            (ws / "docs" / "draft_prd.md").unlink()
            bloated = ["# Product Context"] + [f"- Fact {i}: real validated discovery insight." for i in range(320)]
            (ws / ".context" / "product.md").write_text("\n".join(bloated), encoding="utf-8")
            s_warn = self._run_gate(
                ["--mode", "post-turn", "--runtime", "claude"],
                stdin_payload={"hook_event_name": "Stop", "cwd": str(ws), "stop_hook_active": False},
            )
            self.assertEqual(s_warn.returncode, 0, s_warn.stderr)
            s_warn_json = json.loads(s_warn.stdout)
            self.assertEqual(set(s_warn_json.keys()), {"systemMessage"})
            self.assertIn("Context ceiling exceeded", s_warn_json["systemMessage"])

    def test_agy_preinvocation_and_stop_hooks_strict_protojson_and_guards(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = self._setup_workspace(pathlib.Path(tmp), populated=False)

            # 1. PreInvocation (invocationNum == 0) blocks uninitialized gated skill with strict protojson
            p_blk = self._run_gate(
                ["--mode", "hook", "--runtime", "agy"],
                stdin_payload={
                    "hookEventName": "PreInvocation",
                    "invocationNum": 0,
                    "cwd": str(ws),
                    "workspacePaths": [str(ws)],
                    "lastUserInput": "/create-prd billing",
                },
            )
            self.assertEqual(p_blk.returncode, 0, p_blk.stderr)
            p_blk_json = json.loads(p_blk.stdout)
            self.assertEqual(set(p_blk_json.keys()), {"injectSteps", "terminationBehavior"})
            self.assertEqual(p_blk_json["terminationBehavior"], "terminate")
            self.assertIn("create-prd", p_blk_json["injectSteps"][0]["errorMessage"]["userMessage"])

            # 2. PreInvocation debounces follow-up model calls (invocationNum > 0)
            p_debounced = self._run_gate(
                ["--mode", "hook", "--runtime", "agy"],
                stdin_payload={
                    "hookEventName": "PreInvocation",
                    "invocationNum": 1,
                    "cwd": str(ws),
                    "lastUserInput": "/create-prd billing",
                },
            )
            self.assertEqual(p_debounced.returncode, 0, p_debounced.stderr)
            self.assertEqual(json.loads(p_debounced.stdout), {})

            # 3. Stop hook pass -> {"decision": "allow"} with strict protojson keys
            (ws / "docs" / "clean_prd.md").write_text("# Clean PRD\n\n## Objective\nGrounded in `.context/discovery.md`.\n", encoding="utf-8")
            s_ok = self._run_gate(
                ["--mode", "post-turn", "--runtime", "agy"],
                stdin_payload={
                    "hookEventName": "Stop",
                    "workspacePaths": [str(ws)],
                    "continuationActive": False,
                    "terminationReason": "NO_TOOL_CALL",
                },
            )
            self.assertEqual(s_ok.returncode, 0, s_ok.stderr)
            self.assertEqual(json.loads(s_ok.stdout), {"decision": "allow"})

            # 4. Stop hook block -> {"decision": "continue", "reason": "..."} with strict protojson keys
            (ws / "docs" / "draft_prd.md").write_text("# Draft PRD\n\nDetails: TODO: fill later\n", encoding="utf-8")
            s_blk = self._run_gate(
                ["--mode", "post-turn", "--runtime", "agy"],
                stdin_payload={
                    "hookEventName": "Stop",
                    "cwd": str(ws),
                    "continuationActive": False,
                    "terminationReason": "NO_TOOL_CALL",
                },
            )
            self.assertEqual(s_blk.returncode, 0, s_blk.stderr)
            s_blk_json = json.loads(s_blk.stdout)
            self.assertEqual(set(s_blk_json.keys()), {"decision", "reason"})
            self.assertEqual(s_blk_json["decision"], "continue")
            self.assertIn("TODO:", s_blk_json["reason"])

            # 5. Stop hook guards: continuationActive=True and USER_CANCELED allow stop
            s_cont = self._run_gate(
                ["--mode", "post-turn", "--runtime", "agy"],
                stdin_payload={
                    "hookEventName": "Stop",
                    "cwd": str(ws),
                    "continuationActive": True,
                    "terminationReason": "NO_TOOL_CALL",
                },
            )
            self.assertEqual(s_cont.returncode, 0, s_cont.stderr)
            self.assertEqual(json.loads(s_cont.stdout), {"decision": "allow"})

            s_cancel = self._run_gate(
                ["--mode", "post-turn"],  # verify auto-detection via camelCase AGY payload
                stdin_payload={
                    "hookEventName": "Stop",
                    "cwd": str(ws),
                    "continuationActive": False,
                    "terminationReason": "USER_CANCELED",
                },
            )
            self.assertEqual(s_cancel.returncode, 0, s_cancel.stderr)
            self.assertEqual(json.loads(s_cancel.stdout), {"decision": "allow"})

    def test_cursor_before_submit_prompt_and_stop_hooks_and_guards(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = self._setup_workspace(pathlib.Path(tmp), populated=False)

            # 1. beforeSubmitPrompt blocks uninitialized gated skill and allows plain prompt
            p_blk = self._run_gate(
                ["--mode", "hook", "--runtime", "cursor"],
                stdin_payload={
                    "hook_event_name": "beforeSubmitPrompt",
                    "workspace_roots": [str(ws)],
                    "prompt": "/create-prd checkout",
                },
            )
            self.assertEqual(p_blk.returncode, 0, p_blk.stderr)
            p_blk_json = json.loads(p_blk.stdout)
            self.assertIs(p_blk_json["continue"], False)
            self.assertIn("create-prd", p_blk_json["user_message"])

            p_ok = self._run_gate(
                ["--mode", "hook", "--runtime", "cursor"],
                stdin_payload={
                    "hook_event_name": "beforeSubmitPrompt",
                    "workspace_roots": [str(ws)],
                    "prompt": "summarize README",
                },
            )
            self.assertEqual(p_ok.returncode, 0, p_ok.stderr)
            self.assertEqual(json.loads(p_ok.stdout), {"continue": True})

            # 2. stop pass -> {} with exit 0
            (ws / "docs" / "clean_prd.md").write_text("# Clean PRD\n\n## Objective\nGrounded in `.context/discovery.md`.\n", encoding="utf-8")
            s_ok = self._run_gate(
                ["--mode", "post-turn", "--runtime", "cursor"],
                stdin_payload={
                    "hook_event_name": "stop",
                    "workspace_roots": [str(ws)],
                    "status": "completed",
                    "loop_count": 0,
                },
            )
            self.assertEqual(s_ok.returncode, 0, s_ok.stderr)
            self.assertEqual(json.loads(s_ok.stdout), {})

            # 3. stop block -> {"followup_message": "..."} with exit 0
            (ws / "docs" / "draft_prd.md").write_text("# Draft PRD\n\nMetrics: ???\n", encoding="utf-8")
            s_blk = self._run_gate(
                ["--mode", "post-turn"],  # verify auto-detection via Cursor payload
                stdin_payload={
                    "hook_event_name": "stop",
                    "workspace_roots": [str(ws)],
                    "status": "completed",
                    "loop_count": 0,
                },
            )
            self.assertEqual(s_blk.returncode, 0, s_blk.stderr)
            s_blk_json = json.loads(s_blk.stdout)
            self.assertEqual(set(s_blk_json.keys()), {"followup_message"})
            self.assertIn("???", s_blk_json["followup_message"])

            # 4. stop guards: loop_count >= 1 and aborted status return {}
            s_loop = self._run_gate(
                ["--mode", "post-turn", "--runtime", "cursor"],
                stdin_payload={
                    "hook_event_name": "stop",
                    "workspace_roots": [str(ws)],
                    "status": "completed",
                    "loop_count": 1,
                },
            )
            self.assertEqual(s_loop.returncode, 0, s_loop.stderr)
            self.assertEqual(json.loads(s_loop.stdout), {})

            s_abort = self._run_gate(
                ["--mode", "post-turn", "--runtime", "cursor"],
                stdin_payload={
                    "hook_event_name": "stop",
                    "workspace_roots": [str(ws)],
                    "status": "aborted",
                    "loop_count": 0,
                },
            )
            self.assertEqual(s_abort.returncode, 0, s_abort.stderr)
            self.assertEqual(json.loads(s_abort.stdout), {})

    def test_claude_settings_json_registers_both_prompt_and_stop_hooks(self):
        settings = json.loads((PLUGIN_ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
        self.assertIn("UserPromptSubmit", settings["hooks"])
        self.assertIn("Stop", settings["hooks"])
        prompt_cmd = settings["hooks"]["UserPromptSubmit"][0]["hooks"][0]["command"]
        stop_cmd = settings["hooks"]["Stop"][0]["hooks"][0]["command"]
        self.assertIn("--mode hook --runtime claude", prompt_cmd)
        self.assertIn("--mode post-turn --runtime claude", stop_cmd)


if __name__ == "__main__":
    unittest.main()
