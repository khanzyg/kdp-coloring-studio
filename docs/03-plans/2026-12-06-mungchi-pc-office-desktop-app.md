---
date: 2026-12-06
agent: mungchi
topic: PC 설치형 협업 사무실 앱 — 보안 게이트·안정성·5막 무대 1단계
status: proposed
sources:
  - scripts/pc_office_server.py
  - scripts/pc_office_ui.html
  - scripts/pc_office_server.py (PR-A/B/C 패치)
  - desktop/main.js
  - desktop/preload.js
  - desktop/stage/index.html
  - desktop/stage/stage.css
  - desktop/stage/stage.js
  - desktop/stage/cast.json
  - scripts/test_office_hardening.py
  - scripts/test_desktop_stage.py
  - work/office-council-2026-12-06/실행안-우선순위.md
---

## 결론 (3줄 이내)

1. **PC 설치형 앱은 Electron portable**로 간다 — Python 서버를 자식으로 품고 트레이에 상주하며, Tauri 는 Rust 툴체인 때문에 제외.
2. 같은 PR에서 **PR-A 보안 게이트**(Origin 허용목록 · 로컬 POST 커스텀 헤더 · JSON 타입 강제)와 **PR-B/C 안정성**(종료 시 자식 CLI 정리 · 슬롯 반환 · 원자 쓰기 · 고착 잡 회수 · `outcome` 계약)을 넣었다.
3. **5막 연출 1단계**(소집·발언 최소판·피날레 + 호흡·눈깜빡임·시선추적)를 `desktop/stage/` 로 분리해 넣었다 — 기존 6,421줄 단일 UI 는 건드리지 않는다.

---

## 0. 왜 이 순서인가

- 기존 PC 사무실은 **로컬 요청 무토큰 + CORS `*`** 라서, 사용자가 악성 페이지를 열면 브라우저가 `127.0.0.1:8765` 의 `/exec` 를 부를 수 있었다(4대장 감사 A1/B1).
- 연출을 얹기 전에 **잡 상태가 믿을 수 있어야** 한다: 전원 실패인데 `done` 으로 끝나면 폭죽이 터지고(A5), 스레드가 죽으면 슬롯이 영구 점유된다(A4·A6).
- 그래서 순서는 ① 보안·안정성 ② 상태 계약(`phase`/`outcome`/`rev`/`events`) ③ 그 계약을 읽는 무대.

## 1. 데스크톱 셸 선택

| 기준 | Electron | Tauri | 판단 |
|---|---|---|---|
| PC 준비물 | Node 20+ | Rust + MSVC | Electron |
| Python 자식 내장 | `child_process.spawn` | 사이드카 설정 필요 | Electron |
| 트레이·단일 인스턴스·자동 기동 | 내장 | 플러그인 조합 | Electron |
| 번들 크기 | 큼(~100MB) | 작음 | Tauri 우위(수용) |
| 좀비 방지 | stdin EOF + `taskkill /T /F` | 직접 구현 | Electron |

- Python 은 **번들하지 않는다**(앱이 레포 체크아웃을 가리키고 `py -3`/`python` 사용). 회의록·프로젝트 파일이 레포 안에 쌓이기 때문.
- 이미 떠 있는 서버(`/health.service === mungchi-pc-office-bridge`)에는 **붙기만** 한다 — `launch_office.py` 의 터널을 죽이지 않는다.
- 무대 렌더러는 `preload.js` 로 **스냅숏(IPC)만** 받는다. 토큰·파일 접근권을 렌더러에 주지 않는다.

## 2. 보안 게이트 (PR-A)

| 요청 | 결과 |
|---|---|
| Origin 없음(스크립트·curl) | 인증 규칙만 적용(기존과 동일) |
| Origin = 로컬 포트 · 현재 터널 도메인 · `https://khanzyg.github.io` | 통과 + 그 Origin 만 에코 |
| 그 밖의 Origin, `Origin: null` | **403 `origin_not_allowed`** (CORS 헤더 없음) |
| 로컬 POST, Bearer 없음, `X-Office-Client` 없음 | **403 `local_client_header_required`** |
| `/run`·`/exec`·`/api/local-run` 등에 `application/json` 아님 | **415 `unsupported_media_type`** |
| 거부된 요청 | 잡 생성 0건 · 자식 CLI 스폰 0회 |

