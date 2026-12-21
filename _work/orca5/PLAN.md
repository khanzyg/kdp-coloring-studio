# 오르카 5단계 · 2026-12-21

기준 b27d45b. 승인된 협업 사무실 안에서만 도시를 추가한다. 설정, 서버 재시작, 실제 출동과 승인, 6단계는 제외한다. 공용 스킬 원본은 C:/Users/YongMin/.agents/skills/에 있다.

| 담당 | 입력과 단독 산출물 | 합격 기준 |
| --- | --- | --- |
| 코덱스 6.2 솔 중간 · 도시 | 상태 모델을 받는 ai-office-mini/orca-city.js와 orca-city.css, output/orca5/art | 6개 건물, 업무와 승인에 따른 차량과 신호, 동작 줄이기 |
| 코덱스 6.2 솔 중간 · 상태 | ai-office-mini의 index.html, orca.js, orca.css, approvals.js, app.py, orca-city-model.js | 오르카·승인 피드, 미확인·만료·중지 처리, 화면 전환 |
| 코덱스 6.2 솔 중간 · 시험 | scripts/test_office_orca_city_ui.py, output/orca5/qa | 320·375px 실응답과 모의 상태 분리, 넘침과 오류 검사 |
| 지휘자 | 브리지 화면 조립·통합, 배포 판정, 기록, 보드 | 8765 요청마다 읽는 UI만 반영, 8770 보호, 원장 대조 및 보드 재조회 |

운영 직전까지 후보를 메모리에서 조립한다. 기존 UI 파일과 기준 버전이 다르면 중지한다. 운영 확인이 실패하면 이번에 쓴 파일인지 확인하고 직전 UI를 복원한다. 기록 기준선은 output/orca5/baseline.json에 둔다.
