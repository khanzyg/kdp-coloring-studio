"""셰프의 단일 시도를 기존 사무실 CLI 또는 시험 대역으로 실행한다."""

from dataclasses import dataclass, field, replace
import json
import math
import os
from pathlib import Path, PureWindowsPath
from queue import Empty, Queue
import re
import subprocess
from threading import Event, Thread
import time
from typing import Callable, Literal, Protocol

import local_council as council
import office_loop
from office_permissions import restrict_to_owner

from . import ChefError, worktree
from .config import ChefConfig
from .redact import mask_payload


@dataclass
class AttemptRequest:
    """승인된 작업 한 건의 실행 조건을 전달한다."""

    job_id: str
    task_id: str
    attempt_id: str
    agent: str
    model: str
    prompt: str
    cwd: str | Path
    timeout_s: float
    write: bool = False
    env: dict[str, str] = field(default_factory=dict)
    cancel_event: Event = field(default_factory=Event, repr=False, compare=False)
    engine_tracks_changes: bool = False


@dataclass
class AttemptResult:
    """시도 결과와 추적 가능한 증거 위치를 보관한다."""

    status: Literal["done", "failed", "quota", "timeout", "canceled"]
    output: str = ""
    error: str = ""
    started_at: str = ""
    ended_at: str = ""
    pid: int | None = None
    log_path: str = ""
    changed_files: list[str] = field(default_factory=list)


class Executor(Protocol):
    """작업 관리자가 실제 실행기와 시험 대역을 같은 방식으로 호출한다."""

    def run(self, request: AttemptRequest, on_activity: Callable[[str], None]) -> AttemptResult:
        """한 시도를 실행하고 출력이 도착할 때마다 활동을 알린다."""
        ...


def _spec(request: AttemptRequest, config=None) -> dict:
    """원본 프리셋을 보존하고 명시적으로 승인된 쓰기 권한만 적용한다."""
    agent = request.agent
    base = council.CLI_PRESETS.get(agent)
    if not base or not base.get("enabled", True) or not base.get("cmd"):
        raise ChefError("unknown_agent", "실행할 수 없는 에이전트입니다.")
    settings = (config or ChefConfig.load()).get("agents", {}).get(agent, {})
    if type(request.write) is not bool or request.write and not settings.get("exec_permissions", True):
        raise ChefError("write_denied", "쓰기 권한이 허용되지 않았습니다.")
    spec = council.exec_spec(agent, base) if request.write else dict(base)
    spec, _ = council.effective_spec(spec)
    spec.pop("fallback", None)  # 입력 형식과 선택한 모델이 명령 구성 중 바뀌지 않게 고정한다.
    # 기존 ACP 클라이언트는 터미널을 막아도 파일 쓰기 요청을 승인한다.
    if not request.write and spec.get("protocol") == council.ACP_STDIO:
        raise ChefError("read_only_unsupported", "이 실행기는 읽기 전용을 보장할 수 없습니다.")
    model = request.model or settings.get("model")
    if model:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/+-]*", model):
            raise ChefError("bad_model", "명령행에서 안전하지 않은 모델 이름입니다.")
        spec["cmd"] = council.cmd_with_model(spec["cmd"], council.MODEL_FLAG, model,
                                              spec.get("model_after", ""))
        spec["model_id"] = model
    return spec


def _capture(proc, prompt, timeout, log, on_activity, stop_timeout, cancel_event):
    """입출력을 동시에 처리하고 시간 초과나 콜백 실패 시 프로세스 트리를 정리한다."""
    chunks = Queue()
    streams = [bytearray(), bytearray()]

    def read(pipe, index):
        """줄바꿈 없이 출력되는 진행 상황도 즉시 전달한다."""
        with pipe:
            while data := pipe.read1(65536):
                chunks.put((index, data))
        chunks.put((index, b""))

    def send():
        """큰 요청을 쓰느라 타임아웃 확인이 막히지 않도록 분리한다."""
        try:
            with proc.stdin:
                proc.stdin.write(prompt.encode("utf-8"))
        except OSError:
            pass  # 인자를 거절한 CLI가 먼저 닫은 경우 종료 코드와 오류 출력을 사용한다.

    deadline = time.monotonic() + timeout
    try:
        for index, pipe in enumerate((proc.stdout, proc.stderr)):
            Thread(target=read, args=(pipe, index), daemon=True).start()
        Thread(target=send, daemon=True).start()
        open_pipes = 2
        while proc.poll() is None or open_pipes:
            if cancel_event.is_set():
                return "", ""
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise subprocess.TimeoutExpired(proc.args, timeout)
            try:
                if not open_pipes:
                    cancel_event.wait(min(0.1, remaining))
                    continue
                index, data = chunks.get(timeout=min(0.1, remaining))
            except Empty:
                continue
            if data:
                log.write(data)
                streams[index].extend(data)
                on_activity("stdout")
            else:
                open_pipes -= 1
    finally:
        if proc.poll() is None:
            office_loop.stop_process("exec", proc)
            proc.wait(timeout=stop_timeout)
    return tuple(data.decode("utf-8", errors="replace").strip() for data in streams)


