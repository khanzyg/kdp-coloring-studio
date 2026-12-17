"""셰프의 CLI 거절 판정과 숫자 단독 오탐을 검사한다."""

import io
import json
import unittest
from unittest.mock import patch

import local_council
from chef.executor import AttemptRequest, AttemptResult, SubprocessExecutor, _finish


class QuotaTests(unittest.TestCase):
    def test_limit_diagnostics_have_same_result_for_either_exit_code(self):
        for code in (0, 1):
            for message in (
                "You've hit your limit", "Session limit", "Usage limit", "Weekly limit",
                "Limit reached", "RESOURCE_EXHAUSTED", "You exhausted your capacity",
                "Quota exceeded", "Too many requests", "Rate limit", "Insufficient credit",
                "한도", "사용량", "세션 한도에 도달했습니다", "사용량이 초과되었습니다",
                "이번 주 사용량을 모두 소진했습니다", "한도초과입니다", "사용량초과",
            ):
                for stderr in (False, True):
                    with self.subTest(code=code, message=message, stderr=stderr):
                        output, error = ("", message) if stderr else (message, "")
                        result = AttemptResult("failed")
                        _finish(result, "codex", {"cmd": []}, code, output, error)
                        self.assertEqual((result.status, result.error), ("quota", message))

    def test_numbers_and_usage_progress_are_not_refusals(self):
        for message in ("429", "HTTP 429", "expected 429 got 3", "402",
                        "usage limit: 72%", "usage limit 72%", "사용량: 72%",
                        "quota 및 한도 검사 완료"):
            for code in (0, 1, 402, 429):
                with self.subTest(code=code, message=message):
                    result = AttemptResult("failed")
                    _finish(result, "codex", {"cmd": []}, code, message, "")
                    self.assertEqual(result.status, "failed" if code else "done")

    def test_matching_line_supplies_error_evidence(self):
        result = AttemptResult("failed")
        _finish(result, "codex", {"cmd": []}, 1, "expected 429 got 3\n429 Too many requests", "")
        self.assertEqual((result.status, result.error), ("quota", "429 Too many requests"))

    def test_codex_structured_error_and_command_output(self):
        spec = {"cmd": ["--json"]}
        cases = (
            ({"type": "turn.failed", "error": {"message": "You've hit your limit"}}, "quota"),
            ({"type": "error", "error": {"code": "RESOURCE_EXHAUSTED"}}, "quota"),
            ({"type": "error", "error": {"code": 429, "message": "expected 429 got 3"}}, "failed"),
            ({"type": "item.completed", "item": {
                "type": "command_execution", "aggregated_output": "rate limit",
            }}, "failed"),
        )
        for event, expected in cases:
            for code in (0, 1):
                with self.subTest(event=event, code=code):
                    result = AttemptResult("failed")
                    _finish(result, "codex", spec, code, json.dumps(event), "")
                    self.assertEqual(result.status, expected)

    def test_gemini_structured_quota_requires_a_diagnostic(self):
        spec = {"output_format": local_council.STREAM_JSON}
        for error, expected in (({"code": 429}, "failed"),
                                ({"code": 429, "status": "RESOURCE_EXHAUSTED"}, "quota")):
            with self.subTest(error=error):
                raw = json.dumps({"event": "result", "result": {"status": "ERROR", "error": error}})
                result = AttemptResult("failed")
                _finish(result, "gemini", spec, 0, raw, "")
                self.assertEqual(result.status, expected)

    def test_acp_uses_same_diagnostics_and_preserves_interruption(self):
        request = AttemptRequest("job", "task", "attempt", "grok", "", "test", ".", 1)
        cases = (
            ("ok", "You've hit your limit", "quota"),
            ("error", "You've hit your limit", "quota"),
            ("error", "expected 429 got 3", "failed"),
            ("ok", "expected 429 got 3", "done"),
            ("timeout", "Rate limit", "timeout"),
            ("canceled", "Rate limit", "canceled"),
            ("ok", None, "done"),
        )
        for status, error, expected in cases:
            with self.subTest(status=status, error=error):
                with patch("chef.executor.council.run_cli", return_value={
                    "status": status, "output": "", "error": error, "returncode": 429,
                }):
                    result = AttemptResult("failed")
                    SubprocessExecutor._acp(request, {}, result, io.BytesIO(), lambda _: None)
                self.assertEqual(result.status, expected)
