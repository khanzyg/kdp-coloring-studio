#!/usr/bin/env python3
"""KDP <One ... at a Time> A안 변환 도구.

완성된 88쪽 내지 PDF를 받아 다음을 적용한다.
  1) 외곽 절취선: 곡선 아치 + 점선 밑변  ->  직선 사각 점선(1.5pt, [7 5]) 504x630pt
  2) 아치 창: 절취선 안쪽 20pt로 들여 '그림 속 액자 프레임'(0.9pt 실선)으로 재작도
  3) 40쪽 공통 절취 안내문을 Large Print(18pt) 문구로 교체
  4) 카드/봉투 어휘를 미니 아트프린트(액자·냉장고·가족 선물) 어휘로 교체
  5) 미사용 Helvetica(Type1, 미임베드) 리소스 정리
  6) 2권 40쪽 색상칸: 하단 세 원 중심을 269.4 / 382.2 / 495pt로 옮기고
     색 이름도 각 원 중심에 중앙 정렬 (문구 끝·원 사이 여백 약 82pt)
  7) 40쪽 도안면 쪽번호: 오른쪽 절취선(x=558)에 붙어 있던 아래꼴을 액자 오른쪽 변
     (x=538) 기준으로 2pt 안쪽(x1=536)까지 들여, 손으로 자를 때 잘리지 않게 한다
  8) 2권 87쪽 'Every card starts with a pencil.' -> 'Every picture starts with a pencil.'
     (카드 어휘 잔존 0 — 'Winter Cardinal' 같은 도안 이름은 낱말 경계로 제외)

안전장치
  - 입력 쪽수를 먼저 확인한다. 88쪽이 아니면 아무것도 쓰지 않고 종료(exit 2).
  - 출력은 같은 디렉터리의 임시 파일에 저장하고, 전체 검증(쪽수·폰트 리소스·절취선
    40쪽·안내문·색상칸·쪽번호 위치·카드 어휘)을 통과한 경우에만 os.replace()로
    출력 경로를 원자적 교체한다.
    실패하면 임시 파일만 지우고 기존 출력 파일은 절대 건드리지 않는다.
  - 40쪽 중 한 쪽이라도 절취선·아치 프레임 교체가 실패하면 ConversionError를 던지고
    출력 PDF를 저장하지 않는다. 부분 변환본이 '인쇄 준비 완료'처럼 보이는 일을 막는다.
  - /F1 폰트 리소스는 /Font 딕셔너리에서 키 자체를 지운다. 키를 null로 덮으면
    Poppler가 `font resource is not a dictionary` 경고를 내므로 금지.

지원 입력
  - 2026-12-03 제작된 88쪽 원본 내지(7~85 홀수쪽에 도안 40장, 하단 색상 원 3개).
  - 이미 이 도구로 변환된 PDF도 받는다. 절취선·문구·색상칸은 해당 페이지가 이미
    적용된 상태면 건너뛰므로 같은 입력을 다시 넣어도 결과가 달라지지 않는다(멱등).
  - 일부만 교정된(절취선은 그대로인데 여백만 만진) 파일처럼 예상 패턴이 없는 입력은
    조용히 넘기지 않고 실패로 끝낸다.

사용: python scripts/apply_a_plan_cut.py <in.pdf> <out.pdf> [--book 1|2]

의존성: PyMuPDF(pymupdf). AGENTS.md의 '표준 라이브러리 + Pillow' 경계 밖이므로
        실행 전 `pip install pymupdf`가 필요하다. (docs/05-reviews/2026-12-03-a-plan-print-audit.md 참고)
"""
import os
import re
import sys
import tempfile

try:
    import pymupdf
except ImportError:  # pragma: no cover - 환경 안내용
    sys.exit("PyMuPDF가 없습니다. `pip install pymupdf` 후 다시 실행하세요. "
             "(이 도구는 PDF 내용 스트림을 직접 고치므로 PyMuPDF가 필요합니다.)")

# --- 기하 ---------------------------------------------------------------
CUT = dict(x=54, y=119, w=504, h=630)   # 7.0 x 8.75 in, 기존 아치 외곽 상자
INSET = 20                              # 절취선과 액자 프레임 사이 여백(pt)

