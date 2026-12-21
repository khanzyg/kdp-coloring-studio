# 오르카 6단계 · 2026-12-21 KST

읽은 스킬은 astra-playbook, avengers, claudex-route, fable-playbook, verification-before-completion, webapp-testing, debugging-and-error-recovery, fp-check다. [단독 배정표](../../orca6/PLAN.md)의 내부 직원 4명은 호스트 지정값이다. 메인 세부 모델과 추론 강도 및 구독 잔량은 미확인이다. 오르카 작업자의 메타데이터는 6.2 솔 높음이다. 별도 과금 API를 호출하지 않았다.

## 운영 판정

PC의 [시티](http://127.0.0.1:8765/#orca-city)에서 제한 운영 · 기록 확인을 펼친다. 코드 2b29c0c. 조회만 허용하며 별도 호스팅 배포와 설정 변경은 하지 않았다. 5단계 실물 폰 확인은 사용자가 제공했다. 아래 경로는 output/orca6 기준이다.

| 검사 | 판정과 증거 |
| --- | --- |
| 상태 일치 | 운영 화면 320·375·1280px의 설치, 세션, 지휘자, 실행권, 최근 응답과 최종 상태가 API와 원장에 일치했다. ui/live/panel-320.png, ui/live/summary.json. 미니앱은 실응답을 연결한 격리 화면 ui/phone-city-375.png. 모든 진행 중 상태의 실화면 일치는 미확인이다. |
| 중복 방지 | 이번 원천 작업 1개와 출동 1개를 source-evidence.json에서 확인했다. 동일 요청 재접수와 경합은 격리 시험이다. 기존 일반 /exec와 양쪽 동시 실출동은 하지 않았다. |
| 재시작 보존 | 승인 소비와 실행권 예약 사이의 강제 종료를 재현했다. 동일 트랜잭션으로 바꾸고 재시작 후 한 번만 출동했다. 이전에 소비한 승인을 다시 열지 않는다. durability/REPORT.md. 운영 오르카 앱 재시작은 미검증이다. |
| 4사 연결 | 설치 4곳. 이번 실제 응답은 코덱스 한 곳이다. 인증된 말랑이의 요청을 확인하고 기존 사무실의 내부 dispatch 함수를 사용했다. 운영 HTTP 출동 경유와 클로드·제미나이·그록 실응답은 미확인이다. 격리 HTTP에서는 CLI와 본인 확인을 모의 처리했다. flow/QA.md. |
| 승인과 거절 | 승인 원장 41건은 만료 상태다. 실물 폰 입력 증거가 없고 can_decide=false다. 격리 승인·거절·영수증 회복만 통과했다. 거절시 실행 0건이다. |
| 결과 회수 | returned.json의 작업자 응답 ORCA_READ_OK와 운영 API 일치. 지휘자의 완료 요청은 실패했다. 정리 후 terminal.json은 출동 cancelled, 작업 failed, 직원 stopped, 터미널 released다. 응답과 성공 판정을 분리한다. |
| 보존·게시 | 시작 때 최근 작업 200개, 47안건 306글, 회의록 298개, 셰프 31작업 1,286사건. before-board.json 및 after-comparison.json에서 기존 기록 누락·변경·미확인 각 0건. 승인 원장, 기존 출동과 실행권, 정적 설정 불변. 343번에 354번 한 건 추가, POST 201과 GET 200, 본문·부모 일치. board-publish.json. |

## 명령과 결과

~~~powershell
$py = uv python find 3.14
$env:PYTHONPATH="$PWD/output/orca-qa/deps;$PWD/scripts"
$env:QA_CHROMIUM="$env:LOCALAPPDATA/ms-playwright/chromium-1254/chrome-win64/chrome.exe"
node --check scripts/office_ui/js/orca-bridge.js
python -B -X utf8 scripts/build_office_ui.py --check
& $py -B -X utf8 scripts/test_office_orca_phase6_ui.py --phone
& $py -B -X utf8 scripts/test_office_orca_phase6_ui.py --candidate
& $py -B -X utf8 scripts/test_office_orca_phase6_ui.py --live
& $py -B -X utf8 -m unittest test_office_ui_build test_office_ui_delegation test_office_ui_live_board test_office_ui_talk test_office_orca test_office_orca_cli test_office_orca_dispatch test_office_orca_http test_office_orca_lease test_office_approvals test_office_approval_http test_office_orca_durability test_office_orca_roundtrip
git diff --check HEAD~ HEAD
~~~

조립·후보·운영 검사와 통합 117건 통과. integration.log. 지휘자는 python -B -X utf8 - 에서 이전 records.snapshot과 compare, dispatch.dispatch, cli.inspect_run, dispatch.sync, dispatch.stop, build_office_ui.build와 os.replace, records.get을 사용했다. 출동 시도와 접수는 attempt-*.json, receipt-*.json, admission.json으로 구분한다. 같은 작업을 반복하지 않는다.

오류와 처리 내역은 다음과 같다.

- 강제 종료 전 재현은 AssertionError: None != 'running' : {'error': 'already_claimed'}였다. 수정 후 격리 6건 통과.
- 별도 /api/orca/leases, /api/orca/executions는 HTTP Error 404: Not Found였다. /api/orca 응답에서 두 필드를 대조했다.
- 첫 사전 검사에서 AssertionError가 발생했다. 터널 상태 파일이 주기적으로 갱신되므로 고정 설정과 경로를 별도 대조했다. 이때 출동 0회였다.
- task-update --status completed 응답에서 저장한 값은 {"ok": false, "code": null}이다. 허용 목록 밖 오류 원문은 수집하지 않았다. 같은 완료 명령이나 출동을 반복하지 않았다.
- 전환 사전 검사의 nonreleased_leases는 작업 자원 회수 후 해소했다. 보조 ngrok는 403 ERR_NGROK_725, 주력 Tailscale과 Cloudflare는 200이었다.
- 첫 후보 화면 검사는 운영 상태 변경으로 중단했다. 안정화 뒤 세 폭을 다시 검사했다. 첫 git 검사 new blank line at EOF 두 건을 정리하고 통과했다.

## 인계

현재 작업은 8765 자손이다. 이 보고서 시점에는 서버 수정의 운영 검증이 남았다. output/orca6/target.txt의 커밋과 bridge/release.py before 결과를 대조하고 deploy는 유휴 시 한 번만 실행한다. 서비스 상태, 원장, 설정과 보호 대상 8770을 대조한 bridge/result.json과 bridge/after-comparison.json이 둘 다 통과해야 전환 성공이다. 셰프 접수는 별도 잠금이므로 전후 대조한다. 다음 단계는 실물 폰 본인 인증 경로 확보, 거절·승인 실입력 대조, 작업자가 정상 종료를 보고하는 4사 시험이다.
