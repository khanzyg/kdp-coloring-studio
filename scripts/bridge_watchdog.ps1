# Mungchi bridge watchdog (2026-12-11)
# Purpose: keep the PC office bridge (127.0.0.1:8765) and its public tunnel alive.
# Tunnel priority: 1 Tailscale Funnel -> 2 ngrok fixed domain -> 3 Cloudflare quick tunnel (emergency).
#   * /ping checks liveness. Older bridges use /health after a 404.
#   * /health?lite=1 reports tunnel state without running CLI version probes.
#   * A listening bridge needs consecutive probe failures before a restart.
#   * A lost/mismatched tunnel gets a reopen attempt. Off/unknown tunnels use
#     the public URL and a separate strike counter.
#   * Restart only after the server atomically confirms idle and closes job intake.
#     Force acknowledged remaining bridge processes child-first, protecting the 8770 tree.
#   * Exception: after UnresponsiveStrikesToForceRestart unresponsive runs in a row, a bridge that
#     cannot answer at all is stopped without approval, but only its verified 8765 process tree.
#     Any HTTP answer (409 busy, 401, 5xx) still defers.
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
  [ValidatePattern('^[0-9a-f]{40}$')][string]$DeployCommit,
  [int]$CooldownSeconds = 90,
  [int]$MaxRestartsPerHour = 3,
  [int]$HealthTimeoutSeconds = 4,
  [int]$StartupWaitSeconds = 120,
  [int]$PublicUrlStrikesToRestart = 2,
  [ValidateRange(1, 300)][int]$LiteHealthTimeoutSeconds = 15,
  [ValidateRange(1, 100)][int]$ProbeStrikesToRestart = 2,
  [ValidateRange(1, 100)][int]$UnresponsiveStrikesToForceRestart = 2,
  [ValidateRange(0, 300)][int]$GracefulWaitSeconds = 15
)

$ErrorActionPreference = 'Continue'
$here    = $MyInvocation.MyCommand.Path
$repo    = Split-Path -Parent (Split-Path -Parent $here)
# Deployment can be invoked from a verified release worktree. Operate only on its primary checkout.
if ($DeployCommit) {
  $common = git -C $repo rev-parse --path-format=absolute --git-common-dir
  if ($LASTEXITCODE -ne 0 -or -not $common) { throw 'Cannot resolve primary checkout' }
  $repo = Split-Path -Parent $common
}
if (Test-Path -LiteralPath "$repo\_work\migration\publish.pending" -ErrorAction Stop) { return }
$log     = Join-Path $repo '_work\bridge_watchdog.log'
$lock    = Join-Path $repo '_work\bridge_watchdog.lock'
$history = Join-Path $repo '_work\bridge_watchdog.history'
$strike  = Join-Path $repo '_work\bridge_watchdog.strikes'
$probeStrike = Join-Path $repo '_work\bridge_watchdog.probe_strikes'
$listenStrike = Join-Path $repo '_work\bridge_watchdog.listen_strikes'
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