CUT_PAGES = list(range(7, 86, 2))       # 도안 40쪽
CUT_X1 = CUT['x'] + CUT['w']            # 558 — 오른쪽 절취선 x
FRAME_RIGHT = CUT_X1 - INSET            # 538 — 액자 프레임 오른쪽 변
FOLIO_RIGHT = FRAME_RIGHT - 2           # 536 — 쪽번호 오른쪽 끝 목표
FOLIO_CLEAR = 18.0                      # 절취선에서 최소 이격(pt)
EXPECTED_CUTS = len(CUT_PAGES)          # 40
EXPECTED_PAGES = 88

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
NEW_RECT_MARK = f"{CUT['x']} {CUT['y']} {CUT['w']} {CUT['h']} re"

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
    87: [("Every card starts with a pencil.",
          "Every picture starts with a pencil.", 18)],
  },
}

# --- 2권 색상칸 ---------------------------------------------------------
# 기본값은 PR#13(2026-12-04 '색 연습 줄 가로 간격') 배치를 그대로 보존하는 것이다.
# 그 배치는 색 이름 폭에 따라 줄 전체를 가운데로 맞추므로 쪽마다 원 중심이 1~2pt씩
# 움직인다(고정 좌표가 아님). 그래서 고정 좌표 대신 '원 간격 균등 + 좌우 여백 균형'을
# 불변식으로 검사한다. 아래 COLOR_TARGETS 는 옛 82pt 배치(레거시)로 되돌릴 때만 쓴다.
COLOR_TARGETS = (269.4, 382.2, 495.0)   # 원 중심 x (pt) — 레거시 --color-row fix82
COLOR_CY = 70.5                          # 원 중심 y
COLOR_R = 15                             # 반지름
COLOR_GAP = 82.0                         # 레거시 목표 여백
COLOR_GAP_TOL = 1.5                      # 레거시 허용 오차
COLOR_LABEL_Y = 740.62                   # 색 이름 span의 bbox y0
COLOR_LABEL_SIZE = 14
COLOR_CENTER_TOL = 0.3                   # 이름 중심 허용 오차
COLOR_EVEN_TOL = 0.05                    # 원 간격 차이 허용(=81~93pt 모두 통과하는 균등성)
COLOR_BALANCE_TOL = 7.0                  # 양끝 여백 차이 허용(PR#13 은 색 이름 폭에 따라 원 간격이
                                         # 121.97~123.38pt 로 줄어 오른쪽 여백이 최대 17pt까지 커진다)

# 반지름 15pt, 중심 y=70.5인 원 하나를 그리는 경로 블록 (베지어 4개)
CIRCLE_PATH_RE = re.compile(
    r"n\s*[\d.]+\s+70\.5\s+m\s*(?:[\d.]+\s+){6}c\s*"
    r"(?:[\d.]+\s+){6}c\s*(?:[\d.]+\s+){6}c\s*(?:[\d.]+\s+){6}c\s*S")
NUM_RE = re.compile(r"-?\d+(?:\.\d+)?")
LABEL_TM_RE = re.compile(r"(1 0 0 1 )(-?\d+(?:\.\d+)?)( 40\.5 Tm)")


class ConversionError(RuntimeError):
    """변환을 끝까지 적용할 수 없을 때. 출력 파일은 저장하지 않는다."""


class SaveVerifyError(ConversionError):
    """임시 파일 저장 뒤 검증에서 실패했을 때(exit 3). 출력 파일은 교체하지 않는다."""


def stream_text(page):
    return page.read_contents().decode("latin-1")


def spans(page):
    out = []
    for b in page.get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            for s in l["spans"]:
                if s["text"].strip():
                    out.append(s)
    return out


def replace_text(doc, pno, old, new, size=None, verbose=True):
    """한 줄 텍스트를 바꾸고, 가운데 정렬이 유지되도록 x를 보정한다.

    이미 바뀐 문서(같은 문구가 이미 있음)는 호출부에서 걸러 낸다.
    """
    page = doc[pno - 1]
    rects = page.search_for(old)
    if not rects:
        print(f"  ! p{pno}: not found -> {old!r}")
        return False
    old_rect = rects[0]
    c = stream_text(page)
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
            c3 = stream_text(page)
            tm2 = f"BT 1 0 0 1 {x+delta:.4f} {y:.4f} Tm /{font} {sz} Tf {sz*1.2:.1f} TL ({new}) Tj T*"
            c3 = c3.replace(tm, tm2, 1)
            doc.update_stream(page.get_contents()[0], c3.encode("latin-1"))
    if verbose:
        print(f"  p{pno}: {old[:34]!r} -> {new[:34]!r} ({cur:g}->{sz:g}pt)")
    return True


