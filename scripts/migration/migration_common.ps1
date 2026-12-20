# Dot-source only. Never log native arguments, raw stderr, credentials or full health payloads.
function Set-MigrationUtf8Console {
    chcp.com 65001 > $null
    [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
    [Console]::InputEncoding = [Text.UTF8Encoding]::new($false)
    $global:OutputEncoding = [Console]::OutputEncoding
    $script:OutputEncoding = [Console]::OutputEncoding
    $env:PYTHONUTF8='1'
    $env:PYTHONIOENCODING='utf-8'
}
function Get-MigTimestamp { [DateTimeOffset]::UtcNow.ToOffset([TimeSpan]::FromHours(9)).ToString('o') }
function New-MigFolder($Path) { [void][IO.Directory]::CreateDirectory([IO.Path]::GetFullPath($Path)) }
function New-MigLogPath($Name) {
    $dir = Join-Path $env:LOCALAPPDATA MungchiMigration
    New-MigFolder $dir
    Join-Path $dir ($Name+'_'+(Get-Date -Format yyyyMMdd_HHmmssfff)+'.log')
}
function Write-MigLine($Label,$Color,$Message,$LogPath) {
    $line = "[$Label] $Message"
    Write-Host $line -ForegroundColor $Color
    if ($LogPath) { [IO.File]::AppendAllText($LogPath,"$(Get-MigTimestamp) $line"+[Environment]::NewLine) }
}
function Write-MigTitle($Message,$LogPath) { Write-MigLine '이전' Cyan $Message $LogPath }
function Write-MigStep($Message,$LogPath) { Write-MigLine '단계' Blue $Message $LogPath }
function Write-MigOk($Message,$LogPath) { Write-MigLine '성공' Green $Message $LogPath }
function Write-MigWarn($Message,$LogPath) { Write-MigLine '주의' Yellow $Message $LogPath }
function Write-MigFail($Message,$LogPath) { Write-MigLine '실패' Red $Message $LogPath }
function Write-MigInfo($Message,$LogPath) { Write-MigLine '정보' Gray $Message $LogPath }
function Read-MigJson($Path) { [IO.File]::ReadAllText($Path) | ConvertFrom-Json -ErrorAction Stop }
function Save-MigJson($Path,$Data) {
    New-MigFolder ([IO.Path]::GetDirectoryName($Path))
    $temp = $Path+'.'+[guid]::NewGuid()+'.tmp'
    [IO.File]::WriteAllText($temp,(ConvertTo-Json -InputObject $Data -Depth 30),[Text.UTF8Encoding]::new($false))
    try {
        if ([IO.File]::Exists($Path)) {
            $previous=$temp+'.old'
            [IO.File]::Replace($temp,$Path,$previous)
            [IO.File]::Delete($previous)
        } else { [IO.File]::Move($temp,$Path) }
    } finally { if ([IO.File]::Exists($temp)) { [IO.File]::Delete($temp) } }
}
function Test-MigAdmin {
    $principal = [Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
    $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}
function Invoke-MigElevation($File,$Bound) {
    $argv = @('-NoProfile','-ExecutionPolicy','Bypass','-File',('"'+$File+'"'))
    foreach ($key in $Bound.Keys) {
        $value = $Bound[$key]
        if ($value -is [switch]) { if ($value) { $argv += "-$key" } }
        else {
            if ($value -match '"') { throw '잘못된 인자' }
            $argv += @("-$key",('"'+($value -replace '(\\+)$','$1$1')+'"'))
        }
    }
    try { return (Start-Process powershell.exe -Verb RunAs -ArgumentList $argv -Wait -PassThru).ExitCode }
    catch { Write-MigFail '관리자 승격이 취소되거나 실패했습니다. UAC에서 예를 선택하세요.'; return 1 }
}
function Resolve-MigRealPython {
    $candidates = @("$env:LOCALAPPDATA\Programs\Python\Python312\python.exe")
    $candidates += @(Get-Command python.exe -All -ErrorAction SilentlyContinue | ForEach-Object { $_.Source })
    foreach ($exe in $candidates) {
        if (!$exe -or $exe -match '\\WindowsApps\\' -or ![IO.File]::Exists($exe)) { continue }
        try {
            & $exe -B -c 'import sys; sys.exit(sys.version_info < (3,9))' *> $null
            if ($LASTEXITCODE -eq 0) { return $exe }
        } catch {}
    }
    return $null
}
function Resolve-MigRealPythonw {
    $py = Resolve-MigRealPython
    if ($py) {
        $exe = Join-Path ([IO.Path]::GetDirectoryName($py)) pythonw.exe
        if ([IO.File]::Exists($exe)) { return $exe }
    }
    return $null
}
function Invoke-MigPy([string]$Python,[string]$Helper,[string[]]$Arguments,[string]$LogPath) {
    $env:PYTHONUTF8='1'
    $lines = @(& $Python -B $Helper @Arguments 2>$null)
    $code = $LASTEXITCODE
    $json = $null
    for ($i=$lines.Count-1; $i -ge 0; $i--) {
        try { $json = $lines[$i] | ConvertFrom-Json -ErrorAction Stop; break } catch {}
    }
    if ($LogPath) { Write-MigInfo "Python 종료 코드 $code" $LogPath }
    [pscustomobject]@{ExitCode=$code;Stdout=($lines -join [Environment]::NewLine);Json=$json}
}
function Get-MigCommandVersion([string]$Name,[string[]]$VersionArgs=@('--version')) {
    $exe = (Get-Command $Name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1).Source
    if (!$exe -or $exe -match '\\WindowsApps\\python') { return $null }
    try {
        $out = @(& $exe @VersionArgs 2>$null)
        if ($LASTEXITCODE -eq 0 -and ($out -join ' ') -match '(?<!\d)\d+\.\d+(?:\.\d+)*') {
            return [pscustomobject]@{Path=$exe;Version=$Matches[0]}
        }
    } catch {}
    return $null
}
function Get-MigTools($RepoPath) {
    $versions = [ordered]@{}
    foreach ($name in 'python','node','git','gh','pwsh','ffmpeg','tailscale','cloudflared','ngrok','magick','7z','codex','claude','agy','gemini','grok') {
        $arg = switch ($name) { 'ffmpeg' {'-version'} '7z' {'i'} 'tailscale' {'version'} 'ngrok' {'version'} default {'--version'} }
        $exe = $name
        if ($name -eq '7z') { $exe = Find-MigSevenZip }
        if ($name -eq 'ngrok' -and [IO.File]::Exists("$RepoPath\ngrok.exe")) { $exe="$RepoPath\ngrok.exe" }
        $versions[$name] = if ($exe) { Get-MigCommandVersion $exe @($arg) }
    }
    $versions
}
function Update-MigSessionPathFromRegistry {
    $env:Path = [Environment]::GetEnvironmentVariable('Path','Machine')+';'+[Environment]::GetEnvironmentVariable('Path','User')
}
function Add-MigUserPathEntries([string[]]$Entries) {
    $old = [Environment]::GetEnvironmentVariable('Path','User')
    $parts = @($old -split ';' | Where-Object { $_ })
    $seen = @{}
    foreach ($p in $parts) { $seen[$p.TrimEnd('\')] = $true }
    $new = @()
    foreach ($p in $Entries) {
        $key = $p.TrimEnd('\')
        if (!$seen[$key]) { $new += $key; $seen[$key]=$true }
    }
    if ($new.Count) { [Environment]::SetEnvironmentVariable('Path',(($new+$parts) -join ';'),'User') }
    Update-MigSessionPathFromRegistry
}
function Test-MigPreflight([hashtable]$Facts,[switch]$AllowUserMismatch,[switch]$AllowRedirectedDesktop) {
    function Check($Id,$Bad,$Message,$Fix,[bool]$Warning=$false) {
        $status = if (!$Bad) {'pass'} elseif ($Warning) {'warn'} else {'fail'}
        [pscustomobject]@{Id=$Id;Status=$status;Message=$Message;Fix=$(if ($Bad) {$Fix} else {''})}
    }
    $f=$Facts
    Check admin (!$f['is_admin']) '관리자 권한' '관리자로 실행하세요.'
    $ver=[version]'0.0'
    [void][version]::TryParse([string]$f['ps_version'],[ref]$ver)
    Check windows ($f['windows_build'] -lt 19041 -or !$f['is_x64'] -or $ver -lt [version]'5.1') 'Windows x64 및 PowerShell' '빌드 19041 이상과 PowerShell 5.1 이상이 필요합니다.'
    Check disk ($f['disk_free_gb'] -lt 20) "C 여유 $($f['disk_free_gb']) GB" '20 GB 이상 확보하세요.'
    $desktop=([string]$f['desktop_path']).TrimEnd('\')
    $profilePath=([string]$f['userprofile']).TrimEnd('\')
    Check onedrive_desktop ($desktop -ne "$profilePath\Desktop" -or $desktop -match '\\OneDrive\\') "바탕 화면 $desktop" 'OneDrive 바탕 화면 백업을 끄고 기본 위치로 복원하세요.' $AllowRedirectedDesktop
    Check home_matches_user (($profilePath -split '\\')[-1] -ne $f['username']) '홈 폴더명' '계정과 홈 폴더 이름을 맞추세요.'
    Check username ($f['username'] -ne $f['expected_username']) "기대 계정 $($f['expected_username'])" '계정을 확인하거나 -AllowUserMismatch를 사용하세요.' $AllowUserMismatch
    $alias=$f['python_command_path'] -match '\\WindowsApps\\python'
    Check store_python_alias $alias 'Python 실행 별칭' '앱 실행 별칭에서 python을 끄세요. 설치 시 실제 Python을 PATH 앞에 둡니다.' (!$f['real_python_path'] -and $f['runtime_install_planned'])
    Check utf8_korean_path (!$f['utf8_roundtrip_ok']) '한글 경로 왕복' 'TEMP 쓰기 권한과 UTF-8 설정을 확인하세요.'
    $owners="8765 $($f['port_8765_owner']) / 8770 $($f['port_8770_owner'])"
    Check ports_8765_8770 ($f['port_8765_in_use'] -or $f['port_8770_in_use']) $owners "점유 프로세스를 확인하세요. $owners"
    Check bitlocker ($f['bitlocker_status'] -ne 'on') "BitLocker $($f['bitlocker_status'])" '자동 로그인 전 디스크 암호화를 권장합니다.' $true
    Check ac_power (!$f['on_ac_power']) 'AC 전원' '전원을 연결하세요.' $true
    Check existing_target ($f['target_repo_nonempty'] -and !$f['target_repo_is_git']) '대상 저장소' '비어 있는 폴더나 기존 Git 저장소를 지정하세요.'
}
function Test-MigPreflightHasFailure($Checks) { @($Checks | Where-Object Status -eq fail).Count -gt 0 }
function Test-MigKoreanPath {
    $dir=Join-Path $env:TEMP ('뭉치_이전_테스트_'+[guid]::NewGuid())
    $file=Join-Path $dir '한글파일.txt'
    try {
        New-MigFolder $dir
        [IO.File]::WriteAllText($file,'한글 확인 OK')
        return [IO.File]::ReadAllText($file) -ceq '한글 확인 OK'
    } catch { return $false }
    finally {
        if ([IO.File]::Exists($file)) { [IO.File]::Delete($file) }
        if ([IO.Directory]::Exists($dir)) { [IO.Directory]::Delete($dir) }
    }
}
function Get-MigBitLocker {
    try {
        $vol=Get-CimInstance -Namespace root/cimv2/security/microsoftvolumeencryption -ClassName Win32_EncryptableVolume -Filter "DriveLetter='C:'" -ErrorAction Stop
        if ($vol.ProtectionStatus -eq 1) { return 'on' }
        if ($vol.ProtectionStatus -eq 0) { return 'off' }
    } catch {}
    'unknown'
}
function Get-MigListeners($Port) {
    Get-NetTCPConnection -State Listen -ErrorAction Stop | Where-Object LocalPort -eq $Port
}
function Get-MigPreflightFacts($RepoPath,$RevenuePath,$ExpectedUser,[bool]$RuntimeInstallPlanned) {
    $cmd=(Get-Command python.exe -ErrorAction SilentlyContinue).Source
    $ac=$true
    try {
        $battery=Get-CimInstance Win32_Battery -ErrorAction Stop
        if ($battery.BatteryStatus -in 1,4,5) { $ac=$false }
    } catch {}
    $facts=@{
        is_admin=Test-MigAdmin;windows_build=[Environment]::OSVersion.Version.Build
        is_x64=[Environment]::Is64BitOperatingSystem;ps_version=$PSVersionTable.PSVersion.ToString()
        disk_free_gb=([IO.DriveInfo]::new('C').AvailableFreeSpace / 1GB)
        desktop_path=[Environment]::GetFolderPath('Desktop');userprofile=$env:USERPROFILE
        username=$env:USERNAME;expected_username=$ExpectedUser;store_python_alias=($cmd -match '\\WindowsApps\\python')
        real_python_path=Resolve-MigRealPython;python_command_path=$cmd;runtime_install_planned=$RuntimeInstallPlanned
        utf8_roundtrip_ok=Test-MigKoreanPath;bitlocker_status=Get-MigBitLocker;on_ac_power=$ac
        target_repo_exists=(Test-Path -LiteralPath $RepoPath);target_repo_is_git=(Test-Path -LiteralPath "$RepoPath\.git")
        target_repo_nonempty=$false
    }
    foreach ($dir in $RepoPath,$RevenuePath) {
        if ((Test-Path -LiteralPath $dir) -and (Get-ChildItem -LiteralPath $dir -Force | Select-Object -First 1)) {
            $facts.target_repo_nonempty=$true
            if (!(Test-Path -LiteralPath "$dir\.git")) { $facts.target_repo_is_git=$false; break }
            $facts.target_repo_is_git=$true
        }
    }
    foreach ($port in 8765,8770) {
        $listeners=@(Get-MigListeners $port)
        $facts["port_$( $port )_in_use"]=$listeners.Count -gt 0
        $facts["port_$( $port )_owner"]=($listeners | ForEach-Object {
            "PID $($_.OwningProcess) $((Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue).ProcessName)"
        }) -join ', '
    }
    $facts
}

function Get-MigMachineId {
    try { $value=(Get-ItemProperty -LiteralPath 'HKLM:\SOFTWARE\Microsoft\Cryptography' -Name MachineGuid -ErrorAction Stop).MachineGuid }
    catch { $value=$null }
    if (!$value) { $value=$env:COMPUTERNAME }
    $hash=[Security.Cryptography.SHA256]::Create()
    try { 'm-'+([BitConverter]::ToString($hash.ComputeHash([Text.Encoding]::UTF8.GetBytes($value.ToLowerInvariant())))).Replace('-','').Substring(0,12).ToLowerInvariant() }
    finally { $hash.Dispose() }
}
function Find-MigSevenZip($Hint) {
    foreach ($path in $Hint,(Get-Command 7z.exe -ErrorAction SilentlyContinue).Source,'C:\Program Files\7-Zip\7z.exe','C:\Program Files (x86)\7-Zip\7z.exe') {
        if ($path -and [IO.File]::Exists($path)) { return [IO.Path]::GetFullPath($path) }
    }
}
function Install-MigSevenZip($Hint) {
    $exe=Find-MigSevenZip $Hint
    if (!$exe -and (Get-Command winget.exe -ErrorAction SilentlyContinue)) {
        & winget.exe install --id 7zip.7zip -e --silent --accept-package-agreements --accept-source-agreements *> $null
        $exe=Find-MigSevenZip $Hint
    }
    if (!$exe) { Write-MigFail '7-Zip을 설치한 뒤 다시 실행하세요.'; throw '7-Zip' }
    $exe
}
function New-MigPrivateFolder($Path) {
    New-MigFolder $Path
    $sid=[Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    & icacls.exe $Path /inheritance:r /grant:r ("*"+$sid+':(OI)(CI)F') *> $null
    if ($LASTEXITCODE) { throw 'ACL' }
}
function Assert-MigNoLinks($Root) {
    foreach ($entry in Get-ChildItem -LiteralPath $Root -Force -ErrorAction Stop) {
        if ($entry.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw '임시 폴더 안에 링크가 있습니다.' }
        if ($entry.PSIsContainer) { Assert-MigNoLinks $entry.FullName }
    }
}
function Remove-MigWork($Path) {
    $root=[IO.Path]::GetFullPath("$env:LOCALAPPDATA\MungchiMigration\work")
    $full=[IO.Path]::GetFullPath($Path)
    if (!$full.StartsWith($root+'\',[StringComparison]::OrdinalIgnoreCase) -or
        $full.Substring($root.Length+1) -notmatch '^(setup|export)_[a-z0-9_]+(\\secrets)?$') { throw '작업 경로 확인 필요' }
    if (Test-Path -LiteralPath $full) {
        Assert-MigPlainPath $full
        Assert-MigNoLinks $full
        Remove-Item -LiteralPath $full -Force -Recurse -ErrorAction Stop
        if (Test-Path -LiteralPath $full) { throw '임시 파일 정리 실패' }
    }
}
function Assert-MigPlainPath($Path) {
    $p=[IO.Path]::GetFullPath($Path)
    while ($p) {
        if ((Test-Path -LiteralPath $p) -and ([IO.File]::GetAttributes($p) -band [IO.FileAttributes]::ReparsePoint)) { throw '링크 경로' }
        $p=[IO.Path]::GetDirectoryName($p)
    }
}
function Get-MigFiles($Path) {
    if (!(Test-Path -LiteralPath $Path)) { return }
    $item=Get-Item -LiteralPath $Path -Force
    if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { return }
    if (!$item.PSIsContainer) { return $item }
    foreach ($child in Get-ChildItem -LiteralPath $Path -Force) {
        if ($child.Attributes -band [IO.FileAttributes]::ReparsePoint) { continue }
        if ($child.PSIsContainer) { Get-MigFiles $child.FullName } else { $child }
    }
}
function Get-MigPortableMap {
    @{
        claude='home/.local/bin/claude.exe';agy='localappdata/agy/bin/agy.exe'
        grok='home/.grok/bin/grok.exe';ngrok='repo/ngrok.exe'
    }
}
function Get-MigFirewallRules {
    Get-NetFirewallRule -Enabled True -Direction Inbound -Action Allow -ErrorAction Stop | ForEach-Object {
        $rule=$_
        $ports=@(($rule | Get-NetFirewallPortFilter -ErrorAction Stop).LocalPort)
        if ($ports -contains '8765' -or $ports -contains '8770') { $rule.DisplayName }
    }
}
function Test-MigRevenueOwner($Listener) {
    $proc=Get-CimInstance Win32_Process -Filter "ProcessId=$($Listener.OwningProcess)" -ErrorAction SilentlyContinue
    $proc.Name -match '^pythonw?\.exe$' -and $proc.CommandLine -match '(?:^|[\\/"\s])ui[\\/]server\.py(?:["\s]|$)'
}
function Test-MigRevenueHttp {
    try {
        $r=Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 -Uri 'http://127.0.0.1:8770/' -MaximumRedirection 0 -ErrorAction Stop
        return [int]$r.StatusCode -lt 500
    } catch {
        $status=[int]$_.Exception.Response.StatusCode
        return $status -ge 200 -and $status -lt 500
    }
}
function Get-MigHealth($Origin='http://127.0.0.1:8765') {
    try {
        $r=Invoke-WebRequest -UseBasicParsing -TimeoutSec 3 -MaximumRedirection 0 -Uri "$Origin/health?lite=1" -ErrorAction Stop
        $data=$r.Content | ConvertFrom-Json -ErrorAction Stop
        if ($r.StatusCode -eq 200 -and $data.ok -eq $true -and $data.service -eq 'mungchi-pc-office-bridge') {
            return [pscustomobject]@{ok=$true;service=$data.service;pid=$data.bridge.pid;tunnel=[pscustomobject]@{state=$data.tunnel.state}}
        }
    } catch {}
}
function Wait-MigHealth($Origin='http://127.0.0.1:8765',$Seconds=120) {
    $until=(Get-Date).AddSeconds($Seconds)
    do {
        $health=Get-MigHealth $Origin
        if ($health) { return $health }
        Start-Sleep -Seconds 2
    } while ((Get-Date) -lt $until)
    throw '브리지 응답 시간 초과'
}
function Get-MigGitInfo($Path) {
    $result=@{exists=(Test-Path -LiteralPath $Path);git=(Test-Path -LiteralPath "$Path\.git")}
    if (!$result.git) { return $result }
    $origin=git -C $Path remote get-url origin 2>$null
    $result.origin=if ($origin -match '^(?:https://github\.com/|git@github\.com:)([a-z0-9._/-]+)$') { $origin } else { '확인 필요' }
    $result.branch=git -C $Path branch --show-current
    $result.head=git -C $Path rev-parse HEAD
    if ($LASTEXITCODE) { throw 'Git HEAD' }
    $result.dirty=@(git --no-optional-locks -C $Path status --porcelain).Count
    if ($LASTEXITCODE) { throw 'Git status' }
    $result.branches=@(git -C $Path for-each-ref '--format=%(refname)' refs/heads/).Count
    $result.unpushed=git -C $Path rev-list --count --branches --not --remotes=origin
    $result
}
function Show-MigLogins($RevenuePath) {
    Write-MigTitle '사람이 확인할 로그인 8가지'
    Write-Host @"
[ ] 1. GitHub   gh auth login
[ ] 2. Codex    codex login
[ ] 3. Claude   claude 실행 후 /login
[ ] 4. agy 및 gemini 실행 후 로그인
[ ] 5. Grok     grok 실행 후 로그인
[ ] 6. YouTube  $RevenuePath 에서 python ops\yt_auth.py
[ ] 7. Tailscale  tailscale up 후 새 기기 이름 확인
[ ] 8. ngrok 토큰과 도메인 확인. 기존 할당량 소진 상태 재확인
완료 후 setup_state.json을 확인하고 verify_server.ps1 -Staging으로 재검사하세요.
"@
}
function Get-MigTaskNames { 'BridgeWatchdog','Revenue8770Watchdog','RevenueTick' }
function Assert-MigTasks([bool]$Staging) {
    foreach ($name in Get-MigTaskNames) {
        $task=Get-ScheduledTask -TaskPath '\Mungchi\' -TaskName $name -ErrorAction Stop
        $disabled=$Staging -or $name -eq 'RevenueTick'
        if (!$task -or ($disabled -and $task.State -ne 'Disabled') -or
            (!$disabled -and $task.State -notin 'Ready','Running','Queued')) { throw "작업 상태 확인 필요 $name" }
    }
}
