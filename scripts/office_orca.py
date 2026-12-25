"""Read-only projection of the local Orca CLI. No CLI prose crosses the bridge."""
from __future__ import annotations

import json
import re
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

# This bridge targets the explicitly provisioned Windows installation.
EXECUTABLE = Path.home() / "AppData/Local/Programs/orca/resources/bin/orca.exe"
COMMANDS = {
    "status": ("status",),
    "agent-installed": ("agent", "installed"),
    "agent-list": ("agent", "list"),
    **{op: ("orchestration", op) for op in (
        "run-list", "run-show", "task-list", "worker-list", "gate-list", "request-show"
    )},
}
RUN_ID = re.compile(r"run_[A-Za-z0-9][A-Za-z0-9_-]{0,95}")
UUID = re.compile(r"[0-9A-Fa-f]{8}-(?:[0-9A-Fa-f]{4}-){3}[0-9A-Fa-f]{12}")
# Orca bot sessions are `bot-group-member-<uuid>`; plain agent sessions are a bare uuid.
SESSION_ID = re.compile(r"(?:[a-z]{1,16}-){0,4}" + UUID.pattern + r"|session_[A-Za-z0-9][A-Za-z0-9_-]{0,95}")
ID_FLAGS = {"run-show": "--id", "task-list": "--run", "gate-list": "--run",
            "worker-list": "--run", "request-show": "--request"}
AGENTS = {"claude": "Claude", "codex": "Codex", "grok": "Grok", "gemini": "Gemini",
          "antigravity": "Antigravity"}
DASHBOARD_AGENTS = ("codex", "claude", "gemini", "grok")
GEMINI_PROVIDER = "antigravity"
STATES = frozenset(("unknown pending queued running active done completed failed blocked waiting "
                    "working cancelled canceled archived approved denied dispatched ready open closed absent "
                    "applied rejected released retained succeeded idle stopped").split())
CAPACITY = threading.BoundedSemaphore(2)

# run-list 는 한 페이지(기본 10건)를 넘으면 nextCursor 를 붙인다 — 끝까지 이어 읽는다.
RUN_LIST_PAGE_LIMIT = 20


class Unavailable(Exception):
    """Deliberately suppress raw diagnostic text from the CLI."""


