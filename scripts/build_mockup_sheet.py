#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""패밀리룩 v2 3권 목업 시트 — build_cover.py로 그린 앞표지+책등을 한 장에 모은다.

    python3 scripts/build_mockup_sheet.py \
        --art-dir <art 폴더>            # art-lv1.png · art-lv2.png · art-lv3.png
        --out samples/2026-12-05-family-look-v2/family-look-3books-v2-final.png

`art-lv{1,2,3}.png` 가 없으면 팔레트 자리표시로 그린다(비교용으로는 충분하지만
표지 삽화가 아니다). 시트에는 ① 책 3권(책등+앞표지) ② 120px·88px 썸네일 스트립
③ 팔레트 칩 ④ 규격 한 줄이 들어간다.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import build_cover as bc

REPO = Path(__file__).resolve().parent.parent
SERIF = bc.FONT_DIR / bc.SERIF
SANS = bc.FONT_DIR / bc.SANS_MEDIUM
SANS_BOLD = bc.FONT_DIR / bc.SANS_BOLD
KR_FONT = Path("/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.otf")

PAGE_BG = (242, 234, 218)
BODY = (110, 97, 82)
MUTED = (138, 122, 100)
LINE = (203, 190, 170)

W, H = 1740, 1290
MARGIN = 56
GAP = 52


def kr(size: int) -> ImageFont.FreeTypeFont:
    if KR_FONT.is_file():
        return ImageFont.truetype(str(KR_FONT), size)
    return ImageFont.truetype(str(SANS), size)


def font(path: Path, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(path), size)


def thumb(img: Image.Image, w: int) -> Image.Image:
    return img.resize((w, max(1, round(img.height * w / img.width))), Image.LANCZOS)


def _fit_dpi(books) -> int:
    """시트 폭에 3권이 나란히 들어가는 dpi(책등+앞표지 폭 기준)."""
    widths_in = [b.trim_w + bc.BLEED_IN + bc.spine_in(b.pages) for b in books]
    avail = W - 2 * MARGIN - GAP * (len(books) - 1)
    return max(24, int(avail / sum(widths_in)))


