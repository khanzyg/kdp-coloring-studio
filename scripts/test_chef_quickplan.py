"""전략 제안 모듈 quickplan의 요청 구성, 파싱, 오류 처리를 가짜 실행기로 검증한다."""

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from chef import ChefError, quickplan
from chef.config import ChefConfig
from chef.executor import AttemptRequest, AttemptResult


class _StubExecutor:
    """실제 CLI를 호출하지 않고 요청과 상태 경로를 기록하며 지정 결과를 반환한다."""

    def __init__(self, result: AttemptResult):
        self.result = result
        self.state_roots: list[Path] = []
        self.requests: list[AttemptRequest] = []

    def factory(self, state_root):
        self.state_roots.append(Path(state_root))
        return self

    def run(self, request: AttemptRequest, on_activity) -> AttemptResult:
        self.requests.append(request)
        on_activity("stdout")
        return self.result


class QuickplanTests(unittest.TestCase):
    """quickplan.propose의 정상·열화·오류·에이전트 선택 경로를 검증한다."""

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.state = self.root / "state"

    def _cfg(self, *, default_agent_order=None, agents=None):
        data = {
            "state_dir": str(self.state),
            "default_agent_order": (
                ["codex", "claude", "gemini", "grok"]
                if default_agent_order is None
                else default_agent_order
            ),
            "agents": {} if agents is None else agents,
        }
        return ChefConfig(self.root, data)

    def test_valid_json_coercion_and_request_fields(self):
        payload = {
            "method": "단위 테스트 먼저 작성",
            "reason": "회귀를 빠르게 막는다.",
            "alternative": None,
            "risk": ["경로 오타"],
            "cost": 0,
            "time": 15,
            "agent": "claude",
            "skill": "",
            "prompt": "quickplan 모듈과 단위 테스트를 작성하라.",
        }
        stub = _StubExecutor(AttemptResult("done", output=json.dumps(payload, ensure_ascii=False)))
        cfg = self._cfg(agents={"codex": {"model": "gpt-6.3-astra"}})

        with patch.object(quickplan, "SubprocessExecutor", side_effect=stub.factory):
            out = quickplan.propose(cfg, "전략 모듈 만들어줘", agent="codex", timeout_s=42.5)

        self.assertEqual(len(stub.requests), 1)
        req = stub.requests[0]
        self.assertEqual(stub.state_roots, [cfg.state_root()])
        self.assertEqual(req.job_id, "quickplan")
        self.assertEqual(req.task_id, "proposal")
        self.assertTrue(req.attempt_id)
        self.assertEqual(req.agent, "codex")
        self.assertEqual(req.model, "gpt-6.3-astra")
        self.assertEqual(req.cwd, cfg.repo_root)
        self.assertEqual(req.timeout_s, 42.5)
        self.assertIs(req.write, False)
        self.assertIn("전략 모듈 만들어줘", req.prompt)
        self.assertIn("아래 JSON 객체 하나만 출력. 설명·코드펜스 금지.", req.prompt)

        self.assertEqual(out["source"], "agent:codex")
        self.assertIsInstance(out["elapsed_s"], float)
        prop = out["proposal"]
        self.assertIs(prop["degraded"], False)
        self.assertEqual(prop["method"], "단위 테스트 먼저 작성")
        self.assertEqual(prop["alternative"], "")
        self.assertEqual(prop["risk"], "['경로 오타']")
        self.assertEqual(prop["cost"], "0")
        self.assertEqual(prop["time"], "15")
        self.assertEqual(prop["agent"], "claude")
        self.assertEqual(prop["prompt"], "quickplan 모듈과 단위 테스트를 작성하라.")

    def test_fenced_and_prose_wrapped_json_parses_cleanly(self):
        raw = (
            "다음은 제안 결과입니다.\n"
            "```json\n"
            '{"method":"단계 분리","reason":"범위 축소","alternative":"일괄 처리",'
            '"risk":"낮음","cost":"저렴","time":"10분","agent":"gemini",'
            '"skill":"lean-build","prompt":"변경 범위를 한 파일로 제한하라."}\n'
            "```\n"
            "필요하면 수정하세요."
        )
        stub = _StubExecutor(AttemptResult("done", output=raw))
        cfg = self._cfg()

        with patch.object(quickplan, "SubprocessExecutor", side_effect=stub.factory):
            out = quickplan.propose(cfg, "간단 정리", agent="gemini")

        self.assertIs(out["proposal"]["degraded"], False)
        self.assertEqual(out["proposal"]["method"], "단계 분리")
        self.assertEqual(out["proposal"]["agent"], "gemini")
        self.assertEqual(out["proposal"]["skill"], "lean-build")
        self.assertEqual(out["source"], "agent:gemini")

    def test_malformed_non_json_and_list_json_degrade_without_raising(self):
        long_text = "요청본문" * 40  # 160자 (> 120자)
        cases = [
            '{"method": "broken"',
            "그냥 일반 문장으로 답했습니다.",
            '["a", "b"]',
            '[{"method": "list-item"}]',
            "",
        ]
        cfg = self._cfg()
        for raw in cases:
            with self.subTest(raw=raw):
                stub = _StubExecutor(AttemptResult("done", output=raw))
                with patch.object(quickplan, "SubprocessExecutor", side_effect=stub.factory):
                    out = quickplan.propose(cfg, long_text, agent="claude")
                prop = out["proposal"]
                self.assertIs(prop["degraded"], True)
                self.assertEqual(prop["method"], long_text[:120])
                self.assertEqual(prop["reason"], "모델 응답을 해석하지 못했습니다.")
                self.assertEqual(prop["alternative"], "")
                self.assertEqual(prop["risk"], "")
                self.assertEqual(prop["cost"], "")
                self.assertEqual(prop["time"], "")
                self.assertEqual(prop["agent"], "claude")
                self.assertEqual(prop["skill"], "")
                self.assertEqual(prop["prompt"], long_text)

    def test_acp_only_agent_without_read_only_is_substituted(self):
        """읽기 전용 실행이 없는 ACP 대장은 다음 대장으로 대체하고 사유를 알린다."""
        import local_council
        cfg = self._cfg()
        patched = dict(local_council.CLI_PRESETS)
        patched["grok"] = {k: v for k, v in patched["grok"].items() if k != "read_only"}
        stub = _StubExecutor(AttemptResult("done", output='{"method":"요약","agent":"codex","prompt":"해라"}'))
        with patch.object(local_council, "CLI_PRESETS", patched):
            self.assertFalse(quickplan._read_only_capable("grok"))
            with patch.object(quickplan, "SubprocessExecutor", side_effect=stub.factory):
                out = quickplan.propose(cfg, "전략", agent="grok")
        self.assertEqual(stub.requests[0].agent, "codex")
        self.assertEqual(out["source"], "agent:codex")
        self.assertIn("grok", out["note"])
        self.assertTrue(quickplan._read_only_capable("codex"))

    def test_ticket_keeps_canceled_state_and_masks_secret(self):
        """취소가 먼저면 늦게 끝난 결과가 덮어쓰지 않고, 티켓 응답은 시크릿을 가린다."""
        cfg = self._cfg()
        release = threading.Event()

        def slow(cfg, text, agent=None, timeout_s=75.0, cancel_event=None):
            while not release.wait(0.02):
                if cancel_event is not None and cancel_event.is_set():
                    raise ChefError("canceled", "취소")
            return dict(proposal=dict(method="요약", agent="codex", prompt="해라"), elapsed_s=0.1,
                        source="agent:codex")

        with patch.object(quickplan, "_propose", side_effect=slow):
            ticket = quickplan.start(cfg, "전략")
            self.assertTrue(release.wait(0) or True)
            quickplan.cancel(ticket)
            release.set()
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline and quickplan.ticket_status(ticket)["state"] == "running":
                time.sleep(0.02)
            self.assertEqual(quickplan.ticket_status(ticket)["state"], "canceled")

        with patch.object(quickplan, "_propose", return_value=dict(
                proposal=dict(method="GITHUB_TOKEN=gho_secret", agent="codex", prompt="ok"),
                elapsed_s=0.1, source="agent:codex")):
            done = quickplan.start(cfg, "전략")
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline and quickplan.ticket_status(done)["state"] == "running":
                time.sleep(0.02)
            self.assertNotIn("gho_secret", json.dumps(quickplan.ticket_status(done), ensure_ascii=False))

    def test_grok_read_only_uses_plan_mode_without_auto_approve(self):
        """그록은 ACP 대신 읽기 전용(-p --permission-mode plan) 실행으로 돈다."""
        from chef import executor
        cfg = self._cfg()
        spec = executor._spec(AttemptRequest("job_test", "task", "att", "grok", "", "프롬프트",
                                             self.root, 5, write=False), cfg)
        self.assertEqual(spec.get("protocol"), "")
        self.assertIn("--permission-mode", spec["cmd"])
        self.assertEqual(spec["cmd"][spec["cmd"].index("--permission-mode") + 1], "plan")
        self.assertNotIn("--always-approve", spec["cmd"])
        self.assertTrue(spec.get("prompt_stdin"))
        write = executor._spec(AttemptRequest("job_test", "task", "att", "grok", "", "프롬프트",
                                              self.root, 5, write=True), cfg)
        self.assertEqual(write.get("protocol"), "acp_stdio")

    def test_process_limit_rejects_third_and_restores_both_slots(self):
        # 정상 종료와 시간 초과 뒤에도 두 자리를 모두 다시 쓸 수 있어야 한다.
        for round_no in range(2):
            entered = threading.Barrier(3, timeout=5)
            release = threading.Event()

            def run(request, on_activity):
                entered.wait()
                self.assertTrue(release.wait(timeout=5))
                if request.agent == "claude":
                    return AttemptResult("timeout")
                return AttemptResult("done", output="{}")

            with self.subTest(round_no=round_no), patch.object(quickplan, "SubprocessExecutor") as executor:
                executor.return_value.run.side_effect = run
                with ThreadPoolExecutor(max_workers=2) as pool:
                    first = pool.submit(quickplan.propose, self._cfg(), "첫째", "codex")
                    second = pool.submit(quickplan.propose, self._cfg(), "둘째", "claude")
                    try:
                        entered.wait()
                        with self.assertRaises(ChefError) as busy:
                            quickplan.propose(self._cfg(), "셋째", "gemini")
                        self.assertEqual(busy.exception.code, "busy")
                        self.assertEqual(executor.call_count, 2)
                    finally:
                        release.set()
                    self.assertEqual(first.result()["source"], "agent:codex")
                    with self.assertRaises(ChefError) as timed_out:
                        second.result()
                    self.assertEqual(timed_out.exception.code, "timeout")

    def test_executor_error_statuses_raise_chef_error(self):
        cfg = self._cfg()
        cases = [
            ("timeout", "timeout"),
            ("quota", "quota"),
            ("failed", "agent_failed"),
            ("canceled", "canceled"),
        ]
        for status, expected_code in cases:
            with self.subTest(status=status):
                stub = _StubExecutor(AttemptResult(status))
                with patch.object(quickplan, "SubprocessExecutor", side_effect=stub.factory):
                    with self.assertRaises(ChefError) as ctx:
                        quickplan.propose(cfg, "작업", agent="codex")
                self.assertEqual(ctx.exception.code, expected_code)

    def test_agent_validation_default_order_and_response_correction(self):
        # 1) 응답의 agent가 4대장 밖이면 요청 agent로 보정
        bad_reply = json.dumps({"method": "실행", "agent": "unknown-ai", "prompt": "바로 실행하라."})
        stub = _StubExecutor(AttemptResult("done", output=bad_reply))
        cfg = self._cfg(default_agent_order=["claude", "codex"])
        with patch.object(quickplan, "SubprocessExecutor", side_effect=stub.factory):
            out = quickplan.propose(cfg, "작업")
        self.assertEqual(stub.requests[0].agent, "claude")
        self.assertEqual(out["source"], "agent:claude")
        self.assertEqual(out["proposal"]["agent"], "claude")
        self.assertIs(out["proposal"]["degraded"], False)

        # 2) default_agent_order 비어 있으면 "codex" 사용
        stub_empty = _StubExecutor(AttemptResult("done", output='{"method":"ok","agent":"grok","prompt":"go"}'))
        cfg_empty = self._cfg(default_agent_order=[])
        with patch.object(quickplan, "SubprocessExecutor", side_effect=stub_empty.factory):
            out_empty = quickplan.propose(cfg_empty, "작업")
        self.assertEqual(stub_empty.requests[0].agent, "codex")
        self.assertEqual(out_empty["source"], "agent:codex")

        # 3) 잘못된 요청 agent -> ChefError("bad_agent") (실행기 호출 안 됨)
        for bad_agent in ("unknown", "", 123, ["codex"]):
            with self.subTest(bad_agent=bad_agent):
                with patch.object(quickplan, "SubprocessExecutor") as mocked_exec:
                    with self.assertRaises(ChefError) as ctx:
                        quickplan.propose(cfg, "작업", agent=bad_agent)
                self.assertEqual(ctx.exception.code, "bad_agent")
                mocked_exec.assert_not_called()


if __name__ == "__main__":
    unittest.main()
