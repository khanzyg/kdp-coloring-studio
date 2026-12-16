#!/usr/bin/env python3
"""test_office_exec_queue.py — 단건 지시(/exec) 대기열과 상태 표시 일치 회귀 시험.

2026-12-13 말랑이 제보(`top_64f1af0b09`) 두 건을 고정한다.

  · busy 거절 대신 접수: 에이전트가 이미 일하는 중이거나 4슬롯이 차면 /exec 는 429 대신
    status="queued" + job_id + queue_position 을 돌려주고, 앞 작업이 끝나면 자동으로 시작한다.
  · 상태 표시 일치: 화면에 고정된 작업(focus)이 끝난 작업이어도, 다른 작업에서 실제로 도는
    에이전트는 /api/live 의 agents·studio·stats 에서 '작업 중'으로 보여야 한다.
  · 기존 계약 유지: 회의(/run)도 같은 대기열에 접수한다.

실행
  python scripts/test_office_exec_queue.py -v
"""
from __future__ import annotations

import http.client
import json
import shutil
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import pc_office_server  # noqa: E402

TOKEN = "queue-test-token"
SLOW = "import time; time.sleep(2.0); print('천천히 끝난 답변')"


def _slow_presets() -> dict:
    python = sys.executable
    return {
        key: {"label": pc_office_server.AGENT_LABELS[key], "cmd": [python, "-c", SLOW], "timeout": 60}
        for key in pc_office_server.AGENT_ORDER
    }


class _ServerCase(unittest.TestCase):
    fixture_presets = staticmethod(_slow_presets)

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="mungchi-queue-test-"))
        self.server = pc_office_server.OfficeBridgeServer(
            ("127.0.0.1", 0), pc_office_server.BridgeHandler, token=TOKEN,
            presets=self.fixture_presets(),
            token_file=None, tunnel_file=None, state_file=None,
            save_minutes_enabled=False,
            projects=pc_office_server.ProjectRegistry(None, SCRIPTS_DIR),
            inbox_dir=self.tmp / "inbox")
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()
        self.addCleanup(self._stop)

    def _stop(self) -> None:
        # 대기열 워커가 새로 뜨지 않도록 정리 경로(drain_jobs)로 끝낸다.
        self.server.drain_jobs(timeout=5.0)
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _request(self, method: str, path: str, body=None):
        headers = {"Authorization": "Bearer " + TOKEN}
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body)
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        try:
            conn.request(method, path, body=data, headers=headers)
            response = conn.getresponse()
            raw = response.read().decode("utf-8") or "{}"
            return response.status, json.loads(raw)
        finally:
            conn.close()

    def get(self, path: str):
        return self._request("GET", path)

    def post(self, path: str, body=None):
        return self._request("POST", path, body if body is not None else {})

    def wait_for(self, predicate, seconds: float = 25.0) -> bool:
        deadline = time.time() + seconds
        while time.time() < deadline:
            if predicate():
                return True
            time.sleep(0.05)
        return False

    def snapshot(self, job_id: str) -> dict:
        return self.server.jobs.snapshot(job_id) or {}


class AdapterRegistryTests(_ServerCase):
    @staticmethod
    def fixture_presets():
        base = _slow_presets()
        return {**base, "fixture": {**base["codex"], "label": "임시 CLI"},
                "off": {**base["codex"], "enabled": False}}

    def test_fifth_preset_runs_cancels_and_stays_out_of_external_loop(self):
        live = self.get("/api/live")[1]
        self.assertIn("fixture", live["agents"])
        self.assertEqual(live["studio"]["total"], 5)
        health = self.get("/health?lite=1")[1]
        self.assertIn("fixture", health["agents"])
        self.assertNotIn("fixture", health["loop_agents"])
        self.assertNotIn("off", health["agents"])
        self.assertEqual(self.post("/exec", {"agent": "off", "prompt": "test"})[0], 400)
        self.assertEqual(self.post("/api/loop", {"participants": ["codex", "fixture"], "topic": "test"})[0], 400)
        code, job = self.post("/exec", {"agent": "fixture", "prompt": "test"})
        self.assertEqual(code, 202)
        self.assertTrue(self.wait_for(lambda: bool(self.server.jobs._procs.get(job["job_id"]))))
        child = self.server.jobs._procs[job["job_id"]][0]
        self.assertEqual(self.post(job["poll"] + "/cancel")[0], 200)
        self.assertTrue(self.wait_for(lambda: child.poll() is not None))
        status, meeting = self.post("/run", {"agents": ["fixture"], "topic": "test"})
        self.assertEqual(status, 202)
        self.assertTrue(self.wait_for(lambda: self.snapshot(meeting["job_id"])["status"] == "done"))


