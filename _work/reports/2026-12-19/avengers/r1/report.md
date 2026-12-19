# 교차검수 1 보고서 — 2단 위임 코어(t1, 클로드 작성)

- 검수자: 제미나이 (r1, 읽기·판정 전용 — 산출물 코드 미수정)
- 판정: **PASS** (차단 결함 없음, 비차단 개선 제안 4건)
- 대상 파일: `scripts/chef/delegation.py`, `scripts/chef/quickplan.py`, `scripts/chef/engine.py`, `scripts/chef/executor.py`, `scripts/chef/api.py`, `scripts/test_chef_delegation.py`

---

## 1. 검수 초점별 판정 및 근거

### 1) 1단 분배 (`scripts/chef/quickplan.py`) — **통과**
- 기존 9필드 보존: `_FIELDS` (`scripts/chef/quickplan.py:23`) 9개 문자열 필드와 `degraded` 플래그를 그대로 유지한다(`_fallback` L90-105, `_parse_proposal` L124-139).
- 스키마·지시문: `_SCHEMA` (`quickplan.py:24-29`)에 `tasks` 배열(`task_id`, `title`, `team`, `phase`, `write_scope`, `outputs`, `depends_on`, `done_criteria`)을 추가했다. `_build_prompt` (`quickplan.py:34-48`)에 "너는 1단 총괄셰프다", 팀별 단독 `write_scope`·`outputs`, `depends_on`, 그리고 **"하위 모델 ID 는 적지 마라 — 2단 대장이 자기 회사 적정 모델 직원을 골라 고용한다"** 지시가 명시됐다.
- 정규화·폴백: `_clean_tasks` (`quickplan.py:58-87`)가 최대 8개(`_MAX_TASKS`)까지 `task_id` 형식/예약어/중복(대소문자 무시), `team`·`phase` 유효성, 목록 길이 제한, 자기참조·없는 `depends_on` 제거를 처리하고 유효 항목이 없으면 단일 `t1` 작업으로 폴백한다.
- 기존 테스트 보존: `git diff scripts/test_chef_quickplan.py` 0줄 변경, 기존 테스트 전부 통과.

### 2) 2단 위임 (`scripts/chef/delegation.py`, `scripts/chef/engine.py`) — **통과**
- `_prompt` JSON 주입: `scripts/chef/engine.py:750-761`에서 기존 `goal`, `task`, `forbidden`, `handoff`, `instructions` 를 유지한 채 `delegation` 객체를 추가한다:
  - `tier`: `2`
  - `leader`: `task["agent"]` (승계 시 새 대장으로 자동 반영)
  - `team`: `task["agent"]`
  - `plan_approved`: `True`
  - `skills`: `delegation.skill_paths()` (`delegation.py:23-26`)
  - `route_preview`: `delegation.route_preview_path()` (`delegation.py:29-31`)
  - `rules`: `delegation.rules_for(task["agent"])` (`delegation.py:34-54`)
- 필수 규칙 명시 확인 (`scripts/chef/delegation.py:34-54`):
  - 추가 승인 대기 금지(승인 1회): L38 `"이 작업표(plan)는 사용자가 이미 승인했다. 직원 고용·배정 때문에 추가 승인을 기다리지 말고 바로 진행한다."`
  - 공용 스킬·미리보기 안내: L39-42 (`avengers/SKILL.md`, `astra-playbook/SKILL.md`, `claudex-route/SKILL.md`, `fable-playbook/SKILL.md`, `avengers/scripts/av_route_preview.py`)
  - 핵심 설계·검수는 대장: L43 `"핵심 설계·판단·최종 검수·통합은 대장인 네가 직접 한다."`
  - 같은 회사 적정 하위 모델 직원 고용: L44-47 (adaptive: `high`/`balanced`/`fast`, 무조건 한 단계 아래 고정 금지)
  - 단독 책임(`write_scope`) 꼬임 방지: L48-50 (중복 배정·공동 수정 금지, 범위 불가침)
  - `staff` JSON 보고: L51-53 (`{"staff":[{"role":...,"model":...,"effort":...,"write_scope":...,"result":...}]}`)

