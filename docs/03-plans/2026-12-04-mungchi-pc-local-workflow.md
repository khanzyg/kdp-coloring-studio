---
date: 2026-12-04
agent: mungchi
topic: PC 4대장(코덱스·클로드·제미나이·그록) 무과금 작업 가이드
status: proposed
sources:
  - scripts/local_council.py
  - scripts/inspect_samples.py
  - docs/03-plans/2026-12-04-mungchi-pilot-9-prompts.md
---

## 결론 (3줄 이내)

1. PC에 이미 설치된 4대장 CLI와 파이썬만 있으면 **오픈라우터·이미지 API 과금 0원**으로 회의·도안 생성·자동검수를 돌릴 수 있다.
2. 순서는 **① 코드 받기 → ② `--check`로 네 CLI 확인 → ③ 9장 뽑고 `inspect_samples.py`로 검수**, 세 단계다.
3. 회의는 `local_council.py --topic "..."` 한 줄로 돌고, 회의록은 `docs/01-meeting-notes/`에 자동으로 쌓인다.

---

## 0. 준비 (한 번만)

| 필요한 것 | 확인 명령 | 없을 때 |
| --- | --- | --- |
| git | `git --version` | https://git-scm.com/downloads |
| Python 3.9+ | `python --version` | https://www.python.org/downloads/ (설치 시 "Add Python to PATH" 체크) |
| Pillow · numpy | `python -c "import PIL, numpy"` | `python -m pip install Pillow numpy` |
| 코덱스 CLI | `codex --version` | `npm i -g @openai/codex` → 터미널에서 `codex` 한 번 로그인 |
| 클로드 CLI | `claude --version` | `npm i -g @anthropic-ai/claude-code` → `claude` 로그인 |
| 제미나이 CLI | `agy --version` (없으면 `gemini --version`) | Antigravity CLI 설치 → 터미널에서 `agy` 한 번 실행해 구글 로그인 |
| 그록 CLI | `grok --version` | `npm i -g @xai-official/grok` (macOS/Linux는 `curl -fsSL https://x.ai/cli/install.sh \| bash`) → `grok` 로그인(회의는 이 로그인을 `cached_token`으로 써서 0원) |

> 네 CLI는 **이미 갖고 있는 구독/로그인**을 그대로 쓴다. 그래서 토큰 과금이 새로 생기지 않는다.
> 제미나이는 2026-06-18 부로 개인 계정 `gemini` CLI 지원이 끝나 **Antigravity CLI(`agy`)** 를 쓴다.
> `agy` 가 있으면 `agy`(스트림 JSON), 없으면 예전 `gemini` 로 자동 폴백한다.
> 오픈라우터 키도, 이미지 API 키도 이 두 스크립트에는 쓰지 않는다.

## ① 코드 받기 (한 줄)

PR을 병합하기 전에 먼저 확인할 때:

```bash
git fetch origin && git checkout mungchi/pc-local-council
```

PR이 병합된 뒤에는:

```bash
git switch main && git pull
```

## ② 네 CLI가 준비됐는지 확인 (한 줄)

```bash
python scripts/local_council.py --check
```

```
CLI       상태    바이너리    경로                                        버전
codex     OK      codex       C:\Users\...\codex.cmd                      codex-cli 0.172.0
claude    OK      claude      C:\Users\...\claude.cmd                     2.1.310
gemini    OK      agy         C:\Users\...\agy.exe                        antigravity 1.5.7
grok      OK      grok        C:\Users\...\grok.exe                       grok 1.0.100
```

하나라도 `없음`이면 그 CLI만 설치·로그인하고 다시 `--check`. 네 개 다 `OK`면 다음 단계로.

## ③ 9장 뽑고 자동검수 (두 줄)

1. `docs/03-plans/2026-12-04-mungchi-pilot-9-prompts.md`의 프롬프트 9개를 원하는 모델(ChatGPT·Gemini 등)에 붙여넣고, 결과를 아래 이름으로 저장한다.

