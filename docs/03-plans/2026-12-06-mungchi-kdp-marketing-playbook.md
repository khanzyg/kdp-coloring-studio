---
date: 2026-12-06
agent: mungchi
topic: "KDP 마케팅 실행 플레이북 — 핀터레스트·틱톡 소재 규격, D+0 체크리스트, A+ 모듈, 키워드 7칸, Amazon Ads 캠페인·판정표"
status: draft
based_on: docs/01-meeting-notes/2026-12-06-mungchi-kdp-marketing-council.md
decides_pending: docs/04-decisions/2026-12-06-mungchi-kdp-marketing-decision-request.md
---

# KDP 마케팅 실행 플레이북 (2026-12-06)

회의록(§1~§8)의 결정을 **그대로 실행하는 문서**다. 4대장 안이 갈린 곳은 §7 판정을 따르고, 여기 없는 것은 회의록 원문(§2~§5)에서 꺼낸다.

기준 숫자 `[확인]`: US **$9.99 · 60% · 인쇄비 $2.84 · 순로열티 $3.15** / UK **£7.99 · 60% · £2.64** / 손익분기 ACOS **31.5%**(US) · **33.0%**(UK) / CPC 상한 **$0.32(10%) · $0.25(8%) · $0.16(5%)**.

## 1. 채널 — 핀터레스트 1순위, 숏폼은 틱톡+릴스 동시

| | 핀터레스트 (1순위) | 틱톡 + 인스타 릴스 (2순위·같은 파일) |
| --- | --- | --- |
| 형식 | 정적 핀 **1000×1500 PNG(2:3)**, 영상 핀은 9~15초 | 세로 **1080×1920 mp4**, **9~15초**, 무음 마스터 + 앱 음원 |
| 하루 | **5핀** (도안·훅을 다르게) | **1편** (같은 파일 두 곳) |
| 시간 | **10:00 KST** = 전날 20:00 ET | **10:00 KST** (틱톡·릴스 같이) |
| 자막 | 이미지 상단에 짧은 문구(70~90px), 하단 20% 비움 | 화면 중앙 상단, 56~68px 굵은 산세리프, 검은 테두리, 상·하단 250px 회피 |
| 링크 | **핀마다 `amazon.com/dp/<ASIN>`** — 팔로워 조건 없음 | 프로필 링크 1개. 틱톡은 **1,000 팔로워 또는 Verified Business** 전까지 링크 불가 → 바이오에 `Search "One Bloom at a Time" on Amazon` |
| 캡션 | 검색문 1개 + 설명 2문장 + 태그 0~2개 | 훅 1문장 + 책 1문장 + `The book is in my bio.` + 태그 4개 |
| 보드/태그 | Botanical Coloring · Cozy Stress Relief · Coloring Gift Ideas · Warm Page Press | `#adultcoloringbook #flowercoloring #cozynight #largeprint` |

**훅 후보(그대로 쓸 문장)** — 게시하며 반응 좋은 것만 남긴다.

- 핀터레스트: "One page. 15 calm minutes." / "No bleed-through. Single-sided botanicals." / "Too tired for tiny details? Try this." / "40 easy flowers. One calm evening." / "Color one page, then stop."
- 틱톡·릴스: "POV: your phone is off and it's just one bloom." / "Stop buying coloring books with tiny details." / "Watch the last petal." / "One flower. Ten minutes. Brain off." / "I only color one page a night."

**계정 세팅 10분 체크리스트(회장, 1회)**: ① 같은 이메일로 핀터레스트·틱톡 계정 ② 핸들 `@warmpagepress` 통일 ③ 프로필 사진 = D안 심볼 ④ 영문 소개 `Calm, single-sided coloring books · Available on Amazon` ⑤ 핀터레스트 비즈니스 계정 + 보드 4개 ⑥ 틱톡은 크리에이터 계정(링크는 Live 후) ⑦ 국가/언어 US·English 우선.

**소재는 돈 안 드는 방법으로만 만든다**: `books/<책>/pages/*.png`의 승인 도안 + PIL 팔레트 채색 4단계 + FFmpeg 렌더. **유료 이미지·영상 생성 크레딧은 쓰지 않는다**(회의 조건: 과금 0원). 손으로 색칠한 실물 영상이 아니므로 캡션·자막에 `Digital coloring demo` 표기(제미나이·클로드 위험 지적).

## 2. Live D+0~D+3 체크리스트

