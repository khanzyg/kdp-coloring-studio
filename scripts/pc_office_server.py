#!/usr/bin/env python3
"""
pc_office_server.py — PC에 켜 두는 '뭉치 협업 사무실 브리지' HTTP 서버.

PC에 이미 로그인돼 있는 4대장 CLI(코덱스·클로드·제미나이·그록)를 **오픈라우터 과금 0원**으로
외부(클라우드플레어 터널, HTTPS 443)에서 호출할 수 있게 감싼다. 뭉치(메인 AI)가 MC로서
`POST /run` 을 던지면 즉시 202 + job_id 를 돌려주고, 백그라운드에서 4개 CLI 를 병렬 실행한 뒤
`GET /jobs/<job_id>` 로 상태·답변을 회수한다. (클라우드플레어 100초 타임아웃 회피)

같은 서버가 PC 화면용 대시보드(`GET /`)도 함께 서빙한다. 대시보드에서는
앙증맞은 5인 캐릭터가 뛰어다니며 회의 진행을 실시간으로 보여 주고,
PC에서 뭉치에게 메모를 남기거나 4대장에게 바로 지시를 내릴 수 있다.

실행
  python scripts/pc_office_server.py                 # 기본 포트 8765
  python scripts/pc_office_server.py --port 9000 --open
  python scripts/pc_office_server.py --token mytoken

보안
  · 시작할 때 임의의 Bearer 토큰을 만들어 콘솔에 크게 출력한다(--token / OFFICE_BRIDGE_TOKEN 지정 가능).
  · /health, 대시보드 HTML 을 뺀 모든 API 는 Authorization: Bearer <token> 을 검사한다.
  · 로컬(127.0.0.1/localhost 로 직접 연 브라우저)에서만 토큰 없이 쓰는 엔드포인트가 있고,
    터널로 들어온 요청은 Host·CF 헤더로 구분해 토큰을 요구한다.
  · 임의 셸 명령은 실행하지 않는다. local_council.CLI_PRESETS 의 4개 AI CLI 비대화형 호출만 허용.

의존성: 파이썬 3.9+ 표준 라이브러리만. 같은 폴더의 local_council.py 를 재사용한다.
"""

from __future__ import annotations

import argparse
import hmac
import json
import os
import secrets
import signal
import sys
import tempfile
import threading
import time
import traceback
import uuid
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlparse

SCRIPTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPTS_DIR.parent
KST = timezone(timedelta(hours=9))

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import local_council  # noqa: E402  (CLI_PRESETS · run_one 재사용)

SERVICE_NAME = "mungchi-pc-office-bridge"
SERVICE_VERSION = "1.0.0"

DEFAULT_PORT = 8765
DEFAULT_TIMEOUT = 180
MAX_TIMEOUT = 900
MIN_TIMEOUT = 5
DEFAULT_HOST = "127.0.0.1"

MAX_BODY_BYTES = 1_000_000
MAX_TOPIC_CHARS = 8_000
MAX_CONTEXT_CHARS = 120_000
MAX_PROMPT_CHARS = 200_000
MAX_OUTPUT_CHARS = 120_000
MAX_ACTIVE_JOBS = 4
MAX_JOBS_KEPT = 200
MAX_TIMELINE = 200
MAX_INBOX = 200
MAX_REPLIES = 60
HEALTH_CACHE_SECONDS = 60
DONE_HOLD_SECONDS = 120.0
AUTH_FAIL_LIMIT = 20
AUTH_FAIL_WINDOW = 60.0

TOKEN_FILE_NAME = ".office_bridge.token"
TUNNEL_FILE_NAME = ".office_bridge.tunnel"
STATE_FILE_NAME = ".office_bridge_state.json"

UI_FILE_NAME = "pc_office_ui.html"

AGENT_LABELS = {key: spec.get("label", key) for key, spec in local_council.CLI_PRESETS.items()}
AGENT_ORDER = [k for k in local_council.ORDER if k in local_council.CLI_PRESETS]

LOCAL_HOSTNAMES = {"localhost", "127.0.0.1", "::1", "0.0.0.0", "localhost.localdomain"}
PROXY_HEADERS = ("CF-Connecting-IP", "CF-Ray", "CDN-Loop", "X-Forwarded-For", "X-Real-IP")


# --------------------------------------------------------------------- 공용 유틸


def now_kst() -> datetime:
    return datetime.now(KST)


def iso_kst(ts: Optional[float]) -> Optional[str]:
    if not ts:
        return None
    return datetime.fromtimestamp(float(ts), KST).isoformat(timespec="seconds")


def clock_kst(ts: Optional[float] = None) -> str:
    return datetime.fromtimestamp(float(ts or time.time()), KST).strftime("%H:%M:%S")


def emit(text: str = "") -> None:
    """콘솔 출력 — 윈도우 cp949 에서도 깨지지 않게 방어적으로."""
    try:
        print(text, flush=True)
    except UnicodeEncodeError:
        safe = text.encode("utf-8", "replace").decode("utf-8", "replace")
        print(safe.encode("ascii", "replace").decode("ascii"), flush=True)


def same_token(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode("utf-8", "ignore"), b.encode("utf-8", "ignore"))


def build_council_prompt(topic: str, context: str = "") -> str:
    """local_council 의 머리말을 그대로 재사용해 서버용 프롬프트를 만든다."""
    chunks = [local_council.PROMPT_HEADER.format(topic=topic.strip())]
    context = (context or "").strip()
    if context:
        chunks.append("\n[참고 자료]\n" + context)
    chunks.append("\n이제 위 [안건]에 대한 검토 의견을 써 주세요.")
    return "\n".join(chunks)


def validate_agents(raw: Any) -> Tuple[List[str], str]:
    if raw is None:
        return list(AGENT_ORDER), ""
    if isinstance(raw, str):
        raw = [part for part in raw.replace(" ", "").split(",") if part]
    if not isinstance(raw, list):
        return [], "'agents' 는 문자열 배열이어야 합니다. 예: [\"codex\",\"claude\"]"
    picked: List[str] = []
    for item in raw:
        if not isinstance(item, str):
            return [], "'agents' 안에는 CLI 이름(문자열)만 넣을 수 있습니다."
        key = item.strip().lower()
        if key not in local_council.CLI_PRESETS:
            return [], f"모르는 CLI: {item!r} (가능: {', '.join(AGENT_ORDER)})"
        if key not in picked:
            picked.append(key)
    if not picked:
        return [], "'agents' 가 비어 있습니다. 최소 한 개를 고르세요."
    return picked, ""