### 3) 관측 모델 (`scripts/chef/executor.py`, `scripts/chef/delegation.py`, `scripts/chef/engine.py`) — **통과**
- `_ModelScan` (`scripts/chef/executor.py:99-144`):
  - `keep=8` (L111), `_MODEL_JSON`·`_MODEL_KEYS`(`model_name`/`model_id`/`modelId`)·`_MODEL_LINE` 3패턴 스캔 (L99-103, L130-132), `_NOT_MODEL` 에 `unknown`·`auto` 추가 (L104-105).
  - 긴 줄 보류 버퍼가 기존 400자에서 65,536자(`window[window.rfind("\n") + 1:][-65536:]`, L127)로 확대되어 `read1(65536)` 청크 분할 시에도 긴 JSON 앞쪽 `"model"` 및 한 줄 다중 모델을 놓치지 않는다(프로브로 5,000자 JSON 한 줄 300바이트 분할 스캔 검증).
  - 일반 실행(`_capture` L150)과 ACP 실행(`_acp` L388) 모두 `_ModelScan` 을 사용한다.
- `staff` JSON 폴백 (`scripts/chef/delegation.py:57-77`, `scripts/chef/engine.py:873-876`):
  - `delegation.staff_models(output)` 가 마지막 20만 자(`_SCAN_LIMIT`)에서 중첩 포함 모든 `{"staff":[...]}` 블록을 `JSONDecoder.raw_decode` 로 파싱하고 `_MODEL_ID`·`_NOT_MODEL` 검증 및 순서 보존 중복 제거를 수행한다.
  - `engine._execute` (`engine.py:873-876`)가 `result.status == "done"` 일 때 `self._active.pop(aid)` 직전에 `self._observe_model(running, model, source="staff")` 를 호출해 `observed_models` 에 합치고 `task.model` 이벤트(`observed_source="staff"`)를 발행한다(`self._lock` 은 `RLock` 이므로 재진입 안전).
- 상한 8 일치 확인:
  - `delegation.MAX_OBSERVED = 8` (`delegation.py:8`)
  - `_ModelScan(keep=8)` (`executor.py:111`)
  - `engine._observe_model`: `len(seen) >= delegation.MAX_OBSERVED` (`engine.py:964`)
  - `engine._chef_view`: `observed=observed[:delegation.MAX_OBSERVED]` (`engine.py:217`)

### 4) 승인 흐름·경로 방어 (`scripts/chef/api.py`, `scripts/chef/dag.py`) — **통과**
- 다중 팀 plan + `step1_spec` 승인 1건:
  - `api._post` (`scripts/chef/api.py:397-436`)가 `_plan_tasks_from_dispatch` 로 다중 팀 작업표를 구성해 `engine.attach_plan` 에 넘기며, `step1_spec` 승인 1건만 생성·처리한다(일반 `AUTO_ACTIONS` 작업은 개별 `task_action` 승인을 만들지 않음).
  - 위험 행위(`publish` 등)나 `phone_ai` 옵션이 있는 경우 기존과 동일하게 자동 승인을 차단하고 수동 승인을 유지한다.
- 오류 없는 단일 `t1` 폴백 (`scripts/chef/api.py:621-684`):
  - 잘못된 `team` 은 개별 제거 후 남은 작업이 없으면 `None` 반환.
  - `write_scope` 겹침(`write_scope_conflict`), 중복 출력(`dup_output`), 순환(`cycle`), 역단계 의존성은 `dag.validate_plan(plan)` (`api.py:681`)에서 `ChefError` 를 잡아 `None` 을 반환하므로 `api.py:397` 의 `or {...}` 로 기존 단일 `t1` 작업표로 안전하게 폴백한다.
- 경로 sanitize (`scripts/chef/api.py:609-618`, `scripts/chef/dag.py:26-34`):
  - `_safe_paths` 가 `dag._path` 를 호출해 절대경로(`/etc/passwd`, `C:\Windows\win.ini`, `C:/foo`), UNC(`\\srv\share\a`), 상위 이동(`../secret`, `a/../../b`), 콜론(`foo:bar`), Windows 예약어(`CON`, `a/NUL.txt`), 끝 점/공백(`a/b.`, `a/b `), 현재 폴더(`.`,`./`), NUL/와일드카드(`*`, `?`, `|`, `\0`) 17종을 모두 차단함을 직접 검증했다.
  - 허용 범위가 모두 걸러지면 기본 아웃박스 `_work/chef/outbox/{job_id}/{tid}/` 를 배정하고 `outputs` 는 그 범위 내부만 남긴다(`api.py:640-642`).

