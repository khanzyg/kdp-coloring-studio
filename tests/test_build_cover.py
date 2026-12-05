#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""scripts/build_cover.py — 패밀리룩 v2 표지 빌더 단위 테스트.

검증하는 것 (KDP 불변 제약 + v2 확정 스펙)
  1. 책등 폭 = 쪽수 × 0.002252in (홀수는 다음 짝수), 표지 전체 크기 산식
  2. 300dpi 캔버스 픽셀 수
  3. 도련 0.125in — 간판·삽화·띠가 파일 모서리까지 닿는다
  4. 전폭 잉크 간판 + 아래 아치 꼬리 0.28in
  5. 하단 띠 0.42in + 레벨 채운 원 개수
  6. 뒷표지 바코드 자리 2.25 × 1.45in 가 비어 있다
  7. 제목 120px 가독성(≥12px)·삽화 면적·띠 비율
  8. Lv.3 제목/부제 분리 문자열(표지·판권면·KDP 등록값 3곳 일치)
  9. CLI(--json) 동작과 PDF 저장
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
import build_cover as bc  # noqa: E402  (scripts/ 를 경로에 넣은 뒤에만 import 된다)

FAST_DPI = 100


def solid_art(path: Path, color=(30, 90, 140), size=(600, 800)) -> Path:
    Image.new("RGB", size, color).save(path)
    return path


class SpineAndCanvasTest(unittest.TestCase):
    def test_spine_is_pages_times_0_002252(self):
        self.assertAlmostEqual(bc.spine_in(108), 0.243216, places=6)
        self.assertAlmostEqual(bc.spine_in(88), 0.198176, places=6)

    def test_odd_page_count_counts_as_next_even(self):
        self.assertEqual(bc.kdp_pages(107), 108)
        self.assertAlmostEqual(bc.spine_in(107), bc.spine_in(108), places=6)

    def test_cream_paper_is_thicker(self):
        self.assertAlmostEqual(bc.spine_in(108, "cream"), 0.27, places=6)

    def test_unknown_paper_raises(self):
        with self.assertRaises(ValueError):
            bc.spine_in(100, "papyrus")

    def test_cover_size_formula(self):
        w, h = bc.cover_size_in(8.5, 11.0, 108)
        self.assertAlmostEqual(w, 0.125 + 8.5 + 0.243216 + 8.5 + 0.125, places=6)
        self.assertAlmostEqual(h, 11.25, places=6)

    def test_cover_pixels_at_300dpi(self):
        cover = bc.FamilyLookCover(bc.BOOKS[3], dpi=300)
        m = cover.metrics()
        self.assertEqual(m.cover_px, (round(17.493216 * 300), round(11.25 * 300)))


class FrontPanelTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.art = solid_art(self.dir / "art.png")
        self.cover = bc.FamilyLookCover(bc.BOOKS[3], dpi=FAST_DPI, art=self.art, luxury=False)
        self.front = self.cover.render_front()
        self.px = self.cover.p

    def tearDown(self):
        self.tmp.cleanup()

    def at(self, x_in: float, y_in: float):
        """앞표지 그림의 (파일 기준 in) 픽셀. x=0은 접힘선, y=0은 위 도련 모서리."""
        return self.front.getpixel((min(self.front.width - 1, self.px(x_in)),
                                    min(self.front.height - 1, self.px(y_in))))

    def test_front_panel_size_includes_bleed(self):
        self.assertEqual(self.front.width, self.px(8.5 + bc.BLEED_IN))
        self.assertEqual(self.front.height, self.px(11.0 + 2 * bc.BLEED_IN))

    def test_plate_reaches_top_bleed_and_is_ink(self):
        self.assertEqual(self.at(0.01, 0.01), bc.INK)
        self.assertEqual(self.at(8.4, 0.10), bc.INK)

    def test_plate_bottom_is_2_70in_plus_bleed_at_center(self):
        # 중앙: 판 아래 모서리가 재단선 2.70in → 파일 y = 2.825in (§12에서 세 권 공통 2.70in)
        self.assertEqual(self.at(4.25, 0.125 + 2.70 - 0.02), bc.INK)
        # 그 아래는 삽화(단색)여야 한다
        self.assertEqual(self.at(4.25, 0.125 + 2.70 + 0.02), (30, 90, 140))

    def test_arch_tail_raises_the_corners_by_0_28in(self):
        # 가장자리는 아치 때문에 0.28in 올라가 있어 같은 높이에서 잉크가 아니고 삽화가 보인다
        self.assertEqual(self.at(0.005, 0.125 + 2.70 - 0.10), (30, 90, 140))
        self.assertEqual(self.at(4.25, 0.125 + 2.70 - 0.10), bc.INK)

    def test_art_reaches_side_and_top_bleed(self):
        self.assertEqual(self.at(8.49, 0.125 + 3.5), (30, 90, 140))
        self.assertEqual(self.at(0.01, 0.125 + 3.5), (30, 90, 140))

    def test_band_height_and_color(self):
        band_top = 0.125 + 11.0 - 0.42
        self.assertEqual(self.at(4.25, band_top + 0.05), bc.ACCENT[3])
        self.assertEqual(self.at(4.25, band_top - 0.05), (30, 90, 140))
        self.assertEqual(self.at(4.25, 0.125 + 11.0 + 0.10), bc.ACCENT[3])  # 아래 도련까지

    def test_band_label_and_dots_inside_safe_area(self):
        band_top = 0.125 + 11.0 - 0.42
        y = self.cover.band_mid_px() / FAST_DPI
        # 레벨 3 → 원 3개가 채워져 있다
        left, dia, gap, _ = self.cover.dot_geometry(self.front.width)
        for i in range(3):
            cx = (left + i * (dia + gap) + dia / 2) / FAST_DPI
            self.assertEqual(self.at(cx, y), bc.CREAM, f"dot {i}")

    def test_dots_stay_0_42in_inside_the_trim_edge(self):
        _, _, _, right_px = self.cover.dot_geometry(self.front.width)
        right_in = right_px / FAST_DPI   # 앞표지 x=0 이 접힘선(= 재단선 왼쪽 끝)
        self.assertAlmostEqual(8.5 - right_in, bc.DOT_RIGHT_IN, delta=0.03)

    def test_level_2_leaves_third_dot_hollow(self):
        cover = bc.FamilyLookCover(bc.BOOKS[2], dpi=FAST_DPI, art=self.art, luxury=False)
        front = cover.render_front()
        band_top = 0.125 + 11.0 - 0.42
        y = int(cover.band_mid_px())
        left, dia, gap, _ = cover.dot_geometry(front.width)
        third_center = int(left + 2 * (dia + gap) + dia / 2)
        self.assertEqual(front.getpixel((third_center, y)), bc.ACCENT[2])
        self.assertNotEqual(front.getpixel((third_center, y)), bc.CREAM)

    def test_title_is_painted_in_cream_on_the_plate(self):
        # 판 안 제목 영역에 크림 픽셀이 존재한다
        region = self.front.crop((self.px(1.0), self.px(0.6), self.px(7.5), self.px(2.2)))
        colors = region.getcolors(maxcolors=1 << 20) or []
        self.assertIn(bc.CREAM, [c for _, c in colors])


