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

  2) 그록은 `-p`/`--prompt-file` 대신 공식 ACP(agent stdio) JSON-RPC 로 돌린다
     (`grok --no-auto-update agent --always-approve --model grok-4.7 --reasoning-effort high
     stdio`). 가짜 ACP 서버로 다음을 고정한다.

       · argv 는 `--no-auto-update agent --always-approve --model grok-4.7 --reasoning-effort
         high stdio` 이고 프롬프트는 명령줄에 없다 (--no-auto-update 가 agent 앞 = 루트 플래그)
       · initialize(protocolVersion 1·clientCapabilities) → authenticate(cached_token, headless)
         → session/new(yoloMode) → session/prompt(prompt [{type:text, text:원문}])
       · session/update 의 agent_message_chunk 조각을 이어 붙여 최종 답을 만든다
       · cached_token 이 없으면 `grok login` 로그인 안내를 낸다(과금 API 키 경로 안 씀)
       · 단계별 타임아웃·오류에는 step=… 와 stderr 마지막 줄이 들어간다
       · 자식이 보내는 fs/read_text_file·session/request_permission 요청에 답한다
         (답하지 않으면 그록이 그 자리에서 멈춘다)
       · 끝나면 stdin 을 닫아 프로세스가 스스로 끝난다(좀비 없음)
     모델·추론 강도는 낮추지 않아야 하고, Claude/Cursor 호환 스킬·훅 스캐너 4종은 0 이어야 한다.
     (`--prompt-file` 동작은 폐기됨)

실행
  python scripts/test_local_council.py -v
"""

from __future__ import annotations

import copy
import json
import threading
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

import local_council  # noqa: E402
from office_test_support import use_fixture_commands

PYTHON = "@PYTHON@"

FAKE_GEMINI = """#!@PYTHON@
import os, sys
print("ARGV:" + " ".join(sys.argv[1:]))
print("TRUST:" + os.environ.get("GEMINI_CLI_TRUST_WORKSPACE", "unset"))
print("STDIN:" + sys.stdin.read(), end="")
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

# 가짜 그록 ACP 서버 (`grok agent … stdio`). stdin/stdout 으로 JSON-RPC 한 줄씩 주고받으며
# initialize → authenticate → session/new → session/prompt 를 실제로 처리한다.
# FAKE_ACP_MODE 로 실패 단계를 바꾼다(ok·no_cached_token·slow_initialize·hang_prompt·
# error_prompt·no_text·tooling). argv·env·주고받은 메시지를 FAKE_LOG 파일에 남긴다.
FAKE_GROK_ACP = r'''#!@PYTHON@
import json, os, sys, time

log = os.environ.get("FAKE_LOG", "")
mode = os.environ.get("FAKE_ACP_MODE", "ok")
session = "fake-session-1"

def note(name, text):
    if log:
        with open(log + name, "a", encoding="utf-8") as fh:
            fh.write(text + "\n")

def dump(name, obj):
    if log:
        with open(log + name, "w", encoding="utf-8") as fh:
            json.dump(obj, fh, ensure_ascii=False)

def send(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()

def read():
    line = sys.stdin.readline()
    if not line:
        return None
    return json.loads(line)

dump(".argv", sys.argv[1:])
dump(".envs", {key: os.environ.get(key, "unset") for key in (
    "GROK_DISABLE_AUTOUPDATER", "GROK_CLAUDE_SKILLS_ENABLED", "GROK_CLAUDE_HOOKS_ENABLED",
    "GROK_CURSOR_SKILLS_ENABLED", "GROK_CURSOR_HOOKS_ENABLED", "GROK_HOME")})

# 격리 GROK_HOME 검증용 — 프로세스가 받은 홈의 경로·항목·auth.json 내용을 남긴다.
# (임시 디렉터리는 실행이 끝나면 지워지므로 지금 찍어야 한다)
home = os.environ.get("GROK_HOME") or ""
if home and os.path.isdir(home):
    entries = []
    for name in sorted(os.listdir(home)):
        entries.append(name + ("/" if os.path.isdir(os.path.join(home, name)) else ""))
    auth = ""
    auth_path = os.path.join(home, "auth.json")
    if os.path.isfile(auth_path):
        with open(auth_path, encoding="utf-8", errors="replace") as fh:
            auth = fh.read()
    dump(".grokhome", {"path": home, "entries": entries, "auth": auth})
else:
    dump(".grokhome", {"path": home, "exists": False})

def run_terminal(with_env=False):
    """그록이 셸을 쓸 때 보내는 terminal/* 왕복을 흉내낸다(create→output→wait→release)."""
    seq = [900]

    def call(method, params):
        seq[0] += 1
        send({"jsonrpc": "2.0", "id": seq[0], "method": method,
              "params": dict(params, sessionId=session)})
        reply = read() or {}
        note(".toolreply", json.dumps(reply, ensure_ascii=False))
        return reply

    params = {"command": sys.executable, "args": ["-c", "print('터미널 실행 확인')"]}
    if with_env:
        params["args"] = ["-c", "import os; print(os.environ['ACP_TEST_TERMINAL_ENV'])"]
        params["env"] = [{"name": "ACP_TEST_TERMINAL_ENV", "value": "terminal-env-ok"}]
    created = call("terminal/create", params)
    if created.get("error"):
        return "create-error:%s" % (created["error"] or {}).get("code")
    tid = ((created.get("result") or {}).get("terminalId") or "")
    call("terminal/output", {"terminalId": tid})
    waited = call("terminal/wait_for_exit", {"terminalId": tid})
    last = call("terminal/output", {"terminalId": tid})
    call("terminal/release", {"terminalId": tid})
    text = str(((last.get("result") or {}).get("output")) or "").strip()
    code = (waited.get("result") or {}).get("exitCode")
    return "%s|exit=%s" % (text, code)


while True:
    msg = read()
    if msg is None:
        break
    note(".rpc", json.dumps(msg, ensure_ascii=False))
    method = msg.get("method")
    rid = msg.get("id")
    params = msg.get("params") or {}
    if method == "initialize":
        if mode == "banner_hang":
            sys.stdout.write("grok agent 1.0.100 ready\n")
            sys.stdout.flush()
            time.sleep(8)
            continue
        if mode == "slow_initialize":
            sys.stderr.write("loading extensions...\n")
            sys.stderr.flush()
            time.sleep(8)
            continue
        auth = [{"id": "cached_token", "name": "Cached login"}]
        if mode == "no_cached_token":
            auth = [{"id": "grok_login", "name": "Log in with grok"}]
        send({"jsonrpc": "2.0", "id": rid, "result": {
            "protocolVersion": params.get("protocolVersion", 1),
            "agentCapabilities": {"loadSession": False}, "authMethods": auth}})
    elif method == "authenticate":
        note(".auth", json.dumps(params, ensure_ascii=False))
        send({"jsonrpc": "2.0", "id": rid, "result": None})
    elif method == "session/new":
        note(".session", json.dumps(params, ensure_ascii=False))
        options = [{"id": "model", "currentValue": "grok-4.7"},
                   {"id": "reasoning_effort", "currentValue": "low" if mode == "wrong_effort" else "high"}]
        send({"jsonrpc": "2.0", "id": rid, "result": {"sessionId": session, "configOptions": options}})
    elif method == "session/prompt":
        note(".prompt", json.dumps(params, ensure_ascii=False))
        if mode == "hang_after_text":
            send({"jsonrpc": "2.0", "method": "session/update", "params": {"sessionId": session,
                  "update": {"sessionUpdate": "agent_message_chunk", "content": {"type": "text", "text": "ABC"}}}})
            sys.stdin.read()
            break
        if mode == "hang_prompt":
            sys.stderr.write("waiting on model stream\n")
            sys.stderr.flush()
            time.sleep(10)
            continue
        if mode == "error_prompt":
            send({"jsonrpc": "2.0", "id": rid,
                  "error": {"code": -32000, "message": "model overloaded"}})
            continue
        prompt = ""
        for block in params.get("prompt") or []:
            if isinstance(block, dict) and block.get("type") == "text":
                prompt += block.get("text") or ""
        extra = ""
        if mode in ("terminal", "terminal_env"):
            # 실행 모드(/exec)에서만 성공해야 하는 셸 왕복
            extra = "[terminal:%s]" % run_terminal(with_env=mode == "terminal_env")
        if mode == "tooling":
            send({"jsonrpc": "2.0", "id": 900, "method": "fs/read_text_file",
                  "params": {"sessionId": session, "path": "note.txt"}})
            reply = read()
            note(".toolreply", json.dumps(reply, ensure_ascii=False))
            content = ""
            if isinstance(reply, dict) and isinstance(reply.get("result"), dict):
                content = reply["result"].get("content") or ""
            send({"jsonrpc": "2.0", "id": 901, "method": "session/request_permission",
                  "params": {"sessionId": session, "toolCall": {"toolCallId": "t1"},
                             "options": [
                                 {"optionId": "no", "name": "No", "kind": "reject_once"},
                                 {"optionId": "yes", "name": "Yes", "kind": "allow_once"}]}})
            reply = read()
            note(".permreply", json.dumps(reply, ensure_ascii=False))
            chosen = ""
            if isinstance(reply, dict) and isinstance(reply.get("result"), dict):
                chosen = str((reply["result"].get("outcome") or {}).get("optionId") or "")
            extra = "[file:%s|perm:%s]" % (content.strip(), chosen)
        if mode != "no_text":
            body = extra + prompt
            size = max(1, len(body) // 3)
            for start in range(0, len(body), size):
                send({"jsonrpc": "2.0", "method": "session/update",
                      "params": {"sessionId": session, "update": {
                          "sessionUpdate": "agent_message_chunk",
                          "content": {"type": "text", "text": body[start:start + size]}}}})
            send({"jsonrpc": "2.0", "method": "session/update",
                  "params": {"sessionId": session, "update": {
                      "sessionUpdate": "tool_call", "toolCallId": "t1",
                      "title": "무시되는 알림"}}})
        send({"jsonrpc": "2.0", "id": rid, "result": {"stopReason": "end_turn"}})
    elif method and rid is not None:
        send({"jsonrpc": "2.0", "id": rid,
              "error": {"code": -32601, "message": "unknown method"}})

note(".exit", "eof")
'''


