# 오르카 6단계 승인과 운영 전환 검수

읽은 스킬은 astra-playbook, avengers, claudex-route, fable-playbook, debugging-and-error-recovery, fp-check, verification-before-completion, webapp-testing, google-drive, google-sheets다. [단독 배정표](../../orca6finish/PLAN.md)의 배정값은 호스트에 지정한 값이다. 메인 세부 모델·추론 강도와 잔량은 미확인이다.

## 2026-12-22 KST 전환 전 판정

보드 356번과 우체통 364행을 대조했다. 코드 1b42c44. 실제 PC에서 [오르카 3D 시티](http://127.0.0.1:8765/#orca-city)를 연다. 증거 경로는 output/orca6finish 기준이다. 아래는 운영 전환 전의 기록이다.

| 항목 | 관측한 결과 |
| --- | --- |
| 결정 API | 별도 소유자 키와 기존 브리지 인증을 모두 요구한다. 격리 시험에서 승인·거절 200, 잘못된 키 403, 만료 410 approval_expired, 키 충돌 409 idempotency_conflict. api/report.md |
| 재개 | 격리 서버 재시작 뒤 같은 키의 동시 승인으로 대기 중인 /exec를 1회 접수하고 시험 워커를 1회 시작했다. 실행 인수 영수증의 completed와 실제 작업 완료를 구분한다. 원문 없는 단독 등록은 작업을 생성하지 않는다. |
| 폰 | 격리 브리지 및 미니앱을 연결해 375픽셀에서 승인·거절·만료·잘못된 키와 GET 재조회를 확인했다. phoneqa/real-bridge-approved-375.png, phoneqa/real-bridge-expired-375.png. 별도 호스팅 배포와 실물 기기 확인은 미실시다. |
| 운영 화면 | phoneqa/live-pc.png, phoneqa/live-pc-decisions.png. 8765 재기동 전 GET 두 건 200, 유효 승인 대기 0건, 새 4사 요청 미접수. 뭉치 인증은 현재 지휘자 말랑이와 달라 commander_required이고 버튼이 비활성이다. |
| 출동 | 격리 4사 왕복 통과. 실출동 0건, 기존 출동 2건은 정상 완료가 아니다. runs/REPORT.md. 지휘자 인증으로 한 회사씩 고정 ID를 사용한다. 다른 세 회사는 본인 승인이 필요하다. 작업자가 자기 오르카 세션에서 worker_done을 보고한다. |
| 보존 | 8765 기존 프로세스 50952, 8770 관측 44976. 작업 200건, 안건 47건, 게시글 309건, 회의록 299개, 셰프 31건, 승인 및 이벤트 각 46건. 357번 전환 전 보고는 최초 기준선 이후 한 건 추가했고 POST 201과 GET 200에서 부모·본문 일치를 확인했다. |

## 명령과 증거

~~~powershell
$py=uv python find 3.14
$env:PYTHONPATH="$PWD/output/orca-qa/deps;$PWD/scripts"
$env:QA_CHROMIUM="$env:LOCALAPPDATA/ms-playwright/chromium-1254/chrome-win64/chrome.exe"
& $py -B -X utf8 -m unittest test_office_routes test_office_callers test_office_ui_build test_office_ui_delegation test_office_ui_live_board test_office_ui_talk test_office_orca test_office_orca_cli test_office_orca_dispatch test_office_orca_http test_office_orca_lease test_office_approvals test_office_approval_http test_office_approval_decide test_office_orca_durability test_office_orca_roundtrip
& $py -X utf8 scripts/test_office_approvals_ui.py
node tests/orca-decision.cjs
python -B -X utf8 scripts/build_office_ui.py --check
python -B -X utf8 scripts/office_approval_owner.py
python -B -X utf8 output/orca6finish/bridge/release.py before
git diff --cached --check
~~~

통합 203건 통과(integration.log). 320·375픽셀 회귀 통과(phoneqa/run.log). 화면 조립 일치. 소유자 전용 키 1회 발급 후 접근 권한 보호 및 Git 제외를 확인했다. 이 키는 같은 Windows 계정으로 임의 파일에 접근하는 프로그램까지 차단하지 않는다. 사용자에게 키를 채팅으로 요청하지 않는다. 대기 작업 재개에 필요한 입력은 로컬 승인 원장에 보관한다. 접수 여부가 불분명한 중단은 수동 대조하며 재발송하지 않는다.

실패 원문 중 `AssertionError: Locator expected to contain text '등록된 승인 요청 없음'`은 지난 응답이 빈 조회에 다시 들어가던 문제였다. 현재 목록에 존재하는 행에만 과거 응답을 대조하도록 수정했다. `PermissionError: [WinError 32]`는 임시 시험 연결을 닫고 재검증했다. 최초 임시 폴더 삭제는 자동 승인 검토에서 `Rejected("approval request failed")`로 거절되어 보존했다. `original_console_identity_changed`는 생성 시각 정밀도를 맞춰 사전 검사를 다시 통과했다. `new blank line at EOF.` 두 건은 정리했다.

## 다음 대조

동일한 8765 요청의 자연 종료와 유휴 상태가 전환의 선행 조건이다. 전환기는 transition.py에서 bridge/release.py deploy를 한 번 실행한다. bridge/result.json의 deployed와 decision_route, bridge/after-comparison.json의 ok, before-orca.json과 after-orca.json을 함께 확인한다. 사후 보드 답글은 postcheck-board.json에서 단건 여부를 확인한다. 대기 상태는 재기동 성공으로 세지 않는다.

지휘자가 4사 읽기 확인 출동에서 한 회사씩 접수한다. 원장과 실제 오르카의 작업 ID, 실행권 반환, completed와 ORCA_READ_OK, 원본 앱 피드 노출을 대조한다. 본인 탭은 사용자 확인 전까지 미검증이다.
