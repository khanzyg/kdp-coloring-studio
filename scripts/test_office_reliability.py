"""Regression checks for the local office's storage, CLI transport and startup."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime
import base64
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import launch_office
import local_council as council
import pc_office_server as office


@contextmanager
def office_fixture(root, **options):
    projects = office.ProjectRegistry(None, None, [root])
    project = root / "project"
    project.mkdir(exist_ok=True)
    registered, reason = projects.register(str(project), "Project")
    assert registered, reason
    with office.OfficeBridgeServer(
        ("127.0.0.1", 0), office.BridgeHandler, presets={}, token="fixture-token",
        token_file=None, tunnel_file=None, state_file=root/"state.json",
        projects=projects, inbox_dir=root/"attachments", **options
    ) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server, registered["id"]
        finally:
            server.shutdown()
            thread.join(5)


def post(server, path, payload):
    # 로컬 UI 가 보내는 것과 같은 헤더 — 서버는 로컬 POST 에 X-Office-Client 를 요구한다(PR-A).
    request = Request(f"http://127.0.0.1:{server.server_port}{path}",
                      data=json.dumps(payload).encode(),
                      headers={"Content-Type": "application/json",
                               office.LOCAL_CLIENT_HEADER: office.LOCAL_CLIENT_VALUE})
    try:
        response = urlopen(request, timeout=5)
    except HTTPError as exc:
        response = exc
    with response:
        return response.status, json.load(response)


class ReliabilityTests(unittest.TestCase):
    def test_simultaneous_minutes_keep_every_answer_and_calendar_date(self):
        stamp = datetime(2027, 2, 10, tzinfo=council.KST)
        gate = threading.Barrier(8)
        with tempfile.TemporaryDirectory() as tmp, patch.object(council, "now_kst", return_value=stamp):
            def save(i):
                gate.wait(timeout=5)
                return council.write_minutes(f"review {i}", [], Path(tmp), "case-02-name", [], "")

            with ThreadPoolExecutor(8) as pool:
                paths = list(pool.map(save, range(8)))
            self.assertEqual(len(set(paths)), 8)
            names = [f"2027-02-10-mungchi-case-02-name{suffix}-council.md"
                     for suffix in [""] + [f"-{n:02d}" for n in range(2, 9)]]
            self.assertCountEqual([p.name for p in paths], names)
            for i, path in enumerate(paths):
                self.assertIn(f"topic: review {i}\n", path.read_text(encoding="utf-8"))

    def test_disappearing_project_cannot_dispatch_or_write_to_another_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with office_fixture(root) as (server, project_id):
                project = root / "project"
                project.rename(root / "moved")
                with patch.object(council, "run_one") as dispatch, patch.object(council, "write_minutes") as write:
                    code, result = post(server, "/api/local-run", {
                        "topic": "review", "project_id": project_id, "agents": ["grok"], "attach_context": False})
                    self.assertEqual((code, result["error"]), (400, "bad_project"))
                    job = server.jobs.create("run", "review", ["grok"], 30, project_id=project_id, cwd=str(project))
                    office.run_agent(server.jobs, job["job_id"], "grok", {}, "", 30, str(project))
                    office.finalize_minutes(server, job["job_id"])
                    record = server.jobs.snapshot(job["job_id"])
                    self.assertEqual(record["agents"]["grok"]["status"], "error")
                    self.assertEqual(record["minutes"]["status"], "failed")
                    dispatch.assert_not_called()
                    write.assert_not_called()

    def test_failed_memo_does_not_commit_partial_text_or_images(self):
        blob = base64.b64encode(b"\x89PNG\r\n\x1a\n" + bytes(80)).decode()
        payload = {"text": "memo", "images": [{"name": "image.png", "data": "data:image/png;base64,"+blob}]}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with office_fixture(root) as (server, _):
                with patch.object(office, "write_private_text", side_effect=OSError("disk full")):
                    self.assertEqual(post(server, "/api/inbox", payload)[0], 507)
                self.assertEqual(list(server.inbox_dir.iterdir()), [])
                self.assertEqual(server.inbox_stats()["total"], 0)
                server.inbox_dir.rmdir()
                self.assertEqual(post(server, "/api/inbox", payload)[0], 507)
                self.assertEqual(server.inbox_stats()["total"], 0)
                saved = server.add_inbox("good")
                with patch.object(office, "write_private_text", side_effect=OSError("disk full")):
                    with self.assertRaises(office.OfficeStorageError):
                        server.ack_inbox([saved["id"]])
                    with self.assertRaises(office.OfficeStorageError):
                        server.add_reply("reply")
                self.assertEqual(server.inbox_stats()["pending"], 1)
                self.assertEqual(server.list_replies(), [])
            with office_fixture(root) as (server, _):
                self.assertEqual(server.inbox_stats(), {"pending": 1, "total": 1})

    def test_completed_answer_is_recovered_without_restarting_models(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            store = office.JobStore(directory=directory)
            job = store.create("run", "topic", ["grok", "claude"], 60)
            key = job["job_id"]
            store.finish_agent(key, "grok", "ok", "first answer", "", .1)
            recovered = office.JobStore(directory=directory)
            result = recovered.snapshot(key)
            self.assertTrue(result["interrupted"])
            self.assertEqual(result["answers"], {"grok": "first answer"})
            self.assertEqual(result["agents"]["claude"]["status"], "error")
            self.assertEqual(recovered.stats()["active"], 0)
            self.assertEqual(office.JobStore(directory=directory).snapshot(key)["answers"], result["answers"])

    def test_second_launcher_preserves_running_service_files(self):
        with tempfile.TemporaryDirectory() as tmp, socket.socket() as occupied:
            root = Path(tmp)
            occupied.bind(("127.0.0.1", 0))
            occupied.listen()
            with patch.object(launch_office, "REPO_ROOT", root), patch.object(launch_office, "cleanup_previous") as clean:
                self.assertNotEqual(launch_office.run(occupied.getsockname()[1], False, False, True, False), 0)
                clean.assert_not_called()

    @unittest.skipUnless(os.name == "nt", "Windows socket semantics")
    def test_standalone_servers_cannot_share_listener(self):
        with tempfile.TemporaryDirectory() as tmp:
            with office_fixture(Path(tmp)) as (server, _):
                with self.assertRaises(OSError):
                    office.OfficeBridgeServer(server.server_address, office.BridgeHandler,
                                              presets={}, token="test", token_file=None,
                                              state_file=None, tunnel_file=None)

    def test_default_claude_passes_long_multiline_prompt_intact(self):
        text = "긴 안건 & 문맥\n" * 4000
        spec = dict(council.CLI_PRESETS["claude"])
        # 이 테스트는 프롬프트 전달만 본다 — 프리셋의 stream-json 파싱은 끄고 평문 출력으로 확인.
        spec.pop("output_format", None)
        spec["cmd"] = [sys.executable, "-X", "utf8", "-c",
                       "import sys; print(len(sys.stdin.read()))"]
        with tempfile.TemporaryDirectory() as tmp:
            result = council.run_one("claude", spec, text, "unused", 10, cwd=tmp)
        self.assertEqual((result["status"], result["output"]), ("ok", str(len(text))))

    def test_timeout_with_inherited_pipes_returns_before_sleeping_child(self):
        with tempfile.TemporaryDirectory() as tmp:
            program = Path(tmp) / "slow.py"
            program.write_text("import subprocess, sys, time\n"
                               "subprocess.Popen([sys.executable,'-c','import time; time.sleep(8)'])\n"
                               "time.sleep(12)\n", encoding="utf-8")
            start = time.monotonic()
            result = council.run_one("test", {"cmd": [sys.executable, str(program)]}, "", "", 1, cwd=tmp)
            self.assertEqual(result["status"], "timeout")
            self.assertLess(time.monotonic() - start, 6)

    def test_unfinished_gemini_stream_cannot_be_reported_as_success(self):
        raw = json.dumps({"event": "step_update", "step_update": {"text_delta": "partial"}})
        with tempfile.TemporaryDirectory() as tmp:
            spec = {"cmd": [sys.executable, "-c", "print("+repr(raw)+")"], "output_format": council.STREAM_JSON}
            result = council.run_one("gemini", spec, "", "", 10, cwd=tmp)
            self.assertEqual((result["status"], result["output"]), ("error", "partial"))
