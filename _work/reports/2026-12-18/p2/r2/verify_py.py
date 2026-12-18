"""Independent P2-r2 Python verification (zero bytecode writes)."""
import ast
import json
import os
import re
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.dont_write_bytecode = True
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

ROOT = Path(__file__).resolve().parents[5]
MINI = ROOT / "ai-office-mini"
SCRIPTS = ROOT / "scripts"

results = {"ast": {}, "css": {}, "app_routes": {}, "outbox": {}, "board": {}, "mailbox": {}, "chef_proxy": {}, "errors": []}

# 1. AST parse check (no py_compile -> no __pycache__)
for rel in ["ai-office-mini/app.py", "scripts/office_board.py"]:
    p = ROOT / rel
    src = p.read_text(encoding="utf-8")
    ast.parse(src, filename=str(p))
    results["ast"][rel] = {"ok": True, "lines": len(src.splitlines())}

# 2. CSS static token audit
for rel in ["ai-office-mini/chef.css", "ai-office-mini/talkroom.css"]:
    txt = (ROOT / rel).read_text(encoding="utf-8")
    # Strip block comments before scanning
    clean = re.sub(r"/\*.*?\*/", "", txt, flags=re.S)
    hexes = re.findall(r"#[0-9a-fA-F]{3,8}\b", clean)
    pvars = re.findall(r"var\(--p-[a-z0-9-]+\)", clean)
    results["css"][rel] = {"raw_hex_count": len(hexes), "raw_hex": hexes, "primitive_var_count": len(pvars), "primitive_vars": pvars}

# Check tokens.css 3-layer separation (component section must not have raw hex or --p-*)
tok_txt = (MINI / "tokens.css").read_text(encoding="utf-8")
comp_start = tok_txt.find("3. COMPONENT LAYER")
comp_end = tok_txt.find("2b. SEMANTIC LAYER")
comp_sec = re.sub(r"/\*.*?\*/", "", tok_txt[comp_start:comp_end], flags=re.S) if comp_start >= 0 and comp_end > comp_start else ""
results["css"]["ai-office-mini/tokens.css#component"] = {
    "raw_hex_count": len(re.findall(r"#[0-9a-fA-F]{3,8}\b", comp_sec)),
    "primitive_var_count": len(re.findall(r"var\(--p-[a-z0-9-]+\)", comp_sec)),
}

# 3. Runtime tests of app.py & office_board.py with Flask shim
sys.path[:0] = [str(SCRIPTS), str(MINI)]
from office_board import BoardStore, BoardError

class FakeResponse(dict):
    def __init__(self, **kw):
        super().__init__(**kw)
        self.headers = {}

class FakeFlask:
    def __init__(self, name):
        self.routes = []
    def _reg(self, method, path):
        key = (method, path)
        assert key not in self.routes, f"Duplicate route {key}"
        self.routes.append(key)
        return lambda fn: fn
    def get(self, path): return self._reg("GET", path)
    def post(self, path): return self._reg("POST", path)
    def route(self, path, methods=("GET",)):
        for m in methods:
            assert (m, path) not in self.routes
            self.routes.append((m, path))
        return lambda fn: fn

req_state = {"json": None, "args": {}}
fake_request = SimpleNamespace(
    get_json=lambda **kw: req_state["json"],
    args=SimpleNamespace(get=lambda k, d="": req_state["args"].get(k, d)),
)
sys.modules["flask"] = SimpleNamespace(Flask=FakeFlask, jsonify=FakeResponse, request=fake_request)
import app

route_set = set(app.app.routes)
expected_existing = {
    ("GET", "/api/pc/live"), ("GET", "/api/pc/ext"), ("GET", "/api/pc/board"),
    ("POST", "/api/pc/board/message"), ("GET", "/api/chef/sync"), ("GET", "/api/chef/talk"),
    ("POST", "/api/chef/talk"), ("POST", "/api/chef/approve"), ("POST", "/api/chef/reject"),
}
expected_new = {
    ("GET", "/api/talk/mailbox"), ("POST", "/api/talk/outbox"), ("GET", "/api/talk/outbox"),
    ("GET", "/api/chef/jobs"), ("GET", "/api/chef/events"),
}
results["app_routes"] = {
    "total_routes": len(app.app.routes),
    "existing_preserved": expected_existing.issubset(route_set),
    "new_present": expected_new.issubset(route_set),
    "chef_allow_get_jobs": app._chef_allow_get("/api/chef/jobs"),
    "chef_allow_get_events": app._chef_allow_get("/api/chef/events"),
    "chef_allow_get_blocked": not app._chef_allow_get("/api/secret"),
    "chef_allow_post_talk": app._chef_allow_post("/api/chef/talk"),
    "chef_allow_post_blocked": not app._chef_allow_post("/api/chef/delete"),
    "chef_limits": {
        "CHEF_JOBS_MAX": app.CHEF_JOBS_MAX,
        "CHEF_EVENTS_MAX": app.CHEF_EVENTS_MAX,
        "CHEF_MSGS_MAX": app.CHEF_MSGS_MAX,
        "CHEF_THREADS_MAX": app.CHEF_THREADS_MAX,
    },
}

