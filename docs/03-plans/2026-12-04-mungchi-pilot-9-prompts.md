---
date: 2026-12-04
agent: mungchi
topic: 시범 3권 9장(001~003) 생성용 완성 프롬프트
status: proposed
sources:
  - 《성인 힐링 시범 3권 마스터 기획서》 2026-12-04 §8-4 프롬프트 템플릿 · §9 장면표 (핸드오프 산출물, 레포 밖)
  - docs/03-plans/kdp-healing-pilot-scenes-2026-12-04.csv
---

## 결론 (3줄 이내)

1. 시범 9장(Lv.1·Lv.2·Lv.3 각 001~003)을 ChatGPT·Gemini·Grok 등에 **그대로 붙여넣어** 뽑을 수 있는 영문 프롬프트를 장면별로 확정했다.
2. 모든 프롬프트는 §8-4 템플릿(장면 → 오브젝트 → 구도 → 레벨 지시 → 흑백 선화 → 네거티브)을 그대로 따르며, 캔버스 크기(px)까지 프롬프트 안에 적었다.
3. 뽑은 파일은 `samples/pilot/lv1|lv2|lv3/00N-<슬러그>.png`로 저장하고 `python scripts/inspect_samples.py`로 자동검수한다.

## 쓰는 법

1. 프롬프트 블록 전체(레벨 지시 + 캔버스 + 네거티브 포함)를 한 번에 복사해 붙여넣는다.
2. 이미지 모델이 **네이티브 캔버스 크기**를 지원하지 않으면, 같은 프롬프트로 가장 큰 해상도(2K 이상)를 뽑고, 300dpi 미만이면 다시 뽑는다(P05: 저해상도 확대 금지). 비율이 30:31·30:41과 2% 넘게 다르면(1:1·3:4 출력) **늘리지 말고** 흰 여백만 덧대 정확한 비율로 맞춘 뒤 다시 잰다 — 검수기의 `aspect` 허용은 2% 그대로다.
3. 결과가 선화가 아니라 회색 음영·유색이면 그 장은 버리고 **다시 생성**한다(P09).
4. 파일명은 `00N-<영문-슬러그>.png`(예: `001-morning-espresso-bar-corner.png`) — 이름 순서가 곧 장면 번호다.
5. 9장이 모이면 저장소 루트에서:

```bash
python scripts/inspect_samples.py
```

## 공통 네거티브 (모든 프롬프트 끝에 붙어 있음)

```text
color, grayscale, gradients, gray wash, shading, hatching, stippling,
solid black shadow masses, fuzzy edges, hairline scratches, doubled contours,
broken outlines, fused objects, microscopic slivers, text, letters, numerals,
signature, logo, watermark, border, frame, perforation marks, crop marks,
multiple panels, collage, photorealism
```

> 프레임·절취선은 "그려 달라"가 아니라 **그리지 말라**는 조건이다. 테두리에 잉크가 닿으면 `inspect_samples.py`가 `frame` 실패로 잡는다.

---

## Lv.1 《Cozy Little Corners》 — 3.5/2.5pt · ~45구역 · 3mm 마커 · 15~30분

판형: **8.5 × 8.5 in 정사각 · 88쪽 · 도안 40장**([결정서 §2](../04-decisions/2026-12-04-pilot-3books-lv1-2-3-spec.md)).
캔버스: **2250 × 2325 px** (7.5 × 7.75 in 도안 상자 @300dpi, 비율 30:31) — 도안 상자는 정사각 페이지 안에 그대로 들어 간다.

### 001 · Morning Espresso Bar Corner

**오브젝트**: 에스프레소 머신, 머그컵 2개, 원두통, 나무 카운터 · **구도**: 정면 아이레벨, 카운터 3/4 크롭, 40구역

