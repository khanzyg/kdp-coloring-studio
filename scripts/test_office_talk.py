"""우체통·전송 대기열을 임시 폴더와 임시 포트의 실제 브리지에서 검증한다."""
import io
import json
import os
import sys
import tempfile
import threading
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import office_routes
import office_talk as talk
import pc_office_server as bridge

ROW = {"schemaVersion": "office.talk.v1", "id": "mailbox:1", "source": "mailbox",
       "author": {"id": "muse", "colorToken": "--id-muse"}, "text": "안녕",
       "createdAt": "2026-12-18T10:00:00+09:00", "syncState": "synced"}
MSG = {"target": "mailbox", "text": " 안녕 ", "idempotency_key": "pc:1_A.b-c"}
MAIL = "/api/talk/mailbox"
OUT = "/api/talk/outbox"
ROUTES = [
    ("GET", MAIL, "route_talk_mailbox"),
    ("POST", MAIL + "/sync", "route_talk_mailbox_sync"),
    ("GET", OUT, "route_talk_outbox"),
    ("POST", OUT, "route_talk_outbox_post"),
    ("POST", OUT + "/done", "route_talk_outbox_done"),
]


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.store = talk.TalkStore(data_dir=self.root)

    def error(self, code, operation, body, status=400):
        with self.assertRaises(talk.TalkError) as caught:
            operation(self.store, body)
        self.assertEqual((caught.exception.code, caught.exception.status), (code, status))

    def test_directory_priority_and_lazy_creation(self):
        with patch.dict(os.environ, MUNCHI_TALK_DIR=""):
            store = talk.TalkStore(root=self.root)
            self.assertEqual(store.data_dir, self.root / "_work" / "office_talk")
            self.assertFalse(store.data_dir.exists())
        with patch.dict(os.environ, MUNCHI_TALK_DIR=str(self.root)):
            self.assertEqual(talk.TalkStore().data_dir, self.root)
            self.assertEqual(talk.TalkStore(data_dir=self.root / "other").data_dir, self.root / "other")

    def test_mailbox_roundtrip_and_refresh(self):
        self.assertEqual(talk.get_mailbox(self.store),
                         {"ok": True, "rows": [], "syncedAt": 0, "source": "cache"})
        with patch.object(talk.time, "time", return_value=123.5):
            self.assertEqual(talk.sync_mailbox(self.store, [ROW]),
                             {"ok": True, "count": 1, "syncedAt": 123.5})
        self.assertEqual(talk.get_mailbox(self.store),
                         {"ok": True, "rows": [ROW], "syncedAt": 123.5, "source": "cache"})
        self.assertGreater(talk.sync_mailbox(self.store, [])["syncedAt"], 123.5)
        self.assertEqual(talk.get_mailbox(self.store)["rows"], [])

    def test_row_count_limit(self):
        self.assertEqual(talk.sync_mailbox(self.store, [ROW] * 200)["count"], 200)
        self.error("bad_rows", talk.sync_mailbox, [ROW] * 201)
        self.assertEqual(len(talk.get_mailbox(self.store)["rows"]), 200)

    def test_invalid_rows(self):
        for rows in (None, {}, [1], [{"source": "mailbox", "text": ""}],
                     [{"id": "a", "text": ""}], [dict(ROW, text=1)],
                     [dict(ROW, text="x" * 4001)], [dict(ROW, text="\ud800")],
                     [dict(ROW, extra=float("nan"))]):
            self.error("bad_rows", talk.sync_mailbox, rows)

    def test_utf8_bytes_limit(self):
        row = dict(ROW, text="가" * 4000)
        talk.sync_mailbox(self.store, [row])
        self.error("bad_rows", talk.sync_mailbox, [row] * 35)

    def test_mailbox_prose_mentioning_credentials_words_is_stored(self):
        # 2026-12-18 실서버: 'Bearer fetch' 한 줄 때문에 75행 배치 전체가 400 bad_rows 였다.
        rows = [dict(ROW, id="mailbox:158",
                     text="원격 미디어는 URL 직접 삽입 금지·Bearer fetch→blob 경로로 가야 한다"),
                dict(ROW, id="mailbox:214", text="Token = 헤더로 보낸다, password=없음")]
        self.assertEqual(talk.sync_mailbox(self.store, rows)["count"], 2)
        self.assertEqual(talk.get_mailbox(self.store)["rows"], rows)

    def test_mailbox_still_rejects_credential_keys_and_secret_values(self):
        for extra in ({"author": {"apiKey": "x"}}, {"Authorization": "x"},
                      {"meta": [{"refresh_token": "x"}]}, {"text": "키는 sk-" + "a" * 24}):
            self.error("bad_rows", talk.sync_mailbox, [dict(ROW, **extra)])
        self.assertEqual(list(self.root.iterdir()), [])
        self.error("bad_message", talk.enqueue_outbox, dict(MSG, text="Bearer fetch 경로"))

    def test_enqueue_fifo_and_limit(self):
        first = talk.enqueue_outbox(self.store, MSG)["item"]
        self.assertRegex(first["id"], "^tout_[a-f0-9]{12}$")
        self.assertTrue(first["created_at"].endswith("+09:00"))
        self.assertEqual((first["status"], first["text"]), ("queued", "안녕"))
        rest = [dict(first, id=f"tout_{i}", idempotency_key=str(i)) for i in range(100)]
        self.store.write("outbox.json", [first] + rest)
        self.assertEqual(talk.list_outbox(self.store)["items"], [first] + rest[:99])

    def test_duplicate_and_conflict(self):
        first = talk.enqueue_outbox(self.store, MSG)
        self.assertEqual(talk.enqueue_outbox(self.store, dict(MSG, text="안녕")), first)
        for field in ("text", "reply_to", "origin_uid"):
            self.error("idempotency_conflict", talk.enqueue_outbox, dict(MSG, **{field: "new"}), 409)
        self.assertEqual(talk.list_outbox(self.store)["items"], [first["item"]])

    def test_concurrent_duplicate_and_unique_keys(self):
        def send(key):
            return talk.enqueue_outbox(self.store, dict(MSG, idempotency_key=str(key)))["item"]["id"]
        with ThreadPoolExecutor(max_workers=8) as pool:
            ids = list(pool.map(send, list(range(12)) * 3))
        self.assertEqual(len(set(ids)), 12)
        self.assertEqual(len(talk.list_outbox(self.store)["items"]), 12)

    def test_bad_target(self):
        for body in ({}, dict(MSG, target="board"), None):
            self.error("bad_target", talk.enqueue_outbox, body)

    def test_message_bounds(self):
        for key in (None, "", "a b", "한글", "a" * 121, "a\n"):
            self.error("bad_message", talk.enqueue_outbox, dict(MSG, idempotency_key=key))
        for text in (None, [], " \t ", "x" * 8001, "\ud800"):
            self.error("bad_message", talk.enqueue_outbox, dict(MSG, text=text))
        for field in ("reply_to", "origin_uid"):
            for value in (1, "x" * 161):
                self.error("bad_message", talk.enqueue_outbox, dict(MSG, **{field: value}))
        talk.enqueue_outbox(self.store, dict(MSG, text="x" * 8000, idempotency_key="a" * 120,
                                             reply_to="r" * 160, origin_uid="o" * 160))

    def test_done_by_id_or_key_and_replay(self):
        for field in ("id", "idempotency_key"):
            body = dict(MSG, idempotency_key=field)
            item = talk.enqueue_outbox(self.store, body)["item"]
            selector = {field: item[field]}
            result = talk.mark_outbox_done(self.store, selector)
            self.assertEqual(result["item"]["status"], "delivered")
            self.assertTrue(result["item"]["delivered_at"].endswith("+09:00"))
            self.error("not_found", talk.mark_outbox_done, selector, 404)
            self.assertEqual(talk.enqueue_outbox(self.store, body), result)
            self.assertEqual(talk.list_outbox(self.store)["items"], [])
        self.error("bad_message", talk.mark_outbox_done, {})
        self.error("bad_message", talk.mark_outbox_done, {"id": "x", "idempotency_key": "y"})

    def test_retention_by_delivery_order_preserves_queue(self):
        item = talk.enqueue_outbox(self.store, MSG)["item"]
        other = dict(item, id="wait", idempotency_key="wait")
        old = [dict(item, status="delivered", id=str(i), idempotency_key=str(i)) for i in range(500)]
        self.store.write("outbox.json", [item, other] + old)
        done = talk.mark_outbox_done(self.store, {"id": item["id"]})["item"]
        saved = self.store.read("outbox.json", [])
        self.assertEqual(saved, [other] + old[1:] + [done])
        self.assertEqual(len({row["id"] for row in saved}), len(saved))

    def test_retention_keeps_500_unique_delivered(self):
        # S1-B1: 보존 한도 직전(499건)에서 완료하면 중복 없이 정확히 500건이 남아야 한다.
        item = talk.enqueue_outbox(self.store, MSG)["item"]
        old = [dict(item, status="delivered", id=str(i), idempotency_key=str(i)) for i in range(499)]
        self.store.write("outbox.json", old + [item])
        done = talk.mark_outbox_done(self.store, {"id": item["id"]})["item"]
        self.assertEqual(self.store.read("outbox.json", []), old + [done])

    def test_done_stores_each_item_once(self):
        # S1-B1 회귀: 완료 항목이 2벌 저장되면 보존 한도가 반감되고 재전송이 다시 대기열에 쌓인다.
        done = []
        for count in range(1, 301):
            body = dict(MSG, idempotency_key=f"k{count}")
            talk.enqueue_outbox(self.store, body)
            done.append(talk.mark_outbox_done(self.store, {"idempotency_key": f"k{count}"})["item"])
            if count in (1, 2, 300):
                saved = self.store.read("outbox.json", [])
                self.assertEqual(len(saved), count)
                self.assertEqual(len({row["idempotency_key"] for row in saved}), count)
        self.assertEqual(talk.enqueue_outbox(self.store, dict(MSG, idempotency_key="k1"))["item"], done[0])
        self.assertEqual(talk.list_outbox(self.store)["items"], [])
        self.assertEqual(len(self.store.read("outbox.json", [])), 300)

    def test_shape_corrupt_files_are_storage_failed(self):
        # S1-N1: 루트 타입만 맞는 손상 파일도 KeyError(500) 대신 507 로 처리한다.
        for raw in (b"{}", b'{"rows": 1, "syncedAt": 0}', b'{"rows": []}'):
            (self.root / "mailbox.json").write_bytes(raw)
            self.error("storage_failed", lambda store, _: talk.get_mailbox(store), None, 507)
        for raw in (b"[{}]", b"[1]", b'[{"status": "queued"}]'):
            (self.root / "outbox.json").write_bytes(raw)
            self.error("storage_failed", lambda store, _: talk.list_outbox(store), None, 507)
            self.error("storage_failed", talk.enqueue_outbox, MSG, 507)
            self.error("storage_failed", talk.mark_outbox_done, {"id": "x"}, 507)
            self.assertEqual((self.root / "outbox.json").read_bytes(), raw)

    def test_row_id_and_source_must_be_nonempty_str(self):
        # S1-N2
        for field in ("id", "source"):
            for value in (None, 123, [], "", "  "):
                self.error("bad_rows", talk.sync_mailbox, [dict(ROW, **{field: value})])

    def test_talk_posts_are_json_only(self):
        # S1-N3
        self.assertLessEqual({MAIL + "/sync", OUT, OUT + "/done"}, bridge.JSON_ONLY_PATHS)

    def test_restart(self):
        talk.sync_mailbox(self.store, [ROW])
        item = talk.enqueue_outbox(self.store, MSG)["item"]
        fresh = talk.TalkStore(data_dir=self.root)
        self.assertEqual(talk.get_mailbox(fresh)["rows"], [ROW])
        self.assertEqual(talk.list_outbox(fresh)["items"], [item])

    def test_failed_replace_preserves_original_and_cleans_temp(self):
        first = talk.enqueue_outbox(self.store, MSG)["item"]
        with patch.object(talk.os, "replace", side_effect=OSError):
            self.error("storage_failed", talk.mark_outbox_done, {"id": first["id"]}, 507)
        self.assertEqual(talk.list_outbox(self.store)["items"], [first])
        self.assertEqual([p.name for p in self.root.iterdir()], ["outbox.json"])

    def test_routes_and_extension(self):
        groups = office_routes.table_by_group()
        self.assertEqual(set(groups), {"system", "ui", "jobs", "projects", "inbox", "settings",
                                       "chef", "talk"})
        self.assertEqual(groups["talk"], [f"{method} {path}" for method, path, _ in ROUTES])
        for method, path, handler in ROUTES:
            route, args = office_routes.resolve(method, path)
            self.assertEqual((route.handler, route.group, route.public, route.with_query, args),
                             (handler, "talk", False, False, []))
        self.assertEqual(office_routes.resolve("GET", "/api/chef/health")[0].handler, "_handle_chef")
        self.assertIsNone(office_routes.resolve("GET", "/api/board")[0])  # 확장 경로


class BridgeTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.directory = root / "talk"
        self.logs = self.enterContext(redirect_stderr(io.StringIO()))
        self.auth = uuid.uuid4().hex
        with patch.dict(os.environ, MUNCHI_TALK_DIR=str(self.directory)):
            self.server = bridge.OfficeBridgeServer(
                ("127.0.0.1", 0), bridge.BridgeHandler, token=self.auth, presets={},
                token_file=None, state_file=None, tunnel_file=None, inbox_dir=root / "inbox",
                chef_state_dir=root / "chef", save_minutes_enabled=False)
        self.addCleanup(self.server.server_close)
        worker = threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 2)
        self.addCleanup(self.server.shutdown)

    def request(self, path, body=None, status=200, auth=True):
        headers = {"X-Forwarded-For": "192.0.2.1", "Content-Type": "application/json"}
        if auth:
            headers["Authorization"] = "Bearer " + self.auth
        conn = HTTPConnection(*self.server.server_address, timeout=5)
        try:
            conn.request("GET" if body is None else "POST", path,
                         None if body is None else json.dumps(body).encode(), headers)
            response = conn.getresponse()
            raw = response.read().decode()
            self.assertNotIn(self.auth, raw)
            self.assertEqual(response.status, status)
            return json.loads(raw)
        finally:
            conn.close()

    def test_auth_and_existing_board(self):
        for method, path, _ in ROUTES:
            self.request(path, None if method == "GET" else {}, 401, auth=False)
        self.assertFalse(self.directory.exists())
        self.assertEqual(self.request("/api/board")["topics"], [])

    def test_http_roundtrip_and_errors(self):
        self.assertEqual(self.request(MAIL + "/sync", {"rows": [ROW]})["count"], 1)
        self.assertEqual(self.request(MAIL)["rows"], [ROW])
        item = self.request(OUT, MSG)["item"]
        self.assertEqual(self.request(OUT)["items"], [item])
        for path, body, status, code in (
                (MAIL + "/sync", {"rows": [ROW] * 201}, 400, "bad_rows"),
                (OUT, dict(MSG, target="board"), 400, "bad_target"),
                (OUT, dict(MSG, text=""), 400, "bad_message"),
                (OUT, dict(MSG, text="다른 내용"), 409, "idempotency_conflict")):
            self.assertEqual(self.request(path, body, status), {"ok": False, "error": code})
        selector = {"id": item["id"]}
        self.assertEqual(self.request(OUT + "/done", selector)["item"]["status"], "delivered")
        self.assertEqual(self.request(OUT)["items"], [])
        self.assertEqual(self.request(OUT + "/done", selector, 404), {"ok": False, "error": "not_found"})

    def test_http_concurrent_retries_share_store(self):
        def send(_):
            return self.request(OUT, MSG)["item"]["id"]
        with ThreadPoolExecutor(max_workers=4) as pool:
            ids = list(pool.map(send, range(12)))
        self.assertEqual(len(set(ids)), 1)
        self.assertEqual([item["id"] for item in self.request(OUT)["items"]], [ids[0]])

    def test_no_credentials_in_files_responses_or_logs(self):
        marker = uuid.uuid4().hex
        results = [
            self.request(MAIL + "/sync", {"rows": [ROW], "token": marker}),
            self.request(OUT, dict(MSG, secret=marker)),
            self.request(MAIL + "/sync", {"rows": [dict(ROW, author={"apiKey": marker})]}, 400),
            self.request(OUT, dict(MSG, text="Bearer " + marker), 400),
            self.request(OUT, dict(MSG, text=self.auth), 400),
            self.request(MAIL), self.request(OUT),
        ]
        files = [p.read_text(encoding="utf-8") for p in self.directory.iterdir()]
        self.assertEqual(len(files), 2)
        for value in (self.auth, marker):
            self.assertNotIn(value, json.dumps(results) + "".join(files) + self.logs.getvalue())


if __name__ == "__main__":
    unittest.main()
