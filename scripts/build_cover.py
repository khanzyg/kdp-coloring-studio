#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Warm Page Press 표지 빌더 — 패밀리룩 v2 「The Shop Window System」.

KDP 페이퍼백 표지 한 장(뒷표지 + 책등 + 앞표지)을 규격대로 그려 PDF(300dpi)와
PNG 미리보기로 저장한다. 규격의 출처는
`docs/04-decisions/2026-12-05-warm-page-press-family-look-v2.md` §2~§5 다.

쓰는 법
-------
    # 시범 3권 기본값 그대로 (Lv.3 → 8.5×11 · 108쪽 · Fine Line Sanctuary / Sunlit Greenhouse Coloring Book)
    python3 scripts/build_cover.py --level 3 --out output/cover-lv3.pdf --png output/cover-lv3.png

    # 삽화를 넣어서
    python3 scripts/build_cover.py --level 2 --art work/art-lv2.png --out output/cover-lv2.pdf

    # 앞표지만 (목업용)
    python3 scripts/build_cover.py --level 1 --front-only --png output/front-lv1.png

KDP 불변 제약(§2·§7-3)
-----------------------
- 도련 0.125in: 위·아래·바깥.  Cover Width = bleed + trim_w + spine + trim_w + bleed
- 책등 폭 = 쪽수 × 0.002252in(흰 종이) — 홀수 쪽수는 다음 짝수로 올린다(KDP 계산기와 같다).
- 뒷표지 우하단(책등 쪽) 바코드 자리 2.25 × 1.45in 는 비운다(흰색).
- 전폭 잉크 간판(#2A3D3F) + 아래 아치 꼬리 0.28in, 하단 레벨 띠 0.42in + 채운 원 1~3개.
- 300dpi(기본). PNG는 눈으로 보는 미리보기, PDF는 인쇄용.

이 스크립트는 Pillow만 쓴다(추가 설치 없음). 서체는 assets/fonts/ 의 OFL 4종.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Iterable, Sequence

from PIL import Image, ImageDraw, ImageFont

REPO = Path(__file__).resolve().parent.parent
FONT_DIR = REPO / "assets" / "fonts"

# ── 색 (§4) ────────────────────────────────────────────────────────────────
CREAM = (247, 240, 228)      # #F7F0E4
INK = (42, 61, 63)           # #2A3D3F
ACCENT = {1: (174, 81, 52), 2: (49, 83, 111), 3: (83, 115, 74)}   # #AE5134 · #31536F · #53734A

SERIF = "DMSerifDisplay-normal-400.ttf"
SANS_MEDIUM  = "DMSans-normal-500.ttf"
SANS_SEMIBOLD = "DMSans-normal-600.ttf"
SANS_BOLD = "DMSans-normal-700.ttf"

# KDP 종이별 1쪽 두께(in). 기본은 흑백·흰 종이.
PAPER_PER_PAGE = {
    "white": 0.002252,
    "cream": 0.0025,
    "groundwood": 0.00235,
    "standard_color": 0.002252,
    "premium_color": 0.002347,
}

# ── 패밀리룩 v2 기하 (§2, 재단선 기준 in) ──────────────────────────────────
BLEED_IN = 0.125
ARCH_IN = 0.28                # 간판 아래 모서리 아치(차양) 꼬리
BAND_IN = 0.42                # 하단 레벨 띠
PAD_X_IN = 0.50               # 판 안 좌우 여백
PAD_TOP_IN = 0.30             # 판 안 위 여백
TITLE_GAP_IN = 0.11           # 지배어 → 부제
DOT_DIA_IN = 0.105            # 띠의 레벨 원
DOT_GAP_IN = 0.075
DOT_RIGHT_IN = 0.42
BARCODE_W_IN, BARCODE_H_IN = 2.25, 1.45
BARCODE_MARGIN_IN = 0.25

# ── 타이포 (§3) ────────────────────────────────────────────────────────────
KICKER_TRACK = 0.20
BAND_TRACK = 0.15
WORDMARK_TRACK = 0.20
NUMBER_TRACK = 0.22
KICK_LEADING = 1.9
MAX_TITLE_PT = 76.0
SUB_PT = 11.0


@dataclass(frozen=True)
class Book:
    """시범 3권 확정값. 표지·판권면·KDP 등록값이 같은 문자열을 쓴다."""
    level: int
    kicker: str
    title: str
    subtitle: str
    band: str
    pages: int
    trim_w: float
    trim_h: float
    no: str

    @property
    def full_title(self) -> str:
        return f"{self.kicker.title()} {self.title}" if self.kicker else self.title


BOOKS: dict[int, Book] = {
    1: Book(1, "ROOMS IN", "Little Things",
            "Bold & Easy Miniature Rooms Coloring Book",
            "LEVEL 1 · 15–30 MIN", 88, 8.5, 8.5, "01"),
    2: Book(2, "THE WEEKEND", "Workshop",
            "Classic Cars, Tool Sheds & Cabin Coloring Book for Men",
            "LEVEL 2 · 60–90 MIN", 108, 8.5, 11.0, "02"),
    3: Book(3, "FINE LINE", "Sanctuary",
            "Sunlit Greenhouse Coloring Book",
            "LEVEL 3 · 100–180 MIN", 108, 8.5, 11.0, "03"),
}


# ── 계산 ──────────────────────────────────────────────────────────────────
def kdp_pages(pages: int) -> int:
    """KDP는 홀수 쪽수를 다음 짝수로 센다."""
    if pages <= 0:
        raise ValueError("pages must be positive")
    return pages if pages % 2 == 0 else pages + 1


def spine_in(pages: int, paper: str = "white") -> float:
    try:
        per_page = PAPER_PER_PAGE[paper]
    except KeyError as exc:
        raise ValueError(f"unknown paper {paper!r}; choose from {sorted(PAPER_PER_PAGE)}") from exc
    return round(kdp_pages(pages) * per_page, 6)


def cover_size_in(trim_w: float, trim_h: float, pages: int, paper: str = "white",
                  bleed: float = BLEED_IN) -> tuple[float, float]:
    """(폭, 높이) in — 뒷표지 + 책등 + 앞표지 + 도련."""
    return (round(bleed + trim_w + spine_in(pages, paper) + trim_w + bleed, 6),
            round(bleed + trim_h + bleed, 6))


def plate_in(trim_w: float, trim_h: float) -> float:
    """간판 판 높이(재단선 기준 in) — 8.5×11은 2.60, 8.5×8.5(정사각)은 2.68."""
    return 2.68 if abs(trim_w - trim_h) < 1e-6 else 2.60


def thumb_title_px(title_pt: float, trim_w: float, thumb_w: int = 120) -> float:
    """120px 썸네일에서 지배어의 글자 크기(px) — 목표 12px 이상."""
    return title_pt / 72.0 * (thumb_w / trim_w)


@dataclass
class Metrics:
    level: int
    title: str
    full_title: str
    subtitle: str
    trim_w: float
    trim_h: float
    pages: int
    spine_in: float
    cover_w_in: float
    cover_h_in: float
    dpi: int
    cover_px: tuple[int, int]
    kicker_pt: float
    title_pt: float
    subtitle_pt: float
    title_px_at_120: float
    art_area_pct: float
    band_pct: float
    plate_pct: float
    checks: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return asdict(self)


# ── 서체·글자 ─────────────────────────────────────────────────────────────
class Fonts:
    def __init__(self, font_dir: Path = FONT_DIR):
        self.dir = Path(font_dir)
        missing = [n for n in (SERIF, SANS_MEDIUM, SANS_SEMIBOLD, SANS_BOLD) if not (self.dir / n).is_file()]
        if missing:
            raise FileNotFoundError(
                f"서체가 없습니다: {', '.join(missing)} ({self.dir}) — assets/fonts/README.md 참고")
        self._cache: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}

    def px(self, name: str, pt: float, dpi: int) -> ImageFont.FreeTypeFont:
        size = max(6, int(round(pt * dpi / 72.0)))
        key = (name, size)
        if key not in self._cache:
            self._cache[key] = ImageFont.truetype(str(self.dir / name), size)
        return self._cache[key]


