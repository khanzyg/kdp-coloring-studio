"""사무실 인증 뒤 호출하는 셰프 JSON API와 재접속 가능한 이벤트 스트림."""

import base64
import hashlib
import json
import os
import re
import threading
import time
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path, PureWindowsPath

import local_council
import office_callers
import office_permissions

from . import ChefError, approvals, dag, projects, quickplan, talkroom
from .approvals import ApprovalGate
from .config import ChefConfig
from .engine import ChefEngine
from .events import EventLog
from .executor import SubprocessExecutor
from .instance import acquire_instance
from .paths import is_within
from .redact import mask_payload
from .store import ChefStore

HEARTBEAT_SECONDS = 15
_PREFIX = "/api/chef/"
_ERRORS = {
    "bad_request": (400, "요청 내용을 확인하세요."),
    "bad_agent": (400, "지원하지 않는 에이전트입니다."),
    "bad_media": (400, "지원하지 않거나 크기 제한을 넘은 미디어입니다."),
    "bad_action_type": (400, "과제의 행동 종류를 확인하세요."),
    "bad_decision": (400, "결정 종류와 입장 정보를 확인하세요."),
    "bad_auto_approve": (400, "자동 승인 설정과 위임할 단계를 확인하세요."),
    "bad_state": (400, "현재 상태에서는 작업을 재개할 수 없습니다."),
    "unsupported_project": (400, "현재 셰프 실행 저장소를 선택하세요."),
    "instruction_too_long": (400, "지시가 너무 깁니다."),
    "forbidden_role": (403, "실행 권한이 필요합니다."),
    "human_required": (403, "이 작업에는 사람의 인증이 필요합니다. 통합 승인 결정권자는 용민입니다."),
    "not_found": (404, "요청한 항목을 찾을 수 없습니다."),
    "media_missing": (404, "미디어를 찾지 못했습니다."),
    "already_decided": (409, "이미 처리된 요청입니다."),
    "canceled": (409, "취소된 요청입니다."),
    "read_only_unsupported": (409, "이 대장은 읽기 전용 실행을 보장하지 못합니다."),
    "queue_full": (429, "대기열에 빈 자리가 없습니다."),
    "busy": (429, "전략 제안 요청이 많습니다. 잠시 후 다시 시도하세요."),
    "quota": (429, "모델 사용 한도에 도달했습니다."),
    "agent_failed": (502, "에이전트 실행에 실패했습니다."),
    "ledger_unavailable": (503, "승인 원장을 확인할 수 없습니다."),
    "chef_disabled": (503, "셰프 기능이 꺼져 있습니다."),
    "timeout": (504, "전략 제안 시간이 초과되었습니다."),
    "internal_error": (500, "셰프 요청을 처리하지 못했습니다."),
}
_UPLOAD_LIMITS = {
    "image/png": 8 * 1024 * 1024,
    "image/jpeg": 8 * 1024 * 1024,
    "image/webp": 8 * 1024 * 1024,
    "image/gif": 8 * 1024 * 1024,
    "video/mp4": 24 * 1024 * 1024,
    "video/webm": 24 * 1024 * 1024,
}
_INPUT_ERRORS = {
    "bad_approval", "bad_job", "bad_phone_ai", "bad_state", "bad_version", "bad_task",
    "bad_path", "invalid_id", "invalid_path", "invalid_event_id", "invalid_message", "invalid_intent",
    "dup_task_id", "self_dependency", "unknown_dependency", "cycle", "dup_output",
    "output_outside_scope", "write_scope_conflict", "plan_required", "approval_required",
    "payload_too_large", "media.too_large", "media.unsupported_type", "idempotency_conflict",
}


