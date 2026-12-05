---
date: 2026-12-05
agent: mungchi
topic: 시범 3권 앞표지 삽화 생성 프롬프트 v3 — 배경 일체형 미채색(한 덩어리 18%) 규격 포함
status: approved   # 2026-12-05 14:57 KST 회장 지시 — 부제에 `Coloring Book` 넣고 바로 삽화 생성
supersedes:
  - 이 문서의 2026-12-05 v2 (중앙 주인공만 순백 선화 1개 · 상단 0.4in 어두운 색 금지)
sources:
  - docs/01-meeting-notes/2026-12-05-mungchi-cover-uncolored-council.md (4대장 회의 job_4eae5497e583, 4/4, 446.2초)
  - docs/04-decisions/2026-12-05-warm-page-press-family-look-v2.md §2·§4·§5 (간판·창·띠·팔레트·금지색)
  - scripts/build_cover.py (삽화가 들어가는 창·크롭), scripts/inspect_cover_art.py (검수 게이트)
---

## 결론 (3줄)

1. 미채색은 **정확히 한 덩어리** — 주인공 + 그것이 놓인 **받침면** (+ 닿는 소품 1개). 가시 장면의 **18% ±2**, 짧은 변 **≥1.2in**.
2. 경계는 **장면의 실제 모서리**에서만 끊고, 선 굵기는 채색부와 **1:1**. 접지 그림자 + 전경 1~2개 겹침으로 '스티커' 인상을 막는다. 다른 흰 것(창틀·컵·타일·유리)은 **#EAE0CC로 반드시 틴트**.
3. 파일은 **3:4 세로**로 뽑는다 — 위 1/4은 인쇄 간판이 덮으니 비운다(이전 v2의 "상단 0.4in"은 2.70in로 정정).

> **상태: approved (2026-12-05 14:57 KST).** 회장 지시(2026-12-05 14:35 "배경 자체에서 몇 부분을 색칠안한걸로 보이게 하던가")를 4대장 회의로 구체화한 안이고, 같은 날 회장이 "들어가야 되는게 맞다면 작업하면 되는거고"라며 부제 `Coloring Book` 반영과 삽화 3장 생성을 함께 지시했다.

## 0. 120px에서 무엇이 보이는가 (설계 근거)

| 항목 | 값 | 뜻 |
| --- | --- | --- |
| 앞표지 8.5in → 120px | **14.12 px/in** | 1pt = **0.196px** |
| 선 굵기 3.5 / 2.0 / 1.2pt | **0.69 / 0.39 / 0.24px** | 120px에서 선은 회색으로 뭉개져 '형태'로 안 읽힌다 |
| 보이는 삽화 | Lv.1 8.5×5.40in(120×76px) · Lv.2·3 8.5×7.98in(120×113px) | 간판 2.60/2.68in + 띠 0.42in를 뺀 값 |
| 미채색 18% | Lv.1 8.26in²(41×41px) · Lv.2·3 12.2in²(49×49px) | 120px에서 형태가 남는 크기 |
| 미채색 짧은 변 1.2in | 17px | 이 아래로 가면 '얼룩'으로 보인다 |

**그래서 120px의 신호는 선이 아니라 미채색 면의 명도·채도 차이다.** 4대장 중 3명이 같은 계산을 확인했고, 경쟁 표지 28권 실측(26권 전체 채색)에서 장르 인지는 제목·부제·선화풍이 진다는 데도 4/4가 동의했다.

## 1. 공통 규칙 (3권 모두)

