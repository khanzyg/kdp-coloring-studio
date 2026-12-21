# 오르카 5단계 검수 · 2026-12-21 KST

읽은 스킬은 astra-playbook, avengers, claudex-route, fable-playbook, frontend-design, webapp-testing, verification-before-completion이다. [배정표](../../orca5/PLAN.md)의 코덱스 6.2 솔 중간 3명은 호스트에서 지정했다. 메인 대화의 세부 모델과 강도는 미확인이다.

## 운영 확인

- 로컬 커밋 30796c1. PC 협업 사무실의 테마 메뉴에서 오르카 3D 시티를 연다. 바로 가기는 http://127.0.0.1:8765/#orca-city 이다. 요청 시 읽는 조립 HTML만 원자 교체했다. 로컬과 주력 외부의 HTML에서 서버 주입 부분을 분리해 파일과 대조했다. 서버 재시작과 원격 Git 푸시는 없었다.
- 아이소메트릭 SVG에 지휘 본부 2곳과 회사 4곳을 그렸다. 헤드셋은 고정 대표 캐릭터다. 근무 직원은 실제 활동 중인 출동 ID를 중복 제거한 수로, 개별 직원의 신원은 제공되지 않는다. 그림은 회사당 직원 최대 3명, 이동 및 대기 차량은 각각 대표 1대다. 상세 수치는 별도로 표시한다. 실제 응답에서 기존 출동은 취소, 승인 41건은 만료였다. 운행과 대기는 격리 응답에서 확인했다.
- 운영 화면은 output/orca5/qa/bridge-live/city-320.png, city-375.png, city-1280.png로 확인했다. 미니앱의 오르카 탭에서 3D 시티와 목록을 전환한다. 외부 실응답 화면은 output/orca5/qa/external/live-320.png 및 live-375.png다. 모의 전환은 같은 폴더의 running-375.png, approval_required-320.png, offline-320.png로 확인했다. 승인 알림 전용 공간은 output/orca5/state/notice/city-notice-320.png 및 city-notice-375.png에 남겼다.
- output/orca5/after-comparison.json 기준 작업 200건, 보드 글 305건, 회의록 297개, 셰프 작업 31건과 사건 1,286건의 누락·변경·미확인 각 0건. 설정과 승인·출동 기록 불변. 8765 PID 66012, 8770 PID 44976 유지. 전환 확인 후 안건 top_82b95a70ef의 343번에 353번으로 보고했다. POST 201, GET 200, 본문과 부모, 단일 게시 일치. output/orca5/board-publish.json에 영수증을 보관했다.

## 실행 기록

```powershell
$py = uv python find 3.14
$env:PYTHONPATH="$PWD/output/orca-qa/deps;$PWD/scripts"
node --check scripts/office_ui/js/orca-bridge.js
& $py -B -X utf8 scripts/test_office_orca_city_ui.py
& $py -B -X utf8 scripts/test_office_orca_city_ui.py --external
python -B -X utf8 output/orca5/qa/bridge.py --candidate
python -B -X utf8 scripts/build_office_ui.py --check
python -B -X utf8 output/orca5/qa/bridge.py
& $py -B -X utf8 -m unittest test_office_ui_build test_office_ui_delegation test_office_ui_live_board test_office_ui_talk test_office_orca test_office_orca_cli test_office_orca_dispatch test_office_orca_http test_office_orca_lease test_office_approvals test_office_approval_http
git diff --check HEAD~ HEAD
```

모두 통과했다. 첫 UI 30건 중 공용 파일 3개 검사에서 `AssertionError: False is not true`가 발생했다. 공용 조각의 허용 목록과 원문이 한 번씩 포함되는지 검사하도록 수정 후 통합 110건이 통과했다. 실행 환경은 기존 3.14 의존성을 사용했다. 375px 알림 검사에서 이전 세션의 자동 진입으로 버튼 클릭이 시간 초과됐다. 새 임시 저장소에서 진입 상태를 판별해 재검했다.

전환은 `python -B -X utf8 -`에서 build_office_ui.build 결과와 사전 검수본, 이전 HEAD의 UI를 대조하고 os.replace로 적용했다. 이전 파일은 output/orca5/phase4-ui.html에 보관했다. 기록 대조와 게시에는 기존 output/orca2/records/records.py의 snapshot, compare, records.get을 사용했다. 인증값은 보고서에 남기지 않았다.

## 남은 확인

피클 hyeobeob-samusil의 별도 호스팅 배포 경로가 작업 공간에 없다. 해당 환경에 ai-office-mini 변경분을 반영한 뒤 실물 폰에서 재확인해야 한다. 실제 신규 출동·승인과 6단계는 수행하지 않았다.
