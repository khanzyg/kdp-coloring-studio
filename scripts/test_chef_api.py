"""셰프 API를 임시 브리지의 실제 HTTP와 SSE로 검사한다. 운영 서버와 AI는 쓰지 않는다."""

from contextlib import contextmanager
import hashlib
import http.client
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import pc_office_server as office
from chef import api
from chef.config import ChefConfig
from chef.executor import FakeExecutor
from office_test_support import use_fixture_commands
from test_chef_engine import plan
from test_chef_projects import _git


PREFIX = "/api/chef"
PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010804000000b51c0c02"
    "0000000b4944415478da6364f80f00010501012718e3660000000049454e44ae426082"
)


class ChefHTTPTests(unittest.TestCase):
    """실제 브리지 경로, 인증, 직렬화, 엔진, 파일 저장과 연결 정리를 함께 확인한다."""

    def start(self, *, enabled=True, attempts=()):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ))
        for name in list(os.environ):
            if name.startswith(("CHEF_", "GIT_")):
                del os.environ[name]
        os.environ.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        use_fixture_commands(self, self.root, ("codex", "claude", "agy", "gemini", "grok"))
        config = dict(enabled=enabled, worktree_isolation=False, projects_roots=["repos"],
                      hidden_projects=["secret"], watchdog=dict(poll_seconds=3600),
                      media=dict(max_upload_bytes=len(PNG), allowed_mime=["image/png"]))
        (self.root / "chef.config.json").write_text(json.dumps(config), encoding="utf-8")
        # EventLog도 인수 없이 설정을 읽으므로 테스트 루트로 한정한다.
        self.enterContext(patch.object(ChefConfig, "load", return_value=ChefConfig.load(self.root)))
        self.enterContext(patch.object(office, "REPO_ROOT", self.root))
        self.enterContext(patch.object(office.BridgeHandler, "log_message", lambda *args: None))
        self.enterContext(patch.object(api, "HEARTBEAT_SECONDS", 0.1))
        build = api.build_chef_app

        def fixture(root):
            self.assertEqual(Path(root).resolve(), self.root)
            return build(self.root, executor=FakeExecutor(attempts))

        self.enterContext(patch.object(api, "build_chef_app", side_effect=fixture))
        server = office.OfficeBridgeServer(
            ("127.0.0.1", 0), office.BridgeHandler, token="test-only", presets={},
            token_file=None, tunnel_file=None, state_file=None, save_minutes_enabled=False,
            inbox_dir=self.root / "inbox", projects=office.ProjectRegistry(None, self.root))
        self.server = server
        self.address = server.server_address
        thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.thread = thread
        self.addCleanup(self.shutdown)

    def shutdown(self):
        if self.server is not None:
            self.server.shutdown()
            self.thread.join(3)
            self.server.server_close()
            self.server = None
            self.assertFalse(self.thread.is_alive())

    @contextmanager
    def response(self, path, payload=None, *, auth=True, headers=None, timeout=8):
        conn = http.client.HTTPConnection(*self.address, timeout=timeout)
        try:
            fields = dict(headers or {})
            if auth:
                fields["Authorization"] = "Bearer test-only"
            if payload is not None:
                fields["Content-Type"] = "application/json"
                if not isinstance(payload, bytes):
                    payload = json.dumps(payload, ensure_ascii=False).encode()
            conn.request("GET" if payload is None else "POST", path, body=payload, headers=fields)
            with conn.getresponse() as response:
                yield response
        finally:
            conn.close()

    def request(self, path, payload=None, *, status=200, code=None, auth=True, prefix=PREFIX):
        with self.response(prefix + path, payload, auth=auth) as response:
            self.assertEqual(response.headers.get_content_type(), "application/json", response.status)
            result = json.loads(response.read())
            self.assertEqual(response.status, status, result)
            self.assertEqual(result["ok"], status == 200, result)
            if code:
                self.assertEqual(result["code"], code, result)
            return result

    def wait_for(self, path, condition):
        deadline = time.monotonic() + 8
        while True:
            result = self.request(path)
            if condition(result):
                return result
            if time.monotonic() >= deadline:
                self.fail(f"{path} 대기 초과 {result}")
            time.sleep(0.03)

    def create(self, phone_ai="none"):
        return self.request("/jobs", dict(title="통합 검사", goal="시험", phone_ai=phone_ai))["job"]["job_id"]

    def test_phone_approval_dispatch_replay_and_event_cursor(self):
        self.start(attempts=[dict(status="done"), dict(status="done")])
        key = self.create()
        path = f"/jobs/{key}"
        result = self.request(path + "/plan", plan(dependencies=True))
        self.assertEqual(result["plan"]["order"], ["first", "second"])
        approval = result["approval"]
        self.assertEqual(approval["status"], "pending")
        state = self.request(f"/state?job_id={key}")
        self.assertEqual(state["job"]["status"], "approval_pending")
        self.assertEqual([task["status"] for task in state["tasks"]], ["pending", "pending"])
        self.assertEqual(self.request("/api/live", prefix="")["jobs"], [])
        decision = dict(channel="phone", approval_id=approval["approval_id"], idempotency_key="phone-once")
        granted = self.request(path + "/approve", decision)
        self.assertEqual((granted["status"], granted["channel"]), ("granted", "phone"))
        self.assertTrue(self.request(path + "/approve", decision)["replayed"])
        self.request(path + "/reject", dict(channel="pc"), status=409, code="already_decided")
        state = self.wait_for(f"/state?job_id={key}", lambda s: s["job"]["status"] == "done")
        self.assertEqual(state["job"]["progress"], 100)
        self.assertEqual([task["status"] for task in state["tasks"]], ["done", "done"])
        self.assertEqual(self.request("/jobs?limit=1")["jobs"][0]["job_id"], key)
        page = self.request(f"/events?job_id={key}")
        rows = page["events"]
        self.assertEqual(page["last_event_id"], rows[-1]["event_id"])
        self.assertEqual(rows[-1]["event_type"], "job.done")
        self.assertEqual([r["event_type"] for r in rows if r["event_type"].startswith("approval.")],
                         ["approval.pending", "approval.granted"])
        self.assertEqual([(r["event_type"], r["task_id"]) for r in rows
                          if r["event_type"] in ("task.started", "task.done")],
                         [("task.started", "first"), ("task.done", "first"),
                          ("task.started", "second"), ("task.done", "second")])
        after = rows[-3]["event_id"]
        self.assertEqual(self.request(f"/events?job_id={key}&after={after}&limit=1")["events"], rows[-2:-1])

    def test_cross_job_approval_and_invalid_plan(self):
        self.start()
        first, second = self.create(), self.create()
        cycle = plan(dependencies=True)
        cycle["tasks"][0]["depends_on"] = ["second"]
        self.request(f"/jobs/{first}/plan", cycle, status=400, code="bad_request")
        self.assertEqual(self.request(f"/state?job_id={first}")["approvals"], [])
        approval = self.request(f"/jobs/{first}/plan", plan())["approval"]
        self.request(f"/jobs/{second}/plan", plan())
        self.request(f"/jobs/{second}/approve", dict(channel="pc", approval_id=approval["approval_id"]),
                     status=404, code="not_found")
        for key in (first, second):
            self.assertEqual(self.request(f"/state?job_id={key}")["approvals"][0]["status"], "pending")
        self.assertEqual(self.request(f"/jobs/{first}/reject", dict(channel="pc"))["status"], "rejected")

    def test_phone_join_and_stop(self):
        self.start()
        key = self.create("mungchi")
        self.assertEqual(self.request(f"/state?job_id={key}")["job"]["status"], "phone_ai_wait")
        joined = self.request(f"/jobs/{key}/phone-ai", dict(joined=True))
        self.assertTrue(joined["phone_ai"]["joined"])
        stopped = self.request(f"/jobs/{key}/stop", dict(reason="시험 종료"))
        self.assertEqual(stopped["job"]["status"], "stopped")

    def test_talk_mentions_replay_and_error_filters(self):
        self.start(attempts=[dict(status="failed", error="시험 실패")])
        key = self.create()
        self.request(f"/jobs/{key}/plan", plan())
        message = dict(job_id=key, text="@codex 시작", idempotency_key="send-once")
        sent = self.request("/talk", message)
        self.assertEqual((sent["intent"], sent["target"]), ("instruct", "codex"))
        replay = self.request("/talk", message)
        self.assertTrue(replay["replayed"])
        self.assertEqual(replay["event_id"], sent["event_id"])
        path = f"/talk?job_id={key}&agent="
        messages = self.request(path + "codex&kind=user")["messages"]
        self.assertEqual([m["event_id"] for m in messages], [sent["event_id"]])
        self.assertEqual(self.request(path + "codex&errors=1")["messages"], [])
        self.request(f"/jobs/{key}/approve", dict(channel="pc"))
        self.wait_for(f"/state?job_id={key}", lambda s: s["job"]["status"] == "failed")
        errors = self.request(path + "codex&errors=1")["messages"]
        self.assertEqual([(m["text"], m["status"]) for m in errors], [("시험 실패", "failed")])
        self.assertEqual(self.request(path + "claude&errors=1")["messages"], [])
        self.assertEqual(self.request("/talk/threads?limit=1")["threads"][0]["job_id"], key)

    def test_media_metadata_type_size_and_path_boundary(self):
        self.start()
        key = self.create()
        info = dict(job_id=key, kind="image", path="asset.png", caption="미리보기")
        asset = self.root / info["path"]
        asset.write_bytes(PNG)
        item = self.request("/media", info)["media"]
        self.assertEqual(set(item), {"path", "kind", "sha256", "bytes", "mime", "thumb", "caption"})
        self.assertEqual(item["path"], info["path"])
        self.assertEqual((item["bytes"], item["mime"]), (len(PNG), "image/png"))
        self.assertEqual(item["sha256"], hashlib.sha256(PNG).hexdigest())
        for raw in (b"GIF89a", PNG + b"1"):
            with self.subTest(size=len(raw)):
                asset.write_bytes(raw)
                self.request("/media", info, status=400, code="bad_request")
        with tempfile.TemporaryDirectory() as outside:
            external = Path(outside) / "external.png"
            external.write_bytes(PNG)
            self.request("/media", dict(info, path=str(external)), status=400, code="bad_request")
        self.assertEqual(self.request(f"/media?job_id={key}")["items"], [item])
        self.assertEqual(self.request(f"/state?job_id={key}")["media"], [item])

    def test_projects_git_sort_dirty_and_hidden(self):
        self.start()
        for day, name in enumerate(("alpha", "zulu", "secret", ".hidden"), 1):
            repo = self.root / "repos" / name
            repo.mkdir(parents=True)
            _git(repo, "init", "-b", "main")
            _git(repo, "commit", "--allow-empty", "-m", name, date=f"2026-01-{day:02}T00:00:00+00:00")
        (self.root / "repos/zulu/untracked.txt").touch()
        rows = self.request("/projects?refresh=1")["projects"]
        self.assertEqual([(r["name"], r["dirty"]) for r in rows], [("zulu", True), ("alpha", False)])
        self.assertNotIn(str(self.root), str(rows))

    def read_frame(self, response, *, ping=False):
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            line = response.readline()
            if line == b": ping\n":
                self.assertEqual(response.readline(), b"\n")
                if ping:
                    return
                continue
            self.assertFalse(ping, line)
            self.assertRegex(line, rb"^id: evt-\d+\n$")
            event = response.readline()
            data = response.readline()
            self.assertTrue(event.startswith(b"event: "), event)
            self.assertTrue(data.startswith(b"data: "), data)
            self.assertEqual(response.readline(), b"\n")
            return line[4:].strip().decode(), event[7:].strip().decode(), json.loads(data[6:])
        self.fail("SSE 프레임 대기 초과")

    def test_stream_snapshot_live_heartbeat_reconnect_and_cleanup(self):
        self.start()
        key = self.create()
        path = PREFIX + f"/stream?job_id={key}"
        with self.response(path, timeout=3) as stream:
            self.assertEqual(stream.status, 200)
            self.assertEqual(stream.headers.get_content_type(), "text/event-stream")
            _, event, data = self.read_frame(stream)
            self.assertEqual((event, data["job"]["job_id"]), ("snapshot", key))
            self.assertEqual(self.request("/health")["subscribers"], 1)
            self.read_frame(stream, ping=True)
            self.create()  # 다른 작업의 이벤트는 들어오지 않아야 한다.
            sent = self.request("/talk", dict(job_id=key, text="진행"))
            cursor, event, data = self.read_frame(stream)
            self.assertEqual((cursor, event), (sent["event_id"], "chat.user"))
            self.assertEqual((data["event_id"], data["payload"]["text"]), (cursor, "진행"))
        self.wait_for("/health", lambda h: h["subscribers"] == 0)
        missed = self.request("/talk", dict(job_id=key, text="다음"))
        with self.response(path, timeout=3, headers={"Last-Event-ID": cursor}) as stream:
            self.assertEqual(self.read_frame(stream)[:2], (cursor, "snapshot"))
            self.assertEqual(self.read_frame(stream)[:2], (missed["event_id"], "chat.user"))
            self.read_frame(stream, ping=True)
        self.wait_for("/health", lambda h: h["subscribers"] == 0)

    def test_stream_shutdown_and_query_cursor(self):
        self.start()
        key = self.create()
        cursor = self.request("/events")["last_event_id"]
        sent = self.request("/talk", dict(job_id=key, text="연결 종료 시험"))
        with self.response(PREFIX + f"/stream?last_event_id={cursor}", timeout=3) as stream:
            self.assertEqual(self.read_frame(stream)[:2], (cursor, "snapshot"))
            self.assertEqual(self.read_frame(stream)[:2], (sent["event_id"], "chat.user"))
            self.shutdown()
            # 계속 오는 ping에 막히지 않도록 종료까지 읽을 양을 제한한다.
            self.assertLess(len(stream.read(128)), 128)

    def test_auth_body_limit_and_validation(self):
        self.start()
        for route, payload in (("/health", None), ("/stream", None), ("/jobs", {"goal": "test"})):
            self.request(route, payload, auth=False, status=401)
        health = self.request("/health")
        self.assertTrue(health["enabled"])
        self.assertTrue(health["boot_id"])
        self.assertEqual((health["queue"], health["restored"]), (0, {"jobs": 0, "queue": 0}))
        body = b'{"goal":"size"}'.ljust(64 * 1024)
        for raw in (body + b" ", b"[]", b"{", b'{"goal":"\\ud800"}', b'{"goal":"bad","x":NaN}'):
            with self.subTest(size=len(raw)):
                self.request("/jobs", raw, status=400, code="bad_request")
        self.assertEqual(self.request("/jobs")["jobs"], [])
        self.request("/jobs", body)
        self.request("/state", status=400, code="bad_request")
        self.request("/events?after=oops", status=400, code="bad_request")
        self.request("/jobs?limit=1&limit=2", status=400, code="bad_request")
        self.request("/state?job_id=job_000000000000", status=404, code="not_found")
        self.request("/unknown", status=404, code="not_found")

    def test_disabled_and_existing_office_routes(self):
        self.start(enabled=False)
        self.request("/jobs", {"goal": "test"}, status=503, code="chef_disabled")
        self.request("/health", status=503, code="chef_disabled")
        self.request("/stream", status=503, code="chef_disabled")
        self.assertFalse((self.root / "_work/chef").exists())
        health = self.request("/health", auth=False, prefix="")
        self.assertEqual(health["service"], office.SERVICE_NAME)
        live = self.request("/api/live", prefix="")
        self.assertTrue(live["boot_id"])
        self.assertEqual(live["jobs"], [])


if __name__ == "__main__":
    unittest.main()
