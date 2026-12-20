"""런처의 대리 초안 워커 스위치 — `--no-proxy` 가 실제 기동까지 전달되는지.

`run()` → `_run_office()` 사이에서 인자가 빠지면 start_office.bat 이
`NameError: start_proxy` 로 죽는다(2026-12-05 실제 발생). 그 회귀를 막는다.
"""
from __future__ import annotations

import socket
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import launch_office as L  # noqa: E402


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class LaunchProxySwitchTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory(prefix="launch-proxy-")
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name)
        self.patch = mock.patch.object(L, "REPO_ROOT", self.tmp)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_migration_gate_blocks_manual_launch(self):
        gate = self.tmp / "_work/migration/publish.pending"
        self.assertFalse(L.migration_gate_active(self.tmp))
        gate.parent.mkdir(parents=True)
        gate.touch()
        self.assertTrue(L.migration_gate_active(self.tmp))
        with mock.patch.object(L, "_run_office", return_value=0) as launch, mock.patch.object(L, "emit"):
            self.assertEqual(L.run(free_port(), True, False, False), 0)
        self.assertFalse(launch.call_args.args[1])
        self.assertFalse(launch.call_args.kwargs["start_proxy"])
        with mock.patch.object(L, "run_tunnel_only") as tunnel, mock.patch.object(L, "emit"):
            self.assertEqual(L.main(["--tunnel-only"]), 1)
        tunnel.assert_not_called()

    def test_no_proxy_flag_parses(self) -> None:
        self.assertFalse(L.parse_args([]).no_proxy)
        self.assertTrue(L.parse_args(["--no-proxy"]).no_proxy)

    def test_main_passes_start_proxy_false(self) -> None:
        with mock.patch.object(L, "run", return_value=0) as run:
            L.main(["--no-proxy", "--no-tunnel", "--no-open", "--no-update"])
        kwargs = run.call_args.kwargs
        self.assertFalse(kwargs.get("start_proxy"))
        self.assertEqual(run.call_args.args[0], L.DEFAULT_PORT)

    def test_run_forwards_start_proxy_to_run_office(self) -> None:
        port = free_port()
        for flag in (False, True):
            with mock.patch.object(L, "_run_office", return_value=0) as inner:
                code = L.run(port, False, False, True, auto_update_enabled=False,
                             start_proxy=flag)
            self.assertEqual(code, 0)
            self.assertEqual(inner.call_args.kwargs.get("start_proxy"), flag)

    def test_run_office_accepts_start_proxy_keyword(self) -> None:
        import inspect
        sig = inspect.signature(L._run_office)
        self.assertIn("start_proxy", sig.parameters)
        self.assertTrue(sig.parameters["start_proxy"].default)


if __name__ == "__main__":
    unittest.main()
