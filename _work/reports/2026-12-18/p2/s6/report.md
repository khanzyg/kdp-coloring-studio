# P2-S6 보고서 — 2.5D 입체방 파이프라인 (Warm Midnight Atelier)

- **담당**: 제미나이 (`gemini-4-neon`) · P2-S6
- **기준 정본**: `docs/03-plans/2026-12-17-uiux-master-spec.md` (§1, §3-1, §3-2, §3-3, §4, §5-2)
- **검증 일시**: 2026-12-18 KST
- **검증 환경**: Node.js (`node --check`) + Headless Chrome (Playwright, `390×844` / `1440×900`, DPR 2) + Python Pillow WebP 인코더(오프라인 로컬 실행, 외부 CDN/네트워크 요청 0건)

---

## 1. 산출물 요약 (파일:줄 근거)

| 산출물 | 경로 | 핵심 역할 및 근거 |
|---|---|---|
| 2.5D 렌더러 모듈 | `ai-office-mini/room25d.js` | `window.Room25D` 공개 API (`L535-L660`), 2:1 아이소 투영식 (`L28-L35`, `L127-L134`), `zIndex = Math.round((x+z)*100)` (`L136-L138`), DOM 7층 구축 (`L381-L526`), 44×44 투명 터치 버튼 및 `hitTest` (`L202-L206`, `L590-L607`), 동시 2개 말풍선 + 뷰포트 클램프 (`L244-L343`), 숨김(`display:none`/rect 0) 가드 (`L114-L125`, `L140-L155`, `L645-L654`). Canvas 2D 선·원 폴백 코드 **0건**. |
| 2.5D 스타일시트 | `ai-office-mini/room25d.css` | `tokens.css` 시맨틱 변수만 사용(raw hex **0건**), `backdrop-filter` **0건**, 실시간 `blur()` **0건**, 파티클 **0건**. 7층 z-index 배치 (`L54-L65`, `L275-L310`), 6인 신원색 링·상태 점·호흡/작업/펄스 모션 (`L112-L260`, `L380-L393`), `document.hidden` 일시정지 (`L395-L400`) 및 `prefers-reduced-motion` (`L402-L416`). |
| 자산 매니페스트 | `ai-office-mini/assets/room25d/manifest.json` | 방 규격(`8×6×2.8m`), 투영 상수(`cx=224, cy=221.76, kU=32, kV=16, kY=39.2`), 정적 4레이어·아바타 6종 해상도/바이트/좌석/신원색/투영 오차(`max 0.0229pt`) 기록. |
| 오프라인 굽기 스크립트 | `ai-office-mini/tools/room25d/bake.mjs`<br>`ai-office-mini/tools/room25d/bake_room.html`<br>`ai-office-mini/tools/room25d/bake_avatars.html`<br>`ai-office-mini/tools/room25d/encode_webp.py` | 로컬 `ai-office-mini/vendor/three.min.js` + 절차적 Canvas PBR 텍스처(헤링본 우드·슬레이트 벽·3.2m 창밖 도시 야경·러그·화이트보드·시계·모니터 4종)로 오프라인 3D 씬을 동일 직교 카메라에서 4개 정적 레이어(`1344×1002`) 및 6인 3D 카피바라 아바타(`512×768 → 256×384`)로 렌더링 → Pillow WebP(알파 보존) 인코딩. |
| 단독 검증 하네스 | `_work/reports/2026-12-18/p2/s6/test-room25d.html`<br>`_work/reports/2026-12-18/p2/s6/verify.mjs`<br>`_work/reports/2026-12-18/p2/s6/verify-results.json` | 390×844 / 1440×900 뷰포트 자동 렌더링, 7층 DOM·zIndex·말풍선 클램프·6인 실제 마우스 클릭 터치 오차·`destroy()`/숨김 호스트 `ready()===false`/재마운트 수명주기 검증. |

---

