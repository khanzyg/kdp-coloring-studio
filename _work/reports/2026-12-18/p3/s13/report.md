# P3-S13 보고 — three 레거시 번들 경계 + 고아 ngrok 자동 정리

- 담당: 클로드 (요청 모델 claude-fable-5-2, 관측 claude-fable-5-2) · 2026-12-18 KST · job_ee374c6e17fd t13
- 읽은 스킬: ponytail(세션 기본). threejs·verification-before-completion 등 전역 스킬 본문은 시간 제한(800초)으로 **열지 않음**.
- 판정: 엔진·문서·테스트 완료. 화면 변화 없음(회귀 0 이 목표라 새 화면 진입점 없음). headless 실측은 **미확인**.

## 1. 변경 파일:줄

| 파일 | 줄 | 내용 |
| --- | --- | --- |
| `desktop/stage/vendor/BUNDLE.md` | 신규 | r128 번들 경계·파일 8개 sha256·분리 규칙·0.187 선행조건 |
| `desktop/stage/index.html` | 290–302 | 번들 블록 시작/끝 주석만 추가. `<script>` 15개·순서·속성 무변경 |
| `desktop/tests/world3d_regression.test.js` | 신규 | 회귀 테스트 7건 |
| `scripts/launch_office.py` | 419–518 | `_ngrok_targets_port`, `orphan_ngrok_pids`(439), `_list_process_rows`, `_kill_pid`, `cleanup_orphan_ngrok`(500) |
| `scripts/launch_office.py` | 786–788 | `open_tunnel` 의 ngrok 기동 직전 호출(페일오버 상태 파일이 있으면 건너뜀) |
| `scripts/bridge_watchdog.ps1` | 130–163 | `$ngrok8765`(132) 매칭 확장, `Get-NgrokAgents` 가 사용, `Clear-OrphanNgrok`(139) 추가 |
| `scripts/bridge_watchdog.ps1` | 581–583 | 재시작 경로 `Get-CleanupPlan` 직전 호출 |
| `scripts/test_ngrok_tunnel.py` | 61–64, 650–702 | 실제 프로세스 조회 차단 패치 + `OrphanNgrokTests` 5건 |

무수정: `desktop/stage/world3d.js`, `desktop/stage/vendor/three.min.js`(sha256 `7ae04663…1933e9`, 603,451 B), `ai-office-mini/vendor/three.min.js`.
`test_office_tunnel.py`·`test_office_tunnel_failover.py`·`test_tunnel_state.py` 는 고칠 필요가 없어 그대로 뒀다.

## 2. 번들 경계

- 레거시 무대 = `desktop/stage/vendor/` 8개 파일(three r128 + shaders 2 + postprocessing 4 + utils 1). 로드는 `index.html` 290–301 한 블록, 순서 고정.
- 미니앱 = `ai-office-mini/vendor/three.min.js`(r160). 경로·페이지·전역이 겹치지 않는다.
- 파일 이름 변경·사본 생성은 하지 않았다. 이미 폴더가 나뉘어 있어 경계를 **문서 + 해시 고정 테스트**로 못박는 쪽이 회귀 위험이 가장 작다.
- world3d.js 의 r128 전용 API 사용(`outputEncoding`·`mergeBufferGeometries`·`Clock`) 5줄 확인(grep 개수). 0.187 이행은 하지 않았고 선행조건 6개를 BUNDLE.md 에 적었다.

## 3. 회귀 검증 (실행 결과)

| 명령 | 결과 |
| --- | --- |
| `node desktop/tests/world3d_regression.test.js` | 7 passed |
| `node desktop/tests/stage_logic.test.js` | 36 passed |
| `node desktop/tests/tunnel_logic.test.js` | 9 passed |
| `node --check desktop/stage/world3d.js` · `stage.js` | 구문 OK |
| `python -B -m unittest discover -s scripts -p "test_ngrok_tunnel.py"` | 48 OK (skipped 4) — 신규 5건 포함 |
| `… -p "test_office_tunnel.py"` | 29 OK |
| `… -p "test_office_tunnel_failover.py"` | 13 OK |
| `… -p "test_tunnel_state.py"` | 8 OK |
| `pwsh` 파서(`Parser::ParseFile`) `bridge_watchdog.ps1` | 오류 0 |

