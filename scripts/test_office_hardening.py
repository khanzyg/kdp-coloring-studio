#!/usr/bin/env python3
"""test_office_hardening.py — PR-B/C 안정성 회귀 테스트.

검사하는 것
  · write_private_text: 고유 임시파일 + fsync + 원자 교체(동시 쓰기·잔여 .tmp 없음)
  · JobStore.abort_start: 스레드를 못 띄우면 슬롯을 즉시 돌려준다(4슬롯 고갈 방지)
  · 서버 종료(drain_jobs): 실행 중 자식 CLI 를 죽이고 스레드가 끝난다
  · 워치독(reap_stale): 스레드가 죽었는데 running 인 잡을 회수하고 슬롯을 반환한다
  · 제한 시간을 넘긴 running 잡도 회수된다

실행
  python scripts/test_office_hardening.py -v
"""

from __future__ import annotations

import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import pc_office_server  # noqa: E402


class AtomicWriteTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="mungchi-atomic-"))

    def tearDown(self) -> None:
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_writes_content_and_leaves_no_tmp(self) -> None:
        target = self.tmp / "state.json"
        pc_office_server.write_private_text(target, '{"a":1}')
        self.assertEqual(target.read_text(encoding="utf-8"), '{"a":1}')
        leftovers = [p.name for p in self.tmp.iterdir() if p.name != "state.json"]
        self.assertEqual(leftovers, [], f"임시파일이 남았습니다: {leftovers}")

    def test_replace_uses_unique_tmp_names(self) -> None:
        """고정 `.tmp` 이름이면 두 스레드가 같은 파일을 덮어썼다 — 이름이 서로 달라야 한다."""
        seen = []
        real_mkstemp = tempfile.mkstemp

        def spy(*args, **kwargs):
            fd, name = real_mkstemp(*args, **kwargs)
            seen.append(name)
            return fd, name

        target = self.tmp / "state.json"
        with mock.patch.object(pc_office_server.tempfile, "mkstemp", side_effect=spy):
            pc_office_server.write_private_text(target, "one")
            pc_office_server.write_private_text(target, "two")
        self.assertEqual(len(seen), 2)
        self.assertNotEqual(seen[0], seen[1], "임시파일 이름이 고정되어 있습니다")
        self.assertEqual(target.read_text(encoding="utf-8"), "two")

    def test_concurrent_writers_never_corrupt(self) -> None:
        target = self.tmp / "state.json"
        payloads = [f'{{"n":{i},"pad":"' + ("x" * 2000) + '"}' for i in range(8)]

        def writer(text: str) -> None:
            for _ in range(5):
                pc_office_server.write_private_text(target, text)

        threads = [threading.Thread(target=writer, args=(text,), daemon=True) for text in payloads]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=10)
        import json
        data = json.loads(target.read_text(encoding="utf-8"))
        self.assertIn(data["n"], range(8))
        self.assertEqual(len(data["pad"]), 2000)

    def test_partial_temp_file_is_removed_on_failure(self) -> None:
        target = self.tmp / "state.json"

        def boom(*_args, **_kwargs):
            raise OSError("disk full")

        with mock.patch.object(pc_office_server.tempfile, "mkstemp",
                               side_effect=tempfile.mkstemp) as _mk, \
             mock.patch.object(pc_office_server.os, "fsync", side_effect=boom):
            with self.assertRaises(OSError):
                pc_office_server.write_private_text(target, "data")
        self.assertEqual([p.name for p in self.tmp.iterdir()], [],
                         "실패한 쓰기의 임시파일이 남았습니다")


