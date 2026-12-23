"""Durable, single-project dispatch. Only an authenticated POST may issue a mutation."""
from __future__ import annotations

import hashlib
import json
import re
import uuid
from functools import wraps
from pathlib import Path

import office_approvals as approval
import office_orca_cli as cli
import office_orca_lease as leases

ROOT = Path(__file__).resolve().parents[1]
CALLERS = {"muse": "말랑이", "mungchi": "뭉치"}
SAFE_TITLE = "Orca read check"
LEGACY_READ_INSTRUCTION = "Reply exactly ORCA_READ_OK. Do not use tools or change files."
SAFE_INSTRUCTION = (
    "Perform this read check without reading or modifying files or running project tools. "
    "From your own assigned worker session, run only the worker_done command in your Orca "
    "dispatch brief with outcome succeeded and body ORCA_READ_OK. Reply exactly ORCA_READ_OK."
)
APPROVED_READ_INSTRUCTION = "ORCA_READ_OK 한 줄만 반환해줘. 파일 수정, 명령 실행, 다른 작업은 하지 마."
START = {"reserved": "run-create", "run_created": "task-create", "task_created": "worker-start"}
NEXT = {"run-create": ("run_id", "run_created"), "task-create": ("orca_task_id", "task_created"),
        "worker-start": ("dispatch_id", "running")}
END = {"completed", "failed", "cancelled"}
WORKER_END = END | {"done", "succeeded", "canceled", "stopped"}
TASK_END = END | {"done", "succeeded", "canceled"}
INACTIVE_WORKER = WORKER_END | {"released", "idle", "ready"}
CLOSED_RESOURCE = {"closed", "stopped", "released"}


class DispatchError(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def public(method):
    @wraps(method)
    def call(*args, **kwargs):
        try:
            return method(*args, **kwargs)
        except (leases.LeaseError, approval.ApprovalError) as error:
            raise DispatchError(str(error)) from None
    return call


def actor(caller):
    if not isinstance(caller, str) or caller not in CALLERS:
        raise DispatchError("commander_required")
    return CALLERS[caller]


def validate(body):
    if not isinstance(body, dict) or set(body) != {"task_id", "agent", "title", "instruction", "scope"}:
        raise DispatchError("invalid_request")
    if not all(isinstance(v, str) for v in body.values()):
        raise DispatchError("invalid_request")
    if not re.fullmatch(r"task_[A-Za-z0-9][A-Za-z0-9_-]{0,95}", body["task_id"]):
        raise DispatchError("invalid_request")
    if body["scope"] != "project" or body["agent"] not in ("codex", "claude", "gemini", "grok"):
        raise DispatchError("invalid_request")
    if not 0 < len(body["title"]) <= 160 or not body["title"].isprintable() or not body["title"].strip():
        raise DispatchError("invalid_request")
    if body["title"].lstrip().startswith("-") or body["instruction"].lstrip().startswith("-"):
        raise DispatchError("invalid_request")
    if not body["instruction"].strip() or len(body["instruction"]) > 8000 or any(
            not c.isprintable() and c not in "\n\r\t" for c in body["instruction"]):
        raise DispatchError("invalid_request")


def schema(c):
    c.execute("""CREATE TABLE IF NOT EXISTS orca_dispatch (
      task_id TEXT PRIMARY KEY REFERENCES leases(task_id), digest TEXT NOT NULL, agent TEXT NOT NULL,
      caller TEXT NOT NULL, commander TEXT NOT NULL, safe INTEGER NOT NULL, request_id TEXT, marker TEXT UNIQUE NOT NULL, state TEXT NOT NULL,
      run_id TEXT UNIQUE, orca_task_id TEXT UNIQUE, dispatch_id TEXT UNIQUE,
      operation TEXT, ticket TEXT, remote_request TEXT, stopping INTEGER NOT NULL DEFAULT 0,
      stop_sent INTEGER NOT NULL DEFAULT 0, update_sent INTEGER NOT NULL DEFAULT 0,
      worker_status TEXT, terminal_state TEXT, task_status TEXT, result TEXT)""")


def get(c, task):
    return c.execute("SELECT * FROM orca_dispatch WHERE task_id=?", (task,)).fetchone()


def view(row):
    fields = ("task_id", "run_id", "orca_task_id", "agent", "caller", "commander", "dispatch_id", "worker_status",
              "terminal_state", "task_status", "result", "request_id")
    state = row["state"]
    if state not in END and row["stopping"]:
        state = "stopping"
    return {**{k: row[k] for k in fields}, "ok": True, "state": state,
            "residual_possible": state not in END}


def digest_of(body):
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=True).encode()).hexdigest()


