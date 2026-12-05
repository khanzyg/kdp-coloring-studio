#!/usr/bin/env python3
"""
inspect_samples.py — 생성 도안(PNG/JPG)이 컬러링북 인쇄 기준을 넘는지 자동 검사한다.

무엇을 재나 (성인 힐링 시범 3권 기획서 2026-12-04 §8-3 preflight 25항목 중 이미지에서 잴 수 있는 것)
  P05 실효 ppi        도안 상자 폭 ÷ 실제 픽셀 폭
  P09 회색·유색       회색 음영 비율, 유색 픽셀 비율
  P11 최소 구역 면적  닫힌 흰 구역 중 가장 작은 것(mm²)
  P12 최소 흰 폭      흰 구역 중심선에서 잰 통로 폭의 5퍼센타일(mm) · 0mm 는 FAIL
  P13 구역 수         닫힌 흰 구역 개수 (레벨별 목표 범위)
  P14 선밀도          선 길이(mm) ÷ 도안 상자 면적(cm²)
  P22 임계값 안정성   Otsu T-8/T/T+8 에서 구역 수 변화율(2% 이상이면 실패)
  + P07 선 굵기       0.8pt 하한만 FAIL, 목표 범위 ±30% 이탈은 WARN
  + 테두리 잉크(프레임) 여부, 가로세로 비율(2% 엄격)

측정 계약
  - 원본은 건드리지 않는다. 8비트 회색으로 변환한 사본만 분석한다.
  - 잉크 = 회색값 ≤ Otsu 임계 T. 흰 구역 = 잉크에 둘러싸인 흰 픽셀의 4-연결 성분.
  - 이미지 테두리에 닿는 흰 성분은 배경으로 보고 구역 수에서 뺀다(초안과 동일 규칙).
  - 선 굵기 = 2 × 잉크 면적 ÷ 잉크 둘레(면적÷둘레 근사). 선 길이 = 잉크 면적 ÷ 선 굵기.
  - 흰 폭은 잉크까지의 거리변환(3-4 체임퍼)에서 흰 구역의 능선(국소 최대) 픽셀 값의 분포로 잰다.
    → 값이 클수록 여유, 작을수록 좁은 통로.

사용 예
  python scripts/inspect_samples.py                          # samples/pilot/lv1~lv3 자동 스캔
  python scripts/inspect_samples.py samples/pilot/lv2        # 폴더 지정
  python scripts/inspect_samples.py my.png --level Lv.3      # 파일 하나
  python scripts/inspect_samples.py --json output/ins.json --md output/ins.md
  python scripts/inspect_samples.py --fail-on-fail           # 하나라도 FAIL 이면 종료코드 1

의존성: Pillow + numpy  ( pip install Pillow numpy )
  - 600dpi 도안(4500×6150)은 2,700만 픽셀이라 순수 파이썬으로는 수 분이 걸린다.
  - 두 패키지 모두 무료·공개 패키지이고, PDF 조판 스크립트는 기존대로 표준 라이브러리+Pillow만 쓴다.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:
    import numpy as np
    from PIL import Image, ImageOps
except ImportError:  # pragma: no cover
    sys.exit("Pillow 와 numpy 가 필요합니다:  pip install Pillow numpy")

REPO_ROOT = Path(__file__).resolve().parents[1]
KST = timezone(timedelta(hours=9))
PT_PER_MM = 72.0 / 25.4

# ---------------------------------------------------------------- 레벨 기준
# art_w/art_h: 도안 상자(인치), region_count: 목표 (최소, 최대), stroke: (외곽, 내부) pt
LEVELS: dict[str, dict] = {
    # Lv.1 구역 범위는 40–50 이다. 8.5×8.5 정사각 88쪽 · 도안 40장 결정서 §2와
    # 장면표(001·003 = 40, 최대 50)에 맞춘 값 — 41–49 로 두면 001·003 이 P13 에서 바로 FAIL 이 된다.
    "Lv.1": dict(book="Rooms in Little Things", art_w=7.5, art_h=7.75, ppi=300,
                 region_min=36.0, region_count=(40, 50), white_min=5.0,
                 density_max=16.0, stroke=(3.5, 2.5)),
    "Lv.2": dict(book="The Weekend Workshop", art_w=7.5, art_h=10.25, ppi=300,
                 region_min=24.0, region_count=(99, 121), white_min=4.0,
                 density_max=26.0, stroke=(2.0, 1.5)),
    "Lv.3": dict(book="Fine Line Sanctuary", art_w=7.5, art_h=10.25, ppi=600,
                 region_min=9.0, region_count=(198, 242), white_min=2.3,
                 density_max=40.0, stroke=(1.2, 0.9)),
}
FOLDER_LEVEL = {"lv1": "Lv.1", "lv2": "Lv.2", "lv3": "Lv.3", "1": "Lv.1", "2": "Lv.2", "3": "Lv.3"}

# P07 선 굵기 판정 — 0.8pt 하한만 FAIL, 목표 범위 이탈은 WARN
#   stroke_pt 는 2 × 잉크면적 ÷ 둘레 근사라 ±0.1pt 단위 하드 게이트는 오탐이 난다.
#   그래서 목표(외곽/내부 pt)에서 30% 넘게 벗어나면 WARN 으로만 알리고, 사람이 눈으로 본다.
STROKE_FLOOR_PT = 0.8
STROKE_WARN_RATIO = 0.3


# ---------------------------------------------------------------- 기본 계측


def load_gray(path: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(회색 8비트, RGB 8비트, 원본 크기) — PNG/JPG 모두 흰 배경으로 눕힌다."""
    im = Image.open(path)
    im = ImageOps.exif_transpose(im)
    if im.mode in ("RGBA", "LA", "P"):
        rgba = im.convert("RGBA")
        bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        im = Image.alpha_composite(bg, rgba)
    rgb = np.asarray(im.convert("RGB"), dtype=np.uint8)
    gray = np.asarray(im.convert("L"), dtype=np.uint8)
    return gray, rgb, np.array(rgb.shape[:2][::-1])  # (w, h)


