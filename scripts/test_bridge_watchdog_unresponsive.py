"""Watchdog recovery of an unresponsive bridge. Fake processes only: no network, no real kills."""
from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path


SCRIPTS = Path(__file__).resolve().parent


@unittest.skipUnless(os.name == "nt", "Windows PowerShell watchdog")
class UnresponsiveBridgeTests(unittest.TestCase):
    def run_case(self, body):
        source = (SCRIPTS / "bridge_watchdog.ps1").read_text(encoding="utf-8-sig")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            scripts = root / "scripts"
            scripts.mkdir()
            (root / "_work").mkdir()
            watchdog = scripts / "bridge_watchdog.ps1"
            self.assertIn(r"Global\MungchiBridgeWatchdog", source)
            watchdog.write_text(source.replace(r"Global\MungchiBridgeWatchdog", root.name),
                                encoding="utf-8-sig")
            (scripts / "start_office_bridge.bat").touch()
            runner = root / "fixture.ps1"
            runner.write_text(FIXTURE + body + "\nWrite-Output 'CASE PASSED'\n", encoding="utf-8-sig")
            result = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                 "-File", str(runner), str(watchdog)],
                capture_output=True, encoding="utf-8", errors="replace", timeout=60)
            output = result.stdout + result.stderr
            self.assertEqual(result.returncode, 0, output)
            self.assertIn("CASE PASSED", output)

    def test_zombie_launcher_is_cleaned_on_second_tick_only(self):
        self.run_case(r"""
Add-Proc 100 0 'python.exe' "$python `"$dir\launch_office.py`""
Add-Proc 101 100 'python.exe' "$python `"$dir\desk_proxy_worker.py`" --quiet"
Tick
Expect 0 0 1
Require (Logged 'without a single verified 8765 server (strike 1/2)') 'first strike not logged'
Require (-not (Test-Path $history)) 'deferred run recorded a restart'
Tick
Expect 2 1 0
Require (($global:stops | Sort-Object) -join ',' -eq '100,101') 'wrong processes stopped'
Require (Logged 'force restart: bridge unresponsive 2 ticks') 'forced restart not logged'
Require (@(Get-Content $history).Count -eq 1) 'restart history not stamped once'
Require ($global:shutdowns -eq 0) 'shutdown API called without a server'
""")

    def test_zombie_server_takes_its_relative_path_launcher_along(self):
        self.run_case(r"""
Add-Proc 100 0 'python.exe' "$python scripts\launch_office.py"
Add-Proc 101 100 'python.exe' "$python $dir\pc_office_server.py --port 8765"
Tick; Tick
Expect 2 1 0
""")

    def test_hung_single_server_is_forced_only_without_http_reply(self):
        self.run_case(r"""
Add-Proc 100 0 'python.exe' "$python $dir\pc_office_server.py --port 8765"
$global:listen[8765] = 100
Tick
Expect 0 0 1
Tick
Expect 1 1 0
Require ($global:shutdowns -eq 1) 'idle shutdown must be tried before forcing'
""")

    def test_any_http_reply_never_forces(self):
        for status in (409, 401, 403, 404, 500, 503):
            with self.subTest(status=status):
                self.run_case(r"""
Add-Proc 100 0 'python.exe' "$python $dir\pc_office_server.py --port 8765"
$global:listen[8765] = 100
$global:shutdownStatus = """ + str(status) + r"""
1..4 | ForEach-Object { Tick }
Expect 0 0 4
Require ($global:shutdowns -eq 3) 'idle shutdown was not requested on each eligible tick'
Require (-not (Logged 'force restart')) 'forced despite an HTTP reply'
""")

    def test_unreadable_secret_is_not_treated_as_no_reply(self):
        self.run_case(r"""
Add-Proc 100 0 'python.exe' "$python $dir\pc_office_server.py --port 8765"
$global:listen[8765] = 100
$global:secretMissing = $true
1..3 | ForEach-Object { Tick }
Expect 0 0 3
""")

    def test_nothing_left_starts_on_first_tick(self):
        self.run_case(r"""
Tick
Expect 0 1 0
""")

    def test_unverified_port_owner_is_never_touched(self):
        for name, command in (("python.exe", r"$python C:\other\app.py"),
                              ("node.exe", r"C:\node\node.exe C:\other\server.js")):
            with self.subTest(name=name):
                self.run_case(r"""
Add-Proc 300 0 '""" + name + "' \"" + command + r""""
Add-Proc 100 0 'python.exe' "$python $dir\launch_office.py"
$global:listen[8765] = 300
1..3 | ForEach-Object { Tick }
Expect 0 0 3
Require (Logged 'outside the verified bridge tree') 'unverified owner not reported'
""")

    def test_other_port_bridge_stays_out_of_scope(self):
        self.run_case(r"""
Add-Proc 100 0 'python.exe' "$python $dir\pc_office_server.py --port 9999"
Tick
Expect 0 1 0
""")

    def test_overlap_with_8770_blocks_forced_cleanup(self):
        self.run_case(r"""
Add-Proc 100 0 'python.exe' "$python $dir\launch_office.py"
$global:procs[200].ParentProcessId = 100
1..3 | ForEach-Object { Tick }
Expect 0 0 3
Require (Logged 'overlaps protected 8770 process tree') 'protection did not trigger'
""")

    def test_healthy_tick_resets_and_read_only_modes_do_not_write(self):
        self.run_case(r"""
Set-Content $strikes 5
$status = & $script -Status
Require ($status -match 'listen_strikes=5') 'status does not report strikes'
$check = & $script -CheckOnly
Require ($check -match 'listen_strikes=6') 'check-only does not report the next count'
Require ((Get-Content $strikes) -eq '5') 'read-only mode wrote the strike file'
Require ($global:starts -eq 0) 'read-only mode launched the bridge'
Add-Proc 100 0 'python.exe' "$python $dir\pc_office_server.py --port 8765"
$global:listen[8765] = 100
$global:alive = $true
Tick
Expect 0 0 0
""")

    def test_responding_bridge_without_verified_owner_keeps_old_defer(self):
        self.run_case(r"""
Add-Proc 100 0 'python.exe' "$python $dir\launch_office.py"
$global:alive = $true
1..3 | ForEach-Object { Tick }
Expect 0 0 0
Require (Logged 'bridge job state unknown (no single verified 8765 server)') 'old defer lost'
""")


