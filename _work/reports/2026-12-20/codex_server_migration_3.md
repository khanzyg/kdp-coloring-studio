읽은 스킬은 astra-playbook, debugging-and-error-recovery, fp-check, verification-before-completion이다.

## 서버 이전 설치팩 크로스체크 수정

코덱스가 feat/server-migration-pack의 10e769c에서 단독으로 수정했다. [설치 안내](../../../README-서버이전.txt)와 [단계별 검증 기록](../../../docs/03-plans/2026-12-20-server-migration-pack.md)에 실행 순서와 복구 조건을 반영했다.

- 복원 전 게이트 생성, 수동 기동과 터널 전용 기동 차단, 워치독 대기, 전환 후 비밀 파일 복원과 원격 운영권 비교를 적용했다. 변경 전 버전을 쓰는 옛 PC는 반드시 분리해야 한다.
- 외부 명령 종료 코드, 끊긴 링크, 긴 경로, Git 백업 기록, 일반 권한 기동, 재개 시 포트와 프로세스 소유자 확인을 보강했다. 수익 저장소는 상태만 집계한다.
- 윈도우 파워셸 5.1.26100.10248 및 파워셸 7.6.11의 예약작업 설정 명령에 -Disable이 있어 유지했다. RevenueTick은 계속 비활성으로 등록한다.
- 격리된 파일 시험에서 발생한 오류는 아래와 같다. 접근 규칙만 저장하도록 수정한 뒤 두 버전에서 보류 파일 분리, 백업, ACL과 이동을 다시 확인했다. 워치독은 저장소의 CRLF 형식을 유지하도록 파일별 속성을 적용했다.

~~~text
The process does not possess the 'SeSecurityPrivilege' privilege which is required for this operation.
scripts/bridge_watchdog.ps1:42: trailing whitespace.
~~~

## 실행한 검사

~~~powershell
python -B -m unittest discover -s scripts/migration/tests -p "test_*.py" -v
python -B -m unittest discover -s scripts -p "test_tunnel_state.py" -v
python -B -m unittest discover -s scripts -p "test_launch_proxy.py" -v
python -m py_compile scripts/launch_office.py scripts/tunnel_state.py scripts/migration/server_migrate.py
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\migration\tests\test_powershell.ps1
pwsh -NoProfile -ExecutionPolicy Bypass -File scripts\migration\tests\test_powershell.ps1
Get-Command New-ScheduledTaskSettingsSet -Syntax
git diff --check
~~~

파이썬은 순서대로 22건, 16건, 5건 통과했다. 컴파일과 공백 검사도 통과했다. 두 파워셸에서 각각 사전 점검 21개와 스크립트 8개 파싱을 통과했다. 표준 오류와 종료 코드 3, 모의 기동·재개·타 프로세스 거부 및 임시 작업 정리를 검사했다.

운영 서버·터널·워치독·작업·레지스트리·전원·방화벽은 변경하지 않았다. 실제 7-Zip 팩과 신규 장비의 권한 토큰, 공개 Funnel, 운영권 게시, 재부팅 복구는 미검증이다. main 반영 후 새 장비에서 Staging부터 확인해야 한다.