def reserve(db, approvals, caller, body, approved_id=None):
    task = body["task_id"]
    digest = digest_of(body)
    safe = (body["agent"] == "codex" and body["title"] == SAFE_TITLE and
            body["instruction"] in (LEGACY_READ_INSTRUCTION, SAFE_INSTRUCTION))
    with leases._transaction(db, write=True) as c:
        leases.dispatch_current(c, actor(caller))
        schema(c)
        previous = get(c, task)
        if previous:
            if previous["digest"] != digest or previous["caller"] != caller:
                raise DispatchError("task_conflict")
            if approved_id and approved_id != previous["request_id"]:
                raise DispatchError("approval_mismatch")
            return None
        request_id = None
        if safe and approved_id:
            raise DispatchError("approval_mismatch")
        if not safe:
            fields = dict(caller=caller, summary=body["title"], target=body["agent"], scope="project",
                          task_id=task, dispatch_id="orca:" + task, content=body)
            if approved_id:
                record = approval.read_request(approvals, approved_id)
                if record["status"] != "approved":
                    raise DispatchError("approval_" + record["status"])
            else:
                record = approval.register_request(approvals, mode="bridge", **fields,
                    pending_exec={"kind": "orca", "body": body})
            request_id = record["id"]
            if record["status"] == "pending":
                return dict(ok=False, state="approval_required", task_id=task, request_id=request_id)
            if record["status"] != "approved":
                raise DispatchError("approval_" + record["status"])
        if cli.readiness().get("enabled") is not True:
            raise DispatchError("orca_unavailable")
        marker = "office-" + uuid.uuid4().hex
        leases.reserve(c, actor=actor(caller), task_id=task, engine="orca", execution_id="run_" + marker,
                       repo_id=ROOT.name, worktree=ROOT, git_common=True, joint=True)
        if request_id:
            approval.claim_bridge(approvals, request_id, lease_connection=c, **fields)
        c.execute("""INSERT INTO orca_dispatch(task_id,digest,agent,caller,commander,safe,request_id,marker,state)
                     VALUES(?,?,?,?,?,?,?,?,'reserved')""", (task, digest, body["agent"], caller, actor(caller), safe, request_id, marker))


def valid_id(value, kind):
    if kind == "dispatch" and isinstance(value, str) and re.fullmatch(r"ctx_[0-9a-fA-F]{12}", value):
        return True
    return isinstance(value, str) and bool(re.fullmatch(
        "(?:" + leases.UUID + "|" + kind + "_[a-zA-Z0-9][a-zA-Z0-9_-]{0,95})", value))


def accept(c, row, response):
    """Only the owner of a persisted command intent can attach its receipt."""
    op = row["operation"]
    remote = response.get("request_id")
    if isinstance(remote, str) and re.fullmatch(leases.UUID, remote):
        c.execute("UPDATE orca_dispatch SET remote_request=? WHERE task_id=?", (remote, row["task_id"]))
    if response.get("status") == "applied" and (op in NEXT or op in ("worker-stop", "task-update")):
        for field, key in (("run_id", "run_id"), ("task_id", "orca_task_id"), ("dispatch_id", "dispatch_id")):
            if row[key] and response.get(field) not in (None, row[key]):
                break
        else:
            if op in NEXT:
                name, state = NEXT[op]
                remote_key = "task_id" if name == "orca_task_id" else name
                value = response.get(remote_key)
                if valid_id(value, remote_key.removesuffix("_id")):
                    if op == "run-create":
                        c.execute("UPDATE leases SET execution_id=? WHERE task_id=?", (value, row["task_id"]))
                        leases._bump(c)
                    c.execute(f"UPDATE orca_dispatch SET {name}=?,state=?,operation=NULL,ticket=NULL,"
                              "remote_request=NULL WHERE task_id=?", (value, state, row["task_id"]))
                    c.execute("UPDATE leases SET state='active' WHERE task_id=?", (row["task_id"],))
                    return True
            else:
                field = "stop_sent" if op == "worker-stop" else "update_sent"
                state = "finishing" if row["state"] == "finishing" else "stopping"
                c.execute(f"UPDATE orca_dispatch SET {field}=1,state=?,operation=NULL,ticket=NULL,"
                          "remote_request=NULL WHERE task_id=?", (state, row["task_id"]))
                return True
    state = "finishing" if row["state"] == "finishing" else "unknown"
    c.execute("UPDATE orca_dispatch SET state=? WHERE task_id=?", (state, row["task_id"]))
    c.execute("UPDATE leases SET state='unknown' WHERE task_id=?", (row["task_id"],))
    return False


