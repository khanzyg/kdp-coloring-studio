"""사무실 인증 뒤 호출하는 셰프 JSON API와 재접속 가능한 이벤트 스트림."""

import json
import re
import threading
import time
from contextlib import contextmanager
from pathlib import Path, PureWindowsPath

import office_callers

from . import ChefError, approvals, dag, projects, talkroom
from .approvals import ApprovalGate
from .config import ChefConfig
from .engine import ChefEngine
from .events import EventLog
from .executor import SubprocessExecutor
from .instance import acquire_instance
from .paths import is_within
from .store import ChefStore

HEARTBEAT_SECONDS = 15
_PREFIX = "/api/chef/"
_ERRORS = {
    "bad_request": (400, "요청 내용을 확인하세요."),
    "bad_action_type": (400, "과제의 행동 종류를 확인하세요."),
    "bad_auto_approve": (400, "자동 승인 설정과 위임할 단계를 확인하세요."),
    "bad_state": (400, "현재 상태에서는 작업을 재개할 수 없습니다."),
    "unsupported_project": (400, "현재 셰프 실행 저장소를 선택하세요."),
    "instruction_too_long": (400, "지시가 너무 깁니다."),
    "forbidden_role": (403, "실행 권한이 필요합니다."),
    "human_required": (403, "승인·거절과 자동 승인 위임은 PC 사무실이나 뭉치에서만 가능합니다."),
    "not_found": (404, "요청한 항목을 찾을 수 없습니다."),
    "already_decided": (409, "이미 처리된 요청입니다."),
    "queue_full": (429, "대기열에 빈 자리가 없습니다."),
    "chef_disabled": (503, "셰프 기능이 꺼져 있습니다."),
    "internal_error": (500, "셰프 요청을 처리하지 못했습니다."),
}
_INPUT_ERRORS = {
    "bad_approval", "bad_job", "bad_phone_ai", "bad_decision", "bad_state", "bad_version", "bad_task",
    "bad_path", "invalid_id", "invalid_path", "invalid_event_id", "invalid_message", "invalid_intent",
    "dup_task_id", "self_dependency", "unknown_dependency", "cycle", "dup_output",
    "output_outside_scope", "write_scope_conflict", "plan_required", "approval_required",
    "payload_too_large", "media.too_large", "media.unsupported_type", "idempotency_conflict",
}


def _error(code, *, resume=False):
    """저장 경로와 내부 예외 내용은 HTTP 응답에 노출하지 않는다."""
    if code in _INPUT_ERRORS and not (resume and code == "bad_state"):
        code = "bad_request"
    elif code in ("job_not_found", "approval_not_found"):
        code = "not_found"
    elif code == "approval.expired":
        code = "already_decided"
    elif code not in _ERRORS:
        code = "internal_error"
    status, message = _ERRORS[code]
    return status, dict(ok=False, code=code, message=message)


def _require(condition, code="bad_request"):
    if not condition:
        raise ChefError(code, _ERRORS[code][1])


class ChefAPI:
    """서버 하나의 배정 엔진, 시작 시 복구 건수와 현재 구독 수를 관리한다."""

    def __init__(self, cfg, engine=None):
        self.cfg, self.engine = cfg, engine
        self.enabled = cfg.get("enabled")
        self.closed = threading.Event()
        self.instance_lock = None
        self.lock = threading.Condition()
        self.requests = 0
        self.subscribers = 0
        self.restored = dict(jobs=0, queue=0)

    @contextmanager
    def request(self):
        """종료 시 진행 중인 요청이 상태 기록을 마칠 때까지 잠금을 유지한다."""
        with self.lock:
            _require(self.enabled and not self.closed.is_set(), "chef_disabled")
            self.requests += 1
        try:
            yield
        finally:
            with self.lock:
                self.requests -= 1
                self.lock.notify_all()

    def close(self):
        """새 요청을 막고 진행 중인 기록과 엔진을 종료한 뒤 파일 잠금을 푼다."""
        with self.lock:
            if self.closed.is_set():
                return
            self.closed.set()
            self.lock.wait_for(lambda: not self.requests)
        try:
            if self.engine:
                self.engine.close()
        finally:
            if self.instance_lock:
                self.instance_lock.close()


