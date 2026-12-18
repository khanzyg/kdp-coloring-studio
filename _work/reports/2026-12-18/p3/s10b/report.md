# P3-S10b 보완 보고서 — `room3d.js` manifest 부재 시 8자세 아틀라스 폴백

- 작성일: 2026-12-18 (KST)
- 담당: 제미나이 (`gemini-4-neon`)
- 수정 범위(`write_scope`):
  - `ai-office-mini/room3d.js`
  - `ai-office-mini/index.html`
  - `_work/reports/2026-12-18/p3/s10b/report.md`

---

## 1. 원인

- 실제 미니앱 배포 환경에서 업로더가 `.json` 파일을 거부해 `assets/room3d/manifest.json` 이 404가 된다(`assets/room3d/atlas/<key>.webp` 6장은 정상 존재).
- 기존 `ai-office-mini/room3d.js:1352-1404` 는 `fetch("assets/room3d/manifest.json")` 가 성공(`r.ok` + non-null JSON)한 경우에만 아틀라스 텍스처를 로드하고, 404·실패·`null` 이면 조기 반환하거나 `.catch()` 에서 무동작 처리했다.
- 그 결과 `room25d.js:459-491` 과 달리 3D 방(`Room3D`)은 배포 환경에서 단일 포즈 폴백(`assets/room25d/av-<key>.webp`)에만 머무르며 8자세 아틀라스 UV 전환이 동작하지 않았다.

---

## 2. 수정 요약 (파일:줄)

### 1) `ai-office-mini/room3d.js`
- `applyAtlasManifest(mf, gen, fromManifest)` 추출 (`ai-office-mini/room3d.js:1334-1391`):
  - `mf` 가 없거나 객체가 아니면 `{ poses: DEFAULT_POSES, cols: 4, rows: 2 }` 기본값 사용.
  - `manifestInfo` 는 실제 `manifest.json` 로드 시에만 기록(`fromManifest ? cfg : null`)하여 `diagnostics().manifestLoaded` 정확성 유지.
  - `cols`/`rows` 파싱에 `cfg.frame.cols`/`cfg.frame.rows` 및 양수 가드 추가(`1338-1341`), 에이전트 경로 파싱에 P3-S11 `manifest.json` 의 `cfg.characters[rec.key]` 도 지원(`1354-1360`), 기존 `cfg.atlases`/`cfg.agents`(배열·객체) 지원은 그대로 보존.
  - 기본 경로 `assets/room3d/atlas/<key>.webp` 로드 성공 시 `rec.isAtlas = true`, `rec.atlasLoaded = true`, `applyPoseUV(rec, rec.pose)` 적용 후 기존 단일 포즈 텍스처 정리(`1377-1389`).
- `loadAvatarsAndAtlas(gen)` 보완 (`ai-office-mini/room3d.js:1393-1428`):
  - 시작 시 `manifestInfo = null` 초기화.
  - 1단계 단일 포즈 폴백(`assets/room25d/av-<key>.webp`) 선로드 흐름 유지(깜빡임 없음, 아틀라스 선완료 시 폴백 텍스처 안전 폐기).
  - 2단계 `fetch` 미지원 시 즉시 기본값으로 `applyAtlasManifest(defaultManifest, gen, false)` 호출(`1414-1417`).
  - `fetch("assets/room3d/manifest.json")` 가 404/비정상 응답/JSON 파싱 오류/네트워크 오류로 `null` 을 반환하면 동일하게 `applyAtlasManifest(defaultManifest, gen, false)` 호출(`1418-1427`).
  - 정상 `manifest.json` 응답 시 `applyAtlasManifest(mf, gen, true)` 로 기존 동작 유지.

### 2) `ai-office-mini/index.html`
- `ai-office-mini/index.html:5239`: `<script src="room3d.js?v=1"></script>` → `<script src="room3d.js?v=2"></script>` (다른 태그 미변경).

---

## 3. 검증 결과

### 3-1. 구문 검사 (`node --check`)
- `node --check ai-office-mini/room3d.js` — 통과 (exit 0)
- `node --check ai-office-mini/room25d.js` — 통과 (exit 0)

### 3-2. Headless Chromium 실측 (Playwright + 로컬 HTTP 서버, 2026-12-18)
- `index.html` 로드 확인: `<script src="room3d.js?v=2">` 적용, `pageErrors: []`.
- **케이스 A (`manifest.json` 404, 배포 환경 재현)**:
  - 요청: `/assets/room3d/manifest.json` → `404`, `/assets/room25d/av-<key>.webp` 6장 → `200`, `/assets/room3d/atlas/<key>.webp` 6장(`codex`, `claude`, `gemini`, `grok`, `muse`, `mungchi`) → `200`.
  - `Room3D.diagnostics()`: `ready: true`, `manifestLoaded: false`, `atlasLoaded: 6`, `fallbackAvatars: 6`.
  - 라이브 Three.js 텍스처 UV 실측(`codex`, `src: /assets/room3d/atlas/codex.webp`):
    - `idle_a`: `repeat [0.25, 0.5]`, `offset [0, 0.5]`
    - `typing_a`: `repeat [0.25, 0.5]`, `offset [0.5, 0.5]`
    - `talk`: `repeat [0.25, 0.5]`, `offset [0.25, 0]`
    - `trouble`: `repeat [0.25, 0.5]`, `offset [0.75, 0]`
  - 뷰 상태 기반 포즈 전환(`Room3D.update`): `codex(run) -> typing_a`, `claude(block) -> trouble`, `gemini(done) -> done`, `grok(bubble) -> talk`.
- **케이스 B (`manifest.json` 200, 기존 동작 보존)**:
  - `Room3D.diagnostics()`: `ready: true`, `manifestLoaded: true`, `atlasLoaded: 6`.
  - 커스텀 `manifest.json`(역순 `poses` 배열 + `frame` + `characters`) 테스트에서 `trouble -> offset [0, 0.5]`, `idle_a -> offset [0.75, 0]` 으로 manifest 설정이 그대로 반영됨 확인.
- **케이스 A2 (`manifest.json` 404 + `atlas/codex.webp` 404, 부분 실패 폴백)**:
  - `pageErrors: []`, `atlasLoaded: 5`, `fallbackAvatars: 6` — 실패한 에이전트는 단일 포즈 폴백 유지, 나머지 5명은 8자세 아틀라스 정상 적용.
- **케이스 C (`Room25D` 2.5D 회귀 점검, `--disable-webgl --disable-webgl2` + `manifest.json` 404, 390×844)**:
  - `pageErrors: []`, 아틀라스 6장 `200`, `.r25d-sprite[data-atlas="ready"]` 6개 확인.
  - `Room25D.render()` 후 `data-pose` 정상 전환(`codex: think`, `claude: trouble`, `gemini: done`, `grok: talk`, `muse: idle_a`, `mungchi: idle_b`).

### 3-3. 미확인 항목
- 실제 외부 미니앱 배포 호스팅(Pickle/실기 웹뷰) 업로드 후 캐시 갱신 및 실기기 프레임 확인: **미확인** (본 작업 범위는 로컬 워크트리 수정·로컬 Chromium 검증까지).
