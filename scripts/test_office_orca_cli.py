"""Tests use fake CLI responses, including ambiguous outcomes and credential-shaped fields."""
import json
import subprocess
import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import office_orca_cli as cli

RID = "4c026711-ae08-4c5d-a6c9-e65a4141ff79"
DID = "dispatch_test"


TREE = {"worktree": {"path": str(cli.ROOT), "isArchived": False}}
SELECTOR = "path:" + str(cli.ROOT)
CREATE = ["terminal", "create", "--worktree", SELECTOR, "--title", "orchestrator"]
DISABLED = {"enabled": False, "ready": False, "reason": "coordinator_unavailable"}
READY = {"enabled": True, "ready": True, "reason": "ready"}


def tab(handle, **changed):
    return {"handle": handle, "title": "orchestrator", "worktreePath": str(cli.ROOT),
            "connected": True, "writable": True, **changed}


class FakeOrca:
    """Stands in for _result: a fixed terminal list, an optional created handle."""

    def __init__(self, terminals, created=None, tree=TREE):
        self.terminals, self.created, self.tree, self.calls = terminals, created, tree, []

    def __call__(self, args, *, caller=None):
        self.calls.append(list(args))
        if args[:2] == ["worktree", "show"]:
            return self.tree
        if args[:2] == ["terminal", "list"]:
            return {"terminals": self.terminals}
        if args[:2] == ["terminal", "create"]:
            if self.created is None:
                raise cli.Unavailable
            self.terminals = [*self.terminals, tab(self.created)]
            return {"terminal": {"handle": self.created}}
        if args[:2] == ["orchestration", "run-current"]:
            if caller != args[3]:
                raise cli.Unavailable
            return {"runId": None}
        raise AssertionError(args)

    def creates(self):
        return [c for c in self.calls if c[:2] == ["terminal", "create"]]


