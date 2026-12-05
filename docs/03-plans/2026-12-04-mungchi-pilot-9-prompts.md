---
date: 2026-12-05
agent: mungchi
topic: 시범 3권 9장(001~003) 생성용 완성 프롬프트 — 구역 수·흰 폭 단순화판
status: decided
sources:
  - docs/04-decisions/2026-12-04-pilot-3books-lv1-2-3-spec.md (레벨별 구역·선 굵기·흰 폭 기준)
  - docs/05-reviews/2026-12-05-mungchi-upscale-300-600dpi-test.md (후처리로 구역을 줄이면 디테일이 붕괴한 실측)
  - docs/03-plans/kdp-healing-pilot-scenes-2026-12-04.csv (장면표 140행)
  - docs/04-decisions/2026-12-05-warm-page-press-family-look-v2.md (제목·부제 확정)
---

## 결론 (3줄 이내)

1. 업스케일 테스트에서 **구역 수·흰 통로는 후처리로 못 만든다**는 것이 확인됐다(선을 깎으면 잎 톱니·리벳이 뭉개짐). 그래서 **프롬프트가 구역 수를 직접 정하게** 다시 썼다 — 지시문을 줄이고, 숫자 하나에 행동 규칙 하나를 붙였다.
2. 새 프롬프트는 9줄 구조다: `SCENE / OBJECTS / VIEW / AREAS / SPACE / LINES / OUTPUT / NO`. 2026-12-04판의 긴 문단(한 덩어리 8문장)을 같은 정보량으로 절반 길이로 줄였다.
3. **AREAS가 첫 번째 규칙**이다 — "about 45 areas" + "오브젝트마다 3~4개 큰 형태만" + "세기 전에 늘리지 말고 합쳐라". 검수기 P13(구역 수)·P11(최소 구역)·P12(최소 흰 폭)은 이 문장에만 걸려 있다.

## 쓰는 법

1. 프롬프트 블록 전체를 한 번에 복사해 붙여넣는다(레벨 상수·캔버스·NO 줄 포함).
2. 네이티브 캔버스가 안 되는 모델이면 가장 큰 해상도로 뽑고, 300dpi 미만이면 다시 뽑는다(P05). 비율이 2% 넘게 다르면 늘리지 말고 흰 여백만 덧대 맞춘다.
3. 결과가 회색 음영·유색이면 버리고 다시 뽑는다(P09).
4. 파일명 `00N-<슬러그>.png` → `samples/pilot/lv{1,2,3}/` 에 저장, `python scripts/inspect_samples.py` 로 판정.
5. **REGEN 판정이 나오면 프롬프트의 `AREAS` 숫자만 ±10% 안에서 만지지 말고 그대로 다시 뽑는다.** 같은 프롬프트로 3~4회 안에 안 되면 장면 교체가 맞다(§8-5).

## 공통 `NO` 줄

```text
No text, no letters, no numerals, no signature, no logo, no watermark, no frame, no border, no crop marks, no perforation, no panels, no collage, no photorealism, no gray, no shading, no gradient.
```

> 프레임·글자는 "그려 달라"가 아니라 **그리지 말라**는 조건이다. 테두리에 잉크가 닿으면 `inspect_samples.py` 의 `frame` 검사가 잡는다.

---

## Lv.1 《Rooms in Little Things》 — 3.5/2.5pt · 40~50구역 · 3mm 마커 · 15~30분

판형 8.5×8.5in · 88쪽 · 도안 40장 · 캔버스 **2250 × 2325 px**(7.5×7.75in @300dpi, 30:31).

### 001 · Morning Espresso Bar Corner
**오브젝트**: 에스프레소 머신, 머그컵 2개, 원두통, 나무 카운터 · **구도**: 정면 아이레벨, 카운터 3/4 크롭 · **목표**: 40구역

