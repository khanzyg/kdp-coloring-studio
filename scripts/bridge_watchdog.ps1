# Mungchi bridge watchdog (2026-12-11)
# Purpose: keep the PC office bridge (127.0.0.1:8765) and its ngrok tunnel alive.
#   * /health answers and tunnel.state == ok     -> nothing to do
#   * /health answers but tunnel lost/mismatch   -> ask the bridge to reopen the tunnel (local only),
#                                                   and if that does not take effect, restart the 8765 side
#   * /health answers, tunnel unknown, but no ngrok agent for 8765 -> restart the 8765 side
#   * /health does not answer                    -> clean the 8765 side and start it again
#
# Scope guards (port 8770, revenue control room, is never touched):
#   * python candidates: CommandLine matches launch_office.py or pc_office_server.py only
#   * ngrok candidates: CommandLine matches 127.0.0.1:8765 only
#   * 8765 listener owner: killed only when its image name is python/pythonw/ngrok
#   * second net: any PID in the 8770 listener set is skipped, and 8770 pids are logged before/after
#
# Duplicate-run guards:
#   1) named mutex (best effort - a mutex problem never silences the watchdog)
#   2) lock file   (a restart within the last CooldownSeconds blocks another one)
#   3) startup grace (a launcher younger than CooldownSeconds means "starting", not "dead")
#   4) storm guard (at most MaxRestartsPerHour restarts per hour, then it asks for a human)
#
# Every decision goes to _work\bridge_watchdog.log (trimmed to 512 KB).
#
# Usage:
#   powershell -NoProfile -ExecutionPolicy Bypass -File scripts\bridge_watchdog.ps1
#   ... -CheckOnly   # decide and log only: no process killed, no tunnel request, no lock change
#   ... -Status      # print one line, write nothing

param(
  [switch]$CheckOnly,
  [switch]$Status,
  [int]$CooldownSeconds = 90,
  [int]$MaxRestartsPerHour = 3,
  [int]$HealthTimeoutSeconds = 4,
  [int]$StartupWaitSeconds = 120
)

$ErrorActionPreference = 'Continue'
$here    = $MyInvocation.MyCommand.Path
$repo    = Split-Path -Parent (Split-Path -Parent $here)
$log     = Join-Path $repo '_work\bridge_watchdog.log'
$lock    = Join-Path $repo '_work\bridge_watchdog.lock'
$history = Join-Path $repo '_work\bridge_watchdog.history'
$secret  = Join-Path $repo '.office_bridge.secret'
$tunnelFile = Join-Path $repo '.office_bridge.tunnel'
$bat     = Join-Path $repo 'scripts\start_office_bridge.bat'

