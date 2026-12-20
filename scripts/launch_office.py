#!/usr/bin/env python3
"""launch_office.py — 뭉치 PC 협업 사무실 브리지 원클릭 런처 (Windows / macOS / Linux 공용).

`.bat` 이 하던 일을 파이썬으로 옮겨, 윈도우 `cmd.exe` 의 UTF-8·LF 줄바꿈·괄호 파싱 문제로
검은 창이 바로 닫히던 문제를 원천 차단한다. `.bat` 은 이 파일을 부르기만 하는 순수 ASCII
래퍼(CRLF)다.

하는 일
  0) (기본) 서버를 켜기 전에 이 저장소를 자동 업데이트 — 로컬 수정이 없을 때만
     `git pull --ff-only` (15초 제한). 실패해도 서버 기동은 그대로 진행한다.
  1) 윈도우 콘솔을 UTF-8(chcp 65001)로 바꾸고 표준출력을 utf-8 로 재설정
  2) 이전 실행에서 남은 .office_bridge.token / .office_bridge.tunnel / 터널 로그 정리
  3) scripts/pc_office_server.py --port <포트> 를 띄우고 토큰 파일을 최대 30초 기다림
     (실패하면 .office_bridge_server.log 를 보여 주고 Enter 대기 — 창이 바로 안 닫힘)
  4) 터널을 아래 순서로 시도한다(성공하면 거기서 끝):
     0) Tailscale Funnel(1순위) — 이미 켜진 Funnel 이 이 브리지로 닿을 때 그 주소를 채택만 한다.
        주소 후보: TAILSCALE_FUNNEL_URL > `.office_tailscale.json` 의 funnel_url > `tailscale status --json`.
        런처는 funnel 을 켜거나 끄지 않는다(탐지·확인만).
     a) ngrok 무료 고정 도메인(2순위) — `.office_ngrok.json` 또는 NGROK_DOMAIN 이 있을 때만.
        주소가 매번 바뀌지 않아 뭉치에게 한 번만 알려 주면 된다.
     b) cloudflared quick tunnel(3순위·비상) — 없으면 윈도우에서 winget 자동 설치 시도
     c) `ssh -R` 폴백(최후)(localhost.run) — cloudflared 가 `invalid UUID length: 0` 로 죽거나
        15초 안에 주소를 못 주면 기본 ssh 로 넘어간다. 반드시 127.0.0.1:<포트> 로 전달한다
        (`localhost` 가 IPv6 ::1 로 풀려 502 가 나던 문제 회피).
  5) 터널 공개 주소를 `.office_bridge.tunnel` 에 저장
  6) 기본 브라우저로 대시보드 자동 오픈
  7) TUNNEL 주소·TOKEN·대시보드 주소를 큰 배너로 출력하고 대기
     (Ctrl+C → 정리 후 종료, 창 X 로 닫기 → 윈도우 콘솔 핸들러가 서버·터널을 먼저 종료)

ngrok 무료 고정 도메인 (한 번만 설정)
  ngrok 가입 → 무료 도메인 1개 발급 → authtoken 복사 후
    Windows : winget install -e --id ngrok.ngrok
    macOS   : brew install ngrok/ngrok/ngrok
    저장    : 저장소 루트의 .office_ngrok.json 에
              {"domain": "내도메인.ngrok-free.app", "authtoken": "NGROK_AUTHTOKEN"}
              (0600 권한, .gitignore 대상 — 절대 커밋되지 않는다)
              또는 환경변수 NGROK_DOMAIN / NGROK_AUTHTOKEN (환경변수가 우선)
  PC 대시보드에서도 저장할 수 있다: POST /api/ngrok-config (PC 로컬 전용)

실행
  python scripts/launch_office.py            # 기본 포트 8765
  python scripts/launch_office.py 8766       # 포트 지정
  python scripts/launch_office.py --no-tunnel --no-open   # PC 안에서만 쓸 때
  python scripts/launch_office.py --no-update             # 자동 git pull 없이 실행
  python scripts/launch_office.py --smoke-test            # 개발용 자동 검사(배너 후 바로 종료)
  python scripts/launch_office.py 8765 --tunnel-only      # 서버는 그대로, 터널만 (Electron 셸용)

Electron 셸(desktop/main.js)
  데스크톱 앱은 브리지 서버(pc_office_server.py)를 직접 띄우고, 위의 터널 로직을 그대로 쓰려고
  `--tunnel-only` 로 이 파일을 자식 프로세스로 하나 더 띄운다. 앱이 종료되어 stdin 이 닫히면
  터널(ngrok)과 `.office_bridge.tunnel` 을 스스로 정리하고 끝난다.

의존성: 파이썬 3.9+ 표준 라이브러리만.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path
from typing import Callable, Optional, Tuple

if __package__:
    from .office_permissions import restrict_to_owner
    from .office_proc import TIMEOUT_CODE as PROC_TIMEOUT_CODE, run_capture
else:
    from office_permissions import restrict_to_owner
    from office_proc import TIMEOUT_CODE as PROC_TIMEOUT_CODE, run_capture

LAUNCHER_VERSION = "1.5.0"

SCRIPTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPTS_DIR.parent
SERVER_SCRIPT = SCRIPTS_DIR / "pc_office_server.py"
PROXY_SCRIPT = SCRIPTS_DIR / "desk_proxy_worker.py"

TOKEN_FILE = REPO_ROOT / ".office_bridge.token"
TUNNEL_FILE = REPO_ROOT / ".office_bridge.tunnel"
SERVER_LOG = REPO_ROOT / ".office_bridge_server.log"
TUNNEL_LOG = REPO_ROOT / ".office_bridge_tunnel.log"
PROXY_LOG = REPO_ROOT / ".office_desk_proxy_worker.log"
NGROK_CONFIG_NAME = ".office_ngrok.json"      # ngrok 고정 도메인·authtoken (0600, gitignore)
NGROK_CONFIG_FILE = REPO_ROOT / NGROK_CONFIG_NAME

DEFAULT_PORT = 8765
UPDATE_TIMEOUT_SECONDS = 15.0
STATUS_TIMEOUT_SECONDS = 8.0
SERVER_WAIT_SECONDS = 30.0
TUNNEL_WAIT_SECONDS = 15.0        # cloudflared: 15초 안에 주소가 안 나오면 ssh 폴백으로 넘어간다
NGROK_WAIT_SECONDS = 20.0
SSH_WAIT_SECONDS = 25.0
POLL_SECONDS = 0.25
# 실제 터널 주소에만 매칭한다 — 실패 로그의 api.trycloudflare.com 같은 호스트를 주소로 착각하지 않게
TUNNEL_URL_RE = re.compile(r"https://(?!api\.|www\.)[a-z0-9-]+\.trycloudflare\.com")
TAILSCALE_URL_RE = re.compile(r"https://[a-z0-9-]+(?:\.[a-z0-9-]+)*\.ts\.net")
NGROK_URL_RE = re.compile(r"https://[a-z0-9.-]+\.ngrok(?:-free)?\.(?:app|dev)")
SSH_FALLBACK_URL_RE = re.compile(r"https://[a-z0-9-]+\.lhr\.life")
# 워커/설정이 만료돼 quick tunnel 이 죽을 때 나오는 문구(2026-12-04 실제 발생)
CLOUDFLARED_UUID_MARKER = "invalid UUID"
# 호스트 이름만 허용(스킴·경로·포트는 normalize 단계에서 떼어 낸다)
NGROK_DOMAIN_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+$")
TUNNEL_METHOD_LABELS = {
    "tailscale": "Tailscale Funnel 고정 주소 — 1순위, 주소가 바뀌지 않습니다",
    "ngrok": "ngrok 고정 도메인 — 주소가 바뀌지 않습니다",
    "cloudflared": "cloudflare 임시 터널 — 다시 켜면 주소가 바뀝니다",
    "ssh": "localhost.run 폴백 — 다시 켜면 주소가 바뀝니다",
}
LINE = "=" * 60
THIN = "-" * 60

IS_WINDOWS = os.name == "nt"

_CLEANUP_LOCK = threading.Lock()
_CLEANED = False
_CLOSE_HANDLER_REF = None


# --------------------------------------------------------------------- 콘솔


def setup_console() -> None:
    """윈도우 콘솔 인코딩을 UTF-8 로 맞추고 표준출력을 utf-8 로 재설정한다."""
    if IS_WINDOWS:
        try:
            os.system("chcp 65001 >nul 2>&1")
        except OSError:
            pass
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)  # type: ignore[attr-defined]
        except (AttributeError, ValueError, OSError):
            pass
    if IS_WINDOWS:
        try:  # 창 제목만 한글로 (bat 은 ASCII 로 유지)
            import ctypes

            ctypes.windll.kernel32.SetConsoleTitleW("뭉치 PC 협업 사무실 - 실행")
        except Exception:  # noqa: BLE001
            pass


def emit(text: str = "") -> None:
    """콘솔 출력 — 어떤 인코딩에서도 죽지 않게 방어적으로."""
    try:
        print(text, flush=True)
        return
    except UnicodeEncodeError:
        pass
    except OSError:
        return
    try:
        enc = getattr(sys.stdout, "encoding", None) or "ascii"
        safe = text.encode(enc, "replace").decode(enc, "replace")
        print(safe, flush=True)
    except Exception:  # noqa: BLE001
        pass


def pause(message: str = "엔터를 누르면 창이 닫힙니다...") -> None:
    """사람이 볼 수 있게 잠깐 멈춘다. 파이프/리다이렉트(stdin 없음)면 그냥 넘어간다."""
    try:
        if sys.stdin is None or not sys.stdin.isatty():
            return
        input(message)
    except (EOFError, KeyboardInterrupt, OSError):
        pass


def show_file(path: Path, tail_lines: int = 40) -> None:
    """로그 파일 꼬리를 보여 준다."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        emit(f"    (로그를 읽지 못했습니다: {exc})")
        return
    lines = text.splitlines()
    if len(lines) > tail_lines:
        lines = ["..."] + lines[-tail_lines:]
    for line in lines:
        emit("    " + line)


