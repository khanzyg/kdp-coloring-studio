$ErrorActionPreference='Stop'
$root=[IO.Path]::GetFullPath("$PSScriptRoot\..")
. "$root\migration_common.ps1"
$native=Invoke-MigNative cmd.exe @('/c','echo err 1>&2 & exit /b 3')
if ($native.ExitCode -ne 3 -or $ErrorActionPreference -ne 'Stop') { throw 'native stderr' }
$native=Invoke-MigNative cmd.exe @('/c','echo data& echo err 1>&2 & exit /b 3') -Capture
if ($native.ExitCode -ne 3 -or $native.Output.Count -ne 1 -or $native.Output[0] -ne 'data') { throw 'native capture' }
foreach ($bad in 'short',('x'*12+' '),('x'*12+"'"),('x'*12+'"'),('x'*12+[char]1)) {
    if (Test-MigPassword $bad) { throw 'password filter' }
}
if (!(Test-MigPassword ('a'*12))) { throw 'password length' }
foreach ($bad in "$root\w12345678","$env:SystemDrive\MM","$env:SystemDrive\MM\w12345678\..\other","$env:TEMP\MM\w12345678\unknown") {
    $rejected=$false
    try { Assert-MigWorkPath $bad } catch { $rejected=$_.Exception.Message -eq '작업 경로 확인 필요' }
    if (!$rejected) { throw 'unsafe work path' }
}
$rejected=$false
try { Remove-MigWork "$PSScriptRoot\$([guid]::NewGuid())\w12345678" } catch { $rejected=$_.Exception.Message -eq '작업 경로 확인 필요' }
if (!$rejected) { throw 'unsafe removal' }
Assert-MigWorkPath "$env:SystemDrive\MM\w12345678\secrets"
Assert-MigWorkPath "$env:TEMP\MM\e1234abcd"
$cases=Read-MigJson "$PSScriptRoot\preflight_cases.json"
foreach ($case in $cases) {
    $facts=@{}
    foreach ($p in $case.facts.psobject.Properties) { $facts[$p.Name]=$p.Value }
    $checks=@(Test-MigPreflight -Facts $facts -AllowUserMismatch:($case.allow -eq 'username') -AllowRedirectedDesktop:($case.allow -eq 'desktop'))
    $map=@{}
    foreach ($check in $checks) { $map.Add($check.Id,$check.Status) }
    if ($map.Count -ne 12) { throw $case.name }
    foreach ($p in $case.expected.psobject.Properties) {
        if ($map[$p.Name] -ne $p.Value) { throw "$($case.name) $($p.Name) expected $($p.Value) got $($map[$p.Name])" }
    }
    if ((Test-MigPreflightHasFailure $checks) -ne ($map.Values -contains 'fail')) { throw $case.name }
}
$files=@(Get-ChildItem -LiteralPath $root -File -Filter '*.ps1')
$files+=Get-Item -LiteralPath "$root\..\bridge_watchdog.ps1"
foreach ($file in $files) {
    $errors=$null
    $tokens=$null
    [void][System.Management.Automation.Language.Parser]::ParseFile($file.FullName,[ref]$tokens,[ref]$errors)
    if ($errors.Count) { throw "$($file.Name) $($errors | Out-String)" }
}
# Isolated helper checks only. Never invoke an installer, watchdog or scheduled task.
$testFile=Join-Path $PSScriptRoot ('상태 검사 '+[guid]::NewGuid()+'.json')
try {
    Save-MigJson $testFile @{step=1}
    Save-MigJson $testFile @{step=2}
    if ((Read-MigJson $testFile).step -ne 2) { throw 'state replacement' }
    $py=(Get-Command python.exe).Source
    $r=Invoke-MigPy -Python $py -Helper "$root\server_migrate.py" -Arguments @('db-verify','--file',($testFile+'.absent'))
    if ($r.ExitCode -eq 0 -or !$r.Json -or !$r.Stdout) { throw 'helper error forwarding' }
} finally { [IO.File]::Delete($testFile) }
function Get-ScheduledTask($TaskPath,$TaskName) {
    $enabled=$script:live -and $TaskName -ne 'RevenueTick'
    if ($script:simulateTick -and $TaskName -eq 'RevenueTick') { $enabled=$true }
    [pscustomobject]@{State=$(if ($enabled) {'Ready'} else {'Disabled'})}
}
$script:simulateTick=$false
foreach ($script:live in $false,$true) { Assert-MigTasks (!$script:live) }
$script:live=$true
$script:simulateTick=$true
$rejected=$false
try { Assert-MigTasks $false } catch { $rejected=$true }
if (!$rejected) { throw 'RevenueTick must stay disabled' }
# Import only the selected function definitions. Installer and cutover entry points never run.
function Get-TestFunction($File,$Name) {
    $ast=[Management.Automation.Language.Parser]::ParseFile("$root\$File",[ref]$tokens,[ref]$errors)
    $def=$ast.Find({param($node) $node -is [Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq $Name},$true)
    if (!$def) { throw "missing $Name" }
    [scriptblock]::Create($def.Extent.Text)
}
. (Get-TestFunction setup_server.ps1 Copy-MigRestoreTree)
. (Get-TestFunction cutover_server.ps1 Get-NgrokUrl)
$setup=[IO.File]::ReadAllText("$root\setup_server.ps1")
$cutover=[IO.File]::ReadAllText("$root\cutover_server.ps1")
if ($setup -notmatch 'Initialize-MigRestore\s+Expand-Secrets\s+Restore-Pack' -or
    $setup -notmatch 'notin 0,2,7,8' -or
    $cutover -notmatch '(?s)Stop-StagingBridge\s+.+?-Mode Cutover.+?Start-MigLimitedTask Production.+?\$url=Get-FunnelUrl.+?\$check=Read-Remote.+?Complete-MigPending.+?Remove-Item -LiteralPath \$gate') {
    throw 'migration phase order'
}
$base=Join-Path $PSScriptRoot ('gate-'+[guid]::NewGuid().ToString('N'))
$RepoPath="$base\repo"
$pending="$base\pending_repo"
$backup="$base\backup"
try {
    Set-MigGate $RepoPath 'test'
    New-MigPrivateFolder $pending
    New-MigFolder "$base\input"
    foreach ($name in Get-MigPendingNames) { Save-MigJson "$base\input\$name" @{domain='example.org/'} }
    Save-MigJson "$base\input\.office_bridge.secret" @{}
    Copy-MigRestoreTree "$base\input" $RepoPath repo
    if (![IO.File]::Exists("$RepoPath\.office_bridge.secret") -or (Get-NgrokUrl) -ne 'https://example.org') { throw 'pending routing' }
    foreach ($name in Get-MigPendingNames) {
        if ([IO.File]::Exists("$RepoPath\$name") -or ![IO.File]::Exists("$pending\$name")) { throw 'early secret' }
    }
    Save-MigJson "$RepoPath\.office_ngrok.json" @{old=$true}
    Complete-MigPending $base $RepoPath
    if ([IO.Directory]::Exists($pending) -or ![IO.File]::Exists("$RepoPath\_work\migration\publish.pending")) { throw 'pending cleanup' }
    $saved=@(Get-ChildItem -LiteralPath $backup -File -Recurse -Force)
    if ($saved.Count -ne 1 -or !(Read-MigJson $saved[0].FullName).old) { throw 'pending backup' }
    foreach ($name in Get-MigPendingNames) {
        $acl=Get-Acl -LiteralPath "$RepoPath\$name"
        if (!$acl.AreAccessRulesProtected -or $acl.Access.Count -ne 1) { throw 'private ACL' }
    }
} finally {
    if ([IO.Directory]::Exists($base) -and [IO.Path]::GetDirectoryName($base) -eq $PSScriptRoot -and
        [IO.Path]::GetFileName($base) -match '^gate-[0-9a-f]{32}$') {
        Assert-MigPlainPath $base
        Assert-MigNoLinks $base
        [IO.Directory]::Delete($base,$true)
    }
}
function Get-MigListeners($Port) {
    [pscustomobject]@{LocalAddress='127.0.0.1';OwningProcess=$Port}
}
function Get-CimInstance($ClassName,$Filter) {
    $cmd=switch ($Filter) {
        'ProcessId=8765' { '"C:\Test Dir\python.exe" "C:\Test Dir\scripts\pc_office_server.py" --port 8765' }
        'ProcessId=123' { '"C:\Test Dir\python.exe" "C:\Test Dir\scripts\launch_office.py" '+$script:flags }
        'ProcessId=8770' { '"C:\Test Dir\python.exe" -B "C:\Test Dir\ui\server.py"' }
        default { throw 'unexpected query' }
    }
    [pscustomobject]@{Name='python.exe';ExecutablePath='C:\Test Dir\python.exe';CommandLine=$cmd;ParentProcessId=123
        ProcessId=[int]($Filter.Split('=')[1]);CreationDate=[datetime]'2026-12-20'}
}
$script:flags='--no-tunnel --no-open --no-update --no-proxy'
$bridge=Get-MigBridgeOwner 'C:\Test Dir' $true
if ($bridge.listener -ne 8765 -or $bridge.launcher -ne 123) { throw 'bridge owner' }
if (!(Test-MigRevenueOwner (Get-MigListeners 8770) 'C:\Test Dir') -or
    (Test-MigRevenueOwner (Get-MigListeners 8770) 'C:\Other')) { throw 'revenue owner' }
$script:flags='--no-open'
$null=Get-MigBridgeOwner 'C:\Test Dir' $false
$rejected=$false
try { Get-MigBridgeOwner 'C:\Test Dir' $true } catch { $rejected=$true }
if (!$rejected) { throw 'must never stop production as staging' }
# Mock every scheduler entry point, including cleanup after failure.
function New-ScheduledTaskPrincipal($UserId,$LogonType,$RunLevel) {
    if ($LogonType -ne 'Interactive' -or $RunLevel -ne 'Limited' -or !$UserId) { throw 'principal' }
    'limited'
}
function New-ScheduledTaskAction($Execute,$Argument,$WorkingDirectory) {
    if ($Execute -ne $py -or $Argument -ne 'dummy' -or $WorkingDirectory -ne $root) { throw 'action' }
    'dummy-action'
}
function New-ScheduledTaskSettingsSet([switch]$AllowStartIfOnBatteries,[switch]$DontStopIfGoingOnBatteries,$ExecutionTimeLimit) { 'test' }
function Register-ScheduledTask($TaskPath,$TaskName,$Action,$Settings,$Principal) {
    if ($TaskPath -ne '\Mungchi\' -or $TaskName -notmatch '^Migration-Test-[0-9a-f]{32}$' -or
        $Principal -ne 'limited' -or $Action -ne 'dummy-action' -or $args.Count) { throw 'registration' }
    $script:registered=$TaskName
}
function Start-ScheduledTask($TaskPath,$TaskName) {
    if ($TaskName -ne $script:registered) { throw 'unknown task' }
    if ($script:simulateFailure) { throw 'mock failure' }
}
function Unregister-ScheduledTask($TaskPath,$TaskName,[switch]$Confirm) {
    if ($Confirm -or $TaskName -ne $script:registered) { throw 'cleanup' }
    $script:unregistered=$TaskName
}
foreach ($script:simulateFailure in $true,$false) {
    $script:unregistered=''
    try { Start-MigLimitedTask Test $py dummy $root 8765 }
    catch { if (!$script:simulateFailure -or $_.Exception.Message -ne 'mock failure') { throw } }
    if (!$script:unregistered -or $script:registered -ne $script:unregistered) { throw 'task left behind' }
}
. (Get-TestFunction setup_server.ps1 Start-Staging)
function Assert-GateSupport {}
function Register-MigStaging { $script:staged=$true }
function Resolve-MigRealPython { 'C:\Test Dir\python.exe' }
function Resolve-MigRealPythonw { 'C:\Test Dir\pythonw.exe' }
function Test-MigRevenueHttp { $true }
function Wait-MigTunnelState($Expected) {
    if ($Expected -ne 'off') { throw 'tunnel enabled' }
    @{ok=$true;pid=8765}
}
function Set-MigGate($RepoPath,$Machine) { $script:gated=$true }
function Get-MigListeners($Port) {
    if ($script:ports -contains $Port) { [pscustomobject]@{LocalAddress='127.0.0.1';OwningProcess=$Port} }
}
function Start-MigLimitedTask($Name,$FilePath,$ArgumentList,$WorkingDirectory,$Port) {
    if (!$script:gated -or $script:ports -contains $Port -or !$ArgumentList.Contains($WorkingDirectory)) { throw 'duplicate or ungated' }
    $script:ports+=$Port
}
function Save-MigJson($Path,$Data) { $script:runtimeResult=$Data }
$script:flags='--no-tunnel --no-open --no-update --no-proxy'
$script:ports=@()
$TargetRevenue=$TargetRepo='C:\Test Dir'
$state=@{machine='test'}
Start-Staging
Start-Staging
if (!$script:staged -or ($script:ports -join ',') -ne '8770,8765' -or $script:runtimeResult.launcher -ne 123 -or
    $script:runtimeResult.pid8770 -ne 8770 -or $script:runtimeResult.pid8765 -ne 8765) { throw 'staging resume' }
Write-Host "OK: $($cases.Count) preflight cases, $($files.Count) ps1 parsed"
