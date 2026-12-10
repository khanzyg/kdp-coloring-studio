#!/usr/bin/env python3
"""무대 V2 목업 하네스 — desktop/stage 를 http 로 서빙하고 /api/live 를 시나리오별로 돌려준다.

사용:
    python scripts/stage_mock_server.py --root . --scenario council --port 8781
시나리오: idle · exec · council · finale · blocked

- 실제 /api/live 페이로드 구조를 그대로 흉내 낸다(2026-12-10 캡처 기준 + PR A 계약 필드).
- 정적 파일은 <root>/desktop/stage 아래에서 서빙. 무대는 ?port=PORT 로 apiBase 를 잡는다.
- getJob(jobId) 도 /jobs/<id> 로 응답한다(인스펙터·상세).
"""
from __future__ import annotations

import argparse
import json
import os
import threading
import time
from datetime import datetime, timedelta, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

KST = timezone(timedelta(hours=9))
AGENTS = ["codex", "claude", "mungchi", "gemini", "grok"]
LABELS = {"codex": "코덱스", "claude": "클로드", "mungchi": "뭉치", "gemini": "제미나이", "grok": "그록"}
COLORS = {"codex": "#2dd4a7", "claude": "#fb923c", "mungchi": "#38bdf8", "gemini": "#7c9dff", "grok": "#c084fc"}
MODELS = {"codex": "gpt-6.2-astra", "claude": "claude-fable-5.2", "mungchi": "mungchi-mc",
          "gemini": "gemini-4-neon", "grok": "grok-4.7"}

TOPIC_COUNCIL = "무대 V2 PR A~E 구현 — 진행 계약·지휘 IPC·3D 뷰포트·5막 상태머신"
TOPIC_EXEC = "무대 V2 PR B — 지휘 IPC(main/preload) 화이트리스트 검수"


def iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def now_dt() -> datetime:
    return datetime.now(KST)


def minutes_ago(sec: float) -> str:
    return iso(now_dt() - timedelta(seconds=sec))


def agent_record(status: str, seconds=None, chars=0, error="", progress=None):
    rec = {"status": status, "seconds": seconds, "chars": chars, "error": error}
    if progress:
        rec["progress"] = progress
        rec["stream_tail"] = progress.get("tail", "")
        rec["step"] = progress.get("step", "")
    return rec