## 2. 생성 방법 및 설계 포인트

1. **카메라·투영식 정렬 (`bake_room.html:L17-L40`, `room25d.js:L28-L35`)**:
   - PC 기준 `448×334pt @3x = 1344×1002px`, 원점 `cx = 224pt (672px)`, `cy = 221.76pt (665px)`.
   - 방 범위 `x∈[-4,4]`, `z∈[-3,3]`, `y∈[0,2.8]`에서 정본 투영식 `u = cx + 32·(x − z)`, `v = cy + 16·(x + z) − 39.2·y`와 `Three.OrthographicCamera`(방위 45°, 2:1 아이소 배율 `SCALE_PT = 32√2`)를 정렬해 12개 기준점(원점·4모서리·천장·6좌석) 투영 오차 최대 **0.0229pt**로 일치시켰다.
2. **DOM 7층 구조 (`room25d.js:L381-L450`, `room25d.css:L54-L97`)**:
   - ① `layer-backdrop.webp` (`z-index: -1000`): 창밖 도시 야경 + 헤링본 우드 바닥 슬랩
   - ② `layer-shell.webp` (`z-index: -900`): 짙은 슬레이트 벽·3.2m 통창 창틀·러그·화이트보드·벽시계
   - ③ `layer-far.webp` (`z-index: -500`): 책상 4·모니터 4·의자 4·뭉치 크레덴자·커피바·중앙 협업 테이블·라운지 체어·원경 화분
   - ④ `.r25d-layer-shadows` (`z-index: -450`): DOM CSS 접지 그림자 데칼(6인 발 pivot 정렬)
   - ⑤ `.r25d-layer-avatars` (`z-index: auto` → 스테이지 스태킹 컨텍스트 공유): 6인 아바타(`av-*.webp`, 1.6m 키 매핑, 발 중앙 pivot y=0)가 `zIndex = round((x+z)*100)` (`-360` ~ `+360`)으로 정렬
   - ⑥ `layer-near.webp` (`z-index: 420`): 브러시드 코퍼 펜던트 2개·전경 몬스테라·전경 사이드스탠드(6인 아바타·이름칩과 비겹침 배치)
   - ⑦ `.r25d-layer-hud` (`z-index: 1200`): 6인 이름·상태 칩(`.r25d-hud-chips`, `z:1`, 선택 시 `z:5`) + 말풍선(`.r25d-hud-bubbles`, `z:10`, 머리 위 72px·폭 180/240px·뷰포트 `clamp(8px, x, W-w-8px)`·동시 최대 2개)
3. **시각 QA 보정 이력**:
   - 1차 렌더 스크린숏 육안 검수에서 ① 좌측 코퍼 펜던트가 코덱스 얼굴과 겹친 문제, ② 전경 몬스테라 잎이 그록 칩을 가린 문제, ③ 이름 칩이 Layer 5 내부에 있어 앞열 아바타(말랑이·클로드)와 Layer 6에 가려진 문제를 발견했다.
   - 펜던트 1을 `(-0.95, 2.28, 1.05)`, 전경 몬스테라를 `(3.72, 1.02)`로 재배치하고 이름·상태 칩을 정본 §3-1/§4의 Layer 7 HUD(`.r25d-hud-chips`)로 승격한 뒤 재굽기·재검증하여 390×844·1440×900 양쪽에서 6인 전원 아바타·이름칩·말풍선 가독성을 확보했다.

---

## 3. 자산 대조표 (`ai-office-mini/assets/room25d/`)

### 3-1. 정적 방 레이어 WebP (4장 / 상한 4장 이하)

