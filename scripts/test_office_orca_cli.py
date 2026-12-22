"""Tests use fake CLI responses, including ambiguous outcomes and credential-shaped fields."""
import json
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import office_orca_cli as cli

RID = "4c026711-ae08-4c5d-a6c9-e65a4141ff79"
DID = "dispatch_test"


class OrcaCliTests(unittest.TestCase):
    @patch.object(cli, "_caller", return_value="term_fixture")
    @patch.object(cli, "_execute")
    def test_fixed_start(self, execute, caller):
        execute.return_value = {"ok": True, "result": {"dispatchId": DID, "token": "private"}}
        out = cli.mutate("worker-start", agent="codex", run_id="run_a", task_id="task_b")
        self.assertEqual(out, {"status": "applied", "request_id": None, "dispatch_id": DID})
        self.assertEqual(execute.call_args.args[0], ["orchestration", "worker-start", "--run", "run_a",
                         "--task", "task_b", "--agent", "codex", "--worktree", "path:" + str(cli.ROOT),
                         "--model", "gpt-6.2-sol", "--effort", "high", "--from", "term_fixture", "--full"])
        self.assertEqual(execute.call_count, 1)

    @patch.object(cli, "_caller", return_value="term_fixture")
    @patch.object(cli, "_execute")
    def test_gemini_start_uses_antigravity_neon_high(self, execute, caller):
        execute.return_value = {"ok": True, "result": {"dispatchId": DID}}
        self.assertEqual(cli.mutate("worker-start", agent="gemini", run_id="run_a", task_id="task_b"),
                         {"status": "applied", "request_id": None, "dispatch_id": DID})
        self.assertEqual(execute.call_args.args[0], ["orchestration", "worker-start", "--run", "run_a",
                         "--task", "task_b", "--agent", "antigravity", "--worktree", "path:" + str(cli.ROOT),
                         "--model", "gemini-4-neon", "--effort", "high", "--from", "term_fixture", "--full"])
        execute.assert_called_once()
        with self.assertRaisesRegex(ValueError, "invalid_agent"):
            cli._args("worker-start", dict(agent="antigravity", run_id="run_a", task_id="task_b"))

    def test_read_update_preserves_fixed_cancel_command(self):
        ids = dict(run_id="run_a", task_id="task_b")
        self.assertEqual(cli._args("task-update", ids)[-4:], ["--status", "failed", "--result", "cancelled"])
        self.assertEqual(cli._args("task-update", dict(ids, read_completed=True))[-4:],
                         ["--status", "completed", "--result", "ORCA_READ_OK"])
        for extra in (dict(read_completed=False), dict(status="completed"), dict(read_completed="yes")):
            with self.assertRaisesRegex(ValueError, "invalid_operation"):
                cli._args("task-update", dict(ids, **extra))

    @patch.object(cli, "_caller")
    def test_reject_untrusted_flags(self, caller):
        for op, fields in [("dispatch", {}), ("worker-start", dict(agent="codex", task_id="--full",
                           run_id="run_a")), ("run-create", {"objective": "--help"}),
                           ("worker-stop", {"dispatch_id": DID, "extra": "--help"}),
                           ("run-create", {"objective": "hello", "request_id": RID})]:
            with self.subTest(op=op), self.assertRaises(ValueError):
                cli.mutate(op, **fields)
        caller.assert_not_called()

    @patch.object(cli, "_caller", return_value="term_fixture")
    @patch.object(cli, "_execute")
    def test_ambiguous_never_resends(self, execute, caller):
        execute.side_effect = [cli.Unavailable(), {"ok": False, "error":
                               {"details": {"requestId": RID}, "message": "private"}}]
        self.assertEqual(cli.mutate("worker-stop", dispatch_id=DID), {"status": "unknown", "request_id": None})
        self.assertEqual(cli.mutate("worker-stop", dispatch_id=DID), {"status": "unknown", "request_id": RID})
        self.assertEqual(execute.call_count, 2)

    @patch.object(cli, "_caller", return_value="term_fixture")
    @patch.object(cli, "_result")
    def test_original_receipt_only(self, result, caller):
        result.return_value = {"requestId": RID, "state": "absent", "token": "private"}
        self.assertEqual(cli.request_show(RID), {"status": "unknown", "request_id": RID, "receipt_state": "absent"})
        self.assertEqual(result.call_args.args[0], ["orchestration", "request-show", "--request", RID, "--full"])
        result.return_value["requestId"] = "another"
        with self.assertRaises(cli.Unavailable):
            cli.request_show(RID)

    @patch.object(cli, "_result")
    def test_coordinator_exact_binding(self, result):
        with TemporaryDirectory() as d:
            file = Path(d) / "coordinator.json"
            file.write_text(json.dumps({"handle": "term_test"}))
            with patch.object(cli, "COORDINATOR", file):
                tree = {"worktree": {"path": str(cli.ROOT), "isArchived": False}}
                terminal = {"handle": "term_test", "worktreePath": str(cli.ROOT), "writable": True, "connected": True}
                result.side_effect = [tree, {"terminals": [terminal]}, {"runId": None},
                                      tree, {"terminals": [{**terminal, "worktreePath": str(cli.ROOT.parent)}]}]
                self.assertTrue(cli.readiness()["enabled"])
                self.assertFalse(cli.readiness()["enabled"])

    @patch.object(cli, "_result")
    def test_inspection(self, result):
        run = {"run": {"id": "run_a"}}
        tasks = {"tasks": [{"id": "task_a", "status": "completed", "result": "secret text"}], "runId": "run_a"}
        workers = {"workers": [{"dispatchId": DID, "taskId": "task_a", "runId": "run_a", "status": "done"}]}
        detail = {"dispatchId": DID, "pendingApprovals": [{"approvalId": "prompt_1", "prompt": "secret text"}]}
        result.side_effect = [run, tasks, workers, detail, run, tasks, {"workers": [
            {**workers["workers"][0], "taskId": "task_other"}]}]
        out = cli.inspect_run("run_a", "task_a", DID)
        self.assertEqual(out["prompt_ids"], ["prompt_1"])
        self.assertEqual(len(out["prompt_digests"]["prompt_1"]), 64)
        self.assertTrue(out["result_available"])
        self.assertNotIn("secret text", str(out))
        with self.assertRaises(cli.Unavailable):
            cli.inspect_run("run_a", "task_a", DID)

    @patch.object(cli, "_result")
    def test_unique_recovery(self, result):
        r = {"id": "run_ok", "objective": "marker"}
        result.side_effect = [{"runs": [r, r]}, {"runs": [r]},
                              {"runId": "run_ok", "tasks": [{"id": "task_a", "spec": "spec"}]}]
        self.assertEqual(cli.discover(objective="marker"), {})
        self.assertEqual(cli.discover(objective="marker", spec="spec"), {"run_id": "run_ok", "task_id": "task_a"})

    @patch.object(cli, "_result")
    def test_gemini_recovery_preserves_history_and_rejects_ambiguity(self, result):
        def worker(provider, dispatch):
            return {"runId": "run_a", "taskId": "task_b", "dispatchId": dispatch,
                    "projection": {"provider": {"id": provider}}}

        old = worker("gemini", "dispatch_old")
        new = worker("antigravity", "dispatch_new")
        other = worker("grok", "dispatch_other")
        base = {"run_id": "run_a", "task_id": "task_b"}
        for rows, expected in (([new, other], dict(base, dispatch_id="dispatch_new")),
                               ([old], dict(base, dispatch_id="dispatch_old")),
                               ([old, new], base), ([other], base), ([worker(None, DID)], base)):
            result.side_effect = [{"runs": [{"id": "run_a", "objective": "marker"}]},
                                  {"runId": "run_a", "tasks": [{"id": "task_b", "spec": "spec"}]},
                                  {"workers": rows}]
            self.assertEqual(cli.discover(objective="marker", spec="spec", agent="gemini"), expected)

    @patch.object(cli, "_session_result")
    @patch.object(cli, "_result")
    def test_stopped_worker_can_be_observed_after_session_disappears(self, result, session):
        row = {"dispatchId": DID, "runId": "run_a", "taskId": "task_a", "workerState": "stopped",
               "dispatchStatus": "failed", "terminalState": "released"}
        result.side_effect = [{"run": {"id": "run_a"}}, {"runId": "run_a", "tasks": [
            {"id": "task_a", "status": "blocked"}]}, {"workers": [row]}, {"dispatchId": DID}]
        session.side_effect = cli.Unavailable
        obs = cli.inspect_run("run_a", "task_a", DID)
        self.assertEqual((obs["worker_status"], obs["terminal_state"]), ("stopped", "released"))
        self.assertNotIn("result_source", obs)

    @patch.object(cli, "_result")
    def test_worker_session_has_to_match_resource_and_project(self, result):
        did = "ctx_123456789abc"
        self.assertEqual(cli._identifier(did, "dispatch"), did)
        obs = {"dispatch": {"id": did, "runId": "run_a", "taskId": "task_b"},
               "worker": {"dispatchId": did, "worktreeId": "tree", "residualResources": [
                   {"kind": "terminal", "role": "agent", "sessionId": RID}]},
               "observation": {"exactWorker": True},
               "projection": {"runId": "run_a", "taskId": "task_b", "provider": {"id": "codex"}}}
        record = {"agent": "codex", "worktreeId": "tree", "orcaSessionId": RID, "state": "done",
                  "lastAssistantMessage": "ORCA_READ_OK"}
        result.return_value = {"agents": [record]}
        evidence = cli._session_result(obs, "run_a", "task_b", did)
        self.assertEqual((evidence["result_source"], evidence["result_agent"]), ("worker_session", "codex"))
        for changed in (dict(orcaSessionId=None), dict(worktreeId="other"), dict(agent="grok"),
                        dict(lastAssistantMessage="private"), dict(state="working")):
            result.return_value = {"agents": [{**record, **changed}]}
            self.assertNotIn("result", cli._session_result(obs, "run_a", "task_b", did))
        self.assertEqual(cli._receipt({"result": {"mutation": {"requestId": RID}}}), RID)

        for provider in ("gemini", "antigravity"):
            obs["projection"]["provider"]["id"] = provider
            gemini_record = {**record, "agent": provider}
            result.return_value = {"agents": [gemini_record]}
            evidence = cli._session_result(obs, "run_a", "task_b", did)
            self.assertEqual(evidence["result_agent"], "gemini")
            self.assertEqual(evidence["result"], "ORCA_READ_OK")
            for changed in (dict(agent="grok"), dict(agent="gemini" if provider == "antigravity" else "antigravity"),
                            dict(orcaSessionId="other"), dict(worktreeId="other")):
                result.return_value = {"agents": [{**gemini_record, **changed}]}
                self.assertNotIn("result", cli._session_result(obs, "run_a", "task_b", did))
            result.return_value = {"agents": [gemini_record, gemini_record]}
            self.assertNotIn("result", cli._session_result(obs, "run_a", "task_b", did))

    @patch.object(cli, "_caller", return_value="term_fixture")
    @patch.object(cli, "_execute")
    def test_only_public_error_codes_escape(self, execute, caller):
        for code in ("no_active_sender_terminal", "PRIVATE_KEY", "private_snake_secret", ["token"]):
            execute.return_value = {"ok": False, "error": {"code": code, "message": "hidden", "token": "hidden"}}
            result = cli.mutate("worker-stop", dispatch_id=DID)
            expected = {"status": "unknown", "request_id": None}
            if code == "no_active_sender_terminal":
                expected["error_code"] = code
            self.assertEqual(result, expected)

    @patch.object(cli.subprocess, "run")
    def test_timeout_preserves_only_uniquely_labelled_original(self, run):
        run.side_effect = subprocess.TimeoutExpired("orca", 100, stderr=f"private --retry-request {RID}".encode())
        self.assertEqual(cli._execute(["orchestration", "worker-stop"]), {"ok": False, "requestId": RID})
        self.assertEqual(run.call_count, 1)
        self.assertIsNone(cli._uncertain("arbitrary " + RID)["requestId"])

    @patch.object(cli.subprocess, "run")
    def test_shell_disabled(self, run):
        run.return_value = subprocess.CompletedProcess([], 0, b'{"ok":true}')
        cli._execute(["orchestration", "run-list"])
        self.assertFalse(run.call_args.kwargs["shell"])
        self.assertEqual(run.call_args.args[0][-3:], ["--environment", "local", "--json"])
        self.assertEqual(run.call_args.kwargs["stderr"], subprocess.PIPE)


if __name__ == "__main__":
    unittest.main()
