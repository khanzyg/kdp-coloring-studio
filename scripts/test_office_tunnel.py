"""터널 상태 감시·원격 구분 신호 회귀 테스트 (2026-12-11 뮤즈 제보 P1)."""
from contextlib import contextmanager
import json
from pathlib import Path
import threading
import tempfile
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import office_tunnel as tunnel
import pc_office_server as office


def _fetch_ok(url, timeout):
    return 200, json.dumps({"ok": True, "service": "mungchi-pc-office-bridge"}).encode()


def _probe(*tunnels, reachable=True, error=""):
    return {"agent_reachable": reachable,
            "tunnels": list(tunnels),
            "public_url": tunnels[0]["public_url"] if tunnels else "",
            "forwarded_port": tunnels[0].get("forwarded_port") if tunnels else None,
            "error": error}


EXPECTED = "https://judo-schilling-carport.ngrok-free.dev"
TAILSCALE = "https://yg-zephrus.tail55ce92.ts.net"


class JudgeTests(unittest.TestCase):
    def test_off_when_no_expected_url(self):
        self.assertEqual(tunnel.judge("", _probe(reachable=False))["state"], tunnel.STATE_OFF)

    def test_unknown_when_agent_api_unreachable(self):
        verdict = tunnel.judge(EXPECTED, _probe(reachable=False, error="URLError: refused"))
        self.assertEqual(verdict["state"], tunnel.STATE_UNKNOWN)
        self.assertIn("ngrok", verdict["reason"])

    def test_lost_when_no_open_tunnel(self):
        self.assertEqual(tunnel.judge(EXPECTED, _probe())["state"], tunnel.STATE_LOST)

    def test_mismatch_when_public_url_differs(self):
        verdict = tunnel.judge(EXPECTED, _probe({"public_url": "https://other.ngrok-free.dev"}))
        self.assertEqual(verdict["state"], tunnel.STATE_MISMATCH)
        self.assertIn("other.ngrok-free.dev", verdict["reason"])

    def test_ok_ignores_scheme_and_trailing_slash(self):
        verdict = tunnel.judge(EXPECTED + "/",
                               _probe({"public_url": "HTTPS://Judo-Schilling-Carport.ngrok-free.dev"}))
        self.assertEqual(verdict["state"], tunnel.STATE_OK)
        self.assertTrue(verdict["match"])


class SelfcheckTests(unittest.TestCase):
    def test_reports_ok_with_latency(self):
        seen = []

        def fetch(url, timeout):
            seen.append((url, timeout))
            return _fetch_ok(url, timeout)

        result = tunnel.selfcheck(EXPECTED + "/", fetch=fetch)
        self.assertTrue(result["ok"])
        self.assertEqual(result["status"], 200)
        self.assertIsInstance(result["ms"], int)
        self.assertEqual(seen, [(EXPECTED + "/health?lite=1", 3.0)])

    def test_requests_lite_health_for_bare_tailscale_host(self):
        seen = []

        def fetch(url, timeout):
            seen.append(url)
            return _fetch_ok(url, timeout)

        result = tunnel.selfcheck("yg-zephrus.tail55ce92.ts.net", fetch=fetch)
        self.assertTrue(result["ok"])
        self.assertEqual(seen, ["https://yg-zephrus.tail55ce92.ts.net/health?lite=1"])

    def test_html_warning_page_is_not_ok(self):
        result = tunnel.selfcheck(EXPECTED, fetch=lambda url, timeout: (200, b"<html>ngrok</html>"))
        self.assertFalse(result["ok"])
        self.assertIn("JSON", result["error"])

    def test_exception_becomes_result_not_raise(self):
        def boom(url, timeout):
            raise TimeoutError("read timed out")
        result = tunnel.selfcheck(EXPECTED, fetch=boom)
        self.assertFalse(result["ok"])
        self.assertIn("TimeoutError", result["error"])

    def test_missing_url(self):
        self.assertFalse(tunnel.selfcheck("")["ok"])