function Start-BridgeHidden {
  # 브리지를 '창이 1픽셀도 뜨지 않는' 상태로 띄운다(2026-12-12).
  #   Start-Process -WindowStyle Hidden 만으로는 cmd 콘솔이 잠깐 보이는 경우가 있다
  #   (창을 숨김 상태로 '생성'하는 게 아니라, 만들어 놓고 숨기는 중간 상태가 노출됨).
  #   wscript.exe 는 콘솔이 없고, WshShell.Run 의 창 스타일 0 은 자식 콘솔을
  #   처음부터 숨김 상태로 만든다. 그래서 run_hidden.vbs 를 한 단계 끼워 띄운다.
  $launchArgs = @('--no-open')
  if ($DeployCommit) { $launchArgs += '--no-update' }
  $vbs = Join-Path $repo 'scripts\run_hidden.vbs'
  $wscript = Join-Path $env:SystemRoot 'System32\wscript.exe'
  if ((Test-Path -LiteralPath $vbs) -and (Test-Path -LiteralPath $wscript)) {
    Start-Process -FilePath $wscript -ArgumentList (@('//nologo', ('"' + $vbs + '"'), ('"' + $bat + '"')) + $launchArgs) `
      -WorkingDirectory $repo -WindowStyle Hidden -ErrorAction Stop
    return
  }
  # 폴백: 예전 방식(콘솔이 아주 짧게 보일 수 있음)
  Start-Process -FilePath $bat -ArgumentList $launchArgs -WorkingDirectory $repo -WindowStyle Hidden -ErrorAction Stop
}

function Get-BridgeProbe {
  $probe = @{ Alive = $false; Health = $null; Mode = 'skipped'; PingMs = 0; Error = '' }
  $watch = [Diagnostics.Stopwatch]::StartNew()
  $base = 'http://127.0.0.1:8765'
  try {
    $ping = Invoke-RestMethod -Uri "$base/ping" -TimeoutSec $HealthTimeoutSeconds -MaximumRedirection 0 -ErrorAction Stop
    if (-not $ping.ok -or $ping.service -ne 'mungchi-pc-office-bridge') { throw 'invalid ping payload' }
    $probe.Alive = $true
    $probe.Mode = 'lite'
  } catch {
    if ([int]$_.Exception.Response.StatusCode -eq 404) {
      $probe.Mode = 'legacy'
      L 'ping 미지원 → /health 넓은 타임아웃'
    } else {
      $probe.Error = $_.Exception.Message
    }
  } finally { $probe.PingMs = $watch.ElapsedMilliseconds }
  if ($probe.Mode -ne 'skipped') {
    $path = if ($probe.Mode -eq 'legacy') { '/health' } else { '/health?lite=1' }
    try {
      $health = Invoke-RestMethod -Uri ($base + $path) -TimeoutSec $LiteHealthTimeoutSeconds -MaximumRedirection 0 -ErrorAction Stop
      if (-not $health.ok -or $health.service -ne 'mungchi-pc-office-bridge') { throw 'invalid health payload' }
      $probe.Health = $health
      $probe.Alive = $true
    } catch { $probe.Error = $_.Exception.Message }
  }
  return $probe
}

function Get-Listeners {
  # A failed inventory must never be interpreted as a free port or an empty protection set.
  Get-NetTCPConnection -State Listen -ErrorAction Stop |
    Where-Object { $_.LocalPort -in 8765,8770 }
}

function Get-PortOwners([int]$port) {
  Get-Listeners | Where-Object LocalPort -eq $port | Select-Object -ExpandProperty OwningProcess -Unique
}

function Test-Listen([int]$port) { return @(Get-PortOwners $port).Count -gt 0 }

# 8765 를 대상으로 하는 ngrok 표기 전부: 127.0.0.1:8765 · localhost:8765 · [::1]:8765 · `ngrok http 8765`.
# 18765·8770·다른 포트는 맞지 않는다.
$ngrok8765 = '(?:(?<=[\s"])|(?<=//))(?:(?:127\.0\.0\.1|localhost|\[::1\]):)?8765(?=["\s/]|$)'
# 8765 를 대상으로 하는 cloudflared quick tunnel 만: --url(=|공백) http://(127.0.0.1|localhost|[::1]):8765.
# 8770·다른 포트·다른 호스트·named tunnel(`cloudflared tunnel run ...`)은 맞지 않는다.
$cloudflared8765 = '(?:(?<=\s))tunnel\s+(?!run(?:\s|$))(?:.*\s)?--url(?:\s+|=)"?http://(?:127\.0\.0\.1|localhost|\[::1\]):8765/?(?:"|\s|$)'

function Get-NgrokAgents {
  return @(Get-CimInstance Win32_Process -Filter "Name='ngrok.exe'" |
    Where-Object { $_.Name -eq 'ngrok.exe' -and $_.CommandLine -match $ngrok8765 })
}

function Clear-OrphanNgrok {
  # 안전 규칙(P3-S13): ① 8765 대상 ngrok.exe 만 후보 ② 살아 있는 브리지 소유(부모가 살아 있는
  # launch_office/office_tunnel_failover/pc_office_server 파이썬)는 제외 ③ 8770 수신 프로세스와 그 자식은
  # 절대 제외 ④ 실패해도 재시작 경로를 막지 않는다(로그 한 줄).
  try {
    $protected = @(Get-PortOwners 8770 | ForEach-Object { [int]$_ })
    $killed = @()
    foreach ($agent in (Get-NgrokAgents)) {
      $id = [int]$agent.ProcessId
      $parentId = [int]$agent.ParentProcessId
      if ($protected -contains $id -or $protected -contains $parentId) { continue }
      $parent = if ($parentId -gt 0) {
        Get-CimInstance Win32_Process -Filter ('ProcessId=' + $parentId) -ErrorAction SilentlyContinue
      } else { $null }
      if ($parent -and $parent.CreationDate -and $agent.CreationDate -and
          $parent.CreationDate -le $agent.CreationDate -and
          $parent.Name -match '^(python|pythonw)\.exe$' -and
          $parent.CommandLine -match '(?:launch_office|office_tunnel_failover|pc_office_server)\.py') { continue }
      try {
        Stop-Process -Id $id -Force -ErrorAction Stop
        $killed += $id
      } catch { L ('orphan ngrok stop failed pid=' + $id + ': ' + $_.Exception.Message) }
    }
    if ($killed.Count) { L ('orphan ngrok cleared pids=' + ($killed -join ',')) }
  } catch { L ('orphan ngrok cleanup skipped: ' + $_.Exception.Message) }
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

# Return only an HTTPS origin. No credentials, path, query or extra CLI arguments.
function ConvertTo-TunnelPublishUrl([string]$value, [switch]$FromConfig) {
  $value = $value.Trim().ToLowerInvariant()
  if ($FromConfig) { $value = 'https://' + ($value -creplace '\Ahttps?://', '') }
  $label = '[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?'
  if ($value -cmatch "\Ahttps://($label(?:\.$label)+)/?\z" -and $Matches[1].Length -le 253) {
    return 'https://' + $Matches[1]
  }
}

function Invoke-TunnelPublish {
  $ErrorActionPreference = 'Stop'
  $result = 'skipped'
  $child = $null
  try {
    # Read only the current file, including any change made by managed failover.
    if (-not (Test-Path -LiteralPath $tunnelF -PathType Leaf)) { return }
    $url = ConvertTo-TunnelPublishUrl ([IO.File]::ReadAllText($tunnelF))
    if (-not $url) { return }
    $fixed = ConvertTo-TunnelPublishUrl $env:NGROK_DOMAIN -FromConfig
    if (-not $fixed -and (Test-Path -LiteralPath $ngrokCfg -PathType Leaf)) {
      try {
        $domain = ([IO.File]::ReadAllText($ngrokCfg) | ConvertFrom-Json).domain
        $fixed = ConvertTo-TunnelPublishUrl $domain -FromConfig
      } catch { }
    }
    # Priority: 1 tailscale (Funnel) -> 2 ngrok -> 3 cloudflared (emergency) -> ssh.
    if ($url -cmatch '\.ts\.net\z') { $provider = 'tailscale' }
    elseif ($url -ceq $fixed -or $url -cmatch '\.ngrok(?:-free)?\.(?:app|dev)\z') { $provider = 'ngrok' }
    elseif ($url -cmatch '\Ahttps://(?!api\.|www\.)[a-z0-9-]+\.trycloudflare\.com\z') { $provider = 'cloudflared' }
    elseif ($url -cmatch '\Ahttps://[a-z0-9-]+\.lhr\.life\z') { $provider = 'ssh' }
    else { return }

    $result = 'failed'
    $python = Get-Command python.exe -CommandType Application | Select-Object -First 1
    $child = New-Object System.Diagnostics.Process
    $info = $child.StartInfo
    $info.FileName = $python.Source
    $info.WorkingDirectory = $repo
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.RedirectStandardOutput = $true
    $info.RedirectStandardError = $true
    $info.Arguments = "-B scripts\tunnel_state.py --publish --url $url --provider $provider"
    if ($fixed) { $info.Arguments += " --ngrok-url $fixed" }
    if (-not $child.Start()) { return }
    $child.BeginOutputReadLine()
    $child.BeginErrorReadLine()
    if (-not $child.WaitForExit(60000)) {
      $result = 'timeout'
      $child.Kill()
    } elseif ($child.ExitCode -eq 0) { $result = 'ok' }
  } catch {
    $result = 'failed'
  } finally {
    if ($child) { $child.Dispose() }
    L ('tunnel publish: ' + $result)
  }
}

function Invoke-TailscaleFunnelRecover([int]$Port = 8765) {
  $proc = $null
  try {
    $exe = $null
    $cmd = Get-Command tailscale.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($cmd -and $cmd.Source) { $exe = $cmd.Source }
    if (-not $exe) {
      foreach ($base in @($env:ProgramFiles, ${env:ProgramFiles(x86)}, $env:LOCALAPPDATA)) {
        if (-not $base) { continue }
        $candidate = Join-Path $base 'Tailscale\tailscale.exe'
        if (Test-Path -LiteralPath $candidate -PathType Leaf) { $exe = $candidate; break }
      }
    }
    if (-not $exe) {
      L 'tailscale funnel recover: tailscale.exe not found'
      return $false
    }
    $proc = Start-Process -FilePath $exe -ArgumentList @('funnel', '--bg', [string]$Port) -WindowStyle Hidden -PassThru -ErrorAction Stop
    if (-not $proc.WaitForExit(12000)) {
      try { $proc.Kill() } catch { }
      L ('tailscale funnel recover: timeout port=' + $Port)
      return $false
    }
    if ($proc.ExitCode -eq 0) {
      L ('tailscale funnel recover: ok port=' + $Port)
      return $true
    }
    L ('tailscale funnel recover: exit=' + $proc.ExitCode + ' port=' + $Port)
    return $false
  } catch {
    L ('tailscale funnel recover: error ' + $_.Exception.Message)
    return $false
  } finally {
    if ($proc) { try { $proc.Dispose() } catch { } }
  }
}

function Get-PublicUrlState([string]$url, [string]$mode) {
  if (-not $url) { return 'failed' }
  $target = $url.Trim().TrimEnd('/')
  if ($target -notmatch '^https?://') { $target = 'https://' + $target }
  $path = if ($mode -eq 'legacy') { '/health' } else { '/ping' }
  $target += $path
  try {
    $resp = Invoke-WebRequest -Uri $target -TimeoutSec $LiteHealthTimeoutSeconds -UseBasicParsing `
                -Headers @{ 'ngrok-skip-browser-warning' = '1' } -MaximumRedirection 0 -ErrorAction Stop
    if ($resp.Headers -and $resp.Headers['ngrok-error-code'] -ceq 'ERR_NGROK_6024') { return 'warning' }
    if ($resp.StatusCode -lt 200 -or $resp.StatusCode -ge 300) { return 'failed' }
    $body = ([string]$resp.Content).TrimStart()
    if ($body.StartsWith('<') -and $body -cmatch '\bERR_NGROK_6024\b') { return 'warning' }
    $payload = $body | ConvertFrom-Json -ErrorAction Stop
    if ($payload.ok -is [bool] -and $payload.ok -and $payload.service -ceq 'mungchi-pc-office-bridge') { return 'ok' }
  } catch {
    $errorResponse = $_.Exception.Response
    if ($errorResponse -and $errorResponse.Headers['ngrok-error-code'] -ceq 'ERR_NGROK_6024') {
      return 'warning'
    }
  }
  return 'failed'
}

