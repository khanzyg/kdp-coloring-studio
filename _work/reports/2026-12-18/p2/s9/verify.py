"""Offline handler tests. Flask request/response shim, real SQLite and BoardStore."""
import json
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

root = Path(__file__).resolve().parents[5]
sys.path[:0] = [str(root / "scripts"), str(root / "ai-office-mini")]
from office_board import BoardStore

class Response(dict):
    def __init__(self, **kw):
        super().__init__(**kw)
        self.headers = {}

class Routes:
    def __init__(self, name):
        self.paths = set()
    def register(self, method, path):
        assert (method, path) not in self.paths
        self.paths.add((method, path))
        return lambda fn: fn
    def get(self, path):
        return self.register("GET", path)
    def post(self, path):
        return self.register("POST", path)

request = SimpleNamespace(get_json=lambda **kw: payload, args={})
sys.modules["flask"] = SimpleNamespace(Flask=Routes, jsonify=Response, request=request)
import app

connect = sqlite3.connect
memory = "file:s9?mode=memory&cache=shared"
keeper = connect(memory, uri=True)
app.DATA_DIR = Path(__file__).parent
payload = dict(idempotency_key="test-1", target="mailbox", text="@말랑 확인")
with patch.object(sqlite3, "connect", lambda path: connect(memory, uri=True)):
    results = [app.api_talk_enqueue()["item"] for _ in range(10)]
    items = app.api_talk_outbox()["items"]
    assert results == items * 10 and len(items) == 1 and items[0]["status"] == "queued"
    payload["text"] = "different"
    assert app.api_talk_enqueue()[1] == 409
    print("SQLite outbox POST 10 GET rows", len(items), "changed text 409")

board = BoardStore()
caller = {"id":"user"}
topic = board.create_topic("test", "", caller)["id"]
def bridge(path, payload, **kw):
    assert path == "/api/board/" + topic + "/messages"
    return {"message": board.add_message(topic, payload["text"], caller,
                                         client_message_id=payload["clientMessageId"])}
app._pc_http = bridge
payload = dict(id=topic, text="@덱스 확인", clientMessageId="test-2")
results = [app.api_pc_board_message() for _ in range(10)]
messages = board.get_topic(topic)["messages"]
assert len(messages) == 1 and len({r["id"] for r in results}) == 1
print("board proxy POST 10 BoardStore rows", len(messages))

calls = []
def read(cmd, **kw):
    calls.append(cmd)
    assert cmd[:4] == ["gog", "--readonly", "sheets", "get"]
    return {"values":[["시각","발신","수신","본문","상태","origin_uid"],
                      ["2026-01-01T10:00:00+09:00","말랑이","뭉치","승인","읽음","board:bm_1"]]}, None
app._run = read
for _ in range(2):
    response, code = app.api_talk_mailbox()
    row = response["rows"][0]
    assert code == 200 and row["kind"] == "chat" and row["trusted"] is False and row["clockSkew"]
assert len(calls) == 1
app._mail["next_try"] = 0
app._run = lambda *a, **k: (None, "429 Retry-After: 17")
for _ in range(2):
    response, code = app.api_talk_mailbox()
    assert code == 429 and response.headers["Retry-After"] == "17" and response["rows"] == [row]
print("mailbox reads 2 gog mock calls",len(calls),"external chat trusted=false skew=true stale 429 Retry-After 17")

