# 교차검수 2 — 2단 위임 UI (작성 제미나이 / 검수 클로드 claude-fable-5-2)

읽은 스킬: 없음(읽기 전용 검수, diff·명령 출력으로 판정).

**판정: pass** — 차단 결함 없음. 비차단 4건. 코드 미수정, 쓴 파일은 이 폴더의 `review.json`·`report.md` 뿐.

## 실행한 검증

| 명령 | 결과 |
| --- | --- |
| `python -B scripts/build_office_ui.py --check` | `[같음] 조각 조립 결과가 pc_office_ui.html 과 같습니다.` (종료코드 0) |
| `node --check ai-office-mini/chef.js` | 종료코드 0 |
| `node --check scripts/office_ui/js/chef-quick.js` | 종료코드 0 |
| `python -B -m unittest discover -s scripts -p "test_office_ui_*.py"` | `Ran 19 tests in 1.326s` / `OK` |

## 초점별 근거

1. **인앱 app.py**
   - `_chef_task` 가 `observed_models` 를 넘긴다(문자열만, 80자·8개) — `ai-office-mini/app.py:3382-3383`.
   - `_chef_plan_tasks` 가 tasks 를 정리한다(최대 8개, dict 만, 팀·단계 허용목록, 길이 제한) — `app.py:3277-3311`; `_chef_plan_payload` 가 이를 `proposal.tasks` 로 넘긴다 — `app.py:3321`.
   - `api_chef_dispatch` 가 정리된 tasks 를 PC 로 전달한다 — `app.py:3768-3772`.
   - `_chef_event` 가 `observed_model`·`observed_source` 를 유지한다 — `app.py:3435`.
2. **인앱 chef.js**
   - 관측 모델 표시: 역 스테이션 `chef.js:1566-1567`, 직원 줄 `1576-1585`, DAG `1324`·`1333-1345`, 트리 `1450`·`1461-1469`. 갱신 서명에 포함돼 값이 바뀌면 다시 그린다.
   - 제안 카드 팀별 분배(팀·제목·쓰기 범위·의존성) — `chef.js:2597-2612`, 전부 `esc` 처리.
   - dispatch body 에 tasks, 멱등 서명에 tasks 포함 — `chef.js:2637`, `2659-2665`.
   - 무회귀: tasks 가 없으면 body 에 키를 싣지 않고 카드에도 블록이 안 생긴다. 타임라인 이름표 `task.model` 추가는 `chef.js:117`, 상세는 `1642`.
3. **PC chef-quick.js** — 팀별 분배 표시 `scripts/office_ui/js/chef-quick.js:233-248`, 서명·payload 전달 `284-291`.
4. **조립·문법** — 위 표.
5. **코어 계약 정합** — app.py 가 넘기는 `task_id/title/team/phase/write_scope/outputs/depends_on/done_criteria` 가 `scripts/chef/api.py:621-684` `_plan_tasks_from_dispatch` 가 읽는 키와 일치한다. 경로 안전성·겹침·순환은 PC 쪽이 다시 검증하고 실패 시 단일 작업으로 물러난다(`api.py:680-683`).

## 비차단 결함

1. `ai-office-mini/chef.js:1566-1567` — 역 스테이션 모델 칸이 관측 모델이 있으면 대장 모델을 지운다. 다른 세 곳처럼 `배정 · 관측 …` 으로 맞추길 권한다.
2. `ai-office-mini/app.py:3288-3290` ↔ `scripts/chef/api.py:630-636` — 잘못된 팀·task_id 를 인앱은 통과시키고 PC 는 버리거나 이름을 바꾼다. 이때 의존성이 조용히 빠져(`api.py:666-669`) 제안 카드와 실제 작업표가 달라질 수 있다. 오류는 없다.
3. `ai-office-mini/app.py:3382-3383` — `observed_models` 가 이벤트 쪽과 달리 `_redact` 를 거치지 않는다(모델명이라 위험 낮음).
4. `ai-office-mini/chef.js:1642` — `observed_source` 는 넘어오지만 화면에 쓰이지 않는다.

## 미확인

- 실제 브라우저 화면 렌더와 스크린샷(인앱·PC). 코드·문법·단위 테스트만 확인했다.
- `.qp-tasks` 전용 CSS 유무와 좁은 화면 줄바꿈.
- `scripts/test_office_ui_delegation.py` 의 단언 내용은 읽지 않고 실행 결과만 봤다.
- 실제 PC 브리지(8765) 왕복 출동은 실행하지 않았다(서버 접근 금지).
