#!/usr/bin/env python3
"""
local_council.py — PC에 설치된 4대장 CLI로 '과금 0원' 회의를 돌리고 회의록을 남긴다.

오픈라우터·이미지 API를 쓰지 않는다. PC에 이미 로그인돼 있는 코덱스·클로드·제미나이·그록
CLI를 비대화형(headless) 모드로 **동시에** 호출하고, 네 답변을 한 장의 마크다운 회의록으로
묶어 `docs/01-meeting-notes/`에 저장한다. (AGENTS.md §2: 회의록은 01-meeting-notes)

사용 예
  python scripts/local_council.py --check
      → 네 CLI가 설치돼 있는지, 버전이 무엇인지 한눈에 점검

  python scripts/local_council.py --topic "Lv.1 001~003 프롬프트 검수" --context AGENTS.md
      → 네 CLI에 같은 안건을 병렬로 던지고 회의록 저장

  python scripts/local_council.py --topic "2권 표지 카피" --file docs/03-plans/x.md --only claude,grok
  python scripts/local_council.py --topic "..." --dry-run
      → 실제 호출 없이 어떤 명령이 나갈지 출력 (프롬프트 길이·인자 확인)

  python scripts/local_council.py --topic "..." --slack
      → SLACK_BOT_TOKEN 이 있으면 #kdp-coloring-council 에 요약 자동 게시

명령어가 PC 환경과 다르면 아래 CLI_PRESETS 한 줄만 고치면 된다.
저장소 루트에 `council.config.json` 을 두면 그 값이 우선한다(형식은 --print-config 로 출력).

  {
    "claude": {"cmd": ["claude", "-p", "{prompt}", "--output-format", "text"], "timeout": 900}
  }

플레이스홀더
  {prompt}      완성된 프롬프트 문자열 (argv 인자로 그대로 들어간다)
  {prompt_file} 프롬프트를 저장한 임시 파일 경로 (파일 인자를 받는 CLI용)
  {repo}        작업 폴더(프로젝트 루트) 절대 경로

프리셋 옵션
  "prompt_stdin": true 이면 {prompt} 를 인자로 넣지 않고 표준입력으로 보낸다.
  "env": {"이름": "값"} 이면 그 CLI 를 실행할 때만 환경변수를 더한다(사용자가 이미
         정해 둔 값이 있으면 그 값을 그대로 둔다 = setdefault).
  윈도우에서 npm 전역 CLI 는 codex.cmd 같은 셔틀이라 cmd /c 로 감싸는데, cmd 는 긴
  프롬프트의 줄바꿈·&·|·% 를 다시 해석해 프롬프트를 잘라 먹는다. 표준입력으로 보내면
  명령줄 길이 제한(8,191자)과 재해석을 둘 다 피할 수 있다(codex exec - 는 표준입력).

의존성: 표준 라이브러리만. (외부 패키지 없음)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
KST = timezone(timedelta(hours=9))

# ---------------------------------------------------------------- CLI 프리셋
# cmd: 실행할 명령. 첫 항목이 바이너리 이름(shutil.which 로 찾는다).
# version: 버전 확인용 인자. timeout: 초 단위.
CLI_PRESETS: dict[str, dict] = {
    "codex": {
        "label": "코덱스",
        # `codex exec -` 는 프롬프트를 표준입력에서 읽는다(윈도우 cmd /c 잘림 회피).
        "cmd": ["codex", "exec", "--skip-git-repo-check", "--sandbox", "read-only", "-"],
        "prompt_stdin": True,
        "version": ["--version"],
        "timeout": 900,
    },
    "claude": {
        "label": "클로드",
        "cmd": ["claude", "-p", "{prompt}", "--output-format", "text"],
        "version": ["--version"],
        "timeout": 900,
    },
    "gemini": {
        "label": "제미나이",
        # exit 55("Gemini CLI is not running in a trusted directory") 를 세 겹으로 막는다.
        #  1) --skip-trust 를 맨 앞에 둔다. 예전처럼 -p {prompt} 뒤에 두면 윈도우 cmd /c 가
        #     줄바꿈 들어간 프롬프트를 자르면서 뒤쪽 인자까지 날려 플래그가 사라진다.
        #  2) 프롬프트를 표준입력으로 보낸다(codex 와 같은 방식) — 명령줄에 프롬프트가 없으니
        #     cmd /c 재해석·길이 제한·잘림 자체가 일어나지 않고 줄바꿈도 그대로 전달된다.
        #  3) GEMINI_CLI_TRUST_WORKSPACE=true 를 실행 환경에 기본값으로 넣는다(인자와 무관).
        "cmd": ["gemini", "--skip-trust", "--output-format", "text"],
        "prompt_stdin": True,
        "env": {"GEMINI_CLI_TRUST_WORKSPACE": "true"},
        "version": ["--version"],
        "timeout": 900,
    },
    "grok": {
        "label": "그록",
        # --output-format plain 은 grok 1.0.100 에서 TUI 로 빠져 멈춘다(hang). -p 만 쓴다.
        "cmd": ["grok", "-p", "{prompt}"],
        "version": ["--version"],
        "timeout": 900,
    },
}

ORDER = ["codex", "claude", "gemini", "grok"]

SLACK_DEFAULT_CHANNEL = "C0CMQNUPLBW"  # #kdp-coloring-council

# 머리말은 프로젝트마다 다르다. 예전에는 "아마존 KDP 컬러링북 팀"으로 고정돼 있어
# 사무실 회의에도 그 역할이 붙었다(2026-12-04). 이제 역할·프로젝트 이름을 받는다.
DEFAULT_ROLE = "당신은 이 프로젝트를 함께 만드는 팀의 시니어 검토자입니다."
DEFAULT_RULES = """\
아래 [안건]과 [참고 자료]만 근거로 판단하고, 없는 사실은 '확인 필요'라고 적으세요.
답변 규칙:
- 한국어로, 900단어 이내.
- 첫 3줄에 '결론'을 쓴다. 통과/보류/반려처럼 판단이 있으면 명확히 쓴다.
- 그다음 '근거'는 자료의 어느 부분에서 나왔는지 표시한다.
- '위험·빠진 것'을 최소 3개, '다음 1~3개 행동'을 마지막에 쓴다.
- 표·목록을 섞어도 좋지만, 서론·인사말은 쓰지 않는다."""

PROMPT_HEADER = """\
{role}
{rules}

