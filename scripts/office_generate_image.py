#!/usr/bin/env python3
"""Generate one Office image via Gemini Developer API using a UTF-8 stdin prompt."""

import argparse
import base64
from contextlib import closing
import hashlib
from http.client import HTTPException, HTTPSConnection
import json
import os
from pathlib import Path
import sys
import tempfile
from uuid import uuid4


MODEL = "gemini-nano-banana-3"
HOST = "generativelanguage.googleapis.com"
ENDPOINT = f"/v1beta/models/{MODEL}:generateContent"
MAX_PROMPT_BYTES = 1024 * 1024
MAX_RESPONSE_BYTES = 32 * 1024 * 1024
EXTENSIONS = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}


class ImageGenerationError(Exception):
    """Contains only safe diagnostics suitable for the job log."""


def generate(prompt: str, api_key: str) -> tuple[str, bytes]:
    request = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseModalities": ["TEXT", "IMAGE"]},
    }, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json", "x-goog-api-key": api_key}
    try:
        with closing(HTTPSConnection(HOST, timeout=180)) as connection:
            connection.request("POST", ENDPOINT, body=request, headers=headers)
            with connection.getresponse() as response:
                if response.status != 200:
                    raise ImageGenerationError(f"Gemini image request returned HTTP {response.status}.")
                raw = response.read(MAX_RESPONSE_BYTES + 1)
    except (OSError, HTTPException, ValueError):
        raise ImageGenerationError("Gemini image request failed.") from None
    if len(raw) > MAX_RESPONSE_BYTES:
        raise ImageGenerationError("Gemini image response exceeded the size limit.")
    try:
        payload = json.loads(raw)
    except (ValueError, RecursionError):
        raise ImageGenerationError("Gemini returned invalid image response JSON.") from None
    return image_from_response(payload)


def detect_mime(data: bytes) -> str | None:
    if (len(data) >= 57 and data.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")
            and data.endswith(b"\x00\x00\x00\x00IEND\xaeB`\x82")):
        return "image/png"
    if (len(data) >= 20 and data.startswith(b"\xff\xd8\xff") and data.endswith(b"\xff\xd9")
            and b"\xff\xda" in data):
        return "image/jpeg"
    if (len(data) >= 26 and data.startswith(b"RIFF") and data[8:12] == b"WEBP"
            and data[12:16] in (b"VP8 ", b"VP8L", b"VP8X")
            and int.from_bytes(data[4:8], "little") == len(data) - 8):
        return "image/webp"
    return None


def image_from_response(payload: object) -> tuple[str, bytes]:
    if not isinstance(payload, dict) or payload.get("modelVersion") != MODEL:
        raise ImageGenerationError("Gemini response did not confirm the requested model version.")

    try:
        for candidate in payload["candidates"]:
            if candidate.get("finishReason") != "STOP":
                continue
            for part in candidate.get("content", {}).get("parts", []):
                if part.get("thought", False) or "inlineData" not in part:
                    continue
                inline = part["inlineData"]
                data = base64.b64decode(inline["data"], validate=True)
                mime = detect_mime(data)
                if mime is None or inline.get("mimeType") != mime:
                    raise ImageGenerationError("Gemini image bytes do not match a supported MIME type.")
                return mime, data
    except (AttributeError, KeyError, TypeError, ValueError):
        raise ImageGenerationError("Gemini returned malformed image data.") from None
    raise ImageGenerationError("Gemini returned no finished image.")


def write_new_file(path: Path, data: bytes) -> None:
    # Link the fully written file into place atomically and never replace an existing name.
    temporary = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    temporary_path = Path(temporary.name)
    try:
        with temporary:
            temporary.write(data)
        os.link(temporary_path, path)
    finally:
        temporary_path.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="New file with image suffix or no suffix")
    parser.add_argument("--receipt-dir", type=Path, help="Existing directory for a JSON result receipt")
    args = parser.parse_args(argv)
    try:
        output = args.output.absolute()
        if output.suffix.lower() not in {"", ".jpeg", *EXTENSIONS.values()}:
            raise ImageGenerationError("Output must use .png, .jpg, .jpeg, .webp, or no suffix.")
        if not output.name or not output.parent.is_dir():
            raise ImageGenerationError("An existing output directory and a new filename are required.")
        paths = {output, *(output.with_suffix(suffix) for suffix in (*EXTENSIONS.values(), ".jpeg"))}
        if any(path.exists() or path.is_symlink() for path in paths):
            raise ImageGenerationError("Output already exists. Choose a new filename.")
        if args.receipt_dir is not None and not args.receipt_dir.is_dir():
            raise ImageGenerationError("The receipt directory must already exist.")

        api_key = os.environ.get("GEMINI_API_KEY", "").strip()
        if not api_key:
            raise ImageGenerationError("GEMINI_API_KEY is not configured.")
        prompt_bytes = sys.stdin.buffer.read(MAX_PROMPT_BYTES + 1)
        if len(prompt_bytes) > MAX_PROMPT_BYTES:
            raise ImageGenerationError("The image prompt exceeded the size limit.")
        prompt = prompt_bytes.decode("utf-8")
        if not prompt.strip():
            raise ImageGenerationError("Provide an image prompt on UTF-8 stdin.")

        mime, data = generate(prompt, api_key)
        output = output.with_suffix(EXTENSIONS[mime])
        write_new_file(output, data)
        receipt = json.dumps({"output": str(output), "model": MODEL, "mime_type": mime,
                              "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()})
        if args.receipt_dir is not None:
            receipt_path = args.receipt_dir / f"office-image-{uuid4().hex}.json"
            write_new_file(receipt_path, (receipt + "\n").encode("utf-8"))
    except ImageGenerationError as error:
        print(error, file=sys.stderr)
        return 1
    except UnicodeError:
        print("Provide an image prompt on UTF-8 stdin.", file=sys.stderr)
        return 1
    except OSError:
        print("Could not save the new image or receipt.", file=sys.stderr)
        return 1
    print(receipt)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
