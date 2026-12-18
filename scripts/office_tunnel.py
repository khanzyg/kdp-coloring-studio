"""터널(공개 경로) 상태 판정 — 원격이 '터널 끊김'과 '브리지 다운'을 구분할 신호.

왜 필요한가
- PC 브리지(8765)는 원격(인앱 AI 협업 사무실·피클 데스크·외부 AI)에서 ngrok/cloudflared 같은
  터널을 거쳐 부른다. 2026-12-10 18:22~18:41 실제로 터널이 빈 응답만 돌려보내는 동안 PC 에서는
  작업이 계속 돌았고, 원격은 "터널이 죽은 것"과 "브리지가 죽은 것"을 구분하지 못했다.
- 터널이 죽으면 HTTP 응답 자체가 없으므로 서버가 원격에 알려 줄 방법이 없다. 그래서 신호는 두 겹이다.
  1) 서버가 아는 것: 마지막으로 원격 요청이 닿은 시각(last_remote_ok_at), 터널 상태(ngrok 로컬 API
     + 공개 URL 자체 점검). 이것을 /health(토큰 불필요)와 /api/live 에 싣는다.
  2) 원격이 스스로 판정하는 것: 응답이 없으면 tunnel_down, 502/ERR_NGROK_8012 면 bridge_down,
     401/403 이면 auth. classify() 가 그 표를 코드로 고정한다.

표준 라이브러리만 쓴다(외부 패키지 없음).
"""
from __future__ import annotations

import json
import re
import threading
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, Optional, Tuple

KST = timezone(timedelta(hours=9))
NGROK_API = "http://127.0.0.1:4040/api/tunnels"

STATE_OFF = "off"            # 터널 URL 자체가 없다(로컬 전용)
STATE_UNKNOWN = "unknown"    # 터널은 있는데 상태를 알 수 없다(ngrok 웹 API 꺼짐·다른 터널)
STATE_LOST = "lost"          # ngrok 에이전트는 살아 있는데 열린 터널이 0개
STATE_MISMATCH = "mismatch"  # 열린 터널 주소가 기대 주소와 다르다(주소가 바뀜)
STATE_OK = "ok"              # 기대 주소가 그대로 열려 있다

# 원격이 받은 응답으로 원인을 가르는 표 — 인앱·피클 데스크·외부 AI 가 같은 규칙을 쓴다.
OUTCOME_OK = "ok"
OUTCOME_AUTH = "auth"
OUTCOME_BRIDGE_DOWN = "bridge_down"
OUTCOME_TUNNEL_DOWN = "tunnel_down"
OUTCOME_TUNNEL_SUSPECT = "tunnel_suspect"
OUTCOME_SERVER_ERROR = "server_error"
OUTCOME_NOT_FOUND = "not_found"

_TUNNEL_DOWN_EXC = {
    "urlerror", "gaierror", "herror", "connectionerror", "connectionrefusederror",
    "connectionreseterror", "remotedisconnected", "incompleteread", "timeouterror",
    "timeout", "sockettimeout", "ssl error", "sslerror", "filenotfounderror",
    "httperror52", "badgateway_empty",  # curl exit 52(빈 응답) 계열
}
_NGROK_BRIDGE_DOWN_HINTS = ("err_ngrok_8012", "endpoint offline", "no connection could be made")


def iso_kst(ts: Optional[float]) -> Optional[str]:
    if not ts:
        return None
    return datetime.fromtimestamp(float(ts), KST).isoformat(timespec="seconds")


def _default_fetch(url: str, timeout: float) -> Tuple[int, bytes]:
    """(status, body) 를 돌려준다. 실패는 예외로 올려 보낸다(호출부가 판정)."""
    request = urllib.request.Request(url, headers={
        "User-Agent": "mungchi-office-tunnel/1.0",
        "ngrok-skip-browser-warning": "1",
        "Accept": "application/json",
    })
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return int(getattr(response, "status", 200)), response.read(200_000)


