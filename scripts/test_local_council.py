#!/usr/bin/env python3
"""test_local_council.py — 제미나이 agy 전환·그록 헤드리스·제미나이 신뢰 폴더 회귀 테스트.

왜 있나
  1) 구글이 2026-06-18 부로 개인 계정 `gemini` CLI 지원을 끝내고 Antigravity CLI(`agy`)로
     옮겼다. 이제 gemini 슬롯은 `agy` 가 있으면 `agy`(스트림 JSON), 없으면 `gemini` 로
     내려가야 한다. 실제 바이너리 없이 더미 실행 파일로 다음을 고정한다.

       · agy 가 PATH 에 있으면 gemini 보다 agy 를 쓴다
       · argv 는 `--input-format stream-json --output-format stream-json` 이고 프롬프트는 argv 에 없다
       · stdin 은 `{"event":"user","message":{"content": …}}` 한 줄 JSON 이고,
         긴 한글·줄바꿈 프롬프트가 잘리지 않고 그대로 왕복한다
       · stdout NDJSON(init·step_update·result)을 파싱해 result.response 를 답으로 쓴다
       · 이벤트 모양이 달라도(type/content, assistant/message, text_delta, 비-JSON 원문) 방어적으로
       · agy 가 미인증(`authentication required`)이면 터미널 로그인 안내를 붙인다
       · agy 가 없으면 예전 gemini 프리셋(--skip-trust·표준입력·TRUST env)으로 폴백한다
       · 둘 다 없으면 'missing' 이고 오류에 두 이름이 다 나온다

  2) 그록은 `-p "{prompt}"` 대신 `--prompt-file` 로 프롬프트를 넘긴다(윈도우 argv 잘림 방지).
     더미 grok 으로 argv·환경변수·파일 내용을 확인하고, 미인증/타임아웃 안내도 고정한다.
     회의 실행에서는 Claude/Cursor 호환 스킬·훅 스캐너 4종이 0으로 꺼져야 하고(400여 개 스킬·
     plugin/ecc 훅 로딩으로 헤드리스가 멈추던 문제), 모델·추론 강도는 낮추지 않아야 한다.

실행
  python scripts/test_local_council.py -v
"""

from __future__ import annotations

import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import local_council  # noqa: E402

PYTHON = "@PYTHON@"

FAKE_GEMINI = """#!/bin/sh
echo "ARGV:$*"
echo "TRUST:${GEMINI_CLI_TRUST_WORKSPACE:-unset}"
printf 'STDIN:'
cat
"""

# stdin 의 user 이벤트를 읽어 프롬프트를 그대로 result.response 로 돌려준다.
# = 스트림 JSON 왕복(프로토콜·긴 한글·줄바꿈)을 실제 프로세스로 검증한다.
FAKE_AGY = """#!@PYTHON@
import json, os, sys

log = os.environ.get("FAKE_LOG", "")
args = sys.argv[1:]
if log:
    with open(log + ".argv", "w", encoding="utf-8") as fh:
        fh.write(json.dumps(args, ensure_ascii=False))
raw = sys.stdin.read()
if log:
    with open(log + ".stdin", "w", encoding="utf-8") as fh:
        fh.write(raw)
lines = [line for line in raw.splitlines() if line.strip()]
message = json.loads(lines[0])
prompt = message["message"]["content"]
print(json.dumps({"event": "init", "conversation_id": "fake-1",
                  "init": {"cwd": os.getcwd(), "tools": [], "permission_mode": "request-review"}},
                 ensure_ascii=False))
print(json.dumps({"event": "step_update", "step_update": {"conversation_id": "fake-1",
                  "step_index": 1, "state": "ACTIVE", "step_type": "agent_response",
                  "text_delta": prompt[:5]}}, ensure_ascii=False))
print(json.dumps({"event": "step_update", "step_update": {"conversation_id": "fake-1",
                  "step_index": 1, "state": "DONE", "step_type": "agent_response",
                  "text_delta": prompt[5:]}}, ensure_ascii=False))
print(json.dumps({"event": "result", "result": {"conversation_id": "fake-1", "status": "SUCCESS",
                  "response": prompt, "duration_seconds": 0.1, "num_turns": 1,
                  "usage": {"input_tokens": 1, "output_tokens": 1}}}, ensure_ascii=False))
sys.stderr.write("warning: ignoring unsupported stream input message event\\n")
"""

