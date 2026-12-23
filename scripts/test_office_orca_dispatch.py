"""Isolated Phase 4 ledger tests. No executable or network is contacted."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import office_approvals as approvals
import office_orca_dispatch as d
import office_orca_lease as leases


class Fake:
    Unavailable = RuntimeError

    def __init__(self):
        self.calls = []
        self.run = self.task = self.worker = None
        self.task_status = self.worker_status = "running"
        self.lose = self.ambiguous = None
        self.result = self.task_result = None
        self.read_ready = False
        self.prompts = {}
        self.decided = {}
        self.stop_sticks = False

    def readiness(self):
        return {"enabled": True}

    def request_show(self, request_id):
        return {"status": "unknown"}

    def mutate(self, op, *, request_id=None, **fields):
        self.calls.append(op)
        if op == "run-create":
            self.run = "run_demo"
            self.marker = fields["objective"]
            out = {"run_id": self.run}
        elif op == "task-create":
            self.task = "task_remote"
            self.spec = fields["spec"]
            out = {"task_id": self.task}
        elif op == "worker-start":
            self.worker = "ctx_abcdef012345"
            self.agent = fields["agent"]
            out = {"dispatch_id": self.worker}
        elif op == "worker-stop":
            if not self.stop_sticks:
                self.worker_status = "stopped"
                if self.read_ready:
                    self.task_status = "blocked"
                    self.read_ready = False
                    self.result = None
            out = {}
        elif op == "task-update":
            if fields.get("read_completed") is True:
                if self.worker_status != "stopped":
                    return {"status": "unknown", "error_code": "task_not_startable"}
                self.task_status = "completed"
                self.task_result = "ORCA_READ_OK"
            else:
                self.task_status = "failed"
                self.task_result = "cancelled"
            out = {}
        elif op in ("approve", "deny"):
            prompt = fields["prompt_id"]
            self.decided[prompt] = op
            del self.prompts[prompt]
            out = {}
        else:
            raise AssertionError(op)
        if self.lose == op:
            raise self.Unavailable()
        return dict(status="applied", **out)

    def discover(self, *, objective, run_id, task_id, agent, spec):
        if self.ambiguous or not self.run or objective != self.marker:
            return {}
        if task_id:
            return {"run_id": self.run, "task_id": self.task, "dispatch_id": self.worker}
        if run_id:
            return {"run_id": self.run, "task_id": self.task}
        return {"run_id": self.run}

    def inspect_run(self, run_id, task_id=None, dispatch_id=None):
        return dict(run_id=self.run, task_id=self.task, dispatch_id=self.worker,
                    task_status=self.task_status, worker_status=self.worker_status,
                    dispatch_status="failed" if self.worker_status == "stopped" else "dispatched",
                    terminal_state="released" if self.worker_status in ("stopped", "completed") else ("active" if self.read_ready else "retained"),
                    result=self.result, task_result=self.task_result,
                    agent_status="done" if self.read_ready else None,
                    result_agent=self.agent if self.read_ready else None,
                    result_source="worker_session" if self.read_ready else None, prompt_ids=list(self.prompts), prompt_digests=self.prompts.copy(),
                    approved_prompt_ids=[k for k, v in self.decided.items() if v == "approve"],
                    denied_prompt_ids=[k for k, v in self.decided.items() if v == "deny"])


class DispatchTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "lease.db"
        self.ap = Path(tmp.name) / "approval.db"
        leases.init_db(self.db)
        approvals.init_db(self.ap)
        leases.initialize_commander(self.db, actor="operator", commander="말랑이")
        self.fake = Fake()
        patches = [patch.object(d, "cli", self.fake), patch.object(d, "ROOT", Path(tmp.name))]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.body = dict(task_id="task_test", title=d.SAFE_TITLE, instruction=d.SAFE_INSTRUCTION,
                         agent="codex", scope="project")

    def start(self, **change):
        return d.dispatch(self.db, self.ap, "muse", dict(self.body, **change))

    def sync(self):
        return d.sync(self.db, self.ap)["runs"][0]

    def vote(self, rid, choice="approve"):
        approvals.decide(self.ap, rid, choice, principal="yongmin", verifier=lambda _: True)

    def ready_read(self):
        self.fake.result = "ORCA_READ_OK"
        self.fake.read_ready = True
        self.fake.worker_status = "ready"
        self.fake.task_status = "dispatched"

    def finish(self):
        return d.finish_read(self.db, self.ap, "muse", self.body["task_id"])

    def test_finish_concurrent_posts_order_and_release(self):
        self.start()
        self.ready_read()
        self.assertTrue(self.sync()["residual_possible"])
        self.assertEqual(len(self.fake.calls), 3)
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(lambda _: self.start(), range(6)))
        self.assertEqual((self.finish()["state"], self.finish()["result"]), ("completed", "ORCA_READ_OK"))
        self.assertEqual(self.fake.calls[3:], ["worker-stop", "task-update"])
        self.assertEqual(leases.snapshot(self.db)["leases"][0]["state"], "released")

    def test_finish_approved_read_only_with_bound_receipt(self):
        self.check_bound_read("codex")

    def test_finish_approved_claude_read_only_with_bound_receipt(self):
        self.check_bound_read("claude")

    def test_finish_approved_gemini_read_only_with_bound_receipt(self):
        self.check_bound_read("gemini")

    def test_finish_approved_grok_read_only_with_bound_receipt(self):
        self.check_bound_read("grok")

    def check_bound_read(self, agent):
        self.body.update(agent=agent, title=d.APPROVED_READ_INSTRUCTION, instruction=d.APPROVED_READ_INSTRUCTION)
        rid = self.start()["request_id"]
        self.vote(rid)
        self.start()
        self.ready_read()
        with approvals._db(self.ap, write=True) as c:
            c.execute("UPDATE approval_requests SET receipt='accepted:run_other' WHERE id=?", (rid,))
        with self.assertRaisesRegex(d.DispatchError, "approval_mismatch"):
            self.finish()
        self.assertEqual(len(self.fake.calls), 3)
        with approvals._db(self.ap, write=True) as c:
            c.execute("UPDATE approval_requests SET receipt='accepted:run_demo' WHERE id=?", (rid,))
        self.assertEqual(self.start()["state"], "completed")
        self.assertEqual(self.fake.calls[3:], ["worker-stop", "task-update"])

    def test_read_templates_are_bound_to_provider_and_admission(self):
        approved = dict(self.body, title=d.APPROVED_READ_INSTRUCTION, instruction=d.APPROVED_READ_INSTRUCTION)
        for agent, body, safe in (("claude", self.body, True), ("claude", self.body, False),
                                  ("claude", dict(approved, title="other"), False),
                                  ("claude", dict(approved, instruction="other"), False),
                                  ("gemini", self.body, True), ("grok", self.body, True),
                                  ("gemini", dict(approved, title="other"), False),
                                  ("grok", dict(approved, instruction="other"), False),
                                  ("unknown", approved, False)):
            with self.subTest(agent=agent, body=body, safe=safe):
                body = dict(body, agent=agent)
                row = dict(body, digest=d.digest_of(body), safe=safe)
                self.assertIsNone(d.read_body(row))

    def test_finish_needs_fresh_worker_result_and_correct_ids(self):
        self.start()
        self.ready_read()
        self.sync()
        inspect = self.fake.inspect_run
        for changes in (dict(result=None), dict(result_source=None), dict(agent_status="running"),
                        dict(dispatch_id="dispatch_other"), dict(task_status="failed"),
                        dict(result_agent="grok")):
            with patch.object(self.fake, "inspect_run",
                              side_effect=lambda *a, **kw: {**inspect(*a, **kw), **changes}):
                self.assertTrue(self.finish()["residual_possible"])
        self.assertEqual(len(self.fake.calls), 3)

    def test_cancel_wins_while_finish_inspects(self):
        self.start()
        self.ready_read()
        inspect = self.fake.inspect_run
        def cancel_on_first_observation(*args, **kwargs):
            obs = inspect(*args, **kwargs)
            with patch.object(self.fake, "inspect_run", side_effect=inspect):
                d.stop(self.db, self.ap, "muse", self.body["task_id"])
            return obs
        with patch.object(self.fake, "inspect_run", side_effect=cancel_on_first_observation):
            self.assertEqual(self.finish()["state"], "cancelled")
        self.assertEqual(self.fake.calls[3:], ["worker-stop", "task-update"])
        self.assertEqual(self.fake.task_result, "cancelled")

    def test_finish_requires_matching_active_lease(self):
        self.start()
        self.ready_read()
        with leases._transaction(self.db, write=True) as c:
            c.execute("UPDATE leases SET execution_id='run_other'")
        with self.assertRaisesRegex(d.DispatchError, "lease_mismatch"):
            self.finish()
        self.assertEqual(len(self.fake.calls), 3)

    def test_finish_lost_update_waits_for_task_record_without_resending(self):
        self.start()
        self.ready_read()
        mutate = self.fake.mutate
        def lose(op, **kwargs):
            if op == "task-update":
                self.fake.calls.append(op)
                return {"status": "unknown"}
            return mutate(op, **kwargs)
        with patch.object(self.fake, "mutate", side_effect=lose):
            self.assertTrue(self.finish()["residual_possible"])
            self.fake.task_status = "completed"  # no task result yet
            self.sync()
            self.assertTrue(self.finish()["residual_possible"])
            with self.assertRaisesRegex(d.DispatchError, "finish_in_progress"):
                d.stop(self.db, self.ap, "muse", self.body["task_id"])
            self.assertEqual(self.fake.calls[3:], ["worker-stop", "task-update"])
            self.fake.task_result = "ORCA_READ_OK"
            self.assertEqual(self.finish()["state"], "completed")
        self.assertEqual(self.fake.calls[3:], ["worker-stop", "task-update"])

    def test_finish_rejected_stop_holds_lease_after_restart(self):
        self.start()
        self.ready_read()
        with patch.object(self.fake, "mutate", return_value={"status": "unknown", "error_code": "permission_denied"}) as send:
            self.assertTrue(self.finish()["residual_possible"])
            leases.init_db(self.db)
            self.assertTrue(self.start()["residual_possible"])
            self.assertEqual([c.args[0] for c in send.call_args_list], ["worker-stop"])
        self.assertNotEqual(leases.snapshot(self.db)["leases"][0]["state"], "released")

    def test_finish_recovers_lost_stop_and_checks_task_result_after_ack(self):
        self.start()
        self.ready_read()
        mutate = self.fake.mutate
        self.fake.lose = "worker-stop"
        def stale(op, **kwargs):
            reply = mutate(op, **kwargs)
            if op == "task-update":
                self.fake.task_result = "cancelled"
            return reply
        with patch.object(self.fake, "mutate", side_effect=stale):
            self.assertTrue(self.finish()["residual_possible"])
            self.assertEqual(self.fake.calls[3:], ["worker-stop", "task-update"])
        self.fake.task_result = "ORCA_READ_OK"
        self.assertEqual(self.finish()["state"], "completed")
        self.assertEqual(self.fake.calls[3:], ["worker-stop", "task-update"])

    def test_stop_ack_alone_does_not_settle_worker_or_release_resource(self):
        self.start()
        self.ready_read()
        self.fake.stop_sticks = True
        self.assertTrue(self.finish()["residual_possible"])
        self.assertEqual(self.fake.calls[3:], ["worker-stop"])
        with leases._transaction(self.db) as c:
            row = d.get(c, self.body["task_id"])
            self.assertEqual((row["result"], row["stop_sent"], row["update_sent"]), ("ORCA_READ_OK", 1, 0))
        self.fake.worker_status, self.fake.task_status = "stopped", "blocked"
        inspect = self.fake.inspect_run
        with patch.object(self.fake, "inspect_run", side_effect=lambda *a, **kw: {
                **inspect(*a, **kw), "terminal_state": "retained", "agent_status": None, "result": None}):
            self.assertTrue(self.finish()["residual_possible"])
            self.assertEqual(self.fake.calls[3:], ["worker-stop"])
            self.assertNotEqual(leases.snapshot(self.db)["leases"][0]["state"], "released")
        self.fake.worker_status = "ready"
        with patch.object(self.fake, "inspect_run", side_effect=lambda *a, **kw: {
                **inspect(*a, **kw), "terminal_state": "released"}):
            self.assertTrue(self.finish()["residual_possible"])
        self.fake.worker_status = "stopped"
        self.assertEqual(self.finish()["state"], "completed")

    def test_old_unconfirmed_update_stays_held(self):
        self.start()
        self.ready_read()
        self.sync()
        with leases._transaction(self.db, write=True) as c:
            c.execute("UPDATE orca_dispatch SET state='finishing',operation='task-update',ticket='previous'")
            c.execute("UPDATE leases SET state='unknown'")
        self.assertTrue(self.start()["residual_possible"])
        self.assertTrue(d.sync(self.db, self.ap)["partial"])
        self.assertEqual(leases.snapshot(self.db)["leases"][0]["state"], "unknown")
        self.assertEqual(self.fake.calls[3:], [])

    def test_arbitrary_approved_read_marker_does_not_trigger_finish(self):
        self.body["instruction"] = "Other approved work"
        self.vote(self.start()["request_id"])
        self.start()
        self.ready_read()
        self.assertEqual(self.start()["state"], "running")
        with self.assertRaisesRegex(d.DispatchError, "read_required"):
            self.finish()
        self.assertEqual(len(self.fake.calls), 3)

    def test_success_restart_and_terminal(self):
        first = self.start()
        self.assertEqual(first["state"], "running")
        self.assertEqual(self.start()["dispatch_id"], first["dispatch_id"])
        leases.init_db(self.db)
        self.fake.worker_status = self.fake.task_status = "completed"
        self.fake.result = "ORCA_READ_OK"
        observed = self.sync()
        self.assertEqual((observed["state"], observed["result"]), ("completed", "ORCA_READ_OK"))
        self.assertEqual(leases.snapshot(self.db)["leases"][0]["state"], "released")
        self.assertEqual(len(self.fake.calls), 3)
        with self.assertRaisesRegex(d.DispatchError, "task_conflict"):
            self.start(instruction="changed")

    def test_joint_dispatch_by_watcher_caller(self):
        # 공동 출동: 지휘자 슬롯이 말랑이여도 뭉치(mungchi) 호출자가 출동할 수 있다.
        started = d.dispatch(self.db, self.ap, "mungchi", dict(self.body, task_id="task_mungchi"))
        self.assertEqual((started["state"], started["caller"], started["commander"]),
                         ("running", "mungchi", "뭉치"))
        self.assertEqual(self.fake.calls, ["run-create", "task-create", "worker-start"])
        # 활성 lease가 남아 있으면 호출자가 달라도 이중 출동은 resource_busy로 막힌다.
        with self.assertRaisesRegex(d.DispatchError, "resource_busy"):
            self.start()
        # 다른 호출자가 같은 task_id를 보내면 task_conflict.
        with self.assertRaisesRegex(d.DispatchError, "task_conflict"):
            d.dispatch(self.db, self.ap, "muse", dict(self.body, task_id="task_mungchi"))

    def test_concurrency_single_lease(self):
        with ThreadPoolExecutor(6) as pool:
            list(pool.map(lambda _: self.start(), range(12)))
        self.assertEqual(self.fake.calls, ["run-create", "task-create", "worker-start"])
        with self.assertRaisesRegex(d.DispatchError, "resource_busy"):
            self.start(task_id="task_another")

    def test_inactive_slot_blocks_joint_dispatch(self):
        leases.mark_absent(self.db, actor="operator", commander="말랑이",
                           expected_version=leases.snapshot(self.db)["version"])
        for caller in ("muse", "mungchi"):
            with self.subTest(caller=caller), self.assertRaisesRegex(d.DispatchError, "commander_required"):
                d.dispatch(self.db, self.ap, caller, self.body)
        self.assertEqual(self.fake.calls, [])

    def check_approved_resume(self, agent):
        body = dict(self.body, agent=agent)
        request = self.start(agent=agent)
        self.assertEqual(request["state"], "approval_required")
        rid = request["request_id"]
        with self.assertRaisesRegex(d.DispatchError, "approval_mismatch"):
            d.resume_approved(self.db, self.ap, rid, body)
        self.vote(rid)
        with self.assertRaisesRegex(d.DispatchError, "approval_mismatch"):
            d.resume_approved(self.db, self.ap, rid, dict(body, instruction="different"))
        self.assertEqual(self.fake.calls, [])
        for _ in range(2):
            self.assertEqual(d.resume_approved(self.db, self.ap, rid, body)["state"], "running")
        self.fake.worker_status = self.fake.task_status = "completed"
        self.fake.result = "ORCA_READ_OK"
        observed = self.sync()
        self.assertEqual((observed["state"], observed["result"]), ("completed", "ORCA_READ_OK"))
        self.assertEqual(self.fake.calls.count("worker-start"), 1)

    def test_claude_approved_resume(self):
        self.check_approved_resume("claude")

    def test_gemini_approved_resume(self):
        self.check_approved_resume("gemini")

    def test_grok_approved_resume(self):
        self.check_approved_resume("grok")

    def test_office_lease_blocks(self):
        leases.claim_lease(self.db, actor="말랑이", task_id="task_office", engine="office",
                           execution_id="job_a", repo_id=d.ROOT.name, worktree=d.ROOT)
        with self.assertRaisesRegex(d.DispatchError, "resource_busy"):
            self.start()
        self.assertEqual(self.fake.calls, [])

    def test_unknown_then_rediscover(self):
        self.fake.lose = self.fake.ambiguous = "worker-start"
        self.assertEqual(self.start()["state"], "unknown")
        leases.init_db(self.db)
        self.assertEqual(self.start()["state"], "unknown")
        self.assertEqual(leases.snapshot(self.db)["leases"][0]["state"], "unknown")
        self.fake.ambiguous = None
        self.assertEqual(self.sync()["dispatch_id"], "ctx_abcdef012345")
        self.assertEqual(self.fake.calls.count("worker-start"), 1)

    def test_task_scope_change_denial_and_expiry(self):
        for extra in (dict(caller="muse"), dict(scope="/"), dict(agent="other")):
            with self.assertRaisesRegex(d.DispatchError, "invalid_request"):
                self.start(**extra)
        self.body["instruction"] = "inspect only the project"
        old = self.start()
        self.vote(old["request_id"])
        changed = self.start(instruction="changed")
        self.assertEqual(changed["state"], "approval_required")
        self.vote(changed["request_id"], "deny")
        with self.assertRaisesRegex(d.DispatchError, "approval_denied"):
            self.start(instruction="changed")
        with self.assertRaisesRegex(d.DispatchError, "approval_cancelled"):
            self.start()
        rid = self.start(task_id="task_new")["request_id"]
        self.vote(rid)
        with approvals._db(self.ap, write=True) as c:
            c.execute("UPDATE approval_requests SET expires_at=0 WHERE id=?", (rid,))
        with self.assertRaisesRegex(d.DispatchError, "approval_expired"):
            self.start(task_id="task_new")
        self.assertFalse(self.fake.calls)

    def test_approved_extra_fields_never_override(self):
        self.body["agent"] = "grok"
        rid = self.start()["request_id"]
        with self.assertRaisesRegex(approvals.ApprovalError, "forbidden"):
            approvals.decide(self.ap, rid, "approve", principal="muse", verifier=lambda _: True)
        self.vote(rid)
        self.assertEqual(self.start()["state"], "running")
        self.fake.result = "private text"
        self.assertIsNone(self.sync()["result"])

    def test_stop_retains_until_both_terminal(self):
        self.start()
        self.fake.stop_sticks = True
        for _ in range(2):
            result = d.stop(self.db, self.ap, "muse", self.body["task_id"])
            self.assertEqual(result["state"], "stopping")
            self.assertTrue(result["residual_possible"])
        self.assertEqual(self.fake.calls.count("worker-stop"), 1)
        self.fake.worker_status = "stopped"
        self.assertEqual(self.sync()["state"], "cancelled")

    def test_stop_after_reservation_before_first_command(self):
        d.reserve(self.db, self.ap, "muse", self.body)
        observed = d.stop(self.db, self.ap, "muse", self.body["task_id"])
        self.assertEqual(observed["state"], "cancelled")
        self.assertFalse(observed["residual_possible"])
        self.assertEqual(self.start()["state"], "cancelled")
        self.assertEqual(self.fake.calls, [])
        self.assertEqual(leases.snapshot(self.db)["leases"][0]["state"], "released")

    def test_stop_preserves_reservation_with_unconfirmed_command_intent(self):
        d.reserve(self.db, self.ap, "muse", self.body)
        with leases._transaction(self.db, write=True) as conn:
            conn.execute("UPDATE orca_dispatch SET operation='run-create',ticket='pending' WHERE task_id=?",
                         (self.body["task_id"],))
        observed = d.stop(self.db, self.ap, "muse", self.body["task_id"])
        self.assertTrue(observed["residual_possible"])
        self.assertEqual(observed["state"], "stopping")
        self.assertEqual(self.fake.calls, [])
        self.assertEqual(leases.snapshot(self.db)["leases"][0]["state"], "active")

    def test_remote_approval_and_denial(self):
        self.start()
        for i, decision in enumerate(("approve", "deny")):
            pid = "approval_" + str(i)
            self.fake.prompts[pid] = "a" * 64
            self.sync()
            pending = approvals.snapshot(self.ap)["items"][0]
            self.assertEqual(pending["approval_id"], pid)
            with self.assertRaisesRegex(d.DispatchError, "approval_mismatch"):
                d.deliver_approval(self.db, self.ap, "muse", pending["id"])
            self.vote(pending["id"], decision)
            for _ in range(2):
                outcome = d.deliver_approval(self.db, self.ap, "muse", pending["id"])
                self.assertTrue(outcome["ok"])
            self.assertEqual(self.fake.calls.count(decision), 1)

    def test_read_result_survives_stop_and_restart(self):
        self.start()
        self.fake.result = "ORCA_READ_OK"
        self.assertEqual(self.sync()["result"], "ORCA_READ_OK")
        self.fake.result = None
        self.assertEqual(d.stop(self.db, self.ap, "muse", "task_test")["result"], "ORCA_READ_OK")
        leases.init_db(self.db)
        self.assertEqual(self.sync()["result"], "ORCA_READ_OK")

    def test_stopped_worker_failed_update_needs_terminal_evidence(self):
        self.start()
        self.fake.stop_sticks = True
        self.fake.lose = "task-update"
        self.assertEqual(d.stop(self.db, self.ap, "muse", "task_test")["state"], "stopping")
        self.assertEqual(self.sync()["state"], "stopping")
        self.assertNotEqual(leases.snapshot(self.db)["leases"][0]["state"], "released")
        self.fake.worker_status = "stopped"
        observed = self.sync()
        self.assertEqual(observed["state"], "failed")
        self.assertFalse(observed["residual_possible"])
        with leases._transaction(self.db) as c:
            self.assertFalse(d.get(c, "task_test")["update_sent"])
        self.assertEqual(self.fake.calls.count("task-update"), 1)

    def test_instruction_length_matches_cli(self):
        self.assertEqual(self.start(instruction="a"*8000)["state"], "approval_required")
        with self.assertRaisesRegex(d.DispatchError, "invalid_request"):
            self.start(instruction="a"*8001)
        self.assertEqual(self.fake.calls, [])

    def test_readiness_blocks_only_new_admission(self):
        with patch.object(self.fake, "readiness", return_value={"enabled": False}):
            with self.assertRaisesRegex(d.DispatchError, "orca_unavailable"):
                self.start()
        self.assertFalse(leases.snapshot(self.db)["leases"])
        self.start()
        with patch.object(self.fake, "readiness", side_effect=AssertionError):
            self.assertEqual(self.start()["run_id"], "run_demo")

    def test_expiry_between_steps_preserves_lock(self):
        self.body["agent"] = "claude"
        rid = self.start()["request_id"]
        self.vote(rid)
        mutate = self.fake.mutate

        def expire_after_task(op, **fields):
            result = mutate(op, **fields)
            if op == "task-create":
                with approvals._db(self.ap, write=True) as c:
                    c.execute("UPDATE approval_requests SET expires_at=0 WHERE id=?", (rid,))
            return result

        with patch.object(self.fake, "mutate", side_effect=expire_after_task):
            with self.assertRaisesRegex(d.DispatchError, "approval_expired"):
                self.start()
        self.assertEqual(self.fake.calls, ["run-create", "task-create"])
        self.assertEqual(leases.snapshot(self.db)["leases"][0]["state"], "active")

    def test_recovery_all_three_creation_steps(self):
        self.fake.lose = "run-create"
        self.assertEqual(self.start()["state"], "run_created")
        self.fake.lose = "task-create"
        self.assertEqual(self.start()["state"], "task_created")
        self.fake.lose = "worker-start"
        self.assertEqual(self.start()["state"], "running")
        self.assertEqual(self.fake.calls, ["run-create", "task-create", "worker-start"])

    def test_context_handle_restricted_to_dispatch(self):
        for value in ("ctx_x", "ctx_abcdef01234", "ctx_abcdef0123456", "ctx_aabbccdd;123"):
            self.assertFalse(d.valid_id(value, "dispatch"))
        self.assertFalse(d.valid_id("ctx_abcdef012345", "run"))
        self.assertTrue(d.valid_id("dispatch_demo", "dispatch"))
        self.assertEqual(self.start()["dispatch_id"], "ctx_abcdef012345")
        self.fake.prompts["approval_demo"] = "a" * 64
        self.sync()
        self.assertEqual(approvals.snapshot(self.ap)["items"][0]["dispatch_id"], "ctx_abcdef012345")

    def test_active_worker_projection_stays_locked(self):
        self.start()
        inspect = self.fake.inspect_run
        with patch.object(self.fake, "inspect_run", side_effect=lambda *args: {
                **inspect(*args), "task_status": "dispatched", "worker_status": "ready",
                "dispatch_status": "dispatched", "terminal_state": "active"}):
            current = self.sync()
        self.assertEqual((current["worker_status"], current["dispatch_status"], current["terminal_state"]),
                         ("ready", "dispatched", "active"))
        self.assertTrue(current["residual_possible"])
        self.assertEqual(leases.snapshot(self.db)["leases"][0]["state"], "active")

    def test_handover_keeps_joint_dispatch_and_row_owner(self):
        self.fake.lose = "task-create"
        self.start()
        leases.handover(self.db, actor="말랑이", commander="뭉치")
        # 공동 출동: 핸드오버 뒤에도 원래 호출자(muse)가 자기 출동을 이어 간다.
        resumed = self.start()
        self.assertEqual((resumed["state"], resumed["dispatch_id"]), ("running", "ctx_abcdef012345"))
        # 행 소유권은 그대로라 다른 호출자가 같은 task_id를 보내면 task_conflict.
        with self.assertRaisesRegex(d.DispatchError, "task_conflict"):
            d.dispatch(self.db, self.ap, "mungchi", self.body)
        self.assertEqual(self.fake.calls.count("worker-start"), 1)

    def test_terminal_worker_still_has_retained_resource(self):
        self.start()
        self.fake.worker_status = self.fake.task_status = "completed"
        inspect = self.fake.inspect_run
        with patch.object(self.fake, "inspect_run", side_effect=lambda *a: {
                **inspect(*a), "terminal_state": "retained"}):
            observed = self.sync()
            self.assertTrue(observed["residual_possible"])
            self.assertEqual(observed["task_status"], "completed")
        self.assertEqual(leases.snapshot(self.db)["leases"][0]["state"], "active")

    def test_lost_remote_approval_receipt_no_resend(self):
        self.start()
        self.fake.prompts["approval_a"] = "a" * 64
        self.sync()
        rid = approvals.snapshot(self.ap)["items"][0]["id"]
        self.vote(rid)
        self.fake.lose = "approve"
        with self.assertRaisesRegex(d.DispatchError, "receipt_unconfirmed"):
            d.deliver_approval(self.db, self.ap, "muse", rid)
        self.assertTrue(d.deliver_approval(self.db, self.ap, "muse", rid)["ok"])
        self.assertEqual(self.fake.calls.count("approve"), 1)

    def test_prompt_content_changed(self):
        self.start()
        self.fake.prompts["approval_a"] = "a" * 64
        self.sync()
        rid = approvals.snapshot(self.ap)["items"][0]["id"]
        self.vote(rid)
        self.fake.prompts["approval_a"] = "b" * 64
        with self.assertRaisesRegex(d.DispatchError, "approval_mismatch"):
            d.deliver_approval(self.db, self.ap, "muse", rid)
        self.assertNotIn("approve", self.fake.calls)


if __name__ == "__main__":
    unittest.main()