function Invoke-IdleBridgeAction([string]$action) {
  $script:idleActionNoReply = $false
  try {
    $headers = @{ Authorization = 'Bearer ' + (Get-Content -LiteralPath $secret -Raw -ErrorAction Stop).Trim() }
    return Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:8765/api/watchdog/$action" -Method Post `
             -Headers $headers -TimeoutSec 5 -MaximumRedirection 0 -ErrorAction Stop
  } catch {
    # Avoid putting request details in the log. Legacy endpoints are never used as a fallback.
    $statusCode = [int]$_.Exception.Response.StatusCode
    # Only a transport failure counts as "no answer"; an unreadable secret or a redirect does not.
    $script:idleActionNoReply = $statusCode -eq 0 -and $_.Exception -is [Net.WebException]
    if ($statusCode -eq 409) { L ('defer ' + $action + ': bridge jobs active, queued or closing') }
    else { L ('defer ' + $action + ': idle approval unavailable (HTTP ' + $statusCode + ')') }
    return $null
  }
}

function Get-Strikes([string]$file = $strike) {
  if (-not (Test-Path -LiteralPath $file)) { return 0 }
  $n = 0
  try {
    $txt = ((Get-Content -LiteralPath $file -Raw) -replace '\s', '')
    if (-not [int]::TryParse($txt, [ref]$n)) { $n = 0 }
  } catch { $n = 0 }
  return $n
}

