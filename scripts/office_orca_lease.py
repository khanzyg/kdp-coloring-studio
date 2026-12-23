"""Local coordination ledger. No dispatcher, HTTP handlers, timers or engine calls.

All mutation arguments (especially actor, repository identity and probe functions)
come from trusted bridge code. Never bind these APIs directly to request fields.
The read-only snapshot contains public opaque IDs only. A lease remains held
until the current commander records an observed terminal execution state.
"""
from __future__ import annotations

import hashlib
import os
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path


COMMANDERS = ("말랑이", "뭉치")
ENGINES = ("office", "orca")
TERMINAL = ("completed", "failed", "cancelled")
UUID = r"[A-Fa-f0-9]{8}-(?:[A-Fa-f0-9]{4}-){3}[A-Fa-f0-9]{12}"
TASK_ID = re.compile(r"(?:task_[a-zA-Z0-9][a-zA-Z0-9_-]{0,95}|" + UUID + r")")
EXECUTION_ID = re.compile(r"(?:(?:run|job)_[a-zA-Z0-9][a-zA-Z0-9_-]{0,95}|" + UUID + r")")
REPO_ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,95}")


class LeaseError(Exception):
    """Stable public-safe error without local paths or engine output."""


@contextmanager
def _transaction(db_path, *, write=False, create=False):
    mode = "rwc" if create else "rw" if write else "ro"
    connection = None
    try:
        uri = Path(db_path).absolute().as_uri() + "?mode=" + mode
        connection = sqlite3.connect(uri, uri=True, timeout=5, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield connection
        connection.commit()
    except sqlite3.IntegrityError:
        raise LeaseError("ledger_conflict") from None
    except (sqlite3.Error, OSError):
        raise LeaseError("ledger_unavailable") from None
    finally:
        if connection is not None:
            connection.close()  # rolls back any unfinished transaction


def init_db(db_path):
    """Initialize an empty dedicated ledger. Existing records are never reset."""
    with _transaction(db_path, write=True, create=True) as conn:
        if conn.execute("SELECT 1 FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'").fetchone():
            _slot(conn)
            conn.execute("SELECT task_id, engine, execution_id, state, repo_id, tree_key, common_key, git_common "
                         "FROM leases LIMIT 0")
            return
        conn.execute("""
            CREATE TABLE command_slot (
                id INTEGER PRIMARY KEY CHECK (id=1),
                commander TEXT CHECK (commander IN ('말랑이','뭉치')),
                status TEXT NOT NULL CHECK (status IN ('unassigned','active','absent')),
                version INTEGER NOT NULL CHECK (version >= 0),
                CHECK ((commander IS NULL) = (status='unassigned'))
            )""")
        conn.execute("INSERT INTO command_slot VALUES (1, NULL, 'unassigned', 0)")
        conn.execute("""
            CREATE TABLE leases (
                task_id TEXT PRIMARY KEY NOT NULL,
                engine TEXT NOT NULL CHECK (engine IN ('office','orca')),
                execution_id TEXT UNIQUE NOT NULL,
                repo_id TEXT NOT NULL,
                tree_key TEXT NOT NULL,
                common_key TEXT,
                git_common INTEGER NOT NULL CHECK (git_common IN (0,1)),
                state TEXT NOT NULL CHECK (state IN ('active','unknown','released'))
            )""")


def _slot(conn):
    row = conn.execute("SELECT commander,status,version FROM command_slot WHERE id=1").fetchone()
    if row is None:
        raise LeaseError("ledger_unavailable")
    return row


def _other(commander):
    return COMMANDERS[1] if commander == COMMANDERS[0] else COMMANDERS[0]


def _operator(actor):
    if actor != "operator":
        raise LeaseError("operator_required")


def _current(conn, actor):
    row = _slot(conn)
    if row["status"] != "active" or actor != row["commander"]:
        raise LeaseError("commander_required")
    return row


def dispatch_current(conn, actor):
    """공동 출동: 활성 슬롯이면 두 지휘자(말랑이·뭉치) 모두 오르카 출동 권한을 가진다."""
    row = _slot(conn)
    if row["status"] != "active" or actor not in COMMANDERS:
        raise LeaseError("commander_required")
    return row


def _version(row, expected_version):
    if type(expected_version) is not int or row["version"] != expected_version:
        raise LeaseError("version_changed")


def _transition(conn, commander, status):
    conn.execute("UPDATE command_slot SET commander=?, status=?, version=version+1 WHERE id=1",
                 (commander, status))


def _bump(conn):
    conn.execute("UPDATE command_slot SET version=version+1 WHERE id=1")


def _id(value, pattern):
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise LeaseError("invalid_id")
    # UUIDs compare by value. Provider-issued prefixed IDs remain case-sensitive.
    return value.lower() if re.fullmatch(UUID, value) else value


def snapshot(db_path):
    """One read transaction, including leases retained across commander changes."""
    with _transaction(db_path) as conn:
        row = _slot(conn)
        leases = []
        for lease in conn.execute("SELECT task_id,engine,execution_id,state FROM leases ORDER BY rowid"):
            _id(lease["task_id"], TASK_ID)
            _id(lease["execution_id"], EXECUTION_ID)
            if lease["engine"] not in ENGINES or lease["state"] not in ("active", "unknown", "released"):
                raise LeaseError("ledger_unavailable")
            leases.append(dict(lease))
        commander = row["commander"]
        if row["status"] not in ("unassigned", "active", "absent") or (
            (commander is None) != (row["status"] == "unassigned")
        ) or (commander is not None and commander not in COMMANDERS):
            raise LeaseError("ledger_unavailable")
        return {**dict(row), "watcher": _other(commander) if commander else None, "leases": leases}


def initialize_commander(db_path, *, actor, commander):
    _operator(actor)
    if commander not in COMMANDERS:
        raise LeaseError("invalid_commander")
    with _transaction(db_path, write=True) as conn:
        if _slot(conn)["status"] != "unassigned":
            raise LeaseError("already_assigned")
        _transition(conn, commander, "active")


def handover(db_path, *, actor, commander):
    with _transaction(db_path, write=True) as conn:
        _current(conn, actor)
        if commander != _other(actor):
            raise LeaseError("invalid_successor")
        _transition(conn, commander, "active")


def mark_absent(db_path, *, actor, commander, expected_version):
    _operator(actor)
    with _transaction(db_path, write=True) as conn:
        row = _current(conn, commander)
        _version(row, expected_version)
        _transition(conn, commander, "absent")


def _absent_execution_ids(conn, commander, expected_version):
    row = _slot(conn)
    _version(row, expected_version)
    if row["status"] != "absent" or commander != _other(row["commander"]):
        raise LeaseError("absence_required")
    return {lease[0] for lease in conn.execute("SELECT execution_id FROM leases WHERE state <> 'released'")}


def _probe(callback, *args):
    try:
        return callback(*args)
    except Exception:
        raise LeaseError("observation_unavailable") from None


def recover_commander(db_path, *, actor, commander, expected_version, read_active_ids):
    """The operator must freshly query all engines, including when no leases exist."""
    _operator(actor)
    with _transaction(db_path) as conn:
        stored = _absent_execution_ids(conn, commander, expected_version)
    observed = _probe(read_active_ids)
    if not isinstance(observed, (set, frozenset, list, tuple)):
        raise LeaseError("observation_unavailable")
    observed_ids = {_id(item, EXECUTION_ID) for item in observed}
    if len(observed_ids) != len(observed) or observed_ids != stored:
        raise LeaseError("execution_mismatch")
    with _transaction(db_path, write=True) as conn:
        if _absent_execution_ids(conn, commander, expected_version) != stored:
            raise LeaseError("execution_mismatch")
        _transition(conn, commander, "active")


def _path_key(path):
    canonical = os.path.normcase(str(path.resolve(strict=True)))
    # Windows realpath preserves an explicitly supplied extended-length prefix.
    if os.name == "nt" and canonical.startswith("\\\\?\\unc\\"):
        canonical = "\\\\" + canonical[8:]
    elif os.name == "nt" and re.match(r"^\\\\\?\\[a-z]:\\", canonical):
        canonical = canonical[4:]
    return hashlib.sha256(os.fsencode(canonical)).hexdigest()


def _git_pointer(path, prefix=b""):
    # Git writes a single filesystem path (relative to the pointer's parent or absolute).
    with path.open("rb") as stream:
        value = stream.read(131073).rstrip(b"\r\n")
    if len(value) > 131072 or not value.startswith(prefix) or not value[len(prefix):]:
        raise LeaseError("invalid_worktree")
    target = path.parent / os.fsdecode(value[len(prefix):])
    if not target.is_dir():
        raise LeaseError("invalid_worktree")
    return target.resolve(strict=True)


def _resource_keys(worktree):
    try:
        path = Path(worktree)
        if not path.is_absolute() or not path.is_dir():
            raise LeaseError("invalid_worktree")
        path = path.resolve(strict=True)
        for root in (path, *path.parents):
            git = root / ".git"
            try:
                git.lstat()
            except FileNotFoundError:
                continue
            admin = git if git.is_dir() else _git_pointer(git, b"gitdir: ")
            common = admin / "commondir"
            try:
                common.lstat()
            except FileNotFoundError:
                return _path_key(root), _path_key(admin)
            return _path_key(root), _path_key(_git_pointer(common))
        # Provisioned standalone directories have only the caller's repository ID.
        return _path_key(path), None
    except (TypeError, OSError, RuntimeError, ValueError):
        raise LeaseError("invalid_worktree") from None


def claim_lease(db_path, *, actor, task_id, engine, execution_id, repo_id, worktree, git_common=False):
    """Reserve bookkeeping IDs and scope only. Released task/execution IDs stay spent."""
    with _transaction(db_path, write=True) as conn:
        reserve(conn, actor=actor, task_id=task_id, engine=engine, execution_id=execution_id,
                repo_id=repo_id, worktree=worktree, git_common=git_common)


def reserve(conn, *, actor, task_id, engine, execution_id, repo_id, worktree, git_common=False, joint=False):
    """Use the caller's write transaction to reserve scope together with its intent."""
    (dispatch_current if joint else _current)(conn, actor)
    task_id = _id(task_id, TASK_ID)
    execution_id = _id(execution_id, EXECUTION_ID)
    repo_id = _id(repo_id, REPO_ID).casefold()
    if engine not in ENGINES or type(git_common) is not bool:
        raise LeaseError("invalid_scope")
    tree_key, common_key = _resource_keys(worktree)
    busy = conn.execute("""
        SELECT 1 FROM leases WHERE state <> 'released'
        AND (tree_key = ? OR ((repo_id = ? OR common_key = ?) AND (git_common = 1 OR ? = 1)))
        LIMIT 1
        """, (tree_key, repo_id, common_key, git_common)).fetchone()
    if busy:
        raise LeaseError("resource_busy")
    conn.execute("""
        INSERT INTO leases(task_id,engine,execution_id,repo_id,tree_key,common_key,git_common,state)
        VALUES (?,?,?,?,?,?,?,'active')
        """, (task_id, engine, execution_id, repo_id, tree_key, common_key, git_common))
    _bump(conn)


def mark_unknown(db_path, *, actor, task_id):
    with _transaction(db_path, write=True) as conn:
        _current(conn, actor)
        changed = conn.execute("UPDATE leases SET state='unknown' WHERE task_id=? AND state='active'",
                               (_id(task_id, TASK_ID),))
        if changed.rowcount != 1:
            raise LeaseError("active_lease_required")
        _bump(conn)


def release_lease(db_path, *, actor, task_id, execution_id, read_state):
    """Record verified termination. No force release, expiry or engine cancellation."""
    with _transaction(db_path) as conn:
        version = _current(conn, actor)["version"]
        ids = (_id(task_id, TASK_ID), _id(execution_id, EXECUTION_ID))
        where = "WHERE task_id=? AND execution_id=? AND state <> 'released'"
        if not conn.execute("SELECT 1 FROM leases " + where, ids).fetchone():
            raise LeaseError("lease_mismatch")
    if _probe(read_state, ids[1]) not in TERMINAL:
        raise LeaseError("terminal_evidence_required")
    with _transaction(db_path, write=True) as conn:
        _version(_current(conn, actor), version)
        if conn.execute("UPDATE leases SET state='released' " + where, ids).rowcount != 1:
            raise LeaseError("lease_mismatch")
        _bump(conn)
