"""Save 512x768 RGBA PNG originals, pack 1024x768 (4x2) WebP atlases, and audit alpha borders."""
import io
import json
import os
import sys
from PIL import Image


def check_outer_1px_alpha(img: Image.Image) -> dict:
    """Inspect the 1px outer perimeter ring of an RGBA image for alpha == 0 integrity."""
    w, h = img.size
    a = img.getchannel("A")
    px = a.load()
    total = 0
    zero_count = 0
    max_border_alpha = 0
    violations = 0

    for x in range(w):
        for y in (0, h - 1):
            val = px[x, y]
            total += 1
            if val == 0:
                zero_count += 1
            else:
                violations += 1
                if val > max_border_alpha:
                    max_border_alpha = val

    for y in range(1, h - 1):
        for x in (0, w - 1):
            val = px[x, y]
            total += 1
            if val == 0:
                zero_count += 1
            else:
                violations += 1
                if val > max_border_alpha:
                    max_border_alpha = val

    bbox = a.getbbox()
    return {
        "width": w,
        "height": h,
        "ringPixels": total,
        "ringZeroAlpha": zero_count,
        "ringZeroRatio": round(zero_count / total, 6) if total else 0.0,
        "borderViolations": violations,
        "maxBorderAlpha": max_border_alpha,
        "bbox": list(bbox) if bbox else None,
        "footBottomY": bbox[3] if bbox else None,
    }


def cmd_save_orig(out_path: str) -> dict:
    raw = sys.stdin.buffer.read()
    img = Image.open(io.BytesIO(raw)).convert("RGBA")
    if img.size != (512, 768):
        img = img.resize((512, 768), Image.Resampling.LANCZOS)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    img.save(out_path, format="PNG", optimize=True)
    size_bytes = os.path.getsize(out_path)
    audit = check_outer_1px_alpha(img)
    audit["bytes"] = size_bytes
    alpha_extrema = img.getchannel("A").getextrema()
    audit["alphaMin"] = alpha_extrema[0]
    audit["alphaMax"] = alpha_extrema[1]
    return audit


def cmd_pack_atlas(atlas_out_path: str, quality: int, pose_paths: list[str]) -> dict:
    if len(pose_paths) != 8:
        raise ValueError(f"Expected 8 pose PNGs, got {len(pose_paths)}")

    frame_w, frame_h = 256, 384
    cols, rows = 4, 2
    atlas = Image.new("RGBA", (frame_w * cols, frame_h * rows), (0, 0, 0, 0))
    frame_audits = []
    frame_imgs = []

    for idx, p in enumerate(pose_paths):
        src = Image.open(p).convert("RGBA")
        cell = src.resize((frame_w, frame_h), Image.Resampling.LANCZOS)
        # Ensure strict 1px perimeter transparency after Lanczos filter
        audit = check_outer_1px_alpha(cell)
        col = idx % cols
        row = idx // cols
        atlas.paste(cell, (col * frame_w, row * frame_h))
        frame_audits.append({
            "index": idx,
            "col": col,
            "row": row,
            "file": os.path.basename(p),
            **audit,
        })
        frame_imgs.append(cell)

    os.makedirs(os.path.dirname(atlas_out_path), exist_ok=True)
    atlas.save(atlas_out_path, format="WEBP", quality=quality, method=6, exact=True)
    size_bytes = os.path.getsize(atlas_out_path)

    # Re-open encoded WebP to verify decoded RGBA dimensions & cell perimeter alpha
    decoded = Image.open(atlas_out_path).convert("RGBA")
    decoded_cell_violations = 0
    for idx in range(8):
        col = idx % cols
        row = idx // cols
        crop = decoded.crop((col * frame_w, row * frame_h, (col + 1) * frame_w, (row + 1) * frame_h))
        ca = check_outer_1px_alpha(crop)
        decoded_cell_violations += ca["borderViolations"]

    # Measure pairwise mean absolute pixel diff across the 8 poses (visual distinctness proof)
    min_pair_diff = 999.0
    min_pair = None
    small_frames = [im.resize((64, 96), Image.Resampling.BILINEAR).tobytes() for im in frame_imgs]
    n_bytes = len(small_frames[0])
    for i in range(8):
        bi = small_frames[i]
        for j in range(i + 1, 8):
            bj = small_frames[j]
            diff = sum(abs(bi[k] - bj[k]) for k in range(n_bytes)) / n_bytes
            if diff < min_pair_diff:
                min_pair_diff = diff
                min_pair = [i, j]

    return {
        "width": decoded.width,
        "height": decoded.height,
        "bytes": size_bytes,
        "decodedCellBorderViolations": decoded_cell_violations,
        "minPairwiseDiff": round(min_pair_diff, 3),
        "minPairIndices": min_pair,
        "frames": frame_audits,
    }


def main() -> int:
    if len(sys.argv) < 3:
        sys.stderr.write(
            "Usage:\n"
            "  encode_webp.py save-orig <out_png>\n"
            "  encode_webp.py pack-atlas <out_webp> <quality> <p0.png> ... <p7.png>\n"
        )
        return 2
    mode = sys.argv[1]
    if mode == "save-orig":
        res = cmd_save_orig(sys.argv[2])
    elif mode == "pack-atlas":
        out_webp = sys.argv[2]
        quality = int(sys.argv[3])
        pose_paths = sys.argv[4:]
        res = cmd_pack_atlas(out_webp, quality, pose_paths)
    else:
        sys.stderr.write(f"Unknown mode: {mode}\n")
        return 2
    print(json.dumps(res))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