def command_fields(row, op, body):
    if op == "run-create":
        return dict(objective=row["marker"])
    if op == "task-create":
        return dict(run_id=row["run_id"], title=body["title"], spec=body["instruction"])
    if op == "worker-start":
        return dict(run_id=row["run_id"], task_id=row["orca_task_id"], agent=row["agent"])
    if op == "worker-stop":
        return dict(dispatch_id=row["dispatch_id"])
    return dict(run_id=row["run_id"], task_id=row["orca_task_id"])


def advance(db, approvals, caller, task, body=None):
    for _ in range(4):
        with leases._transaction(db, write=True) as c:
            leases.dispatch_current(c, actor(caller))
            row = get(c, task)
            if not row:
                raise DispatchError("unknown_task")
            if row["operation"] or row["state"] in END:
                return view(row)
            if row["stopping"]:
                if row["dispatch_id"] and not row["stop_sent"]:
                    op = "worker-stop"
                elif row["orca_task_id"] and not row["update_sent"]:
                    op = "task-update"
                else:
                    return view(row)
            else:
                op = START.get(row["state"])
                if not op or body is None:
                    return view(row)
                if row["caller"] != caller:
                    raise DispatchError("commander_required")
                if row["request_id"]:
                    approval.check_dispatch_authority(approvals, row["request_id"])
            ticket = uuid.uuid4().hex
            fields = command_fields(row, op, body)
            c.execute("UPDATE orca_dispatch SET operation=?,ticket=? WHERE task_id=?", (op, ticket, task))
        try:
            response = cli.mutate(op, request_id=None, **fields)
        except Exception:
            response = {}
        with leases._transaction(db, write=True) as c:
            row = get(c, task)
            if row["ticket"] != ticket:
                return view(row)
            accepted = accept(c, row, response if isinstance(response, dict) else {})
        if not accepted:
            reconcile(db, task, body)
            with leases._transaction(db) as c:
                return view(get(c, task))
    with leases._transaction(db) as c:
        return view(get(c, task))


@public
def dispatch(db, approvals, caller, body):
    return _dispatch(db, approvals, caller, body)


@public
def resume_approved(db, approvals, request_id, body):
    record = approval.read_request(approvals, request_id)
    if record["mode"] != "bridge" or record["status"] != "approved":
        raise DispatchError("approval_mismatch")
    return _dispatch(db, approvals, record["caller"], body, request_id)


def _dispatch(db, approvals, caller, body, approved_id=None):
    validate(body)
    pending = reserve(db, approvals, caller, body, approved_id)
    if pending:
        return pending
    with leases._transaction(db) as c:
        existing = get(c, body["task_id"])
    if existing["dispatch_id"] and not existing["stopping"] and read_body(existing):
        confirm_start(approvals, existing)
        return finish_read(db, approvals, caller, body["task_id"])
    reconcile(db, body["task_id"], body)
    result = advance(db, approvals, caller, body["task_id"], body)
    confirm_start(approvals, result)
    return result


def read_body(row):
    """Reconstruct only recognized read-only requests from their original dispatch digest."""
    agent = row["agent"]
    if row["safe"] and agent == "codex":
        templates = ((SAFE_TITLE, SAFE_INSTRUCTION), (SAFE_TITLE, LEGACY_READ_INSTRUCTION))
    elif not row["safe"] and agent in ("codex", "claude", "gemini", "grok"):
        templates = ((APPROVED_READ_INSTRUCTION, APPROVED_READ_INSTRUCTION),)
    else:
        return None
    for title, instruction in templates:
        body = dict(task_id=row["task_id"], agent=agent, scope="project", title=title, instruction=instruction)
        if digest_of(body) == row["digest"]:
            return body
    return None