```text
Adult coloring book page, black line art on white. One scene only.

SCENE — Morning Espresso Bar Corner, a cozy café corner.
OBJECTS — one espresso machine, two ceramic mugs, one coffee bean jar with a lid, a wooden counter top. Twelve objects or fewer in total.
VIEW — front eye-level, counter cropped at a three-quarter angle, espresso machine centered, mugs and bean jar overlapping beside it.

AREAS — about 45 colorable areas (40–50). This is the main rule: give each object only 3 or 4 large shapes. Before you finish, count the areas — if there are too many, merge two shapes into one; never add lines to fill space. No texture, no pattern, no hatching inside a shape.

SPACE — at least 5 mm (59 px at 300 dpi) of white between neighbouring lines, and no colorable area smaller than 36 mm² (about 12 × 12 mm).
LINES — outer outlines 3.5 pt, inner lines 2.5 pt, never thinner than 0.8 pt. Every area closed by one continuous clean outline.
OUTPUT — exactly 2250 × 2325 px (7.5 × 7.75 in at 300 dpi), pure black on pure white. Keep every intended area inside the canvas.

No text, no letters, no numerals, no signature, no logo, no watermark, no frame, no border, no crop marks, no perforation, no panels, no collage, no photorealism, no gray, no shading, no gradient.
```

### 002 · Sunny Window Reading Nook
**오브젝트**: 아치 창문, 벤치 쿠션, 체크 담요, 열린 책 · **구도**: 정면 아이레벨, 창가 좌석 중앙 · **목표**: 41구역

```text
Adult coloring book page, black line art on white. One scene only.

SCENE — Sunny Window Reading Nook, a window seat in a quiet room.
OBJECTS — an open arched window with a simple sash, a cushioned window bench, a folded checkered blanket, an open book on the cushion. Twelve objects or fewer in total.
VIEW — front eye-level, the window arch centered and fully inside the canvas, the bench across the lower third, book and blanket overlapping on the seat.

AREAS — about 41 colorable areas (40–50). This is the main rule: give each object only 3 or 4 large shapes. Before you finish, count the areas — if there are too many, merge two shapes into one; never add lines to fill space. No texture, no pattern, no hatching inside a shape.

SPACE — at least 5 mm (59 px at 300 dpi) of white between neighbouring lines, and no colorable area smaller than 36 mm² (about 12 × 12 mm).
LINES — outer outlines 3.5 pt, inner lines 2.5 pt, never thinner than 0.8 pt. Every area closed by one continuous clean outline.
OUTPUT — exactly 2250 × 2325 px (7.5 × 7.75 in at 300 dpi), pure black on pure white. Keep every intended area inside the canvas.

No text, no letters, no numerals, no signature, no logo, no watermark, no frame, no border, no crop marks, no perforation, no panels, no collage, no photorealism, no gray, no shading, no gradient.
```

### 003 · Sleeping Cat on Armchair
**오브젝트**: 둥근 암체어, 몸을 만 고양이, 니트 담요, 사이드 테이블 · **구도**: 사선 3/4 뷰, 의자 클로즈업 · **목표**: 40구역

```text
Adult coloring book page, black line art on white. One scene only.

SCENE — Sleeping Cat on Armchair, a corner of a warm living room.
OBJECTS — one round armchair with soft rolled arms, a curled sleeping cat on the seat, a chunky knit blanket over one arm, a small round side table with a mug. Twelve objects or fewer in total.
VIEW — diagonal three-quarter view, the armchair filling the centre as a close-up, the cat curled in the seat, the side table partly cropped at the lower right.

AREAS — about 40 colorable areas (40–50). This is the main rule: give each object only 3 or 4 large shapes. Before you finish, count the areas — if there are too many, merge two shapes into one; never add lines to fill space. No texture, no pattern, no hatching inside a shape.

SPACE — at least 5 mm (59 px at 300 dpi) of white between neighbouring lines, and no colorable area smaller than 36 mm² (about 12 × 12 mm).
LINES — outer outlines 3.5 pt, inner lines 2.5 pt, never thinner than 0.8 pt. Every area closed by one continuous clean outline.
OUTPUT — exactly 2250 × 2325 px (7.5 × 7.75 in at 300 dpi), pure black on pure white. Keep every intended area inside the canvas.

No text, no letters, no numerals, no signature, no logo, no watermark, no frame, no border, no crop marks, no perforation, no panels, no collage, no photorealism, no gray, no shading, no gradient.
```

