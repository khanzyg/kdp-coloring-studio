#!/usr/bin/env python3
"""test_local_council.py — 제미나이 `exit 55`(신뢰 폴더) 회귀 테스트.

왜 있나
  scripts/local_council.py 의 gemini 프리셋이 `-p {prompt} ... --skip-trust` 순서라
  윈도우 cmd /c 가 줄바꿈 들어간 프롬프트를 자르면서 **뒤쪽 --skip-trust 인자까지**
  날렸고, 결국 "Gemini CLI is not running in a trusted directory"(exit 55)로 죽었다.
  실제 gemini 없이 더미 실행 파일로 다음을 고정한다.

    · --skip-trust 가 argv 맨 앞에 있고, 프롬프트는 argv 로 가지 않는다
    · 프롬프트는 표준입력으로, 줄바꿈까지 그대로 전달된다
    · GEMINI_CLI_TRUST_WORKSPACE=true 가 실행 환경에 들어간다(사용자 값은 존중)
    · --skip-trust 가 빠진 설정(council.config.json 오버라이드)이어도 환경변수로 막힌다

실행
  python scripts/test_local_council.py -v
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

FAKE_GEMINI = """#!/bin/sh
echo "ARGV:$*"
echo "TRUST:${GEMINI_CLI_TRUST_WORKSPACE:-unset}"
printf 'STDIN:'
cat
"""


@unittest.skipIf(os.name == "nt", "더미 셔틀은 POSIX 셸 스크립트입니다(윈도우 실기는 --check 로)")
class GeminiTrustTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="council-gemini-"))
        exe = self.tmp / "gemini"
        exe.write_text(FAKE_GEMINI, encoding="utf-8")
        exe.chmod(exe.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        self.old_path = os.environ.get("PATH", "")
        self.old_trust = os.environ.pop("GEMINI_CLI_TRUST_WORKSPACE", None)
        os.environ["PATH"] = f"{self.tmp}{os.pathsep}{self.old_path}"

    def tearDown(self):
        os.environ["PATH"] = self.old_path
        os.environ.pop("GEMINI_CLI_TRUST_WORKSPACE", None)
        if self.old_trust is not None:
            os.environ["GEMINI_CLI_TRUST_WORKSPACE"] = self.old_trust

    def preset(self) -> dict:
        return local_council.CLI_PRESETS["gemini"]

    def test_skip_trust_comes_first_and_prompt_is_stdin(self):
        argv = local_council.resolve_argv(self.preset(), "프롬프트 본문", "/tmp/p.md")
        self.assertEqual(argv[1], "--skip-trust", f"--skip-trust 위치가 틀립니다: {argv}")
        self.assertTrue(self.preset().get("prompt_stdin"), "gemini 는 표준입력으로 보내야 합니다")
        self.assertNotIn("프롬프트 본문", " ".join(argv),
                         "프롬프트가 명령줄에 들어가면 cmd /c 가 자를 수 있습니다")

    def test_run_passes_env_and_keeps_newlines(self):
        prompt = "[프로젝트]\nPC 사무실\n\n[안건]\n표지 카피 3안 & 100% 비교"
        res = local_council.run_one("gemini", self.preset(), prompt, "/tmp/p.md", 30,
                                    cwd=self.tmp)
        self.assertEqual(res["status"], "ok", res["error"])
        self.assertIn("ARGV:--skip-trust --output-format text", res["output"])
        self.assertIn("TRUST:true", res["output"])
        # 줄바꿈·&·% 가 그대로 표준입력으로 들어갔는지
        self.assertIn("표지 카피 3안 & 100% 비교", res["output"])
        self.assertIn("PC 사무실", res["output"])

    def test_user_env_value_wins(self):
        os.environ["GEMINI_CLI_TRUST_WORKSPACE"] = "keep-me"
        res = local_council.run_one("gemini", self.preset(), "본문", "/tmp/p.md", 30,
                                    cwd=self.tmp)
        self.assertIn("TRUST:keep-me", res["output"])

    def test_env_var_saves_a_config_override_without_flag(self):
        """council.config.json 이 -p {prompt} 형태로 덮어써도 환경변수 한 겹이 남는다."""
        override = dict(self.preset())
        override["cmd"] = ["gemini", "-p", "{prompt}", "--output-format", "text"]
        override.pop("prompt_stdin", None)
        res = local_council.run_one("gemini", override, "본문", "/tmp/p.md", 30, cwd=self.tmp)
        self.assertEqual(res["status"], "ok", res["error"])
        self.assertIn("TRUST:true", res["output"])


if __name__ == "__main__":
    unittest.main()
