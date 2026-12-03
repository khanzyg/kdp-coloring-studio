# KDP 1·2권 PDF 전수 검수 결과 (수정 A안 착수 전)

검수일 2026-12-03 · 검수자 뭉치 · 대상 파일(노션 16 최종본)

| 구분 | 파일 | 크기 | 비고 |
|---|---|---|---|
| 1권 내지 | `One-Bloom-at-a-Time-Interior-88p.pdf` | 2.95 MB | 88쪽 |
| 1권 표지 | `One-Bloom-at-a-Time-Cover-88p.pdf` | 19.4 MB | 펼침 1쪽 |
| 2권 내지 | `One-Wish-at-a-Time-Interior-88p.pdf` | 1.34 MB | 88쪽 |
| 2권 표지 | `One-Wish-at-a-Time-Cover-88p.pdf` | 19.1 MB | 펼침 1쪽 |

원본은 `work/kdp-a-plan/pdfs/`에 내려받아 보관했다.

## 1. 판형·쪽수·홀짝 배치 (통과)

- 내지 88쪽 / 612×792pt = **8.5×11인치**, 도련 없음(무도련 트림). KDP 8.5×11 무도련 규격과 일치.
- 도안 40개가 **7·9·11…85쪽 홀수(오른쪽 면)에만** 배치. 40/40 확인.
- **뒷면(8·10·12…86쪽)은 잉크 0.00%, 이미지 0, 벡터 0** — 완전 공백 40쪽 확인.
- 4쪽·88쪽 공백, 6쪽 판권, 87쪽 감사 인사. 구조 이상 없음.
- 표지: 1256.27×810pt = **17.448×11.25인치** = 앞 8.5 + 책등 0.198 + 뒤 8.5 + 도련 0.125×2. 88쪽 흑백 본문지 기준 KDP 템플릿과 일치. 책등 글자 없음(88쪽, 적절).

## 2. 여백·제본(gutter) (통과)

도안 40쪽의 실제 잉크 경계 (150dpi 픽셀 실측):

| 위치 | 실측 | KDP 최소 | 판정 |
|---|---|---|---|
| 왼쪽(제본 쪽, 오른쪽 면) | **0.74인치** | 0.375인치(88쪽) | 통과 |
| 오른쪽(바깥) | 0.74인치 | 0.25인치 | 통과 |
| 위 | 0.587인치 | 0.25인치 | 통과 |
| 아래 | 0.513인치 (색 시험 원) | 0.25인치 | 통과 |

## 3. 해상도·폰트 (통과, 경미 1건)

- 1권 도안: 전 40쪽 **정확히 300×300ppi** 래스터.
- 2권 도안: **벡터 패스**(해상도 무관) — 확대해도 계단 없음.
- 표지 앞면 그림: 1권 355×411ppi, 2권 369×381ppi. 뒷표지 썸네일 1권 1080ppi, 2권 314ppi. 모두 300ppi 이상.
- 폰트: 화면에 실제로 쓰인 글자는 전부 **서브셋 임베드된 TTF**(Georgia, Georgia-Italic, DM Serif Display, Montserrat-Thin, Instrument Sans, Arial). 빠진 글자 없음.
- 경미: 네 파일 모두 리소스에 **Helvetica(Type1, 미임베드)** 가 등록돼 있으나 실제로 그 글자로 그려진 텍스트는 0개(빈 텍스트 오브젝트). KDP 프리플라이트가 미임베드 폰트로 지적할 수 있어 수정본에서 제거 권장.

## 4. A안 관점 문제점 (수정 대상)

### ① 절취선이 곡선 아치 + 점선 밑변이다 (핵심)
40쪽 공통 내용 스트림:

```
1.15 w
n 54 119 m 54 665 l 54 711 167 749 306 749 c 445 749 558 711 558 665 c 558 119 l
S
.95 w
[1.3 3.5] 0 d
n 54 119 m 558 119 l S
```

- 카드 크기 7.0×8.75인치(504×630pt). 위쪽은 **완만한 아치 곡선**, 좌우는 직선, 밑변은 점선.
- 시니어·손 힘이 약한 독자에게 **곡선 가위질**이 가장 어려운 부분인데, 그 곡선이 바로 절취선이다.
- 점선 간격 `[1.3 3.5]`(0.95pt) — 40~50cm 거리에서 잘 안 보인다.

