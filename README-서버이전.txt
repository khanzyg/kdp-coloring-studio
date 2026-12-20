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
   커밋하지 않은 일반 소스, 미디어와 내보내기 뒤에 바뀐 DB 내용은 따로 확인하세요.

   12자 이상의 새 비밀번호를 두 번 입력하세요. Windows 암호와 다르게 정하세요.
   마지막에 보이는 SHA-256 세 줄을 휴대폰에 사진으로 남기세요.
   비밀번호는 Drive 밖의 비밀번호 관리자나 휴대폰에 보관하세요. 잊으면 팩을 다시 만들어야 합니다.
   폴더 전체를 비공개 Drive에 올리세요. 공유 링크는 만들지 마세요.
   secrets.7z만 암호화됩니다. 설정 ZIP과 수익 DB도 민감하므로 팩 전체를 비공개로 다루세요.

2. 새 노트북에서 설치하기
   Drive에서 폴더 전체를 내려받으세요. ZIP으로 내려왔다면 먼저 모두 풀어 주세요.
   동기화 폴더 밖의 로컬 폴더로 옮기세요. 예를 들어 C:\MungchiPack을 쓰세요.
   bootstrap.cmd를 더블클릭하고 관리자 권한 창에서 예를 누르세요.
   휴대폰 사진과 해시 세 줄이 모두 같을 때만 OK를 입력하세요. 다르면 중단하고 다시 받으세요.
   1단계에서 만든 팩 비밀번호를 입력하세요. 입력한 글자는 보이지 않습니다.
   자동 로그인 앱에서는 사용자 이름과 컴퓨터 이름을 확인하고 Windows 암호를 한 번 입력한 뒤 Enable을 누르세요.
   암호는 이 앱에서만 입력하세요. PIN과 다릅니다. 자동 로그인은 다른 사람도 PC를 사용할 위험이 있습니다.
   장치 암호화를 권장합니다. 자동 로그인을 건너뛰려면 명령 프롬프트에서 bootstrap.cmd -SkipAutologon을 쓰세요.

   GitHub 안내가 나오면 다른 창에서 로그인한 뒤 원래 창으로 돌아와 Enter를 누르세요.
   설치가 끝나면 새 노트북에서 다음 두 주소를 확인하세요.
   http://127.0.0.1:8765/health?lite=1   ok가 true이고 tunnel.state가 off
   http://127.0.0.1:8770/                수익 관제실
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
   4040, 8765, 8770 리스너가 없고 옛 PC가 꺼졌거나 네트워크에서 분리됐는지 확인하세요.
   내보내기 이후 새 주문이나 작업이 생겼다면 먼저 원본과 복원본의 차이를 확인하세요.
   이제 새 노트북에서만 아래 명령을 실행하세요.

   powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\cutover_server.ps1

   옛 PC가 정리된 것을 확인한 뒤에만 대문자로 CUTOVER를 입력하세요.
   새 기기 이름이 맞으면 Funnel 질문에 Y로 답하세요. N이면 전환이 보류됩니다.
   전환 도중 실패하면 옛 PC를 다시 켜지 말고 cutover_state.json과 verify_report.json을 확인하세요.
   운영권과 공개 응답 확인이 끝나면 새 노트북을 재부팅하세요. 5분 안에 두 주소와 Funnel이 복구되는지 확인하세요.
   수익 자동 발행 RevenueTick은 계속 꺼져 있어야 합니다.
   성공 후 Drive의 팩과 남은 복호화 폴더를 삭제하고 브리지 비밀과 ngrok 토큰을 재발급하세요.

자주 막히는 곳
- OneDrive 바탕 화면이면 백업을 중지하고 기본 Desktop 위치를 복원하세요.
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
python -m py_compile scripts/migration/server_migrate.py scripts/tunnel_state.py
git diff --check
