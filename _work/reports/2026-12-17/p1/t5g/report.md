# P1-S5 경합 수정 보고서 (`t5g`) — R4-5 복귀 경합·편집 유실 수정

- 작성: 2026-12-17 KST · `t5g` · 제미나이(제미나이 4 네온, 높음)
- 정본 기준: `docs/03-plans/2026-12-17-uiux-master-spec.md` (§1, §5-1, §5-3, §5-5, §5-6)
- 기준 원본: `job_3c4ca3c44cba`의 `ai-office-mini/chef.css`·`chef.js`, `t5fix/report.md`, `r4/review.json`·`r4/report.md`
- 적용 스킬: `verification-before-completion` (수정 전 R4-5 실패 재현 → 수정 후 전 항목 헤드리스 Chrome `159.0.8154.59` 신규 실측)
- 쓰기 범위 준수: `ai-office-mini/chef.css`, `ai-office-mini/chef.js`, `_work/reports/2026-12-17/p1/t5g/report.md` 외 파일 생성·수정 0건(임시 파일 작업 트리 잔류 0건). 8765·8770 서버 제어, `git push`, `npm install`, `tokens.css`·`world3d.js`·`three.min.js` 수정 없음.

## 최종 산출물 무결성

| 파일 | SHA-256 | 정적 검사 |
|---|---|---|
| `ai-office-mini/chef.css` | `52BB40ADEC007CC6A987C4B1FBB176421141A4081234008B26683F83864A2A99` | `@import url("tokens.css");` 확인 · raw hex `0`건 · raw `rgb()/rgba()` `0`건 (`t5fix` 통과본 그대로 승계) |
| `ai-office-mini/chef.js` | `ECBEFEA02B9C093493678AA217476BDB9F839DC5AE676ADDDFE1D4D7E838A3C3` | `node --check ai-office-mini/chef.js` 통과 (`exit 0`) |

---

## 1. R4-5 및 유사 경합 대응표

