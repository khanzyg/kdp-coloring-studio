뭉치 서버 이사 안내

옛 PC에서는 1단계만 하세요. 옛 PC에서 bootstrap.cmd, setup_server.ps1,
cutover_server.ps1, 작업 등록 파일을 실행하면 안 됩니다.

준비물
□ 두 저장소에 접근할 GitHub 계정, 새 노트북의 관리자 계정, 전원 어댑터와 인터넷
□ 새 노트북은 Windows 10 빌드 19041 이상 64비트, C 드라이브 여유 20 GB 이상
□ 새 노트북 계정은 YongMin, 바탕 화면은 사용자 폴더 바로 아래 Desktop 권장
□ 비밀번호 관리자 또는 휴대폰, 비공개 Drive 폴더, 충분한 임시 저장 공간
□ 이 변경이 kdp-coloring-studio의 main에 반영됐는지 먼저 확인하세요.
  설치 프로그램은 main과 revenue의 master를 받습니다. 작업 브랜치를 자동으로 합치지 않습니다.

1. 옛 PC에서 짐 싸기
   실제 운영 자료가 있는 저장소 폴더에서 PowerShell을 여세요.
   아래 첫 줄은 확인용입니다. 둘째 줄이 실제로 팩을 만듭니다.

   powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\migration\export_pack.ps1 -DryRun
   powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\migration\export_pack.ps1

   기본 출력은 바탕 화면의 MungchiPack_날짜_시간 폴더입니다.
   다른 빈 폴더를 쓰려면 명령 끝에 -OutDir "D:\서버 이사"를 붙이세요.
   미푸시 커밋 검사 후 백업 브랜치를 origin에 올립니다. 원하지 않으면 -NoPushBackup을 붙이세요.
   export_report.json의 git_backup.status가 blocked_secrets 또는 push_failed이면 백업이 끝나지 않았습니다.
   미커밋 변경·stash는 백업 브랜치에 안 들어갑니다. 미추적 파일과 수익 저장소의 미푸시 커밋도 따로 보존하세요.
   기본 여유 공간은 5 GB입니다. -DryRun은 Git 비밀 검사 차단 건수만 표시하고 보고서를 쓰지 않습니다.
   실제 내보내기 때 실행한 검사와 푸시 기록은 %LOCALAPPDATA%\MungchiMigration 아래
   export_날짜_시간_scan_report.json과 export_날짜_시간_push.json에 남습니다. scan_failed도 백업 실패입니다.
   미디어와 내보내기 뒤에 바뀐 DB 내용은 따로 확인하세요.

   공백, 큰따옴표, 작은따옴표, 제어문자가 없는 12자 이상의 새 비밀번호를 두 번 입력하세요. Windows 암호와 다르게 정하세요.
   마지막에 보이는 SHA-256 세 줄을 휴대폰에 사진으로 남기세요.
   비밀번호는 Drive 밖의 비밀번호 관리자나 휴대폰에 보관하세요. 잊으면 팩을 다시 만들어야 합니다.
   폴더 전체를 비공개 Drive에 올리세요. 공유 링크는 만들지 마세요.
   secrets.7z만 암호화됩니다. 설정 ZIP과 수익 DB도 민감하므로 팩 전체를 비공개로 다루세요.

