import tempfile
import unittest
import unittest.mock
from pathlib import Path

import office_tunnel_failover as f

CF = "https://test-office.trycloudflare.com"
TS = "https://test-pc.tail0000.ts.net"


class Failover(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.status = {f.LOCAL: "ok", f.NGROK: "quota", CF: "ok"}
        self.launches = []
        self.restarts = []
        self.ts_recovers = []
        self.now = 1000
        self.ts = ""  # Tailscale unavailable unless a test turns it on.
        self.m = f.Manager(self.root, self.status.get, self.launch,
                           lambda: self.restarts.append(True), lambda: self.now,
                           tailscale=lambda: self.ts,
                           ensure_tailscale=lambda: self.ts_recovers.append(True))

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

    def test_priority_tailscale_then_ngrok_then_cloudflare(self):
        self.ts = TS
        self.status.update({TS: "ok", f.NGROK: "ok"})
        self.assertEqual(self.m.tick(enable=True)["provider"], "tailscale")
        self.assertEqual(self.active(), TS)
        self.status[TS] = "down"
        self.assertEqual(self.m.tick()["provider"], "ngrok")
        self.assertEqual(self.active(), f.NGROK)
        self.status[f.NGROK] = "quota"
        self.assertEqual(self.m.tick()["provider"], "cloudflared")
        self.assertEqual(self.active(), CF)
        self.status[TS] = "ok"
        self.assertEqual(self.m.tick()["provider"], "tailscale")
        self.assertEqual(self.active(), TS)

    def test_dead_tailscale_address_is_not_kept_when_nothing_answers(self):
        self.ts = TS
        self.status.update({TS: "ok"})
        self.m.tick(enable=True)
        self.status.update({TS: "down", CF: "down"})
        state = self.m.tick()
        self.assertEqual((state["status"], state["provider"]), ("unavailable", ""))

    def test_tailscale_active_still_recovers_offline_ngrok(self):
        self.ts = TS
        self.status.update({TS: "ok", f.NGROK: "offline"})
        self.m.tick(enable=True)
        self.m.tick()
        self.assertEqual(self.restarts, [True])
        self.assertFalse(self.launches)

    def test_tailscale_origin_validation(self):
        self.assertEqual(f.health("https://evil.example.com"), "invalid")
        self.assertEqual(f.health("https://ts.net.evil.example.com"), "invalid")
        with unittest.mock.patch.dict(f.os.environ, {"TAILSCALE_FUNNEL_URL": TS + "/"}):
            self.assertEqual(f.tailscale_url(self.root), TS)
        with unittest.mock.patch.dict(f.os.environ, {"TAILSCALE_FUNNEL_URL": "https://x.example.com"}):
            self.assertEqual(f.tailscale_url(self.root), "")

    def test_find_tailscale_windows_default_paths_and_missing(self):
        pf = self.root / "pf"
        pf86 = self.root / "pf86"
        local = self.root / "local"
        env = {"ProgramFiles": str(pf), "ProgramFiles(x86)": str(pf86), "LOCALAPPDATA": str(local)}
        with unittest.mock.patch.object(f.shutil, "which", return_value=None), \
             unittest.mock.patch.object(f.os, "name", "nt"), \
             unittest.mock.patch.dict(f.os.environ, env, clear=False):
            self.assertIsNone(f.find_tailscale())
            local_exe = local / "Tailscale" / "tailscale.exe"
            local_exe.parent.mkdir(parents=True)
            local_exe.write_text("", encoding="utf-8")
            self.assertEqual(f.find_tailscale(), str(local_exe))
            pf86_exe = pf86 / "Tailscale" / "tailscale.exe"
            pf86_exe.parent.mkdir(parents=True)
            pf86_exe.write_text("", encoding="utf-8")
            self.assertEqual(f.find_tailscale(), str(pf86_exe))
            pf_exe = pf / "Tailscale" / "tailscale.exe"
            pf_exe.parent.mkdir(parents=True)
            pf_exe.write_text("", encoding="utf-8")
            self.assertEqual(f.find_tailscale(), str(pf_exe))

    def test_find_tailscale_posix_default_paths(self):
        existing = {"/opt/homebrew/bin/tailscale"}
        with unittest.mock.patch.object(f.shutil, "which", return_value=None), \
             unittest.mock.patch.object(f.os, "name", "posix"), \
             unittest.mock.patch.object(Path, "is_file", lambda p: p.as_posix() in existing):
            self.assertEqual(Path(f.find_tailscale()).as_posix(), "/opt/homebrew/bin/tailscale")
            existing.add("/Applications/Tailscale.app/Contents/MacOS/Tailscale")
            self.assertEqual(Path(f.find_tailscale()).as_posix(),
                             "/Applications/Tailscale.app/Contents/MacOS/Tailscale")
            existing.clear()
            existing.add("/usr/local/bin/tailscale")
            self.assertEqual(Path(f.find_tailscale()).as_posix(), "/usr/local/bin/tailscale")
            existing.clear()
            self.assertIsNone(f.find_tailscale())

    def test_tailscale_url_uses_fallback_path_when_which_is_none(self):
        pf = self.root / "pf"
        exe = pf / "Tailscale" / "tailscale.exe"
        exe.parent.mkdir(parents=True)
        exe.write_text("", encoding="utf-8")
        fake_proc = unittest.mock.Mock(stdout=b'{"Self":{"DNSName":"yg-zephrus.tail55ce92.ts.net."}}')
        env = {"TAILSCALE_FUNNEL_URL": "", "ProgramFiles": str(pf),
               "ProgramFiles(x86)": str(self.root / "empty86"),
               "LOCALAPPDATA": str(self.root / "empty_local")}
        with unittest.mock.patch.object(f.shutil, "which", return_value=None), \
             unittest.mock.patch.object(f.os, "name", "nt"), \
             unittest.mock.patch.dict(f.os.environ, env, clear=False), \
             unittest.mock.patch.object(f.subprocess, "run", return_value=fake_proc) as run:
            self.assertEqual(f.tailscale_url(self.root), "https://yg-zephrus.tail55ce92.ts.net")
            self.assertEqual(run.call_args.args[0], [str(exe), "status", "--json"])
            exe.unlink()
            self.assertEqual(f.tailscale_url(self.root), "")

    def test_probe_classification(self):
        right = b'{"ok":true,"service":"mungchi-pc-office-bridge"}'
        self.assertEqual(f.classify(200, "", right), "ok")
        self.assertEqual(f.classify(200, "", b'{"ok":true}'), "invalid")
        self.assertEqual(f.classify(403, "ERR_NGROK_725", b""), "quota")
        self.assertEqual(f.classify(403, "", b"ERR_NGROK_725"), "quota")
        self.assertEqual(f.classify(403, "", b""), "forbidden")
        self.assertEqual(f.classify(404, "ERR_NGROK_3200", b""), "offline")

    def test_tailscale_probe_failure_recovers_and_keeps_priority_one(self):
        self.ts = TS
        self.status.update({TS: "down", f.NGROK: "ok"})

        def recover():
            self.ts_recovers.append(True)
            self.status[TS] = "ok"
            return True

        self.m.ensure_tailscale = recover
        state = self.m.tick(enable=True)
        self.assertEqual(self.ts_recovers, [True])
        self.assertEqual(state["status"], "ok")
        self.assertEqual(state["provider"], "tailscale")
        self.assertEqual(self.active(), TS)
        self.assertFalse(self.launches)
        self.assertNotIn("next_tailscale_attempt", state)

    def test_tailscale_recover_backoff_guard_and_reset_on_ok(self):
        self.ts = TS
        self.status.update({TS: "down", f.NGROK: "ok"})
        first = self.m.tick(enable=True)
        self.assertEqual(self.ts_recovers, [True])
        self.assertEqual(first["next_tailscale_attempt"], 1000 + f.RETRY_SECONDS)
        # Same clock: backoff prevents a second attempt.
        second = self.m.tick()
        self.assertEqual(self.ts_recovers, [True])
        self.assertEqual(second["next_tailscale_attempt"], 1000 + f.RETRY_SECONDS)
        # Just before backoff expiry: still suppressed.
        self.now = 1000 + f.RETRY_SECONDS - 1
        self.m.tick()
        self.assertEqual(self.ts_recovers, [True])
        # At backoff expiry: allowed again.
        self.now = 1000 + f.RETRY_SECONDS
        third = self.m.tick()
        self.assertEqual(self.ts_recovers, [True, True])
        self.assertEqual(third["next_tailscale_attempt"], 1000 + 2 * f.RETRY_SECONDS)
        # Healthy tick clears the backoff field.
        self.status[TS] = "ok"
        recovered = self.m.tick()
        self.assertEqual(recovered["provider"], "tailscale")
        self.assertNotIn("next_tailscale_attempt", recovered)

    def test_tailscale_recover_failure_falls_back_to_ngrok_then_cloudflare(self):
        self.ts = TS
        self.status.update({TS: "down", f.NGROK: "ok", CF: "ok"})
        state_ngrok = self.m.tick(enable=True)
        self.assertEqual(self.ts_recovers, [True])
        self.assertEqual(state_ngrok["provider"], "ngrok")
        self.assertEqual(self.active(), f.NGROK)
        self.assertFalse(self.launches)
        self.status[f.NGROK] = "quota"
        state_cf = self.m.tick()
        self.assertEqual(state_cf["provider"], "cloudflared")
        self.assertEqual(self.active(), CF)
        self.assertEqual(self.launches, [True])

    def test_recover_tailscale_command_and_failure_modes(self):
        exe = r"C:\Program Files\Tailscale\tailscale.exe"
        ok_proc = unittest.mock.Mock(returncode=0)
        with unittest.mock.patch.object(f, "find_tailscale", return_value=exe), \
             unittest.mock.patch.object(f.subprocess, "run", return_value=ok_proc) as run:
            self.assertTrue(f.recover_tailscale())
            self.assertEqual(run.call_args.args[0], [exe, "funnel", "--bg", "8765"])
            kwargs = run.call_args.kwargs
            self.assertIs(kwargs["stdin"], f.subprocess.DEVNULL)
            self.assertIs(kwargs["stdout"], f.subprocess.DEVNULL)
            self.assertIs(kwargs["stderr"], f.subprocess.DEVNULL)
            self.assertEqual(kwargs["timeout"], 12)
            self.assertEqual(kwargs["creationflags"], getattr(f.subprocess, "CREATE_NO_WINDOW", 0))

        with unittest.mock.patch.object(f, "find_tailscale", return_value=None), \
             unittest.mock.patch.object(f.subprocess, "run") as run:
            self.assertFalse(f.recover_tailscale())
            run.assert_not_called()

        with unittest.mock.patch.object(f, "find_tailscale", return_value=exe), \
             unittest.mock.patch.object(f.subprocess, "run", side_effect=f.subprocess.TimeoutExpired(exe, 12)):
            self.assertFalse(f.recover_tailscale())

        with unittest.mock.patch.object(f, "find_tailscale", return_value=exe), \
             unittest.mock.patch.object(f.subprocess, "run", side_effect=OSError("boom")):
            self.assertFalse(f.recover_tailscale())

        fail_proc = unittest.mock.Mock(returncode=1)
        with unittest.mock.patch.object(f, "find_tailscale", return_value=exe), \
             unittest.mock.patch.object(f.subprocess, "run", return_value=fail_proc):
            self.assertFalse(f.recover_tailscale())
