"""Approval contract tests with a temporary HTTP bridge, database and inert worker."""
import http.client
import json
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
import secrets
import tempfile
import threading
import unittest
from unittest.mock import patch

import office_approvals
import pc_office_server as pc


class ApprovalHTTPTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.token = secrets.token_urlsafe(32)
        self.enterContext(patch.object(pc, "REPO_ROOT", self.root))
        self.enterContext(patch.object(pc.chef_api, "build_chef_app", return_value=None))
        self.request = dict(summary="fixture", scope="draft", target="fixture", request_key="sample")

    @contextmanager
    def bridge(self, *, accept_job=False):
        server = pc.OfficeBridgeServer(
            ("127.0.0.1", 0), pc.BridgeHandler, token=self.token,
            presets={"fixture": {"cmd": ["nonexistent-fixture-worker"], "label": "Fixture"}},
            token_file=None, tunnel_file=None, state_file=self.root / "bridge.json",
            save_minutes_enabled=False, projects=pc.ProjectRegistry(None, self.root),
            inbox_dir=self.root / "inbox", chef_state_dir=self.root / "chef",
        )
        with server, patch.object(server, "spawn_job_worker", return_value=True), patch.object(
                server.jobs, "create", side_effect=server.jobs.create if accept_job else None,
                return_value=None) as create:
            self.port = server.server_port
            thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
            thread.start()
            try:
                yield server, create
            finally:
                server.shutdown()
                thread.join()

    def http(self, path="/api/approvals", body=None, *, authenticated=True):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        headers = {"Content-Type": "application/json"}
        if authenticated:
            headers["Authorization"] = "Bearer " + self.token
        try:
            conn.request("GET" if body is None else "POST", path,
                         None if body is None else json.dumps(body), headers)
            response = conn.getresponse()
            return response.status, json.load(response)
        finally:
            conn.close()

    def test_read_submit_and_identity_contract(self):
        with self.bridge() as (_, create):
            for body in (None, self.request):
                self.assertEqual(self.http(body=body, authenticated=False)[0], 401)
            for extra in ({"caller": "fixture"}, {"decision": "approve"}, {"decision": "deny"}):
                status, payload = self.http(body={**self.request, **extra})
                self.assertEqual((status, payload["error"]), (403, "request_only"))
            status, snapshot = self.http()
            self.assertEqual((status, snapshot["items"], snapshot["can_decide"]), (200, [], False))
            create.assert_not_called()

    def test_duplicate_survives_bridge_restart_and_expires(self):
        with self.bridge():
            status, result = self.http(body=self.request)
            self.assertEqual(status, 200)
            row = result["approval"]
            self.assertEqual((row["caller"], row["status"]), ("mungchi", "pending"))
        with self.bridge():
            status, result = self.http(body=self.request)
            self.assertEqual((status, result["approval"]["id"]), (200, row["id"]))
            future = datetime.fromisoformat(row["expires_at"]).timestamp() + 1
            with patch.object(office_approvals, "time") as ledger_clock:
                ledger_clock.time.return_value = future
                status, snapshot = self.http()
            self.assertEqual(status, 200)
            item, = snapshot["items"]
            event, = snapshot["events"]
            self.assertEqual((item["id"], item["status"], event["request_id"]),
                             (row["id"], "expired", row["id"]))

    def test_manual_actions_require_approval_before_job_creation(self):
        with self.bridge() as (_, create):
            cases = [("삭제", "delete"), ("배포", "publish"), ("git push", "publish"),
                     ("결제", "payment"), ("외부 전송", "send"), ("계정 변경", "account_change")]
            for prompt, scope in cases:
                with self.subTest(prompt=prompt):
                    code, reply = self.http("/exec", {"agent": "fixture", "prompt": prompt})
                    self.assertEqual((code, reply["error"]), (403, "manual_approval_required"))
                    self.assertEqual(reply["approval"]["scope"], scope)
            code, reply = self.http("/exec", dict(agent="fixture", prompt="draft", action_type="payment"))
            self.assertEqual((code, reply["approval"]["scope"]), (403, "payment"))
            create.assert_not_called()

    def test_missing_database_blocks_read_registration_and_job(self):
        with self.bridge() as (server, create):
            server.approval_db.unlink()
            for path, body in (("/api/approvals", None), ("/api/approvals", self.request),
                               ("/exec", {"agent": "fixture", "prompt": "fixture 삭제"})):
                status, response = self.http(path, body)
                self.assertEqual((status, response["error"]), (503, "approval_unavailable"))
            self.assertFalse(server.approval_db.exists())
            create.assert_not_called()

    def test_owner_decision_accepts_once_and_replays_receipt(self):
        with self.bridge(accept_job=True) as (server, create):
            task = dict(agent="fixture", prompt="fixture 삭제", request_key="release-once")
            code, pending = self.http("/exec", task)
            self.assertEqual((code, pending["error"]), (403, "manual_approval_required"))
            create.assert_not_called()
            approval_id = pending["approval"]["id"]
            office_approvals.decide(server.approval_db, approval_id, "approve",
                                    principal="yongmin", verifier=lambda _: True)
            code, accepted = self.http("/exec", task)
            self.assertEqual(code, 202, accepted)
            code, replay = self.http("/exec", task)
            self.assertEqual(code, 200, replay)
            self.assertTrue(replay["replayed"])
            self.assertEqual(replay["job_id"], accepted["job_id"])
            create.assert_called_once()
            code, snapshot = self.http()
            self.assertEqual(code, 200)
            row, = snapshot["items"]
            self.assertEqual((row["id"], row["receipt"], row["execution_status"]),
                             (approval_id, "accepted:" + accepted["job_id"], "completed"))
            self.assertEqual(sum(e["kind"] == "receipt" for e in snapshot["events"]), 1)


if __name__ == "__main__":
    unittest.main()