def check_read_authority(approvals, row, caller):
    if row["caller"] != caller or row["commander"] != actor(caller):
        raise DispatchError("commander_required")
    body = read_body(row)
    if not body:
        raise DispatchError("read_required")
    if row["safe"] and not row["request_id"]:
        return
    if row["safe"] or not approvals or not row["request_id"]:
        raise DispatchError("approval_mismatch")
    fields = approval._fields("bridge", caller, body["title"], body["scope"], body["agent"],
                              "orca:" + row["task_id"], row["task_id"], "", "", "")
    with approval._db(approvals) as c:
        record = dict(approval._get(c, row["request_id"]))
    expected = dict(mode="bridge", caller=caller, scope="project", target=body["agent"], summary=body["title"],
                    dispatch_id="orca:" + row["task_id"], task_id=row["task_id"], status="approved",
                    decided_by="yongmin", execution_status="completed", receipt="accepted:" + row["run_id"],
                    digest=approval._fingerprint(fields, body))
    if any(record.get(key) != value for key, value in expected.items()):
        raise DispatchError("approval_mismatch")


def read_updated(obs):
    return obs.get("task_status") == "completed" and obs.get("task_result") == "ORCA_READ_OK"


@public
def finish_read(db, approvals, caller, task_id):
    """Close one existing read. Replays can observe an intent but never send it twice."""
    for _ in range(3):
        with leases._transaction(db, write=True) as c:
            leases.dispatch_current(c, actor(caller))
            schema(c)
            row = get(c, task_id)
            if not row:
                raise DispatchError("unknown_task")
            if not all(row[k] for k in ("run_id", "orca_task_id", "dispatch_id")):
                raise DispatchError("read_not_started")
            check_read_authority(approvals, row, caller)
            if row["state"] in END or row["stopping"]:
                return view(row)
        if row["operation"]:
            if not reconcile(db, task_id):
                break
            continue
        if row["update_sent"]:
            break
        if row["state"] not in ("running", "finishing"):
            break
        ids = dict(run_id=row["run_id"], task_id=row["orca_task_id"], dispatch_id=row["dispatch_id"])
        try:
            obs = cli.inspect_run(**ids)
        except (cli.Unavailable, ValueError):
            break
        if any(obs.get(k) != v for k, v in ids.items()):
            break
        if row["stop_sent"]:
            if (row["state"] != "finishing" or row["result"] != "ORCA_READ_OK"
                    or obs.get("worker_status") != "stopped" or obs.get("terminal_state") not in CLOSED_RESOURCE
                    or obs.get("task_status") != "blocked" or obs.get("dispatch_status") != "failed"):
                break
            op, fields = "task-update", dict(run_id=row["run_id"], task_id=row["orca_task_id"], read_completed=True)
        else:
            if (obs.get("result"), obs.get("result_source"), obs.get("agent_status"), obs.get("task_status"),
                obs.get("worker_status"), obs.get("terminal_state")) != (
                    "ORCA_READ_OK", "worker_session", "done", "dispatched", "ready", "active"):
                break
            if obs.get("result_agent") != row["agent"]:
                break
            op, fields = "worker-stop", dict(dispatch_id=row["dispatch_id"])
        ticket = uuid.uuid4().hex
        with leases._transaction(db, write=True) as c:
            leases.dispatch_current(c, actor(caller))
            current = get(c, task_id)
            if any(current[k] != row[k] for k in ("state", "ticket", "stopping", "stop_sent", "update_sent")):
                return view(current)
            lease = c.execute("SELECT engine,execution_id,state FROM leases WHERE task_id=?", (task_id,)).fetchone()
            if (not lease or lease["engine"] != "orca" or lease["execution_id"] != current["run_id"]
                    or lease["state"] not in ("active", "unknown")):
                raise DispatchError("lease_mismatch")
            if op == "worker-stop":
                c.execute("UPDATE orca_dispatch SET result='ORCA_READ_OK' WHERE task_id=?", (task_id,))
            c.execute("UPDATE orca_dispatch SET state='finishing',operation=?,ticket=? WHERE task_id=?",
                      (op, ticket, task_id))
        try:
            response = cli.mutate(op, request_id=None, **fields)
        except Exception:
            response = {}
        with leases._transaction(db, write=True) as c:
            current = get(c, task_id)
            if current["ticket"] == ticket:
                accept(c, current, response if isinstance(response, dict) else {})
    reconcile(db, task_id)
    with leases._transaction(db) as c:
        return view(get(c, task_id))


