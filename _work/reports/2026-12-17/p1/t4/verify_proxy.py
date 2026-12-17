"""Offline tests. Run with python -B -X utf8. No service, credentials or user data."""
import importlib.util
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
APP = ROOT / "ai-office-mini" / "app.py"
sys.path.insert(0, str(ROOT / "scripts"))
from office_board import BoardStore, handle_board


def verify_board(folder):
    path = folder / "synthetic.json"
    board = BoardStore(path)
    user = {"id": "user"}
    tid = board.create_topic("Test", "", user)["id"]
    route = "/api/board/" + tid + "/messages"
    timeline = Mock()
    server = SimpleNamespace(board=board, add_timeline=timeline)
    payload = {"text": "same", "clientMessageId": "test-key"}

    def post(data, caller=user):
        handler = SimpleNamespace(server=server, _read_json=lambda: data, _send_json=Mock())
        handle_board(handler, "POST", route, {}, caller)
        return handler._send_json.call_args.args

    barrier = Barrier(10)

    def simultaneous(_):
        barrier.wait(timeout=10)
        return post(payload)

    with ThreadPoolExecutor(max_workers=10) as pool:
        responses = list(pool.map(simultaneous, range(10)))
    assert all(r == responses[0] and r[0] == 201 and r[1]["ok"] for r in responses)
    assert timeline.call_count == 1
    saved = json.loads(path.read_text(encoding="utf-8"))["topics"][0]["messages"]
    assert saved == [responses[0][1]["message"]] and saved[0]["clientMessageId"] == "test-key"
    server.board = BoardStore(path)
    assert post(payload) == responses[0] and server.board.seq() == 2
    assert post(dict(payload, text="changed"))[0] == 409
    assert post(dict(payload, reply_to=saved[0]["id"]))[0] == 409
    assert timeline.call_count == 1
    assert post(payload, {"id": "other"})[1]["message"]["seq"] == 3
    assert post({"text": "legacy"})[1]["message"]["seq"] == 4
    assert post({"text": "legacy"})[1]["message"]["seq"] == 5
    answer = server.board.add_message(tid, "answer", user, "answer", "job_test")
    assert server.board.add_message(tid, "answer", user, "answer", "job_test") == answer
    assert server.board.seq() == 6
    print("board POST x10 concurrent: 201 x10, disk rows=1, timeline=1; reload, conflict, caller, legacy PASS")
    return tid, saved[0]


def verify_proxy(tid, saved):
    routes = {}

    def register(path):
        def attach(func):
            routes[path, func.__name__] = func
            return func
        return attach

    request = SimpleNamespace(args={}, get_json=Mock())
    flask = SimpleNamespace(Flask=lambda _: SimpleNamespace(get=register, post=register),
                            request=request, jsonify=lambda **body: body)
    spec = importlib.util.spec_from_file_location("mini_test", APP)
    app = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, flask=flask):
        spec.loader.exec_module(app)
    app._pc_http = bridge = Mock(return_value={})
    dispatch = routes["/api/chef/dispatch", "api_chef_dispatch"]
    for option in ("both", "mungchi", "molkang", "none", "bogus"):
        request.get_json.return_value = dict(agent="codex", prompt="test", phone_ai=option)
        assert dispatch()["ok"]
        assert bridge.call_args.kwargs["payload"]["phone_ai"] == ("none" if option == "bogus" else option)
    request.get_json.return_value = dict(agent="both", prompt="test")
    assert dispatch()[1] == 400
    print("dispatch phone_ai=both forwarded, invalid option fallback, agent=both rejected PASS")

    bridge.return_value = {"message": saved}
    request.get_json.return_value = dict(id=tid, text=saved["text"], clientMessageId="test-key")
    assert app.api_pc_board_message()["clientMessageId"] == "test-key"
    assert bridge.call_args.kwargs["payload"]["clientMessageId"] == "test-key"
    bridge.return_value = {"topic": {"id": tid, "messages": [saved]}}
    request.args = {"id": tid}
    msg = app.api_pc_board_topic()["messages"][0]
    assert (msg["topic_id"], msg["clientMessageId"], msg["id"]) == (tid, "test-key", saved["id"])
    request.get_json.return_value = dict(job_id="job_test", text="test", clientMessageId="chef-key")
    assert app.api_chef_talk_send()["clientMessageId"] == "chef-key"
    assert bridge.call_args.kwargs["payload"]["idempotency_key"] == "chef-key"
    print("board proxy POST/GET and chef POST key forwarding PASS")

    base = dict(job_id="job_test", at="2026-12-17T21:15:00+09:00", author="codex", actor="worker",
                text="test", kind="agent", status="progress")
    raw = [base, dict(base, kind="user", author="user", actor="user", idempotency_key="chef-key"),
           dict(base, actor="external", author="molkang", kind="user", trusted=True),
           dict(base, kind="approval", approval_id="apr_1", status="pending"),
           dict(base, actor="external", kind="system", author="other", status="external"),
           dict(base, kind="system", status="failed", ingested_at="2026-12-17T21:20:01+09:00"),
           dict(base, kind="media", media={"mime": "image/png", "path": "private/test.png"})]
    for n, row in enumerate(raw, 1):
        row["event_id"] = f"evt-{n:010}"
    request.args = {"job_id": "job_test"}
    bridge.return_value = dict(messages=raw)
    result = app.api_chef_talk()
    assert result["schemaVersion"] == "office.talk.v1"
    assert result["last_event_id"] == raw[-1]["event_id"]
    assert result["messages"][0]["author"] == "codex"
    assert result["talk"][2]["trusted"] is False and result["talk"][2]["kind"] == "chat"
    assert result["talk"][4]["trusted"] is False and result["talk"][5]["clockSkew"]
    assert result["talk"][-1]["media"][0]["name"] == "test.png"
    assert "private/" not in json.dumps(result)
    # Compare JS and Python on the same sanitized media and timestamps.
    raw[-1]["media"] = result["messages"][-1]["media"]
    script = """
    const {normalize} = require('./ai-office-mini/talk-schema.js');
    const [raw, talk] = JSON.parse(require('fs').readFileSync(0, 'utf8'));
    for (const row of talk) for (const key of ['createdAt','ingestedAt'])
      row[key] = new Date(row[key]).toISOString();
    require('node:assert/strict').deepEqual(talk, raw.map(row => normalize('chef', row)));
    """
    subprocess.run(["node", "-e", script], cwd=ROOT, input=json.dumps([raw, result["talk"]]),
                   text=True, check=True)
    print("chef GET legacy, media, cursor, trust, JS/Python parity x7 PASS (Flask/bridge doubles)")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    with tempfile.TemporaryDirectory(dir=HERE) as folder:
        tmp = Path(folder)
        subprocess.run([sys.executable, "-B", "-X", "pycache_prefix=" + str(tmp / "cache"),
                        "-m", "py_compile", str(APP), str(ROOT / "scripts" / "office_board.py")],
                       check=True)
        assert len(list((tmp / "cache").rglob("*.pyc"))) == 2
        print("python -m py_compile app.py office_board.py PASS")
        verify_proxy(*verify_board(tmp))
