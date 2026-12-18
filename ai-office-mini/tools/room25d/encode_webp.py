"""Convert PNG from stdin to RGBA WebP (optional Lanczos resize) and report metrics as JSON."""
import io
import json
import sys
from PIL import Image


def main() -> int:
    if len(sys.argv) < 2:
        sys.stderr.write("Usage: encode_webp.py <out_path> [target_w] [target_h] [quality]\n")
        return 2
    out_path = sys.argv[1]
    target_w = int(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2] else 0
    target_h = int(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3] else 0
    quality = int(sys.argv[4]) if len(sys.argv) > 4 and sys.argv[4] else 88

    raw = sys.stdin.buffer.read()
    img = Image.open(io.BytesIO(raw)).convert("RGBA")
    if target_w > 0 and target_h > 0 and (img.width != target_w or img.height != target_h):
        img = img.resize((target_w, target_h), Image.Resampling.LANCZOS)

    # Verify alpha channel actually contains transparency
    alpha_extrema = img.getchannel("A").getextrema()
    has_transparent_px = alpha_extrema[0] < 255
    has_opaque_px = alpha_extrema[1] > 0

    img.save(out_path, format="WEBP", quality=quality, method=6, exact=True)
    with open(out_path, "rb") as f:
        size_bytes = len(f.read())

    print(json.dumps({
        "width": img.width,
        "height": img.height,
        "bytes": size_bytes,
        "alphaMin": alpha_extrema[0],
        "alphaMax": alpha_extrema[1],
        "hasAlpha": has_transparent_px,
        "nonEmpty": has_opaque_px,
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
