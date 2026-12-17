"""협업 사무실 공유 안건·메시지 보드.

외부 AI(뭉치·키링·뮤즈 등)와 PC 4대장(코덱스·클로드·제미나이·그록), 그리고 PC 화면이
같은 안건 목록과 대화 기록을 함께 읽고 쓴다. 표준 라이브러리만 쓴다.

구조
- 안건(topic) 하나에 메시지(message)가 차례로 쌓인다.
- 모든 글에는 누가 썼는지(author: id·이름·아이콘)와 전체 일련번호(seq)가 붙는다.
  seq 는 보드 전체에서 하나씩 올라가므로 "지난번에 본 번호 이후만 주세요"가 된다.
- 4대장은 CLI 라서 직접 HTTP 를 부르지 않는다. 대신 POST /run 에 board_id 를 주면
  서버가 그 안건의 대화 기록을 회의 자료로 붙여 주고, 끝나면 각자의 답변을 그 안건에
  본인 이름으로 올린다.

API (모두 Bearer 토큰 또는 PC 화면)
  GET  /api/board                      안건 목록 (?status=open|closed|all, ?since=<seq>)
  POST /api/board                      안건 만들기 {"title", "body"?, "project_id"?, "invite"?: "all"|[id]}
  POST /api/board/<id>/invite          외부 AI 초대 {"callers": "all"|[id]}
  GET  /api/board/inbox                열린 안건 중 (1) 내가 아직 안 본 글이 있거나 (2) 나를 초대한 안건(답을 했어도 남는다)
  GET  /api/board/<id>                 안건 + 메시지 (?after=<seq> 이후 것만). 읽으면 '확인함' 표시
  POST /api/board/<id>/messages        글 남기기 {"text", "reply_to"?, "clientMessageId"?}
  POST /api/board/<id>/status          열기·닫기 {"status": "open"|"closed"}
"""
from __future__ import annotations

import json
import logging
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from http import HTTPStatus
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from office_permissions import preserve_corrupt, write_private_atomic

_LOG = logging.getLogger(__name__)

BOARD_FILE_NAME = ".office_board.json"

MAX_TOPICS = 200
MAX_MESSAGES_PER_TOPIC = 400
MAX_TITLE_CHARS = 200
MAX_TEXT_CHARS = 8000
MAX_BOARD_CONTEXT_CHARS = 24000
STATUSES = ("open", "closed")
BOARD_PREFIX = "/api/board"

_KST = timezone(timedelta(hours=9))


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, _KST).isoformat(timespec="seconds")


def _author(caller: Optional[Dict[str, Any]]) -> Dict[str, str]:
    caller = caller or {}
    return {"id": str(caller.get("id") or "unknown"), "name": str(caller.get("name") or ""),
            "icon": str(caller.get("icon") or "")}


class BoardError(ValueError):
    """잘못된 요청. code 는 응답의 error 칸에 그대로 나간다."""

    def __init__(self, code: str, detail: str, status: int = HTTPStatus.BAD_REQUEST) -> None:
        super().__init__(detail)
        self.code, self.detail, self.status = code, detail, int(status)