def normalize_url(url: str) -> str:
    """`https://X.ngrok-free.dev/` 와 `X.ngrok-free.dev` 를 같은 값으로 만든다."""
    text = str(url or "").strip().lower()
    for prefix in ("https://", "http://"):
        if text.startswith(prefix):
            text = text[len(prefix):]
            break
    return text.strip("/ ")


def provider_of(url: str) -> str:
    """공개 주소의 호스트로 터널 제공자를 가른다(우선순위 1 tailscale → 2 ngrok → 3 cloudflared)."""
    host = normalize_url(url).split("/")[0].split(":")[0]
    if host.endswith(".ts.net"):
        return "tailscale"
    if re.search(r"\.ngrok(?:-free)?\.(?:app|dev|io)$", host):
        return "ngrok"
    if host.endswith(".trycloudflare.com"):
        return "cloudflared"
    if host.endswith(".lhr.life"):
        return "ssh"
    return ""


def probe_ngrok(port: Optional[int] = None,
                fetch: Optional[Callable[[str, float], Tuple[int, bytes]]] = None,
                timeout: float = 1.5) -> Dict[str, Any]:
    """ngrok 로컬 에이전트 API 를 읽어 열린 터널 목록을 돌려준다(실패해도 예외 없음)."""
    call = fetch or _default_fetch
    try:
        _status, body = call(NGROK_API, timeout)
        data = json.loads(body.decode("utf-8", "replace"))
    except Exception as exc:  # noqa: BLE001 - 상태 판정이 서비스를 방해하면 안 된다
        return {"agent_reachable": False, "tunnels": [], "public_url": "",
                "forwarded_port": None, "error": (type(exc).__name__ + ": " + str(exc))[:160]}
    tunnels: list = []
    if isinstance(data, dict) and isinstance(data.get("tunnels"), list):
        for item in data["tunnels"]:
            if not isinstance(item, dict):
                continue
            url = str(item.get("public_url") or "").strip()
            addr = str(item.get("config", {}).get("addr") or "") if isinstance(item.get("config"), dict) else ""
            forwarded = None
            if ":" in addr:
                try:
                    forwarded = int(addr.rsplit(":", 1)[1])
                except ValueError:
                    forwarded = None
            tunnels.append({"public_url": url, "addr": addr, "forwarded_port": forwarded})
    match = next((t for t in tunnels
                  if port is None or t.get("forwarded_port") in (None, port)), None) or (tunnels[0] if tunnels else None)
    return {
        "agent_reachable": True,
        "tunnels": tunnels,
        "public_url": (match or {}).get("public_url", ""),
        "forwarded_port": (match or {}).get("forwarded_port"),
        "error": "",
    }


def judge(expected_url: str, probe: Dict[str, Any], port: Optional[int] = None) -> Dict[str, Any]:
    """기대 주소와 ngrok 실측을 비교해 5상태 중 하나로 판정한다."""
    expected = normalize_url(expected_url)
    tunnels = [t for t in (probe.get("tunnels") or []) if isinstance(t, dict)]
    if not expected:
        return {"state": STATE_OFF, "url": "", "match": None, "reason": "터널 없이 로컬 전용으로 실행 중"}
    if not probe.get("agent_reachable"):
        return {"state": STATE_UNKNOWN, "url": expected, "match": None,
                "reason": "ngrok 로컬 API 에 붙지 못함(다른 터널이거나 웹 인터페이스 꺼짐)"}
    matching = [t for t in tunnels if normalize_url(t.get("public_url", "")) == expected]
    if matching:
        return {"state": STATE_OK, "url": expected, "match": True, "reason": ""}
    if not tunnels:
        return {"state": STATE_LOST, "url": expected, "match": False,
                "reason": "ngrok 에이전트는 살아 있는데 열린 터널이 없음"}
    other = normalize_url(tunnels[0].get("public_url", ""))
    return {"state": STATE_MISMATCH, "url": expected, "match": False,
            "reason": "열린 터널 주소가 다름: " + (other or "?")}


