---
date: 2026-12-05
agent: mungchi
topic: 시범 3권 앞표지 삽화 생성 프롬프트 — 패밀리룩 v2 간판·풀블리드 제약 3줄 포함
status: decided
sources:
  - docs/04-decisions/2026-12-05-warm-page-press-family-look-v2.md §4·§5 (권별 장면·팔레트·금지색)
  - scripts/build_cover.py (삽화가 들어가는 창의 비율·여백)
---

## 결론 (3줄 이내)

1. 앞표지 삽화는 **`scripts/build_cover.py --art` 에 그대로 들어가는 그림**이다. 창은 앞표지 위 도련부터 하단 띠 위까지(8.5×11에서 **8.625 × 7.98in**, 비율 약 **1.08:1**)이고, 위쪽 **2.60in는 잉크 간판이 덮는다**.
2. 그래서 삽화 프롬프트에는 도안 프롬프트에 없는 **3줄 제약**이 반드시 들어간다 — ① **하단 0.9in 금지색**(레벨 띠와 붙는 구간) ② **최상단 0.4in 어두운 색 금지**(간판과 경계가 사라짐) ③ **중앙 주인공은 순백 선화 1개**.
3. 팔레트는 권별 3색으로 묶고 **채도를 낮춘다** — 아마존 상위 28권 120px 채도 중앙값이 0.324인데, 우리 v1 삽화를 그대로 쓴 목업은 0.50~0.58이었다(§8의 미해결 항목).

## 공통 규칙 (3권 모두)

| # | 규칙 | 수치 | 왜 |
| --- | --- | --- | --- |
| 1 | **하단 0.9in 금지색** | Lv.1 색상 5~25°·채도 0.45 초과 / Lv.2 색상 195~225° / Lv.3 색상 90~140°(진한 엽록). 하단은 권별 지정 색(아래 표)만 | 삽화가 띠까지 이어져 띠 색과 붙으면 120px에서 띠가 사라진다 |
| 2 | **최상단 0.4in 어두운 색 금지** | 명도(L) 35 미만 금지 — 크림·중간 톤만 | 그 구간은 잉크 간판이 덮는다. 어두우면 간판과 삽화 경계가 없다 |
| 3 | **중앙 주인공 = 순백 선화 1개** | 미채색 흰 선화, 권별 선 굵기(3.5 / 2.0 / 1.2pt). 다른 흰 오브제 금지 | 120px에서 "무엇을 칠하는 책인지"를 말하는 유일한 요소 |
| 4 | 비율 | 8.625 × 7.98in(≈1.08:1) 크롭에 견디게 — **주인공은 가운데 60% 안에** | `build_cover.py` 가 채워 자른다(위 35% 기준) |
| 5 | 팔레트 | 권별 3색 + 크림. **채도는 0.23~0.38** | 상위 28권 코지 계열 범위 |
| 6 | 금지 | 글자·로고·테두리·액자·사진 같은 사실감·과한 패턴 | 표지 위에 조판 글자가 올라간다 |

---

## Lv.1 《Rooms in Little Things》

- **장면**: 반쯤 열린 나무 찻통 서랍의 단면 속 작은 방 — 창, 러그, 책장, 찻잔. 서랍이 화면 2/3를 차지한다.
- **주인공(순백 선화)**: 중앙의 **돌하우스 단면**, 3.5pt 선.
- **팔레트**: `#D9A86C` `#C98B7A` `#9FB3A0` + 크림 `#F7F0E4`
- **하단 0.9in**: 따뜻한 나무·크림만. **테라코타 계열(색상 5~25°·채도 0.45 초과) 금지** — 띠가 `#AE5134`다.

```text
Illustrated book cover art, warm muted watercolor and colored-pencil texture, one scene filling the frame, no text.

SCENE — the inside of a half-open wooden tea-caddy drawer, turned into a tiny room: a small arched window, a round braided rug, a low bookshelf with three books, a teacup on a saucer. The drawer box fills two thirds of the frame, seen at a three-quarter angle from slightly above.

HERO — in the centre, one unpainted pure-white line drawing of a dollhouse cross-section (3.5 pt outlines, no color inside). It is the only pure-white object; nothing else in the picture is white line art.

PALETTE — warm muted #D9A86C, dusty rose #C98B7A, sage #9FB3A0 and cream #F7F0E4. Keep saturation low (0.23–0.38). Soft, cozy, hand-painted feel with visible paper grain.

BOTTOM 0.9 INCH — only warm wood and cream there. No terracotta, no rust, no orange or brick red in the bottom 0.9 inch of the image (hue 5–25° above 0.45 saturation is forbidden); a colored band is printed over that strip later.

TOP 0.4 INCH — keep it light: nothing darker than L=35 in the top 0.4 inch, only cream and mid tones, because a dark band is printed over it later.

COMPOSITION — the hero object sits inside the middle 60% of the frame; leave the outer edges simple so the picture can be cropped by 8% on every side.

No text, no lettering, no logo, no border, no frame, no collage, no photorealism, no harsh black shadows, no neon colors, no dense repeating pattern.
```

---

## Lv.2 《The Weekend Workshop》

