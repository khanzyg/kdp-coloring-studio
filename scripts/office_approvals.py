"""Local approval ledger. All inputs except display fields come from trusted bridge code.

This module stores decisions and receipts. Engine clients remain in the dispatch layer.
The public ledger exposes digests and receipts only. A private pending queue holds
server-validated resume data until a decision, expiry cleanup or execution claim.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
import time
import uuid

from chef.redact import mask_payload
from contextlib import contextmanager, nullcontext
from datetime import datetime, timezone
from pathlib import Path


class ApprovalError(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


@contextmanager
def _db(path, *, write=False, create=False):
    mode = "rwc" if create else "rw" if write else "ro"
    conn = None
    try:
        conn = sqlite3.connect(Path(path).absolute().as_uri() + "?mode=" + mode,
                               uri=True, isolation_level=None, timeout=8)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield conn
        conn.commit()
    except sqlite3.Error:
        raise ApprovalError("ledger_unavailable") from None
    finally:
        if conn is not None:
            conn.close()


def init_db(path):
    with _db(path, write=True, create=True) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS approval_requests (
            id TEXT PRIMARY KEY, mode TEXT NOT NULL, caller TEXT NOT NULL,
            summary TEXT NOT NULL, scope TEXT NOT NULL, target TEXT NOT NULL,
            dispatch_id TEXT NOT NULL, task_id TEXT NOT NULL, run_id TEXT NOT NULL,
            approval_id TEXT NOT NULL, bridge_id TEXT NOT NULL, digest TEXT NOT NULL,
            status TEXT NOT NULL, created_at REAL NOT NULL, expires_at REAL NOT NULL,
            decided_at REAL, decided_by TEXT, reason TEXT, execution_status TEXT NOT NULL,
            receipt TEXT, cancellation_reason TEXT, UNIQUE(mode, dispatch_id, digest))""")
        db.execute("""CREATE TABLE IF NOT EXISTS approval_events (
            id TEXT PRIMARY KEY, request_id TEXT NOT NULL REFERENCES approval_requests(id),
            kind TEXT NOT NULL, created_at REAL NOT NULL, UNIQUE(request_id, kind))""")
        db.execute("""CREATE TABLE IF NOT EXISTS phone_decisions (
            key TEXT PRIMARY KEY, request_id TEXT NOT NULL UNIQUE REFERENCES approval_requests(id),
            decision TEXT NOT NULL)""")
        db.execute("""CREATE TABLE IF NOT EXISTS pending_exec (
            request_id TEXT PRIMARY KEY REFERENCES approval_requests(id), payload TEXT NOT NULL)""")



def _label(value, limit):
    if (not isinstance(value, str) or not value.strip() or len(value) > limit
            or any(not c.isprintable() for c in value)):
        raise ApprovalError("invalid_field")
    return value


def _id(value, required=False):
    if value == "" and not required:
        return ""
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", value):
        raise ApprovalError("invalid_id")
    return value


def _epoch(value):
    if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value < 253402300799:
        raise ApprovalError("invalid_time")
    return value