### 5) 견고성 및 검증 실행 결과 — **통과**
| 검증 항목 | 명령 | 결과 |
| --- | --- | --- |
| 전체 셰프 회귀 테스트 | `python -B -m unittest discover -s scripts -p "test_chef_*.py" -v` | `Ran 188 tests in 81.314s` / **OK** (실패 0, 오류 0) |
| 신규 위임 테스트 단독 | `python -B -m unittest discover -s scripts -p "test_chef_delegation.py" -v` | `Ran 11 tests in 1.247s` / **OK** |
| 경계·보안 프로브 | `python -B -c "..."` (악성 경로 17종, 겹침·순환·중복출력·불량팀·역단계 의존성, 5,000자 JSON 분할 스캔) | `ALL_PROBES_OK` |
| 기존 테스트 무결성 | `git diff scripts/test_chef_quickplan.py scripts/test_chef_engine.py scripts/test_chef_api.py scripts/test_chef_execution.py scripts/test_chef_dag.py` | 변경 0줄 |
| pycache 위생 확인 | `python -B -c "import pathlib; print(list(pathlib.Path('scripts').rglob('__pycache__')))"` | `[]` (0건) |

---

## 2. 비차단 개선 제안 (Non-blocking)

1. **`scripts/chef/quickplan.py:138` (낮음)**: `_parse_proposal` 이 `_clean_tasks(parsed.get("tasks"), agent, proposal["method"])` 로 호출자 대장(`agent`)을 넘긴다. 분석 대장(`codex`)이 추천 대장으로 `proposal["agent"] = "claude"` 를 제시하면서 `tasks` 를 생략한 경우, 폴백 `tasks[0]["team"]` 이 `claude` 가 아니라 `codex` 로 채워진다(현재 UI `chef-quick.js` 가 `proposal.tasks` 를 그대로 `/dispatch` 에 넘기면 추천 대장과 다른 팀이 실행될 수 있음). 후속 정리 시 `proposal["agent"]` 를 넘기고 `test_chef_delegation.py:76-80` 을 함께 맞추는 것을 권장한다.
2. **`scripts/chef/api.py:640-648` (낮음)**: `_plan_tasks_from_dispatch` 에서 `phase` 가 `assemble` 또는 `review` 인데 `outputs` 가 비면(또는 범위 밖 출력이 걸러져 비게 되면) `dag.validate_plan` 은 통과하지만 완료 시점에 `engine.py:861-866` 에서 `assembly_missing`/`outputs_missing` 으로 실패한다. `outputs` 가 빈 `assemble`/`review` 작업은 `work` 로 낮추거나 단일 작업으로 폴백하는 방어가 있으면 더 안전하다.
3. **`scripts/chef/executor.py:126-132` (낮음)**: `_ModelScan` 은 스트림에 개행이 한 번 이상 나온 뒤 마지막 줄이 개행 없이 EOF 로 끝나면(`hello\n{"model":"m-trailing"}`) `self.tail` 에 남은 마지막 줄을 스캔하지 않는다(`flush()` 없음). 정상 NDJSON/stream-json 은 개행으로 끝나고 `staff` JSON 은 `done` 시 `staff_models` 폴백이 보완하므로 차단 결함은 아니나, EOF 직전 `scanner.flush()` 를 두면 더 견고하다.
4. **`scripts/chef/delegation.py:68` (낮음)**: `staff_models` 의 `decoder.raw_decode` 가 `ValueError` 만 잡고 `RecursionError` 는 잡지 않는다(`engine._review_verdict:67` 과 동일하게 `except (ValueError, RecursionError):` 로 맞추면 안전하다).

---

## 3. 미확인 항목
- 실제 대장 CLI(`codex`, `claude`, `gemini`, `grok`)를 라이브로 기동해 2단 직원을 고용하고 로그·`staff` JSON 으로 `observed_models` 가 수집되는지 여부: **미확인** (Fake/Stub 실행기 단위 테스트로만 확인).
- `~/.agents/skills/` 하위 스킬 4종 및 `av_route_preview.py` 파일 실존 여부: **미확인** (dotfiles 접근 금지 규칙에 따라 조회하지 않음).
- t2 UI 변경(`ai-office-mini/*`, `scripts/office_ui/*`, `scripts/pc_office_ui.html`)의 화면 동작: **미확인** (본 검수 범위는 t1 코어 Python 한정).
