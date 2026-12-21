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

import base64
import copy
import hashlib
import http.client
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional
from unittest import mock

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import local_council  # noqa: E402
import office_loop  # noqa: E402
import pc_office_server  # noqa: E402
from office_test_support import assert_private_file, use_fixture_commands
from pc_office_server import KST


@unittest.skipUnless(os.name == "nt", "Windows watchdog")
class WatchdogTests(unittest.TestCase):
    def test_check_only_predicts_probe_strikes_without_changing_them(self):
        script = r"""
$ErrorActionPreference = 'Stop'
function Get-NetTCPConnection { [pscustomobject]@{LocalPort=8765; OwningProcess=10} }
function Invoke-RestMethod($Uri) {
    if ($Uri -like '*/ping' -and $global:fixturePingOK) { return @{ok=$true; service='mungchi-pc-office-bridge'} }
    throw 'fixture timeout'
}
function Stop-Process { throw 'unexpected process stop' }
function Start-Process { throw 'unexpected process launch' }
function Invoke-WebRequest { throw 'unexpected HTTP request' }
$watchdog = $args[0]
$strike = $args[1]
$global:fixturePingOK = $false
& $watchdog -CheckOnly
Set-Content -LiteralPath $strike -Value 1
& $watchdog -CheckOnly
$global:fixturePingOK = $true
& $watchdog -CheckOnly
"""
        # Use a private copy so neither the global scheduled task nor its state is involved.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            scripts = root / "scripts"
            scripts.mkdir()
            (root / "_work").mkdir()
            watchdog = scripts / "bridge_watchdog.ps1"
            source = (SCRIPTS_DIR / watchdog.name).read_text(encoding="utf-8-sig")
            watchdog.write_text(source.replace(r"Global\MungchiBridgeWatchdog", root.name),
                                encoding="utf-8-sig")
            strike = root / "_work" / "bridge_watchdog.probe_strikes"
            runner = root / "check_only.ps1"
            runner.write_text(script, encoding="utf-8-sig")
            result = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                 "-File", str(runner), str(watchdog), str(strike)],
                capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(strike.read_text(encoding="utf-8-sig").strip(), "1")
        rows = result.stdout.splitlines()
        self.assertEqual(len(rows), 3)
        self.assertIn("action=wait for next probe probe_strikes=1", rows[0])
        self.assertIn("action=restart: listening but probe failed repeatedly probe_strikes=2", rows[1])
        self.assertIn("action=bridge alive, tunnel diagnostics unavailable probe_strikes=0", rows[2])

    def test_child_first_plan_preserves_protected_and_orphaned_workers(self):
        # Load only the two planning functions. All process and port data below are fixtures.
        script = r"""
$ErrorActionPreference = 'Stop'
$repo = 'C:\fixture'
$ast = [Management.Automation.Language.Parser]::ParseFile($args[0], [ref]$null, [ref]$null)
foreach ($name in 'Get-ProcessTree','Get-CleanupPlan') {
    $definition = $ast.Find({param($node)
        $node -is [Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq $name
    }, $false)
    . ([scriptblock]::Create($definition.Extent.Text))
}
function Get-Listeners {
    [pscustomobject]@{LocalPort=8770; OwningProcess=30}
}
function FakeProc($id, $parent, $name, $line) {
    [pscustomobject]@{ProcessId=$id; ParentProcessId=$parent; Name=$name; CommandLine=$line; CreationDate=$id}
}
$rows = @(
    FakeProc 10 1 python.exe 'python C:\fixture\scripts\launch_office.py --no-open'
    FakeProc 20 10 python.exe 'python desk_proxy_worker.py'
    FakeProc 25 20 node.exe 'node cli'
    FakeProc 30 10 python.exe 'python revenue'
    FakeProc 40 30 python.exe 'python child'
    FakeProc 50 1 python.exe 'python C:\another\scripts\launch_office.py'
)
function Get-CimInstance { $rows }
$first = Get-CleanupPlan $null
$rows = @($rows | Where-Object ProcessId -ne 10)
$second = Get-CleanupPlan $first
foreach ($plan in $first,$second) {
    $plan.Targets | Where-Object { -not $plan.Protected.ContainsKey([int]$_.ProcessId) } |
        Select-Object -ExpandProperty ProcessId
    'protected=' + (($plan.Protected.Keys | Sort-Object) -join ',')
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            planner = Path(tmp) / "plan_only.ps1"
            planner.write_text(script, encoding="utf-8-sig")
            result = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                 "-File", str(planner), str(SCRIPTS_DIR / "bridge_watchdog.ps1")],
                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(),
                         ["25", "20", "10", "protected=30,40", "25", "20", "protected=30,40"])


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


class StudioStateTests(unittest.TestCase):
    """V2 2단계 '야간 방송국' — 4상태(idle/running/done/blocked)와 ON AIR 집계."""

    T = datetime(2026, 12, 4, 22, 0, 0, tzinfo=KST)

    @staticmethod
    def iso(dt: datetime) -> str:
        return dt.isoformat(timespec="seconds")

    def agent(self, status: str, *, seconds=None, chars: int = 0, error=None) -> dict:
        return {"status": status, "seconds": seconds, "chars": chars, "error": error}

    def job(self, agents: dict, *, status: str = "running", finished_at=None,
            timeout: int = 180, job_id: str = "job_t") -> dict:
        return {"job_id": job_id, "status": status, "agents": agents, "answers": {},
                "timeout": timeout, "finished_at": finished_at, "elapsed": 12.0}

    def studio(self, job, ts=None) -> dict:
        return pc_office_server.build_studio(job, now_ts=ts or self.T.timestamp())

    def counts(self, studio: dict) -> tuple:
        return tuple(studio["counts"][k] for k in pc_office_server.STUDIO_STATES)

    def test_no_job(self) -> None:
        out = self.studio(None)
        self.assertEqual(self.counts(out), (4, 0, 0, 0))
        self.assertFalse(out["on_air"])
        self.assertIsNone(out["job_id"])
        self.assertIsNone(out["blocked_line"])
        self.assertEqual(out["mc_state"], "idle")
        self.assertEqual(set(out["agents"]), set(pc_office_server.AGENT_ORDER))
        for entry in out["agents"].values():
            self.assertEqual(entry["state_label"], "○대기")
            self.assertIsNone(entry["reason"])

    def test_pending_then_running(self) -> None:
        pending = self.studio(self.job({"codex": self.agent("pending")}))
        self.assertEqual(self.counts(pending), (4, 0, 0, 0))
        self.assertFalse(pending["on_air"])
        running = self.studio(self.job({"codex": self.agent("running")}))
        self.assertEqual(self.counts(running), (3, 1, 0, 0))
        self.assertTrue(running["on_air"])
        self.assertEqual(running["agents"]["codex"]["state_label"], "▶작업")
        self.assertIsNone(running["agents"]["claude"]["reason"])

    def test_mixed_live_snapshot(self) -> None:
        job = self.job({
            "codex": self.agent("running"),
            "claude": self.agent("ok", seconds=8.5, chars=230),
            "gemini": self.agent("timeout", seconds=30),
            "grok": self.agent("pending"),
        })
        out = self.studio(job)
        self.assertEqual(self.counts(out), (1, 1, 1, 1))
        self.assertTrue(out["on_air"])
        self.assertEqual(out["agents"]["claude"]["state"], "done")
        self.assertEqual(out["agents"]["claude"]["seconds"], 8.5)
        self.assertEqual(out["agents"]["claude"]["chars"], 230)
        self.assertEqual(out["agents"]["gemini"]["state"], "blocked")
        self.assertEqual(out["agents"]["gemini"]["reason"], "시간 초과 · 30s")
        self.assertEqual(out["blocked_line"], "제미나이 · 시간 초과 · 30s")
        self.assertEqual(out["mc_state"], "running")
        labels = {k: v["state_label"] for k, v in out["agents"].items()}
        self.assertEqual(labels, {"codex": "▶작업", "claude": "✓완료",
                                  "gemini": "!막힘", "grok": "○대기"})

    def test_blocked_reason(self) -> None:
        cases = [
            (self.agent("error", error="모델 응답 파싱 실패\r\n둘째 줄은 버린다"), "모델 응답 파싱 실패"),
            (self.agent("error", error="가" * 100), "가" * 60),
            (self.agent("error", error="error"), "응답 없음"),
            (self.agent("timeout", seconds=0), "시간 초과 · 180s"),
            (self.agent("timeout"), "시간 초과 · 180s"),
            (self.agent("timeout", error="boom\nmore"), "boom"),
        ]
        for info, expected in cases:
            with self.subTest(info=info):
                out = self.studio(self.job({"grok": info}))
                self.assertEqual(out["agents"]["grok"]["state"], "blocked")
                self.assertEqual(out["agents"]["grok"]["reason"], expected)
        # 제한 시간도 초도 없으면 응답 없음
        out = self.studio(self.job({"grok": self.agent("timeout")}, timeout=0))
        self.assertEqual(out["agents"]["grok"]["reason"], "응답 없음")

    def test_absent_vs_missing_participant(self) -> None:
        out = self.studio(self.job({"codex": self.agent("running"), "claude": {}}))
        self.assertEqual(self.counts(out), (2, 1, 0, 1))
        self.assertEqual(out["agents"]["claude"]["state"], "blocked")
        self.assertEqual(out["agents"]["claude"]["reason"], "응답 없음")
        self.assertEqual(out["agents"]["gemini"]["state"], "idle")
        self.assertIsNone(out["agents"]["gemini"]["reason"])

    def test_multiple_blocked_console_order(self) -> None:
        job = self.job({"grok": self.agent("timeout"),
                        "claude": self.agent("error", error="모델 응답 파싱 실패")},
                       status="done", finished_at=self.iso(self.T))
        out = self.studio(job)
        self.assertEqual(self.counts(out), (2, 0, 0, 2))
        self.assertFalse(out["on_air"])
        self.assertEqual(out["mc_state"], "blocked")
        self.assertEqual(out["blocked_line"], "클로드 · 모델 응답 파싱 실패 · 외 1명")

    def test_done_hold_boundary(self) -> None:
        job = self.job({"codex": self.agent("ok", seconds=9, chars=120),
                        "claude": self.agent("error", error="권한 없음")},
                       status="done", finished_at=self.iso(self.T))
        before = self.studio(job, ts=(self.T + timedelta(seconds=119.999)).timestamp())
        self.assertEqual(self.counts(before), (2, 0, 1, 1))
        self.assertEqual(before["job_id"], "job_t")
        for offset in (120, 121):
            out = self.studio(job, ts=(self.T + timedelta(seconds=offset)).timestamp())
            self.assertEqual(self.counts(out), (4, 0, 0, 0))
            self.assertEqual(out["job_id"], "job_t")
            self.assertIsNone(out["blocked_line"])
            self.assertIsNone(out["agents"]["claude"]["reason"])
            self.assertIsNone(out["agents"]["codex"]["seconds"])
            self.assertEqual(out["agents"]["codex"]["chars"], 0)

    def test_new_job_drops_old_results(self) -> None:
        old = self.job({"codex": self.agent("error", error="옛날 오류")},
                       status="done", finished_at=self.iso(self.T), job_id="job_a")
        self.studio(old)
        fresh = self.job({"gemini": self.agent("pending")}, job_id="job_b")
        first = self.studio(fresh)
        second = self.studio(fresh)
        self.assertEqual(first, second)
        self.assertEqual(first["job_id"], "job_b")
        self.assertEqual(self.counts(first), (4, 0, 0, 0))
        self.assertIsNone(first["agents"]["codex"]["reason"])

    def test_input_job_is_not_mutated(self) -> None:
        job = self.job({"codex": self.agent("running"),
                        "claude": self.agent("error", error="권한 없음")})
        snapshot = copy.deepcopy(job)
        self.studio(job)
        self.assertEqual(job, snapshot)

    def test_unknown_status_is_blocked_only_while_running(self) -> None:
        running = self.studio(self.job({"codex": {"status": None}}))
        self.assertEqual(running["agents"]["codex"]["state"], "blocked")
        idle = self.studio(self.job({"codex": {"status": None}}, status="done",
                                    finished_at=self.iso(self.T)))
        self.assertEqual(idle["agents"]["codex"]["state"], "idle")


class JobCancelTests(unittest.TestCase):
    """⏹️ 작업 중단 — 자식 프로세스가 즉시 죽고, 이미 끝난 답변은 남는지 실서버로 확인."""

    # 가짜 CLI — 진짜 4대장 대신 파이썬 한 줄짜리로 '오래 걸리는 작업'과 '금방 끝나는 작업'을 만든다.
    SLOW = "import time; time.sleep(30)"
    FAST = "print('빠른 답변 도착')"

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="mungchi-cancel-test-"))
        python = sys.executable
        self.presets = {
            "codex": {"label": "코덱스", "cmd": [python, "-c", self.SLOW], "timeout": 60},
            "claude": {"label": "클로드", "cmd": [python, "-c", self.FAST], "timeout": 60},
        }
        self.server = pc_office_server.OfficeBridgeServer(
            ("127.0.0.1", 0), pc_office_server.BridgeHandler, token="cancel-test-token",
            presets=self.presets, token_file=None, tunnel_file=None, state_file=None,
            save_minutes_enabled=False,
            projects=pc_office_server.ProjectRegistry(None, None),
            inbox_dir=self.tmp / "inbox")
        self.port = self.server.server_address[1]
        self.httpd = threading.Thread(target=self.server.serve_forever,
                                      kwargs={"poll_interval": 0.05}, daemon=True)
        self.httpd.start()
        self.addCleanup(self._stop)

    def _stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.httpd.join(timeout=5)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _post(self, path: str, body=None):
        headers = {"Authorization": "Bearer cancel-test-token"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        try:
            conn.request("POST", path, body=body, headers=headers)
            response = conn.getresponse()
            raw = response.read().decode("utf-8") or "{}"
            return response.status, json.loads(raw)
        finally:
            conn.close()

    def _start_job(self, keys=("codex", "claude")) -> tuple:
        job = self.server.jobs.create("run", "중단 테스트", list(keys), 60)
        self.assertIsNotNone(job)
        prompts = {key: f"[안건] {key}" for key in keys}
        runner = threading.Thread(target=pc_office_server.run_job,
                                  args=(self.server, job, prompts), daemon=True)
        runner.start()
        self.addCleanup(lambda: runner.join(timeout=5))
        return job, runner

    def _wait_for(self, predicate, seconds: float = 20.0) -> bool:
        deadline = time.time() + seconds
        while time.time() < deadline:
            if predicate():
                return True
            time.sleep(0.05)
        return False

    def test_cancel_kills_running_process_and_keeps_finished_answers(self) -> None:
        job, runner = self._start_job()
        job_id = job["job_id"]

        def ready() -> bool:
            snap = self.server.jobs.snapshot(job_id) or {}
            agents = snap.get("agents", {})
            return (agents.get("claude", {}).get("status") == "ok"
                    and agents.get("codex", {}).get("status") == "running")

        self.assertTrue(self._wait_for(ready), "가짜 CLI 두 개가 예상 상태로 돌지 않았습니다")

        started = time.time()
        status, body = self._post(f"/jobs/{job_id}/cancel")
        elapsed = time.time() - started

        self.assertEqual(status, 200)
        self.assertTrue(body["canceled"])
        self.assertEqual(body["status"], "canceled")
        self.assertLess(elapsed, 10.0, "취소 응답이 너무 늦습니다(프로세스를 죽이지 못했을 수 있음)")

        # 자식 프로세스(sleep 30)가 죽어야 작업 스레드가 10초 안에 끝난다.
        runner.join(timeout=10)
        self.assertFalse(runner.is_alive(), "취소했는데도 실행 스레드가 살아 있습니다(프로세스 미종료)")

        snap = self.server.jobs.snapshot(job_id)
        self.assertEqual(snap["status"], "canceled")
        self.assertTrue(snap.get("canceled"))
        # 끝나 있던 클로드 답변은 그대로 보존
        self.assertEqual(snap["agents"]["claude"]["status"], "ok")
        self.assertIn("빠른 답변 도착", snap["answers"]["claude"])
        # 돌고 있던 코덱스는 사용자 중단으로 정리
        self.assertEqual(snap["agents"]["codex"]["status"], "error")
        self.assertTrue(snap["agents"]["codex"].get("canceled"))
        self.assertIn("사용자 요청으로 중단됨", snap["agents"]["codex"]["error"])
        self.assertIn("사용자 요청으로 중단됨", snap["errors"]["codex"])

        # 중단 직후 ON AIR 램프·작업 상태가 꺼진다.
        live = self.server.live_payload()
        self.assertFalse(live["studio"]["on_air"])
        self.assertEqual(live["studio"]["counts"]["running"], 0)
        self.assertEqual(live["studio"]["agents"]["codex"]["state"], "blocked")
        self.assertIn("사용자 요청으로 중단됨", live["studio"]["agents"]["codex"]["reason"])

    def test_cancel_is_idempotent_and_404_for_unknown_job(self) -> None:
        job, runner = self._start_job()
        job_id = job["job_id"]
        self.assertTrue(self._wait_for(
            lambda: (self.server.jobs.snapshot(job_id) or {}).get("agents", {})
            .get("codex", {}).get("status") == "running"))
        self.assertEqual(self._post(f"/jobs/{job_id}/cancel")[0], 200)
        runner.join(timeout=10)

        status, body = self._post(f"/jobs/{job_id}/cancel")
        self.assertEqual(status, 200, "이미 중단된 작업은 200 + 현재 상태(멱등)여야 합니다")
        self.assertFalse(body["canceled"])
        self.assertTrue(body["already_finished"])
        self.assertEqual(body["status"], "canceled")

        status, body = self._post("/jobs/job_doesnotexist/cancel")
        self.assertEqual(status, 404)
        self.assertEqual(body["error"], "job_not_found")

    def test_local_cancel_alias_uses_running_job(self) -> None:
        job, runner = self._start_job()
        job_id = job["job_id"]
        self.assertTrue(self._wait_for(
            lambda: self.server.jobs.active_id() == job_id))
        # 본문 없이 부르면 지금 돌고 있는 작업을 중단한다(UI 버튼이 쓰는 빠른 경로).
        status, body = self._post("/api/local-cancel")
        self.assertEqual(status, 200)
        self.assertTrue(body["canceled"])
        self.assertEqual(body["job_id"], job_id)
        runner.join(timeout=10)
        self.assertFalse(runner.is_alive())
        self.assertEqual(self.server.jobs.snapshot(job_id)["status"], "canceled")

    def test_cancel_right_after_start_leaves_no_running_agent(self) -> None:
        """프로세스가 뜨기도 전에 중단해도 에이전트가 running 으로 남지 않는다."""
        job = self.server.jobs.create("run", "즉시 중단", ["codex"], 60)
        runner = threading.Thread(target=pc_office_server.run_job,
                                  args=(self.server, job, {"codex": "천천히"}), daemon=True)
        runner.start()
        self.addCleanup(lambda: runner.join(timeout=5))
        status, body = self._post(f"/jobs/{job['job_id']}/cancel")
        self.assertEqual(status, 200)
        self.assertTrue(body["canceled"])
        runner.join(timeout=10)
        self.assertFalse(runner.is_alive())
        snap = self.server.jobs.snapshot(job["job_id"])
        self.assertEqual(snap["status"], "canceled")
        for agent in snap["agents"].values():
            self.assertNotIn(agent["status"], ("running", "pending"), agent)


class OfficeUiContractTests(unittest.TestCase):
    """야간 방송국 화면 계약 — 레이어 슬롯과 V1/V2.1 기능이 파일에서 사라지지 않았는지."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.html = (SCRIPTS_DIR / "pc_office_ui.html").read_text(encoding="utf-8")

    def test_layer_slots_exist(self) -> None:
        for token in ('id="stage"', 'id="onair"', 'id="status-console"', 'id="sc-list"',
                      'id="sc-live"', 'id="studio-sign"', 'class="wall"', 'class="floor"'):
            with self.subTest(token=token):
                self.assertIn(token, self.html)

    def test_console_binds_four_states(self) -> None:
        self.assertIn("const SC_LABEL = {idle:'○대기', running:'▶작업', done:'✓완료', blocked:'!막힘'}",
                      self.html)
        self.assertIn("function renderStudio(studio)", self.html)
        self.assertIn("const studio = d.studio || null;", self.html)
        self.assertIn("studio.mc_state", self.html)

    def test_five_silhouettes_are_separate(self) -> None:
        start = self.html.index("function charSVG(key)")
        end = self.html.index("const BOOTH_POS", start)
        body = self.html[start:end]
        for key in ("codex", "claude", "gemini", "grok", "mungchi"):
            with self.subTest(key=key):
                self.assertIn(f"      {key}: `", body)
        self.assertIn('class="sil', body)

    def test_v1_v21_features_are_preserved(self) -> None:
        # 프로젝트 선택 · 참고자료 미리보기 · 이미지 첨부 · 🔄 업데이트 · 토큰 · 회의록/답장 · 채팅
        for token in ('id="proj-btn"', 'id="proj-list"', 'id="ctx-card"', 'id="attach-input"',
                      'id="attach-strip"', 'id="self-update"', 'id="token-val"',
                      'id="copy-minutes"', 'id="chat-log"', 'id="send"', 'id="pane-answers"'):
            with self.subTest(token=token):
                self.assertIn(token, self.html)
        self.assertIn("MAX_ATTACH", self.html)

    def test_reduced_motion_and_live_region(self) -> None:
        self.assertIn("prefers-reduced-motion:reduce", self.html)
        self.assertIn('role="status" aria-live="polite"', self.html)

    def test_theme_switcher_and_org_command(self) -> None:
        """V2 3단계 — 테마 전환 필과 AI 조직도(org-command) 무대 계약."""
        # 헤더의 테마 전환 필 + localStorage 키
        for token in ('id="theme-switch"', 'data-theme-target="night-studio"',
                      'data-theme-target="org-command"', 'mungchi_office_theme'):
            with self.subTest(token=token):
                self.assertIn(token, self.html)
        # 조직도 무대 슬롯 — KPI · 허브 · 노드 · 연결선 · 티커
        for token in ('id="org-stage"', 'class="og-kpi"', 'id="og-kpis"', 'id="og-links"',
                      'id="og-hub"', 'id="og-nodes"', 'id="og-mission-fill"',
                      'id="og-tick-list"', 'id="og-ring-fg"'):
            with self.subTest(token=token):
                self.assertIn(token, self.html)
        # 테마는 #app 의 클래스/data-theme 만 바꾸고, 조직도는 /api/live 값으로만 칠한다.
        self.assertIn("app.classList.toggle('theme-org', name === 'org-command')", self.html)
        self.assertIn("localStorage.setItem(THEME_KEY, name)", self.html)
        self.assertIn("function renderOrg(d)", self.html)
        self.assertIn("renderOrg(d);", self.html)
        self.assertIn("const counts = (studio && studio.counts)", self.html)
        self.assertIn("studio.mc_state", self.html)
        # 두 테마 모두 같은 폴링·패널·첨부·업데이트를 쓴다(구조는 그대로).
        for token in ('id="panel"', 'id="chat-log"', 'id="attach-input"', 'id="self-update"'):
            with self.subTest(token=token):
                self.assertIn(token, self.html)

    def test_job_card_list_is_bounded_and_scrolls(self) -> None:
        """Codex P2 — 작업 카드가 여러 장 쌓이거나 결과를 펼쳐도 목록 높이를 묶어
        응답 영역(.pane)과 입력창(.chat)을 패널 밖으로 밀어내지 못하게 한다."""
        start = self.html.index(".job-cards{")
        rule = self.html[start:self.html.index("}", start)]
        self.assertIn("max-height:", rule)
        self.assertIn("overflow-y:auto", rule)
        # 카드 안에서 펼친 결과도 자기 높이 안에서만 스크롤한다.
        body_start = self.html.index(".jc-body{")
        body_rule = self.html[body_start:self.html.index("}", body_start)]
        self.assertIn("max-height:", body_rule)
        self.assertIn("overflow:auto", body_rule)

    def test_cancel_button_contract(self) -> None:
        """⏹️ 작업 중단 — CONTROL PANEL 버튼과 POST /jobs/<id>/cancel 호출 계약."""
        for token in ('id="cancel-job"', '⏹️ 작업 중단', 'function cancelJob()',
                      'function updateCancelButton(', "'/cancel'", 'class="danger"'):
            with self.subTest(token=token):
                self.assertIn(token, self.html)
        # 실행 중일 때만 보이고, 누르면 확인(confirm) 없이 바로 호출한다.
        self.assertNotIn("confirm(", self.html)

    def test_four_captain_autonomous_themes(self) -> None:
        """4대장이 스스로 설계한 테마와 상단 드롭다운 계약."""
        self.assertIn('id="theme-btn"', self.html)
        self.assertIn('id="theme-menu"', self.html)
        for target in ('night-studio', 'org-command', 'codex', 'claude', 'gemini', 'grok'):
            with self.subTest(target=target):
                self.assertIn(f'data-theme-target="{target}"', self.html)
        # 테마마다 자기 스코프(data-office-theme)와 무대를 갖는다.
        registry = re.search(r"const THEME_IDS = \[([^\]]+)\]", self.html)
        self.assertIsNotNone(registry)
        theme_ids = re.findall(r"'([^']+)'", registry[1])
        for key in ('codex', 'claude', 'gemini', 'grok', 'nano-studio', 'abyss-lumen', 'silk-loom'):
            self.assertIn(key, theme_ids)
        for key in ('codex', 'claude', 'gemini', 'grok'):
            with self.subTest(key=key):
                self.assertIn(f'data-theme-stage="{key}"', self.html)
                self.assertIn(f'#app[data-office-theme="{key}"]', self.html)
                self.assertIn(f"'{key}': {{brand:", self.html)
        # 슬롯 렌더러·훅 계약
        for token in ('function themeModel(d)', 'function fillThemeSlots(root, m)',
                      'function renderThemeStage(d)', "window['renderTheme_'+id]"):
            with self.subTest(token=token):
                self.assertIn(token, self.html)
        # 무대는 /api/live 값으로만 채운다 — 슬롯 계약이 살아 있어야 한다.
        for token in ('data-slot="topic"', 'data-count="running"', 'data-feed', 'data-meter'):
            with self.subTest(token=token):
                self.assertIn(token, self.html)
        # 상단 바 정돈 — 터널·토큰은 ⚙️ 팝오버로 내려간다.
        self.assertIn('id="conn-btn"', self.html)
        self.assertIn('id="conn-pop"', self.html)
        self.assertIn('id="tunnel-url"', self.html)
        self.assertIn('id="token-val"', self.html)
        # 외부 리소스(폰트·이미지) 없이 CSS·인라인 SVG 로만 그린다.
        self.assertNotIn('url(http', self.html)
        self.assertNotIn('@import', self.html)

    def test_nano_studio_theme(self) -> None:
        """2026-12-09 — 7번째 테마 'nano-studio' 등록·슬롯·인라인 아트 계약."""
        for token in (
            'data-theme-target="nano-studio"',
            'data-theme-stage="nano-studio"',
            "'nano-studio': {brand:",
            '#app[data-office-theme="nano-studio"]',
            'data-agent="codex"',
            'data-agent="claude"',
            'data-agent="gemini"',
            'data-agent="grok"',
            'data-agent="mungchi"',
            'data:image/jpeg;base64,',
        ):
            with self.subTest(token=token):
                self.assertIn(token, self.html)
        menu_items = re.findall(r'role="menuitemradio" data-theme-target="([^"]+)"', self.html)
        self.assertIn(f'THEME <i>{len(menu_items)}</i>', self.html)
        self.assertNotIn('url(http', self.html)
        self.assertNotIn('@import', self.html)


    def test_abyss_lumen_theme(self) -> None:
        """2026-12-10 — 8번째 테마 'abyss-lumen'(Stitch 시안 · 심해 발광 관제소) 등록·슬롯·모션 계약."""
        for token in (
            'data-theme-target="abyss-lumen"',
            'data-theme-stage="abyss-lumen"',
            "'abyss-lumen': {brand:",
            '#app[data-office-theme="abyss-lumen"]',
            "window['initTheme_' + NS]",
            "window['renderTheme_' + NS]",
            'ab-abyss', 'ab-water', 'ab-pod', 'ab-card', 'ab-mc', 'ab-log',
            'ab-sonar', 'ab-surface', 'ab-reef', 'ab-gauge', 'ab-mote', 'ab-bub',
            'data-slot="topic"', 'data-count="running"', 'data-meter', 'data-feed',
        ):
            with self.subTest(token=token):
                self.assertIn(token, self.html)
        # 5인 전원이 무대에 등장한다(포드 4 + 뭉치 MC 콘솔).
        for agent in ('codex', 'claude', 'gemini', 'grok', 'mungchi'):
            with self.subTest(agent=agent):
                self.assertIn(f'data-agent="{agent}"', self.html)
        # 살아 숨 쉬는 모션 — 상태별(작동/완료/막힘) 연출과 저감 모션 대응이 있어야 한다.
        for anim in ('ab-sonar', 'ab-jelly', 'ab-kelp', 'ab-whale', 'ab-scanline', 'ab-burst'):
            with self.subTest(anim=anim):
                self.assertIn('@keyframes ' + anim, self.html)
        self.assertIn('#app[data-office-theme="abyss-lumen"] .ab-root.ab-busy', self.html)
        self.assertIn('#app[data-office-theme="abyss-lumen"] .ab-root.ab-alert', self.html)
        self.assertIn("#app[data-office-theme=\"abyss-lumen\"] .ab-needle,\n    #app[data-office-theme=\"abyss-lumen\"] .ab-g-bars i::after,", self.html)
        self.assertNotIn('url(http', self.html)
        self.assertNotIn('@import', self.html)


