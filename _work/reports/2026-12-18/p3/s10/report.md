# P3-S10 + S12 화면 훅 + S13 인앱 Safe-Area 보고서

- 작성일: 2026-12-18 KST
- 담당: `t10` (제미나이, `gemini-4-neon`)
- 정본 기준: `docs/03-plans/2026-12-17-uiux-master-spec.md` (§1, §2-2, §3-1~§3-4, §5-1, §6-1)
- 변경 파일(write_scope 내 5개 코드 파일 + 보고서/스크린숏):
  - `ai-office-mini/room3d.js` (신규, 2,356줄)
  - `ai-office-mini/room3d.css` (신규, 235줄)
  - `ai-office-mini/v5.js` (수정, 1,241줄)
  - `ai-office-mini/index.html` (수정, 5,245줄)
  - `ai-office-mini/chef.css` (수정, 1,593줄)
  - `_work/reports/2026-12-18/p3/s10/{report.md, desktop-1440-3d.png, mobile-390-3d-normal.png, mobile-390-3d-inapp.png, mobile-390-chef-inapp.png, fallback-25d.png}`

---

## 1. 구현 개요

### [1] P3-S10 — 8×6×2.8m 직교 45°/35.264° Warm Midnight Atelier 3D 방 씬
- `ai-office-mini/room3d.js` (`window.Room3D`) 신규 구현, `ai-office-mini/v5.js:653-657` `buildScene()`에서 기존 원근 홀로그램 월드를 대체해 호출한다.
- `v5.js` 상태머신(`probe/boot/live/degraded/cooldown/giveup`), 8대 WebGL 규격(`webgl-diag.js` 연동, `canvas:` 비전달, 가시성·크기 3조건, `kenshi-dojo` 비생성, `forceContextLoss → dispose → remove`, 백오프 `5/15/45/120s`, `suspend/resume`), HUD·선택 카드·하단 5탭·데이터 수신(`HOLO.live`/`HOLO.ext`)은 모두 회귀 없이 유지했다.
- `ai-office-mini/tools/room25d/bake_room.html`의 절차적 텍스처(헤링본 우드 바닥·슬레이트 벽·도시 야경 창·러그·화이트보드 DAG·벽시계·모니터 4화면)와 가구 구성을 외부 요청 0건의 오프라인 CanvasTexture로 이식했다.
- HTML 오버레이(`.r3d-overlay`, `room3d.css`)로 44×44px 투명 터치 타깃(`.r3d-hit`), 6인 신원색 이름·상태 칩(`.r3d-chip`), 말풍선(`.r3d-bubble`, 동시 최대 2개, PC 240px / 폰 180px, `clamp(8px, x, W-w-8px)`)을 WebGL 밖 DOM에 렌더한다.
- 8자세 아틀라스(`assets/room3d/manifest.json` + `assets/room3d/atlas/<key>.webp`, 1024×768 4×2)가 존재하면 자동 로드해 UV `repeat/offset`으로 8포즈를 전환하고, 없으면 기존 단일 포즈 `assets/room25d/av-<key>.webp`로 즉시 폴백한다(`room3d.js:1333-1404`).

### [2] P3-S12 — 화면 쪽 말풍선 `data-talk-id` · 문구 정제 훅
- `ai-office-mini/v5.js:246-252` `makeTalkId()`와 `compose()`(`v5.js:254-349`)에서 `state.views` 각 항목에 `talkId`를 부여한다. PC `/api/pc/live`의 `job_id`가 있으면 `exec:<job_id>`(`office.talk.v1` `<source>:<sourceId>` 규약), 이미 유효 접두사(`board:|chef:|exec:|mailbox:`)가 있으면 보존, 없으면 `""`.
- `v5.js:238-245` `cleanBubble()` 및 `room3d.js:188-195` `cleanText()`가 `(window.OfficeBubble && window.OfficeBubble.clean) ? window.OfficeBubble.clean(text) : text`로 말풍선 문구를 정제한다.
- `v5.js:721` (`Room25D.render`)과 `v5.js:981,990-992` (`Room3D.update` / `Room3D.syncView`) 모두 `talkId`와 정제된 `bubble`이 담긴 `state.views`를 전달한다. 3D 말풍선 DOM은 `data-talk-id` 속성을 노출한다(`room3d.js:1535`).
- 새 `talkId`/문구 도착 시 `talkUntil = timeAcc + 4.5` 동안 `talk` 포즈로 전환 후 `idle`/`typing`으로 복귀한다(`room3d.js:1753-1761, 1841-1860`). `cls === "run"`일 때만 160ms×2프레임 타이핑 포즈와 좌석 이동 연출이 동작한다.