```text
Create a single printable adult coloring-book scene: Morning Espresso Bar Corner.
Depict these distinct objects: one espresso machine, two ceramic mugs, one coffee bean jar with a lid, and a wooden counter top.
Arrange them as follows: front eye-level view, cropping the counter at a three-quarter angle, the espresso machine centered with the mugs and bean jar overlapping slightly beside it.
Use bold rounded silhouettes and very few objects in a cozy café or reading nook. Use at most 12 objects and aim for about 45 broad areas (40–50). Keep generous white passages for a broad marker: at least 5 mm of white between neighboring lines at 7.5 inches wide, and keep every coloring area at least 36 mm².
Use pure black contour line art on a pure white background.
Enclose every colorable area with a continuous, clean boundary.
Show one coherent scene only. Keep all intended coloring areas inside the canvas.
Draw only thick, confident outer contours about 3.5 pt and inner divisions about 2.5 pt, with no line thinner than 0.8 pt.
Deliver at the native canvas size of 2250 × 2325 px (7.5 × 7.75 inches at 300 dpi).
No frame, no text, no grayscale.
Negative prompt: color, grayscale, gradients, gray wash, shading, hatching, stippling, solid black shadow masses, fuzzy edges, hairline scratches, doubled contours, broken outlines, fused objects, microscopic slivers, text, letters, numerals, signature, logo, watermark, border, frame, perforation marks, crop marks, multiple panels, collage, photorealism.
```

### 002 · Sunny Window Reading Nook

**오브젝트**: 아치 창문, 벤치 쿠션, 체크 담요, 열린 책 · **구도**: 정면 아이레벨, 창가 좌석 중앙, 41구역

```text
Create a single printable adult coloring-book scene: Sunny Window Reading Nook.
Depict these distinct objects: an open arched window with a simple sash, a cushioned window bench, a folded checkered blanket, and an open book resting on the cushion.
Arrange them as follows: front eye-level view, the window arch centered and fully inside the canvas, the bench running across the lower third, the book and blanket overlapping on the seat.
Use bold rounded silhouettes and very few objects in a cozy café or reading nook. Use at most 12 objects and aim for about 45 broad areas (40–50). Keep generous white passages for a broad marker: at least 5 mm of white between neighboring lines at 7.5 inches wide, and keep every coloring area at least 36 mm².
Use pure black contour line art on a pure white background.
Enclose every colorable area with a continuous, clean boundary.
Show one coherent scene only. Keep all intended coloring areas inside the canvas.
Draw only thick, confident outer contours about 3.5 pt and inner divisions about 2.5 pt, with no line thinner than 0.8 pt.
Deliver at the native canvas size of 2250 × 2325 px (7.5 × 7.75 inches at 300 dpi).
No frame, no text, no grayscale.
Negative prompt: color, grayscale, gradients, gray wash, shading, hatching, stippling, solid black shadow masses, fuzzy edges, hairline scratches, doubled contours, broken outlines, fused objects, microscopic slivers, text, letters, numerals, signature, logo, watermark, border, frame, perforation marks, crop marks, multiple panels, collage, photorealism.
```

### 003 · Sleeping Cat on Armchair

**오브젝트**: 둥근 암체어, 몸을 만 고양이, 니트 담요, 사이드 테이블 · **구도**: 사선 3/4 뷰, 의자 중심 클로즈업, 40구역

