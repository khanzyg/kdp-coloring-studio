#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""표지 삽화 검수기 — 생성한 삽화가 패밀리룩 v2 창에 들어갈 때 규칙을 통과하는지 잰다.

`build_cover.py --art` 와 **같은 크롭**(같은 _fill_crop · 같은 붙이는 자리)으로 삽화를
앞표지에 앉힌 뒤, 눈에 보이는 구간(간판 아래 ~ 하단 띠 위)만 잘라 계측한다.
서체가 없어도 돌아간다(표지 렌더 없이 삽화 크롭만 계산한다).

재는 것 (2026-12-05 4대장 회의 확정 규칙)
-------------------------------------------
- 미채색 면적 % (보이는 삽화 대비)          목표 18~25 · 허용 15~30
- 미채색 연결 성분 개수                     가시 면적 5% 이상 성분은 1개만
- 가장 큰 성분의 짧은 변(in)                ≥ 1.0in (120px에서 14px)
- 120px에서 살아남는 코어(in)               ≥ 0.6in (보조)
- 채도 평균(HSV S)                          0.23~0.38
- 하단 0.9in 권별 금지색 비율               ≤ 2%  (Lv.1은 채도 0.45 초과만 센다)
- 간판이 덮는 위 구간의 어두운 픽셀(L*<35)  ≤ 5%

쓰는 법
-------
    python3 scripts/inspect_cover_art.py --level 3 --art work/art-lv3.png
    python3 scripts/inspect_cover_art.py --level 2 --art a2.png --json out/art.json --thumb out/a2-120.png

종료 코드: 모든 조건 통과 0, 하나라도 실패 1. Pillow만 쓴다.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import deque
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_cover as bc  # noqa: E402  (같은 폴더의 표지 빌더 — 크롭·규격을 그대로 쓴다)

THUMB_W = 120            # 아마존 검색 썸네일 폭
MEASURE_W = 600          # 계측용 작업 폭
MIN_COMPONENT_IN2 = 0.4  # 이보다 작은 흰 얼룩은 성분으로 세지 않는다
BIG_COMPONENT_PCT = 5.0  # '의미 있는 미채색 덩어리' 하한(가시 면적 대비)
PAPER_L = 224            # L* 88 (0~255) — 종이 흰 면 하한
PAPER_S = 0.12           # 채도 상한 — 크림 #F7F0E4 는 L 241·S 0.07 로 들어온다
BRIDGE_PX = 2            # 연결 성분을 셀 때 잇는 선 폭의 절반(600px 폭에서 약 2.1pt 선까지)

# 권별 하단 0.9in 금지 색상 범위(도)
FORBIDDEN_HUE = {1: (5, 25), 2: (195, 225), 3: (90, 140)}


def paste_art(art_path: Path, book: bc.Book, dpi: int = 300,
              arch: str = "shop-window", art_start: float | None = None
              ) -> tuple[Image.Image, Image.Image, Image.Image]:
    """삽화를 표지와 같은 자리·같은 크롭으로 앉혀 (전체 붙임, 보이는 구간, 덮이는 구간)을 돌려준다.

    shop-window(v2)는 상단 간판 2.70in을 덮이는 구간으로 본다.
    quarter-bound(D안)는 상단 제목 여백(삽화가 시작하는 높이)을 덮이는 구간으로 보고,
    왼쪽 0.85in 포목 띠도 보이는 면적에서 뺀다(띠에 가려지는 그림은 세지 않는다).
    """
    px = lambda inches: max(1, round(inches * dpi))  # noqa: E731
    w = px(bc.BLEED_IN + book.trim_w)
    if arch == "quarter-bound":
        h_all = px(bc.BLEED_IN + book.trim_h)
        art = bc._fill_crop(Image.open(art_path).convert("RGB"), (w, h_all), focus=0.0)
        cover = bc.QuarterBoundCover(book, dpi=dpi, art=str(art_path), art_top_in=art_start)
        y_top = px(cover.art_top_in() * book.trim_h + bc.BLEED_IN)
        x_band = px(bc.QUARTER_BAND_IN)
        box = (x_band, y_top, w, h_all)
        return art, art.crop(box), art.crop((0, 0, w, y_top))
    h_all = px(bc.BLEED_IN + book.trim_h - bc.BAND_IN)
    art = bc._fill_crop(Image.open(art_path).convert("RGB"), (w, h_all), focus=0.35)
    y_top = px(bc.BLEED_IN + bc.plate_in(book.trim_w, book.trim_h))
    return art, art.crop((0, y_top, w, h_all)), art.crop((0, 0, w, y_top))


