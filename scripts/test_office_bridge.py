#!/usr/bin/env python3
"""test_office_bridge.py — 브리지 운영 소소한 규칙 테스트(네트워크 불필요).

검사하는 것
  · 고정 토큰(.office_bridge.secret)은 1회만 생성되고, 재실행해도 같은 값을 재사용한다
  · 비밀 파일 권한은 0600 이고, 내용이 짧게 깨져 있으면 새로 만든다
  · 토큰을 직접 주면(--token) 고정 토큰 파일을 쓰지 않는다(load_or_create_secret 만 단위 검사)
  · 그록 CLI 프리셋은 TUI hang 을 부르는 --output-format 플래그를 쓰지 않는다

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
        mode = stat.S_IMODE(os.stat(self.path).st_mode)
        self.assertEqual(mode, 0o600, oct(mode))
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
    def test_grok_has_no_output_format_flag(self) -> None:
        cmd = local_council.CLI_PRESETS["grok"]["cmd"]
        self.assertNotIn("--output-format", cmd)
        self.assertIn("-p", cmd)
        self.assertIn("{prompt}", cmd)


if __name__ == "__main__":
    unittest.main()