class FakeCliCase(unittest.TestCase):
    """PATH 앞머리에 더미 실행 파일을 두는 공통 준비."""

    ENV_KEYS = ("GEMINI_CLI_TRUST_WORKSPACE", "GROK_DISABLE_AUTOUPDATER",
                "GROK_CLAUDE_SKILLS_ENABLED", "GROK_CLAUDE_HOOKS_ENABLED",
                "GROK_CURSOR_SKILLS_ENABLED", "GROK_CURSOR_HOOKS_ENABLED", "FAKE_LOG",
                "FAKE_ACP_MODE", "GROK_HOME")

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="council-fake-"))
        use_fixture_commands(self, self.tmp, ("agy", "gemini", "grok", "claude", "codex"))
        # A fake Grok must never read or log the developer's subscription credentials.
        profile = mock.patch.dict(os.environ, {"HOME": str(self.tmp), "USERPROFILE": str(self.tmp)})
        profile.start()
        self.addCleanup(profile.stop)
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


class StreamingCliTest(FakeCliCase):
    def test_capture_drains_stderr_and_delivers_lines_before_exit(self):
        gate = self.tmp / "continue"
        proc_script = ("import pathlib, sys, time\n"
                       "print('first', flush=True)\n"
                       "sys.stderr.write('x' * 200000)\n"
                       "while not pathlib.Path(sys.argv[1]).exists(): time.sleep(.01)\n"
                       "print('second')\n")
        early = []
        def received(chunk, meta):
            early.append((chunk, meta))
            gate.touch()

        rc, out, err = local_council._run_capture(
            [sys.executable, "-c", proc_script, str(gate)], None, 10, self.tmp, None,
            agent="codex", on_chunk=received)
        self.assertEqual((rc, out, len(err)), (0, "first\nsecond\n", 200000))
        self.assertEqual([piece for piece, _ in early], ["first\n", "second\n"])
        meta = early[-1][1]
        self.assertEqual(meta, dict(agent="codex", step="stdout", chars=len(out), tail=out,
                                    elapsed_ms=meta["elapsed_ms"]))
        self.assertIsInstance(meta["elapsed_ms"], int)

    def test_platform_echo_produces_two_callbacks(self):
        if os.name == "nt":
            argv = ["cmd", "/d", "/c", "echo first&echo second"]
        else:
            argv = [sys.executable, "-c", "print('first'); print('second')"]
        records = []
        result = local_council._run_capture(argv, None, 10, self.tmp, None,
                                            on_chunk=lambda c, m: records.append(c.strip()))
        self.assertEqual(result[0], 0)
        self.assertEqual(records, ["first", "second"])

    def test_cancel_suppresses_later_stdout_callbacks(self):
        canceled = threading.Event()
        chunks = []
        def received(chunk, meta):
            chunks.append(chunk)
            canceled.set()
        _, out, _ = local_council._run_capture(
            [sys.executable, "-c", "print('one');print('two')"], None, 10, self.tmp, None,
            on_chunk=received, cancel_event=canceled)
        self.assertEqual(out, "one\ntwo\n")
        self.assertEqual(chunks, ["one\n"])

    def test_timeout_while_child_ignores_stdin_unregisters_process(self):
        processes = []
        exited = []
        with self.assertRaises(local_council.subprocess.TimeoutExpired):
            local_council._run_capture(
                [sys.executable, "-c", "import time; time.sleep(20)"], "q" * 1000000,
                0.5, self.tmp, None, on_spawn=processes.append, on_exit=exited.append)
        self.assertEqual(exited, processes)
        self.assertIsNotNone(processes[0].poll())

    def test_presets_enable_streaming_and_keep_meeting_permissions(self):
        codex = local_council.CLI_PRESETS["codex"]["cmd"]
        claude = local_council.CLI_PRESETS["claude"]["cmd"]
        self.assertIn("--json", codex)
        self.assertEqual(claude[claude.index("--output-format") + 1], "stream-json")
        for flag in ("--include-partial-messages", "--verbose"):
            self.assertIn(flag, claude)
        for spec in local_council.CLI_PRESETS.values():
            self.assertTrue({"--dangerously-skip-permissions", "--yolo"}.isdisjoint(spec["cmd"]))

    def test_provider_streams_only_answer_text(self):
        codex = [{"type": "item.completed", "item": {"type": "command_execution", "text": "ignore"}},
                 {"type": "item.completed", "item": {"type": "agent_message", "text": "첫 답"}}]
        delta = {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "첫 "}}
        claude = [{"type": "stream_event", "event": delta},
                  {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "답"}},
                  {"type": "result", "result": "첫 답"}]
        for key, events in (("codex", codex), ("claude", claude)):
            with self.subTest(key=key):
                lines = "\n".join(json.dumps(event, ensure_ascii=False) for event in events)
                self.install(key, "#!@PYTHON@\nprint(" + repr(lines) + ")\n")
                chunks = []
                result = local_council.run_one(key, local_council.CLI_PRESETS[key], "q", "", 10,
                                               cwd=self.tmp, on_chunk=lambda c, m: chunks.append((c, m)))
                self.assertEqual(result["output"], "첫 답", result)
                self.assertEqual(chunks[-1][1]["tail"], result["output"])
                self.assertEqual(chunks[-1][1]["chars"], 3)
                self.assertEqual(chunks[0][0], "첫 답" if key == "codex" else "첫 ")

    def test_stream_flag_fallback_once_keeps_model_and_records_step(self):
        for key, flag in (("claude", "--include-partial-messages"), ("codex", "--json")):
            with self.subTest(key=key):
                self.install(key, "#!@PYTHON@\nimport sys\n"
                             f"if {flag!r} in sys.argv:\n"
                             f"    sys.stderr.write(\"unknown option '{flag}'\")\n"
                             "    sys.exit(2)\nprint('plain')\n")
                chunks = []
                with mock.patch("sys.stderr") as stderr:
                    res = local_council.run_one(key, local_council.CLI_PRESETS[key], "q", "", 10,
                                                cwd=self.tmp, on_chunk=lambda c, m: chunks.append(m))
                self.assertEqual(res["output"], "plain", res)
                self.assertTrue(res["model"]["applied"])
                self.assertTrue(any("stream-fallback" in str(call) for call in stderr.write.call_args_list))
                self.assertEqual([m["step"] for m in chunks], ["stream-fallback", "stream-fallback"])

