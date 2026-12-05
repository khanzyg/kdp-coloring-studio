#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""D안(쿼터바운드) 3권 시트 — 나란히 시트 · 120px 썸네일 · 삽화 확대 크롭.

    python3 scripts/build_quarter_sheet.py \\
        --front-dir output/2026-12-05-quarter-bound \\
        --out-dir   output/2026-12-05-quarter-bound

만드는 것
  1. `family-look-3books-quarter-bound.png` — 3권 앞표지 + 책등 + 120px 썸네일 + 규격 한 줄
  2. `quarter-bound-thumbs-120.png`         — 아마존 검색 썸네일 1:1 (120px 폭)
  3. `quarter-bound-luv2-artzoom.png`       — Lv.2 공구함 내부 2배 확대(선화 디테일 확인)
  4. `quarter-bound-wraps.png`              — 3권 4면 랩(뒷표지+책등+앞표지) 축소
"""
from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

KR = "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.otf"
BODY = (70, 62, 55)
MUTED = (120, 110, 100)
TITLES = {1: "Lv.1  Rooms in Little Things", 2: "Lv.2  The Weekend Workshop",
          3: "Lv.3  Fine Line Sanctuary"}
SUBS = {1: "BOLD & EASY MINIATURE ROOMS · 8.5×8.5 · 88p",
        2: "CLASSIC CARS, SHEDS & CABIN · 8.5×11 · 108p",
        3: "SUNLIT GREENHOUSE · 8.5×11 · 108p"}


def kr(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    path = KR if not bold else KR
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default()


def thumb(img: Image.Image, w: int) -> Image.Image:
    return img.resize((w, max(1, round(img.height * w / img.width))), Image.LANCZOS)


def build(front_dir: Path, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    fronts = {lv: Image.open(front_dir / f"cover-lv{lv}-front.png").convert("RGB")
              for lv in (1, 2, 3)}
    spines = {lv: Image.open(front_dir / f"cover-lv{lv}-spine.png").convert("RGB")
              for lv in (1, 2, 3)}
    wraps = {lv: Image.open(front_dir / f"cover-lv{lv}-wrap.png").convert("RGB")
             for lv in (1, 2, 3)}
    written: list[Path] = []

    # ── 1. 3권 나란히 시트 ────────────────────────────────────────────────
    pad, gap = 80, 60
    scale = 0.42
    cols = [thumb(fronts[lv], int(fronts[lv].width * scale)) for lv in (1, 2, 3)]
    col_h = max(c.height for c in cols)
    top_y = pad + 160
    base_y = top_y + col_h
    label_y = base_y + 18
    y3 = label_y + 118
    thumb_h = 150
    sheet_w = pad * 2 + sum(c.width for c in cols) + gap * 2
    sheet_h = y3 + 40 + thumb_h + pad
    sheet = Image.new("RGB", (sheet_w, sheet_h), (248, 245, 239))
    d = ImageDraw.Draw(sheet)
    d.text((pad, pad - 10), "Warm Page Press — D안(쿼터바운드) 3권 확정 시트",
           font=kr(46, True), fill=(30, 36, 40))
    d.text((pad, pad + 54),
           "좌 0.85in 레벨색 포목 띠 + 우 90% 풀블리드 · 심볼 02 아치창+잎 0.45in · WPP Montserrat 600 7.5pt",
           font=kr(22), fill=MUTED)
    d.text((pad, pad + 88),
           "책등 Montserrat Bold — 108쪽 0.243in: 제목 8.75pt · LV/WPP 9pt  |  88쪽 0.198in: 안전 여백상 글자 없음",
           font=kr(22), fill=MUTED)
    x = pad
    for i, lv in enumerate((1, 2, 3)):
        c = cols[i]
        y = base_y - c.height                      # 아래(재단선)를 맞춰 세운다
        sheet.paste(Image.new("RGB", (c.width + 14, c.height + 14), (228, 222, 210)), (x + 7, y + 9))
        sheet.paste(c, (x, y))
        d.text((x, label_y), TITLES[lv], font=kr(30, True), fill=(30, 36, 40))
        d.text((x, label_y + 42), SUBS[lv], font=kr(20), fill=MUTED)
        x += c.width + gap
    # 120px 썸네일
    d.text((pad, y3), "아마존 검색 썸네일 120px (1:1)", font=kr(24, True), fill=(30, 36, 40))
    x = pad
    for i, lv in enumerate((1, 2, 3)):
        t = thumb(fronts[lv], 120)
        sheet.paste(t, (x, y3 + 40))
        d.text((x + 136, y3 + 40 + t.height // 2 - 12), TITLES[lv][:4], font=kr(22, True), fill=BODY)
        x += 120 + 170
    sheet.save(out_dir / "family-look-3books-quarter-bound.png", dpi=(300, 300))
    written.append(out_dir / "family-look-3books-quarter-bound.png")

    # ── 1b. 책등 1:1 (3권 나란히) ─────────────────────────────────────────
    sh = max(spines[lv].height for lv in (1, 2, 3))
    ws = [spines[lv].width for lv in (1, 2, 3)]
    step = 110
    sw = pad * 2 + sum(ws) + step * 3
    top = pad + 50
    sheet1b = Image.new("RGB", (sw, sh + pad * 2 + 70), (248, 245, 239))
    d1b = ImageDraw.Draw(sheet1b)
    d1b.text((pad, pad - 10), "책등 1:1 (300dpi) — 아래(재단선) 맞춤",
             font=kr(28, True), fill=(30, 36, 40))
    x = pad
    for lv in (1, 2, 3):
        y = top + sh - spines[lv].height          # 아래를 맞춘다
        sheet1b.paste(spines[lv], (x, y))
        d1b.text((x + ws[lv - 1] + 12, top + 10), TITLES[lv][:4], font=kr(20), fill=BODY)
        d1b.text((x + ws[lv - 1] + 12, top + 40), f"{ws[lv - 1]}px", font=kr(17), fill=MUTED)
        x += ws[lv - 1] + step
    sheet1b.save(out_dir / "quarter-bound-spines-1to1.png", dpi=(300, 300))
    written.append(out_dir / "quarter-bound-spines-1to1.png")

    # ── 2. 120px 썸네일 비교 (1:1 확대 표시) ─────────────────────────────
    zoom = 4
    tw = 120
    tiles = [thumb(fronts[lv], tw) for lv in (1, 2, 3)]
    th = max(t.height for t in tiles)
    W = pad * 2 + tw * zoom * 3 + 72 * 2
    H = pad * 2 + 80 + th * zoom + 60
    imgs = Image.new("RGB", (W, H), (248, 245, 239))
    dd = ImageDraw.Draw(imgs)
    dd.text((pad, pad - 8), "120px 아마존 검색 썸네일 — 4배 확대 (실제 픽셀 확인용)",
            font=kr(30, True), fill=(30, 36, 40))
    x = pad
    for i, lv in enumerate((1, 2, 3)):
        z = tiles[i].resize((tw * zoom, tiles[i].height * zoom), Image.NEAREST)
        imgs.paste(z, (x, pad + 60))
        dd.text((x, pad + 60 + z.height + 10), TITLES[lv], font=kr(20), fill=BODY)
        x += tw * zoom + 72
    imgs.save(out_dir / "quarter-bound-thumbs-120.png", dpi=(300, 300))
    written.append(out_dir / "quarter-bound-thumbs-120.png")

    # ── 3. Lv.2 공구함 확대 ──────────────────────────────────────────────
    f2 = fronts[2]
    box = (int(f2.width * 0.28), int(f2.height * 0.50), int(f2.width * 0.97),
           int(f2.height * 0.99))
    crop = f2.crop(box)
    k = 1.6
    crop = crop.resize((int(crop.width * k), int(crop.height * k)), Image.LANCZOS)
    crop.save(out_dir / "quarter-bound-luv2-artzoom.png", dpi=(300, 300))
    written.append(out_dir / "quarter-bound-luv2-artzoom.png")

    # ── 4. 4면 랩 축소 시트 ──────────────────────────────────────────────
    scale = 0.19
    ws = [thumb(wraps[lv], int(wraps[lv].width * scale)) for lv in (1, 2, 3)]
    W = pad * 2 + max(w.width for w in ws) + 420
    H = pad * 2 + 70 + sum(w.height for w in ws) + 40 * 2
    sheet2 = Image.new("RGB", (W, H), (248, 245, 239))
    d2 = ImageDraw.Draw(sheet2)
    d2.text((pad, pad - 8), "KDP 4면 랩 — 뒷표지 + 책등 + 앞표지 (도련 0.125in 포함)",
            font=kr(30, True), fill=(30, 36, 40))
    y = pad + 56
    for lv in (1, 2, 3):
        sheet2.paste(ws[lv - 1], (pad, y))
        d2.text((pad + ws[lv - 1].width + 20, y + 10), TITLES[lv], font=kr(22, True), fill=BODY)
        y += ws[lv - 1].height + 40
    sheet2.save(out_dir / "quarter-bound-wraps.png", dpi=(300, 300))
    written.append(out_dir / "quarter-bound-wraps.png")
    return written


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="D안(쿼터바운드) 3권 시트 빌더")
    ap.add_argument("--front-dir", default="output/2026-12-05-quarter-bound")
    ap.add_argument("--out-dir", default="output/2026-12-05-quarter-bound")
    a = ap.parse_args(argv)
    for p in build(Path(a.front_dir), Path(a.out_dir)):
        print(p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
