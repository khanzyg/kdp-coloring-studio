"""셰프 이벤트를 순서대로 보존하고 연결 중인 화면에 전송한다."""

import json
import logging
import os
import re
import secrets
import threading
from bisect import bisect_right
from collections import deque
from datetime import datetime, timedelta, timezone
from itertools import islice
from pathlib import Path
from time import monotonic

from office_permissions import preserve_corrupt, restrict_to_owner, write_private_atomic

from . import ChefError
from .config import ChefConfig

_KST = timezone(timedelta(hours=9))
_ACTORS = {"system", "chef", "worker", "user", "phone-ai", "auto", "external"}


def _json(value) -> str:
    """한 줄짜리 JSON을 만들어 용량 계산과 실제 기록에 함께 사용한다."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def _frame(event_id: str, event_type: str, data: dict) -> str:
    """브라우저가 수신할 SSE 프레임을 만든다."""
    return f"id: {event_id}\nevent: {event_type}\ndata: {_json(data)}\n\n"


class EventLog:
    """한 서버의 기록과 실시간 구독을 같은 순번으로 직렬화한다."""

    def __init__(self, root, boot_id=None):
        """메타 파일 갱신 전에 종료된 경우에도 이미 기록한 번호를 재사용하지 않는다."""
        root = Path(root).resolve()
        root.mkdir(parents=True, exist_ok=True)
        self.path = root / "events.jsonl"
        self.meta = root / "events.meta.json"
        for path in (self.path, self.meta, root / "events.meta.json.tmp"):
            if path.resolve() != path:
                raise ChefError("invalid_path", "이벤트 파일에 연결 경로를 사용할 수 없습니다.")
        self.boot_id = boot_id or f"boot-{datetime.now(_KST):%Y%m%dT%H%M%S}-{secrets.token_hex(3)}"
        config = ChefConfig.load()
        self._fsync = config.get("events_fsync")
        self._changed = threading.Condition()
        self._recent = deque(maxlen=config.get("queue_max", 50))
        self._warned = False
        self._sequence = 0
        self._failed_saves = set()
        if self.meta.exists():
            try:
                last = json.loads(self.meta.read_bytes())["last_sequence"]
                if type(last) is not int or last < 0:
                    raise ValueError
                self._sequence = last
            except (KeyError, TypeError, ValueError):
                preserve_corrupt(self.meta)
        self.path.touch(exist_ok=True)
        restrict_to_owner(self.path)
        self._index = []        # (순번, 줄 시작 바이트)
        self._seqs = []         # 위 목록의 순번만 — 이분 검색용
        self._scan_index()

    def _scan_index(self):
        """파일을 한 번만 읽어 순번→바이트 위치 색인을 만들고 마지막 순번을 맞춘다."""
        index, seqs = [], []
        with self.path.open("rb") as handle:
            offset = 0
            for line in handle:
                start = offset
                offset += len(line)
                row = self._parse(line)
                if row is None:
                    continue
                self._sequence = max(self._sequence, row["sequence"])
                index.append((row["sequence"], start))
                seqs.append(row["sequence"])
                if row["event_type"] == "system.save_failed":
                    self._failed_saves.add(row["job_id"])
        self._index, self._seqs = index, seqs
        # 순번이 단조 증가가 아니면(손으로 고친 로그 등) 색인을 쓰지 않고 전체 스캔으로 돈다.
        if any(b <= a for a, b in zip(seqs, seqs[1:])):
            self._index = self._seqs = None

    def save_failed(self, job_id):
        """상태 파일이 갱신되지 않은 경우에도 실패한 실행의 자동 재개를 막는다."""
        with self._changed:
            return job_id in self._failed_saves

    def _parse(self, line):
        """한 줄을 검증해 이벤트로 돌려주고 손상된 줄은 경고 한 번만 남기고 건너뛴다."""
        try:
            row = json.loads(line)
            seq = row["sequence"]
            if (type(seq) is not int or seq < 1 or row["event_id"] != f"evt-{seq:010d}"
                    or not all(isinstance(row[k], str) for k in (
                        "job_id", "task_id", "attempt_id", "boot_id", "server_time", "model"))
                    or row["actor"] not in _ACTORS
                    or not isinstance(row["payload"], dict)
                    or not re.fullmatch(r"[^\r\n]+", row["event_type"])):
                raise ValueError
        except (KeyError, TypeError, ValueError):
            if not self._warned:
                logging.getLogger(__name__).warning("손상된 이벤트 줄을 건너뜁니다.")
                self._warned = True
            return None
        return row

    def _records(self):
        """손상된 줄만 건너뛰되 같은 로그의 경고는 한 번으로 제한한다."""
        with self.path.open("rb") as handle:
            for line in handle:
                row = self._parse(line)
                if row is not None:
                    yield row

    def append(self, event_type, *, job_id="", task_id="", attempt_id="",
               actor="system", model="", **payload) -> dict:
        """이벤트를 디스크에 쓴 후 구독자를 깨우고 마지막 순번을 저장한다."""
        if (not all(isinstance(v, str) for v in (event_type, job_id, task_id, attempt_id, actor, model))
                or actor not in _ACTORS or not re.fullmatch(r"[^\r\n]+", event_type)):
            raise ChefError("invalid_event", "이벤트 종류나 작성자를 확인하세요.")
        try:
            from . import redact
            payload = redact.mask_payload(payload)
            size = len(_json(payload).encode("utf-8"))
        except (TypeError, ValueError, RecursionError) as exc:
            raise ChefError("invalid_event", "이벤트 본문을 JSON으로 저장할 수 없습니다.") from exc
        if size > 4096:
            raise ChefError("payload_too_large", "이벤트 본문은 4KB까지 허용합니다.")
        with self._changed:
            seq = self._sequence + 1
            row = dict(event_id=f"evt-{seq:010d}", sequence=seq, boot_id=self.boot_id,
                       job_id=job_id, task_id=task_id, attempt_id=attempt_id, actor=actor,
                       model=model, event_type=event_type,
                       server_time=datetime.now(_KST).isoformat(), payload=payload)
            line = (_json(row) + "\n").encode("utf-8")
            with self.path.open("a+b") as handle:
                start = os.fstat(handle.fileno()).st_size
                if start:
                    handle.seek(-1, os.SEEK_END)
                    if handle.read(1) != b"\n":
                        line = b"\n" + line
                        start += 1
                handle.write(line)
                handle.flush()
                if self._fsync:
                    os.fsync(handle.fileno())
            self._sequence = seq
            if self._index is not None:
                self._index.append((seq, start))
                self._seqs.append(seq)
            if event_type == "system.save_failed":
                self._failed_saves.add(job_id)
            self._recent.append((seq, job_id, _frame(row["event_id"], event_type, row)))
            self._changed.notify_all()
            write_private_atomic(self.meta, _json({"last_sequence": seq}))
            return row

    def since(self, last_event_id=None, job_id=None, limit=1000) -> list[dict]:
        """지정한 이벤트 다음부터 해당 작업의 기록을 순서대로 반환한다.

        색인된 바이트 위치로 필요한 줄만 읽어, 기록이 길어져도 매 호출이 전체를
        해석하지 않는다(SSE·폴링이 반복되는 긴 작업에서의 병목 제거).
        """
        if last_event_id and (not isinstance(last_event_id, str)
                              or not re.fullmatch(r"evt-\d+", last_event_id)):
            raise ChefError("invalid_event_id", "이벤트 번호를 확인하세요.")
        after = int(last_event_id[4:]) if last_event_id else 0
        with self._changed:
            rows, limit = [], max(0, limit)
            if not limit:
                return rows
            if self._index is None:
                matches = (row for row in self._records() if row["sequence"] > after
                           and (job_id is None or row["job_id"] == job_id))
                return list(islice(matches, limit))
            start = bisect_right(self._seqs, after)
            with self.path.open("rb") as handle:
                for seq, offset in islice(self._index, start, None):
                    if len(rows) >= limit:
                        break
                    handle.seek(offset)
                    row = self._parse(handle.readline())
                    if row is None or row["sequence"] != seq:
                        continue
                    if job_id is None or row["job_id"] == job_id:
                        rows.append(row)
            return rows

    def tail(self, n) -> list[dict]:
        """마지막 정상 기록을 오래된 순으로 반환한다."""
        with self._changed:
            return list(deque(self._records(), maxlen=max(0, n)))

    def latest_id(self) -> str:
        """현재까지 사용한 마지막 이벤트 번호를 반환한다."""
        with self._changed:
            return f"evt-{self._sequence:010d}"

    def snapshot_frame(self, snapshot: dict) -> str:
        """첫 연결용 현재 상태를 이벤트 기록에 추가하지 않고 전송한다."""
        return _frame(self.latest_id(), "snapshot", snapshot)

    def subscribe(self, job_id=None, heartbeat_s=15):
        """호출 시점 이후의 프레임을 구독한다. 느린 수신자는 파일에서 따라잡는다."""
        with self._changed:
            start = self._sequence

        def stream():
            """전송을 기다리는 동안 다른 구독자와 기록자의 잠금을 풀어 둔다."""
            cursor = start
            deadline = monotonic() + heartbeat_s
            while True:
                with self._changed:
                    if not self._changed.wait_for(lambda: self._sequence > cursor, deadline - monotonic()):
                        frames = [": ping\n\n"]
                    elif cursor + 1 < self._recent[0][0]:
                        frames = [_frame(r["event_id"], r["event_type"], r)
                                  for r in self._records() if r["sequence"] > cursor
                                  and (job_id is None or r["job_id"] == job_id)]
                    else:
                        frames = [frame for seq, job, frame in self._recent
                                  if seq > cursor and (job_id is None or job == job_id)]
                    cursor = self._sequence
                if not frames and monotonic() >= deadline:
                    frames = [": ping\n\n"]
                if frames:
                    yield from frames
                    deadline = monotonic() + heartbeat_s

        return stream()
