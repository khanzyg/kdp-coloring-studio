"""외부 AI 참여 확장 테스트 — 개별 토큰·호출자 표시, 권한 등급, 공유 안건 보드.

기존 단일 토큰의 동작이 그대로인지(하위 호환)도 함께 확인한다.
"""
from __future__ import annotations

import http.client
import json
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import local_council  # noqa: E402
import office_board  # noqa: E402
import office_callers  # noqa: E402
import pc_office_server  # noqa: E402
from office_test_support import assert_private_file  # noqa: E402

LEGACY = "legacy-token-123456"
# 터널을 거쳐 온 요청처럼 보이게 한다(프록시 헤더가 있으면 '로컬 면제'가 꺼진다).
REMOTE = {"X-Forwarded-For": "203.0.113.9"}


class RegistryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="office-callers-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.path = self.tmp / ".office_callers.json"
        self.registry = office_callers.CallerRegistry(self.path)

    def test_empty_registry_knows_nobody(self) -> None:
        self.assertEqual(self.registry.entries(), [])
        self.assertIsNone(self.registry.identify("anything-at-all"))
        self.assertIsNone(office_callers.CallerRegistry(None).identify("x"))

    def test_add_stores_only_hash_and_private_file(self) -> None:
        token, err = self.registry.add("keyring", "키링", "🔑", "council")
        self.assertEqual(err, "")
        raw = self.path.read_text(encoding="utf-8")
        self.assertNotIn(token, raw)
        self.assertIn(office_callers.hash_token(token), raw)
        assert_private_file(self, self.path)
        caller = self.registry.identify(token)
        self.assertEqual((caller["id"], caller["name"], caller["icon"], caller["role"]),
                         ("keyring", "키링", "🔑", "council"))
        self.assertNotIn("token_sha256", office_callers.public_caller(caller))

    def test_rejects_reserved_duplicate_and_bad_values(self) -> None:
        for bad in ("mungchi", "pc", "codex", "K", "has space", ""):
            self.assertIsNone(self.registry.add(bad)[0], bad)
        self.assertIsNotNone(self.registry.add("muse")[0])
        self.assertIsNone(self.registry.add("muse")[0])
        self.assertIsNone(self.registry.add("other", role="admin")[0])

    def test_rotate_disable_remove(self) -> None:
        old, _ = self.registry.add("muse", "뮤즈", "🎨", "read")
        new, err = self.registry.rotate("muse")
        self.assertEqual(err, "")
        self.assertIsNone(self.registry.identify(old))
        self.assertEqual(self.registry.identify(new)["id"], "muse")
        self.assertEqual(self.registry.update("muse", enabled=False), "")
        self.assertIsNone(self.registry.identify(new))
        self.assertEqual(self.registry.update("muse", enabled=True, role="exec"), "")
        self.assertEqual(self.registry.identify(new)["role"], "exec")
        self.assertEqual(self.registry.remove("muse"), "")
        self.assertIsNone(self.registry.identify(new))
        self.assertNotEqual(self.registry.remove("muse"), "")

    def test_file_change_is_picked_up_without_restart(self) -> None:
        running = office_callers.CallerRegistry(self.path)   # 서버가 들고 있는 명부
        token, _ = self.registry.add("keyring")              # 명령줄에서 따로 등록
        self.assertEqual(running.identify(token)["id"], "keyring")

    def test_broken_file_fails_closed(self) -> None:
        token, _ = self.registry.add("keyring")
        self.path.write_text("{not json", encoding="utf-8")
        self.assertIsNone(self.registry.identify(token))
        self.assertTrue(self.registry.problems)

    def test_role_table(self) -> None:
        need = office_callers.required_role
        self.assertEqual(need("GET", "/jobs"), "read")
        self.assertEqual(need("GET", "/jobs/job_1"), "read")
        self.assertEqual(need("GET", "/api/live"), "read")
        self.assertEqual(need("GET", "/api/board/top_1"), "read")
        self.assertEqual(need("POST", "/run"), "council")
        self.assertEqual(need("POST", "/jobs/job_1/cancel"), "council")
        self.assertEqual(need("POST", "/api/board/top_1/messages"), "council")
        self.assertEqual(need("POST", "/api/inbox"), "council")
        self.assertEqual(need("POST", "/exec"), "exec")
        self.assertEqual(need("POST", "/api/projects"), "exec")
        self.assertEqual(need("POST", "/api/local-run"), "exec")
        self.assertEqual(need("POST", "/brand-new-write-path"), "exec")  # 표에 없는 쓰기는 닫힘
        self.assertIsNone(need("GET", "/nope"))
        allows = office_callers.role_allows
        self.assertTrue(allows("exec", "read") and allows("council", "council") and allows("read", None))
        self.assertFalse(allows("read", "council") or allows("council", "exec") or allows("bogus", "read"))

    def test_command_line(self) -> None:
        argv = ["--file", str(self.path)]
        self.assertEqual(office_callers.main(argv + ["add", "--id", "keyring", "--name", "키링",
                                                     "--role", "read"]), 0)
        self.assertEqual(office_callers.main(argv + ["role", "--id", "keyring", "--role", "council"]), 0)
        self.assertEqual(office_callers.main(argv + ["list"]), 0)
        self.assertEqual(office_callers.main(argv + ["remove", "--id", "nobody"]), 1)
        self.assertEqual(self.registry.get("keyring")["role"], "council")


