"""셰프의 CLI 거절 판정과 숫자 단독 오탐을 검사한다."""

import io
import json
import unittest
from unittest.mock import patch

import local_council
from chef.executor import AttemptRequest, AttemptResult, SubprocessExecutor, _finish


class QuotaTests(unittest.TestCase):
    def test_limit_diagnostics_require_failure_and_error_source(self):
        for message in (
            "You've hit your limit", "Session limit reached", "Usage limit exceeded", "Weekly limit reached",
            "RESOURCE_EXHAUSTED", "You exhausted your capacity", "Quota exceeded",
            "Too many requests", "429 rate limit", "Rate limit exceeded", "Insufficient credit",
            "세션 한도에 도달했습니다", "사용량이 초과되었습니다", "이번 주 사용량을 모두 소진했습니다",
            "한도초과입니다", "사용한도초과입니다", "사용량초과",
        ):
            for code, output, error, expected in (
                (1, "", message, "quota"),
                (1, message, "", "failed"),
                (0, message, "", "done"),
                (0, "작업 완료", message, "done"),
            ):
                with self.subTest(code=code, output=output, error=error):
                    result = AttemptResult("failed")
                    _finish(result, "codex", {"cmd": []}, code, output, error)
                    self.assertEqual((result.status, result.output), (expected, output))
                    if expected == "quota":
                        self.assertEqual(result.error, message)

    def test_numbers_and_usage_progress_are_not_refusals(self):
        for message in ("429", "HTTP 429", "expected 429 got 3", "402", "Session limit",
                        "Usage limit", "Weekly limit", "Limit reached", "Rate limit",
                        "usage limit: 72%", "usage limit 72%", "사용량: 72%", "한도", "사용량",
                        "quota 및 한도 검사 완료", "카드 한도 초과"):
            for code in (1, 402, 429):
                with self.subTest(code=code, message=message):
                    result = AttemptResult("failed")
                    _finish(result, "codex", {"cmd": []}, code, "", message)
                    self.assertEqual(result.status, "failed")

    def test_matching_line_supplies_error_evidence(self):
        result = AttemptResult("failed")
        _finish(result, "codex", {"cmd": []}, 1, "", "expected 429 got 3\n429 Too many requests")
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

    def test_gemini_final_success_replaces_earlier_quota_result(self):
        spec = {"output_format": local_council.STREAM_JSON}
        events = [
            {"event": "result", "result": {"status": "ERROR", "error": "Quota exceeded"}},
            {"event": "result", "result": {"status": "SUCCESS", "response": "작업 완료"}},
        ]
        result = AttemptResult("failed")
        _finish(result, "gemini", spec, 0, "\n".join(map(json.dumps, events)), "")
        self.assertEqual((result.status, result.output, result.error), ("done", "작업 완료", ""))

    def test_missing_gemini_final_does_not_make_stderr_a_quota_error(self):
        result = AttemptResult("failed")
        spec = {"output_format": local_council.STREAM_JSON}
        _finish(result, "gemini", spec, 0, "", "RESOURCE_EXHAUSTED")
        self.assertEqual((result.status, result.error), ("failed", "정상적인 최종 결과가 없습니다."))

    def test_acp_uses_same_diagnostics_and_preserves_interruption(self):
        request = AttemptRequest("job", "task", "attempt", "grok", "", "test", ".", 1)
        cases = (
            ("ok", "", "You've hit your limit", "quota"),
            ("ok", "작업 완료", "You've hit your limit", "done"),
            ("ok", "You've hit your limit", None, "done"),
            ("error", "", "You've hit your limit", "quota"),
            ("error", "You've hit your limit", "connection refused", "failed"),
            ("error", "", "expected 429 got 3", "failed"),
            ("ok", "", "expected 429 got 3", "done"),
            ("timeout", "", "Rate limit exceeded", "timeout"),
            ("canceled", "", "Rate limit exceeded", "canceled"),
            ("ok", "", None, "done"),
        )
        for status, output, error, expected in cases:
            with self.subTest(status=status, output=output, error=error):
                with patch("chef.executor.council.run_cli", return_value={
                    "status": status, "output": output, "error": error, "returncode": 429,
                }):
                    result = AttemptResult("failed")
                    SubprocessExecutor._acp(request, {}, result, io.BytesIO(), lambda _: None)
                    self.assertEqual((result.status, result.output), (expected, output))
