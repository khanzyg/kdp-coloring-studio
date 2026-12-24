"""Isolated watchdog regression checks. No bridge imports, network, or real credentials."""
from __future__ import annotations

import ast
import os
import subprocess
import tempfile
import threading
import unittest
from http import HTTPStatus
from pathlib import Path
from types import SimpleNamespace
from unittest import mock


SCRIPTS = Path(__file__).resolve().parent


def code_subset(script, functions=(), classes=None):
    tree = ast.parse((SCRIPTS / script).read_bytes())
    nodes = [ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0)]
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in functions:
            nodes.append(node)
        if isinstance(node, ast.ClassDef) and node.name in (classes or {}):
            node.bases = []
            node.body = [method for method in node.body
                         if isinstance(method, ast.FunctionDef) and method.name in classes[node.name]]
            nodes.append(node)
    namespace = {}
    code = ast.fix_missing_locations(ast.Module(body=nodes, type_ignores=[]))
    exec(compile(code, script, "exec"), namespace)
    return namespace


class ConditionalRoutesTests(unittest.TestCase):
    def setUp(self):
        self.ns = code_subset("pc_office_server.py", classes={
            "JobStore": {"close_if_idle", "run_if_idle"},
            "BridgeHandler": {"_handle_shutdown", "_handle_tunnel_restart", "_dispatch_extension"},
        })
        self.ns.update(HTTPStatus=HTTPStatus, os=os, threading=SimpleNamespace(Thread=mock.Mock()))
        jobs = self.ns["JobStore"]()
        jobs._lock = threading.Lock()
        jobs._active = 0
        jobs._queue = []
        jobs._closed = False
        self.handler = self.ns["BridgeHandler"]()
        self.handler.server = SimpleNamespace(
            jobs=jobs, _shutdown_lock=threading.Lock(), _shutdown_requested=False,
            shutdown=mock.Mock(), drain_jobs=mock.Mock(),
            restart_tunnel=mock.Mock(return_value={"ok": True}))
        self.handler._is_local_request = mock.Mock(return_value=True)
        self.handler._bearer_caller = mock.Mock(return_value={"kind": "legacy"})
        self.handler._discard_body = mock.Mock(return_value=True)
        self.handler._send_json = mock.Mock()

    def request(self, action, status):
        self.assertTrue(self.handler._dispatch_extension("POST", "/api/watchdog/" + action, {}))
        self.assertEqual(self.handler._send_json.call_args.args[0], status)

    def test_busy_and_queued_jobs_block_both_actions(self):
        jobs = self.handler.server.jobs
        for active, queue in ((1, []), (0, ["waiting"])):
            with self.subTest(active=active, queue=queue):
                jobs._active, jobs._queue = active, queue
                self.request("tunnel/restart", HTTPStatus.CONFLICT)
                self.request("shutdown", HTTPStatus.CONFLICT)
                self.assertFalse(jobs._closed)
                self.handler.server.restart_tunnel.assert_not_called()
                self.ns["threading"].Thread.assert_not_called()

    def test_job_start_and_idle_shutdown_serialize(self):
        jobs = self.handler.server.jobs
        for job_first in (True, False):
            with self.subTest(job_first=job_first):
                jobs._closed = self.handler.server._shutdown_requested = False
                jobs._active = 0
                observed = []
                if job_first:
                    with jobs._lock:
                        jobs._active = 1
                    self.request("shutdown", HTTPStatus.CONFLICT)
                    continue

                def late_submit(*_):
                    with jobs._lock:
                        observed.append(jobs._closed)
                        if not jobs._closed:
                            jobs._active += 1

                self.handler._send_json.side_effect = late_submit
                self.request("shutdown", HTTPStatus.ACCEPTED)
                self.assertEqual(observed, [True])
                self.assertEqual(jobs._active, 0)
                self.assertEqual(self.handler._send_json.call_args.args[1]["pid"], os.getpid())
                self.ns["threading"].Thread.return_value.start.assert_called_once()

    def test_tunnel_start_holds_job_admission_lock(self):
        jobs = self.handler.server.jobs

        def launch():
            self.assertFalse(jobs._lock.acquire(blocking=False))
            return {"ok": True}

        self.handler.server.restart_tunnel.side_effect = launch
        self.request("tunnel/restart", HTTPStatus.OK)
        self.handler.server.restart_tunnel.assert_called_once()

    def test_local_and_legacy_authorization_still_required(self):
        for action in ("shutdown", "tunnel/restart"):
            self.handler._is_local_request.return_value = False
            self.request(action, HTTPStatus.FORBIDDEN)
            self.handler._is_local_request.return_value = True
            self.handler._bearer_caller.return_value = None
            self.request(action, HTTPStatus.UNAUTHORIZED)
        self.ns["threading"].Thread.assert_not_called()
        self.handler.server.restart_tunnel.assert_not_called()

    def test_manual_shutdown_still_accepts_busy(self):
        self.handler.server.jobs._active = 1
        self.handler._handle_shutdown()
        self.assertEqual(self.handler._send_json.call_args.args[1]["state"], "draining")
        self.ns["threading"].Thread.return_value.start.assert_called_once()

    def test_manual_tunnel_restart_still_accepts_busy(self):
        self.handler.server.jobs._active = 1
        self.handler._handle_tunnel_restart()
        self.handler.server.restart_tunnel.assert_called_once()