# --- 폰트 리소스 정리 ----------------------------------------------------
FONT_NAME = "F1"          # 미사용 Helvetica 자원의 리소스 이름


def font_dict_xref(doc, page):
    """페이지 Resources/Font 딕셔너리의 xref. 직접 딕셔너리면 None."""
    kind, val = doc.xref_get_key(page.xref, "Resources/Font")
    if kind != "xref":
        return None
    return int(val.split()[0])


def font_dict_xrefs(doc):
    out = []
    for page in doc:
        x = font_dict_xref(doc, page)
        if x is not None and x not in out:
            out.append(x)
    return out


def is_font_object(doc, xref):
    obj = doc.xref_object(xref, compressed=True)
    return "/Type/Font" in obj.replace(" ", "") or "/Type /Font" in obj


def invalid_font_entries(doc):
    """폰트 리소스 딕셔너리에서 '딕셔너리가 아닌' 값을 찾는다.

    Poppler는 폰트 리소스 값이 딕셔너리가 아니면
    `font resource is not a dictionary` 경고를 낸다. 남은 문자열(null 포함)도 여기 해당한다.
    직접 쓴 딕셔너리(kind == 'dict')는 정상 폰트로 본다.
    """
    bad = []
    for x in font_dict_xrefs(doc):
        for key in doc.xref_get_keys(x):
            kind, val = doc.xref_get_key(x, key)
            if kind == "dict":
                continue
            if kind != "xref":
                bad.append((x, key, kind, val))
                continue
            try:
                if not is_font_object(doc, int(val.split()[0])):
                    bad.append((x, key, kind, val))
            except (ValueError, IndexError):
                bad.append((x, key, kind, val))
    return bad


def streams_referencing(doc, name):
    """페이지 내용 스트림과 폼 XObject에서 /name 사용을 찾는다."""
    hits = []
    pat = re.compile(r"/" + re.escape(name) + r"\b")
    for page in doc:
        if pat.search(page.read_contents().decode("latin-1")):
            hits.append(("page", page.number + 1))
        for xobj in page.get_xobjects():
            xref = xobj[0]
            if doc.xref_is_stream(xref):
                if pat.search(doc.xref_stream(xref).decode("latin-1")):
                    hits.append(("xobject", xref))
    return hits


def serialize_entries(doc, xref, drop):
    parts = []
    for key in doc.xref_get_keys(xref):
        if key in drop:
            continue
        kind, val = doc.xref_get_key(xref, key)
        if kind == "name":
            val = "/" + val
        elif kind == "string":
            val = "(" + val.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)") + ")"
        elif kind == "null":
            continue
        parts.append(f"/{key} {val}")
    return "<< " + " ".join(parts) + " >>"


def strip_helvetica(doc):
    """미사용 Helvetica 리소스를 '키 삭제'로 완전히 제거한다.

    이전 구현은 doc.xref_set_key(page.xref, "Resources/Font/F1", "null")을 썼는데,
    페이지에서 간접 객체인 /Font 딕셔너리를 건드리면 PyMuPDF가
    `/F1 (fitz: replace me!)` 문자열을 남긴다. 문자열도 null도 딕셔너리가 아니어서
    Poppler 경고가 그대로 남았다(실제 A안 PDF에서 확인). 그래서
    /Font 객체의 xref를 직접 잡아 키를 빼고 객체를 다시 쓴다.
    """
    removed_streams = 0
    for page in doc:
        c = stream_text(page)
        if f"/{FONT_NAME} " in c:
            c2 = re.sub(r"BT /" + FONT_NAME + r" [\d.]+ Tf [\d.]+ TL ET\n?", "", c)
            if c2 != c:
                doc.update_stream(page.get_contents()[0], c2.encode("latin-1"))
                removed_streams += 1

    # 내용에서 빈 텍스트 오브젝트를 지운 뒤에도 참조가 남아 있으면 리소스를 지우면 안 된다.
    leftover = streams_referencing(doc, FONT_NAME)
    if leftover:
        raise ConversionError(
            f"/{FONT_NAME} 참조가 내용 스트림에 남아 있어 폰트 리소스를 지울 수 없습니다: {leftover[:5]}")

    removed_keys = 0
    for x in font_dict_xrefs(doc):
        drop = set()
        for key in doc.xref_get_keys(x):
            kind, val = doc.xref_get_key(x, key)
            if key == FONT_NAME:
                drop.add(key)
            elif kind in ("string", "null"):
                # 이전 실행이 남긴 'fitz: replace me!' 자리표시자
                drop.add(key)
            elif kind == "xref" and not is_font_object(doc, int(val.split()[0])):
                drop.add(key)
        if drop:
            doc.update_object(x, serialize_entries(doc, x, drop))
            removed_keys += len(drop)

    bad = invalid_font_entries(doc)
    if bad:
        raise ConversionError(f"폰트 리소스에 딕셔너리가 아닌 값이 남아 있습니다: {bad[:5]}")
    return removed_streams, removed_keys


