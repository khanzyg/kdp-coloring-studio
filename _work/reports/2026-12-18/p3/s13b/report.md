# P3-S13b 핫픽스 보고 — 워치독 재시작 defer: 페일오버 8765 터널을 검증된 트리로

- 담당: 제미나이 (요청 모델 `gemini-4-neon`, 관측 모델 Gemini 4 Neon (High)) · 2026-12-18 KST · `job_45eb5f355f98` `t1`
- 수정 범위(`write_scope`): `scripts/bridge_watchdog.ps1`, `_work/reports/2026-12-18/p3/s13b/report.md` (그 외 파일 무수정, 임시 파일·`__pycache__` 미생성, 8765·8770 무접촉, `git push`·커밋 미실행)

---

## 1. 원인 (파일:줄)

1. **페일오버가 부모 없는 8765 터널 보조 프로세스를 남김**: `scripts/office_tunnel_failover.py` 130–164행(`cloudflare`, `recover_ngrok`)은 `launch_office.py`의 `start_cloudflared_tunnel`/`start_ngrok_tunnel`로 8765 대상 `cloudflared.exe` / `ngrok.exe`를 띄운 뒤 즉시 종료한다. 따라서 두 터널 보조 프로세스는 부모 Python PID가 이미 종료된 상태로 남는다.
2. **검증된 트리 밖 판정 → defer**: 기존 `scripts/bridge_watchdog.ps1`의 `Get-CleanupPlan`(수정 전 356–360행)은 8765 대상 `ngrok.exe`를 `$roots`에는 넣었으나 `$verifiedRoots`(8765 리스너 `pc_office_server.py` 및 그 부모 `launch_office.py`)에는 넣지 않았다. 부모가 이미 종료된 페일오버 `ngrok.exe`는 런처 트리의 자식이 아니므로 `$before.Targets`에는 포함되고 `$before.VerifiedTargets`에는 빠졌고, 재시작 게이트(수정 전 600–604행, 수정 후 636–639행)의 `if (@($before.Targets | Where-Object { -not $before.VerifiedTargets.ContainsKey([int]$_.ProcessId) }).Count)` 조건에 걸려 `defer: cleanup also matched a process outside the verified bridge tree`로 재시작이 반복 보류됐다.
3. **P3-S13 `Clear-OrphanNgrok` 가드와 페일오버 상태 파일 충돌**: 수정 전 583행은 `if (-not (Test-Path '.office_bridge.failover.json')) { Clear-OrphanNgrok }`로 막혀 있어 페일오버 운영 환경에서는 고아 `ngrok.exe`가 미리 정리되지 않았고, 수동으로 죽여도 다음 정규 틱의 `office_tunnel_failover.py`가 다시 띄워 같은 defer가 재발했다.

---

## 2. 수정 diff 요지 (`scripts/bridge_watchdog.ps1`, +46 / -11)

