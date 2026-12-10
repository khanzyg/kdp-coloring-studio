#!/usr/bin/env python3
"""test_desktop_stage.py — PC 설치형 앱(desktop/) 계약 시험. 네트워크·Electron 불필요.

검사하는 것
  · 데스크톱 셸이 서버와 같은 식별자·헤더·기동 인자를 쓴다(서비스 이름, X-Office-Client,
    --exit-on-stdin-close, 단일 인스턴스, taskkill 정리)
  · 앱을 켜면 외부 터널도 함께 뜨고(launch_office.py --tunnel-only), 종료 시 터널까지 정리된다
    (2026-12-06: 앱이 서버만 띄워 ngrok 터널이 없어 외부 접속이 ERR_NGROK_3200 으로 끊겼다)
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

    def test_preload_exposes_whitelisted_bridge(self) -> None:
        # 무대는 file://(origin null) 이라 서버가 직접 쓰기를 거절한다 — 쓰기는 IPC 로만.
        self.assertIn("contextBridge.exposeInMainWorld('officeStage'", self.preload)
        for name in ("snapshot", "jobDetail", "cancel", "retry", "boardGet", "boardReply",
                     "openArchive", "onCast"):
            with self.subTest(name=name):
                self.assertIn(f"{name}:", self.preload)
        # 토큰·직접 HTTP 는 렌더러 쪽에 두지 않는다.
        for forbidden in ("office_bridge.secret", "Authorization", "fetch(", "require('http')"):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, self.preload)
        self.assertNotIn("nodeIntegration: true", self.main)

    def test_stage_command_whitelist_and_guards(self) -> None:
        # 허용 op 만, 보낸 창이 무대일 때만, id 형식을 검증한다.
        for token in ("STAGE_OPS = ['cancel', 'retry', 'board.get', 'board.reply']",
                      "forbidden_sender", "bad_op", "bad_request",
                      "stageSenderOk", "event.sender === stageWindow.webContents",
                      "JOB_ID_RE", "TOPIC_ID_RE"):
            with self.subTest(token=token):
                self.assertIn(token, self.main)
        self.assertIn("ipcMain.handle('stage:job'", self.main)
        self.assertIn("ipcMain.handle('stage:command'", self.main)
        self.assertIn("ipcMain.handle('stage:archive'", self.main)

    def test_ipc_http_helper_sends_json_and_bearer(self) -> None:
        self.assertIn("function apiRequest", self.main)
        self.assertIn("headers['Content-Type'] = 'application/json'", self.main)
        self.assertIn("Authorization = `Bearer ${secret}`", self.main)
        # 실패는 던지지 않고 {ok:false, code, detail} 로 돌려준다.
        self.assertIn("stageFail('http_error'", self.main)
        self.assertIn("stageFail('timeout'", self.main)

    def test_retry_reissues_same_topic_as_exec(self) -> None:
        # 서버는 원 지시문 전문을 보관하지 않는다 — 같은 안건 문구로 재실행하는 것이 계약이다.
        self.assertIn("path: '/exec'", self.main)
        self.assertIn("project_id: job.project_id", self.main)
        self.assertIn("[재시도]", self.main)

    def test_archive_stays_inside_repo(self) -> None:
        self.assertIn("function archiveDirFor", self.main)
        self.assertIn("startsWith(path.resolve(repo) + path.sep)", self.main)
        self.assertIn("shell.openPath(dir)", self.main)


class StageContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.html = (STAGE / "index.html").read_text(encoding="utf-8")
        cls.css = (STAGE / "stage.css").read_text(encoding="utf-8")
        cls.js = (STAGE / "stage.js").read_text(encoding="utf-8")

    def test_layer_slots(self) -> None:
        # 무대 V2 3-Zone: 커맨드 스트립 · 3D 뷰포트(카메라·코어·원탁·좌석·게스트) · 인스펙터 · 독
        for token in ('id="stage"', 'class="stage-root"', 'id="cmd-strip"', 'id="mode-badge"',
                      'id="cmd-topic"', 'id="cmd-clock"', 'id="cmd-pin"', 'id="btn-stop"',
                      'id="viewport"', 'id="stage-rig"', 'id="stage-camera"',
                      'class="temp-layer temp-cool"', 'class="temp-layer temp-warm"',
                      'id="fx-canvas"', 'id="core"', 'id="core-topic"', 'id="core-progress"',
                      'class="floor-plane"', 'class="council-table"', 'id="light-lines"',
                      'id="seats"', 'id="guest-strip"', 'id="minutes-card"',
                      'id="inspector"', 'id="insp-name"', 'id="insp-answer"',
                      'id="insp-error"', 'id="insp-retry"', 'id="insp-cancel"',
                      'id="dock"', 'id="tab-log"', 'id="tab-board"', 'id="tab-jobs"',
                      'id="log-list"', 'id="board-list"', 'id="jobs-list"'):
            with self.subTest(token=token):
                self.assertIn(token, self.html)
        self.assertIn('lang="ko"', self.html)
        # 상시 5석 + 게스트 2석(뮤즈·키링)
        for key in ("codex", "claude", "mungchi", "gemini", "grok"):
            with self.subTest(seat=key):
                self.assertIn(f'data-agent="{key}"', self.html)
        for guest in ("muse", "ai-a30f"):
            with self.subTest(guest=guest):
                self.assertIn(f'data-guest="{guest}"', self.html)
        # 스크립트 분해 순서(계약 §3)
        order = [self.html.index(name) for name in ("scene.js", "roster.js", "console.js", "stage.js")]
        self.assertEqual(order, sorted(order), "스크립트 로드 순서가 scene→roster→console→stage 가 아닙니다")

    def test_no_external_resources(self) -> None:
        for text in (self.html, self.css, self.js):
            self.assertNotIn("http://", text.replace("http://127.0.0.1", ""))
            self.assertNotIn("https://", text)
        self.assertNotIn("@import", self.css)

    def test_five_act_and_stage_visuals(self) -> None:
        # 5막(data-act)마다 조명·카메라가 달라지고, 포커스는 같은 방 안에서 움직인다.
        for act in ("idle", "exec", "council", "finale", "blocked"):
            with self.subTest(act=act):
                self.assertIn(f'data-act="{act}"', self.css)
        for token in ("@keyframes coreRing", "@keyframes camShake", "@keyframes ringPulse",
                      "--aqua: #4ff3e0", "--error: #ff6a5e",
                      '.seat[data-speaking="1"]', '.seat[data-state="error"]'):
            with self.subTest(token=token):
                self.assertIn(token, self.css)
        # 지어낸 수치는 화면에 없다
        for fake in ("CONSENSUS", "LATENCY", "TOKENS/S", "ROUND 0"):
            with self.subTest(fake=fake):
                self.assertNotIn(fake, self.html + self.css + self.js)

    def test_accessibility_and_lite_mode(self) -> None:
        self.assertIn("prefers-reduced-motion: reduce", self.css)
        self.assertIn("prefers-reduced-motion: reduce", self.js + (STAGE / "scene.js").read_text(encoding="utf-8"))
        self.assertIn('[data-perf="lite"]', self.css)
        # lite 에서도 콘솔·문자·버튼은 남는다
        lite = self.css[self.css.index('[data-perf="lite"]'):]
        self.assertIn("#fx-canvas", lite)
        self.assertNotIn(".cmd-strip { display: none", lite)

    def test_js_contract(self) -> None:
        for token in ("normalizeSnapshot", "deriveAct", "actFromSnapshot", "CueLedger",
                      "MAX_PARTICLES = 40", "POLL_ACTIVE_MS = 800", "POLL_IDLE_MS = 5000",
                      "root.officeStage", "visibilitychange", "createFpsGuard",
                      ":finale", "setPinnedJob"):
            with self.subTest(token=token):
                self.assertIn(token, self.js)
        # IPC 는 화이트리스트 함수만 부른다
        console = (STAGE / "console.js").read_text(encoding="utf-8")
        for call in ("api().cancel", "api().retry", "api().boardReply",
                     "api().boardGet", "api().jobDetail"):
            with self.subTest(call=call):
                self.assertIn(call, console)
        # 피날레 멱등 키에 잡 id 가 들어간다
        self.assertIn("stage.finale.", self.js)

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
        for name in ("stage_logic.test.js", "tunnel_logic.test.js"):
            with self.subTest(name=name):
                result = subprocess.run([node, str(DESKTOP / "tests" / name)],
                                        capture_output=True, text=True, timeout=120)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class DesktopTunnelTests(unittest.TestCase):
    """앱이 켜질 때 외부 ngrok 터널도 같이 떠야 한다(2026-12-06 ERR_NGROK_3200 회귀).

    앱은 터널 로직을 새로 쓰지 않고 원클릭 런처(launch_office.py)를 `--tunnel-only` 로 띄우고,
    종료할 때 그 자식(과 ngrok)을 같이 정리한다. 이미 살아 있는 터널이 있으면 두 번 열지 않는다.
    """

    @classmethod
    def setUpClass(cls) -> None:
        cls.main = (DESKTOP / "main.js").read_text(encoding="utf-8")
        cls.tunnel = (DESKTOP / "tunnel.js").read_text(encoding="utf-8")
        cls.package = json.loads((DESKTOP / "package.json").read_text(encoding="utf-8"))

    def test_app_starts_the_same_tunnel_launcher(self) -> None:
        for token in ("launch_office.py", "'--tunnel-only'", "pythonCandidates", "tunnelChild"):
            with self.subTest(token=token):
                self.assertIn(token, self.main)
        # 터널 결과 줄은 자식 런처와 같은 형식이어야 한다
        self.assertIn("TUNNEL_", self.tunnel)
        self.assertIn("parseTunnelOutput", self.main)

    def test_tunnel_launcher_is_started_at_launch(self) -> None:
        ready = self.main.split("app.whenReady()", 1)[1].split("app.on('window-all-closed'", 1)[0]
        self.assertIn("startTunnel()", ready, "앱을 켜도 터널이 안 뜨면 밖에서 못 붙는다")
        self.assertLess(ready.index("createTray()"), ready.index("startTunnel()"),
                        "터널 진행 상태는 트레이에 표시된다")

    def test_tunnel_is_cleaned_up_on_quit(self) -> None:
        quit_block = self.main.split("app.on('before-quit'", 1)[1].split("for (const sig of", 1)[0]
        self.assertIn("stopTunnel()", quit_block, "앱을 끌 때 ngrok 이 남으면 다음 실행이 고정 도메인에서 막힌다")
        self.assertIn("stopServer()", quit_block)
        self.assertIn("'/T'", self.main)
        self.assertIn("proc.stdin.end()", self.main)

    def test_existing_live_tunnel_is_reused(self) -> None:
        # start_office.bat 이 띄운 서버에 붙었을 때 고정 도메인을 두 번 열면 ngrok 이 실패한다.
        for token in (".office_bridge.tunnel", "ngrok-skip-browser-warning", "shouldOpenTunnel"):
            with self.subTest(token=token):
                self.assertIn(token, self.main)

    def test_tray_exposes_the_tunnel_address(self) -> None:
        for token in ("터널 다시 시작", "clipboard.writeText", "tunnelStatusLabel"):
            with self.subTest(token=token):
                self.assertIn(token, self.main)

    def test_tunnel_helper_is_shipped(self) -> None:
        self.assertIn("tunnel.js", self.package["build"]["files"])
        self.assertIn("require('./tunnel')", self.main)
        # 헬퍼는 Electron 없이 Node 로 시험된다(순수 함수만 둔다)
        self.assertNotIn("require('electron')", self.tunnel)

    def test_launcher_accepts_tunnel_only(self) -> None:
        import launch_office  # noqa: PLC0415 - 시험할 때만 필요하다

        args = launch_office.parse_args(["8765", "--tunnel-only"])
        self.assertTrue(args.tunnel_only)
        self.assertFalse(launch_office.parse_args(["8765"]).tunnel_only)
        self.assertTrue(hasattr(launch_office, "run_tunnel_only"))


if __name__ == "__main__":
    unittest.main()
