# -*- coding: utf-8 -*-
r"""창 감시기 — 지정한 시간 동안 '새로 보이게 된 최상위 창'을 기록한다 (2026-12-12)

용도: 예약 작업이 실제로 콘솔 창을 띄우는지 눈이 아니라 기록으로 확인한다.
  python scripts\watch_windows.py --seconds 300 --out _work\window_watch.log
  python scripts\watch_windows.py --delay 60 --seconds 330   # 감시를 띄운 작업 자신의 창을 구간에서 뺀다

원리: 50ms 마다 EnumWindows 로 보이는(IsWindowVisible) 최상위 창을 훑고,
      처음 보이는 창만 시각·클래스·제목·PID·프로세스로 남긴다.
      콘솔 창 클래스(ConsoleWindowClass·CASCADIA_HOSTING_WINDOW_CLASS·PseudoConsoleWindow)는
      [CONSOLE] 로 표시한다.
"""
import argparse
import ctypes
import ctypes.wintypes as wt
import datetime
import os
import sys
import time

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

EnumWindowsProc = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
user32.EnumWindows.argtypes = [EnumWindowsProc, wt.LPARAM]
user32.EnumWindows.restype = wt.BOOL
user32.IsWindowVisible.argtypes = [wt.HWND]
user32.IsWindowVisible.restype = wt.BOOL
user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowThreadProcessId.restype = wt.DWORD

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
CONSOLE_CLASSES = (
    "ConsoleWindowClass",
    "CASCADIA_HOSTING_WINDOW_CLASS",
    "PseudoConsoleWindow",
    "VirtualConsoleClass",
)


def proc_name(pid: int) -> str:
    try:
        h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
        if not h:
            return "?"
        try:
            size = wt.DWORD(1024)
            buf = ctypes.create_unicode_buffer(1024)
            if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                return os.path.basename(buf.value)
            return "?"
        finally:
            kernel32.CloseHandle(h)
    except Exception:
        return "?"


def visible_windows() -> dict:
    found = {}

    def cb(hwnd, _lparam):
        try:
            if user32.IsWindowVisible(hwnd):
                cls = ctypes.create_unicode_buffer(256)
                user32.GetClassNameW(hwnd, cls, 256)
                title = ctypes.create_unicode_buffer(512)
                user32.GetWindowTextW(hwnd, title, 512)
                pid = wt.DWORD(0)
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                found[int(hwnd)] = (cls.value, title.value, int(pid.value))
        except Exception:
            pass
        return True

    user32.EnumWindows(EnumWindowsProc(cb), 0)
    return found


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=int, default=300)
    ap.add_argument("--out", default="window_watch.log")
    ap.add_argument("--interval-ms", type=int, default=50)
    ap.add_argument("--delay", type=int, default=0,
                    help="감시 시작 전 대기(초). 감시를 띄우는 작업 자신의 창을 구간에서 빼려고 쓴다.")
    args = ap.parse_args()

    out = args.out
    d = os.path.dirname(out)
    if d and not os.path.isdir(d):
        os.makedirs(d)

    if args.delay > 0:
        time.sleep(args.delay)

    log = open(out, "w", encoding="utf-8", buffering=1)
    started = datetime.datetime.now()

    def w(msg: str) -> None:
        log.write(msg + "\n")

    w("WATCH start %s for %ds" % (started.isoformat(timespec="seconds"), args.seconds))
    base = visible_windows()
    w("baseline visible windows: %d" % len(base))
    seen = dict(base)
    console_hits = 0
    other_hits = 0
    deadline = time.time() + args.seconds
    while time.time() < deadline:
        try:
            cur = visible_windows()
        except Exception as exc:  # noqa: BLE001
            w("enum error: %r" % (exc,))
            cur = {}
        for hwnd, (cls, title, pid) in cur.items():
            if hwnd in seen:
                continue
            seen[hwnd] = (cls, title, pid)
            stamp = datetime.datetime.now().strftime("%H:%M:%S.%f")[:-3]
            if cls in CONSOLE_CLASSES:
                console_hits += 1
                w("[CONSOLE] %s hwnd=%d class=%s pid=%d proc=%s title=%r"
                  % (stamp, hwnd, cls, pid, proc_name(pid), title[:120]))
            else:
                other_hits += 1
                w("[window ] %s hwnd=%d class=%s pid=%d proc=%s title=%r"
                  % (stamp, hwnd, cls, pid, proc_name(pid), title[:120]))
        time.sleep(args.interval_ms / 1000.0)

    w("WATCH end — new console windows=%d / new other windows=%d / total visible=%d"
      % (console_hits, other_hits, len(seen)))
    log.close()
    print("done: console=%d other=%d -> %s" % (console_hits, other_hits, os.path.abspath(out)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