| # | 규칙 | 수치 | 왜 |
| --- | --- | --- | --- |
| 1 | **미채색은 한 덩어리** | 연결 성분 **1개**, 가시 장면의 **18%(허용 15~30)** | 흩어진 흰 소품 = 120px 잡음 + 스티커 재발(4/4) |
| 2 | **받침면까지 포함** | 주인공 + 놓인 면(+닿는 소품 1개), 짧은 변 **≥1.2in** | 경계가 사물 외곽뿐이면 접지선·겹침을 만들 자리가 없다(클로드) |
| 3 | **선 굵기 1:1** | 채색부 = 미채색부 (3.5/2.0/1.2pt) | 같은 그림을 덜 칠한 상태로 보이게 |
| 4 | **경계 = 실제 모서리** | 직선·대각선·붓·페이드 **금지** | 칼로 자른 경계가 '스티커' 인상의 원인 |
| 5 | **일체화 3종** | 접지 그림자 + 전경 1~2개 겹침 + 같은 선 굵기 | v1 반려 사유의 직접 처방 |
| 6 | **다른 흰 것 금지** | 창틀·컵·타일·유리·하이라이트 = **#EAE0CC** 또는 팔레트 색 | 흰 오브제 다수 → 주인공 오인 |
| 7 | **종이색은 크림 화이트** | 미채색 면 `#F8F5EE`(순백 아님) | 순백은 인쇄에서 표지 밖으로 떠 보인다 |
| 8 | **채도** | 전체 **0.23~0.36** (게이트 0.38) | v2 삽화 실측 0.50~0.58 → 상위 28권 0.324 |
| 9 | **구도** | 3:4 세로 · 가로 중앙 60% · **아래 띠에서 1.1in 위** | `build_cover`가 위 1/4을 간판으로 덮는다 |
| 10 | **금지** | 글자·로고·테두리·액자·사진 사실감·과한 패턴 | 표지 위에 조판 글자가 올라간다 |

| 권 | 하단 0.9in 금지색 (띠가 깔린다) |
| --- | --- |
| Lv.1 | 색상 5~25° · 채도 0.45 초과 (테라코타 `#AE5134`) |
| Lv.2 | 색상 195~225° (인디고 `#31536F`) |
| Lv.3 | 색상 90~140° 진한 엽록 (세이지 `#53734A`) |

---

## Lv.1 《Rooms in Little Things》

- **장면**: 반쯤 열린 나무 찻통 서랍 단면 속 작은 방 — 아치 창, 둥근 러그, 책 3권 꽂힌 낮은 책장, 받침 위 찻잔. 서랍이 화면 2/3.
- **미채색 한 덩어리**: 중앙 **돌하우스 단면 + 그것이 놓인 서랍 안 바닥판**, 3.5pt, 안쪽 12~18구역.
- **채색**: 서랍 나무·러그·책장·찻잔·아치 창틀(틴트).
- **팔레트**: `#D9A86C` `#C98B7A` `#9FB3A0` + 크림 `#F7F0E4`

```text
Illustrated book cover art, warm muted watercolour over one even ink line drawing on cream paper, a single scene filling the frame, no text.

SCENE — the inside of a half-open wooden tea-caddy drawer turned into a tiny room: a small arched window, a round braided rug, a low bookshelf with three books, a teacup on a saucer. The drawer box fills two thirds of the frame, seen at a three-quarter angle from slightly above.

PALETTE — warm muted #D9A86C, dusty rose #C98B7A, sage #9FB3A0 and cream #F7F0E4. Keep overall saturation low (0.23-0.36), soft hand-painted feel with visible paper grain.

UNPAINTED ISLAND — exactly one connected area is left unpainted: the dollhouse cross-section in the centre together with the drawer's inner floor board it stands on (about 18% of the visible scene, short side at least 1.2 in). Inside it the same ink lines continue at the same weight and the cream paper shows through, as if the artist has not reached it yet. Nothing else in the picture is left unpainted.

BELONGS TO THE ROOM — the unpainted island reads as part of the same drawing, only not yet coloured: same line weight as everything around it, a soft grey contact shadow where it meets the painted floor, and the painted edge of the rug overlapping its outline once. No white halo, no heavier outline, no cut-out or sticker edge, no drop shadow around it.

BOUNDARY — colour stops only at real edges and silhouettes in the scene. No straight or diagonal split, no brush edge, no fading or airbrushed transition.

NEVER WHITE ELSEWHERE — paint every other window frame, cup, tile and highlight in warm parchment #EAE0CC or a palette tone. Cream-white appears only in the unpainted island.

FRAME — portrait about 3:4. The top quarter is covered by a printed signboard: keep it plain and light, nothing darker than L 35, and put no detail there. In the bottom 0.9 inch only warm wood and cream — no terracotta, rust, orange or brick red above 0.45 saturation (hue 5-25°).

No text, no lettering, no logo, no border, no frame, no collage, no photorealism, no harsh black shadows, no neon colours, no dense repeating pattern.
```