FIXTURE = r"""
$ErrorActionPreference = 'Stop'
$script = $args[0]
$dir = Split-Path -Parent $script
$work = Join-Path (Split-Path -Parent $dir) '_work'
$strikes = Join-Path $work 'bridge_watchdog.listen_strikes'
$history = Join-Path $work 'bridge_watchdog.history'
$python = 'C:\fake\python.exe'
$global:procs = @{}
$global:listen = @{8770 = 200}
$global:stops = @()
$global:starts = 0
$global:shutdowns = 0
$global:shutdownStatus = 0
$global:alive = $false
$global:secretMissing = $false
function Add-Proc([int]$id, [int]$parent, [string]$name, [string]$command) {
    $global:procs[$id] = [pscustomobject]@{
        ProcessId=$id; ParentProcessId=$parent; Name=$name; CommandLine=$command
        CreationDate=(Get-Date).Date.AddDays(-1).AddSeconds($id)
    }
}
Add-Proc 200 0 'python.exe' 'C:\fake\python.exe C:\revenue\app.py --port 8770'
Add-Proc 201 200 'python.exe' 'C:\fake\python.exe C:\revenue\worker.py'
function Get-NetTCPConnection {
    foreach ($port in @($global:listen.Keys)) {
        [pscustomobject]@{LocalPort=$port; OwningProcess=$global:listen[$port]}
    }
}
function Get-CimInstance {
    param($ClassName, $Filter)
    $all = @($global:procs.Values)
    if ($Filter -match 'ProcessId=(\d+)') { $id = [int]$Matches[1]; return $all | Where-Object ProcessId -eq $id }
    if ($Filter) { return $all | Where-Object { $Filter -like ("*'" + $_.Name + "'*") } }
    $all
}
function Get-Process {
    param($Id)
    if (-not $global:procs.ContainsKey([int]$Id)) { return }
    $process = [pscustomobject]@{Id=[int]$Id; Handle=1; HasExited=$false}
    $process | Add-Member ScriptMethod WaitForExit { param($ms) $true }
    $process | Add-Member ScriptMethod Dispose { } -PassThru
}
function Stop-Process {
    param($InputObject, $Id)
    $target = if ($InputObject) { [int]$InputObject.Id } else { [int]$Id }
    $global:stops += $target
    $global:procs.Remove($target)
    foreach ($port in @($global:listen.Keys)) {
        if ($global:listen[$port] -eq $target) { $global:listen.Remove($port) }
    }
}
function Start-Process {
    $global:starts++
    $global:alive = $true
    Add-Proc 500 0 'python.exe' "$python $dir\pc_office_server.py --port 8765"
    $global:listen[8765] = 500
}
function Start-Sleep {}
function Get-Content {
    param($LiteralPath, [switch]$Raw, [int]$Tail)
    if ($LiteralPath -like '*\.office_bridge.secret') {
        if ($global:secretMissing) { throw [IO.FileNotFoundException]::new('fixture secret missing') }
        return 'synthetic-fixture'
    }
    $params = @{LiteralPath=$LiteralPath}
    if ($Raw) { $params.Raw = $true }
    if ($Tail) { $params.Tail = $Tail }
    Microsoft.PowerShell.Management\Get-Content @params
}
function Invoke-RestMethod {
    if (-not $global:alive) { throw [Net.WebException]::new('fixture timeout', [Net.WebExceptionStatus]::Timeout) }
    @{ok=$true; service='mungchi-pc-office-bridge'; tunnel=@{state='ok'}}
}
class FixtureHttpError : System.Exception {
    [object]$Response
    FixtureHttpError([int]$status) : base('fixture HTTP error') {
        $this.Response = [pscustomobject]@{StatusCode=$status; Headers=@{}}
    }
}
function Invoke-WebRequest {
    param($Uri)
    if ($Uri -ne 'http://127.0.0.1:8765/api/watchdog/shutdown') { throw ('unexpected request ' + $Uri) }
    $global:shutdowns++
    if ($global:shutdownStatus) { throw [FixtureHttpError]::new($global:shutdownStatus) }
    throw [Net.WebException]::new('fixture timeout', [Net.WebExceptionStatus]::Timeout)
}
function Tick { & $script -GracefulWaitSeconds 0 -StartupWaitSeconds 1 | Out-Null }
function Logged([string]$text) {
    [IO.File]::ReadAllText((Join-Path $work 'bridge_watchdog.log')).Contains($text)
}
function Require([bool]$condition, [string]$message) {
    if (-not $condition) {
        throw ($message + "`n" + [IO.File]::ReadAllText((Join-Path $work 'bridge_watchdog.log')))
    }
}
function Expect([int]$stops, [int]$starts, [int]$count) {
    Require ($global:stops.Count -eq $stops) ('stops=' + ($global:stops -join ','))
    Require ($global:starts -eq $starts) ('starts=' + $global:starts)
    Require ((Get-Content $strikes) -eq [string]$count) ('listen_strikes=' + (Get-Content $strikes))
    Require ($global:procs.ContainsKey(200) -and $global:procs.ContainsKey(201)) '8770 tree was touched'
    Require ($global:listen[8770] -eq 200) '8770 listener changed'
}
"""


if __name__ == "__main__":
    unittest.main()