def otsu_threshold(gray: np.ndarray) -> int:
    hist = np.bincount(gray.ravel(), minlength=256).astype(np.float64)
    levels = np.arange(256, dtype=np.float64)
    total = hist.sum()
    w_b = np.cumsum(hist)
    w_f = total - w_b
    sum_b = np.cumsum(hist * levels)
    sum_all = sum_b[-1]
    with np.errstate(divide="ignore", invalid="ignore"):
        m_b = sum_b / w_b
        m_f = (sum_all - sum_b) / w_f
        between = w_b * w_f * (m_b - m_f) ** 2
    between = np.nan_to_num(between, nan=-1.0)
    return int(np.argmax(between))


def white_components(white: np.ndarray) -> np.ndarray:
    """테두리에 닿지 않는 흰 성분(색칠 구역)의 면적(px) 배열을 돌려준다.

    행마다 흰 '구간(run)'을 뽑아 유니온파인드로 잇는 방식 — 2,700만 픽셀도 수 초.
    """
    h, w = white.shape
    parent: list[int] = []
    area: list[int] = []
    border: list[bool] = []

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    prev: list[tuple[int, int, int]] = []
    for y in range(h):
        row = white[y]
        cur: list[tuple[int, int, int]] = []
        if row.any():
            d = np.diff(row.view(np.int8))
            starts = np.flatnonzero(d == 1) + 1
            ends = np.flatnonzero(d == -1) + 1
            if row[0]:
                starts = np.concatenate(([0], starts))
            if row[-1]:
                ends = np.concatenate((ends, [w]))
            for s, e in zip(starts.tolist(), ends.tolist()):
                idx = len(parent)
                parent.append(idx)
                area.append(e - s)
                border.append(y == 0 or y == h - 1 or s == 0 or e == w)
                cur.append((s, e, idx))
        i = j = 0
        while i < len(cur) and j < len(prev):
            s1, e1, i1 = cur[i]
            s2, e2, i2 = prev[j]
            if s1 < e2 and s2 < e1:
                union(i1, i2)
            if e1 <= e2:
                i += 1
            else:
                j += 1
        prev = cur

    agg: dict[int, list] = {}
    for idx in range(len(parent)):
        r = find(idx)
        slot = agg.get(r)
        if slot is None:
            agg[r] = [area[idx], border[idx]]
        else:
            slot[0] += area[idx]
            slot[1] = slot[1] or border[idx]
    inner = [a for a, b in agg.values() if not b]
    return np.array(inner, dtype=np.float64)