| 위치(수정 후 줄) | 변경 내용 |
| --- | --- |
| 133–135 | 8765 quick tunnel 전용 정규식 `$cloudflared8765` 추가: `tunnel` 서브커맨드(단 `tunnel run` named tunnel 제외) + `--url(=|공백)` + `http://(127.0.0.1\|localhost\|[::1]):8765`만 일치. 8770·다른 포트·다른 호스트·named tunnel 제외. |
| 137–140 | `Get-NgrokAgents`에서 `$_.Name -eq 'ngrok.exe'` 명시 필터 추가(`-Filter`를 무시하는 모의/CIM 환경 방어). |
| 153–157 | `Clear-OrphanNgrok`에서 `$parentId -gt 0` 및 `$parent.CreationDate` / `$agent.CreationDate` 널 가드 보강. 기존 안전 규칙 ①~④(8765 대상만·살아 있는 `launch_office`/`office_tunnel_failover`/`pc_office_server` 파이썬 부모 제외·8770 보호·실패 비차단) 유지. |
| 346–347, 359–374 | `Get-CleanupPlan`에서 `$ngrokFor8765`(`$ngrok8765` 재사용), `$cloudflaredFor8765`(`$cloudflared8765`)를 판정해 `$tunnelCandidates`로 수집. |
| 388–401 | `$tunnelCandidates` 중 부모 프로세스가 살아 있지 않은 항목(`$parent` 부재 또는 PID 재사용으로 `$parent.CreationDate -gt $proc.CreationDate`; `$parent`가 존재하고 `CreationDate`를 못 읽으면 보수적으로 생존 간주)만 `$roots`, `$verifiedRoots`, `$tunnelHelperRoots`에 추가. |
| 416–426 | `Get-ProcessTree $tunnelHelperRoots` 결과를 `$tunnelHelpers` 해시셋으로 반환(`TunnelHelpers` 키 추가). |
| 613–616 | `Clear-OrphanNgrok` 호출 가드를 `if (-not $listening -or -not (Test-Path ...failover.json))`으로 조정: 8765 미수신(다운)이거나 페일오버 미사용 시 즉시 정리하고, 8765 수신 + 페일오버 활성 시에는 idle shutdown 승인 전에 활성 터널을 성급히 끊지 않고 승인 후 `Stop-BridgeRemainder`에서 함께 정리. |
| 625–626, 663–664, 679 | `$hasNonHelperTargets` 도입: 8765가 이미 내려가고 부모 없는 터널 보조 프로세스만 남았을 때 `$hadBridge` 오판(632행 `no single verified 8765 server` defer)을 방지하고, graceful 대기 루프(663행)에서 런처가 못 죽이는 부모 없는 터널 보조 프로세스 때문에 불필요하게 15초 대기하지 않도록 제외하며, 679행에서 `$before.Targets.Count -gt 0`이면 `Stop-BridgeRemainder $after`로 확실히 정리. |

---

## 3. defer 통과 조건 및 보호 경계

### verified 트리에 들어가는 프로세스
1. **8765 리스너 `pc_office_server.py`** 및 그 부모 **`launch_office.py`**와 그 하위 트리 (기존과 동일, 363–387행).
2. **부모가 없는 8765 대상 `ngrok.exe`** (`Name -eq 'ngrok.exe'` AND `CommandLine -match $ngrok8765` AND `-not $parentAlive`) 및 그 하위 트리 (360, 391–401, 413–415행).
3. **부모가 없는 8765 대상 `cloudflared.exe`** (`Name -eq 'cloudflared.exe'` AND `CommandLine -match $cloudflared8765` AND `-not $parentAlive`) 및 그 하위 트리 (361, 391–401, 413–415행).

### 재시작(-DeployCommit) 통과 흐름
- `$before = Get-CleanupPlan $null` 실행 시 위 1·2·3이 모두 `$before.Targets`와 `$before.VerifiedTargets`에 동시에 들어간다.
- 618–622행: 8770 보호 트리(`$before.Protected`)와 겹치면 즉시 `defer: bridge overlaps protected 8770 process tree`로 중단(보호 유지).
- 636–639행: `$before.Targets` 중 `$before.VerifiedTargets`에 없는 프로세스가 0개이므로 `defer: cleanup also matched a process outside the verified bridge tree`를 통과한다.
- 640–652행: `/api/watchdog/shutdown`으로 idle 승인을 받는다(busy 409이면 터널 보조 프로세스를 건드리지 않고 그대로 defer).
- 656–669행: 8765 리스너 및 런처(`TunnelHelpers` 제외) 종료를 기다린 뒤, 671–679행에서 identity 변화 검증 후 `Stop-BridgeRemainder $after`가 남은 8765 `ngrok.exe`/`cloudflared.exe`를 종료한다.
- 701–712행: fast-forward 머지(`$DeployCommit`) 후 `Start-BridgeHidden`으로 브리지를 재기동한다.