- **장면**: 햇살 드는 목조 차고 — 왼쪽 클래식 로드스터 앞부분, 오른쪽 바이스·페그보드 작업대.
- **주인공(순백 선화)**: 작업대 위 **공구 상자**, 2.0pt 선.
- **팔레트**: `#8A5A3B` `#C9A23F` `#7A7B4E` + 크림 `#F7F0E4`
- **하단 0.9in**: 나무·황동만. **색상 195~225°(청회색·슬레이트) 금지** — 띠가 `#31536F`다.

```text
Illustrated book cover art, warm muted watercolor and colored-pencil texture, one scene filling the frame, no text.

SCENE — a sunlit wooden garage: on the left the front half of a classic roadster (round headlight, chrome bumper, curved fender), on the right a workbench with a bench vise and a pegboard of hand tools, sawdust and warm light on the boards. People are not shown.

HERO — on the workbench, one unpainted pure-white line drawing of an open metal tool box (2.0 pt outlines, empty interior). It is the only pure-white object; nothing else is white line art.

PALETTE — walnut #8A5A3B, brass #C9A23F, olive #7A7B4E and cream #F7F0E4. Keep saturation low (0.23–0.38). Warm afternoon light, soft hand-painted feel with paper grain.

BOTTOM 0.9 INCH — only wood, brass and cream there. No blue-grey or slate (hue 195–225° is forbidden) in the bottom 0.9 inch of the image; a colored band is printed over that strip later.

TOP 0.4 INCH — keep it light: nothing darker than L=35 in the top 0.4 inch, only cream and mid tones, because a dark band is printed over it later.

COMPOSITION — the hero object sits inside the middle 60% of the frame; keep the outer edges simple so the picture can be cropped by 8% on every side.

No text, no lettering, no logo, no border, no frame, no collage, no photorealism, no harsh black shadows, no neon colors, no dense repeating pattern.
```

---

## Lv.3 《Fine Line Sanctuary》 · 부제 《Sunlit Greenhouse》

- **장면**: 아치형 빅토리안 유리온실의 분갈이대 — 유리창살, 덩굴, 물뿌리개, 바닥은 돌타일 `#C9B79C`.
- **주인공(순백 선화)**: 중앙의 **유리 테라리움**, 1.2pt 선.
- **팔레트**: `#F2D98A` `#8DB27A` `#C9B79C` + 크림 `#F7F0E4`
- **하단 0.9in**: **색상 90~140°(진한 엽록) 금지** — 띠가 `#53734A`다. 바닥을 `#C9B79C` 돌타일로 고정해 띠와 분리한다.

```text
Illustrated book cover art, warm muted watercolor and colored-pencil texture, one scene filling the frame, no text.

SCENE — a repotting bench inside a Victorian arched glasshouse: iron glazing bars, climbing vines, watering can and clay pots on the bench, sunlight falling in panes across a stone-tiled floor in #C9B79C. People are not shown.

HERO — in the centre of the bench, one unpainted pure-white line drawing of a glass terrarium (1.2 pt outlines, fine but continuous). It is the only pure-white object; nothing else is white line art.

PALETTE — soft gold #F2D98A, leaf green #8DB27A, warm stone #C9B79C and cream #F7F0E4. Keep saturation low (0.23–0.38). Airy, luminous, hand-painted feel with paper grain.

BOTTOM 0.9 INCH — only warm stone, soft gold and cream there. No deep chlorophyll green (hue 90–140° is forbidden) in the bottom 0.9 inch of the image; a colored band is printed over that strip later.

TOP 0.4 INCH — keep it light: nothing darker than L=35 in the top 0.4 inch, only cream and mid tones, because a dark band is printed over it later.

COMPOSITION — the hero object sits inside the middle 60% of the frame; keep the outer edges simple so the picture can be cropped by 8% on every side.

No text, no lettering, no logo, no border, no frame, no collage, no photorealism, no harsh black shadows, no neon colors, no dense repeating pattern.
```

---

## 뽑은 뒤에 할 일

```bash
# 1) 세 장을 art-lv1.png · art-lv2.png · art-lv3.png 로 저장한 뒤
python3 scripts/build_cover.py --level 3 --art art-lv3.png --out output/cover-lv3.pdf --png output/cover-lv3.png
# 2) 3권 목업 시트
python3 scripts/build_mockup_sheet.py --art-dir <폴더> --out samples/2026-12-05-family-look-v2/family-look-3books-v2-final.png
```

- 120px 썸네일에서 다시 재는 항목: **채도 0.23~0.38** · 지배어 14.9px(코드가 보장) · 하단 띠 3.8/4.9%.
- 삽화가 간판에 덮이는 위 2.60in(11in 기준)에 중요한 요소를 두지 않았는지 눈으로 확인한다 — 프롬프트의 규칙 2가 이걸 막는다.

## 확인한 것 / 확인 필요

- `[확인]` 창의 비율(8.625 × 7.98in)은 `build_cover.py` 의 8.5×11 · 띠 0.42in · 도련 0.125in에서 계산한 값이다.
- `[확인]` 권별 팔레트 hex·금지 색상 범위·주인공 선 굵기는 패밀리룩 v2 §4·§5 표 그대로다.
- `확인 필요` 생성 모델이 hex와 색상각(hue) 조건을 실제로 따르는지 — 첫 생성 뒤 `work/family-look-v2/analyze_covers.py` 의 채도 계측으로 확인한다.
- `확인 필요` 순백 선화 주인공이 다른 흰 요소와 섞이지 않는지 — v1 삽화에서 흰 창틀이 이 문제를 일으켰다.