def _spawn(args, deadline):
    remaining = min(5.0, deadline - time.monotonic())
    if remaining <= 0:
        raise Unavailable
    try:
        proc = subprocess.run([str(EXECUTABLE), *args, "--environment", "local", "--json"],
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, shell=False, timeout=remaining,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        body = json.loads(proc.stdout) if proc.returncode == 0 else {}
        if isinstance(body, dict) and body.get("ok") is True and isinstance(body.get("result"), dict):
            return body["result"]
    except (OSError, ValueError, subprocess.TimeoutExpired, RecursionError):
        pass
    raise Unavailable


def read(op, identifier, deadline):
    args = [*COMMANDS[op]]
    if identifier:
        args.extend([ID_FLAGS[op], identifier])
    return _spawn(args, deadline)


def read_run_list(deadline):
    """run-list 는 기본 10건씩 페이지를 주고 nextCursor 로 다음 페이지를 가리킨다 — --cursor 로 끝까지 읽는다."""
    runs = []
    cursor = None
    seen = set()
    for _ in range(RUN_LIST_PAGE_LIMIT):
        # 첫 페이지는 read() 를 거친다 — 기존 호출부·mock 의 접점을 유지한다.
        if cursor is None:
            data = read("run-list", None, deadline)
        else:
            data = _spawn([*COMMANDS["run-list"], "--cursor", cursor], deadline)
        runs.extend(items(data, "runs"))
        next_cursor = data.get("nextCursor")
        if not next_cursor:
            if data.get("truncated"):
                raise Unavailable
            return {"runs": runs}
        if (not isinstance(next_cursor, str) or len(next_cursor) > 512
                or next_cursor.startswith("-") or not next_cursor.isprintable()
                or next_cursor in seen):
            raise Unavailable
        seen.add(next_cursor)
        cursor = next_cursor
    raise Unavailable


def status_of(item):
    value = item.get("status", item.get("state", "unknown"))
    return value if isinstance(value, str) and value in STATES else "unknown"


def items(data, key):
    rows = data.get(key)
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise Unavailable
    return rows


def safe_id(value, kind):
    if not isinstance(value, str):
        raise Unavailable
    if UUID.fullmatch(value) or re.fullmatch(kind + r"_[A-Za-z0-9][A-Za-z0-9_-]{0,95}", value):
        return value
    raise Unavailable


def project(op, data, identifier):
    if op == "status":
        runtime = data.get("runtime")
        if not isinstance(runtime, dict) or type(runtime.get("reachable")) is not bool:
            raise Unavailable
        return {"reachable": runtime["reachable"]}
    if op == "agent-installed":
        # Provider names are local constants; free-form display names may contain credentials.
        return {"agents": [{"id": row["id"], "name": AGENTS[row["id"]], "installed": True}
                           for row in items(data, "agents") if isinstance(row.get("id"), str)
                           and row["id"] in AGENTS]}
    if op == "agent-list":
        # An unrecognised id shape drops that row only: one odd session must not disable dispatch.
        return {"agents": [{"id": row["orcaSessionId"],
                            "name": AGENTS.get(row.get("agent"), "Unknown"),
                            "status": status_of(row)} for row in items(data, "agents")
                           if isinstance(row.get("orcaSessionId"), str)
                           and SESSION_ID.fullmatch(row["orcaSessionId"])
                           and isinstance(row.get("agent"), str)]}
    if op in ("run-show", "request-show"):
        key = "runId" if op == "run-show" else "requestId"
        if data.get(key) != identifier:
            raise Unavailable
        return {"id": identifier, "status": status_of(data)}
    kind = op.split("-")[0]
    key = kind + "s"
    rows = []
    for item in items(data, key):
        record = {"id": safe_id(item.get("id", item.get(kind + "Id")), kind),
                  "status": status_of(item)}
        if kind == "run":
            record["legacy"] = item.get("legacy") if type(item.get("legacy")) is bool else None
        if kind == "task":
            record["run_id"] = safe_id(item.get("runId") or identifier, "run")
            if record["run_id"] != identifier:
                raise Unavailable
        rows.append(record)
    if data.get("truncated") or data.get("nextCursor"):
        raise Unavailable
    return {key: rows}


def query_operation(query):
    if not query:
        return None, None
    if not set(query) <= {"op", "id"} or "op" not in query or any(len(v) != 1 for v in query.values()):
        raise ValueError
    op = query["op"][0]
    if op not in COMMANDS:
        raise ValueError
    identifier = query.get("id", [None])[0]
    if identifier is None:
        if op in ID_FLAGS and op != "worker-list":
            raise ValueError
    elif op not in ID_FLAGS or not (UUID.fullmatch(identifier) or
                                    (op != "request-show" and RUN_ID.fullmatch(identifier))):
        raise ValueError
    return op, identifier


def response(query):
    op, identifier = query_operation(query)
    deadline = time.monotonic() + 13
    agents = [{"id": key, "name": AGENTS[key], "installed": None, "sessions": None}
              for key in DASHBOARD_AGENTS]
    payload = {} if op else {"agents": agents, "runs": [], "tasks": []}
    errors = successes = 0

    def collect(operation, target=None):
        nonlocal errors, successes
        try:
            data = read_run_list(deadline) if operation == "run-list" else read(operation, target, deadline)
            fields = project(operation, data, target)
            successes += 1
            return fields
        except Unavailable:
            errors += 1
            return {}

    if CAPACITY.acquire(blocking=False):
        try:
            if op:
                payload.update(collect(op, identifier))
            elif not collect("status").get("reachable"):
                errors, successes = 1, 0
            else:
                installed = collect("agent-installed").get("agents")
                sessions = collect("agent-list").get("agents")
                for agent in agents:
                    provider = GEMINI_PROVIDER if agent["id"] == "gemini" else agent["id"]
                    if installed is not None:
                        agent["installed"] = any(row["id"] == provider for row in installed)
                    if sessions is not None:
                        names = {agent["name"], AGENTS[provider]}
                        agent["sessions"] = [row["status"] for row in sessions if row["name"] in names]
                payload.update(collect("run-list"))
                for run in payload["runs"]:
                    if time.monotonic() >= deadline:
                        errors += 1
                        break
                    payload["tasks"].extend(collect("task-list", run["id"]).get("tasks", []))
        finally:
            CAPACITY.release()
    else:
        errors = 1
    payload.update(ok=not errors, synced_at=None if errors else datetime.now(timezone.utc).isoformat())
    if errors:
        payload["error"] = "orca_partial" if successes else "orca_unavailable"
    return payload
