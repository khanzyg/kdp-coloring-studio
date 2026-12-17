# R4 재교차검수 3차 보고서 (제미나이) — P1-S5 조회 정책 정리본 (`t5i`)

- **검수 일시**: 2026-12-18 KST
- **검수 담당**: 제미나이 (요청 모델: 제미나이 4 네온 · 높음 / 앱·클라이언트 실제 관측값 기준, 코드 수정 없음)
- **검수 대상**: `ai-office-mini/chef.css`, `ai-office-mini/chef.js` (작성자 코덱스 `t5i`)
- **단일 정본**: `docs/03-plans/2026-12-17-uiux-master-spec.md` (§1, §5-1~§5-6, §7 P1-S5)
- **참조 이전 판정**: `job_2ecbd5b048b4/worktrees/shared/_work/reports/2026-12-17/p1/r4/review.json` (R4-1~R4-7). 참고로 지정 경로의 `job_00eb53b270b9/.../r4/review.json` 파일은 존재하지 않음(`t5i/report.md:9`와 동일 확인).
- **적용 스킬**: `verification-before-completion` (모든 판정은 헤드리스 Chromium `158.0.8127.18` + Playwright 신규 실측 근거 기반)
- **최종 판정**: **`pass`** (차단 결함 0건, 비차단 권고 1건 · 비차단 미확인 1건)

---

## 1. 산출물 무결성 및 정적 검사

| 항목 | 대상 | 실측 결과 | 판정 |
|---|---|---|---|
| SHA-256 일치 (검수 전·후 & `t5i/report.md:35–36`) | `ai-office-mini/chef.css` | `6AE396661DE109DD2C8A7BF7746C368223BD4498EE84ECCC063080D76795222E` | PASS |
| SHA-256 일치 (검수 전·후 & `t5i/report.md:35–36`) | `ai-office-mini/chef.js` | `2A139A05F67C7EB59552F787F74898870951B0085C4DEDA9FFB8ECDB09984A60` | PASS |
| 구문 검사 | `node --check ai-office-mini/chef.js` | `exit 0` | PASS |
| raw hex / raw `rgb()`·`rgba()` | `chef.css`, `chef.js` (주석 제외) | `chef.css`: `0 / 0`, `chef.js`: `0 / 0` (`@import url("tokens.css");` 유지) | PASS |
| 산출물 코드 수정 여부 | `write_scope` 외 파일 | 수정 0건, 작업 트리 임시 파일 잔류 0건 | PASS |

---

## 2. 핵심 검수 결과 (R4-1 ~ R4-7 및 §1·§5-1·§5-3)

### 2-1. R4-6 해소 확인 — 숨김·복귀 프로젝트 조회 및 로딩 해제 (`PASS`)
- **코드 근거**: `ai-office-mini/chef.js:754`, `812–823` (`openSheet`), `2441–2482` (`setProjectsBusy`·`abortProjects`·`loadProjects`), `2603–2626` (`setQueriesPaused`), `2768–2782` (`visibilitychange`/`pagehide`/`pageshow`).
- **Playwright 390×844 실측**:

| 시나리오 | 숨김 중 요청 | 복귀 후 `GET projects` | 로딩/텍스트 최종 상태 | 판정 |
|---|---:|---:|---|---|
| **R4-6 원 재현** (첫 GET 2,400ms 지연 중 시트 열기 → 숨김 2회+`pagehide` 2,600ms → 복귀 2회+`pageshow`) | `0` | **`1`** (총 2회, **158ms** 내 복구) | 숨김 중 `aria-busy="false"`, `"화면 복귀 시 다시 조회합니다"` → 복귀 후 `R4-project ●`, `aria-busy="false"` | PASS |
| 완료 후 재숨김 → 재복귀 | `0` | **`0`** | 기존 목록 유지, 중복 조회 없음 | PASS |
| 시트 닫힌 채 첫 GET 중단 → 복귀 → 이후 시트 열기 | `0` | 복귀 시 **`0`** / 시트 열 때 **`1`** | `closed-reopen-proj`, `aria-busy="false"` | PASS |
| `AbortSignal` 무시 지연 응답(`STALE_SHOULD_IGNORE`)이 새 요청(`FRESH_REQ2`) 이후 도착 | — | — | `reqId` 가드로 옛 응답 무시, `FRESH_REQ2` 유지, `aria-busy="false"` | PASS |
| 정상 빈 목록 `[]` 수신 후 시트 닫기→열기 | — | 재열기 시 **`0`** | `"Git 프로젝트를 찾지 못했어요"`, `aria-busy="false"` (`projectsLoaded=true` 구분) | PASS |
| HTTP 502 실패 | — | — | `"프로젝트 조회 실패"`, `aria-busy="false"` | PASS |
| 수동 새로고침 중단 후 복귀 + 모드 전환(`chef→normal→chef`) | `0` | 복귀 **`1`** / 모드 왕복 **`0`** | `fresh-refresh`, `aria-busy="false"` | PASS |

