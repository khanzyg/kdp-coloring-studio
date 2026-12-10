#!/usr/bin/env python3
"""피클 데스크 — PC 대리 초안 워커 (v1.0.0)

용민 님이 피클 데스크 단톡방에 보낸 메시지를 10초마다 확인해서, 진짜 뭉치가 5분 레인에서
확정하기 전에 **「뭉치 대리·초안」**을 먼저 붙여 준다. 답은 코덱스 read-only CLI 로 쓴다(0원).

    python scripts/desk_proxy_worker.py                 # 계속 (런처가 함께 띄운다)
    python scripts/desk_proxy_worker.py --once          # 한 번만 확인(검사용)
    python scripts/desk_proxy_worker.py --dry-run       # 프롬프트만 보여 주고 시트에 쓰지 않음

시트 접근은 Google OAuth 없이 **Apps Script 릴레이**(Code.gs v1.2.0)를 거친다.
릴레이 주소·키는 아래 순서로 찾는다.

    1) 명령줄  --relay-url / --relay-key
    2) 환경변수 DESK_RELAY_URL / DESK_RELAY_KEY
    3) 저장소 루트 `.office_desk_relay.json`  {"relay_url": ".../exec", "relay_key": "..."}
       (PC 오피스 대시보드 ⚙ 연결 정보 → 저장, 또는 POST /api/desk-relay-config)

키는 기본값이 없다(공개 저장소라 소스에 두지 않는다). 키가 없으면 릴레이에 아무것도 보내지 않는다.

안전 경계
  · 결제·예약·전송·삭제·로그인 같은 **외부 실행/금전** 문장은 정규식 하드 가드로 막고
    초안을 쓰지 않는다(status=pending 그대로 → 본체가 확인).
  · 시트에는 초안(J)·작성자(K)·선점시각(L)만 쓴다. 확정 답장(H)·상태(done)·final_by(M)는
    진짜 뭉치 몫이다. 대리는 절대 final_by 를 쓰지 않는다.
  · 도구 실행·파일 수정·메일 발송은 하지 않는다.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Optional

REPO_ROOT = Path(__file__).resolve().parents[1]
KST = timezone(timedelta(hours=9))

DESK_RELAY_FILE_NAME = ".office_desk_relay.json"
PROXY_LOG_FILE_NAME = ".office_desk_proxy_worker.log"
PROMPT_FILE = REPO_ROOT / "_work" / "mungchi_proxy_prompt.md"
DEFAULT_INTERVAL = 10
DEFAULT_TIMEOUT = 40
MAX_DRAFT_CHARS = 2000
MAX_ATTEMPTS_PER_ROW = 2
RETRY_COOLDOWN_SEC = 600          # 두 번 실패한 줄도 10분 뒤에는 다시 시도한다(영구 스킵 금지)
MAX_BACKOFF_SEC = 120             # 연속 실패 시 최대 대기
HEARTBEAT_SEC = 300               # 조용한 동안에도 5분에 한 줄 — 워커 생존을 로그로 확인

# 정규식 하드 가드 — AI 판단이 아니라 글자로 막는다.
GUARD_PATTERN = re.compile(
    r"보내|보냄|전송|결제|결재|예약|지워|지우|삭제|취소|메일|송금|이체|주문|구매|"
    r"로그인|비밀번호|패스워드|카드|환불|"
    r"(?<![A-Za-z])(send|mail|email|pay|payment|book|booking|reserve|delete|remove|cancel|"
    r"transfer|order|buy|purchase|login|log-in|password|card|refund)(?![A-Za-z])",
    re.IGNORECASE,
)

LOG_PATH = REPO_ROOT / PROXY_LOG_FILE_NAME


class RelayError(RuntimeError):
    """릴레이가 오류를 돌려줬거나 응답을 읽지 못했을 때."""


# ---------------------------------------------------------------- 설정
def relay_config_path(root: Optional[Path] = None) -> Path:
    return Path(root or REPO_ROOT) / DESK_RELAY_FILE_NAME


def normalize_relay_url(raw: Any) -> str:
    s = str(raw or "").strip()
    if not s or any(ch in s for ch in "\r\n\x00 "):
        return ""
    if s.lower().startswith("https://"):
        return s.rstrip("/")
    # 검사·로컬 대역만 http 허용(실제 시트는 https 만)
    if re.match(r"^http://(127\.0\.0\.1|localhost)(:\d+)?(/|$)", s, re.IGNORECASE):
        return s.rstrip("/")
    return ""


def normalize_relay_key(raw: Any) -> str:
    s = str(raw or "").strip()
    if any(ch in s for ch in "\r\n\x00"):
        return ""
    return s[:80]


def mask_key(key: str) -> str:
    s = str(key or "")
    if not s:
        return ""
    if len(s) <= 4:
        return "*" * len(s)
    return s[:2] + "*" * (len(s) - 4) + s[-2:]


def load_config(root: Optional[Path] = None,
                env: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """릴레이 설정을 파일·환경변수에서 읽는다(명령줄은 main 에서 덮어쓴다)."""
    base = Path(root or REPO_ROOT)
    path = relay_config_path(base)
    data: Dict[str, Any] = {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8", errors="replace"))
        if isinstance(raw, dict):
            data = raw
    except (OSError, ValueError):
        data = {}
    environ = env if env is not None else os.environ
    url = normalize_relay_url(environ.get("DESK_RELAY_URL") or data.get("relay_url") or data.get("url") or "")
    key = normalize_relay_key(environ.get("DESK_RELAY_KEY") or data.get("relay_key") or data.get("key") or "")
    enabled = data.get("enabled", True) is not False
    saved_key = normalize_relay_key(data.get("relay_key") or data.get("key") or "")
    return {"relay_url": url, "relay_key": key, "enabled": enabled, "path": str(path),
            "has_saved_key": bool(saved_key)}


def save_config(root: Optional[Path], relay_url: Any, relay_key: Any = "",
                enabled: bool = True) -> Dict[str, Any]:
    """`.office_desk_relay.json` 을 0600 으로 저장한다(토큰은 응답에 담지 않는다)."""
    url = normalize_relay_url(relay_url)
    if not url:
        return {"ok": False, "error": "relay_url_required",
                "detail": "Apps Script 웹앱 주소(https://script.google.com/macros/s/…/exec)를 넣어 주세요."}
    path = relay_config_path(root)
    # 키를 비워 두면 저장된 키를 유지한다 — URL 만 고치려다 키를 지우지 않게.
    kept_existing_key = False
    key = normalize_relay_key(relay_key)
    if not key:
        try:
            existing = json.loads(path.read_text(encoding="utf-8", errors="replace"))
            if isinstance(existing, dict):
                key = normalize_relay_key(existing.get("relay_key") or existing.get("key") or "")
        except (OSError, ValueError):
            key = ""
        kept_existing_key = bool(key)
    if not key:
        return {"ok": False, "error": "relay_key_required",
                "detail": "릴레이 키를 넣어 주세요(Apps Script 에 설정한 값). 기본 키는 없습니다."}
    payload = {"relay_url": url, "relay_key": key, "enabled": bool(enabled)}
    tmp = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        os.replace(tmp, path)
        tmp = None
    except OSError as exc:
        return {"ok": False, "error": "write_failed", "detail": f"설정 파일을 쓰지 못했습니다: {exc}"}
    finally:
        if tmp is not None:
            try:
                tmp.unlink()
            except OSError:
                pass
    return {"ok": True, "path": str(path), "relay_url": url,
            "relay_key_masked": mask_key(key), "kept_existing_key": kept_existing_key,
            "enabled": bool(enabled),
            "message": "저장 완료. 대리 워커는 PC 오피스를 다시 켜면 이 주소로 확인합니다."}


# ---------------------------------------------------------------- 릴레이 통신
def relay_call(cfg: Dict[str, Any], payload: Dict[str, Any], timeout: float = 25.0) -> Dict[str, Any]:
    url = str(cfg.get("relay_url") or "")
    if not url:
        raise RelayError("relay_url_missing")
    key = str(cfg.get("relay_key") or "")
    if not key:
        raise RelayError("relay_key_missing")   # 키 없이는 아무것도 보내지 않는다
    body = json.dumps(dict(payload, key=key), ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=body, method="POST", headers={
        "Content-Type": "text/plain;charset=utf-8",
        "User-Agent": "PickleDeskProxyWorker/1.0",
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            text = res.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        raise RelayError(f"http_{exc.code}: {detail}") from exc
    except (urllib.error.URLError, OSError) as exc:
        raise RelayError(f"network: {exc}") from exc
    try:
        data = json.loads(text)
    except ValueError as exc:
        if text.lstrip().startswith("<"):
            raise RelayError("relay_html: 배포 주소(…/exec)인지 확인해 주세요.") from exc
        raise RelayError("bad_json") from exc
    if not isinstance(data, dict):
        raise RelayError("bad_json")
    if data.get("ok") is False:
        raise RelayError(f"{data.get('error') or 'relay_error'}: {data.get('detail') or ''}")
    return data


# ---------------------------------------------------------------- 가드·프롬프트
def guard_keyword(text: str) -> str:
    """외부 실행/금전 문장이면 걸린 낱말을 돌려준다(없으면 '')."""
    m = GUARD_PATTERN.search(str(text or ""))
    return m.group(0) if m else ""


def load_prompt_template(path: Optional[Path] = None) -> str:
    p = Path(path or PROMPT_FILE)
    try:
        return p.read_text(encoding="utf-8")
    except OSError:
        return (
            "너는 김용민 님의 비서 '뭉치'의 대리 초안 작성자다. 한국어 2~5문장, 인사 없이 바로.\n"
            "[맥락]\n{digest}\n[방] {room}\n[메시지]\n{text}\n"
        )


def build_prompt(task: Dict[str, Any], digest: list, template: str) -> str:
    room = str(task.get("room_name") or "단톡방").strip()
    text = str(task.get("text") or "").strip()
    digest_text = "\n".join("- " + str(x).strip() for x in digest if str(x).strip()) or "(없음)"
    prompt = template
    for token, value in (("{digest}", digest_text), ("{room}", room), ("{text}", text)):
        prompt = prompt.replace(token, value)
    return prompt


# ---------------------------------------------------------------- 코덱스 초안
def draft_with_codex(prompt: str, timeout: int = DEFAULT_TIMEOUT) -> Dict[str, Any]:
    """코덱스 read-only 로 초안 텍스트를 만든다. {ok, text, detail}"""
    try:
        import local_council  # type: ignore  # 같은 scripts 폴더
    except ImportError:
        scripts_dir = str(Path(__file__).resolve().parent)
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        import local_council  # type: ignore
    spec = dict(local_council.CLI_PRESETS["codex"])
    # 간부 회의는 최상위(gpt-6.2-astra)지만, 대리 초안은 '직원' 작업이라 40초 안에 답하는
    # 실무 모델(gpt-6.2-sol)로 내려서 돌린다 — 최상위 모델 쿼터를 대리 초안에 태우지 않는다.
    # (원하는 모델이 따로 있으면 COUNCIL_PROXY_MODEL 로 바꾼다.)
    proxy_model = (os.environ.get("COUNCIL_PROXY_MODEL") or "gpt-6.2-sol").strip()
    spec["cmd"] = local_council.cmd_with_model(spec["cmd"], local_council.MODEL_FLAG, proxy_model,
                                               "exec")
    spec["model_id"] = proxy_model
    res = local_council.run_one("codex", spec, prompt, "", max(10, int(timeout)),
                                cwd=REPO_ROOT)
    if res.get("status") == "ok":
        text = str(res.get("output") or "").strip()
        if text:
            return {"ok": True, "text": text[:MAX_DRAFT_CHARS], "detail": ""}
        return {"ok": False, "text": "", "detail": "코덱스가 빈 답을 줬습니다."}
    return {"ok": False, "text": "",
            "detail": f"{res.get('status')}: {str(res.get('error') or '')[:400]}"}


def clean_draft(text: str) -> str:
    """CLI 답에서 코드펜스·머리말을 걷어 낸다."""
    s = str(text or "").strip()
    s = re.sub(r"^```[A-Za-z0-9_-]*\s*", "", s)
    s = re.sub(r"\s*```$", "", s)
    s = re.sub(r"^(초안|답변|뭉치)\s*[:：]\s*", "", s)
    return s.strip()[:MAX_DRAFT_CHARS]


# ---------------------------------------------------------------- 한 줄 처리
def handle_task(task: Dict[str, Any], cfg: Dict[str, Any], digest: list,
                opts: argparse.Namespace,
                runner: Callable[[str, int], Dict[str, Any]] = draft_with_codex,
                log: Callable[[str], None] = print) -> str:
    """대리 한 건 처리. 돌려주는 값: 'guard' | 'drafted' | 'skipped' | 'failed' | 'dry'"""
    row = task.get("row")
    text = str(task.get("text") or "")
    hit = guard_keyword(text)
    by = "codex-proxy"
    if hit and not opts.no_guard:
        log(f"[row {row}] 하드 가드 — '{hit}' → 대리 초안 없이 본체로 넘김")
        if opts.dry_run:
            return "dry"
        try:
            relay_call(cfg, {"action": "proxy_claim", "row": row, "id": task.get("id") or "",
                             "by": f"guard:{hit[:20]}"})
        except RelayError as exc:
            log(f"[row {row}] 가드 선점 실패: {exc}")
        return "guard"

    prompt = build_prompt(task, digest, load_prompt_template(opts.prompt_file))
    if opts.dry_run:
        log("---- 프롬프트 ----\n" + prompt + "\n------------------")
        return "dry"

    try:
        claimed = relay_call(cfg, {"action": "proxy_claim", "row": row,
                                   "id": task.get("id") or "", "by": by})
    except RelayError as exc:
        if any(tag in str(exc) for tag in ("already_final", "already_drafted", "locked")):
            log(f"[row {row}] 선점 못 함({exc}) — 건너뜀")
            return "skipped"
        log(f"[row {row}] 선점 실패: {exc}")
        return "failed"
    if not claimed.get("claimed"):
        log(f"[row {row}] 선점 못 함({claimed.get('error')}) — 건너뜀")
        return "skipped"

    log(f"[row {row}] 코덱스 초안 생성 중… ({task.get('room_name') or '-'})")
    started = time.time()
    try:
        out = runner(prompt, int(opts.timeout))
    except Exception as exc:  # noqa: BLE001 — CLI 자체가 터져도 이 줄만 실패로 남긴다
        log(f"[row {row}] 초안 실행 오류({type(exc).__name__}): {exc}")
        return "failed"
    elapsed = round(time.time() - started, 1)
    if not out.get("ok"):
        log(f"[row {row}] 초안 실패({elapsed}s): {out.get('detail')}")
        return "failed"
    draft = clean_draft(out.get("text") or "")
    if not draft:
        log(f"[row {row}] 초안이 비었습니다.")
        return "failed"
    try:
        saved = relay_call(cfg, {"action": "proxy_reply", "row": row, "id": task.get("id") or "",
                                 "reply": draft, "by": by})
    except RelayError as exc:
        if "already_final" in str(exc):
            log(f"[row {row}] 본체가 먼저 확정 — 초안 버림")
            return "skipped"
        log(f"[row {row}] 초안 저장 실패: {exc}")
        return "failed"
    if not saved.get("ok", True):
        log(f"[row {row}] 초안 저장 거부({saved.get('error')}) — 본체 확정 우선")
        return "skipped"
    log(f"[row {row}] 「뭉치 대리·초안」 저장 완료 ({elapsed}s, {len(draft)}자)")
    return "drafted"


def run_once(cfg: Dict[str, Any], opts: argparse.Namespace,
             runner: Callable[[str, int], Dict[str, Any]] = draft_with_codex,
             log: Callable[[str], None] = print) -> Dict[str, int]:
    stats = {"pending": 0, "drafted": 0, "guard": 0, "skipped": 0, "failed": 0}
    data = relay_call(cfg, {"action": "proxy_poll", "limit": int(opts.max_tasks)})
    rows = data.get("rows") or []
    digest = data.get("digest") or []
    stats["pending"] = len(rows)
    attempts = getattr(opts, "_attempts", None)
    if attempts is None:
        attempts = {}
        setattr(opts, "_attempts", attempts)
    now_ts = time.time()
    for task in rows:
        row = task.get("row")
        key = str(task.get("id") or row)
        rec = attempts.get(key) or {"n": 0, "at": 0.0}
        if rec.get("n", 0) >= MAX_ATTEMPTS_PER_ROW:
            if now_ts - float(rec.get("at") or 0) < RETRY_COOLDOWN_SEC:
                stats["skipped"] += 1
                continue
            rec = {"n": 0, "at": rec.get("at") or 0.0}   # 쿨다운이 지났으면 다시
        rec["n"] = int(rec.get("n", 0)) + 1
        rec["at"] = now_ts
        attempts[key] = rec
        try:
            outcome = handle_task(task, cfg, digest, opts, runner=runner, log=log)
        except RelayError as exc:
            log(f"[row {row}] 릴레이 오류: {exc}")
            outcome = "failed"
        except Exception as exc:  # noqa: BLE001  — 한 줄의 예외로 워커 전체를 죽이지 않는다
            log(f"[row {row}] 예상치 못한 오류({type(exc).__name__}): {exc}")
            outcome = "failed"
        if outcome in ("drafted", "guard", "skipped", "dry"):
            # 이미 처리된 줄은 시트 상태가 바뀌어 다음 폴링에 안 온다. 셈은 남겨 둔다 —
            # 상한에 걸려도 RETRY_COOLDOWN_SEC 뒤에는 다시 시도한다.
            rec["done"] = outcome
        stats[outcome] = stats.get(outcome, 0) + 1
    return stats


def clock() -> str:
    return datetime.now(KST).strftime("%m-%d %H:%M:%S")


def make_logger(path: Optional[Path] = None, to_file: bool = True) -> Callable[[str], None]:
    """로그 함수. 런처가 stdout 을 같은 파일로 돌릴 땐 to_file=False 로 중복 기록을 막는다."""
    target = Path(path) if path else LOG_PATH

    def _log(message: str) -> None:
        line = f"[{clock()}] {message}"
        print(line, flush=True)
        if not to_file:
            return
        try:
            with open(target, "a", encoding="utf-8") as handle:
                handle.write(line + "\n")
        except OSError:
            pass

    return _log


# ---------------------------------------------------------------- CLI
def parse_args(argv: Optional[list] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="desk_proxy_worker.py",
        description="피클 데스크 — PC 대리 초안 워커(코덱스 read-only, 0원)",
    )
    parser.add_argument("--relay-url", default="", help="Apps Script 웹앱 주소(…/exec)")
    parser.add_argument("--relay-key", default="", help="릴레이 키(필수 — 기본값 없음. DESK_RELAY_KEY 나 설정 파일로도 줄 수 있다)")
    parser.add_argument("--interval", type=int, default=DEFAULT_INTERVAL, help="확인 주기(초, 기본 10)")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT, help="초안 생성 제한(초, 기본 40)")
    parser.add_argument("--max-tasks", type=int, default=3, help="한 번에 처리할 최대 건수(기본 3)")
    parser.add_argument("--once", action="store_true", help="한 번만 확인하고 끝낸다")
    parser.add_argument("--dry-run", action="store_true", help="프롬프트만 보여 주고 시트에 쓰지 않는다")
    parser.add_argument("--no-guard", action="store_true", help="하드 가드를 끈다(검사용, 권장하지 않음)")
    parser.add_argument("--prompt-file", default=str(PROMPT_FILE), help="대리 프롬프트 파일")
    parser.add_argument("--log-file", default=str(LOG_PATH), help="로그 파일")
    parser.add_argument("--quiet", action="store_true", help="주기 확인 로그를 줄인다")
    return parser.parse_args(argv)


def main(argv: Optional[list] = None) -> int:
    opts = parse_args(argv)
    opts.timeout = max(10, min(120, int(opts.timeout)))
    opts.interval = max(3, int(opts.interval))
    # --log-file "" 이면 파일에 쓰지 않는다 — 런처가 stdout 을 같은 로그로 돌릴 때 중복 기록 방지
    log = make_logger(Path(opts.log_file) if opts.log_file else None, to_file=bool(opts.log_file))

    def read_config() -> Dict[str, Any]:
        loaded = load_config(REPO_ROOT)
        if opts.relay_url:
            loaded["relay_url"] = normalize_relay_url(opts.relay_url)
        if opts.relay_key:
            loaded["relay_key"] = normalize_relay_key(opts.relay_key)
        return loaded

    cfg = read_config()
    if not cfg.get("relay_url"):
        log("릴레이 설정이 없습니다 — 대리 초안 꺼 둠. "
            f"(`{DESK_RELAY_FILE_NAME}` 에 relay_url·relay_key 를 저장하면 켜집니다)")
        return 0
    if not cfg.get("enabled", True):
        log("대리 초안이 설정에서 꺼져 있습니다(.office_desk_relay.json enabled=false).")
        return 0
    if not cfg.get("relay_key"):
        log("[오류] 릴레이 키가 없습니다 — 릴레이에 아무것도 보내지 않습니다. "
            f"`{DESK_RELAY_FILE_NAME}` 의 relay_key, 환경변수 DESK_RELAY_KEY, --relay-key 중 하나로 넣어 주세요.")
        if opts.once:
            return 1
        # 런처가 죽은 워커를 다시 띄우므로 끝내지 않는다. 로그는 위 한 줄뿐, 조용히 기다리며 설정을 다시 본다.
        while not cfg.get("relay_key"):
            try:
                time.sleep(MAX_BACKOFF_SEC)
            except KeyboardInterrupt:
                log("종료합니다.")
                return 0
            cfg = read_config()
        log("릴레이 키를 확인했습니다.")

    log(f"대리 초안 워커 시작 · {cfg['relay_url']} · {opts.interval}초마다 · "
        f"코덱스 read-only {opts.timeout}초 제한")
    fail_streak = 0
    last_beat = time.time()
    while True:
        try:
            stats = run_once(cfg, opts, log=log)
            fail_streak = 0
            if stats["pending"] or not opts.quiet:
                log("확인: " + " · ".join(f"{k}={v}" for k, v in stats.items() if v))
        except KeyboardInterrupt:
            log("종료합니다.")
            return 0
        except Exception as exc:  # noqa: BLE001 — 릴레이·JSON·CLI 장애로 워커가 죽지 않게
            fail_streak = min(fail_streak + 1, 4)
            log(f"확인 실패({type(exc).__name__}): {exc} — 생존 유지, 연속 {fail_streak}회")
        if opts.once:
            return 0
        if time.time() - last_beat >= HEARTBEAT_SEC:
            log(f"살아 있음 · 주기 {opts.interval}초 · 연속 실패 {fail_streak}회")
            last_beat = time.time()
        wait = opts.interval if not fail_streak else min(MAX_BACKOFF_SEC, opts.interval * (2 ** fail_streak))
        try:
            time.sleep(wait)
        except KeyboardInterrupt:
            log("종료합니다.")
            return 0


if __name__ == "__main__":
    sys.exit(main())