def _error(code, *, resume=False, exc=None):
    """저장 경로와 내부 예외 내용은 HTTP 응답에 노출하지 않는다.

    승인처럼 이미 결정된 항목은 `current`(상태·결정자·채널)를 함께 돌려주어
    PC·폰 화면이 "누가 먼저 결정했는지"를 정확히 표시하게 한다.
    """
    if code in _INPUT_ERRORS and not (resume and code == "bad_state"):
        code = "bad_request"
    elif code in ("job_not_found", "approval_not_found"):
        code = "not_found"
    elif code == "approval.expired":
        code = "already_decided"
    elif code not in _ERRORS:
        code = "internal_error"
    status, message = _ERRORS[code]
    payload = dict(ok=False, code=code, message=message)
    current = getattr(exc, "current", None) if exc is not None else None
    if code == "already_decided" and isinstance(current, dict):
        # 승인 기록 전체(요청 키·본문 포함)는 싣지 않고 화면이 쓰는 칸만 보낸다.
        payload["current"] = {k: current[k] for k in
                              ("approval_id", "job_id", "kind", "status", "decided_by", "channel",
                               "decided_at", "summary", "phone_ai") if k in current}
    return status, payload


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


def build_chef_app(repo_root, *, state_dir=None, executor=None, clock=None, approval_db=None, unified=False):
    """이벤트와 작업 복구 전에 같은 상태 디렉터리의 중복 실행을 차단한다."""
    cfg = ChefConfig.load(repo_root, state_dir=state_dir)
    api = ChefAPI(cfg)
    api.unified = unified
    if not api.enabled:
        return api
    root = cfg.state_root()
    api.instance_lock, boot_id = acquire_instance(root)
    try:
        events, store = EventLog(root, boot_id=boot_id), ChefStore(root)
        gate = ApprovalGate(store, events, cfg, clock, approval_db=approval_db, unified=unified)
        if unified:
            gate.sync_pending()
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


def _resolve_media_path(raw_path, roots):
    """허용된 루트 안에서 미디어 파일 경로를 안전하게 해석한다."""
    if not isinstance(raw_path, str) or not raw_path.strip() or "\0" in raw_path:
        return None
    win = PureWindowsPath(raw_path)
    if win.drive.startswith("\\") or ".." in win.parts or ":" in raw_path[len(win.drive):] or win.is_reserved():
        return None
    candidate = Path(raw_path)
    for root in roots:
        base = root.resolve()
        try:
            resolved = candidate.resolve() if candidate.is_absolute() else (base / candidate).resolve()
        except (ValueError, RuntimeError, OSError):
            continue
        if is_within(resolved, base) and resolved.is_file():
            return resolved
    return None


def _safe_upload_name(name, mime):
    """업로드 원본 파일명에서 경로 이탈과 예약어를 제거한다."""
    leaf = PureWindowsPath(name).name
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", leaf)
    while ".." in cleaned:
        cleaned = cleaned.replace("..", ".")
    cleaned = cleaned.lstrip("._-").rstrip(". ")
    if len(cleaned) > 80:
        stem, dot, ext = cleaned.rpartition(".")
        if dot and len(ext) <= 10:
            cleaned = stem[:80 - len(ext) - 1].rstrip(". ") + "." + ext
        else:
            cleaned = cleaned[:80].rstrip(". ")
    if not cleaned or PureWindowsPath(cleaned).is_reserved():
        ext = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp",
               "image/gif": "gif", "video/mp4": "mp4", "video/webm": "webm"}.get(mime, "bin")
        cleaned = f"upload.{ext}"
    return cleaned


def _write_bytes_private_atomic(path, raw):
    """바이너리 파일을 소유자 권한으로 임시 파일에 기록한 뒤 원자적으로 교체한다."""
    tmp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        with open(tmp, "wb") as handle:
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            office_permissions.restrict_to_owner(tmp)
        except Exception:  # noqa: BLE001
            pass
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def _public_approval(record):
    public = {k: v for k, v in record.items() if k not in ("idempotency_key", "payload")}
    payload = record.get("payload", {})
    fields = ("task_id", "action_type", "write_scope") if record["kind"] == "task_action" else ()
    if record.get("channel") == "auto":
        fields += ("delegated_by", "delegated_steps")
    if fields:
        public["payload"] = {key: payload[key] for key in fields if key in payload}
    return public