```text
Create a single printable adult coloring-book scene: Sleeping Cat on Armchair.
Depict these distinct objects: one round armchair with soft rolled arms, a curled sleeping cat on the seat, a chunky knit blanket draped over one arm, and a small round side table with a mug.
Arrange them as follows: diagonal three-quarter view, the armchair filling the center of the canvas as a close-up, the cat curled in the seat, the side table partly cropped at the lower right.
Use bold rounded silhouettes and very few objects in a cozy café or reading nook. Use at most 12 objects and aim for about 45 broad areas (40–50). Keep generous white passages for a broad marker: at least 5 mm of white between neighboring lines at 7.5 inches wide, and keep every coloring area at least 36 mm².
Use pure black contour line art on a pure white background.
Enclose every colorable area with a continuous, clean boundary.
Show one coherent scene only. Keep all intended coloring areas inside the canvas.
Draw only thick, confident outer contours about 3.5 pt and inner divisions about 2.5 pt, with no line thinner than 0.8 pt.
Deliver at the native canvas size of 2250 × 2325 px (7.5 × 7.75 inches at 300 dpi).
No frame, no text, no grayscale.
Negative prompt: color, grayscale, gradients, gray wash, shading, hatching, stippling, solid black shadow masses, fuzzy edges, hairline scratches, doubled contours, broken outlines, fused objects, microscopic slivers, text, letters, numerals, signature, logo, watermark, border, frame, perforation marks, crop marks, multiple panels, collage, photorealism.
```

---

## Lv.2 《Secret Terrariums》 — 2.0/1.5pt · ~110구역 · 마커+색연필 · 60~90분

캔버스: **2250 × 3075 px** (7.5 × 10.25 in @300dpi, 비율 30:41)

### 001 · Classic Mason Jar Moss

**오브젝트**: 코르크 메이슨자, 자갈·숯·흙 단면, 이끼 언덕, 황동 분무기 · **구도**: 정면 아이레벨, 유리병 중앙 단면 크롭, 100구역

```text
Create a single printable adult coloring-book scene: Classic Mason Jar Moss.
Depict these distinct objects: one corked mason jar, a visible cross-section of gravel, charcoal and soil layers inside it, a mossy hill with small fern fronds, and a small brass spray mister standing beside the jar.
Arrange them as follows: front eye-level view, the jar centered and cropped as a full cross-section so every layer reads clearly from top to bottom, the mister overlapping the jar's right edge.
Compose a greenhouse or terrarium scene with distinct plant and vessel silhouettes. Use medium-weight contours, at most 25 objects, and aim for about 110 clear coloring areas (99–121). Separate overlapping leaves visibly. Keep at least 4 mm of white between neighboring lines at 7.5 inches wide, and keep every coloring area at least 24 mm².
Use pure black contour line art on a pure white background.
Enclose every colorable area with a continuous, clean boundary.
Show one coherent scene only. Keep all intended coloring areas inside the canvas.
Draw outer contours about 2.0 pt and inner divisions about 1.5 pt, with no line thinner than 0.8 pt.
Deliver at the native canvas size of 2250 × 3075 px (7.5 × 10.25 inches at 300 dpi).
No frame, no text, no grayscale.
Negative prompt: color, grayscale, gradients, gray wash, shading, hatching, stippling, solid black shadow masses, fuzzy edges, hairline scratches, doubled contours, broken outlines, fused objects, microscopic slivers, text, letters, numerals, signature, logo, watermark, border, frame, perforation marks, crop marks, multiple panels, collage, photorealism.
```

### 002 · Bell Cloche Fern Sanctuary

**오브젝트**: 유리 클로시 돔, 원목 받침, 보스턴 고사리, 조약돌, 가위 · **구도**: 정면 아이레벨, 클로시 수직 프레이밍, 102구역

```text
Create a single printable adult coloring-book scene: Bell Cloche Fern Sanctuary.
Depict these distinct objects: a glass bell cloche with a small knob, a round wooden base plate, a Boston fern with arching fronds inside the cloche, scattered pebbles around the fern crown, and small garden scissors lying beside the base.
Arrange them as follows: front eye-level view, vertical framing that keeps the whole cloche inside the canvas, the fern filling the dome, the scissors crossing the lower left corner of the base.
Compose a greenhouse or terrarium scene with distinct plant and vessel silhouettes. Use medium-weight contours, at most 25 objects, and aim for about 110 clear coloring areas (99–121). Separate overlapping leaves visibly. Keep at least 4 mm of white between neighboring lines at 7.5 inches wide, and keep every coloring area at least 24 mm².
Use pure black contour line art on a pure white background.
Enclose every colorable area with a continuous, clean boundary.
Show one coherent scene only. Keep all intended coloring areas inside the canvas.
Draw outer contours about 2.0 pt and inner divisions about 1.5 pt, with no line thinner than 0.8 pt.
Deliver at the native canvas size of 2250 × 3075 px (7.5 × 10.25 inches at 300 dpi).
No frame, no text, no grayscale.
Negative prompt: color, grayscale, gradients, gray wash, shading, hatching, stippling, solid black shadow masses, fuzzy edges, hairline scratches, doubled contours, broken outlines, fused objects, microscopic slivers, text, letters, numerals, signature, logo, watermark, border, frame, perforation marks, crop marks, multiple panels, collage, photorealism.
```

