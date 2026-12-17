"""승인 결정의 선착 처리, 재생과 만료를 검증한다."""

import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from chef import ChefError
from chef.approvals import ApprovalGate, action_requires_approval, role_of, skill_write_requires_approval
from chef.config import ChefConfig
from chef.events import EventLog
from chef.store import ChefStore


class ApprovalTests(unittest.TestCase):
    """두 채널을 같은 저장소와 가짜 시계에 연결한다."""

    def setUp(self):
        """격리한 작업과 승인 저장소를 만든다."""
        root = self.enterContext(tempfile.TemporaryDirectory())
        self.cfg = ChefConfig.load(root, state_dir="state")
        self.store = ChefStore(self.cfg.state_root())
        self.events = EventLog(self.store.root)
        self.now = 100
        self.gate = ApprovalGate(self.store, self.events, self.cfg, lambda: self.now)
        self.job = self.store.create_job("검수", "시험")["job_id"]

    def test_replay_and_conflict(self):
        """최초 승인과 반대되는 요청을 구별하고 재부팅 후에도 판정을 보존한다."""
        request = self.gate.request(self.job, "publish", "게시", idempotency_key="req")
        self.assertRegex(request.approval_id, "^apr_[0-9a-f]{12}$")
        replay = self.gate.request(self.job, "publish", "게시", idempotency_key="req")
        self.assertTrue(replay.replayed)
        self.assertEqual(replay.approval_id, request.approval_id)
        with self.assertRaises(ChefError) as caught:
            self.gate.request(self.job, "publish", "수정", idempotency_key="req")
        self.assertEqual(caught.exception.code, "idempotency_conflict")
        first = self.gate.decide(request.approval_id, "approve", "홍", "pc", "yes")
        gate = ApprovalGate(self.store, self.events, self.cfg)
        second = gate.decide(request.approval_id, "approve", "홍", "phone", "yes")
        self.assertEqual(second, dict(first, replayed=True))
        self.assertEqual(second["channel"], "pc")
        with self.assertRaises(ChefError) as caught:
            gate.decide(request.approval_id, "reject", "홍", "phone", "yes")
        self.assertEqual(caught.exception.code, "already_decided")
        self.assertEqual(caught.exception.current["status"], "granted")
        self.assertEqual(gate.pending(self.job), [])
        self.assertEqual([e["event_type"] for e in self.events.since()], ["approval.pending", "approval.granted"])

    def test_competition(self):
        """실제 동시 요청 중 한 쪽만 성공한다."""
        aid = self.gate.request(self.job, "publish", "게시").approval_id
        barrier = Barrier(2)

        def race(channel, decision):
            barrier.wait(timeout=3)
            try:
                return self.gate.decide(aid, decision, channel, channel)["status"]
            except ChefError as exc:
                return exc.code

        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(race, ("pc", "phone"), ("approve", "reject")))
        winner = self.gate.get(aid)
        self.assertCountEqual(results, [winner.status, "already_decided"])
        self.assertEqual(len(self.events.since()), 2)
        self.assertEqual(self.events.tail(1)[0]["payload"]["channel"], winner.channel)

    def test_expiry(self):
        """만료 시각 이후 결정할 수 없고 이벤트가 중복되지 않는다."""
        record = self.gate.request(self.job, "payment", "결제", ttl_s=5)
        self.now += 5
        self.assertEqual(self.gate.pending(self.job), [])
        self.assertEqual(self.gate.get(record.approval_id).status, "expired")
        with self.assertRaises(ChefError) as caught:
            self.gate.decide(record.approval_id, "approve", "홍", "phone")
        self.assertEqual(caught.exception.code, "approval.expired")
        self.assertEqual([e["event_type"] for e in self.events.since()], ["approval.pending", "approval.expired"])

    def test_rules(self):
        """행위·공용 스킬·역할 경계가 변하지 않아야 한다."""
        for action in ("read", "draft", "local_write"):
            self.assertFalse(action_requires_approval(action))
        for action in ("publish", "send", "payment", "delete", "account_change", "external_share", "paid_ai", "?"):
            self.assertTrue(action_requires_approval(action))
        for path in (".agents/skills/sample/SKILL.md", r"X:\base\.agents\skills\demo.txt"):
            self.assertFalse(skill_write_requires_approval(path, "create"))
            for mode in ("delete", "overwrite"):
                self.assertTrue(skill_write_requires_approval(path, mode))
        self.assertEqual([role_of(s) for s in ("assemble", "judge", "final_review")],
                         ["worker", "chef", "external_ai"])


if __name__ == "__main__":
    unittest.main()