# --- 2권 색상칸 ---------------------------------------------------------
def _fmt(v):
    s = f"{v:.5f}".rstrip("0").rstrip(".")
    return "0" if s in ("", "-0") else s


def shift_path_x(path, dx):
    """원 경로 문자열에서 x좌표(짝수 번째 수)만 dx만큼 옮긴다."""
    out, last, i = [], 0, 0
    for m in NUM_RE.finditer(path):
        out.append(path[last:m.start()])
        tok = m.group(0)
        if i % 2 == 0:
            out.append(_fmt(float(tok) + dx))
        else:
            out.append(tok)
        last, i = m.end(), i + 1
    out.append(path[last:])
    return "".join(out)


def color_labels(page):
    """하단 색 이름 span을 x 순서로 돌려준다."""
    out = [s for s in spans(page)
           if s["size"] == COLOR_LABEL_SIZE and abs(s["bbox"][1] - COLOR_LABEL_Y) < 4]
    return sorted(out, key=lambda s: s["bbox"][0])


def fix_color_row(doc, verbose=True):
    """2권 40쪽 색상 원과 이름을 목표 좌표로 맞춘다. 이미 맞으면 아무것도 바꾸지 않는다."""
    moved_pages, already_pages = 0, 0
    for pno in CUT_PAGES:
        page = doc[pno - 1]
        c = stream_text(page)
        ms = list(CIRCLE_PATH_RE.finditer(c))
        if len(ms) != 3:
            raise ConversionError(
                f"p{pno}: 2권 색상 원이 {len(ms)}개입니다(기대 3개) — 저장하지 않았습니다.")
        labels = color_labels(page)
        if len(labels) != 3:
            raise ConversionError(
                f"p{pno}: 색 이름이 {len(labels)}개입니다(기대 3개) — 저장하지 않았습니다.")

        edits = []
        for i, m in enumerate(ms):
            nums = NUM_RE.findall(m.group(0))
            if len(nums) != 26:
                raise ConversionError(
                    f"p{pno}: 색상 원 {i+1} 경로 좌표가 {len(nums)}개입니다(기대 26개)")
            cx = float(nums[6])          # 첫 베지어 종점 x = 원 중심
            target = COLOR_TARGETS[i]
            dx = target - cx

            # 이름: 원래 중심에 맞춰져 있었으므로 같은 dx만큼 옮기면 중심이 유지된다.
            seg_end = ms[i + 1].start() if i + 1 < len(ms) else len(c)
            seg = c[m.end():seg_end]
            lm = LABEL_TM_RE.search(seg)
            if not lm:
                raise ConversionError(f"p{pno}: 색 이름 텍스트 위치를 찾지 못했습니다(원 {i+1})")
            cur_x = float(lm.group(2))

            if abs(dx) < 0.05:
                continue
            edits.append((m.start(), m.end(), shift_path_x(m.group(0), dx)))
            edits.append((m.end() + lm.start(2), m.end() + lm.end(2), _fmt(cur_x + dx)))

        if not edits:
            already_pages += 1
            continue
        for s, e, t in sorted(edits, reverse=True):
            c = c[:s] + t + c[e:]
        doc.update_stream(page.get_contents()[0], c.encode("latin-1"))
        moved_pages += 1

    if verbose:
        print(f"2권 색상칸: {moved_pages}쪽 교정, {already_pages}쪽 이미 목표 좌표")


