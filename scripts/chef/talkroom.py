"""작업별 이벤트 대화, 멘션 지시와 원본 없는 미디어 색인."""

import hashlib
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import ChefError
from .approvals import Idempotency, _LOCK
from .config import ChefConfig
from .events import EventLog
from .redact import mask_payload
from .store import ChefStore, _check_id, _json, _read

_LABELS = {
    "job.created": "작업을 만들었습니다.", "job.started": "작업을 시작했습니다.",
    "job.queued": "순서를 기다립니다.", "queue.position": "대기 순서가 바뀌었습니다.",
    "job.assembling": "결과를 합칩니다.", "job.reviewing": "결과를 검토합니다.",
    "job.done": "작업을 마쳤습니다.", "job.stopped": "작업을 중단했습니다.",
    "job.completed_with_unread": "읽지 않은 지시가 남은 채 작업이 끝났습니다.",
    "chat.instruction.queued": "다음 실행에 반영할 지시를 저장했습니다.",
    "job.needs_human": "담당자의 확인이 필요합니다.", "job.failed": "작업에 실패했습니다.",
    "task.started": "담당자가 시작했습니다.", "task.done": "담당 업무를 마쳤습니다.",
    "task.progress": "진행 중입니다.", "task.notice": "최근 진행이 없습니다.",
    "task.stalled": "진행이 멈췄습니다.", "task.failed": "담당 업무에 실패했습니다.",
    "task.handed_off": "담당자를 교체했습니다.", "task.retry": "다시 시도합니다.",
    "task.checkpoint": "이어갈 위치를 저장했습니다.", "attempt.stale": "이전 시도의 응답을 제외했습니다.",
    "phone_ai.invited": "폰 AI를 초대했습니다.", "phone_ai.joined": "폰 AI가 입장했습니다.",
    "phone_ai.timeout": "폰 AI 입장 시간이 지났습니다.", "plan.received": "명세를 받았습니다.",
    "approval.pending": "승인을 기다립니다.", "approval.granted": "승인했습니다.",
    "approval.rejected": "거절했습니다.", "approval.expired": "승인 기한이 지났습니다.",
    "media.registered": "미디어를 등록했습니다.",
    "chat.external": "외부 호출자가 메시지를 남겼습니다.",
}
_JOB_STATES = {
    "job.created": "approval_pending", "job.started": "running",
    "phone_ai.invited": "phone_ai_wait", "phone_ai.joined": "approval_pending",
    "approval.pending": "approval_pending", "approval.granted": "ready",
    "job.completed_with_unread": "done",
}
_ERRORS = {"error", "failed", "stalled", "timeout", "needs_human", "expired"}
_MENTION = re.compile(r"(?<!\w)@([\w-]+)")
_STOP = r"(?:중단|중지|멈춰|멈추|정지|\bstop\b)"
_NEGATED_STOP = re.compile(
    rf"(?<!\w)(?:안|못|절대|금지|do\s+not|don't|never|not|no)\s*{_STOP}"
    rf"|{_STOP}\s*(?:은|는|을|를)?\s*(?:하?지|하면)?\s*(?:마|말|않|안|금지|아니|아님|없이)", re.I)
_INTENTS = (("stop", _STOP),
            ("reject", r"거절|반려|거부|승인하지\s*마|\breject\b"),
            ("approve", r"승인|\bapprove\b"), ("edit", r"수정|고쳐|변경|\bedit\b"))


def _rows(events, job_id=None, after=None):
    """기본 조회 건수가 긴 대화의 뒷부분을 잘라내지 않게 한다."""
    return events.since(after, job_id=job_id, limit=sys.maxsize)


