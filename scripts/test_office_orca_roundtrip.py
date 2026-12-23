"""Phase 6 loopback round-trip. CLI transport is simulated; no real workers start."""
from pathlib import Path
from http.client import HTTPConnection
import json
import secrets
import tempfile
import unittest
from unittest.mock import patch

import office_orca as dashboard
import office_orca_cli as cli
import office_orca_dispatch as dispatch
import office_orca_lease as lease
import office_callers
import pc_office_server as pc
from test_office_orca_ui import mini, serve
from urllib.parse import urlsplit


class SimulatedOrca:
    """Only the external CLI transport is substituted; retain CLI parsing and argument construction."""
    def __init__(self):
        self.rows = {}
        self.calls = []

    @staticmethod
    def option(args, name):
        return args[args.index(name) + 1]

    def execute(self, args, **kwargs):
        op = args[1]
        opt = lambda name: self.option(args, name)
        if op == "run-create":
            rid = f"run_roundtrip_{len(self.rows)}"
            self.rows[rid] = dict(run_id=rid, state="running", objective=opt("--objective"))
            self.calls.append((op, rid))
            data = dict(runId=rid)
        elif op == "task-create":
            rid = opt("--run")
            task = "task_" + rid
            self.rows[rid].update(task_id=task, title=opt("--task-title"), spec=opt("--spec"))
            self.calls.append((op, rid))
            data = dict(taskId=task, runId=rid)
        elif op == "worker-start":
            rid = opt("--run")
            row = self.rows[rid]
            assert opt("--task") == row["task_id"]
            agent = opt("--agent")
            row.update(agent=agent, dispatch_id="dispatch_" + rid)
            self.calls.append((op, rid, agent))
            data = dict(dispatchId=row["dispatch_id"], taskId=row["task_id"], runId=rid)
        elif op == "run-show":
            row = self.rows[opt("--id")]
            data = {"run": {"id": row["run_id"], "status": row["state"]}}
        elif op == "task-list":
            data = self.read(op, opt("--run"), None)
        elif op == "worker-list":
            row = self.rows[opt("--run")]
            data = {"workers": [{"dispatchId": row["dispatch_id"], "taskId": row["task_id"],
                                 "runId": row["run_id"], "agent": row["agent"],
                                 "status": row["state"], "terminalState":
                                 "released" if row["state"] == "completed" else "retained"}]
                    if "dispatch_id" in row else []}
        elif op == "worker-show":
            data = {"dispatchId": opt("--dispatch"), "pendingApprovals": []}
        else:
            raise AssertionError(f"unexpected simulated CLI command {op}")
        return {"ok": True, "result": data}

    def read(self, op, target, deadline):
        if op == "status":
            return {"runtime": {"reachable": True}}
        if op == "agent-installed":
            return {"agents": [{"id": dashboard.GEMINI_PROVIDER if a == "gemini" else a}
                               for a in dashboard.DASHBOARD_AGENTS]}
        if op == "agent-list":
            return {"agents": []}
        if op == "run-list":
            return {"runs": [{"id": r["run_id"], "status": r["state"]} for r in self.rows.values()]}
        if op == "task-list":
            row = self.rows[target]
            tasks = []
            if "task_id" in row:
                tasks.append({"id": row["task_id"], "runId": target, "status": row["state"],
                              "result": row.get("result")})
            return {"runId": target, "tasks": tasks}
        raise AssertionError(f"unexpected simulated dashboard read {op}")


def http(url, path, token=None, body=None, *, owner_key=None):
    conn = HTTPConnection("127.0.0.1", urlsplit(url).port, timeout=10)
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    if owner_key:
        headers["X-Office-Approval-Key"] = owner_key
    try:
        conn.request("GET" if body is None else "POST", path,
                     None if body is None else json.dumps(body), headers)
        response = conn.getresponse()
        return response.status, json.load(response)
    finally:
        conn.close()


