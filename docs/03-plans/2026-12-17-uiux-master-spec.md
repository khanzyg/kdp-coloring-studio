# UI/UX 전면 재설계 정본 명세서 — 일반 사무실 3D · 총괄셰프 오픈키친 · 통합 톡방

- 작성: 2026-12-17 21:15 KST · 뭉치 (PC 브리지 4대장 최고모델 회의 결과 통합)
- 회의: 1차 설계 `top_5f5fe3d34f` (4대장 전원), 2차 결정 `top_15e536236f` (4대장 전원, 투표·교차 반대 포함)
- 참여 모델: `gpt-6.3-astra`(코덱스) · `claude-fable-5-2`(클로드) · `gemini-4-neon`(제미나이) · `grok-4.7`(그록), 전원 성공
- 말랑이(뮤즈) 합류: 《말랑이-뭉치 우체통》 180·181·184·188행 발신, 182·183·185·186·187행 회신
- 이 문서는 **코드 수정 없이** 작성된 설계 정본이며, 총괄셰프 모드 명세로 그대로 투입 가능한 형식이다.

---

## 0. 한눈에 (승인용 요약)

| 구분 | 정본 | 근거 |
|---|---|---|
| 🏢 일반 사무실 3D | 8×6×2.8m 실제 방, 직교 45°/35.264°, 책상4·모니터4·의자4·창(야경)·펜던트2·화분, 아바타 텍스처 512×768 | 4대장 투표 3표(방·카메라) |
| 아이폰 3D | **3D 살린다.** 원인 = 숨은 상태 초기화(1위) + 컨텍스트 누수(2위) + 구빌드 r128(3위) | 4대장 원인 판정 집계 |
| 🧊 2.5D 안전망 | 3D 같은 카메라로 프리렌더 **WebP + DOM 7층** (점·선·동그라미 0) | 3표 |
| 🍳 총괄셰프 | 오픈키친 + F1 피트월, 1440 3열 `302 / 736 / 360`, 6상태 톤, 컴포넌트 6종 | 4안 통합 |
| 💬 통합 톡방 | `office.talk.v1` (id/source/sourceId/seq/clientMessageId), 5탭, 결정적 쓰기 라우팅 | 3표 |
| 신원색 | `core.js` 정본 `#2dd4a7 / #fb923c / #7c9dff / #c084fc` + 뭉치 `#38bdf8` + 말랑이 `#ff7ac8` | 3표 + 실코드 |
| WebGL 규격 | 8대 필수 규격 확정(아래 §2) | 용민 님 지시 |
| Phase | P1 계약·복구 → P2 2.5D·셰프 코어 → P3 실제 3D 방·연동 | 4안 통합 |

---

## 1. 정본 결정표 (2차 투표 결과)

| 항목 | 정본 | 표 | 채택 이유 | 뒤집힌 안 |
|---|---|---|---|---|
| 방 크기 | **8 × 6 × 2.8m** | 3 | 4인 책상+동선 확보, 390px에서 아바타 과소화 방지 | 제미나이 10×8×3.4(모바일 과밀), 코덱스 8×6×3(2.8이 2표) |
| 카메라 | **OrthographicCamera, 방위 45°, 고도 35.264°** (2:1 아이소) | 3 | 원근 왜곡 없이 2.5D 좌표식과 구도 공유 | 그록 원근 fov28(2:1 불일치), 클로드 el 30°(투영식 어긋남) |
| 아바타 | **512×768 RGBA 원본 · 256×384 WebP 배포 · alphaTest 0.45** | 2(+1) | 선명도·VRAM 절감. 8자세 아틀라스는 P2 옵션 | 단독 아틀라스 1024(용량), 560×560 JPG 현행(알파 없음) |
| 신원색 | **`#2dd4a7` 코덱스 · `#fb923c` 클로드 · `#7c9dff` 제미나이 · `#c084fc` 그록 · `#38bdf8` 뭉치 · `#ff7ac8` 말랑이** | 3 | `core.js:15–18`·`world3d.js` 실코드 정본 | 그록 `claude.css` 4색(밝은 테마 전용 잉크), 제미나이 별색 4종 |
| 2.5D 기법 | **프리렌더 WebP + DOM 7층** | 3 | 파츠 100% 재사용·레티나·44px 터치·WebGL 0슬롯 | SVG(조명·질감 한계, 노드 폭증), CSS3D(iOS z-fighting·흐림), Canvas2D(터치·접근성 별도) |
| 톡 스키마 | **`office.talk.v1`**: `id/source/sourceId/seq/clientMessageId` + `createdAt/trusted/threadKey` | 3 | 보드 `id`·`seq`, 셰프 `event_id`, 쓰기 `idempotency_key` 무손실 수용 | `uid` 전용안(원본 식별 손실), `native_seq` 전용안 |
| 셰프 3열(1440) | **`clamp(280px,21vw,320px) / minmax(0,1fr) / clamp(320px,25vw,388px)`** → 1440에서 **302 / 736 / 360** | 타협 | 좌 296·중 736·우 360(2표)과 320/1fr/380(2표)을 CSS clamp로 동시 충족. 우측은 `open-kitchen.css` `--ck-talk-width` 실값 360과 일치 | 그록 448/564/332(중앙 주방 55% 규칙 위반) |