class AgyRoundTripTest(FakeCliCase):
    PROMPT = ("[프로젝트]\nPC 사무실\n\n[안건]\n표지 카피 3안 & 100% 비교\n" + ("가나다라마바사\n" * 900))

    def setUp(self) -> None:
        super().setUp()
        self.install("agy", FAKE_AGY)
        self.install("gemini", FAKE_GEMINI)

    def test_early_deltas_and_final_snapshot_have_exact_character_count(self):
        records = []
        res = local_council.run_one("gemini", local_council.CLI_PRESETS["gemini"], self.PROMPT,
                                    "", 30, cwd=self.tmp, on_chunk=lambda c, m: records.append(m))
        self.assertEqual(res["status"], "ok", res)
        self.assertEqual([m["step"] for m in records], ["step_update", "step_update", "result"])
        self.assertEqual(records[0]["chars"], 5)
        self.assertEqual(records[-1]["chars"], len(self.PROMPT))
        self.assertEqual(records[-1]["tail"], self.PROMPT[-200:])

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
        self.assertEqual(argv[:2], ["--model", "gemini-4-neon"],
                         "agy 는 최상위 모델(gemini-4-neon)로 못박혀야 합니다")
        self.assertEqual(argv[argv.index("--input-format") + 1], "stream-json")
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
        self.assertIn("ARGV:--skip-trust --model gemini-4-neon --output-format text", res["output"])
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


