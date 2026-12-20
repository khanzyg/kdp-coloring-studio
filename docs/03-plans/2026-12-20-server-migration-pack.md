# 서버 이전 설치팩 · 2026-12-20

옛 PC의 설정, 스킬, 작업 상태와 수익 DB를 새 Windows 노트북으로 옮긴다. 새 장비에서 로컬 동작을 확인하고 사람이 옛 장비를 분리한 뒤에만 운영권을 넘긴다. 실제 순서는 루트의 [설치 안내](../../README-서버이전.txt)에 있다.

## 결정과 구현

1. 각 로컬 브랜치에서 origin에 없는 커밋을 검사한다. 차단 항목이 없을 때만 날짜별 백업 브랜치를 푸시한다. 푸시 직전 다시 검사하고 원격 SHA를 확인한다. 차단이나 실패는 export_report.json에 남기고 팩 제작은 계속한다. 커밋되지 않은 일반 소스는 백업 브랜치에 들어가지 않는다.
2. Revenue8770Watchdog은 로컬 UI만 복구한다. BridgeWatchdog과 2분 간격으로 동작한다. 5분 간격 RevenueTick은 실발행 가능성이 있어 두 모드 모두 비활성으로 등록한다. 같은 이름의 다른 경로는 경고만 한다.
3. 자동 로그인 설정을 기본 포함한다. Microsoft 서명을 확인한 Sysinternals Autologon 창에서만 사용자가 Windows 암호를 입력한다. 스크립트는 활성화 플래그만 확인한다. 미완료 시 WAITING_USER로 남긴다. -SkipAutologon으로 생략할 수 있다.

## 구성

| 위치 | 기능 |
| --- | --- |
| scripts/migration/server_migrate.py | SQLite 온라인 백업, 스킬 링크 지도, 경로 치환, Git 검사와 백업, ZIP 및 매니페스트 |
| scripts/migration/migration_common.ps1 | UTF-8, Python 탐색, 로그, 사전 점검 12항목, 상태 파일과 공통 검사 |
| scripts/migration/export_pack.ps1 | 옛 PC에서 허용 파일 수집, 비밀 분리, 7-Zip 검사, 설치 파일과 SHA-256 출력 |
| scripts/migration/bootstrap.cmd 및 setup_server.ps1 | 새 PC의 UAC, 해시 확인, 압축 해제, 전원, 앱 설치, 저장소와 파일 복원, 로컬 기동 |
| scripts/migration/register_server_tasks.ps1 | 지정 폴더 아래 세 작업만 등록 및 조회 |
| scripts/migration/revenue_8770_watchdog.ps1 및 revenue_8770_watchdog_hidden.vbs | 창 없이 실행, 중복 방지, 운영권 대조, 8770 소유자 확인 및 복구 |
| scripts/migration/verify_server.ps1 | 런타임부터 로그인까지 10개 검사 그룹과 JSON 결과 |
| scripts/migration/cutover_server.ps1 | 옛 PC 분리 확인, 운영 기동, 공개 응답과 운영권 검증 |
| scripts/tunnel_state.py 및 scripts/test_tunnel_state.py | 기존 공개 필드 4개 유지, 선택적인 machine_id와 generation 검증 및 캐시 비교 |
| scripts/migration/tests | preflight_cases.json, test_powershell.ps1, test_migration.py |

## 자료 경계와 복원