class ClassifyTests(unittest.TestCase):
    def test_ok_json(self):
        self.assertEqual(tunnel.classify(200, '{"ok": true}'), tunnel.OUTCOME_OK)

    def test_empty_reply_is_tunnel_down(self):
        self.assertEqual(tunnel.classify(None, "", "RemoteDisconnected"), tunnel.OUTCOME_TUNNEL_DOWN)
        self.assertEqual(tunnel.classify(None, "", "URLError"), tunnel.OUTCOME_TUNNEL_DOWN)
        self.assertEqual(tunnel.classify(None, "", "TimeoutError"), tunnel.OUTCOME_TUNNEL_DOWN)

    def test_ngrok_endpoint_offline_is_bridge_down(self):
        body = "<html>ngrok error-code: ERR_NGROK_8012 endpoint offline</html>"
        self.assertEqual(tunnel.classify(502, body), tunnel.OUTCOME_BRIDGE_DOWN)

    def test_gateway_error_is_bridge_down(self):
        self.assertEqual(tunnel.classify(503, ""), tunnel.OUTCOME_BRIDGE_DOWN)
        self.assertEqual(tunnel.classify(504, ""), tunnel.OUTCOME_BRIDGE_DOWN)

    def test_auth_and_not_found_and_server_error(self):
        self.assertEqual(tunnel.classify(401, ""), tunnel.OUTCOME_AUTH)
        self.assertEqual(tunnel.classify(403, ""), tunnel.OUTCOME_AUTH)
        self.assertEqual(tunnel.classify(404, ""), tunnel.OUTCOME_NOT_FOUND)
        self.assertEqual(tunnel.classify(500, ""), tunnel.OUTCOME_SERVER_ERROR)

    def test_html_200_is_tunnel_suspect(self):
        self.assertEqual(tunnel.classify(200, "<html>warning</html>"), tunnel.OUTCOME_TUNNEL_SUSPECT)


