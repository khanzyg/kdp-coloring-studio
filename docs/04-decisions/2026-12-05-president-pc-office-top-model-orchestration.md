---
date: 2026-12-05
agent: mungchi
topic: PC 오피스 간부 회의 최상위 모델 고정 + 지휘자·직원(오케스트레이션) 분리 원칙
status: decided
kind: decision
decides:
  - 네 CLI(코덱스·클로드·제미나이·그록)의 간부 회의 고정 모델과 플래그
  - 모델을 PC가 모를 때의 자동 폴백(한 번만, 사유 기록) 규칙
  - 회의 프롬프트·AGENTS.md에 들어가는 오케스트레이션 원칙
supersedes:
  - "local_council.py 그록 전용 모델 고정(2026-12-04) — 네 CLI 공통으로 확장"
sources:
  - scripts/local_council.py (TOP_MODEL_IDS·MODEL_ENV·run_one 폴백)
  - scripts/pc_office_server.py (/health clis.<key>.model · 작업 타임라인)
  - AGENTS.md §8
  - docs/03-plans/2026-12-04-mungchi-pc-local-workflow.md (CLI별 플래그·확인 명령)
  - https://learn.chatgpt.com/docs/cli/reference.md (codex -m/--model, debug models)
  - https://code.claude.com/docs/en/model-config (claude --model, fable alias, Fable 5.2 요구 버전)
  - https://antigravity.google/docs/cli/headless/ (agy --model·--effort, models)
  - https://docs.grok.com/build/cli/reference (grok -m/--model, --reasoning-effort, models)
---

# PC 오피스 간부 회의 — 최상위 모델 고정과 지휘자·직원 분리

## 결론 (3줄)

1. **간부 회의에 들어가는 네 AI는 각자의 최상위 모델로 `--model` 을 명시해 고정한다.** 코덱스 `gpt-6.2-astra` · 클로드 `claude-fable-5-2` · 제미나이 `gemini-4-neon`(+`--effort high`) · 그록 `grok-4.7`(+`--reasoning-effort high`). 계정 기본값으로 조용히 떨어지지 않는다.
2. **PC의 CLI 버전이 그 모델이나 플래그를 모르면 회의를 통째로 죽이지 않는다.** 120초 안에 거부된 실패만 모델 문제로 보고, **모델 인자만 뺀 같은 명령으로 한 번만** 다시 돌린 뒤 결과·회의록·`/health`·타임라인에 `모델 폴백` 사유를 남긴다.
3. **지휘자(최상위 모델 간부)는 판단·설계·역할 배정까지만, 실제 파일 수정·반복 실행은 적정 하위 모델 직원(서브에이전트)이 단일 책임으로 맡는다.** 이 원칙은 회의 프롬프트 머리말(`[운영 원칙]`)과 `AGENTS.md` §8에 같은 내용으로 박혀 있다.

## 1. 왜 고쳤나 (증상)

| 증상 | 원인 |
| --- | --- |
| 회의록 모델이 계정 기본값(Opus 5.5 등) | `codex`·`claude`·`agy` 프리셋에 `--model` 이 없어 CLI 설정값으로 돌았다. 그록만 12-04에 `--model grok-4.7 --reasoning-effort high` 로 고정돼 있었다. |
| 모델을 잘못 넣으면 서버가 죽음 | `--model` 을 무조건 붙이면, 그 모델을 모르는 CLI 버전·계정에서는 즉시 exit 2/1 이다(`agy` 는 unknown model 에서 exit 1). |

## 2. CLI별 플래그 근거와 고정값

| AI | 고정 모델 | 명령 | 근거 |
| --- | --- | --- | --- |
| 코덱스 | `gpt-6.2-astra` | `codex exec --model gpt-6.2-astra -c model_reasoning_effort="high" --skip-git-repo-check --sandbox read-only -` | `-m/--model` 은 codex·codex exec 공통. GPT-6.2 계열은 Codex CLI **0.166.0+** 필요(PC 0.174.0). 목록은 `codex debug models`(모델 호출 없음). |
| 클로드 | `claude-fable-5-2` | `claude -p --model claude-fable-5-2 --output-format text` | `--model` 은 별칭(`fable`·`opus`…)과 전체 ID 를 받는다. Fable 은 **v2.1.321+**(PC 2.1.332). 전체 ID 로 고정해 별칭이 가리키는 모델이 바뀌어도 흔들리지 않게 했다. |
| 제미나이 | `gemini-4-neon` | `agy --model gemini-4-neon --effort high --input-format stream-json --output-format stream-json` | `agy models` 가 slug 목록을 준다. 기본 ID 는 그 모델의 기본 thinking level 을 쓰므로 `--effort high` 를 같이 준다(`--effort max` 는 전 모델 거부). |
| 그록 | `grok-4.7` (high) | `grok --no-auto-update agent --always-approve --model grok-4.7 --reasoning-effort high stdio` | 12-04 PC 실측 그대로. 모델·추론 강도는 낮추지 않는다. |