def _lab_hsv(img: Image.Image):
    """(L 0~255, HSV S 0~255, HSV H 0~255) 세 배열 — Pillow 버전에 상관없이 split+tobytes 로 읽는다.

    H는 HSV 채널 중 0번이다. 1번은 S, 2번은 V라서 2번을 색상으로 읽으면 게이트가
    "명도가 195~225° 구간"을 금지색으로 보게 된다(2026-12-05 수정).
    """
    lab_l = img.convert("LAB").split()[0].tobytes()
    hsv = img.convert("HSV").split()
    return list(lab_l), list(hsv[1].tobytes()), list(hsv[0].tobytes())


# 권별 금지색 채도 하한 — Lv.1은 "채도 0.45 초과 테라코타"만 금지한다(결정서 §4).
# Lv.2·3은 청회색·진한 엽록을 막는 것이므로 0.25에서 센다.
FORBIDDEN_SAT = {1: 0.45, 2: 0.25, 3: 0.25}


def _dilate(mask: list[bool], w: int, h: int, radius: int) -> list[bool]:
    """종이 마스크를 radius 만큼 부풀린다(사각 커널, 순수 파이썬)."""
    if radius <= 0:
        return mask
    horiz = [False] * (w * h)
    for y in range(h):
        base = y * w
        for x in range(w):
            if mask[base + x]:
                lo, hi = max(0, x - radius), min(w - 1, x + radius)
                for k in range(lo, hi + 1):
                    horiz[base + k] = True
    out = [False] * (w * h)
    for y in range(h):
        base = y * w
        for x in range(w):
            if horiz[base + x]:
                lo, hi = max(0, y - radius), min(h - 1, y + radius)
                for k in range(lo, hi + 1):
                    out[k * w + x] = True
    return out


def _components(mask: list[bool], w: int, h: int, min_px: int) -> list[dict]:
    """8-이웃 연결 성분(순수 파이썬). min_px 이상만 돌려준다.

    마스크를 BRIDGE_PX 만큼 닫아(부풀려) 센다. 미채색 섬 **안쪽의 먹선**은 디자인상
    같은 선 굵기로 계속되므로(1.2~3.5pt), 그대로 세면 섬 하나가 칸 수만큼 쪼개져
    "한 덩어리" 게이트가 표현 불가능해진다. 부풀리기는 4~5px 폭 선까지 잇고,
    실제로 떨어진 흰 오브제(간격 0.5in 이상)은 그대로 별개로 남긴다.
    """
    bridged = _dilate(mask, w, h, BRIDGE_PX)
    seen = bytearray(w * h)
    out: list[dict] = []
    for start in range(w * h):
        if seen[start] or not bridged[start]:
            continue
        seen[start] = 1
        stack = [start]
        n = 0
        x0 = x1 = start % w
        y0 = y1 = start // w
        while stack:
            i = stack.pop()
            if mask[i]:
                n += 1
            x, y = i % w, i // w
            if x < x0:
                x0 = x
            elif x > x1:
                x1 = x
            if y < y0:
                y0 = y
            elif y > y1:
                y1 = y
            for dy in (-1, 0, 1):
                ny = y + dy
                if ny < 0 or ny >= h:
                    continue
                base = ny * w
                for dx in (-1, 0, 1):
                    nx = x + dx
                    if nx < 0 or nx >= w:
                        continue
                    j = base + nx
                    if not seen[j] and bridged[j]:
                        seen[j] = 1
                        stack.append(j)
        if n >= min_px:
            out.append({"px": n, "bbox": (x1 - x0 + 1, y1 - y0 + 1),
                        "origin": (x0, y0), "top": y0})
    out.sort(key=lambda c: -c["px"])
    return out