class BoardStore:
    """안건·메시지 저장소. 파일 경로가 없으면 메모리에만 둔다(시험용)."""

    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = Path(path) if path else None
        self._lock = threading.Lock()
        self._topics: List[Dict[str, Any]] = []
        self._seq = 0
        self.problems: List[str] = []
        self._needs_preserve = False   # 손상 원본을 아직 보존하지 못함 → 저장 전에 다시 시도
        self._load()

    # -- 파일 -----------------------------------------------------------
    def _load(self) -> None:
        if not self.path or not self.path.is_file():
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("최상위가 객체가 아닙니다")
        except (OSError, ValueError) as exc:
            # 빈 보드로 시작하되, 다음 저장이 손상 원본을 덮어쓰기 전에 사본을 남긴다.
            try:
                kept = str(preserve_corrupt(self.path))
            except OSError as copy_exc:
                kept, self._needs_preserve = f"보존 실패({type(copy_exc).__name__})", True
            self.problems = [f"안건 보드 파일이 손상되어 빈 보드로 시작합니다"
                             f"({type(exc).__name__}). 원본 보존: {kept}"]
            _LOG.error(self.problems[0])
            return
        topics = data.get("topics")
        clean = []
        for topic in topics if isinstance(topics, list) else []:
            if (isinstance(topic, dict) and isinstance(topic.get("id"), str)
                    and isinstance(topic.get("title"), str)
                    and isinstance(topic.get("messages"), list)):
                topic["messages"] = [m for m in topic["messages"]
                                     if isinstance(m, dict) and isinstance(m.get("text"), str)]
                clean.append(topic)
        self._topics = clean[-MAX_TOPICS:]
        seqs = [int(t.get("seq") or 0) for t in self._topics]
        seqs += [int(m.get("seq") or 0) for t in self._topics for m in t["messages"]]
        self._seq = max([int(data.get("seq") or 0)] + seqs)

    def _commit_locked(self, topics: List[Dict[str, Any]], seq: int) -> None:
        """먼저 디스크에 쓰고(fsync), 성공했을 때만 메모리를 바꾼다."""
        if self.path:
            if self._needs_preserve:
                preserve_corrupt(self.path)   # 실패하면 OSError — 손상 원본을 덮어쓰지 않는다
                self._needs_preserve = False
            write_private_atomic(self.path, json.dumps(
                {"version": 1, "seq": seq, "topics": topics}, ensure_ascii=False, indent=1))
        self._topics, self._seq = topics, seq

    # -- 내보내기 --------------------------------------------------------
    @staticmethod
    def _summary(topic: Dict[str, Any]) -> Dict[str, Any]:
        messages = topic["messages"]
        last = messages[-1] if messages else None
        return {
            "id": topic["id"], "title": topic["title"], "status": topic["status"],
            "project_id": topic.get("project_id", ""),
            "author": dict(topic["author"]),
            "created_at": topic["created_at"], "updated_at": topic["updated_at"],
            "seq": topic["seq"], "message_count": len(messages),
            "participants": sorted({m["author"]["id"] for m in messages} | {topic["author"]["id"]}),
            # 누가 어디까지 봤는지: {호출자 id: {"seq": 본 마지막 번호, "at": 본 시각}}
            "reads": {k: dict(v) for k, v in (topic.get("reads") or {}).items()},
            # 이 안건에 초대된 외부 AI id 목록(초대됨 → 확인함 → 답변함 을 화면이 그린다)
            "invited": list(topic.get("invited") or []),
            "last_message": ({"author": dict(last["author"]), "text": last["text"][:160],
                              "created_at": last["created_at"], "seq": last["seq"]} if last else None),
        }

    def seq(self) -> int:
        with self._lock:
            return self._seq

    def list_topics(self, status: str = "open", since: int = 0, limit: int = 50) -> List[Dict[str, Any]]:
        with self._lock:
            rows = [self._summary(t) for t in self._topics
                    if (status == "all" or t["status"] == status) and t["seq"] > since]
        rows.sort(key=lambda r: r["seq"], reverse=True)
        return rows[:max(1, min(int(limit), MAX_TOPICS))]

    def get_topic(self, topic_id: str, after: int = 0) -> Optional[Dict[str, Any]]:
        with self._lock:
            for topic in self._topics:
                if topic["id"] == topic_id:
                    out = self._summary(topic)
                    out["body"] = topic.get("body", "")
                    out["messages"] = [dict(m, author=dict(m["author"]))
                                       for m in topic["messages"] if m["seq"] > after]
                    return out
        return None

    def invite(self, topic_id: str, caller_ids: List[str],
               by: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        """안건에 외부 AI 를 초대한다. 이미 초대된 id 는 건너뛴다."""
        with self._lock:
            topics = [dict(t) for t in self._topics]
            for topic in topics:
                if topic["id"] != topic_id:
                    continue
                current = list(topic.get("invited") or [])
                fresh = [cid for cid in caller_ids if cid not in current]
                if fresh:
                    seq = self._seq + 1
                    now = _iso(time.time())
                    who = _author(by)
                    note = {"id": "bm_" + uuid.uuid4().hex[:10], "seq": seq, "kind": "system",
                            "author": who, "created_at": now, "job_id": "", "reply_to": "",
                            "text": "초대: " + ", ".join(fresh)}
                    topic["messages"] = (topic["messages"] + [note])[-MAX_MESSAGES_PER_TOPIC:]
                    topic["invited"] = current + fresh
                    topic["reads"] = {**(topic.get("reads") or {}), who["id"]: {"seq": seq, "at": now}}
                    topic.update(updated_at=now, seq=seq)
                    self._commit_locked(topics, seq)
                return self._summary(topic)
        raise BoardError("topic_not_found", "그런 안건이 없습니다.", HTTPStatus.NOT_FOUND)

    def mark_read(self, topic_id: str, caller: Optional[Dict[str, Any]]) -> None:
        """호출자가 이 안건을 지금 글까지 봤다고 적는다(이미 다 봤으면 디스크에 쓰지 않는다)."""
        cid = _author(caller)["id"]
        with self._lock:
            topics = [dict(t) for t in self._topics]
            for topic in topics:
                if topic["id"] != topic_id:
                    continue
                reads = dict(topic.get("reads") or {})
                if int((reads.get(cid) or {}).get("seq") or 0) >= topic["seq"]:
                    return
                reads[cid] = {"seq": topic["seq"], "at": _iso(time.time())}
                topic["reads"] = reads
                try:
                    self._commit_locked(topics, self._seq)
                except OSError:
                    pass  # 읽음 표시는 부가 정보 — 저장 실패가 조회를 막지 않게 한다
                return

    def inbox(self, caller: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """열린 안건 중 (1) 내가 아직 안 본 글이 있거나 (2) 나를 초대한 안건(답을 했어도 남는다)."""
        cid = _author(caller)["id"]
        out = []
        with self._lock:
            for topic in self._topics:
                if topic["status"] != "open":
                    continue
                seen = int(((topic.get("reads") or {}).get(cid) or {}).get("seq") or 0)
                invited_me = cid in (topic.get("invited") or [])
                # 초대받은 열린 안건은 답을 했든 읽었든 닫힐 때까지 남는다.
                # (단, 내가 올린 안건은 초대 목록에 본인이 끼어 있어도 계속 붙잡아 두지 않는다.)
                keep_invited = invited_me and topic["author"]["id"] != cid
                if topic["seq"] <= seen and not keep_invited:
                    continue
                row = self._summary(topic)
                fresh = [m for m in topic["messages"] if m["seq"] > seen and m["author"]["id"] != cid]
                row["unread_count"] = len(fresh) + (1 if topic["author"]["id"] != cid and seen == 0 else 0)
                row["invited_me"] = invited_me
                if row["unread_count"] or keep_invited:
                    out.append(row)
        out.sort(key=lambda r: (not r["invited_me"], r["seq"]))   # 나를 초대한 안건 먼저
        return out

    def stats(self) -> Dict[str, int]:
        with self._lock:
            return {"open": sum(1 for t in self._topics if t["status"] == "open"),
                    "total": len(self._topics), "seq": self._seq}

    # -- 쓰기 -----------------------------------------------------------
    @staticmethod
    def _clean_text(value: Any, field: str, limit: int, required: bool = True) -> str:
        if value is None and not required:
            return ""
        if not isinstance(value, str) or (required and not value.strip()):
            raise BoardError(f"{field}_required", f"'{field}' 에 내용을 넣어 주세요.")
        if len(value) > limit:
            raise BoardError(f"{field}_too_long", f"'{field}' 는 {limit:,}자 이하여야 합니다.")
        return value.strip()

    def create_topic(self, title: Any, body: Any, caller: Optional[Dict[str, Any]],
                     project_id: str = "") -> Dict[str, Any]:
        title = " ".join(self._clean_text(title, "title", MAX_TITLE_CHARS).split())
        body = self._clean_text(body, "body", MAX_TEXT_CHARS, required=False)
        now = _iso(time.time())
        with self._lock:
            seq = self._seq + 1
            topic = {"id": "top_" + uuid.uuid4().hex[:10], "title": title, "body": body,
                     "status": "open", "project_id": project_id, "author": _author(caller),
                     "created_at": now, "updated_at": now, "seq": seq, "messages": [],
                     "reads": {_author(caller)["id"]: {"seq": seq, "at": now}}}
            topics = self._topics + [topic]
            if len(topics) > MAX_TOPICS:
                # 닫힌 안건 중 가장 오래된 것부터 비운다. 전부 열려 있으면 가장 오래된 것.
                closed = [t for t in topics if t["status"] == "closed"]
                victim = (closed or topics)[0]
                topics = [t for t in topics if t is not victim]
            self._commit_locked(topics, seq)
            return self._summary(topic)

    def add_message(self, topic_id: str, text: Any, caller: Optional[Dict[str, Any]],
                    kind: str = "message", job_id: str = "",
                    reply_to: Any = None, client_message_id: Any = None) -> Dict[str, Any]:
        return self.add_message_once(topic_id, text, caller, kind, job_id, reply_to,
                                     client_message_id)[0]

    def add_message_once(self, topic_id: str, text: Any, caller: Optional[Dict[str, Any]],
                         kind: str = "message", job_id: str = "", reply_to: Any = None,
                         client_message_id: Any = None) -> Tuple[Dict[str, Any], bool]:
        """저장된 글과 신규 여부를 돌려준다. 재전송은 타임라인에도 한 번만 남긴다."""
        text = self._clean_text(text, "text", MAX_TEXT_CHARS)
        if client_message_id is not None:
            client_message_id = self._clean_text(client_message_id, "clientMessageId", 120)
        if reply_to is not None and not isinstance(reply_to, str):
            raise BoardError("bad_reply_to", "'reply_to' 는 메시지 id 문자열이어야 합니다.")
        with self._lock:
            topics = [dict(t) for t in self._topics]
            for topic in topics:
                if topic["id"] != topic_id:
                    continue
                if kind == "message" and client_message_id:
                    author_id = _author(caller)["id"]
                    for item in topic["messages"]:
                        if (item.get("clientMessageId") == client_message_id
                                and item.get("author", {}).get("id") == author_id):
                            if item["text"] != text or item.get("reply_to") != (reply_to or ""):
                                raise BoardError("idempotency_conflict", "같은 키로 다른 글을 보냈습니다.",
                                                 HTTPStatus.CONFLICT)
                            return dict(item), False
                if kind == "answer" and job_id:
                    # Check under the same lock as append, even after a lost response.
                    author_id = _author(caller)["id"]
                    for item in topic["messages"]:
                        if (item.get("kind") == kind and item.get("job_id") == job_id
                                and item.get("author", {}).get("id") == author_id):
                            return dict(item), False
                if topic["status"] != "open" and kind == "message":
                    raise BoardError("topic_closed", "닫힌 안건입니다. 먼저 다시 열어 주세요.",
                                     HTTPStatus.CONFLICT)
                if reply_to and not any(m["id"] == reply_to for m in topic["messages"]):
                    raise BoardError("bad_reply_to", "'reply_to' 메시지를 이 안건에서 찾지 못했습니다.")
                seq = self._seq + 1
                now = _iso(time.time())
                message = {"id": "bm_" + uuid.uuid4().hex[:10], "seq": seq, "kind": kind,
                           "author": _author(caller), "text": text, "created_at": now,
                           "job_id": job_id, "reply_to": reply_to or ""}
                if kind == "message" and client_message_id:
                    message["clientMessageId"] = client_message_id
                topic["messages"] = (topic["messages"] + [message])[-MAX_MESSAGES_PER_TOPIC:]
                topic["updated_at"], topic["seq"] = now, seq
                topic["reads"] = {**(topic.get("reads") or {}),
                                  message["author"]["id"]: {"seq": seq, "at": now}}
                self._commit_locked(topics, seq)
                return dict(message), True
        raise BoardError("topic_not_found", "그런 안건이 없습니다.", HTTPStatus.NOT_FOUND)

    def set_status(self, topic_id: str, status: Any, caller: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        if status not in STATUSES:
            raise BoardError("bad_status", "'status' 는 open 또는 closed 여야 합니다.")
        with self._lock:
            topics = [dict(t) for t in self._topics]
            for topic in topics:
                if topic["id"] != topic_id:
                    continue
                if topic["status"] != status:
                    seq = self._seq + 1
                    now = _iso(time.time())
                    who = _author(caller)
                    note = {"id": "bm_" + uuid.uuid4().hex[:10], "seq": seq, "kind": "system",
                            "author": who, "created_at": now, "job_id": "", "reply_to": "",
                            "text": "안건을 닫았습니다." if status == "closed" else "안건을 다시 열었습니다."}
                    topic["messages"] = (topic["messages"] + [note])[-MAX_MESSAGES_PER_TOPIC:]
                    topic.update(status=status, updated_at=now, seq=seq)
                    self._commit_locked(topics, seq)
                return self._summary(topic)
        raise BoardError("topic_not_found", "그런 안건이 없습니다.", HTTPStatus.NOT_FOUND)

    # -- 4대장 연결 ------------------------------------------------------
    def context_text(self, topic_id: str, limit: int = MAX_BOARD_CONTEXT_CHARS) -> Optional[str]:
        """회의 자료에 붙일 안건 기록. 길면 최근 글을 남기고 앞쪽을 줄인다."""
        topic = self.get_topic(topic_id)
        if topic is None:
            return None
        head = f"[공유 안건 보드] {topic['title']} (작성: {topic['author']['name'] or topic['author']['id']})"
        if topic.get("body"):
            head += "\n" + topic["body"]
        lines: List[str] = []
        used = len(head)
        for message in reversed(topic["messages"]):
            who = message["author"]["name"] or message["author"]["id"]
            line = f"- {who} ({message['created_at']}): {message['text']}"
            if used + len(line) + 1 > limit:
                lines.append("- (이전 글은 길어서 생략)")
                break
            lines.append(line)
            used += len(line) + 1
        return head + ("\n" + "\n".join(reversed(lines)) if lines else "")


# ------------------------------------------------------------------ HTTP
def _int_query(query: Dict[str, List[str]], key: str) -> int:
    try:
        return max(0, int((query.get(key) or ["0"])[0]))
    except ValueError:
        return 0


def _resolve_invitees(handler: Any, raw: Any) -> List[str]:
    """'all' 또는 id 목록을 등록된(막히지 않은) 외부 AI id 목록으로 바꾼다."""
    known = [e["id"] for e in handler.server.callers.entries() if e.get("enabled", True)]
    if raw in (None, "", []):
        return []
    if raw == "all":
        return known
    if not isinstance(raw, list) or not all(isinstance(x, str) for x in raw):
        raise BoardError("bad_invite", "'invite' 는 \"all\" 또는 외부 AI id 목록이어야 합니다.")
    wanted = [x.strip().lower() for x in raw]
    unknown = [x for x in wanted if x not in known]
    if unknown:
        raise BoardError("bad_invite", "등록되지 않은 외부 AI: " + ", ".join(unknown))
    return wanted


def handle_board(handler: Any, method: str, path: str, query: Dict[str, List[str]],
                 caller: Optional[Dict[str, Any]]) -> None:
    """/api/board 아래 요청 처리. handler 는 BridgeHandler(응답·본문 읽기 함수를 빌려 쓴다)."""
    board: BoardStore = handler.server.board
    rest = path[len(BOARD_PREFIX):].strip("/")
    parts = rest.split("/") if rest else []
    try:
        if method == "GET" and not parts:
            status = (query.get("status") or ["open"])[0]
            if status not in STATUSES + ("all",):
                raise BoardError("bad_status", "'status' 는 open, closed, all 중 하나여야 합니다.")
            topics = board.list_topics(status, _int_query(query, "since"))
            handler._send_json(HTTPStatus.OK, {"ok": True, "status": status, "seq": board.seq(),
                                               "count": len(topics), "topics": topics})
        elif method == "GET" and parts == ["inbox"]:
            topics = board.inbox(caller)
            handler._send_json(HTTPStatus.OK, {
                "ok": True, "seq": board.seq(), "count": len(topics), "topics": topics,
                "hint": "각 안건을 GET /api/board/<id> 로 읽고, POST /api/board/<id>/messages 로 답하세요."})
        elif method == "GET" and len(parts) == 1:
            if (caller or {}).get("kind") != "local":
                board.mark_read(parts[0], caller)   # PC 화면이 들여다본 것은 읽음으로 치지 않는다
            topic = board.get_topic(parts[0], _int_query(query, "after"))
            if topic is None:
                raise BoardError("topic_not_found", "그런 안건이 없습니다.", HTTPStatus.NOT_FOUND)
            topic["media"] = handler.server.board_media(parts[0])
            handler._send_json(HTTPStatus.OK, {"ok": True, "seq": board.seq(), "topic": topic})
        elif method == "POST" and not parts:
            data = handler._read_json()
            if data is None:
                return
            project_id = data.get("project_id") or ""
            if not isinstance(project_id, str) or (
                    project_id and not handler.server.projects.get(project_id)):
                raise BoardError("bad_project", "등록된 프로젝트를 찾지 못했습니다.")
            invitees = _resolve_invitees(handler, data.get("invite"))
            topic = board.create_topic(data.get("title"), data.get("body"), caller, project_id)
            if invitees:
                topic = board.invite(topic["id"], invitees, caller)
            handler.server.add_timeline("board", f"새 안건 · {topic['title'][:80]}",
                                        agent="mungchi", caller=caller)
            handler._send_json(HTTPStatus.CREATED, {"ok": True, "topic": topic})
        elif method == "POST" and len(parts) == 2 and parts[1] == "messages":
            data = handler._read_json()
            if data is None:
                return
            message, created = board.add_message_once(
                parts[0], data.get("text"), caller, reply_to=data.get("reply_to"),
                client_message_id=data.get("clientMessageId"))
            if created:
                handler.server.add_timeline("board", f"안건 글 · {message['text'][:80]}",
                                            agent="mungchi", caller=caller)
            handler._send_json(HTTPStatus.CREATED, {"ok": True, "message": message})
        elif method == "POST" and len(parts) == 2 and parts[1] == "invite":
            data = handler._read_json()
            if data is None:
                return
            invitees = _resolve_invitees(handler, data.get("callers", data.get("invite")))
            if not invitees:
                raise BoardError("bad_invite", "초대할 외부 AI 가 없습니다. 먼저 등록해 주세요.")
            topic = board.invite(parts[0], invitees, caller)
            handler.server.add_timeline("board", f"안건 초대 · {topic['title'][:60]} · {', '.join(invitees)}",
                                        agent="mungchi", caller=caller)
            handler._send_json(HTTPStatus.OK, {"ok": True, "topic": topic})
        elif method == "POST" and len(parts) == 2 and parts[1] == "status":
            data = handler._read_json()
            if data is None:
                return
            topic = board.set_status(parts[0], data.get("status"), caller)
            handler._send_json(HTTPStatus.OK, {"ok": True, "topic": topic})
        else:
            handler._not_found()
    except BoardError as exc:
        if exc.status == HTTPStatus.BAD_REQUEST:
            handler._bad_request(exc.code, exc.detail)
        else:
            handler._send_json(exc.status, {"ok": False, "error": exc.code, "detail": exc.detail})
    except OSError:
        handler._send_json(HTTPStatus.INSUFFICIENT_STORAGE,
                           {"ok": False, "error": "storage_failed",
                            "detail": "안건 보드를 디스크에 저장하지 못했습니다."})


def post_job_answers(board: BoardStore, snapshot: Dict[str, Any],
                     agent_callers: Dict[str, Dict[str, Any]]) -> int:
    """board_id 가 붙은 회의가 끝나면 4대장 답변을 그 안건에 각자 이름으로 올린다."""
    topic_id = snapshot.get("board_id") or ""
    if not topic_id:
        return 0
    posted = 0
    for key, text in (snapshot.get("answers") or {}).items():
        text = (text or "").strip()
        if not text:
            continue
        if len(text) > MAX_TEXT_CHARS:
            text = text[:MAX_TEXT_CHARS - 40].rstrip() + "\n…(전체는 회의록에서 확인)"
        try:
            board.add_message(topic_id, text, agent_callers.get(key) or {"id": key, "name": key},
                              kind="answer", job_id=str(snapshot.get("job_id") or ""))
            posted += 1
        except (BoardError, OSError):
            break  # 안건이 지워졌거나 저장 실패 — 회의 자체는 정상 종료로 둔다
    return posted