class BoardStoreTests(unittest.TestCase):
    KEYRING = {"id": "keyring", "name": "키링", "icon": "🔑"}

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="office-board-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.path = self.tmp / ".office_board.json"
        self.board = office_board.BoardStore(self.path)

    def test_topic_and_messages_keep_author_and_sequence(self) -> None:
        topic = self.board.create_topic("  표지  색 정하기 ", "후보 3개", self.KEYRING)
        self.assertEqual(topic["title"], "표지 색 정하기")
        first = self.board.add_message(topic["id"], "1안 추천", {"id": "muse", "name": "뮤즈"})
        second = self.board.add_message(topic["id"], "동의", self.KEYRING, reply_to=first["id"])
        self.assertLess(topic["seq"], first["seq"])
        self.assertLess(first["seq"], second["seq"])
        full = self.board.get_topic(topic["id"])
        self.assertEqual([m["author"]["id"] for m in full["messages"]], ["muse", "keyring"])
        self.assertEqual(full["participants"], ["keyring", "muse"])
        self.assertEqual(full["body"], "후보 3개")
        self.assertEqual([m["id"] for m in self.board.get_topic(topic["id"], after=first["seq"])["messages"]],
                         [second["id"]])
        self.assertEqual(self.board.list_topics(since=second["seq"]), [])
        self.assertEqual(len(self.board.list_topics(since=first["seq"])), 1)

    def test_persists_privately_and_reloads(self) -> None:
        topic = self.board.create_topic("안건", None, self.KEYRING)
        self.board.add_message(topic["id"], "기록", self.KEYRING)
        assert_private_file(self, self.path)
        again = office_board.BoardStore(self.path)
        self.assertEqual(again.get_topic(topic["id"])["messages"][0]["text"], "기록")
        self.assertEqual(again.seq(), self.board.seq())

    def test_validation_and_closed_topic(self) -> None:
        with self.assertRaises(office_board.BoardError):
            self.board.create_topic("", None, self.KEYRING)
        with self.assertRaises(office_board.BoardError):
            self.board.create_topic("x" * 201, None, self.KEYRING)
        topic = self.board.create_topic("안건", None, self.KEYRING)
        with self.assertRaises(office_board.BoardError):
            self.board.add_message(topic["id"], "x" * 8001, self.KEYRING)
        with self.assertRaises(office_board.BoardError):
            self.board.add_message(topic["id"], "답", self.KEYRING, reply_to="bm_missing")
        with self.assertRaises(office_board.BoardError) as ctx:
            self.board.add_message("top_missing", "글", self.KEYRING)
        self.assertEqual(ctx.exception.status, 404)
        self.assertEqual(self.board.set_status(topic["id"], "closed", self.KEYRING)["status"], "closed")
        with self.assertRaises(office_board.BoardError) as ctx:
            self.board.add_message(topic["id"], "늦은 글", self.KEYRING)
        self.assertEqual(ctx.exception.status, 409)
        self.assertEqual(self.board.list_topics("open"), [])
        self.assertEqual(len(self.board.list_topics("all")), 1)
        self.board.set_status(topic["id"], "open", self.KEYRING)
        self.board.add_message(topic["id"], "다시", self.KEYRING)

    def test_failed_save_changes_nothing(self) -> None:
        topic = self.board.create_topic("안건", None, self.KEYRING)
        self.board.path = self.tmp / "missing-dir" / "board.json"
        with self.assertRaises(OSError):
            self.board.add_message(topic["id"], "저장 안 됨", self.KEYRING)
        self.assertEqual(self.board.get_topic(topic["id"])["message_count"], 0)

    def test_context_and_answers_from_the_four(self) -> None:
        topic = self.board.create_topic("표지 색", "후보 3개", self.KEYRING)
        self.board.add_message(topic["id"], "1안이 좋아요", self.KEYRING)
        text = self.board.context_text(topic["id"])
        self.assertIn("표지 색", text)
        self.assertIn("키링", text)
        self.assertIn("1안이 좋아요", text)
        self.assertIsNone(self.board.context_text("top_missing"))
        snapshot = {"job_id": "job_1", "board_id": topic["id"],
                    "answers": {"codex": "코덱스 의견", "claude": "", "grok": "그록 의견"}}
        authors = {"codex": {"id": "codex", "name": "코덱스"}, "grok": {"id": "grok", "name": "그록"}}
        self.assertEqual(office_board.post_job_answers(self.board, snapshot, authors), 2)
        messages = self.board.get_topic(topic["id"])["messages"]
        self.assertEqual([(m["author"]["id"], m["kind"], m["job_id"]) for m in messages[1:]],
                         [("codex", "answer", "job_1"), ("grok", "answer", "job_1")])
        self.assertEqual(office_board.post_job_answers(self.board, {"answers": {"codex": "x"}}, authors), 0)


class HttpTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="office-ext-http-"))
        self.registry = office_callers.CallerRegistry(self.tmp / ".office_callers.json")
        self.tokens = {
            "read": self.registry.add("muse", "뮤즈", "🎨", "read")[0],
            "council": self.registry.add("keyring", "키링", "🔑", "council")[0],
            "exec": self.registry.add("builder", "빌더", "🛠️", "exec")[0],
        }
        self.server = pc_office_server.OfficeBridgeServer(
            ("127.0.0.1", 0), pc_office_server.BridgeHandler, token=LEGACY,
            presets={key: dict(spec) for key, spec in local_council.CLI_PRESETS.items()},
            token_file=None, tunnel_file=None, state_file=None,
            projects=pc_office_server.ProjectRegistry(None, None),
            inbox_dir=self.tmp / "inbox",
            callers_file=self.tmp / ".office_callers.json",
            board_file=self.tmp / ".office_board.json")
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()
        self.addCleanup(self._stop)

    def _stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def call(self, method: str, path: str, token: str = "", body=None, remote: bool = True):
        headers = dict(REMOTE) if remote else {"X-Office-Client": "mungchi-office"}
        if token:
            headers["Authorization"] = "Bearer " + token
        payload = None
        if body is not None:
            payload = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        elif method == "POST":
            headers["Content-Length"] = "0"
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.request(method, path, body=payload, headers=headers)
            response = conn.getresponse()
            raw = response.read()
            return response.status, (json.loads(raw) if raw else {})
        finally:
            conn.close()

    # -- 하위 호환 ---------------------------------------------------------
    def test_legacy_token_behaves_as_before(self) -> None:
        self.assertEqual(self.call("GET", "/health")[0], 200)
        self.assertEqual(self.call("GET", "/jobs", LEGACY)[0], 200)
        self.assertEqual(self.call("GET", "/api/inbox", LEGACY)[0], 200)
        # 등급 검사를 지나 기존 본문 검증까지 간다(예전과 같은 오류 코드).
        self.assertEqual(self.call("POST", "/run", LEGACY, {})[1]["error"], "topic_required")
        self.assertEqual(self.call("POST", "/exec", LEGACY, {})[1]["error"], "bad_agent")
        status, data = self.call("GET", "/api/whoami", LEGACY)
        self.assertEqual((status, data["caller"]["id"], data["caller"]["role"]), (200, "mungchi", "exec"))

    def test_unknown_or_missing_token_is_still_401(self) -> None:
        self.assertEqual(self.call("GET", "/jobs")[0], 401)
        self.assertEqual(self.call("GET", "/jobs", "wrong-token-000000")[1]["error"], "unauthorized")
        self.assertEqual(self.call("GET", "/api/board")[0], 401)

    def test_live_and_job_payloads_keep_old_fields(self) -> None:
        status, live = self.call("GET", "/api/live", LEGACY)
        self.assertEqual(status, 200)
        for key in ("ok", "now", "server", "jobs", "job", "agents", "studio", "timeline", "inbox", "replies"):
            self.assertIn(key, live)
        self.assertEqual([c["id"] for c in live["callers"]], ["mungchi", "muse", "keyring", "builder"])
        self.assertEqual(live["board"]["topics"], [])

    # -- 호출자 식별 -------------------------------------------------------
    def test_each_token_is_its_own_caller(self) -> None:
        status, data = self.call("GET", "/api/whoami", self.tokens["council"])
        self.assertEqual(status, 200)
        self.assertEqual(data["caller"], {"id": "keyring", "name": "키링", "icon": "🔑", "role": "council"})
        roster = {c["id"]: c for c in self.call("GET", "/api/callers", self.tokens["read"])[1]["callers"]}
        self.assertTrue(roster["keyring"]["online"])
        self.assertEqual(roster["keyring"]["last_action"], "GET /api/whoami")
        self.assertFalse(roster["builder"]["online"])
        self.assertNotIn("token_sha256", json.dumps(roster))

    def test_disabled_caller_is_rejected(self) -> None:
        self.registry.update("keyring", enabled=False)
        self.assertEqual(self.call("GET", "/jobs", self.tokens["council"])[0], 401)

    def test_local_screen_is_pc_caller(self) -> None:
        status, data = self.call("GET", "/api/whoami", remote=False)
        self.assertEqual((status, data["caller"]["id"]), (200, "pc"))
        # PC 화면은 기존 토큰을 함께 보내지만, 그래도 뭉치가 아니라 PC 로 적힌다.
        local_with_token = self.call("GET", "/api/whoami", LEGACY, remote=False)[1]
        self.assertEqual(local_with_token["caller"]["id"], "pc")

    # -- 권한 등급 ---------------------------------------------------------
    def test_read_role_can_only_look(self) -> None:
        token = self.tokens["read"]
        for path in ("/jobs", "/api/live", "/api/inbox", "/api/board", "/api/projects"):
            self.assertEqual(self.call("GET", path, token)[0], 200, path)
        for path in ("/run", "/exec", "/api/board", "/api/inbox", "/api/mungchi-reply",
                     "/jobs/job_x/cancel"):
            status, data = self.call("POST", path, token, {"topic": "t", "text": "t", "title": "t"})
            self.assertEqual((status, data["error"]), (403, "forbidden_role"), path)
            self.assertEqual(data["caller"]["id"], "muse")

    def test_council_role_runs_meetings_but_not_exec(self) -> None:
        token = self.tokens["council"]
        self.assertEqual(self.call("POST", "/run", token, {})[1]["error"], "topic_required")
        for path in ("/exec", "/api/local-run", "/api/projects", "/api/local-cancel"):
            status, data = self.call("POST", path, token, {"agent": "codex", "prompt": "rm"})
            self.assertEqual((status, data["error"], data["required_role"]),
                             (403, "forbidden_role", "exec"), path)
        self.assertEqual(self.server.jobs.stats()["total"], 0)

    def test_exec_role_reaches_exec(self) -> None:
        self.assertEqual(self.call("POST", "/exec", self.tokens["exec"], {})[1]["error"], "bad_agent")

    def test_pc_settings_stay_local_only_for_every_token(self) -> None:
        for token in (LEGACY, self.tokens["exec"]):
            self.assertEqual(self.call("GET", "/api/ngrok-config", token)[0], 403)

    # -- 공유 보드 ---------------------------------------------------------
    def test_board_round_trip_between_callers(self) -> None:
        status, made = self.call("POST", "/api/board", self.tokens["council"],
                                 {"title": "표지 색 정하기", "body": "후보 3개"})
        self.assertEqual(status, 201)
        topic_id = made["topic"]["id"]
        self.assertEqual(made["topic"]["author"]["id"], "keyring")
        status, said = self.call("POST", f"/api/board/{topic_id}/messages", LEGACY, {"text": "뭉치 의견"})
        self.assertEqual((status, said["message"]["author"]["id"]), (201, "mungchi"))
        status, said = self.call("POST", f"/api/board/{topic_id}/messages", "", {"text": "PC 의견"},
                                 remote=False)
        self.assertEqual((status, said["message"]["author"]["id"]), (201, "pc"))
        status, data = self.call("GET", f"/api/board/{topic_id}", self.tokens["read"])
        self.assertEqual([m["author"]["id"] for m in data["topic"]["messages"]], ["mungchi", "pc"])
        status, listed = self.call("GET", "/api/board", self.tokens["read"])
        self.assertEqual((listed["count"], listed["topics"][0]["message_count"]), (1, 2))
        self.assertEqual(self.call("GET", f"/api/board?since={listed['seq']}", LEGACY)[1]["count"], 0)
        live = self.call("GET", "/api/live", LEGACY)[1]
        self.assertEqual(live["board"]["topics"][0]["id"], topic_id)
        tagged = [t for t in live["timeline"] if t.get("caller")]
        self.assertEqual([t["caller"]["id"] for t in tagged], ["keyring", "mungchi", "pc"])
        status, closed = self.call("POST", f"/api/board/{topic_id}/status", self.tokens["council"],
                                   {"status": "closed"})
        self.assertEqual((status, closed["topic"]["status"]), (200, "closed"))
        self.assertEqual(self.call("POST", f"/api/board/{topic_id}/messages", LEGACY,
                                   {"text": "늦음"})[0], 409)

    def test_board_errors(self) -> None:
        token = self.tokens["council"]
        self.assertEqual(self.call("POST", "/api/board", token, {})[1]["error"], "title_required")
        self.assertEqual(self.call("GET", "/api/board/top_missing", token)[0], 404)
        self.assertEqual(self.call("POST", "/api/board/top_missing/messages", token,
                                   {"text": "글"})[1]["error"], "topic_not_found")
        self.assertEqual(self.call("GET", "/api/board?status=weird", token)[1]["error"], "bad_status")
        self.assertEqual(self.call("POST", "/api/board/a/b/c", token, {})[0], 404)
        self.assertEqual(self.call("GET", "/api/boardwalk", token)[0], 404)
        self.assertEqual(self.call("POST", "/run", token, {"topic": "안건", "board_id": "top_missing"})[1]["error"],
                         "bad_project")

    # -- 작업 기록의 호출자 ------------------------------------------------
    def test_job_records_who_asked(self) -> None:
        caller = self.registry.get("keyring")
        job = self.server.jobs.create("run", "안건", ["codex"], 30, caller=caller, board_id="top_1")
        snap = self.server.jobs.snapshot(job["job_id"])
        self.assertEqual(snap["caller"], {"id": "keyring", "name": "키링", "icon": "🔑", "role": "council"})
        self.assertEqual(snap["board_id"], "top_1")
        self.assertEqual(self.server.jobs.list_recent()[0]["caller"]["id"], "keyring")
        old_style = self.server.jobs.create("run", "예전 방식", ["codex"], 30)
        self.assertEqual(self.server.jobs.snapshot(old_style["job_id"])["caller"]["id"], "mungchi")