| 파일 | DOM 층 | z-index | 역할 | 해상도 (px) | 알파 | 디스크 (bytes) | 디코드 메모리 (bytes) |
|---|---:|---:|---|---:|:---:|---:|---:|
| `layer-backdrop.webp` | 1 | -1000 | ① 창밖 야경 + 헤링본 우드 바닥 타일 | 1344×1002 | RGBA | 77,474 | 5,386,752 |
| `layer-shell.webp` | 2 | -900 | ② 짙은 슬레이트 벽·3.2m 창틀·러그·화이트보드·벽시계 | 1344×1002 | RGBA | 33,954 | 5,386,752 |
| `layer-far.webp` | 3 | -500 | ③ 뒤 가구(책상4·모니터4·의자4·수납장·커피바·중앙테이블·화분) | 1344×1002 | RGBA | 41,046 | 5,386,752 |
| `layer-near.webp` | 6 | 420 | ⑥ 앞 가구(코퍼 펜던트2·전경 몬스테라·전경 사이드스탠드) | 1344×1002 | RGBA | 10,768 | 5,386,752 |
| **정적 소계** | **4장** | — | **예산 ≤ 4장, 디코드 ≈ 22MB 이하** | **1344×1002** | **RGBA** | **163,242** | **21,547,008 (20.55 MB)** |

### 3-2. 6인 투명 알파 아바타 WebP (기존 `av-*.jpg` 0건 재사용)

| 키 | 이름 | 신원색 | 좌석 `(x, y, z)` | `zIndex` | 파일 | 해상도 (px) | 알파 | 디스크 (bytes) |
|---|---|---|---|---:|---|---:|:---:|---:|
| `codex` | 코덱스 | `#2dd4a7` | `(-2.2, 0, -1.4)` | -360 | `av-codex.webp` | 256×384 | RGBA | 14,576 |
| `claude` | 클로드 | `#fb923c` | `(2.2, 0, -1.4)` | 80 | `av-claude.webp` | 256×384 | RGBA | 15,094 |
| `gemini` | 제미나이 | `#7c9dff` | `(-2.2, 0, 1.4)` | -80 | `av-gemini.webp` | 256×384 | RGBA | 14,182 |
| `grok` | 그록 | `#c084fc` | `(2.2, 0, 1.4)` | 360 | `av-grok.webp` | 256×384 | RGBA | 11,494 |
| `muse` | 말랑이 | `#ff7ac8` | `(0.0, 0, 2.6)` | 260 | `av-muse.webp` | 256×384 | RGBA | 14,476 |
| `mungchi` | 뭉치 | `#38bdf8` | `(0.0, 0, -2.6)` | -260 | `av-mungchi.webp` | 256×384 | RGBA | 14,424 |
| **아바타 소계** | **6인** | — | — | — | **6장** | **256×384** | **RGBA** | **84,246** |
| **전체 WebP 합계** | **10장** | — | **정적 4 + 아바타 6** | — | — | — | **RGBA** | **247,488 (241.7 KB)** |

---

## 4. 모듈 API 계약 (`window.Room25D`, P2-S7 연동용)

`ai-office-mini/room25d.js:L535-L660`:

```js
window.Room25D = {
  version: "p2-s6-1",
  mount(hostEl, opts),           // -> boolean (중복 마운트 시 false 멱등; opts: { onSelect(key), assetBase? })
  render(view),                  // -> void    (view: { agents:[{key,name,hex,cls,label,line,now,bubble}], sel: key|null })
  setSelected(key),              // -> void    (선택 상태·링·칩·말풍선 우선순위 갱신)
  project(x, y, z),              // -> {u, v}  (hostEl 기준 CSS px; 숨김/미준비 시 {u:0, v:0})
  hitTest(clientX, clientY),     // -> string|null (44×44 터치 버튼 zIndex 내림차순 판정)
  resize(),                      // -> void    (448×334pt 비율 유지 가운데 정렬 재계산)
  destroy(),                     // -> void    (ResizeObserver·리스너·DOM 전부 해제)
  ready()                        // -> boolean (마운트 + hostEl 가시 + rect>=2×2 일 때만 true)
};
```

