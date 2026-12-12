# 뭉치 브리지 워치독 예약 작업 등록 (2026-12-12)
#
# 목적: 8765 브리지·ngrok 터널을 2분마다 감시하는 작업을, 화면에 창이 1픽셀도 뜨지 않는
#       형태로 등록한다.
#
#   예전: powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File scripts\bridge_watchdog.ps1
#         -> 실행할 때마다 네이비색 PowerShell 창이 0.1초 떴다 사라졌다
#            (-WindowStyle Hidden 으로도 안 사라진다: 창이 '보이는 상태로' 만들어졌다가 숨는다)
#   지금: wscript.exe //nologo scripts\bridge_watchdog_hidden.vbs
#         -> wscript 는 콘솔이 없고, 워치독은 '숨김 상태로 생성'된다 = 0창
#
# 사용:
#   powershell -NoProfile -ExecutionPolicy Bypass -File scripts\register_watchdog_task.ps1
#   ... -Status              # 지금 등록된 내용만 출력(바꾸지 않음)
#   ... -IntervalMinutes 2
#   ... -TaskPath '\Mungchi'
#   ... -Remove              # 감시 작업 삭제(브리지·8770 은 건드리지 않는다)
#
# 이 스크립트는 8765 브리지와 8770 수익 관제실 프로세스를 시작·종료하지 않는다.

param(
  [string]$TaskName = 'BridgeWatchdog',
  [string]$TaskPath = '\Mungchi\',
  [int]$IntervalMinutes = 2,
  [switch]$Status,
  [switch]$Remove
)

$ErrorActionPreference = 'Stop'

