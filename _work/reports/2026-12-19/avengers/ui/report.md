# 총괄셰프 2단 직원 위임(어벤저스) — 인앱·PC UI/프록시 구현 보고서

- 작업 ID: `t2`
- 담당 팀: `gemini` (`gemini-4-neon`)
- 작성일: 2026-12-19 (KST)

## 1. 변경 파일 및 위치 (파일:줄)

1. `ai-office-mini/app.py`
   - `CHEF_TASK_PHASES`, `_chef_plan_tasks(raw)` (`ai-office-mini/app.py:3274-3311`): `tasks` 배열(최대 8개, dict 항목만) 정규화(`task_id`, `title`, `team`, `phase`, `write_scope`, `outputs`, `depends_on`, `done_criteria`).
   - `_chef_plan_payload(out, pending=False)` (`ai-office-mini/app.py:3314-3324`): `clean["tasks"] = _chef_plan_tasks(proposal.get("tasks"))` 추가(없으면 `[]`).
   - `_chef_task(task)` (`ai-office-mini/app.py:3369-3400`, 특히 `3382-3383`): `observed_models` 문자열 목록(최대 8개, 각 80자 제한) 추가.
   - `_chef_event(row)` (`ai-office-mini/app.py:3430-3447`, 특히 `3435`): `keep` 허용 키에 `"observed_model"`, `"observed_source"` 추가.
   - `api_chef_dispatch()` (`ai-office-mini/app.py:3747-3786`, 특히 `3768-3772`): `body.get("tasks")` 가 비어있지 않은 리스트면 `_chef_plan_tasks` 로 정리해 비지 않았을 때만 `payload["tasks"]` 전달.

2. `ai-office-mini/chef.js`
   - `CAPTION` (`ai-office-mini/chef.js:117`): `"task.model": "부하 모델 관측"` 추가 및 `renderFeed` (`ai-office-mini/chef.js:1639`) `detail` 폴백에 `p.observed_model` 반영.
   - `renderDag()` (`ai-office-mini/chef.js:1320-1356`): `sig` 에 `observed_models` 포함, `.ord-meta` 모델 뒤에 관측 모델(`· 관측 <joined>`) 추가.
   - `renderTree()` (`ai-office-mini/chef.js:1444-1479`): `sig` 에 `observed_models` 포함, 팀 행 `<small>` 에 해당 팀 작업들의 중복 제거된 `observed_models`(` · 관측 <joined>`) 추가.
   - `renderStage()` (`ai-office-mini/chef.js:1487-1595`, 특히 `1566-1587`): 역 스테이션 모델 표시를 `observed_models` 우선(`seen.length ? seen.join(" · ") : (current.model || modelOf(a))`)으로 변경, `crew` 항목(`crewSig` 포함)에 관측 모델(` · 관측 ...`, `clip` 적용) 추가.
   - `renderProposal()` (`ai-office-mini/chef.js:2584-2653`): `qp-rows` 아래 `p.tasks` 가 있을 때 "팀별 분배" 목록(`.qp-rows.qp-tasks`, `#task_id`, `ASHORT[team](팀명)`, `쓰기 N곳(...)`, `← depends_on`) 렌더 및 `qpGo` 에서 `tasks: p.tasks` 전달(`showProposalError` raw dispatch 유지).
   - `dispatch(payload)` (`ai-office-mini/chef.js:2655-2690`): 멱등 서명 `sig` 에 `tasks` 포함, `if (Array.isArray(payload.tasks) && payload.tasks.length) body.tasks = payload.tasks;` 추가.

3. `scripts/office_ui/js/chef-quick.js`
   - `window.__chefQuick` 제안 카드 렌더 (`scripts/office_ui/js/chef-quick.js:233-265`): `proposal.tasks` 존재 시 "팀별 분배" 목록(`.qp-rows.qp-tasks`, `QP_AGENTS[team].name`, `write_scope`, `depends_on`) 출력.
   - `dispatchPayload()` (`scripts/office_ui/js/chef-quick.js:280-293`): `tasks` 를 멱등 서명 `signature` 에 포함하고 비어있지 않을 때만 반환 payload 의 `out.tasks` 에 포함.

4. `scripts/pc_office_ui.html`
   - `python -B scripts/build_office_ui.py` 실행으로 최신 `scripts/office_ui/` 조각을 반영해 재조립(1,141,451 바이트).

5. `scripts/test_office_ui_delegation.py` (신규)
   - `ai-office-mini/app.py` AST 구문 검사 및 `observed_models` · `_chef_plan_payload` `tasks` · `api_chef_dispatch` `tasks` · `_chef_event` `observed_model`/`observed_source` 마커 검증.
   - `ai-office-mini/chef.js` · `scripts/office_ui/js/chef-quick.js` · `scripts/pc_office_ui.html` 의 2단 위임 표시 및 `tasks` 전달 마커 검증.
   - `node --check` 문법 검사(`node` 미설치 시 skip).

## 2. 조립 및 검증 명령 · 출력 요약

- `python -B scripts/build_office_ui.py`
  - 출력: `[조립 완료] scripts\pc_office_ui.html (1,141,451 바이트)` (exit 0)
- `python -B scripts/build_office_ui.py --check`
  - 출력: `[같음] 조각 조립 결과가 pc_office_ui.html 과 같습니다.` (exit 0)
- `node --check ai-office-mini/chef.js`
  - 출력: 오류 없음 (exit 0)
- `node --check scripts/office_ui/js/chef-quick.js`
  - 출력: 오류 없음 (exit 0)
- `python -B -m unittest discover -s scripts -p "test_office_ui_*.py" -v`
  - 출력: `Ran 19 tests in 1.805s — OK` (`test_office_ui_build.py` 4건, `test_office_ui_delegation.py` 4건, `test_office_ui_talk.py` 11건 모두 통과, exit 0)
- `python -B -m unittest scripts/test_office_panel_layout.py -v`
  - 출력: `Ran 5 tests — OK` (exit 0)

## 3. 미확인 항목

- **인앱 Flask 런타임 실측 (미확인)**: 현재 작업 환경 Python 3.12 에 `flask` 패키지가 설치되어 있지 않아(`ModuleNotFoundError: No module named 'flask'`) `ai-office-mini/app.py` 를 직접 import·HTTP 호출하는 런타임 테스트는 실행하지 못했다(대신 `ast.parse` 구문 검증과 원문 계약 마커 검증 통과).
- **8765·8770 라이브 서버 브라우저 E2E 렌더링 (미확인)**: 작업 제약상 8765·8770 서버 재시작·종료 및 실서버 호출을 금지해 실제 브라우저 DOM 렌더링은 미확인 상태다.
