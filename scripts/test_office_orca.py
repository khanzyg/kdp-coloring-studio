"""Read-only Orca bridge contract and redaction regression checks."""
import json
import subprocess
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import office_callers
import office_orca as orca
import office_routes


class OrcaBridgeTests(unittest.TestCase):
    @patch.object(orca, "response", side_effect=lambda _: {"ok": True})
    def test_bridge_restart_reads_same_ledger_and_storage_failure_is_not_empty(self, _response):
        import office_orca_lease as ledger
        from test_office_orca_ui import bridge, query_http

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            db = root / "state.orca.sqlite3"
            with bridge(root) as (url, token):
                self.assertEqual(query_http(url, "/api/orca", token)[1]["coordination"]["status"],
                                 "unassigned")
                ledger.initialize_commander(db, actor="operator", commander="말랑이")
                ledger.claim_lease(db, actor="말랑이", task_id="task_test", engine="orca",
                                   execution_id="run_test", repo_id="repo_test", worktree=root)
                ledger.handover(db, actor="말랑이", commander="뭉치")
                expected = query_http(url, "/api/orca", token)[1]["coordination"]
                self.assertEqual((expected["commander"], expected["watcher"]), ("뭉치", "말랑이"))
                self.assertEqual(expected["leases"], [dict(task_id="task_test", engine="orca",
                                                           execution_id="run_test", state="active")])
            with bridge(root) as (url, token):
                self.assertEqual(query_http(url, "/api/orca", token)[1]["coordination"], expected)
                db.rename(root / "unavailable.sqlite3")
                self.assertIsNone(query_http(url, "/api/orca", token)[1]["coordination"])
                self.assertFalse(db.exists())

    def test_exact_protected_read_route(self):
        route, _ = office_routes.resolve("GET", "/api/orca")
        self.assertFalse(route.public)
        self.assertEqual(office_callers.required_role("GET", "/api/orca"), office_callers.ROLE_READ)
        for method in ("POST", "PUT", "PATCH", "DELETE"):
            self.assertIsNone(office_routes.resolve(method, "/api/orca")[0])

    @patch.object(orca.subprocess, "run")
    def test_rejects_operations_before_spawning(self, spawn):
        queries = [{"op": [op]} for op in ("dispatch", "run-create", "task-create", "worker-start",
                                            "approve", "deny", "cancel", "preset", "set", "")]
        queries.extend([{"op": ["run-show"]}, {"op": ["status", "status"]},
                        {"op": ["status"], "id": ["run_test"]}, {"op": ["task-list"], "id": [""]},
                        {"op": ["run-show"], "id": ["--help"]},
                        {"op": ["status"], "extra": ["other"]}, {"id": ["run_test"]},
                        {"op": ["run-show"], "id": ["run_test;echo x"]},
                        {"op": ["request-show"], "id": ["run_test"]}])
        for query in queries:
            with self.subTest(query=query), self.assertRaises(ValueError):
                orca.response(query)
        spawn.assert_not_called()

    @patch.object(orca.subprocess, "run")
    def test_snapshot_cli_allowlist_and_projection(self, spawn):
        secret = "fixture-sensitive-text"
        def reply(result):
            return subprocess.CompletedProcess([], 0, json.dumps({"ok": True, "result": result,
                                                                 "_meta": {"token": secret}}).encode())
        spawn.side_effect = [reply({"runtime": {"reachable": True}}),
                             reply({"agents": [{"id": "codex", "name": secret}]}),
                             reply({"agents": [{"orcaSessionId": "session_a", "agent": "codex", "state": "done"}]}),
                             reply({"runs": [{"id": "run_test", "objective": secret}]}),
                             reply({"tasks": [{"id": "task_a", "status": "pending", "notes": secret}]})]
        snapshot = orca.response({})
        self.assertTrue(snapshot["ok"])
        self.assertIsNotNone(datetime.fromisoformat(snapshot["synced_at"]).tzinfo)
        self.assertEqual(snapshot["tasks"], [{"id": "task_a", "status": "pending", "run_id": "run_test"}])
        self.assertEqual(snapshot["agents"][0], {"id": "codex", "name": "Codex", "installed": True, "sessions": ["done"]})
        self.assertEqual(len(snapshot["agents"]), 4)
        self.assertIs(snapshot["agents"][1]["installed"], False)
        self.assertEqual(snapshot["runs"], [{"id": "run_test", "status": "unknown", "legacy": None}])
        self.assertNotIn(secret, str(snapshot))
        expected = [["status"], ["agent", "installed"], ["agent", "list"], ["orchestration", "run-list"],
                    ["orchestration", "task-list", "--run", "run_test"]]
        self.assertTrue(orca.EXECUTABLE.is_absolute())
        self.assertEqual(spawn.call_count, len(expected))
        for call, args in zip(spawn.call_args_list, expected):
            self.assertEqual(call.args[0], [str(orca.EXECUTABLE), *args, "--environment", "local", "--json"])
            self.assertFalse(call.kwargs["shell"])
            self.assertEqual(call.kwargs["stderr"], subprocess.DEVNULL)

    @patch.object(orca.subprocess, "run")
    def test_individual_queries_use_exact_arguments_and_response_fields(self, spawn):
        run_id = "run_sample"
        request_id = "01234567-89ab-4def-8012-3456789abcde"
        cases = [
            ("status", None, ["status"], {"runtime": {"reachable": True}}, {"reachable": True}),
            ("agent-installed", None, ["agent", "installed"], {"agents": [{"id": "codex", "path": "private"}]},
             {"agents": [{"id": "codex", "name": "Codex", "installed": True}]}),
            ("agent-list", None, ["agent", "list"], {"agents": [{"orcaSessionId": "session_a", "agent": "claude",
              "state": "done", "lastAssistantMessage": "private"}]},
             {"agents": [{"id": "session_a", "name": "Claude", "status": "done"}]}),
            ("run-list", None, ["orchestration", "run-list"], {"runs": [{"id": run_id, "legacy": True}]},
             {"runs": [{"id": run_id, "status": "unknown", "legacy": True}]}),
            ("run-show", run_id, ["orchestration", "run-show", "--id", run_id],
             {"runId": run_id, "status": "active", "objective": "private"}, {"id": run_id, "status": "active"}),
            ("task-list", run_id, ["orchestration", "task-list", "--run", run_id],
             {"tasks": [{"id": "task_demo", "runId": run_id, "status": "done", "prompt": "private"}]},
             {"tasks": [{"id": "task_demo", "run_id": run_id, "status": "done"}]}),
            ("worker-list", run_id, ["orchestration", "worker-list", "--run", run_id],
             {"workers": [{"workerId": "worker_demo", "state": "active", "terminal": "private"}]},
             {"workers": [{"id": "worker_demo", "status": "active"}]}),
            ("worker-list", None, ["orchestration", "worker-list"], {"workers": []}, {"workers": []}),
            ("gate-list", run_id, ["orchestration", "gate-list", "--run", run_id],
             {"gates": [{"gateId": "gate_demo", "state": "pending", "requestBody": "private"}]},
             {"gates": [{"id": "gate_demo", "status": "pending"}]}),
            ("request-show", request_id, ["orchestration", "request-show", "--request", request_id],
             {"requestId": request_id, "state": "absent", "interpretation": "private"},
             {"id": request_id, "status": "absent"}),
        ]
        self.assertEqual({case[0] for case in cases}, set(orca.COMMANDS))
        for op, identifier, argv, raw, expected in cases:
            with self.subTest(op=op, identifier=identifier):
                spawn.reset_mock()
                result = json.dumps({"ok": True, "result": raw}).encode()
                spawn.return_value = subprocess.CompletedProcess([], 0, result)
                query = {"op": [op]}
                if identifier is not None:
                    query["id"] = [identifier]
                payload = orca.response(query)
                self.assertIs(payload.pop("ok"), True)
                self.assertIsNotNone(datetime.fromisoformat(payload.pop("synced_at")).tzinfo)
                self.assertEqual(payload, expected)
                spawn.assert_called_once()
                self.assertEqual(spawn.call_args.args[0],
                                 [str(orca.EXECUTABLE), *argv, "--environment", "local", "--json"])
                self.assertFalse(spawn.call_args.kwargs["shell"])

    @patch.object(orca, "read")
    def test_gemini_snapshot_uses_antigravity_installation_and_preserves_old_sessions(self, read):
        sessions = {"agents": [{"orcaSessionId": "session_old", "agent": "gemini", "state": "failed"},
                               {"orcaSessionId": "session_new", "agent": "antigravity", "state": "done"},
                               {"orcaSessionId": "session_other", "agent": "grok", "state": "working"}]}
        for provider, expected in (("gemini", False), ("antigravity", True)):
            read.side_effect = [{"runtime": {"reachable": True}}, {"agents": [{"id": provider}]}, sessions,
                                {"runs": []}]
            snapshot = orca.response({})
            self.assertTrue(snapshot["ok"])
            agents = {agent["id"]: agent for agent in snapshot["agents"]}
            self.assertEqual(agents["gemini"], {"id": "gemini", "name": "Gemini", "installed": expected,
                                               "sessions": ["failed", "done"]})
            self.assertEqual(agents["grok"]["sessions"], ["working"])
            self.assertNotIn("antigravity", agents)

    @patch.object(orca.subprocess, "run")
    def test_partial_and_unavailable(self, spawn):
        spawn.side_effect = [subprocess.CompletedProcess([], 0, b'{"ok":true,"result":{"runtime":{"reachable":true}}}'),
                             FileNotFoundError("fixture-sensitive"), FileNotFoundError("fixture-sensitive"),
                             subprocess.CompletedProcess([], 0, b'{"ok":true,"result":{"runs":[]}}')]
        partial = orca.response({})
        self.assertEqual(partial["error"], "orca_partial")
        self.assertIsNone(partial["synced_at"])
        self.assertIsNone(partial["agents"][0]["sessions"])
        spawn.side_effect = subprocess.TimeoutExpired("fixture-sensitive", 1)
        result = orca.response({})
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "orca_unavailable")
        self.assertNotIn("fixture-sensitive", str(result))

    @patch.object(orca, "read", return_value={"runtime": {"reachable": False}})
    def test_unreachable_stops_snapshot(self, read):
        result = orca.response({})
        self.assertEqual(result["error"], "orca_unavailable")
        self.assertIsNone(result["synced_at"])
        self.assertIsNone(result["agents"][0]["installed"])
        self.assertEqual(read.call_count, 1)

    def test_details_drop_untrusted_fields(self):
        run = "run_test"
        self.assertEqual(orca.project("run-show", {"runId": run, "objective": "private"}, run),
                         {"id": run, "status": "unknown"})
        self.assertEqual(orca.project("agent-list", {"agents": [{"orcaSessionId": "session_abc",
                          "agent": "codex", "state": "done", "lastAssistantMessage": "private"}]}, None),
                         {"agents": [{"id": "session_abc", "name": "Codex", "status": "done"}]})
        with self.assertRaises(orca.Unavailable):
            orca.project("run-list", {"runs": [{"id": "Bearer private"}]}, None)

    def test_bot_group_session_does_not_fail_the_whole_agent_list(self):
        # 2026-12-24: one `bot-group-member-<uuid>` row turned every /api/orca into orca_partial.
        uuid = "12345a67-8bc9-4def-8abc-1234567890ab"
        rows = [{"orcaSessionId": uuid, "agent": "codex", "state": "done"},
                {"orcaSessionId": "bot-group-member-" + uuid, "agent": "claude", "state": "working"},
                {"orcaSessionId": "Bearer private", "agent": "grok", "state": "done"}]
        self.assertEqual(orca.project("agent-list", {"agents": rows}, None), {"agents": [
            {"id": uuid, "name": "Codex", "status": "done"},
            {"id": "bot-group-member-" + uuid, "name": "Claude", "status": "working"}]})

    @patch.object(orca.subprocess, "run")
    def test_run_list_follows_next_cursor_pages(self, spawn):
        # 2026-12-26: run-list 는 10건이 넘으면 nextCursor 로 다음 페이지를 준다 —
        # 이걸 실패로 처리해 GET /api/orca 가 orca_partial 로 떨어지던 버그 회귀 방지.
        secret = "fixture-sensitive-objective"
        def reply(result):
            return subprocess.CompletedProcess([], 0, json.dumps({"ok": True, "result": result}).encode())
        spawn.side_effect = [reply({"runtime": {"reachable": True}}),
                             reply({"agents": [{"id": "codex"}]}),
                             reply({"agents": [{"orcaSessionId": "session_a", "agent": "codex", "state": "done"}]}),
                             reply({"runs": [{"id": "run_aaa", "legacy": False, "objective": secret}],
                                    "nextCursor": "eyJjcmVhdGVk"}),
                             reply({"runs": [{"id": "run_bbb"}]}),
                             reply({"tasks": [{"id": "task_a"}]}), reply({"tasks": [{"id": "task_b"}]})]
        snapshot = orca.response({})
        self.assertTrue(snapshot["ok"])
        self.assertEqual([r["id"] for r in snapshot["runs"]], ["run_aaa", "run_bbb"])
        self.assertEqual([t["run_id"] for t in snapshot["tasks"]], ["run_aaa", "run_bbb"])
        self.assertEqual(spawn.call_count, 7)
        self.assertEqual(spawn.call_args_list[4].args[0],
                         [str(orca.EXECUTABLE), "orchestration", "run-list", "--cursor", "eyJjcmVhdGVk",
                          "--environment", "local", "--json"])
        self.assertNotIn(secret, str(snapshot))

    @patch.object(orca.subprocess, "run")
    def test_run_list_rejects_unsafe_or_repeating_cursor(self, spawn):
        def reply(result):
            return subprocess.CompletedProcess([], 0, json.dumps({"ok": True, "result": result}).encode())
        spawn.return_value = reply({"runs": [], "nextCursor": "cursor_loop"})
        with self.assertRaises(orca.Unavailable):
            orca.read_run_list(time.monotonic() + 5)
        for bad in ("--help", 7):
            spawn.return_value = reply({"runs": [], "nextCursor": bad})
            with self.assertRaises(orca.Unavailable):
                orca.read_run_list(time.monotonic() + 5)
        spawn.return_value = reply({"runs": [], "truncated": True})
        with self.assertRaises(orca.Unavailable):
            orca.read_run_list(time.monotonic() + 5)


if __name__ == "__main__":
    unittest.main()
