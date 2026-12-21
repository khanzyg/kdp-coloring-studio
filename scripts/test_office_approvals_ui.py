"""Isolated approval UI browser and gateway regression (no production or Orca CLI)."""
from datetime import datetime, timedelta
from contextlib import contextmanager, closing
from unittest.mock import patch
from urllib.parse import urlsplit
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import json
import urllib.request
import urllib.error
import os
import secrets
import tempfile
import re

from test_office_orca_ui import serve, mini, ROOT, HOST, query_http

OUT = ROOT / "output/orca6finish/phoneqa"


@contextmanager
def bridge(root, token, orca):
    import pc_office_server as pc

    class ApprovalOnly(pc.BridgeHandler):
        def _dispatch(self, method):
            if urlsplit(self.path).path not in {"/api/approvals", "/api/orca"} and not re.fullmatch(r"/api/approvals/apr_[0-9a-f]{32}/decide", urlsplit(self.path).path):
                self.send_error(404)
                return
            super()._dispatch(method)

        def log_message(self, *args):
            pass

    with patch.object(pc, "REPO_ROOT", root), patch.object(pc.chef_api, "build_chef_app", return_value=None), patch.object(pc.office_orca, "response", return_value=orca):
        server = pc.OfficeBridgeServer(
            (HOST, 0), ApprovalOnly, token=token, presets={}, state_file=root / "state.json", token_file=None,
            tunnel_file=None, save_minutes_enabled=False, inbox_dir=root / "inbox",
            projects=pc.ProjectRegistry(None, root))
        from office_approval_owner import provision
        provision(server.owner_approval_file)
        with serve(server) as url:
            yield url


def real_bridge_qa(root, browser, token, orca):
    from playwright.sync_api import expect
    with bridge(root, token, orca) as url, mini(root, url, token) as base:
        payload = {"summary":"격리 브릿지 실제 등록 확인", "scope":"test workspace",
                   "target":"qa task", "request_key":"orca3-ui-registration"}
        req = urllib.request.Request(url + "/api/approvals", data=json.dumps(payload).encode(),
              headers={"Authorization":"Bearer " + token, "Content-Type":"application/json"})
        with urllib.request.urlopen(req) as response:
            registered = json.load(response)["approval"]
        status, backend = query_http(url, "/api/approvals", token)
        assert status == 200
        assert backend["items"][0]["id"] == registered["id"]
        status, gateway = query_http(base, "/api/approvals")
        assert status == 200
        assert gateway["items"][0]["id"] == registered["id"]
        assert gateway["can_decide"] is False
        page = browser.new_page(viewport={"width":375,"height":840}, locale="ko-KR")
        page.goto(base, wait_until="domcontentloaded")
        if not page.locator("#orcaView").is_visible():
            page.locator("#orcaModeBtn").click()
        panel = page.locator("#orcaApprovals")
        expect(panel).to_contain_text(registered["id"])
        expect(panel).to_contain_text(payload["summary"])
        panel.scroll_into_view_if_needed()
        page.screenshot(path=OUT / "real-bridge-pending-375.png")
        key = (root / "output/orca6finish/private/owner.key").read_text()
        panel.get_by_role("button", name="승인", exact=True).click()
        dialog = page.locator(".orca-decision-dialog")
        dialog.locator("input[type=password]").fill(key)
        with page.expect_response(lambda r: r.request.method == "POST" and r.url.endswith("/decide")) as decision:
            dialog.get_by_role("button", name="승인 결정 전송").click()
        assert decision.value.status == 200, decision.value.text()
        expect(panel).to_contain_text("승인 확인 완료")
        status, checked = query_http(base, "/api/approvals")
        assert status == 200 and checked["items"][0]["status"] == "approved", checked
        page.screenshot(path=OUT / "real-bridge-approved-375.png")
        assert key not in page.evaluate("JSON.stringify(localStorage)")
        def register(suffix):
            payload["request_key"] = "orca6-phone-" + suffix
            payload["summary"] = "격리 " + suffix
            req = urllib.request.Request(url + "/api/approvals", data=json.dumps(payload).encode(),
                headers={"Authorization":"Bearer " + token, "Content-Type":"application/json"})
            with urllib.request.urlopen(req) as response:
                return json.load(response)["approval"]
        rejected = register("reject")
        panel.locator(".approval-refresh").click()
        card = panel.locator(".approval-card").filter(has_text=rejected["id"])
        expect(card).to_be_visible()
        for supplied, expected_code in (("incorrect",403), (key,200)):
            card.get_by_role("button", name="거절", exact=True).click()
            dialog.locator("input[type=password]").fill(supplied)
            with page.expect_response(lambda r: r.request.method == "POST" and r.url.endswith("/decide")) as denial:
                dialog.get_by_role("button", name="거절 결정 전송").click()
            assert denial.value.status == expected_code, denial.value.text()
            if expected_code == 403:
                expect(panel).to_contain_text("결정 결과 미확인")
        expect(panel).to_contain_text("거절 확인 완료")
        status, checked = query_http(base, "/api/approvals")
        assert status == 200 and any(row["id"] == rejected["id"] and row["status"] == "denied" for row in checked["items"])
        page.screenshot(path=OUT / "real-bridge-denied-375.png")
        # Expire a new request in the isolated ledger after the confirmation dialog opens.
        expired = register("expire")
        panel.locator(".approval-refresh").click()
        card = panel.locator(".approval-card").filter(has_text=expired["id"])
        expect(card).to_be_visible()
        card.get_by_role("button", name="승인", exact=True).click()
        import sqlite3, time
        with closing(sqlite3.connect(root / "state.approvals.sqlite3")) as db, db:
            db.execute("UPDATE approval_requests SET expires_at=? WHERE id=?", (time.time()-1,expired["id"]))
        dialog.locator("input[type=password]").fill(key)
        with page.expect_response(lambda r: r.request.method == "POST" and r.url.endswith("/decide")) as expiry:
            dialog.get_by_role("button", name="승인 결정 전송").click()
        assert expiry.value.status == 410, expiry.value.text()
        expect(panel).to_contain_text("승인 요청 만료")
        expect(card.get_by_role("button", name="승인", exact=True)).to_have_count(0)
        page.screenshot(path=OUT / "real-bridge-expired-375.png")
        page.context.close()
        print("PASS real isolated bridge request registration / phone approval / wrong key / denial / expiration / GET confirmation")


