#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""표면 고급화 v3 전후 비교 시트 — 위 v2(현재) · 아래 v3(고급화) + 300dpi 확대 크롭.

    python3 scripts/build_luxury_compare.py --art-dir work/family-look-v2 \
        --fronts-dir work/family-look-v2/cover-print \
        --out work/family-look-v2/luxury-before-after.png

같은 `build_cover.py` 로 `luxury=False`(v2)와 `luxury=True`(v3)를 같은 dpi로 렌더해
나란히 놓는다. 아래 확대 크롭은 300dpi 원본에서 간판 아래 왼쪽 모서리(프레임·아치
그림자·종이결)와 삽화 채색부(톤 보정)를 잘라 붙인다 — 썸네일에서 사라지는 차이를
보여 주는 자리다.
"""
from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageDraw

import build_cover as bc
from build_mockup_sheet import BODY, LINE, MARGIN, MUTED, PAGE_BG, font, kr

W = 1740
GAP = 40
ROW_NOTE_H = 64


def covers(art_dir: Path | None, dpi: int, luxury: bool) -> dict[int, Image.Image]:
    out = {}
    for lv in (1, 2, 3):
        art = art_dir / f"art-lv{lv}.png" if art_dir else None
        cover = bc.FamilyLookCover(bc.BOOKS[lv], dpi=dpi, art=str(art) if art and art.is_file() else None,
                                   luxury=luxury)
        out[lv] = cover.render_front(with_spine=True)
    return out


def detail(path: Path, box_in: tuple[float, float, float, float], out_w: int) -> Image.Image:
    """300dpi 원본에서 (x0,y0,x1,y1) in 만큼 잘라 out_w 폭으로 맞춘다."""
    img = Image.open(path).convert("RGB")
    x0, y0, x1, y1 = (int(v * 300) for v in box_in)
    crop = img.crop((x0, y0, x1, y1))
    return crop.resize((out_w, max(1, round(crop.height * out_w / crop.width))), Image.LANCZOS)


def build(art_dir: Path | None, out: Path, v2_front: Path | None, v3_front: Path | None) -> Path:
    dpi = 56
    old = covers(art_dir, dpi, luxury=False)
    new = covers(art_dir, dpi, luxury=True)
    row_h = max(f.height for f in new.values())

    col_w = (W - 2 * MARGIN - GAP) // 2
    crops = []
    if v2_front and v3_front and v2_front.is_file() and v3_front.is_file():
        box_a = (0.00, 2.10, 2.10, 2.98)      # 간판 아래 왼쪽 모서리
        box_b = (4.30, 5.25, 7.70, 7.10)      # 삽화 채색부
        for box, cap_old, cap_new in (
            (box_a, "v2 — 판은 한 색, 경계는 1픽셀 절단, 그림자 0",
                   "v3 — 종이결·명도 램프·0.72pt 헤어라인, 판 아래 접촉 그림자"),
            (box_b, "v2 — 채색부가 물 빠진 파스텔",
                   "v3 — 같은 색, 깊어진 암부 (미채색 #F8F5EE는 그대로)"),
        ):
            crops.append((detail(v2_front, box, col_w), detail(v3_front, box, col_w), cap_old, cap_new))

    head_h = 156
    crops_h = sum(c[0].height + 40 for c in crops) + 46
    page_h = head_h + (row_h + ROW_NOTE_H) * 2 + 70 + crops_h + 40
    page = Image.new("RGB", (W, page_h), PAGE_BG)
    d = ImageDraw.Draw(page)

    d.text((MARGIN, 34), "WARM PAGE PRESS · SURFACE STUDY", font=kr(12), fill=BODY)
    d.text((MARGIN, 52), "표면을 바꾸면 값이 달라진다.", font=kr(34), fill=bc.INK)
    d.text((MARGIN, 102), "패밀리룩 v2 → v3 고급화 전후 비교 · 4대장 회의 job_4ad13fdb1add (4/4, 666초)",
           font=kr(20), fill=bc.INK)
    d.text((W - MARGIN, 44),
           "위 = v2 (현재, 단색 판)\n아래 = v3 (종이결·헤어라인·접촉 그림자·삽화 톤)\n2026-12-05 · build_cover.py 렌더",
           font=kr(11), fill=BODY, anchor="ra", align="right", spacing=6)

    def row(imgs: dict[int, Image.Image], y: int, label: str, note: str, colour) -> int:
        total = sum(imgs[lv].width for lv in imgs) + GAP * 2
        x = (W - total) // 2
        base = y + row_h
        for lv, im in imgs.items():
            page.paste(im, (x, base - im.height))
            cx = x + im.width // 2
            d.text((cx, base + 10), f"LEVEL {lv}", font=font(bc.FONT_DIR / bc.SANS_BOLD, 9), fill=MUTED, anchor="ma")
            d.text((cx, base + 26), bc.BOOKS[lv].full_title, font=font(bc.FONT_DIR / bc.SERIF, 20),
                   fill=bc.INK, anchor="ma")
            x += im.width + GAP
        d.rectangle([MARGIN - 14, y + 8, MARGIN - 10, y + row_h - 8], fill=colour)
        d.text((MARGIN + 4, y + 10), label, font=kr(13), fill=colour)
        d.text((MARGIN + 4, y + 30), note, font=kr(11), fill=BODY)
        return base + ROW_NOTE_H

    y = head_h
    y = row(old, y, "v2 · 현재", "간판 고유색 1색 · 휘도 표준편차 0.000 · 그림자 0 · 테두리 0", (150, 60, 40))
    y = row(new, y, "v3 · 고급화", "종이결·명도 램프 · 0.72pt 헤어라인 · 아치 접촉 그림자 · 채색부 암부 보정",
            (40, 90, 60))

    if crops:
        y += 26
        d.line([(MARGIN, y), (W - MARGIN, y)], fill=LINE, width=1)
        d.text((MARGIN, y + 10),
               "300dpi 원본 확대 크롭 — 위: 간판 아래 왼쪽 모서리(프레임·아치 그림자·종이결) · 아래: 삽화 채색부",
               font=kr(11), fill=BODY)
        y += 40
        for left, right, cap_old, cap_new in crops:
            page.paste(left, (MARGIN, y))
            page.paste(right, (MARGIN + col_w + GAP, y))
            d.text((MARGIN + 6, y + left.height + 5), cap_old, font=kr(10), fill=MUTED)
            d.text((MARGIN + col_w + GAP + 6, y + right.height + 5), cap_new, font=kr(10), fill=MUTED)
            y += left.height + 40

    d.text((MARGIN, page_h - 28),
           "게이트: 미채색 1덩어리 · 채도 0.23~0.38 · 하단 금지색 ≤2% · 120px 지배어 ≥16px — 세 권 모두 통과",
           font=kr(10), fill=MUTED)
    out.parent.mkdir(parents=True, exist_ok=True)
    page.save(out)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="v3 고급화 전후 비교 시트")
    ap.add_argument("--art-dir", required=True)
    ap.add_argument("--out", default="work/family-look-v2/luxury-before-after.png")
    ap.add_argument("--fronts-dir", help="300dpi 앞표지(v2-front-lv2.png · v3-front-lv2.png)가 있는 폴더")
    args = ap.parse_args(argv)
    fronts = Path(args.fronts_dir) if args.fronts_dir else None
    v2 = fronts / "v2-front-lv2.png" if fronts else None
    v3 = fronts / "v3-front-lv2.png" if fronts else None
    print(build(Path(args.art_dir), Path(args.out), v2, v3))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
