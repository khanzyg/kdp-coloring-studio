"""톡방 스레드, 멱등 지시, 미디어 등록의 통합 시험."""

import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from chef import ChefError
from chef.config import ChefConfig
from chef.events import EventLog
from chef.store import ChefStore
from chef.talkroom import media_index, register_media, submit_message, threads, timeline


class TalkroomTests(unittest.TestCase):
    """각 시험마다 실제 저장소와 이벤트 로그를 격리한다."""

    def setUp(self):
        """임시 저장소에 두 개의 업무를 배정한다."""
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.cfg = ChefConfig.load(self.root, state_dir=self.root / "state")
        self.events = EventLog(self.cfg.state_root())
        self.store = ChefStore(self.cfg.state_root())
        job = self.store.create_job("시험", "기록")
        self.job = job["job_id"]
        job["plan"]["tasks"] = [{"task_id": k, "assignee": {"agent": v}}
                                for k, v in (("one", "codex"), ("two", "뭉치"))]
        self.store.save_job(job)

    def test_messages(self):
        """다른 업무와 스레드를 섞지 않고 필터와 마지막 진행만 적용한다."""
        def add(name, **kwargs):
            return self.events.append(name, job_id=self.job, **kwargs)

        first = add("job.started")
        add("task.progress", task_id="one", actor="worker", agent="codex", text="초기")
        add("task.progress", task_id="two", actor="worker", agent="뭉치", text="두번째")
        add("task.progress", task_id="one", actor="worker", agent="codex", text="마지막")
        self.events.append("job.failed", job_id="other")
        add("task.failed", agent="codex", error="오류")
        self.assertEqual([r["text"] for r in timeline(self.events, self.job, kind="agent")], ["두번째", "마지막"])
        self.assertEqual(len(timeline(self.events, self.job, agent="codex")), 2)
        self.assertEqual([r["text"] for r in timeline(self.events, self.job, errors_only=True)], ["오류"])
        self.assertEqual(len(timeline(self.events, self.job, status="failed")), 1)
        self.assertEqual(timeline(self.events, self.job, first["event_id"], 1)[0]["text"], "두번째")
        self.assertEqual([r["job_id"] for r in threads(self.events)], [self.job, "other"])
        thread, = threads(self.events, limit=1)
        self.assertEqual((thread["unread"], thread["status"]), (5, "running"))
        add("chat.read", actor="user")
        self.assertEqual(threads(self.events)[0]["unread"], 0)

    def test_intents(self):
        """중단·승인·거절은 지시 파일에 적지 않고 수정과 일반 지시는 이어 쓴다."""
        for text, intent in (("중단", "stop"), ("승인", "approve"), ("거절", "reject"),
                             ("수정", "edit"), ("시작", "instruct")):
            result = submit_message(self.events, self.job, "@codex " + text)
            self.assertEqual((result["intent"], result["target"]), (intent, "codex"))
        folder = self.store.jobs / self.job / "instructions"
        self.assertEqual((folder / "one.md").read_text(encoding="utf-8"), "@codex 수정\n@codex 시작\n")
        self.assertFalse((folder / "two.md").exists())
        submit_message(self.events, self.job, "@뭉치 고쳐주세요")
        self.assertEqual((folder / "two.md").read_text(encoding="utf-8"), "@뭉치 고쳐주세요\n")

    def test_idempotency(self):
        """같은 작성자와 작업에서만 재생하고 파일 추가와 이벤트를 반복하지 않는다."""
        def send(text, job_id=self.job, actor="user"):
            return submit_message(self.events, job_id, text, actor=actor, idempotency_key="key", cfg=self.cfg)

        first = send("@codex 진행")
        self.assertEqual(send("@codex 진행"), dict(first, replayed=True))
        with self.assertRaises(ChefError) as caught:
            send("다른 지시")
        self.assertEqual(caught.exception.code, "idempotency_conflict")
        self.assertEqual(len(self.events.since()), 1)
        path = self.store.jobs / self.job / "instructions/one.md"
        self.assertEqual(path.read_text(encoding="utf-8"), "@codex 진행\n")
        self.assertNotEqual(send("수정", actor="other")["event_id"], first["event_id"])
        self.assertNotEqual(send("수정", job_id="other")["event_id"], first["event_id"])

    def register(self, path):
        """사용 중인 이벤트 인스턴스에 등록한다."""
        return register_media(self.job, path, "image", "secret=abc", cfg=self.cfg, events=self.events)

    def test_media(self):
        """확장자를 무시하고 해시와 메타데이터만 보내며 설명은 가린다."""
        path = self.root / "asset.jpg"
        raw = bytes.fromhex(
            "89504e470d0a1a0a0000000d4948445200000001000000010804000000b51c0c02"
            "0000000b4944415478da6364f80f00010501012718e3660000000049454e44ae426082")
        path.write_bytes(raw)
        row = self.register(path)
        self.assertEqual(set(row), {"path", "kind", "sha256", "bytes", "mime", "thumb", "caption"})
        self.assertEqual(row["mime"], "image/png")
        self.assertEqual(row["bytes"], len(raw))
        self.assertEqual(row["sha256"], hashlib.sha256(raw).hexdigest())
        self.assertEqual(row["caption"], "[가림]")
        if row["thumb"]:
            self.assertTrue((self.cfg.state_root() / row["thumb"]).is_file())
        self.assertEqual(media_index(self.events, self.job), [row])
        self.assertEqual(timeline(self.events, self.job, kind="media")[0]["media"], row)

    def test_reject(self):
        """경로·형식·용량 오류는 해시 계산, 미리보기, 이벤트 쓰기 전에 거부한다."""
        outside = Path(self.enterContext(tempfile.TemporaryDirectory())) / "a.png"
        outside.write_bytes(b"GIF89a")
        path = self.root / "bad.png"
        self.assertEqual(self.cfg.get("media.max_upload_bytes"), 67108864)
        self.cfg._data["media"].update(max_upload_bytes=8, allowed_mime=["image/png"])
        with patch("chef.talkroom.hashlib.file_digest") as digest, patch("chef.talkroom._thumbnail") as thumb:
            for sample, data, code in ((outside, b"", "invalid_path"), (path, b"txt", "media.unsupported_type"),
                                       (path, b"GIF89a", "media.unsupported_type"),
                                       (path, b"\x89PNG\r\n\x1a\nA", "media.too_large")):
                path.write_bytes(data)
                with self.assertRaises(ChefError) as caught:
                    self.register(sample)
                self.assertEqual(caught.exception.code, code)
            thumb.assert_not_called()
            digest.assert_not_called()
        self.assertEqual(self.events.since(), [])


if __name__ == "__main__":
    unittest.main()