def confirm_start(approvals, row):
    if approvals and row["request_id"] and row["dispatch_id"]:
        approval.finish_dispatch(approvals, row["request_id"], row["run_id"])


def reconcile_failed_stop(db, original, observation):
    """An observed failure can end a lease without claiming that a task update succeeded."""
    worker = observation.get("worker_status")
    if (not original["stopping"] or not original["stop_sent"] or observation.get("task_status") != "failed"
            or observation.get("terminal_state") != "released"
            or worker not in INACTIVE_WORKER):
        return False
    with leases._transaction(db, write=True) as c:
        current = get(c, original["task_id"])
        if current["ticket"] != original["ticket"] or current["operation"] != "task-update":
            return False
        result = "ORCA_READ_OK" if observation.get("result") == "ORCA_READ_OK" else None
        c.execute("""UPDATE orca_dispatch SET state='failed',worker_status=?,task_status='failed',
                     terminal_state='released',result=COALESCE(?,result),operation=NULL,ticket=NULL,
                     remote_request=NULL WHERE task_id=?""", (worker, result, current["task_id"]))
        c.execute("UPDATE leases SET state='released' WHERE task_id=?", (current["task_id"],))
        leases._bump(c)
    return True


def reconcile(db, task, body=None, approvals=None, observations=None):
    with leases._transaction(db) as c:
        row = get(c, task)
    confirm_start(approvals, row)
    if row["state"] in END:
        return True
    if row["operation"]:
        if (row["state"] == "finishing" and
                (row["result"] != "ORCA_READ_OK" or (row["operation"] == "task-update" and not row["stop_sent"]))):
            return False
        try:
            receipt = {}
            if row["remote_request"]:
                try:
                    receipt = cli.request_show(row["remote_request"])
                except cli.Unavailable:
                    receipt = {}
                if (receipt.get("request_id") != row["remote_request"]
                        or receipt.get("operation") != row["operation"]):
                    receipt = {}
            op = row["operation"]
            required = {"run-create": "run_id", "task-create": "task_id", "worker-start": "dispatch_id"}
            if receipt.get("status") != "applied" or (op in required and not receipt.get(required[op])):
                if op in NEXT:
                    spec = body["instruction"] if body else None
                    if not body and row["safe"]:
                        for instruction in (LEGACY_READ_INSTRUCTION, SAFE_INSTRUCTION):
                            original = dict(task_id=task, agent="codex", title=SAFE_TITLE,
                                            instruction=instruction, scope="project")
                            if digest_of(original) == row["digest"]:
                                spec = instruction
                                break
                    if op == "task-create" and spec is None:
                        return False
                    found = cli.discover(objective=row["marker"], run_id=row["run_id"],
                                         task_id=row["orca_task_id"],
                                         agent=row["agent"] if op == "worker-start" else None,
                                         spec=spec if op == "task-create" else None)
                    if not found or not found.get(required[op]):
                        return False
                    receipt = {**found, "status": "applied"}
                else:
                    ids = dict(run_id=row["run_id"], task_id=row["orca_task_id"], dispatch_id=row["dispatch_id"])
                    obs = cli.inspect_run(**ids)
                    if any(obs.get(k) != v for k, v in ids.items()):
                        return False
                    if row["state"] == "finishing":
                        if obs.get("worker_status") != "stopped":
                            return False
                        if op == "worker-stop" and (obs.get("dispatch_status"), obs.get("task_status")) != ("failed", "blocked"):
                            return False
                        if op == "task-update" and (not row["stop_sent"] or not read_updated(obs)):
                            return False
                    elif op == "worker-stop" and obs.get("terminal_state") not in ("stopped", "closed", "released"):
                        return False
                    elif op == "task-update" and (obs.get("task_status"), obs.get("result")) != ("failed", "cancelled"):
                        return reconcile_failed_stop(db, row, obs)
                    receipt = {**ids, "status": "applied"}
            with leases._transaction(db, write=True) as c:
                current = get(c, task)
                if current["ticket"] == row["ticket"]:
                    return accept(c, current, receipt)
                return True
        except (cli.Unavailable, ValueError):
            return False
    if not row["run_id"] or not row["orca_task_id"]:
        return True
    try:
        obs = cli.inspect_run(row["run_id"], row["orca_task_id"], row["dispatch_id"])
    except (cli.Unavailable, ValueError):
        return False
    if obs.get("run_id") != row["run_id"] or obs.get("task_id") != row["orca_task_id"]:
        return False
    if obs.get("dispatch_id") != row["dispatch_id"]:
        return False
    task_state = obs.get("task_status")
    worker = obs.get("worker_status")
    resource = obs.get("terminal_state")
    resource_states = {"active", "released", "reclaimable", "retained", "release_unknown", "release_pending",
                       "closed", "stopped", "unknown"}
    resource = resource if resource in resource_states else None
    statuses = TASK_END | WORKER_END | {"unknown", "active", "working", "pending", "queued",
                                        "blocked", "waiting", "running", "ready", "idle", "dispatched",
                                        "released", "retained", "reclaimable", "starting"}
    if observations is not None and obs.get("dispatch_status") in statuses:
        observations[task] = {"dispatch_status": obs["dispatch_status"]}
    worker = worker if worker in statuses else None
    task_state = task_state if task_state in statuses else None
    # The terminal resource can stay writable after the task or worker has stopped.
    terminal = (task_state in TASK_END and row["dispatch_id"] and
                resource in CLOSED_RESOURCE and
                worker in INACTIVE_WORKER)
    with leases._transaction(db, write=True) as c:
        current = get(c, task)
        if current["state"] != row["state"] or current["operation"] or current["dispatch_id"] != row["dispatch_id"]:
            return True
        if (current["stop_sent"], current["update_sent"], current["stopping"]) != (row["stop_sent"], row["update_sent"], row["stopping"]):
            return True
        if approvals and not current["stopping"] and not terminal and row["dispatch_id"]:
            for prompt_id in obs.get("prompt_ids", []):
                record_prompt(approvals, row, obs, prompt_id)
        result = "ORCA_READ_OK" if obs.get("result") == "ORCA_READ_OK" else None
        c.execute("UPDATE orca_dispatch SET worker_status=?,terminal_state=?,task_status=?,result=COALESCE(?,result) WHERE task_id=?",
                  (worker, resource, task_state, result, task))
        if current["state"] == "finishing":
            terminal = (terminal and current["result"] == "ORCA_READ_OK" and read_updated(obs) and current["stop_sent"]
                        and current["update_sent"] and worker == "stopped")
            if terminal:
                lease = c.execute("SELECT engine,execution_id,state FROM leases WHERE task_id=?", (task,)).fetchone()
                if (not lease or lease["engine"] != "orca" or lease["execution_id"] != current["run_id"]
                        or lease["state"] not in ("active", "unknown")):
                    return False
        if terminal:
            if current["stopping"] or task_state in ("cancelled", "canceled"):
                state = "cancelled"
            elif task_state == "failed" or (worker in ("failed", "stopped", "canceled", "cancelled")
                                           and current["state"] != "finishing"):
                state = "failed"
            else:
                state = "completed"
            c.execute("UPDATE orca_dispatch SET state=? WHERE task_id=?", (state, task))
            c.execute("UPDATE leases SET state='released' WHERE task_id=?", (task,))
            leases._bump(c)
    return True


