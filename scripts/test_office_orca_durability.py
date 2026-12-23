"""Restart and lost-receipt checks with two private ledgers and a persistent fake."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import office_approvals as approvals
import office_orca_dispatch as dispatch
import office_orca_lease as leases
from test_office_orca_dispatch import Fake


HERE = Path(__file__).resolve().parent
COPIES = (
    "office_approvals.py", "office_redaction.py", "chef/__init__.py", "chef/redact.py",
    "office_orca.py", "office_orca_cli.py", "office_orca_lease.py", "office_orca_dispatch.py",
    "test_office_orca_dispatch.py", "test_office_orca_durability.py",
)
CRASH_EXIT = 47
CREATION = ["run-create", "task-create", "worker-start"]
TASK = "task_restart"


def run_step(args):
    root = HERE.parent
    if root != Path.cwd() or not (root / "isolated-durability.test").is_file():
        raise RuntimeError("Expected isolated fixture")
    db, ap = root / "leases.db", root / "approvals.db"
    leases.init_db(db)
    approvals.init_db(ap)
    state = root / "fake.json"
    fake = Fake()
    if state.exists():
        vars(fake).update(json.loads(state.read_text(encoding="utf-8")))

    def save():
        temp = state.with_suffix(".tmp")
        temp.write_text(json.dumps(vars(fake)), encoding="utf-8")
        os.replace(temp, state)

    def mutate(op, **fields):
        result = Fake.mutate(fake, op, **fields)
        save()
        if op == args.get("crash_after"):
            # The fake applied the operation. The caller never receives the acknowledgement.
            os._exit(CRASH_EXIT)
        return result

    action = args["action"]
    body = dict(task_id=args.get("task", TASK), agent="codex", scope="project",
                title=dispatch.SAFE_TITLE, instruction=dispatch.SAFE_INSTRUCTION)
    if args.get("preflight"):
        body["title"] = "Fixture request with preflight"
    # Keep the injected hook separate from the serialized fake's instance data.
    class Adapter:
        def __getattr__(self, name):
            return mutate if name == "mutate" else getattr(fake, name)

    with patch.object(dispatch, "cli", Adapter()), patch.object(dispatch, "ROOT", root):
        if action == "initialize":
            leases.initialize_commander(db, actor="operator", commander="말랑이")
        elif action == "handover":
            leases.handover(db, actor="말랑이", commander="뭉치")
        elif action == "dispatch":
            if args.get("crash_after") == "preflight-claim":
                transaction = leases._transaction

                def before_statement(sql):
                    if sql.lstrip().upper().startswith("INSERT INTO ORCA_DISPATCH("):
                        os._exit(CRASH_EXIT)

                @contextmanager
                def instrument(*values, **fields):
                    with transaction(*values, **fields) as connection:
                        connection.set_trace_callback(before_statement)
                        yield connection

                with patch.object(leases, "_transaction", instrument):
                    return dispatch.dispatch(db, ap, "muse", body)
            return dispatch.dispatch(db, ap, args.get("caller", "muse"), body)
        elif action == "fixture_wal":
            target = db if args["target"] == "leases" else ap
            with sqlite3.connect(target) as connection:
                return connection.execute("PRAGMA journal_mode=WAL").fetchone()[0]
        elif action == "snapshot":
            return dict(ledger=leases.snapshot(db), approvals=approvals.snapshot(ap),
                        calls=fake.calls, decisions=fake.decided)
        elif action == "prompt":
            fake.prompts[args["prompt"]] = "a" * 64
            save()
            dispatch.sync(db, ap)
            return next(row for row in approvals.snapshot(ap)["items"]
                        if row["approval_id"] == args["prompt"])
        elif action == "vote":
            return approvals.decide(ap, args["rid"], args["vote"], principal="yongmin",
                                    verifier=lambda _: True, reason="fixture decision")
        elif action == "deliver":
            return dispatch.deliver_approval(db, ap, "muse", args["rid"])
        elif action == "terminal":
            fake.worker_status = fake.task_status = "completed"
            fake.result = "ORCA_READ_OK"
            save()
        elif action == "sync":
            return dispatch.sync(db, ap)
        else:
            raise AssertionError(action)


class DurabilityTests(unittest.TestCase):
    def setUp(self):
        scratch = HERE.parent / "output" / "orca6" / "durability"
        scratch.mkdir(parents=True, exist_ok=True)
        tmp = tempfile.TemporaryDirectory(dir=scratch, prefix="fixture-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "isolated-durability.test").touch()
        # Bound worktree discovery before it can reach the checkout's .git.
        (self.root / ".git").mkdir()
        for relative in COPIES:
            target = self.root / "scripts" / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(HERE / relative, target)
        self.step("initialize")

    def step(self, action, **opts):
        program = self.root / "scripts" / Path(__file__).name
        result = subprocess.run(
            [sys.executable, "-B", "-E", "-s", "-X", "utf8", str(program), "--fixture-step"],
            cwd=self.root, input=json.dumps(dict(action=action, **opts)), encoding="utf-8",
            capture_output=True, timeout=15, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        expected = CRASH_EXIT if "crash_after" in opts else 0
        self.assertEqual(result.returncode, expected, result.stderr)
        if expected == 0:
            return json.loads(result.stdout)

    def test_lost_start_receipt_replay_and_commander_handover(self):
        self.step("dispatch", crash_after="worker-start")
        initial = self.step("snapshot")
        self.assertEqual(initial["calls"], CREATION)
        lease, = initial["ledger"]["leases"]
        self.assertEqual((lease["execution_id"], lease["state"]), ("run_demo", "active"))
        self.assertEqual(self.step("dispatch", task="task_neighbor"), {"error": "resource_busy"})
        recovered = self.step("dispatch")
        self.assertEqual((recovered["state"], recovered["dispatch_id"]), ("running", "ctx_abcdef012345"))
        self.assertEqual(self.step("dispatch")["dispatch_id"], recovered["dispatch_id"])
        self.step("handover")
        # 공동 출동: 핸드오버 뒤에도 원래 호출자는 자기 출동을 이어 간다.
        resumed = self.step("dispatch")
        self.assertEqual((resumed["state"], resumed["dispatch_id"]), ("running", "ctx_abcdef012345"))
        self.assertEqual(self.step("dispatch", caller="mungchi", task="task_neighbor"), {"error": "resource_busy"})
        after = self.step("snapshot")
        self.assertEqual(after["ledger"]["commander"], "뭉치")
        self.assertEqual(after["ledger"]["leases"], [lease])
        self.assertEqual(after["calls"], CREATION)
        self.step("terminal")
        ended, = self.step("sync")["runs"]
        self.assertEqual((ended["state"], ended["result"]), ("completed", "ORCA_READ_OK"))
        final = self.step("snapshot")
        self.assertEqual(final["ledger"]["leases"], [dict(lease, state="released")])
        self.assertEqual(final["calls"], CREATION)

    def test_approval_and_denial_evidence_after_lost_receipts(self):
        self.step("dispatch")
        for vote, status in (("approve", "approved"), ("deny", "denied")):
            with self.subTest(vote=vote):
                prompt = "approval_" + vote
                pending = self.step("prompt", prompt=prompt)
                rid = pending["id"]
                self.assertEqual(pending["status"], "pending")
                self.assertEqual(self.step("deliver", rid=rid), {"error": "approval_mismatch"})
                voted = self.step("vote", rid=rid, vote=vote)
                self.step("deliver", rid=rid, crash_after=vote)
                after_crash = self.step("snapshot")
                record = next(row for row in after_crash["approvals"]["items"] if row["id"] == rid)
                self.assertEqual((record["status"], record["execution_status"]), (status, "claimed"))
                self.assertEqual(after_crash["decisions"][prompt], vote)
                for _ in range(2):
                    self.assertEqual(self.step("deliver", rid=rid)["state"], status)
                observed = self.step("snapshot")
                items = observed["approvals"]["items"]
                row, = [item for item in items if item["id"] == rid]
                self.assertEqual(row["decided_at"], voted["decided_at"])
                self.assertEqual((row["status"], row["decided_by"], row["reason"], row["approval_id"]),
                                 (status, "yongmin", "fixture decision", prompt))
                self.assertEqual((row["execution_status"], row["receipt"]), ("completed", "orca_" + status))
                events = [e["kind"] for e in observed["approvals"]["events"] if e["request_id"] == rid]
                self.assertEqual(events, ["requested", status, "claimed", "receipt"])
                self.assertEqual(observed["calls"].count(vote), 1)
        self.assertEqual(observed["calls"], CREATION + ["approve", "deny"])

    def test_preflight_denial_survives_restart(self):
        pending = self.step("dispatch", preflight=True)
        self.assertEqual(pending["state"], "approval_required")
        self.step("vote", rid=pending["request_id"], vote="deny")
        self.assertEqual(self.step("dispatch", preflight=True), {"error": "approval_denied"})
        saved = self.step("snapshot")
        self.assertEqual(saved["calls"], [])
        self.assertEqual(saved["ledger"]["leases"], [])
        row, = saved["approvals"]["items"]
        self.assertEqual((row["id"], row["status"], row["decided_by"]),
                         (pending["request_id"], "denied", "yongmin"))

    def test_resume_after_preflight_claim_before_lease_commit(self):
        pending = self.step("dispatch", preflight=True)
        rid = pending["request_id"]
        self.step("vote", rid=rid, vote="approve")
        self.step("dispatch", preflight=True, crash_after="preflight-claim")
        before = self.step("snapshot")
        self.assertEqual(before["calls"], [])
        resumed = self.step("dispatch", preflight=True)
        previous, = before["approvals"]["items"]
        self.assertEqual(resumed.get("state"), "running",
                         dict(resume=resumed, decision=previous["status"],
                              execution=previous["execution_status"], leases=before["ledger"]["leases"],
                              calls=before["calls"]))
        self.assertEqual((previous["id"], previous["status"], previous["execution_status"]),
                         (rid, "approved", "unused"))
        self.assertEqual(before["ledger"]["leases"], [])
        self.assertEqual([e["kind"] for e in before["approvals"]["events"]], ["requested", "approved"])
        saved = self.step("snapshot")
        self.assertEqual(saved["calls"], CREATION)
        row, = saved["approvals"]["items"]
        self.assertEqual((row["id"], row["receipt"]), (rid, "accepted:run_demo"))
        self.assertEqual(self.step("dispatch", preflight=True)["dispatch_id"], resumed["dispatch_id"])
        self.assertEqual(self.step("snapshot")["calls"], CREATION)

    def assert_wal_refusal(self, target):
        pending = self.step("dispatch", preflight=True)
        self.step("vote", rid=pending["request_id"], vote="approve")
        self.assertEqual(self.step("fixture_wal", target=target), "wal")
        self.assertEqual(self.step("dispatch", preflight=True), {"error": "ledger_unavailable"})
        saved = self.step("snapshot")
        self.assertEqual(saved["approvals"]["items"][0]["execution_status"], "unused")
        self.assertEqual(saved["ledger"]["leases"], [])
        self.assertEqual(saved["calls"], [])

    def test_approval_wal_refuses_claim(self):
        self.assert_wal_refusal("approvals")

    def test_lease_wal_refuses_claim(self):
        self.assert_wal_refusal("leases")


if __name__ == "__main__":
    if sys.argv[1:] == ["--fixture-step"]:
        try:
            print(json.dumps(run_step(json.load(sys.stdin))))
        except dispatch.DispatchError as exc:
            print(json.dumps({"error": exc.code}))
    else:
        unittest.main()
