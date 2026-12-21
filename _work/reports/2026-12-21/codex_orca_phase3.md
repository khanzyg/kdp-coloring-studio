# 오르카 3단계 승인 기록과 운영 전환 · 2026-12-21

[확인] 실행 기록상 코덱스 6.3 아스트라 높음 지휘, 6.2 아스트라 높음 3명과 6.2 솔 중간 1명. 읽은 스킬은 astra-playbook, avengers, claudex-route, fable-playbook, verification-before-completion과 화면 담당 webapp-testing이다. 배정은 _work/orca3/PLAN.md에 있다.

[확인] scripts/office_approvals.py의 SQLite 원장과 pc_office_server.py, office_callers.py, office_routes.py, chef/api.py, chef/approvals.py를 연결했다. 요청자는 서버 인증값에서 얻는다. 지문에는 대상, 권한과 작업 내용을 묶는다. 최초 결정만 유지하고 변경하면 기존 승인을 취소한다. 승인과 일회 소비, 작업 접수 영수증은 분리한다. 승인된 작업을 다시 접수하면 같은 번호를 반환한다. 소비 후 응답이 없으면 자동 재실행하지 않는다. 오르카는 register_orca의 내부 조회 계약과 모의 전송만 검증했다. 실제 전송은 없다.

[확인] 공유 인증으로 사람을 판별할 수 없어 실제 승인과 거절, 셰프 자동 위임을 잠갔다. 과거 셰프 처리 31건은 보존하고 새 권한으로 옮기지 않는다. 자유 문장 위험 분류는 명시 행위와 표현에 근거한다. 임의 자연어 명령의 모든 의미를 포괄하거나 작업자의 운영체제 권한을 제한하지 않는다. 인증과 실행 권한 격리를 검증하기 전 실제 출동을 연결하지 않는다.

[확인] 2단계 회귀 125건, 원장 11건, 독립 HTTP 5건, 실행 권한 23건, 셰프 195건을 각 시험군에서 확인했다. 기존 셰프 API 시험은 독립형 모의 환경이며 통합 권한은 별도 시험한다. 일부 윈도우 임시 폴더의 instance.lock 정리 경고가 있었다. 긴 작업 ID가 가려져 재접수 확인에 실패한 첫 시험은 서버 작업 번호 형식만 허용한 뒤 28건 통과했다.

[확인] ai-office-mini의 오르카 및 총괄셰프 안 통합 톡방 승인대기 탭을 연결했다. 320·375px 대기, 빈 목록, 오류, 넘침, 알림 ID 중복 제거 및 격리 서버 실등록을 검증했다. 화면은 output/orca3-ui/real-bridge-pending-375.png, talk-approval-320.png, empty-375.png다. 브라우저 저장소가 차단되면 현 세션에서만 알림을 중복 제거한다. 설치된 오르카의 기본·orchestration 도움말에서 작업별 알림 억제는 확인되지 않았다.

[확인 필요] 운영 8765의 자식 요청과 대기열 종료 전에는 전환 불가. output/orca3/OPERATIONS.md 절차로 유휴 전환 후 bridge/result.json, records/after-comparison.json, ui.json 및 board-publish.json을 대조한다. 실패 시 이전 버전 복구를 확인한다. 실물 폰·호스팅 화면·본인 인증과 실제 입력·오르카 영수증은 별도 확인 대상이다.
