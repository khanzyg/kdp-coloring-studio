---
date: 2026-12-12
agent: mungchi
topic: 워치독 0창(무창) 실행 — 파워셸 창 깜빡임 제거
status: approved
---

# 워치독이 2분마다 띄우던 파워셸 창 깜빡임을 없앤다

2026-12-12 오전, 용민 님: "어느 순간부터 네이비색 파워셸 창이랑 검은 파워셸 창이 순식간에 떴다 사라진다."

## 1. 원인

예약 작업 `\Mungchi\BridgeWatchdog`(2분 주기, 2026-12-11 등록)의 실행 명령이 이랬다.

```
powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File scripts\bridge_watchdog.ps1
```

- **네이비색 창**: `powershell.exe`(Windows PowerShell 5.1)의 콘솔은 진한 네이비색이다.
  Windows 는 콘솔 앱을 띄울 때 콘솔 창을 **먼저 보이는 상태로 만들고** 그 다음에 숨긴다.
  그래서 `-WindowStyle Hidden` 을 줘도 2분마다 0.1초짜리 창이 떴다 사라진다
  (`-WindowStyle Hidden` 은 "만들지 말라"가 아니라 "숨겨라"에 가깝다).
- **검은색 창**: 아래 둘 중 하나다.
  - 같은 워치독이 `Start-Process -FilePath scripts\start_office_bridge.bat -WindowStyle Hidden` 으로
    브리지를 재기동할 때 잠깐 만들어지는 cmd 콘솔(재기동 때만).
  - 5분 주기 `\Tuesbelle-Codex-Heartbeat` 의 `pwsh`(PowerShell 7, 검은 배경) 창.
    이 작업은 다른 프로젝트(6컷 만화 LocalEditor) 소유라 이 문서에서는 건드리지 않는다.

## 2. 고친 방법

원칙: **콘솔을 만들지 않는 실행기로 한 단계 감싼다.**

| 위치 | 바뀐 것 |
|---|---|
| 예약 작업 실행 파일 | `powershell.exe` → `wscript.exe //nologo scripts\bridge_watchdog_hidden.vbs` |
| `scripts/bridge_watchdog_hidden.vbs` | 새 파일. `WshShell.Run "powershell.exe ... -File bridge_watchdog.ps1", 0, True` — 창 스타일 0 은 자식 콘솔을 **숨김 상태로 생성**한다(보였다 숨는 게 아니다). wscript 자체는 콘솔이 없다. |
| `scripts/run_hidden.vbs` | 새 파일. 브리지 재기동용 범용 무창 실행기. `Run "<bat>" --no-open, 0, False` |
| `scripts/bridge_watchdog.ps1` | 재기동 `Start-Process ... -WindowStyle Hidden` → `wscript.exe run_hidden.vbs "<bat>" --no-open` 로 교체(백업 `_work\bridge_watchdog.ps1.bak-2026-12-12`) |
| `scripts/register_watchdog_task.ps1` | 새 파일. 위 실행 파일로 예약 작업을 등록·갱신·조회·삭제. 배터리에서도 실행, 놓친 실행 보충, 중복 무시, 제한시간 10분 |

`wscript.exe` 는 GUI 서브시스템이라 콘솔이 없고, `WshShell.Run` 의 두 번째 인자 `0` 은
`STARTF_USESHOWWINDOW + SW_HIDE` 로 자식 콘솔을 **처음부터 숨김 상태로** 만든다.
그래서 화면에는 어떤 창도 나타나지 않는다(작업 표시줄 깜빡임도 없다).

## 3. 손대지 않는 것

- 8765 브리지·8770 수익 관제실 프로세스는 시작·종료하지 않는다(등록 스크립트에 그런 코드가 없다).
- 워치독의 판단 로직(쿨다운·락·스톰 가드·8770 보호·공개 주소 스트라이크)은 그대로다.
  바뀐 것은 "어떤 창으로 띄우느냐" 하나뿐이다.

## 4. 확인 방법

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\register_watchdog_task.ps1 -Status
Get-ScheduledTask -TaskName BridgeWatchdog | % { $_.Actions.Execute; $_.Actions.Arguments }
# EXE=C:\Windows\System32\wscript.exe ARGS=//nologo "...\scripts\bridge_watchdog_hidden.vbs"
Get-Content _work\bridge_watchdog.log -Tail 5     # 2분마다 한 줄씩 쌓이면 정상
```

- 작업의 `LastTaskResult` 가 `0` 이고 `NextRunTime` 이 2분 뒤로 계속 갱신되면 정상.
- 창이 뜨는지 눈이 아니라 기록으로 확인하려면 `scripts/watch_windows.py` 로
  `IsWindowVisible` 인 콘솔 창(`ConsoleWindowClass`, `CASCADIA_HOSTING_WINDOW_CLASS`)을
  50ms 간격으로 세어 본다. 감시를 띄우는 작업 자신의 창이 구간에 섞이지 않게 `--delay` 를 준다.
  ```
  python scripts\watch_windows.py --delay 60 --seconds 330 --out _work\window_watch.log
  ```

## 5. 되돌리기

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\register_watchdog_task.ps1 -Remove
Copy-Item _work\bridge_watchdog.ps1.bak-2026-12-12 scripts\bridge_watchdog.ps1 -Force
# 예전 방식으로 되돌리려면:
# schtasks /create /tn "\Mungchi\BridgeWatchdog" /sc minute /mo 2 /f ^
#   /tr "powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File <repo>\scripts\bridge_watchdog.ps1"
```

## 6. 측정 기록 (2026-12-12 PC 실측)

`scripts/watch_windows.py` 로 보이는 콘솔 창(`ConsoleWindowClass`)을 50ms 간격으로 셌다.

| 구간 | 워치독 실행 | 새로 보인 콘솔 창 | 그 밖의 새 창 |
|---|---|---|---|
| 11:48:09~11:54:49 (400초, 패치 직후) | 11:49:37 · 11:51:29 · 11:53:30 | 2개 — 11:51:33 `powershell.exe`, 11:52:45 `agy.exe` | explorer 팝업 5개 |
| 12:00:07~12:05:37 (330초, 진단 세션 없이) | 12:02:35 · 12:03:30 · 12:05:39 | **0개** | explorer 팝업 3개, `claude.exe` 1개(읽기 조회 세션) |

- 두 번째 구간(잡음 없는 구간)에서 워치독이 세 번 돌았고 **창은 하나도 뜨지 않았다.**
- 첫 구간의 11:51:33 `powershell.exe` 창은 워치독 실행 4초 뒤에 잡혔지만, 같은 구간의 다른 두 번과 두 번째 구간의 세 번, 합계 다섯 번의 실행에서는 콘솔 창이 0개였다. 그 창은 진단 세션이 띄운 CLI 명령(`agy.exe` 도 같은 구간에)일 가능성이 크다.
- 5분 주기 `\Tuesbelle-Codex-Heartbeat`(`conhost --headless` + `pwsh`)도 두 구간 모두 콘솔 창을 만들지 않았다.

