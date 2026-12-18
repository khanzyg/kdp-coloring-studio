========================================================
  뭉치 PC 협업 사무실 브리지 - 풀세팅 패키지
========================================================

이 폴더는 'PC의 4대장 AI(코덱스·클로드·제미나이·그록)'를
뭉치가 외부에서 무과금으로 부려 먹는 미니 서버입니다.
파이썬만 있으면 바로 돌아갑니다. (외부 패키지 설치 없음)


[ 3단계 실행법 ]
--------------------------------------------------------
1) 이 폴더에서 실행하기_start_office.bat 를 더블클릭
   (이름이 깨지거나 안 되면 같은 폴더의 start_office.bat 도 똑같습니다)
   (Mac/Linux 는 터미널에서:  bash scripts/start_office_bridge.sh )

2) 화면에 뜬 두 줄을 복사
      주소 : https://xxxx-xxxx.trycloudflare.com
      토큰 : AbCdEf...

3) 뭉치 채팅창에 그대로 붙여넣기
   → 끝! 이제 "4대장 회의 돌려" 한마디면 뭉치가 이 PC로 일을 보냅니다.


[ 준비물 ]
--------------------------------------------------------
- Python 3.9 이상  (python.org / 설치 시 "Add Python to PATH" 체크)
- 4대장 CLI 중 쓰고 싶은 것 (이미 로그인돼 있으면 무과금)
    codex   : npm i -g @openai/codex
    claude  : npm i -g @anthropic-ai/claude-code
    gemini  : Antigravity CLI 설치 → 터미널에서 `agy` 한 번 실행(구글 로그인)
              (예전 gemini CLI 가 있으면 자동 폴백)
    grok    : npm i -g @xai-official/grok
- cloudflared : 없으면 실행 스크립트가 자동 설치를 시도합니다
    Windows : winget install -e --id Cloudflare.cloudflared
    macOS   : brew install cloudflared
- (선택) ngrok : 주소가 매번 바뀌지 않는 무료 고정 도메인을 쓰려면
    Windows : winget install -e --id ngrok.ngrok
    macOS   : brew install ngrok/ngrok/ngrok


[ 터널 우선순위 1→2→3 (2026-12-18 확정) ]

  1순위  Tailscale Funnel        https://yg-zephrus.tail55ce92.ts.net
  2순위  ngrok 고정 도메인        https://judo-schilling-carport.ngrok-free.dev
  3순위  Cloudflare trycloudflare (비상 백업 — 켤 때마다 주소가 바뀜, 지우지 않음)
  (최후) ssh -R localhost.run 폴백

- 런처·watchdog·failover 가 모두 이 순서를 따릅니다. 위 순위가 응답하면 아래 순위로 내려가지 않습니다.
- 런처는 이미 켜져 있는 Funnel 을 "채택"만 합니다. Funnel 을 켜고 끄는 것은 Tailscale 에서 직접 합니다.
  주소 후보: 환경변수 TAILSCALE_FUNNEL_URL > .office_tailscale.json 의 "funnel_url" > tailscale status --json
- 주력이 Tailscale 일 때 /health 의 tunnel.state 는 ok(match true, provider tailscale)가 정상입니다.
  ngrok 이 옆에서 자기 주소를 열고 있어도 mismatch 가 아닙니다.
- 지금 어느 주소가 주력인지는 GitHub tunnel-state 브랜치의 bridge_tunnel.json(active_url·provider)에 있습니다.

[ ngrok 무료 고정 도메인 (한 번만 설정 · 선택) ]
--------------------------------------------------------
cloudflared 임시 주소(trycloudflare.com)는 켤 때마다 바뀝니다.
ngrok 무료 계정은 고정 도메인 1개를 주기 때문에 뭉치에게 한 번만 알려 주면 됩니다.

1) https://dashboard.ngrok.com 가입 → Domains 에서 무료 도메인 확인
   (예: myname.ngrok-free.app)
2) Your Authtoken 메뉴에서 authtoken 복사
3) 저장소 폴더에 .office_ngrok.json 파일을 만들고 아래처럼 넣습니다(그대로 복사)

     {"domain": "myname.ngrok-free.app", "authtoken": "붙여넣기"}

   · 이 파일은 .gitignore 에 있어 깃허브에 올라가지 않습니다(0600 권한 권장).
   · 환경변수로 줘도 됩니다 — NGROK_DOMAIN / NGROK_AUTHTOKEN (환경변수가 파일보다 우선)
   · PC 대시보드를 켠 뒤 아래 요청으로도 저장됩니다(PC 로컬 전용, 터널에서는 403):
     curl -X POST http://127.0.0.1:8765/api/ngrok-config ^
          -H "Content-Type: application/json" ^
          -d "{""domain"": ""myname.ngrok-free.app"", ""authtoken"": ""토큰""}"
     (macOS/Linux 는 줄 끝 ^ 대신 \ )

