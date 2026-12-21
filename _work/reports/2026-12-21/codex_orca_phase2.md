# 오르카 2단계 구현과 운영 전환 조건

읽은 스킬은 astra-playbook, avengers, claudex-route, fable-playbook이다. 지휘 코덱스 6.3 아스트라 높음과 [담당별 배정](../../orca2/PLAN.md)의 실제 모델·추론 강도를 실행 기록에서 대조했다.

## 구현

브리지 상태 파일 옆 전용 SQLite에 지휘자 한 명과 작업별 실행권을 보관한다. 최초 상태는 미지정이다. 현재 지휘자가 명시적으로 넘기면 감시자가 바뀌고 실행 ID는 보존된다. 부재 처리는 운영자 전용이며 실행 ID 전체를 다시 읽고 원장 버전까지 대조한다.

신뢰된 내부 호출만 가능하다. 주체와 재확인 함수는 서버가 검증해 공급하는 계약이다. HTTP에는 조회만 공개한다. 실제 실행, 승인·거부, 취소, 설정 변경, 지휘자 임의 지정과 기존 실행의 자동 등록은 하지 않았다. 실제 실행 경로와의 연결은 이번 범위에서 제외했다.

변경 파일은 .gitignore, scripts/office_orca_lease.py, scripts/pc_office_server.py, scripts/test_office_orca.py, scripts/test_office_orca_lease.py, scripts/test_office_orca_ui.py, ai-office-mini/app.py, index.html, orca.css, orca.js이다.

## 검사

아래 단위·회귀 125건과 별도 경합 반복 80회가 통과했다. 실제 Git 공통 디렉터리를 공유하는 서로 다른 저장소 ID와 윈도우 확장 경로의 중복 선점을 재현하고 차단했다. 별도 서버 재시작 시험에서도 인수인계 후 지휘자와 실행 ID가 유지됐다. DB가 사라지면 미확인으로 응답했다.

~~~powershell
$env:PYTHONPATH=(Resolve-Path scripts).Path
python -B -X utf8 -m unittest test_office_orca_lease test_office_orca test_office_routes test_office_ui_live_board test_office_ui_delegation test_office_ui_build test_office_callers 2>&1 | Select-String -Pattern '^Ran |^OK$|^FAIL|^ERROR'
node --check ai-office-mini/orca.js
git diff --check -- ai-office-mini scripts
$env:PYTHONPATH=(Resolve-Path output/orca-qa/deps).Path
$env:QA_CHROMIUM="$env:LOCALAPPDATA/ms-playwright/chromium-1254/chrome-win64/chrome.exe"
& (uv python find 3.14) -B -X utf8 scripts/test_office_orca_ui.py --coordination-fixtures
& (uv python find 3.14) -B -X utf8 scripts/test_office_orca_ui.py
& (uv python find 3.14) -B -X utf8 output/orca2/mobile/check.py --preflight local
python -B -X utf8 output/orca2/records/records.py baseline
python -B -X utf8 output/orca2/integrate.py before
python -B -X utf8 output/orca2/bridge/release.py before
~~~

최초 기본 브라우저 오류 BrowserType.launch: Executable doesn't exist. 설치된 크로미움 경로를 지정했다. 첫 모바일 검사에서 FAIL 320px: upstream Orca query failed (unknown)이 발생했다. 재검사에서 320·375px 모두 실제 조회 성공, 설치 도구 4개, 실행 1건, 작업 0건이었다. 기존 호출자 시험이 임시 명부용 토큰을 한 차례 콘솔에 출력해 이후 요약만 필터링했다.

화면 진입은 협업 사무실 상단 오르카 버튼 또는 하단 오르카 탭이다. 격리 DB 실조회 화면은 output/orca2/mobile/preflight-local/20261221-134811-460465/roles-375.png, 지정·미확인·해제 예시 화면은 output/orca2/ui/coordination-320.png이다.

## 운영

운영 사전 기준은 안건 47건, 글 296건, 최근 작업 200건, 회의 파일 284개, 셰프 작업 31건과 이벤트 1,286건이다. 대조 누락·변경 0건이었다. 현재 활성 요청 1건 때문에 유휴 검사 종료값 20이 발생했다. 로컬 및 테일스케일·클라우드플레어 200, 엔그록 403 ERR_NGROK_725, 기존 인증 오르카 조회 200과 미인증 401을 확인했다.

이 문서는 재시작 전 기록이다. 운영 전환 뒤 output/orca2/bridge/result.json, output/orca2/after.json, output/orca2/ui.json, output/orca2/records/post-verification.json과 안건 top_82b95a70ef의 회신을 대조한다. 셰프는 별도 접수 잠금이 없어 직전과 직후 상태를 비교한다. 복구 시 기존 브리지 버전을 실행하고 변경된 소스는 보존한다. 별도 호스팅된 피클과 실제 휴대폰은 확인하지 못했다.
