# 2단 직원 위임(어벤저스) 코어 — t1 보고 (팀 claude)

읽은 스킬: 없음(명세가 구현 내용을 모두 지정해 스킬 본문은 열지 않았다).
실제 모델: claude-fable-5-2 (대장 단독 수행). 추론 강도는 미확인.

## 판정
엔진만 완료 / 화면 미연결. 코어(Python)는 구현·테스트를 마쳤다. 인앱·PC 화면 표시는 gemini 팀 담당이라 이 작업에서 확인하지 않았다.

## 바꾼 파일
| 파일 | 내용 |
| --- | --- |
| `scripts/chef/delegation.py` (새 파일) | `LEADERS`, `MAX_OBSERVED = 8`, `SKILL_PATHS`, `ROUTE_PREVIEW`, `skills_root`·`skill_paths`·`route_preview_path`, `rules_for`(34행), `staff_models`(57행) |
| `scripts/chef/quickplan.py` | `_SCHEMA` 에 `tasks` 추가, `_build_prompt` 에 1단 총괄셰프 분배 지시, `_clean_tasks`(58행), `_parse_proposal`·`_fallback` 이 항상 `tasks` 포함 |
| `scripts/chef/engine.py` | `_prompt` 에 `delegation` 키(757행), 관측 상한 5 → `delegation.MAX_OBSERVED`, `_observe_model(..., source="log")` 와 `observed_source` 이벤트 필드, `_execute` 에서 `done` 결과의 staff JSON 관측(876행) |
| `scripts/chef/executor.py` | `_ModelScan` `keep=8`, 꼬리 보관 400자 → 마지막 줄 65536자(127행), `_MODEL_KEYS`(`model_name`·`model_id`·`modelId`, 103행), `_NOT_MODEL` 에 `unknown`·`auto` |
| `scripts/chef/api.py` | `_plan_tasks_from_dispatch`(621행), `_safe_paths`, dispatch 가 그 결과가 있으면 다중 작업표를 쓰고 없으면 기존 단일 `t1`(397행) |
| `scripts/test_chef_delegation.py` (새 파일) | 테스트 11건 |

기존 테스트 파일(`test_chef_quickplan.py`·`test_chef_engine.py`·`test_chef_api.py`·`test_chef_execution.py`)은 고치지 않았다.

## 명세와 다른 점
- `_plan_tasks_from_dispatch` 는 팀별 대장 모델을 설정에서 읽어야 해서 마지막 인자로 `cfg` 를 하나 더 받는다.
- dispatch 의 `write_scope` 가 비면 기본 범위를 먼저 배정한 뒤 `outputs` 를 그 범위로 거른다(순서를 반대로 하면 출력이 전부 버려진다).
- `staff_models` 는 최종 답변의 마지막 20만 자만 훑는다.

## 검증
명령(저장소 루트): `python -B -m unittest discover -s scripts -p "test_chef_*.py"`

- 2차 실행: `Ran 188 tests in 76.549s` / `OK`
- 1차 실행: `Ran 188 tests in 73.152s` / `FAILED (errors=1)` — `test_chef_api.ChefHTTPTests.test_auth_body_limit_and_validation (size=65537)` 가 `ConnectionAbortedError [WinError 10053]` 로 한 번 실패했다. 본문 크기 제한(`/jobs`) 시험이고 이번 변경이 닿지 않는 경로다. 단독 재실행(`-k test_auth_body_limit_and_validation`)은 `Ran 1 test` / `OK`. 간헐 실패로 보지만 원인은 확인하지 않았다.
- 새 테스트만: `python -B -m unittest test_chef_delegation`(scripts 에서) → `Ran 11 tests in 1.261s` / `OK`
- 명세의 테스트 항목 1~9 모두 새 파일에 있다. 긴 줄 관측은 300바이트 조각 외에, 옛 400자 꼬리에서 실제로 놓치던 경우(줄바꿈과 같은 조각에 긴 미완성 줄)도 넣었다.
- `find scripts -name __pycache__` 0건. `git status` 는 위 6개 파일뿐(보고서 제외). 커밋·푸시·서버 조작 없음.

## 미확인
- 실제 CLI(codex·claude·gemini·grok)로 대장을 돌려 직원을 고용하는지, 모델명이 로그나 staff JSON 으로 잡히는지는 실행하지 않았다(Fake 실행기로만 확인).
- `~/.agents/skills` 의 네 스킬 파일과 `av_route_preview.py` 가 실제로 있는지 확인하지 않았다(경로만 프롬프트에 넣는다).
- 인앱·PC UI 의 `observed_models`·`observed_source` 표시와 quick-plan `tasks` 를 dispatch 로 넘기는 화면 연결.
- 커버리지 수치는 재지 않았다.

## 다음 행동
1. UI 팀: quick-plan 결과의 `proposal.tasks` 를 `POST /api/chef/dispatch` body 의 `tasks` 로 그대로 넘기고, `task.model` 이벤트의 `observed_source`(`log`|`staff`)를 표시한다.
2. 실제 대장 CLI 1회 실행으로 직원 모델 관측을 실측한다.
3. `test_auth_body_limit_and_validation` 간헐 실패가 다시 나오면 따로 원인을 본다.
