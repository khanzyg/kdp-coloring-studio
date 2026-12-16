"""Exercise the HTTP route on an ephemeral office using a real, scripted runner child."""
from __future__ import annotations

import ctypes
from dataclasses import replace
import http.client
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from uuid import uuid4

import office_routes
import office_loop
import pc_office_server as office


TEST_RUNNER_ENV = "COUNCIL_LOOP_TEST_RUNNER"
DEFAULT_RUNNER = Path.home() / ".agents/skills/council-loop/scripts/council_runner.py"
# Keep the real parser, stdout protocol, artifacts and loopback board client. Replace
# the provider factory with the runner's own --fake implementation before main().
STUB = r"""
import importlib.util
import json
import os
from pathlib import Path
import signal
import sys
import time
from urllib.parse import urlsplit

sys.dont_write_bytecode = True
source = Path(RUNNER_PATH)
sys.path.insert(0, str(source.parent))
spec = importlib.util.spec_from_file_location("council_runner", source)
runner = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = runner
spec.loader.exec_module(runner)

here = Path(__file__).parent
args = runner.parse_args(sys.argv[1:])
assert args.stream_events and args.json
assert urlsplit(args.board_url).hostname == "127.0.0.1"
assert args.board_token_env == "COUNCIL_BOARD_TOKEN"
assert args.board_token and args.board_token not in str(sys.argv)
assert args.board_final == "always"

script = runner.fake_factory(here / "fake.json")
live = runner.make_adapter
def factory(speaker, options):
    reply = script(speaker, options)
    def answer(prompt, timeout, repair=False):
        artifacts = Path(options.artifacts)
        (artifacts / "observed-argv.json").write_text(json.dumps(sys.argv[1:]))
        if options.topic in ("cancel", "crash") and speaker == "gemini":
            # Keep the real session, Job Object, marker handshake and worker.
            # Replace only the external provider executable with an offline CLI.
            signal.signal(signal.SIGINT, signal.SIG_IGN)
            argv = [sys.executable, str(here / "offline_cli.py"), str(artifacts / "pids.json")]
            runner._WORKER_CODE = (
                "import os,runpy,sys; sys.path.insert(0,os.path.dirname(sys.argv[1])); "
                "f=runpy.run_path(sys.argv[1])['_runtime_worker']; "
                "f.__globals__['_cli_command']=lambda *args: " + repr(argv) + "; raise SystemExit(f())")
            return live(speaker, options)(prompt, timeout, repair=repair)
        if options.topic in ("gated", "cancel", "busy"):
            deadline = time.monotonic() + 10
            while not (here / ("release-" + speaker)).exists():
                if time.monotonic() >= deadline:
                    raise RuntimeError("fixture gate timeout")
                time.sleep(0.025)
        return reply(prompt, timeout, repair=repair)
    return answer

runner.make_adapter = factory
raise SystemExit(runner.main())
"""

OFFLINE_CLI = """
import json, os, subprocess, sys, time
from pathlib import Path
child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
Path(sys.argv[1]).write_text(json.dumps([os.getppid(), os.getpid(), child.pid]))
child.wait()
"""


def process_alive(pid):
    if os.name == "nt":
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.restype = ctypes.c_void_p
        handle = kernel.OpenProcess(0x00100000, False, pid)
        if not handle:
            if ctypes.get_last_error() == 87:
                return False
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            return kernel.WaitForSingleObject(ctypes.c_void_p(handle), 0) == 258
        finally:
            kernel.CloseHandle(ctypes.c_void_p(handle))
    if sys.platform.startswith("linux") and Path("/proc/self/stat").is_file():
        try:
            raw = Path(f"/proc/{pid}/stat").read_bytes()
        except FileNotFoundError:
            return False
        return raw.rsplit(b")", 1)[1].split()[0] != b"Z"
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    status = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True)
    if status.returncode or not status.stdout.strip():
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        raise RuntimeError(f"Cannot inspect live PID {pid}: ps exited {status.returncode}")
    return not status.stdout.strip().startswith(b"Z")