def build(art_dir: Path | None, out: Path, dpi: int | None = None,
          label: str = "The Shop Window System — v2 「간판이 창 위에 걸린다」 (확정)",
          footer: str | None = None,
          surface: str = "그릴 3요소 — ① 전폭 잉크 간판(2.70in — 3권 공통, 아래 아치 꼬리 0.28in)",
          luxury: bool = True) -> Path:
    books = [bc.BOOKS[lv] for lv in (1, 2, 3)]
    dpi = dpi or _fit_dpi(books)
    arts = {}
    for book in books:
        p = art_dir / f"art-lv{book.level}.png" if art_dir else None
        arts[book.level] = str(p) if p and p.is_file() else None

    covers, fulls = {}, {}
    for book in books:
        cover = bc.FamilyLookCover(book, dpi=dpi, art=arts[book.level], luxury=luxury)
        covers[book.level] = cover
        fulls[book.level] = cover.render_front(with_spine=True)

    page = Image.new("RGB", (W, H), PAGE_BG)
    d = ImageDraw.Draw(page)
    d.text((MARGIN, 36), "WARM PAGE PRESS · FAMILY LOOK v3" if luxury else "WARM PAGE PRESS · FAMILY LOOK v2",
           font=kr(12), fill=BODY)
    d.text((MARGIN, 54), "One press, one window.", font=font(SERIF, 36), fill=bc.INK)
    d.text((MARGIN, 106), label, font=kr(22), fill=bc.INK)
    d.text((W - MARGIN, 46),
           "3 books · 2 trims · 1 brand\nLv.1 8.5×8.5in 88p · Lv.2·3 8.5×11in 108p\n2026-12-05 · build_cover.py 렌더",
           font=kr(11), fill=BODY, anchor="ra", align="right", spacing=6)

    total = sum(fulls[lv].width for lv in fulls) + GAP * 2
    x = (W - total) // 2
    top_y = 160
    base_y = top_y + max(f.height for f in fulls.values())
    for lv, full in fulls.items():
        page.paste(full, (x, base_y - full.height))
        cap_y = base_y + 16
        cx = x + full.width // 2
        book = bc.BOOKS[lv]
        d.text((cx, cap_y), f"LEVEL {lv}", font=font(SANS_BOLD, 10), fill=MUTED, anchor="ma")
        d.text((cx, cap_y + 18), book.full_title, font=font(SERIF, 24), fill=bc.INK, anchor="ma")
        d.text((cx, cap_y + 48), book.subtitle, font=font(SANS, 10), fill=BODY, anchor="ma")
        m = covers[lv].metrics()
        d.text((cx, cap_y + 68),
               f"8.5×{book.trim_h:g} in · {book.pages}p · 지배어 {m.title_pt:g}pt = {m.title_px_at_120:.1f}px @120",
               font=kr(10), fill=MUTED, anchor="ma")
        x += full.width + GAP

    ty = base_y + 112
    d.line([(MARGIN, ty), (W - MARGIN, ty)], fill=LINE, width=1)
    d.text((W // 2, ty + 8), "아마존 썸네일 120px · 3초 식별 테스트", font=kr(11), fill=BODY, anchor="ma")
    xs = W // 2 - 260
    for lv, full in fulls.items():
        t = thumb(full, 120)
        page.paste(t, (xs, ty + 32))
        d.text((xs + 60, ty + 32 + t.height + 4), f"Lv.{lv}", font=kr(10), fill=MUTED, anchor="ma")
        xs += 172
    t88 = thumb(fulls[2], 88)
    page.paste(t88, (xs + 10, ty + 38))
    d.text((xs + 54, ty + 38 + t88.height + 6), "Lv.2 · 88px", font=kr(10), fill=MUTED, anchor="ma")

    fy = ty + 32 + max(thumb(f, 120).height for f in fulls.values()) + 34
    d.line([(MARGIN, fy), (W - MARGIN, fy)], fill=LINE, width=1)
    chips = [("#F7F0E4", "CREAM"), ("#2A3D3F", "INK"), ("#AE5134", "LV.1"),
             ("#31536F", "LV.2"), ("#53734A", "LV.3")]
    cx = MARGIN
    for hexv, lab in chips:
        col = tuple(int(hexv[i:i + 2], 16) for i in (1, 3, 5))
        d.rectangle([cx, fy + 14, cx + 40, fy + 38], fill=col, outline=(200, 190, 172))
        d.text((cx + 20, fy + 42), lab, font=kr(9), fill=MUTED, anchor="ma")
        d.text((cx + 20, fy + 54), hexv, font=kr(9), fill=(150, 136, 116), anchor="ma")
        cx += 56
    m1, m3 = covers[1].metrics(), covers[3].metrics()
    m2 = covers[2].metrics()
    rule1 = (f"그릴 3요소 — ① 전폭 잉크 간판(8.5 × {bc.PLATE_IN:g}in — 3권 공통, 아래 아치 꼬리 0.28in)  "
             f"② 도련까지 차는 삽화(면적 {m1.art_area_pct:g}% / {m3.art_area_pct:g}%)  "
             f"③ 하단 띠 0.42in + 채운 원 1~3개")
    if luxury:
        rule1 = (f"표면 4층 — ① 간판·띠 종이결(Lv 표준편차 1.7) + 위→아래 명도 램프 +6→0  "
                 f"② 재단선 안쪽 0.16in 0.72pt 헤어라인(아치 추종)  "
                 f"③ 아치 접촉 그림자 11px 블러·20% (미채색 위는 45% 감쇠)  "
                 f"④ 삽화 채색부만 암부 −22 L (미채색 #F8F5EE 바이트 보존)")
    rule2 = (f"지배어 {m1.title_pt:g} / {m2.title_pt:g} / {m3.title_pt:g}pt → 120px에서 "
             f"{m1.title_px_at_120:.1f} / {m2.title_px_at_120:.1f} / {m3.title_px_at_120:.1f}px · "
             f"부제 {m2.subtitle_pt:g}pt SemiBold · 키커 {m2.kicker_pt:g}pt · "
             f"띠 {m1.band_pct:g}% / {m3.band_pct:g}% · 책등 0.198 / 0.243in")
    d.text((cx + 12, fy + 10), rule1, font=kr(11), fill=BODY)
    d.text((cx + 12, fy + 34), rule2, font=kr(11), fill=BODY)
    d.text((MARGIN, H - 30),
           footer or "Lv.3 《Fine Line Sanctuary》 + 부제 《Sunlit Greenhouse Coloring Book》 — 3권 부제에 `Coloring Book` 반영 (KDP 등록값·판권면·표지 동일 문자열)",
           font=kr(10), fill=MUTED)

    out.parent.mkdir(parents=True, exist_ok=True)
    page.save(out)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="패밀리룩 v2 3권 목업 시트")
    ap.add_argument("--art-dir", help="art-lv1.png · art-lv2.png · art-lv3.png 가 있는 폴더")
    ap.add_argument("--out", default=str(REPO / "samples/2026-12-05-family-look-v2/family-look-3books-v2-final.png"))
    ap.add_argument("--dpi", type=int, help="책을 그릴 dpi(기본: 시트 폭에 맞춰 자동)")
    ap.add_argument("--label", help="시트 부제(기본: v2 확정 문구)")
    ap.add_argument("--footer", help="시트 맨 아래 한 줄")
    ap.add_argument("--no-luxury", action="store_true", help="v2 표면(단색·그림자 없음)으로 그린다")
    args = ap.parse_args(argv)
    kw = {}
    if args.label:
        kw["label"] = args.label
    path = build(Path(args.art_dir) if args.art_dir else None, Path(args.out), args.dpi,
                 footer=args.footer, luxury=not args.no_luxury, **kw)
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
