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

## 검증

- 서버·데스크톱 테스트 296건 통과(중복 포함), 실서버 스모크(403/415/403/202 → SIGINT 0.2초, 자식 0).
- 미검증: Electron 창·트레이 실측, 무대 화면 스크린샷(작업 환경에 Chromium/디스플레이 없음). PC 확인 절차는 `desktop/README.md` 6장.
