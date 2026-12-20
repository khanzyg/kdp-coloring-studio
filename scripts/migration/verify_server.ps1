param(
    [string]$RepoPath,[string]$RevenuePath=(Join-Path $env:USERPROFILE 'revenue'),
    [switch]$Staging,[string]$ReportPath=(Join-Path $env:LOCALAPPDATA 'MungchiMigration\verify_report.json')
)
$ErrorActionPreference='Stop'
. "$PSScriptRoot\migration_common.ps1"
Set-MigrationUtf8Console
$defaultRepo="$env:USERPROFILE\Desktop\kdp-coloring-studio"
if (!$RepoPath) { $RepoPath=$defaultRepo }
$RepoPath=[IO.Path]::GetFullPath($RepoPath).TrimEnd('\')
$RevenuePath=[IO.Path]::GetFullPath($RevenuePath).TrimEnd('\')
$ReportPath=[IO.Path]::GetFullPath($ReportPath)
$python=Resolve-MigRealPython
$helper="$PSScriptRoot\server_migrate.py"
$checks=[Collections.Generic.List[object]]::new()
function Result($Id,$Status,$Detail) {
    $checks.Add([pscustomobject]@{Id=$Id;Status=$Status;Detail=$Detail})
    $color=@{pass='Green';warn='Yellow';fail='Red'}
    Write-Host "[$($Status.ToUpper())] $Id $Detail" -ForegroundColor $color[$Status]
}
function Inspect($Id,[scriptblock]$Body) {
    try { & $Body } catch { Result $Id fail "검사 오류. 도구와 권한 확인 (줄 $($_.InvocationInfo.ScriptLineNumber))" }
}
function Require($Id,$Ok,$Detail,$Bad='fail') {
    if ($Ok) { Result $Id pass $Detail } else { Result $Id $Bad $Detail }
}
Inspect runtime {
    $tools=Get-MigTools $RepoPath
    $pins=@{python='3.12.10';node='24.19.0';git='2.51.2';gh='2.95.0';pwsh='7.6.11';ffmpeg='9.0.2'
        tailscale='1.106.6';cloudflared='2026.8.2';ngrok='3.39.13';codex='0.178.0';claude='2.1.345';gemini='0.72.0'}
    foreach ($name in $tools.Keys) {
        $v=$tools[$name].Version
        if (!$v) {
            $status=if ($name -in 'magick','7z','gemini') {'warn'} else {'fail'}
            Result runtime $status "$name 실행 또는 버전 확인 실패"
        } else { Require runtime (!$pins[$name] -or $v -eq $pins[$name]) "$name $v" warn }
    }
    Require runtime ((Get-Command python.exe -ErrorAction SilentlyContinue).Source -notmatch '\\WindowsApps\\') 'Python 별칭 검사'
}
Inspect repo {
    if ($RepoPath -match '\\OneDrive[^\\]*\\') { Result repo fail 'OneDrive 경로' }
    else { Require repo ($RepoPath -eq $defaultRepo) $RepoPath warn }
    foreach ($path in $RepoPath,$RevenuePath) {
        $info=Get-MigGitInfo $path
        $branch,$name=if ($path -eq $RepoPath) { 'main','kdp-coloring-studio' } else { 'master','revenue' }
        $valid=$info.git -and $info.branch -eq $branch -and $info.origin -match ("[:/]khanzyg/"+[regex]::Escape($name)+'(?:\.git)?$')
        Require repo $valid "$name $($info.branch) origin $($info.origin)"
        Require repo ($info.dirty -eq 0) "$name 변경 $($info.dirty)개" warn
    }
    $db="$RevenuePath\out\revenue.db"
    if ([IO.File]::Exists($db)) {
        $r=Invoke-MigPy $python $helper @('db-verify','--file',$db)
        Require repo ($r.ExitCode -eq 0 -and $r.Json.ok) 'SQLite 무결성'
    } else { Result repo warn '수익 DB 없음' }
}
Inspect health8765 {
    $health=Get-MigHealth
    $expected=if ($Staging) { 'off' } else { 'ok' }
    Require health8765 ($health.ok -and $health.tunnel.state -eq $expected) "브리지 응답 및 터널 $($health.tunnel.state)"
}
Inspect revenue8770 {
    $listeners=@(Get-MigListeners 8770 | Where-Object LocalAddress -eq '127.0.0.1')
    Require revenue8770 ($listeners.Count -eq 1 -and (Test-MigRevenueOwner $listeners[0] $RevenuePath) -and (Test-MigRevenueHttp)) '수익 UI 소유자와 HTTP'
}
Inspect loopback_firewall {
    foreach ($port in 8765,8770) {
        $listeners=@(Get-MigListeners $port)
        $external=@($listeners | Where-Object { $_.LocalAddress -notin '127.0.0.1','::1' })
        Require loopback_firewall ($listeners.Count -gt 0 -and !$external.Count) "$port 로컬 전용"
    }
    $rules=@(Get-MigFirewallRules)
    Require loopback_firewall (!$rules.Count) "인바운드 허용 규칙 $($rules.Count)개" warn
}
Inspect tasks {
    foreach ($name in Get-MigTaskNames) {
        $all=@(Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue)
        $own=@($all | Where-Object TaskPath -eq '\Mungchi\')
        if ($own.Count -ne $all.Count) { Result tasks warn "$name 다른 경로에도 존재" }
        $disabled=$Staging -or $name -eq 'RevenueTick'
        $ok=$own.Count -eq 1 -and (($disabled -and $own[0].State -eq 'Disabled') -or
            (!$disabled -and $own[0].State -in 'Ready','Running','Queued'))
        Require tasks $ok "$name $($own.State) / 비활성 기대 $disabled"
    }
}
Inspect junctions {
    $map="$env:LOCALAPPDATA\MungchiMigration\junctions_map.json"
    $r=Invoke-MigPy $python $helper @('junctions-verify','--home',$env:USERPROFILE,'--map',$map)
    Require junctions ($r.ExitCode -eq 0 -and $r.Json -and !$r.Json.broken.Count -and !$r.Json.missing.Count) "정상 $($r.Json.ok) / 전체 $($r.Json.total) / 원본 끊김 제외 $($r.Json.skipped_broken.Count)"
}
Inspect utf8_korean {
    $run=Invoke-MigNative $python @('-B','-c',"print('한글 확인 OK')") -Capture
    $out=$run.Output[0]
    $utf8=[Environment]::GetEnvironmentVariable('PYTHONUTF8','User')
    Require utf8_korean ($run.ExitCode -eq 0 -and $out -ceq '한글 확인 OK' -and $utf8 -eq '1' -and [Console]::OutputEncoding.CodePage -eq 65001 -and (Test-MigKoreanPath)) 'Python, 콘솔, 한글 파일'
}
function Read-Power($Group,$Setting) {
    $run=Invoke-MigNative powercfg.exe @('/qh','SCHEME_CURRENT',$Group,$Setting) -Capture
    $lines=$run.Output
    $values=@(foreach ($line in $lines) { if ($line -match '0x([0-9a-f]+)\s*$') { [Convert]::ToInt32($Matches[1],16) } })
    if ($run.ExitCode -ne 0 -or $values.Count -lt 2) { return -1,-1 }
    return $values[-2],$values[-1]
}
Inspect os_server {
    $lid=Read-Power '4f971e89-eebd-4455-a8de-9e59040e7347' '5ca83367-6e45-459f-a27b-476b1d01c936'
    $sleep=Read-Power SUB_SLEEP STANDBYIDLE
    $hib=Read-Power SUB_SLEEP HIBERNATEIDLE
    $display=Read-Power SUB_VIDEO VIDEOIDLE
    $wifi=Read-Power '19cbb8fa-5279-450e-9fac-8a3d5fedd0c1' '12bbebe6-58d6-4636-95bb-3217ef867c1a'
    $available=Invoke-MigNative powercfg.exe @('/a') -Capture
    $s0=!$available.ExitCode -and (($available.Output -join ' ') -match '\bS0\b')
    foreach ($entry in @(
        @{label='AC 덮개';value=$lid[0]},@{label='절전';value=$sleep[0]},@{label='최대절전';value=$hib[0]},
        @{label='화면 꺼짐';value=$display[0]},@{label='Wi-Fi AC';value=$wifi[0]},@{label='Wi-Fi DC';value=$wifi[1]})) {
        $v=$entry.value
        $ok=if ($entry.label -eq '화면 꺼짐') { $v -ge 60 -and $v -le 1800 } else { $v -eq 0 }
        $bad=if ($s0 -and $v -eq -1) { 'warn' } else { 'fail' }
        Require os_server $ok "$($entry.label) $v" $bad
    }
    $auto=(Get-ItemProperty -LiteralPath 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon' -Name AutoAdminLogon -ErrorAction SilentlyContinue).AutoAdminLogon
    Require os_server ($auto -eq '1') '자동 로그인' warn
    Require os_server ((Get-MigBitLocker) -eq 'on') 'BitLocker' warn
}
foreach ($name in 'gh','tailscale') {
    try {
        $run=if ($name -eq 'gh') { Invoke-MigNative gh @('auth','status') } else { Invoke-MigNative tailscale @('status') }
        Require human_login ($run.ExitCode -eq 0) $name warn
    } catch { Result human_login warn "$name 로그인 확인 필요" }
}
$files=@{codex="$env:USERPROFILE\.codex\auth.json";claude="$env:USERPROFILE\.claude\.credentials.json"
    gemini="$env:USERPROFILE\.gemini\oauth_creds.json";grok="$env:USERPROFILE\.grok\auth.json";YouTube="$RevenuePath\data\tokens\yt-warmpage.dpapi"}
foreach ($name in $files.Keys) { Require human_login ([IO.File]::Exists($files[$name])) "$name 인증 파일 존재" warn }
$failed=@($checks | Where-Object Status -eq fail).Count
Save-MigJson $ReportPath @{time=Get-MigTimestamp;staging=[bool]$Staging;failed=$failed;checks=$checks.ToArray()}
Write-MigTitle "실패 $failed / 전체 $($checks.Count) / $ReportPath"
Show-MigLogins $RevenuePath
if ($failed) { exit 1 }
exit 0