### [3] P3-S13 — Pickle 인앱 웹뷰 상단 Safe-Area 보정
- `ai-office-mini/index.html:32-34, 217-223`: CSS 변수 `--app-top: 0px`를 정의하고, `html[data-inapp="1"]`/`body.inapp`에서 `--app-top: 58px` 적용(`@media (min-width: 768px)`에서는 `0px` 고정으로 데스크톱 변화 0). `.top { padding: calc(12px + var(--top) + var(--app-top, 0px)) 16px 10px; }`.
- `ai-office-mini/index.html:1835-1860`: 첫 페인트 전 인라인 스크립트로 `?inapp=1|0` 오버라이드, UA의 `Pickle`, iOS WKWebView(`!Safari/` 또는 `window.webkit.messageHandlers`), Android WebView(`; wv)`)를 감지해 `data-inapp="1"`·`body.inapp`을 부여한다.
- `ai-office-mini/chef.css:62-68`: `body.chef-on .top`의 `height`, `min-height`, `padding-top`에 `+ var(--app-top, 0px)`를 더해 셰프 모드 상단바도 앱 바 아래에 위치하도록 보정했다(768px+ 미디어쿼리는 기존 48px 고정 유지).

### [4] `index.html` 캐시버스팅 및 스크립트 로드 순서
- CSS(`index.html:1809-1813`): `v5.css?v=4`, `chef.css?v=6`, `room25d.css?v=1`, `room3d.css?v=1`, `talkroom.css?v=1`.
- JS(`index.html:5235-5243`): `three`(기존 vendor r160) → `webgl-diag.js?v=2` → `talk-schema.js?v=2` → `office-bubble.js?v=1` → `room25d.js?v=2` → `room3d.js?v=1` → `talkroom.js?v=2` → `v5.js?v=10` → `ken.js?v=1` → `chef.js?v=7`.

---

## 2. `window.Room3D` 공개 API 계약 (`ai-office-mini/room3d.js:1980-2353`)

| 메서드 / 속성 | 시그니처 | 동작 |
|---|---|---|
| `version` | `string` (`"p3-s10-1"`) | 모듈 버전 식별자 |
| `build` | `build(renderer, host, opts?) -> boolean` | 기존 씬 dispose 후 8×6×2.8m 직교 3D 씬 + HTML 오버레이 구축, 아바타/아틀라스 비동기 로드 시작. `opts`: `{ env, action, onSelect }` |
| `update` | `update(view, dt) -> void` | 뷰 반영(`ingestView`), 직교 카메라 감쇠, §3-3 모션 스텝, `renderer.render(scene, camera)`, 오버레이 투영 갱신, 폰 30fps 미만 시 DPR `1.25→1.0` 자동 하향 |
| `syncView` | `syncView(view) -> void` | WebGL 프레임 펜스 대기 없이 말풍선·칩·`data-talk-id` DOM과 뷰 상태를 즉시 동기화(`v5.js:990-992` `applyLive()` 호출) |
| `setPose` | `setPose(key, pose\|null) -> void` | 수동 포즈 고정(`idle_a`, `idle_b`, `typing_a`, `typing_b`, `think`, `talk`, `done`, `trouble`) 또는 `null`로 자동 복귀 |
| `setSelected` | `setSelected(key\|null) -> void` | 선택 아바타 링·칩·말풍선 우선순위 및 강조 갱신 |
| `setEnv` | `setEnv(envName) -> void` | 배경/조명 무드 전환(`jarvis`/`solar`/`dusk`/`abyss`/`nebula`) |
| `setAction` | `setAction(action) -> void` | 대기 행동 모드 전환(`roam`/`dance`/`rest`) |
| `setInteraction` | `setInteraction(active) -> void` | 드래그/터치 중 idle 호흡 일시정지 제어(§3-3) |
| `zoom` / `panBy` / `focusSeat` / `resetView` | 카메라 조작 | 직교 줌(`0.78~2.20`), 아이소 XZ 패닝, 좌석 포커스, 기본 뷰 복귀 |
| `hitTest` | `hitTest(clientX, clientY) -> string\|null` | 44×44px DOM 터치 타깃 앞→뒤 판정 후 Three.js Raycaster 아바타 평면 폴백 |
| `project` | `project(x, y, z) -> { x, y, u, v, clientX, clientY, visible }` | 월드 좌표를 `#holo` 로컬/뷰포트 좌표로 투영 |
| `resize` | `resize() -> void` | 호스트 크기·폰/PC 모드 전환(DPR·shadowMapSize 1024/2048)·직교 오토핏 프러스텀 재계산 |
| `dispose` | `dispose() -> void` | `scene.traverse` + 소유 리스트(`ownedGeos`/`ownedMats`/`ownedTexs` + `shadow.map`) 전량 dispose, `.r3d-overlay` 제거, `in-room3d` 클래스 해제 |
| `diagnostics` | `diagnostics() -> object` | `{ version, ready, isPhone, triangles, calls, geometries, textures, dpr, shadowMapSize, vramBytes, vramMB, fps, reducedMotion, poses, atlasLoaded, fallbackAvatars, manifestLoaded, host, camera }` |

