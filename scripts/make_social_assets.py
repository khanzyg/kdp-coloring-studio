#!/usr/bin/env python3
"""make_social_assets.py — 승인 도안으로 핀터레스트 핀 PNG와 틱톡/릴스 세로 영상을 만든다.

회의 결정(2026-12-06 KDP 마케팅 회의 §7)에 따른 무과금 소재 생성기.
- 입력: books/<책>/pages/*.png (2550x3300 선화, 흑백)
- 출력: <out>/pin-*.png (1000x1500), <out>/short-*.mp4 (1080x1920, 15s, 무음), <out>/copy.md, <out>/manifest.json
- 색은 크레딧을 쓰지 않고 도안 위에 팔레트 워시를 곱연산(multiply)해 입힌다. 실물 채색 영상이 아니므로
  copy.md와 영상 끝자막에 'Digital coloring demo'를 넣는다.

의존성: Pillow(레포 규칙 허용), ffmpeg(CLI) — 없으면 영상만 건너뛴다.
사용:
  python3 scripts/make_social_assets.py --book book01-one-bloom --out output/marketing/2026-12-06 --pins 5 --videos 1
  python3 scripts/make_social_assets.py --help
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parents[1]
FONTS = ROOT / "assets" / "fonts"
CREAM = (247, 241, 230)
INK = (43, 33, 24)
MUTED = (120, 104, 88)

PALETTES = [
    ["#E7A0A6", "#F1C79C", "#A9C4A2"],
    ["#D9A7C7", "#F0D5A8", "#9FB8CD"],
    ["#C9A227", "#E2B4A0", "#8FAF9A"],
    ["#B98BA6", "#EDC8B0", "#A8BFA8"],
    ["#E3A6A1", "#D8C08C", "#93AEC0"],
    ["#CFA9A0", "#EFD3B4", "#A3B8A4"],
]

HOOKS = [
    "One page. 15 calm minutes.",
    "No bleed-through. Single-sided pages.",
    "Too tired for tiny details? Try this.",
    "Color one page, then stop.",
    "40 easy flowers. One calm evening.",
    "Thick lines, big petals, no tiny details.",
]

SUBS = {
    "book01-one-bloom": ("One Bloom at a Time", "Bold & Easy Flower Coloring Book"),
    "book02-one-wish": ("One Wish at a Time", "Bold & Easy Christmas and Winter Coloring Book"),
}


def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / name), size)


def hexrgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def load_page(path: Path) -> Image.Image:
    """선화를 크림 종이 위 잉크(듀오톤)로 연다. 내용 경계로 잘라 여백을 없앤다."""
    im = Image.open(path).convert("L")
    im = im.point(lambda v: 255 if v > 245 else v)
    ink = im.point(lambda v: 255 if v < 240 else 0)
    bbox = ink.getbbox()
    if bbox:
        pad = 20
        bbox = (
            max(0, bbox[0] - pad),
            max(0, bbox[1] - pad),
            min(im.width, bbox[2] + pad),
            min(im.height, bbox[3] + pad),
        )
        im = im.crop(bbox)
    return ImageOps.colorize(im, black=INK, white=CREAM)


def palette_for(name: str) -> list[tuple[int, int, int]]:
    h = int(hashlib.sha256(name.encode()).hexdigest(), 16)
    return [hexrgb(c) for c in PALETTES[h % len(PALETTES)]]


def fill_regions(lines: Image.Image, colors: list[tuple[int, int, int]], work_w: int = 620):
    """선 안쪽을 실제로 칠한다.

    선화를 work_w 폭으로 줄여 ① 바깥에서 닿는 흰색(배경) ② 선으로 둘러싸인 흰색(도안 면)을 나누고,
    둘러싸인 면을 크기 순으로 팔레트 색에 배정한 뒤 원본 크기로 키워 곱한다.
    반환: (칠해진 이미지, [(면 인덱스, 작은 크기 마스크), ...] 크기 내림차순)
    """
    scale = work_w / lines.width
    small = lines.convert("L").resize((work_w, max(1, int(lines.height * scale))), Image.LANCZOS)
    w, h = small.size
    px = small.load()
    white = bytearray(w * h)
    for y in range(h):
        row = y * w
        for x in range(w):
            white[row + x] = 1 if px[x, y] >= 170 else 0

    # 바깥에서 닿는 흰색 표시(배경)
    outside = bytearray(w * h)
    stack = []
    for x in range(w):
        for y in (0, h - 1):
            i = y * w + x
            if white[i] and not outside[i]:
                outside[i] = 1
                stack.append(i)
    for y in range(h):
        for x in (0, w - 1):
            i = y * w + x
            if white[i] and not outside[i]:
                outside[i] = 1
                stack.append(i)
    while stack:
        i = stack.pop()
        y, x = divmod(i, w)
        for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if 0 <= nx < w and 0 <= ny < h:
                j = ny * w + nx
                if white[j] and not outside[j]:
                    outside[j] = 1
                    stack.append(j)

    # 선 안쪽 흰색을 면 단위로 묶는다
    seen = bytearray(w * h)
    regions: list[list[int]] = []
    for start in range(w * h):
        if not white[start] or outside[start] or seen[start]:
            continue
        comp = []
        seen[start] = 1
        queue = [start]
        while queue:
            i = queue.pop()
            comp.append(i)
            y, x = divmod(i, w)
            for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                if 0 <= nx < w and 0 <= ny < h:
                    j = ny * w + nx
                    if white[j] and not outside[j] and not seen[j]:
                        seen[j] = 1
                        queue.append(j)
        if len(comp) >= 40:  # 점·먼지 수준은 버린다
            regions.append(comp)

    regions.sort(key=len, reverse=True)
    color_small = Image.new("RGB", (w, h), (255, 255, 255))
    cpx = color_small.load()
    masks: list[tuple[int, Image.Image]] = []
    for idx, comp in enumerate(regions):
        col = colors[idx % len(colors)]
        for i in comp:
            y, x = divmod(i, w)
            cpx[x, y] = col
        mask = Image.new("L", (w, h), 0)
        mpx = mask.load()
        for i in comp:
            y, x = divmod(i, w)
            mpx[x, y] = 255
        masks.append((idx, mask))

    soft = color_small.filter(ImageFilter.GaussianBlur(radius=1.2)).resize(lines.size, Image.LANCZOS)
    return ImageChops.multiply(lines, soft), [(i, m.resize(lines.size, Image.LANCZOS)) for i, m in masks]


def fit(im: Image.Image, box_w: int, box_h: int) -> Image.Image:
    ratio = min(box_w / im.width, box_h / im.height)
    return im.resize((max(1, int(im.width * ratio)), max(1, int(im.height * ratio))), Image.LANCZOS)


def wrap(draw: ImageDraw.ImageDraw, text: str, f: ImageFont.FreeTypeFont, max_w: int) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=f) <= max_w:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _shadow(w: int, h: int, blur: int = 18, alpha: int = 60) -> Image.Image:
    sh = Image.new("RGBA", (w + blur * 4, h + blur * 4), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rectangle([blur * 2, blur * 2, blur * 2 + w, blur * 2 + h], fill=(80, 60, 40, alpha))
    return sh.filter(ImageFilter.GaussianBlur(blur))


def make_pin(lines_im: Image.Image, colored: Image.Image, hook: str, dots: list[tuple[int, int, int]],
             out: Path) -> None:
    """1000x1500 핀: 훅 → 도안(선화) → 겹쳐 놓은 채색 스퀘어 → 3색·워드마크."""
    W, H = 1000, 1500
    canvas = Image.new("RGB", (W, H), CREAM)

    hook_size = 92
    d0 = ImageDraw.Draw(canvas)
    while hook_size > 52:
        f = font("DMSerifDisplay-normal-400.ttf", hook_size)
        lines = wrap(d0, hook, f, W - 130)
        if len(lines) <= 2:
            break
        hook_size -= 4
    y = 68
    for ln in lines:
        d0.text((W / 2, y), ln, font=f, fill=INK, anchor="ma")
        y += int(hook_size * 1.1)

    # 도안(선화) — 세로로 크게
    art_top = y + 26
    art = fit(lines_im, 700, H - art_top - 270)
    ax, ay = (W - art.width) // 2, art_top
    canvas.paste(art, (ax, ay))

    # 채색 스퀘어 — 꽃 머리 부분을 겹쳐 놓는다(액자형)
    sq = 330
    side = min(colored.width, colored.height)
    crop = colored.crop((0, 0, side, side)).resize((sq, sq), Image.LANCZOS)
    border = 12
    card = Image.new("RGB", (sq + border * 2, sq + border * 2), (255, 252, 246))
    card.paste(crop, (border, border))
    cx = min(ax + art.width - 170, W - card.width - 46)
    cx = max(cx, W - card.width - 46)
    cy = ay + art.height - sq - 120
    sh = _shadow(card.width, card.height)
    canvas.paste(sh, (cx - sh.width // 2 + card.width // 2, cy - sh.height // 2 + card.height // 2), sh)
    canvas.paste(card, (cx, cy))

    # 아래: 3색 + 문구 + 워드마크
    d = ImageDraw.Draw(canvas)
    dx, dy = 110, H - 210
    for c in dots:
        d.ellipse([dx, dy, dx + 44, dy + 44], fill=c, outline=INK, width=3)
        dx += 60
    d.text((110, dy + 74), "40 single-sided pages  ·  8.5 x 11 in  ·  matte",
           font=font("DMSans-normal-500.ttf", 30), fill=MUTED)
    d.text((110, dy + 118), "Warm Page Press", font=font("DMSerifDisplay-normal-400.ttf", 44), fill=INK)
    canvas.save(out, "PNG", optimize=True)


def make_short(lines_im: Image.Image, colored: Image.Image, masks: list[tuple[int, Image.Image]],
               hook: str, title: str, sub: str, dots: list[tuple[int, int, int]],
               out_dir: Path, stem: str) -> Path | None:
    if not shutil.which("ffmpeg"):
        print("[skip] ffmpeg 없음 — 영상 생략", file=sys.stderr)
        return None
    W, H, FPS = 1080, 1920, 12
    art = fit(colored, W - 120, 1400)
    base_lines = fit(lines_im, art.width, art.height)
    ms = [(i, m.resize(art.size, Image.LANCZOS)) for i, m in masks]
    x = (W - art.width) // 2
    y = (H - art.height) // 2

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        idx = 0

        def frame(img: Image.Image) -> None:
            nonlocal idx
            img.convert("RGB").save(tmp / f"f{idx:04d}.png")
            idx += 1

        # A. 훅 (0~1.5s)
        for _ in range(int(1.5 * FPS)):
            c = Image.new("RGB", (W, H), CREAM)
            d = ImageDraw.Draw(c)
            f = font("DMSerifDisplay-normal-400.ttf", 92)
            ty = 700
            for ln in wrap(d, hook, f, W - 160):
                d.text((W / 2, ty), ln, font=f, fill=INK, anchor="ma")
                ty += 108
            d.text((W / 2, ty + 40), "digital coloring demo", font=font("DMSans-normal-500.ttf", 30),
                   fill=MUTED, anchor="ma")
            frame(c)

        # B. 채색 진행 (1.5~12s) — 큰 면부터 하나씩 칠해 나간다
        span = int(10.5 * FPS)
        steps = max(1, len(ms))
        per = max(1, span // steps)
        for i in range(span):
            want = min(steps, i // per + 1)
            c = Image.new("RGB", (W, H), CREAM)
            c.paste(base_lines, (x, y))
            for _, m in ms[:want]:
                c.paste(art, (x, y), m)
            frame(c)

        # C. 끝자막 (12~15s)
        for _ in range(int(3 * FPS)):
            c = Image.new("RGB", (W, H), CREAM)
            d = ImageDraw.Draw(c)
            small = fit(colored, 420, 420)
            c.paste(small, (int((W - small.width) / 2), 360))
            d.text((W / 2, 850), title, font=font("DMSerifDisplay-normal-400.ttf", 76), fill=INK, anchor="ma")
            ty = 950
            for ln in wrap(d, sub, font("DMSans-normal-500.ttf", 40), W - 180):
                d.text((W / 2, ty), ln, font=font("DMSans-normal-500.ttf", 40), fill=MUTED, anchor="ma")
                ty += 52
            cx = W / 2 - 52
            for col in dots:
                d.ellipse([cx - 20, 1090, cx + 20, 1130], fill=col, outline=INK, width=3)
                cx += 52
            d.text((W / 2, 1240), "Available on Amazon", font=font("DMSans-normal-600.ttf", 44), fill=INK, anchor="ma")
            d.text((W / 2, 1760), "digital coloring demo", font=font("DMSans-normal-500.ttf", 28), fill=MUTED, anchor="ma")
            frame(c)

        mp4 = out_dir / f"{stem}.mp4"
        cmd = [
            "ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS),
            "-i", str(tmp / "f%04d.png"), "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-r", "30", "-movflags", "+faststart", str(mp4),
        ]
        subprocess.run(cmd, check=True)
        return mp4


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--book", default="book01-one-bloom")
    ap.add_argument("--out", default="output/marketing/today")
    ap.add_argument("--pins", type=int, default=5)
    ap.add_argument("--videos", type=int, default=1)
    ap.add_argument("--pages", default="", help="쉼표로 지정. 비우면 폴더의 01~ 순서")
    ap.add_argument("--asin", default="", help="Live 확인 후 amazon.com/dp/<ASIN> 링크용")
    args = ap.parse_args()

    pdir = ROOT / "books" / args.book / "pages"
    if not pdir.is_dir():
        print(f"도안 폴더가 없습니다: {pdir}", file=sys.stderr)
        return 2
    if args.pages:
        paths = [pdir / f"{p.strip()}{'' if p.strip().endswith('.png') else '.png'}" for p in args.pages.split(",")]
    else:
        paths = sorted(p for p in pdir.glob("*.png") if p.name != "README.md")
    paths = [p for p in paths if p.is_file()]
    if not paths:
        print("쓸 도안이 없습니다.", file=sys.stderr)
        return 2

    out = ROOT / args.out
    out.mkdir(parents=True, exist_ok=True)
    title, sub = SUBS.get(args.book, ("Warm Page Press", "Easy coloring books"))
    asin = args.asin.strip()
    link = f"https://www.amazon.com/dp/{asin}" if asin else "https://www.amazon.com/dp/<ASIN: Live 확인 필요>"

    manifest = {"book": args.book, "generated_for": out.name, "asin": asin or None, "items": []}
    rows = []

    for i in range(args.pins):
        page = paths[i % len(paths)]
        lines_im = load_page(page)
        dots = palette_for(page.stem)
        colored, _ = fill_regions(lines_im, dots)
        hook = HOOKS[i % len(HOOKS)]
        name = f"pin-{i + 1:02d}-{page.stem}.png"
        make_pin(lines_im, colored, hook, dots, out / name)
        caption = f"{hook}\nSingle-sided, large-print botanicals — {title} ({sub}).\n{link}"
        manifest["items"].append({"type": "pin", "file": name, "page": page.name, "hook": hook})
        rows.append((name, "Pinterest", hook, caption))

    for i in range(args.videos):
        page = paths[(args.pins + i) % len(paths)]
        lines_im = load_page(page)
        dots = palette_for(page.stem)
        colored, masks = fill_regions(lines_im, dots)
        hook = HOOKS[(args.pins + i) % len(HOOKS)]
        stem = f"short-{i + 1:02d}-{page.stem}"
        mp4 = make_short(lines_im, colored, masks, hook, title, sub, dots, out, stem)
        if mp4:
            caption = (f"{hook}\n{title} — {sub}. Digital coloring demo.\nThe book is in my bio. "
                       f"Search \"{title}\" on Amazon.\n#adultcoloringbook #flowercoloring #cozynight #largeprint")
            manifest["items"].append({"type": "short", "file": mp4.name, "page": page.name, "hook": hook})
            rows.append((mp4.name, "TikTok + Reels", hook, caption))

    copy_md = ["# 게시 큐 — 복사해서 올리기", "", f"- 책: {title} — {sub}",
               f"- 링크: {link}", "- 영상·핀 하단에 `digital coloring demo` 표기 유지(실물 채색 아님)", ""]
    for name, where, hook, caption in rows:
        copy_md += [f"## `{name}` → {where}", "", "```", caption, "```", ""]
    (out / "copy.md").write_text("\n".join(copy_md), encoding="utf-8")
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"완료 — {out} · 핀 {args.pins} · 영상 {len([r for r in rows if r[1].startswith('TikTok')])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
