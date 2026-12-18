# 브리지 터널 주소 발행과 인앱 연결 순서

PC는 `tunnel-state` 브랜치 루트의 `bridge_tunnel.json`에 마지막으로 발행한 터널 주소를 공개한다. 인앱이 읽을 원본 주소는 `https://raw.githubusercontent.com/<소유자>/<저장소>/tunnel-state/bridge_tunnel.json`이다. 꺾쇠 부분은 배포할 저장소에 맞춰 바꾼다.

JSON 객체에는 문자열 필드 네 개만 넣는다. `active_url`은 현재 선택한 HTTPS 주소, `provider`는 `tailscale`·`ngrok`·`cloudflared`·`ssh` 중 하나, `ngrok_url`은 우선 연결할 HTTPS 주소 또는 빈 문자열이다. `updated_at_kst`는 발행 시각을 한국 표준시로 초까지 기록한다(예시 `2026-12-18T01:02:03+09:00`). 두 주소에는 사용자 정보, 하위 경로, 쿼리, 프래그먼트를 넣지 않는다. 인증 정보와 로컬 설정은 공개하지 않는다.

런처는 터널 주소 파일을 기록한 직후 백그라운드에서 발행을 요청한다. 워치독은 일반 점검을 마칠 때마다 발행을 요청하며 점검 주기는 PC 예약 설정을 따른다. 두 주소와 제공자가 모두 같으면 마지막 발행 성공 후 5분(300초)이 되기 전까지 건너뛰고 300초부터 다시 발행한다. 어느 한 값이라도 바뀌면 즉시 발행한다. 전송 실패 시 `publish()`는 `False`를 반환하고 다음 요청에서 다시 시도할 수 있다. 성공하거나 중복 발행을 생략하면 `True`를 반환한다.

인앱은 먼저 원본 JSON의 `active_url`(현재 주력, 1순위 Tailscale Funnel)로 연결한다. 연결에 실패하면 `ngrok_url`(2순위)을 시도하고, 파일을 읽을 수 없거나 형식이 잘못됐거나 해당 주소에도 연결할 수 없으면 원본 JSON을 다시 읽거나 로컬 설정의 주소를 사용한다(아래 2026-12-18 확정 절이 과거 ngrok 우선 서술을 대체한다). 발행 뒤에도 주소가 바뀔 수 있으므로 연결할 때 브리지 응답을 확인한다.

PC에서 `python scripts/tunnel_state.py --status`를 실행하면 마지막 발행 성공 기록을 JSON 한 줄로 볼 수 있다. 기록이 없으면 `{}`가 나온다. 이 명령은 로컬 기록만 읽으므로 원격 파일의 갱신 여부와 인앱의 실제 연결은 별도로 확인한다.

## 터널 우선순위 1→2→3 (2026-12-18 회장 확정)

1. **1순위 Tailscale Funnel** — `https://yg-zephrus.tail55ce92.ts.net`
2. **2순위 ngrok 고정 도메인** — `https://judo-schilling-carport.ngrok-free.dev`
3. **3순위 Cloudflare trycloudflare** — 비상 백업(주소는 켤 때마다 바뀐다). 지우지 않는다.

(그 뒤 최후 수단으로 `ssh -R` localhost.run 폴백이 남아 있다.)

- `provider` 값 `tailscale` 이 추가됐다. 주력이 Funnel 이면 `active_url` 은 `https://yg-zephrus.tail55ce92.ts.net`, `provider` 는 `tailscale`, `ngrok_url` 은 2순위 주소 그대로다.
- 클라이언트(인앱·4대장)는 `active_url` 을 먼저 쓰고, 실패하면 `ngrok_url`, 그다음 원본 JSON 을 다시 읽는다. ngrok 주소를 주력으로 가정하지 않는다.
- 활성 주력이 tailscale 일 때 `/health` 의 `tunnel.state` 는 `ok`(`match: true`, `provider: "tailscale"`)다.
- 발행 주체: 런처(`scripts/launch_office.py`)와 watchdog(`scripts/bridge_watchdog.ps1` 의 `Invoke-TunnelPublish`) 모두 `.ts.net` 호스트를 `tailscale` 로 발행한다.