### 2-2. R4-7 해소 확인 — 첫 진입 안내 vs 승인·거절·재시도 버튼 (`PASS`, 시각 겹침 1건 비차단 권고)
- **코드 근거**: `ai-office-mini/chef.css:1044–1121`, `1372–1396`, `ai-office-mini/chef.js:675–684`, `1481–1522`, `2819–2828`.
- **Playwright 390×844 신규 컨텍스트 실측** (`#chefToast` 노출 중):

| 요소 | 측정 좌표 (`x`, `y`, `w×h`) | 중심 `elementFromPoint` | 클릭 시 POST 전송 | 판정 |
|---|---|---|---|---|
| `#chefToast` | `x=97.5–292.5`, `y=615.44–692` (`195×76.56`) | `pointer-events: none` (통과) | — | 동작 행 이격 (`35px`) |
| `#apOk` (정상) | `x=21–191`, `y=727–771` (`170×44`) | 본인 소속 (`SPAN` 내부) | **`1`회** | PASS |
| `#apNo` (정상, 별도 실행) | `x=199–369`, `y=727–771` (`170×44`) | 본인 소속 (`SPAN` 내부) | **`1`회** | PASS |
| `#apRetry` (오류 후) | `x=258.33–369`, `y=727–771` (`110.67×44`) | 본인 소속 (`#apRetry`) | **`1`회** (누적 2회) | PASS |
| `#apDetailBtn` | `x=21–45`, `y=687–719` (`24×32`) | 본인 소속 (`#apDetailBtn`) | 겹침 0px | PASS |

- **비차단 권고 사유**: R4-7의 차단 조건(동작 행 밖 배치, 버튼 글자·터치 영역 보장, 안내 중 각 버튼 1회 POST)은 모두 충족했다. 다만 `#apBar` 전체 높이(`179.28–220.88px`)가 `--layout-thumb-zone-h`(`96px`)보다 커서, 4.2초 최초 안내 동안 `#chefToast`(`y=615.44–692`)가 `#apBar` 내부의 `.ap-main` 요약(`y=613.72–719`) 및 오류 문구 상단(`y=685.41–692`)을 시각적으로 일부 가린다. `pointer-events: none`과 상단 sticky `#apBanner` 병기로 실사용 차단은 없으나, P2-S8에서 승인창 표시 시 토스트를 상단 배너 아래 또는 `#apBar` 위로 이동하도록 권고한다.

### 2-3. R4-1 — 숨김 시 타이머·폴링·애니메이션 중단 (`PASS`)
- **코드 근거**: `ai-office-mini/chef.js:404`, `676`, `748`, `794`, `899–965`, `2103–2130`, `2518–2530`, `2603–2626`, `ai-office-mini/chef.css:1407–1411`.
- **Playwright 390×844 실측**:

| 숨김 시점 | 숨김 시간 | `#qpSecN` (시작→끝→복귀) | 숨김 중 요청 | 애니메이션 정지 | 복귀 후 요청 (`sync` / `qp GET` / 추가 `POST`) | 판정 |
|---|---:|---|---:|---|---|---|
| 전략 GET 예약 후 | `4,200ms` | `0초` → `0초` → `4초` | `0` | `11/11 paused` | `1` / `1` / `0` (총 POST `1`) | PASS |
| 전략 POST 진행 중 | `4,200ms` | `0초` → `0초` → `4초` | `0` | `11/11 paused` | `1` / `1` / `0` (총 POST `1`) | PASS |
| 전략 GET 진행 중 | `4,200ms` | `3초` → `3초` → `7초` | `0` | `11/11 paused` | `1` / `1` / `0` (총 POST `1`, 총 GET `2`) | PASS |
| 초기 `document.hidden=true` 부팅 | `1,600ms` | 토스트 `false` | `0` | — | 가시 전환 시 `sync` `1`회 | PASS |

### 2-4. R4-5 — 늦은 응답 `reqId` 무시 및 편집 보존 (`PASS`)
- **코드 근거**: `ai-office-mini/chef.js:387–450`, `2065–2080`, `2131–2322`, `2350–2404`.
- **Playwright 390×844 실측** (A 취소 → B 요청 → B1 중 숨김·복귀 2회 → `#qpPrompt` 편집 → 재숨김·복귀 2회):

