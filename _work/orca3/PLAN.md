## 오르카 3단계 승인 기록 통합 · 2026-12-21

지휘자는 코덱스 6.3 아스트라 높음. 승인 근거 14:36 KST, 안건 top_82b95a70ef. 기존 브리지 작업의 종료 후에만 유휴 배포한다. 8770은 보호하며 오르카 실행과 설정 변경은 금지한다. 공용 원본 C:/Users/YongMin/.agents/skills/의 astra-playbook, avengers, claudex-route, fable-playbook, verification-before-completion 기준을 적용한다.

| 담당 | 단독 쓰기 범위 | 입력과 검증 |
| --- | --- | --- |
| 원장 · 코덱스 6.2 아스트라 높음 | scripts/office_approvals.py, scripts/chef/api.py, scripts/chef/approvals.py 및 관련 단위 시험 | 동시 결정, 일회 소비, 신원 차단, 만료, 모의 영수증과 재시작 |
| 화면 · 코덱스 6.2 솔 중간 | ai-office-mini, scripts/test_office_orca_ui.py, scripts/test_office_approvals_ui.py, output/orca3-ui | webapp-testing 기준. 320·375px 대기·빈 상태·장애·알림 중복 |
| 전환 · 코덱스 6.2 아스트라 높음 | output/orca3 | 2단계 안전 배포기, 기준선 대조와 실패 복구, 인증·터널·보드 재조회 |
| 지휘자 | 서버·경로·권한 통합, 통합 검사, 기록과 커밋 | 인증 없는 결정 차단과 125건 회귀, 운영 증거 최종 검수 |
| 서버 경계 검증 · 코덱스 6.2 아스트라 높음 | scripts/test_office_approval_http.py, scripts/test_office_bridge.py | 별도 격리 HTTP에서 승인 전 생성 0회, 승인 후 1회와 재접수 대조 |

운영 8765 자식인 현재 요청과 대기 작업을 중단하지 않는다. 유휴 후 output/orca3/bridge/result.json과 보드 재조회로 확인한다. 본인 인증, 실물 폰, 실제 오르카 영수증은 독립 확인 전까지 미확인이다.