2. 새 노트북에서 설치하기
   Drive에서 폴더 전체를 내려받으세요. Drive가 여러 ZIP으로 나눴다면 빠짐없이 같은 폴더에 풀어 주세요.
   bootstrap.cmd, manifest.json, config_pack.zip, secrets.7z가 나란히 있어야 합니다. 팩 안의 압축 파일은 그대로 두세요.
   동기화 폴더 밖의 로컬 폴더로 옮기세요. 예를 들어 C:\MungchiPack을 쓰세요.
   bootstrap.cmd를 더블클릭하고 관리자 권한 창에서 예를 누르세요.
   휴대폰 사진과 해시 세 줄이 모두 같을 때만 OK를 입력하세요. 다르면 중단하고 다시 받으세요.
   설치 2단계에서는 설정 ZIP만 풉니다. 팩 비밀번호는 설치 중간에 묻습니다.
   자동 로그인 앱에서는 사용자 이름과 컴퓨터 이름을 확인하고 Windows 암호를 한 번 입력한 뒤 Enable을 누르세요.
   암호는 이 앱에서만 입력하세요. PIN과 다릅니다. 자동 로그인은 다른 사람도 PC를 사용할 위험이 있습니다.
   장치 암호화를 권장합니다. 자동 로그인을 건너뛰려면 명령 프롬프트에서 bootstrap.cmd -SkipAutologon을 쓰세요.

   GitHub 안내가 나오면 다른 창에서 로그인한 뒤 원래 창으로 돌아와 Enter를 누르세요.
   저장소를 받은 뒤 설치 6단계에서 팩 비밀번호를 입력하세요. 입력한 글자는 보이지 않습니다.
   설치 프로그램은 복원 전 _work\migration\publish.pending을 만듭니다. 직접 삭제하지 마세요.
   ngrok과 릴레이 설정은 전환 검증까지 %LOCALAPPDATA%\MungchiMigration\pending_repo에 보관합니다.
   계정 전용 접근 권한이 있어도 디스크의 파일은 평문입니다.
   설치가 끝나면 새 노트북에서 다음 두 주소를 확인하세요.
   http://127.0.0.1:8765/health?lite=1   ok가 true이고 tunnel.state가 off
   http://127.0.0.1:8770/                수익 관제실
   재부팅 뒤에는 팩 폴더의 명령 프롬프트에서 bootstrap.cmd -Resume으로 Staging 서버를 다시 띄우고 검증하세요.
   복원이 끝난 같은 팩이면 비밀번호를 다시 묻지 않습니다. 두 포트의 소유자가 일치하면 재사용합니다.
   이 단계에서는 외부 터널을 열지 마세요. 예약작업 세 개는 모두 꺼져 있어야 합니다.

   □ 1. gh auth login
   □ 2. codex login
   □ 3. claude 실행 후 /login
   □ 4. agy와 gemini 로그인
   □ 5. grok 로그인
   □ 6. revenue 폴더에서 python ops\yt_auth.py 실행 후 YouTube 승인
   □ 7. tailscale up 후 새 기기 이름 확인
   □ 8. ngrok 토큰, 고정 도메인과 남은 할당량 확인

   다시 확인하려면 팩 폴더의 PowerShell에서 실행하세요.
   powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\verify_server.ps1 -Staging
   실패가 있으면 3단계로 넘어가지 마세요. 로그와 상태는 %LOCALAPPDATA%\MungchiMigration에 있습니다.
   setup_state.json을 확인하고 문제가 해결되면 명령 프롬프트에서 bootstrap.cmd -Resume을 실행하세요.

3. 옛 PC를 정리하고 새 노트북으로 전환하기
   먼저 새 노트북의 팩 폴더에서 아래 명령으로 정리 목록을 읽으세요.
   powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\cutover_server.ps1 -DryRun

   옛 PC에서만 목록의 명령을 실행하세요. 워치독을 멈추고 끈 뒤 Funnel과 ngrok을 종료하세요.
   정리 후 옛 PC에서 브리지/launch_office/워치독을 다시 실행하지 마세요.
   4040, 8765, 8770 리스너가 없고 옛 PC가 꺼졌거나 네트워크에서 분리됐는지 확인하세요.
   내보내기 이후 새 주문이나 작업이 생겼다면 먼저 원본과 복원본의 차이를 확인하세요.
   이제 새 노트북에서만 아래 명령을 실행하세요.

   powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\cutover_server.ps1

   옛 PC가 정리된 것을 확인한 뒤에만 대문자로 CUTOVER를 입력하세요.
   새 노트북은 Staging 8765를 종료하고 워치독 두 개를 등록한 뒤 일반 권한으로 운영 8765를 시작합니다.
   8770은 계속 실행합니다. 게이트가 남아 있는 동안 브리지 워치독은 복구를 보류합니다.
   새 기기 이름이 맞으면 Funnel 질문에 Y로 답하세요. N이면 전환이 보류됩니다.
   승인 링크가 표시되면 확인하세요. 공개 응답을 최대 120초 기다립니다.
   원격 운영권과 운영 상태 검증이 끝나면 보류 파일을 옮기고 게이트를 해제합니다.
   전환 도중 실패하면 옛 PC를 다시 켜지 말고 cutover_state.json과 verify_report.json을 확인하세요.
   운영권과 공개 응답 확인이 끝나면 새 노트북을 재부팅하세요. 5분 안에 두 주소와 Funnel이 복구되는지 확인하세요.
   전환 때 꺼 둔 대리 워커는 게이트 해제 뒤 다음 정상 기동에서 설정을 읽습니다. 재부팅 후 확인하세요.
   수익 자동 발행 RevenueTick은 계속 꺼져 있어야 합니다.
   성공 후 Drive의 팩과 남은 복호화 폴더를 삭제하고 브리지 비밀과 ngrok 토큰을 재발급하세요.