class ProgressStoreTests(unittest.TestCase):
    def setUp(self):
        self.store = pc_office_server.JobStore()
        self.job = self.store.create("run", "회의", ["codex", "claude"], 30)
        self.jid = self.job["job_id"]

    def test_progress_coalesces_per_agent_and_preserves_state_events(self):
        with mock.patch.object(time, "monotonic", return_value=10.0) as clock:
            self.store.mark_running(self.jid, "codex")
            self.assertTrue(self.store.note_progress(self.jid, "codex", "a", 1, "stdout"))
            self.assertTrue(self.store.note_progress(self.jid, "claude", "c", 1, "text_delta"))
            clock.return_value = 10.25
            self.assertFalse(self.store.note_progress(self.jid, "codex", "ab", 2, "stdout"))
            snap = self.store.snapshot(self.jid)
            agent = snap["agents"]["codex"]
            self.assertEqual(agent["progress"], {"chars": 2, "elapsed_ms": 250, "step": "stdout"})
            self.assertEqual((agent["stream_tail"], agent["bps"]), ("ab", 8.0))
            self.assertEqual([e["tail"] for e in snap["events"] if e["type"] == "agent.progress"], ["a", "c"])
            for i in range(1, 100):
                clock.return_value = 10.0 + i * 0.5
                self.assertTrue(self.store.note_progress(self.jid, "codex", "한" * 201, 201, "stdout"))
        snap = self.store.snapshot(self.jid)
        self.assertEqual([e["type"] for e in snap["events"]],
                         ["job.started", "agent.changed", "agent.progress", "agent.progress"])
        event = snap["events"][-1]
        self.assertEqual(set(event), {"id", "type", "agent", "at", "chars", "elapsed_ms", "step", "tail"})
        self.assertRegex(event["id"], rf"^{self.jid}:{snap['rev']}:\d+$")
        self.assertEqual(datetime.fromisoformat(event["at"]).utcoffset(), timedelta(hours=9))
        self.assertEqual(event["tail"], "한" * 200)
        self.assertEqual(snap["agents"]["codex"]["stream_tail"], "한" * 180)

    def test_progress_never_evicts_lifecycle_history(self):
        self.store.note_progress(self.jid, "codex", "a", 1, "stdout")
        with self.store._lock:
            for _ in range(20):
                self.store._event_locked(self.job, "agent.changed", agent="claude", status="running")
        self.assertNotIn("agent.progress", [e["type"] for e in self.store.snapshot(self.jid)["events"]])
        with self.store._lock:
            while len(self.job["events"]) < pc_office_server.MAX_JOB_EVENTS:
                self.store._event_locked(self.job, "agent.changed", agent="claude", status="running")
        before = self.store.snapshot(self.jid)["events"]
        self.assertFalse(self.store.note_progress(self.jid, "claude", "b", 1, "text_delta"))
        self.assertEqual(self.store.snapshot(self.jid)["events"], before)

    def test_terminal_and_canceling_jobs_reject_progress_without_writes(self):
        for terminal in ("canceling", "canceled", "done"):
            with self.subTest(terminal=terminal):
                if terminal == "canceling":
                    self.job["canceled_at"] = time.time()
                elif terminal == "canceled":
                    self.store.cancel(self.jid)
                else:
                    self.job = self.store.create("run", "완료", ["codex"], 30)
                    self.jid = self.job["job_id"]
                    self.store.finish_job(self.jid)
                rev = self.store.snapshot(self.jid)["rev"]
                with mock.patch.object(self.store, "_save_job_locked") as save:
                    self.assertFalse(self.store.note_progress(self.jid, "codex", "late", 4, "stdout"))
                    save.assert_not_called()
                self.assertEqual(self.store.snapshot(self.jid)["rev"], rev)

    def test_mask_clips_then_redacts_paths_credentials_and_email(self):
        sample = (r"C:\Users\example\notes.txt /home/example/file sk-example-key "
                  "Bearer example.abc me@example.org token=example&public=yes")
        self.assertEqual(pc_office_server.mask_tail(sample), "… … *** *** *** ***&public=yes")
        quoted = r'open "C:\Users\Example Person\private file.txt" then go'
        self.assertEqual(pc_office_server.mask_tail(quoted), "open … then go")
        self.assertEqual(pc_office_server.mask_tail(sample + "한" * 200), "한" * 200)


