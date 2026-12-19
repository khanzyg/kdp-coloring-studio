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
from typing import Callable, Literal, Optional, Protocol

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
    # 실행 로그에서 발견한 모델 이름을 한 번씩 알린다(부하 직원 트리 표시용).
    on_model: Optional[Callable[[str], None]] = field(default=None, repr=False, compare=False)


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
    # ACP 클라이언트는 터미널을 막아도 파일 쓰기 요청을 승인한다. 읽기 전용이어야 하면
    # 프리셋에 준비된 '읽기 전용 실행'(예: 그록 -p --permission-mode plan)으로 바꿔 돈다.
    if not request.write and spec.get("protocol") == council.ACP_STDIO:
        read_only = base.get("read_only")
        if not (isinstance(read_only, dict) and read_only.get("cmd")):
            raise ChefError("read_only_unsupported", "이 실행기는 읽기 전용을 보장할 수 없습니다.")
        merged = {key: value for key, value in base.items() if key not in ("read_only",)}
        merged.update({key: value for key, value in read_only.items() if key != "read_only"})
        spec = merged
        spec, _ = council.effective_spec(spec)
        spec.pop("fallback", None)
    model = request.model or settings.get("model")
    if model:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/+-]*", model):
            raise ChefError("bad_model", "명령행에서 안전하지 않은 모델 이름입니다.")
        spec["cmd"] = council.cmd_with_model(spec["cmd"], council.MODEL_FLAG, model,
                                              spec.get("model_after", ""))
        spec["model_id"] = model
    return spec


_MODEL_JSON = re.compile(r'"model"\s*:\s*"([A-Za-z0-9][A-Za-z0-9._:/+-]{2,60})"')
_MODEL_LINE = re.compile(
    r"(?im)^[ \t]*(?:model|Model|모델)[ \t]*(?::|=)[ \t]*([A-Za-z0-9][A-Za-z0-9._:/+-]{2,60})[ \t]*\r?\n")
# 모델 이름처럼 보이지만 모델이 아닌 값들(그대로 두면 대장 모델을 덮어쓴다)
_MODEL_KEYS = re.compile(r'"(?:model_name|model_id|modelId)"\s*:\s*"([A-Za-z0-9][A-Za-z0-9._:/+-]{2,60})"')
_NOT_MODEL = {"model", "models", "default", "none", "null", "true", "false", "high", "low", "max",
              "unknown", "auto"}


class _ModelScan:
    """출력 조각에서 모델 이름을 찾아 새 값만 알린다(부하 서브에이전트 관측)."""

    def __init__(self, notify=None, keep=8):
        self.notify = notify
        self.keep = keep
        self.seen = []
        self.tail = ""

    def feed(self, data):
        if not self.notify or len(self.seen) >= self.keep:
            return
        try:
            text = data.decode("utf-8", errors="replace")
        except Exception:  # noqa: BLE001 - 이상한 바이트는 그냥 건너뛴다
            return
        window = self.tail + text
        # 줄이 잘린 채 끝나면 모델명도 잘릴 수 있으므로 마지막 줄은 다음 조각까지 보류한다.
        # 긴 JSON 한 줄의 앞쪽 "model" 을 놓치지 않게 줄이 끝날 때까지 넉넉히 들고 있는다.
        self.tail = window[window.rfind("\n") + 1:][-65536:]
        if "\n" in window:
            window = window[:window.rfind("\n") + 1]
        self._scan(window)

    def flush(self):
        """스트림이 개행 없이 끝났을 때 보류해 둔 마지막 줄을 한 번 스캔한다."""
        window, self.tail = self.tail, ""
        if self.notify and window:
            self._scan(window + "\n")  # _MODEL_LINE 은 줄 끝 개행을 요구한다.

    def _scan(self, window):
        for pattern in (_MODEL_JSON, _MODEL_KEYS, _MODEL_LINE):
            for match in pattern.finditer(window):
                self._offer(match.group(1))

    def _offer(self, value):
        model = str(value or "").strip()
        if (not model or model.casefold() in _NOT_MODEL
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/+-]{2,60}", model)
                or model in self.seen or len(self.seen) >= self.keep):
            return
        try:
            if self.notify(model) is False:
                return  # 받아 주지 못했으면 기록하지 않고 다음 조각에서 다시 시도한다.
        except Exception:  # noqa: BLE001 - 알림 실패가 실행을 막으면 안 된다
            return
        self.seen.append(model)


def _capture(proc, prompt, timeout, log, on_activity, stop_timeout, cancel_event, on_model=None):
    """입출력을 동시에 처리하고 시간 초과나 콜백 실패 시 프로세스 트리를 정리한다."""
    chunks = Queue()
    streams = [bytearray(), bytearray()]
    scanner = _ModelScan(on_model)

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
                scanner.feed(data)
                on_activity("stdout")
            else:
                open_pipes -= 1
    finally:
        if proc.poll() is None:
            office_loop.stop_process("exec", proc)
            proc.wait(timeout=stop_timeout)
    scanner.flush()
    return tuple(data.decode("utf-8", errors="replace").strip() for data in streams)


