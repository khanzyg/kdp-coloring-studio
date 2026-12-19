# r3 — 후속 교차검수 1 (제미나이) : 코어 정리(f1)

- 판정: **pass** (차단 결함 없음)
- 검수 대상: `scripts/chef/quickplan.py`, `scripts/chef/api.py`, `scripts/chef/executor.py`, `scripts/chef/delegation.py`, `scripts/test_chef_delegation.py` (작성자: f1 클로드)
- 코드 수정 여부: 미수정(읽기·검증만 수행, `write_scope` 내부 보고서 2개만 작성)

## 항목별 검수 결과

| # | 확인 항목 | 파일:줄 | 결과 | 근거 |
| --- | --- | --- | --- | --- |
| 1 | `quickplan` 폴백 `team`이 `proposal["agent"]`와 일치(깨진 JSON은 호출자 `agent`) | `scripts/chef/quickplan.py:94-106`, `126-140` | 충족 | `_parse_proposal`에서 `parsed`가 `dict`가 아니면 `_fallback(text, agent)` 반환(호출자 `agent` 유지). 정상 JSON이면 `proposal["agent"]` 정규화(135-136줄) 뒤 `_clean_tasks(parsed.get("tasks"), proposal["agent"], proposal["method"])` 호출(139줄). `tasks` 누락·빈 목록·잘못된 `team` 모두 `proposal["agent"]`로 귀속. `scripts/test_chef_delegation.py:66-95` 통과. |
| 2 | `api`의 `assemble`/`review` + 빈 `outputs` → `work` 강하 | `scripts/chef/api.py:641-645` | 충족 | `_plan_tasks_from_dispatch`에서 `_safe_paths`와 `scope` 범위 검사로 유효 `outputs`를 거른 직후(641-642줄), `if phase in ("assemble", "review") and not outputs: phase = "work"` 적용(644-645줄). `scripts/chef/engine.py:657-658`, `858-864`의 `outputs_missing`/`assembly_missing` 실패 경로와 정합. `scripts/test_chef_delegation.py:164-171` 통과 및 `assemble`+빈 `outputs`, `review`+범위밖 `outputs`, `review`+유효 `outputs` 직접 호출 확인. |
| 3 | `_ModelScan.flush()` 꼬리 줄 스캔 및 `_capture`·`_acp` EOF 호출 | `scripts/chef/executor.py:118-141`, `208`, `405` | 충족 | `_ModelScan._scan` 분리 후 `flush()`가 `self.tail`을 비우고 `self._scan(window + "\n")` 1회 실행(`_MODEL_LINE` 개행 조건 충족, 재호출 시 중복 없음). `_capture` EOF 반환 직전(208줄)과 `SubprocessExecutor._acp`의 `council.run_cli` 직후(405줄) 호출 확인. `scripts/test_chef_delegation.py:56-63` 통과, 개행 없는 `_MODEL_LINE` 및 실제 서브프로세스 `_capture` EOF 실측 확인. |
| 4 | `staff_models`가 `RecursionError`도 포착 | `scripts/chef/delegation.py:66-69` | 충족 | `decoder.raw_decode(text, start)` 예외 처리를 `except (ValueError, RecursionError):`로 확장. 1,500중첩 JSON 뒤에 유효 `staff` JSON을 붙인 입력으로 직접 실행해 예외 없이 `['claude-haiku-4-5']` 추출 확인(0.218s). |
| 5 | 전체 셰프 단위 테스트 통과 | `scripts/test_chef_delegation.py` 외 `scripts/test_chef_*.py` | 충족 | 직접 실행 190건 전부 `OK`(신규 2건 포함). |

## 검증 명령 및 출력 근거

1. 전체 셰프 단위 테스트:
   - 명령: `python -B -m unittest discover -s scripts -p "test_chef_*.py" -v`
   - 결과: `Ran 190 tests in 83.040s` / `OK` (종료 코드 0).
   - 참고: 프로세스 종료 시 Windows 임시 디렉터리 `instance.lock` 정리 중 `PermissionError: [WinError 32]` 트레이스백이 stderr에 출력되나, 기존 1차 구현부터 있던 임시 폴더 정리 소음이며 테스트 판정은 `OK`(exit code 0).

2. 경계 조건 직접 실측(`python -B -c`):
   - `staff_models` 1,500중첩 JSON + `staff` JSON: `deep_nested: ['claude-haiku-4-5'] 0.218`
   - `_ModelScan.flush()` 개행 없는 `_MODEL_LINE`(`b"hello\nmodel: tail-line-1"`): `before_flush_line: []` → `after_flush_line: ['tail-line-1'] ''`
   - `_plan_tasks_from_dispatch` phase 강하: `phases: [('a1', 'work', []), ('r1', 'work', []), ('r2', 'review', ['docs/r2/ok.md'])]`
   - `_capture` 실제 서브프로세스 EOF(`sys.stdout.write('log\n{"model":"eof-proc-model"}')`): `capture_eof_seen: ['eof-proc-model']`

3. 청결성 확인:
   - `__pycache__` 탐색 결과: `[]` (미생성).
   - 수정 대상 5개 파일 `git diff`는 f1 작성분 그대로이며 검수 중 코드 변경 없음.

## 비차단 참고(수정 불필요)

- `scripts/chef/delegation.py:70`: `staff =value.get("staff") if isinstance(value, dict) else None` — `=` 뒤 공백 1칸 누락(동작 영향 없는 스타일).
- `scripts/test_chef_delegation.py`: `RecursionError` 직접 단위 테스트와 `assemble`+빈 `outputs` 단위 테스트는 빠져 있음(코드 경로 및 직접 실측으로 정상 확인되어 비차단).

## 미확인

- `SubprocessExecutor._acp` 경로에서 실제 외부 ACP CLI(그록 등)가 개행 없이 종료할 때의 종단간 실측은 수행하지 못함(미확인; `scripts/chef/executor.py:405` 코드 경로로만 확인).
- 8765·8770 실행 서버 상태 및 실제 브라우저 화면 연동은 검수 범위 밖이며 건드리지 않음(미확인).