@public
def sync(db, approvals):
    with leases._transaction(db) as c:
        if not c.execute("SELECT 1 FROM sqlite_master WHERE name='orca_dispatch'").fetchone():
            return dict(ok=True, partial=False, runs=[])
        tasks = [r[0] for r in c.execute("SELECT task_id FROM orca_dispatch ORDER BY rowid DESC")]
    partial = False
    observations = {}
    for task in tasks:
        if not reconcile(db, task, approvals=approvals, observations=observations):
            partial = True
    with leases._transaction(db) as c:
        return dict(ok=True, partial=partial, runs=[{**view(get(c, task)), **observations.get(task, {})}
                                                   for task in tasks])


@public
def stop(db, approvals, caller, task_id):
    with leases._transaction(db, write=True) as c:
        leases.dispatch_current(c, actor(caller))
        schema(c)
        row = get(c, task_id)
        if not row:
            raise DispatchError("unknown_task")
        if row["state"] == "finishing":
            raise DispatchError("finish_in_progress")
        # advance persists the command intent under this same write lock before invoking Orca.
        if row["state"] == "reserved" and row["operation"] is None:
            c.execute("UPDATE orca_dispatch SET stopping=1,state='cancelled' WHERE task_id=?", (task_id,))
            c.execute("UPDATE leases SET state='released' WHERE task_id=?", (task_id,))
            leases._bump(c)
            return view(get(c, task_id))
        if row["state"] not in END:
            c.execute("UPDATE orca_dispatch SET stopping=1 WHERE task_id=?", (task_id,))
    reconcile(db, task_id)
    advance(db, approvals, caller, task_id)
    reconcile(db, task_id)
    with leases._transaction(db) as c:
        return view(get(c, task_id))