def color_row_metrics(doc):
    """색상칸 실측값(원 중심, 이름 중심, 여백)을 쪽별로 돌려준다."""
    rows = []
    for pno in CUT_PAGES:
        page = doc[pno - 1]
        c = stream_text(page)
        ms = list(CIRCLE_PATH_RE.finditer(c))
        centers = [float(NUM_RE.findall(m.group(0))[6]) for m in ms]
        labels = color_labels(page)
        name_centers = [(s["bbox"][0] + s["bbox"][2]) / 2 for s in labels]
        try_txt = [s for s in spans(page) if s["text"].strip() == "Try your colors"]
        text_end = try_txt[0]["bbox"][2] if try_txt else None
        text_x0 = try_txt[0]["bbox"][0] if try_txt else None
        gaps = []
        if len(centers) == 3 and text_end is not None:
            gaps = [centers[0] - COLOR_R - text_end,
                    centers[1] - COLOR_R - (centers[0] + COLOR_R),
                    centers[2] - COLOR_R - (centers[1] + COLOR_R)]
        rows.append(dict(page=pno, centers=centers, name_centers=name_centers,
                         text_x0=text_x0, text_end=text_end, gaps=gaps,
                         names=[s["text"] for s in labels]))
    return rows


def color_problems(doc):
    """색상칸 불변식: 원 3개, 이름 3개, 이름=원 중심, 원 간격 균등, 좌우 여백 균형.

    PR#13 배치는 쪽마다 줄 전체가 가운데로 미세하게 움직이므로 고정 좌표 대신
    균등성과 양끝 균형을 본다(옛 82pt 배치도 균등하면 통과한다).
    """
    problems = []
    for row in color_row_metrics(doc):
        pno = row["page"]
        c = row["centers"]
        if len(c) != 3:
            problems.append(f"p{pno}: 색상 원 {len(c)}개")
            continue
        if len(row["name_centers"]) != 3:
            problems.append(f"p{pno}: 색 이름 {len(row['name_centers'])}개")
        else:
            for i, (got, want) in enumerate(zip(row["name_centers"], c)):
                if abs(got - want) > COLOR_CENTER_TOL:
                    problems.append(f"p{pno}: 이름{i+1} 중심 {got:.2f} != 원 중심 {want:.2f}")
        d1, d2 = c[1] - c[0], c[2] - c[1]
        if abs(d1 - d2) > COLOR_EVEN_TOL:
            problems.append(f"p{pno}: 원 간격 {d1:.2f} != {d2:.2f}")
        if row["text_x0"] is None:
            problems.append(f"p{pno}: 'Try your colors' 문구 없음")
            continue
        left = row["text_x0"] - CUT['x']
        right = CUT_X1 - (c[2] + COLOR_R)
        if abs(left - right) > COLOR_BALANCE_TOL:
            problems.append(
                f"p{pno}: 좌우 여백 {left:.2f} / {right:.2f}pt (차이 {abs(left - right):.2f}"
                f" > {COLOR_BALANCE_TOL:g})")
    return problems


# --- 쪽번호(아래꼴) -------------------------------------------------------
CARD_RE = re.compile(r"\b(cards?)\b", re.I)   # 'Winter Cardinal' 같은 도안 이름은 제외
FOLIO_BLOCK = (r"BT\n1 0 0 1 ([\d.]+) ([\d.]+) Tm\n/(\S+) ([\d.]+) Tf\n"
               r"([\d.]+) TL\n\(")


def find_folio(page):
    """도안면 오른쪽 아래 쪽번호 span(그 쪽 번호와 같은 숫자 하나)을 찾는다."""
    want = str(page.number + 1)
    for s in spans(page):
        if s["text"].strip() != want:
            continue
        x0, y0, x1, y1 = s["bbox"]
        if x1 > 500 and y0 > 650 and s["size"] < 13:
            return s
    return None


def fix_folios(doc, verbose=True):
    """40쪽 쪽번호를 오른쪽 절취선에서 떼어 액자 오른쪽 변에 맞춘다(멱등)."""
    moved, already, missing, failed = 0, 0, [], []
    for pno in CUT_PAGES:
        page = doc[pno - 1]
        s = find_folio(page)
        if s is None:
            missing.append(pno)
            continue
        if abs(s["bbox"][2] - FOLIO_RIGHT) < 0.3:
            already += 1
            continue
        width = s["bbox"][2] - s["bbox"][0]
        c = stream_text(page)
        m = re.search(FOLIO_BLOCK + re.escape(s["text"].strip()) + r"\) Tj", c)
        if not m:
            failed.append(pno)
            continue
        block = (f"BT\n1 0 0 1 {FOLIO_RIGHT - width:.4f} {m.group(2)} Tm\n"
                 f"/{m.group(3)} {m.group(4)} Tf\n{m.group(5)} TL\n({s['text'].strip()}) Tj")
        doc.update_stream(page.get_contents()[0],
                          (c[:m.start()] + block + c[m.end():]).encode("latin-1"))
        moved += 1
    if missing or failed:
        raise ConversionError(
            f"쪽번호를 찾지 못했습니다 — 저장하지 않았습니다: 없음 {missing}, "
            f"스트림 패턴 불일치 {failed}")
    if verbose:
        print(f"쪽번호: {moved}쪽 액자 오른쪽 변({FOLIO_RIGHT:g}pt)으로 이동"
              + (f", {already}쪽 이미 적용" if already else ""))


