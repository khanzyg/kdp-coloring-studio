#!/usr/bin/env python3
"""test_desktop_stage.py — PC 설치형 앱(desktop/) 계약 시험. 네트워크·Electron 불필요.

검사하는 것
  · 데스크톱 셸이 서버와 같은 식별자·헤더·기동 인자를 쓴다(서비스 이름, X-Office-Client,
    --exit-on-stdin-close, 단일 인스턴스, taskkill 정리)
  · 무대(stage) DOM·CSS 계약: 5막 슬롯, 호흡·타건·눈깜빡임 키프레임, reduced-motion, 라이트 모드
  · 무대 JS: IPC 브리지 사용, 멱등 큐, 파티클 상한, 외부 CDN 없음
  · 대본(cast.json): 캐릭터·상태·큐 계약
  · node 가 있으면 desktop/tests/stage_logic.test.js 도 실행

실행
  python scripts/test_desktop_stage.py -v
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import pc_office_server  # noqa: E402

DESKTOP = SCRIPTS_DIR.parent / "desktop"
STAGE = DESKTOP / "stage"


class DesktopShellTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.main = (DESKTOP / "main.js").read_text(encoding="utf-8")
        cls.preload = (DESKTOP / "preload.js").read_text(encoding="utf-8")
        cls.package = json.loads((DESKTOP / "package.json").read_text(encoding="utf-8"))

    def test_package_entry(self) -> None:
        self.assertEqual(self.package["main"], "main.js")
        self.assertIn("start", self.package["scripts"])
        self.assertIn("dist", self.package["scripts"])
        self.assertEqual(self.package["build"]["win"]["target"], "portable")
        for path in ("main.js", "preload.js", "stage/**", "assets/**"):
            self.assertIn(path, self.package["build"]["files"])

    def test_same_service_identity_as_server(self) -> None:
        # 8765 에 다른 프로그램이 떠 있을 때 사무실 서버로 오인하지 않도록 서비스 이름을 대조한다.
        self.assertIn(f"const SERVICE = '{pc_office_server.SERVICE_NAME}'", self.main)
        self.assertIn("health.service === SERVICE", self.main)

    def test_local_client_header_matches_server(self) -> None:
        self.assertIn(f"X-Office-Client': '{pc_office_server.LOCAL_CLIENT_VALUE}'", self.main)

    def test_server_spawn_contract(self) -> None:
        for token in ("pc_office_server.py", "--port", "--exit-on-stdin-close",
                      "requestSingleInstanceLock", "taskkill", "'/T'", "'/F'"):
            with self.subTest(token=token):
                self.assertIn(token, self.main)
        # 이미 떠 있는 서버에 붙는 경로(터널을 건드리지 않는다)
        self.assertIn("return 'attached'", self.main)
        self.assertIn("proc.stdin.end()", self.main)

    def test_tray_and_stage_window(self) -> None:
        for token in ("new Tray", "무대 열기", "사무실 열기", "setLoginItemSettings",
                      "stage:snapshot", "loadFile", "preload.js"):
            with self.subTest(token=token):
                self.assertIn(token, self.main)

    def test_no_webcontents_method_on_browserwindow(self) -> None:
        # stageWindow.setWindowOpenHandler is not a function — BrowserWindow 인스턴스에서
        # webContents 전용 메서드를 직접 부르면 앱이 뜨자마자 런타임 예외로 죽는다(2026-12-06).
        webcontents_only = (
            "setWindowOpenHandler", "openDevTools", "closeDevTools", "send",
            "reload", "insertCSS", "executeJavaScript", "getURL", "printToPDF",
            "setZoomFactor", "capturePage", "loadFileAndWait",
        )
        pattern = re.compile(
            r"\b(?:mainWindow|stageWindow)\s*\.\s*(" + "|".join(webcontents_only) + r")\s*\("
        )
        hits = pattern.findall(self.main)
        self.assertEqual(
            hits, [],
            f"BrowserWindow 에 없는 webContents 메서드를 직접 불렀습니다: {hits}",
        )

    def test_stage_window_opens_on_launch(self) -> None:
        # 사용자가 앱을 켜자마자 웹 화면(대시보드)만 보이던 것을 무대가 함께 뜨도록 고쳤다.
        ready = self.main.split("app.whenReady()", 1)[1].split("app.on('window-all-closed'", 1)[0]
        self.assertIn("createStageWindow()", ready)
        self.assertLess(
            ready.index("createMainWindow("),
            ready.index("createStageWindow()"),
            "무대는 대시보드 다음에 만들어져야 그 위에 선다",
        )
        self.assertIn("behindStage: true", ready)
        # 단축키는 계속 살아 있어야 한다.
        self.assertIn("CmdOrCtrl+Shift+S", self.main)

    def test_preload_exposes_only_read_apis(self) -> None:
        self.assertIn("contextBridge.exposeInMainWorld('officeStage'", self.preload)
        self.assertIn("stage:snapshot", self.preload)
        self.assertIn("stage:cast", self.preload)
        self.assertNotIn("nodeIntegration: true", self.main)


class StageContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.html = (STAGE / "index.html").read_text(encoding="utf-8")
        cls.css = (STAGE / "stage.css").read_text(encoding="utf-8")
        cls.js = (STAGE / "stage.js").read_text(encoding="utf-8")

    def test_layer_slots(self) -> None:
        for token in ('id="stage"', 'class="stage-root"', 'id="stage-camera"',
                      'class="temp-layer temp-cool"', 'class="temp-layer temp-warm"',
                      'id="onair-sign"', 'id="actors-layer"', 'id="fx-layer"',
                      'id="archive-dock"', 'id="minutes-card"', 'id="laser-layer"',
                      'id="hud-act"', 'id="hud-perf"'):
            with self.subTest(token=token):
                self.assertIn(token, self.html)
        self.assertIn('lang="ko"', self.html)

    def test_no_external_resources(self) -> None:
        for text in (self.html, self.css, self.js):
            self.assertNotIn("http://", text.replace("http://127.0.0.1", ""))
            self.assertNotIn("https://", text)
        self.assertNotIn("@import", self.css)

    def test_life_and_motion_keyframes(self) -> None:
        for token in ("@keyframes stageBreath", "@keyframes stageTypeL",
                      "@keyframes stageTypeR", "--breath-dur", "--breath-phase",
                      "animation-play-state: paused"):
            with self.subTest(token=token):
                self.assertIn(token, self.css)
        # 막힘('죽은 공기')에는 호흡을 멈춘다
        self.assertIn('.actor[data-state="error"] .actor-torso', self.css)

    def test_accessibility_and_lite_mode(self) -> None:
        self.assertIn("prefers-reduced-motion: reduce", self.css)
        self.assertIn('[data-perf="lite"]', self.css)
        self.assertIn('role="status" aria-live="polite"', self.html)
        self.assertIn("prefers-reduced-motion: reduce", self.js)

    def test_js_contract(self) -> None:
        for token in ("normalizeSnapshot", "CueLedger", "MAX_PARTICLES = 40",
                      "POLL_ACTIVE_MS = 2000", "POLL_IDLE_MS = 20000",
                      "window.officeStage", "document.hidden", "createFpsGuard",
                      "playSummonAct", "playFinaleAct", "scheduleBlink", "updateGaze"):
            with self.subTest(token=token):
                self.assertIn(token, self.js)
        # 서버가 요구하는 로컬 클라이언트 값과 같아야 한다
        self.assertIn(f"clientHeader: '{pc_office_server.LOCAL_CLIENT_VALUE}'", self.js)
        # 멱등 큐 키에 잡·막·에이전트가 들어간다
        self.assertIn(":summon", self.js)
        self.assertIn(":arrive:", self.js)
        self.assertIn(":finale:", self.js)

    def test_cast_script(self) -> None:
        cast = json.loads((STAGE / "cast.json").read_text(encoding="utf-8"))
        ids = {c["id"] for c in cast["characters"]}
        self.assertEqual(ids, {"codex", "claude", "gemini", "grok", "mungchi"})
        for state in ("idle", "thinking", "speaking", "reviewing", "blocked", "done"):
            self.assertIn(state, cast["lines"])
            for key in ids:
                self.assertTrue(cast["lines"][state].get(key), f"{state}/{key} 대사 없음")
        cue_ids = [c["id"] for c in cast["cues"]]
        self.assertEqual(len(cue_ids), len(set(cue_ids)))
        self.assertIn("summon_chime", cue_ids)
        for key, entry in cast["typing"].items():
            self.assertGreater(entry["bps"], 0, key)

    def test_node_logic_tests_when_available(self) -> None:
        node = shutil.which("node")
        if not node:
            self.skipTest("node 없음 — PC 에서 `npm run test:stage` 로 실행하세요")
        result = subprocess.run([node, str(DESKTOP / "tests" / "stage_logic.test.js")],
                                capture_output=True, text=True, timeout=120)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
