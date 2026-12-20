param(
    [string]$PackDir=$PSScriptRoot,[string]$TargetRepo,[string]$TargetRevenue,
    [string]$ExpectedUser='YongMin',[switch]$DryRun,[switch]$Resume,
    [switch]$SkipRuntimeInstall,[switch]$IncludeOptional,[switch]$SkipOptional,
    [switch]$SkipAutologon,[switch]$SkipStartServers,[switch]$SkipDesktopDeps,
    [switch]$SkipHashConfirm,[switch]$AllowUserMismatch,[switch]$NoElevate,[switch]$SelfElevated,[switch]$NoPause,[switch]$AllowRedirectedDesktop,[switch]$KeepDecrypted
)
$ErrorActionPreference='Stop'
. "$PSScriptRoot\migration_common.ps1"
Set-MigrationUtf8Console
if (!(Test-MigAdmin) -and !$NoElevate) {
    Write-MigInfo '관리자 창에서 진행됩니다'
    exit (Invoke-MigElevation $PSCommandPath $PSBoundParameters)
}
if (!$TargetRepo) { $TargetRepo="$env:USERPROFILE\Desktop\kdp-coloring-studio" }
if (!$TargetRevenue) { $TargetRevenue="$env:USERPROFILE\revenue" }
$PackDir=[IO.Path]::GetFullPath($PackDir)
$TargetRepo=[IO.Path]::GetFullPath($TargetRepo).TrimEnd('\')
$TargetRevenue=[IO.Path]::GetFullPath($TargetRevenue).TrimEnd('\')
$base="$env:LOCALAPPDATA\MungchiMigration"
$stamp=Get-Date -Format yyyyMMdd_HHmmssfff
$workRoot="$env:SystemDrive\MM"
$work="$workRoot\w"+[guid]::NewGuid().ToString('N').Substring(0,8)
$pending="$base\pending_repo"
$lock=$null
$createdWork=$false
$config="$work\config"
$private="$work\secrets"
$backup="$base\backup\$stamp"
$statePath="$base\setup_state.json"
$log=if (!$DryRun) { New-MigLogPath setup }
$helper="$PackDir\server_migrate.py"
$labels='팩 검증','사전 점검','설정 ZIP 해제','전원과 자동 로그인','런타임 설치','GitHub와 저장소','비밀 해제 및 설정과 DB 복원','로컬 기동과 작업 등록','최종 검증'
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
    foreach ($name in 'config_pack.zip','secrets.7z','server_migrate.py','migration_common.ps1','setup_server.ps1','verify_server.ps1','register_server_tasks.ps1','cutover_server.ps1',
        'bootstrap.cmd','revenue_8770_watchdog.ps1','revenue_8770_watchdog_hidden.vbs','junctions_map.json','path_map.json','README-서버이전.txt') {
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
    $run=Invoke-MigNative $seven @('x',"-o$config",'-y',"$PackDir\config_pack.zip")
    if ($run.ExitCode) { Stop-Setup '설정 ZIP 해제 실패' }
}
function Expand-Secrets {
    do {
        $secret=Read-Host '팩 비밀번호' -AsSecureString
        try {
            $plain=[Net.NetworkCredential]::new('',$secret).Password
            $code=1
            if (Test-MigPassword $plain) {
                $code=(Invoke-MigNative $seven @('x',"-p$plain","-o$private",'-y',"$PackDir\secrets.7z")).ExitCode
            } else { Write-MigWarn '최소 12자, 공백·따옴표·제어문자 금지' }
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
        $run=Invoke-MigNative powercfg.exe $argv
        $changes.power+=@{command=$cmd;exit=$run.ExitCode}
        if ($run.ExitCode) { Write-MigWarn "전원 설정 미적용 $cmd" $log }
    }
    $changes.s0=[bool]((Invoke-MigNative powercfg.exe @('/a') -Capture).Output -match 'S0')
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
        if ($Pin) { $run=Invoke-MigNative winget.exe ($argv+@('--version',$Pin)) }
        if (!$Pin -or $run.ExitCode) {
            if ($Pin) { Write-MigWarn "$Id $Pin 설치 실패. 기본 버전으로 재시도합니다." $log }
            $run=Invoke-MigNative winget.exe $argv
        }
        $code=$run.ExitCode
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
    $run=Invoke-MigNative $python @('-B','-m','pip','--version')
    if ($run.ExitCode) { Runtime-Issue pip }
    $packages='@openai/codex@0.178.0','@google/gemini-cli@0.72.0','@anthropic-ai/claude-code@2.1.345','playwright@1.65.0','@playwright/test@1.65.0'
    if (Get-Command npm.cmd -ErrorAction SilentlyContinue) {
        $run=Invoke-MigNative npm.cmd (@('install','-g')+$packages+@('--no-audit','--no-fund'))
        if ($run.ExitCode) {
            foreach ($package in $packages) {
                $run=Invoke-MigNative npm.cmd @('install','-g',$package,'--no-audit','--no-fund')
                if ($run.ExitCode) { Runtime-Issue $package }
            }
        }
    } else { Runtime-Issue npm }
    if ($IncludeOptional -and !$SkipOptional) {
        foreach ($id in 'Anthropic.Claude','OpenAI.ChatGPT','Obsidian.Obsidian','Google.Chrome') {
            Ensure-WingetPackage $id $id '' -Soft
        }
        Write-MigInfo 'Pickle과 Aside는 수동 설치하세요.'
        if (Get-Command npx.cmd -ErrorAction SilentlyContinue) {
            $run=Invoke-MigNative npx.cmd @('playwright','install','chromium')
            if ($run.ExitCode) { Write-MigWarn 'Chromium 설치 확인 필요' $log }
        }
    }
    Update-MigSessionPathFromRegistry
}
function Test-GitHub {
    if (!(Get-Command gh.exe -ErrorAction SilentlyContinue)) { return $false }
    $run=Invoke-MigNative gh.exe @('auth','status','--hostname','github.com')
    return $run.ExitCode -eq 0
}
function Add-MigSafeDirectory($Path) {
    $safe=$Path.Replace('\','/')
    $paths=Invoke-MigNative git @('config','--global','--get-all','safe.directory') -Capture
    if ($paths.ExitCode -notin 0,1) { Stop-Setup 'Git safe.directory 조회 실패' }
    if (@($paths.Output | ForEach-Object { $_.Replace('\','/').TrimEnd('/') }) -notcontains $safe) {
        $added=Invoke-MigNative git @('config','--global','--add','safe.directory',$safe)
        if ($added.ExitCode) { Stop-Setup 'Git safe.directory 등록 실패' }
    }
}
function Sync-Repository($Path,$Name,$Branch) {
    if (Test-Path -LiteralPath "$Path\.git") {
        $old=Get-MigGitInfo $Path
        if ($old.origin -notmatch ("[:/]khanzyg/"+[regex]::Escape($Name)+'(?:\.git)?$')) { Stop-Setup "origin 확인 필요 $Name" }
        foreach ($cmd in 'fetch origin',"checkout $Branch",'pull --ff-only') {
            $argv=$cmd.Split(' ')
            $run=Invoke-MigNative git (@('-C',$Path)+$argv)
            if ($run.ExitCode) { Stop-Setup "$Name $cmd 실패" }
        }
    } else {
        if ((Test-Path -LiteralPath $Path) -and (Get-ChildItem -LiteralPath $Path -Force | Select-Object -First 1)) { Stop-Setup "기존 파일 보호 $Path" }
        if (!(Test-GitHub)) { Stop-Setup 'gh auth login 후 재시도하세요.' }
        $run=Invoke-MigNative gh.exe @('repo','clone',"khanzyg/$Name",$Path)
        if ($run.ExitCode) {
            $run=Invoke-MigNative git @('clone',"https://github.com/khanzyg/$Name.git",$Path)
            if ($run.ExitCode) { Stop-Setup "$Name 복제 실패" }
        }
        $run=Invoke-MigNative git @('-C',$Path,'checkout',$Branch)
        if ($run.ExitCode) { Stop-Setup "$Name checkout 실패" }
    }
    $info=Get-MigGitInfo $Path
    if (!$info.git -or $info.branch -ne $Branch) { Stop-Setup "$Name $Branch 확인 필요" }
    Add-MigSafeDirectory $Path
    Write-MigInfo "$Name $Branch $($info.head) / safe.directory $Path" $log
}
function Assert-GateSupport {
    foreach ($file in 'launch_office.py','tunnel_state.py','bridge_watchdog.ps1') {
        if (![IO.File]::ReadAllText("$TargetRepo\scripts\$file").Contains('publish.pending')) {
            Stop-Setup 'main에 서버 이전 보호 기능을 먼저 병합하세요.'
        }
    }
    if (![IO.File]::ReadAllText("$TargetRepo\scripts\tunnel_state.py").Contains('_authority_allows')) { Stop-Setup '운영권 강제 버전 필요' }
}
function Install-Repositories {
    for ($i=0;$i -lt 5 -and !(Test-GitHub);$i++) {
        [void](Read-Host '별도 창에서 gh auth login --hostname github.com --git-protocol https --web 실행 후 Enter')
    }
    Sync-Repository $TargetRepo kdp-coloring-studio main
    Sync-Repository $TargetRevenue revenue master
    Assert-GateSupport
    if (!$SkipDesktopDeps -and !$SkipRuntimeInstall -and [IO.Directory]::Exists("$TargetRepo\desktop")) {
        Push-Location -LiteralPath "$TargetRepo\desktop"
        try {
            $op=if ([IO.File]::Exists("$TargetRepo\desktop\package-lock.json")) { 'ci' } else { 'install' }
            $run=Invoke-MigNative npm.cmd @($op,'--no-audit','--no-fund')
            if ($run.ExitCode) { throw 'npm' }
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
        if ($Area -eq 'repo' -and $rel -in (Get-MigPendingNames)) {
            $target="$pending\$rel"
        }
        Assert-MigPlainPath $target
        if ([IO.File]::Exists($target)) {
            if ((Get-FileHash -LiteralPath $target).Hash -eq (Get-FileHash -LiteralPath $file.FullName).Hash) { continue }
            $save="$backup\$Area\$rel"
            if ($save.Length -ge 248) {
                $short="$backup\long_$([guid]::NewGuid().ToString('N'))"
                Save-MigJson "$short.json" @{area=$Area;relative=$rel}
                $save="$short.bak"
            }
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
    foreach ($name in Get-MigPendingNames) {
        if ([IO.File]::Exists("$pending\$name")) { Set-MigPrivateFile "$pending\$name" }
    }
    $sid=[Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    foreach ($file in "$TargetRepo\.office_bridge.secret",
        "$TargetRevenue\data\api_accounts.json","$TargetRevenue\data\r2.json","$env:USERPROFILE\.npmrc") {
        if ([IO.File]::Exists($file)) {
            $run=Invoke-MigNative icacls.exe @($file,'/inheritance:r','/grant:r',("*"+$sid+':R'))
            if ($run.ExitCode) { Write-MigWarn '비밀 파일 ACL 수동 확인 필요' $log }
        }
    }
    # Restoring the user's .gitconfig can replace the entries added during clone.
    Add-MigSafeDirectory $TargetRepo
    Add-MigSafeDirectory $TargetRevenue
    $junction="$config\junctions_map.json"
    $argsMap=@('--home',$env:USERPROFILE,'--map',$junction)
    $created=Run-Restore (@('junctions-restore')+$argsMap)
    $checked=Run-Restore (@('junctions-verify')+$argsMap)
    Write-MigOk "링크 생성 $($created.created) 복구 $($created.repaired) 정상 $($checked.ok) / $($checked.total) 원본 끊김 제외 $($checked.skipped_broken.Count)" $log
    foreach ($dir in $base,"$TargetRepo\scripts\migration") {
        New-MigFolder $dir
        [IO.File]::Copy($junction,"$dir\junctions_map.json",$true)
    }
}
function Initialize-MigRestore {
    Assert-GateSupport
    Set-MigGate $TargetRepo $state.machine
    New-MigPrivateFolder $pending
    $binding="$base\pending_binding.json"
    if (Get-ChildItem -LiteralPath $pending -Force) {
        $old=Read-MigJson $binding
        if ($old.hash -ne $state.hash -or $old.repo -ne $TargetRepo) { Stop-Setup '이전 팩의 보류 파일을 먼저 확인하세요.' }
    }
    Save-MigJson $binding @{hash=$state.hash;repo=$TargetRepo}
    foreach ($name in Get-MigPendingNames) {
        $old="$TargetRepo\$name"
        Assert-MigPlainPath $old
        if ([IO.File]::Exists($old)) {
            New-MigPrivateFolder "$backup\before_staging"
            [IO.File]::Copy($old,"$backup\before_staging\$name")
            if (![IO.File]::Exists("$pending\$name")) { [IO.File]::Copy($old,"$pending\$name") }
            [IO.File]::Delete($old)
        }
    }
}
function Register-MigStaging {
    & "$PackDir\register_server_tasks.ps1" -RepoPath $TargetRepo -RevenuePath $TargetRevenue -Mode Staging
    Assert-MigTasks $true
}
function Start-Staging {
    Assert-GateSupport
    Set-MigGate $TargetRepo $state.machine
    foreach ($name in Get-MigPendingNames) {
        if ([IO.File]::Exists("$TargetRepo\$name")) { Stop-Setup 'Staging 저장소에 보류 대상 파일이 있습니다.' }
    }
    $python=Resolve-MigRealPython
    $pythonw=Resolve-MigRealPythonw
    $runtimePath="$base\runtime_state.json"
    $runtime=@{repo=$TargetRepo;revenue=$TargetRevenue;time=Get-MigTimestamp;mode='Staging'}
    if (!$pythonw -or !$python) { Stop-Setup 'python.exe와 pythonw.exe를 확인하세요.' }
    if (Get-MigListeners 8765) { $null=Get-MigBridgeOwner $TargetRepo $true }
    if (!(Get-MigListeners 8770)) {
        Start-MigLimitedTask Revenue $pythonw ('-B "'+$TargetRevenue+'\ui\server.py"') $TargetRevenue 8770
    }
    $ui=@(Get-MigListeners 8770)
    if ($ui.Count -ne 1 -or $ui[0].LocalAddress -ne '127.0.0.1' -or !(Test-MigRevenueOwner $ui[0] $TargetRevenue)) {
        Stop-Setup '8770 소유자 불일치'
    }
    $until=(Get-Date).AddSeconds(30)
    while (!(Test-MigRevenueHttp)) {
        if ((Get-Date) -ge $until) { Stop-Setup '8770 응답 실패' }
        Start-Sleep -Milliseconds 500
    }
    $runtime.pid8770=$ui[0].OwningProcess
    Save-MigJson $runtimePath $runtime
    if (!(Get-MigListeners 8765)) {
        $cmd='"'+$TargetRepo+'\scripts\launch_office.py" --no-tunnel --no-open --no-update --no-proxy'
        Start-MigLimitedTask Bridge $python $cmd $TargetRepo 8765
    }
    $owner=Get-MigBridgeOwner $TargetRepo $true
    $runtime.pid8765=$owner.listener
    $runtime.launcher=$owner.launcher
    $runtime.started=$owner.started
    $runtime.health=Wait-MigTunnelState off
    if ($runtime.health.pid -ne $owner.listener) { Stop-Setup '8765 응답 PID 불일치' }
    Save-MigJson $runtimePath $runtime
    Register-MigStaging
}
$index=0
$persist=$false
try {
    if (!$DryRun) {
        Assert-MigPlainPath $workRoot
        New-MigFolder $workRoot
        Assert-MigPlainPath "$workRoot\setup.lock"
        $lock=[IO.File]::Open("$workRoot\setup.lock",'OpenOrCreate','ReadWrite','None')
        foreach ($item in Get-ChildItem -LiteralPath $workRoot -Directory -Filter 'w*' -Force) {
            if ($item.Name -match '^w[0-9a-f]{8}$' -and $item.FullName -ne $work) {
                Assert-MigPlainPath $item.FullName
                if ([IO.File]::Exists("$($item.FullName)\.migration-work")) { Remove-MigWork $item.FullName }
            }
        }
        Assert-MigWorkPath $work
        if (Test-Path -LiteralPath $work) { Stop-Setup '임시 경로 충돌' }
        New-MigPrivateFolder $work
        $createdWork=$true
        [IO.File]::WriteAllText("$work\.migration-work",'setup')
    }
    $hash=(Get-FileHash -LiteralPath "$PackDir\manifest.json" -Algorithm SHA256).Hash
    $manifest=Read-MigJson "$PackDir\manifest.json"
    if (!$DryRun -and [IO.File]::Exists($statePath)) {
        $saved=Read-MigJson $statePath
        $samePack=$saved.hash -eq $hash -and $saved.machine -eq $state.machine -and $saved.repo -eq $TargetRepo -and $saved.revenue -eq $TargetRevenue
        if ($Resume -and !$samePack) { Stop-Setup '다른 팩 또는 대상입니다. 재개할 수 없습니다.' }
        if ($Resume -or ($samePack -and $saved.steps[6].status -eq 'VERIFIED' -and [IO.File]::Exists("$TargetRepo\_work\migration\publish.pending"))) {
            $Resume=$true
            $state=$saved
            foreach ($i in 0..8) { $state.steps[$i].name=$labels[$i] }
        }
    }
    if ([IO.File]::Exists("$TargetRepo\_work\server_authority.json")) { Stop-Setup '운영권 파일이 있는 저장소입니다. 설치를 중지합니다.' }
    $state.hash=$hash
    $persist=$true
    for ($index=0;$index -lt $labels.Count;$index++) {
        $title=$labels[$index]
        $waiting=$false
        Write-MigStep "$index. $title" $log
        # Recheck the pack on every run. Decrypted scratch files never persist by default.
        if ($Resume -and !$DryRun -and $index -notin 0,2,7,8 -and $state.steps[$index].status -eq 'VERIFIED') { continue }
        if ($index -eq 2 -and $Resume -and $state.steps[6].status -eq 'VERIFIED' -and $state.steps[4].status -eq 'VERIFIED') { continue }
        Record-Step RUNNING $title
        switch ($index) {
            0 { Check-Pack }
            1 {
                $facts=Get-MigPreflightFacts $TargetRepo $TargetRevenue $ExpectedUser (!$SkipRuntimeInstall)
                $checks=Test-MigPreflight $facts -AllowUserMismatch:$AllowUserMismatch -AllowRedirectedDesktop:$AllowRedirectedDesktop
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
                Initialize-MigRestore
                Expand-Secrets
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
    try {
        if ($createdWork -and !$KeepDecrypted -and [IO.File]::Exists("$work\.migration-work")) { Remove-MigWork $work }
    } finally {
        if ($lock) { $lock.Dispose() }
        if ($SelfElevated -and !$DryRun -and !$NoPause) { [void](Read-Host '계속하려면 Enter') }
    }
}