class GrokAcpStdioTest(FakeCliCase):
    """그록 ACP(agent stdio) 왕복 — initialize → authenticate → session/new → session/prompt."""

    PROMPT = "[프로젝트]\nPC 사무실\n\n[안건]\n표지 카피 3안 & 100% 확인\n" + ("가나다라 줄바꿈\n" * 800)
    SCANNER_VARS = ("GROK_CLAUDE_SKILLS_ENABLED", "GROK_CLAUDE_HOOKS_ENABLED",
                    "GROK_CURSOR_SKILLS_ENABLED", "GROK_CURSOR_HOOKS_ENABLED")

    def setUp(self) -> None:
        super().setUp()
        self.install("grok", FAKE_GROK_ACP)
        os.environ["FAKE_ACP_MODE"] = "ok"
        self.work = self.tmp / "work"
        self.work.mkdir()
        (self.work / "note.txt").write_text("파일 읽기 확인\n", encoding="utf-8")

    def run_grok(self, timeout: int = 30, prompt: str | None = None) -> dict:
        return local_council.run_one("grok", local_council.CLI_PRESETS["grok"],
                                     prompt or self.PROMPT, "/tmp/p.md", timeout,
                                     cwd=self.work)

    def rpc_messages(self) -> list[dict]:
        return [local_council.json.loads(line)
                for line in self.read_log(".rpc").splitlines() if line.strip()]

    # ---------------------------------------------------------------- 프리셋·argv
    def test_acp_chunks_reach_callback(self):
        records = []
        res = local_council.run_one("grok", local_council.CLI_PRESETS["grok"], "회의", "", 30,
                                    cwd=self.work, on_chunk=lambda c, m: records.append((c, m)))
        self.assertEqual(res["status"], "ok", res)
        self.assertGreater(len(records), 1)
        self.assertEqual("".join(c for c, _ in records).strip(), res["output"])
        self.assertEqual(records[-1][1]["step"], "agent_message_chunk")

    def test_preset_uses_agent_stdio(self) -> None:
        spec = local_council.CLI_PRESETS["grok"]
        self.assertEqual(spec["cmd"], ["grok", "--no-auto-update", "agent", "--always-approve",
                                       "--model", "grok-4.7", "--reasoning-effort", "high",
                                       "stdio"])
        self.assertEqual(spec.get("protocol"), local_council.ACP_STDIO)
        for gone in ("--prompt-file", "{prompt_file}", "-p", "{prompt}", "--output-format"):
            self.assertNotIn(gone, spec["cmd"], f"폐기된 실행 방식이 남아 있습니다: {gone}")
        self.assertEqual((spec.get("env") or {}).get("GROK_DISABLE_AUTOUPDATER"), "1")
        for key in self.SCANNER_VARS:
            self.assertEqual(spec["env"].get(key), "0", f"{key}=0 이 프리셋에 있어야 합니다")

    def test_no_auto_update_precedes_agent(self) -> None:
        """`--no-auto-update` 는 루트 플래그다. `agent` 뒤에 오면 exit code 2 로 죽는다(PC 실측)."""
        cmd = local_council.CLI_PRESETS["grok"]["cmd"]
        self.assertIn("--no-auto-update", cmd)
        self.assertLess(cmd.index("--no-auto-update"), cmd.index("agent"),
                        "--no-auto-update 는 agent 하위명령 앞에 와야 합니다")
        self.assertEqual(cmd[-1], "stdio")

    def test_resolve_argv_keeps_prompt_off_command_line(self) -> None:
        argv_close = local_council.resolve_argv(local_council.CLI_PRESETS["grok"],
                                                self.PROMPT, "/tmp/p.md", self.work)
        self.assertTrue(argv_close[0].endswith("grok"))
        self.assertEqual(argv_close[1:], ["--no-auto-update", "agent", "--always-approve",
                                         "--model", "grok-4.7", "--reasoning-effort", "high",
                                         "stdio"])
        self.assertNotIn(self.PROMPT, " ".join(argv_close))

    def test_model_and_effort_pin_grok_4_7_high(self) -> None:
        """모델·추론 강도는 사용자 설정(Grok 4.7 high)을 낮추지 않고 그대로 못박는다."""
        cmd = local_council.CLI_PRESETS["grok"]["cmd"]
        for flag, want in (("--model", "grok-4.7"), ("--reasoning-effort", "high")):
            self.assertIn(flag, cmd, f"{flag} 가 프리셋에 있어야 합니다")
            self.assertEqual(cmd[cmd.index(flag) + 1], want)
        self.assertNotIn("GROK_DEFAULT_MODEL", local_council.CLI_PRESETS["grok"]["env"],
                         "모델은 명령줄(--model)로만 지정한다")

    # ---------------------------------------------------------------- 정상 왕복
    def test_round_trip_accumulates_chunks(self) -> None:
        self.assertGreater(len(self.PROMPT), 7000, "7,000자 넘는 긴 프롬프트로 검사해야 합니다")
        res = self.run_grok()
        self.assertEqual(res["status"], "ok", res["error"])
        self.assertEqual(res["output"], self.PROMPT.strip(),
                         "agent_message_chunk 조각이 온전히 이어져야 합니다")

    def test_messages_follow_acp_protocol(self) -> None:
        res = self.run_grok()
        self.assertEqual(res["status"], "ok", res["error"])
        messages = self.rpc_messages()
        self.assertEqual([m.get("method") for m in messages],
                         ["initialize", "authenticate", "session/new", "session/prompt"])

        init = messages[0]["params"]
        self.assertEqual(init.get("protocolVersion"), 1)
        caps = init.get("clientCapabilities") or {}
        self.assertTrue((caps.get("fs") or {}).get("readTextFile"))
        self.assertTrue((caps.get("fs") or {}).get("writeTextFile"))
        self.assertTrue(caps.get("terminal"))

        auth = messages[1]["params"]
        self.assertEqual(auth.get("methodId"), "cached_token", "0원 구독(캐시 토큰)으로 인증해야 합니다")
        self.assertEqual((auth.get("_meta") or {}).get("headless"), True)

        new = messages[2]["params"]
        self.assertEqual(new.get("cwd"), str(self.work))
        self.assertEqual(new.get("mcpServers"), [])
        self.assertEqual((new.get("_meta") or {}).get("yoloMode"), True)

        prompt = messages[3]["params"]
        self.assertEqual(prompt.get("sessionId"), "fake-session-1")
        self.assertEqual(prompt.get("prompt"), [{"type": "text", "text": self.PROMPT}],
                         "프롬프트는 원문 그대로 한 덩이 텍스트로 가야 합니다")

    def test_session_must_confirm_requested_effort_before_prompt(self) -> None:
        os.environ["FAKE_ACP_MODE"] = "wrong_effort"
        res = self.run_grok()
        self.assertEqual(res["status"], "error")
        self.assertEqual(res["acp_step"], "session/new")
        self.assertNotIn("session/prompt", [m.get("method") for m in self.rpc_messages()])

    def test_token_limited_grok_answer_is_flagged_and_preserved(self) -> None:
        client = FAKE_GROK_ACP.replace('"stopReason": "end_turn"', '"stopReason": "max_tokens"')
        self.install("grok", client)
        result = self.run_grok(timeout=8)
        self.assertEqual(result["status"], "error")
        self.assertIn("max_tokens", result["error"])
        self.assertTrue(result["output"])

    def test_partial_text_on_timeout_is_diagnostic_only(self) -> None:
        os.environ["FAKE_ACP_MODE"] = "hang_after_text"
        res = self.run_grok(timeout=2)
        self.assertEqual(res["status"], "timeout")
        self.assertEqual(res["output"], "")
        self.assertIn("3자 수신", res["error"])

    def test_env_vars_reach_the_process(self) -> None:
        res = self.run_grok()
        self.assertEqual(res["status"], "ok", res["error"])
        envs = local_council.json.loads(self.read_log(".envs"))
        self.assertEqual(envs.get("GROK_DISABLE_AUTOUPDATER"), "1")
        for key in self.SCANNER_VARS:
            self.assertEqual(envs.get(key), "0", f"{key}=0 이 실행 환경에 전달돼야 합니다")
        argv = local_council.json.loads(self.read_log(".argv"))
        self.assertEqual(argv[:2], ["--no-auto-update", "agent"],
                         "루트 플래그(--no-auto-update)가 agent 앞에 와야 한다")

    def test_user_env_value_wins_for_scanners(self) -> None:
        os.environ["GROK_CLAUDE_SKILLS_ENABLED"] = "1"
        res = self.run_grok()
        self.assertEqual(res["status"], "ok", res["error"])
        envs = local_council.json.loads(self.read_log(".envs"))
        self.assertEqual(envs.get("GROK_CLAUDE_SKILLS_ENABLED"), "1",
                         "사용자가 직접 정한 값은 덮어쓰지 않는다(setdefault)")

    def test_process_ends_after_answer(self) -> None:
        res = self.run_grok()
        self.assertEqual(res["status"], "ok", res["error"])
        self.assertEqual(self.read_log(".exit").strip(), "eof",
                         "stdin 을 닫아 프로세스가 스스로 끝나야 합니다(좀비 금지)")

    # ---------------------------------------------------------------- 자식 요청 응답
    def test_answers_fs_and_permission_requests(self) -> None:
        os.environ["FAKE_ACP_MODE"] = "tooling"
        res = self.run_grok()
        self.assertEqual(res["status"], "ok", res["error"])
        self.assertTrue(res["output"].startswith("[file:파일 읽기 확인|perm:yes]"), res["output"][:120])
        perm = local_council.json.loads(self.read_log(".permreply"))
        self.assertEqual(perm["result"]["outcome"],
                         {"outcome": "selected", "optionId": "yes"},
                         "권한 요청에는 허용 옵션으로 답해야 합니다")

    # ---------------------------------------------------------------- 실패 단계
    def test_missing_cached_token_shows_login_hint(self) -> None:
        os.environ["FAKE_ACP_MODE"] = "no_cached_token"
        res = self.run_grok()
        self.assertEqual(res["status"], "error")
        self.assertIn("cached_token", res["error"])
        self.assertIn("grok login", res["error"])
        self.assertIn("로그인", res["error"])
        self.assertNotIn("authenticate", [m.get("method") for m in self.rpc_messages()],
                         "cached_token 이 없으면 다른 인증(과금 키)으로 넘어가지 않는다")

    def test_initialize_timeout_reports_step_and_stderr(self) -> None:
        os.environ["FAKE_ACP_MODE"] = "slow_initialize"
        res = self.run_grok(timeout=1)
        self.assertEqual(res["status"], "timeout")
        self.assertIn("step=initialize", res["error"])
        self.assertIn("loading extensions", res["error"], "stderr 마지막 줄이 오류에 있어야 합니다")

    def test_non_json_stdout_is_shown_in_error(self) -> None:
        """initialize 응답이 JSON 이 아니면 그 줄을 오류에 보여 줘야 진단이 된다."""
        os.environ["FAKE_ACP_MODE"] = "banner_hang"
        res = self.run_grok(timeout=1)
        self.assertEqual(res["status"], "timeout")
        self.assertIn("step=initialize", res["error"])
        self.assertIn("grok agent 1.0.100 ready", res["error"])

    def test_prompt_timeout_reports_step_and_stderr(self) -> None:
        os.environ["FAKE_ACP_MODE"] = "hang_prompt"
        res = self.run_grok(timeout=2)
        self.assertEqual(res["status"], "timeout")
        self.assertIn("step=session/prompt", res["error"])
        self.assertIn("waiting on model stream", res["error"])

    def test_prompt_error_reports_step(self) -> None:
        os.environ["FAKE_ACP_MODE"] = "error_prompt"
        res = self.run_grok()
        self.assertEqual(res["status"], "error")
        self.assertIn("step=session/prompt", res["error"])
        self.assertIn("model overloaded", res["error"])

    def test_no_chunks_is_empty(self) -> None:
        os.environ["FAKE_ACP_MODE"] = "no_text"
        res = self.run_grok()
        self.assertEqual(res["status"], "empty")


