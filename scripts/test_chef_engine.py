"""실제 AI와 운영 서버를 사용하지 않는 셰프 실행·복구 시험."""

import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from chef import ChefError, dag, talkroom
from chef.approvals import ApprovalGate
from chef.config import ChefConfig
from chef.engine import ChefEngine
from chef.events import EventLog
from chef.executor import AttemptRequest, AttemptResult, FakeExecutor, SubprocessExecutor
from chef.store import ChefStore


def plan(agent="codex", dependencies=False):
    """검증 가능한 단일 또는 두 단계 명세를 만든다."""
    task = dict(task_id="first", title="초안", assignee=dict(agent=agent, model="test"),
                input=dict(spec="정리", refs=["input.md"]), depends_on=[], write_scope=[],
                outputs=[], done_criteria=["검수"], timeout_s=900, max_attempts=3, phone_ai=False)
    tasks = [task]
    if dependencies:
        tasks.append(dict(task, task_id="second", depends_on=["first"]))
    return dict(version=1, goal="시험", chef=dict(primary=agent, backups=["claude"]),
                acceptance=["검사"], tasks=tasks, forbidden=["게시 금지"])


class Blocking:
    """중단 신호를 받은 뒤에도 늦게 성공을 보고하는 실행기 대역."""

    def __init__(self):
        self.calls, self.stops = [], []
        self.release = threading.Event()

    def run(self, request, on_activity):
        self.activity = on_activity
        self.calls.append(request)
        while not self.release.wait(0.01) and not request.cancel_event.is_set():
            pass
        return AttemptResult("done", output="완료")

    def stop(self, attempt_id):
        self.stops.append(attempt_id)


