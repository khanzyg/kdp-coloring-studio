#!/usr/bin/env python3
"""KDP <One ... at a Time> A안 변환 도구.

완성된 88쪽 내지 PDF를 받아 다음을 적용한다.
  1) 외곽 절취선: 곡선 아치 + 점선 밑변  ->  직선 사각 점선(1.5pt, [7 5]) 504x630pt
  2) 아치 창: 절취선 안쪽 20pt로 들여 '그림 속 액자 프레임'(0.9pt 실선)으로 재작도
  3) 40쪽 공통 절취 안내문을 Large Print(18pt) 문구로 교체
  4) 카드/봉투 어휘를 미니 아트프린트(액자·냉장고·가족 선물) 어휘로 교체
  5) 미사용 Helvetica(Type1, 미임베드) 리소스 정리

사용: python3 apply_a_plan_cut.py <in.pdf> <out.pdf> [--book 1|2]
"""
import sys, re
import pymupdf

# --- 기하 ---------------------------------------------------------------
CUT = dict(x=54, y=119, w=504, h=630)   # 7.0 x 8.75 in, 기존 아치 외곽 상자
INSET = 20                              # 절취선과 액자 프레임 사이 여백(pt)

OLD_ARCH = ("1.15 w\n1 J\n"
            "n 54 119 m 54 665 l 54 711 167 749 306 749 c 445 749 558 711 558 665 c 558 119 l\nS")
OLD_BASE = ".95 w\n[1.3 3.5] 0 d\nn 54 119 m 558 119 l S"

def inset_path(x0=54, y0=119, x1=558, y1=749, d=INSET):
    """원 아치 경로를 사방 d pt 안쪽으로 축척해 같은 모양의 닫힌 경로를 만든다."""
    sx = (x1 - x0 - 2*d) / (x1 - x0)
    sy = (y1 - y0 - 2*d) / (y1 - y0)
    X = lambda x: x0 + d + (x - x0) * sx
    Y = lambda y: y0 + d + (y - y0) * sy
    pts = [(54,119),(54,665),(54,711),(167,749),(306,749),(445,749),(558,711),(558,665),(558,119)]
    p = [(round(X(a),2), round(Y(b),2)) for a,b in pts]
    return (f"{p[0][0]} {p[0][1]} m {p[1][0]} {p[1][1]} l "
            f"{p[2][0]} {p[2][1]} {p[3][0]} {p[3][1]} {p[4][0]} {p[4][1]} c "
            f"{p[5][0]} {p[5][1]} {p[6][0]} {p[6][1]} {p[7][0]} {p[7][1]} c "
            f"{p[8][0]} {p[8][1]} l h")

NEW_BLOCK = ("1.5 w\n0 J\n[7 5] 0 d\n"
             f"n {CUT['x']} {CUT['y']} {CUT['w']} {CUT['h']} re S\n"
             "[] 0 d\n0.9 w\n"
             f"n {inset_path()} S")

CUT_COPY = "Cut along the dashed line."   # 40쪽 공통, 18pt

BOOK_COPY = {
  1: {
    6: [("For a keepsake, color a flower, then cut along its frame.",
         "Color a flower, cut along the dashed line, then frame it.", 15)],
  },
  2: {
    1: [("Color a card. Send a wish.", "Color it. Frame it. Share it.", 35),
        ("1   Choose a card", "1   Choose a picture", 20),
        ("Use the circles below the card", "Use the circles below the picture", 15),
        ("3   Cut and give", "3   Cut and frame", 23),
        ("After coloring, cut along the curved frame, the sides",
         "After coloring, cut along the dashed line.", 17),
        ("and the dotted line below the card. Write a note on",
         "Write a name or a short note on the back.", 17),
        ("the blank back and tuck the card into an envelope.",
         "Then frame it, or give it to someone you love.", 17)],
    5: [("Find a card", "Find a picture", 35),
        ("Christmas cards", "Christmas pictures", 21),
        ("Winter cards", "Winter pictures", 21),
        ("Each card has a blank back for your own message.",
         "Each picture has a blank back for your message.", 14)],
    6: [("Bold & Easy Christmas and Winter Coloring Cards",
         "Bold & Easy Christmas and Winter Coloring Book", 17),
        ("Twenty Christmas cards and twenty winter cards.",
         "Twenty Christmas pictures and twenty winter pictures.", 16),
        ("Color the front. Send a note on the back.",
         "Color the picture. Write a few words on the back.", 18)],
  },
}


def spans(page):
    out = []
    for b in page.get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            for s in l["spans"]:
                if s["text"].strip():
                    out.append(s)
    return out