**모델 변경 경로**(우선순위): `COUNCIL_CODEX_MODEL`·`COUNCIL_CLAUDE_MODEL`·`COUNCIL_GEMINI_MODEL`·`COUNCIL_GROK_MODEL` 환경변수 > `council.config.json` 의 `cmd` 안 `--model` > 프리셋 기본값. `council.config.json` 에 직접 쓴 모델은 덮어쓰지 않는다.

## 3. 안전장치 (PC가 모델을 모를 때)

```
1회차:  codex exec --model gpt-6.2-astra -c … -     ← 거부(unknown/unexpected/invalid model …)
2회차:  codex exec --skip-git-repo-check … -        ← 모델 인자만 뺀 같은 명령, 1회만
결과:   model = {requested: "gpt-6.2-astra", applied: false, fallback: "cli_default", reason: "…"}
```

- 폴백은 **빠른 실패(120초 이내) + 모델·플래그 거부 문구**일 때만. 타임아웃·중단·긴 실패는 폴백하지 않는다(같은 실패를 두 번 만들지 않는다).
- 폴백 결과는 **성공으로 처리하되 숨기지 않는다** — 회의록 표의 모델 칸(`→ 기본값`), `> 모델 폴백:` 줄, `/health` 의 `clis.<key>.model`, PC 화면 타임라인에 사유가 남는다.
- 폴백 자체를 끄려면 `COUNCIL_MODEL_FALLBACK=0` — 그러면 모델 거부가 그대로 실패로 보인다(최상위 모델 고정을 강제할 때).

## 4. 확인 명령 (PC에서)

| 명령 | 하는 일 |
| --- | --- |
| `python scripts/local_council.py --check` | 네 CLI 설치·버전 + **고정 모델** 표시 |
| `python scripts/local_council.py --list-models` | `codex debug models`·`agy models`·`grok models` 로 실제 목록을 보여 주고 고정 모델과 대조(무과금) |
| `python scripts/local_council.py --verify-models` | 고정 모델을 **실제로 붙여** 아주 짧은 호출 1회씩(폴백 없이). 실패한 CLI만 사유가 보인다. |
| `python scripts/local_council.py --dry-run --topic "…"` | 나갈 argv·모델·폴백 위치를 실행 없이 확인 |

## 5. 오케스트레이션 원칙 (지휘자-직원 분리)

- **지휘자(간부)** = 각 AI의 최상위 모델. 판단·설계·역할 배정·최종 검수.
- **직원(서브에이전트)** = 파일 수정·반복 실행·검증. 한 직원에게 한 가지 일, 단일 책임.
- 지휘자는 배정표(`작업 | 담당 | 입력 | 산출물 | 완료 조건`)를 남기고, 직원 결과는 지휘자가 대조한 뒤 채택한다.
- 모델 등급 임의 하향 금지. 낮춰야 하면 이유·영향을 먼저 적는다.

적용 위치: `scripts/local_council.py` 의 `ORCHESTRATION_RULES` → 회의 프롬프트 머리말(`[운영 원칙]`, `--no-orchestration` 으로 제거) + `AGENTS.md` §8.

## 6. 확인한 것 / 확인 필요

- `[확인]` 네 CLI 모두 `--model` 플래그가 공식 문서에 있고, 고정값의 요구 버전을 PC 버전(`codex 0.174.0`·`claude 2.1.332`·`agy 1.5.23`·`grok 1.0.100`)이 넘는다.
- `[확인]` 가짜 CLI로 ① 네 프리셋의 `--model` 위치·값 ② 환경변수 오버라이드 ③ `council.config.json` 모델 보존 ④ 모델 거부 시 정확히 1회 폴백 ⑤ 폴백 끔 ⑥ 120초 초과 실패는 폴백 안 함 ⑦ 회의록 모델 칸·폴백 줄 ⑧ AGENTS.md·프롬프트 머리말 문구를 테스트로 고정(`scripts/test_local_council.py`).
- `확인 필요` 실제 PC에서 `--verify-models` 4/4 OK — 특히 코덱스 계정이 `gpt-6.2-astra` 를 허용하는지, 클로드 계정이 Fable 5.2 를 쓰는지. 실패하면 `--list-models` 로 ID 를 확인해 `COUNCIL_*_MODEL` 로 바꾼다.
- `확인 필요` `agy --effort high` 가 PC의 `gemini-4-neon` 에서 거부되지 않는지(문서상 low~max 지원).