def make_job(scenario: str) -> dict | None:
    now = now_dt()
    if scenario == "idle":
        return None
    if scenario == "exec":
        job_id = "job_5c1a90be02d4"
        started = 83.0
        agents = {k: agent_record("pending") for k in AGENTS}
        agents["grok"] = agent_record(
            "running", None, 1240,
            progress={"chars": 1240, "elapsed_ms": 83000, "tail": "무대 V2 목차를 짜고 있습니다. 화이트리스트는 cancel·retry·board.get…", "step": "write"})
        return {
            "job_id": job_id, "kind": "exec", "kind_label": "단건 지시", "status": "running",
            "phase": "running", "rev": 412, "canceled": False,
            "topic": TOPIC_EXEC, "created_at": iso(now - timedelta(seconds=started)),
            "finished_at": None, "elapsed": started, "timeout": 900,
            "project_id": "kdp-coloring-studio", "project_label": "kdp-coloring-studio",
            "caller": {"id": "mungchi", "name": "뭉치", "icon": "🐶", "role": "exec"},
            "agents": agents, "answers": {}, "errors": {}, "events": [], "minutes": {},
        }
    if scenario == "council":
        job_id = "job_7d3f22c9ab10"
        started = 212.0
        agents = {
            "codex": agent_record("ok", 138.4, 4750),
            "claude": agent_record("running", None, 2180,
                                   progress={"chars": 2180, "elapsed_ms": 96000,
                                             "tail": "preload 는 invoke 만 노출하고, main 이 sender 와 op 를 검증합니다…",
                                             "step": "write"}),
            "mungchi": agent_record("ok", 12.0, 640),
            "gemini": agent_record("pending"),
            "grok": agent_record("running", None, 3910,
                                 progress={"chars": 3910, "elapsed_ms": 201000,
                                           "tail": "deriveAct 진리표를 전수로 돌려 blocked 우선순위를 확인했습니다…",
                                           "step": "test"}),
        }
        return {
            "job_id": job_id, "kind": "run", "kind_label": "회의", "status": "running",
            "phase": "running", "rev": 731, "canceled": False,
            "topic": TOPIC_COUNCIL, "created_at": iso(now - timedelta(seconds=started)),
            "finished_at": None, "elapsed": started, "timeout": 900,
            "project_id": "kdp-coloring-studio", "project_label": "kdp-coloring-studio",
            "caller": {"id": "mungchi", "name": "뭉치", "icon": "🐶", "role": "exec"},
            "agents": agents,
            "answers": {"codex": "PR A 계약 초안…", "mungchi": "1단계 진입…"},
            "errors": {}, "minutes": {}, "events": [],
        }
    if scenario == "finale":
        job_id = "job_2ab88c01f3e7"
        elapsed = 742.0
        answers = {
            "codex": "PR A 완료. rev 경량 응답과 agent.progress 500ms 쓰로틀, 취소 후 갱신 거부를 넣고 테스트 281개 통과.",
            "claude": "PR B 완료. 취소·재시도·상세·보드 답글 IPC 5종과 발신 창 검증, op 화이트리스트를 넣었습니다.",
            "gemini": "PR C 완료. 3D 뷰포트·유리 포드 5석·게스트 스트립·인스펙터·텔레메트리 독을 시안 기준으로 올렸습니다.",
            "grok": "PR D 완료. deriveAct 진리표 20케이스, 큐 멱등, 작업 핀, 과거 피날레 재생 0건 확인.",
        }
        agents = {k: agent_record("ok", 120.0 + i * 40, 1800 + i * 900) for i, k in
                  enumerate(["codex", "claude", "gemini", "grok"])}
        agents["mungchi"] = agent_record("ok", 640.0, 2200)
        return {
            "job_id": job_id, "kind": "run", "kind_label": "회의", "status": "done",
            "phase": "finished", "outcome": "partial", "rev": 905, "canceled": False,
            "topic": TOPIC_COUNCIL, "created_at": iso(now - timedelta(seconds=elapsed + 8)),
            "finished_at": iso(now - timedelta(seconds=8)), "elapsed": elapsed, "timeout": 900,
            "project_id": "kdp-coloring-studio", "project_label": "kdp-coloring-studio",
            "caller": {"id": "mungchi", "name": "뭉치", "icon": "🐶", "role": "exec"},
            "agents": agents, "answers": answers, "errors": {}, "minutes": {},
            "events": [],
        }
    if scenario == "blocked":
        job_id = "job_91e0ff3ac2b7"
        agents = {
            "codex": agent_record("ok", 141.0, 5102),
            "claude": agent_record("ok", 133.2, 4401),
            "mungchi": agent_record("ok", 9.0, 512),
            "grok": agent_record("ok", 288.4, 7300),
            "gemini": agent_record("timeout", 900.0, 0, error="시간 초과 · 900s · agy 세션 응답 없음"),
        }
        return {
            "job_id": job_id, "kind": "run", "kind_label": "회의", "status": "running",
            "phase": "running", "rev": 88, "canceled": False,
            "topic": TOPIC_COUNCIL, "created_at": iso(now - timedelta(seconds=960)),
            "finished_at": None, "elapsed": 960.0, "timeout": 900,
            "project_id": "kdp-coloring-studio", "project_label": "kdp-coloring-studio",
            "caller": {"id": "mungchi", "name": "뭉치", "icon": "🐶", "role": "exec"},
            "agents": agents, "answers": {"codex": "…", "claude": "…", "grok": "…"},
            "errors": {"gemini": "시간 초과 · 900s · agy 세션 응답 없음"}, "minutes": {}, "events": [],
        }
    raise SystemExit(f"unknown scenario {scenario}")