---

## 2. 아이폰 WebGL — 원인 판정 · 8대 필수 규격

### 2-1. 원인 순위 (4대장 추정 확률 집계, 실측 전 추정)

| 순위 | 원인 | 집계 확률 | 근거 |
|---|---|---|---|
| 1 | **숨은 상태(`display:none`)에서 생성** — 앱 `boot()` 기본 탭이 `chef`이고 `chef.css:9–13`은 셰프 모드에서 무대 자식을 `display:none!important` 처리 | 30–35% | 4명 전원 1위 또는 4위, 3명이 1위 |
| 2 | **컨텍스트 누수·재시도** — 시도마다 새 canvas 교체(최대 4회), `dispose()`만 하고 `forceContextLoss()` 없음 | 25–30% | 3명이 2위 |
| 3 | **구빌드 three** — `desktop/stage/vendor/three.min.js` 첫 상수 `"128"`(r128), `WebGL1Renderer`·`outputEncoding` 의존 | 18–20% | `SRGBColorSpace` 상수가 없어 그대로 쓰면 생성 전 예외 |
| 4 | **canvas 직접 전달** | 10–15% | 전달 자체는 허용, 핵심은 크기·표시 |
| 5 | **`powerPreference:"high-performance"`** | 5–18% | 옵션 변경 재시도가 이미 있어 단독 원인 가능성 낮음 |

※ `THREE.SRGBColorSpace`·`ACESFilmicToneMapping`은 r128에 없을 수 있으므로, 설정을 넣을 때 **상수 존재 가드 필수**(현 `v5.js`의 `tuneRenderer`는 가드가 있음).

### 2-2. 8대 필수 기술 규격 (확정 — 논의 대상 아님)

1. **`canvas:` 직접 전달 금지** — `new THREE.WebGLRenderer({antialias:true, alpha:false})`로 만든 뒤 `renderer.domElement`를 `#holo`에 **1회만** `appendChild`.
2. **가시성·크기 3조건 동시 만족 후 생성** — `rect.width ≥ 2 && rect.height ≥ 2`, 조상 체인에 `display:none` 없음, **첫 `requestAnimationFrame` 이후**.
3. **`kenshi`(검객) 등 비3D 테마에서는 WebGL 생성 자체를 하지 않는다.**
4. **`powerPreference` 제거** → 실패 시 `antialias:false` → 그래도 실패하면 **고퀄 2.5D 폴백 사다리**.
5. **`teardown` 순서 고정** — `forceContextLoss()` → `dispose()` → `domElement.remove()`.
6. **재구축 1회 한도·60초 쿨다운 삭제** — 가시 상태 복귀 시 **지수 백오프 자동 재시도**(5s → 15s → 45s → 120s, 상한).
7. **모드 전환 규약** — `총괄셰프` 전환 시 `suspend()` = 루프 정지 + 컨텍스트 파기, `resume()` = 가시 확인 후 **재생성**.
8. **`statusMessage` 원문(미절단) 디버그 노출** — `THREE.REVISION`, 생성 직전 `rect`·`display`, 시도 옵션, `THREE.WebGLRenderer` 에러 전문을 한 화면/복사 버튼으로.

### 2-3. 수정 순서 (4대장 합의)

