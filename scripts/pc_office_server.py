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

인증된 실행 권한으로 `POST /exec`에 `{"agent":"gemini", "task_kind":"image", "prompt":"..."}`를
보내면 제미나이 이미지 작업으로 접수한다. API 경로와 비용을 허용하는 기존 승인 범위 내에서
사용하며, 결과는 `GET /jobs/<job_id>`의 `task_kind`와 제미나이 모델·이미지 증빙 필드에서 확인한다.
이미지 작업에는 자동 재시도나 기본 모델 폴백이 없으며, 이 옵션은 일반 실행과 읽기 전용 회의에
적용되지 않는다.

V2 1단계 (2026-12-04)
  · 프로젝트 레지스트리(.office_projects.json) — 회의의 cwd·회의록 저장경로·프롬프트 역할을
    프로젝트 단위로 고른다. 기본은 이 저장소 하나. 등록은 PC 로컬 화면에서만 된다.
  · 자료 미리보기(GET /api/projects/<id>/context?dry=1) — AGENTS.md·최근 커밋·git status·
    (설정 시) 열린 이슈를 몇 자나 붙일지 회의 전에 보여 준다.
  · 받은편지함 이미지 첨부(POST /api/inbox, multipart 또는 base64) — .office_inbox_files/ 에
    저장하고 GET /api/inbox/file/<name> 으로 뭉치가 내려받는다(토큰 필요).

V2 2단계 (2026-12-04)
  · 자체 업데이트(POST /api/self-update, PC 로컬 전용) — 대시보드 상단 `🔄 업데이트` 버튼.
    로컬 수정이 없을 때만 이 저장소에서 `git pull --ff-only` 를 돌리고 결과를 돌려준다.
    파이썬 파일이 바뀌면 재시작 안내, UI HTML 만 바뀌면 새로고침 안내를 준다.
    (런처 scripts/launch_office.py 도 기동 직전에 같은 pull 을 자동으로 한다)

V2 3단계 (2026-12-04)
  · ngrok 무료 고정 도메인 설정(POST /api/ngrok-config, PC 로컬 전용) — {"domain", "authtoken"}
    을 저장소 루트 `.office_ngrok.json` (0600, gitignore) 에 저장한다. 토큰은 응답에 돌려주지 않는다.
    런처가 다음 실행에서 이 파일을 읽어 cloudflared 보다 ngrok 을 먼저 쓴다.
    (cloudflared 가 `invalid UUID length: 0` 로 죽으면 `ssh -R` localhost.run 으로 자동 폴백)

2026-12-05 · 피클 데스크 대리 초안
  · POST/GET /api/desk-relay-config (PC 로컬 전용) — Apps Script 릴레이 주소·키를
    `.office_desk_relay.json`(0600, gitignore)에 저장한다. 키 값은 마스킹해서만 돌려준다.
    런처가 이 설정을 보고 `desk_proxy_worker.py`(코덱스 read-only 대리 초안)를 함께 띄운다.

2026-12-05 · 작업 중단
  · POST /jobs/<job_id>/cancel (별집 POST /api/local-cancel) — 실행 중인 4대장/단건 작업을
    즉시 멈춘다. job 마다 cancel_event 를 두고, 실행 중인 자식 프로세스 핸들을 job_id 로 모아
    두었다가 프로세스 트리째 종료한다(Windows `taskkill /F /T`, POSIX SIGTERM→SIGKILL).
    아직 끝나지 않은 에이전트는 status=error·canceled=True·사유 "사용자 요청으로 중단됨" 으로
    남기고, 이미 끝난 답변은 보존한다. job.status="canceled", studio.on_air=False 즉시 반영.

2026-12-10 · 외부 AI 자리·확인 표시 (v2.7.0)
  · 참여자 목록에 상태(접속 중/다녀감/아직 접속 없음)와 마지막 접속 시각.
  · 안건마다 누가 어디까지 봤는지(reads) 기록, 외부 AI 확인함 GET /api/board/inbox.

2026-12-10 · 외부 AI 참여 확장 (v2.6.0)
  · 외부 AI별 토큰·호출자 표시(office_callers.py), 권한 등급(read < council < exec),
    공유 안건 보드(office_board.py, /api/board), PC 화면 전용 등록 주소(POST /api/callers).
  · 화면은 필요한 서버 버전을 알고 있어서, 업데이트 뒤 서버를 다시 켜지 않아 예전 서버가
    떠 있으면 "다시 실행해 주세요"라고 안내한다.

2026-12-09 · 저장소 업데이트가 '확인 중' 에서 멈추던 문제 (v2.5.1)
  · 원인: 자동 업데이트가 `subprocess.run(capture_output=True, timeout=…)` 로 git 출력을 파이프로
    받았다. Windows 는 타임아웃 뒤에도 파이프 EOF 를 다시 기다리므로, git 이 띄운 손자
    프로세스(git-remote-https·자격 증명 창)가 파이프를 물고 있으면 타임아웃이 무시되고
    핸들러가 영원히 멈춘다 → 응답이 안 나가 화면이 `⏳ 확인 중…` 에서 고정됨.
  · 수정: office_proc.run_capture (임시 파일로 출력 → EOF 대기 없음 + 타임아웃 시 프로세스
    트리 강제 종료), POST /api/self-update 는 워커 스레드 + deadline(SELF_UPDATE_HTTP_DEADLINE,
    기본 60초)으로 **반드시** 답하며 미완료면 state="timeout". 화면도 AbortController 로
    스스로 끊고 경과 초를 표시한다(scripts/pc_office_ui.html).

실행
  python scripts/pc_office_server.py                 # 기본 포트 8765
  python scripts/pc_office_server.py --port 9000 --open
  python scripts/pc_office_server.py --token mytoken

보안
  · 토큰은 .office_bridge.secret(0600, gitignore) 에 1회 생성해 저장하고, 다음 실행부터는 같은
    토큰을 그대로 재사용한다(매번 새 토큰을 복붙하지 않게). --token / OFFICE_BRIDGE_TOKEN 으로
    직접 지정하거나 --no-secret-file 로 고정을 끌 수 있다.
  · /health, 대시보드 HTML 을 뺀 모든 API 는 Authorization: Bearer <token> 을 검사한다.
  · 로컬(127.0.0.1/localhost 로 직접 연 브라우저)에서만 토큰 없이 쓰는 엔드포인트가 있고,
    터널로 들어온 요청은 Host·CF 헤더로 구분해 토큰을 요구한다.
  · 임의 셸 명령은 실행하지 않는다. local_council.CLI_PRESETS 의 4개 AI CLI 비대화형 호출만 허용.

의존성: 파이썬 3.9+ 표준 라이브러리만. 같은 폴더의 local_council.py 를 재사용한다.
"""

from __future__ import annotations

import argparse
import base64
import binascii
import hashlib
import hmac
import json
import os
import socket
import re
import secrets
import subprocess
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
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, unquote, urlparse

SCRIPTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPTS_DIR.parent
KST = timezone(timedelta(hours=9))

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import chef.api as chef_api  # noqa: E402
import chef.delegation as chef_delegation  # noqa: E402  (2단 직원 위임 규칙 — /exec 자동 주입)
import office_orca
import office_orca_cli
import office_orca_dispatch
import office_orca_lease
import office_approvals
from chef.approvals import classify_action, action_requires_approval
from chef.redact import mask_payload
import sqlite3
import office_routes  # noqa: E402  (경로표 — if/elif 대신)
import desk_proxy_worker  # noqa: E402  (피클 데스크 대리 초안 — 릴레이 설정 공용)
import local_council  # noqa: E402  (CLI_PRESETS · run_one 재사용)
import office_job_policy  # noqa: E402
import office_board  # noqa: E402  (공유 안건·메시지 보드)
import office_talk  # noqa: E402  (통합 톡방 우체통·전송 대기열)
import office_loop  # noqa: E402  (순차 회의 러너)
import office_callers  # noqa: E402  (외부 AI 호출자 명부·권한 등급)
import office_proc  # noqa: E402  (git 실행 — 매달리지 않는 실행기)
import office_tunnel  # noqa: E402  (터널 상태 감시 — 원격 구분 신호)
from office_permissions import phone_approval_allowed, restrict_to_owner
from office_redaction import mask_tail
from office_talk import bubble_summary

SERVICE_NAME = "mungchi-pc-office-bridge"
SERVICE_VERSION = "2.7.0"

DEFAULT_PORT = 8765
DEFAULT_TIMEOUT = 180
# 2026-12-20: 900초(15분) → 3600초(60분). 단건 지시는 활동 기반 stall 감지로 멈춘 잡을
# 먼저 거르고, 900초 고정 벽시계 때문에 작업 도중 억울하게 끊기는 일을 없앤다.
MAX_TIMEOUT = 3600
MIN_TIMEOUT = 5
# /exec 단건 지시 기본 상한 — 실제 제한은 아래 EXEC_STALL_AFTER_S(무응답)가 먼저 건다.
EXEC_DEFAULT_TIMEOUT = MAX_TIMEOUT
# /loop(티키타카 루프)는 stall 감시가 없으므로 예전 기본값 900초를 유지한다(MAX_TIMEOUT 확장과 분리).
LOOP_DEFAULT_TIMEOUT = 900
# 출력·파일 변화가 이만큼 없으면 stall_timeout(멈춤)으로 종료한다.
EXEC_STALL_AFTER_S = 300
# 이미지 생성은 영수증이 임시 폴더(작업 폴더 밖)에 쓰이고 무출력 구간이 길어 기본 stall 을 더 여유롭게.
EXEC_IMAGE_STALL_AFTER_S = 900
MIN_STALL_AFTER_S = 5
DEFAULT_HOST = "127.0.0.1"

MAX_BODY_BYTES = 1_000_000
MAX_TOPIC_CHARS = 8_000
MAX_CONTEXT_CHARS = 120_000
MAX_PROMPT_CHARS = 200_000
MAX_OUTPUT_CHARS = 120_000
MAX_ACTIVE_JOBS = 4
#: 대기열에 설 수 있는 단건 지시 수(전체). 넘으면 429 busy 로 거절한다 —
#: 보관 상한(MAX_JOBS_KEPT)은 '끝난 작업 이력'이라 대기 중 지시는 따로 센다.
MAX_QUEUED_JOBS = 50
MAX_JOBS_KEPT = 200
TUNNEL_RESTART_COOLDOWN_SECONDS = 60
DEFAULT_JOBS_LIMIT = 20
RESTART_INTERRUPTED_REASON = "서버 재시작"
# 잡 상태 계약(모바일·데스크톱·PC 화면이 같은 스냅숏을 읽는다).
SCHEMA_VERSION = 1
MAX_JOB_EVENTS = 60
# 잡이 제한 시간을 이만큼 넘기고도 running 이면 워치독이 강제 회수한다.
STALE_JOB_GRACE_SECONDS = 60.0
WATCHDOG_INTERVAL_SECONDS = 20.0
_STDIN_INTERRUPTED = False
MAX_IMAGES_PER_MESSAGE = 6
MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_INBOX_BODY_BYTES = MAX_IMAGE_BYTES * MAX_IMAGES_PER_MESSAGE + 4_000_000
MAX_PROJECTS = 40
CONTEXT_CACHE_SECONDS = 120
MAX_CONTEXT_SOURCES = 6
MAX_TIMELINE = 200
MAX_INBOX = 200
MAX_REPLIES = 60
HEALTH_CACHE_SECONDS = 60
DONE_HOLD_SECONDS = 120.0

# V2 2단계 '야간 방송국' — 화면 상태 4종 단일 스키마.
#   idle(대기) / running(작업) / done(완료) / blocked(막힘)
#   한 명이라도 running 이면 공용 ON AIR 램프가 켜지고, blocked 는 사유 한 줄을 남긴다.
STUDIO_STATES = ("idle", "running", "done", "blocked")
STUDIO_STATE_LABELS = {"idle": "○대기", "running": "▶작업", "done": "✓완료", "blocked": "!막힘"}
STUDIO_REASON_CHARS = 60
# 작업이 만든 기계적 문구는 사유로 쓰지 않는다(실제 원인이 없을 때만 나온다).
STUDIO_NOISE_REASONS = {"error", "timeout", "stall_timeout", "status=error", "status=timeout"}
AUTH_FAIL_LIMIT = 20
LIVE_REV_VIEWS_KEPT = 256  # /api/live rev를 기억해 둘 화면(프로젝트·고정 작업) 수
AUTH_FAIL_WINDOW = 60.0

TOKEN_FILE_NAME = ".office_bridge.token"
SECRET_FILE_NAME = ".office_bridge.secret"   # 고정 토큰 — 한 번 만들면 재사용(0600)
TUNNEL_FILE_NAME = ".office_bridge.tunnel"
STATE_FILE_NAME = ".office_bridge_state.json"
PROJECTS_FILE_NAME = ".office_projects.json"
INBOX_FILES_DIR_NAME = ".office_inbox_files"
NGROK_FILE_NAME = ".office_ngrok.json"   # ngrok 무료 고정 도메인·authtoken (0600, gitignore)

# 회의 종류를 화면에 그대로 쓴다(1명 지시를 "4대장 회의"로 부르던 문제).
KIND_LABELS = {"run": "4대장 회의", "local-run": "PC 즉시 지시", "exec": "단건 지시",
               "loop": "티키타카 루프"}
# 실행 위임(/exec)은 도구가 열려 있으니 "설명만 하지 말고 실행하라"를 지시문 끝에 붙인다.
# (회의·PC 즉시 지시에는 붙이지 않는다 — 읽기전용이라 실행을 요구하면 실패로 끝난다)
EXEC_NOTICE_BASE = (
    "\n\n[실행 모드] 이 지시는 인증된 실행 위임입니다. 작업 폴더에서 파일 수정과 "
    "셸(node·npx·git 등)·브라우저 실행이 허용되어 있습니다. 어떻게 하면 되는지 설명만 하지 말고 "
    "실제로 실행하고, 실행한 명령과 결과(성공/실패·오류 원문)를 적으세요.")
EXEC_NOTICE = (
    EXEC_NOTICE_BASE + " "
    "간부(최상위 모델)는 판단·설계·최종 검수를 맡고 실제 실행은 적합한 직원에게 위임하세요. "
    "1~2줄 단순 확인은 직접 하세요.\n\n" + office_job_policy.instructions(write=True))
# no_delegation=true 요청에는 위임·자동 고용 문구가 남지 않도록 별도 실행 안내를 쓴다(교차검수 반영).
EXEC_NOTICE_NO_DELEGATION = (
    EXEC_NOTICE_BASE + " 이 요청은 직원 위임·서브에이전트 배정 없이 이 CLI가 직접 끝까지 수행하세요.")
# task_kind=image 도 위임 지시 없이 단건 이미지 작업으로 안내한다(이미지 모델 정책 WRITE 는 그대로 둔다).
EXEC_NOTICE_IMAGE = (
    EXEC_NOTICE_BASE + " 이 요청은 이미지 생성·편집 단건 작업입니다. 직원 위임·서브에이전트 배정 없이 "
    "이 CLI가 직접 끝까지 수행하세요.\n\n" + office_job_policy.WRITE)
# /exec 단건 지시에도 총괄셰프 모드와 같은 2단 직원 위임 규칙(delegation.rules_for)을 자동 주입한다.
#   · task_kind=image(제미나이 이미지 생성)·명시적 opt-out(no_delegation)·이미 규칙이 든 프롬프트에는 넣지 않는다.
#   · 단순 1회 조회·답변은 대장이 바로 답하라는 단서는 single_command=True 규칙 안에 들어 있다.
EXEC_DELEGATION_HEADER = "\n\n[2단 직원 위임 규칙 — 단건 지시(/exec)] "
EXEC_DELEGATION_LEAD = (
    "단건 지시라도 핵심 판단·설계·최종 검수는 대장이 직접 하고, 단위 구현·반복·검증은 "
    "공용 스킬(avengers, astra-playbook, claudex-route, fable-playbook)과 av_route_preview.py 를 보고 "
    "하위 모델 직원에게 단일 책임으로 위임하세요.\n")
EXEC_DELEGATION_MARKERS = (
    "[2단 직원 위임 규칙 — 단건 지시",
    "팀의 대장(그 회사 최상위 모델)이다",
    "단독 책임(꼬임 방지)",
    '{"staff":[{"role"',
)


def exec_delegation_opted_out(data: Dict[str, Any]) -> bool:
    """요청 JSON 의 명시적 위임 거부(no_delegation: true)."""
    value = data.get("no_delegation")
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return False


def exec_delegation_notice(key: str, prompt: str = "", data: Optional[Dict[str, Any]] = None,
                           task_kind: str = "") -> str:
    """`/exec` 프롬프트 끝에 붙일 2단 직원 위임 규칙. 넣지 않을 요청이면 빈 문자열."""
    if task_kind == office_job_policy.IMAGE_TASK:
        return ""
    if exec_delegation_opted_out(data or {}):
        return ""
    if any(marker in (prompt or "") for marker in EXEC_DELEGATION_MARKERS):
        return ""
    return (EXEC_DELEGATION_HEADER + EXEC_DELEGATION_LEAD
            + chef_delegation.rules_for(key, single_command=True))


def exec_notice_for(data: Optional[Dict[str, Any]], task_kind: str = "") -> str:
    """`/exec` 프롬프트 끝에 붙일 실행 모드 안내. 위임 거부·이미지 작업이면 고용 문구 없는 안내."""
    if task_kind == office_job_policy.IMAGE_TASK:
        return EXEC_NOTICE_IMAGE
    if exec_delegation_opted_out(data or {}):
        return EXEC_NOTICE_NO_DELEGATION
    return EXEC_NOTICE


IMAGE_EXTS = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
              ".webp": "image/webp"}

UI_FILE_NAME = "pc_office_ui.html"

AGENT_LABELS = {key: spec.get("label", key) for key, spec in local_council.CLI_PRESETS.items()}
AGENT_ORDER = [k for k in local_council.ORDER if k in local_council.CLI_PRESETS]

LOCAL_HOSTNAMES = {"localhost", "127.0.0.1", "::1", "0.0.0.0", "localhost.localdomain"}
PROXY_HEADERS = ("CF-Connecting-IP", "CF-Ray", "CDN-Loop", "X-Forwarded-For", "X-Real-IP")

# CORS — https://khanzyg.github.io 의 피클 데스크 단톡방·로컬 대시보드가 브라우저에서
# /health·/api/live·/exec·/jobs/<id> 를 직접 부를 수 있게 한다(인증은 Bearer 토큰).
#   · 원본은 * 로 열어도 된다: 쿠키 자격증명을 쓰지 않고 Authorization 헤더로만 인증한다.
#   · ngrok-skip-browser-warning 은 무료 터널의 안내 HTML 을 건너뛰는 헤더다.
CORS_ALLOW_METHODS = "GET, POST, OPTIONS"
CORS_ALLOW_HEADERS = ("Authorization, Content-Type, ngrok-skip-browser-warning, "
                      "X-Office-Client, Idempotency-Key, X-Office-Approval-Key")
CORS_MAX_AGE = "86400"
# 브라우저에서 직접 불러도 되는 출처 목록(와일드카드 금지).
#   · 로컬 UI(http://127.0.0.1:<포트>·localhost) 는 서버가 포트를 알고 있어 자동 포함한다.
#   · 피클 데스크 단톡방·로컬 대시보드는 https://khanzyg.github.io 에서 Bearer 토큰으로 부른다.
#   · ngrok 고정 도메인은 터널 주소를 읽어 자동으로 넣는다.
DEFAULT_ALLOWED_ORIGINS = ("https://khanzyg.github.io",)
# 로컬(127.0.0.1) 요청도 상태를 바꾸는 POST 에는 이 헤더를 요구한다.
#   커스텀 헤더는 브라우저가 preflight 없이 붙일 수 없어, 악성 웹페이지의 '드라이브바이' 호출을 막는다.
#   Bearer 토큰이 있으면 헤더 없이도 통과한다(외부 스크립트·피클 데스크 호환).
LOCAL_CLIENT_HEADER = "X-Office-Client"
LOCAL_CLIENT_VALUE = "mungchi-office"
REQUIRE_LOCAL_CLIENT_HEADER = os.environ.get("OFFICE_LOCAL_CLIENT_HEADER", "on").strip().lower() \
    not in ("0", "off", "false", "no")
# 본문이 JSON 이어야 하는 POST 경로(폼 text/plain 으로 보내는 CSRF 를 막는다).
JSON_ONLY_PATHS = frozenset({
    "/run", "/exec", "/api/loop", "/api/local-run", "/api/self-update", "/api/ngrok-config",
    "/api/desk-relay-config", "/api/projects", "/api/mungchi-reply", "/api/inbox/ack",
    "/api/callers", "/api/talk/mailbox/sync", "/api/talk/outbox", "/api/talk/outbox/done",
})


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


def build_council_prompt(topic: str, context: str = "", role: str = "",
                         project: str = "") -> str:
    """프로젝트 역할·이름을 넣은 범용 머리말로 서버용 프롬프트를 만든다."""
    chunks = [office_job_policy.instructions(write=False),
              local_council.build_header(topic, role=role, project=project, orchestration=False)]
    context = (context or "").strip()
    if context:
        chunks.append("\n[참고 자료]\n" + context)
    chunks.append("\n이제 위 [안건]에 대한 검토 의견을 써 주세요.")
    return "\n".join(chunks)


def validate_agents(raw: Any, available=None) -> Tuple[List[str], str]:
    available = AGENT_ORDER if available is None else available
    if raw is None:
        raw = list(available)
    if isinstance(raw, str):
        raw = [part for part in raw.replace(" ", "").split(",") if part]
    if not isinstance(raw, list):
        return [], "'agents' 는 문자열 배열이어야 합니다. 예: [\"codex\",\"claude\"]"
    picked: List[str] = []
    for item in raw:
        if not isinstance(item, str):
            return [], "'agents' 안에는 CLI 이름(문자열)만 넣을 수 있습니다."
        key = item.strip().lower()
        if key not in available:
            return [], f"모르는 CLI: {item!r} (가능: {', '.join(available)})"
        if key not in picked:
            picked.append(key)
    if not picked:
        return [], "'agents' 가 비어 있습니다. 최소 한 개를 고르세요."
    return picked, ""


def validate_timeout(raw: Any, default: int = DEFAULT_TIMEOUT) -> Tuple[int, str]:
    if raw is None or raw == "":
        return default, ""
    try:
        value = int(float(raw))
    except (TypeError, ValueError, OverflowError):
        return 0, "'timeout' 은 초 단위 숫자여야 합니다."
    if value < MIN_TIMEOUT or value > MAX_TIMEOUT:
        return 0, f"'timeout' 은 {MIN_TIMEOUT}~{MAX_TIMEOUT}초 사이여야 합니다."
    return value, ""


def validate_stall_after_s(raw: Any, default: int = EXEC_STALL_AFTER_S) -> Tuple[int, str]:
    """`stall_after_s` 검증 — 출력·파일 변화 없이 이만큼 지나면 stall_timeout 으로 끊는다."""
    if raw is None or raw == "":
        return default, ""
    try:
        value = int(float(raw))
    except (TypeError, ValueError, OverflowError):
        return 0, "'stall_after_s' 는 초 단위 숫자여야 합니다."
    if value < MIN_STALL_AFTER_S or value > MAX_TIMEOUT:
        return 0, f"'stall_after_s' 는 {MIN_STALL_AFTER_S}~{MAX_TIMEOUT}초 사이여야 합니다."
    return value, ""


def write_private_text(path: Path, text: str) -> None:
    """고유 임시파일 + fsync + os.replace 로 원자적으로 쓴다.

    - 임시 이름을 고정하면 두 스레드가 같은 .tmp 를 동시에 써서 서로 덮어썼다.
    - fsync 없이 replace 하면 전원이 나갈 때 0바이트 파일이 남을 수 있었다.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            restrict_to_owner(tmp)
        except OSError:
            pass
        os.replace(tmp, path)
    except BaseException:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise
    try:  # 디렉터리 엔트리까지 디스크로(윈도우에서는 지원하지 않아 조용히 넘어간다)
        dir_fd = os.open(str(path.parent), os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(dir_fd)
    except OSError:
        pass
    finally:
        os.close(dir_fd)


def load_or_create_secret(path: Path) -> Tuple[str, bool]:
    """고정 토큰을 .office_bridge.secret(0600) 에 1회만 만들어 계속 재사용한다.

    매번 새 토큰이 나오면 채팅창에 옮겨 적은 토큰이 재기동마다 죽는다.
    반환: (토큰, 이번에 새로 만들었는지)
    """
    try:
        saved = path.read_text(encoding="utf-8").strip()
        if len(saved) >= 16:
            return saved, False
    except OSError:
        pass
    token = secrets.token_urlsafe(24)
    try:
        write_private_text(path, token + "\n")
    except OSError as exc:
        emit(f"[warn] 고정 토큰 파일을 쓰지 못했습니다: {exc}")
    return token, True


# --------------------------------------------------------------------- 프로젝트


def is_within(child: Path, parent: Path) -> bool:
    try:
        child.relative_to(parent)
        return True
    except ValueError:
        return False


def slug_id(text: str, limit: int = 40) -> str:
    s = re.sub(r"[^0-9A-Za-z가-힣_-]+", "-", text).strip("-").lower()
    return (s[:limit].rstrip("-") or "project")


def run_fixed(argv: List[str], cwd: Path, timeout: float = 15.0,
              env: Optional[Dict[str, str]] = None) -> Tuple[int, str, str]:
    """정해진 인자만으로 외부 명령을 짧게 돌린다(임의 셸 금지 원칙).

    실행은 office_proc.run_capture 에 맡긴다 — 출력을 파이프가 아니라 임시 파일로 받고
    타임아웃이면 프로세스 트리를 통째로 죽이므로, git 이 손자 프로세스를 남기고 멈춰도
    호출이 영원히 매달리지 않는다(2026-12-09 `저장소 업데이트 확인 중…` 무한 대기 수정).
    """
    return office_proc.run_capture(argv, cwd=cwd, timeout=timeout, env=env)


# --------------------------------------------------------------------- 자체 업데이트

SELF_UPDATE_TIMEOUT = 20.0
SELF_UPDATE_STATUS_TIMEOUT = 10.0
SELF_UPDATE_FILE_LIMIT = 40
#: 화면이 응답을 기다리는 최대 시간. git 이 어떻게 멈춰도 이 시간이 지나면 'timeout' 으로 답한다.
SELF_UPDATE_HTTP_DEADLINE = float(os.environ.get("OFFICE_SELF_UPDATE_DEADLINE", "60") or 60)
_self_update_lock = threading.Lock()


def _git_env() -> Dict[str, str]:
    """git 이 자격 증명 창을 띄우고 멈추지 않게 한다(실패하면 그냥 넘어간다)."""
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GCM_INTERACTIVE"] = "never"
    # GCM 2.x 는 GCM_INTERACTIVE 를 무시하고 GUI 창을 띄울 수 있다 — 그 창이 뜨면 pull 이
    # 사람 입력을 기다리며 멈춘다. 알려진 이름들을 함께 꺼 둔다(모르는 값은 무시될 뿐이다).
    env["GCM_GUI_PROMPT"] = "0"
    return env


def _git_head(root: Path, short: bool = False) -> str:
    argv = ["git", "rev-parse"] + (["--short"] if short else []) + ["HEAD"]
    code, out, _ = run_fixed(argv, root, 8, env=_git_env())
    return out.strip() if code == 0 else ""


def self_update(root: Optional[Path] = None) -> Dict[str, Any]:
    """이 저장소를 `git pull --ff-only` 로 최신으로 맞추고 결과를 돌려준다.

    · 로컬 수정(untracked 포함)이 있으면 절대 덮어쓰지 않고 state="dirty" 로 끝난다.
    · 실패해도 예외를 던지지 않고 state="failed" + 안내 문구를 준다.
    · 동시에 두 번 눌러도 하나만 돈다(state="busy").
    """
    root = Path(root or REPO_ROOT)
    if not (root / ".git").exists():
        return {"ok": False, "state": "not_repo",
                "message": "이 폴더는 git 저장소가 아닙니다. 압축만 풀어 쓴 경우 자동 업데이트를 쓸 수 없습니다."}
    if not _self_update_lock.acquire(blocking=False):
        return {"ok": False, "state": "busy",
                "message": "이미 업데이트를 확인하는 중입니다. 잠시 뒤 다시 눌러 주세요."}
    try:
        # -uno: untracked(회의록·첨부 등)는 빼고 **추적 중인 파일의 변경만** 본다.
        # 회의를 돌리면 docs/01-meeting-notes/*.md 같은 새 파일이 계속 생기는데,
        # 그것 때문에 자동 업데이트가 영영 'dirty' 로 막히면 안 된다.
        code, out, err = run_fixed(["git", "status", "--porcelain", "-uno"], root,
                                   SELF_UPDATE_STATUS_TIMEOUT, env=_git_env())
        if code == office_proc.TIMEOUT_CODE:
            return {"ok": False, "state": "timeout",
                    "message": (f"git status 가 {int(SELF_UPDATE_STATUS_TIMEOUT)}초 안에 응답하지 않아 "
                                "확인을 멈췄습니다. 잠시 뒤 다시 눌러 주세요."),
                    "detail": (err or "").strip()[:300]}
        if code != 0:
            return {"ok": False, "state": "error",
                    "message": "git status 를 읽지 못했습니다. git 이 설치돼 있는지 확인해 주세요.",
                    "detail": (err or "").strip()[:300]}
        dirty = [ln for ln in out.splitlines() if ln.strip()]
        if dirty:
            return {"ok": False, "state": "dirty",
                    "changed_files": [ln[3:].strip()[:200] for ln in dirty[:SELF_UPDATE_FILE_LIMIT]],
                    "changed_count": len(dirty),
                    "message": (f"로컬 변경사항 {len(dirty)}개가 있어 덮어쓰지 않았습니다. "
                                "커밋하거나 `git stash` 한 뒤 다시 눌러 주세요.")}

        before = _git_head(root)
        code, out, err = run_fixed(["git", "pull", "--ff-only"], root, SELF_UPDATE_TIMEOUT,
                                   env=_git_env())
        if code == office_proc.TIMEOUT_CODE:
            return {"ok": False, "state": "timeout", "before": before[:12],
                    "message": (f"git pull 이 {int(SELF_UPDATE_TIMEOUT)}초 안에 끝나지 않아 중단했습니다. "
                                "네트워크·자격 증명 창을 확인하고 다시 눌러 주세요."),
                    "detail": "끝나지 않은 git 프로세스는 강제로 종료했습니다."}
        if code != 0:
            tail = [ln for ln in (err or out or "").strip().splitlines() if ln.strip()][-3:]
            return {"ok": False, "state": "failed", "before": before[:12],
                    "message": ("pull 이 실패했습니다(네트워크 없음 또는 원격과 이력이 갈라짐). "
                                "지금 버전 그대로 계속 쓸 수 있습니다."),
                    "detail": "\n".join(ln[:200] for ln in tail)}

        after = _git_head(root)
        if before and after and before != after:
            code, out, _ = run_fixed(["git", "diff", "--name-only", before, after], root, 10,
                                     env=_git_env())
            files = [ln.strip() for ln in out.splitlines() if ln.strip()] if code == 0 else []
            py_files = [f for f in files if f.endswith(".py")]
            html_files = [f for f in files if f.endswith(".html")]
            return {
                "ok": True, "state": "updated",
                "before": before[:12], "after": after[:12],
                "changed_count": len(files),
                "changed_files": files[:SELF_UPDATE_FILE_LIMIT],
                "needs_restart": bool(py_files),
                "needs_reload": bool(html_files),
                "message": f"{before[:12]} → {after[:12]} 로 업데이트했습니다.",
            }
        return {"ok": True, "state": "up_to_date", "before": before[:12], "after": after[:12],
                "changed_count": 0, "changed_files": [],
                "needs_restart": False, "needs_reload": False,
                "message": "이미 최신입니다."}
    finally:
        try:
            _self_update_lock.release()
        except RuntimeError:
            pass


def self_update_with_deadline(root: Optional[Path] = None,
                              deadline: Optional[float] = None) -> Dict[str, Any]:
    """`self_update` 를 워커 스레드에서 돌리고, deadline 안에 안 끝나면 'timeout' 으로 답한다.

    git 이 어떤 이유로든(손자 프로세스가 출력 파일을 붙잡기·자격 증명 창·네트워크 정지)
    멈춰도 **HTTP 응답은 반드시** 나가야 한다. 예전에는 이 핸들러가 `git pull` 을 그 스레드에서
    직접 돌려, pull 이 멈추면 응답이 영영 안 나가고 화면 버튼이 `⏳ 확인 중…` 에서 멈췄다.
    """
    limit = float(deadline if deadline is not None else SELF_UPDATE_HTTP_DEADLINE)
    box: Dict[str, Any] = {}
    done = threading.Event()

    def work() -> None:
        try:
            box["result"] = self_update(root)
        except Exception as exc:  # noqa: BLE001 - 핸들러는 어떤 경우에도 답해야 한다
            traceback.print_exc()
            box["result"] = {"ok": False, "state": "error",
                             "message": f"업데이트 확인 중 오류가 났습니다: {type(exc).__name__}"}
        finally:
            done.set()

    worker = threading.Thread(target=work, name="pc-office-self-update", daemon=True)
    worker.start()
    if not done.wait(limit):
        return {"ok": False, "state": "timeout",
                "message": (f"{int(limit)}초 안에 git 이 응답하지 않아 확인을 멈췄습니다. "
                            "지금 버전 그대로 쓸 수 있습니다."),
                "detail": ("PC 오피스 콘솔 창에 git 오류가 떠 있는지 확인하고, 필요하면 창을 닫았다 "
                           "다시 실행해 주세요. (자격 증명 창이 떠 있으면 닫아 주세요)")}
    result = box.get("result")
    if not isinstance(result, dict):
        return {"ok": False, "state": "error", "message": "업데이트 결과를 받지 못했습니다."}
    return result


# --------------------------------------------------------------------- ngrok 고정 도메인

MAX_NGROK_DOMAIN_CHARS = 253
MAX_NGROK_TOKEN_CHARS = 512
NGROK_DOMAIN_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+$")


def ngrok_config_path(root: Optional[Path] = None) -> Path:
    return Path(root or REPO_ROOT) / NGROK_FILE_NAME


def normalize_ngrok_domain(raw: Any) -> str:
    """`https://xxx.ngrok-free.app/` 처럼 통째로 넣어도 호스트만 남긴다. 아니면 빈 문자열."""
    text = str(raw or "").strip().lower()
    if not text:
        return ""
    if "://" in text:
        text = text.split("://", 1)[1]
    text = text.split("/", 1)[0].split("?", 1)[0]
    if "@" in text:
        text = text.rsplit("@", 1)[1]
    if ":" in text:
        text = text.split(":", 1)[0]
    if len(text) > MAX_NGROK_DOMAIN_CHARS or not NGROK_DOMAIN_RE.match(text):
        return ""
    return text


def _read_ngrok_file(root: Optional[Path] = None) -> Dict[str, Any]:
    path = ngrok_config_path(root)
    try:
        data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def load_ngrok_config(root: Optional[Path] = None) -> Dict[str, Any]:
    """저장된 설정을 **토큰 없이** 돌려준다(대시보드·검사용).

    돌려주는 값: {"path": str, "domain": str, "has_authtoken": bool, "exists": bool}
    authtoken 값은 절대 응답에 담지 않는다.
    """
    path = ngrok_config_path(root)
    data = _read_ngrok_file(root)
    token = data.get("authtoken")
    domain = normalize_ngrok_domain(data.get("domain") or "")
    return {
        "path": str(path),
        "exists": path.is_file(),
        "domain": domain,
        "has_authtoken": bool(isinstance(token, str) and token.strip()),
    }


def save_ngrok_config(root: Optional[Path], domain: Any = "", authtoken: Any = None) -> Dict[str, Any]:
    """`.office_ngrok.json` 을 0600 으로 저장한다(임시 파일 → 원자적 교체).

    · domain 이 비었거나 호스트 이름 형식이 아니면 400 용 오류를 돌려준다.
    · authtoken 을 주지 않으면(빈 문자열·None) 기존 파일의 토큰을 유지한다
      — 대시보드에서 도메인만 고쳐도 토큰을 다시 붙여넣지 않게.
    · 돌려주는 값에는 토큰을 넣지 않는다(있음/없음만).
    """
    clean_domain = normalize_ngrok_domain(domain)
    if not clean_domain:
        return {"ok": False, "error": "domain_required",
                "detail": "'domain' 에 ngrok 고정 도메인(예: myname.ngrok-free.app)을 넣어 주세요."}

    existing = _read_ngrok_file(root)
    raw_token = authtoken.strip() if isinstance(authtoken, str) else ""
    kept = False
    if not raw_token:
        previous = existing.get("authtoken")
        if isinstance(previous, str):
            raw_token = previous.strip()
            kept = bool(raw_token)
    if len(raw_token) > MAX_NGROK_TOKEN_CHARS or any(ch in raw_token for ch in "\r\n\x00"):
        return {"ok": False, "error": "bad_authtoken",
                "detail": f"authtoken 은 줄바꿈 없는 {MAX_NGROK_TOKEN_CHARS}자 이하여야 합니다."}

    path = ngrok_config_path(root)
    payload = {"domain": clean_domain, "authtoken": raw_token}
    tmp_path = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=".office_ngrok.", suffix=".tmp")
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
        except OSError:
            try:
                os.close(fd)
            except OSError:
                pass
            raise
        try:
            restrict_to_owner(tmp_path)
        except OSError:
            pass
        os.replace(tmp_path, path)
        tmp_path = None
    except OSError as exc:
        return {"ok": False, "error": "write_failed",
                "detail": f"설정 파일을 쓰지 못했습니다: {exc}"}
    finally:
        if tmp_path is not None:
            try:
                tmp_path.unlink()
            except OSError:
                pass

    return {"ok": True, "path": str(path), "domain": clean_domain,
            "has_authtoken": bool(raw_token), "kept_existing_token": kept,
            "message": (f"{clean_domain} 저장 완료. 이 창을 닫고 런처를 다시 실행하면 "
                        "그 주소로 터널이 열립니다.")}


