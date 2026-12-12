"""사무실 작업 한 건을 순차 회의 러너 하나와 연결한다."""
from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import local_council
import office_board


SUCCESS = ("consensus", "handoff", "degraded")
NAMES = {"codex": "덱스형", "claude": "로두형", "gemini": "나이형", "grok": "그록"}
TEXT_TURN = re.compile(r"^\[R\d+ \d+/\d+\]\s*(\S+)")
TOKEN_ENV = "COUNCIL_BOARD_TOKEN"


class InputError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


@dataclass
class Loop:
    runner: Path
    topic: str
    mode: str
    participants: list[str]
    rounds: int
    turn_timeout: int
    tools_profile: str
    board_id: str
    board_title: str
    start: str

    def argv(self, job, port):
        args = [sys.executable, "-X", "utf8", str(self.runner), "run", "--json",
                "--stream-events", "--board-final", "always", "--mode", self.mode, "--participants",
                ",".join(self.participants), "--max-rounds", str(self.rounds), "--turn-timeout",
                str(self.turn_timeout), "--meeting-timeout", str(max(120, job["timeout"] - 30)),
                "--tools-profile", self.tools_profile, "--artifacts", job["artifacts"],
                "--board-url", f"http://127.0.0.1:{port}", "--board-token-env", TOKEN_ENV]
        for flag, value in [("--topic", self.topic), ("--board-id", self.board_id),
                            ("--board-title", self.board_title), ("--start", self.start)]:
            if value.startswith("-"):
                args.append(f"{flag}={value}")
            elif value:
                args.extend([flag, value])
        return args


def validate(data, max_topic, token):
    def text(key, code, limit):
        value = data.get(key)
        if not isinstance(value, str) or not value.strip():
            raise InputError(code, f"'{key}'에 문자열을 넣어 주세요.")
        if len(value) > limit:
            raise InputError("topic_too_long" if key == "topic" else code,
                             f"'{key}'은 {limit:,}자 이하여야 합니다.")
        if "\x00" in value or re.search(r"[\ud800-\udfff]", value) or (token and token in value):
            raise InputError(code, f"'{key}'에 사용할 수 없는 값이 있습니다.")
        return value.strip()

    def integer(key, code, default, minimum, maximum):
        value = data.get(key, default)
        if type(value) is not int or not minimum <= value <= maximum:
            raise InputError(code, f"'{key}'은 {minimum}~{maximum} 사이 정수여야 합니다.")
        return value

    topic = text("topic", "topic_required", max_topic)
    mode = data.get("mode", "council")
    if mode not in ("relay", "council", "hybrid"):
        raise InputError("bad_mode", "'mode'는 relay, council, hybrid 중 하나여야 합니다.")
    participants = data.get("participants", list(NAMES))
    if (not isinstance(participants, list) or not 2 <= len(participants) <= 4
            or not all(isinstance(key, str) and key in NAMES for key in participants)
            or len(set(participants)) != len(participants)):
        raise InputError("bad_participants", "'participants'에는 서로 다른 CLI 이름 2~4개를 넣어 주세요.")
    rounds = integer("max_rounds", "bad_rounds", 5, 1, 12)
    turn_timeout = integer("turn_timeout", "bad_turn_timeout", 300, 60, 600)
    integer("timeout", "bad_timeout", 900, 120, 900)
    profile = data.get("tools_profile", "read")
    if profile not in ("read", "write"):
        raise InputError("bad_tools_profile", "'tools_profile'은 read 또는 write여야 합니다.")
    if "start" in data and data["start"] not in participants:
        raise InputError("bad_start", "'start'에는 참가자 중 한 명을 지정해 주세요.")
    board_id = text("board_id", "bad_board", 200) if "board_id" in data else ""
    if board_id and "board_title" in data:
        raise InputError("bad_board_title", "기존 안건을 지정하면 새 안건 제목은 생략해 주세요.")
    title = "" if board_id else topic[:office_board.MAX_TITLE_CHARS]
    if "board_title" in data:
        title = text("board_title", "bad_board_title", office_board.MAX_TITLE_CHARS)
    default = Path.home() / ".agents/skills/council-loop/scripts/council_runner.py"
    runner = Path(os.environ.get("COUNCIL_LOOP_RUNNER") or default).absolute()
    return Loop(runner, topic, mode, list(participants), rounds, turn_timeout, profile,
                board_id, title, data.get("start", ""))


def _text(value, token, limit=200):
    if not isinstance(value, str):
        return ""
    if token:
        value = value.replace(token, "[가림]")
    return value[:limit].encode("utf-8", "replace").decode("utf-8")


def _number(value):
    return value if type(value) in (float, int) and 0 <= value <= 10**10 else 0