def selfcheck(url: str, fetch: Optional[Callable[[str, float], Tuple[int, bytes]]] = None,
              timeout: float = 3.0) -> Dict[str, Any]:
    """PC 에서 공개 URL 의 /health?lite=1 을 직접 두드려 본다 — '에이전트는 살았는데 공개 경로가 죽은' 경우를 잡는다."""
    call = fetch or _default_fetch
    target = str(url or "").strip().rstrip("/")
    if not target:
        return {"ok": False, "status": None, "ms": None, "at": None, "error": "터널 주소 없음"}
    if "://" not in target:
        target = "https://" + target
    started = time.monotonic()
    try:
        status, body = call(target + "/health?lite=1", timeout)
        ms = int((time.monotonic() - started) * 1000)
        served = False
        try:
            payload = json.loads(body.decode("utf-8", "replace"))
            served = isinstance(payload, dict) and bool(payload.get("ok"))
        except (ValueError, UnicodeDecodeError):
            served = False
        return {"ok": bool(200 <= status < 300 and served), "status": status, "ms": ms,
                "at": iso_kst(time.time()), "error": "" if served else "공개 경로가 브리지 JSON 을 주지 않음"}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "status": None, "ms": int((time.monotonic() - started) * 1000),
                "at": iso_kst(time.time()), "error": (type(exc).__name__ + ": " + str(exc))[:160]}


def classify(status: Optional[int] = None, body_text: str = "", exc_name: str = "") -> str:
    """원격이 받은 응답/예외를 원인 6종으로 가른다(인앱·피클 데스크가 같은 표를 쓴다).

    - 예외(연결 실패·타임아웃·빈 응답)          → tunnel_down
    - 200 인데 JSON 이 아님(ngrok 경고 HTML)    → tunnel_suspect
    - 502/503/504 + ERR_NGROK_8012/endpoint offline → bridge_down
    - 502/503/504 그 밖                          → bridge_down (게이트웨이가 백엔드에 못 붙음)
    - 401/403                                    → auth
    - 404                                        → not_found
    - 500                                        → server_error
    - 200~299                                    → ok
    """
    if exc_name:
        name = str(exc_name).strip().lower()
        if name in _TUNNEL_DOWN_EXC or "timeout" in name or "connection" in name or "resolve" in name:
            return OUTCOME_TUNNEL_DOWN
    text = str(body_text or "").lower()
    if status is None:
        return OUTCOME_TUNNEL_DOWN
    if 200 <= status < 300:
        if text.strip().startswith("{"):
            return OUTCOME_OK
        return OUTCOME_TUNNEL_SUSPECT
    if status in (502, 503, 504):
        return OUTCOME_BRIDGE_DOWN
    if any(hint in text for hint in _NGROK_BRIDGE_DOWN_HINTS):
        return OUTCOME_BRIDGE_DOWN
    if status in (401, 403):
        return OUTCOME_AUTH
    if status == 404:
        return OUTCOME_NOT_FOUND
    if status >= 500:
        return OUTCOME_SERVER_ERROR
    return OUTCOME_TUNNEL_SUSPECT


