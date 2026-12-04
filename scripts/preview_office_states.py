#!/usr/bin/env python3
"""preview_office_states.py — 야간 방송국 4상태를 브라우저에서 그대로 확인하는 미리보기 서버.

실제 UI(scripts/pc_office_ui.html)를 그대로 서빙하고, `/api/live` 만 합성 작업으로
응답한다. 상태 계산은 운영 코드와 같은 `pc_office_server.build_studio()` 를 쓰므로,
스크린샷이 실제 서버 규칙(4상태·ON AIR 집계·막힘 사유)을 검증한다.

    python scripts/preview_office_states.py --scene running --port 8899
    → http://127.0.0.1:8899/   (1440×900 스크린숏용)

장면: idle / running / done / blocked
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import pc_office_server as bridge  # noqa: E402

SCENES = ("idle", "running", "done", "blocked")
TOPIC = "V2 2단계 '야간 방송국' — 실루엣 4종과 ON AIR 램프를 실전 배치합니다."
PROJECT = {"id": "kdp-coloring-studio", "label": "kdp-coloring-studio",
           "root": "C:/work/kdp-coloring-studio",
           "summary": {"branch": "mungchi/v2-night-studio", "head": "a1b2c3d",
                       "changed_files": 3}}
# 하단 라이브 티커가 여러 줄을 그리는지 확인하려면 기록이 몇 줄 있어야 한다.
TIMELINE = [
    {"ago": 96, "kind": "job", "agent": "mungchi", "text": "4대장에게 지시 — " + TOPIC},
    {"ago": 64, "kind": "agent", "agent": "codex", "text": "코덱스 작업 시작 · 코드/문서 리뷰"},
    {"ago": 38, "kind": "reply", "agent": "mungchi", "text": "뭉치: 반장님, 표지 카피 3안 먼저 올렸습니다."},
    {"ago": 12, "kind": "done", "agent": "grok", "text": "그록 응답 완료 · 52.4s · 283자"},
]


def agent(status: str, *, seconds=None, chars: int = 0, error=None) -> Dict[str, Any]:
    return {"status": status, "seconds": seconds, "chars": chars, "error": error}


def fake_job(scene: str, now: datetime) -> Dict[str, Any] | None:
    """장면별 작업 스냅숏 — build_studio 가 이걸 4상태로 바꾼다."""
    if scene == "idle":
        return None
    if scene == "running":
        return {
            "job_id": "job_night_running", "kind": "run", "status": "running",
            "topic": TOPIC, "project_id": PROJECT["id"], "project_label": PROJECT["label"],
            "elapsed": 47.0, "timeout": 240,
            "agents": {k: agent("running") for k in bridge.AGENT_ORDER},
            "answers": {},
        }
    if scene == "done":
        answers = {
            "codex": "4상태 스키마와 ON AIR 집계를 구현했고 테스트 10건이 통과했습니다.",
            "claude": "레이아웃 좌표표와 상태 콘솔 접근성 규격을 정리했습니다.",
            "gemini": "야간 스튜디오 배경과 5종 실루엣 SVG를 만들었습니다.",
            "grok": "레이어 계약과 엣지 케이스, 결정서 초안을 정리했습니다.",
        }
        return {
            "job_id": "job_night_done", "kind": "run", "status": "done",
            "topic": TOPIC, "project_id": PROJECT["id"], "project_label": PROJECT["label"],
            "elapsed": 188.0, "timeout": 240,
            "agents": {k: agent("ok", seconds=s, chars=len(answers[k]))
                       for k, s in zip(bridge.AGENT_ORDER, (31.2, 20.6, 41.5, 55.0))},
            "answers": answers,
            "finished_at": now.isoformat(timespec="seconds"),
        }
    # blocked — 한 명은 계속 작업, 한 명 시간 초과, 한 명 응답 없음, 한 명 완료
    return {
        "job_id": "job_night_blocked", "kind": "run", "status": "running",
        "topic": TOPIC, "project_id": PROJECT["id"], "project_label": PROJECT["label"],
        "elapsed": 96.0, "timeout": 180,
        "agents": {
            "codex": agent("running"),
            "claude": agent("timeout", seconds=180, error=""),
            "gemini": {},
            "grok": agent("ok", seconds=52.4, chars=283),
        },
        "answers": {"grok": "레이어 계약과 엣지 케이스를 정리했습니다."},
    }


def live_payload(scene: str, now: datetime) -> Dict[str, Any]:
    job = fake_job(scene, now)
    studio = bridge.build_studio(job, now_ts=now.timestamp())
    agents = {}
    for key in bridge.AGENT_ORDER:
        state = studio["agents"][key]["state"]
        agents[key] = {
            "label": bridge.AGENT_LABELS.get(key, key),
            "state": {"idle": "idle", "running": "working",
                      "done": "done", "blocked": "done"}[state],
            "status": {"idle": "idle", "running": "running",
                       "done": "ok", "blocked": "error"}[state],
            "seconds": studio["agents"][key]["seconds"],
            "chars": studio["agents"][key]["chars"],
            "bubble": "", "topic": TOPIC if job else "",
        }
    return {
        "ok": True, "now": now.isoformat(timespec="seconds"),
        "clock": now.strftime("%H:%M:%S"),
        "server": {"uptime": 3600, "active": 1 if job and job["status"] == "running" else 0},
        "tunnel_url": "https://preview.local",
        "project": {"id": PROJECT["id"], "label": PROJECT["label"]},
        "projects": [PROJECT], "default_project_id": PROJECT["id"],
        "jobs": [] if not job else [{
            "job_id": job["job_id"], "status": job["status"],
            "created_at": now.isoformat(timespec="seconds"), "topic": TOPIC,
            "ok_count": sum(1 for a in job["agents"].values() if a.get("status") == "ok"),
            "agent_count": len(job["agents"]),
        }],
        "done_hold_seconds": 120,
        "job": job, "agents": agents, "studio": studio,
        "timeline": [{"at": (now - timedelta(seconds=item["ago"])).isoformat(timespec="seconds"),
                      "clock": (now - timedelta(seconds=item["ago"])).strftime("%H:%M:%S"),
                      "kind": item["kind"], "agent": item["agent"], "text": item["text"]}
                     for item in TIMELINE],
        "inbox": {"pending": 0, "total": 0, "items": []},
        "replies": [],
    }


class PreviewHandler(BaseHTTPRequestHandler):
    scene = "idle"
    server_version = "MungchiNightPreview/1.0"

    def log_message(self, fmt: str, *args: Any) -> None:  # noqa: A003
        pass

    def _json(self, code: int, payload: Dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _ui(self) -> None:
        html = (SCRIPTS_DIR / "pc_office_ui.html").read_text(encoding="utf-8")
        config = {
            "local": True, "version": "2.2.0-night", "port": self.server.server_address[1],
            "tunnel_url": "https://preview.local",
            "agents": list(bridge.AGENT_ORDER),
            "labels": {k: bridge.AGENT_LABELS.get(k, k) for k in bridge.AGENT_ORDER},
            "default_project_id": PROJECT["id"], "projects": [PROJECT],
            "token": "preview-token",
        }
        inject = "<script>window.OFFICE_CONFIG = %s;</script>" % json.dumps(
            config, ensure_ascii=False).replace("</", "<\\/")
        body = html.replace("<!--OFFICE_CONFIG-->", inject).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        path = self.path.split("?")[0].rstrip("/") or "/"
        now = datetime.now(bridge.KST)
        if path in ("/", "/index.html"):
            self._ui()
        elif path == "/health":
            self._json(200, {"ok": True, "agents": list(bridge.AGENT_ORDER), "installed": 4,
                             "missing_list": [], "clis": {}})
        elif path == "/api/live":
            self._json(200, live_payload(self.scene, now))
        elif path == "/api/projects":
            self._json(200, {"ok": True, "default_id": PROJECT["id"], "projects": [PROJECT]})
        elif path.startswith("/api/projects/") and path.endswith("/context"):
            self._json(200, {"ok": True, "total_chars": 10257, "truncated": False,
                             "digest": "night", "sources": [], "collected_at": now.isoformat(),
                             "preview": "AGENTS.md · 최근 커밋 · git status", "summary": PROJECT["summary"]})
        elif path == "/api/inbox":
            self._json(200, {"ok": True, "count": 0, "items": []})
        elif path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
        else:
            self._json(404, {"ok": False, "error": "not_found"})

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        if length:
            self.rfile.read(length)
        self._json(200, {"ok": True, "state": "up_to_date", "message": "미리보기 서버"})


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scene", choices=SCENES, default="idle")
    parser.add_argument("--port", type=int, default=8899)
    args = parser.parse_args()
    PreviewHandler.scene = args.scene
    server = ThreadingHTTPServer(("127.0.0.1", args.port), PreviewHandler)
    print(f"preview {args.scene} → http://127.0.0.1:{args.port}/", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