def replace_text(doc, pno, old, new, size=None, verbose=True):
    """한 줄 텍스트를 바꾸고, 가운데 정렬이 유지되도록 x를 보정한다."""
    page = doc[pno - 1]
    rects = page.search_for(old)
    if not rects:
        print(f"  ! p{pno}: not found -> {old!r}")
        return False
    old_rect = rects[0]
    c = page.read_contents().decode("latin-1")
    esc = re.escape(old)
    m = re.search(r"BT 1 0 0 1 ([\d.]+) ([\d.]+) Tm /(\S+) ([\d.]+) Tf [\d.]+ TL \(" + esc + r"\) Tj T\*", c)
    if not m:
        print(f"  ! p{pno}: stream pattern not found -> {old!r}")
        return False
    x, y, font, cur = float(m.group(1)), float(m.group(2)), m.group(3), float(m.group(4))
    sz = size or cur
    tm = f"BT 1 0 0 1 {x:.4f} {y:.4f} Tm /{font} {sz} Tf {sz*1.2:.1f} TL ({new}) Tj T*"
    c2 = c[:m.start()] + tm + c[m.end():]
    doc.update_stream(page.get_contents()[0], c2.encode("latin-1"))
    page = doc[pno - 1]
    r2 = page.search_for(new)
    if r2:
        centered = abs((old_rect.x0 + old_rect.x1) / 2 - page.rect.width / 2) < 6
        if centered:
            delta = (old_rect.x0 + old_rect.x1) / 2 - (r2[0].x0 + r2[0].x1) / 2
        else:
            delta = old_rect.x0 - r2[0].x0
        if abs(delta) > 0.3:
            c3 = page.read_contents().decode("latin-1")
            tm2 = f"BT 1 0 0 1 {x+delta:.4f} {y:.4f} Tm /{font} {sz} Tf {sz*1.2:.1f} TL ({new}) Tj T*"
            c3 = c3.replace(tm, tm2, 1)
            doc.update_stream(page.get_contents()[0], c3.encode("latin-1"))
    if verbose:
        print(f"  p{pno}: {old[:34]!r} -> {new[:34]!r} ({cur:g}->{sz:g}pt)")
    return True


def strip_helvetica(doc):
    removed = 0
    for page in doc:
        c = page.read_contents().decode("latin-1")
        if "/F1 " in c:
            c2 = re.sub(r"BT /F1 [\d.]+ Tf [\d.]+ TL ET\n?", "", c)
            if c2 != c:
                doc.update_stream(page.get_contents()[0], c2.encode("latin-1"))
        # 페이지 리소스에서 미사용 F1 제거
        for f in page.get_fonts(full=True):
            if f[3] == "Helvetica" and f[4] == "F1":
                try:
                    doc.xref_set_key(page.xref, "Resources/Font/F1", "null")
                    removed += 1
                except Exception:
                    pass
    return removed


PREVIEW_OLD = ("1.15 w\n1 J\n"
               "n 62 345 m 62 544.3333 l 62 561.127 102.1329 575 151.5 575 c 200.8671 575 241 561.127 241 544.3333 c 241 345 l\nS\n"
               ".95 w\n[1.3 3.5] 0 d\nn 62 345 m 241 345 l S")
PREVIEW_NEW = ("0.9 w\n0 J\n[4 3] 0 d\nn 54 337 195 246 re S\n[] 0 d\n1.0 w\n"
               "n 62 345 m 62 544.3333 l 62 561.127 102.1329 575 151.5 575 c 200.8671 575 241 561.127 241 544.3333 c 241 345 l S")


def main():
    src, dst = sys.argv[1], sys.argv[2]
    book = int(sys.argv[sys.argv.index("--book") + 1]) if "--book" in sys.argv else 1
    doc = pymupdf.open(src)
    if len(doc) != 88:
        print(f"! 예상 88쪽, 실제 {len(doc)}쪽")

    n_arch = 0
    for pno in range(7, 86, 2):
        page = doc[pno - 1]
        c = page.read_contents().decode("latin-1")
        if OLD_ARCH not in c:
            print(f"  ! p{pno}: 절취선 패턴 불일치")
            continue
        c = c.replace(OLD_ARCH, NEW_BLOCK)
        c = c.replace(OLD_BASE, "")
        doc.update_stream(page.get_contents()[0], c.encode("latin-1"))
        n_arch += 1
    print(f"절취선 교체 {n_arch}쪽")

    if book == 2:
        page = doc[0]
        c = page.read_contents().decode("latin-1")
        if PREVIEW_OLD in c:
            doc.update_stream(page.get_contents()[0], c.replace(PREVIEW_OLD, PREVIEW_NEW).encode("latin-1"))
            print("p1 미리보기 카드도 직선 사각형으로 교체")
        else:
            print("! p1 미리보기 패턴 불일치")

    for pno, edits in BOOK_COPY.get(book, {}).items():
        for old, new, size in edits:
            replace_text(doc, pno, old, new, size)

    n_cut = 0
    for pno in range(7, 86, 2):
        if replace_text(doc, pno, "Cut along the arch, sides and dotted base.",
                        CUT_COPY, 18, verbose=False):
            n_cut += 1
    print(f"절취 안내문 교체 {n_cut}쪽")

    removed = strip_helvetica(doc)
    print(f"Helvetica 리소스 정리 {removed}건")

    doc.save(dst, garbage=3, deflate=True)
    print("saved", dst)


if __name__ == "__main__":
    main()
