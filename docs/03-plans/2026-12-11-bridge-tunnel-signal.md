---
date: 2026-12-11
agent: mungchi
topic: 터널·브리지 구분 신호 (원격 계약)
status: approved
---

# 터널 끊김과 브리지 다운을 원격에서 구분하는 신호

2026-12-10 18:22~18:41, 원격 자동 확인이 4회 연속 실패하고 `curl` 이 빈 응답(exit 52)을 6번 돌려주는 동안 PC 에서는 작업이 계속 돌아 머지까지 됐다. 원격(인앱 《AI 협업 사무실》·피클 데스크·외부 AI)은 **터널이 죽은 것**과 **브리지가 죽은 것**과 **권한 문제**를 구분할 수 없었고, 마지막으로 언제까지 정상이었는지도 알 수 없었다. 이 문서가 그 구분 규칙과 서버가 주는 필드를 고정한다.

## 1. 왜 서버만으로는 부족한가

터널이 끊기면 요청은 브리지에 닿지 않는다. 브리지는 "내가 안 보인다"는 사실을 원격에 알려 줄 방법이 없다. 그래서 신호를 세 겹으로 둔다.

1. **원격이 스스로 판정**한다 — 응답이 없으면 터널/네트워크, 502 면 게이트웨이는 살아 있고 브리지가 죽은 것.
2. **서버가 아는 사실을 싣는다** — 마지막 원격 접점 시각, 터널 상태(ngrok 로컬 API + 공개 URL 자체 점검).
3. **PC 화면이 로컬 경로로 확인**한다 — `http://127.0.0.1:8765/health` 는 로컬이라 터널과 무관하다. 로컬은 되고 원격이 안 되면 원인은 터널이다.

## 2. 원격 판정표 (`scripts/office_tunnel.py` 의 `classify()`)

| 원격이 본 것 | 판정 | 뜻 | 원격이 할 일 |
|---|---|---|---|
| 200 + JSON | `ok` | 브리지 정상 | 그대로 진행 |
| 예외: 연결 실패·DNS·타임아웃·빈 응답(`RemoteDisconnected`) | `tunnel_down` | 터널 또는 네트워크 단절 | 30초~1분 뒤 재시도, "터널 끊김(마지막 성공 hh:mm)" 표시 |
| 502·503·504 (본문에 `ERR_NGROK_8012`/`endpoint offline`) | `bridge_down` | 터널은 살아 있고 브리지가 죽음 | PC 화면에서 브리지를 다시 켜 달라고 안내 |
| 200 인데 JSON 이 아님 | `tunnel_suspect` | ngrok 경고 HTML 등 | 같은 주소로 1회 재시도 후 `tunnel_down` 으로 취급 |
| 401·403 | `auth` | 브리지 정상, 토큰/등급 문제 | 토큰·권한 확인(재시도 무의미) |
| 404 | `not_found` | 브리지 정상, 없는 주소(구버전 포함) | 주소·버전 확인 |
| 500 | `server_error` | 브리지 내부 오류 | PC 콘솔 로그 확인 |

2026-12-11 02:0x 실제로 브리지가 내려간 동안 같은 주소가 `HTTP/2 502` + `ngrok-error-code: ERR_NGROK_8012` 를 돌려줬다 — 이것이 `bridge_down` 의 실측 예다.

추가 실측(2026-12-11 08:47) — **ngrok 에이전트가 죽은 경우에는 502 가 아니라 `404` + `ERR_NGROK_3200`(endpoint offline)** 이 온다.
   같은 날 08:40(브리지 서버만 죽임)에는 `502` + `ERR_NGROK_8012` 가 왔다. 두 응답은 원인과 대응이 반대다.
   - `502`/`503`/`504` → `bridge_down` (PC에서 브리지를 다시 켜기)
   - `404` + `ERR_NGROK_3200` → `tunnel_down` (터널 에이전트가 없음 — 잠시 뒤 재시도, 또는 PC에서 터널·런처 재기동)
   인앱 《AI 협업 사무실》 `app.py` 의 `_pc_http` 는 두 서명을 모두 이 표대로 가른다(`work/muse/test_ai_office_cause.py` 8건).

## 3. 서버가 주는 필드

### `GET /health` (토큰 불필요 — 원격이 먼저 부를 수 있는 유일한 공개 경로)

```json
{
  "ok": true,
  "bridge": {"state": "up", "version": "2.7.0", "pid": 54948, "uptime": 331.0,
              "started_at": "2026-12-11T01:32:27+09:00", "last_local_ok_at": "..."},
  "tunnel": {
    "state": "ok",                  // off | unknown | lost | mismatch | ok
    "url": "https://judo-schilling-carport.ngrok-free.dev",
    "expected_url": "https://judo-schilling-carport.ngrok-free.dev",
    "checked_at": "2026-12-11T02:10:00+09:00",
    "reason": "",
    "agent": {"agent_reachable": true, "public_url": "...", "tunnels": 1, "error": ""},
    "selfcheck": {"ok": true, "status": 200, "ms": 180, "at": "...", "error": ""},
    "last_remote_ok_at": "2026-12-11T02:09:58+09:00",
    "remote_gap_seconds": 2.0,
    "transitions": 1, "last_change_at": "..."
  }
}
```