def _queued(jobs):
    return sum(job["status"] == "queued" for job in jobs)


def build_chef_app(repo_root, *, state_dir=None, executor=None, clock=None):
    """이벤트와 작업 복구 전에 같은 상태 디렉터리의 중복 실행을 차단한다."""
    cfg = ChefConfig.load(repo_root, state_dir=state_dir)
    api = ChefAPI(cfg)
    if not api.enabled:
        return api
    root = cfg.state_root()
    api.instance_lock, boot_id = acquire_instance(root)
    try:
        events, store = EventLog(root, boot_id=boot_id), ChefStore(root)
        gate = ApprovalGate(store, events, cfg, clock)
        if executor is None:
            executor = SubprocessExecutor(root)
        api.engine = ChefEngine(cfg, events, store, gate, executor, clock or time.time)
        jobs = api.engine.resume_on_boot()
        api.restored = dict(jobs=len(jobs), queue=_queued(jobs))
        return api
    except BaseException:
        api.close()
        raise


def _text(data, name, default=None):
    if name not in data:
        return default
    value = data[name]
    _require(isinstance(value, str) and value.strip() and "\0" not in value)
    return value


def _limit(params, default):
    value = params.get("limit", str(default))
    _require(re.fullmatch(r"[0-9]{1,4}", value) and 1 <= int(value) <= 1000)
    return int(value)


def _flag(params, key):
    value = params.get(key, "0").lower()
    _require(value in ("0", "1", "false", "true"))
    return value in ("1", "true")


def _cursor(value):
    _require(value is None or re.fullmatch(r"evt-[0-9]{1,20}", value))
    return value


def _query(query):
    """parse_qs 결과에서 동일 필드 중복을 거부한다."""
    params = {}
    for key, values in query.items():
        _require(isinstance(values, list) and len(values) == 1 and isinstance(values[0], str))
        params[key] = values[0]
    return params


def _job_id(data):
    value = _text(data, "job_id")
    _require(value and re.fullmatch(r"[\w-]+", value))
    _require(re.fullmatch(r"job_[0-9a-f]{12}", value), "not_found")
    return value


def _check_path(root, value):
    """기존 사무실 경계 검사를 실제 링크 대상에 적용한다."""
    path = PureWindowsPath(value)
    _require(not path.drive.startswith("\\") and ".." not in path.parts)
    _require(":" not in value[len(path.drive):] and not path.is_reserved())
    try:
        resolved = (root / Path(value)).resolve()
    except (ValueError, RuntimeError, OSError):
        raise ChefError("invalid_path", "경로를 확인하세요.") from None
    _require(is_within(resolved, root))
    return resolved


def _public_approval(record):
    public = {k: v for k, v in record.items() if k not in ("idempotency_key", "payload")}
    payload = record.get("payload", {})
    fields = ("task_id", "action_type", "write_scope") if record["kind"] == "task_action" else ()
    if record.get("channel") == "auto":
        fields += ("delegated_by", "delegated_steps")
    if fields:
        public["payload"] = {key: payload[key] for key in fields if key in payload}
    return public


def _state(engine, job_id):
    state = engine.state(job_id)
    state["approvals"] = [_public_approval(row) for row in state["approvals"]]
    return state