class TunnelWatchTests(unittest.TestCase):
    def watch(self, probe_values, selfcheck_results=None):
        calls = []
        queue = list(probe_values)
        check_queue = list(selfcheck_results or [])

        def probe():
            value = queue[min(len(calls), len(queue) - 1)]
            calls.append(value)
            return value

        def fetch(url, timeout):
            if check_queue:
                item = check_queue.pop(0)
                if isinstance(item, Exception):
                    raise item
                return item
            return _fetch_ok(url, timeout)

        changes = []
        clock = [1000.0]
        watcher = tunnel.TunnelWatch(lambda: EXPECTED, probe=probe, fetch=fetch,
                                     on_change=lambda before, after: changes.append(after["state"]),
                                     clock=lambda: clock[0])
        return watcher, changes, clock

    def test_transitions_are_reported_once_each(self):
        watcher, changes, clock = self.watch([
            _probe({"public_url": EXPECTED}),
            _probe({"public_url": EXPECTED}),
            _probe(),
            _probe({"public_url": EXPECTED}),
        ])
        watcher.tick(force_selfcheck=True)
        self.assertEqual(watcher.snapshot()["state"], tunnel.STATE_OK)
        clock[0] += 20
        watcher.tick(force_selfcheck=True)
        self.assertEqual(watcher.snapshot()["state"], tunnel.STATE_OK)
        clock[0] += 20
        watcher.tick(force_selfcheck=True)
        self.assertEqual(watcher.snapshot()["state"], tunnel.STATE_LOST)
        clock[0] += 20
        watcher.tick(force_selfcheck=True)
        # 첫 관측(unknown → ok)도 전이다 — 그래서 3.
        self.assertEqual(changes, [tunnel.STATE_OK, tunnel.STATE_LOST, tunnel.STATE_OK])
        self.assertEqual(watcher.snapshot()["transitions"], 3)

    def test_selfcheck_runs_on_interval_only(self):
        watcher, _changes, clock = self.watch([_probe({"public_url": EXPECTED})] * 3)
        watcher.tick(force_selfcheck=True)
        first = watcher.snapshot()["selfcheck"]
        self.assertIsNotNone(first["at"])
        clock[0] += 5
        watcher.tick()                      # 60초가 안 지났다 — 이전 결과 유지
        self.assertEqual(watcher.snapshot()["selfcheck"]["at"], first["at"])
        clock[0] += 120
        watcher.tick()
        self.assertIsNotNone(watcher.snapshot()["selfcheck"]["at"])
        self.assertTrue(watcher.snapshot()["selfcheck"]["ok"])

    def tailscale_watch(self, fetch):
        probes = []

        def probe():
            probes.append(True)
            return _probe({"public_url": EXPECTED, "forwarded_port": 8765})

        changes = []
        watcher = tunnel.TunnelWatch(lambda: TAILSCALE + "/", probe=probe, fetch=fetch,
                                     on_change=lambda before, after: changes.append(after["state"]),
                                     clock=lambda: 1000.0)
        return watcher, changes, probes

    def test_tailscale_primary_is_ok_even_when_ngrok_serves_its_own_address(self):
        watcher, changes, probes = self.tailscale_watch(_fetch_ok)
        watcher.tick()
        snapshot = watcher.snapshot()
        self.assertEqual((snapshot["state"], snapshot["match"], snapshot["provider"], snapshot["reason"]),
                         (tunnel.STATE_OK, True, "tailscale", ""))
        self.assertEqual(snapshot["url"], "yg-zephrus.tail55ce92.ts.net")
        self.assertEqual(snapshot["agent"], {"agent_reachable": None, "public_url": "",
                                              "tunnels": 0, "error": "tailscale"})
        self.assertTrue(snapshot["selfcheck"]["ok"])
        self.assertEqual(probes, [])  # ngrok 4040 은 묻지 않는다
        self.assertEqual(changes, [tunnel.STATE_OK])
        for key in ("state", "url", "checked_at", "reason", "agent", "selfcheck",
                    "transitions", "last_change_at", "expected_url"):
            self.assertIn(key, snapshot)

    def test_tailscale_selfcheck_failure_is_unknown_never_mismatch(self):
        results = [OSError("funnel down")]

        def fetch(url, timeout):
            if results:
                raise results.pop(0)
            return _fetch_ok(url, timeout)

        watcher, changes, _probes = self.tailscale_watch(fetch)
        first = watcher.tick()
        self.assertEqual(first["state"], tunnel.STATE_UNKNOWN)
        self.assertIsNone(first["match"])
        self.assertIn("Tailscale Funnel 공개 경로 응답 없음", first["reason"])
        self.assertNotIn("열린 터널 주소가 다름", first["reason"])
        # 60초 스로틀과 무관하게 다음 tick 에서 바로 회복을 반영한다.
        self.assertEqual(watcher.tick()["state"], tunnel.STATE_OK)
        self.assertEqual(changes, [tunnel.STATE_OK])  # unknown→unknown 은 전환이 아니다

    def test_provider_of(self):
        for url, provider in ((TAILSCALE, "tailscale"), (EXPECTED, "ngrok"),
                              ("https://a.ngrok-free.app/", "ngrok"),
                              ("https://a-b.trycloudflare.com", "cloudflared"),
                              ("abc.lhr.life", "ssh"), ("https://ts.net.example.com", ""), ("", "")):
            with self.subTest(url=url):
                self.assertEqual(tunnel.provider_of(url), provider)

    def test_ngrok_expected_url_still_reports_mismatch_and_provider(self):
        watcher, _changes, _clock = self.watch([_probe({"public_url": "https://other.ngrok-free.dev"})])
        snapshot = watcher.tick()
        self.assertEqual((snapshot["state"], snapshot["match"], snapshot["provider"]),
                         (tunnel.STATE_MISMATCH, False, "ngrok"))

    def test_snapshot_carries_expected_url_and_reason(self):
        watcher, _changes, _clock = self.watch([_probe()])
        watcher.tick()
        snapshot = watcher.snapshot()
        self.assertEqual(snapshot["expected_url"], EXPECTED)
        self.assertEqual(snapshot["agent"]["tunnels"], 0)
        self.assertTrue(snapshot["reason"])


@contextmanager
def office_fixture(root):
    projects = office.ProjectRegistry(None, None, [root])
    project = root / "project"
    project.mkdir(exist_ok=True)
    registered, reason = projects.register(str(project), "Project")
    assert registered, reason
    tunnel_file = root / "tunnel.txt"
    tunnel_file.write_text(EXPECTED + "\n", encoding="utf-8")
    with office.OfficeBridgeServer(
        ("127.0.0.1", 0), office.BridgeHandler, presets={}, token="fixture-token",
        token_file=None, tunnel_file=tunnel_file, state_file=root / "state.json",
        projects=projects, inbox_dir=root / "attachments"
    ) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join(5)


def get(server, path, headers=None):
    request = Request(f"http://127.0.0.1:{server.server_port}{path}",
                      headers=headers or {"Authorization": "Bearer fixture-token"})
    try:
        response = urlopen(request, timeout=5)
    except HTTPError as exc:
        response = exc
    with response:
        return response.status, json.load(response)


class ServerSignalTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_health_carries_bridge_and_tunnel_blocks(self):
        with office_fixture(self.root) as server:
            status, payload = get(server, "/health", {})
            self.assertEqual(status, 200)
            self.assertEqual(payload["bridge"]["state"], "up")
            self.assertEqual(payload["bridge"]["version"], office.SERVICE_VERSION)
            self.assertIn("last_local_ok_at", payload["bridge"])
            for field in ("state", "url", "checked_at", "agent", "selfcheck",
                          "last_remote_ok_at", "remote_gap_seconds"):
                self.assertIn(field, payload["tunnel"], field)
            self.assertEqual(payload["tunnel"]["expected_url"], EXPECTED)

    def test_remote_contact_is_recorded_but_local_is_separate(self):
        with office_fixture(self.root) as server:
            get(server, "/jobs", {"Authorization": "Bearer fixture-token"})
            self.assertIsNotNone(server.bridge_health()["last_local_ok_at"])
            self.assertIsNone(server.tunnel_health()["last_remote_ok_at"])
            # 터널을 거친 요청처럼 프록시 헤더를 붙이면 원격으로 본다.
            get(server, "/api/live?project_id=", {"Authorization": "Bearer fixture-token",
                                                  "X-Forwarded-For": "203.0.113.9"})
            self.assertIsNotNone(server.tunnel_health()["last_remote_ok_at"])

    def test_live_payload_has_signal_and_rev_stays_put(self):
        with office_fixture(self.root) as server:
            _status, first = get(server, "/api/live")
            self.assertEqual(first["bridge"]["state"], "up")
            self.assertIn("tunnel", first)
            self.assertEqual(first["agents_as_of"], first["jobs_as_of"])
            _status, second = get(server, f"/api/live?boot_id={first['boot_id']}&rev={first['rev']}")
            self.assertTrue(second.get("unchanged"))
            self.assertEqual(second["rev"], first["rev"])

    def test_tunnel_state_change_invalidates_rev_once(self):
        with office_fixture(self.root) as server:
            server.tunnel_watch._probe = lambda *a, **k: _probe({"public_url": EXPECTED})
            server.tunnel_watch._fetch = _fetch_ok
            _status, first = get(server, "/api/live")
            server.tunnel_watch.tick(force_selfcheck=True)
            _status, second = get(server, f"/api/live?boot_id={first['boot_id']}&rev={first['rev']}")
            self.assertFalse(second.get("unchanged", False))
            self.assertEqual(second["tunnel"]["state"], tunnel.STATE_OK)
            _status, third = get(server, f"/api/live?boot_id={second['boot_id']}&rev={second['rev']}")
            self.assertTrue(third.get("unchanged"))

    def test_tunnel_restart_is_local_only(self):
        with office_fixture(self.root) as server:
            request = Request(f"http://127.0.0.1:{server.server_port}/api/tunnel/restart",
                              data=b"{}", method="POST",
                              headers={"Content-Type": "application/json",
                                       "Authorization": "Bearer fixture-token",
                                       "X-Forwarded-For": "203.0.113.9"})
            try:
                response = urlopen(request, timeout=5)
            except HTTPError as exc:
                response = exc
            with response:
                payload = json.load(response)
            self.assertEqual(response.status, 403)
            self.assertEqual(payload["error"], "local_only")

    def test_tunnel_restart_refuses_when_not_lost(self):
        with office_fixture(self.root) as server:
            server.tunnel_watch._probe = lambda *a, **k: _probe({"public_url": EXPECTED})
            server.tunnel_watch.tick(force_selfcheck=True)
            request = Request(f"http://127.0.0.1:{server.server_port}/api/tunnel/restart",
                              data=b"{}", method="POST",
                              headers={"Content-Type": "application/json",
                                       office.LOCAL_CLIENT_HEADER: office.LOCAL_CLIENT_VALUE})
            try:
                response = urlopen(request, timeout=5)
            except HTTPError as exc:
                response = exc
            with response:
                payload = json.load(response)
            self.assertEqual(response.status, 409)
            self.assertFalse(payload["ok"])
            self.assertEqual(payload["state"], tunnel.STATE_OK)


if __name__ == "__main__":
    unittest.main()
