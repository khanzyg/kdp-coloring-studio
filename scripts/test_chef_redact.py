"""셰프 기록에 평문 인증 정보가 남지 않는지 확인한다."""

import tempfile
import unittest

from chef.events import EventLog
from chef.redact import mask_payload


class RedactTests(unittest.TestCase):
    """문자열과 재귀 구조 및 실제 파일 저장을 검증한다."""

    def test_patterns(self):
        """사무실 공용 패턴과 추가 인증 정보 패턴을 확인한다."""
        for sample in ("Authorization: Bearer credential", "sk-123abc", "ghp_123abc", "xoxb-123abc",
                       "token=abc", "secret=abc", 'password="a b"', "eyJabc.def.ghi", "abc4" * 8,
                       "user@example.invalid", "NGROK_AUTHTOKEN=abc123def456",
                       "GITHUB_TOKEN=gho_abcdefghijklmnop", "password: hunter2",
                       "AIzaSyD-abcdefghijklmnopqrstu", "api_key: 12345",
                       "비밀번호: ab12!", "비밀번호: 가나다1234", "password: abcdefgh"):
            with self.subTest(sample=sample):
                self.assertNotIn(sample, mask_payload(sample))
                self.assertIn("[가림]", mask_payload(sample))
        self.assertEqual(mask_payload("task-alpha disk-name"), "task-alpha disk-name")
        # 지시문은 훼손하지 않는다 — 값이 비밀처럼 생겼을 때만 가린다.
        for text in ("비밀번호: 8자 이상으로 검증해줘", "비밀번호: 초기화하고 안내문을 써줘", "토큰: 4096"):
            self.assertEqual(mask_payload(text), text)

    def test_relative_path_with_long_hash_is_kept(self):
        """32자 이상 해시가 든 업로드 경로는 가리지 않는다(미디어 404 방지)."""
        path = "_work/chef/media/uploads/0123456789abcdef0123456789abcdef-note.png"
        self.assertEqual(mask_payload(dict(path=path)), dict(path=path))
        self.assertEqual(mask_payload(dict(path="abc4" * 8))["path"], "[가림]")

    def test_only_named_spec_digest_survives(self):
        digest = "abcdef01" * 8
        masked = mask_payload(dict(detail=digest, spec_sha256=digest, access_token=digest))
        self.assertEqual(masked, dict(detail="[가림]", spec_sha256=digest, access_token="[가림]"))
        self.assertEqual(mask_payload(dict(spec_sha256="token=secret"))["spec_sha256"], "[가림]")

    def test_nested_and_file(self):
        """가려진 사본만 파일과 실시간 이벤트에 보존한다."""
        data = {"children": [{"apiKey": ["raw"], "userPassword": "raw", "AccessToken": "raw",
                              "client_secret": "raw", "error": "ghp_raw"}], "n": 3}
        with tempfile.TemporaryDirectory() as folder:
            events = EventLog(folder)
            message = events.append("task.failed", **data)
            self.assertNotIn("raw", events.path.read_text(encoding="utf-8"))
            self.assertEqual(message["payload"], mask_payload(data))
            self.assertEqual(set(message["payload"]["children"][0].values()), {"[가림]"})
            self.assertEqual(data["children"][0]["apiKey"], ["raw"])
            self.assertEqual(events.since()[0], message)


if __name__ == "__main__":
    unittest.main()
