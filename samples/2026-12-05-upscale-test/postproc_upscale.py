#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""생성본 → 인쇄용 300/600dpi 업스케일 + 선 정리 후처리 프로토타입.

  A  안전 단계: 정확한 캔버스로 업스케일 → 조명 평탄화 → 이진화 → 잔점 제거 → 선 굵기 정규화(기하 실측 기준)
  B  구역 정리 단계: A + 최소 미만 구역 메우기 (그림을 실제로 바꾼다)

선 굵기는 inspect_samples.py의 2A/P 근사와 별도로, 행/열 주사선의 잉크 런 길이 중앙값(기하 폭)을 함께 잰다.
"""
from __future__ import annotations
import argparse, json
from pathlib import Path
import numpy as np
import cv2

CANVAS = {"Lv.1": (2250, 2325, 300), "Lv.2": (2250, 3075, 300), "Lv.3": (4500, 6150, 600)}
STROKE = {"Lv.1": 3.0, "Lv.2": 1.75, "Lv.3": 1.05}      # 외곽/내부의 중간값 pt
MINREG_MM2 = {"Lv.1": 36.0, "Lv.2": 24.0, "Lv.3": 9.0}


def read_gray(p: Path) -> np.ndarray:
    im = cv2.imread(str(p), cv2.IMREAD_GRAYSCALE)
    if im is None:
        raise SystemExit(f"cannot read {p}")
    return im


def flatten(gray: np.ndarray) -> np.ndarray:
    k = max(15, (min(gray.shape) // 40) | 1)
    bg = cv2.morphologyEx(gray, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    bg = np.maximum(bg, 1)
    return np.clip(gray.astype(np.float32) / bg * 255.0, 0, 255).astype(np.uint8)


def binarize(gray: np.ndarray) -> np.ndarray:
    """p5(잉크 코어)와 p95(종이)의 중간에서 자른다. Otsu는 앤티에일리어싱에 치우친다."""
    p5, p95 = np.percentile(gray, 5), np.percentile(gray, 95)
    t = (p5 + p95) / 2
    return (gray < t).astype(np.uint8)


def drop_specks(ink: np.ndarray, min_area: int) -> np.ndarray:
    n, lab, stats, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    keep = np.zeros(n, dtype=bool)
    keep[np.where(stats[:, cv2.CC_STAT_AREA] >= min_area)[0]] = True
    keep[0] = False
    return keep[lab].astype(np.uint8)


def run_width(ink: np.ndarray) -> float:
    """기하 선 굵기(px): 행·열 주사선의 잉크 런 길이 중앙값."""
    runs = []
    for axis in (0, 1):
        m = ink if axis == 0 else ink.T
        idx = np.random.default_rng(0).choice(m.shape[0], size=min(400, m.shape[0]), replace=False)
        for r in idx:
            row = m[r]
            d = np.diff(np.concatenate(([0], row, [0])))
            starts, ends = np.where(d == 1)[0], np.where(d == -1)[0]
            L = ends - starts
            runs.extend(L[(L > 1) & (L < 200)].tolist())
    return float(np.median(runs)) if runs else 0.0


def stroke_2ap(ink: np.ndarray) -> float:
    area = int(ink.sum())
    if area == 0:
        return 0.0
    cnts, _ = cv2.findContours(ink, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    per = sum(cv2.arcLength(c, True) for c in cnts) / 2.0
    return 2.0 * area / max(per, 1.0)


def fit_width(ink: np.ndarray, target_px: float, max_pass: int = 8) -> np.ndarray:
    """3×3 침식/팽창 한 번에 기하 폭이 약 3.7px 줄거나 는다."""
    for _ in range(max_pass):
        w = run_width(ink)
        if w == 0 or abs(w - target_px) <= max(1.2, 0.18 * target_px):
            break
        ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        ink = cv2.erode(ink, ker) if w > target_px else cv2.dilate(ink, ker)
    return ink


def fill_small_regions(ink: np.ndarray, min_px: int, factor: float = 1.0) -> np.ndarray:
    h, w = ink.shape
    pad = np.zeros((h + 2, w + 2), np.uint8)
    pad[1:-1, 1:-1] = ink
    inv = (1 - pad).astype(np.uint8)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(inv, connectivity=4)
    border = set(lab[0, :]) | set(lab[-1, :]) | set(lab[:, 0]) | set(lab[:, -1])
    out = pad.copy()
    for i in range(1, n):
        if i in border:
            continue
        if stats[i, cv2.CC_STAT_AREA] < min_px * factor:
            out[lab == i] = 1
    return out[1:-1, 1:-1]


def stage_a(p: Path, lv: str):
    W, H, ppi = CANVAS[lv]
    src = read_gray(p)
    sh, sw = src.shape
    up = cv2.resize(src, (W, H), interpolation=cv2.INTER_LANCZOS4)
    up = cv2.medianBlur(up, 3)
    ink = binarize(flatten(up))
    ink = drop_specks(ink, max(8, int(ppi / 50) ** 2))
    target_px = STROKE[lv] * ppi / 72.0
    w0 = run_width(ink)
    ink = fit_width(ink, target_px)
    info = dict(level=lv, stretch_x=round(W / sw, 3), stretch_y=round(H / sh, 3),
                width_before_px=round(w0, 1), width_target_px=round(target_px, 1),
                width_after_px=round(run_width(ink), 1),
                width_after_pt=round(run_width(ink) / ppi * 72, 2),
                stroke_2ap_pt=round(stroke_2ap(ink) / ppi * 72, 2))
    return ink, info


def stage_b(ink_a: np.ndarray, lv: str, factor: float = 0.6):
    _, _, ppi = CANVAS[lv]
    min_px = int(MINREG_MM2[lv] * (ppi / 25.4) ** 2)
    ink = fill_small_regions(ink_a, min_px, factor)
    return ink


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="/workspace/work/gpt-vs-gemini")
    ap.add_argument("--out", default="/workspace/work/family-look-v2/upscale")
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--factor", type=float, default=0.6, help="B단계에서 메울 구역 크기 (최소면적 대비)")
    args = ap.parse_args()
    src, out = Path(args.src), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    pairs = [(src / f"{m}-lv{l}-001.png", f"Lv.{l}", m)
             for m in ("gpt", "gemini") for l in (1, 2, 3)
             if (src / f"{m}-lv{l}-001.png").exists()]
    if args.only:
        pairs = [p for p in pairs if any(o in p[0].stem for o in args.only)]

    report = []
    for f, lv, model in pairs:
        lvdir = out / lv.replace(".", "").lower()
        lvdir.mkdir(exist_ok=True)
        print(f"[{model} {lv}] A", flush=True)
        ink_a, info = stage_a(f, lv)
        pa = lvdir / f"{model}-{lv.replace('.','').lower()}-A.png"
        cv2.imwrite(str(pa), 255 - ink_a * 255)
        print(f"[{model} {lv}] B", flush=True)
        ink_b = stage_b(ink_a, lv, args.factor)
        pb = lvdir / f"{model}-{lv.replace('.','').lower()}-B.png"
        cv2.imwrite(str(pb), 255 - ink_b * 255)
        info.update(src=str(f), model=model, out_a=str(pa), out_b=str(pb))
        report.append(info)
        print("   ", info, flush=True)
    (out / "postproc_info.json").write_text(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