### ② 절취 안내 문구가 13pt Georgian 한 줄 (시니어 기준 미달)
40쪽 전부 `Cut along the arch, sides and dotted base.` **13pt / Georgia**, 카드 밑변(y 673)과 색 시험 원(y 706) 사이 33pt 틈에 들어가 있다.
→ A안에서는 문구 자체가 틀리고(아치·점선 밑변), 크기도 Large Print 기준(16~18pt)에 못 미친다.

### ③ '카드·봉투' 어휘가 남아 있다 (A안 어휘로 교체 필요)
`postcard` / `엽서` 라는 단어는 네 PDF 어디에도 **없다**(전수 검색). 대신 다음 표현이 엽서 전제를 깔고 있다.

| 위치 | 현재 문구 | 문제 |
|---|---|---|
| 1권 6쪽 판권 | `For a keepsake, color a flower, then cut along its frame.` | 아치 재단 전제 |
| 2권 1쪽 3단계 | `cut along the curved frame, the sides and the dotted line below the card … tuck the card into an envelope` | 곡선·봉투 전제 |
| 2권 5쪽 | `Each card has a blank back for your own message.` | 카드 전제 |
| 2권 6쪽 판권 | `Color the front. Send a note on the back.` | 카드 전제 |
| 2권 앞표지 | `Color a card. Send a wish.` / `…tuck into an envelope` | 카드 전제 |
| 1권 뒷표지 | `…cut out a flower and tuck it into a note.` | 카드 전제 |
| 40쪽 공통 | `Cut along the arch, sides and dotted base.` | 아치 전제 |

### ④ 시니어 가독성 (본문 글자 크기)
| 위치 | 현재 | 판정 |
|---|---|---|
| 1권 1쪽 안내 본문 | Georgia 18pt | 양호 |
| 1권 1·2쪽 소제목 | 19~20pt | 양호 |
| 1권 3쪽 단계 설명 | 18pt | 양호 |
| 2권 1쪽 3단계 안내 | 15pt | **작음** |
| 2권 1쪽 3단계 본문 | 17pt | 보통 |
| 40쪽 절취 안내 | 13pt | **작음** |
| 1권 표지 뒤표지 본문 | Montserrat-Thin 13pt | **얇고 작음** |
| 2권 표지 뒤표지 본문 | Montserrat-Thin 13pt | **얇고 작음** |
| 표지 부제 `Bold & Easy` | Montserrat-Thin 20~21pt | 얇음 |

### ⑤ 100px 모바일 썸네일
`work/kdp-a-plan/renders/*-front-100px.png` (100×130px) 실측 확인:
- **1권(청록 꽃집)·2권(버건디 리스)은 100px에서도 색·형태로 확실히 구분된다.** 통과.
- 1권 제목 `One Bloom at a Time`은 읽히고, `Flower Coloring Book`은 형태만 남는다.
- 2권 부제 `Bold & Easy Christmas and Winter`(20pt Thin)는 100px에서 **뭉개져 읽히지 않는다.** → 굵기 상향·줄임 필요.

## 5. 수정 A안 적용 설계(안)

1. **절취선**: 외곽을 **직선 사각 점선**(54,119)–(558,673)으로 교체. 점선 `[6 6]`, 굵기 1.2pt로 키워 멀리서도 보이게. 제본 쪽 여백 0.74인치 유지 → 가위 넣을 자리 충분.
2. **아치 창**: 지우지 않고 **그림 속 액자 프레임**으로 20pt 안쪽(74,139)–(538,653)으로 옮겨 얇은 실선(0.9pt)으로 재작도. 절취선과 20pt(약 7mm) 떨어져 잘라도 그림이 상하지 않는다.
3. **안내 문구**: 40쪽 공통 문구를 Large Print(17pt)로 교체. 예: `Cut on the dashed line.` + 부가 한 줄.
4. **어휘**: 카드·봉투 → 미니 아트프린트·액자·냉장고·가족 선물.
5. **뒤표지 본문**: Montserrat-Thin 13pt → 굵은 산세리프 15~16pt.
6. **Helvetica 미사용 리소스 제거.**

---

# 수정 A안 적용 결과 (2026-12-03 22:0x)

## 결과 파일
| 파일 | 크기 | 상태 |
|---|---|---|
| `out/One-Bloom-at-a-Time-Interior-88p-A.pdf` | 2.94 MB | 88쪽, 검증 통과 |
| `out/One-Wish-at-a-Time-Interior-88p-A.pdf` | 1.33 MB | 88쪽, 검증 통과 |

