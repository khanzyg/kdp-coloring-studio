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
| 그록 CLI | `grok --version` | `npm i -g @xai-official/grok` (macOS/Linux는 `curl -fsSL https://x.ai/cli/install.sh \| bash`) → `grok` 로그인 |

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

### 그록이 0자로 멈출 때 (외부 스킬·훅 로딩)

PC의 Claude/Cursor 호환 디렉토리에 400여 개 스킬·`plugin/ecc` 훅이 깔려 있으면 grok이 매 호출마다 그걸 스캔하느라 `-p` 헤드리스가 480초를 넘춨도 0자로 끝났다(2026-12-04 확인). `scripts/local_council.py`의 grok 프리셋은 **회의 실행에서만** 공식 스캐너 4종(`GROK_CLAUDE_SKILLS_ENABLED`·`GROK_CLAUDE_HOOKS_ENABLED`·`GROK_CURSOR_SKILLS_ENABLED`·`GROK_CURSOR_HOOKS_ENABLED`)을 `0`으로 끈다. 모델·추론 강도(`Grok 4.7 (high)`)는 낮추지 않았다.
- `[확인]` 변수 이름·기본값은 공식 설정 문서의 "Cursor / Claude compatibility scanners" 표와 일치.
- `[확인]` `--dry-run`의 `env:` 줄에 다섯 변수가 다 보이고, 더미 grok 테스트로 실행 환경까지 전달되는 것을 고정.
- `확인 필요` 실제 PC에서 400여 개 스킬이 실제로 줄어드는지(응답 시간·`available_commands` 수) — 첫 회의 뒤 확인.

- 슬랙에 요약을 자동 게시하려면 환경변수만 넣으면 된다:

```bash
# macOS/Linux
export SLACK_BOT_TOKEN=xoxb-...
# Windows PowerShell
$env:SLACK_BOT_TOKEN="xoxb-..."
python scripts/local_council.py --topic "..." --slack --thread 1796017892.371109
```

## 명령어가 다를 때 (PC마다 다름)

CLI 옵션이 버전에 따라 바뀌면 저장소 루트에 `council.config.json`을 만들고 한 줄만 덮어쓴다.

```json
{
  "claude": { "cmd": ["claude", "-p", "{prompt}", "--output-format", "text"], "timeout": 900 }
}
```

- `{prompt}` = 완성된 프롬프트, `{prompt_file}` = 프롬프트 임시 파일 경로, `{repo}` = 저장소 루트.
- 지금 설정을 그대로 보고 싶으면 `python scripts/local_council.py --print-config`.

## 자주 나는 오류

| 증상 | 원인 / 해결 |
| --- | --- |
| `codex` 가 `Not inside a trusted directory` | 기본 프리셋이 `--skip-git-repo-check`를 넣어 둔다. 저장소 안에서 실행하면 그대로 통과. |
| `claude: command not found` (Windows) | npm 전역 설치 경로가 PATH에 없음 → 새 터미널을 열거나 `npm config get prefix` 경로를 PATH에 추가. 스크립트는 `.cmd`를 `cmd /c`로 감싸 실행한다. |
| 답변이 비어 있음(`EMPTY`) | 그 CLI가 로그인 안 됐거나 모델 쿼터 소진. 터미널에서 `claude -p "테스트"`처럼 직접 한 번 확인. |
| `Pillow 와 numpy 가 필요합니다` | `python -m pip install Pillow numpy` |
| 그록이 480초를 넘게 0자로 멈춤 | 외부 스킬·훅 스캔 때문. 프리셋이 스캐너 4종을 0으로 끈다(사용자가 `council.config.json`에 `env`를 적으면 그 값이 이긴다). |
| 검수 시간이 길다 | Lv.3(4500×6150)은 장당 10초 안팎 걸린다. 정상. |
| `! 레벨을 알 수 없습니다` | 파일명에 `lv1`·`lv2`·`lv3`이 없거나 `samples/pilot/lvN/` 밖에 있음 → 폴더에 넣거나 `--level Lv.2`로 지정. |

## 확인한 것 / 확인 필요

- `[확인]` 두 스크립트 모두 저장소 안에서 `python3 -m py_compile` 통과, 더미 CLI 4종으로 병렬 실행·회의록 저장·타임아웃·누락 처리 확인.
- `[확인]` `inspect_samples.py`의 구역 계수는 같은 이미지에서 OpenCV `connectedComponentsWithStats`(4-연결)와 성분 수·면적이 일치.
- `확인 필요` 실제 PC의 CLI 버전별 출력 형식(특히 그록 `--output-format plain`) — `--dry-run`으로 먼저 확인하고, 다르면 `council.config.json`으로 고친다.
- `확인 필요` 슬랙 봇 토큰은 저장소에 넣지 않는다. 환경변수로만 넣는다(AGENTS.md §5-4).

## 다음 사람이 할 일

1. PC에서 ② `--check`가 네 개 다 `OK`인지 확인.
2. ③ 9장 생성 → `inspect_samples.py` → FAIL 장면만 재생성.
3. 9장 PASS 후 `scripts/build_kdp_pdf.py`로 시험 조판(§8-2 레이아웃).