def chamfer_distance(ink: np.ndarray) -> np.ndarray:
    """잉크까지의 3-4 체임퍼 거리(픽셀 단위, 3 = 직교 1px)."""
    h, w = ink.shape
    big = np.float32(3.0e6)
    d = np.where(ink, np.float32(0.0), big).astype(np.float32)
    step = (3.0 * np.arange(w, dtype=np.float32))
    for y in range(h):
        row = d[y]
        row = np.minimum(row, np.minimum.accumulate(row - step) + step)
        if y:
            up = d[y - 1]
            cand = np.minimum(up + 3.0,
                              np.minimum(np.concatenate(([big], up[:-1])) + 4.0,
                                         np.concatenate((up[1:], [big])) + 4.0))
            row = np.minimum(row, cand)
        d[y] = row
    for y in range(h - 1, -1, -1):
        row = d[y]
        rev = np.minimum.accumulate((row + step)[::-1])[::-1] - step
        row = np.minimum(row, rev)
        if y < h - 1:
            dn = d[y + 1]
            cand = np.minimum(dn + 3.0,
                              np.minimum(np.concatenate(([big], dn[:-1])) + 4.0,
                                         np.concatenate((dn[1:], [big])) + 4.0))
            row = np.minimum(row, cand)
        d[y] = row
    return d / np.float32(3.0)  # 픽셀 단위


