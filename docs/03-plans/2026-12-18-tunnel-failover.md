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