| 구분 | 수정 위치 (`ai-office-mini/chef.js`) | 이전 동작 | 이후 동작 |
|---|---|---|---|
| **R4-5 ① 요청 취소 신호 연결** | `api()` 387–438행, `qpReset()` 2113–2126행, `askStrategy()` 2131–2180행, `fetchPlanOnce()` 2205–2277행 | `qpReset()`이 `S.qp.ctrl.abort()`를 호출해도 `api()`가 자체 `AbortController`만 사용해 `opts.signal`이 무시됨. 취소된 A의 `fetch`가 그대로 살아 늦게 응답함. | `api()`가 `opts.signal`을 실제 `fetch` 신호와 연결하고(외부 취소는 `code: "aborted"`, 타임아웃은 `code: "timeout"` 구분, `.finally()`에서 리스너 정리), `qpReset()`이 상태·토큰을 먼저 무효화한 뒤 `prevCtrl.abort()`를 호출함. |
| **R4-5 ② 소유권 토큰 검사 선행 (`inFlight` 오염 차단)** | `S.qp` 354–359행, `isCurrentQpFlight()` 2065–2072행, `askStrategy()` 2152–2179행, `fetchPlanOnce()` 2232–2276행 | `fetchPlanOnce()`의 `.then`/`.catch`가 `reqId !== S.qp.reqId` 확인 **전에** `S.qp.inFlight = false`를 실행해, 취소된 A의 늦은 응답(200/502)이 진행 중인 B의 `inFlight`를 해제함. | `reqId` + `ticket` + 단조 증가 `flightId`(`S.qp.flightSeq`/`inFlightId`) + `settledReqId`를 모두 검사하는 `isCurrentQpFlight()`를 성공·오류 양쪽 최상단에서 선행 실행. `AbortSignal`을 무시하는 최악의 지연 응답이라도 현재 요청이 아니면 `inFlight`·상태·UI를 절대 건드리지 못함. |
| **R4-5 ③ 단일 완료·편집 버퍼 보호** | `isEditingProposalPrompt()` 2057–2064행, `resumeQuickPlan()` 2099–2112행, `schedulePlanPoll()` 2191–2204행, `acceptProposal()` 2290–2302행, `renderProposal()` 2331–2379행 | 완료 후에도 `settledReqId`나 편집 여부 가드가 없어, 같은 `reqId`의 두 번째 응답이 `acceptProposal()` → `renderProposal()`을 재실행해 `#qpPrompt` 편집값을 원본으로 덮어씀. | 완료·치명 오류 시 `S.qp.settledReqId = reqId`로 1회만 적용되도록 잠그고 `acceptProposal()`에서 동일 `reqId` 재적용 차단. `#qpPrompt` 편집 상태(`promptDirty`/`promptDraft` 및 원본 대비 값 변화)를 감지해 `resumeQuickPlan()`/`schedulePlanPoll()`/`fetchPlanOnce()`/`acceptProposal()`/`renderProposal()`이 편집 버퍼를 덮어쓰거나 재조회하지 않도록 보호. |
| **유사 경합 ④ `sync()` 숨김·중복·모드 전환 가드** | `S` 349행, `setMode()` 730–754행, `abortSync()` 896–905행, `sync()` 922–959행, `decide()` 1510–1542행, `visibilitychange`/`pagehide`/`online` 2714–2753행 | `document.hidden && force===true` 경로에서 숨김 중 `sync` 가능, 연속 `visibilitychange` 시 중복 `GET sync` 발생, 일반 모드 전환 후 지연 `sync` 응답이 상태를 갱신할 수 있음. | `document.hidden`이면 무조건 `sync` 차단. `S.syncCtrl`·`S.syncInFlight`·`S.syncJobId`·`S.wasHidden`으로 동일 작업 중복 복귀 `GET sync` 방지, 숨김·모드 전환 시 `abortSync()`로 진행 중 `sync` 취소 및 `S.gen` 증가. |
| **유사 경합 ⑤ `syncTalk()` 소유권·복귀 중복 방지** | `S.talk` 351–354행, `abortTalk()` 1749–1759행, `openThread()` 1760–1781행, `closeThread()` 1782–1793행, `syncTalk()` 1802–1852행 | `syncTalk()`에 `reqId`/`inFlight`/`document.hidden` 가드가 없고 `.catch`에 스레드 확인이 없어 필터·스레드 전환 시 지연 응답/오류가 최신 목록을 덮어쓰며, 복귀 시 `visibilitychange`의 `syncTalk(true)`와 `applySync()`의 `syncTalk()`이 겹쳐 2회 호출됨. | `S.talk.reqId`/`ctrl`/`inFlight`/`inFlightId`/`lastOkAt` 도입. 오래된 필터·스레드 응답/오류 차단, 숨김·종료 시 `abortTalk()`, 복귀 시 `syncTalk` 1회만 전송. |
| **유사 경합 ⑥ `loadProjects()`·타이머 정리** | `abortProjects()`/`loadProjects()` 2425–2456행, `triggerOneShot()`/`burstDone()` 274–315행 | `loadProjects()`에 중복 방지·`reqId`·숨김 가드 없음. `ACTIVE_TIMERS`가 만료 후 항목을 비우지 않음. | `projectsReqId`/`projectsInFlight`/`projectsCtrl`로 중복 `GET projects`와 지연 덮어쓰기 차단. 원샷 타이머 완료 시 `ACTIVE_TIMERS` 자체 정리. |

---

## 2. 헤드리스 Chrome 실측 근거 (`Chrome 159.0.8154.59`)

### 2-1. R4-5 수정 전(재현) vs 수정 후(통과) 실측 비교 (390×844)

재현 경로: 전략 A 요청 → A 첫 GET 시작 후 취소 → 전략 B 요청 → B 첫 GET(3,500ms) 중 탭 숨김 → A 응답 도착 후 복귀 + 연속 `visibilitychange` → `#qpPrompt`를 `"편집한 B 프롬프트"`로 편집 → B 첫 GET 완료 대기 → 편집 상태에서 숨김→복귀 연속 2회.