def _clock_fields() -> dict:
    """폰·PC 시계가 달라도 같은 기준을 쓰도록 서버 시각을 함께보낸다."""
    now = time.time()
    return dict(server_now=round(now, 3),
                server_time=datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds"))


def _state(engine, job_id):
    state = engine.state(job_id)
    now = time.time()
    approvals = []
    for row in state["approvals"]:
        public = _public_approval(row)
        expires = row.get("expires_at")
        if isinstance(expires, (int, float)):
            public["remaining_s"] = max(0, round(expires - now, 1))
        approvals.append(public)
    state["approvals"] = approvals
    state.update(_clock_fields())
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
    if route.startswith("quick-plan/"):
        # 비동기 티켓 조회 — 인앱이 3초마다 물어보며 진행·제안·오류를 받아 간다.
        return quickplan.ticket_status(route[len("quick-plan/"):])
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
    if api.unified and (body.get("auto_approve", False) is not False
                        or body.get("auto_approve_steps", []) != []):
        raise ChefError("human_required", "용민의 인증이 필요합니다.")
    if route == "quick-plan":
        _require(human, "human_required")
        text = _text(body, "text")
        _require(text is not None and 1 <= len(text) <= 4000)
        agent = body.get("agent")
        _require(agent is None or (isinstance(agent, str) and "\0" not in agent))
        if body.get("async") is True:
            return dict(ticket=quickplan.start(api.cfg, text, agent=agent), state="running")
        res = quickplan.propose(api.cfg, text, agent=agent)
        return mask_payload({k: v for k, v in res.items() if k != "ok"})
    if match := re.fullmatch(r"quick-plan/(qpt_[a-f0-9]{12})/cancel", route):
        _require(human, "human_required")
        return quickplan.cancel(match[1])
    if route == "dispatch":
        _require(human, "human_required")
        prompt = _text(body, "prompt")
        _require(prompt is not None and 1 <= len(prompt) <= 8000)
        agent = _text(body, "agent")
        _require(agent in quickplan.AGENTS, "bad_agent")
        _require(key is not None)
        raw_title = body.get("title")
        if raw_title is None or raw_title == "":
            title = prompt.strip()[:60]
        else:
            _require(isinstance(raw_title, str) and raw_title.strip()
                     and "\0" not in raw_title and len(raw_title) <= 80)
            title = raw_title
        raw_phone_ai = body.get("phone_ai")
        phone_ai = "none" if raw_phone_ai is None else _text(body, "phone_ai")
        _require(phone_ai in api.cfg.get("phone_ai.options"))
        created = engine.create_job(
            {"title": title, "goal": prompt, "phone_ai": phone_ai, "meta": {"dispatch_agent": agent, **({"approval_caller": actor} if api.unified else {})}},
            key,
        )
        job_id = created["job_id"]
        replayed = bool(created.get("replayed"))
        model = (api.cfg.get("agents", {}).get(agent, {}).get("model")
                 or local_council.TOP_MODEL_IDS.get(agent)
                 or "default")
        backups = [a for a in api.cfg.get("default_agent_order", list(quickplan.AGENTS)) if a != agent]
        action_type = approvals.classify_action(prompt)
        risk = "normal" if action_type in approvals.AUTO_ACTIONS else "high"
        plan = _plan_tasks_from_dispatch(body, prompt, title, agent, action_type, job_id, api.cfg) or {
            "version": 1,
            "goal": prompt,
            "chef": {"primary": agent, "backups": backups},
            "risk": risk,
            "acceptance": ["요청 결과를 확인한다."],
            "tasks": [{
                "task_id": "t1",
                "title": title,
                "phase": "work",
                # 발행·삭제·전송 같은 수동 승인 행위는 그대로 행위 승인을 받는다.
                "action_type": action_type,
                "assignee": {"agent": agent, "model": model},
                "input": {"spec": prompt, "refs": []},
                "depends_on": [],
                "write_scope": [f"_work/chef/outbox/{job_id}/"],
                "outputs": [],
                "done_criteria": ["요청 결과를 확인한다."],
                "timeout_s": 900,
                "max_attempts": 3,
                "phone_ai": False,
            }],
        }
        with engine._lock:
            state = engine.state(job_id)
            if state["job"]["status"] == "phone_ai_wait":
                pending_path = engine.store._safe(engine.store._dir(job_id) / "pending_plan.json")
                if not pending_path.is_file():
                    office_permissions.write_private_atomic(
                        pending_path, json.dumps(plan, ensure_ascii=False))
            elif state["job"]["status"] == "approval_pending" and not state["job"].get("approval_id"):
                engine.attach_plan(job_id, plan)
                state = engine.state(job_id)
            if state["job"]["status"] == "approval_pending":
                approval_id = state["job"].get("approval_id")
                # 재전송으로 별도 행위 승인이나 다른 명세를 승인하지 않는다.
                approval = next((a for a in state["approvals"] if a["approval_id"] == approval_id), None)
                # 폰 AI 가 한 번이라도 걸린(옵션이 있는) 작업은 원클릭 승인을 하지 않는다.
                # 발행·삭제·전송 같은 위험 행위도 마찬가지다.
                phone_seen = ((state["job"].get("phone_ai") or {}).get("option") or "none") != "none"
                risky = action_type not in approvals.AUTO_ACTIONS
                if (not api.unified and not risky and not phone_seen and approval
                        and approval["kind"] == "step1_spec"
                        and approval["spec_sha256"] == dag.validate_plan(plan).spec_hash()):
                    engine.decide_approval(approval_id, "approve", actor, channel, key)
                    state = engine.state(job_id)
        return dict(job_id=job_id, approval_id=state["job"].get("approval_id", ""),
                    status=state["job"]["status"], action_type=action_type,
                    needs_action_approval=action_type not in approvals.AUTO_ACTIONS,
                    awaiting_phone=state["job"]["status"] == "phone_ai_wait",
                    queued=bool(state["queue"]["queue_position"] > 0),
                    queue_position=state["queue"]["queue_position"], replayed=replayed)
    if route == "talk/read":
        job_id = _job_id(body)
        engine.store.load_job(job_id)
        raw_last = body.get("last_event_id")
        if raw_last is not None:
            _require(isinstance(raw_last, str))
            last_event_id = _cursor(raw_last)
        else:
            last_event_id = ""
        engine.events.append("chat.read", job_id=job_id, actor="user", author=actor, last_event_id=last_event_id)
        return dict(unread=0)
    if route == "media/upload":
        job_id = _job_id(body)
        engine.store.load_job(job_id)
        name = _text(body, "name")
        _require(name is not None)
        mime = body.get("mime")
        _require(isinstance(mime, str) and mime in _UPLOAD_LIMITS, "bad_media")
        caption = body.get("caption", "")
        if caption is None:
            caption = ""
        _require(isinstance(caption, str) and "\0" not in caption and len(caption) <= 1000)
        data_b64 = body.get("data")
        _require(isinstance(data_b64, str) and bool(data_b64), "bad_media")
        limit = _UPLOAD_LIMITS[mime]
        _require(len(data_b64) <= ((limit + 2) // 3) * 4, "bad_media")
        try:
            raw = base64.b64decode(data_b64.encode("ascii"), validate=True)
        except (ValueError, UnicodeEncodeError):
            raise ChefError("bad_media", _ERRORS["bad_media"][1]) from None
        _require(0 < len(raw) <= limit, "bad_media")
        _require(talkroom._mime(raw[:256]) == mime, "bad_media")
        digest = hashlib.sha256(raw).hexdigest()
        state_root = api.cfg.state_root()
        upload_dir = state_root / "media" / "uploads"
        upload_dir.mkdir(parents=True, exist_ok=True)
        dest = (upload_dir / f"{digest[:16]}-{_safe_upload_name(name, mime)}").resolve()
        _require(is_within(dest, state_root))
        existed = dest.exists()
        _write_bytes_private_atomic(dest, raw)
        cfg_data = deepcopy(api.cfg._data)
        cfg_data["media"]["max_upload_bytes"] = max(_UPLOAD_LIMITS.values())
        cfg_data["media"]["allowed_mime"] = list(_UPLOAD_LIMITS)
        if is_within(dest, root):
            reg_root = root
        else:
            reg_root = state_root
            cfg_data["state_dir"] = "."
        reg_cfg = ChefConfig(reg_root, cfg_data)
        kind = "image" if mime.startswith("image/") else "video"
        try:
            item = talkroom.register_media(job_id, dest, kind=kind, caption=caption,
                                           cfg=reg_cfg, events=engine.events)
        except ChefError as exc:
            if not existed:
                dest.unlink(missing_ok=True)
            if exc.code in ("media.too_large", "media.unsupported_type"):
                raise ChefError("bad_media", _ERRORS["bad_media"][1]) from None
            raise
        except Exception:
            if not existed:
                dest.unlink(missing_ok=True)
            raise
        return dict(media=item)
    if route == "jobs":
        payload = {k: _text(body, k) for k in ("title", "goal", "phone_ai") if k in body}
        if "project_id" in body:
            _require(body["project_id"] == root.name, "unsupported_project")
            payload["meta"] = dict(project_id=root.name)
        if api.unified:
            payload.setdefault("meta", {})["approval_caller"] = actor
        payload.update({k: body[k] for k in ("auto_approve", "auto_approve_steps") if k in body})
        if approvals.delegated_steps(payload, api.cfg):
            _require(human, "human_required")
        return dict(job=engine.create_job(payload, key))
    if route in ("talk", "media"):
        job_id = _job_id(body)
        if route == "talk":
            with engine._lock:
                engine.store.load_job(job_id)
                # 호출자 아이덴티티를 고정한다. 외부 실행 호출자의 글이 '사용자 지시'로
                # 둔갑해 다음 시도 프롬프트에 주입되지 않도록 사람 여부도 함께 넘긴다.
                return talkroom.submit_message(engine.events, job_id, _text(body, "text"),
                                               body.get("mentions", []), actor=actor,
                                               idempotency_key=key, cfg=api.cfg,
                                               intent=body.get("intent"), human=human)
        path, kind = _text(body, "path"), _text(body, "kind")
        _require(path and kind)
        return dict(media=engine.register_media(job_id, _check_path(root, path), kind,
                                                _text(body, "caption", "")))

    match = re.fullmatch(r"jobs/([^/]+)/(plan|approve|reject|stop|resume|phone-ai)", route)
    _require(match, "not_found")
    action = match[2]
    if action in ("approve", "reject"):
        _require(human and not api.unified, "human_required")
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
        allowed = {"joined", "decision", "who", "idempotency_key"}
        _require(set(body) <= allowed, "bad_request")
        joined = "joined" in body and body["joined"] is True and "decision" not in body
        decision = ("decision" in body and body["decision"] in ("wait", "start_without")
                    and "joined" not in body)
        _require(joined or decision, "bad_decision")
        who = body.get("who", "")
        _require(isinstance(who, str), "bad_decision")
        if decision:
            _require(human and not api.unified, "human_required")
        with engine._lock:
            job = engine._get(job_id)
            if job.get("status") != "phone_ai_wait":
                error = ChefError("already_decided", "이미 폰 AI 대기가 끝난 작업입니다.")
                error.current = dict(approval_id=job.get("approval_id", ""), job_id=job_id,
                                     kind="phone_ai", status=job.get("status", ""),
                                     phone_ai=job.get("phone_ai", {}))
                raise error
            job = engine.phone_ai_event(job_id, joined=joined, decision=body.get("decision", ""), who=who)
            if job.get("status") == "approval_pending":
                pending = engine.store._safe(engine.store._dir(job_id) / "pending_plan.json")
                if pending.is_file():
                    plan_data = json.loads(pending.read_text(encoding="utf-8"))
                    engine.attach_plan(job_id, plan_data)
                    pending.unlink(missing_ok=True)
                job = engine._public(engine._get(job_id))
            return dict(phone_ai=job["phone_ai"], status=job.get("status", ""), **_clock_fields())
    if action == "resume":
        # 사람이 중단한 작업을 외부 AI 가 제멋대로 되살리지 않게 한다(판정은 엔진 잠금 안에서).
        return dict(job=engine.resume(job_id, human=bool(human)))
    reason = _text(body, "reason", "")
    if action == "stop":
        with engine._lock:
            if api.unified:
                engine.gate.cancel_pending(job_id)
            return dict(job=engine.stop(job_id, reason))
    state = engine.state(job_id)
    approval_id = state["job"].get("approval_id")
    approval = next((row for row in state["approvals"] if row["approval_id"] == approval_id), None)
    if approval and approval["kind"] == "task_action":
        _require("approval_id" in body)
    requested = _text(body, "approval_id", approval_id)
    # 행위 승인을 처리한 뒤 같은 승인 번호로 다시 누르면 404 가 아니라
    # 그 승인의 현재 상태(409 already_decided)를 돌려준다.
    known = {row["approval_id"]: row for row in state["approvals"]}
    if requested != approval_id:
        _require(requested in known, "not_found")
        if known[requested]["status"] != "pending":
            error = ChefError("already_decided", f"승인 요청이 이미 처리되었습니다 ({known[requested]['status']}).")
            error.current = dict(known[requested])
            raise error
    result = engine.decide_approval(requested or approval_id, action, actor, channel, key)
    return _public_approval(result)


_DONE_DEFAULT = "요청 결과를 확인한다."


def _safe_paths(values, limit=8):
    """안전한 상대 경로 문자열만 남긴다."""
    kept = []
    for value in values if isinstance(values, list) else []:
        try:
            dag._path(value)
        except ChefError:
            continue
        kept.append(value)
    return kept[:limit]


def _plan_tasks_from_dispatch(body, prompt, title, agent, action_type, job_id, cfg):
    """1단 총괄셰프가 분배한 tasks 로 다중 팀 작업표를 만든다. 쓸 수 없으면 None(단일 작업 폴백)."""
    raw = body.get("tasks")
    if not isinstance(raw, list) or not raw:
        return None
    tasks, seen = [], set()
    for i, item in enumerate(raw[:8], 1):
        if not isinstance(item, dict):
            continue
        team = str(item.get("team") or "").strip().lower()
        if team not in quickplan.AGENTS:
            continue  # 잘못된 팀은 다른 대장에게 떠넘기지 않고 버린다.
        tid = item.get("task_id")
        if not (isinstance(tid, str) and re.fullmatch(r"[\w-]+", tid)
                and not PureWindowsPath(tid).is_reserved()):
            tid = f"t{i}"
        if tid.casefold() in seen:
            continue
        seen.add(tid.casefold())
        scope = _safe_paths(item.get("write_scope")) or [f"_work/chef/outbox/{job_id}/{tid}/"]
        outputs = [p for p in _safe_paths(item.get("outputs"), 99)
                   if any(PureWindowsPath(p).is_relative_to(s) for s in scope)][:8]
        phase = item.get("phase")
        if phase in ("assemble", "review") and not outputs:
            phase = "work"  # 산출물 없는 조립·검수는 실행 뒤 outputs_missing 으로 실패하므로 낮춘다.
        item_title = item.get("title")
        done = quickplan._texts(item.get("done_criteria"), 6)
        deps = quickplan._texts(item.get("depends_on"), 8)
        tasks.append({
            "task_id": tid,
            "title": item_title.strip()[:80] if isinstance(item_title, str) and item_title.strip() else title,
            "phase": phase if phase in dag.PHASES else "work",
            "action_type": action_type,
            "assignee": {"agent": team,
                         "model": (cfg.get("agents", {}).get(team, {}).get("model")
                                   or local_council.TOP_MODEL_IDS.get(team) or "default")},
            "input": {"spec": prompt, "refs": []},
            "depends_on": deps,
            "write_scope": scope,
            "outputs": outputs,
            "done_criteria": done or [_DONE_DEFAULT],
            "timeout_s": 900,
            "max_attempts": 3,
            "phone_ai": False,
        })
    if not tasks:
        return None
    ids = {t["task_id"] for t in tasks}
    for task in tasks:
        task["depends_on"] = list(dict.fromkeys(
            d for d in task["depends_on"] if d in ids and d != task["task_id"]))
    acceptance = list(dict.fromkeys(d for t in tasks for d in t["done_criteria"]))[:8]
    plan = {
        "version": 1,
        "goal": prompt,
        "chef": {"primary": agent,
                 "backups": [a for a in cfg.get("default_agent_order", list(quickplan.AGENTS)) if a != agent]},
        "risk": "normal" if action_type in approvals.AUTO_ACTIONS else "high",
        "acceptance": acceptance or [_DONE_DEFAULT],
        "tasks": tasks,
    }
    try:
        dag.validate_plan(plan)
    except ChefError:
        return None  # 겹침·순환·중복 출력은 오류 대신 기존 단일 작업으로 물러난다.
    return plan


def dispatch(api, method, path, query, body, *, caller_id=None, caller_role=None,
             caller_kind="custom", loopback=False, human=None):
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
                if human is None:
                    # 서버가 판단한 '사람' 값이 없을 때만(구 호출자) 예전 규칙을 쓴다.
                    human = ((caller_kind == "local" and loopback)
                             or (caller_kind == "legacy" and caller_id == office_callers.LEGACY_CALLER_ID))
                result = _post(api, route, body, actor=actor, channel="pc" if loopback else "phone",
                               human=bool(human))
            else:
                return _error("not_found")
            return 200, dict(ok=True, **result)
    except ChefError as exc:
        resume = method == "POST" and re.fullmatch(r"/api/chef/jobs/[^/]+/resume", path) is not None
        return _error(exc.code, resume=resume, exc=exc)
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


def serve_media(api, handler, query):
    """등록된 미디어 원본 또는 미리보기를 안전하게 스트리밍한다."""
    handler.close_connection = True
    try:
        with api.request():
            params = _query(query)
            media_id = params.get("id", "")
            variant = params.get("variant", "view")
            _require(re.fullmatch(r"[0-9a-f]{64}", media_id))
            _require(variant in ("thumb", "view"))
            items = talkroom.media_index(api.engine.events, job_id=None)
            item = next((row for row in reversed(items) if row.get("sha256") == media_id), None)
            if item is None:
                raise ChefError("media_missing", _ERRORS["media_missing"][1])
            state_root = api.cfg.state_root()
            repo_root = api.cfg.repo_root
            if variant == "thumb" and item.get("thumb"):
                target = _resolve_media_path(item["thumb"], (state_root,))
                if target is None:
                    raise ChefError("media_missing", _ERRORS["media_missing"][1])
                content_type = ("image/jpeg" if target.suffix.lower() in (".jpg", ".jpeg")
                                else (item.get("mime") or "application/octet-stream"))
            else:
                target = _resolve_media_path(item.get("path"), (state_root, repo_root))
                if target is None:
                    raise ChefError("media_missing", _ERRORS["media_missing"][1])
                content_type = item.get("mime") or "application/octet-stream"
            try:
                handle = target.open("rb")
            except FileNotFoundError:
                raise ChefError("media_missing", _ERRORS["media_missing"][1]) from None
            with handle:
                size = os.fstat(handle.fileno()).st_size
                connection = handler.connection
                try:
                    previous_timeout = connection.gettimeout()
                except (OSError, ValueError):
                    return
                try:
                    connection.settimeout(10)
                    handler.send_response(200)
                    handler.send_header("Content-Type", content_type)
                    handler.send_header("Content-Length", str(size))
                    handler.send_header("Cache-Control", "private, max-age=300")
                    handler.send_header("X-Content-Type-Options", "nosniff")
                    handler.send_header("Connection", "close")
                    handler._send_cors_headers()
                    handler.end_headers()
                    while chunk := handle.read(65536):
                        handler.wfile.write(chunk)
                    handler.wfile.flush()
                except (OSError, ValueError):
                    return
                finally:
                    try:
                        connection.settimeout(previous_timeout)
                    except (OSError, ValueError):
                        pass
    except ChefError as exc:
        handler._send_json(*_error(exc.code))
    except Exception:
        handler._send_json(*_error("internal_error"))
