#!/usr/bin/env python3
"""
Regression test suite for IMP-01:
  - Local web server Host / Origin / X-Sidekick-Token CSRF protection (C1)
  - Dotfile (.env, .git) & arbitrary path blocking on static routes and /api/artifact-content (C1)
  - Opt-in --allow-unsafe-cli-exec CLI permission flag isolation (C1)
  - Non-destructive .env secret merging when UI submits empty or masked password inputs (C2a)
  - Lossless nested memory_governance & linear round-trip in harness-config.yaml (C2b, M2)
  - Secret-free ${VAR} placeholder exports in scripts/setup-mcp.py (C3, M2)
"""

import importlib.util
import io
import json
import pathlib
import tempfile
import unittest
from unittest import mock

ROOT_DIR = pathlib.Path(__file__).resolve().parent.parent


def _load_script_module(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT_DIR / rel_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


launch_ui = _load_script_module("launch_ui", "scripts/launch-ui.py")
setup_mcp = _load_script_module("setup_mcp", "scripts/setup-mcp.py")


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


def _dispatch_http(method: str, path: str, headers: dict | None = None, body: dict | None = None):
    hdrs = {"Host": f"127.0.0.1:{launch_ui.CURRENT_PORT}"}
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
    launch_ui.PMCommandCenterApiHandler(sock, ("127.0.0.1", 54321), server_stub)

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


class TestImp01SecurityAndConfig(unittest.TestCase):
    def test_cross_origin_and_missing_csrf_token_blocked(self):
        # 1. Cross-origin POST /api/execute-ai without token -> 403, no wildcard CORS
        status, hdrs, _ = _dispatch_http(
            "POST",
            "/api/execute-ai",
            headers={"Origin": "https://evil.example"},
            body={"skill_id": "create-prd", "user_input": "pwn"},
        )
        self.assertEqual(status, 403)
        self.assertNotIn("access-control-allow-origin", hdrs)

        # 2. Same-host POST /api/execute-ai WITHOUT X-Sidekick-Token -> 403
        status2, _, body2 = _dispatch_http(
            "POST",
            "/api/execute-ai",
            body={"skill_id": "create-prd", "user_input": "test"},
        )
        self.assertEqual(status2, 403)
        self.assertIn("X-Sidekick-Token", body2.decode("utf-8"))

        # 3. DNS rebinding Host header -> 403 even on GET /
        status3, _, _ = _dispatch_http(
            "GET",
            "/",
            headers={"Host": "attacker-rebind.com:3000"},
        )
        self.assertEqual(status3, 403)

        # 4. Cross-site Sec-Fetch-Site header -> 403
        status4, _, _ = _dispatch_http(
            "GET",
            "/api/user-settings",
            headers={
                "Sec-Fetch-Site": "cross-site",
                "X-Sidekick-Token": launch_ui.SESSION_TOKEN,
            },
        )
        self.assertEqual(status4, 403)

    def test_ui_html_injects_csrf_token_and_blocks_env_and_sensitive_files(self):
        # Genuine UI HTML fetch injects per-boot CSRF token
        status, hdrs, html_bytes = _dispatch_http("GET", "/")
        self.assertEqual(status, 200)
        html_text = html_bytes.decode("utf-8")
        self.assertIn(f'<meta name="sidekick-csrf-token" content="{launch_ui.SESSION_TOKEN}"/>', html_text)
        self.assertNotIn("access-control-allow-origin", hdrs)

        # Direct static GET /.env and /mcp.json and /.git/HEAD are strictly blocked (403)
        for forbidden_path in ("/.env", "/.env.example", "/.git/HEAD", "/mcp.json", "/scripts/launch-ui.py"):
            st, _, _ = _dispatch_http("GET", forbidden_path)
            self.assertEqual(st, 403, f"Expected 403 for {forbidden_path}, got {st}")

        # Authenticated GET /api/artifact-content?file=.env & traversal are blocked (403)
        auth_hdr = {"X-Sidekick-Token": launch_ui.SESSION_TOKEN}
        for bad_file in (".env", "../.env", ".context/product.md", "mcp.json", "scripts/launch-ui.py"):
            st, _, _ = _dispatch_http(
                "GET",
                f"/api/artifact-content?file={bad_file}",
                headers=auth_hdr,
            )
            self.assertEqual(st, 403, f"Expected 403 for artifact-content file={bad_file}, got {st}")

        # Authenticated POST /api/artifacts attempting to overwrite .env or scripts/ is blocked (403)
        for bad_target in (".env", "scripts/launch-ui.py", "mcp.json", "ui/views/pm-command-center.html"):
            st, _, _ = _dispatch_http(
                "POST",
                "/api/artifacts",
                headers=auth_hdr,
                body={"path": bad_target, "content": "hacked"},
            )
            self.assertEqual(st, 403, f"Expected 403 when saving artifact to {bad_target}, got {st}")

    def test_cli_exec_omits_dangerous_flags_by_default(self):
        with mock.patch.object(launch_ui, "ALLOW_UNSAFE_CLI_EXEC", False), \
             mock.patch.object(launch_ui, "detect_local_clis", return_value=[
                 {"id": "claude", "name": "Claude Code CLI", "path": "/usr/bin/claude", "can_execute": True}
             ]), \
             mock.patch.object(launch_ui.subprocess, "run") as mock_run:
            mock_run.return_value = mock.Mock(returncode=0, stdout='[]', stderr='')
            launch_ui.execute_ai_call({"skill_id": "create-prd", "stage": "clarify", "engine": "cli:claude"})
            called_cmd = mock_run.call_args[0][0]
            self.assertNotIn("--dangerously-skip-permissions", called_cmd)
            self.assertEqual(called_cmd[0], "/usr/bin/claude")
            self.assertEqual(called_cmd[1], "-p")

    def test_settings_save_preserves_existing_env_secrets_and_memory_governance(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = pathlib.Path(tmp)
            fake_env = tmp_path / ".env"
            fake_ctx = tmp_path / ".context"
            fake_ctx.mkdir()

            fake_env.write_text(
                "\n".join([
                    "GEMINI_API_KEY=AIzaSyRealSecretKey123456",
                    "ANTHROPIC_API_KEY=sk-ant-real-secret-987654",
                    "ATLASSIAN_API_TOKEN=ATATT_REAL_JIRA_TOKEN",
                    "LINEAR_API_KEY=lin_api_real_secret_token",
                    "CUSTOM_TEAM_VAR=preserve_me",
                ]) + "\n",
                encoding="utf-8",
            )
            src_harness = (ROOT_DIR / ".context" / "harness-config.yaml").read_text(encoding="utf-8")
            (fake_ctx / "harness-config.yaml").write_text(src_harness, encoding="utf-8")

            with mock.patch.object(launch_ui, "ENV_FILE", fake_env), \
                 mock.patch.object(launch_ui, "CONTEXT_DIR", fake_ctx):
                auth_hdr = {"X-Sidekick-Token": launch_ui.SESSION_TOKEN}
                # Simulate UI submitting empty strings AND masked preview strings on Save Settings
                st, _, _ = _dispatch_http(
                    "POST",
                    "/api/user-settings",
                    headers=auth_hdr,
                    body={
                        "user_name": "Updated PM",
                        "prd_mode": "enterprise",
                        "default_tier": "enterprise",
                        "gemini_api_key": "",
                        "anthropic_api_key": "sk-a••••7654",
                        "atlassian_token": "",
                        "linear_token": "",
                        "stitch_token": "sample_truncated_token...",
                    },
                )
                self.assertEqual(st, 200)

                saved_env = launch_ui._read_env_path(fake_env)
                self.assertEqual(saved_env["USER_NAME"], "Updated PM")
                self.assertEqual(saved_env["DEFAULT_PRD_MODE"], "enterprise")
                self.assertEqual(saved_env["GEMINI_API_KEY"], "AIzaSyRealSecretKey123456")
                self.assertEqual(saved_env["ANTHROPIC_API_KEY"], "sk-ant-real-secret-987654")
                self.assertEqual(saved_env["ATLASSIAN_API_TOKEN"], "ATATT_REAL_JIRA_TOKEN")
                self.assertEqual(saved_env["LINEAR_API_KEY"], "lin_api_real_secret_token")
                self.assertEqual(saved_env["STITCH_API_KEY"], "")
                self.assertEqual(saved_env["CUSTOM_TEAM_VAR"], "preserve_me")

                saved_yaml_text = (fake_ctx / "harness-config.yaml").read_text(encoding="utf-8")
                self.assertIn("memory_governance:", saved_yaml_text)
                self.assertIn(".context/decisions.md", saved_yaml_text)
                self.assertIn("max_tokens_per_file: 4000", saved_yaml_text)

                parsed_cfg = launch_ui.parse_harness_config()
                self.assertEqual(parsed_cfg["default_tier"], "enterprise")
                self.assertEqual(parsed_cfg["memory_governance"]["mode"], "inbox")
                self.assertEqual(parsed_cfg["memory_governance"]["compaction"]["max_tokens_per_file"], 4000)
                self.assertIn("linear", parsed_cfg["mcp_enabled"])

    def test_setup_mcp_keeps_var_placeholders_by_default(self):
        fake_env_map = {
            "GITHUB_PERSONAL_ACCESS_TOKEN": "ghp_super_secret_token",
            "LINEAR_API_KEY": "lin_api_super_secret",
            "STITCH_API_KEY": "stitch_live_real_secret",
        }
        default_out = setup_mcp.resolve_config(setup_mcp.DEFAULT_CONFIG, fake_env_map, inline_secrets=False)
        self.assertEqual(
            default_out["mcpServers"]["github"]["env"]["GITHUB_PERSONAL_ACCESS_TOKEN"],
            "${GITHUB_PERSONAL_ACCESS_TOKEN}",
        )
        self.assertEqual(
            default_out["mcpServers"]["linear"]["env"]["LINEAR_API_KEY"],
            "${LINEAR_API_KEY}",
        )
        self.assertEqual(
            default_out["mcpServers"]["stitch"]["env"]["STITCH_API_KEY"],
            "${STITCH_API_KEY}",
        )

        # None of the 4 repo mcp.json files should contain inlined secrets
        for p in setup_mcp.get_target_paths("all"):
            self.assertEqual(setup_mcp.detect_inlined_secrets(p), [], f"Inlined secret found in {p}")


if __name__ == "__main__":
    unittest.main()