class GrokIsolatedHomeTest(FakeCliCase):
    """그록 ACP 는 `auth.json` 만 복사한 임시 GROK_HOME 에서 돈다.

    PC의 `~/.grok` 에는 MCP 서버·플러그인·훅이 깔려 있고, MCP 하나가 인증을 요구하며 죽으면
    그록이 session/prompt 에서 멈춘다(2026-12-04 PC: AuthRequired → Transport channel closed,
    242초 타임아웃). 같은 PC에서 훅·MCP·플러그인이 0개인 임시 프로필 + `auth.json` 재사용은
    2.76초에 답했다. 그래서 회의 실행은 인증 파일만 복사한 격리 홈을 쓴다.
    """

    PROMPT = "[프로젝트]\nPC 사무실\n\n[안건]\n격리 GROK_HOME 확인"
    BLOCKED = ("mcp", "mcp.json", "plugins", "hooks", "config.toml", "skills")

    def setUp(self) -> None:
        super().setUp()
        self.install("grok", FAKE_GROK_ACP)
        os.environ["FAKE_ACP_MODE"] = "ok"
        self.work = self.tmp / "work"
        self.work.mkdir()
        self.home = self.tmp / "home"
        self.grok_dir = self.home / ".grok"
        self.grok_dir.mkdir(parents=True)
        self.old_home = {key: os.environ.get(key) for key in ("HOME", "USERPROFILE")}
        os.environ["HOME"] = str(self.home)
        os.environ["USERPROFILE"] = str(self.home)
        self.addCleanup(self.restore_home)

    def restore_home(self) -> None:
        for key, value in self.old_home.items():
            os.environ.pop(key, None)
            if value is not None:
                os.environ[key] = value

    def write_source_home(self, auth: bool = True) -> None:
        """실제 PC의 `~/.grok` 처럼 인증 파일 + MCP·플러그인·훅·설정을 둔다."""
        if auth:
            (self.grok_dir / "auth.json").write_text('{"token": "cached-token-0won"}',
                                                    encoding="utf-8")
        (self.grok_dir / "mcp.json").write_text('{"servers": {"tuesbelle": {}}}', encoding="utf-8")
        (self.grok_dir / "config.toml").write_text("model = 'grok-4.7'\n", encoding="utf-8")
        for name in ("mcp", "plugins", "hooks", "skills"):
            folder = self.grok_dir / name
            folder.mkdir()
            (folder / "leftover.txt").write_text(name, encoding="utf-8")

    def run_grok(self) -> dict:
        return local_council.run_one("grok", local_council.CLI_PRESETS["grok"],
                                     self.PROMPT, "/tmp/p.md", 30, cwd=self.work)

    def child_home(self) -> dict:
        raw = self.read_log(".grokhome")
        self.assertTrue(raw.strip(), "가짜 그록이 GROK_HOME 을 기록하지 않았습니다")
        return local_council.json.loads(raw)

    def test_auth_json_only_is_copied_into_temp_home(self) -> None:
        self.write_source_home()
        res = self.run_grok()
        self.assertEqual(res["status"], "ok", res["error"])
        home = self.child_home()
        self.assertNotEqual(home["path"], str(self.grok_dir), "원본 ~/.grok 을 그대로 쓰면 안 됩니다")
        self.assertTrue(Path(home["path"]).parent.name.startswith(local_council.ACP_GROK_HOME_PREFIX))
        self.assertEqual(home["entries"], ["auth.json"],
                         "격리 홈에는 auth.json 만 있어야 합니다")
        self.assertEqual(home["auth"], '{"token": "cached-token-0won"}',
                         "구독 로그인(auth.json) 내용이 그대로 복사돼야 합니다")
        self.assertEqual(res["grok_home"], {"isolated": True, "reason": "auth_only"})

    def test_compatibility_profile_is_disposable_and_subscription_only(self) -> None:
        self.write_source_home()
        base = {**os.environ, "XAI_API_KEY": "fixture-only", "xai_api_key": "fixture-lowercase"}
        with local_council.grok_isolated_home(base) as (env, info):
            self.assertTrue(info["isolated"])
            profile = Path(env["USERPROFILE"])
            self.assertNotEqual(profile, self.home)
            self.assertEqual(Path(env["HOME"]), profile)
            self.assertTrue(profile.is_dir())
            self.assertNotIn("XAI_API_KEY", env)
            self.assertNotIn("xai_api_key", env)
            self.assertTrue((Path(env["GROK_HOME"]) / "auth.json").is_file())
        self.assertFalse(profile.exists())
        self.assertEqual(base["USERPROFILE"], str(self.home))

    def test_mcp_plugins_hooks_config_skills_are_not_copied(self) -> None:
        self.write_source_home()
        res = self.run_grok()
        self.assertEqual(res["status"], "ok", res["error"])
        entries = self.child_home()["entries"]
        for blocked in self.BLOCKED:
            self.assertNotIn(blocked, entries, f"{blocked} 는 격리 홈으로 복사되면 안 됩니다")
            self.assertNotIn(blocked + "/", entries)

    def test_temp_home_is_deleted_after_success(self) -> None:
        self.write_source_home()
        res = self.run_grok()
        self.assertEqual(res["status"], "ok", res["error"])
        self.assertFalse(Path(self.child_home()["path"]).exists(),
                         "회의가 끝나면 임시 GROK_HOME 은 지워져야 합니다")

    def test_temp_home_is_deleted_after_failure(self) -> None:
        self.write_source_home()
        os.environ["FAKE_ACP_MODE"] = "no_cached_token"
        res = self.run_grok()
        self.assertEqual(res["status"], "error")
        self.assertFalse(Path(self.child_home()["path"]).exists(),
                         "실패해도 finally 로 임시 GROK_HOME 을 지워야 합니다")

    def test_user_grok_home_is_respected(self) -> None:
        custom = self.tmp / "my-grok"
        custom.mkdir()
        (custom / "auth.json").write_text("{}", encoding="utf-8")
        os.environ["GROK_HOME"] = str(custom)
        res = self.run_grok()
        self.assertEqual(res["status"], "ok", res["error"])
        self.assertEqual(self.child_home()["path"], str(custom),
                         "사용자가 직접 정한 GROK_HOME 은 덮어쓰지 않습니다")
        self.assertEqual(res.get("grok_home", {}).get("isolated"), False)

    def test_missing_auth_json_falls_back_without_failing(self) -> None:
        """Windows 자격 증명 관리자처럼 auth.json 이 없어도 실패시키지 않고 예전처럼 돈다."""
        self.write_source_home(auth=False)
        res = self.run_grok()
        self.assertEqual(res["status"], "ok", res["error"])
        envs = local_council.json.loads(self.read_log(".envs"))
        self.assertEqual(envs.get("GROK_HOME"), "unset",
                         "복사할 auth.json 이 없으면 기본 GROK_HOME 으로 진행합니다")
        self.assertEqual(res.get("grok_home", {}).get("reason"), "no_auth_json")

    def test_source_grok_dir_is_read_only(self) -> None:
        self.write_source_home()
        before = {p.relative_to(self.grok_dir): p.read_bytes()
                  for p in self.grok_dir.rglob("*") if p.is_file()}
        res = self.run_grok()
        self.assertEqual(res["status"], "ok", res["error"])
        after = {p.relative_to(self.grok_dir): p.read_bytes()
                 for p in self.grok_dir.rglob("*") if p.is_file()}
        self.assertEqual(before, after, "사용자의 ~/.grok 은 읽기만 해야 합니다")


