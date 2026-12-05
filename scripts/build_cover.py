#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Warm Page Press 표지 빌더 — v2 「The Shop Window System」 + v4 D안(쿼터바운드).

두 아키텍처를 함께 만든다.

- `--arch shop-window`(기본, v2) : 상단 잉크 간판 + 아치 창 + 하단 레벨 띠
- `--arch quarter-bound`(D안, 2026-12-05 확정) : 좌측 0.85in 포목 띠 + 우 90% 풀블리드,
  심볼 02 + WPP 락업 · 책등 · 뒷표지 · 속표지 · KDP 4면 랩

KDP 페이퍼백 표지 한 장(뒷표지 + 책등 + 앞표지)을 규격대로 그려 PDF(300dpi)와
PNG 미리보기로 저장한다. v2 규격의 출처는
`docs/04-decisions/2026-12-05-warm-page-press-family-look-v2.md` §2~§5,
D안은 `docs/04-decisions/2026-12-05-warm-page-press-family-look-v4-quarter-bound.md` 다.

쓰는 법
-------
    # 시범 3권 기본값 그대로 (Lv.3 → 8.5×11 · 108쪽 · Fine Line Sanctuary / Sunlit Greenhouse Coloring Book)
    python3 scripts/build_cover.py --level 3 --out output/cover-lv3.pdf --png output/cover-lv3.png

    # 삽화를 넣어서
    python3 scripts/build_cover.py --level 2 --art work/art-lv2.png --out output/cover-lv2.pdf

    # D안(쿼터바운드) 4면 랩 + 앞/책등/뒤/속표지
    python3 scripts/build_cover.py --arch quarter-bound --level 2 --dpi 300 \
        --art samples/2026-12-05-quarter-bound/art/art-lv2.png \
        --out output/cover-lv2-wrap.pdf --png output/cover-lv2-wrap.png \
        --front-out output/cover-lv2-front.png --spine-out output/cover-lv2-spine.png \
        --back-out output/cover-lv2-back.png --titlepage-out output/cover-lv2-title.png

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
import random
import sys
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Iterable, Sequence

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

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

# ── 패밀리룩 v2 기하 (§2·§12, 재단선 기준 in) ──────────────────────────────
BLEED_IN = 0.125
ARCH_IN = 0.28                # 간판 아래 모서리 아치(차양) 꼬리
PLATE_IN = 2.70               # 간판 높이 — 세 권 공통(§12에서 2.68/2.60 → 2.70 통일)
BAND_IN = 0.42                # 하단 레벨 띠
PAD_X_IN = 0.50               # 판 안 좌우 여백(부제 기준)
TITLE_PAD_X_IN = 0.45         # 지배어 좌우 안전 여백 — 부제보다 넓게 써서 크게 키운다
PAD_TOP_IN = 0.28             # 판 안 위 여백(키커 잉크 윗선)
PAD_BOTTOM_IN = 0.30          # 부제 내림(descender) → 판 아래(아치 바닥) 여백
KICK_TITLE_GAP_IN = 0.12      # 키커 잉크 아래 → 지배어 잉크 위
TITLE_GAP_IN = 0.08           # 지배어 잉크 아래 → 부제 잉크 위
DOT_DIA_IN = 0.105            # 띠의 레벨 원
DOT_GAP_IN = 0.075
DOT_RIGHT_IN = 0.42
BARCODE_W_IN, BARCODE_H_IN = 2.25, 1.45
BARCODE_MARGIN_IN = 0.25

# ── 타이포 (§3·§12) ────────────────────────────────────────────────────────
KICKER_TRACK = 0.20
BAND_TRACK = 0.15
WORDMARK_TRACK = 0.20
NUMBER_TRACK = 0.22
SUB_TRACK = 0.015
KICK_PT = 14.0                # 세 권 공통(이전 15/16/13 → 통일)
MAX_TITLE_PT = 104.0          # 이전 76pt 상한 → 104pt
SUB_PT = 16.0                 # 이전 11pt → 16pt(600 SemiBold)
SUB_MIN_PT = 14.0
ART_MIN_PCT = 0.62            # 삽화 면적 하한(세 권 공통, §12)
SUB_ARCH_CLEAR_IN = 0.15      # 부제 잉크 바닥 ~ 그 아래 아치 곡선 최소 여백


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
    """간판 판 높이(재단선 기준 in) — **판형과 무관하게 2.70in 하나**로 통일(§12).

    2026-12-05 이전에는 8.5×8.5 2.68 / 8.5×11 2.60 이었다. 2번(Lv.2) 간판 안
    글자 블록이 판 아래 아치에 붙어 보인 원인이 이 0.08in 차이와 위 고정(top-anchored)
    조판에 있었다. 지금은 세 권이 같은 판 높이를 쓰고, 글자 블록은 키커 줄(위)과
    부제 줄(아래)을 판 안에 고정한 뒤 지배어만 그 사이를 채운다.
    """
    del trim_w, trim_h          # 판형별 예외 없음 — 서명은 호출부 호환용
    return PLATE_IN


def thumb_title_px(title_pt: float, trim_w: float, thumb_w: int = 120) -> float:
    """120px 썸네일에서 지배어의 글자 크기(px) — 목표 16px 이상(§12)."""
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
    subtitle_px_at_120: float
    plate_in: float
    art_area_pct: float
    band_pct: float
    plate_pct: float
    checks: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class TypeLayout:
    """간판 안 글자 세 줄의 자리(px, 파일 좌표)와 크기(pt). """
    kicker_pt: float
    title_pt: float
    sub_pt: float
    kicker_y: float      # 키커 윗선(anchor 'la')
    title_y: float       # 지배어 그리기 y(anchor 'ma' = 어센더선)
    sub_y: float         # 부제 윗선(anchor 'la')
    sub_bottom: float    # 부제 내림(descender) 바닥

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


def _blank_edges(img: Image.Image, tol: int = 0, ratio: float = 0.97,
                 cap: float = 0.40) -> tuple[int, int, int, int]:
    """생성 삽화 가장자리의 빈 크림 여백 두께(px) — (위, 아래, 왼, 오른).

    2026-12-05: `art-lv2.png` 는 위 29%가 빈 크림면이었다. 간판이 덮지 못한 그 띠가
    Lv.2에만 창과 간판 사이 0.25in 크림 틈을 만들었고, 1·3권은 틈이 0.02in였다
    (목업에서 2번 간판만 떠 보인 두 번째 원인). 완전히 빈 행·열만(97% 이상 크림)
    잘라낸다 — 실제 그림 속 크림색 면은 잘리지 않는다.
    """
    del tol
    small = img.copy()
    small.thumbnail((360, 360), Image.BILINEAR)
    w, h = small.size
    px = small.load()

    def is_cream(p) -> bool:
        return min(p) >= 224 and (max(p) - min(p)) <= 22

    def row_blank(y: int) -> bool:
        return sum(1 for x in range(w) if is_cream(px[x, y])) / w >= ratio

    def col_blank(x: int) -> bool:
        return sum(1 for y in range(h) if is_cream(px[x, y])) / h >= ratio

    top = 0
    while top < int(h * cap) and row_blank(top):
        top += 1
    bottom = 0
    while bottom < int(h * cap) and row_blank(h - 1 - bottom):
        bottom += 1
    left = 0
    while left < int(w * cap) and col_blank(left):
        left += 1
    right = 0
    while right < int(w * cap) and col_blank(w - 1 - right):
        right += 1
    sx, sy = img.width / w, img.height / h
    return int(top * sy), int(bottom * sy), int(left * sx), int(right * sx)


