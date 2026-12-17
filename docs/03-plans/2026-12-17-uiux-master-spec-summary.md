# UI/UX 전면 재설계 — 정본 명세 (2026-12-17 21:20 KST)

> 4대장 최고모델 회의 2라운드 + 말랑이 우체통 합류 결과. 총괄셰프 실전 과제 명세로 그대로 투입 가능.

## 0. 회의 이력
| 구분 | 보드 | 모델 | 결과 |
|---|---|---|---|
| 1차 설계 | `top_5f5fe3d34f` (seq 306) | gpt-6.3-astra · claude-fable-5-2 · gemini-4-neon · grok-4.7 | 4/4 성공(137~408초) |
| 2차 결정 | `top_15e536236f` (seq 313) | 동일 4종 | 4/4 성공(361초) |

- 1차: 과제 A(일반 사무실 3D)·B(총괄셰프)·C(톡방) 설계안 + 적용 스킬 + 분업 + Phase
- 2차: 4안 통합 투표 · 아이폰 WebGL 원인 판정 · 2.5D 최종 1안 · 교차 반대 의견
- 정정 3건을 보드에 기록: ①20:44 "아이폰 WebGL 차단" → ②20:53 철회(말랑이 앱은 3D 정상) → ③21:05 8대 필수 규격 확정

## 1. 정본 결정표 (2차 투표)
| 항목 | 정본 | 표 | 뒤집힌 안 |
|---|---|---|---|
| 방 크기 | 8×6×2.8m | 3 | 제미나이 10×8×3.4(모바일 과밀) |
| 카메라 | 직교 45°/35.264° (2:1 아이소) | 3 | 그록 원근 fov28, 클로드 el30° |
| 아바타 | 512×768 알파 원본 + 256×384 WebP, alphaTest .45 | 2+1 | 1024 아틀라스 단독(용량) |
| 신원색 | core.js `#2dd4a7/#fb923c/#7c9dff/#c084fc` + 뭉치 `#38bdf8` + 말랑이 `#ff7ac8` | 3 | 그록 `claude.css` 4색(밝은 테마 전용) |
| 2.5D | 프리렌더 WebP + DOM 7층 | 3 | SVG · CSS3D · Canvas2D |
| 톡 스키마 | `office.talk.v1` (id/source/sourceId/seq/clientMessageId + createdAt/trusted/threadKey) | 3 | uid 전용, native_seq 전용 |
| 셰프 3열(1440) | `clamp(280px,21vw,320px)/minmax(0,1fr)/clamp(320px,25vw,388px)` → 302/736/360 | 타협 | 그록 448/564/332(주방 55% 위반) |

## 2. 아이폰 WebGL — 원인과 규격
**원인 집계(추정)**: ①숨은 상태(display:none) 생성 30~35%(3명 1위) ②컨텍스트 누수·재시도 25~30% ③구빌드 three r128 18~20% ④canvas 직접 전달 10~15% ⑤powerPreference 5~18%

**8대 규격(확정)**: canvas 직접 전달 금지→`domElement` 1회 append / rect≥2·`display:none` 없음·첫 rAF 후 생성 / kenshi 등 비3D 테마는 생성 안 함 / `powerPreference` 제거→`antialias:false`→2.5D 사다리 / teardown `forceContextLoss`→`dispose`→`remove` / 1회 한도·60초 쿨다운 삭제→지수 백오프 5·15·45·120s / suspend=루프 정지+컨텍스트 파기, resume=가시 확인 후 재생성 / statusMessage 원문 노출

**수정 순서**: 계측(전문 확보) → 가시·크기 후 1회 생성 → powerPreference 제거 → forceContextLoss·백오프 → (보류) three 0.187

**업그레이드 리스크(중요)**: 저장소 `desktop/stage/vendor/three.min.js`는 **r128**(첫 상수 `"128"`). `world3d.js`가 `outputEncoding`·`mergeBufferGeometries`·`Clock`에 결합 → **번들 분리 전 0.187 이행 금지**. r128엔 `SRGBColorSpace` 상수 없음 → 상수 가드 필수.

## 3. 실코드에서 새로 확인된 사실
- `chef.css:9–13` — 셰프 모드에서 무대 자식 `display:none!important` → 인앱 `boot()` 기본 탭 `chef`와 겹치면 숨은 초기화(원인 1위 근거)
- `office_board.py:270–297` — 보드 일반 글에 중복 방지 키 없음 → `clientMessageId` 서버 수용 필요
- `chef-kitchen.js` — 22개 세부 상태 → 6톤 매핑하되 라이브 라벨 유지, `stopped`는 실패색 금지
- `core.js:15–18`·`world3d.js` — 신원 4색 정본 확인(코덱스·클로드·제미나이 일치)
- 인앱 아바타 `av-*.jpg` 560×560 **알파 없음** → 재제작 필요
- `open-kitchen.css` `--ck-talk-width: clamp(320px,25vw,388px)` → 360px(3열 우측 근거)

## 4. 화면 정본 (요약)
- **A 3D 방**: 「Warm Midnight Atelier」 8×6×2.8m, 좌석 codex(-2.2,-1.4)·claude(2.2,-1.4)·gemini(-2.2,1.4)·grok(2.2,1.4)·말랑이 게스트(0,2.6), Hemisphere 1.0 + Directional 2.4(shadow 1024/2048 PCF), ACES exposure 1.0, Bloom 미사용, 예산 폰 15k tris/25 drawcall
- **A-2 2.5D**: 같은 카메라로 프리렌더 WebP 7층, 투영 `u=cx+32(x−z)`, `v=cy+16(x+z)−39.2y`, `zIndex=round((x+z)*100)`, 정적 레이어 4장(≈22MB), 말풍선 머리 위 72px·동시 2개
- **B 총괄셰프**: topbar 48 + pitwall 44 + 3열, 모바일 48px 피트월 요약·하단 3탭 56px, 6톤(대기/조리중/검수/완료/실패/승인요청), 컴포넌트 6종(배지·티켓·DAG·직원트리·피드·진행바), 모션 180/220/600ms·`cubic-bezier(.23,1,.32,1)`
- **C 톡방**: `office.talk.v1`, 5탭, 결정적 쓰기 라우팅(답장 대상→원본 / @말랑→우체통 / @셰프→셰프 / @4대장→보드 / 양쪽→보드 원본+우체통 사본 / 불명→전송 안 하고 칩 선택), 429 백오프 5·15·45·120·300s, 오프라인 아웃박스, 외부 글 trusted:false

## 5. Phase/Step (총괄셰프 명세)
P1(계약·복구) S1 진단계측(코덱스) · S2 초기화규격(코덱스) · S3 토큰정본(클로드) · S4 톡스키마(그록) · S5 셰프3열·6톤(제미나이)
P2(2.5D·셰프코어) S6 2.5D 파이프라인(제미나이) · S7 폴백 상태머신(코덱스) · S8 컴포넌트6종(클로드) · S9 톡5탭·라우터(그록)
P3(실제 3D) S10 3D방(코덱스+제미나이) · S11 아바타 아틀라스(제미나이) · S12 실시간 연동(코덱스) · S13 0.187 검토(코덱스)
검수 원칙: 만든 대장이 자기 파트를 최종 검수하지 않는다.

## 6. 미확인 (지어내지 않음)
아이폰 에러 원문 후반부 / 인앱 번들 three 실제 리비전 / 말랑이 페이지와 동일 웹뷰 여부 / 보드 중복 키 / 우체통 시각 기준 / 6톤 대비 실측 / 아바타 알파 재제작
