#!/usr/bin/env python3
"""협업 사무실 화면 조립기 — scripts/office_ui/ 조각을 모아 scripts/pc_office_ui.html 을 만든다.

원본은 조각 파일(스타일·화면·스크립트)로 나눠 고치고, 서버가 내보내는 결과물은
지금처럼 한 파일로 유지한다. 서버(pc_office_server.py)와 기존 테스트는 그대로 둔다.

    python scripts/build_office_ui.py           # 조립해서 pc_office_ui.html 덮어쓰기
    python scripts/build_office_ui.py --check   # 조립 결과가 커밋된 파일과 같은지만 검사

뼈대 규칙 (scripts/office_ui/index.html):
- 한 줄 전체가 표시 하나인 줄은 그 조각 파일 내용으로 바뀐다.
    <!--@part parts/topbar.html-->      (화면 조각)
    /*@part styles/base.css*/          (스타일 조각, 앞뒤 공백 허용)
    //@part js/core.js                 (스크립트 조각, 앞뒤 공백 허용)
- 스크립트 조각은 모두 뼈대의 즉시 실행 함수 하나 안에 이어 붙는다. 그래서 조각끼리
  state·$·api 같은 변수를 그대로 함께 쓴다. 조각 순서를 바꾸면 동작이 바뀔 수 있다.
- 조각 안의 {{b64:<저장소 기준 경로>}} 는 그 파일의 base64 로 바뀐다
  (스카이라인 아틀리에 배경 사진: assets/office/nano-studio/office-art.jpg).
- <!--OFFICE_CONFIG--> 표시는 서버가 설정을 끼워 넣는 자리라 뼈대에 그대로 둔다.

표준 라이브러리만 쓴다.
"""
from __future__ import annotations

import argparse
import base64
import re
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
REPO_DIR = SCRIPTS_DIR.parent
SRC_DIR = SCRIPTS_DIR / "office_ui"
OUT_FILE = SCRIPTS_DIR / "pc_office_ui.html"
CITY_PARTS = frozenset({"orca-city.css", "orca-city-model.js", "orca-city.js"})

PART_RE = re.compile(r"^\s*(?:<!--@part (\S+)-->|/\*@part (\S+)\*/|//@part (\S+))\s*$")
B64_RE = re.compile(r"\{\{b64:([^}]+)\}\}")


class BuildError(Exception):
    pass


def _inside(base: Path, rel: str) -> Path:
    path = (base / rel).resolve()
    if base.resolve() not in path.parents:
        raise BuildError(f"허용 폴더 밖을 가리킵니다: {rel}")
    if not path.is_file():
        raise BuildError(f"파일이 없습니다: {rel}")
    return path


def _read(path: Path) -> str:
    # newline="" — 줄 끝을 바꾸지 않아야 결과가 바이트 단위로 같다.
    # (Path.read_text 의 newline 인자는 3.13+ 이므로 open 으로 연다 — 3.12 CI 에서도 빌드가 돈다)
    with path.open("r", encoding="utf-8", newline="") as fh:
        return fh.read()


def _expand_b64(text: str) -> str:
    def repl(m: re.Match[str]) -> str:
        return base64.b64encode(_inside(REPO_DIR, m.group(1)).read_bytes()).decode("ascii")
    return B64_RE.sub(repl, text)


def build(src_dir: Path = SRC_DIR) -> str:
    """조각을 조립한 전체 HTML 문자열을 돌려준다."""
    out: list[str] = []
    for line in _read(src_dir / "index.html").splitlines(keepends=True):
        m = PART_RE.match(line)
        if not m:
            out.append(line)
            continue
        rel = next(g for g in m.groups() if g)
        # Only these shared city assets may come from the phone app.
        if rel in CITY_PARTS:
            out.append(_read(_inside(REPO_DIR / "ai-office-mini", rel)))
        else:
            out.append(_expand_b64(_read(_inside(src_dir, rel))))
    html = "".join(out)
    if "<!--OFFICE_CONFIG-->" not in html:
        raise BuildError("<!--OFFICE_CONFIG--> 표시가 없습니다. 서버가 설정을 넣을 자리가 사라집니다.")
    return html


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="협업 사무실 화면 조각을 pc_office_ui.html 로 조립")
    ap.add_argument("--check", action="store_true",
                    help="파일을 쓰지 않고, 조립 결과가 지금 pc_office_ui.html 과 같은지만 검사")
    args = ap.parse_args(argv)
    try:
        html = build()
    except BuildError as e:
        print(f"[조립 실패] {e}", file=sys.stderr)
        return 2
    current = _read(OUT_FILE) if OUT_FILE.exists() else ""
    if args.check:
        if html == current:
            print("[같음] 조각 조립 결과가 pc_office_ui.html 과 같습니다.")
            return 0
        print("[다름] 조각을 고친 뒤 조립하지 않았습니다. "
              "python scripts/build_office_ui.py 를 실행하세요.", file=sys.stderr)
        return 1
    if html == current:
        print("[변경 없음] pc_office_ui.html 이 이미 최신입니다.")
        return 0
    OUT_FILE.write_text(html, encoding="utf-8", newline="")
    print(f"[조립 완료] {OUT_FILE.relative_to(REPO_DIR)} ({len(html.encode('utf-8')):,} 바이트)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