| 순서 | 할 일 | 담당 | 분 | 완료 조건 |
| --- | --- | --- | --- | --- |
| 1 | 상품 페이지 확인 — ASIN(주소창 10자), 표지, 판본, $9.99, Look Inside | 뭉치(캡처·대조표) → 회장 확인 | 10+3 | 두 권 모두 구매 가능 상태. **KDP Title ID(11자)로 URL을 조립하지 않는다** |
| 2 | Amazon Author Central 연결 — 저자명 `Warm Page Press`, 사진, 소개, 두 권 클레임, Follow 켬 | 회장(문안 뭉치) | 15 | 두 권이 저자 페이지에 뜸 |
| 3 | A+ Content 제출 — §3의 4모듈 | 회장 업로드(이미지 뭉치) | 10 | "Under review" 표시. 반려 시 사유 기록 |
| 4 | 첫 게시 — 핀 5 + 숏 1(틱톡·릴스) | 회장 | 10~15 | 링크 클릭 확인(폰에서 직접) |
| 5 | 시리즈 페이지 — 1·2권 묶기 | 회장 | 5 | 시리즈에 두 권 표시 |
| 6 | 백엔드 키워드 7칸 — §4 | 회장 입력 | 10 | 저장 후 24시간 내 반영 |
| 7 | 기준선 기록 — BSR·리뷰 0·순위 | 뭉치 | 0 | `docs/02-market-research/`에 1줄 |
| 8 | (결정 ③ 시) 저자용 책 1부 주문 | 회장 | 5 | 주문번호 기록 |

## 3. A+ Content 4모듈 (KDP 페이퍼백, 최대 5모듈)

규격 `[확인]`: RGB JPG/PNG · 2MB 미만 · 300dpi 권장 · 텍스트는 오버레이 박스에.

| # | 모듈 | 이미지 | 문구(1줄) | 무엇을 보여주나 |
| --- | --- | --- | --- | --- |
| 1 | Standard Image Header With Text | **970×600** | "40 calm, single-sided botanical pages for unhurried evenings." | 표지 + 펼침 내지 목업 |
| 2 | Standard Three Images and Text | **300×300** ×3 (권장 600×600) | ① "Single-sided — no bleed-through." ② "Wide lines, big shapes." ③ "Test your colors first." | ① 단면 인쇄 실물 크롭 ② 도안 확대 ③ 색 시험면(3색 원) |
| 3 | Standard Image & Text Overlay | **970×300** (권장 1940×600) | "8.5 × 11 in · matte · 88 pages you can finish in one sitting." | 내지 3장 가로 배치 |
| 4 | Standard Comparison Chart | **150×300** ×N | "One Bloom at a Time" vs "One Wish at a Time" | 1·2권만(시범 3권은 Live 후) |

`Scene Walk`·미니 아트프린트는 **1·2권에 실제로 들어간 지면이 확인된 경우에만** 넣는다(없으면 반려·반품). 시범 3권용 A+는 그 3권이 Live일 때 별도로 만든다.

## 4. 백엔드 키워드 7칸 교체안 (뭉치 최종안)

규칙: 제목·부제에 이미 있는 단어(`one`, `bloom`, `wish`, `time`, `bold`, `easy`, `flower`/`christmas`, `coloring`, `book`)는 빼고, 한 칸 50자 이내, 경쟁 브랜드·`free`·`best seller` 금지. **기존 7칸과 겹치는 표현은 교체 전에 지운다.**

**1권 《One Bloom at a Time》**

| # | 키워드 |
| --- | --- |
| 1 | `large print botanical line art for women` |
| 2 | `stress relief gift for mom grandma seniors` |
| 3 | `single sided pages colored pencil swatch` |
| 4 | `mindful quiet evening hobby self care` |
| 5 | `birthday mothers day present for her` |
| 6 | `beginner friendly petal garden scenes` |
| 7 | `screen free calm activity for adults` |

**2권 《One Wish at a Time》**

| # | 키워드 |
| --- | --- |
| 1 | `cozy holiday scenes for women and teens` |
| 2 | `stocking stuffer gift for mom grandma` |
| 3 | `snowy village single sided pages` |
| 4 | `quiet advent evening activity adults` |
| 5 | `large print seasonal line art beginners` |
| 6 | `stress relief festive self care` |
| 7 | `december january present for her` |

카테고리는 **Live 후 7일 BSR을 보고** 결정한다. 지금은 현재 3칸 유지(Flowers & Landscapes / Coloring Books for Grown-Ups › General / Crafts & Hobbies › General).

## 5. 리뷰 — 합법 경로만

- 다음 쇄·시범 3권 원고 말미에 넣을 문구(인센티브 없음):