```
samples/pilot/lv1/001-morning-espresso-bar-corner.png
samples/pilot/lv1/002-sunny-window-reading-nook.png
samples/pilot/lv1/003-sleeping-cat-on-armchair.png
samples/pilot/lv2/001-classic-mason-jar-moss.png
samples/pilot/lv2/002-bell-cloche-fern-sanctuary.png
samples/pilot/lv2/003-apothecary-bottle-mini-garden.png
samples/pilot/lv3/001-wrought-iron-conservatory-door-crop.png
samples/pilot/lv3/002-monstera-leaf-vein-macro-study.png
samples/pilot/lv3/003-victorian-encaustic-floor-tile-corner.png
```

2. 검수한다.

```bash
python scripts/inspect_samples.py
```

```
파일                     Lv     px        ppi  구역  최소mm2  흰폭mm  밀도  안정%  판정
001-morning-espresso...  Lv.1   2250x2325 300    44    52.1    5.6    1.8   0.00  PASS
...
[리포트] output/inspection.json  ·  output/inspection.md
[요약] PASS 6 / 9
```

- 판정이 `FAIL`이면 괄호 안 코드를 본다: `P11`(구역이 너무 작음)·`P12`(흰 폭 부족)·`P13`(구역 수 초과/부족)·`P22`(임계값에 민감 = 선이 흐림) → **같은 프롬프트로 재생성**. `P05`(해상도 낮음)·`P09`(회색/유색)는 그 모델로는 안 되는 것이니 다른 모델·다른 설정으로.
- 리포트는 `output/inspection.md`에 표로 남는다(깃에 안 올라감).

---

## 곁다리: 회의 돌리기 (필요할 때)

```bash
# 4대장에게 같은 안건을 병렬로 물어보고 회의록 저장
python scripts/local_council.py --topic "Lv.1 001~003 프롬프트 검수" --context AGENTS.md

# 참고 파일을 붙이고, 일부만
python scripts/local_council.py --topic "2권 표지 카피" --file docs/03-plans/x.md --only claude,grok

# 실제 호출 없이 어떤 명령이 나갈지만 확인
python scripts/local_council.py --topic "..." --dry-run
```

- 결과: `docs/01-meeting-notes/YYYY-MM-DD-mungchi-<슬러그>-council.md` (네 답변 + 상태표 + 종합 칸).
- 실패한 CLI는 회의록에 `TIMEOUT`·`ERROR`·`MISSING`으로 남고 나머지는 그대로 저장된다.

### 그록은 ACP(agent stdio)로 돈다

Windows `grok 1.0.100`에서 `-p`·`--prompt-file` 헤드리스가 480초를 넘기고도 0자로 멈춰서(2026-12-04 확인), 그록은 공식 ACP(Agent Client Protocol) 모드로 바꿨다.

```
grok --no-auto-update agent --always-approve --model grok-4.7 --reasoning-effort high stdio
```

`--no-auto-update` 는 루트 플래그라 `agent` 앞에 와야 한다. 뒤에 두면 `unexpected argument '--no-auto-update' found`(exit code 2)로 바로 죽는다(PC 실측). 모델·추론 강도는 `--model grok-4.7 --reasoning-effort high` 로 사용자 설정(Grok 4.7 high)을 그대로 명시해 고정한다 — `cached_token` 0원 구독으로 2.7초 만에 붙은 명령어 그대로다(2026-12-04 PC 실측).

`scripts/local_council.py`가 이 프로세스의 stdin/stdout으로 JSON-RPC를 한 줄씩 주고받는다.

| 단계 | 요청 | 하는 일 |
| --- | --- | --- |
| 1 | `initialize` | `protocolVersion: 1`, `clientCapabilities`(파일 읽기·쓰기, 터미널) |
| 2 | `authenticate` | `methodId: "cached_token"` — 이미 로그인한 **0원 구독**을 쓴다(과금되는 `XAI_API_KEY` 경로는 쓰지 않음) |
| 3 | `session/new` | `cwd`=작업 폴더, `mcpServers: []`, `_meta.yoloMode: true` → `sessionId` |
| 4 | `session/prompt` | 프롬프트 원문을 `[{type: "text", text: …}]`로 보내고, `session/update`의 `agent_message_chunk` 조각을 이어 붙여 답을 만든다 |