def _message(row):
    """이벤트의 원본 순번과 업무 식별자를 유지한 채 대화로 바꾼다."""
    name, actor, data = row["event_type"], row["actor"], row["payload"]
    if name.startswith("approval."):
        kind = "approval"
    elif name == "media.registered":
        kind = "media"
    elif name == "chat.user" or actor == "user":
        kind = "user"
    elif actor in ("worker", "phone-ai", "chef") or name in ("chat.agent", "task.progress"):
        kind = "agent"
    else:
        kind = "system"
    author = data.get("author") or data.get("agent") or data.get("decided_by") or row["model"] or actor
    text = (data.get("text") or data.get("message") or data.get("caption")
            or data.get("error") or _LABELS.get(name, "상태가 바뀌었습니다."))
    msg = dict(job_id=row["job_id"], event_id=row["event_id"], task_id=row["task_id"],
               at=row["server_time"], kind=kind, actor=actor, author=author, text=text,
               status=data.get("status") or name.rsplit(".", 1)[-1])
    if kind == "media":
        msg["media"] = data
    if kind == "approval":
        msg["approval_id"] = data.get("approval_id")
        if data.get("summary"):
            msg["text"] += " " + data["summary"]
    return msg


def timeline(events, job_id, after_event_id=None, limit=200, *, agent=None, kind=None,
             status=None, errors_only=False):
    """업무별 진행 보고는 마지막 한 건만 남기고 원하는 대화를 순서대로 반환한다."""
    messages, progress = {}, {}
    for row in _rows(events, job_id, after_event_id):
        msg, data = _message(row), row["payload"]
        if agent and agent not in (msg["author"], data.get("agent"), data.get("target")):
            continue
        if (kind and msg["kind"] != kind) or (status and msg["status"] != status):
            continue
        if errors_only and not (msg["status"] in _ERRORS or data.get("error")
                                or row["event_type"].rsplit(".", 1)[-1] in _ERRORS):
            continue
        if row["event_type"] == "task.progress":
            messages.pop(progress.get(row["task_id"]), None)
            progress[row["task_id"]] = msg["event_id"]
        messages[msg["event_id"]] = msg
    return list(messages.values())[:max(0, limit)]


def threads(events, limit=50):
    """마지막 활동 순으로 스레드를 묶고 사용자 메시지·읽음 이후의 미확인 건수를 센다."""
    grouped = {}
    for row in _rows(events):
        job_id = row["job_id"]
        if not job_id:
            continue
        thread = grouped.pop(job_id, dict(job_id=job_id, unread=0, status=""))
        msg = _message(row)
        thread.update(last_activity_at=msg["at"], last_event_id=msg["event_id"], text=msg["text"])
        if row["event_type"] in _JOB_STATES:
            thread["status"] = _JOB_STATES[row["event_type"]]
        elif row["event_type"] == "phone_ai.decision" and row["payload"].get("decision") == "start_without":
            thread["status"] = "approval_pending"
        elif row["event_type"].startswith("job."):
            thread["status"] = msg["status"]
        if row["actor"] == "user" or row["event_type"] == "chat.read":
            thread["unread"] = 0
        else:
            thread["unread"] += 1
        grouped[job_id] = thread
    return list(reversed(grouped.values()))[:max(0, limit)]


def _instruction_paths(store, job_id, targets):
    """현재 배정된 미완료 업무에만 지시를 전달한다."""
    _check_id(job_id, r"[\w-]+")
    try:
        job = store.load_job(job_id) if re.fullmatch(r"job_[0-9a-f]{12}", job_id) else {}
    except FileNotFoundError:
        job = {}
    tasks = job.get("tasks", {})
    ids = []
    for task in job.get("plan", {}).get("tasks", []):
        task_id = task["task_id"]
        current = tasks.get(task_id, {}) if isinstance(tasks, dict) else {}
        agent = current.get("agent") or task["assignee"]["agent"]
        if current.get("status") != "done" and (not targets or agent in targets or task_id in targets):
            ids.append(task_id)
    if not job.get("plan"):
        ids = targets or ["all"]
    result = {}
    for task_id in ids:
        _check_id(task_id, r"[\w-]+")
        path = store.jobs / job_id / "instructions" / f"{task_id}.md"
        result[task_id] = store._safe(path)
    return result, bool(job.get("plan"))