class EngineTests(unittest.TestCase):
    """임시 저장소에서 승인, 동시 실행, 시간 제한과 재시작을 확인한다."""

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ))
        for name in list(os.environ):
            if name.startswith("CHEF_"):
                del os.environ[name]
        os.environ["CHEF_STATE_DIR"] = str(self.root / "state")
        (self.root / "chef.config.json").write_text(json.dumps({
            "worktree_isolation": False, "queue_max": 2, "max_parallel": 2,
            "watchdog": {"poll_seconds": 3600},
        }), encoding="utf-8")
        self.cfg = ChefConfig.load(self.root)
        self.enterContext(patch.object(ChefConfig, "load", return_value=self.cfg))
        self.now = 0
        self.fake = Blocking()
        self.boot(self.fake)

    def boot(self, executor):
        clock = lambda: self.now
        self.store = ChefStore(self.cfg.state_root())
        self.events = EventLog(self.cfg.state_root())
        gate = ApprovalGate(self.store, self.events, self.cfg, clock)
        self.engine = ChefEngine(self.cfg, self.events, self.store, gate, executor, clock)
        self.addCleanup(self.engine.close)

    def wait_for(self, condition):
        until = time.monotonic() + 8
        while not condition():
            if time.monotonic() > until:
                self.fail(str(self.events.tail(3)))
            time.sleep(0.01)

    def types(self, key):
        return [row["event_type"] for row in self.events.since(job_id=key)]

    def submit(self, agent="codex", approve=True):
        key = self.engine.create_job(dict(goal="시험"))["job_id"]
        job = self.engine.attach_plan(key, plan(agent))
        if approve:
            self.engine.decide_approval(job["approval_id"], "approve", "user", "pc")
        return key

    def test_public_reports_chef_and_succession_model(self):
        """전광판이 실제 지휘자·모델·예비 순번을 받고, 승계 모델이 비지 않는다."""
        import local_council
        key = self.engine.create_job(dict(goal="시험"))["job_id"]
        self.engine.attach_plan(key, plan())
        lead = self.engine.state(key)["job"]["chef"]
        self.assertEqual((lead["primary"], lead["model"]), ("codex", "test"))
        self.assertEqual(lead["backups"], ["claude"])
        self.assertEqual(self.engine._backup_model("claude"), local_council.TOP_MODEL_IDS["claude"])
        self.assertTrue(self.engine._backup_model("grok"))
        self.assertEqual(self.engine._backup_model("nobody"), "")

    def test_observed_subagent_model_is_kept(self):
        """CLI 로그에서 본 부하 모델을 새 값만 알린다."""
        from chef.executor import _ModelScan
        seen = []
        scan = _ModelScan(seen.append)
        scan.feed(b'{"type":"assistant","message":{"model":"gpt-6.3-astra"}}\n')
        scan.feed(b'{"type":"assistant","message":{"model":"gpt-6.3-astra"}}\n')
        scan.feed(b'{"type":"assistant","message":{"model":"claude-fable-5-2"}}\n')
        scan.feed(b'{"model":"model"}\n')
        self.assertEqual(seen, ["gpt-6.3-astra", "claude-fable-5-2"])

    def test_state_matches_public_task_fields_by_id(self):
        key = self.engine.create_job(dict(goal="시험"))["job_id"]
        spec = plan(dependencies=True)
        spec["tasks"][1].update(write_scope=["draft.md"], done_criteria=["파일 검사"],
                                timeout_s=180, max_attempts=2)
        spec["tasks"].reverse()  # 명세 순서는 실행 순서와 다르다.
        self.engine.attach_plan(key, spec)
        job = self.engine._jobs[key]
        job["tasks"]["second"].update(packet={"private": True}, resume_from="private.json")
        tasks = {t["task_id"]: t for t in self.engine.state(key)["tasks"]}
        fields = ("depends_on", "write_scope", "done_criteria", "timeout_s", "max_attempts")
        for expected in spec["tasks"]:
            task = tasks[expected["task_id"]]
            self.assertEqual({k: task[k] for k in fields}, {k: expected[k] for k in fields})
            for private in ("packet", "resume_from", "input", "assignee"):
                self.assertNotIn(private, task)

    def test_state_defaults_without_task_spec(self):
        key = self.submit(approve=False)
        del self.engine._jobs[key]["plan"]
        task, = self.engine.state(key)["tasks"]
        self.assertEqual((task["depends_on"], task["write_scope"], task["done_criteria"],
                          task["timeout_s"], task["max_attempts"]), ([], [], [], 0, 0))

    def test_approved_dag_and_idempotency(self):
        self.engine.executor = FakeExecutor([dict(status="done", activities=["stdout"]), dict(status="done")])
        payload = dict(goal="검토")
        job = self.engine.create_job(payload, "once")
        key = job["job_id"]
        with self.assertRaises(ChefError):
            self.engine.dispatch(key)
        approval = self.engine.attach_plan(key, plan(dependencies=True))["approval_id"]
        with self.assertRaises(ChefError):
            self.engine.dispatch(key)
        self.engine.decide_approval(approval, "approve", "user", "pc", "once")
        replay = self.engine.decide_approval(approval, "approve", "user", "phone", "once")
        self.assertTrue(replay["replayed"])
        self.wait_for(lambda: "job.done" in self.types(key))
        state = self.engine.state(key)
        self.assertEqual(state["job"]["progress"], 100)
        self.assertEqual([task["status"] for task in state["tasks"]], ["done", "done"])
        events = self.types(key)
        self.assertEqual(events[-3:], ["job.assembling", "job.reviewing", "job.done"])
        self.assertTrue(state["job"]["unreviewed"])
        self.assertTrue(self.events.since(job_id=key)[-1]["payload"]["unreviewed"])
        self.assertLess(events.index("task.done"), len(events) - 1 - events[::-1].index("task.started"))
        self.assertIn("task.progress", events)
        self.engine.close()
        self.boot(self.fake)
        self.assertEqual(self.engine.create_job(payload, "once")["job_id"], key)
        self.assertEqual(len(self.store.list_jobs()), 1)

    def test_approval_scope_before_and_after_rejection(self):
        data = plan() | {"risk": "high"}
        work = data["tasks"][0]
        work.update(write_scope=["out"], outputs=["out/result"])
        key = self.engine.create_job(dict(goal="처음 요청"))["job_id"]
        aid = self.engine.attach_plan(key, data)["approval_id"]
        pending, = self.engine.state(key)["approvals"]
        approval = self.engine.decide_approval(aid, "reject", "user", "pc")
        for row in (pending, approval):
            self.assertEqual(row["summary"], data["goal"])
            self.assertEqual(row["risk"], "high")
            self.assertEqual(row["spec_sha256"], dag.validate_plan(data).spec_hash())
            self.assertEqual(row["tasks"][0]["title"], work["title"])
            self.assertEqual(row["tasks"][0]["assignee"], work["assignee"])
            self.assertEqual(row["tasks"][0]["write_scope"], work["write_scope"])
        self.assertFalse(self.fake.calls)

    def test_review_restart(self):
        data = plan()
        data["tasks"][0].update(phase="review", write_scope=["review.txt"], outputs=["review.txt"])
        key = self.engine.create_job(dict(goal=data["goal"]))["job_id"]
        aid = self.engine.attach_plan(key, data)["approval_id"]
        self.engine.decide_approval(aid, "approve", "user", "pc")
        self.wait_for(lambda: self.fake.calls)
        self.assertEqual(self.engine.state(key)["job"]["status"], "reviewing")
        self.engine.close()

        class Review:
            def run(self, request, on_activity):
                (request.cwd / "review.txt").write_text("ok", encoding="utf-8")
                return AttemptResult("done", changed_files=["review.txt"])

        self.boot(Review())
        self.engine.resume_on_boot()
        self.wait_for(lambda: "job.done" in self.types(key))
        self.assertEqual((self.root / "review.txt").read_text(encoding="utf-8"), "ok")
        for name in ("job.started", "job.assembling", "job.reviewing", "job.done"):
            self.assertEqual(self.types(key).count(name), 1)
        self.assertEqual(self.types(key).count("task.started"), 2)

    def failed_job(self, reason, *, changed=False, approve=True):
        """이전 버전에서 시도 실패 사유를 작업에 저장한 경우를 재현한다."""
        self.engine.executor = FakeExecutor([dict(status="failed")])
        key = self.submit(approve=approve)
        if approve:
            self.wait_for(lambda: "job.failed" in self.types(key))
        job = self.store.load_job(key)
        job.update(status="failed", reason=reason)
        if changed:
            job["plan"]["tasks"][0]["write_scope"] = ["extra"]
        self.store.save_job(job)
        self.engine.resume_on_boot()
        return key

    def test_resume_failed_quota_or_timeout_preserves_approval_and_hash(self):
        for reason in ("quota", "timeout"):
            with self.subTest(reason=reason):
                key = self.failed_job(reason)
                before = self.store.load_job(key)
                approval = self.engine.gate.get(before["approval_id"])
                self.assertEqual(approval.status, "granted")
                self.assertEqual(approval.detail, dag.validate_plan(before["plan"]).spec_hash())
                self.engine.executor = FakeExecutor([dict(status="done")])
                self.engine.resume(key)
                self.wait_for(lambda: "job.done" in self.types(key))
                after = self.store.load_job(key)
                self.assertEqual(after["approval_id"], before["approval_id"])
                self.assertEqual(self.engine.gate.list_for_job(key), [approval])
                self.assertEqual(dag.validate_plan(after["plan"]).spec_hash(), approval.detail)
                self.assertEqual(self.types(key).count("job.resumed"), 1)
                self.assertEqual(self.types(key).count("task.started"), 2)

    def test_resume_failed_rejects_other_reasons_or_invalid_approval(self):
        for reason, kwargs in (("failed", {}), ("review_rejected", {}), ("outputs_missing", {}),
                               ("quota", {"changed": True}), ("timeout", {"approve": False})):
            with self.subTest(reason=reason, kwargs=kwargs):
                key = self.failed_job(reason, **kwargs)
                self.engine.executor = self.fake
                with self.assertRaises(ChefError) as raised:
                    self.engine.resume(key)
                self.assertEqual(raised.exception.code, "approval_required" if kwargs else "bad_state")
                self.assertEqual(self.engine.state(key)["job"]["status"], "failed")
                self.assertNotIn("job.resumed", self.types(key))
                self.assertFalse(self.fake.calls)

    def test_tick_isolates_job_and_attempt_faults_per_target(self):
        def phone():
            return self.engine.create_job(dict(goal="폰", phone_ai="mungchi"))["job_id"]

        bad_phone, good_phone = phone(), phone()
        bad, good = self.submit(), self.submit("claude")
        self.wait_for(lambda: len(self.fake.calls) == 2)
        aid = next(req.attempt_id for req in self.fake.calls if req.job_id == bad)
        timeout, progress = self.engine._timeout, self.engine._progress

        def fail_phone(job):
            if job["job_id"] == bad_phone:
                raise RuntimeError("token=private")
            return timeout(job)

        def fail_attempt(job, task, active, now):
            if job["job_id"] == bad:
                raise RuntimeError("token=private")
            return progress(job, task, active, now)

        with (patch.object(self.engine, "_timeout", side_effect=fail_phone),
              patch.object(self.engine, "_progress", side_effect=fail_attempt),
              self.assertLogs("chef.engine", level="WARNING") as logs):
            for self.now, count in ((120, 1), (121, 1), (179, 1), (180, 2)):
                self.engine.tick()
                self.assertIn("phone_ai.timeout", self.types(good_phone))
                self.assertIn("task.notice", self.types(good))
                for target, attempt in ((bad_phone, ""), (bad, aid)):
                    errors = [e for e in self.events.since(job_id=target) if e["event_type"] == "system.tick_error"]
                    self.assertEqual([e["attempt_id"] for e in errors], [attempt] * count)
        self.assertNotIn("private", str(logs.output))
        self.assertNotIn("private", self.events.path.read_text(encoding="utf-8"))

    def test_watchdog_survives_tick_and_poll_exceptions(self):
        with self.assertLogs("chef.engine", level="WARNING") as logged:
            with patch.object(self.engine, "_pump", side_effect=RuntimeError("token=hidden\\nprivate")):
                self.engine.tick()
            # 실제 _poll 루프가 예외 다음 주기에도 tick을 다시 호출하는지 확인한다.
            self.engine.close()
            self.cfg._data["watchdog"]["poll_seconds"] = 0.02
            ran_again = threading.Event()

            calls = 0

            def fault_once():
                nonlocal calls
                calls += 1
                if calls == 1:
                    raise RuntimeError("token=hidden")
                ran_again.set()

            with patch.object(ChefEngine, "tick", side_effect=fault_once):
                self.boot(self.fake)
                self.assertTrue(ran_again.wait(timeout=3))
                self.assertTrue(self.engine._timer.is_alive())
        self.assertEqual(len(logged.output), 2)
        self.assertNotIn("hidden", str(logged.output))
        self.assertEqual([row["event_type"] for row in self.events.tail(2)], ["system.watchdog_error"] * 2)

    def test_save_retries_then_recovers(self):
        key = self.submit()
        self.wait_for(lambda: self.fake.calls)
        original = self.store.save_job
        glitches = [3]

        def transient(job):
            if glitches[0]:
                glitches[0] -= 1
                raise PermissionError()
            return original(job)

        with patch.object(self.store, "save_job", side_effect=transient) as save:
            self.now = 120
            self.engine.tick()
            self.assertEqual(save.call_count, 4)
        self.assertIn("task.notice", self.types(key))
        self.assertNotIn("system.save_failed", self.types(key))

    def test_save_exhaustion_stops_and_survives_restart(self):
        key = self.submit()
        self.wait_for(lambda: self.fake.calls)
        with self.assertLogs("chef.engine", level="WARNING"):
            with patch.object(self.store, "save_job", side_effect=OSError("token=hidden")) as save:
                self.now = 120
                self.engine.tick()
                self.assertEqual(save.call_count, 4)
        self.assertEqual(self.types(key).count("system.save_failed"), 1)
        self.assertTrue(self.fake.calls[0].cancel_event.is_set())
        self.assertEqual(self.engine.state(key)["tasks"][0]["status"], "failed")
        self.assertEqual(self.engine.list_jobs()[0]["status"], "needs_human")
        self.assertFalse(self.engine._active)
        self.engine.close()
        self.boot(Blocking())
        self.engine.resume_on_boot()
        self.assertEqual(self.engine.state(key)["job"]["status"], "needs_human")
        self.assertFalse(self.engine._active)

    def test_result_save_failure_does_not_leave_task_running(self):
        key = self.submit()
        self.wait_for(lambda: self.fake.calls)
        with self.assertLogs("chef.engine", level="WARNING"):
            with patch.object(self.store, "save_attempt", side_effect=OSError()) as save:
                self.fake.release.set()
                self.wait_for(lambda: "system.save_failed" in self.types(key))
                self.assertEqual(save.call_count, 4)
        self.assertEqual(self.engine.state(key)["job"]["reason"], "save_failed")
        self.assertEqual(self.store.load_job(key)["tasks"]["first"]["status"], "failed")
        self.assertFalse(self.engine._active)

    def test_queue_and_stop(self):
        first, second, third = self.submit(), self.submit(), self.submit()
        self.wait_for(lambda: self.fake.calls)
        state = self.engine.state(second)
        self.assertEqual(state["queue"], dict(queue_position=1, reason="agent_busy", length=2))
        self.assertEqual(self.engine.state(third)["queue"]["queue_position"], 2)
        with self.assertRaises(ChefError) as caught:
            self.submit()
        self.assertEqual(caught.exception.code, "queue_full")
        self.engine.stop(second)
        self.assertEqual(self.engine.state(third)["queue"]["queue_position"], 1)
        self.engine.stop(first, "token=do_not_expose")
        self.wait_for(lambda: len(self.fake.calls) == 2)
        self.assertEqual(self.fake.calls[-1].job_id, third)
        self.assertEqual(self.fake.stops, [self.fake.calls[0].attempt_id])
        self.wait_for(lambda: "attempt.stale" in self.types(first))
        self.assertEqual(self.engine.state(first)["job"]["status"], "stopped")
        self.assertNotIn("do_not_expose", self.events.path.read_text(encoding="utf-8"))

    def test_slots(self):
        self.submit()
        self.submit("claude")
        key = self.submit("gemini")
        self.assertEqual(self.engine.state(key)["queue"]["reason"], "slots_full")

    def test_stall_retry_handoff_and_stale(self):
        key = self.submit()
        for index in range(3):
            self.wait_for(lambda: len(self.fake.calls) == index + 1)
            for interval in (120, 60, 45):
                self.now += interval
                self.engine.tick()
        self.wait_for(lambda: self.types(key).count("attempt.stale") == 3)
        calls = self.fake.calls
        self.assertEqual([call.agent for call in calls], ["codex", "codex", "claude"])
        self.assertEqual(len({call.attempt_id for call in calls}), 3)
        self.assertIn("spec_sha256", calls[-1].prompt)
        self.assertEqual(json.loads(calls[-1].prompt)["task"]["assignee"]["agent"], "claude")
        self.assertEqual(self.store.load_job(key)["plan"], plan())
        self.assertEqual(self.engine.state(key)["job"]["status"], "needs_human")
        events = self.types(key)
        for name in ("task.retry", "task.handed_off", "job.needs_human"):
            self.assertEqual(events.count(name), 1)
        self.assertEqual(events.count("task.stalled"), 3)
        self.assertNotIn("task.done", events)

    def test_restart(self):
        a, b, c = self.submit(), self.submit(), self.submit()
        self.wait_for(lambda: self.fake.calls)
        seen = {self.fake.calls[0].attempt_id}
        self.now = 840
        self.engine.tick()
        checkpoint = self.store.latest_attempt(a, "first")["resume_from"]
        for _ in range(3):
            self.engine.close()
            new = Blocking()
            self.boot(new)
            self.engine.resume_on_boot()
            self.wait_for(lambda: new.calls)
            call, = new.calls
            self.assertEqual(call.job_id, a)
            self.assertNotIn(call.attempt_id, seen)
            seen.add(call.attempt_id)
            latest = self.store.latest_attempt(a, "first")
            self.assertEqual(latest["attempt_id"], call.attempt_id)
            self.assertIs(latest["resumed"], True)
            self.assertEqual(latest["attempt_no"], 1)
            self.assertEqual(self.engine.state(a)["tasks"][0]["attempt_no"], 1)
            self.assertEqual(latest["resume_from"], checkpoint)
            self.assertIn("spec_sha256", call.prompt)
            self.assertEqual([self.engine.state(j)["queue"]["queue_position"] for j in (b, c)], [1, 2])
        new.release.set()
        self.wait_for(lambda: "job.done" in self.types(c))
        self.assertEqual([r.job_id for r in new.calls], [a, b, c])

    def test_phone_ai(self):
        key = self.engine.create_job(dict(goal="폰", phone_ai="mungchi"))["job_id"]
        with self.assertRaises(ChefError):
            self.engine.attach_plan(key, plan())
        self.now = 90
        self.engine.phone_ai_event(key)
        self.engine.tick()
        self.assertEqual(self.types(key).count("phone_ai.timeout"), 1)
        self.assertFalse(self.fake.calls)
        result = self.engine.phone_ai_event(key, decision="start_without")
        self.assertEqual(result["status"], "approval_pending")
        key = self.engine.create_job(dict(goal="폰", phone_ai="both"))["job_id"]
        self.now += 89
        # 둘 다 입장해야 시작한다 — 한 명만으로는 대기가 끝나지 않는다.
        partial = self.engine.phone_ai_event(key, joined=True, who="mungchi")
        self.assertFalse(partial["phone_ai"]["joined"])
        self.assertEqual(partial["status"], "phone_ai_wait")
        with self.assertRaises(ChefError):
            self.engine.phone_ai_event(key, joined=True)
        joined = self.engine.phone_ai_event(key, joined=True, who="molkang")
        self.assertTrue(joined["phone_ai"]["joined"])
        self.assertEqual(joined["status"], "approval_pending")

    def test_reject_and_expiry(self):
        key = self.submit(approve=False)
        aid = self.engine.state(key)["job"]["approval_id"]
        self.engine.decide_approval(aid, "reject", "user", "phone")
        self.assertEqual(self.engine.state(key)["job"]["status"], "stopped")
        key = self.submit(approve=False)
        self.now += 86400
        self.engine.tick()
        self.assertEqual(self.engine.state(key)["job"]["status"], "stopped")
        self.assertFalse(self.fake.calls)

    def test_recovery_after_approval_and_changed_plan(self):
        """승인 직후 서버가 멈췄을 때 승인한 명세가 온전한 작업만 복구한다."""
        changed = self.submit(approve=False)
        valid = self.submit(approve=False)
        for key in (changed, valid):
            aid = self.engine.state(key)["job"]["approval_id"]
            self.engine.gate.decide(aid, "approve", "user", "pc")
        self.engine.close()
        job = self.store.load_job(changed)
        job["plan"]["tasks"][0]["write_scope"] = ["new"]
        self.store.save_job(job)
        self.boot(self.fake)
        self.engine.resume_on_boot()
        self.wait_for(lambda: self.fake.calls)
        self.assertEqual([req.job_id for req in self.fake.calls], [valid])
        self.assertEqual(self.engine.state(changed)["job"]["status"], "needs_human")

    def test_scope_activity_and_instructions(self):
        """쓰기가 허용된 파일의 변경과 작업 지시를 실제 경로에서 읽는다."""
        key = self.engine.create_job(dict(goal="수정"))["job_id"]
        spec = plan()
        spec["tasks"][0]["write_scope"] = ["draft.md"]
        aid = self.engine.attach_plan(key, spec)["approval_id"]
        path = self.store.jobs / key / "instructions" / "first.md"
        path.parent.mkdir()
        path.write_text("예시를 추가", encoding="utf-8")
        self.engine.decide_approval(aid, "approve", "user", "pc")
        self.wait_for(lambda: self.fake.calls)
        self.assertTrue(self.fake.calls[0].write)
        self.assertIn("예시를 추가", self.fake.calls[0].prompt)
        (self.root / "draft.md").write_text("example", encoding="utf-8")
        self.now = 180
        self.engine.tick()
        self.assertIn("task.progress", self.types(key))
        self.assertNotIn("task.stalled", self.types(key))

    def test_consumed_and_unread_instructions(self):
        """첫 시도가 이미 시작된 뒤 받은 지시와 다음 과제가 실제로 읽은 지시를 구분한다."""
        key = self.engine.create_job(dict(goal="수정"))["job_id"]
        aid = self.engine.attach_plan(key, plan(dependencies=True))["approval_id"]
        talkroom.submit_message(self.events, key, "@first 제목 수정")
        self.assertEqual(self.engine.state(key)["pending_instructions"], 1)
        self.engine.decide_approval(aid, "approve", "user", "pc")
        self.wait_for(lambda: self.fake.calls)
        self.assertIn("제목 수정", json.loads(self.fake.calls[0].prompt)["instructions"])
        self.assertEqual(self.engine.state(key)["pending_instructions"], 0)
        talkroom.submit_message(self.events, key, "@first 색상 변경")
        talkroom.submit_message(self.events, key, "@second 문구 수정")
        state = self.engine.state(key)
        self.assertEqual(state["pending_instructions"], 2)
        self.assertEqual([t["pending_instructions"] for t in state["tasks"]], [1, 1])
        self.fake.release.set()
        self.wait_for(lambda: "job.done" in self.types(key))
        self.assertIn("문구 수정", json.loads(self.fake.calls[1].prompt)["instructions"])
        self.assertNotIn("색상 변경", self.fake.calls[1].prompt)
        warning, done = self.events.tail(2)
        self.assertEqual(warning["event_type"], "job.completed_with_unread")
        self.assertEqual(warning["payload"]["unread_instructions"], 1)
        self.assertEqual(warning["payload"]["status"], "done")
        self.assertEqual(done["event_type"], "job.done")
        self.engine.close()
        self.boot(self.fake)
        self.engine.resume_on_boot()
        state = self.engine.state(key)
        self.assertEqual(state["job"]["status"], "done")
        self.assertEqual(state["unread_instructions"], 1)
        self.assertEqual(state["pending_instructions"], 1)
        self.assertEqual([t["pending_instructions"] for t in state["tasks"]], [1, 0])
        self.assertEqual(self.types(key).count("job.completed_with_unread"), 1)

    def test_retry_consumes_late_instructions(self):
        key = self.submit()
        self.wait_for(lambda: self.fake.calls)
        talkroom.submit_message(self.events, key, "@first 문구 수정")
        for self.now in (180, 225):
            self.engine.tick()
        self.wait_for(lambda: len(self.fake.calls) == 2)
        self.assertIn("문구 수정", json.loads(self.fake.calls[1].prompt)["instructions"])
        self.assertEqual(self.engine.state(key)["pending_instructions"], 0)
        self.fake.release.set()
        self.wait_for(lambda: "job.done" in self.types(key))
        self.assertNotIn("job.completed_with_unread", self.types(key))
        self.assertEqual(self.engine.state(key)["unread_instructions"], 0)

    def test_progress_throttle_keeps_watchdog_live(self):
        """가상 시각 5분 동안 출력과 파일 활동이 섞여도 감시 시각은 마지막 활동을 따른다."""
        key = self.submit("가" * 160)
        self.wait_for(lambda: self.fake.calls)
        self.fake.activity("비공개 출력" * 300)
        self.fake.activity("stdout")
        self.fake.activity("file")
        self.assertEqual(self.types(key).count("task.progress"), 1)
        self.now = 1
        self.engine.tick()
        self.assertEqual(self.events.tail(1)[0]["payload"]["signal"], "file")
        self.now = 2
        self.fake.activity("stdout")
        self.assertEqual(self.types(key).count("task.progress"), 2)
        self.now = 15
        self.engine.tick()
        self.assertEqual(self.events.tail(1)[0]["payload"]["signal"], "stdout")
        self.now = 30
        self.fake.activity("stdout")
        self.assertEqual(self.types(key).count("task.progress"), 3)
        for i in range(300, 3000):
            self.now = i / 10
            self.fake.activity("stdout" if i % 2 else "file")
        rows = [row for row in self.events.since(job_id=key) if row["event_type"] == "task.progress"]
        self.assertLessEqual(len(rows), 42)
        self.assertTrue(all(len(json.dumps(row["payload"], ensure_ascii=False)) <= 200 for row in rows))
        self.assertNotIn("비공개 출력", self.events.path.read_text(encoding="utf-8"))
        self.assertEqual(len(talkroom.timeline(self.events, key, status="progress")), 1)
        self.now = 419
        self.engine.tick()
        self.assertNotIn("task.notice", self.types(key))
        self.now = 420
        self.engine.tick()
        self.assertIn("task.notice", self.types(key))

    def test_raw_process_output_stays_in_log(self):
        source = "import sys; print('private-output'); print('private-stderr', file=sys.stderr); sys.exit(1)"
        dummy = {"cmd": [sys.executable, "-I", "-c", source], "prompt_stdin": True}
        self.enterContext(patch.dict("local_council.CLI_PRESETS", {"dummy": dummy}, clear=True))
        self.enterContext(patch("local_council.cmd_with_model", side_effect=lambda argv, *a: argv))
        self.engine.executor = SubprocessExecutor(self.cfg.state_root())
        key = self.submit("dummy")
        self.wait_for(lambda: "job.failed" in self.types(key))
        attempt = self.store.latest_attempt(key, "first")
        self.assertTrue(attempt["has_log"])
        log = self.store.root / "logs" / key / "first" / (attempt["attempt_id"] + ".log")
        for value in ("private-output", "private-stderr"):
            self.assertIn(value, log.read_text(encoding="utf-8"))
            self.assertNotIn(value, str(attempt))
            self.assertNotIn(value, self.events.path.read_text(encoding="utf-8"))
    def test_acp_cancel_signal(self):
        """외부 서비스를 호출하지 않고 취소 신호가 ACP 실행기에 전달되는지 확인한다."""
        import local_council
        req = AttemptRequest("job_test", "task", "att_test", "dummy", "", "내용", self.root, 2)
        spec = {"cmd": ["dummy"], "protocol": local_council.ACP_STDIO}
        with patch("chef.executor._spec", return_value=spec), patch("local_council.run_cli") as run:
            run.return_value = dict(status="canceled", output="", error="token=example")
            result = SubprocessExecutor(self.cfg.state_root()).run(req, lambda signal: None)
            self.assertIs(run.call_args.kwargs["cancel_event"], req.cancel_event)
            self.assertEqual(result.status, "canceled")
            self.assertNotIn("example", result.error)

    def test_media_sequence(self):
        """작업과 미디어 사이에 순번이 겹치거나 빠지지 않는다."""
        key = self.engine.create_job(dict(goal="미디어"))["job_id"]
        path = self.root / "sample.mp4"
        path.write_bytes(bytes(4) + b"ftypisom")
        row = self.engine.register_media(key, path, "video", "표본")
        self.engine.stop(key)
        self.assertEqual([r["sequence"] for r in self.events.since()], [1, 2, 3])
        self.assertEqual(self.engine.state(key)["media"], [row])

    def test_local_process_stop(self):
        """로컬 파이썬 종료까지 확인한다. 외부 CLI와 통신하지 않는다."""
        source = "import time; print('ready', flush=True); time.sleep(30)"
        dummy = {"cmd": [sys.executable, "-I", "-c", source], "prompt_stdin": True}
        self.enterContext(patch.dict("local_council.CLI_PRESETS", {"dummy": dummy}, clear=True))
        self.enterContext(patch("local_council.cmd_with_model", side_effect=lambda argv, *a: argv))
        self.engine.executor = SubprocessExecutor(self.cfg.state_root())
        import office_loop
        with patch("office_loop.stop_process", wraps=office_loop.stop_process) as stop:
            key = self.submit("dummy")
            self.wait_for(lambda: "task.progress" in self.types(key))
            self.engine.stop(key)
            self.wait_for(lambda: "attempt.stale" in self.types(key))
            self.assertIsNotNone(stop.call_args.args[1].poll())
            self.assertEqual(self.engine.state(key)["job"]["status"], "stopped")


if __name__ == "__main__":
    unittest.main()