### 003 · Apothecary Bottle Mini Garden

**오브젝트**: 목 긴 약병 보틀가든, 숯·모래 단면, 미니 아이비, 롱 핀셋 · **구도**: 정면 아이레벨, 보틀 단면 중앙, 101구역

```text
Create a single printable adult coloring-book scene: Apothecary Bottle Mini Garden.
Depict these distinct objects: a tall long-necked apothecary bottle used as a bottle garden, layered charcoal and sand strata visible through the glass, a small ivy vine circling inside, and long tweezers resting against the bottle.
Arrange them as follows: front eye-level view, the bottle centered as a cross-section, the ivy spiraling upward from the soil line, the tweezers leaning at the lower right without crossing the bottle's outline.
Compose a greenhouse or terrarium scene with distinct plant and vessel silhouettes. Use medium-weight contours, at most 25 objects, and aim for about 110 clear coloring areas (99–121). Separate overlapping leaves visibly. Keep at least 4 mm of white between neighboring lines at 7.5 inches wide, and keep every coloring area at least 24 mm².
Use pure black contour line art on a pure white background.
Enclose every colorable area with a continuous, clean boundary.
Show one coherent scene only. Keep all intended coloring areas inside the canvas.
Draw outer contours about 2.0 pt and inner divisions about 1.5 pt, with no line thinner than 0.8 pt.
Deliver at the native canvas size of 2250 × 3075 px (7.5 × 10.25 inches at 300 dpi).
No frame, no text, no grayscale.
Negative prompt: color, grayscale, gradients, gray wash, shading, hatching, stippling, solid black shadow masses, fuzzy edges, hairline scratches, doubled contours, broken outlines, fused objects, microscopic slivers, text, letters, numerals, signature, logo, watermark, border, frame, perforation marks, crop marks, multiple panels, collage, photorealism.
```

---

## Lv.3 《Fine Line Sanctuary》 — 1.2/0.9pt · ~220구역 · 600dpi · 색연필 · 100~180분

캔버스: **4500 × 6150 px** (7.5 × 10.25 in @600dpi, 비율 30:41)

> Lv.3은 600dpi 네이티브가 필요하다. 2250×3075로만 나오는 모델이면 이 3장은 보류하고, 2K 업스케일 금지(P05). 건축은 **창·문·난간·바닥 타일 크롭까지만** 허용한다(§8-3 P25).

### 001 · Wrought Iron Conservatory Door Crop

**오브젝트**: 주철 아치문 상단 스크롤, 유리 패널 격자, 문틈 덩굴 잎, 황동 리벳 · **구도**: 정면 클로즈업, 215구역