---

## Lv.2 《The Weekend Workshop》 — 2.0/1.5pt · 99~121구역 · 마커+색연필 · 60~90분

판형 8.5×11in · 108쪽 · 도안 50장 · 캔버스 **2250 × 3075 px**(7.5×10.25in @300dpi, 30:41).

> 장면은 **차고·공구·클래식카·낚시·캠핑** 계열이다. 공구 단독 클로즈업은 아마존에서 죽은 칸(《Carpenter's Tools》 BSR #784k)이므로 반드시 **방(차고)** 안에 놓는다.
>
> **주의 — 아래 001~003은 새 주제에 맞춘 가안이다.** 장면표 CSV(`kdp-healing-pilot-scenes-2026-12-04.csv`)의 Lv.2 50행은 아직 옛 테라리움 주제다. 50장 장면표를 새로 쓸 때 이 3개를 001~003으로 확정한다.

### 001 · Classic Motor Oil Change
**오브젝트**: 클래식 로드스터 앞부분, 오일 팬, 깔때기, 공구 트레이 · **구도**: 낮은 3/4 뷰, 앞바퀴와 범퍼 크롭 · **목표**: 100구역

```text
Adult coloring book page, black line art on white. One scene only.

SCENE — Classic Motor Oil Change in a home garage.
OBJECTS — the front end of a classic roadster (headlight, fender, bumper), a drip tray under the sump plug, a funnel, a shallow tool tray with three wrenches. Twenty-five objects or fewer in total.
VIEW — low three-quarter view, the car's front wheel and bumper cropped by the canvas edge, the tray and funnel on the floor in the lower third.

AREAS — about 101 colorable areas (99–121). Give each object 4 or 5 distinct shapes; separate overlapping parts with a clear white gap. Before you finish, count the areas — merge shapes rather than adding lines. No hatching, no texture, no pattern inside a shape.

SPACE — at least 4 mm (47 px at 300 dpi) of white between neighbouring lines, and no colorable area smaller than 24 mm².
LINES — outer outlines 2.0 pt, inner lines 1.5 pt, never thinner than 0.8 pt. Every area closed by one continuous clean outline.
OUTPUT — exactly 2250 × 3075 px (7.5 × 10.25 in at 300 dpi), pure black on pure white. Keep every intended area inside the canvas.

No text, no letters, no numerals, no signature, no logo, no watermark, no frame, no border, no crop marks, no perforation, no panels, no collage, no photorealism, no gray, no shading, no gradient.
```

### 002 · Pegboard Hand Tool Wall
**오브젝트**: 페그보드 패널, 걸린 망치·드라이버·펜치, 멀티미터, 작업대 모서리 · **구도**: 정면 아이레벨, 패널이 화면 대부분 · **목표**: 102구역

```text
Adult coloring book page, black line art on white. One scene only.

SCENE — Pegboard Hand Tool Wall above a workbench.
OBJECTS — a pegboard panel with a wooden frame, a hammer, four screwdrivers in a row, pliers and a hand saw hanging on hooks, a multimeter, the near edge of the workbench. Twenty-five objects or fewer in total.
VIEW — straight-on eye level, the pegboard filling most of the canvas, tools hanging in a loose row with clear gaps, workbench edge along the bottom.

AREAS — about 102 colorable areas (99–121). Give each object 4 or 5 distinct shapes; separate overlapping parts with a clear white gap. Before you finish, count the areas — merge shapes rather than adding lines. No hatching, no texture, no pattern inside a shape.

SPACE — at least 4 mm (47 px at 300 dpi) of white between neighbouring lines, and no colorable area smaller than 24 mm².
LINES — outer outlines 2.0 pt, inner lines 1.5 pt, never thinner than 0.8 pt. Every area closed by one continuous clean outline.
OUTPUT — exactly 2250 × 3075 px (7.5 × 10.25 in at 300 dpi), pure black on pure white. Keep every intended area inside the canvas.

No text, no letters, no numerals, no signature, no logo, no watermark, no frame, no border, no crop marks, no perforation, no panels, no collage, no photorealism, no gray, no shading, no gradient.
```

### 003 · Tackle Box on the Dock
**오브젝트**: 열린 태클박스, 루어 3개, 릴, 낚싯대 손잡이, 부두 판자 · **구도**: 위에서 45°, 박스 단면이 중앙 · **목표**: 101구역

```text
Adult coloring book page, black line art on white. One scene only.

SCENE — Tackle Box on the Dock at a quiet lake.
OBJECTS — an open tackle box with two visible trays, three fishing lures, a reel, the cork handle of a rod, dock planks and a rope cleat. Twenty-five objects or fewer in total.
VIEW — high three-quarter view from about 45 degrees, the open box centered with its trays fanned out, dock planks running under it, the rope cleat cropped at one edge.

AREAS — about 101 colorable areas (99–121). Give each object 4 or 5 distinct shapes; separate overlapping parts with a clear white gap. Before you finish, count the areas — merge shapes rather than adding lines. No hatching, no texture, no pattern inside a shape.

SPACE — at least 4 mm (47 px at 300 dpi) of white between neighbouring lines, and no colorable area smaller than 24 mm².
LINES — outer outlines 2.0 pt, inner lines 1.5 pt, never thinner than 0.8 pt. Every area closed by one continuous clean outline.
OUTPUT — exactly 2250 × 3075 px (7.5 × 10.25 in at 300 dpi), pure black on pure white. Keep every intended area inside the canvas.

No text, no letters, no numerals, no signature, no logo, no watermark, no frame, no border, no crop marks, no perforation, no panels, no collage, no photorealism, no gray, no shading, no gradient.
```

---

## Lv.3 《Fine Line Sanctuary》 — 부제 《Sunlit Greenhouse》 · 1.2/0.9pt · 198~242구역 · 600dpi · 색연필 · 100~180분

판형 8.5×11in · 108쪽 · 도안 50장 · 캔버스 **4500 × 6150 px**(7.5×10.25in @600dpi, 30:41).

> Lv.3은 **600dpi 네이티브**가 필요하다. 2250×3075로만 나오는 모델이면 이 3장은 보류하고 2K 업스케일을 쓰지 않는다(P05). 건축은 **창·문·난간·바닥 타일 크롭까지**만.

### 001 · Wrought Iron Conservatory Door Crop
**오브젝트**: 주철 아치문 상단 스크롤, 유리 패널 격자, 문틈 덩굴 잎, 황동 리벳 · **구도**: 정면 클로즈업 · **목표**: 215구역

```text
Adult coloring book page, black line art on white. One scene only.

SCENE — Wrought Iron Conservatory Door Crop.
OBJECTS — the upper scrollwork of a cast-iron arched door, the grid of small glass panels behind it, trailing vine leaves pressing through the door gap, brass rivets along the iron frame. Forty-five objects or fewer in total.
VIEW — straight-on close-up of the door's upper half only, symmetric scroll curves crossing the glass grid, vine leaves breaking the symmetry in one corner.

AREAS — about 215 colorable areas (198–242). Give each object 4 to 6 shapes, and split each leaf into its natural cells along the veins while keeping the inside of each cell open. Before you finish, count the areas — merge shapes rather than adding lines. No hatching, no stippling, no dense filigree.

SPACE — at least 2.3 mm (54 px at 600 dpi) of white between neighbouring lines, and no colorable area smaller than 9 mm².
LINES — outer outlines 1.2 pt, inner lines 0.9 pt, never thinner than 0.8 pt. Every area closed by one continuous clean outline.
ARCHITECTURE — only a cropped window, door, railing or floor tile. Never a whole building, a receding facade or a city view.
OUTPUT — exactly 4500 × 6150 px (7.5 × 10.25 in at 600 dpi), pure black on pure white. Keep every intended area inside the canvas.

No text, no letters, no numerals, no signature, no logo, no watermark, no frame, no border, no crop marks, no perforation, no panels, no collage, no photorealism, no gray, no shading, no gradient.
```

### 002 · Monstera Leaf Vein Macro Study
**오브젝트**: 몬스테라 대형 잎, 주맥·측맥 갈라짐, 물방울, 뒤편 기근 · **구도**: 정면 매크로 크롭 · **목표**: 205구역

```text
Adult coloring book page, black line art on white. One scene only.

SCENE — Monstera Leaf Vein Macro Study inside a greenhouse.
OBJECTS — one large monstera leaf, its midrib and splitting side veins, a few water droplets on the surface, aerial roots curling behind the leaf. Forty-five objects or fewer in total.
VIEW — front macro crop where the leaf fills the canvas, veins dividing the blade into irregular compartments, droplets as small closed shapes, roots at one edge only.

AREAS — about 205 colorable areas (198–242). Give each object 4 to 6 shapes, and split each leaf into its natural cells along the veins while keeping the inside of each cell open. Before you finish, count the areas — merge shapes rather than adding lines. No hatching, no stippling, no dense filigree.

SPACE — at least 2.3 mm (54 px at 600 dpi) of white between neighbouring lines, and no colorable area smaller than 9 mm².
LINES — outer outlines 1.2 pt, inner lines 0.9 pt, never thinner than 0.8 pt. Every area closed by one continuous clean outline.
ARCHITECTURE — only a cropped window, door, railing or floor tile. Never a whole building, a receding facade or a city view.
OUTPUT — exactly 4500 × 6150 px (7.5 × 10.25 in at 600 dpi), pure black on pure white. Keep every intended area inside the canvas.

No text, no letters, no numerals, no signature, no logo, no watermark, no frame, no border, no crop marks, no perforation, no panels, no collage, no photorealism, no gray, no shading, no gradient.
```

### 003 · Victorian Encaustic Floor Tile Corner
**오브젝트**: 빅토리아 기하학 바닥 타일, 떨어진 고사리 잎, 테라코타 화분 받침, 타일 틈 이끼 · **구도**: 탑뷰 풀크롭 · **목표**: 225구역

```text
Adult coloring book page, black line art on white. One scene only.

SCENE — Victorian Encaustic Floor Tile Corner in a conservatory.
OBJECTS — Victorian geometric encaustic floor tiles, one fallen fern leaf across them, a terracotta pot saucer, moss in the tile joints. Forty-five objects or fewer in total.
VIEW — top-down full crop of a tile corner, the repeating geometric pattern forming the ground, the fern leaf and saucer placed asymmetrically so the pattern never reads as a plain grid.

AREAS — about 225 colorable areas (198–242). Give each object 4 to 6 shapes, and split each leaf into its natural cells along the veins while keeping the inside of each cell open. Before you finish, count the areas — merge shapes rather than adding lines. No hatching, no stippling, no dense filigree.

SPACE — at least 2.3 mm (54 px at 600 dpi) of white between neighbouring lines, and no colorable area smaller than 9 mm².
LINES — outer outlines 1.2 pt, inner lines 0.9 pt, never thinner than 0.8 pt. Every area closed by one continuous clean outline.
ARCHITECTURE — only a cropped window, door, railing or floor tile. Never a whole building, a receding facade or a city view.
OUTPUT — exactly 4500 × 6150 px (7.5 × 10.25 in at 600 dpi), pure black on pure white. Keep every intended area inside the canvas.

No text, no letters, no numerals, no signature, no logo, no watermark, no frame, no border, no crop marks, no perforation, no panels, no collage, no photorealism, no gray, no shading, no gradient.
```

---

## 무엇이 바뀌었나 (2026-12-04판 → 단순화판)

| 항목 | 2026-12-04판 | 지금 | 왜 |
| --- | --- | --- | --- |
| 구조 | 문단 8문장(장면·오브젝트·구도·레벨·선·캔버스·NO) | **9줄 라벨**(`SCENE/OBJECTS/VIEW/AREAS/SPACE/LINES/OUTPUT/NO`) | 모델이 문단 중간의 숫자를 놓친다. 라벨은 같은 정보를 줄 단위로 고정한다 |
| 구역 수 | "aim for about 45 broad areas (40–50)" + 개체 수 문장 따로 | **`AREAS` 한 줄**에 숫자 + "오브젝트마다 3~4개 큰 형태" + "세어 보고, 많으면 합쳐라" | 숫자만 주면 모델이 선을 더 그린다. **합치는 행동**을 지시해야 한다 |
| 흰 폭 | "Keep generous white passages … at least 5 mm at 7.5 inches wide" | **`SPACE` 한 줄**에 mm + **px 환산**(300dpi 59px / 600dpi 54px) | 모델은 mm보다 픽셀에 가깝게 반응한다. 같은 값을 두 단위로 준다 |
| 최소 구역 | 문장 안에 섞여 있음 | `SPACE` 줄에 mm² 와 예시(12×12mm) | 조각 같은 구역이 생기는 것을 막는다 |
| 선 굵기 | "Draw only thick, confident outer contours about 3.5 pt …" | **`LINES`**: 외곽/내부/하한 세 숫자 + "closed by one continuous outline" | 세 숫자만 남기고 수사를 뺐다 |
| 네거티브 | 문장형 네거티브 1줄 | **`NO`** 한 줄(쉼표 목록) | 같은 금지어를 짧게 |
| 캔버스 | 문장 안 | `OUTPUT` 줄(정확한 px + in) | 비율·해상도 판정(P05·aspect)이 여기 걸린다 |
| Lv.2 장면 | 테라리움 병 3장 | **차고·공구·낚시 3장** | 테라리움 단독은 실패 사례만 있다(교체 확정) |

**줄이지 않은 것** — 레벨별 구역 범위·최소 구역 면적·최소 흰 폭·선 굵기·캔버스 px는 결정서 §2 값 그대로다. 바뀐 것은 **말투와 배치**뿐이다.

## 확인한 것 / 확인 필요

- `[확인]` 2026-12-05 업스케일 테스트: 후처리 A안은 P05·P09·P22를 12/12 통과시키지만 P11·P12·P13은 못 넘는다. Lv.1 흰 통로 5.0mm를 만들려면 구역이 48→8개로 붕괴하고, Lv.3은 0.8pt 하한에서 통로 0.93mm다 → **구역은 생성 단계에서만 정해진다.**
- `[확인]` 검수기 임계값(`scripts/inspect_samples.py` LEVELS)은 이 문서의 숫자와 같다 — Lv.1 40–50/5.0mm/36mm², Lv.2 99–121/4.0mm/24mm², Lv.3 198–242/2.3mm/9mm².
- `[확인]` 제목·부제는 2026-12-05 확정본이다 — Lv.1 《Rooms in Little Things》, Lv.2 《The Weekend Workshop》, Lv.3 《Fine Line Sanctuary》 + 부제 《Sunlit Greenhouse》.
- `확인 필요` 새 프롬프트로 뽑은 9장이 실제로 P13 범위에 들어오는지 — 아직 생성 전이다(다음 단계).
- `확인 필요` px 환산이 모델에 더 잘 먹히는지는 A/B 없이 단정할 수 없다. 첫 생성에서 P13이 범위를 크게 벗어나면 `AREAS`의 "3~4개" 숫자만 조정한다.

## 다음 사람이 할 일

1. PC(코덱스·클로드) 또는 웹(GPT·제미나이)에서 **권별 001 1장씩** 먼저 뽑아 `samples/pilot/lv1~lv3/`에 저장한다.
2. `python scripts/inspect_samples.py` 로 P13(구역 수)·P12(흰 폭)·P11(최소 구역)을 확인한다. 3장이 통과하면 002·003까지 9장을 채운다.
3. 9장이 PASS면 `build_kdp_pdf.py` 로 시험 조판하고, 표지 삽화는 `docs/03-plans/2026-12-05-mungchi-cover-illustration-prompts.md` 로 따로 뽑는다.
4. **Lv.2 50장 장면표를 새 주제로 다시 쓴다** — 지금 CSV의 Lv.2 50행은 폐기한 테라리움 주제다. Lv.1 40행은 방·소품 계열이라 그대로 쓸 수 있다(제목만 《Rooms in Little Things》).