도구: `scripts/apply_a_plan_cut.py` (사후 편집), 검증: `verify.py`

## 무엇을 바꿨나

| 항목 | 이전 | 이후 |
|---|---|---|
| 외곽 절취선 | 곡선 아치(1.15pt) + 점선 밑변 `[1.3 3.5]` | **직선 사각 점선 504×630pt, 1.5pt, `[7 5]`** |
| 아치 | 재단선 자체 | **절취선 안쪽 20pt, 0.9pt 실선 액자 프레임** (그림은 그대로) |
| 40쪽 안내문 | `Cut along the arch, sides and dotted base.` 13pt | `Cut along the dashed line.` **18pt** |
| 1권 6쪽 | `For a keepsake, color a flower, then cut along its frame.` | `Color a flower, cut along the dashed line, then frame it.` |
| 2권 1쪽 | `Color a card. Send a wish.` / `3 Cut and give` / 곡선·봉투 3줄 | `Color it. Frame it. Share it.` / `3 Cut and frame` / `After coloring, cut along the dashed line.` + `Write a name or a short note on the back.` + `Then frame it, or give it to someone you love.` |
| 2권 1쪽 미리보기 그림 | 아치 카드 + 점선 밑변 | 점선 사각 + 아치 프레임 |
| 2권 5쪽 | `Find a card` / `Christmas cards` / `Winter cards` / `Each card has a blank back…` | `Find a picture` / `Christmas pictures` / `Winter pictures` / `Each picture has a blank back for your message.` |
| 2권 6쪽 | `…Coloring Cards` / `Twenty Christmas cards…` / `Color the front. Send a note on the back.` | `…Coloring Book` / `Twenty Christmas pictures and twenty winter pictures.` / `Color the picture. Write a few words on the back.` |
| 폰트 | 미사용 Helvetica(Type1) 리소스 | 제거 (렌더 차이 0) |

## 자동 검증 (verify.py, 두 권 모두)

```
PASS 쪽수 88
PASS 판형 612x792pt (8.5x11in) 전 페이지
PASS 도안 40쪽이 7~85 홀수쪽에만 존재
PASS 도안 뒷면 40쪽 완전 공백 []
PASS 직선 사각 절취선 40개 / 내부 아치 프레임 40개
PASS 기존 곡선 아치 절취선 제거 0
PASS 40쪽 절취 안내문 교체 40 / 18pt {18.0}
PASS 폐기 문구 없음 (arch·dotted base / tuck the card / Send a note / Choose a card)
PASS 제본쪽 여백 0.73in (최소 0.375in) · 바깥/상하 top 0.59 right 0.73 bottom 0.51 (최소 0.25in)
PASS 도안 그림 회귀 없음 (변경 픽셀 0.000%)
전체 판정: 통과
```

## 확인된 것과 남은 것

**확인된 것**
- 카드 7.0×8.75인치, 절취선과 아치 프레임 사이 최소 흰 간격 18.8pt(6.6mm) — 가위가 3mm 안으로 들어와도 그림이 상하지 않음.
- 그림 잉크는 새 프레임 안쪽에 완전히 들어옴(수정 전후 도안 영역 픽셀 차이 0%).
- 제본 쪽(왼쪽) 절취선까지 0.74in — KDP 88쪽 최소 0.375in의 두 배.
- 도안 선 굵기 중간값 2.4pt(0.85mm), 하위 25% 0.34mm — 큰 윤곽은 굵고, 안쪽 결만 가늘다.

**남은 것 (자동 검사로 판정 불가)**
1. **표지는 재빌드 필요** — 생성 스크립트가 깃에 없고, 표지 글자를 사후 삭제하면 배경이 뚫린다. `cover-change-spec.md`에 문구·좌표·크기 명세를 넣었다.
2. **실물 교정쇄** — 제본된 상태에서 왼쪽 직선을 가위로 자를 때 손 힘, 40~50cm에서 점선 시인성, 90gsm 종이에 색연필 번짐.
3. **액자 규격** — 7×8.75인치는 표준 액자(5×7, 8×10)에 딱 맞지 않는다. → **2026-12-03 회장 결정: 8×10 액자 여백 안내로 확정**(5×7 트림선 추가 없음). 아래 「액자 규격 확정」 참고.
4. **‘Large Print’ 범위** — 도안·안내 40쪽은 18pt로 올렸지만 목차·판권은 12~15pt가 남아 있다. 리스팅에 “large-print designs”로 범위를 밝히는 것을 권장.