# 4. Outbox idempotency 10x + conflict 409 + validation 400
real_connect = sqlite3.connect
mem_uri = "file:r2_outbox_test?mode=memory&cache=shared"
keeper = real_connect(mem_uri, uri=True)
app.DATA_DIR = Path(__file__).parent  # never touches real data/
with patch.object(sqlite3, "connect", lambda path: real_connect(mem_uri, uri=True)):
    req_state["json"] = {"idempotency_key": "idem-r2-1", "target": "mailbox", "text": "@말랑 10회 테스트", "origin_uid": "board:bm_abc"}
    ids = []
    for _ in range(10):
        res = app.api_talk_enqueue()
        assert isinstance(res, FakeResponse) and res["ok"] is True
        ids.append(res["item"]["id"])
    listed = app.api_talk_outbox()
    assert listed["ok"] is True and len(listed["items"]) == 1 and len(set(ids)) == 1
    assert listed["items"][0]["origin_uid"] == "board:bm_abc" and listed["items"][0]["status"] == "queued"
    # Same key, different text -> 409
    req_state["json"] = {"idempotency_key": "idem-r2-1", "target": "mailbox", "text": "변조된 글", "origin_uid": "board:bm_abc"}
    conflict_res, conflict_code = app.api_talk_enqueue()
    assert conflict_code == 409 and conflict_res["reason"] == "idempotency_conflict"
    # Bad target -> 400
    req_state["json"] = {"idempotency_key": "idem-r2-2", "target": "board", "text": "hi"}
    bad_res, bad_code = app.api_talk_enqueue()
    assert bad_code == 400 and bad_res["reason"] == "bad_target"
    results["outbox"] = {"post_10_stored_rows": len(listed["items"]), "unique_ids": len(set(ids)), "conflict_409": conflict_code, "bad_target_400": bad_code}
keeper.close()

# 5. BoardStore + app.py proxy idempotency 10x + conflict 409
board = BoardStore()
caller = {"id": "user", "name": "나"}
topic_id = board.create_topic("R2 검수 안건", "", caller)["id"]
def fake_pc_http(path, timeout=7.0, method="GET", payload=None, allow=None):
    assert path == f"/api/board/{topic_id}/messages"
    msg = board.add_message(topic_id, payload["text"], caller, reply_to=payload.get("reply_to"), client_message_id=payload.get("clientMessageId"))
    return {"message": msg}

with patch.object(app, "_pc_http", fake_pc_http):
    req_state["json"] = {"id": topic_id, "text": "@4대장 10회 보드 테스트", "clientMessageId": "cmid-r2-10"}
    resp_ids = []
    for _ in range(10):
        res = app.api_pc_board_message()
        assert res["ok"] is True and res["clientMessageId"] == "cmid-r2-10"
        resp_ids.append(res["id"])
    msgs = board.get_topic(topic_id)["messages"]
    assert len(msgs) == 1 and len(set(resp_ids)) == 1
    # Conflict check on BoardStore directly
    conflict_raised = False
    try:
        board.add_message(topic_id, "다른 내용", caller, client_message_id="cmid-r2-10")
    except BoardError as e:
        conflict_raised = (e.code == "idempotency_conflict" and e.status == 409)
    assert conflict_raised
    results["board"] = {"post_10_stored_rows": len(msgs), "unique_ids": len(set(resp_ids)), "conflict_409": conflict_raised}

