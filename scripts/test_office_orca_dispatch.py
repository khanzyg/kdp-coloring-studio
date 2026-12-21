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
        self.result = None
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
            out = {}
        elif op == "task-update":
            self.task_status = "failed"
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
                    terminal_state="released" if self.worker_status in ("stopped", "completed") else "retained",
                    result=self.result, prompt_ids=list(self.prompts), prompt_digests=self.prompts.copy(),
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

    def test_commander_and_concurrency(self):
        with self.assertRaisesRegex(d.DispatchError, "commander_required"):
            d.dispatch(self.db, self.ap, "mungchi", self.body)
        with ThreadPoolExecutor(6) as pool:
            list(pool.map(lambda _: self.start(), range(12)))
        self.assertEqual(self.fake.calls, ["run-create", "task-create", "worker-start"])
        with self.assertRaisesRegex(d.DispatchError, "resource_busy"):
            self.start(task_id="task_another")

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

    def test_handover_cannot_resume_previous_caller(self):
        self.fake.lose = "task-create"
        self.start()
        leases.handover(self.db, actor="말랑이", commander="뭉치")
        with self.assertRaisesRegex(d.DispatchError, "commander_required"):
            self.start()
        with self.assertRaisesRegex(d.DispatchError, "task_conflict"):
            d.dispatch(self.db, self.ap, "mungchi", self.body)
        self.assertNotIn("worker-start", self.fake.calls)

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