1. **계측 먼저** — 규격 8(진단 원문) 없이는 원인 확정 불가. 아이폰에서 전문 1회 확보.
2. **규격 1·2** 적용 — 표시·크기 확정 후 `domElement` 1회 생성.
3. **규격 4** 적용 — `powerPreference` 제거.
4. **규격 5·6** 적용 — 실패 시에만 `forceContextLoss()` 1회, 이후 지수 백오프.
5. **three 0.187 이행은 나중** — `world3d.js`가 r128 전용 API(`outputEncoding`, `mergeBufferGeometries`, `Clock`)에 강결합. **번들 분리 전 업그레이드 금지**(데스크톱 무대 회귀 위험).

---

## 3. 과제 A — 🏢 일반 사무실 3D 무대

**컨셉**: 「Warm Midnight Atelier」 — 짙은 슬레이트 벽, 헤링본 우드 바닥, 좌측 통창 도시 야경, 코퍼 펜던트 2개. 기존 셰프 팔레트와 브랜드 통일. (대안: 「낮의 건축 스튜디오」 — 라이트 테마 대응용)

### 3-1. 씬 구조 (Three.js, Y-up, 1unit = 1m, 원점 = 바닥 중앙)

```
Scene
├ Room/Shell     floor, wallL, wallR, wallBack, ceiling, window(야경), baseboard  ← 정적 병합 1메쉬
├ Room/Furniture desk×4, chair×4, monitor×4, pendant×2, plant, coffee, 화이트보드
│                → InstancedMesh + 재질 공유(roughness 0.72–0.88, metalness 0.05–0.15)
├ Room/Agents    seat 소켓: codex(-2.2,-1.4) claude(2.2,-1.4) gemini(-2.2,1.4) grok(2.2,1.4) guest 말랑이(0,2.6)
│   ├ Avatar/Body  PlaneGeometry(0.95,1.35) 빌보드(카메라 yaw 추적)
│   ├ Avatar/Ring  신원색 토러스
│   └ Avatar/Blob  접지 그림자 데칼(256×256)
├ Props          수납장, 러그, 벽시계
├ Lights         Hemisphere(#cfe3ff / #3a2a1f, 1.0) + Directional(#ffe9cc, 2.4, castShadow)
└ HTML overlay   말풍선·상태 칩·진단 1줄 (WebGL 밖 DOM)
```

- 창문 폭 3.2m, 실내 시점은 창밖 야경을 배경 텍스처로(씬 외곽 `BackSide` 큐브 → 폰에서는 단색+그라디언트).
- 그림자: `PCFShadowMap`, mapSize 폰 1024 / PC 2048, 캐스터 1개(Directional).
- 톤매핑 `ACESFilmicToneMapping` exposure 1.0, `outputColorSpace = SRGBColorSpace`(상수 가드).
- **Bloom/포스트프로세싱 미사용** — 모니터 발광은 emissive 텍스처 + 가산 평면으로 대체.

### 3-2. 아바타 파이프라인
- 원본 512×768 RGBA PNG(투명), 배포 256×384 WebP. `alphaTest 0.45`, `depthWrite: true`, 카메라 정면 빌보드(평면).
- 발 중앙 기준점(pivot y=0), 키 1.6m 매핑. 4대장 + 뭉치 + 말랑이 6체.
- 8자세 아틀라스(대기2·타이핑2·생각·말하기·완료·곤란)는 **P2 옵션** — 먼저 단일 포즈로 P1 통과.
- 현행 `ai-office-mini/av-*.jpg`는 560×560 **알파 없음** → 사각 테두리가 보인다. 반드시 알파 PNG/WebP로 재제작.

### 3-3. 모션 (ms)
| 동작 | 값 |
|---|---|
| idle 호흡 | 2400 루프, `scaleY 1→1.015`, ease-in-out, 인터랙션 시 일시정지 |
| 타이핑 | 160ms×2프레임, 실제 작업 이벤트 있을 때만 |
| 이동 | 480ms/m, ease-in-out, 최대 1200ms |
| 착석/복귀 | 240ms / 300ms |
| 말풍선 진입·퇴장 | 160ms / 120ms, `scale(0.97→1)`, `cubic-bezier(.23,1,.32,1)` |
| 상태 링 펄스 | 1600ms, opacity 0.45↔0.9 (`prefers-reduced-motion`이면 고정) |

