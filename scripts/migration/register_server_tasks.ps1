param(
    [string]$RepoPath,
    [string]$RevenuePath = (Join-Path $env:USERPROFILE 'revenue'),
    [ValidateSet('Staging','Cutover')][string]$Mode='Staging',
    [switch]$Status,
    [ValidateSet('\Mungchi\')][string]$TaskPath='\Mungchi\'
)
$ErrorActionPreference='Stop'
. "$PSScriptRoot\migration_common.ps1"
$names=Get-MigTaskNames
if ($Status) {
    Get-ScheduledTask -TaskPath $TaskPath -ErrorAction SilentlyContinue |
        Where-Object { $_.TaskName -in $names } | Select-Object TaskPath,TaskName,State
    return
}
if (!$RepoPath) { throw '저장소 경로를 지정하세요.' }
$repo=[IO.Path]::GetFullPath($RepoPath)
$rev=[IO.Path]::GetFullPath($RevenuePath)
$principal=New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
$settings=New-ScheduledTaskSettingsSet -Disable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 10)
foreach ($name in $names) {
    $existing=Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
    foreach ($item in $existing) {
        if ($item.TaskPath -ne $TaskPath) { Write-MigWarn "다른 경로에 같은 작업이 있습니다. $($item.TaskPath)$name" }
        elseif ($item.State -ne 'Disabled') { Disable-ScheduledTask -TaskName $name -TaskPath $TaskPath | Out-Null }
    }
    $minutes=2
    $wd=$rev
    if ($name -eq 'RevenueTick') {
        $python=Resolve-MigRealPython
        if (!$python) { Write-MigWarn 'Python이 없어 RevenueTick 등록 생략'; continue }
        $minutes=5
        $action=New-ScheduledTaskAction -Execute 'cmd.exe' -WorkingDirectory $rev -Argument ('/c cd /d "'+$rev+'" && "'+$python+'" cli.py tick --live')
    } else {
        if ($name -eq 'BridgeWatchdog') { $wd=$repo; $vbs="$repo\scripts\bridge_watchdog_hidden.vbs" }
        else { $vbs="$repo\scripts\migration\revenue_8770_watchdog_hidden.vbs" }
        if (![IO.File]::Exists($vbs)) { throw "런처가 없습니다. $vbs" }
        $action=New-ScheduledTaskAction -Execute 'wscript.exe' -WorkingDirectory $wd -Argument ('//nologo "'+$vbs+'"')
    }
    $trigger=New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes $minutes)
    Register-ScheduledTask -TaskPath $TaskPath -TaskName $name -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Force | Out-Null
}
if ($Mode -eq 'Cutover') {
    foreach ($watch in 'BridgeWatchdog','Revenue8770Watchdog') {
        Enable-ScheduledTask -TaskName $watch -TaskPath $TaskPath | Out-Null
    }
}