def _instructions(store, path):
    """지시 본문과 분리해 메시지별 대기·열람 시각만 보관한다."""
    meta = store._safe(path.with_suffix(".json"))
    return meta, _read(meta)["instructions"] if meta.exists() else []


def instruction_counts(store, job_id):
    """아직 읽지 않은 지시가 있는 과제별로 건수를 반환한다."""
    with _LOCK:
        folder = store._safe(store._dir(job_id) / "instructions")
        counts = {}
        for path in folder.glob("*.json"):
            _, rows = _instructions(store, path)
            pending = sum(row["consumed_at"] is None for row in rows)
            if pending:
                counts[path.stem] = pending
        return counts


def consume_instructions(store, job_id, task_id):
    """제출과 같은 잠금 안에서 누적 지시를 읽고 이번에 읽은 항목만 표시한다."""
    with _LOCK:
        path = store._safe(store._dir(job_id, "instructions", task_id).with_suffix(".md"))
        if not path.exists():
            return ""
        text = path.read_text(encoding="utf-8")
        meta, rows = _instructions(store, path)
        pending = [row for row in rows if row["consumed_at"] is None]
        if pending:
            now = datetime.now(timezone(timedelta(hours=9))).isoformat()
            for row in pending:
                row["consumed_at"] = now
            store._write(meta, _json({"instructions": rows}))
        return text


def submit_message(events, job_id, text, mentions=(), actor="user", idempotency_key=None, *, cfg=None,
                   intent=None, human=True):
    """멘션과 의도를 추출해 기록하고 수정·지시만 실행기의 파일에 추가한다."""
    if not isinstance(text, str) or not text.strip() or not isinstance(actor, str) or not actor.strip():
        raise ChefError("invalid_message", "작성자와 지시 내용을 확인하세요.")
    if len(text) > 4000:
        raise ChefError("instruction_too_long", "지시는 4,000자까지 입력하세요.")
    if intent is not None and intent not in ("instruct", "edit", "stop", "approve", "reject"):
        raise ChefError("invalid_intent", "지시 종류를 확인하세요.")
    if isinstance(mentions, str):
        mentions = (mentions,)
    if not isinstance(mentions, (list, tuple)) or not all(isinstance(m, str) for m in mentions):
        raise ChefError("invalid_message", "멘션 목록을 확인하세요.")
    cfg = cfg or ChefConfig.load()
    store = ChefStore(events.path.parent)
    keys = Idempotency(store, "talkroom", cfg.get("talkroom.idempotency_keep"))
    targets = list(dict.fromkeys([m.lstrip("@") for m in mentions] + _MENTION.findall(text)))

    def submit():
        body = _NEGATED_STOP.sub("", _MENTION.sub("", text))
        action = intent or next((name for name, pat in _INTENTS if re.search(pat, body, re.I)), "instruct")
        target = targets[0] if targets else ""
        paths, planned = {}, False
        # 지시 파일은 사람(PC 사무실·사용자)만 쓸 수 있다. 외부 AI가 보냄 글은 기록만 해
        # 다음 시도 프롬프트에 사용자 지시처럼 주입되지 않게 한다.
        if human and action in ("instruct", "edit"):
            paths, planned = _instruction_paths(store, job_id, targets)
        result = dict(intent=action, target=target)
        if action in ("approve", "reject") and (match := re.search(r"\bapr_[0-9a-f]{12}\b", body)):
            result["approval_id"] = match.group()
        masked = mask_payload(text)
        message = dict(job_id=job_id, task_id=next(iter(paths), ""),
                       actor="user" if human else "external", author=actor,
                       mentions=targets, **result)
        if not human:
            message["caller_trusted"] = False
        event_name = "chat.user" if human else "chat.external"
        try:
            row = events.append(event_name, text=masked, **message)
        except ChefError as exc:
            if exc.code != "payload_too_large":
                raise
            # 이벤트는 4KB까지지만 실행기에는 가림 처리한 전체 지시를 전달한다.
            row = events.append(event_name, text=masked[:512] + "…", truncated=True, **message)
        for task_id, path in paths.items():
            previous = path.read_text(encoding="utf-8") if path.exists() else ""
            store._write(path, previous + masked + "\n")
            if planned:
                meta, rows = _instructions(store, path)
                rows.append(dict(event_id=row["event_id"], queued_at=row["server_time"], consumed_at=None))
                store._write(meta, _json({"instructions": rows}))
                events.append("chat.instruction.queued", job_id=job_id, task_id=task_id,
                              source_event_id=row["event_id"], intent=action, target=target)
        return dict(result, event_id=row["event_id"])

    fingerprint = [text, targets, bool(human)] if intent is None else [text, targets, intent, bool(human)]
    return keys.run([job_id, actor], idempotency_key, fingerprint, submit)