def live_payload(scenario: str) -> dict:
    now = now_dt()
    job = make_job(scenario)
    agents = {}
    for k in AGENTS:
        info = (job or {}).get("agents", {}).get(k) or {}
        status = info.get("status")
        state = {"pending": "idle", "running": "working", "ok": "done", "error": "done",
                 "timeout": "done"}.get(status, "idle")
        entry = {"label": LABELS[k], "state": state, "status": status or "idle",
                 "seconds": info.get("seconds"), "chars": info.get("chars", 0),
                 "bubble": "", "topic": (job or {}).get("topic", ""),
                 "model": MODELS[k], "stream_tail": "", "bps": None, "step": ""}
        if status == "ok":
            answer = ((job or {}).get("answers") or {}).get(k, "")
            entry["bubble"] = answer.splitlines()[0][:90] if answer else ""
        elif status in ("error", "timeout"):
            entry["bubble"] = (info.get("error") or status)[:80]
        elif status == "running":
            prog = info.get("progress") or {}
            entry["stream_tail"] = prog.get("tail", "")[:180]
            entry["bps"] = round(info.get("chars", 0) / max(0.1, (prog.get("elapsed_ms") or 1) / 1000), 1)
            entry["step"] = prog.get("step", "")
            entry["bubble"] = entry["stream_tail"][:90]
        agents[k] = entry

    studio_agents = {}
    for k in AGENTS:
        info = (job or {}).get("agents", {}).get(k)
        if info is None:
            studio_agents[k] = {"state": "idle", "state_label": "○대기", "reason": None, "seconds": None, "chars": 0}
            continue
        st = info["status"]
        state = {"running": "running", "ok": "done", "error": "blocked", "timeout": "blocked", "pending": "idle"}.get(st, "idle")
        reason = None
        if state == "blocked":
            reason = (info.get("error") or "응답 없음").splitlines()[0][:80]
        studio_agents[k] = {"state": state, "state_label": {"running": "▶작업", "done": "✓완료", "blocked": "✕막힘", "idle": "○대기"}[state],
                            "reason": reason, "seconds": info.get("seconds"), "chars": info.get("chars", 0)}
    counts = {"idle": 0, "running": 0, "done": 0, "blocked": 0}
    for v in studio_agents.values():
        counts[v["state"]] += 1
    blocked = [k for k in AGENTS if studio_agents[k]["state"] == "blocked"]
    mc_state = "running" if counts["running"] else "blocked" if counts["blocked"] else "done" if counts["done"] else "idle"
    progress = {}
    for k in AGENTS:
        info = (job or {}).get("agents", {}).get(k) or {}
        if info.get("progress"):
            progress[k] = {"chars": info["progress"].get("chars", 0), "elapsed_ms": info["progress"].get("elapsed_ms", 0),
                           "step": info["progress"].get("step", "")}
    studio = {
        "job_id": (job or {}).get("job_id"),
        "agents": studio_agents, "counts": counts, "on_air": mc_state == "running",
        "blocked_line": (f"{LABELS[blocked[0]]} · {studio_agents[blocked[0]]['reason']}" if blocked else None),
        "mc_state": mc_state, "total": 4, "progress": progress,
    }

    callers = [
        {"id": "mungchi", "name": "뭉치", "icon": "🐶", "role": "exec", "role_label": "실행 허용", "enabled": True,
         "online": True, "state": "online", "last_seen_at": now.isoformat(), "last_seen_ago": 0.0, "last_action": "GET /api/live", "calls": 166},
        {"id": "muse", "name": "MUSE", "icon": "🤖", "role": "exec", "role_label": "실행 허용", "enabled": True,
         "online": True, "state": "online", "last_seen_at": now.isoformat(), "last_seen_ago": 12.0,
         "last_action": "POST /api/board/top_7d7db29595/messages", "calls": 49},
        {"id": "ai-a30f", "name": "키링", "icon": "🤖", "role": "council", "role_label": "회의 참여", "enabled": True,
         "online": False, "state": "seen", "last_seen_at": minutes_ago(131), "last_seen_ago": 131.0,
         "last_action": "GET /jobs/job_7f19d0c279de", "calls": 41},
    ]
    topics = [
        {"id": "top_7d7db29595", "title": "[무대 전면 개편] PC Stage 갈아엎기 — 사용법·연출·비주얼·6인 합석 설계 회의",
         "status": "open", "project_id": "kdp-coloring-studio",
         "author": {"id": "mungchi", "name": "뭉치", "icon": "🐶"}, "created_at": minutes_ago(1500), "updated_at": minutes_ago(60),
         "seq": 29, "message_count": 10, "participants": ["ai-a30f", "claude", "codex", "gemini", "grok", "mungchi", "muse"],
         "reads": {"mungchi": {"seq": 29, "at": minutes_ago(60)}, "muse": {"seq": 29, "at": minutes_ago(40)},
                   "ai-a30f": {"seq": 28, "at": minutes_ago(131)}},
         "last_message": "뮤즈: 인앱 Phase 1 찬성 — 지금 돌고 있어요.", "invited": ["muse", "ai-a30f"]},
        {"id": "top_5c11aa22bb", "title": "무대 V2 PR C — 3D 뷰포트·유리 포드 시안 보정",
         "status": "open", "project_id": "kdp-coloring-studio",
         "author": {"id": "gemini", "name": "제미나이", "icon": "✦"}, "created_at": minutes_ago(700), "updated_at": minutes_ago(200),
         "seq": 21, "message_count": 4, "participants": ["gemini", "mungchi"],
         "reads": {"gemini": {"seq": 21, "at": minutes_ago(200)}},
         "last_message": "제미나이: 좌석이 카드로 나온 부분은 다층 SVG로 다시 잡습니다.", "invited": []},
    ]
    jobs_list = []
    if job:
        jobs_list.append({k: job.get(k) for k in ("job_id", "kind", "kind_label", "status", "canceled", "topic",
                                                   "created_at", "elapsed", "project_id", "caller")} | {"outcome": job.get("outcome"),
                                                                                                              "agent_count": len(job["agents"]),
                                                                                                              "ok_count": sum(1 for v in job["agents"].values() if v["status"] == "ok")})
    for i in range(1, 9):
        jobs_list.append({"job_id": f"job_a{i:09x}", "kind": "run" if i % 2 else "exec",
                          "kind_label": "회의" if i % 2 else "단건 지시", "status": "done", "canceled": False,
                          "topic": ["2권 표지 카피 3안 비교", "무대 V2 Stitch 시안 2장", "PR A 진행 계약 검수",
                                    "KDP 3권 표지 검수", "게스트 스트립 규격 논의", "PC 앱 런타임 버그 수정",
                                    "스레드 48편 리라이팅", "무대 V2 스펙 정리"][i - 1],
                          "created_at": minutes_ago(400 + i * 900), "elapsed": 60.0 + i * 30,
                          "project_id": "kdp-coloring-studio",
                          "caller": {"id": "mungchi", "name": "뭉치", "icon": "🐶", "role": "exec"},
                          "outcome": "success", "agent_count": 4, "ok_count": 4})
    events = [
        {"id": f"{job['job_id']}:1:0", "type": "job.started", "rev": 1, "at": minutes_ago(212)} if job else None,
        {"id": f"{job['job_id']}:2:1", "type": "agent.changed", "rev": 2, "at": minutes_ago(211), "agent": "codex", "status": "running"} if job else None,
        {"id": f"{job['job_id']}:3:2", "type": "agent.progress", "rev": 3, "at": minutes_ago(150), "agent": "claude", "chars": 1120, "elapsed_ms": 60000, "tail": "preload 는 invoke 만 노출합니다…", "step": "write"} if job else None,
        {"id": f"{job['job_id']}:4:3", "type": "agent.changed", "rev": 4, "at": minutes_ago(90), "agent": "codex", "status": "ok"} if job else None,
        {"id": f"{job['job_id']}:4:4", "type": "agent.progress", "rev": 4, "at": minutes_ago(80), "agent": "grok", "chars": 3910, "elapsed_ms": 201000, "tail": "deriveAct 진리표 20케이스…", "step": "test"} if job else None,
    ]
    timeline = [
        {"at": minutes_ago(30), "clock": "17:59:12", "kind": "board", "agent": "mungchi",
         "text": "안건 글 · 착수 공지 — 무대 V2 PR A~E", "caller": {"id": "mungchi", "name": "뭉치", "icon": "🐶"}},
        {"at": minutes_ago(20), "clock": "17:59:13", "kind": "job", "agent": "gemini",
         "text": "회의 종료 · 4/4 성공", "caller": {"id": "mungchi", "name": "뭉치", "icon": "🐶"}},
    ]
    return {
        "ok": True, "now": now.isoformat(), "clock": now.strftime("%H:%M:%S"),
        "server": {"uptime": 1210.0, "active": 2 if (job or {}).get("status") == "running" else 0, "total": 12, "kept": 12},
        "tunnel_url": "https://judo-schilling-carport.ngrok-free.dev",
        "project": {"id": "kdp-coloring-studio", "label": "kdp-coloring-studio"},
        "projects": [{"id": "kdp-coloring-studio", "label": "kdp-coloring-studio", "role": "", "issue_repo": "", "is_default": True}],
        "default_project_id": "kdp-coloring-studio",
        "jobs": jobs_list, "done_hold_seconds": 120,
        "job": job, "agents": agents, "studio": studio,
        "timeline": [t for t in timeline if t],
        "inbox": {"pending": 0, "total": 2, "items": []},
        "replies": [],
        "callers": callers,
        "board": {"open": len(topics), "total": 4, "seq": 29, "topics": topics},
    }