```text
Create a single printable adult coloring-book scene: Wrought Iron Conservatory Door Crop.
Depict these distinct objects: the upper scrollwork of a cast-iron arched door, the grid of small glass panels behind it, trailing vine leaves pressing through the door gap, and brass rivets along the iron frame.
Arrange them as follows: front close-up crop of the door's upper half only, symmetric iron scroll curves crossing the glass panel grid, vine leaves breaking the symmetry in one corner.
Build a layered botanical conservatory vignette with fine but continuous contours. Use at most 45 objects and aim for about 220 distinct pencil-colorable areas (198–242). Draw clean primary and secondary veins with wide open spaces. Keep at least 2.3 mm of white between neighboring lines at 7.5 inches wide, and keep every coloring area at least 9 mm². If architecture appears, show only a cropped window, door, railing, or floor tile. No whole buildings, city panoramas, receding facades, or building-wide repetitive facades.
Use pure black contour line art on a pure white background.
Enclose every colorable area with a continuous, clean boundary.
Show one coherent scene only. Keep all intended coloring areas inside the canvas.
Draw outer contours about 1.2 pt and inner divisions about 0.9 pt, with no line thinner than 0.8 pt.
Deliver at the native canvas size of 4500 × 6150 px (7.5 × 10.25 inches at 600 dpi).
No frame, no text, no grayscale.
Negative prompt: color, grayscale, gradients, gray wash, shading, hatching, stippling, solid black shadow masses, fuzzy edges, hairline scratches, doubled contours, broken outlines, fused objects, microscopic slivers, text, letters, numerals, signature, logo, watermark, border, frame, perforation marks, crop marks, multiple panels, collage, photorealism.
```

### 002 · Monstera Leaf Vein Macro Study

**오브젝트**: 몬스테라 대형 잎, 주맥·측맥 갈라짐, 잎 표면 물방울, 뒤편 기근 · **구도**: 정면 매크로 크롭, 205구역

```text
Create a single printable adult coloring-book scene: Monstera Leaf Vein Macro Study.
Depict these distinct objects: one large monstera leaf, its midrib and splitting side veins, a few water droplets resting on the leaf surface, and aerial roots curling behind the leaf.
Arrange them as follows: front macro crop where the leaf fills the canvas, veins dividing the blade into irregular compartments, droplets as small closed shapes on the surface, roots visible only at one edge.
Build a layered botanical conservatory vignette with fine but continuous contours. Use at most 45 objects and aim for about 220 distinct pencil-colorable areas (198–242). Draw clean primary and secondary veins with wide open spaces. Keep at least 2.3 mm of white between neighboring lines at 7.5 inches wide, and keep every coloring area at least 9 mm². If architecture appears, show only a cropped window, door, railing, or floor tile. No whole buildings, city panoramas, receding facades, or building-wide repetitive facades.
Use pure black contour line art on a pure white background.
Enclose every colorable area with a continuous, clean boundary.
Show one coherent scene only. Keep all intended coloring areas inside the canvas.
Draw outer contours about 1.2 pt and inner divisions about 0.9 pt, with no line thinner than 0.8 pt.
Deliver at the native canvas size of 4500 × 6150 px (7.5 × 10.25 inches at 600 dpi).
No frame, no text, no grayscale.
Negative prompt: color, grayscale, gradients, gray wash, shading, hatching, stippling, solid black shadow masses, fuzzy edges, hairline scratches, doubled contours, broken outlines, fused objects, microscopic slivers, text, letters, numerals, signature, logo, watermark, border, frame, perforation marks, crop marks, multiple panels, collage, photorealism.
```

### 003 · Victorian Encaustic Floor Tile Corner

**오브젝트**: 빅토리아 기하학 바닥 타일, 떨어진 고사리 잎, 테라코타 화분 받침, 타일 틈 이끼 · **구도**: 탑뷰 풀크롭, 225구역