def _measure(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont,
             tracking_em: float = 0.0) -> float:
    if not text:
        return 0.0
    widths = sum(draw.textlength(ch, font=font) for ch in text)
    return widths + tracking_em * font.size * (len(text) - 1)


def draw_tracked(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, fill,
                 x: float, y: float, tracking_em: float = 0.0,
                 center_x: float | None = None, right_x: float | None = None) -> float:
    total = _measure(draw, text, font, tracking_em)
    if center_x is not None:
        x = center_x - total / 2
    if right_x is not None:
        x = right_x - total
    track = tracking_em * font.size
    for ch in text:
        draw.text((x, y), ch, font=font, fill=fill)
        x += draw.textlength(ch, font=font) + track
    return total


def _fit_pt(text: str, font_name: str, start_pt: float, avail_w: float, dpi: int,
            fonts: Fonts, draw: ImageDraw.ImageDraw, tracking_em: float = 0.0,
            min_pt: float = 6.0, step: float = 0.5) -> float:
    pt = start_pt
    while pt > min_pt:
        if _measure(draw, text, fonts.px(font_name, pt, dpi), tracking_em) <= avail_w:
            return pt
        pt -= step
    return min_pt


# ── 그리기 ────────────────────────────────────────────────────────────────
def _plate_mask(size: tuple[int, int], radius_px: int, bulge_px: int) -> Image.Image:
    """간판 실루엣: 위 사각(또는 둥근 모서리) + 아래로 볼록한 아치 꼬리.

    마스크 높이 = 판 높이. 아래 모서리는 폭 전체의 타원호라서 가운데가 가장 아래로
    0.28in 내려오고, 모서리는 그만큼 올라간다(차양 꼬리).
    """
    w, h = size
    s = 2
    mask = Image.new("L", (w * s, h * s), 0)
    d = ImageDraw.Draw(mask)
    body = max(1, h * s - bulge_px * s)
    if radius_px:
        d.rounded_rectangle([0, 0, w * s - 1, body - 1], radius=radius_px * s, fill=255)
    else:
        d.rectangle([0, 0, w * s - 1, body - 1], fill=255)
    if bulge_px:
        d.ellipse([0, h * s - 2 * bulge_px * s, w * s - 1, h * s - 1], fill=255)
    return mask.resize((w, h), Image.LANCZOS)


