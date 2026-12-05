#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""scripts/inspect_cover_art.py — 표지 삽화 검수기 단위 테스트.

검증하는 것
  1. 삽화를 build_cover 와 같은 자리·크롭으로 앉히는가 (보이는 구간 = trim_h − 간판 − 띠)
  2. 미채색 면적·연결 성분·짧은 변·채도·금지색·덮이는 상단을 재는가
  3. 한 덩어리 18% 삽화는 통과, 흩어진 흰 면은 실패하는가
  4. CLI 종료 코드(통과 0 / 실패 1)와 --json 적재
"""
from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import build_cover as bc  # noqa: E402
import inspect_cover_art as ica  # noqa: E402

BROWN = (150, 125, 100)     # S 0.333 · 미채색 18%와 섞여도 평균 0.28 — 채도 게이트 안
PAPER = (248, 245, 238)     # L* 96 · S 0.04 — 종이 흰 면


def _art(path: Path, rects: list[tuple[int, int, int, int]], size=(1200, 1490)) -> Path:
    """단색 장면 + 지정한 사각형만 종이색으로 남긴 삽화를 만든다."""
    im = Image.new("RGB", size, BROWN)
    d = ImageDraw.Draw(im)
    for box in rects:
        d.rectangle(box, fill=PAPER)
    im.save(path)
    return path


class PasteGeometry(unittest.TestCase):
    def test_visible_band_matches_grid(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = _art(Path(tmp) / "a.png", [])
            for level in (1, 2, 3):
                book = bc.BOOKS[level]
                art, vis, cov = ica.paste_art(p, book)
                exp_h = round((book.trim_h - bc.plate_in(book.trim_w, book.trim_h) - bc.BAND_IN) * 300)
                self.assertAlmostEqual(vis.height, exp_h, delta=2, msg=f"Lv.{level} 보이는 구간 높이")
                self.assertAlmostEqual(vis.height + cov.height, art.height, delta=2)
                self.assertAlmostEqual(art.width, round((bc.BLEED_IN + book.trim_w) * 300), delta=2)

    def test_visible_height_ratio(self):
        """Lv.1 63.3% · Lv.2·3 71.6% — build_cover.metrics() 와 같은 값(간판 2.70in 통일)."""
        with tempfile.TemporaryDirectory() as tmp:
            p = _art(Path(tmp) / "a.png", [])
            for level, want in ((1, 63.3), (2, 71.6), (3, 71.6)):
                book = bc.BOOKS[level]
                _, vis, _ = ica.paste_art(p, book)
                got = vis.height / (book.trim_h * 300) * 100
                self.assertAlmostEqual(got, want, delta=0.6, msg=f"Lv.{level}")


class Measure(unittest.TestCase):
    def _res(self, rects, level=3, size=(1200, 1490)):
        with tempfile.TemporaryDirectory() as tmp:
            book = bc.BOOKS[level]
            p = _art(Path(tmp) / "a.png", rects, size)
            _, vis, cov = ica.paste_art(p, book)
            return ica.measure(vis, cov, book)

    def test_one_island_eighteen_percent_passes(self):
        # 보이는 구간(1200 × 1111)의 18% = 240,000px → 400 × 600
        res = self._res([(400, 600, 800, 1200)])
        self.assertAlmostEqual(res["uncolored_pct"], 18.0, delta=1.5)
        self.assertEqual(res["components_ge_5pct"], 1)
        self.assertGreaterEqual(res["largest_short_in"], 1.0)
        self.assertTrue(res["pass"], msg=f"실패 게이트: {[k for k, v in res['gates'].items() if not v]}")

    def test_two_islands_fail_one_component(self):
        res = self._res([(150, 600, 500, 1000), (700, 600, 1050, 1000)])
        self.assertEqual(res["components_ge_5pct"], 2)
        self.assertFalse(res["gates"]["one_component"])
        self.assertFalse(res["pass"])

    def test_fine_lines_inside_one_island_stay_one_component(self):
        """미채색 섬 안쪽에 같은 굵기의 먹선(칸)이 있어도 한 덩어리다 (Lv.3 1.2pt·24~32구역)."""
        with tempfile.TemporaryDirectory() as tmp:
            book = bc.BOOKS[3]
            p = _art(Path(tmp) / "cells.png", [(400, 600, 800, 1200)])
            im = Image.open(p)
            d = ImageDraw.Draw(im)
            for x in range(450, 800, 50):                      # 세로 칸선
                d.line([(x, 600), (x, 1200)], fill=(120, 120, 120), width=3)
            for y in range(650, 1200, 60):                     # 가로 칸선
                d.line([(400, y), (800, y)], fill=(120, 120, 120), width=3)
            im.save(p)
            _, vis, cov = ica.paste_art(p, book)
            res = ica.measure(vis, cov, book)
            self.assertEqual(res["components_ge_5pct"], 1)
            self.assertTrue(res["gates"]["one_component"])

    def test_tiny_island_fails_area(self):
        res = self._res([(500, 800, 700, 1000)])  # 200×200 = 3.6%
        self.assertLess(res["uncolored_pct"], 15.0)
        self.assertFalse(res["gates"]["uncolored_15_30pct"])

    def test_saturated_scene_fails_saturation(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = bc.BOOKS[3]
            p = Path(tmp) / "s.png"
            Image.new("RGB", (1200, 1490), (200, 60, 40)).save(p)  # S 0.80
            _, vis, cov = ica.paste_art(p, book)
            res = ica.measure(vis, cov, book)
            self.assertGreater(res["saturation_mean"], 0.38)
            self.assertFalse(res["gates"]["saturation_0.23_0.38"])

    def test_forbidden_bottom_colour_counts(self):
        # Lv.2 금지색 195~225°(청회색)를 하단에 깔면 걸린다
        with tempfile.TemporaryDirectory() as tmp:
            book = bc.BOOKS[2]
            p = _art(Path(tmp) / "b.png", [(400, 600, 800, 1200)])
            im = Image.open(p)
            d = ImageDraw.Draw(im)
            d.rectangle((0, im.height - 140, im.width, im.height), fill=(70, 100, 140))  # hue ≈ 213°
            im.save(p)
            _, vis, cov = ica.paste_art(p, book)
            res = ica.measure(vis, cov, book)
            self.assertGreater(res["bottom_forbidden_pct"], 2.0)
            self.assertFalse(res["gates"]["bottom_forbidden_le_2pct"])

    def test_bottom_warm_brown_is_not_forbidden(self):
        """회귀 — H 대신 V를 색상으로 읽던 버그: 명도 138~159의 따뜻한 갈색이 '청회색'으로 걸렸다."""
        res = self._band(bc.BOOKS[2], (124, 104, 71))  # hue ≈ 37° · V 124
        self.assertEqual(res["bottom_forbidden_pct"], 0.0)
        self.assertTrue(res["gates"]["bottom_forbidden_le_2pct"])

    def test_level_1_terracotta_needs_saturation_over_045(self):
        """Lv.1은 '채도 0.45 초과 테라코타'만 금지한다 — 나무색(S 0.35)은 통과해야 한다."""
        wood = self._band(bc.BOOKS[1], (205, 160, 130))   # hue 24° · S 0.37 — 나무색
        self.assertTrue(wood["gates"]["bottom_forbidden_le_2pct"])
        terracotta = self._band(bc.BOOKS[1], (174, 81, 52))  # #AE5134 · S 0.70
        self.assertFalse(terracotta["gates"]["bottom_forbidden_le_2pct"])

    @staticmethod
    def _band(book, fill):
        """보이는 구간의 하단 0.9in에 색 띠를 깔고 잰다."""
        with tempfile.TemporaryDirectory() as tmp:
            p = _art(Path(tmp) / "band.png", [(300, 500, 900, 1100)])
            _, vis, cov = ica.paste_art(p, book)
            d = ImageDraw.Draw(vis)
            band_px = max(1, round(0.9 * vis.width / (bc.BLEED_IN + book.trim_w)))
            d.rectangle((0, vis.height - band_px, vis.width, vis.height), fill=fill)
            return ica.measure(vis, cov, book)


class Components(unittest.TestCase):
    def test_eight_connected_diagonal_counts_once(self):
        mask = [False] * 100
        mask[11] = True
        mask[22] = True          # 대각선으로 이웃 (1,1)-(2,2)
        comps = ica._components(mask, 10, 10, 1)
        self.assertEqual(len(comps), 1)
        self.assertEqual(comps[0]["px"], 2)

    def test_min_px_filters_specks(self):
        mask = [False] * 100
        mask[0] = True                                    # (0,0) 낱개 — min_px 에 걸러진다
        mask[77] = mask[78] = mask[79] = True             # (7,7)~(7,9) 이웃 3px — 남는다
        comps = ica._components(mask, 10, 10, 2)
        self.assertEqual(len(comps), 1)
        self.assertEqual(comps[0]["px"], 3)


class Cli(unittest.TestCase):
    def test_exit_codes_and_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = _art(Path(tmp) / "good.png", [(400, 600, 800, 1200)])
            bad = _art(Path(tmp) / "bad.png", [(150, 600, 500, 1000), (700, 600, 1050, 1000)])
            out = Path(tmp) / "res.json"
            with redirect_stdout(io.StringIO()):
                self.assertEqual(ica.main(["--level", "3", "--art", str(good), "--json", str(out)]), 0)
                self.assertEqual(ica.main(["--level", "3", "--art", str(bad), "--json", str(out)]), 1)
            rows = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(len(rows), 2)
            self.assertTrue(rows[0]["pass"])
            self.assertFalse(rows[1]["pass"])


if __name__ == "__main__":
    unittest.main()