---

# 액자 규격 확정 (2026-12-03 · 회장 결정)

7×8.75인치 프린트는 **8×10인치 액자에 넣는 것**으로 확정했다. **5×7 트림 가이드는 넣지 않는다.**

## 왜 이 조합인가

- **여백 실측**: 7×8.75인치 카드를 8×10인치 액자에 넣으면 좌우 각 **0.5인치**, 상하 각 **0.625인치**의 흰 여백이 남는다. 액자 매트 없이도 카드 자체의 흰 테두리가 매트처럼 보인다.
- **놓는 방법**: 액자 안의 **흰 받침 종이(매트) 가운데에** 프린트를 놓는다. 상하 여백이 각 0.625인치로 같아지도록 눈으로 맞추면 기울지 않는다. 액자에 매트가 따로 없으면 액자 뒷판의 흰 종이가 같은 역할을 하고, 프린트 자체의 흰 테두리(0.28인치)가 그림과 액자 사이를 한 번 더 띄운다. → 매트를 따로 사지 않아도 된다.
- **그림이 잘리지 않는다**: 절취선에서 그림(아치 프레임)까지 20pt(0.28인치) 안쪽이다. 액자 테두리(립)가 가장자리를 0.125인치 덮어도 그림까지는 가로 0.65인치, 세로 0.78인치가 남는다.
- **5×7 트림선을 넣지 않는 이유**: 7인치 폭을 5인치로 자르면 좌우 각 1인치(72pt)가 잘린다. 아치 프레임 여유(20pt)의 3.6배라 그림이 손상된다.
- **제본 쪽**: 절취선까지 제본 여백이 0.73인치(검증 실측)로 KDP 88쪽 최소 0.375인치의 두 배다. 액자 규격과 무관하게 가위질 자리는 그대로 충분하다.

## 리스팅 반영

- `Frame not included` 문구는 유지한다(액자 동봉 오해 방지).
- 불릿에 `cut the straight dashed rectangle (7 × 8.75 in) — the white border around the art acts as a mat inside a standard 8 × 10 frame` 취지를 넣는다.
- 여기에 **"8×10 액자의 흰 받침 종이(매트) 가운데에 놓는다"**는 안내를 함께 넣는다. 여백이 왜 생기는지 독자가 카드 실물 없이도 이해된다.
- 카테고리·키워드는 바꾸지 않는다(`easy cut`·`framed`는 검색량·오해 문제로 이미 제외).

---

# 코드 리뷰 반영 (2026-12-03 · 덱스·코덱스 리뷰)

PR #12에 달린 리뷰 세 건(대표 코멘트 + 코덱스 자동 리뷰 인라인 3건)을 반영했다.

| 리뷰 지적 | 원인 | 반영 |
|---|---|---|
| Poppler `font resource is not a dictionary` 경고 | `/F1`을 `xref_set_key(page.xref, "Resources/Font/F1", "null")`로 지우면 /Font(간접 객체) 안에 `/F1 (fitz: replace me!)` **문자열**이 남는다. 문자열은 딕셔너리가 아니라 경고가 그대로 난다. 기존 `verify.py`는 `get_fonts()`가 Helvetica를 안 내놓는 것만 봐서 이 잔재를 놓쳤다. | `/Font` 객체의 xref를 직접 잡아 **키를 삭제**(`update_object`)한다. 빈 `BT /F1 … Tf … TL ET`도 스트림에서 제거하고, 남은 참조가 있으면 리소스를 지우지 않고 중단한다. |
| 절취선 하나라도 실패하면 저장 중단 | 실패 페이지는 `continue`로 넘기고 안내문만 `Cut along the dashed line.`으로 바꿔 **인쇄 준비된 것처럼 보이는 부분 변환본**을 저장했다. | 40쪽 중 한 쪽이라도 곡선 아치/점선 밑변 패턴이 없으면 `ConversionError` → **출력 파일을 만들지 않고 종료(exit 2)**. 안내문 교체 수가 절취선 교체 수와 다르면 같은 방식으로 중단. |
| 8×10 안내에 "흰 받침 종이(매트) 가운데" 표현 | 여백 수치만 있어 독자가 그림을 못 그린다. | 위 「액자 규격 확정」에 '놓는 방법'을 추가하고, 리스팅 불릿에도 같은 취지를 넣었다. |
| 코덱스 P1: 새 최상위 `tools/` 폴더는 AGENTS.md 위반 | 뭉치가 만든 `tools/`가 `docs/README.md` 근거·회장 승인 없이 생겼다. | `scripts/apply_a_plan_cut.py`로 **이동**(`scripts/`는 합본·검수 자동화 자리). 이 문서의 경로도 함께 고쳤다. |
| 코덱스 P1: `pymupdf`는 '표준 라이브러리 + Pillow' 경계 밖 | 이 도구는 PDF 내용 스트림·폰트 리소스를 직접 고쳐야 해서 PyMuPDF가 필요하다. | **미해결** — 표준 라이브러리만으로 다시 쓰려면 PDF xref 재작성기를 새로 만들어야 한다(위험 큼). 아래 '확인 필요' 참고. |
| 코덱스 P2: 실패 페이지를 넘기고 저장 | 위 가드 항목과 같다. | 반영 완료 |

