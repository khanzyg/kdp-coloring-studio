# Context7 MCP — 개발·감사 세션에만 붙이는 절차

> 2026-12-06 실측: `@upstash/context7-mcp` **v4.9.5**(MIT, npm), Node.js **20.18.1 이상** 필요.
> 회의를 도는 `local_council.py` 의 4대장 CLI 에는 **붙이지 않는다**(읽기 전용·기동 오버헤드).
> 개발·감사 세션에서만 쓴다. 무료, API 키는 선택(레이트 리밋 완화·비공개 문서).

## 1. Claude Code

```bat
claude mcp add --scope user context7 -- npx -y @upstash/context7-mcp
```

- API 키를 쓰면: `... -- npx -y @upstash/context7-mcp --api-key YOUR_API_KEY`
- 키 없이 OAuth 로 붙이려면(권장, 최신 방식): `npx ctx7 setup --claude`
- 확인: `claude mcp list` → `context7 … connected`
- 원격(키 방식): `claude mcp add --scope user --header "Authorization: Bearer YOUR_API_KEY" --transport http context7 https://mcp.context7.com/mcp`

## 2. OpenAI Codex CLI

```bat
codex mcp add context7 -- npx -y @upstash/context7-mcp
```

또는 `~/.codex/config.toml`:

```toml
[mcp_servers.context7]
command = "npx"
args = ["-y", "@upstash/context7-mcp"]
startup_timeout_sec = 20
```

- Windows 에서 `not found program` / `request timed out` 이 나면 `startup_timeout_sec = 40` 으로 올리고,
  `command` 를 **npx.cmd 절대 경로**로 바꾼다.
- 확인: `codex mcp list`
- OAuth 방식: `npx ctx7 setup --codex` (또는 `codex plugin marketplace add upstash/context7` → `codex plugin add context7@context7-marketplace`)

## 3. 무료 조건 정리

| 항목 | 값 |
|---|---|
| 패키지 | `@upstash/context7-mcp` v4.9.5 (MIT) |
| Node | >= 20.18.1 |
| 키 | 선택 (없어도 동작, 레이트 리밋 낮음) |
| 원격 엔드포인트 | `https://mcp.context7.com/mcp` |
| 도구 | `resolve-library-id`, `query-docs` |

## 4. 이 저장소에서 쓰는 자리

- 라이브러리 API·옵션이 기억과 다를 수 있는 작업: Electron `BrowserWindow`·`Tray` 옵션, WAAPI `Animation.finished`, GSAP 타임라인.
- 코드 감사 도구는 저장소 규칙대로 **표준 라이브러리 우선**이며, ruff/bandit/pyright 는 PC에 설치돼 있을 때만 쓴다:
  ```bat
  python -m pip install --user ruff bandit
  python -m ruff check scripts
  python -m bandit -r scripts -ll
  ```
