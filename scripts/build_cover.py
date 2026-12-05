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

# ── v3 고급화 (§13) ─────────────────────────────────────────────────────────
# 2026-12-05 4대장 회의(job_4ad13fdb1add, 4/4) 판정: v2가 '밋밋하고 싼마이'인 이유는
# 간판·띠가 **고유색 1개짜리 완전 평면**(plate_std 0.000)이고 아치 경계가 **1픽셀 하드
# 스텝**이며 그림자·테두리가 0이기 때문이다. 아래 값은 그 회의에서 3/4 이상이 같은
# 방향을 낸 항목만 채택하고, 갈린 항목은 뭉치(MC)가 판정한 결과다.
LUXURY = True                 # 기본 켜짐 — `--no-luxury` 로 v2 표면을 그대로 낸다
GRAIN_SEED = 20261205         # 고정 시드: 같은 입력 → 같은 출력(계약)
GRAIN_TILE = 512              # 결 타일(px). 512px = 1.7in 주기라 눈에 반복이 안 보인다
GRAIN_BASE = 4                # 타일을 1/4 해상도에서 만들어 4배로 올린다 → 결 알갱이 6~10px
GRAIN_BLUR_PX = 2.00          # 올린 결을 부드럽게(0.5pt 단선 구간 밖으로)
GRAIN_SIGMA_PLATE = 1.70      # 간판 결의 L 표준편차 — 4대장 목표 2.0~3.0(램프 포함 측정)
GRAIN_SIGMA_BAND = 1.00       # 띠는 같은 결을 약하게(면적이 좁다)
GRAIN_SIGMA_SPINE = 0.80
PLATE_RAMP_TOP = 6.0          # 간판 위 +6 → 아치 0 (밝히는 방향만: 어두운 판은 망점 확대로 뭉친다)
BAND_RAMP_TOP = 4.0
FRAME_INSET_IN = 0.16         # 재단선 안쪽 헤어라인 — codex 0.18 · gemini 0.14 · grok 0.16 의 중앙값
FRAME_PT = 0.72               # 3px@300dpi — 0.5pt 미만은 인쇄에서 끊긴다
FRAME_ALPHA = 0.40            # INK 위 CREAM 혼합비 — 재단 오차가 있어도 튀지 않게 낮게
SHADOW_DY_IN = 0.018          # 아치 접촉 그림자 내림(≈5.4px): 4대장 5~10px 의 하한
SHADOW_BLUR_PX = 11.0
SHADOW_ALPHA = 0.20           # 4대장 0.12~0.26 의 중앙
SHADOW_UNCOLORED_SCALE = 0.45 # 미채색 크림 위에서는 옅게(종이를 더럽히지 않는다)
SHADOW_COLOR = (26, 38, 40)   # INK보다 한 단계 깊은 잉크색(검정 금지)
ART_PAPER_TOL = 6             # #F8F5EE 와 채널 차 ≤6 → 미채색으로 보고 손대지 않는다
ART_SHADOW_KNEE_L = 110       # LAB L 이 이 값 이하이면 최대 감산
ART_SHADOW_MAX = 22           # 암부 감산 상한(L)
ART_SHARPEN = (1.35, 70, 4)   # UnsharpMask(radius, percent, threshold) — 128dpi 확대 보정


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
    luxury: bool = True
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


