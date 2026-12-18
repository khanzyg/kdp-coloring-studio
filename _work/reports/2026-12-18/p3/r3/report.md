# P3 교차검수 3 (r3) — 워치독 defer 핫픽스

- 읽은 스킬: 없음 (지시서의 검수 초점 a~d 로만 검수)
- 검수자: 클로드 (요청·관측 모델 `claude-fable-5-2`) · 2026-12-18 KST · `job_45eb5f355f98` `r3`
- 대상: `scripts/bridge_watchdog.ps1` 미커밋 diff (+46 / -11), 작성자 제미나이 (`_work/reports/2026-12-18/p3/s13b/report.md`)
- 산출물 코드는 고치지 않았다. 쓴 파일은 이 폴더의 `review.json`, `report.md` 둘뿐이다.

## 판정: pass

차단 결함 없음. 비차단 메모 4건(N1~N4)은 `review.json` 에 있다.

## (a) 허용 범위 — 8765 대상 터널 보조 프로세스만

- 후보 조건은 프로세스 이름과 8765 정규식 둘 다다: `scripts/bridge_watchdog.ps1:359-361`, 수집 `372-374`.
- verified 로 올라가는 것은 후보 중 부모가 없거나 PID 가 재사용된 것뿐이다: `391-401`. 부모가 살아 있으면(생성 시각을 못 읽어도 살아 있다고 봄, `395`) 올라가지 않는다.
- 정규식 실측(pwsh, 검수자 실행):

| 커맨드라인 | 결과 |
| --- | --- |
| `cloudflared.exe tunnel --url http://127.0.0.1:8765` | True |
| `"C:\x\cloudflared.exe" tunnel --no-autoupdate --url http://localhost:8765 --logfile a.log` | True |
| `cloudflared tunnel --url=http://127.0.0.1:8765/` | True |
| `cloudflared tunnel --url http://127.0.0.1:8770` | False |
| `cloudflared tunnel --url http://127.0.0.1:18765` / `:87650` | False |
| `cloudflared tunnel --url http://example.com:8765` | False |
| `cloudflared tunnel run --url http://127.0.0.1:8765` / `tunnel run mytunnel` | False |
| `cloudflared tunnel --url http://127.0.0.1:8770 --metrics http://127.0.0.1:8765` | False |
| `cloudflared tunnel --name x run --url http://127.0.0.1:8765` | **True** (N1) |
| `ngrok http 8765` / `ngrok.exe http --url=… 127.0.0.1:8765` / `ngrok http http://localhost:8765` | True |
| `ngrok http 8770` / `18765` / `87650` / 경로 속 `8765` | False |
| `ngrok http 8770 --log 8765` | **True** (N2, 인위적 예) |

- `launch_office.py:416`(ngrok), `:648`(cloudflared)이 만드는 인자는 위 True 형태와 맞는다.
- N1·N2 는 둘 다 8765 가 들어간 커맨드라인에서만 생기고, 8770 트리 안이면 `618-622` 에서 먼저 defer 된다. 8770·다른 포트·다른 도메인·무관 프로세스로 넓어지지 않는다.

## (b) 재시작 경로에서 defer 재발 여부

1. 8765 수신 + `.office_bridge.failover.json` 있음 → `616` 에서 `Clear-OrphanNgrok` 을 건너뛴다(승인 전에 터널을 끊지 않음).
2. `Get-CleanupPlan`: 부모가 끝난 페일오버 ngrok 은 `369` 로 roots, `398` 로 verifiedRoots 에 함께 들어간다. cloudflared 도 `397-398`.
3. `636` 의 `Targets` 중 `VerifiedTargets` 에 없는 것이 0 → `defer: cleanup also matched a process outside the verified bridge tree` 가 나오지 않는다. 이것이 원래 버그 지점이다.
4. `626`: 서버가 있으면 `Owners.Count -gt 0` 으로 `$hadBridge` 참 → `632` 단일 서버 검증 통과.
5. 승인 뒤 `663-665` 대기 루프는 보조 프로세스를 빼고 센다. `671-678` 정체 확인 뒤 `679` 의 `Stop-BridgeRemainder $after` 가 보조 프로세스를 끝낸다. `689-693` 생존자 검사도 통과한다.
6. 페일오버 스크립트는 워치독이 뮤텍스 안에서 동기로 부르고 `-DeployCommit` 일 때는 부르지 않는다(`512-519`). 그래서 정리 도중 새 터널이 생겨 `676` defer 로 빠지는 경합은 이 경로에 없다.
7. 덤으로 고쳐진 것: 8765 가 죽고 페일오버 ngrok 만 남으면 예전에는 `632` 에서 매 틱 defer 였다. 이제 `616`(미수신이면 정리)과 `625-626` 으로 풀린다.

살아 있는 무관 부모(예: 사용자 `cmd.exe`) 아래의 8765 ngrok 은 예전처럼 roots 에만 들어가 `636` 에서 defer 된다. 안전한 쪽이다.

## (c) Clear-OrphanNgrok 안전 규칙과 8770 보호

- 8765 대상만: `138-139` (`$ngrok8765`).
- 8770 수신 PID 와 그 직계 자식 제외: `147`, `152`.
- 살아 있는 `launch_office` / `office_tunnel_failover` / `pc_office_server` 파이썬 부모 제외: `156-159`.
- 실패 비차단: 안쪽 `160-163`, 바깥 `146`·`166`.
- 바뀐 것은 `$parentId -gt 0` 와 생성 시각 널 가드뿐이다. 부모 생성 시각을 못 읽는 프로세스는 커맨드라인도 못 읽으므로 실질 동작은 같다.
- 8770 보호 코드(`340`, `420-424`, `618-622`, `435`, `447-452`)는 diff 에 없다.

## (d) 구문과 기존 테스트

| 명령 | 출력 |
| --- | --- |
| `[System.Management.Automation.Language.Parser]::ParseFile(...bridge_watchdog.ps1...)` (pwsh 7) | `pwsh_ParseErrors=0` |
| `cd scripts && python -B -m unittest test_bridge_watchdog_p0 test_ngrok_tunnel test_office_tunnel_failover` | `Ran 69 tests in 9.298s` / `OK (skipped=4)` |
| `git status --porcelain` (테스트 뒤) | ` M scripts/bridge_watchdog.ps1`, `?? _work/reports/2026-12-18/p3/s13b/` — 임시 파일·pycache 없음 |

## 미확인

- 실기 `-DeployCommit` 재기동: 8765 재시작 금지라 실행하지 않았다. 머지 뒤 첫 실행 로그에서 `defer: cleanup also matched…` 가 없고 `forced pids=` 에 터널 PID 가 찍히는지 봐야 한다.
- 작성자의 모의 재시작 시나리오 6건은 다시 돌리지 않고 코드 추적으로 대신했다.
- Windows PowerShell 5.1 구문 검사는 작성자 보고만 있다(검수자는 pwsh 7 만 실행).
- 운영 PC 의 실제 `Win32_Process` 커맨드라인 표기 대조.
- `_work/COLLAB_LOG.md` 한 줄 추가는 쓰기 범위 밖이라 하지 않았다. 코디네이터가 추가해야 한다.