def folio_problems(doc):
    """쪽번호가 절취선에서 떨어져 있고 다른 글자와 겹치지 않는지 확인한다."""
    problems = []
    for pno in CUT_PAGES:
        page = doc[pno - 1]
        folio = find_folio(page)
        if folio is None:
            problems.append(f"p{pno}: 쪽번호 없음")
            continue
        fb = pymupdf.Rect(folio["bbox"])
        if abs(fb.x1 - FOLIO_RIGHT) > 0.3:
            problems.append(f"p{pno}: 쪽번호 오른쪽 끝 {fb.x1:.2f} != {FOLIO_RIGHT}")
        if CUT_X1 - fb.x1 < FOLIO_CLEAR:
            problems.append(
                f"p{pno}: 쪽번호와 절취선 사이 {CUT_X1 - fb.x1:.2f}pt < {FOLIO_CLEAR:g}pt")
        for s in spans(page):
            if s["text"].strip() == folio["text"].strip():
                continue
            if pymupdf.Rect(s["bbox"]).intersects(fb):
                problems.append(f"p{pno}: 쪽번호가 {s['text'][:20]!r}와 겹칩니다")
    return problems


def card_leftovers(doc):
    """카드 어휘(card / cards) 잔존을 쪽별로 찾는다."""
    hits = []
    for page in doc:
        for m in CARD_RE.finditer(page.get_text()):
            hits.append((page.number + 1, m.group(0)))
    return hits


# --- 본 변환 -------------------------------------------------------------
PREVIEW_OLD = ("1.15 w\n1 J\n"
               "n 62 345 m 62 544.3333 l 62 561.127 102.1329 575 151.5 575 c 200.8671 575 241 561.127 241 544.3333 c 241 345 l\nS\n"
               ".95 w\n[1.3 3.5] 0 d\nn 62 345 m 241 345 l S")
PREVIEW_NEW = ("0.9 w\n0 J\n[4 3] 0 d\nn 54 337 195 246 re S\n[] 0 d\n1.0 w\n"
               "n 62 345 m 62 544.3333 l 62 561.127 102.1329 575 151.5 575 c 200.8671 575 241 561.127 241 544.3333 c 241 345 l S")
PREVIEW_MARK = "n 54 337 195 246 re S"


