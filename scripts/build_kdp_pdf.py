#!/usr/bin/env python3
"""
build_kdp_pdf.py — 컬러링북 도안 PNG 폴더를 KDP 인쇄용 흑백 PDF 한 권으로 합본한다.

기본 규격 (KDP Paperback, 미국 대형 판형 / No Bleed)
  - 페이지: 8.5 x 11 inch (세로) @ 300 dpi = 2550 x 3300 px
  - 무도련(No Bleed): 도안은 테두리에서 0.375 inch(112.5 px) 안쪽에만 놓는다
  - 단면 인쇄(single-sided): 도안 1장 뒤에 빈 흰 페이지 1장을 자동 삽입
    → 도안 40장이면 80쪽. 마커 비침(bleed-through) 방지용이며 이 계열 책의 필수 스펙이다.
  - 흑백 변환: 회색조(L)로 바꿔 인쇄한다. KDP 흑백 내지는 회색 음영을 허용하지만,
    선화는 순수 흑/백에 가까울수록 인쇄가 깔끔하다. 필요하면 --threshold 로 이진화.

사용 예
  python scripts/build_kdp_pdf.py samples/2026-11-28-style-test
  python scripts/build_kdp_pdf.py books/book01-one-bloom/pages -o output/book01-interior.pdf
  python scripts/build_kdp_pdf.py books/book01-one-bloom/pages --no-blank --margin 0.25
  python scripts/build_kdp_pdf.py samples/2026-11-28-style-test --dry-run

주의
  - 입력 이미지는 파일명 자연 정렬(natural sort) 순서로 들어간다. 파일명을 01-, 02- … 로
    두면 페이지 순서가 곧 파일명 순서다.
  - 300 dpi에 못 미치는 원본은 업스케일되어 인쇄에서 뭉개진다. 실행 끝에 페이지별
    "원본 유효 dpi"를 출력하니 300 미만이면 원본을 다시 뽑는 편이 좋다.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

try:
    from PIL import Image, ImageOps
except ImportError:  # pragma: no cover
    sys.exit("Pillow 가 필요합니다:  pip install Pillow")

# ---------------------------------------------------------------- 규격 상수
INCH = 300.0                      # 기준 dpi
PAGE_W_IN, PAGE_H_IN = 8.5, 11.0  # KDP 미국 대형 판형(세로)
DEFAULT_MARGIN_IN = 0.375         # No Bleed 안전 여백(테두리에서)
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}


def parse_size(text: str) -> tuple[float, float]:
    """'8.5x11' / '8.5 x 11' / '8.5X11' → (8.5, 11.0)"""
    m = re.fullmatch(r"\s*([0-9.]+)\s*[xX×]\s*([0-9.]+)\s*", text)
    if not m:
        raise argparse.ArgumentTypeError("판형은 8.5x11 형식으로 적어 주세요.")
    return float(m.group(1)), float(m.group(2))


def natural_key(path: Path):
    """'page2.png' < 'page10.png' 이 되도록 자연 정렬 키를 만든다."""
    parts = re.split(r"(\d+)", path.name.lower())
    return [int(p) if p.isdigit() else p for p in parts]


def collect_images(folder: Path) -> list[Path]:
    files = [
        p for p in folder.iterdir()
        if p.is_file() and p.suffix.lower() in IMAGE_EXTS and not p.name.startswith(".")
    ]
    return sorted(files, key=natural_key)


def fit_box(src_w: int, src_h: int, box_w: int, box_h: int) -> tuple[int, int]:
    """비율을 유지한 채 box 안에 들어가는 최대 크기를 구한다(업스케일 포함)."""
    scale = min(box_w / src_w, box_h / src_h)
    return max(1, round(src_w * scale)), max(1, round(src_h * scale))


def load_line_art(path: Path, threshold: int | None) -> Image.Image:
    """도안을 회색조 선화로 읽는다. 투명 PNG는 흰 배경으로 눕힌다."""
    with Image.open(path) as raw:
        raw.load()
        if raw.mode in ("RGBA", "LA") or (raw.mode == "P" and "transparency" in raw.info):
            rgba = raw.convert("RGBA")
            flat = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
            flat.alpha_composite(rgba)
            img = flat.convert("L")
        else:
            img = raw.convert("L")
    if threshold is not None:
        img = img.point(lambda v: 255 if v >= threshold else 0, mode="L")
    return img


def build(
    src_dir: Path,
    out_pdf: Path,
    page_size: tuple[float, float],
    dpi: float,
    margin_in: float,
    blank_after: bool,
    threshold: int | None,
    dry_run: bool,
) -> int:
    page_w_in, page_h_in = page_size
    page_w = round(page_w_in * dpi)
    page_h = round(page_h_in * dpi)
    margin = round(margin_in * dpi)
    box_w, box_h = page_w - 2 * margin, page_h - 2 * margin
    if box_w <= 0 or box_h <= 0:
        sys.exit(f"여백({margin_in}in)이 페이지({page_w_in}x{page_h_in}in)보다 큽니다.")

    images = collect_images(src_dir)
    if not images:
        sys.exit(f"이미지가 없습니다: {src_dir}  (지원 확장자: {', '.join(sorted(IMAGE_EXTS))})")

    print(f"입력   : {src_dir}  ({len(images)}장)")
    print(f"페이지 : {page_w_in}x{page_h_in}in @ {dpi:g}dpi = {page_w}x{page_h}px, "
          f"여백 {margin_in}in({margin}px), 단면 {'ON(빈 면 삽입)' if blank_after else 'OFF'}")
    print(f"출력   : {out_pdf}")
    print("-" * 78)
    print(f"{'#':>3} {'파일':<34} {'원본 px':>13} {'배치 px':>13} {'유효dpi':>8}")
    print("-" * 78)

    pages: list[Image.Image] = []
    warnings: list[str] = []
    for idx, path in enumerate(images, start=1):
        art = load_line_art(path, threshold)
        src_w, src_h = art.size
        new_w, new_h = fit_box(src_w, src_h, box_w, box_h)
        placed = art.resize((new_w, new_h), Image.LANCZOS)

        page = Image.new("L", (page_w, page_h), 255)
        page.paste(placed, ((page_w - new_w) // 2, (page_h - new_h) // 2))
        pages.append(page)
        if blank_after:
            pages.append(Image.new("L", (page_w, page_h), 255))

        eff_dpi = src_w / (new_w / dpi)
        flag = ""
        if eff_dpi < dpi * 0.99:
            flag = "  ← 원본 해상도 부족"
            warnings.append(f"{path.name}: 유효 {eff_dpi:.0f}dpi (권장 {dpi:g}dpi)")
        name = path.name if len(path.name) <= 34 else path.name[:31] + "..."
        print(f"{idx:>3} {name:<34} {src_w:>6}x{src_h:<6} {new_w:>6}x{new_h:<6} {eff_dpi:>7.0f}{flag}")

    total = len(pages)
    print("-" * 78)
    print(f"도안 {len(images)}장 → PDF {total}쪽"
          f"{' (도안당 빈 면 1쪽 포함)' if blank_after else ''}")

    if warning_list := warnings:
        print("\n[주의] 원본 해상도가 300dpi보다 낮습니다. 인쇄에서 선이 뭉개질 수 있습니다.")
        for w in warning_list:
            print("  -", w)

    if dry_run:
        print("\n--dry-run: 파일을 쓰지 않았습니다.")
        return 0

    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    first, rest = pages[0], pages[1:]
    first.save(
        out_pdf,
        "PDF",
        resolution=float(dpi),
        save_all=True,
        append_images=rest,
        title=out_pdf.stem,
        creator="kdp-coloring-studio/build_kdp_pdf.py",
    )
    size_mb = out_pdf.stat().st_size / (1024 * 1024)
    print(f"\n저장 완료: {out_pdf}  ({total}쪽, {size_mb:.1f} MB)")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="컬러링북 도안 폴더 → KDP 인쇄용 흑백 PDF (8.5x11in, 300dpi, No Bleed, 단면).",
    )
    ap.add_argument("src", type=Path, help="도안 PNG 폴더")
    ap.add_argument("-o", "--out", type=Path, default=Path("output/interior.pdf"),
                    help="출력 PDF 경로 (기본: output/interior.pdf)")
    ap.add_argument("--size", type=parse_size, default=(PAGE_W_IN, PAGE_H_IN),
                    help="판형 WxH 인치 (기본 8.5x11)")
    ap.add_argument("--dpi", type=float, default=INCH, help="해상도 (기본 300)")
    ap.add_argument("--margin", type=float, default=DEFAULT_MARGIN_IN,
                    help="테두리 여백 인치 (기본 0.375)")
    ap.add_argument("--no-blank", dest="blank", action="store_false",
                    help="도안 뒤 빈 면을 넣지 않는다 (양면 인쇄용)")
    ap.add_argument("--threshold", type=int, default=None,
                    help="0~255. 주면 그 값 기준으로 순수 흑/백 이진화")
    ap.add_argument("--dry-run", action="store_true", help="PDF를 쓰지 않고 배치만 확인")
    args = ap.parse_args(argv)
    return build(args.src, args.out, args.size, args.dpi, args.margin,
                 args.blank, args.threshold, args.dry_run)


if __name__ == "__main__":
    raise SystemExit(main())
