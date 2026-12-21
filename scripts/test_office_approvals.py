"""Isolated approval lifecycle checks; no service, engine or credentials are used."""
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import office_approvals as ledger


class ApprovalTests(unittest.TestCase):
    def setUp(self):
        root = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(root) / "ledger.db"
        ledger.init_db(self.path)
        self.fields = dict(mode="bridge", caller="muse", scope="local", target="sample",
                           summary="save", dispatch_id="dispatch_1", task_id="task_1",
                           run_id="run_1", approval_id="approval_1", bridge_id="bridge_1",
                           content={"page": 3})

    def register(self, **changes):
        return ledger.register_request(self.path, **dict(self.fields, **changes))

    def decide(self, rid, vote="approve", actor="yongmin"):
        return ledger.decide(self.path, rid, vote, principal=actor,
                             verifier=lambda candidate: candidate == actor, reason="checked")

    def claim(self, rid, **changes):
        fields = dict(self.fields, **changes)
        del fields["mode"]
        return ledger.claim_bridge(self.path, rid, **fields)

    def test_concurrent_replay_restart(self):
        with ThreadPoolExecutor(6) as pool:
            ids = list(pool.map(lambda _: self.register()["id"], range(12)))
        self.assertEqual(len(set(ids)), 1)
        rid = ids[0]

        def vote(choice):
            try:
                return self.decide(rid, choice)["status"]
            except ledger.ApprovalError as exc:
                return exc.code

        with ThreadPoolExecutor(6) as pool:
            results = list(pool.map(vote, ["approve", "deny"] * 6))
        ledger.init_db(self.path)
        data = ledger.snapshot(self.path)
        self.assertEqual(set(results), {data["items"][0]["status"]})
        self.assertFalse(data["can_decide"])
        self.assertEqual([e["kind"] for e in data["events"]], ["requested", data["items"][0]["status"]])
        self.assertEqual(len({e["id"] for e in data["events"]}), 2)
        self.assertEqual(data["items"][0]["decided_by"], "yongmin")
        self.assertEqual(data["items"][0]["reason"], "checked")
        self.assertNotIn("content", data["items"][0])

    def test_authorization(self):
        rid = self.register()["id"]
        for actor in ("muse", "mungchi", "형", "뭉치"):
            with self.assertRaisesRegex(ledger.ApprovalError, "forbidden"):
                self.decide(rid, actor=actor)
        with self.assertRaisesRegex(ledger.ApprovalError, "forbidden"):
            ledger.decide(self.path, rid, "approve", principal="yongmin")
        with self.assertRaisesRegex(ledger.ApprovalError, "forbidden"):
            ledger.decide(self.path, rid, "deny", principal="yongmin", verifier=lambda _: False)
        with self.assertRaisesRegex(ledger.ApprovalError, "self_approval"):
            self.decide(self.register(caller="yongmin")["id"])

    def test_action_changes(self):
        for key, changed in (("summary", "upload"), ("scope", "cloud"), ("target", "another"),
                             ("content", {"page": 4})):
            self.fields["dispatch_id"] = "dispatch_" + key
            rid = self.register()["id"]
            self.decide(rid)
            with self.assertRaisesRegex(ledger.ApprovalError, "approval_mismatch"):
                self.claim(rid, **{key: changed})
            new = self.register(**{key: changed})
            self.assertNotEqual(new["id"], rid)
            self.assertEqual(new["status"], "pending")
            self.assertEqual(self.register()["status"], "cancelled")
            with self.assertRaises(ledger.ApprovalError):
                self.claim(rid)

    def test_one_shot_receipt(self):
        rid = self.register()["id"]
        self.decide(rid)
        def claim(_):
            try:
                return self.claim(rid)["execution_status"]
            except ledger.ApprovalError as exc:
                return exc.code
        with ThreadPoolExecutor(5) as pool:
            results = list(pool.map(claim, range(8)))
        self.assertEqual(results.count("claimed"), 1)
        self.assertEqual(results.count("already_claimed"), 7)
        with self.assertRaisesRegex(ledger.ApprovalError, "already_claimed"):
            self.register(target="new")
        for _ in range(2):
            done = ledger.finish_bridge(self.path, rid, result="ok")
            self.assertEqual(done["receipt"], "ok")
        with self.assertRaisesRegex(ledger.ApprovalError, "receipt_conflict"):
            ledger.finish_bridge(self.path, rid, result="failed")

    def test_expiry_cancel(self):
        with patch.object(ledger.time, "time", return_value=100):
            a = self.register(ttl_seconds=2)
            self.decide(a["id"])
            b = self.register(dispatch_id="second", ttl_seconds=2)
        with patch.object(ledger.time, "time", return_value=102):
            with self.assertRaisesRegex(ledger.ApprovalError, "expired"):
                self.claim(a["id"])
            with self.assertRaisesRegex(ledger.ApprovalError, "expired"):
                self.decide(b["id"])
            self.assertEqual({i["status"] for i in ledger.snapshot(self.path)["items"]}, {"expired"})
        c = self.register(dispatch_id="third")
        self.decide(c["id"])
        ledger.cancel(self.path, c["id"])
        with self.assertRaises(ledger.ApprovalError):
            self.claim(c["id"], dispatch_id="third")

    def test_missing_store_and_field_limits(self):
        for op in (ledger.snapshot, lambda path: ledger.register_request(path, **self.fields)):
            missing = self.path.parent / "missing.db"
            with self.assertRaisesRegex(ledger.ApprovalError, "ledger_unavailable"):
                op(missing)
            self.assertFalse(missing.exists())
        for fields in (dict(dispatch_id="--inject"), dict(summary="x"*241), dict(ttl_seconds=-1)):
            with self.assertRaises(ledger.ApprovalError):
                self.register(**fields)

    def mock_orca(self):
        f = self.fields
        return ledger.MockOrca(workers={f["dispatch_id"]: {"taskId": f["task_id"], "approvalId": f["approval_id"]}},
                               tasks={f["task_id"]: {"runId": f["run_id"]}},
                               approvals={f["approval_id"]: dict(taskId=f["task_id"], runId=f["run_id"],
                                 status="pending", **{k:f[k] for k in ("scope","target","summary","caller","content")})})

    def test_mock_registration_trusted_lookup(self):
        adapter = self.mock_orca()
        for run_id in ("run_wrong", "--flag"):
            with self.assertRaisesRegex(ledger.ApprovalError, "orca_identity_mismatch"):
                ledger.register_mock_orca(self.path, adapter, dispatch_id="dispatch_1", expected_run_id=run_id)
        self.assertEqual(ledger.snapshot(self.path)["items"], [])
        row = ledger.register_mock_orca(self.path, adapter, dispatch_id="dispatch_1", expected_run_id="run_1")
        self.assertEqual(row["run_id"], "run_1")
        self.assertEqual(row["task_id"], "task_1")
        self.assertEqual(row["approval_id"], "approval_1")
        self.assertFalse(adapter.calls)

    def test_orca_denial_and_lost_reply(self):
        for vote in ("approve", "deny"):
            self.fields.update(dispatch_id="dispatch_"+vote, approval_id="approval_"+vote)
            a = self.register(mode="orca")
            self.decide(a["id"], vote)
            adapter = self.mock_orca()
            with self.assertRaisesRegex(ledger.ApprovalError, "receipt_unconfirmed"):
                ledger.simulate_orca(self.path, a["id"], adapter, lose_reply=True)
            for _ in range(2):
                done = ledger.simulate_orca(self.path, a["id"], adapter)
                self.assertEqual(done["execution_status"], "completed")
            self.assertEqual(adapter.calls, [dict(run_id="run_1", task_id="task_1",
                                                 approval_id=self.fields["approval_id"], decision=vote)])
            with self.assertRaisesRegex(ledger.ApprovalError, "approval_conflict"):
                self.register(mode="orca", dispatch_id="alias")

    def test_masking_and_original_reason_preserved(self):
        fields = dict(summary="password=sample-private-value", target="token=sample-private-value")
        row = self.register(**fields)
        rid = row["id"]
        ledger.decide(self.path, rid, "approve", principal="yongmin", verifier=lambda _: True,
                      reason="token=sample-private-value")
        ledger.cancel(self.path, rid, reason="retired")
        row = ledger.snapshot(self.path)["items"][0]
        self.assertNotIn("sample-private-value", repr(row))
        self.assertEqual(row["reason"], "[가림]")
        self.assertEqual(row["cancellation_reason"], "retired")

    def test_structured_registration_and_delivery_proof(self):
        req = {"approvalId":"approval_1", "worker":{"taskId":"task_1", "dispatchId":"dispatch_1"}}
        args = {k:self.fields[k] for k in ("caller", "summary", "scope", "target", "content")}
        lookup = lambda k: {"taskId":k, "runId":"run_1"}
        with self.assertRaisesRegex(ledger.ApprovalError, "orca_identity_mismatch"):
            ledger.register_orca(self.path, req, lookup, expected_run_id="run_other", **args)
        row = ledger.register_orca(self.path, req, lookup, **args)
        self.decide(row["id"])
        adapter = self.mock_orca()
        with self.assertRaisesRegex(ledger.ApprovalError, "receipt_unconfirmed"):
            ledger.simulate_orca(self.path, row["id"], adapter, lose_reply=True)
        self.assertEqual(adapter.argv, [("orca","orchestration","approve","--dispatch","dispatch_1",
                                        "--prompt","approval_1","--reason","checked")])
        good = adapter.receipts["approval_1"]
        for key in ("approvalId", "dispatchId", "decision"):
            adapter.receipts["approval_1"] = dict(good, **{key:"mismatch"})
            with self.assertRaisesRegex(ledger.ApprovalError, "receipt_unconfirmed"):
                ledger.simulate_orca(self.path, row["id"], adapter)
        self.assertEqual(len(adapter.calls), 1)

    def test_orca_mismatch_and_unknown_receipt(self):
        rid = self.register(mode="orca")["id"]
        self.decide(rid)
        with self.assertRaisesRegex(ledger.ApprovalError, "mock_required"):
            ledger.simulate_orca(self.path, rid, object())
        for mutate in (lambda a: a.tasks["task_1"].update(runId="run_other"),
                       lambda a: a.workers["dispatch_1"].update(taskId="unknown"),
                       lambda a: a.approvals["approval_1"].update(scope="different")):
            adapter = self.mock_orca()
            mutate(adapter)
            with self.assertRaises(ledger.ApprovalError):
                ledger.simulate_orca(self.path, rid, adapter)
            self.assertFalse(adapter.calls)
        adapter = self.mock_orca()
        with self.assertRaises(ledger.ApprovalError):
            ledger.simulate_orca(self.path, rid, adapter, lose_reply=True)
        adapter.approvals["approval_1"]["status"] = "denied"
        with self.assertRaisesRegex(ledger.ApprovalError, "receipt_unconfirmed"):
            ledger.simulate_orca(self.path, rid, adapter)
        self.assertEqual(len(adapter.calls), 1)


if __name__ == "__main__":
    unittest.main()