- 프롬프트가 명령줄이 아니라 JSON으로 가므로 윈도우 8,191자 제한·줄바꿈 재해석 문제가 없다.
- 어느 단계에서 멈췄는지 오류에 `step=initialize`·`step=session/prompt`처럼 남고, `stderr` 마지막 줄들도 함께 남는다.
- `cached_token`이 없으면(로그인 전) `grok login` 안내가 나온다.
- 끝나면 stdin을 닫고 프로세스를 정리해 좀비가 남지 않는다.

외부 스킬·훅 스캐너 4종(`GROK_CLAUDE_SKILLS_ENABLED`·`GROK_CLAUDE_HOOKS_ENABLED`·`GROK_CURSOR_SKILLS_ENABLED`·`GROK_CURSOR_HOOKS_ENABLED`)은 회의 실행에서 그대로 `0`이다. 모델·추론 강도는 `--model grok-4.7 --reasoning-effort high` 로 명시해 `Grok 4.7 (high)` 를 그대로 유지한다.

#### 격리 `GROK_HOME` — MCP·플러그인·훅 원천 차단

PC의 `~/.grok` 에는 MCP 서버(`mcp.json` 등)·플러그인·훅이 깔려 있다. 그록은 세션을 열 때 MCP 서버를 초기화하는데, MCP 하나가 OAuth 를 요구하며 죽으면 `stderr: ERROR worker quit with fatal: Transport channel closed, when AuthRequired("https://…/mcp")` 로 `session/prompt` 가 242초 타임아웃까지 멈춘다(2026-12-04 PC 실측). 같은 PC에서 **훅·플러그인·MCP 가 0개인 임시 프로필 + 기존 구독 로그인(`auth.json`)만 재사용**했을 때는 `2.76초` 만에 답이 왔다.

그래서 `scripts/local_council.py` 는 그록을 띄울 때:

- 사용자가 `GROK_HOME` 을 직접 넘기지 않았다면 원본(`GROK_HOME` 또는 `~/.grok`)에서 `auth.json` **하나만** 임시 디렉터리로 복사하고, 그 디렉터리를 `GROK_HOME` 으로 준다.
- `mcp`·`plugins`·`hooks`·`config.toml`·`skills` 는 **절대 복사하지 않는다**(화이트리스트에 없으면 복사 안 함 + 금지 목록은 이중 차단).
- 회의가 끝나면 `finally` 로 임시 디렉터리를 지운다. 사용자의 `~/.grok` 은 읽기만 하고 수정·삭제하지 않는다.
- `auth.json` 이 없으면(Windows 자격 증명 관리자 등 다른 저장소를 쓰는 경우) 실패시키지 않고 예전처럼 기본 `GROK_HOME` 으로 진행한다.
- `--dry-run` 에 `grok home: … auth.json 만 복사한 임시 GROK_HOME — MCP·플러그인·훅 제외` 줄이 보인다.
- `[확인]` 가짜 `grok` ACP 서버로 initialize→authenticate→session/new→session/prompt 왕복, 조각 합치기, `cached_token` 없음 안내, 단계별 타임아웃(`step=`+`stderr`)을 테스트로 고정(`scripts/test_local_council.py`).
- `[확인]` 가짜 `~/.grok`(auth.json + mcp.json·plugins·hooks·config.toml·skills)으로 바꾼 `HOME` 에서 실행 프로세스의 `GROK_HOME` 이 임시 디렉터리이고 그 안에 `auth.json` 만 있으며, 원본 `~/.grok` 은 그대로인 것을 테스트로 고정.
- `[확인]` `--dry-run`에 `protocol: ACP JSON-RPC stdio — initialize → authenticate(cached_token) → …` 줄이 보인다.
- `확인 필요` 실제 PC의 `grok 1.0.100`이 `initialize.authMethods`에 `cached_token`을 내려 주는지 — 첫 실행에서 `--check`가 아니라 실제 회의 1회로 확인한다(안 나오면 로그인 안내가 뜬다).

