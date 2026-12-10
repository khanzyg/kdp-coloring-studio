"""desk_proxy_worker.py 단위 테스트 — 시트·코덱스 없이 대리 초안 규칙만 검사한다.

    python3 -m unittest scripts.test_desk_proxy_worker -v
"""
from __future__ import annotations

import argparse
import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import desk_proxy_worker as w  # noqa: E402


def make_opts(**over) -> argparse.Namespace:
    base = dict(
        relay_url="", relay_key="", interval=10, timeout=40, max_tasks=3,
        once=True, dry_run=False, no_guard=False,
        prompt_file=str(w.PROMPT_FILE), log_file="", quiet=True,
    )
    base.update(over)
    return argparse.Namespace(**base)


def task(row=2, text="오늘 뭐 하지?", **over):
    base = {
        "row": row, "id": "T%d" % row, "created_at": "2026-12-05 12:00:00",
        "room_id": "room-1", "room_name": "뭉치", "sender": "용민",
        "text": text, "status": "pending", "locked_by": "",
    }
    base.update(over)
    return base


class GuardTests(unittest.TestCase):
    def test_korean_money_and_external_actions_are_blocked(self):
        for text, keyword in [
            ("이거 예약해줘", "예약"),
            ("메일 보내줘", "메일"),
            ("결제해줘", "결제"),
            ("그 파일 지워", "지워"),
            ("로그인 좀 해봐", "로그인"),
            ("카드값 정리해줘", "카드"),
            ("환불 받아줘", "환불"),
        ]:
            with self.subTest(text=text):
                self.assertEqual(w.guard_keyword(text), keyword)

    def test_english_is_blocked_case_insensitive(self):
        self.assertEqual(w.guard_keyword("Send it to him"), "Send")
        self.assertEqual(w.guard_keyword("please CANCEL"), "CANCEL")

    def test_normal_questions_pass(self):
        for text in ["오늘 뭐 하지?", "KDP 2권 상태 알려줘", "이거 어떻게 생각해?",
                     "PC 브리지 지금 켜져 있어?", "컬러링북 표지 어때"]:
            with self.subTest(text=text):
                self.assertEqual(w.guard_keyword(text), "")

    def test_word_inside_other_word_is_not_blocked(self):
        # 'bookmark' 안의 book, 'payload' 안의 pay 같은 오탐 방지
        self.assertEqual(w.guard_keyword("bookmark 정리"), "")
        self.assertEqual(w.guard_keyword("payload 확인"), "")


class DraftCleanTests(unittest.TestCase):
    def test_strips_code_fence_and_prefix(self):
        self.assertEqual(w.clean_draft("```\n뭉치: 확인했어요.\n```"), "확인했어요.")
        self.assertEqual(w.clean_draft("초안: 두 권 다 In review 야."), "두 권 다 In review 야.")

    def test_caps_length(self):
        self.assertEqual(len(w.clean_draft("가" * 5000)), w.MAX_DRAFT_CHARS)


class PromptTests(unittest.TestCase):
    def test_build_prompt_fills_digest_room_text(self):
        prompt = w.build_prompt(task(text="표지 어때?"), ["줄1", "줄2"], "{digest}|{room}|{text}")
        self.assertEqual(prompt, "- 줄1\n- 줄2|뭉치|표지 어때?")

    def test_empty_digest_marker(self):
        self.assertIn("(없음)", w.build_prompt(task(), [], "{digest}"))

    def test_template_file_exists_and_has_tokens(self):
        body = w.load_prompt_template()
        for token in ("{digest}", "{room}", "{text}"):
            self.assertIn(token, body)


