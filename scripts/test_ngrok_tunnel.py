#!/usr/bin/env python3
"""test_ngrok_tunnel.py — ngrok 무료 고정 도메인 우선 + cloudflared 실패 시 `ssh -R` 폴백 테스트.

인터넷 없이 돈다. ngrok/cloudflared/ssh는 임시 폴더의 파이썬 프로그램으로 대체한다.

검사하는 것
  · `.office_ngrok.json` 을 읽고, 환경변수(NGROK_DOMAIN·NGROK_AUTHTOKEN)가 파일보다 우선한다
  · `https://.../` 처럼 통째로 넣어도 호스트만 남기고, 호스트가 아니면 무시한다
  · 도메인이 설정돼 있고 ngrok 이 있으면 cloudflared 를 건너뛰고 ngrok 을 먼저 쓴다
  · ngrok 이 없으면 안내만 하고 cloudflared 로 넘어간다
  · cloudflared 가 `invalid UUID length: 0` 로 죽거나 15초 안에 주소를 못 주면 `ssh -R` 폴백
  · ssh 는 `-R 80:127.0.0.1:<포트>` 로 넘긴다(localhost ::1 502 회피)
  · 성공한 주소는 `.office_bridge.tunnel` 에 적힌다
  · `.office_ngrok.json` 은 .gitignore 대상이다
  · POST /api/ngrok-config 는 PC 로컬 전용(원격은 401/403), 0600 으로 저장하고 토큰을 되돌려주지 않는다

실행
  python scripts/test_ngrok_tunnel.py -v
"""

from __future__ import annotations

import io
import json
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
from unittest import mock

SCRIPTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPTS_DIR.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import launch_office  # noqa: E402
import pc_office_server  # noqa: E402
from office_test_support import assert_private_file, use_fixture_commands


class TempDirTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="mungchi-ngrok-test-"))
        self.procs: list = []
        self._env = mock.patch.dict(os.environ, {}, clear=False)
        self._env.start()
        for key in ("NGROK_DOMAIN", "NGROK_AUTHTOKEN", "TAILSCALE_FUNNEL_URL"):
            os.environ.pop(key, None)
        # 이 PC 에 실제 Tailscale Funnel 이 켜져 있어도 테스트가 그 주소를 집지 않게 한다.
        funnel = mock.patch.object(launch_office, "find_tailscale_funnel", return_value="")
        self.find_funnel = funnel.start()
        self.real_find_funnel = funnel.temp_original
        self.addCleanup(funnel.stop)
        # open_tunnel(8765) 테스트가 이 PC 의 실제 ngrok 을 조회·종료하지 않게 한다.
        rows = mock.patch.object(launch_office, "_list_process_rows", return_value=[])
        rows.start()
        self.addCleanup(rows.stop)

    def tearDown(self) -> None:
        for proc in self.procs:
            launch_office.stop_process(proc)
        self._env.stop()
        for path in self.tmp.rglob("*"):
            try:
                path.chmod(0o700)
            except OSError:
                pass
        shutil.rmtree(self.tmp, ignore_errors=True)

    def fake_exe(self, name: str, lines: list, sleep_seconds: float = 30.0) -> str:
        """주어진 줄을 출력하고 지정한 시간 동안 대기하는 실행 파일."""
        path = self.tmp / name
        body = (f"#!{sys.executable}\nimport time\n"
                f"for line in {lines!r}: print(line, flush=True)\n"
                f"time.sleep({sleep_seconds!r})\n")
        path.write_text(body, encoding="utf-8")
        path.chmod(0o755)
        return str(path)


# --------------------------------------------------------------------- 설정 읽기