class BannerTests(unittest.TestCase):
    def test_both_launch_banners_emit_only_public_details(self):
        class FixtureServer:
            projects = SimpleNamespace(get=lambda _: None, list_public=lambda **_: [])

            def cli_status(self):
                return {}

            @property
            def token(self):
                raise AssertionError("banner must not access the credential")

        for script in ("pc_office_server.py", "launch_office.py"):
            with self.subTest(script=script):
                namespace = code_subset(script, functions={"print_banner"})
                lines = []
                namespace.update(emit=lambda line="": lines.append(line), SERVICE_VERSION="fixture",
                                 AGENT_ORDER=[], LINE="=", THIN="-", PROXY_LOG="proxy.log",
                                 SERVER_LOG="server.log", TUNNEL_LOG="tunnel.log",
                                 TUNNEL_METHOD_LABELS={})
                if script == "pc_office_server.py":
                    namespace["print_banner"](FixtureServer(), "127.0.0.1", 9999)
                else:
                    namespace["print_banner"](9999, "https://fixture.invalid", "ok", "ngrok")
                    self.assertIn("https://fixture.invalid", "\n".join(lines))
                rendered = "\n".join(lines)
                self.assertIn("localhost:9999", rendered)
                self.assertNotIn("토큰", rendered)
                self.assertNotIn("붙여넣", rendered)


@unittest.skipUnless(os.name == "nt", "Windows PowerShell watchdog")
class WatchdogTests(unittest.TestCase):
    def test_public_probes_and_restart_gate(self):
        source = (SCRIPTS / "bridge_watchdog.ps1").read_text(encoding="utf-8-sig")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            scripts = root / "scripts"
            scripts.mkdir()
            work = root / "_work"
            work.mkdir()
            watchdog = scripts / "bridge_watchdog.ps1"
            watchdog.write_text(source.replace(r"Global\MungchiBridgeWatchdog", root.name),
                                encoding="utf-8-sig")
            (scripts / "start_office_bridge.bat").touch()
            (root / ".office_bridge.tunnel").write_text("https://fixture.invalid")
            runner = root / "fixture.ps1"
            runner.write_text(WATCHDOG_FIXTURE, encoding="utf-8-sig")
            result = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                 "-File", str(runner), str(watchdog), str(work)],
                capture_output=True, encoding="utf-8", errors="replace", timeout=35)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            for case in ("header", "interstitial", "interstitial-http", "origin-error", "invalid-json",
                         "false-ok", "busy", "unknown", "legacy", "wrong-pid", "tunnel-busy",
                         "fallback-busy", "idle-recover", "gone", "deploy", "deploy-lost", "deploy-busy"):
                self.assertIn("PASS " + case, result.stdout)


