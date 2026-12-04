#!/usr/bin/env python3
"""test_office_bridge.py — 브리지 운영 소소한 규칙 테스트(네트워크 불필요).

검사하는 것
  · 고정 토큰(.office_bridge.secret)은 1회만 생성되고, 재실행해도 같은 값을 재사용한다
  · 비밀 파일 권한은 0600 이고, 내용이 짧게 깨져 있으면 새로 만든다
  · 토큰을 직접 주면(--token) 고정 토큰 파일을 쓰지 않는다(load_or_create_secret 만 단위 검사)
  · 그록 CLI 프리셋은 ACP(agent stdio) 로 돌고, 폐기된 --prompt-file 인자를 쓰지 않는다

실행
  python scripts/test_office_bridge.py -v
"""

from __future__ import annotations

import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import local_council  # noqa: E402
import pc_office_server  # noqa: E402
from office_test_support import assert_private_file, use_fixture_commands


class SecretTokenTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="mungchi-secret-test-"))
        self.path = self.tmp / ".office_bridge.secret"

    def tearDown(self) -> None:
        for p in self.tmp.rglob("*"):
            try:
                p.chmod(0o600)
            except OSError:
                pass
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_creates_once_and_reuses(self) -> None:
        first, made = pc_office_server.load_or_create_secret(self.path)
        self.assertTrue(made)
        self.assertGreaterEqual(len(first), 16)
        second, made_again = pc_office_server.load_or_create_secret(self.path)
        self.assertFalse(made_again)
        self.assertEqual(first, second)

    def test_file_is_private(self) -> None:
        pc_office_server.load_or_create_secret(self.path)
        assert_private_file(self, self.path)
        self.assertEqual(self.path.read_text(encoding="utf-8").strip(),
                         pc_office_server.load_or_create_secret(self.path)[0])

    def test_short_or_empty_file_is_regenerated(self) -> None:
        self.path.write_text("short\n", encoding="utf-8")
        token, made = pc_office_server.load_or_create_secret(self.path)
        self.assertTrue(made)
        self.assertNotEqual(token, "short")
        self.assertGreaterEqual(len(token), 16)

    def test_missing_parent_dir_is_created(self) -> None:
        nested = self.tmp / "deep" / "dir" / ".office_bridge.secret"
        token, made = pc_office_server.load_or_create_secret(nested)
        self.assertTrue(made)
        self.assertTrue(nested.is_file())
        self.assertEqual(nested.read_text(encoding="utf-8").strip(), token)


class GrokPresetTests(unittest.TestCase):
    def test_grok_uses_acp_agent_stdio(self) -> None:
        spec = local_council.CLI_PRESETS["grok"]
        cmd = spec["cmd"]
        # -p/--prompt-file 헤드리스는 Windows grok 1.0.100 에서 480초를 넘기도 0자로 멈췄다
        # → 공식 ACP(agent stdio) JSON-RPC 대화로 바뀌었다(프롬프트는 JSON 으로만 간다).
        #  모델·추론 강도는 4.7 high 로 명시 고정, --no-auto-update 는 agent 앞(루트 플래그).
        self.assertEqual(cmd, ["grok", "--no-auto-update", "agent", "--always-approve",
                               "--model", "grok-4.7", "--reasoning-effort", "high",
                               "stdio"])
        self.assertLess(cmd.index("--no-auto-update"), cmd.index("agent"))
        self.assertEqual(spec.get("protocol"), local_council.ACP_STDIO)
        for gone in ("--prompt-file", "{prompt_file}", "-p", "{prompt}", "--output-format"):
            self.assertNotIn(gone, cmd)
        self.assertEqual((spec.get("env") or {}).get("GROK_DISABLE_AUTOUPDATER"), "1")


class HealthGeminiBinaryTests(unittest.TestCase):
    """`/health` 의 clis.gemini 가 실제로 쓰는 바이너리(agy/gemini)를 보여 주는지."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="mungchi-health-"))
        use_fixture_commands(self, self.tmp, ("agy", "gemini", "grok", "claude", "codex"))
        self.old_path = os.environ.get("PATH", "")
        os.environ["PATH"] = f"{self.tmp}{os.pathsep}{self.old_path}"

    def tearDown(self) -> None:
        os.environ["PATH"] = self.old_path
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def fake(self, name: str, version: str) -> None:
        exe = self.tmp / name
        exe.write_text(f"#!{sys.executable}\nprint({version!r})\n", encoding="utf-8")
        exe.chmod(exe.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    def server(self) -> "pc_office_server.OfficeBridgeServer":
        return pc_office_server.OfficeBridgeServer(
            ("127.0.0.1", 0), None, token="test-token",
            presets={key: dict(spec) for key, spec in local_council.CLI_PRESETS.items()},
            token_file=None, tunnel_file=None, state_file=None)

    def test_health_shows_agy_when_available(self) -> None:
        self.fake("agy", "agy 1.5.7")
        self.fake("gemini", "0.21.0")
        srv = self.server()
        try:
            info = srv.cli_status(force=True)["gemini"]
        finally:
            srv.server_close()
        self.assertTrue(info["installed"])
        self.assertEqual(info["binary"], "agy")
        self.assertTrue(info["path"].endswith("agy"))
        self.assertIn("1.5.7", info["version"])
        self.assertFalse(info["using_fallback"])

    def test_health_shows_gemini_fallback(self) -> None:
        self.fake("gemini", "0.21.0")
        srv = self.server()
        try:
            info = srv.cli_status(force=True)["gemini"]
        finally:
            srv.server_close()
        self.assertTrue(info["installed"])
        self.assertEqual(info["binary"], "gemini")
        self.assertTrue(info["using_fallback"])


if __name__ == "__main__":
    unittest.main()
