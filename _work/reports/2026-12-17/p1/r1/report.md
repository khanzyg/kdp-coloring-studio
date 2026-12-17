검수자: 제미나이 4 네온(높음) · 대상: P1-S1(`ai-office-mini/webgl-diag.js`, `ai-office-mini/index.html`) 및 P1-S2(`ai-office-mini/v5.js`, `t0` 승계분) · 적용 스킬: `verification-before-completion`

# R1 교차검수 보고서 — 코덱스 S1·S2(승계분)

- 검수 일시: 2026-12-17 KST (`job_41c91d524952` · `r1`)
- 정본 기준: `docs/03-plans/2026-12-17-uiux-master-spec.md` §2-1, §2-2(8대 규격), §2-3, §7, §8
- 최종 판정: **`pass`** (코드·diff·PC 헤드리스 Chromium 런타임 검증 전 항목 통과; iOS 실기기 항목은 `issues`에 `미확인`으로 분리 명시)
- 산출물 코드 수정: **0건** (검수 전용 `write_scope` 내 보고서 2개만 작성)

---

## 1. 보호 파일 · 변경 범위 · 구문 검증

| 항목 | 명령 / 대상 | 측정값 | 판정 |
|---|---|---|---|
| JS 구문 검사 | `node --check ai-office-mini/webgl-diag.js` | exit `0` | 통과 |
| JS 구문 검사 | `node --check ai-office-mini/v5.js` | exit `0` | 통과 |
| `desktop/stage/vendor/three.min.js` | `git diff HEAD -- ...` / SHA-256 | 변경 0줄 · r128 · `7ae04663bb431808bc025280122162029ea3a354efc5fcca8bd8f95d1a1933e9` | 통과 |
| `ai-office-mini/vendor/three.min.js` | `git diff HEAD -- ...` / SHA-256 | 변경 0줄 · r160 · `13767d37502d7b7b72296eac9bc699d083743de85b7ba17557f6842fe789b857` | 통과 |
| `desktop/stage/world3d.js` | `git diff HEAD -- ...` / SHA-256 | 변경 0줄 · `2d20498b0a8f61643bcc83d08dfe2adbe5ac15a7fe80a3c3718128bb50b06a53` | 통과 |
| `ai-office-mini/index.html` | `git diff HEAD -- ai-office-mini/index.html` | `+2 / -0` (1815행 `<div id="webgl-diag"></div>`, 5157행 `<script src="webgl-diag.js"></script>`). 2165행 `vendor/three.min.js` 이후 · 5158행 `v5.js?v=7` 직전 로드 | 통과 |
| S1·S2 승계 무결성 | SHA-256 대조 (`t0/report.md` 기준) | `webgl-diag.js` `3089bb02...`, `index.html` `72d490fc...`, `v5.js` `1a1a5202...` 전원 일치 | 통과 |

---

## 2. 8대 WebGL 필수 규격 항목별 근거

> 런타임 실측은 Node Playwright 헤드리스 Chromium(`--use-gl=angle --use-angle=swiftshader`, 뷰포트 `390×844`)에서 `page.route`로 로컬 `ai-office-mini/` 정적 파일만 직접 응답하고 외부·API(`8765`·`8770`) 요청을 차단한 상태로 수행했다.