class OtherCliUntouchedTest(unittest.TestCase):
    """codex·claude 동작은 이번 패치로 바뀌지 않아야 한다."""

    def test_codex_stdin_prompt(self) -> None:
        cmd = local_council.CLI_PRESETS["codex"]["cmd"]
        self.assertEqual(cmd[0], "codex")
        self.assertIn("exec", cmd)
        self.assertTrue(local_council.CLI_PRESETS["codex"].get("prompt_stdin"))

    def test_claude_sends_long_prompt_over_stdin(self) -> None:
        cmd = local_council.CLI_PRESETS["claude"]["cmd"]
        self.assertEqual(cmd[:2], ["claude", "-p"])
        self.assertNotIn("{prompt}", cmd)
        prompt = "긴 안건\n" * 9000
        self.assertEqual(local_council.build_stdin_text(local_council.CLI_PRESETS["claude"], prompt), prompt)
        self.assertNotIn("fallback", local_council.CLI_PRESETS["claude"])

    def test_gemini_slot_key_and_label_stay(self) -> None:
        self.assertIn("gemini", local_council.ORDER)
        self.assertEqual(local_council.CLI_PRESETS["gemini"]["label"], "제미나이")


# `--model` 을 모르는 CLI(예전 버전)를 홉내한다. 첫 호출은 거부, 모델 인자가 없으면 답한다.
FAKE_MODEL_PICKY = """#!@PYTHON@
import json, os, sys

args = sys.argv[1:]
log = os.environ.get("FAKE_LOG", "")
with open(log + ".calls", "a", encoding="utf-8") as fh:
    fh.write(json.dumps(args, ensure_ascii=False) + "\\n")
sys.stdin.read()
if "--model" in args:
    sys.stderr.write("error: unexpected argument '--model' found\\n")
    sys.exit(2)
print("기본 모델로 답했습니다")
"""


class TopModelPinTest(FakeCliCase):
    """2026-12-03 회장 결정 — 간부 회의는 각 AI 최상위 모델로만 돈다.

    예전에는 그록만 `--model` 이 박혀 있고 코덱스·클로드·제미나이는 CLI 기본값(계정 기본
    모델)으로 떨어졌다. 네 CLI 모두 `--model` 로 못박혔는지, PC의 CLI 가 모델을 모를 때
    서버가 죽지 않고 한 번만 기본값으로 물러나는지 고정한다.
    """

    EXPECTED = {
        "codex": ("--model", "gpt-6.3-astra"),
        "claude": ("--model", "claude-fable-5-2"),
        "gemini": ("--model", "gemini-4-neon"),
        "grok": ("--model", "grok-4.7"),
    }

    def test_every_cli_pins_top_model(self) -> None:
        for key, (flag, model) in self.EXPECTED.items():
            spec = local_council.CLI_PRESETS[key]
            self.assertEqual(spec.get("model_id"), model, f"{key} 최상위 모델이 틀렸습니다")
            self.assertIn(flag, spec["cmd"], f"{key} 에 {flag} 가 있어야 합니다")
            self.assertEqual(spec["cmd"][spec["cmd"].index(flag) + 1], model)

    def test_model_arguments_keep_positional_last(self) -> None:
        codex = local_council.CLI_PRESETS["codex"]["cmd"]
        self.assertEqual(codex[-1], "-", "codex 는 표준입력 표시 `-` 가 마지막이어야 합니다")
        self.assertLess(codex.index("--model"), codex.index("-"))
        self.assertIn('model_reasoning_effort="high"', codex, "추론 강도 high 도 같이 못박습니다")
        grok = local_council.CLI_PRESETS["grok"]["cmd"]
        self.assertEqual(grok[-1], "stdio")
        self.assertLess(grok.index("--model"), grok.index("stdio"))
        self.assertLess(grok.index("agent"), grok.index("--model"))

    def test_env_override_changes_model(self) -> None:
        import argparse
        with mock.patch.dict(os.environ, {"COUNCIL_CLAUDE_MODEL": "claude-opus-5-5"}):
            presets = local_council.load_config(argparse.Namespace(config=None))
        cmd = presets["claude"]["cmd"]
        self.assertEqual(cmd[cmd.index("--model") + 1], "claude-opus-5-5")
        self.assertEqual(presets["claude"]["model_id"], "claude-opus-5-5")
        # 다른 CLI 는 그대로
        self.assertEqual(presets["codex"]["model_id"], "gpt-6.3-astra")

    def test_codex_env_override_keeps_reasoning_effort(self) -> None:
        import argparse
        with mock.patch.object(local_council, "REPO_ROOT", self.tmp), mock.patch.dict(
            os.environ, {"COUNCIL_CODEX_MODEL": "gpt-6-sol"}
        ):
            spec = local_council.load_config(argparse.Namespace(config=None))["codex"]
        cmd = spec["cmd"]
        self.assertEqual(spec["model_id"], "gpt-6-sol")
        self.assertEqual(cmd[cmd.index("--model") + 1], "gpt-6-sol")
        self.assertIn('model_reasoning_effort="high"', cmd)

    def test_config_file_model_is_kept(self) -> None:
        import argparse, json as _json
        path = self.tmp / "council.config.json"
        path.write_text(_json.dumps({"codex": {"cmd": ["codex", "exec", "--model",
                                                        "gpt-6-sol", "-"]}}), encoding="utf-8")
        presets = local_council.load_config(argparse.Namespace(config=str(path)))
        self.assertEqual(presets["codex"]["model_id"], "gpt-6-sol",
                         "council.config.json 에 직접 쓴 모델을 건드리면 안 됩니다")
        self.assertEqual(presets["codex"]["cmd"][presets["codex"]["cmd"].index("--model") + 1],
                         "gpt-6-sol")

    def test_cmd_without_model_strips_flag_and_effort(self) -> None:
        stripped = local_council.cmd_without_model(local_council.CLI_PRESETS["codex"]["cmd"])
        self.assertNotIn("--model", stripped)
        self.assertNotIn("gpt-6.3-astra", stripped)
        self.assertFalse(any(str(t).startswith("model_reasoning_effort=") for t in stripped))
        self.assertEqual(stripped[-1], "-")

    def test_codex_rejection_does_not_retry_with_a_default_model(self):
        for execute in (False, True):
            spec = local_council.CLI_PRESETS["codex"]
            if execute:
                spec = local_council.exec_spec("codex", spec)
            self.assertIn("gpt-6.3-astra", spec["cmd"])
            self.assertIn('model_reasoning_effort="high"', spec["cmd"])
            with mock.patch.object(local_council, "run_cli", return_value={
                    "status": "error", "error": "unknown model", "seconds": 1}) as run:
                result = local_council.run_one("codex", spec, "fixture", "", 30, model_fallback=True)
                self.assertTrue(result["model"]["rejected"])
                self.assertFalse(result["model"]["applied"])
                run.assert_called_once()

    def test_rejected_model_falls_back_once_and_keeps_server_alive(self) -> None:
        self.install("claude", FAKE_MODEL_PICKY)
        res = local_council.run_one("claude", local_council.CLI_PRESETS["claude"],
                                    "안건", "/tmp/p.md", 30, cwd=self.tmp)
        self.assertEqual(res["status"], "ok", res["error"])
        self.assertEqual(res["output"], "기본 모델로 답했습니다")
        model = res["model"]
        self.assertEqual(model["requested"], "claude-fable-5-2")
        self.assertFalse(model["applied"], "거부되면 applied=false 로 남겨야 합니다")
        self.assertEqual(model["fallback"], "cli_default")
        self.assertIn("unexpected argument", model["reason"])
        self.assertIn("기본 모델", res.get("model_note", ""))
        calls = [local_council.json.loads(line) for line in self.read_log(".calls").splitlines()
                 if line.strip()]
        self.assertEqual(len(calls), 2, "모델 거부 시 정확히 한 번만 다시 돌립니다")
        self.assertIn("--model", calls[0])
        self.assertNotIn("--model", calls[1], "두 번째 호출은 모델 인자 없이 돌아야 합니다")

    def test_no_fallback_when_disabled(self) -> None:
        self.install("claude", FAKE_MODEL_PICKY)
        with mock.patch.dict(os.environ, {local_council.MODEL_FALLBACK_ENV: "0"}):
            res = local_council.run_one("claude", local_council.CLI_PRESETS["claude"],
                                        "안건", "/tmp/p.md", 30, cwd=self.tmp)
        self.assertEqual(res["status"], "error")
        self.assertIn("unexpected argument", res["error"])
        calls = [line for line in self.read_log(".calls").splitlines() if line.strip()]
        self.assertEqual(len(calls), 1, "폴백을 끄면 한 번만 돌아야 합니다")

    def test_long_running_failure_is_not_a_model_rejection(self) -> None:
        flag, reason = local_council.model_rejection(
            {"status": "error", "error": "unexpected argument '--model'", "seconds": 400})
        self.assertFalse(flag, "오래 걸린 실패는 모델 문제로 보지 않습니다")
        self.assertFalse(local_council.model_rejection(
            {"status": "ok", "error": "", "seconds": 3})[0])
        self.assertFalse(local_council.model_rejection(
            {"status": "canceled", "error": "unexpected argument", "seconds": 1})[0])


