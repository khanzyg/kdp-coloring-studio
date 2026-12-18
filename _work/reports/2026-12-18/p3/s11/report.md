# P3-S11 완료 보고서 — 6체 8자세 아바타 아틀라스 + 2.5D §3-3 모션

- **작업 ID**: `t11` (`P3-S11`)
- **담당**: 제미나이 (Gemini 4 Neon)
- **기준 정본**: `docs/03-plans/2026-12-17-uiux-master-spec.md` (§1, §3-2, §3-3, §4, §5-2)
- **작성일**: 2026-12-18 KST

---

## 1. 산출물 요약

| 구분 | 경로 | 규격 / 비고 |
| --- | --- | --- |
| 원본 RGBA PNG (48장) | `ai-office-mini/assets/room3d/orig/<key>-<pose>.png` | 512×768 RGBA, 투명 배경, 6체 × 8포즈, 총 4,989,352 bytes |
| 배포 WebP 아틀라스 (6장) | `ai-office-mini/assets/room3d/atlas/<key>.webp` | 1024×768 RGBA (4열×2행, 프레임 256×384, `exact=True`), 총 561,094 bytes |
| 아틀라스 매니페스트 | `ai-office-mini/assets/room3d/manifest.json` | 계약 버전 `p3-s11-1` (`poses`, `frame`, `atlas`, `frames`, `characters`) |
| 오프라인 굽기 도구 | `ai-office-mini/tools/room3d/{bake_avatars8.html,bake_avatars8.mjs,encode_webp.py}` | 로컬 `ai-office-mini/vendor/three.min.js` + headless Chrome + `python -B` Pillow |
| 2.5D 렌더러 + §3-3 모션 | `ai-office-mini/room25d.js`, `ai-office-mini/room25d.css` | 8포즈 아틀라스 전환, Δt rAF 모션, `talkId`→`data-talk-id`, P2 폴백 보존 |
| 검증 스크립트·증거 | `_work/reports/2026-12-18/p3/s11/{test-s11.html,verify.mjs,verify-results.json,shot-390x844.png,shot-1440x900.png}` | 390×844 / 1440×900 실측, 알파 경계 검사, 회귀 0 검증 |

- P2 기존 `ai-office-mini/assets/room25d/*.webp` 10장(정적 4 + 단일포즈 아바타 6)은 삭제·수정 없이 그대로 보존했다.

---

## 2. 8자세 아틀라스 규격 & 시각 구분표

- **프레임 격자**: 4열 × 2행 (`1024×768`, 셀 `256×384`), `manifest.json` 계약 키 `version:"p3-s11-1"` 고정.
- **카메라·피벗**: `OrthographicCamera` (`worldH=1.92`, `worldW=1.28`, `camY=0.88`, `pos=(1.85, 1.38, 4.5)`), 6체 모두 신발 밑창 y=0 고정 → 48장 전체 `footBottomY = 743px` (피벗 편차 `0px`).

| 행/열 | 포즈 키 | 아틀라스 좌표 (`x, y, w, h`) | 시각적 연출 (`bake_avatars8.html`) | 2.5D 상태 트리거 (`room25d.js:309-344`) |
| --- | --- | --- | --- | --- |
| R0 C0 | `idle_a` | `0, 0, 256, 384` | 기본 직립 자세 + 캐릭터 고유 소품(태블릿·머그·카메라·헤드폰·슬레이트 등) | `cls==="idle"` 기본 / `off` / 선택·인터랙션·reduced-motion 고정 |
| R0 C1 | `idle_b` | `256, 0, 256, 384` | 숨쉬기 들숨: 상체 미세 상승(`+0.018m`, `scaleY 1.028`), 어깨·귀 살짝 들림 | `cls==="idle"` 2400ms 호흡 루프 1200ms 교대 |
| R0 C2 | `typing_a` | `512, 0, 256, 384` | 키보드 앞으로 숙임, 왼손 타건 하강·오른손 준비, 좌측 키캡 바운스 | `cls==="run"` 실제 작업 중 160ms×2프레임 짝수 비트 |
| R0 C3 | `typing_b` | `768, 0, 256, 384` | 오른손 타건 하강·왼손 준비, 고개 리듬 전환, 우측 키캡 바운스 | `cls==="run"` 실제 작업 중 160ms×2프레임 홀수 비트 |
| R1 C0 | `think` | `0, 384, 256, 384` | 오른손 턱 괴기, 시선·고개 상향, 3D 사고 구슬 3개 | `cls==="run"` 진입 직후 450ms(말풍선 없을 때) 또는 `thinking`/`awaitingTalk` |
| R1 C1 | `talk` | `256, 384, 256, 384` | 입 벌림(구강·혀 표현) + 오른팔 제스처 + 정면 지향 고개 | 활성 말풍선 표시 중 (`idle` 지속 / `run` 새 말풍선 도착 시 1600ms) |
| R1 C2 | `done` | `512, 384, 256, 384` | 양팔 V자 환호 + 웃는 입/눈 + 양측 골드 스파클 | `cls==="done"` 전환 직후 2000ms 유지 후 `idle_a↔idle_b` 복귀 |
| R1 C3 | `trouble` | `768, 384, 256, 384` | 어깨 처짐·고개 숙임·걱정 눈썹 + 관자놀이 시안 3D 땀방울 | `cls==="block"` (실패·막힘·타임아웃 등) |