def _mime(header):
    """파일명 대신 컨테이너의 매직 바이트로 형식을 확인한다."""
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if header.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if header.startswith(b"RIFF") and header[8:12] == b"WEBP":
        return "image/webp"
    if header.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if header[4:8] == b"ftyp" and header[8:12] in (b"isom", b"iso2", b"mp41", b"mp42", b"avc1", b"M4V "):
        return "video/mp4"
    if header.startswith(b"\x1a\x45\xdf\xa3") and b"webm" in header:
        return "video/webm"
    return ""


def _thumbnail(handle, cfg, digest):
    """선택 설치된 이미지 모듈이 처리할 수 있을 때만 작은 사본을 만든다."""
    try:
        from PIL import Image
    except ImportError:
        return ""
    relative = f"media/thumbs/{digest}.jpg"
    dest = cfg.state_root() / relative
    if dest.resolve() != dest:
        raise ChefError("invalid_path", "미리보기 저장 경로가 올바르지 않습니다.")
    try:
        with Image.open(handle) as image:
            image.thumbnail((cfg.get("media.thumb_px"),) * 2)
            dest.parent.mkdir(parents=True, exist_ok=True)
            image.convert("RGB").save(dest, "JPEG")
    except (OSError, ValueError, Image.DecompressionBombError):
        return ""
    return relative


def register_media(job_id, path, kind, caption="", *, cfg=None, events=None):
    """검사 후 메타데이터만 기록한다. 서버에서는 실행 중인 엔진의 cfg와 events를 넘긴다."""
    cfg = cfg or ChefConfig.load()
    root = cfg.repo_root
    src = (root / Path(path)).resolve()
    if not src.is_relative_to(root) or not src.is_file():
        raise ChefError("invalid_path", "프로젝트 안의 미디어 파일을 지정하세요.")
    limit = cfg.get("media.max_upload_bytes")
    with src.open("rb") as handle:
        info = os.fstat(handle.fileno())
        size = info.st_size
        if not os.path.samestat(info, src.stat()) or src.resolve() != src:
            raise ChefError("invalid_path", "업로드 파일이 바뀌었습니다.")
        if size > limit:
            raise ChefError("media.too_large", "업로드 크기 제한을 넘었습니다.")
        mime = _mime(handle.read(256))
        if mime not in cfg.get("media.allowed_mime"):
            raise ChefError("media.unsupported_type", "지원하지 않는 미디어 형식입니다.")
        handle.seek(0)
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
        after = os.fstat(handle.fileno())
        if (size, info.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            raise ChefError("invalid_path", "업로드 중 파일이 바뀌었습니다.")
        handle.seek(0)
        thumb = _thumbnail(handle, cfg, digest) if mime.startswith("image/") else ""
    events = events or EventLog(cfg.state_root())
    row = events.append("media.registered", job_id=job_id, path=src.relative_to(root).as_posix(),
                        sha256=digest, bytes=size, mime=mime, kind=kind, caption=mask_payload(caption), thumb=thumb)
    return row["payload"]


def media_index(events, job_id):
    """작업의 미디어 등록 내역을 시간순으로 조회한다."""
    return [row["payload"] for row in _rows(events, job_id) if row["event_type"] == "media.registered"]