def main():
    from playwright.sync_api import sync_playwright, expect
    stamp = datetime.now().astimezone().isoformat()
    fixture = dict(ok=True, items=[dict(id="approval_" + "long"*8, mode="orca", caller="codex",
                  summary="오르카 작업 계획 승인 요청", scope="workspace/" + "overflow"*16,
                  target="task_qa", status="pending", created_at=stamp, expires_at=(datetime.now().astimezone()+timedelta(minutes=30)).isoformat())],
                  events=[dict(id="event_1", request_id="approval_test", kind="requested")]*2,
                  synced_at=stamp, can_decide=False)
    orca = dict(ok=True, agents=[], runs=[], tasks=[], coordination=None, synced_at=stamp)
    token = secrets.token_urlsafe(32)

    class FixtureBridge(BaseHTTPRequestHandler):
        def do_GET(self):
            assert self.headers.get("Authorization") == "Bearer " + token
            if self.path not in ("/api/orca", "/api/approvals"):
                self.send_error(404)
                return
            value = orca if self.path == "/api/orca" else self.server.snapshot
            body = json.dumps(value).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            raise AssertionError("Write must not reach bridge")

        def log_message(self, *args):
            pass

    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as temp, sync_playwright() as api:
        root = Path(temp)
        server = HTTPServer((HOST, 0), FixtureBridge)
        server.snapshot = fixture
        options = {}
        if os.environ.get("QA_CHROMIUM"):
            options["executable_path"] = os.environ["QA_CHROMIUM"]
        browser = api.chromium.launch(**options)
        try:
            with serve(server) as url, mini(root, url, token) as base:
                code, projection = query_http(base, "/api/approvals")
                assert code == 200 and projection["can_decide"] is False
                for action in ("approve", "reject"):
                    request = urllib.request.Request(base + "/api/chef/" + action, data=b"{}", headers={"Content-Type":"application/json"})
                    try:
                        urllib.request.urlopen(request)
                        raise AssertionError("decision allowed")
                    except urllib.error.HTTPError as error:
                        assert error.code == 403
                for width in (320, 375):
                    server.snapshot = fixture
                    page = browser.new_page(viewport={"width":width,"height":840}, locale="ko-KR")
                    page.goto(base, wait_until="domcontentloaded")
                    if not page.locator("#orcaView").is_visible():
                        page.locator("#orcaModeBtn").click()
                    panel = page.locator("#orcaApprovals")
                    expect(panel.locator(".approval-state")).to_have_text("승인 동기화 완료")
                    expect(panel).to_contain_text("승인 대기 1건")
                    expect(panel.get_by_role("button", name="승인", exact=True)).to_be_enabled()
                    expect(panel.get_by_role("button", name="거절", exact=True)).to_be_enabled()
                    expect(page.locator("#approvalNotice")).to_have_text("승인 요청")
                    assert page.locator("#orcaView").evaluate("el => el.scrollWidth <= el.clientWidth")
                    panel.scroll_into_view_if_needed()
                    page.screenshot(path=OUT / f"pending-{width}.png")
                    panel.locator(".approval-refresh").click()
                    expect(panel.locator(".approval-state")).to_have_text("승인 동기화 완료")
                    expect(page.locator("#approvalNotice")).to_have_text("승인 요청")
                    server.snapshot = {**fixture, "items":[{**fixture["items"][0], "status":"approved"}],
                                       "events":[*fixture["events"], {"id":"event_2","request_id":"approval_test","kind":"approved"}]*2}
                    panel.locator(".approval-refresh").click()
                    expect(panel).to_contain_text("승인됨")
                    expect(page.locator("#approvalNotice")).to_have_text("승인됨")
                    page.screenshot(path=OUT / f"decision-{width}.png")
                    expect(page.locator("#approvalNotice")).to_be_hidden(timeout=7000)
                    panel.locator(".approval-refresh").click()
                    expect(page.locator("#approvalNotice")).to_be_hidden()
                    new_events = [dict(id=f"bulk_{i}", request_id="approval_test", kind="requested") for i in range(40)]
                    fresh = {**fixture, "items":[{**fixture["items"][0], "id":"fresh_approval"}]}
                    server.snapshot = {**fresh, "events":[*fixture["events"], *new_events, *new_events]}
                    panel.locator(".approval-refresh").click()
                    notice = page.locator("#approvalNotice")
                    expect(notice).to_have_text("승인 알림 40건")
                    assert notice.bounding_box()["height"] < 70
                    page.screenshot(path=OUT / f"bulk-notice-{width}.png")
                    expect(notice).to_be_hidden(timeout=7000)
                    panel.locator(".approval-refresh").click()
                    expect(notice).to_be_hidden()
                    server.snapshot = {**fixture, "items":[], "events":[]}
                    panel.locator(".approval-refresh").click()
                    expect(panel).to_contain_text("등록된 승인 요청 없음")
                    page.screenshot(path=OUT / f"empty-{width}.png")
                    server.snapshot = {"ok":False}
                    panel.locator(".approval-refresh").click()
                    expect(panel.locator(".approval-state")).to_contain_text("승인 조회 실패")
                    expect(panel.locator(".approval-state")).to_contain_text("이전 결과 표시")
                    page.screenshot(path=OUT / f"failure-{width}.png")
                    server.snapshot = fresh
                    page.locator("#orcaBack").click()
                    page.locator("#chefModeSw [data-mode=chef]").click()
                    page.locator(".ctabs [data-tab=talk]").click()
                    page.locator(".tr-tabs button").filter(has_text="승인대기").click()
                    panel = page.locator(".tr-approvals")
                    expect(panel).to_contain_text("승인 대기 1건", timeout=20000)
                    expect(page.locator(".tr-tabs .tr-badge")).to_have_text("1")
                    expect(page.locator("#f1Appr")).to_have_text("승인 1건")
                    expect(page.locator("#apBannerTitle")).to_have_text("승인 대기 1건")
                    expect(page.locator(".tr-feed .tr-pending")).to_have_count(0)
                    page.reload(wait_until="domcontentloaded")
                    expect(page.locator("#approvalNotice")).to_be_hidden()
                    expect(page.locator("#f1Appr")).to_have_text("승인 1건", timeout=20000)
                    page.locator("#f1Appr").click()
                    panel = page.locator(".tr-approvals")
                    expect(panel).to_contain_text("승인 대기 1건")
                    expect(page.locator("#approvalNotice")).to_be_hidden()
                    assert page.locator(".tr-feed").evaluate("el => el.scrollWidth <= el.clientWidth")
                    panel.scroll_into_view_if_needed()
                    page.screenshot(path=OUT / f"talk-approval-{width}.png")
                    page.context.close()
                    print("PASS", width, "pending/empty/failure/duplicate/overflow/approval tab")
            real_bridge_qa(root, browser, token, orca)
        finally:
            browser.close()


if __name__ == "__main__":
    main()