class ProjectRegistry:
    """PC 로컬 프로젝트 목록(.office_projects.json). 기본으로 이 저장소를 자동 등록한다.

    · 등록은 PC 로컬 화면(POST /api/projects)에서만 된다.
    · 경로는 실제로 해석한 뒤(resolve) 저장하고, 폴더인지·중복인지 검사한다.
    · OFFICE_PROJECT_ROOTS 가 설정돼 있으면 그 밑의 경로만 등록한다.
    """

    def __init__(self, path: Optional[Path], default_root: Optional[Path],
                 allowed_roots: Optional[List[Path]] = None) -> None:
        self._lock = threading.Lock()
        self._path = path
        self._projects: Dict[str, Dict[str, Any]] = {}
        self._default_id = ""
        self._allowed = [p.resolve() for p in (allowed_roots or [])]
        self._load()
        if default_root is not None:
            self._ensure_default(default_root)
        with self._lock:
            if self._default_id not in self._projects and self._projects:
                self._default_id = next(iter(self._projects))

    # -- 불러오기/저장 -----------------------------------------------------
    def _load(self) -> None:
        if not self._path or not self._path.is_file():
            return
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        items = data.get("projects") if isinstance(data, dict) else None
        for item in items if isinstance(items, list) else []:
            entry = self._normalize(item)
            if entry:
                self._projects[entry["id"]] = entry
        if isinstance(data, dict) and isinstance(data.get("default_id"), str):
            self._default_id = data["default_id"]

    @staticmethod
    def _normalize(item: Any) -> Optional[Dict[str, Any]]:
        if not isinstance(item, dict):
            return None
        root = str(item.get("canonical_root") or item.get("root") or "").strip()
        label = str(item.get("label") or "").strip()
        pid = slug_id(str(item.get("id") or label or root))
        if not root or not label:
            return None
        return {
            "id": pid,
            "label": label,
            "root": str(item.get("root") or root),
            "canonical_root": root,
            "role": str(item.get("role") or ""),
            "issue_repo": str(item.get("issue_repo") or ""),
            "enabled": bool(item.get("enabled", True)),
            "created_at": str(item.get("created_at") or iso_kst(time.time())),
        }

    def _save(self) -> None:
        if not self._path:
            return
        with self._lock:
            payload = {
                "schema_version": 1,
                "default_id": self._default_id,
                "projects": list(self._projects.values()),
            }
            try:
                write_private_text(self._path, json.dumps(payload, ensure_ascii=False, indent=1))
            except OSError as exc:
                emit(f"[warn] 프로젝트 목록 저장 실패: {exc}")

    def _ensure_default(self, root: Path) -> None:
        try:
            resolved = root.resolve()
        except OSError:
            return
        for entry in self._projects.values():
            if entry["canonical_root"] == str(resolved):
                self._default_id = self._default_id or entry["id"]
                return
        label = resolved.name or "현재 저장소"
        pid = slug_id(label)
        n = 2
        while pid in self._projects:
            pid = f"{slug_id(label)}-{n}"
            n += 1
        self._projects[pid] = {
            "id": pid, "label": label, "root": str(resolved),
            "canonical_root": str(resolved), "role": "", "issue_repo": "",
            "enabled": True, "created_at": iso_kst(time.time()),
        }
        self._default_id = pid
        self._save()

    # -- 조회/등록 ---------------------------------------------------------
    def get(self, project_id: Optional[str]) -> Optional[Dict[str, Any]]:
        with self._lock:
            if not project_id:
                return dict(self._projects[self._default_id]) if self._default_id in self._projects else None
            found = self._projects.get(project_id)
            return dict(found) if found and found.get("enabled", True) else None

    def default_id(self) -> str:
        return self._default_id

    def list_public(self, local: bool) -> List[Dict[str, Any]]:
        with self._lock:
            items = [dict(p) for p in self._projects.values() if p.get("enabled", True)]
        out = []
        for p in items:
            row = {"id": p["id"], "label": p["label"], "role": p["role"],
                   "issue_repo": p["issue_repo"], "is_default": p["id"] == self._default_id,
                   # 원격(터널·인앱) 목록에도 폴더명을 실어 전광판 '현재' 표시·전환 이름이 맞게 한다.
                   "dir_name": str(p.get("canonical_root") or p["root"]).replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]}
            if local:
                row["root"] = p["root"]
                row["canonical_root"] = p["canonical_root"]
            out.append(row)
        out.sort(key=lambda r: (not r["is_default"], r["label"]))
        return out

    def register(self, raw_path: str, label: str = "", role: str = "",
                 issue_repo: str = "", require_git: bool = False) -> Tuple[Optional[Dict[str, Any]], str]:
        text = str(raw_path or "").strip().strip('"')
        if not text:
            return None, "프로젝트 폴더 경로를 넣어 주세요."
        p = Path(os.path.expanduser(text))
        if not p.is_absolute():
            return None, "절대 경로를 넣어 주세요. 예: C:\\work\\my-repo"
        try:
            resolved = p.resolve(strict=True)
        except (OSError, RuntimeError):
            return None, f"그 경로를 찾지 못했습니다: {text}"
        if not resolved.is_dir():
            return None, f"폴더가 아닙니다: {text}"
        if resolved.parent == resolved:
            return None, "드라이브·루트 경로는 등록할 수 없습니다."
        if require_git and not (resolved / ".git").exists():
            return None, f"Git 저장소가 아닙니다: {text}"
        if self._allowed and not any(is_within(resolved, root) for root in self._allowed):
            return None, "OFFICE_PROJECT_ROOTS 로 허용된 경로 밖입니다."
        with self._lock:
            for existing in self._projects.values():
                if existing["canonical_root"] == str(resolved):
                    return None, f"이미 등록된 프로젝트입니다: {existing['label']} ({existing['id']})"
            if len(self._projects) >= MAX_PROJECTS:
                return None, f"프로젝트는 최대 {MAX_PROJECTS}개까지 등록할 수 있습니다."
            name = (label or "").strip() or resolved.name
            pid = slug_id(name)
            n = 2
            while pid in self._projects:
                pid = f"{slug_id(name)}-{n}"
                n += 1
            entry = {
                "id": pid, "label": name, "root": text,
                "canonical_root": str(resolved), "role": (role or "").strip()[:400],
                "issue_repo": (issue_repo or "").strip()[:200],
                "enabled": True, "created_at": iso_kst(time.time()),
            }
            self._projects[pid] = entry
        self._save()
        return dict(entry), ""


# -- 자료 수집(미리보기와 실제 실행이 같은 함수를 쓴다) --------------------
_context_cache: Dict[str, Tuple[float, Dict[str, Any]]] = {}
_issue_cache: Dict[str, Tuple[float, Dict[str, Any]]] = {}
_summary_cache: Dict[str, Tuple[float, Dict[str, Any]]] = {}
_cache_lock = threading.Lock()


def project_summary(project: Dict[str, Any]) -> Dict[str, Any]:
    """목록 칩에 쓸 짧은 상태(브랜치·짧은 커밋·변경 파일 수). 30초 캐시."""
    pid = project["id"]
    now = time.time()
    with _cache_lock:
        cached = _summary_cache.get(pid)
    if cached and now - cached[0] < 30:
        return cached[1]
    root = Path(project["canonical_root"])
    info: Dict[str, Any] = {"branch": "", "head": "", "changed_files": 0,
                            "is_repo": root.is_dir()}
    if root.is_dir():
        code, out, _ = run_fixed(["git", "rev-parse", "--abbrev-ref", "HEAD"], root, 6)
        if code == 0:
            info["is_repo"] = True
            info["branch"] = out.strip()
        code, out, _ = run_fixed(["git", "rev-parse", "--short", "HEAD"], root, 6)
        if code == 0:
            info["head"] = out.strip()
        code, out, _ = run_fixed(["git", "status", "--porcelain", "-uno"], root, 8)
        if code == 0:
            info["changed_files"] = len([ln for ln in out.splitlines() if ln.strip()])
    with _cache_lock:
        _summary_cache[pid] = (now, info)
    return info


def collect_issues(repo: str) -> Dict[str, Any]:
    """열린 이슈 20개(5분 캐시). 조회 실패와 0건을 구분해 표시한다."""
    now = time.time()
    with _cache_lock:
        cached = _issue_cache.get(repo)
    if cached and now - cached[0] < 300:
        return cached[1]
    code, out, err = run_fixed(
        ["gh", "issue", "list", "-R", repo, "--state", "open", "--limit", "20",
         "--json", "number,title"], Path.cwd(), 20)
    if code != 0:
        result = {"state": "error", "count": 0,
                  "note": (err or "gh 조회 실패").strip().splitlines()[-1][:160]}
    else:
        try:
            items = json.loads(out or "[]")
        except ValueError:
            items = []
        result = {"state": "empty" if not items else "ok", "count": len(items),
                  "items": [{"number": i.get("number"), "title": str(i.get("title", ""))[:160]}
                            for i in items if isinstance(i, dict)]}
    with _cache_lock:
        _issue_cache[repo] = (now, result)
    return result


def collect_project_context(project: Dict[str, Any], max_chars: int = MAX_CONTEXT_CHARS,
                            refresh: bool = False) -> Dict[str, Any]:
    """이번 회의에 붙일 자료를 모은다(AGENTS.md → 최근 커밋 → git status → 열린 이슈)."""
    pid = project["id"]
    now = time.time()
    with _cache_lock:
        cached = _context_cache.get(pid)
    if cached and not refresh and now - cached[0] < CONTEXT_CACHE_SECONDS:
        return cached[1]

    root = Path(project["canonical_root"])
    sources: List[Dict[str, Any]] = []
    parts: List[str] = []
    if not root.is_dir():
        result = {"project_id": pid, "collected_at": iso_kst(now), "sources": [
            {"kind": "root", "label": "프로젝트 폴더", "state": "missing", "chars": 0,
             "note": "폴더가 없습니다."}], "total_chars": 0, "digest": "", "text": ""}
        return result

    agents_md = root / "AGENTS.md"
    if agents_md.is_file():
        try:
            body = agents_md.read_text(encoding="utf-8", errors="replace")
            sources.append({"kind": "agents", "label": "AGENTS.md", "state": "ok",
                            "chars": len(body)})
            parts.append("[AGENTS.md]\n" + body)
        except OSError as exc:
            sources.append({"kind": "agents", "label": "AGENTS.md", "state": "error",
                            "chars": 0, "note": str(exc)[:120]})
    else:
        sources.append({"kind": "agents", "label": "AGENTS.md", "state": "missing",
                        "chars": 0})

    code, out, err = run_fixed(["git", "log", "--oneline", "-15"], root, 12)
    if code == 0 and out.strip():
        commits = out.strip().splitlines()[:15]
        sources.append({"kind": "commits", "label": "최근 커밋", "state": "ok",
                        "chars": len(out), "count": len(commits)})
        parts.append("[최근 커밋]\n" + "\n".join(commits))
    else:
        sources.append({"kind": "commits", "label": "최근 커밋",
                        "state": "empty" if code == 0 else "error", "chars": 0,
                        "note": "git 저장소가 아닙니다" if code != 0 else "커밋 없음"})

    code, out, err = run_fixed(["git", "status", "--short", "--branch"], root, 12)
    if code == 0:
        lines = [ln for ln in out.splitlines() if ln.strip()]
        sources.append({"kind": "status", "label": "git status", "state": "ok" if lines else "empty",
                        "chars": len(out), "count": max(0, len(lines) - 1)})
        parts.append("[git status]\n" + ("\n".join(lines) if lines else "(변경 없음)"))
    else:
        sources.append({"kind": "status", "label": "git status", "state": "error",
                        "chars": 0, "note": "git 저장소가 아닙니다"})

    repo = project.get("issue_repo") or ""
    if repo:
        info = collect_issues(repo)
        sources.append({"kind": "issues", "label": f"열린 이슈 · {repo}", "state": info["state"],
                        "chars": 0, "count": info.get("count", 0), "note": info.get("note", "")})
        if info["state"] == "ok":
            body = "\n".join(f"#{i['number']} {i['title']}" for i in info.get("items", []))
            sources[-1]["chars"] = len(body)
            parts.append(f"[열린 이슈 · {repo}]\n" + body)
        elif info["state"] == "empty":
            parts.append(f"[열린 이슈 · {repo}]\n(열린 이슈 없음)")

    text = "\n\n".join(parts)
    truncated = False
    if len(text) > max_chars:
        text = text[:max_chars]
        truncated = True
    result = {
        "project_id": pid,
        "label": project["label"],
        "role": project.get("role", ""),
        "collected_at": iso_kst(now),
        "sources": sources,
        "total_chars": len(text),
        "truncated": truncated,
        "digest": hashlib.sha256(text.encode("utf-8")).hexdigest()[:16],
        "text": text,
    }
    with _cache_lock:
        _context_cache[pid] = (now, result)
    return result


# -- 이미지 첨부 -------------------------------------------------------