class OrchestrationHeaderTest(unittest.TestCase):
    """지휘자-직원 분리 원칙이 프롬프트 머리말과 AGENTS.md 에 명시돼야 한다."""

    def test_header_carries_orchestration_rules(self) -> None:
        header = local_council.build_header("2권 표지 3안", project="KDP")
        self.assertIn("[운영 원칙", header)
        self.assertIn("서브에이전트", header)
        self.assertIn("역할 배정", header)
        self.assertIn("[안건]\n2권 표지 3안", header)

    def test_no_orchestration_flag_removes_block(self) -> None:
        header = local_council.build_header("안건", orchestration=False)
        self.assertNotIn("[운영 원칙", header)
        self.assertIn("[안건]\n안건", header)

    def test_agents_md_documents_the_rule(self) -> None:
        body = (local_council.REPO_ROOT / "AGENTS.md").read_text(encoding="utf-8")
        decision = (local_council.REPO_ROOT / "docs/04-decisions/2026-12-16-president-bridge-codex-model.md")
        current = decision.read_text(encoding="utf-8")
        self.assertIn(local_council.TOP_MODEL_IDS["codex"], current)
        self.assertIn('model_reasoning_effort="high"', current)
        for needle in ("지휘자", "서브에이전트", "gpt-6.3-astra", "claude-fable-5-2",
                       "gemini-4-neon", "grok-4.7"):
            self.assertIn(needle, body, f"AGENTS.md 에 {needle} 가 필요합니다")

    def test_minutes_show_model_column_and_fallback(self) -> None:
        import tempfile
        results = [{"key": "claude", "label": "클로드", "status": "ok", "output": "답",
                    "error": "", "seconds": 3.0,
                    "model": {"requested": "claude-fable-5-2", "applied": False,
                              "fallback": "cli_default", "reason": "unexpected argument"}}]
        with tempfile.TemporaryDirectory() as tmp:
            path = local_council.write_minutes("안건", results, Path(tmp), "slug", [], "테스트")
            body = path.read_text(encoding="utf-8")
        self.assertIn("| CLI | 모델 | 상태 |", body)
        self.assertIn("claude-fable-5-2", body)
        self.assertIn("모델 폴백:", body)


