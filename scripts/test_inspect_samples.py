#!/usr/bin/env python3
"""test_inspect_samples.py — 검수기 임계값·판정 회귀 테스트.

왜 있나
  1) P09 회색 경계값 — 리뷰 #discussion_r4794717302(205~244 옅은 회색 사각지대) 수정 뒤에도
     `mid = gray < 205`, `light = gray > 205` 두 조건 사이에 **205 가 비어 있었다**.
     같은 크기 회색 사각형에서 204·206·220·244 는 P09 경고가 났는데 205 만
     '회색 면적 0%' 로 빠졌다는 확인 요청(리뷰 #issuecomment-7402003469, 덱스)을
     테스트로 고정한다.
  2) 시범 9장 생성 전 사전 점검(4대장, 2026-12-04)에서 나온 판정 결함 3건:
     Lv.1 구역 범위 41–49 → 40–50, P12 의 `white_p5_mm == 0` PASS 우회, P07 선 굵기 판정 누락.

실행
  python scripts/test_inspect_samples.py -v

의존성: Pillow + numpy (검사기 본체와 같다)
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import inspect_samples  # noqa: E402  (Pillow/numpy 없으면 여기서 종료)

from PIL import Image, ImageDraw  # noqa: E402


def make_image(value: int, kind: str = "square", size: int = 600,
               square: int = 200, line: int = 2) -> Path:
    """흰 바탕에 회색 면(kind=square) 또는 회색 테두리(kind=outline)를 그린 PNG."""
    im = Image.new("L", (size, size), 255)
    draw = ImageDraw.Draw(im)
    if kind == "square":
        o = (size - square) // 2
        draw.rectangle([o, o, o + square - 1, o + square - 1], fill=value)
    elif kind == "outline":
        draw.rectangle([40, 40, size - 41, size - 41], outline=value, width=line)
    elif kind != "white":
        raise ValueError(kind)
    path = Path(tempfile.mkdtemp(prefix="inspect-p09-")) / f"gray-{value}-{kind}.png"
    im.save(path)
    return path


class P09GrayBoundaryTest(unittest.TestCase):
    """밝은 회색(205~244) 면 검출과 안티에일리어싱 제외."""

    def inspect_value(self, value: int, **kw) -> dict:
        return inspect_samples.inspect(make_image(value, **kw), "Lv.3")

    def test_gray_205_broad_face_is_flagged(self):
        """경계값 205 도 회색 면으로 잡혀 P09:gray 가 나야 한다(핵심 회귀)."""
        row = self.inspect_value(205)
        self.assertGreater(row["light_gray_ratio"], 0.01,
                           "205 회색 면이 light_gray_ratio 에 안 잡혔습니다")
        self.assertIn("P09:gray", row["fails"])

    def test_neighbour_values_are_flagged_too(self):
        """204·206·220·244 는 수정 전에도 잡혔고, 수정 뒤에도 그대로 잡혀야 한다."""
        for value in (204, 206, 220, 244):
            with self.subTest(value=value):
                row = self.inspect_value(value)
                self.assertIn("P09:gray", row["fails"], f"{value} 회색 면이 누락됐습니다")

    def test_white_and_near_white_are_not_flagged(self):
        """순백과 245 이상(거의 흰색)은 회색 면이 아니다."""
        self.assertEqual(self.inspect_value(255, kind="white")["light_gray_ratio"], 0.0)
        for value in (245, 250):
            with self.subTest(value=value):
                row = self.inspect_value(value)
                self.assertNotIn("P09:gray", row["fails"])

    def test_thin_gray_outline_is_not_flagged(self):
        """1~3px 회색 테두리는 선 가장자리 안티에일리어싱이라 P09 대상이 아니다."""
        for width in (1, 2, 3):
            with self.subTest(width=width):
                row = self.inspect_value(205, kind="outline", line=width)
                self.assertNotIn("P09:gray", row["fails"])


def base_row(level: str = "Lv.1", **kw) -> dict:
    """judge() 에 넣을 '기준을 모두 통과하는' 행 하나 — 테스트가 필요한 값만 덮어쓴다."""
    spec = inspect_samples.LEVELS[level]
    row = dict(
        file="synthetic.png", level=level,
        eff_ppi=spec["ppi"], ppi_required=spec["ppi"],
        color_ratio=0.0, midtone_ratio=0.0,
        min_region_mm2=spec["region_min"], region_min_required=spec["region_min"],
        white_p5_mm=spec["white_min"], white_min_required=spec["white_min"],
        regions=45, regions_target=list(spec["region_count"]),
        density_mm_cm2=0.0, density_max=spec["density_max"], stability_pct=0.0,
        border_ink=0.0,
        aspect=spec["art_w"] / spec["art_h"], aspect_target=spec["art_w"] / spec["art_h"],
        stroke_pt=spec["stroke"][0], stroke_target_pt=list(spec["stroke"]),
    )
    row.update(kw)
    return row


def run_judge(level: str = "Lv.1", **kw) -> tuple[str, list[str], list[str]]:
    return inspect_samples.judge(base_row(level, **kw))


class LevelThresholdTest(unittest.TestCase):
    """레벨별 목표 구역 범위 — Lv.1 만 40–50 으로 넓혔고 Lv.2·Lv.3 은 그대로다."""

    def test_lv1_region_target_is_40_to_50(self):
        """장면표 Lv.1(001·003 = 40, 최대 50)이 P13 에서 FAIL 되지 않아야 한다."""
        self.assertEqual(inspect_samples.LEVELS["Lv.1"]["region_count"], (40, 50))
        for regions in (40, 41, 45, 49, 50):
            with self.subTest(regions=regions):
                verdict, fails, _ = run_judge("Lv.1", regions=regions)
                self.assertNotIn("P13:regions", fails, f"{regions}구역이 Lv.1 범위 밖으로 판정됐습니다")
                self.assertEqual(verdict, "PASS")

    def test_lv1_out_of_range_still_fails(self):
        """39·51구역은 여전히 P13 FAIL 이다(범위를 무한정 넓힌 게 아니다)."""
        for regions in (39, 51):
            with self.subTest(regions=regions):
                _, fails, _ = run_judge("Lv.1", regions=regions)
                self.assertIn("P13:regions", fails)

    def test_lv2_lv3_region_targets_unchanged(self):
        self.assertEqual(inspect_samples.LEVELS["Lv.2"]["region_count"], (99, 121))
        self.assertEqual(inspect_samples.LEVELS["Lv.3"]["region_count"], (198, 242))
        _, fails, _ = run_judge("Lv.2", regions=102)
        self.assertNotIn("P13:regions", fails)
        _, fails, _ = run_judge("Lv.3", regions=205)
        self.assertNotIn("P13:regions", fails)


class WhiteGapTest(unittest.TestCase):
    """P12 — 흰 폭 0mm(막힘·측정 실패)가 PASS 로 통과하던 우회를 막는다."""

    def test_zero_white_gap_fails(self):
        for level, need in (("Lv.1", 5.0), ("Lv.2", 4.0), ("Lv.3", 2.3)):
            with self.subTest(level=level):
                verdict, fails, _ = run_judge(level, white_p5_mm=0.0,
                                              regions=inspect_samples.LEVELS[level]["region_count"][0])
                self.assertIn("P12:white_gap", fails, f"{level} 흰 폭 0mm 가 통과했습니다")
                self.assertEqual(verdict, "FAIL")
                # 기준값 바로 아래도 FAIL, 기준값은 PASS
                _, below, _ = run_judge(level, white_p5_mm=need - 0.05,
                                        regions=inspect_samples.LEVELS[level]["region_count"][0])
                self.assertIn("P12:white_gap", below)
                _, ok, _ = run_judge(level, white_p5_mm=need,
                                     regions=inspect_samples.LEVELS[level]["region_count"][0])
                self.assertNotIn("P12:white_gap", ok)


class StrokeWidthTest(unittest.TestCase):
    """P07 — 0.8pt 하한만 FAIL, 목표 범위 이탈은 WARN(육안 판정)."""

    def test_stroke_below_floor_fails(self):
        for level in ("Lv.1", "Lv.2", "Lv.3"):
            with self.subTest(level=level):
                verdict, fails, warns = run_judge(
                    level, stroke_pt=0.7,
                    regions=inspect_samples.LEVELS[level]["region_count"][0])
                self.assertIn("P07:stroke", fails)
                self.assertNotIn("P07:stroke", warns)
                self.assertEqual(verdict, "FAIL")

    def test_stroke_near_target_passes_without_warning(self):
        for level, pt in (("Lv.1", 3.0), ("Lv.2", 1.7), ("Lv.3", 1.0)):
            with self.subTest(level=level):
                verdict, fails, warns = run_judge(
                    level, stroke_pt=pt,
                    regions=inspect_samples.LEVELS[level]["region_count"][0])
                self.assertNotIn("P07:stroke", fails)
                self.assertEqual(warns, [])
                self.assertEqual(verdict, "PASS")

    def test_stroke_far_from_target_warns_but_passes(self):
        """근사 측정이므로 목표에서 크게 벗어나면 FAIL 이 아니라 WARN 이다."""
        verdict, fails, warns = run_judge("Lv.1", stroke_pt=6.0, regions=40)
        self.assertNotIn("P07:stroke", fails)
        self.assertIn("P07:stroke", warns)
        self.assertEqual(verdict, "PASS")


class AspectTest(unittest.TestCase):
    """aspect 허용 2% 는 완화하지 않는다(1:1·3:4 출력은 여백을 덧대 맞춘 뒤 다시 잰다)."""

    def test_standard_ratios_still_fail(self):
        # 30:31 = 0.9677 — 1:1 은 3.3% 차이, 3:4 는 2.5% 차이로 둘 다 FAIL
        for level, aspect in (("Lv.1", 1.0), ("Lv.3", 3 / 4)):
            with self.subTest(level=level, aspect=aspect):
                _, fails, _ = run_judge(
                    level, aspect=aspect,
                    regions=inspect_samples.LEVELS[level]["region_count"][0])
                self.assertIn("aspect", fails)

    def test_target_ratio_passes(self):
        _, fails, _ = run_judge("Lv.1", aspect=30 / 31, regions=40)
        self.assertNotIn("aspect", fails)
        _, fails, _ = run_judge("Lv.3", aspect=30 / 41,
                                regions=inspect_samples.LEVELS["Lv.3"]["region_count"][0])
        self.assertNotIn("aspect", fails)


if __name__ == "__main__":
    unittest.main()