---

## 3. 알파 경계 무결성 & 아틀라스/원본 크기 실측

- **검사 방법**: `ai-office-mini/tools/room3d/encode_webp.py` + `_work/reports/2026-12-18/p3/s11/verify.mjs` (`python -B` Pillow).
- **원본 48장 (512×768 RGBA PNG) 최외곽 1px 링 알파 검사**:
  - 전체 검사 픽셀: `48 × (512×2 + 766×2) = 122,688 px`
  - `alpha == 0` 픽셀: **`122,688 / 122,688` (`100.000%`, `ringZeroRatio = 1.0`)**
  - 알파 경계 위반 수: **`0` (6체 모두 알파 경계 깨짐 0)**
- **배포 WebP 아틀라스 6장 (1024×768 RGBA) 디코드 후 48셀(256×384) 최외곽 1px 링 검사**:
  - 디코드 셀 경계 위반 수: **`0`**

| 캐릭터 | 신원색 | 원본 8장 합계 (512×768 PNG) | 아틀라스 크기 (`1024×768` WebP) | 원본 경계 위반 | 아틀라스 셀 경계 위반 | `footBottomY` (min~max) | 최소 포즈 쌍 픽셀차 |
| --- | --- | ---: | ---: | ---: | ---: | :---: | ---: |
| `codex` | `#2dd4a7` | 759,143 B | 94,644 B | 0 | 0 | 743~743 px | 5.150 (`typing_a`/`b`) |
| `claude` | `#fb923c` | 1,017,906 B | 101,332 B | 0 | 0 | 743~743 px | 5.100 (`typing_a`/`b`) |
| `gemini` | `#7c9dff` | 869,756 B | 97,284 B | 0 | 0 | 743~743 px | 5.614 (`typing_a`/`b`) |
| `grok` | `#c084fc` | 652,411 B | 75,978 B | 0 | 0 | 743~743 px | 4.791 (`typing_a`/`b`) |
| `mungchi` | `#38bdf8` | 849,086 B | 95,928 B | 0 | 0 | 743~743 px | 5.029 (`typing_a`/`b`) |
| `muse` | `#ff7ac8` | 841,050 B | 95,928 B | 0 | 0 | 743~743 px | 6.330 (`typing_a`/`b`) |
| **합계** | — | **4,989,352 B** | **561,094 B** | **0** | **0** | **편차 0 px** | — |

---

## 4. §3-3 모션 구현 근거 (`room25d.js` · `room25d.css`)

| 항목 (정본 §3-3) | 정본 스펙 | 구현 파일:줄 | 실측 확인 |
| --- | --- | --- | --- |
| idle 호흡 | `2400ms` 루프, `scaleY 1→1.015`, ease-in-out, 선택/인터랙션 시 정지 | `room25d.js:47-48,339-344`, `room25d.css:185,218-221,427-430` | `mungchi` `idle_a↔idle_b` 교대 확인 |
| 타이핑 | `160ms×2프레임`, `cls==="run"` 일 때만 | `room25d.js:49,327-329`, `room25d.css:195-198,432-435` | `codex`·`gemini` `typing_a↔typing_b` + `backgroundPosition` 전환 확인 |
| 생각 (`think`) | `run` 진입 직후(450ms, 말풍선 없음) 또는 대기 플래그 | `room25d.js:55,319-321,813-818` | `idle→run` 직후 `data-pose="think"` → 550ms 후 `typing_a/b` 확인 |
| 말하기 (`talk`) | 말풍선 표시 중 / 새 말풍선 도착 1600ms | `room25d.js:56,323-325,333-335` | `muse` 활성 말풍선 시 `data-pose="talk"` 확인 |
| 완료 (`done`) | `cls==="done"` 직후 2000ms `done` 후 `idle` | `room25d.js:57,314-316,824-828` | `claude` 초기 `done` → 2초 경과 후 `idle_a/b` 복귀 확인 |
| 곤란 (`trouble`) | `cls==="block"` | `room25d.js:310`, `room25d.css:208-210,448-454` | `grok` `data-pose="trouble"` 확인 |
| 이동·착석·복귀 | `480ms/m` ease-in-out 최대 `1200ms`, 착석 `240ms`/복귀 `300ms` (연출용 오프셋만) | `room25d.js:50-53,237-290,370-390`, `room25d.css:69-71,105-107` | `codex`/`gemini` `--r25d-move-x: 9.88px`, `--r25d-move-y: -4.94px`, 터치 버튼 오차 `≤0.017px` |
| 말풍선 진입/퇴장 | 진입 `160ms` / 퇴장 `120ms`, `scale(0.97→1)`, `cubic-bezier(.23,1,.32,1)` | `room25d.js:54,613-623,742-748`, `room25d.css:344-372` | computed `transitionDuration: 0.16s, 0.16s` / `.r25d-bubble-exit` `var(--dur-120)` |
| 상태 링 펄스 | `1600ms`, `opacity 0.45↔0.90` | `room25d.css:148,154,290,456-459` | computed `animationDuration: 1.6s` |
| `prefers-reduced-motion` | 이동·애니메이션 0, opacity `120ms`만 | `room25d.js:158-165,1055-1072`, `room25d.css:469-490` | Chrome `emulateMedia(reduce)`: `animationName="none"`, `moveX/Y="0px"`, `bubbleTransform="none"`, `transitionDuration="0.12s"` |
| `document.hidden` 정지 | rAF 루프 정지 + `.r25d-paused` 유지 | `room25d.js:1043-1053`, `room25d.css:462-466` | 코드·CSS 반영 완료 |
| P3-S12 `talkId` 훅 | `view.agents[i].talkId` 있으면 `data-talk-id` 부착, 없으면 생략 | `room25d.js:583-588,687-701` | `codex` `data-talk-id="exec:job_s11_demo"` 부착, `muse` 속성 생략(`hasAttribute===false`) 확인 |

