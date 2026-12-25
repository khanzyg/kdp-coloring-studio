"""Fixed local Orca commands. The persistent action ledger owns at-most-once admission."""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import threading
import time
from pathlib import Path

from office_orca import EXECUTABLE, UUID, DASHBOARD_AGENTS, GEMINI_PROVIDER, STATES, Unavailable, safe_id

ROOT = Path(__file__).resolve().parents[1]
COORDINATOR = ROOT / "output/orca4/coordinator.json"
HANDLE = re.compile(r"term_[A-Za-z0-9_-]{1,96}")
COORDINATOR_TITLE = "orchestrator"
# The office app polls readiness; attempt recovery at most once per window, success or not.
RECOVERY_COOLDOWN_SECONDS = 45.0
RUN_LIST_PAGE_LIMIT = 20
_recovery_lock = threading.Lock()
_recovery_at = None
FIELDS = {
    "run-create": {"objective"}, "task-create": {"run_id", "title", "spec"},
    "worker-start": {"run_id", "task_id", "agent"}, "worker-stop": {"dispatch_id"},
    "task-update": {"run_id", "task_id"}, "approve": {"dispatch_id", "prompt_id"},
    "deny": {"dispatch_id", "prompt_id"},
}
# Additional error codes require review before being exposed as public diagnostics.
PUBLIC_ERRORS = frozenset({
    "no_active_sender_terminal", "permission_denied", "invalid_argument", "invalid_request",
    "not_found", "invalid_state", "not_authorized", "not_allowed", "not_supported",
    "run_not_found", "task_not_found", "worker_not_found", "dispatch_not_found",
    "request_not_found", "sender_not_found", "outcome_unknown", "method_not_found",
    "runtime_unavailable", "terminal_not_found", "approval_not_found", "internal_error",
})

STATUSES = STATES | {"dispatched", "ready", "reclaimable", "retained", "release_pending",
                     "release_unknown", "released", "starting", "outcome_unknown", "idle"}


