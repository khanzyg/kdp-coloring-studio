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
from chef import ChefError, watchdog, worktree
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
        for message in (
            "You've hit your limit", "Rate limit exceeded", "insufficient_quota",
            "insufficient credits", "HTTP 429 Too Many Requests", "402 Payment Required",
            "사용 한도 초과",
        ):
            with self.subTest(message=message):
                result = AttemptResult("failed")
                _finish(result, "test", {}, 1, "", message)
                self.assertEqual((result.status, result.error), ("quota", message))
        for code, stdout, stderr, expected in [
            (0, "rate limit 처리를 추가했습니다", "Rate limit exceeded", "done"),
            (0, "Quota exceeded", "", "done"),
            (0, "quota 및 한도 검사 완료", "usage limit: 72%", "done"),
            (1, "Quota exceeded", "", "failed"),
            (1, "HTTP 429", "", "failed"),
            (1, "", "HTTP 402", "failed"),
            (402, "", "", "failed"),
            (429, "", "", "failed"),
            (1, "", "connection failed at line 1429", "failed"),
            (1, "", "limit", "failed"),
            (1, "", "한도", "failed"),
            (1, "", "카드 한도 초과", "failed"),
            (1, "", "rate limit 처리", "failed"),
        ]:
            with self.subTest(code=code, stdout=stdout, stderr=stderr):
                result = AttemptResult("failed")
                _finish(result, "test", {}, code, stdout, stderr)
                self.assertEqual((result.status, result.output), (expected, stdout))

    def test_stream_errors_only(self):
        cases = [
            ("codex", {"cmd": ["--json"]},
             {"type": "turn.failed", "error": {"message": "quota"}}, "failed"),
            ("codex", {"cmd": ["--json"]},
             {"type": "error", "error": {"code": "RESOURCE_EXHAUSTED"}}, "quota"),
            ("gemini", {"output_format": local_council.STREAM_JSON},
             {"event": "result", "result": {"status": "ERROR", "error": {"code": 429}}}, "failed"),
            ("claude", {"cmd": ["stream-json"]},
             {"type": "result", "is_error": True, "result": "rate limit exceeded"}, "quota"),
            ("gemini", {"output_format": local_council.STREAM_JSON},
             {"event": "result", "result": {"status": "ERROR", "error": "insufficient credit"}}, "quota"),
            ("codex", {"cmd": ["--json"]},
             {"type": "item.completed", "item": {
                 "type": "command_execution", "aggregated_output": "RESOURCE_EXHAUSTED",
             }}, "failed"),
        ]
        for agent, spec, event, expected in cases:
            with self.subTest(agent=agent, event=event):
                result = AttemptResult("failed")
                _finish(result, agent, spec, 0, json.dumps(event), "")
                self.assertEqual(result.status, expected)
                if event.get("error") == {"code": "RESOURCE_EXHAUSTED"}:
                    self.assertEqual(result.error, "RESOURCE_EXHAUSTED")

    def test_stream_final_answer_overrides_earlier_error(self):
        events = [
            {"type": "error", "error": {"code": "RESOURCE_EXHAUSTED"}},
            {"type": "item.completed", "item": {"type": "agent_message", "text": "Quota exceeded 처리 완료"}},
            {"type": "turn.completed"},
        ]
        result = AttemptResult("failed")
        _finish(result, "codex", {"cmd": ["--json"]}, 0, "\n".join(map(json.dumps, events)), "")
        self.assertEqual((result.status, result.output, result.error),
                         ("done", "Quota exceeded 처리 완료", ""))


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
        _git(self.root, "config", "--local", "user.name", "Test")
        _git(self.root, "config", "--local", "user.email", "test@example.invalid")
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
            ("draft", "codex"): "Path('page').write_bytes(b'one')\nsys.exit(\"You've hit your limit\")",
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
            ("draft", "codex"): "Path('page').write_bytes(b'a')\nsys.exit('HTTP 429 too many requests')"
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
                run.return_value = dict(status=actual, output="", error="429 Too Many Requests")
                result = self.exec.run(req, lambda _: None)
                self.assertEqual(result.status, expected)

    def test_one_tree_and_phase_gates(self):
        # 역순 명세, 명시 의존성 없음. 단계 자체가 후행 읽기를 보장해야 한다.
        job = self.submit([_task("check", "review.json", phase="review"), _task("merge", "book", phase="assemble"),
                           _task("draft", "page")], {
            ("draft", "codex"): "Path('page').write_bytes(b'a')",
            ("merge", "codex"): "Path('book').write_bytes(Path('page').read_bytes()+b'b')",
            ("check", "codex"): ("assert Path('book').read_bytes()==b'ab'\n"
                                 """Path('review.json').write_text('{"verdict":"pass"}', encoding='utf-8')"""),
        })
        self.assertEqual(job["status"], "done", self.rows)
        self.assertEqual(self.phases, ["running", "assembling", "reviewing"])
        self.assertEqual([r.task_id for r in self.calls], ["draft", "merge", "check"])
        tree, = {r.cwd for r in self.calls}
        self.assertEqual(_git(tree, "branch", "--show-current"), "chef/" + self.key)
        self.assertEqual(_git(self.root, "status", "--porcelain"), "")
        self.assertIs(job["unreviewed"], False)
        self.assertIs(self.rows[-1]["payload"]["unreviewed"], False)
        self.assertNotIn("job.unverified", self.types)
        for key, paths in [("draft", ["page"]), ("merge", ["book"]), ("check", ["review.json"])]:
            self.assertEqual(self.store.latest_attempt(self.key, key)["changed_files"], paths)

    def test_review_rejected_preserves_bounded_reason(self):
        body = json.dumps({"verdict": "fail", "reason": "검수 거부 token=private " + "수정" * 150},
                          ensure_ascii=False)
        job = self.submit([_task("check", "review.json", phase="review")], {
            ("check", "codex"): f"Path('review.json').write_text({body!r}, encoding='utf-8')",
        })
        self.assertEqual((job["status"], job["reason"]), ("needs_human", "review_rejected"))
        self.assertEqual(self.types[-1], "job.needs_human")
        verdict = self.rows[-1]["payload"]["verdict"]
        self.assertIn("검수 거부", verdict)
        self.assertLessEqual(len(verdict), 200)
        self.assertNotIn("private", str(self.rows))
        self.assertNotIn("job.done", self.types)
        self.assertFalse(job.get("committed_sha"))
        with self.assertRaises(ChefError):
            self.engine.resume(self.key)

    def test_review_rejected_by_json_line_in_stdout_only(self):
        job = self.submit([_task("check", "review.txt", phase="review")], {
            ("check", "codex"): (
                "Path('review.txt').write_text('점검 기록', encoding='utf-8')\n"
                "print('검토 결과')\n"
                """print('{"verdict":"fail","reason":"필수 항목 누락"}')"""
            ),
        })
        self.assertEqual((job["status"], job["reason"]), ("needs_human", "review_rejected"))
        self.assertIn("필수 항목 누락", self.rows[-1]["payload"]["verdict"])
        self.assertNotIn("job.done", self.types)

    def test_review_without_verdict_stays_unverified(self):
        job = self.submit([_task("check", "review.txt", phase="review")], {
            ("check", "codex"): "Path('review.txt').write_text('검토 완료', encoding='utf-8')",
        })
        self.assertEqual(job["status"], "done", self.rows)
        self.assertIs(job["unreviewed"], True)
        self.assertIs(self.rows[-1]["payload"]["unreviewed"], True)
        self.assertEqual(self.types.count("job.unverified"), 1)
        self.assertLess(self.types.index("job.unverified"), self.types.index("job.done"))

    def test_assembly_missing_stops_before_review(self):
        job = self.submit([_task("draft", "page"), _task("merge", "book", phase="assemble"),
                           _task("check", "review.json", phase="review")], {
            ("draft", "codex"): "Path('page').write_bytes(b'draft')",
            ("merge", "codex"): "assert Path('page').is_file()",
        })
        self.assertEqual((job["status"], job["reason"]), ("needs_human", "assembly_missing"))
        self.assertEqual([r.task_id for r in self.calls], ["draft", "merge"])
        self.assertNotIn("job.done", self.types)
        self.assertFalse(job.get("committed_sha"))
        with self.assertRaises(ChefError):
            self.engine.resume(self.key)

    def test_all_declared_outputs_must_exist_in_every_phase(self):
        for phase, reason in (("work", "outputs_missing"), ("assemble", "assembly_missing"),
                              ("review", "outputs_missing")):
            with self.subTest(phase=phase):
                spec = _task("partial", "out", phase=phase)
                spec["outputs"] = ["out/first", "out/second"]
                job = self.submit([spec], {
                    ("partial", "codex"): "Path('out').mkdir()\nPath('out/first').write_bytes(b'one')",
                })
                self.assertEqual((job["status"], job["reason"]), ("needs_human", reason), self.rows)
                self.assertNotIn("job.done", self.types)
                self.assertFalse(job.get("committed_sha"))

    def test_existing_unchanged_output_is_not_new_work(self):
        for phase, reason in (("work", "outputs_missing"), ("assemble", "assembly_missing"),
                              ("review", "outputs_missing")):
            with self.subTest(phase=phase):
                job = self.submit([_task("draft", "source", phase=phase)], {
                    ("draft", "codex"): "assert Path('source').read_bytes() == b'abc'",
                })
                self.assertEqual((job["status"], job["reason"]), ("needs_human", reason))
                self.assertNotIn("job.done", self.types)
                with self.assertRaises(ChefError):
                    self.engine.resume(self.key)

    def test_work_only_never_commits_the_original_repository(self):
        original = _git(self.root, "rev-parse", "HEAD")
        self.cfg._data["worktree_isolation"] = False
        job = self.submit([_task("draft", "page")], {
            ("draft", "codex"): "Path('page').write_bytes(b'draft')",
        })
        self.assertEqual(self.calls[0].cwd, self.root)
        self.assertEqual((job["status"], job["reason"]), ("needs_human", "commit_failed"))
        self.assertNotIn("job.done", self.types)
        self.assertEqual(_git(self.root, "rev-parse", "HEAD"), original)
        self.assertEqual(_git(self.root, "status", "--porcelain"), "?? page")

    def test_work_only_commits_the_isolated_result(self):
        original = _git(self.root, "rev-parse", "HEAD")
        job = self.submit([_task("draft", "page")], {
            ("draft", "codex"): "Path('page').write_bytes(b'draft')",
        })
        self.assertEqual(job["status"], "done", self.rows)
        tree = self.calls[0].cwd
        sha = job["committed_sha"]
        self.assertEqual(self.store.load_job(self.key)["committed_sha"], sha)
        self.assertEqual(_git(tree, "rev-parse", "HEAD"), sha)
        self.assertEqual(_git(tree, "cat-file", "-t", sha), "commit")
        self.assertEqual(_git(tree, "log", "-1", "--format=%s"), f"chef({self.key}): 결과")
        self.assertEqual(_git(tree, "show", sha + ":page"), "draft")
        self.assertEqual(_git(tree, "status", "--porcelain"), "")
        self.assertEqual(_git(self.root, "rev-parse", "HEAD"), original)
        self.assertFalse((self.root / "page").exists())

    def test_work_only_accepts_executor_commit(self):
        original = _git(self.root, "rev-parse", "HEAD")
        for output in ("page", "other"):
            with self.subTest(output=output):
                task = _task("draft", "page")
                task["write_scope"] = ["page", "other"]
                job = self.submit([task], {
                    ("draft", "codex"): (
                        "import subprocess\n"
                        f"Path({output!r}).write_bytes(b'draft')\n"
                        f"subprocess.run(['git', 'add', {output!r}], check=True)\n"
                        "subprocess.run(['git', 'commit', '-m', 'worker result'], check=True)"
                    ),
                })
                self.assertEqual(job["status"], "done", self.rows)
                tree = self.calls[-1].cwd
                sha = _git(tree, "rev-parse", "HEAD")
                self.assertEqual(job["committed_sha"], sha)
                self.assertEqual(self.store.load_job(self.key)["committed_sha"], sha)
                self.assertEqual(_git(tree, "log", "-1", "--format=%s"), "worker result")
                self.assertEqual(_git(tree, "status", "--porcelain"), "")
                self.assertEqual((tree / "page").is_file(), output == "page")
                self.assertEqual(_git(self.root, "rev-parse", "HEAD"), original)

    def test_predecessor_commit_does_not_satisfy_a_later_attempt(self):
        job = self.submit([_task("draft", "page"), _task("next", "other", depends_on=["draft"])], {
            ("draft", "codex"): (
                "import subprocess\n"
                "Path('page').write_bytes(b'draft')\n"
                "subprocess.run(['git', 'add', 'page'], check=True)\n"
                "subprocess.run(['git', 'commit', '-m', 'worker result'], check=True)"
            ),
            ("next", "codex"): "assert Path('page').exists()",
        })
        self.assertEqual((job["status"], job["reason"]), ("needs_human", "outputs_missing"))
        self.assertEqual(self.store.latest_attempt(self.key, "draft")["status"], "done")
        self.assertEqual(self.store.latest_attempt(self.key, "next")["status"], "failed")

    def test_resume_finalizes_completed_attempt_without_rerunning(self):
        for legacy in (False, True):
            with self.subTest(legacy=legacy):
                output = "page" if legacy else "other"
                task = _task("draft", "page")
                task["write_scope"] = ["page", "other"]
                with patch.object(self.engine, "_commit_outputs", return_value="outputs_missing"):
                    job = self.submit([task], {
                        ("draft", "codex"): (
                            "import subprocess\n"
                            f"Path({output!r}).write_bytes(b'draft')\n"
                            f"subprocess.run(['git', 'add', {output!r}], check=True)\n"
                            "subprocess.run(['git', 'commit', '-m', 'worker result'], check=True)"
                        ),
                    })
                key = self.key
                call = self.calls[-1]
                self.assertEqual((job["status"], job["reason"]), ("needs_human", "outputs_missing"))
                self.assertEqual(self.store.load_job(key)["tasks"]["draft"]["status"], "done")
                if legacy:
                    # 재개 시 저장 형식이 이전 버전인 경우를 임시 상태 파일로 시험한다.
                    attempt = self.store.latest_attempt(key, "draft")
                    del attempt["start_head"], attempt["result_head"]
                    record = self.store.jobs / key / "attempts" / "draft" / (call.attempt_id + ".json")
                    record.write_text(json.dumps(attempt), encoding="utf-8")
                calls_before = len(self.calls)
                self.engine.resume(key)
                state = self.engine.state(key)["job"]
                self.assertEqual((state["status"], state.get("reason")), ("done", ""))
                self.assertEqual(state["committed_sha"], _git(call.cwd, "rev-parse", "HEAD"))
                self.assertEqual(len(self.calls), calls_before)

    def test_commit_failure_preserves_result_for_recovery(self):
        # 커밋 명령만 실패시키고 준비·스테이징·복구 검사는 실제 Git으로 수행한다.
        original = _git(self.root, "rev-parse", "HEAD")
        git = worktree._git
        rejected = []

        def fail_commit(tree, *args, **options):
            if args[0] == "commit":
                rejected.append(tree)
                raise ChefError("worktree_failed", "커밋 거부 시험")
            return git(tree, *args, **options)

        with patch.object(worktree, "_git", side_effect=fail_commit):
            job = self.submit([_task("draft", "page")], {
                ("draft", "codex"): "Path('page').write_bytes(b'draft')",
            })
        self.assertEqual(rejected, [self.calls[0].cwd])
        self.assertEqual((job["status"], job["reason"]), ("needs_human", "commit_failed"))
        self.assertNotIn("job.done", self.types)
        self.assertFalse(job.get("committed_sha"))
        self.assertEqual(_git(self.calls[0].cwd, "rev-parse", "HEAD"), original)
        self.assertEqual((self.calls[0].cwd / "page").read_bytes(), b"draft")
        with self.assertRaises(ChefError):
            self.engine.resume(self.key)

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

    def test_stop_mid_run_records_violation_and_blocks_resume(self):
        """실행 중 중단해도 이미 생긴 범위 밖 변경을 남겨, 재개로 위반을 우회하지 못한다."""
        def local_spec(req, config):
            self.calls.append(req)
            return _local("Path('outside').write_bytes(b'x')\nimport time\ntime.sleep(20)")

        self.enterContext(patch("chef.executor._spec", side_effect=local_spec))
        plan = dict(version=1, goal="검사", chef=dict(primary="codex", backups=[]),
                    acceptance=["검사"], tasks=[_task("draft", "page")])
        key = self.engine.create_job(dict(goal="검사"))["job_id"]
        aid = self.engine.attach_plan(key, plan)["approval_id"]
        self.engine.decide_approval(aid, "approve", "user", "pc")
        until = time.monotonic() + 20
        while time.monotonic() < until:
            if self.calls and (Path(self.calls[0].cwd) / "outside").exists():
                break
            time.sleep(0.02)
        self.assertTrue(self.calls and (Path(self.calls[0].cwd) / "outside").exists(),
                        "범위 밖 파일이 생기지 않았습니다")
        self.engine.stop(key, "사용자가 중단함")
        job = self.engine.state(key)["job"]
        self.assertEqual(job["status"], "stopped")
        self.assertEqual(job["violations"], ["outside"])
        with self.assertRaises(ChefError) as caught:
            self.engine.resume(key, human=True)
        self.assertEqual(caught.exception.code, "bad_state")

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
