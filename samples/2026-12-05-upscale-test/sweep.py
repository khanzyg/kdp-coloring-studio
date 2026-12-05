#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""선 굵기를 단계적으로 줄였을 때 흰 통로가 얼마나 넓어지는지 재는 스윕.

inspect_samples.py의 계측 함수를 그대로 불러 쓴다(같은 계약).
"""
import sys, json
from pathlib import Path
import cv2
import numpy as np

REPO = Path("/workspace/kdp-coloring-studio")
sys.path.insert(0, str(REPO / "scripts"))
import inspect_samples as ins   # noqa: E402

HERE = Path(__file__).resolve().parent
UP = HERE / "upscale"
CASES = [("gpt", 1), ("gpt", 2), ("gemini", 3)]
PASSES = [0, 2, 4, 6]


def main():
    rows = []
    tmp = HERE / "upscale" / "sweep"
    tmp.mkdir(parents=True, exist_ok=True)
    for model, lv in CASES:
        base = cv2.imread(str(UP / f"lv{lv}" / f"{model}-lv{lv}-A.png"), cv2.IMREAD_GRAYSCALE)
        ink = (base < 128).astype(np.uint8)
        ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        cur = ink.copy()
        for p in PASSES:
            for _ in range(2 if p else 0):      # 단계마다 2회씩 누적 침식
                cur = cv2.erode(cur, ker)
            f = tmp / f"{model}-lv{lv}-e{p}.png"
            cv2.imwrite(str(f), 255 - cur * 255)
            r = ins.inspect(f, f"Lv.{lv}")
            rows.append(dict(model=model, level=f"Lv.{lv}", erode=p,
                             regions=r["regions"], min_region=r["min_region_mm2"],
                             white=r["white_p5_mm"], density=r["density_mm_cm2"],
                             stroke=r["stroke_pt"], verdict=r["verdict"], fails=r["fails"]))
            print(rows[-1], flush=True)
    (HERE / "sweep.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