class Roundtrip(unittest.TestCase):
    def test_muse_four_workers_sequentially(self):
        fake = SimulatedOrca()
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            registry = root / "callers.json"
            muse, _ = office_callers.CallerRegistry(registry).add("muse", "말랑이", role="exec")
            self.assertTrue(muse)
            legacy = secrets.token_urlsafe(32)
            owner_key = secrets.token_urlsafe(32)
            with patch.object(pc, "REPO_ROOT", root), patch.object(dispatch, "ROOT", root), \
                 patch.object(cli, "ROOT", root), patch.object(pc.chef_api, "build_chef_app", return_value=None), \
                 patch.object(cli, "_caller", return_value="term_fixture"), \
                 patch.object(cli, "_execute", side_effect=fake.execute), \
                 patch.object(dashboard, "read", side_effect=fake.read), \
                 patch.object(cli, "readiness", return_value={"enabled": True}):
                for restart in (False, True):
                    server = pc.OfficeBridgeServer(("127.0.0.1", 0), pc.BridgeHandler,
                        token=legacy, presets={}, token_file=None, tunnel_file=None,
                        state_file=root / "bridge.json", save_minutes_enabled=False,
                        projects=pc.ProjectRegistry(None, root), inbox_dir=root / "inbox",
                        callers_file=registry, chef_state_dir=root / "chef")
                    with serve(server) as url, mini(root / "mini", url, muse) as app:
                        code, snap = http(app, "/api/orca")
                        self.assertEqual(code, 200)
                        if restart:
                            self.assertEqual(len(snap["executions"]), 4)
                            self.assertTrue(all(r["state"] == "completed" for r in snap["executions"]))
                            self.assertTrue(all(r["result"] == "ORCA_READ_OK" for r in snap["executions"]))
                            continue
                        server.owner_approval_file.parent.mkdir(parents=True, exist_ok=True)
                        server.owner_approval_file.write_text(owner_key, encoding="ascii")
                        lease.initialize_commander(server.orca_db, actor="operator", commander="말랑이")
                        self.assertEqual({r["id"] for r in snap["agents"] if r["installed"]},
                                         set(dashboard.DASHBOARD_AGENTS))
                        for index, agent in enumerate(dashboard.DASHBOARD_AGENTS):
                            with self.subTest(agent=agent):
                                body = dict(task_id="task_" + agent, agent=agent, scope="project",
                                            title=dispatch.SAFE_TITLE, instruction=dispatch.SAFE_INSTRUCTION)
                                self.assertEqual(http(app, "/api/orca/dispatch", body=body)[0], 403)
                                # 공동 출동: 말랑이(muse)·뭉치(mungchi legacy 토큰) 둘 다 번갈아 출동한다.
                                caller, caller_id, commander = (
                                    (legacy, "mungchi", "뭉치") if index % 2 else (muse, "muse", "말랑이"))
                                before = len(fake.calls)
                                code, accepted = http(url, "/api/orca/dispatch", caller, body)
                                if agent != "codex":
                                    self.assertEqual((code, accepted["state"]), (202, "approval_required"))
                                    self.assertEqual(len(fake.calls), before)
                                    route = "/api/approvals/" + accepted["request_id"] + "/decide"
                                    decision = dict(channel="phone", decision="approve", idempotency_key=agent)
                                    code, voted = http(url, route, muse, decision, owner_key=owner_key)
                                    self.assertEqual((code, voted.get("execution_status")), (200, "completed"), voted)
                                    accepted = voted["dispatch"]
                                    self.assertEqual(http(url, route, muse, decision, owner_key=owner_key)[0], 200)
                                self.assertEqual((code, accepted["state"]), (200, "running"), accepted)
                                self.assertEqual((accepted["caller"], accepted["commander"]), (caller_id, commander))
                                rid = accepted["run_id"]
                                self.assertEqual(fake.rows[rid]["agent"],
                                                 dashboard.GEMINI_PROVIDER if agent == "gemini" else agent)
                                self.assertEqual(fake.rows[rid]["spec"], body["instruction"])
                                self.assertEqual(fake.rows[rid]["task_id"], accepted["orca_task_id"])
                                self.assertEqual(fake.rows[rid]["dispatch_id"], accepted["dispatch_id"])
                                self.assertEqual(http(url, "/api/orca/dispatch", caller, body)[1]["dispatch_id"],
                                                 accepted["dispatch_id"])
                                self.assertEqual(len(fake.calls), before + 3)
                                _, active = http(url, "/api/orca", muse)
                                self.assertFalse(active["dispatch"]["enabled"])
                                self.assertEqual(active['dispatch']['reason'], 'resource_busy')
                                fake.rows[rid].update(state="completed", result="ORCA_READ_OK")
                                _, complete = http(app, "/api/orca")
                                row = next(r for r in complete["executions"] if r["task_id"] == body["task_id"])
                                self.assertEqual((row["agent"], row["state"], row["terminal_state"]),
                                                 (agent, "completed", "released"))
                                self.assertEqual(row.get("result"), "ORCA_READ_OK")
                                self.assertEqual({r["state"] for r in complete["coordination"]["leases"]}, {"released"})
                                print(f"SIMULATED {agent}: create/start/execution/released/replay; result=visible")
            self.assertEqual(len(fake.calls), 12)


if __name__ == "__main__":
    unittest.main(verbosity=2)
