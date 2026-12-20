param(
    [string]$PackDir=$PSScriptRoot,[string]$TargetRepo,[string]$TargetRevenue,
    [string]$ExpectedUser='YongMin',[switch]$DryRun,[switch]$Resume,
    [switch]$SkipRuntimeInstall,[switch]$IncludeOptional,[switch]$SkipOptional,
    [switch]$SkipAutologon,[switch]$SkipStartServers,[switch]$SkipDesktopDeps,
    [switch]$SkipHashConfirm,[switch]$AllowUserMismatch,[switch]$NoElevate,[switch]$KeepDecrypted
)
$ErrorActionPreference='Stop'
. "$PSScriptRoot\migration_common.ps1"
Set-MigrationUtf8Console
if (!(Test-MigAdmin) -and !$NoElevate) { exit (Invoke-MigElevation $PSCommandPath $PSBoundParameters) }
if (!$TargetRepo) { $TargetRepo="$env:USERPROFILE\Desktop\kdp-coloring-studio" }
if (!$TargetRevenue) { $TargetRevenue="$env:USERPROFILE\revenue" }
$PackDir=[IO.Path]::GetFullPath($PackDir)
$TargetRepo=[IO.Path]::GetFullPath($TargetRepo).TrimEnd('\')
$TargetRevenue=[IO.Path]::GetFullPath($TargetRevenue).TrimEnd('\')
$base="$env:LOCALAPPDATA\MungchiMigration"
$stamp=Get-Date -Format yyyyMMdd_HHmmssfff
$work="$base\work\setup_$stamp"
$config="$work\config"
$private="$work\secrets"
$backup="$base\backup\$stamp"
$statePath="$base\setup_state.json"
$log=if (!$DryRun) { New-MigLogPath setup }
$helper="$PackDir\server_migrate.py"
$labels='팩 검증','사전 점검','암호 해제','전원과 자동 로그인','런타임 설치','GitHub와 저장소','설정과 DB 복원','로컬 기동과 작업 등록','최종 검증'
$state=[pscustomobject]@{repo=$TargetRepo;revenue=$TargetRevenue;machine=Get-MigMachineId;hash='';issues=@();steps=@(
    foreach ($title in $labels) { [pscustomobject]@{name=$title;status='PENDING';time='';summary=''} }
)}
function Record-Step($Status,$Summary) {
    $entry=$state.steps[$index]
    $entry.status=$Status
    $entry.time=Get-MigTimestamp
    $entry.summary=$Summary
    if (!$DryRun) { Save-MigJson $statePath $state }
}
function Stop-Setup($Message) { Write-MigFail $Message $log; throw '설치 중단' }
function Check-Pack {
    $seen=@{}
    foreach ($item in $manifest.files) {
        $name=$item.path
        if ($name -notmatch '^[^\\/:]+$' -or $seen[$name]) { Stop-Setup '팩 경로 또는 중복 파일을 확인하세요.' }
        $path=Join-Path $PackDir $name
        Assert-MigPlainPath $path
        if (![IO.File]::Exists($path) -or (Get-Item -LiteralPath $path).Length -ne $item.size -or
            (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ne $item.sha256) {
            Stop-Setup "무결성 불일치. 다시 복사하세요. $name"
        }
        $seen[$name]=$true
    }
    foreach ($name in 'config_pack.zip','secrets.7z','server_migrate.py','migration_common.ps1','setup_server.ps1','verify_server.ps1','register_server_tasks.ps1','cutover_server.ps1') {
        if (!$seen[$name]) { Stop-Setup "목록 누락 $name" }
    }
    if ([IO.File]::Exists("$PackDir\manifest.sha256") -and ([IO.File]::ReadAllText("$PackDir\manifest.sha256") -split '\s+')[0] -ne $state.hash) {
        Stop-Setup 'manifest.sha256 불일치'
    }
    foreach ($file in 'manifest.json','config_pack.zip','secrets.7z') {
        Write-MigInfo "$file SHA-256 $((Get-FileHash -LiteralPath "$PackDir\$file").Hash)"
    }
    if (!$DryRun -and !$SkipHashConfirm -and (Read-Host '휴대폰에 적어 둔 SHA-256과 같으면 OK 입력') -cne 'OK') { Stop-Setup '해시 확인 취소' }
}
function Expand-Pack {
    New-MigPrivateFolder $work
    & $seven x "-o$config" -y "$PackDir\config_pack.zip" *> $null
    if ($LASTEXITCODE) { Stop-Setup '설정 ZIP 해제 실패' }
    do {
        $secret=Read-Host '팩 비밀번호' -AsSecureString
        try {
            $plain=[Net.NetworkCredential]::new('',$secret).Password
            $code=1
            if ($plain) {
                & $seven x "-p$plain" "-o$private" -y "$PackDir\secrets.7z" *> $null
                $code=$LASTEXITCODE
            }
        } finally { $plain=$null; $secret.Dispose(); [GC]::Collect() }
        if ($code) {
            Remove-MigWork $private
            if ((Read-Host '암호나 파일을 확인하세요. 다시 시도하려면 Y') -ne 'Y') { Stop-Setup '복호화 취소' }
        }
    } while ($code)
}
function Invoke-OsServerize {
    $changes=@{time=Get-MigTimestamp;power=@();autologon='skipped';s0=$false}
    $wifi='19cbb8fa-5279-450e-9fac-8a3d5fedd0c1 12bbebe6-58d6-4636-95bb-3217ef867c1a'
    foreach ($cmd in @('/change monitor-timeout-ac 10','/change standby-timeout-ac 0','/change hibernate-timeout-ac 0',
        '/hibernate off','/setacvalueindex SCHEME_CURRENT 4f971e89-eebd-4455-a8de-9e59040e7347 5ca83367-6e45-459f-a27b-476b1d01c936 0',
        "/setacvalueindex SCHEME_CURRENT $wifi 0","/setdcvalueindex SCHEME_CURRENT $wifi 0",'/setactive SCHEME_CURRENT')) {
        $argv=$cmd.Split(' ')
        & powercfg.exe @argv *> $null
        $changes.power+=@{command=$cmd;exit=$LASTEXITCODE}
        if ($LASTEXITCODE) { Write-MigWarn "전원 설정 미적용 $cmd" $log }
    }
    $changes.s0=[bool]((powercfg.exe /a) -match 'S0')
    Write-MigInfo "S0 항목 감지 $($changes.s0)" $log
    try {
        Get-NetAdapter -Physical | Where-Object MediaType -Match '802.11' | ForEach-Object {
            Disable-NetAdapterPowerManagement -Name $_.Name -NoRestart -ErrorAction SilentlyContinue
        }
    } catch { Write-MigWarn '무선 어댑터 절전 설정 확인 필요' $log }
    foreach ($rule in Get-MigFirewallRules) { Write-MigWarn "기존 인바운드 허용 $rule" $log }
    if (!$SkipAutologon) {
        Write-MigWarn "BitLocker $(Get-MigBitLocker). 자동 로그인 전 디스크 암호화를 권장합니다. Windows Hello PIN이 자동 로그인을 막을 수 있습니다."
        $url='https://download.sysinternals.com/files/AutoLogon.zip'
        try {
            Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile "$work\AutoLogon.zip"
            Expand-Archive -LiteralPath "$work\AutoLogon.zip" -DestinationPath "$work\auto"
            $exe="$work\auto\Autologon64.exe"
            if (![IO.File]::Exists($exe)) { $exe="$work\auto\Autologon.exe" }
            $sig=Get-AuthenticodeSignature -LiteralPath $exe
            if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notmatch 'Microsoft Corporation') { throw '서명' }
            Write-MigTitle "사용자 $env:USERNAME / 도메인 $env:COMPUTERNAME / Windows 암호를 앱에서 한 번 입력 후 Enable"
            Start-Process -FilePath $exe -Wait
        } catch { Write-MigWarn "자동 로그인 수동 설정 $url" $log }
        $changes.autologon=(Get-ItemProperty -LiteralPath 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon' -Name AutoAdminLogon -ErrorAction SilentlyContinue).AutoAdminLogon
        if ($changes.autologon -ne '1') { $script:waiting=$true; Write-MigWarn '자동 로그인 확인 대기' $log }
    }
    Save-MigJson "$base\os_changes.json" $changes
}
function Runtime-Issue($Name) {
    $state.issues+=@($Name)
    Write-MigWarn "$Name 설치 확인 필요" $log
}
function Ensure-WingetPackage($Id,$Name,$Pin,$VersionArgs='--version',[switch]$Soft) {
    $current=Get-MigCommandVersion $Name @($VersionArgs)
    if ($current -and (!$Pin -or $current.Version -eq $Pin)) { return }
    $argv=@('install','--id',$Id,'--exact','--silent','--accept-package-agreements','--accept-source-agreements')
    if (Get-Command winget.exe -ErrorAction SilentlyContinue) {
        if ($Pin) { & winget.exe @argv --version $Pin *> $null }
        if (!$Pin -or $LASTEXITCODE) {
            if ($Pin) { Write-MigWarn "$Id $Pin 설치 실패. 기본 버전으로 재시도합니다." $log }
            & winget.exe @argv *> $null
        }
        $code=$LASTEXITCODE
        Update-MigSessionPathFromRegistry
        if ($Soft -and !$code) { return }
        if (Get-MigCommandVersion $Name @($VersionArgs)) { return }
    }
    if ($Soft) { Write-MigWarn "$Id 수동 확인" $log } else { Runtime-Issue $Name }
}
function Copy-Portable([switch]$WithRepo) {
    $roots=@{home=$env:USERPROFILE;localappdata=$env:LOCALAPPDATA;repo=$TargetRepo}
    foreach ($entry in (Get-MigPortableMap).GetEnumerator()) {
        $area,$rel=$entry.Value -split '/',2
        if ($area -eq 'repo' -and !$WithRepo) { continue }
        $src="$config\portable\$area\$($entry.Key).exe"
        $to=Join-Path $roots[$area] $rel
        if ([IO.File]::Exists($src) -and ![IO.File]::Exists($to)) {
            Assert-MigPlainPath $to
            New-MigFolder ([IO.Path]::GetDirectoryName($to))
            [IO.File]::Copy($src,$to)
        }
    }
}
function Install-Runtimes {
    $state.issues=@()
    Ensure-WingetPackage Python.Python.3.12 python 3.12.10
    Ensure-WingetPackage OpenJS.NodeJS.LTS node 24.19.0
    Ensure-WingetPackage Git.Git git 2.51.2
    Ensure-WingetPackage GitHub.cli gh 2.95.0
    Ensure-WingetPackage Microsoft.PowerShell pwsh 7.6.11
    Ensure-WingetPackage Gyan.FFmpeg ffmpeg 9.0.2 '-version'
    Ensure-WingetPackage Tailscale.Tailscale tailscale 1.106.6 version
    Ensure-WingetPackage cloudflare.cloudflared cloudflared 2026.8.2
    Ensure-WingetPackage ngrok.ngrok ngrok 3.39.13 version
    Ensure-WingetPackage ImageMagick.ImageMagick magick $manifest.meta.tools.magick.Version -Soft
    Copy-Portable
    $local=$env:LOCALAPPDATA
    $paths=@("$local\agy\bin","$local\Programs\Python\Python312","$local\Programs\Python\Python312\Scripts",
        "$local\Programs\Python\Launcher","$local\Microsoft\WinGet\Links","$env:APPDATA\npm","$env:USERPROFILE\.local\bin",
        "$env:USERPROFILE\.grok\bin","$env:USERPROFILE\.bun\bin",'C:\Program Files\Git\cmd','C:\Program Files\nodejs',
        'C:\Program Files\Tailscale','C:\Program Files (x86)\cloudflared')
    if ([IO.Directory]::Exists("$env:ProgramFiles\GitHub CLI")) { $paths+="$env:ProgramFiles\GitHub CLI" }
    Add-MigUserPathEntries $paths
    [Environment]::SetEnvironmentVariable('PYTHONUTF8','1','User')
    [Environment]::SetEnvironmentVariable('PYTHONIOENCODING','utf-8','User')
    $python=Resolve-MigRealPython
    if (!$python -or (Get-Command python.exe -ErrorAction SilentlyContinue).Source -match '\\WindowsApps\\') {
        Stop-Setup 'Python 3.12를 설치하고 설정의 앱 실행 별칭에서 Python을 끄세요.'
    }
    $state.issues=@($state.issues | Where-Object { !(Get-Command $_ -CommandType Application -ErrorAction SilentlyContinue) })
    & $python -B -m pip --version *> $null
    if ($LASTEXITCODE) { Runtime-Issue pip }
    $packages='@openai/codex@0.178.0','@google/gemini-cli@0.72.0','@anthropic-ai/claude-code@2.1.345','playwright@1.65.0','@playwright/test@1.65.0'
    if (Get-Command npm.cmd -ErrorAction SilentlyContinue) {
        & npm.cmd install -g @packages --no-audit --no-fund *> $null
        if ($LASTEXITCODE) {
            foreach ($package in $packages) {
                & npm.cmd install -g $package --no-audit --no-fund *> $null
                if ($LASTEXITCODE) { Runtime-Issue $package }
            }
        }
    } else { Runtime-Issue npm }
    if ($IncludeOptional -and !$SkipOptional) {
        foreach ($id in 'Anthropic.Claude','OpenAI.ChatGPT','Obsidian.Obsidian','Google.Chrome') {
            Ensure-WingetPackage $id $id '' -Soft
        }
        Write-MigInfo 'Pickle과 Aside는 수동 설치하세요.'
        if (Get-Command npx.cmd -ErrorAction SilentlyContinue) {
            & npx.cmd playwright install chromium *> $null
            if ($LASTEXITCODE) { Write-MigWarn 'Chromium 설치 확인 필요' $log }
        }
    }
    Update-MigSessionPathFromRegistry
}
function Test-GitHub {
    if (!(Get-Command gh.exe -ErrorAction SilentlyContinue)) { return $false }
    & gh.exe auth status --hostname github.com *> $null
    return $LASTEXITCODE -eq 0
}
function Sync-Repository($Path,$Name,$Branch) {
    if (Test-Path -LiteralPath "$Path\.git") {
        $old=Get-MigGitInfo $Path
        if ($old.origin -notmatch ("[:/]khanzyg/"+[regex]::Escape($Name)+'(?:\.git)?$')) { Stop-Setup "origin 확인 필요 $Name" }
        foreach ($cmd in 'fetch origin',"checkout $Branch",'pull --ff-only') {
            $argv=$cmd.Split(' ')
            & git -C $Path @argv *> $null
            if ($LASTEXITCODE) { Write-MigWarn "$Name $cmd 실패" $log; break }
        }
    } else {
        if ((Test-Path -LiteralPath $Path) -and (Get-ChildItem -LiteralPath $Path -Force | Select-Object -First 1)) { Stop-Setup "기존 파일 보호 $Path" }
        if (!(Test-GitHub)) { Stop-Setup 'gh auth login 후 재시도하세요.' }
        & gh.exe repo clone "khanzyg/$Name" $Path *> $null
        if ($LASTEXITCODE) {
            & git clone "https://github.com/khanzyg/$Name.git" $Path *> $null
            if ($LASTEXITCODE) { Stop-Setup "$Name 복제 실패" }
        }
        & git -C $Path checkout $Branch *> $null
    }
    $info=Get-MigGitInfo $Path
    if (!$info.git -or $info.branch -ne $Branch) { Stop-Setup "$Name $Branch 확인 필요" }
    Write-MigInfo "$Name $Branch $($info.head)" $log
}
function Install-Repositories {
    for ($i=0;$i -lt 5 -and !(Test-GitHub);$i++) {
        [void](Read-Host '별도 창에서 gh auth login --hostname github.com --git-protocol https --web 실행 후 Enter')
    }
    Sync-Repository $TargetRepo kdp-coloring-studio main
    Sync-Repository $TargetRevenue revenue master
    if (![IO.Directory]::Exists("$TargetRepo\scripts\migration")) { Write-MigWarn 'main에 이전 도구 없음. 워치독 사용 전 병합 필요' $log }
    if (!$SkipDesktopDeps -and !$SkipRuntimeInstall -and [IO.Directory]::Exists("$TargetRepo\desktop")) {
        Push-Location -LiteralPath "$TargetRepo\desktop"
        try {
            $op=if ([IO.File]::Exists("$TargetRepo\desktop\package-lock.json")) { 'ci' } else { 'install' }
            & npm.cmd $op --no-audit --no-fund *> $null
            if ($LASTEXITCODE) { throw 'npm' }
        } catch { Write-MigWarn '데스크톱 의존성 확인 필요' $log }
        finally { Pop-Location }
    }
}
function Run-Restore([string[]]$Commands) {
    $out=Invoke-MigPy $python $helper $Commands $log
    if ($out.ExitCode -ne 0 -or !$out.Json) { Stop-Setup "$($Commands[0]) 실패. 원본과 링크 대상을 확인하세요." }
    return $out.Json
}
function Copy-MigRestoreTree($Source,$Dest,$Area) {
    foreach ($file in Get-MigFiles $Source) {
        $rel=$file.FullName.Substring($Source.Length+1)
        $target=[IO.Path]::GetFullPath("$Dest\$rel")
        Assert-MigPlainPath $target
        if ([IO.File]::Exists($target)) {
            if ((Get-FileHash -LiteralPath $target).Hash -eq (Get-FileHash -LiteralPath $file.FullName).Hash) { continue }
            $save="$backup\$Area\$rel"
            New-MigFolder ([IO.Path]::GetDirectoryName($save))
            [IO.File]::Copy($target,$save)
        }
        New-MigFolder ([IO.Path]::GetDirectoryName($target))
        [IO.File]::Copy($file.FullName,$target,$true)
    }
}
function Restore-Environment($Path) {
    foreach ($item in (Read-MigJson $Path).psobject.Properties) {
        if ($item.Name -in 'Path','TEMP','TMP','PYTHONUTF8','PYTHONIOENCODING') { continue }
        if ([Environment]::GetEnvironmentVariable($item.Name,'User') -cne $item.Value) {
            [Environment]::SetEnvironmentVariable($item.Name,$item.Value,'User')
            Write-MigInfo "사용자 환경변수 $($item.Name)" $log
        }
        [Environment]::SetEnvironmentVariable($item.Name,$item.Value,'Process')
    }
}
function Restore-Pack {
    $python=Resolve-MigRealPython
    if (!$python) { Stop-Setup '실제 Python 3.9 이상 필요' }
    New-MigPrivateFolder $backup
    if ([IO.File]::Exists("$config\revenue\out\revenue.db")) {
        foreach ($suffix in '-wal','-shm','-journal') {
            if ([IO.File]::Exists("$TargetRevenue\out\revenue.db$suffix")) {
                Stop-Setup '기존 SQLite 보조 파일이 있습니다. 수익 서버와 DB의 정상 종료 및 기존 백업을 확인하세요.'
            }
        }
    }
    $map=Read-MigJson "$config\path_map.json"
    $map.new_home=$env:USERPROFILE
    $map.new_repo=$TargetRepo
    $map.new_revenue=$TargetRevenue
    Save-MigJson "$work\actual_map.json" $map
    $summary=Run-Restore @('paths-rewrite','--root',$config,'--map',"$work\actual_map.json")
    Save-MigJson "$base\paths_report.json" $summary
    $destinations=@{home=$env:USERPROFILE;repo=$TargetRepo;revenue=$TargetRevenue;appdata=$env:APPDATA}
    foreach ($area in $destinations.Keys) { Copy-MigRestoreTree "$config\$area" $destinations[$area] $area }
    $db="$TargetRevenue\out\revenue.db"
    if ([IO.File]::Exists($db)) { $null=Run-Restore @('db-verify','--file',$db) }
    Copy-Portable -WithRepo
    if ([IO.Directory]::Exists("$private\embedded")) {
        $null=Run-Restore @('paths-rewrite','--root',"$private\embedded",'--map',"$work\actual_map.json")
        foreach ($area in $destinations.Keys) { Copy-MigRestoreTree "$private\embedded\$area" $destinations[$area] $area }
        if ([IO.File]::Exists("$private\embedded\env_user.json")) { Restore-Environment "$private\embedded\env_user.json" }
    }
    if ([IO.File]::Exists("$config\env_user.json")) { Restore-Environment "$config\env_user.json" }
    foreach ($area in 'home','repo','revenue') { Copy-MigRestoreTree "$private\$area" $destinations[$area] $area }
    Restore-Environment "$private\env_secrets.json"
    if (!$KeepDecrypted) { Remove-MigWork $private }
    $sid=[Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    foreach ($file in "$TargetRepo\.office_bridge.secret","$TargetRepo\.office_desk_relay.json","$TargetRepo\.office_ngrok.json",
        "$TargetRevenue\data\api_accounts.json","$TargetRevenue\data\r2.json","$env:USERPROFILE\.npmrc") {
        if ([IO.File]::Exists($file)) {
            & icacls.exe $file /inheritance:r /grant:r ("*"+$sid+':R') *> $null
            if ($LASTEXITCODE) { Write-MigWarn '비밀 파일 ACL 수동 확인 필요' $log }
        }
    }
    $junction="$config\junctions_map.json"
    $argsMap=@('--home',$env:USERPROFILE,'--map',$junction)
    $created=Run-Restore (@('junctions-restore')+$argsMap)
    $checked=Run-Restore (@('junctions-verify')+$argsMap)
    Write-MigOk "링크 생성 $($created.created) 복구 $($created.repaired) 정상 $($checked.ok) / $($checked.total)" $log
    foreach ($dir in $base,"$TargetRepo\scripts\migration") {
        New-MigFolder $dir
        [IO.File]::Copy($junction,"$dir\junctions_map.json",$true)
    }
}
function Start-Staging {
    $env:PYTHONUTF8='1'
    $python=Resolve-MigRealPython
    $pythonw=Resolve-MigRealPythonw
    $runtimePath="$base\runtime_state.json"
    $runtime=@{repo=$TargetRepo;revenue=$TargetRevenue;time=Get-MigTimestamp;mode='Staging'}
    if (!$pythonw -or !$python) { Stop-Setup 'python.exe와 pythonw.exe를 확인하세요.' }
    if (Get-MigListeners 8770) { Stop-Setup '8770 사용 중. 기존 프로세스를 확인하세요.' }
    $ui=Start-Process $pythonw -ArgumentList @('-B','ui\server.py') -WorkingDirectory $TargetRevenue -WindowStyle Hidden -PassThru
    $runtime.pid8770=$ui.Id
    Save-MigJson $runtimePath $runtime
    $until=(Get-Date).AddSeconds(30)
    do {
        Start-Sleep -Milliseconds 500
        $ready=!$ui.HasExited -and (Test-MigRevenueHttp)
    } until ($ready -or (Get-Date) -ge $until)
    if (!$ready) { Stop-Setup '8770 기동 실패. 수익 서버 환경을 확인하세요.' }
    if (Get-MigListeners 8765) { Stop-Setup '8765 사용 중' }
    $env:MUNGCHI_NO_UPDATE='1'
    $env:MUNGCHI_MIGRATION_STAGING='1'
    $launcher=Start-Process $python -ArgumentList @('scripts\launch_office.py','--no-tunnel','--no-open','--no-update','--no-proxy') -WorkingDirectory $TargetRepo -WindowStyle Hidden -PassThru
    $runtime.pid8765=$launcher.Id
    $runtime.started=$launcher.StartTime.ToUniversalTime().Ticks.ToString()
    Save-MigJson $runtimePath $runtime
    $runtime.health=Wait-MigHealth
    $deadline=(Get-Date).AddSeconds(25)
    while ($runtime.health.tunnel.state -eq 'unknown' -and (Get-Date) -lt $deadline) {
        Start-Sleep -Seconds 1
        $runtime.health=Get-MigHealth
    }
    Save-MigJson $runtimePath $runtime
    if ($launcher.HasExited -or $runtime.health.tunnel.state -ne 'off') { Stop-Setup '브리지 PID 또는 터널 꺼짐 확인 실패' }
    & "$PackDir\register_server_tasks.ps1" -RepoPath $TargetRepo -RevenuePath $TargetRevenue -Mode Staging
    Assert-MigTasks $true
}
$index=0
$persist=$false
try {
    $hash=(Get-FileHash -LiteralPath "$PackDir\manifest.json" -Algorithm SHA256).Hash
    $manifest=Read-MigJson "$PackDir\manifest.json"
    if ($Resume -and !$DryRun -and [IO.File]::Exists($statePath)) {
        $saved=Read-MigJson $statePath
        if ($saved.hash -ne $hash -or $saved.machine -ne $state.machine -or $saved.repo -ne $TargetRepo -or $saved.revenue -ne $TargetRevenue) {
            Stop-Setup '다른 팩 또는 대상입니다. 재개할 수 없습니다.'
        }
        $state=$saved
    }
    if ([IO.File]::Exists("$TargetRepo\_work\server_authority.json")) { Stop-Setup '운영권 파일이 있는 저장소입니다. 설치를 중지합니다.' }
    $state.hash=$hash
    $persist=$true
    for ($index=0;$index -lt $labels.Count;$index++) {
        $title=$labels[$index]
        $waiting=$false
        Write-MigStep "$index. $title" $log
        # Recheck the pack on every run. Decrypted scratch files never persist by default.
        if ($Resume -and !$DryRun -and $index -notin 0,2,8 -and $state.steps[$index].status -eq 'VERIFIED') { continue }
        if ($index -eq 2 -and $Resume -and $state.steps[6].status -eq 'VERIFIED' -and $state.steps[4].status -eq 'VERIFIED') { continue }
        Record-Step RUNNING $title
        switch ($index) {
            0 { Check-Pack }
            1 {
                $facts=Get-MigPreflightFacts $TargetRepo $TargetRevenue $ExpectedUser (!$SkipRuntimeInstall)
                $checks=Test-MigPreflight $facts -AllowUserMismatch:$AllowUserMismatch
                $checks | Format-Table -AutoSize -Wrap | Out-Host
                if (Test-MigPreflightHasFailure $checks) { Stop-Setup '표의 실패 항목을 먼저 해결하세요.' }
                if ($DryRun) {
                    Write-MigInfo "7-Zip $(Find-MigSevenZip) / 계획 $($labels[2..8] -join ', ')"
                    return
                }
                $seven=Install-MigSevenZip
            }
            2 {
                if (!$seven) { $seven=Install-MigSevenZip }
                Expand-Pack
            }
            3 { Invoke-OsServerize }
            4 { if (!$SkipRuntimeInstall) { Install-Runtimes } }
            5 { Install-Repositories }
            6 {
                if ((Get-MigListeners 8770) -or (Get-MigListeners 8765)) { Stop-Setup '복원 전 포트 점유를 확인하세요.' }
                Restore-Pack
            }
            7 { if (!$SkipStartServers) { Start-Staging } }
            8 {
                & "$PackDir\verify_server.ps1" -RepoPath $TargetRepo -RevenuePath $TargetRevenue -Staging
                $code=$LASTEXITCODE
                $verification=Read-MigJson "$base\verify_report.json"
                $title="최종 검증 $($verification.checks.Count)건, 실패 $($verification.failed)건"
                if ($code -or $state.issues.Count) { Stop-Setup "검증 실패. verify_report.json과 설치 오류 $($state.issues -join ', ') 확인" }
            }
        }
        if ($waiting) { Record-Step WAITING_USER '자동 로그인 수동 확인' }
        elseif ($index -eq 4 -and $state.issues.Count) { Record-Step FAILED '런타임 설치 재시도 필요' }
        elseif (($index -eq 7 -and $SkipStartServers) -or ($index -eq 4 -and $SkipRuntimeInstall)) { Record-Step PENDING '옵션으로 생략' }
        else { Record-Step VERIFIED "$title 확인" }
    }
    Write-MigOk "로컬 검증 통과. 상태 $statePath / Drive 팩 삭제 권장" $log
    Write-MigTitle "로그인과 옛 PC 정리 후 powershell.exe -ExecutionPolicy Bypass -File `"$PackDir\cutover_server.ps1`""
} catch {
    if ($persist -and $index -lt $labels.Count) { Record-Step FAILED "오류 위치 $($_.InvocationInfo.ScriptLineNumber)" }
    Write-MigFail "단계 $index 중단. 팩, 권한, 설치 도구와 상태 파일 확인 후 bootstrap.cmd -Resume" $log
    exit 1
} finally {
    if (!$DryRun -and !$KeepDecrypted -and [IO.Directory]::Exists($work)) { Remove-MigWork $work }
}