| 시나리오 | 수정 전 B GET / 최종 `#qpPrompt` | 수정 후 B POST / B GET | 수정 후 편집 직후 → B1 완료 후 → 연속 복귀 2회 후 | 페이지 오류 | 판정 |
|---|---:|---:|---|---:|---|
| A 지연 4,200ms · 200 pending (기본 `fetch` + `signal`) | `2` / `"원본 B 프롬프트"` (**유실**) | `1` / **`1`** | `"편집한 B 프롬프트"` → `"편집한 B 프롬프트"` → `"편집한 B 프롬프트"` | `0` | **PASS** |
| A 지연 4,200ms · HTTP 502 (기본 `fetch` + `signal`) | `2` / `"원본 B 프롬프트"` (**유실**) | `1` / **`1`** | `"편집한 B 프롬프트"` → `"편집한 B 프롬프트"` → `"편집한 B 프롬프트"` | `0` | **PASS** |
| A 지연 4,200ms · 200 pending (`AbortSignal` 무시 최악 조건) | `2` / `"원본 B 프롬프트"` (**유실**) | `1` / **`1`** | `"편집한 B 프롬프트"` → `"편집한 B 프롬프트"` → `"편집한 B 프롬프트"` | `0` | **PASS** |
| A 지연 4,200ms · HTTP 502 (`AbortSignal` 무시 최악 조건) | `2` / `"원본 B 프롬프트"` (**유실**) | `1` / **`1`** | `"편집한 B 프롬프트"` → `"편집한 B 프롬프트"` → `"편집한 B 프롬프트"` | `0` | **PASS** |
| 대조군 · A 지연 250ms · 200 pending | `1` / `"편집한 B 프롬프트"` | `1` / **`1`** | `"편집한 B 프롬프트"` → `"편집한 B 프롬프트"` → `"편집한 B 프롬프트"` | `0` | **PASS** |

### 2-2. 유사 경합 실측 (1440×900)

| 항목 | 실측값 | 판정 |
|---|---|---|
| `syncTalk` 필터 급전환 (`codex` 600ms 지연 → `claude` 40ms) | `"최신 로두 필터 응답"` 유지, 오래된 덱스 응답 차단 (`talkStalePrevented: true`) | **PASS** |
| 복귀 + 연속 `visibilitychange` 2회 주입 시 `sync` / `talk` 호출 수 | `syncAfterResume: 1` / `talkAfterResume: 1` | **PASS** |
| 프로젝트 새로고침 연속 2회 클릭 시 `GET projects` 수 | `projDelta: 1` | **PASS** |

### 2-3. R4-1~R4-4 및 S5 회귀 실측

| 항목 | 실측값 | 판정 |
|---|---|---|
| **R4-1 (예약 후 숨김 3.6s)** | 숨김 중 전체 호출 `0`, `#qpSecN` 변경 `0`(`0초`→`0초`), CSS 애니메이션 `paused`, 복귀 후 전략 GET `1` · 일반 sync `1` · 전략 POST `1`, `#qpSecN` `3초` 갱신 | **PASS** |
| **R4-1 (POST 중 숨김 3.6s)** | 총 POST `1`, 숨김 중 GET `0`, 복귀 후 GET `1` | **PASS** |
| **R4-1 (GET 중 숨김 3.6s, 숨김 중 pending 응답)** | 총 GET `2`(숨김 전 1 + 복귀 후 1), 숨김 중 추가 GET `0`, 복귀 후 GET `1` | **PASS** |
| **R4-2 (390×844 승인 오류 0/1/3줄)** | 정상·1줄·3줄 전부 버튼 `y = 727–771`, 중심 `y = 749`, 최소 폭×높이 `110.656×44px` (`>= 48×44`), `#apState.bottom = 719 <= 727`, `#qpText`/`#tpInput` `16px` | **PASS** |
| **R4-3 (`#ckJobStatus` 경계 대비)** | 다크 최저 `5.811:1` (`failed`, 최고 `9.629:1`), 라이트 최저 `4.923:1` (`approval`, 최고 `6.702:1`), 12개 조합 전부 `>= 3:1` | **PASS** |
| **R4-4 (`prefers-reduced-motion: reduce`)** | `#apOk` 160ms 누름 중 `:active = true`, `transform: "none"`, `opacity: "0.82"`, `transition: "opacity 0.12s linear"` | **PASS** |
| **1440×900 3열 · 상태 계약** | 열 `302.391 / 729.609 / 360px`, 가로 넘침 `0px`, `stopped` 톤 `idle` · 라벨 `중단`, 페이지 오류 `0`건 | **PASS** |

---

## 3. 미확인 범위

- 실기기 iOS(Safari / WKWebView) 환경의 `env(safe-area-inset-*)` 노치·홈인디케이터 및 소프트웨어 키보드 전개 시 실제 좌표.
- 모바일 OS의 실제 앱 백그라운드 전환(프로세스 일시 중지/재개)과 운영 서버(8765·8770) 실데이터 왕복 및 타 모듈(`v5.js`·`talk-schema.js`) 통합 실행(격리된 헤드리스 Chrome과 로컬 127.0.0.1 합성 응답·`visibilitychange` 주입으로 검증함).