class OneTouchManageTests(HttpTests):
    """PC 화면의 '등록하고 토큰 복사' 버튼이 부르는 POST /api/callers."""

    def manage(self, body, token: str = "", remote: bool = False):
        return self.call("POST", "/api/callers", token, body, remote=remote)

    def test_add_from_pc_returns_token_once_and_it_works(self) -> None:
        status, data = self.manage({"name": "루나", "icon": "🌙", "role": "council"})
        self.assertEqual(status, 201)
        self.assertTrue(data["id"].startswith("ai-"))            # 한글 이름 → 자동 id
        self.assertEqual(data["caller"], {"id": data["id"], "name": "루나", "icon": "🌙", "role": "council"})
        token = data["token"]
        self.assertIn(token, data["connect_text"])
        self.assertIn("POST /run", data["connect_text"])
        self.assertNotIn("POST /exec", data["connect_text"])
        self.assertNotIn(token, (self.tmp / ".office_callers.json").read_text(encoding="utf-8"))
        self.assertEqual(self.call("GET", "/api/whoami", token)[1]["caller"]["name"], "루나")
        self.assertNotIn("token", json.dumps(self.call("GET", "/api/callers", LEGACY)[1]))
        self.assertTrue(any("외부 AI 등록 · 루나" in t["text"]
                            for t in self.call("GET", "/api/live", LEGACY)[1]["timeline"]))

    def test_english_name_becomes_id_and_defaults_to_council(self) -> None:
        status, data = self.manage({"name": "Nova"})
        self.assertEqual((status, data["id"], data["caller"]["role"]), (201, "nova", "council"))
        self.assertEqual(self.manage({"name": "Nova"})[1]["id"][:3], "ai-")   # 같은 이름이면 새 id

    def test_rotate_role_disable_remove(self) -> None:
        old = self.tokens["council"]
        status, data = self.manage({"action": "rotate", "id": "keyring"})
        self.assertEqual(status, 200)
        self.assertEqual(self.call("GET", "/jobs", old)[0], 401)
        self.assertEqual(self.call("GET", "/jobs", data["token"])[0], 200)
        self.assertEqual(self.manage({"action": "role", "id": "keyring", "role": "exec"})[1]["caller"]["role"],
                         "exec")
        self.assertNotIn("token", self.manage({"action": "disable", "id": "keyring"})[1])
        self.assertEqual(self.call("GET", "/jobs", data["token"])[0], 401)
        self.assertEqual(self.manage({"action": "enable", "id": "keyring"})[0], 200)
        status, gone = self.manage({"action": "remove", "id": "keyring"})
        self.assertEqual((status, gone["caller"]), (200, None))
        self.assertNotIn("keyring", [c["id"] for c in gone["callers"]])

    def test_never_open_from_outside_whatever_the_token(self) -> None:
        for token in (LEGACY, self.tokens["exec"]):
            status, data = self.manage({"name": "침입자"}, token, remote=True)
            self.assertEqual((status, data["error"]), (403, "local_only"))
        for token in (self.tokens["council"], self.tokens["read"]):
            self.assertEqual(self.manage({"name": "침입자"}, token, remote=True)[1]["error"], "forbidden_role")
        self.assertEqual(self.manage({"name": "침입자"}, remote=True)[0], 401)
        self.assertEqual(len(self.registry.entries()), 3)

    def test_bad_requests(self) -> None:
        self.assertEqual(self.manage({})[1]["error"], "name_required")
        self.assertEqual(self.manage({"action": "explode", "id": "keyring"})[1]["error"], "bad_action")
        self.assertEqual(self.manage({"action": "rotate", "id": "nobody"})[1]["error"], "caller_rejected")
        self.assertEqual(self.manage({"name": "x", "id": "mungchi"})[1]["error"], "caller_rejected")
        self.assertEqual(self.manage({"name": "x", "role": "admin"})[1]["error"], "caller_rejected")