4) 실행하기_start_office.bat 을 다시 실행
   → 주소가 https://myname.ngrok-free.app 로 고정됩니다(배너에 "ngrok 고정 도메인" 표시).

* ngrok 설정이 없거나 ngrok 이 설치돼 있지 않으면 예전처럼 cloudflared 를 씁니다.
* Tailscale Funnel 이 이미 켜져 있으면 ngrok 보다 먼저 그 주소를 씁니다(위 [ 터널 우선순위 ] 참고).
* 휴대폰·PC 브라우저로 ngrok 주소를 직접 열면 무료 플랜 안내 페이지(ERR_NGROK_6024 "Visit")가
  한 번 뜰 수 있습니다. Visit 을 누르면 그 브라우저에서 7일간 안 뜨고,
  뭉치의 API 호출(POST /run, GET /jobs 등)에는 영향이 없습니다.
* cloudflared 가 `invalid UUID length: 0` 으로 죽거나 15초 안에 주소를 못 주면
  기본 ssh 로 localhost.run 폴백을 자동 시도합니다(주소는 https://....lhr.life, 켤 때마다 바뀜).
  ssh 는 -R 80:127.0.0.1:<포트> 로 넘겨 localhost 가 ::1 로 풀려 502 나는 문제를 피합니다.


[ ⚡ 피클 데스크 대리 초안 (선택 · 한 번만 ) ]
--------------------------------------------------------
피클 데스크 단톡방에 말을 걸면 뭉치가 5분마다 확인합니다.
대리 워커를 켜 두면, 그 사이에도 이 PC의 코덱스(read-only)가
20~40초 안에 「뭉치 대리·초안」을 먼저 달아 줍니다(0원).

1) 브리지 화면 오른쪽 위 ⚙️(연결 정보) 클릭
2) 맨 아래 ⚡ 피클 데스크 대리 초안 에
     · Apps Script 웹앱 URL (…/exec)
     · 릴레이 키 (필수 — Apps Script 에 설정한 값, 기본값 없음)
   를 넣고 저장
3) 실행하기_start_office.bat 을 다시 실행
   → 배너에 "대리 초안 : 켜짐 (코덱스 read-only)" 이 뜨면 끝

* 시트에 J proxy_reply · K proxy_by · L proxy_lock_at · M final_by 열과
  MungchiDigest 탭이 자동으로 생깁니다(Apps Script v1.2.0 재배포 필요).
* 결제·예약·전송·삭제·로그인 같은 문장은 대리가 쓰지 않고 본체에 넘깁니다.
* 끄려면 start_office.bat --no-proxy · 로그는 .office_desk_proxy_worker.log


[ 화면 설명 ]
--------------------------------------------------------
- 브라우저가 http://localhost:8765 로 자동으로 열립니다.
- 5명의 캐릭터(뭉치·코덱스·클로드·제미나이·그록)가 회의 중에
  중앙 테이블로 총총 뛰어가 일하고, 끝나면 만세합니다.
- 오른쪽 패널에서
    - 🚀 4대장에게 바로 지시 : PC에서 바로 회의를 돌립니다
    - 💬 뭉치에게 메모      : 뭉치가 읽어갈 메모를 남깁니다 (이미지 첨부 가능)
    - 📋 회의록 복사        : 회의록 전문을 마크다운으로 복사
    - ⏹️ 작업 중단          : 회의가 도는 동안에만 나타납니다. 누르면 확인 없이 바로
                             실행 중인 4대장 CLI 프로세스를 끝내고 ON AIR 를 끕니다.
                             이미 도착한 답변은 그대로 남고, 못 마친 자리는 '사용자 요청으로 중단됨'.
    - 이번 회의에 붙는 자료 : AGENTS.md·최근 커밋·git status 를 몇 자 붙일지 미리 보여 줍니다
- 위쪽 프로젝트 칩(repo ▾)에서 회의를 돌릴 폴더를 고릅니다.
    - 기본은 이 폴더 하나이고, '＋ 프로젝트 추가'로 다른 로컬 폴더를 등록할 수 있습니다(PC 화면 전용).
    - 고른 프로젝트가 실행 폴더(cwd)이고, 회의록도 그 프로젝트의 docs/01-meeting-notes/ 에 저장됩니다.
- 이미지 첨부: 채팅 입력창에서 Ctrl+V 로 붙여넣거나 📎 버튼으로 고릅니다(PNG·JPG·WEBP, 장당 10MB).
- 소리: 답변이 도착할 때 1음, 회의가 끝날 때 2음이 납니다(🔊 버튼으로 켜고 끔).
- 회의록은 자동으로 그 프로젝트의 docs/01-meeting-notes/ 에 저장됩니다.