class NgrokConfigReadTests(TempDirTest):
    def write_config(self, data) -> Path:
        path = self.tmp / launch_office.NGROK_CONFIG_NAME
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        path.chmod(0o600)
        return path

    def test_reads_domain_and_token_from_file(self) -> None:
        self.write_config({"domain": "mungchi.ngrok-free.app", "authtoken": "tok_123"})
        config = launch_office.load_ngrok_config(self.tmp)
        self.assertEqual(config["domain"], "mungchi.ngrok-free.app")
        self.assertEqual(config["authtoken"], "tok_123")
        self.assertEqual(config["source"], "file")

    def test_env_overrides_file(self) -> None:
        self.write_config({"domain": "file.ngrok-free.app", "authtoken": "file_token"})
        os.environ["NGROK_DOMAIN"] = "env.ngrok-free.app"
        os.environ["NGROK_AUTHTOKEN"] = "env_token"
        config = launch_office.load_ngrok_config(self.tmp)
        self.assertEqual(config["domain"], "env.ngrok-free.app")
        self.assertEqual(config["authtoken"], "env_token")
        self.assertEqual(config["source"], "env")

    def test_missing_file_is_empty_config(self) -> None:
        config = launch_office.load_ngrok_config(self.tmp)
        self.assertEqual(config["domain"], "")
        self.assertEqual(config["authtoken"], "")
        self.assertEqual(config["source"], "")

    def test_broken_json_is_ignored(self) -> None:
        (self.tmp / launch_office.NGROK_CONFIG_NAME).write_text("{not json", encoding="utf-8")
        self.assertEqual(launch_office.load_ngrok_config(self.tmp)["domain"], "")

    def test_domain_is_normalized(self) -> None:
        self.write_config({"domain": "  https://Mungchi.ngrok-free.app/  ", "authtoken": "t"})
        self.assertEqual(launch_office.load_ngrok_config(self.tmp)["domain"],
                         "mungchi.ngrok-free.app")

    def test_read_tightens_permissions_to_0600(self) -> None:
        path = self.write_config({"domain": "a.ngrok-free.app", "authtoken": "tok"})
        path.chmod(0o644)
        launch_office.load_ngrok_config(self.tmp)
        assert_private_file(self, path)

    def test_garbage_domain_is_rejected(self) -> None:
        for raw in ("", "   ", "not a domain", "https://", "localhost", "a/b", "한글.도메인"):
            self.assertEqual(launch_office.normalize_ngrok_domain(raw), "", raw)
        for raw in ("x.ngrok-free.app", "x.ngrok.app", "https://x.ngrok-free.app:443/path",
                    "office.example.co.kr"):
            self.assertTrue(launch_office.normalize_ngrok_domain(raw), raw)


# --------------------------------------------------------------------- 명령 인자


class TunnelCommandTests(unittest.TestCase):
    def test_ngrok_command_uses_fixed_url_and_loopback(self) -> None:
        cmd = launch_office.ngrok_command("/usr/bin/ngrok", "mungchi.ngrok-free.app", 8765)
        self.assertEqual(cmd[0], "/usr/bin/ngrok")
        self.assertEqual(cmd[1], "http")
        self.assertIn("--url=https://mungchi.ngrok-free.app", cmd)
        self.assertIn("127.0.0.1:8765", cmd)
        self.assertIn("--log=stdout", cmd)

    def test_ssh_command_forwards_to_127_0_0_1(self) -> None:
        cmd = launch_office.ssh_tunnel_command("ssh", 8765)
        index = cmd.index("-R")
        self.assertEqual(cmd[index + 1], "80:127.0.0.1:8765")
        self.assertNotIn("localhost:8765", " ".join(cmd))
        self.assertIn("StrictHostKeyChecking=no", cmd)
        self.assertIn("ServerAliveInterval=30", cmd)
        self.assertEqual(cmd[-1], "nokey@localhost.run")

    def test_cloudflared_command_uses_loopback(self) -> None:
        cmd = launch_office.cloudflared_command("cloudflared", 8765)
        self.assertEqual(cmd[1:3], ["tunnel", "--url"])
        self.assertEqual(cmd[3], "http://127.0.0.1:8765")


# --------------------------------------------------------------------- 실제 프로세스(더미)