class ConfigTests(unittest.TestCase):
    def test_normalize_relay_url(self):
        self.assertEqual(w.normalize_relay_url("https://script.google.com/macros/s/abc/exec/"),
                         "https://script.google.com/macros/s/abc/exec")
        self.assertEqual(w.normalize_relay_url("http://127.0.0.1:8711/relay"),
                         "http://127.0.0.1:8711/relay")
        self.assertEqual(w.normalize_relay_url("http://example.com/relay"), "")
        self.assertEqual(w.normalize_relay_url("ftp://x"), "")
        self.assertEqual(w.normalize_relay_url("https://a b"), "")

    def test_save_then_load_roundtrip_and_permissions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            saved = w.save_config(root, "https://script.google.com/macros/s/x/exec", "secret-key-1234")
            self.assertTrue(saved["ok"], saved)
            self.assertEqual(saved["relay_key_masked"], "se***********34")
            self.assertNotIn("secret-key-1234", json.dumps(saved, ensure_ascii=False))
            path = w.relay_config_path(root)
            self.assertTrue(path.is_file())
            if os.name != "nt":
                self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            cfg = w.load_config(root, env={})
            self.assertEqual(cfg["relay_url"], "https://script.google.com/macros/s/x/exec")
            self.assertEqual(cfg["relay_key"], "secret-key-1234")
            self.assertTrue(cfg["enabled"])

    def test_env_overrides_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            w.save_config(root, "https://script.google.com/macros/s/file/exec", "file-key")
            cfg = w.load_config(root, env={"DESK_RELAY_URL": "https://script.google.com/macros/s/env/exec",
                                           "DESK_RELAY_KEY": "env-key"})
            self.assertIn("/env/exec", cfg["relay_url"])
            self.assertEqual(cfg["relay_key"], "env-key")

    def test_missing_config_is_off(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = w.load_config(Path(tmp), env={})
            self.assertEqual(cfg["relay_url"], "")
            self.assertEqual(cfg["relay_key"], "")               # 기본 키는 없다

    def test_no_default_key_anywhere_in_source(self):
        self.assertFalse(hasattr(w, "DEFAULT_RELAY_KEY"))
        self.assertNotIn("pickle-" + "desk", Path(w.__file__).read_text(encoding="utf-8"))

    def test_save_without_any_key_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = w.save_config(Path(tmp), "https://script.google.com/macros/s/a/exec", "")
            self.assertEqual((out["ok"], out["error"]), (False, "relay_key_required"))
            self.assertFalse(w.relay_config_path(Path(tmp)).exists())

    def test_legacy_saved_key_field_still_loads(self):
        with tempfile.TemporaryDirectory() as tmp:
            w.relay_config_path(Path(tmp)).write_text(
                json.dumps({"url": "https://script.google.com/macros/s/a/exec", "key": "old-saved-key"}),
                encoding="utf-8")
            cfg = w.load_config(Path(tmp), env={})
            self.assertEqual((cfg["relay_key"], cfg["has_saved_key"]), ("old-saved-key", True))

    def test_relay_call_without_key_sends_nothing(self):
        with mock.patch.object(w.urllib.request, "urlopen") as opened:
            with self.assertRaises(w.RelayError) as ctx:
                w.relay_call({"relay_url": "https://script.google.com/macros/s/a/exec", "relay_key": ""},
                             {"action": "proxy_poll"})
        self.assertIn("relay_key_missing", str(ctx.exception))
        opened.assert_not_called()

    def test_blank_key_keeps_saved_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            w.save_config(root, "https://script.google.com/macros/s/a/exec", "my-own-key")
            again = w.save_config(root, "https://script.google.com/macros/s/b/exec", "")
            self.assertTrue(again["ok"], again)
            self.assertTrue(again["kept_existing_key"], again)
            cfg = w.load_config(root, env={})
            self.assertEqual(cfg["relay_key"], "my-own-key")
            self.assertIn("/b/exec", cfg["relay_url"])

    def test_bad_url_rejected(self):
        out = w.save_config(Path(tempfile.gettempdir()), "not-a-url", "k")
        self.assertFalse(out["ok"])
        self.assertEqual(out["error"], "relay_url_required")


class HandleTaskTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.logs = []

    def fake_relay(self, cfg, payload, timeout=25.0):
        self.calls.append(dict(payload))
        if payload["action"] == "proxy_claim":
            return {"ok": True, "claimed": True, "row": payload["row"]}
        if payload["action"] == "proxy_reply":
            return {"ok": True, "row": payload["row"], "status": "proxy_done"}
        return {"ok": True}

    def log(self, message):
        self.logs.append(message)

    def test_guard_marks_and_never_calls_codex(self):
        runner = mock.Mock()
        with mock.patch.object(w, "relay_call", self.fake_relay):
            out = w.handle_task(task(text="이거 예약해줘"), {"relay_url": "x"}, [],
                                make_opts(), runner=runner, log=self.log)
        self.assertEqual(out, "guard")
        runner.assert_not_called()
        self.assertEqual([c["action"] for c in self.calls], ["proxy_claim"])
        self.assertTrue(self.calls[0]["by"].startswith("guard:"))
        self.assertIn("예약", self.calls[0]["by"])

    def test_drafts_after_claim_and_writes_cleaned_text(self):
        runner = mock.Mock(return_value={"ok": True, "text": "```\n확인했어요. 초안이야.\n```", "detail": ""})
        with mock.patch.object(w, "relay_call", self.fake_relay):
            out = w.handle_task(task(), {"relay_url": "x"}, ["줄1"], make_opts(), runner=runner, log=self.log)
        self.assertEqual(out, "drafted")
        self.assertEqual([c["action"] for c in self.calls], ["proxy_claim", "proxy_reply"])
        self.assertEqual(self.calls[1]["reply"], "확인했어요. 초안이야.")
        self.assertEqual(self.calls[1]["by"], "codex-proxy")
        self.assertNotIn("final_by", self.calls[1])  # 대리는 확정을 쓰지 않는다

    def test_runner_failure_leaves_row_pending(self):
        runner = mock.Mock(return_value={"ok": False, "text": "", "detail": "timeout"})
        with mock.patch.object(w, "relay_call", self.fake_relay):
            out = w.handle_task(task(), {"relay_url": "x"}, [], make_opts(), runner=runner, log=self.log)
        self.assertEqual(out, "failed")
        self.assertEqual([c["action"] for c in self.calls], ["proxy_claim"])


class RunOnceTests(unittest.TestCase):
    def test_poll_drives_guard_and_draft_and_caps_attempts(self):
        rows = [task(2, "안녕"), task(3, "송금해줘")]
        events = []

        def fake_relay(cfg, payload, timeout=25.0):
            events.append(payload["action"])
            if payload["action"] == "proxy_poll":
                return {"ok": True, "rows": rows, "digest": ["기억1"]}
            if payload["action"] == "proxy_claim":
                return {"ok": True, "claimed": True}
            return {"ok": True}

        runner = mock.Mock(return_value={"ok": True, "text": "짧은 초안", "detail": ""})
        opts = make_opts()
        with mock.patch.object(w, "relay_call", fake_relay):
            stats = w.run_once({"relay_url": "x"}, opts, runner=runner, log=lambda m: None)
            self.assertEqual(stats["pending"], 2)
            self.assertEqual(stats["drafted"], 1)
            self.assertEqual(stats["guard"], 1)
            self.assertEqual(runner.call_count, 1)
            # 두 번째 폴링에서 같은 초안에 또 쓰지 않는다(프로세스당 2회 상한)
            w.run_once({"relay_url": "x"}, opts, runner=runner, log=lambda m: None)
            self.assertEqual(runner.call_count, 2)
            w.run_once({"relay_url": "x"}, opts, runner=runner, log=lambda m: None)
            self.assertEqual(runner.call_count, 2, "같은 줄을 3번째 시도하지 않는다")
        self.assertIn("proxy_poll", events)

    def test_relay_error_bubbles_up(self):
        def boom(cfg, payload, timeout=25.0):
            raise w.RelayError("not_pending: x")
        with mock.patch.object(w, "relay_call", boom):
            with self.assertRaises(w.RelayError):
                w.run_once({"relay_url": "x"}, make_opts(), log=lambda m: None)

    def test_failed_row_is_retried_after_cooldown(self):
        """두 번 실패한 줄도 10분 뒤에는 다시 시도한다 — 예전엔 프로세스가 살아있는 한 영구 스킵."""
        rows = [task(2, "안녕")]

        def fake_relay(cfg, payload, timeout=25.0):
            if payload["action"] == "proxy_poll":
                return {"ok": True, "rows": rows, "digest": []}
            if payload["action"] == "proxy_claim":
                return {"ok": True, "claimed": True}
            return {"ok": True}

        runner = mock.Mock(return_value={"ok": False, "text": "", "detail": "timeout"})
        opts = make_opts()
        with mock.patch.object(w, "relay_call", fake_relay):
            for _ in range(3):
                w.run_once({"relay_url": "x"}, opts, runner=runner, log=lambda m: None)
            self.assertEqual(runner.call_count, 2, "상한 안에서는 다시 부르지 않는다")
            # 쿨다운이 지난 것으로 위장
            for rec in opts._attempts.values():
                rec["at"] = 0.0
            w.run_once({"relay_url": "x"}, opts, runner=runner, log=lambda m: None)
            self.assertEqual(runner.call_count, 3, "쿨다운 뒤에는 다시 시도한다")

    def test_one_row_exception_does_not_kill_the_poll(self):
        rows = [task(2, "안녕")]

        def fake_relay(cfg, payload, timeout=25.0):
            if payload["action"] == "proxy_poll":
                return {"ok": True, "rows": rows, "digest": []}
            if payload["action"] == "proxy_claim":
                return {"ok": True, "claimed": True}
            return {"ok": True}

        def boom(prompt, timeout):
            raise OSError("CLI 깨짐")

        with mock.patch.object(w, "relay_call", fake_relay):
            stats = w.run_once({"relay_url": "x"}, make_opts(), runner=boom, log=lambda m: None)
        self.assertEqual(stats["failed"], 1)


class MainTests(unittest.TestCase):
    def test_no_config_exits_zero_quiet_off(self):
        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "worker.log"
            with mock.patch.object(w, "REPO_ROOT", Path(tmp)), \
                 mock.patch.dict(os.environ, {}, clear=True):
                code = w.main(["--once", "--log-file", str(log_path)])
            self.assertEqual(code, 0)
            text = log_path.read_text(encoding="utf-8")
            self.assertIn("릴레이 설정이 없습니다", text)

    def test_once_with_config_calls_poll(self):
        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "worker.log"
            seen = []

            def fake_relay(cfg, payload, timeout=25.0):
                seen.append(payload["action"])
                return {"ok": True, "rows": [], "digest": []}

            with mock.patch.object(w, "relay_call", fake_relay), \
                 mock.patch.object(w, "REPO_ROOT", Path(tmp)), \
                 mock.patch.dict(os.environ, {}, clear=True):
                code = w.main(["--once", "--relay-url", "http://127.0.0.1:8711/relay",
                               "--relay-key", "test-key", "--log-file", str(log_path), "--quiet"])
            self.assertEqual(code, 0)
            self.assertEqual(seen, ["proxy_poll"])

    def test_missing_key_logs_error_once_and_never_calls_relay(self):
        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "worker.log"
            with mock.patch.object(w, "relay_call") as relay, \
                 mock.patch.object(w, "REPO_ROOT", Path(tmp)), \
                 mock.patch.dict(os.environ, {}, clear=True):
                code = w.main(["--once", "--relay-url", "http://127.0.0.1:8711/relay",
                               "--log-file", str(log_path)])
            self.assertEqual(code, 1)
            relay.assert_not_called()
            self.assertEqual(log_path.read_text(encoding="utf-8").count("릴레이 키가 없습니다"), 1)

    def test_missing_key_waits_quietly_then_starts_when_key_is_saved(self):
        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "worker.log"
            url = "https://script.google.com/macros/s/a/exec"
            w.relay_config_path(Path(tmp)).write_text(json.dumps({"relay_url": url}), encoding="utf-8")
            sleeps = []

            def fake_sleep(seconds):
                sleeps.append(seconds)
                if len(sleeps) == 3:                             # 세 번째 대기 중에 키가 저장됐다
                    w.save_config(Path(tmp), url, "late-key")
                if len(sleeps) > 3:
                    raise KeyboardInterrupt

            seen = []

            def fake_relay(cfg, payload, timeout=25.0):
                seen.append(cfg["relay_key"])
                return {"ok": True, "rows": [], "digest": []}

            with mock.patch.object(w, "relay_call", fake_relay), \
                 mock.patch.object(w.time, "sleep", fake_sleep), \
                 mock.patch.object(w, "REPO_ROOT", Path(tmp)), \
                 mock.patch.dict(os.environ, {}, clear=True):
                code = w.main(["--log-file", str(log_path), "--quiet"])
            self.assertEqual(code, 0)
            self.assertEqual(sleeps[:3], [w.MAX_BACKOFF_SEC] * 3)   # 백오프 간격으로만 다시 본다
            self.assertEqual(seen, ["late-key"])
            self.assertEqual(log_path.read_text(encoding="utf-8").count("릴레이 키가 없습니다"), 1)


if __name__ == "__main__":
    unittest.main()