class InviteAndInboxTests(HttpTests):
    """초대됨 → 확인함 → 답변함 흐름과 외부 AI 확인함."""

    def test_invite_read_answer_flow(self) -> None:
        status, made = self.call("POST", "/api/board", "", {"title": "표지 색", "invite": ["keyring"]},
                                 remote=False)
        self.assertEqual((status, made["topic"]["invited"]), (201, ["keyring"]))
        topic_id = made["topic"]["id"]
        self.assertNotIn("keyring", made["topic"]["reads"])          # 초대됨 · 아직 안 봄
        roster = {c["id"]: c for c in self.call("GET", "/api/callers", LEGACY)[1]["callers"]}
        self.assertEqual((roster["keyring"]["state"], roster["keyring"]["last_seen_at"]), ("registered", ""))

        inbox = self.call("GET", "/api/board/inbox", self.tokens["council"])[1]
        self.assertEqual((inbox["count"], inbox["topics"][0]["id"], inbox["topics"][0]["invited_me"]),
                         (1, topic_id, True))
        roster = {c["id"]: c for c in self.call("GET", "/api/callers", LEGACY)[1]["callers"]}
        self.assertEqual(roster["keyring"]["state"], "online")
        self.assertTrue(roster["keyring"]["last_seen_at"].endswith("+09:00"))

        self.call("GET", f"/api/board/{topic_id}", self.tokens["council"])   # 읽음 → 확인함
        topic = self.call("GET", "/api/board", LEGACY)[1]["topics"][0]
        self.assertEqual(topic["reads"]["keyring"]["seq"], topic["seq"])
        self.assertEqual(self.call("GET", "/api/board/inbox", self.tokens["council"])[1]["count"], 0)

        self.call("POST", f"/api/board/{topic_id}/messages", "", {"text": "PC 추가 의견"}, remote=False)
        inbox = self.call("GET", "/api/board/inbox", self.tokens["council"])[1]
        self.assertEqual((inbox["count"], inbox["topics"][0]["unread_count"]), (1, 1))   # 새 글 있음

        self.call("POST", f"/api/board/{topic_id}/messages", self.tokens["council"], {"text": "1안"})
        topic = self.call("GET", "/api/board", LEGACY)[1]["topics"][0]
        self.assertIn("keyring", topic["participants"])              # 답변함
        self.assertEqual(topic["reads"]["keyring"]["seq"], topic["seq"])
        self.assertEqual(self.call("GET", "/api/board/inbox", self.tokens["council"])[1]["count"], 0)

    def test_pc_looking_is_not_counted_as_read(self) -> None:
        topic_id = self.call("POST", "/api/board", self.tokens["council"], {"title": "안건"})[1]["topic"]["id"]
        self.call("GET", f"/api/board/{topic_id}", "", remote=False)
        self.assertNotIn("pc", self.call("GET", "/api/board", LEGACY)[1]["topics"][0]["reads"])

    def test_invite_later_and_all(self) -> None:
        topic_id = self.call("POST", "/api/board", LEGACY, {"title": "안건"})[1]["topic"]["id"]
        status, data = self.call("POST", f"/api/board/{topic_id}/invite", LEGACY, {"callers": "all"})
        self.assertEqual((status, data["topic"]["invited"]), (200, ["muse", "keyring", "builder"]))
        again = self.call("POST", f"/api/board/{topic_id}/invite", LEGACY, {"callers": ["muse"]})[1]
        self.assertEqual(again["topic"]["invited"], ["muse", "keyring", "builder"])    # 중복 없음
        # 조회 전용도 초대받은 안건은 확인함에서 본다(글쓰기는 여전히 막힘).
        inbox = self.call("GET", "/api/board/inbox", self.tokens["read"])[1]
        self.assertTrue(inbox["topics"][0]["invited_me"])
        self.assertEqual(self.call("POST", f"/api/board/{topic_id}/invite", self.tokens["read"],
                                   {"callers": "all"})[0], 403)

    def test_invite_errors(self) -> None:
        self.assertEqual(self.call("POST", "/api/board", LEGACY,
                                   {"title": "안건", "invite": ["nobody"]})[1]["error"], "bad_invite")
        self.assertEqual(self.call("GET", "/api/board", LEGACY)[1]["count"], 0)     # 안건도 안 만들어짐
        self.assertEqual(self.call("POST", "/api/board/top_missing/invite", LEGACY,
                                   {"callers": "all"})[0], 404)
        self.registry.update("muse", enabled=False)
        topic_id = self.call("POST", "/api/board", LEGACY, {"title": "안건", "invite": "all"})[1]["topic"]
        self.assertEqual(topic_id["invited"], ["keyring", "builder"])               # 막아 둔 AI 는 제외

    def test_old_board_file_without_new_fields_still_loads(self) -> None:
        path = self.tmp / "old_board.json"
        path.write_text(json.dumps({"version": 1, "seq": 2, "topics": [{
            "id": "top_old", "title": "예전 안건", "body": "", "status": "open", "project_id": "",
            "author": {"id": "mungchi", "name": "뭉치", "icon": ""}, "created_at": "x", "updated_at": "x",
            "seq": 2, "messages": [{"id": "bm_1", "seq": 2, "kind": "message", "text": "글", "created_at": "x",
                                    "author": {"id": "mungchi", "name": "뭉치", "icon": ""},
                                    "job_id": "", "reply_to": ""}]}]}), encoding="utf-8")
        board = office_board.BoardStore(path)
        row = board.list_topics()[0]
        self.assertEqual((row["invited"], row["reads"]), ([], {}))
        self.assertEqual(board.inbox({"id": "keyring"})[0]["unread_count"], 2)   # 안건 자체 + 글 1개
        board.mark_read("top_old", {"id": "keyring"})
        self.assertEqual(board.inbox({"id": "keyring"}), [])


if __name__ == "__main__":
    unittest.main()