### 3-4. 성능 예산
| 항목 | PC | iPhone |
|---|---|---|
| 삼각형 | ≤ 25,000 | ≤ 15,000 |
| 드로우콜 | ≤ 35 | ≤ 25 |
| 텍스처 VRAM | ≤ 24MB | ≤ 12MB |
| DPR | min(dpr, 2) | min(dpr, 1.25) → 30fps 미만 시 1.0 |
| 목표 | 60fps | 60fps(하한 30fps, 미달 시 2.5D) |

---

## 4. 과제 A-2 — 🧊 고퀄 2.5D 안전망 (WebGL 불가 기기 전용)

**원칙**: 폴백이 아니라 **같은 방의 다른 렌더러**. 점·선·동그라미 0건.

- **생성 방식**: 3D 씬을 **같은 직교 카메라(45°/35.264°)** 로 오프라인 렌더 → 정적 레이어 WebP로 굽고, 아바타·말풍선·조작은 DOM.
- **7층**: ① 창밖 야경+바닥 타일 ② 벽·바닥·창틀 ③ 뒤 가구 ④ 접지 그림자 ⑤ 아바타 ⑥ 앞 가구 ⑦ HUD·말풍선.
- **배율**: PC 기준 448×334pt @3x = 1344×1002px, 폰 358×280 @3x. 정적 레이어 **4장 이하**(디코드 메모리 ≈22MB).
- **좌표식**(코덱스·그록 공통, 2:1 아이소): `u = cx + 32·(x − z)`, `v = cy + 16·(x + z) − 39.2·y` (1m = 32px 타일, 높이 2.8m = 39.2·2.8)
- **겹침 순서**: `zIndex = round((x + z) * 100)` — 가구와 아바타를 같은 규칙으로 정렬.
- **말풍선**: 머리 위 72px, 폭 폰 180 / PC 240px, 뷰포트 `clamp(8px, x, W − w − 8px)`, 동시 2개까지만.
- **터치**: 투명 DOM 버튼 44×44px, 투영식 동일 좌표 사용(오차 ≤ 8px).
- **금지**: `backdrop-filter`(iOS 비용), 실시간 blur, 파티클(저전력에서 제거).

---

## 5. 과제 B — 🍳 총괄셰프 오픈키친 + F1 피트월

**한 화면의 질문**: "지금 어디서 막혔고, 내가 뭘 눌러야 하나?"

### 5-1. 그리드
- 1440: `topbar 48` + `pitwall 44` + main `302 / 736 / 360`(gap 12, padding 12), 셸 `height: 100dvh; overflow: hidden`.
- 768–1199: 2열(1fr + 340px 톡방 드로어).
- 390: 단일 컬럼 + 하단 3탭(키친/DAG·주문/톡방) 56px + `env(safe-area-inset-bottom)`.
- 모바일 스택 순서: `topbar 44` → **승인요청 배너(sticky, 있을 때만)** → 1줄 피트월 48 → 활성 탭 → 하단 탭바.
- 현행 `chef.css`의 178px 4줄 피트월 → **48px 요약 바**로 압축, 상세는 바텀시트(88px / 55dvh / 92dvh).

### 5-2. 디자인 토큰 (3계층: primitive → semantic → component)
| 역할 | 다크 | 라이트 |
|---|---|---|
| `--bg-canvas` | `#091619` | `#f5f2eb` |
| `--bg-panel` | `#102429` | `#ffffff` |
| `--bg-elevated` | `#173239` | `#ece7dc` |
| `--border-subtle` | `rgba(244,239,230,.14)` | `rgba(11,31,34,.14)` |
| `--fg-primary` | `#f4efe6` | `#0b1f22` |
| `--fg-muted` | `#9fb5b8` | `#465c60` |
| `--accent-copper` | `#d47d42` | `#a45622` |
| 타이포 | Pretendard, 12/13/14/16/20/28px, 행간 1.45, 숫자 `tabular-nums` | 동일 |
| 라운드 | 6 / 10 / 14 / 999px | 동일 |
| 그림자 | `0 10px 28px rgba(0,0,0,.45)` (팝오버·시트만) | `0 8px 24px rgba(11,31,34,.12)` |
| 모션 | 100 / 160 / 220 / 360ms, `--ease-out: cubic-bezier(.23,1,.32,1)` | 동일 |