| 조건 | A POST / B POST | A GET / B GET | 최종 `#qpPrompt` | `#qpSec` 숨김 | 판정 |
|---|---:|---:|---|---|---|
| 기본 `fetch` · A 지연 200 pending | `1 / 1` | `1 / 2` (숨김 전 1 + 복귀 1) | `"편집한 B 프롬프트"` | `true` | PASS |
| 기본 `fetch` · A 지연 HTTP 502 | `1 / 1` | `1 / 2` | `"편집한 B 프롬프트"` | `true` | PASS |
| `AbortSignal` 무시 · A 지연 200 pending | `1 / 1` | `1 / 2` | `"편집한 B 프롬프트"` | `true` | PASS |
| `AbortSignal` 무시 · A 지연 HTTP 502 | `1 / 1` | `1 / 2` | `"편집한 B 프롬프트"` | `true` | PASS |
| `AbortSignal` 무시 · B2 진행 중 A 지연 200 도착 | `1 / 1` | `1 / 2` | `"편집 보존됨"` | `true` | PASS |
| `AbortSignal` 무시 · B2 진행 중 A 지연 502 도착 | `1 / 1` | `1 / 2` | `"편집 보존됨"` | `true` | PASS |

### 2-5. §1·§5-1·§5-3·R4-2·R4-3·R4-4 회귀 확인 (`PASS`)
- **레이아웃 (§1, §5-1)**:
  - `1440×900`: 상단 `48px`, 피트월 `44px`, 3열 `302.391 / 729.609 / 360px` (`clamp` 식 + 패딩·간격 12px 기준 일치), 가로 넘침 `0px`.
  - `768×900` / `1199×900`: 2열 `392 / 340px`, `823 / 340px`, 가로 넘침 `0px`.
  - `390×844`: 상단 `44px`, 피트월 `48px`, 단일 활성 패널(`visiblePanes=1`), 하단 3탭 `56px`, 시트 스냅 `88 / 464.19 / 776.47px`, `#qpText`·`#tpInput` `16px`, 가로 넘침 `0px`.
- **6톤 매핑 및 `stopped` 비실패색 (§5-3)**:
  - `26`개 상태 × `2`개 테마 × `3`개 위치(`#f1Status`, `#ckJobStatus`, `.ord .ck-chip`) = **`156`건 불일치 `0`건**, 고유 인라인 SVG **`6`종**.
  - `stopped`: 라벨 `"중단"`, 톤 `"idle"`, 아이콘 RGB 다크 `(143,163,166)` (`#8fa3a6`) / 라이트 `(82,102,105)` (`#526669`), 실패색(`#f87171`/`#b91c1c`) 미사용.
- **R4-3 대비 실측 (`#ckJobStatus`, 전환 정착 상태)**:
  - **다크**: 경계 `5.811–9.629:1` (최저 `failed`), 아이콘 `4.967–7.469:1` (최저 `failed`), 본문 `10.887–11.996:1` (최저 `approval`).
  - **라이트**: 경계 `4.923–6.702:1` (최저 `approval`), 아이콘 `4.204–5.568:1` (최저 `approval`), 본문 `13.924–14.540:1` (최저 `failed`).
  - 전 조합 WCAG 기준(본문 `>= 4.5:1`, 아이콘·경계 `>= 3:1`) 충족.
- **R4-4 `prefers-reduced-motion: reduce`**:
  - `#apOk` 160ms 누름 중 `:active = true`, `transform: "none"`, `opacity: "0.82"`, `transition: "opacity 0.12s linear"`, 파티클·비행 칩 `0`개.

---

## 3. 비차단 · 미확인 범위

1. **시각 개선 권고(비차단)**: 모바일(`<= 767px`)에서 승인창(`#apBar`)과 토스트(`#chefToast`)가 동시에 뜰 때 `.ap-main` 텍스트와 겹치지 않도록 토스트를 상단 영역이나 `#apBar` 상단 바깥으로 배치하는 개선(P2-S8 반영 권고).
2. **환경 제약(미확인)**: 실기기 iOS(Safari/WKWebView)의 `env(safe-area-inset-*)`·가상 키보드 전개, 모바일 OS 실제 백그라운드 전환, 운영 서버(8765·8770) 실데이터 왕복 및 `v5.js`·`talk-schema.js` 통합 실행은 격리된 헤드리스 Chromium 합성 환경 특성상 미확인.
