"""우측 패널 레이아웃 계약 — 명령창은 언제나 패널 바닥, 가운데만 스크롤한다.

2026-12-10: 공유 안건(`.ext-panel`)이 4건으로 길어지자 `#panel`(overflow:hidden)의
flex 높이를 넘겨 `.chat`(명령 입력창·보내기)이 패널 아래로 밀려나 사라졌다.
브라우저 없이 조각 파일만 읽어, 그 구조가 다시 무너지지 않는지 확인한다.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
PANEL_PART = SCRIPTS_DIR / "office_ui" / "parts" / "panel.html"
BASE_CSS = SCRIPTS_DIR / "office_ui" / "styles" / "base.css"


def _rule(css: str, selector: str) -> str:
    """줄 맨 앞에서 시작하는 `selector{...}` 한 덩어리의 본문을 돌려준다.

    여러 선택자를 묶은 규칙(`.p-head,.meet-card,.seg,.chat{…}`)은 걸리지 않는다.
    """
    match = re.search(r"(?m)^\s*" + re.escape(selector) + r"\s*\{([^}]*)\}", css)
    return match.group(1) if match else ""


class PanelLayoutTests(unittest.TestCase):
    def setUp(self) -> None:
        self.panel = PANEL_PART.read_text(encoding="utf-8")
        self.css = BASE_CSS.read_text(encoding="utf-8")
        self.body_css = _rule(self.css, ".panel-body")

    def test_panel_keeps_height_contract(self) -> None:
        panel = _rule(self.css, "#panel")
        self.assertIn("overflow:hidden", panel)
        self.assertIn("flex-direction:column", panel)

    def test_chat_is_pinned_to_panel_bottom(self) -> None:
        chat = _rule(self.css, ".chat")
        self.assertIn("flex:0 0 auto", chat, "명령창은 줄어들면 안 된다")
        self.assertIn("margin-top:auto", chat, "명령창은 패널 바닥에 붙어야 한다")

    def test_middle_area_scrolls(self) -> None:
        self.assertIn("flex:1 1 auto", self.body_css)
        self.assertIn("min-height:0", self.body_css)
        self.assertIn("overflow-y:auto", self.body_css)

    def test_pane_does_not_fight_the_scroll_area(self) -> None:
        pane = _rule(self.css, ".pane")
        self.assertIn("flex:0 0 auto", pane)
        self.assertNotIn("overflow-y:auto", pane, "스크롤은 .panel-body 하나만 맡는다")

    def test_scroll_wrapper_holds_the_long_sections(self) -> None:
        start = self.panel.find('<div class="panel-body"')
        chat = self.panel.find('<div class="chat">')
        self.assertGreater(start, -1, ".panel-body 스크롤 래퍼가 없다")
        self.assertGreater(chat, start, "명령창은 스크롤 영역 밖(아래)에 있어야 한다")
        body = self.panel[start:chat]
        for marker in ('id="pane-answers"', 'id="pane-timeline"', 'id="ext-panel"', 'id="ctx-card"'):
            self.assertIn(marker, body, f"{marker} 는 .panel-body 안에 있어야 한다")
        self.assertEqual(body.count("<div"), body.count("</div>"),
                         ".panel-body 안의 div 짝이 맞지 않는다")
        seg = self.panel.find('<div class="seg">')
        self.assertLess(seg, start, "답변·타임라인 탭은 스크롤 밖에 고정한다")


if __name__ == "__main__":
    unittest.main()
