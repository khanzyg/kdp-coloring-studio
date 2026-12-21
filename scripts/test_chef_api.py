"""셰프 API를 임시 브리지의 실제 HTTP와 SSE로 검사한다. 운영 서버와 AI는 쓰지 않는다."""

import base64
from contextlib import contextmanager
import hashlib
import http.client
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, call, patch

import pc_office_server as office
from chef import ChefError, api, dag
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


class InstanceLockTests(unittest.TestCase):
    """복구 전 배타 잠금과 종료·초기화 실패 뒤 재획득을 확인한다."""

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.state = self.root / "state"
        self.enterContext(patch.dict(os.environ, CHEF_ENABLED="true"))
        self.lock = self.state / "instance.lock"

    def build(self):
        app = api.build_chef_app(self.root, executor=FakeExecutor([]), state_dir=self.state)
        self.addCleanup(app.close)
        return app

    def test_lock_metadata_contention_and_restart(self):
        owner = self.build()
        previous = self.lock.read_bytes()
        meta = json.loads(previous)
        self.assertEqual(meta["pid"], os.getpid())
        self.assertEqual(meta["boot_id"], owner.engine.events.boot_id)
        self.assertTrue(meta["started_at"])
        with patch.object(api, "EventLog") as events, self.assertRaises(ChefError) as caught:
            self.build()
        self.assertEqual(caught.exception.code, "instance_locked")
        events.assert_not_called()
        child = """from chef.instance import acquire_instance
from chef import ChefError
from pathlib import Path
import sys
try:
    lock, _ = acquire_instance(Path(sys.argv[1]))
except ChefError as exc:
    print(exc.code)
else:
    lock.close()
    print('unexpectedly acquired')
"""
        result = subprocess.run([sys.executable, "-B", "-X", "utf8", "-c", child, str(self.state)],
                                cwd=Path(__file__).parent, capture_output=True, timeout=10, check=True)
        self.assertEqual(result.stdout.strip(), b"instance_locked")
        self.assertEqual(self.lock.read_bytes(), previous)
        owner.close()
        owner.close()
        restarted = self.build()
        self.assertNotEqual(restarted.engine.events.boot_id, meta["boot_id"])
        self.assertEqual(json.loads(self.lock.read_bytes())["boot_id"], restarted.engine.events.boot_id)

    def test_startup_failure_releases_lock(self):
        with patch.object(api.ChefEngine, "resume_on_boot", side_effect=RuntimeError), self.assertRaises(RuntimeError):
            self.build()
        self.assertTrue(self.build().enabled)