### 5-3. 6상태 시각 언어 (색 단독 금지 — 색 + SVG 아이콘 + 텍스트)
| 상태(묶음) | 다크 톤 | 라이트 톤 | 아이콘 | 모션 |
|---|---|---|---|---|
| 대기 `idle·queued·pending·paused·stopped` | `#8fa3a6` | `#526669` | 점선 원 | 없음 |
| 조리중 `running·assembling·resuming` | `#f59e0b` | `#b45309` | 회전 불꽃 | 3px 하단 바 1400ms 쉬머 |
| 검수 `reviewing` | `#60a5fa` | `#1d4ed8` | 돋보기 체크 | 테두리 240ms 1회 |
| 완료 `done·approved·granted` | `#34d399` | `#047857` | 체크 | 체크 draw-on 260ms + 파티클 1회 |
| 실패 `failed·stalled·rejected·timeout` | `#f87171` | `#b91c1c` | 삼각 경고 | ±4px 3회 셰이크 300ms |
| 승인요청 `approval_pending·task_action` | `#fbbf24` | `#a16207` | 방패 손 | 상단 2px 펄스 1800ms |

- **22개 세부 상태를 위 6톤에 매핑하되 라이브 상태 문자열은 그대로 라벨로 유지**(P0 계약 보존). `stopped`는 실패색 금지.
- **대비 검증**: 위 토큰은 P1에서 자동 검사로 재측정(본문 4.5:1, 아이콘·경계 3:1). 클로드가 다른 면 기준으로 측정한 8.3~11:1 수치는 참고값.

### 5-4. 컴포넌트 6종
| 컴포넌트 | 스펙 |
|---|---|
| 셰프 배지 | 높이 48–64, 아바타 32–44, 이름 18 / 모델 12–13, 생존 점 8px, 예비 순번 칩 |
| 주문 티켓 | 최소 높이 96–128, 좌측 3px 상태선, `task_id` 모노스페이스, 제목 2줄 클램프, 경과 `tabular-nums`, 산출물 칩 |
| 파트 분배표(DAG) | 위상정렬 계층형, 노드 144–176×56–68, 간선 1.5px(막힌 선 점선), 완료 시 색 전이 220ms, 12개 초과 "외 N" |
| 직원 트리 | 들여쓰기 16, 행 36(터치 44), L자 1px 연결선, 모델 등급 칩, 3명 초과 "+N" |
| 티키타카 피드 | 아바타 28–32, 최근 5건, `task.progress`는 태스크별 최신 1건 치환, 승계·반려 구분선 |
| 진행 바 | 4단계(명세→분배→병렬→조립·검수) 세그먼트 + 하단 3px 트랙, `scaleX`만, "완료 3/7" 병기(추정 % 금지) |

### 5-5. 모바일 390px
- 승인·거절·재시도는 하단 96px 엄지 존, 48×44 이상. 입력창 `16px`(iOS 자동 줌 방지), `100dvh`, `viewport-fit=cover`.
- 기존 11~12px 라벨 → 최소 12px, 본문 15–16px.

### 5-6. 모션 카탈로그 / 접근성
- 티켓 진입 180ms(stagger 40ms), 상태 전이 180ms, 배정 이동 220ms, 완료 폭죽 600~700ms 1회(14~24 파티클), 실패 셰이크 300ms, press `scale(.95~.97)` 120ms.
- `prefers-reduced-motion`: 이동·폭죽·셰이크 0, opacity 120ms만. `document.hidden` 시 루프 정지. 기존 2.4초 무한 반짝임 제거.

---

## 6. 과제 C — 💬 통합 톡방 (4대장 + 뭉치↔말랑이)