[ 자주 묻는 것 ]
--------------------------------------------------------
Q. 창을 닫으면?  → 서버와 터널이 같이 꺼집니다.
Q. 더블클릭했는데 검은 창이 바로 닫힘
   → 2026-12-04 새 버전에서 고쳤습니다. 이 zip 의 bat 은 순수 ASCII+CRLF 이고
     실제 동작은 scripts/launch_office.py 가 합니다. 그래도 닫히면 cmd 창에서
     scripts\start_office_bridge.bat 을 직접 실행하면 오류 문구가 남습니다.
Q. 포트를 바꾸고 싶다 → start_office_bridge.bat 8766
Q. 토큰이 계속 바뀌나 → 실행할 때마다 새로 만들어집니다(안전).
Q. 인터넷 없이 쓸 수 있나 → PC 안에서는 http://localhost:8765 로 됩니다.
Q. 401 unauthorized 가 뜬다 → 토큰을 다시 복사해 붙여넣으세요.
Q. 주소가 켤 때마다 바뀐다 → 위 [ ngrok 무료 고정 도메인 ] 을 한 번만 설정하세요.
Q. 터널 로그에 invalid UUID length: 0 이 보인다 → cloudflared 설정 문제입니다. 새 버전은
   자동으로 ssh(localhost.run) 폴백을 시도하고, ngrok 고정 도메인을 설정하면 그 문제가 없습니다.
Q. 프로젝트 추가가 안 된다 → 등록은 PC 화면(127.0.0.1/localhost)에서만 됩니다. 터널 주소로는
   보안상 막혀 있습니다. 폴더 경로는 절대 경로로 넣어 주세요.
Q. 제미나이가 'not running in a trusted directory' 로 실패했다 → 새 버전은 --skip-trust 로
   실행합니다. 그래도 실패하면 PC에서:  gemini --skip-trust -p "ping"
Q. 제미나이가 'authentication required' 로 실패했다 → PC 터미널에서 `agy`를 한 번 실행해
   구글 로그인을 마칩니다(헤드리스는 캐시된 자격증명을 씁니다).
Q. 그록이 응답이 없다 → 인증 단계에서 멈추면 PC 터미널에서 `grok login`으로 구독 로그인을 확인하세요.
   회의는 cached_token으로 접속해 Grok 4.7과 high를 확인한 뒤 안건을 보냅니다. 기본 설정에서는
   임시 사용자 프로필로 실행합니다. session/prompt 시간 초과에는 완료 전 받은 본문 글자 수도 표시됩니다.
   이미 열려 있는 사무실에는 서버를 다시 시작할 때 새 코드가 적용됩니다.
Q. 회의가 낮은 모델(Opus 5.5 등)로 돈다 / 모델을 바꾸고 싶다
   → 간부 회의는 2026-12-05부터 네 CLI 모두 최상위 모델로 고정됩니다
     (코덱스 gpt-6.2-astra · 클로드 claude-fable-5-2 · 제미나이 gemini-4-neon · 그록 grok-4.7 high).
     PC에서 확인:
       python scripts\local_council.py --check          (설치·버전·고정 모델)
       python scripts\local_council.py --list-models    (그 PC가 아는 모델 목록, 무과금)
       python scripts\local_council.py --verify-models  (그 모델로 짧게 1회 호출)
     바꾸려면  set COUNCIL_CLAUDE_MODEL=claude-opus-5-5  처럼 환경변수를 주거나
     저장소 루트 council.config.json 의 cmd 에 --model 을 직접 씁니다.
     PC CLI가 그 모델·플래그를 모르면 서버는 죽지 않고 한 번만 CLI 기본 모델로 물러나며,
     회의록과 PC 화면에 "모델 폴백" 사유가 남습니다.


[ 폴더 구성 ]
--------------------------------------------------------
실행하기_start_office.bat     <- 더블클릭용 (한글 이름)
start_office.bat                  <- 더블클릭용 (영문 이름, 같은 동작)
scripts/start_office_bridge.bat   Windows 런처 (순수 ASCII + CRLF 래퍼)
scripts/launch_office.py          실제 런처 (서버·터널·토큰·종료 정리)
                                  터널 순서: 1 Tailscale Funnel → 2 ngrok 고정 도메인 → 3 cloudflared(비상) → ssh -R 폴백
scripts/start_office_bridge.sh    Mac/Linux 런처
scripts/pc_office_server.py       브리지 HTTP 서버 (표준 라이브러리만)
scripts/pc_office_ui.html         PC 대시보드 (캐릭터 애니메이션)
scripts/local_council.py          CLI 프리셋 (4대장 호출 규칙)
docs/03-plans/2026-12-04-mungchi-pc-office-bridge.md   사용 설명서
docs/01-meeting-notes/            회의록이 쌓이는 곳