| 규격 | 코드 근거 (파일·줄) | 런타임 측정값 (Playwright) | 판정 |
|---|---|---|---|
| **1. `canvas:` 직접 전달 금지 · `domElement` 1회 `appendChild`** | `v5.js:2098-2099` 초기 빈 `<canvas id="holoCanvas">` 제거. `v5.js:640,644` `new THREE.WebGLRenderer(options[i])`에 `canvas` 키 없음(`{antialias:true,alpha:false}`). `v5.js:660-663` 성공 시 `host.appendChild(renderer.domElement)` 1회 실행. | 일반 사무실 최초 진입 시 `#holo` `appendChild` 횟수 `1`, `#holo > canvas#holoCanvas` `1`개, `webgl-diag` 출력 `"canvas": false`, `"antialias": true`, `"alpha": false`. | 통과 |
| **2. 가시성·크기 3조건 동시 만족 후 생성 (`rect≥2`, `display:none` 없음, 첫 `rAF` 이후)** | `v5.js:601-604` `requestStage()`는 동기 생성 없이 `requestAnimationFrame(syncStage)`만 예약. `v5.js:557-566` `visibleHost()`가 `rect.width >= 2 && rect.height >= 2` 및 호스트→루트 `getComputedStyle(el).display === "none"` 전수 검사. `v5.js:617` `boot` 이벤트 발행 뒤 재확인. | 기본 `chef` 부트 시 `ctorCalls=0`, `phase="suspended"`, `#holoCanvas=0`. `#stage` `display:none` 시 `ctorCount=0`. `#holo` `1×1px` 시 `ctorCount=0`. 가시·정상 크기 복구 시 `width=364 height=504.390625`, `display:none 없음`, `phase="live"`. | 통과 |
| **3. `kenshi` 등 비3D 테마 WebGL 생성 금지** | `v5.js:547-555` 허용 목록 `holoThemes` 8종(`index.html:4412-4422` 전체 9종 중 `kenshi-dojo` 제외) + `window.KEN && window.KEN.active` 차단. `v5.js:2103-2107` `MutationObserver`(`data-theme`)로 전환 즉시 `requestStage()`→`parkStage()`. | `office.theme.v1="kenshi-dojo"` 상태로 일반 사무실 진입 시 `kenActive=true`, `ctorCount=0`, `phase="suspended"`, `canvases=0`. `night-studio` 전환 시 `phase="live"`, `canvases=1`. `kenshi-dojo` 복귀 시 `phase="suspended"`, `canvases=0`. | 통과 |
| **4. `powerPreference` 제거 · `antialias:false` 폴백 사다리** | `v5.js` 전체 검색 결과 `powerPreference` 0건, `WebGL1Renderer` 0건. `v5.js:640-655` `[{antialias:true,alpha:false}, {antialias:false,alpha:false}]` 2단계 시도 후 실패 시 `degrade()`→`showFallback()` + `holo:state`(`phase:"degraded"`, P2-S6 2.5D 연결 훅). `v5.js:491,500,625` `SRGBColorSpace` 상수 존재 가드 유지. | `webgl-diag` 옵션 `"powerPreference": "제거(미지정)"`. `getContext` 실패 주입 시 정확히 2회 시도(`#1`, `#2`) 후 `phase="degraded"`, `fallback=true`. (2.5D 비주얼 자체는 §7 P2-S6 범위) | 통과 |
| **5. `teardown` 순서 고정 (`forceContextLoss` → `dispose` → `domElement.remove`)** | `v5.js:628-634` `releaseRenderer(r)`: `webglcontextlost` 리스너 해제(630) → `r.forceContextLoss()`(631) → `r.dispose()`(632) → `r.domElement.remove()`(633). `v5.js:695-720` `teardown3D()`가 `cancelAnimationFrame(raf)` 및 씬 지오메트리·재질·텍스처 정리. | `forceContextLoss`·`dispose`·`domElement.remove` 호출 시퀀스 계측 결과 40/40 teardown 전수 `forceContextLoss->dispose->remove` 단일 순서 확인. 파기 후 활성 WebGL 컨텍스트 `0`. | 통과 |
| **6. 1회 한도·60초 쿨다운 삭제 · 지수 백오프(5→15→45→120s 상한)** | `v5.js` 내 구 `rebuilt`·`60000` 0건. `v5.js:545` `retryDelays = [5000, 15000, 45000, 120000]`. `v5.js:689-690` 단계 증가·120초 상한 고정. `v5.js:672` 성공 시 `retryStep = 0`. `v5.js:592-593,611,1560-1561` 숨김 중 타이머만 취소하고 `retryAt` 유지, 가시 복귀 시 잔여 시간 재예약 또는 즉시 재시도. | 연속 실패 5회 주입 시 `scheduledDelays=[5000, 4940, 15000, 45000, 120000, 120000, 120000]`, `retryAt - Date.now()` 델타 `4794 → 14878 → 44885 → 118163 → 119880ms` 확인. `webglcontextlost` 주입 직후 `losses=1`, `retryDeltaMs=4991ms`, `canvasesAfterLoss=0`. | 통과 |
| **7. 모드 전환 규약 (`suspend`/`resume`)** | `chef.js:680-715` `setMode()`가 `body.chef-on` 토글 후 `HOLO.suspend()`(chef) / `HOLO.resume()`(normal) 호출. `v5.js:579-599,2144-2145` `suspend()`가 `parkStage()`로 루프 정지+컨텍스트 파기, `resume()`이 `requestStage()`로 가시 확인 후 재생성. | `chef ↔ normal` 30회 왕복 `modeFails=0`, `ops ↔ meet` 탭 10회 왕복 `tabFails=0`, 총 41회 생성·40회 파기 후 최종 `liveLine="활성 WebGL 컨텍스트  1 (페이지 관측)"`, `#holoCanvas=1`, `pageErrors=0`. | 통과 |
| **8. `statusMessage` 원문(미절단) 디버그 노출 · 복사 버튼** | `webgl-diag.js:7-44` Shadow DOM `<dialog>` + `#toggle`·`#copy`·`#close` + 미절단 `<pre>`(`white-space:pre-wrap; overflow-wrap:anywhere`). `73·89·109` `THREE.REVISION`, `74·100·110` `#holo rect`, `75·101-107·111` `display:none` 조상, `57·76-77·112-115` 시도 옵션·DPR 상한 2, `122-161` `HTMLCanvasElement.prototype.getContext` 선행 래핑으로 내부 분리 캔버스의 `webglcontextcreationerror`/`webglcontextlost` `statusMessage` 원문 수집, `163-206` `THREE.WebGLRenderer` 콘솔·예외 전문 수집, `225-240` 클립보드 복사 및 `execCommand`/선택 폴백. | 1,241자 합성 `statusMessage`(끝 마커 포함) 주입 시 패널 본문(63,362자)에 `THREE.REVISION  160`, `#holo rect`, `display:none  없음`, 옵션, `THREE.WebGLRenderer: Error creating WebGL context`, 합성 `statusMessage` 끝 마커까지 미절단 노출 확인. `#copy` 클릭 시 63,362자 100% 일치 복사 확인. | 통과 |