def _crop_focus(img: Image.Image, size: tuple[int, int], hidden_frac: float,
                default: float = 0.35) -> float:
    """세로 크롭 초점 — 빈 위 여백이 **간판 뒤로** 들어가 창이 그림에서 시작하게 만든다.

    2026-12-05: `art-lv2.png`는 위 29%가 빈 크림면이었다. 기본 초점(0.35)으로는 그 띠의
    0.25in가 간판 아래로 남아 Lv.2만 창과 간판 사이에 크림 틈이 생겼다(1·3권 0.02in).
    그림을 확대하거나 좌우를 잘라내지 않고, 초점만 옮겨 빈 띠를 간판 뒤로 밀어 넣는다.
    """
    tw, th = size
    ar_t = tw / th
    if img.width / img.height >= ar_t or img.height <= 1:
        return default                      # 가로 크롭 — 세로 초점이 없다
    slack = img.height - int(img.width / ar_t)
    if slack <= 1:
        return default
    top = _blank_edges(img)[0]
    if top <= 0:
        return default
    want = (top - int(img.width / ar_t) * hidden_frac) / slack
    return min(1.0, max(0.0, want))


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
        self._type_cache: tuple[float, float, float] | None = None
        self._layout_cache: TypeLayout | None = None

    # in → px
    def p(self, v: float) -> int:
        return int(round(v * self.dpi))

    @property
    def accent(self):
        return ACCENT[self.book.level]

    # ── 글자 크기 결정 ────────────────────────────────────────────────────
    def _text_h_px(self, draw: ImageDraw.ImageDraw, text: str, font_name: str, pt: float,
                   dpi: int | None = None) -> float:
        """한 줄의 실제 글자 높이(px) — 위아래 여백이 아니라 잉크의 위·아래 끝."""
        f = self.fonts.px(font_name, pt, dpi or self.dpi)
        bb = draw.textbbox((0, 0), text, font=f, anchor="la")
        return bb[3] - bb[1]

    def solve_type(self) -> tuple[float, float, float]:
        """(키커 pt, 지배어 pt, 부제 pt) — 간판 안 폭·높이에 맞춘 최대값.

        키커·부제는 판 안에서 차지하는 줄이 고정이라 크기도 고정에 가깝고(폭이 넘칠 때만
        줄인다), 지배어만 남는 높이를 채운다. 지배어는 부제보다 넓은 여백(0.45in)을 써서
        폭 한계까지 키운다 — 3권 모두 88pt 이상, 120px에서 17px 이상이 목표다(§12).

        측정은 항상 300dpi(인쇄 기준)로 한다. 목업 시트는 책을 낮은 dpi로 그리므로,
        렌더 dpi로 재면 반올림 때문에 같은 책이 97.5pt/98pt로 달라진다(2026-12-05).
        """
        if self._type_cache is not None:
            return self._type_cache
        b = self.book
        mdpi = 300
        scratch = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        avail_title_w = (self.trim_w - 2 * TITLE_PAD_X_IN) * mdpi
        avail_sub_w = (self.trim_w - 2 * PAD_X_IN) * mdpi
        kicker_pt = _fit_pt(b.kicker, SANS_SEMIBOLD, KICK_PT, avail_title_w, mdpi,
                            self.fonts, scratch, KICKER_TRACK)
        sub_pt = SUB_PT
        if b.subtitle:
            sub_pt = _fit_pt(b.subtitle, SANS_SEMIBOLD, SUB_PT, avail_sub_w, mdpi, self.fonts,
                             scratch, tracking_em=SUB_TRACK, min_pt=SUB_MIN_PT)
        sub_h = (self._text_h_px(scratch, b.subtitle, SANS_SEMIBOLD, sub_pt, mdpi)
                 if b.subtitle else 0.0)
        kick_h = (self._text_h_px(scratch, b.kicker, SANS_SEMIBOLD, kicker_pt, mdpi)
                  if b.kicker else 0.0)
        # 판 아래로 내려갈 수 있는 한계 — 잉크(실제 글자) 기준으로 높이를 잡는다.
        zone = ((self.plate - PAD_TOP_IN - PAD_BOTTOM_IN) * mdpi - kick_h
                - (KICK_TITLE_GAP_IN + (TITLE_GAP_IN if b.subtitle else 0.0)) * mdpi - sub_h)
        title_pt = MAX_TITLE_PT
        while title_pt > 16:
            fits_w = _measure(scratch, b.title, self.fonts.px(SERIF, title_pt, mdpi)) <= avail_title_w
            fits_h = self._text_h_px(scratch, b.title, SERIF, title_pt, mdpi) <= zone
            if fits_w and fits_h:
                break
            title_pt -= 0.5
        title_pt = max(16.0, math.floor(title_pt * 2) / 2)
        self._type_cache = (kicker_pt, title_pt, sub_pt)
        return self._type_cache

    def layout(self) -> "TypeLayout":
        """간판 안 세 줄의 자리(px) — 키커 줄을 위에, 부제 줄을 아래에 고정한다.

        세 권이 같은 판 높이를 쓰므로 키커 윗선·부제 아랫선이 권마다 같은 높이에 선다.
        (= 목업에서 3권을 나란히 놓았을 때 글자 줄이 어긋나지 않는다.) 지배어는 그 사이
        구간의 광학 중심에 놓는다 — 폭 때문에 작아진 권은 위아래 여백이 반씩 늘어난다.
        """
        if self._layout_cache is not None:
            return self._layout_cache
        kp, tp, sp = self.solve_type()
        dpi = self.dpi
        scratch = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        kick_top = (self.bleed + PAD_TOP_IN) * dpi
        if self.book.kicker:
            kb = scratch.textbbox((0, 0), self.book.kicker,
                                  font=self.fonts.px(SANS_SEMIBOLD, kp, dpi), anchor="la")
            kicker_y = kick_top - kb[1]
            kick_bottom = kicker_y + kb[3]
        else:
            kicker_y, kick_bottom = kick_top, kick_top
        sub_bottom = (self.bleed + self.plate - PAD_BOTTOM_IN) * dpi
        sub_y, sub_top = sub_bottom, sub_bottom
        if self.book.subtitle:
            sb = scratch.textbbox((0, 0), self.book.subtitle,
                                  font=self.fonts.px(SANS_SEMIBOLD, sp, dpi), anchor="la")
            sub_y = sub_bottom - sb[3]
            sub_top = sub_y + sb[1]
        zone_top = kick_bottom + (self.p(KICK_TITLE_GAP_IN) if self.book.kicker else 0)
        zone_bottom = sub_top - (self.p(TITLE_GAP_IN) if self.book.subtitle else 0)
        tb = scratch.textbbox((0, 0), self.book.title,
                              font=self.fonts.px(SERIF, tp, dpi), anchor="ma")
        h = tb[3] - tb[1]
        title_ink_top = zone_top + max(0.0, (zone_bottom - zone_top - h) / 2)
        title_y = title_ink_top - tb[1]
        self._layout_cache = TypeLayout(kicker_pt=kp, title_pt=tp, sub_pt=sp,
                                        kicker_y=kicker_y, title_y=title_y,
                                        sub_y=sub_y, sub_bottom=sub_bottom)
        return self._layout_cache

    def plate_half_width_in(self, y_in: float) -> float:
        """재단선 기준 y(in)에서 간판이 차 있는 폭의 절반(in) — 아래 아치 곡선."""
        body = self.plate - ARCH_IN
        if y_in <= body:
            return self.trim_w / 2.0
        if y_in >= self.plate:
            return 0.0
        t = (y_in - body) / ARCH_IN
        return self.trim_w / 2.0 * math.sqrt(max(0.0, 1.0 - t * t))

    def plate_bottom_in(self, x_from_center_in: float) -> float:
        """재단선 기준 x(가운데에서 잰 거리, in) 아래에서 간판이 끝나는 y(in)."""
        half = self.trim_w / 2.0
        body = self.plate - ARCH_IN
        if abs(x_from_center_in) >= half:
            return body
        t = abs(x_from_center_in) / half
        return body + ARCH_IN * math.sqrt(max(0.0, 1.0 - t * t))

    # ── 조각 ──────────────────────────────────────────────────────────────
    def _draw_plate(self, img: Image.Image, x0: int, w: int) -> ImageDraw.ImageDraw:
        """전폭 잉크 간판 판 + 아래 아치 꼬리. x0·w는 px, 판은 위 도련까지 찬다."""
        b = self.book
        dpi = self.dpi
        ph = self.p(self.bleed + self.plate)   # 파일 위 모서리 → 재단선 2.70in(3권 공통)
        shape = _plate_mask((w, ph), 0, self.p(ARCH_IN))
        plate = Image.new("RGB", (w, ph), INK)
        img.paste(plate, (x0, 0), shape)
        draw = ImageDraw.Draw(img)
        cx = x0 + w / 2
        lay = self.layout()
        kick_f = None
        if b.kicker:
            kick_f = self.fonts.px(SANS_SEMIBOLD, lay.kicker_pt, dpi)
            draw_tracked(draw, b.kicker, kick_f, CREAM, 0, lay.kicker_y, KICKER_TRACK, center_x=cx)
        f = self.fonts.px(SERIF, lay.title_pt, dpi)
        draw.text((cx, lay.title_y), b.title, font=f, fill=CREAM, anchor="ma")
        if b.subtitle:
            fs = self.fonts.px(SANS_SEMIBOLD, lay.sub_pt, dpi)
            draw_tracked(draw, b.subtitle, fs, (243, 235, 222), 0, lay.sub_y, SUB_TRACK, center_x=cx)
        # 컬렉션 번호 — 판 우상단, 키커 줄의 광학 중심에 맞춘다(부제가 길어도 겹치지 않는다).
        nf = self.fonts.px(SANS_SEMIBOLD, 8.5, dpi)
        nb = draw.textbbox((0, 0), f"No. {b.no}", font=nf, anchor="la")
        if kick_f is not None:
            kb = draw.textbbox((0, 0), b.kicker, font=kick_f, anchor="la")
            row_center = lay.kicker_y + (kb[1] + kb[3]) / 2
        else:
            row_center = lay.kicker_y + nf.size / 2
        draw_tracked(draw, f"No. {b.no}", nf, CREAM, 0, row_center - (nb[1] + nb[3]) / 2,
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
            hidden = self.plate / (self.bleed + self.trim_h - BAND_IN)   # 간판이 가리는 비율
            art = _fill_crop(art, size, focus=_crop_focus(art, size, hidden))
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
        lay = self.layout()
        art_h = self.trim_h - self.plate - BAND_IN
        scratch = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        sub_w_in = (_measure(scratch, self.book.subtitle,
                             self.fonts.px(SANS_SEMIBOLD, sp, self.dpi), SUB_TRACK) / self.dpi
                    if self.book.subtitle else 0.0)
        sub_bottom_in = lay.sub_bottom / self.dpi - self.bleed
        arch_bottom_in = self.plate_bottom_in(sub_w_in / 2.0)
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
            subtitle_px_at_120=round(thumb_title_px(sp, self.trim_w), 2),
            plate_in=self.plate,
            art_area_pct=round(art_h / self.trim_h * 100, 1),
            band_pct=round(BAND_IN / self.trim_h * 100, 1),
            plate_pct=round(self.plate / self.trim_h * 100, 1),
            checks={
                "title_120px_ge_16": thumb_title_px(tp, self.trim_w) >= 16.0,
                "title_pt_ge_88": tp >= 88.0,
                "subtitle_pt_ge_14": sp >= SUB_MIN_PT,
                "art_area_ge_target": art_h / self.trim_h >= ART_MIN_PCT,
                "band_le_5_5pct": BAND_IN / self.trim_h <= 0.055,
                "subtitle_clear_of_arch": (arch_bottom_in - sub_bottom_in) >= SUB_ARCH_CLEAR_IN,
            },
        )