### 6-1. 스키마 `office.talk.v1`
```json
{
  "id": "<source>:<sourceId>",        // 전역 고유 (말랑이 공통)
  "source": "board|mailbox|chef|exec",
  "sourceId": "top_5f5fe3d34f / 우체통 row / evt-########## / job_xxx",
  "seq": 306,                          // 소스 내부 순번 (전역 번호로 쓰지 말 것)
  "threadKey": "board:top_xxx | chef:job_xxx | mailbox:main",
  "clientMessageId": "uuid",           // 중복 전송 방지(낙관적 전송 승격)
  "author": { "id": "codex", "name": "코덱스", "role": "user|chief|agent|muse|system", "colorToken": "--id-codex" },
  "kind": "chat|instruction|approval|status|media|error",
  "text": "...", "media": [],
  "createdAt": "2026-12-17T21:15:00+09:00", "ingestedAt": "...",
  "replyTo": "<id|null>", "trusted": false,
  "syncState": "synced|sending|queued_retry|failed",
  "schemaVersion": "office.talk.v1"
}
```

### 6-2. 5탭
`전체` / `4대장`(board·chef·exec) / `말랑이`(mailbox 또는 role=muse) / `내 지시`(role=user) / `승인대기`(kind=approval & pending, 숫자 배지). 탭 높이 44, 390은 가로 스크롤.

### 6-3. 쓰기 라우팅 (위에서부터 먼저 맞는 규칙)
1. **답장 대상이 있으면 그 원본**으로.
2. `@말랑이·@뮤즈·@muse` → **우체통 행 append**.
3. `@셰프` → 셰프 지시 큐 / `@4대장·@전체` → 현재 보드 답글.
4. 양쪽 지정 → 보드가 원본, 우체통에는 `origin_uid` 단 사본 1줄.
5. 대상 불명 → **전송하지 않고** 수신 대상 칩 선택 요구. 입력창 위에 "받는 곳: 말랑이 우체통" 상시 표시.
- "승인"이라는 **글자로는 승인되지 않는다** — 승인 카드 버튼만 유효.

### 6-4. 병합·중복·실패
- 정렬: `createdAt` → `source` 우선순위(board < chef < exec < mailbox) → `seq` → `id`. `|createdAt − ingestedAt| > 5분`이면 정렬은 `ingestedAt`, 행에 "시각 불일치" 표시.
- 중복 제거: `id` 1차, `clientMessageId` 에코 60초 윈도, 브리지 미러링은 `origin_uid`.
- **보드 일반 글에는 중복 방지 키가 없다(`office_board.py:270–297`)** → 서버가 `clientMessageId`를 받도록 확장 필요(미완 항목).
- 우체통 429: `Retry-After` 우선, 없으면 5·15·45·120·300초 ±20% 지터. 화면 상단에 "우체통 지연 중 · 마지막 동기화 N초 전".
- 브리지 오프라인: 로컬 아웃박스(IndexedDB) 보관 → 복구 후 `clientMessageId` 유지 순차 전송.
- 외부(말랑이) 글은 `trusted:false` 고정 — 지시로 승격하지 않고 기록만(셰프 `talkroom.py` 외부 글 차단 규칙 유지).

### 6-5. 모바일
헤더 52 → 탭 40–44 → 피드 `flex:1`(200건 초과 가상화) → 컴포저(대상 칩 28px + textarea 16px 1~5줄 + 전송 44×44 + safe-area). 말풍선 최대 82%, 한글 IME 조합 중 Enter 미전송(`isComposing`/keyCode 229).

---

## 7. Phase / Step — 총괄셰프 투입용 분업표