def _get(api, route, params):
    engine = api.engine
    events = engine.events
    if route == "health":
        with api.lock:
            subscribers = api.subscribers
        return dict(enabled=api.enabled, boot_id=events.boot_id, restored=api.restored,
                    subscribers=subscribers, queue=_queued(engine.list_jobs()))
    if route == "jobs":
        limit = _limit(params, 50)
        return dict(jobs=engine.list_jobs()[-limit:][::-1])
    if route == "talk/threads":
        return dict(threads=talkroom.threads(events, _limit(params, 50)))
    if route == "projects":
        return dict(projects=projects.list_projects(api.cfg, refresh=_flag(params, "refresh")))
    if route == "state":
        return _state(engine, _job_id(params))
    _require(route in ("events", "talk", "media"), "not_found")
    job_id = None if route == "events" and "job_id" not in params else _job_id(params)
    if job_id:
        engine.store.load_job(job_id)
    if route == "media":
        return dict(items=talkroom.media_index(events, job_id))
    after = _cursor(params.get("after"))
    if route == "events":
        rows = events.since(after, job_id=job_id, limit=_limit(params, 1000))
        return dict(events=rows, last_event_id=rows[-1]["event_id"] if rows else after or "evt-0000000000")
    messages = talkroom.timeline(events, job_id, after, _limit(params, 200),
                                 agent=params.get("agent"), kind=params.get("kind"),
                                 status=params.get("status"), errors_only=_flag(params, "errors"))
    return dict(messages=messages)


def _post(api, route, body, *, actor, channel, human):
    _require(isinstance(body, dict))
    engine, root = api.engine, api.cfg.repo_root
    key = _text(body, "idempotency_key")
    if route == "jobs":
        payload = {k: _text(body, k) for k in ("title", "goal", "phone_ai") if k in body}
        if "project_id" in body:
            _require(body["project_id"] == root.name, "unsupported_project")
            payload["meta"] = dict(project_id=root.name)
        payload.update({k: body[k] for k in ("auto_approve", "auto_approve_steps") if k in body})
        if approvals.delegated_steps(payload, api.cfg):
            _require(human, "human_required")
        return dict(job=engine.create_job(payload, key))
    if route in ("talk", "media"):
        job_id = _job_id(body)
        if route == "talk":
            with engine._lock:
                engine.store.load_job(job_id)
                return talkroom.submit_message(engine.events, job_id, _text(body, "text"),
                                               body.get("mentions", []), idempotency_key=key,
                                               cfg=api.cfg, intent=body.get("intent"))
        path, kind = _text(body, "path"), _text(body, "kind")
        _require(path and kind)
        return dict(media=engine.register_media(job_id, _check_path(root, path), kind,
                                                _text(body, "caption", "")))

    match = re.fullmatch(r"jobs/([^/]+)/(plan|approve|reject|stop|resume|phone-ai)", route)
    _require(match, "not_found")
    action = match[2]
    if action in ("approve", "reject"):
        _require(human, "human_required")
    job_id = _job_id({"job_id": match[1]})
    if action == "plan":
        plan = dag.validate_plan(body)
        for task in plan.tasks.values():
            for path in (*task["input"]["refs"], *task["write_scope"], *task["outputs"]):
                _check_path(root, path)
        engine.attach_plan(job_id, body)
        state = _state(engine, job_id)
        approval = next(a for a in state["approvals"] if a["kind"] == "step1_spec")
        return dict(plan=dict(tasks=state["tasks"], order=plan.topo_order()), approval=approval)
    if action == "phone-ai":
        joined = set(body) == {"joined"} and body["joined"] is True
        decision = set(body) == {"decision"} and body["decision"] in ("wait", "start_without")
        _require(joined or decision)
        return dict(phone_ai=engine.phone_ai_event(job_id, **body)["phone_ai"])
    if action == "resume":
        return dict(job=engine.resume(job_id))
    reason = _text(body, "reason", "")
    if action == "stop":
        return dict(job=engine.stop(job_id, reason))
    state = engine.state(job_id)
    approval_id = state["job"].get("approval_id")
    _require(approval_id)
    approval = next((row for row in state["approvals"] if row["approval_id"] == approval_id), None)
    if approval and approval["kind"] == "task_action":
        _require("approval_id" in body)
    _require(_text(body, "approval_id", approval_id) == approval_id, "not_found")
    result = engine.decide_approval(approval_id, action, actor, channel, key)
    return _public_approval(result)