def convert(doc, book, color_row="keep"):
    if len(doc) != EXPECTED_PAGES:
        raise ConversionError(
            f"입력이 {len(doc)}쪽입니다. 이 도구는 {EXPECTED_PAGES}쪽 내지만 지원합니다 — "
            "기존 출력 파일은 건드리지 않았습니다.")

    # 1) 절취선 — 한 쪽이라도 실패하면 전체를 중단한다. 이미 적용된 쪽은 건너뛴다.
    n_arch, n_done, failed = 0, 0, []
    for pno in CUT_PAGES:
        c = stream_text(doc[pno - 1])
        if NEW_RECT_MARK in c:
            n_done += 1
            continue
        if OLD_ARCH not in c:
            failed.append(f"p{pno}: 곡선 아치 패턴 없음")
            continue
        if OLD_BASE not in c:
            failed.append(f"p{pno}: 점선 밑변 패턴 없음")
            continue
        c = c.replace(OLD_ARCH, NEW_BLOCK)
        c = c.replace(OLD_BASE, "")
        doc.update_stream(doc[pno - 1].get_contents()[0], c.encode("latin-1"))
        n_arch += 1
    if failed:
        raise ConversionError(
            f"절취선 교체 실패 {len(failed)}쪽 / 40쪽 — 출력 PDF를 저장하지 않았습니다.\n  "
            + "\n  ".join(failed))
    if n_arch + n_done != EXPECTED_CUTS:
        raise ConversionError(
            f"절취선 교체 {n_arch}쪽 + 적용 완료 {n_done}쪽, 기대 {EXPECTED_CUTS}쪽 — 저장하지 않았습니다.")
    print(f"절취선 교체 {n_arch}쪽" + (f" (이미 적용된 {n_done}쪽 유지)" if n_done else ""))

    if book == 2:
        page = doc[0]
        c = stream_text(page)
        if PREVIEW_MARK in c:
            print("p1 미리보기는 이미 직선 사각형")
        elif PREVIEW_OLD in c:
            doc.update_stream(page.get_contents()[0],
                              c.replace(PREVIEW_OLD, PREVIEW_NEW).encode("latin-1"))
            print("p1 미리보기 카드도 직선 사각형으로 교체")
        else:
            raise ConversionError("2권 p1 미리보기 패턴 불일치 — 저장하지 않았습니다.")

    # 2) 문구 — 이미 바뀐 문서는 건너뛴다(멱등).
    missing_copy = []
    for pno, edits in BOOK_COPY.get(book, {}).items():
        for old, new, size in edits:
            if old in doc[pno - 1].get_text():
                if not replace_text(doc, pno, old, new, size):
                    missing_copy.append(f"p{pno}: {old[:40]!r}")
            elif new in doc[pno - 1].get_text():
                continue            # 이미 적용된 문서
            else:
                missing_copy.append(f"p{pno}: {old[:40]!r}")
    if missing_copy:
        raise ConversionError("문구 교체 실패 — 저장하지 않았습니다.\n  " + "\n  ".join(missing_copy))

    old_cut = "Cut along the arch, sides and dotted base."
    n_cut = 0
    for pno in CUT_PAGES:
        page = doc[pno - 1]
        if old_cut in page.get_text():
            if replace_text(doc, pno, old_cut, CUT_COPY, 18, verbose=False):
                n_cut += 1
        elif CUT_COPY in page.get_text():
            n_cut += 1            # 이미 적용된 문서
    print(f"절취 안내문 교체 {n_cut}쪽")
    if n_cut != n_arch + n_done:
        raise ConversionError(
            f"안내문 {n_cut}쪽이 절취선 {n_arch + n_done}쪽과 다릅니다 — 저장하지 않았습니다.")

    # 3) 2권 색상칸 — 기본은 PR#13 배치를 그대로 보존(그 밖의 편집으로 배치가 흔들리지 않았는지 확인)
    color_before = None
    if book == 2:
        color_before = color_row_metrics(doc)
        if color_row == "fix82":
            fix_color_row(doc)
        else:
            print("2권 색상칸: PR#13 배치 그대로 보존")

    # 4) 쪽번호 — 오른쪽 절취선에서 떼어 낸다
    fix_folios(doc)

    # 5) 카드 어휘 잔존 확인(교체 뒤 남으면 실패)
    left = card_leftovers(doc)
    if left:
        raise ConversionError(
            "카드 어휘가 남아 있습니다 — 저장하지 않았습니다: "
            + ", ".join(f"p{p}:{t}" for p, t in left[:8]))
    print("카드 어휘 잔존 0")

    # 6) 폰트 리소스
    removed_streams, removed_keys = strip_helvetica(doc)
    print(f"Helvetica 리소스 정리: 내용 스트림 {removed_streams}쪽, /Font 키 {removed_keys}개")

    # 7) 색상칸 배치가 편집 중에 흔들리지 않았는지(보존 모드)
    if book == 2 and color_row == "keep":
        after = color_row_metrics(doc)
        drift = [(a["page"], a["centers"], b["centers"])
                 for a, b in zip(color_before, after)
                 if [round(v, 2) for v in a["centers"]] != [round(v, 2) for v in b["centers"]]
                 or [round(v, 2) for v in a["name_centers"]] != [round(v, 2) for v in b["name_centers"]]]
        if drift:
            raise ConversionError(
                "색상칸 배치가 보존되지 않았습니다 — 저장하지 않았습니다: "
                + ", ".join(f"p{d[0]}" for d in drift[:6]))
        print("색상칸 좌표 보존 확인(40쪽)")