- `tunnel.state` 뜻
  - `off` — 터널 없이 로컬 전용(`--no-tunnel`)으로 실행 중
  - `unknown` — ngrok 로컬 API(127.0.0.1:4040)에 못 붙음(cloudflared 등 다른 터널이거나 웹 인터페이스 꺼짐)
  - `lost` — ngrok 에이전트는 살아 있는데 열린 터널이 0개
  - `mismatch` — 열린 터널 주소가 `.office_bridge.tunnel` 의 기대 주소와 다름
  - `ok` — 기대 주소가 그대로 열려 있음
- `selfcheck` 는 **PC 에서 공개 URL 의 /health 를 직접 두드린 결과**다(60초 간격). 에이전트는 살았는데 공개 경로가 죽은 경우를 잡는다.
- `last_remote_ok_at` 은 **루프백이 아닌 주소에서 온 마지막 요청 시각**이다(IP 는 저장하지 않는다). 터널이 끊겼다가 돌아오면 이 값과 `remote_gap_seconds` 로 "그동안 얼마나 눈이 멀었는지"를 바로 보여 줄 수 있다.

### `GET /api/live` (토큰 필요)

같은 `bridge`·`tunnel` 블록이 실린다. `rev` 는 **터널 상태 문자열이 바뀔 때만** 오르고 `checked_at`·`remote_gap_seconds` 같은 시간값은 rev 계산에서 뺀다(폴링만으로 rev 가 오르는 회귀 방지). 상태 변화가 없으면 연속 호출에 `unchanged: true` 가 온다.

### `POST /api/tunnel/restart` (PC 로컬 전용)

`tunnel.state` 가 `lost` 또는 `mismatch` 일 때만, 60초 쿨다운으로 `launch_office.py --tunnel-only` 를 detached 로 띄운다. 터널로 들어온 요청은 403 `local_only`. 자동(감시 스레드) 재시작은 하지 않는다 — 중복 터널·이중 기동이 원격을 더 어지럽히기 때문이다.

## 4. 원격 클라이언트 구현 규칙 (인앱·피클 데스크·외부 AI)

1. `/health` 는 토큰 없이 부를 수 있다 — 실패하면 그 자체가 신호다. 먼저 `/health` 로 브리지 생존을 확인한다.
2. 실패하면 `classify()` 와 같은 표로 원인을 가른다. `bridge_down` 과 `tunnel_down` 은 사용자에게 다른 문구를 주고, 다른 대응(PC 화면에서 켜기 vs 잠시 뒤 재시도)을 한다.
3. 성공 응답의 `tunnel.last_remote_ok_at`·`remote_gap_seconds` 로 공백을 표시한다("터널이 18:22~18:41 끊겼음").
4. `auth` 는 재시도하지 않는다 — 토큰·등급 문제다.
5. 폴링은 `rev` 를 함께 보내 `unchanged` 를 활용한다(rev 는 상태 변화 때만 오른다).

## 5. 남은 한계

- ngrok 웹 인터페이스(:4040)가 꺼진 환경에서는 `tunnel.state` 가 `unknown` 으로 남는다. 이때도 `selfcheck`(공개 URL 직접 확인)와 `last_remote_ok_at` 은 유효하다.
- cloudflared/ssh 터널처럼 로컬 API 가 없는 방식은 `unknown` 으로 표시되고, `selfcheck` 결과로 판단한다.
- 터널이 끊긴 동안의 서버 상태는 원격이 직접 볼 수 없다 — 복구 후 `remote_gap_seconds` 로 사후 확인한다.

## 2026-12-18 갱신 — 터널 우선순위 1→2→3 과 Tailscale 판정

1. **1순위 Tailscale Funnel** — `https://yg-zephrus.tail55ce92.ts.net`
2. **2순위 ngrok 고정 도메인** — `https://judo-schilling-carport.ngrok-free.dev`
3. **3순위 Cloudflare trycloudflare** — 비상 백업(주소는 켤 때마다 바뀐다). 지우지 않는다.

(그 뒤 최후 수단으로 `ssh -R` localhost.run 폴백이 남아 있다.)

- 기대 주소(`expected_url`)가 `.ts.net`(Tailscale Funnel)이면 `TunnelWatch` 는 ngrok 로컬 API(:4040)를 묻지 않고 **공개 주소 selfcheck** 로만 판정한다(20초 tick 마다 1회).
  - selfcheck 성공 → `state: "ok"`, `match: true`, `provider: "tailscale"`, `reason: ""`
  - selfcheck 실패 → `state: "unknown"`, `reason: "Tailscale Funnel 공개 경로 응답 없음: …"` — `mismatch` 는 내지 않는다.
- 이때 `agent` 블록은 `{"agent_reachable": null, "public_url": "", "tunnels": 0, "error": "tailscale"}` 이다.
- 스냅샷에 `provider`(`tailscale`·`ngrok`·`cloudflared`·`ssh`·`""`)와 `match`(true·false·null)가 추가됐다. 기존 키는 그대로다.
- 고친 현상: 주력이 Funnel 인데 ngrok(2순위)이 자기 주소를 열고 있다는 이유로 `mismatch`(`열린 터널 주소가 다름: judo-schilling-carport.ngrok-free.dev`)가 뜨던 것(2026-12-18 11:36 실측).
- ngrok·cloudflared·ssh 가 기대 주소일 때의 5상태 판정(`judge()`)은 바뀌지 않았다.