def dispatch(api, method, path, query, body, *, caller_id=None, caller_role=None,
             caller_kind="custom", loopback=False):
    """인증된 서버 정보로만 결정자와 채널을 만들고 본문에서 받은 값은 무시한다."""
    try:
        with api.request():
            _require(path.startswith(_PREFIX), "not_found")
            route = path[len(_PREFIX):]
            if method == "GET":
                result = _get(api, route, _query(query))
            elif method == "POST":
                _require(caller_role == "exec" and (caller_id or loopback), "forbidden_role")
                actor = caller_id or "local-pc"
                human = ((caller_kind == "local" and loopback)
                         or (caller_kind == "legacy" and caller_id == office_callers.LEGACY_CALLER_ID))
                result = _post(api, route, body, actor=actor, channel="pc" if loopback else "phone",
                               human=human)
            else:
                return _error("not_found")
            return 200, dict(ok=True, **result)
    except ChefError as exc:
        resume = method == "POST" and re.fullmatch(r"/api/chef/jobs/[^/]+/resume", path) is not None
        return _error(exc.code, resume=resume)
    except FileNotFoundError:
        return _error("not_found")
    except Exception:
        return _error("internal_error")


def _frames(api, job_id, cursor):
    """먼저 구독을 열어 스냅샷을 만드는 동안의 이벤트도 놓치지 않는다."""
    events = api.engine.events
    heartbeat = HEARTBEAT_SECONDS
    live = events.subscribe(job_id=job_id, heartbeat_s=min(heartbeat, 1))
    try:
        boundary = events.latest_id()
        end = int(boundary[4:])
        if cursor:
            _require(int(cursor[4:]) <= end)
        snapshot = _state(api.engine, job_id) if job_id else dict(jobs=api.engine.list_jobs()[::-1])
        data = json.dumps(snapshot, ensure_ascii=False, separators=(",", ":"))
        yield f"id: {cursor or boundary}\nevent: snapshot\ndata: {data}\n\n"

        while cursor and int(cursor[4:]) < end and not api.closed.is_set():
            rows = events.since(cursor, job_id=job_id)
            if not rows:
                break
            for row in rows:
                if row["sequence"] > end:
                    break
                cursor = row["event_id"]
                data = json.dumps(row, ensure_ascii=False, separators=(",", ":"))
                yield f"id: {cursor}\nevent: {row['event_type']}\ndata: {data}\n\n"
            if rows[-1]["sequence"] >= end or len(rows) < 1000:
                break

        deadline = time.monotonic() + heartbeat
        for frame in live:
            if api.closed.is_set():
                break
            if frame.startswith(":"):
                if time.monotonic() < deadline:
                    continue
            elif int(frame.partition("\n")[0].removeprefix("id: evt-")) <= end:
                continue
            yield frame
            deadline = time.monotonic() + heartbeat
    finally:
        live.close()


def serve_stream(api, handler, query):
    """응답을 시작하기 전에 커서와 작업을 확인하고 연결이 끝나면 구독을 정리한다."""
    handler.close_connection = True
    try:
        params = _query(query)
        job_id = _job_id(params) if "job_id" in params else None
        cursor = _cursor(handler.headers.get("Last-Event-ID") or params.get("last_event_id"))
        frames = _frames(api, job_id, cursor)
        with api.request():
            first = next(frames)
    except ChefError as exc:
        return handler._send_json(*_error(exc.code))
    except Exception:
        return handler._send_json(*_error("internal_error"))

    with api.lock:
        api.subscribers += 1
    try:
        handler.connection.settimeout(10)
        handler.send_response(200)
        handler.send_header("Content-Type", "text/event-stream; charset=utf-8")
        handler.send_header("Cache-Control", "no-cache")
        handler.send_header("X-Accel-Buffering", "no")
        handler.send_header("Connection", "close")
        handler._send_cors_headers()
        handler.end_headers()
        handler.wfile.write(first.encode("utf-8"))
        handler.wfile.flush()
        for frame in frames:
            if api.closed.is_set():
                break
            handler.wfile.write(frame.encode("utf-8"))
            handler.wfile.flush()
    except (OSError, ValueError):
        pass
    finally:
        frames.close()
        with api.lock:
            api.subscribers -= 1
