"""Phase 2 lease and commander contract. All state belongs to a temporary directory."""
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

import office_orca_lease as ledger


COMMANDER = "말랑이"
WATCHER = "뭉치"


def race(*actions):
    """Give simultaneous callers independent connections through the normal API."""
    barrier = threading.Barrier(len(actions), timeout=10)

    def attempt(action):
        barrier.wait()
        try:
            action()
        except ledger.LeaseError:
            return False
        return True

    with ThreadPoolExecutor(max_workers=len(actions)) as pool:
        futures = [pool.submit(attempt, action) for action in actions]
        return [future.result(timeout=20) for future in futures]


class OrcaLeaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Every test reads the same three worktrees. Each test owns its ledger.
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        root = Path(temp.name)
        cls.repo = root / "main"
        cls.peer = root / "peer"
        cls.other = root / "other"
        hooks = root / "empty-hooks"
        hooks.mkdir()
        git_env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        git_env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)

        def git(*args):
            subprocess.run(["git", "-c", f"core.hooksPath={hooks}", *args],
                           check=True, capture_output=True, timeout=20, env=git_env)

        for path in (cls.repo, cls.other):
            git("init", "--template=", "-q", "-b", "main", str(path))
        git("-C", str(cls.repo), "worktree", "add", "-q", "--orphan",
            "-b", "peer", str(cls.peer))
        (cls.repo / "sources").mkdir()

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = self.root / "leases.sqlite"
        ledger.init_db(self.db)

    def initialize(self, commander=COMMANDER):
        return ledger.initialize_commander(self.db, actor="operator", commander=commander)

    def snapshot(self):
        return ledger.snapshot(self.db)

    def claim(self, tag="a", **options):
        values = dict(actor=COMMANDER, task_id=f"task_{tag}", execution_id=f"run_{tag}",
                      engine="office", repo_id="repo_a", worktree=str(self.repo))
        values.update(options)
        return ledger.claim_lease(self.db, **values)

    def release(self, *, state="completed", **options):
        values = dict(actor=COMMANDER, task_id="task_a", execution_id="run_a",
                      read_state=lambda _: state)
        values.update(options)
        return ledger.release_lease(self.db, **values)

    def absent(self):
        ledger.mark_absent(self.db, actor="operator", commander=COMMANDER,
                           expected_version=self.snapshot()["version"])

    def recover(self, version, read_ids, **options):
        values = dict(actor="operator", commander=WATCHER, expected_version=version,
                      read_active_ids=read_ids)
        values.update(options)
        return ledger.recover_commander(self.db, **values)

    def test_read_of_missing_database_creates_no_state(self):
        missing = self.root / "missing.sqlite"
        with self.assertRaises(ledger.LeaseError):
            ledger.snapshot(missing)
        self.assertFalse(missing.exists())
        snapshot = self.snapshot()
        self.assertIsNone(snapshot["commander"])
        self.assertIsNone(snapshot["watcher"])
        self.assertEqual(snapshot["status"], "unassigned")
        self.assertEqual(snapshot["leases"], [])

    def test_snapshot_refuses_broken_or_unrelated_database_without_repair(self):
        unrelated = self.root / "other.sqlite"
        with closing(sqlite3.connect(unrelated)) as conn:
            conn.execute("CREATE TABLE unrelated (value TEXT)")
            conn.commit()
        broken = self.root / "broken.sqlite"
        broken.write_bytes(b"broken local fixture")
        for path in (unrelated, broken):
            with self.subTest(path=path.name):
                before = path.read_bytes()
                with self.assertRaises(ledger.LeaseError):
                    ledger.snapshot(path)
                self.assertEqual(path.read_bytes(), before)

    def test_initialization_race_has_one_global_owner(self):
        results = race(lambda: self.initialize(COMMANDER), lambda: self.initialize(WATCHER))
        self.assertCountEqual(results, [True, False])
        snapshot = self.snapshot()
        self.assertCountEqual([snapshot["commander"], snapshot["watcher"]], [COMMANDER, WATCHER])
        self.assertEqual(snapshot["status"], "active")

    def test_same_task_race_commits_exactly_one_engine_and_execution(self):
        self.initialize()
        results = race(lambda: self.claim(), lambda: self.claim(
            "b", task_id="task_a", engine="orca", repo_id="repo_other", worktree=str(self.other)))
        self.assertCountEqual(results, [True, False])
        row, = self.snapshot()["leases"]
        self.assertEqual(row["task_id"], "task_a")
        self.assertEqual((row["engine"], row["execution_id"]),
                         ("office", "run_a") if results[0] else ("orca", "run_b"))

    def test_execution_id_unique_during_and_after_a_lease(self):
        self.initialize()
        self.claim()
        for state in ("active", "released"):
            with self.subTest(state=state):
                if state == "released":
                    self.release()
                before = self.snapshot()
                with self.assertRaises(ledger.LeaseError):
                    self.claim("b", execution_id="run_a", repo_id="repo_other",
                               worktree=str(self.other), engine="orca")
                with self.assertRaises(ledger.LeaseError):
                    self.claim("b", task_id="task_a", repo_id="repo_other",
                               worktree=str(self.other), engine="orca")
                self.assertEqual(self.snapshot(), before)

    def test_same_physical_worktree_cannot_be_locked_twice(self):
        self.initialize()
        self.claim()
        alias = os.path.join(str(self.repo), "..", self.repo.name, ".")
        paths = [alias, str(self.repo / "sources")]
        if os.name == "nt" and self.repo.drive.endswith(":"):
            paths.extend((alias.upper(), "\\\\?\\" + str(self.repo)))
        for path in paths:
            with self.subTest(path=path), self.assertRaises(ledger.LeaseError):
                self.claim("b", engine="orca", repo_id="repo_b", worktree=path)
        self.assertEqual(len(self.snapshot()["leases"]), 1)

    def test_sibling_worktrees_can_run_then_release_independently(self):
        self.initialize()
        self.claim()
        self.claim("b", engine="orca", worktree=str(self.peer))
        self.release()
        self.claim("c")
        self.assertEqual({r["task_id"]: r["state"] for r in self.snapshot()["leases"]},
                         {"task_a": "released", "task_b": "active", "task_c": "active"})

    def check_common_git_lock(self, first_is_common):
        self.initialize()
        self.claim(git_common=first_is_common)
        with self.assertRaises(ledger.LeaseError):
            self.claim("sibling", repo_id="another_id", worktree=str(self.peer),
                       engine="orca", git_common=not first_is_common)
        self.claim("independent", repo_id="repo_other", worktree=str(self.other))

    def test_held_common_git_lock_excludes_sibling_with_alias_repo_id(self):
        self.check_common_git_lock(first_is_common=True)

    def test_requested_common_git_lock_detects_sibling_with_alias_repo_id(self):
        self.check_common_git_lock(first_is_common=False)

    def test_racing_distinct_tasks_cannot_both_lock_shared_git_metadata(self):
        self.initialize()
        results = race(lambda: self.claim(git_common=True), lambda: self.claim(
            "b", repo_id="another_id", engine="orca", worktree=str(self.peer)))
        self.assertCountEqual(results, [True, False])
        row, = self.snapshot()["leases"]
        self.assertEqual(row["task_id"], "task_a" if results[0] else "task_b")

    def test_logical_repo_id_common_lock_excludes_separate_clone(self):
        self.initialize()
        self.claim("common", git_common=True)
        with self.assertRaises(ledger.LeaseError):
            self.claim("clone", worktree=str(self.other), repo_id="repo_a")

    def test_unknown_keeps_locks_until_same_execution_confirmed_terminal(self):
        self.initialize()
        self.claim(git_common=True)
        ledger.mark_unknown(self.db, actor=COMMANDER, task_id="task_a")
        before = self.snapshot()
        self.assertEqual(before["leases"][0]["state"], "unknown")
        with self.assertRaises(ledger.LeaseError):
            self.claim("sibling", worktree=str(self.peer))
        for state in ("running", "unknown", "", None):
            with self.subTest(state=state), self.assertRaises(ledger.LeaseError):
                self.release(state=state)
        with self.assertRaises(ledger.LeaseError):
            self.release(execution_id="run_wrong")
        self.assertEqual(self.snapshot(), before)
        calls = []

        def read_terminal(execution_id):
            calls.append(execution_id)
            return "completed"

        self.release(read_state=read_terminal)
        self.assertEqual(calls, ["run_a"])
        self.claim("sibling", worktree=str(self.peer))

    def test_watcher_cannot_mutate_ledger_or_transfer_authority(self):
        self.initialize()
        self.claim()
        snap = self.snapshot()
        ver = snap["version"]
        forbidden = {
            "dispatch": lambda: self.claim("b", actor=WATCHER, worktree=str(self.other)),
            "reassign": lambda: self.claim(actor=WATCHER, engine="orca"),
            "cancel": lambda: self.release(actor=WATCHER, state="cancelled"),
            "record completion": lambda: self.release(actor=WATCHER, state="completed"),
            "unknown": lambda: ledger.mark_unknown(self.db, actor=WATCHER, task_id="task_a"),
            "initialize": lambda: ledger.initialize_commander(self.db, actor=WATCHER, commander=WATCHER),
            "handover": lambda: ledger.handover(self.db, actor=WATCHER, commander=WATCHER),
            "absent": lambda: ledger.mark_absent(self.db, actor=WATCHER, commander=COMMANDER,
                                                 expected_version=ver),
            "recover": lambda: self.recover(ver, lambda: {"run_a"}, actor=WATCHER),
        }
        for name, action in forbidden.items():
            with self.subTest(action=name):
                with self.assertRaises(ledger.LeaseError):
                    action()
                self.assertEqual(self.snapshot(), snap)

    def test_handover_keeps_execution_ids_and_revokes_previous_commander(self):
        self.initialize()
        self.claim()
        before = self.snapshot()
        ledger.handover(self.db, actor=COMMANDER, commander=WATCHER)
        after = self.snapshot()
        self.assertEqual(after["commander"], WATCHER)
        self.assertEqual(after["watcher"], COMMANDER)
        self.assertEqual(after["leases"], before["leases"])
        with self.assertRaises(ledger.LeaseError):
            self.release()
        self.release(actor=WATCHER)

    def test_absence_requires_operator_and_exact_readback_including_unknown(self):
        self.initialize()
        self.claim()
        self.claim("b", engine="orca", worktree=str(self.peer))
        ledger.mark_unknown(self.db, actor=COMMANDER, task_id="task_b")
        self.absent()
        snap = self.snapshot()
        self.assertEqual(snap["status"], "absent")
        ids = {"run_a", "run_b"}
        ver = snap["version"]
        for action in (
            lambda: self.claim("c", actor=WATCHER, worktree=str(self.other)),
            lambda: self.claim("c", actor=COMMANDER, worktree=str(self.other)),
            lambda: ledger.handover(self.db, actor=COMMANDER, commander=WATCHER),
            lambda: self.recover(ver, lambda: ids, actor=WATCHER),
            lambda: self.recover(ver - 1, lambda: ids),
            lambda: self.recover(ver, lambda: {"run_a"}),
            lambda: self.recover(ver, lambda: ids | {"run_x"}),
        ):
            with self.assertRaises(ledger.LeaseError):
                action()
            self.assertEqual(self.snapshot(), snap)
        self.recover(ver, lambda: ids)
        after = self.snapshot()
        self.assertEqual((after["commander"], after["watcher"], after["status"]),
                         (WATCHER, COMMANDER, "active"))
        self.assertEqual(after["leases"], snap["leases"])

    def test_two_recoveries_with_same_readback_cannot_both_succeed(self):
        self.initialize()
        self.claim()
        self.absent()
        snap = self.snapshot()
        def recover_once():
            self.recover(snap["version"], lambda: {"run_a"})

        results = race(recover_once, recover_once)
        self.assertCountEqual(results, [True, False])
        after = self.snapshot()
        self.assertEqual(after["commander"], WATCHER)
        self.assertEqual(after["leases"], snap["leases"])

    def test_empty_ledger_recovery_still_requires_successful_engine_readback(self):
        self.initialize()
        self.absent()
        before = self.snapshot()
        version = before["version"]

        def unavailable():
            raise OSError("fixture unavailable")

        for probe in (unavailable, lambda: None, lambda: {"run_unrecorded"}):
            with self.assertRaises(ledger.LeaseError):
                self.recover(version, probe)
            self.assertEqual(self.snapshot(), before)
        self.recover(version, set)
        self.assertEqual(self.snapshot()["commander"], WATCHER)

    def test_stale_recovery_readback_rejected_after_slot_cycles_back_to_absent(self):
        self.initialize()
        self.claim()
        self.absent()
        version = self.snapshot()["version"]

        def read_across_two_handovers():
            self.recover(version, lambda: {"run_a"})
            ledger.handover(self.db, actor=WATCHER, commander=COMMANDER)
            self.absent()
            return {"run_a"}

        with self.assertRaises(ledger.LeaseError):
            self.recover(version, read_across_two_handovers)
        after = self.snapshot()
        self.assertGreater(after["version"], version)
        self.assertEqual((after["commander"], after["status"]), (COMMANDER, "absent"))
        self.assertEqual(after["leases"][0]["execution_id"], "run_a")

    def test_stale_release_after_authority_cycles_preserves_lease(self):
        self.initialize()
        self.claim()
        version = self.snapshot()["version"]

        def read_across_two_handovers(execution_id):
            self.assertEqual(execution_id, "run_a")
            ledger.handover(self.db, actor=COMMANDER, commander=WATCHER)
            ledger.handover(self.db, actor=WATCHER, commander=COMMANDER)
            return "completed"

        with self.assertRaises(ledger.LeaseError):
            self.release(read_state=read_across_two_handovers)
        after = self.snapshot()
        self.assertGreater(after["version"], version)
        self.assertEqual(after["leases"][0]["state"], "active")

    def test_new_interpreter_reads_same_leases_and_authority(self):
        self.initialize()
        self.claim()
        ledger.mark_unknown(self.db, actor=COMMANDER, task_id="task_a")
        ledger.handover(self.db, actor=COMMANDER, commander=WATCHER)
        env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parent)}
        code = ("import json,sys,office_orca_lease as l; "
                "print(json.dumps(l.snapshot(sys.argv[1])))")
        result = subprocess.run([sys.executable, "-B", "-c", code, str(self.db)],
                                cwd=self.root, env=env, capture_output=True, text=True,
                                check=True, timeout=20)
        self.assertEqual(json.loads(result.stdout), self.snapshot())
        with closing(sqlite3.connect(self.db)) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone(), ("ok",))


if __name__ == "__main__":
    unittest.main()
