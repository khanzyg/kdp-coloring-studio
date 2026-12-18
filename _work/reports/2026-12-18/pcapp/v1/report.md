# V1 이어달리기 보고서 — 터널 우선순위 1→2→3 승계 및 B1·B2·비차단 수정

- 작성 시각: 2026-12-18 (KST)
- 담당: V1 (제미나이 · Gemini 4 Neon / High)
- 앞 job: `job_67bba5e6d70c` (공통 기준 커밋 `adebbc2`)
- 작업 트리: `C:\Users\YongMin\Desktop\kdp-coloring-studio\_work\chef\jobs\job_0c6191c0fdd6\worktrees\shared`

---

## 1. 앞 job(`job_67bba5e6d70c`) 산출물 승계 대조

`git -C ..\..\..\..\..\..\_work\chef\jobs\job_67bba5e6d70c\worktrees\shared status --short --untracked-files=all` 결과 총 17개 파일 중 `write_scope` 내 15개를 동일 상대 경로로 승계 복사했고, `write_scope` 밖 2개는 복사하지 않았다.

| 구분 | 경로 | 처리 | 비고 |
| --- | --- | --- | --- |
| 승계 (write_scope 내) | `AGENTS.md` | 복사 완료 | u1 산출물 그대로 승계 |
| 승계 (write_scope 내) | `README-PC오피스.txt` | 복사 후 v1 수정 | 비차단 오기 수정 |
| 승계 (write_scope 내) | `docs/03-plans/2026-12-11-bridge-tunnel-signal.md` | 복사 완료 | u1 산출물 그대로 승계 |
| 승계 (write_scope 내) | `docs/03-plans/2026-12-18-tunnel-failover.md` | 복사 완료 | u1 산출물 그대로 승계 |
| 승계 (write_scope 내) | `docs/03-plans/2026-12-18-tunnel-state-publish.md` | 복사 후 v1 수정 | 비차단 상단 문단 정리 |
| 승계 (write_scope 내) | `scripts/bridge_watchdog.ps1` | 복사 후 v1 수정 | 비차단 lost/mismatch 일관 처리 |
| 승계 (write_scope 내) | `scripts/launch_office.py` | 복사 후 v1 수정 | B1 공용 헬퍼 위임 + 비차단 주석 |
| 승계 (write_scope 내) | `scripts/office_tunnel.py` | 복사 후 v1 수정 | B2 `/health?lite=1` |
| 승계 (write_scope 내) | `scripts/office_tunnel_failover.py` | 복사 후 v1 수정 | B1 `find_tailscale()` 폴백 |
| 승계 (write_scope 내) | `scripts/test_ngrok_tunnel.py` | 복사 후 v1 수정 | `find_tailscale()` 위임 테스트 추가 |
| 승계 (write_scope 내) | `scripts/test_office_tunnel.py` | 복사 후 v1 수정 | `/health?lite=1` URL 검증 추가 |
| 승계 (write_scope 내) | `scripts/test_office_tunnel_failover.py` | 복사 후 v1 수정 | Windows/POSIX 폴백·누락 테스트 3건 추가 |
| 승계 (write_scope 내) | `scripts/test_tunnel_state.py` | 복사 완료 | u1 산출물 그대로 승계 |
| 승계 (write_scope 내) | `scripts/tunnel_state.py` | 복사 완료 | u1 산출물 그대로 승계 |
| 승계 (write_scope 내) | `_work/reports/2026-12-18/pcapp/u1/report.md` | 복사 완료 | u1 보고서 승계 |
| **미복사 (write_scope 밖)** | `_work/reports/2026-12-18/pcapp/u2/report.md` | **복사 제외** | 앞 job 경로에서 읽기 전용 참조 대상 |
| **미복사 (write_scope 밖)** | `_work/reports/2026-12-18/pcapp/u2/review.json` | **복사 제외** | 앞 job 경로에서 원문 확인만 수행 |

---

## 2. 수정 내역 및 핵심 Diff (u1 승계본 대비 v1 변경)

### B1 — Tailscale 실행 파일 탐지 폴백 (`scripts/office_tunnel_failover.py`, `scripts/launch_office.py`)
- `scripts/office_tunnel_failover.py`에 공용 헬퍼 `find_tailscale()`을 추가했다.
  1. `shutil.which("tailscale")` 우선 확인.
  2. 실패 시 Windows(`os.name == "nt"`)는 `%ProgramFiles%\Tailscale\tailscale.exe`, `%ProgramFiles(x86)%\Tailscale\tailscale.exe`, `%LOCALAPPDATA%\Tailscale\tailscale.exe` 순차 확인(환경변수 미설정 시 `ProgramFiles`·`ProgramFiles(x86)` 기본값 사용, 빈 문자열 제외).
  3. 비-Windows는 `/Applications/Tailscale.app/Contents/MacOS/Tailscale`, `/opt/homebrew/bin/tailscale`, `/usr/local/bin/tailscale` 순차 확인.