_QUOTA = re.compile(
    r"(?<![a-z0-9])(?:hit your (?:(?:usage|session|weekly) )?limit|"
    r"(?:session|usage|weekly|rate)[ _-]+limits?[ _-]+(?:exceeded|reached)|429[: ]+rate limits?|"
    r"resource[ _-]+exhausted|exhausted your capacity|"
    r"quota[ _-]+exceeded|exceeded (?:your |the )?quota|insufficient[ _-]+(?:quota|credits?)|"
    r"out of credits?|too many requests|payment required)(?![a-z0-9])",
    re.I,
)
_KOREAN_QUOTA = re.compile(
    r"(?:사용\s*한도|세션\s*한도|주간\s*한도|요청\s*한도|호출\s*한도|할당량|사용량|크레딧)"
    r"(?:에|이|을|을\s*모두)?\s*(?:초과|도달|소진|부족)|^한도\s*(?:초과|도달|소진)"
)


def _quota(*messages):
    """구체적인 한도 거절이 있는 오류 줄을 돌려준다."""
    for message in messages:
        for line in (message or "").splitlines():
            line = line.strip()
            if _QUOTA.search(line) or _KOREAN_QUOTA.search(line):
                return line
    return ""


def _quota_event(raw):
    """구조화된 오류 이벤트의 진단 필드에서만 한도를 확인한다."""
    for line in raw.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        kind = str(event.get("type") or event.get("event") or "").lower()
        if kind in ("error", "turn.failed"):
            payload = event
            diagnostic = event.get("error")
        elif kind in council._RESULT_EVENTS:
            payload = event.get(kind)
            if not isinstance(payload, dict):
                payload = event
            diagnostic = payload.get("error")
            if event.get("is_error") and not diagnostic:
                diagnostic = event.get("result")
        else:
            continue
        fields = [payload.get("code"), payload.get("status")]
        if kind in ("error", "turn.failed"):
            fields.append(event.get("message"))
        if isinstance(diagnostic, dict):
            fields = [diagnostic.get(key) for key in ("message", "code", "status", "type")] + fields
        else:
            fields.insert(0, diagnostic)
        if evidence := _quota(*(value for value in fields if isinstance(value, str))):
            return evidence
    return ""


def _last_result_line(raw):
    """나중에 나온 최종 결과가 있으면 앞서 나온 결과를 대체한다."""
    for line in reversed(raw.splitlines()):
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict):
            kind = str(event.get("event") or event.get("type") or "").lower()
            if kind in council._RESULT_EVENTS:
                return line
    return ""


def _finish(result, agent, spec, code, output, error):
    """최종 답변을 보존하고 실패 진단만 한도 판정에 사용한다."""
    detail = ""
    missing_final = False
    raw = output
    stream_json = spec.get("output_format") == council.STREAM_JSON
    assistant_json = agent in ("codex", "claude") and (
        "--json" in spec.get("cmd", ()) or "stream-json" in spec.get("cmd", ())
    )
    if stream_json:
        output, _, final = council.parse_stream_json(raw, allow_plain=False)
        latest = _last_result_line(raw) if final else ""
        _, status, _ = council.parse_stream_json(latest, allow_plain=False)
        detail = council.stream_result_error(latest) or _quota(status)
        if status.lower() in council._BAD_STATUS:
            detail = detail or "정상적인 최종 결과가 없습니다."
        missing_final = not final
    elif assistant_json:
        output, detail = council._assistant_result(raw, agent)
    result.output = output
    if code == 0 and output and not detail and not missing_final:
        result.status = "done"
        return
    quota = _quota(detail, error) if code or detail else ""
    if not quota and (stream_json or assistant_json):
        quota = _quota_event(raw)
    if quota:
        result.status = "quota"
        result.error = quota[:1000]
    elif missing_final:
        result.error = detail or "정상적인 최종 결과가 없습니다."
    else:
        result.error = detail or error[-1000:] or (f"종료 코드 {code}" if code else "응답이 비었습니다.")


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
                                             config.get("executor.stop_timeout_s"), request.cancel_event,
                                             request.on_model)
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

        scanner = _ModelScan(request.on_model)

        def received(chunk, meta):
            """프로토콜에서 추출한 답변을 즉시 저장한다."""
            log.write(chunk.encode("utf-8"))
            scanner.feed(chunk.encode("utf-8"))
            on_activity("stdout")

        spec["env"] = {**spec.get("env", {}), **request.env}
        reply = council.run_cli(request.agent, spec, request.prompt, "", request.timeout_s,
                                request.cwd, cancel_event=request.cancel_event,
                                on_spawn=spawned, on_chunk=received)
        scanner.flush()
        result.status = {"ok": "done", "canceled": "canceled",
                         "timeout": "timeout"}.get(reply["status"], "failed")
        result.output, result.error = reply["output"], reply["error"]
        if result.status == "failed" or (result.status == "done" and not result.output):
            if quota := _quota(result.error):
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