_QUOTA = re.compile(
    r"(?<![a-z0-9])(?:hit your (?:usage )?limit|"
    r"(?:session|usage|weekly|rate)[ _-]+limits?(?![a-z0-9])(?!\s*:?\s*\d+(?:\.\d+)?\s*%)|"
    r"limit[ _-]+reached|resource[ _-]+exhausted|exhausted your capacity|"
    r"quota[ _-]+exceeded|insufficient[ _-]+(?:quota|credits?)|out of credits?|"
    r"credit balance|too many requests|payment required)(?![a-z0-9])|"
    r"^(?:(?:api )?error\s*[:\-]\s*)?quota[.!]?$",
    re.I,
)
_KOREAN_QUOTA = re.compile(r"(?<!\w)(?:한도|사용량)(?:(?:초과|도달|소진|제한)|[가이은는을를에도의만]?(?!\w))")
_KOREAN_QUOTA_REPORT = re.compile(r"검사\s*완료|(?:한도|사용량)\s*[:：]?\s*\d+(?:\.\d+)?\s*%")


def _quota(*messages):
    """종료 코드와 관계없이 실제 한도 문구가 있는 줄을 돌려준다."""
    for message in messages:
        for line in (message or "").splitlines():
            line = line.strip()
            if _QUOTA.search(line) or (_KOREAN_QUOTA.search(line) and not _KOREAN_QUOTA_REPORT.search(line)):
                return line
    return ""


def _quota_event(raw):
    """구조화된 오류와 일반 진단에서 한도를 확인하고 도구 기록은 제외한다."""
    for line in raw.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            if evidence := _quota(line):
                return evidence
            continue
        if not isinstance(event, dict):
            continue
        kind = event.get("type") or event.get("event")
        if kind not in (None, "error", "turn.failed", "result"):
            continue
        payload = event.get("result") if isinstance(event.get("result"), dict) else event
        fields = [payload.get(key) for key in ("error", "code", "status")]
        if kind in ("error", "turn.failed"):
            fields.append(event.get("message"))
        elif kind == "result" and event.get("is_error"):
            fields.append(event.get("result"))
        if evidence := _quota(*(str(value) for value in fields if value)):
            return evidence
    return ""


def _finish(result, agent, spec, code, output, error):
    """도구 호출 기록과 최종 답변을 구분하고 불확실한 실패를 한도로 단정하지 않는다."""
    detail = status = ""
    raw = output
    if spec.get("output_format") == council.STREAM_JSON:
        output, status, final = council.parse_stream_json(raw, allow_plain=False)
        detail = council.stream_result_error(raw)
        if not final or status.lower() in council._BAD_STATUS:
            detail = detail or "정상적인 최종 결과가 없습니다."
    elif agent in ("codex", "claude") and ("--json" in spec["cmd"] or "stream-json" in spec["cmd"]):
        output, detail = council._assistant_result(output, agent)
    result.output = output
    failed = bool(code or detail or not output)
    quota = _quota(detail, error, status, output)
    if not quota and raw != output:
        quota = _quota_event(raw)
    if quota:
        result.status = "quota"
        result.error = quota[:1000]
    elif failed:
        result.error = detail or error[-1000:] or (f"종료 코드 {code}" if code else "응답이 비었습니다.")
    else:
        result.status = "done"


