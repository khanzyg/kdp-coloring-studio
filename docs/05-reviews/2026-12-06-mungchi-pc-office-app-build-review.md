---
date: 2026-12-06
agent: mungchi
topic: 4대장 분업(클로드 지휘) — PC 설치형 앱 빌드 설계 검토와 반영 결과
status: accepted
sources:
  - docs/03-plans/2026-12-06-mungchi-pc-office-desktop-app.md
  - scripts/pc_office_server.py
  - desktop/stage/stage.js
---

## 결론

1. 4/4 전원 응답(클로드 326초 · 코덱스 185초 · 제미나이 271초 · 그록 346초, PC 브리지 `POST /run`, 0원).
2. 클로드를 지휘자로 두고 파트를 나눴고, **클로드 판정(Electron) + 코덱스 계약/테스트 + 제미나이 무대 코드**를 그대로 채택했다.
3. 그록은 대본 대신 **레포 실측 교차검증**으로 답했고, 그 지적 3건(스냅숏 필드 소유자 단일화 · `X-Office-Client` 허용 헤더 등록 · 슬롯 반환 위치)을 코드에 반영했다.

## 파트별 채택/기각

| 파트 | 낸 것 | 채택 | 비고 |
|---|---|---|---|
| 클로드 | Electron vs Tauri 판정, `main.js` 의사코드, PR-A/B/C 패치 diff, 테스트 4건 | 대부분 채택 | `finalize_minutes` 예외 시 슬롯 누수, `--exit-on-stdin-close`, SIGBREAK 까지 반영 |
| 코덱스 | `phase/outcome/rev/events` 계약, P1 회귀 테스트(거부 응답 + 잡 0건) | 채택 | 상태 코드는 403/415 로 확정(코덱스는 401 도 제안) |
| 제미나이 | 무대 HTML/CSS/JS 전체(4만자), 키프레임 수치 표 | 코드 그대로 채택 | `pc-stage-v1` 헤더 값만 서버 값(`mungchi-office`)으로 교정, `??` 제거 |
| 그록 | 실측 표 + "병렬 시작 금지" 지적 | 지적 채택 | 대본(JSON)은 뭉치가 `desktop/stage/cast.json` 으로 작성 |

## 반영하며 고친 4대장 주장

- 클로드 "ACAO `*` 두 곳만 고치면 된다" → 실제로는 `do_OPTIONS` preflight 도 게이트해야 했다(모르는 출처 preflight 403).
- 코덱스 "거부는 401" → 로컬 UI 는 Bearer 없이 커스텀 헤더만 쓰므로 **403** 이 맞다(401 은 토큰 인증 실패).
- 제미나이 "폴링은 `/api/live` fetch" → Electron `file://` 렌더러는 `Origin: null` 이라 서버 게이트에 막힌다 → **preload IPC** 로 바꿨다.
- 그록 "ngrok 주소를 고정 문자열로 두면 빗나간다" → 서버가 `tunnel_url()` 을 읽어 **동적**으로 허용 출처에 넣는다.

## 독립 검수(제미나이) — 차단 4건 지적과 수정

PR 올린 뒤 같은 diff 를 제미나이에게 다시 보내 **적대적 검수**를 받았고, 실제 구멍 2건과 경합 2건을 고쳤다.

| 지적 | 실제 여부 | 수정 |
|---|---|---|
| 허용 원격 출처(khanzyg.github.io) 페이지가 `127.0.0.1` 을 부르면 피어 IP 가 루프백이라 로컬 무토큰 면제를 받는다 | **사실** (XSS·악성 링크로 `/exec` 가능) | `_loopback_origin()` 추가 — 토큰 면제는 **로컬에서 연 화면**으로만. 원격 출처는 Bearer 필수. 회귀 테스트 2건 추가 |
| 워치독 회수 뒤 늦은 `finish_job` / 상한 정리로 사라진 잡이 `_active` 를 한 번 더 깎아 다른 잡 슬롯을 침범 | **사실** | `slot_released` 플래그로 1회만 반환, 없는 잡이면 차감하지 않음. 테스트 2건 |
| `reap_stale` 이 `cancel_event` 를 켜지 않아 회수 후에도 대기 에이전트가 새 CLI 를 띄움 + 회수된 잡이 회의록을 저장 | **사실** | 회수 시 취소 신호 set, `run_job` finally 는 `canceled`/`error`/`reaped` 모두 회의록 저장 생략. 테스트 1건 |
| `drain_jobs` 가 목록을 읽은 뒤 `close()` 해 그 사이 접수된 잡이 누락 / `attach_worker` 경합으로 죽은 스레드 누수 | **사실**(경합) | `close()` 가 락 안에서 목록을 반환하도록 변경, `attach_worker` 는 running 일 때만, `_prune_locked` 에서 스레드 정리 |
| `_job_outcome` 이 진행 중에도 값을 내고, `stop_watchdog` 순서·stdin 중복 인터럽트 | 권장(경미) | running 이면 `None`, `reaped` 면 `failed`, 워치독 먼저 정지, stdin 인터럽트 1회 |

## 검증

- 서버·데스크톱 테스트 196건 + 워크트리 tests 65건 통과, 실서버 스모크(403/415/403/202 → SIGINT 0.2초, 자식 0).
- 미검증: Electron 창·트레이 실측, 무대 화면 스크린샷(작업 환경에 Chromium/디스플레이 없음). PC 확인 절차는 `desktop/README.md` 6장.