class TunnelProcessTests(TempDirTest):
    def setUp(self) -> None:
        super().setUp()
        use_fixture_commands(self, self.tmp, ("cloudflared", "ngrok", "ssh"))

    def test_ngrok_tunnel_url_is_detected(self) -> None:
        exe = self.fake_exe("ngrok", [
            't=2026-12-04T15:00:00+0900 lvl=info msg="starting tunnel"',
            't=2026-12-04T15:00:01+0900 lvl=info msg="started tunnel" url=https://mungchi.ngrok-free.app',
        ])
        log = self.tmp / "tunnel.log"
        proc, url, reason = launch_office.start_ngrok_tunnel(
            exe, "mungchi.ngrok-free.app", 8765, "tok", log)
        self.procs.append(proc)
        self.assertEqual(reason, "", launch_office._read_log(log))
        self.assertEqual(url, "https://mungchi.ngrok-free.app")

    def test_ngrok_wrong_url_is_reported(self) -> None:
        exe = self.fake_exe("ngrok", [
            'lvl=info msg="started tunnel" url=https://other-name.ngrok-free.app',
        ])
        log = self.tmp / "tunnel.log"
        with mock.patch.object(launch_office, "NGROK_WAIT_SECONDS", 1.0):
            proc, url, reason = launch_office.start_ngrok_tunnel(
                exe, "mungchi.ngrok-free.app", 8765, "tok", log)
        self.procs.append(proc)
        self.assertIsNone(url)
        self.assertEqual(reason, "wrong_url")

    def test_ngrok_exit_is_reported(self) -> None:
        exe = self.fake_exe("ngrok", ["ERROR: authtoken is invalid"], sleep_seconds=0)
        log = self.tmp / "tunnel.log"
        proc, url, reason = launch_office.start_ngrok_tunnel(
            exe, "mungchi.ngrok-free.app", 8765, "", log)
        self.procs.append(proc)
        self.assertIsNone(url)
        self.assertEqual(reason, "exited")

    def test_cloudflared_invalid_uuid_is_detected(self) -> None:
        exe = self.fake_exe("cloudflared", [
            "failed to request quick Tunnel: Post \"https://api.trycloudflare.com/tunnel\": "
            "invalid UUID length: 0",
        ], sleep_seconds=0)
        log = self.tmp / "tunnel.log"
        proc, url, reason = launch_office.start_cloudflared_tunnel(exe, 8765, log, wait_seconds=3)
        self.procs.append(proc)
        self.assertIsNone(url)
        self.assertEqual(reason, "invalid_uuid")

    def test_cloudflared_success(self) -> None:
        exe = self.fake_exe("cloudflared", [
            "INF |  https://sunny-cat-1234.trycloudflare.com  |",
        ])
        log = self.tmp / "tunnel.log"
        proc, url, reason = launch_office.start_cloudflared_tunnel(exe, 8765, log, wait_seconds=3)
        self.procs.append(proc)
        self.assertEqual(reason, "")
        self.assertEqual(url, "https://sunny-cat-1234.trycloudflare.com")

    def test_ssh_fallback_url_is_detected(self) -> None:
        exe = self.fake_exe("ssh", [
            "Warning: Permanently added the ED25519 host key for IP address '35.171.254.69'",
            "abc123def456.lhr.life tunneled with tls termination, https://abc123def456.lhr.life",
        ])
        log = self.tmp / "tunnel.log"
        proc, url, reason = launch_office.start_ssh_tunnel(8765, ssh_path=exe, log_path=log,
                                                          wait_seconds=3)
        self.procs.append(proc)
        self.assertEqual(reason, "", launch_office._read_log(log))
        self.assertEqual(url, "https://abc123def456.lhr.life")

    def test_ssh_missing_binary(self) -> None:
        with mock.patch.object(shutil, "which", return_value=None):
            self.assertEqual(launch_office.start_ssh_tunnel(8765, log_path=self.tmp / "log")[2],
                             "no_ssh")


# --------------------------------------------------------------------- 터널 선택 순서


