# 오르카 6단계 마무리 · 2026-12-22 KST

공유 보드 top_82b95a70ef, bm_0c40c3bda5와 우체통 364행이 기준이다. 인증된 단건 요청에서 직원 배정을 승인했다. 이 승인은 폰 사용자나 현재 오르카 지휘자의 인증을 대신하지 않는다. 유료 호출, 다른 저장소 수정, 8770 조작, 같은 요청의 반복 발송을 하지 않는다.

| 업무 | 코덱스 담당과 강도 | 단독 쓰기 | 검증 |
| --- | --- | --- | --- |
| 결정과 재개 | 6.2 아스트라 높음 | scripts의 pc_office_server, office_approvals, office_approval_owner, office_callers, office_routes, office_permissions와 결정 시험, output/orca6finish/api | 인증, 410, 경합과 재개 1회 |
| 승인 화면 | 6.2 솔 중간 | scripts/office_ui, 조립 HTML, ai-office-mini, 화면 시험과 output/orca6finish/ui | 성공 전 재조회, 만료, 대상과 결과 표시 |
| 오르카 출동 | 6.2 아스트라 높음 | scripts/office_orca, office_orca_cli, office_orca_dispatch와 해당 출동·왕복 시험, output/orca6finish/runs | 작업자 본인 완료 통보, 4사 고정 응답, 실제 원장과 구분 |
| 독립 폰 검증 | 6.2 솔 중간 | scripts/test_office_approvals_ui.py, scripts/test_office_orca_ui.py, output/orca6finish/phoneqa | 375픽셀 UI와 격리 브리지·중계·원장, 운영 화면 조회 |
| 전환 검사 | 6.2 아스트라 매우 높음 | output/orca6finish/bridge, output/orca6finish/integrate.py | 유휴 확인과 전후 대조, 구버전 복구 준비 |
| 통합 판정 | 메인 | 배정표, 검수 기록, 커밋, 보드 보고 | 작업 버전과 증거 확인 |

공용 원본은 C:/Users/YongMin/.agents/skills/ 아래의 astra-playbook, avengers, claudex-route, fable-playbook이다. 장애 재현과 검증에는 debugging-and-error-recovery, fp-check, verification-before-completion을 쓰고 화면에는 webapp-testing을 쓴다.

운영 전환은 현재 요청이 종료되고 전체 큐와 실행권이 비었을 때만 한다. 직전과 직후의 오르카 원장·응답, 승인 기록, 작업, 안건과 글, 회의록, 셰프 기록을 대조한다. 누락, 원인 미상 변경, 확인 불가가 하나라도 있으면 통과시키지 않는다. 실제 4개 회사가 각각 완료하고 피드에서 확인되기 전까지 전체 완료를 선언하지 않는다.

진행 결과와 다음 검사 순서는 [검수 보고서](../reports/2026-12-22/codex_orca_phase6_finish.md)에 있다.
