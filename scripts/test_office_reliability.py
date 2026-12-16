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
        ("127.0.0.1", 0), office.BridgeHandler, presets={key: {"cmd": ["fixture-only"], "label": office.AGENT_LABELS[key]} for key in office.AGENT_ORDER}, token="fixture-token",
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


def get(server, path):
    request = Request(f"http://127.0.0.1:{server.server_port}{path}",
                      headers={"Authorization": "Bearer fixture-token"})
    with urlopen(request, timeout=5) as response:
        return json.load(response)


class JobsPersistenceTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def complete(self, store, topic, **options):
        job_id = store.create("exec", topic, ["codex"], 60, **options)["job_id"]
        store.finish_agent(job_id, "codex", "ok", f"{topic}의 답변\n두 번째 줄", "", 0.1)
        store.set_minutes(job_id, "saved", "minutes.md", "# 기록\n본문")
        store.finish_job(job_id)
        return job_id

    def test_completed_job_and_answers_survive_bridge_restart(self):
        with office_fixture(self.root) as (server, project_id):
            job_id = self.complete(server.jobs, "완료된 작업", project_id=project_id)
            before = get(server, f"/jobs/{job_id}")
            self.assertFalse(before["restored"])
            initial = get(server, "/jobs")
            self.assertEqual(initial["restored_count"], 0)
            self.assertIsNone(initial["restored_at"])

        with office_fixture(self.root) as (server, project_id):
            after = get(server, f"/jobs/{job_id}")
            for field in ("job_id", "topic", "project_id", "answers", "agents", "minutes", "finished_at"):
                self.assertEqual(after[field], before[field], field)
            self.assertEqual(after["status"], "done")
            self.assertFalse(after["interrupted"])
            self.assertTrue(after["restored"])
            self.assertFalse(after.get("interrupted_reason"))
            listing = get(server, f"/jobs?project_id={project_id}&limit=1")
            self.assertEqual((listing["total"], listing["kept"], listing["restored_count"]), (1, 1, 1))
            restored_at = datetime.fromisoformat(listing["restored_at"])
            self.assertIsNotNone(restored_at.tzinfo)
            row, = listing["jobs"]
            self.assertEqual(row["job_id"], job_id)
            self.assertTrue(row["restored"])
            self.assertFalse(row["interrupted"])

    def test_pruning_removes_old_jobs_from_disk_and_memory_and_keeps_total(self):
        store = office.JobStore(directory=self.root, max_kept=3)
        job_ids = []
        for number in range(4):
            with patch.object(time, "time", return_value=1_800_000_000 + number):
                job_ids.append(self.complete(store, f"job {number}"))

        self.assertEqual(store.stats()["total"], 4)
        self.assertIsNone(store.snapshot(job_ids[0]))
        self.assertCountEqual([f.stem for f in self.root.glob("job_*.json")], job_ids[1:])

        restored = office.JobStore(directory=self.root, max_kept=2)
        self.assertIsNone(restored.snapshot(job_ids[1]))
        self.assertEqual([row["job_id"] for row in restored.list_recent()], [job_ids[3], job_ids[2]])
        self.assertCountEqual([f.stem for f in self.root.glob("job_*.json")], job_ids[-2:])
        stats = restored.stats()
        self.assertEqual((stats["kept"], stats["total"], stats["active"]), (2, 4, 0))

    def test_retention_cap_rejects_extra_job_while_all_slots_hold_running_jobs(self):
        store = office.JobStore(directory=self.root, max_kept=2, max_active=4)
        first = store.create("exec", "first", ["codex"], 60)["job_id"]
        second = store.create("exec", "second", ["claude"], 60)["job_id"]
        store.mark_running(first, "codex")
        store.mark_running(second, "claude")

        self.assertIsNone(store.create("exec", "overflow", ["gemini"], 60))
        self.assertCountEqual([job["job_id"] for job in store.running()], [first, second])
        self.assertCountEqual([f.stem for f in self.root.glob("job_*.json")], [first, second])
        stats = store.stats()
        self.assertEqual((stats["kept"], stats["total"], stats["active"]), (2, 2, 2))

        store.finish_agent(first, "codex", "ok", "finished", "", 0.1)
        store.finish_job(first)
        third = store.create("exec", "third", ["gemini"], 60)["job_id"]
        self.assertIsNone(store.snapshot(first))
        self.assertCountEqual([job["job_id"] for job in store.running()], [second, third])
        self.assertCountEqual([f.stem for f in self.root.glob("job_*.json")], [second, third])
        stats = store.stats()
        self.assertEqual((stats["kept"], stats["total"], stats["active"]), (2, 3, 2))

    def test_corrupt_job_file_is_preserved_beside_a_valid_snapshot(self):
        store = office.JobStore(directory=self.root)
        valid_id = self.complete(store, "valid")
        corrupt_file = self.root / "job_corrupt.json"
        corrupt_data = b"{broken job"
        corrupt_file.write_bytes(corrupt_data)

        restored = office.JobStore(directory=self.root)
        self.assertTrue(restored.snapshot(valid_id)["restored"])
        self.assertIsNone(restored.snapshot("job_corrupt"))
        self.assertEqual(restored.stats()["restored_count"], 1)
        self.assertEqual(corrupt_file.read_bytes(), corrupt_data)

    def test_graceful_shutdown_distinguishes_interruption_from_user_cancel(self):
        with office_fixture(self.root) as (server, _):
            jobs = server.jobs
            interrupted_id = jobs.create("exec", "restart", ["codex"], 60)["job_id"]
            user_id = jobs.create("exec", "user stop", ["codex"], 60)["job_id"]
            jobs.mark_running(interrupted_id, "codex")
            post_status, _ = post(server, f"/jobs/{user_id}/cancel", {})
            self.assertEqual(post_status, 200)
            jobs.finish_job(user_id)
            self.assertEqual(server.drain_jobs(), 1)
            jobs.finish_job(interrupted_id)
            interrupted = get(server, f"/jobs/{interrupted_id}")
            self.assertTrue(interrupted["interrupted"])
            self.assertEqual(interrupted["interrupted_reason"], "서버 재시작")

        with office_fixture(self.root) as (server, _):
            interrupted = get(server, f"/jobs/{interrupted_id}")
            user_canceled = get(server, f"/jobs/{user_id}")
            for job in (interrupted, user_canceled):
                self.assertEqual(job["status"], "canceled")
                self.assertTrue(job["restored"])
            self.assertTrue(interrupted["interrupted"])
            self.assertEqual(interrupted["interrupted_reason"], "서버 재시작")
            self.assertFalse(user_canceled["interrupted"])
            self.assertFalse(user_canceled.get("interrupted_reason"))
            self.assertIn(council.CANCEL_REASON, user_canceled["errors"]["codex"])
            self.assertEqual(server.jobs.stats()["active"], 0)

    def test_jobs_http_limit_default_max_and_cumulative_total(self):
        with office_fixture(self.root) as (server, project_id):
            # This case checks the HTTP view and retention arithmetic without disk writes.
            server.jobs = office.JobStore(max_kept=200)
            job_ids = []
            for number in range(205):
                with patch.object(time, "time", return_value=1_800_000_000 + number):
                    job_ids.append(self.complete(server.jobs, str(number), project_id=project_id))

            for query, expected_count in (("", 20), ("?limit=2", 2), ("?limit=500", 200),
                                          ("?limit=bad", 20)):
                with self.subTest(query=query):
                    listing = get(server, f"/jobs{query}")
                    self.assertEqual((listing["total"], listing["kept"]), (205, 200))
                    self.assertEqual([row["job_id"] for row in listing["jobs"]],
                                     list(reversed(job_ids[-expected_count:])))

    def test_live_revision_and_boot_after_restart(self):
        with office_fixture(self.root) as (server, _):
            first = get(server, "/api/live")
            self.assertFalse(first["stale"])
            self.assertEqual(first["snapshot_at"], first["jobs_as_of"])
        with office_fixture(self.root) as (server, _):
            second = get(server, f"/api/live?boot_id={first['boot_id']}&rev={first['rev']}")
            self.assertGreater(second["rev"], first["rev"])
            self.assertNotEqual(second["boot_id"], first["boot_id"])
            self.assertFalse(second.get("unchanged"))

    def test_boot_mismatch_forces_full_refresh_and_state_change_is_not_heartbeat(self):
        with office_fixture(self.root) as (server, project_id):
            job = server.jobs.create("exec", "fixture", ["codex"], 60, project_id=project_id)
            server.jobs.mark_running(job["job_id"], "codex")
            first = get(server, "/api/live")
            self.assertEqual(first["agents"]["codex"]["display_state"], "running")
            self.assertEqual(first["job"]["agents"]["codex"]["display_state"], "running")
            self.assertEqual(first["studio"]["agents"]["codex"]["job_id"], job["job_id"])
            self.assertEqual(first["jobs"][0]["agents"][0]["display_state"], "running")
            self.assertIsNotNone(first["state_changed_at"])
            for prefix in ("", "wrong:"):
                reply = get(server, f"/api/live?rev={prefix}{first['rev']}")
                self.assertNotIn("unchanged", reply)
            with patch.object(time, "time", return_value=time.time() + 5):
                same = get(server, f"/api/live?rev={first['boot_id']}:{first['rev']}")
            self.assertTrue(same["unchanged"])
            self.assertEqual(first["state_changed_at"], same["state_changed_at"])
            self.assertNotEqual(first["snapshot_at"], same["snapshot_at"])
            server.jobs.abort_start(job["job_id"], "fixture")

    def test_live_projects_an_older_running_agent_and_invalidates_its_revision(self):
        with office_fixture(self.root) as (server, project_id):
            jobs = server.jobs
            with patch.object(time, "time", return_value=time.time() - 2):
                old_id = jobs.create("run", "older running", ["codex"], 60,
                                     project_id=project_id)["job_id"]
                jobs.mark_running(old_id, "codex")
            with patch.object(time, "time", return_value=time.time() - 1):
                competing_id = self.complete(jobs, "newer Codex answer", project_id=project_id)
            focused_id = jobs.create("exec", "newest running", ["claude"], 60,
                                     project_id=project_id)["job_id"]
            jobs.mark_running(focused_id, "claude")

            path = f"/api/live?project_id={project_id}"
            first = get(server, path)
            self.assertEqual(first["job"]["job_id"], focused_id)
            self.assertEqual(first["agents"]["codex"]["job_id"], old_id)
            self.assertEqual(first["agents"]["codex"]["status"], "running")
            self.assertEqual(first["agents"]["claude"]["job_id"], focused_id)
            self.assertEqual(first["agents_as_of"], first["jobs_as_of"])
            self.assertIsNotNone(datetime.fromisoformat(first["agents_as_of"]).tzinfo)

            rows = {row["job_id"]: row for row in first["jobs"]}
            for job_id, key, status in ((old_id, "codex", "running"),
                                        (competing_id, "codex", "ok"),
                                        (focused_id, "claude", "running")):
                row = rows[job_id]
                self.assertEqual(row["agent_status"][key], status)
                self.assertEqual([(a["key"], a["status"]) for a in row["agents"]], [(key, status)])

            rev = first["rev"]
            path += "&boot_id=" + first["boot_id"]
            same = get(server, f"{path}&rev={rev}")
            self.assertTrue(same["unchanged"])
            self.assertEqual(same["rev"], rev)

            jobs.finish_agent(old_id, "codex", "ok", "older answer", "", 0.1)
            jobs.finish_job(old_id)
            changed = get(server, f"{path}&rev={rev}")
            self.assertFalse(changed.get("unchanged"))
            self.assertGreater(changed["rev"], rev)
            self.assertEqual(changed["job"]["job_id"], focused_id)
            self.assertEqual(changed["agents_as_of"], changed["jobs_as_of"])
            self.assertEqual(next(row for row in changed["jobs"] if row["job_id"] == old_id)
                             ["agent_status"]["codex"], "ok")
            self.assertTrue(get(server, f"{path}&rev={changed['rev']}")["unchanged"])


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

    def test_running_job_recovers_completed_answer_without_restarting_models(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            store = office.JobStore(directory=directory)
            job = store.create("run", "topic", ["grok", "claude"], 60)
            key = job["job_id"]
            store.finish_agent(key, "grok", "ok", "first answer", "", .1)
            store.mark_running(key, "claude")
            recovered = office.JobStore(directory=directory)
            result = recovered.snapshot(key)
            self.assertEqual(result["status"], "canceled")
            self.assertTrue(result["interrupted"])
            self.assertTrue(result["restored"])
            self.assertTrue(result["interrupted_reason"])
            self.assertEqual(result["answers"], {"grok": "first answer"})
            self.assertEqual(result["agents"]["claude"]["status"], "error")
            self.assertEqual(recovered.stats()["active"], 0)
            self.assertEqual(recovered.active_id(), "")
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