[프로젝트]
{project}

[안건]
{topic}
"""


def build_header(topic: str, role: str = "", project: str = "", rules: str = "") -> str:
    """프로젝트 역할·이름을 넣은 범용 회의 머리말."""
    return PROMPT_HEADER.format(
        role=(role or DEFAULT_ROLE).strip(),
        rules=(rules or DEFAULT_RULES).strip(),
        project=(project or "(지정 없음)").strip(),
        topic=(topic or "").strip(),
    )

# ---------------------------------------------------------------- 공용 유틸


def now_kst() -> datetime:
    return datetime.now(KST)


def slugify(text: str, limit: int = 40) -> str:
    s = re.sub(r"[^0-9A-Za-z가-힣]+", "-", text).strip("-")
    return (s[:limit].rstrip("-") or "local-council")


def load_config(args) -> dict[str, dict]:
    """프리셋을 council.config.json(또는 --config)으로 덮어쓴다."""
    presets = {k: dict(v) for k, v in CLI_PRESETS.items()}
    candidates = []
    if args.config:
        candidates.append(Path(args.config))
    candidates.append(REPO_ROOT / "council.config.json")
    for path in candidates:
        if not path.is_file():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        for key, over in data.items():
            if key not in presets:
                continue
            if not isinstance(over, dict):
                continue
            presets[key].update(over)
        print(f"[config] {path} 값을 적용했습니다.")
        break
    return presets


def resolve_argv(spec: dict, prompt: str, prompt_file: str,
                 repo_root: Path | None = None) -> list[str]:
    """프리셋 cmd의 플레이스홀더를 채우고 실제 실행 argv를 만든다."""
    exe = shutil.which(spec["cmd"][0])
    if exe is None:
        raise FileNotFoundError(spec["cmd"][0])
    use_stdin = bool(spec.get("prompt_stdin"))
    root = str(repo_root or REPO_ROOT)
    parts = []
    for item in spec["cmd"]:
        if use_stdin and item == "{prompt}":
            continue  # 표준입력으로 보낸다
        item = (item.replace("{prompt_file}", prompt_file)
                    .replace("{prompt}", prompt)
                    .replace("{repo}", root))
        parts.append(item)
    argv = [exe] + parts[1:]
    # Windows 에서 npm 전역 설치 CLI는 codex.cmd / claude.cmd 셔틀이다 → cmd /c 로 감싼다.
    if os.name == "nt" and exe.lower().endswith((".cmd", ".bat")):
        argv = ["cmd", "/c"] + argv
    return argv


def preset_env(spec: dict) -> dict[str, str] | None:
    """프리셋이 요구하는 환경변수를 현재 환경에 얹은 사본(사용자 값은 존중).

    넣을 것이 없으면 None 을 돌려주어 subprocess 가 환경을 그대로 물려받게 한다.
    """
    extra = spec.get("env") or {}
    if not extra:
        return None
    env = os.environ.copy()
    for key, value in extra.items():
        env.setdefault(str(key), str(value))
    return env


def version_of(spec: dict) -> tuple[str, str]:
    """(경로, 버전문자열) — 없으면 ("", "")."""
    exe = shutil.which(spec["cmd"][0])
    if exe is None:
        return "", ""
    try:
        argv = [exe] + spec.get("version", ["--version"])
        if os.name == "nt" and exe.lower().endswith((".cmd", ".bat")):
            argv = ["cmd", "/c"] + argv
        out = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                             errors="replace", timeout=30)
        text = (out.stdout or out.stderr or "").strip().splitlines()
        return exe, (text[0][:80] if text else "")
    except Exception:
        return exe, ""


def run_one(key: str, spec: dict, prompt: str, prompt_file: str, timeout: int,
            cwd: Path | str | None = None) -> dict:
    t0 = time.time()
    work_dir = Path(cwd) if cwd else REPO_ROOT
    res = {"key": key, "label": spec.get("label", key), "status": "ok", "output": "",
           "error": "", "seconds": 0.0}
    try:
        argv = resolve_argv(spec, prompt, prompt_file, work_dir)
    except FileNotFoundError:
        res.update(status="missing", error=f"'{spec['cmd'][0]}' 실행 파일을 찾지 못했습니다.")
        return res
    stdin_text = prompt if spec.get("prompt_stdin") else None
    try:
        proc = subprocess.run(argv, input=stdin_text, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout,
                              cwd=str(work_dir), env=preset_env(spec))
        res["output"] = (proc.stdout or "").strip()
        tail = (proc.stderr or "").strip()
        if proc.returncode != 0:
            res["status"] = "error"
            res["error"] = f"exit {proc.returncode}: {tail[-600:]}"
        elif not res["output"]:
            res["status"] = "empty"
            res["error"] = tail[-600:] or "표준출력이 비어 있습니다."
    except subprocess.TimeoutExpired:
        res["status"] = "timeout"
        res["error"] = f"{timeout}초 안에 끝나지 않았습니다(--timeout 으로 늘릴 수 있음)."
    except Exception as exc:  # noqa: BLE001 - 어떤 실패든 회의록에 남긴다
        res["status"] = "error"
        res["error"] = f"{type(exc).__name__}: {exc}"
    res["seconds"] = round(time.time() - t0, 1)
    return res


# ---------------------------------------------------------------- 회의록


def build_prompt(topic: str, files: list[Path], extra_context: list[str],
                 role: str = "", project: str = "", rules: str = "") -> str:
    chunks = [build_header(topic, role=role, project=project, rules=rules)]
    if extra_context:
        chunks.append("\n[참고 자료]")
        for name in extra_context:
            p = (REPO_ROOT / name) if not Path(name).is_absolute() else Path(name)
            if p.is_file():
                body = p.read_text(encoding="utf-8", errors="replace")
                chunks.append(f"\n--- {name} ---\n{body}")
            else:
                chunks.append(f"\n--- {name} ---\n(파일을 찾지 못했습니다)")
    for p in files:
        body = p.read_text(encoding="utf-8", errors="replace")
        chunks.append(f"\n--- {rel_or_abs(p)} ---\n{body}")
    chunks.append("\n이제 위 [안건]에 대한 검토 의견을 써 주세요.")
    return "\n".join(chunks)


def rel_or_abs(path: Path) -> str:
    """저장소 밖(다른 프로젝트) 경로도 안전하게 문자열로 만든다."""
    try:
        return path.relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return str(path)


def write_minutes(topic: str, results: list[dict], out_dir: Path, slug: str,
                  files: list[Path], model_note: str) -> Path:
    stamp = now_kst()
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{stamp:%Y-%m-%d}-mungchi-{slug}-council.md"
    n = 2
    while path.exists():  # 같은 날 같은 슬러그면 -02, -03 … (AGENTS.md §2)
        path = out_dir / f"{stamp:%Y-%m-%d}-mungchi-{slug}-02-council.md".replace("-02-", f"-{n:02d}-")
        n += 1
    ok = [r for r in results if r["status"] == "ok"]

    lines = [
        "---",
        f"date: {stamp:%Y-%m-%d}",
        "agent: mungchi",
        f"topic: {topic.strip()}",
        "status: draft",
        "sources:",
        "  - PC 로컬 CLI 4종 (codex exec·gemini 는 표준입력 / claude -p / grok -p) — 오픈라우터 과금 0원",
    ]
    for p in files:
        lines.append(f"  - {rel_or_abs(p)}")
    lines += [
        "---",
        "",
        f"# {topic.strip()} — 로컬 4대장 회의록",
        "",
        f"- 일시: {stamp:%Y-%m-%d %H:%M} KST",
        f"- 참여: {', '.join(r['label'] for r in results)}",
        f"- 성공 {len(ok)} / 요청 {len(results)}",
        f"- 실행: `scripts/local_council.py` ({model_note})",
        "",
        "| CLI | 상태 | 소요 | 글자 수 | 비고 |",
        "| --- | --- | ---: | ---: | --- |",
    ]
    for r in results:
        note = "" if r["status"] == "ok" else r["error"].replace("\n", " ")[:120]
        lines.append(f"| {r['label']} (`{r['key']}`) | {r['status'].upper()} | {r['seconds']}s | "
                     f"{len(r['output'])} | {note} |")
    lines.append("")
    for i, r in enumerate(results, 1):
        lines += [f"## {i}. {r['label']} — {r['status']}", ""]
        if r["output"]:
            lines += [r["output"], ""]
        if r["error"]:
            lines += ["> 오류: " + r["error"].replace("\n", " "), ""]
    lines += [
        "## 뭉치 종합 (수동 작성)",
        "",
        "> 네 답변을 대조해 채택·수정·반박을 여기에 적는다. (AGENTS.md §1: 뭉치 의견은 자동 승인이 아니다)",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


# ---------------------------------------------------------------- Slack


def post_slack(token: str, channel: str, text: str, thread_ts: str | None) -> tuple[bool, str]:
    payload = {"channel": channel, "text": text}
    if thread_ts:
        payload["thread_ts"] = thread_ts
    req = urllib.request.Request(
        "https://slack.com/api/chat.postMessage",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=utf-8"},
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        return bool(body.get("ok")), body.get("error", "")
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        return False, str(exc)


# ---------------------------------------------------------------- main


def do_check(presets: dict[str, dict], strict: bool) -> int:
    print("\n[PC 로컬 CLI 점검]\n")
    print(f"{'CLI':<10}{'상태':<8}{'경로':<46}버전")
    print("-" * 100)
    missing = []
    for key in ORDER:
        spec = presets[key]
        exe, ver = version_of(spec)
        state = "OK" if exe else "없음"
        if not exe:
            missing.append(key)
        print(f"{key:<10}{state:<8}{(exe or '-'):<46}{ver or '-'}")
    print()
    if missing:
        print(f"[!] 없는 CLI: {', '.join(missing)} — 설치/로그인 후 다시 --check")
        print("    (코덱스·클로드는 터미널에서 한 번 로그인하면 로컬 과금 없이 돈다)")
        return 1 if strict else 0
    print("[OK] 네 CLI 모두 준비됐습니다. 이제 --topic 으로 회의를 돌릴 수 있습니다.")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="PC 로컬 4대장 CLI(코덱스·클로드·제미나이·그록)로 무과금 회의록을 만든다.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="예) python scripts/local_council.py --check\n"
               "    python scripts/local_council.py --topic \"Lv.1 001~003 프롬프트 검수\" --context AGENTS.md",
    )
    ap.add_argument("--check", action="store_true", help="네 CLI 설치·버전만 점검하고 끝낸다")
    ap.add_argument("--strict", action="store_true", help="--check 에서 하나라도 없으면 종료코드 1")
    ap.add_argument("--topic", help="회의 안건(한 줄)")
    ap.add_argument("--file", action="append", default=[], help="안건에 첨부할 파일 경로(여러 번 사용 가능)")
    ap.add_argument("--context", action="append", default=[], help="참고 자료로 넣을 파일(예: AGENTS.md)")
    ap.add_argument("--only", help="일부 CLI만 실행: codex,claude,gemini,grok")
    ap.add_argument("--timeout", type=int, help="CLI 한 개당 제한 시간(초). 기본은 프리셋 값")
    ap.add_argument("--slug", help="회의록 파일명 슬러그(기본: 안건에서 생성)")
    ap.add_argument("--out-dir", default="docs/01-meeting-notes", help="회의록 저장 폴더")
    ap.add_argument("--config", help="프리셋 오버라이드 JSON 경로")
    ap.add_argument("--print-config", action="store_true", help="현재 프리셋을 JSON으로 출력하고 끝낸다")
    ap.add_argument("--dry-run", action="store_true", help="실행 없이 명령·프롬프트 길이만 확인")
    ap.add_argument("--slack", action="store_true", help="SLACK_BOT_TOKEN 이 있으면 요약을 슬랙에 게시")
    ap.add_argument("--channel", default=SLACK_DEFAULT_CHANNEL, help="슬랙 채널 ID(기본: #kdp-coloring-council)")
    ap.add_argument("--thread", help="슬랙 스레드 ts 에 답글로 게시")
    ap.add_argument("--pr-url", help="슬랙 요약에 함께 넣을 PR 주소")
    args = ap.parse_args(argv)

    presets = load_config(args)

    if args.print_config:
        print(json.dumps({k: presets[k] for k in ORDER}, ensure_ascii=False, indent=2))
        return 0

    if args.check:
        return do_check(presets, args.strict)

    if not args.topic:
        ap.error("--topic 이 필요합니다. (설치 점검만 하려면 --check)")

    keys = ORDER
    if args.only:
        keys = [k.strip() for k in args.only.split(",") if k.strip()]
        unknown = [k for k in keys if k not in presets]
        if unknown:
            ap.error(f"모르는 CLI: {', '.join(unknown)} (가능: {', '.join(ORDER)})")

    files = []
    for f in args.file:
        p = (REPO_ROOT / f) if not Path(f).is_absolute() else Path(f)
        if not p.is_file():
            ap.error(f"파일이 없습니다: {f}")
        files.append(p)

    prompt = build_prompt(args.topic, files, args.context)
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as fh:
        fh.write(prompt)
        prompt_file = fh.name

    print(f"[안건] {args.topic}")
    print(f"[프롬프트] {len(prompt):,}자 · 참여 {', '.join(keys)}")

    if args.dry_run:
        for key in keys:
            spec = presets[key]
            exe = shutil.which(spec["cmd"][0]) or "(없음)"
            print(f"  {key:<7} {spec['cmd'][0]:<7} → {exe}")
            print(f"          {' '.join(spec['cmd'])[:160]}")
            extra = spec.get("env") or {}
            if extra:
                pairs = ", ".join("%s=%s" % (k, v) for k, v in extra.items())
                print(f"          env: {pairs}")
        print(f"[dry-run] 실제 호출은 하지 않았습니다. 프롬프트 임시 파일: {prompt_file}")
        return 0

    t0 = time.time()
    results = []
    with ThreadPoolExecutor(max_workers=len(keys)) as pool:
        futures = {
            pool.submit(run_one, key, presets[key], prompt, prompt_file,
                        args.timeout or int(presets[key].get("timeout", 900))): key
            for key in keys
        }
        for fut, key in futures.items():
            res = fut.result()
            results.append(res)
            flag = "OK" if res["status"] == "ok" else res["status"].upper()
            print(f"  {res['key']:<7}{flag:<9}{res['seconds']:>6.1f}s  {len(res['output']):>6,}자  {res['label']}")
    results.sort(key=lambda r: ORDER.index(r["key"]) if r["key"] in ORDER else 99)

    total = round(time.time() - t0, 1)
    model_note = "PC 로컬 CLI, API 과금 없음"
    out_dir = Path(args.out_dir) if Path(args.out_dir).is_absolute() else REPO_ROOT / args.out_dir
    path = write_minutes(args.topic, results, out_dir, args.slug or slugify(args.topic), files, model_note)
    print(f"\n[회의록] {path.relative_to(REPO_ROOT) if path.is_relative_to(REPO_ROOT) else path}")
    print(f"[완료] {total}초 · 성공 {sum(1 for r in results if r['status'] == 'ok')}/{len(results)}")

    if args.slack:
        token = os.environ.get("SLACK_BOT_TOKEN", "")
        if not token:
            print("[slack] SLACK_BOT_TOKEN 이 없어 건너뜁니다.")
        else:
            ok = [r["label"] for r in results if r["status"] == "ok"]
            text = (f"*[로컬 4대장 회의]* {args.topic}\n"
                    f"· 성공 {len(ok)}/{len(results)}: {', '.join(ok) or '-'}\n"
                    f"· 회의록: `{path.relative_to(REPO_ROOT) if path.is_relative_to(REPO_ROOT) else path}`"
                    + (f"\n· PR: {args.pr_url}" if args.pr_url else ""))
            sent, err = post_slack(token, args.channel, text, args.thread)
            print("[slack] 게시 완료" if sent else f"[slack] 게시 실패: {err}")

    try:
        os.unlink(prompt_file)
    except OSError:
        pass
    return 0 if any(r["status"] == "ok" for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