- 기본 `assetBase`: `"assets/room25d/"` (`ai-office-mini/index.html` 기준 상대 경로). 필요 시 `opts.assetBase`로 재정의 가능.
- `hostEl`이 `display:none` / `visibility:hidden` / `hidden` / `rect < 2×2`이면 레이아웃 계산을 수행하지 않고 `ready() === false` 유지.

---

## 5. 정적 감사 및 자동 실측표 (`verify-results.json`)

### 5-1. 정적 감사 결과

| 항목 | 실측값 | 기준 | 판정 |
|---|---:|---|:---:|
| `node --check ai-office-mini/room25d.js` | exit 0 (`syntaxOk: true`) | 통과 | PASS |
| `room25d.js` 내 Canvas 2D 선·원 폴백 참조 | 0건 | 0건 | PASS |
| `room25d.css` 내 `backdrop-filter` | 0건 | 0건 | PASS |
| `room25d.css` 내 실시간 `blur(` | 0건 | 0건 | PASS |
| `room25d.css` 내 raw hex 리터럴 | 0건 | 0건 | PASS |
| 정적 WebP 장수 / 디코드 메모리 | 4장 / 20.55 MB | ≤ 4장 / ≈ 22 MB | PASS |
| 아바타 WebP 장수 / 규격 | 6장 / 256×384 RGBA | 6장 / 256×384 RGBA | PASS |

### 5-2. 3D 오프라인 굽기 투영 정렬 실측 (`manifest.json:L104-L201`)

| 기준점 | `(x, y, z)` | Three.js `(u, v)` pt | 정본 수식 `(u, v)` pt | 오차 (pt) |
|---|---|---:|---:|---:|
| `origin` | `(0, 0, 0)` | `(224.000, 221.760)` | `(224.000, 221.760)` | `0.0000` |
| `corner_back` | `(-4, 0, -3)` | `(192.000, 109.760)` | `(192.000, 109.760)` | `0.0000` |
| `corner_front` | `(4, 0, 3)` | `(256.000, 333.760)` | `(256.000, 333.760)` | `0.0000` |
| `corner_left` | `(-4, 0, 3)` | `(0.000, 205.760)` | `(0.000, 205.760)` | `0.0000` |
| `corner_right` | `(4, 0, -3)` | `(448.000, 237.760)` | `(448.000, 237.760)` | `0.0000` |
| `ceil_origin` | `(0, 2.8, 0)` | `(224.000, 112.023)` | `(224.000, 112.000)` | `0.0229` |
| 6인 좌석 전부 (`codex`~`mungchi`) | 각 좌석 `y=0` | 정본과 동일 | 정본과 동일 | `0.0000` |

### 5-3. 390×844 모바일 뷰포트 실측 (`hostEl: 364.0 × 504.4 px`)

- **콘솔 오류**: `0건` · **페이지 오류**: `0건` · **요청 실패**: `0건`
- **DOM 감사**: `layersSorted: [1,2,3,4,5,6,7]`, `imgCount: 10 (allImgsLoaded: true)`, `canvasCount: 0`, `bubbleCount: 2` (폭 `180px`, `leftInHost: 71.2 / 8.0`, 양측 여백 ≥ `8px`), `firstMount: true`, `dupMount: false`, `readyVisible: true`
- **수명주기**: `afterDestroyReady: false`, `rootAfterDestroy: 0`, `hiddenMounted: true`, `hiddenReady: false`, `remountOk: true`, `remountReady: true`