```text
Create a single printable adult coloring-book scene: Victorian Encaustic Floor Tile Corner.
Depict these distinct objects: Victorian geometric encaustic floor tiles, a single fallen fern leaf lying across them, a terracotta pot saucer resting on one tile, and moss creeping in the tile joints.
Arrange them as follows: top-down full crop of a tile corner, repeating geometric tile patterns forming the ground, the fern leaf and saucer placed asymmetrically so the pattern never looks like a plain grid.
Build a layered botanical conservatory vignette with fine but continuous contours. Use at most 45 objects and aim for about 220 distinct pencil-colorable areas (198–242). Draw clean primary and secondary veins with wide open spaces. Keep at least 2.3 mm of white between neighboring lines at 7.5 inches wide, and keep every coloring area at least 9 mm². If architecture appears, show only a cropped window, door, railing, or floor tile. No whole buildings, city panoramas, receding facades, or building-wide repetitive facades.
Use pure black contour line art on a pure white background.
Enclose every colorable area with a continuous, clean boundary.
Show one coherent scene only. Keep all intended coloring areas inside the canvas.
Draw outer contours about 1.2 pt and inner divisions about 0.9 pt, with no line thinner than 0.8 pt.
Deliver at the native canvas size of 4500 × 6150 px (7.5 × 10.25 inches at 600 dpi).
No frame, no text, no grayscale.
Negative prompt: color, grayscale, gradients, gray wash, shading, hatching, stippling, solid black shadow masses, fuzzy edges, hairline scratches, doubled contours, broken outlines, fused objects, microscopic slivers, text, letters, numerals, signature, logo, watermark, border, frame, perforation marks, crop marks, multiple panels, collage, photorealism.
```

---

## 확인한 것 / 확인 필요

- `[확인]` 9장의 장면명·오브젝트·구도·목표 구역 수는 §9 장면표(제미나이 산출) 원문 그대로다.
- `[확인]` 레벨 지시문·네거티브는 §8-4 코덱스 템플릿 원문이며, 캔버스 px·선 굵기 문장만 프롬프트에 합쳐 넣었다.
- `[확인]` 저장소 `scripts/inspect_samples.py`가 이 9장을 레벨별 기준(P05·P07·P09·P11~P14·P22)으로 자동 판정한다.
- `[확인]` 2026-12-05 사전 점검(4대장) 지적 반영 — Lv.2·Lv.3 프롬프트에 최소 흰 폭(4.0 / 2.3mm)과 최소 구역 면적(24 / 9mm²)을 명시하고, Lv.1에도 최소 구역 면적(36mm²)을 넣었다. 목표 구역 수는 `45 / 110 / 220` 대신 범위 표기(`about 45 (40–50)` 꼴)로 바꿔 장면별 목표(40·41·40 등)와 충돌하지 않게 했다.
- `[확인]` 프롬프트 내부 모순 3건 정리 — Lv.1-002 `simple frame` → `simple sash`, Lv.3-001 `repetitive window grids` → `building-wide repetitive facades`, Lv.3-002 `Prefer leaf silhouettes to repeated veins` → `Draw clean primary and secondary veins with wide open spaces`. Lv.3-003은 `or floor tile`을 더해 바닥 타일 장면과 맞췄다.
- `확인 필요` 어떤 이미지 모델이 4500×6150 네이티브를 실제로 내는지 — Lv.3 3장은 첫 생성 후 `eff_ppi`로 판정한다.
- `확인 필요` Lv.1 최소 흰 폭 5.0mm·Lv.2 4.0mm·Lv.3 2.3mm는 조판 기준값이고, 생성 모델이 이 여유를 지키는지는 실측으로만 확인된다(이제 프롬프트에 숫자로 적혀 있다).
- `확인 필요` 모델이 `45 (40–50)` 같은 범위 표기를 실제 구역 수로 얼마나 따르는지는 첫 생성 뒤 `inspect_samples.py`의 P13으로만 판정된다.

## 다음 사람이 할 일

1. 이 문서의 프롬프트 9개를 원하는 모델에 넣고 `samples/pilot/lv1~lv3`에 저장한다. 샘플 경로의 레벨 폴더 이름이 `lv1`·`lv2`·`lv3`이어야 검수기가 레벨을 알아본다.
2. `python scripts/inspect_samples.py`로 FAIL 항목을 확인하고, REGEN(P11·P12·P13·P22)은 같은 프롬프트로 다시 뽑는다.
3. 9장이 모두 PASS면 §8-2 레이아웃대로 `build_kdp_pdf.py`로 시험 조판한다.
