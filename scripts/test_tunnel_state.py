"""Exercise tunnel publication without contacting Git or a live tunnel."""
from contextlib import ExitStack, redirect_stdout
from datetime import datetime, timedelta, timezone
from io import StringIO
import json
from pathlib import Path
import tempfile
import subprocess
import unittest
from unittest.mock import patch

if __package__:
    from . import tunnel_state as state
else:
    import tunnel_state as state


ACTIVE = "https://bridge.example.com"
PRIMARY = "https://primary.example.com"


class AuthorityTests(unittest.TestCase):
    def test_generation_rules(self):
        for legacy in (None, {}, {"active_url": ACTIVE}):
            self.assertTrue(state._authority_allows(legacy, "", 0))
        remote = {"machine_id": "new", "generation": 3}
        for owner, generation, expected in [
                ("", 8, False), ("old", 2, False), ("old", 3, False), ("old", 4, True),
                ("new", 2, False), ("new", 3, True), ("new", 4, True)]:
            with self.subTest(owner=owner, generation=generation):
                self.assertEqual(state._authority_allows(remote, owner, generation), expected)

    def test_push_checks_even_matching_tip_before_worktree(self):
        oid = "a" * 40
        for body in (b'{"machine_id":"new","generation":3}', b'{', b'null', None):
            def run(cmd, **kwargs):
                op = cmd[cmd.index("push.followTags=false") + 1]
                calls.append(op)
                data = {"rev-parse": oid.encode(), "ls-remote": oid.encode(), "fetch": b"",
                        "ls-tree": f"100644 blob {oid}\t{state.FILE}\0".encode(), "show": body}
                return state.subprocess.CompletedProcess(cmd, int(data[op] is None), data[op])
            calls = []
            with patch.object(state.subprocess, "run", run), self.assertRaises(state._Failure):
                state._push({"machine_id": "old", "generation": 3})
            self.assertEqual(calls, ["rev-parse", "ls-remote", "fetch", "ls-tree", "show"])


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

    def test_legacy_no_authority(self):
        self.assertTrue(state.publish(ACTIVE, "tailscale"))
        self.assertEqual(set(self.read_status()), {"active_url", "provider", "updated_at_kst", "ngrok_url"})

    def test_cli_authority(self):
        args = ["--publish", "--url", ACTIVE, "--provider", "tailscale", "--generation", "2"]
        self.assertEqual(state.main(args), 1)
        self.assertEqual(state.main(args + ["--machine-id", "m-pc1"]), 0)
        data = self.push.call_args.args[0]
        self.assertEqual((data["machine_id"], data["generation"]), ("m-pc1", 2))
        self.assertEqual(self.read_status(), data)

    def test_load_and_ignore_damaged_authority(self):
        work = state.ROOT / "_work"
        work.mkdir()
        path = work / "server_authority.json"
        path.write_text(json.dumps(dict(machine_id="pc", generation=4)), encoding="utf-8-sig")
        self.assertTrue(state.publish(ACTIVE, "ssh"))
        self.assertEqual(self.read_status()["generation"], 4)
        for invalid in ("{", "{}", '{"machine_id":"bad id","generation":1}'):
            path.write_text(invalid)
            self.assertTrue(state.publish(ACTIVE, "ssh"))
            self.assertEqual(len(self.read_status()), 4)

    def test_authority_cache(self):
        for name, gen in (("a", 1), ("a", 1), ("a", 2), ("b", 2)):
            self.assertTrue(state.publish(ACTIVE, "ssh", "", name, gen))
        self.assertEqual(self.push.call_count, 3)

    def test_invalid_authority(self):
        for name, gen in (("a b", 2), ("a"*65, 1), ("a", -1), ("a", True), ("a", 1.5), (None, 0)):
            self.assertFalse(state.publish(ACTIVE, "ssh", "", name, gen))
        self.push.assert_not_called()

    def test_pending_blocks_automatic_publication(self):
        gate = state.ROOT / "_work/migration/publish.pending"
        gate.parent.mkdir(parents=True)
        gate.touch()
        self.assertFalse(state.publish(ACTIVE, "ssh"))
        self.push.assert_not_called()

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


class TunnelBranchTests(unittest.TestCase):
    """Local, isolated temporary repositories; never a network remote."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.remote = self.base / "remote.git"
        self.source = self.base / "seed"
        self.local = self.base / "local"
        self.git("init", "--bare", str(self.remote), cwd=self.base)
        self.git("init", str(self.source), cwd=self.base)
        # _push now parses the remote file as JSON for the authority check.
        (self.source / state.FILE).write_bytes(b"{}")
        (self.source / "noncf_tunnel.json").write_bytes(b"companion")
        self.git("add", ".", cwd=self.source)
        self.git("commit", "-m", "seed", cwd=self.source)
        self.git("push", str(self.remote), "HEAD:refs/heads/tunnel-state", cwd=self.source)
        self.git("init", str(self.local), cwd=self.base)
        (self.local / "_work").mkdir()
        self.git("remote", "add", "origin", str(self.remote), cwd=self.local)
        root = patch.object(state, "ROOT", self.local)
        root.start()
        self.addCleanup(root.stop)

    def git(self, *args, cwd):
        return subprocess.check_output(
            ["git", "-c", "user.name=Tunnel Test", "-c",
             "user.email=bot@example.invalid", "-c", "commit.gpgSign=false",
             "-c", "core.hooksPath=/dev/null", *args],
            cwd=cwd, stderr=subprocess.PIPE,
        )

    def update_seed(self, *args):
        self.git(*args, cwd=self.source)
        self.git("commit", "-m", "change", cwd=self.source)
        self.git("push", str(self.remote), "HEAD:refs/heads/tunnel-state", cwd=self.source)

    def test_companion_blob_preserved(self):
        old_companion = self.git("rev-parse", "tunnel-state:noncf_tunnel.json", cwd=self.remote)
        payload = {"active_url": ACTIVE}
        state._push(payload)
        self.assertEqual(self.git("show", "tunnel-state:bridge_tunnel.json", cwd=self.remote),
                         json.dumps(payload).encode() + b"\n")
        self.assertEqual(self.git("rev-parse", "tunnel-state:noncf_tunnel.json", cwd=self.remote),
                         old_companion)

    def test_unrelated_entry_rejected(self):
        (self.source / "unrelated").write_bytes(b"unexpected")
        self.update_seed("add", "unrelated")
        with self.assertRaisesRegex(state._Failure, "unexpected branch contents"):
            state._push({"active_url": ACTIVE})

    def test_companion_symlink_rejected(self):
        oid = self.git("rev-parse", "HEAD:noncf_tunnel.json", cwd=self.source).decode().strip()
        self.update_seed("update-index", "--cacheinfo", f"120000,{oid},noncf_tunnel.json")
        with self.assertRaisesRegex(state._Failure, "unexpected branch contents"):
            state._push({"active_url": ACTIVE})

    def test_companion_optional(self):
        self.update_seed("rm", "noncf_tunnel.json")
        state._push({"active_url": ACTIVE})

    def test_bridge_required(self):
        self.update_seed("rm", state.FILE)
        with self.assertRaisesRegex(state._Failure, "unexpected branch contents"):
            state._push({"active_url": ACTIVE})


if __name__ == "__main__":
    unittest.main()