class ExecQueueApiTests(_ServerCase):
    """/exec 는 busy 로 튕기지 않고 대기열에 접수하고, 순서대로 자동 실행한다."""

    def test_reserved_slot_is_visible_and_not_runnable(self):
        health = self.get("/health?lite=1")[1]
        slot, = health["adapter_slots"]
        self.assertFalse(slot["runnable"])
        self.assertNotIn(slot["id"], health["agents"])
        self.assertEqual(self.get("/api/live")[1]["adapter_slots"], [slot])
        self.assertEqual(self.post("/exec", {"agent": slot["id"], "prompt": "fixture"})[0], 400)
        self.assertEqual(self.post("/run", {"agents": [slot["id"]], "topic": "fixture"})[0], 400)
        self.assertEqual(self.server.jobs.stats()["total"], 0)

    def test_media_delivery_links_board_inbox_and_exec_answer(self):
        from base64 import b64encode
        _, topic = self.post("/api/board", {"title": "Fixture"})
        board = topic["topic"]["id"]
        media = {"board_id": board, "drive_url": "https://drive.google.com/drive/folders/fixture",
                 "text": "원본 3장 검토", "images": [{"name": board + "__sample__v01__contact.png",
                                                "data": b64encode(b"\x89PNG\r\n\x1a\nfixture").decode()}]}
        for patch in ({"board_id": "missing"}, {"drive_url": "https://example.org/"},
                      {"images": []}, {"images": media["images"] * 2}):
            self.assertEqual(self.post("/api/inbox", {**media, **patch})[0], 400)
        code, accepted = self.post("/api/inbox", media)
        self.assertEqual(code, 201, accepted)
        item = self.get("/api/board/" + board)[1]["topic"]["media"][0]
        self.assertEqual(item["id"], accepted["message"]["id"])
        self.assertNotIn("path", item["images"][0])
        self.assertEqual(self.get("/api/inbox")[1]["items"][0]["drive_url"], media["drive_url"])
        code, job = self.post("/exec", {"agent": "codex", "prompt": "fixture", "board_id": board})
        self.assertEqual(code, 202)
        self.assertTrue(self.wait_for(lambda: self.snapshot(job["job_id"])["status"] == "done"))
        answer = self.get("/api/board/" + board)[1]["topic"]["messages"][-1]
        self.assertEqual((answer["job_id"], answer["author"]["id"]), (job["job_id"], "codex"))
        self.assertEqual(self.snapshot(job["job_id"])["board_answers_posted"], 1)
        self.server.post_answers_to_board(job["job_id"])
        answers = self.get("/api/board/" + board)[1]["topic"]["messages"]
        self.assertEqual(sum(row["job_id"] == job["job_id"] for row in answers), 1)

    def test_keyed_parallel_retry_creates_one_worker(self) -> None:
        from concurrent.futures import ThreadPoolExecutor
        body = {"agent": "codex", "prompt": "retry fixture", "request_key": "order-1"}
        with ThreadPoolExecutor(max_workers=6) as pool:
            replies = list(pool.map(lambda _: self.post("/exec", body), range(6)))
        self.assertEqual(sorted(status for status, _ in replies), [200] * 5 + [202])
        ids = {data["job_id"] for _, data in replies}
        self.assertEqual(len(ids), 1)
        original = ids.pop()
        status, retry = self.post("/exec", {"agent": "codex", "prompt": "retry fixture", "job_id": original})
        self.assertEqual((status, retry["job_id"]), (200, original))
        self.assertEqual(self.get(retry["poll"])[1]["job_id"], original)
        for patch in ({"agent": "claude"}, {"prompt": "other"}, {"timeout": 55}):
            status, conflict = self.post("/exec", {**body, **patch})
            self.assertEqual((status, conflict["error"]), (409, "idempotency_conflict"))
            self.assertNotIn("answers", conflict)
        self.assertEqual(self.server.jobs.stats()["total"], 1)

    def test_keyed_checkpoint_survives_restart_and_prune(self) -> None:
        import hashlib

        folder = self.tmp / "jobs"
        store = pc_office_server.JobStore(directory=folder, max_kept=1)
        def create(store, owner, key):
            return store.create("exec", "fixture", ["codex"], 30, caller={"id": owner}, request_key=key)
        first = create(store, "one", "same")["job_id"]
        store.abort_start(first, "test")
        checkpoint = json.loads((folder / (first + ".json")).read_text(encoding="utf-8"))
        legacy_identity = ["exec", "fixture", ["codex"], 30, "", "", {}]
        legacy_digest = hashlib.sha256(json.dumps(
            legacy_identity, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()
        self.assertEqual(checkpoint["request_fingerprint"], legacy_digest)
        second = create(store, "two", "same")["job_id"]
        self.assertNotEqual(first, second)
        restarted = pc_office_server.JobStore(directory=folder, max_kept=1)
        with self.assertRaises(pc_office_server.ReplayedJob) as replay:
            create(restarted, "one", "same")
        self.assertEqual(replay.exception.snapshot["job_id"], first)
        self.assertEqual(restarted.snapshot(first)["status"], "error")
        with self.assertRaises(pc_office_server.IdempotencyConflict):
            restarted.create("exec", "changed", ["codex"], 30,
                             caller={"id": "one"}, request_key="same")
        self.assertTrue((folder / "keyed" / (first + ".json")).is_file())

    def test_default_disk_limit_archives_key_201(self):
        folder = self.tmp / "archive"
        store = pc_office_server.JobStore(directory=folder)
        def submit(target, i):
            return target.create("exec", "fixture", ["codex"], 30, request_key=f"key-{i}")
        ids = []
        for i in range(201):
            job = submit(store, i)
            ids.append(job["job_id"])
            store.abort_start(job["job_id"], "fixture")
        self.assertEqual(len(list(folder.glob("job_*.json"))), 200)
        self.assertEqual([p.stem for p in (folder / "keyed").glob("job_*.json")], ids[:1])
        restored = pc_office_server.JobStore(directory=folder)
        with self.assertRaises(pc_office_server.ReplayedJob) as retry:
            submit(restored, 0)
        self.assertEqual(retry.exception.snapshot["job_id"], ids[0])

    def test_key_admission_failure_leaves_no_ghost(self):
        from unittest.mock import patch
        store = pc_office_server.JobStore(directory=self.tmp / "jobs", max_active=1)
        kwargs = dict(kind="exec", topic="fixture", agents=["codex"], timeout=30, request_key="fixture")
        with patch.object(pc_office_server, "write_private_text", side_effect=OSError("fixture")):
            with self.assertRaises(pc_office_server.OfficeStorageError):
                store.create(**kwargs)
        first = store.create(**kwargs)
        self.assertTrue(first)
        second = {**kwargs, "request_key": "new"}
        self.assertIsNone(store.create(**second))
        store.abort_start(first["job_id"], "fixture")
        self.assertTrue(store.create(**second))

    def test_overlapping_council_reserves_waiting_members(self):
        store = pc_office_server.JobStore(max_active=4)
        def schedule(keys, kind="exec"):
            return store.create(kind, "fixture", keys, 900, queue_if_busy=True)["job_id"]
        first = schedule(["codex"])
        council = schedule(["codex", "claude"], "run")
        later = schedule(["claude"])
        free = schedule(["grok"])
        store.pump()
        self.assertEqual(store.snapshot(free)["status"], "running")
        self.assertIsNone(store.snapshot(council)["started_at"])
        self.assertEqual(store.snapshot(later)["status"], "queued")
        store.abort_start(first, "fixture")
        store.pump()
        self.assertEqual(store.snapshot(council)["status"], "running")
        self.assertEqual(store.snapshot(later)["status"], "queued")
        self.assertIsNotNone(store.snapshot(council)["started_at"])

    def test_busy_agent_gets_queued_job_id_and_position(self) -> None:
        status, first = self.post("/exec", {"agent": "codex", "prompt": "첫 작업", "timeout": 30})
        self.assertEqual(status, 202, first)
        self.assertEqual(first["status"], "running")

        status, second = self.post("/exec", {"agent": "codex", "prompt": "둘째 작업", "timeout": 30})
        self.assertEqual(status, 202, second)          # 429 가 아니다
        self.assertEqual(second["status"], "queued")
        self.assertTrue(second["queued"])
        self.assertEqual(second["queue_position"], 1)
        self.assertTrue(second["job_id"].startswith("job_"))
        self.assertIn("앞 작업이 끝나면", second["detail"])

        snap = self.snapshot(second["job_id"])
        self.assertEqual(snap["status"], "queued")
        self.assertEqual(snap["phase"], "queued")
        self.assertEqual(snap["queue_position"], 1)
        self.assertEqual(snap["agents"]["codex"]["status"], "pending")
        self.assertIsNone(snap["outcome"])
        self.assertEqual(snap["elapsed"], 0.0)          # 대기 중에는 경과 시간이 0

        # /jobs 목록·/api/live 에도 큐가 정직하게 보인다.
        _, listing = self.get("/jobs?limit=10")
        row = next(j for j in listing["jobs"] if j["job_id"] == second["job_id"])
        self.assertEqual(row["status"], "queued")
        self.assertTrue(row["queued"])
        self.assertEqual(row["queue_position"], 1)
        self.assertEqual(listing["queued"], 1)
        self.assertEqual(listing["active"], 1)          # 대기 잡은 슬롯을 잡지 않는다

        _, live = self.get("/api/live")
        self.assertEqual(live["agents"]["codex"]["state"], "working")   # 지금 첫 작업이 돈다
        self.assertEqual(live["agents"]["codex"]["queue"], 1)
        self.assertEqual(live["agents"]["codex"]["queue_head_position"], 1)
        self.assertEqual(live["server"]["queued"], 1)
        self.assertEqual(live["queue"]["total"], 1)
        self.assertEqual([row["job_id"] for row in live["queue"]["jobs"]], [second["job_id"]])

    def test_queued_job_runs_automatically_when_previous_finishes(self) -> None:
        _, first = self.post("/exec", {"agent": "grok", "prompt": "첫 작업", "timeout": 30})
        _, second = self.post("/exec", {"agent": "grok", "prompt": "둘째 작업", "timeout": 30})
        self.assertEqual(second["status"], "queued")
        self.assertTrue(self.wait_for(lambda: self.snapshot(first["job_id"]).get("status") == "done"))
        self.assertTrue(self.wait_for(
            lambda: self.snapshot(second["job_id"]).get("status") == "done"))
        snap = self.snapshot(second["job_id"])
        self.assertEqual(snap["agents"]["grok"]["status"], "ok")
        self.assertIn("천천히 끝난 답변", snap["answers"]["grok"])
        # 대기하던 작업은 첫 작업이 끝난 뒤에야 시작한다.
        self.assertGreaterEqual(snap["started_at"], self.snapshot(first["job_id"])["finished_at"])
        self.assertIsNone(snap["queue_position"])

    def test_same_agent_never_runs_twice_at_once(self) -> None:
        _, first = self.post("/exec", {"agent": "claude", "prompt": "첫 작업", "timeout": 30})
        _, second = self.post("/exec", {"agent": "claude", "prompt": "둘째 작업", "timeout": 30})
        _, running = self.get("/api/live")
        self.assertEqual(running["queue"]["by_agent"].get("claude"), 1)

        pair = {first["job_id"], second["job_id"]}
        deadline = time.time() + 25
        while time.time() < deadline:
            live = self.get("/api/live")[1]
            live_ids = {row["job_id"] for row in live["jobs"] if row["status"] == "running"}
            self.assertLessEqual(len(live_ids & pair), 1,
                                 "같은 에이전트 작업 두 개가 동시에 running 이었습니다")
            if self.snapshot(second["job_id"]).get("status") == "done":
                break
            time.sleep(0.05)
        self.assertEqual(self.snapshot(second["job_id"]).get("status"), "done")

    def test_fifth_exec_is_queued_not_rejected(self) -> None:
        for agent in pc_office_server.AGENT_ORDER:
            status, body = self.post("/exec", {"agent": agent, "prompt": f"{agent} 작업", "timeout": 30})
            self.assertEqual(status, 202, body)
        status, extra = self.post("/exec", {"agent": "codex", "prompt": "다섯째", "timeout": 30})
        self.assertEqual(status, 202, extra)
        self.assertEqual(extra["status"], "queued")
        self.assertEqual(extra["queue_position"], 1)
        live = self.get("/api/live")[1]
        self.assertEqual(live["server"]["active"], 4)
        self.assertEqual(live["server"]["queued"], 1)

    def test_cancel_queued_job_leaves_queue(self) -> None:
        self.post("/exec", {"agent": "gemini", "prompt": "첫 작업", "timeout": 30})
        _, queued = self.post("/exec", {"agent": "gemini", "prompt": "둘째 작업", "timeout": 30})
        status, body = self.post(f"/jobs/{queued['job_id']}/cancel")
        self.assertEqual(status, 200, body)
        snap = self.snapshot(queued["job_id"])
        self.assertEqual(snap["status"], "canceled")
        self.assertEqual(self.server.jobs.queue_state()["total"], 0)
        self.assertLessEqual(self.server.jobs.stats()["active"], 1)

    def test_conference_run_queues_when_slots_full(self) -> None:
        for agent in pc_office_server.AGENT_ORDER:
            status, body = self.post("/exec", {"agent": agent, "prompt": f"{agent} 작업", "timeout": 30})
            self.assertEqual(status, 202, body)
        status, body = self.post("/run", {"topic": "다섯 번째 회의", "agents": ["codex"]})
        self.assertEqual(status, 202, body)
        self.assertEqual((body["status"], body["timeout"]), ("queued", 180))
        self.assertEqual(body["timeout_starts_at"], "started_at")
        status, body = self.post("/api/local-run", {"topic": "긴 회의", "agents": ["codex"], "timeout": 900})
        self.assertEqual((status, body["status"], body["timeout"]), (202, "queued", 900))
        self.assertEqual(self.get("/health?lite=1")[1]["council_timeout_default"], 180)


class LaunchOwnershipTests(_ServerCase):
    """덱스 리뷰 P1 — 같은 job_id 의 워커가 두 경로에서 두 번 시작되면 안 된다."""

    def test_handler_and_queue_cannot_both_start_job(self) -> None:
        jobs = self.server.jobs
        started: list = []
        jobs.set_dispatch_hook(lambda job: started.append(job["job_id"]))
        busy = jobs.create("exec", "긴 작업", ["codex"], 60)
        queued = jobs.create("exec", "대기 작업", ["codex"], 60, queue_if_busy=True)
        self.assertEqual(queued["status"], "queued")

        jobs.finish_job(busy["job_id"])          # 대기 작업 승격 + 훅이 워커를 띄운다
        self.assertEqual(started.count(queued["job_id"]), 1)
        # 그 뒤에 핸들러가 같은 잡을 띄우려 하면 실패해야 한다(두 번째 워커 금지)
        self.assertFalse(jobs.launch(queued["job_id"]))
        self.assertEqual(started.count(queued["job_id"]), 1)

    def test_launch_is_claimed_only_once(self) -> None:
        job = self.server.jobs.create("exec", "작업", ["claude"], 60)
        self.assertTrue(self.server.jobs.launch(job["job_id"]))
        self.assertFalse(self.server.jobs.launch(job["job_id"]))

    def test_cancel_of_running_job_does_not_start_next_before_child_exits(self) -> None:
        from unittest import mock
        jobs = self.server.jobs
        first = jobs.create("exec", "실행 중", ["grok"], 60)
        self.assertTrue(jobs.launch(first["job_id"]))     # 워커가 떴고 자식이 있다
        jobs.register_process(first["job_id"], object())
        second = jobs.create("exec", "대기", ["grok"], 60, queue_if_busy=True)
        release = threading.Event()

        def slow_stop(kind, proc):
            release.wait(5.0)
            return None

        with mock.patch.object(pc_office_server.office_loop, "stop_process", slow_stop):
            working = threading.Thread(target=jobs.cancel, args=(first["job_id"],))
            working.start()
            time.sleep(0.3)
            # 자식 CLI 정리가 끝나기 전에는 같은 에이전트의 다음 작업을 올리지 않는다.
            self.assertEqual(jobs.snapshot(second["job_id"])["status"], "queued")
            release.set()
            working.join(5)
        jobs.finish_job(first["job_id"])
        jobs.cancel(second["job_id"])

    def test_queue_cap_rejects_extra_exec(self) -> None:
        jobs = self.server.jobs
        jobs.create("exec", "실행 중", ["codex"], 60)
        for number in range(pc_office_server.MAX_QUEUED_JOBS):
            self.assertIsNotNone(jobs.create("exec", f"대기 {number}", ["codex"], 60,
                                             queue_if_busy=True))
        overflow = jobs.create("exec", "넘침", ["codex"], 60, queue_if_busy=True)
        self.assertIsNone(overflow)
        self.assertEqual(jobs.queue_state()["total"], pc_office_server.MAX_QUEUED_JOBS)

    def test_canceled_job_keeps_agent_until_slot_released(self) -> None:
        """취소된 작업의 자식 CLI 가 살아 있는 동안 같은 에이전트의 새 지시·대기 작업은 시작하지 않는다."""
        from unittest import mock
        jobs = self.server.jobs
        first = jobs.create("exec", "실행 중", ["codex"], 60)
        self.assertTrue(jobs.launch(first["job_id"]))   # 워커가 떴다고 가정(자식 있음)
        dummy = object()
        jobs.register_process(first["job_id"], dummy)
        release = threading.Event()

        def slow_stop(kind, proc):
            release.wait(5.0)
            return None

        with mock.patch.object(pc_office_server.office_loop, "stop_process", slow_stop):
            working = threading.Thread(target=jobs.cancel, args=(first["job_id"],))
            working.start()
            time.sleep(0.2)
            # 자식 종료가 끝나지 않았으니 에이전트는 아직 점유 중이다.
            new_job = jobs.create("exec", "새 지시", ["codex"], 60, queue_if_busy=True)
            self.assertEqual(new_job["status"], "queued")
            waiting = jobs.create("exec", "이미 대기하던 지시", ["codex"], 60, queue_if_busy=True)
            jobs.pump()
            self.assertEqual(jobs.snapshot(waiting["job_id"])["status"], "queued")
            release.set()
            working.join(5)
        jobs.finish_job(first["job_id"])      # 워커가 끝나며 슬롯을 돌려준다
        jobs.cancel(new_job["job_id"])
        jobs.cancel(waiting["job_id"])

    def test_cancel_before_launch_releases_slot(self) -> None:
        jobs = self.server.jobs
        job = jobs.create("exec", "접수 직후 취소", ["claude"], 60)
        self.assertEqual(jobs.stats()["active"], 1)
        status, payload = self.post(f"/jobs/{job['job_id']}/cancel")
        self.assertEqual(status, 200, payload)
        self.assertEqual(jobs.snapshot(job["job_id"])["status"], "canceled")
        self.assertEqual(jobs.stats()["active"], 0)      # 슬롯이 잠기지 않는다
        self.assertFalse(jobs.launch(job["job_id"]))     # 끝난(취소된) 잡은 다시 시작하지 않는다

    def test_cancel_after_launch_is_released_by_worker(self) -> None:
        """launch() 주장 직후 취소돼도 워커가 뜨고 끝나며 슬롯을 돌려줘야 한다(슬롯 잠김 방지)."""
        jobs = self.server.jobs
        job = jobs.create("exec", "취소될 작업", ["claude"], 60)
        self.assertTrue(jobs.launch(job["job_id"]))
        status, payload = self.post(f"/jobs/{job['job_id']}/cancel")
        self.assertEqual(status, 200, payload)
        self.assertEqual(jobs.stats()["active"], 1)      # 워커가 아직 슬롯을 놓지 않았다
        self.assertTrue(self.server.spawn_job_worker(job))
        self.assertTrue(self.wait_for(lambda: jobs.stats()["active"] == 0))
        self.assertEqual(jobs.snapshot(job["job_id"])["status"], "canceled")

    def test_all_fresh_results_are_deferred_not_dropped(self) -> None:
        store = pc_office_server.JobStore(max_kept=1)
        first = store.create("exec", "방금 1", ["claude"], 60)
        store.finish_agent(first["job_id"], "claude", "ok", "1", "", 0.1)
        store.finish_job(first["job_id"])
        time.sleep(0.02)
        second = store.create("exec", "방금 2", ["grok"], 60)
        store.finish_agent(second["job_id"], "grok", "ok", "2", "", 0.1)
        store.finish_job(second["job_id"])
        # 상한대로 하나는 정리되지만, 기준은 '끝난 시각' — 가장 최근에 끝난 결과는 남는다.
        self.assertIsNotNone(store.snapshot(second["job_id"]))
        self.assertIsNone(store.snapshot(first["job_id"]))
        self.assertEqual(store.stats()["kept"], 1)

    def test_fresh_finished_result_is_not_pruned_first(self) -> None:
        from unittest import mock
        store = pc_office_server.JobStore(max_kept=2)
        now = time.time()
        with mock.patch.object(time, "time", return_value=now - 1000):
            stale1 = store.create("exec", "옛 작업 1", ["claude"], 60)
            store.finish_agent(stale1["job_id"], "claude", "ok", "1", "", 0.1)
            store.finish_job(stale1["job_id"])
        with mock.patch.object(time, "time", return_value=now - 500):
            stale2 = store.create("exec", "옛 작업 2", ["grok"], 60)
            store.finish_agent(stale2["job_id"], "grok", "ok", "2", "", 0.1)
            store.finish_job(stale2["job_id"])
        # 세 번째(방금 끝난) 작업이 상한을 넘기면 오래된 결과부터 지운다.
        with mock.patch.object(time, "time", return_value=now):
            fresh = store.create("exec", "방금 끝난 작업", ["codex"], 60)
            store.finish_agent(fresh["job_id"], "codex", "ok", "3", "", 0.1)
            store.finish_job(fresh["job_id"])
        self.assertIsNotNone(store.snapshot(fresh["job_id"]))
        self.assertIsNone(store.snapshot(stale1["job_id"]))
        self.assertIsNotNone(store.snapshot(stale2["job_id"]))

    def test_canceling_queued_jobs_restores_retention_cap(self) -> None:
        store = pc_office_server.JobStore(max_kept=2)
        for key, label in (("claude", "하나"), ("grok", "둘")):
            job = store.create("exec", f"끝난 작업 {label}", [key], 60)
            store.finish_agent(job["job_id"], key, "ok", "결과", "", 0.1)
            store.finish_job(job["job_id"])
        running = store.create("exec", "도는 중", ["codex"], 60)
        queued = [store.create("exec", f"대기 {n}", ["codex"], 60, queue_if_busy=True)
                  for n in range(3)]
        self.assertGreaterEqual(store.stats()["kept"], 4)   # 대기 건은 보관 상한에 안 센다
        for job in queued:
            store.cancel(job["job_id"])
        # 취소된 대기 건이 '끝난 작업'으로 넘어왔으니 상한(2)+도는 작업(1)으로 돌아와야 한다.
        self.assertEqual(store.stats()["queued"], 0)
        self.assertLessEqual(store.stats()["kept"], 3)
        store.cancel(running["job_id"])

    def test_queued_jobs_do_not_evict_finished_results(self) -> None:
        jobs = pc_office_server.JobStore(max_kept=3)
        first = jobs.create("exec", "끝난 작업 1", ["claude"], 60)
        jobs.finish_agent(first["job_id"], "claude", "ok", "결과", "", 0.1)
        jobs.finish_job(first["job_id"])
        second = jobs.create("exec", "끝난 작업 2", ["grok"], 60)
        jobs.finish_agent(second["job_id"], "grok", "ok", "결과2", "", 0.1)
        jobs.finish_job(second["job_id"])
        running = jobs.create("exec", "도는 중", ["codex"], 60)
        queued = jobs.create("exec", "대기", ["codex"], 60, queue_if_busy=True)
        self.assertEqual(queued["status"], "queued")
        # 보관 상한(3)은 '끝난/도는 작업'만 센다 — 대기 건이 밀어내면 안 된다.
        self.assertIsNotNone(jobs.snapshot(first["job_id"]))
        self.assertIsNotNone(jobs.snapshot(second["job_id"]))
        self.assertEqual(jobs.stats()["queued"], 1)
        jobs.cancel(running["job_id"])
        jobs.cancel(queued["job_id"])


class ForeignProjectLiveTests(unittest.TestCase):
    """다른 프로젝트에서 도는 작업은 agents 에는 보이되 jobs 목록을 오염시키지 않는다(덕스 P1)."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="mungchi-foreign-test-"))
        self.other = self.tmp / "other-project"
        self.other.mkdir()
        self.server = pc_office_server.OfficeBridgeServer(
            ("127.0.0.1", 0), None, token="live-test-token",
            presets=_slow_presets(), token_file=None, tunnel_file=None, state_file=None,
            save_minutes_enabled=False,
            projects=pc_office_server.ProjectRegistry(None, SCRIPTS_DIR),
            inbox_dir=self.tmp / "inbox")
        entry, err = self.server.projects.register(str(self.other), label="다른 프로젝트")
        self.assertIsNotNone(entry, err)
        self.other_id = entry["id"]
        self.default_id = self.server.projects.default_id()
        self.addCleanup(self._stop)

    def _stop(self) -> None:
        self.server.drain_jobs(timeout=5.0)
        self.server.server_close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_foreign_running_agent_stays_out_of_jobs_but_visible(self) -> None:
        jobs = self.server.jobs
        foreign = jobs.create("exec", "다른 프로젝트 작업", ["claude"], 60, project_id=self.other_id)
        done = jobs.create("exec", "이쪽 작업", ["codex"], 60, project_id=self.default_id)
        jobs.mark_running(foreign["job_id"], "claude")
        jobs.finish_agent(done["job_id"], "codex", "ok", "끝", "", 0.2)
        jobs.finish_job(done["job_id"])

        payload = self.server.live_payload(self.default_id)
        self.assertEqual([j["job_id"] for j in payload["jobs"]], [done["job_id"]])
        self.assertEqual([row["job_id"] for row in payload["running_elsewhere"]],
                         [foreign["job_id"]])
        self.assertEqual(payload["agents"]["claude"]["state"], "working")
        self.assertTrue(payload["agents"]["claude"]["foreign"])
        # 다른 프로젝트의 안건·답변 원문은 이 화면 응답에 싣지 않는다.
        self.assertEqual(payload["agents"]["claude"]["topic"], "")
        self.assertEqual(payload["agents"]["claude"]["bubble"], "")
        self.assertEqual(payload["agents"]["claude"]["stream_tail"], "")
        self.assertEqual(payload["studio"]["agents"]["claude"]["state"], "running")

    def test_foreign_queue_change_invalidates_rev(self) -> None:
        jobs = self.server.jobs
        jobs.create("exec", "다른 프로젝트 작업", ["claude"], 60, project_id=self.other_id)
        first = self.server.live_payload(self.default_id)
        # 다른 프로젝트에 대기 작업이 생기면 이 화면의 rev 도 올라야 한다(폴링으로 반영).
        jobs.create("exec", "대기 작업", ["claude"], 60, project_id=self.other_id, queue_if_busy=True)
        second = self.server.live_payload(self.default_id, rev=first["rev"])
        self.assertNotIn("unchanged", second)
        self.assertEqual(second["queue"]["total"], 1)
        # 다른 프로젝트의 안건 원문은 이 화면에 싣지 않는다.
        self.assertEqual(second["queue"]["jobs"][0]["topic"], "")
        self.assertTrue(second["queue"]["jobs"][0]["foreign"])


class LiveStateConsistencyTests(unittest.TestCase):
    """focus 작업이 끝났어도 다른 작업에서 도는 에이전트는 '작업 중'으로 보여야 한다."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="mungchi-live-test-"))
        self.server = pc_office_server.OfficeBridgeServer(
            ("127.0.0.1", 0), None, token="live-test-token",
            presets=_slow_presets(), token_file=None, tunnel_file=None, state_file=None,
            save_minutes_enabled=False,
            projects=pc_office_server.ProjectRegistry(None, None),
            inbox_dir=self.tmp / "inbox")
        self.addCleanup(self._stop)

    def _stop(self) -> None:
        self.server.drain_jobs(timeout=5.0)
        self.server.server_close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_running_agent_is_visible_even_when_focus_job_finished(self) -> None:
        jobs = self.server.jobs
        running = jobs.create("exec", "클로드 장기 작업", ["claude"], 60)
        finished = jobs.create("exec", "코덱스 짧은 작업", ["codex"], 60)
        self.assertIsNotNone(running)
        self.assertIsNotNone(finished)
        jobs.mark_running(running["job_id"], "claude")
        jobs.mark_running(finished["job_id"], "codex")
        jobs.finish_agent(finished["job_id"], "codex", "ok", "끝", "", 1.0)
        jobs.finish_job(finished["job_id"])

        payload = self.server.live_payload()
        self.assertEqual(payload["job"]["job_id"], finished["job_id"])     # focus 는 끝난 작업
        self.assertEqual(payload["agents"]["claude"]["state"], "working")  # 실제로는 돌고 있다
        self.assertEqual(payload["agents"]["claude"]["job_id"], running["job_id"])
        self.assertEqual(payload["studio"]["agents"]["claude"]["state"], "running")
        self.assertEqual(payload["studio"]["counts"]["running"], 1)
        self.assertTrue(payload["studio"]["on_air"])
        self.assertEqual(payload["server"]["active"], 1)

    def test_queued_job_does_not_look_like_working(self) -> None:
        jobs = self.server.jobs
        running = jobs.create("exec", "코덱스 긴 작업", ["codex"], 60)
        queued = jobs.create("exec", "코덱스 대기 작업", ["codex"], 60, queue_if_busy=True)
        self.assertEqual(queued["status"], "queued")
        jobs.mark_running(running["job_id"], "codex")
        payload = self.server.live_payload()
        self.assertEqual(payload["agents"]["codex"]["job_id"], running["job_id"])
        self.assertEqual(payload["agents"]["codex"]["state"], "working")
        self.assertEqual(payload["agents"]["codex"]["queue"], 1)
        self.assertEqual(payload["agents"]["grok"]["queue"], 0)
        self.assertEqual(payload["server"]["queued"], 1)
        self.assertEqual(payload["queue"]["jobs"][0]["job_id"], queued["job_id"])

    def test_queue_survives_restart_as_canceled(self) -> None:
        state = self.tmp / "state.json"
        presets = _slow_presets()
        server = pc_office_server.OfficeBridgeServer(
            ("127.0.0.1", 0), None, token="live-test-token", presets=presets,
            token_file=None, tunnel_file=None, state_file=state, save_minutes_enabled=False,
            projects=pc_office_server.ProjectRegistry(None, None), inbox_dir=self.tmp / "inbox")
        try:
            server.jobs.create("exec", "먼저 도는 작업", ["codex"], 60)
            queued = server.jobs.create("exec", "대기 중이던 작업", ["codex"], 60, queue_if_busy=True)
            self.assertEqual(queued["status"], "queued")
        finally:
            # 대기열을 건드리지 않고 그대로 닫는다(재시작 시나리오).
            server.server_close()

        restored = pc_office_server.OfficeBridgeServer(
            ("127.0.0.1", 0), None, token="live-test-token", presets=presets,
            token_file=None, tunnel_file=None, state_file=state, save_minutes_enabled=False,
            projects=pc_office_server.ProjectRegistry(None, None), inbox_dir=self.tmp / "inbox")
        try:
            snap = restored.jobs.snapshot(queued["job_id"]) or {}
            self.assertEqual(snap.get("status"), "canceled")
            self.assertTrue(snap.get("interrupted"))
            self.assertEqual(restored.jobs.queue_state()["total"], 0)
            self.assertEqual(restored.jobs.stats()["active"], 0)
        finally:
            restored.server_close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