class BridgeLoopPolicyTests(unittest.TestCase):
    def test_default_adapter_only_changes_model_prompt(self):
        source = '''\
import json
from types import SimpleNamespace
class Meeting:
    def prompt(self, turn, broadcast):
        return self.args.topic
def main(argv):
    meeting = Meeting()
    meeting.args = SimpleNamespace(topic=argv[argv.index('--topic') + 1],
                                   tools_profile=argv[argv.index('--tools-profile') + 1])
    print(json.dumps({'topic': meeting.args.topic, 'profile': meeting.args.tools_profile,
                      'prompt': meeting.prompt(None, None)}))
    return 0
'''
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"COUNCIL_LOOP_RUNNER": ""}):
            runner = Path(tmp) / "fixture.py"
            runner.write_text(source, encoding="utf-8")
            for profile in "read", "write":
                with self.subTest(profile=profile):
                    loop = office_loop.validate({"topic": "원래 안건", "tools_profile": profile}, 8000, "")
                    loop = replace(loop, runner=runner)
                    argv = loop.argv({"timeout": 300, "artifacts": tmp}, 0)
                    cmd = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", timeout=10)
                    self.assertEqual(cmd.returncode, 0, cmd.stderr)
                    data = json.loads(cmd.stdout)
                    self.assertEqual(data["topic"], "원래 안건")
                    self.assertEqual(data["profile"], profile)
                    self.assertIn("직원을 자동 배정", data["prompt"])
                    self.assertEqual("--resolve-tier" in data["prompt"], profile == "write")
                    self.assertTrue(data["prompt"].endswith(data["topic"]))

    def test_incompatible_default_runner_fails_without_changing_custom_runner(self):
        with tempfile.TemporaryDirectory() as tmp:
            runner = Path(tmp) / "fixture.py"
            runner.write_text("def main(argv): return 0\n", encoding="utf-8")
            with patch.dict(os.environ, {"COUNCIL_LOOP_RUNNER": ""}):
                loop = office_loop.validate({"topic": "원래 안건"}, 8000, "")
            loop = replace(loop, runner=runner)
            argv = loop.argv({"timeout": 300, "artifacts": tmp}, 0)
            cmd = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", timeout=10)
            self.assertEqual(cmd.returncode, 78)
            self.assertIn("Meeting.prompt", cmd.stderr)
            with patch.dict(os.environ, {"COUNCIL_LOOP_RUNNER": str(runner)}):
                custom_loop = office_loop.validate({"topic": "원래 안건"}, 8000, "")
            custom_argv = custom_loop.argv({"timeout": 300, "artifacts": tmp}, 0)
            self.assertEqual(custom_argv[3], str(runner))
            self.assertEqual(custom_argv[custom_argv.index("--topic") + 1], "원래 안건")