def validate_timeout(raw: Any) -> Tuple[int, str]:
    if raw is None or raw == "":
        return DEFAULT_TIMEOUT, ""
    try:
        value = int(float(raw))
    except (TypeError, ValueError):
        return 0, "'timeout' 은 초 단위 숫자여야 합니다."
    if value < MIN_TIMEOUT or value > MAX_TIMEOUT:
        return 0, f"'timeout' 은 {MIN_TIMEOUT}~{MAX_TIMEOUT}초 사이여야 합니다."
    return value, ""


def write_private_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    os.replace(tmp, path)


# --------------------------------------------------------------------- 작업 저장소


class JobStore:
    """진행 중·완료된 작업을 메모리에 보관한다(최근 MAX_JOBS_KEPT 개)."""

    def __init__(self, max_kept: int = MAX_JOBS_KEPT, max_active: int = MAX_ACTIVE_JOBS) -> None:
        self._lock = threading.Lock()
        self._jobs: Dict[str, Dict[str, Any]] = {}
        self._max_kept = max_kept
        self._max_active = max_active
        self._active = 0
        self._total = 0
        self._latest_id: Optional[str] = None

    def create(self, kind: str, topic: str, agents: List[str], timeout: int) -> Optional[Dict[str, Any]]:
        with self._lock:
            if self._active >= self._max_active:
                return None
            job_id = "job_" + uuid.uuid4().hex[:12]
            now = time.time()
            job: Dict[str, Any] = {
                "job_id": job_id,
                "kind": kind,
                "status": "running",
                "topic": topic,
                "created_at": now,
                "started_at": now,
                "finished_at": None,
                "timeout": timeout,
                "agents": {
                    key: {
                        "label": AGENT_LABELS.get(key, key),
                        "status": "pending",
                        "seconds": None,
                        "chars": 0,
                        "error": "",
                    }
                    for key in agents
                },
                "answers": {},
                "errors": {},
                "minutes": {"status": "pending", "path": "", "markdown": ""},
            }
            self._active += 1
            self._total += 1
            self._jobs[job_id] = job
            self._latest_id = job_id
            return job

    def mark_running(self, job_id: str, key: str) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return
            agent = job["agents"].get(key)
            if agent and agent["status"] == "pending":
                agent["status"] = "running"

    def finish_agent(self, job_id: str, key: str, status: str, output: str,
                     error: str, seconds: float) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return
            agent = job["agents"].get(key)
            if not agent:
                return
            text = output or ""
            if len(text) > MAX_OUTPUT_CHARS:
                text = text[:MAX_OUTPUT_CHARS] + f"\n\n…(이하 생략, 원문 {len(output):,}자)"
            agent["status"] = status
            agent["seconds"] = round(float(seconds or 0.0), 1)
            agent["chars"] = len(text)
            if text:
                job["answers"][key] = text
            if status == "ok":
                agent["error"] = ""
            else:
                short = (error or f"status={status}")[:2000]
                agent["error"] = short
                job["errors"][key] = short

    def finish_job(self, job_id: str) -> None:
        with self._lock:
            self._active = max(0, self._active - 1)
            job = self._jobs.get(job_id)
            if job:
                job["status"] = "done"
                job["finished_at"] = time.time()
                self._prune_locked()

    def _prune_locked(self) -> None:
        if len(self._jobs) <= self._max_kept:
            return
        done = sorted(
            (j for j in self._jobs.values() if j["status"] == "done"),
            key=lambda j: j["created_at"],
        )
        overflow = len(self._jobs) - self._max_kept
        for job in done[:overflow]:
            self._jobs.pop(job["job_id"], None)

    def set_minutes(self, job_id: str, status: str, path: str = "", markdown: str = "") -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job:
                job["minutes"] = {"status": status, "path": path, "markdown": markdown}

    def snapshot(self, job_id: str, with_markdown: bool = False) -> Optional[Dict[str, Any]]:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return None
            return self._snapshot_locked(job, with_markdown)

    def latest(self) -> Optional[Dict[str, Any]]:
        with self._lock:
            if not self._latest_id:
                return None
            job = self._jobs.get(self._latest_id)
            return self._snapshot_locked(job) if job else None

    def _snapshot_locked(self, job: Dict[str, Any], with_markdown: bool = False) -> Dict[str, Any]:
        end = job["finished_at"] or time.time()
        minutes = dict(job.get("minutes") or {})
        if not with_markdown:
            minutes.pop("markdown", None)
        return {
            "job_id": job["job_id"],
            "kind": job["kind"],
            "status": job["status"],
            "topic": job["topic"],
            "created_at": iso_kst(job["created_at"]),
            "finished_at": iso_kst(job["finished_at"]),
            "elapsed": round(max(0.0, end - job["started_at"]), 1),
            "timeout": job["timeout"],
            "agents": {k: dict(v) for k, v in job["agents"].items()},
            "answers": dict(job["answers"]),
            "errors": dict(job["errors"]),
            "minutes": minutes,
            "poll": f"/jobs/{job['job_id']}",
        }

    def list_recent(self, limit: int = 20) -> List[Dict[str, Any]]:
        with self._lock:
            jobs = sorted(self._jobs.values(), key=lambda j: j["created_at"], reverse=True)
            out = []
            for job in jobs[:limit]:
                end = job["finished_at"] or time.time()
                out.append({
                    "job_id": job["job_id"],
                    "kind": job["kind"],
                    "status": job["status"],
                    "topic": job["topic"][:120],
                    "created_at": iso_kst(job["created_at"]),
                    "elapsed": round(max(0.0, end - job["started_at"]), 1),
                })
            return out

    def stats(self) -> Dict[str, int]:
        with self._lock:
            return {"active": self._active, "total": self._total, "kept": len(self._jobs)}


# --------------------------------------------------------------------- 작업 실행