class OpenTunnelOrderTests(TempDirTest):
    def setUp(self) -> None:
        super().setUp()
        self.log = self.tmp / "tunnel.log"
        self.tunnel_file = self.tmp / ".office_bridge.tunnel"

    def config(self, domain: str = "", token: str = "") -> dict:
        return {"domain": domain, "authtoken": token, "source": "file" if domain else "", "path": ""}

    def test_ngrok_is_first_when_domain_is_configured(self) -> None:
        with mock.patch.object(launch_office, "find_ngrok", return_value="/usr/bin/ngrok"), \
             mock.patch.object(launch_office, "apply_ngrok_authtoken", return_value=True) as auth, \
             mock.patch.object(launch_office, "start_ngrok_tunnel",
                               return_value=(None, "https://mungchi.ngrok-free.app", "")) as ngrok, \
             mock.patch.object(launch_office, "find_cloudflared",
                               side_effect=AssertionError("ngrok 이 있으면 cloudflared 보다 먼저 쓴다")):
            result = launch_office.open_tunnel(8765, config=self.config("mungchi.ngrok-free.app", "tok"),
                                               log_path=self.log, tunnel_file=self.tunnel_file)
        self.assertEqual(result["state"], "ok")
        self.assertEqual(result["method"], "ngrok")
        self.assertEqual(result["url"], "https://mungchi.ngrok-free.app")
        self.assertEqual(self.tunnel_file.read_text(encoding="utf-8").strip(),
                         "https://mungchi.ngrok-free.app")
        auth.assert_called_once()
        ngrok.assert_called_once()

    def test_tailscale_funnel_is_first_even_when_ngrok_is_configured(self) -> None:
        funnel = "https://test-pc.tail0000.ts.net"
        self.find_funnel.return_value = funnel
        with mock.patch.object(launch_office, "find_ngrok",
                               side_effect=AssertionError("Tailscale 이 닿으면 ngrok 을 찾지 않는다")), \
             mock.patch.object(launch_office, "find_cloudflared",
                               side_effect=AssertionError("Tailscale 이 닿으면 cloudflared 를 찾지 않는다")):
            result = launch_office.open_tunnel(8765, config=self.config("mungchi.ngrok-free.app", "tok"),
                                               log_path=self.log, tunnel_file=self.tunnel_file)
        self.assertEqual((result["state"], result["method"], result["url"]), ("ok", "tailscale", funnel))
        self.assertIsNone(result["proc"])
        self.assertEqual(self.tunnel_file.read_text(encoding="utf-8").strip(), funnel)
        self.assertIn("tailscale", launch_office.TUNNEL_METHOD_LABELS)

    def test_tailscale_funnel_is_only_adopted_when_it_reaches_this_bridge(self) -> None:
        import office_tunnel_failover as failover
        funnel = "https://test-pc.tail0000.ts.net"
        find = self.real_find_funnel
        with mock.patch.object(failover, "tailscale_url", return_value=funnel), \
             mock.patch.object(failover, "health", return_value="ok") as health:
            self.assertEqual(find(8765), funnel)
            self.assertEqual(find(18765), "")  # Funnel 은 기본 포트 전용
            health.return_value = "down"
            self.assertEqual(find(8765), "")
        with mock.patch.object(failover, "tailscale_url", side_effect=OSError("no cli")):
            self.assertEqual(find(8765), "")

    def test_find_tailscale_delegates_to_shared_helper(self) -> None:
        import office_tunnel_failover as failover
        with mock.patch.object(failover, "find_tailscale", return_value=r"C:\Program Files\Tailscale\tailscale.exe"):
            self.assertEqual(launch_office.find_tailscale(), r"C:\Program Files\Tailscale\tailscale.exe")
        with mock.patch.object(failover, "find_tailscale", return_value=None):
            self.assertIsNone(launch_office.find_tailscale())

    def test_ngrok_missing_falls_back_to_cloudflared(self) -> None:
        with mock.patch.object(launch_office, "find_ngrok", return_value=None), \
             mock.patch.object(launch_office, "find_cloudflared", return_value="/usr/bin/cloudflared"), \
             mock.patch.object(launch_office, "start_cloudflared_tunnel",
                               return_value=(None, "https://sunny-cat-1234.trycloudflare.com", "")):
            result = launch_office.open_tunnel(8765, config=self.config("mungchi.ngrok-free.app"),
                                               log_path=self.log, tunnel_file=self.tunnel_file)
        self.assertEqual(result["method"], "cloudflared")
        self.assertEqual(result["url"], "https://sunny-cat-1234.trycloudflare.com")

    def test_no_ngrok_config_uses_cloudflared(self) -> None:
        with mock.patch.object(launch_office, "find_ngrok",
                               side_effect=AssertionError("설정이 없으면 ngrok 을 찾지 않는다")), \
             mock.patch.object(launch_office, "find_cloudflared", return_value="/usr/bin/cloudflared"), \
             mock.patch.object(launch_office, "start_cloudflared_tunnel",
                               return_value=(None, "https://a-b.trycloudflare.com", "")):
            result = launch_office.open_tunnel(8765, config=self.config(), log_path=self.log,
                                               tunnel_file=self.tunnel_file)
        self.assertEqual(result["method"], "cloudflared")

    def test_invalid_uuid_falls_back_to_ssh(self) -> None:
        with mock.patch.object(launch_office, "find_ngrok", return_value=None), \
             mock.patch.object(launch_office, "find_cloudflared", return_value="/usr/bin/cloudflared"), \
             mock.patch.object(launch_office, "start_cloudflared_tunnel",
                               return_value=(None, None, "invalid_uuid")), \
             mock.patch.object(launch_office, "start_ssh_tunnel",
                               return_value=(None, "https://abc123.lhr.life", "")) as ssh:
            result = launch_office.open_tunnel(8765, config=self.config(), log_path=self.log,
                                               tunnel_file=self.tunnel_file)
        self.assertEqual(result["state"], "ok")
        self.assertEqual(result["method"], "ssh")
        self.assertEqual(result["url"], "https://abc123.lhr.life")
        self.assertEqual(self.tunnel_file.read_text(encoding="utf-8").strip(),
                         "https://abc123.lhr.life")
        ssh.assert_called_once()

    def test_cloudflared_timeout_falls_back_to_ssh(self) -> None:
        with mock.patch.object(launch_office, "find_ngrok", return_value=None), \
             mock.patch.object(launch_office, "find_cloudflared", return_value="/usr/bin/cloudflared"), \
             mock.patch.object(launch_office, "start_cloudflared_tunnel",
                               return_value=(None, None, "timeout")), \
             mock.patch.object(launch_office, "start_ssh_tunnel",
                               return_value=(None, "https://zzz.lhr.life", "")):
            result = launch_office.open_tunnel(8765, config=self.config(), log_path=self.log,
                                               tunnel_file=self.tunnel_file)
        self.assertEqual(result["method"], "ssh")

    def test_everything_failing_ends_as_failed(self) -> None:
        with mock.patch.object(launch_office, "find_ngrok", return_value=None), \
             mock.patch.object(launch_office, "find_cloudflared", return_value=None), \
             mock.patch.object(launch_office, "install_cloudflared", return_value=None), \
             mock.patch.object(launch_office, "start_ssh_tunnel",
                               return_value=(None, None, "timeout")):
            result = launch_office.open_tunnel(8765, config=self.config(), log_path=self.log,
                                               tunnel_file=self.tunnel_file)
        self.assertEqual(result["state"], "failed")
        self.assertIsNone(result["url"])
        self.assertFalse(self.tunnel_file.exists())