실패 시 옛 PC로 되돌리기
   1. 옛 PC를 분리한 채 새 PC의 상태 파일과 원격 tunnel-state 브랜치의 bridge_tunnel.json을 확인하세요.
   2. 새 PC의 두 워치독을 중지하고 비활성화하세요. RevenueTick 비활성, Funnel과 다른 터널 종료를 확인하세요.
      runtime_state.json과 대조해 새 PC의 Staging 또는 운영 프로세스를 종료하세요. 8765와 8770이 비었는지 확인하세요.
      _work\migration\publish.pending이 남았으면 그대로 두세요. 없으면 전환이 끝났을 수 있습니다.
      새 PC의 DB 변경을 보존하고 전원을 끄거나 네트워크에서 분리하세요.
   3. 원격이 여전히 옛 PC 소유이거나 전환 전과 같은 레거시 상태일 때만 옛 PC의 기존 서버와 터널을 복구하세요.
      로컬과 공개 응답, 원격 주소를 확인한 다음 기존 워치독을 다시 켜세요.
      원격이 새 PC 소유이거나 확인할 수 없으면 여기서 멈추세요. 새 PC의 게시 이후에는 이전 세대로 복구할 수 없습니다.
      별도 승인한 역전환으로 더 높은 세대의 운영권을 검증하기 전까지 옛 PC의 자동 게시를 켜지 마세요.

자주 막히는 곳
- OneDrive 바탕 화면이면 백업을 중지하고 기본 Desktop 위치를 복원하세요. 리디렉션을 직접 확인한 경우에만 -AllowRedirectedDesktop을 사용하세요.
- 계정 이름이 다르면 홈 폴더명도 확인하세요. 의도한 다른 계정만 bootstrap.cmd -AllowUserMismatch를 쓰세요.
- Python 대신 Store가 열리면 Windows 설정의 앱 실행 별칭에서 python.exe와 python3.exe를 끄세요.
- 포트 사용 중이면 표시된 PID와 프로그램을 확인하세요. 모르는 프로세스는 종료하지 마세요.
- 실행이 차단되면 출처를 확인하고 다운로드 ZIP 속성에서 차단 해제 후 다시 푸세요.
  전역 실행 정책은 바꾸지 마세요. 압축을 푼 로컬 폴더에서 실행하세요.
- 7-Zip 오류가 나면 파일 해시, 한영 키와 Caps Lock을 확인하세요. winget이 없으면 7-Zip을 먼저 설치하세요.
- 자동 로그인이 안 되면 Windows Hello 설정과 실제 계정 암호를 확인하세요.

개발자용 안전 검사 (저장소 루트)
python -B -m unittest discover -s scripts/migration/tests -p "test_*.py" -v
python -B -m unittest discover -s scripts -p "test_tunnel_state.py" -v
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\migration\tests\test_powershell.ps1
pwsh -NoProfile -ExecutionPolicy Bypass -File scripts\migration\tests\test_powershell.ps1
python -B -m unittest discover -s scripts -p "test_launch_proxy.py" -v
python -m py_compile scripts/launch_office.py scripts/tunnel_state.py scripts/migration/server_migrate.py
git diff --check