def run_agent(job_store: JobStore, job_id: str, key: str, spec: Dict[str, Any],
              prompt: str, timeout: int) -> None:
    """CLI 한 개를 비대화형으로 실행하고 결과를 작업에 기록한다."""
    tmp_path = ""
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as fh:
            fh.write(prompt)
            tmp_path = fh.name
        result = local_council.run_one(key, spec, prompt, tmp_path, timeout)
    except Exception as exc:  # noqa: BLE001 - 어떤 실패든 상태로 남긴다
        job_store.finish_agent(job_id, key, "error", "", f"{type(exc).__name__}: {exc}", 0.0)
        return
    finally:
        if tmp_path:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass

    raw_status = str(result.get("status", "error"))
    status = {"ok": "ok", "timeout": "timeout"}.get(raw_status, "error")
    output = result.get("output", "") or ""
    error = result.get("error", "") or ""
    if status != "ok" and not error:
        error = f"status={raw_status}"
    job_store.finish_agent(job_id, key, status, output, error, result.get("seconds", 0.0))


def finalize_minutes(server: "OfficeBridgeServer", job_id: str) -> None:
    """회의가 끝난 뒤 회의록을 docs/01-meeting-notes/ 에 남기고 작업에 기록한다."""
    snap = server.jobs.snapshot(job_id)
    if not snap:
        return
    if not server.save_minutes_enabled:
        server.jobs.set_minutes(job_id, "skipped")
        server.add_timeline("system", "회의록 자동 저장 꺼짐(--no-minutes)", agent="mungchi")
        return
    results = []
    for key, agent in snap.get("agents", {}).items():
        results.append({
            "key": key,
            "label": agent.get("label", key),
            "status": agent.get("status", "error"),
            "output": snap.get("answers", {}).get(key, ""),
            "error": agent.get("error", ""),
            "seconds": agent.get("seconds") or 0.0,
        })
    topic = snap.get("topic") or "PC 4대장 회의"
    try:
        path = local_council.write_minutes(
            topic, results, REPO_ROOT / "docs" / "01-meeting-notes",
            local_council.slugify(topic), [],
            "PC 로컬 CLI 4종 · 오픈라우터 과금 0원 · 뭉치 브리지",
        )
        markdown = path.read_text(encoding="utf-8")
        try:
            rel = path.relative_to(REPO_ROOT).as_posix()
        except ValueError:
            rel = str(path)
        server.jobs.set_minutes(job_id, "saved", rel, markdown)
        server.add_timeline("system", f"회의록 저장 · {Path(rel).name}", agent="mungchi")
    except Exception as exc:  # noqa: BLE001 - 저장 실패해도 답변은 남긴다
        server.jobs.set_minutes(job_id, "failed")
        server.add_timeline("system", f"회의록 저장 실패 · {type(exc).__name__}: {exc}", agent="mungchi")


def run_job(server: "OfficeBridgeServer", job: Dict[str, Any],
            prompts: Dict[str, str]) -> None:
    """작업 하나(에이전트 1~4명)를 병렬 실행한다."""
    job_id = job["job_id"]
    keys = list(job["agents"].keys())
    server.add_timeline("job", f"회의 시작 · {job['topic'][:80]}", agent="mungchi")
    try:
        with ThreadPoolExecutor(max_workers=len(keys)) as pool:
            futures = {}
            for key in keys:
                server.jobs.mark_running(job_id, key)
                futures[key] = pool.submit(
                    run_agent, server.jobs, job_id, key,
                    server.presets[key], prompts[key], job["timeout"],
                )
            for key, future in futures.items():
                try:
                    future.result()
                except Exception as exc:  # noqa: BLE001
                    server.jobs.finish_agent(job_id, key, "error", "",
                                             f"{type(exc).__name__}: {exc}", 0.0)
    finally:
        snap = server.jobs.snapshot(job_id) or {}
        agents = snap.get("agents", {})
        ok_count = sum(1 for a in agents.values() if a.get("status") == "ok")
        for key, agent in agents.items():
            status = agent.get("status")
            label = AGENT_LABELS.get(key, key)
            if status == "ok":
                server.add_timeline("agent", f"{label} 답변 도착 · {agent.get('seconds')}초 · "
                                             f"{agent.get('chars'):,}자", agent=key)
            else:
                server.add_timeline("agent", f"{label} {status} · {agent.get('error', '')[:100]}",
                                    agent=key)
        server.add_timeline("done", f"회의 종료 · 성공 {ok_count}/{len(agents)} · "
                                    f"{snap.get('elapsed', 0)}초", agent="mungchi")
        finalize_minutes(server, job_id)
        server.jobs.finish_job(job_id)
        emit(f"[{clock_kst()}] {job_id} 완료 · 성공 {ok_count}/{len(agents)} · {snap.get('elapsed', 0)}s")


# --------------------------------------------------------------------- 서버


class OfficeBridgeServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address: Tuple[str, int], handler, *, token: str,
                 presets: Dict[str, Dict[str, Any]], token_file: Optional[Path],
                 tunnel_file: Optional[Path], state_file: Optional[Path],
                 save_minutes_enabled: bool = True) -> None:
        super().__init__(address, handler)
        self.token = token
        self.presets = presets
        self.token_file = token_file
        self.tunnel_file = tunnel_file
        self.state_file = state_file
        self.save_minutes_enabled = save_minutes_enabled
        self.jobs = JobStore()
        self.started_at = time.time()

        self._lock = threading.Lock()
        self._timeline: List[Dict[str, Any]] = []
        self._inbox: List[Dict[str, Any]] = []
        self._replies: List[Dict[str, Any]] = []
        self._health_lock = threading.Lock()
        self._health_cache: Tuple[float, Optional[Dict[str, Any]]] = (0.0, None)
        self._auth_lock = threading.Lock()
        self._auth_fail: Dict[str, List[float]] = {}
        self._load_state()

    # -- 타임라인 ---------------------------------------------------------
    def add_timeline(self, kind: str, text: str, agent: str = "") -> None:
        entry = {"at": iso_kst(time.time()), "clock": clock_kst(), "kind": kind,
                 "agent": agent, "text": text}
        with self._lock:
            self._timeline.append(entry)
            if len(self._timeline) > MAX_TIMELINE:
                del self._timeline[:-MAX_TIMELINE]

    def timeline_tail(self, limit: int = 40) -> List[Dict[str, Any]]:
        with self._lock:
            return [dict(item) for item in self._timeline[-limit:]]

    # -- 상태 저장(받은편지함·답장) ---------------------------------------
    def _load_state(self) -> None:
        if not self.state_file or not self.state_file.is_file():
            return
        try:
            data = json.loads(self.state_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        inbox = data.get("inbox")
        replies = data.get("replies")
        if isinstance(inbox, list):
            self._inbox = [m for m in inbox if isinstance(m, dict) and m.get("text")][-MAX_INBOX:]
        if isinstance(replies, list):
            self._replies = [r for r in replies if isinstance(r, dict) and r.get("text")][-MAX_REPLIES:]

    def _save_state_locked(self) -> None:
        if not self.state_file:
            return
        payload = {"inbox": self._inbox[-MAX_INBOX:], "replies": self._replies[-MAX_REPLIES:]}
        try:
            write_private_text(self.state_file, json.dumps(payload, ensure_ascii=False, indent=1))
        except OSError as exc:
            emit(f"[warn] 상태 저장 실패: {exc}")

    # -- 받은편지함 -------------------------------------------------------
    def add_inbox(self, text: str) -> Dict[str, Any]:
        message = {
            "id": "msg_" + uuid.uuid4().hex[:10],
            "text": text,
            "created_at": iso_kst(time.time()),
            "clock": clock_kst(),
            "read_at": None,
        }
        with self._lock:
            self._inbox.append(message)
            if len(self._inbox) > MAX_INBOX:
                del self._inbox[:-MAX_INBOX]
            self._save_state_locked()
        self.add_timeline("inbox", f"PC 메모 · {text[:80]}", agent="mungchi")
        return dict(message)

    def list_inbox(self, unread_only: bool = False, limit: int = 50) -> List[Dict[str, Any]]:
        with self._lock:
            items = [dict(m) for m in self._inbox if not unread_only or not m.get("read_at")]
        return items[-limit:]

    def ack_inbox(self, ids: Optional[List[str]] = None) -> int:
        now = iso_kst(time.time())
        changed = 0
        with self._lock:
            for message in self._inbox:
                if ids is not None and message["id"] not in ids:
                    continue
                if not message.get("read_at"):
                    message["read_at"] = now
                    changed += 1
            self._save_state_locked()
        if changed:
            self.add_timeline("inbox", f"뭉치가 PC 메모 {changed}건 확인", agent="mungchi")
        return changed

    def add_reply(self, text: str) -> Dict[str, Any]:
        reply = {
            "id": "rep_" + uuid.uuid4().hex[:10],
            "text": text,
            "created_at": iso_kst(time.time()),
            "clock": clock_kst(),
        }
        with self._lock:
            self._replies.append(reply)
            if len(self._replies) > MAX_REPLIES:
                del self._replies[:-MAX_REPLIES]
            self._save_state_locked()
        self.add_timeline("reply", f"뭉치 답장 · {text[:80]}", agent="mungchi")
        return dict(reply)

    def list_replies(self, limit: int = 20) -> List[Dict[str, Any]]:
        with self._lock:
            return [dict(r) for r in self._replies[-limit:]]

    # -- 터널 주소 -------------------------------------------------------
    def tunnel_url(self) -> str:
        if not self.tunnel_file or not self.tunnel_file.is_file():
            return ""
        try:
            lines = [line.strip() for line in
                     self.tunnel_file.read_text(encoding="utf-8", errors="replace").splitlines()
                     if line.strip()]
        except OSError:
            return ""
        for line in reversed(lines):
            if "trycloudflare.com" in line:
                return line
        return lines[-1] if lines else ""

    # -- CLI 상태 --------------------------------------------------------
    def cli_status(self, force: bool = False) -> Dict[str, Dict[str, Any]]:
        with self._health_lock:
            at, cached = self._health_cache
            if cached is not None and not force and time.time() - at < HEALTH_CACHE_SECONDS:
                return cached

        def probe(key: str) -> Tuple[str, Dict[str, Any]]:
            spec = self.presets[key]
            exe, version = local_council.version_of(spec)
            return key, {"installed": bool(exe), "path": exe or "", "version": version or ""}

        keys = [k for k in AGENT_ORDER if k in self.presets]
        result: Dict[str, Dict[str, Any]] = {}
        if keys:
            with ThreadPoolExecutor(max_workers=len(keys)) as pool:
                for key, info in pool.map(probe, keys):
                    result[key] = info
        with self._health_lock:
            self._health_cache = (time.time(), result)
        return result

    # -- 인증 실패 스로틀 -------------------------------------------------
    def note_auth_failure(self, ip: str) -> None:
        now = time.time()
        with self._auth_lock:
            hits = [t for t in self._auth_fail.get(ip, []) if now - t < AUTH_FAIL_WINDOW]
            hits.append(now)
            self._auth_fail[ip] = hits

    def auth_blocked(self, ip: str) -> bool:
        now = time.time()
        with self._auth_lock:
            hits = [t for t in self._auth_fail.get(ip, []) if now - t < AUTH_FAIL_WINDOW]
            self._auth_fail[ip] = hits
            return len(hits) >= AUTH_FAIL_LIMIT

    # -- 라이브 뷰 -------------------------------------------------------
    def live_payload(self) -> Dict[str, Any]:
        job = self.jobs.latest()
        agents: Dict[str, Dict[str, Any]] = {}
        now = time.time()
        for key in AGENT_ORDER:
            entry = {
                "label": AGENT_LABELS.get(key, key),
                "state": "idle",
                "status": "idle",
                "seconds": None,
                "chars": 0,
                "bubble": "",
                "topic": "",
            }
            if job:
                info = job["agents"].get(key)
                if info:
                    status = info.get("status")
                    if status in ("pending", "running"):
                        entry.update(state="working", status=status)
                    elif status in ("ok", "error", "timeout"):
                        finished = job.get("finished_at")
                        fresh = finished and (now - _parse_iso(finished)) < DONE_HOLD_SECONDS
                        entry.update(state="done" if fresh else "idle", status=status,
                                     seconds=info.get("seconds"), chars=info.get("chars", 0))
                        answer = (job.get("answers", {}).get(key) or "").strip()
                        if status == "ok":
                            entry["bubble"] = _first_line(answer, 90)
                        else:
                            entry["bubble"] = (info.get("error") or status)[:80]
                        entry["topic"] = job.get("topic", "")
            agents[key] = entry
        pending = sum(1 for m in self._inbox if not m.get("read_at"))
        return {
            "ok": True,
            "now": iso_kst(now),
            "clock": clock_kst(now),
            "server": {"uptime": round(now - self.started_at, 1), **self.jobs.stats()},
            "tunnel_url": self.tunnel_url(),
            "job": job,
            "agents": agents,
            "timeline": self.timeline_tail(40),
            "inbox": {"pending": pending, "items": self.list_inbox(False, 30)},
            "replies": self.list_replies(20),
        }


def _parse_iso(text: str) -> float:
    try:
        return datetime.fromisoformat(text).timestamp()
    except (TypeError, ValueError):
        return 0.0


def _first_line(text: str, limit: int) -> str:
    for line in (text or "").splitlines():
        line = line.strip().lstrip("#-*• ").strip()
        if line:
            return line[:limit]
    return ""


# --------------------------------------------------------------------- HTTP 핸들러


class BridgeHandler(BaseHTTPRequestHandler):
    server_version = "MungchiOfficeBridge/1.0"
    protocol_version = "HTTP/1.1"

    # -- 로깅 -------------------------------------------------------------
    def log_message(self, fmt: str, *args: Any) -> None:
        try:
            sys.stderr.write("[%s] %s %s\n" % (clock_kst(), self.address_string(), fmt % args))
        except Exception:  # noqa: BLE001
            pass

    # -- 라우팅 -----------------------------------------------------------
    def do_GET(self) -> None:  # noqa: N802
        self._dispatch("GET")

    def do_POST(self) -> None:  # noqa: N802
        self._dispatch("POST")

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(HTTPStatus.NO_CONTENT)
        self.send_header("Allow", "GET, POST, OPTIONS")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _dispatch(self, method: str) -> None:
        self._body_read = False
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        query = parse_qs(parsed.query)
        try:
            if path == "/health":
                self._send_json(HTTPStatus.OK, self._health_payload())
                return
            if path == "/favicon.ico":
                self._send_empty(HTTPStatus.NO_CONTENT)
                return
            if path in ("/", "/index.html"):
                self._serve_ui()
                return

            if not self._require_token():
                return

            if method == "GET":
                if path == "/":
                    self._send_json(HTTPStatus.OK, self._info_payload())
                elif path == "/jobs":
                    self._send_json(HTTPStatus.OK, {"ok": True, "jobs": self.server.jobs.list_recent()})
                elif path.startswith("/jobs/"):
                    self._send_job(path[len("/jobs/"):])
                elif path == "/api/live":
                    self._send_json(HTTPStatus.OK, self.server.live_payload())
                elif path == "/api/inbox":
                    unread = str((query.get("unread") or ["0"])[0]).lower() in ("1", "true", "yes")
                    items = self.server.list_inbox(unread_only=unread)
                    self._send_json(HTTPStatus.OK, {"ok": True, "unread_only": unread,
                                                    "count": len(items), "items": items})
                else:
                    self._not_found()
            else:
                if path == "/run":
                    self._handle_run()
                elif path == "/exec":
                    self._handle_exec()
                elif path == "/api/local-run":
                    self._handle_local_run()
                elif path == "/api/inbox":
                    self._handle_inbox_post()
                elif path == "/api/inbox/ack":
                    self._handle_inbox_ack()
                elif path == "/api/mungchi-reply":
                    self._handle_reply()
                else:
                    self._not_found()
        except BrokenPipeError:
            self.close_connection = True
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR,
                            {"ok": False, "error": "server_error",
                             "detail": "서버 내부 오류가 났습니다. 콘솔 로그를 확인하세요."})

    # -- 응답 -------------------------------------------------------------
    def _send_json(self, code: int, payload: Dict[str, Any],
                   extra: Optional[Dict[str, str]] = None) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(int(code))
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if self.close_connection:
            self.send_header("Connection", "close")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True

    def _send_empty(self, code: int) -> None:
        self.send_response(int(code))
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _not_found(self) -> None:
        if self.command == "POST" and not self._body_read:
            self.close_connection = True
        self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "not_found",
                                               "detail": "그런 주소는 없습니다."})

    def _bad_request(self, error: str, detail: str) -> None:
        if self.command == "POST" and not self._body_read:
            self.close_connection = True
        self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": error, "detail": detail})

    def _busy(self) -> None:
        self._send_json(HTTPStatus.TOO_MANY_REQUESTS,
                        {"ok": False, "error": "busy",
                         "detail": f"동시에 돌릴 수 있는 회의가 {MAX_ACTIVE_JOBS}개입니다. 잠시 뒤 다시 시도하세요."},
                        {"Retry-After": "10"})

    # -- 로컬/인증 ---------------------------------------------------------
    def _is_local_request(self) -> bool:
        ip = (self.client_address[0] if self.client_address else "") or ""
        if ip not in ("127.0.0.1", "::1", "::ffff:127.0.0.1"):
            return False
        for header in PROXY_HEADERS:
            if self.headers.get(header):
                return False
        host = (self.headers.get("Host") or "").strip().lower()
        if not host:
            return False
        if host.startswith("["):
            hostname = host[1:host.find("]")] if "]" in host else host
        else:
            hostname = host.split(":")[0]
        return hostname in LOCAL_HOSTNAMES

    def _bearer_ok(self) -> bool:
        header = self.headers.get("Authorization") or ""
        parts = header.split(None, 1)
        if len(parts) != 2 or parts[0].lower() != "bearer":
            return False
        return same_token(parts[1].strip(), self.server.token)

    def _require_token(self) -> bool:
        if self._bearer_ok():
            return True
        if self._is_local_request():
            return True
        ip = self.client_address[0] if self.client_address else "?"
        if self.server.auth_blocked(ip):
            self.close_connection = True
            self._send_json(HTTPStatus.TOO_MANY_REQUESTS,
                            {"ok": False, "error": "too_many_auth_failures",
                             "detail": "토큰 실패가 너무 많습니다. 1분 뒤 다시 시도하세요."},
                            {"Retry-After": "60"})
            return False
        self.server.note_auth_failure(ip)
        self.close_connection = True
        self._send_json(HTTPStatus.UNAUTHORIZED,
                        {"ok": False, "error": "unauthorized",
                         "detail": "Authorization: Bearer <token> 헤더가 필요합니다."},
                        {"WWW-Authenticate": "Bearer"})
        return False

    # -- 본문 -------------------------------------------------------------
    def _read_json(self) -> Optional[Dict[str, Any]]:
        raw_length = self.headers.get("Content-Length")
        if raw_length is None:
            self._bad_request("length_required", "Content-Length 헤더가 필요합니다.")
            return None
        try:
            length = int(raw_length)
        except ValueError:
            self._bad_request("bad_length", "Content-Length 가 숫자가 아닙니다.")
            return None
        if length <= 0:
            self._bad_request("empty_body", "JSON 본문을 보내 주세요.")
            return None
        if length > MAX_BODY_BYTES:
            self.close_connection = True
            self._send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                            {"ok": False, "error": "body_too_large",
                             "detail": f"본문은 {MAX_BODY_BYTES:,}바이트 이하여야 합니다."})
            return None
        body = self.rfile.read(length)
        self._body_read = True
        try:
            data = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            self._bad_request("bad_json", "본문이 올바른 JSON 이 아닙니다.")
            return None
        if not isinstance(data, dict):
            self._bad_request("bad_json", "JSON 객체를 보내 주세요.")
            return None
        return data

    # -- GET 처리 ---------------------------------------------------------
    def _health_payload(self) -> Dict[str, Any]:
        clis = self.server.cli_status()
        return {
            "ok": True,
            "service": SERVICE_NAME,
            "version": SERVICE_VERSION,
            "time_kst": iso_kst(time.time()),
            "uptime_seconds": round(time.time() - self.server.started_at, 1),
            "cache_seconds": HEALTH_CACHE_SECONDS,
            "agents": AGENT_ORDER,
            "timeout_default": DEFAULT_TIMEOUT,
            "clis": clis,
            "installed": sum(1 for info in clis.values() if info.get("installed")),
        }

    def _info_payload(self) -> Dict[str, Any]:
        return {
            "ok": True,
            "service": SERVICE_NAME,
            "version": SERVICE_VERSION,
            "endpoints": {
                "GET /health": "상태 + 4개 CLI 설치 여부 (토큰 불필요)",
                "GET /": "PC 대시보드 (로컬 브라우저용)",
                "POST /run": "4대장 회의 시작 → 202 + job_id",
                "GET /jobs/<job_id>": "진행 상태·답변",
                "GET /jobs": "최근 작업 목록",
                "POST /exec": "특정 CLI 1명에게 단일 프롬프트",
                "GET /api/live": "대시보드용 실시간 상태",
                "GET /api/inbox?unread=1": "PC에서 남긴 메모",
                "POST /api/inbox/ack": "읽음 처리 (ids 또는 all)",
                "POST /api/mungchi-reply": "PC 화면에 뭉치 답장 말풍선",
                "POST /api/local-run": "로컬 UI에서 4대장 즉시 실행",
            },
            "agents": AGENT_ORDER,
        }

    def _send_job(self, job_id: str) -> None:
        snapshot = self.server.jobs.snapshot(job_id.strip(), with_markdown=True)
        if snapshot is None:
            self._send_json(HTTPStatus.NOT_FOUND,
                            {"ok": False, "error": "job_not_found", "job_id": job_id})
            return
        self._send_json(HTTPStatus.OK, {"ok": True, **snapshot})

    # -- 대시보드 ---------------------------------------------------------
    def _serve_ui(self) -> None:
        local = self._is_local_request()
        ui_path = SCRIPTS_DIR / UI_FILE_NAME
        try:
            html = ui_path.read_text(encoding="utf-8")
        except OSError:
            html = FALLBACK_UI
        config = {
            "local": local,
            "version": SERVICE_VERSION,
            "port": self.server.server_address[1],
            "tunnel_url": self.server.tunnel_url(),
            "agents": AGENT_ORDER,
            "labels": {k: AGENT_LABELS.get(k, k) for k in AGENT_ORDER},
        }
        if local:
            config["token"] = self.server.token
        inject = "<script>window.OFFICE_CONFIG = %s;</script>" % json.dumps(
            config, ensure_ascii=False).replace("</", "<\\/")
        html = html.replace("<!--OFFICE_CONFIG-->", inject)
        body = html.encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True

    # -- POST 처리 --------------------------------------------------------
    def _start_job(self, kind: str, topic: str, agents: List[str], timeout: int,
                   prompts: Dict[str, str], via: str) -> None:
        job = self.server.jobs.create(kind, topic, agents, timeout)
        if job is None:
            self._busy()
            return
        self.server.add_timeline("job", f"{kind} 요청({via}) · {topic[:80]}", agent="mungchi")
        threading.Thread(target=run_job, args=(self.server, job, prompts), daemon=True).start()
        emit(f"[{clock_kst()}] {job['job_id']} 시작 · {', '.join(agents)} · {timeout}s · {via}")
        self._send_json(HTTPStatus.ACCEPTED, {
            "ok": True,
            "job_id": job["job_id"],
            "status": "running",
            "kind": kind,
            "agents": agents,
            "timeout": timeout,
            "topic": topic,
            "poll": f"/jobs/{job['job_id']}",
            "created_at": iso_kst(job["created_at"]),
        })

    def _handle_run(self) -> None:
        data = self._read_json()
        if data is None:
            return
        topic = data.get("topic")
        if not isinstance(topic, str) or not topic.strip():
            self._bad_request("topic_required", "'topic' 에 회의 안건을 넣어 주세요.")
            return
        if len(topic) > MAX_TOPIC_CHARS:
            self._bad_request("topic_too_long", f"안건은 {MAX_TOPIC_CHARS:,}자 이하여야 합니다.")
            return
        context = data.get("context") or ""
        if not isinstance(context, str):
            self._bad_request("bad_context", "'context' 는 문자열이어야 합니다.")
            return
        if len(context) > MAX_CONTEXT_CHARS:
            self._bad_request("context_too_long", f"참고 자료는 {MAX_CONTEXT_CHARS:,}자 이하여야 합니다.")
            return
        agents, err = validate_agents(data.get("agents"))
        if err:
            self._bad_request("bad_agents", err)
            return
        timeout, err = validate_timeout(data.get("timeout"))
        if err:
            self._bad_request("bad_timeout", err)
            return
        prompt = build_council_prompt(topic, context)
        if len(prompt) > MAX_PROMPT_CHARS:
            self._bad_request("prompt_too_long",
                              f"안건+참고 자료가 너무 깁니다({len(prompt):,}자). "
                              f"합쳐서 {MAX_PROMPT_CHARS:,}자 이하로 줄여 주세요.")
            return
        self._start_job("run", topic.strip(), agents, timeout,
                        {key: prompt for key in agents}, "external")

    def _handle_exec(self) -> None:
        data = self._read_json()
        if data is None:
            return
        agent = data.get("agent")
        if not isinstance(agent, str) or agent.strip().lower() not in local_council.CLI_PRESETS:
            self._bad_request("bad_agent",
                              f"'agent' 는 {', '.join(AGENT_ORDER)} 중 하나여야 합니다.")
            return
        key = agent.strip().lower()
        prompt = data.get("prompt")
        if not isinstance(prompt, str) or not prompt.strip():
            self._bad_request("prompt_required", "'prompt' 에 지시문을 넣어 주세요.")
            return
        if len(prompt) > MAX_PROMPT_CHARS:
            self._bad_request("prompt_too_long", f"프롬프트는 {MAX_PROMPT_CHARS:,}자 이하여야 합니다.")
            return
        timeout, err = validate_timeout(data.get("timeout"))
        if err:
            self._bad_request("bad_timeout", err)
            return
        topic = str(data.get("topic") or prompt.strip())[:200]
        self._start_job("exec", topic, [key], timeout, {key: prompt.strip()}, "external")

    def _handle_local_run(self) -> None:
        if not self._is_local_request() and not self._bearer_ok():
            self.close_connection = True
            self._send_json(HTTPStatus.FORBIDDEN,
                            {"ok": False, "error": "local_only",
                             "detail": "이 버튼은 PC(127.0.0.1/localhost)에서 연 화면에서만 동작합니다."})
            return
        data = self._read_json()
        if data is None:
            return
        topic = data.get("topic")
        if not isinstance(topic, str) or not topic.strip():
            self._bad_request("topic_required", "무엇을 물어볼지 적어 주세요.")
            return
        if len(topic) > MAX_TOPIC_CHARS:
            self._bad_request("topic_too_long", f"안건은 {MAX_TOPIC_CHARS:,}자 이하여야 합니다.")
            return
        agents, err = validate_agents(data.get("agents"))
        if err:
            self._bad_request("bad_agents", err)
            return
        timeout, err = validate_timeout(data.get("timeout"))
        if err:
            self._bad_request("bad_timeout", err)
            return
        context = data.get("context") or ""
        if not isinstance(context, str):
            context = ""
        prompt = build_council_prompt(topic, context)
        self._start_job("local-run", topic.strip(), agents, timeout,
                        {key: prompt for key in agents}, "local-ui")

    def _handle_inbox_post(self) -> None:
        if not self._is_local_request() and not self._bearer_ok():
            self.close_connection = True
            self._send_json(HTTPStatus.FORBIDDEN,
                            {"ok": False, "error": "local_only",
                             "detail": "메모 남기기는 PC 화면에서만 됩니다."})
            return
        data = self._read_json()
        if data is None:
            return
        text = data.get("text") or data.get("message")
        if not isinstance(text, str) or not text.strip():
            self._bad_request("text_required", "남길 메모 내용을 적어 주세요.")
            return
        if len(text) > 8000:
            self._bad_request("text_too_long", "메모는 8,000자 이하여야 합니다.")
            return
        message = self.server.add_inbox(text.strip())
        self._send_json(HTTPStatus.CREATED, {"ok": True, "message": message,
                                             "pending": sum(
                                                 1 for m in self.server.list_inbox(True))})

    def _handle_inbox_ack(self) -> None:
        data = self._read_json()
        if data is None:
            return
        raw = data.get("ids")
        mark_all = bool(data.get("all")) or raw in (None, [], "all")
        ids: Optional[List[str]] = None
        if not mark_all:
            if isinstance(raw, str):
                ids = [raw]
            elif isinstance(raw, list):
                ids = [str(item) for item in raw]
            else:
                self._bad_request("bad_ids", "'ids' 는 문자열 배열이거나 all:true 여야 합니다.")
                return
        changed = self.server.ack_inbox(None if mark_all else ids)
        self._send_json(HTTPStatus.OK, {"ok": True, "acked": changed,
                                        "pending": sum(1 for m in self.server.list_inbox(True))})

    def _handle_reply(self) -> None:
        data = self._read_json()
        if data is None:
            return
        text = data.get("text") or data.get("message")
        if not isinstance(text, str) or not text.strip():
            self._bad_request("text_required", "답장 내용을 넣어 주세요.")
            return
        if len(text) > 8000:
            self._bad_request("text_too_long", "답장은 8,000자 이하여야 합니다.")
            return
        reply = self.server.add_reply(text.strip())
        self._send_json(HTTPStatus.CREATED, {"ok": True, "reply": reply})