# --------------------------------------------------------------------- 터널만 모드(Electron 셸)


class TunnelOnlyModeTests(TempDirTest):
    """`--tunnel-only` — Electron 앱이 서버를 직접 띄울 때 앱이 부르는 경로.

    앱은 터널 로직을 새로 쓰지 않고 원클릭 런처를 자식으로 띄우므로,
    이 모드가 (1) 터널만 열고 (2) 부모(stdin)가 닫히면 스스로 정리하는지가 계약이다.
    """

    def setUp(self) -> None:
        super().setUp()
        self.tunnel_file = self.tmp / ".office_bridge.tunnel"
        self.log = self.tmp / "tunnel.log"
        self.config = {"domain": "judo-schilling-carport.ngrok-free.dev", "authtoken": "tok",
                       "source": "file", "path": ""}

    def test_tunnel_only_flag_is_parsed(self) -> None:
        args = launch_office.parse_args(["8765", "--tunnel-only"])
        self.assertTrue(args.tunnel_only)
        self.assertEqual(args.port, 8765)
        self.assertFalse(launch_office.parse_args(["8765"]).tunnel_only)
        self.assertEqual(Path(args.tunnel_file).name, ".office_bridge.tunnel")

    @unittest.skipIf(os.name == "nt", "fixture is an executable POSIX shebang script")
    def test_opens_fixed_domain_then_cleans_up_when_parent_closes_stdin(self) -> None:
        exe = self.fake_exe("ngrok", [
            'lvl=info msg="started tunnel" url=https://judo-schilling-carport.ngrok-free.dev',
        ])
        with mock.patch.object(launch_office, "find_ngrok", return_value=exe), \
             mock.patch.object(launch_office, "apply_ngrok_authtoken", return_value=True):
            code = launch_office.run_tunnel_only(
                8765, tunnel_file=self.tunnel_file, log_path=self.log,
                config=self.config, stdin=io.BytesIO(b""))   # 부모 앱이 바로 닫은 것과 같다
        self.assertEqual(code, 0)
        self.assertIn("started tunnel", launch_office._read_log(self.log))
        self.assertFalse(self.tunnel_file.exists(),
                         "앱이 끝났는데 터널 파일이 남으면 뭉치가 죽은 주소를 본다")

    @unittest.skipIf(os.name == "nt", "fixture is an executable POSIX shebang script")
    def test_tunnel_file_stays_while_running_then_is_removed(self) -> None:
        # stdin(부모 앱)이 살아 있는 동안에는 주소 파일이 남아 있어야 뭉치·피클 데스크가 읽는다.
        exe = self.fake_exe("ngrok", [
            'lvl=info msg="started tunnel" url=https://judo-schilling-carport.ngrok-free.dev',
        ])
        read_fd, write_fd = os.pipe()
        stdin = os.fdopen(read_fd, "rb", buffering=0)   # 앱이 넘기는 stdin 파이프와 같은 모양
        result: dict = {}

        def worker() -> None:
            result["code"] = launch_office.run_tunnel_only(
                8765, tunnel_file=self.tunnel_file, log_path=self.log,
                config=self.config, stdin=stdin)

        with mock.patch.object(launch_office, "find_ngrok", return_value=exe), \
             mock.patch.object(launch_office, "apply_ngrok_authtoken", return_value=True):
            thread = threading.Thread(target=worker, name="tunnel-only-test")
            thread.start()
            try:
                self.assertTrue(launch_office.wait_until(
                    lambda: self.tunnel_file.is_file(), 15.0, ()),
                    self.tunnel_file)
                self.assertIn("ngrok-free.dev", self.tunnel_file.read_text(encoding="utf-8"))
            finally:
                os.close(write_fd)                       # 앱 종료 → stdin EOF
                thread.join(timeout=20)
                stdin.close()
        self.assertFalse(thread.is_alive())
        self.assertEqual(result.get("code"), 0)
        self.assertFalse(self.tunnel_file.exists(), "앱이 끝나면 죽은 주소가 남지 않아야 한다")

    def test_failure_returns_1_and_leaves_no_tunnel_file(self) -> None:
        with mock.patch.object(launch_office, "find_ngrok", return_value=None), \
             mock.patch.object(launch_office, "find_cloudflared", return_value=None), \
             mock.patch.object(launch_office, "install_cloudflared", return_value=None), \
             mock.patch.object(launch_office, "start_ssh_tunnel",
                               return_value=(None, None, "timeout")):
            code = launch_office.run_tunnel_only(
                8765, tunnel_file=self.tunnel_file, log_path=self.log,
                config={}, stdin=io.BytesIO(b""))
        self.assertEqual(code, 1)
        self.assertFalse(self.tunnel_file.exists())

    @unittest.skipIf(os.name == "nt", "윈도우는 shebang 더미 실행 파일을 못 쓴다 — 위 in-process 시험이 같은 코드를 덮는다")
    def test_process_exits_when_app_closes_stdin(self) -> None:
        # 실제 프로세스로 확인: 앱이 stdin 을 닫으면 런처가 스스로 터널을 정리하고 0 으로 끝난다.
        proc, lines = self._start_tunnel_process()
        try:
            self.assertTrue(self.tunnel_file.is_file())
            proc.stdin.close()                       # 앱 종료와 같은 신호
            self.assertIsNotNone(proc.wait(timeout=20), "앱이 끝나도 런처가 남았습니다")
            self.assertEqual(proc.returncode, 0, "".join(lines[-10:]))
            self.assertFalse(self.tunnel_file.exists())
        finally:
            if proc.poll() is None:
                proc.kill()
            if proc.stdout:
                proc.stdout.close()

    @unittest.skipIf(os.name == "nt", "윈도우는 앱이 taskkill /T 로 정리한다")
    def test_sigterm_stops_the_tunnel_too(self) -> None:
        # 앱이 강제 종료(SIGTERM)되어도 ngrok 이 남지 않아야 한다.
        proc, lines = self._start_tunnel_process()
        try:
            proc.terminate()
            self.assertIsNotNone(proc.wait(timeout=20), "SIGTERM 뒤에도 런처가 남았습니다")
            self.assertEqual(proc.returncode, 0, "".join(lines[-10:]))
            self.assertFalse(self.tunnel_file.exists())
        finally:
            if proc.poll() is None:
                proc.kill()
            for stream in (proc.stdin, proc.stdout):
                try:
                    if stream and not stream.closed:
                        stream.close()
                except OSError:
                    pass

    def _start_tunnel_process(self):
        """앱이 하는 것과 같은 `--tunnel-only` 자식을 띄우고 TUNNEL_OK 까지 기다린다."""
        bin_dir = self.tmp / "bin"
        bin_dir.mkdir(exist_ok=True)
        exe = bin_dir / "ngrok"
        exe.write_text(
            f"#!{sys.executable}\nimport time\n"
            "print('lvl=info msg=\"started tunnel\" "
            "url=https://judo-schilling-carport.ngrok-free.dev', flush=True)\n"
            "time.sleep(60)\n",
            encoding="utf-8")
        exe.chmod(0o755)
        env = dict(os.environ)
        env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
        env["NGROK_DOMAIN"] = "judo-schilling-carport.ngrok-free.dev"
        env.pop("NGROK_AUTHTOKEN", None)
        proc = subprocess.Popen(
            [sys.executable, str(launch_office.SERVER_SCRIPT.parent / "launch_office.py"),
             "8765", "--tunnel-only", "--tunnel-file", str(self.tunnel_file),
             "--tunnel-log", str(self.log)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            env=env, text=True, encoding="utf-8", errors="replace")
        lines: list = []
        threading.Thread(target=lambda: [lines.append(line) for line in proc.stdout],
                         daemon=True).start()
        self.assertTrue(launch_office.wait_until(
            lambda: any("TUNNEL_OK" in line for line in lines), 30.0, (proc,)),
            "터널이 열리지 않았습니다: %s" % "".join(lines[-10:]))
        return proc, lines


# --------------------------------------------------------------------- 설정 저장(서버 쪽)


class NgrokConfigSaveTests(TempDirTest):
    def test_save_writes_private_file(self) -> None:
        result = pc_office_server.save_ngrok_config(self.tmp, "https://Mungchi.ngrok-free.app/", "tok_1")
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["domain"], "mungchi.ngrok-free.app")
        path = self.tmp / pc_office_server.NGROK_FILE_NAME
        self.assertTrue(path.is_file())
        assert_private_file(self, path)
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(data, {"domain": "mungchi.ngrok-free.app", "authtoken": "tok_1"})
        # 응답에는 토큰 값이 그대로 담기지 않는다
        self.assertNotIn("tok_1", json.dumps(result, ensure_ascii=False))

    def test_domain_is_required(self) -> None:
        result = pc_office_server.save_ngrok_config(self.tmp, "", "tok")
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "domain_required")
        self.assertFalse((self.tmp / pc_office_server.NGROK_FILE_NAME).exists())

    def test_blank_token_keeps_previous(self) -> None:
        pc_office_server.save_ngrok_config(self.tmp, "a.ngrok-free.app", "old_token")
        result = pc_office_server.save_ngrok_config(self.tmp, "b.ngrok-free.app", "")
        self.assertTrue(result["ok"], result)
        self.assertTrue(result["kept_existing_token"])
        data = json.loads((self.tmp / pc_office_server.NGROK_FILE_NAME).read_text(encoding="utf-8"))
        self.assertEqual(data["domain"], "b.ngrok-free.app")
        self.assertEqual(data["authtoken"], "old_token")

    def test_multiline_token_is_rejected(self) -> None:
        result = pc_office_server.save_ngrok_config(self.tmp, "a.ngrok-free.app", "tok\ninject")
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "bad_authtoken")

    def test_load_never_returns_token(self) -> None:
        pc_office_server.save_ngrok_config(self.tmp, "a.ngrok-free.app", "secret_token")
        public = pc_office_server.load_ngrok_config(self.tmp)
        self.assertEqual(public["domain"], "a.ngrok-free.app")
        self.assertTrue(public["has_authtoken"])
        self.assertNotIn("secret_token", json.dumps(public, ensure_ascii=False))

    def test_gitignore_covers_config_file(self) -> None:
        text = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn(pc_office_server.NGROK_FILE_NAME, text)
        self.assertIn(pc_office_server.NGROK_FILE_NAME, text.split())