- `tailscale_url()`이 `shutil.which("tailscale")` 대신 `find_tailscale() or ""`을 사용한다.
- `scripts/launch_office.py`에 `find_tailscale()`을 추가해 `office_tunnel_failover.find_tailscale()`에 지연 import로 위임했다(순환 import 없음, `find_ngrok()`/`find_cloudflared()`와 인터페이스 통일, 중복 제거). `find_tailscale_funnel()`도 패키지/스크립트 양쪽 import 호환으로 정리했다.

```diff
--- a/scripts/office_tunnel_failover.py
+++ b/scripts/office_tunnel_failover.py
+def find_tailscale():
+    """Find the Tailscale CLI on PATH or standard OS install paths, or return None."""
+    found = shutil.which("tailscale")
+    if found:
+        return found
+    candidates = []
+    if os.name == "nt":
+        program_files = os.environ.get("ProgramFiles", r"C:\Program Files")
+        program_files_x86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
+        local = os.environ.get("LOCALAPPDATA", "")
+        for base in (program_files, program_files_x86, local):
+            if base:
+                candidates.append(Path(base) / "Tailscale" / "tailscale.exe")
+    else:
+        candidates.append(Path("/Applications/Tailscale.app/Contents/MacOS/Tailscale"))
+        candidates.append(Path("/opt/homebrew/bin/tailscale"))
+        candidates.append(Path("/usr/local/bin/tailscale"))
+    for candidate in candidates:
+        try:
+            if candidate.is_file():
+                return str(candidate)
+        except OSError:
+            continue
+    return None
@@
-    exe = "" if url else shutil.which("tailscale")
+    exe = "" if url else (find_tailscale() or "")
```

### B2 — `selfcheck()` 요청을 `/health?lite=1`로 변경 (`scripts/office_tunnel.py`)
- `selfcheck()`가 비-lite `/health` 대신 `target + "/health?lite=1"`을 호출하도록 변경했다(JSON `ok` 응답 판정 및 `timeout=3.0` 계약 유지). 60초 캐시 만료 시 4대장 CLI `--version` 동기 프로브(개별 30s)로 인한 타임아웃·플래핑·CLI 스폰 부하를 방지한다.

```diff
--- a/scripts/office_tunnel.py
+++ b/scripts/office_tunnel.py
-    """PC 에서 공개 URL 의 /health 를 직접 두드려 본다 — '에이전트는 살았는데 공개 경로가 죽은' 경우를 잡는다."""
+    """PC 에서 공개 URL 의 /health?lite=1 을 직접 두드려 본다 — '에이전트는 살았는데 공개 경로가 죽은' 경우를 잡는다."""
@@
-        status, body = call(target + "/health", timeout)
+        status, body = call(target + "/health?lite=1", timeout)
```

### 비차단 권고 4건 반영
1. `README-PC오피스.txt:79`: `(아래 [ 터널 우선순위 ] 참고)` → `(위 [ 터널 우선순위 ] 참고)`
2. `docs/03-plans/2026-12-18-tunnel-state-publish.md:9`: 상단 문단의 과거 ngrok 우선 서술을 1순위 `active_url` → 2순위 `ngrok_url` 순으로 정리하고 2026-12-18 확정 절 대체 안내 명시.
3. `scripts/launch_office.py:717`: `# 3) ssh -R 폴백 (localhost.run)` → `# 4) ssh -R 폴백 (localhost.run)`
4. `scripts/bridge_watchdog.ps1:468-469`:
   ```diff
   -    } elseif ($tunnelState -eq 'lost' -or ($tunnelState -eq 'mismatch' -and
   -               (Get-ExpectedUrl) -notmatch '\.ts\.net/?$')) {
   +    } elseif (($tunnelState -in 'lost', 'mismatch') -and
   +               (Get-ExpectedUrl) -notmatch '\.ts\.net/?$') {
   ```

### 단위 테스트 보강
- `scripts/test_office_tunnel_failover.py`:
  - `test_find_tailscale_windows_default_paths_and_missing` (`ProgramFiles` > `ProgramFiles(x86)` > `LOCALAPPDATA` 우선순위 및 모두 없을 때 `None`)
  - `test_find_tailscale_posix_default_paths` (`/Applications/...` > `/opt/homebrew/bin/tailscale` > `/usr/local/bin/tailscale` 및 없을 때 `None`)
  - `test_tailscale_url_uses_fallback_path_when_which_is_none` (`which=None` + Windows 기본 경로 존재 시 URL 반환, 경로 제거 시 `""`)
