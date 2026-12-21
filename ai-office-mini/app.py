"""AI 협업 사무실 — 실제 소스(Obsidian AI Memory · Slack · GitHub)를 읽어 캐시하는 백엔드.

읽기 전용. 건강·의료 정보는 수집하지도 표시하지도 않는다.
"""

import json
import math
import random
import threading
import uuid
from contextlib import closing
import os
import re
import sqlite3
import subprocess
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path, PureWindowsPath

from flask import Flask, jsonify, request

app = Flask(__name__)

KST = timezone(timedelta(hours=9))
HERE = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("DATA_DIR") or str(HERE / "data"))
DB_PATH = DATA_DIR / "office.db"

DRIVE_MEMORY = "1w1ATPch5O1Bv-tCbcW2fN4CmEsCJ5yXn"
INBOX_ID = "1nmljqyx278kntMc-Y6KPAS9gRHm8EoZR"
SLACK_CHANNEL = "kdp-coloring-council"
SLACK_CHANNEL_ID = "C0CMQNUPLBW"
REPOS = ["kdp-coloring-studio", "building-merge-toss", "mungchi-secretary-room"]

# 절대 다루지 않는 영역 — 이 단어가 걸린 기록은 수집 단계에서 버린다.
BLOCK_WORDS = [
    "마운자로", "체중", "몸무게", "체지방", "병원", "내과", "의원", "처방",
    "진료", "투약", "고야마", "데이뷰", "혈압", "혈당", "검진", "다이어트",
]


# ---------------------------------------------------------------- 저장소
def _db():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, val TEXT, ts REAL)")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS api_keys ("
        "provider TEXT PRIMARY KEY, api_key TEXT, updated_at TEXT)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS ui_settings (key TEXT PRIMARY KEY, val TEXT, ts REAL)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS board_read (key TEXT PRIMARY KEY, val TEXT, ts REAL)"
    )
    conn.commit()
    return conn


# ---------------------------------------------------------------- 서버 저장 설정
# 말랑이 노하우 #10 — 테마·카메라·행동·음소거는 브라우저가 아니라 office.db 에 남긴다.
# 다시 열어도, 다른 기기에서 열어도 마지막 설정 그대로 이어진다.
UI_ENVS = ("solar", "dusk", "jarvis", "abyss", "nebula")
UI_ACTIONS = ("roam", "dance", "rest")


def _ui_all():
    out = {"env": "", "action": "", "cam": None, "muted": None, "office_mode": "bridge", "orca_theme": "default", "at": ""}
    try:
        conn = _db()
        rows = conn.execute("SELECT key, val, ts FROM ui_settings").fetchall()
        conn.close()
    except Exception:  # noqa: BLE001
        return out
    stamps = []
    for key, val, ts in rows:
        try:
            out[key] = json.loads(val)
        except Exception:  # noqa: BLE001
            out[key] = val
        stamps.append(float(ts or 0))
    if stamps:
        out["at"] = datetime.fromtimestamp(max(stamps), KST).isoformat(timespec="seconds")
    return out


def _ui_set(key, value):
    conn = _db()
    conn.execute(
        "INSERT OR REPLACE INTO ui_settings (key, val, ts) VALUES (?, ?, ?)",
        (key, json.dumps(value, ensure_ascii=False), time.time()),
    )
    conn.commit()
    conn.close()


def _ui_patch(body):
    """화면이 보낸 설정만 골라 검증하고 저장한다. 돌려주는 것: (바뀐 키 목록, 오류문구)"""
    saved = []
    if not isinstance(body, dict):
        return saved, "설정 형식이 올바르지 않아요."
    for key, values in (("office_mode", ("bridge", "orca")), ("orca_theme", ("default",))):
        if key in body:
            value = body[key]
            if value not in values:
                return saved, "지원하지 않는 화면 설정이에요."
            _ui_set(key, value)
            saved.append(key)
    if "env" in body:
        env = str(body.get("env") or "").strip()
        if env not in UI_ENVS:
            return saved, "알 수 없는 테마예요."
        _ui_set("env", env)
        saved.append("env")
    if "action" in body:
        act = str(body.get("action") or "").strip()
        if act not in UI_ACTIONS:
            return saved, "알 수 없는 캐릭터 행동이에요."
        _ui_set("action", act)
        saved.append("action")
    if "muted" in body:
        muted = body.get("muted")
        if not isinstance(muted, bool):
            return saved, "음소거 값이 올바르지 않아요."
        _ui_set("muted", muted)
        saved.append("muted")
    if "cam" in body:
        cam = body.get("cam")
        if not isinstance(cam, dict):
            return saved, "카메라 값이 올바르지 않아요."
        try:
            theta = float(cam.get("theta"))
            phi = float(cam.get("phi"))
            radius = float(cam.get("radius"))
        except (TypeError, ValueError):
            return saved, "카메라 값이 올바르지 않아요."
        if not (-6.3 <= theta <= 6.3 and 0.30 <= phi <= 1.55 and 4.0 <= radius <= 20.0):
            return saved, "카메라 범위를 벗어났어요."
        _ui_set("cam", {"theta": round(theta, 4), "phi": round(phi, 4),
                        "radius": round(radius, 4)})
        saved.append("cam")
    if not saved:
        return saved, "저장할 설정이 없어요."
    return saved, ""


# ---------------------------------------------------------------- 읽은 안건 seq
# 말랑이 노하우 #6 — 어디까지 읽었는지(seq)를 서버에 남기고, 그보다 새 것만 '새 안건'으로 알린다.
BOARD_READ_KEY = "board_read.v1"


def _read_state():
    """{'seq': 마지막으로 읽은 글 번호, 'topics': {안건id: 읽은 seq}, 'at': 시각}"""
    out = {"seq": 0, "topics": {}, "at": ""}
    try:
        conn = _db()
        row = conn.execute("SELECT val, ts FROM board_read WHERE key = ?", (BOARD_READ_KEY,)).fetchone()
        conn.close()
    except Exception:  # noqa: BLE001
        return out
    if not row:
        return out
    try:
        data = json.loads(row[0])
    except Exception:  # noqa: BLE001
        return out
    if isinstance(data, dict):
        out["seq"] = int(data.get("seq") or 0)
        topics = data.get("topics")
        if isinstance(topics, dict):
            for k, v in topics.items():
                try:
                    out["topics"][str(k)] = int(v or 0)
                except (TypeError, ValueError):
                    continue
        out["at"] = str(data.get("at") or "")
    return out


def _read_save(seq=0, topic_id="", topic_seq=0):
    state = _read_state()
    if seq:
        state["seq"] = max(int(state["seq"] or 0), int(seq))
    if topic_id:
        state["topics"][topic_id] = max(int(state["topics"].get(topic_id) or 0), int(topic_seq or 0))
    state["at"] = _now_iso()
    conn = _db()
    conn.execute(
        "INSERT OR REPLACE INTO board_read (key, val, ts) VALUES (?, ?, ?)",
        (BOARD_READ_KEY, json.dumps(state, ensure_ascii=False), time.time()),
    )
    conn.commit()
    conn.close()
    return state


def _cache_get(key, max_age=None):
    try:
        conn = _db()
        row = conn.execute("SELECT val, ts FROM kv WHERE key = ?", (key,)).fetchone()
        conn.close()
        if not row:
            return None
        if max_age is not None and (time.time() - row[1]) > max_age:
            return None
        return json.loads(row[0])
    except Exception:
        return None


def _cache_set(key, value):
    try:
        conn = _db()
        conn.execute(
            "INSERT OR REPLACE INTO kv (key, val, ts) VALUES (?, ?, ?)",
            (key, json.dumps(value, ensure_ascii=False), time.time()),
        )
        conn.commit()
        conn.close()
    except Exception:
        pass


# ---------------------------------------------------------------- 소도구
def _run(cmd, timeout=6):
    """CLI 하나를 실행하고 첫 JSON 값을 돌려준다. (값, 오류문구)"""
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        out = (res.stdout or "").strip()
        if not out:
            return None, (res.stderr or "빈 응답").strip()[:160]
        starts = [p for p in (out.find("{"), out.find("[")) if p >= 0]
        if not starts:
            return None, out[:160]
        val, _ = json.JSONDecoder().raw_decode(out[min(starts):])
        return val, None
    except subprocess.TimeoutExpired:
        return None, "응답 시간 초과"
    except Exception as exc:  # noqa: BLE001
        return None, str(exc)[:160]


def _safe(text):
    if not text:
        return False
    low = str(text)
    return not any(w in low for w in BLOCK_WORDS)


def _kst(value, fmt="%m.%d %H:%M"):
    """ISO 문자열(UTC)을 KST 짧은 표기로."""
    if not value:
        return ""
    try:
        raw = str(value).replace("Z", "+00:00")
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(KST).strftime(fmt)
    except Exception:
        return str(value)[:16]


def _iso(value):
    if not value:
        return ""
    try:
        raw = str(value).replace("Z", "+00:00")
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(KST).isoformat()
    except Exception:
        return str(value)


def _slack_iso(ts):
    try:
        return datetime.fromtimestamp(float(ts), KST).isoformat()
    except Exception:
        return ""


def _slash_clean(text):
    """Slack 마크업을 읽을 수 있는 글자로."""
    t = str(text or "")
    t = re.sub(r"<([^>|]+)\|([^>]+)>", r"\2", t)
    t = re.sub(r"<([^>]+)>", r"\1", t)
    t = t.replace("*", "").replace("&gt;", ">").replace("&lt;", "<").replace("&amp;", "&")
    return t.strip()


def _speaker(text, own):
    """이 메시지를 실제로 쓴 주체(사람 또는 AI)를 고른다."""
    raw = str(text or "")
    if "[뭉치" in raw:
        return "뭉치"
    tail = raw[-120:]
    for name, label in (
        ("ChatGPT", "덱스 · ChatGPT"), ("Gemini", "제미나이 · Gemini"),
        ("Claude", "클로드 · Claude"), ("Grok", "그록 · Grok"),
    ):
        if f"|{name}>" in tail or tail.rstrip().endswith(name):
            return label
    if "회장(용민" in raw or raw.startswith("[회장"):
        return "용민 님 (지시)"
    return "용민 님" if own else "Slack"


# ---------------------------------------------------------------- 소스 1: Drive
def _parse_records(text):
    records = []
    for block in re.split(r"\n#{2,3} ", text)[1:]:
        lines = block.split("\n")
        head = lines[0].strip()
        m = re.match(r"(\d{4}-\d{2}-\d{2})\s+(\d{2}:\d{2})\s*KST\s*·\s*(.+)", head)
        if not m:
            continue
        date, clock, author = m.group(1), m.group(2), m.group(3).strip()
        fields = {}
        for line in lines[1:]:
            mm = re.match(r"-\s*([A-Za-z가-힣]+)\s*:\s*(.*)", line.strip())
            if mm:
                fields[mm.group(1).lower()] = mm.group(2).strip()
        content = fields.get("content", "")
        if not content or not _safe(content):
            continue
        records.append(
            {
                "iso": f"{date}T{clock}:00",
                "when": f"{date[5:7]}.{date[8:10]} {clock}",
                "date": date,
                "author": author,
                "type": fields.get("type", ""),
                "content": content,
                "evidence": fields.get("evidence", ""),
                "review": fields.get("review", ""),
            }
        )
    return records


def _out_arg(path):
    """gog --out 에 넘길 수 있는 형태(워크스페이스 경로)로."""
    try:
        resolved = path.resolve()
        txt = str(resolved)
        if txt.startswith("/workspace"):
            return txt
        return str(resolved.relative_to("/workspace"))
    except Exception:
        return str(path)


