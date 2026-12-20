param([string]$RepoPath,[string]$RevenuePath=(Join-Path $env:USERPROFILE 'revenue'),[switch]$DryRun,[switch]$SkipVerify,[switch]$SelfElevated,[switch]$NoPause)
$ErrorActionPreference='Stop'
. "$PSScriptRoot\migration_common.ps1"
Set-MigrationUtf8Console
if (!$DryRun -and !(Test-MigAdmin)) { exit (Invoke-MigElevation $PSCommandPath $PSBoundParameters) }
if (!$RepoPath) { $RepoPath="$env:USERPROFILE\Desktop\kdp-coloring-studio" }
$RepoPath=[IO.Path]::GetFullPath($RepoPath).TrimEnd('\')
$RevenuePath=[IO.Path]::GetFullPath($RevenuePath).TrimEnd('\')
$base="$env:LOCALAPPDATA\MungchiMigration"
$statePath="$base\cutover_state.json"
$authPath="$RepoPath\_work\server_authority.json"
$gate="$RepoPath\_work\migration\publish.pending"
$publisher="$RepoPath\scripts\tunnel_state.py"
$log=if (!$DryRun) { New-MigLogPath cutover }
function Show-OldPC {
    Write-MigTitle '옛 PC에서만 수행할 정리 작업'
    Write-Host @'
1. 옛 PC 워치독 중지와 비활성화
Stop-ScheduledTask -TaskName BridgeWatchdog -TaskPath \Mungchi\
Disable-ScheduledTask -TaskName BridgeWatchdog -TaskPath \Mungchi\
2. Funnel 상태 확인, 켜져 있으면 끄고 꺼짐 확인
tailscale funnel status
tailscale funnel off
tailscale funnel status
3. 옛 PC ngrok 종료와 4040 결과 없음 확인
Stop-Process -Name ngrok -Force
Get-NetTCPConnection -LocalPort 4040 -State Listen -ErrorAction SilentlyContinue
4. 아래 결과가 없어야 합니다. 남아 있으면 해당 launch_office.py 또는 수익 pythonw만 직접 종료하세요.
Get-NetTCPConnection -LocalPort 8765,8770 -State Listen -ErrorAction SilentlyContinue
5. 정리 후 옛 PC에서 브리지/launch_office/워치독을 다시 실행하지 마세요.
6. 옛 PC 전원을 끄거나 네트워크를 해제하세요. 재부팅과 절전 복귀에 주의하세요.
'@
    if ($env:COMPUTERNAME -eq 'YG-ZEPHRUS') { Write-MigWarn '옛 PC와 이름이 같습니다. Tailscale 이름 충돌과 대상 PC를 확인하세요.' }
}
if ($DryRun) {
    Show-OldPC
    Write-MigInfo '새 노트북 계획은 로컬 검증, 전환 확인, Staging 8765 종료, 워치독 2개 활성, 8765 재기동, 공개 응답 검사, 운영권 게시와 재검증입니다.'
    return
}
$machine=Get-MigMachineId
$state=[pscustomobject]@{machine=$machine;repo=$RepoPath;revenue=$RevenuePath;time='';step='준비';status='PENDING';confirmed=$false;production=$false;pid=0;url='';generation=0}
function Mark($Step,$Status='RUNNING') {
    $state.step=$Step
    $state.status=$Status
    $state.time=Get-MigTimestamp
    Save-MigJson $statePath $state
    Write-MigStep "$Step $Status" $log
}
function Read-Remote {
    $raw=$null
    if (Get-Command gh.exe -ErrorAction SilentlyContinue) {
        $run=Invoke-MigNative gh.exe @('api','repos/khanzyg/kdp-coloring-studio/contents/bridge_tunnel.json?ref=tunnel-state','-H','Accept: application/vnd.github.raw') -Capture
        if (!$run.ExitCode) { $raw=$run.Output }
    }
    if (!$raw) {
        $run=Invoke-MigNative git @('-C',$RepoPath,'fetch','origin','tunnel-state')
        if ($run.ExitCode) { throw '원격 조회 실패' }
        $raw=Get-MigGitOutput @('-C',$RepoPath,'show','FETCH_HEAD:bridge_tunnel.json')
    }
    $data=($raw -join ' ') | ConvertFrom-Json
    if (!$data.active_url -or ($data.machine_id -and $data.machine_id -notmatch '^[a-z0-9._-]{1,64}$') -or
        ($null -ne $data.generation -and [string]$data.generation -notmatch '^\d+$')) { throw '원격 권한 형식' }
    $data
}
function Stop-StagingBridge {
    $runtime=Read-MigJson "$base\runtime_state.json"
    if ($runtime.mode -ne 'Staging' -or $runtime.repo -ne $RepoPath -or $runtime.revenue -ne $RevenuePath) { throw '기동 기록 불일치' }
    $owner=Get-MigBridgeOwner $RepoPath $true
    if ($runtime.pid8765 -ne $owner.listener -or $runtime.launcher -ne $owner.launcher -or $runtime.started -ne $owner.started) {
        throw 'PID 또는 시작 시각 불일치'
    }
    $ui=@(Get-MigListeners 8770)
    if ($ui.Count -ne 1 -or $ui[0].OwningProcess -ne $runtime.pid8770 -or !(Test-MigRevenueOwner $ui[0] $RevenuePath)) {
        throw '8770 소유자 확인 필요'
    }
    $run=Invoke-MigNative taskkill.exe @('/PID',$owner.launcher,'/T','/F')
    if ($run.ExitCode) { throw '로컬 기동 종료 실패' }
    $until=(Get-Date).AddSeconds(15)
    while (Get-MigListeners 8765) {
        if ((Get-Date) -ge $until) { throw '8765 종료 확인 실패' }
        Start-Sleep -Milliseconds 500
    }
}
function Get-NgrokUrl {
    foreach ($path in "$base\pending_repo\.office_ngrok.json","$RepoPath\.office_ngrok.json") {
        Assert-MigPlainPath $path
        if ([IO.File]::Exists($path)) {
            $domain=([string](Read-MigJson $path).domain).Trim().TrimEnd('/') -replace '^https?://',''
            if (!$domain) { return }
            if ($domain -notmatch '^[a-z0-9-]+(?:\.[a-z0-9-]+)+$') { throw 'ngrok 도메인 형식 확인' }
            return "https://$($domain.ToLowerInvariant())"
        }
    }
}
function Get-FunnelUrl {
    $run=Invoke-MigNative tailscale.exe @('status','--json') -Capture
    if ($run.ExitCode) { throw 'Tailscale 로그인 필요' }
    $raw=$run.Output
    $dns=(($raw -join ' ') | ConvertFrom-Json).Self.DNSName.TrimEnd('.')
    if ($dns -notmatch '^[a-z0-9-]+(?:\.[a-z0-9-]+)+\.ts\.net$') { throw '기기 이름' }
    $url="https://$dns"
    Write-MigInfo "새 기기 $dns" $log
    $run=Invoke-MigNative tailscale.exe @('funnel','status') -Capture
    $status=$run.Output -join ' '
    if ($run.ExitCode -or $status -notmatch '[:/]8765\b' -or $status -notmatch 'Funnel on') {
        if ((Read-Host '새 노트북에서 Funnel을 켜시겠습니까? Y/N') -ne 'Y') { return }
        $run=Invoke-MigNative tailscale.exe @('funnel','--bg','8765') -Show
        if ($run.ExitCode) { throw 'Funnel' }
    }
    $public=Wait-MigHealth $url 120
    $local=Get-MigHealth
    if (!$public.pid -or $public.pid -ne $local.pid) { throw '공개 브리지와 로컬 PID 불일치' }
    $url
}
try {
    if ($SkipVerify) { Write-MigWarn '검증 생략은 허용되지 않습니다.'; exit 1 }
    $prior=$null
    if ([IO.File]::Exists($authPath)) {
        $prior=Read-MigJson $authPath
        if ($prior.machine_id -cne $machine) { Write-MigFail '다른 PC의 운영권 파일입니다. 전환 중단.'; exit 1 }
    }
    if ([IO.File]::Exists($statePath)) {
        $saved=Read-MigJson $statePath
        if ($saved.machine -eq $machine -and $saved.repo -eq $RepoPath -and $saved.revenue -eq $RevenuePath -and $saved.confirmed) { $state=$saved }
    }
    if ($prior) { $state.production=$true }
    elseif ($state.production -and [IO.File]::Exists("$base\runtime_state.json") -and
        (Read-MigJson "$base\runtime_state.json").mode -eq 'Staging') { $state.production=$false }
    Mark '1. 전환 전 검증'
    if (![IO.File]::Exists($publisher) -or ![IO.File]::ReadAllText($publisher).Contains('_authority_allows')) {
        Write-MigFail 'main에 운영권 지원 버전을 먼저 병합하세요.'; throw '버전'
    }
    $python=Resolve-MigRealPython
    $resumeLive=[bool]$state.production
    if (!$resumeLive) {
        if (![IO.File]::Exists($gate)) { throw 'Staging 게이트 없음' }
        & "$PSScriptRoot\verify_server.ps1" -RepoPath $RepoPath -RevenuePath $RevenuePath -Staging
        if ($LASTEXITCODE) { throw '검증' }
    } elseif (![IO.File]::Exists($gate)) {
        & "$PSScriptRoot\verify_server.ps1" -RepoPath $RepoPath -RevenuePath $RevenuePath
        if ($LASTEXITCODE) { throw '운영 재검증 실패' }
        $check=Read-Remote
        if (!$prior -or $check.machine_id -cne $machine -or $check.generation -ne $prior.generation -or
            $check.active_url -ne $prior.url -or $check.provider -ne 'tailscale') { throw '기존 운영권 확인 실패' }
        Mark '운영 재검증' VERIFIED
        return
    }
    Assert-MigPlainPath $gate
    if ([IO.File]::ReadAllText($gate) -cne $machine) { throw '게이트 장비 불일치' }
    if ([IO.Directory]::Exists("$base\pending_repo")) {
        $binding=Read-MigJson "$base\pending_binding.json"
        if ($binding.repo -ne $RepoPath -or $binding.hash -ne (Read-MigJson "$base\setup_state.json").hash) { throw '보류 파일 대상 불일치' }
    }
    Show-OldPC
    if ((Read-Host '옛 PC 정리를 마쳤으면 CUTOVER 라고 입력하세요') -cne 'CUTOVER') {
        Mark '2. 옛 PC 정리' WAITING_USER
        exit 1
    }
    $state.confirmed=$true
    Set-MigGate $RepoPath $machine
    if (!$resumeLive) {
        Mark '2. Staging 8765 종료'
        Stop-StagingBridge
        $transition=Read-MigJson "$base\runtime_state.json"
        $transition.mode='Cutover'
        Save-MigJson "$base\runtime_state.json" $transition
    }
    $state.production=$true
    Mark '3. 워치독 등록'
    & "$PSScriptRoot\register_server_tasks.ps1" -RepoPath $RepoPath -RevenuePath $RevenuePath -Mode Cutover
    Assert-MigTasks $false
    Mark '4. 운영 8765 기동'
    if (!(Get-MigListeners 8765)) {
        Start-MigLimitedTask Production $python ('"'+$RepoPath+'\scripts\launch_office.py" --no-open') $RepoPath 8765
    }
    $owner=Get-MigBridgeOwner $RepoPath $false
    $health=Wait-MigHealth
    if ($health.pid -ne $owner.listener) { throw '운영 기동 PID 불일치' }
    $ui=@(Get-MigListeners 8770)
    if ($ui.Count -ne 1 -or !(Test-MigRevenueOwner $ui[0] $RevenuePath) -or !(Test-MigRevenueHttp)) { throw '8770 소유자 확인' }
    $state.pid=$owner.listener
    Save-MigJson "$base\runtime_state.json" @{mode='Cutover';repo=$RepoPath;revenue=$RevenuePath;time=Get-MigTimestamp
        pid8770=$ui[0].OwningProcess;pid8765=$owner.listener;launcher=$owner.launcher;started=$owner.started}
    Mark '5. Funnel과 공개 응답 확인'
    $url=Get-FunnelUrl
    if (!$url) { Mark '5. Funnel 승인 대기' WAITING_USER; exit 1 }
    $state.url=$url
    Mark '6. 원격 운영권 조회'
    $remote=Read-Remote
    if ($prior -and $remote.machine_id -cne $machine -and $remote.generation -ge $prior.generation) {
        Write-MigFail '다른 장비에서 이미 운영권을 갱신했습니다. 소유자를 확인하세요.'
        throw '세대 충돌'
    }
    $generation=[Math]::Max([long]0,[long]$remote.generation)+1
    if ($remote.machine_id -ceq $machine -and $remote.active_url -eq $url -and $remote.generation -gt 0 -and
        (!$prior -or $prior.generation -eq $remote.generation)) { $generation=[long]$remote.generation }
    $state.generation=$generation
    $authority=@{machine_id=$machine;generation=$generation;hostname=$env:COMPUTERNAME;acquired_at=Get-MigTimestamp;previous_machine_id=$remote.machine_id;url=$url}
    if ($prior -and $prior.generation -eq $generation -and $prior.url -eq $url) { $authority=$prior }
    Save-MigJson $authPath $authority
    $publishArgs=@('-B',$publisher,'--publish','--url',$url,'--provider','tailscale','--machine-id',$machine,'--generation',$generation)
    $ngrok=Get-NgrokUrl
    if ($ngrok) { $publishArgs+=@('--ngrok-url',$ngrok) }
    $run=Invoke-MigNative $python $publishArgs
    if ($run.ExitCode) { throw '운영권 게시 실패' }
    $check=Read-Remote
    if ($check.machine_id -cne $machine -or $check.generation -ne $generation -or $check.active_url -ne $url -or $check.provider -ne 'tailscale' -or
        [string]$check.ngrok_url -ne [string]$ngrok) {
        throw '원격 운영권 불일치'
    }
    # Subsequent watchdog runs publish from this file, including after a fallback launch.
    [IO.File]::WriteAllText("$RepoPath\.office_bridge.tunnel",$url+[Environment]::NewLine,[Text.UTF8Encoding]::new($false))
    $null=Wait-MigTunnelState ok
    Mark '7. 최종 검증'
    & "$PSScriptRoot\verify_server.ps1" -RepoPath $RepoPath -RevenuePath $RevenuePath
    if ($LASTEXITCODE) { throw '최종 검증' }
    Complete-MigPending $base $RepoPath
    [IO.File]::Delete("$base\pending_binding.json")
    Remove-Item -LiteralPath $gate -ErrorAction Stop
    Mark '운영 전환' VERIFIED
    Write-MigOk "$url 운영권 $machine 세대 $generation" $log
    Write-MigTitle '재부팅 후 5분 내 8765/8770/Funnel 복구를 시험하세요. Drive 팩과 임시 복호화 폴더 삭제, 브리지 비밀과 ngrok 토큰 재발급을 권장합니다.'
} catch {
    Mark $state.step FAILED
    Write-MigFail '전환 중단. 현재 단계와 verify_report.json, Tailscale 로그인, Funnel 공개 응답, Git 권한을 확인하세요. 옛 PC는 계속 분리하세요.' $log
    exit 1
} finally {
    if ($SelfElevated -and !$DryRun -and !$NoPause) { [void](Read-Host '계속하려면 Enter') }
}