- `scripts/test_office_tunnel.py`:
  - `test_reports_ok_with_latency`에 요청 URL이 `EXPECTED + "/health?lite=1"` 및 `timeout=3.0`임을 단정
  - `test_requests_lite_health_for_bare_tailscale_host` 추가(`https://yg-zephrus.tail55ce92.ts.net/health?lite=1`)
- `scripts/test_ngrok_tunnel.py`:
  - `test_find_tailscale_delegates_to_shared_helper` 추가

---

## 3. 검증 결과

### 3-1. 단위 테스트 (`python -B`, 총 113건 실행 · 0 실패 · 4 skip)
| 스위트 | 명령 | 결과 |
| --- | --- | --- |
| `test_office_tunnel.py` | `python -B -m unittest discover -s scripts -p "test_office_tunnel.py" -v` | `Ran 29 tests in 3.439s — OK` |
| `test_tunnel_state.py` | `python -B -m unittest discover -s scripts -p "test_tunnel_state.py" -v` | `Ran 8 tests in 0.119s — OK` |
| `test_office_tunnel_failover.py` | `python -B -m unittest discover -s scripts -p "test_office_tunnel_failover.py" -v` | `Ran 13 tests in 0.184s — OK` |
| `test_ngrok_tunnel.py` | `python -B -m unittest discover -s scripts -p "test_ngrok_tunnel.py" -v` | `Ran 43 tests in 6.015s — OK (skipped=4)` |
| `test_launch_proxy.py` | `python -B -m unittest discover -s scripts -p "test_launch_proxy.py" -v` | `Ran 4 tests in 0.089s — OK` |
| `test_office_hardening.py` | `python -B -m unittest discover -s scripts -p "test_office_hardening.py" -v` | `Ran 16 tests in 0.215s — OK` |

### 3-2. 실 PC 조건 모사 및 읽기 전용 실측 (`python -B`)
```text
real_which = None
real_find_tailscale = 'C:\\Program Files\\Tailscale\\tailscale.exe'
real_launcher_find_tailscale = 'C:\\Program Files\\Tailscale\\tailscale.exe'
sim_which_none_find = 'C:\\Program Files\\Tailscale\\tailscale.exe'
sim_which_none_tailscale_url = 'https://yg-zephrus.tail55ce92.ts.net'
```
- `TAILSCALE_FUNNEL_URL=""` + 빈 임시 디렉터리 + `shutil.which("tailscale") == None` 조건에서도 `C:\Program Files\Tailscale\tailscale.exe`로 폴백해 `https://yg-zephrus.tail55ce92.ts.net`을 정상 반환함을 확인(읽기 전용 `status --json`만 호출, Tailscale 설정 변경 없음).

### 3-3. PowerShell 문법·인코딩·분기 검증
- `pwsh`: `bom=True lfOnly=0 parseErrors=0` (UTF-8 BOM·CRLF 보존 확인)
- Windows PowerShell 5.1 (`powershell.exe`): `parseErrors=0`
- 분기 논리 확인:
  - `ts_lost=False`, `ts_mismatch=False` (`.ts.net`은 `lost`·`mismatch` 모두 ngrok 재오픈 제외)
  - `ngrok_lost=True`, `ngrok_mismatch=True`, `evil_lost=True` (`https://ts.net.evil.com` 미제외)

### 3-4. 위생 및 격리 확인
- `__pycache__` / `*.pyc` 검색 결과: `pyc_count=0`
- `git status --short --ignored --untracked-files=all`: 변경 14건 + 신규 보고서(`u1/report.md`, `v1/report.md`) 모두 `write_scope` 내부
- `scripts/pc_office_server.py`, `scripts/office_talk.py`, `scripts/office_ui/` 미수정
- 8765·8770 재시작/종료 없음, `git push` 없음, 코덱스 호출 없음

---

## 4. 미확인 항목
- `[미확인]` 실 8765·8770 서버 배포 및 재시작 후 라이브 `/health`·`bridge_watchdog.ps1` 실동작 (작업 규칙상 8765·8770 재시작 금지).
- `[미확인]` macOS/Linux 실기에서의 `find_tailscale()` 경로 탐색 (Windows 환경이므로 `os.name="posix"` + `Path.is_file` 모킹 단위 테스트로 검증).
- `[미확인]` `test_ngrok_tunnel.py`의 POSIX shebang 기반 테스트 4건 (Windows에서 기존 `@unittest.skipIf(os.name == "nt", ...)`로 스킵).
- `[참고]` `test_office_hardening.py`의 `test_concurrent_writers_never_corrupt` 실행 시 Windows `os.replace` 동시 경합 스레드 예외 트레이스가 stderr에 출력되나 테스트 단정은 기존과 동일하게 `ok`이며 해당 구현(`pc_office_server.py`)은 이번 작업 `write_scope` 밖이다.