- 슬랙에 요약을 자동 게시하려면 환경변수만 넣으면 된다:

```bash
# macOS/Linux
export SLACK_BOT_TOKEN=xoxb-...
# Windows PowerShell
$env:SLACK_BOT_TOKEN="xoxb-..."
python scripts/local_council.py --topic "..." --slack --thread 1796017892.371109
```

## 간부 최상위 모델 고정 (2026-12-05)

회장이 12-03에 정한 "간부 회의는 각 AI 최상위 모델" 원칙이 그록에만 적용돼 있고 코덱스·클로드·제미나이는 CLI 기본값으로 떨어지던 것을 네 CLI 모두로 넓혔다. 결정서: [2026-12-05-president-pc-office-top-model-orchestration.md](../04-decisions/2026-12-05-president-pc-office-top-model-orchestration.md).

| AI | 고정 모델 | 프리셋 명령 | 목록 확인 |
| --- | --- | --- | --- |
| 코덱스 | `gpt-6.2-astra` | `codex exec --model gpt-6.2-astra -c model_reasoning_effort="high" --skip-git-repo-check --sandbox read-only -` | `codex debug models` (0.166.0+) |
| 클로드 | `claude-fable-5-2` | `claude -p --model claude-fable-5-2 --output-format text` | Fable 은 v2.1.321+ |
| 제미나이 | `gemini-4-neon` | `agy --model gemini-4-neon --effort high --input-format stream-json --output-format stream-json` | `agy models` |
| 그록 | `grok-4.7` (high) | `grok --no-auto-update agent --always-approve --model grok-4.7 --reasoning-effort high stdio` | `grok models` |

### 모델을 바꿔야 할 때

우선순위는 **환경변수 > `council.config.json` 의 `cmd` > 프리셋 기본값**이다. `council.config.json` 에 직접 쓴 모델은 덮어쓰지 않는다.

```json
{
  "codex": { "cmd": ["codex", "exec", "--model", "gpt-6.2-sol", "--skip-git-repo-check", "--sandbox", "read-only", "-"], "prompt_stdin": true }
}
```

```bat
set COUNCIL_CODEX_MODEL=gpt-6.2-sol
set COUNCIL_CLAUDE_MODEL=claude-opus-5-5
```

### 모델이 거부될 때 (PC마다 CLI 버전이 다름)

PC의 CLI가 `--model` 이나 그 모델을 모르면 서버가 죽지 않도록 **모델 인자만 뺀 같은 명령으로 한 번만** 다시 돌린다(120초 안에 거부된 실패만). 결과에는 `model: {requested, applied:false, reason}` 이 남고, 회의록 표의 모델 칸이 `→ 기본값` 으로 바뀌며 `> 모델 폴백:` 줄이 붙는다. PC 화면 타임라인과 `/health` 의 `clis.<key>.model` 에도 보인다. 폴백을 끄려면 `COUNCIL_MODEL_FALLBACK=0`.

### 확인 명령

```bash
python scripts/local_council.py --check          # 설치·버전·고정 모델
python scripts/local_council.py --list-models    # codex debug models · agy models · grok models (무과금)
python scripts/local_council.py --verify-models  # 고정 모델로 아주 짧은 호출 1회씩 (폴백 없이)
python scripts/local_council.py --dry-run --topic "..."
```

### 오케스트레이션 원칙 (지휘자-직원 분리)

회의 프롬프트 머리말에 `[운영 원칙]` 블록이 자동으로 들어간다(`ORCHESTRATION_RULES`): 간부(최상위 모델)는 판단·설계·역할 배정까지만, 실제 파일 수정·반복 실행은 적정 하위 모델 직원(서브에이전트)에게 단일 책임으로. 빼려면 `--no-orchestration`. 같은 내용이 `AGENTS.md` §8 에 있다.

## 명령어가 다를 때 (PC마다 다름)

