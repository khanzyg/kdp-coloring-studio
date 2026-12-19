# f1 — 후속 코어 정리 (클로드, claude-fable-5-2)

읽은 스킬: 없음(지시서의 4건을 그대로 최소 수정). 직원 고용 없음 — 대장이 직접 처리.

## 바꾼 파일과 요지

| # | 파일 | 바꾼 것 |
| --- | --- | --- |
| 1 | `scripts/chef/quickplan.py` `_parse_proposal` (139줄 부근) | `_clean_tasks(parsed.get("tasks"), proposal["agent"], proposal["method"])` — 기본 team 을 분석 호출자에서 추천 대장으로. `_fallback`(104줄)은 호출자 agent 그대로. |
| 2 | `scripts/chef/api.py` `_plan_tasks_from_dispatch` (643줄 부근) | `phase` 가 `assemble`/`review` 이고 걸러진 `outputs` 가 비면 `phase = "work"`. |
| 3 | `scripts/chef/executor.py` `_ModelScan` | 패턴 루프를 `_scan(window)` 로 빼고 `flush()` 추가(남은 tail 에 개행을 붙여 1회 스캔 후 tail 비움). `_capture` 의 마지막 return 직전과 `_acp` 의 `run_cli` 직후에 `scanner.flush()` 호출. |
| 4 | `scripts/chef/delegation.py` `staff_models` (68줄) | `except (ValueError, RecursionError)`. |
| 5 | `scripts/test_chef_delegation.py` | 기대값 2곳 갱신 + 신규 테스트 2개. |

### 테스트 변경

- `test_missing_or_broken_tasks_fall_back_to_single_task`: "한 번에" 케이스 team=claude. 깨진 JSON·`{"tasks":[]}` 케이스는 호출자 gemini 그대로.
- `test_tasks_are_normalized`: 잘못된 team("nobody")의 기본값도 같은 인자를 쓰므로 codex → claude 로 기대값 변경. **지시서에 없던 파급**이다 — 여러 작업 분배에서 팀이 틀린 항목도 이제 호출자가 아니라 추천 대장에게 간다.
- 신규 `test_flush_scans_last_line_without_newline`: `b'log\n{"model":"tail-model-9"}'` feed 후에는 빈 목록, flush 후 모델이 잡히고 tail 이 비며 두 번 불러도 중복 없음.
- 신규 `test_review_phase_without_outputs_runs_as_work`: phase="review", outputs=[] 항목이 dispatch 후 phase "work" 로 실행·완료.

## 검증

명령: `python -B -m unittest discover -s scripts -p "test_chef_*.py"` (저장소 루트)

```
Ran 190 tests in 65.709s
OK
```

- 1차 구현 때 188건 → 신규 2건 포함 190건.
- 실행 중 stderr 에 Windows 임시 폴더 `instance.lock` 정리 실패(`PermissionError: [WinError 32]`) 추적이 찍힌다. 종료 시점의 임시 폴더 청소 소음이고 테스트 결과는 OK. 1차 때도 있던 현상이며 이번에 원인은 보지 않았다.
- `git status --short`: 위 5개 파일만 수정됨. pycache 없음(`-B`).

## 미확인

- `_capture`·`_acp` 의 flush 호출은 단위 테스트(`_ModelScan` 직접)로만 확인했다. 실제 CLI 프로세스가 개행 없이 끝나는 경로를 통째로 돌린 실측은 없다.
- `_capture` 는 취소(`return "", ""`)와 시간 초과(예외) 경로에서는 flush 하지 않는다. 지시가 "EOF(마지막 return 직전)"이라 그대로 뒀다.
- assemble + 빈 outputs 는 review 와 같은 분기라 별도 테스트를 두지 않았다.
- 8765·8770 서버, 실제 화면은 건드리지도 확인하지도 않았다. 커밋·푸시 없음.