---

## 5. 공개 계약 & 검증 결과

### `window.Room25D` 공개 계약 (`ai-office-mini/room25d.js:1079-1219`)
- `version`: `"p3-s11-1"`
- 메서드 유지: `mount(hostEl, opts)`, `render(view)`, `setSelected(key)`, `project(x, y, z)`, `hitTest(clientX, clientY)`, `resize()`, `destroy()`, `ready()`
- 투영식 유지: `u = cx + 32*(x - z)`, `v = cy + 16*(x + z) - 39.2*y` (`room25d.js:196-203`)
- 정렬 유지: `zIndex = Math.round((x + z) * 100)` (`room25d.js:205-207`)

### 자동 검증 결과 (`node _work/reports/2026-12-18/p3/s11/verify.mjs` — Exit 0)
- `node --check ai-office-mini/room25d.js`: **PASS**
- 정적 감사: `canvas` 참조 `0`, `backdrop-filter` `0`, `blur(` `0`, `room25d.css` raw hex `0`, P2 `assets/room25d/*.webp` 10장 보존, `__pycache__`/`*.pyc` `0`
- `390×844` (모바일): console/page/network 에러 `0`, 7층 DOM `[1..7]`, 아틀라스 6/6 로드, `<canvas>` `0`, 말풍선 `2개`(뷰포트 클램프), 6체 터치 `44×44px` 최대 오차 **`0.017px`** (기준 `≤8px`), 전 포즈(`idle_a/b`, `typing_a/b`, `think`, `talk`, `done`, `trouble`) DOM 전환 PASS, `reduced-motion` PASS, `destroy→hiddenHost(ready=false)→remount(ready=true)` PASS
- `1440×900` (데스크톱): console/page/network 에러 `0`, 7층 DOM `[1..7]`, 아틀라스 6/6 로드, `<canvas>` `0`, 말풍선 `2개`, 6체 터치 `44×44px` 최대 오차 **`0.017px`**, 전 포즈 DOM 전환 PASS, `reduced-motion` PASS, 라이프사이클 PASS
- 스크린숏: `_work/reports/2026-12-18/p3/s11/shot-390x844.png`, `_work/reports/2026-12-18/p3/s11/shot-1440x900.png`

---

## 6. 미확인 항목 (정직 기록)

- **실물 아이폰 Safari / WKWebView 실기기 구동 및 터치 체감**: 본 환경(Windows headless Chrome)에서는 실물 iOS 기기 테스트 불가로 **미확인** (Playwright 390×844 DPR=2 에뮬레이션으로 대체 검증).
- **`room3d.js` 런타임에서 새 `assets/room3d/manifest.json` + 6체 아틀라스 WebGL UV 연동 실측**: `room3d.js:1319-1404` 코드 대조로 `poses`·`4×2`·`assets/room3d/atlas/<key>.webp` 경로 및 UV 오프셋 호환은 확인했으나, `room3d.js` 본체 수정 및 라이브 앱 통합 테스트는 `t10`/`t12` 범위이므로 **미확인**.
- **`document.hidden === true` 실제 탭 백그라운드 전환 시 브라우저 rAF 스로틀링**: `visibilitychange` 리스너 및 `.r25d-paused` 토글은 코드 검증 완료했으나, headless Chrome 페이지 비활성화 이벤트 트리거는 **미확인**.
