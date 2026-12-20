#!/usr/bin/env python3
"""
local_council.py — PC에 설치된 4대장 CLI로 '과금 0원' 회의를 돌리고 회의록을 남긴다.

오픈라우터·이미지 API를 쓰지 않는다. PC에 이미 로그인돼 있는 코덱스·클로드·제미나이·그록
CLI를 비대화형(headless) 모드로 **동시에** 호출하고, 네 답변을 한 장의 마크다운 회의록으로
묶어 `docs/01-meeting-notes/`에 저장한다. (AGENTS.md §2: 회의록은 01-meeting-notes)

사용 예
  python scripts/local_council.py --check
      → 네 CLI가 설치돼 있는지, 버전이 무엇인지 한눈에 점검

  python scripts/local_council.py --topic "Lv.1 001~003 프롬프트 검수" --context AGENTS.md
      → 네 CLI에 같은 안건을 병렬로 던지고 회의록 저장

  python scripts/local_council.py --topic "2권 표지 카피" --file docs/03-plans/x.md --only claude,grok
  python scripts/local_council.py --topic "..." --dry-run
      → 실제 호출 없이 어떤 명령이 나갈지 출력 (프롬프트 길이·인자 확인)

  python scripts/local_council.py --topic "..." --slack
      → SLACK_BOT_TOKEN 이 있으면 #kdp-coloring-council 에 요약 자동 게시

명령어가 PC 환경과 다르면 아래 CLI_PRESETS 한 줄만 고치면 된다.
저장소 루트에 `council.config.json` 을 두면 그 값이 우선한다(형식은 --print-config 로 출력).

  {
    "claude": {"cmd": ["claude", "-p", "--output-format", "text"], "prompt_stdin": true, "timeout": 900}
  }

플레이스홀더
  {prompt}      완성된 프롬프트 문자열 (argv 인자로 그대로 들어간다)
  {prompt_file} 프롬프트를 저장한 임시 파일 경로 (파일 인자를 받는 CLI용)
  {repo}        작업 폴더(프로젝트 루트) 절대 경로

프리셋 옵션
  "prompt_stdin": true 이면 {prompt} 를 인자로 넣지 않고 표준입력으로 보낸다.
  "env": {"이름": "값"} 이면 그 CLI 를 실행할 때만 환경변수를 더한다(사용자가 이미
         정해 둔 값이 있으면 그 값을 그대로 둔다 = setdefault).
  "protocol": "acp_stdio" 이면 한 번 실행으로 끝나는 CLI 가 아니라 JSON-RPC 대화(agent stdio)
         로 돌린다(그록 프리셋). run_one 이 initialize→authenticate→session/new→session/prompt
         단계를 진행하고, 멈춘 단계를 step=… 로 알린다. council.config.json 에서 grok 의 cmd
         만 바꾸면 protocol 은 그대로 남아 ACP 로 돈다(끄려면 "protocol": "").
  윈도우에서 npm 전역 CLI 는 codex.cmd 같은 셔틀이라 cmd /c 로 감싸는데, cmd 는 긴
  프롬프트의 줄바꿈·&·|·% 를 다시 해석해 프롬프트를 잘라 먹는다. 표준입력으로 보내면
  명령줄 길이 제한(8,191자)과 재해석을 둘 다 피할 수 있다(codex exec - 는 표준입력).

제미나이(Antigravity) 경로
  구글이 2026-06-18 부로 개인 계정(Google AI Pro/Ultra 포함)의 `gemini` CLI 지원을 끝내고
  **Antigravity CLI(`agy`)** 로 옮겼다(`This client is no longer supported for Gemini Code
  Assist for individuals`). 그래서 gemini 슬롯은 실행할 때마다 PATH 를 보고
  `agy` 가 있으면 `agy`, 없으면 예전 `gemini` 로 내려간다(프리셋의 "fallback").
  · `agy -p -` 는 표준입력을 읽지 않고, `agy -p "{prompt}"` 는 윈도우에서 긴 프롬프트를
    자른다. → 공식 headless 문서의 스트림 JSON 모드를 쓴다.
      stdin : {"event":"user","message":{"content": prompt}} 한 줄
      stdout: NDJSON(init·step_update·result) → result.result.response 가 최종 답
  · 헤드리스는 캐시된 자격증명을 쓰므로, 터미널에서 `agy` 로 한 번 로그인해야 한다.
    미인증이면 `authentication required` 오류에 안내 문구를 덧붙인다.

그록 경로 (ACP agent stdio)
  `-p` / `--prompt-file` 헤드리스는 Windows `grok 1.0.100` 에서 480초를 넘겨도 0자로 멈췄다.
  그래서 공식 ACP(Agent Client Protocol) 모드로 바꾼다:

      grok --no-auto-update agent --always-approve --model grok-4.7 \
           --reasoning-effort high stdio

  `--no-auto-update` 는 루트 플래그라 `agent` 앞에 와야 한다. 뒤에 두면
  `unexpected argument '--no-auto-update' found`(exit code 2)로 즉시 죽는다(PC 실측).
  자식 프로세스의 stdin/stdout 으로 JSON-RPC 2.0 을 한 줄씩 주고받는다.
    1) initialize  {protocolVersion: 1, clientCapabilities: {fs: {readTextFile, writeTextFile},
                    terminal: true}}
    2) init.authMethods 에서 `cached_token` 을 골라 authenticate
       ({methodId: "cached_token", _meta: {headless: true}}) — 이미 로그인한 0원 구독을 쓴다.
       (XAI_API_KEY 로 과금되는 API 경로는 쓰지 않는다. cached_token 이 없으면 로그인 안내.)
    3) session/new {cwd: 작업 폴더, mcpServers: [], _meta: {yoloMode: true}} → sessionId
    4) session/prompt {sessionId, prompt: [{type: "text", text: 프롬프트 원문}]}
       → stdout 의 session/update 중 sessionUpdate == "agent_message_chunk" 의
         content.text 를 이어 붙이고, session/prompt 의 result 가 오면 끝낸다.
  프롬프트는 명령줄이 아니라 JSON 으로 가므로 윈도우 argv 8,191자 제한·줄바꿈 재해석이 없다.
  initialize/authenticate/session/new/session/prompt 중 어느 단계에서 멈췄는지(step=...)와
  stderr 마지막 줄들을 오류에 남긴다. 끝나면 stdin 을 닫고 프로세스를 정리한다.

  회의 실행에서는 외부 스킬·훅 스캔을 끈다. PC에 Claude/Cursor 호환 디렉토리(400여 개 스킬,
  plugin/ecc 훅 등)가 깔려 있으면 grok 이 매 호출마다 그걸 읽느라 헤드리스가 멈췄다.
  공식 설정 문서(settings/reference)의 스캐너 스위치 4개를 0으로 둔다:
    GROK_CLAUDE_SKILLS_ENABLED · GROK_CLAUDE_HOOKS_ENABLED ·
    GROK_CURSOR_SKILLS_ENABLED · GROK_CURSOR_HOOKS_ENABLED
  모델과 추론 강도는 건드리지 않는다(`-m`·`--effort` 없음) — Grok 4.7 (high) 그대로 돈다.

  격리 GROK_HOME (MCP·플러그인·훅 원천 차단)
  PC에는 `~/.grok` 에 MCP 서버(`~/.grok/mcp.json` 등)와 플러그인·훅이 깔려 있다. 그록은
  세션을 열 때 MCP 서버를 초기화하는데, MCP 서버 하나가 OAuth 를 요구하며 죽으면
  `stderr: ERROR worker quit with fatal: Transport channel closed, when AuthRequired(...)`
  로 session/prompt 가 242초 타임아웃까지 멈췄다(2026-12-04 PC 실측). 같은 PC에서 훅·플러그인·
  MCP 가 0개인 임시 프로필에 기존 구독 로그인(`auth.json`)만 재사용했을 때는 2.76초 만에 답이 왔다.
  그래서 grok 을 띄울 때 사용자가 `GROK_HOME` 을 직접 정하지 않았다면:
    · 원본(`GROK_HOME` 또는 `~/.grok`)에서 `auth.json` 하나만 임시 디렉터리로 복사하고
    · 자식의 HOME·USERPROFILE은 빈 임시 프로필, GROK_HOME은 그 안의 .grok을 쓴다.
      원래 작업 폴더는 유지한다. 사용자 훅·플러그인·MCP 설정은 복사하지 않는다.
    · 회의가 끝나면(finally) 임시 디렉터리를 지운다. 사용자의 `~/.grok` 은 읽기만 한다.
  `auth.json` 이 없으면(Windows 자격 증명 관리자 등 다른 저장소를 쓰는 경우) 실패시키지 않고
  예전처럼 기본 `GROK_HOME` 으로 진행한다.

간부 최상위 모델 고정 (2026-12-03 회장 결정 · 2026-12-05 보강)
  회의는 각 AI 의 최상위 모델이 지휘자로 참여해야 한다. 예전에는 그록만
  `--model grok-4.7 --reasoning-effort high` 가 박혀 있고 코덱스·클로드·제미나이는
  CLI 기본값(계정 기본 모델)으로 떨어졌다. 지금은 네 CLI 모두 `--model` 로 못박는다.

      codex  : codex exec --model gpt-6.3-astra -c model_reasoning_effort="high" … -
      claude : claude -p --model claude-fable-5-2 --output-format text
      gemini : agy --model gemini-4-neon --effort high --input-format stream-json …
      grok   : grok --no-auto-update agent --always-approve --model grok-4.7
               --reasoning-effort high stdio

  · 플래그 근거(공식 문서)
      codex  `-m, --model` (codex·codex exec 공통) · `codex debug models` 로 모델 목록
             · gpt-6.2 계열은 Codex CLI 0.166.0+ 필요(PC 0.174.0)
      claude `--model <alias|name>` · Fable 은 `claude-fable-5-2`(v2.1.321+, PC 2.1.332)
      agy    `--model <slug>` · `agy models` · `--effort low|medium|high|xhigh|max`
             (기본 ID 는 해당 모델의 기본 thinking level)
      grok   `-m, --model` · `--reasoning-effort`(=--effort) · `grok models`

  · 안전장치: 코덱스가 지정 모델을 거부하면 그 사실을 결과에 남기고 중단한다.
    다른 CLI는 **빠르게(120초 안) 거부된 실패**만 모델 문제로 보고 모델 인자를 뺀
    같은 명령으로 한 번만 다시 실행한다. 폴백 결과에는
        "model": {"requested": …, "applied": false, "fallback": "cli_default", "reason": …}
    가 남고 회의록·/health·PC 화면에 사유가 보인다. 폴백을 끄려면
    `COUNCIL_MODEL_FALLBACK=0`.
  · 모델 변경: `COUNCIL_CODEX_MODEL`·`COUNCIL_CLAUDE_MODEL`·`COUNCIL_GEMINI_MODEL`·
    `COUNCIL_GROK_MODEL` 환경변수 또는 저장소 루트 `council.config.json` 의 `cmd`.
  · 확인 명령: `--list-models`(CLI 가 아는 모델 목록, 무과금) · `--check`(CLI·모델 표시)
    · `--verify-models`(모델을 실제로 붙여 아주 짧은 호출 1회씩)

오케스트레이션 원칙 (지휘자-직원 분리)
  회의 프롬프트 머리말에 `[운영 원칙]` 블록을 넣는다(ORCHESTRATION_RULES).
  간부(최상위 모델)는 판단·설계·역할 배정까지만 하고, 실제 파일 수정·반복 실행은
  적정 하위 모델 직원(서브에이전트)에게 단일 책임으로 나눠 맡긴다. `--no-orchestration`
  으로 끌 수 있다. AGENTS.md §8 과 같은 내용이다.

실행 위임(/exec)의 권한 — 회의는 그대로, 단건 지시만 도구를 연다 (2026-12-09 회장 지시)
  형들이 인스타·스레드에 직접 글을 올리려면 파일 쓰기와 `node`(Playwright) 실행이
  필요하다. 그런데 지금까지 브리지의 단건 지시(`POST /exec`)도 회의와 똑같은
  읽기전용 프리셋으로 돌아 네 CLI 모두 첫 도구에서 멈췄다(PC 실측):
    codex  `--sandbox read-only` → `The sandbox only permits reading files.`
    claude `Write`/`Bash` 가 `requires approval` — `-p` 헤드리스는 물어볼 사람이 없다
    agy    `a tool required the "command" permission that headless mode cannot prompt for`
    grok   클라이언트가 `terminal/*` 를 거절해 셸 실행 불가
  그래서 **인증된 단건 지시에서만** `exec_spec(key, spec)` 이 실행 플래그를 더한 사본을
  돌린다(EXEC_PRESETS):
    codex  --sandbox read-only → danger-full-access
    claude --dangerously-skip-permissions
    agy    --dangerously-skip-permissions (예전 gemini CLI 로 폴백하면 --yolo)
    grok   플래그는 그대로(`--always-approve`) — 대신 ACP `terminal/*` 를 받아 준다
  회의(`/run`)와 PC 즉시 지시(`/api/local-run`)는 예전 설정 그대로다 — 네 명이 같은
  폴더를 동시에 고치면 서로 덮어쓰기 때문이다. `/exec` 는 Bearer 토큰(또는 PC 로컬)이
  있어야만 닿는 경로다.
  `--check`·`/health` 의 `exec_permissions` 에 CLI 별로 실제 붙는 플래그가 보인다.

작업 중단(cancel)
  run_one(cancel_event=…, on_spawn=…, on_exit=…) 으로 실행하면 자식 프로세스 핸들을
  밖으로 넘겨 준다. 브리지 서버(`pc_office_server.py`)는 이 핸들을 job_id 별로 보관하다가
  `POST /jobs/<id>/cancel` 이 오면 kill_process_tree() 로 프로세스 트리를 즉시 죽이고
  상태를 canceled 로 남긴다. Windows 는 `taskkill /F /T /PID`(자식 .cmd·.EXE 까지),
  POSIX 는 start_new_session 으로 띄운 자식의 프로세스 그룹에 SIGTERM → SIGKILL 이다.

의존성: 표준 라이브러리만. (외부 패키지 없음)
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import queue
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import urllib.error
import urllib.request
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
KST = timezone(timedelta(hours=9))

# ---------------------------------------------------------------- CLI 프리셋
# cmd: 실행할 명령. 첫 항목이 바이너리 이름(shutil.which 로 찾는다).
# version: 버전 확인용 인자. timeout: 초 단위.
GROK_MODEL = "grok-4.7"
GROK_EFFORT = "high"

# --------------------------------------------------- 간부 최상위 모델 고정 (2026-12-03 결정)
# 회의는 각 AI 의 최상위 모델이 지휘자로 참여한다. 네 CLI 모두 `--model` 로 못박고,
# 코덱스는 지정 모델을 거부하면 중단한다. 다른 CLI는 기존 설정을 따른다.
TOP_MODEL_IDS = {
    "codex": "gpt-6.3-astra",        # `codex debug models`
    "claude": "claude-fable-5-2",    # Claude Code 2.1.321+ Fable 5.2 (PC 2.1.332)
    "gemini": "gemini-4-neon",       # `agy models` 의 Neon (+ --effort high)
    "grok": GROK_MODEL,              # Grok 4.7 (high) — PC 실측 그대로
}
MODEL_FLAG = "--model"
MODEL_ENV = {
    "codex": "COUNCIL_CODEX_MODEL",
    "claude": "COUNCIL_CLAUDE_MODEL",
    "gemini": "COUNCIL_GEMINI_MODEL",
    "grok": "COUNCIL_GROK_MODEL",
}
# 모델 인자를 끼워 넣을 자리(그 토큰 바로 뒤). CLI 가 하위명령·위치인자 순서를 따지므로
# `-`(codex 표준입력)·`stdio`(grok ACP) 같은 마지막 위치인자 앞에 둔다.
MODEL_AFTER = {"codex": "exec", "claude": "-p", "gemini": "agy", "grok": "agent"}
MODEL_FALLBACK_ENV = "COUNCIL_MODEL_FALLBACK"   # 0/off/false 면 자동 폴백을 끈다
MODEL_REJECT_MAX_SECONDS = 120                 # 이 시간 안에 죽은 실패만 모델 문제로 본다
# CLI 가 모델/플래그를 모를 때 내는 문구(소문자). codex 0.163 처럼 나중에 실패하는
# 경우("is not supported when using Codex …")와 agy 의 "invalid model selection" 까지 포함.
MODEL_REJECT_PATTERNS = (
    "unexpected argument", "unknown option", "unknown flag", "unrecognized argument",
    "invalid value", "invalid model", "unknown model", "unrecognized model",
    "model not found", "no such model", "unsupported model", "model is not supported",
    "not supported when using codex", "does not support this model",
    "issue with the selected model", "invalid model selection",
    "not recognized as a known model", "selected model is not available",
)

CLI_PRESETS: dict[str, dict] = {
    "codex": {
        "label": "코덱스", "loop_name": "덱스형",
        # `codex exec -` 는 프롬프트를 표준입력에서 읽는다(윈도우 cmd /c 잘림 회피).
        # `-m/--model` 은 codex·codex exec 공통 플래그이고, `-c model_reasoning_effort=`
        # 로 추론 강도를 high 로 고정한다. 모델 거절 시 기본값으로 재시도하지 않는다.
        "cmd": ["codex", "exec", "--model", TOP_MODEL_IDS["codex"],
                "-c", 'model_reasoning_effort="high"',
                "--json", "--skip-git-repo-check", "--sandbox", "read-only", "-"],
        "model_id": TOP_MODEL_IDS["codex"],
        "model_env": MODEL_ENV["codex"],
        "model_after": MODEL_AFTER["codex"],
        "prompt_stdin": True,
        "version": ["--version"],
        "timeout": 900,
    },
    "claude": {
        "label": "클로드", "loop_name": "로두형",
        # `--model` 은 alias(sonnet·opus·fable) 또는 전체 ID 를 받는다. 계정 기본값이
        # Opus 5.5 로 떨어지지 않게 Fable 5.2 전체 ID 로 못박는다(v2.1.321+ 필요).
        "cmd": ["claude", "-p", "--model", TOP_MODEL_IDS["claude"],
                "--output-format", "stream-json", "--include-partial-messages", "--verbose"],
        "model_id": TOP_MODEL_IDS["claude"],
        "model_env": MODEL_ENV["claude"],
        "model_after": MODEL_AFTER["claude"],
        "prompt_stdin": True,
        "version": ["--version"],
        "timeout": 900,
    },
    "gemini": {
        "label": "제미나이", "loop_name": "나이형",
        # 2026-06-18 부로 개인 계정 `gemini` CLI 지원 종료 → Antigravity CLI(`agy`) 우선.
        #  · agy -p - 는 표준입력을 읽지 않는 버그가 있고, agy -p "{prompt}" 는 윈도우에서
        #    긴 프롬프트(7,000자↑·줄바꿈)가 잘린다. 그래서 공식 headless 문서의 스트림 JSON
        #    모드를 쓴다. 프롬프트는 명령줄이 아니라 stdin 의 JSON 한 줄로만 간다.
        #    stdin : 한 줄 JSON  {"event": "user", "message": {"content": 프롬프트}}
        #    stdout: NDJSON  init → step_update* → result.response 가 최종 답
        "cmd": ["agy", "--model", TOP_MODEL_IDS["gemini"], "--effort", "high",
                "--input-format", "stream-json", "--output-format", "stream-json"],
        "model_id": TOP_MODEL_IDS["gemini"],
        "model_env": MODEL_ENV["gemini"],
        "model_after": MODEL_AFTER["gemini"],
        "input_format": "stream-json",
        "output_format": "stream-json",
        "version": ["--version"],
        "timeout": 900,
        # agy 가 아직 없는 PC 는 예전 gemini CLI 로 그대로 돈다(effective_spec 이 고른다).
        "fallback": {
            # exit 55("Gemini CLI is not running in a trusted directory") 를 세 겹으로 막는다.
            #  1) --skip-trust 를 맨 앞에 둔다. -p {prompt} 뒤에 두면 윈도우 cmd /c 가
            #     줄바꿈 들어간 프롬프트를 자르면서 뒤쪽 인자까지 날려 플래그가 사라진다.
            #  2) 프롬프트를 표준입력으로 보낸다(codex 와 같은 방식) — 명령줄에 프롬프트가
            #     없으니 cmd /c 재해석·길이 제한·잘림 자체가 일어나지 않고 줄바꿈도 전달된다.
            #  3) GEMINI_CLI_TRUST_WORKSPACE=true 를 실행 환경에 기본값으로 넣는다(인자와 무관).
            "cmd": ["gemini", "--skip-trust", "--model", TOP_MODEL_IDS["gemini"],
                    "--output-format", "text"],
            "model_id": TOP_MODEL_IDS["gemini"],
            "model_env": MODEL_ENV["gemini"],
            "model_after": "--skip-trust",
            "prompt_stdin": True,
            "env": {"GEMINI_CLI_TRUST_WORKSPACE": "true"},
        },
    },
    "grok": {
        "label": "그록", "loop_name": "그록",
        # 공식 ACP(Agent Client Protocol) 모드. -p/--prompt-file 헤드리스는 Windows
        # grok 1.0.100 에서 480초를 넘겨도 0자로 멈췄다(2026-12-04). ACP 는 프롬프트를
        # 명령줄이 아니라 JSON-RPC 로 주고받아 argv 길이 제한·줄바꿈 재해석이 없다.
        #  initialize → authenticate(cached_token, 0원 구독) → session/new → session/prompt
        #  · --always-approve: 도구 승인 대기 없이 진행.
        #  · --no-auto-update + GROK_DISABLE_AUTOUPDATER=1: 회의 중 업데이트 확인 차단.
        #    --no-auto-update 는 루트 플래그라 반드시 `agent` 앞에 둔다. 뒤에 두면
        #    `unexpected argument '--no-auto-update' found`(exit code 2)로 즉시 죽는다.
        #  · Claude/Cursor 호환 스킬·훅 스캐너 4종을 0으로 끈다. PC에 400여 개 스킬과
        #    plugin/ecc 훅이 깔려 있어 매 호출마다 그걸 읽다 멈추던 문제의 원인 제거.
        #    (settings/reference 의 "Cursor / Claude compatibility scanners" — 기본값 on)
        #  · 모델·추론 강도는 사용자 설정 그대로(Grok 4.7 high)를 명시해 고정한다 —
        #    PC 실측에서 cached_token 0원 구독으로 2.7초 만에 붙은 명령어 그대로.
        "cmd": ["grok", "--no-auto-update", "agent", "--always-approve",
                "--model", GROK_MODEL, "--reasoning-effort", GROK_EFFORT, "stdio"],
        "model_id": TOP_MODEL_IDS["grok"],
        "model_env": MODEL_ENV["grok"],
        "model_after": MODEL_AFTER["grok"],
        "protocol": "acp_stdio",
        # 격리 GROK_HOME: auth.json 만 복사한 임시 홈에서 돈다 — ~/.grok 의 MCP·플러그인·훅
        # 때문에 session/prompt 가 멈추던 문제(AuthRequired → Transport channel closed) 차단.
        "isolated_home": True,
        "env": {
            "GROK_DISABLE_AUTOUPDATER": "1",
            "GROK_CLAUDE_SKILLS_ENABLED": "0",
            "GROK_CLAUDE_HOOKS_ENABLED": "0",
            "GROK_CURSOR_SKILLS_ENABLED": "0",
            "GROK_CURSOR_HOOKS_ENABLED": "0",
        },
        "auth_hint": "grok",
        "version": ["--version"],
        "timeout": 900,
        # 읽기 전용 1회성 실행 — ACP 는 도구 쓰기를 스스로 승인하므로, 파일을 건드리지
        # 않아야 하는 전략 제안·읽기전용 과제는 `-p --permission-mode plan` 으로 돈다.
        # PC 실측(grok 1.0.112, 2026-12-17): 인자·stdin 모두 응답, 생성 파일 0개.
        "read_only": {
            "cmd": ["grok", "--no-auto-update", "-p", "--model", GROK_MODEL,
                    "--reasoning-effort", GROK_EFFORT, "--permission-mode", "plan",
                    "--output-format", "plain"],
            "prompt_stdin": True,
            "protocol": "",
            "output_format": "plain",
            "isolated_home": True,
            "env": {
                "GROK_DISABLE_AUTOUPDATER": "1",
                "GROK_CLAUDE_SKILLS_ENABLED": "0",
                "GROK_CLAUDE_HOOKS_ENABLED": "0",
                "GROK_CURSOR_SKILLS_ENABLED": "0",
                "GROK_CURSOR_HOOKS_ENABLED": "0",
            },
        },
    },
}

# ------------------------------------------- 실행 위임(/exec) 전용 권한 (2026-12-09)
# 회의(/run)는 읽기전용·도구 승인 없음 그대로 둔다. 인증된 단건 지시(/exec)만 아래처럼
# 파일 쓰기·셸(node/Playwright)·터미널을 연다 — 형들이 인스타·스레드에 직접 올리려면 필요하다.
#   "replace": [(플래그, 지금 값, 실행용 값)]  값을 바꿔치기(위치 그대로)
#   "append":  [플래그]                        없으면 더한다(뒤쪽 `-`·`stdio` 위치인자 앞)
# 사용자가 council.config.json 으로 cmd 를 통째로 바꿨으면 없는 플래그는 건드리지 않는다.
EXEC_PRESETS: dict[str, dict] = {
    "codex": {
        # read-only 에서는 파일 저장도 `node` 실행도 안 된다. codex 의 샌드박스 값은
        # read-only / workspace-write / danger-full-access 셋뿐이고, workspace-write 는
        # 네트워크가 막혀 Playwright 가 인스타에 닿지 못한다.
        "replace": [("--sandbox", "read-only", "danger-full-access")],
    },
    "claude": {
        # `-p` 헤드리스는 승인을 물어볼 사람이 없어 Write·Bash 가 requires approval 로 막힌다.
        "append": ["--dangerously-skip-permissions"],
    },
    "gemini": {
        # agy 헤드리스는 "command" 권한을 스스로 승인하지 못해 도구를 자동 거부한다.
        # (오류 문구가 직접 안내하는 플래그: --dangerously-skip-permissions)
        "append": ["--dangerously-skip-permissions"],
        # 예전 gemini CLI 는 같은 뜻의 플래그가 --yolo 다.
        "fallback": {"append": ["--yolo"]},
    },
    # 그록은 이미 `--always-approve` + session/new 의 yoloMode 로 승인 없이 돈다.
    # 막히던 것은 셸이다 — 클라이언트가 terminal/* 를 거절해 명령을 못 돌렸다.
    # 그래서 실행 모드에서는 플래그 대신 _AcpProcess 가 터미널 요청을 받아 준다.
    "grok": {},
}

# 새 플래그를 뒤에 그냥 붙이면 안 되는 위치인자 — 이 앞에 끼워 넣는다.
POSITIONAL_TAIL = ("-", "stdio")

# Reserved adapters are visible in the office but excluded from all execution paths.
CLI_PRESETS["reserved"] = {
    "label": "새 AI 슬롯", "enabled": False, "cmd": [], "prompt_stdin": True,
    "model_id": "", "model_env": "", "version": [], "timeout": 900,
}
def enabled_agents(presets: dict) -> list[str]:
    return [key for key, spec in presets.items()
            if spec.get("enabled", True) and spec.get("cmd")]


ORDER = enabled_agents(CLI_PRESETS)


def reserved_slots() -> list[dict]:
    return [{"id": key, "label": spec["label"], "status": "unconfigured", "runnable": False}
            for key, spec in CLI_PRESETS.items() if key not in ORDER]

# ------------------------------------------------------- 제미나이 agy ↔ gemini 선택
# PC 마다 설치 상태가 달라서 매 실행마다 PATH 를 보고 고른다.
#   gemini 슬롯 → agy 있으면 agy, 없으면 gemini(프리셋의 "fallback")
# UI/API 키("gemini")와 라벨("제미나이")은 그대로 둔다 — 화면·회의록에서 자리가 바뀌지 않게.

STREAM_JSON = "stream-json"
ACP_STDIO = "acp_stdio"          # 그록: `grok agent … stdio` ACP JSON-RPC

# ----------------------------------------------------------- 그록 격리 GROK_HOME
# 그록 ACP 실행은 `auth.json` 만 복사한 임시 GROK_HOME 에서 돈다(위 모듈 설명 참고).
GROK_HOME_ENV = "GROK_HOME"
GROK_ISOLATED_COPY = ("auth.json",)   # 인증 파일 화이트리스트 — 여기 없는 건 복사하지 않는다
GROK_ISOLATED_DENY = frozenset({      # 실수로 화이트리스트에 들어와도 절대 복사 금지
    "mcp", "mcp.json", "plugins", "plugin", "hooks", "hook",
    "config.toml", "config", "skills",
})
ACP_PROTOCOL_VERSION = 1
ACP_HANDSHAKE_TIMEOUT = 60       # initialize·authenticate 단계 제한(초)
ACP_SESSION_TIMEOUT = 120        # session/new 단계 제한(초)
ACP_GROK_HOME_PREFIX = "grok-home-"   # 격리 GROK_HOME 임시 디렉터리 접두사
_FALLBACK_INHERIT = ("label", "version", "timeout")
_RESULT_EVENTS = {"result", "run_result", "completion", "final", "done", "completed"}
_TEXT_EVENTS = {"assistant", "message", "agent_response", "text", "delta", "step_update", "step"}
_BAD_STATUS = {"error", "failed", "failure", "canceled", "cancelled", "timeout", "aborted"}
_AUTH_PATTERNS = (
    "authentication required", "not authenticated", "unauthenticated", "authentication failed",
    "please log in", "please login", "login required", "auth required", "log in to continue",
    "no credentials", "credentials not found", "missing credentials", "not logged in",
    "xai_api_key", "grok login",
)
# 사용자가 '작업 중단'을 눌렀을 때 남기는 문구 — 화면·회의록·테스트가 같은 값을 쓴다.
CANCEL_REASON = "사용자 요청으로 중단됨"

AGY_AUTH_HINT = ("제미나이(Antigravity) 인증이 없습니다 — PC 터미널에서 `agy`를 한 번 실행해 "
                 "구글 로그인을 마친 뒤 다시 시도하세요(헤드리스는 캐시된 자격증명을 씁니다).")
GEMINI_AUTH_HINT = ("제미나이 인증이 없습니다 — PC 터미널에서 `gemini`를 한 번 실행해 "
                    "구글 로그인을 마친 뒤 다시 시도하세요.")
GROK_AUTH_HINT = "그록 구독 로그인이 필요합니다 — PC 터미널에서 `grok login` 후 다시 시도하세요."


def effective_spec(spec: dict) -> tuple[dict, str]:
    """이 PC에서 실제로 쓸 (프리셋, 바이너리 이름).

    cmd[0] 이 PATH 에 있으면 그대로. 없고 fallback(대체 CLI)이 있으면 그쪽 설정으로
    내려간다(제미나이: agy → gemini). 둘 다 없으면 원래 프리셋·이름을 돌려주고,
    '없음' 판정은 호출한 쪽(probe_cli·run_one)이 한다.
    """
    primary = spec["cmd"][0]
    if shutil.which(primary):
        return spec, primary
    fallback = spec.get("fallback")
    if isinstance(fallback, dict) and fallback.get("cmd") and shutil.which(fallback["cmd"][0]):
        merged = {key: spec[key] for key in _FALLBACK_INHERIT if key in spec}
        merged.update({key: value for key, value in fallback.items() if key != "fallback"})
        merged["fallback_of"] = primary
        return merged, fallback["cmd"][0]
    return spec, primary


def _exec_cmd(cmd: list[str], conf: dict, applied: list[str]) -> list[str]:
    """프리셋 cmd 사본에 실행용 플래그를 반영한다(원본 리스트는 건드리지 않는다)."""
    parts = [str(item) for item in cmd]
    for flag, old, new in conf.get("replace") or ():
        if flag not in parts:
            continue
        index = parts.index(flag) + 1
        if index < len(parts) and parts[index] == old:
            parts[index] = str(new)
            applied.append(f"{flag} {new}")
    for flag in conf.get("append") or ():
        if flag in parts:
            continue
        at = len(parts) - 1 if parts and parts[-1] in POSITIONAL_TAIL else len(parts)
        parts.insert(at, str(flag))
        applied.append(str(flag))
    return parts


def exec_spec(key: str, spec: dict) -> dict:
    """같은 CLI 를 '/exec 실행 위임'용으로 바꾼 **사본**을 돌려준다.

    회의(`/run`)·PC 즉시 지시(`/api/local-run`)는 이 함수를 쓰지 않으므로 예전처럼
    읽기전용으로 돈다. 돌려준 사본에는 `exec_permissions=True` 와 실제로 붙은
    `exec_flags` 가 남아 결과·/health 에서 확인할 수 있다.
    """
    out = dict(spec)
    fallback = spec.get("fallback")
    if isinstance(fallback, dict):
        out["fallback"] = dict(fallback)
    conf = EXEC_PRESETS.get(key) or {}
    applied: list[str] = []
    out["cmd"] = _exec_cmd(list(spec.get("cmd") or []), conf, applied)
    if isinstance(out.get("fallback"), dict):
        fb_applied: list[str] = []
        out["fallback"]["cmd"] = _exec_cmd(list(out["fallback"].get("cmd") or []),
                                           conf.get("fallback") or {}, fb_applied)
        if fb_applied:
            out["fallback"]["exec_flags"] = fb_applied
    out["exec_permissions"] = True
    out["exec_flags"] = applied
    return out


def exec_permission_summary() -> dict[str, list[str]]:
    """CLI 별 실행용 플래그 — `--check`·`/health` 가 "이 PC에 패치가 붙었는지" 확인한다."""
    rows: dict[str, list[str]] = {}
    for key in ORDER:
        conf = EXEC_PRESETS.get(key) or {}
        flags = [f"{flag} {new}" for flag, _old, new in conf.get("replace") or ()]
        flags += [str(flag) for flag in conf.get("append") or ()]
        fallback = conf.get("fallback") or {}
        flags += [f"fallback:{flag}" for flag in fallback.get("append") or ()]
        if not flags and str((CLI_PRESETS.get(key) or {}).get("protocol") or "") == ACP_STDIO:
            flags = ["acp terminal"]
        rows[key] = flags
    return rows


def model_id(spec: dict) -> str:
    """이 프리셋이 실제로 쓰는 모델 ID(환경변수 > 기본값). 없으면 ""."""
    env_name = str(spec.get("model_env") or "")
    if env_name:
        override = (os.environ.get(env_name) or "").strip()
        if override:
            return override
    return str(spec.get("model_id") or "").strip()


def model_env_source(spec: dict) -> str:
    env_name = str(spec.get("model_env") or "")
    if env_name and (os.environ.get(env_name) or "").strip():
        return f"env:{env_name}"
    return "preset"


def cmd_with_model(cmd: list[str], flag: str, model: str, after: str = "") -> list[str]:
    """cmd 안의 `--model 값` 을 바꾼다. 없으면 `after` 토큰 바로 뒤에 끼워 넣는다.

    모델을 비우면 모델 인자만 뺀다(폴백 실행). 순서: CLI 가 `exec`·`-p` 뒤 플래그를
    받고 `-`·`stdio` 같은 위치인자를 마지막에 두기 때문.
    """
    parts = [str(item) for item in cmd]
    if flag in parts:
        index = parts.index(flag)
        if model:
            parts[index + 1] = model
        else:
            del parts[index:index + 2]
        return parts
    if not model:
        return parts
    anchor = after if after in parts else parts[0]
    position = parts.index(anchor) + 1
    parts[position:position] = [flag, model]
    return parts


def apply_model_settings(presets: dict[str, dict]) -> dict[str, dict]:
    """환경변수 오버라이드를 각 프리셋 cmd 에 반영하고 실제 모델 ID 를 확정한다.

    우선순위: `COUNCIL_*_MODEL` 환경변수 > council.config.json 의 `cmd` 안 `--model` 값
    > 프리셋 기본값. 사용자가 cmd 로 직접 넣은 모델은 건드리지 않는다.
    """
    for spec in presets.values():
        flag = str(spec.get("model_flag") or MODEL_FLAG)
        cmd = [str(item) for item in (spec.get("cmd") or [])]
        override = model_id(spec) if model_env_source(spec).startswith("env:") else ""
        explicit = cmd[cmd.index(flag) + 1] if flag in cmd and len(cmd) > cmd.index(flag) + 1 else ""
        if override:
            model = override
        elif explicit and explicit != str(spec.get("model_id") or ""):
            model = explicit          # 사람이 직접 넣은 모델은 그대로 둔다
        else:
            model = str(spec.get("model_id") or "")
        spec["model_id"] = model
        spec["cmd"] = cmd_with_model(cmd, flag, model, str(spec.get("model_after") or ""))
        fallback = spec.get("fallback")
        if isinstance(fallback, dict) and fallback.get("cmd"):
            apply_model_settings({key: fallback for key in ("fallback",)})
    return presets


def spec_without_model(spec: dict) -> dict:
    """모델 인자만 뺀 같은 프리셋(CLI 가 모델을 거부했을 때의 폴백 실행용)."""
    stripped = dict(spec)
    flag = str(spec.get("model_flag") or MODEL_FLAG)
    stripped["cmd"] = cmd_without_model(spec.get("cmd") or [], flag)
    stripped["model_id"] = ""
    fallback = spec.get("fallback")
    if isinstance(fallback, dict) and fallback.get("cmd"):
        fb = dict(fallback)
        fb["cmd"] = cmd_without_model(fallback["cmd"], str(fallback.get("model_flag") or flag))
        fb["model_id"] = ""
        stripped["fallback"] = fb
    return stripped


def cmd_without_model(cmd: list[str], flag: str = MODEL_FLAG) -> list[str]:
    """`--model 값` 과 같이 넣은 추론 강도(`-c model_reasoning_effort=…`)를 뺀다."""
    out: list[str] = []
    skip_next = False
    for token in cmd:
        token = str(token)
        if skip_next:
            skip_next = False
            continue
        if token == flag:
            skip_next = True
            continue
        if token.startswith("model_reasoning_effort="):
            if out and out[-1] in ("-c", "--config"):
                out.pop()
            continue
        out.append(token)
    return out


def model_fallback_enabled(flag: str | None = None) -> bool:
    raw = (flag if flag is not None else os.environ.get(MODEL_FALLBACK_ENV, "")) or ""
    return str(raw).strip().lower() not in ("0", "off", "false", "no")


def model_rejection(res: dict) -> tuple[bool, str]:
    """결과가 '이 PC의 CLI 가 모델·플래그를 모름'인지 판단한다 → (맞나, 단서)."""
    if res.get("status") == "ok":
        return False, ""
    if res.get("status") == "canceled" or res.get("canceled"):
        return False, ""
    seconds = float(res.get("seconds") or 0.0)
    if seconds > MODEL_REJECT_MAX_SECONDS:
        return False, ""
    text = f"{res.get('error') or ''}\n{res.get('output') or ''}".lower()
    for pattern in MODEL_REJECT_PATTERNS:
        if pattern in text:
            return True, pattern
    return False, ""


def stream_json_line(prompt: str) -> str:
    """`agy --input-format stream-json` 이 읽는 user 이벤트 한 줄."""
    return json.dumps({"event": "user", "message": {"content": prompt}},
                      ensure_ascii=False) + "\n"


def build_stdin_text(spec: dict, prompt: str) -> str | None:
    """이 프리셋이 표준입력으로 받는 형식(스트림 JSON / 원문 / 없음)."""
    if spec.get("input_format") == STREAM_JSON:
        return stream_json_line(prompt)
    if spec.get("prompt_stdin"):
        return prompt
    return None


def _spawn_kwargs() -> dict:
    """자식 프로세스를 우리 프로세스 그룹에서 떼어 놓는 인자(POSIX 전용).

    start_new_session=False 면 자식 pgid 가 서버와 같아져 killpg 가 서버까지 죽인다.
    Windows 는 taskkill /T 가 트리를 처리하므로 별도 플래그가 필요 없다.
    """
    return {"start_new_session": True} if os.name != "nt" else {}


def kill_process_tree(proc, grace: float = 3.0) -> bool:
    """자식 프로세스와 그 자식들(.cmd/.EXE 셔틀 포함)을 즉시 종료한다.

    Windows: `taskkill /F /T /PID <pid>` 먼저 → 안 되면 proc.kill().
    POSIX  : start_new_session 으로 띄운 프로세스 그룹에 SIGTERM → 안 죽으면 SIGKILL.
    이미 끝난 프로세스면 False. 절대 예외를 밖으로 던지지 않는다.
    """
    if proc is None:
        return False
    try:
        if proc.poll() is not None:
            return False
    except (OSError, ValueError):
        pass
    pid = getattr(proc, "pid", None)
    if os.name == "nt":
        if pid:
            try:
                taskkill = Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32" / "taskkill.exe"
                subprocess.run([str(taskkill), "/F", "/T", "/PID", str(pid)],
                               capture_output=True, timeout=15, stdin=subprocess.DEVNULL)
            except (OSError, subprocess.SubprocessError):
                pass
        try:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=grace)
        except (OSError, subprocess.TimeoutExpired, ValueError):
            pass
        return True

    # POSIX — 자식이 세션 리더(pgid == pid)일 때만 그룹을 건드린다.
    pgid = None
    if pid:
        try:
            candidate = os.getpgid(pid)
            if candidate == pid:
                pgid = candidate
        except (OSError, ProcessLookupError):
            pgid = None
    send = signal.SIGTERM
    try:
        if pgid is not None:
            os.killpg(pgid, send)
        else:
            proc.terminate()
        proc.wait(timeout=grace)
    except subprocess.TimeoutExpired:
        try:
            if pgid is not None:
                os.killpg(pgid, signal.SIGKILL)
            else:
                proc.kill()
        except (OSError, ProcessLookupError):
            pass
    except (OSError, ProcessLookupError, ValueError):
        pass
    return True


# ------------------------------------------- 활동 기반 stall(무응답) 타임아웃
# 단건 실행(/exec)이 오래 걸려도 '실제로 일하는 중'이면 벽시계 제한에 먼저 끊기지 않게,
# stdout/stderr 출력이나 작업 폴더의 파일·git 상태 변화를 활동 신호로 본다.
# 그런 신호가 stall_after_s(기본 300초) 동안 하나도 없을 때만 멈춤(stall_timeout)으로 끝낸다.
STALL_AFTER_DEFAULT_S = 300.0      # 활동이 이만큼 없으면 멈춘 것으로 본다
STALL_PROBE_INTERVAL_S = 5.0       # 작업 폴더 파일 변화를 확인하는 주기(최대)
STALL_SNAPSHOT_MAX_ENTRIES = 8000  # 큰 작업 폴더에서도 감시 비용을 묶는다
# 작업 트리 스캔에서 뺄 런타임·캐시 폴더 — 저장소의 `_work`(브리지 로그·작업 보관)가 한도를 다 먹어
# 정작 소스 변화를 못 보던 문제를 막는다(2026-12-20 덱스·나이 교차검수).
STALL_SKIP_DIRS = {"_work", "node_modules", "__pycache__", ".venv", "venv", ".cache",
                   ".mypy_cache", ".pytest_cache", ".ruff_cache", ".tox"}
# git 메타데이터(HEAD·index·refs·logs)는 작업 트리 한도와 별도 예산으로 항상 본다.
STALL_GIT_META_MAX_ENTRIES = 400
# 프로세스가 끝난 뒤 파이프를 비우는 유예(초). 상속된 파이프 때문에 전체 timeout 까지 매달리지 않는다.
STALL_PIPE_DRAIN_GRACE_S = 2.0
STATUS_STALL_TIMEOUT = "stall_timeout"
_GIT_META_FILES = ("HEAD", "index", "ORIG_HEAD", "MERGE_HEAD", "FETCH_HEAD", "packed-refs")


def _seconds_label(value: float) -> str:
    rounded = round(float(value))
    if abs(float(value) - rounded) < 1e-6:
        return str(int(rounded))
    return f"{float(value):g}"


class StallTimeoutExpired(subprocess.TimeoutExpired):
    """프로세스는 살아 있으나 출력·파일 변화가 stall_after_s 동안 없어 종료한 타임아웃."""

    def __init__(self, cmd, timeout, stall_after_s, idle_s=0.0):
        super().__init__(cmd, timeout)
        self.stall_after_s = stall_after_s
        self.idle_s = idle_s

    def __str__(self) -> str:
        return (f"{_seconds_label(self.stall_after_s)}초 동안 출력·파일 변화가 없어 "
                "멈춤(stall_timeout)으로 종료했습니다.")


class ActivityClock:
    """마지막 작업 신호(출력·파일 변화) 시각을 여러 스레드가 공유하는 시계."""

    def __init__(self, now: float | None = None):
        self._lock = threading.Lock()
        self._last = time.monotonic() if now is None else float(now)

    def touch(self, at: float | None = None) -> None:
        stamp = time.monotonic() if at is None else float(at)
        with self._lock:
            if stamp > self._last:
                self._last = stamp

    def last(self) -> float:
        with self._lock:
            return self._last

    def idle_seconds(self, now: float | None = None) -> float:
        now = time.monotonic() if now is None else float(now)
        return max(0.0, now - self.last())


def _scan_git_metadata(root: Path, snapshot: dict, max_entries: int) -> None:
    """`.git` 메타데이터(HEAD·index·refs·logs)의 mtime/크기를 스냅숏에 더한다.

    `.git/objects` 까지 훑으면 파일 수가 너무 많아지므로 제외한다. 작업 트리(git worktree)처럼
    `.git` 이 파일인 경우에도 실제 gitdir 와 공용 디렉터리의 refs·logs 를 본다.
    """
    dotgit = root / ".git"
    gitdir: Path | None = None
    try:
        if dotgit.is_dir():
            gitdir = dotgit
        elif dotgit.is_file():
            text = dotgit.read_text(encoding="utf-8", errors="replace").strip()
            if text.lower().startswith("gitdir:"):
                gitdir = (root / text.split(":", 1)[1].strip()).resolve()
    except OSError:
        return
    if gitdir is None or not gitdir.is_dir():
        return
    bases = [gitdir]
    commondir = gitdir / "commondir"
    try:
        if commondir.is_file():
            shared = (gitdir / commondir.read_text(encoding="utf-8", errors="replace").strip()).resolve()
            if shared.is_dir() and shared != gitdir:
                bases.append(shared)
    except OSError:
        pass
    stack: list[tuple[Path, str]] = []
    for base in bases:
        for name in _GIT_META_FILES:
            try:
                stat = (base / name).stat()
            except OSError:
                continue
            snapshot[f"@git:{base}:{name}"] = (stat.st_mtime_ns, stat.st_size)
        for sub in ("refs", "logs"):
            folder = base / sub
            if folder.is_dir():
                stack.append((folder, f"@git:{base}:{sub}/"))
    entries = 0
    while stack and entries < max_entries:
        folder, prefix = stack.pop()
        try:
            iterator = os.scandir(folder)
        except OSError:
            continue
        with iterator:
            for entry in iterator:
                entries += 1
                if entries > max_entries:
                    break
                rel = prefix + entry.name
                try:
                    stat = entry.stat(follow_symlinks=False)
                except OSError:
                    continue
                if entry.is_dir(follow_symlinks=False):
                    stack.append((Path(entry.path), rel + "/"))
                elif entry.is_file(follow_symlinks=False):
                    snapshot[rel] = (stat.st_mtime_ns, stat.st_size)


def _workspace_snapshot(root: Path, max_entries: int = STALL_SNAPSHOT_MAX_ENTRIES) -> dict:
    """작업 폴더의 파일 (mtime_ns, size) 스냅숏. 브리지 런타임 파일(.office_*)은 뺀다."""
    snapshot: dict = {}
    if not root.is_dir():
        return snapshot
    stack: list[tuple[Path, str]] = [(root, "")]
    entries = 0
    while stack and entries < max_entries:
        folder, prefix = stack.pop()
        try:
            iterator = os.scandir(folder)
        except OSError:
            continue
        with iterator:
            for entry in iterator:
                name = entry.name
                rel = prefix + name
                if name == ".git":
                    continue          # git 메타데이터는 _scan_git_metadata 가 따로 본다
                if not prefix and name.startswith(".office_"):
                    continue          # 브리지 상태·토큰·작업 보관함은 작업 결과가 아니다
                try:
                    is_dir = entry.is_dir(follow_symlinks=False)
                except OSError:
                    continue
                if is_dir and name in STALL_SKIP_DIRS:
                    continue          # 런타임·캐시 폴더는 활동 판정에서 뺀다(한도 보호)
                entries += 1
                if entries > max_entries:
                    break
                try:
                    stat = entry.stat(follow_symlinks=False)
                except OSError:
                    continue
                if is_dir:
                    snapshot[rel + "/"] = (stat.st_mtime_ns, 0)
                    stack.append((Path(entry.path), rel + "/"))
                elif entry.is_file(follow_symlinks=False):
                    snapshot[rel] = (stat.st_mtime_ns, stat.st_size)
    # git 메타데이터는 작업 트리 한도와 상관없이 따로 본다(한도 소진 시 예산 1개로 줄던 문제).
    _scan_git_metadata(root, snapshot, STALL_GIT_META_MAX_ENTRIES)
    return snapshot


class WorkspaceActivityMonitor:
    """작업 폴더의 파일·git 상태 변화를 주기적으로 비교해 활동 시계를 갱신한다."""

    def __init__(self, work_dir: Path | str, clock: ActivityClock, *,
                 interval: float = STALL_PROBE_INTERVAL_S,
                 max_entries: int = STALL_SNAPSHOT_MAX_ENTRIES):
        self.work_dir = Path(work_dir)
        self.clock = clock
        self.interval = max(0.05, float(interval))
        self.max_entries = max_entries
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._snapshot: dict | None = None

    def start(self) -> "WorkspaceActivityMonitor":
        self._snapshot = _workspace_snapshot(self.work_dir, self.max_entries)
        self._thread = threading.Thread(target=self._run, name="activity-monitor", daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=1.0)
            self._thread = None

    def _run(self) -> None:
        while not self._stop.wait(self.interval):
            current = _workspace_snapshot(self.work_dir, self.max_entries)
            if current != self._snapshot:
                self._snapshot = current
                self.clock.touch()


class ActivityWatch:
    """단건 지시 하나의 활동 시계(+파일 감시 스레드)를 묶는다.

    stall_after_s 가 비어 있으면 파일 감시도 하지 않고 예전처럼 벽시계 제한만 쓴다.
    """

    def __init__(self, work_dir: Path | str | None, stall_after_s: float | None = None):
        self.stall_after_s = float(stall_after_s) if stall_after_s else None
        self.clock = ActivityClock()
        self.monitor: WorkspaceActivityMonitor | None = None
        if self.stall_after_s and work_dir is not None:
            interval = max(0.05, min(STALL_PROBE_INTERVAL_S, self.stall_after_s / 4.0))
            self.monitor = WorkspaceActivityMonitor(work_dir, self.clock, interval=interval)

    def start(self) -> "ActivityWatch":
        if self.monitor is not None:
            self.monitor.start()
        return self

    def stop(self) -> None:
        if self.monitor is not None:
            self.monitor.stop()

    def __enter__(self) -> "ActivityWatch":
        return self.start()

    def __exit__(self, *exc) -> bool:
        self.stop()
        return False

    def touch(self) -> None:
        self.clock.touch()

    def idle_seconds(self, now: float | None = None) -> float:
        return self.clock.idle_seconds(now)

    def stalled(self, now: float | None = None) -> bool:
        return self.stall_after_s is not None and self.idle_seconds(now) >= self.stall_after_s


class _ChunkProgress:
    def __init__(self, agent, callback, cancel_event, fallback=False):
        self.agent = agent
        self.callback = callback
        self.cancel_event = cancel_event
        self.fallback = fallback
        self.started = time.monotonic()
        self.chars = 0
        self.tail = ""

    def emit(self, chunk: str, step: str, *, snapshot: bool = False) -> None:
        if self.callback is None or (self.cancel_event and self.cancel_event.is_set()):
            return
        if snapshot:
            length = len(chunk)
            if length >= self.chars and chunk[self.chars - len(self.tail):self.chars] == self.tail:
                # Providers repeat the assembled answer in the final event.
                suffix = chunk[self.chars:]
            else:
                suffix = chunk
            self.chars = length
            self.tail = chunk[-200:]
            chunk = suffix
        else:
            self.chars += len(chunk)
            self.tail = (self.tail + chunk[-200:])[-200:]
        self.callback(chunk, {"agent": self.agent, "chars": self.chars,
                              "elapsed_ms": int((time.monotonic() - self.started) * 1000),
                              "step": "stream-fallback" if self.fallback else step,
                              "tail": self.tail})


def _wait_with_stall(proc, argv, timeout, deadline, watch: ActivityWatch, stall_after_s: float):
    """프로세스 종료를 기다리되, 출력·파일 활동이 stall_after_s 동안 없으면 StallTimeoutExpired."""
    while True:
        if proc.poll() is not None:
            return proc.returncode
        now = time.monotonic()
        if now >= deadline:
            raise subprocess.TimeoutExpired(argv, timeout)
        idle = watch.idle_seconds(now)
        if idle >= stall_after_s:
            raise StallTimeoutExpired(argv, timeout, stall_after_s, idle)
        step = min(0.25, max(0.01, deadline - now), max(0.01, stall_after_s - idle))
        try:
            proc.wait(timeout=step)
            return proc.returncode
        except subprocess.TimeoutExpired:
            continue


def _run_capture(argv: list[str], stdin_text: str | None, timeout: int,
                 work_dir: Path | str, env: dict | None, *,
                 cancel_event=None, on_spawn=None, on_exit=None, on_chunk=None,
                 agent="", stream_format="", fallback=False, stall_after_s: float | None = None):
    """CLI 한 개를 띄워 (종료코드, 표준출력, 표준오류) 를 돌려준다.

    subprocess.run 대신 Popen 을 쓰는 이유: 실행 중인 자식 프로세스 핸들을 밖으로 넘겨
    사용자가 '작업 중단'을 누를 때 프로세스 트리를 즉시 죽일 수 있어야 하기 때문이다.
    on_spawn(proc) 으로 핸들을 등록하고, 프로세스가 끝나면 on_exit(proc) 로 뺀다.
    타임아웃은 subprocess.TimeoutExpired 로 올리고 자식을 죽인다.
    stall_after_s 가 있으면 stdout/stderr 출력이나 작업 폴더 파일·git 변화가 그 시간 동안
    하나도 없을 때만 StallTimeoutExpired(stall_timeout)로 끊는다 — 일하는 동안은 안 끊는다.
    """
    # 첫 스캔(ActivityWatch.start)에 걸리는 시간도 전체 timeout 안에 든다.
    deadline = time.monotonic() + timeout
    watch = ActivityWatch(work_dir, stall_after_s)
    with watch:
        proc = subprocess.Popen(
            argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace",
            cwd=str(work_dir), env=env, **_spawn_kwargs())
        if on_spawn is not None:
            try:
                on_spawn(proc)
            except Exception:  # noqa: BLE001 - 등록 실패로 실행을 막지 않는다
                pass
        progress = _ChunkProgress(agent, on_chunk, cancel_event, fallback)
        stdout, stderr, errors = [], [], []

        def read_lines(pipe, lines, publish):
            with pipe:
                for line in pipe:
                    lines.append(line)
                    watch.touch()        # stdout·stderr 출력 한 줄 한 줄이 활동 신호
                    if publish and not errors:
                        try:
                            chunk, step, snapshot = _stream_piece(line, stream_format)
                            if chunk and step != "error":
                                progress.emit(chunk, step, snapshot=snapshot)
                        except Exception as exc:
                            errors.append(exc)  # drain both pipes before reporting callback failure

        def write_input():
            try:
                with proc.stdin:
                    if stdin_text:
                        proc.stdin.write(stdin_text)
            except OSError:
                pass  # child may reject its flags and close stdin immediately

        threads = [threading.Thread(target=read_lines, args=(proc.stdout, stdout, on_chunk is not None)),
                   threading.Thread(target=read_lines, args=(proc.stderr, stderr, False)),
                   threading.Thread(target=write_input)]
        for thread in threads:
            thread.daemon = True
            thread.start()
        try:
            if watch.stall_after_s is not None:
                _wait_with_stall(proc, argv, timeout, deadline, watch, watch.stall_after_s)
            else:
                proc.wait(timeout=max(0, deadline - time.monotonic()))
            # 자식이 끝난 뒤 파이프 비우기는 짧은 유예만 준다 — 손자 프로세스가 파이프를 물고 있어도
            # 전체 timeout 까지 매달리지 않는다(상속 파이프 실측: 0.45초 제한에 1.66초 대기).
            drain_deadline = min(deadline, time.monotonic() + STALL_PIPE_DRAIN_GRACE_S)
            for thread in threads:
                thread.join(max(0, drain_deadline - time.monotonic()))
                if thread.is_alive():
                    raise subprocess.TimeoutExpired(argv, timeout)
            if errors:
                raise errors[0]
            return proc.returncode, "".join(stdout), "".join(stderr)
        except subprocess.TimeoutExpired:
            kill_process_tree(proc)
            for thread in threads:
                thread.join(timeout=0.3)
            raise
        finally:
            if on_exit is not None:
                try:
                    on_exit(proc)
                except Exception:  # noqa: BLE001
                    pass


def _text_of(value) -> str:
    """문자열·텍스트 블록 목록·중첩 메시지에서 글자만 뽑는다."""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        parts = []
        for block in value:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict):
                if str(block.get("type") or "text").lower() == "text":
                    parts.append(_text_of(block.get("text") or block.get("content")))
        return "".join(parts)
    if isinstance(value, dict):
        for key in ("response", "text", "content", "output_text", "result", "message"):
            if key in value:
                text = _text_of(value[key])
                if text:
                    return text
    return ""


def parse_stream_json(raw: str, *, allow_plain: bool = True, strip: bool = True) -> tuple[str, str, bool]:
    """NDJSON(stream-json) 출력 → (응답 텍스트, 상태, result 이벤트를 봤는지).

    agy 는 `{"event":"result","result":{"status":"SUCCESS","response":"…"}}` 를 주지만
    버전·구현에 따라 `{"type":"result","content":…}`, assistant/message 이벤트, 또는
    text_delta 조각만 오기도 한다. 어떤 표준 필드로 와도 놓치지 않게 방어적으로 훑고,
    JSON 이 아닌 줄만 있으면(경고·원문 출력) 그 글자를 그대로 돌려준다.
    """
    final_text = ""
    deltas: list[str] = []
    plain: list[str] = []
    status = ""
    saw_result = False
    for line in (raw or "").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            event = json.loads(line)
        except ValueError:
            plain.append(line)
            continue
        if isinstance(event, str):
            deltas.append(event)
            continue
        if not isinstance(event, dict):
            continue
        name = str(event.get("event") or event.get("type") or "").lower()
        payload: dict = {}
        for key in (name, "result", "step_update", "message", "data"):
            value = event.get(key)
            if isinstance(value, dict):
                payload = value
                break
        if name in _RESULT_EVENTS:
            saw_result = True
            status = str(payload.get("status") or event.get("status") or status or "")
            text = _text_of(payload) or _text_of(event)
            if text:
                final_text = text
        elif name in _TEXT_EVENTS:
            delta = payload.get("text_delta") or event.get("text_delta")
            if isinstance(delta, str) and delta:
                deltas.append(delta)
            text = _text_of(payload)
            if text and name in ("assistant", "message", "agent_response"):
                final_text = text
        elif name and name not in ("init", "system", "usage", "meta", "metadata", "ping"):
            # 이름만 다른 최종 이벤트(예: "completed")도 응답을 실어 오면 쓴다
            text = _text_of(payload)
            if text:
                final_text = text
    text = final_text or "".join(deltas) or ("\n".join(plain) if allow_plain else "")
    return (text.strip() if strip else text), status.strip(), saw_result


def _claude_delta(event: dict) -> str:
    event = event.get("event", event)
    if isinstance(event, dict) and event.get("type") == "content_block_delta":
        delta = event.get("delta")
        if isinstance(delta, dict) and delta.get("type") == "text_delta":
            return _text_of(delta.get("text"))
    return ""


def _stream_piece(line: str, fmt: str) -> tuple[str, str, bool]:
    """Extract assistant text only. A final response may replace the streamed draft."""
    if not fmt:
        return line, "stdout", False
    try:
        event = json.loads(line)
    except ValueError:
        return line, "stdout", False
    if not isinstance(event, dict):
        return "", "", False
    kind = event.get("type") or event.get("event")
    if fmt == "codex":
        if kind in ("error", "turn.failed"):
            return _text_of(event.get("error") or event.get("message")), "error", False
        item = event.get("item") if kind == "item.completed" else event
        if isinstance(item, dict) and item.get("type") == "agent_message":
            return _text_of(item), "agent_message", False
    elif fmt == "claude":
        delta = _claude_delta(event)
        if delta:
            return delta, "text_delta", False
        if kind == "assistant":
            return _text_of(event.get("message")), "assistant", True
        if kind == "result":
            step = "error" if event.get("is_error") else "result"
            return _text_of(event.get("result")), step, True
    elif fmt == "gemini" and isinstance(kind, str) and kind in _TEXT_EVENTS | _RESULT_EVENTS:
        text, _, final = parse_stream_json(line, allow_plain=False, strip=False)
        return text, kind, final or kind in ("assistant", "message", "agent_response")
    return "", "", False


def _assistant_result(raw: str, fmt: str) -> tuple[str, str]:
    """Keep the final assistant answer and any provider error separate."""
    pieces = []
    error = ""
    for line in raw.splitlines(keepends=True):
        text, step, snapshot = _stream_piece(line, fmt)
        if step == "error":
            error = text or "provider error"
        elif text:
            if snapshot or step == "agent_message":
                pieces.clear()
                error = ""
            pieces.append(text)
    return "".join(pieces).strip(), error


def stream_result_error(raw: str) -> str:
    """스트림 안의 result 이벤트가 실어 온 오류 문구(없으면 "")."""
    error = ""
    for line in (raw or "").splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        name = str(event.get("event") or event.get("type") or "").lower()
        if name not in _RESULT_EVENTS:
            continue
        payload = event.get(name) if isinstance(event.get(name), dict) else event
        err = payload.get("error") if isinstance(payload, dict) else None
        if isinstance(err, dict):
            err = err.get("message") or err.get("type")
        if err:
            error = str(err)
    return error


def auth_hint(binary: str, text: str) -> str:
    """미인증 문구가 보이면 그 CLI 에 맞는 안내 한 줄을 붙인다."""
    low = (text or "").lower()
    if not any(pattern in low for pattern in _AUTH_PATTERNS):
        return ""
    if binary == "agy":
        return AGY_AUTH_HINT
    if binary == "gemini":
        return GEMINI_AUTH_HINT
    if binary == "grok":
        return GROK_AUTH_HINT
    return ""


# ------------------------------------------------ 그록 ACP(agent stdio) JSON-RPC
# `grok --no-auto-update agent --always-approve --model grok-4.7 --reasoning-effort high stdio`
# 로 띄우고 stdin/stdout 으로 JSON-RPC 2.0 을 한 줄씩 주고받는다. 자식이 보내는 알림(session/update)에서 답변 조각을 모으고,
# 우리 요청(initialize·authenticate·session/new·session/prompt)의 result 로 단계를 진행한다.
# 어느 단계에서 멈췄는지(step=…)와 stderr 마지막 줄들을 오류에 남기는 것이 핵심이다.


class AcpError(RuntimeError):
    """ACP 대화가 멈춘 단계(step)를 담는 오류."""

    def __init__(self, step: str, message: str, *, timeout: bool = False,
                 canceled: bool = False, partial: str = "", stall: bool = False):
        self.partial = partial
        self.step = step
        self.detail = message
        self.timeout = timeout
        self.canceled = canceled
        self.stall = stall
        super().__init__(f"step={step} · {message}")


def acp_client_capabilities() -> dict:
    """initialize 에 실어 보내는 클라이언트 능력(공식 문서 형태 그대로)."""
    return {"fs": {"readTextFile": True, "writeTextFile": True}, "terminal": True}


def _acp_chunk_text(content) -> str:
    """agent_message_chunk 의 content → 글자. (문자열·텍스트 블록·목록)"""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(_acp_chunk_text(item) for item in content)
    if isinstance(content, dict):
        if str(content.get("type") or "text").lower() != "text":
            return ""
        value = content.get("text")
        return value if isinstance(value, str) else _acp_chunk_text(value)
    return ""


ACP_TERMINAL_OUTPUT_LIMIT = 200_000   # ACP 터미널 한 개가 보관하는 출력 상한(글자)
ACP_TERMINAL_WAIT_SECONDS = 600       # terminal/wait_for_exit 한 번에 기다리는 최대(초)


def terminal_env(env_param, base=None) -> dict[str, str]:
    """기본 환경 복사본에 dict 또는 ACP `EnvVariable[]`(list) 덮어쓰기를 적용한다.

    그록(1.0.100)은 규격대로 `[{"name": "...", "value": "..."}]` 을 보내고, 예전 코드는
    `.items()` 를 불러 모든 셸 실행이 `AttributeError` 로 죽었다. 이름이 없거나 비정상인
    원소는 조용히 건너뛴다(셸 하나 때문에 대화 전체를 끊지 않는다).
    """
    env = dict(os.environ if base is None else base)
    if isinstance(env_param, dict):
        for key, value in env_param.items():
            env[str(key)] = str(value)
    elif isinstance(env_param, list):
        for entry in env_param:
            if not isinstance(entry, dict) or "value" not in entry:
                continue
            name = entry.get("name") or entry.get("key")
            if not isinstance(name, str) or not name.strip() or "=" in name or "\0" in name:
                continue
            value = str(entry["value"])
            if "\0" not in value:
                env[name] = value
    return env


class _AcpTerminal:
    """ACP `terminal/*` 요청 하나를 실제 자식 프로세스로 받쳐 준다.

    그록은 클라이언트가 터미널을 열어 주면 자기 셸 대신 이 통로로 명령을 돌린다.
    실행 모드(/exec)에서만 열리고, 작업 폴더 밖 cwd 는 거절한다(파일 접근과 같은 경계).
    출력은 상한까지만 보관하고 넘치면 truncated 로 알린다.
    """

    def __init__(self, argv: list[str], cwd: Path, env: dict, limit: int = 0, on_output=None):
        self.limit = int(limit) if limit and limit > 0 else ACP_TERMINAL_OUTPUT_LIMIT
        self._chunks: list[str] = []
        self._size = 0
        self.truncated = False
        self._lock = threading.Lock()
        self._on_output = on_output
        self.proc = subprocess.Popen(
            argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
            bufsize=1, cwd=str(cwd), env=env, **_spawn_kwargs())
        self._reader = threading.Thread(target=self._read, daemon=True)
        self._reader.start()

    def _read(self) -> None:
        stream = self.proc.stdout
        if stream is None:
            return
        try:
            for line in stream:
                if self._on_output is not None:
                    try:
                        self._on_output()
                    except Exception:  # noqa: BLE001 - 활동 기록 실패로 명령을 막지 않는다
                        pass
                with self._lock:
                    if self._size >= self.limit:
                        self.truncated = True
                        continue
                    piece = line[: self.limit - self._size]
                    self._chunks.append(piece)
                    self._size += len(piece)
                    if len(piece) < len(line):
                        self.truncated = True
        except (OSError, ValueError):
            pass

    def output(self) -> str:
        with self._lock:
            return "".join(self._chunks)

    def exit_status(self) -> dict | None:
        code = self.proc.poll()
        if code is None:
            return None
        return {"exitCode": code} if code >= 0 else {"signal": f"signal {abs(code)}"}

    def wait(self, seconds: float, cancel_event=None, *, clock=None,
             stall_after_s=None) -> dict | None:
        """끝나면 exitStatus, 시간이 다 되면 None. 출력이 stall_after_s 동안 없으면 StallTimeoutExpired."""
        deadline = time.monotonic() + max(0.1, float(seconds))
        while True:
            if self.proc.poll() is not None:
                self._reader.join(timeout=1)
                return self.exit_status()
            if cancel_event is not None and cancel_event.is_set():
                self.kill()
            now = time.monotonic()
            if stall_after_s and clock is not None and clock.idle_seconds(now) >= float(stall_after_s):
                raise StallTimeoutExpired(["terminal"], stall_after_s, stall_after_s,
                                          clock.idle_seconds(now))
            if now >= deadline:
                return None
            time.sleep(0.05)

    def kill(self) -> None:
        if self.proc.poll() is None:
            kill_process_tree(self.proc, grace=1.0)

    def close(self) -> None:
        self.kill()
        self._reader.join(timeout=1)
        try:
            if self.proc.stdout is not None:
                self.proc.stdout.close()
        except OSError:
            pass


class _AcpProcess:
    """자식 프로세스 하나와 JSON-RPC 줄 단위 대화를 관리한다.

    stdout 은 스레드가 읽어 큐에 넣고, 요청은 마감 시각(deadline)까지만 기다린다.
    stderr 는 따로 읽어 마지막 줄들을 보관한다 — 타임아웃·오류 때 그대로 보여 주기 위해서다.
    allow_terminal 이 참이면(실행 모드) 자식이 보내는 `terminal/*` 요청을 실제 프로세스로
    받쳐 준다. 회의 모드에서는 예전처럼 거절한다 — 네 명이 같은 폴더를 동시에 고치지 않게.
    """

    def __init__(self, argv: list[str], work_dir: Path | str, env: dict | None,
                 cancel_event=None, on_spawn=None, on_exit=None,
                 allow_terminal: bool = False, activity_clock=None, stall_after_s=None):
        self.work_dir = Path(work_dir)
        self.cancel_event = cancel_event
        self.allow_terminal = bool(allow_terminal)
        self._activity = activity_clock
        self._stall_after_s = float(stall_after_s) if stall_after_s else None
        self._terminals: dict[str, _AcpTerminal] = {}
        self._terminal_seq = 0
        self._on_exit = on_exit
        self.stderr_tail: deque[str] = deque(maxlen=20)
        self.stdout_noise: deque[str] = deque(maxlen=10)
        self.proc = subprocess.Popen(
            argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace", bufsize=1,
            cwd=str(self.work_dir), env=env, **_spawn_kwargs())
        if on_spawn is not None:
            try:
                on_spawn(self.proc)
            except Exception:  # noqa: BLE001 - 등록 실패로 회의를 막지 않는다
                pass
        self._messages: "queue.Queue" = queue.Queue()
        self._next_id = 0
        self._stdout_thread = threading.Thread(target=self._pump_stdout, daemon=True)
        self._stderr_thread = threading.Thread(target=self._pump_stderr, daemon=True)
        self._stdout_thread.start()
        self._stderr_thread.start()

    # ------------------------------------------------------------ 내부 읽기
    def _pump_stdout(self) -> None:
        stream = self.proc.stdout
        if stream is None:
            self._messages.put(None)
            return
        try:
            for line in stream:
                if self._activity is not None:
                    self._activity.touch()     # JSON·노이즈 막론 stdout 출력은 활동 신호
                line = line.strip()
                if not line:
                    continue
                try:
                    self._messages.put(json.loads(line))
                except ValueError:
                    self.stdout_noise.append(line[:300])
        except Exception:
            pass
        finally:
            stream.close()
            self._messages.put(None)  # EOF 표시

    def _pump_stderr(self) -> None:
        stream = self.proc.stderr
        if stream is None:
            return
        try:
            for line in stream:
                if self._activity is not None:
                    self._activity.touch()     # stderr 출력도 활동 신호
                line = line.strip()
                if line:
                    self.stderr_tail.append(line[:300])
        except Exception:
            pass
        finally:
            stream.close()

    def stderr_text(self, limit: int = 4) -> str:
        lines = list(self.stderr_tail)[-limit:]
        return " / ".join(lines)

    def tail_note(self) -> str:
        """오류에 붙일 진단 정보 — stderr 마지막 줄들 + JSON 이 아닌 stdout 줄."""
        parts = []
        tail = self.stderr_text()
        if tail:
            parts.append(f"stderr: {tail[:400]}")
        if self.stdout_noise:
            noise = " / ".join(list(self.stdout_noise)[-2:])
            parts.append(f"stdout(비JSON): {noise[:300]}")
        return (" · " + " · ".join(parts)) if parts else ""

    # ------------------------------------------------------------ 보내기/받기
    def send(self, payload: dict) -> None:
        if self.proc.stdin is None:
            raise AcpError("stdio", "stdin 이 없습니다.")
        try:
            self.proc.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
            self.proc.stdin.flush()
        except (BrokenPipeError, ValueError, OSError) as exc:
            raise AcpError("stdio", f"요청을 보내지 못했습니다({exc}){self.tail_note()}") from exc

    def request(self, method: str, params: dict, step: str, deadline: float,
                on_notification=None) -> dict:
        """요청을 보내고 같은 id 의 result 를 받을 때까지 알림을 처리하며 기다린다."""
        self._next_id += 1
        rid = self._next_id
        self.send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params})
        while True:
            now = time.monotonic()
            remaining = deadline - now
            if remaining <= 0:
                raise AcpError(step, f"{method} 응답을 기다리다 시간이 끝났습니다"
                                     f"{self.tail_note()}", timeout=True)
            wait = remaining
            if self.cancel_event is not None:
                # 사용자가 중단을 누르면 다음 조각을 기다리지 않고 바로 빠져나간다.
                if self.cancel_event.is_set():
                    raise AcpError("canceled", CANCEL_REASON, canceled=True)
                wait = min(wait, 0.25)
            if self._stall_after_s:
                idle = self._activity.idle_seconds(now) if self._activity is not None else 0.0
                if idle >= self._stall_after_s:
                    raise AcpError(step, f"{_seconds_label(self._stall_after_s)}초 동안 출력·파일 변화가 없어 "
                                          f"멈춤(stall_timeout)으로 종료했습니다{self.tail_note()}",
                                   timeout=True, stall=True)
                wait = min(wait, 0.25, max(0.05, self._stall_after_s - idle))
            try:
                msg = self._messages.get(timeout=wait)
            except queue.Empty:
                continue
            if msg is None:
                raise AcpError(step, f"{method} 응답 전에 프로세스가 끝났습니다"
                                     f"(exit={self.proc.poll()}){self.tail_note()}")
            if not isinstance(msg, dict):
                continue
            if "method" in msg:
                if "id" in msg:          # 자식이 우리에게 보낸 요청
                    self.answer_client_request(msg, deadline=deadline)
                elif on_notification is not None:
                    on_notification(msg)
                continue
            if msg.get("id") != rid:
                continue
            if "error" in msg:
                error = msg.get("error")
                if isinstance(error, dict):
                    error = error.get("message") or error.get("code") or error
                raise AcpError(step, f"{method} 오류: {error}{self.tail_note()}")
            result = msg.get("result")
            return result if isinstance(result, dict) else {}

    def respond(self, rid, result) -> None:
        self.send({"jsonrpc": "2.0", "id": rid, "result": result})

    def respond_error(self, rid, code: int, message: str) -> None:
        self.send({"jsonrpc": "2.0", "id": rid,
                   "error": {"code": code, "message": message}})

    def _inside_workdir(self, raw) -> Path:
        if not raw:
            raise ValueError("path 가 비어 있습니다")
        path = Path(str(raw))
        if not path.is_absolute():
            path = self.work_dir / path
        resolved = path.resolve()
        root = self.work_dir.resolve()
        if resolved != root and root not in resolved.parents:
            raise ValueError(f"작업 폴더 밖 경로는 다루지 않습니다: {raw}")
        return resolved

    def answer_client_request(self, msg: dict, *, deadline: float | None = None) -> None:
        """자식이 보내는 요청(권한 승인·파일 읽기/쓰기)에 답한다.

        답하지 않으면 그록이 그 요청을 기다리며 멈추므로, 모르는 방법도 오류로 답한다.
        파일 접근은 작업 폴더(회의를 도는 프로젝트) 안으로 제한한다.
        """
        rid = msg.get("id")
        method = str(msg.get("method") or "")
        params = msg.get("params") if isinstance(msg.get("params"), dict) else {}
        try:
            if method == "session/request_permission":
                options = [o for o in (params.get("options") or []) if isinstance(o, dict)]
                allow = next((o for o in options
                              if str(o.get("kind") or "").startswith("allow")), None)
                option_id = (allow or {}).get("optionId")
                if option_id:
                    self.respond(rid, {"outcome": {"outcome": "selected", "optionId": option_id}})
                else:
                    self.respond(rid, {"outcome": {"outcome": "cancelled"}})
            elif method == "fs/read_text_file":
                path = self._inside_workdir(params.get("path"))
                lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
                start = params.get("line")
                limit = params.get("limit")
                if isinstance(start, int) and start > 1:
                    lines = lines[start - 1:]
                if isinstance(limit, int) and limit > 0:
                    lines = lines[:limit]
                self.respond(rid, {"content": "\n".join(lines)})
            elif method == "fs/write_text_file":
                path = self._inside_workdir(params.get("path"))
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(str(params.get("content") or ""), encoding="utf-8")
                self.respond(rid, None)
            elif method.startswith("terminal/"):
                self.answer_terminal(method, params, rid, deadline=deadline)
            else:
                self.respond_error(rid, -32601, f"{method} 는 지원하지 않습니다.")
        except AcpError:
            raise  # 시간 초과·멈춤·취소는 대화 전체를 끝낸다(자식에게 오류로 답하지 않는다)
        except Exception as exc:  # noqa: BLE001 - 요청 하나 실패로 대화 전체를 끊지 않는다
            self.respond_error(rid, -32000, f"{type(exc).__name__}: {exc}")

    # ------------------------------------------------------------ 터미널(실행 모드)
    def _terminal(self, params: dict) -> _AcpTerminal:
        tid = str(params.get("terminalId") or "")
        terminal = self._terminals.get(tid)
        if terminal is None:
            raise KeyError(f"모르는 terminalId 입니다: {tid or '(없음)'}")
        return terminal

    def _terminal_argv(self, command: str, args: list[str]) -> list[str]:
        """ACP 의 command(+args) → 실제 argv.

        args 가 있고 command 가 실행 파일이면 그대로 argv 로 뜨다. 셈 명령(`&&`·파이프)을
        한 줄로 보내거나 command 가 PATH 에 없으면 셈을 거쳐 돌린다(윈도우는 cmd /c).
        """
        if args and shutil.which(command):
            return [command] + args
        if not args and shutil.which(command) and not any(ch in command for ch in "|&<>"):
            return [command]
        joined = " ".join([command] + args).strip()
        if os.name == "nt":
            return [os.environ.get("COMSPEC") or "cmd", "/c", joined]
        return ["/bin/sh", "-c", joined]

    def answer_terminal(self, method: str, params: dict, rid, *, deadline: float | None = None) -> None:
        """그록의 터미널 요청 — 회의 모드에서는 예전처럼 거절한다."""
        if not self.allow_terminal:
            self.respond_error(rid, -32601, "터미널 실행은 이 클라이언트가 지원하지 않습니다"
                                            "(회의 모드). /exec 실행 지시에서만 허용됩니다.")
            return
        if method == "terminal/create":
            command = str(params.get("command") or "").strip()
            if not command:
                raise ValueError("terminal/create 에 command 가 없습니다")
            args = [str(item) for item in (params.get("args") or [])]
            cwd = self._inside_workdir(params.get("cwd")) if params.get("cwd") else self.work_dir
            env = terminal_env(params.get("env"))
            limit = params.get("outputByteLimit")
            self._terminal_seq += 1
            tid = f"term-{self._terminal_seq}"
            self._terminals[tid] = _AcpTerminal(
                self._terminal_argv(command, args), cwd, env,
                limit=int(limit) if isinstance(limit, int) else 0,
                on_output=self._activity.touch if self._activity is not None else None)
            self.respond(rid, {"terminalId": tid})
        elif method == "terminal/output":
            terminal = self._terminal(params)
            payload = {"output": terminal.output(), "truncated": terminal.truncated}
            status = terminal.exit_status()
            if status is not None:
                payload["exitStatus"] = status
            self.respond(rid, payload)
        elif method == "terminal/wait_for_exit":
            terminal = self._terminal(params)
            end = time.monotonic() + ACP_TERMINAL_WAIT_SECONDS
            if deadline is not None:
                end = min(end, deadline)
            try:
                status = terminal.wait(max(0.1, end - time.monotonic()), self.cancel_event,
                                       clock=self._activity, stall_after_s=self._stall_after_s)
            except StallTimeoutExpired as exc:
                raise AcpError("terminal/wait_for_exit", str(exc), timeout=True, stall=True) from exc
            if status is None:
                if deadline is not None and time.monotonic() >= deadline:
                    raise AcpError("terminal/wait_for_exit",
                                   f"명령 종료를 기다리다 시간이 끝났습니다{self.tail_note()}", timeout=True)
                self.respond_error(rid, -32000,
                                   f"{ACP_TERMINAL_WAIT_SECONDS}초 안에 명령이 끝나지 않았습니다")
            else:
                self.respond(rid, status)
        elif method == "terminal/kill":
            self._terminal(params).kill()
            self.respond(rid, None)
        elif method == "terminal/release":
            tid = str(params.get("terminalId") or "")
            terminal = self._terminals.pop(tid, None)
            if terminal is not None:
                terminal.close()
            self.respond(rid, None)
        else:
            self.respond_error(rid, -32601, f"{method} 는 지원하지 않습니다")

    def close_terminals(self) -> None:
        for tid in list(self._terminals):
            self._terminals.pop(tid).close()

    # ------------------------------------------------------------ 정리
    def close(self, force: bool = False) -> None:
        """좀비 프로세스를 남기지 않는다: stdin 닫기 → 기다리기 → terminate → kill.

        사용자 중단(cancel_event)으로 닫는 경우에는 기다리지 않고 바로 프로세스 트리를 죽인다.
        """
        if force or (self.cancel_event is not None and self.cancel_event.is_set()):
            kill_process_tree(self.proc, grace=1.0)
        try:
            if self.proc.stdin is not None and not self.proc.stdin.closed:
                self.proc.stdin.close()
        except OSError:
            pass
        try:
            if self.proc.poll() is None:
                try:
                    self.proc.wait(timeout=2)          # stdin EOF 로 스스로 끝나길 먼저 기다린다
                except subprocess.TimeoutExpired:
                    kill_process_tree(self.proc, grace=1.0)
        finally:
            for thread in (self._stdout_thread, self._stderr_thread):
                thread.join(timeout=1)
            self.close_terminals()
            if self._on_exit is not None:
                try:
                    self._on_exit(self.proc)
                except Exception:  # noqa: BLE001
                    pass


def acp_stdio_converse(argv: list[str], prompt: str, work_dir: Path | str, timeout: int,
                       env: dict | None, cancel_event=None,
                       on_spawn=None, on_exit=None,
                       expect_model: str = GROK_MODEL,
                       allow_terminal: bool = False, on_chunk=None,
                       stall_after_s: float | None = None) -> tuple[str, str]:
    """그록 ACP 4단계를 돌려 (답변 텍스트, stderr 마지막 줄) 을 돌려준다.

    단계마다 마감 시각을 두고, 멈추면 AcpError(step=…) 로 알린다.
    expect_model 이 비어 있으면(모델 폴백 실행) 세션 모델 확인을 건너뛴다.
    allow_terminal 이 참이면(실행 모드 /exec) 그록의 terminal/* 요청을 받쳐 셸을 돌린다.
    stall_after_s 가 있으면 출력·파일 변화가 그 시간 동안 없을 때만 멈춤(stall_timeout)으로 끝낸다.
    """
    start = time.monotonic()
    hard_deadline = start + max(1, int(timeout))
    watch = ActivityWatch(work_dir, stall_after_s)
    watch.start()
    client: _AcpProcess | None = None
    chunks: list[str] = []
    progress = _ChunkProgress("grok", on_chunk, cancel_event)
    force_close = False
    try:
        client = _AcpProcess(argv, work_dir, env, cancel_event=cancel_event,
                             on_spawn=on_spawn, on_exit=on_exit, allow_terminal=allow_terminal,
                             activity_clock=watch.clock if watch.stall_after_s else None,
                             stall_after_s=watch.stall_after_s)
        init = client.request(
            "initialize",
            {"protocolVersion": ACP_PROTOCOL_VERSION,
             "clientCapabilities": acp_client_capabilities()},
            "initialize",
            min(start + ACP_HANDSHAKE_TIMEOUT, hard_deadline))

        methods = [m for m in (init.get("authMethods") or []) if isinstance(m, dict)]
        cached = next((m for m in methods if str(m.get("id") or "") == "cached_token"), None)
        if cached is None:
            offered = ", ".join(str(m.get("id")) for m in methods) or "없음"
            raise AcpError(
                "authenticate",
                "init.authMethods 에 `cached_token` 이 없습니다(제공: " + offered + "). "
                "PC 터미널에서 `grok login` 으로 0원 구독 로그인을 마친 뒤 다시 시도하세요.")
        client.request("authenticate",
                       {"methodId": "cached_token", "_meta": {"headless": True}},
                       "authenticate",
                       min(time.monotonic() + ACP_HANDSHAKE_TIMEOUT, hard_deadline))

        session = client.request(
            "session/new",
            {"cwd": str(Path(work_dir)), "mcpServers": [], "_meta": {"yoloMode": True}},
            "session/new",
            min(time.monotonic() + ACP_SESSION_TIMEOUT, hard_deadline))
        session_id = session.get("sessionId") or session.get("session_id")
        if not session_id:
            raise AcpError("session/new", "sessionId 를 받지 못했습니다" + client.tail_note())
        options = {item.get("id"): item.get("currentValue")
                   for item in (session.get("configOptions") or []) if isinstance(item, dict)}
        reported_model = (session.get("models") or {}).get("currentModelId")
        if expect_model and (options.get("model") != expect_model
                             or options.get("reasoning_effort") != GROK_EFFORT
                             or (reported_model and reported_model != expect_model)):
            raise AcpError("session/new",
                           f"세션에서 {expect_model} / {GROK_EFFORT} 설정을 확인하지 못했습니다.")

        def on_update(msg: dict) -> None:
            params = msg.get("params") if isinstance(msg.get("params"), dict) else {}
            sid = params.get("sessionId")
            if sid is not None and sid != session_id:
                return
            update = params.get("update") if isinstance(params.get("update"), dict) else {}
            if update.get("sessionUpdate") != "agent_message_chunk":
                return
            text = _acp_chunk_text(update.get("content"))
            if text:
                chunks.append(text)
                progress.emit(text, "agent_message_chunk")

        try:
            result = client.request(
                "session/prompt",
                {"sessionId": session_id,
                 "prompt": [{"type": "text", "text": prompt}]},
                "session/prompt",
                hard_deadline,
                on_notification=on_update)
        except AcpError as exc:
            if not exc.timeout:
                raise
            received = sum(map(len, chunks))
            raise AcpError(exc.step, f"{exc.detail} · 본문 {received}자 수신, 최종 응답 미수신",
                           timeout=True, stall=exc.stall, partial="".join(chunks).strip()) from exc
        stop = str(result.get("stopReason") or "").lower()
        if stop != "end_turn":
            raise AcpError("session/prompt",
                           f"그록이 답변을 끝내지 않았습니다(stopReason={stop or 'missing'})",
                           partial="".join(chunks).strip())
        return "".join(chunks).strip(), client.stderr_text()
    except AcpError as exc:
        force_close = exc.timeout or exc.canceled
        raise
    finally:
        if client is not None:
            client.close(force=force_close)
        watch.stop()


SLACK_DEFAULT_CHANNEL = "C0CMQNUPLBW"  # #kdp-coloring-council

# 머리말은 프로젝트마다 다르다. 예전에는 "아마존 KDP 컬러링북 팀"으로 고정돼 있어
# 사무실 회의에도 그 역할이 붙었다(2026-12-04). 이제 역할·프로젝트 이름을 받는다.
DEFAULT_ROLE = "당신은 이 프로젝트를 함께 만드는 팀의 시니어 검토자입니다."
DEFAULT_RULES = """\
아래 [안건]과 [참고 자료]만 근거로 판단하고, 없는 사실은 '확인 필요'라고 적으세요.
안건에서 답변 문구·길이·항목 수를 지정하면 그대로 답하고 끝내세요. 예를 들어 한 줄만
요청한 안건에는 근거·위험·다음 행동을 덧붙이지 않습니다.
별도 형식 지정이 없는 검토 안건의 기본 답변 규칙:
- 한국어로, 900단어 이내.
- 첫 3줄에 '결론'을 쓴다. 통과/보류/반려처럼 판단이 있으면 명확히 쓴다.
- 그다음 '근거'는 자료의 어느 부분에서 나왔는지 표시한다.
- '위험·빠진 것'을 최소 3개, '다음 1~3개 행동'을 마지막에 쓴다.
- 표·목록을 섞어도 좋지만, 서론·인사말은 쓰지 않는다."""

# 2026-12-03 회장 결정 — 간부(최상위 모델)는 판단·설계·배정만, 실제 작업은 직원(서브에이전트)이.
# 회의·지시 프롬프트 머리말에 이 블록을 넣어 네 AI 가 같은 원칙으로 답하게 한다.
# (AGENTS.md §8 과 같은 내용. `--no-orchestration` 으로 뺄 수 있다.)
ORCHESTRATION_RULES = """\
[운영 원칙 — 지휘자(간부)와 직원(서브에이전트) 분리]
- 이 자리의 참석자는 각 AI의 최상위 모델 간부입니다. 간부는 판단·설계·역할 배정까지만 맡습니다.
- 실제 파일 수정·반복 실행·검증은 그 작업에 맞는 하위 모델 직원(서브에이전트)에게 단일 책임으로
  나눠 맡기고, 누가 무엇을 맡았는지 한 줄로 밝힙니다.
- 모델 등급을 임의로 낮추지 않습니다. 낮춰야 하면 이유와 영향을 먼저 적고, 최종 판단은 최상위
  모델이 합니다."""


def build_header(topic: str, role: str = "", project: str = "", rules: str = "",
                 orchestration: bool = True) -> str:
    """프로젝트 역할·이름·운영 원칙을 넣은 범용 회의 머리말."""
    blocks = [(role or DEFAULT_ROLE).strip(), (rules or DEFAULT_RULES).strip()]
    if orchestration:
        blocks.append(ORCHESTRATION_RULES.strip())
    blocks.append("[프로젝트]\n" + ((project or "(지정 없음)").strip()))
    blocks.append("[안건]\n" + (topic or "").strip())
    return "\n\n".join(blocks)

# ---------------------------------------------------------------- 공용 유틸


def now_kst() -> datetime:
    return datetime.now(KST)


def slugify(text: str, limit: int = 40) -> str:
    s = re.sub(r"[^0-9A-Za-z가-힣]+", "-", text).strip("-")
    return (s[:limit].rstrip("-") or "local-council")


def load_config(args) -> dict[str, dict]:
    """프리셋을 council.config.json(또는 --config)으로 덮어쓴다.

    `"cmd"` 를 직접 지정한 항목은 그 사람이 명령줄을 통째로 바꾸는 것이다. 그래서 그 프리셋의
    fallback(agy→gemini)·stream 형식 설정은 버리고, 옛 프리셋이 쓰던 env(예: 제미나이 신뢰
    폴더)는 같은 설정을 유지하도록 cmd override 에 물려준다.
    """
    presets = {k: dict(CLI_PRESETS[k]) for k in ORDER}
    candidates = []
    if args.config:
        candidates.append(Path(args.config))
    candidates.append(REPO_ROOT / "council.config.json")
    for path in candidates:
        if not path.is_file():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        for key, over in data.items():
            if key not in presets:
                continue
            if not isinstance(over, dict):
                continue
            if over.get("cmd"):
                fallback = presets[key].pop("fallback", None) or {}
                for field in ("input_format", "output_format", "prompt_stdin"):
                    presets[key].pop(field, None)
                if "env" not in over and isinstance(fallback, dict) and fallback.get("env"):
                    over = {**over, "env": dict(fallback["env"])}
            presets[key].update(over)
        print(f"[config] {path} 값을 적용했습니다.")
        break
    return apply_model_settings(presets)


def resolve_argv(spec: dict, prompt: str, prompt_file: str,
                 repo_root: Path | None = None) -> list[str]:
    """프리셋 cmd의 플레이스홀더를 채우고 실제 실행 argv를 만든다.

    spec 에 fallback(대체 CLI)이 있으면 이 PC 에 실제로 있는 바이너리로 내려간다.
    """
    spec, binary = effective_spec(spec)
    exe = shutil.which(binary)
    if exe is None:
        raise FileNotFoundError(binary)
    use_stdin = bool(spec.get("prompt_stdin"))
    root = str(repo_root or REPO_ROOT)
    parts = []
    for item in spec["cmd"]:
        if use_stdin and item == "{prompt}":
            continue  # 표준입력으로 보낸다
        item = (item.replace("{prompt_file}", prompt_file)
                    .replace("{prompt}", prompt)
                    .replace("{repo}", root))
        parts.append(item)
    argv = [exe] + parts[1:]
    # Windows 에서 npm 전역 설치 CLI는 codex.cmd / claude.cmd 셔틀이다 → cmd /c 로 감싼다.
    if os.name == "nt" and exe.lower().endswith((".cmd", ".bat")):
        argv = ["cmd", "/c"] + argv
    return argv


def preset_env(spec: dict) -> dict[str, str] | None:
    """프리셋이 요구하는 환경변수를 현재 환경에 얹은 사본(사용자 값은 존중).

    넣을 것이 없으면 None 을 돌려주어 subprocess 가 환경을 그대로 물려받게 한다.
    """
    extra = spec.get("env") or {}
    if not extra:
        return None
    env = os.environ.copy()
    for key, value in extra.items():
        env.setdefault(str(key), str(value))
    return env


def grok_source_home() -> Path:
    """복사해 올 원본 그록 홈 — `GROK_HOME` 이 있으면 그곳, 없으면 `~/.grok`."""
    raw = (os.environ.get(GROK_HOME_ENV) or "").strip()
    return Path(raw).expanduser() if raw else Path.home() / ".grok"


def copy_grok_auth_only(source: Path, target: Path) -> list[str]:
    """`auth.json` 같은 인증 파일만 골라 복사하고, 실제로 복사한 이름들을 돌려준다.

    mcp·plugins·hooks·config.toml·skills 는 화이트리스트에 있어도 건너뛴다(그록이
    세션을 열 때 MCP 서버를 초기화하다 멈추는 원인을 원천 차단).
    """
    copied: list[str] = []
    for name in GROK_ISOLATED_COPY:
        if name.lower() in GROK_ISOLATED_DENY:
            continue
        item = source / name
        if not item.is_file():
            continue
        shutil.copy2(item, target / name)
        copied.append(name)
    return copied


def grok_subscription_env(base_env: dict | None) -> dict:
    source = os.environ if base_env is None else base_env
    return {name: value for name, value in source.items() if name.upper() != "XAI_API_KEY"}


@contextlib.contextmanager
def grok_isolated_home(base_env: dict | None = None):
    """그록 실행용 격리 `GROK_HOME` 을 (env, info) 로 내준다.

    · 사용자가 `GROK_HOME` 을 직접 넘겼으면 그대로 둔다(info["isolated"]=False).
    · 원본에 `auth.json` 이 없으면(Windows 자격 증명 관리자 등) 예전처럼 기본 홈으로 돈다.
    · 있으면 `auth.json` 만 복사한 임시 디렉터리를 `GROK_HOME` 으로 넣고, 끝나면(finally)
      그 디렉터리를 지운다. 사용자의 `~/.grok` 은 읽기만 한다.
    """
    env = grok_subscription_env(base_env)
    if (env.get(GROK_HOME_ENV) or "").strip():
        yield env, {"isolated": False, "reason": "user_env", "path": env[GROK_HOME_ENV]}
        return

    source = grok_source_home()
    if not (source / "auth.json").is_file():
        yield env, {"isolated": False, "reason": "no_auth_json", "path": ""}
        return

    tmp = tempfile.TemporaryDirectory(prefix=ACP_GROK_HOME_PREFIX)
    try:
        # Grok 1.0.100 also discovers compatible plugins/hooks via the OS user
        # profile. GROK_HOME alone still loads them at session/prompt time.
        profile = Path(tmp.name)
        grok_home = profile / ".grok"
        grok_home.mkdir()
        copied = copy_grok_auth_only(source, grok_home)
        env.update(HOME=str(profile), USERPROFILE=str(profile), GROK_HOME=str(grok_home))
        yield env, {"isolated": True, "reason": "auth_only", "path": str(grok_home),
                   "copied": copied}
    finally:
        try:
            tmp.cleanup()
        except OSError:
            pass  # 윈도우에서 파일 핸들이 늦게 풀려도 회의 결과는 그대로 쓴다


def _version_text(spec: dict, exe: str) -> str:
    try:
        argv = [exe] + spec.get("version", ["--version"])
        if os.name == "nt" and exe.lower().endswith((".cmd", ".bat")):
            argv = ["cmd", "/c"] + argv
        out = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                             errors="replace", timeout=30, stdin=subprocess.DEVNULL)
        text = (out.stdout or out.stderr or "").strip().splitlines()
        return text[0][:80] if text else ""
    except Exception:
        return ""


def probe_cli(spec: dict) -> dict:
    """설치 여부·실제 바이너리(agy/gemini)·경로·버전.

    `--check` 와 `/health` 의 `clis.<key>` 가 이 값을 쓴다. 제미나이는 agy 로 도는지
    gemini 로 폴백하는지(binary·using_fallback)까지 드러낸다.
    """
    eff, binary = effective_spec(spec)
    exe = shutil.which(binary)
    return {
        "installed": bool(exe),
        "path": exe or "",
        "binary": binary,
        "version": _version_text(eff, exe) if exe else "",
        "using_fallback": bool(eff.get("fallback_of")),
        # /health·--check 가 "실제로 어느 모델로 도는지" 보여 줄 수 있게 같이 넘긴다.
        "model": str(eff.get("model_id") or ""),
        "model_env": str(eff.get("model_env") or ""),
        "model_source": model_env_source(eff),
    }


def version_of(spec: dict) -> tuple[str, str]:
    """(경로, 버전문자열) — 없으면 ("", ""). 실제 쓰이는 바이너리 기준."""
    info = probe_cli(spec)
    return info["path"], info["version"]


def _stream_flag_rejected(diagnostic: str, fmt: str) -> bool:
    flags = ("--json",) if fmt == "codex" else (
        "--output-format", "stream-json", "--include-partial-messages", "--verbose")
    rejection = r"unknown|unexpected|unrecognized|unsupported|not supported|invalid|not a valid|no such option"
    for line in diagnostic.lower().splitlines():
        # A provider event can quote the user's question about CLI flags.
        if line.lstrip().startswith(("{", "[")):
            continue
        if any(flag in line for flag in flags) and re.search(rejection, line):
            return True
    return False


def _plain_stream_cmd(cmd: list[str], fmt: str) -> list[str]:
    cmd = list(cmd)
    if fmt == "codex":
        cmd.remove("--json")
        return cmd
    cmd[cmd.index("--output-format") + 1] = "text"
    return [arg for arg in cmd if arg not in ("--include-partial-messages", "--verbose")]


def run_cli(key: str, spec: dict, prompt: str, prompt_file: str, timeout: int,
            cwd: Path | str | None = None, *, cancel_event=None,
            on_spawn=None, on_exit=None, on_chunk=None,
            stall_after_s: float | None = None) -> dict:
    """같은 모델로 CLI를 실행하고 필요하면 출력 형식만 한 번 낮춘다. 모델 선택은 `run_one` 이 감싼다.

    cancel_event 가 set 되면(사용자 '작업 중단') 실행 중인 자식 프로세스를 죽이고
    status="canceled" 로 돌아간다. on_spawn/on_exit 는 자식 Popen 핸들을 브리지 서버의
    job_id 별 목록에 넣고 빼는 용도다.
    stall_after_s 가 있으면 출력·파일 활동이 그 시간 동안 없을 때만 status="stall_timeout" 으로
    끝낸다 — 일하는 동안은 timeout(전체 상한)까지 살려 둔다.
    """
    t0 = time.time()
    work_dir = Path(cwd) if cwd else REPO_ROOT
    # 실행 모드(/exec)로 넘어온 사본만 터미널을 열어 준다 — 회의 사본에는 이 값이 없다.
    allow_terminal = bool(spec.get("exec_permissions"))
    res = {"key": key, "label": spec.get("label", key), "status": "ok", "output": "",
           "error": "", "seconds": 0.0}
    eff, binary = effective_spec(spec)
    res["binary"] = binary
    res["using_fallback"] = bool(eff.get("fallback_of"))
    hint_name = spec.get("auth_hint") or binary
    try:
        argv = resolve_argv(eff, prompt, prompt_file, work_dir)
    except FileNotFoundError:
        names = [spec["cmd"][0]]
        fallback = spec.get("fallback") or {}
        if fallback.get("cmd"):
            names.append(fallback["cmd"][0])
        message = " · ".join(f"'{name}' 실행 파일을 찾지 못했습니다." for name in names)
        res.update(status="missing", error=message)
        return res
    stdin_text = build_stdin_text(eff, prompt)
    if cancel_event is not None and cancel_event.is_set():
        # 프로세스를 띄우기 전에 이미 중단된 경우 — 바로 canceled
        res.update(status="canceled", error=CANCEL_REASON)
        res["seconds"] = round(time.time() - t0, 1)
        return res
    try:
        if eff.get("protocol") == ACP_STDIO:
            # 그록은 MCP·플러그인·훅이 없는 격리 홈(auth.json 만)에서 띄운다.
            # 임시 디렉터리는 이 with 블록이 끝날 때(오류 포함) 지워진다.
            if eff.get("isolated_home"):
                with grok_isolated_home(preset_env(eff)) as (env, home):
                    res["grok_home"] = {k: home[k] for k in ("isolated", "reason")}
                    text, tail = acp_stdio_converse(argv, prompt, work_dir, timeout, env,
                                                    cancel_event=cancel_event,
                                                    on_spawn=on_spawn, on_exit=on_exit,
                                                    expect_model=str(eff.get("model_id") or ""),
                                                    allow_terminal=allow_terminal, on_chunk=on_chunk,
                                                    stall_after_s=stall_after_s)
            else:
                text, tail = acp_stdio_converse(argv, prompt, work_dir, timeout,
                                                grok_subscription_env(preset_env(eff)),
                                                cancel_event=cancel_event,
                                                on_spawn=on_spawn, on_exit=on_exit,
                                                expect_model=str(eff.get("model_id") or ""),
                                                allow_terminal=allow_terminal, on_chunk=on_chunk,
                                                stall_after_s=stall_after_s)
            res["output"] = text
            if not text:
                res["status"] = "empty"
                res["error"] = (tail[-600:] if tail
                                else "ACP session/prompt 에서 답변 텍스트가 오지 않았습니다.")
        else:
            cmd = eff["cmd"]
            fmt = ""
            if key == "codex" and "--json" in cmd:
                fmt = key
            elif ("--output-format", STREAM_JSON) in zip(cmd, cmd[1:]):
                fmt = key
            hooks = dict(cancel_event=cancel_event, on_spawn=on_spawn, on_exit=on_exit,
                         on_chunk=on_chunk, agent=key, stall_after_s=stall_after_s)
            env = preset_env(eff)
            returncode, stdout, stderr = _run_capture(
                argv, stdin_text, timeout, work_dir, env, stream_format=fmt, **hooks)
            if (returncode and fmt in ("codex", "claude")
                    and not (cancel_event and cancel_event.is_set())
                    and _stream_flag_rejected(stderr or stdout, fmt)):
                legacy = dict(eff, cmd=_plain_stream_cmd(eff["cmd"], fmt))
                argv = resolve_argv(legacy, prompt, prompt_file, work_dir)
                print(f"[{key}] stream-fallback: retrying with plain output", file=sys.stderr)
                _ChunkProgress(key, on_chunk, cancel_event).emit("", "stream-fallback")
                fmt = ""
                # 재시도에도 처음 실행에서 남은 시간만 준다(스트림 폴백이 timeout 을 두 번 받지 않게).
                remaining = max(1, int(timeout - (time.time() - t0)))
                returncode, stdout, stderr = _run_capture(
                    argv, stdin_text, remaining, work_dir, env, fallback=True, **hooks)
            raw = (stdout or "").strip()
            tail = (stderr or "").strip()
            saw_result = True
            event_error = event_status = ""
            if fmt in ("codex", "claude"):
                res["output"], event_error = _assistant_result(raw, fmt)
            elif fmt == "gemini" or eff.get("output_format") == STREAM_JSON:
                res["output"], event_status, saw_result = parse_stream_json(raw, allow_plain=False)
                res["stream_status"] = event_status
                event_error = stream_result_error(raw)
            else:
                res["output"] = raw
            bad_status = event_status.lower() in _BAD_STATUS
            detail = event_error or (f"status={event_status}" if bad_status else "")
            if returncode != 0:
                res["status"] = "error"
                message = detail or f"exit {returncode}"
                if tail:
                    message += f" · {tail[-500:]}"
                res["error"] = message[-700:]
            elif not saw_result:
                res.update(status="error", error="최종 결과(result) 이벤트 없이 스트림이 종료되었습니다.")
            elif bad_status or event_error:
                res["status"] = "error"
                res["error"] = (detail + (f" · {tail[-300:]}" if tail else ""))[-700:]
            elif not res["output"]:
                res["status"] = "empty"
                res["error"] = tail[-600:] or "표준출력이 비어 있습니다."
    except AcpError as exc:
        if exc.canceled:
            res["status"] = "canceled"
        elif exc.stall:
            res["status"] = STATUS_STALL_TIMEOUT
        elif exc.timeout:
            res["status"] = "timeout"
        else:
            res["status"] = "error"
        res["output"] = exc.partial
        res["acp_step"] = exc.step
        res["error"] = CANCEL_REASON if exc.canceled else str(exc)[-1200:]
    except StallTimeoutExpired as exc:
        res["status"] = STATUS_STALL_TIMEOUT
        res["error"] = str(exc)
    except subprocess.TimeoutExpired:
        res["status"] = "timeout"
        res["error"] = f"{timeout}초 안에 끝나지 않았습니다(--timeout 으로 늘릴 수 있음)."
    except Exception as exc:  # noqa: BLE001 - 어떤 실패든 회의록에 남긴다
        res["status"] = "error"
        res["error"] = f"{type(exc).__name__}: {exc}"
    if cancel_event is not None and cancel_event.is_set() and res["status"] != "ok":
        # 자식이 죽어 exit code 가 와도, 원인은 사용자 중단이다.
        res["status"] = "canceled"
        res["error"] = CANCEL_REASON
    if res["status"] in ("error", "empty"):
        hint = auth_hint(hint_name, " ".join([res["output"], res["error"]]))
        if hint and hint not in res["error"]:
            res["error"] = (res["error"] + " → " + hint)[-1400:]
    res["seconds"] = round(time.time() - t0, 1)
    return res


def run_one(key: str, spec: dict, prompt: str, prompt_file: str, timeout: int,
            cwd: Path | str | None = None, *, cancel_event=None,
            on_spawn=None, on_exit=None, on_chunk=None, model_fallback: bool | None = None,
            stall_after_s: float | None = None) -> dict:
    """CLI 한 개를 돌린다. 코덱스는 모델을 거부하면 재시도 없이 실패를 보고한다.

    cancel_event 가 set 되면(사용자 '작업 중단') 실행 중인 자식 프로세스를 죽이고
    status="canceled" 로 돌아간다. on_spawn/on_exit 는 자식 Popen 핸들을 브리지 서버의
    job_id 별 목록에 넣고 빼는 용도다.

    결과의 `model` 칸에 실제로 무엇이 붙었는지 남긴다:
      {"requested": "gpt-6.3-astra", "applied": True, "source": "preset"}
      {"requested": "claude-fable-5-2", "applied": False, "fallback": "cli_default",
       "reason": "unexpected argument"}
    """
    model = str(spec.get("model_id") or "")
    started = time.time()
    res = run_cli(key, spec, prompt, prompt_file, timeout, cwd,
                  cancel_event=cancel_event, on_spawn=on_spawn, on_exit=on_exit, on_chunk=on_chunk,
                  stall_after_s=stall_after_s)
    res["model"] = {"requested": model, "applied": bool(model),
                    "source": model_env_source(spec)}
    if not model:
        return res
    if key == "codex":
        rejected, reason = model_rejection(res)
        if rejected:
            res["model"].update(applied=False, rejected=True, reason=reason)
        return res
    enabled = model_fallback_enabled() if model_fallback is None else bool(model_fallback)
    if not enabled:
        return res
    rejected, reason = model_rejection(res)
    if not rejected:
        return res

    # 이 PC 의 CLI 버전이 모델·플래그를 모른다 → 모델 인자만 빼고 한 번만 다시 돌린다.
    # 재시도에도 처음 호출에서 남은 시간만 준다(모델 폴백이 전체 timeout 을 두 번 받지 않게).
    remaining = max(1, int(timeout - (time.time() - started)))
    retry = run_cli(key, spec_without_model(spec), prompt, prompt_file, remaining, cwd,
                    cancel_event=cancel_event, on_spawn=on_spawn, on_exit=on_exit, on_chunk=on_chunk,
                    stall_after_s=stall_after_s)
    retry["model"] = {"requested": model, "applied": False, "fallback": "cli_default",
                      "reason": reason, "first_error": str(res.get("error") or "")[:300]}
    retry["seconds"] = round(float(res.get("seconds") or 0.0)
                             + float(retry.get("seconds") or 0.0), 1)
    if retry.get("status") == "ok":
        retry["model_note"] = (f"모델 {model} 이(가) 이 PC의 CLI에서 거부되어({reason}) "
                               "CLI 기본 모델로 실행했습니다. `--list-models` 로 사용 가능한 "
                               "모델을 확인하세요")
        retry["error"] = ""
    return retry


# ---------------------------------------------------------------- 회의록


def build_prompt(topic: str, files: list[Path], extra_context: list[str],
                 role: str = "", project: str = "", rules: str = "",
                 orchestration: bool = True) -> str:
    chunks = [build_header(topic, role=role, project=project, rules=rules,
                           orchestration=orchestration)]
    if extra_context:
        chunks.append("\n[참고 자료]")
        for name in extra_context:
            p = (REPO_ROOT / name) if not Path(name).is_absolute() else Path(name)
            if p.is_file():
                body = p.read_text(encoding="utf-8", errors="replace")
                chunks.append(f"\n--- {name} ---\n{body}")
            else:
                chunks.append(f"\n--- {name} ---\n(파일을 찾지 못했습니다)")
    for p in files:
        body = p.read_text(encoding="utf-8", errors="replace")
        chunks.append(f"\n--- {rel_or_abs(p)} ---\n{body}")
    chunks.append("\n이제 위 [안건]에 대한 검토 의견을 써 주세요.")
    return "\n".join(chunks)


def rel_or_abs(path: Path) -> str:
    """저장소 밖(다른 프로젝트) 경로도 안전하게 문자열로 만든다."""
    try:
        return path.relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return str(path)


def write_minutes(topic: str, results: list[dict], out_dir: Path, slug: str,
                  files: list[Path], model_note: str, *, create_parents: bool = True) -> Path:
    stamp = now_kst()
    out_dir.mkdir(parents=create_parents, exist_ok=True)
    ok = [r for r in results if r["status"] == "ok"]

    lines = [
        "---",
        f"date: {stamp:%Y-%m-%d}",
        "agent: mungchi",
        f"topic: {topic.strip()}",
        "status: draft",
        "sources:",
        "  - PC 로컬 CLI 4종 (codex exec·제미나이 agy(없으면 gemini) 는 표준입력 / claude -p / grok ACP agent stdio) — 오픈라우터 과금 0원",
        "  - 제미나이는 Antigravity CLI `agy` 스트림 JSON(2026-06-18 개인 계정 gemini CLI 지원 종료)",
    ]
    for p in files:
        lines.append(f"  - {rel_or_abs(p)}")
    lines += [
        "---",
        "",
        f"# {topic.strip()} — 로컬 4대장 회의록",
        "",
        f"- 일시: {stamp:%Y-%m-%d %H:%M} KST",
        f"- 참여: {', '.join(r['label'] for r in results)}",
        f"- 성공 {len(ok)} / 요청 {len(results)}",
        f"- 실행: `scripts/local_council.py` ({model_note})",
        "",
        "| CLI | 모델 | 상태 | 소요 | 글자 수 | 비고 |",
        "| --- | --- | --- | ---: | ---: | --- |",
    ]
    fallbacks = []
    for r in results:
        note = "" if r["status"] == "ok" else r["error"].replace("\n", " ")[:120]
        model = r.get("model") or {}
        requested = model.get("requested") or ""
        if not requested:
            model_cell = "(CLI 기본값)"
        elif model.get("rejected"):
            model_cell = f"{requested} (거부, 재시도 없음)"
        elif model.get("applied"):
            model_cell = f"`{requested}`"
        else:
            model_cell = f"`{requested}` → 기본값"
            fallbacks.append(f"{r['label']}: {requested} → CLI 기본값({model.get('reason') or '?'})")
        lines.append(f"| {r['label']} (`{r['key']}`) | {model_cell} | {r['status'].upper()} | {r['seconds']}s | "
                     f"{len(r['output'])} | {note} |")
    lines.append("")
    if fallbacks:
        lines += ["> 모델 폴백: " + " · ".join(fallbacks), ""]
    for i, r in enumerate(results, 1):
        lines += [f"## {i}. {r['label']} — {r['status']}", ""]
        if r["output"]:
            lines += [r["output"], ""]
        if r["error"]:
            lines += ["> 오류: " + r["error"].replace("\n", " "), ""]
    lines += [
        "## 뭉치 종합 (수동 작성)",
        "",
        "> 네 답변을 대조해 채택·수정·반박을 여기에 적는다. (AGENTS.md §1: 뭉치 의견은 자동 승인이 아니다)",
        "",
    ]
    body = "\n".join(lines)
    stem = f"{stamp:%Y-%m-%d}-mungchi-{slug}"
    ordinal = 1
    while True:
        suffix = "" if ordinal == 1 else f"-{ordinal:02d}"
        path = out_dir / f"{stem}{suffix}-council.md"
        try:
            stream = path.open("x", encoding="utf-8")
        except FileExistsError:
            ordinal += 1
            continue
        try:
            with stream:
                stream.write(body)
        except OSError:
            path.unlink(missing_ok=True)
            raise
        return path


# ---------------------------------------------------------------- Slack


def post_slack(token: str, channel: str, text: str, thread_ts: str | None) -> tuple[bool, str]:
    payload = {"channel": channel, "text": text}
    if thread_ts:
        payload["thread_ts"] = thread_ts
    req = urllib.request.Request(
        "https://slack.com/api/chat.postMessage",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=utf-8"},
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        return bool(body.get("ok")), body.get("error", "")
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        return False, str(exc)


# ---------------------------------------------------------------- main


def _disp_width(text: str) -> int:
    """콘솔 폭 — 한글·전각 문자는 두 칸으로 센다."""
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in str(text))


def _pad(text: str, width: int) -> str:
    text = str(text)
    return text + " " * max(0, width - _disp_width(text))


def do_check(presets: dict[str, dict], strict: bool) -> int:
    print("\n[PC 로컬 CLI 점검]\n")
    print(f"{_pad('CLI', 10)}{_pad('상태', 8)}{_pad('바이너리', 12)}{_pad('경로', 44)}버전")
    print("-" * 112)
    missing = []
    for key in ORDER:
        spec = presets[key]
        info = probe_cli(spec)
        state = "OK" if info["installed"] else "없음"
        if not info["installed"]:
            missing.append(key)
        print(f"{_pad(key, 10)}{_pad(state, 8)}{_pad(info['binary'], 12)}"
              f"{_pad(info['path'] or '-', 44)}{info['version'] or '-'}")
        if info["using_fallback"]:
            print(f"{_pad('', 18)}└ '{spec['cmd'][0]}' 가 없어 '{info['binary']}' 로 대체합니다.")
        model_note = info.get("model") or "(CLI 기본값)"
        if str(info.get("model_source") or "").startswith("env:"):
            model_note += f" · {info['model_source']}"
        print(f"{_pad('', 18)}└ 모델: {model_note}  (`--list-models` 로 목록, `--verify-models` 로 확인)")
        exec_flags = exec_permission_summary().get(key) or []
        print(f"{_pad('', 18)}└ /exec 실행권한: "
              + (" ".join(exec_flags) if exec_flags else "(없음 — 회의와 같은 권한)"))
    print()
    if missing:
        print(f"[!] 없는 CLI: {', '.join(missing)} — 설치/로그인 후 다시 --check")
        print("    (코덱스·클로드는 터미널에서 한 번 로그인하면 로컬 과금 없이 돈다)")
        return 1 if strict else 0
    print("[OK] 네 CLI 모두 준비됐습니다. 이제 --topic 으로 회의를 돌릴 수 있습니다.")
    return 0


# 모델 목록을 무과금으로 보여 주는 CLI별 명령(공식 문서 기준). codex 는 모델을 호출하지 않는다.
MODEL_LIST_COMMANDS = {
    "codex": ["debug", "models"],     # JSON 카탈로그(현재 로그인 기준, 무료)
    "gemini": ["models"],              # agy models — slug · 표시명
    "grok": ["models"],                # grok models — 계정이 쓸 수 있는 ID
}
CLAUDE_MODEL_HINT = (
    "claude: 모델 목록 명령이 없습니다(``claude --help`` 에도 안 나옴). 공식 지원 ID — "
    "claude-fable-5-2(최상위) · claude-opus-5-5 · claude-sonnet-5-5 · claude-haiku-5-5, "
    "별칭 fable · opus · sonnet · haiku. 현재 세션 모델은 대화 중 `/status` 로 확인합니다.")


def list_models(presets: dict[str, dict], timeout: int = 60) -> int:
    """각 CLI 가 아는 모델 목록을 출력하고, 고정 모델이 있는지 대조한다(무과금)."""
    failed = 0
    for key in ORDER:
        spec = presets[key]
        eff, binary = effective_spec(spec)
        if key == "claude":
            print(f"\n[claude] {CLAUDE_MODEL_HINT}")
            print(f"  → 고정 모델: {eff.get('model_id') or '(CLI 기본값)'}")
            continue
        if key not in MODEL_LIST_COMMANDS:
            print(f"\n[{key}] 모델 목록 명령을 모릅니다 — 건너뜁니다.")
            continue
        if key == "gemini" and binary != "agy":
            print("\n[gemini] agy 가 없어 목록을 조회하지 않습니다(gemini CLI 에는 `models` 가 없습니다).")
            continue
        exe = shutil.which(binary)
        if not exe:
            print(f"\n[{key}] '{binary}' 가 없어 건너뜁니다.")
            continue
        argv = [exe] + MODEL_LIST_COMMANDS[key]
        if os.name == "nt" and exe.lower().endswith((".cmd", ".bat")):
            argv = ["cmd", "/c"] + argv
        print(f"\n[{key}] {' '.join([binary] + MODEL_LIST_COMMANDS[key])}")
        try:
            out = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                                 errors="replace", timeout=timeout,
                                 stdin=subprocess.DEVNULL, cwd=str(REPO_ROOT))
        except Exception as exc:  # noqa: BLE001 - 목록은 참고용, 실패해도 계속
            print(f"  실패: {type(exc).__name__}: {exc}")
            failed += 1
            continue
        body = ((out.stdout or "") + (out.stderr or "")).strip()
        print("\n".join("  " + line for line in body.splitlines()[:40]) or "  (출력 없음)")
        current = str(eff.get("model_id") or "")
        if not current:
            continue
        if current in body:
            print(f"  → 고정 모델 {current} 확인됨")
        else:
            print(f"  → 고정 모델 {current} 이 목록에 안 보입니다. "
                  f"`COUNCIL_{key.upper()}_MODEL` 또는 council.config.json 의 cmd 로 바꾸세요.")
    return 1 if failed else 0


def verify_models(presets: dict[str, dict], timeout: int = 180,
                  only: list[str] | None = None) -> int:
    """각 CLI 에 고정 모델을 실제로 붙여 아주 짧은 호출 1회씩 돌려 본다.

    폴백을 끈 상태(model_fallback=False)로 돌리므로 "이 모델이 이 PC에서 실제로 붙는가"를
    정직하게 본다. 실패하면 --list-models 로 바꿀 모델 ID 를 찾는다.
    """
    keys = [key for key in ORDER if not only or key in only]
    good = 0
    prompt = "딱 한 글자 OK 만 답하세요."
    for key in keys:
        spec = presets[key]
        res = run_one(key, spec, prompt, "", timeout, cwd=REPO_ROOT, model_fallback=False)
        model = (res.get("model") or {}).get("requested") or "(CLI 기본값)"
        flag = "OK" if res.get("status") == "ok" else str(res.get("status")).upper()
        if res.get("status") == "ok":
            good += 1
        detail = "" if res.get("status") == "ok" else " · " + str(res.get("error") or "")[:200]
        print(f"  {key:<7}{flag:<9}{res.get('seconds', 0):>6.1f}s  모델 {model}{detail}")
    print(f"\n[모델 확인] {good}/{len(keys)} 성공")
    return 0 if good == len(keys) else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="PC 로컬 4대장 CLI(코덱스·클로드·제미나이·그록)로 무과금 회의록을 만든다.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="예) python scripts/local_council.py --check\n"
               "    python scripts/local_council.py --topic \"Lv.1 001~003 프롬프트 검수\" --context AGENTS.md",
    )
    ap.add_argument("--check", action="store_true", help="네 CLI 설치·버전·고정 모델만 점검하고 끝낸다")
    ap.add_argument("--strict", action="store_true", help="--check 에서 하나라도 없으면 종료코드 1")
    ap.add_argument("--list-models", action="store_true",
                    help="각 CLI 가 아는 모델 목록을 보여 주고 고정 모델과 대조한다(무과금)")
    ap.add_argument("--verify-models", action="store_true",
                    help="고정 모델을 실제로 붙여 아주 짧은 호출 1회씩 돌려 본다(폴백 없이)")
    ap.add_argument("--no-orchestration", action="store_true",
                    help="프롬프트 머리말에서 [운영 원칙](지휘자-직원 분리) 블록을 뺀다")
    ap.add_argument("--topic", help="회의 안건(한 줄)")
    ap.add_argument("--file", action="append", default=[], help="안건에 첨부할 파일 경로(여러 번 사용 가능)")
    ap.add_argument("--context", action="append", default=[], help="참고 자료로 넣을 파일(예: AGENTS.md)")
    ap.add_argument("--only", help="일부 CLI만 실행: codex,claude,gemini,grok")
    ap.add_argument("--timeout", type=int, help="CLI 한 개당 제한 시간(초). 기본은 프리셋 값")
    ap.add_argument("--slug", help="회의록 파일명 슬러그(기본: 안건에서 생성)")
    ap.add_argument("--out-dir", default="docs/01-meeting-notes", help="회의록 저장 폴더")
    ap.add_argument("--config", help="프리셋 오버라이드 JSON 경로")
    ap.add_argument("--print-config", action="store_true", help="현재 프리셋을 JSON으로 출력하고 끝낸다")
    ap.add_argument("--dry-run", action="store_true", help="실행 없이 명령·프롬프트 길이만 확인")
    ap.add_argument("--slack", action="store_true", help="SLACK_BOT_TOKEN 이 있으면 요약을 슬랙에 게시")
    ap.add_argument("--channel", default=SLACK_DEFAULT_CHANNEL, help="슬랙 채널 ID(기본: #kdp-coloring-council)")
    ap.add_argument("--thread", help="슬랙 스레드 ts 에 답글로 게시")
    ap.add_argument("--pr-url", help="슬랙 요약에 함께 넣을 PR 주소")
    args = ap.parse_args(argv)

    presets = load_config(args)

    if args.print_config:
        print(json.dumps({k: presets[k] for k in ORDER}, ensure_ascii=False, indent=2))
        return 0

    if args.check:
        return do_check(presets, args.strict)

    if args.list_models:
        return list_models(presets)

    if args.verify_models:
        keys = None
        if args.only:
            keys = [k.strip() for k in args.only.split(",") if k.strip()]
        return verify_models(presets, timeout=args.timeout or 180, only=keys)

    if not args.topic:
        ap.error("--topic 이 필요합니다. (설치 점검만 하려면 --check)")

    keys = ORDER
    if args.only:
        keys = [k.strip() for k in args.only.split(",") if k.strip()]
        unknown = [k for k in keys if k not in presets]
        if unknown:
            ap.error(f"모르는 CLI: {', '.join(unknown)} (가능: {', '.join(ORDER)})")

    files = []
    for f in args.file:
        p = (REPO_ROOT / f) if not Path(f).is_absolute() else Path(f)
        if not p.is_file():
            ap.error(f"파일이 없습니다: {f}")
        files.append(p)

    prompt = build_prompt(args.topic, files, args.context,
                          orchestration=not args.no_orchestration)
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as fh:
        fh.write(prompt)
        prompt_file = fh.name

    print(f"[안건] {args.topic}")
    print(f"[프롬프트] {len(prompt):,}자 · 참여 {', '.join(keys)}")

    if args.dry_run:
        for key in keys:
            spec = presets[key]
            eff, binary = effective_spec(spec)
            exe = shutil.which(binary) or "(없음)"
            print(f"  {key:<7} {binary:<7} → {exe}")
            print(f"          {' '.join(eff['cmd'])[:160]}")
            model_note = eff.get("model_id") or "(CLI 기본값)"
            if eff.get("model_env"):
                model_note += f" · 변경: {eff['model_env']} 또는 council.config.json"
            print(f"          모델: {model_note}")
            if eff.get("fallback_of"):
                print(f"          '{eff['fallback_of']}' 가 없어 {binary} 로 폴백합니다.")
            if eff.get("input_format") == STREAM_JSON:
                print("          stdin: stream-json 1줄(프롬프트 원문 그대로 — 길이·줄바꿈 제한 없음)")
            if eff.get("protocol") == ACP_STDIO:
                print("          protocol: ACP JSON-RPC stdio — "
                      "initialize → authenticate(cached_token) → session/new → session/prompt")
            if eff.get("protocol") == ACP_STDIO and eff.get("isolated_home"):
                source = grok_source_home()
                has_auth = (source / "auth.json").is_file()
                user_home = (os.environ.get(GROK_HOME_ENV) or "").strip()
                if user_home:
                    note = f"GROK_HOME 직접 지정({user_home}) — 격리 안 함"
                elif has_auth:
                    note = f"{source} 의 auth.json 만 복사한 임시 GROK_HOME — MCP·플러그인·훅 제외"
                else:
                    note = f"{source} 에 auth.json 없음 — 기본 GROK_HOME 으로 진행"
                print(f"          grok home: {note}")
            extra = eff.get("env") or {}
            if extra:
                pairs = ", ".join("%s=%s" % (k, v) for k, v in extra.items())
                print(f"          env: {pairs}")
        print(f"[dry-run] 실제 호출은 하지 않았습니다. 프롬프트 임시 파일: {prompt_file}")
        return 0

    t0 = time.time()
    results = []
    with ThreadPoolExecutor(max_workers=len(keys)) as pool:
        futures = {
            pool.submit(run_one, key, presets[key], prompt, prompt_file,
                        args.timeout or int(presets[key].get("timeout", 900))): key
            for key in keys
        }
        for fut, key in futures.items():
            res = fut.result()
            results.append(res)
            flag = "OK" if res["status"] == "ok" else res["status"].upper()
            print(f"  {res['key']:<7}{flag:<9}{res['seconds']:>6.1f}s  {len(res['output']):>6,}자  {res['label']}")
    results.sort(key=lambda r: ORDER.index(r["key"]) if r["key"] in ORDER else 99)

    total = round(time.time() - t0, 1)
    model_note = "PC 로컬 CLI, API 과금 없음"
    out_dir = Path(args.out_dir) if Path(args.out_dir).is_absolute() else REPO_ROOT / args.out_dir
    path = write_minutes(args.topic, results, out_dir, args.slug or slugify(args.topic), files, model_note)
    print(f"\n[회의록] {path.relative_to(REPO_ROOT) if path.is_relative_to(REPO_ROOT) else path}")
    print(f"[완료] {total}초 · 성공 {sum(1 for r in results if r['status'] == 'ok')}/{len(results)}")

    if args.slack:
        token = os.environ.get("SLACK_BOT_TOKEN", "")
        if not token:
            print("[slack] SLACK_BOT_TOKEN 이 없어 건너뜁니다.")
        else:
            ok = [r["label"] for r in results if r["status"] == "ok"]
            text = (f"*[로컬 4대장 회의]* {args.topic}\n"
                    f"· 성공 {len(ok)}/{len(results)}: {', '.join(ok) or '-'}\n"
                    f"· 회의록: `{path.relative_to(REPO_ROOT) if path.is_relative_to(REPO_ROOT) else path}`"
                    + (f"\n· PR: {args.pr_url}" if args.pr_url else ""))
            sent, err = post_slack(token, args.channel, text, args.thread)
            print("[slack] 게시 완료" if sent else f"[slack] 게시 실패: {err}")

    try:
        os.unlink(prompt_file)
    except OSError:
        pass
    return 0 if any(r["status"] == "ok" for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
