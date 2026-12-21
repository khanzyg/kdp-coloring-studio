"""Phone approval decisions through an isolated bridge and an inert job worker."""
from concurrent.futures import ThreadPoolExecutor
import http.client
import json
import secrets
import unittest
from datetime import datetime
from unittest.mock import patch

from office_approval_owner import provision
import office_approvals
import office_orca_dispatch
import office_orca_lease
from test_office_orca_dispatch import Fake
import test_office_approval_http as fixtures


class PhoneApprovalTests(unittest.TestCase):
    setUp = fixtures.ApprovalHTTPTests.setUp
    bridge = fixtures.ApprovalHTTPTests.bridge
    http = fixtures.ApprovalHTTPTests.http

    def owner_key(self, server):
        provision(server.owner_approval_file)
        original = server.owner_approval_file.read_text(encoding="ascii")
        with self.assertRaises(FileExistsError):
            provision(server.owner_approval_file)
        self.assertEqual(server.owner_approval_file.read_text(encoding="ascii"), original)
        return original

    def decision(self, row, owner=None, *, decision="approve", key="one", channel="phone", token=True, extra=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + self.token
        if owner is not None:
            headers["X-Office-Approval-Key"] = owner
        try:
            body = dict(channel=channel, decision=decision, idempotency_key=key, **(extra or {}))
            connection.request("POST", "/api/approvals/" + row["id"] + "/decide", json.dumps(body), headers)
            response = connection.getresponse()
            return response.status, json.load(response)
        finally:
            connection.close()

    def test_owner_and_channel_required_standalone_cannot_start_worker(self):
        with self.bridge() as (server, create):
            row = self.http(body=self.request)[1]["approval"]
            self.assertEqual(self.decision(row, secrets.token_urlsafe(32))[0], 403)
            owner = self.owner_key(server)
            self.assertEqual(self.decision(row, owner, token=False)[0], 401)
            self.assertEqual(self.decision(row)[1]["error"], "owner_required")
            self.assertEqual(self.decision(row, self.token)[0], 403)
            self.assertEqual(self.decision(row, owner, channel="cli")[0], 403)
            self.assertEqual(self.decision(row, owner, extra={"prompt": "other"})[0], 400)
            self.assertEqual(self.decision(row, owner)[1]["approval"]["status"], "approved")
            self.assertEqual(self.decision(row, owner)[1]["execution_status"], "unused")
            self.assertEqual(self.decision(row, owner, decision="deny")[1]["error"], "idempotency_conflict")
            other = self.http(body={**self.request, "request_key": "other"})[1]["approval"]
            self.assertEqual(self.decision(other, owner)[1]["error"], "idempotency_conflict")
            create.assert_not_called()

    def test_expiry_and_denial_never_submit(self):
        with self.bridge() as (server, create):
            key = self.owner_key(server)
            for i in range(2):
                task = dict(agent="fixture", action_type="payment", prompt="fixture", request_key=str(i))
                row = self.http("/exec", task)[1]["approval"]
                if i == 0:
                    expires = datetime.fromisoformat(row["expires_at"]).timestamp()
                    created = datetime.fromisoformat(row["created_at"]).timestamp()
                    self.assertAlmostEqual(expires - created, 900)
                    with patch.object(office_approvals, "time") as clock:
                        clock.time.return_value = expires + 0.001
                        status, payload = self.decision(row, key)
                        self.assertEqual((status, payload["error"]), (410, "approval_expired"))
                    continue
                self.assertEqual(self.decision(row, key, decision="deny")[1]["approval"]["status"], "denied")
            create.assert_not_called()

    def test_restarted_bridge_resumes_exact_job_once_under_concurrency(self):
        task = dict(agent="fixture", prompt="fixture payment", action_type="payment", request_key="original")
        with self.bridge() as (server, create):
            owner = self.owner_key(server)
            row = self.http("/exec", task)[1]["approval"]
            create.assert_not_called()
        with self.bridge(accept_job=True) as (server, create):
            with ThreadPoolExecutor(2) as pool:
                replies = list(pool.map(lambda _: self.decision(row, owner), range(2)))
            self.assertTrue(all(status in (200, 202) for status, _ in replies), replies)
            create.assert_called_once()
            server.spawn_job_worker.assert_called_once()
            submitted = create.call_args.kwargs
            self.assertEqual(submitted["caller"]["id"], "pc")  # original loopback /exec caller
            self.assertTrue(submitted["prompts"]["fixture"].startswith(task["prompt"]))
            accepted = self.decision(row, owner)[1]["approval"]
            self.assertEqual(accepted["execution_status"], "completed")
            self.assertTrue(accepted["receipt"].startswith("accepted:job_"))
            self.assertEqual(self.http("/exec", task)[1]["job_id"], accepted["receipt"].split(":")[1])
            self.assertEqual(self.decision(row, owner, key="different")[0], 409)
            create.assert_called_once()

    def test_worker_start_failure_is_terminal_and_never_resent(self):
        with self.bridge(accept_job=True) as (server, create):
            owner = self.owner_key(server)
            server.spawn_job_worker.return_value = False
            row = self.http("/exec", dict(agent="fixture", prompt="fixture", action_type="payment"))[1]["approval"]
            code, payload = self.decision(row, owner)
            self.assertEqual((code, payload["error"]), (503, "worker_start_failed"))
            self.assertEqual(payload["approval"]["execution_status"], "failed")
            self.assertEqual(self.decision(row, owner)[1]["error"], "resume_rejected")
            create.assert_called_once()

    def test_orca_decision_resumes_bound_dispatch_once(self):
        with self.bridge() as (server, create), patch.object(office_orca_dispatch, "cli", Fake()) as engine:
            owner = self.owner_key(server)
            office_orca_lease.initialize_commander(server.orca_db, actor="operator", commander="뭉치")
            task = dict(task_id="task_phone", title="fixture", instruction="read fixture",
                        agent="claude", scope="project")
            status, pending = self.http("/api/orca/dispatch", task)
            self.assertEqual((status, pending.get("state")), (202, "approval_required"), pending)
            row = dict(id=pending["request_id"])
            self.assertEqual(engine.calls, [])
            status, accepted = self.decision(row, owner)
            self.assertEqual((status, accepted.get("execution_status")), (200, "completed"), accepted)
            self.assertEqual(accepted["dispatch"]["state"], "running")
            self.assertEqual(self.decision(row, owner)[0], 200)
            self.assertEqual(engine.calls, ["run-create", "task-create", "worker-start"])
            create.assert_not_called()
