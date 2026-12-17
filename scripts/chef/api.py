"""사무실 인증 뒤 호출하는 셰프 JSON API와 재접속 가능한 이벤트 스트림."""

import json
import re
import threading
import time
from pathlib import Path, PureWindowsPath

from . import ChefError, dag, projects, talkroom
from .approvals import ApprovalGate
from .config import ChefConfig
from .engine import ChefEngine
from .events import EventLog
from .executor import SubprocessExecutor
from .store import ChefStore

HEARTBEAT_SECONDS = 15
_PREFIX = "/api/chef/"
_ERRORS = {
    "bad_request": (400, "요청 내용을 확인하세요."),
    "not_found": (404, "요청한 항목을 찾을 수 없습니다."),
    "already_decided": (409, "이미 처리된 요청입니다."),
    "queue_full": (429, "대기열에 빈 자리가 없습니다."),
    "chef_disabled": (503, "셰프 기능이 꺼져 있습니다."),
    "internal_error": (500, "셰프 요청을 처리하지 못했습니다."),
}
_INPUT_ERRORS = {
    "bad_job", "bad_phone_ai", "bad_decision", "bad_state", "bad_version", "bad_task",
    "bad_path", "invalid_id", "invalid_path", "invalid_event_id", "invalid_message",
    "dup_task_id", "self_dependency", "unknown_dependency", "cycle", "dup_output",
    "output_outside_scope", "write_scope_conflict", "plan_required", "approval_required",
    "payload_too_large", "media.too_large", "media.unsupported_type", "idempotency_conflict",
}


def _error(code):
    """저장 경로와 내부 예외 내용은 HTTP 응답에 노출하지 않는다."""
    if code in _INPUT_ERRORS:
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
        self.lock = threading.Lock()
        self.subscribers = 0
        self.restored = dict(jobs=0, queue=0)

    def close(self):
        """스트림을 끝내고 배정 엔진의 주기 검사를 중단한다."""
        with self.lock:
            if self.closed.is_set():
                return
            self.closed.set()
        if self.engine:
            self.engine.close()


def _queued(jobs):
    return sum(job["status"] == "queued" for job in jobs)


def build_chef_app(repo_root, *, executor=None, clock=None):
    """비활성화한 저장소에는 상태 파일이나 감시 스레드를 만들지 않는다."""
    cfg = ChefConfig.load(repo_root)
    if not cfg.get("enabled"):
        return ChefAPI(cfg)
    root = cfg.state_root()
    events, store = EventLog(root), ChefStore(root)
    gate = ApprovalGate(store, events, cfg, clock)
    if executor is None:
        executor = SubprocessExecutor(root)
    engine = ChefEngine(cfg, events, store, gate, executor, clock or time.time)
    api = ChefAPI(cfg, engine)
    try:
        jobs = engine.resume_on_boot()
        api.restored = dict(jobs=len(jobs), queue=_queued(jobs))
        return api
    except Exception:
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
    from pc_office_server import is_within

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
    return {k: v for k, v in record.items() if k not in ("idempotency_key", "payload")}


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


def _post(api, route, body):
    _require(isinstance(body, dict))
    engine, root = api.engine, api.cfg.repo_root
    key = _text(body, "idempotency_key")
    if route == "jobs":
        payload = {k: _text(body, k) for k in ("title", "goal", "phone_ai") if k in body}
        if "project_id" in body:
            project = _text(body, "project_id")
            _require(PureWindowsPath(project).name == project and project != ".."
                     and not any(c in project for c in ':*?"<>|'))
            payload["meta"] = dict(project_id=project)
        return dict(job=engine.create_job(payload, key))
    if route in ("talk", "media"):
        job_id = _job_id(body)
        if route == "talk":
            engine.store.load_job(job_id)
            return talkroom.submit_message(engine.events, job_id, _text(body, "text"),
                                           body.get("mentions", []), idempotency_key=key, cfg=api.cfg)
        path, kind = _text(body, "path"), _text(body, "kind")
        _require(path and kind)
        return dict(media=engine.register_media(job_id, _check_path(root, path), kind,
                                                _text(body, "caption", "")))

    match = re.fullmatch(r"jobs/([^/]+)/(plan|approve|reject|stop|phone-ai)", route)
    _require(match, "not_found")
    job_id = _job_id({"job_id": match[1]})
    action = match[2]
    if action == "plan":
        plan = dag.validate_plan(body)
        for task in plan.tasks.values():
            for path in (*task["input"]["refs"], *task["write_scope"], *task["outputs"]):
                _check_path(root, path)
        job = engine.attach_plan(job_id, body)
        state = _state(engine, job_id)
        approval = next(a for a in state["approvals"] if a["approval_id"] == job["approval_id"])
        return dict(plan=dict(tasks=state["tasks"], order=plan.topo_order()), approval=approval)
    if action == "phone-ai":
        joined = set(body) == {"joined"} and body["joined"] is True
        decision = set(body) == {"decision"} and body["decision"] in ("wait", "start_without")
        _require(joined or decision)
        return dict(phone_ai=engine.phone_ai_event(job_id, **body)["phone_ai"])
    reason = _text(body, "reason", "")
    if action == "stop":
        return dict(job=engine.stop(job_id, reason))
    channel = _text(body, "channel")
    _require(channel in ("pc", "phone"))
    approval_id = engine.state(job_id)["job"].get("approval_id")
    _require(approval_id)
    _require(_text(body, "approval_id", approval_id) == approval_id, "not_found")
    result = engine.decide_approval(approval_id, action, _text(body, "actor", "user"), channel, key)
    return _public_approval(result)


def dispatch(api, method, path, query, body):
    """인증을 마친 요청을 상태 코드와 JSON 응답으로 변환한다."""
    try:
        _require(api.enabled and not api.closed.is_set(), "chef_disabled")
        _require(path.startswith(_PREFIX), "not_found")
        route = path[len(_PREFIX):]
        if method == "GET":
            result = _get(api, route, _query(query))
        elif method == "POST":
            result = _post(api, route, body)
        else:
            return _error("not_found")
        return 200, dict(ok=True, **result)
    except ChefError as exc:
        return _error(exc.code)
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
        _require(api.enabled and not api.closed.is_set(), "chef_disabled")
        params = _query(query)
        job_id = _job_id(params) if "job_id" in params else None
        cursor = _cursor(handler.headers.get("Last-Event-ID") or params.get("last_event_id"))
        frames = _frames(api, job_id, cursor)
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
