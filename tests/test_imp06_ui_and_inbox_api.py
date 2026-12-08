#!/usr/bin/env python3
"""
Regression test suite for IMP-06:
  - Restores all 9 skill categories & 26 canonical skills in UI sidepanel with catch-all fallback (H3)
  - Removes hardcoded workspace path defaults from UI settings views
  - Explicit skill-to-template resolution (no cross-domain globbing) & .inbox/ write-back prompt (M1)
  - Authenticated live Inbox REST routes (GET /api/inbox, POST /api/inbox/apply, POST /api/inbox/discard)
    and protected POST /api/context-append routing into .context/.inbox/ (H4)
"""

import importlib.util
import io
import json
import pathlib
import re
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

ROOT_DIR = pathlib.Path(__file__).resolve().parent.parent


def _load_script_module(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT_DIR / rel_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


launch_ui = _load_script_module("launch_ui", "scripts/launch-ui.py")
gate = _load_script_module("gate", "scripts/verify-context-gate.py")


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


def _extract_js_block(html: str, anchor: str) -> str:
    m = re.search(rf"^(?P<indent>[ \t]*){re.escape(anchor)}\b[\s\S]*?^(?P=indent)\}};?", html, re.MULTILINE)
    if not m:
        raise AssertionError(f"Could not extract JS block {anchor!r}")
    return m.group(0)


def _render_sidepanel_via_node(view_path: pathlib.Path, manifest_skills: list[dict]) -> str:
    html = view_path.read_text(encoding="utf-8")
    cat_block = _extract_js_block(html, "const CATEGORY_META")
    esc_block = _extract_js_block(html, "function escapeHtml")
    ren_block = _extract_js_block(html, "function renderSkillCategories")

    skills_obj = {
        s["id"]: {
            "name": s["name"],
            "icon": s["icon"],
            "color": s["color"],
            "category": s["category"],
            "description": s["description"],
        }
        for s in manifest_skills
    }
    runner_js = f"""
const container = {{ innerHTML: '' }};
const document = {{ getElementById: (id) => (id === 'dynamic-categories-container' ? container : null) }};
let SKILL_DETAILS = {json.dumps(skills_obj)};
{esc_block}
{cat_block}
{ren_block}
renderSkillCategories();
console.log(container.innerHTML);
"""
    res = subprocess.run(["node", "-e", runner_js], capture_output=True, text=True, check=True)
    return res.stdout


class TestImp06UiAndInboxApi(unittest.TestCase):
    def _auth_headers(self) -> dict[str, str]:
        return {"X-Sidekick-Token": launch_ui.SESSION_TOKEN}

    def _seed_context(self, tmp_dir: pathlib.Path) -> pathlib.Path:
        src = ROOT_DIR / "examples" / "dogfood-context"
        ctx = tmp_dir / ".context"
        ctx.mkdir(parents=True, exist_ok=True)
        for p in src.glob("*.md"):
            shutil.copy2(p, ctx / p.name)
        shutil.copy2(ROOT_DIR / ".context" / "harness-config.yaml", ctx / "harness-config.yaml")
        inbox_dir = ctx / ".inbox"
        inbox_dir.mkdir(exist_ok=True)
        shutil.copy2(ROOT_DIR / ".context" / ".inbox" / "README.md", inbox_dir / "README.md")
        return ctx

    def test_h3_sidepanel_renders_all_26_skills_plus_unknown_category_fallback(self):
        st, _, raw = _dispatch_http("GET", "/api/manifest", headers=self._auth_headers())
        self.assertEqual(st, 200)
        manifest = json.loads(raw.decode("utf-8"))
        skills = manifest["skills"]
        self.assertEqual(len(skills), 26)

        expected_categories = {
            "strategy", "discovery", "ideation", "specification",
            "operations", "communication", "knowledge", "sync", "gui",
        }
        self.assertEqual({s["category"] for s in skills}, expected_categories)

        # Synthetic 27th skill in a brand-new category verifies catch-all fallback
        augmented_skills = skills + [{
            "id": "future-custom-skill",
            "name": "Future Custom Skill",
            "icon": "extension",
            "color": "text-amber-400",
            "category": "future-custom-cat",
            "description": "Synthetic catch-all test",
        }]

        for view_name in ("pm-command-center.html", "sidepanel-skills-navigation.html"):
            view_path = ROOT_DIR / "ui" / "views" / view_name
            html_txt = view_path.read_text(encoding="utf-8")
            self.assertNotIn("/home/", html_txt)
            for cat in expected_categories:
                self.assertIn(f"'{cat}'", html_txt, f"Missing category {cat} in {view_name}")

            rendered = _render_sidepanel_via_node(view_path, augmented_skills)
            rendered_ids = re.findall(r'data-skill-id="([^"]+)"', rendered)
            self.assertEqual(len(rendered_ids), 27, f"Expected all 27 skills in {view_name}, got {len(rendered_ids)}")
            self.assertEqual(set(rendered_ids), {s["id"] for s in augmented_skills})
            self.assertIn("Future Custom Cat", rendered)

        settings_html = (ROOT_DIR / "ui" / "views" / "user-profile-settings.html").read_text(encoding="utf-8")
        self.assertNotIn("/home/", settings_html)
        self.assertIn('id="setting-workspace-path" readonly value=""', settings_html)

    def test_m1_explicit_skill_template_resolution_and_inbox_writeback_prompt(self):
        auth = self._auth_headers()
        cases = [
            ("create-user-stories", "lean", "templates/user-stories/lean.md"),
            ("create-user-stories", "standard", "templates/user-stories/standard.md"),
            ("create-user-stories", "enterprise", "templates/user-stories/enterprise.md"),
            ("refine-user-stories", "standard", "templates/user-stories/standard.md"),
            ("create-prd", "enterprise", "templates/prd/enterprise.md"),
            ("create-design-brief", "standard", "templates/design/design-brief.md"),
            ("validate-idea", "standard", "templates/validation/idea-validation.md"),
            ("brainstorm", "standard", None),
            ("analyze-competitor", "enterprise", None),
        ]
        for skill_id, tier, expected_tpl in cases:
            st, _, raw = _dispatch_http(
                "POST",
                "/api/compile-prompt",
                headers=auth,
                body={"skill_id": skill_id, "tier": tier, "user_input": "Checkout improvements", "stage": "generate"},
            )
            self.assertEqual(st, 200)
            payload = json.loads(raw.decode("utf-8"))
            self.assertEqual(payload["template_path"], expected_tpl, f"{skill_id}/{tier} mapped wrong template")
            if expected_tpl is None:
                self.assertNotIn("Artifact Tier Template Guidelines", payload["system_prompt"])
            else:
                self.assertIn(expected_tpl, payload["system_prompt"])
            if skill_id == "create-user-stories":
                self.assertNotIn("templates/prd/", payload["system_prompt"])

            self.assertIn(".context/.inbox/", payload["user_prompt"])
            self.assertIn("Memory Inbox Governance", payload["system_prompt"])

        # /api/generate-deliverable also avoids injecting PRD template for non-PRD skills
        with tempfile.TemporaryDirectory() as tmp:
            fake_docs = pathlib.Path(tmp) / "docs"
            fake_docs.mkdir()
            with mock.patch.object(launch_ui, "DOCS_DIR", fake_docs), \
                 mock.patch.object(launch_ui, "ROOT_DIR", pathlib.Path(tmp)):
                st_g, _, raw_g = _dispatch_http(
                    "POST",
                    "/api/generate-deliverable",
                    headers=auth,
                    body={"skill": "analyze-competitor", "feature_name": "Acme Rival", "mode": "standard"},
                )
                self.assertEqual(st_g, 200)
                gen_res = json.loads(raw_g.decode("utf-8"))
                self.assertNotIn("Product Requirements Document", gen_res["content"])

    def test_h4_live_inbox_endpoints_csrf_protection_and_protected_quick_append(self):
        # 1. Unauthenticated access to all inbox endpoints is blocked with 403
        for method, route, body in (
            ("GET", "/api/inbox", None),
            ("POST", "/api/inbox/apply", {"patch_id": "20261208-000000-test-abcdef.md"}),
            ("POST", "/api/inbox/discard", {"patch_id": "20261208-000000-test-abcdef.md"}),
        ):
            st_unauth, _, _ = _dispatch_http(method, route, body=body)
            self.assertEqual(st_unauth, 403, f"Expected 403 for unauthenticated {method} {route}")

        auth = self._auth_headers()
        with tempfile.TemporaryDirectory() as tmp:
            fake_ctx = self._seed_context(pathlib.Path(tmp))
            with mock.patch.object(launch_ui, "CONTEXT_DIR", fake_ctx):
                decisions_before = (fake_ctx / "decisions.md").read_text(encoding="utf-8")
                strat_before = (fake_ctx / "strategy-and-constraints.md").read_text(encoding="utf-8")

                # 2. Protected append routes to .context/.inbox/ without mutating target files
                st1, _, r1 = _dispatch_http(
                    "POST", "/api/context-append", headers=auth,
                    body={"target_file": "decisions.md", "entry": "### PDR-099: Wire UI Inbox\n- **Decision Taken**: Route writes safely."},
                )
                self.assertEqual(st1, 200)
                d1 = json.loads(r1.decode("utf-8"))
                self.assertTrue(d1["staged"])
                self.assertEqual((fake_ctx / "decisions.md").read_text(encoding="utf-8"), decisions_before)

                st2, _, r2 = _dispatch_http(
                    "POST", "/api/context-append", headers=auth,
                    body={"target_file": "strategy-and-constraints.md", "entry": "Maintain strict localhost CSRF protection."},
                )
                self.assertEqual(st2, 200)
                d2 = json.loads(r2.decode("utf-8"))
                self.assertTrue(d2["staged"])
                self.assertEqual((fake_ctx / "strategy-and-constraints.md").read_text(encoding="utf-8"), strat_before)

                # Additive discovery.md still appends directly
                st3, _, r3 = _dispatch_http(
                    "POST", "/api/context-append", headers=auth,
                    body={"target_file": "discovery.md", "entry": "PMs reported previewing inbox diffs speeds sign-off."},
                )
                self.assertEqual(st3, 200)
                d3 = json.loads(r3.decode("utf-8"))
                self.assertFalse(d3["staged"])
                self.assertIn("PMs reported previewing inbox diffs", (fake_ctx / "discovery.md").read_text(encoding="utf-8"))

                # 3. GET /api/inbox and GET /api/context reflect 2 pending patches
                st_in, _, raw_in = _dispatch_http("GET", "/api/inbox", headers=auth)
                self.assertEqual(st_in, 200)
                inbox_data = json.loads(raw_in.decode("utf-8"))
                self.assertEqual(inbox_data["count"], 2)
                self.assertEqual({p["patch_id"] for p in inbox_data["patches"]}, {d1["patch_id"], d2["patch_id"]})

                st_ctx, _, raw_ctx = _dispatch_http("GET", "/api/context", headers=auth)
                self.assertEqual(st_ctx, 200)
                self.assertEqual(json.loads(raw_ctx.decode("utf-8"))["inbox"]["pending_count"], 2)

                # 4. Concurrent external modification triggers 409 SHA conflict; force=True merges cleanly
                (fake_ctx / "decisions.md").write_text(decisions_before + "\n<!-- concurrent edit -->\n", encoding="utf-8")
                st_conf, _, raw_conf = _dispatch_http(
                    "POST", "/api/inbox/apply", headers=auth,
                    body={"patch_id": d1["patch_id"], "force": False},
                )
                self.assertEqual(st_conf, 409)
                self.assertEqual(json.loads(raw_conf.decode("utf-8"))["status"], "conflict")

                st_force, _, raw_force = _dispatch_http(
                    "POST", "/api/inbox/apply", headers=auth,
                    body={"patch_id": d1["patch_id"], "force": True},
                )
                self.assertEqual(st_force, 200)
                self.assertTrue(json.loads(raw_force.decode("utf-8"))["ok"])
                self.assertIn("PDR-099: Wire UI Inbox", (fake_ctx / "decisions.md").read_text(encoding="utf-8"))

                # 5. Discard deletes second patch without mutating strategy-and-constraints.md
                st_disc, _, raw_disc = _dispatch_http(
                    "POST", "/api/inbox/discard", headers=auth,
                    body={"patch_id": d2["patch_id"]},
                )
                self.assertEqual(st_disc, 200)
                self.assertEqual(json.loads(raw_disc.decode("utf-8"))["remaining_count"], 0)
                self.assertEqual((fake_ctx / "strategy-and-constraints.md").read_text(encoding="utf-8"), strat_before)

        # 6. Verify Command Center UI includes interactive inbox widgets
        cc_html = (ROOT_DIR / "ui" / "views" / "pm-command-center.html").read_text(encoding="utf-8")
        for ui_marker in (
            'id="context-inbox-list"',
            'id="pb-inbox-list"',
            'id="inbox-preview-modal"',
            "loadContextInbox(",
            "applyInboxPatch(",
            "discardInboxPatch(",
        ):
            self.assertIn(ui_marker, cc_html)

    def test_check_repo_zero_violations_after_imp06(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = gate.check_repo_integrity(ROOT_DIR)
        self.assertEqual(rc, 0)
        report = json.loads(buf.getvalue())
        self.assertEqual(report["total_violations"], 0, report)


if __name__ == "__main__":
    unittest.main()
