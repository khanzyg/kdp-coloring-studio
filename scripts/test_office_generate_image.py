"""Offline coverage of the fixed Gemini image route and artifact receipt."""

import base64
from contextlib import redirect_stderr, redirect_stdout
import hashlib
from io import BytesIO, StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import office_generate_image as helper


PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR42mP4//8/AAX+Av4zEpUUAAAAAElFTkSuQmCC"
)
JPEG = base64.b64decode(
    "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0aHBwgJC4nICIs"
    "IxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/2wBDAQkJCQwLDBgNDRgyIRwhMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIy"
    "MjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjL/wAARCAABAAEDASIAAhEBAxEB/8QAFQABAQAAAAAAAAAAAAAAAAAA"
    "AAf/xAAUEAEAAAAAAAAAAAAAAAAAAAAA/8QAFAEBAAAAAAAAAAAAAAAAAAAAAP/EABQRAQAAAAAAAAAAAAAAAAAA"
    "AAD/2gAMAwEAAhEDEQA/AL+AD//Z"
)
WEBP = base64.b64decode("UklGRiQAAABXRUJQVlA4IBgAAAAwAQCdASoBAAEAAUAmJaQAA3AA/vz0AAA=")


class OfficeGenerateImageTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.output = self.root / "art.jpg"
        self.receipts = self.root / "receipts"
        self.receipts.mkdir()
        self.image = {"inlineData": {"mimeType": "image/png", "data": base64.b64encode(PNG).decode()}}
        self.payload = {"modelVersion": helper.MODEL, "candidates": [{
            "finishReason": "STOP", "content": {"parts": [{"text": "draft"}, self.image]},
        }]}
        transport_patch = patch.object(helper, "HTTPSConnection")
        self.transport = transport_patch.start()
        self.addCleanup(transport_patch.stop)
        self.connection = self.transport.return_value
        self.response = self.connection.getresponse.return_value.__enter__.return_value
        self.response.status = 200

    def run_cli(self, *, raw=None, prompt="한글 프롬프트", with_key=True):
        self.response.read.return_value = json.dumps(self.payload).encode() if raw is None else raw
        stdin = Mock(buffer=BytesIO(prompt.encode("utf-8")))
        stdout, stderr = StringIO(), StringIO()
        key_env = {"GEMINI_API_KEY": "fixture-key-only"} if with_key else {}
        with patch.dict(helper.os.environ, key_env, clear=True), patch.object(helper.sys, "stdin", stdin):
            with redirect_stdout(stdout), redirect_stderr(stderr):
                status = helper.main(["--output", str(self.output), "--receipt-dir", str(self.receipts)])
        return status, stdout.getvalue(), stderr.getvalue()

    def test_exact_request_verified_image_and_receipt(self):
        parts = self.payload["candidates"][0]["content"]["parts"]
        parts.insert(0, {"thought": True, "inlineData": {"mimeType": "image/png", "data": "invalid"}})
        status, stdout, stderr = self.run_cli()
        self.assertEqual((status, stderr), (0, ""))
        self.transport.assert_called_once_with("generativelanguage.googleapis.com", timeout=180)
        self.connection.request.assert_called_once()
        request = self.connection.request.call_args
        self.assertEqual(request.args, ("POST", "/v1beta/models/gemini-nano-banana-3:generateContent"))
        self.assertEqual(request.kwargs["headers"]["x-goog-api-key"], "fixture-key-only")
        body = json.loads(request.kwargs["body"])
        self.assertEqual(body["contents"][0]["parts"][0]["text"], "한글 프롬프트")
        self.assertEqual(body["generationConfig"]["responseModalities"], ["TEXT", "IMAGE"])
        actual = self.output.with_suffix(".png")
        self.assertEqual(actual.read_bytes(), PNG)
        self.assertFalse(self.output.exists())
        self.assertEqual(json.loads(stdout), {"output": str(actual), "model": helper.MODEL,
                                             "mime_type": "image/png", "bytes": len(PNG),
                                             "sha256": hashlib.sha256(PNG).hexdigest()})
        receipt, = list(self.receipts.glob("office-image-*.json"))
        self.assertEqual(receipt.read_text(encoding="utf-8"), stdout)

    def test_jpeg_and_webp_are_saved_with_detected_suffix(self):
        for mime, data, suffix in (("image/jpeg", JPEG, ".jpg"), ("image/webp", WEBP, ".webp")):
            with self.subTest(mime=mime):
                self.output = self.root / f"detected{suffix[1:]}.png"
                self.image["inlineData"].update(mimeType=mime, data=base64.b64encode(data).decode())
                status, stdout, stderr = self.run_cli()
                self.assertEqual((status, stderr), (0, ""))
                actual = self.output.with_suffix(suffix)
                self.assertEqual(actual.read_bytes(), data)
                self.assertEqual(json.loads(stdout)["output"], str(actual))

    def test_declared_mime_must_match_bytes(self):
        self.image["inlineData"]["mimeType"] = "image/jpeg"
        status, stdout, stderr = self.run_cli()
        self.assertEqual((status, stdout), (1, ""))
        self.assertIn("MIME", stderr)
        self.assertFalse(self.output.with_suffix(".png").exists())
        self.assertEqual(list(self.receipts.iterdir()), [])

    def test_truncated_image_is_rejected(self):
        self.image["inlineData"]["data"] = base64.b64encode(PNG[:-3]).decode()
        status, stdout, stderr = self.run_cli()
        self.assertEqual((status, stdout), (1, ""))
        self.assertIn("MIME", stderr)

    def test_missing_finish_reason_cannot_publish_an_image(self):
        del self.payload["candidates"][0]["finishReason"]
        status, stdout, stderr = self.run_cli()
        self.assertEqual((status, stdout), (1, ""))
        self.assertIn("no finished image", stderr)
        self.assertEqual(list(self.receipts.iterdir()), [])

    def test_wrong_model_rejected_with_no_fallback(self):
        self.payload["modelVersion"] = helper.MODEL + "-alias"
        status, stdout, stderr = self.run_cli()
        self.assertEqual((status, stdout), (1, ""))
        self.assertIn("did not confirm", stderr)
        self.assertNotIn("-alias", stderr)
        self.connection.request.assert_called_once()

    def test_provider_http_error_does_not_read_or_log_body(self):
        self.response.status = 429
        status, stdout, stderr = self.run_cli(raw=b"fixture-key-only private-body")
        self.assertEqual((status, stdout, stderr), (1, "", "Gemini image request returned HTTP 429.\n"))
        self.connection.request.assert_called_once()
        self.response.read.assert_not_called()

    def test_oversized_response_rejected(self):
        with patch.object(helper, "MAX_RESPONSE_BYTES", 16):
            status, stdout, stderr = self.run_cli(raw=b"x" * 17)
        self.assertEqual((status, stdout), (1, ""))
        self.assertIn("exceeded", stderr)
        self.response.read.assert_called_once_with(17)

    def test_existing_target_of_another_image_type_prevents_request(self):
        existing = self.output.with_suffix(".webp")
        existing.write_bytes(b"keep")
        status, stdout, stderr = self.run_cli()
        self.assertEqual((status, stdout), (1, ""))
        self.assertIn("already exists", stderr)
        self.transport.assert_not_called()
        self.assertEqual(existing.read_bytes(), b"keep")

    def test_missing_key_prevents_request(self):
        status, stdout, stderr = self.run_cli(with_key=False)
        self.assertEqual((status, stdout, stderr), (1, "", "GEMINI_API_KEY is not configured.\n"))
        self.transport.assert_not_called()

    def test_file_created_during_request_cannot_be_replaced(self):
        existing = self.output.with_suffix(".png")

        def respond(_size):
            existing.write_bytes(b"keep")
            return json.dumps(self.payload).encode()

        self.response.read.side_effect = respond
        status, stdout, stderr = self.run_cli()
        self.assertEqual((status, stdout), (1, ""))
        self.assertIn("Could not save", stderr)
        self.assertEqual(existing.read_bytes(), b"keep")
        self.assertEqual(set(self.root.iterdir()), {existing, self.receipts})


if __name__ == "__main__":
    unittest.main()
