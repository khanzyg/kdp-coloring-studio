# Mungchi bridge watchdog (2026-12-11)
# Purpose: keep the PC office bridge (127.0.0.1:8765) and its ngrok tunnel alive.
#   * /health answers + tunnel.state ok                 -> nothing to do
#   * /health answers + tunnel lost/mismatch            -> ask the bridge to reopen the tunnel
#                                                          (local only), then re-look; if it does not
#                                                          come back -> restart the 8765 side
#   * /health answers + tunnel off/unknown (agent gone
#     or a stuck ngrok session)                         -> the public url is checked from the PC:
#                                                          dead twice in a row -> restart the 8765 side
#   * /health does not answer                           -> restart the 8765 side
#
# Scope guards (port 8770, revenue control room, is never touched):
#   * python candidates: CommandLine matches launch_office.py or pc_office_server.py only
#   * ngrok candidates: CommandLine matches 127.0.0.1:8765 only
#   * 8765 listener owner: killed only when its image name is python/pythonw/ngrok
#   * second net: any PID in the 8770 listener set is skipped, 8770 pids logged before/after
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
  [int]$StartupWaitSeconds = 120,
  [int]$PublicUrlStrikesToRestart = 2
)

$ErrorActionPreference = 'Continue'
$here    = $MyInvocation.MyCommand.Path
$repo    = Split-Path -Parent (Split-Path -Parent $here)
$log     = Join-Path $repo '_work\bridge_watchdog.log'
$lock    = Join-Path $repo '_work\bridge_watchdog.lock'
$history = Join-Path $repo '_work\bridge_watchdog.history'
$strike  = Join-Path $repo '_work\bridge_watchdog.strikes'
$secret  = Join-Path $repo '.office_bridge.secret'
$tunnelF = Join-Path $repo '.office_bridge.tunnel'
$ngrokCfg = Join-Path $repo '.office_ngrok.json'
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

function Get-NgrokAgents {
  return @(Get-CimInstance Win32_Process -Filter "Name='ngrok.exe'" |
    Where-Object { $_.CommandLine -match '127\.0\.0\.1:8765' })
}

function Get-ExpectedUrl {
  # 1) 마지막으로 열렸던 공개 주소  2) 고정 도메인 설정(.office_ngrok.json, 터널이 죽어도 남는다)
  # 3) 살아 있는 ngrok 커맨드라인의 --url=
  $url = ''
  if (Test-Path -LiteralPath $tunnelF) {
    try {
      $lines = @((Get-Content -LiteralPath $tunnelF -Raw) -split "`n" | Where-Object { $_.Trim() })
      if ($lines.Count -gt 0) { $url = $lines[$lines.Count - 1].Trim() }
    } catch { }
  }
  if (-not $url -and (Test-Path -LiteralPath $ngrokCfg)) {
    try {
      $cfg = Get-Content -LiteralPath $ngrokCfg -Raw | ConvertFrom-Json
      $dom = [string]$cfg.domain
      if ($dom.Trim()) { $url = 'https://' + $dom.Trim() }
    } catch { }
  }
  if (-not $url) {
    $agents = Get-NgrokAgents
    foreach ($a in $agents) {
      $m = [regex]::Match([string]$a.CommandLine, '--url=(\S+)')
      if ($m.Success) { $url = $m.Groups[1].Value.Trim(); break }
    }
  }
  return $url
}

function Test-PublicUrl([string]$url) {
  if (-not $url) { return $false }
  $target = $url.Trim().TrimEnd('/')
  if ($target -notmatch '^https?://') { $target = 'https://' + $target }
  $target = $target + '/health'
  try {
    $resp = Invoke-WebRequest -Uri $target -TimeoutSec 6 -UseBasicParsing
    $body = [string]$resp.Content
    return ($resp.StatusCode -ge 200 -and $resp.StatusCode -lt 300 -and $body.TrimStart().StartsWith('{'))
  } catch { return $false }
}

function Get-Strikes {
  if (-not (Test-Path -LiteralPath $strike)) { return 0 }
  $n = 0
  try {
    $txt = ((Get-Content -LiteralPath $strike -Raw) -replace '\s', '')
    if (-not [int]::TryParse($txt, [ref]$n)) { $n = 0 }
  } catch { $n = 0 }
  return $n
}

