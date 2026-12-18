"""Exercise tunnel publication without contacting Git or a live tunnel."""
from contextlib import ExitStack, redirect_stdout
from datetime import datetime, timedelta, timezone
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

if __package__:
    from . import tunnel_state as state
else:
    import tunnel_state as state


ACTIVE = "https://bridge.example.com"
PRIMARY = "https://primary.example.com"


class TunnelStateTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        stack.enter_context(patch.object(state, "ROOT", root))
        self.push = stack.enter_context(patch.object(state, "_push", return_value=None))
        self.start = datetime(2026, 12, 17, 16, 2, 3, tzinfo=timezone.utc)
        self.now = stack.enter_context(patch.object(state, "_now", return_value=self.start))
        for target in ("subprocess.Popen", "socket.getaddrinfo", "socket.socket.connect"):
            guard = stack.enter_context(patch(target, side_effect=AssertionError(target)))
            self.addCleanup(guard.assert_not_called)

    def test_public_json_has_only_four_fields_and_whole_kst_seconds(self):
        self.now.return_value = self.start.replace(microsecond=456789)
        self.assertIs(state.publish(ACTIVE, "cloudflared", ngrok_url=PRIMARY), True)
        self.push.assert_called_once()
        encoded = json.dumps(self.push.call_args.args[0], ensure_ascii=False)
        self.assertNotRegex(encoded, r"(?i)token|secret|key")
        self.assertEqual(json.loads(encoded), {
            "active_url": ACTIVE,
            "provider": "cloudflared",
            "ngrok_url": PRIMARY,
            "updated_at_kst": "2026-12-18T01:02:03+09:00",
        })

    def test_default_ngrok_url_is_empty(self):
        self.assertIs(state.publish(ACTIVE, "ssh"), True)
        self.assertEqual(self.push.call_args.args[0]["ngrok_url"], "")

    def read_status(self):
        with redirect_stdout(StringIO()) as output:
            self.assertEqual(state.main(["--status"]), 0)
        lines = output.getvalue().splitlines()
        self.assertEqual(len(lines), 1)
        return json.loads(lines[0])

    def test_status_shows_only_the_last_successful_publication(self):
        self.assertEqual(self.read_status(), {})
        self.push.assert_not_called()
        self.assertIs(state.publish(ACTIVE, "cloudflared", PRIMARY), True)
        expected = self.push.call_args.args[0]
        self.assertEqual(self.read_status(), expected)
        self.push.assert_called_once()
        self.push.side_effect = RuntimeError("push failed")
        self.assertIs(state.publish(PRIMARY, "ngrok", PRIMARY), False)
        self.assertEqual(self.read_status(), expected)
        self.assertEqual(self.push.call_count, 2)

    def test_tailscale_funnel_origin_is_published_as_first_priority_provider(self):
        funnel = "https://test-pc.tail0000.ts.net"
        self.assertEqual(state.PROVIDERS[0], "tailscale")
        self.assertIs(state.publish(funnel, "tailscale", PRIMARY), True)
        self.assertEqual(self.push.call_args.args[0], {
            "active_url": funnel, "provider": "tailscale", "ngrok_url": PRIMARY,
            "updated_at_kst": "2026-12-18T01:02:03+09:00",
        })

    def test_invalid_provider_or_nonpublic_address_never_reaches_push(self):
        for provider in ("", "other", "cloudflare", "NGROK", "Tailscale"):
            with self.subTest(provider=provider):
                self.assertIs(state.publish(ACTIVE, provider), False)
        self.assertIs(state.publish("", "ssh"), False)
        for url in ("http://bridge.example.com", "https://invalid@bridge.example.com",
                    ACTIVE + "/private", ACTIVE + "?extra=1", ACTIVE + "#fragment"):
            with self.subTest(url=url):
                self.assertIs(state.publish(url, "ssh"), False)
                self.assertIs(state.publish(ACTIVE, "ssh", url), False)
        self.push.assert_not_called()

    def test_unchanged_state_skips_until_exactly_300_seconds_after_success(self):
        args = (PRIMARY, "ngrok", PRIMARY)
        self.assertIs(state.publish(*args), True)
        self.now.return_value = self.start + timedelta(seconds=299)
        self.assertIs(state.publish(*args), True)
        self.push.assert_called_once()
        self.now.return_value = self.start + timedelta(seconds=300)
        self.assertIs(state.publish(*args), True)
        self.assertEqual(self.push.call_count, 2)
        self.assertEqual(self.push.call_args.args[0]["updated_at_kst"],
                         "2026-12-18T01:07:03+09:00")

    def test_each_changed_field_publishes_immediately(self):
        other = "https://other.example.com"
        for url, provider, ngrok in ((ACTIVE, "cloudflared", PRIMARY),
                                     (other, "cloudflared", PRIMARY),
                                     (other, "ssh", PRIMARY),
                                     (other, "ssh", "")):
            with self.subTest(url=url, provider=provider, ngrok=ngrok):
                self.push.reset_mock()
                self.assertIs(state.publish(url, provider, ngrok), True)
                self.push.assert_called_once()
                payload = self.push.call_args.args[0]
                self.assertEqual((payload["active_url"], payload["provider"],
                                  payload["ngrok_url"]), (url, provider, ngrok))

    def test_failed_push_returns_false_and_does_not_throttle_retry(self):
        self.push.side_effect = [RuntimeError("push failed"), None]
        self.assertIs(state.publish(PRIMARY, "ngrok"), False)
        self.assertIs(state.publish(PRIMARY, "ngrok"), True)
        self.assertEqual(self.push.call_count, 2)


if __name__ == "__main__":
    unittest.main()