### 보호 대상 (절대 verified/정리 대상이 되지 않음)
- **8770 리스너와 그 하위 트리**: `$before.Protected`로 전 단계 차단(618행 defer, 435·452행 `Stop-BridgeRemainder` skip, 152행 `Clear-OrphanNgrok` skip).
- **8770·다른 포트·외부 호스트 대상 `ngrok.exe`/`cloudflared.exe`**: `$ngrok8765`·`$cloudflared8765` 불일치로 후보 자체가 되지 않음.
- **`cloudflared tunnel run ...`(named tunnel), `tailscale.exe`/`tailscaled.exe`, 일반 `python.exe`**: 프로세스명 또는 정규식 불일치로 제외.
- **살아 있는 비브리지 부모(예: 사용자 `cmd.exe`) 아래 `ngrok.exe` (8765)**: `$parentAlive = $true`이므로 `$verifiedRoots`에 들어가지 않고 안전하게 defer 유지.

---

## 4. 검증 명령 및 출력 근거

| 검증 항목 | 명령 | 결과 |
| --- | --- | --- |
| PowerShell 구문 검사 (`pwsh`) | `[System.Management.Automation.Language.Parser]::ParseFile((Resolve-Path 'scripts\bridge_watchdog.ps1').Path, [ref]$tok, [ref]$err)` | `pwsh_ParseErrors=0` |
| PowerShell 구문 검사 (Windows PowerShell 5.1) | `powershell -NoProfile -NonInteractive -Command "...Parser::ParseFile('...\scripts\bridge_watchdog.ps1', ...)"` | `winps_ParseErrors=0` |
| 정규식 + 모의 재시작 시나리오 6건 (`powershell` 5.1, `%TEMP%` 격리) | `scripts/bridge_watchdog.ps1` 사본에 CIM/NetTCP/HTTP/Process 모의 주입 실행 (`python -B -`로 임시 디렉터리 실행 후 자동 삭제) | `PASS regex-cloudflared (4 pos, 6 neg)`, `PASS regex-ngrok (4 pos, 4 neg)`, `PASS deploy-failover-ok (stopped=300,301, protected=200..205 intact)`, `PASS deploy-busy (0 stops, failover ngrok kept alive)`, `PASS live-shell-ngrok (deferred safely, 0 stops)`, `PASS down-with-helpers (stopped=300,301, launched=1, protected=200..205 intact)` |
| 기존 워치독 회귀 | `python -B -m unittest discover -s scripts -p "test_bridge_watchdog_p0.py"` | `Ran 8 tests in 2.579s — OK` |
| 고아 ngrok + 터널 단위 테스트 | `python -B -m unittest discover -s scripts -p "test_ngrok_tunnel.py"` | `Ran 48 tests in 5.882s — OK (skipped=4)` |
| 페일오버 단위 테스트 | `python -B -m unittest discover -s scripts -p "test_office_tunnel_failover.py"` | `Ran 13 tests in 0.097s — OK` |
| 터널 상태·워치 테스트 | `python -B -m unittest discover -s scripts -p "test_office_tunnel.py"` | `Ran 29 tests in 3.429s — OK` |
| 터널 퍼블리시 테스트 | `python -B -m unittest discover -s scripts -p "test_tunnel_state.py"` | `Ran 8 tests in 0.075s — OK` |

---

## 5. 미확인

- **운영 PC 실기 8765 대상 `-DeployCommit` 실제 재기동**: 작업 금지 규칙(8765·8770 서버 재시작/종료 금지, `git push`·`main` 커밋 금지)에 따라 실제 브리지 프로세스 종료·재기동은 실행하지 못함(**미확인**). 머지 승인 후 실제 `-DeployCommit` 실행 로그에서 `defer: cleanup also matched a process outside the verified bridge tree` 미발생 및 `restart done ... recovered=True`를 확인해야 한다.
- **실제 운영 `Win32_Process` 출력에서의 `cloudflared.exe` / `ngrok.exe` 경로·따옴표 변형**: 보고된 실측 커맨드라인 및 `launch_office.py` 생성 인자 기준 모의 검증만 완료, 실기 WMI 스냅샷 직접 대조는 **미확인**.