class SlotReturnTests(unittest.TestCase):
    """스레드 시작 실패는 슬롯 누수로 이어진다(MAX_ACTIVE_JOBS=4 고갈)."""

    def test_abort_start_returns_slot_and_marks_failed(self) -> None:
        store = pc_office_server.JobStore(max_kept=10, max_active=1)
        job = store.create("run", "슬롯 시험", ["codex"], 30)
        self.assertIsNotNone(job)
        self.assertIsNone(store.create("run", "두 번째", ["codex"], 30), "슬롯이 1개인데 2건이 잡힘")
        store.abort_start(job["job_id"], "스레드 시작 실패")
        self.assertEqual(store.stats()["active"], 0, "슬롯이 반환되지 않았습니다")
        snap = store.snapshot(job["job_id"])
        self.assertEqual(snap["status"], "error")
        self.assertEqual(snap["outcome"], "failed")
        self.assertEqual(snap["agents"]["codex"]["status"], "error")
        self.assertIsNotNone(store.create("run", "세 번째", ["codex"], 30), "슬롯이 고갈되었습니다")

    def test_finish_job_returns_slot_once(self) -> None:
        store = pc_office_server.JobStore(max_kept=10, max_active=2)
        job = store.create("run", "슬롯 시험", ["codex"], 30)
        store.finish_job(job["job_id"])
        self.assertEqual(store.stats()["active"], 0)
        store.finish_job(job["job_id"])          # 중복 호출이 음수로 내려가면 안 된다
        self.assertEqual(store.stats()["active"], 0)


    def test_finish_job_for_unknown_id_does_not_steal_slot(self) -> None:
        """200건 상한으로 정리된 잡의 늦은 finish_job 이 다른 잡의 슬롯을 깎으면 안 된다."""
        store = pc_office_server.JobStore(max_kept=10, max_active=2)
        job = store.create("run", "정상", ["codex"], 30)
        self.assertEqual(store.stats()["active"], 1)
        store.finish_job("job_doesnotexist")
        self.assertEqual(store.stats()["active"], 1, "없는 잡의 finish_job 이 슬롯을 깎았습니다")
        store.finish_job(job["job_id"])
        self.assertEqual(store.stats()["active"], 0)

    def test_abort_start_twice_releases_once(self) -> None:
        store = pc_office_server.JobStore(max_kept=10, max_active=2)
        other = store.create("run", "다른 잡", ["codex"], 30)
        job = store.create("run", "실패할 잡", ["codex"], 30)
        self.assertEqual(store.stats()["active"], 2)
        store.abort_start(job["job_id"], "첫 실패")
        store.abort_start(job["job_id"], "두 번째 호출")
        self.assertEqual(store.stats()["active"], 1, "슬롯이 두 번 반환됐습니다")
        self.assertIsNotNone(other)