def measure(visible: Image.Image, covered: Image.Image, book: bc.Book,
            vis_w_in: float | None = None, arch: str = "shop-window") -> dict:
    if vis_w_in is None:
        vis_w_in = bc.BLEED_IN + book.trim_w
    if arch == "quarter-bound":
        # 제목 여백 끝과 첫 오브제 사이에 남은 빈 종이 띠는 삽화 면적으로 세지 않는다.
        vis = visible.convert("RGB")
        probe = vis.resize((200, max(2, round(vis.height * 200 / vis.width))), Image.BILINEAR)
        pl, ps, _ = _lab_hsv(probe)
        pw, ph = probe.size
        cut = 0
        for y in range(int(ph * 0.15)):
            cream_row = sum(1 for x in range(pw)
                            if pl[y * pw + x] >= PAPER_L and ps[y * pw + x] / 255.0 <= PAPER_S)
            if cream_row < pw * 0.97:
                break
            cut = y + 1
        if cut:
            visible = vis.crop((0, int(cut * vis.height / ph), vis.width, vis.height))
    small = visible.resize((MEASURE_W, max(1, round(visible.height * MEASURE_W / visible.width))), Image.LANCZOS)
    w, h = small.size
    px_in = w / vis_w_in
    l, s_raw, hue_raw = _lab_hsv(small)
    s = [v / 255.0 for v in s_raw]
    hue = [v * 360.0 / 255.0 for v in hue_raw]
    total = w * h

    mask = [l[i] >= PAPER_L and s[i] <= PAPER_S for i in range(total)]
    white_px = sum(mask)
    comps = _components(mask, w, h, int(MIN_COMPONENT_IN2 * px_in ** 2))
    big = [c for c in comps if c["px"] / total * 100 >= BIG_COMPONENT_PCT]
    largest = comps[0] if comps else {"px": 0, "bbox": (0, 0)}
    short_in = min(largest["bbox"]) / px_in if largest["px"] else 0.0
    long_in = max(largest["bbox"]) / px_in if largest["px"] else 0.0
    short_px_120 = short_in * (THUMB_W / book.trim_w)

    sat_mean = sum(s) / total

    y_cut = max(1, int(round(0.9 * px_in)))
    lo, hi = FORBIDDEN_HUE[book.level]
    s_min = FORBIDDEN_SAT[book.level]
    forb = forb_tot = 0
    for y in range(max(0, h - y_cut), h):
        base = y * w
        for x in range(w):
            i = base + x
            forb_tot += 1
            if s[i] >= s_min and lo <= hue[i] <= hi:
                forb += 1
    forb_pct = forb / max(1, forb_tot) * 100

    cl = _lab_hsv(covered)[0]
    dark_pct = sum(1 for v in cl if v < 89) / max(1, len(cl)) * 100  # L*<35 → 8bit 89

    gates = {
        "uncolored_15_30pct": 15.0 <= white_px / total * 100 <= 30.0,
        "one_component": len(big) == 1,
        "short_side_ge_1.0in": short_in >= 1.0,
        "core_survives_120px": short_px_120 >= 8.0,
        "saturation_0.23_0.38": 0.23 <= sat_mean <= 0.38,
        "covered_top_dark_le_5pct": dark_pct <= 5.0,
    }
    if arch == "shop-window":
        # 하단 금지색은 v2의 하단 레벨 띠 바로 위 삽화가 띠 색과 부딪히지 않는지 보는
        # 게이트다. D안(쿼터바운드)에는 하단 띠가 없고 삽화가 아래 도련까지 가므로
        # 이 게이트는 적용하지 않는다(측정값은 그대로 보고한다).
        gates["bottom_forbidden_le_2pct"] = forb_pct <= 2.0
    return {
        "level": book.level,
        "title": book.full_title,
        "visible_art_in": round(vis_w_in, 3),
        "visible_art_px_at_120": [THUMB_W, round(visible.height * THUMB_W / visible.width)],
        "uncolored_pct": round(white_px / total * 100, 1),
        "components_ge_0.4in2": len(comps),
        "components_ge_5pct": len(big),
        "largest_short_in": round(short_in, 2),
        "largest_long_in": round(long_in, 2),
        "largest_short_px_at_120": round(short_px_120, 1),
        "saturation_mean": round(sat_mean, 3),
        "bottom_forbidden_pct": round(forb_pct, 2),
        "bottom_band_gate": "applied" if arch == "shop-window" else "n/a (D안은 하단 띠 없음)",
        "covered_top_dark_pct": round(dark_pct, 2),
        "gates": gates,
        "pass": all(gates.values()),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="표지 삽화 검수기 (패밀리룩 v2 창 기준)")
    ap.add_argument("--level", type=int, required=True, choices=sorted(bc.BOOKS))
    ap.add_argument("--art", required=True, help="생성한 삽화 PNG/JPG")
    ap.add_argument("--arch", choices=("shop-window", "quarter-bound"), default="shop-window",
                    help="표지 아키텍처 — quarter-bound(D안)는 좌 0.85in 띠와 상단 제목 여백을 뺀다")
    ap.add_argument("--art-start", type=float,
                    help="[D안] 삽화가 시작하는 높이(in, 재단선 기준). 기본은 자동 감지")
    ap.add_argument("--json", help="계측 결과 JSON(여러 장이면 덧붙인다)")
    ap.add_argument("--thumb", help="앞표지 120px 썸네일 PNG 저장(서체 필요)")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)

    book = bc.BOOKS[a.level]
    _, visible, covered = paste_art(Path(a.art), book, arch=a.arch, art_start=a.art_start)
    vis_w_in = (bc.BLEED_IN + book.trim_w - bc.QUARTER_BAND_IN
                if a.arch == "quarter-bound" else None)
    res = measure(visible, covered, book, vis_w_in, arch=a.arch)

    if a.thumb:
        try:
            front = ((bc.QuarterBoundCover(book, dpi=300, art=a.art, art_top_in=a.art_start)
                      .render_front()) if a.arch == "quarter-bound"
                     else bc.FamilyLookCover(book, dpi=300, art=a.art).render_front())
            t = front.resize((THUMB_W, round(front.height * THUMB_W / front.width)), Image.LANCZOS)
            Path(a.thumb).parent.mkdir(parents=True, exist_ok=True)
            t.save(a.thumb)
        except FileNotFoundError as exc:
            print(f"[warn] 썸네일 생략 — {exc}", file=sys.stderr)

    if not a.quiet:
        print(f"[Lv.{res['level']}] {res['title']}")
        print(f"  보이는 삽화   {res['visible_art_in']}in  ({res['visible_art_px_at_120'][0]}×{res['visible_art_px_at_120'][1]}px @120)")
        print(f"  미채색 면적   {res['uncolored_pct']}%   (목표 18~25 · 허용 15~30)")
        print(f"  연결 성분     {res['components_ge_0.4in2']}개 / 5%↑ {res['components_ge_5pct']}개  (1개만)")
        print(f"  가장 큰 성분  짧은 변 {res['largest_short_in']}in · 긴 변 {res['largest_long_in']}in  (≥1.0in)")
        print(f"  120px 코어    {res['largest_short_px_at_120']}px  (≥8px)")
        print(f"  채도 평균     {res['saturation_mean']}  (0.23~0.38)")
        _band = "≤2%" if a.arch == "shop-window" else "D안 면제 — 하단 띠 없음"
        print(f"  하단 금지색   {res['bottom_forbidden_pct']}%  ({_band})")
        print(f"  덮이는 상단 어두움 {res['covered_top_dark_pct']}%  (≤5%)")
        bad = [k for k, v in res["gates"].items() if not v]
        print("  판정  " + ("✅ 통과" if res["pass"] else "❌ 실패 — " + ", ".join(bad)))

    if a.json:
        path = Path(a.json)
        path.parent.mkdir(parents=True, exist_ok=True)
        rows = []
        if path.exists():
            try:
                rows = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                rows = []
        rows.append(res)
        path.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")

    return 0 if res["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