class RunnerPinTests(unittest.TestCase):
    @unittest.skipUnless(DEFAULT_RUNNER.is_file(), "설치된 순차 러너 필요")
    def test_bridge_child_pins_model_and_preserves_runner(self):
        from office_loop import validate
        from office_loop_runner import load_runner
        from hashlib import sha256
        before = sha256(DEFAULT_RUNNER.read_bytes()).digest()
        for path in ("", str(DEFAULT_RUNNER)):
            with self.subTest(explicit=bool(path)), tempfile.TemporaryDirectory() as folder, patch.dict(
                os.environ, {"COUNCIL_LOOP_RUNNER": path, office_loop.TOKEN_ENV: "fixture-only"}
            ):
                loop = validate({"topic": "fixture", "participants": ["codex", "claude"]}, 200, "")
                argv = loop.argv({"timeout": 900, "artifacts": str(Path(folder) / "dry")}, 0)
                self.assertIn("-B", argv)
                self.assertIn(str(Path(office_loop.office_loop_worker.__file__).resolve()), argv)
                self.assertIn(str(DEFAULT_RUNNER), argv)
                process = subprocess.run([*argv, "--dry-run"], capture_output=True,
                                         text=True, encoding="utf-8", timeout=10)
                self.assertEqual(process.returncode, 0, process.stderr)
                result = json.loads(process.stdout.splitlines()[-1])
                self.assertEqual(result["status"], "dry-run")
                self.assertEqual(result["requested_models"]["codex"], "gpt-6.3-astra")
                self.assertFalse(result["turns"])
        runner = load_runner()
        self.assertEqual(runner._CLI_MODELS["codex"], "gpt-6.3-astra")
        with tempfile.TemporaryDirectory() as folder:
            for write in (False, True):
                cmd = runner._cli_command("codex", write, office.local_council, Path(folder))
                self.assertEqual(cmd[cmd.index("--model") + 1], "gpt-6.3-astra")
                self.assertIn('model_reasoning_effort="high"', cmd)
                if not write:
                    self.assertEqual(cmd[cmd.index("--sandbox") + 1], "read-only")
        self.assertEqual(sha256(DEFAULT_RUNNER.read_bytes()).digest(), before)

    @unittest.skipUnless(DEFAULT_RUNNER.is_file(), "설치된 순차 러너 필요")
    def test_provider_subprocess_inherits_codex_pin(self):
        from office_loop_runner import load_runner

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            probe = root / "probe.py"
            probe.write_text(
                "import json, sys\n"
                "print(json.dumps({'argv': sys.argv[1:], 'prompt': sys.stdin.read()}))\n",
                encoding="utf-8",
            )
            launcher = str(Path(sys.executable).with_suffix("")) if os.name == "nt" else sys.executable
            transport = root / "transport.py"
            transport.write_text(
                "from local_council import exec_spec as real_exec_spec\n"
                "def exec_spec(speaker, spec):\n"
                "    command = real_exec_spec(speaker, spec)['cmd']\n"
                f"    return {{'cmd': [{launcher!r}, {str(probe)!r}, *command[1:]]}}\n",
                encoding="utf-8",
            )
            runner = load_runner()
            request = {"speaker": "codex", "write": True, "source": str(transport),
                       "prompt": "offline prompt", "timeout": 10}
            stdout, stderr, status = runner._invoke_provider(request, 10)
            self.assertEqual(status, 0, stderr)
            row = json.loads(stdout)
            argv = row["argv"]
            self.assertEqual(argv[argv.index("--model") + 1], "gpt-6.3-astra")
            self.assertIn('model_reasoning_effort="high"', argv)
            self.assertEqual(argv[argv.index("--sandbox") + 1], "danger-full-access")
            self.assertEqual(row["prompt"], "offline prompt")