FALLBACK_UI = """<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><title>뭉치 PC 협업 사무실</title></head>
<body style="font-family:sans-serif;background:#0b1020;color:#e8f0ff;padding:40px">
<h1>뭉치 PC 협업 사무실 브리지</h1>
<p>대시보드 파일(<code>scripts/pc_office_ui.html</code>)을 찾지 못했습니다. 서버는 정상 동작 중입니다.</p>
<p>API: <code>GET /health</code> · <code>POST /run</code> · <code>GET /jobs/&lt;id&gt;</code></p>
</body></html>
"""


# --------------------------------------------------------------------- main


def print_banner(server: OfficeBridgeServer, host: str, port: int,
                 token: str, token_file: Optional[Path], tunnel_file: Optional[ Path]) -> None:
    clis = server.cli_status()
    line = "=" * 68
    emit()
    emit(line)
    emit("   뭉치 PC 협업 사무실 브리지  v" + SERVICE_VERSION)
    emit(line)
    emit(f"   주소(로컬) : http://127.0.0.1:{port}" if host in ("127.0.0.1", "0.0.0.0")
         else f"   주소       : http://{host}:{port}")
    emit("   토큰       : " + token)
    if token_file:
        emit(f"   토큰 파일  : {token_file}")
    emit("")
    emit("   CLI      상태   버전 / 경로")
    emit("   " + "-" * 60)
    for key in AGENT_ORDER:
        info = clis.get(key, {})
        state = "OK " if info.get("installed") else "없음"
        detail = info.get("version") or info.get("path") or "-"
        emit(f"   {key:<8} {state:<6} {detail[:44]}")
    missing = [k for k in AGENT_ORDER if not clis.get(k, {}).get("installed")]
    if missing:
        emit("")
        emit("   [!] 없는 CLI: " + ", ".join(missing))
        emit("       터미널에서 한 번 설치·로그인하면 무과금으로 돕니다.")
    emit("")
    emit("   1) cloudflared 터널을 켜면 https://....trycloudflare.com 주소가 뜹니다.")
    emit("   2) 그 주소와 위 토큰을 뭉치 채팅창에 한 번만 붙여넣으면 끝.")
    emit("   3) PC 화면 대시보드: http://localhost:%d" % port)
    emit("   종료: Ctrl+C")
    emit(line)
    emit()


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="PC의 4대장 CLI를 외부에서 무과금으로 부르는 협업 사무실 브리지 서버",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="예) python scripts/pc_office_server.py --port 8765 --open",
    )
    parser.add_argument("--host", default=os.environ.get("OFFICE_BRIDGE_HOST", DEFAULT_HOST),
                        help=f"바인딩 주소(기본 {DEFAULT_HOST}. 같은 와이파이에서도 열려면 0.0.0.0)")
    parser.add_argument("--port", type=int, default=int(os.environ.get("OFFICE_BRIDGE_PORT", DEFAULT_PORT)),
                        help=f"포트(기본 {DEFAULT_PORT})")
    parser.add_argument("--token", default=os.environ.get("OFFICE_BRIDGE_TOKEN", ""),
                        help="Bearer 토큰 지정(기본: 시작할 때 임의 생성)")
    parser.add_argument("--token-file", default=str(REPO_ROOT / TOKEN_FILE_NAME),
                        help="토큰을 적어 둘 파일(런처가 화면에 같이 띄울 때 사용)")
    parser.add_argument("--no-token-file", action="store_true", help="토큰 파일을 만들지 않는다")
    parser.add_argument("--tunnel-file", default=str(REPO_ROOT / TUNNEL_FILE_NAME),
                        help="cloudflared 터널 주소를 읽어 올 파일")
    parser.add_argument("--state-file", default=str(REPO_ROOT / STATE_FILE_NAME),
                        help="받은편지함·답장을 보관할 파일")
    parser.add_argument("--config", help="CLI 프리셋 오버라이드 JSON (council.config.json)")
    parser.add_argument("--open", action="store_true", help="시작 후 기본 브라우저로 대시보드를 연다")
    parser.add_argument("--no-minutes", action="store_true",
                        help="회의록을 docs/01-meeting-notes/ 에 자동 저장하지 않는다")
    parser.add_argument("--version", action="version", version=f"%(prog)s {SERVICE_VERSION}")
    args = parser.parse_args(argv)

    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except (AttributeError, ValueError):
            pass

    token = (args.token or "").strip() or secrets.token_urlsafe(24)
    if len(token) < 12:
        emit("[warn] 토큰이 짧습니다. 12자 이상을 권장합니다.")

    presets = local_council.load_config(argparse.Namespace(config=args.config))

    token_file = None if args.no_token_file else Path(args.token_file)
    tunnel_file = Path(args.tunnel_file) if args.tunnel_file else None
    state_file = Path(args.state_file) if args.state_file else None

    try:
        server = OfficeBridgeServer((args.host, args.port), BridgeHandler,
                                    token=token, presets=presets,
                                    token_file=token_file, tunnel_file=tunnel_file,
                                    state_file=state_file,
                                    save_minutes_enabled=not args.no_minutes)
    except OSError as exc:
        emit()
        emit(f"[!] {args.host}:{args.port} 에 서버를 열지 못했습니다: {exc}")
        emit("    이미 다른 서버가 그 포트를 쓰고 있다면 --port 8766 처럼 다른 번호로 실행하세요.")
        return 1

    server.add_timeline("system", "브리지 서버 시작", agent="mungchi")
    if token_file:
        try:
            write_private_text(token_file, token + "\n")
        except OSError as exc:
            emit(f"[warn] 토큰 파일을 쓰지 못했습니다: {exc}")
            token_file = None
            server.token_file = None

    print_banner(server, args.host, args.port, token, token_file, tunnel_file)

    if args.open:
        url = f"http://127.0.0.1:{args.port}/"
        threading.Timer(0.8, lambda: _open_browser(url)).start()

    def _raise_interrupt(_signum, _frame):
        raise KeyboardInterrupt

    try:
        signal.signal(signal.SIGTERM, _raise_interrupt)
    except (AttributeError, ValueError, OSError):
        pass

    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        emit("\n[stop] Ctrl+C — 브리지 서버를 종료합니다.")
    finally:
        server.shutdown()
        server.server_close()
        if token_file and token_file.is_file():
            try:
                if token_file.read_text(encoding="utf-8").strip() == token:
                    token_file.unlink()
            except OSError:
                pass
    return 0


def _open_browser(url: str) -> None:
    try:
        webbrowser.open(url)
    except Exception:  # noqa: BLE001
        pass


if __name__ == "__main__":
    sys.exit(main())