world3d 회귀 테스트가 고정하는 것: vendor 8개 sha256 = BUNDLE.md, 미니앱 r160 과 다른 파일, index.html 로드 순서(번들 8 → world3d.js, three 1회, CDN 0), VM 로드 시 `THREE.REVISION === '128'` + 애드온 7종 + `mergeBufferGeometries`/`sRGBEncoding`, `StageWorld` 함수 11개 + `ready` 게터(초기 false), CAST 5인·GUESTS 2, THREE 없을 때 폴백.

## 4. 고아 ngrok 정리 규칙

1. 후보는 **8765 대상 ngrok 만**: `127.0.0.1:8765`·`localhost:8765`·`[::1]:8765`·`ngrok http 8765`·`http://…:8765`. `18765`·`8770`·`3000 --url=…8765…`·`10.0.0.1:8765` 는 불일치(pwsh 로 정규식 7건 실측).
2. 제외: 우리가 띄운 자식(`keep_pids`), 부모가 살아 있는 `launch_office.py`/`office_tunnel_failover.py`/`pc_office_server.py` 소유.
3. 절대 제외: 8770 수신 프로세스와 그 자식(`protected_pids`, watchdog 은 `Get-PortOwners 8770`). cloudflared·tailscale·파이썬 서버는 이름에서 걸러진다.
4. 조회·종료 실패는 삼키고 로그 한 줄. 기동·재시작을 막지 않는다.
5. `.office_bridge.failover.json` 이 있으면(페일오버가 터널 관리 중) 양쪽 모두 정리를 건너뛴다 — 그 ngrok 은 부모가 이미 끝난 정상 터널이라 고아로 오판될 수 있다.

watchdog 쪽 효과: 고아 ngrok 이 있으면 기존 `Get-CleanupPlan` 이 "검증된 브리지 트리 밖 프로세스"로 보고 `defer` 로 재시작을 계속 미뤘다. 계획 직전에 치워 그 지연을 없앤다.

## 5. 미확인·한계

- **headless Chromium 실측(StageWorld.ready·debugCenter·스크린숏) 미확인** — 시간 제한으로 생략. VM 테스트는 WebGL 렌더를 돌리지 않는다.
- `Clear-OrphanNgrok`·`_list_process_rows`·`_kill_pid` 의 **실제 프로세스 대상 실행 미확인**(8765 무접촉 규칙 때문에 실기 실행 안 함). 파서 검사 + 순수 함수 테스트 + 정규식 실측까지만.
- watchdog `Clear-OrphanNgrok` 은 재시작 경로에만 있다. 터널 reopen 경로(`tunnel/restart`)가 `open_tunnel` 을 타서 Python 쪽 정리가 맡는다는 연결은 **확인하지 못했다**.
- 부모 pid 재사용: Python 쪽은 생성 시각을 비교하지 않는다(오판해도 '안 죽이는' 방향). watchdog 은 `CreationDate` 로 비교한다.
- 수동으로 터미널에서 `ngrok http 8765` 를 띄워 둔 경우도 고아로 보고 종료한다(과제 정의대로).
- 교차 리뷰 서브에이전트는 돌리지 않았다. r1·r2 검수에 맡긴다.
- `_work/COLLAB_LOG.md` 한 줄은 write_scope 밖이라 쓰지 않았다 — 코디네이터가 추가해야 한다.

## 6. 다음 행동

1. r1/r2: `desktop/stage/index.html` 을 headless 로 열어 `StageWorld.debugCenter()` 실측·스크린숏.
2. 실기에서 `bridge_watchdog.ps1 -CheckOnly` 로그에 이상 없는지 확인(회장 승인 후).
3. 코디네이터: COLLAB_LOG 에 t13 한 줄 추가.
