"""Test the production Chef dispatch entry point with a temporary approval ledger."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from chef import api, ChefError
from chef.executor import FakeExecutor
import office_approvals as ledger


class UnifiedChefTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, CHEF_ENABLED="true"))
        self.db = self.root / "test.db"
        ledger.init_db(self.db)
        self.app = self.start()

    def start(self):
        app = api.build_chef_app(self.root, state_dir=self.root / "state", executor=FakeExecutor([]),
                                 approval_db=self.db, unified=True)
        self.addCleanup(app.close)
        return app

    def post(self, route, data):
        return api.dispatch(self.app, "POST", "/api/chef/" + route, {}, data,
                            caller_id="muse", caller_role="exec", loopback=True, human=True)

    def dispatch(self):
        args = dict(prompt="draft", agent="codex", idempotency_key="test", caller="yongmin")
        status, item = self.post("dispatch", args)
        self.assertEqual(status, 200, item)
        return item

    def test_dispatch_restart_binds_server_identity(self):
        job = self.dispatch()
        self.assertEqual(job["status"], "approval_pending")
        self.assertEqual(self.dispatch()["job_id"], job["job_id"])
        self.app.close()
        self.app = self.start()
        self.assertEqual(self.dispatch()["status"], "approval_pending")
        rows = ledger.snapshot(self.db)
        self.assertEqual(len(rows["items"]), 1)
        row = rows["items"][0]
        self.assertEqual((row["caller"], row["status"], row["target"]), ("muse", "pending", job["job_id"]))
        self.assertEqual(row["approval_id"], job["approval_id"])
        for action in ("approve", "reject"):
            self.assertEqual(self.post(f"jobs/{job['job_id']}/{action}", {"actor": "yongmin"})[0], 403)
        with self.assertRaisesRegex(ChefError, "용민"):
            self.app.engine.gate.decide(job["approval_id"], "approve", "yongmin", "pc")
        self.assertEqual(self.post("jobs", dict(title="another", auto_approve=True))[0], 403)
        self.assertEqual(self.post(f"jobs/{job['job_id']}/phone-ai", dict(decision="start_without"))[0], 403)
        self.assertEqual(self.post(f"jobs/{job['job_id']}/stop", {})[0], 200)
        self.assertEqual(ledger.snapshot(self.db)["items"][0]["status"], "cancelled")

    def test_classifier_and_disabled_delegation(self):
        from chef.approvals import classify_action
        for prompt, action in (("변경을 푸시", "publish"), ("푸쉬", "publish"), ("upload", "publish"),
                               ("external_share", "external_share"), ("외부 전송", "send"),
                               ("account_change", "account_change")):
            self.assertEqual(classify_action(prompt), action)
        status, result = self.post("jobs", {"title":"test", "auto_approve":False, "auto_approve_steps":[]})
        self.assertEqual(status, 200, result)
        self.assertFalse(result["job"]["auto_approve"])
        for body in ({"auto_approve":True}, {"auto_approve_steps":["step1_spec"]}):
            self.assertEqual(self.post("jobs", dict(title="test", **body))[0], 403)

    def test_historical_grant_stays_byte_identical(self):
        self.app.close()
        old = api.build_chef_app(self.root, state_dir=self.root/"state", executor=FakeExecutor([]))
        try:
            job = old.engine.create_job({"title":"archived"})
            record = old.engine.gate.request(job["job_id"], "publish", "publish")
            old.engine.gate.decide(record.approval_id, "approve", "fixture", "pc")
            path = old.engine.gate._path(record.approval_id)
            before = path.read_bytes()
        finally:
            old.close()
        self.app = self.start()
        self.assertEqual(self.app.engine.gate.get(record.approval_id).status, "granted")
        self.assertEqual(ledger.snapshot(self.db)["items"], [])
        self.assertEqual(path.read_bytes(), before)

    def test_missing_ledger_does_not_approve(self):
        self.db.unlink()
        status, _ = self.post("dispatch", dict(prompt="draft", agent="codex", idempotency_key="test"))
        self.assertEqual(status, 503)
        self.assertFalse(self.db.exists())
        ledger.init_db(self.db)
        self.assertEqual(self.dispatch()["status"], "approval_pending")
        self.assertEqual(len(ledger.snapshot(self.db)["items"]), 1)


if __name__ == "__main__":
    unittest.main()
