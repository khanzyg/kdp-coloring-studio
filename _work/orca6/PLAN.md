# 오르카 6단계 검수와 제한 운영 · 2026-12-21 KST

5단계 시티의 실물 폰 표시는 사용자 확인이다. 이번 목표는 사무실의 화면·실행 원장·오르카를 대조하고 한 번만 실행한 결과를 말랑이가 회수하는지 확인하는 것이다. 설정 변경과 중복 출동은 금지한다.

| 단독 책임 | 파일 또는 경로 | 확인 |
| --- | --- | --- |
| 코덱스 6.2 아스트라 매우 높음 · 내구성 | scripts/office_approvals.py, office_orca_dispatch.py, test_office_orca_durability.py, output/orca6/durability | 강제 종료 후 승인과 예약의 동시 보존, 거절 시 실행 0회 |
| 코덱스 6.2 솔 중간 · 통합 경로와 표시 | scripts/test_office_orca_roundtrip.py, scripts/office_ui의 index.html, js/orca-bridge.js, styles/themes/orca-bridge.css, output/orca6/flow | 격리 4사 실험, 조회 전용 패널 |
| 코덱스 6.2 솔 중간 · 독립 화면 대조 | scripts/test_office_orca_phase6_ui.py, output/orca6/ui | 운영 GET, 원장, 브라우저 표시와 가로 넘침 |
| 코덱스 6.2 아스트라 매우 높음 · 전환 준비 | output/orca6/bridge, output/orca6/integrate.py | 8765 유휴 전환, 8770 보호, 전후 대조와 복구 분기 |
| 오르카의 코덱스 6.2 솔 높음 | 파일 쓰기 없음 | 고정 읽기 확인 1건 |
| 지휘자 | scripts/pc_office_ui.html 조립, output/orca6 직속 증거, 문서와 보드 | 승인 범위 판정, 원본 대조, 화면 적용, 게시 및 유휴 전환 개시 |

[검수 결과](../reports/2026-12-21/codex_orca_phase6.md). 다음 확인은 output/orca6/bridge/result.json의 대상과 deployed, after-comparison.json의 ok 및 logical_ledger_unchanged를 함께 본다. 미확인 시 재출동·중복 게시·강제 재시작을 하지 않는다.
