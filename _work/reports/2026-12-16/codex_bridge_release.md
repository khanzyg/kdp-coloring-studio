# 브릿지 업데이트 검증 · 2026-12-16

용민 승인 16:36 KST. 보드 `top_1f9a11f746`. 코덱스 직접 구현·자체 검수. 외부 AI 호출 없이 격리 작업 사본, 임시 상태 저장소, 가짜 CLI를 사용했다.

| 항목 | 변경 파일 (scripts/ 기준) | 검증 |
|---|---|---|
| 멱등 접수 | pc_office_server.py, test_office_exec_queue.py | 6개 동시 POST 중 하나만 202, 나머지는 기존 ID와 200. 호출자 격리, 이력 정리 후 재시작 조회 통과. |
| 회의 대기 | pc_office_server.py, office_ui/js/panel.js, office_ui/parts/ext-panel.html, test_office_loop.py | 패널·보드 기본 900초. 단건·일반 회의·순차 회의는 겹치는 참가자 순서대로 대기. 순차 회의 종료 시 다음 회의 실행 확인. |
| 화면 | pc_office_server.py, office_ui/js/net.js, office_ui/parts/topbar.html, test_office_bridge.py, test_office_reliability.py | 재기동 후 rev 증가, 새 기동 ID, 동일 기준시각. 브라우저 응답 차단 후 정체 표시 확인. |
| 미디어 | pc_office_server.py, office_board.py, office_ui/js/panel.js, office_ui/parts/ext-panel.html | 브라우저 폼으로 시험 이미지 제출, 우체통·보드 동일 ID 확인. 잘못된 제출 4종 400. 단건 작업의 보드 답변 확인. |
| 빈 슬롯 | local_council.py, pc_office_server.py, office_ui/parts/ext-panel.html | 미연결 표시, 호출 400, 접수 0건. |
| 배포 보호 | bridge_watchdog.ps1, test_bridge_watchdog_p0.py | 기존 유휴 승인·대기 차단·보호 프로세스 검사 재사용. 배포 커밋·기본 브랜치·겹치는 변경을 먼저 검사한다. |

규칙은 `docs/03-plans/2026-12-16-codex-bridge-media.md`. 웹 진입점은 PC 오피스의 공유 안건 → 미디어 전달. 화면 캡처는 같은 폴더의 `bridge-ui/01-live.png`, `02-board.png`, `03-stale.png`다.

실행한 검사

- `python scripts/build_office_ui.py` — HTML 조립 성공.
- `python -m unittest discover -s scripts -p "test_office*.py"` — 257개 통과.
- `python scripts/test_local_council.py -q` — 79개 통과.
- `python scripts/test_bridge_watchdog_p0.py -q` — 8개 통과.
- `node --test desktop/tests/stage_logic.test.js desktop/tests/tunnel_logic.test.js` — 두 파일 통과.
- 엣지 헤드리스로 격리 서버의 새 화면·첨부 제출·정체 표시를 검증했다. 드라이브 주소는 시험 데이터다.

수정 전 재현된 오류는 `TypeError: Path.read_text() got an unexpected keyword argument 'newline'`, `AssertionError: 9 is not None`, `AssertionError: None != 'success'`, `KeyError: 'codex'`, `AssertionError: Timed out waiting for terminal`이었다. 조립 검사 호환성, 만료된 표시와 진행 정보 보존, 순차 회의 종료 후 대기열 승격을 수정했다.

운영 8765에서는 이 구현 자체가 실행 중이었다. 구현 검증 시점에는 운영을 재시작하지 않았다. 유휴 승인을 받은 뒤에만 적용할 수 있다. 운영 반영 여부는 새 프로세스의 /health 및 /api/live로 확인한다.