def _execute(args, *, timeout=12, caller=None):
    env = os.environ.copy()
    if caller:
        env["ORCA_TERMINAL_HANDLE"] = caller
    try:
        proc = subprocess.run([str(EXECUTABLE), *args, "--environment", "local", "--json"],
                              cwd=ROOT, shell=False, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        return _uncertain(exc.stdout, exc.stderr)
    except OSError:
        raise Unavailable from None
    try:
        body = json.loads(proc.stdout)
    except (ValueError, RecursionError):
        return _uncertain(proc.stdout, proc.stderr)
    if not isinstance(body, dict):
        raise Unavailable
    if body.get("ok") is not True and not _receipt(body):
        receipt = _uncertain(proc.stderr, body.get("error", {})).get("requestId")
        if receipt:
            body["requestId"] = receipt
    return body


def _uncertain(*parts):
    # Keep only a labelled original request UUID emitted in a recovery diagnostic.
    # Never expose diagnostics, use an unrelated UUID, or invoke a retry command.
    pattern = r'(?:--retry-request\s+|["\']request(?:Id|_id)["\']\s*:\s*["\'])(' + UUID.pattern + r')(?![A-Fa-f0-9-])'
    ids = set()
    for part in parts:
        if isinstance(part, dict):
            part = part.get("message")
        if isinstance(part, bytes):
            part = part.decode("utf-8", errors="replace")
        if isinstance(part, str):
            ids.update(re.findall(pattern, part))
    return {"ok": False, "requestId": ids.pop() if len(ids) == 1 else None}


def _result(args, *, caller=None):
    body = _execute(args, caller=caller)
    if body.get("ok") is not True or not isinstance(body.get("result"), dict):
        raise Unavailable
    return body["result"]


def _rows(body, key):
    rows = body.get(key)
    page = body.get("page") or {}
    if (not isinstance(rows, list) or any(not isinstance(r, dict) for r in rows)
            or body.get("truncated") or body.get("nextCursor") or not isinstance(page, dict)
            or page.get("nextCursor") or page.get("hasMore")):
        raise Unavailable
    return rows


def _run_list_rows():
    """run-list 는 한 페이지(기본 10건)를 넘으면 nextCursor 로 다음 페이지를 이어 준다."""
    runs = []
    cursor = None
    seen = set()
    for _ in range(RUN_LIST_PAGE_LIMIT):
        args = ["orchestration", "run-list", "--full"]
        if cursor is not None:
            args.extend(["--cursor", cursor])
        data = _result(args)
        rows = data.get("runs")
        page = data.get("page") or {}
        if (not isinstance(rows, list) or any(not isinstance(r, dict) for r in rows)
                or not isinstance(page, dict) or page.get("nextCursor") or page.get("hasMore")):
            raise Unavailable
        runs.extend(rows)
        next_cursor = data.get("nextCursor")
        if not next_cursor:
            if data.get("truncated"):
                raise Unavailable
            return runs
        if (not isinstance(next_cursor, str) or len(next_cursor) > 512
                or next_cursor.startswith("-") or not next_cursor.isprintable()
                or next_cursor in seen):
            raise Unavailable
        seen.add(next_cursor)
        cursor = next_cursor
    raise Unavailable


def _same_tree(value):
    return isinstance(value, str) and os.path.normcase(os.path.normpath(value)) == os.path.normcase(str(ROOT))


def _tree_bound(selector):
    tree = _result(["worktree", "show", "--worktree", selector]).get("worktree")
    return isinstance(tree, dict) and _same_tree(tree.get("path")) and tree.get("isArchived") is False


def _live(row):
    return (_same_tree(row.get("worktreePath")) and row.get("connected") is True
            and row.get("writable") is True)


def _caller():
    try:
        handle = json.loads(COORDINATOR.read_text(encoding="utf-8-sig"))["handle"]
    except (OSError, KeyError, ValueError, TypeError, RecursionError):
        raise Unavailable("coordinator_unavailable") from None
    if not isinstance(handle, str) or not HANDLE.fullmatch(handle):
        raise Unavailable("coordinator_unavailable")
    selector = "path:" + str(ROOT)
    if not _tree_bound(selector):
        raise Unavailable("worktree_unavailable")
    rows = _rows(_result(["terminal", "list", "--worktree", selector]), "terminals")
    if not any(r.get("handle") == handle and _live(r) for r in rows):
        raise Unavailable("coordinator_unavailable")
    return handle


def _store_coordinator(handle):
    try:
        data = json.loads(COORDINATOR.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, RecursionError):
        data = None
    data = dict(data, handle=handle) if isinstance(data, dict) else {"handle": handle}
    COORDINATOR.parent.mkdir(parents=True, exist_ok=True)
    temp = COORDINATOR.with_name(COORDINATOR.name + ".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temp, COORDINATOR)


def _recover_coordinator():
    """Rebind coordinator.json after an Orca restart. Returns the verified handle or None.

    Never raises, never calls _caller()/readiness(), and creates at most one terminal:
    a concurrent or recent attempt is skipped, and an Orca that is down is left alone.
    """
    global _recovery_at
    if not _recovery_lock.acquire(blocking=False):
        return None
    try:
        now = time.monotonic()
        if _recovery_at is not None and now - _recovery_at < RECOVERY_COOLDOWN_SECONDS:
            return None
        _recovery_at = now
        selector = "path:" + str(ROOT)
        if not _tree_bound(selector):
            return None
        rows = _rows(_result(["terminal", "list", "--worktree", selector]), "terminals")
        # Reuse before creating. Several live tabs: the first in Orca's list order wins.
        live = [r["handle"] for r in rows if _live(r) and isinstance(r.get("handle"), str)
                and HANDLE.fullmatch(r["handle"]) and isinstance(r.get("title"), str)
                and r["title"].casefold() == COORDINATOR_TITLE]
        if live:
            handle = live[0]
        else:
            created = _result(["terminal", "create", "--worktree", selector,
                               "--title", COORDINATOR_TITLE]).get("terminal")
            handle = created.get("handle") if isinstance(created, dict) else None
            if not isinstance(handle, str) or not HANDLE.fullmatch(handle):
                return None
        _store_coordinator(handle)
        _result(["orchestration", "run-current", "--from", handle], caller=handle)
        return handle
    except Exception:  # any failure falls back to the caller's original error
        return None
    finally:
        _recovery_lock.release()


def readiness():
    ready = {"enabled": True, "ready": True, "reason": "ready"}
    try:
        handle = _caller()
    except Unavailable as exc:
        reason = str(exc) or "orca_unavailable"
        # Only a lost coordinator is recoverable; a down Orca or bad worktree is not.
        if reason == "coordinator_unavailable" and _recover_coordinator():
            return ready
        return {"enabled": False, "ready": False, "reason": reason}
    try:
        _result(["orchestration", "run-current", "--from", handle], caller=handle)
    except Unavailable as exc:
        return {"enabled": False, "ready": False, "reason": str(exc) or "orca_unavailable"}
    return ready


def _identifier(value, kind):
    if kind == "dispatch" and isinstance(value, str) and re.fullmatch(r"ctx_[0-9a-f]{12}", value):
        return value
    try:
        return safe_id(value, kind)
    except Unavailable:
        raise ValueError("invalid_identifier") from None


def _prose(value):
    if (not isinstance(value, str) or not value.strip() or len(value) > 12000
            or value.lstrip().startswith("-") or any(ord(c) < 32 and c not in "\n\r\t" for c in value)):
        raise ValueError("invalid_text")
    return value


def _args(op, fields):
    complete_read = op == "task-update" and fields.get("read_completed") is True
    expected = FIELDS.get(op, set()) | ({"read_completed"} if complete_read else set())
    if op not in FIELDS or set(fields) != expected:
        raise ValueError("invalid_operation")
    f = dict(fields)
    for key in f:
        if key.endswith("_id"):
            f[key] = _identifier(f[key], key[:-3]) if key != "prompt_id" else _prompt(f[key])
    if op == "run-create":
        return ["--objective", _prose(f["objective"])]
    if op == "task-create":
        return ["--run", f["run_id"], "--task-title", _prose(f["title"]), "--spec", _prose(f["spec"])]
    if op == "worker-start":
        if f["agent"] not in DASHBOARD_AGENTS:
            raise ValueError("invalid_agent")
        # Existing worktrees reject all creation options, including --setup.
        provider = GEMINI_PROVIDER if f["agent"] == "gemini" else f["agent"]
        args = ["--run", f["run_id"], "--task", f["task_id"], "--agent", provider,
                "--worktree", "path:" + str(ROOT)]
        if f["agent"] == "codex":
            args += ["--model", "gpt-6.2-sol", "--effort", "high"]
        elif f["agent"] == "gemini":
            args += ["--model", "gemini-4-neon", "--effort", "high"]
        return args
    if op == "worker-stop":
        return ["--dispatch", f["dispatch_id"]]
    if op == "task-update":
        status, result = ("completed", "ORCA_READ_OK") if complete_read else ("failed", "cancelled")
        return ["--run", f["run_id"], "--id", f["task_id"], "--status", status, "--result", result]
    return ["--dispatch", f["dispatch_id"], "--prompt", f["prompt_id"], "--reason", "Office operator decision"]


def _prompt(value):
    if isinstance(value, str) and (UUID.fullmatch(value) or re.fullmatch(r"(?:prompt|approval|perm)_[A-Za-z0-9_-]{1,96}", value)):
        return value
    raise ValueError("invalid_prompt")


def _receipt(body):
    for row in (body, body.get("result"), body.get("error"), body.get("_meta")):
        if not isinstance(row, dict):
            continue
        for key in ("requestId", "request_id"):
            value = row.get(key)
            if isinstance(value, str) and UUID.fullmatch(value):
                return value
        for key in ("details", "data", "mutation"):
            nested = row.get(key)
            if isinstance(nested, dict) and isinstance(nested.get("requestId"), str) and UUID.fullmatch(nested["requestId"]):
                return nested["requestId"]
    return None


def _prompt_evidence(detail, dispatch_id):
    if _id(detail, "dispatch") != dispatch_id:
        return {}
    out = {}
    for key, state, dest in (("pendingApprovals", "pending", "prompt_ids"),
                             ("approvedApprovals", "approved", "approved_prompt_ids"),
                             ("deniedApprovals", "denied", "denied_prompt_ids")):
        rows = detail.get(key)
        if not isinstance(rows, list):
            continue
        ids, digests, summaries = [], {}, {}
        for r in rows:
            if not isinstance(r, dict) or r.get("status", state) != state:
                continue
            try:
                pid = _prompt(r.get("approvalId", r.get("id")))
            except ValueError:
                continue
            if pid in ids:
                raise Unavailable
            content = {k: r[k] for k in ("prompt", "tool", "toolName", "input", "command", "description",
                                          "action", "details", "args", "arguments", "toolInput", "request")
                       if r.get(k)}
            if state == "pending":
                if not content:
                    continue
                # Hash the complete remote record, including new permission fields.
                wire = json.dumps(r, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
                digests[pid] = hashlib.sha256(wire.encode("utf-8")).hexdigest()
                tool = r.get("toolName", r.get("tool"))
                summaries[pid] = tool if tool in ("Read", "Edit", "Write", "Bash", "Grep", "Glob") else "Orca permission"
            ids.append(pid)
        out[dest] = ids
        if state == "pending":
            out.update(prompt_digests=digests, prompt_summaries=summaries)
    return out


def _id(row, kind):
    if not isinstance(row, dict):
        return None
    for key in (kind + "Id", kind + "_id"):
        if row.get(key):
            return _identifier(row[key], kind)
    entity = row.get(kind)
    if isinstance(entity, dict) and entity.get("id"):
        return _identifier(entity["id"], kind)
    return None


def _ids(data, op=None):
    fields = {}
    for kind in ("run", "task", "dispatch"):
        value = _id(data, kind)
        if value:
            fields[kind + "_id"] = value
    kind = {"run-create": "run", "task-create": "task"}.get(op)
    if kind and kind + "_id" not in fields and data.get("id"):
        fields[kind + "_id"] = _identifier(data["id"], kind)
    return fields


def mutate(op, *, request_id=None, **fields):
    """Exactly one CLI mutation invocation. The caller durably reserves it before entry."""
    if request_id is not None:
        raise ValueError("retry_disallowed")
    args = _args(op, fields)
    handle = _caller()
    if op != "worker-stop":
        args += ["--from", handle]
    try:
        body = _execute(["orchestration", op, *args, "--full"], timeout=100, caller=handle)
    except Unavailable:
        return {"status": "unknown", "request_id": None}
    response = {"status": "unknown", "request_id": _receipt(body)}
    data = body.get("result")
    error = body.get("error")
    code = error.get("code") if isinstance(error, dict) else None
    if body.get("ok") is False and isinstance(code, str) and code in PUBLIC_ERRORS:
        response["error_code"] = code
    if body.get("ok") is True and isinstance(data, dict):
        try:
            response.update(_ids(data, op))
        except ValueError:
            return response
        if data.get("outcome") != "outcome_unknown" and data.get("status") != "outcome_unknown":
            response["status"] = "applied"
    return response


def request_show(request_id):
    if not isinstance(request_id, str) or not UUID.fullmatch(request_id):
        raise ValueError("invalid_request")
    handle = _caller()
    data = _result(["orchestration", "request-show", "--request", request_id, "--full"], caller=handle)
    if data.get("requestId") != request_id:
        raise Unavailable
    state = data.get("state")
    receipt = {"status": "applied" if state == "completed" else "unknown", "request_id": request_id,
               "receipt_state": state if state in ("completed", "pending", "absent") else "unknown"}
    operation = data.get("operation")
    if isinstance(operation, str) and operation in FIELDS:
        receipt["operation"] = operation
    source = data.get("result")
    if isinstance(source, dict):
        receipt.update(_ids(source, receipt.get("operation")))
    return receipt


def _status(row, *keys):
    for key in keys:
        value = row.get(key)
        if isinstance(value, str) and value in STATUSES:
            return value
    return "unknown"


def _one(rows):
    if len(rows) != 1:
        raise Unavailable
    return rows[0]


def _listed(run_id, kind):
    data = _result(["orchestration", kind + "-list", "--run", run_id, "--full"])
    if kind == "task" and data.get("runId") != run_id:
        raise Unavailable
    if kind == "worker" and "scope" in data:
        scope = data["scope"]
        if not isinstance(scope, dict) or scope.get("source") != "flag" or scope.get("run") != run_id:
            raise Unavailable
    return _rows(data, kind + "s")


def _row_id(r, kind):
    return _id(r, kind) or r.get("id")


def _worker_matches(row, run_id, task_id, agent=None):
    projection = row.get("projection")
    provider = projection.get("provider") if isinstance(projection, dict) else None
    observed = provider.get("id") if isinstance(provider, dict) else row.get("agent", row.get("agentId"))
    if observed == GEMINI_PROVIDER:
        observed = "gemini"
    return (_id(row, "run") == run_id and _id(row, "task") == task_id
            and (agent is None or observed == agent))


def _session_result(detail, run_id, task_id, dispatch_id):
    dispatch = detail.get("dispatch")
    worker = detail.get("worker")
    observation = detail.get("observation")
    projection = detail.get("projection")
    if (not isinstance(dispatch, dict) or dispatch.get("id") != dispatch_id
            or _id(dispatch, "run") != run_id or _id(dispatch, "task") != task_id
            or not isinstance(worker, dict) or _id(worker, "dispatch") != dispatch_id
            or not isinstance(observation, dict) or observation.get("exactWorker") is not True
            or not isinstance(projection, dict) or not _worker_matches(projection, run_id, task_id)):
        return {}
    provider = projection.get("provider")
    if not isinstance(provider, dict) or provider.get("id") not in (*DASHBOARD_AGENTS, GEMINI_PROVIDER):
        return {}
    resources = worker.get("residualResources")
    if not isinstance(resources, list):
        return {}
    sessions = [r.get("sessionId") for r in resources if isinstance(r, dict) and
                r.get("kind") == "terminal" and r.get("role") == "agent" and r.get("sessionId")]
    worktree = worker.get("worktreeId")
    if len(sessions) != 1 or not isinstance(sessions[0], str) or not worktree:
        return {}
    agents = _rows(_result(["agent", "list", "--worktree", "path:" + str(ROOT)]), "agents")
    matches = [a for a in agents if a.get("orcaSessionId") == sessions[0]
               and a.get("worktreeId") == worktree and a.get("agent") == provider["id"]]
    if len(matches) != 1:
        return {}
    observed = matches[0]
    out = {"agent_status": _status(observed, "state")}
    if observed.get("state") == "done" and observed.get("lastAssistantMessage") == "ORCA_READ_OK":
        out.update(result="ORCA_READ_OK", result_available=True, result_source="worker_session",
                   result_agent="gemini" if provider["id"] == GEMINI_PROVIDER else provider["id"])
    return out


def inspect_run(run_id, task_id=None, dispatch_id=None):
    run_id = _identifier(run_id, "run")
    data = _result(["orchestration", "run-show", "--id", run_id, "--full"])
    run = data.get("run", data)
    if not isinstance(run, dict) or _row_id(run, "run") != run_id:
        raise Unavailable
    out = {"run_id": run_id, "run_status": _status(run, "status", "state")}
    if task_id is None and dispatch_id is None:
        return out
    task_id = _identifier(task_id, "task")
    task = _one([r for r in _listed(run_id, "task") if _row_id(r, "task") == task_id
                 and _id(r, "run") in (None, run_id)])
    out.update(task_id=task_id, task_status=_status(task, "status", "state"),
               result_available=bool(task.get("result")))
    if task.get("result") in ("ORCA_READ_OK", "cancelled"):
        out["task_result"] = out["result"] = task["result"]
    if dispatch_id is not None:
        dispatch_id = _identifier(dispatch_id, "dispatch")
        row = _one([r for r in _listed(run_id, "worker") if _row_id(r, "dispatch") == dispatch_id
                    and _worker_matches(r, run_id, task_id)])
        resource = row.get("resource")
        terminal = _status(resource, "terminalState", "state") if isinstance(resource, dict) else "unknown"
        out.update(dispatch_id=dispatch_id, worker_status=_status(row, "workerState", "status", "state"),
                   dispatch_status=_status(row, "dispatchStatus"),
                   terminal_state=terminal if terminal != "unknown" else _status(row, "terminalState"))
        detail = _result(["orchestration", "worker-show", "--dispatch", dispatch_id, "--full"])
        if _id(detail, "dispatch") != dispatch_id:
            raise Unavailable
        remote_dispatch = detail.get("dispatch")
        if isinstance(remote_dispatch, dict) and (_id(remote_dispatch, "run") != run_id
                                                  or _id(remote_dispatch, "task") != task_id):
            raise Unavailable
        out.update(_prompt_evidence(detail, dispatch_id))
        try:
            out.update(_session_result(detail, run_id, task_id, dispatch_id))
        except Unavailable:
            if out["worker_status"] != "stopped":
                raise
    return out


def discover(*, objective, run_id=None, task_id=None, agent=None, spec=None):
    """Recover by unique exact match; never act on missing, partial or ambiguous evidence."""
    _prose(objective)
    runs = _run_list_rows()
    matches = [r for r in runs if r.get("objective") == objective and r.get("legacy") is not True]
    if len(matches) != 1:
        return {}
    observed = _identifier(_row_id(matches[0], "run"), "run")
    if run_id is not None and observed != run_id:
        return {}
    out = {"run_id": observed}
    if task_id is None and spec is None:
        return out
    tasks = [r for r in _listed(observed, "task") if _id(r, "run") in (None, observed)
             and (spec is None or r.get("spec") == spec) and (task_id is None or _row_id(r, "task") == task_id)]
    if len(tasks) != 1:
        return out
    out["task_id"] = _identifier(_row_id(tasks[0], "task"), "task")
    if agent:
        workers = [r for r in _listed(observed, "worker") if _worker_matches(r, observed, out["task_id"], agent)]
        if len(workers) == 1:
            out["dispatch_id"] = _identifier(_row_id(workers[0], "dispatch"), "dispatch")
    return out
