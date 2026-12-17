import tempfile
import unittest
from pathlib import Path

import office_tunnel_failover as f

CF = "https://test-office.trycloudflare.com"


class Failover(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.status = {f.LOCAL: "ok", f.NGROK: "quota", CF: "ok"}
        self.launches = []
        self.restarts = []
        self.m = f.Manager(self.root, self.status.get, self.launch,
                           lambda: self.restarts.append(True), lambda: 1000)

    def launch(self):
        self.launches.append(True)
        return CF

    def active(self):
        return (self.root / f.URL_FILE).read_text().strip()

    def test_quota_to_fallback_back_to_primary_and_reuse(self):
        self.assertEqual(self.m.tick(enable=True)["provider"], "cloudflared")
        self.assertEqual(self.active(), CF)
        self.status[f.NGROK] = "ok"
        self.assertEqual(self.m.tick()["provider"], "ngrok")
        self.assertEqual(self.active(), f.NGROK)
        self.status[f.NGROK] = "forbidden"
        self.assertEqual(self.m.tick()["provider"], "cloudflared")
        self.assertEqual(self.launches, [True])

    def test_unhealthy_candidate_not_published_and_backoff(self):
        self.status[f.NGROK] = "ok"
        self.m.tick(enable=True)
        self.status.update({f.NGROK: "quota", CF: "down"})
        self.assertEqual(self.m.tick()["status"], "unavailable")
        self.assertEqual(self.active(), f.NGROK)
        self.m.tick()
        self.assertEqual(self.launches, [True])

    def test_disabled_and_local_unhealthy(self):
        self.assertEqual(self.m.tick()["status"], "disabled")
        self.status[f.LOCAL] = "down"
        self.assertEqual(self.m.tick(enable=True)["status"], "local_down")
        self.assertFalse(self.launches)
        self.assertFalse((self.root / f.URL_FILE).exists())

    def test_adopt_existing_fallback_without_starting_duplicate(self):
        (self.root / f.URL_FILE).write_text(CF)
        self.assertEqual(self.m.tick(enable=True)["url"], CF)
        self.assertFalse(self.launches)

    def test_offline_only_restarts_primary_after_fallback(self):
        self.status[f.NGROK] = "offline"
        self.m.ensure_ngrok = lambda: self.restarts.append(self.active())
        self.m.tick(enable=True)
        self.m.tick()
        self.assertEqual(self.restarts, [CF])

    def test_probe_classification(self):
        right = b'{"ok":true,"service":"mungchi-pc-office-bridge"}'
        self.assertEqual(f.classify(200, "", right), "ok")
        self.assertEqual(f.classify(200, "", b'{"ok":true}'), "invalid")
        self.assertEqual(f.classify(403, "ERR_NGROK_725", b""), "quota")
        self.assertEqual(f.classify(403, "", b"ERR_NGROK_725"), "quota")
        self.assertEqual(f.classify(403, "", b""), "forbidden")
        self.assertEqual(f.classify(404, "ERR_NGROK_3200", b""), "offline")
