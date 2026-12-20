# Store bridge: managed ngrok / Cloudflare fallback

The existing Windows BridgeWatchdog task (every two minutes) reconciles only the
8765 tunnel when the ignored local opt-in file .office_bridge.failover.json
exists. Enable once with python -B scripts/office_tunnel_failover.py --enable.
Use --enable --adopt https://YOUR-HOST.trycloudflare.com to adopt an already
running Quick Tunnel after verifying it against the bridge health endpoint.

The fixed ngrok URL is preferred, but the watchdog requires HTTP 200 and the
expected bridge JSON before publishing it. When it is unavailable, it checks
or starts Cloudflare, and verifies the replacement before publishing it.
A quota response is not a bridge restart strike. A confirmed offline ngrok
endpoint gets a rate-limited start attempt using the existing ngrok settings.
The current URL is written atomically to .office_bridge.tunnel; avoid committing
that file, the state JSON, or provider logs. The JSON distinguishes a verified
healthy route from the last-known URL during an outage. Cloudflare stays up on
switchback so clients already using it do not get disconnected by the switch.

Consumers that already reread .office_bridge.tunnel will see the verified URL;
a client or relay with a hardcoded URL must be pointed at the new route. Quick
Tunnels do not provide a stable hostname across process restarts or an uptime
guarantee. The two-minute checks do not guarantee uninterrupted service.
Port 8770 is not a target of this manager.

## Priority 1 -> 2 -> 3 (2026-12-18, decided by the president)

1. **Tailscale Funnel** `https://yg-zephrus.tail55ce92.ts.net`
2. **ngrok fixed domain** `https://judo-schilling-carport.ngrok-free.dev`
3. **Cloudflare trycloudflare** quick tunnel: emergency backup. Keep it; do not remove it.

`Manager.tick` probes in that order and selects the first route that returns the bridge JSON
(HTTP 200, `ok: true`, service `mungchi-pc-office-bridge`). Sections above that call ngrok
"preferred" now describe priority 2.

- The Funnel candidate comes from `TAILSCALE_FUNNEL_URL`, then `funnel_url` in `.office_tailscale.json`,
  then `Self.DNSName` from `tailscale status --json`. When the Funnel probe fails, the manager runs a
  backoff-limited `tailscale funnel --bg 8765` recovery attempt and re-probes once before falling back
  to ngrok and then Cloudflare (no other Tailscale settings are modified).
- While Tailscale is selected, ngrok health is still recorded and an offline ngrok endpoint still gets
  the rate-limited recovery attempt, so priority 2 stays warm. Cloudflare is not started.
- If the Funnel stops answering, its address is dropped at once and selection falls to ngrok, then Cloudflare.
- State file fields are unchanged; `provider` may now be `tailscale`.
- With Tailscale active, `/health` `tunnel.state` is `ok` (`match: true`, `provider: "tailscale"`).