function Set-Strikes([int]$n, [string]$file = $strike) {
  try { Set-Content -LiteralPath $file -Value ([string]$n) -Encoding UTF8 } catch { }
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

function Get-ProcessTree($rootIds, $children, $byId) {
  $seen = @{}
  function Visit([int]$id) {
    if ($seen.ContainsKey($id) -or -not $byId.ContainsKey($id)) { return }
    $seen[$id] = $true
    $parent = $byId[$id]
    foreach ($child in $children[$id]) {
      if ($child.CreationDate -ge $parent.CreationDate) { Visit $child.ProcessId }
    }
    $parent
  }
  foreach ($id in $rootIds) { Visit $id }
}

function Get-CleanupPlan($previous) {
  $listeners = @(Get-Listeners)
  $owners = @($listeners | Where-Object LocalPort -eq 8765 | ForEach-Object { [int]$_.OwningProcess } | Select-Object -Unique)
  $protectedIds = @($listeners | Where-Object LocalPort -eq 8770 | ForEach-Object { [int]$_.OwningProcess })
  $byId = @{}
  $children = @{}
  $roots = @{}
  $bridgeServers = @{}
  $scriptRoots = @{}
  $verifiedRoots = @()
  $tunnelCandidates = @()
  $tunnelHelperRoots = @()
  # Match the Python script argument, not a filename embedded in a CLI prompt.
  $scriptsDir = [regex]::Escape((Join-Path $repo 'scripts\'))
  $scriptArg = '^(?:"[^"]+"|\S+)\s+"?' + $scriptsDir + '(?:launch_office|pc_office_server)\.py"?(?:\s|$)'
  $pythonScript = '^(?:"[^"]+"|\S+)\s+(?:"(?:[^"]*[\\/])?(?<script>[^"\\/]+\.py)"|(?:[^\s"]*[\\/])?(?<script>[^"\\/\s]+\.py))(?:\s|$)'
  foreach ($proc in (Get-CimInstance Win32_Process -ErrorAction Stop)) {
    $id = [int]$proc.ProcessId
    $byId[$id] = $proc
    $parent = [int]$proc.ParentProcessId
    $children[$parent] += @($proc)
    $python = $proc.Name -match '^(python|pythonw)\.exe$'
    $ngrok = $proc.Name -eq 'ngrok.exe'
    $cloudflared = $proc.Name -eq 'cloudflared.exe'
    $ngrokFor8765 = $ngrok -and $proc.CommandLine -match $ngrok8765
    $cloudflaredFor8765 = $cloudflared -and $proc.CommandLine -match $cloudflared8765
    $otherPort = $proc.CommandLine -match '(?:--port[=\s]+|launch_office\.py"?\s+)(?!8765\b)\d+\b'
    if ($owners -contains $id -and $python -and $proc.CommandLine -match $pythonScript -and
        $Matches.script -eq 'pc_office_server.py') {
      $bridgeServers[$id] = $true
    }
    # This checkout's own 8765 launcher/server is verified even when it no longer listens (zombie).
    if ($python -and $proc.CommandLine -match $scriptArg -and -not $otherPort) {
      $scriptRoots[$id] = $true
      $verifiedRoots += $id
    }
    if (($owners -contains $id -and ($python -or $ngrok)) -or
        $scriptRoots.ContainsKey($id) -or
        $ngrokFor8765) {
      $roots[$id] = $true
    }
    if ($ngrokFor8765 -or $cloudflaredFor8765) {
      $tunnelCandidates += $proc
    }
  }
  # A launcher invoked with a relative path can still be identified by its 8765 server child.
  foreach ($id in @(@($bridgeServers.Keys) + @($scriptRoots.Keys) | Select-Object -Unique)) {
    $verifiedRoots += $id
    $child = $byId[$id]
    $parent = $byId[[int]$child.ParentProcessId]
    if ($parent -and $parent.CreationDate -le $child.CreationDate -and
        $parent.Name -match '^(python|pythonw)\.exe$' -and $parent.CommandLine -match $pythonScript -and
        $Matches.script -eq 'launch_office.py') {
      $roots[[int]$parent.ProcessId] = $true
      $verifiedRoots += [int]$parent.ProcessId
    }
  }
  # Failover(office_tunnel_failover.py) spawns 8765 ngrok/cloudflared and exits immediately,
  # leaving parentless 8765 tunnel helpers outside the launcher tree. Treat only those
  # parentless 8765 tunnel helpers as verified so restarts clean them up instead of deferring.
  foreach ($proc in $tunnelCandidates) {
    $id = [int]$proc.ProcessId
    $parentId = [int]$proc.ParentProcessId
    $parent = if ($parentId -gt 0) { $byId[$parentId] } else { $null }
    $parentAlive = $parent -and (-not $parent.CreationDate -or -not $proc.CreationDate -or ($parent.CreationDate -le $proc.CreationDate))
    if (-not $parentAlive) {
      $roots[$id] = $true
      $verifiedRoots += $id
      $tunnelHelperRoots += $id
    }
  }
  $seeds = @($roots.Keys)
  if ($previous) {
    # A launcher or server may have exited while draining. Retain its known children by identity.
    foreach ($old in $previous.Targets) {
      $id = [int]$old.ProcessId
      if ($byId.ContainsKey($id) -and $byId[$id].CreationDate -eq $old.CreationDate) { $seeds += $id }
    }
    $protectedIds += @($previous.Protected.Keys)
  }
  $targets = @(Get-ProcessTree $seeds $children $byId)
  $verifiedTargets = @{}
  foreach ($proc in (Get-ProcessTree $verifiedRoots $children $byId)) {
    $verifiedTargets[[int]$proc.ProcessId] = $true
  }
  $tunnelHelpers = @{}
  foreach ($proc in (Get-ProcessTree $tunnelHelperRoots $children $byId)) {
    $tunnelHelpers[[int]$proc.ProcessId] = $true
  }
  $protected = @{}
  foreach ($id in $protectedIds) { $protected[[int]$id] = $true }
  foreach ($proc in (Get-ProcessTree $protectedIds $children $byId)) {
    $protected[[int]$proc.ProcessId] = $true
  }
  return @{ Targets = $targets; Roots = $roots; Protected = $protected; Owners = $owners
            Servers = $bridgeServers; VerifiedTargets = $verifiedTargets; TunnelHelpers = $tunnelHelpers }
}

function Stop-BridgeRemainder($plan) {
  $killed = @()
  $descendants = 0
  L ('protected 8770 listener/descendant pids=' + ($plan.Protected.Keys -join ','))
  foreach ($target in $plan.Targets) {
    $id = [int]$target.ProcessId
    if ($plan.Protected.ContainsKey($id)) { L ('skip protected pid=' + $id); continue }
    $process = Get-Process -Id $id -ErrorAction SilentlyContinue
    if (-not $process) { continue }
    try {
      # Pin this process instance before comparing creation time and stopping it.
      $null = $process.Handle
      $current = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $id) -ErrorAction Stop
      if (-not $current -or $current.CreationDate -ne $target.CreationDate) {
        L ('skip reused pid=' + $id)
        continue
      }
      # If a listener changed since the snapshot, refresh its protected subtree.
      $newOwners = @(Get-PortOwners 8770 | Where-Object { -not $plan.Protected.ContainsKey([int]$_) })
      if ($newOwners.Count) {
        $plan = Get-CleanupPlan $plan
        L ('refreshed 8770 protection pids=' + ($plan.Protected.Keys -join ','))
      }
      if ($plan.Protected.ContainsKey($id)) { L ('skip protected pid=' + $id); continue }
      Stop-Process -InputObject $process -Force -ErrorAction Stop
      if (-not $process.WaitForExit(3000)) { throw 'process still running after force stop' }
      $killed += $id
      if (-not $plan.Roots.ContainsKey($id)) { $descendants++ }
    } catch {
      if (-not $process.HasExited) { L ('stop failed pid=' + $id + ': ' + $_.Exception.Message) }
    } finally { $process.Dispose() }
  }
  L ('forced pids=' + ($killed -join ',') + ' descendants=' + $descendants)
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
  $startedAt = Get-Date
  $probe = Get-BridgeProbe
  $h = $probe.Health
  $listeners = @(Get-Listeners)
  $listening = @($listeners | Where-Object LocalPort -eq 8765).Count -gt 0
  $p8770 = @($listeners | Where-Object LocalPort -eq 8770 | Select-Object -ExpandProperty OwningProcess -Unique)
  $tunnelState = if ($h) { [string]$h.tunnel.state } else { 'unavailable' }
  $summary = 'probe: ping={0}ms health={1} tunnel={2} listen={3} 8770pids={4}' -f
      $probe.PingMs, $probe.Mode, $tunnelState, $listening, ($p8770 -join ',')
  if ($probe.Error) { $summary += ' error=' + $probe.Error }
  $probeCount = Get-Strikes $probeStrike
  $publicCount = Get-Strikes
  $listenCount = Get-Strikes $listenStrike
  if ($Status) {
    $summary + ' alive=' + $probe.Alive + ' probe_strikes=' + $probeCount + ' public_strikes=' + $publicCount +
      ' listen_strikes=' + $listenCount
    exit 0
  }
  if ($probe.Alive) { $listenCount = 0 } else { $listenCount++ }

  $reason = ''
  $action = 'nothing (healthy)'
  $reopen = $false
  if (-not $listening) {
    $reason = '8765 not listening'
    $probeCount = 0
  } elseif (-not $probe.Alive) {
    $probeCount++
    $action = 'wait for next probe'
    if ($probeCount -ge $ProbeStrikesToRestart) { $reason = 'listening but probe failed repeatedly' }
  } else {
    $probeCount = 0
    $failoverState = Join-Path $repo '.office_bridge.failover.json'
    $failoverScript = Join-Path $repo 'scripts\office_tunnel_failover.py'
    if (-not $DeployCommit -and (Test-Path -LiteralPath $failoverState)) {
      $publicCount = 0
      $action = 'managed public tunnels: check only'
      # Provider failures must never add local restart strikes.
      if (-not $CheckOnly -and $haveMutex) {
        $python = Get-Command python.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($python -and (Test-Path -LiteralPath $failoverScript)) {
          $stateLine = & $python.Source -B $failoverScript 2>$null
          if ($LASTEXITCODE -eq 0) { $action = 'managed public tunnels: ' + ($stateLine -join ' ') }
          else { $action = 'managed public tunnels: reconcile failed; retry next tick' }
        } else { $action = 'managed public tunnels: Python or script unavailable' }
      }
    } elseif (-not $h) {
      $action = 'bridge alive, tunnel diagnostics unavailable'
    } elseif ($tunnelState -eq 'ok') {
      $publicCount = 0
    } elseif (($tunnelState -in 'lost', 'mismatch') -and
               (Get-ExpectedUrl) -notmatch '\.ts\.net/?$') {
      # A Tailscale Funnel primary is judged by its public URL below, never by the ngrok agent.
      $action = 'reopen tunnel and recheck'
      $reopen = $true
    } else {
      $url = Get-ExpectedUrl
      if (-not $url -and @(Get-NgrokAgents).Count -eq 0) {
        $action = 'nothing (no tunnel expected)'
        $publicCount = 0
      } else {
        $pubState = Get-PublicUrlState $url $probe.Mode
        if (-not $CheckOnly -and -not $DeployCommit -and $url -match '\.ts\.net/?$' -and $pubState -notin 'ok', 'warning' -and $publicCount -eq 0) {
          if (Invoke-TailscaleFunnelRecover 8765) {
            Start-Sleep -Seconds 3
            $pubState = Get-PublicUrlState $url $probe.Mode
            if ($pubState -eq 'ok') { L 'tailscale funnel recovered' }
          }
        }
        switch ($pubState) {
          'ok' {
            $action = 'nothing (public url answers)'
            $publicCount = 0
          }
          'warning' { $action = 'ignore ngrok browser warning (ERR_NGROK_6024)' }
          default {
            $publicCount++
            $action = 'wait for next public URL check'
            if ($publicCount -ge $PublicUrlStrikesToRestart) { $reason = 'public URL repeatedly unavailable' }
          }
        }
      }
    }
  }
  if ($DeployCommit) {
    # Refuse a changed candidate or a checkout that cannot fast-forward cleanly.
    $candidate = git -C $PSScriptRoot rev-parse HEAD
    $primary = git -C $repo symbolic-ref --short HEAD
    if ($candidate -cne $DeployCommit -or $primary -cne 'main') { L 'release: checkout changed'; exit 2 }
    $base = git -C $repo rev-parse HEAD
    git -C $repo merge-base --is-ancestor $base $DeployCommit
    if ($LASTEXITCODE -ne 0) { L 'release: history diverged'; exit 2 }
    $files = @(git -C $repo -c core.quotepath=false diff --name-only $base $DeployCommit)
    if ($LASTEXITCODE -ne 0) { L 'release: cannot verify candidate paths'; exit 2 }
    if ($files.Count) {
      $conflicts = @(git -C $repo status --porcelain --untracked-files=all -- $files)
      if ($LASTEXITCODE -ne 0 -or $conflicts.Count) { L 'release: overlapping local edits'; exit 2 }
    }
    if (-not $listening -or -not $probe.Alive -or -not $haveMutex) { L 'release: bridge unavailable'; exit 2 }
    $reason = 'approved release ' + $DeployCommit
    $reopen = $false
  }
  if ($reason) { $action = 'restart: ' + $reason }
  $decision = $summary + ' action=' + $action + ' probe_strikes=' + $probeCount + ' public_strikes=' + $publicCount +
    ' listen_strikes=' + $listenCount
  if ($CheckOnly) { L ('check-only: ' + $decision); $decision; exit 0 }
  L $decision
  Set-Strikes $probeCount $probeStrike
  Set-Strikes $publicCount
  Set-Strikes $listenCount $listenStrike
  if (-not $reason -and -not $reopen) { exit 0 }

  if (Test-Path -LiteralPath $lock) {
    $age = ((Get-Date) - (Get-Item -LiteralPath $lock).LastWriteTime).TotalSeconds
    if ($age -lt $CooldownSeconds) {
      L ('skip: cooldown (lock age {0:N0}s < {1}s)' -f $age, $CooldownSeconds)
      exit 0
    }
    Remove-Item -LiteralPath $lock -ErrorAction SilentlyContinue
  }
  if ($reopen) {
    $reply = Invoke-IdleBridgeAction 'tunnel/restart'
    if (-not $reply -or $reply.StatusCode -ne 200) { exit 0 }
    L 'tunnel reopen request evaluated while idle'
    Start-Sleep -Seconds 15
    $retry = Get-BridgeProbe
    if (-not $retry.Health) { L 'tunnel recheck unavailable - retry next run'; exit 0 }
    if ($retry.Health.tunnel.state -eq 'ok') { L 'tunnel reopened'; Set-Strikes 0; exit 0 }
    $reason = 'tunnel still ' + $retry.Health.tunnel.state + ' after reopen'
  }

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

  $timer = [Diagnostics.Stopwatch]::StartNew()
  # 고아 ngrok 이 남아 있으면(8765 미수신 또는 페일오버 미사용일 때) 미리 정리한다.
  # 8765 가 살아 있고 페일오버 관리 중이면 shutdown 승인 전 활성 터널을 끊지 않고,
  # Get-CleanupPlan 이 부모 없는 8765 터널 보조 프로세스를 검증된 트리에 포함해 종료·재기동한다.
  if (-not $listening -or -not (Test-Path -LiteralPath (Join-Path $repo '.office_bridge.failover.json'))) { Clear-OrphanNgrok }
  $before = Get-CleanupPlan $null
  $unsafe = @($before.Targets | Where-Object { $before.Protected.ContainsKey([int]$_.ProcessId) })
  if ($unsafe.Count -or @($before.Owners | Where-Object { $before.Protected.ContainsKey($_) }).Count) {
    L 'defer: bridge overlaps protected 8770 process tree'
    exit 0
  }

  $freeAt = $null
  $hasNonHelperTargets = @($before.Targets | Where-Object { -not $before.TunnelHelpers.ContainsKey([int]$_.ProcessId) }).Count -gt 0
  $hadBridge = $before.Owners.Count -gt 0 -or $hasNonHelperTargets
  if ($DeployCommit -and -not $hadBridge) {
    L 'release: observed bridge disappeared before idle shutdown approval'
    exit 2
  }
  if ($hadBridge) {
    $noSingleVerified = $before.Owners.Count -ne 1 -or -not $before.Servers.ContainsKey($before.Owners[0])
    $forceAllowed = -not $probe.Alive -and $listenCount -ge $UnresponsiveStrikesToForceRestart
    if ($noSingleVerified -and $probe.Alive) {
      L 'defer: bridge job state unknown (no single verified 8765 server)'
      exit 0
    }
    if ($noSingleVerified -and -not $forceAllowed) {
      L ('defer: bridge unresponsive without a single verified 8765 server (strike {0}/{1})' -f
         $listenCount, $UnresponsiveStrikesToForceRestart)
      exit 0
    }
    # Owners are checked too: a foreign non-Python listener never appears in Targets.
    $cleanupIds = @($before.Targets | ForEach-Object { [int]$_.ProcessId }) + @($before.Owners)
    if (@($cleanupIds | Where-Object { -not $before.VerifiedTargets.ContainsKey($_) }).Count) {
      L 'defer: cleanup also matched a process outside the verified bridge tree'
      exit 0
    }
    $force = $noSingleVerified
    if (-not $force) {
      $reply = Invoke-IdleBridgeAction 'shutdown'
      if (-not $reply) {
        if (-not $forceAllowed -or -not $script:idleActionNoReply) { exit 0 }
        $force = $true
      }
    }
    if ($force) {
      L ('force restart: bridge unresponsive ' + $listenCount + ' ticks; verified 8765 bridge tree only')
      Set-Content -LiteralPath $lock -Value ((Get-Date).ToString('s')) -Encoding UTF8
      L ('restart start (forced, reason=' + $reason + ')')
    } else {
      try {
        $approval = $reply.Content | ConvertFrom-Json -ErrorAction Stop
      } catch {
        L 'defer: invalid idle shutdown response'
        exit 0
      }
      if ($reply.StatusCode -ne 202 -or $approval.ok -isnot [bool] -or -not $approval.ok -or
          $approval.state -cne 'idle_draining' -or $approval.pid -ne $before.Owners[0]) {
        L 'defer: no idle shutdown approval from the observed bridge'
        exit 0
      }
      Set-Content -LiteralPath $lock -Value ((Get-Date).ToString('s')) -Encoding UTF8
      L ('restart start (idle shutdown approved, reason=' + $reason + ')')
      $deadline = $timer.Elapsed.TotalSeconds + $GracefulWaitSeconds
      do {
        if (-not (Test-Listen 8765)) {
          if ($null -eq $freeAt) {
            $freeAt = $timer.Elapsed.TotalSeconds
            L 'graceful shutdown ok (idle bridge exited)'
          }
          # Give the existing launcher time to finish its own proxy/tunnel cleanup.
          $remaining = @($before.Targets | Where-Object { -not $before.TunnelHelpers.ContainsKey([int]$_.ProcessId) } |
            ForEach-Object { Get-Process -Id $_.ProcessId -ErrorAction SilentlyContinue })
          if (-not $remaining.Count) { break }
        }
        if ($timer.Elapsed.TotalSeconds -ge $deadline) { break }
        Start-Sleep -Milliseconds 250
      } while ($true)
    }
  }
  $after = Get-CleanupPlan $before
  $known = @{}
  foreach ($proc in $before.Targets) { $known[[int]$proc.ProcessId] = $proc.CreationDate }
  if (@($after.Owners | Where-Object { $before.Owners -notcontains $_ }).Count -or
      @($after.Targets | Where-Object { $known[[int]$_.ProcessId] -ne $_.CreationDate }).Count) {
    L 'defer: bridge process identity changed during cleanup'
    exit 0
  }
  if ($hadBridge -or $before.Targets.Count -gt 0) { Stop-BridgeRemainder $after }
  $deadline = $timer.Elapsed.TotalSeconds + 40
  while (Test-Listen 8765) {
    $freeAt = $null
    if ($timer.Elapsed.TotalSeconds -ge $deadline) { L 'abort: 8765 still busy - needs a human'; exit 1 }
    Start-Sleep -Milliseconds 250
  }
  if ($null -eq $freeAt) { $freeAt = $timer.Elapsed.TotalSeconds }
  L ('port free after {0:F1}s' -f $freeAt)
  $last = Get-CleanupPlan $after
  $survivors = @($last.Targets | Where-Object { -not $last.Protected.ContainsKey([int]$_.ProcessId) })
  if ($last.Owners.Count -or $survivors.Count) {
    L ('abort: previous bridge processes still present; pids=' + ($survivors.ProcessId -join ','))
    exit 1
  }

  if (-not (Test-Path -LiteralPath $bat)) {
    L ('abort: missing ' + $bat)
    Remove-Item -LiteralPath $lock -ErrorAction SilentlyContinue
    exit 1
  }
  Set-Content -LiteralPath $lock -Value ((Get-Date).ToString('s')) -Encoding UTF8
  if ($DeployCommit) {
    # Intake is closed and the old bridge has exited. Git refuses overlapping edits.
    $releaseFailed = ((git -C $repo rev-parse HEAD) -cne $base -or
                      (git -C $repo symbolic-ref --short HEAD) -cne 'main')
    if (-not $releaseFailed) {
      $mergeOutput = git -C $repo merge --ff-only $DeployCommit 2>&1
      $releaseFailed = $LASTEXITCODE -ne 0 -or (git -C $repo rev-parse HEAD) -cne $DeployCommit
    }
    if ($releaseFailed) { L 'release: fast-forward failed; starting current checkout without update' }
    else { L ('release: installed ' + $DeployCommit) }
  }
  Start-BridgeHidden
  Add-RestartStamp
  Set-Strikes 0
  $launchAt = $timer.Elapsed.TotalSeconds
  L 'launcher spawned'

  $ok = $false
  while ($timer.Elapsed.TotalSeconds - $launchAt -lt $StartupWaitSeconds) {
    Start-Sleep -Seconds 2
    $recovery = Get-BridgeProbe
    if ($recovery.Alive) {
      Set-Strikes 0 $probeStrike
      Set-Strikes 0 $listenStrike
      L ('recovered in {0:F1}s (health={1} tunnel={2})' -f ($timer.Elapsed.TotalSeconds - $launchAt),
         $recovery.Mode, $recovery.Health.tunnel.state)
      $ok = $true
      break
    }
  }
  if (-not $ok) { L ('FAILED: bridge did not answer within ' + $StartupWaitSeconds + 's - needs a human') }
  Set-Content -LiteralPath $lock -Value ((Get-Date).ToString('s')) -Encoding UTF8
  L ('8770 after restart pids=' + ((Get-PortOwners 8770) -join ','))
  L ('restart done total={0:F1}s recovered={1}' -f $timer.Elapsed.TotalSeconds, $ok)
  if ($DeployCommit -and ((git -C $repo rev-parse HEAD) -cne $DeployCommit -or
                          (git -C $repo symbolic-ref --short HEAD) -cne 'main')) {
    L 'release: checkout changed during startup'
    exit 1
  }
  if (-not $ok -or ($DeployCommit -and $releaseFailed)) { exit 1 }
  exit 0
} catch {
  L ('watchdog aborted: ' + $_.Exception.Message)
  Write-Error $_
  exit 1
}
finally {
  if ($mutex) {
    if ($haveMutex) { try { $mutex.ReleaseMutex() } catch { } }
    try { $mutex.Dispose() } catch { }
  }
  if (-not $CheckOnly -and -not $Status) {
    try { Invoke-TunnelPublish } catch { }
  }
}
