#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""아마존 US 베스트셀러 표지 실측 — 120px 썸네일 기준 계측.

측정 항목 (모두 120px 폭 썸네일로 줄인 뒤 잰 값)
  sat      평균 채도 (HSV S, 0~1)
  paper    종이(크림/흰 배경) 비율 — L>200 & S<0.18
  dark     진한 잉크 비율 — L<60
  bleed    하단 8% 띠의 휘도 표준편차 (아트가 도련까지 차면 큼, 단색 띠면 작음)
  frame    테두리 2px 링의 휘도 - 안쪽 6% 인셋 링의 휘도 (액자형이면 큼)
  tbox     상단 45% 안 최대 진한 글자 덩어리의 높이(px) — 제목 크기 대용
  tcontr   그 글자 덩어리의 주변 배경 대비 (WCAG 대비비)
"""
import json, sys
from pathlib import Path
import numpy as np
import cv2

THUMB_W = 120


def load_thumb(path):
    im = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if im is None:
        raise SystemExit(f"cannot read {path}")
    h, w = im.shape[:2]
    nh = max(1, round(h * THUMB_W / w))
    return cv2.resize(im, (THUMB_W, nh), interpolation=cv2.INTER_AREA)


def lum_lin(bgr):
    """sRGB -> 상대휘도 (0~1)"""
    c = bgr.astype(np.float64) / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * c[..., 2] + 0.7152 * c[..., 1] + 0.0722 * c[..., 0]


def contrast(l1, l2):
    a, b = max(l1, l2), min(l1, l2)
    return (a + 0.05) / (b + 0.05)


def measure(path):
    im = load_thumb(path)
    h, w = im.shape[:2]
    hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV)
    L = (hsv[..., 2].astype(np.float64) * 0 + 0)  # placeholder
    gray = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY).astype(np.float64)
    sat = hsv[..., 1].astype(np.float64) / 255.0

    res = dict(file=Path(path).name, w=w, h=h, aspect=round(h / w, 3))
    res["sat"] = round(float(sat.mean()), 3)
    res["sat_hi"] = round(float((sat > 0.45).mean()), 3)
    res["paper"] = round(float(((gray > 200) & (sat < 0.18)).mean()), 3)
    res["dark"] = round(float((gray < 60).mean()), 3)

    # bleed: bottom 8% strip luminance sd
    bstrip = gray[int(h * 0.92):, :]
    res["bleed"] = round(float(bstrip.std()), 1)

    # frame: outer ring vs inset ring
    k = max(1, round(w * 0.06))
    outer = np.concatenate([gray[:2].ravel(), gray[-2:].ravel(), gray[:, :2].ravel(), gray[:, -2:].ravel()])
    inner = np.concatenate([gray[k:2 * k].ravel(), gray[-2 * k:-k].ravel(),
                            gray[k:-k, k:2 * k].ravel(), gray[k:-k, -2 * k:-k].ravel()])
    res["frame"] = round(float(abs(outer.mean() - inner.mean())), 1)

    # 종이 띠: 행마다 종이 픽셀 비율을 재서, 위에서부터 연속으로 50%를 넘는 구간의 높이(%)
    paper = ((gray > 195) & (sat < 0.20)).mean(axis=1) > 0.5
    top_band = 0
    for row in paper:
        if not row:
            break
        top_band += 1
    res["topband"] = round(top_band / h * 100, 1)
    # 하단 단색 띠: 아래에서부터 행 휘도 표준편차 < 8 인 구간
    row_sd = gray.std(axis=1)
    bot_band = 0
    for v in row_sd[::-1]:
        if v >= 8:
            break
        bot_band += 1
    res["botband"] = round(bot_band / h * 100, 1)

    # title glyph: largest dark blob in top 45%
    top = gray[: int(h * 0.45), :]
    ink = (top < 110).astype(np.uint8)
    ink = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, np.ones((2, 2), np.uint8))
    n, lab, stats, cent = cv2.connectedComponentsWithStats(ink, connectivity=8)
    best = None
    for i in range(1, n):
        x, y, bw, bh, area = stats[i]
        if bh < 4 or bw < 3 or area < 25:
            continue
        if x <= 1 or x + bw >= w - 1:     # 화면 밖으로 이어진 배경/테두리는 글자가 아니다
            continue
        if area > 0.20 * top.size:        # 배경 덩어리 제외
            continue
        if bw < 6 and bh > 18:            # 세로 괘선, 글자 아님
            continue
        score = bh * 1000 + area
        if best is None or score > best[0]:
            best = (score, i, (x, y, bw, bh, area))
    if best:
        _, i, (x, y, bw, bh, area) = best
        mask = (lab == i)
        gmin = top[mask].mean()
        ring = cv2.dilate(mask.astype(np.uint8), np.ones((9, 9), np.uint8)).astype(bool) & ~cv2.dilate(mask.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
        gbg = top[ring].mean() if ring.sum() > 10 else 255.0
        res["tbox"] = int(bh)
        res["tbox_pct"] = round(bh / h * 100, 1)
        res["tcontr"] = round(contrast(*[((c / 255 + 0.055) / 1.055) ** 2.4 if c / 255 > 0.04045 else c / 255 / 12.92 for c in (gmin, gbg)]), 2)
    else:
        res.update(tbox=0, tbox_pct=0.0, tcontr=0.0)
    return res


def main():
    paths = sorted(Path(p) for p in sys.argv[1:] if p != "--json")
    rows = [measure(p) for p in paths]
    hdr = f"{'file':<10}{'px':>7}{'sat':>6}{'sat>':>6}{'paper':>7}{'dark':>6}{'bleed':>7}{'frame':>7}{'topb':>6}{'botb':>6}{'tbox':>6}{'t%':>6}{'tc':>6}"
    print(hdr)
    print("-" * len(hdr))
    for r in rows:
        print(f"{r['file'][:9]:<10}{r['w']}x{r['h']:<4}{r['sat']:>6.3f}{r['sat_hi']:>6.3f}"
              f"{r['paper']:>7.3f}{r['dark']:>6.3f}{r['bleed']:>7.1f}{r['frame']:>7.1f}"
              f"{r['topband']:>6.1f}{r['botband']:>6.1f}"
              f"{r['tbox']:>6}{r['tbox_pct']:>6.1f}{r['tcontr']:>6.2f}")
    if "--json" in sys.argv:
        out = Path("covers_metrics.json")
        out.write_text(json.dumps(rows, ensure_ascii=False, indent=1))
        print("json ->", out)


if __name__ == "__main__":
    main()