class LoopTests(unittest.TestCase):
    def setUp(self):
        runner = Path(os.environ.get(TEST_RUNNER_ENV) or DEFAULT_RUNNER).resolve()
        self.assertTrue(runner.is_file(),
                        f"Council runner not found at {runner}. Install the council-loop skill "
                        f"or set {TEST_RUNNER_ENV} to a compatible council_runner.py.")
        self.tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(self.tmp)
        stub = self.root / "stub.py"
        stub.write_text(STUB.replace("RUNNER_PATH", repr(str(runner)), 1), encoding="utf-8")
        (self.root / "offline_cli.py").write_text(OFFLINE_CLI, encoding="utf-8")
        fake = {}
        for speaker, target in (("codex", "gemini"), ("gemini", "codex")):
            meta = {"next_target": target, "intent": "agree", "summary": speaker + " summary",
                    "done": True, "open_issues": []}
            fake[speaker] = [{"text": speaker + " evidence", "meta": meta}]
        (self.root / "fake.json").write_text(json.dumps(fake))
        self.enterContext(patch.dict(os.environ, {"COUNCIL_LOOP_RUNNER": str(stub)}))
        self.enterContext(patch.object(tempfile, "tempdir", self.tmp))
        self.secret = uuid4().hex
        self.server = self.enterContext(office.OfficeBridgeServer(
            ("127.0.0.1", 0), office.BridgeHandler, token=self.secret, presets={key: {"cmd": ["fixture-only"], "label": office.AGENT_LABELS[key]} for key in office.AGENT_ORDER},
            token_file=None, tunnel_file=None, state_file=self.root / "state.json",
            projects=office.ProjectRegistry(None, None), inbox_dir=self.root / "inbox",
            callers_file=self.root / "callers.json", board_file=self.root / "board.json",
            save_minutes_enabled=False))
        self.tokens = {role: self.server.callers.add(role, role, "", role)[0]
                       for role in ("read", "council", "exec")}
        self.thread = threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True)
        self.thread.start()
        self.addCleanup(self.stop)

    def stop(self):
        for job in self.server.jobs.running():
            self.server.jobs.cancel(job["job_id"])
        self.server.shutdown()
        self.thread.join(5)

    def call(self, method, path, body=None, role="exec"):
        conn = http.client.HTTPConnection(*self.server.server_address, timeout=5)
        try:
            conn.request(method, path, json.dumps(body) if body is not None else None, {
                "Authorization": "Bearer " + self.tokens[role], "Content-Type": "application/json",
                "X-Forwarded-For": "192.0.2.1"})
            response = conn.getresponse()
            return response.status, json.load(response)
        finally:
            conn.close()

    def submit(self, topic="fast", role="exec", **options):
        return self.call("POST", "/api/loop", dict({"topic": topic,
                         "participants": ["codex", "gemini"]}, **options), role)

    def start(self, *args, **options):
        status, data = self.submit(*args, **options)
        self.assertEqual(status, 202, data)
        return data["job_id"]

    def snapshot(self, jid):
        status, job = self.call("GET", "/jobs/" + jid)
        self.assertEqual(status, 200, job)
        return job

    def wait(self, probe):
        until = time.monotonic() + 8
        while time.monotonic() < until:
            value = probe()
            if value:
                return value
            time.sleep(0.035)
        self.fail("Timed out waiting for " + probe.__name__)

    def done(self, jid):
        def terminal():
            job = self.snapshot(jid)
            return job if job["status"] not in ("queued", "running") else None
        return self.wait(terminal)

    def test_route_table(self):
        route, = [r for r in office_routes.ROUTES if r.pattern == "/api/loop"]
        self.assertEqual((route.methods, route.kind, route.handler, route.group),
                         (("POST",), "exact", "_handle_loop", "jobs"))

    def test_bad_request(self):
        for body, code in [
            ({}, "topic_required"), ({"mode": "other"}, "bad_mode"),
            ({"participants": ["codex"]}, "bad_participants"),
            ({"participants": ["codex", "gemini", "grok", "claude", "unknown"]}, "bad_participants"),
            ({"participants": ["codex", "codex"]}, "bad_participants"),
            ({"max_rounds": 13}, "bad_rounds"), ({"turn_timeout": 30}, "bad_turn_timeout"),
            ({"turn_timeout": 601}, "bad_turn_timeout"), ({"timeout": 901}, "bad_timeout"),
        ]:
            with self.subTest(body=body):
                status, data = self.call("POST", "/api/loop", {"topic": "fast", **body} if body else {})
                self.assertEqual((status, data.get("error")), (400, code))

    def test_caller_roles(self):
        self.assertEqual(self.submit(role="read")[0], 403)
        self.assertEqual(self.submit(role="council", tools_profile="write")[0], 403)
        for role, profile in (("council", "read"), ("exec", "write")):
            job = self.done(self.start(role=role, tools_profile=profile))
            self.assertEqual(job["outcome"], "success", job)

    def test_live_turns_and_open_board(self):
        jid = self.start("gated", mode="relay", timeout=150, board_title="Fixture title")
        def active_turn(name):
            job = self.snapshot(jid)
            if job["status"] == "running" and any(e["type"] == "agent.progress"
                    for e in job["events"]) and name in json.dumps(
                        [e for e in job["events"] if e["type"] == "agent.progress"]):
                return job
        first = self.wait(lambda: active_turn("codex"))
        first_live = self.call("GET", "/api/live?job_id=" + jid)[1]
        (self.root / "release-codex").touch()
        second = self.wait(lambda: active_turn("gemini"))
        second_live = self.call("GET", "/api/live?job_id=" + jid)[1]
        self.assertGreater(second["rev"], first["rev"])
        self.assertGreater(second_live["rev"], first_live["rev"])
        self.assertNotEqual(first_live["timeline"], second_live["timeline"])
        (self.root / "release-gemini").touch()
        job = self.done(jid)
        self.assertEqual((job["kind"], job["outcome"]), ("loop", "success"), job)
        result = job["loop_result"]
        self.assertEqual((result["status"], result["mode"], result["turns"], result["participants"]),
                         ("consensus", "relay", 2, ["codex", "gemini"]))
        self.assertTrue({"brake", "non_sequential_direct_jumps", "fallbacks", "board_id"} <= result.keys())
        topic = self.server.board.get_topic(result["board_id"])
        self.assertEqual((topic["title"], topic["status"]), ("Fixture title", "open"))
        self.assertEqual(len(topic["messages"]), 3)  # Two turns and the final summary.
        self.assertEqual(sum(m["text"].startswith("회의 결과") for m in topic["messages"]), 1)
        self.assertTrue(topic["messages"][-1]["text"].startswith("회의 결과"))
        argv = json.loads((Path(job["artifacts"]) / "observed-argv.json").read_text())
        self.assertEqual(argv[argv.index("--meeting-timeout") + 1], "120")
        self.assertEqual(argv[argv.index("--board-url") + 1], f"http://127.0.0.1:{self.server.server_port}")

    def test_cancel_stops_child_and_grandchild_and_preserves_artifacts(self):
        (self.root / "release-codex").touch()
        _, board = self.call("POST", "/api/board", {"title": "cancel", "body": "test"})
        board_id = board["topic"]["id"]
        jid = self.start("cancel", board_id=board_id)
        artifact_dir = Path(self.wait(lambda: self.snapshot(jid).get("artifacts")))
        pids_file = artifact_dir / "pids.json"
        self.wait(lambda: pids_file.is_file() and pids_file.stat().st_size)
        partial = artifact_dir / "turns.partial.jsonl"
        def read_events():
            if partial.is_file():
                return [json.loads(line) for line in partial.read_text(encoding="utf-8").splitlines()]
            return []
        self.wait(lambda: any(e["type"] == "agent.progress" and "gemini" in json.dumps(e)
                              for e in self.snapshot(jid)["events"]))
        adapter, provider, grandchild = json.loads(pids_file.read_text())
        marker = artifact_dir / ".council-run"
        active = json.loads(marker.read_text())
        self.assertEqual(active["adapter_pid"], adapter)
        pids = [active["runner_pid"], adapter, provider, grandchild]
        self.assertEqual(len(set(pids)), 4)
        self.assertTrue(all(process_alive(pid) for pid in pids))
        messages = self.server.board.get_topic(board_id)["messages"]
        self.assertEqual(len(messages), 1)
        if os.name != "nt":
            self.assertEqual(os.getsid(pids[0]), pids[0])
            self.assertEqual([os.getsid(pid) for pid in pids[1:]], [adapter] * 3)
        status, _ = self.call("POST", "/jobs/" + jid + "/cancel", {})
        self.assertEqual(status, 200)
        self.wait(lambda: not any(process_alive(pid) for pid in pids))
        job = self.snapshot(jid)
        self.assertEqual((job["status"], job["outcome"]), ("canceled", "canceled"))
        topic = self.server.board.get_topic(board_id)
        self.assertEqual((topic["status"], topic["messages"]), ("open", messages))
        self.assertEqual(Path(job["artifacts"]), artifact_dir)
        self.assertTrue((artifact_dir / ".council-run").is_file())
        self.assertIsNone(json.loads(marker.read_text())["adapter_pid"])
        captured = read_events()
        self.assertEqual([(e["step"], e["agent"]) for e in captured],
                         [("turn_start", "codex"), ("turn_end", "codex"), ("turn_start", "gemini")])
        self.assertIn("codex summary", captured[1]["tail"])
        self.assertNotIn(self.secret, partial.read_text(encoding="utf-8"))

    def test_runner_crash_releases_separate_adapter_and_descendants(self):
        jid = self.start("crash")
        directory = Path(self.wait(lambda: self.snapshot(jid).get("artifacts")))
        pids_file = directory / "pids.json"
        self.wait(lambda: pids_file.is_file() and pids_file.stat().st_size)
        pids = json.loads(pids_file.read_text())
        active = json.loads((directory / ".council-run").read_text())
        self.assertEqual(active["adapter_pid"], pids[0])
        self.assertTrue(all(process_alive(pid) for pid in pids))
        os.kill(active["runner_pid"], signal.SIGTERM if os.name == "nt" else signal.SIGKILL)
        self.wait(lambda: not any(process_alive(pid) for pid in pids))
        self.assertEqual(self.done(jid)["outcome"], "failed")
        self.assertIsNone(json.loads((directory / ".council-run").read_text())["adapter_pid"])

    def test_unrelated_adapter_pid_is_ignored(self):
        jid = self.start("crash")
        directory = Path(self.wait(lambda: self.snapshot(jid).get("artifacts")))
        pids_file = directory / "pids.json"
        self.wait(lambda: pids_file.is_file() and pids_file.stat().st_size)
        pids = json.loads(pids_file.read_text())
        marker = directory / ".council-run"
        active = json.loads(marker.read_text())
        with subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"],
                              start_new_session=os.name != "nt") as other:
            try:
                marker.write_text(json.dumps(dict(active, adapter_pid=other.pid)), encoding="utf-8")
                status, _ = self.call("POST", "/jobs/" + jid + "/cancel", {})
                self.assertEqual(status, 200)
                self.wait(lambda: not any(process_alive(pid) for pid in pids))
                self.assertIsNone(other.poll())
                # Child exit precedes the worker's final checkpoint write.
                self.wait(lambda: self.server.jobs.stats()["active"] == 0)
            finally:
                other.kill()

    def test_missing_runner(self):
        path = self.root / "missing.py"
        with patch.dict(os.environ, {"COUNCIL_LOOP_RUNNER": str(path)}):
            status, reply = self.submit()
        self.assertEqual((status, reply.get("error")), (503, "loop_runner_missing"))
        self.assertIn(str(path), reply["detail"])

    def test_existing_board_and_token_absence_from_files_and_live_job(self):
        status, data = self.call("POST", "/api/board", {"title": "Existing", "body": "opening"})
        self.assertEqual(status, 201, data)
        bid = data["topic"]["id"]
        job = self.done(self.start(board_id=bid, start="gemini", timeout=120))
        self.assertEqual(job["loop_result"]["board_id"], bid)
        self.assertEqual(len(self.server.board.get_topic(bid)["messages"]), 3)
        payload = self.call("GET", "/api/live?job_id=" + job["job_id"])[1]
        secret = self.secret.encode()
        self.assertNotIn(secret, json.dumps([job, payload]).encode())
        artifacts = Path(job["artifacts"])
        argv = json.loads((artifacts / "observed-argv.json").read_text())
        self.assertEqual(argv[argv.index("--meeting-timeout") + 1], "120")
        self.assertEqual(argv[argv.index("--start") + 1], "gemini")
        for folder in (artifacts, self.root / "state.jobs"):
            files = [p for p in folder.rglob("*") if p.is_file()]
            self.assertTrue(files, folder)
            for path in files:
                self.assertNotIn(secret, path.read_bytes(), path.name)

    def test_meetings_with_shared_agents_queue_in_order(self):
        ids = [self.start("busy") for _ in range(4)]
        self.assertEqual(len(set(ids)), 4)
        status, data = self.submit("busy")
        self.assertEqual((status, data["status"]), (202, "queued"))
        ids.append(data["job_id"])
        (self.root / "release-codex").touch()
        (self.root / "release-gemini").touch()
        for jid in ids:
            self.assertEqual(self.done(jid)["outcome"], "success")