function Set-Strikes([int]$n) {
  try { Set-Content -LiteralPath $strike -Value ([string]$n) -Encoding UTF8 } catch { }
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

function Get-ActionPlan($health, [string]$tunnelState, [bool]$listening, [string]$url, [int]$agents) {
  if ($health -and $tunnelState -eq 'ok') { return 'nothing (healthy)' }
  if ($health -and ($tunnelState -eq 'lost' -or $tunnelState -eq 'mismatch')) { return 'reopen the tunnel, then restart if it stays down' }
  if ($health) {
    if (Test-PublicUrl $url) { return 'nothing (public url answers)' }
    if (-not $url -and $agents -eq 0) { return 'nothing (no tunnel expected)' }
    return 'restart the bridge on the next run (public url not answering)'
  }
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
    if ($h0) { 'bridge=up tunnel=' + $h0.tunnel.state + ' strikes=' + (Get-Strikes) + ' 8770=' + ($p8770 -join ',') }
    else { 'bridge=down 8765listen=' + (Test-Listen 8765) + ' 8770=' + ($p8770 -join ',') }
    exit 0
  }

  # ---- CheckOnly: decide and log only (no kill, no POST, no lock change) ----
  if ($CheckOnly) {
    $h1 = Get-BridgeHealth
    $ts1 = ''
    if ($h1) { $ts1 = [string]$h1.tunnel.state }
    $plan = Get-ActionPlan $h1 $ts1 (Test-Listen 8765) (Get-ExpectedUrl) ((Get-NgrokAgents).Count)
    L ('check-only: ' + $plan + ' (strikes=' + (Get-Strikes) + ')')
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
    Set-Strikes 0
    exit 0
  }

  $expectedUrl = Get-ExpectedUrl
  $agents = Get-NgrokAgents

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
      Set-Strikes 0
      exit 0
    }
    L 'tunnel reopen did not take effect - restarting the 8765 side'
  } elseif ($h -and $tunnelState -ne 'ok') {
    # off/unknown - the ngrok agent is usually gone, or a stuck session holds the domain.
    # 2026-12-11 08:47 실측: ngrok 을 죽이면 공개 주소가 404 ERR_NGROK_3200 이 되고 상태는 off/unknown.
    if (-not $expectedUrl -and $agents.Count -eq 0) {
      L ('bridge up, tunnel ' + $tunnelState + ', no expected url and no agent - local-only run, nothing to do')
      exit 0
    }
    if (Test-PublicUrl $expectedUrl) {
      L ('bridge up, tunnel ' + $tunnelState + ' but the public url answers - nothing to do')
      Set-Strikes 0
      exit 0
    }
    $n = (Get-Strikes) + 1
    Set-Strikes $n
    if ($n -lt $PublicUrlStrikesToRestart) {
      L ('public url not answering (strike ' + $n + '/' + $PublicUrlStrikesToRestart + ', state ' + $tunnelState + ') - restarting on the next run')
      exit 0
    }
    L ('public url not answering (strike ' + $n + ', state ' + $tunnelState + ', expected ' + $expectedUrl + ') - restarting the 8765 side')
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

  Set-Content -LiteralPath $lock -Value ((Get-Date).ToString('s')) -Encoding UTF8
  L '=== restart start ==='

  $targets = @()
  $targets += @(Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" |
    Where-Object { $_.CommandLine -match 'launch_office\.py|pc_office_server\.py' })
  $targets += @(Get-NgrokAgents)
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
  Set-Strikes 0
  L 'launcher spawned'

  $ok = $false
  for ($i = 0; $i -lt [int]($StartupWaitSeconds / 2); $i++) {
    Start-Sleep -Seconds 2
    $h3 = Get-BridgeHealth
    if ($h3) {
      L ('recovered: uptime=' + [math]::Round([double]$h3.uptime_seconds, 1) + ' version=' + $h3.version +
         ' bridge=' + $h3.bridge.state + ' tunnel=' + $h3.tunnel.state)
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
