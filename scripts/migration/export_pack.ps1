param(
    [string]$OutDir,
    [string]$RevenueDir=(Join-Path $env:USERPROFILE 'revenue'),
    [string]$SevenZipPath,
    [string]$BackupPrefix=('backup/local-branches-'+(Get-Date -Format yyyyMMdd)),
    [switch]$DryRun,[switch]$NoPushBackup,[switch]$SkipGitBackup,
    [switch]$IncludeOptional,[switch]$IncludeAllEnvSecrets,[int]$MinFreeGb=5
)
$ErrorActionPreference='Stop'
. "$PSScriptRoot\migration_common.ps1"
Set-MigrationUtf8Console
$repo=[IO.Path]::GetFullPath("$PSScriptRoot\..\..")
$RevenueDir=[IO.Path]::GetFullPath($RevenueDir).TrimEnd('\')
$stamp=Get-Date -Format yyyyMMdd_HHmmssfff
if (!$OutDir) { $OutDir="$env:USERPROFILE\Desktop\MungchiPack_$stamp" }
$OutDir=[IO.Path]::GetFullPath($OutDir)
$work="$env:TEMP\MM\e"+[guid]::NewGuid().ToString('N').Substring(0,8)
$archiveBase="$env:LOCALAPPDATA\MungchiMigration\export_$stamp"
$scanPath=$archiveBase+'_scan_report.json'
$pushPath=$archiveBase+'_push.json'
$stage="$work\config"
$private="$work\secrets"
$helper="$PSScriptRoot\server_migrate.py"
$forbidden='(^|\\)(auth\.json|\.credentials\.json|oauth_creds\.json|\.claude\.json|.*\.(dpapi|lock|pid|tmp|log)|\.office_bridge\.(token|tunnel|failover\.json)|tunnel_state\.last\.json|bridge_watchdog[^\\]*|cookies|logs|worktrees|\.git|__pycache__|\.venv|node_modules|tokens|\.ui_token|\.env(?:\..*)?|User Data|Tailscale)(\\|$)'
$report=@{status='running';git_backup=@{status='skipped'};exclusions_removed=0;excluded=0}
$log=$null
$createdWork=$false
function Step($Name) {
    $report.step=$Name
    Write-MigStep $Name $log
    if ($log) { Save-MigJson "$OutDir\export_report.json" $report }
}
function Run-Helper([string[]]$Commands) {
    $r=Invoke-MigPy $py $helper $Commands $log
    if ($r.ExitCode -ne 0 -or !$r.Json) { throw 'Python 도구 실패' }
    $r.Json
}
function Copy-Selected($Root,$Dest,[string[]]$Names) {
    foreach ($name in $Names) {
        $name=$name.Replace('/','\')
        if ($name -match $forbidden) { $report.excluded++; continue }
        $src=[IO.Path]::GetFullPath("$Root\$name")
        if (!$src.StartsWith($Root.TrimEnd('\')+'\',[StringComparison]::OrdinalIgnoreCase)) { throw '경로' }
        if (!(Test-Path -LiteralPath $src)) { continue }
        try { Assert-MigPlainPath $src } catch { $report.excluded++; continue }
        foreach ($file in Get-MigFiles $src) {
            $rel=$file.FullName.Substring($Root.TrimEnd('\').Length+1)
            if ($rel -match $forbidden) { $report.excluded++; continue }
            $to="$Dest\$rel"
            New-MigFolder ([IO.Path]::GetDirectoryName($to))
            [IO.File]::Copy($file.FullName,$to,$true)
        }
    }
}
function New-SecretArchive($Exe,$Archive) {
    Push-Location -LiteralPath $private
    try {
        while ($true) {
            $a=Read-Host '팩 비밀번호 12자 이상' -AsSecureString
            $b=Read-Host '같은 비밀번호 다시 입력' -AsSecureString
            try {
                $plain=[Net.NetworkCredential]::new('',$a).Password
                if ((Test-MigPassword $plain) -and $plain -ceq [Net.NetworkCredential]::new('',$b).Password) { break }
                $plain=$null
                Write-MigWarn '최소 12자, 공백·따옴표·제어문자 금지. 두 입력을 확인하세요. 다시 입력하세요.'
            } finally { $a.Dispose(); $b.Dispose() }
        }
        $run=Invoke-MigNative $Exe @('a','-t7z','-mhe=on','-mx=9',"-p$plain",$Archive,'*')
        if ($run.ExitCode) { throw '압축' }
        $run=Invoke-MigNative $Exe @('t',"-p$plain",$Archive)
        if ($run.ExitCode) { throw '압축 검사' }
        $plain=$null
        # Supply a deliberately wrong, short password so listing cannot prompt.
        $run=Invoke-MigNative $Exe @('l','-px',$Archive)
        if ($run.ExitCode -ne 2) { throw '헤더 암호화' }
    } finally { $plain=$null; [GC]::Collect(); Pop-Location }
}
try {
    Step '1. 원본 및 여유 공간'
    $py=Resolve-MigRealPython
    $git=Get-MigGitInfo $repo
    if (!$git.git -or !$py) { throw 'Git 또는 Python 확인' }
    $rev=Get-MigGitInfo $RevenueDir
    $db="$RevenueDir\out\revenue.db"
    $rev.db_bytes=if ([IO.File]::Exists($db)) { (Get-Item -LiteralPath $db).Length } else { 0 }
    $backupCount=0
    foreach ($branch in (Get-MigGitOutput @('-C',$repo,'for-each-ref','--format=%(refname)','refs/heads/'))) {
        if ($branch -notlike 'refs/heads/backup/*' -and (Get-MigGitOutput @('-C',$repo,'rev-list','-1',$branch,'--not','--remotes=origin'))) { $backupCount++ }
    }
    $health=[bool](Get-MigHealth)
    $tcp=[Net.Sockets.TcpClient]::new()
    try { $tcp.Connect('127.0.0.1',8770) } catch {}
    Write-MigInfo "원본 $repo / 수익 $RevenueDir / 출력 $OutDir"
    Write-MigInfo "8765 응답 $health / 8770 연결 $($tcp.Connected) / 백업 대상 $backupCount"
    $tcp.Dispose()
    Write-MigInfo (ConvertTo-Json -InputObject @{repo=$git;revenue=$rev} -Compress)
    if ($DryRun) {
        Push-Location -LiteralPath $PSScriptRoot
        try {
            $run=Invoke-MigNative $py @('-B','-c',"import server_migrate as m, pathlib; h=pathlib.Path.home(); print(sum(k=='link' for n in m.ROOTS for p,k in m.walk(h/n,m.SKILL_SKIP)))") -Capture
            if ($run.ExitCode) { throw '스킬 링크 확인 실패' }
            $count=$run.Output[0]
            $scan=Invoke-MigPy $py $helper @('scan-git-secrets','--repo',$repo)
            if ($scan.ExitCode -notin 0,2 -or $null -eq $scan.Json.blocking_count) { throw 'Git 검사 실패' }
            Write-MigInfo "Git 비밀 검사 차단 $($scan.Json.blocking_count)건"
        } finally { Pop-Location }
        Write-MigInfo "스킬 링크 $count / 제외 $forbidden / 기본 제외 media, 브라우저, 자격 증명"
    }
    foreach ($root in $OutDir,$work) {
        if ([IO.DriveInfo]::new([IO.Path]::GetPathRoot($root)).AvailableFreeSpace -lt ($MinFreeGb*1GB)) {
            Write-MigFail "$MinFreeGb GB 이상 확보하세요."; throw '공간'
        }
    }
    if ($DryRun) { return }
    Assert-MigPlainPath $OutDir
    if ((Test-Path -LiteralPath $OutDir) -and (Get-ChildItem -LiteralPath $OutDir -Force | Select-Object -First 1)) {
        Write-MigFail '새 빈 출력 폴더를 지정하세요.'; throw '출력 경로'
    }
    New-MigFolder $OutDir
    Assert-MigWorkPath $work
    if (Test-Path -LiteralPath $work) { throw '임시 경로 충돌' }
    New-MigPrivateFolder $work
    $createdWork=$true
    New-MigFolder "$stage\home"
    New-MigFolder $private
    $log=New-MigLogPath export
    Step '2. Git 미푸시 커밋 검사와 백업'
    if (!$SkipGitBackup) {
        $scan=Invoke-MigPy $py $helper @('scan-git-secrets','--repo',$repo,'--out',$scanPath) $log
        if ($scan.ExitCode -eq 2) {
            $findings=(Read-MigJson $scanPath).blocking
            $files=@($findings.path | Sort-Object -Unique).Count
            $rules=@($findings.rule | Sort-Object -Unique).Count
            $report.git_backup=@{status='blocked_secrets';count=$scan.Json.blocking_count;files=$files;rules=$scan.Json.summary_by_rule}
            Write-MigWarn "비밀 의심 파일 $files 개, 규칙 $rules 개. 푸시 차단." $log
        } elseif ($scan.ExitCode -ne 0 -or !$scan.Json.ok) {
            $report.git_backup.status='scan_failed'
            Write-MigWarn '검사 실패. 푸시 생략.' $log
        } elseif ($NoPushBackup) { $report.git_backup.status='no_push' }
        else {
            $push=Invoke-MigPy $py $helper @('push-backup-branches','--repo',$repo,'--prefix',$BackupPrefix,'--remote','origin') $log
            Save-MigJson $pushPath @{exit=$push.ExitCode;result=$push.Json}
            $report.git_backup=@{status='ok';result=$push.Json}
            if ($push.Json.blocked) {
                $report.git_backup.status='blocked_secrets'
                Write-MigWarn '푸시 직전 재검사에서 비밀 의심 항목 검출. 백업 차단.' $log
            } elseif ($push.ExitCode -ne 0 -or !$push.Json.ok) {
                $report.git_backup.status='push_failed'
                Write-MigWarn '백업 푸시 실패. 보고서를 확인하세요.' $log
            }
        }
    }
    Step '3. SQLite 일관성 백업'
    if ([IO.File]::Exists($db)) {
        $report.db=Run-Helper @('db-backup','--src',$db,'--out',"$stage\revenue\out\revenue.db",'--report',"$work\db_report.json")
        if (!$report.db.ok) { throw 'DB' }
    } else { Write-MigWarn '수익 DB 없음' $log }
    Step '4. 스킬과 링크 지도'
    $report.skills=Run-Helper @('skills-export','--home',$env:USERPROFILE,'--out-dir',"$stage\home",'--map-out',"$stage\junctions_map.json")
    Write-MigInfo "스킬 파일 $($report.skills.copied_files)개" $log
    if ($report.skills.broken_links) { Write-MigWarn "끊긴 링크 $($report.skills.broken_links)개" $log }
    Step '5. 허용 파일과 비밀 분리'
    Copy-Selected $env:USERPROFILE "$stage\home" @(
        '.codex\config.toml','.codex\AGENTS.md','.codex\hooks.json','.codex\director.config.toml',
        '.claude\settings.json','.claude\CLAUDE.md','.claude\hooks','.claude\rules','.claude\agents','.claude\commands','.gemini\settings.json','.gemini\GEMINI.md',
        '.gemini\config\mcp_config.json','.gemini\antigravity-cli\settings.json','.grok\config.toml',
        '.grok\AGENTS.md','.grok\trusted_folders.toml','.gitconfig','.ssh\known_hosts'
    )
    Copy-Selected $repo "$stage\repo" @(
        '.office_bridge_state.json','.office_bridge_state.live-rev','.office_bridge_state.jobs','.office_board.json',
        '.office_callers.json','.office_projects.json','scripts\chef.config.json','_work\office_talk\mailbox.json',
        '_work\chef\approvals','_work\chef\jobs\checkpoints','_work\chef\idempotency-jobs.json',
        '_work\chef\events.meta.json','_work\chef\projects-cache.json'
    )
    if ($IncludeOptional) { Copy-Selected $repo "$stage\repo" @('_work\chef','.office_inbox_files') }
    if ($rev.git) {
        $changed=@(Get-MigGitOutput @('-C',$RevenueDir,'-c','core.quotePath=false','ls-files','--others','--exclude-standard','--modified'))
        foreach ($path in $changed) {
            if ($path -match '^(data/(api_accounts|r2)\.json|media/|out/revenue\.db|")|(^|/)(.*secret.*|.*credential.*|.*\.pem|\.npmrc)$') {
                $report.excluded++; continue
            }
            Copy-Selected $RevenueDir "$stage\revenue" @($path)
        }
    } else { Write-MigWarn '수익 Git 없음. DB와 지정 비밀만 이전합니다.' $log }
    Copy-Selected $env:APPDATA "$stage\appdata" @('mungchi-ai-office\config.json')
    Copy-Selected $repo "$private\repo" @('.office_bridge.secret','.office_desk_relay.json','.office_ngrok.json')
    Copy-Selected $env:USERPROFILE "$private\home" @('.npmrc','.codex\secrets')
    Copy-Selected $RevenueDir "$private\revenue" @('data\api_accounts.json','data\r2.json')
    $roots=@{home=$env:USERPROFILE;repo=$repo;localappdata=$env:LOCALAPPDATA}
    $portable=@{}
    foreach ($entry in (Get-MigPortableMap).GetEnumerator()) {
        $area,$path=$entry.Value -split '/',2
        $src=Join-Path $roots[$area] $path
        if ([IO.File]::Exists($src)) {
            New-MigFolder "$stage\portable\$area"
            [IO.File]::Copy($src,"$stage\portable\$area\$($entry.Key).exe")
            $portable[$entry.Key]=$entry.Value
        }
    }
    Save-MigJson "$stage\portable_map.json" $portable
    $envPublic=@{}
    $envPrivate=@{}
    $report.secret_env_names=@()
    $allowed='GEMINI_API_KEY','FIGMA_API_KEY','STITCH_API_KEY','OBSIDIAN_YG_BRAIN_MCP_TOKEN','SILTEM_GMAIL_APP_PASSWORD','TWENTY_FIRST_API_KEY'
    foreach ($item in [Environment]::GetEnvironmentVariables('User').GetEnumerator()) {
        $name=$item.Key
        if ($name -match '^(Path|TEMP|TMP|OneDrive.*|USERNAME|USERPROFILE|PSModulePath)$') { continue }
        if ($name -match 'KEY|TOKEN|SECRET|PASSWORD|PASS|CREDENTIAL|^(BITHUMB|TUESBELLE)_') {
            $report.secret_env_names+=$name
            if ($IncludeAllEnvSecrets -or $name -in $allowed) { $envPrivate[$name]=$item.Value }
        } else { $envPublic[$name]=$item.Value }
    }
    Save-MigJson "$stage\env_user.json" $envPublic
    Save-MigJson "$private\env_secrets.json" $envPrivate
    Save-MigJson "$stage\path_map.json" @{
        old_home=$env:USERPROFILE;new_home='{{USERPROFILE}}';old_repo=$repo;new_repo='{{REPO}}'
        old_revenue=$RevenueDir;new_revenue='{{REVENUE}}';source_username=$env:USERNAME
    }
    foreach ($file in Get-MigFiles $work) {
        if ($file.FullName.Substring($work.Length+1) -match $forbidden) {
            Remove-Item -LiteralPath $file.FullName -Force
            $report.exclusions_removed++
        }
    }
    Step '6. 설정 ZIP'
    $report.zip=Run-Helper @('zip-dir','--src',$stage,'--out',"$OutDir\config_pack.zip",'--secrets-dir',"$private\embedded")
    Write-MigInfo "추가 암호화 파일 $($report.zip.protected_files)개" $log
    Step '7. 비밀 암호화와 헤더 검사'
    $seven=Install-MigSevenZip $SevenZipPath
    New-SecretArchive $seven "$OutDir\secrets.7z"
    Remove-MigWork "$work\secrets"
    Step '8. 설치 파일과 목록'
    foreach ($name in 'bootstrap.cmd','migration_common.ps1','setup_server.ps1','verify_server.ps1','cutover_server.ps1','register_server_tasks.ps1','revenue_8770_watchdog.ps1','revenue_8770_watchdog_hidden.vbs','server_migrate.py') {
        [IO.File]::Copy("$PSScriptRoot\$name","$OutDir\$name")
    }
    foreach ($name in 'junctions_map.json','path_map.json') { [IO.File]::Copy("$stage\$name","$OutDir\$name") }
    [IO.File]::Copy("$repo\README-서버이전.txt","$OutDir\README-서버이전.txt")
    $meta=@{machine=$env:COMPUTERNAME;username=$env:USERNAME;windows=[Environment]::OSVersion.VersionString
        arch=$env:PROCESSOR_ARCHITECTURE;time_kst=Get-MigTimestamp;tools=Get-MigTools $repo}
    Save-MigJson "$OutDir\meta.json" $meta
    $report.repo=$git
    $report.revenue=$rev
    $report.step='9. 무결성 목록'
    $report.status='packed'
    Save-MigJson "$OutDir\inventory.json" ($meta+$report)
    Save-MigJson "$OutDir\export_report.json" $report
    Write-MigStep $report.step $log
    $manifest=Run-Helper @('build-manifest','--pack',$OutDir,'--out',"$OutDir\manifest.json",'--meta',"$OutDir\meta.json")
    $sha=(Get-FileHash -LiteralPath "$OutDir\manifest.json" -Algorithm SHA256).Hash
    [IO.File]::WriteAllText("$OutDir\manifest.sha256","$sha  manifest.json")
    foreach ($name in 'config_pack.zip','secrets.7z','manifest.json') {
        Write-MigOk "$name $((Get-Item -LiteralPath "$OutDir\$name").Length) bytes SHA-256 $((Get-FileHash -LiteralPath "$OutDir\$name").Hash)"
    }
    Get-ChildItem -LiteralPath $OutDir -Name
    Write-MigTitle "git_backup.status=$($report.git_backup.status) / 검사 당시 미푸시 브랜치 $backupCount / 추적 변경 $($git.tracked) / 미추적 $($git.untracked)" $log
    Write-MigInfo "검사 및 푸시 기록(실행한 항목만) $archiveBase*.json" $log
    Write-MigWarn '미커밋 변경과 stash는 백업 브랜치에 포함되지 않습니다.'
    Write-MigTitle '비밀번호는 Drive에 절대 올리지 말고 휴대폰이나 비밀번호 관리자에 보관하세요.'
} catch {
    $report.status='failed'
    Write-MigFail "$($report.step) 중단. 경로, 권한, 도구 설치와 디스크를 확인하세요." $log
    if ($log) { Save-MigJson "$OutDir\export_report.json" $report }
    exit 1
} finally { if ($createdWork -and [IO.Directory]::Exists($work)) { Remove-MigWork $work } }