# ══ D안 · 쿼터바운드 (2026-12-05 확정 — 4대장 회의 job_3bc6ae705a46) ══════════
#
# D안은 v2 「The Shop Window System」(상단 잉크 간판 + 아치 창 + 하단 띠)을 쓰지
# 않는다. 좌측 0.85in 레벨색 포목(리넨) 띠가 책등에서 앞표지로 이어지고, 나머지
# 90%는 삽화가 위·아래·바깥 도련까지 차는 쿼터바운드 양장 형태다. 확정 근거는
# docs/04-decisions/2026-12-05-warm-page-press-family-look-v4-quarter-bound.md.
#
#   앞표지  0.85in 띠 + 삽화(풀블리드) — 띠 위 N° 0n, 띠 아래 심볼 02 + WPP
#   책등    레벨색 전체 · 위 LV 0n · 가운데 제목 · 아래 WPP (Montserrat Bold)
#   뒷표지  크림 + 책등 쪽 0.15in 힌지 + 좌하 로고 + 우하 KDP 바코드 자리
#   속표지  크림 + 세리프 제목 + 하단 심볼/WPP 락업
QUARTER_BAND_IN = 0.85
QUARTER_HINGE_IN = 0.15
QUARTER_DARK = (0x1E, 0x24, 0x28)          # 속표지·뒷표지 잉크
QUARTER_SPINE_INK = (0xF8, 0xF4, 0xEC)     # 책등 크림 (KDP 대비)
QUARTER_TITLE_TOP_IN = 0.50                # 키커 잉크 윗선(재단선 기준)
QUARTER_TITLE_X_IN = 0.58                  # 띠 오른쪽 → 글자 왼쪽
QUARTER_TITLE_RIGHT_IN = 0.72              # 글자 오른쪽 안전 여백
QUARTER_ART_TOP_DEFAULT = 0.28             # 삽화가 시작하는 높이(제목 여백) 기본값 — 세로
QUARTER_ART_TOP_SQUARE = 0.315             # 정사각(Lv.1)은 같은 0.85in 띠라 제목 자리가 짧다
QUARTER_ART_GAP_IN = 0.38                  # 글자 블록 바닥 ~ 삽화 시작
QUARTER_KICK_PT = 9.0
QUARTER_SUB_PT = 8.6
QUARTER_MIN_PT = 7.2
QUARTER_MAX_BIG_PT = 112.0
QUARTER_RULE_W_IN = 0.52
QUARTER_LOCK = dict(sym_in=0.45, wm_pt=7.5, wm_track=0.226, gap_px=22, bottom_in=0.333)
QUARTER_SPINE = dict(title_pt=8.75, title_track=0.10, lv_pt=9.0, lv_track=0.14,
                     wpp_pt=9.0, wpp_track=0.14, top_in=0.45, bottom_in=0.40,
                     safe_in=0.0625)       # KDP 책등 안전 여백
