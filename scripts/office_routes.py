"""협업 사무실 브리지의 경로표(라우팅 표).

pc_office_server.BridgeHandler._dispatch 에 길게 늘어서 있던 if/elif 분기를
'표 한 장'으로 옮긴 모듈이다. 표준 라이브러리만 쓴다(외부 패키지 없음).

규칙
- 경로 하나 = Route 한 줄. 어떤 기능(group)에 속하는지, 토큰이 필요한지(public),
  어떤 처리 함수(handler: BridgeHandler 의 메서드 이름)를 부르는지 적는다.
- 매칭 방식은 기존 if/elif 와 똑같이 맞췄다.
  * exact : 경로가 정확히 같을 때
  * prefix: 앞부분이 같을 때, 나머지를 인자 하나로 넘긴다 (예: /jobs/<id>)
  * wrap  : 앞·뒤가 같을 때, 가운데를 인자 하나로 넘긴다 (예: /jobs/<id>/cancel)
- 표 순서가 곧 우선순위다. 앞줄이 먼저 맞으면 뒷줄은 보지 않는다.
"""
from __future__ import annotations

from typing import Dict, List, NamedTuple, Optional, Tuple

ANY = ("GET", "POST")


class Route(NamedTuple):
    methods: Tuple[str, ...]
    kind: str            # "exact" | "prefix" | "wrap"
    pattern: str         # exact/prefix 는 문자열, wrap 은 "앞|뒤"
    handler: str         # BridgeHandler 메서드 이름
    group: str           # 기능 묶음 (문서·테스트용)
    public: bool = False  # True 면 토큰 검사 없이 처리
    with_query: bool = False  # True 면 처리 함수에 query 사전을 마지막 인자로 넘김

    def match(self, method: str, path: str) -> Optional[List[str]]:
        if method not in self.methods:
            return None
        if self.kind == "exact":
            return [] if path == self.pattern else None
        if self.kind == "prefix":
            return [path[len(self.pattern):]] if path.startswith(self.pattern) else None
        if self.kind == "wrap":
            head, tail = self.pattern.split("|", 1)
            # 기존 코드와 같은 슬라이스(겹치는 경우 빈 문자열이 됨)를 그대로 쓴다.
            if path.startswith(head) and path.endswith(tail):
                return [path[len(head):-len(tail)]]
            return None
        raise ValueError(f"알 수 없는 kind: {self.kind}")


