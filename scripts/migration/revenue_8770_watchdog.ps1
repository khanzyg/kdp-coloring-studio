param([string]$RevenuePath)
$ErrorActionPreference='Stop'
. "$PSScriptRoot\migration_common.ps1"
$repo=[IO.Path]::GetFullPath("$PSScriptRoot\..\..")
$dir="$env:LOCALAPPDATA\MungchiMigration"
$log="$dir\revenue_8770_watchdog.log"
$mutex=[Threading.Mutex]::new($false,'Local\MungchiRevenue8770Watchdog')
$owned=$false
try {
    try { $owned=$mutex.WaitOne(0) } catch [Threading.AbandonedMutexException] { $owned=$true }
    if (!$owned) { return }
    $auth="$repo\_work\server_authority.json"
    if ([IO.File]::Exists($auth) -and (Read-MigJson $auth).machine_id -ne (Get-MigMachineId)) { return }
    New-MigFolder $dir
    if ([IO.File]::Exists($log) -and (Get-Item -LiteralPath $log).Length -ge 512KB) {
        $tail=Get-Content -LiteralPath $log -Encoding UTF8 -Tail 500
        [IO.File]::WriteAllLines($log,[string[]]$tail)
    }
    if (!$RevenuePath -and [IO.File]::Exists("$dir\runtime_state.json")) {
        $state=Read-MigJson "$dir\runtime_state.json"
        if ($state.repo -eq $repo) { $RevenuePath=$state.revenue }
    }
    if (!$RevenuePath) { $RevenuePath="$env:USERPROFILE\revenue" }
    $RevenuePath=[IO.Path]::GetFullPath($RevenuePath)
    $listeners=@(Get-MigListeners 8770)
    if ($listeners.Count) {
        if ($listeners.Count -ne 1 -or $listeners[0].LocalAddress -ne '127.0.0.1' -or !(Test-MigRevenueOwner $listeners[0] $RevenuePath)) {
            Write-MigWarn '8770 점유자 확인 필요. 종료하지 않습니다.' $log
        }
        return
    }
    $exe=Resolve-MigRealPythonw
    if (!$exe -or ![IO.File]::Exists("$RevenuePath\ui\server.py")) { throw '경로' }
    Start-Process -FilePath $exe -ArgumentList @('-B',('"'+$RevenuePath+'\ui\server.py"')) -WorkingDirectory $RevenuePath -WindowStyle Hidden
    for ($i=0; $i -lt 30; $i++) {
        Start-Sleep -Seconds 1
        $tcp=[Net.Sockets.TcpClient]::new()
        try { $tcp.Connect('127.0.0.1',8770); Write-MigOk '8770 복구' $log; return }
        catch [Net.Sockets.SocketException] {}
        finally { $tcp.Dispose() }
    }
    Write-MigWarn '8770 응답 시간 초과' $log
} catch { Write-MigFail '8770 확인 또는 기동 실패' $log; exit 1 }
finally { if ($owned) { $mutex.ReleaseMutex() }; $mutex.Dispose() }