QUARTER_MIN_READABLE_PT = 7.0              # 이보다 작으면 책등 글자를 넣지 않는다
QUARTER_SEED = 20261205                  # 고정 시드: 같은 입력 → 같은 출력
SYMBOL_DIR = REPO / "assets" / "branding"
SYMBOL_CREAM = "wpp-symbol-02-cream.png"
SYMBOL_DARK = "wpp-symbol-02-dark.png"
CORMORANT_LIGHT = "CormorantGaramond-normal-300.ttf"
CORMORANT_MEDIUM = "CormorantGaramond-normal-500.ttf"
INTER_REGULAR = "Inter-normal-400.ttf"
INTER_SEMIBOLD = "Inter-normal-600.ttf"
MONTSERRAT_SEMIBOLD = "Montserrat-normal-600.ttf"
MONTSERRAT_BOLD = "Montserrat-normal-700.ttf"

# D안 3권의 조판 문자열 — 지배어를 두 단어로 나눠 앞줄(작게)·뒤줄(크게)로 쓴다.
QUARTER_TITLES: dict[int, dict] = {
    1: dict(small="Rooms in", big="Little Things",
            subtitle="BOLD & EASY MINIATURE ROOMS COLORING BOOK", minutes="15–30 MIN"),
    2: dict(small="The Weekend", big="Workshop",
            subtitle="CLASSIC CARS, TOOL SHEDS & CABIN COLORING BOOK", minutes="60–90 MIN"),
    3: dict(small="Fine Line", big="Sanctuary",
            subtitle="SUNLIT GREENHOUSE COLORING BOOK", minutes="100–180 MIN"),
}
SOFT_INK = (80, 90, 88)
FAINT_INK = (104, 111, 108)


def _ink_box(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont,
             tracking_em: float = 0.0) -> tuple[float, float, float, float]:
    """베이스라인 원점 기준 실제 잉크 박스 (x0, 위, x1, 아래) — 글리프를 그려 잰다."""
    if not text:
        return (0.0, 0.0, 0.0, 0.0)
    asc, desc = font.getmetrics()
    w = int(_measure(draw, text, font, tracking_em)) + font.size + 16
    h = asc + desc + 24
    img = Image.new("L", (max(8, w), max(8, h)), 0)
    d = ImageDraw.Draw(img)
    x = 8.0
    for ch in text:
        d.text((x, 8 + asc), ch, font=font, fill=255, anchor="ls")
        x += draw.textlength(ch, font=font) + tracking_em * font.size
    bb = img.getbbox()
    if bb is None:
        return (0.0, 0.0, 0.0, 0.0)
    return (bb[0] - 8, bb[1] - (8 + asc), bb[2] - 8, bb[3] - (8 + asc))


def draw_baseline_tracked(draw: ImageDraw.ImageDraw, text: str, font, fill, x: float,
                          baseline: float, tracking_em: float = 0.0,
                          center_x: float | None = None) -> float:
    """글자마다 자간을 넣어 베이스라인에 그린다. 잉크 폭을 돌려준다."""
    box = _ink_box(draw, text, font, tracking_em)
    width = box[2] - box[0]
    if center_x is not None:
        x = center_x - (box[0] + box[2]) / 2
    else:
        x = x - box[0]
    track = tracking_em * font.size
    for ch in text:
        draw.text((x, baseline), ch, font=font, fill=fill, anchor="ls")
        x += draw.textlength(ch, font=font) + track
    return width


def draw_ink_top(draw: ImageDraw.ImageDraw, text: str, font, fill, ink_top: float,
                 center_x: float | None = None, left: float | None = None,
                 tracking_em: float = 0.0) -> tuple[float, float, float, float]:
    """잉크의 윗선이 정확히 ink_top 에 오도록 그린다 (자간 지원). 잉크 상자를 돌려준다."""
    box = _ink_box(draw, text, font, tracking_em)
    baseline = ink_top - box[1]
    x = 0.0 if left is None else left
    if center_x is not None:
        x = center_x - (box[0] + box[2]) / 2
    track = tracking_em * font.size
    for ch in text:
        draw.text((x - box[0], baseline), ch, font=font, fill=fill, anchor="ls")
        x += draw.textlength(ch, font=font) + track
    return box


def _symbol(path: Path, height_px: int) -> Image.Image:
    """심볼 PNG(투명 여백 포함 정사각)를 높이 기준으로 줄인다. 가로는 잉크 비율대로."""
    im = Image.open(path).convert("RGBA")
    bb = im.split()[3].getbbox()
    if bb:
        im = im.crop(bb)
    w = max(1, int(round(height_px * im.width / im.height)))
    return im.resize((w, height_px), Image.LANCZOS)