def sniff_image_ext(data: bytes) -> str:
    """내용(매직 바이트)으로 확장자를 정한다 — 이름·MIME 만 믿지 않는다."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if len(data) > 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return ""


def decode_image_payload(item: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], str]:
    """{data(base64|dataURL), name, mime} → {data(bytes), ext, mime, name}. 실패는 사유와 함께."""
    raw = item.get("data") or item.get("base64") or ""
    if not isinstance(raw, str) or not raw.strip():
        return None, "이미지 data(base64)가 비어 있습니다."
    text = raw.strip()
    if text.startswith("data:"):
        _, _, text = text.partition(",")
    try:
        blob = base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError):
        return None, "base64 를 해석하지 못했습니다."
    if not blob:
        return None, "이미지가 0바이트입니다."
    if len(blob) > MAX_IMAGE_BYTES:
        return None, f"이미지 한 장은 {MAX_IMAGE_BYTES // (1024 * 1024)}MB 이하여야 합니다."
    ext = sniff_image_ext(blob)
    if not ext:
        return None, "PNG · JPG · WEBP 만 첨부할 수 있습니다."
    name = str(item.get("name") or "").strip()[:120] or ("image" + ext)
    return {"data": blob, "ext": ext, "mime": IMAGE_EXTS[ext], "name": name}, ""


# --------------------------------------------------------------------- 작업 저장소


def bridge_feature(name: str) -> bool:
    return os.environ.get("OFFICE_" + name, "on").strip().lower() not in ("0", "off", "false")


class IdempotencyConflict(Exception):
    """A caller reused an existing handle for a different or unverifiable request."""


class ReplayedJob(Exception):
    def __init__(self, snapshot: Dict[str, Any]) -> None:
        self.snapshot = snapshot


class JobStore:
    """진행 중·완료된 작업을 메모리에 보관한다(최근 MAX_JOBS_KEPT 개).

    사용자 '작업 중단' 을 위해 job 마다 cancel_event(threading.Event) 를 두고,
    실행 중인 자식 프로세스(Popen) 핸들을 job_id 별로 모아 둔다. `cancel()` 이
    event 를 켜고 핸들을 프로세스 트리째 죽이며, 늦게 도착한 결과는 덮어쓰지 않는다.
    """

    def __init__(self, max_kept: int = MAX_JOBS_KEPT, max_active: int = MAX_ACTIVE_JOBS,
                 directory: Optional[Path] = None, agent_labels: Optional[dict] = None) -> None:
        self.agent_labels = agent_labels if agent_labels is not None else {k: AGENT_LABELS[k] for k in AGENT_ORDER}
        self._lock = threading.Lock()
        self._jobs: Dict[str, Dict[str, Any]] = {}
        self._procs: Dict[str, List[Any]] = {}      # job_id → 살아 있는 Popen 핸들
        self._threads: Dict[str, Any] = {}          # job_id → 실행 스레드(워치독 신호)
        self._max_kept = min(MAX_JOBS_KEPT, max(1, max_kept))
        self._max_active = min(max_active, self._max_kept)
        self._active = 0
        self._total = 0
        self._restored_at: Optional[str] = None
        self._restored_count = 0
        self._keyed_history: Dict[str, Dict[str, Any]] = {}
        self._prune_pending: set[str] = set()
        self._latest_id: Optional[str] = None
        self._closed = False          # 종료 정리 중 — 새 잡을 받지 않는다
        # 에이전트별 대기열(2026-12-13 말랑이 제보) — busy 라고 튕기지 않고 접수해 두었다가
        # 앞 작업이 끝나면 순서대로 깨운다. 큐에 있는 잡은 슬롯(_active)을 잡지 않는다.
        self._queue: List[str] = []
        self._dispatch_hook: Optional[Any] = None
        self._directory = directory
        if directory is not None:
            self._restore()

    def _event_locked(self, job: Dict[str, Any], kind: str, **payload: Any) -> None:
        """상태 변화 이벤트를 남긴다 — 화면은 같은 이벤트를 두 번 재생하지 않는다.

        이벤트 ID 는 (job_id, rev, index) 로 만든다: 스냅숏을 다시 받아도 같은 ID 면 과거 연출을 건너뛰게.
        """
        rev = int(job.get("rev", 1)) + 1
        job["rev"] = rev
        job["state_changed_at"] = time.time()
        events = job.setdefault("events", [])
        events.append({
            "id": f"{job['job_id']}:{rev}:{len(events)}",
            "type": kind,
            **({} if kind == "agent.progress" else {"rev": rev}),
            "at": iso_kst(job["state_changed_at"]),
            **payload,
        })
        # 진행 이벤트는 최근 20칸에서만 보관한다. 상태 전환 기록이 우선이다.
        if len(events) > 20:
            events[:-20] = [e for e in events[:-20] if e["type"] != "agent.progress"]
        if len(events) > MAX_JOB_EVENTS:
            oldest_progress = next((i for i, e in enumerate(events) if e["type"] == "agent.progress"), 0)
            del events[oldest_progress]

    # -- 대기열(queue) -----------------------------------------------------
    def set_dispatch_hook(self, hook: Optional[Any]) -> None:
        """대기열에서 꺼낸 잡을 실제로 띄우는 콜백(서버가 run_job 스레드를 시작한다).

        JobStore 는 락 밖에서 이 훅을 부른다 — 훅이 다시 잡을 만들거나 끝낼 수 있기 때문이다.
        """
        self._dispatch_hook = hook

    def _busy_agents_locked(self) -> set:
        """아직 에이전트를 놓지 않은 작업이 붙잡고 있는 키 — 같은 키는 겹쳐 돌리지 않는다.

        status 만 보면 안 된다: 취소된 작업도 자식 CLI 가 끔기고 슬롯을 반환하기 전까지는
        그 에이전트를 잡고 있다. 그래서 '대기 중이 아닌데 슬롯을 아직 놓지 않은' 잡의 키를
        모두 센다(덕스 재검수 P1 — 취소 종료 중에 같은 에이전트의 새 지시가 끼어들었음).
        """
        busy: set = set()
        for job in self._jobs.values():
            if job.get("status") == "queued" or job.get("slot_released"):
                continue
            busy.update((job.get("agents") or {}).keys())
        return busy

    def _queue_position_locked(self, job: Dict[str, Any]) -> Optional[int]:
        if job.get("status") != "queued":
            return None
        try:
            return self._queue.index(job["job_id"]) + 1
        except ValueError:
            return None

    def queue_state_locked(self) -> Dict[str, Any]:
        """대기열 현황 — 에이전트별 순번을 포함해 화면이 '몇 번째'라고 말할 수 있게 한다."""
        by_agent: Dict[str, int] = {}
        positions: Dict[str, int] = {}
        rows: List[Dict[str, Any]] = []
        for job_id in list(self._queue):
            job = self._jobs.get(job_id)
            if not job or job.get("status") != "queued":
                continue
            positions[job_id] = len(rows) + 1
            for key in job.get("agents") or {}:
                by_agent[key] = by_agent.get(key, 0) + 1
            rows.append({
                "job_id": job_id,
                "rev": int(job.get("rev") or 1),
                "position": len(rows) + 1,
                "agents": list((job.get("agents") or {}).keys()),
                # 안건을 생략한 /exec 는 프롬프트 앞부분이 제목이 된다 — 공유되는 자리라 가린다.
                "topic": mask_tail(str(job.get("topic") or ""))[:120],
                "project_id": job.get("project_id", ""),
                "caller": office_callers.public_caller(job.get("caller")),
                "created_at": iso_kst(job.get("created_at")),
            })
        return {"total": len(rows), "by_agent": by_agent, "positions": positions, "jobs": rows}

    def queue_state(self) -> Dict[str, Any]:
        with self._lock:
            return self.queue_state_locked()

    def _dispatch_locked(self) -> List[Dict[str, Any]]:
        """지금 띄울 수 있는 대기 잡을 FIFO 순서로 꺼낸다(락 안에서만 부른다).

        조건: 빈 슬롯이 있고, 그 잡의 에이전트가 전부 놀고 있어야 한다. 순서를 지키되
        앞 잡이 붙잡은 에이전트 때문에 막히면 뒤의 다른 에이전트 잡을 먼저 띄운다.
        """
        started: List[Dict[str, Any]] = []
        if self._closed:
            return started
        while self._active < self._max_active:
            busy = self._busy_agents_locked()
            pick: Optional[Dict[str, Any]] = None
            for job_id in list(self._queue):
                job = self._jobs.get(job_id)
                if not job or job.get("status") != "queued":
                    self._queue.remove(job_id)
                    continue
                required = set(job["agents"])
                if required & busy:
                    busy.update(required)  # Preserve FIFO among overlapping councils.
                    continue
                pick = job
                break
            if pick is None:
                break
            self._queue.remove(pick["job_id"])
            pick["status"] = "running"
            pick["started_at"] = time.time()
            pick["queue_position"] = None
            pick["launched"] = True      # 훅이 이 잡의 워커를 띄운다(핸들러는 띄우지 않는다)
            self._active += 1
            self._event_locked(pick, "job.started")
            self._save_job_locked(pick)
            started.append(pick)
        if started:
            # 승각 대기자가 비대기 보관량을 늘렸다 — 지금 정리해야 상한이 200을 넘지 않는다.
            self._prune_locked()
        return started

    def pump(self) -> None:
        """슬롯이 비었을 때 대기열을 깨운다 — 락 밖에서 훅으로 실제 스레드를 띄운다."""
        with self._lock:
            started = self._dispatch_locked()
        self._launch_started(started)

    def _launch_started(self, started: List[Dict[str, Any]]) -> None:
        hook = self._dispatch_hook
        if not started or hook is None:
            return
        failed = False
        for job in started:
            try:
                ok = hook(job)
            except Exception as exc:  # noqa: BLE001 - 훅 실패가 다른 대기 잡을 막으면 안 된다
                reason = f"대기열 작업을 시작하지 못했습니다: {type(exc).__name__}: {exc}"
                self.abort_start(job["job_id"], reason)
                emit(f"[warn] {reason}")
                failed = True
                continue
            if ok is False:
                # 훅이 예외 대신 False 로 알려 온 경우(스레드 시작 실패)도 슬롯이 돌아왔다.
                failed = True
        if failed:
            # 시작 실패로 슬롯이 돌아왔다 — 다음 대기자를 바로 올린다.
            self.pump()

    def launch(self, job_id: str) -> bool:
        """이 작업의 워커를 띄울 책임을 딱 한 번만 가져간다(2026-12-13 덱스 리뷰 P1).

        new 작업은 create 직후 핸들러가, 대기 작업은 pump→훅이 띄운다. 그 사이에 앞 작업이
        끝나 대기 작업이 승격되면 **두 경로가 같은 잡의 워커를 각각 띄울 수 있었다**
        (같은 job_id 워커 2개 · 모의 시험으로 재현). 그래서 시작 책임을 락 안에서 한 번만
        주장하고, 진 쪽은 스레드를 띄우지 않는다.
        """
        with self._lock:
            job = self._jobs.get(job_id)
            if not job or job.get("status") != "running" or job.get("launched"):
                return False
            job["launched"] = True
            return True

    def attach_worker(self, job_id: str, thread: Any) -> None:
        """잡을 돌리는 스레드를 등록한다 — 워치독이 '스레드는 죽었는데 running' 을 찾는다.

        스레드를 띄우자마자 잡이 끝나는 경합에서는 등록하지 않는다(죽은 스레드 누적 방지).
        """
        with self._lock:
            job = self._jobs.get(job_id)
            if not job or job.get("status") != "running":
                return
            self._threads[job_id] = thread

    def _release_slot_locked(self, job: Optional[Dict[str, Any]]) -> bool:
        """슬롯을 정확히 한 번만 돌려준다(워치독·종료·늦은 후처리 경합 방지)."""
        if not job or job.get("slot_released"):
            return False
        job["slot_released"] = True
        self._active = max(0, self._active - 1)
        return True

    def abort_start(self, job_id: str, reason: str) -> None:
        """잡을 실행할 스레드를 띄우지 못했을 때: 슬롯을 돌려주고 실패로 남긴다."""
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return
            now = time.time()
            for key, agent in job["agents"].items():
                if agent.get("status") in ("pending", "running"):
                    agent.update(status="error", error=reason)
                    job["errors"][key] = reason
            if job.get("status") == "running":
                job["status"] = "error"
                job["finished_at"] = now
                job["minutes"] = {"status": "failed", "path": "", "markdown": ""}
                self._event_locked(job, "job.finished", outcome="failed", reason=reason)
            self._release_slot_locked(job)
            self._threads.pop(job_id, None)
            self._save_job_locked(job)
            self._prune_locked()

    def reap_stale(self, grace: float = STALE_JOB_GRACE_SECONDS) -> List[str]:
        """running 에 고착된 잡을 회수한다(스레드 사망·제한 시간 초과).

        반환: 회수한 job_id 목록. 프로세스 정리는 lock 밖에서 한다.
        """
        now = time.time()
        reaped: List[str] = []
        procs_to_kill: List[Any] = []
        with self._lock:
            for job in list(self._jobs.values()):
                if job.get("status") != "running":
                    continue
                worker = self._threads.get(job["job_id"])
                dead = worker is not None and not worker.is_alive()
                limit = float(job.get("timeout") or 0)
                over = limit > 0 and (now - float(job.get("started_at") or now)) > limit + grace
                if not (dead or over):
                    continue
                reason = ("작업 스레드가 예기치 않게 끝났습니다." if dead
                          else f"제한 시간({int(limit)}s)을 넘겨 강제 회수했습니다.")
                event = job.get("cancel_event")
                if isinstance(event, threading.Event):
                    event.set()          # 남은 에이전트가 새 CLI 를 띄우지 않게
                for key, agent in job["agents"].items():
                    if agent.get("status") in ("pending", "running"):
                        agent.update(status="error", error=reason)
                        job["errors"][key] = reason
                job["status"] = "error"
                job["finished_at"] = now
                job["reaped"] = True
                job["minutes"] = {"status": "failed", "path": "", "markdown": ""}
                self._event_locked(job, "job.finished", outcome="failed", reason=reason)
                self._release_slot_locked(job)
                self._threads.pop(job["job_id"], None)
                procs_to_kill.extend((job["kind"], proc) for proc in self._procs.pop(job["job_id"], []))
                self._save_job_locked(job)
                reaped.append(job["job_id"])
            if reaped:
                self._prune_locked()
        for kind, proc in procs_to_kill:
            office_loop.stop_process(kind, proc)
        return reaped

    def _save_job_locked(self, job: Dict[str, Any], *, required: bool = False) -> bool:
        if self._directory is None:
            return True
        path = self._directory / (job["job_id"] + ".json")
        data = {k: v for k, v in job.items() if k not in ("cancel_event", "_progress_clock", "restored",
                                                          "_prompts", "_loop")}
        try:
            write_private_text(path, json.dumps(data, ensure_ascii=False))
        except OSError as exc:
            if required:
                raise OfficeStorageError("작업 복구 파일을 저장하지 못했습니다.") from exc
            emit(f"[warn] {job['job_id']} 복구 파일 갱신 실패: {exc}")
            return False
        return True

    def _read_checkpoint(self, path: Path) -> Dict[str, Any]:
        job = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(job, dict) or job.get("job_id") != path.stem:
            raise ValueError("작업 ID 불일치")
        if job.get("status") not in ("running", "queued", "done", "canceled", "error"):
            raise ValueError("작업 상태 오류")
        if not isinstance(job.get("topic"), str) or not isinstance(job.get("kind"), str):
            raise ValueError("작업 제목 또는 종류 오류")
        if any(not isinstance(job.get(key), dict) for key in ("agents", "answers", "errors", "minutes")):
            raise ValueError("작업 결과 형식 오류")
        if any(not isinstance(agent, dict) or not isinstance(agent.get("status"), str)
               for agent in job["agents"].values()):
            raise ValueError("에이전트 상태 오류")
        if any(not isinstance(answer, str) for answer in job["answers"].values()):
            raise ValueError("답변 형식 오류")
        events = job.get("events")
        if events is None:
            job["events"] = []
        elif not isinstance(events, list) or any(not isinstance(e, dict) or "type" not in e for e in events):
            raise ValueError("작업 이벤트 형식 오류")
        if job.get("created_at") is None:
            job["created_at"] = path.stat().st_mtime
        try:
            for key in ("created_at", "started_at", "finished_at", "canceled_at"):
                stamp = job.get(key)
                if stamp is None and key in ("started_at", "finished_at", "canceled_at"):
                    continue
                if type(stamp) not in (int, float):
                    raise ValueError("작업 시각 형식 오류")
                iso_kst(stamp)
            job["rev"] = int(job.get("rev") or 1)
            self._snapshot_locked(job)
        except (OverflowError, OSError) as exc:
            raise ValueError("작업 시각 오류") from exc
        return job

    def _restore(self) -> None:
        try:
            paths = list(self._directory.iterdir())
        except FileNotFoundError:
            return
        except OSError as exc:
            emit(f"[warn] 작업 복구 폴더 읽기 실패: {exc}")
            return
        now = time.time()
        for path in paths:
            if not path.match("job_*.json"):
                continue
            try:
                job = self._read_checkpoint(path)
            except (OSError, ValueError, TypeError, AttributeError, KeyError, RecursionError) as exc:
                emit(f"[warn] 회의 복구 건너뜀 · {path.name}: {exc}")
                continue
            job.update(restored=True, slot_released=True, cancel_event=threading.Event())
            if job["status"] == "running":
                self._mark_canceled_locked(job, now, RESTART_INTERRUPTED_REASON)
                self._save_job_locked(job)
            elif job["status"] == "queued":
                # 대기 중이던 지시는 브리지가 재시작됐다고 저절로 실행할 수 없다 —
                # 돌리지 않고 정직하게 취소로 남긴다(화면에서 사라지지 않게).
                job.update(status="canceled", canceled_at=job.get("queued_at") or now,
                           finished_at=now, interrupted=True,
                           interrupted_reason=RESTART_INTERRUPTED_REASON,
                           queue_restored_canceled=True)
                job["minutes"] = {"status": "canceled", "path": "", "markdown": ""}
                for key, agent in job["agents"].items():
                    if agent.get("status") in ("pending", "running"):
                        agent.update(status="error", canceled=True,
                                     error=f"{RESTART_INTERRUPTED_REASON}으로 대기열이 취소되었습니다.")
                self._event_locked(job, "job.canceled", keys=list(job["agents"]))
                self._save_job_locked(job)
            self._jobs[path.stem] = job
            self._total = max(self._total, self._recorded_total(job))
        self._total = max(self._total, len(self._jobs))
        self._prune_locked()
        self._restored_count = len(self._jobs)
        if self._restored_count:
            self._restored_at = iso_kst(now)
        newest = max(self._jobs.values(), key=self._job_sort_key, default=None)
        self._latest_id = newest["job_id"] if newest else None

    @staticmethod
    def _recorded_total(job: Dict[str, Any]) -> int:
        count = job.get("accepted_total")
        return count if type(count) is int else 0

    def _job_sort_key(self, job: Dict[str, Any]) -> Tuple[float, int, str]:
        return job["created_at"], self._recorded_total(job), job["job_id"]

    def create(self, kind: str, topic: str, agents: List[str], timeout: int,
               project_id: str = "", project_label: str = "", cwd: str = "",
               context_digest: str = "", context_chars: int = 0,
               caller: Optional[Dict[str, Any]] = None,
               board_id: str = "", queue_if_busy: bool = False,
               prompts: Optional[Dict[str, str]] = None,
               loop: Any = None, task_kind: str = "", request_key: str = "",
               request_input: Optional[dict] = None,
               stall_after_s: Optional[int] = None) -> Optional[Dict[str, Any]]:
        """새 작업을 만든다. 반환 None 은 '자리가 없다'는 뜻이다.

        queue_if_busy=True(단건 지시 /exec)면 자리가 없을 때 거절하지 않고 status="queued"
        로 접수해 job_id 를 바로 돌려준다. 그 잡은 슬롯(_active)을 잡지 않고 대기열에 서서
        앞 작업이 끝나면 JobStore.pump() 가 깨운다 — 화면에는 순번이 그대로 보인다.
        """
        with self._lock:
            if self._closed:
                return None
            job_id = "job_" + uuid.uuid4().hex[:12]
            # Hash caller inputs only. Auto-collected context and board messages can
            # change after completion and must not turn a genuine retry into a conflict.
            identity = [kind, topic, agents, timeout, project_id, board_id,
                        request_input if request_input is not None else (prompts or {})]
            # Keep the checkpoint fingerprint for pre-image jobs byte-for-byte.
            if task_kind:
                identity.append(task_kind)
            fingerprint = hashlib.sha256(json.dumps(
                identity, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()
            if request_key:
                owner = office_callers.public_caller(caller)["id"]
                # A returned job ID is also a valid retry handle for its original caller.
                existing = self._lookup_locked(request_key)
                if not existing or existing["caller"]["id"] != owner:
                    digest = hashlib.sha256((owner + "\0" + request_key).encode()).hexdigest()
                    job_id = "job_" + digest[:32]
                    existing = self._lookup_locked(job_id)
                if existing:
                    if (office_callers.public_caller(existing.get("caller"))["id"] != owner
                            or existing.get("request_fingerprint") != fingerprint):
                        raise IdempotencyConflict
                    raise ReplayedJob(self._snapshot_locked(existing))
            slots_full = self._active >= self._max_active
            agent_busy = bool(set(agents) & self._busy_agents_locked())
            # 같은 에이전트의 지시가 이미 기다리고 있으면 새 지시는 뒤로 선다(새치기 금지).
            waiting = any(set(agents) & set((self._jobs.get(jid) or {}).get("agents") or {})
                          for jid in self._queue)
            if not queue_if_busy:
                # 기존 계약(회의·로컬 지시): 슬롯만 본다 — 가득 차면 None(호출부가 429).
                if slots_full:
                    return None
                queued = False
            else:
                # 단건 지시(/exec): 에이전트가 바쁘거나 슬롯이 차도 접수해 대기열에 둔다.
                queued = slots_full or agent_busy or waiting
                if queued and len(self._queue) >= MAX_QUEUED_JOBS:
                    return None      # 대기열 상한 — 유한한 자원임을 숨기지 않는다(호출부 429)
            now = time.time()
            job: Dict[str, Any] = {
                "job_id": job_id,
                "request_fingerprint": fingerprint,
                "accepted_total": self._total + 1,
                "kind": kind,
                "status": "queued" if queued else "running",
                "topic": topic,
                "created_at": now,
                # 대기 중인 잡은 아직 시작하지 않았다 — '시작 시각'은 워커를 띄울 때 적는다.
                "started_at": None if queued else now,
                "queued_at": now if queued else None,
                "queue_position": None,
                "finished_at": None,
                "timeout": timeout,
                "stall_after_s": stall_after_s,
                "project_id": project_id,
                "project_label": project_label,
                "cwd": cwd,
                "context_digest": context_digest,
                "context_chars": context_chars,
                # 누가 시켰는지(외부 AI·PC 화면)와 연결된 공유 안건.
                "caller": office_callers.public_caller(caller),
                "board_id": board_id,
                "agents": {
                    key: {
                        "label": self.agent_labels.get(key, key),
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
                "cancel_event": threading.Event(),
                "canceled_at": None,
                # 상태 계약 — 스냅숏마다 같은 이름으로 나간다.
                "schema_version": SCHEMA_VERSION,
                "rev": 1,
                "events": [],
                "reaped": False,
                "slot_released": False,
                "launched": False,        # 워커를 띄울 책임을 아직 아무도 가져가지 않았다
            }
            # 대기열에서 깨어날 때 프롬프트·루프를 그대로 쓸 수 있게 붙여 둔다(저장 안 함).
            job["_prompts"] = dict(prompts or {})
            job["_loop"] = loop
            if task_kind:
                job["task_kind"] = task_kind
            if queued:
                self._queue.append(job_id)
                job["queue_position"] = len(self._queue)
                self._event_locked(job, "job.queued", position=job["queue_position"])
            else:
                self._event_locked(job, "job.started")
            if kind == "loop":
                job["artifacts"] = str(Path(tempfile.gettempdir()) / f"council-loop-{job_id}")
            try:
                self._save_job_locked(job, required=True)
            except OfficeStorageError:
                # 저장에 실패했으면 큐에도 남기지 않는다(유령 대기 건이 순번을 밀어내지 않게).
                if job_id in self._queue:
                    self._queue.remove(job_id)
                raise
            if not queued:
                self._active += 1
            self._total += 1
            self._jobs[job_id] = job
            self._latest_id = job_id
            self._prune_locked()
            return job

    def mark_running(self, job_id: str, key: str) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job or job["status"] != "running":
                return
            agent = job["agents"].get(key)
            if agent and agent["status"] == "pending":
                agent["status"] = "running"
                job.setdefault("_progress_clock", {})[key] = (time.monotonic(), None)
                self._event_locked(job, "agent.changed", agent=key, status="running")

    def set_agent_model(self, job_id: str, key: str, model: Dict[str, Any]) -> None:
        """실행 전에 요청 모델을 붙여 둔다 — 실행 중 인스펙터도 모델을 보여 줄 수 있게.

        실제 적용 여부는 finish_agent 가 결과(사본·폴백)로 다시 덮어쓴다.
        """
        if not isinstance(model, dict) or not model:
            return
        with self._lock:
            job = self._jobs.get(job_id)
            agent = job["agents"].get(key) if job and job["status"] == "running" else None
            if agent is not None:
                agent["model"] = dict(model)

    def note_progress(self, job_id: str, key: str, tail: str, chars: int, step: str) -> bool:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job or job["status"] != "running" or job.get("canceled_at") is not None:
                return False
            agent = job["agents"].get(key)
            if not agent or agent["status"] not in ("pending", "running"):
                return False
            now = time.monotonic()
            clocks = job.setdefault("_progress_clock", {})
            started, last_event = clocks.setdefault(key, (now, None))
            elapsed = max(0.0, now - started)
            progress = {"chars": chars, "elapsed_ms": int(elapsed * 1000), "step": step}
            tail = mask_tail(tail)
            agent.update(progress=progress, stream_tail=tail[-180:], chars=chars,
                         bps=round(chars / max(0.1, elapsed), 1), step=step)
            if last_event is not None and now - last_event < 0.5:
                job["rev"] += 1  # 이벤트를 생략해도 최신 레코드는 폴링할 수 있다.
                return False
            events = job["events"]
            events[:] = [e for e in events if not (e["type"] == "agent.progress" and e["agent"] == key)]
            if len(events) >= MAX_JOB_EVENTS and not any(e["type"] == "agent.progress" for e in events):
                job["rev"] += 1
                return False
            clocks[key] = (started, now)
            self._event_locked(job, "agent.progress", agent=key, tail=tail, **progress)
            return True

    def loop_progress(self, job_id: str, event: Dict[str, Any]) -> bool:
        """순차 회의의 한 발언을 저장한다. 같은 참가자가 다시 발언할 수 있다."""
        with self._lock:
            job = self._jobs.get(job_id)
            if not job or job["status"] != "running":
                return False
            key = event["agent"]
            agent = job["agents"].get(key)
            if agent:
                agent.update(stream_tail=event["tail"], step=event["step"])
                if event["step"] == "turn_start":
                    agent["status"] = "running"
                elif event["step"] == "turn_end":
                    agent["status"] = event["status"]
                    agent["chars"] = event["chars"]
                    agent["seconds"] = event["seconds"]
                    if event["status"] == "ok":
                        job["answers"][key] = event["tail"]
                        job["errors"].pop(key, None)
                        agent["error"] = ""
                    else:
                        agent["error"] = job["errors"][key] = event["tail"]
            if event.get("board_id"):
                job["board_id"] = event["board_id"]
            self._event_locked(job, "agent.progress", **event)
            self._save_job_locked(job)
            return True

    def finish_loop(self, job_id: str, result: Dict[str, Any], responses: Dict[str, str],
                    reason: str, transcript: str) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job and job["status"] == "running":
                job["loop_result"] = result
                job["board_id"] = result.get("board_id") or job["board_id"]
                for key, agent in job["agents"].items():
                    if key in responses:
                        agent.update(status="ok", error="")
                        job["errors"].pop(key, None)
                        if responses[key]:
                            job["answers"][key] = responses[key]
                    elif agent["status"] in ("pending", "running"):
                        agent.update(status="error", error=reason or "확인된 발언 없음")
                        job["errors"][key] = agent["error"]
                job["minutes"] = {"status": "saved" if transcript else "failed",
                                  "path": str(Path(job["artifacts"]) / "transcript.md") if transcript else "",
                                  "markdown": transcript}
                if reason:
                    job["errors"]["loop"] = reason
            self._finish_job_locked(job_id)
            started = self._dispatch_locked()
        self._launch_started(started)

    def finish_agent(self, job_id: str, key: str, status: str, output: str,
                     error: str, seconds: float,
                     model: Optional[Dict[str, Any]] = None) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job or job["status"] != "running":
                # 중단·워치독 회수 뒤에 늦게 도착한 결과는 종결 스냅숏을 덮지 않는다.
                return
            agent = job["agents"].get(key)
            if not agent:
                return
            if status == "canceled":
                status = "error"
                agent["canceled"] = True
                error = error or local_council.CANCEL_REASON
            text = output or ""
            if len(text) > MAX_OUTPUT_CHARS:
                text = text[:MAX_OUTPUT_CHARS] + f"\n\n…(이하 생략, 원문 {len(output):,}자)"
            agent["status"] = status
            agent["seconds"] = round(float(seconds or 0.0), 1)
            agent["chars"] = len(text)
            if model:
                # {"requested": …, "applied": true/false, "fallback": "cli_default", "reason": …}
                agent["model"] = model
            if text:
                job["answers"][key] = text
            if status == "ok":
                agent["error"] = ""
            else:
                short = (error or f"status={status}")[:2000]
                agent["error"] = short
                job["errors"][key] = short
            self._event_locked(job, "agent.changed", agent=key, status=agent["status"])
            self._save_job_locked(job)

    def finish_job(self, job_id: str) -> None:
        # 슬롯 반환과 다음 대기자 선택을 **한 락 구간**에서 한다.
        # (나누면 반환 직후 들어온 새 지시가 먼저 줄을 서 이미 기다리던 건을 새치기한다 — 덱스 리뷰 P2)
        with self._lock:
            self._finish_job_locked(job_id)
            started = self._dispatch_locked()
        self._launch_started(started)

    def _finish_job_locked(self, job_id: str) -> None:
        job = self._jobs.get(job_id)
        if not job:
            # 이미 정리된 잡(200건 상한 초과 등) — 다른 잡의 슬롯을 깎지 않는다.
            self._threads.pop(job_id, None)
            return
        if job.get("status") == "queued":
            # 대기 중인 잡은 슬롯을 잡고 있지 않다 — 슬롯 계산 없이 대기열에서 빼기만 한다.
            if job_id in self._queue:
                self._queue.remove(job_id)
            job["slot_released"] = True
            job["status"] = "canceled" if job.get("canceled_at") else "done"
            job["finished_at"] = job.get("finished_at") or time.time()
            self._event_locked(job, "job.finished", outcome=_job_outcome(job))
            self._save_job_locked(job)
            self._prune_locked()
            self._threads.pop(job_id, None)
            return
        if not self._release_slot_locked(job):
            # 워치독·시작 실패·이전 완료 처리가 끝낸 잡은 늦게 덮어쓰지 않는다.
            return
        if job["status"] == "canceled":
            # cancel() 이 이미 canceled·finished_at 을 남겼다 — 'done' 으로 덮지 않는다.
            job["canceled_finished"] = True
        elif job["status"] == "running":
            job["status"] = "done"
            job["finished_at"] = time.time()
        self._event_locked(job, "job.finished", outcome=_job_outcome(job))
        self._save_job_locked(job)
        self._prune_locked()
        self._threads.pop(job_id, None)

    # -- 사용자 중단 -------------------------------------------------------
    def cancel_event(self, job_id: str) -> Optional[threading.Event]:
        """이 작업의 취소 신호(없는 작업이면 None)."""
        with self._lock:
            job = self._jobs.get(job_id)
            event = job.get("cancel_event") if job else None
            return event if isinstance(event, threading.Event) else None

    def register_process(self, job_id: str, proc: Any) -> bool:
        """자식 프로세스를 job 에 등록한다. 이미 중단된 작업이면 즉시 죽이고 False."""
        kill_now = False
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                kill_now = True
            else:
                self._procs.setdefault(job_id, []).append(proc)
                event = job.get("cancel_event")
                kill_now = isinstance(event, threading.Event) and event.is_set()
        if kill_now:
            office_loop.stop_process(job["kind"] if job else "", proc)
            return False
        return True

    def unregister_process(self, job_id: str, proc: Any) -> None:
        with self._lock:
            procs = self._procs.get(job_id)
            if not procs:
                return
            try:
                procs.remove(proc)
            except ValueError:
                pass
            if not procs:
                self._procs.pop(job_id, None)

    def active_id(self) -> str:
        """지금 돌고 있는 작업(가장 최근에 시작한 running) job_id — 없으면 빈 문자열."""
        with self._lock:
            running = [j for j in self._jobs.values() if j["status"] == "running"]
            if not running:
                return ""
            return max(running, key=self._job_sort_key)["job_id"]

    def running(self) -> List[Dict[str, Any]]:
        """살아 있는 running 잡 + 그 스레드(종료 시 일괄 정리에 쓴다)."""
        with self._lock:
            return [{"job_id": j["job_id"], "worker": self._threads.get(j["job_id"])}
                    for j in self._jobs.values() if j["status"] == "running"]

    def close(self) -> List[Dict[str, Any]]:
        """신규 접수를 닫고, 정리해야 할 running 잡(id+스레드)을 락 안에서 확보해 돌려준다."""
        with self._lock:
            self._closed = True
            return [{"job_id": j["job_id"], "worker": self._threads.get(j["job_id"])}
                    for j in self._jobs.values() if j["status"] == "running"]

    def close_if_idle(self) -> bool:
        """예약 슬롯과 대기열이 비었을 때에만 새 접수를 원자적으로 닫는다."""
        with self._lock:
            if self._closed or self._active or self._queue:
                return False
            self._closed = True
            return True

    def run_if_idle(self, action: Callable[[], Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """잡 접수/대기열 승격과 터널 실행기 시작을 같은 락으로 직렬화한다."""
        with self._lock:
            if self._closed or self._active or self._queue:
                return None
            return action()

    def cancel_queued(self, reason: Optional[str] = None) -> List[str]:
        """대기열에 남은 지시를 일괄 취소한다(브리지 종료 정리용)."""
        with self._lock:
            ids = [jid for jid in list(self._queue)
                   if (self._jobs.get(jid) or {}).get("status") == "queued"]
            for jid in ids:
                job = self._jobs.get(jid)
                if job is None:
                    continue
                self._mark_canceled_locked(job, time.time(), reason)
                self._save_job_locked(job)
            # 대기 건이 '끝난 작업'으로 넘어왔으니 보관 상한을 다시 맞춘다.
            self._prune_locked()
            return ids

    def _mark_canceled_locked(self, job: Dict[str, Any], now: float,
                              interrupted_reason: Optional[str]) -> None:
        event = job.get("cancel_event")
        if isinstance(event, threading.Event):
            event.set()
        if job["job_id"] in self._queue:
            self._queue.remove(job["job_id"])
        was_queued = job.get("status") == "queued"
        job.update(status="canceled", canceled_at=now, finished_at=now)
        if was_queued:
            # 대기 중이던 잡은 슬롯을 돌려줄 것이 없다 — 바로 정리 대상으로 둔다.
            job["slot_released"] = True
        if interrupted_reason:
            job.update(interrupted=True, interrupted_reason=interrupted_reason)
            reason = f"{interrupted_reason}으로 응답 수신이 중단되었습니다."
            if job["minutes"].get("status") == "pending":
                job["minutes"]["status"] = "failed"
        else:
            reason = local_council.CANCEL_REASON
            job["minutes"] = {"status": "canceled", "path": "", "markdown": ""}
        blocked = []
        for key, agent in job["agents"].items():
            if agent.get("status") in ("pending", "running"):
                agent.update(status="error", canceled=True, error=reason)
                if agent.get("seconds") is None:
                    began = job.get("started_at") or now
                    agent["seconds"] = round(max(0.0, now - began), 1)
                job["errors"][key] = reason
                blocked.append(key)
        job["canceled_keys"] = blocked
        self._event_locked(job, "job.canceled", keys=blocked)

    def cancel(self, job_id: str, *, interrupted_reason: Optional[str] = None
               ) -> Tuple[str, Optional[Dict[str, Any]]]:
        """실행 중인 작업을 즉시 중단한다.

        돌려주는 것: (결과 상태, 스냅숏). 결과 상태는
          not_found(그런 작업 없음) / canceled(이번에 중단) /
          already_canceled·already_finished(이미 끝난 작업 — 멱등 처리).
        아직 끝나지 않은(pending·running) 에이전트는 status="error" + canceled=True +
        사유 "사용자 요청으로 중단됨" 으로 남기고, 이미 끝난 에이전트의 답변은 건드리지 않는다.
        """
        job_id = (job_id or "").strip()
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return "not_found", None
            status = job["status"]
            if status == "canceled":
                return "already_canceled", self._snapshot_locked(job)
            if status in ("done", "error"):
                return "already_finished", self._snapshot_locked(job)
            self._mark_canceled_locked(job, time.time(), interrupted_reason)
            released_early = False
            if (status == "running" and not job.get("launched")
                    and not job.get("slot_released")):
                # 아직 워커가 없으면 finish_job 이 슬롯을 돌려줄 수 없다 — 여기서 반환한다.
                # (접수 직후 launch() 전에 취소되면 슬롯이 영원히 잠기던 문제 — 덕스 재검수 P1)
                self._release_slot_locked(job)
                job["launched"] = True   # 핸들러가 이 잡을 다시 띄우지 않게
                released_early = True
            self._save_job_locked(job)
            self._prune_locked()      # 취소로 '끝난 작업'이 늘었으면 보관 상한을 맞춘다
            # 슬롯을 바로 돌려준 경우: 반환과 대기자 선택을 같은 락에서 한다(새치기 방지).
            started_after = self._dispatch_locked() if released_early else []
            procs = list(self._procs.get(job_id, []))
            snapshot = self._snapshot_locked(job)
        # 대기 중이던 잡을 취소했으면 대기열 순서만 당겨진다 — 다음 잡은 슬롯이 빌 때 올라간다.
        # (실행 중인 잡을 취소한 경우에는 여기서 다음 잡을 올리지 않는다 — 자식 CLI 가 아직
        #  살아 있어 같은 에이전트가 겹칠 수 있다. 그 잡의 워커가 끝나며 finish_job 이 이어받는다.)
        # 단, 워커가 없어 슬롯을 바로 돌려준 경우에는 위에서 같은 락으로 이미 다음 잡을 골랐다.
        if status == "queued":
            self.pump()
        if started_after:
            self._launch_started(started_after)
        # 프로세스 죽이기는 lock 밖에서 (taskkill·wait 가 오래 걸릴 수 있다).
        for proc in procs:
            office_loop.stop_process(job["kind"], proc)
        return "canceled", snapshot

    def _prune_locked(self) -> None:
        # 대기 중인 지시는 '끝난 작업 이력'이 아니다 — 보관 상한에서 빼야
        # 대기 건이 많은 날 방금 끝난 작업의 결과가 즉시 지워지지 않는다(덱스 리뷰 P1).
        queued_count = sum(1 for job in self._jobs.values() if job.get("status") == "queued")
        overflow = (len(self._jobs) - queued_count) - self._max_kept
        if overflow > 0:
            # **끝난 시각** 순으로 지운다(시작시각 순이 아니라).
            # 오래 돌다 방금 끝난 작업은 시작이 빨라도 결과를 읽을 시간을 먼저 준다 —
            # 시작 순으로 지우면 그 작업의 결과가 완료 즉시 사라졌다(덕스 재검수 P1).
            done = sorted((job for job in self._jobs.values() if job.get("slot_released")),
                          key=lambda job: (job.get("finished_at") or job.get("created_at") or 0.0,
                                           self._recorded_total(job), job["job_id"]))
            for job in done[:overflow]:
                job_id = job["job_id"]
                if re.fullmatch(r"job_[0-9a-f]{32}", job_id):
                    if self._directory:
                        archive = self._directory / "keyed"
                        try:
                            archive.mkdir(exist_ok=True)
                            (self._directory / (job_id + ".json")).replace(archive / (job_id + ".json"))
                        except OSError:
                            continue  # Keep the live record until archiving succeeds.
                    else:
                        self._keyed_history[job_id] = job
                self._jobs.pop(job_id)
                self._threads.pop(job_id, None)
                if self._directory is not None:
                    self._prune_pending.add(job_id)
            if self._latest_id not in self._jobs:
                latest = max(self._jobs.values(), key=self._job_sort_key, default=None)
                self._latest_id = latest["job_id"] if latest else None
        if not self._prune_pending:
            return
        # 구형 스냅숏 또는 시계 역행으로 누적 건수의 마지막 기록이 지워질 때 옮겨 둔다.
        anchor = max(self._jobs.values(), key=self._recorded_total, default=None)
        if anchor is not None and self._recorded_total(anchor) < self._total:
            if not self._save_job_locked({**anchor, "accepted_total": self._total}):
                return
            anchor["accepted_total"] = self._total
        for job_id in sorted(self._prune_pending):
            path = self._directory / (job_id + ".json")
            try:
                self._read_checkpoint(path)
                path.unlink(missing_ok=True)
            except FileNotFoundError:
                pass
            except OSError as exc:
                emit(f"[warn] 회의 복구 파일 정리 실패: {exc}")
                continue
            except (ValueError, TypeError, AttributeError, KeyError, RecursionError) as exc:
                emit(f"[warn] 손상된 회의 복구 파일 보존 · {path.name}: {exc}")
            self._prune_pending.discard(job_id)

    def record_board_answers(self, job_id: str, count: int) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job and count:
                job["board_answers_posted"] = count
                self._event_locked(job, "board.posted", count=count)
                self._save_job_locked(job)

    def set_minutes(self, job_id: str, status: str, path: str = "", markdown: str = "") -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job:
                job["minutes"] = {"status": status, "path": path, "markdown": markdown}
                self._save_job_locked(job)

    def _lookup_locked(self, job_id: str) -> Optional[Dict[str, Any]]:
        job = self._jobs.get(job_id) or self._keyed_history.get(job_id)
        if job or not self._directory or not re.fullmatch(r"job_[0-9a-f]{32}", job_id):
            return job
        # Fall back to the active checkpoint if startup skipped an unreadable file.
        for folder in (self._directory / "keyed", self._directory):
            try:
                return self._read_checkpoint(folder / (job_id + ".json"))
            except FileNotFoundError:
                continue
            except (OSError, ValueError, TypeError, KeyError) as exc:
                raise OfficeStorageError("멱등 키의 기존 기록을 확인할 수 없습니다.") from exc
        return None

    def snapshot(self, job_id: str, with_markdown: bool = False) -> Optional[Dict[str, Any]]:
        with self._lock:
            job = self._lookup_locked(job_id)
            if not job:
                return None
            return self._snapshot_locked(job, with_markdown)

    @staticmethod
    def _in_project(job: Dict[str, Any], project_id: Optional[str], include_blank: bool) -> bool:
        # project_id 없이 만든 작업(/exec 단건 지시)은 기본 프로젝트 소속으로 본다.
        own = job.get("project_id") or ""
        return not project_id or own == project_id or (include_blank and not own)

    def latest(self, project_id: Optional[str] = None,
               include_blank: bool = False) -> Optional[Dict[str, Any]]:
        with self._lock:
            if project_id:
                candidates = [j for j in self._jobs.values()
                              if self._in_project(j, project_id, include_blank)]
                if not candidates:
                    return None
                job = max(candidates, key=self._job_sort_key)
                return self._snapshot_locked(job)
            if not self._latest_id:
                return None
            job = self._jobs.get(self._latest_id)
            return self._snapshot_locked(job) if job else None

    def _snapshot_locked(self, job: Dict[str, Any], with_markdown: bool = False,
                         *, now: Optional[float] = None) -> Dict[str, Any]:
        now = time.time() if now is None else now
        end = job["finished_at"] or now
        # 대기 중이거나 아직 시작하지 않은 잡은 경과 시간 0으로 본다.
        began = job.get("started_at")
        elapsed = 0.0 if (job.get("status") == "queued" or not began) else max(0.0, end - began)
        minutes = dict(job.get("minutes") or {})
        if not with_markdown:
            minutes.pop("markdown", None)
        return {
            "schema_version": int(job.get("schema_version") or SCHEMA_VERSION),
            "rev": int(job.get("rev") or 1),
            "phase": _job_phase(job),
            "outcome": _job_outcome(job),
            "updated_at": iso_kst(end),
            "state_changed_at": iso_kst(self._last_change(job)),
            "events": [dict(e) for e in (job.get("events") or [])],
            "job_id": job["job_id"],
            "kind": job["kind"],
            "status": job["status"],
            "canceled": job["status"] == "canceled",
            "canceled_at": iso_kst(job.get("canceled_at")),
            **self._recovery_fields(job),
            "kind_label": KIND_LABELS.get(job["kind"], job["kind"]),
            **({"task_kind": job["task_kind"]} if job.get("task_kind") else {}),
            "topic": job["topic"],
            "created_at": iso_kst(job["created_at"]),
            "started_at": iso_kst(job.get("started_at")),
            "queued_at": iso_kst(job.get("queued_at")),
            "queue_position": self._queue_position_locked(job),
            "finished_at": iso_kst(job["finished_at"]),
            "elapsed": round(elapsed, 1),
            "timeout": job["timeout"],
            "stall_after_s": job.get("stall_after_s"),
            "timeout_starts_at": "started_at",
            "project_id": job.get("project_id", ""),
            "project_label": job.get("project_label", ""),
            "context_digest": job.get("context_digest", ""),
            "context_chars": job.get("context_chars", 0),
            "caller": office_callers.public_caller(job.get("caller")),
            "board_id": job.get("board_id", ""),
            "board_answers_posted": job.get("board_answers_posted", 0),
            **{k: job[k] for k in ("artifacts", "loop_result") if k in job},
            "agents": {k: {**v, "display_state": agent_display_state(v, job, now)}
                       for k, v in job["agents"].items()},
            "answers": dict(job["answers"]),
            "errors": dict(job["errors"]),
            "minutes": minutes,
            "poll": f"/jobs/{job['job_id']}",
        }

    @staticmethod
    def _recovery_fields(job: Dict[str, Any]) -> Dict[str, Any]:
        interrupted = bool(job.get("interrupted"))
        return {
            "interrupted": interrupted,
            "interrupted_reason": job.get("interrupted_reason") or (RESTART_INTERRUPTED_REASON if interrupted else None),
            "restored": bool(job.get("restored")),
        }

    def _recent_jobs_locked(self, project_id: Optional[str], include_blank: bool) -> List[Dict[str, Any]]:
        return sorted((job for job in self._jobs.values() if self._in_project(job, project_id, include_blank)),
                      key=self._job_sort_key, reverse=True)

    @staticmethod
    def _last_change(job: dict) -> float:
        return (job.get("state_changed_at") or job.get("finished_at") or
                job.get("started_at") or job.get("created_at") or 0.0)

    def _recent_row_locked(self, job: Dict[str, Any], now: float) -> Dict[str, Any]:
        end = job["finished_at"] or now
        began = job.get("started_at")
        elapsed = 0.0 if (job.get("status") == "queued" or not began) else max(0.0, end - began)
        agents = job["agents"]
        agent_status = {key: agent.get("status") for key, agent in agents.items()}
        return {
            "job_id": job["job_id"],
            "kind": job["kind"],
            "kind_label": KIND_LABELS.get(job["kind"], job["kind"]),
            "status": job["status"],
            "canceled": job["status"] == "canceled",
            **self._recovery_fields(job),
            "topic": job["topic"][:120],
            "created_at": iso_kst(job["created_at"]),
            "queued": job.get("status") == "queued",
            "queue_position": self._queue_position_locked(job),
            "started_at": iso_kst(job.get("started_at")),
            "elapsed": round(elapsed, 1),
            "timeout": job["timeout"],
            "stall_after_s": job.get("stall_after_s"),
            "project_id": job.get("project_id", ""),
            "caller": office_callers.public_caller(job.get("caller")),
            "board_id": job.get("board_id", ""),
            "ok_count": sum(1 for status in agent_status.values() if status == "ok"),
            "agent_count": len(agents),
            "outcome": _job_outcome(job),
            "finished_at": iso_kst(job["finished_at"]),
            "agent_names": [agent.get("label") or key for key, agent in agents.items()],
            "agents": [{"key": key, "label": agent.get("label") or key, "status": agent_status[key],
                        "display_state": agent_display_state(agent, job, now)}
                       for key, agent in agents.items()],
            "agent_status": agent_status,
            "error": next((_first_line(str(agent["error"]), 120) for agent in agents.values()
                           if agent.get("error")), ""),
        }

    def list_recent(self, limit: int = DEFAULT_JOBS_LIMIT, project_id: Optional[str] = None,
                    include_blank: bool = False) -> List[Dict[str, Any]]:
        with self._lock:
            now = time.time()
            jobs = self._recent_jobs_locked(project_id, include_blank)
            return [self._recent_row_locked(job, now) for job in jobs[:limit]]

    def recent_payload(self, limit: int, project_id: Optional[str], include_blank: bool) -> Dict[str, Any]:
        with self._lock:
            now = time.time()
            jobs = self._recent_jobs_locked(project_id, include_blank)
            return {**self._stats_locked(), "jobs": [self._recent_row_locked(job, now) for job in jobs[:limit]]}

    def live_view(self, project_id: Optional[str], include_blank: bool,
                  job_id: Optional[str]) -> Dict[str, Any]:
        with self._lock:
            now = time.time()
            jobs = self._recent_jobs_locked(project_id, include_blank)
            focus = self._jobs.get(job_id) if job_id else None
            if focus and not self._in_project(focus, project_id, include_blank):
                focus = None
            if focus is None and jobs:
                focus = jobs[0] if project_id else self._jobs.get(self._latest_id) or jobs[0]
            running = [job for job in jobs if job["status"] == "running"]
            # 에이전트 상태는 '이 화면에 보이는 작업'이 아니라 **모든 running 작업**에서 고른다.
            # (2026-12-13 제보: 다른 프로젝트·단건 지시가 돌고 있는데 화면엔 idle 로 보였음)
            global_running = sorted((job for job in self._jobs.values()
                                     if job.get("status") == "running"),
                                    key=self._job_sort_key, reverse=True)
            sources: Dict[str, str] = {}
            for job in [*global_running, *running, *([focus] if focus else []), *jobs]:
                if job.get("status") == "queued" and job is not focus:
                    continue          # 대기 중인 잡은 '일하는 중'의 근거가 아니다
                for key in self.agent_labels:
                    if key in job["agents"]:
                        sources.setdefault(key, job["job_id"])
                if len(sources) == len(self.agent_labels):
                    break
            source_ids = set(sources.values()) | {job["job_id"] for job in [*running, *global_running]}
            visible_ids = source_ids | {job["job_id"] for job in jobs[:DEFAULT_JOBS_LIMIT]}
            snapshots = {source_id: self._snapshot_locked(self._jobs[source_id], now=now)
                         for source_id in set(sources.values())}
            focus_snapshot = None
            if focus:
                focus_snapshot = snapshots.get(focus["job_id"]) or self._snapshot_locked(focus, now=now)
            live_jobs = [job for job in jobs if job["job_id"] in visible_ids]
            # 이 화면(프로젝트) 밖에서 도는 작업은 목록에 섮지 않고 따로 알린다 —
            # 화면 목록의 프로젝트 경계는 그대로 두고, 에이전트가 '일하는 중'인 이유는 숨기지 않는다.
            present = {job["job_id"] for job in live_jobs}
            foreign = [job for job in global_running if job["job_id"] not in present]
            queue = self.queue_state_locked()
            # rev digest 재료: 이 화면의 running·queued 와 화면 밖 running, 전역 큐 전부
            # (큐 순번만 바뀜도 폴링이 갱신되게).
            busy_ids = [(job["job_id"], int(job.get("rev") or 1), job.get("status"))
                        for job in live_jobs if job.get("status") in ("running", "queued")]
            seen_busy = {job_id for job_id, _, _ in busy_ids}
            busy_ids.extend((job["job_id"], int(job.get("rev") or 1), "running")
                            for job in foreign if job["job_id"] not in seen_busy)
            busy_ids.extend((row["job_id"], row["rev"], "queued")
                            for row in queue["jobs"] if row["job_id"] not in seen_busy)
            return {
                "now": now,
                "state_changed_at": iso_kst(max((self._last_change(item) for item in
                    [*live_jobs, *foreign, *([focus] if focus else [])]), default=0.0)),
                "job": focus_snapshot,
                "jobs": [self._recent_row_locked(job, now) for job in live_jobs],
                "foreign_ids": [job["job_id"] for job in foreign],
                "running_elsewhere": [
                    {"job_id": job["job_id"], "project_id": job.get("project_id", ""),
                     "status": job.get("status"), "kind": job.get("kind"),
                     "agents": list((job.get("agents") or {}).keys()),
                     "elapsed": round(max(0.0, now - (job.get("started_at") or now)), 1)}
                    for job in foreign],
                "sources": {key: snapshots[source_id] for key, source_id in sources.items()},
                "source_revs": [(job["job_id"], int(job.get("rev") or 1))
                                for job in live_jobs if job["job_id"] in source_ids],
                "busy_ids": busy_ids,
                "queue": queue,
                "stats": self._stats_locked(),
            }

    def _stats_locked(self) -> Dict[str, Any]:
        return {
            "active": self._active,
            "queued": len(self._queue),
            "total": self._total,
            "kept": len(self._jobs),
            "restored_at": self._restored_at,
            "restored_count": self._restored_count,
        }

    def stats(self) -> Dict[str, Any]:
        with self._lock:
            return self._stats_locked()


def _job_phase(job: Dict[str, Any]) -> str:
    """계약 phase — queued/running/finished."""
    status = job.get("status")
    if status == "running":
        return "running"
    if status == "queued":
        return "queued"
    return "finished"


def _job_outcome(job: Dict[str, Any]) -> Optional[str]:
    """계약 outcome — null/success/partial/failed/canceled.

    화면은 status 대신 이 값으로 피날레(성공 폭죽 / 실패 표시)를 고른다.
    직원이 전원 실패해도 status 는 done 이던 문제(A5)를 여기서 갈라낸다.
    """
    if job.get("reaped"):
        return "failed"
    if job.get("status") == "canceled":
        return "canceled"
    if job.get("status") == "running":
        return None
    if job.get("status") == "queued":
        return None
    if job.get("kind") == "loop":
        status = (job.get("loop_result") or {}).get("status")
        return "success" if status in office_loop.SUCCESS else "failed"
    agents = job.get("agents") or {}
    statuses = [str((info or {}).get("status") or "") for info in agents.values()]
    if not statuses:
        return None
    if any(s in ("pending", "running", "") for s in statuses):
        return None
    ok = sum(1 for s in statuses if s == "ok")
    if ok == len(statuses):
        return "success"
    return "partial" if ok else "failed"


# --------------------------------------------------------------------- 작업 실행


def job_spec(server: "OfficeBridgeServer", key: str, kind: str, task_kind: str = "") -> Dict[str, Any]:
    """작업 종류에 맞는 CLI 사본을 고른다.

    `/exec`(인증된 단건 실행 위임)만 실행 플래그를 더한 사본을 쓴다. 회의(`/run`)와
    PC 즉시 지시(`local-run`)는 네 명이 같은 폴더를 동시에 고치지 않도록 읽기전용 그대로다.
    """
    spec = server.presets[key]
    if str(kind or "") == "exec":
        if key == "gemini" and task_kind == office_job_policy.IMAGE_TASK:
            spec = office_job_policy.gemini_image_spec(spec)
        return local_council.exec_spec(key, spec)
    return spec


def run_agent(job_store: JobStore, job_id: str, key: str, spec: Dict[str, Any],
              prompt: str, timeout: int, cwd: str = "",
              stall_after_s: Optional[int] = None) -> None:
    """CLI 한 개를 비대화형으로 실행하고 결과를 작업에 기록한다.

    자식 프로세스 핸들을 job_id 목록에 등록해 두었다가 뺀다 — 사용자 '작업 중단' 이
    오면 JobStore.cancel() 이 그 핸들로 프로세스 트리를 죽인다.
    `spec` 이 `/exec` 용 사본(local_council.exec_spec)이면 파일 쓰기·셸·터미널이 열린 채로 돈다.
    stall_after_s 가 있으면 출력·파일 변화가 그 시간 동안 없을 때만 stall_timeout 으로 끊는다.
    """
    tmp_path = ""
    receipt_dir = None
    requested_model = str(spec.get("model_id") or "")
    image_model = spec.get("image_model")
    image_details = {"image_requested": image_model, "image_verified": False} if image_model else {}
    if requested_model:
        # 실행 전에 요청 모델을 적어 둔다 — 실행 중 인스펙터도 모델을 보여 줄 수 있게.
        job_store.set_agent_model(job_id, key, {"requested": requested_model,
                                               "applied": True, "source": "preset",
                                               "pending": True, **image_details})
    work_dir = Path(cwd) if cwd else REPO_ROOT
    try:
        if not work_dir.is_dir():
            raise FileNotFoundError("등록된 프로젝트 폴더를 찾지 못했습니다.")
        if image_model:
            receipt_dir = tempfile.TemporaryDirectory(prefix="office-image-receipts-")
            prompt += office_job_policy.image_receipt_instruction(Path(receipt_dir.name))
            if len(prompt) > MAX_PROMPT_CHARS:
                raise ValueError("이미지 작업 안내를 포함한 실행 프롬프트가 최대 길이를 넘었습니다.")
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as fh:
            fh.write(prompt)
            tmp_path = fh.name
        result = local_council.run_one(
            key, spec, prompt, tmp_path, timeout, cwd=work_dir,
            cancel_event=job_store.cancel_event(job_id),
            on_spawn=lambda proc: job_store.register_process(job_id, proc),
            on_exit=lambda proc: job_store.unregister_process(job_id, proc),
            on_chunk=lambda chunk, meta: job_store.note_progress(
                job_id, key, meta["tail"], meta["chars"], meta["step"]),
            model_fallback=False if spec.get("strict_model") else None,
            stall_after_s=stall_after_s,
        )
        if receipt_dir is not None:
            artifacts = office_job_policy.verified_image_artifacts(Path(receipt_dir.name), work_dir)
            result["model"].update(image_details, image_verified=bool(artifacts), image_artifacts=artifacts)
            if result.get("status") == "ok" and not artifacts:
                result.update(status="error", error="이번 작업의 이미지 생성 도구 영수증과 결과 파일을 확인할 수 없습니다.")
        if spec.get("strict_model") and result.get("status") not in ("ok", "canceled"):
            if result.get("status") == "missing" or local_council.model_rejection(result)[0]:
                result["model"]["applied"] = False
            result["error"] = (f"{requested_model} / {image_model} "
                               f"실행 실패: {result.get('error') or result['status']}")
    except Exception as exc:  # noqa: BLE001 - 어떤 실패든 상태로 남긴다
        job_store.finish_agent(job_id, key, "error", "", f"{type(exc).__name__}: {exc}", 0.0)
        return
    finally:
        if receipt_dir is not None:
            try:
                receipt_dir.cleanup()
            except OSError:
                emit(f"[warn] {job_id} 임시 이미지 영수증 폴더 정리 실패")
        if tmp_path:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass

    raw_status = str(result.get("status", "error"))
    status = {"ok": "ok", "timeout": "timeout", "stall_timeout": "stall_timeout",
              "canceled": "canceled"}.get(raw_status, "error")
    output = result.get("output", "") or ""
    error = result.get("error", "") or ""
    if status != "ok" and not error:
        error = f"status={raw_status}"
    job_store.finish_agent(job_id, key, status, output, error, result.get("seconds", 0.0),
                           model=result.get("model") if isinstance(result.get("model"), dict) else None)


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
        project_root = server.project_root(snap.get("project_id"))
        (project_root / "docs").mkdir(exist_ok=True)
        path = local_council.write_minutes(
            topic, results, project_root / "docs" / "01-meeting-notes",
            local_council.slugify(topic), [],
            "PC 로컬 CLI 4종 · 오픈라우터 과금 0원 · 뭉치 브리지", create_parents=False,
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
    where = f" · {job['project_label']}" if job.get("project_label") else ""
    try:
        server.add_timeline("job", f"회의 시작{where} · {mask_tail(str(job['topic'] or ''))[:80]}",
                            agent="mungchi")
        with ThreadPoolExecutor(max_workers=len(keys)) as pool:
            futures = {}
            for key in keys:
                server.jobs.mark_running(job_id, key)
                futures[key] = pool.submit(
                    run_agent, server.jobs, job_id, key,
                    job_spec(server, key, str(job.get("kind") or ""), job.get("task_kind", "")),
                    prompts[key], job["timeout"], job.get("cwd", ""),
                    job.get("stall_after_s"),
                )
            for key, future in futures.items():
                try:
                    future.result()
                except Exception as exc:  # noqa: BLE001
                    server.jobs.finish_agent(job_id, key, "error", "",
                                             f"{type(exc).__name__}: {exc}", 0.0)
    finally:
        # finalize_minutes 가 타어도 슬롯은 반드시 돌려준다(finish_job 이 active 를 내린다).
        try:
            snap = server.jobs.snapshot(job_id) or {}
            agents = snap.get("agents", {})
            ok_count = sum(1 for a in agents.values() if a.get("status") == "ok")
            stop_reason = snap.get("interrupted_reason") or "사용자 요청"
            for key, agent in agents.items():
                status = agent.get("status")
                label = AGENT_LABELS.get(key, key)
                if status == "ok":
                    server.add_timeline("agent", f"{label} 답변 도착 · {agent.get('seconds')}초 · "
                                                 f"{agent.get('chars'):,}자", agent=key)
                elif agent.get("canceled"):
                    server.add_timeline("agent", f"{label} 중단됨 · {stop_reason}", agent=key)
                else:
                    server.add_timeline("agent", f"{label} {status} · {agent.get('error', '')[:100]}",
                                        agent=key)
                model = agent.get("model") if isinstance(agent.get("model"), dict) else {}
                if model.get("requested") and model.get("fallback") == "cli_default":
                    # 최상위 모델이 이 PC의 CLI 에서 거부되면 숨기지 않고 화면에 남긴다.
                    server.add_timeline(
                        "system",
                        f"{label}: 모델 {model.get('requested')} 거부({model.get('reason') or '?'}) "
                        + ("→ 재시도 없이 중단" if model.get("rejected") else "→ CLI 기본값으로 실행"),
                        agent=key)
            if snap.get("status") == "canceled":
                # 중단된 회의는 회의록을 새로 쓰지 않는다 — 이미 끝난 답변은 스냅숏에 그대로 남아 있다.
                server.add_timeline("done", f"⏹️ {stop_reason}으로 작업 중단 · {snap.get('elapsed', 0)}초",
                                    agent="mungchi")
                emit(f"[{clock_kst()}] {job_id} 중단 · {snap.get('elapsed', 0)}s")
            elif snap.get("status") == "error" or snap.get("reaped"):
                # 워치독이 회수했거나 실패로 끝난 잡 — 깨진 회의록을 저장하지 않는다.
                server.jobs.set_minutes(job_id, "failed")
                server.add_timeline("done", f"⚠️ 비정상 종료 · {snap.get('elapsed', 0)}초 "
                                            "(회의록 저장 안 함)", agent="mungchi")
                emit(f"[{clock_kst()}] {job_id} 비정상 종료 · {snap.get('elapsed', 0)}s")
            elif agents and ok_count == 0:
                # 전원 실패(stall_timeout·timeout·error)도 성공 종료로 치지 않고 회의록을 저장하지 않는다.
                server.jobs.set_minutes(job_id, "failed")
                server.add_timeline("done", f"⚠️ 작업 실패 · 성공 0/{len(agents)} · {snap.get('elapsed', 0)}초 "
                                            "(회의록 저장 안 함)", agent="mungchi")
                emit(f"[{clock_kst()}] {job_id} 작업 실패 · 성공 0/{len(agents)} · {snap.get('elapsed', 0)}s")
            else:
                server.add_timeline("done", f"회의 종료 · 성공 {ok_count}/{len(agents)} · "
                                            f"{snap.get('elapsed', 0)}초", agent="mungchi")
                finalize_minutes(server, job_id)
                server.post_answers_to_board(job_id)
                emit(f"[{clock_kst()}] {job_id} 완료 · 성공 {ok_count}/{len(agents)} · {snap.get('elapsed', 0)}s")
        finally:
            server.jobs.finish_job(job_id)


# --------------------------------------------------------------------- 서버


class OfficeStorageError(OSError):
    """A message or job could not be saved to local storage."""


class OfficeBridgeServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"

    def server_bind(self) -> None:
        if os.name == "nt":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def __init__(self, address: Tuple[str, int], handler, *, token: str,
                 presets: Dict[str, Dict[str, Any]], token_file: Optional[Path],
                 tunnel_file: Optional[Path], state_file: Optional[Path],
                 save_minutes_enabled: bool = True,
                 projects: Optional[ProjectRegistry] = None,
                 inbox_dir: Optional[Path] = None,
                 allowed_origins: Optional[List[str]] = None,
                 callers_file: Optional[Path] = None,
                 board_file: Optional[Path] = None,
                 chef_state_dir: Optional[Path] = None) -> None:
        super().__init__(address, handler)
        self.token = token
        self.presets = {k: presets[k] for k in local_council.enabled_agents(presets)}
        self.agent_order = list(self.presets)
        self.agent_labels = {k: spec.get("label", k) for k, spec in self.presets.items()}
        self.token_file = token_file
        self.tunnel_file = tunnel_file
        self.state_file = state_file
        self.owner_approval_file = REPO_ROOT / "output/orca6finish/private/owner.key"
        self.approval_db = state_file.with_suffix(".approvals.sqlite3") if state_file else None
        if self.approval_db is not None:
            try:
                self.approval_db.parent.mkdir(parents=True, exist_ok=True)
                office_approvals.init_db(self.approval_db)
                restrict_to_owner(self.approval_db)
            except (office_approvals.ApprovalError, OSError):
                self.approval_db = None
                emit("[warn] 승인 원장 초기화 실패. 승인이 필요한 작업은 실행하지 않습니다.")
        # Keep coordination outside the replaceable JSON snapshot and job retention window.
        self.orca_db = state_file.with_suffix(".orca.sqlite3") if state_file else None
        if self.orca_db is not None:
            try:
                self.orca_db.parent.mkdir(parents=True, exist_ok=True)
                office_orca_lease.init_db(self.orca_db)
            except (office_orca_lease.LeaseError, OSError, sqlite3.Error):
                self.orca_db = None
                emit("[warn] 오르카 실행권 DB 초기화 실패. 지휘 상태 조회를 중지합니다.")
        self.save_minutes_enabled = save_minutes_enabled
        # 브라우저에서 브리지를 직접 부를 수 있는 추가 출처(로컬 포트·터널 도메인은 자동 포함).
        self.allowed_origins = list(DEFAULT_ALLOWED_ORIGINS) + [
            str(x).strip().rstrip("/") for x in (allowed_origins or []) if str(x).strip()
        ]
        self._watchdog_thread: Optional[threading.Thread] = None
        self._watchdog_stop: Optional[threading.Event] = None
        self.projects = projects or ProjectRegistry(None, REPO_ROOT)
        self.inbox_dir = inbox_dir or (REPO_ROOT / INBOX_FILES_DIR_NAME)
        try:
            self.inbox_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            emit(f"[warn] 첨부 폴더를 만들지 못했습니다: {exc}")
        self.jobs = JobStore(directory=state_file.with_suffix(".jobs") if state_file else None,
                             agent_labels=self.agent_labels)
        # 대기열에서 꺼낸 잡은 서버가 실제 스레드로 띄운다(JobStore 는 락 밖에서 부른다).
        self.jobs.set_dispatch_hook(self._launch_queued_job)
        self.started_at = time.time()
        # 외부 AI 명부(없으면 기존 단일 토큰만 통한다)와 공유 안건 보드.
        self.callers = office_callers.CallerRegistry(callers_file)
        self.board = office_board.BoardStore(board_file)
        self.talk = office_talk.TalkStore(root=REPO_ROOT)
        # 원격/로컬 접점 시각 — "터널이 살아 있었다"는 마지막 증거(원격 구분 신호).
        self._contact_lock = threading.Lock()
        self._last_local_ok_at: Optional[float] = None
        self._last_remote_ok_at: Optional[float] = None
        self._tunnel_child: Optional[Any] = None
        self._tunnel_restart_at: float = 0.0
        self.tunnel_watch = office_tunnel.TunnelWatch(
            self.tunnel_url, port=int(address[1]) if address and len(address) > 1 else None,
            on_change=self._on_tunnel_change)

        self._lock = threading.Lock()
        self._timeline: List[Dict[str, Any]] = []
        self._inbox: List[Dict[str, Any]] = []
        self._replies: List[Dict[str, Any]] = []
        self._shutdown_lock = threading.Lock()
        self._shutdown_requested = False
        self._orca_inflight = 0
        self._health_lock = threading.Lock()
        self._health_cache: Tuple[float, Optional[Dict[str, Any]]] = (0.0, None)
        self._auth_lock = threading.Lock()
        self.boot_id = uuid.uuid4().hex
        self._revision_path = state_file.with_suffix(".live-rev") if state_file else None
        self._revision_limit = self._revision_counter = 0
        if self._revision_path and bridge_feature("LIVE_REV"):
            try:
                self._revision_counter = int(self._revision_path.read_text(encoding="ascii"))
            except FileNotFoundError:
                # First migration has no recorded high-water mark.
                self._revision_counter = time.time_ns() // 1_000_000
        self._live_rev_lock = threading.Lock()
        self._live_revs: Dict[Tuple[Optional[str], Optional[str]], Tuple[str, int]] = {}
        self._auth_fail: Dict[str, List[float]] = {}
        self._load_state()
        self.chef = None
        self.chef_disabled_reason = ""
        self._chef_temp = None
        try:
            # 임시 포트의 브리지가 실제 작업을 복구하지 않도록 상태를 서버 수명에 한정한다.
            if address[1] == 0 and chef_state_dir is None and "CHEF_STATE_DIR" not in os.environ:
                self._chef_temp = tempfile.TemporaryDirectory(prefix="office-chef-")
                chef_state_dir = Path(self._chef_temp.name)
            self.chef = chef_api.build_chef_app(REPO_ROOT, state_dir=chef_state_dir,
                                                approval_db=self.approval_db, unified=True)
        except Exception as exc:
            if isinstance(exc, chef_api.ChefError) and exc.code == "instance_locked":
                self.chef_disabled_reason = exc.code
            reason = self.chef_disabled_reason or type(exc).__name__
            emit(f"[warn] 셰프 초기화 실패 ({reason}). 브리지는 계속 실행합니다.")

    def server_close(self) -> None:
        # 바인딩 중 실패하면 __init__이 끝나기 전에도 호출된다.
        try:
            if getattr(self, "chef", None) is not None:
                self.chef.close()
            if getattr(self, "_chef_temp", None) is not None:
                self._chef_temp.cleanup()
        finally:
            super().server_close()

    # -- 대기열 실행 -----------------------------------------------------
    def spawn_job_worker(self, job: Dict[str, Any], *, via: str = "external") -> bool:
        """잡 하나의 CLI 스레드를 띄우고 워커를 등록한다(핸들러·대기열 훅 공용).

        시작 책임은 `JobStore.launch()` 가 한 번만 배정한다 — 이 함수는 이미 책임을
        가져간 쪽만 부르므로 같은 job_id 에 워커가 두 개 뜨지 않는다(덕스 리뷰 P1).
        """
        job_id = job["job_id"]
        prompts = job.get("_prompts") or {}
        if not prompts:
            # 복구된 잡·테스트가 만든 잡처럼 프롬프트가 없으면 안건을 그대로 쓴다.
            prompts = {key: str(job.get("topic") or "") for key in job["agents"]}
        loop = job.get("_loop")
        try:
            if loop is None:
                worker = threading.Thread(target=run_job, args=(self, job, prompts), daemon=True)
            else:
                worker = threading.Thread(target=office_loop.run, args=(self, job, loop), daemon=True)
            worker.start()
        except Exception as exc:  # noqa: BLE001 - 스레드 생성/시작 실패로 슬롯을 잠그면 안 된다
            reason = f"작업 스레드를 시작하지 못했습니다: {type(exc).__name__}: {exc}"
            self.jobs.abort_start(job_id, reason)
            self.add_timeline("system", f"작업 시작 실패 · {reason}", agent="mungchi")
            emit(f"[warn] {reason}")
            return False
        self.jobs.attach_worker(job_id, worker)
        if via == "queue":
            self.add_timeline("job", f"대기열에서 시작 · {mask_tail(str(job['topic'] or ''))[:80]}",
                              agent="mungchi")
            emit(f"[{clock_kst()}] {job_id} 대기열에서 시작 · {', '.join(job['agents'])}")
        return True

    def _launch_queued_job(self, job: Dict[str, Any]) -> bool:
        """대기열에서 깨워진 잡을 띄우는 훅(JobStore.pump). 실패하면 False."""
        return self.spawn_job_worker(job, via="queue")

    # -- 워치독·종료 정리 -------------------------------------------------
    def start_watchdog(self, interval: float = WATCHDOG_INTERVAL_SECONDS) -> None:
        """고착 running 잡을 주기적으로 회수하는 백그라운드 스레드."""
        if self._watchdog_thread is not None and self._watchdog_thread.is_alive():
            return
        stop = threading.Event()
        self._watchdog_stop = stop

        def _loop() -> None:
            while not stop.wait(max(1.0, float(interval))):
                try:
                    for job_id in self.jobs.reap_stale():
                        self.add_timeline("system", f"고착 작업 회수 · {job_id}", agent="mungchi")
                        emit(f"[{clock_kst()}] {job_id} 워치독 회수(슬롯 반환)")
                    self.jobs.pump()   # 회수로 비운 슬롯에 대기열 작업을 올린다
                except Exception as exc:  # noqa: BLE001 - 워치독이 서비스를 죽이면 안 된다
                    emit(f"[warn] 워치독 오류: {type(exc).__name__}: {exc}")

        thread = threading.Thread(target=_loop, name="office-watchdog", daemon=True)
        thread.start()
        self._watchdog_thread = thread

    def stop_watchdog(self) -> None:
        if self._watchdog_stop is not None:
            self._watchdog_stop.set()

    # -- 원격 접점·터널 상태(2026-12-11 뮤즈 제보 P1) -----------------------
    def note_contact(self, is_local: bool) -> None:
        """요청이 실제로 닿았다는 사실을 시각으로 남긴다.

        터널이 끊기면 원격은 아무 응답도 못 받으므로, 서버가 아는 마지막 원격 접점이
        "언제까지 정상이었는지"의 유일한 증거다. IP 는 저장하지 않는다.
        """
        now = time.time()
        with self._contact_lock:
            if is_local:
                self._last_local_ok_at = now
            else:
                self._last_remote_ok_at = now

    def _contact_snapshot(self) -> Dict[str, Any]:
        now = time.time()
        with self._contact_lock:
            local = self._last_local_ok_at
            remote = self._last_remote_ok_at
        return {
            "last_local_ok_at": iso_kst(local),
            "last_remote_ok_at": iso_kst(remote),
            "remote_gap_seconds": (round(now - remote, 1) if remote else None),
        }

    def _live_tunnel_health(self) -> Dict[str, Any]:
        try:
            return self.tunnel_health()
        except Exception as exc:  # noqa: BLE001
            return {"state": office_tunnel.STATE_UNKNOWN, "url": "",
                    "reason": f"터널 상태를 읽지 못했습니다: {exc}"[:160],
                    "last_remote_ok_at": None, "remote_gap_seconds": None}

    def bridge_health(self) -> Dict[str, Any]:
        """이 서버가 살아 있다는 블록 — 원격은 성공 응답만으로 '브리지 정상'을 안다."""
        contact = self._contact_snapshot()
        return {
            "state": "up",
            "version": SERVICE_VERSION,
            "pid": os.getpid(),
            "uptime": round(time.time() - self.started_at, 1),
            "started_at": iso_kst(self.started_at),
            "last_local_ok_at": contact["last_local_ok_at"],
        }

    def tunnel_health(self) -> Dict[str, Any]:
        """터널 상태 블록 — ngrok 로컬 API 판정 + 공개 URL 자체 점검 + 마지막 원격 접점."""
        contact = self._contact_snapshot()
        snapshot = self.tunnel_watch.snapshot()
        snapshot["last_remote_ok_at"] = contact["last_remote_ok_at"]
        snapshot["remote_gap_seconds"] = contact["remote_gap_seconds"]
        return snapshot

    def _on_tunnel_change(self, previous: Dict[str, Any], current: Dict[str, Any]) -> None:
        before = str(previous.get("state") or "?")
        after = str(current.get("state") or "?")
        reason = str(current.get("reason") or "")
        kind = "system"
        if after == office_tunnel.STATE_OK:
            self.add_timeline(kind, f"터널 복구 · {after} ({before} → {after})", agent="mungchi")
            emit(f"[tunnel] 복구 {before} → {after}")
        else:
            self.add_timeline(kind, f"터널 상태 {before} → {after} · {reason}"[:200], agent="mungchi")
            emit(f"[tunnel] {before} → {after} · {reason}")

    def start_tunnel_watch(self) -> None:
        self.tunnel_watch.start()

    def stop_tunnel_watch(self) -> None:
        self.tunnel_watch.stop()
        child = self._tunnel_child
        self._tunnel_child = None
        if child is not None:
            try:
                local_council.kill_process_tree(child)
            except Exception:  # noqa: BLE001
                pass

    def restart_tunnel(self) -> Dict[str, Any]:
        """터널만 다시 연다(PC 로컬 전용). ngrok 에이전트가 살아 있는데 터널이 없을 때만.

        자동 스폰을 감시 스레드에 넣지 않는 이유: 중복 터널·이중 기동이 원격을 더 어지럽힌다.
        """
        state = self.tunnel_watch.snapshot().get("state")
        if state not in (office_tunnel.STATE_LOST, office_tunnel.STATE_MISMATCH):
            return {"ok": False, "state": state, "detail":
                    "터널을 다시 열 상황이 아닙니다(상태 " + str(state) + "). 폰이 아니라 PC 화면에서 확인하세요."}
        now = time.time()
        if now - self._tunnel_restart_at < TUNNEL_RESTART_COOLDOWN_SECONDS:
            return {"ok": False, "state": state, "detail": "방금 다시 열었습니다. 1분 뒤에 확인하세요."}
        if self._tunnel_child is not None and self._tunnel_child.poll() is None:
            return {"ok": False, "state": state, "detail": "터널을 다시 여는 중입니다."}
        script = REPO_ROOT / "scripts" / "launch_office.py"
        port = int(self.server_address[1])
        try:
            child = subprocess.Popen(
                [sys.executable, "-X", "utf8", str(script), str(port), "--tunnel-only"],
                cwd=str(REPO_ROOT), stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, creationflags=_detached_flags())
        except OSError as exc:
            return {"ok": False, "state": state, "detail": f"터널 실행기를 띄우지 못했습니다: {exc}"}
        self._tunnel_child = child
        self._tunnel_restart_at = now
        self.add_timeline("system", "터널 다시 열기 요청(PC 화면)", agent="mungchi")
        return {"ok": True, "state": state, "pid": child.pid,
                "detail": "터널을 다시 여는 중입니다. 20~40초 뒤 /health 의 tunnel.state 를 확인하세요."}

    def drain_jobs(self, timeout: float = 8.0) -> int:
        """종료 전 정리: 실행 중 잡을 모두 취소해 자식 CLI 프로세스 트리를 죽이고,
        스레드가 끝날 때까지 제한 시간만큼 기다린다. 반환: 취소한 잡 수."""
        running = self.jobs.close()          # 락 안에서 목록 확보 + 신규 접수 차단
        queued_canceled = self.jobs.cancel_queued(RESTART_INTERRUPTED_REASON)
        if queued_canceled:
            emit(f"[stop] 대기열 {len(queued_canceled)}건 취소 · 재시작 뒤 자동 실행하지 않습니다")
        workers = []
        canceled = 0
        for entry in running:
            state, _ = self.jobs.cancel(entry["job_id"], interrupted_reason=RESTART_INTERRUPTED_REASON)
            if state == "canceled":
                canceled += 1
            if entry.get("worker") is not None:
                workers.append(entry["worker"])
            elif state == "canceled":
                self.jobs.finish_job(entry["job_id"])
        deadline = time.time() + max(0.0, float(timeout))
        for worker in workers:
            worker.join(timeout=max(0.0, deadline - time.time()))
        if canceled:
            emit(f"[stop] 실행 중이던 작업 {canceled}건 취소 · 자식 CLI 정리 완료")
        return canceled

    # -- 타임라인 ---------------------------------------------------------
    def add_timeline(self, kind: str, text: str, agent: str = "",
                     caller: Optional[Dict[str, Any]] = None) -> None:
        entry = {"at": iso_kst(time.time()), "clock": clock_kst(), "kind": kind,
                 "agent": agent, "text": text}
        if caller:
            # 누가 부른 일인지(이름·아이콘) — 화면 작업 로그가 이 칸을 읽는다.
            entry["caller"] = office_callers.public_caller(caller)
        with self._lock:
            self._timeline.append(entry)
            if len(self._timeline) > MAX_TIMELINE:
                del self._timeline[:-MAX_TIMELINE]

    def post_answers_to_board(self, job_id: str) -> None:
        """board_id 가 붙은 회의의 답변을 공유 안건에 4대장 각자 이름으로 올린다."""
        snap = self.jobs.snapshot(job_id) or {}
        if not snap.get("board_id") or snap.get("board_answers_posted"):
            return
        authors = {key: {"id": key, "name": label, "icon": ""}
                   for key, label in self.agent_labels.items()}
        posted = office_board.post_job_answers(self.board, snap, authors)
        if posted:
            self.jobs.record_board_answers(job_id, posted)
            self.add_timeline("board", f"4대장 답변 {posted}건을 공유 안건에 올림", agent="mungchi")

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
            self._inbox = [m for m in inbox
                           if isinstance(m, dict) and (m.get("text") or m.get("images"))][-MAX_INBOX:]
        if isinstance(replies, list):
            self._replies = [r for r in replies if isinstance(r, dict) and r.get("text")][-MAX_REPLIES:]

    def _commit_messages_locked(self, inbox, replies) -> None:
        if self.state_file:
            payload = {"inbox": inbox, "replies": replies}
            try:
                write_private_text(self.state_file, json.dumps(payload, ensure_ascii=False, indent=1))
            except OSError as exc:
                raise OfficeStorageError("메모 상태를 디스크에 저장하지 못했습니다.") from exc
        self._inbox, self._replies = inbox, replies

    # -- 프로젝트 -------------------------------------------------------
    def project_root(self, project_id: Optional[str]) -> Path:
        """회의록 저장·cwd 에 쓸 프로젝트 루트(없으면 이 저장소)."""
        project = self.projects.get(project_id)
        if not project and not project_id:
            return REPO_ROOT
        if not project or not Path(project["canonical_root"]).is_dir():
            raise FileNotFoundError("등록된 프로젝트 폴더를 찾지 못했습니다.")
        return Path(project["canonical_root"])

    # -- 받은편지함 -------------------------------------------------------
    def add_inbox(self, text: str, images: Optional[List[Dict[str, Any]]] = None,
                  *, board_id: str = "", drive_url: str = "") -> Dict[str, Any]:
        """메모 + 이미지(base64 해석·검증 끝난 것)를 저장한다. 파일은 inbox_dir 에 쓴다."""
        msg_id = "msg_" + uuid.uuid4().hex[:10]
        saved: List[Dict[str, Any]] = []
        created: List[Path] = []
        try:
            for idx, img in enumerate(images or [], 1):
                stored = f"{msg_id}_{idx}{img['ext']}"
                path = self.inbox_dir / stored
                with path.open("xb") as stream:
                    created.append(path)
                    stream.write(img["data"])
                saved.append({"name": img["name"], "stored": stored, "mime": img["mime"],
                              "bytes": len(img["data"]), "path": str(path),
                              "url": f"/api/inbox/file/{stored}"})
            message = {
                "id": msg_id,
                "text": text,
                "created_at": iso_kst(time.time()),
                "clock": clock_kst(),
                "read_at": None,
                "images": saved,
                **({"board_id": board_id, "drive_url": drive_url} if board_id else {}),
            }
            with self._lock:
                self._commit_messages_locked((self._inbox + [message])[-MAX_INBOX:], self._replies)
        except OSError as exc:
            for path in created:
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    emit("[warn] 실패한 첨부의 임시 파일을 정리하지 못했습니다.")
            raise OfficeStorageError("첨부 또는 메모를 디스크에 저장하지 못했습니다.") from exc
        label = f"PC 메모 · {text[:80]}" if text else "PC 메모(이미지)"
        if saved:
            label += f" · 이미지 {len(saved)}장"
        self.add_timeline("inbox", label, agent="mungchi")
        return self.public_message(dict(message), local=True)

    @staticmethod
    def public_message(message: Dict[str, Any], local: bool) -> Dict[str, Any]:
        """원격(터널)에는 절대 경로를 내보내지 않는다."""
        item = dict(message)
        images = []
        for img in item.get("images") or []:
            row = {k: v for k, v in img.items() if k != "path"}
            if local:
                row["path"] = img.get("path", "")
            images.append(row)
        item["images"] = images
        return item

    def list_inbox(self, unread_only: bool = False, limit: int = 50,
                   local: bool = True) -> List[Dict[str, Any]]:
        with self._lock:
            items = [dict(m) for m in self._inbox if not unread_only or not m.get("read_at")]
        return [self.public_message(m, local) for m in items[-limit:]]

    def board_media(self, board_id: str) -> list:
        with self._lock:
            return [self.public_message(m, local=False) for m in self._inbox
                    if m.get("board_id") == board_id and m.get("drive_url")]

    def inbox_stats(self) -> Dict[str, int]:
        """받은편지함 집계 — 반드시 lock 안에서(순회 중 다른 스레드가 append 한다)."""
        with self._lock:
            pending = sum(1 for m in self._inbox if not m.get("read_at"))
            return {"pending": pending, "total": len(self._inbox)}

    def ack_inbox(self, ids: Optional[List[str]] = None) -> int:
        now = iso_kst(time.time())
        changed = 0
        with self._lock:
            inbox = [dict(m) for m in self._inbox]
            for message in inbox:
                if ids is not None and message["id"] not in ids:
                    continue
                if not message.get("read_at"):
                    message["read_at"] = now
                    changed += 1
            if changed:
                self._commit_messages_locked(inbox, self._replies)
        if changed:
            self.add_timeline("inbox", f"뭉치가 PC 메모 {changed}건 확인", agent="mungchi")
        return changed

    def add_reply(self, text: str, caller: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        reply = {
            "id": "rep_" + uuid.uuid4().hex[:10],
            "text": text,
            "created_at": iso_kst(time.time()),
            "clock": clock_kst(),
        }
        external = bool(caller) and caller.get("kind") == "external"
        if external:
            reply["caller"] = office_callers.public_caller(caller)
        with self._lock:
            self._commit_messages_locked(self._inbox, (self._replies + [reply])[-MAX_REPLIES:])
        who = caller.get("name") if external else "뭉치"
        self.add_timeline("reply", f"{who} 답장 · {text[:80]}", agent="mungchi", caller=caller)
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
    def cli_status(self, force: bool = False, *, cached_only: bool = False) -> Dict[str, Dict[str, Any]]:
        with self._health_lock:
            at, cached = self._health_cache
            if cached_only:
                return cached or {}
            if cached is not None and not force and time.time() - at < HEALTH_CACHE_SECONDS:
                return cached

        def probe(key: str) -> Tuple[str, Dict[str, Any]]:
            spec = self.presets[key]
            # 제미나이 슬롯은 agy 가 있으면 agy, 없으면 gemini 로 돈다.
            # /health 의 clis.gemini 에 실제 바이너리(binary)·버전을 그대로 보여 준다.
            info = local_council.probe_cli(spec)
            return key, {
                "installed": bool(info.get("installed")),
                "path": info.get("path") or "",
                "binary": info.get("binary") or spec["cmd"][0],
                "version": info.get("version") or "",
                "using_fallback": bool(info.get("using_fallback")),
                # 간부 회의에 실제로 붙는 모델(2026-12-03 회장 결정)을 화면에 보여 준다.
                "model": info.get("model") or "",
                "model_env": info.get("model_env") or "",
                "model_source": info.get("model_source") or "preset",
            }

        keys = self.agent_order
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
    def _live_rev(self, view: Tuple[Optional[str], Optional[str]],
                  job: Optional[Dict[str, Any]], recent_jobs: List[Dict[str, Any]],
                  board_stats: Dict[str, Any], callers: List[Dict[str, Any]],
                  source_revs: List[Tuple[str, int]], tunnel_state: str = "",
                  busy_ids: Optional[List[Tuple[str, int, str]]] = None) -> int:
        """화면 작업과 에이전트 원본 작업 rev, 보드 seq, 명부, 작업 목록 변경 때 rev를 올린다.

        각 화면의 digest가 바뀌거나 캐시에서 빠지면 전역 카운터에서 새 번호를 발급한다.
        영속 모드에서는 번호 구간을 먼저 저장해 재시작 뒤 같은 번호를 재사용하지 않는다.
        """
        job_id = str(job.get("job_id") or "") if job else ""
        job_rev = int(job.get("rev") or 0) if job else 0
        latest = recent_jobs[0] if recent_jobs else {}
        # calls·last_action·last_seen_ago 등 요청/시간마다 흔들리는 값은 넣지 않는다
        # (폴링 자체로 digest가 바뀌어 rev가 폭주하고 unchanged를 못 받는 회귀 방지).
        caller_sig = [
            (
                str(c.get("id") or ""),
                str(c.get("name") or ""),
                str(c.get("role") or ""),
                bool(c.get("enabled", True)),
                str(c.get("state") or ""),
            )
            for c in callers
        ]
        basis = json.dumps({
            "job_id": job_id,
            "job_rev": job_rev,
            "board": (
                int(board_stats.get("seq") or 0),
                int(board_stats.get("open") or 0),
                int(board_stats.get("total") or 0),
            ),
            "callers": caller_sig,
            "jobs": (
                len(recent_jobs),
                str(latest.get("job_id") or ""),
                str(latest.get("status") or ""),
            ),
            "source_revs": source_revs,
            "agent_states": [[a["display_state"] for a in row["agents"]] for row in recent_jobs],
            # running·queued 작업의 rev·상태 — 대기열 순번이 바뀌어도 화면이 갱신된다.
            "busy_ids": busy_ids or [],
            # 시간값(checked_at·gap)은 넣지 않는다 — 상태가 바뀔 때만 rev 가 오른다.
            "tunnel_state": str(tunnel_state or ""),
        }, ensure_ascii=False, separators=(",", ":"))
        digest = hashlib.sha1(basis.encode("utf-8")).hexdigest()
        with self._live_rev_lock:
            seen = self._live_revs.pop(view, None)
            if seen and seen[0] == digest:
                rev = seen[1]
            else:
                rev = max(self._revision_counter + 1, job_rev)
                if self._revision_path and rev > self._revision_limit and bridge_feature("LIVE_REV"):
                    # Reserve before publishing. A crash can skip numbers but cannot reuse one.
                    limit = rev + 4095
                    try:
                        write_private_text(self._revision_path, str(limit))
                    except OSError as exc:
                        raise OfficeStorageError("화면 리비전 저장 실패") from exc
                    self._revision_limit = limit
                self._revision_counter = rev
            self._live_revs[view] = (digest, rev)
            while len(self._live_revs) > LIVE_REV_VIEWS_KEPT:
                del self._live_revs[next(iter(self._live_revs))]
        return rev

    def live_payload(self, project_id: Optional[str] = None,
                     job_id: Optional[str] = None, rev: Optional[int] = None,
                     boot_id: Optional[str] = None) -> Dict[str, Any]:
        # 소속 없는 작업(/exec 에 project_id 생략)은 기본 프로젝트 화면에 함께 보인다.
        blank_ok = project_id == self.projects.default_id()
        requested_id = job_id.strip() if job_id else None
        view = self.jobs.live_view(project_id, blank_ok, requested_id)
        job = view["job"]
        now = view["now"]
        phase = _live_phase(job, now, DONE_HOLD_SECONDS)
        recent_jobs = view["jobs"]
        # 화면 밖(다른 프로젝트)에서 도는 작업 — 목록에는 싣지 않고 별도 칸으로만 알린다.
        running_elsewhere = view.get("running_elsewhere") or []
        if project_id:
            # 다른 프로젝트에서 도는 작업은 '상태'만 알리고 안건 원문은 이 화면에 싣지 않는다.
            for row in recent_jobs:
                own = row.get("project_id") or ""
                if own and own != project_id:
                    row["topic"] = mask_tail(str(row.get("topic") or ""))[:120]
                    row["foreign"] = True
        callers = self.callers.roster()
        board_stats = self.board.stats()
        pinned = requested_id if job and job["job_id"] == requested_id else None
        try:
            tunnel_state = self.tunnel_watch.snapshot().get("state") or ""
        except Exception:  # noqa: BLE001 - 상태 읽기가 폴링을 막으면 안 된다
            tunnel_state = ""
        current_rev = self._live_rev((project_id, pinned), job, recent_jobs, board_stats, callers,
                                     view["source_revs"], tunnel_state, view.get("busy_ids"))
        as_of = iso_kst(now)
        clock = {"snapshot_at": as_of, "state_changed_at": view["state_changed_at"],
                 "boot_id": self.boot_id, "stale_after_seconds": 10,
                 "stale": time.time() - now >= 10, "rev": current_rev, "phase": phase, "now": as_of, "clock": clock_kst(now),
                 "agents_as_of": as_of, "jobs_as_of": as_of}
        if boot_id == self.boot_id and rev == current_rev and (not job_id or pinned):
            return {"ok": True, "unchanged": True, **clock}
        agents: Dict[str, Dict[str, Any]] = {}
        queue = view.get("queue") or {"total": 0, "by_agent": {}, "jobs": []}
        if project_id:
            for row in queue.get("jobs") or []:
                own = row.get("project_id") or ""
                if own and own != project_id:
                    row["topic"] = ""      # 다른 프로젝트 안건 원문은 이 화면에 싣지 않는다
                    row["foreign"] = True
        visible_job_ids = {row["job_id"] for row in recent_jobs}
        for key in self.agent_order:
            source = view["sources"].get(key)
            entry = {
                "label": self.agent_labels.get(key, key),
                "state": "idle",
                "display_state": "idle",
                "status": "idle",
                "job_id": source["job_id"] if source else None,
                # office.talk.v1 id(exec:<job_id>) — 말풍선·톡방이 같은 id 로 대조한다.
                "talk_id": ("exec:%s" % source["job_id"]) if source else "",
                "seconds": None,
                "chars": 0,
                "stream_tail": "",
                "bps": None,
                "step": "",
                "model": "",
                "model_applied": False,
                "bubble": "",
                "topic": "",
            }
            if source:
                info = source["agents"][key]
                entry.update(stream_tail=info.get("stream_tail", ""), bps=info.get("bps"),
                             step=info.get("step", ""), chars=info.get("chars", 0))
                model = info.get("model") if isinstance(info.get("model"), dict) else {}
                # 무대 인스펙터가 "요청 모델·적용 여부"를 실제 값으로 보여 준다.
                entry["model"] = str(model.get("requested") or "")
                entry["model_applied"] = bool(model.get("applied"))
                status = info["status"]
                entry["status"] = status
                display = agent_display_state(info, source, now)
                entry.update(display_state=display, state="working" if display == "running" else display)
                if status in ("ok", "error", "timeout", "stall_timeout"):
                    entry.update(seconds=info.get("seconds"))
                    if status == "ok":
                        entry["bubble"] = bubble_summary(source["answers"].get(key, ""))
                    else:
                        entry["bubble"] = (info.get("error") or status)[:80]
                    entry["topic"] = source["topic"]
                if source.get("status") == "queued":
                    # 대기 중인 잡의 pending 에이전트는 '일하는 중'이 아니다(무대는 idle).
                    entry["state"] = "queued"
                # 이 화면 목록에 없는 작업(다른 프로젝트)에서 왔으면 그 사실을 숨기지 않는다.
                entry["foreign"] = source["job_id"] not in visible_job_ids
                if entry["foreign"]:
                    # 다른 프로젝트의 안건·답변 원문은 이 화면에 싣지 않는다(상태만 알린다).
                    entry.update(bubble="", topic="", stream_tail="", step="")
            # 이 에이전트에게 대기 중인 단건 지시가 있으면 몇 번째인지 그대로 보여 준다.
            queued_for_agent = queue["by_agent"].get(key, 0)
            entry["queue"] = queued_for_agent
            if queued_for_agent:
                head = next((row for row in queue["jobs"]
                             if key in (row.get("agents") or [])), None)
                entry["queue_head_job"] = head["job_id"] if head else None
                entry["queue_head_position"] = head["position"] if head else None
            agents[key] = entry
        stats = self.inbox_stats()
        active = self.projects.get(project_id)
        # 무대는 '고정 작업 하나'가 아니라 에이전트별 실제 작업을 합쳐 만든다(상태 불일치 수정).
        merged_entries: Dict[str, Any] = {}
        foreign_ids = set(view.get("foreign_ids") or [])
        for key, snapshot in (view.get("sources") or {}).items():
            info = (snapshot.get("agents") or {}).get(key)
            if info and snapshot.get("job_id") in foreign_ids:
                # 다른 프로젝트 작업은 상태·초만 — 오류·진행 문구는 무대에 싣지 않는다.
                info = {k: info.get(k) for k in ("status", "seconds", "chars")}
            if info:
                merged_entries[key] = {"info": info, "job": snapshot}
        studio_block = build_studio_merged(merged_entries, now_ts=now,
                                           job_id=(job or {}).get("job_id"), order=self.agent_order)
        return {
            "ok": True,
            **clock,
            "server": {"uptime": round(now - self.started_at, 1), **view["stats"]},
            "tunnel_url": self.tunnel_url(),
            # 원격 구분 신호(추가 칸). rev digest 에는 상태 문자열만 들어가 폴링으로는 오르지 않는다.
            "bridge": self.bridge_health(),
            "tunnel": self._live_tunnel_health(),
            "project": ({"id": active["id"], "label": active["label"]} if active else None),
            "projects": self.projects.list_public(local=False),
            "default_project_id": self.projects.default_id(),
            "jobs": recent_jobs,
            "adapter_slots": local_council.reserved_slots(),
            "running_elsewhere": running_elsewhere,
            "done_hold_seconds": int(DONE_HOLD_SECONDS),
            "job": job,
            "agents": agents,
            "queue": queue,
            # 야간 방송국의 무대·램프는 에이전트별 실제 작업을 합쳐 보여 준다.
            "studio": studio_block,
            "timeline": self.timeline_tail(40),
            "inbox": {"pending": stats["pending"], "total": stats["total"],
                      "items": self.list_inbox(False, 30, local=False)},
            "replies": self.list_replies(20),
            # 외부 AI 참여자 상태판과 공유 안건 요약(기존 칸은 그대로, 새 칸만 추가).
            "callers": callers,
            "board": {**board_stats, "topics": self.board.list_topics("open", limit=8)},
        }


def _detached_flags() -> int:
    """터널 실행기를 별도 프로세스 그룹으로 띄운다(윈도우 전용 플래그).

    DETACHED_PROCESS 는 쓰지 않는다 — stdin=PIPE 로 살려 두는 설계와 충돌한다.
    터널 실행기는 서버가 들고 있는 stdin 파이프가 닫힐 때(서버 종료) 스스로 정리된다.
    """
    if os.name != "nt":
        return 0
    return getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)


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


def _live_phase(job: Optional[Dict[str, Any]], now: float, hold: float) -> str:
    if not job:
        return "idle"
    if job.get("status") == "running":
        return "running"
    if job.get("status") == "queued":
        return "queued"
    finished = job.get("finished_at")
    if finished and now - _parse_iso(finished) >= hold:
        return "idle"
    return "finished"


def _studio_reason(info: Dict[str, Any], job: Dict[str, Any]) -> str:
    """blocked 한 줄 사유 — error 첫 줄 → 시간 초과 · Ns → 응답 없음 순서."""
    raw = _first_line(str(info.get("error") or ""), STUDIO_REASON_CHARS)
    if raw and raw.strip().lower() not in STUDIO_NOISE_REASONS:
        return raw
    if info.get("status") == "timeout":
        seconds = info.get("seconds")
        if isinstance(seconds, (int, float)) and seconds:
            return f"시간 초과 · {int(seconds)}s"
        limit = job.get("timeout")
        if isinstance(limit, (int, float)) and limit:
            return f"시간 초과 · {int(limit)}s"
    if info.get("status") == "stall_timeout":
        seconds = info.get("seconds")
        if isinstance(seconds, (int, float)) and seconds:
            return f"멈춤 감지 · {int(seconds)}s"
        return "멈춤 감지"
    return "응답 없음"


def build_studio(job: Optional[Dict[str, Any]], *, now_ts: float,
                 done_hold_seconds: float = DONE_HOLD_SECONDS) -> Dict[str, Any]:
    """야간 방송국이 읽는 `studio` 블록을 작업 스냅숏에서 계산한다.

    - 원본 job["agents"] 의 status 만 보고 성공(ok)과 실패(error/timeout)를 구분한다.
      (기존 `agents[key]["state"]` 는 하위 호환으로 그대로 둔다.)
    - 시계를 직접 읽지 않는다 — 테스트가 고정 시각을 넣는다.
    - 입력 job 은 수정하지 않는다.
    """
    entries = {key: {"info": info, "job": job} for key, info in ((job or {}).get("agents") or {}).items()}
    result = build_studio_merged(entries, now_ts=now_ts, done_hold_seconds=done_hold_seconds,
                                 job_id=(job or {}).get("job_id"))
    result.pop("merged")
    return result


def agent_display_state(info: dict, job: dict, now: float, hold: float = DONE_HOLD_SECONDS) -> str:
    if job.get("status") == "queued":
        return "queued"
    running = job.get("status") == "running"
    finished = job.get("finished_at")
    if isinstance(finished, str):
        finished = _parse_iso(finished)
    if not running and finished and now - finished >= hold:
        return "idle"
    status = info.get("status")
    if status == "running" and running:
        return "running"
    if status == "ok":
        return "done"
    if status in ("error", "timeout", "stall_timeout") or (running and status not in ("running", "pending")):
        return "blocked"
    return "idle"


def build_studio_merged(entries: Dict[str, Any], *, now_ts: float,
                        done_hold_seconds: float = DONE_HOLD_SECONDS,
                        job_id: Optional[str] = None, order=None) -> Dict[str, Any]:
    """여러 작업에 흩어진 에이전트 상태를 하나의 무대로 합친다(2026-12-13 상태 불일치 수정).

    기존 build_studio 는 '화면에 고정된 작업 하나'만 봐서, 다른 작업(단건 지시·다른 프로젝트)이
    돌고 있어도 무대는 전원 대기로 보였다. 여기서는 에이전트별로 **그 에이전트가 실제로 도는
    작업**의 기록을 골라(entries[key] = {"info":…, "job":…}) 상태를 만든다.
    """
    order = AGENT_ORDER if order is None else order
    states: Dict[str, Dict[str, Any]] = {
        key: {"state": "idle", "display_state": "idle", "state_label": STUDIO_STATE_LABELS["idle"],
              "reason": None, "seconds": None, "chars": 0}
        for key in order}
    progress: Dict[str, Any] = {}
    for key in order:
        row = entries.get(key) or {}
        info = row.get("info") or {}
        job = row.get("job") or None
        if not info and not job:
            continue
        display = agent_display_state(info, job or {}, now_ts, done_hold_seconds)
        state = "idle" if display == "queued" else display
        entry = states[key]
        entry["display_state"] = display
        entry["job_id"] = (job or {}).get("job_id")
        if display == "idle" and job and _live_phase(job, now_ts, done_hold_seconds) == "idle":
            continue
        entry["state"] = state
        entry["state_label"] = STUDIO_STATE_LABELS[state]
        entry["seconds"] = info.get("seconds") if isinstance(info.get("seconds"), (int, float)) else None
        entry["chars"] = int(info.get("chars") or 0)
        if state == "blocked":
            entry["reason"] = _studio_reason(info, job or {})
        if info.get("progress"):
            progress[key] = dict(info["progress"])

    counts = {state: 0 for state in STUDIO_STATES}
    for entry in states.values():
        counts[entry["state"]] += 1
    blocked_keys = [key for key in order if states[key]["state"] == "blocked"]
    blocked_line = None
    if blocked_keys:
        first = blocked_keys[0]
        blocked_line = f"{AGENT_LABELS.get(first, first)} · {states[first]['reason']}"
        if len(blocked_keys) > 1:
            blocked_line += f" · 외 {len(blocked_keys) - 1}명"
    if counts["running"]:
        mc_state = "running"
    elif counts["blocked"]:
        mc_state = "blocked"
    elif counts["done"]:
        mc_state = "done"
    else:
        mc_state = "idle"
    return {
        "job_id": job_id,
        "agents": states,
        "progress": progress,
        "counts": counts,
        "on_air": counts["running"] > 0,
        "blocked_line": blocked_line,
        "mc_state": mc_state,
        "total": len(order),
        "merged": True,
    }


# --------------------------------------------------------------------- HTTP 핸들러


class BridgeHandler(BaseHTTPRequestHandler):
    server_version = "MungchiOfficeBridge/1.0"
    protocol_version = "HTTP/1.1"

    # -- 로깅 -------------------------------------------------------------
    def log_message(self, fmt: str, *args: Any) -> None:
        try:
            # 주소창의 `?t=토큰` 이 표준 오류 로그에 남지 않게 쿼리 값은 가린다.
            text = re.sub(r"([?&](?:t|token)=)[^\s&\"']*", r"\1[가림]", fmt % args)
            # Orca query strings may contain rejected user input.
            text = re.sub(r"(/api/(?:orca|approvals)[^?\s\"]*)\?[^\s\"]*", r"\1", text)
            sys.stderr.write("[%s] %s %s\n" % (clock_kst(), self.address_string(), text))
        except Exception:  # noqa: BLE001
            pass

    # -- 라우팅 -----------------------------------------------------------
    def do_GET(self) -> None:  # noqa: N802
        self._dispatch("GET")

    def do_POST(self) -> None:  # noqa: N802
        self._dispatch("POST")

    def do_OPTIONS(self) -> None:  # noqa: N802
        # 브라우저 preflight — 출처가 허용목록에 없으면 CORS 헤더 없이 거절한다.
        if not self._origin_allowed():
            self.close_connection = True
            self._send_json(HTTPStatus.FORBIDDEN,
                            {"ok": False, "error": "origin_not_allowed",
                             "detail": "이 출처에서는 브리지를 부를 수 없습니다."})
            return
        self.send_response(HTTPStatus.NO_CONTENT)
        self.send_header("Allow", CORS_ALLOW_METHODS)
        self._send_cors_headers()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _dispatch(self, method: str) -> None:
        self._body_read = False
        self._caller = None
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        query = parse_qs(parsed.query, keep_blank_values=path in ("/api/orca", "/api/approvals"))
        # 터널이 살아 있었다는 마지막 증거 — 인증 실패 요청도 "요청이 닿았다"는 사실은 남는다.
        try:
            self.server.note_contact(self._is_local_request())
        except Exception:  # noqa: BLE001 - 접점 기록이 라우팅을 막으면 안 된다
            pass
        try:
            # 출처 게이트 — 악성 웹페이지가 로컬 브리지를 '드라이브바이'로 부르는 길을 막는다.
            # Bearer 인증을 이미 가진 호출은 브라우저 CSRF 가 아니므로 출처를 따지지 않는다.
            if not self._origin_allowed() and not self._bearer_ok():
                self.close_connection = True
                self._send_json(HTTPStatus.FORBIDDEN,
                                {"ok": False, "error": "origin_not_allowed",
                                 "detail": "허용되지 않은 출처입니다. OFFICE_ALLOWED_ORIGINS 로 추가할 수 있습니다."})
                return
            route, args = office_routes.resolve(method, path)
            if route is None:
                # 공개 경로가 아니면 먼저 토큰을 본다(기존과 같은 순서: 토큰 → 404).
                # 경로표에 없는 확장 주소(공유 보드·호출자 조회)는 등급 검사 뒤 여기서 받는다.
                if (self._require_token() and self._require_role(method, path)
                        and not self._dispatch_extension(method, path, query)):
                    self._not_found()
                return
            if not route.public:
                if not self._require_token(bearer_only=route.group in ("chef", "orca")) or not self._require_role(method, path):
                    return
            if route.with_query:
                args.append(query)
            getattr(self, route.handler)(*args)
        except OfficeStorageError as exc:
            self._send_json(HTTPStatus.INSUFFICIENT_STORAGE,
                            {"ok": False, "error": "storage_failed", "detail": str(exc)})
        except BrokenPipeError:
            self.close_connection = True
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR,
                            {"ok": False, "error": "server_error",
                             "detail": "서버 내부 오류가 났습니다. 콘솔 로그를 확인하세요."})

    # -- 경로표에서 부르는 작은 처리 함수(기존 _dispatch 인라인 코드 그대로) ----
    def _dispatch_extension(self, method: str, path: str, query: Dict[str, List[str]]) -> bool:
        """외부 AI 참여 확장 주소. 처리했으면 True, 모르는 주소면 False(→ 404)."""
        # 별도 주소를 사용해야 구버전 서버가 조건을 무시하고 수동 종료로 처리하지 않는다.
        if method == "POST" and path == "/api/watchdog/shutdown":
            self._handle_shutdown(idle_only=True)
            return True
        if method == "POST" and path == "/api/watchdog/tunnel/restart":
            self._handle_tunnel_restart(idle_only=True)
            return True
        if path == office_board.BOARD_PREFIX or path.startswith(office_board.BOARD_PREFIX + "/"):
            office_board.handle_board(self, method, path, query, self._caller)
            return True
        if method == "GET" and path == "/api/whoami":
            self._send_json(HTTPStatus.OK, {
                "ok": True, "caller": office_callers.public_caller(self._caller),
                "role_label": office_callers.ROLE_LABELS.get(self._caller["role"], ""),
                "roles": list(office_callers.ROLE_ORDER)})
            return True
        if method == "POST" and path == "/api/callers":
            self._handle_callers_manage()
            return True
        if method == "GET" and path == "/api/callers":
            self._send_json(HTTPStatus.OK, {"ok": True, "callers": self.server.callers.roster()})
            return True
        return False

    def _handle_chef(self, suffix: str, query: Dict[str, List[str]]) -> None:
        api = self.server.chef
        if api is None or not api.enabled:
            self.close_connection = True
            if self.command == "GET" and suffix == "/health" and self.server.chef_disabled_reason:
                self._send_json(HTTPStatus.OK, {
                    "ok": True, "enabled": False, "reason": self.server.chef_disabled_reason})
                return
            self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, {
                "ok": False, "code": "chef_disabled", "message": "셰프가 꺼져 있습니다."})
            return
        if self.command == "GET" and ("Transfer-Encoding" in self.headers
                                      or self.headers.get_all("Content-Length", []) not in ([], ["0"])):
            self.close_connection = True
            self._send_json(HTTPStatus.BAD_REQUEST, {
                "ok": False, "code": "bad_request", "message": "GET 요청은 본문 없이 보내 주세요."})
            return
        if self.command == "GET" and suffix == "/stream":
            chef_api.serve_stream(api, self, query)
            return
        if self.command == "GET" and suffix == "/media/file":
            chef_api.serve_media(api, self, query)
            return
        body = {}
        if self.command == "POST":
            limit = 34 * 1024 * 1024 if suffix == "/media/upload" else 64 * 1024
            try:
                body = self._read_chef_body(limit=limit)
            except (ValueError, OSError, RecursionError):
                self.close_connection = True
                label = "34 MiB" if limit > 64 * 1024 else "64 KiB"
                self._send_json(HTTPStatus.BAD_REQUEST, {
                    "ok": False, "code": "bad_request",
                    "message": f"{label} 이하의 UTF-8 JSON 객체를 보내 주세요."})
                return
        kind = self._caller.get("kind")
        self._send_json(*chef_api.dispatch(
            api, self.command, "/api/chef" + suffix, query, body,
            caller_id=self._caller.get("id"), caller_role=self._caller.get("role"),
            caller_kind=kind if kind in ("local", "legacy") else "custom",
            human=self._human_intent(),
            loopback=self._is_local_request() and self._loopback_origin()))

    def _read_chef_body(self, limit: int = 64 * 1024) -> Dict[str, Any]:
        # 기존 _read_body는 한도 초과 시 413을 직접 보내므로 셰프의 400 규약과 다르다.
        lengths = self.headers.get_all("Content-Length", [])
        if ("Transfer-Encoding" in self.headers or len(lengths) != 1
                or not re.fullmatch(r"[0-9]+", lengths[0])
                or self.headers.get_content_type() != "application/json"):
            raise ValueError
        size = int(lengths[0])
        if not 0 < size <= limit:
            raise ValueError
        timeout = self.connection.gettimeout()
        try:
            self.connection.settimeout(30 if limit > 64 * 1024 else 10)
            raw = self.rfile.read(size)
        finally:
            self.connection.settimeout(timeout)
        self._body_read = True
        if len(raw) != size:
            raise ValueError

        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError
        # 이스케이프된 단독 서로게이트와 비유한 수를 저장 전에 거른다.
        json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8")
        return data

    def _handle_callers_manage(self) -> None:
        """POST /api/callers — 외부 AI 등록·토큰 재발급·삭제. PC 에서 연 화면에서만 된다.

        토큰을 새로 만들어 내주는 일이라, 어떤 토큰으로도 원격(터널)에서는 열지 않는다.
        """
        if not (self._is_local_request() and self._loopback_origin()):
            self.close_connection = True
            self._send_json(HTTPStatus.FORBIDDEN,
                            {"ok": False, "error": "local_only",
                             "detail": "외부 AI 등록은 PC(127.0.0.1/localhost)에서 연 화면에서만 됩니다."})
            return
        data = self._read_json()
        if data is None:
            return
        status, payload = office_callers.manage(self.server.callers, data, self.server.tunnel_url())
        if payload.get("ok"):
            who = (payload.get("caller") or {}).get("name") or payload.get("id")
            label = {"add": "등록", "rotate": "토큰 재발급", "role": "등급 변경", "disable": "막기",
                     "enable": "다시 허용", "remove": "삭제"}.get(payload["action"], payload["action"])
            self.server.add_timeline("system", f"외부 AI {label} · {who}", agent="mungchi")
        self._send_json(status, payload)

    def route_ping(self) -> None:
        now = time.time()
        self._send_json(HTTPStatus.OK, {
            "ok": True, "service": SERVICE_NAME, "version": SERVICE_VERSION,
            "uptime_seconds": round(now - self.server.started_at, 1),
            "pid": os.getpid(), "time_kst": iso_kst(now),
        })

    def route_health(self, query: Dict[str, List[str]]) -> None:
        lite = query.get("lite") == ["1"]
        payload = self._health_payload(lite=lite)
        if lite:
            payload["lite"] = True
        self._send_json(HTTPStatus.OK, payload)

    def route_favicon(self, query: Dict[str, List[str]]) -> None:
        self._send_empty(HTTPStatus.NO_CONTENT)

    def _handle_talk(self, operation: Callable, *, post: bool = False) -> None:
        try:
            if post:
                body = self._read_json()
                if body is None:
                    return
                sync = operation is office_talk.sync_mailbox
                payload = body.get("rows") if sync else body
                # 인증값이 본문에도 붙어 온 경우 캐시나 대기열에 남기지 않는다.
                auth = (self.headers.get("Authorization") or "").split(None, 1)
                credentials = (self.server.token, auth[1].strip() if len(auth) == 2 else "")
                raw = json.dumps(payload, ensure_ascii=False)
                if any(value and value in raw for value in credentials):
                    raise office_talk.TalkError("bad_rows" if sync else "bad_message")
                result = operation(self.server.talk, payload)
            else:
                result = operation(self.server.talk)
        except office_talk.TalkError as exc:
            self._send_json(exc.status, {"ok": False, "error": exc.code})
            return
        self._send_json(HTTPStatus.OK, result)

    def route_talk_mailbox(self) -> None:
        self._handle_talk(office_talk.get_mailbox)

    def route_talk_mailbox_sync(self) -> None:
        self._handle_talk(office_talk.sync_mailbox, post=True)

    def route_talk_outbox(self) -> None:
        self._handle_talk(office_talk.list_outbox)

    def route_talk_outbox_post(self) -> None:
        self._handle_talk(office_talk.enqueue_outbox, post=True)

    def route_talk_outbox_done(self) -> None:
        self._handle_talk(office_talk.mark_outbox_done, post=True)

    def route_jobs_list(self, query: Dict[str, List[str]]) -> None:
        pid = (query.get("project_id") or [""])[0] or None
        try:
            limit = int((query.get("limit") or [""])[0])
        except ValueError:
            limit = DEFAULT_JOBS_LIMIT
        limit = min(MAX_JOBS_KEPT, max(1, limit))
        payload = self.server.jobs.recent_payload(limit, pid, pid == self.server.projects.default_id())
        self._send_json(HTTPStatus.OK, {"ok": True, **payload})

    def _approval_unavailable(self) -> None:
        self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, {"ok": False, "error": "approval_unavailable"})

    def _approval_identity(self, blocked, key, content):
        caller = (self._bearer_caller() or self._caller)["id"]
        source = ["job" if blocked else "request", caller, key or content]
        digest = hashlib.sha256(json.dumps(source, sort_keys=True, allow_nan=False).encode()).hexdigest()
        return caller, "bridge_" + digest[:32]

    def _request_approval(self, summary, scope, target, key, content, *, blocked=False, pending_exec=None):
        # Bind the server identity and request key independently of the display text.
        db = self.server.approval_db
        if db is None:
            return self._approval_unavailable()
        def display(value):
            return " ".join(mask_payload(value.replace(self.server.token, "***")).split())[:240]
        try:
            caller, dispatch = self._approval_identity(blocked, key, content)
            fields = dict(caller=caller, dispatch_id=dispatch, bridge_id=dispatch,
                summary=display(summary), scope=display(scope), target=display(target), content=content)
            row = office_approvals.register_request(db, mode="bridge", pending_exec=pending_exec, **fields)
            if blocked and row["status"] == "approved" and row["execution_status"] == "unused":
                # A body flag cannot substitute for the independent owner decision.
                return office_approvals.claim_bridge(db, row["id"], **fields)["id"]
            if blocked and row["execution_status"] == "completed":
                receipt = row.get("receipt") or ""
                if receipt.startswith("accepted:"):
                    snapshot = self.server.jobs.snapshot(receipt.split(":", 1)[1])
                    if snapshot:
                        return self._send_json(HTTPStatus.OK, {"ok": True, "replayed": True, **snapshot})
        except office_approvals.ApprovalError as exc:
            if exc.code == "ledger_unavailable":
                return self._approval_unavailable()
            if exc.code == "already_claimed":
                return self._send_json(HTTPStatus.CONFLICT, {"ok": False, "error": "idempotency_conflict"})
            return self._bad_request("approval_rejected", "승인 요청 범위와 식별자를 확인하세요.")
        except (ValueError, RecursionError):
            return self._bad_request("invalid_approval", "승인 요청 내용을 확인하세요.")
        # No shared bridge credential proves owner identity.
        if blocked:
            return self._send_json(HTTPStatus.FORBIDDEN, {
                "ok": False, "error": "manual_approval_required", "approval": row})
        self._send_json(HTTPStatus.OK, {"ok": True, "approval": row})

    def _phone_owner_authenticated(self, channel):
        supplied = self.headers.get_all("X-Office-Approval-Key", [])
        bearer = self.headers.get("Authorization", "").split()
        return (len(self.headers.get_all("Authorization", [])) == 1 and len(bearer) == 2
                and supplied != [bearer[1]] and phone_approval_allowed(
                    channel, supplied, self.server.owner_approval_file, self.server.token))

    def route_phone_decision(self, request_id):
        try:
            body = self._read_chef_body(limit=2048)
        except (ValueError, OSError, RecursionError):
            self.close_connection = True
            return self._bad_request("invalid_decision", "JSON 요청을 확인하세요.")
        if ("?" in self.path or not re.fullmatch(r"apr_[0-9a-f]{32}", request_id)
                or set(body) != {"channel", "decision", "idempotency_key"}
                or body["decision"] not in ("approve", "deny")
                or not isinstance(body["idempotency_key"], str)
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", body["idempotency_key"])):
            return self._bad_request("invalid_decision", "승인 요청 형식을 확인하세요.")
        if not self._phone_owner_authenticated(body["channel"]):
            return self._send_json(403, {"ok": False, "error": "owner_required"})
        db = self.server.approval_db
        if not db:
            return self._approval_unavailable()
        with self.server._shutdown_lock:
            if self.server._shutdown_requested:
                return self._send_json(503, {"ok": False, "error": "bridge_draining"})
            self.server._orca_inflight += 1
        try:
            row, plan = office_approvals.decide_phone(db, request_id, body["decision"], body["idempotency_key"])
            if plan and plan["kind"] == "orca":
                if not self.server.orca_db:
                    return self._approval_unavailable()
                if row["caller"] != office_callers.LEGACY_CALLER_ID:
                    current = self.server.callers.get(row["caller"])
                    if not current or not current.get("enabled") or current["role"] != office_callers.ROLE_EXEC:
                        return self._send_json(403, {"ok": False, "error": "commander_required"})
                result = office_orca_dispatch.resume_approved(self.server.orca_db, db, request_id, plan["body"])
                row = office_approvals.read_request(db, request_id)
                return self._send_json(202 if result["state"] == "unknown" else 200,
                                       {"ok": True, "approval": row, "execution_status": row["execution_status"],
                                        "dispatch": result})
            if plan:
                # Only the original server-validated submission is available here.
                # Revoked caller or project scope must never be resurrected.
                caller = plan["caller"]
                current = self.server.callers.get(caller["id"]) if caller.get("kind") == "external" else caller
                project = plan["project"]
                registered = self.server.projects.get(project["id"]) if project else None
                if (not current or not current.get("enabled", True) or not office_callers.role_allows(current["role"], office_callers.ROLE_EXEC)
                        or any(agent not in self.server.presets for agent in plan["agents"])
                        or project and (not registered or registered["canonical_root"] != project["canonical_root"]
                                        or not Path(registered["canonical_root"]).is_dir())):
                    office_approvals.finish_bridge(db, request_id, result="rejected:scope_changed")
                    return self._send_json(409, {"ok": False, "error": "resume_scope_changed"})
                code, payload, *_ = self._enqueue_job(claim=request_id, **plan)
                if not payload.get("ok"):
                    if not payload.get("job_id"):
                        office_approvals.finish_bridge(db, request_id, result="rejected:" + payload["error"])
                    return self._send_json(code, {"ok": False, "error": payload["error"],
                                                  "approval": office_approvals.read_request(db, request_id)})
                row = office_approvals.read_request(db, request_id)
            if (row.get("receipt") or "").startswith("rejected:"):
                return self._send_json(409, {"ok": False, "error": "resume_rejected", "approval": row})
            status = 202 if row["execution_status"] == "claimed" else 200
            return self._send_json(status, {"ok": True, "approval": row, "execution_status": row["execution_status"]})
        except office_orca_dispatch.DispatchError as exc:
            code = 503 if exc.code.endswith("_unavailable") else 410 if exc.code == "approval_expired" else 409
            return self._send_json(code, {"ok": False, "error": exc.code, "approval": row})
        except office_approvals.ApprovalError as exc:
            if exc.code == "ledger_unavailable":
                return self._approval_unavailable()
            code = {"approval_expired": 410, "unknown_request": 404, "forbidden": 403}.get(exc.code, 409)
            return self._send_json(code, {"ok": False, "error": exc.code})

        finally:
            with self.server._shutdown_lock:
                self.server._orca_inflight -= 1

    def route_approvals(self, query: Dict[str, List[str]]) -> None:
        if query:
            return self._bad_request("invalid_approval", "조회 매개변수를 지원하지 않습니다.")
        if self.command == "GET":
            if self.server.approval_db is None:
                return self._approval_unavailable()
            try:
                snapshot = office_approvals.snapshot(self.server.approval_db)
            except office_approvals.ApprovalError:
                return self._approval_unavailable()
            snapshot["can_decide"] = self._phone_owner_authenticated("phone")
            return self._send_json(HTTPStatus.OK, {"ok": True, **snapshot})
        try:
            body = self._read_chef_body(limit=4096)
        except (ValueError, OSError, RecursionError):
            self.close_connection = True
            return self._bad_request("invalid_approval", "JSON 요청을 확인하세요.")
        if set(body) != {"summary", "scope", "target", "request_key"} or not all(
                isinstance(v, str) and v.strip() and len(v) <= 240 for v in body.values()):
            return self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "request_only"})
        self._request_approval(body["summary"], body["scope"], body["target"], body["request_key"], body)

    def _orca_caller(self):
        # Never infer identity from a loopback origin or a caller supplied in JSON.
        principal = self._bearer_caller() or {}
        if principal.get("role") == office_callers.ROLE_EXEC:
            return principal.get("id")
        return None

    def route_orca_action(self, query):
        caller = self._orca_caller()
        if caller not in office_orca_dispatch.CALLERS:
            self.close_connection = True
            return self._send_json(403, {"ok": False, "error": "commander_required"})
        try:
            body = self._read_chef_body(limit=65536)
            if query or "?" in self.path or len(self.headers.get_all("Authorization", [])) != 1:
                raise ValueError
        except (ValueError, OSError, RecursionError):
            self.close_connection = True
            return self._bad_request("invalid_request", "출동 요청 형식을 확인하세요.")
        db, approvals = self.server.orca_db, self.server.approval_db
        if not db or not approvals:
            return self._approval_unavailable()
        action = urlparse(self.path).path.rstrip("/").rsplit("/", 1)[-1]
        with self.server._shutdown_lock:
            if self.server._shutdown_requested:
                return self._send_json(503, {"ok": False, "error": "bridge_draining"})
            self.server._orca_inflight += 1
        try:
            if action == "dispatch":
                value = office_orca_dispatch.dispatch(db, approvals, caller, body)
            elif action == "stop" and set(body) == {"task_id"} and isinstance(body["task_id"], str):
                value = office_orca_dispatch.stop(db, approvals, caller, body["task_id"])
            elif action == "deliver" and set(body) == {"request_id"} and isinstance(body["request_id"], str):
                # Only deliver an existing authenticated decision. Never decide here.
                value = office_orca_dispatch.deliver_approval(db, approvals, caller, body["request_id"])
            else:
                raise office_orca_dispatch.DispatchError("invalid_request")
        except office_orca_dispatch.DispatchError as error:
            code = error.code
            status = 409
            if code == "invalid_request":
                status = 400
            elif code in ("commander_required", "not_commander", "forbidden") or code.startswith("approval_"):
                status = 403
            elif code.endswith("_unavailable"):
                status = 503
            return self._send_json(status, {"ok": False, "error": code})
        finally:
            with self.server._shutdown_lock:
                self.server._orca_inflight -= 1
        return self._send_json(202 if value.get("state") in ("approval_required", "unknown", "stopping")
                               else 200, value)

    def route_orca(self, query: Dict[str, List[str]]) -> None:
        try:
            payload = office_orca.response(query)
        except ValueError:
            self._bad_request("invalid_query", "허용된 오르카 조회와 식별자를 확인하세요.")
            return
        if not query:
            payload["partial"] = True
            payload["coordination"] = None
            payload["executions"] = []
            payload["dispatch"] = {"enabled": False, "reason": "ledger_unavailable"}
            if self.server.orca_db is not None:
                try:
                    db, approvals = self.server.orca_db, self.server.approval_db
                    if approvals:
                        observed = office_orca_dispatch.sync(db, approvals)
                        payload["executions"] = observed["runs"]
                        if not observed["ok"] or observed["partial"]:
                            payload.update(ok=False, synced_at=None, error="orca_partial")
                    slot = payload["coordination"] = office_orca_lease.snapshot(db)
                    actor = office_orca_dispatch.CALLERS.get(self._orca_caller())
                    if not approvals:
                        reason = "approval_unavailable"
                    elif slot["status"] != "active" or actor != slot["commander"]:
                        reason = "commander_required"
                    elif any(row["state"] != "released" for row in slot["leases"]):
                        reason = "resource_busy"
                    elif not payload.get("ok"):
                        reason = "orca_unavailable"
                    else:
                        availability = office_orca_cli.readiness()
                        reason = "" if availability.get("enabled") is True else (
                            availability.get("reason") or "orca_unavailable")
                    payload["dispatch"] = {"enabled": not reason, "reason": reason}
                    payload["partial"] = not approvals or payload.get("ok") is not True
                except (office_orca_dispatch.DispatchError, office_orca_lease.LeaseError, OSError, sqlite3.Error):
                    # No inferred leader or empty lease list on storage failure.
                    payload.update(ok=False, synced_at=None, error="ledger_unavailable")
        self._send_json(HTTPStatus.OK, payload)

    def route_live(self, query: Dict[str, List[str]]) -> None:
        pid = (query.get("project_id") or [""])[0] or None
        jid = (query.get("job_id") or [""])[0] or None
        raw_rev = (query.get("rev") or [""])[0]
        boot_id = (query.get("boot_id") or [""])[0]
        # Desktop IPC already forwards a bounded rev string, including a colon.
        if ":" in raw_rev:
            packed_boot, raw_rev = raw_rev.split(":", 1)
            boot_id = packed_boot if not boot_id or packed_boot == boot_id else ""
        try:
            rev = int(raw_rev)
        except ValueError:
            rev = None
        self._send_json(HTTPStatus.OK, self.server.live_payload(pid, jid, rev, boot_id))

    def route_projects_list(self, query: Dict[str, List[str]]) -> None:
        local = self._is_local_request()
        rows = self.server.projects.list_public(local=local)
        for row in rows:
            project = self.server.projects.get(row["id"])
            if project:
                row["summary"] = project_summary(project)
        self._send_json(HTTPStatus.OK, {
            "ok": True,
            "default_id": self.server.projects.default_id(),
            "projects": rows,
        })

    def route_inbox_list(self, query: Dict[str, List[str]]) -> None:
        unread = str((query.get("unread") or ["0"])[0]).lower() in ("1", "true", "yes")
        items = self.server.list_inbox(unread_only=unread, local=self._is_local_request())
        self._send_json(HTTPStatus.OK, {"ok": True, "unread_only": unread,
                                        "count": len(items), "items": items})

    def route_job_cancel(self, raw_id: str) -> None:
        self._handle_cancel(raw_id.strip("/"))

    # -- 응답 -------------------------------------------------------------
    def _request_origin(self) -> str:
        return (self.headers.get("Origin") or "").strip()

    def _allowed_origins(self) -> set:
        """이 서버가 브라우저에 열어 주는 출처 — 로컬 포트·설정값·현재 터널 도메인."""
        port = self.server.server_address[1] if self.server.server_address else DEFAULT_PORT
        origins = {f"http://127.0.0.1:{port}", f"http://localhost:{port}", f"http://[::1]:{port}"}
        for extra in getattr(self.server, "allowed_origins", ()) or ():
            text = str(extra or "").strip().rstrip("/")
            if text:
                origins.add(text)
        try:
            tunnel = self.server.tunnel_url() or ""
        except Exception:  # noqa: BLE001 - 터널 주소를 못 읽어도 서비스는 계속된다
            tunnel = ""
        if tunnel:
            parsed = urlparse(tunnel)
            if parsed.scheme and parsed.netloc:
                origins.add(f"{parsed.scheme}://{parsed.netloc}")
        return origins

    def _origin_allowed(self) -> bool:
        """Origin 헤더가 없으면(브라우저 아님) 통과, 있으면 허용목록만."""
        origin = self._request_origin()
        if not origin:
            return True
        if origin.lower() == "null":
            return False
        return origin.rstrip("/") in self._allowed_origins()

    def _loopback_origin(self) -> bool:
        """브라우저 출처가 이 PC 자신(127.0.0.1/localhost)인지.

        원격 허용 출처(khanzyg.github.io·터널)로 열린 페이지가 127.0.0.1 을 부르면
        피어 IP 는 루프백이라 `_is_local_request()` 가 참이 된다 — 그 구멍을 막려면
        '로컬 = 토큰 면제' 를 **로컬에서 연 화면으로만** 제한해야 한다.
        """
        origin = self._request_origin().lower()
        if not origin:
            return True
        parsed = urlparse(origin)
        return parsed.scheme in ("http", "https") and parsed.hostname in (
            "127.0.0.1", "localhost", "::1")

    def _send_cors_headers(self) -> None:
        """허용된 출처에만 CORS 헤더를 붙인다(와일드카드 * 금지). Vary 는 항상 보낸다."""
        self.send_header("Vary", "Origin")
        origin = self._request_origin()
        if not origin or origin.rstrip("/") not in self._allowed_origins():
            return
        self.send_header("Access-Control-Allow-Origin", origin)
        self.send_header("Access-Control-Allow-Methods", CORS_ALLOW_METHODS)
        self.send_header("Access-Control-Allow-Headers", CORS_ALLOW_HEADERS)
        self.send_header("Access-Control-Max-Age", CORS_MAX_AGE)

    def _send_json(self, code: int, payload: Dict[str, Any],
                   extra: Optional[Dict[str, str]] = None) -> None:
        if code >= 400 and "error" in payload and urlparse(self.path).path.startswith("/api/chef"):
            # 공통 출처·인증·권한 검사 등의 오류도 셰프 응답 형식으로 맞춘다.
            payload = {"ok": False, "code": payload["error"], "message": payload["detail"]}
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(int(code))
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self._send_cors_headers()
        if self.close_connection:
            self.send_header("Connection", "close")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        try:
            self.wfile.write(body)
            # Windows may reset a socket closed with unread POST data, hiding the response.
            if code >= 400 and self.close_connection and self.command == "POST" and not self._body_read:
                self.connection.shutdown(socket.SHUT_WR)
                self.connection.settimeout(0.25)
                self._discard_body()
        except OSError:
            self.close_connection = True

    def _send_empty(self, code: int) -> None:
        self.send_response(int(code))
        self.send_header("Content-Length", "0")
        self._send_cors_headers()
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

    def _busy_detail(self) -> str:
        return (f"동시에 돌릴 수 있는 작업이 {MAX_ACTIVE_JOBS}개이거나 "
                             f"대기열({MAX_QUEUED_JOBS}건)이 가득 찼습니다. 잠시 뒤 다시 시도하세요.")
    def _busy(self, detail: str = "") -> None:
        self._send_json(HTTPStatus.TOO_MANY_REQUESTS,
                        {"ok": False, "error": "busy", "detail": detail or self._busy_detail()},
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

    def _bearer_caller(self) -> Optional[Dict[str, Any]]:
        """Bearer 토큰의 주인. 기존 단일 토큰은 뭉치(실행 허용), 그 밖에는 명부에서 찾는다."""
        header = self.headers.get("Authorization") or ""
        parts = header.split(None, 1)
        if len(parts) != 2 or parts[0].lower() != "bearer":
            return None
        token = parts[1].strip()
        if same_token(token, self.server.token):
            return dict(office_callers.LEGACY_CALLER)
        registry = getattr(self.server, "callers", None)
        return registry.identify(token) if registry is not None else None

    def _bearer_ok(self) -> bool:
        return self._bearer_caller() is not None

    def _require_role(self, method: str, path: str) -> bool:
        """호출자를 정하고(self._caller) 등급을 검사한다. _require_token 통과 뒤에 부른다.

        기존 단일 토큰과 PC 화면은 지금까지처럼 전부 통과한다. 명부에 등록된 외부 AI 만
        자기 등급보다 높은 주소에서 403(forbidden_role)을 받는다.
        """
        caller = self._caller or self._bearer_caller() or dict(office_callers.LOCAL_CALLER)
        if (caller.get("kind") == "legacy" and self._is_local_request()
                and self._loopback_origin()):
            # PC 에서 연 화면도 기존 토큰을 달고 온다 — 뭉치가 아니라 'PC 사무실'로 적는다.
            caller = dict(office_callers.LOCAL_CALLER)
        self._caller = caller
        if caller.get("kind") == "local":
            return True
        self.server.callers.note_seen(caller, f"{method} {path}")
        if caller.get("kind") != "external":
            return True
        need = office_callers.required_role(method, path)
        if office_callers.role_allows(caller["role"], need):
            return True
        self.close_connection = True
        self._send_json(HTTPStatus.FORBIDDEN, {
            "ok": False, "error": "forbidden_role",
            "detail": (f"{caller['name']}({office_callers.ROLE_LABELS.get(caller['role'], caller['role'])}) "
                       f"등급으로는 쓸 수 없는 주소입니다. 필요한 등급: "
                       f"{office_callers.ROLE_LABELS.get(need, need)}."),
            "caller": office_callers.public_caller(caller), "required_role": need})
        return False

    def _local_client_ok(self) -> bool:
        """로컬 UI 가 보내는 커스텀 헤더 — 브라우저 드라이브바이 POST 를 막는 최소 장치."""
        return (self.headers.get(LOCAL_CLIENT_HEADER) or "").strip() == LOCAL_CLIENT_VALUE

    def _human_intent(self) -> bool:
        """승인·거절처럼 사람이 결정해야 하는 요청인지 판단한다.

        PC 에서 브라우저로 연 화면(루프백 출처 + 브라우저 신호)만 '사람'이다. 토큰 파일이나
        환경변수만 물려받은 같은 PC 의 작업 CLI 는 Origin·Sec-Fetch 없이 부르므로 사람으로
        인정하지 않는다(자가 승인 차단). 터널로 들어오는 뭉치(기존 토큰)는 예전처럼 사람이다.
        """
        # 브라우저로 연 화면만 사람이다 — Origin 또는 Sec-Fetch 신호가 있어야 한다.
        # 우리 화면 전용 헤더는 문서에 공개되어 있어 사람 판정에는 쓰지 않는다.
        browser = bool(self._request_origin()) or bool(self.headers.get("Sec-Fetch-Mode"))
        caller = self._caller or self._bearer_caller() or {}
        if self._is_local_request():
            # 명부에 등록된 외부 AI(실행 등급)는 PC 앞에서 왔어도 사람이 아니다.
            if caller.get("kind") not in ("local", "legacy"):
                return False
            if not (browser and self._loopback_origin()):
                return False
            return self.command != "POST" or not REQUIRE_LOCAL_CLIENT_HEADER or self._local_client_ok()
        return caller.get("id") == office_callers.LEGACY_CALLER_ID

    def _require_token(self, *, bearer_only: bool = False) -> bool:
        caller = self._bearer_caller()
        if caller is not None:
            if bearer_only:
                # 셰프는 명부가 갱신돼도 같은 요청의 인증 결과를 로컬로 바꾸지 않는다.
                self._caller = caller
            return True
        if not bearer_only and self._is_local_request() and self._loopback_origin():
            # 로컬에서 연 화면만 토큰을 면제한다(원격 출처 페이지의 127.0.0.1 호출은 막힘).
            if (self.command != "POST" or not REQUIRE_LOCAL_CLIENT_HEADER
                    or self._local_client_ok()):
                return True
            self.close_connection = True
            self._send_json(HTTPStatus.FORBIDDEN,
                            {"ok": False, "error": "local_client_header_required",
                             "detail": (f"로컬 POST 에는 {LOCAL_CLIENT_HEADER}: {LOCAL_CLIENT_VALUE} "
                                        "헤더가 필요합니다(브라우저 드라이브바이 방지).")})
            return False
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
    def _read_body(self, max_bytes: int) -> Optional[bytes]:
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
            self._bad_request("empty_body", "본문을 보내 주세요.")
            return None
        if length > max_bytes:
            self.close_connection = True
            self._send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                            {"ok": False, "error": "body_too_large",
                             "detail": f"본문은 {max_bytes:,}바이트 이하여야 합니다."})
            return None
        body = self.rfile.read(length)
        self._body_read = True
        return body

    def _read_json(self, max_bytes: int = MAX_BODY_BYTES) -> Optional[Dict[str, Any]]:
        path = urlparse(self.path).path.rstrip("/") or "/"
        # Bearer 로 이미 인증된 요청(피클 데스크 등 외부 클라이언트)은 타입 검사를 건너뛴다 —
        # 인증된 요청은 CSRF 가 아니고, 기존 클라이언트 호환을 깨지 않기 위해서다.
        if path in JSON_ONLY_PATHS and not self._bearer_ok():
            ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            if ctype != "application/json":
                # 폼(text/plain) 전송은 preflight 없이도 날아가므로 브라우저 CSRF 의 통로가 된다.
                self.close_connection = True
                self._send_json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE,
                                {"ok": False, "error": "unsupported_media_type",
                                 "detail": "Content-Type 은 application/json 이어야 합니다."})
                return None
        body = self._read_body(max_bytes)
        if body is None:
            return None
        try:
            data = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            self._bad_request("bad_json", "본문이 올바른 JSON 이 아닙니다.")
            return None
        if not isinstance(data, dict):
            self._bad_request("bad_json", "JSON 객체를 보내 주세요.")
            return None
        return data

    def _read_multipart(self) -> Optional[Dict[str, Any]]:
        """multipart/form-data — 텍스트 필드와 파일(이미지)을 꺼낸다."""
        ctype = self.headers.get("Content-Type") or ""
        boundary = ""
        for part in ctype.split(";"):
            part = part.strip()
            if part.lower().startswith("boundary="):
                boundary = part[len("boundary="):].strip().strip('"')
        if not boundary:
            self._bad_request("bad_multipart", "multipart boundary 를 찾지 못했습니다.")
            return None
        body = self._read_body(MAX_INBOX_BODY_BYTES)
        if body is None:
            return None
        form: Dict[str, Any] = {}
        files: List[Dict[str, Any]] = []
        for chunk in body.split(b"--" + boundary.encode("utf-8"))[1:]:
            if chunk.startswith(b"--"):
                break
            chunk = chunk[2:] if chunk.startswith(b"\r\n") else chunk
            if chunk.endswith(b"\r\n"):
                chunk = chunk[:-2]
            head, _, payload = chunk.partition(b"\r\n\r\n")
            headers: Dict[str, str] = {}
            for line in head.split(b"\r\n"):
                if b":" in line:
                    key, _, value = line.partition(b":")
                    headers[key.strip().lower().decode("ascii", "replace")] = value.strip().decode("utf-8", "replace")
            disposition = headers.get("content-disposition", "")
            name = filename = ""
            for piece in disposition.split(";"):
                piece = piece.strip()
                if piece.startswith("name="):
                    name = piece[5:].strip().strip('"')
                elif piece.startswith("filename="):
                    filename = piece[9:].strip().strip('"')
            if filename:
                files.append({"name": filename, "mime": headers.get("content-type", ""),
                              "data": payload})
            elif name:
                form[name] = payload.decode("utf-8", "replace")
        form["_files"] = files
        return form

    # -- GET 처리 ---------------------------------------------------------
    def _health_payload(self, *, lite: bool = False) -> Dict[str, Any]:
        clis = self.server.cli_status(cached_only=True) if lite else self.server.cli_status()
        installed = [k for k, info in clis.items() if info.get("installed")]
        return {
            "ok": True,
            "service": SERVICE_NAME,
            "version": SERVICE_VERSION,
            "time_kst": iso_kst(time.time()),
            "uptime_seconds": round(time.time() - self.server.started_at, 1),
            "cache_seconds": HEALTH_CACHE_SECONDS,
            "agents": self.server.agent_order,
            "adapter_slots": local_council.reserved_slots(),
            "idempotency": {"enabled": bridge_feature("IDEMPOTENCY"),
                            "retention": "checkpoint_and_keyed_archive" if self.server.jobs._directory else "process",
                            "recent_limit": MAX_JOBS_KEPT, "keyed_auto_expiry": False},
            "timeout_starts_at": "started_at",
            "council_timeout_default": DEFAULT_TIMEOUT,
            "installed_list": installed,
            "missing_list": [k for k in self.server.agent_order if k not in installed],
            "loop_agents": [k for k in self.server.agent_order if k in office_loop.NAMES],
            "timeout_default": DEFAULT_TIMEOUT,
            # 단건 지시(/exec)는 활동이 이어지는 한 timeout_max 까지 살려 두고,
            # 출력·파일 변화가 exec_stall_after_s 동안 없을 때만 stall_timeout 으로 끊는다.
            "timeout_max": MAX_TIMEOUT,
            "exec_timeout_default": EXEC_DEFAULT_TIMEOUT,
            "exec_stall_after_s": EXEC_STALL_AFTER_S,
            "clis": clis,
            "installed": len(installed),
            # /exec(실행 위임)에서 CLI 별로 실제 붙는 플래그 — PC 가 이 패치를 받았는지 확인용
            "exec_permissions": local_council.exec_permission_summary(),
            "projects": len(self.server.projects.list_public(local=False)),
            "default_project_id": self.server.projects.default_id(),
            # 원격(인앱·피클 데스크·외부 AI)이 '터널 끊김'과 '브리지 다운'을 가르는 신호(2026-12-11).
            "bridge": self.server.bridge_health(),
            "tunnel": self._safe_tunnel_health(),
        }

    def _safe_tunnel_health(self) -> Dict[str, Any]:
        """터널 감시가 어떤 이유로 실패해도 /health 는 200 을 유지한다(신호는 덧붙이는 것)."""
        try:
            return self.server.tunnel_health()
        except Exception as exc:  # noqa: BLE001
            return {"state": office_tunnel.STATE_UNKNOWN, "url": "",
                    "reason": f"터널 상태를 읽지 못했습니다: {exc}"[:160],
                    "last_remote_ok_at": None, "remote_gap_seconds": None}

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
                "POST /jobs/<job_id>/cancel": "실행 중인 작업 즉시 중단(프로세스 트리 종료)",
                "POST /api/local-cancel": "같은 중단 기능의 로컬 UI 별칭(job_id 생략 시 실행 중 작업)",
                "GET /jobs": "최근 작업 목록",
                "POST /exec": ("특정 CLI 1명에게 단일 실행 지시(파일 쓰기·셸 권한 열림 · "
                                f"활동 기반 stall {EXEC_STALL_AFTER_S}초 감지, 최대 {MAX_TIMEOUT}초)"),
                "GET /api/live": "대시보드용 실시간 상태",
                "GET /api/inbox?unread=1": "PC에서 남긴 메모(+images 목록)",
                "GET /api/inbox/file/<name>": "첨부 이미지 내려받기(토큰 또는 로컬)",
                "GET /api/projects": "등록된 프로젝트 목록",
                "POST /api/projects": "프로젝트 등록(PC 로컬 전용)",
                "GET /api/projects/<id>/context?dry=1": "이번 회의에 붙는 자료 미리보기",
                "POST /api/inbox/ack": "읽음 처리 (ids 또는 all)",
                "POST /api/mungchi-reply": "PC 화면에 뭉치 답장 말풍선",
                "POST /api/local-run": "로컬 UI에서 4대장 즉시 실행",
                "POST /api/self-update": "저장소 자체 업데이트(PC 로컬 전용, git pull --ff-only)",
                "POST /api/tunnel/restart": "터널만 다시 열기(PC 로컬 전용, lost/mismatch 일 때)",
                "POST /api/ngrok-config": "ngrok 고정 도메인·authtoken 저장(PC 로컬 전용)",
                "GET /api/ngrok-config": "ngrok 설정 확인(토큰 제외, PC 로컬 전용)",
                "POST /api/desk-relay-config": "대리 초안 릴레이 주소·키 저장(PC 로컬 전용)",
                "GET /api/desk-relay-config": "대리 초안 릴레이 설정 확인(키 마스킹, PC 로컬 전용)",
            },
            "agents": self.server.agent_order,
        }

    def _send_job(self, job_id: str) -> None:
        snapshot = self.server.jobs.snapshot(job_id.strip(), with_markdown=True)
        if snapshot is None:
            self._send_json(HTTPStatus.NOT_FOUND,
                            {"ok": False, "error": "job_not_found", "job_id": job_id})
            return
        self._send_json(HTTPStatus.OK, {"ok": True, **snapshot})

    # -- 사용자 중단 (POST /jobs/<id>/cancel · POST /api/local-cancel) ----------
    def _discard_body(self, max_bytes: int = 65536) -> bool:
        """본문을 읽지 않고 비우는 POST 의 연결 꼴짐을 막는다(Content-Length 만큼 버린다)."""
        if self._body_read:
            return True
        raw = self.headers.get("Content-Length")
        try:
            length = int(raw or 0)
        except ValueError:
            length = 0
        if length <= 0:
            self._body_read = True
            return True
        if length > max_bytes:
            self.close_connection = True
            self._body_read = True
            return False
        try:
            self.rfile.read(length)
        except OSError:
            self.close_connection = True
            return False
        self._body_read = True
        return True

    def _cancel_and_reply(self, job_id: str) -> None:
        """중단을 실행하고 결과 스냅숏을 돌려준다(없으면 404, 이미 끝났으면 200 멱등)."""
        state, snapshot = self.server.jobs.cancel(job_id)
        if state == "not_found" or snapshot is None:
            self._send_json(HTTPStatus.NOT_FOUND,
                            {"ok": False, "error": "job_not_found", "job_id": job_id,
                             "detail": "그런 작업이 없거나 이미 메모리에서 지워졌습니다."})
            return
        if state == "canceled":
            where = f" · {snapshot.get('project_label')}" if snapshot.get("project_label") else ""
            self.server.add_timeline(
                "done", f"⏹️ 작업 중단(사용자 요청){where} · {(snapshot.get('topic') or '')[:60]}",
                agent="mungchi")
            emit(f"[{clock_kst()}] {job_id} 사용자 요청으로 중단 · 자식 프로세스 종료")
        self._send_json(HTTPStatus.OK, {
            "ok": True,
            "job_id": job_id,
            "canceled": state == "canceled",
            "already_finished": state in ("already_finished", "already_canceled"),
            "status": snapshot.get("status"),
            "job": snapshot,
        })

    def _handle_cancel(self, job_id: str) -> None:
        self._discard_body()
        if not job_id:
            self._bad_request("job_id_required", "/jobs/<job_id>/cancel 형태로 보내 주세요.")
            return
        self._cancel_and_reply(job_id)

    def _handle_local_cancel(self) -> None:
        """로컬 UI 버튼용 별집 — 본문 job_id 가 없으면 지금 돌고 있는 작업을 중단한다."""
        if not self._is_local_request() and not self._bearer_ok():
            self.close_connection = True
            self._send_json(HTTPStatus.FORBIDDEN,
                            {"ok": False, "error": "local_only",
                             "detail": "이 버튼은 PC(127.0.0.1/localhost)에서 연 화면에서만 동작합니다."})
            return
        data: Dict[str, Any] = {}
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length > 0:
            body = self._read_body(MAX_BODY_BYTES)
            if body is None:
                return
            if body.strip():
                try:
                    parsed = json.loads(body.decode("utf-8"))
                except (UnicodeDecodeError, ValueError):
                    self._bad_request("bad_json", "본문이 올바른 JSON 이 아닙니다.")
                    return
                if not isinstance(parsed, dict):
                    self._bad_request("bad_json", "JSON 객체를 보내 주세요.")
                    return
                data = parsed
        job_id = str(data.get("job_id") or "").strip() or self.server.jobs.active_id()
        if not job_id:
            self._send_json(HTTPStatus.NOT_FOUND,
                            {"ok": False, "error": "job_not_found", "job_id": "",
                             "detail": "지금 실행 중인 작업이 없습니다."})
            return
        self._cancel_and_reply(job_id)

    # -- 대시보드 ---------------------------------------------------------
    def _serve_ui(self) -> None:
        # 토큰은 이 PC 에서 연 화면에만 넣는다. 허용 출처(khanzyg.github.io·터널) 페이지가
        # 127.0.0.1 을 불러 와도 피어는 루프백이라, 출처까지 확인해야 토큰이 새지 않는다.
        local = self._is_local_request() and self._loopback_origin()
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
            "agents": self.server.agent_order,
            "labels": self.server.agent_labels,
            "default_project_id": self.server.projects.default_id(),
            "projects": self.server.projects.list_public(local=local),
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
        self._send_cors_headers()
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True

    # -- POST 처리 --------------------------------------------------------
    def _start_job(self, kind: str, topic: str, agents: List[str], timeout: int,
                   prompts: Dict[str, str], via: str, project: Optional[Dict[str, Any]] = None,
                   context: Dict[str, Any] | None = None, board_id: str = "",
                   loop: Optional[office_loop.Loop] = None,
                   queue_if_busy: bool = False, task_kind: str = "",
                   submission: Optional[dict] = None,
                   stall_after_s: Optional[int] = None) -> None:
        project = project or {}
        context = context or {}
        caller = getattr(self, "_caller", None)
        submission = submission or {}
        keys = [submission[name] for name in ("request_key", "idempotency_key", "job_id") if name in submission]
        if "Idempotency-Key" in self.headers:
            keys.append(self.headers["Idempotency-Key"])
        if keys and (any(not isinstance(k, str) or not re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", k)
                         for k in keys) or any(k != keys[0] for k in keys)):
            self._bad_request("bad_request_key", "같은 1~128자 영문·숫자 식별자를 사용하세요.")
            return
        if keys and not bridge_feature("IDEMPOTENCY"):
            self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, {"ok": False, "error": "idempotency_disabled"})
            return
        # Classify the submitted work before adding any bridge policy text. A caller
        # cannot clear a manual action by declaring it local_write, or by sending
        # an approval ID, a decision or an auto-delegation flag.
        prompt = str(submission.get("prompt") or topic)
        action = classify_action(prompt + "\n" + topic)
        for field in ("action_type", "permission", "action", "scope"):
            if field in submission and action_requires_approval(str(submission[field])):
                action = str(submission[field]) or "unknown"
                break
        if task_kind == office_job_policy.IMAGE_TASK:
            action = "paid_ai"
        claim = None
        prior = None
        if keys and self.server.approval_db:
            try:
                _, dispatch = self._approval_identity(True, keys[0], None)
                prior = office_approvals.find_dispatch(self.server.approval_db, "bridge", dispatch)
            except office_approvals.ApprovalError:
                return self._approval_unavailable()
        job_args = dict(kind=kind, topic=topic, agents=agents, timeout=timeout, prompts=prompts,
                        via=via, project=project, context=context, caller=caller, board_id=board_id,
                        loop=loop, queue_if_busy=queue_if_busy, task_kind=task_kind, submission=submission,
                        request_key=keys[0] if keys else "", stall_after_s=stall_after_s)
        if prior or action_requires_approval(action):
            binding = dict(kind=kind, agents=agents, project=project.get("id", ""),
                           root=project.get("canonical_root", ""), board=board_id,
                           context=context.get("digest", ""), submission=submission, prompts=prompts)
            target = str(submission.get("target") or project.get("id") or board_id or "office")
            claim = self._request_approval(prompt, action, target, keys[0] if keys else "",
                                           binding, blocked=True,
                                           pending_exec={**job_args, "caller": {
                                               **office_callers.public_caller(caller), "kind": (caller or {}).get("kind")
                                           }} if kind == "exec" and via == "external" else None)
            if claim is None:
                return
        self._send_json(*self._enqueue_job(claim=claim, **job_args))

    def _enqueue_job(self, *, kind, topic, agents, timeout, prompts, via, project, context,
                     caller, board_id, loop, queue_if_busy, task_kind, submission, request_key,
                     stall_after_s, claim):
        try:
            job = self.server.jobs.create(
                kind, topic, agents, timeout, request_key=request_key,
                request_input={k: v for k, v in submission.items()
                               if k not in ("request_key", "idempotency_key", "job_id", "topic",
                                            "agent", "agents", "timeout", "project_id", "board_id")},
                project_id=project.get("id", ""), project_label=project.get("label", ""),
                cwd=project.get("canonical_root", ""),
                context_digest=context.get("digest", ""), context_chars=context.get("total_chars", 0),
                caller=caller, board_id=board_id,
                queue_if_busy=queue_if_busy, prompts=prompts, loop=loop, task_kind=task_kind,
                stall_after_s=stall_after_s,
            )
        except IdempotencyConflict:
            return (HTTPStatus.CONFLICT, {"ok": False, "error": "idempotency_conflict",
                            "detail": "같은 키의 기존 요청과 내용이 다르거나 원래 요청을 확인할 수 없습니다."})
        except ReplayedJob as replay:
            if claim:
                office_approvals.finish_bridge(self.server.approval_db, claim, result="accepted:" + replay.snapshot["job_id"])
            return (HTTPStatus.OK, {"ok": True, "replayed": True, **replay.snapshot})
        if job is None:
            return (HTTPStatus.TOO_MANY_REQUESTS, {"ok": False, "error": "busy", "detail": self._busy_detail()}, {"Retry-After": "10"})
        def acknowledge_enqueue():
            if not claim:
                return
            # This receipt means accepted by the queue, never task completion.
            # A crash between claim and receipt leaves an unrepeatable claim for review.
            try:
                office_approvals.finish_bridge(self.server.approval_db, claim,
                                               result="accepted:" + job["job_id"])
            except office_approvals.ApprovalError:
                emit("[warn] 승인 접수 영수증 대조 대기. 자동 재전송 금지.")
        where = f" · {project['label']}" if project else ""
        how = " · 실행권한" if kind == "exec" else ""
        exec_flags: List[str] = []
        if kind == "exec":
            for key in agents:
                exec_flags += list(local_council.exec_spec(key, self.server.presets[key])
                                   .get("exec_flags") or [])
        # 이 잡의 워커를 띄울 책임을 한 번만 가져간다(대기열 훅과의 이중 시작 방지).
        started_here = self.server.jobs.launch(job["job_id"])
        snapshot = self.server.jobs.snapshot(job["job_id"]) or {}
        if snapshot.get("status") == "queued":
            acknowledge_enqueue()
            position = snapshot.get("queue_position")
            self.server.add_timeline(
                "job", f"대기열 접수({via}){where}{how} · {mask_tail(str(topic))[:60]} · {position}번째",
                agent="mungchi", caller=caller)
            emit(f"[{clock_kst()}] {job['job_id']} 대기열 접수 · {', '.join(agents)} · "
                 f"{position}번째 · {via}")
            return (HTTPStatus.ACCEPTED, {
                "ok": True,
                "job_id": job["job_id"],
                "status": "queued",
                "queued": True,
                "queue_position": position,
                "queue_total": self.server.jobs.queue_state().get("total", 0),
                "kind": kind,
                **({"task_kind": task_kind} if task_kind else {}),
                "kind_label": KIND_LABELS.get(kind, kind),
                "agents": agents,
                "timeout": timeout,
                "stall_after_s": stall_after_s,
                "topic": topic,
                "permissions": "exec" if kind == "exec" else "read-only",
                "exec_flags": exec_flags,
                "project_id": job.get("project_id", ""),
                "project_label": job.get("project_label", ""),
                "context_chars": job.get("context_chars", 0),
                "context_digest": job.get("context_digest", ""),
                "poll": f"/jobs/{job['job_id']}",
                "created_at": iso_kst(job["created_at"]),
                "caller": office_callers.public_caller(caller),
                "board_id": board_id,
                "timeout_starts_at": "started_at",
                "detail": "앞 작업이 끝나면 자동으로 시작됩니다. 제한시간은 실행 시작부터 계산합니다(취소: POST /jobs/<id>/cancel).",
            })
        if started_here:
            # 이 요청이 시작 책임을 가져갔다 — 취소됐더라도 워커를 반드시 띄운다.
            # (취소된 잡의 워커가 즉시 끝나며 슬롯을 돌려준다. 띄우지 않으면 슬롯이 잠긴다.)
            self.server.add_timeline("job",
                                     f"{KIND_LABELS.get(kind, kind)} 요청({via}){where}{how} · "
                                     f"{mask_tail(str(topic))[:80]}",
                                     agent="mungchi", caller=caller)
            if not self.server.spawn_job_worker(job, via=via):
                # 슬롯을 잡아 두고 스레드를 못 띄우면 4슬롯이 영구 고갈된다 — abort_start 가 돌려줬다.
                if claim:
                    office_approvals.finish_bridge(self.server.approval_db, claim, result="rejected:worker_start_failed")
                return (HTTPStatus.SERVICE_UNAVAILABLE,
                                {"ok": False, "error": "worker_start_failed",
                                 "job_id": job["job_id"],
                                 "detail": "작업 스레드를 시작하지 못했습니다."})
            snapshot = self.server.jobs.snapshot(job["job_id"]) or {}
        acknowledge_enqueue()
        if snapshot.get("status") != "running":
            # 접수 직후(또는 응답 전에) 취소·완료된 잡 — 'running' 이라고 거짓말하지 않는다.
            status_now = snapshot.get("status")
            detail = ("작업이 취소되었습니다." if status_now == "canceled"
                      else "응답 전에 이미 끝난 작업입니다.")
            return (HTTPStatus.ACCEPTED, {
                "ok": True,
                "job_id": job["job_id"],
                "status": status_now,
                "canceled": status_now == "canceled",
                "kind": kind,
                **({"task_kind": task_kind} if task_kind else {}),
                "kind_label": KIND_LABELS.get(kind, kind),
                "agents": agents,
                "timeout": timeout,
                "stall_after_s": stall_after_s,
                "topic": topic,
                "permissions": "exec" if kind == "exec" else "read-only",
                "exec_flags": exec_flags,
                "project_id": job.get("project_id", ""),
                "project_label": job.get("project_label", ""),
                "context_chars": job.get("context_chars", 0),
                "context_digest": job.get("context_digest", ""),
                "poll": f"/jobs/{job['job_id']}",
                "created_at": iso_kst(job["created_at"]),
                "caller": office_callers.public_caller(caller),
                "board_id": board_id,
                "detail": detail,
            })
        # started_here 가 False 이고 스냅숏이 running: 대기열 훅이 이미 이 잡을 띄웠다.
        # 이 핸들러는 스레드를 또 띄우지 않고 응답만 한다(같은 job_id 워커 2개 방지).
        emit(f"[{clock_kst()}] {job['job_id']} 시작 · {', '.join(agents)} · {timeout}s · {via}"
             f" · {job.get('cwd') or REPO_ROOT}"
             + (f" · 실행권한 {' '.join(exec_flags)}" if kind == "exec" else ""))
        return (HTTPStatus.ACCEPTED, {
            "ok": True,
            "job_id": job["job_id"],
            "status": "running",
            "kind": kind,
            **({"task_kind": task_kind} if task_kind else {}),
            "kind_label": KIND_LABELS.get(kind, kind),
            "agents": agents,
            "timeout": timeout,
            "stall_after_s": stall_after_s,
            "topic": topic,
            # 실행 위임이면 권한 열림 + 실제 붙는 플래그(회의·로컬 지시는 read-only)
            "permissions": "exec" if kind == "exec" or (loop and loop.tools_profile == "write") else "read-only",
            "exec_flags": exec_flags,
            "project_id": job.get("project_id", ""),
            "project_label": job.get("project_label", ""),
            "context_chars": job.get("context_chars", 0),
            "context_digest": job.get("context_digest", ""),
            "poll": f"/jobs/{job['job_id']}",
            "created_at": iso_kst(job["created_at"]),
            "caller": office_callers.public_caller(caller),
            "board_id": board_id,
        })

    def _resolve_project(self, data: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], str]:
        raw = data.get("project_id")
        if raw is not None and not isinstance(raw, str):
            return None, "'project_id' 는 문자열이어야 합니다."
        project = self.server.projects.get(raw.strip() if raw else None)
        if not project:
            return None, "등록된 프로젝트를 찾지 못했습니다. GET /api/projects 로 확인하세요."
        if not Path(project["canonical_root"]).is_dir():
            return None, "등록된 프로젝트 폴더를 찾지 못했습니다."
        return project, ""

    def _prepare_context(self, data: Dict[str, Any], project: Dict[str, Any],
                         default_attach: bool) -> Tuple[str, Dict[str, Any], str, str]:
        """'context' 문자열이 있으면 그것을, 없으면 프로젝트 자료를 모아 붙인다.

        돌려주는 것: (붙일 자료, 메타, 오류 문구, 오류 코드). 정상이면 오류는 빈 문자열.
        """
        raw = data.get("context") or ""
        if not isinstance(raw, str):
            return "", {}, "'context' 는 문자열이어야 합니다.", "bad_context"
        attach = data.get("attach_context")
        if attach is None:
            attach = default_attach
        if raw.strip():
            if len(raw) > MAX_CONTEXT_CHARS:
                return "", {}, f"참고 자료는 {MAX_CONTEXT_CHARS:,}자 이하여야 합니다.", "context_too_long"
            return raw, {"digest": hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16],
                         "total_chars": len(raw), "sources": []}, "", ""
        if not attach:
            return "", {}, "", ""
        collected = collect_project_context(project, refresh=bool(data.get("refresh_context")))
        if collected["total_chars"] == 0:
            return "", collected, "", ""
        return collected["text"], collected, "", ""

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
        project, err = self._resolve_project(data)
        if err:
            self._bad_request("bad_project", err)
            return
        assert project is not None
        context, meta, err, code = self._prepare_context(data, project, default_attach=True)
        if err:
            self._bad_request(code or "bad_context", err)
            return
        agents, err = validate_agents(data.get("agents"), self.server.agent_order)
        if err:
            self._bad_request("bad_agents", err)
            return
        timeout, err = validate_timeout(data.get("timeout"))
        if err:
            self._bad_request("bad_timeout", err)
            return
        # 선택: 공유 안건에 연결하면 그 대화 기록을 자료 앞에 붙이고, 답변을 안건에 올린다.
        board_id = data.get("board_id") or ""
        if board_id:
            thread = self.server.board.context_text(board_id) if isinstance(board_id, str) else None
            if thread is None:
                self._bad_request("bad_board", "'board_id' 안건을 찾지 못했습니다. GET /api/board 로 확인하세요.")
                return
            context = thread + ("\n\n" + context if context else "")
        prompt = build_council_prompt(topic, context, role=project.get("role", ""),
                                      project=project["label"])
        if len(prompt) > MAX_PROMPT_CHARS:
            self._bad_request("prompt_too_long",
                              f"안건+참고 자료가 너무 깁니다({len(prompt):,}자). "
                              f"합쳐서 {MAX_PROMPT_CHARS:,}자 이하로 줄여 주세요.")
            return
        self._start_job("run", topic.strip(), agents, timeout,
                        {key: prompt for key in agents}, "external", project, meta,
                        board_id=board_id, queue_if_busy=bridge_feature("COUNCIL_QUEUE"), submission=data)

    def _handle_exec(self) -> None:
        data = self._read_json()
        if data is None:
            return
        agent = data.get("agent")
        if not isinstance(agent, str) or agent.strip().lower() not in self.server.presets:
            self._bad_request("bad_agent",
                              f"'agent' 는 {', '.join(self.server.agent_order)} 중 하나여야 합니다.")
            return
        key = agent.strip().lower()
        task_kind = data.get("task_kind", "")
        if task_kind != "" and (task_kind != office_job_policy.IMAGE_TASK or key != "gemini"):
            self._bad_request("bad_task_kind", "'task_kind=image'는 제미나이 실행에서 사용할 수 있습니다.")
            return
        prompt = data.get("prompt")
        if not isinstance(prompt, str) or not prompt.strip():
            self._bad_request("prompt_required", "'prompt' 에 지시문을 넣어 주세요.")
            return
        if len(prompt) > MAX_PROMPT_CHARS:
            self._bad_request("prompt_too_long", f"프롬프트는 {MAX_PROMPT_CHARS:,}자 이하여야 합니다.")
            return
        # 단건 지시는 timeout 을 안 주면 MAX_TIMEOUT(3600초)까지 여유를 주고,
        # 그보다 먼저 활동(출력·파일·git 변화)이 stall_after_s 동안 없을 때만 끊는다.
        timeout, err = validate_timeout(data.get("timeout"), default=EXEC_DEFAULT_TIMEOUT)
        if err:
            self._bad_request("bad_timeout", err)
            return
        raw_stall = data.get("stall_after_s")
        if (raw_stall is None or raw_stall == "") and task_kind == office_job_policy.IMAGE_TASK:
            stall_after_s, err = EXEC_IMAGE_STALL_AFTER_S, ""
        else:
            stall_after_s, err = validate_stall_after_s(raw_stall)
        if err:
            self._bad_request("bad_stall_after_s", err)
            return
        # 실행 위임은 그 폴더에서 실제로 파일을 고치고 node 를 돌리므로, 원하면 등록된
        # 프로젝트를 지정할 수 있다(없으면 지금처럼 저장소 루트에서 돈다).
        project: Optional[Dict[str, Any]] = None
        if data.get("project_id"):
            project, err = self._resolve_project(data)
            if err:
                self._bad_request("bad_project", err)
                return
        topic = str(data.get("topic") or prompt.strip())[:200]
        if task_kind and not office_job_policy.supports_image_route(self.server.presets[key]):
            self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, {
                "ok": False, "error": "gemini_image_route_unavailable",
                "detail": "제미나이 이미지 작업에 필요한 Antigravity 실행 경로가 구성되지 않았습니다.",
            })
            return
        board_id = data.get("board_id", "")
        if board_id and (not isinstance(board_id, str) or not self.server.board.get_topic(board_id)):
            self._bad_request("bad_board", "연결할 안건을 찾지 못했습니다.")
            return
        command = prompt.strip() + exec_notice_for(data, task_kind)
        delegation_notice = exec_delegation_notice(key, prompt, data, task_kind)
        if delegation_notice:
            command += delegation_notice
        if task_kind:
            command += "\n\n이 요청은 이미지 생성·편집 작업으로 접수되었습니다. 위 이미지 모델 정책을 적용하세요."
        if len(command) > MAX_PROMPT_CHARS:
            self._bad_request("prompt_too_long",
                              f"프롬프트는 {MAX_PROMPT_CHARS:,}자 이하여야 합니다.")
            return
        self._start_job("exec", topic, [key], timeout, {key: command}, "external",
                        project, board_id=board_id, queue_if_busy=True, task_kind=task_kind,
                        submission=data, stall_after_s=stall_after_s)

    def _handle_loop(self) -> None:
        data = self._read_json()
        if data is None:
            return
        try:
            loop = office_loop.validate(data, MAX_TOPIC_CHARS, self.server.token)
        except office_loop.InputError as exc:
            self._bad_request(exc.code, str(exc))
            return
        timeout, err = validate_timeout(data.get("timeout", LOOP_DEFAULT_TIMEOUT))
        if err or timeout < 120:
            self._bad_request("bad_timeout", f"'timeout'은 120~{MAX_TIMEOUT}초 사이여야 합니다.")
            return
        if any(key not in self.server.presets for key in loop.participants):
            self._bad_request("bad_participants", "연결되지 않은 순차 회의 참가자가 있습니다.")
            return
        if loop.tools_profile == "write" and not office_callers.role_allows(
                self._caller["role"], office_callers.ROLE_EXEC):
            self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "forbidden_role",
                            "required_role": office_callers.ROLE_EXEC,
                            "detail": "쓰기 도구를 사용하는 회의에는 실행 권한이 필요합니다."})
            return
        if loop.board_id and self.server.board.get_topic(loop.board_id) is None:
            self._bad_request("bad_board", "'board_id' 안건을 찾지 못했습니다.")
            return
        if not loop.runner.is_file():
            self._send_json(HTTPStatus.SERVICE_UNAVAILABLE,
                            {"ok": False, "error": "loop_runner_missing", "detail": str(loop.runner)})
            return
        self._start_job("loop", loop.topic, loop.participants, timeout, {}, "external",
                        board_id=loop.board_id, loop=loop, queue_if_busy=bridge_feature("COUNCIL_QUEUE"),
                        submission=data)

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
        project, err = self._resolve_project(data)
        if err:
            self._bad_request("bad_project", err)
            return
        assert project is not None
        # /run 과 같은 검증·같은 자료 수집 함수를 쓴다(예전에는 context 가 문자열이 아니면 조용히 버렸다).
        context, meta, err, code = self._prepare_context(data, project, default_attach=True)
        if err:
            self._bad_request(code or "bad_context", err)
            return
        agents, err = validate_agents(data.get("agents"), self.server.agent_order)
        if err:
            self._bad_request("bad_agents", err)
            return
        timeout, err = validate_timeout(data.get("timeout"))
        if err:
            self._bad_request("bad_timeout", err)
            return
        board_id = data.get("board_id") or ""
        if board_id:
            thread = self.server.board.context_text(board_id) if isinstance(board_id, str) else None
            if thread is None:
                self._bad_request("bad_board", "'board_id' 안건을 찾지 못했습니다.")
                return
            context = thread + ("\n\n" + context if context else "")
        prompt = build_council_prompt(topic, context, role=project.get("role", ""),
                                      project=project["label"])
        if len(prompt) > MAX_PROMPT_CHARS:
            self._bad_request("prompt_too_long",
                              f"안건+참고 자료가 너무 깁니다({len(prompt):,}자). "
                              f"합쳐서 {MAX_PROMPT_CHARS:,}자 이하로 줄여 주세요.")
            return
        self._start_job("local-run", topic.strip(), agents, timeout,
                        {key: prompt for key in agents}, "local-ui", project, meta,
                        board_id=board_id, queue_if_busy=bridge_feature("COUNCIL_QUEUE"), submission=data)

    def _handle_inbox_post(self) -> None:
        local = self._is_local_request()
        if not local and not self._bearer_ok():
            self.close_connection = True
            self._send_json(HTTPStatus.FORBIDDEN,
                            {"ok": False, "error": "local_only",
                             "detail": "메모 남기기는 PC 화면에서만 됩니다."})
            return
        ctype = (self.headers.get("Content-Type") or "").lower()
        raw_images: List[Any] = []
        if ctype.startswith("multipart/form-data"):
            form = self._read_multipart()
            if form is None:
                return
            text = form.get("text") or form.get("message") or ""
            for part in form.get("_files", []):
                raw_images.append({"data": base64.b64encode(part["data"]).decode("ascii"),
                                   "name": part.get("name", ""), "mime": part.get("mime", "")})
        else:
            data = self._read_json(max_bytes=MAX_INBOX_BODY_BYTES)
            if data is None:
                return
            text = data.get("text") or data.get("message") or ""
            form = data
            raw_images = data.get("images") or []
            if raw_images and not isinstance(raw_images, list):
                self._bad_request("bad_images", "'images' 는 배열이어야 합니다.")
                return
        if not isinstance(text, str):
            self._bad_request("text_required", "메모 내용은 문자열이어야 합니다.")
            return
        if not text.strip() and not raw_images:
            self._bad_request("text_required", "남길 메모 내용(또는 이미지)을 적어 주세요.")
            return
        if len(text) > 8000:
            self._bad_request("text_too_long", "메모는 8,000자 이하여야 합니다.")
            return
        if len(raw_images) > MAX_IMAGES_PER_MESSAGE:
            self._bad_request("too_many_images",
                              f"이미지는 한 번에 {MAX_IMAGES_PER_MESSAGE}장까지 붙일 수 있습니다.")
            return
        images: List[Dict[str, Any]] = []
        for item in raw_images:
            if not isinstance(item, dict):
                self._bad_request("bad_images", "'images' 안에는 {data,name} 객체만 넣을 수 있습니다.")
                return
            decoded, err = decode_image_payload(item)
            if err or not decoded:
                self._bad_request("bad_image", err or "이미지를 읽지 못했습니다.")
                return
            images.append(decoded)
        board_id, drive_url = form.get("board_id", ""), form.get("drive_url", "")
        if board_id or drive_url:
            if not isinstance(board_id, str) or not self.server.board.get_topic(board_id):
                self._bad_request("bad_board", "미디어를 전달할 안건을 찾지 못했습니다.")
                return
            if not isinstance(drive_url, str) or not re.fullmatch(
                    r"https://drive\.google\.com/[A-Za-z0-9_./?=%&+~-]{1,2000}", drive_url):
                self._bad_request("bad_drive_url", "원본의 Google Drive HTTPS 링크가 필요합니다.")
                return
            if not text.strip() or len(images) != 1 or not re.fullmatch(
                    re.escape(board_id) + r"__[a-z0-9-]+__v[0-9]{2,}__contact" + re.escape(images[0]["ext"]),
                    images[0]["name"]):
                self._bad_request("bad_media", "요약과 안건ID__묶음명__v01__contact 형식의 콘택트시트 한 장이 필요합니다.")
                return
        message = self.server.add_inbox(text.strip(), images, board_id=board_id, drive_url=drive_url)
        self._send_json(HTTPStatus.CREATED, {"ok": True, "message": message,
                                             "pending": self.server.inbox_stats()["pending"]})

    # -- 자체 업데이트 ------------------------------------------------------
    def _handle_self_update(self) -> None:
        """POST /api/self-update — PC 로컬 화면에서만 `git pull --ff-only` 를 돌린다."""
        if not self._is_local_request():
            self.close_connection = True
            self._send_json(HTTPStatus.FORBIDDEN,
                            {"ok": False, "error": "local_only",
                             "detail": "업데이트는 PC 화면(127.0.0.1/localhost)에서만 누를 수 있습니다."})
            return
        # 본문을 보내 와도 쓰지 않는다. 그래도 남은 바이트 때문에 연결이 꼬이지 않게 비워 둔다.
        raw_length = self.headers.get("Content-Length")
        if raw_length:
            try:
                length = int(raw_length)
            except ValueError:
                length = 0
            if length > 0:
                try:
                    self.rfile.read(min(length, 8192))
                    self._body_read = True
                except (OSError, ValueError):
                    self.close_connection = True
        result = self_update_with_deadline(REPO_ROOT)
        self._send_json(HTTPStatus.OK, result)

    def _handle_shutdown(self, idle_only: bool = False) -> None:
        if not self._is_local_request():
            self.close_connection = True
            self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "local_only"})
            return
        # The local UI's header exemption must not authorize a watchdog shutdown.
        if (self._bearer_caller() or {}).get("kind") != "legacy":
            self.close_connection = True
            self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "unauthorized"})
            return
        if not self._discard_body():
            self._bad_request("invalid_body", "종료 요청에는 본문이 필요하지 않습니다.")
            return

        server = self.server

        def drain_and_stop() -> None:
            try:
                server.drain_jobs()
            finally:
                server.shutdown()

        self.close_connection = True
        if idle_only:
            # 잡 확인과 접수 차단을 분리하면 ACK 뒤 강제 정리 직전에 새 잡이 시작될 수 있다.
            with server._shutdown_lock:
                accepted = not server._shutdown_requested and not server._orca_inflight
                if accepted and server.orca_db is not None:
                    try:
                        accepted = all(item["state"] == "released" for item in
                                       office_orca_lease.snapshot(server.orca_db)["leases"])
                    except office_orca_lease.LeaseError:
                        accepted = False
                accepted = accepted and server.jobs.close_if_idle()
                if accepted:
                    server._shutdown_requested = True
            if not accepted:
                self._send_json(HTTPStatus.CONFLICT, {"ok": False, "error": "bridge_busy"})
                return
            try:
                self._send_json(HTTPStatus.ACCEPTED, {"ok": True, "state": "idle_draining",
                                                      "pid": os.getpid()})
            finally:
                # 접수는 이미 닫혔다. ACK 유실 시에도 승인된 정리를 마친다.
                threading.Thread(target=drain_and_stop, name="office-shutdown", daemon=True).start()
            return

        try:
            self._send_json(HTTPStatus.ACCEPTED, {"ok": True, "state": "draining",
                                                  "detail": "실행 중인 작업을 정리하고 종료합니다."})
        finally:
            # Finish the accepted operation even if the client disconnects during the ACK.
            with server._shutdown_lock:
                if not server._shutdown_requested:
                    threading.Thread(target=drain_and_stop, name="office-shutdown", daemon=True).start()
                    server._shutdown_requested = True

    def _handle_tunnel_restart(self, idle_only: bool = False) -> None:
        """POST /api/tunnel/restart — 터널만 다시 연다(PC 로컬 전용).

        ngrok 에이전트가 살아 있는데 터널이 없거나(lost) 주소가 바뀐(mismatch) 경우에만,
        60초 쿨다운으로 `launch_office.py --tunnel-only` 를 띄운다. 원격 요청은 403.
        """
        if not self._is_local_request():
            self.close_connection = True
            self._send_json(HTTPStatus.FORBIDDEN,
                            {"ok": False, "error": "local_only",
                             "detail": "터널 재개는 PC 화면(127.0.0.1/localhost)에서만 할 수 있습니다."})
            return
        self._discard_body()
        if idle_only:
            if (self._bearer_caller() or {}).get("kind") != "legacy":
                self.close_connection = True
                self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "unauthorized"})
                return
            result = self.server.jobs.run_if_idle(self.server.restart_tunnel)
            if result is None:
                self._send_json(HTTPStatus.CONFLICT, {"ok": False, "error": "bridge_busy"})
                return
            # 200은 서버가 조건을 확인했다는 신호다. 실제 복구 여부는 기존 검사로 판정한다.
            self._send_json(HTTPStatus.OK, result)
            return
        result = self.server.restart_tunnel()
        self._send_json(HTTPStatus.OK if result.get("ok") else HTTPStatus.CONFLICT, result)

    # -- ngrok 고정 도메인 설정 ----------------------------------------------
    def _handle_ngrok_config_get(self) -> None:
        """GET /api/ngrok-config — 저장된 ngrok 설정을 토큰 없이 보여 준다(PC 로컬 전용)."""
        if not self._is_local_request():
            self.close_connection = True
            self._send_json(HTTPStatus.FORBIDDEN,
                            {"ok": False, "error": "local_only",
                             "detail": "ngrok 설정은 PC 화면(127.0.0.1/localhost)에서만 볼 수 있습니다."})
            return
        self._send_json(HTTPStatus.OK, {"ok": True, **load_ngrok_config(REPO_ROOT)})

    def _handle_ngrok_config(self) -> None:
        """POST /api/ngrok-config — {"domain", "authtoken"} 를 .office_ngrok.json 에 저장.

        `/api/self-update` 와 같은 규칙: PC 로컬 요청만(터널로 들어온 요청은 토큰이 있어도 403).
        런처가 다음 실행에서 이 파일을 읽어 ngrok 고정 도메인 터널을 연다.
        """
        if not self._is_local_request():
            self.close_connection = True
            self._send_json(HTTPStatus.FORBIDDEN,
                            {"ok": False, "error": "local_only",
                             "detail": "ngrok 설정은 PC 화면(127.0.0.1/localhost)에서만 저장됩니다."})
            return
        data = self._read_json()
        if data is None:
            return
        result = save_ngrok_config(REPO_ROOT, data.get("domain"), data.get("authtoken"))
        if not result.get("ok"):
            self._send_json(HTTPStatus.BAD_REQUEST, result)
            return
        self.server.add_timeline("system", f"ngrok 고정 도메인 저장 · {result.get('domain')}", agent="mungchi")
        emit(f"[{clock_kst()}] ngrok 설정 저장 · {result.get('domain')} "
             f"(authtoken {'있음' if result.get('has_authtoken') else '없음'})")
        self._send_json(HTTPStatus.CREATED, result)

    # -- 피클 데스크 대리 초안 릴레이 설정 ---------------------------------
    def _handle_desk_relay_config_get(self) -> None:
        """GET /api/desk-relay-config — 대리 초안 릴레이 설정(키는 마스킹, PC 로컬 전용)."""
        if not self._is_local_request():
            self.close_connection = True
            self._send_json(HTTPStatus.FORBIDDEN,
                            {"ok": False, "error": "local_only",
                             "detail": "대리 초안 설정은 PC 화면(127.0.0.1/localhost)에서만 볼 수 있습니다."})
            return
        cfg = desk_proxy_worker.load_config(REPO_ROOT)
        worker_log = REPO_ROOT / desk_proxy_worker.PROXY_LOG_FILE_NAME
        self._send_json(HTTPStatus.OK, {
            "ok": True,
            "path": cfg.get("path", ""),
            "relay_url": cfg.get("relay_url", ""),
            "relay_key_masked": (desk_proxy_worker.mask_key(cfg.get("relay_key", ""))
                                 if cfg.get("has_saved_key") else ""),
            "enabled": bool(cfg.get("enabled", True)) and bool(cfg.get("relay_url")),
            "log_path": str(worker_log),
            "log_exists": worker_log.is_file(),
            "hint": "릴레이 URL·키를 저장한 뒤 PC 오피스를 다시 켜면 「뭉치 대리·초안」이 켜집니다.",
        })

    def _handle_desk_relay_config(self) -> None:
        """POST /api/desk-relay-config — {"relay_url", "relay_key", "enabled"} 저장.

        `_handle_ngrok_config` 와 같은 규칙: PC 로컬 요청만(터널로 들어온 요청은 토큰이 있어도 403).
        키는 응답에 원문을 돌려주지 않는다.
        """
        if not self._is_local_request():
            self.close_connection = True
            self._send_json(HTTPStatus.FORBIDDEN,
                            {"ok": False, "error": "local_only",
                             "detail": "대리 초안 설정은 PC 화면(127.0.0.1/localhost)에서만 저장됩니다."})
            return
        data = self._read_json()
        if data is None:
            return
        relay_url = data.get("relay_url") or data.get("url") or ""
        relay_key = data.get("relay_key") or data.get("key") or ""
        enabled = data.get("enabled", True) is not False
        result = desk_proxy_worker.save_config(REPO_ROOT, relay_url, relay_key, enabled=enabled)
        if not result.get("ok"):
            self._send_json(HTTPStatus.BAD_REQUEST, result)
            return
        self.server.add_timeline("system", "피클 데스크 대리 초안 릴레이 저장", agent="mungchi")
        emit(f"[{clock_kst()}] 대리 초안 릴레이 저장 · {result.get('relay_url')} "
             f"(키 {result.get('relay_key_masked')})")
        self._send_json(HTTPStatus.CREATED, result)

    # -- 프로젝트 ---------------------------------------------------------
    def _handle_project_register(self) -> None:
        if not self._is_local_request():
            self.close_connection = True
            self._send_json(HTTPStatus.FORBIDDEN,
                            {"ok": False, "error": "local_only",
                             "detail": "프로젝트 등록은 PC 화면(127.0.0.1/localhost)에서만 됩니다."})
            return
        data = self._read_json()
        if data is None:
            return
        raw_path = data.get("path") or data.get("root") or ""
        entry, err = self.server.projects.register(
            str(raw_path),
            label=str(data.get("label") or ""),
            role=str(data.get("role") or ""),
            issue_repo=str(data.get("issue_repo") or ""),
            require_git=bool(data.get("require_git")),
        )
        if err or not entry:
            self._bad_request("project_not_registered", err or "프로젝트를 등록하지 못했습니다.")
            return
        self.server.add_timeline("system", f"프로젝트 등록 · {entry['label']}", agent="mungchi")
        self._send_json(HTTPStatus.CREATED, {
            "ok": True,
            "project": {"id": entry["id"], "label": entry["label"], "root": entry["root"],
                        "role": entry["role"], "issue_repo": entry["issue_repo"],
                        "is_default": False},
        })

    def _send_project_context(self, raw_id: str, query: Dict[str, List[str]]) -> None:
        pid = unquote(raw_id).strip()
        project = self.server.projects.get(pid)
        if not project:
            self._send_json(HTTPStatus.NOT_FOUND,
                            {"ok": False, "error": "project_not_found", "project_id": pid})
            return
        refresh = str((query.get("refresh") or ["0"])[0]).lower() in ("1", "true", "yes")
        collected = collect_project_context(project, refresh=refresh)
        full = str((query.get("full") or ["0"])[0]).lower() in ("1", "true", "yes")
        payload: Dict[str, Any] = {
            "ok": True,
            "project_id": project["id"],
            "label": project["label"],
            "role": project.get("role", ""),
            "collected_at": collected["collected_at"],
            "sources": collected["sources"],
            "total_chars": collected["total_chars"],
            "truncated": collected["truncated"],
            "digest": collected["digest"],
            "preview": collected["text"][:400],
            "summary": project_summary(project),
            "cache_seconds": CONTEXT_CACHE_SECONDS,
        }
        if full:
            payload["text"] = collected["text"]
        self._send_json(HTTPStatus.OK, payload)

    def _send_inbox_file(self, raw_name: str, query: Dict[str, List[str]]) -> None:
        name = unquote(raw_name).strip()
        if not re.fullmatch(r"msg_[0-9a-f]{10}_[1-9][0-9]?\.(png|jpg|webp)", name):
            self._send_json(HTTPStatus.NOT_FOUND,
                            {"ok": False, "error": "file_not_found", "name": name})
            return
        path = self.server.inbox_dir / name
        try:
            data = path.read_bytes()
        except OSError:
            self._send_json(HTTPStatus.NOT_FOUND,
                            {"ok": False, "error": "file_not_found", "name": name})
            return
        ctype = IMAGE_EXTS.get(path.suffix.lower(), "application/octet-stream")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "private, max-age=300")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Disposition", f'inline; filename="{name}"')
        self._send_cors_headers()
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True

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
                                        "pending": self.server.inbox_stats()["pending"]})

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
        reply = self.server.add_reply(text.strip(), self._caller)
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


def print_banner(server: OfficeBridgeServer, host: str, port: int) -> None:
    clis = server.cli_status()
    line = "=" * 68
    emit()
    emit(line)
    emit("   뭉치 PC 협업 사무실 브리지  v" + SERVICE_VERSION)
    emit(line)
    emit(f"   주소(로컬) : http://127.0.0.1:{port}" if host in ("127.0.0.1", "0.0.0.0")
         else f"   주소       : http://{host}:{port}")
    emit("")
    emit("   CLI      상태   버전 / 경로")
    emit("   " + "-" * 60)
    for key in AGENT_ORDER:
        info = clis.get(key, {})
        state = "OK " if info.get("installed") else "없음"
        detail = info.get("version") or info.get("path") or "-"
        binary = info.get("binary") or ""
        if binary and binary != key:
            detail = f"[{binary}] {detail}"  # 제미나이: agy / gemini 중 실제로 쓰는 바이너리
        emit(f"   {key:<8} {state:<6} {detail[:48]}")
    missing = [k for k in AGENT_ORDER if not clis.get(k, {}).get("installed")]
    if missing:
        emit("")
        emit("   [!] 없는 CLI: " + ", ".join(missing))
        emit("       터미널에서 한 번 설치·로그인하면 무과금으로 돕니다.")
    emit("")
    default_project = server.projects.get(None)
    emit("   프로젝트   : " + (f"{default_project['label']} ({default_project['id']})"
                              if default_project else "(등록 없음)")
           + f" · 등록 {len(server.projects.list_public(local=True))}개")
    emit("")
    emit("   PC 화면 대시보드: http://localhost:%d" % port)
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
                        help="Bearer 토큰 직접 지정(기본: .office_bridge.secret 고정 토큰)")
    parser.add_argument("--token-file", default=str(REPO_ROOT / TOKEN_FILE_NAME),
                        help="이번 실행의 토큰을 적어 두는 런타임 파일(종료 시 삭제)")
    parser.add_argument("--no-token-file", action="store_true", help="토큰 파일을 만들지 않는다")
    parser.add_argument("--secret-file", default=str(REPO_ROOT / SECRET_FILE_NAME),
                        help="고정 토큰을 보관하는 비밀 파일(0600, 다음 실행에도 재사용)")
    parser.add_argument("--no-secret-file", action="store_true",
                        help="고정 토큰을 저장하지 않고 매번 새로 만든다")
    parser.add_argument("--tunnel-file", default=str(REPO_ROOT / TUNNEL_FILE_NAME),
                        help="cloudflared 터널 주소를 읽어 올 파일")
    parser.add_argument("--state-file", default=str(REPO_ROOT / STATE_FILE_NAME),
                        help="받은편지함·답장을 보관할 파일")
    parser.add_argument("--callers-file", default=str(REPO_ROOT / office_callers.CALLERS_FILE_NAME),
                        help="외부 AI 호출자 명부(기본 .office_callers.json, scripts/office_callers.py 로 관리)")
    parser.add_argument("--board-file", default=str(REPO_ROOT / office_board.BOARD_FILE_NAME),
                        help="공유 안건·메시지 보드를 보관할 파일")
    parser.add_argument("--config", help="CLI 프리셋 오버라이드 JSON (council.config.json)")
    parser.add_argument("--projects-file", default=str(REPO_ROOT / PROJECTS_FILE_NAME),
                        help="프로젝트 목록 파일(기본 .office_projects.json)")
    parser.add_argument("--inbox-dir", default=str(REPO_ROOT / INBOX_FILES_DIR_NAME),
                        help="받은편지함 첨부 이미지 폴더")
    parser.add_argument("--no-default-project", action="store_true",
                        help="이 저장소 자동 등록을 건너뛴다")
    parser.add_argument("--open", action="store_true", help="시작 후 기본 브라우저로 대시보드를 연다")
    parser.add_argument("--no-minutes", action="store_true",
                        help="회의록을 docs/01-meeting-notes/ 에 자동 저장하지 않는다")
    parser.add_argument("--allowed-origin", action="append", default=[],
                        help="브라우저에서 브리지를 부를 수 있는 추가 출처(예: https://my.desk). 여러 번 쓸 수 있다")
    parser.add_argument("--no-watchdog", action="store_true",
                        help="고착 잡 회수 워치독을 켜지 않는다(시험용)")
    parser.add_argument("--no-tunnel-watch", action="store_true",
                        help="터널 상태 감시(20초 주기)를 켜지 않는다(시험용)")
    parser.add_argument("--exit-on-stdin-close", action="store_true",
                        help="부모 앱(데스크톱 셸)이 종료되어 stdin 이 닫히면 스스로 정리하고 끝낸다")
    parser.add_argument("--version", action="version", version=f"%(prog)s {SERVICE_VERSION}")
    args = parser.parse_args(argv)

    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except (AttributeError, ValueError):
            pass

    token = (args.token or "").strip()
    secret_file = None if args.no_secret_file else Path(args.secret_file)
    if not token:
        if secret_file:
            # 고정 토큰 — 다음 실행에서도 같은 값을 재사용한다(매번 복붙하지 않게).
            token, made_now = load_or_create_secret(secret_file)
            emit(f"[token] 고정 토큰을 {'새로 만들었습니다' if made_now else '재사용합니다'} — {secret_file}")
        else:
            token = secrets.token_urlsafe(24)
    if len(token) < 12:
        emit("[warn] 토큰이 짧습니다. 12자 이상을 권장합니다.")

    presets = local_council.load_config(argparse.Namespace(config=args.config))

    # 환경변수로도 허용 출처를 더할 수 있다(쉼표 구분).
    extra_origins = [x.strip() for x in os.environ.get("OFFICE_ALLOWED_ORIGINS", "").split(",") if x.strip()]
    if extra_origins:
        args.allowed_origin = list(args.allowed_origin or []) + extra_origins

    token_file = None if args.no_token_file else Path(args.token_file)
    tunnel_file = Path(args.tunnel_file) if args.tunnel_file else None
    state_file = Path(args.state_file) if args.state_file else None

    allowed_roots = []
    raw_roots = os.environ.get("OFFICE_PROJECT_ROOTS", "").strip()
    if raw_roots:
        for piece in raw_roots.split(os.pathsep):
            piece = piece.strip()
            if piece:
                allowed_roots.append(Path(os.path.expanduser(piece)))
    projects = ProjectRegistry(
        Path(args.projects_file) if args.projects_file else None,
        None if args.no_default_project else REPO_ROOT,
        allowed_roots or None,
    )

    try:
        server = OfficeBridgeServer((args.host, args.port), BridgeHandler,
                                    token=token, presets=presets,
                                    token_file=token_file, tunnel_file=tunnel_file,
                                    state_file=state_file,
                                    save_minutes_enabled=not args.no_minutes,
                                    projects=projects,
                                    inbox_dir=Path(args.inbox_dir) if args.inbox_dir else None,
                                    allowed_origins=args.allowed_origin,
                                    callers_file=Path(args.callers_file) if args.callers_file else None,
                                    board_file=Path(args.board_file) if args.board_file else None)
    except OSError as exc:
        emit()
        emit(f"[!] {args.host}:{args.port} 에 서버를 열지 못했습니다: {exc}")
        emit("    이미 다른 서버가 그 포트를 쓰고 있다면 --port 8766 처럼 다른 번호로 실행하세요.")
        return 1

    server.add_timeline("system", "브리지 서버 시작", agent="mungchi")
    registered = server.callers.entries()
    if registered:
        emit("[callers] 외부 AI " + ", ".join(
            f"{e['name']}({office_callers.ROLE_LABELS[e['role']]})" for e in registered))
    for problem in server.callers.problems:
        emit(f"[warn] 호출자 명부: {problem}")
    if not args.no_watchdog:
        server.start_watchdog()
    if not args.no_tunnel_watch:
        try:
            server.start_tunnel_watch()
        except Exception as exc:  # noqa: BLE001 - 감시가 서버 기동을 막으면 안 된다
            emit(f"[warn] 터널 감시를 켜지 못했습니다: {exc}")
    if token_file:
        try:
            write_private_text(token_file, token + "\n")
        except OSError as exc:
            emit(f"[warn] 토큰 파일을 쓰지 못했습니다: {exc}")
            token_file = None
            server.token_file = None

    print_banner(server, args.host, args.port)

    if args.open:
        url = f"http://127.0.0.1:{args.port}/"
        threading.Timer(0.8, lambda: _open_browser(url)).start()

    def _raise_interrupt(_signum, _frame):
        raise KeyboardInterrupt

    # 윈도우는 Ctrl+C(SIGINT)·창 닫기(SIGBREAK), 유닉스는 SIGTERM 도 같은 길로 모은다.
    for _name in ("SIGTERM", "SIGBREAK"):
        _sig = getattr(signal, _name, None)
        if _sig is None:
            continue
        try:
            signal.signal(_sig, _raise_interrupt)
        except (AttributeError, ValueError, OSError):
            pass
    if args.exit_on_stdin_close:
        # 데스크톱 앱이 죽으면 stdin 파이프가 닫힌다 — 그때 자식 CLI 까지 정리하고 내려간다.
        threading.Thread(target=_watch_stdin, name="office-stdin-watch", daemon=True).start()

    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        emit("\n[stop] Ctrl+C — 브리지 서버를 종료합니다.")
    finally:
        # 신규 접수는 serve_forever 종료로 막혔고, 실행 중이던 자식 CLI 를 정리한 뒤 소켓을 닫는다.
        server.stop_watchdog()
        server.stop_tunnel_watch()
        server.drain_jobs()
        server.shutdown()
        server.server_close()
        if token_file and token_file.is_file():
            try:
                if token_file.read_text(encoding="utf-8").strip() == token:
                    token_file.unlink()
            except OSError:
                pass
    return 0


def _watch_stdin() -> None:
    """표준입력이 닫히면(부모 프로세스 종료) 메인 스레드에 interrupt 를 건다."""
    global _STDIN_INTERRUPTED
    try:
        sys.stdin.buffer.read()
    except (OSError, ValueError, AttributeError):
        return
    if _STDIN_INTERRUPTED:
        return                      # 종료 정리 중 재발생으로 finally 를 끊지 않는다
    _STDIN_INTERRUPTED = True
    try:
        import _thread
        _thread.interrupt_main()
    except Exception:  # noqa: BLE001 - 이미 종료 중이면 조용히 지나간다
        pass


def _open_browser(url: str) -> None:
    try:
        webbrowser.open(url)
    except Exception:  # noqa: BLE001
        pass


if __name__ == "__main__":
    sys.exit(main())