def _iso(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat() if epoch is not None else None


def _fingerprint(fields, content):
    try:
        raw = json.dumps([fields, content], ensure_ascii=True, allow_nan=False,
                         sort_keys=True, separators=(",", ":")).encode()
    except (TypeError, ValueError, RecursionError):
        raise ApprovalError("invalid_content") from None
    return hashlib.sha256(raw).hexdigest()


def _event(db, rid, kind, now, *, schema="main"):
    db.execute(f"INSERT INTO {schema}.approval_events VALUES (?,?,?,?)",
               ("evt_" + uuid.uuid4().hex, rid, kind, now))


def _get(db, rid, *, schema="main"):
    row = db.execute(f"SELECT * FROM {schema}.approval_requests WHERE id=?", (rid,)).fetchone()
    if row is None:
        raise ApprovalError("unknown_request")
    return row


def _expired(row, now):
    return (row["status"] in ("pending", "approved") and row["execution_status"] == "unused"
            and now >= row["expires_at"])


def _view(row, now):
    result = dict(row)
    result.pop("digest")
    if _expired(row, now):
        result["status"] = "expired"
    for key in ("created_at", "expires_at", "decided_at"):
        result[key] = _iso(result[key])
    return result


def _fields(mode, caller, summary, scope, target, dispatch_id, task_id, run_id, approval_id, bridge_id):
    if mode not in ("bridge", "orca"):
        raise ApprovalError("invalid_mode")
    return (mode, _label(caller, 40), _label(summary, 240), _label(scope, 240), _label(target, 240),
            _id(dispatch_id, True), _id(task_id, mode == "orca"), _id(run_id, mode == "orca"),
            _id(approval_id, mode == "orca"), _id(bridge_id))


def register_request(path, *, mode, caller, summary, scope, target, dispatch_id, task_id="",
                     run_id="", approval_id="", bridge_id="", ttl_seconds=900, content=None,
                     created_at=None, expires_at=None, pending_exec=None):
    fields = _fields(mode, caller, summary, scope, target, dispatch_id, task_id, run_id, approval_id, bridge_id)
    digest = _fingerprint(fields, content)
    with _db(path, write=True) as db:
        now = time.time()
        start = _epoch(now if created_at is None else created_at)
        end = _epoch(start + _epoch(ttl_seconds) if expires_at is None else expires_at)
        db.execute("""DELETE FROM pending_exec WHERE request_id IN (SELECT id FROM approval_requests
                      WHERE expires_at <= ? OR status IN ('denied','cancelled') OR execution_status <> 'unused')""", (now,))
        if start > now or end <= start:
            raise ApprovalError("invalid_time")
        same = db.execute("""SELECT * FROM approval_requests WHERE mode=? AND dispatch_id=? AND digest=?""",
                          (mode, dispatch_id, digest)).fetchone()
        if same:
            if expires_at is not None and same["expires_at"] != end:
                raise ApprovalError("expiry_conflict")
            if pending_exec and same["status"] == "pending" and not _expired(same, now):
                db.execute("INSERT OR IGNORE INTO pending_exec VALUES (?,?)",
                           (same["id"], json.dumps(pending_exec)))
            return _view(same, now)
        # A remote approval has exactly one delivery owner, even after a crash.
        if mode == "orca" and db.execute(
            "SELECT 1 FROM approval_requests WHERE mode='orca' AND approval_id=? AND dispatch_id<>?",
            (approval_id, dispatch_id)).fetchone():
            raise ApprovalError("approval_conflict")
        old = db.execute("""SELECT * FROM approval_requests WHERE mode=? AND dispatch_id=?
                          AND (mode<>'orca' OR approval_id=?) ORDER BY rowid DESC LIMIT 1""",
                         (mode, dispatch_id, approval_id)).fetchone()
        if old:
            if old["execution_status"] != "unused":
                raise ApprovalError("already_claimed")
            if old["status"] in ("pending", "approved") and not _expired(old, now):
                db.execute("UPDATE approval_requests SET status='cancelled', cancellation_reason=? WHERE id=?",
                           ("scope_changed", old["id"]))
                _event(db, old["id"], "cancelled", now)
        rid = "apr_" + uuid.uuid4().hex
        db.execute("""INSERT INTO approval_requests(id,mode,caller,summary,scope,target,dispatch_id,task_id,
                    run_id,approval_id,bridge_id,digest,status,created_at,expires_at,execution_status)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?,'pending',?,?,'unused')""", (rid, fields[0], *[mask_payload(v) for v in fields[1:5]], *fields[5:], digest, start, end))
        if pending_exec is not None:
            db.execute("INSERT INTO pending_exec VALUES (?,?)", (rid, json.dumps(pending_exec)))
        _event(db, rid, "requested", now)
        return _view(_get(db, rid), now)


def find_dispatch(path, mode, dispatch_id):
    """Return the latest version of a request through a read-only connection."""
    if path is None:
        raise ApprovalError("ledger_unavailable")
    with _db(path) as db:
        row = db.execute("SELECT * FROM approval_requests WHERE mode=? AND dispatch_id=? ORDER BY rowid DESC LIMIT 1",
                         (mode, dispatch_id)).fetchone()
        return _view(row, time.time()) if row else None


def snapshot(path):
    with _db(path) as db:
        now = time.time()
        items = [_view(r, now) for r in db.execute("SELECT * FROM approval_requests ORDER BY rowid DESC")]
        events = [dict(r, created_at=_iso(r["created_at"]))
                  for r in db.execute("SELECT * FROM approval_events ORDER BY rowid")]
        return dict(items=items, events=events, synced_at=_iso(now), can_decide=False)


def decide(path, request_id, decision, *, principal, verifier=None, reason=""):
    """verifier is supplied by authenticated server code and never by a request body."""
    if principal != "yongmin" or verifier is None or verifier(principal) is not True:
        raise ApprovalError("forbidden")
    statuses = {"approve": "approved", "deny": "denied"}
    if decision not in statuses:
        raise ApprovalError("invalid_decision")
    if reason != "":
        _label(reason, 240)
    status = statuses[decision]
    with _db(path, write=True) as db:
        now = time.time()
        row = _get(db, request_id)
        if row["caller"].casefold() in ("yongmin", "용민"):
            raise ApprovalError("self_approval")
        if _expired(row, now):
            raise ApprovalError("expired")
        if row["status"] in ("approved", "denied"):
            return _view(row, now)
        if row["status"] != "pending":
            raise ApprovalError("already_decided")
        db.execute("UPDATE approval_requests SET status=?, decided_at=?,decided_by=?,reason=? WHERE id=?",
                   (status, now, principal, mask_payload(reason), request_id))
        _event(db, request_id, status, now)
        return _view(_get(db, request_id), now)


def decide_phone(path, request_id, decision, key):
    """Record an authenticated phone decision and reserve its original /exec once."""
    if decision not in ("approve", "deny"):
        raise ApprovalError("invalid_decision")
    _id(key, True)
    with _db(path, write=True) as db:
        now = time.time()
        row = _get(db, request_id)
        if row["mode"] != "bridge" or row["caller"].casefold() in ("yongmin", "용민"):
            raise ApprovalError("forbidden")
        record = db.execute("SELECT payload FROM pending_exec WHERE request_id=?", (request_id,)).fetchone()
        plan = json.loads(record[0]) if record else None
        orca = row["dispatch_id"].startswith("orca:")
        previous = db.execute("SELECT * FROM phone_decisions WHERE key=? OR request_id=?",
                              (key, request_id)).fetchall()
        if previous:
            if len(previous) != 1 or tuple(previous[0]) != (key, request_id, decision):
                raise ApprovalError("idempotency_conflict")
            if orca and decision == "approve" and row["execution_status"] == "unused":
                if now >= row["expires_at"]:
                    raise ApprovalError("approval_expired")
                return _view(row, now), plan
            return _view(row, now), None
        if now >= row["expires_at"]:
            raise ApprovalError("approval_expired")
        if row["status"] != "pending":
            raise ApprovalError("already_decided")
        status = "approved" if decision == "approve" else "denied"
        if orca and decision == "approve" and not plan:
            raise ApprovalError("resume_input_missing")
        db.execute("INSERT INTO phone_decisions VALUES (?,?,?)", (key, request_id, decision))
        db.execute("UPDATE approval_requests SET status=?,decided_at=?,decided_by='yongmin' WHERE id=?",
                   (status, now, request_id))
        _event(db, request_id, status, now)
        if orca and decision == "approve":
            # ORCA reserves the lease and consumes this plan in one transaction.
            return _view(_get(db, request_id), now), plan
        db.execute("DELETE FROM pending_exec WHERE request_id=?", (request_id,))
        if plan and decision == "approve":
            _claim(db, row, now)
        else:
            plan = None
        return _view(_get(db, request_id), now), plan


def read_request(path, request_id):
    with _db(path) as db:
        return _view(_get(db, request_id), time.time())


def cancel(path, request_id, *, reason="cancelled"):
    """Trusted dispatch lifecycle hook. Never expose directly as a public endpoint."""
    _label(reason, 240)
    with _db(path, write=True) as db:
        now = time.time()
        row = _get(db, request_id)
        if _expired(row, now) or row["status"] == "cancelled":
            return _view(row, now)
        if row["execution_status"] != "unused" or row["status"] not in ("pending", "approved"):
            raise ApprovalError("already_final")
        db.execute("UPDATE approval_requests SET status='cancelled',cancellation_reason=? WHERE id=?", (mask_payload(reason), request_id))
        _event(db, request_id, "cancelled", now)
        return _view(_get(db, request_id), now)


def _claim(db, row, now, *, schema="main"):
    if _expired(row, now):
        raise ApprovalError("expired")
    if row["execution_status"] != "unused":
        raise ApprovalError("already_claimed")
    db.execute(f"UPDATE {schema}.approval_requests SET execution_status='claimed' WHERE id=?", (row["id"],))
    _event(db, row["id"], "claimed", now, schema=schema)


def _attach_approval_ledger(connection, path):
    """Use SQLite's multi-file rollback journal for the lease and the approval claim."""
    if not connection.in_transaction:
        raise ApprovalError("ledger_unavailable")
    connection.execute("ATTACH DATABASE ? AS approval_ledger", (Path(path).absolute().as_uri() + "?mode=rw",))
    for schema in ("main", "approval_ledger"):
        journal = connection.execute(f"PRAGMA {schema}.journal_mode").fetchone()[0]
        synchronous = connection.execute(f"PRAGMA {schema}.synchronous").fetchone()[0]
        if journal not in ("delete", "truncate", "persist") or synchronous < 2:
            raise ApprovalError("ledger_unavailable")


def claim_bridge(path, request_id, *, content, scope, target, summary, caller, dispatch_id,
                 task_id="", run_id="", approval_id="", bridge_id="", lease_connection=None):
    fields = _fields("bridge", caller, summary, scope, target, dispatch_id, task_id, run_id, approval_id, bridge_id)
    digest = _fingerprint(fields, content)
    with (_db(path, write=True) if lease_connection is None else nullcontext(lease_connection)) as db:
        schema = "main"
        if lease_connection is not None:
            _attach_approval_ledger(db, path)
            schema = "approval_ledger"
        now = time.time()
        row = _get(db, request_id, schema=schema)
        if row["status"] != "approved" or row["digest"] != digest:
            raise ApprovalError("approval_mismatch")
        _claim(db, row, now, schema=schema)
        db.execute(f"DELETE FROM {schema}.pending_exec WHERE request_id=?", (request_id,))
        return _view(_get(db, request_id, schema=schema), now)


def _finish(db, row, result):
    now = time.time()
    status = "failed" if result.startswith("rejected:") else "completed"
    if row["execution_status"] == status and row["receipt"] == result:
        return _view(row, now)
    if row["execution_status"] != "claimed":
        raise ApprovalError("receipt_conflict")
    db.execute("UPDATE approval_requests SET execution_status=?,receipt=? WHERE id=?", (status, result, row["id"]))
    _event(db, row["id"], "receipt", now)
    return _view(_get(db, row["id"]), now)


def finish_bridge(path, request_id, *, result):
    # JobStore issues exactly these two ID forms. Redacting the stable 32-hex
    # form would make acknowledgement recovery impossible on a replay.
    result = _label(result, 240)
    if not re.fullmatch(r"accepted:job_(?:[0-9a-f]{12}|[0-9a-f]{32})", result):
        result = mask_payload(result)
    with _db(path, write=True) as db:
        row = _get(db, request_id)
        if row["mode"] != "bridge":
            raise ApprovalError("approval_mismatch")
        return _finish(db, row, result)

class MockOrca:
    """In-memory worker, task and approval fixtures. This adapter has no I/O methods."""
    def __init__(self, *, workers, tasks, approvals):
        self.workers = workers
        self.tasks = tasks
        self.approvals = approvals
        self.calls = []
        self.receipts = {}
        self.argv = []

    def resolve(self, row):
        worker = self.workers.get(row["dispatch_id"], {})
        task_id = worker.get("taskId")
        task = self.tasks.get(task_id, {})
        run_id = task.get("runId")
        approval = self.approvals.get(row["approval_id"], {})
        if (not task_id or task_id != row["task_id"] or run_id != row["run_id"]
                or approval.get("taskId") != task_id or approval.get("runId") != run_id
                or worker.get("approvalId") != row["approval_id"]
                or worker.get("runId", run_id) != run_id):
            raise ApprovalError("orca_identity_mismatch")
        fields = _fields("orca", approval.get("caller"), approval.get("summary"), approval.get("scope"),
                         approval.get("target"), row["dispatch_id"], task_id, run_id, row["approval_id"],
                         row["bridge_id"])
        if _fingerprint(fields, approval.get("content")) != row["digest"]:
            raise ApprovalError("orca_approval_mismatch")
        return approval

    def apply(self, *, run_id, task_id, approval_id, dispatch_id, decision, reason):
        # Structured values only. This function cannot construct or execute a command.
        args = dict(run_id=run_id, task_id=task_id, approval_id=approval_id, decision=decision)
        self.calls.append(args)
        self.argv.append(("orca", "orchestration", decision, "--dispatch", dispatch_id, "--prompt", approval_id, "--reason", reason))
        self.receipts[approval_id] = {"approvalId": approval_id, "dispatchId": dispatch_id, "decision": decision}
        self.approvals[approval_id]["status"] = "approved" if decision == "approve" else "denied"


def _matches_receipt(adapter, row):
    expected = {"approvalId": row["approval_id"], "dispatchId": row["dispatch_id"],
                "decision": "approve" if row["status"] == "approved" else "deny"}
    return adapter.receipts.get(row["approval_id"]) == expected


def simulate_orca(path, request_id, adapter, *, lose_reply=False):
    """Persist the claim before a mock send. Retries observe, and never resend."""
    if type(adapter) is not MockOrca:
        raise ApprovalError("mock_required")
    with _db(path, write=True) as db:
        row = _get(db, request_id)
        if row["mode"] != "orca" or row["status"] not in ("approved", "denied"):
            raise ApprovalError("approval_mismatch")
        remote = adapter.resolve(row)
        if row["execution_status"] != "unused":
            if remote.get("status") != row["status"] or not _matches_receipt(adapter, row):
                raise ApprovalError("receipt_unconfirmed")
            return _finish(db, row, "mock_" + row["status"])
        if remote.get("status") != "pending" or row["expires_at"] <= time.time():
            raise ApprovalError("orca_not_pending")
        _claim(db, row, time.time())
    adapter.apply(run_id=row["run_id"], task_id=row["task_id"], approval_id=row["approval_id"],
                  dispatch_id=row["dispatch_id"], reason=row["reason"] or "",
                  decision="approve" if row["status"] == "approved" else "deny")
    if lose_reply:
        raise ApprovalError("receipt_unconfirmed")
    with _db(path, write=True) as db:
        current = _get(db, request_id)
        if adapter.resolve(current).get("status") != current["status"] or not _matches_receipt(adapter, current):
            raise ApprovalError("receipt_unconfirmed")
        return _finish(db, current, "mock_" + current["status"])

def register_mock_orca(path, adapter, *, dispatch_id, expected_run_id="", bridge_id="", ttl_seconds=900):
    """Resolve the run via worker.taskId before persisting the proposed action."""
    if type(adapter) is not MockOrca:
        raise ApprovalError("mock_required")
    dispatch_id = _id(dispatch_id, True)
    worker = adapter.workers.get(dispatch_id, {})
    task_id = _id(worker.get("taskId"), True)
    approval_id = _id(worker.get("approvalId"), True)
    run_id = _id(adapter.tasks.get(task_id, {}).get("runId"), True)
    approval = adapter.approvals.get(approval_id, {})
    if (expected_run_id and expected_run_id != run_id or worker.get("runId", run_id) != run_id
            or approval.get("runId") != run_id or approval.get("taskId") != task_id):
        raise ApprovalError("orca_identity_mismatch")
    if approval.get("status") != "pending":
        raise ApprovalError("orca_not_pending")
    return register_request(path, mode="orca", caller=approval.get("caller"), summary=approval.get("summary"),
                            scope=approval.get("scope"), target=approval.get("target"), dispatch_id=dispatch_id,
                            task_id=task_id, run_id=run_id, approval_id=approval_id, bridge_id=bridge_id,
                            ttl_seconds=ttl_seconds, content=approval.get("content"))

def register_orca(path, request, lookup_task, *, caller, summary, scope, target, content=None,
                  expected_run_id="", bridge_id="", ttl_seconds=900):
    """Ingest one trusted worker notification using an injected read-only task lookup."""
    if not isinstance(request, dict) or not isinstance(request.get("worker"), dict):
        raise ApprovalError("invalid_worker")
    worker = request["worker"]
    task_id = _id(worker.get("taskId"), True)
    task = lookup_task(task_id)
    if not isinstance(task, dict) or task.get("taskId", task.get("id")) != task_id:
        raise ApprovalError("orca_identity_mismatch")
    run_id = _id(task.get("runId"), True)
    if any(value != run_id for value in (worker.get("runId", run_id), request.get("runId", run_id),
                                        expected_run_id or run_id)):
        raise ApprovalError("orca_identity_mismatch")
    return register_request(path, mode="orca", caller=caller, summary=summary, scope=scope, target=target,
                            dispatch_id=worker.get("dispatchId"), run_id=run_id, task_id=task_id,
                            approval_id=request.get("approvalId"), content=content,
                            bridge_id=bridge_id, ttl_seconds=ttl_seconds)

def claim_remote_decision(path, request_id, *, run_id, task_id, dispatch_id, prompt_id):
    """Claim a verified local human decision once, after the caller checked the remote prompt."""
    with _db(path, write=True) as db:
        row = _get(db, request_id)
        if (row["mode"] != "orca" or row["status"] not in ("approved", "denied") or row["decided_by"] != "yongmin"
                or row["caller"].casefold() in ("yongmin", "용민")
                or (row["run_id"], row["task_id"], row["dispatch_id"], row["approval_id"])
                != (run_id, task_id, dispatch_id, prompt_id)):
            raise ApprovalError("approval_mismatch")
        latest = db.execute("""SELECT id FROM approval_requests WHERE mode='orca' AND dispatch_id=? AND approval_id=?
                            ORDER BY rowid DESC LIMIT 1""", (dispatch_id, prompt_id)).fetchone()
        if latest[0] != request_id:
            raise ApprovalError("approval_mismatch")
        if time.time() >= row["expires_at"]:
            raise ApprovalError("approval_expired")
        _claim(db, row, time.time())


def remote_decision(path, request_id):
    with _db(path) as db:
        row = _get(db, request_id)
        if row["mode"] != "orca":
            raise ApprovalError("approval_mismatch")
        return _view(row, time.time())


def confirm_remote_decision(path, request_id):
    with _db(path, write=True) as db:
        row = _get(db, request_id)
        if row["mode"] != "orca" or row["status"] not in ("approved", "denied"):
            raise ApprovalError("approval_mismatch")
        return _finish(db, row, "orca_" + row["status"])


def check_dispatch_authority(path, request_id):
    """Each new creation step still requires a live, claimed human decision."""
    with _db(path) as db:
        row = _get(db, request_id)
        if (row["mode"] != "bridge" or row["status"] != "approved" or row["decided_by"] != "yongmin"
                or row["execution_status"] != "claimed"):
            raise ApprovalError("approval_mismatch")
        if time.time() >= row["expires_at"]:
            raise ApprovalError("approval_expired")

def finish_dispatch(path, request_id, run_id):
    """Close the preflight approval after the execution ledger has a worker identity."""
    _id(run_id, True)
    with _db(path, write=True) as db:
        row = _get(db, request_id)
        if row["mode"] != "bridge" or not row["dispatch_id"].startswith("orca:"):
            raise ApprovalError("approval_mismatch")
        return _finish(db, row, "accepted:" + run_id)
