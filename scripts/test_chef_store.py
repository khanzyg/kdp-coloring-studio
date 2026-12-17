"""임시 상태 폴더에 실제로 저장한 결과와 재시작 동작을 확인한다."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from chef import ChefError
from chef.store import ChefStore


class StoreTests(unittest.TestCase):
    """작업 파일과 시도별 재개 정보를 검증한다."""

    def setUp(self):
        """각 검사를 독립된 임시 폴더에서 시작한다."""
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.store = ChefStore(self.root)
        self.job = self.store.create_job("제목", "목표", {"project": "demo"})
        self.key = self.job["job_id"]
        self.folder = self.root / "jobs" / self.key

    def test_save_load(self):
        """작업과 계획을 분리 저장하고 논리적으로 합쳐 읽는다."""
        self.assertRegex(self.key, r"^job_[0-9a-f]{12}$")
        self.job.update(status="running", plan={"tasks": [{"id": "A"}]})
        self.store.save_job(self.job)
        self.assertEqual(ChefStore(self.root).load_job(self.key), self.job)
        for name in ("worktrees", "attempts", "checkpoints", "job.json", "plan.json"):
            self.assertTrue((self.folder / name).exists())

    def test_list_jobs_orders_equal_timestamps_by_submit_sequence(self):
        """같은 마이크로초에 만들어진 작업도 제출 순서를 지킨다."""
        keys = [self.key]
        for _ in range(4):
            keys.append(self.store.create_job("같은 시각", "목표")["job_id"])
        for key in keys:
            job = self.store.load_job(key)
            job["created_at"] = "2026-12-17T12:00:00.000000+09:00"
            self.store.save_job(job)
        self.assertEqual([job["job_id"] for job in self.store.list_jobs()], keys)
        self.assertEqual([job["job_id"] for job in ChefStore(self.root).list_jobs()], keys)

    def test_created_seq_mixed_types_do_not_break_order(self):
        """손으로 고쳐 created_seq 가 문자열이 된 작업도 정렬이 깨지지 않는다."""
        job = self.store.load_job(self.key)
        job["created_at"] = "2026-12-17T12:00:00.000000+09:00"
        job["created_seq"] = "2"
        self.store.save_job(job)
        other = self.store.create_job("둘째", "목표")
        second = self.store.load_job(other["job_id"])
        second["created_at"] = job["created_at"]
        second["created_seq"] = 1
        self.store.save_job(second)
        self.assertEqual([j["job_id"] for j in self.store.list_jobs()],
                         [other["job_id"], self.key])

    def test_checkpoints(self):
        """같은 본문은 같은 파일에 저장하고 각 시도의 재개 정보를 보존한다."""
        self.assertIsNone(self.store.latest_attempt(self.key, "준비"))
        data = {"step": 2, "label": "준비"}
        paths = []
        for n in (1, 2):
            attempt = self.store.save_attempt(self.key, "준비", {"status": "running"})
            key = attempt["attempt_id"]
            self.assertRegex(key, rf"^att_준비_{n}_[0-9a-f]{{6}}$")
            path = self.store.save_checkpoint(self.key, "준비", key, data)
            paths.append(path)
            self.store.save_attempt(self.key, "준비", attempt)
            latest = self.store.latest_attempt(self.key, "준비")
            self.assertEqual(latest["resume_from"], str(path))
            self.assertEqual(latest["status"], "running")
        self.assertEqual(paths[0], paths[1])
        self.assertEqual(path.stem, hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertEqual(self.store.load_checkpoint(path), data)
        path.write_text('{"step":3}', encoding="utf-8")
        with self.assertRaises(ChefError) as error:
            self.store.load_checkpoint(path)
        self.assertEqual(error.exception.code, "checkpoint_corrupt")
        self.assertTrue(list(path.parent.glob(path.name + ".corrupt-*")))

    def test_restore(self):
        """계획만 있는 실행 작업의 미완 과제와 원래 대기 순서를 복원한다."""
        tasks = [{"id": "a", "status": "done"}, {"id": "b"}, {"id": "c", "status": "canceled"}]
        self.job.update(status="running", plan={"tasks": tasks})
        self.store.save_job(self.job)
        plan = (self.folder / "plan.json").read_bytes()
        attempt = self.store.save_attempt(self.key, "b", {"status": "running"})
        path = self.store.save_checkpoint(self.key, "b", attempt["attempt_id"], {"ok": True})
        queued = [self.store.create_job(str(i), "대기") for i in range(3)]
        for _ in range(2):
            restored = ChefStore(self.root).restore()
            self.assertEqual(restored["queued"], queued)
            job, = restored["resuming"]
            self.assertEqual(job["status"], "resuming")
            self.assertEqual(job["resume_tasks"], ["b"])
            self.assertEqual(job["resume_from"]["b"], str(path))
            self.assertEqual(self.store.load_job(self.key), job)
            self.assertEqual((self.folder / "plan.json").read_bytes(), plan)
        path.write_bytes(b"bad")
        restored = self.store.restore()
        self.assertEqual(restored["queued"], queued)
        self.assertEqual(restored["resuming"], [])

    def test_resume_assembly_and_review(self):
        for phase in ("assembling", "reviewing"):
            with self.subTest(phase=phase):
                self.job.update(status=phase, tasks={"first": {"status": "done"}, "second": {"status": "running"}})
                self.store.save_job(self.job)
                resumed, = self.store.restore()["resuming"]
                self.assertEqual(resumed["resume_tasks"], ["second"])
                self.assertEqual(resumed["status"], "resuming")

    def test_corrupt_state(self):
        """손상된 상태나 시도 하나 때문에 정상 작업의 복구가 중단되지 않는다."""
        good = self.store.create_job("유지", "대기")
        self.job.update(status="running", tasks=[{"id": "a"}])
        self.store.save_job(self.job)
        attempt = self.store.save_attempt(self.key, "a", {})
        path = self.folder / "attempts" / "a" / (attempt["attempt_id"] + ".json")
        path.write_bytes(b"broken")
        self.assertEqual(self.store.restore()["queued"], [good])
        self.assertTrue(list(path.parent.glob(path.name + ".corrupt-*")))
        self.job["tasks"] = [None]
        self.store.save_job(self.job)
        self.assertEqual(self.store.restore()["queued"], [good])
        (self.folder / "job.json").write_bytes(b"broken")
        self.assertEqual(self.store.list_jobs(), [good])
        self.assertTrue(list(self.folder.glob("job.json.corrupt-*")))

    def test_mismatched_fields(self):
        """문법은 정상이어도 시도 번호나 생성 시각이 잘못되면 보존 후 거부한다."""
        row = self.store.save_attempt(self.key, "a", {})
        path = self.folder / "attempts" / "a" / (row["attempt_id"] + ".json")
        row["attempt_id"] = "att_a_2_000000"
        path.write_text(json.dumps(row), encoding="utf-8")
        with self.assertRaises(ChefError):
            self.store.latest_attempt(self.key, "a")
        self.assertTrue(list(path.parent.glob(path.name + ".corrupt-*")))
        self.job["created_at"] = []
        self.store.save_job(self.job)
        self.assertEqual(self.store.list_jobs(), [])
        self.assertTrue(list(self.folder.glob("job.json.corrupt-*")))

    def test_paths(self):
        """식별자와 외부 파일을 이용한 경로 이탈을 거부한다."""
        with self.assertRaises(ChefError):
            self.store.load_job("../jobs")
        for bad in ("..", "../a", "x\\a", "a:b", "CON"):
            with self.assertRaises(ChefError):
                self.store.save_attempt(self.key, bad, {})
        with self.assertRaises(ChefError):
            self.store.load_checkpoint(self.root.parent / "outside.json")


if __name__ == "__main__":
    unittest.main()