> Thank you for coloring with us. If these pages gave you a quiet half hour, an honest review helps another reader find them. We read every one — kind or critical.

- 증정본은 **선물로만** 주고, 준 뒤 리뷰를 묻지 않는다. ARC 독자에게도 "정직한 의견"만 부탁.
- **절대 금지 3개**: ① 금전·기프트카드·무료 책과 리뷰 교환 ② 가족·지인·다중 계정 리뷰 ③ "별 5개·긍정 리뷰" 요구.
- 1·2권은 In review라 지금 넣을 수 없다. **고치면 재심사**이므로 Live 후 첫 개정 때 넣는다.

## 6. Amazon Ads — 켜는 조건과 캠페인 사양

**켜는 조건(전부 충족 + 회장 승인)**: Live **D+10 이후** · 리뷰 **3개 이상** · A+ 적용 완료 · 직전 7일 자연판매 10부 이상. 상한 **$70**(일 $5 × 14일). UK는 US 14일 결과(ACOS 25% 이하·주문 5부 이상) 전까지 끈다.

| 캠페인 | 예산 | 입찰 | 타기팅 |
| --- | --- | --- | --- |
| A. Manual Sponsored Products (1권) | 일 **$3** | **$0.22**, Down only | Exact/Phrase **15개** |
| B. Auto (1권) | 일 **$2** | **$0.18**, Down only | 검색어 발굴용 |

- 게재위치 가산 0%. 브랜드·디스플레이 광고는 자격 확인 전 사용하지 않는다.
- **업로드할 키워드 15개**: `flower coloring book for adults` / `large print coloring book for adults` / `adult coloring book flowers` / `cozy coloring book for women` / `garden coloring book adults` / `relaxation coloring book for women` / `simple flower coloring pages` / `floral coloring book for grown ups` / `stress relief coloring book adults` / `mindfulness coloring book flowers` / `colored pencil coloring book` / `landscape coloring book for adults` / `coloring book gift for mom` / `easy flower coloring book` / `one page a day coloring`
- **네거티브 10개**: `kids` · `children` · `toddler` · `free` · `printable` · `pdf` · `kindle` · `mandala` · `swear` · `pixel art`
- **`bold and easy`는 입찰도 네거티브도 하지 않는다** — 키워드 60,000+ 포화, 일 $5로 못 이긴다(12-05 실측).

**판정표 (뭉치가 매일 밤 집계, 회장은 승인만)**

| 시점 | 조건 | 조치 |
| --- | --- | --- |
| 7일 | 노출 0 · 지출 $0 | 타기팅·자격 점검, 입찰 +$0.03 (상한 $0.28) |
| 7일 | 클릭 8+ · 주문 0 | 그 키워드 중지 → 네거티브 |
| 수시 | 지출 $15+ · 주문 0 | 캠페인 중지. 증액 없음 |
| 14일 | ACOS **>50%** | 키워드 중지 또는 입찰 −25% |
| 14일 | ACOS **31.5~50%** | 입찰 −15~20%, A+ 점검 |
| 14일 | ACOS **≤31.5%** · 주문 3+ | 유지. 증액은 **재승인**, 일 $8 상한 |

## 7. 로드맵 (회장 하루 30분 이내)

| 구간 | 뭉치 | 회장 | 돈 |
| --- | --- | --- | --- |
| 지금 (In review, ~12-07 23:14) | 핀·숏폼·캡션 큐, A+ 4모듈, Author Central 문안, 키워드·광고 초안 | SNS 2계정 개설·프로필(20분, 1회) | 0 |
| Live D+0 | ASIN 대조표·첫 큐·기준선 | §2 체크리스트 1~6 | 0 (+결정 ③) |
| D+1~D+9 | 매일 06:00 아침 큐 5줄 · 22:00 BSR 기록 | 매일 10:00 핀 5 + 숏 1 (10~15분) | 0 |
| D+10 | 7일 데이터 → 캠페인 초안·판정 | 광고 승인(→뭉치 집행) | ≤$70 |
| D+24 | 14일 판정 보고(ACOS·CPC·검색어) | 유지/증액/중지 승인 | — |

## 8. 이 플레이북이 하지 않는 것

- SNS 로그인·업로드·댓글 응대 (회장 폰)
- KDP 콘솔 등록·가격 변경 (회장. 레포 규칙 §5-7)
- 리뷰 요청 발송, 지인 리뷰
- 유료 이미지·영상 생성, 유료 광고 툴, 오픈라우터 과금
- 확인 안 된 수치를 사실로 쓰기 — 모르면 `확인 필요`