class SubprocessExecutor:
    """시도별로 분리된 로그를 남기며 프리셋에 지정된 CLI를 한 번 실행한다."""

    def __init__(self, state_root):
        """상태 폴더 하위의 로그 위치를 정한다."""
        self.logs = Path(state_root).resolve() / "logs"

    def run(self, request: AttemptRequest, on_activity) -> AttemptResult:
        """권한을 먼저 확인하고 승인된 쓰기 시도의 전후 상태를 비교한다."""
        if request.cancel_event.is_set():
            return AttemptResult("canceled")
        result = AttemptResult("failed", started_at=council.now_kst().isoformat())
        before = None
        try:
            config = ChefConfig.load()
            spec = _spec(request, config)
            git_timeout = config.get("executor.git_timeout_s")
            if not math.isfinite(request.timeout_s) or request.timeout_s <= 0:
                raise ChefError("bad_timeout", "실행 제한 시간은 양수여야 합니다.")
            ids = request.job_id, request.task_id, request.attempt_id
            if not all(isinstance(key, str) and re.fullmatch(r"[\w-]+", key)
                       and not PureWindowsPath(key).is_reserved() for key in ids):
                raise ChefError("bad_id", "로그 경로에 사용할 수 없는 식별자입니다.")
            path = self.logs / request.job_id / request.task_id / f"{request.attempt_id}.log"
            if path.resolve() != path:
                raise ChefError("bad_path", "로그 폴더를 벗어난 경로입니다.")
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb", buffering=0) as log:
                restrict_to_owner(path)
                result.log_path = str(path)
                if request.write and not request.engine_tracks_changes:
                    options = dict(timeout=git_timeout, exclude=self.logs.parent)
                    before = worktree.snapshot(request.cwd, **options)
                if request.cancel_event.is_set():
                    return AttemptResult("canceled")
                if spec.get("protocol") == council.ACP_STDIO:
                    self._acp(request, spec, result, log, on_activity)
                else:
                    argv = council.resolve_argv(spec, request.prompt, "", Path(request.cwd))
                    env = {**(council.preset_env(spec) or os.environ), **request.env}
                    prompt = council.build_stdin_text(spec, request.prompt) or ""
                    proc = subprocess.Popen(argv, cwd=request.cwd, env=env, stdin=subprocess.PIPE,
                                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                            **council._spawn_kwargs())
                    result.pid = proc.pid
                    output, error = _capture(proc, prompt, request.timeout_s, log, on_activity,
                                             config.get("executor.stop_timeout_s"), request.cancel_event)
                    if not request.cancel_event.is_set():
                        _finish(result, request.agent, spec, proc.returncode, output, error)
        except subprocess.TimeoutExpired:
            result.status = "timeout"
            result.error = f"실행 제한 시간 {request.timeout_s}초를 넘겼습니다."
        except (ChefError, OSError, ValueError) as exc:
            result.error = str(exc)
        finally:
            result.ended_at = council.now_kst().isoformat()
            if before is not None:
                try:
                    result.changed_files = worktree.changed_since(request.cwd, before, **options)
                except ChefError as exc:
                    result.status, result.error = "failed", str(exc)
        if request.cancel_event.is_set():
            result.status = "canceled"
        result.error = mask_payload(result.error)
        return result

    @staticmethod
    def _acp(request, spec, result, log, on_activity):
        """기존 그록 격리 세션을 유지하고 공개된 답변 조각과 오류만 기록한다."""
        def spawned(proc):
            """기존 실행기가 생성한 프로세스 번호를 기록한다."""
            result.pid = proc.pid

        def received(chunk, meta):
            """프로토콜에서 추출한 답변을 즉시 저장한다."""
            log.write(chunk.encode("utf-8"))
            on_activity("stdout")

        spec["env"] = {**spec.get("env", {}), **request.env}
        reply = council.run_cli(request.agent, spec, request.prompt, "", request.timeout_s,
                                request.cwd, cancel_event=request.cancel_event,
                                on_spawn=spawned, on_chunk=received)
        result.status = {"ok": "done", "canceled": "canceled",
                         "timeout": "timeout"}.get(reply["status"], "failed")
        result.output, result.error = reply["output"], reply["error"]
        quota = _quota(result.error, reply["status"], result.output)
        if result.status in ("done", "failed") and quota:
            result.status = "quota"
            result.error = quota[:1000]
        if result.error:
            log.write(result.error.encode("utf-8"))


class FakeExecutor:
    """외부 호출 없이 시도별 지연, 활동 목록, 결과를 입력 순서대로 재생한다."""

    def __init__(self, script):
        """각 항목은 결과 객체 또는 결과 필드와 delay_s, activities를 담은 사전이다."""
        self.script = iter(script)

    def run(self, request: AttemptRequest, on_activity) -> AttemptResult:
        """한 항목을 소비하며 원본 결과 객체는 바꾸지 않는다."""
        started = council.now_kst().isoformat()
        entry = next(self.script)
        if isinstance(entry, AttemptResult):
            result = replace(entry)
        else:
            fields = dict(entry)
            delay = fields.pop("delay_s", 0)
            for signal in fields.pop("activities", ()):
                on_activity(signal)
            time.sleep(min(delay, request.timeout_s))
            result = (AttemptResult("timeout") if delay > request.timeout_s
                      else AttemptResult(**fields))
        result.started_at = result.started_at or started
        result.ended_at = result.ended_at or council.now_kst().isoformat()
        return result