- 허용 출처 추가: `--allowed-origin URL`(여러 번) 또는 `OFFICE_ALLOWED_ORIGINS=a,b`.
- 로컬 UI 는 `authHeaders()` 한 곳에서 `X-Office-Client: mungchi-office` 를 붙인다(`api()` 가 모든 POST 를 지나간다).

## 3. 안정성 (PR-B/C)

| 항목 | 수정 |
|---|---|
| 종료 시 자식 CLI | `drain_jobs()` — 신규 접수 차단(`JobStore.close`) → 실행 잡 전부 `cancel` → 스레드 join. `SIGTERM`/`SIGBREAK` 도 같은 길. 데스크톱 셸은 `--exit-on-stdin-close` 로 부모 사망 시 스스로 정리 |
| 슬롯 반환 | `Thread.start` 실패 시 `abort_start` 로 즉시 반환 + 503, `run_job` 의 `finalize_minutes` 예외에도 `finally` 에서 `finish_job` |
| 원자 쓰기 | `tempfile.mkstemp`(고유 이름) + `fsync` + `os.replace`, 실패 시 임시파일 제거 |
| 고착 잡 | 워치독(20초 주기) — 스레드 사망 또는 `timeout+60s` 초과 running 을 `error`/`outcome=failed` 로 회수, 프로세스 트리 종료, 슬롯 반환 |
| 완료 오판(A5) | 스냅숏에 `outcome` 추가 — `success/partial/failed/canceled`. 무대·UI 는 이 값으로 피날레 선택 |

## 4. 잡 상태 계약 (snapshot)

```json
{
  "schema_version": 1, "rev": 7, "phase": "running|finished", "outcome": null,
  "job_id": "job_…", "status": "running|done|canceled|error", "agents": {"codex": {"status": "…"}},
  "events": [{"id": "job_…:7:2", "type": "agent.changed", "rev": 7, "at": "…", "agent": "codex", "status": "ok"}]
}
```

- `rev` 는 잡별 단조 증가, 이벤트 id 는 `(job_id, rev, index)` — 화면은 같은 id 를 두 번 재생하지 않는다.
- 기존 필드(`status`, `canceled`, `agents`, `poll`)는 그대로 두어 옛 클라이언트가 깨지지 않는다.

## 5. 5막 무대 1단계

- 파일: `desktop/stage/{index.html, stage.css, stage.js, cast.json}` — CSS+WAAPI+계층 SVG(0KB), 외부 CDN 없음.
- 막: ① 소집(ON AIR 점등, 4500K→3200K, 1.15× 줌인, 차임) ② 발언 최소판(림라이트·타건, 도착 컷) ③ 피날레(와이드 복귀, 콘페티 ≤40, 회의록 아카이브 플라이).
- 생명감: 15BPM 호흡 버스(개체 위상), 눈깜빡임 2.5~6초, 시선추적(발언자 → 포인터). `blocked` 는 호흡 정지(죽은 공기).
- 성능: `transform`/`opacity` 만, `document.hidden` 이면 폴링·rAF·애니메이션 정지, 45fps 미만 2초 → 라이트 모드, `prefers-reduced-motion` 전면 존중.
- 다음 단계(PR-G/H): 교차 검수 레이저(스펙만 넣음), 실시간 토큰 중계, 칸반 보드.

## 6. 검증

| 층 | 명령 | 결과 |
|---|---|---|
| 서버 계약 | `cd scripts && python -m unittest test_office_bridge test_office_hardening test_office_reliability test_local_council test_ngrok_tunnel test_self_update` | 179 pass |
| 데스크톱 계약 | `python -m unittest test_desktop_stage` | 13 pass (node 없으면 logic 1건 skip) |
| 무대 로직(Node) | `cd desktop && npm run test:stage` | 10 pass |
| 실서버 스모크 | 악성 Origin 403 · 폼 415 · 헤더 없음 403 · 정상 202 · SIGINT 0.2초 종료 · 자식 0 | 통과 |

- **아직 못 한 것**: Electron 창 실측(이 작업 환경에 Chromium/디스플레이 없음), PC 에서의 portable 빌드·트레이 동작, 무대 화면 스크린샷. PC 에서 `desktop/run_office_app.bat` 로 확인 필요.