function L([string]$m) {
  if ($Status) { return }
  try {
    Add-Content -LiteralPath $log -Value ((Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + ' ' + $m) -Encoding UTF8
    $f = Get-Item -LiteralPath $log -ErrorAction SilentlyContinue
    if ($f -and $f.Length -gt 512KB) {
      $keep = Get-Content -LiteralPath $log -Tail 800
      Set-Content -LiteralPath $log -Value $keep -Encoding UTF8
    }
  } catch { }
}

function Get-BridgeHealth {
  try { return Invoke-RestMethod -Uri 'http://127.0.0.1:8765/health' -TimeoutSec $HealthTimeoutSeconds }
  catch { return $null }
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

function Get-ActionPlan($health, [string]$tunnelState, [bool]$listening) {
  if ($health -and $tunnelState -eq 'ok') { return 'nothing (healthy)' }
  if ($health -and ($tunnelState -eq 'lost' -or $tunnelState -eq 'mismatch')) { return 'reopen the tunnel' }
  if ($health) { return 'nothing (tunnel state ' + $tunnelState + ' is not ours to fix)' }
  if ($listening) { return 'restart the bridge (8765 listening but not answering)' }
  return 'restart the bridge (8765 not listening)'
}

# ---- mutex: best effort -------------------------------------------------------
$mutex = $null
$haveMutex = $false
$mutexOk = $false
try {
  $mutex = New-Object System.Threading.Mutex($false, 'Global\MungchiBridgeWatchdog')
  $haveMutex = $mutex.WaitOne(0)
  $mutexOk = $true
} catch {
  L ('warn: mutex unavailable (' + $_.Exception.Message + ') - continuing without it')
}
if ($mutexOk -and -not $haveMutex) {
  if ($Status) { 'watchdog:busy' } else { L 'skip: another watchdog instance is running' }
  exit 0
}

try {
  $p8770 = Get-PortOwners 8770

  # ---- Status: print only, change nothing -----------------------------------
  if ($Status) {
    $h0 = Get-BridgeHealth
    if ($h0) { 'bridge=up tunnel=' + $h0.tunnel.state + ' 8770=' + ($p8770 -join ',') }
    else { 'bridge=down 8765listen=' + (Test-Listen 8765) + ' 8770=' + ($p8770 -join ',') }
    exit 0
  }

  # ---- CheckOnly: decide and log only (no kill, no POST, no lock change) ----
  if ($CheckOnly) {
    $h1 = Get-BridgeHealth
    $ts1 = ''
    if ($h1) { $ts1 = [string]$h1.tunnel.state }
    $plan = Get-ActionPlan $h1 $ts1 (Test-Listen 8765)
    if ($h1 -and $ts1 -ne 'ok') {
      $ag1 = @(Get-CimInstance Win32_Process -Filter "Name='ngrok.exe'" |
        Where-Object { $_.CommandLine -match '127\.0\.0\.1:8765' })
      $url1 = ''
      if (Test-Path -LiteralPath $tunnelFile) {
        try { $url1 = ((Get-Content -LiteralPath $tunnelFile -Raw) -split "`n" | Where-Object { $_.Trim() } | Select-Object -Last 1).Trim() } catch { }
      }
      if ($ag1.Count -eq 0 -and $url1) { $plan = 'restart the bridge (tunnel ' + $ts1 + ', no ngrok agent for 8765)' }
    }
    L ('check-only: ' + $plan)
    exit 0
  }

  # ---- cooldown: a restart ran (or is running) ------------------------------
  if (Test-Path -LiteralPath $lock) {
    $age = ((Get-Date) - (Get-Item -LiteralPath $lock).LastWriteTime).TotalSeconds
    if ($age -lt $CooldownSeconds) {
      L ('skip: cooldown (lock age {0:N0}s < {1}s)' -f $age, $CooldownSeconds)
      exit 0
    }
    Remove-Item -LiteralPath $lock -ErrorAction SilentlyContinue
  }

  # ---- probe ----------------------------------------------------------------
  $startedAt = Get-Date
  $h = Get-BridgeHealth
  $tunnelState = ''
  if ($h) { $tunnelState = [string]$h.tunnel.state }

  if ($h -and $tunnelState -eq 'ok') {
    L ('ok: bridge up, tunnel ok (uptime {0:N0}s)' -f [double]$h.uptime_seconds)
    exit 0
  }

  # 읽어 둔 공개 주소가 있으면 "터널이 있어야 하는 환경"이다 — 이 판단이 off/unknown 에도 통한다.
  $expectedUrl = ''
  if (Test-Path -LiteralPath $tunnelFile) {
    try { $expectedUrl = ((Get-Content -LiteralPath $tunnelFile -Raw) -split "`n" | Where-Object { $_.Trim() } | Select-Object -Last 1).Trim() } catch { }
  }

  if ($h -and ($tunnelState -eq 'lost' -or $tunnelState -eq 'mismatch')) {
    # tunnel only - the bridge process is left alone. Ask the bridge to reopen the tunnel,
    # then look again: if it does not come back, restart the whole 8765 side below.
    $headers = @{ 'ngrok-skip-browser-warning' = 'true'; 'X-Office-Client' = 'mungchi-office' }
    if (Test-Path -LiteralPath $secret) {
      $headers['Authorization'] = 'Bearer ' + ((Get-Content -LiteralPath $secret -Raw).Trim())
    }
    try {
      $r = Invoke-RestMethod -Uri 'http://127.0.0.1:8765/api/tunnel/restart' -Method Post -Body '{}' `
             -ContentType 'application/json' -Headers $headers -TimeoutSec 10
      L ('tunnel reopen requested: ' + ($r | ConvertTo-Json -Compress))
    } catch {
      L ('tunnel reopen failed: ' + $_.Exception.Message)
    }
    Start-Sleep -Seconds 15
    $h2 = Get-BridgeHealth
    if ($h2 -and [string]$h2.tunnel.state -eq 'ok') {
      L 'tunnel reopened - bridge left running'
      exit 0
    }
    L 'tunnel reopen did not take effect - restarting the 8765 side'
  } elseif ($h -and $tunnelState -ne 'ok') {
    # off/unknown — 터널 에이전트 자체가 사라진 경우가 대부분이다(2026-12-11 08:47 실측:
    # ngrok 을 죽이면 공개 주소가 404 ERR_NGROK_3200 이 되고 상태는 unknown 이 된다).
    # 공개 주소를 읽어 둔 환경에서 ngrok 에이전트가 없으면 8765 쪽 전체를 재기동한다.
    $agents = @(Get-CimInstance Win32_Process -Filter "Name='ngrok.exe'" |
      Where-Object { $_.CommandLine -match '127\.0\.0\.1:8765' })
    if ($agents.Count -gt 0) {
      L ('bridge up, tunnel ' + $tunnelState + ' but the ngrok agent is running - nothing safe to do here')
      exit 0
    }
    if (-not $expectedUrl) {
      L ('bridge up, tunnel ' + $tunnelState + ', no expected url - local-only run, nothing to do')
      exit 0
    }
    L ('tunnel agent missing (expected ' + $expectedUrl + ', state ' + $tunnelState + ') - restarting the 8765 side')
  }

  # ---- restart the 8765 side -------------------------------------------------
  $listening = Test-Listen 8765
  L ('restarting: listening=' + $listening + ' 8770pids=' + ($p8770 -join ','))

  $young = @(Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" |
    Where-Object { $_.CommandLine -match 'launch_office\.py' -and $_.CreationDate -gt $startedAt.AddSeconds(-$CooldownSeconds) })
  if ($young.Count -gt 0) {
    L 'skip: launcher started less than CooldownSeconds ago - giving it time'
    exit 0
  }

  $recent = @(Get-RecentRestarts)
  if ($recent.Count -ge $MaxRestartsPerHour) {
    L ('give up: ' + $recent.Count + ' restarts in the last hour (max ' + $MaxRestartsPerHour + ') - needs a human')
    exit 2
  }

  # ---- restart: only the 8765 side ------------------------------------------
  Set-Content -LiteralPath $lock -Value ((Get-Date).ToString('s')) -Encoding UTF8
  L '=== restart start ==='

  $targets = @()
  $targets += @(Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" |
    Where-Object { $_.CommandLine -match 'launch_office\.py|pc_office_server\.py' })
  $targets += @(Get-CimInstance Win32_Process -Filter "Name='ngrok.exe'" |
    Where-Object { $_.CommandLine -match '127\.0\.0\.1:8765' })
  foreach ($owner in (Get-PortOwners 8765)) {
    $proc = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $owner) -ErrorAction SilentlyContinue
    if (-not $proc) { continue }
    if ($proc.Name -notmatch '^(python|pythonw|ngrok)\.exe$') {
      L ('skip listener pid=' + $owner + ' name=' + $proc.Name + ' (not a bridge process - needs a human)')
      continue
    }
    $targets += $proc
  }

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
  if (-not $free) {
    L 'abort: 8765 still busy - needs a human'
    Remove-Item -LiteralPath $lock -ErrorAction SilentlyContinue
    exit 1
  }

  if (-not (Test-Path -LiteralPath $bat)) {
    L ('abort: missing ' + $bat)
    Remove-Item -LiteralPath $lock -ErrorAction SilentlyContinue
    exit 1
  }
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
  if (-not $ok) { L ('FAILED: bridge did not answer within ' + $StartupWaitSeconds + 's - needs a human') }
  Set-Content -LiteralPath $lock -Value ((Get-Date).ToString('s')) -Encoding UTF8
  L ('8770 after restart pids=' + ((Get-PortOwners 8770) -join ','))
  L '=== restart done ==='
  if (-not $ok) { exit 1 }
  exit 0
}
finally {
  if ($mutex) {
    if ($haveMutex) { try { $mutex.ReleaseMutex() } catch { } }
    try { $mutex.Dispose() } catch { }
  }
}
