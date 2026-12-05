#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""scripts/build_cover.py — D안(쿼터바운드) 표지 빌더 단위 테스트.

검증하는 것 (2026-12-05 확정 사양)
  1. 좌측 포목 띠 0.85in · 레벨색 · 삽화는 띠 오른쪽부터 도련까지
  2. 앞표지 = 재단 + 도련, 4면 랩 폭 = 뒷표지 + 책등 + 앞표지
  3. 책등 = 쪽수 × 0.002252in, 위 LV 0n · 가운데 제목 · 아래 WPP
     (88쪽 0.198in 는 KDP 안전 여백 안에 읽히는 크기가 없어 글자를 넣지 않는다)
  4. 뒷표지 = 크림 + 책등 쪽 0.15in 힌지 + 좌하 심볼/WPP + 우하 바코드 자리
  5. 속표지는 재단 크기(도련 없음), 크림 종이 + 다크 잉크
  6. 삽화 위 여백(제목 자리)을 파일에서 재고, 제목 블록이 그 위에 앉는다
  7. 계측 게이트 · 같은 입력 → 같은 출력 · CLI 저장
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

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_cover as bc  # noqa: E402

FAST = 100


def flat_art(path: Path, color=(30, 90, 140), size=(600, 800),
             cream_top: float = 0.0) -> Path:
    img = Image.new("RGB", size, color)
    if cream_top > 0:
        ImageDraw.Draw(img).rectangle([0, 0, size[0], int(size[1] * cream_top)],
                                      fill=(248, 245, 238))
    img.save(path)
    return path


class BandAndFrontTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.art = flat_art(self.dir / "art.png", cream_top=0.28)
        self.cover = bc.QuarterBoundCover(bc.BOOKS[2], dpi=FAST, art=self.art)
        self.front = self.cover.render_front()
        self.p = self.cover.p

    def tearDown(self):
        self.tmp.cleanup()

    def at(self, x_in: float, y_in: float):
        return self.front.getpixel((min(self.front.width - 1, self.p(x_in)),
                                    min(self.front.height - 1, self.p(y_in))))

    def test_front_size_includes_bleed(self):
        self.assertEqual(self.front.width, self.p(8.5 + bc.BLEED_IN))
        self.assertEqual(self.front.height, self.p(11.0 + 2 * bc.BLEED_IN))

    def test_band_is_0_85in_of_level_colour(self):
        self.assertAlmostEqual(bc.QUARTER_BAND_IN, 0.85)
        # 띠 안쪽(0.80in)은 레벨색 계열, 삽화는 0.90in 부터
        band = self.at(0.40, 6.0)
        self.assertLess(abs(band[2] - bc.ACCENT[2][2]), 60)
        self.assertEqual(self.at(0.95, 6.0), (30, 90, 140))
        self.assertEqual(self.at(8.60, 6.0), (30, 90, 140))

    def test_art_reaches_all_bleed_edges_except_the_band(self):
        # 위 28%는 삽화의 크림 제목 자리, 그 아래부터 도련까지 그림
        self.assertEqual(self.at(8.60, 0.02), (248, 245, 238))
        self.assertEqual(self.at(8.60, 4.5), (30, 90, 140))
        self.assertEqual(self.at(8.60, 11.23), (30, 90, 140))

    def test_band_separator_is_ink_then_cream(self):
        x_ink = bc.QUARTER_BAND_IN - (1.1 / 72)
        self.assertEqual(self.at(x_ink - 0.004, 6.0), bc.INK)

    def test_title_block_sits_above_the_art(self):
        lay = self.cover.solve_title()
        art_top_px = (bc.BLEED_IN + self.cover.art_top_in() * 11.0) * FAST
        self.assertLess(lay["minutes_top"] + 0.06 * FAST, art_top_px)

    def test_big_title_reads_at_120px(self):
        for lv in (2, 3):
            m = bc.QuarterBoundCover(bc.BOOKS[lv]).metrics()
            self.assertGreaterEqual(m.big_px_at_120, 16.0, f"Lv.{lv}")

    def test_no_plate_or_bottom_band(self):
        # D안에는 상단 잉크 간판과 하단 띠가 없다 — 아래 끝까지 삽화
        self.assertEqual(self.at(4.25, 4.5), (30, 90, 140))
        self.assertEqual(self.at(4.25, 11.23), (30, 90, 140))