class ArtCropTest(unittest.TestCase):
    """생성 삽화의 빈 위 여백이 간판 뒤로 들어가야 한다(2026-12-05 Lv.2 크림 틈)."""

    def _art_with_cream_top(self, path: Path, cream_frac: float = 0.30) -> Path:
        w, h = 900, 1200
        img = Image.new("RGB", (w, h), bc.CREAM)
        ImageDraw.Draw(img).rectangle([0, int(h * cream_frac), w, h], fill=(30, 90, 140))
        img.save(path)
        return path

    def test_blank_edges_finds_the_cream_band(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = self._art_with_cream_top(Path(tmp) / "a.png")
            with Image.open(p) as img:
                top, bottom, left, right = bc._blank_edges(img.convert("RGB"))
            self.assertAlmostEqual(top / 1200, 0.30, delta=0.02)
            self.assertEqual((bottom, left, right), (0, 0, 0))

    def test_art_without_blank_margin_keeps_default_focus(self):
        self.assertAlmostEqual(bc._crop_focus(Image.new("RGB", (900, 1200), (30, 90, 140)),
                                              (860, 1070), 0.25), 0.35)

    def test_cream_band_is_hidden_behind_the_plate(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = self._art_with_cream_top(Path(tmp) / "a.png")
            cover = bc.FamilyLookCover(bc.BOOKS[2], dpi=FAST_DPI, art=p, luxury=False)
            front = cover.render_front()
            y = cover.p(cover.bleed + bc.PLATE_IN + 0.04)
            # 간판 바로 아래는 그림이어야 한다(크림 틈이 없어야 한다)
            self.assertEqual(front.getpixel((front.width // 2, y)), (30, 90, 140))


class TypographyTest(unittest.TestCase):
    def test_all_three_books_read_at_120px(self):
        # §12 — 120px에서 제목 16px 이상(이전 14.9px)
        for level in (1, 2, 3):
            m = bc.FamilyLookCover(bc.BOOKS[level]).metrics()
            self.assertGreaterEqual(m.title_px_at_120, 16.0, f"Lv.{level} {m.title_pt}pt")

    def test_titles_are_at_least_88pt_and_subtitles_15_to_17pt(self):
        # 회장 지시(2026-12-05): 지배어 88~104pt, 부제 15~17pt
        for level in (1, 2, 3):
            m = bc.FamilyLookCover(bc.BOOKS[level]).metrics()
            self.assertGreaterEqual(m.title_pt, 88.0, f"Lv.{level}")
            self.assertLessEqual(m.title_pt, bc.MAX_TITLE_PT + 1e-9)
            self.assertGreaterEqual(m.subtitle_pt, 14.0, f"Lv.{level}")
            self.assertLessEqual(m.subtitle_pt, 17.0, f"Lv.{level}")

    def test_plate_rows_line_up_across_the_three_books(self):
        # 3권이 같은 판 높이를 쓰므로 키커 윗선·부제 아랫선이 같은 높이에 선다
        lays = [bc.FamilyLookCover(bc.BOOKS[lv], dpi=FAST_DPI).layout() for lv in (1, 2, 3)]
        for other in lays[1:]:
            self.assertAlmostEqual(other.kicker_y, lays[0].kicker_y, delta=1.0)
            self.assertAlmostEqual(other.sub_bottom, lays[0].sub_bottom, delta=1.0)

    def test_subtitle_stays_clear_of_the_arch(self):
        # 부제 잉크 바닥이 자기 폭 끝 아래의 아치 곡선보다 0.15in 이상 위에 있어야 한다
        for level in (1, 2, 3):
            self.assertTrue(
                bc.FamilyLookCover(bc.BOOKS[level]).metrics().checks["subtitle_clear_of_arch"],
                f"Lv.{level} 부제가 아치 곡선에 붙었다")

    def test_arch_curve_geometry(self):
        c = bc.FamilyLookCover(bc.BOOKS[2])
        self.assertAlmostEqual(c.plate_bottom_in(0.0), c.plate, places=6)      # 가운데가 가장 낮다
        self.assertAlmostEqual(c.plate_bottom_in(91.0), c.plate - bc.ARCH_IN, places=6)  # 모서리
        self.assertAlmostEqual(c.plate_bottom_in(4.25), c.plate - bc.ARCH_IN, places=6)
        self.assertTrue(c.plate_half_width_in(c.plate - bc.ARCH_IN) == 4.25)

    def test_art_area_and_band_ratio(self):
        # 간판이 2.70in로 통일되면서 11in은 72.5→71.6%, 8.5²는 63.5→63.3% (하한 62%)
        m2 = bc.FamilyLookCover(bc.BOOKS[2]).metrics()
        self.assertAlmostEqual(m2.art_area_pct, 71.6, places=1)
        self.assertAlmostEqual(m2.band_pct, 3.8, places=1)
        m1 = bc.FamilyLookCover(bc.BOOKS[1]).metrics()
        self.assertAlmostEqual(m1.art_area_pct, 63.3, places=1)
        self.assertAlmostEqual(m1.band_pct, 4.9, places=1)

    def test_all_checks_pass(self):
        for level in (1, 2, 3):
            self.assertTrue(all(bc.FamilyLookCover(bc.BOOKS[level]).metrics().checks.values()))

    def test_title_fits_the_print_area(self):
        cover = bc.FamilyLookCover(bc.BOOKS[3], dpi=FAST_DPI)
        _, title_pt, _ = cover.solve_type()
        from PIL import ImageDraw
        draw = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        width = draw.textlength(bc.BOOKS[3].title, font=cover.fonts.px(bc.SERIF, title_pt, FAST_DPI))
        self.assertLessEqual(width, (8.5 - 2 * bc.TITLE_PAD_X_IN) * FAST_DPI)

    def test_plate_height_is_one_number_for_all_trims(self):
        # §12 — 간판은 판형과 무관하게 2.70in 하나(예전 2.68/2.60 이원화 폐기)
        self.assertAlmostEqual(bc.plate_in(8.5, 8.5), 2.70)
        self.assertAlmostEqual(bc.plate_in(8.5, 11.0), 2.70)
        self.assertAlmostEqual(bc.plate_in(8.0, 10.0), 2.70)


class BookStringsTest(unittest.TestCase):
    def test_level_3_split_is_locked(self):
        b = bc.BOOKS[3]
        self.assertEqual(b.full_title, "Fine Line Sanctuary")
        self.assertEqual(b.subtitle, "Sunlit Greenhouse Coloring Book")
        self.assertEqual(b.kicker, "FINE LINE")
        self.assertEqual(b.title, "Sanctuary")

    def test_level_1_and_2_strings(self):
        self.assertEqual(bc.BOOKS[1].full_title, "Rooms In Little Things")
        self.assertEqual(bc.BOOKS[2].full_title, "The Weekend Workshop")
        self.assertEqual(bc.BOOKS[1].subtitle, "Bold & Easy Miniature Rooms Coloring Book")
        self.assertEqual(bc.BOOKS[2].subtitle, "Classic Cars, Tool Sheds & Cabin Coloring Book for Men")

    def test_every_subtitle_contains_coloring_book(self):
        """아마존 검색·장르 인지용 — 3권 부제 모두에 `Coloring Book`이 들어간다(2026-12-05 회장 지시)."""
        for level in (1, 2, 3):
            self.assertIn("Coloring Book", bc.BOOKS[level].subtitle)

    def test_band_labels(self):
        self.assertEqual(bc.BOOKS[3].band, "LEVEL 3 · 100–180 MIN")
        self.assertNotIn("LEVEL", bc.BOOKS[3].title)


class WrapTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.art = solid_art(self.dir / "art.png")
        self.cover = bc.FamilyLookCover(bc.BOOKS[3], dpi=FAST_DPI, art=self.art, luxury=False)
        self.wrap = self.cover.render_wrap()

    def tearDown(self):
        self.tmp.cleanup()

    def test_wrap_size(self):
        self.assertEqual(self.wrap.width, self.cover.p(self.cover.cover_w))
        self.assertEqual(self.wrap.height, self.cover.p(self.cover.cover_h))

    def test_barcode_area_is_clear(self):
        c = self.cover
        bx1 = c.p(c.bleed + c.trim_w - bc.BARCODE_MARGIN_IN)
        by1 = c.p(c.bleed + c.trim_h - bc.BARCODE_MARGIN_IN)
        bx0 = bx1 - c.p(bc.BARCODE_W_IN)
        by0 = by1 - c.p(bc.BARCODE_H_IN)
        corner = [
            (bx0 + 2, by0 + 2), (bx1 - 3, by0 + 2),
            (bx0 + 2, by1 - 3), (bx1 - 3, by1 - 3), ((bx0 + bx1) // 2, (by0 + by1) // 2),
        ]
        for point in corner:
            self.assertEqual(self.wrap.getpixel(point), (255, 255, 255), point)
        # 바로 바깥(띠)은 액센트 색이어야 한다 — 상자 크기가 정확하다는 뜻
        self.assertEqual(self.wrap.getpixel((bx0 - 3, by1 - 3)), bc.ACCENT[3])

    def test_barcode_stays_inside_back_panel(self):
        c = self.cover
        self.assertLess(c.bleed + c.trim_w - bc.BARCODE_MARGIN_IN - bc.BARCODE_W_IN, c.bleed + c.trim_w)
        self.assertGreater(c.bleed + c.trim_h - bc.BARCODE_MARGIN_IN - bc.BARCODE_H_IN, c.bleed)

    def test_spine_band_matches_front_band(self):
        c = self.cover
        spine_x = c.p(c.bleed + c.trim_w) + max(1, c.p(c.spine)) // 2
        y = c.p(c.bleed + c.trim_h - 0.10)
        self.assertEqual(self.wrap.getpixel((spine_x, y)), bc.ACCENT[3])
        self.assertEqual(self.wrap.getpixel((spine_x, c.p(1.2))), bc.CREAM)

    def test_back_cover_shares_plate_and_band(self):
        c = self.cover
        self.assertEqual(self.wrap.getpixel((c.p(0.4), 2)), bc.INK)
        self.assertEqual(self.wrap.getpixel((c.p(0.4), c.p(c.bleed + c.trim_h - 0.10))), bc.ACCENT[3])


class CliTest(unittest.TestCase):
    def test_json_only(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = bc.main(["--level", "3", "--json"])
        self.assertEqual(code, 0)
        data = json.loads(buf.getvalue())
        self.assertEqual(data["full_title"], "Fine Line Sanctuary")
        self.assertAlmostEqual(data["title_px_at_120"], 20.4, places=1)  # 104pt = 120px에서 20.4px

    def test_writes_png_and_pdf(self):
        with tempfile.TemporaryDirectory() as tmp:
            png = Path(tmp) / "cover.png"
            pdf = Path(tmp) / "cover.pdf"
            with redirect_stdout(io.StringIO()):
                code = bc.main(["--level", "1", "--dpi", "72", "--png", str(png), "--out", str(pdf)])
            self.assertEqual(code, 0)
            self.assertTrue(png.is_file())
            self.assertTrue(pdf.is_file())
            with Image.open(png) as img:
                self.assertEqual(img.size[0], round(17.448176 * 72))
            self.assertEqual(pdf.read_bytes()[:5], b"%PDF-")


class LuxurySurfaceTest(unittest.TestCase):
    """v3 표면 고급화 — 2026-12-05 4대장 회의 job_4ad13fdb1add (4/4) 판정.

    회의 실측: v2 간판은 고유색 1색·휘도 표준편차 0.000·고주파 0.000 인 완전 평면이고
    아치 경계는 1픽셀 하드 스텝, 그림자·테두리는 0이었다. 아래 테스트는 그 세 가지가
    실제로 바뀌었는지, 그리고 바꿔도 게이트(채도·미채색·규격)가 안 깨지는지를 본다.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.light_art = self.dir / "light.png"
        Image.new("RGB", (600, 800), (250, 248, 242)).save(self.light_art)
        self.cover = bc.FamilyLookCover(bc.BOOKS[2], dpi=FAST_DPI, art=self.light_art)
        self.front = self.cover.render_front()

    def tearDown(self):
        self.tmp.cleanup()

    def patch(self, img: Image.Image, x0: float, x1: float, y0: float, y1: float) -> list[int]:
        p = self.cover.p
        region = img.crop((p(x0), p(y0), p(x1), p(y1))).convert("L")
        return list(region.tobytes())

    def test_luxury_on_by_default_and_in_metrics(self):
        self.assertTrue(self.cover.luxury)
        self.assertTrue(self.cover.metrics().luxury)
        self.assertFalse(bc.FamilyLookCover(bc.BOOKS[2], dpi=FAST_DPI, luxury=False).metrics().luxury)

    def test_plate_is_no_longer_one_flat_colour(self):
        # 글자가 없는 왼쪽 여백 기둥 — v2는 고유색 1개였다
        vals = self.patch(self.front, 0.30, 0.44, 0.25, 0.125 + bc.PLATE_IN - bc.ARCH_IN - 0.10)
        self.assertGreater(len(set(vals)), 12)
        mean = sum(vals) / len(vals)
        var = sum((v - mean) ** 2 for v in vals) / len(vals)
        self.assertGreater(var ** 0.5, 0.8, "간판 결이 너무 약하다")

    def test_band_is_no_longer_one_flat_colour(self):
        band_top = 0.125 + 11.0 - bc.BAND_IN
        vals = self.patch(self.front, 0.30, 0.44, band_top + 0.06, band_top + 0.36)
        self.assertGreater(len(set(vals)), 3)
        mean = sum(vals) / len(vals)
        self.assertGreater((sum((v - mean) ** 2 for v in vals) / len(vals)) ** 0.5, 0.3)

    def test_hairline_frame_sits_inside_the_trim_edge(self):
        # 재단선 안쪽 0.16in — 판 안에서 주변보다 밝은 한 줄이 있어야 한다
        x = bc.BLEED_IN + bc.FRAME_INSET_IN
        line = self.patch(self.front, x - 0.012, x + 0.012, 0.6, 1.6)
        around = self.patch(self.front, x + 0.05, x + 0.14, 0.6, 1.6)
        self.assertGreater(sum(line) / len(line), sum(around) / len(around) + 20)

    def test_arch_shadow_darkens_the_art_right_below_the_plate(self):
        # 미채색이 아닌 밝은 삽화를 깔았으니, 판 바로 아래(그림자)가 더 멀리보다 어두워야 한다
        cx = 8.75 / 2
        plate_y = bc.BLEED_IN + bc.PLATE_IN
        near = self.patch(self.front, cx - 0.6, cx + 0.6, plate_y + 0.01, plate_y + 0.05)
        far = self.patch(self.front, cx - 0.6, cx + 0.6, plate_y + 0.20, plate_y + 0.35)
        self.assertLess(sum(near) / len(near), sum(far) / len(far) - 2)

    def test_v2_surface_is_still_available(self):
        flat = bc.FamilyLookCover(bc.BOOKS[2], dpi=FAST_DPI, art=self.light_art, luxury=False)
        img = flat.render_front()
        vals = self.patch(img, 0.30, 0.44, 0.25, 0.125 + bc.PLATE_IN - bc.ARCH_IN - 0.10)
        self.assertEqual(len(set(vals)), 1)      # v2는 고유색 1개짜리 완전 평면

    def test_grain_is_seeded_and_repeatable(self):
        a = bc.grain_tile(1.7, tile=128, blur=1.0)
        b = bc.grain_tile(1.7, tile=128, blur=1.0)
        c = bc.grain_tile(1.7, tile=128, blur=1.0, seed=bc.GRAIN_SEED + 1)
        self.assertEqual(a.tobytes(), b.tobytes())
        self.assertNotEqual(a.tobytes(), c.tobytes())

    def test_two_renders_are_identical(self):
        other = bc.FamilyLookCover(bc.BOOKS[2], dpi=FAST_DPI, art=self.light_art).render_front()
        self.assertEqual(self.front.tobytes(), other.tobytes())

    def test_grading_leaves_uncoloured_paper_untouched(self):
        art = Image.new("RGB", (400, 500), (248, 245, 238))
        ImageDraw.Draw(art).rectangle([100, 200, 300, 400], fill=(120, 90, 60))
        graded = self.cover.grade_art(art)
        self.assertEqual(graded.getpixel((5, 5)), (248, 245, 238))
        self.assertEqual(graded.getpixel((390, 60)), (248, 245, 238))

    def test_grading_deepens_coloured_shadows(self):
        art = Image.new("RGB", (400, 500), (248, 245, 238))
        ImageDraw.Draw(art).rectangle([80, 120, 320, 420], fill=(128, 96, 64))
        before = art.getpixel((200, 270))
        after = self.cover.grade_art(art).getpixel((200, 270))
        self.assertLess(sum(after), sum(before) - 18)

    def test_grading_keeps_mean_saturation_inside_the_gate(self):
        art = Image.open(self.dir / "colourful.png") if (self.dir / "colourful.png").is_file() else None
        if art is None:
            art = Image.new("RGB", (400, 500), (248, 245, 238))
            d = ImageDraw.Draw(art)
            for i, col in enumerate([(196, 120, 84), (110, 138, 96), (92, 118, 148), (170, 140, 88)]):
                d.rectangle([40, 60 + i * 90, 360, 140 + i * 90], fill=col)
        graded = self.cover.grade_art(art.convert("RGB"))
        sat = graded.crop((0, self.cover.p(bc.BLEED_IN + bc.PLATE_IN), graded.width, graded.height))
        s = sat.convert("HSV").split()[1]
        mean = sum(s.tobytes()) / max(1, sat.width * sat.height) / 255.0
        self.assertGreaterEqual(mean, 0.23 - 0.02)
        self.assertLessEqual(mean, 0.38 + 0.01)

    def test_cli_no_luxury_flag(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(bc.main(["--level", "1", "--json", "--no-luxury"]), 0)
        self.assertFalse(json.loads(buf.getvalue())["luxury"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
