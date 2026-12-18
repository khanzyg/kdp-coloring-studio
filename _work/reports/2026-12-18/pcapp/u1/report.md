# U1 보고서 — 터널 우선순위 1→2→3 고정 · Tailscale mismatch 해소

- 담당: 클로드 (`claude-fable-5-2`), 2026-12-18 KST
- 읽은 스킬: 없음(스킬 본문을 열지 않고 작업 지시서와 코드만으로 진행). ponytail 모드만 적용.
- 기준: `main` `adebbc2`, 브랜치 `chef/job_67bba5e6d70c`. 커밋·푸시 안 함.
- 판정: **엔진·문서 완료 / 실서버 미반영** — 8765 를 재시작하지 않았으므로 지금 떠 있는 `/health` 는 아직 옛 코드다.

## 결과 한 줄

기대 주소가 `.ts.net` 이면 `TunnelWatch` 가 ngrok 4040 을 묻지 않고 공개 주소 selfcheck 로만 판정한다. 실측과 같은 조건(기대 = Funnel, ngrok 이 자기 주소를 열고 있음)에서 `ok / match true / provider tailscale` 이 나온다.

```
{'state': 'ok', 'match': True, 'provider': 'tailscale', 'reason': '',
 'agent': {'agent_reachable': None, 'public_url': '', 'tunnels': 0, 'error': 'tailscale'}}
```
(위는 `fetch` 를 가짜로 넣은 단위 실행 결과다. 실제 Funnel 주소로의 호출은 하지 않았다.)

## 바꾼 파일

| 파일 | 내용 |
| --- | --- |
| `scripts/office_tunnel.py` | `provider_of()` 추가(`:79`). `TunnelWatch.tick` 에 tailscale 분기(`:278`, `:287`). 스냅샷에 `provider`·`match` 추가. `judge()` 는 그대로. |
| `scripts/tunnel_state.py` | `PROVIDERS` 에 `tailscale` 추가(`:22`), CLI metavar 갱신. `_ORIGIN` 정규식은 `.ts.net` 을 원래 허용한다(테스트로 확인). |
| `scripts/office_tunnel_failover.py` | `TS` 정규식(`:25`), `tailscale_url()` 탐지(`:73`), `health()` 가 ts.net 허용, `Manager.tick` 이 Tailscale → ngrok → Cloudflare 순(`:186`). |
| `scripts/launch_office.py` | `find_tailscale_funnel()`(`:617`), `open_tunnel()` 1순위(`:654`), `_publish_tunnel` 이 ts.net 을 `tailscale` 로 발행(`:477`), 라벨·`--tunnel-only` method·docstring. |
| `scripts/bridge_watchdog.ps1` | `Invoke-TunnelPublish` 에 `.ts.net → 'tailscale'`. `mismatch` 재개 분기에서 기대 주소가 ts.net 이면 제외. 머리말 주석. |
| 테스트 4개 | `test_office_tunnel.py` +4, `test_tunnel_state.py` +1, `test_office_tunnel_failover.py` +4, `test_ngrok_tunnel.py` +2 |
| 문서 5개 | `AGENTS.md`(§0.6 신설), `README-PC오피스.txt`, `docs/03-plans/2026-12-18-tunnel-state-publish.md`, `…-tunnel-failover.md`, `2026-12-11-bridge-tunnel-signal.md` |

## 핵심 동작

### 1) `TunnelWatch` (mismatch 원인 수정)
- 기대 주소 제공자가 `tailscale` 이면 `probe`(ngrok API)를 부르지 않는다.
- selfcheck 성공 → `ok`, `match: true`, `reason: ""`.
- selfcheck 실패 → `unknown`, `reason: "Tailscale Funnel 공개 경로 응답 없음: <error>"`. `mismatch` 는 나오지 않는다.
- tailscale 일 때는 60초 스로틀 대신 **tick(20초)마다 selfcheck 1회**. 판정 근거가 selfcheck 뿐이라 묵은 결과로 `ok` 를 유지하지 않게 했다. 자기 Funnel 로 가는 GET 이 분당 3회다.
- ngrok·cloudflared·ssh 기대 주소의 판정과 selfcheck 주기는 그대로다.
- 스냅샷 기존 키는 유지, `provider`·`match` 두 키만 늘었다.

### 2) failover `Manager.tick`
- Tailscale 후보가 probe `ok` 면 선택하고 끝. Cloudflare 는 띄우지 않는다.
- 그때도 ngrok 건강은 기록하고, `offline` 이면 기존 백오프(300초)로 복구를 시도한다(2순위를 살려 두려고).
- Funnel 이 응답을 멈추면 그 주소는 즉시 선택에서 빠지고 ngrok → Cloudflare 로 내려간다. 아무것도 안 되면 `unavailable`, `provider ""`.
- 후보 주소: `TAILSCALE_FUNNEL_URL` > `.office_tailscale.json` 의 `funnel_url` > `tailscale status --json` 의 `Self.DNSName`. 읽기·확인만 하고 tailscale 설정은 바꾸지 않는다.
- 상태 파일 필드는 그대로, `provider` 값에 `tailscale` 이 생겼다.

