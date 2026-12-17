"""Opt-in 8765-only tunnel failover, called under the bridge watchdog mutex."""
from __future__ import annotations

import argparse
import json
import os
import re
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATE_FILE = ".office_bridge.failover.json"
URL_FILE = ".office_bridge.tunnel"
NGROK = "https://judo-schilling-carport.ngrok-free.dev"
LOCAL = "http://127.0.0.1:8765"
CF = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")
SERVICE = "mungchi-pc-office-bridge"
RETRY_SECONDS = 300


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


HTTP = urllib.request.build_opener(NoRedirect(), urllib.request.ProxyHandler({}))


def classify(status, code, body):
    detail = code.upper().encode() + b" " + body.upper()
    if b"ERR_NGROK_725" in detail or b"ERR_NGROK_727" in detail:
        return "quota"
    if b"ERR_NGROK_3200" in detail:
        return "offline"
    if status == 403:
        return "forbidden"
    if status != 200:
        return "down"
    try:
        p = json.loads(body)
    except ValueError:
        return "invalid"
    return "ok" if isinstance(p, dict) and p.get("ok") is True and p.get("service") == SERVICE else "invalid"


def health(url):
    if url not in {LOCAL, NGROK} and not CF.fullmatch(url):
        return "invalid"
    req = urllib.request.Request(url + "/health?lite=1", headers={
        "ngrok-skip-browser-warning": "1", "Accept": "application/json",
    })
    try:
        try:
            response = HTTP.open(req, timeout=4)
        except urllib.error.HTTPError as exc:
            response = exc
        with response:
            return classify(response.code, response.headers.get("ngrok-error-code", ""), response.read(65536))
    except (OSError, ValueError):
        return "down"


def atomic_text(path, value):
    fd, temp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(value)
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)


def cloudflare():
    from launch_office import find_cloudflared, start_cloudflared_tunnel, stop_process
    exe = find_cloudflared()
    if not exe:
        return ""
    log = ROOT / "_work" / ("bridge-cf-%d.log" % time.time_ns())
    proc, url, _reason = start_cloudflared_tunnel(exe, 8765, log, wait_seconds=20)
    if proc and url and CF.fullmatch(url):
        for _ in range(8):
            if health(url) == "ok":
                return url
            if proc.poll() is not None:
                break
            time.sleep(1)
    stop_process(proc)
    return ""


def recover_ngrok():
    # Only start the exact 8765 domain when no existing agent owns that route.
    from launch_office import find_ngrok, load_ngrok_config, start_ngrok_tunnel, stop_process
    from office_tunnel import probe_ngrok
    tunnels = probe_ngrok(port=8765).get("tunnels", [])
    if any(t.get("public_url", "").rstrip("/") == NGROK for t in tunnels):
        return
    exe = find_ngrok()
    if not exe:
        return
    config = load_ngrok_config()
    log = ROOT / "_work" / "bridge-failover-ngrok.log"
    proc, url, _reason = start_ngrok_tunnel(exe, NGROK.removeprefix("https://"),
                                          8765, str(config.get("authtoken") or ""), log)
    if not url:
        stop_process(proc)


class Manager:
    def __init__(self, root=ROOT, probe=health, launch_cf=cloudflare,
                 ensure_ngrok=recover_ngrok, clock=time.time):
        self.state_path = root / STATE_FILE
        self.url_path = root / URL_FILE
        self.probe = probe
        self.launch_cf = launch_cf
        self.ensure_ngrok = ensure_ngrok
        self.clock = clock

    def tick(self, enable=False, adopt=""):
        if not enable and not self.state_path.is_file():
            return {"status": "disabled"}
        try:
            state = json.loads(self.state_path.read_text(encoding="utf-8"))
            if not isinstance(state, dict):
                state = {}
        except (OSError, ValueError):
            state = {}
        try:
            previous = self.url_path.read_text(encoding="utf-8").strip()
        except OSError:
            previous = ""
        old_cf = str(state.get("cloudflare_url") or "")
        cf = old_cf if CF.fullmatch(old_cf) else previous if CF.fullmatch(previous) else ""
        selected = previous if previous == NGROK or CF.fullmatch(previous) else ""
        if adopt and CF.fullmatch(adopt):
            cf = adopt
        now = int(self.clock())

        def finish(status, ngrok):
            provider = "ngrok" if selected == NGROK else "cloudflared" if selected else ""
            if status == "ok" and selected != previous:
                atomic_text(self.url_path, selected + "\n")
            state.update(status=status, ngrok_health=ngrok, provider=provider,
                         url=selected, cloudflare_url=cf, checked_at=now)
            atomic_text(self.state_path, json.dumps(state, indent=2) + "\n")
            return state

        if self.probe(LOCAL) != "ok":
            return finish("local_down", "not_checked")
        ngrok = self.probe(NGROK)
        if ngrok == "ok":
            selected = NGROK
            # Leave the last healthy fallback alive; old clients can reconnect there.
            return finish("ok", ngrok)
        if ngrok == "offline" and now >= state.get("next_ngrok_attempt", 0):
            state["next_ngrok_attempt"] = now + RETRY_SECONDS
            # Recover inactive ngrok only AFTER activating an available backup.
            restart = True
        else:
            restart = False
        backup_ok = bool(cf and self.probe(cf) == "ok")
        if backup_ok:
            selected = cf
        elif now >= state.get("next_cloudflare_attempt", 0):
            state["next_cloudflare_attempt"] = now + RETRY_SECONDS
            candidate = self.launch_cf()
            if candidate and CF.fullmatch(candidate) and self.probe(candidate) == "ok":
                cf = selected = candidate
                backup_ok = True
        state = finish("ok" if backup_ok else "unavailable", ngrok)
        if restart:
            self.ensure_ngrok()
        return state


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--enable", action="store_true")
    p.add_argument("--adopt", default="", help="Existing trycloudflare HTTPS URL to verify")
    args = p.parse_args()
    if args.adopt and not CF.fullmatch(args.adopt):
        p.error("expected a trycloudflare HTTPS origin")
    state = Manager().tick(args.enable, args.adopt)
    print(json.dumps({key: state.get(key) for key in ("status", "provider", "ngrok_health")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
