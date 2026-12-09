#!/usr/bin/env python3
"""office_proc.py — 자식 프로세스를 '매달리지 않게' 돌리는 공용 실행기.

왜 필요한가 (2026-12-09, `저장소 업데이트 확인 중…` 이 영원히 도는 버그)
  `subprocess.run(..., capture_output=True, timeout=…)` 는 자식의 출력을 **파이프**로 받는다.
  Windows 구현은 타임아웃이 나면 자식을 kill 한 뒤 `communicate()` 로 파이프 EOF 를 **다시**
  기다린다. 그런데 git 이 띄운 손자 프로세스(`git-remote-https`, 자격 증명 관리자 창,
  ssh 등)가 그 파이프 손잡이를 물고 있으면 EOF 가 영영 오지 않아 **타임아웃이 무시되고
  호출이 영원히 멈춘다**. HTTP 핸들러가 응답을 못 보내니 화면의 `⏳ 확인 중…` 도 끝나지 않는다.

  그래서 여기서는
    1) 출력을 파이프가 아니라 **임시 파일**로 받는다 — EOF 를 기다릴 일이 없다.
    2) 타임아웃이면 **프로세스 트리 전체**를 강제 종료한다(Windows `taskkill /F /T`,
       POSIX 프로세스 그룹 SIGTERM → SIGKILL).
  이 두 가지로 git 이 어떻게 멈춰도 호출은 정해진 시간 안에 돌아온다.

의존성: 파이썬 3.9+ 표준 라이브러리만.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

IS_WINDOWS = os.name == "nt"

#: 정해진 시간 안에 끝나지 않아 우리가 강제로 끊은 경우의 반환 코드.
TIMEOUT_CODE = -1
#: 실행 파일을 찾지 못하는 등 애초에 띄우지 못한 경우의 반환 코드.
SPAWN_ERROR_CODE = -2


def _read_tmp(handle) -> str:
    """임시 파일에서 읽은 바이트를 문자열로. 읽기는 절대 블록되지 않는다."""
    try:
        handle.flush()
        handle.seek(0)
        raw = handle.read()
    except (OSError, ValueError):
        return ""
    if isinstance(raw, bytes):
        return raw.decode("utf-8", "replace")
    return raw or ""


def kill_tree(proc, grace: float = 3.0) -> bool:
    """자식 프로세스와 그 손자들(.cmd/.EXE 셔틀 포함)을 즉시 종료한다.

    절대 예외를 밖으로 던지지 않는다. 이미 끝난 프로세스면 False.
    """
    if proc is None:
        return False
    try:
        if proc.poll() is not None:
            return False
    except (OSError, ValueError):
        pass
    pid = getattr(proc, "pid", None)

    if IS_WINDOWS:
        if pid:
            try:
                root = os.environ.get("SystemRoot", "C:/Windows")
                taskkill = Path(root) / "System32" / "taskkill.exe"
                subprocess.run([str(taskkill), "/F", "/T", "/PID", str(pid)],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               stdin=subprocess.DEVNULL, timeout=15)
            except (OSError, subprocess.SubprocessError, ValueError):
                pass
        try:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=grace)
        except (OSError, subprocess.TimeoutExpired, ValueError):
            pass
        return True

    # POSIX — 자식이 세션 리더(pgid == pid)일 때만 그룹을 건드린다.
    pgid = None
    if pid:
        try:
            if os.getpgid(pid) == pid:
                pgid = pid
        except (OSError, ProcessLookupError):
            pgid = None
    try:
        if pgid is not None:
            os.killpg(pgid, signal.SIGTERM)
        else:
            proc.terminate()
        proc.wait(timeout=grace)
    except subprocess.TimeoutExpired:
        try:
            if pgid is not None:
                os.killpg(pgid, signal.SIGKILL)
            else:
                proc.kill()
        except (OSError, ProcessLookupError):
            pass
    except (OSError, ProcessLookupError, ValueError):
        pass
    return True


def run_capture(argv: Sequence[str], cwd: Optional[Path] = None,
                timeout: float = 15.0, env: Optional[Dict[str, str]] = None,
                stdin_devnull: bool = True) -> Tuple[int, str, str]:
    """정해진 인자만으로 외부 명령을 짧게 돌린다(임의 셸 금지 원칙).

    돌려주는 값: (종료코드, 표준출력, 표준오류)
    · 타임아웃이면 TIMEOUT_CODE(-1) + 안내 문구. 프로세스 트리는 강제 종료한다.
    · 실행 파일을 못 찾으면 SPAWN_ERROR_CODE(-2) + 예외 설명.
    · 어떤 경우에도 예외를 밖으로 던지지 않고, 정해진 시간 안에 돌아온다.
    """
    out_f = tempfile.TemporaryFile()
    err_f = tempfile.TemporaryFile()
    kwargs: Dict[str, object] = {}
    if IS_WINDOWS:
        # 손자까지 함께 정리하려면 새 프로세스 그룹이 필요하다(taskkill /T 가 트리를 처리).
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        # 자식이 세션 리더가 되어야 killpg 로 손자까지 한 번에 정리된다.
        kwargs["start_new_session"] = True

    try:
        try:
            proc = subprocess.Popen(
                list(argv), cwd=str(cwd) if cwd is not None else None,
                stdin=subprocess.DEVNULL if stdin_devnull else None,
                stdout=out_f, stderr=err_f, env=env, **kwargs)
        except OSError as exc:
            return SPAWN_ERROR_CODE, "", f"{type(exc).__name__}: {exc}"

        timed_out = False
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            kill_tree(proc)

        out = _read_tmp(out_f)
        err = _read_tmp(err_f)
        if timed_out:
            return (TIMEOUT_CODE, out,
                    f"{int(timeout)}초 안에 끝나지 않았습니다. 프로세스를 강제로 종료했습니다.")
        return proc.returncode, out, err
    finally:
        for handle in (out_f, err_f):
            try:
                handle.close()
            except OSError:
                pass


if __name__ == "__main__":  # 간단한 손 확인용
    code, out, err = run_capture(sys.argv[1:] or ["git", "status", "--short"], timeout=10)
    print("code:", code)
    print("out:", out)
    print("err:", err)