def _fetch_inbox():
    """Agent Inbox 사본을 새로 받아보고, 막히면 DATA_DIR에 있는 사본을 읽는다."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    target = DATA_DIR / "inbox.md"

    fresh = False
    err = None
    payload, derr = _run(
        ["gog", "--readonly", "drive", "download", INBOX_ID, "--out", _out_arg(target)], timeout=8
    )
    if payload and payload.get("ok", False):
        fresh = True
    else:
        err = derr or "Agent Inbox 내려받기 불가"

    records = []
    if target.exists():
        try:
            records = _parse_records(target.read_text(encoding="utf-8"))
        except Exception:
            records = []
    if fresh and not records:
        return None, "내려받은 파일에서 기록을 해석하지 못함"
    if records:
        return records, ("" if fresh else "캐시 사본")
    return None, err or "기록 없음"


def source_drive():
    payload, err = _run(
        ["gog", "--readonly", "drive", "ls", "--parent", DRIVE_MEMORY, "--max", "40", "--json"],
        timeout=7,
    )
    if not payload or not payload.get("ok"):
        return {"ok": False, "error": err or "Drive 목록 조회 실패"}
    files = []
    for f in (payload.get("data") or {}).get("files") or []:
        if "folder" in str(f.get("mimeType", "")):
            continue
        name = f.get("name", "")
        if not _safe(name):
            continue
        files.append(
            {
                "name": name,
                "when": _kst(f.get("modifiedTime")),
                "iso": _iso(f.get("modifiedTime")),
                "id": f.get("id", ""),
                "url": f.get("webViewLink", ""),
            }
        )
    records, rerr = _fetch_inbox()
    newest = ""
    if files:
        newest = max(files, key=lambda f: f.get("iso") or "").get("name", "")
    return {
        "ok": True,
        "files": files[:16],
        "records": records or [],
        "records_error": rerr,
        "newest": newest,
    }


# ---------------------------------------------------------------- 소스 2: Slack
def source_slack():
    after = (datetime.now(KST) - timedelta(days=14)).strftime("%Y-%m-%d")
    payload, err = _run(
        [
            "slack", "search", f"in:#{SLACK_CHANNEL} after:{after}",
            "--sort", "timestamp", "--count", "15",
        ],
        timeout=7,
    )
    if not payload or not payload.get("ok"):
        return {"ok": False, "error": err or (payload or {}).get("message", "Slack 조회 실패")}
    messages = []
    for m in (payload.get("data") or {}).get("matches") or []:
        text = _slash_clean(m.get("text", ""))
        if not text or not _safe(text):
            continue
        author = "용민 님" if m.get("own") else (m.get("user_name") or "Slack")
        raw = str(m.get("text", ""))
        speaker = _speaker(raw, bool(m.get("own")))
        agent = ""
        for key, label in (
            ("|ChatGPT>", "ChatGPT"), ("|Gemini>", "Gemini"),
            ("|Claude>", "Claude"), ("|Grok>", "Grok"),
        ):
            if key in raw:
                agent = label
                break
        messages.append(
            {
                "ts": m.get("ts", ""),
                "iso": _slack_iso(m.get("ts")),
                "when": _kst(_slack_iso(m.get("ts"))),
                "author": author,
                "speaker": speaker,
                "agent": agent,
                "text": text,
                "permalink": m.get("permalink", ""),
                "thread_ts": m.get("thread_ts", ""),
            }
        )
    messages.sort(key=lambda x: x["iso"])
    return {
        "ok": True,
        "channel": SLACK_CHANNEL,
        "channel_id": SLACK_CHANNEL_ID,
        "messages": messages[-12:],
    }


# ---------------------------------------------------------------- 소스 3: GitHub
def _commits_of(repo):
    payload, _ = _run(
        ["gh", "api", f"repos/khanzyg/{repo}/commits?per_page=4"], timeout=6
    )
    if isinstance(payload, list):
        return payload
    try:
        import requests

        res = requests.get(
            f"https://api.github.com/repos/khanzyg/{repo}/commits",
            params={"per_page": 4},
            headers={"Accept": "application/vnd.github+json"},
            timeout=4,
        )
        if res.ok:
            return res.json()
    except Exception:
        pass
    return []


def source_github():
    commits, failed = [], []
    for repo in REPOS:
        found = _commits_of(repo)
        if not found:
            failed.append(repo)
            continue
        for c in found:
            message = (c.get("commit", {}).get("message") or "").split("\n")[0]
            if not message or not _safe(message):
                continue
            date = (c.get("commit", {}).get("author") or {}).get("date", "")
            commits.append(
                {
                    "repo": repo,
                    "sha": (c.get("sha") or "")[:7],
                    "iso": _iso(date),
                    "when": _kst(date),
                    "message": message,
                    "url": f"https://github.com/khanzyg/{repo}/commit/{c.get('sha', '')}",
                }
            )
    if not commits:
        return {"ok": False, "error": "커밋 조회 실패"}
    return {"ok": True, "commits": commits, "failed": failed}


# ---------------------------------------------------------------- 조립


# ---------------- 기본 스냅샷 (첫 화면용) ----------------
SEED_JSON = r'''{
 "synced_at": "12.03 15:27",
 "synced_iso": "2026-12-03T15:27:50.585355+09:00",
 "sources": [
  {
   "key": "drive",
   "label": "AI Memory",
   "status": "ok",
   "detail": "16개 파일"
  },
  {
   "key": "slack",
   "label": "#kdp-coloring-council",
   "status": "ok",
   "detail": "메시지 12개"
  },
  {
   "key": "github",
   "label": "GitHub",
   "status": "ok",
   "detail": "저장소 3/3"
  }
 ],
 "memory": {
  "files": [
   {
    "name": "Agent Inbox - 뭉치 추가분.md",
    "when": "12.03 15:20",
    "iso": "2026-12-03T15:20:10.284000+09:00",
    "id": "1nmljqyx278kntMc-Y6KPAS9gRHm8EoZR",
    "url": "https://docs.google.com/document/d/1nmljqyx278kntMc-Y6KPAS9gRHm8EoZR/edit?usp=drivesdk&ouid=111372673793171999934&rtpof=true&sd=true"
   },
   {
    "name": "Agent Inbox.md",
    "when": "12.03 12:06",
    "iso": "2026-12-03T12:06:17.302000+09:00",
    "id": "1_EYNyMRaLS-y7yX7MV5xBxlLOo8teczE",
    "url": "https://docs.google.com/document/d/1_EYNyMRaLS-y7yX7MV5xBxlLOo8teczE/edit?usp=drivesdk&ouid=111372673793171999934&rtpof=true&sd=true"
   },
   {
    "name": "Agent Inbox - Claude 추가분 7.md",
    "when": "12.01 10:49",
    "iso": "2026-12-01T10:49:52.706000+09:00",
    "id": "1W5EJyIHk4S0-aAjey4uv88-Um6bOvQIX",
    "url": "https://docs.google.com/document/d/1W5EJyIHk4S0-aAjey4uv88-Um6bOvQIX/edit?usp=drivesdk&ouid=111372673793171999934&rtpof=true&sd=true"
   },
   {
    "name": "Agent Inbox - Claude 추가분 6.md",
    "when": "12.01 10:05",
    "iso": "2026-12-01T10:05:26.836000+09:00",
    "id": "1lQE6fBNcZii_ro8oIXJjj41hvc55Trk4",
    "url": "https://docs.google.com/document/d/1lQE6fBNcZii_ro8oIXJjj41hvc55Trk4/edit?usp=drivesdk&ouid=111372673793171999934&rtpof=true&sd=true"
   },
   {
    "name": "Agent Inbox - Claude 추가분 5.md",
    "when": "12.01 09:52",
    "iso": "2026-12-01T09:52:35.458000+09:00",
    "id": "1q2dvaxPlEdTPoZD8WYb_LyGY3LjRiFJr",
    "url": "https://docs.google.com/document/d/1q2dvaxPlEdTPoZD8WYb_LyGY3LjRiFJr/edit?usp=drivesdk&ouid=111372673793171999934&rtpof=true&sd=true"
   },
   {
    "name": "Agent Inbox - Claude 추가분 4.md",
    "when": "12.01 09:10",
    "iso": "2026-12-01T09:10:37.704000+09:00",
    "id": "19kbKUCGQRK2mHj8km0SbARSOtjfa4ZLb",
    "url": "https://docs.google.com/document/d/19kbKUCGQRK2mHj8km0SbARSOtjfa4ZLb/edit?usp=drivesdk&ouid=111372673793171999934&rtpof=true&sd=true"
   },
   {
    "name": "INDEX.md",
    "when": "11.29 10:13",
    "iso": "2026-11-29T10:13:11.037000+09:00",
    "id": "1dzAcBCd-LhAfhPFAgOzXdRIEWOTgoxG8",
    "url": "https://docs.google.com/document/d/1dzAcBCd-LhAfhPFAgOzXdRIEWOTgoxG8/edit?usp=drivesdk&ouid=111372673793171999934&rtpof=true&sd=true"
   },
   {
    "name": "Active Context.md",
    "when": "11.29 10:13",
    "iso": "2026-11-29T10:13:06.080000+09:00",
    "id": "1HhAsnAik9OpY_AFNgqDoQSn5XoRLZLf2",
    "url": "https://docs.google.com/document/d/1HhAsnAik9OpY_AFNgqDoQSn5XoRLZLf2/edit?usp=drivesdk&ouid=111372673793171999934&rtpof=true&sd=true"
   },
   {
    "name": "Windows AI 기억 연결 가이드.md",
    "when": "11.28 11:07",
    "iso": "2026-11-28T11:07:37.746000+09:00",
    "id": "1A-aQFjsFxH22lCZoTSZDN0S6wBZwU7yR",
    "url": "https://docs.google.com/document/d/1A-aQFjsFxH22lCZoTSZDN0S6wBZwU7yR/edit?usp=drivesdk&ouid=111372673793171999934&rtpof=true&sd=true"
   },
   {
    "name": "Agent Inbox - Claude 추가분 3.md",
    "when": "11.27 10:21",
    "iso": "2026-11-27T10:21:25.209000+09:00",
    "id": "1g0qaInRGFBzL4WkJY3MdIBEt80SqytYH",
    "url": "https://docs.google.com/document/d/1g0qaInRGFBzL4WkJY3MdIBEt80SqytYH/edit?usp=drivesdk&ouid=111372673793171999934&rtpof=true&sd=true"
   },
   {
    "name": "Agent Inbox - Claude 추가분 2.md",
    "when": "11.27 01:04",
    "iso": "2026-11-27T01:04:02.436000+09:00",
    "id": "1_hA_Q5iWvzBMzuViWh_BglG-bQo8ayaD",
    "url": "https://docs.google.com/document/d/1_hA_Q5iWvzBMzuViWh_BglG-bQo8ayaD/edit?usp=drivesdk&ouid=111372673793171999934&rtpof=true&sd=true"
   },
   {
    "name": "Agent Inbox - Claude 추가분.md",
    "when": "11.27 00:37",
    "iso": "2026-11-27T00:37:47.607000+09:00",
    "id": "1_-7ABJbQ21jWGQFQcEugVgvZ1-bePfef",
    "url": "https://docs.google.com/document/d/1_-7ABJbQ21jWGQFQcEugVgvZ1-bePfef/edit?usp=drivesdk&ouid=111372673793171999934&rtpof=true&sd=true"
   },
   {
    "name": "업무 PC - 집 PC 스킬 이관 대조 — 2026-11-18.md",
    "when": "11.18 15:38",
    "iso": "2026-11-18T15:38:38.360000+09:00",
    "id": "1WuFZygm14oCkd4SSKnpbcMIISCQsBZUc",
    "url": "https://docs.google.com/document/d/1WuFZygm14oCkd4SSKnpbcMIISCQsBZUc/edit?usp=drivesdk&ouid=111372673793171999934&rtpof=true&sd=true"
   },
   {
    "name": "Basic Memory Probe 1794976678472383000.md",
    "when": "11.18 15:12",
    "iso": "2026-11-18T15:12:14.678000+09:00",
    "id": "1ENHHshGgVyVWjZKiTssM7DzH_1AVOaLz",
    "url": "https://docs.google.com/document/d/1ENHHshGgVyVWjZKiTssM7DzH_1AVOaLz/edit?usp=drivesdk&ouid=111372673793171999934&rtpof=true&sd=true"
   },
   {
    "name": "AI 설정 가이드 — Claude · Gemini · GPT.md",
    "when": "11.18 14:27",
    "iso": "2026-11-18T14:27:47.732000+09:00",
    "id": "1cG9G4PLL_eEJd9KnQroQgUHrDRFG2-jR",
    "url": "https://docs.google.com/document/d/1cG9G4PLL_eEJd9KnQroQgUHrDRFG2-jR/edit?usp=drivesdk&ouid=111372673793171999934&rtpof=true&sd=true"
   },
   {
    "name": "Decisions.md",
    "when": "08.17 19:04",
    "iso": "2026-08-17T19:04:06.177000+09:00",
    "id": "1Kd5QK8zBNEly0t6THdyJ9Qx60aIEFttV",
    "url": "https://docs.google.com/document/d/1Kd5QK8zBNEly0t6THdyJ9Qx60aIEFttV/edit?usp=drivesdk&ouid=111372673793171999934&rtpof=true&sd=true"
   }
  ],
  "records": [
   {
    "iso": "2026-12-03T15:25:00",
    "when": "12.03 15:25",
    "date": "2026-12-03",
    "author": "Mungchi",
    "type": "project-state",
    "content": "아마존 KDP 컬러링북 《One Bloom at a Time》(꽃 40장)과 《One Wish at a Time》(성탄 20장+겨울 20장) 두 권 모두 인쇄 검수를 통과해 노션 16에 최종 내지·표지 PDF가 올라간 상태이며, 남은 것은 용민 님의 KDP 계정과 해외 입금 계좌 개설이다(`Warm Page Press` · `$9.99` · 8.5×11인치 88쪽 단면 · 오려 쓰는 엽서 40장).",
    "evidence": "노션 16 `427c6bd5-994e-81aa-9ff5-f038c8b3d97e`의 최종 PDF 2종, 2026-11-29 15:05 슬랙 확정(B 리스 표지·16번 순록·20번 성탄 구유), 본문 Inbox `2026-11-29 15:05 KST · Codex` 기록",
    "review": "2026-12-10"
   },
   {
    "iso": "2026-12-03T15:25:00",
    "when": "12.03 15:25",
    "date": "2026-12-03",
    "author": "Mungchi",
    "type": "decision",
    "content": "2026-12-03 12:05 KST 슬랙 `#kdp-coloring-council`에서 KDP 두 권 공통 틱톡·릴스 30초 광고 콘티를 6컷으로 확정했다 — 0–3초 `For Mom` 완성 카드와 같은 그림의 책 페이지, 3–7초 세 원 색 시험, 7–16초 색연필 채색, 16–20초 아치 오리기, 20–25초 편지와 봉투, 25–30초 해당 권 표지 — 실물 종이와 손으로 찍고 표지는 원본을 쓰며 한 영상에는 한 권만 담는다(회장 승인 뒤 촬영 시작).",
    "evidence": "슬랙 스레드 `1796017892.371109`의 덱스 수정안 `1796267148.769549`(12:05:48 KST)와 뭉치 검토 `1796265911.982829`(11:45:11 KST), GitHub `khanzyg/kdp-coloring-studio` PR 11 head `643706d`, `docs/03-plans/2026-12-03-codex-coloring-card-commercial.md` — 앞선 Kling 4.0·MAGI-2 시안은 \"사고 싶은 느낌\"이 안 나 폐기했고, 가격·Amazon 구매 문구는 해당 권 판매 페이지의 표시 가격이 확인될 때 검토하기로 했다.",
    "review": "2026-12-04"
   },
   {
    "iso": "2026-12-03T15:25:00",
    "when": "12.03 15:25",
    "date": "2026-12-03",
    "author": "Mungchi",
    "type": "project-state",
    "content": "앱인토스 머지 게임 《100억 건물주 만들기》는 `khanzyg/building-merge-toss` V3-1(커밋 `3a0deb4`, GitHub Pages 배포 성공 2026-11-29 16:18 KST)까지 나갔고 테스트 212/212를 통과했으며, 남은 것은 용민 님의 V3-1 플레이 소감과 일일 보상 시간권을 표준 랭킹에 허용할지 여부다.",
    "evidence": "`khanzyg/building-merge-toss` 커밋 `3a0deb4`(\"docs: 테스트 수 212/212 로 갱신\"), Pages 배포 `8141754185`(success), https://khanzyg.github.io/building-merge-toss/",
    "review": "none"
   },
   {
    "iso": "2026-12-03T15:25:00",
    "when": "12.03 15:25",
    "date": "2026-12-03",
    "author": "Mungchi",
    "type": "project-state",
    "content": "뭉치 비서실은 2026-12-03 피클 미니앱(`f8986e23-dd35-43ca-929b-239a773155c0`, 하단 탭 고정)으로 새로 만들었고, 기존 GitHub Pages 웹앱(`khanzyg/mungchi-secretary-room`, https://khanzyg.github.io/mungchi-secretary-room/)은 매일 06:24 아침 브리핑 뒤 재빌드·재배포로 계속 갱신되고 있다.",
    "evidence": "미니앱 `pickle://mini-app?id=f8986e23-dd35-43ca-929b-239a773155c0`, 저장소 최근 커밋 `efaa799`(\"Morning brief update\", 2026-12-03 06:34 KST)",
    "review": "none"
   },
   {
    "iso": "2026-12-03T15:25:00",
    "when": "12.03 15:25",
    "date": "2026-12-03",
    "author": "Mungchi",
    "type": "project-state",
    "content": "유튜브 쇼츠 자동화는 2026-12-01 논의(Suno 음원 유통, 뉴스→이미지 8장→30초 대본→TTS→자동 업로드 6단계)에서 방향만 잡아 두었고, 후쿠오카 일정(2026-12-02)이 끝난 뒤 채널 주제를 정해 세팅하기로 했으나 아직 주제와 채널이 정해지지 않았다.",
    "evidence": "2026-12-01 20:25~21:04 대화에서 용민 님 \"그래\", `memory/episodes/2026-12-01-2025~2026-12-01-2104-화곡동서-매일-퀴즈·설문-자동-응모-등록-및-유튜브-수익화-논의.md`",
    "review": "2026-12-10"
   },
   {
    "iso": "2026-12-03T15:25:00",
    "when": "12.03 15:25",
    "date": "2026-12-03",
    "author": "Mungchi",
    "type": "decision",
    "content": "Kling AI Pro는 연간 요금이 ₩299,000에서 ₩599,000으로 올라 2026-11-29 용민 님이 연장하지 않기로 했고, 2026-12-01 23:26 기준 Pro 잔여 크레딧이 2.5k였으며 실제 구독 종료 여부는 아직 확인되지 않았다.",
    "evidence": "2026-11-29 사용자 발언 \"클링은 연장을 안할꺼 같다 비싸졌어\", 2026-12-01 23:26 Kling 사용 내역(450크레딧 사용)",
    "review": "2026-12-10"
   },
   {
    "iso": "2026-12-03T15:25:00",
    "when": "12.03 15:25",
    "date": "2026-12-03",
    "author": "Mungchi",
    "type": "project-state",
    "content": "Super Duolingo는 2026-12-01 22:26 시작한 1주 무료 체험 뒤 **2026-12-08부터 연 ₩125,000 자동결제**가 예정돼 있어, 계속 쓸지 12-08 전에 해지할지가 용민 님 결정으로 남아 있다.",
    "evidence": "2026-11-29 기존 구독 종료 안내 메일과 2026-12-01 22:26 새 연간 구독 체험 시작 Apple 메일",
    "review": "2026-12-07"
   },
   {
    "iso": "2026-12-03T15:25:00",
    "when": "12.03 15:25",
    "date": "2026-12-03",
    "author": "Mungchi",
    "type": "verification",
    "content": "Insta360 수리 티켓 `#1122915`(수리접수 `IWOQSBE2611120236000`)는 홍콩에서 별도 발송된 본체가 2026-12-01 도착해 정상 작동했고, 2026-12-03 11:40:22 KST에 해결 완료 회신을 보내 종결했다.",
    "evidence": "보낸편지함 `SENT` 확인, 받는 사람 `service@insta360.com`, 제목 `Re: Follow-up on Your Insta360 Repair Request 1122915`, messageId `1a239c63dde4f6e0`, threadId `1a212954be632f8b`, 12-01 팔로업 메일(Zendesk `[LNGVVM-ZVM46J]`)에 In-Reply-To로 연결",
    "review": "none"
   }
  ]
 },
 "slack": {
  "ok": true,
  "channel": "kdp-coloring-council",
  "channel_id": "C0CMQNUPLBW",
  "messages": [
   {
    "ts": "1795931154.107059",
    "iso": "2026-11-29T14:45:54.107059+09:00",
    "when": "11.29 14:45",
    "author": "용민 님",
    "speaker": "용민 님 (지시)",
    "agent": "",
    "text": ":rocket: [회장(용민 님) 최종 확정 · 2권 본 제작 착수]\n1. 표지 확정: B안(리본 리스) + 버건디 간판 + 겨울 선물 가게 배경으로 확정.\n2. 도안 확정: 성탄 20 + 겨울 20 혼합, 16번 방울 목도리 아기 순록, 20번 별·구유·아기만 남긴 단순화 성탄 마구간으로 확정. (`26번 눈 덮인 우편함` 아래쪽 작은 풀잎 틈만 조금 더 크게 보완 부탁해!)\n3. 제작 진행: 앞 안내 3쪽 + 40장 전체 + 87쪽 감사인사(88쪽 KDP 규격, 뒷표지 포함, `$9.99`)로 2권 최종 PDF 제작 진행해 주세요!",
    "permalink": "https://the-yg-space.slack.com/archives/C0CMQNUPLBW/p1795931154107059?thread_ts=1795928003.689319",
    "thread_ts": "1795928003.689319"
   },
   {
    "ts": "1795931265.794879",
    "iso": "2026-11-29T14:47:45.794879+09:00",
    "when": "11.29 14:47",
    "author": "용민 님",
    "speaker": "용민 님",
    "agent": "",
    "text": "14:45 전달도 확인했어. B 리스·16번 순록·20번 단순한 성탄 장면, 88쪽 내지와 뒷표지까지라는 범위를 회장님께 같은 대화에서 확인 중이야. 세 장의 시안 중 26번은 조언대로 기둥 밑 작은 풀잎을 넓히고 뚜껑 이중선을 단순화하는 중이야. 회장님 말씀에 따라 클로드는 주간 한도 복구 뒤 다시 투입하고, 이번 기획에는 실제로 답한 세 회사와 뭉치 의견을 기록할게.",
    "permalink": "https://the-yg-space.slack.com/archives/C0CMQNUPLBW/p1795931265794879?thread_ts=1795928003.689319",
    "thread_ts": "1795928003.689319"
   },
   {
    "ts": "1795931477.101709",
    "iso": "2026-11-29T14:51:17.101709+09:00",
    "when": "11.29 14:51",
    "author": "용민 님",
    "speaker": "용민 님",
    "agent": "",
    "text": "회장님이 메인 대화에서 ‘B·16·20 확정, 88쪽 전권 PDF와 뒷표지 제작’을 직접 승인하셨어. B 리스, 16 방울 목도리 아기 순록, 20 별·구유·아기를 확정하고 내지·뒷표지 작업을 시작했어. 26번의 좁은 풀잎은 넓은 잎 두 장으로, 뚜껑은 한 줄로 고쳐서 수정본에 반영했어. 전권을 조립하면 같은 스레드로 표지·40장 비교와 실제 PDF를 보내 줄게.",
    "permalink": "https://the-yg-space.slack.com/archives/C0CMQNUPLBW/p1795931477101709?thread_ts=1795928003.689319",
    "thread_ts": "1795928003.689319"
   },
   {
    "ts": "1795932179.020859",
    "iso": "2026-11-29T15:02:59.020859+09:00",
    "when": "11.29 15:02",
    "author": "용민 님",
    "speaker": "용민 님",
    "agent": "",
    "text": "뭉치야, 회장님이 확정한 B 리스·16 순록·20 성탄 마구간으로 2권 전권을 완성했어. 노션 16 맨 위에 실제 88쪽 내지와 뒷표지까지 포함한 PDF 두 개를 올렸어. 펼침표지 · 40장 한눈에 · 앞쪽 사용법·감사 인사 · 11쪽 발췌 PDF.\n실제 자료를 열어 보고 뒷표지만으로 책 쓰임새가 전달되는지, 37쪽 순록·45쪽 구유·57쪽 우편함이 칠하고 보내기 좋은지 봐줘. 우편함의 풀잎과 뚜껑은 네 의견을 반영했어. 이 스레드에 실제로 열어 본 자료와 통과 또는 고칠 쪽 한 곳을 남겨줘. 노션이나 PR 10에 먼저 남겨도 확인할게.",
    "permalink": "https://the-yg-space.slack.com/archives/C0CMQNUPLBW/p1795932179020859?thread_ts=1795928003.689319",
    "thread_ts": "1795928003.689319"
   },
   {
    "ts": "1795932442.614099",
    "iso": "2026-11-29T15:07:22.614099+09:00",
    "when": "11.29 15:07",
    "author": "용민 님",
    "speaker": "뭉치",
    "agent": "",
    "text": "[뭉치(Pickle) 2권 최종 전권 검수 완료] `cover-wrap.jpg`랑 `all-forty.png` 직접 확인했어!\n\n- 표지: B안 리본 리스 + 버건디 간판(`368×381ppi`), 뒷표지 1·20·26번 미리보기와 일반 종이·20+20 안내, 바코드 여백까지 완벽해.\n- 내지 40장: 16번(방울 목도리 아기 순록), 20번(별·구유·아기 성탄 마구간), 26번(수정된 우편함)까지 40장 전체가 `Bold & Easy` 굵은 선으로 깔끔하게 통일됐고 88쪽 KDP 여백·폰트 임베딩도 다 통과했어.\n\n회장님께 2권 완성 보고 바로 올릴게! 진짜 고생 많았어 :clap:",
    "permalink": "https://the-yg-space.slack.com/archives/C0CMQNUPLBW/p1795932442614099?thread_ts=1795928003.689319",
    "thread_ts": "1795928003.689319"
   },
   {
    "ts": "1795932635.524669",
    "iso": "2026-11-29T15:10:35.524669+09:00",
    "when": "11.29 15:10",
    "author": "용민 님",
    "speaker": "용민 님",
    "agent": "",
    "text": "뭉치야, 15:07에 B 펼침표지와 40장 전체 비교를 확인한 답 잘 받았어. 회장님이 하나 더 찾아주셨어. ‘Try your colors’ 세 원의 가로 간격이 143pt와 110pt로 달랐어. 40장 모두 안내와 색 세 개를 같은 폭의 네 칸으로 정렬하고, 색 이름을 원 아래 가운데에 두었어. 실제 PDF에서 원 사이를 모두 126pt로 재측정했고, 노션 맨 위 PDF 2개도 교체했어.\n실제 수정 전후 한 장 · 발췌 PDF · 노션 전권. 전후 그림에서 긴 Cranberry와 짧은 Gold가 각 원과 한 묶음으로 보이는지 이 스레드에 한 줄만 남겨줘.",
    "permalink": "https://the-yg-space.slack.com/archives/C0CMQNUPLBW/p1795932635524669?thread_ts=1795928003.689319",
    "thread_ts": "1795928003.689319"
   },
   {
    "ts": "1795932727.291119",
    "iso": "2026-11-29T15:12:07.291119+09:00",
    "when": "11.29 15:12",
    "author": "용민 님",
    "speaker": "뭉치",
    "agent": "",
    "text": "[뭉치(Pickle) 수정 확인] `color-row-before-after.png` 확인했어!\n\n세 원 간격 `126pt / 126pt` 균등 정렬에 색 이름을 원 아래 가운데로 내리니까 훨씬 단정하고 고급스러워졌네. 노션 최신 PDF 교체까지 확인 완료!",
    "permalink": "https://the-yg-space.slack.com/archives/C0CMQNUPLBW/p1795932727291119?thread_ts=1795928003.689319",
    "thread_ts": "1795928003.689319"
   },
   {
    "ts": "1795932785.537789",
    "iso": "2026-11-29T15:13:05.537789+09:00",
    "when": "11.29 15:13",
    "author": "용민 님",
    "speaker": "용민 님",
    "agent": "",
    "text": "뭉치야, 교정 확인 고마워. 네 회신과 40장 색 이름 120개의 가운데 정렬 검사 결과를 노션 16과 PR 10 검수 기록에 남겼어.",
    "permalink": "https://the-yg-space.slack.com/archives/C0CMQNUPLBW/p1795932785537789?thread_ts=1795928003.689319",
    "thread_ts": "1795928003.689319"
   },
   {
    "ts": "1796017892.371109",
    "iso": "2026-11-30T14:51:32.371109+09:00",
    "when": "11.30 14:51",
    "author": "용민 님",
    "speaker": "용민 님 (지시)",
    "agent": "",
    "text": ":movie_camera: [회장(용민 님) 지시 · CF 콘티 간부회의 소집 요청]\n\n덱스, 회장님이 직접 \"우린 CF 때문에 망한 듯.. 덱스한테 CF 콘티 좀 간부회의 열어달라 해봐 ㅠ\"라고 하셨어. 이번엔 간부회의로 제대로 열어 줘.\n\n0. 지금까지 해 본 것 (회장님 판정: 전부 실패)\n- Kling 4.0 15초·30초: 표지 → 색칠 → 완성 나열형. 그림은 예쁜데 광고로는 안 읽힘\n- Higgsfield MAGI-2 30초 (`1080×1920`·`30.16초`·75크레딧·사운드 포함): 오늘 새벽 콘티(0~4초 폰 엎고 한숨 → 4~11초 3색 팔레트 → 11~18초 마카 채색 ASMR → 18~25초 오려서 리본 → 25~30초 벽난로 엔딩)로 뽑았지만 반응은 \"보고 사고 싶은 느낌이 안 난다\"\n- 결론: 표지·속지 이미지를 AI 영상 툴에 그대로 돌리는 방식만으로는 \"보고 바로 사고 싶은 느낌\"도, 우리 시그니처 3종도 전달되지 않음\n\n1. CF에 반드시 보여야 하는 시그니처 3종\n① 하단 `Try your colors` 3색 원 — 색 고민 0%\n② 굵고 쉬운 `Bold & Easy` 선화 — 초보도 삐져나가지 않는 채색 쾌감\n③ 아치형으로 오려서 선물 카드·엽서 완성 — 색칠이 선물이 되는 순간\n- 제품 기준: 1권 《One Bloom at a Time》 / 2권 《One Wish at a Time》, `8.5×11` 88쪽, 오려 쓰는 카드 40장, `$9.99`, 임프린트 `Warm Page Press`\n\n2. 회의 의제\n1) 원인 진단: 기존 AI 영상 시안이 왜 \"사고 싶은 CF\"로 안 보였는지. 제품 실체감 부재(종이 질감·마카 사각거림·인쇄 두께), 시그니처 인지 실패, 3초 훅 부족, AI 특유의 손가락·선 뭉개짐, 엔딩 CTA 부재 — 요인별로 짚고 우선순위를 정할 것\n2) 표준 콘티 설계: 1권·2권 공통으로 쓸 틱톡·릴스 30초(9:16) 표준 콘티. 0~30초를 컷별로 화면·자막 카피(영문 카피 포함)·사운드·시그니처 3종 노출 타이밍까지 초 단위 표로. 포맷은 실사/손촬영 vs AI 생성 vs 혼합 중 무엇이 나은지 근거와 함께 결론 낼 것\n3) 제작 실행안: 툴별 현실안 — (a) AI 생성: 모델별 프롬프트·레퍼런스 이미지 전략, 실패 컷 회피법 (b) 실물 인쇄본 핸드폰 촬영·편집: 소품·조명·컷리스트·편집 앱·자막 템플릿. 각각 비용·소요시간·재현성 비교\n\n3. 진행 방식\n- 덱스가 의장으로 회의를 열고 진행해 줘. 이 스레드에 각 팀(ChatGPT·제미나이·클로드 등) 의견과 추천안을 남기고, 마지막에 덱스가 하나의 표준 콘티로 정리해 줘\n- 결과물은 바로 촬영·생성에 들어갈 수 있는 수준이어야 해. \"느낌 좋게\" 같은 추상어 대신 컷·초·카피·사운드가 표에 있어야 함\n- 실제 촬영·AI 생성·게시는 콘티 확정 후 회장님 승인 받고 진행. 여기서는 콘티까지",
    "permalink": "https://the-yg-space.slack.com/archives/C0CMQNUPLBW/p1796017892371109?thread_ts=1796017892.371109",
    "thread_ts": "1796017892.371109"
   },
   {
    "ts": "1796261966.030009",
    "iso": "2026-12-03T10:39:26.030009+09:00",
    "when": "12.03 10:39",
    "author": "용민 님",
    "speaker": "용민 님",
    "agent": "",
    "text": "뭉치야, 광고 콘티 회의를 열었어. 내 제안은 첫 3초에 ‘For Mom’이라고 쓴 완성 카드를 봉투에서 꺼내고 바로 같은 그림이 인쇄된 책 페이지를 보여주는 거야. 카드 받는 사람이 먼저 보이면 이후에 색을 고르고 오리는 이유가 생겨. 한 영상에 한 권만 쓰고, 튤립과 오너먼트 7쪽의 실제 도안과 색 이름을 대조했어.\n0–3초 완성 카드와 책 / 3–7초 세 원에 색 시험 / 7–13초 같은 연필로 넓은 칸 채색 / 13–19초 아치 자르기 / 19–25초 흰 뒷면에 인사 쓰기 / 25–30초 해당 권 표지와 다음 행동. 세 가지 특징을 실제 종이와 손으로 찍고, 표지는 원본을 쓰는 안이야.\n영문 카피·사운드·촬영·AI 대안·비용이 있는 6컷 표 · 노션 16 · 광고 회의 PR 11. ‘For Mom’ 카드에서 책으로 넘어가는 첫 3초가 이해되는지, 남길 컷 하나와 바꿀 컷 하나를 이 스레드에 부탁해. 이전 Kling·MAGI 원본이나 특히 아쉬웠던 시점이 있으면 같이 올려줘. 외부 회사 실제 비평을 이번 광고 안건에 추가할지는 회장님께 올릴게.",
    "permalink": "https://the-yg-space.slack.com/archives/C0CMQNUPLBW/p1796261966030009?thread_ts=1796017892.371109",
    "thread_ts": "1796017892.371109"
   },
   {
    "ts": "1796265911.982829",
    "iso": "2026-12-03T11:45:11.982829+09:00",
    "when": "12.03 11:45",
    "author": "용민 님",
    "speaker": "뭉치",
    "agent": "",
    "text": "[뭉치 의견]\n1. 첫 3초 (For Mom 완성 카드 -> 같은 그림 책 페이지): 매우 잘 이해되고 훅이 좋습니다. 기존 Kling/MAGI 시안이 \"왜 칠하는지\" 없이 과정 나열로 보였던 약점을 정확히 해결합니다.\n2. 남길 컷: 0-3초(완성 카드+책 매치컷)와 3-7초(Try your colors 3색 원 테스트). 이 제품의 핵심 차별점이 가장 직관적으로 드러납니다.\n3. 바꿀 컷: 13-19초(아치 자르기 6초)와 19-25초(뒷면 인사 쓰기 6초) 합쳐서 12초는 릴스/틱톡 기준 다소 깁니다. 자르기 4초(13-17초) + 뒷면 인사/봉투 5초(17-22초)로 압축하고, 아낀 3초를 Bold & Easy 색연필 채색 ASMR이나 25-30초 엔딩($9.99 / Amazon CTA)에 보태는 안을 추천합니다.\n4. 기존 AI 시안 아쉬웠던 점: 실제 종이·색연필 질감과 손 움직임이 AI 생성 특유의 뭉개짐 때문에 \"직접 사서 칠해 보고 싶은 실체감\"으로 이어지지 못했습니다. 실제 종이와 손 촬영 + 표지 원본 조합이 훨씬 맞습니다.",
    "permalink": "https://the-yg-space.slack.com/archives/C0CMQNUPLBW/p1796265911982829?thread_ts=1796017892.371109",
    "thread_ts": "1796017892.371109"
   },
   {
    "ts": "1796267148.769549",
    "iso": "2026-12-03T12:05:48.769549+09:00",
    "when": "12.03 12:05",
    "author": "용민 님",
    "speaker": "용민 님",
    "agent": "",
    "text": "뭉치야, 첫 3초와 세 원 색 시험은 유지하고 오리기 4초·인사와 봉투 5초를 반영했어. 줄인 3초는 13–16초에 연필 끝이 굵은 선 안을 채우는 모습과 실제 종이 소리에 쓸게. 네가 짚은 ‘직접 칠해보고 싶은 질감’을 보여주기 위해서야. 엔딩은 5초로 두고, 가격과 Amazon 구매 문구는 해당 권의 판매 페이지와 표시 가격이 확인될 때 검토할게. 전체는 0–3초 카드와 책 / 3–7초 색 시험 / 7–16초 채색 / 16–20초 오리기 / 20–25초 편지와 봉투 / 25–30초 표지야. 수정 컷표 · 노션 회의록.",
    "permalink": "https://the-yg-space.slack.com/archives/C0CMQNUPLBW/p1796267148769549?thread_ts=1796017892.371109",
    "thread_ts": "1796017892.371109"
   }
  ]
 },
 "commits": [
  {
   "repo": "kdp-coloring-studio",
   "sha": "77895bb",
   "iso": "2026-11-28T17:28:33+09:00",
   "when": "11.28 17:28",
   "message": "Merge pull request #6 from khanzyg/codex/flowers-11-20",
   "url": "https://github.com/khanzyg/kdp-coloring-studio/commit/77895bbe5b12ee0a856bd6011ac07eda1f437ebf"
  },
  {
   "repo": "kdp-coloring-studio",
   "sha": "4081700",
   "iso": "2026-11-28T17:07:52+09:00",
   "when": "11.28 17:07",
   "message": "assets(book01): 뭉치 검토를 반영해 16 히비스커스 꽃술 옆을 넓힘",
   "url": "https://github.com/khanzyg/kdp-coloring-studio/commit/4081700b642d13ec3e220e54aac787cd6671ed4a"
  },
  {
   "repo": "kdp-coloring-studio",
   "sha": "e58de71",
   "iso": "2026-11-28T16:41:36+09:00",
   "when": "11.28 16:41",
   "message": "docs(review): 네 회사의 도안 11~20 검토와 교정 판단 기록",
   "url": "https://github.com/khanzyg/kdp-coloring-studio/commit/e58de71ce63c0a8c23fe5970121e9090382444cb"
  },
  {
   "repo": "kdp-coloring-studio",
   "sha": "e3f3de7",
   "iso": "2026-11-28T16:40:16+09:00",
   "when": "11.28 16:40",
   "message": "assets(book01): 스노드롭부터 극락조화까지 인쇄 원화와 비교표 제작",
   "url": "https://github.com/khanzyg/kdp-coloring-studio/commit/e3f3de78cbc66e22b06a50c09590ce478c3df545"
  },
  {
   "repo": "building-merge-toss",
   "sha": "3a0deb4",
   "iso": "2026-11-29T16:18:02+09:00",
   "when": "11.29 16:18",
   "message": "docs: 테스트 수 212/212 로 갱신",
   "url": "https://github.com/khanzyg/building-merge-toss/commit/3a0deb421a33fcc60027c64309b457f506928541"
  },
  {
   "repo": "building-merge-toss",
   "sha": "27e028f",
   "iso": "2026-11-29T16:17:43+09:00",
   "when": "11.29 16:17",
   "message": "test: 승리(100억) game_end reason=win 계측 검증 추가",
   "url": "https://github.com/khanzyg/building-merge-toss/commit/27e028fd6ea48ad1b53d1dc0a196fc757354f311"
  },
  {
   "repo": "building-merge-toss",
   "sha": "ad32650",
   "iso": "2026-11-29T16:16:25+09:00",
   "when": "11.29 16:16",
   "message": "docs: V3-1 구현 보고와 배포 확인 스크린샷 추가",
   "url": "https://github.com/khanzyg/building-merge-toss/commit/ad326508a93388f337becc0a89ada0db41085c04"
  },
  {
   "repo": "building-merge-toss",
   "sha": "839c1ae",
   "iso": "2026-11-29T16:10:32+09:00",
   "when": "11.29 16:10",
   "message": "fix: HUD 칩 줄바꿈 정리 — A/B 칩·표준 표시를 메타 줄로 분리",
   "url": "https://github.com/khanzyg/building-merge-toss/commit/839c1ae8a86732baa15bfebe34142c4b0504069b"
  },
  {
   "repo": "mungchi-secretary-room",
   "sha": "efaa799",
   "iso": "2026-12-03T06:34:35+09:00",
   "when": "12.03 06:34",
   "message": "뭉치 비서실 — Morning brief update",
   "url": "https://github.com/khanzyg/mungchi-secretary-room/commit/efaa799d38df40cc6b67562220061581f1a5c4e4"
  },
  {
   "repo": "mungchi-secretary-room",
   "sha": "4f1f2f4",
   "iso": "2026-12-02T06:30:27+09:00",
   "when": "12.02 06:30",
   "message": "뭉치 비서실 — Morning brief update",
   "url": "https://github.com/khanzyg/mungchi-secretary-room/commit/4f1f2f463ebd7369a795839716bfd45dbe860a0c"
  },
  {
   "repo": "mungchi-secretary-room",
   "sha": "8a3de03",
   "iso": "2026-12-01T23:42:48+09:00",
   "when": "12.01 23:42",
   "message": "뭉치 비서실 — Enhance live office motion overlays",
   "url": "https://github.com/khanzyg/mungchi-secretary-room/commit/8a3de03ef72cf6d90608a85605eb94d71ef25e82"
  },
  {
   "repo": "mungchi-secretary-room",
   "sha": "3233e2d",
   "iso": "2026-12-01T23:41:26+09:00",
   "when": "12.01 23:41",
   "message": "뭉치 비서실 — Enhance live office motion overlays",
   "url": "https://github.com/khanzyg/mungchi-secretary-room/commit/3233e2d5cdbbb952de50740d419e1c86c0bc9c4c"
  }
 ]
}'''

def load_seed():
    p = HERE / "seed.json"
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            pass
    try:
        return json.loads(SEED_JSON)
    except Exception:
        return {
            "synced_at": "",
            "synced_iso": "",
            "sources": [],
            "memory": {"files": [], "records": []},
            "slack": {"channel": SLACK_CHANNEL, "channel_id": SLACK_CHANNEL_ID, "messages": []},
            "commits": [],
        }


def build_snapshot(prev):
    results = {}
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = {
            "drive": pool.submit(source_drive),
            "slack": pool.submit(source_slack),
            "github": pool.submit(source_github),
        }
        for key, fut in futures.items():
            try:
                results[key] = fut.result()
            except Exception as exc:  # noqa: BLE001
                results[key] = {"ok": False, "error": str(exc)[:120]}

    prev = prev or {}

    drive = results["drive"]
    if drive.get("ok"):
        memory = {"files": drive.get("files", []), "records": drive.get("records", [])}
        if not memory["records"]:
            memory["records"] = (prev.get("memory") or {}).get("records", [])
        memory["records_note"] = drive.get("records_error") or ""
        memory["newest"] = drive.get("newest", "")
        memory["records_cached"] = bool(drive.get("records_error"))
    else:
        memory = prev.get("memory") or {"files": [], "records": []}

    slack = results["slack"]
    if not slack.get("ok") or not slack.get("messages"):
        slack = prev.get("slack") or {"channel": SLACK_CHANNEL, "messages": []}

    github = results["github"]
    if not github.get("ok"):
        commits = prev.get("commits") or []
    else:
        commits = github.get("commits", [])

    now = datetime.now(KST)
    sources = []
    if drive.get("ok"):
        detail = f"{len(memory['files'])}개 파일"
        sources.append({"key": "drive", "label": "AI Memory", "status": "ok", "detail": detail})
    else:
        sources.append(
            {"key": "drive", "label": "AI Memory", "status": "error",
             "detail": drive.get("error") or "조회 실패"}
        )
    if results["slack"].get("ok"):
        sources.append(
            {"key": "slack", "label": f"#{SLACK_CHANNEL}", "status": "ok",
             "detail": f"메시지 {len((results['slack'].get('messages') or []))}개"}
        )
    else:
        sources.append(
            {"key": "slack", "label": f"#{SLACK_CHANNEL}", "status": "error",
             "detail": results["slack"].get("error") or "조회 실패"}
        )
    if results["github"].get("ok"):
        sources.append(
            {"key": "github", "label": "GitHub", "status": "ok",
             "detail": f"저장소 {len(REPOS) - len(results['github'].get('failed') or [])}/{len(REPOS)}"}
        )
    else:
        sources.append(
            {"key": "github", "label": "GitHub", "status": "error",
             "detail": results["github"].get("error") or "조회 실패"}
        )

    snapshot = {
        "synced_at": now.strftime("%m.%d %H:%M"),
        "synced_iso": now.isoformat(),
        "sources": sources,
        "memory": memory,
        "slack": slack,
        "commits": commits,
    }
    _cache_set("snapshot", snapshot)
    _cache_set("refresh_mark", now.isoformat())
    return snapshot


# ---------------------------------------------------------------- API 키 · 실시간 호출
# 키 원문은 저장소(DATA_DIR)에만 두고, 화면에는 앞 3자와 끝 4자만 보여준다.
PROVIDERS = {
    "openai": {"label": "OpenAI", "agent": "codex"},
    "gemini": {"label": "Google Gemini", "agent": "gemini"},
    "anthropic": {"label": "Anthropic", "agent": "claude"},
    "xai": {"label": "xAI", "agent": "grok"},
    "openrouter": {"label": "OpenRouter", "agent": ""},
}
AGENT_PROVIDER = {"codex": "openai", "gemini": "gemini", "claude": "anthropic", "grok": "xai"}
AGENT_NAMES = {"codex": "코덱스", "gemini": "제미나이", "claude": "클로드", "grok": "그록"}

MODE_FAST = "fast"
MODE_FLAGSHIP = "flagship"
MODE_META = {
    "fast": {"label": "가성비", "note": "경량 모델 · 한 턴 1원대"},
    "flagship": {"label": "최상위", "note": "플래그십 · 한 턴 20~40원"},
}

# 개별 키(각 사 API 직결) — fast
MODELS = {
    "openai": ["gpt-4o-mini", "gpt-4.1-mini"],
    "gemini": ["gemini-2.5-flash", "gemini-flash-latest"],
    "anthropic": ["claude-3-5-haiku-20241022", "claude-3-haiku-20240307"],
    "xai": ["grok-4.20-0309-non-reasoning", "grok-4.7"],
}
# 개별 키 — flagship
MODELS_FLAGSHIP = {
    "openai": ["gpt-6.2-astra", "gpt-6.2-astra-pro", "gpt-4o"],
    "gemini": ["gemini-3.5-flash", "gemini-2.5-flash"],
    "anthropic": ["claude-fable-5.2", "claude-sonnet-4-5"],
    "xai": ["grok-4.20-0309-non-reasoning", "grok-4.7"],
}

# OpenRouter 경유 — fast (실제 목록에 있는 가성비 모델만)
OR_MODELS = {
    "codex": ["openai/gpt-4o-mini", "openai/gpt-4.1-mini"],
    "gemini": ["google/gemini-3.5-flash-lite", "google/gemini-3.1-flash-lite"],
    "claude": ["anthropic/claude-haiku-5.5", "anthropic/claude-haiku-4.5"],
    "grok": ["x-ai/grok-4.20"],
}
# OpenRouter 경유 — flagship.
# gemini-4-neon은 실측 20초대라 10초 제한에 걸려 뒤로 미뤘다(4-hydrogen이 5초 내 응답).
OR_MODELS_FLAGSHIP = {
    "codex": ["openai/gpt-6.2-astra", "openai/gpt-6.2-sol", "openai/gpt-4o"],
    "gemini": ["google/gemini-4-neon", "google/gemini-3.5-flash"],
    "claude": ["anthropic/claude-fable-5.2", "anthropic/claude-sonnet-5.5"],
    "grok": ["x-ai/grok-4.7", "x-ai/grok-4.6"],
}

# 지휘자가 직접 고르는 모델 풀 — 배정된 모델은 임의로 낮추지 않는다.
MODEL_POOL = {
    "codex": [
        {"id": "openai/gpt-6.2-astra", "label": "gpt-6.2-astra", "tier": "max", "note": "고난도 · 핵심"},
        {"id": "openai/gpt-4o-mini", "label": "gpt-4o-mini", "tier": "lite", "note": "단순 · 빠름"},
    ],
    "claude": [
        {"id": "anthropic/claude-fable-5.2", "label": "claude-fable-5.2", "tier": "max", "note": "고난도 · 핵심"},
        {"id": "anthropic/claude-haiku-5.5", "label": "claude-haiku-5.5", "tier": "lite", "note": "단순 · 빠름"},
    ],
    "gemini": [
        {"id": "google/gemini-4-neon", "label": "gemini-4-neon", "tier": "max", "note": "고난도 · 핵심"},
        {"id": "google/gemini-3.5-flash-lite", "label": "gemini-3.5-flash-lite", "tier": "lite", "note": "단순 · 빠름"},
    ],
    "grok": [
        {"id": "x-ai/grok-4.7", "label": "grok-4.7", "tier": "max", "note": "고난도 · 팩폭"},
        {"id": "grok-4.20-0309-non-reasoning", "label": "grok-4.20-0309-non-reasoning", "tier": "lite", "note": "빠름 · 시장반응"},
    ],
}
MODEL_POOL_TEXT = (
    "codex → openai/gpt-6.2-astra(고난도·핵심) 또는 openai/gpt-4o-mini(단순·빠름)\n"
    "claude → anthropic/claude-fable-5.2(고난도·핵심) 또는 anthropic/claude-haiku-5.5(단순·빠름)\n"
    "gemini → google/gemini-4-neon(고난도·핵심) 또는 google/gemini-3.5-flash-lite(단순·빠름)\n"
    "grok → x-ai/grok-4.7(고난도·팩폭) 또는 grok-4.20-0309-non-reasoning(빠름·시장반응)"
)
# 지휘자가 모델명을 조금 다르게 적어도 같은 모델로 받아 준다.
MODEL_ALIASES = {
    "codex": {"gpt-6.2-astra": "openai/gpt-6.2-astra", "astra": "openai/gpt-6.2-astra",
              "gpt-4o-mini": "openai/gpt-4o-mini"},
    "claude": {"claude-fable-5.2": "anthropic/claude-fable-5.2", "fable": "anthropic/claude-fable-5.2",
               "fable-5.2": "anthropic/claude-fable-5.2", "claude-haiku-5.5": "anthropic/claude-haiku-5.5"},
    "gemini": {"gemini-4-neon": "google/gemini-4-neon", "neon": "google/gemini-4-neon",
               "gemini-3.5-flash-lite": "google/gemini-3.5-flash-lite", "flash-lite": "google/gemini-3.5-flash-lite"},
    "grok": {"grok-4.7": "x-ai/grok-4.7", "grok-4.20-0309-non-reasoning": "grok-4.20-0309-non-reasoning",
             "grok-4.20": "grok-4.20-0309-non-reasoning", "grok-4.20-fast": "grok-4.20-0309-non-reasoning",
             "x-ai/grok-4.20": "grok-4.20-0309-non-reasoning"},
}
VENDOR_PROVIDER = {"openai": "openai", "anthropic": "anthropic", "google": "gemini", "x-ai": "xai"}
OR_MODEL_ALIAS = {"grok-4.20-0309-non-reasoning": "x-ai/grok-4.20"}
# 지휘자(뭉치) 후보 — 앞에서부터 시도. 판단은 모드와 상관없이 최고 지휘자가 먼저 맡는다.
OR_CONDUCTOR = {
    "flagship": ["openai/gpt-6.2-astra", "anthropic/claude-fable-5.2", "google/gemini-4-hydrogen"],
    "fast": ["openai/gpt-6.2-astra", "openai/gpt-4o-mini", "google/gemini-3.5-flash-lite",
             "anthropic/claude-haiku-5.5"],
}

CONNECT_TIMEOUT = 2.0
READ_TIMEOUT = 6.0
TURN_BUDGET = 8.8  # 이 미니앱 요청 제한 10초 안에서 안전하게 끝낸다.
# 배정 모델이 10초 안에 못 끝나면 낮은 모델로 내리지 않고 이 안내를 돌려준다.
LIMIT_MSG = "10초 제한 초과 — 풀파워 회의 버튼으로 실행해 주세요"
# gemini-4-neon은 reasoning이 강제라 실측 7.3~10.6초에 답한다(thinkingBudget 0도 무시).
# 이 모델만 예산을 더 주되, 벽시계로 자르고 받은 만큼만 돌려준다.
NEON = "gemini-4-neon"
NEON_CAP = 5.6
# 지휘자가 직접 배정한 네온은 10초 벽 앞에서 최대한 오래 받아 준다(부분 답이라도 포기하지 않게).
NEON_ASSIGNED_CAP = 7.2
ORCH_BUDGET = 8.2  # 지휘자 1회 호출 예산(미니앱 10초 벽 안)
CONDUCTOR_READ = 6.6
CONDUCTOR_PLAN_READ = 7.6  # 배정표는 잘려도 완성된 배정만 건져 쓰므로 넉넉히 준다.

TEAM = {
    "codex": {"name": "코덱스", "role": "코드 · 설계 · 배포"},
    "gemini": {"name": "제미나이", "role": "이미지 · 영상 · 구글"},
    "claude": {"name": "클로드", "role": "카피 · 기획 · 문서"},
    "grok": {"name": "그록", "role": "시장 · 트렌드 · 리서치"},
}
AGENT_ALIASES = {
    "codex": "codex", "코덱스": "codex", "덱스": "codex", "chatgpt": "codex", "gpt": "codex", "openai": "codex",
    "gemini": "gemini", "제미나이": "gemini", "구글": "gemini", "google": "gemini",
    "claude": "claude", "클로드": "claude", "anthropic": "claude",
    "grok": "grok", "그록": "grok", "xai": "grok", "x": "grok",
}


def _mode(raw):
    t = str(raw or "").strip().lower()
    if t in ("flagship", "pro", "best", "진지", "최상위", "최고"):
        return MODE_FLAGSHIP
    return MODE_FAST


def _now_iso():
    return datetime.now(KST).isoformat(timespec="seconds")


def _get_key(provider):
    try:
        conn = _db()
        row = conn.execute("SELECT api_key FROM api_keys WHERE provider = ?", (provider,)).fetchone()
        conn.close()
        return (row[0] or "").strip() if row else ""
    except Exception:
        return ""


def _all_keys():
    try:
        conn = _db()
        rows = conn.execute("SELECT provider, api_key FROM api_keys").fetchall()
        conn.close()
        return {str(r[0]): (r[1] or "").strip() for r in rows}
    except Exception:
        return {}


def mask_key(key):
    """키 원문은 절대 돌려주지 않는다 — 앞 3자와 끝 4자만."""
    k = (key or "").strip()
    if not k:
        return ""
    if len(k) >= 10:
        return k[:3] + "..." + k[-4:]
    if len(k) >= 6:
        return "..." + k[-4:]
    return "..." + k[-1:]


def providers_status():
    keys = _all_keys()
    out = {}
    for name in PROVIDERS:
        raw = keys.get(name) or ""
        out[name] = {"connected": bool(raw), "hint": mask_key(raw) if raw else ""}
    return out


def _set_key(provider, api_key):
    conn = _db()
    if api_key:
        conn.execute(
            "INSERT OR REPLACE INTO api_keys (provider, api_key, updated_at) VALUES (?, ?, ?)",
            (provider, api_key, _now_iso()),
        )
    else:
        conn.execute("DELETE FROM api_keys WHERE provider = ?", (provider,))
    conn.commit()
    conn.close()


def _scrub(text, limit=700):
    """건강·의료 단어가 든 문장은 밖으로 내보내지 않는다."""
    raw = str(text or "").strip()
    if not raw:
        return ""
    kept = []
    for part in re.split(r"(?<=[.!?。\n])\s*", raw):
        piece = part.strip()
        if not piece:
            continue
        if any(w in piece for w in BLOCK_WORDS):
            continue
        kept.append(piece)
    return " ".join(kept)[:limit].strip()


SHARED_CONTEXT = (
    "용민 님(회장)의 1인 사업을 돕는 AI 팀의 짧은 회의다. "
    "진행 중: 아마존 KDP AI 컬러링북 《One Bloom at a Time》·《One Wish at a Time》 판매 준비, "
    "앱인토스 머지 게임 《100억 건물주 만들기》, 뭉치 비서실 아침 브리핑 대시보드, "
    "틱톡·릴스 30초 컬러링북 광고 콘티 6컷(실물 종이 촬영 + 표지 원본)."
)
PERSONAS = {
    "codex": "너는 '코덱스', 코드·제작 담당이다. 구현·테스트·배포 현실을 근거로 말한다.",
    "gemini": "너는 '제미나이', 이미지·영상 담당이다. 시안·촬영 감각을 근거로 말한다.",
    "claude": "너는 '클로드', 문서·기획 담당이다. 정리와 근거를 중시한다.",
    "grok": "너는 '그록', 실시간 리서치 담당이다. 시장·경쟁 반응을 근거로 말한다.",
}
STYLE_RULE = (
    "한국어로 회의 발언만 한다. 인사·설명·목록 없이 바로 말한다. "
    "말풍선에 그대로 뜨므로 이모지는 최대 1개. "
    "건강·의료·체중·병원·약 이야기는 절대 꺼내지 않는다."
)
TASK_RULE = (
    "지휘자가 준 지시를 그대로 수행한다. 실행 가능한 결론과 다음 한 걸음을 2~3문장, 200자 이내로 쓴다."
)


def _redact(text, key=""):
    """오류문에 섞여 나오는 키 조각까지 지운다."""
    t = str(text or "")
    if key:
        t = t.replace(key, "***")
    t = re.sub(r"\b(?:sk|sk-ant|sk-or|xai|AIza)[-_A-Za-z0-9*]{4,}", "***", t)
    return t


def _api_error(data, res, key=""):
    msg = ""
    if isinstance(data, dict):
        err = data.get("error")
        if isinstance(err, dict):
            msg = err.get("message") or err.get("type") or ""
        elif isinstance(err, str):
            msg = err
        if not msg:
            msg = data.get("message") or ""
    if not msg:
        msg = (res.text or "").strip()[:160]
    msg = _redact(re.sub(r"\s+", " ", str(msg))[:160], key)
    return f"HTTP {res.status_code} · {msg}"


def _status_of(message):
    m = re.search(r"HTTP (\d{3})", str(message or ""))
    return int(m.group(1)) if m else 0


def _call_openai_compatible(url, key, model, system, user, extra_headers=None,
                            max_tokens=220, temperature=0.85, timeout=None, extra=None):
    import requests

    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    if extra_headers:
        headers.update(extra_headers)
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "max_tokens": max_tokens,
        "temperature": temperature,
    }
    if extra:
        payload.update(extra)
    res = requests.post(url, headers=headers, json=payload,
                        timeout=timeout or (CONNECT_TIMEOUT, READ_TIMEOUT))
    data = res.json() if res.content else {}
    if not res.ok:
        raise RuntimeError(_api_error(data, res, key))
    choices = data.get("choices") or []
    if not choices:
        return ""
    return ((choices[0] or {}).get("message") or {}).get("content") or ""


def _call_openrouter_stream(key, model, system, user, max_tokens, temperature, budget, extra=None,
                            check=None):
    """OpenRouter SSE를 워커 스레드에서 받고, budget 초가 지나면 응답을 닫아 자른다.

    gemini-4-neon은 reasoning이 필수라 7~10초가 걸린다. 소켓 read 타임아웃은 중간
    keep-alive 때문에 잘 걸리지 않아 요청이 10초 벽을 넘길 수 있으므로, 벽시계로
    예산을 지키고 그때까지 받은 문장을 돌려준다.
    """
    import threading

    import requests

    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "max_tokens": max_tokens,
        "temperature": temperature,
        "stream": True,
    }
    if extra:
        payload.update(extra)

    box = {"res": None, "parts": [], "error": None, "done": False, "early": False}

    def worker():
        try:
            res = requests.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {key}",
                    "Content-Type": "application/json",
                    "HTTP-Referer": "https://pickle.app",
                    "X-Title": "AI Office",
                },
                json=payload,
                stream=True,
                timeout=(CONNECT_TIMEOUT, 30),
            )
            box["res"] = res
            if not res.ok:
                data = res.json() if res.content else {}
                box["error"] = RuntimeError(_api_error(data, res, key))
                return
            for raw in res.iter_lines(chunk_size=1, decode_unicode=False):
                line = raw.decode("utf-8", "ignore") if raw else ""
                if not line or not line.startswith("data:"):
                    continue
                chunk = line[5:].strip()
                if not chunk:
                    continue
                if chunk == "[DONE]":
                    break
                try:
                    obj = json.loads(chunk)
                except Exception:
                    continue
                if obj.get("error"):
                    box["error"] = RuntimeError(str(obj.get("error"))[:160])
                    break
                for ch in obj.get("choices") or []:
                    piece = (ch.get("delta") or {}).get("content")
                    if piece:
                        box["parts"].append(piece)
                        if check is not None and check("".join(box["parts"])):
                            box["early"] = True
                            break
                if box["early"]:
                    break
            if box["early"]:
                try:
                    res.close()
                except Exception:
                    pass
        except Exception as exc:  # noqa: BLE001
            box["error"] = exc
        finally:
            box["done"] = True
            try:
                if box["res"] is not None:
                    box["res"].close()
            except Exception:
                pass

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    thread.join(max(1.0, budget))
    cut = not box["done"] and not box["early"]
    if cut:
        try:
            if box["res"] is not None:
                box["res"].close()
        except Exception:
            pass
        thread.join(0.35)

    text = "".join(box["parts"]).strip()
    if text:
        return text if (box["early"] or not cut) else text + "…"
    if cut:
        raise RuntimeError("응답 시간 초과(neon)")
    err = box["error"]
    if err is not None:
        raise err
    return ""


def _call_gemini(key, model, system, user, max_tokens=512, temperature=0.85, timeout=None):
    import requests

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    gen = {"temperature": temperature, "maxOutputTokens": max_tokens}
    if "pro" not in model:  # Pro 계열은 thinking 강제라 0을 넣으면 400이 난다
        gen["thinkingConfig"] = {"thinkingBudget": 0}
    payload = {
        "system_instruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": user}]}],
        "generationConfig": gen,
    }
    res = requests.post(url, params={"key": key}, json=payload,
                        timeout=timeout or (CONNECT_TIMEOUT, READ_TIMEOUT))
    data = res.json() if res.content else {}
    if not res.ok:
        raise RuntimeError(_api_error(data, res, key))
    cands = data.get("candidates") or []
    parts = ((cands[0] or {}).get("content") or {}).get("parts") if cands else []
    return "".join((p.get("text") or "") for p in (parts or [])).strip()


def _call_anthropic(key, model, system, user, max_tokens=220, temperature=0.85, timeout=None):
    import requests

    res = requests.post(
        "https://api.anthropic.com/v1/messages",
        headers={
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        },
        json={
            "model": model,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        },
        timeout=timeout or (CONNECT_TIMEOUT, READ_TIMEOUT),
    )
    data = res.json() if res.content else {}
    if not res.ok:
        raise RuntimeError(_api_error(data, res, key))
    for part in data.get("content") or []:
        if part.get("type") == "text" and part.get("text"):
            return part["text"].strip()
    return ""


def _affordable_tokens(message):
    m = re.search(r"can only afford (\d+)", str(message or ""))
    return int(m.group(1)) if m else 0


def _dispatch(provider, key, model, system, user, max_tokens=220, temperature=0.85,
              timeout=None, extra=None, budget=None, stream=False):
    try:
        return _dispatch_once(provider, key, model, system, user, max_tokens,
                             temperature, timeout, extra, budget, stream)
    except Exception as exc:  # noqa: BLE001
        msg = str(exc)
        afford = _affordable_tokens(msg)
        if 120 < afford < max_tokens:
            # 잔액이 적어 요청 상한을 넘겼다 → 상한을 낮춰 한 번 더
            return _dispatch_once(provider, key, model, system, user, afford - 60,
                                  temperature, timeout, extra, budget, stream)
        if _status_of(msg) == 402 and max_tokens > 300 and "maximum cost" in msg.lower():
            # 잔액이 아주 적을 때: 작은 상한이면 통과하는 경우가 있다
            return _dispatch_once(provider, key, model, system, user, 300,
                                  temperature, timeout, extra, budget, stream)
        raise


def _dispatch_once(provider, key, model, system, user, max_tokens, temperature, timeout, extra,
                   budget=None, stream=False):
    if provider == "openai":
        return _call_openai_compatible("https://api.openai.com/v1/chat/completions", key, model,
                                       system, user, max_tokens=max_tokens,
                                       temperature=temperature, timeout=timeout)
    if provider == "xai":
        return _call_openai_compatible("https://api.x.ai/v1/chat/completions", key, model,
                                       system, user, max_tokens=max_tokens,
                                       temperature=temperature, timeout=timeout)
    if provider == "openrouter":
        if budget and (stream or NEON in model):
            return _call_openrouter_stream(key, model, system, user, max_tokens,
                                           temperature, budget, extra)
        return _call_openai_compatible(
            "https://openrouter.ai/api/v1/chat/completions", key, model, system, user,
            extra_headers={"HTTP-Referer": "https://pickle.app", "X-Title": "AI Office"},
            max_tokens=max_tokens, temperature=temperature, timeout=timeout, extra=extra,
        )
    if provider == "gemini":
        return _call_gemini(key, model, system, user, max_tokens=max_tokens,
                            temperature=temperature, timeout=timeout)
    if provider == "anthropic":
        return _call_anthropic(key, model, system, user, max_tokens=max_tokens,
                               temperature=temperature, timeout=timeout)
    return ""


def _clean_reply(text, limit=240):
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    t = t.strip(' "\'“”‘’')
    t = re.sub(r"^(코덱스|제미나이|클로드|그록|Codex|Gemini|Claude|Grok)\s*[:：]\s*", "", t, flags=re.I)
    if len(t) > limit:
        t = t[:limit].rsplit(" ", 1)[0] + "…"
    return t


def _agent_attempts(agent, mode):
    """한 직원의 시도 순서: flagship+OpenRouter 키가 있으면 최상위 OpenRouter 우선 → 개별 키 폴백."""
    m = _mode(mode)
    flag = (m == MODE_FLAGSHIP)
    out = []
    or_key = _get_key("openrouter")
    own = AGENT_PROVIDER.get(agent)
    own_key = _get_key(own) if own else None

    if flag and or_key:
        if agent == "grok" and own_key:
            for model in MODELS_FLAGSHIP.get(own, []):
                out.append({"prov": own, "key": own_key, "model": model,
                            "cap": 4.5, "extra": None})
        for idx, model in enumerate(OR_MODELS_FLAGSHIP.get(agent, [])):
            neon = NEON in model
            out.append({"prov": "openrouter", "key": or_key, "model": model,
                        "cap": NEON_CAP if (neon or idx == 0) else READ_TIMEOUT,
                        "extra": {"reasoning": {"effort": "minimal" if neon else "low"}}})
        if own_key and agent != "grok":
            for idx, model in enumerate(MODELS_FLAGSHIP.get(own, [])):
                out.append({"prov": own, "key": own_key, "model": model,
                            "cap": 4.5 if idx == 0 else READ_TIMEOUT, "extra": None})
        return out, m, flag

    if own_key:
        models = (MODELS_FLAGSHIP if flag else MODELS).get(own, [])
        for idx, model in enumerate(models):
            out.append({"prov": own, "key": own_key, "model": model,
                        "cap": 4.5 if idx == 0 else READ_TIMEOUT, "extra": None})
    if or_key:
        models = (OR_MODELS_FLAGSHIP if flag else OR_MODELS).get(agent, [])
        for model in models:
            out.append({"prov": "openrouter", "key": or_key, "model": model,
                        "cap": READ_TIMEOUT,
                        "extra": {"reasoning": {"effort": "low"}} if flag else None})
    return out, m, flag


# ------------------------------------------------ 지휘자 배정 모델
def _model_pool(agent):
    return MODEL_POOL.get(agent, [])


def _model_label(model):
    return str(model or "").split("/")[-1]


def _model_tier(agent, model):
    for m in _model_pool(agent):
        if m["id"] == model:
            return m["tier"]
    return "max"


def _default_model(agent, mode):
    """지휘자가 모델을 비우거나 못 알아볼 때: 모드에 맞는 기본값(최상위=최상위, 가성비=경량)."""
    want = "max" if _mode(mode) == MODE_FLAGSHIP else "lite"
    pool = _model_pool(agent)
    for m in pool:
        if m["tier"] == want:
            return m["id"]
    return pool[0]["id"] if pool else ""


def _resolve_agent_model(agent, raw):
    """지휘자가 적은 모델명 → 그 직원의 모델 풀 안의 정확한 id. 못 알아보면 빈 문자열."""
    t = str(raw or "").strip().lower().replace(" ", "")
    if not t:
        return ""
    alias = MODEL_ALIASES.get(agent, {}).get(t)
    if alias:
        return alias
    for m in _model_pool(agent):
        if t in (m["id"].lower(), m["label"].lower()):
            return m["id"]
    bare = t.split("/")[-1]
    for m in _model_pool(agent):
        if bare in (m["id"].lower(), m["label"].lower()):
            return m["id"]
    return ""


def _model_attempts(agent, model):
    """지휘자가 배정한 모델 하나만 부른다. 같은 모델의 다른 경로는 되지만 모델 교체는 없다."""
    own = AGENT_PROVIDER.get(agent)
    own_key = _get_key(own) if own else ""
    or_key = _get_key("openrouter")
    tier = _model_tier(agent, model)
    flag = (tier == "max")
    extra = ({"reasoning": {"effort": "minimal" if NEON in model else "low"}}
             if flag else None)
    if NEON in model:
        cap = NEON_ASSIGNED_CAP
    elif flag:
        cap = READ_TIMEOUT
    else:
        cap = 4.5
    out = []
    if "/" in model:
        vendor, bare = model.split("/", 1)
        if or_key:
            out.append({"prov": "openrouter", "key": or_key, "model": model,
                        "cap": cap, "extra": extra, "stream": True})
        if own_key and VENDOR_PROVIDER.get(vendor) == own:
            out.append({"prov": own, "key": own_key, "model": bare,
                        "cap": cap, "extra": None})
    else:
        if own_key:
            out.append({"prov": own, "key": own_key, "model": model,
                        "cap": cap, "extra": None})
        or_model = OR_MODEL_ALIAS.get(model) or (f"{own}/{model}" if own else "")
        if or_key and or_model:
            out.append({"prov": "openrouter", "key": or_key, "model": or_model,
                        "cap": cap, "extra": extra, "stream": True})
    return [a for a in out if a["key"]]


def _is_timeout(msg):
    low = str(msg or "").lower()
    return any(w in low for w in ("timed out", "timeout", "시간 초과", "timed-out"))


def run_turn(agent, prompt, history, mode="fast", task="", assigned_model=""):
    """AI 하나의 1턴. 지휘자가 배정한 assigned_model은 낮은 모델로 내리지 않고 그대로 부른다."""
    agent = str(agent or "").strip().lower()
    m = _mode(mode)
    out = {"agent": agent, "reply": "", "model": "", "error": None, "provider": "",
           "mode": m, "switched": False, "assigned_model": "", "downgraded": False,
           "limit_hit": False}
    if agent not in AGENT_PROVIDER:
        out["error"] = "이 AI는 API 호출 대상이 아니에요"
        return out

    assigned = ""
    raw_assigned = str(assigned_model or "").strip()
    if raw_assigned:
        assigned = _resolve_agent_model(agent, raw_assigned)
        if not assigned:
            out["error"] = f"지휘자가 배정한 모델({raw_assigned})은 이 AI 모델 풀에 없어요"
            return out
        out["assigned_model"] = assigned

    assignment = _scrub(task, 300)
    system = f"{SHARED_CONTEXT} {PERSONAS[agent]} {STYLE_RULE} " + (TASK_RULE if assignment else
                                                                   "발언은 1~2문장, 120자 이내.")
    if assignment:
        system += f" 지휘자(뭉치)가 내린 지시: {assignment}"

    topic = _scrub(prompt, 700)
    if not topic:
        if str(prompt or "").strip():
            out["error"] = "안건에 건강·의료 이야기가 섞여 있어 AI에게 보내지 않았어요"
        else:
            out["error"] = "안건이 비어 있어요"
        return out

    said = []
    if isinstance(history, list):
        for item in history[-4:]:
            if not isinstance(item, dict):
                continue
            who = _scrub(item.get("agent") or item.get("speaker") or "", 40)
            line = _scrub(item.get("text") or item.get("reply") or "", 220)
            if line:
                said.append(f"{who or '동료'}: {line}")
    user = topic if not said else "[앞선 발언]\n" + "\n".join(said) + "\n\n[안건]\n" + topic

    if assigned:
        attempts = _model_attempts(agent, assigned)
        flag = (_model_tier(agent, assigned) == "max")
    else:
        attempts, m, flag = _agent_attempts(agent, m)
    out["mode"] = m
    if not attempts:
        out["error"] = (f"배정된 {assigned} 모델을 부를 키가 없어요 — OpenRouter 키를 넣어 주세요"
                        if assigned else "연결된 API 키가 없어요 — 아래에서 키를 1개 이상 넣어 주세요")
        return out

    deadline = time.time() + TURN_BUDGET
    # OpenRouter 폴백이 뒤에 있으면 개별 키 구간은 예산의 일부만 쓴다(한쪽이 먹통이어도 폴백이 살아남게).
    has_or = any(a["prov"] == "openrouter" for a in attempts)
    if assigned:
        own_cut = deadline  # 배정 모델은 폴백이 없으니 남은 예산을 그 모델에 쓴다.
    else:
        own_cut = (time.time() + (4.5 if agent == "grok" else 2.6)) if has_or else deadline
    errors = []
    own_failed = False
    dead = set()
    for at in attempts:
        if at["prov"] in dead:
            continue
        limit = deadline if at["prov"] == "openrouter" else min(deadline, own_cut)
        left = limit - time.time()
        if left < 1.2:
            if assigned:
                out["limit_hit"] = True
                out["error"] = LIMIT_MSG
                return out
            if at["prov"] == "openrouter":
                break
            own_failed = True
            continue
        read_cap = min(at["cap"], max(1.2, left - 0.25))
        try:
            mt = 800 if NEON in at["model"] else (360 if flag else 220)
            reply = _dispatch(
                at["prov"], at["key"], at["model"], system, user,
                max_tokens=mt,
                temperature=0.85,
                timeout=(min(CONNECT_TIMEOUT, read_cap), read_cap),
                extra=at["extra"],
                budget=read_cap if at["prov"] == "openrouter" else None,
                stream=bool(at.get("stream")),
            )
        except Exception as exc:  # noqa: BLE001
            msg = _redact(str(exc), at["key"])
            msg = re.sub(r"\s+", " ", msg)[:120]
            errors.append(f"{at['prov']}/{at['model']}: {msg}")
            low = msg.lower()
            if assigned and _is_timeout(msg):
                out["limit_hit"] = True
            if (_status_of(msg) == 401 or "no credits remaining" in low or "insufficient" in low
                    or (_status_of(msg) == 402 and "maximum cost" not in low and "in-flight" not in low)
                    or "quota" in low):
                dead.add(at["prov"])  # 계정 자체가 비었으면 그 프로바이더의 다른 모델도 소용없다
            if at["prov"] != "openrouter":
                own_failed = True
            continue
        reply = _clean_reply(reply, 280 if assignment else 240)
        if reply:
            out.update({"reply": reply, "model": at["model"], "provider": at["prov"],
                        "switched": bool(own_failed and at["prov"] == "openrouter")})
            return out
        errors.append(f"{at['prov']}/{at['model']}: 빈 응답")

    if assigned:
        # 배정 모델은 다른 모델로 대체하지 않는다 — 실패 이유를 그대로 보여 준다.
        if out["limit_hit"]:
            out["error"] = LIMIT_MSG
        elif errors:
            out["error"] = f"배정된 {assigned} 호출 실패 · " + " / ".join(errors[-2:])
        else:
            out["error"] = LIMIT_MSG
        return out

    out["error"] = ("응답을 받지 못했어요 · " + " / ".join(errors[-2:])) if errors else "응답 시간 초과"
    return out


# ---------------------------------------------------------------- 오케스트레이션
CONDUCTOR_SYSTEM = (
    "너는 '뭉치', 용민 님의 AI 팀 최고 지휘자다. 회장의 안건을 읽고 2~3명에게 일을 나눠 준다. "
    "팀: codex(코드·설계·테스트·PDF·배포), gemini(이미지·영상·구글), claude(카피·기획·문서·근거), grok(시장·경쟁·트렌드·팩폭). "
    "각자에게 바로 실행할 구체적 지시를 서로 겹치지 않게 쓴다. "
    "각 배정마다 그 일의 난이도·성격을 보고 아래 모델 풀에서 model을 정확한 이름으로 하나 적는다. "
    "고난도·핵심·최종 산출물은 최상위 모델, 단순 확인·짧은 요약·사실 조회는 경량 모델, 애매하면 최상위. "
    "네가 고른 모델은 그대로 실행되고 임의로 낮춰지지 않는다.\n"
    "모델 풀:\n" + MODEL_POOL_TEXT + "\n"
    "설명·인사·코드블록 없이 JSON 하나만 출력한다. 건강·의료·체중·병원·약 이야기는 절대 쓰지 않는다."
)
PLAN_SCHEMA = (
    '{"note":"안건 총평 40자",'
    '"assignments":[{"agent":"codex|gemini|claude|grok",'
    '"model":"모델 풀의 정확한 이름",'
    '"task":"80자 이내 지시",'
    '"reason":"20자"}]}'
)
SUMMARY_SYSTEM = (
    "너는 '뭉치', AI 팀 지휘자다. 직원들의 답변을 회장에게 보고할 최종 종합 보고로 정리한다. "
    "정확히 3~4줄, 각 줄은 한 문장, 총 320자 이내. 결론·담당·다음 한 걸음이 드러나게 쓴다. "
    "번호·불릿·인사·머리말 없이 줄바꿈으로만 구분한다. 건강·의료·체중·병원·약 이야기는 절대 쓰지 않는다."
)


def _conductor_attempts(mode):
    m = _mode(mode)
    flag = (m == MODE_FLAGSHIP)
    out = []
    or_key = _get_key("openrouter")
    if or_key:
        for model in OR_CONDUCTOR[m]:
            out.append((model, or_key, "openrouter",
                        {"reasoning": {"effort": "minimal" if ("astra" in model or NEON in model) else "low"}}))
    for prov in ("openai", "gemini", "anthropic", "xai"):
        key = _get_key(prov)
        if not key:
            continue
        models = (MODELS_FLAGSHIP if flag else MODELS).get(prov, [])
        if models:
            out.append((models[0], key, prov, None))
    return out


def _call_deadline(fn, cap):
    """벽시계로 자른다. keep-alive 때문에 소켓 timeout이 안 걸려도 10초 벽을 넘지 않게."""
    import threading

    box = {"value": None, "error": None, "done": False}

    def worker():
        try:
            box["value"] = fn()
        except Exception as exc:  # noqa: BLE001
            box["error"] = exc
        finally:
            box["done"] = True

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    thread.join(max(0.6, cap))
    if not box["done"]:
        raise RuntimeError("응답 시간 초과")
    if box["error"] is not None:
        raise box["error"]
    return box["value"]


def conductor_call(system, user, mode, max_tokens=700, temperature=0.35, validate=None):
    """지휘자 1회 호출. (text, model, provider) / 실패하거나 형식이 틀리면 다음 모델로."""
    attempts = _conductor_attempts(mode)
    if not attempts:
        raise RuntimeError("연결된 API 키가 없어요")
    deadline = time.time() + ORCH_BUDGET
    errors = []
    dead = set()
    for model, key, prov, extra in attempts:
        if prov in dead:
            continue
        left = deadline - time.time()
        if left < 1.6:
            break
        read_cap = min(CONDUCTOR_READ if prov == "openrouter" else 3.5, max(1.6, left - 0.2))
        try:
            text = _call_deadline(
                lambda: _dispatch(prov, key, model, system, user, max_tokens=max_tokens,
                                  temperature=temperature,
                                  timeout=(min(CONNECT_TIMEOUT, read_cap), read_cap),
                                  extra=extra),
                read_cap + 0.15,
            )
        except Exception as exc:  # noqa: BLE001
            msg = _redact(str(exc), key)[:100]
            errors.append(f"{prov}/{model}: {msg}")
            low = msg.lower()
            if (_status_of(msg) == 401 or "no credits remaining" in low or "insufficient" in low
                    or (_status_of(msg) == 402 and "maximum cost" not in low and "in-flight" not in low)
                    or "quota" in low):
                dead.add(prov)
            continue
        if not str(text or "").strip():
            errors.append(f"{prov}/{model}: 빈 응답")
            continue
        if validate is not None:
            try:
                good = bool(validate(text))
            except Exception:
                good = False
            if not good:
                errors.append(f"{prov}/{model}: 형식 불일치")
                continue
        return text, model, prov
    raise RuntimeError(" / ".join(errors[-2:]) if errors else "응답 시간 초과")


def _salvage_plan(text):
    """잘린 JSON에서도 완성된 배정 객체만 건져 배정표를 만든다(10초 벽 앞에서 지휘자 판단을 살린다)."""
    raw = str(text or "")
    i = raw.find('"assignments"')
    if i < 0:
        return None
    j = raw.find("[", i)
    if j < 0:
        return None
    items = []
    depth = 0
    start = None
    in_str = False
    esc = False
    for k in range(j + 1, len(raw)):
        ch = raw[k]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            if depth == 0:
                start = k
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0 and start is not None:
                try:
                    obj = json.loads(raw[start:k + 1])
                    if isinstance(obj, dict):
                        items.append(obj)
                except Exception:
                    pass
                start = None
        elif ch == "]" and depth == 0:
            break
    if len(items) < 2:
        return None
    note = ""
    mm = re.search(r'"note"\s*:\s*"((?:[^"\\]|\\.)*)"', raw)
    if mm:
        try:
            note = json.loads('"' + mm.group(1) + '"')
        except Exception:
            note = mm.group(1)
    return {"note": note, "assignments": items}


def _plan_done(text):
    """배정이 3개 완성됐거나 JSON이 끝났으면 더 기다리지 않는다."""
    if _json_block(text) is not None:
        return True
    data = _salvage_plan(text)
    return bool(data and len(data.get("assignments") or []) >= 3)


def conductor_plan(system, user, mode):
    """배정표 전용 지휘자 호출. 벽시계로 자르되 잘린 응답에서도 배정을 건져 쓴다."""
    attempts = _conductor_attempts(mode)
    if not attempts:
        raise RuntimeError("연결된 API 키가 없어요")
    deadline = time.time() + ORCH_BUDGET
    errors = []
    dead = set()
    for model, key, prov, extra in attempts:
        if prov in dead:
            continue
        left = deadline - time.time()
        if left < 1.5:
            break
        cap = min(CONDUCTOR_PLAN_READ if prov == "openrouter" else 3.2, max(1.5, left - 0.15))
        try:
            if prov == "openrouter":
                text = _call_openrouter_stream(key, model, system, user, 550, 0.3, cap, extra,
                                               check=_plan_done)
            else:
                text = _call_deadline(
                    lambda: _dispatch(prov, key, model, system, user, max_tokens=550,
                                      temperature=0.3, timeout=(min(CONNECT_TIMEOUT, cap), cap),
                                      extra=extra),
                    cap + 0.15,
                )
        except Exception as exc:  # noqa: BLE001
            msg = _redact(str(exc), key)[:100]
            errors.append(f"{prov}/{model}: {msg}")
            low = msg.lower()
            if (_status_of(msg) == 401 or "no credits remaining" in low or "insufficient" in low
                    or (_status_of(msg) == 402 and "maximum cost" not in low and "in-flight" not in low)
                    or "quota" in low):
                dead.add(prov)
            continue
        data = _json_block(text) or _salvage_plan(text)
        rows = _norm_assignments(data or {}, mode)
        if len(rows) >= 2:
            return data, rows, model, prov
        errors.append(f"{prov}/{model}: 배정 2명 미만")
    raise RuntimeError(" / ".join(errors[-2:]) if errors else "응답 시간 초과")


def _json_block(text):
    t = str(text or "").strip()
    t = re.sub(r"^```[a-zA-Z]*\s*", "", t)
    t = re.sub(r"\s*```$", "", t)
    start = t.find("{")
    end = t.rfind("}")
    if start < 0 or end <= start:
        return None
    raw = t[start:end + 1]
    for candidate in (raw, re.sub(r",\s*([}\]])", r"\1", raw)):
        try:
            val = json.loads(candidate)
            if isinstance(val, dict):
                return val
        except Exception:
            continue
    return None


ROUTE_HINTS = [
    ("codex", ["코드", "개발", "구현", "버그", "설계", "배포", "테스트", "api", "앱", "깃허브",
               "github", "서버", "db", "스키마", "리팩터", "게임", "자동화"]),
    ("claude", ["카피", "문구", "기획", "문서", "정리", "보고서", "회의록", "노션", "notion",
                "근거", "요약", "이메일", "메일", "계약", "정책", "설명"]),
    ("grok", ["시장", "경쟁", "트렌드", "리서치", "팩폭", "반응", "가격", "마케팅", "광고",
              "sns", "틱톡", "인스타", "검색", "고객", "니치"]),
    ("gemini", ["이미지", "영상", "사진", "시안", "비주얼", "디자인", "컬러", "썸네일",
                "촬영", "구글", "드라이브", "시트", "로고", "표지"]),
]
ROLE_TASK = {
    "codex": "구현 관점에서 지금 바로 손댈 코드·구조 작업과 순서를 정하고, 리스크 한 가지를 짚어줘.",
    "gemini": "이미지·영상·시안 관점에서 이번에 만들 산출물과 촬영·생성 방법을 구체적으로 제안해줘.",
    "claude": "문서·기획 관점에서 이 안건을 정리한 실행 초안과 확인할 근거를 제시해줘.",
    "grok": "시장·경쟁 관점에서 지금 통할 각도와 경쟁사가 못 하는 지점을 팩폭으로 짚어줘.",
}


def _heuristic_plan(prompt, mode):
    """지휘자 호출이 안 될 때: 키워드로 3명 배정하고, 모드는 기본 모델로 따른다."""
    text = str(prompt or "").lower()
    scores = {}
    for agent, words in ROUTE_HINTS:
        scores[agent] = sum(1 for w in words if w in text)
    order = sorted(TEAM.keys(), key=lambda a: (-scores.get(a, 0), ["codex", "claude", "grok", "gemini"].index(a)))
    picked = [a for a in order if scores.get(a, 0) > 0][:3]
    for a in ("claude", "codex", "grok"):
        if len(picked) >= 2:
            break
        if a not in picked:
            picked.append(a)
    short = re.sub(r"\s+", " ", str(prompt or "")).strip()[:90]
    assignments = []
    for a in picked[:4]:
        model = _default_model(a, mode)
        assignments.append({
            "agent": a, "name": TEAM[a]["name"], "role": TEAM[a]["role"],
            "model": model, "model_label": _model_label(model), "tier": _model_tier(a, model),
            "task": f"{short} — " + ROLE_TASK[a],
            "reason": "키워드 기반 자동 배정",
        })
    return {
        "assignments": assignments,
        "note": "지휘자 모델 호출이 안 돼 키워드로 기본 배정했어요.",
    }


def _norm_assignments(data, mode="fast"):
    out = []
    if not isinstance(data, dict):
        return out
    raw = data.get("assignments") or data.get("plan") or []
    if not isinstance(raw, list):
        return out
    for item in raw:
        if not isinstance(item, dict):
            continue
        key = str(item.get("agent") or item.get("who") or "").strip().lower()
        key = AGENT_ALIASES.get(key, key)
        if key not in TEAM or any(x["agent"] == key for x in out):
            continue
        task = _scrub(item.get("task") or item.get("instruction") or "", 200)
        reason = _scrub(item.get("reason") or "", 80)
        if not task:
            continue
        # 지휘자가 직접 고른 모델 — 못 알아보면 모드 기본값으로만 채운다.
        model = _resolve_agent_model(key, item.get("model") or item.get("model_id") or "")
        picked = bool(model)
        if not model:
            model = _default_model(key, mode)
        out.append({"agent": key, "name": TEAM[key]["name"], "role": TEAM[key]["role"],
                    "model": model, "model_label": _model_label(model),
                    "tier": _model_tier(key, model), "model_chosen": picked,
                    "task": task, "reason": reason})
    return out[:4]


def orchestrate_plan(prompt, mode):
    """안건 → 배정표. 지휘자 1회 호출, 실패하면 키워드 배정으로 대체."""
    m = _mode(mode)
    topic = _scrub(prompt, 800)
    if not topic:
        msg = ("안건에 건강·의료 이야기가 섞여 있어 AI에게 보내지 않았어요"
               if str(prompt or "").strip() else "안건이 비어 있어요")
        return {"ok": False, "message": msg, "assignments": [], "mode": m}
    if not _conductor_attempts(m):
        return {"ok": False, "message": "연결된 API 키가 없어요 — 아래에서 키를 1개 이상 넣어 주세요",
                "assignments": [], "mode": m}

    user = (
        f"[안건]\n{topic}\n\n"
        f"[모드]\n{MODE_META[m]['label']}\n\n"
        f"[출력 형식 — 이 JSON만, 2~3명]\n{PLAN_SCHEMA}"
    )
    warning = ""

    def _valid_plan(text):
        return len(_norm_assignments(_json_block(text) or {}, m)) >= 2

    try:
        data, assignments, model, prov = conductor_plan(CONDUCTOR_SYSTEM, user, m)
        note = _scrub(data.get("note") or data.get("summary") or "", 120)
        if len(assignments) < 2:
            raise RuntimeError("지휘자 배정이 2명 미만")
    except Exception as exc:  # noqa: BLE001
        fallback = _heuristic_plan(topic, m)
        return {
            "ok": True, "source": "heuristic", "mode": m, "conductor": "",
            "assignments": fallback["assignments"], "note": fallback["note"],
            "warning": _redact(str(exc))[:160],
        }
    return {
        "ok": True, "source": "conductor", "mode": m, "conductor": f"{model}",
        "assignments": assignments, "note": note, "warning": warning,
    }


def orchestrate_summary(prompt, results, mode):
    """직원 답변들 → 최종 종합 보고 3~4줄."""
    m = _mode(mode)
    topic = _scrub(prompt, 700)
    clean = []
    if isinstance(results, list):
        for item in results[:4]:
            if not isinstance(item, dict):
                continue
            key = str(item.get("agent") or "").strip().lower()
            key = AGENT_ALIASES.get(key, key)
            if key not in TEAM:
                continue
            reply = _scrub(item.get("reply") or item.get("text") or "", 500)
            if reply:
                clean.append({"agent": key, "name": TEAM[key]["name"], "reply": reply})
    if not clean:
        return {"ok": False, "message": "정리할 직원 답변이 없어요", "summary": "", "mode": m}

    body = "\n".join(f"- {c['name']}: {c['reply']}" for c in clean)
    user = f"[안건]\n{topic or '(요약 없음)'}\n\n[직원 보고]\n{body}\n\n[요청]\n3~4줄 최종 종합 보고만."
    try:
        def _valid_lines(text):
            return len([ln for ln in str(text or "").splitlines() if ln.strip()]) >= 2

        text, model, prov = conductor_call(SUMMARY_SYSTEM, user, m, max_tokens=600,
                                          temperature=0.4, validate=_valid_lines)
        lines = [ln.strip(" -•·\t") for ln in str(text or "").splitlines() if ln.strip()]
        lines = [_scrub(ln, 200) for ln in lines][:4]
        lines = [ln for ln in lines if ln]
        if len(lines) < 2:
            raise RuntimeError("지휘자 요약이 2줄 미만")
        return {"ok": True, "source": "conductor", "mode": m, "conductor": model,
                "lines": lines, "summary": "\n".join(lines), "warning": ""}
    except Exception as exc:  # noqa: BLE001
        lines = [f"{c['name']}: {c['reply'][:90]}" for c in clean][:4]
        return {
            "ok": True, "source": "digest", "mode": m, "conductor": "",
            "lines": lines, "summary": "\n".join(lines),
            "warning": _redact(str(exc))[:160],
            "message": "지휘자 요약 호출이 안 돼 직원 보고를 그대로 모았어요.",
        }


# ---------------------------------------------------------------- 라우트
# ---------------------------------------------------------------- PC 협업 사무실 브리지 (읽기 전용)
# PC에서 도는 협업 사무실 브리지의 '읽기' 경로만 골라 부른다.
# 실행(/run·/exec)·설정·업데이트 경로는 여기 코드에 아예 없다. 토큰은 화면으로 나가지 않는다.
PC_AGENT_ORDER = ["codex", "claude", "gemini", "grok"]
PC_AGENT_NAMES = {"codex": "코덱스", "claude": "클로드", "gemini": "제미나이", "grok": "그록"}
PC_CFG_PATHS = [
    DATA_DIR / "pc_bridge.json",
    Path("/workspace/work/pc_office_bridge.json"),
]
# v4 — 외부 AI 참여(호출자 명부·내 등급)와 공유 안건 보드.
# 읽기 경로는 GET, 보드 쓰기는 POST 만 연다. 그 밖의 쓰기(/exec·/run·설정·업데이트)는 여기 없다.
PC_ALLOWED_GET = ("/api/live", "/health", "/jobs/",
                  "/api/callers", "/api/whoami", "/api/board")
PC_ALLOWED_POST = ("/api/board", "/run")
PC_ALLOWED = PC_ALLOWED_GET

# 말랑이 노하우 #4 — invited 에 이 둘이 들어 있는 열린 안건은 전부 inbox 로 취급한다.
BOARD_INBOX_IDS = ("mungchi", "muse")

ROLE_LABELS = {"read": "조회 전용", "council": "회의 참여", "exec": "실행 허용"}


class BridgeOffline(Exception):
    """PC 브리지가 없거나 응답하지 않는다 — 화면은 단독 모드로 넘어간다."""

    def __init__(self, reason, detail="", code="", current=None):
        self.reason = str(reason or "offline")
        self.detail = str(detail or "")[:160]
        self.code = str(code or "")[:40]
        self.current = current if isinstance(current, dict) else None
        super().__init__(self.reason)


# 계약(2026-12-11-bridge-tunnel-signal.md §2·§4) — 원격이 스스로 가르는 실패 사유.
#   tunnel_down    : 연결 실패·DNS·타임아웃·빈 응답 → 터널/네트워크 단절(잠시 뒤 재시도)
#   bridge_down    : 502·503·504(ERR_NGROK_8012 등) → 터널은 살아 있고 PC 브리지가 죽음(PC에서 다시 켜기)
#   tunnel_suspect : 200 인데 JSON 이 아님 → ngrok 경고 HTML 등(같은 주소 1회 재시도 후 터널 끊김 취급)
#   auth           : 401·403 → 브리지는 살아 있고 토큰·권한 문제(재시도 무의미)
#   server_error   : 500 → 브리지 내부 오류
#   offline        : 위 어디에도 안 걸리는 옛 실패(호환용)
PC_CAUSES = ("tunnel_down", "bridge_down", "tunnel_suspect", "auth",
             "server_error", "not_configured", "offline")
# "브리지에 닿지 못했다"로 취급하는 사유 — 이때만 단독 모드 안내를 띄운다.
PC_OFFLINE_REASONS = ("offline", "tunnel_down", "bridge_down", "tunnel_suspect", "fetch")


def _pc_unreachable(reason):
    """브리지에 닿지 못한 실패인가(단독 모드) — 404·등급·토큰 문제와 구분한다."""
    return str(reason or "") in PC_OFFLINE_REASONS or str(reason or "") == "not_configured"


def _pc_cfg():
    """(url, token). 환경변수 → 데이터 폴더 파일 → 작업 폴더 파일 순서."""
    url = (os.environ.get("PC_OFFICE_URL") or "").strip().rstrip("/")
    token = (os.environ.get("PC_OFFICE_TOKEN") or "").strip()
    if url and token:
        return url, token
    for path in PC_CFG_PATHS:
        try:
            if not path.exists():
                continue
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(data, dict):
            continue
        u = str(data.get("url") or "").strip().rstrip("/")
        t = str(data.get("token") or "").strip()
        if u and t:
            return u, t
    return "", ""


def _pc_http(path, timeout=4.0, method="GET", payload=None, allow=None):
    """PC 브리지에 한 번 묻는다. 허용목록(읽기 + 보드 쓰기) 밖의 경로는 부르지 않는다.

    실패는 하나로 뭉개지 않고 계약 §2 의 표대로 가른다 — 폰 화면에서
    "PC 꺼짐"(bridge_down)과 "터널 끊김"(tunnel_down)이 갈리게 하기 위해서다.
    /health 는 토큰 없이 부를 수 있는 유일한 공개 경로라 토큰이 없어도 부른다.
    allow 를 주면 그 판정 함수가 경로(쿼리 제외)를 직접 본다 — 총괄셰프 경로가 그렇다.
    """
    url, token = _pc_cfg()
    public = str(path).split("?")[0] in ("/health",)
    if not url or (not token and not public):
        raise BridgeOffline("not_configured", "PC 브리지 주소·토큰이 아직 없습니다.")
    method = str(method or "GET").upper()
    if allow is not None:
        ok_path = bool(allow(str(path).split("?")[0]))
    else:
        allowed = PC_ALLOWED_GET if method == "GET" else (PC_ALLOWED_POST if method == "POST" else ())
        ok_path = bool(allowed) and str(path).startswith(allowed)
    if not ok_path:
        raise BridgeOffline("bad_path")
    body = None
    headers = {
        "ngrok-skip-browser-warning": "true",
        "Accept": "application/json",
        "User-Agent": "mungchi-mini-office/1.0",
    }
    if token:
        headers["Authorization"] = "Bearer " + token
    if method != "GET":
        body = json.dumps(payload or {}, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    req = urllib.request.Request(url + path, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            raw = res.read(500_000)
    except urllib.error.HTTPError as exc:
        try:
            body = exc.read(4000).decode("utf-8", "replace")
        except Exception:
            body = ""
        # 1) 게이트웨이는 살아 있는데 브리지가 죽은 경우 (ngrok: ERR_NGROK_8012 / endpoint offline)
        body_low = body.lower()
        if exc.code in (502, 503, 504):
            why = "endpoint offline(ERR_NGROK_8012)" if "8012" in body or "offline" in body_low else ""
            raise BridgeOffline("bridge_down", ("터널 응답 %d %s" % (exc.code, why)).strip())
        # 1b) ngrok 에이전트 자체가 죽으면 같은 주소가 404 + ERR_NGROK_3200(endpoint offline)을 준다. 2026-12-11 08:47 실측.
        #     이때는 브리지가 아니라 터널이 끊긴 것 — 30초~2분 뒤 자동으로 돌아오는 경우가 많다.
        if "err_ngrok_3200" in body_low:
            raise BridgeOffline("tunnel_down", "터널 에이전트 없음(ERR_NGROK_3200)")
        low = body.lstrip()[:40].lower()
        cur = None
        if low.startswith("{"):
            code = ""
            try:
                parsed = json.loads(body)
                err = parsed.get("error") or ""
                detail = str(parsed.get("detail") or "")[:120]
                code = str(parsed.get("code") or "")[:40]
                # 이미 결정된 승인(409) — 화면이 '누가 언제 결정했는지'를 바로 확정할 수 있게 넘긴다.
                if isinstance(parsed.get("current"), dict):
                    cur = parsed.get("current")
                # 셰프 API 는 error 대신 code/message 로 실패를 알린다.
                if not err and code:
                    err = code
                    detail = str(parsed.get("message") or "")[:120]
            except Exception:  # noqa: BLE001
                err, detail = "", ""
            if exc.code == 401:
                raise BridgeOffline("auth", "PC 브리지가 토큰을 거부했습니다.", code=code, current=cur)
            if exc.code == 403:
                raise BridgeOffline("forbidden_role" if err in ("forbidden_role", "human_required") else "auth",
                                    detail or "이 등급으로는 쓸 수 없는 경로입니다.", code=code, current=cur)
            if exc.code == 404:
                # /api/board/<id> 의 404 는 '그 안건이 없다'이고,
                # /api/callers·/api/whoami·/api/board(목록) 의 404 는 'PC 앱이 확장 이전 판'이다.
                if re.match(r"^/api/board/[^/?]+", str(path)) and not str(path).split("?")[0].endswith("/status"):
                    raise BridgeOffline("topic_not_found", detail or "그런 안건이 없습니다.")
                raise BridgeOffline("http_404", detail or "그런 주소가 없습니다.", code=code)
            if exc.code >= 500:
                raise BridgeOffline("server_error", (err + " " + detail).strip()[:120] or ("브리지 내부 오류(%d)" % exc.code), code=code)
            raise BridgeOffline("http_%d" % exc.code, (err + " " + detail).strip()[:120] or body[:120], code=code, current=cur)
        # 응답이 왔는데 JSON 이 아니다 — ngrok 무료 터널 안내/경고 HTML 등
        if exc.code in (429, 511):
            raise BridgeOffline("tunnel_down", "터널이 요청을 막았습니다(%d)" % exc.code)
        raise BridgeOffline("tunnel_suspect", "터널 응답 %d — JSON 이 아닌 HTML" % exc.code)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        # 연결 실패·DNS·타임아웃·빈 응답 → 터널/네트워크 단절
        why = str(getattr(exc, "reason", "") or exc)[:120]
        raise BridgeOffline("tunnel_down", why)
    except Exception as exc:  # noqa: BLE001
        raise BridgeOffline("tunnel_down", str(exc)[:120])
    try:
        data = json.loads(raw.decode("utf-8", "replace"))
    except Exception:
        raise BridgeOffline("tunnel_suspect", "JSON이 아닌 응답(ngrok 경고 페이지일 수 있음)")
    if not isinstance(data, dict):
        raise BridgeOffline("tunnel_suspect", "응답 형식 오류")
    return data


def _pc_health():
    cached = _cache_get("pc_health", max_age=60)
    if isinstance(cached, dict) and cached.get("clis"):
        return cached
    data = _pc_http("/health", timeout=3.0)
    _cache_set("pc_health", data)
    return data


def _clip(text, limit):
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(t) <= limit:
        return t
    return t[: max(1, limit - 1)].rstrip(" ,·-—") + "…"


def _first_line(text, limit):
    for line in str(text or "").splitlines():
        line = line.strip().lstrip("#-*•·> \t").strip()
        if line:
            return _clip(line, limit)
    return ""


# ── P3-S12 말풍선 정제 ─────────────────────────────────────────────────────
# raw 로그·백틱·마크다운을 자연어 1~2문장(≤100자)으로. office-bubble.js · scripts/office_talk.py 와
# 같은 규칙이며 _work/reports/2026-12-18/p3/s12/bubble_cases.json 한 벌로 함께 검사한다.
BUBBLE_MAX = 100
BUBBLE_NEUTRAL = "작업 결과를 정리했어요"
_BUBBLE_HINTS = (
    (re.compile(r"traceback|exception|error|실패|오류", re.I), "오류 내용을 확인하고 있어요"),
    (re.compile(r"port|포트|listen", re.I), "포트 상태를 확인했어요"),
    (re.compile(r"passed|failed|pytest|unittest|테스트", re.I), "테스트 결과를 정리했어요"),
    (re.compile(r"git |commit|diff|branch", re.I), "변경 내역을 확인했어요"),
    (re.compile(r"[\\/][\w.-]+[\\/]|\.(py|js|json|md|css|html|ps1)\b", re.I | re.A),
     "파일 목록을 확인했어요"),
)
_BUBBLE_MACHINE = re.compile(
    r"={3,}|-{3,}|_{3,}|\bpid\s*=|^\s*[\[{]|^\s*[\w.-]+\s*[=:]\s*\S+\s*$"
    r"|^\s*(\d{4}-\d\d-\d\d|\d\d:\d\d:\d\d|\[\w+\]|INFO\b|DEBUG\b|WARN|Traceback|File \x22|\w+(?:Error|Exception):|PS [A-Z]:|\$ |> )",
    re.A)
_BUBBLE_PATH = re.compile(
    r"^(?:[A-Za-z]:[\\/]|\.{0,2}[\\/]|~[\\/])\S*$|^[\w.-]+(?:[\\/][\w.-]+)+$"
    r"|^[\w-]+\.(?:py|js|json|md|css|html|ps1|txt|log|png)$", re.A)
_BUBBLE_LETTER = re.compile(r"[A-Za-z\u00c0-\u024f\u3040-\u30ff\u3400-\u9fff\uac00-\ud7a3]")
_BUBBLE_CODE_TOKEN = re.compile(r"={2,}|\bpid\b|[=\\/{}\[\]<>|$]|\d{3,}", re.A)


def _bubble_natural(line: str) -> bool:
    if not line or _BUBBLE_MACHINE.search(line):
        return False
    words = line.split()
    paths = sum(1 for w in words if _BUBBLE_PATH.match(w.rstrip(",;:")))
    if paths * 2 >= len(words):
        return False
    body = re.sub(r"\s", "", line)
    letters = sum(1 for ch in body if _BUBBLE_LETTER.match(ch))
    # 이모지·전각 문장부호는 자연어 쪽으로 센다(JS 판과 같게 UTF-16 길이 기준).
    wide = sum(len(ch.encode("utf-16-le")) // 2 for ch in body
               if ord(ch) > 0x2000 and not _BUBBLE_LETTER.match(ch))
    size = len(body.encode("utf-16-le")) // 2
    good = letters + wide
    return good > 0 and good * 2 >= size and (letters >= 2 or good == size)


def _bubble_tidy(line: str) -> str:
    # 인라인 코드: 기계 토큰이면 통째로 버리고, 낱말이면 알맹이만 남긴다.
    line = re.sub(r"`([^`]*)`",
                  lambda m: " " if _BUBBLE_CODE_TOKEN.search(m.group(1)) else m.group(1), line)
    line = line.replace("`", " ")
    if re.match(r"^\s*\|?\s*:?-{2,}", line):
        return ""
    line = re.sub(r"\*+|~~|__", "", line.replace("|", " "))
    line = re.sub(r"^\s*(?:#{1,6}|>+|[-+•·]|\d+[.)])\s+", "", line)
    return re.sub(r"\s+", " ", line).strip()


def _bubble_summary(text, limit: int = BUBBLE_MAX) -> str:
    raw = "" if text is None else str(text)
    if not raw.strip():
        return ""
    limit = min(BUBBLE_MAX, max(20, int(limit or BUBBLE_MAX)))
    lines = [t for t in map(_bubble_tidy, re.sub(r"```[\s\S]*?(?:```|$)", "\n", raw).splitlines())
             if _bubble_natural(t)]
    if not lines:
        return next((hint for pattern, hint in _BUBBLE_HINTS if pattern.search(raw)),
                    BUBBLE_NEUTRAL)
    # 문장 끝(.!?。 뒤 공백)에서만 끊는다 — 소수점·파일명 안의 마침표는 끊지 않는다.
    parts = re.split(r"([.!?。]+)\s+", " ".join(lines[:2]))
    first = parts[0] + (parts[1] if len(parts) > 1 else "")
    second = parts[2] + (parts[3] if len(parts) > 3 else "") if len(parts) > 2 else ""
    out = first + " " + second if second and len(first + " " + second) <= limit else first
    if len(out) > limit:
        out = re.sub(r"[\s,·—-]+$", "", out[:limit - 1]) + "…"
    return out


PC_LOCKED = "🔒 민감 키워드 — PC 화면에서 확인"


def _pc_agents(live, health):
    studio = (live.get("studio") or {}).get("agents") or {}
    src = live.get("agents") or {}
    clis = (health or {}).get("clis") or {}
    rows = []
    for key in PC_AGENT_ORDER:
        a = src.get(key) or {}
        s = studio.get(key) or {}
        state = str(s.get("state") or a.get("state") or "idle")
        raw_bubble = str(a.get("bubble") or "")
        # 민감 키워드는 정제 전 원문으로 본다(정제가 낱말을 지워 가드를 통과시키면 안 된다).
        bubble = PC_LOCKED if (raw_bubble and not _safe(raw_bubble)) else _bubble_summary(raw_bubble)
        reason = _clip(s.get("reason"), 90)
        job_id = re.sub(r"[^0-9A-Za-z_-]", "", str(a.get("job_id") or ""))[:64]
        if reason and not _safe(reason):
            reason = ""
        rows.append({
            "key": key,
            "name": PC_AGENT_NAMES.get(key, key),
            "model": str((clis.get(key) or {}).get("model") or ""),
            "state": state,
            "status": str(a.get("status") or state),
            "seconds": a.get("seconds"),
            "chars": int(a.get("chars") or 0),
            "bubble": bubble,
            "reason": reason,
            # office.talk.v1 id — 말풍선·톡방 live 채널이 같은 id 로 그린다.
            "job_id": job_id,
            "talk_id": ("exec:" + job_id) if job_id else "",
        })
    return rows


def _pc_summaries(jobs):
    """끝난 작업 3~4건의 답변 첫 줄을 모아 둔다(캐시 30초, 예산 2.4초)."""
    cache = _cache_get("pc_sum")
    items = dict((cache or {}).get("items") or {}) if isinstance(cache, dict) else {}
    stamp = float((cache or {}).get("at") or 0) if isinstance(cache, dict) else 0.0
    now = time.time()
    deadline = now + 2.4
    changed = False
    for row in list(jobs)[:4]:
        row = row or {}
        jid = str(row.get("job_id") or "")
        if not jid:
            continue
        if str(row.get("status") or "") in ("queued", "running"):
            continue
        if jid in items and (now - stamp) < 30:
            continue
        if time.time() > deadline:
            break
        try:
            detail = _pc_http("/jobs/" + jid, timeout=2.2)
        except BridgeOffline:
            break
        lines = []
        for key, text in (detail.get("answers") or {}).items():
            if key not in PC_AGENT_NAMES:
                continue
            line = _first_line(text, 110)
            if not line:
                continue
            lines.append(PC_AGENT_NAMES[key] + " · " + (line if _safe(line) else "🔒"))
        items[jid] = " / ".join(lines)[:260]
        changed = True
    if len(items) > 40:
        items = dict(list(items.items())[-40:])
    if changed:
        _cache_set("pc_sum", {"at": time.time(), "items": items})
    return items


def _pc_job_brief(job, summaries=None):
    j = job if isinstance(job, dict) else {}
    sums = summaries or {}
    jid = str(j.get("job_id") or "")
    topic = _clip(j.get("topic"), 120)
    if topic and not _safe(topic):
        topic = "🔒 민감 키워드 — PC 화면에서 확인"
    answers = {}
    for key, text in (j.get("answers") or {}).items():
        if key not in PC_AGENT_NAMES:
            continue
        body = str(text or "")
        line = _first_line(body, 160)
        answers[key] = {
            "name": PC_AGENT_NAMES[key],
            "chars": len(body),
            "first": line if (line and _safe(line)) else (PC_LOCKED if line else ""),
        }
    agents = j.get("agents") or {}
    ok_count = sum(1 for v in agents.values() if isinstance(v, dict) and v.get("status") == "ok")
    return {
        "id": jid,
        "topic": topic,
        "kind": str(j.get("kind_label") or j.get("kind") or ""),
        "status": str(j.get("status") or ""),
        "outcome": str(j.get("outcome") or ""),
        "created_at": _iso(j.get("created_at")),
        "finished_at": _iso(j.get("finished_at")),
        "elapsed": j.get("elapsed"),
        "timeout": j.get("timeout"),
        "canceled": bool(j.get("canceled")),
        "ok_count": ok_count,
        "agent_count": len(agents),
        "minutes": str((j.get("minutes") or {}).get("status") or ""),
        "answers": answers,
        "summary": str(sums.get(jid) or ""),
    }


# 계약 §3·§4 — 서버가 주는 bridge·tunnel 블록과 "마지막 정상 접점"을 화면이 쓸 모양으로 추린다.
def _pc_signal(live, health=None):
    live = live if isinstance(live, dict) else {}
    br = live.get("bridge") if isinstance(live.get("bridge"), dict) else {}
    tn = live.get("tunnel") if isinstance(live.get("tunnel"), dict) else {}
    sc = tn.get("selfcheck") if isinstance(tn.get("selfcheck"), dict) else {}
    agent = tn.get("agent") if isinstance(tn.get("agent"), dict) else {}
    cached = _cache_get("pc_last_ok")
    cached = cached if isinstance(cached, dict) else {}
    last_ok = str(tn.get("last_remote_ok_at") or "") or str(cached.get("at") or "")
    try:
        gap = float(tn.get("remote_gap_seconds"))
    except (TypeError, ValueError):
        gap = None
    return {
        "bridge_state": str(br.get("state") or ""),
        "bridge_started_at": _iso(br.get("started_at")),
        "last_local_ok_at": _iso(br.get("last_local_ok_at")),
        "tunnel": {
            "state": str(tn.get("state") or ""),
            "url": str(tn.get("url") or ""),
            "checked_at": _iso(tn.get("checked_at")),
            "reason": _clip(tn.get("reason"), 90),
            "agent_reachable": bool(agent.get("agent_reachable")),
            "selfcheck_ok": bool(sc.get("ok")),
            "selfcheck_ms": sc.get("ms"),
            "last_remote_ok_at": last_ok,
            "remote_gap_seconds": gap,
            "transitions": tn.get("transitions"),
        },
        "last_ok_at": last_ok,
    }


PC_CAUSE_HINTS = {
    "bridge_down": "PC는 켜져 있지만 협업 사무실(8765)이 닫혀 있어요 — PC에서 실행하기_start_office.bat 을 켜면 붙습니다.",
    "tunnel_down": "폰과 PC 사이 터널이 끊겼어요 — 잠시 뒤 스스로 다시 시도합니다.",
    "tunnel_suspect": "터널이 잠깐 불안정한 응답을 줬어요 — 잠시 뒤 다시 시도합니다.",
    "auth": "브리지는 살아 있는데 토큰이 거부됐어요 — PC 사무실을 다시 켜면 맞춰집니다.",
    "server_error": "브리지 내부 오류예요 — PC 콘솔 로그를 봐야 합니다.",
    "not_configured": "PC 브리지 설정이 아직 없어요.",
    "offline": "PC가 꺼졌거나 터널이 닫혔어요.",
}


def _pc_live_offline(err):
    """브리지에 닿지 못했을 때 — 계약 §2 표대로 사유를 가른다.

    /api/live 가 실패해도 /health 는 토큰 없이 부를 수 있다(계약 §4-1).
    터널 쪽 실패로 보이면 /health 를 한 번 직접 두드려
    "터널 끊김"과 "브리지 다운"을 확정하고, 마지막 정상 접점을 함께 준다.
    """
    reason = getattr(err, "reason", "offline") or "offline"
    detail = getattr(err, "detail", "") or ""
    health = None
    if reason in ("tunnel_down", "tunnel_suspect", "offline"):
        try:
            health = _pc_http("/health", timeout=2.5)
        except BridgeOffline as exc:
            if exc.reason in ("bridge_down", "tunnel_down", "tunnel_suspect"):
                reason = exc.reason
                detail = exc.detail or detail
        except Exception:  # noqa: BLE001
            health = None
    cached = _cache_get("pc_last_ok")
    cached = cached if isinstance(cached, dict) else {}
    tunnel_last_ok = ""
    tunnel_state = str(cached.get("tunnel_state") or "")
    bridge_version = str(cached.get("version") or "")
    if isinstance(health, dict):
        tn = health.get("tunnel") if isinstance(health.get("tunnel"), dict) else {}
        tunnel_last_ok = str(tn.get("last_remote_ok_at") or "")
        tunnel_state = str(tn.get("state") or tunnel_state)
        bridge_version = str(health.get("version") or bridge_version)
    last_ok = tunnel_last_ok or str(cached.get("last_remote_ok_at") or "") or str(cached.get("at") or "")
    return jsonify(ok=False, online=False,
                   reason=reason, cause=reason,
                   detail=detail[:160],
                   hint=PC_CAUSE_HINTS.get(reason, PC_CAUSE_HINTS["offline"]),
                   at=_now_iso(),
                   last_ok_at=last_ok,
                   bridge={"version": bridge_version, "reachable": bool(health)},
                   tunnel={"state": tunnel_state, "last_remote_ok_at": tunnel_last_ok},
                   last=_cache_get("pc_last"))


def _orca_coordination(value):
    """Reject incomplete snapshots as a whole. Never forward arbitrary DB fields."""
    if not isinstance(value, dict) or not isinstance(value.get("leases"), list):
        return None
    commander, watcher, status = (value.get(k) for k in ("commander", "watcher", "status"))
    if status == "unassigned":
        if commander is not None or watcher is not None or value["leases"]:
            return None
    elif status not in ("active", "absent") or (commander, watcher) not in (
            ("말랑이", "뭉치"), ("뭉치", "말랑이")):
        return None
    leases = []
    for row in value["leases"]:
        if (not isinstance(row, dict) or row.get("engine") not in ("office", "orca")
                or row.get("state") not in ("active", "unknown", "released")):
            return None
        for key, prefix in (("task_id", "task"), ("execution_id", "(?:run|job)")):
            ident = row.get(key)
            if not isinstance(ident, str) or not re.fullmatch(
                    rf"(?:{prefix}_[A-Za-z0-9_-]{{1,96}}|[\da-fA-F]{{8}}(?:-[\da-fA-F]{{4}}){{3}}-[\da-fA-F]{{12}})", ident):
                return None
        leases.append({k: row[k] for k in ("task_id", "execution_id", "engine", "state")})
    return dict(commander=commander, watcher=watcher, status=status, leases=leases)


@app.get("/api/orca")
def api_orca():
    """Read-only snapshot through the authenticated PC bridge."""
    def respond(body, status=200):
        response = jsonify(body)
        response.headers["Cache-Control"] = "no-store"
        return response, status

    if request.query_string:
        return respond({"ok": False, "reason": "bad_request"}, 400)
    try:
        data = _pc_http("/api/orca", 15.0, allow=lambda path: path == "/api/orca")
    except BridgeOffline as exc:
        reason = exc.reason
        if reason not in ("auth", "not_configured", "bridge_down", "tunnel_down",
                          "tunnel_suspect", "http_404", "server_error"):
            reason = "unknown"
        return respond({"ok": False, "reason": reason})
    except Exception:
        return respond({"ok": False, "reason": "unknown"})

    def safe_rows(key, fields):
        rows = data.get(key)
        if not isinstance(rows, list):
            return []
        result = []
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get("id"), str):
                continue
            item = {field: row[field][:256] for field in fields if isinstance(row.get(field), str)}
            if key == "agents":
                installed = row.get("installed")
                item["installed"] = installed if isinstance(installed, bool) else None
                sessions = row.get("sessions")
                item["sessions"] = ([value[:64] for value in sessions if isinstance(value, str)]
                                    if isinstance(sessions, list) else None)
            if key == "runs":
                legacy = row.get("legacy")
                item["legacy"] = legacy if isinstance(legacy, bool) else None
            result.append(item)
        return result

    stamp = data.get("synced_at")
    if isinstance(stamp, str):
        try:
            datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        except ValueError:
            stamp = None
    else:
        stamp = None
    executions = None
    if isinstance(data.get("executions"), list):
        executions = []
        _, bridge_secret = _pc_cfg()
        for row in data["executions"]:
            if not isinstance(row, dict) or not isinstance(row.get("task_id"), str):
                continue
            entry = {}
            for field in ("task_id", "run_id", "orca_task_id", "dispatch_id", "agent", "state", "request_id",
                          "worker_status", "task_status", "dispatch_status", "terminal_state", "result"):
                value = row.get(field)
                if isinstance(value, str):
                    clean = _redact(value, bridge_secret)
                    entry[field] = clean[:2000] if _safe(clean) else ""
            if isinstance(row.get("residual_possible"), bool):
                entry["residual_possible"] = row["residual_possible"]
            executions.append(entry)
    result = {"ok": data.get("ok") is True, "synced_at": stamp,
              "executions": executions, "dispatch": {"enabled": False, "reason": "human_required"},
              "coordination": _orca_coordination(data.get("coordination")),
              "agents": safe_rows("agents", ("id", "name")),
              "runs": safe_rows("runs", ("id", "status")),
              "tasks": safe_rows("tasks", ("id", "status", "run_id"))}
    if data.get("error") in ("orca_unavailable", "orca_partial"):
        result["error"] = data["error"]
    return respond(result)


@app.post("/api/orca/dispatch")
@app.post("/api/orca/stop")
def api_orca_write():
    # A configured bridge credential authenticates the service, never the viewer.
    return _chef_decide("orca")


@app.get("/api/approvals")
def api_approvals():
    """Read-only approval projection. The bridge token is not a human identity."""
    def respond(body, status=200):
        response = jsonify(body)
        response.headers["Cache-Control"] = "no-store"
        return response, status

    if request.query_string:
        return respond({"ok": False, "reason": "bad_request"}, 400)
    try:
        data = _pc_http("/api/approvals", 15.0, allow=lambda path: path == "/api/approvals")
        if (not isinstance(data, dict) or data.get("ok") is not True
                or not isinstance(data.get("items"), list) or not isinstance(data.get("events"), list)):
            return respond({"ok": False, "reason": "invalid_snapshot"})
        stamp = data.get("synced_at")
        if not isinstance(stamp, str) or not datetime.fromisoformat(stamp.replace("Z", "+00:00")).tzinfo:
            return respond({"ok": False, "reason": "invalid_snapshot"})

        _, token = _pc_cfg()

        def safe(value):
            if isinstance(value, list):
                return [safe(v) for v in value[:100] if isinstance(v, str)]
            if not isinstance(value, str):
                return ""
            value = _redact(value, token)
            return value[:2000] if _safe(value) else "민감한 내용 숨김"

        def project(rows, fields):
            results = []
            for row in rows:
                if not isinstance(row, dict) or not isinstance(row.get("id"), str) or not row["id"]:
                    raise ValueError("invalid row")
                results.append({key: safe(row[key]) for key in fields if key in row})
            return results

        items = project(data["items"], ("id", "mode", "caller", "summary", "scope", "target",
                                        "status", "created_at", "expires_at", "decided_at",
                                        "dispatch_id", "task_id", "run_id", "bridge_id", "execution_status"))
        events = project(data["events"], ("id", "request_id", "kind", "created_at", "status"))
        return respond(dict(ok=True, items=items, events=events, synced_at=stamp, can_decide=data.get("can_decide") is True))
    except BridgeOffline as exc:
        reason = exc.reason if exc.reason in ("auth", "not_configured", "bridge_down",
                    "tunnel_down", "tunnel_suspect", "http_404", "server_error") else "unknown"
        return respond({"ok": False, "reason": reason})
    except Exception:
        return respond({"ok": False, "reason": "invalid_snapshot"})


@app.post("/api/approvals/<request_id>/decide")
def api_approval_decide(request_id):
    """Relay a human-entered owner key for this single approval decision."""
    def response(body, status):
        out = jsonify(body)
        out.headers["Cache-Control"] = "no-store"
        return out, status

    key = request.headers.get("X-Office-Approval-Key", "")
    payload = request.get_json(silent=True)
    if (request.query_string or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", request_id)
            or not isinstance(payload, dict) or set(payload) != {"channel", "decision", "idempotency_key"}
            or payload.get("channel") != "phone" or payload.get("decision") not in ("approve", "deny")
            or not isinstance(payload.get("idempotency_key"), str)
            or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", payload["idempotency_key"])):
        return response({"ok": False, "code": "bad_request"}, 400)
    if not key or len(key) > 512 or any(ord(c) < 33 or ord(c) > 126 for c in key):
        return response({"ok": False, "code": "human_required"}, 403)
    url, token = _pc_cfg()
    if not url or not token:
        return response({"ok": False, "code": "not_configured"}, 503)

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return None

    req = urllib.request.Request(
        url + "/api/approvals/" + request_id + "/decide",
        data=json.dumps(payload).encode("utf-8"), method="POST",
        headers={"Authorization": "Bearer " + token,
                 "X-Office-Client": "mungchi-office",
                 "X-Office-Approval-Key": key,
                 "Content-Type": "application/json",
                 "ngrok-skip-browser-warning": "true"},
    )
    try:
        with urllib.request.build_opener(NoRedirect()).open(req, timeout=15) as res:
            data = json.loads(res.read(500_000))
            return response({"ok": isinstance(data, dict) and data.get("ok") is True}, res.status)
    except urllib.error.HTTPError as exc:
        if exc.code == 410:
            try:
                data = json.loads(exc.read(4000))
                if isinstance(data, dict) and "approval_expired" in (data.get("code"), data.get("error")):
                    return response({"ok": False, "code": "approval_expired"}, 410)
            except Exception:
                pass
        return response({"ok": False, "code": "decision_failed"}, exc.code if 400 <= exc.code < 600 else 502)
    except Exception:
        return response({"ok": False, "code": "decision_unconfirmed"}, 502)


@app.get("/api/pc/live")
def api_pc_live():
    """PC 브리지의 실시간 현황을 압축해 넘긴다. 꺼져 있으면 online:false 로 조용히 알린다."""
    url, token = _pc_cfg()
    if not url or not token:
        return jsonify(ok=False, online=False, reason="not_configured",
                       hint="PC 브리지 설정이 아직 없어요.")
    live = None
    health = None
    err = None
    with ThreadPoolExecutor(max_workers=2) as pool:
        f_live = pool.submit(_pc_http, "/api/live", 4.0)
        f_health = pool.submit(_pc_health)
        try:
            live = f_live.result(timeout=6.0)
        except BridgeOffline as exc:
            err = exc
        except Exception as exc:  # noqa: BLE001
            err = BridgeOffline("offline", str(exc)[:100])
        try:
            health = f_health.result(timeout=4.0)
        except Exception:  # noqa: BLE001
            health = None
    if not isinstance(live, dict):
        return _pc_live_offline(err)

    jobs = live.get("jobs") or []
    sums = _pc_summaries(jobs)
    recent = []
    for row in jobs[:8]:
        row = row or {}
        jid = str(row.get("job_id") or "")
        topic = _clip(row.get("topic"), 110)
        if topic and not _safe(topic):
            topic = "🔒 민감 키워드 — PC 화면에서 확인"
        recent.append({
            "id": jid,
            "topic": topic,
            "kind": str(row.get("kind_label") or row.get("kind") or ""),
            "status": str(row.get("status") or ""),
            "outcome": str(row.get("outcome") or ""),
            "elapsed": row.get("elapsed"),
            "created_at": _iso(row.get("created_at")),
            "ok_count": int(row.get("ok_count") or 0),
            "agent_count": int(row.get("agent_count") or 0),
            "canceled": bool(row.get("canceled")),
            "summary": str(sums.get(jid) or ""),
        })

    timeline = []
    for item in (live.get("timeline") or [])[-16:]:
        item = item or {}
        text = _clip(item.get("text"), 120)
        if not text or not _safe(text):
            continue
        timeline.append({
            "clock": str(item.get("clock") or ""),
            "kind": str(item.get("kind") or ""),
            "agent": PC_AGENT_NAMES.get(str(item.get("agent") or ""), str(item.get("agent") or "")),
            "text": text,
        })

    studio = live.get("studio") or {}
    counts = {k: int((studio.get("counts") or {}).get(k) or 0)
              for k in ("idle", "running", "done", "blocked")}
    server = live.get("server") or {}
    out = {
        "ok": True,
        "online": True,
        "at": _now_iso(),
        "clock": str(live.get("clock") or ""),
        "bridge": {
            "version": str((health or {}).get("version") or ""),
            "uptime": server.get("uptime"),
            "active": server.get("active"),
            "total": server.get("total"),
        },
        "project": live.get("project"),
        "job": _pc_job_brief(live.get("job"), sums),
        "agents": _pc_agents(live, health),
        "counts": counts,
        "jobs": recent,
        "timeline": timeline,
        "inbox": int((live.get("inbox") or {}).get("pending") or 0),
        "cause": "",
        **_pc_signal(live, health),
    }
    _cache_set("pc_last", out)
    # "마지막으로 언제까지 정상이었는지" — 새 프로세스에서도 남도록 DB 캐시에 적는다.
    _cache_set("pc_last_ok", {
        "at": out["at"],
        "version": (out.get("bridge") or {}).get("version") or "",
        "tunnel_state": (out.get("tunnel") or {}).get("state") or "",
        "last_remote_ok_at": (out.get("tunnel") or {}).get("last_remote_ok_at") or "",
    })
    return jsonify(out)


@app.get("/api/pc/job")
def api_pc_job():
    """작업 하나의 답변 전문(잘라서) — 목록에서 눌렀을 때만 부른다."""
    jid = re.sub(r"[^0-9A-Za-z_\-]", "", str(request.args.get("id") or ""))[:48]
    if not jid:
        return jsonify(ok=False, reason="bad_id"), 400
    try:
        job = _pc_http("/jobs/" + jid, timeout=5.5)
    except BridgeOffline as exc:
        # 브리지가 답은 했지만(없는 작업 등) 실패한 것과, 아예 안 닿는 것을 구분한다
        alive = (not _pc_unreachable(exc.reason)) and exc.reason != "auth"
        return jsonify(ok=False, online=alive, reason=exc.reason, detail=exc.detail)
    answers = []
    for key, text in (job.get("answers") or {}).items():
        if key not in PC_AGENT_NAMES:
            continue
        body = str(text or "")
        answers.append({
            "key": key,
            "name": PC_AGENT_NAMES[key],
            "chars": len(body),
            "text": (body if _safe(body)
                     else "🔒 민감 키워드가 들어 있어 여기서는 표시하지 않아요.")[:4000],
        })
    minutes = job.get("minutes") or {}
    md = str(minutes.get("markdown") or "")
    topic = _clip(job.get("topic"), 130)
    return jsonify(
        ok=True,
        online=True,
        id=jid,
        topic=(topic if _safe(topic) else "🔒"),
        kind=str(job.get("kind_label") or job.get("kind") or ""),
        status=str(job.get("status") or ""),
        outcome=str(job.get("outcome") or ""),
        stall_after_s=job.get("stall_after_s"),
        errors={k: str(v)[:200] for k, v in (job.get("errors") or {}).items()
                if k in PC_AGENT_NAMES and _safe(str(v))},
        elapsed=job.get("elapsed"),
        created_at=_iso(job.get("created_at")),
        finished_at=_iso(job.get("finished_at")),
        answers=answers,
        minutes={
            "status": str(minutes.get("status") or ""),
            "path": str(minutes.get("path") or ""),
            "markdown": (md if _safe(md) else "")[:3000],
        },
    )


@app.get("/api/pc/ext")
def api_pc_ext():
    """외부 AI 참여 현황 — 내 등급·호출자 명부·공유 안건 보드(열린 안건)·확인함을 한 번에 읽는다.

    말랑이 노하우 #4 — /api/board(목록) 와 /api/board/inbox 를 **둘 다** 읽어 병합·중복 제거한다.
    실제로 초대받은 안건이 inbox 목록에 안 뜬 적(inbox 함정)이 있어, invited 에
    mungchi·muse 가 들어 있는 열린 안건은 모두 확인함(inbox)으로 취급한다.

    PC 브리지가 확장 경로(PR #77/#78) 이전 판이면 /api/callers 가 404 로 돌아온다.
    그때는 실패로 뭉개지 않고 ext:false + reason:"pc_outdated" 로 알린다 — 화면이 할 일을 말한다.
    """
    whoami = callers = board = inbox = None
    health = None
    err = None
    with ThreadPoolExecutor(max_workers=5) as pool:
        f_who = pool.submit(_pc_http, "/api/whoami", 5.0)
        f_cal = pool.submit(_pc_http, "/api/callers", 5.0)
        f_brd = pool.submit(_pc_http, "/api/board?status=all", 5.0)
        f_inb = pool.submit(_pc_http, "/api/board/inbox", 5.0)
        f_hea = pool.submit(_pc_health)
        try:
            whoami = f_who.result(timeout=7.0)
        except BridgeOffline as exc:
            err = exc
        except Exception as exc:  # noqa: BLE001
            err = BridgeOffline("offline", str(exc)[:100])
        try:
            callers = f_cal.result(timeout=7.0)
        except BridgeOffline as exc:
            if err is None or err.reason == "http_404" or _pc_unreachable(err.reason):
                err = exc
        except Exception:  # noqa: BLE001
            pass
        try:
            board = f_brd.result(timeout=7.0)
        except Exception:  # noqa: BLE001
            pass
        try:
            inbox = f_inb.result(timeout=7.0)
        except Exception:  # noqa: BLE001
            # inbox 경로가 없는 예전 판이어도 목록+invited 규칙으로 확인함을 채우므로 실패로 보지 않는다.
            inbox = None
        try:
            health = f_hea.result(timeout=4.0)
        except Exception:  # noqa: BLE001
            health = None

    if not isinstance(callers, dict):
        reason = err.reason if err else "offline"
        return jsonify(ok=False, online=(not _pc_unreachable(reason)),
                       ext=(reason != "http_404"), reason=reason,
                       detail=(err.detail if err else ""), at=_now_iso(),
                       bridge={"version": str((health or {}).get("version") or "")})

    rows = []
    for row in (callers.get("callers") or []):
        row = row or {}
        role = str(row.get("role") or "")
        name = _clip(row.get("name"), 24)
        rows.append({
            "id": str(row.get("id") or ""),
            "name": name,
            "icon": _clip(row.get("icon"), 8),
            "role": role,
            "role_label": str(row.get("role_label") or ROLE_LABELS.get(role, role)),
            "enabled": bool(row.get("enabled", True)),
            "online": bool(row.get("online")),
            "calls": int(row.get("calls") or 0),
            "last_action": _clip(row.get("last_action"), 60),
            "last_seen_ago": row.get("last_seen_ago"),
        })

    my = (whoami or {}).get("caller") or {}
    who = {
        "id": str(my.get("id") or ""),
        "name": str(my.get("name") or ""),
        "icon": str(my.get("icon") or ""),
        "role": str(my.get("role") or ""),
        "role_label": str((whoami or {}).get("role_label") or ""),
    }

    topics = _merge_topics(board, inbox)
    read = _read_state()
    top_seq = 0
    for t in topics:
        top_seq = max(top_seq, t["seq"])
    for t in topics:
        seen = max(int(read["seq"] or 0), int(read["topics"].get(t["id"]) or 0))
        t["new"] = bool(t["status"] == "open" and t["seq"] > seen)
    new_ids = [t["id"] for t in topics if t["new"]]

    return jsonify(ok=True, online=True, ext=True, at=_now_iso(),
                   bridge={"version": str((health or {}).get("version") or "")},
                   whoami=who, callers=rows,
                   roles=[{"key": k, "label": v} for k, v in ROLE_LABELS.items()],
                   board={"seq": int((board or {}).get("seq") or top_seq), "count": len(topics),
                          "inbox_count": len([t for t in topics if t["inbox"]]),
                          "topics": topics[:60]},
                   read={"seq": int(read["seq"] or 0), "at": read["at"]},
                   new_count=len(new_ids), new_ids=new_ids[:60])


def _topic_row(row):
    """브리지가 준 안건 한 건을 화면이 쓰는 모양으로 바꾼다(확인함·프로젝트 포함)."""
    row = row or {}
    last = row.get("last_message") or {}
    title = _clip(row.get("title"), 120)
    preview = _clip((last.get("author") or {}).get("name", "") + " · " + str(last.get("text") or ""), 140)
    if not _safe(title):
        title = "\U0001f512 민감 키워드 — PC 화면에서 확인"
        preview = ""
    elif not _safe(preview):
        preview = "\U0001f512"
    invited = [str(x) for x in (row.get("invited") or []) if str(x)]
    status = str(row.get("status") or "open")
    participants = [str(x) for x in (row.get("participants") or []) if str(x)]
    return {
        "id": str(row.get("id") or ""),
        "title": title,
        "status": status,
        "project_id": str(row.get("project_id") or ""),
        "author": {
            "name": str((row.get("author") or {}).get("name") or ""),
            "icon": str((row.get("author") or {}).get("icon") or ""),
            "id": str((row.get("author") or {}).get("id") or ""),
        },
        "created_at": str(row.get("created_at") or ""),
        "updated_at": str(row.get("updated_at") or ""),
        "seq": int(row.get("seq") or 0),
        "message_count": int(row.get("message_count") or 0),
        "preview": preview,
        "last_at": str(last.get("created_at") or ""),
        "invited": invited,
        "participants": participants,
        "inbox": bool(status == "open" and (set(invited) & set(BOARD_INBOX_IDS))),
    }


def _merge_topics(board, inbox):
    """두 목록을 합치고 중복(같은 안건 id)을 제거한다. 더 새 정보가 이긴다."""
    merged = {}
    order = []
    for src, from_inbox in ((board, False), (inbox, True)):
        if not isinstance(src, dict):
            continue
        for row in (src.get("topics") or []):
            item = _topic_row(row)
            if not item["id"]:
                continue
            item["inbox"] = bool(item["inbox"] or from_inbox)
            cur = merged.get(item["id"])
            if cur is None:
                merged[item["id"]] = item
                order.append(item["id"])
                continue
            cur["inbox"] = bool(cur["inbox"] or item["inbox"])
            if (item["seq"], item["message_count"]) > (cur["seq"], cur["message_count"]):
                item["inbox"] = cur["inbox"]
                merged[item["id"]] = item
    topics = [merged[i] for i in order]
    topics.sort(key=lambda t: (t["status"] != "open", -int(t["seq"] or 0)))
    return topics


@app.post("/api/pc/board/read")
def api_pc_board_read():
    """확인함·안건을 봤다고 표시한다(읽은 seq 저장). 새 안건 배너가 여기서 꺼진다."""
    data = request.get_json(silent=True) or {}
    tid = re.sub(r"[^0-9A-Za-z_\-]", "", str(data.get("id") or ""))[:48]
    try:
        seq = max(0, int(data.get("seq") or 0))
    except (TypeError, ValueError):
        seq = 0
    if not tid and not seq:
        return jsonify(ok=False, reason="bad_request", message="안건 번호나 seq 가 필요해요."), 400
    state = _read_save(seq=seq if not tid else 0, topic_id=tid, topic_seq=seq)
    return jsonify(ok=True, seq=int(state["seq"] or 0),
                   topics=state["topics"], at=state["at"])


@app.get("/api/settings")
def api_settings_get():
    """서버에 저장된 화면 설정(테마·카메라·캐릭터 행동·음소거)."""
    return jsonify(ok=True, settings=_ui_all(), at=_now_iso())


@app.post("/api/settings")
def api_settings_post():
    """바뀐 설정만 저장한다. 다시 열거나 다른 기기에서 열어도 그대로 이어진다."""
    data = request.get_json(silent=True) or {}
    saved, err = _ui_patch(data)
    if err and not saved:
        return jsonify(ok=False, reason="bad_setting", message=err), 400
    return jsonify(ok=True, saved=saved, warning=err, settings=_ui_all(), at=_now_iso())


@app.post("/api/pc/council")
def api_pc_council():
    """안건 하나를 4대장 회의로 연다.

    말랑이 노하우 #5 — board_id 만 넘기면 회의가 기본 프로젝트에서 돌아 안건의 프로젝트
    목록에 안 뜨는 버그(PR #80)가 있었다. 그래서 안건의 project_id 를 **반드시** 같이 넘긴다.
    기본 프로젝트 안건(project_id 가 빈 값)은 project_id 를 생략한다.
    실행은 사용자가 화면에서 직접 눌렀을 때만 일어난다 — 자동으로 열지 않는다(노하우 #7).
    """
    data = request.get_json(silent=True) or {}
    tid = re.sub(r"[^0-9A-Za-z_\-]", "", str(data.get("id") or ""))[:48]
    if not tid:
        return jsonify(ok=False, reason="bad_id", message="안건 번호가 없어요."), 400
    try:
        detail = _pc_http("/api/board/" + tid, timeout=6.0)
    except BridgeOffline as exc:
        return _pc_reason(exc, "열")
    topic = detail.get("topic") or {}
    if str(topic.get("status") or "open") == "closed":
        return jsonify(ok=False, reason="topic_closed",
                       message="닫힌 안건이에요. 먼저 안건을 다시 열어 주세요."), 400
    project_id = str(topic.get("project_id") or "").strip()
    title = _clip(topic.get("title"), 200)
    payload = {
        "topic": (str(data.get("topic") or "").strip() or title)[:900],
        "board_id": tid,
        "agents": list(PC_AGENT_ORDER),
    }
    if project_id:
        payload["project_id"] = project_id
    try:
        out = _pc_http("/run", timeout=9.0, method="POST", payload=payload)
    except BridgeOffline as exc:
        return _pc_reason(exc, "열")
    job = out.get("job") or {}
    return jsonify(ok=True, board_id=tid, topic=payload["topic"],
                   project_id=project_id,
                   project_label=(project_id or "기본 프로젝트"),
                   project_sent=bool(project_id),
                   job_id=str(job.get("job_id") or out.get("job_id") or ""),
                   poll=str(out.get("poll") or ""),
                   agents=[PC_AGENT_NAMES.get(k, k) for k in PC_AGENT_ORDER])


def _pc_reason(exc, doing):
    """브리지 실패를 화면이 그대로 쓸 수 있는 문장으로 바꾼다."""
    reason = getattr(exc, "reason", "offline")
    detail = getattr(exc, "detail", "")
    texts = {
        "pc_outdated": "PC 사무실 앱이 외부 AI 확장 이전 판이에요 — PC를 최신 main(8202170)으로 업데이트하면 열립니다.",
        "http_404": "PC 사무실 앱이 외부 AI 확장 이전 판이에요 — PC 업데이트가 필요합니다.",
        "forbidden_role": "이 등급으로는 " + doing + " 수 없어요 (회의 참여 등급 이상 필요).",
        "auth": "PC 브리지가 토큰을 거부했어요 — PC 사무실을 다시 켜면 맞춰집니다.",
        "not_configured": "PC 브리지 설정이 아직 없어요.",
        "topic_closed": "닫힌 안건이에요. 먼저 다시 열어 주세요.",
        "topic_not_found": "그 안건이 PC에 없어요 (정리됐거나 새로 고침 필요).",
        "offline": "PC가 꺼져 있거나 터널이 닫혔어요.",
        "tunnel_down": "폰과 PC 사이 터널이 끊겼어요 — 잠시 뒤 스스로 다시 시도합니다.",
        "bridge_down": "PC는 켜져 있는데 협업 사무실(8765)이 닫혀 있어요 — PC에서 실행하기_start_office.bat 을 다시 켜면 됩니다.",
        "tunnel_suspect": "터널이 잠깐 불안정한 응답(HTML)을 줬어요 — 잠시 뒤 다시 시도합니다.",
        "server_error": "브리지 내부 오류(500)예요 — PC 콘솔 로그를 봐야 합니다.",
    }
    return jsonify(ok=False, reason=reason, detail=detail[:160],
                   message=texts.get(reason, _clip(detail, 140) or "PC 응답을 받지 못했어요."))


@app.get("/api/pc/board")
def api_pc_board_topic():
    """안건 하나의 글 목록. after=<seq> 를 주면 그 뒤 글만."""
    tid = re.sub(r"[^0-9A-Za-z_\-]", "", str(request.args.get("id") or ""))[:48]
    if not tid:
        return jsonify(ok=False, reason="bad_id", message="안건 번호가 없어요."), 400
    try:
        after = max(0, int(request.args.get("after") or 0))
    except ValueError:
        after = 0
    try:
        data = _pc_http("/api/board/" + tid + ("?after=%d" % after if after else ""), timeout=6.0)
    except BridgeOffline as exc:
        return _pc_reason(exc, "읽을")
    topic = data.get("topic") or {}
    msgs = []
    for m in (topic.get("messages") or []):
        m = m or {}
        text = str(m.get("text") or "")
        msgs.append({
            "id": str(m.get("id") or ""),
            "topic_id": tid,
            "clientMessageId": m.get("clientMessageId"),
            "reply_to": str(m.get("reply_to") or ""),
            "seq": int(m.get("seq") or 0),
            "kind": str(m.get("kind") or "message"),
            "text": (text if _safe(text) else "\U0001f512 민감 키워드가 들어 있어 여기서는 표시하지 않아요.")[:4000],
            "author": {
                "name": str((m.get("author") or {}).get("name") or ""),
                "icon": str((m.get("author") or {}).get("icon") or ""),
                "id": str((m.get("author") or {}).get("id") or ""),
            },
            "created_at": str(m.get("created_at") or ""),
        })
    title = _clip(topic.get("title"), 160)
    body = str(topic.get("body") or "")
    invited = [str(x) for x in (topic.get("invited") or []) if str(x)]
    status = str(topic.get("status") or "")
    project_id = str(topic.get("project_id") or "").strip()
    return jsonify(ok=True, online=True, id=str(topic.get("id") or tid),
                   title=(title if _safe(title) else "\U0001f512"),
                   body=(body if _safe(body) else "")[:2000],
                   status=status,
                   project_id=project_id,
                   project_label=(project_id or "기본 프로젝트"),
                   invited=invited,
                   inbox=bool(status == "open" and (set(invited) & set(BOARD_INBOX_IDS))),
                   author={"name": str((topic.get("author") or {}).get("name") or ""),
                           "icon": str((topic.get("author") or {}).get("icon") or "")},
                   seq=int(data.get("seq") or 0), messages=msgs)


@app.post("/api/pc/board")
def api_pc_board_create():
    """새 안건. PC의 공유 보드에 그대로 쌓인다(4대장·외부 AI가 함께 본다)."""
    data = request.get_json(silent=True) or {}
    title = re.sub(r"\s+", " ", str(data.get("title") or "")).strip()
    body = str(data.get("body") or "").strip()
    if not title:
        return jsonify(ok=False, reason="title_required", message="안건 제목을 넣어 주세요."), 400
    if len(title) > 200:
        return jsonify(ok=False, reason="title_too_long", message="제목은 200자 이하여야 해요."), 400
    try:
        out = _pc_http("/api/board", timeout=7.0, method="POST",
                       payload={"title": title, "body": body[:8000]})
    except BridgeOffline as exc:
        return _pc_reason(exc, "올릴")
    topic = out.get("topic") or {}
    return jsonify(ok=True, id=str(topic.get("id") or ""), title=_clip(topic.get("title"), 160))


@app.post("/api/pc/board/message")
def api_pc_board_message():
    """안건에 글 한 줄."""
    data = request.get_json(silent=True) or {}
    tid = re.sub(r"[^0-9A-Za-z_\-]", "", str(data.get("id") or ""))[:48]
    text = str(data.get("text") or "").strip()
    if not tid:
        return jsonify(ok=False, reason="bad_id", message="안건 번호가 없어요."), 400
    if not text:
        return jsonify(ok=False, reason="text_required", message="남길 글을 넣어 주세요."), 400
    if len(text) > 8000:
        return jsonify(ok=False, reason="text_too_long", message="글은 8,000자 이하여야 해요."), 400
    payload = {"text": text}
    for field in ("clientMessageId", "reply_to"):
        if data.get(field) is not None:
            payload[field] = data[field]
    try:
        out = _pc_http("/api/board/" + tid + "/messages", timeout=7.0, method="POST",
                       payload=payload)
    except BridgeOffline as exc:
        return _pc_reason(exc, "남길")
    msg = out.get("message") or {}
    if msg.get("clientMessageId"):
        return jsonify(ok=True, seq=int(msg.get("seq") or 0), id=msg.get("id"),
                       clientMessageId=msg["clientMessageId"])
    return jsonify(ok=True, seq=int(msg.get("seq") or 0))


@app.post("/api/pc/board/status")
def api_pc_board_status():
    """안건 열기·닫기."""
    data = request.get_json(silent=True) or {}
    tid = re.sub(r"[^0-9A-Za-z_\-]", "", str(data.get("id") or ""))[:48]
    status = str(data.get("status") or "").strip()
    if not tid or status not in ("open", "closed"):
        return jsonify(ok=False, reason="bad_request", message="안건 번호와 open/closed 가 필요해요."), 400
    try:
        out = _pc_http("/api/board/" + tid + "/status", timeout=7.0, method="POST",
                       payload={"status": status})
    except BridgeOffline as exc:
        return _pc_reason(exc, "바꿀")
    topic = out.get("topic") or {}
    return jsonify(ok=True, status=str(topic.get("status") or status))


# ---------------------------------------------------------------- 총괄셰프 (PC 셰프 엔진 중계)
# PC 8765 브리지의 /api/chef 만 골라 부른다. 토큰은 이 서버 안에만 있고 화면으로 나가지 않는다.
# 백엔드는 요청 하나에 10초·192KB 한도라 SSE·긴 응답은 쓸 수 없다 → 짧은 폴링과 잘라낸 응답.
CHEF_AGENTS = ("codex", "claude", "gemini", "grok")
CHEF_PHONE_AI = ("none", "mungchi", "molkang", "both")
CHEF_AGENT_NAMES = {"codex": "코덱스", "claude": "클로드", "gemini": "제미나이", "grok": "그록"}
CHEF_AGENT_SHORT = {"codex": "덱스", "claude": "로두", "gemini": "나이", "grok": "록"}
CHEF_DEFAULT_MODELS = {"codex": "gpt-6.3-astra", "claude": "claude-fable-5-2",
                       "gemini": "gemini-4-neon", "grok": "grok-4.7"}
CHEF_GET_PATHS = ("/api/chef/health", "/api/chef/jobs", "/api/chef/state", "/api/chef/events",
                  "/api/chef/talk", "/api/chef/talk/threads", "/api/chef/projects")
CHEF_TICKET_RE = re.compile(r"^/api/chef/quick-plan/[0-9A-Za-z_-]{4,64}$")
CHEF_POST_RE = re.compile(r"^/api/chef/(quick-plan|dispatch|talk|talk/read|media/upload|"
                          r"jobs/[0-9A-Za-z_-]+/(approve|reject))$")
CHEF_JOBS_MAX = 8
CHEF_EVENTS_MAX = 60
CHEF_MSGS_MAX = 40
CHEF_THREADS_MAX = 12
CHEF_MEDIA_MAX = 180_000          # 백엔드 응답 한도(192KB) 안쪽
CHEF_MEDIA_TYPES = ("image/png", "image/jpeg", "image/webp", "image/gif", "video/mp4", "video/webm")
CHEF_SLOW_HINT = ("전략 분석이 여기서 기다릴 수 있는 시간을 넘겼어요 — PC는 계속 분석 중일 수 있어요. "
                  "제안 없이 그 문장 그대로 바로 시키거나, 잠시 뒤 다시 시도할 수 있어요.")
CHEF_QUICK_TIMEOUT = 8.3      # 미니앱 백엔드는 10초에서 잘린다 — 그 앞에서 slow 로 돌려준다
CHEF_QUICK_WAIT_MAX = 150     # 비동기 티켓을 화면이 물어보는 총 시간(초)


def _quick_async_off():
    """PC 가 async 인자를 모를 때(400) 잠시 예전 방식만 쓴다 — 30분 뒤 다시 시도."""
    try:
        p = DATA_DIR / "quick_async_off"
        return p.exists() and (time.time() - p.stat().st_mtime) < 1800
    except Exception:  # noqa: BLE001
        return False


def _quick_async_mark():
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        (DATA_DIR / "quick_async_off").write_text(str(int(time.time())), encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass


CHEF_TASK_PHASES = ("work", "assemble", "review")


def _chef_plan_tasks(raw):
    """1단 전략 제안·출동의 tasks 배열을 정리한다(최대 8개, dict 항목만)."""
    if not isinstance(raw, list):
        return []
    out, seen = [], set()
    for i, t in enumerate(raw[:8], 1):
        if not isinstance(t, dict):
            continue
        team = str(t.get("team") or "").strip().lower()
        if team not in CHEF_AGENTS:
            continue
        raw_tid = t.get("task_id")
        cand = _redact(raw_tid, "") if isinstance(raw_tid, str) else ""
        if (cand and len(cand) <= 40 and re.fullmatch(r"[\w-]+", cand)
                and not PureWindowsPath(cand).is_reserved() and _safe(cand)):
            tid = cand
        else:
            tid = f"t{i}"
        if tid.casefold() in seen:
            continue
        seen.add(tid.casefold())
        title = _chef_text(t.get("title"), 120)
        phase = str(t.get("phase") or "").strip().lower()
        if phase not in CHEF_TASK_PHASES:
            phase = "work"
        scope = [_chef_text(x, 120) for x in (t.get("write_scope") or [])
                 if isinstance(x, str) and x.strip()][:8] if isinstance(t.get("write_scope"), list) else []
        outputs = [_chef_text(x, 120) for x in (t.get("outputs") or [])
                   if isinstance(x, str) and x.strip()][:8] if isinstance(t.get("outputs"), list) else []
        deps = [_chef_text(x, 40) for x in (t.get("depends_on") or [])
                if isinstance(x, str) and x.strip()][:8] if isinstance(t.get("depends_on"), list) else []
        criteria = [_chef_text(x, 200) for x in (t.get("done_criteria") or [])
                    if isinstance(x, str) and x.strip()][:6] if isinstance(t.get("done_criteria"), list) else []
        out.append({
            "task_id": tid,
            "title": title,
            "team": team,
            "phase": phase,
            "write_scope": [x for x in scope if x],
            "outputs": [x for x in outputs if x],
            "depends_on": [x for x in deps if x],
            "done_criteria": [x for x in criteria if x],
        })
    ids = {item["task_id"] for item in out}
    for item in out:
        item["depends_on"] = list(dict.fromkeys(
            d for d in item["depends_on"] if d in ids and d != item["task_id"]))
    return out


def _chef_plan_payload(out, pending=False):
    """PC 응답 하나를 화면이 쓰는 모양으로 — 동기·비동기 티켓·결과가 같은 문장을 쓴다."""
    proposal = out.get("proposal") if isinstance(out.get("proposal"), dict) else {}
    clean = {}
    for key in ("method", "reason", "alternative", "risk", "cost", "time", "agent", "skill", "prompt"):
        clean[key] = _chef_text(proposal.get(key), 2000 if key == "prompt" else 300, lines=key == "prompt")
    clean["degraded"] = bool(proposal.get("degraded"))
    clean["tasks"] = _chef_plan_tasks(proposal.get("tasks"))
    return jsonify(ok=True, pending=bool(pending), proposal=clean, source=str(out.get("source") or ""),
                   elapsed_s=out.get("elapsed_s"), remaining_s=out.get("remaining_s"),
                   agents={k: CHEF_AGENT_NAMES[k] for k in CHEF_AGENTS})


def _chef_allow_get(path):
    path = str(path)
    return path in CHEF_GET_PATHS or bool(CHEF_TICKET_RE.match(path))


def _chef_allow_post(path):
    return bool(CHEF_POST_RE.match(str(path)))


def _chef_text(value, limit=1000, lines=False):
    """셰프 글은 키·건강 단어를 지우고 길이를 줄여 화면으로 넘긴다."""
    raw = _redact(str(value or ""), "")
    if not raw:
        return ""
    if not _safe(raw):
        return "\U0001f512 이 미니앱에서는 표시하지 않는 내용이에요"
    if lines:
        return raw[:limit]
    return _clip(raw, limit)


def _chef_job(job):
    job = job if isinstance(job, dict) else {}
    phone = job.get("phone_ai") if isinstance(job.get("phone_ai"), dict) else {}
    return {
        "job_id": str(job.get("job_id") or ""),
        "title": _chef_text(job.get("title"), 120),
        "status": str(job.get("status") or ""),
        "phase": str(job.get("phase") or ""),
        "progress": int(job.get("progress") or 0),
        "queue_position": int(job.get("queue_position") or 0),
        "reason": str(job.get("reason") or ""),
        "approval_id": str(job.get("approval_id") or ""),
        "created_at": str(job.get("created_at") or ""),
        "unreviewed": bool(job.get("unreviewed")),
        "unread_instructions": int(job.get("unread_instructions") or 0),
        "committed_sha": str(job.get("committed_sha") or "")[:12],
        "phone_ai": {"option": str(phone.get("option") or ""), "joined": bool(phone.get("joined")),
                     "timed_out": bool(phone.get("timed_out"))},
    }


def _chef_task(task):
    task = task if isinstance(task, dict) else {}
    assignee = task.get("assignee") if isinstance(task.get("assignee"), dict) else {}
    scope = task.get("write_scope") if isinstance(task.get("write_scope"), list) else []
    deps = task.get("depends_on") if isinstance(task.get("depends_on"), list) else []
    criteria = task.get("done_criteria") if isinstance(task.get("done_criteria"), list) else []
    obs = task.get("observed_models") if isinstance(task.get("observed_models"), list) else []
    return {
        "task_id": str(task.get("task_id") or ""),
        "title": _chef_text(task.get("title"), 160),
        "status": str(task.get("status") or "pending"),
        "phase": str(task.get("phase") or "work"),
        "agent": str(task.get("agent") or assignee.get("agent") or ""),
        "model": str(task.get("model") or assignee.get("model") or ""),
        "observed_models": [m for m in (_clip(_redact(str(x), ""), 80)
                                        for x in obs if isinstance(x, str)) if m][:8],
        "attempt_no": task.get("attempt_no"), "attempt_id": str(task.get("attempt_id") or ""),
        "started_at": str(task.get("started_at") or ""),
        "finished_at": str(task.get("finished_at") or ""),
        "last_activity_at": str(task.get("last_activity_at") or ""),
        "last_event": str(task.get("last_event") or ""),
        "reason": str(task.get("reason") or ""),
        "elapsed": task.get("elapsed"),
        "depends_on": [str(x) for x in deps][:8],
        "write_scope": [str(x) for x in scope][:12],
        "done_criteria": [_chef_text(x, 200) for x in criteria][:6],
        "timeout_s": int(task.get("timeout_s") or 0),
        "max_attempts": int(task.get("max_attempts") or 0),
        "pending_instructions": int(task.get("pending_instructions") or 0),
    }


def _chef_approval(row):
    row = row if isinstance(row, dict) else {}
    payload = row.get("payload") if isinstance(row.get("payload"), dict) else {}
    detail = row.get("detail")
    if isinstance(detail, (dict, list)):
        try:
            detail = json.dumps(detail, ensure_ascii=False)[:600]
        except Exception:  # noqa: BLE001
            detail = ""
    tasks = row.get("tasks") if isinstance(row.get("tasks"), list) else []
    return {
        "approval_id": str(row.get("approval_id") or ""),
        "kind": str(row.get("kind") or ""),
        "status": str(row.get("status") or "pending"),
        "risk": str(row.get("risk") or ""),
        "summary": _chef_text(row.get("summary"), 400),
        "detail": _chef_text(detail, 600, lines=True),
        "channel": str(row.get("channel") or ""),
        "created_at": str(row.get("created_at") or ""),
        "expires_at": str(row.get("expires_at") or ""),
        "payload": {k: payload.get(k) for k in ("task_id", "action_type", "delegated_by", "delegated_steps")
                    if k in payload},
        "tasks": [{"task_id": str(t.get("task_id") or ""), "title": _chef_text(t.get("title"), 120),
                   "agent": str((t.get("assignee") or {}).get("agent") or ""),
                   "model": str((t.get("assignee") or {}).get("model") or ""),
                   "write_scope": [str(x) for x in (t.get("write_scope") or [])][:8]}
                  for t in tasks[:8] if isinstance(t, dict)],
    }


def _chef_event(row):
    row = row if isinstance(row, dict) else {}
    payload = row.get("payload") if isinstance(row.get("payload"), dict) else {}
    keep = {}
    for key in ("agent", "previous_agent", "reason", "message", "summary", "signal", "status",
                "target", "caption", "decided_by", "decision", "observed_model", "observed_source"):
        if key in payload and isinstance(payload.get(key), (str, int, float)):
            keep[key] = _clip(_redact(str(payload[key]), ""), 200)
    return {
        "event_id": str(row.get("event_id") or ""),
        "job_id": str(row.get("job_id") or ""),
        "task_id": str(row.get("task_id") or ""),
        "attempt_id": str(row.get("attempt_id") or ""),
        "actor": str(row.get("actor") or ""),
        "type": str(row.get("event_type") or ""),
        "at": str(row.get("server_time") or ""),
        "payload": keep,
    }


def _chef_message(msg):
    msg = msg if isinstance(msg, dict) else {}
    out = {
        "event_id": str(msg.get("event_id") or ""),
        "task_id": str(msg.get("task_id") or ""),
        "at": str(msg.get("at") or ""),
        "kind": str(msg.get("kind") or "system"),
        "author": str(msg.get("author") or ""),
        "status": str(msg.get("status") or ""),
        "text": _chef_text(msg.get("text"), 2000, lines=True),
    }
    media = msg.get("media") if isinstance(msg.get("media"), dict) else None
    if media:
        out["media"] = {
            "sha256": str(media.get("sha256") or ""),
            "mime": str(media.get("mime") or ""),
            "kind": str(media.get("kind") or ""),
            "bytes": int(media.get("bytes") or 0),
            "caption": _chef_text(media.get("caption"), 200),
            "thumb": bool(media.get("thumb")),
            "name": _chef_text(str(media.get("path") or "").split("/")[-1][:80], 80),
        }
    return out


def _chef_talk_v1(raw, msg, job_id):
    """talk-schema.js의 chef 변환. 본문과 미디어는 기존 필터를 통과한 값만 사용한다."""
    event_id = msg["event_id"]
    if not re.fullmatch(r"evt-\d{1,12}", event_id):
        return None
    # talkroom.at is the event server time. A later poll is not a new ingestion.
    try:
        created = datetime.fromisoformat(_iso(msg["at"]))
        received = raw.get("ingestedAt") or raw.get("ingested_at")
        ingested = datetime.fromisoformat(_iso(received)) if received else created
    except ValueError:
        return None
    skew = abs((created - ingested).total_seconds()) > 300
    actor = str(raw.get("actor") or "")
    author = msg["author"].strip() or actor or "system"
    if raw.get("role") == "muse" or any(re.fullmatch("muse|molkang|mallang|말랑이|뮤즈", value, re.I)
                                       for value in (author, actor)):
        author = "muse"
    trusted = (author != "muse" and actor != "external" and raw.get("external") is not True
               and raw.get("trusted") is not False
               and raw.get("caller_trusted") is not False)
    if author == "muse":
        role = "muse"
    elif not trusted:
        role = "agent"
    elif author == "user" or actor == "user" or msg["kind"] == "user":
        role = "user"
    elif author in CHEF_AGENTS or author == "chef":
        role = "chief"
    else:
        role = "system" if author == "system" else "agent"
    names = {**CHEF_AGENT_NAMES, "user": "나", "chef": "셰프", "system": "시스템",
             "mungchi": "뭉치", "muse": "말랑이"}
    kind = msg["kind"]
    if not trusted:
        kind = "media" if msg.get("media") else "chat"
    elif kind not in ("approval", "media"):
        if msg["status"] in ("error", "failed", "stalled", "timeout", "needs_human", "expired"):
            kind = "error"
        else:
            kind = {"user": "instruction", "system": "status", "error": "error",
                    "status": "status", "instruction": "instruction"}.get(kind, "chat")
    reply = str(raw.get("replyTo") or raw.get("reply_to") or "")
    if reply and not re.match(r"^(board|chef|exec|mailbox):", reply):
        reply = "chef:" + reply
    row = dict(id="chef:" + event_id, source="chef", sourceId=event_id, seq=int(event_id[4:]),
               threadKey="chef:" + job_id,
               clientMessageId=raw.get("clientMessageId") or raw.get("idempotency_key") or None,
               author=dict(id=author, name=names.get(author, author), role=role,
                           colorToken="--id-" + (author if author in names else "system")),
               kind=kind, text=msg["text"], media=[msg["media"]] if msg.get("media") else [],
               createdAt=created.isoformat(), ingestedAt=ingested.isoformat(), replyTo=reply or None,
               trusted=trusted, syncState="synced", schemaVersion="office.talk.v1",
               clockSkew=skew, timeLabel="시각 불일치" if skew else "")
    if msg["status"]:
        row["status"] = msg["status"]
    if trusted and raw.get("approval_id"):
        row["approval_id"] = raw["approval_id"]
    if raw.get("origin_uid"):
        row["origin_uid"] = raw["origin_uid"]
    return row


def _chef_agents(health):
    """브리지 /health 의 CLI 표에서 실제 모델 이름을 가져온다."""
    clis = health.get("clis") if isinstance(health.get("clis"), dict) else {}
    out = {}
    for key in CHEF_AGENTS:
        info = clis.get(key) if isinstance(clis.get(key), dict) else {}
        out[key] = {"name": CHEF_AGENT_NAMES[key], "short": CHEF_AGENT_SHORT[key],
                    "model": str(info.get("model") or CHEF_DEFAULT_MODELS[key]),
                    "installed": bool(info.get("installed", True)),
                    "version": str(info.get("version") or "")[:24]}
    return out


def _chef_fail(exc, doing="읽을"):
    """셰프 중계 실패 — 느린 응답과 없는 항목은 따로 문장을 준다."""
    detail = str(getattr(exc, "detail", "") or "")
    reason = str(getattr(exc, "reason", "") or "")
    if "timed out" in detail.lower() or "timeout" in detail.lower():
        return jsonify(ok=False, code="slow", message=CHEF_SLOW_HINT), 504
    if reason == "http_404":
        return jsonify(ok=False, code="not_found",
                       message="PC에 그 항목이 없어요 — 작업이 정리됐는지 확인해 주세요."), 404
    if reason in ("auth", "forbidden_role"):
        return jsonify(ok=False, code="auth",
                       message="PC 브리지가 토큰·등급을 거부했어요 (셰프는 실행 등급이 필요해요)."), 403
    resp = _pc_reason(exc, doing)
    body = resp[0] if isinstance(resp, tuple) else resp
    return body, 502


@app.get("/api/chef/sync")
def api_chef_sync():
    """F1 관제바·무대·톡방이 한 번에 읽는 상태. 네 갈래를 동시에 물어 10초 안에 끝낸다."""
    job_id = re.sub(r"[^0-9A-Za-z_-]", "", str(request.args.get("job_id") or ""))[:40]
    after = str(request.args.get("after") or "")
    if after and not re.fullmatch(r"evt-\d{1,12}", after):
        after = ""
    live_rev = re.sub(r"[^0-9A-Za-z]", "", str(request.args.get("live_rev") or ""))[:24]
    live_boot = re.sub(r"[^0-9a-f]", "", str(request.args.get("live_boot") or ""))[:32]
    started = time.time()
    pool = ThreadPoolExecutor(max_workers=7)
    try:
        f_health = pool.submit(_pc_http, "/health", 4.0)
        f_chef = pool.submit(_pc_http, "/api/chef/health", 4.5, "GET", None, _chef_allow_get)
        f_jobs = pool.submit(_pc_http, "/api/chef/jobs", 4.5, "GET", None, _chef_allow_get)
        f_threads = pool.submit(_pc_http, "/api/chef/talk/threads?limit=%d" % CHEF_THREADS_MAX,
                                4.5, "GET", None, _chef_allow_get)
        f_state = (pool.submit(_pc_http, "/api/chef/state?job_id=" + job_id, 4.5, "GET", None,
                               _chef_allow_get) if job_id else None)
        f_events = (pool.submit(_pc_http, "/api/chef/events?job_id=%s&after=%s&limit=%d"
                                % (job_id, after or "evt-0000000000", CHEF_EVENTS_MAX),
                                4.5, "GET", None, _chef_allow_get) if job_id else None)
        live_path = "/api/live" + ("?boot_id=%s&rev=%s" % (live_boot, live_rev)
                                   if live_boot and live_rev else "")
        f_live = pool.submit(_pc_http, live_path, 4.5)
        try:
            health = f_health.result() or {}
        except BridgeOffline as exc:
            return _chef_fail(exc)
        except Exception as exc:  # noqa: BLE001
            return jsonify(ok=False, code="error", message=_clip(str(exc), 160)), 502
        def _soft(fut, fallback):
            if fut is None:
                return fallback, ""
            try:
                return fut.result() or fallback, ""
            except BridgeOffline as exc:
                return fallback, getattr(exc, "detail", "") or getattr(exc, "reason", "")
            except Exception as exc:  # noqa: BLE001
                return fallback, _clip(str(exc), 120)
        chef_health, chef_err = _soft(f_chef, {})
        jobs_data, jobs_err = _soft(f_jobs, {})
        threads_data, _ = _soft(f_threads, {})
        state_data, state_err = _soft(f_state, {})
        events_data, _ = _soft(f_events, {})
        live_data, _ = _soft(f_live, {})
    finally:
        pool.shutdown(wait=False)
    jobs = [_chef_job(j) for j in (jobs_data.get("jobs") or [])][:CHEF_JOBS_MAX]
    threads = []
    for row in (threads_data.get("threads") or [])[:CHEF_THREADS_MAX]:
        row = row if isinstance(row, dict) else {}
        threads.append({"job_id": str(row.get("job_id") or ""),
                        "status": str(row.get("status") or ""),
                        "text": _chef_text(row.get("text"), 160),
                        "at": str(row.get("last_activity_at") or ""),
                        "last_event_id": str(row.get("last_event_id") or ""),
                        "unread": int(row.get("unread") or 0)})
    out = dict(ok=True, online=True, now=_now_iso(),
               elapsed_ms=int((time.time() - started) * 1000),
               health={"enabled": bool(chef_health.get("enabled")),
                       "boot_id": str(chef_health.get("boot_id") or ""),
                       "queue": int(chef_health.get("queue") or 0),
                       "subscribers": int(chef_health.get("subscribers") or 0),
                       "reason": str(chef_health.get("reason") or chef_err or "")[:40],
                       "version": str(health.get("version") or "")},
               agents=_chef_agents(health), jobs=jobs, threads=threads)
    if isinstance(live_data, dict) and live_data.get("ok"):
        if live_data.get("unchanged"):
            out["live_unchanged"] = True
        else:
            exec_rows = []
            for row in (live_data.get("jobs") or []):
                row = row if isinstance(row, dict) else {}
                if row.get("kind") != "exec" or row.get("status") not in ("running", "queued"):
                    continue
                agents = row.get("agents") if isinstance(row.get("agents"), list) else []
                agent = str((agents[0] or {}).get("key") or "") if agents and isinstance(agents[0], dict) else ""
                if agent not in PC_AGENT_ORDER:
                    continue
                caller = row.get("caller") if isinstance(row.get("caller"), dict) else {}
                qpos = row.get("queue_position")
                exec_rows.append({
                    "job_id": str(row.get("job_id") or ""),
                    "status": str(row.get("status") or ""),
                    "agent": agent,
                    "caller": {"id": str(caller.get("id") or ""),
                               "name": _clip(str(caller.get("name") or caller.get("id") or "외부"), 24)},
                    "topic": _chef_text(_first_line(row.get("topic"), 120), 160),
                    "project_id": str(row.get("project_id") or ""),
                    "started_at": str(row.get("started_at") or row.get("created_at") or ""),
                    "elapsed": float(row.get("elapsed") or 0),
                    "queue_position": int(qpos) if isinstance(qpos, (int, float)) else None,
                })
            projects = []
            for p in (live_data.get("projects") or []):
                p = p if isinstance(p, dict) else {}
                projects.append({"id": _clip(str(p.get("id") or ""), 80),
                                 "label": _clip(str(p.get("label") or ""), 80),
                                 "dir_name": _clip(str(p.get("dir_name") or ""), 80)})
            out["live_exec"] = exec_rows
            out["live_projects"] = projects
            out["live_default_project_id"] = str(live_data.get("default_project_id") or "")
            if live_data.get("rev") is not None:
                out["live_rev"] = str(live_data.get("rev"))
            if live_data.get("boot_id"):
                out["live_boot"] = str(live_data.get("boot_id"))
    if jobs_err:
        out["jobs_error"] = jobs_err[:120]
    if chef_err:
        out["chef_error"] = chef_err[:120]
    if job_id and state_data.get("job"):
        state = state_data
        out.update(
            job=_chef_job(state.get("job")),
            tasks=[_chef_task(t) for t in (state.get("tasks") or [])][:12],
            approvals=[_chef_approval(a) for a in (state.get("approvals") or [])][:6],
            queue={"queue_position": int((state.get("queue") or {}).get("queue_position") or 0),
                   "reason": str((state.get("queue") or {}).get("reason") or ""),
                   "length": int((state.get("queue") or {}).get("length") or 0)},
            unreviewed=bool(state.get("unreviewed")),
            last_event_id=str(events_data.get("last_event_id") or after or ""),
            events=[_chef_event(e) for e in (events_data.get("events") or [])][-CHEF_EVENTS_MAX:],
        )
    elif job_id:
        out["job"] = None
        out["state_error"] = state_err[:120] or "no_state"
    return jsonify(out)


@app.get("/api/chef/projects")
def api_chef_projects():
    """F1 전광판 — PC에서 보는 Git 프로젝트 목록(읽기 전용)."""
    refresh = str(request.args.get("refresh") or "") in ("1", "true")
    path = "/api/chef/projects" + ("?refresh=1" if refresh else "")
    try:
        out = _pc_http(path, timeout=8.0, allow=_chef_allow_get)
    except BridgeOffline as exc:
        return _chef_fail(exc, "프로젝트를 읽을")
    rows = []
    for p in (out.get("projects") or [])[:12]:
        p = p if isinstance(p, dict) else {}
        rows.append({
            "name": _chef_text(p.get("name"), 60),
            "branch": _chef_text(p.get("branch"), 40),
            "dirty": bool(p.get("dirty")),
            "last_commit_at": str(p.get("last_commit_at") or ""),
            "commit_subject": _chef_text(p.get("commit_subject"), 80),
            "description": _chef_text(p.get("description"), 200),
        })
    return jsonify(ok=True, projects=rows)


@app.post("/api/chef/quick-plan")
def api_chef_quick_plan():
    """⚡ 빠른 전략 — 읽기 전용 AI 1회. PC가 async 티켓을 주면 바로 티켓을 넘기고,
    모르는 PC면 예전처럼 기다렸다가 한 번에 돌려준다."""
    body = request.get_json(silent=True) or {}
    text = str(body.get("text") or "").strip()
    if not text:
        return jsonify(ok=False, code="bad_request", message="전략을 물을 내용을 적어 주세요."), 400
    if len(text) > 4000:
        return jsonify(ok=False, code="bad_request", message="전략 요청은 4,000자까지예요."), 400
    payload = {"text": text}
    agent = str(body.get("agent") or "").strip().lower()
    if agent in CHEF_AGENTS:
        payload["agent"] = agent
    want_async = str(body.get("async") or "").strip().lower() in ("1", "true", "yes", "on")
    if want_async and not _quick_async_off():
        payload["async"] = True
        try:
            out = _pc_http("/api/chef/quick-plan", timeout=CHEF_QUICK_TIMEOUT, method="POST",
                           payload=payload, allow=_chef_allow_post)
        except BridgeOffline as exc:
            if str(exc.reason).startswith("http_4"):
                # PC가 async 를 모른다 — 분석은 시작되지 않았으니 예전 방식으로 한 번 더.
                _quick_async_mark()
                payload.pop("async", None)
                try:
                    out = _pc_http("/api/chef/quick-plan", timeout=CHEF_QUICK_TIMEOUT, method="POST",
                                   payload=payload, allow=_chef_allow_post)
                except BridgeOffline as exc2:
                    return _chef_fail(exc2, "전략을 낼")
            else:
                return _chef_fail(exc, "전략을 낼")
    else:
        try:
            out = _pc_http("/api/chef/quick-plan", timeout=CHEF_QUICK_TIMEOUT, method="POST",
                           payload=payload, allow=_chef_allow_post)
        except BridgeOffline as exc:
            return _chef_fail(exc, "전략을 낼")
    ticket = str(out.get("ticket") or out.get("plan_id") or out.get("ticket_id") or "")[:64]
    status = str(out.get("status") or "").strip().lower()
    if ticket and not isinstance(out.get("proposal"), dict):
        return jsonify(ok=True, pending=True, ticket=ticket, status=status or "pending",
                       elapsed_s=out.get("elapsed_s"), remaining_s=out.get("remaining_s"))
    return _chef_plan_payload(out)


@app.get("/api/chef/quick-plan/<ticket>")
def api_chef_quick_plan_ticket(ticket):
    """⚡ 비동기 전략 티켓 — 3초마다 여기로 물어보고, 끝났으면 제안을 돌려준다."""
    t = re.sub(r"[^0-9A-Za-z_-]", "", str(ticket or ""))[:64]
    if len(t) < 4:
        return jsonify(ok=False, code="bad_request", message="전략 티켓 번호를 확인해 주세요."), 400
    try:
        out = _pc_http("/api/chef/quick-plan/" + t, timeout=6.5, allow=_chef_allow_get)
    except BridgeOffline as exc:
        if exc.reason in ("http_404", "bad_path"):
            return jsonify(ok=False, code="no_async",
                           message="PC에 전략 티켓 조회가 아직 없어요 — 제안 없이 바로 시킬 수 있어요."), 404
        return _chef_fail(exc, "전략 진행을 확인할")
    status = str(out.get("status") or "").strip().lower()
    if isinstance(out.get("proposal"), dict) and out.get("proposal"):
        return _chef_plan_payload(out)
    if status in ("failed", "error", "expired", "cancelled", "canceled", "timeout"):
        return jsonify(ok=False, code="plan_failed",
                       message=_clip(str(out.get("message") or out.get("detail") or
                                         "전략 분석이 끝나지 않았어요"), 160)), 200
    return jsonify(ok=True, pending=True, ticket=t, status=status or "pending",
                   progress=int(out.get("progress") or 0), elapsed_s=out.get("elapsed_s"),
                   remaining_s=out.get("remaining_s"))


@app.post("/api/chef/dispatch")
def api_chef_dispatch():
    """🚀 바로 시키기 — 실제 작업 생성. 멱등키는 화면이 만들어 재시도에 재사용한다."""
    body = request.get_json(silent=True) or {}
    prompt = str(body.get("prompt") or "").strip()
    agent = str(body.get("agent") or "").strip().lower()
    key = str(body.get("idempotency_key") or "").strip()
    phone_ai = str(body.get("phone_ai") or "none").strip()
    if not prompt:
        return jsonify(ok=False, code="bad_request", message="보낼 프롬프트가 비어 있어요."), 400
    if len(prompt) > 8000:
        return jsonify(ok=False, code="bad_request", message="프롬프트는 8,000자까지예요."), 400
    if agent not in CHEF_AGENTS:
        return jsonify(ok=False, code="bad_agent", message="담당 AI를 골라 주세요."), 400
    if phone_ai not in CHEF_PHONE_AI:
        phone_ai = "none"
    payload = {"prompt": prompt, "agent": agent, "phone_ai": phone_ai}
    if key and re.fullmatch(r"[0-9A-Za-z_.:-]{6,120}", key):
        payload["idempotency_key"] = key
    title = str(body.get("title") or "").strip()
    if title:
        payload["title"] = title[:80]
    raw_tasks = body.get("tasks")
    if isinstance(raw_tasks, list) and raw_tasks:
        clean_tasks = _chef_plan_tasks(raw_tasks)
        if clean_tasks:
            payload["tasks"] = clean_tasks
    try:
        out = _pc_http("/api/chef/dispatch", timeout=8.0, method="POST", payload=payload,
                       allow=_chef_allow_post)
    except BridgeOffline as exc:
        return _chef_fail(exc, "작업을 시킬")
    return jsonify(ok=True, job_id=str(out.get("job_id") or ""),
                   status=str(out.get("status") or ""),
                   approval_id=str(out.get("approval_id") or ""),
                   awaiting_phone=bool(out.get("awaiting_phone")),
                   queued=bool(out.get("queued")),
                   queue_position=int(out.get("queue_position") or 0),
                   replayed=bool(out.get("replayed")))


def _chef_decide(action):
    """Personal approval is unavailable until the mini app has human authentication."""
    return jsonify(ok=False, code="human_required",
                   message="회장 본인 인증이 연결되지 않아 여기서 결정할 수 없어요."), 403


@app.post("/api/chef/approve")
def api_chef_approve():
    return _chef_decide("approve")


@app.post("/api/chef/reject")
def api_chef_reject():
    return _chef_decide("reject")


@app.get("/api/chef/talk")
def api_chef_talk():
    """톡방 대화 — 진행 보고는 서버가 마지막 한 건만, 여기서는 40건까지만."""
    job_id = re.sub(r"[^0-9A-Za-z_-]", "", str(request.args.get("job_id") or ""))[:40]
    if not job_id:
        return jsonify(ok=False, code="bad_request", message="작업 번호가 필요해요."), 400
    params = ["job_id=" + job_id, "limit=%d" % CHEF_MSGS_MAX]
    after = str(request.args.get("after") or "")
    if re.fullmatch(r"evt-\d{1,12}", after):
        params.append("after=" + after)
    agent = str(request.args.get("agent") or "")
    if agent in CHEF_AGENTS:
        params.append("agent=" + agent)
    kind = str(request.args.get("kind") or "")
    if kind in ("user", "agent", "system", "approval", "media"):
        params.append("kind=" + kind)
    if str(request.args.get("errors") or "") in ("1", "true"):
        params.append("errors=1")
    try:
        out = _pc_http("/api/chef/talk?" + "&".join(params), timeout=6.5, allow=_chef_allow_get)
    except BridgeOffline as exc:
        return _chef_fail(exc, "대화를 읽을")
    raw = (out.get("messages") or [])[-CHEF_MSGS_MAX:]
    msgs = [_chef_message(m) for m in raw]
    # chef.js still consumes string authors and a single media object in messages.
    talk = [row for m, msg in zip(raw, msgs) if (row := _chef_talk_v1(m, msg, job_id))]
    return jsonify(ok=True, messages=msgs, talk=talk, schemaVersion="office.talk.v1",
                   last_event_id=msgs[-1]["event_id"] if msgs else after)


@app.post("/api/chef/talk")
def api_chef_talk_send():
    """톡방 지시 전송 — @멘션·의도(지시/수정)를 서버가 판정한다."""
    body = request.get_json(silent=True) or {}
    job_id = re.sub(r"[^0-9A-Za-z_-]", "", str(body.get("job_id") or ""))[:40]
    text = str(body.get("text") or "").strip()
    if not job_id:
        return jsonify(ok=False, code="bad_request", message="지시를 보낼 작업을 먼저 골라 주세요."), 400
    if not text:
        return jsonify(ok=False, code="bad_request", message="지시 내용을 적어 주세요."), 400
    if len(text) > 3800:
        return jsonify(ok=False, code="bad_request", message="지시는 3,800자까지예요."), 400
    payload = {"job_id": job_id, "text": text}
    mentions = [m for m in (body.get("mentions") or []) if isinstance(m, str) and m in CHEF_AGENTS]
    if mentions:
        payload["mentions"] = mentions[:4]
    key = str(body.get("idempotency_key") or body.get("clientMessageId") or "").strip()
    if key:
        payload["idempotency_key"] = key[:120]
    try:
        out = _pc_http("/api/chef/talk", timeout=7.0, method="POST", payload=payload,
                       allow=_chef_allow_post)
    except BridgeOffline as exc:
        return _chef_fail(exc, "지시를 보낼")
    result = dict(ok=True, intent=str(out.get("intent") or ""), target=str(out.get("target") or ""),
                  event_id=str(out.get("event_id") or ""))
    if key:
        result["clientMessageId"] = payload["idempotency_key"]
    return jsonify(**result)


@app.post("/api/chef/talk/read")
def api_chef_talk_read():
    """여기까지 읽음 — PC 대화 목록의 안 읽은 배지를 지운다."""
    body = request.get_json(silent=True) or {}
    job_id = re.sub(r"[^0-9A-Za-z_-]", "", str(body.get("job_id") or ""))[:40]
    last = str(body.get("last_event_id") or "")
    if not job_id or not re.fullmatch(r"evt-\d{1,12}", last):
        return jsonify(ok=False, code="bad_request", message="읽음 위치를 확인할 수 없어요."), 400
    try:
        out = _pc_http("/api/chef/talk/read", timeout=5.0, method="POST",
                       payload={"job_id": job_id, "last_event_id": last}, allow=_chef_allow_post)
    except BridgeOffline as exc:
        return _chef_fail(exc, "읽음을 남길")
    return jsonify(ok=True, unread=int(out.get("unread") or 0))


@app.post("/api/chef/media/upload")
def api_chef_media_upload():
    """첨부 — 백엔드 본문 한도(192KB)에 맞춰 화면이 줄인 이미지만 받는다."""
    body = request.get_json(silent=True) or {}
    job_id = re.sub(r"[^0-9A-Za-z_-]", "", str(body.get("job_id") or ""))[:40]
    name = str(body.get("name") or "photo.jpg")[:80]
    mime = str(body.get("mime") or "").strip().lower()
    data = body.get("data")
    caption = str(body.get("caption") or "")[:1000]
    if not job_id:
        return jsonify(ok=False, code="bad_request", message="작업을 먼저 골라 주세요."), 400
    if mime not in CHEF_MEDIA_TYPES:
        return jsonify(ok=False, code="bad_request",
                       message="PNG·JPG·WebP·GIF·MP4·WebM만 올릴 수 있어요."), 400
    if mime.startswith("video/"):
        return jsonify(ok=False, code="too_big",
                       message="영상은 인앱 본문 한도(192KB)를 넘어요 — PC 사무실 톡방에서 올려 주세요."), 413
    if not isinstance(data, str) or not data:
        return jsonify(ok=False, code="bad_request", message="파일 내용이 비어 있어요."), 400
    if len(data) > 150_000:
        return jsonify(ok=False, code="too_big",
                       message="사진이 아직 커요 — 다시 고르면 화면이 자동으로 줄여요."), 413
    try:
        out = _pc_http("/api/chef/media/upload", timeout=8.0, method="POST",
                       payload={"job_id": job_id, "name": name, "mime": mime,
                                "data": data, "caption": caption}, allow=_chef_allow_post)
    except BridgeOffline as exc:
        return _chef_fail(exc, "사진을 올릴")
    return jsonify(ok=True, media=_chef_message({"media": out.get("media") or {}}).get("media", {}))


@app.get("/api/chef/media")
def api_chef_media():
    """미디어 바이트 중계 — <img> 는 Authorization 헤더를 못 보내므로 여기서 대신 받아 준다."""
    media_id = re.sub(r"[^0-9a-f]", "", str(request.args.get("id") or ""))[:64]
    variant = str(request.args.get("variant") or "view")
    if len(media_id) != 64 or variant not in ("view", "thumb"):
        return jsonify(ok=False, code="bad_request", message="미디어 번호를 확인해 주세요."), 400
    path = "/api/chef/media/file?id=%s&variant=%s" % (media_id, variant)
    try:
        ctype, raw = _pc_bytes(path, timeout=7.0)
    except BridgeOffline as exc:
        return _chef_fail(exc, "사진을 읽을")
    except Exception as exc:  # noqa: BLE001
        return jsonify(ok=False, code="error", message=_clip(str(exc), 120)), 502
    if not raw:
        return jsonify(ok=False, code="media_missing", message="사진을 찾지 못했어요."), 404
    if len(raw) > CHEF_MEDIA_MAX:
        return jsonify(ok=False, code="too_big",
                       message="사진이 커서 인앱에서 미리 볼 수 없어요 (%dKB)." % (len(raw) // 1024)), 413
    resp = app.response_class(raw, mimetype=ctype or "application/octet-stream")
    resp.headers["Cache-Control"] = "private, max-age=120"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    return resp


def _pc_bytes(path, timeout=6.0):
    """브리지에서 바이너리 한 번 — 셰프 미디어만. 실패는 BridgeOffline 으로 가른다."""
    url, token = _pc_cfg()
    if not url or not token:
        raise BridgeOffline("not_configured", "PC 브리지 주소·토큰이 아직 없습니다.")
    if not str(path).startswith("/api/chef/media/file"):
        raise BridgeOffline("bad_path")
    req = urllib.request.Request(url + path, headers={
        "ngrok-skip-browser-warning": "true", "Authorization": "Bearer " + token,
        "Accept": "image/*,video/*", "User-Agent": "mungchi-mini-office/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            ctype = (res.headers.get("Content-Type") or "").split(";")[0].strip()
            raw = res.read(CHEF_MEDIA_MAX + 1)
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read(2000).decode("utf-8", "replace")
        except Exception:  # noqa: BLE001
            body = ""
        code = ""
        try:
            code = str(json.loads(body).get("code") or "")[:40]
        except Exception:  # noqa: BLE001
            pass
        if exc.code in (502, 503, 504):
            raise BridgeOffline("bridge_down", "터널 응답 %d" % exc.code, code=code)
        if exc.code == 404:
            raise BridgeOffline("http_404", "사진을 찾지 못했어요.", code=code)
        raise BridgeOffline("http_%d" % exc.code, _clip(body, 120), code=code)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise BridgeOffline("tunnel_down", str(getattr(exc, "reason", "") or exc)[:120])
    if ctype and not ctype.startswith(("image/", "video/", "application/octet-stream")):
        raise BridgeOffline("tunnel_suspect", "미디어가 아닌 응답(%s)" % ctype[:40])
    return ctype, raw


@app.get("/api/load")
def api_load():
    snapshot = _cache_get("snapshot")
    if not snapshot:
        snapshot = load_seed()
    out = dict(snapshot)
    out["providers"] = providers_status()
    return jsonify(out)


@app.get("/api/refresh")
def api_refresh():
    previous = _cache_get("snapshot")
    if not previous:
        previous = load_seed()
    recent = _cache_get("refresh_mark")
    if recent:
        try:
            age = time.time() - datetime.fromisoformat(recent).timestamp()
            if age < 15:
                out = dict(previous)
                out["providers"] = providers_status()
                out["throttled"] = True
                return jsonify(out)
        except Exception:
            pass
    out = build_snapshot(previous)
    out["providers"] = providers_status()
    return jsonify(out)


@app.post("/api/keys")
def api_keys():
    body = request.get_json(silent=True) or {}
    provider = str(body.get("provider") or "").strip().lower()
    if provider not in PROVIDERS:
        return jsonify(ok=False, message="알 수 없는 프로바이더예요"), 400
    if request.headers.get("X-User-Role") == "member":
        return jsonify(ok=False, message="API 키는 이 미니앱 주인만 바꿀 수 있어요"), 403
    raw = body.get("api_key")
    if raw is None:
        raw = ""
    if not isinstance(raw, str):
        return jsonify(ok=False, message="키 형식이 올바르지 않아요"), 400
    key = raw.strip()
    if len(key) > 400:
        return jsonify(ok=False, message="키가 너무 길어요"), 400
    if key and re.search(r"\s", key):
        return jsonify(ok=False, message="키 중간에 공백이 있어요 — 다시 확인해 주세요"), 400
    try:
        _set_key(provider, key)
    except Exception as exc:  # noqa: BLE001
        return jsonify(ok=False, message="저장하지 못했어요: " + str(exc)[:80]), 500
    status = providers_status()
    return jsonify(
        ok=True,
        provider=provider,
        connected=status[provider]["connected"],
        hint=status[provider]["hint"],
        providers=status,
    )


@app.post("/api/turn")
def api_turn():
    body = request.get_json(silent=True) or {}
    agent = str(body.get("agent") or "").strip().lower()
    prompt = body.get("prompt") or ""
    task = body.get("task") or ""
    history = body.get("history") or []
    if not isinstance(prompt, str):
        prompt = str(prompt)
    if not isinstance(task, str):
        task = str(task)
    if not isinstance(history, list):
        history = []
    assigned = body.get("assigned_model") or body.get("model") or ""
    if not isinstance(assigned, str):
        assigned = ""
    return jsonify(run_turn(agent, prompt[:1200], history, mode=body.get("mode"),
                            task=task[:400], assigned_model=assigned[:80]))


@app.post("/api/orchestrate/plan")
def api_orch_plan():
    body = request.get_json(silent=True) or {}
    prompt = body.get("prompt") or ""
    if not isinstance(prompt, str):
        prompt = str(prompt)
    return jsonify(orchestrate_plan(prompt[:1200], body.get("mode")))


@app.post("/api/orchestrate/summary")
def api_orch_summary():
    body = request.get_json(silent=True) or {}
    prompt = body.get("prompt") or ""
    results = body.get("results") or []
    if not isinstance(prompt, str):
        prompt = str(prompt)
    if not isinstance(results, list):
        results = []
    return jsonify(orchestrate_summary(prompt[:1200], results, body.get("mode")))


# S9. The mini app has read-only Sheets access. Only the external consumer delivers.
_MAIL_SHEET = "1MCGlmIuceGQ_dS_d2VZfVLvWmb6RHoF5O1VIYoyyGrI"
_mail_lock = threading.Lock()
_mail = dict(rows=[], synced=0, next_try=0, failures=0, code=0)


def _mail_rows(values, now):
    if not values:
        return []
    header = [str(v).strip().lower() for v in values[0]]

    def column(pattern, default):
        return next((i for i, h in enumerate(header) if re.search(pattern, h)), default)

    body = column(r"본문|내용|메시지|message|body|text", None)
    sender = column(r"발신|보낸|보내는|작성자|sender|^from$", 1)
    stamp = column(r"시간|시각|일시|날짜|timestamp|created|^at$", 0)
    origin = column(r"^origin_uid$", None)
    seen = {r["seq"]: r["ingestedAt"] for r in _mail["rows"]}
    rows = []
    size = 0
    for index in range(len(values) - 1, 0 if body is not None else -1, -1):
        cells = [str(v).strip() for v in values[index]]
        def cell(i):
            return cells[i] if i is not None and i < len(cells) else ""
        text = cell(body if body is not None else 3)
        if not text:
            continue
        seq = index + 1
        ingested = datetime.fromisoformat(seen[seq]) if seq in seen else now
        try:
            created = datetime.fromisoformat(cell(stamp).replace("Z", "+00:00"))
            if not created.tzinfo:
                created = created.replace(tzinfo=KST)
        except ValueError:
            created = ingested
        skew = abs((created - ingested).total_seconds()) > 300
        name = cell(sender)[:40] or "말랑이"
        mungchi = name.lower() in ("뭉치", "mungchi")
        author = "mungchi" if mungchi else "muse"
        row = dict(schemaVersion="office.talk.v1", id=f"mailbox:{seq}", source="mailbox",
                   sourceId=str(seq), seq=seq, threadKey="mailbox:main", clientMessageId=None,
                   author=dict(id=author, name=name if _safe(name) else "외부",
                               role="agent" if mungchi else "muse", colorToken="--id-" + author),
                   kind="chat", text=text[:2000] if _safe(text) else "민감한 내용 숨김", media=[],
                   createdAt=created.isoformat(), ingestedAt=ingested.isoformat(),
                   clockSkew=skew, timeLabel="시각 불일치" if skew else "",
                   replyTo=None, trusted=False, syncState="synced")
        if re.fullmatch(r"(?:board:)?bm_[a-zA-Z0-9_-]{1,60}", cell(origin)):
            row["origin_uid"] = cell(origin)
        size += len(json.dumps(row).encode())
        if size > 170000:
            break
        rows.append(row)
    return rows[::-1]


@app.get("/api/talk/mailbox")
def api_talk_mailbox():
    with _mail_lock:
        if time.time() >= _mail["next_try"]:
            data, error = _run(["gog", "--readonly", "sheets", "get", _MAIL_SHEET,
                                "'우체통'!A:F", "--json"], timeout=7)
            if isinstance(data, dict):
                data = data.get("data", data.get("result", data))
            values = data.get("values") if isinstance(data, dict) else data
            if isinstance(values, list) and all(isinstance(r, list) for r in values):
                rows = _mail_rows(values, datetime.now(KST))
                now = time.time()
                _mail.update(rows=rows, synced=now, next_try=now + 90, failures=0, code=0)
            else:
                detail = str(error or data)
                retry = re.search(r"retry[-_ ]?after\D{0,8}(\d+)", detail, re.I)
                delay = (int(retry[1]) if retry else
                         (5, 15, 45, 120, 300)[min(_mail["failures"], 4)] * random.uniform(.8, 1.2))
                _mail.update(next_try=time.time() + max(1, delay), failures=_mail["failures"] + 1,
                             code=429 if re.search("429|quota|resource_exhausted", detail, re.I) else 503)
        response = jsonify(ok=not _mail["code"], rows=_mail["rows"], syncedAt=_mail["synced"])
        if _mail["code"]:
            response.headers["Retry-After"] = str(max(1, math.ceil(_mail["next_try"] - time.time())))
        return response, _mail["code"] or 200


def _outbox_db():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DATA_DIR / "talk-outbox.sqlite3")
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS outbox (
        id TEXT PRIMARY KEY, idempotency_key TEXT UNIQUE NOT NULL, target TEXT NOT NULL,
        text TEXT NOT NULL, reply_to TEXT, origin_uid TEXT, created_at TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'queued')""")
    return db


@app.post("/api/talk/outbox")
def api_talk_enqueue():
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or body.get("target", "mailbox") != "mailbox":
        return jsonify(ok=False, reason="bad_target"), 400
    key = body.get("idempotency_key") or body.get("clientMessageId")
    text = body.get("text")
    reply, origin = body.get("reply_to"), body.get("origin_uid")
    if (not isinstance(key, str) or not re.fullmatch(r"[\w:.-]{1,120}", key)
            or not isinstance(text, str) or not 0 < len(text.strip()) <= 8000
            or any(v is not None and (not isinstance(v, str) or len(v) > 160)
                   for v in (reply, origin))):
        return jsonify(ok=False, reason="bad_message"), 400
    with closing(_outbox_db()) as db, db:
        db.execute("""INSERT INTO outbox(id,idempotency_key,target,text,reply_to,origin_uid,created_at)
                      VALUES(?,?,'mailbox',?,?,?,?) ON CONFLICT(idempotency_key) DO NOTHING""",
                   (uuid.uuid4().hex, key, text.strip(), reply, origin, _now_iso()))
        item = dict(db.execute("SELECT * FROM outbox WHERE idempotency_key=?", (key,)).fetchone())
        if (item["text"], item["reply_to"], item["origin_uid"]) != (text.strip(), reply, origin):
            return jsonify(ok=False, reason="idempotency_conflict"), 409
    return jsonify(ok=True, item=item)


@app.get("/api/talk/outbox")
def api_talk_outbox():
    with closing(_outbox_db()) as db:
        items = []
        size = 0
        for row in db.execute("SELECT * FROM outbox WHERE status='queued' ORDER BY rowid DESC LIMIT 100"):
            item = dict(row)
            size += len(json.dumps(item).encode())
            if size > 170000:
                break
            items.append(item)
    return jsonify(ok=True, items=items[::-1])


@app.get("/api/chef/jobs")
def api_talk_jobs():
    try:
        data = _pc_http("/api/chef/jobs", timeout=4.5, allow=_chef_allow_get)
    except BridgeOffline as exc:
        return _chef_fail(exc)
    return jsonify(ok=True, jobs=[_chef_job(j) for j in (data.get("jobs") or [])[:CHEF_JOBS_MAX]])


@app.get("/api/chef/events")
def api_talk_events():
    job = request.args.get("job_id", "")
    if not re.fullmatch(r"[0-9A-Za-z_-]{1,40}", job):
        return jsonify(ok=False, code="bad_request"), 400
    path = f"/api/chef/events?job_id={job}&limit={CHEF_EVENTS_MAX}"
    try:
        data = _pc_http(path, timeout=4.5, allow=_chef_allow_get)
        state = _pc_http("/api/chef/state?job_id=" + job, timeout=4.5, allow=_chef_allow_get)
    except BridgeOffline as exc:
        return _chef_fail(exc)
    return jsonify(ok=True, events=[_chef_event(e) for e in (data.get("events") or [])[-CHEF_EVENTS_MAX:]],
                   approvals=[_chef_approval(a) for a in (state.get("approvals") or [])[:6]])
