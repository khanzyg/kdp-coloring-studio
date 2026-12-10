읽은 스킬은 아스트라 플레이북과 클로덱스 라우트입니다.

# PC 오피스 작업 기록 회귀 검증

이 대화의 실제 모델과 추론 강도는 확인하지 못했습니다.

## 검증 범위

- `scripts/test_office_reliability.py`에서 완료 답변과 회의록의 재시작 보존, 진행 중 작업의 복구 중단, 사용자 취소와 재시작 사유, 손상 파일 보존, 메모리·디스크 보관 상한, 누적 접수 수, 작업 목록 제한값과 상세 응답을 확인했습니다.
- 실행 중인 두 작업이 보관 상한을 모두 차지한 경우 다음 요청을 거절하고, 한 작업이 완료된 뒤 새 작업을 받으면 완료 기록 하나를 정리하는 경계를 확인했습니다.
- `scripts/test_office_bridge.py`에서 변경된 `/api/live` 증분 응답의 시각 필드를 확인했습니다. 최근 작업보다 먼저 시작한 코덱스 작업이 좌석의 출처로 선택되고, 상태가 바뀌기 전에는 `rev`가 유지되는 것도 검증했습니다.
- `desktop/tests/stage_logic.test.js`에서 다른 작업의 상태가 좌석에 표시돼도 초점 작업의 응답 수를 따로 세는 경우와, 초점 작업과 실행 중인 작업에 같은 에이전트가 있는 경우를 확인했습니다.

## 전체 발견 테스트의 기저 실패

작업 시작 전 `python -m unittest discover -s scripts -p "test_*.py"`는 392개를 실행해 6개 실패, 7개 오류, 3개 건너뜀을 기록했습니다.

| 결과 | 테스트 | 관찰 |
| --- | --- | --- |
| 오류 | `test_desk_proxy_worker.MainTests.test_missing_key_logs_error_once_and_never_calls_relay` | CP949 콘솔이 긴 대시를 인코딩할 수 없음 |
| 오류 | `test_desk_proxy_worker.MainTests.test_missing_key_waits_quietly_then_starts_when_key_is_saved` | 같은 CP949 인코딩 오류 |
| 오류 | `test_desk_proxy_worker.MainTests.test_no_config_exits_zero_quiet_off` | 같은 CP949 인코딩 오류 |
| 오류 | `test_desktop_stage.StageContractTests.test_node_logic_tests_when_available` (`stage_logic.test.js`) | Python 하위 프로세스 CP949 디코딩 실패 후 stdout이 None |
| 오류 | `test_desktop_stage.StageContractTests.test_node_logic_tests_when_available` (`tunnel_logic.test.js`) | 같은 하위 프로세스 출력 오류 |
| 오류 | `test_office_ui_build.OfficeUiBuildTests.test_built_html_matches_committed_file` | Python 3.12.10의 `Path.read_text`가 `newline` 인자를 받지 않음 |
| 오류 | `test_office_ui_build.OfficeUiBuildTests.test_config_marker_kept` | 같은 pathlib 호환 오류 |
| 실패 | `test_local_council.ExecTerminalTest.test_exec_mode_runs_the_command` | 테스트 셸의 한글 출력 깨짐 |
| 실패 | `test_ngrok_tunnel.TunnelOnlyModeTests.test_opens_fixed_domain_then_cleans_up_when_parent_closes_stdin` | Windows가 테스트용 shebang ngrok을 실행하지 못해 WinError 193 |
| 실패 | `test_ngrok_tunnel.TunnelOnlyModeTests.test_tunnel_file_stays_while_running_then_is_removed` | 같은 WinError 193, 주소 파일 대기 만료 |
| 실패 | `test_office_bridge.ExecPermissionBridgeTest.test_exec_http_opens_codex_and_claude` | 가짜 CLI의 stdin 결과가 빈 문자열 |
| 실패 | `test_office_bridge.JobCancelTests.test_cancel_kills_running_process_and_keeps_finished_answers` | 가짜 CLI 한글 답변이 깨짐 |
| 실패 | `test_self_update.UpdateNeverHangsTests.test_run_capture_timeout_returns_and_kills_grandchildren` | 가짜 프로세스 종료 코드 1, 기대 타임아웃 코드 -1 |

Windows가 가짜 ngrok 실행에 실패하면 실제 터널 폴백에 들어가는 것을 기저 실행에서 확인했습니다. 이후 발견 테스트에는 임시 폴더의 Python 시작 훅을 적용해서, 해당 두 테스트에서만 cloudflared 설치·실행과 SSH 실행을 시험용 반환으로 대체했습니다. 두 케이스의 기존 실패는 그대로 재현됐습니다.

동결본에서는 같은 발견 명령으로 399개를 87.436초에 실행했습니다. 383개 통과, 6개 실패, 7개 오류, 3개 건너뜀입니다. 실패와 오류의 테스트 ID 13개가 위 기저 결과와 일치했습니다.

## 화면과 집중 테스트

- 신규 Python `JobsPersistenceTests`만 따로 실행해 7개가 3.455초에 통과했습니다. 갱신한 기존 테스트 2개를 포함한 집중 Python 9개, Node 무대 31개, Node 터널 9개도 통과했습니다.
- Node 신규 테스트 `동시 작업 좌석을 표시해도 초점 작업의 응답 수만 센다`는 다른 작업 좌석의 경과 시간과 진행 막대도 해당 작업 기록과 대조합니다. `같은 좌석의 초점 작업이 완료돼도 다른 실행 작업의 상태를 칠한다`는 공통 에이전트의 실행 상태를 확인합니다.
- 브라우저에서 테스트용 브리지의 임시 루프백 포트 51354로 무대를 열고 하단의 최근 작업 탭을 확인했습니다. 브리지 재시작을 거친 완료 작업 1건과 실행 중 작업 2건을 표시했습니다. 코덱스 좌석 00:46, 클로드 좌석 00:01, 초점 작업 0/1 응답을 확인했습니다.
- 브라우저에서 `/api/live`의 두 기준 시각이 같고, 각 좌석이 서로 다른 작업 ID를 사용하며, `/jobs?limit=20`이 복구 1건을 반환하는 것을 확인했습니다. `/jobs/<id>`의 합성 답변도 재조회했습니다.
- 최종 화면 `%TEMP%/office-jobs-browser-evidence-20261211/office-stage-live-history.png`. 응답 증거 `%TEMP%/office-jobs-browser-evidence-20261211/office-stage-browser-values.json`.
- 시험용 서버는 확인 뒤 닫았습니다. 운영 브리지 8765와 설치형 앱의 실운영 반영은 별도 확인이 필요합니다.
