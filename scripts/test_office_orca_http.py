"""Phase 4 routes with real bearer authentication and temporary ledgers."""
from unittest.mock import patch

import office_orca_lease as lease
import office_orca_cli as cli
import office_orca_dispatch as dispatch
import office_orca
import office_approvals
import test_office_approval_http as fixtures
from test_office_orca_dispatch import Fake


class DispatchHTTP(fixtures.unittest.TestCase):
    setUp = fixtures.ApprovalHTTPTests.setUp
    bridge = fixtures.ApprovalHTTPTests.bridge
    http = fixtures.ApprovalHTTPTests.http
    path = "/api/orca/dispatch"
    body = dict(task_id="task_http", title="review", agent="codex", instruction="review", scope="project")

    def test_requires_bearer_even_on_loopback(self):
        with self.bridge(), patch.object(cli, "mutate") as call:
            for route in ("dispatch", "stop", "deliver"):
                self.assertEqual(self.http("/api/orca/" + route, {}, authenticated=False)[0], 401)
            self.assertEqual(self.http(self.path, dict(self.body, caller="muse"))[0], 400)
            self.assertEqual(self.http(self.path + "?role=exec", self.body)[0], 400)
            self.assertEqual(self.http("/api/orca/deliver", dict(request_id="x", decision="approve"))[0], 400)
            call.assert_not_called()

    def test_approval_and_restart(self):
        with self.bridge() as (server, _), patch.object(cli, "mutate") as call:
            lease.initialize_commander(server.orca_db, actor="operator", commander="말랑이")
            code, pending = self.http(self.path, self.body)
            self.assertEqual((code, pending["state"]), (202, "approval_required"))
            call.assert_not_called()
        with self.bridge(), patch.object(cli, "mutate") as call:
            row, = self.http()[1]["items"]
            self.assertEqual((row["id"], row["caller"]), (pending["request_id"], "mungchi"))
            self.assertEqual(self.http(self.path, self.body)[1]["request_id"], row["id"])
            call.assert_not_called()

    def test_availability_and_replay(self):
        safe = dict(self.body, title=dispatch.SAFE_TITLE, instruction=dispatch.SAFE_INSTRUCTION)
        with self.bridge() as (server, _), patch.object(office_orca, "response", side_effect=lambda q: {"ok":True}), \
                patch.object(cli, "readiness", return_value={"enabled":True}), \
                patch.object(cli, "inspect_run", side_effect=cli.Unavailable), \
                patch.object(cli, "mutate", side_effect=[
                    dict(status="applied",run_id="run_a"), dict(status="applied",task_id="task_a"),
                    dict(status="applied",dispatch_id="dispatch_a")]) as call:
            self.assertFalse(self.http("/api/orca")[1]["dispatch"]["enabled"])
            lease.initialize_commander(server.orca_db, actor="operator", commander="말랑이")
            self.assertTrue(self.http("/api/orca")[1]["dispatch"]["enabled"])
            for _ in range(2):
                code, accepted = self.http(self.path, safe)
                self.assertEqual((code, accepted.get("run_id")), (200, "run_a"))
            self.assertEqual(call.call_count, 3)
            snapshot = self.http("/api/orca")[1]
            self.assertFalse(snapshot["dispatch"]["enabled"])
            self.assertEqual(snapshot["executions"][0]["orca_task_id"], "task_a")

    def test_absent_slot_disables_dispatch_for_joint_caller(self):
        with self.bridge() as (server, _), patch.object(office_orca, "response", side_effect=lambda q: {"ok": True}), \
                patch.object(cli, "readiness", return_value={"enabled": True}):
            lease.initialize_commander(server.orca_db, actor="operator", commander="말랑이")
            self.assertTrue(self.http("/api/orca")[1]["dispatch"]["enabled"])
            lease.mark_absent(server.orca_db, actor="operator", commander="말랑이",
                              expected_version=lease.snapshot(server.orca_db)["version"])
            shown = self.http("/api/orca")[1]["dispatch"]
            self.assertEqual((shown["enabled"], shown["reason"]), (False, "commander_required"))

    def test_snapshot_partial_tracks_dashboard_sync_and_ledgers(self):
        with self.bridge() as (server, _), patch.object(office_orca, "response",
                side_effect=lambda q: {"ok": True}):
            self.assertIs(self.http("/api/orca")[1]["partial"], False)
            with patch.object(dispatch, "sync", return_value={"ok": True, "runs": [], "partial": True}):
                self.assertIs(self.http("/api/orca")[1]["partial"], True)
            with patch.object(office_orca, "response", return_value={"ok": False, "error": "orca_unavailable"}):
                self.assertIs(self.http("/api/orca")[1]["partial"], True)
            for field in ("orca_db", "approval_db"):
                with self.subTest(field=field), patch.object(server, field, None):
                    self.assertIs(self.http("/api/orca")[1]["partial"], True)
            with patch.object(lease, "snapshot", side_effect=lease.LeaseError("ledger_unavailable")):
                self.assertIs(self.http("/api/orca")[1]["partial"], True)

    def test_approved_claude_read_finishes_only_on_identical_authenticated_post(self):
        self.check_approved_read("claude")

    def test_approved_gemini_read_finishes_only_on_identical_authenticated_post(self):
        self.check_approved_read("gemini")

    def test_approved_grok_read_finishes_only_on_identical_authenticated_post(self):
        self.check_approved_read("grok")

    def check_approved_read(self, agent):
        body = dict(self.body, agent=agent, title=dispatch.APPROVED_READ_INSTRUCTION,
                    instruction=dispatch.APPROVED_READ_INSTRUCTION)
        engine = Fake()
        with self.bridge() as (server, _), patch.object(dispatch, "cli", engine), \
                patch.object(office_orca, "response", side_effect=lambda q: {"ok": True}), \
                patch.object(cli, "readiness", side_effect=engine.readiness):
            lease.initialize_commander(server.orca_db, actor="operator", commander="말랑이")
            code, pending = self.http(self.path, body)
            self.assertEqual((code, pending["state"], engine.calls), (202, "approval_required", []))
            office_approvals.decide(server.approval_db, pending["request_id"], "approve",
                                    principal="yongmin", verifier=lambda _: True)
            self.assertEqual(self.http(self.path, body)[1]["state"], "running")
            engine.result, engine.read_ready = "ORCA_READ_OK", True
            engine.worker_status, engine.task_status = "ready", "dispatched"
            self.assertEqual(self.http("/api/orca")[1]["executions"][0]["state"], "running")
            self.assertEqual(self.http(self.path, body, authenticated=False)[0], 401)
            self.assertEqual(self.http(self.path, dict(body, instruction="other"))[1]["error"], "task_conflict")
            inspect = engine.inspect_run
            for change in ({"dispatch_id": "ctx_abcdef000000"}, {"result_agent": "codex"},
                           {"result_source": None}, {"result": None}):
                with self.subTest(change=change), patch.object(engine, "inspect_run",
                        side_effect=lambda *a, **kw: {**inspect(*a, **kw), **change}):
                    self.assertEqual(self.http(self.path, body)[1]["state"], "running")
            self.assertEqual(engine.calls, ["run-create", "task-create", "worker-start"])
            engine.stop_sticks = True
            self.assertTrue(self.http(self.path, body)[1]["residual_possible"])
            self.assertEqual(engine.calls[3:], ["worker-stop"])
            engine.worker_status, engine.task_status = "stopped", "blocked"
            self.assertTrue(self.http("/api/orca")[1]["executions"][0]["residual_possible"])
            self.assertEqual(engine.calls[3:], ["worker-stop"])
            for _ in range(2):
                code, result = self.http(self.path, body)
                self.assertEqual((code, result["state"], result["result"]), (200, "completed", "ORCA_READ_OK"))
                self.assertFalse(result["residual_possible"])
            self.assertEqual(engine.calls[3:], ["worker-stop", "task-update"])
            self.assertEqual(lease.snapshot(server.orca_db)["leases"][0]["state"], "released")