class LoopProgressRedactionTests(unittest.TestCase):
    def test_turn_tails_are_redacted_in_all_progress_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            server = pc_office_server.OfficeBridgeServer(
                ("127.0.0.1", 0), None, token="bridge-fixture", presets={},
                token_file=None, tunnel_file=None, state_file=None, inbox_dir=root)
            self.addCleanup(server.server_close)
            participants = ["codex", "claude"]
            loop = office_loop.validate({"topic": "fixture", "participants": participants,
                                         "max_rounds": 6}, 200, server.token)
            job = server.jobs.create("loop", loop.topic, participants, 120)
            artifacts = root / "turns"
            job["artifacts"] = str(artifacts)

            private = r"Bearer unrelated-provider-secret person@example.org C:\Users\fixture\notes.txt"
            lines = [json.dumps({"event": "turn_end", "speaker": speaker, "round": 1,
                                 "turn": turn, "status": status, "summary": private + " " + "가" * 200})
                     for turn, (speaker, status) in enumerate(zip(participants, ("ok", "error")), 1)]
            # An interrupted runner emits turns but leaves no final transcript or result.
            proc = mock.Mock(stdout=io.BytesIO("\n".join(lines).encode()), pid=12345)
            proc.poll.return_value = proc.wait.return_value = 1
            with mock.patch.object(office_loop.subprocess, "Popen", return_value=proc):
                office_loop.run(server, job, loop)

            snap = server.jobs.snapshot(job["job_id"])
            events = [e["tail"] for e in snap["events"] if e["type"] == "agent.progress"]
            timeline = [e["text"] for e in server.timeline_tail()]
            partial = [json.loads(line)["tail"] for line in
                       (artifacts / "turns.partial.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(events), 2)
            self.assertEqual(timeline, events)
            self.assertEqual(partial, events)
            for turn, (speaker, tail) in enumerate(zip(participants, events), 1):
                with self.subTest(speaker=speaker):
                    self.assertTrue(tail.startswith(f"[R1 {turn}/12] {office_loop.NAMES[speaker]} · *** *** … "))
                    for sensitive in private.split():
                        self.assertNotIn(sensitive, tail)
                    self.assertEqual(snap["agents"][speaker]["stream_tail"], tail)
            self.assertEqual(snap["answers"]["codex"], events[0])
            self.assertEqual(snap["errors"]["claude"], events[1])
            self.assertEqual(snap["agents"]["claude"]["error"], events[1])


class LivePayloadStudioTests(unittest.TestCase):
    """실서버 /api/live 가 studio 블록을 함께 내려주는지(하위 호환 포함)."""

    def test_live_payload_includes_studio(self) -> None:
        srv = pc_office_server.OfficeBridgeServer(
            ("127.0.0.1", 0), None, token="test-token",
            presets={key: dict(spec) for key, spec in local_council.CLI_PRESETS.items()},
            token_file=None, tunnel_file=None, state_file=None)
        try:
            payload = srv.live_payload()
        finally:
            srv.server_close()
        self.assertIn("studio", payload)
        studio = payload["studio"]
        self.assertFalse(studio["on_air"])
        self.assertEqual(studio["counts"], {"idle": 4, "running": 0, "done": 0, "blocked": 0})
        self.assertEqual(set(studio["agents"]), set(pc_office_server.AGENT_ORDER))
        self.assertIn("agents", payload)          # V1/V2.1 경로 유지
        self.assertIn("done_hold_seconds", payload)

    def test_exec_job_without_project_shows_in_default_project_live(self) -> None:
        """project_id 없이 만든 /exec 단건 지시도 기본 프로젝트 화면 목록에 실린다."""
        srv = pc_office_server.OfficeBridgeServer(
            ("127.0.0.1", 0), None, token="test-token",
            presets={key: dict(spec) for key, spec in local_council.CLI_PRESETS.items()},
            token_file=None, tunnel_file=None, state_file=None)
        try:
            created = srv.jobs.create("exec", "단건 지시 회귀", ["codex"], 60)
            default_id = srv.projects.default_id()
            payload = srv.live_payload(default_id)
            other = srv.jobs.list_recent(20, "no-such-project")
        finally:
            srv.server_close()
        self.assertTrue(default_id)
        row = next(j for j in payload["jobs"] if j["job_id"] == created["job_id"])
        self.assertEqual(row["kind"], "exec")
        self.assertEqual(row["status"], "running")
        self.assertIsInstance(row["elapsed"], float)
        self.assertEqual(row["agent_names"], ["코덱스"])
        self.assertEqual(payload["job"]["job_id"], created["job_id"])   # 상세·중지 대상에도 잡힌다
        self.assertEqual(other, [])                                    # 다른 프로젝트에는 섞이지 않는다


class CorsHeaderTests(unittest.TestCase):
    """CORS 계약(PR-A) — 와일드카드 * 대신 '허용 출처에만 에코'.

    브라우저(https://khanzyg.github.io 피클 데스크 단톡방·로컬 대시보드)에서 직접 부를 수 있게
    허용 출처에는 CORS 헤더가 실리고, 모르는 출처에는 실리지 않는다."""

    ORIGIN = "https://khanzyg.github.io"

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="mungchi-cors-test-"))
        self.server = pc_office_server.OfficeBridgeServer(
            ("127.0.0.1", 0), pc_office_server.BridgeHandler, token="cors-test-token",
            presets={key: dict(spec) for key, spec in local_council.CLI_PRESETS.items()},
            token_file=None, tunnel_file=None, state_file=None,
            projects=pc_office_server.ProjectRegistry(None, None),
            inbox_dir=self.tmp / "inbox")
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()
        self.addCleanup(self._stop)

    def _stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _request(self, method: str, path: str, headers: Optional[dict] = None, body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.request(method, path, body=body, headers=headers or {})
            response = conn.getresponse()
            response.read()
            return response
        finally:
            conn.close()

    def _assert_cors_headers(self, response, origin: str = ORIGIN) -> None:
        self.assertEqual(response.getheader("Access-Control-Allow-Origin"), origin)
        self.assertIn("Origin", response.getheader("Vary") or "")
        methods = response.getheader("Access-Control-Allow-Methods") or ""
        for method in ("GET", "POST", "OPTIONS"):
            self.assertIn(method, [part.strip() for part in methods.split(",")])
        allowed = [part.strip().lower()
                   for part in (response.getheader("Access-Control-Allow-Headers") or "").split(",")]
        for header in ("authorization", "content-type", "ngrok-skip-browser-warning",
                       "x-office-client"):
            self.assertIn(header, allowed)
        self.assertEqual(response.getheader("Access-Control-Max-Age"), "86400")

    def test_options_health_preflight(self) -> None:
        response = self._request("OPTIONS", "/health", {
            "Origin": self.ORIGIN,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization,content-type,ngrok-skip-browser-warning",
        })
        self.assertEqual(response.status, 204)
        self._assert_cors_headers(response)
        self.assertIn("OPTIONS", response.getheader("Allow") or "")

    def test_options_exec_preflight(self) -> None:
        response = self._request("OPTIONS", "/exec", {
            "Origin": self.ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type",
        })
        self.assertEqual(response.status, 204)
        self._assert_cors_headers(response)

    def test_local_origin_is_allowed(self) -> None:
        # PC 로컬 대시보드(http://127.0.0.1:<포트>)도 같은 방식으로 에코된다.
        origin = f"http://127.0.0.1:{self.port}"
        response = self._request("GET", "/health", {"Origin": origin})
        self.assertEqual(response.status, 200)
        self._assert_cors_headers(response, origin)

    def test_get_health(self) -> None:
        response = self._request("GET", "/health", {"Origin": self.ORIGIN})
        self.assertEqual(response.status, 200)
        self._assert_cors_headers(response)
        self.assertEqual(response.getheader("Content-Type"), "application/json; charset=utf-8")

    def test_authorized_api_gets_cors_headers(self) -> None:
        # 터널 주소로 들어온 외부 요청에도 Bearer 토큰으로 통과하고 CORS 헤더가 실린다.
        response = self._request("GET", "/api/live",
                                 {"Host": "bridge.example.com", "Origin": self.ORIGIN,
                                  "Authorization": "Bearer cors-test-token"})
        self.assertEqual(response.status, 200)
        self._assert_cors_headers(response)

    def test_unauthorized_api_keeps_cors_headers(self) -> None:
        # 토큰이 없어도 CORS 헤더가 있어야 브라우저가 'Failed to fetch' 대신 401 을 보여 준다.
        response = self._request("GET", "/api/live",
                                 {"Host": "bridge.example.com", "Origin": self.ORIGIN})
        self.assertEqual(response.status, 401)
        self._assert_cors_headers(response)

    def test_dashboard_html_and_favicon(self) -> None:
        page = self._request("GET", "/", {"Origin": self.ORIGIN})
        self.assertEqual(page.status, 200)
        self._assert_cors_headers(page)
        favicon = self._request("GET", "/favicon.ico", {"Origin": self.ORIGIN})
        self.assertEqual(favicon.status, 204)
        self._assert_cors_headers(favicon)

    def test_unknown_origin_gets_no_cors_headers(self) -> None:
        response = self._request("OPTIONS", "/run", {
            "Origin": "https://evil.example",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        })
        self.assertEqual(response.status, 403)
        self.assertIsNone(response.getheader("Access-Control-Allow-Origin"))


class SecurityGateTests(unittest.TestCase):
    """PR-A 보안 게이트 — 악성 웹페이지가 로컬 브리지를 부르는 경로를 막고, 잡은 0건이어야 한다.

    · 모르는 Origin → 403 origin_not_allowed (+ CORS 헤더 없음)
    · Origin 없는 폼(text/plain) POST → 415 unsupported_media_type
    · 로컬 POST 에 클라이언트 헤더 없음 → 403 local_client_header_required
    · 정상 로컬 UI(헤더 + JSON) → 202
    · 거부된 요청은 잡을 하나도 만들지 않는다(스폰 0회) — 가장 중요한 회귀 조건.
    """

    TOKEN = "gate-test-token"

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="mungchi-gate-test-"))
        self.spawned = self.tmp / "spawned.txt"
        python = sys.executable
        self.presets = {
            "codex": {"label": "코덱스", "cmd": [
                python, "-c",
                f"open(r'{self.spawned}','a').write('x')\nprint('ok')"],
                "timeout": 20},
        }
        self.server = pc_office_server.OfficeBridgeServer(
            ("127.0.0.1", 0), pc_office_server.BridgeHandler, token=self.TOKEN,
            presets=self.presets, token_file=None, tunnel_file=None, state_file=None,
            save_minutes_enabled=False,
            projects=pc_office_server.ProjectRegistry(None, pc_office_server.REPO_ROOT),
            inbox_dir=self.tmp / "inbox")
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()
        self.addCleanup(self._stop)

    def _stop(self) -> None:
        self.server.drain_jobs(timeout=3)
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _post(self, path: str, body, headers: dict, host: str = None):
        head = {"Host": host or f"127.0.0.1:{self.port}"}
        head.update(headers)
        if body is not None and not isinstance(body, (bytes, str)):
            body = json.dumps(body)
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.request("POST", path, body=body, headers=head)
            response = conn.getresponse()
            raw = response.read().decode("utf-8") or "{}"
            try:
                payload = json.loads(raw)
            except ValueError:
                payload = {}
            return response.status, payload, response
        finally:
            conn.close()

    def _assert_no_job(self) -> None:
        self.assertEqual(self.server.jobs.stats()["total"], 0, "거부됐는데 잡이 만들어졌습니다")
        self.assertEqual(self.server.jobs.list_recent(50), [])
        deadline = time.time() + 1.0
        while time.time() < deadline and self.spawned.exists():
            time.sleep(0.05)
        self.assertFalse(self.spawned.exists(), "거부됐는데 자식 CLI 가 실행됐습니다")

    TOPIC = {"topic": "보안 게이트 시험", "agents": ["codex"], "timeout": 20}

    def test_evil_origin_is_rejected(self) -> None:
        status, body, response = self._post("/run", self.TOPIC, {
            "Origin": "https://evil.example", "Content-Type": "application/json",
            "X-Office-Client": pc_office_server.LOCAL_CLIENT_VALUE})
        self.assertEqual(status, 403, body)
        self.assertEqual(body.get("error"), "origin_not_allowed")
        self.assertIsNone(response.getheader("Access-Control-Allow-Origin"))
        self._assert_no_job()

    def test_null_origin_is_rejected(self) -> None:
        # file:// 페이지·샌드박스 iframe 은 Origin: null 로 온다.
        status, body, _ = self._post("/run", self.TOPIC, {
            "Origin": "null", "Content-Type": "application/json",
            "X-Office-Client": pc_office_server.LOCAL_CLIENT_VALUE})
        self.assertEqual(status, 403, body)
        self.assertEqual(body.get("error"), "origin_not_allowed")
        self._assert_no_job()

    def test_form_post_without_origin_is_rejected(self) -> None:
        # <form> 전송은 preflight 없이 도착한다 — Origin 이 없어도 JSON 타입을 요구해 막는다.
        status, body, _ = self._post("/run", "topic=evil", {
            "Content-Type": "text/plain",
            "X-Office-Client": pc_office_server.LOCAL_CLIENT_VALUE})
        self.assertEqual(status, 415, body)
        self.assertEqual(body.get("error"), "unsupported_media_type")
        self._assert_no_job()

    def test_local_post_needs_client_header(self) -> None:
        status, body, _ = self._post("/run", self.TOPIC, {"Content-Type": "application/json"})
        self.assertEqual(status, 403, body)
        self.assertEqual(body.get("error"), "local_client_header_required")
        self._assert_no_job()

    def _public_get(self, path):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            conn.request("GET", path, headers={"Host": "bridge.example.com"})
            response = conn.getresponse()
            self.assertEqual(response.status, 200)
            return json.load(response)
        finally:
            conn.close()

    def test_public_ping_skips_diagnostics(self):
        with mock.patch.object(self.server, "cli_status") as cli, \
                mock.patch.object(self.server, "tunnel_health") as tunnel, \
                mock.patch.object(self.server, "live_payload") as live:
            payload = self._public_get("/ping")
        self.assertEqual(set(payload), {"ok", "service", "version", "pid", "uptime_seconds", "time_kst"})
        self.assertEqual(payload["pid"], os.getpid())
        self.assertTrue(payload["ok"])
        cli.assert_not_called()
        tunnel.assert_not_called()
        live.assert_not_called()

    def test_public_lite_health_reads_empty_and_expired_cache(self):
        cached = {"codex": {"installed": True}}
        with mock.patch.object(local_council, "probe_cli") as probe:
            self.assertEqual(self._public_get("/health?lite=1")["clis"], {})
            self.server._health_cache = (0, cached)
            lite = self._public_get("/health?lite=1")
            probe.assert_not_called()
            self.server._health_cache = (time.time(), cached)
            full = self._public_get("/health")
        self.assertTrue(lite.pop("lite"))
        self.assertEqual(set(lite), set(full))
        self.assertEqual(lite["clis"], cached)
        for field in ("clis", "installed_list", "missing_list", "installed"):
            self.assertEqual(lite[field], full[field])
        self.assertIn("bridge", lite)
        self.assertIn("tunnel", lite)

    def test_shutdown_rejects_remote_and_tokenless_local(self):
        with mock.patch.object(self.server, "drain_jobs") as drain:
            status, body, _ = self._post("/api/shutdown", None, {
                "Authorization": f"Bearer {self.TOKEN}", "X-Forwarded-For": "192.0.2.1"})
            self.assertEqual((status, body["error"]), (403, "local_only"))
            status, body, _ = self._post("/api/shutdown", None, {
                "X-Office-Client": pc_office_server.LOCAL_CLIENT_VALUE})
            self.assertEqual((status, body["error"]), (401, "unauthorized"))
            drain.assert_not_called()

    def test_shutdown_acknowledges_before_drain_and_stops_once(self):
        job = self.server.jobs.create("exec", "drain test", ["codex"], 60)
        drain_jobs = self.server.drain_jobs
        entered, release = threading.Event(), threading.Event()

        def slow_drain():
            entered.set()
            release.wait(5)
            return drain_jobs()

        with mock.patch.object(self.server, "drain_jobs", side_effect=slow_drain) as drain:
            try:
                for _ in range(2):
                    status, body, _ = self._post("/api/shutdown", None, {
                        "Authorization": f"Bearer {self.TOKEN}"})
                    self.assertEqual((status, body["state"]), (202, "draining"))
                self.assertTrue(entered.wait(1))
                self.assertTrue(self.thread.is_alive())
            finally:
                release.set()
            self.thread.join(2)
            self.assertFalse(self.thread.is_alive())
            drain.assert_called_once_with()
            self.assertTrue(self.server.jobs.snapshot(job["job_id"])["interrupted"])

    def test_local_get_needs_no_client_header(self) -> None:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.request("GET", "/health")
            self.assertEqual(conn.getresponse().status, 200)
        finally:
            conn.close()

    def test_local_ui_post_with_header_is_accepted(self) -> None:
        status, body, _ = self._post("/run", self.TOPIC, {
            "Content-Type": "application/json",
            "X-Office-Client": pc_office_server.LOCAL_CLIENT_VALUE})
        self.assertEqual(status, 202, body)
        self.assertTrue(body.get("ok"))
        self.assertEqual(self.server.jobs.stats()["total"], 1)
        job_id = body["job_id"]
        deadline = time.time() + 15
        while time.time() < deadline:
            snap = self.server.jobs.snapshot(job_id) or {}
            if snap.get("status") != "running":
                break
            if snap.get("outcome"):
                break
            time.sleep(0.1)
        snap = self.server.jobs.snapshot(job_id)
        self.assertIsNotNone(snap)
        self.assertEqual(snap["schema_version"], pc_office_server.SCHEMA_VERSION)
        self.assertIn(snap["phase"], ("running", "finished"))
        self.assertIn(snap["outcome"], (None, "success", "partial", "failed"))
        self.assertTrue(snap["events"])
        self.assertEqual(snap["events"][0]["type"], "job.started")

    def test_bearer_token_from_tunnel_needs_no_client_header(self) -> None:
        # 피클 데스크(ngrok 경유)는 Origin + Bearer 토큰으로 부른다 — 헤더 규칙과 무관하게 통과해야 한다.
        status, body, _ = self._post("/run", self.TOPIC, {
            "Host": "bridge.example.com", "Origin": "https://khanzyg.github.io",
            "Authorization": f"Bearer {self.TOKEN}", "Content-Type": "application/json"})
        self.assertEqual(status, 202, body)
        self.server.jobs.cancel(body["job_id"])

    def test_remote_allowed_origin_cannot_use_local_exemption(self) -> None:
        """허용 출처(khanzyg.github.io) 페이지가 127.0.0.1 을 불러도 로컬 면제를 받으면 안 된다.

        피어 IP 는 루프백이지만 브라우저 출처가 원격이면 Bearer 토큰이 필수다(제미나이 검수 지적).
        """
        status, body, _ = self._post("/run", self.TOPIC, {
            "Origin": "https://khanzyg.github.io", "Content-Type": "application/json",
            "X-Office-Client": pc_office_server.LOCAL_CLIENT_VALUE})
        self.assertEqual(status, 401, body)
        self.assertEqual(body.get("error"), "unauthorized")
        self._assert_no_job()

    def test_remote_allowed_origin_with_bearer_is_accepted(self) -> None:
        status, body, _ = self._post("/run", self.TOPIC, {
            "Origin": "https://khanzyg.github.io", "Content-Type": "application/json",
            "Authorization": f"Bearer {self.TOKEN}"})
        self.assertEqual(status, 202, body)
        self.server.jobs.cancel(body["job_id"])

    def test_exec_requires_json_content_type(self) -> None:
        status, body, _ = self._post("/exec", "agent=codex", {
            "Content-Type": "application/x-www-form-urlencoded",
            "X-Office-Client": pc_office_server.LOCAL_CLIENT_VALUE})
        self.assertEqual(status, 415, body)
        self._assert_no_job()