---

## Lv.2 《The Weekend Workshop》

- **장면**: 햇살 드는 목조 차고 — 왼쪽 클래식 로드스터 앞부분, 오른쪽 바이스·페그보드 작업대. 사람 없음.
- **미채색 한 덩어리**: 작업대 위 **공구가 들어 있는** 열린 공구 상자 + 작업대 상판 띠, 2.0pt, 공구선 6~10개(빈 상자 금지).
- **채색**: 로드스터·바이스·페그보드·목재·호스.
- **팔레트**: `#8A5A3B` `#C9A23F` `#7A7B4E` + 크림 `#F7F0E4`

```text
Illustrated book cover art, warm muted watercolour over one even ink line drawing on cream paper, a single scene filling the frame, no text.

SCENE — a sunlit wooden garage: on the left the front half of a classic roadster (round headlight, chrome bumper, curved fender), on the right a workbench with a bench vise and a pegboard of hand tools, sawdust and warm light on the boards. No people.

PALETTE — walnut #8A5A3B, brass #C9A23F, olive #7A7B4E and cream #F7F0E4. Keep overall saturation low (0.23-0.36), warm afternoon light, soft hand-painted feel with paper grain.

UNPAINTED ISLAND — exactly one connected area is left unpainted: an open metal tool box on the workbench, with six to ten hand tools drawn inside it in the same line, together with the strip of bench top it rests on (about 18% of the visible scene, short side at least 1.2 in). Inside it the same ink lines continue at the same weight and the cream paper shows through. Nothing else in the picture is left unpainted; the box is not empty.

BELONGS TO THE ROOM — same line weight as everything around it, a soft grey contact shadow where it meets the painted bench, and one painted tool or bench edge overlapping its outline. No white halo, no heavier outline, no cut-out or sticker edge, no drop shadow around it.

BOUNDARY — colour stops only at real edges and silhouettes in the scene. No straight or diagonal split, no brush edge, no fading or airbrushed transition.

NEVER WHITE ELSEWHERE — paint every other glass, metal highlight, cup, board and shelf in warm parchment #EAE0CC or a palette tone. Cream-white appears only in the unpainted island.

FRAME — portrait about 3:4. The top quarter is covered by a printed signboard: keep it plain and light, nothing darker than L 35, and put no detail there. In the bottom 0.9 inch only wood, brass and cream — no blue-grey or slate (hue 195-225°).

No text, no lettering, no logo, no border, no frame, no collage, no photorealism, no harsh black shadows, no neon colours, no dense repeating pattern.
```

---

## Lv.3 《Fine Line Sanctuary》 · 부제 《Sunlit Greenhouse Coloring Book》

- **장면**: 아치형 빅토리안 유리온실의 분갈이대 — 철제 유리창살, 덩굴, 물뿌리개와 토분, 바닥은 `#C9B79C` 돌타일.
- **미채색 한 덩어리**: 분갈이대 위 **유리 테라리움 + 상판 띠 + 맞닿은 토분 1개**, 1.2pt 연속선, 안쪽 24~32구역.
- **채색**: 유리창살(필수)·덩굴·물뿌리개·돌타일.
- **팔레트**: `#F2D98A` `#8DB27A` `#C9B79C` + 크림 `#F7F0E4`