class QuarterBoundCover:
    """D안(쿼터바운드) 표지 한 권 — 앞·책등·뒤·속표지 + KDP 4면 랩."""

    def __init__(self, book: Book, *, dpi: int = 300, paper: str = "white",
                 bleed: float = BLEED_IN, art: str | Path | None = None,
                 back_copy: Iterable[str] | None = None, font_dir: Path = FONT_DIR,
                 art_top_in: float | None = None):
        self.book = book
        self.copy = QUARTER_TITLES[book.level]
        self.dpi = dpi
        self.paper = paper
        self.bleed = bleed
        self.art_path = Path(art) if art else None
        self.back_copy = list(back_copy or [])
        self.fonts = Fonts(font_dir)
        self.trim_w, self.trim_h = book.trim_w, book.trim_h
        self.spine = spine_in(book.pages, paper)
        self.front_x = self.bleed + self.trim_w + self.spine
        self.cover_w, self.cover_h = cover_size_in(self.trim_w, self.trim_h,
                                                   book.pages, paper, self.bleed)
        self._art_top_override = art_top_in
        self._art_top: float | None = None
        self._layout: dict | None = None
        self._linen_cache: dict = {}
        self._check_fonts()

    # ── 단위 ──────────────────────────────────────────────────────────────
    def p(self, v: float) -> int:
        return int(round(v * self.dpi))

    @property
    def accent(self):
        return ACCENT[self.book.level]

    def _check_fonts(self) -> None:
        need = [CORMORANT_LIGHT, CORMORANT_MEDIUM, INTER_REGULAR, INTER_SEMIBOLD,
                MONTSERRAT_SEMIBOLD, MONTSERRAT_BOLD]
        missing = [n for n in need if not (self.fonts.dir / n).is_file()]
        if missing:
            raise FileNotFoundError(f"D안 서체가 없습니다: {', '.join(missing)} ({self.fonts.dir})")
        for name in (SYMBOL_CREAM, SYMBOL_DARK):
            if not (SYMBOL_DIR / name).is_file():
                raise FileNotFoundError(f"WPP 심볼이 없습니다: {SYMBOL_DIR / name}")

    # ── 삽화 위 여백 ──────────────────────────────────────────────────────
    def art_top_in(self) -> float:
        """삽화가 실제로 시작하는 높이(in, 재단선 기준) — 제목이 앉는 크림 여백의 끝.

        생성 삽화는 위 27%를 비우라고 요청하지만 모델마다 조금씩 다르다. 그래서
        파일을 직접 재서 첫 '그림 행'을 찾는다. 왼쪽 14%(포목 띠에 덮이는 구간)는
        세지 않는다 — 띠 뒤의 벽 무늬가 제목 여백을 침범한 것으로 읽히면 안 된다.
        """
        if self._art_top is not None:
            return self._art_top
        default = (QUARTER_ART_TOP_SQUARE if abs(self.trim_w - self.trim_h) < 1e-9
                   else QUARTER_ART_TOP_DEFAULT)
        value = self._art_top_override if self._art_top_override is not None else default
        if self._art_top_override is None and self.art_path:
            with Image.open(self.art_path) as src:
                art = src.convert("RGB")
            w = 300
            h = max(2, int(round(art.height * w / art.width)))
            small = art.resize((w, h), Image.BILINEAR)
            px = small.load()
            x0 = int(w * 0.14)
            xs = list(range(x0, w, 2))
            need = max(2, int(len(xs) * 0.03))
            for y in range(h):
                hits = 0
                for x in xs:
                    r, g, b = px[x, y]
                    if max(abs(r - 248), abs(g - 245), abs(b - 238)) > 26:
                        hits += 1
                        if hits >= need:
                            if y / h >= 0.16:      # 위가 그림뿐이면 기본 여백값을 쓴다
                                value = min(0.40, y / h)
                            break
                else:
                    continue
                break
        self._art_top = value
        return value

    # ── 리넨(포목) ────────────────────────────────────────────────────────
    def linen(self, size: tuple[int, int], color) -> Image.Image:
        """포목 띠 — 실오라기 두 방향 + 고정 시드 결. 같은 입력이면 같은 출력."""
        w, h = size
        key = (w, h, tuple(color))
        if key in self._linen_cache:
            return self._linen_cache[key]
        w, h = max(1, w), max(1, h)
        img = Image.new("RGB", (w, h), color)
        d = ImageDraw.Draw(img)
        step = max(3, self.p(0.011))
        hi = tuple(min(255, c + 8) for c in color)
        lo = tuple(max(0, c - 8) for c in color)
        for x in range(0, w, step):
            d.line([(x, 0), (x, h)], fill=hi, width=1)
        for y in range(0, h, step):
            d.line([(0, y), (w, y)], fill=lo, width=1)
        # 고정 시드 결 — 1/4 해상도 노이즈를 올려 종이 섬유 알갱이로 만든다(128 중심)
        side = 96
        raw = random.Random(QUARTER_SEED).randbytes(side * side)
        small = Image.frombytes("L", (side, side), raw)
        noise = small.resize((w, h), Image.BICUBIC).filter(
            ImageFilter.GaussianBlur(max(0.6, 1.2 * self.dpi / 300.0)))
        mean = sum(noise.tobytes()) / (w * h)
        k = 2.4 / max(1e-6, (sum((v - mean) ** 2 for v in noise.tobytes()) / (w * h)) ** 0.5)
        noise = noise.point(lambda v: min(255, max(0, int(round(128 + (v - mean) * k)))))
        img = ImageChops.add(img, noise.convert("RGB"), scale=1.0, offset=-128)
        self._linen_cache[key] = img
        return img

    # ── 조판 ──────────────────────────────────────────────────────────────
    def _layout_at(self, dpi: int, big_pt: float) -> dict:
        """주어진 dpi·지배어 pt로 제목 블록의 잉크 상자와 자리(px)를 잰다."""
        scratch = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        fk = self.fonts.px(INTER_SEMIBOLD, QUARTER_KICK_PT, dpi)
        fs = self.fonts.px(INTER_SEMIBOLD, QUARTER_SUB_PT, dpi)
        fm = self.fonts.px(INTER_REGULAR, QUARTER_MIN_PT, dpi)
        fb = self.fonts.px(CORMORANT_LIGHT, big_pt, dpi)
        kick_text = f"{self.copy['small'].upper()}  ·  LEVEL {self.book.no}"
        kick_box = _ink_box(scratch, kick_text, fk, 0.34)
        big_box = _ink_box(scratch, self.copy["big"], fb, -0.012)
        sub_box = _ink_box(scratch, self.copy["subtitle"], fs, 0.15)
        minutes_box = _ink_box(scratch, self.copy["minutes"], fm, 0.26)
        left_in = QUARTER_BAND_IN + QUARTER_TITLE_X_IN
        x_px = left_in * dpi
        kick_top = (self.bleed + QUARTER_TITLE_TOP_IN) * dpi
        big_top = kick_top + (kick_box[3] - kick_box[1]) + 0.22 * dpi
        rule_y = big_top + (big_box[3] - big_box[1]) + 0.14 * dpi
        sub_top = rule_y + 0.12 * dpi
        minutes_top = sub_top + (sub_box[3] - sub_box[1]) + 0.09 * dpi
        return dict(
            kick_text=kick_text, kick_pt=QUARTER_KICK_PT, kick_track=0.34,
            kick_top=kick_top, kick_box=kick_box,
            big_pt=float(big_pt), big_track=-0.012, big_top=big_top, big_box=big_box,
            rule_y=rule_y, sub_top=sub_top, sub_box=sub_box, sub_pt=QUARTER_SUB_PT,
            minutes_top=minutes_top, minutes_box=minutes_box, minutes_pt=QUARTER_MIN_PT,
            left_px=x_px,
            max_w=(self.trim_w + self.bleed - left_in - QUARTER_TITLE_RIGHT_IN) * dpi,
            block_bottom=minutes_top + 0.06 * dpi,
            art_top_in=max(self.art_top_in() * self.trim_h,
                           (QUARTER_ART_TOP_SQUARE if abs(self.trim_w - self.trim_h) < 1e-9
                            else QUARTER_ART_TOP_DEFAULT) * self.trim_h),
        )

    def solve_title(self) -> dict:
        """지배어 크기를 300dpi 계측으로 정하고, 자리는 렌더 dpi 로 다시 잰다.

        pt 를 렌더 dpi에서 고르면 반올림 때문에 같은 책이 dpi마다 다른 크기로 나온다.
        그래서 크기 결정은 늘 300dpi(인쇄 기준)에서 하고, 좌표만 렌더 dpi 로 편다.
        """
        if self._layout is not None:
            return self._layout
        mdpi = 300
        scratch = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        fk = self.fonts.px(INTER_SEMIBOLD, QUARTER_KICK_PT, mdpi)
        fs = self.fonts.px(INTER_SEMIBOLD, QUARTER_SUB_PT, mdpi)
        fm = self.fonts.px(INTER_REGULAR, QUARTER_MIN_PT, mdpi)
        kick_text = f"{self.copy['small'].upper()}  ·  LEVEL {self.book.no}"
        kick_box = _ink_box(scratch, kick_text, fk, 0.34)
        sub_box = _ink_box(scratch, self.copy["subtitle"], fs, 0.15)
        minutes_box = _ink_box(scratch, self.copy["minutes"], fm, 0.26)
        left_in = QUARTER_BAND_IN + QUARTER_TITLE_X_IN
        max_w = (self.trim_w + self.bleed - left_in - QUARTER_TITLE_RIGHT_IN) * mdpi
        top_px = (self.bleed + QUARTER_TITLE_TOP_IN) * mdpi
        # 제목 여백은 권마다 최소 28%(정사각 31.5%)를 보장한다 — 삽화의 빈 위 여백이
        # 그보다 짧아도 글자를 줄이지 않아 3권 지배어 크기가 시리즈로 같아진다.
        min_frac = (QUARTER_ART_TOP_SQUARE if abs(self.trim_w - self.trim_h) < 1e-9
                    else QUARTER_ART_TOP_DEFAULT)
        art_start_in = max(self.art_top_in() * self.trim_h, min_frac * self.trim_h)
        bottom_px = (self.bleed + art_start_in - QUARTER_ART_GAP_IN) * mdpi
        fixed = ((kick_box[3] - kick_box[1]) + 0.22 * mdpi + 0.14 * mdpi + 0.12 * mdpi
                 + (sub_box[3] - sub_box[1]) + 0.09 * mdpi
                 + (minutes_box[3] - minutes_box[1]) + 0.06 * mdpi)
        size = QUARTER_MAX_BIG_PT
        while size > 44:
            fb = self.fonts.px(CORMORANT_LIGHT, size, mdpi)
            bb = _ink_box(scratch, self.copy["big"], fb, -0.012)
            if (bb[2] - bb[0] <= max_w) and (fixed + (bb[3] - bb[1]) <= bottom_px - top_px):
                break
            size -= 1
        layout = self._layout_at(self.dpi, float(size))
        # 남는 크림 여백을 위아래로 반씩 나눠 글자 블록을 조금 내린다(최대 0.30in).
        limit = (self.bleed + art_start_in - QUARTER_ART_GAP_IN) * self.dpi
        shift = min(max(0.0, (limit - layout["block_bottom"]) / 2), 0.30 * self.dpi)
        if shift > 0:
            for key in ("kick_top", "big_top", "rule_y", "sub_top", "minutes_top"):
                layout[key] += shift
            layout["block_bottom"] += shift
            layout["shift_px"] = shift
        self._layout = layout
        return self._layout

    # ── 앞표지 ────────────────────────────────────────────────────────────
    def render_front(self) -> Image.Image:
        w = self.p(self.trim_w + self.bleed)
        h = self.p(self.cover_h)
        lay = self.solve_title()
        if self.art_path:
            with Image.open(self.art_path) as src:
                art = _fill_crop(src.convert("RGB"), (w, h), focus=0.0)
            img = art.copy()
        else:
            img = _placeholder_art((w, h), (self.accent, INK, CREAM))

        band_w = self.p(QUARTER_BAND_IN)
        img.paste(self.linen((band_w, h), self.accent), (0, 0))
        draw = ImageDraw.Draw(img)
        # 띠 경계 — 잉크 1.1pt + 크림 하이라이트 0.5pt (D안 실렌더와 같은 값)
        ink_w = max(2, self.p(1.1 / 72))
        draw.line([(band_w - ink_w, 0), (band_w - ink_w, h)], fill=INK, width=ink_w)
        draw.line([(band_w + max(1, self.p(0.5 / 72)), 0),
                   (band_w + max(1, self.p(0.5 / 72)), h)],
                  fill=(250, 246, 238), width=max(1, self.p(0.5 / 72)))

        # 띠 위 N° / 권호
        no_lbl = self.fonts.px(INTER_SEMIBOLD, 6.0, self.dpi)
        draw_ink_top(draw, "N°", no_lbl, QUARTER_SPINE_INK, self.p(self.bleed + 0.42),
                     center_x=band_w / 2, tracking_em=0.30)
        no_f = self.fonts.px(CORMORANT_MEDIUM, 36, self.dpi)
        draw_ink_top(draw, self.book.no, no_f, (251, 247, 237),
                     self.p(self.bleed + 0.62), center_x=band_w / 2)

        # 띠 아래 락업 — 심볼 02 + WPP (심볼과 워드마크 폭 1:1)
        lock = QUARTER_LOCK
        sym = _symbol(SYMBOL_DIR / SYMBOL_CREAM, self.p(lock["sym_in"]))
        wm_f = self.fonts.px(MONTSERRAT_SEMIBOLD, lock["wm_pt"], self.dpi)
        cap = wm_f.size * 0.70
        base_y = self.p(self.bleed + self.trim_h - lock["bottom_in"])
        sym_bottom = base_y - cap - lock["gap_px"]
        img.paste(sym, ((band_w - sym.width) // 2, int(sym_bottom - sym.height)), sym)
        draw_baseline_tracked(draw, "WPP", wm_f, QUARTER_SPINE_INK, 0, base_y,
                              lock["wm_track"], center_x=band_w / 2)

        # 제목 블록 — 삽화 위 크림 여백에 앉힌다
        x = lay["left_px"]
        fk = self.fonts.px(INTER_SEMIBOLD, lay["kick_pt"], self.dpi)
        draw_baseline_tracked(draw, lay["kick_text"], fk, (58, 68, 67), x,
                              lay["kick_top"] - lay["kick_box"][1], lay["kick_track"])
        fb = self.fonts.px(CORMORANT_LIGHT, lay["big_pt"], self.dpi)
        draw.text((x - lay["big_box"][0], lay["big_top"] - lay["big_box"][1]),
                  self.copy["big"], font=fb, fill=INK, anchor="ls")
        draw.line([(x, lay["rule_y"]), (x + self.p(QUARTER_RULE_W_IN), lay["rule_y"])],
                  fill=self.accent, width=max(2, self.p(1.0 / 72)))
        fs = self.fonts.px(INTER_SEMIBOLD, lay["sub_pt"], self.dpi)
        draw_baseline_tracked(draw, self.copy["subtitle"], fs, SOFT_INK, x,
                              lay["sub_top"] - lay["sub_box"][1], 0.15)
        fm = self.fonts.px(INTER_REGULAR, lay["minutes_pt"], self.dpi)
        draw_baseline_tracked(draw, self.copy["minutes"], fm, FAINT_INK, x,
                              lay["minutes_top"] - lay["minutes_box"][1], 0.26)
        return img

    # ── 책등 ──────────────────────────────────────────────────────────────
    def spine_text_pt(self) -> float:
        """KDP 책등 안전 여백(좌우 0.0625in)을 지키는 최대 제목 크기(pt)."""
        usable = self.p(self.spine) - 2 * self.p(QUARTER_SPINE["safe_in"])
        max_pt = usable / (0.955 * self.dpi / 72)
        return math.floor(min(QUARTER_SPINE["title_pt"], max_pt) * 2) / 2

    def spine_has_text(self) -> bool:
        return self.spine_text_pt() >= QUARTER_MIN_READABLE_PT

    def _vtext(self, img: Image.Image, text: str, font, tracking: float, color,
               top: int | None = None, center: int | None = None,
               bottom: int | None = None) -> tuple[int, int, int, int]:
        """세로쓰기(위→아래). 잉크 박스(x, y, w, h)를 돌려준다."""
        scratch = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        box = _ink_box(scratch, text, font, tracking)
        tw = int(box[2] - box[0]) + font.size * 2
        th = font.size * 2
        strip = Image.new("RGBA", (max(4, tw), max(4, th)), (0, 0, 0, 0))
        d = ImageDraw.Draw(strip)
        x = font.size - box[0]
        for ch in text:
            d.text((x, th - font.size * 0.30), ch, font=font, fill=tuple(color) + (255,), anchor="ls")
            x += scratch.textlength(ch, font=font) + tracking * font.size
        rot = strip.rotate(-90, expand=True)
        bb = rot.split()[3].getbbox()
        if bb is None:
            return (0, 0, 0, 0)
        rot = rot.crop(bb)
        px = (img.width - rot.width) // 2
        if center is not None:
            py = int(round(center - rot.height / 2))
        elif bottom is not None:
            py = int(bottom - rot.height)
        else:
            py = int(top or 0)
        img.paste(rot, (px, py), rot)
        return (px, py, rot.width, rot.height)

    def render_spine(self) -> Image.Image:
        w = max(3, self.p(self.front_x) - self.p(self.bleed + self.trim_w))
        h = self.p(self.cover_h)
        img = self.linen((w, h), self.accent).copy()
        if not self.spine_has_text():
            return img                      # 88쪽 0.198in — 안전 여백 안에 읽히는 크기가 없다
        spec = QUARTER_SPINE
        f_lv = self.fonts.px(MONTSERRAT_BOLD, spec["lv_pt"], self.dpi)
        self._vtext(img, f"LV {self.book.no}", f_lv, spec["lv_track"], QUARTER_SPINE_INK,
                    top=self.p(self.bleed + spec["top_in"]))
        f_t = self.fonts.px(MONTSERRAT_BOLD, self.spine_text_pt(), self.dpi)
        self._vtext(img, f'{self.copy["small"]} {self.copy["big"]}', f_t,
                    spec["title_track"], QUARTER_SPINE_INK,
                    center=self.p(self.bleed + self.trim_h / 2))
        f_w = self.fonts.px(MONTSERRAT_BOLD, spec["wpp_pt"], self.dpi)
        self._vtext(img, "WPP", f_w, spec["wpp_track"], QUARTER_SPINE_INK,
                    bottom=self.p(self.bleed + self.trim_h - spec["bottom_in"]))
        return img

    # ── 뒷표지 ────────────────────────────────────────────────────────────
    def barcode_box(self, panel_w: int | None = None) -> tuple[int, int, int, int]:
        """바코드 자리(흰 상자) — 뒷표지 우하단, 재단선에서 0.25in 안쪽."""
        w = panel_w if panel_w is not None else self.p(self.bleed + self.trim_w)
        x1 = self.p(self.bleed + self.trim_w - BARCODE_MARGIN_IN)
        y1 = self.p(self.bleed + self.trim_h - BARCODE_MARGIN_IN)
        return (x1 - self.p(BARCODE_W_IN), y1 - self.p(BARCODE_H_IN), x1, y1)

    def render_back(self) -> Image.Image:
        w = self.p(self.bleed + self.trim_w)
        h = self.p(self.cover_h)
        img = Image.new("RGB", (w, h), CREAM)
        draw = ImageDraw.Draw(img)
        # 책등 쪽 0.15in 힌지 — 포목이 뒤표지로 살짝 넘어온 자리
        hinge = self.p(QUARTER_HINGE_IN)
        img.paste(self.linen((hinge, h), self.accent), (w - hinge, 0))
        draw.line([(w - hinge - max(1, self.p(0.8 / 72)), 0),
                   (w - hinge - max(1, self.p(0.8 / 72)), h)],
                  fill=INK, width=max(1, self.p(0.8 / 72)))
        # 좌하 락업 — 심볼 0.45in + WPP 7.5pt (다크 잉크)
        lock = QUARTER_LOCK
        sym = _symbol(SYMBOL_DIR / SYMBOL_DARK, self.p(lock["sym_in"]))
        bx = self.p(self.bleed + 0.50)
        base_y = self.p(self.bleed + self.trim_h - 0.50)
        wm_f = self.fonts.px(MONTSERRAT_SEMIBOLD, lock["wm_pt"], self.dpi)
        cap = wm_f.size * 0.70
        sym_bottom = base_y - cap - lock["gap_px"]
        img.paste(sym, (bx, int(sym_bottom - sym.height)), sym)
        draw_baseline_tracked(draw, "WPP", wm_f, QUARTER_DARK, 0, base_y,
                              lock["wm_track"], center_x=bx + sym.width / 2)
        # 선택: 뒷표지 본문
        if self.back_copy:
            bf = self.fonts.px(INTER_REGULAR, 11.0, self.dpi)
            tx = self.p(self.bleed + 0.75)
            ty = self.p(self.bleed + 1.10)
            max_w = w - tx - self.p(self.bleed + 0.75)
            line_h = bf.size * 1.5
            for line in self.back_copy:
                if not line.strip():
                    ty += line_h
                    continue
                words, cur = line.split(), ""
                for word in words:
                    trial = f"{cur} {word}".strip()
                    if _measure(draw, trial, bf) <= max_w:
                        cur = trial
                    else:
                        draw.text((tx, ty), cur, font=bf, fill=QUARTER_DARK)
                        ty += line_h
                        cur = word
                if cur:
                    draw.text((tx, ty), cur, font=bf, fill=QUARTER_DARK)
                    ty += line_h
        # KDP 바코드 자리 — 흰색으로 비운다
        draw.rectangle(list(self.barcode_box(w)), fill=(255, 255, 255))
        return img

    # ── 속표지 ────────────────────────────────────────────────────────────
    def render_titlepage(self) -> Image.Image:
        w = self.p(self.trim_w)
        h = self.p(self.trim_h)
        img = Image.new("RGB", (w, h), (248, 245, 238))
        draw = ImageDraw.Draw(img)
        scratch = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        pt = 46.0
        title_text = f'{self.copy["small"]} {self.copy["big"]}'
        while pt > 20:
            f = self.fonts.px(CORMORANT_LIGHT, pt, self.dpi)
            if _measure(scratch, title_text, f) <= (self.trim_w - 2.0) * self.dpi:
                break
            pt -= 1
        f = self.fonts.px(CORMORANT_LIGHT, pt, self.dpi)
        title_y = h * 0.30
        draw.text((w / 2, title_y), title_text, font=f, fill=QUARTER_DARK, anchor="ms")
        tbox = _ink_box(scratch, title_text, f)
        sub_f = self.fonts.px(INTER_SEMIBOLD, 9.0, self.dpi)
        # 부제는 제목 잉크 바닥(디센더 포함) 아래 0.18in에 놓는다 — 겹치지 않게
        draw_ink_top(draw, self.copy["subtitle"], sub_f, (90, 98, 96),
                     title_y + tbox[3] + 0.18 * self.dpi, center_x=w / 2, tracking_em=0.15)
        sym = _symbol(SYMBOL_DIR / SYMBOL_DARK, self.p(0.60))
        base0 = self.p(self.trim_h - 0.90)
        wm_f = self.fonts.px(MONTSERRAT_SEMIBOLD, 10.0, self.dpi)
        full_f = self.fonts.px(MONTSERRAT_SEMIBOLD, 7.5, self.dpi)
        cap = wm_f.size * 0.70
        sym_bottom = base0 - cap - 26
        img.paste(sym, ((w - sym.width) // 2, int(sym_bottom - sym.height)), sym)
        draw_baseline_tracked(draw, "WPP", wm_f, QUARTER_DARK, 0, base0, 0.30, center_x=w / 2)
        draw_baseline_tracked(draw, "WARM PAGE PRESS", full_f, QUARTER_DARK, 0,
                              base0 + 56, 0.24, center_x=w / 2)
        return img

    # ── 4면 랩 ────────────────────────────────────────────────────────────
    def render_wrap(self, guides: bool = False) -> Image.Image:
        back = self.render_back()
        spine = self.render_spine()
        front = self.render_front()
        w = self.p(self.cover_w)                 # KDP 규격 폭(반올림 ±1px 흡수)
        full = Image.new("RGB", (w, self.p(self.cover_h)), CREAM)
        full.paste(back, (0, 0))
        full.paste(spine, (back.width, 0))
        full.paste(front, (back.width + spine.width, 0))
        if full.width > w:
            full = full.crop((0, 0, w, full.height))
        if guides:
            d = ImageDraw.Draw(full)
            for x in (self.p(self.bleed), back.width, back.width + spine.width,
                      w - self.p(self.bleed)):
                d.line([(x, 0), (x, full.height)], fill=(255, 0, 0), width=2)
            for y in (self.p(self.bleed), self.p(self.bleed + self.trim_h)):
                d.line([(0, y), (full.width, y)], fill=(255, 0, 0), width=2)
            d.rectangle(list(self.barcode_box(back.width)), outline=(0, 128, 255), width=2)
        return full

    # ── 계측 ──────────────────────────────────────────────────────────────
    def metrics(self) -> "QuarterMetrics":
        lay = self.solve_title()
        spine_pt = self.spine_text_pt()
        usable = self.p(self.spine) - 2 * self.p(QUARTER_SPINE["safe_in"])
        ink_px = round(0.955 * spine_pt * self.dpi / 72, 1) if self.spine_has_text() else 0.0
        return QuarterMetrics(
            level=self.book.level,
            title=self.book.full_title,
            subtitle=self.copy["subtitle"],
            trim_w=self.trim_w, trim_h=self.trim_h, pages=self.book.pages,
            spine_in=round(self.spine, 6),
            cover_w_in=round(self.cover_w, 6), cover_h_in=round(self.cover_h, 6),
            dpi=self.dpi,
            cover_px=(self.p(self.cover_w), self.p(self.cover_h)),
            band_in=QUARTER_BAND_IN,
            art_top_in=round(self.art_top_in() * self.trim_h, 3),
            big_pt=round(lay["big_pt"], 1),
            big_px_at_120=round(lay["big_pt"] / 72 * (120 / self.trim_w), 2),
            kick_pt=lay["kick_pt"], sub_pt=lay["sub_pt"],
            spine_text=self.spine_has_text(), spine_title_pt=spine_pt,
            spine_usable_px=round(usable, 1), spine_ink_px=ink_px,
            checks={
                "band_is_0_85in": abs(QUARTER_BAND_IN - 0.85) < 1e-9,
                "art_starts_25_34pct": 0.25 <= self.art_top_in() <= 0.34,
                "title_fits_width": lay["big_box"][2] - lay["big_box"][0] <= lay["max_w"],
                "title_block_above_art": (lay["minutes_top"] + 0.12 * 300)
                                          <= (self.bleed + lay["art_top_in"] - 0.10) * 300,
                "spine_ink_inside_safe": (not self.spine_has_text()) or ink_px <= usable,
                "big_reads_at_120": (lay["big_pt"] / 72 * (120 / self.trim_w)
                                     >= (16.0 if self.trim_h >= 10.0 else 12.0)),
                "barcode_inside_back": (lambda b: (b[0] >= self.p(self.bleed)
                                                   and b[1] >= self.p(self.bleed)
                                                   and b[2] <= self.p(self.bleed + self.trim_w)
                                                   and b[3] <= self.p(self.bleed + self.trim_h)))(
                    self.barcode_box()),
            },
        )


@dataclass
class QuarterMetrics:
    level: int
    title: str
    subtitle: str
    trim_w: float
    trim_h: float
    pages: int
    spine_in: float
    cover_w_in: float
    cover_h_in: float
    dpi: int
    cover_px: tuple[int, int]
    band_in: float
    art_top_in: float
    big_pt: float
    big_px_at_120: float
    kick_pt: float
    sub_pt: float
    spine_text: bool
    spine_title_pt: float
    spine_usable_px: float
    spine_ink_px: float
    checks: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return asdict(self)


# ── CLI ───────────────────────────────────────────────────────────────────
def _back_copy(path: str | None) -> list[str] | None:
    if not path:
        return None
    return Path(path).read_text(encoding="utf-8").splitlines()


def _quarter_main(args, ap, book: Book) -> int:
    """D안(쿼터바운드) 출력 — 랩 PDF/PNG · 앞표지 · 책등 · 뒷표지 · 속표지."""
    cover = QuarterBoundCover(book, dpi=args.dpi, paper=args.paper, art=args.art,
                              back_copy=_back_copy(args.back_copy),
                              font_dir=Path(args.font_dir), art_top_in=args.art_start)
    metrics = cover.metrics()
    if args.json and not (args.out or args.png or args.front_out or args.spine_out
                          or args.back_out or args.titlepage_out):
        print(json.dumps(metrics.as_dict(), ensure_ascii=False, indent=2))
        return 0
    outputs = [args.out, args.png, args.front_out, args.spine_out, args.back_out,
               args.titlepage_out]
    if not any(outputs):
        ap.error("--arch quarter-bound 에서는 --out / --png / --front-out / --spine-out / "
                 "--back-out / --titlepage-out 중 하나가 필요합니다")
    for path in outputs:
        if path:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
    if args.png or args.out:
        wrap = cover.render_wrap(guides=args.guides)
        if args.png:
            wrap.save(args.png)
        if args.out:
            wrap.save(args.out, "PDF", resolution=float(args.dpi))
    if args.front_out:
        cover.render_front().save(args.front_out)
    if args.spine_out:
        cover.render_spine().save(args.spine_out)
    if args.back_out:
        cover.render_back().save(args.back_out)
    if args.titlepage_out:
        cover.render_titlepage().save(args.titlepage_out)
    print(json.dumps(metrics.as_dict(), ensure_ascii=False, indent=2))
    return 0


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
    ap.add_argument("--arch", choices=("shop-window", "quarter-bound"), default="shop-window",
                    help="표지 아키텍처 — shop-window(v2 3단) · quarter-bound(D안 확정)")
    ap.add_argument("--spine-out", help="[D안] 책등 PNG 경로")
    ap.add_argument("--back-out", help="[D안] 뒷표지 PNG 경로")
    ap.add_argument("--titlepage-out", help="[D안] 속표지 PNG 경로")
    ap.add_argument("--art-start", type=float,
                    help="[D안] 삽화가 시작하는 높이(in, 재단선 기준). 기본은 파일에서 자동 감지")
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

    if args.arch == "quarter-bound":
        return _quarter_main(args, ap, book)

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