# --------------------------------------------------------------------- HTTP 엔드포인트


class NgrokConfigEndpointTests(TempDirTest):
    def setUp(self) -> None:
        super().setUp()
        self.original_root = pc_office_server.REPO_ROOT
        pc_office_server.REPO_ROOT = self.tmp
        self.server = pc_office_server.OfficeBridgeServer(
            ("127.0.0.1", 0), pc_office_server.BridgeHandler,
            token="test-token-123456", presets={},
            token_file=None, tunnel_file=None, state_file=None,
            save_minutes_enabled=False,
            projects=pc_office_server.ProjectRegistry(None, None),
            inbox_dir=self.tmp / "inbox",
        )
        threading.Thread(target=self.server.serve_forever,
                         kwargs={"poll_interval": 0.1}, daemon=True).start()
        self.port = self.server.server_address[1]

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        pc_office_server.REPO_ROOT = self.original_root
        super().tearDown()

    def post(self, body: dict, headers: dict | None = None):
        data = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/ngrok-config", data=data, method="POST",
            headers={"Content-Type": "application/json",
                     pc_office_server.LOCAL_CLIENT_HEADER: pc_office_server.LOCAL_CLIENT_VALUE,
                     **(headers or {})})
        return urllib.request.urlopen(req, timeout=10)

    def test_local_save_and_read(self) -> None:
        with self.post({"domain": "mungchi.ngrok-free.app", "authtoken": "tok_abc"}) as resp:
            self.assertEqual(resp.status, 201)
            payload = json.loads(resp.read().decode("utf-8"))
        self.assertTrue(payload["ok"], payload)
        self.assertEqual(payload["domain"], "mungchi.ngrok-free.app")
        self.assertNotIn("tok_abc", json.dumps(payload, ensure_ascii=False))
        saved = json.loads((self.tmp / pc_office_server.NGROK_FILE_NAME).read_text(encoding="utf-8"))
        self.assertEqual(saved["authtoken"], "tok_abc")

        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/ngrok-config")
        with urllib.request.urlopen(req, timeout=10) as resp:
            shown = json.loads(resp.read().decode("utf-8"))
        self.assertEqual(shown["domain"], "mungchi.ngrok-free.app")
        self.assertTrue(shown["has_authtoken"])
        self.assertNotIn("tok_abc", json.dumps(shown, ensure_ascii=False))

    def test_bad_domain_is_400(self) -> None:
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.post({"domain": "", "authtoken": "tok"})
        self.assertEqual(ctx.exception.code, 400)

    def test_remote_without_token_is_401(self) -> None:
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.post({"domain": "x.ngrok-free.app"}, {"Host": "office.example.com"})
        self.assertEqual(ctx.exception.code, 401)

    def test_remote_with_token_is_403(self) -> None:
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.post({"domain": "x.ngrok-free.app", "authtoken": "t"},
                      {"Host": "office.example.com",
                       "Authorization": "Bearer test-token-123456"})
        self.assertEqual(ctx.exception.code, 403)
        self.assertFalse((self.tmp / pc_office_server.NGROK_FILE_NAME).exists())

    def test_remote_read_is_403(self) -> None:
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/ngrok-config",
                                     headers={"Host": "office.example.com",
                                              "Authorization": "Bearer test-token-123456"})
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(req, timeout=10)
        self.assertEqual(ctx.exception.code, 403)