# ── v3 고급화 조각 ─────────────────────────────────────────────────────────
def grain_tile(sigma: float, seed: int = GRAIN_SEED, tile: int = GRAIN_TILE,
               blur: float = GRAIN_BLUR_PX, base: int = GRAIN_BASE) -> Image.Image:
    """고정 시드 종이결 타일(L, 128 중심). 값 = 128 + 표준편차 sigma 의 명도 오프셋.

    `Image.effect_noise` 는 시드를 고정할 수 없어 같은 입력→같은 출력 계약을 깨므로
    `random.Random(seed).randbytes()` 로 만든다. 1px 노이즈는 망점과 간섭하고 PDF를
    키우므로, 1/base 해상도에서 만들어 BICUBIC 으로 올리고 살짝 블러해 결 알갱이를
    종이 섬유 크기(6~10px @300dpi)로 만든다.
    """
    side = max(2, tile // max(1, base))
    raw = random.Random(seed).randbytes(side * side)
    small = Image.frombytes("L", (side, side), raw)
    big = small.resize((tile, tile), Image.BICUBIC).filter(ImageFilter.GaussianBlur(blur))
    data = list(big.tobytes())
    mean = sum(data) / len(data)
    var = sum((v - mean) ** 2 for v in data) / len(data)
    k = sigma / math.sqrt(var) if var > 0 else 0.0
    out = bytes(min(255, max(0, int(round(128 + (v - mean) * k)))) for v in data)
    return Image.frombytes("L", (tile, tile), out)


def tiled(field: Image.Image, size: tuple[int, int], offset: tuple[int, int] = (0, 0)) -> Image.Image:
    """타일 결을 size 로 반복해 깐다(시드 고정 → 재현 가능)."""
    w, h = size
    out = Image.new("L", (w, h))
    tw, th = field.size
    ox, oy = offset
    for y in range(-(oy % th), h, th):
        for x in range(-(ox % tw), w, tw):
            out.paste(field, (x, y))
    return out


def vertical_ramp(size: tuple[int, int], top: float, bottom: float) -> Image.Image:
    """위 top → 아래 bottom 으로 선형으로 변하는 명도 오프셋(L, 128 중심)."""
    w, h = size
    col = [int(round(128 + top + (bottom - top) * y / max(1, h - 1))) for y in range(h)]
    ramp = Image.new("L", (1, h))
    ramp.putdata(col)
    return ramp.resize((w, h))


def add_signed(base: Image.Image, offset: Image.Image) -> Image.Image:
    """L 오프셋(128 중심)을 RGB 세 채널에 같은 값으로 더한다(클립)."""
    delta = offset.convert("RGB")
    return ImageChops.add(base.convert("RGB"), delta, scale=1.0, offset=-128)


def mix(a: Sequence[int], b: Sequence[int], alpha: float) -> tuple[int, int, int]:
    """b 를 alpha 비율로 a 위에 섞은 단색 — 알파 합성 대신 쓸 RGB."""
    return tuple(int(round(b[i] * alpha + a[i] * (1 - alpha))) for i in range(3))  # type: ignore[return-value]


class FamilyLookCover:
    """패밀리룩 v2 표지 한 권."""

    def __init__(self, book: Book, *, dpi: int = 300, paper: str = "white",
                 bleed: float = BLEED_IN, art: str | Path | None = None,
                 back_copy: Iterable[str] | None = None, font_dir: Path = FONT_DIR,
                 luxury: bool = LUXURY):
        self.book = book
        self.dpi = dpi
        self.paper = paper
        self.bleed = bleed
        self.art_path = Path(art) if art else None
        self.back_copy = list(back_copy or [])
        self.fonts = Fonts(font_dir)
        self.luxury = luxury
        self.spine = spine_in(book.pages, paper)
        self.trim_w, self.trim_h = book.trim_w, book.trim_h
        self.plate = plate_in(book.trim_w, book.trim_h)
        # 재단선 기준 x: 뒷표지 0 → 책등 → 앞표지
        self.front_x = self.bleed + self.trim_w + self.spine
        self.cover_w, self.cover_h = cover_size_in(self.trim_w, self.trim_h,
                                                   book.pages, paper, self.bleed)
        self._type_cache: tuple[float, float, float] | None = None
        self._layout_cache: TypeLayout | None = None
        self._grain_cache: dict[tuple[float, int], Image.Image] = {}
        self.art_stats: dict = {}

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

    # ── v3 고급화 ────────────────────────────────────────────────────────
    def grain(self, sigma: float) -> Image.Image:
        """결 타일(캐시). 타일 크기·블러를 dpi에 맞춰 물리 크기를 고정한다(1.7in 주기)."""
        tile = max(48, int(round(GRAIN_TILE * self.dpi / 300.0)))
        key = (sigma, tile)
        if key not in self._grain_cache:
            self._grain_cache[key] = grain_tile(sigma, tile=tile,
                                                blur=max(0.6, GRAIN_BLUR_PX * self.dpi / 300.0))
        return self._grain_cache[key]

    def textured(self, size: tuple[int, int], base: tuple[int, int, int],
                 top: float, sigma: float, offset: tuple[int, int] = (0, 0)) -> Image.Image:
        """v3 면 — 단색 위에 위→아래 명도 램프와 종이결을 더한다.

        밝히는 방향만 쓴다(어두운 판은 망점 확대로 더 뭉친다 — 4대장 만장일치 주의).
        """
        w, h = size
        img = Image.new("RGB", (max(1, w), max(1, h)), base)
        if not self.luxury:
            return img
        img = add_signed(img, vertical_ramp((w, h), top, 0.0))
        img = add_signed(img, tiled(self.grain(sigma), (w, h), offset))
        return img

    def _keyline_mask(self, w: int, ph: int) -> Image.Image:
        """간판 실루엣을 따라 도는 헤어라인 마스크 — 위 직선 + 좌우 직선 + 아치 오프셋.

        재단선에서 `FRAME_INSET_IN` 만큼 안쪽이라 재단 오차가 나도 판 안에 남는다.
        아치 부분은 수직 오프셋에 법선 코사인을 곱해, 옆구리로 갈수록 선이 가장자리에
        자연스럽게 합쳐지게 한다(꼭짓점에서 꺾임 없음).
        """
        dpi = self.dpi
        ss = 2                      # 슈퍼샘플: 0.72pt 선의 계단을 없앤다
        d_edge = (self.bleed + FRAME_INSET_IN) * dpi   # 위·좌우: 재단선에서 잰다(도련 포함)
        d_arc = FRAME_INSET_IN * dpi                   # 아치: 판 안쪽 가장자리에서 잰다
        b = self.p(ARCH_IN)
        body = ph - b
        half = w / 2.0
        n = max(48, int(half / 12))
        pts: list[tuple[float, float]] = []
        for i in range(n + 1):
            x = d_edge + (w - 2 * d_edge) * i / n
            t = max(-1.0, min(1.0, (x - half) / half))
            y = body + b * math.sqrt(max(0.0, 1.0 - t * t))
            dy = -b * t / (half * math.sqrt(max(1e-9, 1.0 - t * t)))
            cos_t = 1.0 / math.sqrt(1.0 + dy * dy)
            pts.append((x, y - d_arc * cos_t))
        path = ([(d_edge, d_edge), (w - d_edge, d_edge)] + list(reversed(pts))
                + [(d_edge, d_edge)])
        mask = Image.new("L", (w * ss, ph * ss), 0)
        dr = ImageDraw.Draw(mask)
        width = max(1, int(round(FRAME_PT * dpi / 72.0 * ss)))
        dr.line([(x * ss, y * ss) for x, y in path], fill=255, width=width, joint="curve")
        return mask.resize((w, ph), Image.LANCZOS)

    def _paste_shadow(self, img: Image.Image, w: int, ph: int,
                      paper: Image.Image | None = None) -> None:
        """아치 밖으로 지는 접촉 그림자 — 판은 하드 알파로 그대로 두고 아래만 어둡힌다."""
        dpi = self.dpi
        dy = int(round(SHADOW_DY_IN * dpi))
        blur = max(1.0, SHADOW_BLUR_PX * dpi / 300.0)
        pad = dy + int(round(blur * 3))
        shape = _plate_mask((w, ph), 0, self.p(ARCH_IN))
        canvas = Image.new("L", (w, ph + pad), 0)
        canvas.paste(shape, (0, dy))
        blurred = canvas.filter(ImageFilter.GaussianBlur(blur))
        alpha = blurred.point(lambda v: int(v * SHADOW_ALPHA))
        if paper is not None:
            # 미채색 크림 위에서는 그림자를 옅게 — 상품 약속(깨끗한 흰 면)을 더럽히지 않는다
            factor = paper.point(
                lambda v: int(round(255 * (1 - (1 - SHADOW_UNCOLORED_SCALE) * v / 255))))
            alpha = ImageChops.multiply(alpha, factor)
        box = (0, 0, min(w, img.width), min(ph + pad, img.height))
        img.paste(SHADOW_COLOR, box, alpha.crop(box))

    def grade_art(self, art: Image.Image) -> Image.Image:
        """삽화 톤 보정 — 채색부만 암부를 깊게, `#F8F5EE` 미채색은 바이트 그대로 보존.

        4대장 합의(3/4): ① 채색부만 명암을 늘린다(p5 106~131 → 90 부근) ② LANCZOS 확대분을
        살짝 샤픈한다 ③ 채도는 올리지 않는다(Lv.2 중간톤이 이미 0.421). 그래서 L만 건드리고,
        종이색과 채널 차 ≤6 인 픽셀은 보정 전 원본으로 되돌린다(샤픈 헤일로 포함).
        """
        if not self.luxury:
            return art
        cream = Image.new("RGB", art.size, (248, 245, 238))
        diff = ImageChops.difference(art, cream).split()
        far = ImageChops.lighter(ImageChops.lighter(diff[0], diff[1]), diff[2])
        paper = far.point(lambda v: 255 if v <= ART_PAPER_TOL else 0)
        paper_soft = paper.filter(ImageFilter.GaussianBlur(1.0))

        lab = art.convert("LAB")
        l_ch, a_ch, b_ch = lab.split()

        def curve(v: int) -> int:
            if v >= 200:
                return v
            if v <= ART_SHADOW_KNEE_L:
                return max(0, v - ART_SHADOW_MAX)
            drop = ART_SHADOW_MAX * (200 - v) / (200 - ART_SHADOW_KNEE_L)
            return max(0, int(round(v - drop)))

        graded = Image.merge("LAB", (l_ch.point(curve), a_ch, b_ch)).convert("RGB")
        # L만 낮추면 HSV 포화도가 같이 올라가 색이 튄다(테라코타가 0.45를 넘어 하단 금지색
        # 게이트를 깨다 — Lv.1 3.02%). 그래서 채도는 원본 값을 그대로 쓰고 V만 깊게 내린다.
        # 결과는 '같은 색이 더 진해진' 그림자이고, 게이트도 움직이지 않는다.
        orig_s = art.convert("HSV").split()[1]
        g_h, _, g_v = graded.convert("HSV").split()
        graded = Image.merge("HSV", (g_h, orig_s, g_v)).convert("RGB")
        radius, percent, threshold = ART_SHARPEN
        graded = graded.filter(ImageFilter.UnsharpMask(max(0.5, radius * self.dpi / 300.0), percent, threshold))
        graded = Image.composite(art, graded, paper_soft)

        # 게이트는 '간판 아래 보이는 구간'의 평균 채도를 잰다 — 같은 구간으로 보고한다
        y_top = self.p(self.bleed + self.plate)
        visible = graded.crop((0, y_top, graded.width, graded.height))
        sample = visible.resize((180, max(1, int(visible.height * 180 / max(1, visible.width)))),
                                Image.BILINEAR)
        sat = sample.convert("HSV").split()[1]
        mean_s = sum(sat.tobytes()) / max(1, sample.width * sample.height) / 255.0
        self.art_stats = {"sat_after": round(mean_s, 3), "graded": True}
        return graded

    # ── 조각 ──────────────────────────────────────────────────────────────
    def _draw_plate(self, img: Image.Image, x0: int, w: int,
                    paper: Image.Image | None = None) -> ImageDraw.ImageDraw:
        """전폭 잉크 간판 판 + 아래 아치 꼬리. x0·w는 px, 판은 위 도련까지 찬다.

        v3(2026-12-05): 단색 판을 ① 위→아래 명도 램프 ② 종이결 ③ 재단선 안쪽 헤어라인으로
        바꾸고, 판 아래에 접촉 그림자를 먼저 깐다. 판 자체의 하드 실루엣은 그대로 둔다
        (마스크를 흐리면 글자 초점이 죽는다 — 그록).
        """
        b = self.book
        dpi = self.dpi
        ph = self.p(self.bleed + self.plate)   # 파일 위 모서리 → 재단선 2.70in(3권 공통)
        if self.luxury:
            self._paste_shadow(img, w, ph, paper)
        plate = self.textured((w, ph), INK, PLATE_RAMP_TOP, GRAIN_SIGMA_PLATE)
        if self.luxury:
            keyline = mix(INK, CREAM, FRAME_ALPHA)
            plate.paste(keyline, (0, 0), self._keyline_mask(w, ph))
        shape = _plate_mask((w, ph), 0, self.p(ARCH_IN))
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
        w = x1 - x0 + 1
        band = self.textured((w, y1 - y0 + 1), self.accent, BAND_RAMP_TOP, GRAIN_SIGMA_BAND,
                             offset=(0, y0))
        img.paste(band, (x0, y0))
        draw = ImageDraw.Draw(img)
        if self.luxury:
            # 띠 상단 헤어라인 — 삽화와 띠의 절단면을 마감한다(4대장 4/4 합의)
            rule = mix(self.accent, CREAM, 0.65)
            draw.rectangle([x0, y0, x1, y0 + max(2, self.p(0.75 / 72.0)) - 1], fill=rule)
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
            art = self.grade_art(art)
        else:
            art = _placeholder_art(size, (self.accent, INK, CREAM))
        img.paste(art, (0, 0))

    def _paper_mask(self, img: Image.Image) -> Image.Image:
        """삽화의 미채색 크림(#F8F5EE) 마스크(0~255) — 그림자 감쇠에만 쓴다."""
        region = img.crop((0, 0, img.width, self.p(self.bleed + self.trim_h - BAND_IN)))
        cream = Image.new("RGB", region.size, (248, 245, 238))
        diff = ImageChops.difference(region, cream).split()
        far = ImageChops.lighter(ImageChops.lighter(diff[0], diff[1]), diff[2])
        return far.point(lambda v: 255 if v <= ART_PAPER_TOL else 0).filter(ImageFilter.GaussianBlur(2.0))

    def render_front(self, with_spine: bool = False) -> Image.Image:
        self.solve_type()
        x0 = self.p(self.front_x)
        w = self.p(self.cover_w) - x0
        h = self.p(self.cover_h)
        img = Image.new("RGB", (w, h), CREAM)
        self._draw_art(img)
        paper = self._paper_mask(img) if (self.luxury and self.art_path) else None
        self._draw_plate(img, 0, w, paper)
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
        y0 = self.p(self.bleed + self.trim_h - BAND_IN)
        band = self.textured((w, h - y0), self.accent, BAND_RAMP_TOP, GRAIN_SIGMA_SPINE,
                             offset=(0, y0))
        img.paste(band, (0, y0))
        draw = ImageDraw.Draw(img)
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
        # 간판 — 앞표지와 같은 시작선 0과 높이, 같은 v3 표면
        ph = self.p(self.bleed + self.plate)
        if self.luxury:
            self._paste_shadow(img, w, ph)
        plate = self.textured((w, ph), INK, PLATE_RAMP_TOP, GRAIN_SIGMA_PLATE)
        if self.luxury:
            plate.paste(mix(INK, CREAM, FRAME_ALPHA), (0, 0), self._keyline_mask(w, ph))
        shape = _plate_mask((w, ph), 0, self.p(ARCH_IN))
        img.paste(plate, (0, 0), shape)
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
        band = self.textured((w, h - y0), self.accent, BAND_RAMP_TOP, GRAIN_SIGMA_BAND, offset=(0, y0))
        img.paste(band, (0, y0))
        if self.luxury:
            draw.rectangle([0, y0, w - 1, y0 + max(2, self.p(0.75 / 72.0)) - 1],
                           fill=mix(self.accent, CREAM, 0.65))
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
            luxury=self.luxury,
            checks={
                "title_120px_ge_16": thumb_title_px(tp, self.trim_w) >= 16.0,
                "title_pt_ge_88": tp >= 88.0,
                "subtitle_pt_ge_14": sp >= SUB_MIN_PT,
                "art_area_ge_target": art_h / self.trim_h >= ART_MIN_PCT,
                "band_le_5_5pct": BAND_IN / self.trim_h <= 0.055,
                "subtitle_clear_of_arch": (arch_bottom_in - sub_bottom_in) >= SUB_ARCH_CLEAR_IN,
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
    ap.add_argument("--no-luxury", action="store_true",
                    help="v3 고급화(질감·헤어라인·접촉 그림자·삽화 톤)를 끄고 v2 표면 그대로 낸다")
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
                            back_copy=_back_copy(args.back_copy), font_dir=Path(args.font_dir),
                            luxury=not args.no_luxury)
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
