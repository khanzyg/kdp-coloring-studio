#!/usr/bin/env python3
"""test_inspect_samples.py — P09 회색 경계값(205) 회귀 테스트.

왜 있나
  리뷰 #discussion_r4794717302(205~244 옅은 회색 사각지대) 수정 뒤에도
  `mid = gray < 205`, `light = gray > 205` 두 조건 사이에 **205 가 비어 있었다**.
  같은 크기 회색 사각형에서 204·206·220·244 는 P09 경고가 났는데 205 만
  '회색 면적 0%' 로 빠졌다는 확인 요청(리뷰 #issuecomment-7402003469, 덱스)을
  테스트로 고정한다.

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


if __name__ == "__main__":
    unittest.main()
