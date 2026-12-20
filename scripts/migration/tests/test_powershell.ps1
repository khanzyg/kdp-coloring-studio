$ErrorActionPreference='Stop'
$root=[IO.Path]::GetFullPath("$PSScriptRoot\..")
. "$root\migration_common.ps1"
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
Write-Host "OK: $($cases.Count) preflight cases, $($files.Count) ps1 parsed"
