#!/usr/bin/env python3
"""check_launcher_bytes.py — 윈도우 런처(.bat)가 cmd.exe 에서 안전한지 검사한다.

`cmd.exe` 는 .bat 을 현재 OEM 코드페이지로 읽고 줄 단위로 파싱한다. 그래서 .bat 에
한글(UTF-8)이 들어 있거나 줄바꿈이 LF 면 `if (...)` 블록이 깨져 창이 바로 닫힌다.
(2026-12-04 실제 발생)

검사 항목
  1) 순수 ASCII (0x7F 초과 바이트 없음)
  2) CRLF 줄바꿈만 사용 (홀로 있는 LF 없음)
  3) UTF-8 BOM 없음
  4) 마지막 줄도 CRLF 로 끝남

실행
  python scripts/check_launcher_bytes.py          # 실패 시 exit 1
  python scripts/check_launcher_bytes.py --verbose
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import List, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
TARGETS = [
    REPO_ROOT / "scripts" / "start_office_bridge.bat",
    REPO_ROOT / "실행하기_start_office.bat",
    REPO_ROOT / "start_office.bat",
]


def check(path: Path) -> Tuple[bool, List[str]]:
    problems: List[str] = []
    try:
        data = path.read_bytes()
    except OSError as exc:
        return False, [f"읽지 못함: {exc}"]
    if not data:
        return False, ["빈 파일"]

    if data.startswith(b"\xef\xbb\xbf"):
        problems.append("UTF-8 BOM 이 붙어 있음")

    non_ascii = [b for b in data if b > 0x7F]
    if non_ascii:
        first = next(i for i, b in enumerate(data) if b > 0x7F)
        line = data[:first].count(b"\n") + 1
        problems.append(f"ASCII 아닌 바이트 {len(non_ascii)}개 (첫 위치 {first}, 대략 {line}번째 줄) — 한글/기호 제거")

    lone_lf = 0
    i = 0
    while i < len(data):
        if data[i] == 0x0A:
            if i == 0 or data[i - 1] != 0x0D:
                lone_lf += 1
        i += 1
    if lone_lf:
        problems.append(f"CR 없는 LF {lone_lf}개 — CRLF(0d 0a) 로 저장")

    if not data.endswith(b"\r\n"):
        problems.append("마지막 줄이 CRLF 로 끝나지 않음")

    return not problems, problems


def main(argv: List[str]) -> int:
    verbose = "--verbose" in argv or "-v" in argv
    failed = 0
    for path in TARGETS:
        try:
            rel = path.relative_to(REPO_ROOT)
        except ValueError:
            rel = path
        ok, problems = check(path)
        if ok:
            if verbose:
                print(f"[OK]   {rel}  ({path.stat().st_size} bytes, ASCII + CRLF)")
            continue
        failed += 1
        print(f"[FAIL] {rel}")
        for problem in problems:
            print(f"       - {problem}")
    if not failed:
        print(f"[OK] {len(TARGETS)}개 .bat 모두 순수 ASCII + CRLF")
        return 0
    print(f"[FAIL] {failed}/{len(TARGETS)}개 .bat 이 cmd.exe 안전 규칙을 어깁니다")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