# --------------------------------------------------------------------- 준비


def cleanup_previous(*, preserve_tunnel: bool = False) -> None:
    """이전 실행에서 남은 토큰·터널 파일과 터널 로그를 지운다."""
    paths = (TOKEN_FILE, TUNNEL_LOG) if preserve_tunnel else (TOKEN_FILE, TUNNEL_FILE, TUNNEL_LOG)
    for path in paths:
        try:
            path.unlink()
        except FileNotFoundError:
            pass
        except OSError as exc:
            emit(f"[!] {path.name} 를 지우지 못했습니다: {exc}")


def wait_until(
    predicate: Callable[[], bool],
    seconds: float,
    processes: Tuple[Optional[subprocess.Popen], ...] = (),
) -> bool:
    """predicate 가 참이 될 때까지 기다린다. 감시 중인 프로세스가 죽으면 바로 포기."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if predicate():
            return True
        for proc in processes:
            if proc is not None and proc.poll() is not None:
                return predicate()
        time.sleep(POLL_SECONDS)
    return predicate()


def cloudflared_hint() -> str:
    """cloudflared 수동 설치 한 줄 안내."""
    if IS_WINDOWS:
        return "winget install -e --id Cloudflare.cloudflared"
    return "brew install cloudflared"


def find_cloudflared() -> Optional[str]:
    """PATH 와 윈도우 WinGet/기본 설치 경로에서 cloudflared 실행 파일을 찾는다."""
    found = shutil.which("cloudflared")
    if found:
        return found
    candidates = []
    if IS_WINDOWS:
        local = os.environ.get("LOCALAPPDATA", "")
        program_files = os.environ.get("ProgramFiles", r"C:\Program Files")
        program_files_x86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
        if local:
            candidates.append(Path(local) / "Microsoft" / "WinGet" / "Links" / "cloudflared.exe")
        candidates.append(Path(program_files) / "cloudflared" / "cloudflared.exe")
        candidates.append(Path(program_files_x86) / "cloudflared" / "cloudflared.exe")
        candidates.append(Path(r"C:\cloudflared\cloudflared.exe"))
    else:
        candidates.append(Path("/opt/homebrew/bin/cloudflared"))
        candidates.append(Path("/usr/local/bin/cloudflared"))
    for candidate in candidates:
        try:
            if candidate.is_file():
                return str(candidate)
        except OSError:
            continue
    return None


def install_cloudflared() -> Optional[str]:
    """윈도우에서 winget 으로 cloudflared 설치를 시도한다(실패해도 런처는 계속)."""
    if not IS_WINDOWS:
        return None
    winget = shutil.which("winget") or shutil.which("winget.exe")
    if not winget:
        emit("    winget 이 없어 자동 설치를 건너뜁니다.")
        return None
    cmd = [
        winget,
        "install",
        "-e",
        "--id",
        "Cloudflare.cloudflared",
        "--accept-package-agreements",
        "--accept-source-agreements",
        "--disable-interactivity",
    ]
    emit("    " + " ".join(cmd[1:]))
    try:
        subprocess.run(cmd, check=False, timeout=300)
    except (OSError, subprocess.SubprocessError) as exc:
        emit(f"    자동 설치 실패: {exc}")
    found = find_cloudflared()
    if found:
        return found
    # WinGet Links 가 새 PATH 에만 있을 수 있으니 한 번 더 명시 경로 확인
    local = os.environ.get("LOCALAPPDATA", "")
    if local:
        candidate = Path(local) / "Microsoft" / "WinGet" / "Links" / "cloudflared.exe"
        try:
            if candidate.is_file():
                return str(candidate)
        except OSError:
            pass
    return None


# --------------------------------------------------------------------- ngrok 고정 도메인


def normalize_ngrok_domain(raw: str) -> str:
    """`https://xxx.ngrok-free.app/` 처럼 통째로 붙여넣어도 호스트만 남긴다.

    형식이 호스트 이름이 아니면 빈 문자열(설정이 깨진 것으로 보고 무시한다).
    """
    text = str(raw or "").strip().lower()
    if not text:
        return ""
    if "://" in text:
        text = text.split("://", 1)[1]
    text = text.split("/", 1)[0].split("?", 1)[0]
    if "@" in text:
        text = text.rsplit("@", 1)[1]
    if ":" in text:  # 포트는 ngrok 도메인이 아니다
        text = text.split(":", 1)[0]
    if len(text) > 253 or not NGROK_DOMAIN_RE.match(text):
        return ""
    return text


def load_ngrok_config(root: Optional[Path] = None) -> dict:
    """ngrok 고정 도메인 설정을 읽는다.

    우선순위: 환경변수(`NGROK_DOMAIN`·`NGROK_AUTHTOKEN`) > 저장소 루트의 `.office_ngrok.json`.
    돌려주는 값: {"domain": str, "authtoken": str, "source": "env"|"file"|"", "path": str}
    파일이 없거나 깨져 있어도 예외 없이 빈 설정을 돌려준다(런처 기동을 막지 않는다).
    """
    path = (Path(root) / NGROK_CONFIG_NAME) if root is not None else NGROK_CONFIG_FILE
    domain = ""
    authtoken = ""
    source = ""
    try:
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
            if isinstance(data, dict):
                domain = normalize_ngrok_domain(data.get("domain") or "")
                token = data.get("authtoken")
                authtoken = token.strip() if isinstance(token, str) else ""
                if domain:
                    source = "file"
    except (OSError, ValueError):
        domain, authtoken, source = "", "", ""

    if source == "file":
        try:  # authtoken 이 든 파일이다 — 손으로 만들었어도 0600 으로 조인다
            restrict_to_owner(path)
        except OSError:
            pass

    env_domain = normalize_ngrok_domain(os.environ.get("NGROK_DOMAIN", ""))
    if env_domain:
        domain, source = env_domain, "env"
    env_token = (os.environ.get("NGROK_AUTHTOKEN") or "").strip()
    if env_token:
        authtoken = env_token
    return {"domain": domain, "authtoken": authtoken, "source": source, "path": str(path)}


def ngrok_hint() -> str:
    """ngrok 수동 설치 한 줄 안내."""
    if IS_WINDOWS:
        return "winget install -e --id ngrok.ngrok"
    return "brew install ngrok/ngrok/ngrok   (또는 https://ngrok.com/download)"


def find_ngrok() -> Optional[str]:
    """PATH 와 윈도우 WinGet/기본 설치 경로에서 ngrok 실행 파일을 찾는다."""
    found = shutil.which("ngrok")
    if found:
        return found
    candidates = []
    if IS_WINDOWS:
        local = os.environ.get("LOCALAPPDATA", "")
        program_files = os.environ.get("ProgramFiles", r"C:\Program Files")
        if local:
            candidates.append(Path(local) / "Microsoft" / "WinGet" / "Links" / "ngrok.exe")
        candidates.append(Path(program_files) / "ngrok" / "ngrok.exe")
        candidates.append(Path(r"C:\ngrok\ngrok.exe"))
    else:
        candidates.append(Path("/opt/homebrew/bin/ngrok"))
        candidates.append(Path("/usr/local/bin/ngrok"))
    for candidate in candidates:
        try:
            if candidate.is_file():
                return str(candidate)
        except OSError:
            continue
    return None


def apply_ngrok_authtoken(ngrok: str, authtoken: str, timeout: float = 15.0) -> bool:
    """`ngrok config add-authtoken <token>` — 토큰은 화면에 찍지 않는다."""
    token = str(authtoken or "").strip()
    if not token:
        return False
    try:
        proc = subprocess.run(  # noqa: S603
            [ngrok, "config", "add-authtoken", token],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=timeout,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        emit(f"    ngrok authtoken 등록 실패: {exc}")
        return False
    return proc.returncode == 0


def ngrok_command(ngrok: str, domain: str, port: int) -> list:
    """ngrok v3 고정 도메인 실행 인자.

    `--url=https://<도메인>` 은 v3.5+, `--domain=<도메인>` 은 그 이전 표기다(지금은 deprecated).
    주소를 먼저, 플래그를 뒤에 두는 ngrok 문서 표기를 따른다.
    포트만 주면 `localhost` 가 ::1 로 풀려 502 가 날 수 있어 127.0.0.1 을 명시한다.
    """
    return [ngrok, "http", f"127.0.0.1:{port}", f"--url=https://{domain}", "--log=stdout"]


# ------------------------------------------------------------- 고아 ngrok 정리
#
# 안전 규칙(P3-S13):
#   ① 이 브리지 포트(기본 8765)를 대상으로 하는 ngrok 만 후보다. 다른 포트·tailscale·cloudflared·
#      파이썬 서버는 후보조차 아니다.
#   ② 우리가 띄운 ngrok(keep_pids)과 살아 있는 브리지 소유(부모가 살아 있는 런처/페일오버)는 제외.
#   ③ 8770 관련(protected_pids)과 그 자식은 절대 제외.
#   ④ 조회·종료가 실패해도 기동을 막지 않는다(조용히 로그 한 줄).

_NGROK_OWNER_RE = re.compile(r"launch_office\.py|office_tunnel_failover\.py|pc_office_server\.py")
_NGROK_NAME_RE = re.compile(r"^ngrok(?:\.exe)?$", re.IGNORECASE)


def _ngrok_targets_port(cmd: str, port: int) -> bool:
    """`ngrok http 8765` · `127.0.0.1:8765` · `localhost:8765` · `http://[::1]:8765` 를 모두 잡는다."""
    target = re.compile(
        r"(?:https?://)?(?:(?:127\.0\.0\.1|localhost|\[::1\]):)?" + str(int(port)) + r"/?")
    return any(target.fullmatch(token.strip("\"'")) for token in str(cmd or "").split())


def orphan_ngrok_pids(rows, port: int, *, keep_pids=(), protected_pids=()) -> list:
    """프로세스 목록(rows: {pid, ppid, name, cmd})에서 정리할 고아 ngrok pid 를 고른다(순수 함수)."""
    by_pid = {}
    for row in rows or ():
        try:
            by_pid[int(row["pid"])] = row
        except (KeyError, TypeError, ValueError):
            continue
    keep = {int(p) for p in keep_pids}
    protected = {int(p) for p in protected_pids}
    orphans = []
    for pid, row in by_pid.items():
        if not _NGROK_NAME_RE.match(str(row.get("name") or "")):
            continue
        if not _ngrok_targets_port(row.get("cmd"), port):
            continue
        try:
            ppid = int(row.get("ppid") or 0)
        except (TypeError, ValueError):
            ppid = 0
        if pid in keep or pid in protected or ppid in protected:
            continue
        parent = by_pid.get(ppid)
        # shortcut: 부모 pid 재사용은 시각으로 가리지 않는다 — 오판해도 '안 죽이는' 쪽이라 안전하다.
        if parent and ppid not in keep and _NGROK_OWNER_RE.search(str(parent.get("cmd") or "")):
            continue  # 살아 있는 다른 브리지 소유
        orphans.append(pid)
    return sorted(orphans)


def _list_process_rows() -> list:
    """(pid, ppid, name, cmd) 목록. 실패하면 예외 — 호출자가 삼킨다."""
    if os.name == "nt":
        script = ("Get-CimInstance Win32_Process | Select-Object ProcessId,ParentProcessId,Name,CommandLine"
                  " | ConvertTo-Json -Compress")
        out = subprocess.run(  # noqa: S603,S607
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True, timeout=10, check=True, stdin=subprocess.DEVNULL).stdout
        data = json.loads(out.decode("utf-8", errors="replace") or "[]")
        return [{"pid": r.get("ProcessId"), "ppid": r.get("ParentProcessId"),
                 "name": r.get("Name"), "cmd": r.get("CommandLine")}
                for r in (data if isinstance(data, list) else [data])]
    out = subprocess.run(["ps", "-eo", "pid=,ppid=,comm=,args="],  # noqa: S603,S607
                         capture_output=True, timeout=10, check=True, stdin=subprocess.DEVNULL).stdout
    rows = []
    for line in out.decode("utf-8", errors="replace").splitlines():
        parts = line.split(None, 3)
        if len(parts) >= 3:
            rows.append({"pid": parts[0], "ppid": parts[1], "name": os.path.basename(parts[2]),
                         "cmd": parts[3] if len(parts) > 3 else parts[2]})
    return rows


def _kill_pid(pid: int) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],  # noqa: S603,S607
                       capture_output=True, timeout=10, check=False, stdin=subprocess.DEVNULL)
    else:
        os.kill(pid, signal.SIGTERM)


def cleanup_orphan_ngrok(port: int, *, keep_pids=(), protected_pids=(),
                         list_rows: Optional[Callable[[], list]] = None,
                         kill: Optional[Callable[[int], None]] = None) -> list:
    """ngrok 기동 직전, 이 포트를 잡고 남은 고아 ngrok 을 정리한다. 실패해도 기동을 막지 않는다."""
    killed = []
    try:
        pids = orphan_ngrok_pids((list_rows or _list_process_rows)(), port,
                                 keep_pids=keep_pids, protected_pids=protected_pids)
    except Exception as exc:  # noqa: BLE001 — 규칙 ④
        emit(f"      고아 ngrok 조회 생략: {exc}")
        return killed
    for pid in pids:
        try:
            (kill or _kill_pid)(pid)
            killed.append(pid)
        except Exception as exc:  # noqa: BLE001 — 규칙 ④
            emit(f"      고아 ngrok 종료 실패 pid={pid}: {exc}")
    if killed:
        emit(f"      고아 ngrok 정리 pid={','.join(map(str, killed))} (포트 {port})")
    return killed


# --------------------------------------------------------------------- 터널 공통


def _tunnel_popen(cmd: list, log_path: Path, env: Optional[dict] = None) -> Optional[subprocess.Popen]:
    """터널 프로세스를 띄우고 출력을 로그 파일로 보낸다(실패하면 None)."""
    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    try:
        log_handle = log_path.open("wb")
    except OSError as exc:
        emit(f"[!] 터널 로그 파일을 열지 못했습니다: {exc}")
        return None
    try:
        return subprocess.Popen(  # noqa: S603
            cmd,
            cwd=str(REPO_ROOT),
            stdin=subprocess.DEVNULL,
            stdout=log_handle,
            stderr=subprocess.STDOUT,
            env=env,
            **child_popen_kwargs(),
        )
    except OSError as exc:
        emit(f"[!] 터널 실행 실패: {exc}")
        return None
    finally:
        log_handle.close()


def _read_log(log_path: Path) -> str:
    try:
        return log_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _wait_for_log(proc: Optional[subprocess.Popen], log_path: Path,
                  pattern: "re.Pattern[str]", seconds: float) -> bool:
    """로그에 pattern 이 나타날 때까지 기다린다. 프로세스가 죽으면 바로 포기."""
    def check() -> bool:
        return pattern.search(_read_log(log_path)) is not None

    return wait_until(check, seconds, (proc,))


def _publish_tunnel(url: str, provider: str, ngrok_domain: Optional[str]) -> None:
    """Keep both the optional publisher import and all I/O off the launch path."""
    try:
        if __package__:
            from . import tunnel_state
        else:
            import tunnel_state
        if ngrok_domain is None:
            ngrok_domain = load_ngrok_config().get("domain", "")
        domain = normalize_ngrok_domain(ngrok_domain)
        ngrok_url = f"https://{domain}" if domain else ""
        if TAILSCALE_URL_RE.fullmatch(url):
            expected = "tailscale"
        elif (domain and url == ngrok_url) or NGROK_URL_RE.fullmatch(url):
            expected = "ngrok"
        elif TUNNEL_URL_RE.fullmatch(url):
            expected = "cloudflared"
        elif SSH_FALLBACK_URL_RE.fullmatch(url):
            expected = "ssh"
        else:
            return
        if not provider or provider == expected:
            tunnel_state.publish(url, provider or expected, ngrok_url=ngrok_url)
    except Exception:
        # The watchdog retries from the address file on its next tick.
        pass


def write_tunnel_file(url: str, path: Optional[Path] = None, *,
                      provider: str = "", ngrok_domain: Optional[str] = None) -> None:
    """공개 주소를 `.office_bridge.tunnel` 에 적는다(서버·뭉치가 읽는 곳)."""
    target = Path(path or TUNNEL_FILE)
    try:
        url = url.rstrip("/")
        target.write_text(url + "\n", encoding="utf-8")
    except OSError as exc:
        emit(f"[!] 터널 주소를 파일에 쓰지 못했습니다: {exc}")
        return
    try:
        # Custom paths belong to isolated helpers and tests, never the public route.
        if target.absolute() != REPO_ROOT / ".office_bridge.tunnel":
            return
        threading.Thread(target=_publish_tunnel, args=(url, provider, ngrok_domain),
                         name="office-tunnel-publish", daemon=True).start()
    except Exception:
        pass


def start_ngrok_tunnel(ngrok: str, domain: str, port: int, authtoken: str = "",
                       log_path: Optional[Path] = None) -> Tuple[Optional[subprocess.Popen], Optional[str], str]:
    """ngrok 고정 도메인 터널을 열고 (프로세스, 주소, 실패사유)를 돌려준다.

    실패사유: ""(성공) · bad_domain · exec_failed · exited · timeout
    """
    clean = normalize_ngrok_domain(domain)
    if not clean:
        return None, None, "bad_domain"
    log_path = Path(log_path or TUNNEL_LOG)
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    if authtoken:
        env["NGROK_AUTHTOKEN"] = str(authtoken)  # config 등록이 막혀도 이 값으로 동작
    proc = _tunnel_popen(ngrok_command(ngrok, clean, port), log_path, env=env)
    if proc is None:
        return None, None, "exec_failed"
    url = f"https://{clean}"
    pattern = re.compile(r"https://" + re.escape(clean))
    if _wait_for_log(proc, log_path, pattern, NGROK_WAIT_SECONDS):
        return proc, url, ""
    if NGROK_URL_RE.search(_read_log(log_path)):
        # 고정 도메인이 이 계정에 없거나 이미 쓰이고 있으면 ngrok 이 다른 주소를 준다
        return proc, None, "wrong_url"
    if proc.poll() is not None:
        return proc, None, "exited"
    return proc, None, "timeout"


def cloudflared_command(cloudflared: str, port: int) -> list:
    """quick tunnel 실행 인자 — 서버가 127.0.0.1 에 바인딩하므로 그대로 지정한다."""
    return [cloudflared, "tunnel", "--url", f"http://127.0.0.1:{port}", "--no-autoupdate"]


def start_cloudflared_tunnel(cloudflared: str, port: int, log_path: Optional[Path] = None,
                             wait_seconds: Optional[float] = None
                             ) -> Tuple[Optional[subprocess.Popen], Optional[str], str]:
    """cloudflared quick tunnel. 실패사유: "" · invalid_uuid · exec_failed · exited · timeout"""
    log_path = Path(log_path or TUNNEL_LOG)
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    proc = _tunnel_popen(cloudflared_command(cloudflared, port), log_path, env=env)
    if proc is None:
        return None, None, "exec_failed"
    seconds = TUNNEL_WAIT_SECONDS if wait_seconds is None else wait_seconds
    if _wait_for_log(proc, log_path, TUNNEL_URL_RE, seconds):
        match = TUNNEL_URL_RE.search(_read_log(log_path))
        if match:
            return proc, match.group(0), ""
    text = _read_log(log_path)
    if CLOUDFLARED_UUID_MARKER in text:
        return proc, None, "invalid_uuid"
    if proc.poll() is not None:
        return proc, None, "exited"
    return proc, None, "timeout"


def start_tunnel(cloudflared: str, port: int) -> Tuple[subprocess.Popen, Optional[str]]:
    """(호환용) cloudflared 터널만 연다 — 예전 이름으로 부르는 곳을 위해 남겨 둔다."""
    proc, url, _reason = start_cloudflared_tunnel(cloudflared, port)
    if url:
        write_tunnel_file(url, provider="cloudflared")
    return proc, url  # type: ignore[return-value]


def ssh_tunnel_command(ssh_path: str, port: int) -> list:
    """localhost.run 폴백 명령.

    `-R 80:127.0.0.1:<port>` — `localhost:<port>` 로 넘기면 원격이 IPv6 ::1 로 붙어 502 가 난다.
    BatchMode=yes 로 비밀번호/패스프레이즈 입력 대기 없이 바로 실패하게 한다.
    """
    return [
        ssh_path,
        "-o", "StrictHostKeyChecking=no",
        "-o", "ServerAliveInterval=30",
        "-o", "ConnectTimeout=15",
        "-o", "BatchMode=yes",
        "-R", f"80:127.0.0.1:{port}",
        "nokey@localhost.run",
    ]


def start_ssh_tunnel(port: int, ssh_path: Optional[str] = None, log_path: Optional[Path] = None,
                     wait_seconds: Optional[float] = None
                     ) -> Tuple[Optional[subprocess.Popen], Optional[str], str]:
    """localhost.run 무료 터널. 실패사유: "" · no_ssh · exec_failed · exited · timeout"""
    ssh_path = ssh_path or shutil.which("ssh") or shutil.which("ssh.exe")
    if not ssh_path:
        return None, None, "no_ssh"
    log_path = Path(log_path or TUNNEL_LOG)
    proc = _tunnel_popen(ssh_tunnel_command(ssh_path, port), log_path)
    if proc is None:
        return None, None, "exec_failed"
    seconds = SSH_WAIT_SECONDS if wait_seconds is None else wait_seconds
    if _wait_for_log(proc, log_path, SSH_FALLBACK_URL_RE, seconds):
        match = SSH_FALLBACK_URL_RE.search(_read_log(log_path))
        if match:
            return proc, match.group(0), ""
    if proc.poll() is not None:
        return proc, None, "exited"
    return proc, None, "timeout"


def find_tailscale() -> Optional[str]:
    """PATH 와 OS 기본 설치 경로에서 tailscale 실행 파일을 찾는다(공용 탐지 헬퍼 위임)."""
    try:
        if __package__:
            from .office_tunnel_failover import find_tailscale as _find_tailscale
        else:
            from office_tunnel_failover import find_tailscale as _find_tailscale
        return _find_tailscale()
    except Exception:  # noqa: BLE001 - tailscale 탐지 실패가 런처를 막으면 안 된다
        return None


def find_tailscale_funnel(port: int) -> str:
    """이미 켜져 있는 Tailscale Funnel 주소(이 브리지로 닿을 때만) 또는 "".

    탐지·확인만 한다 — funnel 을 켜거나 끄지 않는다. Funnel 은 기본 포트로만 연결돼 있다.
    """
    if port != DEFAULT_PORT:
        return ""
    try:
        if __package__:
            from .office_tunnel_failover import health, tailscale_url
        else:
            from office_tunnel_failover import health, tailscale_url
        url = tailscale_url()
        return url if url and health(url) == "ok" else ""
    except Exception:  # noqa: BLE001 - tailscale 이 없어도 런처는 다음 순위로 간다
        return ""


def open_tunnel(port: int, config: Optional[dict] = None, log_path: Optional[Path] = None,
                tunnel_file: Optional[Path] = None) -> dict:
    """터널을 Tailscale Funnel → ngrok(고정) → cloudflared → ssh(localhost.run) 순서로 시도한다.

    돌려주는 값: {"proc": Popen|None, "url": str|None,
                 "method": "tailscale"|"ngrok"|"cloudflared"|"ssh"|"",
                 "state": "ok"|"failed", "reason": str, "detail": str}
    `tailscale` 은 이미 열려 있는 Funnel 을 채택만 한다(proc 없음).
    `ngrok` 은 고정 도메인이 설정돼 있을 때만, 그리고 설치돼 있을 때만 쓴다.
    """
    log_path = Path(log_path or TUNNEL_LOG)
    tunnel_file = Path(tunnel_file or TUNNEL_FILE)
    config = load_ngrok_config() if config is None else dict(config)
    domain = normalize_ngrok_domain(config.get("domain") or "")
    authtoken = str(config.get("authtoken") or "")

    def done(proc: Optional[subprocess.Popen], url: str, method: str) -> dict:
        write_tunnel_file(url, tunnel_file, provider=method, ngrok_domain=domain)
        emit(f"      터널 OK - {url}")
        return {"proc": proc, "url": url, "method": method, "state": "ok", "reason": "", "detail": ""}

    # 1) Tailscale Funnel (이미 열려 있고 이 브리지로 닿을 때)
    funnel = find_tailscale_funnel(port)
    if funnel:
        emit("[3/4] Tailscale Funnel OK - 1순위 고정 주소를 씁니다.")
        return done(None, funnel, "tailscale")

    # 2) ngrok 무료 고정 도메인 (설정이 있을 때)
    if domain:
        ngrok = find_ngrok()
        if not ngrok:
            emit(f"[3/4] ngrok 이 없어 고정 주소를 못 씁니다. 한 번만 설치하세요: {ngrok_hint()}")
        else:
            if authtoken:
                apply_ngrok_authtoken(ngrok, authtoken)
            emit(f"[3/4] ngrok OK - 고정 도메인 터널을 여는 중... ({domain})")
            # 페일오버 관리 중인 터널(부모가 이미 끝난 정상 ngrok)은 건드리지 않는다.
            if not (REPO_ROOT / ".office_bridge.failover.json").exists():
                cleanup_orphan_ngrok(port)
            proc, url, reason = start_ngrok_tunnel(ngrok, domain, port, authtoken, log_path)
            if url:
                return done(proc, url, "ngrok")
            emit(f"[!] ngrok 터널을 열지 못했습니다({reason}). 로그:")
            show_file(log_path, tail_lines=15)
            stop_process(proc)
            if reason == "wrong_url":
                emit("    ngrok 이 다른 주소를 줬습니다 — 그 도메인이 이 계정에 있는지 확인하세요: ngrok domains")
            elif reason in ("exited", "timeout"):
                emit("    authtoken·도메인이 맞는지 확인하세요: ngrok config check")
    else:
        emit("[3/4] ngrok 고정 도메인 설정 없음(.office_ngrok.json / NGROK_DOMAIN)")

    # 3) cloudflared quick tunnel (비상 백업)
    cloudflared = find_cloudflared()
    if cloudflared:
        emit("[3/4] cloudflared OK - 터널을 여는 중...")
    else:
        emit("[3/4] cloudflared 가 없습니다. 자동 설치를 시도합니다.")
        cloudflared = install_cloudflared()
    if cloudflared:
        proc, url, reason = start_cloudflared_tunnel(cloudflared, port, log_path)
        if url:
            return done(proc, url, "cloudflared")
        if reason == "invalid_uuid":
            emit("[!] cloudflared 가 만료된 설정으로 실패했습니다 (invalid UUID length: 0)")
        else:
            emit(f"[!] cloudflared 가 주소를 주지 못했습니다({reason}). 로그:")
        show_file(log_path, tail_lines=15)
        stop_process(proc)
    else:
        emit("[!] cloudflared 자동 설치가 안 됐습니다. 한 줄만 직접 실행해 주세요:")
        emit(f"      {cloudflared_hint()}")

    # 4) ssh -R 폴백 (localhost.run)
    emit("[3/4] ssh -R 폴백을 시도합니다 (localhost.run)...")
    proc, url, reason = start_ssh_tunnel(port, log_path=log_path)
    if url:
        return done(proc, url, "ssh")
    emit(f"[!] ssh 폴백도 실패했습니다({reason}). 로그:")
    show_file(log_path, tail_lines=15)
    stop_process(proc)
    return {"proc": None, "url": None, "method": "", "state": "failed", "reason": reason,
            "detail": "터널을 열지 못했습니다. PC 안에서는 http://localhost:%d/ 로 쓸 수 있습니다." % port}


def git_run(args: list, timeout: float) -> Tuple[int, str, str]:
    """정해진 git 인자만 짧게 실행한다(임의 셸 명령 금지).

    office_proc.run_capture 가
      · 출력을 파이프가 아니라 임시 파일로 받고(손자 프로세스가 파이프를 물고 있어도 안 멈춤),
      · 타임아웃이면 프로세스 트리를 강제 종료하며,
      · 자격 증명 창이 뜨지 않게 대화형 프롬프트를 꺼 둔다.
    2026-12-09 수정 전에는 subprocess.run(capture_output=True, timeout) 이라 Windows 에서
    git 손자 프로세스가 파이프를 잡고 있으면 타임아웃이 무시되고 `[0/4] 자동 업데이트 확인 중...`
    에서 영원히 멈췄다.
    """
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GCM_INTERACTIVE"] = "never"
    env["GCM_GUI_PROMPT"] = "0"
    return run_capture(["git", *args], cwd=REPO_ROOT, timeout=timeout, env=env)


def auto_update(enabled: bool = True) -> str:
    """서버를 켜기 전에 `git pull --ff-only` 로 저장소를 최신으로 맞춘다.

    돌려주는 값: updated / up_to_date / dirty / skipped / failed
    · .git 이 없는 폴더(압축만 풀어 쓴 경우)에서는 조용히 넘어간다.
    · 로컬 수정이 있으면 절대 덮어쓰지 않고 건너뛴다.
    · 어떤 경우에도 예외를 밖으로 던지지 않는다(기동이 막히면 안 된다).
    """
    if not enabled:
        emit("[0/4] 자동 업데이트 끔 (--no-update)")
        return "skipped"
    if not (REPO_ROOT / ".git").exists():
        emit("[0/4] git 저장소가 아니라 자동 업데이트를 건너뜁니다.")
        return "skipped"

    emit("[0/4] 자동 업데이트 확인 중...")
    # -uno: 추적 중인 파일의 변경만 본다. 회의록(untracked)은 pull 을 막지 않는다.
    code, out, err = git_run(["status", "--porcelain", "-uno"], STATUS_TIMEOUT_SECONDS)
    if code == PROC_TIMEOUT_CODE:
        emit(f"[update] git status 가 {int(STATUS_TIMEOUT_SECONDS)}초 안에 응답하지 않아 건너뜁니다 — 이 버전 그대로 시작합니다.")
        return "failed"
    if code != 0:
        emit(f"[update] git status 를 읽지 못했습니다 — 그대로 시작합니다. ({(err or '').strip()[:160]})")
        return "failed"
    if out.strip():
        changed = len([ln for ln in out.splitlines() if ln.strip()])
        emit(f"[update] 로컬 변경사항이 있어 자동 pull 을 건너뜁니다 (변경 {changed}개).")
        emit("         직접 커밋하거나 `git stash` 한 뒤 다시 실행하면 최신으로 받습니다.")
        return "dirty"

    before_code, before_out, _ = git_run(["rev-parse", "--short", "HEAD"], STATUS_TIMEOUT_SECONDS)
    before = before_out.strip() if before_code == 0 else ""

    code, out, err = git_run(["pull", "--ff-only"], UPDATE_TIMEOUT_SECONDS)
    if code == PROC_TIMEOUT_CODE:
        emit(f"[update] git pull 이 {int(UPDATE_TIMEOUT_SECONDS)}초 안에 끝나지 않아 중단했습니다 — 이 버전 그대로 시작합니다.")
        emit("         (자격 증명 창이나 네트워크를 확인해 주세요. 멈춘 git 프로세스는 종료했습니다)")
        return "failed"
    if code != 0:
        detail = (err or out or "").strip().splitlines()
        emit("[update] 자동 pull 실패 — 이 버전 그대로 시작합니다.")
        for line in detail[-3:]:
            emit("         " + line[:200])
        emit("         (네트워크가 없거나 원격과 이력이 갈라졌을 수 있습니다)")
        return "failed"

    after_code, after_out, _ = git_run(["rev-parse", "--short", "HEAD"], STATUS_TIMEOUT_SECONDS)
    after = after_out.strip() if after_code == 0 else ""
    if before and after and before != after:
        emit(f"[update] 최신으로 업데이트됨  {before} → {after}")
        return "updated"
    emit("[update] 이미 최신입니다.")
    return "up_to_date"


def child_popen_kwargs() -> dict:
    """자식 프로세스를 우리 콘솔 신호로부터 떼어 놓는다."""
    if IS_WINDOWS:
        flags = 0
        flags |= getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        return {"creationflags": flags}
    return {"start_new_session": True}


def read_token() -> str:
    try:
        return TOKEN_FILE.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""


# --------------------------------------------------------------------- 종료


def cleanup_everything(
    tunnel_proc: Optional[subprocess.Popen],
    server_proc: Optional[subprocess.Popen],
    token: str,
    tunnel_url: Optional[str],
    proxy_proc: Optional[subprocess.Popen] = None,
) -> None:
    """터널·서버·대리 워커를 끄고 내가 만든 토큰/터널 파일만 지운다(여러 번 불러도 한 번만)."""
    global _CLEANED
    with _CLEANUP_LOCK:
        if _CLEANED:
            return
        _CLEANED = True
    stop_process(tunnel_proc)
    stop_process(proxy_proc)
    stop_process(server_proc)
    remove_own_token_file(token)
    remove_own_tunnel_file(tunnel_url)


def install_close_handler(callback: Callable[[], None]) -> bool:
    """윈도우에서 창을 X 로 닫아도 자식(서버·터널)을 정리하도록 콘솔 핸들러를 건다.

    CTRL_CLOSE(2) · LOGOFF(5) · SHUTDOWN(6) 때 callback 을 부른다. 실패하면 조용히 넘어가고
    (그 경우 다음 실행이 남은 파일을 정리한다) 런처 동작에는 영향이 없다.
    """
    global _CLOSE_HANDLER_REF
    if not IS_WINDOWS:
        return False
    try:
        import ctypes
        from ctypes import wintypes

        prototype = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)

        def _on_event(event: int) -> bool:
            if event in (2, 5, 6):
                try:
                    callback()
                except Exception:  # noqa: BLE001  (콘솔이 죽는 중에는 조용히)
                    pass
                return True
            return False

        handler = prototype(_on_event)
        if not ctypes.windll.kernel32.SetConsoleCtrlHandler(handler, True):
            return False
        _CLOSE_HANDLER_REF = handler  # 콜백이 GC 되지 않게 붙잡아 둔다
        return True
    except Exception:  # noqa: BLE001
        return False


# --------------------------------------------------------------------- 실행


def start_server(port: int) -> subprocess.Popen:
    """pc_office_server.py 를 백그라운드로 띄우고 출력은 로그 파일로 보낸다."""
    log_handle = SERVER_LOG.open("wb")
    env = dict(os.environ)
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    cmd = [sys.executable, str(SERVER_SCRIPT), "--port", str(port)]
    try:
        return subprocess.Popen(  # noqa: S603
            cmd,
            cwd=str(REPO_ROOT),
            stdin=subprocess.DEVNULL,
            stdout=log_handle,
            stderr=subprocess.STDOUT,
            env=env,
            **child_popen_kwargs(),
        )
    finally:
        log_handle.close()


def start_proxy_worker() -> Optional[subprocess.Popen]:
    """대리 초안 워커를 백그라운드로 띄운다.

    릴레이 설정(.office_desk_relay.json)이 없으면 워커는 스스로 "꺼 둠"을 남기고 끝난다.
    브리지·터널이 죽어도 이 프로세스는 시트만 보므로 계속 돈다(터널과 독립).
    """
    if not PROXY_SCRIPT.is_file():
        return None
    log_handle = PROXY_LOG.open("ab")
    env = dict(os.environ)
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    cmd = [sys.executable, str(PROXY_SCRIPT), "--quiet", "--log-file", ""]
    try:
        return subprocess.Popen(  # noqa: S603
            cmd,
            cwd=str(REPO_ROOT),
            stdin=subprocess.DEVNULL,
            stdout=log_handle,
            stderr=subprocess.STDOUT,
            env=env,
            **child_popen_kwargs(),
        )
    finally:
        log_handle.close()


def stop_process(proc: Optional[subprocess.Popen]) -> None:
    """프로세스(와 그 자식들)를 정리한다."""
    if proc is None:
        return
    if proc.poll() is not None:
        return
    if IS_WINDOWS:
        try:
            subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=15,
            )
        except (OSError, subprocess.SubprocessError):
            pass
    try:
        proc.terminate()
    except OSError:
        pass
    try:
        proc.wait(timeout=5)
        return
    except (subprocess.TimeoutExpired, OSError):
        pass
    try:
        proc.kill()
    except OSError:
        pass


def open_dashboard(port: int) -> None:
    def _open() -> None:
        try:
            webbrowser.open(f"http://localhost:{port}/")
        except Exception:  # noqa: BLE001
            pass

    try:
        _open()
    except Exception:  # noqa: BLE001
        pass


def print_banner(port: int, tunnel_url: Optional[str], tunnel_state: str,
                 tunnel_method: str = "", proxy_state: str = "off") -> None:
    """tunnel_state: ok / failed / off · tunnel_method: tailscale / ngrok / cloudflared / ssh ·
    proxy_state: on / off / unset"""
    emit()
    emit(LINE)
    emit("   뭉치 PC 협업 사무실 준비 완료")
    emit(LINE)
    emit()
    if tunnel_url:
        emit(f"   주소 : {tunnel_url}")
        if tunnel_method:
            emit(f"          ({TUNNEL_METHOD_LABELS.get(tunnel_method, tunnel_method)})")
    elif tunnel_state == "failed":
        emit("   주소 : (터널 없음 - PC 안에서만 사용 가능)")
        emit(f"          {cloudflared_hint()}")
        emit(f"          고정 주소를 쓰려면 ngrok 1회 설정: {ngrok_hint()}")
    else:
        emit("   주소 : (터널 끔 - PC 안에서만 사용 가능)")
    if proxy_state == "on":
        emit("   대리 초안 : 켜짐 — 코덱스 read-only · 10초마다 시트 확인 (「뭉치 대리·초안」)")
    elif proxy_state == "off":
        emit("   대리 초안 : 꺼짐 (--no-proxy)")
    else:
        emit("   대리 초안 : 설정 없음 — PC 오피스 ⚙ 연결 정보에서 릴레이 URL·키 저장")
        emit(f"                 (로그: {PROXY_LOG})")
    emit()
    emit(THIN)
    emit(f"   PC 대시보드 : http://localhost:{port}/")
    emit("   이 창을 닫거나 Ctrl+C 를 누르면 서버와 터널이 꺼집니다.")
    emit(THIN)
    emit()
    emit(f"   서버 로그 : {SERVER_LOG}")
    emit(f"   터널 로그 : {TUNNEL_LOG if tunnel_state != 'off' else '(사용 안 함)'}")
    emit(LINE)
    emit()


def remove_own_token_file(token: str) -> None:
    """내가 만든 토큰일 때만 토큰 파일을 지운다(다른 실행 중인 서버 보호)."""
    try:
        if TOKEN_FILE.is_file() and TOKEN_FILE.read_text(encoding="utf-8", errors="replace").strip() == token:
            TOKEN_FILE.unlink()
    except OSError:
        pass


def remove_own_tunnel_file(url: Optional[str], path: Optional[Path] = None) -> None:
    """내가 받은 터널 주소일 때만 터널 파일을 지운다(죽은 주소가 남지 않게)."""
    if not url:
        return
    target = Path(path or TUNNEL_FILE)
    try:
        if target.is_file() and target.read_text(encoding="utf-8", errors="replace").strip() == url:
            target.unlink()
    except OSError:
        pass


# --------------------------------------------------------------------- 터널만 모드


def _watch_stream_close(stream, stop: threading.Event) -> None:
    """stream(부모 앱의 stdin 파이프)이 닫히면 stop 을 켠다."""
    try:
        reader = getattr(stream, "buffer", stream)
        reader.read()
    except (OSError, ValueError, AttributeError):
        pass
    stop.set()


def run_tunnel_only(port: int, tunnel_file: Optional[Path] = None,
                    log_path: Optional[Path] = None, config: Optional[dict] = None,
                    stdin=None) -> int:
    """서버는 그대로 두고 **터널만** 연다 — Electron 셸이 브리지를 직접 띄웠을 때 쓴다.

    터널을 여는 코드는 원클릭 런처와 같은 `open_tunnel()` 을 그대로 쓴다(Tailscale Funnel →
    ngrok 고정 도메인 → cloudflared → ssh 폴백, authtoken 등록, `.office_bridge.tunnel` 기록까지 동일).

    결과는 기계가 읽기 쉬운 한 줄로 알린다:
      `TUNNEL_OK <주소> <tailscale|ngrok|cloudflared|ssh>` · `TUNNEL_FAILED <사유>`
    부모 앱이 종료되어 stdin 이 닫히면 터널 프로세스를 정리하고 끝난다(앱 종료 시 ngrok 잔존 방지).

    돌려주는 값: 0 = 터널을 열고 정상 종료 · 1 = 터널을 열지 못함
    """
    tunnel_file = Path(tunnel_file or TUNNEL_FILE)
    log_path = Path(log_path or TUNNEL_LOG)
    emit(f"[tunnel-only] 127.0.0.1:{port} 로 터널을 엽니다.")
    from office_tunnel_failover import Manager, NGROK, STATE_FILE, TS, health
    if (port == DEFAULT_PORT and tunnel_file.resolve() == TUNNEL_FILE.resolve()
            and (REPO_ROOT / STATE_FILE).is_file()):
        # This helper attaches to the watchdog-owned route without taking ownership.
        try:
            active = Manager().url_path.read_text(encoding="utf-8").strip()
        except OSError:
            active = ""
        if active and health(active) == "ok":
            method = ("tailscale" if TS.fullmatch(active) else "ngrok" if active == NGROK
                      else "cloudflared")
            emit(f"TUNNEL_OK {active} {method}")
            stream = stdin if stdin is not None else sys.stdin
            if stream is not None:
                _watch_stream_close(stream, threading.Event())
            return 0
        emit("TUNNEL_FAILED watchdog-managed route unavailable")
        return 1
    result = open_tunnel(port, config=config, log_path=log_path, tunnel_file=tunnel_file)
    proc = result.get("proc")
    url = result.get("url") or ""
    method = result.get("method") or ""
    if url:
        emit(f"TUNNEL_OK {url} {method}")
    else:
        emit(f"TUNNEL_FAILED {result.get('reason') or 'unknown'}")
        stop_process(proc)
        remove_own_tunnel_file(url, tunnel_file)
        return 1

    stop = threading.Event()
    stream = stdin if stdin is not None else sys.stdin
    if stream is not None:
        threading.Thread(target=_watch_stream_close, args=(stream, stop),
                         name="office-tunnel-stdin", daemon=True).start()
    # 부모가 SIGTERM/SIGBREAK 로 끊겨도 ngrok 을 남기지 않는다(윈도우는 앱이 taskkill /T 로도 조인다).
    def _raise_interrupt(_signum, _frame):
        raise KeyboardInterrupt

    for _name in ("SIGTERM", "SIGBREAK"):
        _sig = getattr(signal, _name, None)
        if _sig is None:
            continue
        try:
            signal.signal(_sig, _raise_interrupt)
        except (AttributeError, ValueError, OSError):
            pass
    try:
        while not stop.is_set():
            if proc is not None and proc.poll() is not None:
                emit("[tunnel-only] 터널 프로세스가 끝났습니다.")
                break
            time.sleep(POLL_SECONDS)
    except KeyboardInterrupt:
        emit("[tunnel-only] Ctrl+C — 터널을 정리합니다.")
    finally:
        stop_process(proc)
        remove_own_tunnel_file(url, tunnel_file)
    return 0


MIGRATION_NOTICE = "서버 이전 대기 중 — Cutover 전에는 터널/대리 워커를 열지 않습니다"


def migration_gate_active(root: Path) -> bool:
    return (root / "_work" / "migration" / "publish.pending").exists()


def run(port: int, use_tunnel: bool, use_browser: bool, smoke_test: bool,
        auto_update_enabled: bool = True, start_proxy: bool = True) -> int:
    # All launcher ports share token/tunnel files in this checkout.
    lock_path = REPO_ROOT / ".office_bridge.lock"
    with lock_path.open("a+b") as lock:
        try:
            if IS_WINDOWS:
                import msvcrt
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            emit("[!] 이 폴더의 오피스 런처가 이미 실행 중입니다.")
            return 1
        try:
            with socket.socket() as probe:
                if IS_WINDOWS:
                    probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                else:
                    probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                probe.bind(("127.0.0.1", port))
        except OSError as exc:
            emit(f"[!] 포트 {port} 를 사용할 수 없습니다: {exc}")
            return 1
        if migration_gate_active(REPO_ROOT):
            emit(MIGRATION_NOTICE)
            use_tunnel = start_proxy = auto_update_enabled = False
        return _run_office(port, use_tunnel, use_browser, smoke_test, auto_update_enabled,
                           start_proxy=start_proxy)


def _run_office(port: int, use_tunnel: bool, use_browser: bool, smoke_test: bool,
                auto_update_enabled: bool, start_proxy: bool = True) -> int:
    global _CLEANED
    _CLEANED = False
    version_text = f"Python {sys.version.split()[0]}"
    emit()
    emit(LINE)
    emit("   뭉치 PC 협업 사무실 브리지 - 원클릭 세팅")
    emit(f"   런처 v{LAUNCHER_VERSION} · {version_text}")
    emit(LINE)
    emit()

    if sys.version_info < (3, 9):
        emit("[X] Python 3.9 이상이 필요합니다. 지금 버전: " + sys.version.split()[0])
        emit("    https://www.python.org/downloads/ 에서 설치하고")
        emit('    설치 화면에서 "Add Python to PATH" 를 꼭 체크하세요.')
        pause()
        return 1

    if not SERVER_SCRIPT.is_file():
        emit(f"[X] 서버 파일을 찾지 못했습니다: {SERVER_SCRIPT}")
        emit("    압축을 풀 때 scripts 폴더까지 함께 풀렸는지 확인해 주세요.")
        pause()
        return 1

    emit("[1/4] Python 확인 OK")
    from office_tunnel_failover import STATE_FILE as FAILOVER_STATE_FILE
    managed = port == DEFAULT_PORT and (REPO_ROOT / FAILOVER_STATE_FILE).is_file()
    if managed:
        use_tunnel = False
    cleanup_previous(preserve_tunnel=managed)
    auto_update(auto_update_enabled)

    # ---- 서버 ----
    emit(f"[2/4] 브리지 서버를 켜는 중... (포트 {port})")
    server_proc: Optional[subprocess.Popen] = None
    tunnel_proc: Optional[subprocess.Popen] = None
    proxy_proc: Optional[subprocess.Popen] = None
    proxy_started_at = 0.0
    token = ""
    tunnel_url: Optional[str] = None
    proxy_state = "off"
    try:
        server_proc = start_server(port)
        install_close_handler(lambda: cleanup_everything(tunnel_proc, server_proc, token,
                                                         tunnel_url, proxy_proc))
        if not wait_until(lambda: bool(read_token()), SERVER_WAIT_SECONDS, (server_proc,)):
            emit("[X] 서버가 뜨지 않았습니다. 아래 로그를 확인해 주세요.")
            emit(f"    {SERVER_LOG}")
            emit()
            show_file(SERVER_LOG)
            emit()
            emit("    포트가 이미 쓰이고 있다면:  start_office_bridge.bat 8766")
            pause()
            return 1
        token = read_token()
        emit("      서버 준비 완료.")
        emit(f"      대시보드: http://localhost:{port}/")

        # ---- 대리 초안 워커 (피클 데스크) ----
        if start_proxy:
            try:
                import desk_proxy_worker
                relay = desk_proxy_worker.load_config(REPO_ROOT)
            except Exception:  # noqa: BLE001  (설정을 못 읽어도 서버는 뜬다)
                relay = {}
            if relay.get("relay_url") and relay.get("enabled", True) and not relay.get("relay_key"):
                proxy_state = "unset"
                emit("      대리 초안 워커: 릴레이 키 없음 — PC 오피스 ⚙ 연결 정보에서 키 저장")
            elif relay.get("relay_url") and relay.get("enabled", True):
                proxy_proc = start_proxy_worker()
                proxy_started_at = time.time()
                proxy_state = "on" if proxy_proc else "unset"
                emit("      대리 초안 워커: 켜짐 (코덱스 read-only)")
            else:
                proxy_state = "unset"
                emit("      대리 초안 워커: 설정 없음 — PC 오피스 ⚙ 연결 정보에서 릴레이 URL 저장")
        else:
            emit("      대리 초안 워커: 꺼짐 (--no-proxy)")

        # ---- 터널 ----
        tunnel_state = "off"
        tunnel_method = ""
        if use_tunnel:
            result = open_tunnel(port)
            tunnel_proc = result.get("proc")
            tunnel_url = result.get("url")
            tunnel_method = result.get("method", "")
            tunnel_state = "ok" if tunnel_url else "failed"
            if tunnel_state == "failed":
                emit(f"    PC 안에서는 http://localhost:{port}/ 로 쓸 수 있습니다.")
                emit("    다음에 다시 켜면 터널을 새로 시도합니다. (--no-tunnel 로 끕니다)")
        else:
            emit("[3/4] 터널 끔 (--no-tunnel)")

        # ---- 브라우저 ----
        if use_browser:
            emit("[4/4] 대시보드를 브라우저로 엽니다...")
            open_dashboard(port)
            time.sleep(1.0)
        else:
            emit("[4/4] 브라우저 자동 열기 끔 (--no-open)")

        print_banner(port, tunnel_url, tunnel_state, tunnel_method, proxy_state)

        if smoke_test:
            ok = True
            checks = []
            checks.append(("token file exists", TOKEN_FILE.is_file()))
            checks.append(("server process alive", server_proc.poll() is None))
            if tunnel_state == "ok" and tunnel_url:
                checks.append(("tunnel file matches", TUNNEL_FILE.is_file() and TUNNEL_FILE.read_text(encoding="utf-8").strip() == tunnel_url))
            for name, passed in checks:
                emit(f"[smoke] {'OK ' if passed else 'FAIL'}  {name}")
                ok = ok and passed
            emit("[smoke] SMOKE TEST " + ("PASSED" if ok else "FAILED"))
            return 0 if ok else 2

        emit("   창을 닫지 말고 두세요. Ctrl+C 로 종료할 수 있습니다.")
        proxy_restarts = 0
        while True:
            time.sleep(1.0)
            if tunnel_proc is not None and tunnel_proc.poll() is not None:
                remove_own_tunnel_file(tunnel_url)
                tunnel_proc = None
                tunnel_url = None
                emit("[!] 터널이 종료되었습니다. 로컬 오피스는 계속 실행됩니다.")
            # 대리 초안 워커는 조용히 죽어도 아무도 모른다 — 여기서 감시하고 다시 띄운다.
            if proxy_proc is not None and proxy_proc.poll() is not None:
                code = proxy_proc.returncode
                alive_for = time.time() - proxy_started_at
                proxy_proc = None
                if alive_for > 120:
                    proxy_restarts = 0
                proxy_restarts += 1
                delay = min(60, 5 * proxy_restarts)
                emit(f"[!] 대리 초안 워커가 멈췄습니다(코드 {code}, {int(alive_for)}초 생존)"
                     f" — {delay}초 뒤 다시 띄웁니다. (연속 {proxy_restarts}회)")
                time.sleep(delay)
                proxy_proc = start_proxy_worker()
                proxy_started_at = time.time()
                emit("      대리 초안 워커: 재시작" if proxy_proc else "      대리 초안 워커: 재시작 실패")
            if server_proc.poll() is not None:
                emit()
                emit(f"[!] 브리지 서버가 종료되었습니다(코드 {server_proc.returncode}). 로그:")
                show_file(SERVER_LOG)
                pause()
                return 1
    except KeyboardInterrupt:
        emit()
        emit("[stop] Ctrl+C — 브리지 서버와 터널을 종료합니다.")
        return 0
    except Exception as exc:  # noqa: BLE001  (원인을 보여 주고 창을 붙잡아 둔다)
        emit()
        emit(f"[X] 예상치 못한 오류: {exc}")
        import traceback

        traceback.print_exc()
        pause()
        return 1
    finally:
        cleanup_everything(tunnel_proc, server_proc, token, tunnel_url, proxy_proc)
        if not smoke_test:
            emit("종료했습니다. 창을 닫아 주세요.")


def parse_args(argv: Optional[list] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="launch_office.py",
        description="뭉치 PC 협업 사무실 브리지 원클릭 런처 (윈도우 .bat 은 이 파일만 부릅니다)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "예)\n"
            "  python scripts/launch_office.py\n"
            "  python scripts/launch_office.py 8766\n"
            "  python scripts/launch_office.py --no-tunnel --no-open\n"
        ),
    )
    parser.add_argument("port", nargs="?", default=str(DEFAULT_PORT), help=f"포트 번호 (기본 {DEFAULT_PORT})")
    parser.add_argument("--no-tunnel", action="store_true", help="cloudflared 터널을 열지 않는다(PC 안에서만 사용)")
    parser.add_argument("--no-open", action="store_true", help="브라우저를 자동으로 열지 않는다")
    parser.add_argument("--smoke-test", action="store_true", help="개발용: 배너까지 찍고 자동 종료/검사한다")
    parser.add_argument("--no-update", action="store_true",
                        help="시작할 때 git pull --ff-only 자동 업데이트를 하지 않는다")
    parser.add_argument("--no-proxy", action="store_true",
                        help="피클 데스크 대리 초안 워커(코덱스 read-only)를 띄우지 않는다")
    parser.add_argument("--tunnel-only", action="store_true",
                        help="서버는 띄우지 않고 터널만 연다(Electron 셸이 브리지를 직접 띄울 때)")
    parser.add_argument("--tunnel-file", default=str(TUNNEL_FILE),
                        help="터널 공개 주소를 적어 둘 파일(기본 .office_bridge.tunnel)")
    parser.add_argument("--tunnel-log", default=str(TUNNEL_LOG),
                        help="터널 프로세스 로그 파일(기본 .office_bridge_tunnel.log)")
    parser.add_argument("--version", action="version", version=f"%(prog)s {LAUNCHER_VERSION}")
    args = parser.parse_args(argv)

    try:
        port = int(str(args.port).strip())
    except (TypeError, ValueError):
        port = DEFAULT_PORT
    if not (1 <= port <= 65535):
        port = DEFAULT_PORT
    args.port = port
    if os.environ.get("MUNGCHI_OFFICE_SMOKE") == "1":
        args.smoke_test = True
    if os.environ.get("MUNGCHI_NO_UPDATE") == "1":
        args.no_update = True
    return args


def main(argv: Optional[list] = None) -> int:
    setup_console()
    args = parse_args(argv)
    if args.tunnel_only:
        if migration_gate_active(REPO_ROOT):
            emit(MIGRATION_NOTICE)
            return 1
        # 서버는 이미 부모 앱이 띄웠다 — 포트 점유·런처 잠금 검사를 하지 않고 터널만 연다.
        return run_tunnel_only(args.port, tunnel_file=Path(args.tunnel_file),
                               log_path=Path(args.tunnel_log))
    return run(args.port, not args.no_tunnel, not args.no_open, args.smoke_test,
               auto_update_enabled=not args.no_update, start_proxy=not args.no_proxy)


if __name__ == "__main__":
    sys.exit(main())