---

## 3. 정본 명세 대조표 (§3-1 / §3-2 / §3-3 / §3-4 / §2-2)

| 절 | 명세 요구사항 | 구현 근거 (`파일:줄`) | 충족 |
|---|---|---|---|
| **§3-1 방·Shell** | 8×6×2.8m, Y-up, floor/wallL/wallR/wallBack/ceiling/window(3.2m 야경)/baseboard 정적 병합 1메시 | `room3d.js:778-861` (`mergeParts` → `Room/Shell` 1 Mesh) | 통과 |
| **§3-1 Furniture** | 책상4·의자4·모니터4(`InstancedMesh`, roughness .72~.88 / metalness .05~.15), 펜던트2, 화분, 커피, 화이트보드 | `room3d.js:863-1147` (`matShared` roughness `0.78` / metalness `0.10`, `InstancedMesh` 5종) | 통과 |
| **§3-1 Agents** | 6좌석(`codex -2.2,-1.4` / `claude 2.2,-1.4` / `gemini -2.2,1.4` / `grok 2.2,1.4` / `muse 0,2.6` / `mungchi 0,-2.6`), `PlaneGeometry(0.95,1.35)` 빌보드·`alphaTest 0.45`·`depthWrite true`·pivot `y=0`·키 1.6m·신원색 토러스 링·256×256 접지 그림자 | `room3d.js:42-47, 56-63, 720-739, 1149-1280` | 통과 |
| **§3-1 Props·Lights** | 수납장·러그·벽시계, `HemisphereLight(#cfe3ff/#3a2a1f, 1.0)` + `DirectionalLight(#ffe9cc, 2.4, castShadow)` | `room3d.js:1070-1145, 2020-2040` | 통과 |
| **§3-1 카메라·톤·그림자** | `OrthographicCamera` 45°/35.264° 오토핏, `ACESFilmicToneMapping` 1.0 + `SRGBColorSpace` 상수 가드, Bloom 0(emissive+가산 평면), `PCFShadowMap` 1024/2048 단일 캐스터 | `room3d.js:38-39, 969-1009, 1618-1686, 1951-1974` | 통과 |
| **§3-2 아바타/아틀라스** | 8자세 아틀라스(`assets/room3d/manifest.json` + `atlas/<key>.webp` 1024×768 4×2) UV 전환 + `assets/room25d/av-<key>.webp` 폴백 | `room3d.js:1283-1404` | 통과 |
| **§3-3 모션** | idle 호흡 2400ms `scaleY 1→1.015`(인터랙션 시 일시정지), 타이핑 160ms×2프레임(`cls==='run'`만), 이동 480ms/m 최대 1200ms·착석/복귀 240/300ms, 말풍선 진입 160ms/퇴장 120ms `scale(.97→1)`, 상태 링 펄스 1600ms `0.45↔0.9`(`prefers-reduced-motion` 고정) | `room3d.js:1708-1929`, `room3d.css:143-235` | 통과 |
| **§3-4 예산** | PC ≤25k tris / ≤35 calls / ≤24MB VRAM / DPR ≤2, 폰 ≤15k tris / ≤25 calls / ≤12MB VRAM / DPR ≤1.25 | 아래 §4 실측치 전부 예산 이내 | 통과 |
| **§2-2 8대 규격** | `canvas:` 비전달, 숨은 상태 비생성, `kenshi` 비생성, `powerPreference` 없음, `forceContextLoss→dispose→remove`, 백오프 5/15/45/120s, `suspend/resume`, 300ms 내 2.5D 폴백 | `v5.js:516-749`, `room3d.css:15-19` | 통과 |
| **§5-2 토큰·금지** | `room3d.css` raw hex 0건, CSS 규칙 `backdrop-filter` 0건 | `room3d.css:1-235` 검증 완료 | 통과 |