class ArtTopTest(unittest.TestCase):
    def test_detects_cream_top_band(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = flat_art(Path(tmp) / "a.png", cream_top=0.30)
            cover = bc.QuarterBoundCover(bc.BOOKS[2], dpi=FAST, art=p)
            self.assertAlmostEqual(cover.art_top_in(), 0.30, delta=0.02)

    def test_defaults_when_art_is_full_bleed_picture(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = flat_art(Path(tmp) / "a.png", color=(248, 245, 238))  # 위가 전부 종이색
            cover = bc.QuarterBoundCover(bc.BOOKS[2], dpi=FAST, art=p)
            self.assertAlmostEqual(cover.art_top_in(), bc.QUARTER_ART_TOP_DEFAULT)

    def test_square_book_uses_its_own_default(self):
        cover = bc.QuarterBoundCover(bc.BOOKS[1], dpi=FAST)
        self.assertAlmostEqual(cover.art_top_in(), bc.QUARTER_ART_TOP_SQUARE)


class SpineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.art = flat_art(self.dir / "art.png", cream_top=0.28)

    def tearDown(self):
        self.tmp.cleanup()

    def test_spine_width_from_pages(self):
        for lv in (1, 2, 3):
            c = bc.QuarterBoundCover(bc.BOOKS[lv], dpi=FAST, art=self.art)
            spine = c.render_spine()
            self.assertAlmostEqual(spine.width / FAST, c.spine, delta=1.5 / FAST)

    def test_spine_is_level_colour_edge_to_edge(self):
        c = bc.QuarterBoundCover(bc.BOOKS[2], dpi=FAST, art=self.art)
        spine = c.render_spine()
        self.assertLess(abs(spine.getpixel((spine.width // 2, 10))[2] - bc.ACCENT[2][2]), 60)
        self.assertLess(abs(spine.getpixel((spine.width // 2, spine.height - 10))[2]
                            - bc.ACCENT[2][2]), 60)

    def test_thick_spine_has_cream_lettering(self):
        c = bc.QuarterBoundCover(bc.BOOKS[2], dpi=FAST, art=self.art)
        spine = c.render_spine()
        cream = sum(1 for px in spine.convert("RGB").getdata()
                    if px[0] > 225 and px[1] > 220 and px[2] > 210)
        self.assertGreater(cream, 80)
        self.assertTrue(c.spine_has_text())

    def test_thin_88_page_spine_skips_lettering(self):
        c = bc.QuarterBoundCover(bc.BOOKS[1], dpi=FAST, art=self.art)
        self.assertFalse(c.spine_has_text())
        self.assertLess(c.spine_text_pt(), bc.QUARTER_MIN_READABLE_PT)
        spine = c.render_spine()
        cream = sum(1 for px in spine.convert("RGB").getdata()
                    if px[0] > 225 and px[1] > 220 and px[2] > 210)
        self.assertEqual(cream, 0)

    def test_spine_ink_stays_inside_kdp_safe_margin(self):
        for lv in (2, 3):
            c = bc.QuarterBoundCover(bc.BOOKS[lv], dpi=300)
            m = c.metrics()
            self.assertTrue(m.spine_text)
            self.assertLessEqual(m.spine_ink_px, m.spine_usable_px)
            self.assertAlmostEqual(m.spine_title_pt, 8.5, delta=0.5)

    def test_spine_level_and_wpp_are_gone_for_thin_spine_only(self):
        c2 = bc.QuarterBoundCover(bc.BOOKS[2], dpi=FAST, art=self.art)
        self.assertTrue(c2.spine_has_text())


class BackAndWrapTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.art = flat_art(self.dir / "art.png", cream_top=0.28)
        self.cover = bc.QuarterBoundCover(bc.BOOKS[2], dpi=FAST, art=self.art)
        self.wrap = self.cover.render_wrap()

    def tearDown(self):
        self.tmp.cleanup()

    def test_wrap_width_is_back_spine_front(self):
        self.assertEqual(self.wrap.width, self.cover.p(self.cover.cover_w))
        self.assertEqual(self.wrap.height, self.cover.p(self.cover.cover_h))
        back, spine, front = (self.cover.render_back(), self.cover.render_spine(),
                              self.cover.render_front())
        self.assertEqual(self.wrap.width, back.width + spine.width + front.width)

    def test_back_cream_and_hinge_at_spine_side(self):
        back = self.cover.render_back()
        self.assertEqual(back.getpixel((20, 20)), bc.CREAM)
        hinge_x = back.width - self.cover.p(bc.QUARTER_HINGE_IN) + 2
        self.assertLess(abs(back.getpixel((hinge_x, 10))[2] - bc.ACCENT[2][2]), 60)

    def test_barcode_area_is_white_and_inside_trim(self):
        back = self.cover.render_back()
        x0, y0, x1, y1 = self.cover.barcode_box(back.width)
        for pt in ((x0 + 3, y0 + 3), (x1 - 3, y0 + 3), (x0 + 3, y1 - 3), (x1 - 3, y1 - 3)):
            self.assertEqual(back.getpixel(pt), (255, 255, 255), pt)
        c = self.cover
        self.assertGreaterEqual(x0, c.p(c.bleed))
        self.assertLessEqual(x1, c.p(c.bleed + c.trim_w))
        self.assertLessEqual(y1, c.p(c.bleed + c.trim_h))

    def test_back_has_dark_symbol_lockup_at_bottom_left(self):
        back = self.cover.render_back()
        x = self.cover.p(self.cover.bleed + 0.55)
        y = self.cover.p(self.cover.bleed + self.cover.trim_h - 0.75)
        region = back.crop((x, y, x + self.cover.p(0.4), y + self.cover.p(0.4)))
        dark = sum(1 for px in region.getdata() if max(px) < 90)
        self.assertGreater(dark, 20)


class TitlePageTest(unittest.TestCase):
    def test_title_page_is_trim_size_and_cream(self):
        for lv in (1, 2, 3):
            c = bc.QuarterBoundCover(bc.BOOKS[lv], dpi=FAST)
            tp = c.render_titlepage()
            self.assertEqual(tp.size, (c.p(c.trim_w), c.p(c.trim_h)))
            dark = sum(1 for px in tp.getdata() if max(px) < 120)
            self.assertGreater(dark, 100, f"Lv.{lv} 제목/락업 잉크가 없다")


class MetricsAndReproTest(unittest.TestCase):
    def test_all_gates_pass(self):
        for lv in (1, 2, 3):
            m = bc.QuarterBoundCover(bc.BOOKS[lv]).metrics()
            self.assertTrue(all(m.checks.values()), f"Lv.{lv}: {m.checks}")

    def test_two_renders_are_identical(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = flat_art(Path(tmp) / "a.png", cream_top=0.28)
            a = bc.QuarterBoundCover(bc.BOOKS[2], dpi=FAST, art=p).render_front()
            b = bc.QuarterBoundCover(bc.BOOKS[2], dpi=FAST, art=p).render_front()
            self.assertEqual(a.tobytes(), b.tobytes())

    def test_cover_size_math(self):
        m = bc.QuarterBoundCover(bc.BOOKS[2]).metrics()
        self.assertAlmostEqual(m.cover_w_in, 0.125 + 8.5 + bc.spine_in(108) + 8.5 + 0.125,
                               places=6)
        self.assertAlmostEqual(m.cover_h_in, 11.25, places=6)


class CliTest(unittest.TestCase):
    def test_json_only(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = bc.main(["--arch", "quarter-bound", "--level", "2", "--json"])
        self.assertEqual(code, 0)
        data = json.loads(buf.getvalue())
        self.assertEqual(data["title"], "The Weekend Workshop")
        self.assertAlmostEqual(data["band_in"], 0.85)
        self.assertTrue(data["spine_text"])

    def test_writes_wrap_pdf_and_panels(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            pdf = d / "wrap.pdf"
            png = d / "wrap.png"
            front = d / "front.png"
            spine = d / "spine.png"
            back = d / "back.png"
            tp = d / "title.png"
            with redirect_stdout(io.StringIO()):
                code = bc.main(["--arch", "quarter-bound", "--level", "3", "--dpi", "72",
                                "--out", str(pdf), "--png", str(png),
                                "--front-out", str(front), "--spine-out", str(spine),
                                "--back-out", str(back), "--titlepage-out", str(tp)])
            self.assertEqual(code, 0)
            self.assertEqual(pdf.read_bytes()[:5], b"%PDF-")
            for path in (png, front, spine, back, tp):
                self.assertTrue(path.is_file(), path)
            with Image.open(png) as img:
                self.assertEqual(img.size[0], round(17.493216 * 72))


if __name__ == "__main__":
    unittest.main(verbosity=2)