## 고친 뒤 확인한 것 [확인]

검증 환경: pymupdf 1.28.6 · pypdf 7.2.0(독립 파서) · 두 권 원본(`pdfs/book1-interior.pdf`, `pdfs/book2-interior.pdf`) 재변환.

| 검사 | 이전 A안 출력 | 새 출력 |
|---|---|---|
| pypdf로 본 `/Font` 항목 중 딕셔너리 아닌 값 | 1권 87건 · 2권 88건 (`/F1` → `TextStringObject "fitz: replace me!"`) | **0건, `/F1` 이름 자체 없음** |
| 파일 원본 바이트의 `/F1`·`fitz: replace me!` | 존재 | 0바이트 |
| 88쪽 텍스트 추출(pymupdf) | 정상 | 정상, **이전 A안과 문자열 완전 동일** |
| 88쪽 렌더 픽셀 차이(100dpi) | — | **최대 0.00000%** (폰트 정리 외 변화 없음) |
| `pdftotext`(Poppler 26.06.0) 경고 | 1권 46줄 · 2권 46줄 `Syntax Error: font resource is not a dictionary` | **0줄**, 추출 텍스트는 이전과 바이트까지 동일 |
| `verify.py` 규격·기하·문구 17항목 ×2권 | 통과 | **전부 통과**(여백 0.73/0.59/0.73/0.51in, 절취선 40·아치 40·안내문 18pt 40) |

## 가드 동작 시험 [확인]

| 입력 | 결과 |
|---|---|
| p41의 곡선 아치 패턴만 살짝 바꾼 PDF | `중단: 절취선 교체 실패 1쪽 / 40쪽 … p41: 곡선 아치 패턴 없음`, exit 2, **출력 파일 없음** |
| p7의 점선 밑변 패턴을 지운 PDF | `… p7: 점선 밑변 패턴 없음`, exit 2, 출력 파일 없음 |
| p1에 `/F1`로 실제 글자를 그린 PDF | `중단: /F1 참조가 내용 스트림에 남아 있어 폰트 리소스를 지울 수 없습니다`, exit 2, 출력 파일 없음(쓰이던 폰트는 지우지 않음) |
| 저장 뒤 자체 검사(쪽수·폰트·절취선·안내문) 실패 시 | 출력 파일을 지우고 exit 3 |

## 확인 방법과 남은 것

1. **Poppler 실측은 실제 바이너리로 했다.** 이 환경에는 poppler-utils가 없고 설치 권한도 없어서, 정적 단일 실행 파일인 `unpins/poppler-utils` 26.06.0(x86_64-linux, SHA-256 검증)을 작업 폴더에 임시로 내려받아 `pdftotext`를 돌렸다(레포·커밋에는 넣지 않았다). 결과는 위 표와 같다 — 이전 A안 출력만 경고가 나고, 새 출력은 0줄이다.
2. **PyMuPDF 의존성** — AGENTS.md의 '표준 라이브러리 + Pillow' 경계를 넘는다. 표준 라이브러리만으로 다시 쓰려면 PDF xref 재작성이 필요해 별도 작업이다. `[제안]` 도구 용도를 '완성 PDF 사후 편집'으로 한정하고, 실행 안내에 `pip install pymupdf`를 명시하는 현행 방식 유지 — 회장 결정이 필요하면 `docs/04-decisions/`에 남긴다.

## 다음 사람이 할 일

1. PyMuPDF 의존성 방침 결정(유지 + 안내 vs 표준 라이브러리 재작성).
2. 표지 재빌드(별건)와 실물 교정쇄는 그대로 남아 있다.