WATCHDOG_FIXTURE = r"""
$ErrorActionPreference = 'Stop'
$script = $args[0]
$work = $args[1]
$serverPath = Join-Path (Split-Path -Parent $script) 'pc_office_server.py'
$lockPath = Join-Path $work 'bridge_watchdog.lock'
$launchHistory = Join-Path $work 'bridge_watchdog.history'
$global:fixtureServer = [pscustomobject]@{
    ProcessId=100; ParentProcessId=0; Name='python.exe'
    CreationDate=(Get-Date).AddHours(-1)
    CommandLine=('"C:\fake\python.exe" "' + $serverPath + '" --port 8765')
}
function Get-NetTCPConnection {
    if ($global:fixtureScenario -eq 'deploy-lost') {
        $global:fixtureProbes++
        if ($global:fixtureProbes -gt 1) { $global:fixtureStopped = $true }
    }
    if (-not $global:fixtureStopped -and $global:fixtureScenario -notin 'unknown','gone') {
        [pscustomobject]@{LocalPort=8765; OwningProcess=100}
    }
    [pscustomobject]@{LocalPort=8770; OwningProcess=200}
}
function Get-CimInstance {
    if (-not $global:fixtureStopped -and $global:fixtureScenario -ne 'gone') { $global:fixtureServer }
}
function Invoke-RestMethod($Uri) {
    if ($global:fixtureScenario -in 'busy','unknown','legacy','wrong-pid' -or
        ($global:fixtureScenario -eq 'idle-recover' -and -not $global:fixtureStopped)) { throw 'fixture timeout' }
    $state = if ($global:fixtureScenario -in 'fallback-busy','tunnel-busy') { 'lost' } else { 'unknown' }
    @{ok=$true; service='mungchi-pc-office-bridge'; tunnel=@{state=$state}}
}
function Get-Content {
    param($LiteralPath, [switch]$Raw, [int]$Tail)
    if ($LiteralPath -like '*\.office_bridge.secret') { return 'synthetic-fixture' }
    $params = @{LiteralPath=$LiteralPath}
    if ($Raw) { $params.Raw = $true }
    if ($Tail) { $params.Tail = $Tail }
    Microsoft.PowerShell.Management\Get-Content @params
}
class FixtureHttpError : System.Exception {
    [object]$Response
    FixtureHttpError([int]$status, [hashtable]$headers) : base('fixture HTTP error') {
        $this.Response = [pscustomobject]@{StatusCode=$status; Headers=$headers}
    }
}
function Invoke-WebRequest {
    param($Uri, $Headers, $Method)
    $global:fixtureRequests += @($Uri)
    if ($Uri -like 'https://fixture.invalid/*') {
        $valid = '{"ok":true,"service":"mungchi-pc-office-bridge"}'
        if (-not $Headers['ngrok-skip-browser-warning']) {
            return @{StatusCode=200; Headers=@{'ngrok-error-code'='ERR_NGROK_6024'}; Content='<html>warning</html>'}
        }
        switch ($global:fixtureScenario) {
            'interstitial' { return @{StatusCode=200; Headers=@{}; Content='<html>ERR_NGROK_6024</html>'} }
            'interstitial-http' { throw [FixtureHttpError]::new(403, @{'ngrok-error-code'='ERR_NGROK_6024'}) }
            'origin-error' { throw [FixtureHttpError]::new(502, @{'ngrok-error-code'='ERR_NGROK_8012'}) }
            'invalid-json' { return @{StatusCode=200; Headers=@{}; Content='{"ok":true,"service":"different"}'} }
            'false-ok' { return @{StatusCode=200; Headers=@{}; Content='{"ok":"true","service":"mungchi-pc-office-bridge"}'} }
            default { return @{StatusCode=200; Headers=@{}; Content=$valid} }
        }
    }
    if ($Uri -eq 'http://127.0.0.1:8765/api/watchdog/tunnel/restart') {
        if ($global:fixtureScenario -eq 'tunnel-busy') { throw [FixtureHttpError]::new(409, @{}) }
        return @{StatusCode=200; Content='{"ok":false,"state":"lost"}'}
    }
    if ($Uri -eq 'http://127.0.0.1:8765/api/watchdog/shutdown') {
        switch ($global:fixtureScenario) {
            'legacy' { throw [FixtureHttpError]::new(404, @{}) }
            'wrong-pid' { return @{StatusCode=202; Content='{"ok":true,"state":"idle_draining","pid":101}'} }
            { $_ -in 'idle-recover','deploy' } {
                $global:fixtureStopped = $true
                return @{StatusCode=202; Content='{"ok":true,"state":"idle_draining","pid":100}'}
            }
            default { throw [FixtureHttpError]::new(409, @{}) }
        }
    }
    throw 'unexpected HTTP request'
}
function Start-Sleep {}
function Get-Process {}
function Stop-Process { $global:fixtureStops++; throw 'unexpected process stop' }
function Start-Process {
    param($FilePath, $ArgumentList)
    $global:fixtureStarts++
    $global:fixtureLaunchArgs = $ArgumentList
}
function git {
    $global:LASTEXITCODE = 0
    if ($args -contains '--git-common-dir') { return (Join-Path (Split-Path -Parent $work) '.git') }
    if ($args -contains 'symbolic-ref') { return 'main' }
    if ($args -contains 'rev-parse') {
        if ($args[1] -like '*scripts' -or $global:fixtureMerged) { return 'a'*40 }
        return 'b'*40
    }
    if ($args -contains 'merge') {
        if (-not $global:fixtureStopped -or $args -notcontains '--ff-only') { throw 'unsafe merge' }
        $global:fixtureMerged = $true
    }
}
function Require([bool]$condition, [string]$message) {
    if (-not $condition) { throw ($global:fixtureScenario + ': ' + $message) }
}
foreach ($case in 'header','interstitial','interstitial-http','origin-error','invalid-json','false-ok','busy','unknown','legacy','wrong-pid','tunnel-busy','fallback-busy','gone','idle-recover','deploy-lost','deploy-busy','deploy') {
    $global:fixtureScenario = $case
    $global:fixtureRequests = @()
    $global:fixtureProbes = 0
    $global:fixtureMerged = $false
    $global:fixtureStarts = 0
    $global:fixtureStops = 0
    $global:fixtureStopped = $false
    if (Test-Path $lockPath) { Remove-Item $lockPath }
    Set-Content (Join-Path $work 'bridge_watchdog.strikes') 1
    Set-Content (Join-Path $work 'bridge_watchdog.listen_strikes') 0
    switch ($case) {
        { $_ -like 'deploy*' } {
            & $script -DeployCommit ('a'*40) -GracefulWaitSeconds 0 -StartupWaitSeconds 1 -MaxRestartsPerHour 10
            if ($case -eq 'deploy') {
                Require $global:fixtureMerged 'missing fast-forward after verified shutdown'
                Require ($global:fixtureStarts -eq 1) 'missing launch'
                Require ($global:fixtureLaunchArgs -contains '--no-update') 'unpinned launcher'
            } else {
                Require (-not $global:fixtureMerged -and $global:fixtureStarts -eq 0) 'deployed without approval'
            }
        }
        { $_ -in 'header','interstitial','interstitial-http','origin-error','invalid-json','false-ok' } {
            $out = & $script -CheckOnly
            switch ($case) {
                'header' { Require ($out -match 'public url answers.*public_strikes=0') 'request header did not bypass the synthetic warning' }
                { $_ -in 'interstitial','interstitial-http' } {
                    Require ($out -match 'ERR_NGROK_6024.*public_strikes=1') ('interstitial changed strike count: ' + $out)
                }
                default { Require ($out -match 'public URL repeatedly unavailable.*public_strikes=2') 'genuine failure was not counted' }
            }
        }
        default {
            & $script -ProbeStrikesToRestart 1 -GracefulWaitSeconds 0 -StartupWaitSeconds 1
            Require ($global:fixtureStops -eq 0) 'attempted process termination'
            if ($case -in 'gone','idle-recover') {
                Require ($global:fixtureStarts -eq 1) 'a bridge with safe launch conditions did not launch'
                Require (Test-Path $launchHistory) 'launch was not recorded'
            } else {
                Require ($global:fixtureStarts -eq 0) 'attempted process launch'
                Require (-not (Test-Path $lockPath)) 'recorded a restart despite deferral'
            }
            if ($case -in 'busy','legacy','wrong-pid','fallback-busy','idle-recover') {
                Require ($global:fixtureRequests -contains 'http://127.0.0.1:8765/api/watchdog/shutdown') 'conditional shutdown not requested'
            }
            if ($case -in 'tunnel-busy','fallback-busy') {
                Require ($global:fixtureRequests[0] -like '*/watchdog/tunnel/restart') 'tunnel fallback path not exercised'
            }
            if ($case -eq 'tunnel-busy') { Require ($global:fixtureRequests.Count -eq 1) 'busy tunnel fell through to shutdown' }
            if ($case -eq 'unknown') { Require ($global:fixtureRequests.Count -eq 0) 'unverified process received a restart request' }
            Require (-not ($global:fixtureRequests -like '*/api/shutdown')) 'unsafe legacy shutdown requested'
        }
    }
    Write-Output "PASS $case"
}
"""


if __name__ == "__main__":
    unittest.main()