def progress(line, loop, token):
    """최종 JSON·진단 로그는 게시하지 않고 발언과 게시 상태만 화면으로 보낸다."""
    try:
        record = json.loads(line)
    except (ValueError, RecursionError):
        match = TEXT_TURN.match(line)
        if not match:
            return None
        key = next((k for k in loop.participants if match[1] in (k, NAMES[k])), "mungchi")
        return {"agent": key, "step": "turn_end", "status": "ok", "chars": 0, "seconds": 0,
                "tail": _text(line.strip(), token)}
    if not isinstance(record, dict):
        return None
    step = record.get("event")
    key = record.get("speaker")
    if step in ("turn_start", "turn_end") and key in loop.participants:
        target = _text(record.get("next_target"), token, 24)
        direction = f" → {NAMES.get(target, target)}" if target else ""
        round_no, turn_no = _number(record.get("round")), _number(record.get("turn"))
        limit = min(40, loop.rounds * len(loop.participants))
        head = f"[R{round_no} {turn_no}/{limit}] {NAMES[key]}"
        detail = _text(record.get("summary"), token)
        status = record.get("status", "ok")
        return {"agent": key, "step": step, "tail": (head + direction + " · " +
                (detail or ("발언 시작" if step == "turn_start" else "발언 종료")))[:250],
                "chars": _number(record.get("chars")), "seconds": _number(record.get("seconds")),
                "status": "ok" if status == "ok" else ("timeout" if status == "timeout" else "error")}
    if step == "board_post":
        return {"agent": "mungchi", "step": step, "tail": "게시판 전송 " +
                ("완료" if record.get("ok") is True else "미확인"),
                "board_id": _text(record.get("board_id"), token, 200)}
    if step in ("brake", "finish"):
        message = _text(record.get("reason" if step == "brake" else "status"), token)
        return {"agent": "mungchi", "step": step, "tail": "회의 종료 · " + message}
    return None


def _failed(loop):
    return {"status": "failed", "mode": loop.mode, "turns": 0, "brake": "",
            "participants": loop.participants, "non_sequential_direct_jumps": 0, "fallbacks": 0,
            "board_id": loop.board_id}


def stop_process(kind, proc):
    # On POSIX the real runner starts each provider in its own session. SIGINT lets its
    # active provider's finally block terminate that session before the runner exits.
    if kind == "loop" and os.name != "nt" and proc.poll() is None:
        try:
            os.killpg(proc.pid, signal.SIGINT)
            proc.wait(timeout=3)
            return
        except (OSError, subprocess.TimeoutExpired):
            pass
    local_council.kill_process_tree(proc)


def _result(directory, loop, token, code):
    with (directory / "result.json").open(encoding="utf-8-sig") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("result.json")
    result = _failed(loop)
    status = data.get("status")
    if status not in (*SUCCESS, "aborted", "failed"):
        raise ValueError("status")
    turns = data["turns"]
    if not isinstance(turns, list):
        raise ValueError("turns")
    brake = data.get("brake", "")
    if isinstance(brake, dict):
        brake = brake.get("code") or brake.get("kind")
    counts = data.get("summary") or {}
    result.update(status="failed" if code and status in SUCCESS else status,
                  turns=len(turns), brake=_text(brake, token),
                  non_sequential_direct_jumps=_number(counts.get("non_sequential_direct_jumps")),
                  fallbacks=_number(counts.get("fallbacks")), board_id=_text(data.get("board_id"), token) or loop.board_id)
    responses = {}
    for turn in turns:
        if not isinstance(turn, dict) or turn.get("speaker") not in loop.participants:
            continue
        speaker = turn["speaker"]
        if turn.get("status") == "ok":
            responses[speaker] = _text(turn.get("body"), token, 120000)
        else:
            responses.pop(speaker, None)
    reason = "" if result["status"] in SUCCESS else f"러너 종료 · {status} (종료 코드 {code})"
    transcript = directory / "transcript.md"
    markdown = ""
    if transcript.is_file():
        with transcript.open(encoding="utf-8") as handle:
            markdown = _text(handle.read(120000 + len(token)), token, 120000)
    return result, responses, reason, markdown


def run(server, job, loop):
    job_id = job["job_id"]
    directory = Path(job["artifacts"])
    result, responses, reason, markdown = _failed(loop), {}, "회의 결과를 읽지 못했습니다.", ""
    proc = None
    try:
        if job["cancel_event"].is_set():
            return
        directory.mkdir(mode=0o700, exist_ok=False)
        # The runner consumes this credential. Inherited aliases must not reach a provider.
        env = {k: v for k, v in os.environ.items() if k.upper() not in ("OFFICE_BRIDGE_TOKEN", TOKEN_ENV)
               and not (server.token and server.token in v)}
        env[TOKEN_ENV] = server.token
        proc = subprocess.Popen(loop.argv(job, server.server_port), stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                cwd=str(Path(__file__).resolve().parent.parent), env=env,
                                start_new_session=os.name != "nt",
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if not server.jobs.register_process(job_id, proc):
            return
        with proc.stdout as stream:
            # A final JSON line can contain an entire meeting. Drain it without copying it to the job.
            while True:
                line = stream.readline(65536)
                if not line:
                    break
                if len(line) == 65536 and not line.endswith(b"\n"):
                    while line and not line.endswith(b"\n"):
                        line = stream.readline(65536)
                    continue
                event = progress(line.decode("utf-8", "replace"), loop, server.token)
                if not event or job["cancel_event"].is_set():
                    continue
                turn = event["step"] in ("turn_start", "turn_end")
                if turn:
                    # The runner writes its transcript only on normal exit. A forced stop
                    # retains every turn received so far, including the current speaker.
                    with (directory / "turns.partial.jsonl").open("a", encoding="utf-8") as partial:
                        print(json.dumps(event, ensure_ascii=False), file=partial)
                if server.jobs.loop_progress(job_id, event) and turn:
                    server.add_timeline("agent", event["tail"], agent=event["agent"])
        code = proc.wait()
        if not job["cancel_event"].is_set():
            result, responses, reason, markdown = _result(directory, loop, server.token, code)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError) as exc:
        reason = f"회의 러너 실행 또는 결과 확인 실패 · {type(exc).__name__}"
    finally:
        if proc is not None:
            try:
                if proc.poll() is None:
                    stop_process("loop", proc)
                proc.wait()
                if proc.stdout:
                    proc.stdout.close()
            finally:
                server.jobs.unregister_process(job_id, proc)
        server.jobs.finish_loop(job_id, result, responses, reason, markdown)