---

## 4. 실측 검증 결과 (Headless Chromium + Playwright, SwiftShader)

- 검증 환경: Node `v24.19.0`, Playwright Chromium (`--use-angle=swiftshader --enable-unsafe-swiftshader --ignore-gpu-blocklist`), 로컬 임시 정적 서버(`ai-office-mini/`).
- 문법 검사: `node --check ai-office-mini/room3d.js ai-office-mini/v5.js` → 종료코드 `0`, 런타임 `pageerror` `0건`.

### 4-1. 3D 성능 예산 · 렌더 실측 (`window.Room3D.diagnostics()`)

| 항목 | 명세 예산 (PC / 폰) | 1440×900 (DPR 2) | 390×844 리사이즈 (DPR 2) | 390×844 신규 로드 (DPR 2) | 판정 |
|---|---|---|---|---|---|
| 삼각형 (`triangles`) | ≤ 25,000 / ≤ 15,000 | **9,170** | **9,170** | **6,282** | 통과 |
| 드로우콜 (`calls`) | ≤ 35 / ≤ 25 | **24** | **24** | **24** | 통과 |
| 텍스처 VRAM (`vramMB`) | ≤ 24 MB / ≤ 12 MB | **6.73 MB** | **6.73 MB** | **3.60 MB** | 통과 |
| DPR (`dpr`) | ≤ 2.0 / ≤ 1.25 | **2.00** | **1.25** | **1.25** | 통과 |
| 그림자 맵 (`shadowMapSize`) | 2048 / 1024 | **2048** | **1024** | **1024** | 통과 |
| 카메라 | Orthographic 45° / 35.264° | `OrthographicCamera`, 45° / 35.264° | 동일 | 동일 | 통과 |
| `#holoCanvas` / `#room25dHost` | 존재 / `hidden: true` | 존재 / `hidden: true` | 존재 / `hidden: true` | 존재 / `hidden: true` | 통과 |
| 44×44px 터치 타깃 (6체) | ≥ 44×44px | 전원 `44×44px` | 전원 `44×44px` | 전원 `44×44px` | 통과 |
| 롤링 FPS (참고: SwiftShader SW) | 실기 60fps(하한 30fps) | 60.2 (SW) | 60.2 (SW) | 57.0 (SW) | 실기 미확인 |

### 4-2. 말풍선 `data-talk-id` · `OfficeBubble.clean` · 선택 · 아틀라스 계약 실측
- **`HOLO.live()` 즉시 동기화(`Room3D.syncView`)**:
  - `codex` 원문 `` `room3d.js` 직교 씬 빌드 중 `` (`job_id: "job_codex_101"`) → DOM `.r3d-bubble[data-key="codex"]`의 `data-talk-id="exec:job_codex_101"`, 정제 문구 `"room3d.js 직교 씬 빌드 중"`, 폭 PC `240px` / 폰 `180px`.
  - `gemini` (`job_id: "job_gemini_103"`) → `data-talk-id="exec:job_gemini_103"`, 동시 말풍선 2개 상한 준수.
  - `grok` (`job_id` 없음) → `state.views` `talkId: ""`.
- **선택·시트 연동**: `Room3D.project(-2.2, 0.76, -1.4)` → `Room3D.hitTest(...) === "codex"` → `HOLO.select("codex")` 시 `#holoSheet` 오픈 확인.
- **8자세 아틀라스 계약 (Playwright route mock `assets/room3d/manifest.json` + `atlas/*.webp`)**:
  - `manifestLoaded: true`, `atlasLoaded: 6`, `Room3D.setPose("codex", "typing_b")`·`setPose("claude", "trouble")` 적용 확인.

### 4-3. 상태머신 · 8대 WebGL 규격 · 2.5D 폴백 실측
- **기본 부팅(`chef` 모드)**: `chefOn: true`, `stageReady: false`, `#holoCanvas` 미생성(숨은 상태 초기화 0).
- **셰프 1440 3열 회귀 확인**: `.ck-shell` `gridTemplateColumns: "302.391px 729.609px 360px"` (렌더 폭 `302 / 730 / 360`, 가로 넘침 `0px`).
- **모드 왕복(`suspend`/`resume`)**: 셰프 전환 시 `stageReady: false`, `#holoCanvas` 제거, `Room3D.ready: false` → 일반 사무실 복귀 시 `ready: true`, `geometries: 13` 동일(누수 0).
- **`kenshi-dojo` 테마**: `HOLO.state.ready: false`, `#holoCanvas` 미생성, `Room3D.ready: false`.
- **컨텍스트 loss → 2.5D 폴백**:
  - 2.5D 표시 지연: **26.3 ms** (≤ 300ms 충족), `phase: "cooldown"`, `backoff[0].delayMs: 5000`, `overlayHiddenDuringPending: true`.
  - 2-rAF `teardown3D()` 완료 후: `Room3D.diagnostics().ready: false`, `.r3d-overlay` 제거, `#holoCanvas` 제거, `geometries: 0`, `textures: 0`.