| 키 | `zIndex` (예상/실측) | 투영 중심 `(u, v)` px | 버튼 중심 `(cx, cy)` px | 버튼 크기 (px) | 중심 오차 (px) | `hitTest(중심)` | `hitTest(발)` | 실제 클릭 반환 | 판정 (≤8px) |
|---|---:|---:|---:|---:|---:|---|---|---|:---:|
| `codex` | `-360 / -360` | `(161.20, 230.78)` | `(174.19, 293.77)` | `44×44` | `0.017` | `codex` | `codex` | `codex` | PASS |
| `claude` | `80 / 80` | `(275.60, 287.98)` | `(288.59, 350.97)` | `44×44` | `0.011` | `claude` | `claude` | `claude` | PASS |
| `gemini` | `-80 / -80` | `(88.40, 267.18)` | `(101.39, 330.17)` | `44×44` | `0.011` | `gemini` | `gemini` | `gemini` | PASS |
| `grok` | `360 / 360` | `(202.80, 324.38)` | `(215.80, 387.38)` | `44×44` | `0.004` | `grok` | `grok` | `grok` | PASS |
| `muse` | `260 / 260` | `(114.40, 311.38)` | `(127.39, 374.38)` | `44×44` | `0.010` | `muse` | `muse` | `muse` | PASS |
| `mungchi` | `-260 / -260` | `(249.60, 243.78)` | `(262.59, 306.77)` | `44×44` | `0.014` | `mungchi` | `mungchi` | `mungchi` | PASS |
| **최대 오차** | — | — | — | `44×44` | **`0.017 px`** | **6/6** | **6/6** | **6/6** | **PASS** |

*(참고: 버튼 중심 `cx/cy`는 뷰포트 좌표 `hostRect.left + u`, `hostRect.top + v` 기준이며, 오차 `errPx = hypot(btnCx - targetX, btnCy - targetY)`로 측정)*

### 5-4. 1440×900 데스크톱 뷰포트 실측 (`hostEl: 1174.0 × 538.0 px`)

- **콘솔 오류**: `0건` · **페이지 오류**: `0건` · **요청 실패**: `0건`
- **DOM 감사**: `layersSorted: [1,2,3,4,5,6,7]`, `imgCount: 10 (allImgsLoaded: true)`, `canvasCount: 0`, `bubbleCount: 2` (폭 `240px`, `leftInHost: 425.8 / 281.4`), `maxTouchErrPx: 0.017 px`, 6인 중심 클릭 및 `hitTest` 6/6 PASS.
- *(참고: 데스크톱 대형 스케일에서는 아바타 키가 ~101px로 커져 몸 중심 `y=0.60m` 기준 44×44 버튼이 몸통 중앙에 정렬되므로 발끝 `y=0`은 버튼 밖 `hitFoot: null`이며, 몸 중심 터치·클릭은 6/6 0.017px 이내로 일치한다.)*

---

## 6. 스크린숏 경로

- 모바일 (`390×844`): `_work/reports/2026-12-18/p2/s6/shot-390x844.png`
- 데스크톱 (`1440×900`): `_work/reports/2026-12-18/p2/s6/shot-1440x900.png`
- 실측 JSON 원문: `_work/reports/2026-12-18/p2/s6/verify-results.json`

---

## 7. 미확인 항목 (실측하지 못한 범위)

1. **실제 아이폰 피클(WKWebView) 실기기 표시 속도(≤300ms) 및 메모리 실측**: 본 검증은 PC Headless Chrome(Playwright)에서 수행했다. iOS 실기기 WebP 디코드 시간·저전력 모드 동작은 P2-S7(`v5.js` 연결) 이후 아이폰 실기기 확인 필요.
2. **`v5.js`·`index.html` 실제 통합 환경에서의 탭 전환/폴백 전환**: 본 태스크(S6)의 쓰기 범위 밖이므로 `v5.js`·`index.html`은 미수정 상태이며, 실제 3D→2.5D 폴백 상태머신 연동은 P2-S7에서 검증한다.
3. **라이트 테마(`day-studio`) 전용 별도 프리렌더 세트**: 정본 §3 기본 컨셉 「Warm Midnight Atelier」 다크 세트를 구현했으며, 라이트 테마 CSS 토큰은 연동되나 낮 조명 별도 WebP 세트는 미제작(추후 옵션).
