# Mungchi bridge watchdog (2026-12-11)
# Purpose: keep the PC office bridge (127.0.0.1:8765) and its ngrok tunnel alive.
#   * /health answers and tunnel.state == ok        -> nothing to do
#   * /health answers but tunnel lost/mismatch      -> ask the bridge to reopen the tunnel (local only)
#   * /health does not answer (connection refused,
#     502/503/504 from a stale gateway, timeout)    -> clean 8765 side and start it again
# Scope guard: ONLY launch_office.py, pc_office_server.py and ngrok.exe are stopped.
#   Port 8770 (revenue control room) is never touched - its listener PID is logged
#   before and after, and any candidate whose PID belongs to 8770 is skipped.
# Duplicate-run guards:
#   1) named mutex  (one instance at a time)
#   2) lock file    (a restart within the last CooldownSeconds blocks another one)
#   3) startup grace (a launcher younger than CooldownSeconds means "starting", not "dead")
#   4) storm guard  (max MaxRestartsPerHour restarts per hour)
# Every decision is appended to _work\bridge_watchdog.log (kept under 512 KB).
#
# Usage:
#   powershell -NoProfile -ExecutionPolicy Bypass -File scripts\bridge_watchdog.ps1
#   powershell ... -File scripts\bridge_watchdog.ps1 -CheckOnly      # decide + log, never restart
#   powershell ... -File scripts\bridge_watchdog.ps1 -Status         # print one-line state, no log write

param(
  [switch]$CheckOnly,
  [switch]$Status,
  [int]$CooldownSeconds = 90,
  [int]$MaxRestartsPerHour = 3,
  [int]$HealthTimeoutSeconds = 4,
  [int]$StartupWaitSeconds = 120
)

$ErrorActionPreference = 'Continue'
$repo    = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$log     = Join-Path $repo '_work\bridge_watchdog.log'
$lock    = Join-Path $repo '_work\bridge_watchdog.lock'
$history = Join-Path $repo '_work\bridge_watchdog.history'
$secret  = Join-Path $repo '.office_bridge.secret'
$bat     = Join-Path $repo 'scripts\start_office_bridge.bat'