class TunnelWatch:
    """20초 주기로 터널 상태를 보고, 60초에 한 번 공개 경로를 직접 두드려 본다.

    - 상태가 바뀔 때만 on_change(이전, 이후) 를 부른다(서버가 타임라인에 남긴다).
    - 자동으로 터널을 새로 띄우지는 않는다(중복 터널·이중 기동 위험). 재개는 PC 화면에서 한다.
    """

    def __init__(self, expected_url: Callable[[], str], port: Optional[int] = None,
                 interval: float = 20.0, selfcheck_interval: float = 60.0,
                 probe: Optional[Callable[..., Dict[str, Any]]] = None,
                 fetch: Optional[Callable[[str, float], Tuple[int, bytes]]] = None,
                 on_change: Optional[Callable[[Dict[str, Any], Dict[str, Any]], None]] = None,
                 clock: Callable[[], float] = time.time) -> None:
        self._expected_url = expected_url
        self._port = port
        self._interval = max(5.0, float(interval))
        self._selfcheck_interval = max(10.0, float(selfcheck_interval))
        self._probe = probe or probe_ngrok
        self._fetch = fetch
        self._on_change = on_change
        self._clock = clock
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._state: Dict[str, Any] = {
            "state": STATE_UNKNOWN, "url": "", "checked_at": None, "reason": "아직 확인 전",
            "agent": {"agent_reachable": None, "public_url": "", "tunnels": 0},
            "selfcheck": {"ok": None, "status": None, "ms": None, "at": None, "error": ""},
            "transitions": 0, "last_change_at": None, "match": None, "provider": "",
        }
        self._last_selfcheck_at = 0.0

    # -- 바깥에서 읽는 값 ---------------------------------------------------
    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            data = json.loads(json.dumps(self._state, ensure_ascii=False))
        data["expected_url"] = self._expected_url() or ""
        return data

    # -- 수명 ---------------------------------------------------------------
    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        thread = threading.Thread(target=self._loop, name="office-tunnel-watch", daemon=True)
        self._thread = thread
        thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        # 켜자마자 한 번 본다 — /health 가 "아직 확인 전"으로 비어 있지 않게.
        try:
            self.tick()
        except Exception:  # noqa: BLE001 - 감시가 서비스를 죽이면 안 된다
            pass
        while not self._stop.wait(self._interval):
            try:
                self.tick()
            except Exception:  # noqa: BLE001
                continue

    def tick(self, force_selfcheck: bool = False) -> Dict[str, Any]:
        """한 번 확인한다(테스트에서 직접 부른다)."""
        expected = self._expected_url() or ""
        provider = provider_of(expected)
        tailscale = provider == "tailscale"
        now = self._clock()
        check: Dict[str, Any] = {"ok": None, "status": None, "ms": None, "at": None, "error": ""}
        # Tailscale Funnel 은 ngrok 에이전트와 무관하다 — 판정 근거가 selfcheck 뿐이라 tick 마다 본다.
        should_check = (force_selfcheck or tailscale
                        or (now - self._last_selfcheck_at) >= self._selfcheck_interval)
        if expected and should_check:
            self._last_selfcheck_at = now
            check = selfcheck(expected, self._fetch)
        if tailscale:
            # ngrok(2순위)이 옆에서 자기 주소를 열고 있어도 주력 판정과 무관하다 — 4040 을 묻지 않는다.
            probe: Dict[str, Any] = {"agent_reachable": None, "public_url": "", "tunnels": [],
                                     "error": "tailscale"}
            url = normalize_url(expected)
            if check.get("ok"):
                verdict = {"state": STATE_OK, "url": url, "match": True, "reason": ""}
            else:
                verdict = {"state": STATE_UNKNOWN, "url": url, "match": None,
                           "reason": "Tailscale Funnel 공개 경로 응답 없음: "
                                     + str(check.get("error") or check.get("status") or "?")}
        else:
            try:
                probe = self._probe(self._port, self._fetch) if self._port is not None else self._probe()
            except TypeError:
                probe = self._probe()
            verdict = judge(expected, probe, self._port)
        with self._lock:
            previous = dict(self._state)
            if not should_check:
                check = dict(previous.get("selfcheck") or check)
            self._state.update({
                "state": verdict["state"],
                "url": verdict["url"],
                "checked_at": iso_kst(now),
                "reason": verdict["reason"],
                "match": verdict["match"],
                "provider": provider,
                "agent": {
                    "agent_reachable": probe.get("agent_reachable"),
                    "public_url": probe.get("public_url", ""),
                    "tunnels": len(probe.get("tunnels") or []),
                    "error": probe.get("error", ""),
                },
                "selfcheck": check,
            })
            changed = previous.get("state") != verdict["state"]
            if changed:
                self._state["transitions"] = int(previous.get("transitions") or 0) + 1
                self._state["last_change_at"] = iso_kst(now)
            snapshot = dict(self._state)
        if changed and self._on_change is not None:
            try:
                self._on_change(previous, snapshot)
            except Exception:  # noqa: BLE001
                pass
        return snapshot
