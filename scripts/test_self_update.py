#!/usr/bin/env python3
"""test_self_update.py — 자동 업데이트(런처 기동 시 pull · 대시보드 🔄 버튼) 무네트워크 테스트.

더미 git 저장소(로컬 bare origin)만 써서 인터넷 없이 돈다.

실행
  python scripts/test_self_update.py -v

검사하는 것
  · 깨끗한 저장소 + 원격에 새 커밋 → pull 되어 최신이 된다(런처·서버 둘 다)
  · 로컬 수정이 있으면 건너뛰고 HEAD 를 건드리지 않는다
  · git 저장소가 아니면 조용히 건너뛴다
  · 원격이 없거나 실패해도 예외 없이 '실패'로 끝난다(서버 기동을 막지 않음)
  · --no-update(MUNGCHI_NO_UPDATE) 로 끌 수 있다
  · POST /api/self-update 는 PC 로컬에서만 되고, 원격 Host 로는 403
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import launch_office  # noqa: E402
import office_proc  # noqa: E402
import pc_office_server  # noqa: E402

GIT_ENV = {
    **os.environ,
    "GIT_AUTHOR_NAME": "test",
    "GIT_AUTHOR_EMAIL": "test@example.com",
    "GIT_COMMITTER_NAME": "test",
    "GIT_COMMITTER_EMAIL": "test@example.com",
    "GIT_TERMINAL_PROMPT": "0",
}


def git(cwd: Path, *args: str) -> str:
    proc = subprocess.run(["git", *args], cwd=str(cwd), env=GIT_ENV,
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} 실패: {proc.stderr}")
    return proc.stdout


def head(repo: Path) -> str:
    return git(repo, "rev-parse", "HEAD").strip()


class RepoFixture:
    """bare origin + 작업 클론(work) + 다른 사람 클론(other) 더미 저장소."""

    def __init__(self, base: Path) -> None:
        self.base = base
        self.origin = base / "origin.git"
        subprocess.run(["git", "init", "--bare", "-b", "main", str(self.origin)],
                       env=GIT_ENV, capture_output=True, text=True, check=True)
        self.work = base / "work"
        subprocess.run(["git", "clone", str(self.origin), str(self.work)],
                       env=GIT_ENV, capture_output=True, text=True, check=True)
        (self.work / "scripts").mkdir(parents=True, exist_ok=True)
        (self.work / "scripts" / "pc_office_ui.html").write_text("<html>v1</html>", encoding="utf-8")
        (self.work / "scripts" / "pc_office_server.py").write_text("VERSION = 1\n", encoding="utf-8")
        git(self.work, "add", "-A")
        git(self.work, "commit", "-m", "init")
        git(self.work, "push", "-u", "origin", "main")
        self.other = base / "other"
        subprocess.run(["git", "clone", str(self.origin), str(self.other)],
                       env=GIT_ENV, capture_output=True, text=True, check=True)

    def push_change(self, name: str = "scripts/pc_office_ui.html", text: str = "<html>v2</html>") -> str:
        target = self.other / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        git(self.other, "add", "-A")
        git(self.other, "commit", "-m", f"change {name}")
        git(self.other, "push")
        return head(self.other)


class SelfUpdateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="mungchi-update-test-"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    # -- 서버 쪽 함수 -----------------------------------------------------
    def test_clean_repo_pulls_and_reports_files(self) -> None:
        fx = RepoFixture(self.tmp / "clean")
        new_sha = fx.push_change()
        result = pc_office_server.self_update(fx.work)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["state"], "updated", result)
        self.assertEqual(head(fx.work), new_sha)
        self.assertIn("scripts/pc_office_ui.html", result["changed_files"])
        self.assertTrue(result["needs_reload"])
        self.assertFalse(result["needs_restart"])

    def test_python_change_asks_for_restart(self) -> None:
        fx = RepoFixture(self.tmp / "py")
        fx.push_change("scripts/pc_office_server.py", "VERSION = 2\n")
        result = pc_office_server.self_update(fx.work)
        self.assertEqual(result["state"], "updated", result)
        self.assertTrue(result["needs_restart"])

    def test_up_to_date(self) -> None:
        fx = RepoFixture(self.tmp / "current")
        result = pc_office_server.self_update(fx.work)
        self.assertEqual(result["state"], "up_to_date", result)

    def test_dirty_repo_is_not_touched(self) -> None:
        fx = RepoFixture(self.tmp / "dirty")
        fx.push_change()
        before = head(fx.work)
        (fx.work / "scripts" / "pc_office_ui.html").write_text("<html>local edit</html>", encoding="utf-8")
        result = pc_office_server.self_update(fx.work)
        self.assertEqual(result["state"], "dirty", result)
        self.assertFalse(result["ok"])
        self.assertEqual(head(fx.work), before)
        self.assertEqual((fx.work / "scripts" / "pc_office_ui.html").read_text(encoding="utf-8"),
                         "<html>local edit</html>")

    def test_untracked_files_do_not_block(self) -> None:
        """회의록(docs/01-meeting-notes/*.md) 같은 untracked 파일은 pull 을 막지 않는다."""
        fx = RepoFixture(self.tmp / "untracked")
        new_sha = fx.push_change()
        notes = fx.work / "docs" / "01-meeting-notes"
        notes.mkdir(parents=True, exist_ok=True)
        (notes / "2026-12-04-회의록.md").write_text("# 회의록", encoding="utf-8")
        result = pc_office_server.self_update(fx.work)
        self.assertEqual(result["state"], "updated", result)
        self.assertEqual(head(fx.work), new_sha)
        # 회의록 파일은 그대로 남아 있어야 한다(덮어쓰지 않음)
        self.assertTrue((notes / "2026-12-04-회의록.md").is_file())

    def test_launcher_untracked_does_not_block(self) -> None:
        fx = RepoFixture(self.tmp / "launcher-untracked")
        new_sha = fx.push_change()
        (fx.work / "scratch.txt").write_text("draft", encoding="utf-8")
        original = launch_office.REPO_ROOT
        launch_office.REPO_ROOT = fx.work
        try:
            self.assertEqual(launch_office.auto_update(True), "updated")
        finally:
            launch_office.REPO_ROOT = original
        self.assertEqual(head(fx.work), new_sha)

    def test_non_repo_is_skipped(self) -> None:
        plain = self.tmp / "plain"
        plain.mkdir()
        self.assertEqual(pc_office_server.self_update(plain)["state"], "not_repo")

    def test_broken_remote_fails_without_raising(self) -> None:
        fx = RepoFixture(self.tmp / "broken")
        git(fx.work, "remote", "set-url", "origin", str(self.tmp / "nope.git"))
        result = pc_office_server.self_update(fx.work)
        self.assertEqual(result["state"], "failed", result)
        self.assertFalse(result["ok"])
        self.assertTrue(result["message"])

    # -- 런처 쪽 ----------------------------------------------------------
    def test_launcher_auto_update_clean_repo(self) -> None:
        fx = RepoFixture(self.tmp / "launcher")
        new_sha = fx.push_change()
        original = launch_office.REPO_ROOT
        launch_office.REPO_ROOT = fx.work
        try:
            self.assertEqual(launch_office.auto_update(True), "updated")
        finally:
            launch_office.REPO_ROOT = original
        self.assertEqual(head(fx.work), new_sha)

    def test_launcher_dirty_repo_skips(self) -> None:
        fx = RepoFixture(self.tmp / "launcher-dirty")
        fx.push_change()
        before = head(fx.work)
        (fx.work / "scripts" / "pc_office_ui.html").write_text("<html>local</html>", encoding="utf-8")
        original = launch_office.REPO_ROOT
        launch_office.REPO_ROOT = fx.work
        try:
            self.assertEqual(launch_office.auto_update(True), "dirty")
        finally:
            launch_office.REPO_ROOT = original
        self.assertEqual(head(fx.work), before)

    def test_launcher_disabled_and_non_repo(self) -> None:
        fx = RepoFixture(self.tmp / "launcher-off")
        fx.push_change()
        before = head(fx.work)
        original = launch_office.REPO_ROOT
        launch_office.REPO_ROOT = fx.work
        try:
            self.assertEqual(launch_office.auto_update(False), "skipped")
            self.assertEqual(head(fx.work), before)  # --no-update 는 아무것도 안 한다
            launch_office.REPO_ROOT = self.tmp / "no-git-here"
            (self.tmp / "no-git-here").mkdir()
            self.assertEqual(launch_office.auto_update(True), "skipped")
        finally:
            launch_office.REPO_ROOT = original

    def test_launcher_offline_remote_continues(self) -> None:
        fx = RepoFixture(self.tmp / "launcher-offline")
        git(fx.work, "remote", "set-url", "origin", str(self.tmp / "gone.git"))
        original = launch_office.REPO_ROOT
        launch_office.REPO_ROOT = fx.work
        try:
            self.assertEqual(launch_office.auto_update(True), "failed")
        finally:
            launch_office.REPO_ROOT = original

    def test_no_update_flag_parsed(self) -> None:
        self.assertTrue(launch_office.parse_args(["--no-update"]).no_update)
        self.assertFalse(launch_office.parse_args([]).no_update)

    # -- HTTP 엔드포인트 ---------------------------------------------------
    def test_endpoint_local_and_remote(self) -> None:
        fx = RepoFixture(self.tmp / "http")
        fx.push_change()
        original = pc_office_server.REPO_ROOT
        pc_office_server.REPO_ROOT = fx.work
        server = pc_office_server.OfficeBridgeServer(
            ("127.0.0.1", 0), pc_office_server.BridgeHandler,
            token="test-token-123456", presets={},
            token_file=None, tunnel_file=None, state_file=None,
            save_minutes_enabled=False,
            projects=pc_office_server.ProjectRegistry(None, None),
            inbox_dir=self.tmp / "inbox",
        )
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
        thread.start()
        port = server.server_address[1]
        try:
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/self-update", method="POST",
                headers={pc_office_server.LOCAL_CLIENT_HEADER: pc_office_server.LOCAL_CLIENT_VALUE})
            with urllib.request.urlopen(req, timeout=30) as resp:
                payload = __import__("json").loads(resp.read().decode("utf-8"))
            self.assertEqual(payload["state"], "updated", payload)
            self.assertTrue(payload["needs_reload"])

            # Host 를 로컬이 아닌 이름으로 보내면(터널로 들어온 것과 같은 모양) 토큰이 필요하다 → 401
            req2 = urllib.request.Request(f"http://127.0.0.1:{port}/api/self-update", method="POST",
                                          headers={"Host": "office.example.com"})
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req2, timeout=10)
            self.assertEqual(ctx.exception.code, 401)

            # 토큰을 줘도 이 버튼은 PC 로컬 전용 → 403
            req3 = urllib.request.Request(f"http://127.0.0.1:{port}/api/self-update", method="POST",
                                          headers={"Host": "office.example.com",
                                                   "Authorization": "Bearer test-token-123456"})
            with self.assertRaises(urllib.error.HTTPError) as ctx3:
                urllib.request.urlopen(req3, timeout=10)
            self.assertEqual(ctx3.exception.code, 403)
        finally:
            server.shutdown()
            server.server_close()
            pc_office_server.REPO_ROOT = original


class UpdateNeverHangsTests(unittest.TestCase):
    """2026-12-09 버그 — 저장소 업데이트가 '확인 중' 에서 영원히 멈추지 않게.

    원인: 예전 실행기는 `subprocess.run(capture_output=True, timeout=…)` 로 출력을 파이프로
    받았다. Windows 에서는 타임아웃 뒤에도 `communicate()` 가 파이프 EOF 를 다시 기다리므로,
    git 이 띄운 손자 프로세스가 파이프를 물고 있으면 타임아웃이 무시되고 호출이 영원히 멈춘다.
    → HTTP 응답이 안 나가 화면 버튼이 `⏳ 확인 중…` 에서 고정된다.

    여기서는 (1) 출력이 임시 파일로 가고 (2) 타임아웃이면 프로세스 tree 가 죽어 (3) 서버가
    deadline 안에 반드시 답한다는 것을 확인한다.
    """

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="mungchi-nohang-test-"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_run_capture_timeout_returns_and_kills_grandchildren(self) -> None:
        """손자 프로세스가 살아남아도 호출은 timeout 근처에서 돌아오고, tree 는 정리된다."""
        marker = self.tmp / "grandchild-survived.txt"
        child_code = (
            "import subprocess, sys, time\n"
            f"subprocess.Popen([sys.executable, '-c', \"import time; time.sleep(4); "
            f"open(r'{marker}', 'w').write('x')\" ])\n"
            "time.sleep(30)\n"
        )
        started = time.time()
        code, out, err = office_proc.run_capture([sys.executable, "-c", child_code],
                                                 cwd=self.tmp, timeout=1.5)
        elapsed = time.time() - started
        self.assertEqual(code, office_proc.TIMEOUT_CODE)
        self.assertIn("초 안에 끝나지 않았습니다", err)
        self.assertLess(elapsed, 15.0, f"timeout 을 무시하고 {elapsed:.1f}초나 매달렸습니다")
        # 손자 프로세스가 죽었으면 4초 뒤에도 marker 파일이 만들어지지 않는다.
        time.sleep(4.5)
        self.assertFalse(marker.exists(), "타임아웃 뒤에도 손자 프로세스가 살아 있었습니다")

    def test_run_capture_reports_missing_binary(self) -> None:
        code, _, err = office_proc.run_capture(["mungchi-no-such-binary-xyz"], cwd=self.tmp, timeout=5)
        self.assertEqual(code, office_proc.SPAWN_ERROR_CODE)
        self.assertTrue(err)

    @unittest.skipIf(os.name == "nt", "가짜 git 셸 스크립트는 POSIX 에서만 만든다")
    def test_self_update_says_timeout_when_pull_hangs(self) -> None:
        fx = RepoFixture(self.tmp / "hang")
        fake_bin = self.tmp / "fakebin"
        fake_bin.mkdir()
        fake_git = fake_bin / "git"
        fake_git.write_text(
            "#!/bin/sh\n"
            "case \"$1\" in\n"
            "  status) exit 0 ;;\n"
            "  rev-parse) echo 1111111; exit 0 ;;\n"
            "  pull) sleep 30 ;;\n"
            "  *) exit 0 ;;\n"
            "esac\n", encoding="utf-8")
        fake_git.chmod(0o755)

        old_path = os.environ.get("PATH", "")
        old_timeout = pc_office_server.SELF_UPDATE_TIMEOUT
        os.environ["PATH"] = f"{fake_bin}{os.pathsep}{old_path}"
        pc_office_server.SELF_UPDATE_TIMEOUT = 1.0
        try:
            started = time.time()
            result = pc_office_server.self_update(fx.work)
            elapsed = time.time() - started
        finally:
            os.environ["PATH"] = old_path
            pc_office_server.SELF_UPDATE_TIMEOUT = old_timeout
        self.assertEqual(result["state"], "timeout", result)
        self.assertFalse(result["ok"])
        self.assertLess(elapsed, 15.0, f"git 이 멈췄는데 {elapsed:.1f}초나 매달렸습니다")

    def test_endpoint_always_answers_within_deadline(self) -> None:
        """self_update 가 영원히 안 끝나도 POST /api/self-update 는 deadline 안에 답한다."""
        fx = RepoFixture(self.tmp / "endpoint-hang")
        original_root = pc_office_server.REPO_ROOT
        original_update = pc_office_server.self_update
        original_deadline = pc_office_server.SELF_UPDATE_HTTP_DEADLINE

        def stuck_update(root=None):  # noqa: ANN001 - 서버 핸들러를 흉내낸다
            time.sleep(30)
            return {"ok": True, "state": "updated"}

        pc_office_server.REPO_ROOT = fx.work
        pc_office_server.self_update = stuck_update
        pc_office_server.SELF_UPDATE_HTTP_DEADLINE = 1.5
        server = pc_office_server.OfficeBridgeServer(
            ("127.0.0.1", 0), pc_office_server.BridgeHandler,
            token="test-token-123456", presets={},
            token_file=None, tunnel_file=None, state_file=None,
            save_minutes_enabled=False,
            projects=pc_office_server.ProjectRegistry(None, None),
            inbox_dir=self.tmp / "inbox",
        )
        thread = threading.Thread(target=server.serve_forever,
                                  kwargs={"poll_interval": 0.1}, daemon=True)
        thread.start()
        port = server.server_address[1]
        try:
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/self-update", method="POST",
                headers={pc_office_server.LOCAL_CLIENT_HEADER: pc_office_server.LOCAL_CLIENT_VALUE})
            started = time.time()
            with urllib.request.urlopen(req, timeout=20) as resp:
                payload = __import__("json").loads(resp.read().decode("utf-8"))
            elapsed = time.time() - started
        finally:
            server.shutdown()
            server.server_close()
            pc_office_server.REPO_ROOT = original_root
            pc_office_server.self_update = original_update
            pc_office_server.SELF_UPDATE_HTTP_DEADLINE = original_deadline
        self.assertEqual(payload["state"], "timeout", payload)
        self.assertLess(elapsed, 10.0, f"deadline(1.5s)을 한참 넘겨 {elapsed:.1f}초 만에 답했습니다")
        self.assertTrue(payload["message"])

    def test_ui_has_abort_and_timeout_state(self) -> None:
        """화면도 '확인 중' 에서 영원히 멈추지 않게 스스로 끊고 시간 초과를 표시해야 한다."""
        html = (SCRIPTS_DIR / "pc_office_ui.html").read_text(encoding="utf-8")
        self.assertIn("SELF_UPDATE_WAIT_MS", html)
        self.assertIn("AbortController", html)
        self.assertIn("timeout:['시간 초과'", html)
        self.assertIn("d.state==='timeout'", html)
        self.assertIn("clearInterval(tick); clearTimeout(abortTimer);", html)


if __name__ == "__main__":
    unittest.main(verbosity=2)