class CoordinatorRecoveryTests(unittest.TestCase):
    def setUp(self):
        cli._recovery_at = None
        self.dir = TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.file = Path(self.dir.name) / "orca4" / "coordinator.json"
        patcher = patch.object(cli, "COORDINATOR", self.file)
        patcher.start()
        self.addCleanup(patcher.stop)

    def write(self, data):
        self.file.parent.mkdir(parents=True, exist_ok=True)
        self.file.write_text(json.dumps(data), encoding="utf-8")

    def stored(self):
        return json.loads(self.file.read_bytes().decode("utf-8"))

    def test_dead_or_missing_handle_reuses_live_orchestrator_tab(self):
        for label in ("missing", "dead", "malformed"):
            with self.subTest(label):
                cli._recovery_at = None
                self.file.unlink(missing_ok=True)
                if label != "missing":
                    self.write({"handle": "term_dead" if label == "dead" else "nope", "note": "kept"})
                orca = FakeOrca([tab("term_shell", title="pwsh"), tab("term_down", connected=False),
                                 tab("term_ro", writable=False), tab("term_far", worktreePath=str(cli.ROOT.parent)),
                                 tab("bad handle"), tab("term_first", title="Orchestrator"), tab("term_second")])
                with patch.object(cli, "_result", orca):
                    self.assertEqual(cli.readiness(), READY)
                    self.assertEqual(cli._caller(), "term_first")
                self.assertEqual(orca.creates(), [])
                self.assertEqual(self.stored()["handle"], "term_first")
                self.assertEqual(self.stored().get("note"), None if label == "missing" else "kept")
                self.assertFalse(self.file.read_bytes().startswith(b"\xef\xbb\xbf"))

    def test_creates_exactly_one_tab_when_no_orchestrator_is_alive(self):
        self.write({"handle": "term_dead"})
        orca = FakeOrca([tab("term_dead", connected=False), tab("term_shell", title="pwsh")], created="term_new")
        with patch.object(cli, "_result", orca):
            self.assertEqual(cli.readiness(), READY)
            self.assertEqual(cli.readiness(), READY)
        self.assertEqual(orca.creates(), [CREATE])
        self.assertEqual(self.stored(), {"handle": "term_new"})

    def test_orca_down_keeps_original_reason_without_creating(self):
        self.write({"handle": "term_dead"})
        with patch.object(cli, "_result", side_effect=cli.Unavailable) as result:
            self.assertEqual(cli.readiness(), {"enabled": False, "ready": False, "reason": "orca_unavailable"})
        self.assertEqual(result.call_count, 1)
        self.assertIsNone(cli._recovery_at)
        # Orca dies between the failed binding check and the recovery attempt.
        self.file.unlink()
        with patch.object(cli, "_result", side_effect=cli.Unavailable) as result:
            self.assertEqual(cli.readiness(), DISABLED)
        self.assertNotIn(CREATE, [c.args[0] for c in result.call_args_list])
        self.assertFalse(self.file.exists())
        # A create that fails or returns no usable handle leaves the file alone.
        for created in ({"terminal": {"handle": "--help"}}, {}, cli.Unavailable()):
            cli._recovery_at = None
            self.write({"handle": "term_dead"})
            with patch.object(cli, "_result", side_effect=[TREE, {"terminals": []}, TREE, {"terminals": []}, created]):
                self.assertEqual(cli.readiness(), DISABLED)
            self.assertEqual(self.stored(), {"handle": "term_dead"})

    def test_cooldown_blocks_repeat_attempts(self):
        orca = FakeOrca([], created=None)
        with patch.object(cli, "_result", orca), patch.object(cli.time, "monotonic", return_value=100.0) as clock:
            self.assertEqual(cli.readiness(), DISABLED)
            attempted = len(orca.calls)
            self.assertEqual(len(orca.creates()), 1)
            for _ in range(5):
                self.assertEqual(cli.readiness(), DISABLED)
            self.assertEqual(len(orca.calls), attempted)
            clock.return_value = 100.0 + cli.RECOVERY_COOLDOWN_SECONDS
            orca.created = "term_late"
            self.assertEqual(cli.readiness(), READY)
        self.assertEqual(len(orca.creates()), 2)

    def test_concurrent_recovery_creates_one_tab(self):
        entered, release = threading.Event(), threading.Event()
        orca = FakeOrca([], created="term_new")

        def slow(args, *, caller=None):
            if args[:2] == ["terminal", "create"]:
                entered.set()
                release.wait(5)
            return orca(args, caller=caller)

        with patch.object(cli, "_result", slow):
            first = threading.Thread(target=cli.readiness)
            first.start()
            self.assertTrue(entered.wait(5))
            self.assertEqual(cli.readiness(), DISABLED)
            release.set()
            first.join(5)
            self.assertEqual(cli.readiness(), READY)
        self.assertEqual(orca.creates(), [CREATE])

    def test_bad_worktree_stays_disabled(self):
        bad = {"enabled": False, "ready": False, "reason": "worktree_unavailable"}
        for tree in ({"worktree": {"path": str(cli.ROOT), "isArchived": True}},
                     {"worktree": {"path": str(cli.ROOT.parent), "isArchived": False}}):
            for stored in ({"handle": "term_dead"}, None):
                cli._recovery_at = None
                self.file.unlink(missing_ok=True)
                if stored:
                    self.write(stored)
                orca = FakeOrca([tab("term_live")], created="term_new", tree=tree)
                with patch.object(cli, "_result", orca):
                    self.assertEqual(cli.readiness(), bad if stored else DISABLED)
                self.assertEqual(orca.creates(), [])
                self.assertEqual(self.file.exists(), bool(stored))

    def test_mutation_path_keeps_strict_binding_and_never_recovers(self):
        self.write({"handle": "term_dead"})
        orca = FakeOrca([tab("term_live")], created="term_new")
        with patch.object(cli, "_result", orca), self.assertRaisesRegex(cli.Unavailable, "coordinator_unavailable"):
            cli.mutate("worker-stop", dispatch_id=DID)
        self.assertEqual(orca.creates(), [])
        self.assertEqual(self.stored(), {"handle": "term_dead"})


class OrcaCliTests(unittest.TestCase):
    def setUp(self):
        cli._recovery_at = None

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
                elsewhere = {"terminals": [{**terminal, "title": "orchestrator",
                                            "worktreePath": str(cli.ROOT.parent)}]}
                # The second check fails the binding; recovery must not adopt the foreign tab,
                # and its one create attempt fails, so the stored handle is untouched.
                result.side_effect = [tree, {"terminals": [terminal]}, {"runId": None},
                                      tree, elsewhere, tree, elsewhere, cli.Unavailable()]
                self.assertTrue(cli.readiness()["enabled"])
                self.assertEqual(cli.readiness(), DISABLED)
                self.assertEqual(result.call_count, 8)
                self.assertEqual(json.loads(file.read_text()), {"handle": "term_test"})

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
    def test_discover_follows_run_list_pages(self, result):
        other = {"id": "run_page1", "objective": "other"}
        target = {"id": "run_ok", "objective": "marker"}
        result.side_effect = [{"runs": [other], "nextCursor": "cursor_page2"},
                              {"runs": [target]},
                              {"runId": "run_ok", "tasks": [{"id": "task_a", "spec": "spec"}]}]
        self.assertEqual(cli.discover(objective="marker", spec="spec"),
                         {"run_id": "run_ok", "task_id": "task_a"})
        self.assertEqual(result.call_args_list[1].args[0],
                         ["orchestration", "run-list", "--full", "--cursor", "cursor_page2"])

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
