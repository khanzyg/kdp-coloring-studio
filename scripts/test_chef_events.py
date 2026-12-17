"""이벤트 기록과 SSE 구독의 회귀 검사."""

import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from chef import ChefError
from chef.events import EventLog


class EventTests(unittest.TestCase):
    """실제 임시 파일을 사용해 기록과 재생을 대조한다."""

    def setUp(self):
        """검사별로 빈 상태 폴더에서 시작한다."""
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        config = patch("chef.events.ChefConfig.load", return_value={"events_fsync": True, "queue_max": 2})
        config.start()
        self.addCleanup(config.stop)
        self.log = EventLog(self.root)

    def test_sequence_reboot_and_replay(self):
        """동시 쓰기 순서와 재부팅 후 재생 범위를 확인한다."""
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(self.log.append, ["start"] * 12))
        self.assertEqual([r["sequence"] for r in self.log.since()], list(range(1, 13)))
        last = self.log.latest_id()
        self.assertEqual(last, "evt-0000000012")
        self.assertEqual(json.loads((self.root / "events.meta.json").read_bytes())["last_sequence"], 12)
        other = EventLog(self.root)
        row = other.append("done", actor="worker", model="demo", message="완료")
        self.assertNotEqual(row["boot_id"], self.log.boot_id)
        self.assertRegex(row["boot_id"], r"^boot-\d{8}T\d{6}-[0-9a-f]{6}$")
        self.assertTrue(row["server_time"].endswith("+09:00"))
        self.assertEqual(row["sequence"], 13)
        self.assertEqual(other.since(last), [row])
        self.assertEqual(other.tail(1), [row])

    def test_filter_and_stream(self):
        """화면 초기 상태와 작업별 재생 및 하트비트를 확인한다."""
        stream = self.log.subscribe("a", heartbeat_s=0.01)
        self.assertEqual(next(stream), ": ping\n\n")
        self.log.append("hidden", job_id="b")
        row = self.log.append("started", job_id="a", message="첫째\n둘째")
        self.log.append("next", job_id="a")
        self.assertEqual(self.log.since(job_id="a", limit=1), [row])
        frame = next(stream)
        self.assertTrue(frame.startswith("id: evt-0000000002\nevent: started\ndata: "))
        self.assertTrue(frame.endswith("\n\n"))
        self.assertEqual(json.loads(frame.split("data: ", 1)[1]), row)
        self.assertIn("event: next\n", next(stream))
        self.assertEqual(self.log.snapshot_frame({"jobs": []}),
                         'id: evt-0000000003\nevent: snapshot\ndata: {"jobs":[]}\n\n')

    def test_filtered_heartbeat(self):
        """다른 작업의 새 이벤트가 있어도 하트비트가 밀리지 않는다."""
        stream = self.log.subscribe("a", heartbeat_s=15)
        self.log.append("busy", job_id="b")
        with patch("chef.events.monotonic", side_effect=[0, 1, 16]):
            self.assertEqual(next(stream), ": ping\n\n")

    def test_corruption_and_partial_tail(self):
        """손상 줄과 개행 없이 끊긴 마지막 줄이 후속 기록에 영향을 주지 않는다."""
        first = self.log.append("first")
        with (self.root / "events.jsonl").open("ab") as handle:
            handle.write(b'bad\n\xff\n{}\n{"sequence":')
        (self.root / "events.meta.json").write_text("{}", encoding="utf-8")
        with self.assertLogs("chef.events", level="WARNING") as captured:
            other = EventLog(self.root)
            last = other.append("last")
            self.assertEqual(other.since(), [first, last])
            self.assertEqual(other.tail(1), [last])
        self.assertEqual(len(captured.output), 1)
        self.assertEqual(last["sequence"], 2)
        self.assertTrue(list(self.root.glob("events.meta.json.corrupt-*")))

    def test_out_of_order_sequences_fall_back_to_full_scan(self):
        """손으로 고친(순번 역전) 로그에서도 since 는 전체 스캔과 같은 결과를 준다."""
        rows = []
        for seq in (3, 1, 2):
            rows.append((json.dumps({"event_id": f"evt-{seq:010d}", "sequence": seq, "boot_id": "b",
                                     "job_id": "job_a", "task_id": "", "attempt_id": "",
                                     "actor": "system", "model": "", "event_type": "job.created",
                                     "server_time": "t", "payload": {}}) + "\n").encode())
        self.log.path.write_bytes(b"".join(rows))
        self.log.meta.unlink(missing_ok=True)
        reopened = EventLog(self.root)
        self.assertIsNone(reopened._index)
        self.assertEqual([row["sequence"] for row in reopened.since("evt-0000000000")], [3, 1, 2])
        self.assertEqual([row["sequence"] for row in reopened.since("evt-0000000001")][:2], [3, 2])

    def test_payload_and_actor(self):
        """본문 제한은 UTF-8 바이트 기준이며 거절한 이벤트는 순번을 쓰지 않는다."""
        for params in [{"text": "가" * 1500}, {"actor": "unknown"},
                       {"job_id": 5}, {"extra": object()}, {"extra": float("nan")}]:
            with self.assertRaises(ChefError):
                self.log.append("test", **params)
        self.assertEqual(self.log.append("test", actor="phone-ai")["sequence"], 1)


if __name__ == "__main__":
    unittest.main()
