"""임시 Git 작업 트리와 로컬 파이썬 대역으로 시도·승계·단계를 검사한다."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import local_council
from chef import watchdog, worktree
from chef.approvals import ApprovalGate
from chef.config import ChefConfig
from chef.engine import ChefEngine
from chef.events import EventLog
from chef.executor import AttemptRequest, AttemptResult, SubprocessExecutor, _finish
from chef.store import ChefStore


def _git(root, *args):
    return subprocess.check_output(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
         "-c", "commit.gpgsign=false", *args], cwd=root, stderr=subprocess.PIPE, timeout=15,
    ).decode("utf-8").strip()


def _task(key, path=None, **fields):
    paths = [path] if path else []
    return dict(task_id=key, title=key, assignee=dict(agent="codex", model="test"),
                input=dict(spec="실행", refs=[]), write_scope=paths, outputs=paths,
                done_criteria=["검사"], timeout_s=30, max_attempts=3, phone_ai=False,
                **{"depends_on": [], **fields})


def _local(source):
    program = "import sys\nfrom pathlib import Path\n" + source + "\nprint('ok')"
    return dict(cmd=[sys.executable, "-I", "-B", "-X", "utf8", "-c", program], prompt_stdin=True)


class QuotaTests(unittest.TestCase):
    def test_cli_error_and_success_are_distinct(self):
        for code, stdout, stderr in [
            (1, "usage limit reached", ""), (1, "", "Rate limit exceeded"),
            (1, "", "insufficient_quota"), (1, "", "insufficient credits"),
            (1, "HTTP 429", ""), (1, "", "402 Payment Required"),
            (1, "", "LIMIT REACHED"), (1, "", "사용 한도 초과"), (402, "", ""), (429, "", ""),
            (0, "Quota exceeded", ""),
        ]:
            with self.subTest(code=code, stdout=stdout, stderr=stderr):
                result = AttemptResult("failed")
                _finish(result, "test", {}, code, stdout, stderr)
                self.assertEqual(result.status, "quota")
        for code, stdout, stderr, expected in [
            (0, "quota 및 한도 검사 완료", "usage limit: 72%", "done"),
            (1, "", "connection failed at line 1429", "failed"),
        ]:
            result = AttemptResult("failed")
            _finish(result, "test", {}, code, stdout, stderr)
            self.assertEqual(result.status, expected)

    def test_stream_errors_only(self):
        cases = [
            ("codex", {"cmd": ["--json"]}, {"type": "turn.failed", "error": {"message": "quota"}}, "quota"),
            ("codex", {"cmd": ["--json"]}, {"type": "error", "error": {"code": "insufficient_quota"}}, "quota"),
            ("gemini", {"output_format": local_council.STREAM_JSON},
             {"event": "result", "result": {"status": "ERROR", "error": {"code": 429}}}, "quota"),
            ("claude", {"cmd": ["stream-json"]},
             {"type": "result", "is_error": True, "result": "rate limit"}, "quota"),
            ("gemini", {"output_format": local_council.STREAM_JSON},
             {"event": "result", "result": {"status": "ERROR", "error": "credit balance"}}, "quota"),
            ("codex", {"cmd": ["--json"]},
             {"type": "item.completed", "item": {"type": "command_execution", "command": "echo quota"}}, "failed"),
        ]
        for agent, spec, event, expected in cases:
            with self.subTest(agent=agent, event=event):
                result = AttemptResult("failed")
                _finish(result, agent, spec, 0, json.dumps(event), "")
                self.assertEqual(result.status, expected)


class ExecutionTests(unittest.TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ))
        for key in list(os.environ):
            if key.startswith("CHEF_") or key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
                del os.environ[key]
        os.environ.update(CHEF_STATE_DIR=str(tmp / "state"), CHEF_WATCHDOG_POLL_SECONDS="3600",
                          GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        self.root = tmp / "repo"
        self.root.mkdir()
        _git(self.root, "init", "-b", "main")
        (self.root / "source").write_bytes(b"abc")
        (self.root / ".gitignore").write_bytes(b"ignored/\n")
        _git(self.root, "add", ".")
        _git(self.root, "commit", "-m", "seed")
        cfg = self.cfg = ChefConfig.load(self.root)
        self.enterContext(patch.object(ChefConfig, "load", return_value=cfg))
        self.calls, self.phases = [], []
        self.store = ChefStore(cfg.state_root())
        self.events = EventLog(cfg.state_root())
        self.exec = SubprocessExecutor(cfg.state_root())
        gate = ApprovalGate(self.store, self.events, cfg, time.time)
        self.engine = ChefEngine(cfg, self.events, self.store, gate, self.exec)
        self.addCleanup(self.engine.close)

    def submit(self, tasks, programs, backups=()):
        """CLI는 항상 로컬 파이썬 자식으로 대체하고 엔진의 실제 상태를 관찰한다."""
        def local_spec(req, config):
            self.calls.append(req)
            self.phases.append(self.engine.state(req.job_id)["job"]["status"])
            return _local(programs[(req.task_id, req.agent)])

        self.enterContext(patch("chef.executor._spec", side_effect=local_spec))
        plan = dict(version=1, goal="검사", chef=dict(primary="codex", backups=list(backups)),
                    acceptance=["검사"], tasks=tasks)
        key = self.key = self.engine.create_job(dict(goal="검사"))["job_id"]
        aid = self.engine.attach_plan(key, plan)["approval_id"]
        self.engine.decide_approval(aid, "approve", "user", "pc")
        until = time.monotonic() + 30
        while time.monotonic() < until:
            state = self.engine.state(key)
            if state["job"]["status"] in ("done", "needs_human", "failed"):
                self.rows = self.events.since(job_id=key)
                self.types = [row["event_type"] for row in self.rows]
                return state["job"]
            time.sleep(0.02)
        self.fail(str(self.events.tail(4)))

    def test_quota_immediate_succession(self):
        tick = self.enterContext(patch.object(watchdog, "tick", wraps=watchdog.tick))
        job = self.submit([_task("draft", "page")], {
            ("draft", "codex"): "Path('page').write_bytes(b'one')\nsys.exit('usage limit reached')",
            ("draft", "claude"): "assert Path('page').read_bytes()==b'one'\nPath('page').write_bytes(b'two')",
        }, ["claude"])
        self.assertEqual(job["status"], "done", self.rows)
        self.assertTrue(any(call.args[1].quota_hit for call in tick.call_args_list))
        self.assertEqual([r.agent for r in self.calls], ["codex", "claude"])
        self.assertNotIn("task.retry", self.types)
        self.assertEqual(self.types.count("task.handed_off"), 1)
        handoff = json.loads(self.calls[1].prompt)["handoff"]
        self.assertEqual(handoff["reason"], "quota")
        self.assertEqual(handoff["changed_files"], ["page"])
        self.assertEqual(self.store.latest_attempt(self.key, "draft")["changed_files"], ["page"])
        self.assertEqual((self.calls[0].cwd / "page").read_bytes(), b"two")
        self.assertIs(job["unreviewed"], True)
        self.assertIs(self.rows[-1]["payload"]["unreviewed"], True)

    def test_quota_without_backup(self):
        job = self.submit([_task("draft", "page")], {
            ("draft", "codex"): "Path('page').write_bytes(b'a')\nprint('HTTP 429')\nsys.exit(1)"
        })
        self.assertEqual(job["status"], "needs_human", self.rows)
        self.assertEqual(len(self.calls), 1)
        self.assertNotIn("task.retry", self.types)
        self.assertNotIn("task.handed_off", self.types)
        row = self.store.latest_attempt(self.key, "draft")
        self.assertEqual((row["status"], row["changed_files"]), ("quota", ["page"]))

    def test_acp_quota_and_cancellation(self):
        spec = {"cmd": ["dummy"], "protocol": local_council.ACP_STDIO}
        with patch("chef.executor._spec", return_value=spec), patch("local_council.run_cli") as run:
            for actual, expected in [("error", "quota"), ("canceled", "canceled"), ("timeout", "timeout")]:
                req = AttemptRequest("job_1", "draft", actual, "grok", "", "test", self.root, 3, write=True)
                run.return_value = dict(status=actual, output="", error="429 rate limit")
                result = self.exec.run(req, lambda _: None)
                self.assertEqual(result.status, expected)

    def test_one_tree_and_phase_gates(self):
        # 역순 명세, 명시 의존성 없음. 단계 자체가 후행 읽기를 보장해야 한다.
        job = self.submit([_task("check", phase="review"), _task("merge", "book", phase="assemble"),
                           _task("draft", "page")], {
            ("draft", "codex"): "Path('page').write_bytes(b'a')",
            ("merge", "codex"): "Path('book').write_bytes(Path('page').read_bytes()+b'b')",
            ("check", "codex"): "assert Path('book').read_bytes()==b'ab'",
        })
        self.assertEqual(job["status"], "done", self.rows)
        self.assertEqual(self.phases, ["running", "assembling", "reviewing"])
        self.assertEqual([r.task_id for r in self.calls], ["draft", "merge", "check"])
        tree, = {r.cwd for r in self.calls}
        self.assertEqual(_git(tree, "branch", "--show-current"), "chef/" + self.key)
        self.assertEqual(_git(self.root, "status", "--porcelain"), "")
        self.assertIs(job["unreviewed"], False)
        self.assertIs(self.rows[-1]["payload"]["unreviewed"], False)
        for key, paths in [("draft", ["page"]), ("merge", ["book"]), ("check", [])]:
            self.assertEqual(self.store.latest_attempt(self.key, key)["changed_files"], paths)

    def test_predecessor_does_not_satisfy_empty_output(self):
        job = self.submit([_task("first", "page"), _task("second", "book", depends_on=["first"])], {
            ("first", "codex"): "Path('page').write_bytes(b'content')",
            ("second", "codex"): "assert Path('page').read_bytes()==b'content'",
        })
        self.assertEqual((job["status"], job["reason"]), ("needs_human", "outputs_missing"))
        self.assertEqual(self.store.latest_attempt(self.key, "second")["changed_files"], [])
        self.assertNotIn("job.done", self.types)

    def test_scope_violation_preserves_files_even_on_error(self):
        job = self.submit([_task("first", "page"), _task("second", "book", depends_on=["first"])], {
            ("first", "codex"): "Path('page').write_bytes(b'one')",
            ("second", "codex"): "Path('page').write_bytes(b'two')\nPath('book').write_bytes(b'b')\nsys.exit(1)",
        })
        self.assertEqual((job["status"], job["reason"]), ("needs_human", "write_scope_violation"))
        self.assertEqual(job["violations"], ["page"])
        self.assertEqual(self.types[-2:], ["task.failed", "job.needs_human"])
        for event in self.rows[-2:]:
            self.assertEqual(event["payload"]["violations"], ["page"])
        self.assertEqual((self.calls[0].cwd / "page").read_bytes(), b"two")
        self.assertEqual((self.calls[0].cwd / "book").read_bytes(), b"b")

    def test_successful_scope_violation_is_held(self):
        job = self.submit([_task("draft", "page")], {
            ("draft", "codex"): "Path('outside').write_bytes(b'kept')"
        })
        self.assertEqual((job["status"], job["reason"]), ("needs_human", "write_scope_violation"))
        self.assertEqual(job["violations"], ["outside"])
        self.assertEqual(self.types[-2:], ["task.failed", "job.needs_human"])
        self.assertEqual((self.calls[0].cwd / "outside").read_bytes(), b"kept")
        self.assertNotIn("task.done", self.types)

    def test_many_violations_prevent_quota_handoff(self):
        job = self.submit([_task("draft", "page")], {
            ("draft", "codex"): ("for i in range(80): Path('x'*60 + str(i)).write_bytes(b'a')\n"
                                 "sys.exit('quota exceeded')"),
        }, ["claude"])
        self.assertEqual((job["status"], job["reason"]), ("needs_human", "write_scope_violation"))
        self.assertEqual(len(job["violations"]), 80)
        self.assertEqual(len(self.calls), 1)
        self.assertNotIn("task.handed_off", self.types)
        self.assertEqual(self.types[-2:], ["task.failed", "job.needs_human"])
        for row in self.rows[-2:]:
            self.assertEqual(row["payload"]["violation_count"], 80)
            self.assertLessEqual(len(json.dumps(row["payload"]).encode()), 4096)

    def test_snapshot_dirty_delete_ignored_and_commit(self):
        root = self.root
        (root / "source").write_bytes(b"def")
        (root / "삭제").write_bytes(b"x")
        (root / "untouched").write_bytes(b"y")
        state = root / "local-state"
        state.mkdir()
        before = worktree.snapshot(root, exclude=state)
        (state / "events").write_bytes(b"hidden")
        (root / "source").write_bytes(b"ghi")
        (root / "삭제").unlink()
        (root / "ignored").mkdir()
        (root / "ignored" / "file").write_bytes(b"ignored")
        (root / "added").write_bytes(b"new")
        _git(root, "add", "added")
        _git(root, "commit", "-m", "added")
        self.assertEqual(worktree.changed_since(root, before, exclude=state),
                         ["added", "ignored/file", "source", "삭제"])

    def test_standalone_failure_captures_dirty_rewrite(self):
        (self.root / "source").write_bytes(b"def")
        req = AttemptRequest("job_1", "draft", "att_1", "dummy", "", "test", self.root, 5, write=True)
        with patch("chef.executor._spec", return_value=_local("Path('source').write_bytes(b'ghi')\nsys.exit(1)")):
            result = self.exec.run(req, lambda _: None)
        self.assertEqual((result.status, result.changed_files), ("failed", ["source"]))


if __name__ == "__main__":
    unittest.main()