# 6. Mailbox read-only, 90s cache, trusted=False, clockSkew, 429 Retry-After & jitter backoff
app._mail.update(rows=[], synced=0, next_try=0, failures=0, code=0)
gog_calls = []
def mock_run_ok(cmd, **kw):
    gog_calls.append(cmd)
    assert cmd[:4] == ["gog", "--readonly", "sheets", "get"]
    return {"values": [
        ["시각", "발신", "수신", "본문", "상태", "origin_uid"],
        ["2026-01-01T10:00:00+09:00", "말랑이", "뭉치", "승인", "읽음", "board:bm_999"],
        ["2026-12-18T10:35:00+09:00", "뭉치", "말랑이", "안부 전달", "읽음", ""],
    ]}, None

with patch.object(app, "_run", mock_run_ok):
    r1, c1 = app.api_talk_mailbox()
    r2, c2 = app.api_talk_mailbox()
    assert c1 == 200 and c2 == 200 and len(gog_calls) == 1
    assert len(r1["rows"]) == 2
    assert r1["rows"][0]["trusted"] is False and r1["rows"][0]["kind"] == "chat"
    assert r1["rows"][0]["clockSkew"] is True and r1["rows"][0]["timeLabel"] == "시각 불일치"
    assert r1["rows"][0]["origin_uid"] == "board:bm_999"
    assert r1["rows"][1]["author"]["id"] == "mungchi" and r1["rows"][1]["trusted"] is False

# Test 429 with explicit Retry-After
app._mail["next_try"] = 0
with patch.object(app, "_run", lambda *a, **k: (None, "HTTP 429 Quota exceeded Retry-After: 23")):
    r3, c3 = app.api_talk_mailbox()
    assert c3 == 429 and r3["ok"] is False and len(r3["rows"]) == 2
    ra_explicit = int(r3.headers["Retry-After"])
    assert 20 <= ra_explicit <= 24

# Test 429 without Retry-After (exponential backoff step 1 -> 15s ±20% = 12..18s)
app._mail["next_try"] = 0
with patch.object(app, "_run", lambda *a, **k: (None, "429 resource_exhausted")):
    r4, c4 = app.api_talk_mailbox()
    assert c4 == 429 and len(r4["rows"]) == 2
    ra_backoff = int(r4.headers["Retry-After"])
    assert 11 <= ra_backoff <= 19

results["mailbox"] = {
    "gog_calls_on_2_reads": len(gog_calls),
    "readonly_flag": gog_calls[0][1] == "--readonly",
    "external_trusted": r1["rows"][0]["trusted"],
    "external_kind": r1["rows"][0]["kind"],
    "clock_skew": r1["rows"][0]["clockSkew"],
    "retry_after_explicit": ra_explicit,
    "retry_after_backoff_step1": ra_backoff,
    "stale_rows_kept_on_429": len(r4["rows"]),
}

# 7. Chef proxy endpoints (/api/chef/jobs, /api/chef/events)
req_state["args"] = {"job_id": "bad id!"}
bad_ev, bad_ev_code = app.api_talk_events()
assert bad_ev_code == 400
def mock_chef_pc(path, timeout=4.5, allow=None):
    assert allow is app._chef_allow_get and allow(path.split("?")[0])
    if path == "/api/chef/jobs":
        return {"jobs": [{"job_id": f"job_{i:012x}", "title": f"J{i}", "status": "done", "created_at": "2026-12-18T00:00:00Z"} for i in range(12)]}
    if path.startswith("/api/chef/events"):
        return {"events": [{"event_id": f"evt-{i:010d}", "job_id": "job_1", "event_type": "task.progress", "server_time": "2026-12-18T00:00:00Z", "payload": {"message": "ok"}} for i in range(70)]}
    if path.startswith("/api/chef/state"):
        return {"approvals": [{"approval_id": f"ap_{i}", "status": "pending", "summary": "ok", "created_at": "2026-12-18T00:00:00Z"} for i in range(10)]}
    raise AssertionError(path)

with patch.object(app, "_pc_http", mock_chef_pc):
    jobs_res = app.api_talk_jobs()
    req_state["args"] = {"job_id": "job_1"}
    ev_res = app.api_talk_events()
    assert len(jobs_res["jobs"]) == app.CHEF_JOBS_MAX
    assert len(ev_res["events"]) == app.CHEF_EVENTS_MAX
    assert len(ev_res["approvals"]) == 6
    results["chef_proxy"] = {
        "bad_job_id_400": bad_ev_code,
        "jobs_capped": len(jobs_res["jobs"]),
        "events_capped": len(ev_res["events"]),
        "approvals_capped": len(ev_res["approvals"]),
    }

print(json.dumps(results, ensure_ascii=False, indent=2))