---

## 3. 미확인 항목 및 비차단 참고 사항

1. **미확인 — 아이폰 실기(iOS WKWebView) 오류 원문·스크린숏 (§7 P1-S1)**: 본 검수는 Windows PC 헤드리스 Chromium에서만 수행했으므로, 실기기 배포 후 상단 `진단` → `전체 복사`를 통해 실제 iOS 오류 후반부 원문과 스크린숏 1회를 확보해야 한다.
2. **미확인 — 아이폰 실기 재진입 20/20 · 탭 왕복 30회 · 컨텍스트 1개 (§7 P1-S2)**: PC Chromium에서는 모드 왕복 30/30 · 탭 왕복 10/10 · 컨텍스트 1개 유지를 확인했으나, iOS WKWebView 실기기 검증은 배포 후 별도 확인이 필요하다.
3. **비차단 참고 — `v5.js:666-668` 동기 `webglcontextlost` 방어**: `buildScene()` 내 첫 `renderFrame()` 도중 비표준 환경이 `webglcontextlost`를 동기 발화하면 `onContextLost()`→`degrade()`에서 `renderer = null`이 된 뒤 `667행 renderer.getContext()`가 `TypeError`를 던져 `catch`에서 `degrade()`를 한 번 더 호출(백오프 1단계 스킵)할 수 있다. 표준 브라우저에서는 비동기 태스크로 전달되므로 차단 사유는 아니며 후속 P2 단계에서 `if (!renderer) return;` 가드 추가를 권장한다.