# 작업 폴더는 항상 '\'로 시작하고 '\'로 끝나게 맞춘다(예: '\Mungchi\', 루트는 '\').
# Get-ScheduledTask 의 -TaskPath 는 끝 구분자까지 맞춰야 같은 작업을 찾는다(2026-12-12 실측:
# '\Mungchi' 로 조회하면 방금 등록한 '\Mungchi\BridgeWatchdog' 를 못 찾았다).
$TaskPath = $TaskPath.Trim()
if (-not $TaskPath) { $TaskPath = '\' }
if (-not $TaskPath.StartsWith('\')) { $TaskPath = '\' + $TaskPath }
if (-not $TaskPath.EndsWith('\')) { $TaskPath = $TaskPath + '\' }

$scriptsDir = $PSScriptRoot
if (-not $scriptsDir) { $scriptsDir = Split-Path -Parent $MyInvocation.MyCommand.Path }
$repo = Split-Path -Parent $scriptsDir
$vbs = Join-Path $scriptsDir 'bridge_watchdog_hidden.vbs'
$ps1 = Join-Path $scriptsDir 'bridge_watchdog.ps1'
$wscript = Join-Path $env:SystemRoot 'System32\wscript.exe'

function Get-WatchdogTask {
  return Get-ScheduledTask -TaskName $TaskName -TaskPath $TaskPath -ErrorAction SilentlyContinue
}

function Show-Task {
  $t = Get-WatchdogTask
  if (-not $t) {
    Write-Host ('[{0}{1}] 등록되어 있지 않습니다.' -f $TaskPath, $TaskName)
    return
  }
  $i = Get-ScheduledTaskInfo -TaskName $TaskName -TaskPath $t.TaskPath -ErrorAction SilentlyContinue
  Write-Host ('[{0}{1}] 상태={2} 실행계정={3} 로그온={4}' -f $t.TaskPath, $t.TaskName, $t.State, $t.Principal.UserId, $t.Principal.LogonType)
  foreach ($a in $t.Actions) {
    Write-Host ('  실행: {0} {1}' -f $a.Execute, $a.Arguments)
    Write-Host ('  작업폴더: {0}' -f $a.WorkingDirectory)
  }
  foreach ($tr in $t.Triggers) {
    Write-Host ('  트리거: {0} 반복={1}' -f $tr.CimClass.CimClassName, $tr.Repetition.Interval)
  }
  # 설정은 원래 이름 그대로 보여 준다(값을 뒤집어 "중지=True"처럼 읽히는 오해를 막는다).
  Write-Host ('  설정: DisallowStartIfOnBatteries={0} StopIfGoingOnBatteries={1} StartWhenAvailable={2} MultipleInstances={3} ExecutionTimeLimit={4}' -f `
    $t.Settings.DisallowStartIfOnBatteries, $t.Settings.StopIfGoingOnBatteries, `
    $t.Settings.StartWhenAvailable, $t.Settings.MultipleInstances, $t.Settings.ExecutionTimeLimit)
  if ($i) {
    Write-Host ('  마지막 실행={0} 결과={1} 다음 실행={2}' -f $i.LastRunTime, $i.LastTaskResult, $i.NextRunTime)
  }
}

if ($Status) {
  Show-Task
  exit 0
}

if ($Remove) {
  $t = Get-WatchdogTask
  if ($t) {
    Unregister-ScheduledTask -TaskName $TaskName -TaskPath $t.TaskPath -Confirm:$false
    Write-Host ('[{0}{1}] 삭제 완료. (8765 브리지·8770 관제실은 그대로)' -f $TaskPath, $TaskName)
  } else {
    Write-Host ('[{0}{1}] 등록되어 있지 않습니다.' -f $TaskPath, $TaskName)
  }
  exit 0
}

foreach ($f in @($ps1, $vbs)) {
  if (-not (Test-Path -LiteralPath $f)) { throw ('필요한 파일이 없습니다: {0}' -f $f) }
}
if (-not (Test-Path -LiteralPath $wscript)) { throw ('wscript.exe 를 찾지 못했습니다: {0}' -f $wscript) }
if ($IntervalMinutes -lt 1) { throw 'IntervalMinutes 는 1 이상이어야 합니다.' }
$action = New-ScheduledTaskAction -Execute $wscript `
  -Argument ('//nologo "{0}"' -f $vbs) -WorkingDirectory $repo

# 2분마다, 1분 뒤 시작해 무기한 반복(RepetitionDuration 없음 = 무기한)
$trigger = New-ScheduledTaskTrigger -Once -At ((Get-Date).AddMinutes(1)) `
  -RepetitionInterval (New-TimeSpan -Minutes $IntervalMinutes)

$settings = New-ScheduledTaskSettingsSet `
  -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
  -StartWhenAvailable `
  -MultipleInstances IgnoreNew `
  -ExecutionTimeLimit (New-TimeSpan -Minutes 10) `
  -RestartCount 0

# 콘솔 없는 프로세스만 만들므로 '로그온 상태로 실행' 그대로 두면 된다.
$principal = New-ScheduledTaskPrincipal -UserId ('{0}\{1}' -f $env:USERDOMAIN, $env:USERNAME) `
  -LogonType Interactive -RunLevel Limited

Register-ScheduledTask -TaskName $TaskName -TaskPath $TaskPath -Action $action -Trigger $trigger `
  -Settings $settings -Principal $principal -Force `
  -Description ('8765 브리지·ngrok 터널 감시 ({0}분 주기, 0창 wscript 실행, 8770 보호)' -f $IntervalMinutes) | Out-Null

Write-Host ('[{0}{1}] 등록/갱신 완료 — {2}분 주기, 창 없음(wscript → 숨김 PowerShell)' -f $TaskPath, $TaskName, $IntervalMinutes)
Show-Task

# 같은 이름이 다른 경로에 남아 있으면 알려 준다(중복 실행 방지).
$others = @(Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue | Where-Object { $_.TaskPath -ne $TaskPath })
foreach ($o in $others) {
  Write-Host ('  주의: 같은 이름의 작업이 다른 경로에 있습니다 -> {0}{1} (지우려면 그 경로로 -TaskPath 를 주고 -Remove)' -f $o.TaskPath, $o.TaskName)
}