```text
Illustrated book cover art, warm muted watercolour over one even ink line drawing on cream paper, a single scene filling the frame, no text.

SCENE — a repotting bench inside a Victorian arched glasshouse: fine iron glazing bars, climbing vines, a watering can and clay pots on the bench, sunlight falling in panes across a stone-tiled floor in #C9B79C. No people.

PALETTE — soft gold #F2D98A, leaf green #8DB27A, warm stone #C9B79C and cream #F7F0E4. Keep overall saturation low (0.23-0.36), airy and luminous, soft hand-painted feel with paper grain.

UNPAINTED ISLAND — exactly one connected area is left unpainted: the glass terrarium in the centre, the strip of bench top it sits on and one clay pot touching it, drawn with the same fine continuous line (about 18% of the visible scene, short side at least 1.2 in). Inside it the same ink lines continue at the same weight and the cream paper shows through. Nothing else in the picture is left unpainted.

BELONGS TO THE ROOM — the terrarium's outline must stay the same weight as the glazing bars and the vines: no heavier line, no white halo, no cut-out or sticker edge, no drop shadow. Ground it with a soft grey contact shadow on the bench and let one painted vine cross its rim.

BOUNDARY — colour stops only at real edges and silhouettes in the scene. No straight or diagonal split, no brush edge, no fading or airbrushed transition.

NEVER WHITE ELSEWHERE — paint every glazing bar, pot, watering can, tile and highlight in warm parchment #EAE0CC or a palette tone; the glass roof is painted, not white. Cream-white appears only in the unpainted island.

FRAME — portrait about 3:4. The top quarter is covered by a printed signboard: keep it plain and light, nothing darker than L 35, and put no detail there. In the bottom 0.9 inch only warm stone, soft gold and cream — no deep chlorophyll green (hue 90-140°).

No text, no lettering, no logo, no border, no frame, no collage, no photorealism, no harsh black shadows, no neon colours, no dense repeating pattern.
```

---

## 뽑은 뒤에 할 일 (게이트 → 표지 렌더)

```bash
# 1) 게이트 — 미채색 한 덩어리·18%·짧은 변·채도·금지색을 자동 검사 (통과해야 다음으로)
python3 scripts/inspect_cover_art.py --level 1 --art art-lv1.png --thumb out/lv1-120.png
python3 scripts/inspect_cover_art.py --level 2 --art art-lv2.png --thumb out/lv2-120.png
python3 scripts/inspect_cover_art.py --level 3 --art art-lv3.png --thumb out/lv3-120.png

# 2) 통과한 삽화로 실제 표지 (300dpi PDF + PNG)
python3 scripts/build_cover.py --level 3 --art art-lv3.png --out output/cover-lv3.pdf --png output/cover-lv3.png

# 3) 3권 목업 시트
python3 scripts/build_mockup_sheet.py --art-dir <폴더> --out samples/2026-12-05-family-look-v2/family-look-3books-v3.png
```

게이트 항목과 기준은 `scripts/inspect_cover_art.py` 상단 주석과 §1 표에 있다. 실패하면 **프롬프트를 고치지 말고 그 문장을 그대로 둔 채 재생성**한다(모델이 문장을 안 따른 것인지, 문장이 틀린 것인지는 3회 뒤에 판단 — 클로드 전환 조건).

## 확인한 것 / 확인 필요

