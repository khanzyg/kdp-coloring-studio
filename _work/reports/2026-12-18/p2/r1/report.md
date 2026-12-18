읽은 스킬 — 없음(12분 제한으로 스킬 본문은 열지 않고 정본 명세 §2-2·§4만 기준으로 삼음). 모델: 요청 claude-fable-5-2, 실제 동일. 추론 강도 미확인.

# P2 r1 교차검수 — S6 2.5D 입체방 + S7 폴백 상태머신 · 2026-12-18

**판정: pass (차단 0건, 비차단 5건, 미확인 3건).** 산출물 코드는 고치지 않았다. 이 폴더에만 썼다.

검수 대상: t6(제미나이) `ai-office-mini/room25d.js·room25d.css·assets/room25d/*·tools/room25d/*`, t7(코덱스) `v5.js·webgl-diag.js·index.html`. t7 보고서는 `p2/t7/`가 아니라 `p2/s7/report.md`에 있다.

실측 방법: `node verify.mjs` — headless Chrome(Playwright), 로컬 파일만 응답·API는 빈 JSON, 셰프 기본 화면에서 `일반 사무실` 버튼을 눌러 진입. 원자료 `verify-results.json`, 화면 `loss-390.png` `nogl-390.png` `nogl-1440.png`.

## 초점별 결과

| 초점 | 결과 | 근거 |
|---|---|---|
| (a) 2D 폴백 0건 | 통과 | room25d.js/css에 canvas·getContext·arc·lineTo 0건. 방 표시 중 문서 canvas 0개(실측) |
| (a) WebP + DOM 7층, 정적 4장 | 통과 | data-layer 1~7 존재, 정적 4장 각 1344×1002(naturalWidth 실측 + Pillow) |
| (a) 투영식·zIndex | 통과 | room25d.js:127-138. zIndex 6/6 = round((x+z)*100) 실측 |
| (a) 말풍선 | 통과(비차단 2) | 6명 요청 → 2개 표시, 폭 180/240(측정 174.6/232.8은 진입 scale 0.97), 여백 ≥8px. 아래 지적 참조 |
| (a) 터치 44×44·오차 | 통과 | 6개 44×44px, 독립 계산 좌표 대비 최대 0.013px(390)·0.019px(1440), 실제 클릭 선택 확인 |
| (a) 신원색·아바타 | 통과 | 링 색 6개 정본 일치(computed), 256×384 RGBA 알파 0~255 |
| (a) backdrop-filter·blur·파티클 | 통과 | room25d.css 0건, 방 표시 중 #holo 안 가시 요소 0건(실측) |
| (b) §2-2 8대 규격 | 통과(일부 코드만) | v5.js:547-567,611,638,644-646,653,664,676,695. 규격 3·8은 실측 안 함 |
| (c) 상태머신·≤300ms | 통과 | loseContext → 표시 85.4ms / 86.7ms(2회), phase live→degraded→cooldown, canvas 0개. WebGL 차단 시 canvas 0개·즉시 방 |
| (d) 백오프·컨텍스트 ≤1 | 코드 통과·실측 일부 | v5.js:545,591-599,622,734. 셰프 0개 → 일반 1개 → 손실 후 0개 실측. 시간 진행 재현은 미확인 |
| (e) index.html | 통과 | 1803-1805, 5201-5207. holoFallback 0건 |
| (f) 스크린숏 | 통과 | 390·1440 모두 아이소 입체 방(야경 통창·헤링본 바닥·가구·카피바라 6체) |

## 지적 (모두 비차단)

1. 390px에서 말풍선 2개가 겹치면 두 번째가 아래로 밀려 자기 아바타 머리를 약 9px 덮는다 — room25d.js:309-329 마지막 분기.
2. "머리 위 72px"가 말풍선 **상단** 기준이다(room25d.js:306). 하단~머리 간격은 12~18px. 정본 문구 해석을 지휘자가 정해 주면 된다.
3. 굽기 카메라 30° vs 정본 131행 35.264°. 134행 2:1 식과는 30°가 맞는다(정본 내부 불일치).
4. 390px에서 선택 시 상세 시트가 앞줄 아바타·이름칩을 가린다(nogl-390.png).
5. v5.css:19,56 구 폴백 선택자 잔존.

## 미확인

- 백오프 5·15·45·120s의 시간 진행과 탭 왕복 보존 — 코드로만 확인.
- statusMessage 미절단 패널, kenshi-dojo WebGL 0회, AA 실패 주입 — 실측 안 함.
- 아이폰 실기기·실제 GPU. t7이 자인한 `--use-angle=swiftshader` 445ms 미달은 재현하지 않았다. 내 측정은 `--enable-unsafe-swiftshader` 단일 환경이다.
- `_work/COLLAB_LOG.md` 한 줄 추가는 쓰기 범위 밖이라 하지 않았다 — 코디네이터가 추가해야 한다.