class ChefHTTPTests(unittest.TestCase):
    """실제 브리지 경로, 인증, 직렬화, 엔진, 파일 저장과 연결 정리를 함께 확인한다."""

    def start(self, *, enabled=True, attempts=(), locked=False):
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
        load = ChefConfig.load
        self.enterContext(patch.object(ChefConfig, "load", side_effect=lambda repo_root=None, **kwargs:
                                       load(repo_root or self.root, **kwargs)))
        self.enterContext(patch.object(office, "REPO_ROOT", self.root))
        self.enterContext(patch.object(office.BridgeHandler, "log_message", lambda *args: None))
        self.enterContext(patch.object(api, "HEARTBEAT_SECONDS", 0.1))
        self.enterContext(patch.object(api, "SubprocessExecutor", return_value=FakeExecutor(attempts)))
        # Standalone, legacy Chef fixture. Unified bridge authorization is exercised
        # independently in test_chef_unified with the real ledger and server contract.
        standalone = api.build_chef_app
        def build_standalone(*args, **kwargs):
            kwargs.update(unified=False, approval_db=None)
            return standalone(*args, **kwargs)
        self.enterContext(patch.object(api, "build_chef_app", side_effect=build_standalone))
        if locked:
            os.environ["CHEF_STATE_DIR"] = str(self.root / "shared")
            self.owner = api.build_chef_app(self.root)
            self.addCleanup(self.owner.close)
        callers = self.root / "callers.json"
        entries = [dict(id="agent-" + role, role=role,
                        token_sha256=office.office_callers.hash_token("test-" + role))
                   for role in ("read", "exec")]
        callers.write_text(json.dumps({"callers": entries}), encoding="utf-8")
        server = office.OfficeBridgeServer(
            ("127.0.0.1", 0), office.BridgeHandler, token="test-only", presets={},
            token_file=None, tunnel_file=None, state_file=None, save_minutes_enabled=False,
            inbox_dir=self.root / "inbox", projects=office.ProjectRegistry(None, self.root), callers_file=callers)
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
                fields.setdefault("Authorization", "Bearer test-only")
            # 브라우저로 연 PC 화면을 흔한다 — 사람 결정(승인·거절)의 조건이다.
            fields.setdefault("Origin", f"http://127.0.0.1:{self.address[1]}")
            fields.setdefault(office.LOCAL_CLIENT_HEADER, office.LOCAL_CLIENT_VALUE)
            if payload is not None:
                fields["Content-Type"] = "application/json"
                if not isinstance(payload, bytes):
                    payload = json.dumps(payload, ensure_ascii=False).encode()
            conn.request("GET" if payload is None else "POST", path, body=payload, headers=fields)
            with conn.getresponse() as response:
                yield response
        finally:
            conn.close()

    def request(self, path, payload=None, *, status=200, code=None, auth=True, prefix=PREFIX, headers=None):
        with self.response(prefix + path, payload, auth=auth, headers=headers) as response:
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

    def test_job_project_must_be_the_current_repository(self):
        self.start()
        self.request("/jobs", dict(goal="다른 저장소", project_id="other"),
                     status=400, code="unsupported_project")
        self.assertEqual(self.request("/jobs")["jobs"], [])
        self.request("/jobs", dict(goal="현재 저장소", project_id=self.root.name))
        self.create()
        self.assertEqual(len(self.request("/jobs")["jobs"]), 2)

    def held_job(self, *, quota=False):
        """첫 과제 완료 후 두 번째 과제에서 한도 소진 또는 산출물 누락으로 보류한다."""
        key = self.create()
        spec = plan(dependencies=True)
        if quota:
            spec["tasks"][1].update(backups=[])
        else:
            spec["tasks"][1].update(write_scope=["out"], outputs=["out/result"])
        self.request(f"/jobs/{key}/plan", spec)
        self.request(f"/jobs/{key}/approve", {})
        state = self.wait_for(f"/state?job_id={key}", lambda s: s["job"]["status"] == "needs_human")
        if quota:
            self.assertEqual(self.server.chef.engine.store.latest_attempt(key, "second")["status"], "quota")
        else:
            self.assertEqual(state["job"]["reason"], "outputs_missing")
        return key

    def test_resume_only_incomplete_tasks(self):
        self.start(attempts=[dict(status="done"), dict(status="quota"), dict(status="done")] * 2)
        for status in ("needs_human", "stopped"):
            with self.subTest(status=status):
                key = self.held_job(quota=True)
                if status == "stopped":
                    # 승인 후 사용자의 중단 요청 없이 멈춘 저장 상태를 재현한다.
                    engine = self.server.chef.engine
                    job = engine.store.load_job(key)
                    job.update(status="stopped", reason="interrupted")
                    engine.store.save_job(job)
                    engine.resume_on_boot()
                path = f"/jobs/{key}/resume"
                self.assertEqual(self.request(path, {})["job"]["job_id"], key)
                self.wait_for(f"/state?job_id={key}", lambda s: s["job"]["status"] == "done")
                events = self.request(f"/events?job_id={key}")["events"]
                self.assertEqual([e["task_id"] for e in events if e["event_type"] == "task.started"],
                                 ["first", "second", "second"])
                self.request(path, {}, status=400, code="bad_state")

    def test_resume_refuses_blocked_or_changed_plan_and_needs_human_for_user_stop(self):
        self.start(attempts=[dict(status="done")] * 8)
        key = self.create()
        self.request(f"/jobs/{key}/plan", plan())
        self.request(f"/jobs/{key}/resume", {}, status=400, code="bad_state")
        self.request(f"/jobs/{key}/reject", {})
        self.request(f"/jobs/{key}/resume", {}, status=400)
        engine = self.server.chef.engine
        blocked, normal, changed = self.held_job(), self.held_job(), self.held_job()
        for job_id in (blocked, normal):
            self.request(f"/jobs/{job_id}/stop", dict(reason="사용자가 중단함"))
        job = engine.store.load_job(changed)
        job["plan"]["tasks"][1]["action_type"] = "publish"
        engine.store.save_job(job)
        # 중단 전 상태를 '정상 대기'로 바꿔 둔 작업(사용자가 실행 중 멈춘 경우와 같은 모양).
        job = engine.store.load_job(normal)
        job["stopped_from"] = dict(status="ready", reason="")
        engine.store.save_job(job)
        engine.resume_on_boot()
        # 부팅 자동 복구는 사용자가 중단한 작업을 살리지 않는다.
        self.assertEqual(self.request(f"/state?job_id={normal}")["job"]["status"], "stopped")
        # 중단 전 사유(outputs_missing)가 남아 있으면 재개를 거부한다.
        self.request(f"/jobs/{blocked}/resume", {}, status=400, code="bad_state")
        # 외부 AI 는 사람이 중단한 작업을 되살리지 못한다.
        self.request(f"/jobs/{normal}/resume", {}, headers={"Authorization": "Bearer test-exec"},
                     status=403, code="human_required")
        # 사용자가 직접 누른 재개는 다시 배정된다(다시 산출물 누락으로 보류될 뿐).
        resumed = self.request(f"/jobs/{normal}/resume", {})
        self.assertIn(resumed["job"]["status"], ("ready", "running", "queued"))
        self.wait_for(f"/state?job_id={normal}", lambda s: s["job"]["status"] in ("needs_human", "failed"))
        # 명세가 바뀐 작업은 여전히 거부한다.
        self.request(f"/jobs/{changed}/resume", {}, status=400)
        self.assertEqual(self.request(f"/state?job_id={changed}")["job"]["status"], "needs_human")

    def test_publish_requires_its_own_approval_after_local_write(self):
        self.start(attempts=[dict(status="done")] * 3)
        for decision, expected in (("approve", "done"), ("reject", "needs_human")):
            with self.subTest(decision=decision):
                key = self.create()
                path = f"/jobs/{key}"
                spec = plan(dependencies=True)
                spec["tasks"][0].update(action_type="local_write", write_scope=["draft"])
                spec["tasks"][1].update(action_type="publish", write_scope=["public"])
                approval = self.request(path + "/plan", spec)["approval"]
                grant = dict(approval_id=approval["approval_id"], idempotency_key="plan-" + key)
                self.request(path + "/approve", grant)
                state = self.wait_for(f"/state?job_id={key}", lambda s: len(s["approvals"]) == 2)
                self.assertEqual(state["job"]["status"], "approval_pending")
                self.assertEqual([t["status"] for t in state["tasks"]], ["done", "pending"])
                action, = [a for a in state["approvals"] if a["kind"] == "task_action"]
                self.assertEqual(action["status"], "pending")
                self.assertEqual(action["approval_id"], state["job"]["approval_id"])
                payload = dict(task_id="second", action_type="publish", write_scope=["public"])
                self.assertEqual(action["payload"], payload)
                # 행위 승인으로 넘어간 뒤의 옛 승인 번호는 404 가 아니라 409(현재 상태 포함).
                stale = self.request(path + "/approve", grant, status=409, code="already_decided")
                self.assertEqual(stale["current"]["approval_id"], approval["approval_id"])
                self.assertEqual((stale["current"]["status"], stale["current"]["decided_by"],
                                 stale["current"]["channel"]), ("granted", "pc", "pc"))
                self.request(path + "/approve", {}, status=400, code="bad_request")
                self.assertIsNone(self.server.chef.engine.store.latest_attempt(key, "second"))
                result = self.request(path + "/" + decision, dict(approval_id=action["approval_id"],
                                                                   idempotency_key="action-" + key))
                self.assertEqual(result["payload"], payload)
                self.wait_for(f"/state?job_id={key}", lambda s: s["job"]["status"] == expected)
                events = self.request(f"/events?job_id={key}")["events"]
                started = [e["task_id"] for e in events if e["event_type"] == "task.started"]
                self.assertEqual(started, ["first", "second"] if decision == "approve" else ["first"])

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
        remote = {"X-Forwarded-For": "192.0.2.1"}
        decision = dict(channel="pc", actor="local-pc", approval_id=approval["approval_id"],
                        idempotency_key="phone-once")
        granted = self.request(path + "/approve", decision, headers=remote)
        self.assertEqual((granted["status"], granted["channel"], granted["decided_by"]),
                         ("granted", "phone", "mungchi"))
        self.assertTrue(self.request(path + "/approve", decision, headers=remote)["replayed"])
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
        rejected = self.request(f"/jobs/{first}/reject", dict(channel="phone", actor="someone-else"))
        self.assertEqual((rejected["status"], rejected["channel"], rejected["decided_by"]),
                         ("rejected", "pc", "pc"))

    def test_authenticated_exec_and_approval_summary(self):
        self.start(attempts=[dict(status="done")])
        key = self.create()
        spec = plan()
        spec.update(goal="다른 이름의 명세 목표", risk="high", actor="proposer", channel="saved")
        task = spec["tasks"][0]
        task["write_scope"] = ["drafts"]
        task["assignee"]["extra"] = "private-value"
        task["input"]["spec"] = "private-instruction"
        path = f"/jobs/{key}"
        pending = self.request(path + "/plan", spec)["approval"]
        spoof = dict(actor="local-pc", channel="pc", role="exec", caller_id="pc")
        self.request(path + "/approve", spoof, status=403, code="forbidden_role",
                     headers={"Authorization": "Bearer test-read"})
        state = self.request(f"/state?job_id={key}")
        strip = lambda row: {k: v for k, v in row.items() if k != "remaining_s"}
        self.assertEqual([strip(row) for row in state["approvals"]], [strip(pending)])
        self.assertGreater(state["approvals"][0]["remaining_s"], 0)
        self.assertTrue(state["server_time"] and state["server_now"])
        remote = {"X-Forwarded-For": "192.0.2.1"}
        self.request(path + "/approve", spoof, status=403, code="human_required",
                     headers={**remote, "Authorization": "Bearer test-exec"})
        decision = self.request(path + "/approve", spoof, headers=remote)
        self.assertEqual((decision["decided_by"], decision["channel"]), ("mungchi", "phone"))
        after = strip(self.request(f"/state?job_id={key}")["approvals"][0])
        self.assertEqual(dict(ok=True, **after), {k: v for k, v in decision.items() if k != "remaining_s"})
        for row in (pending, decision):
            self.assertEqual(row["summary"], spec["goal"])
            self.assertEqual(row["risk"], "high")
            self.assertEqual(row["tasks"], [dict(task_id="first", title="초안", write_scope=["drafts"],
                                                assignee=dict(agent="codex", model="test"))])
            self.assertEqual(row["spec_sha256"], dag.validate_plan(spec).spec_hash())
            self.assertNotIn("private-", str(row))
            self.assertNotIn("payload", row)
            self.assertNotIn("idempotency_key", row)
        audit = [event["payload"] for event in self.request(f"/events?job_id={key}")["events"]
                 if event["event_type"] == "approval.granted"]
        self.assertEqual([(row["decided_by"], row["channel"]) for row in audit], [("mungchi", "phone")])

    def test_custom_exec_cannot_decide_even_on_loopback(self):
        self.start(attempts=[dict(status="done")])
        key = self.create()
        path = f"/jobs/{key}"
        pending = self.request(path + "/plan", plan())["approval"]
        for action in ("approve", "reject"):
            for loopback in (True, False):
                with self.subTest(action=action, loopback=loopback):
                    headers = {"Authorization": "Bearer test-exec"}
                    if not loopback:
                        headers["X-Forwarded-For"] = "192.0.2.1"
                    spoof = dict(caller_kind="local" if loopback else "legacy", caller_id="pc",
                                 actor="mungchi", channel="pc", loopback=True, role="exec",
                                 approval_id=pending["approval_id"])
                    self.request(path + "/" + action, spoof, headers=headers, status=403, code="human_required")
            # 구형 호출 코드가 인증 종류를 빠뜨려도 ID와 루프백만으로 사람으로 간주하지 않는다.
            status, result = api.dispatch(self.server.chef, "POST", PREFIX + path + "/" + action, {}, {},
                                          caller_id="pc", caller_role="exec", loopback=True)
            self.assertEqual((status, result["code"]), (403, "human_required"))
        strip = lambda row: {k: v for k, v in row.items() if k != "remaining_s"}
        self.assertEqual([strip(a) for a in self.request(f"/state?job_id={key}")["approvals"]],
                         [strip(pending)])
        self.assertIsNone(self.server.chef.engine.store.latest_attempt(key, "first"))
        local = self.request(path + "/approve", dict(actor="mungchi", channel="phone", caller_kind="custom"))
        self.assertEqual((local["status"], local["decided_by"], local["channel"]), ("granted", "pc", "pc"))
        self.wait_for(f"/state?job_id={key}", lambda s: s["job"]["status"] == "done")

    def test_custom_exec_cannot_delegate_to_itself(self):
        self.start()
        headers = {"Authorization": "Bearer test-exec"}
        for options in (dict(auto_approve=True), dict(auto_approve_steps=["step1_spec"])):
            with self.subTest(options=options):
                body = dict(goal="위임 시도", caller_kind="local", actor="pc", delegated_by="user", **options)
                self.request("/jobs", body, headers=headers, status=403, code="human_required")
        self.assertEqual(self.request("/jobs")["jobs"], [])
        # 일반 작업 접수와 명세 제출은 여전히 허용되며, 명세에 넣은 위임 지시는 효력이 없다.
        key = self.request("/jobs", dict(goal="일반 접수"), headers=headers)["job"]["job_id"]
        spec = dict(plan(), auto_approve=True, auto_approve_steps=["step1_spec"])
        approval = self.request(f"/jobs/{key}/plan", spec, headers=headers)["approval"]
        self.assertEqual(approval["status"], "pending")

    def test_auto_grant_audit_and_publish_still_pending(self):
        self.start(attempts=[dict(status="done")])
        job = self.request("/jobs", dict(goal="초안 후 게시", auto_approve=True))["job"]
        key = job["job_id"]
        steps = job["auto_approve_steps"]
        self.assertIs(job["auto_approve"], True)
        self.assertCountEqual(steps, ["step1_spec", "local_write", "draft", "read"])
        spec = plan(dependencies=True)
        spec["tasks"][0].update(action_type="local_write", write_scope=["draft"])
        spec["tasks"][1].update(action_type="publish", write_scope=["public"])
        approval = self.request(f"/jobs/{key}/plan", spec)["approval"]
        self.assertEqual((approval["kind"], approval["status"], approval["decided_by"], approval["channel"]),
                         ("step1_spec", "granted", "auto", "auto"))
        self.assertEqual(approval["payload"], dict(delegated_by="user", delegated_steps=steps))
        self.assertEqual(approval["spec_sha256"], dag.validate_plan(spec).spec_hash())
        state = self.wait_for(f"/state?job_id={key}", lambda s: len(s["approvals"]) == 2)
        strip = lambda row: {k: v for k, v in row.items() if k != "remaining_s"}
        self.assertIn(strip(approval), [strip(row) for row in state["approvals"]])
        self.assertEqual(state["job"]["status"], "approval_pending")
        action, = [a for a in state["approvals"] if a["kind"] == "task_action"]
        self.assertEqual((action["status"], action["payload"]["action_type"]), ("pending", "publish"))
        self.assertEqual(action["approval_id"], state["job"]["approval_id"])
        self.assertEqual([task["status"] for task in state["tasks"]], ["done", "pending"])
        self.assertIsNone(self.server.chef.engine.store.latest_attempt(key, "second"))
        rows = self.request(f"/events?job_id={key}")["events"]
        audit = [e for e in rows if e["event_type"] in ("job.delegation", "approval.auto_granted")]
        self.assertEqual([(e["event_type"], e["actor"]) for e in audit],
                         [("job.delegation", "user"), ("approval.auto_granted", "auto")])
        for event in audit:
            self.assertEqual(event["payload"]["delegated_by"], "user")
            self.assertEqual(event["payload"]["delegated_steps"], steps)
        self.assertEqual(audit[1]["payload"]["channel"], "auto")
        self.assertEqual(audit[1]["payload"]["approval_id"], approval["approval_id"])
        self.assertNotIn("approval.granted", [event["event_type"] for event in rows])

    def test_publish_first_keeps_spec_response_and_requires_human_action(self):
        self.start()
        key = self.request("/jobs", dict(goal="즉시 게시", auto_approve=True))["job"]["job_id"]
        path = f"/jobs/{key}"
        spec = plan()
        spec["tasks"][0].update(action_type="publish", write_scope=["public"])
        granted = self.request(path + "/plan", spec)["approval"]
        self.assertEqual((granted["kind"], granted["status"]), ("step1_spec", "granted"))
        state = self.wait_for(f"/state?job_id={key}", lambda s: len(s["approvals"]) == 2)
        action, = [a for a in state["approvals"] if a["kind"] == "task_action"]
        self.assertEqual((action["status"], action["payload"]["action_type"]), ("pending", "publish"))
        self.assertEqual(state["job"]["approval_id"], action["approval_id"])
        for decision in ("approve", "reject"):
            with self.subTest(decision=decision):
                self.request(path + "/" + decision, dict(approval_id=action["approval_id"]),
                             headers={"Authorization": "Bearer test-exec"}, status=403, code="human_required")
        strip = lambda rows: [{k: v for k, v in row.items() if k != "remaining_s"} for row in rows]
        self.assertEqual(strip(self.request(f"/state?job_id={key}")["approvals"]), strip(state["approvals"]))
        self.assertIsNone(self.server.chef.engine.store.latest_attempt(key, "first"))

    def test_explicit_delegation_only_applies_to_selected_step_and_job(self):
        self.start(attempts=[dict(status="done")])
        remote = {"X-Forwarded-For": "192.0.2.1"}
        delegated = self.request("/jobs", dict(goal="명세만", auto_approve_steps=["step1_spec"]),
                                 headers=remote)["job"]
        key = delegated["job_id"]
        self.assertIs(delegated["auto_approve"], True)
        self.assertEqual(delegated["auto_approve_steps"], ["step1_spec"])
        granted = self.request(f"/jobs/{key}/plan", plan())["approval"]
        self.assertEqual(granted["status"], "granted")
        self.assertEqual(granted["payload"]["delegated_steps"], ["step1_spec"])
        self.wait_for(f"/state?job_id={key}", lambda s: s["job"]["status"] == "done")
        for options in ({}, dict(auto_approve=False), dict(auto_approve_steps=[]),
                        dict(auto_approve=False, auto_approve_steps=["step1_spec"]),
                        dict(auto_approve=True, auto_approve_steps=["draft"])):
            with self.subTest(options=options):
                other = self.request("/jobs", dict(goal="직접 명세 승인", **options))["job"]
                other_key = other["job_id"]
                self.assertNotEqual(other_key, key)
                pending = self.request(f"/jobs/{other_key}/plan", plan())["approval"]
                self.assertEqual(pending["status"], "pending")
                self.assertIsNone(self.server.chef.engine.store.latest_attempt(other_key, "first"))

    def test_invalid_auto_approval_is_rejected_before_job_creation(self):
        self.start()
        invalid = [dict(auto_approve=value) for value in (1, "true", None, [])]
        invalid += [dict(auto_approve_steps=value) for value in (
            ["payment"], ["step1_spec", "publish"], ["unknown"], ["*"], [None], [{}], "read", True, None)]
        for options in invalid:
            with self.subTest(options=options):
                self.request("/jobs", dict(goal="잘못된 위임", **options), status=400, code="bad_auto_approve")
        self.assertEqual(self.request("/jobs")["jobs"], [])

    def test_ephemeral_bridge_owns_temporary_state(self):
        self.start()
        root = self.server.chef.cfg.state_root()
        self.assertFalse((self.root / "_work/chef").exists())
        self.assertTrue((root / "instance.lock").is_file())
        self.shutdown()
        self.assertFalse(root.exists())

    def test_instance_locked_only_disables_chef(self):
        self.start(locked=True)
        self.request("/health", auth=False, status=401)
        self.assertEqual(self.request("/health"), dict(ok=True, enabled=False, reason="instance_locked"))
        self.request("/jobs", status=503, code="chef_disabled")
        self.assertEqual(self.request("/health", auth=False, prefix="")["service"], office.SERVICE_NAME)
        self.assertEqual(self.request("/api/live", prefix="")["jobs"], [])
        self.assertEqual(self.owner.engine.list_jobs(), [])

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

    def test_talk_explicit_intent_and_instruction_length(self):
        self.start()
        key = self.create()
        self.request(f"/jobs/{key}/plan", plan())
        message = "정지" + "가" * 3998
        self.request("/talk", dict(job_id=key, text="확인", intent="unknown"),
                     status=400, code="bad_request")
        self.request("/talk", dict(job_id=key, text=message + "가", intent="instruct"),
                     status=400, code="instruction_too_long")
        sent = self.request("/talk", dict(job_id=key, text=message, intent="instruct"))
        self.assertEqual(sent["intent"], "instruct")
        rows = self.request(f"/talk?job_id={key}&kind=user")["messages"]
        self.assertEqual([row["event_id"] for row in rows], [sent["event_id"]])
        self.assertTrue(rows[0]["text"].startswith(message[:100]))
        instruction = self.server.chef.engine.store.jobs / key / "instructions" / "first.md"
        self.assertEqual(instruction.read_text(encoding="utf-8"), message + "\n")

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

    def test_quick_plan_endpoint_and_human_gate(self):
        self.start()
        fake_plan = {
            "agent": "codex",
            "model": "gpt-6.3-astra",
            "title": "빠른 제안",
            "summary": "요약",
            "prompt": "실행 프롬프트",
            "steps": ["1단계"],
        }
        seen = {}

        def fake_propose(cfg, text, agent=None, timeout_s=75.0):
            seen["text"] = text
            seen["agent"] = agent
            return dict(fake_plan)

        with patch.object(api.quickplan, "propose", side_effect=fake_propose):
            res = self.request("/quick-plan", dict(text="초안 전략 짜줘", agent="codex"))
            self.assertEqual(seen, dict(text="초안 전략 짜줘", agent="codex"))
            for key, value in fake_plan.items():
                self.assertEqual(res[key], value)
            self.request("/quick-plan", dict(text="비사람 호출"),
                         headers={"Authorization": "Bearer test-exec"},
                         status=403, code="human_required")
        for err_code, http_status in (("bad_agent", 400), ("quota", 429), ("busy", 429),
                                      ("agent_failed", 502), ("timeout", 504)):
            with self.subTest(err_code=err_code):
                with patch.object(api.quickplan, "propose", side_effect=ChefError(err_code, "오류")):
                    self.request("/quick-plan", dict(text="오류 전파"), status=http_status, code=err_code)

    def test_dispatch_idempotency_and_validation(self):
        self.start(attempts=[dict(status="done")])
        payload = dict(prompt="새 초안 파일 만들기", agent="codex", idempotency_key="disp-1")
        self.request("/dispatch", payload, headers={"Authorization": "Bearer test-exec"},
                     status=403, code="human_required")
        self.request("/dispatch", dict(prompt="키 누락", agent="codex"),
                     status=400, code="bad_request")
        self.request("/dispatch", dict(prompt="잘못된 에이전트", agent="unknown", idempotency_key="disp-bad"),
                     status=400, code="bad_agent")
        first = self.request("/dispatch", payload)
        self.assertFalse(first["replayed"])
        self.assertTrue(first["job_id"].startswith("job_"))
        self.assertTrue(first["approval_id"].startswith("apr_"))
        self.assertIsInstance(first["queued"], bool)
        self.assertIsInstance(first["queue_position"], int)
        second = self.request("/dispatch", payload)
        self.assertTrue(second["replayed"])
        self.assertEqual(second["job_id"], first["job_id"])
        self.assertEqual(second["approval_id"], first["approval_id"])
        state = self.wait_for(f"/state?job_id={first['job_id']}", lambda s: s["job"]["status"] == "done")
        self.assertEqual(state["job"]["progress"], 100)
        self.assertEqual([t["task_id"] for t in state["tasks"]], ["t1"])

    def test_dispatch_replay_retries_pending_approval_after_queue_full(self):
        self.start(attempts=[dict(status="done")])
        payload = dict(prompt="포화 후 재시도", agent="codex", idempotency_key="disp-full")
        engine = self.server.chef.engine
        with patch.object(engine, "_check_capacity", side_effect=ChefError("queue_full", "포화")):
            for _ in range(2):
                self.request("/dispatch", payload, status=429, code="queue_full")
        pending, = self.request("/jobs")["jobs"]
        self.assertEqual(pending["status"], "approval_pending")
        result = self.request("/dispatch", payload)
        self.assertTrue(result["replayed"])
        self.assertEqual(result["job_id"], pending["job_id"])
        self.assertEqual(result["approval_id"], pending["approval_id"])
        self.assertNotEqual(result["status"], "approval_pending")
        self.assertEqual(result["queue_position"], 0)
        state = self.wait_for(f"/state?job_id={pending['job_id']}", lambda s: s["job"]["status"] == "done")
        self.assertEqual([a["status"] for a in state["approvals"]], ["granted"])

    def test_dispatch_replay_leaves_task_action_pending(self):
        self.start()
        payload = dict(prompt="별도 승인", agent="codex", idempotency_key="disp-action")
        with patch("chef.engine.action_requires_approval", return_value=True):
            first = self.request("/dispatch", payload)
            result = self.request("/dispatch", payload)
        self.assertTrue(result["replayed"])
        self.assertEqual(result["status"], "approval_pending")
        state = self.request(f"/state?job_id={first['job_id']}")
        action, = [a for a in state["approvals"] if a["kind"] == "task_action"]
        self.assertEqual((result["approval_id"], action["status"]), (action["approval_id"], "pending"))

    def test_dispatch_with_phone_ai_attaches_pending_plan_on_join(self):
        self.start(attempts=[dict(status="done")])
        payload = dict(
            prompt="폰 AI 합류 후 진행할 작업",
            title="합류 시험",
            agent="claude",
            phone_ai="mungchi",
            idempotency_key="disp-phone-1",
        )
        res = self.request("/dispatch", payload)
        job_id = res["job_id"]
        self.assertEqual(res["status"], "phone_ai_wait")
        self.assertTrue(res["awaiting_phone"])
        self.assertFalse(res["replayed"])
        pending_path = self.server.chef.engine.store._dir(job_id) / "pending_plan.json"
        self.assertTrue(pending_path.is_file())
        original = pending_path.read_bytes()
        pending_path.unlink()
        replay = self.request("/dispatch", payload)
        self.assertEqual(replay, dict(res, replayed=True))
        self.assertEqual(replay["queue_position"], 0)
        self.assertEqual(pending_path.read_bytes(), original)
        with patch.object(api.office_permissions, "write_private_atomic") as write:
            self.assertEqual(self.request("/dispatch", payload), replay)
            write.assert_not_called()
        self.request(f"/jobs/{job_id}/phone-ai", dict(joined=True))
        self.assertFalse(pending_path.exists())
        state = self.request(f"/state?job_id={job_id}")
        self.assertEqual(state["job"]["status"], "approval_pending")
        self.assertTrue(state["job"].get("approval_id", "").startswith("apr_"))
        self.assertEqual([t["task_id"] for t in state["tasks"]], ["t1"])
        stored = self.server.chef.engine.store.load_job(job_id)
        self.assertEqual(stored["plan"]["chef"]["primary"], "claude")
        resumed = self.request("/dispatch", payload)
        self.assertTrue(resumed["replayed"])
        self.assertFalse(resumed["awaiting_phone"])
        self.assertEqual(resumed["approval_id"], state["job"]["approval_id"])
        # 폰 AI 입장 뒤의 재전송은 명세 승인까지 대신하지 않는다 — 승인은 사람이 한 번 더.
        self.assertEqual(resumed["status"], "approval_pending")
        still = self.request(f"/state?job_id={job_id}")["approvals"]
        self.assertEqual([a["status"] for a in still if a["kind"] == "step1_spec"], ["pending"])
        self.request(f"/jobs/{job_id}/approve", dict(approval_id=resumed["approval_id"]))
        self.wait_for(f"/state?job_id={job_id}", lambda s: s["job"]["status"] == "done")

    def test_media_upload_and_serve_file(self):
        self.start()
        key = self.create()
        png_b64 = base64.b64encode(PNG).decode("ascii")
        uploaded = self.request("/media/upload", dict(
            job_id=key, name="sample.png", mime="image/png", data=png_b64, caption="업로드 시험",
        ))["media"]
        digest = hashlib.sha256(PNG).hexdigest()
        self.assertEqual(uploaded["sha256"], digest)
        self.assertEqual(uploaded["mime"], "image/png")
        self.assertEqual(uploaded["bytes"], len(PNG))

        with self.response(PREFIX + f"/media/file?id={digest}&variant=view") as resp:
            self.assertEqual(resp.status, 200)
            self.assertEqual(resp.headers.get_content_type(), "image/png")
            self.assertEqual(resp.headers.get("Cache-Control"), "private, max-age=300")
            self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")
            self.assertEqual(resp.read(), PNG)

        with self.response(PREFIX + f"/media/file?id={digest}&variant=thumb") as resp:
            self.assertEqual(resp.status, 200)
            self.assertEqual(resp.headers.get("Cache-Control"), "private, max-age=300")
            self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")
            self.assertTrue(resp.read())

        oversized = PNG + b"\x00" * (8 * 1024 * 1024 + 1 - len(PNG))
        self.request("/media/upload", dict(
            job_id=key, name="big.png", mime="image/png",
            data=base64.b64encode(oversized).decode("ascii"),
        ), status=400, code="bad_media")

        self.request("/media/upload", dict(
            job_id=key, name="note.txt", mime="text/plain",
            data=base64.b64encode(b"hello").decode("ascii"),
        ), status=400, code="bad_media")

        self.request("/media/upload", dict(
            job_id=key, name="fake.png", mime="image/png",
            data=base64.b64encode(b"GIF89a\x01\x00\x01\x00").decode("ascii"),
        ), status=400, code="bad_media")

        self.request(f"/media/file?id={'0' * 64}&variant=view", status=404, code="media_missing")
        self.request("/media/file?id=bad-id&variant=view", status=400, code="bad_request")
        self.request(f"/media/file?id={digest}&variant=raw", status=400, code="bad_request")

    def test_media_timeout_restored_on_success_and_disconnect(self):
        self.start()
        media = self.request("/media/upload", dict(
            job_id=self.create(), name="sample.png", mime="image/png",
            data=base64.b64encode(PNG).decode("ascii"),
        ))["media"]
        for error, timeout in ((None, None), (TimeoutError(), 3), (BrokenPipeError(), 7)):
            with self.subTest(error=error):
                handler = Mock()
                handler.connection.gettimeout.return_value = timeout
                handler.wfile.write.side_effect = error
                api.serve_media(self.server.chef, handler, {"id": [media["sha256"]]})
                handler.wfile.write.assert_called_once_with(PNG)
                self.assertEqual(handler.connection.settimeout.call_args_list, [call(10), call(timeout)])
                handler._send_json.assert_not_called()
                self.assertEqual(self.server.chef.requests, 0)

    def test_dispatch_classifies_manual_action_and_keeps_approval(self):
        """위험 문장은 local_write 로 자동 승인되지 않고 행위 승인까지 받아야 실행된다."""
        self.start(attempts=[dict(status="done")])
        payload = dict(prompt="이 페이지 발행해", agent="codex", idempotency_key="disp-publish")
        result = self.request("/dispatch", payload)
        self.assertEqual((result["action_type"], result["needs_action_approval"]), ("publish", True))
        self.assertEqual(result["status"], "approval_pending")
        state = self.request(f"/state?job_id={result['job_id']}")
        step1, = state["approvals"]
        self.assertEqual((step1["kind"], step1["status"]), ("step1_spec", "pending"))
        self.assertIsNone(self.server.chef.engine.store.latest_attempt(result["job_id"], "t1"))
        self.request(f"/jobs/{result['job_id']}/approve", dict(approval_id=step1["approval_id"]))
        state = self.wait_for(f"/state?job_id={result['job_id']}", lambda s: len(s["approvals"]) == 2)
        action, = [a for a in state["approvals"] if a["kind"] == "task_action"]
        self.assertEqual(action["payload"]["action_type"], "publish")
        self.assertEqual(state["job"]["status"], "approval_pending")
        self.request(f"/jobs/{result['job_id']}/approve", dict(approval_id=action["approval_id"],
                                                               idempotency_key="pub-1"))
        self.wait_for(f"/state?job_id={result['job_id']}", lambda s: s["job"]["status"] == "done")

    def test_quick_plan_async_ticket_poll_and_cancel(self):
        """비동기 티켓은 폴링으로 결과를 받고, 취소하면 실행도 취소된다."""
        self.start()
        release, started = threading.Event(), threading.Event()

        def slow(cfg, text, agent=None, timeout_s=75.0, cancel_event=None):
            started.set()
            while not release.wait(0.02):
                if cancel_event is not None and cancel_event.is_set():
                    raise ChefError("canceled", "취소된 전략 제안입니다.")
            return dict(proposal=dict(method="요약", agent="codex", prompt="해라"),
                        elapsed_s=0.2, source="agent:codex")

        with patch.object(api.quickplan, "_propose", side_effect=slow):
            first = self.request("/quick-plan", dict(text="전략", **{"async": True}))
            ticket = first["ticket"]
            self.assertTrue(ticket.startswith("qpt_"))
            self.assertTrue(started.wait(5))
            self.assertEqual(self.request(f"/quick-plan/{ticket}")["state"], "running")
            self.assertEqual(self.request(f"/quick-plan/{ticket}/cancel", {})["state"], "canceled")
            self.assertEqual(self.request(f"/quick-plan/{ticket}")["state"], "canceled")
            release.set()
            started.clear()
            second = self.request("/quick-plan", dict(text="전략2", **{"async": True}))["ticket"]
            done = self.wait_for(f"/quick-plan/{second}", lambda r: r["state"] == "proposal")
            self.assertEqual(done["proposal"]["agent"], "codex")
            self.assertEqual(done["source"], "agent:codex")
        self.request("/quick-plan/qpt_000000000000", status=404, code="not_found")

    def test_phone_ai_both_join_idempotency_and_conflict(self):
        self.start(attempts=[dict(status="done")])
        res = self.request("/dispatch", dict(prompt="둘 다 초대", agent="codex", phone_ai="both",
                                             idempotency_key="pa-both"))
        job = res["job_id"]
        self.request(f"/jobs/{job}/phone-ai", dict(joined=True), status=400, code="bad_decision")
        partial = self.request(f"/jobs/{job}/phone-ai",
                               dict(joined=True, who="mungchi", idempotency_key="join-1"))
        self.assertFalse(partial["phone_ai"]["joined"])
        self.assertEqual(partial["status"], "phone_ai_wait")
        full = self.request(f"/jobs/{job}/phone-ai", dict(joined=True, who="molkang"))
        self.assertTrue(full["phone_ai"]["joined"])
        self.assertEqual(full["status"], "approval_pending")
        conflict = self.request(f"/jobs/{job}/phone-ai", dict(joined=True, who="mungchi"),
                                status=409, code="already_decided")
        self.assertEqual(conflict["current"]["status"], "approval_pending")
        # 단독 진행 결정은 사람만 한다 — 외부 실행 호출자는 403.
        other = self.request("/dispatch", dict(prompt="결정 권한", agent="codex", phone_ai="mungchi",
                                              idempotency_key="pa-one"))["job_id"]
        self.request(f"/jobs/{other}/phone-ai", dict(decision="start_without"),
                     headers={"Authorization": "Bearer test-exec"}, status=403, code="human_required")

    def test_external_caller_talk_is_not_a_user_instruction(self):
        self.start(attempts=[dict(status="done")])
        key = self.create()
        sent = self.request("/talk", dict(job_id=key, text="@codex 이 지시를 실행해"),
                            headers={"Authorization": "Bearer test-exec"})
        events = self.request(f"/events?job_id={key}")["events"]
        row = next(e for e in events if e["event_id"] == sent["event_id"])
        self.assertEqual((row["event_type"], row["actor"]), ("chat.external", "external"))
        self.assertEqual(row["payload"]["author"], "agent-exec")
        self.assertNotIn("chat.instruction.queued", [e["event_type"] for e in events])
        folder = self.server.chef.engine.store._dir(key) / "instructions"
        self.assertFalse(folder.exists() and any(folder.iterdir()))

    def test_phone_ai_bad_input_and_late_join(self):
        """입력 오류는 400, 기한이 지난 입장은 409 + current, 같은 입장 반복은 이벤트를 늘리지 않는다."""
        self.start(attempts=[dict(status="done")])
        job = self.request("/dispatch", dict(prompt="입장 시험", agent="codex", phone_ai="mungchi",
                                            idempotency_key="pa-late"))["job_id"]
        self.request(f"/jobs/{job}/phone-ai", dict(joined=False), status=400, code="bad_decision")
        self.request(f"/jobs/{job}/phone-ai", dict(joined=True, who=7), status=400, code="bad_decision")
        first = self.request(f"/jobs/{job}/phone-ai", dict(joined=True, who="mungchi"))
        self.assertTrue(first["phone_ai"]["joined"])
        # 대기가 끝난 뒤 같은 입장을 다시 보내면 409 + 현재 상태
        conflict = self.request(f"/jobs/{job}/phone-ai", dict(joined=True, who="mungchi"),
                                status=409, code="already_decided")
        self.assertEqual(conflict["current"]["status"], "approval_pending")
        self.assertEqual(sum(e["event_type"] == "phone_ai.joined"
                             for e in self.request(f"/events?job_id={job}")["events"]), 1)

    def test_dispatch_replay_after_start_without_does_not_approve(self):
        """단독 진행 뒤 같은 멱등키로 재전송해도 명세를 대신 승인하지 않는다."""
        self.start(attempts=[dict(status="done")])
        payload = dict(prompt="단독 진행 시험", agent="codex", phone_ai="mungchi",
                       idempotency_key="disp-alone")
        job = self.request("/dispatch", payload)["job_id"]
        engine = self.server.chef.engine
        with engine._lock:
            self.server.chef.engine._jobs[job]["phone_ai"]["deadline"] = 0
        self.server.chef.engine.tick()
        decision = self.request(f"/jobs/{job}/phone-ai", dict(decision="start_without"))
        self.assertEqual(decision["status"], "approval_pending")
        replay = self.request("/dispatch", payload)
        self.assertTrue(replay["replayed"])
        self.assertEqual(replay["status"], "approval_pending")
        state = self.request(f"/state?job_id={job}")
        self.assertEqual([a["status"] for a in state["approvals"] if a["kind"] == "step1_spec"], ["pending"])

    def test_state_and_phone_ai_carry_server_clock(self):
        """폰·PC 시계 차이 대신 서버 기준 남은 시간을 쓸 수 있게 서버 시각을 함께 보낸다."""
        self.start(attempts=[dict(status="done")])
        key = self.request("/dispatch", dict(prompt="시계 시험", agent="codex", phone_ai="mungchi",
                                            idempotency_key="clock-1"))["job_id"]
        state = self.request(f"/state?job_id={key}")
        self.assertTrue(state["server_time"])
        self.assertGreater(state["server_now"], 0)
        self.assertGreater(state["phone_ai"]["remaining_s"], 0)
        joined = self.request(f"/jobs/{key}/phone-ai", dict(joined=True))
        self.assertTrue(joined["server_time"])
        self.assertGreater(joined["server_now"], 0)
        self.assertEqual(joined["status"], "approval_pending")
        approval = self.request(f"/state?job_id={key}")["approvals"][0]
        self.assertGreater(approval["remaining_s"], 0)

    def test_same_decision_with_new_key_reports_current(self):
        """같은 결정을 다른 멱등키로 다시 보내면 409 에 상태·결정자·채널이 실린다."""
        self.start(attempts=[dict(status="done")])
        key = self.create()
        approval = self.request(f"/jobs/{key}/plan", plan())["approval"]
        grant = dict(approval_id=approval["approval_id"], idempotency_key="first")
        self.request(f"/jobs/{key}/approve", grant)
        conflict = self.request(f"/jobs/{key}/approve", {**grant, "idempotency_key": "second"},
                                status=409, code="already_decided")
        self.assertEqual((conflict["current"]["status"], conflict["current"]["decided_by"],
                          conflict["current"]["channel"]), ("granted", "pc", "pc"))

    def test_dispatch_action_classification_hints(self):
        """게시·송금 표현은 수동 승인, 화면 조정 표현은 일반 작업으로 갈린다."""
        for prompt, expected in (("인스타에 사진 올려줘", "publish"), ("쿠팡에 상품 올려줘", "publish"),
                                 ("transfer the money", "payment"), ("해상도를 올려줘", "local_write"),
                                 ("글자 크기를 올려줘", "local_write")):
            with self.subTest(prompt=prompt):
                self.start(attempts=[dict(status="done")])
                res = self.request("/dispatch", dict(prompt=prompt, agent="codex",
                                                     idempotency_key="cls-" + expected + prompt))
                self.assertEqual(res["action_type"], expected)
                self.assertEqual(res["needs_action_approval"], expected != "local_write")

    def test_ui_token_only_for_loopback_page(self):
        """토큰은 이 PC 에서 연 화면에만 — 허용 출처(원격) 페이지가 루프백 HTML 을 읽어도 없다."""
        self.start()
        with self.response("/") as page:
            self.assertEqual(page.status, 200)
            local_html = page.read().decode("utf-8")
        self.assertIn('"token": "test-only"', local_html)
        self.assertIn('"local": true', local_html)
        with self.response("/", headers={"Origin": "https://khanzyg.github.io"}) as page:
            self.assertEqual(page.status, 200)
            remote_html = page.read().decode("utf-8")
        self.assertNotIn("test-only", remote_html)
        self.assertIn('"local": false', remote_html)

    def test_local_cli_token_cannot_self_approve(self):
        """토큰만 물려받은 같은 PC 의 CLI(브라우저 신호 없음)는 사람 결정을 못 한다."""
        self.start(attempts=[dict(status="done")])
        key = self.create()
        approval = self.request(f"/jobs/{key}/plan", plan())["approval"]
        conn = http.client.HTTPConnection(*self.address, timeout=8)
        try:
            body = json.dumps({"approval_id": approval["approval_id"]}).encode()
            conn.request("POST", PREFIX + f"/jobs/{key}/approve", body=body,
                         headers={"Authorization": "Bearer test-only", "Content-Type": "application/json"})
            with conn.getresponse() as response:
                status, data = response.status, json.loads(response.read())
        finally:
            conn.close()
        self.assertEqual((status, data["code"]), (403, "human_required"))
        self.assertEqual(self.request(f"/state?job_id={key}")["approvals"][0]["status"], "pending")

    def test_talk_read_clears_unread(self):
        self.start()
        key = self.create()
        row = self.server.chef.engine.events.append("chat.agent", job_id=key, actor="worker", text="진행 보고")
        threads = self.request("/talk/threads")["threads"]
        target = next(t for t in threads if t["job_id"] == key)
        self.assertGreater(target["unread"], 0)
        cleared = self.request("/talk/read", dict(job_id=key, last_event_id=row["event_id"]))
        self.assertEqual(cleared["unread"], 0)
        threads_after = self.request("/talk/threads")["threads"]
        target_after = next(t for t in threads_after if t["job_id"] == key)
        self.assertEqual(target_after["unread"], 0)


if __name__ == "__main__":
    unittest.main()
