"""격리된 임시 저장소에서 셰프 설정 우선순위와 실행 권한을 확인한다."""

import json
import os
import sys
import tempfile
import unittest
from dataclasses import replace
from functools import partial
from pathlib import Path
from unittest.mock import patch

from chef import ChefError, new_attempt_id
from chef.config import ChefConfig
from chef.executor import AttemptRequest, AttemptResult, FakeExecutor, SubprocessExecutor, _spec


class ConfigTests(unittest.TestCase):
    """실제 로컬 설정과 CLI 호출 없이 설정별 결과를 대조한다."""

    def setUp(self):
        """시험마다 빈 저장소를 만들고 기존 셰프 환경변수를 격리한다."""
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ))
        for key in list(os.environ):
            if key.startswith("CHEF_"):
                del os.environ[key]

    def write(self, name, data):
        """시험용 설정 파일을 기록한다."""
        path = self.root / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")

    def test_layers(self):
        """배포본부터 환경변수까지 차례로 덮어써도 다른 하위 항목은 유지한다."""
        self.assertEqual(ChefConfig.load(self.root).get("queue_max"), 50)
        for name, limit in (("scripts/chef.config.json", 10), ("chef.config.json", 20),
                            ("chef.local.json", 30)):
            self.write(name, {"queue_max": limit, "watchdog": {"stall_after_s": limit + 180}})
            cfg = ChefConfig.load(self.root)
            self.assertEqual(cfg.get("queue_max"), limit)
            self.assertEqual(cfg.get("watchdog.stall_after_s"), limit + 180)
        os.environ.update(CHEF_QUEUE_MAX="40", CHEF_WATCHDOG_STALL_AFTER_S="220", CHEF_ENABLED="off")
        cfg = ChefConfig.load(self.root)
        self.assertEqual(cfg.get("queue_max"), 40)
        self.assertEqual(cfg.get("watchdog.stall_after_s"), 220)
        self.assertEqual(cfg.get("watchdog.poll_seconds"), 5)
        self.assertEqual(cfg.get("watchdog.unknown", 999), 999)
        self.assertFalse(cfg.get("enabled"))

    def test_paths_and_public(self):
        """상태 경로를 저장소 기준으로 계산하고 사설 정보와 미지원 값을 제외한다."""
        cfg = ChefConfig.load(self.root)
        self.assertEqual(cfg.state_root(), self.root / "_work/chef")
        self.assertEqual(cfg.project_roots(), [self.root.parent])
        self.write("chef.local.json", {
            "state_dir": "private/state", "hidden_projects": ["private-project"],
            "projects_roots": ["private"], "token": "private-token",
            "agents": {"codex": {"model": "private-model", "env": {"unknown": "private-key"}}},
        })
        with self.assertWarns(UserWarning):
            cfg = ChefConfig.load(self.root)
        self.assertEqual(cfg.state_root(), self.root / "private/state")
        self.assertEqual(cfg.get("agents.codex.model"), "private-model")
        self.assertIsNone(cfg.get("agents.codex.env"))
        self.assertIsNone(cfg.get("token"))
        self.assertNotIn("private", json.dumps(cfg.to_public()))

    def test_state_dir_precedence(self):
        self.write("chef.local.json", {"state_dir": "local"})
        os.environ["CHEF_STATE_DIR"] = "env"
        self.assertEqual(ChefConfig.load(self.root).state_root(), self.root / "env")
        selected = self.root / "selected"
        self.assertEqual(ChefConfig.load(self.root, state_dir=selected).state_root(), selected)
        self.assertEqual(ChefConfig.load(self.root).state_root(), self.root / "env")
        with self.assertRaises(ChefError):
            ChefConfig.load(self.root, state_dir=" ")

    def test_invalid_config(self):
        """잘못된 자료형과 값, 파일 구문 오류, 환경변수 오류를 거부한다."""
        for data in ([], {"enabled": "false"}, {"queue_max": True}, {"watchdog": {"stall_after_s": 0}},
                     {"projects_roots": [" "]}, {"phone_ai": {"options": ["other"]}}, {"agents": []}):
            with self.subTest(data=data), self.assertRaises(ChefError) as caught:
                self.write("chef.config.json", data)
                ChefConfig.load(self.root)
            self.assertEqual(caught.exception.code, "bad_config")
        (self.root / "chef.config.json").write_text("{", encoding="utf-8")
        with self.assertRaises(ChefError) as caught:
            ChefConfig.load(self.root)
        self.assertEqual(caught.exception.code, "bad_config")
        self.write("chef.config.json", {})
        os.environ["CHEF_ENABLED"] = "unknown"
        with self.assertRaises(ChefError) as caught:
            ChefConfig.load(self.root)
        self.assertEqual(caught.exception.code, "bad_config")

    def request(self, write=False):
        """실제 CLI를 실행하지 않고 시험용 시도를 구성한다."""
        return AttemptRequest("job_1", "t1", new_attempt_id("t1", 1), "codex", "", "검토", self.root, 1, write)

    def test_executor_permissions(self):
        """쓰기 금지와 잘못된 권한 설정이 실행 허용으로 바뀌지 않는지 확인한다."""
        load = ChefConfig.load
        dummy = {"cmd": ["dummy"], "prompt_stdin": True}
        with (patch.dict("local_council.CLI_PRESETS", {"codex": dummy}),
              patch.object(ChefConfig, "load", side_effect=partial(load, self.root)),
              patch("local_council.exec_spec") as grant):
            for value in (False, "off", "false", 0, 1, [], None):
                self.write("chef.local.json", {"agents": {"codex": {"exec_permissions": value}}})
                with self.subTest(value=value), self.assertRaises(ChefError) as caught:
                    _spec(self.request(write=True))
                self.assertEqual(caught.exception.code, "write_denied" if value is False else "bad_config")
            self.write("chef.local.json", {"default_agent_order": ["claude"]})
            os.environ["CHEF_AGENTS_CODEX_EXEC_PERMISSIONS"] = "off"
            with self.assertRaises(ChefError) as caught:
                _spec(self.request(write=True))
            self.assertEqual(caught.exception.code, "write_denied")
            self.assertEqual(_spec(self.request())["cmd"], ["dummy"])
            grant.assert_not_called()

    def test_local_subprocess(self):
        """파이썬 대역을 직접 실행해 표준 입출력, 오류 로그, 활동 신호와 종료를 확인한다."""
        script = "import sys; print(sys.stdin.read(), flush=True); print('diagnostic', file=sys.stderr)"
        dummy = {"cmd": [sys.executable, "-I", "-X", "utf8", "-c", script], "prompt_stdin": True}
        req = replace(self.request(), agent="dummy", timeout_s=5)
        cfg = ChefConfig.load(self.root)
        events = []
        with (patch.dict("local_council.CLI_PRESETS", {"dummy": dummy}, clear=True),
              patch.object(ChefConfig, "load", return_value=cfg)):
            result = SubprocessExecutor(cfg.state_root()).run(req, events.append)
        self.assertEqual(result.status, "done", result.error)
        self.assertEqual(result.output, req.prompt)
        self.assertIn("stdout", events)
        self.assertTrue(result.pid and result.started_at and result.ended_at)
        path = Path(result.log_path)
        self.assertEqual(path, cfg.state_root() / "logs" / req.job_id / req.task_id / f"{req.attempt_id}.log")
        log = path.read_text(encoding="utf-8")
        self.assertIn(req.prompt, log)
        self.assertIn("diagnostic", log)

    def test_fake_executor(self):
        """시험 대역은 외부 실행 없이 순서대로 활동과 결과를 돌려준다."""
        req = self.request()
        self.assertRegex(req.attempt_id, r"^att_t1_1_[0-9a-f]{6}$")
        fake = FakeExecutor([{"status": "done", "output": "ok", "activities": ["stdout"]},
                             AttemptResult("quota")])
        events = []
        with patch("subprocess.Popen") as process:
            self.assertEqual(fake.run(req, events.append).output, "ok")
            self.assertEqual(events, ["stdout"])
            self.assertEqual(fake.run(req, events.append).status, "quota")
            process.assert_not_called()


if __name__ == "__main__":
    unittest.main()
