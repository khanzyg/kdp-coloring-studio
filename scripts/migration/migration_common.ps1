# Dot-source only. Never log native arguments, raw stderr, credentials or full health payloads.
function Invoke-MigNative([string]$FilePath,[string[]]$ArgumentList=@(),[switch]$Capture,[switch]$Show) {
    $saved=$ErrorActionPreference
    $exe=(Get-Command -Name $FilePath -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
    try {
        $ErrorActionPreference='Continue'
        $PSNativeCommandUseErrorActionPreference=$false
        $global:LASTEXITCODE=-1
        $lines=@()
        if ($Show) {
            & $exe @ArgumentList 2>&1 | ForEach-Object { Write-Host ([string]$_) }
        } elseif ($Capture) {
            $lines=@(& $exe @ArgumentList 2>$null)
        } else {
            & $exe @ArgumentList *> $null
        }
        $code=$LASTEXITCODE
    } finally { $ErrorActionPreference=$saved }
    [pscustomobject]@{ExitCode=$code;Output=$lines}
}
function Get-MigGitOutput([string[]]$Arguments) {
    $result=Invoke-MigNative git $Arguments -Capture
    if ($result.ExitCode) { throw 'Git 조회 실패' }
    $result.Output
}
function Test-MigPassword([string]$Value) {
    $Value.Length -ge 12 -and $Value -notmatch '[\s\p{Cc}"'']'
}
function Set-MigrationUtf8Console {
    $null=Invoke-MigNative chcp.com @('65001')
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
    $argv+='-SelfElevated'
    foreach ($key in $Bound.Keys) {
        if ($key -eq 'SelfElevated') { continue }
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
    $candidates = @("$env:LOCALAPPDATA\Programs\Python\Python312\python.exe","$env:ProgramFiles\Python312\python.exe")
    if (Get-Command py.exe -ErrorAction SilentlyContinue) {
        $found=Invoke-MigNative py.exe @('-3','-B','-c','import sys;print(sys.executable)') -Capture
        if (!$found.ExitCode) { $candidates+=$found.Output }
    }
    $candidates += @(Get-Command python.exe -All -ErrorAction SilentlyContinue | ForEach-Object { $_.Source })
    foreach ($exe in $candidates) {
        if (!$exe -or $exe -match '\\WindowsApps\\' -or ![IO.File]::Exists($exe)) { continue }
        try {
            $run=Invoke-MigNative $exe @('-B','-c','import sys; sys.exit(sys.version_info < (3,9))')
            if ($run.ExitCode -eq 0) { return $exe }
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
    $run=Invoke-MigNative $Python (@('-B',$Helper)+$Arguments) -Capture
    $lines=$run.Output
    $code=$run.ExitCode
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
        $run=Invoke-MigNative $exe $VersionArgs -Capture
        $out=$run.Output
        if ($run.ExitCode -eq 0 -and ($out -join ' ') -match '(?<!\d)\d+\.\d+(?:\.\d+)*') {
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
        $null=Invoke-MigNative winget.exe @('install','--id','7zip.7zip','-e','--silent','--accept-package-agreements','--accept-source-agreements')
        $exe=Find-MigSevenZip $Hint
    }
    if (!$exe) { Write-MigFail '7-Zip을 설치한 뒤 다시 실행하세요.'; throw '7-Zip' }
    $exe
}
function New-MigPrivateFolder($Path) {
    Assert-MigPlainPath $Path
    New-MigFolder $Path
    Assert-MigPlainPath $Path
    $sid=[Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    $acl=[Security.AccessControl.DirectorySecurity]::new()
    $acl.SetAccessRuleProtection($true,$false)
    $acl.AddAccessRule([Security.AccessControl.FileSystemAccessRule]::new(
        [Security.Principal.SecurityIdentifier]::new($sid),'FullControl','ContainerInherit,ObjectInherit','None','Allow'))
    $item=Get-Item -LiteralPath $Path -Force
    if ($PSVersionTable.PSVersion.Major -lt 6) { $item.SetAccessControl($acl) }
    else { [IO.FileSystemAclExtensions]::SetAccessControl($item,$acl) }
}
function Set-MigPrivateFile($Path) {
    Assert-MigPlainPath $Path
    $sid=[Security.Principal.WindowsIdentity]::GetCurrent().User
    $acl=[Security.AccessControl.FileSecurity]::new()
    $acl.SetAccessRuleProtection($true,$false)
    $acl.AddAccessRule([Security.AccessControl.FileSystemAccessRule]::new($sid,'FullControl','Allow'))
    $item=Get-Item -LiteralPath $Path -Force
    if ($PSVersionTable.PSVersion.Major -lt 6) { $item.SetAccessControl($acl) }
    else { [IO.FileSystemAclExtensions]::SetAccessControl($item,$acl) }
}
function Assert-MigWorkPath($Path) {
    $full=[IO.Path]::GetFullPath($Path)
    $setup=[regex]::Escape([IO.Path]::GetFullPath("$env:SystemDrive\MM"))
    $export=[regex]::Escape([IO.Path]::GetFullPath("$env:TEMP\MM"))
    if ($full -notmatch ("^(?:$setup\\w|$export\\e)[0-9a-f]{8}(?:\\secrets)?$")) {
        throw '작업 경로 확인 필요'
    }
    Assert-MigPlainPath $full
}
function Assert-MigNoLinks($Root) {
    foreach ($entry in Get-ChildItem -LiteralPath $Root -Force -ErrorAction Stop) {
        if ($entry.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw '임시 폴더 안에 링크가 있습니다.' }
        if ($entry.PSIsContainer) { Assert-MigNoLinks $entry.FullName }
    }
}
function Remove-MigWork($Path) {
    $full=[IO.Path]::GetFullPath($Path)
    Assert-MigWorkPath $full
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
function Test-MigPythonCommand($Process,$ScriptPath,$Flags,$Prefix='') {
    if (!$Process.ExecutablePath -or [IO.Path]::GetFileName($Process.ExecutablePath) -ne $Process.Name) { return $false }
    $exe=[regex]::Escape($Process.ExecutablePath)
    $scriptName=[regex]::Escape($ScriptPath)
    $Process.Name -match '^pythonw?\.exe$' -and $exe -and
        $Process.CommandLine -match ('^"?'+$exe+'"?\s+'+$Prefix+'"?'+$scriptName+'"?'+$Flags+'\s*$')
}
function Test-MigRevenueOwner($Listener,$RevenuePath) {
    $proc=Get-CimInstance Win32_Process -Filter "ProcessId=$($Listener.OwningProcess)" -ErrorAction Stop
    if (!$proc) { return $false }
    Test-MigPythonCommand $proc "$RevenuePath\ui\server.py" '' '-B\s+'
}
function Get-MigBridgeOwner($RepoPath,[bool]$Staging) {
    $listeners=@(Get-MigListeners 8765)
    if ($listeners.Count -ne 1 -or $listeners[0].LocalAddress -ne '127.0.0.1') { throw '8765 리스너 확인' }
    $owner=Get-CimInstance Win32_Process -Filter "ProcessId=$($listeners[0].OwningProcess)"
    if (!$owner -or !(Test-MigPythonCommand $owner "$RepoPath\scripts\pc_office_server.py" '\s+--port\s+8765')) {
        throw '8765 서버 경로 불일치'
    }
    $parent=Get-CimInstance Win32_Process -Filter "ProcessId=$($owner.ParentProcessId)"
    $flags=if ($Staging) { '\s+--no-tunnel\s+--no-open\s+--no-update\s+--no-proxy' } else { '\s+--no-open' }
    if (!$parent -or $parent.CreationDate -gt $owner.CreationDate -or
        !(Test-MigPythonCommand $parent "$RepoPath\scripts\launch_office.py" $flags)) {
        throw '8765 런처 경로 또는 인자 불일치'
    }
    [pscustomobject]@{listener=$owner.ProcessId;launcher=$parent.ProcessId;started=$parent.CreationDate.ToUniversalTime().Ticks.ToString()}
}
function Start-MigLimitedTask($Name,$FilePath,$ArgumentList,$WorkingDirectory,[int]$Port,[int]$WaitSeconds=60) {
    if (![IO.Path]::IsPathRooted($FilePath) -or ![IO.File]::Exists($FilePath)) { throw '실행 파일 경로 확인' }
    $key=@{TaskPath='\Mungchi\';TaskName="Migration-$Name-$([guid]::NewGuid().ToString('N'))"}
    $user=[Security.Principal.WindowsIdentity]::GetCurrent().Name
    $principal=New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
    $action=New-ScheduledTaskAction -Execute $FilePath -Argument $ArgumentList -WorkingDirectory $WorkingDirectory
    $settings=New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero)
    Register-ScheduledTask @key -Principal $principal -Action $action -Settings $settings | Out-Null
    try {
        Start-ScheduledTask @key
        $until=(Get-Date).AddSeconds($WaitSeconds)
        do {
            Start-Sleep -Milliseconds 500
            if (Get-MigListeners $Port) { return }
        } while ((Get-Date) -lt $until)
        throw "$Port 일반 권한 기동 시간 초과"
    } finally { Unregister-ScheduledTask @key -Confirm:$false }
}
function Wait-MigTunnelState($Expected,[int]$Seconds=90) {
    $until=(Get-Date).AddSeconds($Seconds)
    do {
        $health=Get-MigHealth
        if ($health.ok -and $health.tunnel.state -eq $Expected) { return $health }
        Start-Sleep -Seconds 2
    } while ((Get-Date) -lt $until)
    throw "터널 상태 확인 실패 $Expected"
}
function Get-MigPendingNames { '.office_ngrok.json','.office_desk_relay.json' }
function Set-MigGate($RepoPath,$Machine) {
    $gate="$RepoPath\_work\migration\publish.pending"
    Assert-MigPlainPath $gate
    New-MigFolder ([IO.Path]::GetDirectoryName($gate))
    [IO.File]::WriteAllText($gate,$Machine)
}
function Complete-MigPending($BasePath,$RepoPath) {
    $pending="$BasePath\pending_repo"
    Assert-MigPlainPath $pending
    if (![IO.Directory]::Exists($pending)) { return }
    $backup="$BasePath\backup\cutover_$([guid]::NewGuid().ToString('N'))"
    foreach ($name in Get-MigPendingNames) {
        $src="$pending\$name"
        $dest="$RepoPath\$name"
        Assert-MigPlainPath $src
        Assert-MigPlainPath $dest
        if (![IO.File]::Exists($src)) { continue }
        Set-MigPrivateFile $src
        if ([IO.File]::Exists($dest)) {
            New-MigPrivateFolder $backup
            [IO.File]::Copy($dest,"$backup\$name")
            Set-MigPrivateFile "$backup\$name"
        }
        # Create a restricted empty file on the destination volume before copying bytes.
        $tmp=$dest+'.'+[guid]::NewGuid()+'.tmp'
        try {
            [IO.File]::Create($tmp).Dispose()
            Set-MigPrivateFile $tmp
            [IO.File]::Copy($src,$tmp,$true)
            if ([IO.File]::Exists($dest)) {
                Set-MigPrivateFile $dest
                [IO.File]::Delete($dest)
            }
            [IO.File]::Move($tmp,$dest)
            Set-MigPrivateFile $dest
            [IO.File]::Delete($src)
        } finally { if ([IO.File]::Exists($tmp)) { [IO.File]::Delete($tmp) } }
    }
    [IO.Directory]::Delete($pending)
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
    $baseArgs=@('-C',$Path)
    $origin=Get-MigGitOutput ($baseArgs+@('remote','get-url','origin'))
    $result.origin=if ($origin -match '^(?:https://github\.com/|git@github\.com:)([a-z0-9._/-]+)$') { $origin } else { '확인 필요' }
    $result.branch=Get-MigGitOutput ($baseArgs+@('branch','--show-current'))
    $result.head=Get-MigGitOutput ($baseArgs+@('rev-parse','HEAD'))
    $dirty=@(Get-MigGitOutput ($baseArgs+@('--no-optional-locks','status','--porcelain','--untracked-files=all')))
    $result.dirty=$dirty.Count
    $result.untracked=@($dirty | Where-Object { $_ -like '[?][?] *' }).Count
    $result.tracked=$result.dirty-$result.untracked
    $result.branches=@(Get-MigGitOutput ($baseArgs+@('for-each-ref','--format=%(refname)','refs/heads/'))).Count
    $result.unpushed=Get-MigGitOutput ($baseArgs+@('rev-list','--count','--branches','--not','--remotes=origin'))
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
