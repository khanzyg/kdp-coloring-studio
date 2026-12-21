읽은 스킬 · astra-playbook, avengers, claudex-route, fable-playbook, frontend-design, webapp-testing, verification-before-completion

# 오르카 1단계 조회 전용 연동

2026-12-21 10:42 KST 보드 `top_82b95a70ef` 338번 승인. 기준 실측은 `job_385d4fdd9932`다.
담당과 쓰기 범위는 [공용 배정표](../../SKILLS_SHARED.md)에 있다. 세 명에게 각각 브릿지, 인앱, 격리 시험을 맡겼다. 유료 호출과 재위임은 없다.

## 통합 기준

- 인앱 서버가 인증한 GET /api/orca만 사용한다. 원본은 오르카다. 설치 감지와 실행 상태를 구분한다.
- 모드와 테마만 기존 ui_settings에 남긴다. 생성·출동·승인·거절·취소·오르카 설정 변경은 금지한다.
- 기존 운영 작업을 보존한다. 격리 환경에서 실제 조회와 화면, 재시작을 확인하고 배포 검증은 따로 기록한다.
- 다음 단계에서 인앱 임대 원장과 중복 방지, 승인 전달, 취소 지원 여부를 검증하기 전까지 실행 권한은 열지 않는다.

## 검수 결과

**로컬 인앱 실조회 통과. 운영 배포 미확인.** 메인 세션은 코덱스 6.3 아스트라 높음이다. 세 직원의 실제 세션 모델과 추론 강도는 배정표와 일치했다. 잔여 사용량은 확인하지 못했다.

1. [이 PC 미리보기](http://127.0.0.1:18879/)의 상단 오르카 버튼을 누른다. 이 서버는 오르카 실제 조회와 격리한 화면 설정만 허용한다. 브리지 모드로 돌아가면 원래 사무실 모드가 열린다. 기존 서비스와 다른 임시 서버이며 프로세스를 종료하면 미리보기 DB도 정리된다.
2. `scripts/office_orca.py`가 사용자 홈 아래 `AppData/Local/Programs/orca/resources/bin/orca.exe` 절대 경로를 지정한다. `scripts/office_routes.py`, `scripts/office_callers.py`, `scripts/pc_office_server.py`가 조회 권한과 Bearer 인증을 검사한다. 명령은 고정 인자 배열이며 껍데기 셸을 거치지 않는다. 화면에는 작업 설명, 대화 본문, 경로, 인증값을 전달하지 않는다.
3. `ai-office-mini/app.py`가 고정 경로만 중계하며 기존 화면 DB에 모드와 기본 테마를 저장한다. `index.html`, `orca.js`, `orca.css`는 12초 간격 조회와 30초 지연 표시를 구현한다. 3D 시티는 5단계 예정 표시만 제공한다.
4. 실측은 설치 4명, 완료 세션 코덱스 2건·클로드 1건·그록 1건, 제미나이 세션 없음이다. 안티그래비티는 따로 집계한다. 구형 Run 1건에 상태가 없어 상태 미제공으로 표시했다. Task·Worker·Gate는 모두 0건이다. 미사용 요청 UUID는 absent였다.
5. `scripts/test_office_orca.py`와 `scripts/test_office_routes.py`에서 명령·경로를 검사했다. 인증 누락과 오류 401, 입력 오류 400, 인증한 POST 404였다. 금지 명령·비정상 인자 거절 시 프로세스 호출은 0회였다. 빈 목록이 아닌 Task·Worker·Gate는 가상 입력으로만 검증했다.
6. `scripts/test_office_orca_ui.py`에서 격리 브릿지와 인앱 서버를 새 인스턴스로 교체하고 새 브라우저에서 설정 복원과 실제 재조회를 확인했다. 게이트웨이 502, 터널 오류 3200, CLI 실패, 부분 응답, 인증 실패와 31초 지연을 격리 재현했다. 모바일 상단 도구가 잘리는 문제를 고치고 320·375px 양쪽 모드에서 버튼 중심을 누를 수 있는지 확인했다.

화면 증거는 로컬 `output/orca-qa/`의 `entry-320-chef.png`, `entry-mobile.png`, `orca-375.png`, `orca-375-settings.png`, `orca-1280.png`다. 실제 휴대폰과 외부 배포본은 확인하지 않았다.

## 실행 기록과 재현

각 CLI 조회에 `--environment local --json`을 사용했다. `status`, `agent installed`, `agent list`, `orchestration` 아래 `run-list`, `run-show --id run_legacy_local`, `task-list --run run_legacy_local`, `worker-list`, `gate-list --run run_legacy_local`, `request-show --request <미사용 UUID>` 모두 성공했다. 오르카 쓰기 명령은 호출하지 않았다.

아래 단위·회귀 104건과 브라우저 통합 검사는 각각 종료 코드 0이었다. 기본 파이썬의 `ModuleNotFoundError: No module named 'flask'`는 작업 공간의 격리 의존성으로 해결했다. 백그라운드 실행 시도는 `Rejected("approval request failed")`로 거절되어 같은 실행기를 직접 실행했다. 로컬 화면과 API 모두 HTTP 200이었다.

```powershell
$env:PYTHONPATH=(Resolve-Path scripts).Path
python -B -X utf8 -m unittest test_office_orca test_office_routes test_office_ui_live_board test_office_ui_delegation test_office_ui_build test_office_callers
node --check ai-office-mini/orca.js
git diff --check -- ai-office-mini scripts
$env:PYTHONPATH=(Resolve-Path output/orca-qa/deps).Path
$env:QA_CHROMIUM="$env:LOCALAPPDATA/ms-playwright/chromium-1254/chrome-win64/chrome.exe"
& (uv python find 3.14) -B -X utf8 scripts/test_office_orca_ui.py
& (uv python find 3.14) -B -X utf8 scripts/test_office_orca_ui.py --preview --port 18879
```

## 운영 경계와 다음 단계

운영 8765의 활성 작업 1건이 이번 위임이었다. 기존 8765와 8770 프로세스는 그대로 유지했다. 운영 반영 전 배포 인앱과 이 저장소 버전을 대조하고 유휴 시점에 운영 브릿지와 배포 인앱의 인증 조회를 확인해야 한다. 이번 시험은 오르카 런타임 자체를 중지하지 않았다.

2단계 전 작업별 실행 엔진과 임대 소유권을 고정한다. 멱등 키가 확인되지 않은 상태에서 중복 요청과 응답 유실을 재현하고, 사람 승인·거부와 영수증의 일치 여부를 검증한다. 취소 명령이 없는 경우의 중단·복구 절차와 별도 실행 승인이 필요하다.

보드 `top_82b95a70ef` 승인 글 338번에 결과 339번 `bm_7de9fb2c77`을 등록했다. POST 201, GET 200, 본문·답글 대상 일치 1건이다.
