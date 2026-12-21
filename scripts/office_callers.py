"""협업 사무실 호출자(외부 AI) 명부와 권한 등급.

외부 모바일 AI(뭉치·키링·뮤즈 등)가 각자 자기 Bearer 토큰으로 사무실에 들어오게 한다.
표준 라이브러리만 쓴다(외부 패키지 없음).

핵심 약속
- 기존 단일 토큰(--token / .office_bridge.secret)은 그대로 통한다. 그 토큰은 호출자
  "mungchi"(뭉치), 등급 exec 로 간주하므로 지금까지의 동작이 하나도 바뀌지 않는다.
- 새 호출자는 .office_callers.json 에 등록한다. 토큰 원문은 저장하지 않고 SHA-256 만 둔다.
  토큰은 등록(add)·재발급(rotate) 때 딱 한 번만 화면에 나온다.
- 등급은 세 단계다: read(조회만) < council(회의 /run·보드 글쓰기·메모) < exec(실행 /exec 까지).
- 파일을 고치면 서버 재시작 없이 다음 요청부터 반영된다(수정 시각을 보고 다시 읽는다).

명령줄
  python scripts/office_callers.py add --id keyring --name 키링 --icon 🔑 --role council
  python scripts/office_callers.py list
  python scripts/office_callers.py role --id keyring --role exec
  python scripts/office_callers.py rotate --id keyring
  python scripts/office_callers.py disable --id keyring      (enable 로 되돌림)
  python scripts/office_callers.py remove --id keyring
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import logging
import re
import secrets
import sys
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from office_permissions import preserve_corrupt, write_private_atomic

_LOG = logging.getLogger(__name__)

CALLERS_FILE_NAME = ".office_callers.json"

ROLE_READ = "read"
ROLE_COUNCIL = "council"
ROLE_EXEC = "exec"
ROLE_ORDER = (ROLE_READ, ROLE_COUNCIL, ROLE_EXEC)
ROLE_LABELS = {ROLE_READ: "조회 전용", ROLE_COUNCIL: "회의 참여", ROLE_EXEC: "실행 허용"}

LEGACY_CALLER_ID = "mungchi"   # 기존 단일 토큰의 주인
LOCAL_CALLER_ID = "pc"         # PC 에서 연 사무실 화면
SYSTEM_CALLER_ID = "system"

MAX_CALLERS = 32
MAX_NAME_CHARS = 24
MAX_ICON_CHARS = 8
MIN_TOKEN_CHARS = 24
_ID_PATTERN = re.compile(r"^[a-z][a-z0-9_-]{1,23}$")
RESERVED_IDS = {LEGACY_CALLER_ID, LOCAL_CALLER_ID, SYSTEM_CALLER_ID,
                "codex", "claude", "gemini", "grok"}

LEGACY_CALLER: Dict[str, Any] = {"id": LEGACY_CALLER_ID, "name": "뭉치", "icon": "🐶",
                                 "role": ROLE_EXEC, "kind": "legacy"}
LOCAL_CALLER: Dict[str, Any] = {"id": LOCAL_CALLER_ID, "name": "PC 사무실", "icon": "🖥️",
                                "role": ROLE_EXEC, "kind": "local"}


def role_rank(role: str) -> int:
    try:
        return ROLE_ORDER.index(role)
    except ValueError:
        return -1


def role_allows(have: str, need: Optional[str]) -> bool:
    """have 등급이 need 등급 이상인가. need 가 None 이면 등급 제한이 없는 경로."""
    if need is None:
        return True
    return role_rank(have) >= role_rank(need) >= 0


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def public_caller(caller: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """화면·API 에 내보내도 되는 칸만 남긴다(토큰 해시는 절대 안 나간다)."""
    caller = caller or LEGACY_CALLER
    return {"id": str(caller.get("id") or ""), "name": str(caller.get("name") or ""),
            "icon": str(caller.get("icon") or ""), "role": str(caller.get("role") or "")}


# ------------------------------------------------------------------ 권한 표
# (메서드, 매칭, 경로) → 필요한 최소 등급. 위에서부터 먼저 맞는 줄을 쓴다.
# 경로표(office_routes.Route)에 min_role 칸이 생기면 이 표를 그 칸으로 옮기면 된다.
_ROLE_RULES: Tuple[Tuple[str, str, str, str], ...] = (
    ("POST", "exact", "/exec", ROLE_EXEC),
    ("POST", "exact", "/api/local-run", ROLE_EXEC),
    ("POST", "exact", "/api/local-cancel", ROLE_EXEC),
    ("POST", "exact", "/api/projects", ROLE_EXEC),
    ("POST", "exact", "/api/self-update", ROLE_EXEC),
    ("POST", "exact", "/api/ngrok-config", ROLE_EXEC),
    ("POST", "exact", "/api/desk-relay-config", ROLE_EXEC),
    ("GET", "exact", "/api/ngrok-config", ROLE_EXEC),
    ("GET", "exact", "/api/desk-relay-config", ROLE_EXEC),
    ("POST", "exact", "/run", ROLE_COUNCIL),
    ("POST", "exact", "/api/loop", ROLE_COUNCIL),
    ("POST", "wrap", "/jobs/|/cancel", ROLE_COUNCIL),
    ("POST", "exact", "/api/inbox", ROLE_COUNCIL),
    ("POST", "exact", "/api/inbox/ack", ROLE_COUNCIL),
    ("POST", "exact", "/api/mungchi-reply", ROLE_COUNCIL),
    ("POST", "prefix", "/api/board", ROLE_COUNCIL),
    ("GET", "exact", "/jobs", ROLE_READ),
    ("GET", "prefix", "/jobs/", ROLE_READ),
    ("GET", "exact", "/api/live", ROLE_READ),
    ("GET", "exact", "/api/orca", ROLE_READ),
    ("POST", "exact", "/api/orca/dispatch", ROLE_EXEC),
    ("POST", "exact", "/api/orca/stop", ROLE_EXEC),
    ("POST", "exact", "/api/orca/deliver", ROLE_EXEC),
    ("POST", "wrap", "/api/approvals/|/decide", ROLE_READ),
    ("GET", "exact", "/api/approvals", ROLE_READ),
    ("POST", "exact", "/api/approvals", ROLE_EXEC),
    ("GET", "exact", "/api/projects", ROLE_READ),
    ("GET", "prefix", "/api/projects/", ROLE_READ),
    ("GET", "exact", "/api/inbox", ROLE_READ),
    ("GET", "prefix", "/api/inbox/file/", ROLE_READ),
    ("GET", "prefix", "/api/board", ROLE_READ),
    ("GET", "exact", "/api/callers", ROLE_READ),
    ("GET", "exact", "/api/whoami", ROLE_READ),
)


def required_role(method: str, path: str) -> Optional[str]:
    """이 요청에 필요한 최소 등급. 표에 없는 주소는 None(기존처럼 404 로 흘러간다).

    표에 없는 POST 는 안전하게 exec 로 본다 — 새 쓰기 경로를 깜박하고 표에 안 넣어도
    낮은 등급 호출자에게 열리지 않게 하려는 기본값이다.
    """
    for rule_method, kind, pattern, role in _ROLE_RULES:
        if rule_method != method:
            continue
        if kind == "exact" and path == pattern:
            return role
        if kind == "prefix" and path.startswith(pattern):
            return role
        if kind == "wrap":
            head, tail = pattern.split("|", 1)
            if path.startswith(head) and path.endswith(tail):
                return role
    return ROLE_EXEC if method == "POST" else None


# ------------------------------------------------------------------ 명부
def validate_entry(raw: Any) -> Tuple[Optional[Dict[str, Any]], str]:
    """파일의 한 줄을 검증해 (정리된 항목, 오류 문구) 로 돌려준다."""
    if not isinstance(raw, dict):
        return None, "항목이 사전이 아닙니다."
    cid = str(raw.get("id") or "").strip().lower()
    if not _ID_PATTERN.match(cid):
        return None, f"id '{cid}' 는 영문 소문자로 시작하는 2~24자(소문자·숫자·-·_)여야 합니다."
    if cid in RESERVED_IDS:
        return None, f"id '{cid}' 는 예약된 이름입니다."
    role = str(raw.get("role") or ROLE_COUNCIL).strip().lower()
    if role not in ROLE_ORDER:
        return None, f"role '{role}' 는 {', '.join(ROLE_ORDER)} 중 하나여야 합니다."
    digest = str(raw.get("token_sha256") or "").strip().lower()
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        return None, f"'{cid}' 의 token_sha256 이 올바르지 않습니다."
    name = " ".join(str(raw.get("name") or cid).split())[:MAX_NAME_CHARS] or cid
    icon = "".join(ch for ch in str(raw.get("icon") or "") if ch not in "<>&\"'\r\n\t ")[:MAX_ICON_CHARS]
    return {"id": cid, "name": name, "icon": icon or "🤖", "role": role,
            "token_sha256": digest, "enabled": raw.get("enabled", True) is not False,
            "created_at": str(raw.get("created_at") or ""), "kind": "external"}, ""


class CallerRegistry:
    """외부 AI 명부. 파일이 없거나 비어 있으면 기존 단일 토큰만 통한다."""

    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = Path(path) if path else None
        self._lock = threading.Lock()
        self._entries: List[Dict[str, Any]] = []
        self._stamp: Tuple[float, int] = (-1.0, -1)
        self._seen: Dict[str, Dict[str, Any]] = {}
        self.problems: List[str] = []
        self._needs_preserve = False   # 손상 원본을 아직 보존하지 못함 → 저장 전에 다시 시도
        self._reload_if_changed()

    # -- 파일 -----------------------------------------------------------
    def _file_stamp(self) -> Tuple[float, int]:
        if not self.path:
            return (0.0, 0)
        try:
            st = self.path.stat()
            return (st.st_mtime, st.st_size)
        except OSError:
            return (0.0, 0)

    def _reload_if_changed(self) -> None:
        stamp = self._file_stamp()
        with self._lock:
            if stamp == self._stamp:
                return
            self._stamp = stamp
            entries: List[Dict[str, Any]] = []
            problems: List[str] = []
            if self.path and stamp != (0.0, 0):
                try:
                    data = json.loads(self.path.read_text(encoding="utf-8"))
                    if not isinstance(data, dict):
                        raise ValueError("최상위가 객체가 아닙니다")
                except OSError as exc:
                    # 잠깐 못 읽은 것일 수 있다 — 마지막 정상 명부를 두고 다음 요청에 다시 읽는다.
                    self._stamp = (-1.0, -1)
                    self.problems = [f"명부 파일을 읽지 못했습니다: {type(exc).__name__} "
                                     "(마지막 정상 명부 유지)"]
                    _LOG.error(self.problems[0])
                    return
                except ValueError as exc:
                    # 손상 파일을 빈 명부로 삼키지 않는다: 원본을 보존하고 마지막 정상 명부를 유지한다.
                    try:
                        kept = str(preserve_corrupt(self.path))
                    except OSError as copy_exc:
                        kept, self._needs_preserve = f"보존 실패({type(copy_exc).__name__})", True
                    self.problems = [f"명부 파일을 읽지 못했습니다: {type(exc).__name__} "
                                     f"(마지막 정상 명부 유지, 원본 보존: {kept})"]
                    _LOG.error(self.problems[0])
                    return
                rows = data.get("callers")
                seen_ids, seen_hashes = set(), set()
                for raw in (rows if isinstance(rows, list) else [])[:MAX_CALLERS]:
                    entry, err = validate_entry(raw)
                    if entry is None:
                        problems.append(err)
                    elif entry["id"] in seen_ids or entry["token_sha256"] in seen_hashes:
                        problems.append(f"'{entry['id']}' 가 중복되어 건너뜁니다.")
                    else:
                        seen_ids.add(entry["id"])
                        seen_hashes.add(entry["token_sha256"])
                        entries.append(entry)
            self._entries, self.problems = entries, problems

    def _save(self, entries: List[Dict[str, Any]]) -> None:
        if not self.path:
            raise OSError("명부 파일 경로가 없습니다.")
        rows = [{k: e[k] for k in ("id", "name", "icon", "role", "token_sha256", "enabled", "created_at")}
                for e in entries]
        if self._needs_preserve:
            preserve_corrupt(self.path)   # 실패하면 OSError — 손상 원본을 덮어쓰지 않는다
            self._needs_preserve = False
        write_private_atomic(self.path, json.dumps({"version": 1, "callers": rows},
                                                   ensure_ascii=False, indent=1) + "\n")
        with self._lock:
            self._entries, self.problems = entries, []
            self._stamp = self._file_stamp()

    # -- 조회 -----------------------------------------------------------
    def entries(self) -> List[Dict[str, Any]]:
        self._reload_if_changed()
        with self._lock:
            return [dict(e) for e in self._entries]

    def identify(self, token: str) -> Optional[Dict[str, Any]]:
        """토큰으로 호출자를 찾는다. 모든 항목을 끝까지 비교한다(시간차 추측 방지)."""
        if not token:
            return None
        digest = hash_token(token)
        found = None
        for entry in self.entries():
            if hmac.compare_digest(entry["token_sha256"], digest) and entry["enabled"]:
                found = entry
        return found

    def get(self, caller_id: str) -> Optional[Dict[str, Any]]:
        for entry in self.entries():
            if entry["id"] == caller_id:
                return entry
        return None

    # -- 접속 기록(상태판용, 메모리에만) ----------------------------------
    def note_seen(self, caller: Dict[str, Any], action: str = "") -> None:
        cid = str(caller.get("id") or "")
        if not cid:
            return
        with self._lock:
            row = self._seen.setdefault(cid, {"count": 0, "last_seen": 0.0, "last_action": ""})
            row["count"] += 1
            row["last_seen"] = time.time()
            if action:
                row["last_action"] = action[:60]

    def roster(self, online_window: float = 120.0) -> List[Dict[str, Any]]:
        """상태판에 그릴 참여자 목록. 기존 토큰 주인(뭉치)이 항상 맨 앞."""
        now = time.time()
        with self._lock:
            seen = {k: dict(v) for k, v in self._seen.items()}
        out = []
        for entry in [dict(LEGACY_CALLER, enabled=True)] + self.entries():
            row = public_caller(entry)
            info = seen.get(row["id"], {})
            last = float(info.get("last_seen") or 0.0)
            row.update({
                "role_label": ROLE_LABELS.get(row["role"], row["role"]),
                "enabled": bool(entry.get("enabled", True)),
                "online": bool(last and now - last < online_window),
                # 화면 자리 표시용: online(접속 중) / seen(다녀감) / registered(아직 접속 없음) / disabled
                "state": ("disabled" if not entry.get("enabled", True) else
                          "online" if last and now - last < online_window else
                          "seen" if last else "registered"),
                "last_seen_at": (time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(last + 9 * 3600)) + "+09:00"
                                 if last else ""),
                "last_seen_ago": round(now - last, 1) if last else None,
                "last_action": info.get("last_action", ""),
                "calls": int(info.get("count") or 0),
            })
            out.append(row)
        return out

    # -- 관리(명령줄) ----------------------------------------------------
    def add(self, caller_id: str, name: str = "", icon: str = "",
            role: str = ROLE_COUNCIL) -> Tuple[Optional[str], str]:
        entries = self.entries()
        if len(entries) >= MAX_CALLERS:
            return None, f"호출자는 {MAX_CALLERS}명까지 등록할 수 있습니다."
        token = secrets.token_urlsafe(32)
        entry, err = validate_entry({"id": caller_id, "name": name, "icon": icon, "role": role,
                                     "token_sha256": hash_token(token),
                                     "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")})
        if entry is None:
            return None, err
        if any(e["id"] == entry["id"] for e in entries):
            return None, f"'{entry['id']}' 는 이미 등록되어 있습니다."
        self._save(entries + [entry])
        return token, ""

    def update(self, caller_id: str, **changes: Any) -> str:
        entries = self.entries()
        for idx, entry in enumerate(entries):
            if entry["id"] != caller_id:
                continue
            merged, err = validate_entry({**entry, **changes})
            if merged is None:
                return err
            entries[idx] = merged
            self._save(entries)
            return ""
        return f"'{caller_id}' 를 찾지 못했습니다."

    def rotate(self, caller_id: str) -> Tuple[Optional[str], str]:
        token = secrets.token_urlsafe(32)
        err = self.update(caller_id, token_sha256=hash_token(token))
        return (None, err) if err else (token, "")

    def remove(self, caller_id: str) -> str:
        entries = self.entries()
        kept = [e for e in entries if e["id"] != caller_id]
        if len(kept) == len(entries):
            return f"'{caller_id}' 를 찾지 못했습니다."
        self._save(kept)
        return ""


# ------------------------------------------------------------------ 화면(PC 전용) 관리
def suggest_id(name: str, taken: List[str]) -> str:
    """이름에서 id 를 만든다. 한글 이름처럼 영문이 없으면 ai-xxxx 로 짓는다."""
    slug = re.sub(r"[^a-z0-9_-]", "", str(name or "").strip().lower())[:24]
    if _ID_PATTERN.match(slug) and slug not in RESERVED_IDS and slug not in taken:
        return slug
    while True:
        candidate = "ai-" + secrets.token_hex(2)
        if candidate not in taken:
            return candidate


def connect_text(caller: Dict[str, Any], token: str, base_url: str = "") -> str:
    """외부 AI 에게 그대로 붙여 넣으면 되는 접속 안내문."""
    role = str(caller.get("role") or "")
    lines = [
        f"[협업 사무실 접속 정보] {caller.get('icon', '')} {caller.get('name', '')} · {ROLE_LABELS.get(role, role)}",
        "주소: " + (base_url.rstrip("/") if base_url else "(터널 주소가 아직 없습니다. 사무실 화면의 터널 주소를 쓰세요)"),
        "토큰: " + token,
        f'모든 요청에 헤더 "Authorization: Bearer {token}" 를 붙이세요.',
        "- 내 정보 확인: GET /api/whoami",
        "- 사무실 상태: GET /api/live · 회의 목록: GET /jobs · 회의 결과: GET /jobs/<job_id>",
        "- 내 확인함(나를 초대했거나 아직 안 본 안건, invited_me 가 true 면 초대받은 것): GET /api/board/inbox",
        "- 공유 안건 읽기: GET /api/board · GET /api/board/<안건 id>",
    ]
    if role_allows(role, ROLE_COUNCIL):
        lines += [
            '- 4대장 회의 열기: POST /run {"topic": "안건"} (공유 안건에 연결하려면 "board_id" 추가)',
            '- 안건 만들기: POST /api/board {"title": "제목", "body": "설명"}',
            '- 안건에 글쓰기: POST /api/board/<안건 id>/messages {"text": "내용"}',
        ]
    if role_allows(role, ROLE_EXEC):
        lines.append('- 실행 지시: POST /exec {"agent": "codex|claude|gemini|grok", "prompt": "지시"}')
    lines.append("참고: 사무실은 먼저 연락하지 못합니다. 대화를 시작할 때나 사용자가 시킬 때 "
                 "GET /api/board/inbox 를 확인하고, 안 본 안건이 있으면 읽고 답해 주세요.")
    return "\n".join(lines)


def manage(registry: "CallerRegistry", data: Dict[str, Any],
           base_url: str = "") -> Tuple[int, Dict[str, Any]]:
    """PC 화면의 등록·재발급·등급·막기·삭제 요청 처리. (상태코드, 응답) 을 돌려준다."""
    action = str(data.get("action") or "add").strip().lower()
    caller_id = str(data.get("id") or "").strip().lower()

    def bad(code: str, detail: str) -> Tuple[int, Dict[str, Any]]:
        return 400, {"ok": False, "error": code, "detail": detail}

    try:
        token: Optional[str] = None
        if action == "add":
            name = " ".join(str(data.get("name") or "").split())
            if not name and not caller_id:
                return bad("name_required", "외부 AI 이름을 넣어 주세요.")
            taken = [e["id"] for e in registry.entries()]
            caller_id = caller_id or suggest_id(name, taken)
            token, err = registry.add(caller_id, name or caller_id, str(data.get("icon") or ""),
                                      str(data.get("role") or ROLE_COUNCIL).strip().lower())
        elif action == "rotate":
            token, err = registry.rotate(caller_id)
        elif action == "role":
            err = registry.update(caller_id, role=str(data.get("role") or "").strip().lower())
        elif action in ("disable", "enable"):
            err = registry.update(caller_id, enabled=(action == "enable"))
        elif action == "remove":
            err = registry.remove(caller_id)
        else:
            return bad("bad_action", "action 은 add, rotate, role, disable, enable, remove 중 하나여야 합니다.")
    except OSError:
        return 507, {"ok": False, "error": "storage_failed",
                     "detail": "호출자 명부를 디스크에 저장하지 못했습니다."}
    if err:
        return bad("caller_rejected", err)
    entry = registry.get(caller_id)
    payload: Dict[str, Any] = {"ok": True, "action": action, "id": caller_id,
                               "caller": public_caller(entry) if entry else None,
                               "callers": registry.roster()}
    if token and entry:
        # 토큰 원문은 이 응답에서 딱 한 번만 나간다(파일에는 해시만 남는다).
        payload["token"] = token
        payload["connect_text"] = connect_text(entry, token, base_url)
    return (201 if action == "add" else 200), payload


# ------------------------------------------------------------------ 명령줄
def main(argv: Optional[List[str]] = None) -> int:
    default_file = Path(__file__).resolve().parent.parent / CALLERS_FILE_NAME
    parser = argparse.ArgumentParser(description="협업 사무실 외부 AI 호출자 관리")
    parser.add_argument("--file", default=str(default_file), help="명부 파일(기본 .office_callers.json)")
    sub = parser.add_subparsers(dest="command", required=True)
    p_add = sub.add_parser("add", help="새 호출자 등록(토큰은 이때 한 번만 보여 준다)")
    p_add.add_argument("--id", required=True)
    p_add.add_argument("--name", default="")
    p_add.add_argument("--icon", default="")
    p_add.add_argument("--role", default=ROLE_COUNCIL, choices=ROLE_ORDER)
    sub.add_parser("list", help="등록된 호출자 보기")
    p_role = sub.add_parser("role", help="등급 바꾸기")
    p_role.add_argument("--id", required=True)
    p_role.add_argument("--role", required=True, choices=ROLE_ORDER)
    for name, text in (("rotate", "토큰 재발급"), ("disable", "잠시 막기"),
                       ("enable", "다시 허용"), ("remove", "삭제")):
        sub.add_parser(name, help=text).add_argument("--id", required=True)
    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001
            pass
    registry = CallerRegistry(Path(args.file))
    for problem in registry.problems:
        print(f"[주의] {problem}")
    if args.command == "list":
        rows = registry.entries()
        if not rows:
            print("등록된 외부 AI 가 없습니다. (기존 단일 토큰 = 뭉치, 실행 허용)")
        for e in rows:
            state = "" if e["enabled"] else " · 막힘"
            print(f"{e['icon']} {e['name']} ({e['id']}) · {ROLE_LABELS[e['role']]}{state}")
        return 0
    if args.command in ("add", "rotate"):
        if args.command == "add":
            token, err = registry.add(args.id, args.name, args.icon, args.role)
        else:
            token, err = registry.rotate(args.id)
        if err:
            print(f"[실패] {err}")
            return 1
        print(f"[완료] {args.id} 토큰(지금 한 번만 보입니다. 해당 AI 에게만 전달하세요):")
        print(token)
        return 0
    if args.command == "role":
        err = registry.update(args.id, role=args.role)
    elif args.command == "disable":
        err = registry.update(args.id, enabled=False)
    elif args.command == "enable":
        err = registry.update(args.id, enabled=True)
    else:
        err = registry.remove(args.id)
    print(f"[실패] {err}" if err else f"[완료] {args.command} {args.id}")
    return 1 if err else 0


if __name__ == "__main__":
    raise SystemExit(main())