def record_prompt(approvals, row, obs, prompt_id):
    fingerprint = obs.get("prompt_digests", {}).get(prompt_id)
    if not isinstance(fingerprint, str) or not re.fullmatch(r"[0-9a-f]{64}", fingerprint):
        raise DispatchError("approval_mismatch")
    summary = obs.get("prompt_summaries", {}).get(prompt_id) or "Orca worker permission request"
    notification = dict(approvalId=prompt_id, worker=dict(taskId=obs["task_id"],
                        dispatchId=obs["dispatch_id"], runId=obs["run_id"]))
    return approval.register_orca(
        approvals, notification, lambda _: {"taskId": obs["task_id"], "runId": obs["run_id"]},
        expected_run_id=row["run_id"], caller=row["caller"], summary=summary, scope="project",
        target=row["agent"], content={"prompt_digest": fingerprint}, bridge_id=row["task_id"])


@public
def deliver_approval(db, approvals, caller, request_id):
    """Deliver a single Phase 3 approval. A lost acknowledgement never triggers another send."""
    dec = approval.remote_decision(approvals, request_id)
    if dec["status"] not in ("approved", "denied") or dec["decided_by"] != "yongmin":
        raise DispatchError("approval_mismatch")
    with leases._transaction(db) as c:
        leases.dispatch_current(c, actor(caller))
        row = c.execute("SELECT * FROM orca_dispatch WHERE dispatch_id=?", (dec["dispatch_id"],)).fetchone()
        if not row or (row["run_id"], row["orca_task_id"]) != (dec["run_id"], dec["task_id"]):
            raise DispatchError("approval_mismatch")
        if row["state"] in END or row["stopping"]:
            raise DispatchError("approval_mismatch")
    ids = dict(run_id=row["run_id"], task_id=row["orca_task_id"], dispatch_id=row["dispatch_id"])
    try:
        obs = cli.inspect_run(**ids)
    except cli.Unavailable:
        raise DispatchError("receipt_unconfirmed") from None
    if any(obs.get(k) != v for k, v in ids.items()):
        raise DispatchError("approval_mismatch")
    decision = "approve" if dec["status"] == "approved" else "deny"
    sent = dec["execution_status"] != "unused"
    if not sent:
        if (dec["approval_id"] not in obs.get("prompt_ids", [])
                or record_prompt(approvals, row, obs, dec["approval_id"])["id"] != request_id):
            raise DispatchError("approval_mismatch")
        with leases._transaction(db, write=True) as c:
            leases.dispatch_current(c, actor(caller))
            current = get(c, row["task_id"])
            if current["stopping"] or current["state"] in END:
                raise DispatchError("approval_mismatch")
            approval.claim_remote_decision(approvals, request_id, prompt_id=dec["approval_id"], **ids)
        try:
            cli.mutate(decision, request_id=None, dispatch_id=row["dispatch_id"], prompt_id=dec["approval_id"])
            obs = cli.inspect_run(**ids)
        except (cli.Unavailable, ValueError):
            raise DispatchError("receipt_unconfirmed") from None
    if any(obs.get(k) != v for k, v in ids.items()) or dec["approval_id"] not in obs.get(dec["status"] + "_prompt_ids", []):
        raise DispatchError("receipt_unconfirmed")
    approval.confirm_remote_decision(approvals, request_id)
    return dict(ok=True, request_id=request_id, state=dec["status"], task_id=row["task_id"])