- **WebGL 전면 차단(`getContext` → `null`)**: 2.5D 폴백 지연 **58.9 ms** (≤ 300ms 충족), 2회 옵션 시도(`antialias: true` → `false`) 후 `cooldown` 진입(`backoffStep0: 5000`).

### 4-4. P3-S13 인앱 상단 Safe-Area 실측 (bbox 수치)

| 뷰포트 / 조건 | `data-inapp` | `.top` `padding-top` | 타이틀/컨트롤 상단 `top` | `#holo` `top` | 가로 넘침 (`overflowX`) | 판정 |
|---|---|---|---|---|---|---|
| 1440×900 일반 (`?inapp=0`) | `null` | `16px` | `22px` | — | `0px` | 회귀 0 |
| 390×844 일반 (`?inapp=0`) | `null` | `12px` | `14px` (bottom `31px`) | `232px` | `0px` | 과한 여백 0 |
| 390×844 인앱 (`?inapp=1`) | `"1"` | **`70px`** (`12 + 58`) | **`72px`** (bottom `89px`) | `290px` | `0px` | 앱 바(52~59px) 아래 통과 |
| 390×844 셰프 인앱 (`?inapp=1`) | `"1"` | **`58px`** (`0 + 58`), 높이 `102px` | `.modesw` **`61px`** | — | `0px` | 앱 바(52~59px) 아래 통과 |
| 390×844 인앱 2.5D 폴백 | `"1"` | `70px` | `72px` | `#room25dHost` `334px` | `0px` | 가림 0 |

---

## 5. 캡처 스크린숏 (`_work/reports/2026-12-18/p3/s10/`)

- `desktop-1440-3d.png` — 1440×900 직교 3D 방 + 6인 아바타 + 말풍선(`OfficeBubble.clean` 통과) + 칩
- `mobile-390-3d-normal.png` — 390×844 일반 모바일 브라우저(추가 상단 여백 0)
- `mobile-390-3d-inapp.png` — 390×844 인앱 웹뷰(`--app-top: 58px`, 타이틀 `y=72px`)
- `mobile-390-chef-inapp.png` — 390×844 총괄셰프 인앱 상단바(`modesw y=61px`)
- `fallback-25d.png` — WebGL 컨텍스트 loss 직후 2.5D 안전망 전환 화면

---

## 6. 미확인 · 한계 (정직 보고)

1. **실기 아이폰 WKWebView 30초 평균 FPS 및 Pickle 실앱 UA**: 본 환경은 Windows 헤드리스 Chromium(SwiftShader 소프트웨어 WebGL)이므로 아이폰 GPU의 30초 평균 55fps↑ 달성 여부와 실제 Pickle 앱 WKWebView의 정확한 `navigator.userAgent` / `env(safe-area-inset-top)` 조합은 **미확인**이다(실기 테스트에서 확인 필요; `?inapp=1|0` 수동 쿼리 및 iOS WKWebView/messageHandlers 다중 감지로 방어).
2. **병렬 작업(`t11`/`t12`) 실파일 결합 검증**: 본 작업 시점에 `t11`의 실제 `assets/room3d/manifest.json`·`atlas/<key>.webp`와 `t12`의 실제 `office-bubble.js`는 아직 병합 전이다. Playwright route mock과 mock `window.OfficeBubble.clean`으로 계약을 검증했으며, 병합 후 통합 스모크 테스트가 필요하다.
3. **390×844 리사이즈 시 메시 LOD**: 1440에서 빌드된 씬을 390으로 리사이즈하면 DPR(`1.25`)과 그림자 맵(`1024`)은 즉시 폰 예산으로 내려가고 삼각형도 `9,170`(≤ 15,000 폰 예산 이내)이지만, 폰 전용 저폴리 지오메트리(`6,282` tris)는 390 신규 로드/재빌드 시 적용된다.