# 미인증 agy: 문서대로 stderr 에 authentication required, result 는 ERROR.
FAKE_AGY_NO_AUTH = """#!@PYTHON@
import json, sys

sys.stdin.read()
sys.stderr.write("Error: authentication required. Run `agy` interactively to sign in.\\n")
print(json.dumps({"event": "result", "result": {"status": "ERROR", "response": "",
                  "error": "authentication required"}}, ensure_ascii=False))
sys.exit(1)
"""

# grok: --prompt-file 로 받은 파일 내용을 그대로 출력하고 argv·env 를 기록한다.
FAKE_GROK = """#!@PYTHON@
import json, os, sys

log = os.environ.get("FAKE_LOG", "")
args = sys.argv[1:]
if log:
    with open(log + ".argv", "w", encoding="utf-8") as fh:
        fh.write(json.dumps(args, ensure_ascii=False))
    with open(log + ".env", "w", encoding="utf-8") as fh:
        fh.write(os.environ.get("GROK_DISABLE_AUTOUPDATER", "unset"))
    with open(log + ".envs", "w", encoding="utf-8") as fh:
        json.dump({key: os.environ.get(key, "unset") for key in (
            "GROK_CLAUDE_SKILLS_ENABLED", "GROK_CLAUDE_HOOKS_ENABLED",
            "GROK_CURSOR_SKILLS_ENABLED", "GROK_CURSOR_HOOKS_ENABLED")},
            fh, ensure_ascii=False)
prompt = ""
if "--prompt-file" in args:
    with open(args[args.index("--prompt-file") + 1], encoding="utf-8") as fh:
        prompt = fh.read()
elif "-p" in args:
    prompt = args[args.index("-p") + 1]
print(prompt)
sys.stderr.write("update check disabled\\n")
"""

FAKE_GROK_NO_AUTH = """#!@PYTHON@
import sys

sys.stderr.write("Error: not logged in - run `grok login` or set XAI_API_KEY.\\n")
sys.exit(2)
"""