### 3) 런처 `open_tunnel`
- 순서: Tailscale Funnel → ngrok → cloudflared → ssh.
- Funnel 은 **기본 포트(8765)일 때만**, 그리고 `/health?lite=1` 이 이 브리지 JSON(`ok:true`, service `mungchi-pc-office-bridge`)을 줄 때만 채택한다. `method="tailscale"`, `proc=None`.
- 다른 포트로 띄운 런처는 Funnel 을 집지 않는다(Funnel 은 8765 로만 이어져 있어서 다른 인스턴스가 남의 주소를 발행하게 되는 것을 막음).
- `cleanup_previous` 는 파일만 지우므로 손대지 않았다. `stop_process(None)` 경로는 기존에도 쓰이던 것이다.

### 4) watchdog
- 옛 서버가 아직 `mismatch` 를 내더라도, 기대 주소가 ts.net 이면 `tunnel/restart` 재개 요청을 보내지 않고 공개 URL 점검 분기로 간다.
- `unknown`(Funnel 무응답)은 기존 공개 URL 점검 → 연속 실패 시 브리지 재시작 경로를 그대로 탄다. 재시작되면 런처가 ngrok 으로 내려간다.

## 테스트 출력 (`python -B -m unittest <모듈>`, `scripts/` 에서)

```
Ran 28 tests in 3.550s  OK              <- test_office_tunnel
Ran 8 tests in 0.195s   OK              <- test_tunnel_state
Ran 10 tests in 0.358s  OK              <- test_office_tunnel_failover
Ran 42 tests in 6.599s  OK (skipped=4)  <- test_ngrok_tunnel
Ran 16 tests in 0.162s  OK              <- test_office_hardening
Ran 4 tests in 0.107s   OK              <- test_launch_proxy
```
- `git status --short --ignored` 에서 `__pycache__`·`.pyc` 0건.
- `bridge_watchdog.ps1`: 실행 없이 파서로만 확인 — PowerShell 7 과 Windows PowerShell 5.1 모두 parse errors 0. BOM(`ef bb bf`)·CRLF 유지.

### 통과하지 못한 것 (내 변경과 무관해 보이나 기준선 미확인)
`test_desktop_stage` 26개 중 2개 오류: `test_node_logic_tests_when_available` 의 `stage_logic.test.js`·`tunnel_logic.test.js` 하위 케이스가 `result.stdout + result.stderr` 에서 `NoneType + str` TypeError. node 실행 결과를 읽는 테스트 코드 쪽 문제이고 이번에 건드린 파일은 `scripts/desktop` 아래에 없다. `adebbc2` 에서도 같은지는 돌려 보지 않았다.

## 미확인

- **실서버**: 8765 를 재시작하지 않았다. 실제 `/health` 가 `ok` 로 바뀌는지는 병합 후 재시작해야 확인된다.
- **실제 Funnel 호출**: `tailscale_url()` 의 CLI 경로(`tailscale status --json`)와 실제 `https://yg-zephrus.tail55ce92.ts.net` 로의 probe 는 실행하지 않았다(테스트는 모두 가짜 probe).
- **watchdog 실행**: 파싱만 했다. 예약 작업으로 실제 돌린 적 없다.
- **화면**: UI 변경 없음, 스크린샷 없음.
- `_work/COLLAB_LOG.md` 는 write_scope 밖이라 줄을 추가하지 못했다. 코디네이터가 추가해야 한다.

## 서버 후속 필요사항 (`scripts/pc_office_server.py` — 다른 job 소관, 안 건드림)

1. `tunnel/restart` 가 `mismatch` 를 받아 ngrok 을 다시 띄우는 경로가 있다면, 기대 주소가 ts.net 일 때는 거절해야 한다. 지금은 watchdog 쪽에서만 막았다.
2. 서버가 `/health` 의 `tunnel` 블록을 스냅샷 그대로 싣는지, 키를 골라 싣는지 확인 필요. 골라 싣는다면 `provider`·`match` 를 추가해야 원격에서 보인다.
3. UI 가 `agent.agent_reachable === null` 을 "ngrok 꺼짐"으로 표시한다면 `provider === "tailscale"` 일 때는 숨기는 편이 맞다.

## 다음 행동

1. 병합 후 8765 재시작 → `GET /health` 의 `tunnel.state == "ok"`, `provider == "tailscale"` 확인.
2. watchdog 한 번 돌려 `tunnel publish: ok` 와 `bridge_tunnel.json` 의 `provider: "tailscale"` 유지 확인.
3. 위 서버 후속 1~3 을 서버 담당 job 에 전달.