function L([string]$m) {
  if ($Status) { return }
  try {
    $line = (Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + ' ' + $m
    Add-Content -LiteralPath $log -Value $line -Encoding UTF8
    if ((Get-Item -LiteralPath $log -ErrorAction SilentlyContinue).Length -gt 512KB) {
      $keep = Get-Content -LiteralPath $log -Tail 800
      Set-Content -LiteralPath $log -Value $keep -Encoding UTF8
    }
  } catch { }
}

function Get-BridgeHealth {
  try {
    return Invoke-RestMethod -Uri 'http://127.0.0.1:8765/health' -TimeoutSec $HealthTimeoutSeconds
  } catch { return $null }
}

function Get-PortOwners([int]$port) {
  return @(Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue |
    ForEach-Object { $_.OwningProcess } | Sort-Object -Unique)
}

function Test-Listen([int]$port) {
  return @(Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue).Count -gt 0
}

function Get-RecentRestarts {
  if (-not (Test-Path -LiteralPath $history)) { return @() }
  $cut = (Get-Date).AddHours(-1)
  $rows = @()
  foreach ($ln in (Get-Content -LiteralPath $history -ErrorAction SilentlyContinue)) {
    $t = [datetime]::MinValue
    if ([datetime]::TryParse($ln, [ref]$t) -and $t -gt $cut) { $rows += $t }
  }
  return $rows
}

function Add-RestartStamp {
  try { Add-Content -LiteralPath $history -Value ((Get-Date).ToString('s')) -Encoding UTF8 } catch { }
}

# ---- 0) never run twice at the same time -------------------------------------
$mutex = New-Object System.Threading.Mutex($false, 'Global\MungchiBridgeWatchdog')
$haveMutex = $false
try { $haveMutex = $mutex.WaitOne(0) } catch { $haveMutex = $false }
if (-not $haveMutex) {
  L 'skip: another watchdog instance is running'
  if ($Status) { 'watchdog:busy' }
  exit 0
}

try {
  $p8770 = Get-PortOwners 8770
  if ($Status) {
    $h0 = Get-BridgeHealth
    if ($h0) { 'bridge=up tunnel=' + $h0.tunnel.state + ' 8770=' + ($p8770 -join ',') }
    else { 'bridge=down 8765listen=' + (Test-Listen 8765) + ' 8770=' + ($p8770 -join ',') }
    exit 0
  }

  # ---- 1) cooldown: a restart already ran (or is running) --------------------
  if (Test-Path -LiteralPath $lock) {
    $age = ((Get-Date) - (Get-Item -LiteralPath $lock).LastWriteTime).TotalSeconds
    if ($age -lt $CooldownSeconds) {
      L ('skip: cooldown (lock age {0:N0}s < {1}s)' -f $age, $CooldownSeconds)
      exit 0
    }
    Remove-Item -LiteralPath $lock -ErrorAction SilentlyContinue
  }

  # ---- 2) probe the bridge ---------------------------------------------------
  $startedAt = Get-Date
  $h = Get-BridgeHealth
  $tunnelState = ''
  if ($h) { $tunnelState = [string]$h.tunnel.state }

  if ($h -and $tunnelState -eq 'ok') {
    L ('ok: bridge up, tunnel ok (uptime {0:N0}s)' -f [double]$h.uptime_seconds)
    exit 0
  }

  # ---- 2b) check-only: decide and log, never touch anything -----------------
  if ($CheckOnly) {
    $what = 'inspect'
    if (-not $h -and -not (Test-Listen 8765)) { $what = 'restart the bridge (8765 not listening)' }
    elseif (-not $h) { $what = 'restart the bridge (8765 listening but not answering)' }
    elseif ($tunnelState -eq 'lost' -or $tunnelState -eq 'mismatch') { $what = 'reopen the tunnel' }
    L ('check-only: bridge=' + $(if ($h) { [string]$h.bridge.state } else { 'down' }) +
       ' tunnel=' + $(if ($tunnelState) { $tunnelState } else { 'n/a' }) + ' -> would ' + $what)
    exit 0
  }

  if ($h -and ($tunnelState -eq 'lost' -or $tunnelState -eq 'mismatch')) {
    # tunnel only - do not touch the bridge process
    $body = '{}'
    $headers = @{ 'ngrok-skip-browser-warning' = 'true'; 'X-Office-Client' = 'mungchi-office' }
    if (Test-Path -LiteralPath $secret) {
      $headers['Authorization'] = 'Bearer ' + ((Get-Content -LiteralPath $secret -Raw).Trim())
    }
    try {
      $r = Invoke-RestMethod -Uri 'http://127.0.0.1:8765/api/tunnel/restart' -Method Post -Body $body `
             -ContentType 'application/json' -Headers $headers -TimeoutSec 10
      L ('tunnel reopen requested: ' + ($r | ConvertTo-Json -Compress))
    } catch {
      L ('tunnel reopen failed: ' + $_.Exception.Message)
    }
    exit 0
  }

  if ($h -and $tunnelState -ne 'ok') {
    L ('bridge up, tunnel state ' + $tunnelState + ' - nothing safe to do locally')
    exit 0
  }

  # ---- 3) bridge is not answering - decide whether it is really down ---------
  $listening = Test-Listen 8765
  L ('probe failed: listening=' + $listening + ' 8770pids=' + ($p8770 -join ','))

  # startup grace: a launcher that just started is "coming up", not "dead"
  $young = @(Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" |
    Where-Object { $_.CommandLine -match 'launch_office\.py' -and $_.CreationDate -gt $startedAt.AddSeconds(-$CooldownSeconds) })
  if ($young.Count -gt 0) {
    L 'skip: launcher started less than CooldownSeconds ago - giving it time'
    exit 0
  }

  # storm guard
  $recent = @(Get-RecentRestarts)
  if ($recent.Count -ge $MaxRestartsPerHour) {
    L ('give up: ' + $recent.Count + ' restarts in the last hour (max ' + $MaxRestartsPerHour + ') - needs a human')
    exit 2
  }

  if ($CheckOnly) {
    L 'check-only: would restart the bridge now (nothing was touched)'
    exit 0
  }
  # ---- 4) restart: only the 8765 side ----------------------------------------
  Set-Content -LiteralPath $lock -Value ((Get-Date).ToString('s')) -Encoding UTF8
  L '=== restart start ==='

  $targets = @()
  $targets += @(Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" |
    Where-Object { $_.CommandLine -match 'launch_office\.py|pc_office_server\.py' })
  $targets += @(Get-CimInstance Win32_Process -Filter "Name='ngrok.exe'" |
    Where-Object { $_.CommandLine -match '127\.0\.0\.1:8765' })
  $targets += @(Get-PortOwners 8765 | ForEach-Object {
      Get-CimInstance Win32_Process -Filter ('ProcessId=' + $_) -ErrorAction SilentlyContinue })

  $seen = @{}
  foreach ($p in @($targets | Where-Object { $_ } | Sort-Object ProcessId)) {
    $pid1 = [int]$p.ProcessId
    if ($seen.ContainsKey($pid1)) { continue }
    $seen[$pid1] = 1
    if ($p8770 -contains $pid1) { L ('skip 8770 pid=' + $pid1); continue }
    L ('kill pid=' + $pid1 + ' name=' + $p.Name + ' :: ' + ([string]$p.CommandLine).Trim())
    try { Stop-Process -Id $pid1 -Force -ErrorAction Stop } catch { L ('  stop failed: ' + $_.Exception.Message) }
  }

  $free = $false
  for ($i = 0; $i -lt 40; $i++) {
    Start-Sleep -Seconds 1
    if (-not (Test-Listen 8765)) { $free = $true; break }
  }
  L ('port free=' + $free + ' after ' + ($i + 1) + 's')
  if (-not $free) { L 'abort: 8765 still busy'; Remove-Item -LiteralPath $lock -ErrorAction SilentlyContinue; exit 1 }

  if (-not (Test-Path -LiteralPath $bat)) { L ('abort: missing ' + $bat); Remove-Item -LiteralPath $lock -ErrorAction SilentlyContinue; exit 1 }
  Start-Process -FilePath $bat -ArgumentList '--no-open' -WorkingDirectory $repo -WindowStyle Minimized
  Add-RestartStamp
  L 'launcher spawned'

  $ok = $false
  for ($i = 0; $i -lt [int]($StartupWaitSeconds / 2); $i++) {
    Start-Sleep -Seconds 2
    $h2 = Get-BridgeHealth
    if ($h2) {
      L ('recovered: uptime=' + [math]::Round([double]$h2.uptime_seconds, 1) + ' version=' + $h2.version +
         ' bridge=' + $h2.bridge.state + ' tunnel=' + $h2.tunnel.state)
      $ok = $true
      break
    }
  }
  if (-not $ok) { L 'FAILED: bridge did not answer within ' + $StartupWaitSeconds + 's - needs a human' }
  # keep the lock: its age is the cooldown for the next run
  Set-Content -LiteralPath $lock -Value ((Get-Date).ToString('s')) -Encoding UTF8
  L ('8770 after restart pids=' + ((Get-PortOwners 8770) -join ','))
  L '=== restart done ==='
  if (-not $ok) { exit 1 }
  exit 0
}
finally {
  if ($haveMutex) { try { $mutex.ReleaseMutex() } catch { } }
  try { $mutex.Dispose() } catch { }
}