class DrainAndWatchdogTests(unittest.TestCase):
    """종료 정리와 고착 잡 회수 — 진짜 파이썬 자식 프로세스로 확인한다."""

    SLOW = "import time; time.sleep(30)"

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="mungchi-drain-"))
        python = sys.executable
        presets = {
            "codex": {"label": "코덱스", "cmd": [python, "-c", self.SLOW], "timeout": 60},
        }
        self.server = pc_office_server.OfficeBridgeServer(
            ("127.0.0.1", 0), None, token="drain-token", presets=presets,
            token_file=None, tunnel_file=None, state_file=None,
            save_minutes_enabled=False,
            projects=pc_office_server.ProjectRegistry(None, pc_office_server.REPO_ROOT),
            inbox_dir=self.tmp / "inbox")
        self.addCleanup(self._close)

    def _close(self) -> None:
        try:
            self.server.drain_jobs(timeout=3)
        finally:
            self.server.server_close()
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _start(self) -> tuple:
        job = self.server.jobs.create("run", "정리 시험", ["codex"], 60)
        worker = threading.Thread(target=pc_office_server.run_job,
                                  args=(self.server, job, {"codex": "천천히"}), daemon=True)
        worker.start()
        self.server.jobs.attach_worker(job["job_id"], worker)
        return job, worker

    def test_drain_jobs_cancels_children_and_joins(self) -> None:
        job, worker = self._start()
        deadline = time.time() + 15
        while time.time() < deadline:
            snap = self.server.jobs.snapshot(job["job_id"]) or {}
            if snap.get("agents", {}).get("codex", {}).get("status") == "running":
                break
            time.sleep(0.05)
        started = time.time()
        canceled = self.server.drain_jobs(timeout=10)
        self.assertEqual(canceled, 1)
        self.assertLess(time.time() - started, 10, "자식 CLI 정리가 너무 오래 걸립니다")
        worker.join(timeout=5)
        self.assertFalse(worker.is_alive(), "종료 정리 후에도 작업 스레드가 살아 있습니다")
        self.assertEqual(self.server.jobs.snapshot(job["job_id"])["status"], "canceled")

    def test_watchdog_reaps_dead_thread(self) -> None:
        job = self.server.jobs.create("run", "고착 시험", ["codex"], 60)
        # 스레드가 이미 죽은 상태를 흉내낸다(ends without run_job finally).
        dead = threading.Thread(target=lambda: None)
        dead.start()
        dead.join()
        self.server.jobs.attach_worker(job["job_id"], dead)
        reaped = self.server.jobs.reap_stale()
        self.assertEqual(reaped, [job["job_id"]])
        snap = self.server.jobs.snapshot(job["job_id"])
        self.assertEqual(snap["status"], "error")
        self.assertEqual(snap["outcome"], "failed")
        self.assertEqual(snap["phase"], "finished")
        self.assertEqual(self.server.jobs.stats()["active"], 0, "슬롯이 반환되지 않았습니다")
        self.assertIn("예기치 않게", snap["agents"]["codex"]["error"])
        # 남은 에이전트가 새 CLI 를 띄우지 않도록 취소 신호가 켜져 있어야 한다
        event = self.server.jobs.cancel_event(job["job_id"])
        self.assertTrue(event is not None and event.is_set(), "회수했는데 취소 신호가 꺼져 있습니다")

    def test_watchdog_reaps_overtime_job(self) -> None:
        job = self.server.jobs.create("run", "시간 초과 시험", ["codex"], 5)
        job["started_at"] = time.time() - 120          # 제한 5초 + 유예 60초를 넘겼다
        alive = threading.Thread(target=lambda: time.sleep(5), daemon=True)
        alive.start()
        self.server.jobs.attach_worker(job["job_id"], alive)
        reaped = self.server.jobs.reap_stale()
        self.assertEqual(reaped, [job["job_id"]])
        snap = self.server.jobs.snapshot(job["job_id"])
        self.assertEqual(snap["outcome"], "failed")
        self.assertIn("강제 회수", snap["agents"]["codex"]["error"])

    def test_watchdog_leaves_healthy_job_alone(self) -> None:
        job, worker = self._start()
        self.assertEqual(self.server.jobs.reap_stale(), [])
        self.assertEqual(self.server.jobs.snapshot(job["job_id"])["status"], "running")
        self.server.jobs.cancel(job["job_id"])
        worker.join(timeout=10)


class OutcomeContractTests(unittest.TestCase):
    """outcome 계약 — 전원 실패인데 완료 연출이 나가던 문제(A5)를 값으로 갈라낸다."""

    def _store_with(self, statuses: dict) -> tuple:
        store = pc_office_server.JobStore(max_kept=10, max_active=5)
        job = store.create("run", "결과 계약", list(statuses), 30)
        for key, status in statuses.items():
            store.finish_agent(job["job_id"], key, status, "본문" if status == "ok" else "",
                               "" if status == "ok" else "실패", 1.0)
        store.finish_job(job["job_id"])
        return store, store.snapshot(job["job_id"])

    def test_all_ok_is_success(self) -> None:
        _store, snap = self._store_with({"codex": "ok", "claude": "ok"})
        self.assertEqual(snap["outcome"], "success")
        self.assertEqual(snap["status"], "done")
        self.assertEqual(snap["phase"], "finished")

    def test_partial(self) -> None:
        _store, snap = self._store_with({"codex": "ok", "claude": "error"})
        self.assertEqual(snap["outcome"], "partial")

    def test_all_failed_is_failed_not_success(self) -> None:
        _store, snap = self._store_with({"codex": "error", "claude": "timeout"})
        self.assertEqual(snap["status"], "done", "기존 status 는 종료 의미로 유지")
        self.assertEqual(snap["outcome"], "failed", "전원 실패는 성공 연출이면 안 된다")

    def test_running_job_has_no_outcome(self) -> None:
        store = pc_office_server.JobStore(max_kept=10, max_active=5)
        job = store.create("run", "진행 중", ["codex", "claude"], 30)
        snap = store.snapshot(job["job_id"])
        self.assertIsNone(snap["outcome"])
        self.assertEqual(snap["phase"], "running")
        self.assertGreaterEqual(snap["rev"], 1)
        self.assertEqual([e["type"] for e in snap["events"]], ["job.started"])
        self.assertTrue(snap["events"][0]["id"].startswith(snap["job_id"] + ":"))


if __name__ == "__main__":
    unittest.main()