class ExecPermissionTest(FakeCliCase):
    """`/exec`(실행 위임)만 도구 권한을 여는지 — 회의 프리셋은 그대로인지.

    형들이 인스타·스레드에 직접 올리려면 파일 쓰기·`node`(Playwright) 실행이 되어야 한다.
    브리지는 단건 지시(/exec)에만 exec_spec() 사본을 넘기므로, 여기서는 (1) 원본 회의
    프리셋이 읽기전용 그대로인지 (2) 사본에만 실행 플래그가 붙는지 (3) 사용자가 통째로
    바꾼 cmd 를 망가뜨리지 않는지를 고정한다.
    """

    def test_meeting_presets_stay_read_only(self) -> None:
        codex = local_council.CLI_PRESETS["codex"]["cmd"]
        self.assertIn("--sandbox", codex)
        self.assertEqual(codex[codex.index("--sandbox") + 1], "read-only",
                         "회의 프리셋은 읽기전용이어야 합니다")
        for key in ("claude", "gemini"):
            cmd = local_council.CLI_PRESETS[key]["cmd"]
            self.assertNotIn("--dangerously-skip-permissions", cmd,
                             f"{key} 회의 프리셋에 승인무시 플래그가 새면 안 됩니다")
            fallback = (local_council.CLI_PRESETS[key].get("fallback") or {}).get("cmd") or []
            self.assertNotIn("--yolo", fallback)

    def test_codex_exec_swaps_sandbox_and_keeps_the_rest(self) -> None:
        preset = local_council.CLI_PRESETS["codex"]
        before = copy.deepcopy(preset)
        spec = local_council.exec_spec("codex", preset)
        cmd = spec["cmd"]
        self.assertEqual(cmd[cmd.index("--sandbox") + 1], "danger-full-access")
        self.assertIn("--skip-git-repo-check", cmd)
        self.assertEqual(cmd[-1], "-", "표준입력 표시 `-` 는 마지막이어야 합니다")
        self.assertEqual(cmd[cmd.index("--model") + 1], "gpt-6.3-astra")
        self.assertIn('model_reasoning_effort="high"', cmd)
        self.assertEqual(preset, before, "실행용 사본이 원본 회의 프리셋을 바꾸면 안 됩니다")
        self.assertTrue(spec["exec_permissions"])
        self.assertIn("--sandbox danger-full-access", spec["exec_flags"])

    def test_claude_exec_adds_skip_permissions(self) -> None:
        preset = local_council.CLI_PRESETS["claude"]
        before = copy.deepcopy(preset)
        spec = local_council.exec_spec("claude", preset)
        self.assertIn("--dangerously-skip-permissions", spec["cmd"])
        self.assertEqual(spec["cmd"][-1], "--dangerously-skip-permissions")
        self.assertEqual(preset, before)
        # 사본은 두 번 만들어도 같은 결과여야 한다(플래그 중복 없음)
        again = local_council.exec_spec("claude", preset)
        self.assertEqual(again["cmd"].count("--dangerously-skip-permissions"), 1)

    def test_gemini_exec_flags_agy_and_legacy_fallback(self) -> None:
        preset = local_council.CLI_PRESETS["gemini"]
        before = copy.deepcopy(preset)
        spec = local_council.exec_spec("gemini", preset)
        self.assertIn("--dangerously-skip-permissions", spec["cmd"])
        self.assertEqual(spec["cmd"][:3], ["agy", "--model", "gemini-4-neon"],
                         "agy 는 최상위 모델로 못박은 순서를 유지해야 합니다")
        self.assertIn("--yolo", spec["fallback"]["cmd"],
                      "예전 gemini CLI 로 폴백하면 --yolo 가 붙어야 합니다")
        self.assertEqual(preset, before, "/exec 사본이 회의 프리셋을 바꾸면 안 됩니다")
        # 이 PC 에 agy 가 있으면 실행 argv 에도 플래그가 붙는다
        self.install("agy", FAKE_AGY)
        self.install("gemini", FAKE_GEMINI)
        argv = local_council.resolve_argv(spec, "안건", "/tmp/p.md")
        self.assertTrue(argv[0].endswith("agy"))
        self.assertIn("--dangerously-skip-permissions", argv)
        # agy 가 없어 예전 gemini CLI 로 폴백해도 --yolo 로 열린다
        (self.tmp / "agy").unlink()
        fallback_argv = local_council.resolve_argv(spec, "안건", "/tmp/p.md")
        self.assertTrue(fallback_argv[0].endswith("gemini"))
        self.assertIn("--yolo", fallback_argv)

    def test_custom_config_cmd_is_not_damaged(self) -> None:
        custom = {"label": "클로드", "cmd": ["claude", "-p", "--output-format", "text"],
                  "prompt_stdin": True, "model_id": "", "timeout": 60}
        spec = local_council.exec_spec("claude", custom)
        self.assertEqual(spec["cmd"], ["claude", "-p", "--output-format", "text",
                                       "--dangerously-skip-permissions"])
        codex_custom = {"label": "코덱스", "cmd": ["codex", "exec", "-"], "prompt_stdin": True}
        kept = local_council.exec_spec("codex", codex_custom)
        self.assertEqual(kept["cmd"], ["codex", "exec", "-"],
                         "사용자가 직접 지정한 cmd 에 없는 플래그를 끼워 넣으면 안 됩니다")

    def test_grok_exec_needs_no_flag_but_marks_permissions(self) -> None:
        preset = local_council.CLI_PRESETS["grok"]
        spec = local_council.exec_spec("grok", preset)
        self.assertEqual(spec["cmd"], preset["cmd"], "그록은 --always-approve 로 이미 승인 없이 돕니다")
        self.assertTrue(spec["exec_permissions"], "실행 모드 표시는 남아야 합니다(터미널 개방 조건)")

    def test_health_summary_lists_flags(self) -> None:
        summary = local_council.exec_permission_summary()
        self.assertEqual(summary["codex"], ["--sandbox danger-full-access"])
        self.assertIn("--dangerously-skip-permissions", summary["claude"])
        self.assertIn("fallback:--yolo", summary["gemini"])
        self.assertEqual(summary["grok"], ["acp terminal"])


class ExecTerminalTest(FakeCliCase):
    """그록의 셸 실행 — 회의에서는 막고, /exec 에서만 터미널을 열어 준다."""

    PROMPT = "[안건]\n터미널 확인"

    def setUp(self) -> None:
        super().setUp()
        self.install("grok", FAKE_GROK_ACP)
        os.environ["FAKE_ACP_MODE"] = "terminal"
        self.work = self.tmp / "work"
        self.work.mkdir()

    def run_grok(self, spec: dict) -> dict:
        return local_council.run_one("grok", spec, self.PROMPT, "/tmp/p.md", 60, cwd=self.work)

    def test_meeting_refuses_terminal(self) -> None:
        res = self.run_grok(local_council.CLI_PRESETS["grok"])
        self.assertEqual(res["status"], "ok", res["error"])
        self.assertIn("create-error:-32601", res["output"],
                      "회의 모드에서는 터미널 요청을 거절해야 합니다")
        self.assertIn("회의 모드", self.read_log(".toolreply"))

    def test_exec_mode_runs_the_command(self) -> None:
        res = self.run_grok(local_council.exec_spec("grok", local_council.CLI_PRESETS["grok"]))
        self.assertEqual(res["status"], "ok", res["error"])
        self.assertIn("터미널 실행 확인", res["output"],
                      "실행 모드에서는 고록이 실제 셸 출력을 받아야 합니다")
        self.assertIn("exit=0", res["output"])
        self.assertIn('"terminalId"', self.read_log(".toolreply"))

    def test_exec_mode_passes_list_environment_to_child(self) -> None:
        os.environ["FAKE_ACP_MODE"] = "terminal_env"
        res = self.run_grok(local_council.exec_spec("grok", local_council.CLI_PRESETS["grok"]))
        self.assertEqual(res["status"], "ok", res["error"])
        self.assertIn("[terminal:terminal-env-ok|exit=0]", res["output"])

    def test_terminal_cwd_outside_workdir_is_rejected(self) -> None:
        # 작업 폴더 밖 cwd 로 명령을 돌리려 하면 오류로 답해야 한다(파일 접근과 같은 경계)
        outside = self.tmp / "outside"
        outside.mkdir()
        client = local_council._AcpProcess([sys.executable, "-c", "pass"], self.work, None,
                                           allow_terminal=True)
        try:
            replies = []
            client.respond = lambda rid, result: replies.append(("ok", result))
            client.respond_error = lambda rid, code, msg: replies.append(("error", code, msg))
            client.answer_client_request(
                {"jsonrpc": "2.0", "id": 7, "method": "terminal/create",
                 "params": {"command": sys.executable, "args": ["-c", "print(1)"],
                            "cwd": str(outside)}})
            self.assertEqual(replies[0][0], "error")
            self.assertIn("-32000", str(replies[0][1]))
        finally:
            client.close(force=True)


if __name__ == "__main__":
    unittest.main()