- config_pack.zip에는 홈 설정과 스킬 실체, 저장소 상태, 수익 DB와 선별한 변경 파일, 앱 설정, 휴대용 실행 파일 및 경로 지도가 들어간다. DB는 SQLite 백업 API와 무결성 검사를 거친다. 복원 대상에 WAL 등 보조 파일이 남아 있으면 덮어쓰지 않는다.
- secrets.7z는 별도 작업 폴더에서 만들고 헤더 암호화와 압축 검사를 확인한다. 지정된 비밀 파일과 허용한 비밀 환경변수만 옮긴다. 추가로 zip-dir의 선택 인자 --secrets-dir를 사용해 토큰이나 인증 문자열이 감지된 설정 파일을 통째로 분리한다. 복원 시 이 파일들도 경로를 치환한다. -IncludeAllEnvSecrets는 금융·매장 관련 변수까지 포함하므로 필요할 때만 쓴다.
- 로그인 캐시, DPAPI, 쿠키와 브라우저 프로필, Tailscale 상태, 자격 증명 관리자, PID·잠금·로그·기존 터널 상태, worktree, 가상환경과 node_modules, 수익 미디어는 제외한다. 홈 밖 링크 대상은 자동 복구하지 않는다. -IncludeOptional은 추가 Chef 상태와 수신 파일을 포함한다.
- 패턴 검사는 모든 비밀을 찾아내지 못한다. DB와 일반 ZIP은 평문이다. 모든 파일을 비공개로 보관하고 휴대폰의 원본 해시와 비교한다. 7-Zip의 -p 옵션은 실행 중 로컬 프로세스 인자에 암호가 잠시 나타날 수 있다. 스크립트는 이를 출력하거나 로그로 남기지 않는다. -KeepDecrypted는 제한된 임시 폴더에 평문이 남는다.
- 새 장비는 기본 사용자 Desktop 아래 main, 홈의 revenue 아래 master를 사용한다. 이 변경이 main에 먼저 병합되어야 워치독과 운영권 게시가 작동한다. 복원 전 내용이 다른 파일만 LocalAppData 아래 MungchiMigration/backup에 백업한다. 환경변수, 전원과 앱 설치는 자동 롤백하지 않는다.

## 두 단계의 경계

**Staging**에서 8770과 8765를 루프백에 기동한다. 브리지에 --no-tunnel --no-open --no-update --no-proxy를 전달한다. 신규 방화벽 규칙은 만들지 않는다. 세 예약작업 모두 Disabled를 확인한다. setup_state.json에 단계별 상태를 기록한다. -Resume은 팩과 장비, 대상 경로를 대조하고 완료한 단계를 건너뛴다. 무결성 검증과 최종 검사는 반복하고 필요한 임시 파일은 다시 푼다.

**Cutover**에서 옛 PC 워치독, Funnel, ngrok과 두 리스너를 정리하고 장비를 분리한 사람이 CUTOVER를 입력한다. 운영 워치독 두 개를 켠다. 기록된 로컬 런처 PID, 시작 시각, 인자, 포트 소유자와 저장소 절대 경로가 일치해야 그 트리만 종료한다. 기존 운영 런처는 Funnel을 찾지 못하면 ngrok, Cloudflare, SSH 순서로 시도할 수 있다. Funnel을 켜기 전에 별도로 동의를 받는다.

전환 중 _work/migration/publish.pending 파일이 자동 게시를 막는다. 공개 HTTPS 200, 브리지 서비스와 로컬 PID를 대조한 뒤 원격 세대를 읽는다. 기존과 같은 장비와 URL의 재시도는 세대를 유지한다. 새 전환이면 세대를 1 올린다. 로컬 _work/server_authority.json을 저장한 뒤 명시적 인자로 게시하고 원격 값을 다시 읽는다. 확인 후에만 자동 게시 차단을 해제한다. 실패 시 cutover_state.json을 확인하고 옛 PC를 분리한 상태로 복구한다. 세대 번호만으로 동시 실행을 완전히 차단할 수 없으므로 옛 장비의 전원과 네트워크 분리가 필수다.

## 확인 범위

| 검사 | 결과 |
| --- | --- |
| python -B -m unittest discover -s scripts/migration/tests -p "test_*.py" -v | 20건 통과 |
| python -B -m unittest discover -s scripts -p "test_tunnel_state.py" -v | 기존 8건과 추가 6건 통과 |
| powershell.exe 및 pwsh -NoProfile -ExecutionPolicy Bypass -File scripts/migration/tests/test_powershell.ps1 | 각 21개 사례 통과, 배포 PS1 7개 파싱 오류 0개. 상태 파일 교체와 모의 작업 검사 통과 |
| python -m py_compile scripts/migration/server_migrate.py scripts/tunnel_state.py | 통과 |
| git diff --check | 통과 |

**확인 필요** — 실제 설치팩 생성, 암호 해제, 작업 등록, 앱 버전 제공 여부, 자동 로그인, 재부팅, 두 서비스와 공개 Funnel 복구는 새 장비에서 시험해야 한다. 이번 검사는 운영 스크립트를 실행하지 않았다. GitHub, AI CLI, YouTube OAuth, Tailscale과 ngrok 상태는 사람이 확인한다. 인증 파일 존재만으로 계정의 유효성을 판정할 수 없다. 이전 중 원본에 새로 생긴 수익 기록은 자동 병합되지 않는다.