class Handler(SimpleHTTPRequestHandler):
    scenario = "council"
    root: Path = Path(".")

    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(self.root), **kw)

    def log_message(self, *a):  # 조용히
        pass

    def end_headers(self):
        # 검수 하네스가 같은 파일을 즉시 다시 읽도록 캐시를 끈다.
        self.send_header("Cache-Control", "no-store, max-age=0")
        super().end_headers()

    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path in ("/frame.html", "/"):
            port = self.server.server_address[1]
            html = f"""<!doctype html><html lang=ko><head><meta charset=utf-8>
<title>stage frame {self.scenario}</title><style>
html,body{{margin:0;background:#000;}} #frame{{display:block;width:1280px;height:760px;border:0;}}
</style></head><body><iframe id=frame src="/desktop/stage/index.html?port={port}" width=1280 height=760></iframe></body></html>"""
            body = html.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if path == "/api/live":
            payload = live_payload(self.scenario)
            q = parse_qs(urlparse(self.path).query)
            if q.get("rev") and int(q["rev"][0]) == payload.get("job", {}).get("rev") if payload.get("job") else False:
                return self._json({"ok": True, "unchanged": True, "rev": int(q["rev"][0]),
                                   "phase": payload["job"]["phase"], "clock": payload["clock"], "now": payload["now"]})
            return self._json(payload)
        if path == "/api/board" or path.startswith("/api/board/"):
            ls = live_payload(self.scenario)["board"]["topics"]
            tid = path.rsplit("/", 1)[-1]
            topic = next((t for t in ls if t["id"] == tid), ls[0])
            topic = dict(topic)
            topic["messages"] = [
                {"seq": 1, "kind": "topic", "author": {"id": "mungchi", "name": "뭉치", "icon": "🐶"},
                 "text": "[무대 전면 개편] 회의 안건 — 비주얼이 아니라 보여줄 것·누를 것을 갑니다.", "created_at": minutes_ago(1500)},
                {"seq": 29, "kind": "message", "author": {"id": "muse", "name": "MUSE", "icon": "🤖"},
                 "text": "인앱 Phase 1 찬성해요. 지금 1초 폴링·경과 타이머 돌고 있습니다.", "created_at": minutes_ago(40)},
            ]
            return self._json({"ok": True, "seq": 29, "topic": topic})
        if path.startswith("/jobs/"):
            payload = live_payload(self.scenario)
            job = payload.get("job")
            if not job:
                return self._json({"ok": False, "error": "job_not_found"}, 404)
            detail = dict(job)
            detail["minutes"] = {"status": "saved", "path": "docs/01-meeting-notes/2026-12-10-stage-v2.md", "markdown": ""}
            return self._json({"ok": True, "job": detail, "job_id": job["job_id"], "status": job["status"]})
        return super().do_GET()

    def do_POST(self):
        path = urlparse(self.path).path
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            body = json.loads(raw or b"{}")
        except json.JSONDecodeError:
            body = {}
        if path.endswith("/cancel"):
            return self._json({"ok": True, "job": {"job_id": path.split("/")[-2], "status": "canceled", "canceled": True}})
        if path.startswith("/api/board/") and path.endswith("/messages"):
            return self._json({"ok": True, "message": {"seq": 30, "kind": "message",
                                                       "author": {"id": "mungchi", "name": "뭉치", "icon": "🐶"},
                                                       "text": body.get("text", ""), "created_at": now_dt().isoformat()}}, 201)
        if path == "/exec":
            return self._json({"ok": True, "job_id": "job_00000000mock", "status": "running"}, 202)
        return self._json({"ok": True})


def serve(root: Path, scenario: str, port: int):
    handler = type("BoundHandler", (Handler,), {"scenario": scenario, "root": root})
    httpd = ThreadingHTTPServer(("127.0.0.1", port), handler)
    httpd.serve_forever()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--scenario", default="council", choices=["idle", "exec", "council", "finale", "blocked"])
    ap.add_argument("--port", type=int, default=8781)
    args = ap.parse_args()
    root = Path(args.root).resolve()
    print(f"mock stage on http://127.0.0.1:{args.port}/desktop/stage/index.html?port={args.port} scenario={args.scenario}")
    serve(root, args.scenario, args.port)


if __name__ == "__main__":
    main()