CLI 옵션이 버전에 따라 바뀌면 저장소 루트에 `council.config.json`을 만들고 한 줄만 덮어쓴다.

```json
{
  "claude": { "cmd": ["claude", "-p", "{prompt}", "--output-format", "text"], "timeout": 900 }
}
```

- `{prompt}` = 완성된 프롬프트, `{prompt_file}` = 프롬프트 임시 파일 경로, `{repo}` = 저장소 루트.
- 그록은 `"protocol": "acp_stdio"`라서 `cmd`를 덮어써도 JSON-RPC 대화로 돈다. ACP를 끄고 예전처럼 한 번에 끝나는 실행으로 돌리려면 그 항목에 `"protocol": ""`을 넣는다.
- 지금 설정을 그대로 보고 싶으면 `python scripts/local_council.py --print-config`.

## 자주 나는 오류

| 증상 | 원인 / 해결 |
| --- | --- |
| `codex` 가 `Not inside a trusted directory` | 기본 프리셋이 `--skip-git-repo-check`를 넣어 둔다. 저장소 안에서 실행하면 그대로 통과. |
| `claude: command not found` (Windows) | npm 전역 설치 경로가 PATH에 없음 → 새 터미널을 열거나 `npm config get prefix` 경로를 PATH에 추가. 스크립트는 `.cmd`를 `cmd /c`로 감싸 실행한다. |
| 답변이 비어 있음(`EMPTY`) | 그 CLI가 로그인 안 됐거나 모델 쿼터 소진. 터미널에서 `claude -p "테스트"`처럼 직접 한 번 확인. |
| `Pillow 와 numpy 가 필요합니다` | `python -m pip install Pillow numpy` |
| 그록이 480초를 넘게 0자로 멈춤 | 예전 `-p`/`--prompt-file` 헤드리스의 문제. 지금은 ACP(`grok agent … stdio`)로 돈다. 그래도 멈추면 오류의 `step=…`(initialize·authenticate·session/new·session/prompt)와 `stderr` 마지막 줄을 본다. 로그인 전이면 `grok login` 안내가 뜬다. |
| `stderr: … AuthRequired(…/mcp) · Transport channel closed` 로 `step=session/prompt` 멈춤 | `~/.grok` 의 MCP 서버가 OAuth 를 요구하며 죽은 것. 회의는 `auth.json` 만 복사한 격리 `GROK_HOME` 으로 돌아 이미 차단된다. 그래도 나오면 `GROK_HOME` 을 직접 지정했는지 확인한다(직접 지정하면 격리를 끈다). |
| 검수 시간이 길다 | Lv.3(4500×6150)은 장당 10초 안팎 걸린다. 정상. |
| `! 레벨을 알 수 없습니다` | 파일명에 `lv1`·`lv2`·`lv3`이 없거나 `samples/pilot/lvN/` 밖에 있음 → 폴더에 넣거나 `--level Lv.2`로 지정. |

## 확인한 것 / 확인 필요

- `[확인]` 두 스크립트 모두 저장소 안에서 `python3 -m py_compile` 통과, 더미 CLI 4종으로 병렬 실행·회의록 저장·타임아웃·누락 처리 확인.
- `[확인]` `inspect_samples.py`의 구역 계수는 같은 이미지에서 OpenCV `connectedComponentsWithStats`(4-연결)와 성분 수·면적이 일치.
- `확인 필요` 실제 PC의 CLI 버전별 출력 형식 — `--dry-run`으로 먼저 확인하고, 다르면 `council.config.json`으로 고친다(그록은 ACP라 출력이 한 번에 오지 않고 `session/update` 조각으로 온다).
- `확인 필요` 슬랙 봇 토큰은 저장소에 넣지 않는다. 환경변수로만 넣는다(AGENTS.md §5-4).

## 다음 사람이 할 일

1. PC에서 ② `--check`가 네 개 다 `OK`인지 확인.
2. ③ 9장 생성 → `inspect_samples.py` → FAIL 장면만 재생성.
3. 9장 PASS 후 `scripts/build_kdp_pdf.py`로 시험 조판(§8-2 레이아웃).