class FakeCliCase(unittest.TestCase):
    """PATH 앞머리에 더미 실행 파일을 두는 공통 준비."""

    ENV_KEYS = ("GEMINI_CLI_TRUST_WORKSPACE", "GROK_DISABLE_AUTOUPDATER",
                "GROK_CLAUDE_SKILLS_ENABLED", "GROK_CLAUDE_HOOKS_ENABLED",
                "GROK_CURSOR_SKILLS_ENABLED", "GROK_CURSOR_HOOKS_ENABLED", "FAKE_LOG")

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="council-fake-"))
        self.old_path = os.environ.get("PATH", "")
        self.old_env = {key: os.environ.get(key) for key in self.ENV_KEYS}
        for key in self.ENV_KEYS:
            os.environ.pop(key, None)
        os.environ["PATH"] = f"{self.tmp}{os.pathsep}{self.old_path}"
        os.environ["FAKE_LOG"] = str(self.tmp / "log")

    def tearDown(self) -> None:
        os.environ["PATH"] = self.old_path
        for key, value in self.old_env.items():
            os.environ.pop(key, None)
            if value is not None:
                os.environ[key] = value

    def install(self, name: str, body: str) -> Path:
        exe = self.tmp / name
        exe.write_text(body.replace(PYTHON, sys.executable), encoding="utf-8")
        exe.chmod(exe.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        return exe

    def read_log(self, suffix: str) -> str:
        path = self.tmp / f"log{suffix}"
        return path.read_text(encoding="utf-8") if path.is_file() else ""


@unittest.skipIf(os.name == "nt", "더미 실행 파일은 POSIX 스크립트입니다(윈도우 실기는 --check 로)")
class AgyRoundTripTest(FakeCliCase):
    PROMPT = ("[프로젝트]\nPC 사무실\n\n[안건]\n표지 카피 3안 & 100% 비교\n" + ("가나다라마바사\n" * 900))

    def setUp(self) -> None:
        super().setUp()
        self.install("agy", FAKE_AGY)
        self.install("gemini", FAKE_GEMINI)

    def test_agy_wins_over_gemini(self) -> None:
        spec = local_council.CLI_PRESETS["gemini"]
        eff, binary = local_council.effective_spec(spec)
        self.assertEqual(binary, "agy")
        self.assertFalse(eff.get("fallback_of"))
        argv = local_council.resolve_argv(spec, self.PROMPT, "/tmp/p.md")
        self.assertEqual(argv[argv.index("--input-format") + 1], "stream-json")
        self.assertEqual(argv[argv.index("--output-format") + 1], "stream-json")
        self.assertNotIn(self.PROMPT, " ".join(argv), "프롬프트가 명령줄에 들어가면 안 됩니다")
        self.assertNotIn("표지 카피", " ".join(argv))
        self.assertFalse(self.read_log(".argv"), "gemini 가 아니라 agy 가 실행돼야 합니다")

    def test_stream_json_round_trip_keeps_long_korean_prompt(self) -> None:
        self.assertGreater(len(self.PROMPT), 7000, "7,000자 넘는 긴 프롬프트로 검사해야 합니다")
        res = local_council.run_one("gemini", local_council.CLI_PRESETS["gemini"],
                                    self.PROMPT, "/tmp/p.md", 60, cwd=self.tmp)
        self.assertEqual(res["status"], "ok", res["error"])
        self.assertEqual(res["binary"], "agy")
        self.assertEqual(res["output"], self.PROMPT.strip(), "긴 한글·줄바꿈 프롬프트가 잘렸습니다")
        # stdin 은 정확히 한 줄 JSON 이어야 한다
        raw_stdin = self.read_log(".stdin")
        self.assertEqual(raw_stdin.count("\n"), 1, "user 이벤트는 1줄 JSON 이어야 합니다")
        event = local_council.json.loads(raw_stdin.strip())
        self.assertEqual(event["event"], "user")
        self.assertEqual(event["message"]["content"], self.PROMPT)
        # argv 에는 프롬프트가 없다(잘림·재해석 회피)
        argv = local_council.json.loads(self.read_log(".argv"))
        self.assertEqual(argv[:2], ["--input-format", "stream-json"])
        self.assertNotIn("--prompt", argv)

    def test_health_probe_reports_agy(self) -> None:
        info = local_council.probe_cli(local_council.CLI_PRESETS["gemini"])
        self.assertTrue(info["installed"])
        self.assertEqual(info["binary"], "agy")
        self.assertTrue(info["path"].endswith("agy"))
        self.assertFalse(info["using_fallback"])
        # 예전 호출부(version_of) 호환
        path, _version = local_council.version_of(local_council.CLI_PRESETS["gemini"])
        self.assertTrue(path.endswith("agy"))


@unittest.skipIf(os.name == "nt", "더미 실행 파일은 POSIX 스크립트입니다(윈도우 실기는 --check 로)")
class AgyAuthHintTest(FakeCliCase):
    def test_authentication_required_gets_login_hint(self) -> None:
        self.install("agy", FAKE_AGY_NO_AUTH)
        res = local_council.run_one("gemini", local_council.CLI_PRESETS["gemini"],
                                    "본문", "/tmp/p.md", 30, cwd=self.tmp)
        self.assertEqual(res["status"], "error")
        self.assertIn("authentication required", res["error"])
        self.assertIn("agy", res["error"])
        self.assertIn("로그인", res["error"], "터미널 로그인 안내가 붙어야 합니다")


class StreamJsonParseTest(unittest.TestCase):
    """실제 agy 없이 출력 모양만 바꿔 가며 방어적 파싱을 고정한다."""

    def test_official_result_event(self) -> None:
        raw = ('{"event":"init","init":{"cwd":"/tmp"}}\n'
               '{"event":"step_update","step_update":{"step_type":"agent_response","text_delta":"결론: "}}\n'
               '{"event":"result","result":{"status":"SUCCESS","response":"결론: 통과\\n근거: …"}}\n')
        text, status, saw = local_council.parse_stream_json(raw)
        self.assertEqual(text, "결론: 통과\n근거: …")
        self.assertEqual(status, "SUCCESS")
        self.assertTrue(saw)

    def test_type_content_shape(self) -> None:
        raw = '{"type":"result","content":"다른 모양의 답"}\n'
        text, _status, saw = local_council.parse_stream_json(raw)
        self.assertEqual(text, "다른 모양의 답")
        self.assertTrue(saw)

    def test_result_text_field(self) -> None:
        raw = '{"type":"result","result":{"status":"SUCCESS","text":"text 필드"}}\n'
        self.assertEqual(local_council.parse_stream_json(raw)[0], "text 필드")

    def test_assistant_message_blocks(self) -> None:
        raw = ('{"type":"assistant","message":{"content":'
               '[{"type":"text","text":"블록 "},{"type":"text","text":"답변"}]}}\n')
        self.assertEqual(local_council.parse_stream_json(raw)[0], "블록 답변")

    def test_deltas_only(self) -> None:
        raw = ('{"event":"step_update","step_update":{"state":"ACTIVE","text_delta":"조각1"}}\n'
               '{"event":"step_update","step_update":{"state":"DONE","text_delta":"조각2"}}\n')
        self.assertEqual(local_council.parse_stream_json(raw)[0], "조각1조각2")

    def test_plain_text_fallback(self) -> None:
        raw = "평문 답변입니다.\n두 번째 줄\n"
        text, status, saw = local_council.parse_stream_json(raw)
        self.assertEqual(text, "평문 답변입니다.\n두 번째 줄")
        self.assertEqual(status, "")
        self.assertFalse(saw)

    def test_error_status_is_visible(self) -> None:
        raw = '{"event":"result","result":{"status":"ERROR","error":"boom"}}\n'
        text, status, _saw = local_council.parse_stream_json(raw)
        self.assertEqual(text, "")
        self.assertEqual(status, "ERROR")
        self.assertEqual(local_council.stream_result_error(raw), "boom")


@unittest.skipIf(os.name == "nt", "더미 셔틀은 POSIX 셸 스크립트입니다(윈도우 실기는 --check 로)")
class GeminiFallbackTest(FakeCliCase):
    def setUp(self) -> None:
        super().setUp()
        self.install("gemini", FAKE_GEMINI)

    def preset(self) -> dict:
        return local_council.CLI_PRESETS["gemini"]

    def test_falls_back_to_gemini_when_agy_missing(self) -> None:
        eff, binary = local_council.effective_spec(self.preset())
        self.assertEqual(binary, "gemini")
        self.assertEqual(eff.get("fallback_of"), "agy")
        argv = local_council.resolve_argv(self.preset(), "프롬프트 본문", "/tmp/p.md")
        self.assertEqual(argv[1], "--skip-trust", f"--skip-trust 위치가 틀립니다: {argv}")
        self.assertNotIn("프롬프트 본문", " ".join(argv),
                         "프롬프트가 명령줄에 들어가면 cmd /c 가 자를 수 있습니다")

    def test_fallback_passes_env_and_keeps_newlines(self) -> None:
        prompt = "[프로젝트]\nPC 사무실\n\n[안건]\n표지 카피 3안 & 100% 비교"
        res = local_council.run_one("gemini", self.preset(), prompt, "/tmp/p.md", 30,
                                    cwd=self.tmp)
        self.assertEqual(res["status"], "ok", res["error"])
        self.assertEqual(res["binary"], "gemini")
        self.assertIn("ARGV:--skip-trust --output-format text", res["output"])
        self.assertIn("TRUST:true", res["output"])
        self.assertIn("표지 카피 3안 & 100% 비교", res["output"])
        self.assertIn("PC 사무실", res["output"])

    def test_user_env_value_wins(self) -> None:
        os.environ["GEMINI_CLI_TRUST_WORKSPACE"] = "keep-me"
        res = local_council.run_one("gemini", self.preset(), "본문", "/tmp/p.md", 30,
                                    cwd=self.tmp)
        self.assertIn("TRUST:keep-me", res["output"])

    def test_config_override_keeps_trust_env(self) -> None:
        """council.config.json 이 -p {prompt} 형태로 덮어써도 신뢰 폴더 환경변수는 남는다."""
        config = self.tmp / "council.config.json"
        config.write_text(local_council.json.dumps({
            "gemini": {"cmd": ["gemini", "-p", "{prompt}", "--output-format", "text"]}
        }), encoding="utf-8")
        presets = local_council.load_config(type("A", (), {"config": str(config)})())
        override = presets["gemini"]
        self.assertNotIn("fallback", override, "cmd 를 직접 지정하면 fallback 은 쓰지 않는다")
        res = local_council.run_one("gemini", override, "본문", "/tmp/p.md", 30, cwd=self.tmp)
        self.assertEqual(res["status"], "ok", res["error"])
        self.assertIn("TRUST:true", res["output"])

    def test_probe_reports_gemini_fallback(self) -> None:
        info = local_council.probe_cli(self.preset())
        self.assertTrue(info["installed"])
        self.assertEqual(info["binary"], "gemini")
        self.assertTrue(info["using_fallback"])


class MissingCliTest(FakeCliCase):
    def test_missing_names_both_binaries(self) -> None:
        # PATH 를 비워 agy·gemini 둘 다 없는 상태로 만든다
        os.environ["PATH"] = str(self.tmp)
        res = local_council.run_one("gemini", local_council.CLI_PRESETS["gemini"],
                                    "본문", "/tmp/p.md", 10, cwd=self.tmp)
        self.assertEqual(res["status"], "missing")
        self.assertIn("agy", res["error"])
        self.assertIn("gemini", res["error"])


@unittest.skipIf(os.name == "nt", "더미 실행 파일은 POSIX 스크립트입니다(윈도우 실기는 --check 로)")
class GrokPromptFileTest(FakeCliCase):
    PROMPT = "[안건]\n2권 표지 카피 3안 비교\n" + ("줄바꿈 & 100% 확인\n" * 400)

    def setUp(self) -> None:
        super().setUp()
        self.install("grok", FAKE_GROK)

    def test_uses_prompt_file_not_inline_argv(self) -> None:
        spec = local_council.CLI_PRESETS["grok"]
        prompt_file = self.tmp / "prompt.md"
        prompt_file.write_text(self.PROMPT, encoding="utf-8")
        argv = local_council.resolve_argv(spec, self.PROMPT, str(prompt_file))
        self.assertIn("--prompt-file", argv)
        self.assertEqual(argv[argv.index("--prompt-file") + 1], str(prompt_file))
        self.assertNotIn("-p", argv)
        self.assertNotIn(self.PROMPT, " ".join(argv))
        self.assertIn("--no-auto-update", argv)
        self.assertIn("--always-approve", argv)
        self.assertNotIn("--output-format", argv, "1.0.100 TUI hang 이력 — 넣지 않는다")
        self.assertEqual(spec["env"].get("GROK_DISABLE_AUTOUPDATER"), "1")

    def test_run_passes_file_contents_and_env(self) -> None:
        prompt_file = self.tmp / "prompt.md"
        prompt_file.write_text(self.PROMPT, encoding="utf-8")
        res = local_council.run_one("grok", local_council.CLI_PRESETS["grok"],
                                    self.PROMPT, str(prompt_file), 30, cwd=self.tmp)
        self.assertEqual(res["status"], "ok", res["error"])
        self.assertEqual(res["output"], self.PROMPT.strip(),
                         "프롬프트 파일 내용이 그대로 전달돼야 합니다")
        args = local_council.json.loads(self.read_log(".argv"))
        self.assertEqual(args[:2], ["--prompt-file", str(prompt_file)])
        self.assertIn("--no-auto-update", args)
        self.assertIn("--always-approve", args)
        self.assertEqual(self.read_log(".env"), "1", "GROK_DISABLE_AUTOUPDATER=1 이 필요합니다")

    SCANNER_VARS = ("GROK_CLAUDE_SKILLS_ENABLED", "GROK_CLAUDE_HOOKS_ENABLED",
                    "GROK_CURSOR_SKILLS_ENABLED", "GROK_CURSOR_HOOKS_ENABLED")

    def test_preset_disables_skill_and_hook_scanners(self) -> None:
        env = local_council.CLI_PRESETS["grok"]["env"]
        for key in self.SCANNER_VARS:
            self.assertEqual(env.get(key), "0", f"{key}=0 이 프리셋에 있어야 합니다")
        self.assertEqual(env.get("GROK_DISABLE_AUTOUPDATER"), "1")

    def test_run_passes_scanner_vars_as_zero(self) -> None:
        prompt_file = self.tmp / "prompt.md"
        prompt_file.write_text(self.PROMPT, encoding="utf-8")
        res = local_council.run_one("grok", local_council.CLI_PRESETS["grok"],
                                    self.PROMPT, str(prompt_file), 30, cwd=self.tmp)
        self.assertEqual(res["status"], "ok", res["error"])
        envs = local_council.json.loads(self.read_log(".envs"))
        for key in self.SCANNER_VARS:
            self.assertEqual(envs.get(key), "0", f"{key}=0 이 grok 실행 환경에 전달돼야 합니다")

    def test_user_env_value_wins_for_scanners(self) -> None:
        os.environ["GROK_CLAUDE_SKILLS_ENABLED"] = "1"
        prompt_file = self.tmp / "prompt.md"
        prompt_file.write_text(self.PROMPT, encoding="utf-8")
        local_council.run_one("grok", local_council.CLI_PRESETS["grok"],
                              self.PROMPT, str(prompt_file), 30, cwd=self.tmp)
        envs = local_council.json.loads(self.read_log(".envs"))
        self.assertEqual(envs.get("GROK_CLAUDE_SKILLS_ENABLED"), "1",
                         "사용자가 직접 정한 값은 덮어쓰지 않는다(setdefault)")

    def test_model_and_effort_untouched(self) -> None:
        cmd = local_council.CLI_PRESETS["grok"]["cmd"]
        for flag in ("-m", "--model", "--effort", "--reasoning-effort"):
            self.assertNotIn(flag, cmd, "Grok 4.7 (high) 를 낮추는 플래그는 넣지 않는다")
        self.assertNotIn("GROK_DEFAULT_MODEL", local_council.CLI_PRESETS["grok"]["env"],
                         "모델은 사용자 설정(4.7 high)을 그대로 둔다")

    def test_auth_failure_shows_grok_login_hint(self) -> None:
        self.install("grok", FAKE_GROK_NO_AUTH)
        res = local_council.run_one("grok", local_council.CLI_PRESETS["grok"],
                                    "본문", "/tmp/p.md", 20, cwd=self.tmp)
        self.assertEqual(res["status"], "error")
        self.assertIn("grok login", res["error"])

    def test_timeout_mentions_grok_login(self) -> None:
        slow = self.install("grok-slow", "#!/bin/sh\nsleep 5\n")
        spec = dict(local_council.CLI_PRESETS["grok"])
        spec["cmd"] = [str(slow), "--prompt-file", "{prompt_file}"]
        res = local_council.run_one("grok", spec, "본문", "/tmp/p.md", 1, cwd=self.tmp)
        self.assertEqual(res["status"], "timeout")
        self.assertIn("grok login", res["error"])


class OtherCliUntouchedTest(unittest.TestCase):
    """codex·claude 동작은 이번 패치로 바뀌지 않아야 한다."""

    def test_codex_stdin_prompt(self) -> None:
        cmd = local_council.CLI_PRESETS["codex"]["cmd"]
        self.assertEqual(cmd[0], "codex")
        self.assertIn("exec", cmd)
        self.assertTrue(local_council.CLI_PRESETS["codex"].get("prompt_stdin"))

    def test_claude_keeps_inline_prompt(self) -> None:
        cmd = local_council.CLI_PRESETS["claude"]["cmd"]
        self.assertEqual(cmd[:3], ["claude", "-p", "{prompt}"])
        self.assertNotIn("fallback", local_council.CLI_PRESETS["claude"])

    def test_gemini_slot_key_and_label_stay(self) -> None:
        self.assertIn("gemini", local_council.ORDER)
        self.assertEqual(local_council.CLI_PRESETS["gemini"]["label"], "제미나이")


if __name__ == "__main__":
    unittest.main()