def verify_saved(path, book):
    """저장된 파일을 다시 열어 이번에 고친 항목이 살아 있는지 확인한다."""
    doc = pymupdf.open(path)
    problems = []
    if len(doc) != EXPECTED_PAGES:
        problems.append(f"쪽수 {len(doc)}")
    bad = invalid_font_entries(doc)
    if bad:
        problems.append(f"딕셔너리 아닌 폰트 리소스 {len(bad)}건")
    if streams_referencing(doc, FONT_NAME):
        problems.append("내용에 /F1 참조 잔존")
    rects = sum(stream_text(doc[pno - 1]).count(NEW_RECT_MARK) for pno in CUT_PAGES)
    if rects != EXPECTED_CUTS:
        problems.append(f"직선 절취선 {rects}/{EXPECTED_CUTS}")
    old = sum(stream_text(doc[pno - 1]).count("n 54 119 m 54 665 l") for pno in CUT_PAGES)
    if old:
        problems.append(f"옛 곡선 아치 {old}")
    txt = "".join(p.get_text() for p in doc)
    if txt.count(CUT_COPY) != EXPECTED_CUTS:
        problems.append(f"안내문 {txt.count(CUT_COPY)}/{EXPECTED_CUTS}")
    problems.extend(folio_problems(doc))
    left = card_leftovers(doc)
    if left:
        problems.append("카드 어휘 잔존 " + ", ".join(f"p{p}:{t}" for p, t in left[:5]))
    if book == 2:
        problems.extend(color_problems(doc))
    doc.close()
    return problems


def print_color_report(doc):
    rows = color_row_metrics(doc)
    gaps = [g for r in rows for g in r["gaps"]]
    if not gaps:
        print("색상칸 실측: 없음")
        return
    sp1 = [r["centers"][1] - r["centers"][0] for r in rows]
    sp2 = [r["centers"][2] - r["centers"][1] for r in rows]
    print(f"색상칸 여백 실측(40쪽): 문구끝→원1 {min(r['gaps'][0] for r in rows):.2f}"
          f"~{max(r['gaps'][0] for r in rows):.2f}pt, "
          f"원1→원2 {min(sp1):.2f}~{max(sp1):.2f}pt, 원2→원3 {min(sp2):.2f}~{max(sp2):.2f}pt")
    centers = [c for r in rows for c in r["centers"]]
    print(f"색상 원 중심 x: {min(centers):.2f}~{max(centers):.2f} (PR#13: 쪽별 1~2pt 이동)")


def main():
    usage = ("사용: python scripts/apply_a_plan_cut.py <in.pdf> <out.pdf> "
             "[--book 1|2] [--color-row keep|fix82]")
    if len(sys.argv) < 3:
        sys.exit(usage)
    src, dst = sys.argv[1], sys.argv[2]
    book = int(sys.argv[sys.argv.index("--book") + 1]) if "--book" in sys.argv else 1
    color_row = sys.argv[sys.argv.index("--color-row") + 1] if "--color-row" in sys.argv else "keep"
    if color_row not in ("keep", "fix82"):
        sys.exit(f"--color-row 는 keep 또는 fix82: {usage}")

    if not os.path.isfile(src):
        sys.exit(f"입력 파일이 없습니다: {src}")
    outdir = os.path.dirname(os.path.abspath(dst))
    if not os.path.isdir(outdir):
        sys.exit(f"출력 디렉터리가 없습니다: {outdir}")

    tmp = None
    doc = None
    try:
        doc = pymupdf.open(src)
        convert(doc, book, color_row)
        fd, tmp = tempfile.mkstemp(prefix=".a-plan-", suffix=".tmp", dir=outdir)
        os.close(fd)
        doc.save(tmp, garbage=3, deflate=True)
        doc.close()
        doc = None

        problems = verify_saved(tmp, book)
        if problems:
            raise SaveVerifyError("저장 뒤 검증 실패: " + ", ".join(problems))

        os.replace(tmp, dst)     # 같은 디렉터리 안에서 원자적 교체
        tmp = None
    except SaveVerifyError as e:
        print(f"\n중단: {e}", file=sys.stderr)
        sys.exit(3)
    except ConversionError as e:
        print(f"\n중단: {e}", file=sys.stderr)
        sys.exit(2)
    except Exception as e:  # 저장·교체 단계의 예기치 못한 오류도 기존 파일을 지키고 임시만 지운다
        print(f"\n중단(예외): {type(e).__name__}: {e}", file=sys.stderr)
        sys.exit(2)
    finally:
        if doc is not None:
            doc.close()
        if tmp is not None and os.path.exists(tmp):
            os.remove(tmp)

    print("saved", dst)
    check = pymupdf.open(dst)
    print_color_report(check)
    check.close()


if __name__ == "__main__":
    main()