def ridge_values(dist: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """mask 안에서 거리변환의 '능선'(3×3 국소 최대) 픽셀 값만 모은다."""
    h, w = dist.shape
    out = []
    none = np.float32(-1.0)
    for y in range(h):
        row = dist[y]
        vert = np.maximum(dist[y - 1], dist[y + 1]) if 0 < y < h - 1 else none
        left = np.empty(w, np.float32)
        right = np.empty(w, np.float32)
        left[0], left[1:] = none, row[:-1]
        right[-1], right[:-1] = none, row[1:]
        m = (row >= vert) & (row >= left) & (row >= right) & mask[y]
        if m.any():
            out.append(row[m])
    return np.concatenate(out) if out else np.empty(0, np.float32)


def background_mask(white: np.ndarray) -> np.ndarray:
    """테두리에 닿는 흰 영역(=배경)을 스팬 채우기로 표시한다. 구간 단위라 빠르다."""
    h, w = white.shape
    bg = np.zeros_like(white)
    stack: list[tuple[int, int]] = []
    for x in np.flatnonzero(white[0]).tolist():
        stack.append((0, x))
    for x in np.flatnonzero(white[-1]).tolist():
        stack.append((h - 1, x))
    for y in np.flatnonzero(white[:, 0]).tolist():
        stack.append((y, 0))
    for y in np.flatnonzero(white[:, -1]).tolist():
        stack.append((y, w - 1))
    while stack:
        y, x = stack.pop()
        if not white[y, x] or bg[y, x]:
            continue
        row = white[y]
        s = x
        while s > 0 and row[s - 1] and not bg[y, s - 1]:
            s -= 1
        e = x
        while e + 1 < w and row[e + 1] and not bg[y, e + 1]:
            e += 1
        bg[y, s:e + 1] = True
        for ny in (y - 1, y + 1):
            if 0 <= ny < h:
                seg = white[ny, s:e + 1] & ~bg[ny, s:e + 1]
                idx = np.flatnonzero(seg)
                if idx.size:
                    brk = np.flatnonzero(np.diff(idx) > 1)
                    starts = np.concatenate(([idx[0]], idx[brk + 1])) if brk.size else idx[:1]
                    stack.extend((ny, s + int(st)) for st in starts)
    return bg


def erode_bool(mask: np.ndarray, k: int = 2) -> np.ndarray:
    """k 픽셀 사각형 침식(가로·세로 분리). 1~2px 짜리 선 가장자리 띠를 걸러 낸다."""
    out = mask.copy()
    for s in range(1, k + 1):
        out[:, :-s] &= mask[:, s:]
        out[:, s:] &= mask[:, :-s]
    tmp = out.copy()
    for s in range(1, k + 1):
        out[:-s, :] &= tmp[s:, :]
        out[s:, :] &= tmp[:-s, :]
    return out


def dilate_bool(mask: np.ndarray, k: int = 2) -> np.ndarray:
    """k 픽셀 사각형 팽창(가로·세로 분리)."""
    out = mask.copy()
    for s in range(1, k + 1):
        out[:, s:] |= mask[:, :-s]
        out[:, :-s] |= mask[:, s:]
    tmp = out.copy()
    for s in range(1, k + 1):
        out[s:, :] |= tmp[:-s, :]
        out[:-s, :] |= tmp[s:, :]
    return out


# ---------------------------------------------------------------- 한 장 검사


def inspect(path: Path, level: str) -> dict:
    spec = LEVELS[level]
    gray, rgb, (w, h) = load_gray(path)

    px_per_mm = w / (spec["art_w"] * 25.4)
    mm2_per_px = 1.0 / (px_per_mm ** 2)
    eff_ppi = w / spec["art_w"]

    # --- P09 유색·회색 음영 ---
    b, g, r = (rgb[..., 0].astype(np.int16), rgb[..., 1].astype(np.int16), rgb[..., 2].astype(np.int16))
    chroma = np.maximum(np.maximum(b, g), r) - np.minimum(np.minimum(b, g), r)
    color_ratio = float((chroma > 24).mean())
    fringe = dilate_bool((gray <= 60) | (gray >= 245), 2)
    mid = (gray > 60) & (gray < 205) & (chroma <= 24)
    # 205~244 의 옅은 회색이 사각지대였다(리뷰 #4794717302).
    # 경계값 205 도 포함한다 — 위 mid 조건이 gray < 205 라서 205 가 어느 쪽에도
    # 안 걸려 '회색 면적 0%'로 빠졌다(리뷰 #issuecomment-7402003469, 덱스 확인).
    # 선 가장자리 안티에일리어싱은 1~2px 띠라서 침식으로 사라지고, 넓게 칠한 면만 남는다.
    light = (gray >= 205) & (gray < 245) & (chroma <= 24)
    broad_light = dilate_bool(erode_bool(light, 2), 2) & light
    mid_ratio = float(((mid & ~fringe) | broad_light).mean())
    light_gray_ratio = float(broad_light.mean())

    # --- 임계값·구역(P13) · 안정성(P22) ---
    t = otsu_threshold(gray)
    counts = {}
    areas_at_t = np.empty(0)
    for label, thr in (("T-8", t - 8), ("T", t), ("T+8", t + 8)):
        thr = max(1, min(254, thr))  # 순수 흑백 이미지에서 T=0 이 나와도 범위를 벗어나지 않게
        areas = white_components(gray > thr)
        counts[label] = len(areas)
        if label == "T":
            areas_at_t = areas
    n0 = len(areas_at_t)
    a_min_px = float(areas_at_t.min()) if n0 else 0.0
    a_med_px = float(np.median(areas_at_t)) if n0 else 0.0
    stability = 0.0 if n0 == 0 else 100.0 * max(abs(counts["T-8"] - n0),
                                               abs(counts["T+8"] - n0)) / n0

    # --- 잉크·선 굵기·선 밀도(P14) ---
    ink = gray <= t
    ink_px = float(ink.sum())
    edge = np.zeros_like(ink)
    edge[:, 1:] |= ink[:, 1:] != ink[:, :-1]
    edge[:, :-1] |= ink[:, :-1] != ink[:, 1:]
    edge[1:, :] |= ink[1:, :] != ink[:-1, :]
    edge[:-1, :] |= ink[:-1, :] != ink[1:, :]
    perimeter = float((ink & edge).sum())
    stroke_px = (2.0 * ink_px / perimeter) if perimeter else 0.0
    skel_mm = (ink_px / stroke_px) / px_per_mm if stroke_px else 0.0
    box_cm2 = (w / px_per_mm / 10.0) * (h / px_per_mm / 10.0)
    density = skel_mm / box_cm2 if box_cm2 else 0.0

    # --- 흰 폭(P12) · 선 굵기 교차확인 ---
    dist = chamfer_distance(ink)
    white = gray > t
    inner_white = white & ~background_mask(white)
    wvals = ridge_values(dist, inner_white)
    widths_px = 2.0 * wvals[wvals > 0.5]
    # 0.5mm 미만 통로는 '색칠 통로'가 아니라 실금(실제 구멍)이다 — P11이 따로 잡는다.
    real = widths_px[widths_px >= 0.5 * px_per_mm]
    pool = real if real.size else widths_px
    white_p5_mm = float(np.percentile(pool, 5) / px_per_mm) if pool.size else 0.0
    white_p25_mm = float(np.percentile(pool, 25) / px_per_mm) if pool.size else 0.0
    white_med_mm = float(np.median(pool) / px_per_mm) if pool.size else 0.0

    # --- 테두리 잉크(프레임) ---
    ring = 3
    border_ink = float(max(ink[:ring, :].mean(), ink[-ring:, :].mean(),
                           ink[:, :ring].mean(), ink[:, -ring:].mean()))

    aspect = w / h
    aspect_target = spec["art_w"] / spec["art_h"]

    row = dict(
        file=path.name, path=str(path), level=level, book=spec["book"],
        size_px=[int(w), int(h)], eff_ppi=round(eff_ppi, 1), ppi_required=spec["ppi"],
        aspect=round(aspect, 4), aspect_target=round(aspect_target, 4),
        otsu_T=t,
        regions=n0, regions_Tm8=counts["T-8"], regions_Tp8=counts["T+8"],
        regions_below_min=int((areas_at_t * mm2_per_px < spec["region_min"]).sum()) if n0 else 0,
        regions_target=list(spec["region_count"]),
        stability_pct=round(stability, 2),
        min_region_mm2=round(a_min_px * mm2_per_px, 2),
        median_region_mm2=round(a_med_px * mm2_per_px, 2),
        region_min_required=spec["region_min"],
        white_p5_mm=round(white_p5_mm, 2), white_p25_mm=round(white_p25_mm, 2),
        white_median_mm=round(white_med_mm, 2),
        white_min_required=spec["white_min"],
        stroke_pt=round(stroke_px / px_per_mm * PT_PER_MM, 2),
        stroke_target_pt=list(spec["stroke"]),
        density_mm_cm2=round(density, 2), density_max=spec["density_max"],
        color_ratio=round(color_ratio, 5), midtone_ratio=round(mid_ratio, 5),
        light_gray_ratio=round(light_gray_ratio, 5),
        border_ink=round(border_ink, 4),
        ink_ratio=round(ink_px / (w * h), 4),
    )
    row["verdict"], row["fails"], row["warns"] = judge(row)
    return row


def judge_stroke(r: dict) -> tuple[bool, bool]:
    """P07 선 굵기 — (FAIL 여부, WARN 여부).

    - 측정 굵기가 0.8pt 하한보다 가늘면 FAIL (인쇄에서 선이 끊긴다).
    - 목표(외곽/내부 pt) 범위 ±30% 를 벗어나면 WARN 만 — 근사 측정이라 판정은 육안.
    """
    got = r["stroke_pt"]
    if got < STROKE_FLOOR_PT:
        return True, False
    outer, inner = r["stroke_target_pt"]
    lo = max(STROKE_FLOOR_PT, min(outer, inner) * (1.0 - STROKE_WARN_RATIO))
    hi = max(outer, inner) * (1.0 + STROKE_WARN_RATIO)
    return False, not (lo <= got <= hi)


def judge(r: dict) -> tuple[str, list[str], list[str]]:
    f: list[str] = []
    w: list[str] = []
    if r["eff_ppi"] < r["ppi_required"] - 0.5:
        f.append("P05:ppi")
    if r["color_ratio"] > 0.0005:
        f.append("P09:color")
    if r["midtone_ratio"] > 0.002:
        f.append("P09:gray")
    stroke_fail, stroke_warn = judge_stroke(r)
    if stroke_fail:
        f.append("P07:stroke")
    elif stroke_warn:
        w.append("P07:stroke")
    if r["min_region_mm2"] < r["region_min_required"]:
        f.append("P11:region_min")
    # white_p5_mm == 0 은 '흰 통로가 없다(도안이 막혔다)' 또는 '측정 불가'다.
    # 예전에는 `and white_p5_mm > 0` 이 0mm 를 PASS 로 통과시켰다(우회) — 이제 FAIL 이다.
    if r["white_p5_mm"] < r["white_min_required"]:
        f.append("P12:white_gap")
    if not (r["regions_target"][0] <= r["regions"] <= r["regions_target"][1]):
        f.append("P13:regions")
    if r["density_mm_cm2"] > r["density_max"]:
        f.append("P14:density")
    if r["stability_pct"] >= 2.0:
        f.append("P22:stability")
    if r["border_ink"] > 0.2:
        f.append("frame")
    # aspect 허용은 2% 그대로 — 1:1(3.3%)·3:4(2.5%) 출력을 통과시키려면 완화가 아니라
    # 생성 단계에서 정확 비율을 강제하고, 어긋난 출력은 흰 여백만 덧대 맞춘 뒤 다시 잰다.
    if abs(r["aspect"] - r["aspect_target"]) / r["aspect_target"] > 0.02:
        f.append("aspect")
    return ("PASS" if not f else "FAIL"), f, w


# ---------------------------------------------------------------- 출력


def print_table(rows: list[dict]) -> None:
    if not rows:
        print("검사할 이미지가 없습니다.")
        return
    hdr = f"{'파일':<34}{'Lv':<6}{'px':>11}{'ppi':>6}{'구역':>6}{'최소mm2':>9}{'흰폭mm':>8}{'밀도':>7}{'안정%':>7}  판정"
    print(hdr)
    print("-" * len(hdr))
    for r in rows:
        print(f"{r['file'][:33]:<34}{r['level']:<6}"
              f"{r['size_px'][0]:>5}x{r['size_px'][1]:<5}{r['eff_ppi']:>6.0f}"
              f"{r['regions']:>6}{r['min_region_mm2']:>9.1f}{r['white_p5_mm']:>8.2f}"
              f"{r['density_mm_cm2']:>7.2f}{r['stability_pct']:>7.2f}  {r['verdict']}"
              + (f"  ({', '.join(r['fails'])})" if r["fails"] else "")
              + (f"  [WARN {', '.join(r['warns'])}]" if r.get("warns") else ""))
    print()
    for r in rows:
        if r["fails"]:
            print(f"  ! {r['file']}: {', '.join(r['fails'])}")
        elif r.get("warns"):
            print(f"  ~ {r['file']}: 육안 확인 {', '.join(r['warns'])}")


def write_markdown(rows: list[dict], path: Path) -> None:
    now = datetime.now(KST)
    lines = [
        f"# 도안 자동검수 리포트 — {now:%Y-%m-%d %H:%M} KST",
        "",
        "`scripts/inspect_samples.py` 실행 결과. 기준: `docs/03-plans/` 힐링 3권 기획 §8-3.",
        "",
        "| 파일 | Lv | 크기(px) | ppi | 구역 | 목표구역 | 최소구역 mm² | 흰 폭 p5 mm | 선밀도 | 안정성 % | 선 굵기 pt | 판정 |",
        "| --- | --- | --- | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for r in rows:
        lines.append(
            f"| {r['file']} | {r['level']} | {r['size_px'][0]}×{r['size_px'][1]} | {r['eff_ppi']:.0f} | "
            f"{r['regions']} | {r['regions_target'][0]}~{r['regions_target'][1]} | "
            f"{r['min_region_mm2']:.1f} (≥{r['region_min_required']:.0f}) | "
            f"{r['white_p5_mm']:.2f} (≥{r['white_min_required']}) | "
            f"{r['density_mm_cm2']:.2f} (≤{r['density_max']:.0f}) | "
            f"{r['stability_pct']:.2f} (<2) | {r['stroke_pt']:.2f} | "
            f"**{r['verdict']}**{' — ' + ', '.join(r['fails']) if r['fails'] else ''}"
            f"{' (WARN: ' + ', '.join(r['warns']) + ')' if r.get('warns') else ''} |"
        )
    lines += ["", "## 메모", "",
              "- `최소구역 mm²`·`흰 폭`·`선밀도`는 재현 가능한 근사치다(파일 머리말의 측정 계약 참고).",
              "- P11·P12·P13 은 REGEN(재생성), P05·P09 는 BLOCK, P22 는 REGEN 판정이다.",
              "- P07 은 0.8pt 하한만 FAIL 이고, 목표 굵기에서 30% 넘게 벗어나면 WARN(육안 판정)이다.",
              "- PASS/FAIL/WARN 판정을 내려도 최종 판정은 눈으로 한 번 더 본다(장면 의도·구도는 자동으로 못 잰다).", ""]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def guess_level(path: Path) -> str | None:
    for part in [path.parent.name] + [path.stem]:
        key = part.lower().replace(" ", "")
        if key in FOLDER_LEVEL:
            return FOLDER_LEVEL[key]
        if key.startswith(("lv1", "lv2", "lv3")):
            return "Lv." + key[2]
    return None


def collect(targets: list[Path], default_dirs: list[Path], quiet: bool = False) -> list[tuple[Path, str | None]]:
    files: list[tuple[Path, str | None]] = []
    roots = targets or default_dirs
    for t in roots:
        if t.is_file():
            lv = guess_level(t)
            if lv is None and not quiet:
                print(f"[!] 레벨을 알 수 없습니다(파일명에 lv1~lv3 이 없음): {t}")
            files.append((t, lv))
        elif t.is_dir():
            for p in sorted(t.iterdir()):
                if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
                    lv = guess_level(p) or guess_level(t)
                    if lv is None and not quiet:
                        print(f"[!] 레벨을 알 수 없습니다: {p}")
                    files.append((p, lv))
        elif not targets:
            continue  # 기본 폴더가 아직 없으면 조용히 넘어간다
        else:
            print(f"[!] 경로가 없습니다: {t}")
    return files


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="생성 도안이 컬러링북 인쇄 기준(레벨별)을 넘는지 검사한다.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="예) python scripts/inspect_samples.py\n"
               "    python scripts/inspect_samples.py samples/pilot/lv1\n"
               "    python scripts/inspect_samples.py my.png --level Lv.3",
    )
    ap.add_argument("targets", nargs="*", help="폴더 또는 이미지 파일 (기본: samples/pilot/lv1~lv3)")
    ap.add_argument("--level", choices=list(LEVELS), help="레벨을 직접 지정(파일 하나 검사할 때)")
    ap.add_argument("--json", help="JSON 리포트 경로 (기본 output/inspection.json)")
    ap.add_argument("--md", help="Markdown 리포트 경로 (기본 output/inspection.md)")
    ap.add_argument("--fail-on-fail", action="store_true", help="FAIL 이 하나라도 있으면 종료코드 1")
    args = ap.parse_args(argv)

    targets = [Path(t) if Path(t).is_absolute() else REPO_ROOT / t for t in args.targets]
    defaults = [REPO_ROOT / "samples" / "pilot" / f"lv{i}" for i in (1, 2, 3)]
    pairs = collect(targets, defaults, quiet=bool(args.level))
    if args.level:
        pairs = [(p, args.level) for p, _ in pairs]

    if not pairs:
        print("검사할 이미지가 없습니다. samples/pilot/lv1~lv3 에 생성한 PNG/JPG 를 넣어 주세요.")
        return 2

    rows = []
    for p, lv in pairs:
        print(f"[검사] {p.name} ({lv or '레벨 미지정'}) ...", end="", flush=True)
        if not lv:
            # 예전에는 inspect() 안에서 KeyError 가 나고, 그 except 안에서 또 KeyError 를 내
            # 한 장 때문에 전체 배치(다른 정상 이미지 포함)가 중단됐다(리뷰 #4794717311).
            print(" 건너뜀 — 레벨을 알 수 없음")
            rows.append(dict(file=p.name, path=str(p), level="", verdict="ERROR",
                             fails=["레벨 판별 실패: 파일명·폴더명에 lv1~lv3 이 없고 --level 도 없음"],
                             book=""))
            continue
        try:
            r = inspect(p, lv)
        except Exception as exc:  # noqa: BLE001
            print(f" 실패: {exc}")
            rows.append(dict(file=p.name, path=str(p), level=lv, verdict="ERROR",
                             fails=[str(exc)], book=(LEVELS.get(lv) or {}).get("book", "")))
            continue
        rows.append(r)
        print(f" {r['verdict']}")

    print()
    ok_rows = [r for r in rows if r["verdict"] != "ERROR"]
    print_table(ok_rows)

    json_path = Path(args.json) if args.json else REPO_ROOT / "output" / "inspection.json"
    md_path = Path(args.md) if args.md else REPO_ROOT / "output" / "inspection.md"
    json_path = json_path if json_path.is_absolute() else REPO_ROOT / json_path
    md_path = md_path if md_path.is_absolute() else REPO_ROOT / md_path
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    write_markdown(ok_rows, md_path)
    passed = sum(1 for r in ok_rows if r["verdict"] == "PASS")
    warned = sum(1 for r in ok_rows if r.get("warns"))
    print(f"\n[리포트] {json_path}  ·  {md_path}")
    print(f"[요약] PASS {passed} / {len(rows)}" + (f"  (WARN {warned}장 — 육안 확인)" if warned else ""))

    if args.fail_on_fail and any(r["verdict"] != "PASS" for r in rows):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
