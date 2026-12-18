"""PC 통합 톡방의 우체통 스냅샷과 전송 대기열. 한 서버가 저장소 하나를 공유한다."""
from __future__ import annotations

import json
import os
import re
import tempfile
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from http import HTTPStatus
from pathlib import Path

KST = timezone(timedelta(hours=9))
KEY = re.compile(r"[A-Za-z0-9_.:-]{1,120}")
# 색상용 colorToken 등 일반 메타데이터는 유지하고 인증 필드나 자격 증명은 거절한다.
_KEY_OR_SECRET = (
    r'(?i)"(?:(?:access|refresh|auth|api|bridge|office|id|client|private)[_-]?)?'
    r'(?:token|secret|password|api[_-]?key|authorization|cookie)"\s*:'
    r'|\bsk-[\w.-]{16,}'
)
# 우체통 캐시는 남이 쓴 글이라 'Bearer fetch' 같은 문장이 정상이다. JSON 직렬화본에서
# 따옴표가 이스케이프되지 않는 것은 실제 키뿐이라, 키 이름과 비밀값 형태만 거절한다.
MAILBOX_CREDENTIAL = re.compile(_KEY_OR_SECRET)
CREDENTIAL = re.compile(
    _KEY_OR_SECRET + r'|\bbearer\s+\S+|\b(?:token|secret|password|api[_-]?key)\s*=\s*\S+')


class TalkError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code
        self.status = {
            "not_found": HTTPStatus.NOT_FOUND,
            "idempotency_conflict": HTTPStatus.CONFLICT,
            "storage_failed": HTTPStatus.INSUFFICIENT_STORAGE,
        }.get(code, HTTPStatus.BAD_REQUEST)


def _encode(value, error: str, pattern: re.Pattern = CREDENTIAL) -> bytes:
    try:
        text = json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        if pattern.search(text):
            raise TalkError(error)
        return text.encode("utf-8")
    except (TypeError, ValueError, RecursionError):
        raise TalkError(error) from None


class TalkStore:
    def __init__(self, root=None, data_dir=None):
        base = Path(root) if root is not None else Path(__file__).resolve().parents[1]
        self.data_dir = Path(data_dir or os.environ.get("MUNCHI_TALK_DIR") or base / "_work" / "office_talk")
        self.lock = threading.Lock()

    def read(self, name, default):
        try:
            data = json.loads((self.data_dir / name).read_bytes())
        except FileNotFoundError:
            return default
        except (OSError, ValueError, RecursionError):
            raise TalkError("storage_failed") from None
        if not isinstance(data, type(default)):
            raise TalkError("storage_failed")
        return data

    def write(self, name, value, pattern: re.Pattern = CREDENTIAL):
        raw = _encode(value, "storage_failed", pattern)
        try:
            self.data_dir.mkdir(parents=True, exist_ok=True)
            tmp = tempfile.NamedTemporaryFile(dir=self.data_dir, delete=False)
            path = Path(tmp.name)
            try:
                with tmp:
                    tmp.write(raw)
                    tmp.flush()
                    os.fsync(tmp.fileno())
                os.replace(path, self.data_dir / name)
            finally:
                path.unlink(missing_ok=True)
        except OSError:
            raise TalkError("storage_failed") from None


OUTBOX_FIELDS = ("id", "idempotency_key", "status", "text", "reply_to", "origin_uid")


def _load_outbox(store: TalkStore) -> list:
    # 루트 타입만 맞는 손상 파일이 KeyError(500)로 새지 않게 저장 오류로 통일한다.
    items = store.read("outbox.json", [])
    if any(not isinstance(item, dict) or any(field not in item for field in OUTBOX_FIELDS)
           for item in items):
        raise TalkError("storage_failed")
    return items


def get_mailbox(store: TalkStore) -> dict:
    with store.lock:
        cache = store.read("mailbox.json", {"rows": [], "syncedAt": 0})
        if not isinstance(cache.get("rows"), list) or "syncedAt" not in cache:
            raise TalkError("storage_failed")
        return {"ok": True, "rows": cache["rows"], "syncedAt": cache["syncedAt"], "source": "cache"}


def sync_mailbox(store: TalkStore, rows) -> dict:
    if not isinstance(rows, list) or len(rows) > 200:
        raise TalkError("bad_rows")
    for row in rows:
        if (not isinstance(row, dict)
                or any(not isinstance(row.get(field), str) or not row[field].strip()
                       for field in ("id", "source"))
                or not isinstance(row.get("text"), str) or len(row["text"]) > 4000):
            raise TalkError("bad_rows")
    if len(_encode(rows, "bad_rows", MAILBOX_CREDENTIAL)) > 400 * 1024:
        raise TalkError("bad_rows")
    with store.lock:
        now = time.time()
        store.write("mailbox.json", {"rows": rows, "syncedAt": now}, MAILBOX_CREDENTIAL)
        return {"ok": True, "count": len(rows), "syncedAt": now}


def enqueue_outbox(store: TalkStore, body) -> dict:
    if not isinstance(body, dict) or body.get("target") != "mailbox":
        raise TalkError("bad_target")
    key, text = body.get("idempotency_key"), body.get("text")
    reply, origin = body.get("reply_to"), body.get("origin_uid")
    if (not isinstance(key, str) or not KEY.fullmatch(key)
            or not isinstance(text, str) or not 1 <= len(text.strip()) <= 8000
            or any(v is not None and (not isinstance(v, str) or len(v) > 160)
                   for v in (reply, origin))):
        raise TalkError("bad_message")
    message = {"text": text.strip(), "reply_to": reply, "origin_uid": origin}
    _encode([key, message], "bad_message")
    with store.lock:
        items = _load_outbox(store)
        for item in items:
            if item["idempotency_key"] == key:
                if any(item[field] != value for field, value in message.items()):
                    raise TalkError("idempotency_conflict")
                return {"ok": True, "item": item}
        item = {"id": "tout_" + uuid.uuid4().hex[:12], "idempotency_key": key,
                "target": "mailbox", **message, "created_at": datetime.now(KST).isoformat(),
                "status": "queued"}
        items.append(item)
        store.write("outbox.json", items)
        return {"ok": True, "item": item}


def list_outbox(store: TalkStore) -> dict:
    with store.lock:
        items = _load_outbox(store)
        return {"ok": True, "items": [item for item in items if item["status"] == "queued"][:100]}


def mark_outbox_done(store: TalkStore, body) -> dict:
    if not isinstance(body, dict) or ("id" in body) == ("idempotency_key" in body):
        raise TalkError("bad_message")
    field = "id" if "id" in body else "idempotency_key"
    if not isinstance(body[field], str) or not KEY.fullmatch(body[field]):
        raise TalkError("bad_message")
    with store.lock:
        items = _load_outbox(store)
        queued = [item for item in items if item["status"] == "queued"]
        for index, item in enumerate(queued):
            if item[field] == body[field]:
                queued.pop(index)
                # item 은 items 와 같은 dict 라서 상태를 바꾸기 전에 모아야 2벌 저장되지 않는다.
                delivered = [row for row in items if row["status"] == "delivered"]
                # 완료 순서로 보관해야 늦게 전송된 오래된 요청도 재전송을 막을 수 있다.
                item.update(status="delivered", delivered_at=datetime.now(KST).isoformat())
                store.write("outbox.json", queued + delivered[-499:] + [item])
                return {"ok": True, "item": item}
        raise TalkError("not_found")
