#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Warm Page Press 패밀리룩 v2 — 3권 목업 생성기 (Pillow).

v1(HTML 목업)과 같은 계약으로 v1·v2 안을 모두 렌더해 120px 비교가 가능하게 한다.
  python3 build_mockup_v2.py v1|v2a|v2b   → <spec>-covers/lv1~3.png
  python3 build_mockup_v2.py sheet        → family-look-3books-v2.png
"""
from __future__ import annotations
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
V1 = HERE.parent / "family-look-v1"
FONTS = V1 / "fonts"

CREAM = (247, 240, 228)
INK = (42, 61, 63)
ACCENT = {1: (174, 81, 52), 2: (49, 83, 111), 3: (83, 115, 74)}
PPI = 56.470588          # 8.5in = 480px (v1 목업과 같은 배율)

SERIF = "DMSerifDisplay-normal-400.ttf"
SERIF_IT = "DMSerifDisplay-italic-400.ttf"
SANS = {w: f"DMSans-normal-{w}.ttf" for w in (300, 400, 500, 600, 700, 800)}


KR_FONT = "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.otf"


def F(name, size):
    """size = 픽셀 (목업 캔버스 기준)."""
    return ImageFont.truetype(str(FONTS / name), max(6, int(round(size))))


def FP(name, pt):
    """pt(포인트)를 목업 픽셀로 바꿔 연다. 8.5in = 480px 이므로 1pt = 0.784px."""
    return F(name, pt * PPI / 72.0)


def KR(size):
    return ImageFont.truetype(KR_FONT, max(6, int(round(size))))


def px(v):
    return int(round(v * PPI))


BOOKS = [
    dict(lv=1, no="01", h=8.5, spine=0.198, kicker="ROOMS IN", kicker_pt=15,
         title=[("Little Things", SERIF)],
         sub="Bold & Easy Miniature Rooms & Dollhouse Corners",
         band="LEVEL 1 · 15–30 MIN",
         art="art-lv1.png", hero="hero-lv1-cut.png"),
    dict(lv=2, no="02", h=11, spine=0.243, kicker="THE WEEKEND", kicker_pt=16,
         title=[("Workshop", SERIF)],
         sub="Classic Cars, Tool Sheds, Fishing & Cabin Scenes for Men",
         band="LEVEL 2 · 60–90 MIN",
         art="art-lv2.png", hero="hero-lv2-cut.png"),
    dict(lv=3, no="03", h=11, spine=0.243, kicker="FINE LINE SANCTUARY", kicker_pt=13,
         title=[("Sunlit Greenhouse", SERIF)],
         sub="Lived-in Greenhouse & Conservatory Scenes",
         band="LEVEL 3 · 100–180 MIN",
         art="art-lv3.png", hero="hero-lv3-cut.png"),
]

# 판·창·띠의 기하 (in)
SPEC = {
    "v1":  dict(plate_full=False, plate_top=0.34, plate_h=2.21, plate_x=0.51, plate_w=7.48,
                plate_r=0.12, arch_bulge=0.0, art_top=2.79, art_inset=0.51, window_r=1.7,
                band_h=0.72, title_base=(40, 40, 38), sub_pt=12.0, pad=0.30, keyline=True,
                title_top_pad=0.16),
    "v2a": dict(plate_full=True, plate_top=0.0, plate_h=(2.68, 2.60, 2.60), plate_x=0.0, plate_w=8.5,
                plate_r=0.0, arch_bulge=0.28, art_top=0.0, art_inset=0.0, window_r=0.0,
                band_h=0.42, title_base=(80, 92, 68), sub_pt=11.0, pad=0.50, keyline=False,
                title_top_pad=0.30),
    "v2b": dict(plate_full=False, plate_top=0.26, plate_h=(2.45, 2.74, 2.74), plate_x=0.30, plate_w=7.90,
                plate_r=0.10, arch_bulge=0.0, art_top=("same",), art_inset=0.0, window_r=0.0,
                band_h=0.56, title_base=(58, 64, 60), sub_pt=12.5, pad=0.34, keyline=False,
                title_top_pad=0.24),
}


def draw_tracked(d, text, font, fill, x, y, tracking_em=0.0, center_x=None, right_x=None):
    widths = [d.textlength(ch, font=font) for ch in text]
    track = tracking_em * font.size
    total = sum(widths) + track * (len(text) - 1)
    if center_x is not None:
        x = center_x - total / 2
    if right_x is not None:
        x = right_x - total
    for ch, w in zip(text, widths):
        d.text((x, y), ch, font=font, fill=fill)
        x += w + track
    return total


def crop_to(img, ar_t, focus=0.35):
    ar_s = img.width / img.height
    if ar_s > ar_t:
        nw = int(img.height * ar_t)
        img = img.crop(((img.width - nw) // 2, 0, (img.width + nw) // 2, img.height))
    else:
        nh = int(img.width / ar_t)
        top = int((img.height - nh) * focus)
        img = img.crop((0, top, img.width, top + nh))
    return img


def rounded_top_mask(size, r):
    w, h = size
    m = Image.new("L", (w * 4, h * 4), 0)
    d = ImageDraw.Draw(m)
    d.rounded_rectangle([0, 0, w * 4 - 1, h * 4 - 1], radius=int(r * 4), fill=255)
    d.rectangle([0, h * 4 - int(r * 4), w * 4 - 1, h * 4 - 1], fill=255)
    return m.resize((w, h), Image.LANCZOS)


def plate_shape(size, r, bulge):
    """간판 판 실루엣: 위 사각 + 아래로 볼록한 아치(차양) 꼬리. r·bulge는 px."""
    w, h = size
    s = 2
    m = Image.new("L", (w * s, h * s), 0)
    d = ImageDraw.Draw(m)
    body = (h - bulge) * s
    if r:
        d.rounded_rectangle([0, 0, w * s - 1, body - 1], radius=max(1, r * s), fill=255)
    else:
        d.rectangle([0, 0, w * s - 1, body - 1], fill=255)
    if bulge:
        d.ellipse([0, (h - 2 * bulge) * s, w * s - 1, h * s - 1], fill=255)
    return m.resize((w, h), Image.LANCZOS)


def make_cover(b, spec_key):
    sp = SPEC[spec_key]
    lv = b["lv"]
    W, H = px(8.5), px(b["h"])
    cover = Image.new("RGB", (W, H), CREAM)

    # ---- 삽화: v2는 위쪽 도련까지 깔고 간판이 위를 덮는다
    band_top = H - px(sp["band_h"])
    ax = px(sp["art_inset"])
    aw = W - 2 * ax
    if isinstance(sp["art_top"], tuple):
        ay = px(sp["plate_top"] + (sp["plate_h"][lv - 1] if isinstance(sp["plate_h"], tuple) else sp["plate_h"]))
    else:
        ay = px(sp["art_top"])
    ah = band_top - ay
    art = crop_to(Image.open(V1 / b["art"]).convert("RGB"), aw / ah)
    art = art.resize((aw, ah), Image.LANCZOS)
    if sp["window_r"]:
        cover.paste(art, (ax, ay), rounded_top_mask((aw, ah), sp["window_r"]))
    else:
        cover.paste(art, (ax, ay))

    # ---- 주인공(순백 선화) — 창 가운데
    hero = Image.open(V1 / b["hero"]).convert("RGBA")
    # 주인공은 '간판 아래 보이는 창' 안에만 놓는다
    ph_in0 = sp["plate_h"][lv - 1] if isinstance(sp["plate_h"], tuple) else sp["plate_h"]
    vis_top = ay + (px(sp["plate_top"] + ph_in0) if sp["art_top"] == 0 else 0)
    vis_h = band_top - vis_top
    hh = int(vis_h * (0.52 if sp["plate_full"] else 0.56))
    hero = hero.resize((max(1, int(hero.width * hh / hero.height)), hh), Image.LANCZOS)
    cover.paste(hero, (ax + (aw - hero.width) // 2, vis_top + int(vis_h * 0.48) - hero.height // 2), hero)

    d = ImageDraw.Draw(cover)

    # ---- 간판 판
    pxx, pyy = px(sp["plate_x"]), px(sp["plate_top"])
    ph_in = sp["plate_h"][lv - 1] if isinstance(sp["plate_h"], tuple) else sp["plate_h"]
    pw, ph = px(sp["plate_w"]), px(ph_in)
    shape = plate_shape((pw, ph), px(sp["plate_r"]), px(sp["arch_bulge"]))
    plate = Image.new("RGB", (pw, ph), INK)
    cover.paste(plate, (pxx, pyy), shape)
    d = ImageDraw.Draw(cover)

    if spec_key == "v1":
        ins = px(0.10)
        d.rounded_rectangle([pxx + ins, pyy + ins, pxx + pw - ins, pyy + ph - ins],
                            radius=px(0.05), outline=CREAM, width=max(1, px(1.5 / 72)))
        d.rounded_rectangle([ax, ay, ax + aw - 1, ay + ah - 1], radius=px(sp["window_r"]),
                            outline=INK, width=max(1, px(1.5 / 72)))

    # ---- 제목 블록: 판 안에 들어가는 최대 크기
    cx = pxx + pw / 2
    avail = pw - 2 * px(sp["pad"])
    base = sp["title_base"][lv - 1]
    sub_pt = sp["sub_pt"]
    top_pad = px(sp["title_top_pad"])
    usable_h = (ph - px(sp["arch_bulge"])) - top_pad - px(0.34)

    kick_pt = b.get("kicker_pt", 0) if b.get("kicker") else 0

    def block_h(s):
        lh = sum((t[2] if len(t) > 2 else 1.0) for t in b["title"]) * s * 1.04
        kick = kick_pt * 1.9 if kick_pt else 0
        sub_gap = px(0.11) * 72 / PPI if b["sub"] else 0
        sub_h = sub_pt * 1.6 if b["sub"] else 0
        return kick + lh + sub_gap + sub_h

    s = base
    while s > 16:
        f = FP(SERIF, s)
        if all(d.textlength(t[0], font=FP(t[1], s * (t[2] if len(t) > 2 else 1.0))) <= avail for t in b["title"]) and block_h(s) * PPI / 72 <= usable_h:
            break
        s -= 1
    lh = s * 1.04 * PPI / 72.0
    y = pyy + top_pad
    if kick_pt:
        kf = FP(SANS[600], kick_pt)
        while d.textlength(b["kicker"], font=kf) > avail and kick_pt > 6:
            kick_pt -= 0.5
            kf = FP(SANS[600], kick_pt)
        draw_tracked(d, b["kicker"], kf, (240, 232, 218), 0, y, tracking_em=0.20, center_x=cx)
        y += kick_pt * 1.9 * PPI / 72.0
    print(f"  Lv{b['lv']} {spec_key}: title {s}pt, block {block_h(s)*PPI/72:.0f}px, usable {usable_h:.0f}px")
    for t in b["title"]:
        text, fname = t[0], t[1]
        fs = s * (t[2] if len(t) > 2 else 1.0)
        d.text((cx, y), text, font=FP(fname, fs), fill=CREAM, anchor="ma")
        y += fs * 1.04 * PPI / 72.0
    if b["sub"]:
        y += px(0.11)
        fs = sub_pt
        while d.textlength(b["sub"], font=FP(SANS[500], fs)) > avail and fs > 6:
            fs -= 0.25
        d.text((cx, y), b["sub"], font=FP(SANS[500], fs), fill=(243, 235, 222), anchor="ma")

    # ---- 컬렉션 번호 (판 우하단, 아치 꼬리 위)
    draw_tracked(d, f"No. {b['no']}", FP(SANS[600], 8.5), (247, 240, 228, 200),
                 pxx + pw - px(sp["pad"]) - px(0.55), pyy + ph - px(sp["arch_bulge"]) - px(0.26),
                 tracking_em=0.22)

    # ---- 하단 레벨 띠
    d.rectangle([0, band_top, W - 1, H - 1], fill=ACCENT[lv])
    lab_f = FP(SANS[700], 12)
    lab_y = band_top + (px(sp["band_h"]) - lab_f.size * 1.15) / 2
    draw_tracked(d, b["band"], lab_f, CREAM, px(sp["pad"] if spec_key != "v2a" else 0.42), lab_y, tracking_em=0.15)
    dia = px(0.105); gap = px(0.075)
    x0 = W - px(0.42) - 3 * dia - 2 * gap
    cy = band_top + px(sp["band_h"]) / 2
    for i in range(3):
        bx = x0 + i * (dia + gap)
        box = [bx, cy - dia / 2, bx + dia, cy + dia / 2]
        if i < lv:
            d.ellipse(box, fill=CREAM)
        else:
            d.ellipse(box, outline=CREAM, width=max(1, px(1.4 / 72)))
    draw_tracked(d, "WARM PAGE PRESS", FP(SANS[700], 7.5), (247, 240, 228),
                 W - px(0.42) - 3 * dia - 2 * gap - px(0.55) - px(1.55), lab_y + px(0.012),
                 tracking_em=0.20)
    return cover


def make_spine(b, spec_key, height_px):
    w = max(3, px(b["spine"]))
    sp = Image.new("RGB", (w, height_px), CREAM)
    d = ImageDraw.Draw(sp)
    band_h = px(SPEC[spec_key]["band_h"])
    d.rectangle([0, height_px - band_h, w, height_px], fill=ACCENT[b["lv"]])
    dia = max(2, px(0.050))
    for i in range(b["lv"]):
        cy = height_px - px(0.13) - i * px(0.075)
        d.ellipse([(w - dia) // 2, cy - dia / 2, (w + dia) // 2, cy + dia / 2], fill=CREAM)
    return sp


def book_image(b, spec_key):
    cv = make_cover(b, spec_key)
    sp = make_spine(b, spec_key, cv.height)
    full = Image.new("RGB", (sp.width + cv.width, cv.height), CREAM)
    full.paste(sp, (0, 0)); full.paste(cv, (sp.width, 0))
    return cv, full


def render_all(spec_key):
    out = HERE / f"{spec_key}-covers"; out.mkdir(exist_ok=True)
    for b in BOOKS:
        cv, full = book_image(b, spec_key)
        cv.save(out / f"lv{b['lv']}.png"); full.save(out / f"lv{b['lv']}-withspine.png")
        print("rendered", out / f"lv{b['lv']}.png", cv.size)


def thumb(img, w):
    return img.resize((w, max(1, round(img.height * w / img.width))), Image.LANCZOS)


def sheet(spec_key="v2a"):
    render_all(spec_key)
    W, H = 1740, 1230
    page = Image.new("RGB", (W, H), (242, 234, 218))
    d = ImageDraw.Draw(page)
    d.text((56, 44), "WARM PAGE PRESS · FAMILY LOOK", font=KR(12), fill=(122, 106, 86))
    d.text((56, 62), "One press, one window.", font=F(SERIF, 34), fill=INK)
    sysname = {"v2a": "The Shop Window System — v2 「간판이 창 위에 걸린다」",
               "v2b": "The Shop Window System — v2b 「띄운 간판」",
               "v1": "The Shop Window System — v1 (비교용)"}[spec_key]
    d.text((56, 108), sysname, font=KR(26), fill=INK)
    d.text((W - 56, 58), "3 books · 2 trims · 1 brand\nLv.1 8.5×8.5in 88p · Lv.2·3 8.5×11in 108p\n2026-12-05 · 목업 렌더 (검토용)",
           font=KR(12), fill=(110, 97, 82), anchor="ra", align="right", spacing=6)

    books = [(b, book_image(b, spec_key)[1]) for b in BOOKS]
    gap = 52
    total = sum(f.width for _, f in books) + gap * (len(books) - 1)
    x = (W - total) // 2
    base_y = 196 + max(f.height for _, f in books)
    for b, full in books:
        page.paste(full, (x, base_y - full.height))
        cap_y = base_y + 20
        d.text((x + full.width // 2, cap_y), f"LEVEL {b['lv']}", font=F(SANS[700], 10), fill=(138, 122, 100), anchor="ma")
        nm = " ".join(t[0] for t in b["title"]).replace(":", "")
        d.text((x + full.width // 2, cap_y + 18), nm, font=F(SERIF, 17), fill=INK, anchor="ma")
        spec_txt = f"8.5×{b['h']} in · {88 if b['lv']==1 else 108}p · WPP-L{b['lv']}-01"
        d.text((x + full.width // 2, cap_y + 42), spec_txt, font=KR(11), fill=(123, 108, 88), anchor="ma")
        x += full.width + gap

    ty = base_y + 86
    d.line([(56, ty), (W - 56, ty)], fill=(203, 190, 170), width=1)
    d.text((W // 2, ty + 12), "아마존 썸네일 120px · 3초 식별 테스트", font=KR(11), fill=(122, 106, 86), anchor="ma")
    xs = W // 2 - 232
    for b, full in books:
        t = thumb(full, 120)
        page.paste(t, (xs, ty + 38))
        d.text((xs + 60, ty + 38 + t.height + 6), f"Lv.{b['lv']} · 120px", font=KR(10), fill=(123, 108, 88), anchor="ma")
        xs += 148
    t = thumb(books[1][1], 88)
    page.paste(t, (xs + 10, ty + 38 + 6))
    d.text((xs + 54, ty + 38 + t.height + 12), "Lv.2 · 88px", font=KR(10), fill=(123, 108, 88), anchor="ma")

    fy = H - 92
    d.line([(56, fy - 16), (W - 56, fy - 16)], fill=(203, 190, 170), width=1)
    chips = [("#F7F0E4", "CREAM"), ("#2A3D3F", "INK"), ("#AE5134", "LV.1"), ("#31536F", "LV.2"), ("#53734A", "LV.3")]
    cx = 56
    for hexv, lab in chips:
        c = tuple(int(hexv[i:i + 2], 16) for i in (1, 3, 5))
        d.rectangle([cx, fy, cx + 40, fy + 24], fill=c, outline=(200, 190, 172))
        d.text((cx + 20, fy + 28), lab, font=KR(9), fill=(123, 108, 88), anchor="ma")
        d.text((cx + 20, fy + 38), hexv, font=KR(9), fill=(150, 136, 116), anchor="ma")
        cx += 56
    rule = {"v2a": "그릴 3요소 — ① 전폭 잉크 간판 판(8.5 × 2.68in / 2.60in, 아래 아치 꼬리 0.28in) ② 도련까지 차는 삽화 창(삽화 면적 63.5% / 72.5%) ③ 하단 레벨 띠(0.42in). 큰 줄 69/62/66pt · 키커 15/16/13pt · 부제 DM Sans 11pt.",
            "v2b": "그릴 3요소 — ① 띄운 잉크 간판 판(7.90 × 2.52in, 여백 0.30in) ② 도련까지 차는 삽화 창 ③ 하단 레벨 띠(0.56in).",
            "v1": "그릴 3요소 — ① 간판 판 7.48 × 2.21in ② 아치 쇼윈도(여백 0.51in) ③ 하단 레벨 띠 0.72in. 제목 40/40/38pt."}[spec_key]
    d.text((cx + 16, fy + 2), rule, font=KR(11), fill=(110, 97, 82))

    out = HERE / (f"family-look-3books-{spec_key}.png" if spec_key != "v2a" else "family-look-3books-v2.png")
    page.save(out)
    print("sheet ->", out)


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else "v2a"
    if arg == "sheet":
        sheet("v2a")
    elif arg == "sheets":
        for k in ("v1", "v2a", "v2b"):
            render_all(k)
    elif arg in SPEC:
        render_all(arg)