# 표 순서 = 기존 _dispatch 의 if/elif 순서 그대로.
ROUTES: Tuple[Route, ...] = (
    # ── 공개(토큰 없음) ─────────────────────────────────────────
    Route(("GET",), "exact", "/ping", "route_ping", "system", public=True),
    Route(ANY, "exact", "/health", "route_health", "system", public=True, with_query=True),
    Route(ANY, "exact", "/favicon.ico", "route_favicon", "system", public=True, with_query=True),
    Route(ANY, "exact", "/", "_serve_ui", "ui", public=True),
    Route(ANY, "exact", "/index.html", "_serve_ui", "ui", public=True),

    # ── 작업(4대장 실행·조회·중단) ───────────────────────────────
    Route(("GET",), "exact", "/jobs", "route_jobs_list", "jobs", with_query=True),
    Route(("GET",), "prefix", "/jobs/", "_send_job", "jobs"),
    Route(ANY, "prefix", "/api/chef", "_handle_chef", "chef", with_query=True),
    Route(("GET",), "exact", "/api/orca", "route_orca", "orca", with_query=True),
    Route(("POST",), "exact", "/api/orca/dispatch", "route_orca_action", "orca", with_query=True),
    Route(("POST",), "exact", "/api/orca/stop", "route_orca_action", "orca", with_query=True),
    Route(("POST",), "exact", "/api/orca/deliver", "route_orca_action", "orca", with_query=True),
    Route(("POST",), "wrap", "/api/approvals/|/decide", "route_phone_decision", "orca"),
    Route(ANY, "exact", "/api/approvals", "route_approvals", "orca", with_query=True),
    Route(("GET",), "exact", "/api/live", "route_live", "jobs", with_query=True),
    Route(("POST",), "exact", "/run", "_handle_run", "jobs"),
    Route(("POST",), "exact", "/exec", "_handle_exec", "jobs"),
    Route(("POST",), "exact", "/api/loop", "_handle_loop", "jobs"),
    Route(("POST",), "exact", "/api/local-run", "_handle_local_run", "jobs"),
    Route(("POST",), "wrap", "/jobs/|/cancel", "route_job_cancel", "jobs"),
    Route(("POST",), "exact", "/api/local-cancel", "_handle_local_cancel", "jobs"),

    # ── 프로젝트 ────────────────────────────────────────────────
    Route(("GET",), "exact", "/api/projects", "route_projects_list", "projects", with_query=True),
    Route(("GET",), "wrap", "/api/projects/|/context", "_send_project_context", "projects", with_query=True),
    Route(("POST",), "exact", "/api/projects", "_handle_project_register", "projects"),

    # ── 받은편지함·뭉치 답장 ─────────────────────────────────────
    Route(("GET",), "exact", "/api/inbox", "route_inbox_list", "inbox", with_query=True),
    Route(("GET",), "prefix", "/api/inbox/file/", "_send_inbox_file", "inbox", with_query=True),
    Route(("POST",), "exact", "/api/inbox", "_handle_inbox_post", "inbox"),
    Route(("POST",), "exact", "/api/inbox/ack", "_handle_inbox_ack", "inbox"),
    Route(("POST",), "exact", "/api/mungchi-reply", "_handle_reply", "inbox"),

    # ── PC 설정(로컬 전용) ───────────────────────────────────────
    Route(("GET",), "exact", "/api/ngrok-config", "_handle_ngrok_config_get", "settings"),
    Route(("POST",), "exact", "/api/ngrok-config", "_handle_ngrok_config", "settings"),
    Route(("GET",), "exact", "/api/desk-relay-config", "_handle_desk_relay_config_get", "settings"),
    Route(("POST",), "exact", "/api/desk-relay-config", "_handle_desk_relay_config", "settings"),
    Route(("POST",), "exact", "/api/self-update", "_handle_self_update", "settings"),
    Route(("POST",), "exact", "/api/shutdown", "_handle_shutdown", "system"),
    Route(("POST",), "exact", "/api/tunnel/restart", "_handle_tunnel_restart", "system"),

    # ── 통합 톡방 ───────────────────────────────────────────────
    Route(("GET",), "exact", "/api/talk/mailbox", "route_talk_mailbox", "talk"),
    Route(("POST",), "exact", "/api/talk/mailbox/sync", "route_talk_mailbox_sync", "talk"),
    Route(("GET",), "exact", "/api/talk/outbox", "route_talk_outbox", "talk"),
    Route(("POST",), "exact", "/api/talk/outbox", "route_talk_outbox_post", "talk"),
    Route(("POST",), "exact", "/api/talk/outbox/done", "route_talk_outbox_done", "talk"),
)


def resolve(method: str, path: str,
            routes: Tuple[Route, ...] = ROUTES) -> Tuple[Optional[Route], List[str]]:
    """(맞는 Route, 경로 인자) 를 돌려준다. 없으면 (None, [])."""
    for route in routes:
        args = route.match(method, path)
        if args is not None:
            return route, args
    return None, []


def table_by_group(routes: Tuple[Route, ...] = ROUTES) -> Dict[str, List[str]]:
    """기능별 경로 목록 — 문서·점검 화면용."""
    out: Dict[str, List[str]] = {}
    for r in routes:
        label = r.pattern.replace("|", "<id>") if r.kind == "wrap" else (
            r.pattern + "<id>" if r.kind == "prefix" else r.pattern)
        out.setdefault(r.group, []).append(f"{'/'.join(r.methods)} {label}")
    return out