def _fill_crop(img: Image.Image, size: tuple[int, int], focus: float = 0.35) -> Image.Image:
    """비율을 맞춰 가운데를 채운다(도련까지 차게)."""
    tw, th = size
    ar_t = tw / th
    ar_s = img.width / img.height
    if ar_s > ar_t:
        nw = int(img.height * ar_t)
        img = img.crop(((img.width - nw) // 2, 0, (img.width + nw) // 2, img.height))
    elif ar_s < ar_t:
        nh = int(img.width / ar_t)
        top = int((img.height - nh) * focus)
        img = img.crop((0, top, img.width, top + nh))
    return img.resize((tw, th), Image.LANCZOS)


def _placeholder_art(size: tuple[int, int], accents: Sequence[tuple[int, int, int]]) -> Image.Image:
    """삽화가 없을 때 쓰는 자리표시 — 팔레트 그라데이션. 인쇄용이 아니다."""
    w, h = size
    img = Image.new("RGB", (max(1, w), max(1, h)), CREAM)
    d = ImageDraw.Draw(img)
    top, bottom = accents[0], CREAM
    for y in range(h):
        t = y / max(1, h - 1)
        col = tuple(int(top[i] * (1 - t) + bottom[i] * t) for i in range(3))
        d.line([(0, y), (w, y)], fill=col)
    return img


class FamilyLookCover:
    """패밀리룩 v2 표지 한 권."""

    def __init__(self, book: Book, *, dpi: int = 300, paper: str = "white",
                 bleed: float = BLEED_IN, art: str | Path | None = None,
                 back_copy: Iterable[str] | None = None, font_dir: Path = FONT_DIR):
        self.book = book
        self.dpi = dpi
        self.paper = paper
        self.bleed = bleed
        self.art_path = Path(art) if art else None
        self.back_copy = list(back_copy or [])
        self.fonts = Fonts(font_dir)
        self.spine = spine_in(book.pages, paper)
        self.trim_w, self.trim_h = book.trim_w, book.trim_h
        self.plate = plate_in(book.trim_w, book.trim_h)
        # 재단선 기준 x: 뒷표지 0 → 책등 → 앞표지
        self.front_x = self.bleed + self.trim_w + self.spine
        self.cover_w, self.cover_h = cover_size_in(self.trim_w, self.trim_h,
                                                   book.pages, paper, self.bleed)
        self._title_pt: float | None = None

    # in → px
    def p(self, v: float) -> int:
        return int(round(v * self.dpi))

    @property
    def accent(self):
        return ACCENT[self.book.level]

    # ── 글자 크기 결정 ────────────────────────────────────────────────────
    def _block_height_px(self, draw: ImageDraw.ImageDraw, title_pt: float,
                         kicker_pt: float, sub_pt: float) -> float:
        """판 안 글자 블록의 실제 높이(px) — 서체의 내림(descender)까지 센다."""
        b = self.book
        h = 0.0
        if b.kicker:
            h += kicker_pt * KICK_LEADING * self.dpi / 72
        f = self.fonts.px(SERIF, title_pt, self.dpi)
        bb = draw.textbbox((0, 0), b.title, font=f, anchor="ma")
        h += bb[3] - bb[1]
        if b.subtitle:
            h += self.p(TITLE_GAP_IN)
            sf = self.fonts.px(SANS_MEDIUM, sub_pt, self.dpi)
            bb = draw.textbbox((0, 0), b.subtitle, font=sf, anchor="ma")
            h += bb[3] - bb[1]
        return h

    def solve_type(self) -> tuple[float, float, float]:
        """(키커 pt, 지배어 pt, 부제 pt) — 판 안 폭·높이에 맞춘 최대값."""
        b = self.book
        dpi = self.dpi
        scratch = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        avail_w = (self.trim_w - 2 * PAD_X_IN) * dpi
        # 판 아래로 내려갈 수 있는 한계: 아치 꼬리 때문에 모서리는 높지만 가운데는 낮다.
        # 글자는 가운데 정렬이라 가장 낮은 지점(판 아래 모서리)에서 0.16in만 띄운다.
        usable_h = (self.plate - PAD_TOP_IN - 0.16) * dpi
        kick_base = {1: 15.0, 2: 16.0, 3: 13.0}.get(b.level, 14.0)
        kicker_pt = _fit_pt(b.kicker, SANS_SEMIBOLD, kick_base, avail_w, dpi,
                            self.fonts, scratch, KICKER_TRACK)
        sub_pt = SUB_PT
        if b.subtitle:
            sub_pt = _fit_pt(b.subtitle, SANS_MEDIUM, SUB_PT, avail_w, dpi, self.fonts, scratch,
                             tracking_em=0.015, min_pt=8.0)
        w_bound = MAX_TITLE_PT
        while w_bound > 16:
            if _measure(scratch, b.title, self.fonts.px(SERIF, w_bound, dpi)) <= avail_w:
                break
            w_bound -= 0.5
        title_pt = min(MAX_TITLE_PT, w_bound)
        while title_pt > 16 and self._block_height_px(scratch, title_pt, kicker_pt, sub_pt) > usable_h:
            title_pt -= 0.5
        title_pt = max(16.0, math.floor(title_pt * 2) / 2)
        self._title_pt = title_pt
        self._kicker_pt = kicker_pt
        self._sub_pt = sub_pt
        return kicker_pt, title_pt, sub_pt

    # ── 조각 ──────────────────────────────────────────────────────────────
    def _draw_plate(self, img: Image.Image, x0: int, w: int) -> ImageDraw.ImageDraw:
        """전폭 잉크 간판 판 + 아래 아치 꼬리. x0·w는 px, 판은 위 도련까지 찬다."""
        b = self.book
        dpi = self.dpi
        ph = self.p(self.bleed + self.plate)   # 파일 위 모서리 → 재단선 2.60/2.68in
        shape = _plate_mask((w, ph), 0, self.p(ARCH_IN))
        plate = Image.new("RGB", (w, ph), INK)
        img.paste(plate, (x0, 0), shape)
        draw = ImageDraw.Draw(img)
        cx = x0 + w / 2
        y = self.p(self.bleed + PAD_TOP_IN)
        if self.book.kicker:
            f = self.fonts.px(SANS_SEMIBOLD, self._kicker_pt, dpi)
            draw_tracked(draw, b.kicker, f, CREAM, 0, y, KICKER_TRACK, center_x=cx)
            y += self._kicker_pt * KICK_LEADING * dpi / 72
        title = b.title
        f = self.fonts.px(SERIF, self._title_pt, dpi)
        # 서체 내림(descender)까지 재고 부제를 그 아래 0.11in에 놓는다 — g·y 꼬리와 겹치지 않게
        bbox = draw.textbbox((cx, y), title, font=f, anchor="ma")
        draw.text((cx, y), title, font=f, fill=CREAM, anchor="ma")
        y = bbox[3]
        if b.subtitle:
            y += self.p(TITLE_GAP_IN)
            fs = self.fonts.px(SANS_MEDIUM, self._sub_pt, dpi)
            draw_tracked(draw, b.subtitle, fs, (243, 235, 222), 0, y, 0.015, center_x=cx)
        # 컬렉션 번호 — 판 우상단(키커 줄). 부제가 길어도 겹치지 않는 자리다.
        nf = self.fonts.px(SANS_SEMIBOLD, 8.5, dpi)
        draw_tracked(draw, f"No. {b.no}", nf, CREAM, 0,
                     self.p(self.bleed + PAD_TOP_IN) + nf.size * 0.35,
                     NUMBER_TRACK, right_x=x0 + w - self.p(self.bleed + PAD_X_IN))
        return draw

    def band_mid_px(self) -> float:
        """하단 띠의 세로 중심(px, 파일 좌표) — 원·라벨 검사에 쓴다."""
        y0 = self.p(self.bleed + self.trim_h - BAND_IN)
        y1 = self.p(self.bleed + self.trim_h + self.bleed) - 1
        return (y0 + y1) / 2

    def dot_geometry(self, band_width_px: int) -> tuple[float, int, int, float]:
        """띠의 레벨 원 3개 위치(px) — 왼쪽 끝·지름·간격·오른쪽 끝."""
        dia, gap = self.p(DOT_DIA_IN), self.p(DOT_GAP_IN)
        right = band_width_px - self.p(self.bleed + DOT_RIGHT_IN)
        left = right - (3 * dia + 2 * gap)
        return left, dia, gap, right

    def _draw_band(self, img: Image.Image, x0: int, x1: int, dots: bool = True) -> ImageDraw.ImageDraw:
        dpi = self.dpi
        y0 = self.p(self.bleed + self.trim_h - BAND_IN)
        y1 = self.p(self.bleed + self.trim_h + self.bleed) - 1
        draw = ImageDraw.Draw(img)
        draw.rectangle([x0, y0, x1, y1], fill=self.accent)
        mid = (y0 + y1) / 2
        lab_f = self.fonts.px(SANS_BOLD, 11.0, dpi)
        draw_tracked(draw, self.book.band, lab_f, CREAM, x0 + self.p(DOT_RIGHT_IN),
                     mid - lab_f.size * 0.62, BAND_TRACK)
        if dots:
            left, dia, gap, _ = self.dot_geometry(x1 + 1 - x0)
            left += x0
            for i in range(3):
                bx = left + i * (dia + gap)
                box = [bx, mid - dia / 2, bx + dia, mid + dia / 2]
                if i < self.book.level:
                    draw.ellipse(box, fill=CREAM)
                else:
                    draw.ellipse(box, outline=CREAM, width=max(1, self.p(1.4 / 72)))
            wm_f = self.fonts.px(SANS_BOLD, 7.5, dpi)
            draw_tracked(draw, "WARM PAGE PRESS", wm_f, CREAM, 0, mid - wm_f.size * 0.60,
                         WORDMARK_TRACK, right_x=left - self.p(0.30))
        return draw

    def _draw_art(self, img: Image.Image) -> None:
        """삽화: 앞표지 위 도련부터 띠 위까지, 좌우 도련까지(책등 쪽은 접힘선)."""
        size = (img.width, self.p(self.bleed + self.trim_h - BAND_IN))
        if self.art_path:
            art = Image.open(self.art_path).convert("RGB")
            art = _fill_crop(art, size)
        else:
            art = _placeholder_art(size, (self.accent, INK, CREAM))
        img.paste(art, (0, 0))

    def render_front(self, with_spine: bool = False) -> Image.Image:
        self.solve_type()
        x0 = self.p(self.front_x)
        w = self.p(self.cover_w) - x0
        h = self.p(self.cover_h)
        img = Image.new("RGB", (w, h), CREAM)
        self._draw_art(img)
        self._draw_plate(img, 0, w)
        self._draw_band(img, 0, w - 1)
        if with_spine:
            spine = self.render_spine()
            full = Image.new("RGB", (spine.width + w, h), CREAM)
            full.paste(spine, (0, 0))
            full.paste(img, (spine.width, 0))
            return full
        return img

    def render_spine(self, text: bool | None = None) -> Image.Image:
        """책등: 크림 + 하단 띠 + 레벨 눈금. 글자는 79쪽 이상 & 0.30in 이상일 때만."""
        self.solve_type()
        # 폭은 반올림 오차 없이 '접힘선 사이' 픽셀로 구한다(뒷표지+책등+앞표지 = 표지 전체)
        w = max(3, self.p(self.front_x) - self.p(self.bleed + self.trim_w))
        h = self.p(self.cover_h)
        img = Image.new("RGB", (w, h), CREAM)
        draw = ImageDraw.Draw(img)
        y0 = self.p(self.bleed + self.trim_h - BAND_IN)
        draw.rectangle([0, y0, w, h - 1], fill=self.accent)
        if text is None:
            text = self.book.pages >= 79 and self.spine >= 0.30
        if text:
            f = self.fonts.px(SANS_BOLD, 7.0, self.dpi)
            rot = Image.new("RGBA", (h - self.p(0.4), w), (0, 0, 0, 0))
            rd = ImageDraw.Draw(rot)
            rd.text(((h - self.p(0.4)) / 2, w / 2), self.book.full_title.upper(),
                    font=f, fill=CREAM, anchor="mm")
            rot = rot.rotate(90, expand=True)
            img.paste(rot, (0, self.p(0.2)), rot)
        dia = max(2, self.p(0.050))
        first = self.p(self.bleed + self.trim_h - BAND_IN) - self.p(0.13)
        for i in range(self.book.level):
            cy = first - i * self.p(0.075)
            draw.ellipse([(w - dia) // 2, cy - dia / 2, (w + dia) // 2, cy + dia / 2], fill=CREAM)
        return img

    def render_back(self) -> Image.Image:
        """뒷표지: 같은 잉크 간판 + 크림 면 + 바코드 자리 2.25×1.45in 비움."""
        self.solve_type()
        w = self.p(self.bleed + self.trim_w)
        h = self.p(self.cover_h)
        img = Image.new("RGB", (w, h), CREAM)
        # 간판 — 뒷표지에도 같은 시작선 0과 높이
        ph = self.p(self.bleed + self.plate)
        shape = _plate_mask((w, ph), 0, self.p(ARCH_IN))
        img.paste(Image.new("RGB", (w, ph), INK), (0, 0), shape)
        draw = ImageDraw.Draw(img)
        cx = w / 2
        y = self.p(self.bleed + PAD_TOP_IN + 0.18)
        wm = self.fonts.px(SANS_BOLD, 8.0, self.dpi)
        draw_tracked(draw, "WARM PAGE PRESS", wm, CREAM, 0, y, WORDMARK_TRACK, center_x=cx)
        y += wm.size * 1.9
        sf = self.fonts.px(SERIF, 22.0, self.dpi)
        draw.text((cx, y), "The Shop Window System", font=sf, fill=CREAM, anchor="ma")
        y += sf.size * 1.25
        lf = self.fonts.px(SANS_SEMIBOLD, 10.0, self.dpi)
        draw_tracked(draw, self.book.band, lf, CREAM, 0, y, BAND_TRACK, center_x=cx)
        # 본문(선택) — back_copy가 있으면 크림 면에 11pt로
        if self.back_copy:
            bf = self.fonts.px(SANS_MEDIUM, 11.0, self.dpi)
            tx, ty = self.p(PAD_X_IN + 0.20), self.p(self.bleed + self.plate + 0.60)
            max_w = w - 2 * tx
            line_h = bf.size * 1.45
            for line in self.back_copy:
                if line.strip() == "":
                    ty += line_h
                    continue
                words, cur = line.split(), ""
                for word in words:
                    trial = f"{cur} {word}".strip()
                    if _measure(draw, trial, bf) <= max_w:
                        cur = trial
                    else:
                        draw.text((tx, ty), cur, font=bf, fill=INK)
                        ty += line_h
                        cur = word
                if cur:
                    draw.text((tx, ty), cur, font=bf, fill=INK)
                    ty += line_h
        # 하단 띠 — 앞표지·책등과 같은 높이
        y0 = self.p(self.bleed + self.trim_h - BAND_IN)
        draw.rectangle([0, y0, w - 1, h - 1], fill=self.accent)
        # 바코드 자리: 뒷표지 우하단(책등 쪽) 0.25in 안쪽, 흰색
        bx1 = self.p(self.bleed + self.trim_w - BARCODE_MARGIN_IN)
        by1 = self.p(self.bleed + self.trim_h - BARCODE_MARGIN_IN)
        bx0 = bx1 - self.p(BARCODE_W_IN)
        by0 = by1 - self.p(BARCODE_H_IN)
        draw.rectangle([bx0, by0, bx1, by1], fill=(255, 255, 255))
        return img

    def render_wrap(self, guides: bool = False) -> Image.Image:
        back = self.render_back()
        spine = self.render_spine()
        front = self.render_front()
        w = back.width + spine.width + front.width
        full = Image.new("RGB", (w, self.p(self.cover_h)), CREAM)
        full.paste(back, (0, 0))
        full.paste(spine, (back.width, 0))
        full.paste(front, (back.width + spine.width, 0))
        if guides:
            d = ImageDraw.Draw(full)
            for x in (self.p(self.bleed), back.width, back.width + spine.width,
                      self.p(self.cover_w - self.bleed)):
                d.line([(x, 0), (x, full.height)], fill=(255, 0, 0), width=2)
            for y in (self.p(self.bleed), self.p(self.bleed + self.trim_h)):
                d.line([(0, y), (full.width, y)], fill=(255, 0, 0), width=2)
            bx1 = back.width - self.p(BARCODE_MARGIN_IN)
            by1 = self.p(self.bleed + self.trim_h - BARCODE_MARGIN_IN)
            d.rectangle([bx1 - self.p(BARCODE_W_IN), by1 - self.p(BARCODE_H_IN), bx1, by1],
                        outline=(0, 128, 255), width=2)
        return full

    # ── 계측 ──────────────────────────────────────────────────────────────
    def metrics(self) -> Metrics:
        kp, tp, sp = self.solve_type()
        art_h = self.trim_h - self.plate - BAND_IN
        return Metrics(
            level=self.book.level,
            title=self.book.title,
            full_title=self.book.full_title,
            subtitle=self.book.subtitle,
            trim_w=self.trim_w, trim_h=self.trim_h, pages=self.book.pages,
            spine_in=self.spine,
            cover_w_in=self.cover_w, cover_h_in=self.cover_h,
            dpi=self.dpi,
            cover_px=(self.p(self.cover_w), self.p(self.cover_h)),
            kicker_pt=round(kp, 1), title_pt=round(tp, 1), subtitle_pt=round(sp, 1),
            title_px_at_120=round(thumb_title_px(tp, self.trim_w), 2),
            art_area_pct=round(art_h / self.trim_h * 100, 1),
            band_pct=round(BAND_IN / self.trim_h * 100, 1),
            plate_pct=round(self.plate / self.trim_h * 100, 1),
            checks={
                "title_120px_ge_12": thumb_title_px(tp, self.trim_w) >= 12.0,
                "art_area_ge_target": art_h / self.trim_h >= (0.63 if self.trim_w == self.trim_h else 0.72),
                "band_le_5_5pct": BAND_IN / self.trim_h <= 0.055,
            },
        )


# ── CLI ───────────────────────────────────────────────────────────────────
def _back_copy(path: str | None) -> list[str] | None:
    if not path:
        return None
    return Path(path).read_text(encoding="utf-8").splitlines()


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Warm Page Press 패밀리룩 v2 표지 빌더 (KDP PDF/PNG)")
    ap.add_argument("--level", type=int, choices=sorted(BOOKS), default=3)
    ap.add_argument("--title", help="지배어(판에서 가장 큰 한 줄). 기본값은 확정 3권 값")
    ap.add_argument("--kicker", help="키커(지배어 위 작은 줄). 기본값은 확정 3권 값")
    ap.add_argument("--subtitle", help="부제 = KDP 부제 문자열")
    ap.add_argument("--pages", type=int, help="쪽수(책등 계산). 기본값은 권별 확정 쪽수")
    ap.add_argument("--trim", help="재단 크기 in, 예: 8.5x11 (기본값은 권별)")
    ap.add_argument("--paper", default="white", choices=sorted(PAPER_PER_PAGE))
    ap.add_argument("--dpi", type=int, default=300)
    ap.add_argument("--art", help="앞표지 삽화 PNG/JPG (없으면 팔레트 자리표시)")
    ap.add_argument("--back-copy", help="뒷표지 크림 면에 넣을 글(텍스트 파일, 줄바꿈 유지)")
    ap.add_argument("--font-dir", default=str(FONT_DIR))
    ap.add_argument("--out", help="인쇄용 PDF 경로")
    ap.add_argument("--png", help="전체(뒷표지+책등+앞표지) PNG 미리보기 경로")
    ap.add_argument("--front-out", help="앞표지만 PNG로 저장")
    ap.add_argument("--guides", action="store_true", help="재단선·바코드 자리 안내선(미리보기 전용)")
    ap.add_argument("--front-only", action="store_true", help="PDF 대신 앞표지만 만든다")
    ap.add_argument("--json", action="store_true", help="계측값만 JSON으로 출력")
    args = ap.parse_args(argv)

    book = BOOKS[args.level]
    if args.title or args.kicker or args.subtitle or args.pages or args.trim:
        tw, th = book.trim_w, book.trim_h
        if args.trim:
            try:
                tw_s, th_s = args.trim.lower().split("x")
                tw, th = float(tw_s), float(th_s)
            except ValueError:
                ap.error("--trim 은 8.5x11 형식입니다")
        book = Book(book.level, args.kicker if args.kicker is not None else book.kicker,
                    args.title if args.title else book.title,
                    args.subtitle if args.subtitle is not None else book.subtitle,
                    book.band, args.pages or book.pages, tw, th, book.no)

    cover = FamilyLookCover(book, dpi=args.dpi, paper=args.paper, art=args.art,
                            back_copy=_back_copy(args.back_copy), font_dir=Path(args.font_dir))
    metrics = cover.metrics()

    if args.json and not (args.out or args.png or args.front_out):
        print(json.dumps(metrics.as_dict(), ensure_ascii=False, indent=2))
        return 0

    if args.front_only:
        img = cover.render_front()
    else:
        img = cover.render_wrap(guides=args.guides)
    if args.png:
        Path(args.png).parent.mkdir(parents=True, exist_ok=True)
        img.save(args.png)
    if args.front_out:
        Path(args.front_out).parent.mkdir(parents=True, exist_ok=True)
        cover.render_front().save(args.front_out)
    if args.out and not args.front_only:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        img.save(args.out, "PDF", resolution=float(args.dpi))
    if not (args.png or args.out or args.front_out):
        ap.error("--out / --png / --front-out 중 하나는 필요합니다")

    print(json.dumps(metrics.as_dict(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