class OrphanNgrokTests(unittest.TestCase):
    """P3-S13 — 고아 ngrok 정리 순수 함수."""

    ROWS = [
        {"pid": 10, "ppid": 1, "name": "python.exe", "cmd": r"python C:\repo\scripts\launch_office.py"},
        {"pid": 11, "ppid": 10, "name": "ngrok.exe",
         "cmd": "ngrok http 127.0.0.1:8765 --url=https://a.ngrok-free.app --log=stdout"},   # 살아 있는 브리지 소유
        {"pid": 20, "ppid": 999, "name": "ngrok.exe",
         "cmd": "ngrok http 127.0.0.1:8765 --url=https://a.ngrok-free.app"},                # 부모 죽음
        {"pid": 21, "ppid": 30, "name": "ngrok.exe", "cmd": '"C:\\ngrok.exe" http 8765'},   # 표기 다름
        {"pid": 22, "ppid": 30, "name": "ngrok", "cmd": "ngrok http http://localhost:8765"},
        {"pid": 30, "ppid": 1, "name": "cmd.exe", "cmd": "cmd.exe"},
        {"pid": 40, "ppid": 999, "name": "ngrok.exe", "cmd": "ngrok http 127.0.0.1:8770"},  # 8770
        {"pid": 41, "ppid": 999, "name": "ngrok.exe", "cmd": "ngrok http 18765"},           # 다른 포트
        {"pid": 42, "ppid": 999, "name": "ngrok.exe",
         "cmd": "ngrok http 3000 --url=https://x8765.ngrok-free.app"},                      # 다른 포트·도메인
        {"pid": 50, "ppid": 999, "name": "cloudflared.exe",
         "cmd": "cloudflared tunnel --url http://127.0.0.1:8765"},
        {"pid": 51, "ppid": 999, "name": "tailscaled.exe", "cmd": "tailscaled 8765"},
        {"pid": 52, "ppid": 1, "name": "python.exe", "cmd": "python pc_office_server.py --port 8765"},
        {"pid": "bad", "ppid": 1, "name": "ngrok.exe", "cmd": "ngrok http 8765"},
    ]

    def test_only_orphans_targeting_the_port_are_selected(self):
        self.assertEqual(launch_office.orphan_ngrok_pids(self.ROWS, 8765), [20, 21, 22])

    def test_keep_and_protected_pids_are_never_selected(self):
        self.assertEqual(
            launch_office.orphan_ngrok_pids(self.ROWS, 8765, keep_pids=[20], protected_pids=[30]), [])

    def test_own_children_are_kept_but_dead_launcher_child_is_orphan(self):
        rows = [r for r in self.ROWS if r["pid"] != 10]
        self.assertIn(11, launch_office.orphan_ngrok_pids(rows, 8765))
        self.assertNotIn(11, launch_office.orphan_ngrok_pids(rows, 8765, keep_pids=[11]))

    def test_cleanup_kills_one_orphan_and_logs(self):
        killed = []
        rows = [self.ROWS[0], self.ROWS[1], self.ROWS[2], self.ROWS[6]]
        with mock.patch.object(launch_office, "emit") as emit:
            out = launch_office.cleanup_orphan_ngrok(8765, list_rows=lambda: rows, kill=killed.append)
        self.assertEqual((out, killed), ([20], [20]))
        self.assertEqual(emit.call_count, 1)

    def test_cleanup_never_raises(self):
        def boom():
            raise OSError("no powershell")

        def bad_kill(_pid):
            raise PermissionError("denied")

        with mock.patch.object(launch_office, "emit"):
            self.assertEqual(launch_office.cleanup_orphan_ngrok(8765, list_rows=boom), [])
            self.assertEqual(launch_office.cleanup_orphan_ngrok(
                8765, list_rows=lambda: self.ROWS, kill=bad_kill), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