## 7. 되돌리기

- 이 PR 은 서버 1파일 + UI 1줄 + 테스트 3파일 + `desktop/` 신규 폴더다. 문제가 생기면 `desktop/` 폴더를 지우고 서버 3개 커밋을 revert 하면 기존 동작으로 돌아간다.
- 로컬 POST 헤더가 불편하면 `OFFICE_LOCAL_CLIENT_HEADER=off` 로 끌 수 있다(권장하지 않음).

## 8. 후속 수정 (2026-12-06 14:xx) — 앱이 외부 터널까지 켠다

**증상**: 앱을 켜면 브리지 서버(`127.0.0.1:8765`)는 떴지만, 밖에서 `https://judo-schilling-carport.ngrok-free.dev` 로 붙으면 `ERR_NGROK_3200`(endpoint 없음). 원인은 `desktop/main.js` 가 `pc_office_server.py` 만 띄우고 `ngrok` 터널은 띄우지 않은 것 — `pc_office_server.py` 에는 터널 내장 플래그가 없고, 터널은 원클릭 런처(`scripts/launch_office.py`)가 담당한다.

**수정**
- `launch_office.py`: `--tunnel-only` 모드 추가 — 서버는 그대로 두고 `open_tunnel()`(ngrok 고정 도메인 `.office_ngrok.json` → cloudflared → `ssh -R` 폴백)만 실행. 결과를 `TUNNEL_OK <주소> <방식>` / `TUNNEL_FAILED <사유>` 한 줄로 알리고, 부모(Electron)의 stdin 이 닫히거나 SIGTERM 이 오면 터널 프로세스와 `.office_bridge.tunnel` 을 정리한다. 시험용 `--tunnel-file`/`--tunnel-log` 경로 옵션.
- `desktop/main.js`: 앱 기동 시 `launch_office.py <포트> --tunnel-only` 를 자식으로 띄우고(`pythonCandidates()` 재사용), 종료 시 `stopTunnel()`(stdin EOF → 8초 뒤 `taskkill /T /F`)을 `stopServer()` 와 함께 기다린다. `.office_bridge.tunnel` 주소로 `/health` 를 찔러 **이미 살아 있는 터널은 재사용**(고정 도메인 중복 실행 방지 — `start_office.bat` 과 같이 켠 경우). 실패는 20초 뒤 1회 재시도. 트레이에 `외부 주소 복사`·`터널 다시 시작` 추가, 툴팁에 터널 상태.
- `desktop/tunnel.js`(신규, 순수 함수): 자식 출력 줄 파싱(`TUNNEL_` 이벤트, 파이프 청크 경계 carry 처리), `.office_bridge.tunnel` 주소 추출, 트레이 상태 문구, `shouldOpenTunnel`.

**검증**
| 층 | 명령 | 결과 |
|---|---|---|
| 서버·데스크톱 계약 | `cd scripts && python -m unittest test_office_bridge test_office_hardening test_office_reliability test_local_council test_ngrok_tunnel test_self_update test_desktop_stage` | 211 pass (skip 1) |
| 저장소 테스트 | `python -m unittest discover -s tests` | 78 pass |
| 무대·터널 로직(Node) | `node desktop/tests/stage_logic.test.js` · `node desktop/tests/tunnel_logic.test.js` | 11 · 9 pass |
| 구문 | `node --check desktop/main.js` · `node --check desktop/tunnel.js` | 통과 |
| 실서버 스모크 | 서버(8899) + `--tunnel-only`(가짜 ngrok) → `/api/live.tunnel_url` = `https://judo-schilling-carport.ngrok-free.dev`, 런처 stdin 닫으면 exit 0·터널 파일 삭제·ngrok 잔존 0 | 통과 |

- **아직 못 한 것**: 실제 PC 에서의 ngrok 실측(Electron 창·트레이·winget ngrok)은 PC 에서 `git pull` 후 아이콘 재실행으로 확인 필요. 이 환경에는 Electron/디스플레이가 없다.
- **되돌리기**: `desktop/tunnel.js` 를 지우고 `main.js` 의 `startTunnel/stopTunnel` 호출 3곳(`app.whenReady`, `before-quit`, 트레이)을 빼면 이전 동작(서버만)으로 돌아간다.