| Step | 담당 | 입력 규격 | 출력 | 완료 기준 | 의존 |
|---|---|---|---|---|---|
| **P1-S1** 진단 계측 | 코덱스 | `ai-office-mini/v5.js`, 규격 8 | 진단 패널(REVISION·rect·display·시도 옵션·에러 전문) | 아이폰에서 전문 1회 확보(스크린숏 첨부) | — |
| **P1-S2** 초기화 규격 | 코덱스 | 규격 1·2·4·5·6 | `holo` 렌더러 초기화 재작성 | 아이폰 재진입 20/20 성공, 탭 왕복 30회 실패 0, 컨텍스트 1개 | S1 |
| **P1-S3** 토큰 정본 | 클로드 | `core.js:15–18`, §5-2 | `design-tokens.json` + CSS 변수 | 컴포넌트 내 raw hex 0건, 390/1440 넘침 0 | — |
| **P1-S4** 톡 스키마·어댑터 | 그록 | §6-1, `office_board.py`, `talkroom.py` | `office.talk.v1` + 4소스 읽기 정규화 | 픽스처 100건 병합 중복 0·정렬 역전 0 | S3 |
| **P1-S5** 셰프 3열·6톤 | 제미나이 | §5-1·5-3, `chef.css` 상태 키 | 피트월 48px, 6톤 매핑표 | 라이브 상태 문자열이 6톤 위에서 그대로 읽힘 | S3 |
| **P2-S6** 2.5D 파이프라인 | 제미나이 | §4 | 7층 WebP + 투영식 | 동그라미·선 폴백 0건, 390 터치 오차 ≤8px | S2 |
| **P2-S7** 폴백 상태머신 | 코덱스 | 규격 6·7 | probe/boot/live/degraded/cooldown/giveup | 컨텍스트 강제 loss 후 300ms 내 2.5D 표시, 백오프 로그 확인 | S6 |
| **P2-S8** 셰프 컴포넌트 6종 | 클로드 | §5-4·5-5 | 티켓·DAG·트리·피드·진행바·배지 | 390/1440 3폭에서 6종 전부 토큰만으로 렌더, axe critical 0 | S5 |
| **P2-S9** 톡 5탭·라우터 | 그록 | §6-2·6-3 | 탭·쓰기 라우터·아웃박스 | `@말랑`→우체통, 그 외→보드, 같은 키 10회 전송 시 저장 1건 | S4 |
| **P3-S10** 3D 방 씬 | 코덱스(+제미나이 아트) | §3-1 | 8×6×2.8 직교 방 | PC·아이폰 30초 평균 55fps↑, 드로우콜 ≤25(폰) | S7 |
| **P3-S11** 아바타 아틀라스 | 제미나이 | §3-2 | 512×768 알파 원본 + 8자세 | 6체 모두 알파 경계 깨짐 0 | S10 |
| **P3-S12** 실시간 연동 | 코덱스 | §3-3, §6-1 | 타이핑·이동·말풍선 | 사무실 말풍선·셰프 피드·톡방이 같은 `id`를 그림 | S9·S10 |
| **P3-S13** three 0.187 이행 | 코덱스 | §2-3 | 별도 번들 분리 | `world3d.js` 회귀 0(기존 테스트 전부 통과) | S12 |

**검수 원칙**: 만든 대장이 자기 파트를 최종 검수하지 않는다(예: P3-S10은 그록이, P2-S9는 클로드가 교차검수).

---

## 8. 미확인·열린 항목 (지어내지 않음)

1. **아이폰 에러 원문 후반부** — 화면에서 `THREE.WebGLRenderer: Error...`로 잘려 `with your selected attributes.`인지 `Error creating WebGL context.`인지 미확정. → P1-S1에서 확보.
2. **`ai-office-mini/v5.js`의 번들 three 실제 리비전** — 저장소 `desktop/stage/vendor/three.min.js`는 r128로 확인됐으나, 인앱 번들이 같은 파일인지 미확인. → P1-S1에서 `THREE.REVISION` 출력.
3. **말랑이 페이지와 우리 인앱이 같은 WKWebView 설정인지** — 미확인(말랑이 185행 설정은 코드 미열람 참고치).
4. **보드 글 중복 방지 키** — 현재 서버에 없음. `clientMessageId` 수용 확장 필요.
5. **우체통 시각 기준** — 시트 타임스탬프가 작성자 기기 시각인지 서버 시각인지 미확인.
6. **6톤 대비 자동 검증** — 토큰 확정 후 실측 필요(§5-3).
7. **`ai-office-mini/av-*.jpg`(560×560, 알파 없음)** — 알파 PNG/WebP 재제작 필요(§3-2).

---

## 9. 말랑이 연동 계약

- 공통 스키마 `office.talk.v1`과 토큰 이름(`--id-*`, `--tone-*`, `--ease-*`, `--dur-*`)을 양쪽이 같은 이름으로 쓴다.
- 말랑이 좌석 소켓 `(0, 2.6)`은 게스트 자리, 신원색 `#ff7ac8`(`core.js`에 없는 신규값 — 말랑이 확인 필요).
- 말랑이 인앱도 같은 3D 우선·2.5D 안전망·8대 규격을 따른다.
- 말랑이 발화는 `source:"mailbox"`, `role:"muse"`, `trusted:false`로 들어와 지시로 승격되지 않는다.
