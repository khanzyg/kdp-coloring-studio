"""화면 조각 조립 계약 — 조각(scripts/office_ui/)과 결과물(pc_office_ui.html)이 어긋나지 않는지."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))

import build_office_ui  # noqa: E402


class OfficeUiBuildTests(unittest.TestCase):
    def test_built_html_matches_committed_file(self) -> None:
        """조각만 고치고 조립을 잊으면 여기서 실패한다."""
        built = build_office_ui.build()
        with (SCRIPTS_DIR / "pc_office_ui.html").open(encoding="utf-8", newline="") as source:
            committed = source.read()
        self.assertEqual(built, committed,
                         "python scripts/build_office_ui.py 로 다시 조립하세요.")

    def test_every_part_marker_resolves(self) -> None:
        index = (build_office_ui.SRC_DIR / "index.html").read_text(encoding="utf-8")
        parts = [next(g for g in m.groups() if g)
                 for line in index.splitlines()
                 if (m := build_office_ui.PART_RE.match(line))]
        self.assertGreater(len(parts), 10)
        self.assertEqual(len(parts), len(set(parts)), "같은 조각을 두 번 넣었습니다.")
        shared = {"orca-city.css", "orca-city-model.js", "orca-city.js"}
        self.assertEqual(build_office_ui.CITY_PARTS, shared)
        self.assertTrue(shared.issubset(parts))
        html = build_office_ui.build()
        for rel in parts:
            with self.subTest(part=rel):
                if rel in shared:
                    source = build_office_ui.REPO_DIR / "ai-office-mini" / rel
                    self.assertEqual(html.count(build_office_ui._read(source)), 1)
                else:
                    self.assertTrue((build_office_ui.SRC_DIR / rel).is_file())

    def test_config_marker_kept(self) -> None:
        self.assertIn("<!--OFFICE_CONFIG-->", build_office_ui.build())

    def test_part_outside_folder_rejected(self) -> None:
        with self.assertRaises(build_office_ui.BuildError):
            build_office_ui._inside(build_office_ui.SRC_DIR, "../pc_office_server.py")


if __name__ == "__main__":
    unittest.main()
