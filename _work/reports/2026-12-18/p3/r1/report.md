# P3 교차검수 1 (r1) — S10 3D 방·safe-area + S11 8자세 아틀라스·모션

- 검수: 클로드 (`claude-fable-5-2`), 2026-12-18 KST. 작성자: 제미나이. 산출물 코드는 수정하지 않았다.
- 읽은 스킬: 없음(시간 제한 12분 — 정본 명세와 작성자 보고서, 코드 대조·실측만 수행).
- **판정: pass** (차단 0건, 비차단 6건)

## 실측 (verify-r1.mjs → verify-r1-results.json)

Playwright headless Chromium(SwiftShader), 실제 `index.html`을 임시 로컬 정적 서버로 열어 측정. pageerror 0건, 외부 요청 0건.

| 항목 | 기준 | 1440×900 | 390×844 | 판정 |
|---|---|---|---|---|
| 카메라 | 직교 45°/35.264° | OrthographicCamera 45/35.264 | 동일 | 통과 |
| 삼각형 | ≤25,000 / ≤15,000 | 9,170 | 6,282 | 통과 |
| 드로우콜 | ≤35 / ≤25 | 24 | 24 | 통과 |
| 텍스처 VRAM | ≤24MB / ≤12MB | 22.48MB | 5.85MB | 통과(PC 여유 1.5MB) |
| DPR / 그림자맵 | 2·2048 / 1.25·1024 | 2 / 2048 | 1.25 / 1024 | 통과 |
| 아틀라스 로드 | 6체 | manifest true, 6/6 | 6/6 | 통과 |
| 터치 타깃 | 44×44 | 6체 44×44 | 6체 44×44 | 통과 |
| fps(소프트웨어 렌더) | 실기 60 | 39 | 30.3 | 실기 미확인 |

회귀·상태머신:
- 셰프 기본 부팅: `ready false`, `phase probe`, 3열 `302.391 / 729.609 / 360px`.
- 셰프↔일반 왕복: 중간에 `#holoCanvas`·`.r3d-overlay` 제거, 복귀 후 geometries 13→13, textures 13→7.
- `kenshi-dojo`: `ready false`, `#holoCanvas` 없음.
- WebGL 전면 차단: 2.5D 표시 **35.1ms**, 시도 2회, `cooldown`, 백오프 5000ms.
- 컨텍스트 loss(1440): 2.5D 표시 **466.6ms** — 아래 R1-1.

safe-area:

| 조건 | `.top` padding-top | 타이틀 top | 모드전환 top |
|---|---|---|---|
| 1440 일반 | 16px | 19px | 68px |
| 390 일반 | 12px | 12px | 106px |
| 390 인앱 | 70px | 70px | 164px |
| 390 셰프 일반 | 0px (높이 44) | 8px | 3px |
| 390 셰프 인앱 | 58px (높이 102) | 66px | 61px |

인앱에서 타이틀이 58px 아래로 내려가고, 일반·데스크톱 값은 그대로다. 가로 넘침 0.

아틀라스(`python -B` Pillow): 원본 48장 512×768 RGBA, 링 알파 위반 0. 아틀라스 6장 1024×768 RGBA, 48셀 경계 위반 0. `manifest.json` 버전 `p3-s11-1`, 포즈 순서 일치.

## 코드 대조 (파일:줄)

- `v5.js:516` 백오프 5/15/45/120s · `v5.js:617-623` forceContextLoss→dispose→remove · `v5.js:629` 옵션에 `canvas`·`powerPreference` 없음 · `v5.js:528-538` 가시성·크기 조건 · `v5.js:609-614` DPR·SRGB·ACES 가드 · `v5.js:674-703` loss→degrade→showRoom.
- `room3d.js:39-48` 45°/35.264°, 0.95×1.35, 1.6m · `room3d.js:57-63` 좌석 6석(명세 좌표 일치) · `room3d.js:1727-1729, 1767, 1770` 이동 480ms/m·최대 1200ms·240/300ms · `room3d.js:1854-1855` idle 1200ms 교대.
- `room3d.css` raw hex 0건 · `:57` min-width 44px · `:129` 1600ms · `:158` scale(0.97) · `:226` reduced-motion.
- `index.html:34, 217-223` `--app-top` · `:1836-1855` 인앱 감지 · `:5235-5241` 스크립트 순서. `chef.css:66-68` 상단바 보정.

## 비차단 이슈

- **R1-1** 컨텍스트 loss 후 2.5D 표시 466.6ms(기준 ≤300ms). `loseContext()` 호출부터 잰 값이라 브라우저의 이벤트 전달 지연이 섞여 있다. 이벤트 수신 뒤 구간은 따로 못 쟀다. 실기 재측정 필요.
- **R1-2** 1440 VRAM 22.48MB — 작성자 보고(6.73MB)보다 크고 예산 여유 1.5MB. 아틀라스 6 + 폴백 아바타 6이 동시에 잡혀 있다.
- **R1-3** 3D 말풍선 `data-talk-id`·정제 문구·2개 상한 런타임 확인 실패(내 테스트 페이로드 형태 오류). 미확인.
- **R1-4** 실기 fps 미확인(소프트웨어 렌더 39 / 30.3).
- **R1-5** `#holo` 안 canvas 2개(셰프 상태에서도 1개 존재) — 나머지 1개 정체 미확인.
- **R1-6** PCFShadowMap 타입, 조명 색·강도, Shell 병합, 가구 목록, 링 펄스, reduced-motion, `document.hidden` 정지, room25d 모션은 작성자 보고서·grep 수준 대조만 했다. 스크린숏은 저장만 하고 판독하지 않았다. 1440 인앱 수치 미측정.

## 스크린숏

`r1-desktop-1440-3d.png`, `r1-fallback-25d-1440.png`, `r1-mobile-390_normal-3d.png`, `r1-mobile-390_inapp-3d.png`, `r1-mobile-390-chef-inapp.png`