- `[확인]` 보이는 삽화 높이 = `trim_h − 간판 − 띠` (Lv.1 5.40in · Lv.2·3 7.98in). `build_cover.py` 의 `metrics()` 값과 같다.
- `[확인]` 미채색 18%의 120px 크기(41×41 / 49×49px), 1pt = 0.196px 계산.
- `[확인]` 28권 실측에서 액자형 0권·전체 채색 26권(육안 판독, `2026-12-05-mungchi-amazon-cover-120px-measurement.md`).
- `확인 필요` 생성기가 "18%"·"한 덩어리"를 실제로 지키는지 — 첫 생성 뒤 `inspect_cover_art.py` 수치로만 판정한다. 4대장 모두 "실측 전 추정"이라고 밝혔다.
- `확인 필요` 회장 승인 — 색 안 칠한 면이 표지의 18%(앞표지 전체로는 Lv.1 11.4%·Lv.2·3 13.0%) 생긴다.
- `해소(2026-12-05)` 그록 지적: 세 권 부제에 `Coloring Book`을 넣었다 — Lv.1 `Bold & Easy Miniature Rooms Coloring Book` · Lv.2 `Classic Cars, Tool Sheds & Cabin Coloring Book for Men` · Lv.3 `Sunlit Greenhouse Coloring Book`.

---

## 생성 기록 (2026-12-05 15:05~15:20 KST · ChatGPT 웹)

- **경로**: `chatgpt.com` 로그인 세션(용민 님 구독)의 이미지 생성 — 유료 API 크레딧 사용 없음.
- **모델**: 채팅 추론 'Medium' · 이미지 도구(UI에 모델명 미표기).
- **시도**: Lv.1 2회 · Lv.2 3회 · Lv.3 3회. 첫 생성은 세 권 모두 "미채색 섬"을 무시하고 전부 채색했고, 회차마다 **v3 문장은 그대로 두고**(§0 "프롬프트를 고치지 말고 재생성" 규칙) "같은 장면에서 이 세 가지만" 식으로 보강했다.

| 권 | 통과까지 | 걸린 것 → 처방 |
| --- | --- | --- |
| Lv.1 | 2회 | 전부 채색 → "서랍 안의 작은 방(벽·바닥)만 채색하지 않는다"로 대상 지정 · 채도 0.41 → 0.30 지시 |
| Lv.2 | 2회 | 공구함이 보이는 삽화의 4.6%(너무 작음) → 카메라를 작업대에 붙이고 상자를 "화면의 1/5"로 |
| Lv.3 | 3회 | 1차 테라리움 7.5%(작음) → 크게 · 2차는 넓지만 조각 11개 → "화분이 테라리움에 닿고, 덩굴은 뒤로" |

**종이 흰점 보정** — 생성물의 종이가 `#F5E2C9` 부근(채도 0.18)으로 나와 미채색 면이 "빛바랜 종이"로 보이고 검수기의 종이 판정(채도 ≤0.12)에도 걸렸다. 그림 위 12% 빈 종이의 중앙값을 `#F8F5EE`로 맞추는 채널 게인 + HSV 채도 목표 보정을 한 번 걸었다(권별 목표 0.215~0.25). 사진의 화이트밸런스와 같은 보정이고 그림 안의 상대 색은 유지된다.

| 권 | 미채색 면적 | 5%↑ 성분 | 큰 성분 짧은 변 | 채도 | 하단 금지색 | 상단 어두움 | 판정 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Lv.1 | **17.0%** | **1** | 4.08in | 0.256 | 1.26% | 0.0% | ✅ |
| Lv.2 | **28.3%** | **1** | 4.73in | 0.303 | 0.0% | 0.0% | ✅ |
| Lv.3 | **24.3%** | **1** | 6.56in | 0.302 | 0.0% | 0.0% | ✅ |

- 산출물: `samples/2026-12-05-family-look-v2/v3/art-lv{1,2,3}.png`(정규화본) · `family-look-3books-v2-realart.png`(3권 시트) · 표지 PDF/PNG는 `output/v3-covers/`(gitignore).
- 검수기 자체에서 두 가지를 고쳤다(PR #58): 금지색 게이트가 **V를 색상으로** 읽던 버그, 섬 **안쪽 먹선**이 연결 성분을 칸 수만큼 쪼개던 문제(마스크를 2px 닫아서 셈).