class DeskRelayConfigTests(unittest.TestCase):
    """POST/GET /api/desk-relay-config — 피클 데스크 대리 초안 릴레이 설정(PC 로컬 전용)."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="mungchi-desk-relay-"))
        self.patch = mock.patch.object(pc_office_server, "REPO_ROOT", self.tmp)
        self.patch.start()
        self.server = pc_office_server.OfficeBridgeServer(
            ("127.0.0.1", 0), pc_office_server.BridgeHandler, token="relay-test-token",
            presets={}, token_file=None, tunnel_file=None, state_file=None,
            save_minutes_enabled=False,
            projects=pc_office_server.ProjectRegistry(None, None),
            inbox_dir=self.tmp / "inbox")
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()
        self.addCleanup(self._stop)

    def _stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.patch.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _call(self, method: str, path: str, body=None, host: str = "127.0.0.1"):
        headers = {"Host": host, "Authorization": "Bearer relay-test-token"}
        raw = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            raw = json.dumps(body)
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.request(method, path, body=raw, headers=headers)
            response = conn.getresponse()
            payload = json.loads(response.read().decode("utf-8") or "{}")
            return response.status, payload
        finally:
            conn.close()

    def test_saves_masked_and_loads(self) -> None:
        url = "https://script.google.com/macros/s/AAA/exec"
        status, saved = self._call("POST", "/api/desk-relay-config",
                                   {"relay_url": url, "relay_key": "test-relay-key-1234"})
        self.assertEqual(status, 201, saved)
        self.assertTrue(saved.get("ok"))
        self.assertEqual(saved.get("relay_url"), url)
        self.assertNotIn("test-relay-key-1234", json.dumps(saved, ensure_ascii=False))
        conf = self.tmp / ".office_desk_relay.json"
        self.assertTrue(conf.is_file())
        data = json.loads(conf.read_text(encoding="utf-8"))
        self.assertEqual(data["relay_key"], "test-relay-key-1234")

        status, got = self._call("GET", "/api/desk-relay-config")
        self.assertEqual(status, 200, got)
        self.assertEqual(got.get("relay_url"), url)
        self.assertTrue(got.get("enabled"))
        self.assertNotIn("test-relay-key-1234", json.dumps(got, ensure_ascii=False))
        self.assertIn("relay_key_masked", got)

    def test_rejects_missing_key(self) -> None:
        status, out = self._call("POST", "/api/desk-relay-config",
                                 {"relay_url": "https://script.google.com/macros/s/AAA/exec"})
        self.assertEqual((status, out.get("error")), (400, "relay_key_required"))
        self.assertFalse((self.tmp / ".office_desk_relay.json").exists())

    def test_rejects_bad_url(self) -> None:
        status, out = self._call("POST", "/api/desk-relay-config", {"relay_url": "nope"})
        self.assertEqual(status, 400, out)
        self.assertEqual(out.get("error"), "relay_url_required")

    def test_tunnel_requests_cannot_write(self) -> None:
        status, out = self._call("POST", "/api/desk-relay-config",
                                 {"relay_url": "https://script.google.com/macros/s/B/exec"},
                                 host="bridge.example.com")
        self.assertEqual(status, 403, out)
        self.assertEqual(out.get("error"), "local_only")
        self.assertFalse((self.tmp / ".office_desk_relay.json").exists())


class ExecPermissionBridgeTest(unittest.TestCase):
    """`/exec`(실행 위임)만 도구 권한을 받는지 — 실제 HTTP·실제 자식 프로세스로 확인.

    브리지의 `/exec` 는 형들이 파일을 고치고 `node`(Playwright)를 돌려야 하는 경로다.
    반면 회의(`/run`)는 네 명이 같은 폴더를 동시에 고치지 않도록 읽기전용 그대로여야 한다.
    여기서는 가짜 CLI 가 **자기 argv 를 파일로 남기게** 해서 두 경로를 구분한다.
    """

    LOG_SCRIPT = ("import json, pathlib, sys\n"
                  "pathlib.Path(sys.argv[1]).write_text(json.dumps(sys.argv[2:], ensure_ascii=False))\n"
                  "pathlib.Path(sys.argv[1] + '.stdin').write_text(sys.stdin.read(), encoding='utf-8')\n"
                  "print('argv 기록 완료')\n")

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="mungchi-exec-test-"))
        python = sys.executable
        self.presets = {
            "codex": {"label": "코덱스", "timeout": 60, "prompt_stdin": True,
                      "cmd": [python, "-c", self.LOG_SCRIPT, str(self.tmp / "codex.json"),
                              "--sandbox", "read-only", "-"]},
            "claude": {"label": "클로드", "timeout": 60, "prompt_stdin": True,
                       "cmd": [python, "-c", self.LOG_SCRIPT, str(self.tmp / "claude.json"),
                               "--output-format", "text"]},
        }
        self.server = pc_office_server.OfficeBridgeServer(
            ("127.0.0.1", 0), pc_office_server.BridgeHandler, token="exec-test-token",
            presets=self.presets, token_file=None, tunnel_file=None, state_file=self.tmp / "state.json",
            save_minutes_enabled=False,
            projects=pc_office_server.ProjectRegistry(None, self.tmp),
            inbox_dir=self.tmp / "inbox",
            callers_file=self.tmp / "callers.json")
        self.port = self.server.server_address[1]
        self.httpd = threading.Thread(target=self.server.serve_forever,
                                      kwargs={"poll_interval": 0.05}, daemon=True)
        self.httpd.start()
        self.addCleanup(self._stop)

    def _stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.httpd.join(timeout=5)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _post(self, path: str, payload: dict) -> tuple:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = {"Authorization": "Bearer exec-test-token",
                   "Content-Type": "application/json; charset=utf-8"}
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        try:
            conn.request("POST", path, body=body, headers=headers)
            response = conn.getresponse()
            return response.status, json.loads(response.read().decode("utf-8") or "{}")
        finally:
            conn.close()

    def _approved_post(self, path: str, payload: dict) -> tuple:
        status, response = self._post(path, payload)
        self.assertEqual((status, response.get("error")), (403, "manual_approval_required"))
        pc_office_server.office_approvals.decide(
            self.server.approval_db, response["approval"]["id"], "approve",
            principal="yongmin", verifier=lambda _: True)
        return self._post(path, payload)

    def _wait_done(self, job_id: str, seconds: float = 20.0) -> dict:
        deadline = time.time() + seconds
        while time.time() < deadline:
            snap = self.server.jobs.snapshot(job_id) or {}
            if snap.get("status") in ("done", "failed", "canceled"):
                return snap
            time.sleep(0.05)
        self.fail("작업이 시간 안에 끝나지 않았다: %s" % job_id)

    def _live(self, query="", headers=None):
        if "rev=" in query and "boot_id=" not in query:
            query += "&boot_id=" + self.server.boot_id
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        req_headers = {"Authorization": "Bearer exec-test-token"}
        if headers:
            req_headers.update(headers)
        path = "/api/live?" + query if query else "/api/live"
        try:
            conn.request("GET", path, headers=req_headers)
            response = conn.getresponse()
            self.assertEqual(response.status, 200)
            return json.loads(response.read())
        finally:
            conn.close()

    def test_rev_delta_project_pin_and_hold_expiry(self):
        jobs = self.server.jobs
        one = jobs.create("exec", "first", ["codex"], 30, project_id="one")
        jid = one["job_id"]
        jobs.note_progress(jid, "codex", "a", 1, "stdout")
        jobs.finish_job(jid)
        rev = jobs.snapshot(jid)["rev"]
        two = jobs.create("run", "other", ["claude"], 30, project_id="two")
        full = self._live(f"project_id=one&rev={rev - 1}")
        self.assertEqual(full["job"]["job_id"], jid)
        self.assertEqual(full["agents"]["codex"]["stream_tail"], "a")
        self.assertEqual(full["studio"]["progress"]["codex"]["chars"], 1)
        self.assertEqual(full["agents"]["claude"]["step"], "")
        self.assertIsNone(full["agents"]["claude"]["bps"])
        self.assertNotIn("claude", full["studio"]["progress"])
        for scope in (f"job_id={jid}", "project_id=one"):
            rev = self._live(scope)["rev"]
            query = f"{scope}&rev={rev}"
            delta = self._live(query)
            self.assertEqual(set(delta), {"ok", "rev", "phase", "unchanged", "clock", "now",
                                          "agents_as_of", "jobs_as_of", "snapshot_at", "boot_id",
                                          "stale_after_seconds", "stale", "state_changed_at"})
            self.assertEqual(delta["agents_as_of"], delta["jobs_as_of"])
            self.assertTrue(delta["unchanged"])
            self.assertEqual((delta["rev"], delta["phase"]), (rev, "finished"))
        with mock.patch.object(time, "time", return_value=one["finished_at"] + pc_office_server.DONE_HOLD_SECONDS + 1):
            self.assertEqual(self._live(f"job_id={jid}&rev={rev}")["phase"], "idle")
        wrong_pin = self._live(f"job_id={two['job_id']}&project_id=one&rev={rev}")
        self.assertNotIn("unchanged", wrong_pin)
        self.assertEqual(wrong_pin["job"]["job_id"], jid)
        self.assertEqual([j["job_id"] for j in wrong_pin["jobs"]], [jid])
        self.assertEqual(self._live(f"rev={two['rev']}")["phase"], "running")

    def test_live_rev_is_integer_and_only_moves_forward_when_basis_changes(self):
        jobs = self.server.jobs
        jobs.create("exec", "first", ["codex"], 30, project_id="one")
        first = self._live("project_id=one")["rev"]
        self.assertIs(type(first), int)
        self.assertTrue(self._live(f"project_id=one&rev={first}")["unchanged"])
        # 같은 rev(1)로 시작하는 새 작업이 최신이 돼도 rev는 겹치지 않고 오른다.
        jobs.create("exec", "second", ["codex"], 30, project_id="one")
        second = self._live(f"project_id=one&rev={first}")
        self.assertNotIn("unchanged", second)
        self.assertEqual(second["rev"], first + 1)
        # 보드 seq만 바뀌어도 오른다.
        stats = dict(self.server.board.stats())
        stats["seq"] = int(stats.get("seq") or 0) + 1
        with mock.patch.object(self.server.board, "stats", return_value=stats):
            third = self._live(f"project_id=one&rev={second['rev']}")
            self.assertNotIn("unchanged", third)
            self.assertEqual(third["rev"], second["rev"] + 1)
            self.assertTrue(self._live(f"project_id=one&rev={third['rev']}")["unchanged"])
        # 숫자가 아닌 옛 문자열 토큰은 전체 응답을 받는다.
        self.assertNotIn("unchanged", self._live("project_id=one&rev=1-abcdef0123456789"))

    def test_live_rev_stable_across_remote_polling_and_bumps_on_real_changes(self):
        """원격 호출자 폴링으로 calls·last_action이 바뀌어도 rev는 고정이고, 실제 변화에만 오른다."""
        remote = {"Host": "bridge.example.com"}
        first = self._live("", headers=remote)
        r1 = first["rev"]
        self.assertNotIn("unchanged", first)
        # 같은 상태에서 연속 폴링: note_seen으로 calls가 증가해도 두 번째는 unchanged=True, rev 동일.
        second = self._live(f"rev={r1}", headers=remote)
        self.assertTrue(second.get("unchanged"))
        self.assertEqual(second["rev"], r1)
        # 다른 요청으로 calls가 바뀐 뒤 다시 폴링해도 rev는 오르지 않는다.
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.request("GET", "/api/whoami",
                         headers={"Authorization": "Bearer exec-test-token", **remote})
            resp = conn.getresponse()
            resp.read()
            self.assertEqual(resp.status, 200)
        finally:
            conn.close()
        third = self._live(f"rev={r1}", headers=remote)
        self.assertTrue(third.get("unchanged"))
        self.assertEqual(third["rev"], r1)
        mungchi = next(c for c in self.server.callers.roster() if c["id"] == "mungchi")
        self.assertGreaterEqual(mungchi["calls"], 4)

        # 보드 seq가 바뀌면 rev가 +1 된다.
        self.server.board.create_topic("rev 변경 확인", "본문", None)
        after_board = self._live(f"rev={r1}", headers=remote)
        self.assertNotIn("unchanged", after_board)
        self.assertEqual(after_board["rev"], r1 + 1)
        again = self._live(f"rev={after_board['rev']}", headers=remote)
        self.assertTrue(again.get("unchanged"))
        self.assertEqual(again["rev"], r1 + 1)

        # 게스트 등록·상태 변화(registered -> online -> disabled)에만 rev가 오른다.
        token, err = self.server.callers.add("guest1", "게스트1", "", "read")
        self.assertEqual(err, "")
        self.assertTrue(token)
        after_add = self._live(f"rev={after_board['rev']}", headers=remote)
        self.assertNotIn("unchanged", after_add)
        self.assertEqual(after_add["rev"], after_board["rev"] + 1)

        # 게스트 첫 접속(registered -> online)은 rev를 올리고, 이후 last_action/calls 변화는 올리지 않는다.
        for path in ("/api/whoami", "/api/board"):
            conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
            try:
                conn.request("GET", path, headers={"Authorization": f"Bearer {token}", **remote})
                resp = conn.getresponse()
                resp.read()
                self.assertEqual(resp.status, 200)
            finally:
                conn.close()
            if path == "/api/whoami":
                after_online = self._live(f"rev={after_add['rev']}", headers=remote)
                self.assertNotIn("unchanged", after_online)
                self.assertEqual(after_online["rev"], after_add["rev"] + 1)
            else:
                after_action = self._live(f"rev={after_online['rev']}", headers=remote)
                self.assertTrue(after_action.get("unchanged"))
                self.assertEqual(after_action["rev"], after_online["rev"])

        self.assertEqual(self.server.callers.update("guest1", enabled=False), "")
        after_disable = self._live(f"rev={after_online['rev']}", headers=remote)
        self.assertNotIn("unchanged", after_disable)
        self.assertEqual(after_disable["rev"], after_online["rev"] + 1)

        # 새 작업 생성·상태 변화가 일어나면 rev가 오른다.
        job = self.server.jobs.create("exec", "rev 작업", ["codex"], 30)
        after_job = self._live(f"rev={after_disable['rev']}", headers=remote)
        self.assertNotIn("unchanged", after_job)
        self.assertGreater(after_job["rev"], after_disable["rev"])
        self.server.jobs.finish_job(job["job_id"])
        after_finish = self._live(f"rev={after_job['rev']}", headers=remote)
        self.assertNotIn("unchanged", after_finish)
        self.assertGreater(after_finish["rev"], after_job["rev"])

    def test_live_progress_before_process_exits_for_both_routes(self):
        gate = self.tmp / "continue"
        script = ("import pathlib,sys,time\n"
                  "print('part sk-example', flush=True)\n"
                  "gate = pathlib.Path(sys.argv[1])\n"
                  "while not gate.exists(): time.sleep(0.02)\n"
                  "print('end')\n")
        self.server.presets["codex"] = {"label": "코덱스", "cmd": [sys.executable, "-c", script, str(gate)]}
        for route, payload in (("/exec", {"agent": "codex", "prompt": "progress"}),
                               ("/run", {"agents": ["codex"], "topic": "progress"})):
            with self.subTest(route=route):
                gate.unlink(missing_ok=True)
                status, body = self._post(route, payload)
                self.assertEqual(status, 202, body)
                jid = body["job_id"]
                try:
                    end = time.monotonic() + 5
                    while True:
                        full = self._live("job_id=" + jid)
                        if full["studio"]["progress"] or time.monotonic() >= end:
                            break
                        time.sleep(0.02)
                    self.assertEqual(full["phase"], "running")
                    self.assertEqual(full["agents"]["codex"]["stream_tail"], "part ***\n")
                    self.assertEqual(full["studio"]["progress"]["codex"]["chars"], len("part sk-example\n"))
                finally:
                    gate.touch()
                self.assertEqual(self._wait_done(jid)["answers"]["codex"], "part sk-example\nend")

    def _argv_log(self, name: str) -> list:
        path = self.tmp / f"{name}.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []

    def _stdin_log(self, name: str) -> str:
        path = self.tmp / f"{name}.json.stdin"
        return path.read_text(encoding="utf-8") if path.is_file() else ""

    def test_exec_http_opens_codex_and_claude(self) -> None:
        status, body = self._post("/exec", {"agent": "codex", "prompt": "파일 고쳐줘"})
        self.assertEqual(status, 202, body)
        self.assertEqual(body.get("permissions"), "exec")
        self.assertIn("--sandbox danger-full-access", body.get("exec_flags") or [])
        self._wait_done(body["job_id"])
        self.assertEqual(self._argv_log("codex"), ["--sandbox", "danger-full-access", "-"],
                         "/exec 에서는 코덱스가 파일을 쓸 수 있어야 합니다")
        prompt = self._stdin_log("codex")
        self.assertIn("[실행 모드]", prompt,
                      "실행 위임에는 '설명만 하지 말고 실행하라'는 안내가 붙어야 합니다")
        self.assertIn("필요한 직원을 자동 배정합니다", prompt)
        self.assertIn("허용된 후보 중 상위 등급", prompt)
        self.assertIn("서브에이전트", prompt)

        status, body = self._approved_post("/exec", {"agent": "claude", "prompt": "node 로 올려줘"})
        self.assertEqual(status, 202, body)
        self._wait_done(body["job_id"])
        self.assertEqual(self._argv_log("claude"),
                         ["--output-format", "text", "--dangerously-skip-permissions"])

    def test_meeting_job_keeps_read_only(self) -> None:
        job = self.server.jobs.create("run", "읽기전용 확인", ["codex", "claude"], 60)
        self.assertIsNotNone(job)
        runner = threading.Thread(
            target=pc_office_server.run_job,
            args=(self.server, job, {"codex": "[안건] 확인", "claude": "[안건] 확인"}),
            daemon=True)
        runner.start()
        self.addCleanup(lambda: runner.join(timeout=5))
        self._wait_done(job["job_id"])
        self.assertEqual(self._argv_log("codex"), ["--sandbox", "read-only", "-"],
                         "회의는 예전처럼 읽기전용이어야 합니다")
        self.assertEqual(self._argv_log("claude"), ["--output-format", "text"],
                         "회의에는 승인무시 플래그가 붙으면 안 됩니다")
        self.assertNotIn("[실행 모드]", self._stdin_log("codex"))

    def test_exec_notice_keeps_orchestration_principle(self) -> None:
        notice = pc_office_server.EXEC_NOTICE
        self.assertIn("[실행 모드]", notice)
        self.assertIn("실제로 실행하고", notice,
                      "설명만 하지 말고 실행하라는 지시는 그대로 있어야 합니다")
        self.assertIn("간부(최상위 모델)는 판단·설계·최종 검수", notice)
        self.assertIn("별도 고용 승인이나 용민 님의 회신을 기다리지 말고", notice)
        self.assertIn("1~2줄 단순 확인은 직접", notice)
        self.assertIn("기존 도구 승인, 인증, 쓰기 권한", notice)

    def test_meeting_header_keeps_orchestration_rule(self) -> None:
        prompt = pc_office_server.build_council_prompt("읽기전용 확인")
        self.assertIn("지휘자(간부)와 직원(서브에이전트) 분리", prompt,
                      "회의 머리말의 12-05 오케스트레이션 원칙은 그대로여야 합니다")
        self.assertNotIn("[실행 모드]", prompt)

    def test_http_council_routes_keep_read_only_delegation(self) -> None:
        for route in "/run", "/api/local-run":
            with self.subTest(route=route):
                status, body = self._post(route, {"topic": "구성 검토", "agents": ["codex"]})
                self.assertEqual(status, 202, body)
                self.assertEqual(body["permissions"], "read-only")
                self._wait_done(body["job_id"])
                self.assertIn("직원을 자동 배정", self._stdin_log("codex"))
                self.assertIn("읽기 전용이 보장되는 도구만", self._stdin_log("codex"))
                self.assertNotIn("gemini-nano-banana-3", self._stdin_log("codex"))
                self.assertIn("read-only", self._argv_log("codex"))

    def test_gemini_image_route_binds_models_without_changing_general_jobs(self) -> None:
        preset = {**local_council.CLI_PRESETS["gemini"], "model_id": "gemini-4-carbon-high",
                  "cmd": ["agy", "--model", "gemini-4-carbon-high", "--effort", "high"]}
        self.server.presets["gemini"] = preset
        success = {"status": "ok", "output": "제작은 확인되지 않았습니다", "error": "", "seconds": 0.01}
        with mock.patch.object(local_council, "run_cli", side_effect=lambda *_a, **_kw: dict(success)) as cli:
            status, body = self._post("/exec", {
                "agent": "gemini", "prompt": "'Nano Banana 3' 정책 문장만 교정"})
            self.assertEqual(status, 202, body)
            text_result = self._wait_done(body["job_id"])
            self.assertNotIn("task_kind", text_result)
            self.assertEqual(cli.call_args.args[1]["model_id"], "gemini-4-carbon-high")

            image_request = {"agent": "gemini", "task_kind": "image", "prompt": "이미지 제작",
                             "request_key": "image-fixture"}
            status, body = self._approved_post("/exec", image_request)
            self.assertEqual(status, 202, body)
            self.assertEqual(body["task_kind"], "image")
            image_result = self._wait_done(body["job_id"])
            self.assertEqual(image_result["task_kind"], "image")
            self.assertEqual(image_result["outcome"], "failed")
            self.assertIn("영수증과 결과 파일", image_result["errors"]["gemini"])
            spec, prompt = cli.call_args.args[1:3]
            self.assertEqual(spec["cmd"][spec["cmd"].index("--model") + 1], "gemini-4-neon-high")
            self.assertEqual(spec["cmd"][spec["cmd"].index("--effort") + 1], "high")
            self.assertNotIn("fallback", spec)
            self.assertIn("gemini-nano-banana-3", prompt)
            self.assertIn("제공자 메타데이터로 확인한 뒤에만", prompt)
            self.assertIn(str(SCRIPTS_DIR / "office_generate_image.py"), prompt)
            self.assertEqual(image_result["agents"]["gemini"]["model"]["image_requested"],
                             "gemini-nano-banana-3")
            self.assertFalse(image_result["agents"]["gemini"]["model"]["image_verified"])
            self.assertEqual(preset["model_id"], "gemini-4-carbon-high")
            status, retry = self._post("/exec", image_request)
            self.assertEqual((status, retry["job_id"], retry["task_kind"]),
                             (200, body["job_id"], "image"))
            self.assertTrue(retry["replayed"])
            status, conflict = self._post("/exec", {**image_request, "task_kind": ""})
            self.assertEqual((status, conflict["error"]), (409, "idempotency_conflict"))
            self.assertEqual(cli.call_count, 2)

    def test_gemini_image_result_requires_current_receipt_matching_artifact(self) -> None:
        self.server.presets["gemini"] = local_council.CLI_PRESETS["gemini"]
        image = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVQIHWP4z8DwHwAFgAI/ScLttAAAAABJRU5ErkJggg==")
        target = self.tmp / "art.png"
        receipt_dirs = []

        def run_cli(_key, _spec, prompt, *_args, **_kwargs):
            receipt_dir = Path(re.findall(r'--receipt-dir "([^"\n]+)"', prompt)[-1])
            receipt_dirs.append(receipt_dir)
            target.write_bytes(image)
            data = {"output": str(target), "model": "gemini-nano-banana-3", "mime_type": "image/png",
                    "bytes": len(image), "sha256": hashlib.sha256(image).hexdigest()}
            (receipt_dir / "office-image-valid.json").write_text(json.dumps(data), encoding="utf-8")
            bad = {**data, "sha256": "a" * 64}
            (receipt_dir / "office-image-invalid.json").write_text(json.dumps(bad), encoding="utf-8")
            impostor = b"not an image"
            invalid_path = self.tmp / "invalid.png"
            invalid_path.write_bytes(impostor)
            wrong_type = {**data, "output": str(invalid_path), "bytes": len(impostor),
                          "sha256": hashlib.sha256(impostor).hexdigest()}
            (receipt_dir / "office-image-wrong-type.json").write_text(json.dumps(wrong_type), encoding="utf-8")
            return {"status": "ok", "output": "도구 완료", "error": "", "seconds": 0.01}

        with mock.patch.object(local_council, "run_cli", side_effect=run_cli), \
                mock.patch.object(pc_office_server, "REPO_ROOT", self.tmp):
            status, body = self._approved_post("/exec", {
                "agent": "gemini", "task_kind": "image", "prompt": "이미지 제작"})
            self.assertEqual(status, 202, body)
            result = self._wait_done(body["job_id"])
            model = result["agents"]["gemini"]["model"]
            self.assertEqual(result["outcome"], "success")
            self.assertTrue(model["image_verified"])
            self.assertEqual([row["path"] for row in model["image_artifacts"]], ["art.png"])
            self.assertFalse(receipt_dirs[0].exists())

    def test_exec_policy_tier_resolver_uses_highest_allowed_candidate(self) -> None:
        eligible = [{"model": "routine", "effort": "low", "tier": "fast"},
                    {"model": "preferred", "effort": "high", "tier": "high"},
                    {"model": "also-eligible", "effort": "high", "tier": "high"}]
        result = subprocess.run([sys.executable, "-B", "-X", "utf8",
                                 str(SCRIPTS_DIR / "office_job_policy.py"), "--resolve-tier"],
                                input=json.dumps(eligible), capture_output=True, text=True,
                                encoding="utf-8", check=True, timeout=10)
        self.assertEqual(json.loads(result.stdout), eligible[1])

    def test_gemini_image_rejection_does_not_retry_on_default_model(self) -> None:
        self.server.presets["gemini"] = local_council.CLI_PRESETS["gemini"]
        result = {"status": "error", "output": "", "error": "unknown model", "seconds": 0.01}
        with mock.patch.object(local_council, "run_cli", return_value=result) as cli:
            status, body = self._approved_post("/exec", {
                "agent": "gemini", "task_kind": "image", "prompt": "이미지 제작"})
            self.assertEqual(status, 202, body)
            result = self._wait_done(body["job_id"])["agents"]["gemini"]
            cli.assert_called_once()
            self.assertEqual(result["status"], "error")
            self.assertFalse(result["model"]["applied"])
            self.assertIn("unknown model", result["error"])

    def test_gemini_image_route_requires_supported_execution(self) -> None:
        self.server.presets["gemini"] = {"cmd": ["gemini"]}
        status, result = self._post("/exec", {"agent": "gemini", "task_kind": "image", "prompt": "제작"})
        self.assertEqual(status, 503, result)
        self.assertEqual(result["error"], "gemini_image_route_unavailable")
        status, result = self._post("/exec", {"agent": "codex", "task_kind": "image", "prompt": "문서"})
        self.assertEqual(status, 400, result)
        self.assertEqual(result["error"], "bad_task_kind")

    def test_job_spec_picks_by_kind(self) -> None:
        preset = self.server.presets["codex"]
        self.assertIs(pc_office_server.job_spec(self.server, "codex", "run"), preset)
        self.assertIs(pc_office_server.job_spec(self.server, "codex", "local-run"), preset)
        exec_copy = pc_office_server.job_spec(self.server, "codex", "exec")
        self.assertIsNot(exec_copy, preset)
        self.assertEqual(exec_copy["cmd"][exec_copy["cmd"].index("--sandbox") + 1],
                         "danger-full-access")
        self.assertEqual(preset["cmd"][preset["cmd"].index("--sandbox") + 1], "read-only",
                         "사본을 만들어도 원본은 그대로여야 합니다")

    def test_exec_can_target_a_registered_project(self) -> None:
        status, body = self._post("/exec", {"agent": "claude", "prompt": "x",
                                            "project_id": "없는프로젝트"})
        self.assertEqual(status, 400, body)
        self.assertEqual(body.get("error"), "bad_project")

    def test_exec_injects_two_tier_delegation_rules(self) -> None:
        status, body = self._post("/exec", {"agent": "claude", "prompt": "파일 고쳐줘"})
        self.assertEqual(status, 202, body)
        self._wait_done(body["job_id"])
        prompt = self._stdin_log("claude")
        delegation = pc_office_server.chef_delegation
        self.assertIn("[실행 모드]", prompt)
        self.assertIn("[2단 직원 위임 규칙 — 단건 지시(/exec)]", prompt)
        self.assertIn("너는 [claude] 팀의 대장(그 회사 최상위 모델)이다.", prompt)
        self.assertIn("이 단건 지시(/exec)는 사용자가 이미 실행 위임했다.", prompt)
        self.assertIn("단순 1회 조회·답변(읽기 전용·파일 수정 금지 등)이면 대장인 네가 바로 답하고", prompt)
        self.assertIn("파일 수정·구현·반복 작업이 포함되면 반드시 하위 모델 직원에게", prompt)
        self.assertIn("단독 책임(꼬임 방지)", prompt)
        for skill in delegation.skill_paths():
            self.assertIn(skill, prompt)
        self.assertIn(delegation.route_preview_path(), prompt)
        self.assertNotIn("이 작업표(plan)는 사용자가 이미 승인했다", prompt,
                         "단건 지시에는 총괄셰프 작업표 승인 문구가 들어가면 안 됩니다")
        self.assertEqual(prompt.count("팀의 대장(그 회사 최상위 모델)이다"), 1)

    def test_exec_delegation_opt_out_and_no_double_injection(self) -> None:
        status, body = self._post("/exec", {
            "agent": "claude", "prompt": "읽기 전용 — 파일 목록만 보고해", "no_delegation": True})
        self.assertEqual(status, 202, body)
        self._wait_done(body["job_id"])
        prompt = self._stdin_log("claude")
        self.assertNotIn("2단 직원 위임 규칙", prompt)
        self.assertNotIn("팀의 대장", prompt)
        self.assertIn("[실행 모드]", prompt, "no_delegation 이어도 실행 안내는 그대로 남아야 합니다")

        existing = ("앞에 이미 규칙이 붙은 지시문.\n"
                    + pc_office_server.chef_delegation.rules_for("claude"))
        status, body = self._post("/exec", {"agent": "claude", "prompt": existing})
        self.assertEqual(status, 202, body)
        self._wait_done(body["job_id"])
        prompt = self._stdin_log("claude")
        self.assertEqual(prompt.count("팀의 대장(그 회사 최상위 모델)이다"), 1,
                         "이미 2단 위임 규칙이 든 프롬프트에는 중복 주입하지 않습니다")
        self.assertNotIn("[2단 직원 위임 규칙 — 단건 지시(/exec)]", prompt)

    def test_exec_image_job_skips_delegation_but_text_job_keeps_it(self) -> None:
        self.server.presets["gemini"] = {
            **local_council.CLI_PRESETS["gemini"], "model_id": "gemini-4-carbon-high",
            "cmd": ["agy", "--model", "gemini-4-carbon-high", "--effort", "high"]}
        ok = {"status": "ok", "output": "완료", "error": "", "seconds": 0.01}
        with mock.patch.object(local_council, "run_cli", side_effect=lambda *_a, **_kw: dict(ok)) as cli:
            status, body = self._approved_post("/exec", {
                "agent": "gemini", "task_kind": "image", "prompt": "이미지 제작"})
            self.assertEqual(status, 202, body)
            self._wait_done(body["job_id"])
            image_prompt = cli.call_args.args[2]
            self.assertNotIn("2단 직원 위임 규칙", image_prompt)
            self.assertNotIn("팀의 대장", image_prompt)
            self.assertIn("[실행 모드]", image_prompt)

            status, body = self._post("/exec", {"agent": "gemini", "prompt": "파일 고쳐줘"})
            self.assertEqual(status, 202, body)
            self._wait_done(body["job_id"])
            text_prompt = cli.call_args.args[2]
            self.assertIn("[2단 직원 위임 규칙 — 단건 지시(/exec)]", text_prompt)
            self.assertIn("너는 [gemini] 팀의 대장(그 회사 최상위 모델)이다.", text_prompt)

    # ------------------------------------------------ 활동 기반 타임아웃(/exec)

    def test_exec_defaults_to_extended_timeout_with_activity_stall(self) -> None:
        """timeout 을 생략하면 3600초 상한 + 300초 무응답 stall 감지로 접수한다."""
        status, body = self._post("/exec", {"agent": "codex", "prompt": "긴 작업"})
        self.assertEqual(status, 202, body)
        self.assertEqual(body["timeout"], 3600)
        self.assertEqual(body["stall_after_s"], 300)
        snap = self._wait_done(body["job_id"])
        self.assertEqual((snap["timeout"], snap["stall_after_s"]), (3600, 300))

    def test_exec_accepts_timeout_above_900_and_validates_3600_cap(self) -> None:
        status, body = self._post("/exec", {"agent": "codex", "prompt": "장기 작업", "timeout": 1200})
        self.assertEqual(status, 202, body)
        self.assertEqual(body["timeout"], 1200)
        self._wait_done(body["job_id"])
        status, body = self._post("/exec", {"agent": "codex", "prompt": "상한 작업", "timeout": 3600,
                                            "stall_after_s": 240})
        self.assertEqual(status, 202, body)
        self.assertEqual((body["timeout"], body["stall_after_s"]), (3600, 240))
        self._wait_done(body["job_id"])
        status, body = self._post("/exec", {"agent": "codex", "prompt": "초과", "timeout": 3601})
        self.assertEqual((status, body["error"]), (400, "bad_timeout"))
        self.assertIn("3600", body["detail"])
        status, body = self._post("/exec", {"agent": "codex", "prompt": "stall", "stall_after_s": 1})
        self.assertEqual((status, body["error"]), (400, "bad_stall_after_s"))

    def test_health_reports_extended_timeout_and_stall_limits(self) -> None:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.request("GET", "/health?lite=1")
            response = conn.getresponse()
            self.assertEqual(response.status, 200)
            health = json.loads(response.read())
        finally:
            conn.close()
        self.assertEqual(health["timeout_max"], pc_office_server.MAX_TIMEOUT)
        self.assertEqual(health["timeout_max"], 3600)
        self.assertEqual(health["exec_timeout_default"], 3600)
        self.assertEqual(health["exec_stall_after_s"], 300)
        self.assertEqual(health["council_timeout_default"], 180,
                         "회의 기본 시간은 기존 180초 호환을 유지합니다")
        self.assertEqual(health["timeout_default"], 180)

    def test_exec_stall_timeout_ends_silent_job_as_stall_timeout(self) -> None:
        """실제 /exec 자식이 출력·파일 변화 없이 멈추면 stall_timeout 상태로 끝난다."""
        self.server.presets["codex"] = {
            "label": "코덱스", "timeout": 60,
            "cmd": [sys.executable, "-c", "import time; time.sleep(30)"]}
        status, body = self._post("/exec", {"agent": "codex", "prompt": "멈춤 시험",
                                            "timeout": 30, "stall_after_s": 5})
        self.assertEqual(status, 202, body)
        self.assertEqual(body["stall_after_s"], 5)
        snap = self._wait_done(body["job_id"], seconds=20)
        agent = snap["agents"]["codex"]
        self.assertEqual(agent["status"], "stall_timeout")
        self.assertIn("stall_timeout", agent["error"])
        self.assertEqual(agent["display_state"], "blocked")
        self.assertEqual(snap["outcome"], "failed")


class ActivityTimeoutTests(unittest.TestCase):
    """활동 기반 stall 타임아웃 — 출력·파일·git 변화가 있으면 살리고, 진짜 멈추면 끊는다."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="mungchi-stall-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    @staticmethod
    def _spec(script: str, **extra) -> dict:
        return {"label": "활동 시험", "cmd": [sys.executable, "-c", script], **extra}

    def test_limits_allow_beyond_old_900_second_cap(self) -> None:
        server = pc_office_server
        self.assertEqual(server.MAX_TIMEOUT, 3600)
        self.assertEqual(server.EXEC_DEFAULT_TIMEOUT, 3600)
        self.assertEqual(server.EXEC_STALL_AFTER_S, 300)
        self.assertEqual(server.validate_timeout(None), (180, ""))
        self.assertEqual(server.validate_timeout(None, default=3600), (3600, ""))
        for seconds in (900, 901, 1800, 3600):
            self.assertEqual(server.validate_timeout(seconds), (seconds, ""))
        value, err = server.validate_timeout(3601)
        self.assertEqual(value, 0)
        self.assertIn("3600", err)
        self.assertEqual(server.validate_stall_after_s(None), (300, ""))
        self.assertEqual(server.validate_stall_after_s(240), (240, ""))
        self.assertEqual(server.validate_stall_after_s(3601)[0], 0)

    def test_timeout_above_900_is_accepted_for_single_command(self) -> None:
        script = "print('일 시작', flush=True)\nprint('완료')\n"
        res = local_council.run_cli("probe", self._spec(script), "", "", 1200,
                                    cwd=self.tmp, stall_after_s=0.6)
        self.assertEqual(res["status"], "ok", res.get("error"))
        self.assertIn("완료", res["output"])

    def test_output_activity_resets_stall_clock_past_the_window(self) -> None:
        script = ("import time\n"
                  "for i in range(12):\n"
                  "    print('작업', i, flush=True)\n"
                  "    time.sleep(0.1)\n"
                  "print('끝')\n")
        started = time.monotonic()
        res = local_council.run_cli("probe", self._spec(script), "", "", 10,
                                    cwd=self.tmp, stall_after_s=0.6)
        elapsed = time.monotonic() - started
        self.assertEqual(res["status"], "ok", res.get("error"))
        self.assertIn("끝", res["output"])
        self.assertGreater(elapsed, 0.6,
                           "출력이 계속되면 stall_after_s 를 넘겨서도 살아 있어야 합니다")

    def test_file_activity_resets_stall_clock_without_stdout(self) -> None:
        script = ("import pathlib, time\n"
                  "path = pathlib.Path('activity.log')\n"
                  "for i in range(12):\n"
                  "    with path.open('a', encoding='utf-8') as fh:\n"
                  "        fh.write('x')\n"
                  "    time.sleep(0.1)\n"
                  "print('파일 작업 끝')\n")
        started = time.monotonic()
        res = local_council.run_cli("probe", self._spec(script), "", "", 10,
                                    cwd=self.tmp, stall_after_s=0.6)
        elapsed = time.monotonic() - started
        self.assertEqual(res["status"], "ok", res.get("error"))
        self.assertIn("파일 작업 끝", res["output"])
        self.assertGreater(elapsed, 0.6,
                           "stdout 없이 파일만 바뀌어도 활동으로 보고 살려 둬야 합니다")
        self.assertGreater((self.tmp / "activity.log").stat().st_size, 0)

    def test_git_state_change_resets_stall_clock_without_stdout(self) -> None:
        if shutil.which("git") is None:
            self.skipTest("git 없음")
        subprocess.run(["git", "init", "-q"], cwd=self.tmp, check=True, timeout=15)
        subprocess.run(["git", "config", "user.email", "stall-test@example.com"], cwd=self.tmp,
                       check=True, timeout=15)
        subprocess.run(["git", "config", "user.name", "stall-test"], cwd=self.tmp, check=True, timeout=15)
        (self.tmp / "tracked.txt").write_text("seed", encoding="utf-8")
        subprocess.run(["git", "add", "tracked.txt"], cwd=self.tmp, check=True, timeout=15)
        subprocess.run(["git", "commit", "-q", "-m", "seed"], cwd=self.tmp, check=True, timeout=15)
        # 작업 트리 파일은 그대로 두고 --allow-empty 커밋만 반복 → .git 메타(HEAD·refs·logs)만 바뀐다.
        script = ("import subprocess, time\n"
                  "for i in range(8):\n"
                  "    subprocess.run(['git', 'commit', '-q', '--allow-empty', '-m', f'step {i}'], check=True)\n"
                  "    time.sleep(0.1)\n"
                  "print('커밋 작업 끝')\n")
        before = (self.tmp / "tracked.txt").stat().st_mtime_ns
        started = time.monotonic()
        res = local_council.run_cli("probe", self._spec(script), "", "", 15,
                                    cwd=self.tmp, stall_after_s=0.6)
        elapsed = time.monotonic() - started
        self.assertEqual(res["status"], "ok", res.get("error"))
        self.assertIn("커밋 작업 끝", res["output"])
        self.assertGreater(elapsed, 0.6,
                           "git 상태가 바뀌어도 활동으로 보고 살려 둬야 합니다")
        self.assertEqual((self.tmp / "tracked.txt").stat().st_mtime_ns, before,
                         "작업 트리 파일은 안 바뀌고 .git 메타데이터만 변한 조건이어야 합니다")

    def test_silent_process_reports_stall_timeout_and_cleans_up(self) -> None:
        spawned, exited = [], []
        res = local_council.run_cli("probe", self._spec("import time; time.sleep(30)"), "", "",
                                    10, cwd=self.tmp, stall_after_s=0.4,
                                    on_spawn=spawned.append, on_exit=exited.append)
        self.assertEqual(res["status"], "stall_timeout")
        self.assertIn("stall_timeout", res["error"])
        self.assertLess(res["seconds"], 5)
        self.assertEqual(len(spawned), 1)
        self.assertEqual(exited, spawned)
        self.assertIsNotNone(spawned[0].poll(), "멈춘 자식 프로세스를 정리해야 합니다")

    def test_hard_timeout_still_applies_when_activity_never_stops(self) -> None:
        script = ("import time\n"
                  "for i in range(100):\n"
                  "    print('계속', flush=True)\n"
                  "    time.sleep(0.1)\n")
        res = local_council.run_cli("probe", self._spec(script), "", "", 0.6,
                                    cwd=self.tmp, stall_after_s=0.4)
        self.assertEqual(res["status"], "timeout")

    ACP_STALL_SCRIPT = r'''
import json, os, sys, time
mode = os.environ.get("ACP_STALL_MODE", "chatter")
def send(obj):
    sys.stdout.write(json.dumps(obj) + "\n"); sys.stdout.flush()
while True:
    line = sys.stdin.readline()
    if not line:
        break
    msg = json.loads(line); method = msg.get("method"); rid = msg.get("id")
    if method == "initialize":
        send({"jsonrpc": "2.0", "id": rid, "result": {"protocolVersion": 1,
              "authMethods": [{"id": "cached_token"}]}})
    elif method == "authenticate":
        send({"jsonrpc": "2.0", "id": rid, "result": None})
    elif method == "session/new":
        send({"jsonrpc": "2.0", "id": rid, "result": {"sessionId": "s1", "configOptions": [
              {"id": "model", "currentValue": "grok-4.7"},
              {"id": "reasoning_effort", "currentValue": "high"}]}})
    elif method == "session/prompt":
        if mode == "chatter":
            for _ in range(12):
                send({"jsonrpc": "2.0", "method": "session/update", "params": {
                      "sessionId": "s1", "update": {"sessionUpdate": "agent_message_chunk",
                      "content": {"type": "text", "text": "조각"}}}})
                time.sleep(0.1)
            send({"jsonrpc": "2.0", "id": rid, "result": {"stopReason": "end_turn"}})
        else:
            time.sleep(30)
'''

    def test_acp_stream_activity_resets_stall_and_silence_times_out(self) -> None:
        def acp_spec(mode: str) -> dict:
            return {"label": "가짜 그록", "protocol": local_council.ACP_STDIO,
                    "cmd": [sys.executable, "-c", self.ACP_STALL_SCRIPT],
                    "env": {"ACP_STALL_MODE": mode}}
        started = time.monotonic()
        res = local_council.run_cli("grok", acp_spec("chatter"), "", "", 10,
                                    cwd=self.tmp, stall_after_s=0.6)
        elapsed = time.monotonic() - started
        self.assertEqual(res["status"], "ok", res.get("error"))
        self.assertEqual(res["output"], "조각" * 12)
        self.assertGreater(elapsed, 0.6,
                           "ACP 알림 조각이 계속 오면 stall_after_s 를 넘겨서도 살아 있어야 합니다")
        res = local_council.run_cli("grok", acp_spec("silent"), "", "", 10,
                                    cwd=self.tmp, stall_after_s=0.4)
        self.assertEqual(res["status"], "stall_timeout")
        self.assertIn("stall_timeout", res["error"])
        self.assertIn("step=session/prompt", res["error"])

    def test_workspace_snapshot_skips_runtime_dirs_and_keeps_git_budget(self) -> None:
        repo = self.tmp / "repo"
        repo.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True, timeout=15)
        (repo / "app.py").write_text("print(1)\n", encoding="utf-8")
        work = repo / "_work"
        work.mkdir()
        for i in range(30):
            (work / f"log{i}.txt").write_text("x" * 10, encoding="utf-8")
        snap = local_council._workspace_snapshot(repo, max_entries=10)
        self.assertIn("app.py", snap)
        self.assertFalse([k for k in snap if k.startswith("_work")],
                         "_work 런타임 폴더는 감시 대상에서 빠져야 합니다")
        self.assertTrue([k for k in snap if k.startswith("@git:")],
                        "작업 트리 한도와 별개로 git 메타데이터는 항상 봐야 합니다")

    def test_exec_notices_drop_delegation_when_opted_out_or_image(self) -> None:
        server = pc_office_server
        direct = server.exec_notice_for({"no_delegation": True})
        self.assertIn("[실행 모드]", direct)
        self.assertIn("직원 위임·서브에이전트 배정 없이", direct)
        self.assertNotIn("직원에게 위임하세요", direct)
        self.assertNotIn("필요한 직원을 자동 배정", direct)
        image = server.exec_notice_for({}, task_kind="image")
        self.assertIn("[실행 모드]", image)
        self.assertNotIn("직원에게 위임하세요", image)
        self.assertIn("gemini-nano-banana-3", image)
        self.assertIn("간부(최상위 모델)", server.exec_notice_for({}))
        self.assertEqual(server.LOOP_DEFAULT_TIMEOUT, 900)


if __name__ == "__main__":
    unittest.main()
