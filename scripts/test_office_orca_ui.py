"""Loopback integration QA for the Orca office. Run directly for browser QA or --preview.

Requires Flask, Werkzeug and (for QA) Playwright with Chromium. No account token is used.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime
import http.client
from http.server import BaseHTTPRequestHandler, HTTPServer
import importlib.util
import json
import logging
import os
import re
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
from threading import Event, Thread
from unittest.mock import patch
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
MINI = ROOT / "ai-office-mini"
OUT = ROOT / "output/orca-qa"
COORD_OUT = ROOT / "output/orca2/ui"
DISPATCH_OUT = ROOT / "output/orca4-resume/ui"
HOST = "127.0.0.1"


@contextmanager
def serve(server):
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://{HOST}:{server.server_address[1]}"
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


@contextmanager
def bridge(root):
    import pc_office_server as pc

    class ReadOnly(pc.BridgeHandler):
        def _dispatch(self, method):
            if urlsplit(self.path).path not in {"/api/orca", "/api/approvals"}:
                self.send_error(404)
                return
            # The real route table decides which methods and arguments it accepts.
            super()._dispatch(method)

        def log_message(self, *args):
            pass

    token = secrets.token_urlsafe(32)
    with patch.object(pc, "REPO_ROOT", root), patch.object(pc.chef_api, "build_chef_app", return_value=None):
        server = pc.OfficeBridgeServer(
            (HOST, 0), ReadOnly, token=token, presets={}, state_file=root / "state.json", token_file=None,
            tunnel_file=None, save_minutes_enabled=False, inbox_dir=root / "inbox",
            projects=pc.ProjectRegistry(None, root))
        with serve(server) as url:
            yield url, token


@contextmanager
def mini(root, url, token, port=0):
    from flask import abort, request, send_from_directory
    from werkzeug.serving import make_server

    with patch.dict(os.environ, DATA_DIR=str(root), PC_OFFICE_URL=url, PC_OFFICE_TOKEN=token):
        spec = importlib.util.spec_from_file_location("orca_qa_mini", MINI / "app.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        app = mod.app

        @app.before_request
        def isolate():
            if request.host != f"{HOST}:{server.server_address[1]}":
                abort(403)
            if request.path.startswith("/api/"):
                write_paths = {"/api/settings", "/api/chef/approve", "/api/chef/reject", "/api/orca/dispatch", "/api/orca/stop"}
                if re.fullmatch(r"/api/approvals/apr_[0-9a-f]{32}/decide", request.path):
                    write_paths.add(request.path)
                if request.path not in write_paths | {"/api/orca", "/api/approvals"}:
                    abort(404)
                if request.method not in {"GET", "HEAD"}:
                    if request.path not in write_paths or request.method != "POST":
                        abort(405)
                    if request.headers.get("Origin") not in {None, request.host_url.rstrip("/")}:
                        abort(403)
                    if not request.is_json:
                        abort(415)

        @app.after_request
        def network_policy(res):
            res.headers["Content-Security-Policy"] = (
                "default-src 'self' data: blob:; script-src 'self' 'unsafe-inline' blob:; "
                "style-src 'self' 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; form-action 'none'")
            return res

        @app.get("/")
        @app.get("/<path:asset>")
        def static_asset(asset="index.html"):
            p = (MINI / asset).resolve()
            top = p.parent == MINI
            if not p.is_relative_to(MINI) or not (top or p.is_relative_to(MINI / "assets") or p.is_relative_to(MINI / "vendor")):
                abort(404)
            if p.suffix.lower() not in {".css", ".js", ".jpg", ".png", ".webp", ".m4a", ".glb", ".woff2"} and asset not in {"index.html", "seed.json"}:
                abort(404)
            return send_from_directory(MINI, asset)

        logging.getLogger("werkzeug").setLevel(logging.ERROR)
        server = make_server(HOST, port, app, threaded=True)
        with serve(server) as entrypoint:
            yield entrypoint


def query_http(url, path, token=None, method="GET"):
    conn = http.client.HTTPConnection(HOST, urlsplit(url).port, timeout=25)
    try:
        headers = {"Authorization": "Bearer " + token} if token else {}
        conn.request(method, path, headers=headers)
        res = conn.getresponse()
        raw = res.read()
        return res.status, json.loads(raw) if "application/json" in res.getheader("Content-Type", "") else {}
    finally:
        conn.close()


def check_snapshot(data):
    assert {"ok", "agents", "runs", "tasks", "synced_at", "coordination"} <= set(data) and data["ok"] is True
    assert set(data) <= {"ok", "agents", "runs", "tasks", "synced_at", "coordination", "executions", "dispatch"}
    assert datetime.fromisoformat(data["synced_at"]).tzinfo
    fields = {"agents": {"id", "name", "installed", "sessions"}, "runs": {"id", "status", "legacy"}, "tasks": {"id", "status", "run_id"}}
    for kind, keys in fields.items():
        assert all(set(row) == keys for row in data[kind])


def compare_cli(snapshot):
    exe = Path(os.environ["LOCALAPPDATA"]) / "Programs/orca/resources/bin/orca.exe"

    def query(args):
        result = subprocess.run([str(exe), *args, "--environment", "local", "--json"],
                                capture_output=True, stdin=subprocess.DEVNULL, check=False, timeout=15)
        assert result.returncode == 0, "direct CLI read failed"
        return json.loads(result.stdout)["result"]

    assert query(["status"])["runtime"]["reachable"] is True
    sessions = query(["agent", "list"])["agents"]
    for agent in snapshot["agents"]:
        providers = {"gemini", "antigravity"} if agent["id"] == "gemini" else {agent["id"]}
        states = [s.get("status", s.get("state")) for s in sessions if s.get("agent") in providers]
        assert sorted(states) == sorted(agent["sessions"])
    agents = query(["agent", "installed"])["agents"]
    runs = query(["orchestration", "run-list"])["runs"]
    installed_ids = {row["id"] for row in agents}
    logical_ids = installed_ids & {"claude", "codex", "grok"}
    if "antigravity" in installed_ids:
        logical_ids.add("gemini")
    assert logical_ids == {row["id"] for row in snapshot["agents"] if row["installed"]}
    assert {(r["id"], r.get("status", r.get("state", "unknown"))) for r in runs} == {(r["id"], r["status"]) for r in snapshot["runs"]}
    assert {r["id"]: r.get("legacy") for r in runs} == {r["id"]: r["legacy"] for r in snapshot["runs"]}
    tasks = set()
    for run in runs:
        for t in query(["orchestration", "task-list", "--run", run["id"]])["tasks"]:
            tasks.add((t["id"], t.get("status", t.get("state", "unknown")), run["id"]))
    assert tasks == {(t["id"], t["status"], t["run_id"]) for t in snapshot["tasks"]}


def check_api(url, token):
    import office_orca

    # Block all subprocess reads while checking rejected inputs and wrong methods.
    with patch.object(office_orca, "read", side_effect=AssertionError("unexpected CLI dispatch")) as spy:
        assert query_http(url, "/api/orca")[0] == 401
        assert query_http(url, "/api/orca", "invalid")[0] == 401
        assert query_http(url, "/api/orca", token, "POST")[0] in {404, 405}
        for query in ["op=task-create", "op=agent-list&op=status", "op=run-show"]:
            assert query_http(url, "/api/orca?" + query, token)[0] == 400
        spy.assert_not_called()
    status, snapshot = query_http(url, "/api/orca", token)
    assert status == 200
    check_snapshot(snapshot)
    compare_cli(snapshot)
    print("PASS bridge auth / unsupported methods and arguments / live CLI counts:",
          *(len(snapshot[k]) for k in ("agents", "runs", "tasks")), flush=True)
    return snapshot


def check_failures_in_browser(page):
    from playwright.sync_api import expect
    import office_orca

    refresh = page.locator("#orcaRefresh")
    state = page.locator("#orcaConnection")
    last = page.locator("#orcaSynced").inner_text()
    read = office_orca.read

    def partial(op, target, deadline):
        if op == "agent-list":
            raise office_orca.Unavailable
        return read(op, target, deadline)

    with patch.object(office_orca, "read", side_effect=partial):
        refresh.click()
        expect(state).to_have_text("오르카 일부 조회 실패", timeout=25000)
        expect(page.locator("#orcaSynced")).to_have_text(last)
    with patch.object(office_orca, "read", side_effect=office_orca.Unavailable):
        refresh.click()
        expect(state).to_have_text("오르카 미응답")
    with patch.dict(os.environ, PC_OFFICE_TOKEN="invalid"):
        refresh.click()
        expect(state).to_have_text("브리지 인증 실패")

    # Replay only the gateway's public error signature. Never contact a real tunnel.
    class OfflineGateway(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_error(self.server.status, self.server.message)

        def log_message(self, *args):
            pass

    gateway = HTTPServer((HOST, 0), OfflineGateway)
    with serve(gateway) as proxy, patch.dict(os.environ, PC_OFFICE_URL=proxy):
        for status, marker, label in [(502, "offline", "PC 브리지 중단"), (404, "ERR_NGROK_3200", "터널 연결 실패")]:
            gateway.status, gateway.message = status, marker
            refresh.click()
            expect(state).to_have_text(label)
    refresh.click()
    expect(state).to_have_text("오르카 연결됨", timeout=25000)

    # Pause just this browser's request and advance its local clock.
    page.route("**/api/orca", lambda route: None)
    with page.expect_request("**/api/orca"):
        refresh.click()
    page.clock.fast_forward(31000)
    expect(page.locator("#orcaAge")).to_contain_text("갱신 지연")
    page.unroute("**/api/orca")
    print("PASS partial / offline CLI / auth / bridge / tunnel / delayed fetch", flush=True)


def browser_qa(root, browser):
    from playwright.sync_api import expect

    for epoch, width in enumerate([375, 1280]):
        with bridge(root) as (url, token), mini(root, url, token) as base:
            snapshot = check_api(url, token)
            page = browser.new_page(viewport={"width": width, "height": 840}, locale="ko-KR")
            page.clock.install()
            page.goto(base, wait_until="domcontentloaded")
            if not epoch:
                for header_width, mode in [(320, "normal"), (320, "chef"), (375, "normal"), (375, "chef")]:
                    page.set_viewport_size({"width": header_width, "height": 840})
                    expect(page.locator("#orcaModeBtn")).to_be_visible()
                    page.locator(f"#chefModeSw [data-mode={mode}]").click()
                    for selector in ["#orcaModeBtn", "#syncBtn", "#themeBtn", "#soundBtn", "#webgl-diag", "#chefModeSw button[data-mode]"]:
                        controls = page.locator(selector)
                        assert controls.count(), selector
                        for control in controls.all():
                            assert control.evaluate("""el => {
                                const r = el.getBoundingClientRect(), h = el.closest("header").getBoundingClientRect();
                                const target = document.elementFromPoint(r.x+r.width/2, r.y+r.height/2);
                                return r.width > 0 && r.height > 0 && r.x >= 0 && r.right <= innerWidth &&
                                    r.top >= h.top - 1 && r.bottom <= h.bottom + 1 && el.contains(target);
                            }"""), f"{selector} clipped or covered at {header_width}px"
                    name = "entry-mobile.png" if header_width == 375 and mode == "chef" else f"entry-{header_width}-{mode}.png"
                    page.screenshot(path=OUT / name)
                page.locator("#orcaModeBtn").screenshot(path=OUT / "entry.png")
                page.locator("#orcaModeBtn").click()
            expect(page.locator("#orcaConnection")).to_have_text("오르카 연결됨", timeout=25000)
            status, settings = query_http(base, "/api/settings")
            assert status == 200 and settings["settings"]["office_mode"] == "orca"
            assert settings["settings"]["orca_theme"] == "default"
            for key in ("agents", "runs", "tasks"):
                rows = page.locator("#orca" + key.title() + " li")
                for row in snapshot[key]:
                    expect(rows.filter(has_text=row["name" if key == "agents" else "id"])).to_have_count(1)
                if not snapshot[key]:
                    expect(rows).to_contain_text(["조회된 항목 없음"])
            assert page.locator("#orcaView").evaluate("(el) => el.scrollWidth <= el.clientWidth")
            for name in ["orcaBack", "orcaRefresh"]:
                assert page.locator("#" + name).bounding_box()["height"] >= 44
            page.screenshot(path=OUT / f"orca-{width}.png")
            page.locator(".orca-preference").scroll_into_view_if_needed()
            page.screenshot(path=OUT / f"orca-{width}-settings.png")
            if epoch:
                check_failures_in_browser(page)
                page.locator("#orcaBack").click()
                expect(page.locator("#orcaModeBtn")).to_be_visible()
            page.context.close()
            print(f"PASS {width}px live UI, settings and screenshot", flush=True)


def coordination_qa(root, browser):
    """Exercise the real in-app gateway and UI with an isolated fixture bridge."""
    from playwright.sync_api import expect

    snapshot = {"ok": True, "synced_at": datetime.now().astimezone().isoformat(),
                "agents": [], "runs": [], "tasks": [], "coordination": {
                    "commander": "말랑이", "watcher": "뭉치", "status": "active", "leases": [
                        {"task_id": "task_01", "engine": "office", "execution_id": "job_1234567890", "state": "active"},
                        {"task_id": "task_02", "engine": "orca", "execution_id": "run_02", "state": "unknown"},
                        {"task_id": "task_03", "engine": "orca", "execution_id": "run_03", "state": "released"}]}}

    class FixtureBridge(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != "/api/orca":
                self.send_error(404)
                return
            body = json.dumps(self.server.snapshot).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    COORD_OUT.mkdir(parents=True, exist_ok=True)
    bridge_server = HTTPServer((HOST, 0), FixtureBridge)
    with serve(bridge_server) as url, mini(root, url, secrets.token_urlsafe(32)) as base:
        for width in (320, 375, 1280):
            bridge_server.snapshot = snapshot
            page = browser.new_page(viewport={"width": width, "height": 840}, locale="ko-KR")
            page.goto(base, wait_until="domcontentloaded")
            if not page.locator("#orcaView").is_visible():
                page.locator("#orcaModeBtn").click()
            expect(page.locator("#orcaConnection")).to_have_text("오르카 연결됨")
            roles = page.locator("#orcaCoordination li")
            leases = page.locator("#orcaLeases li")
            expect(roles).to_contain_text(["말랑이", "뭉치", "활성"])
            expect(leases).to_contain_text(["task_01", "task_02", "task_03"])
            expect(leases.nth(0)).to_contain_text("job_1234567890")
            expect(leases.nth(0)).to_contain_text("office")
            expect(leases.nth(0)).to_contain_text("활성")
            expect(leases.nth(1)).to_contain_text("미확인")
            expect(leases.nth(1)).to_contain_text("orca")
            expect(leases.nth(2)).to_contain_text("해제")
            assert page.locator("#orcaView").evaluate("el => el.scrollWidth <= el.clientWidth")
            page.locator("#orcaView").evaluate("el => el.scrollTop = 0")
            page.screenshot(path=COORD_OUT / f"overview-{width}.png")
            page.locator(".orca-coordination").scroll_into_view_if_needed()
            page.screenshot(path=COORD_OUT / f"coordination-{width}.png")
            last = page.locator("#orcaSynced").inner_text()
            refresh = page.locator("#orcaRefresh")
            bridge_server.snapshot = {**snapshot, "coordination": {"commander": None, "watcher": None,
                                                                      "status": "unassigned", "leases": []}}
            refresh.click()
            expect(roles).to_contain_text(["미지정", "미지정", "미지정"])
            expect(leases).to_contain_text(["등록된 실행권 없음"])
            page.screenshot(path=COORD_OUT / f"unassigned-{width}.png")
            bridge_server.snapshot = {**snapshot, "coordination": {"commander": "말랑이", "watcher": "뭉치",
                                                                      "status": "absent", "leases": []}}
            refresh.click()
            expect(roles).to_contain_text(["말랑이", "뭉치", "부재"])
            bridge_server.snapshot = {**snapshot, "coordination": None}
            refresh.click()
            expect(roles).to_contain_text(["미확인", "미확인", "미확인"])
            expect(leases).to_contain_text(["실행권 미확인"])
            bridge_server.snapshot = {key: value for key, value in snapshot.items() if key != "coordination"}
            with page.expect_response("**/api/orca"):
                refresh.click()
            expect(refresh).to_be_enabled()
            expect(roles).to_contain_text(["미확인", "미확인", "미확인"])
            bridge_server.snapshot = {**snapshot, "ok": False, "error": "orca_unavailable", "coordination": None,
                                      "synced_at": None}
            refresh.click()
            expect(page.locator("#orcaConnection")).to_have_text("오르카 미응답")
            expect(page.locator("#orcaSynced")).to_have_text(last)
            expect(roles).to_contain_text(["미확인", "미확인", "미확인"])
            page.screenshot(path=COORD_OUT / f"unavailable-{width}.png")
            page.context.close()
            print(f"PASS {width}px coordination / leases / missing assignment / unavailable / last sync", flush=True)


def dispatch_qa(root, browser):
    from playwright.sync_api import expect

    stamp = datetime.now().astimezone().isoformat()
    task = "task_isolated_example"
    row = dict(task_id=task, run_id="run_fixture", orca_task_id="task_fixture", agent="codex",
               state="stopping", residual_possible=True, request_id="request_fixture",
               dispatch_id="ctx_fixture", dispatch_status="dispatched", terminal_state="active",
               worker_status="ready", task_status="dispatched", result="격리 시험 결과")
    snapshot = dict(ok=True, synced_at=stamp, agents=[], runs=[], tasks=[], executions=[row],
                    dispatch={"enabled": True, "reason": ""})
    approvals = dict(ok=True, synced_at=stamp, events=[], items=[
        dict(id="request_fixture", status="pending", scope="project", summary="격리 시험 승인 요청")])
    credential = secrets.token_urlsafe(32)
    writes = []

    class Fixture(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.headers.get("Authorization") != "Bearer " + credential:
                self.send_error(401)
                return
            data = {"/api/orca": snapshot, "/api/approvals": approvals}.get(self.path)
            if data is None:
                self.send_error(404)
                return
            body = json.dumps(data).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            writes.append(self.path)
            self.send_error(405)

        def log_message(self, *args):
            pass

    with serve(HTTPServer((HOST, 0), Fixture)) as url, mini(root, url, credential) as base:
        for width in (320, 375):
            page = browser.new_page(viewport={"width": width, "height": 780}, locale="ko-KR")
            page.goto(base, wait_until="domcontentloaded")
            if not page.locator("#orcaView").is_visible():
                page.locator("#orcaModeBtn").click()
            expect(page.locator("#orcaConnection")).to_have_text("오르카 연결됨")
            expect(page.locator("#orcaPermission")).to_contain_text("본인 인증")
            expect(page.locator("#orcaSend")).to_be_disabled()
            expect(page.locator("#orcaExecutions button")).to_be_disabled()
            expect(page.locator("#orcaExecutions")).to_contain_text("작업이 남아")
            expect(page.locator("#orcaExecutions")).to_contain_text(row["result"])
            expect(page.locator("#orcaExecutions")).to_contain_text(row["dispatch_id"])
            expect(page.locator("#orcaExecutions")).to_contain_text("터미널 상태활성")
            expect(page.locator("#orcaExecutions")).to_contain_text("중지 요청 · 취소 미확인")
            expect(page.locator("#orcaApprovals h3")).to_have_text("승인 대기 1건")
            expect(page.locator("#orcaApprovals").get_by_role("button", name="승인", exact=True)).to_be_disabled()
            for path in ("/api/orca/dispatch", "/api/orca/stop"):
                res = page.request.post(base + path, data={"task_id": task})
                assert res.status == 403 and res.json()["code"] == "human_required"
            assert not writes
            for selector, name in [("#orcaOrder", "form"), ("#orcaExecutions", "status"), ("#orcaApprovals", "approval")]:
                panel = page.locator(selector)
                panel.evaluate("el => el.scrollIntoView({block:'center'})")
                assert page.locator("#orcaView").evaluate("el => el.scrollWidth <= el.clientWidth")
                page.screenshot(path=DISPATCH_OUT / f"{name}-{width}.png")

            # Browser-only enabled transport fixture exercises recovery with the same task ID.
            # Neither the gateway nor the bridge is enabled by these page-local interceptions.
            page.route("**/api/orca", lambda route: route.fulfill(json=snapshot))
            page.locator("#orcaRefresh").click()
            send = page.locator("#orcaSend")
            expect(send).to_be_enabled()
            order = page.locator("#orcaOrder")
            order.get_by_label("제목").fill("격리 시험")
            order.get_by_label("지시 내용").fill("승인 대기 표시 확인")
            attempts = []

            def simulated_submit(route):
                body = route.request.post_data_json
                attempts.append(body)
                if len(attempts) == 1:
                    route.abort()
                else:
                    route.fulfill(status=202, json=dict(ok=False, task_id=body["task_id"],
                                                       state="approval_required", request_id="request_fixture"))

            page.route("**/api/orca/dispatch", simulated_submit)
            send.click()
            expect(page.locator("#orcaOrderMessage")).to_contain_text("접수 미확인")
            send.click()
            expect(page.locator("#orcaOrderMessage")).to_contain_text("승인 대기")
            assert len(attempts) == 2 and attempts[0] == attempts[1] and attempts[0]["scope"] == "project"
            expect(send).to_be_disabled()
            page.route("**/api/orca/stop", lambda route: route.fulfill(json={
                "ok": True, "task_id": task, "state": "stop_requested", "residual_possible": True}))
            page.locator("#orcaExecutions button").click()
            expect(page.locator("#orcaOrderMessage")).to_contain_text("취소 미확인")
            assert not writes
            page.context.close()
            print(f"PASS {width}px gateway read, two 403s, no upstream writes, form/status/approval, same-ID retry and stop fixtures")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preview", action="store_true")
    parser.add_argument("--coordination-fixtures", action="store_true", help="isolated fixture bridge, no Orca CLI calls")
    parser.add_argument("--dispatch-fixtures", action="store_true", help="isolated dispatch UI and human gate, no Orca CLI calls")
    parser.add_argument("--port", type=int, default=0, help="loopback preview port (default: ephemeral)")
    args = parser.parse_args()
    if args.port in (8765, 8770):
        parser.error("reserved office port")
    destination = DISPATCH_OUT if args.dispatch_fixtures else COORD_OUT if args.coordination_fixtures else OUT
    destination.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination) as temp:
        root = Path(temp)
        if args.preview:
            with bridge(root) as (url, token), mini(root, url, token, args.port) as base:
                print(base, flush=True)
                try:
                    Event().wait()
                except KeyboardInterrupt:
                    pass
            return
        from playwright.sync_api import sync_playwright
        with sync_playwright() as api:
            options = {}
            if os.environ.get("QA_CHROMIUM"):
                options["executable_path"] = os.environ["QA_CHROMIUM"]
            browser = api.chromium.launch(**options)
            try:
                if args.dispatch_fixtures:
                    dispatch_qa(root, browser)
                elif args.coordination_fixtures:
                    coordination_qa(root, browser)
                else:
                    browser_qa(root, browser)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
