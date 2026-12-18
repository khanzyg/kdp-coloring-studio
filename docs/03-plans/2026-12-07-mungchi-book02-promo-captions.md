---
date: 2026-12-07
agent: mungchi
topic: 2권 《One Wish at a Time》 아마존 출간 첫 홍보 캠페인 — 핀터레스트 3핀 · 인스타 3장 · 세로 숏폼 1편과 채널별 카피
status: ready-to-post (사용자 확인 대기)
book: One Wish at a Time — Bold & Easy Christmas and Winter Coloring Book
asin: B0HV27C198
url: https://www.amazon.com/dp/B0HV27C198
---

# 2권 출간 홍보 소재 팩 (2026-12-07)

> **아직 어디에도 게시하지 않았다.** SNS 게시는 사용자 확인 뒤에 한다.
> 링크 목적지: `https://www.amazon.com/dp/B0HV27C198` (2026-12-07 08:16 KST 상품 페이지에서 ASIN 확인).

## 0. 만든 파일

표지는 **아마존 실제 판매 표지**를, 내지 컷은 **실제 책 7쪽·65쪽**을 그대로 합성했다. 이미지 생성 모델이 글자를 그리지 않으므로 표지 문구가 깨지지 않는다(12-06 "핀 퀄리티" 반려 이후 기준).

| 파일 | 규격 | 쓰는 곳 |
| --- | --- | --- |
| `output/marketing/2026-12-07/pin-01-gift.png` | 1000×1500 (2:3) | 핀터레스트 1번 핀 — 선물 각도 |
| `output/marketing/2026-12-07/pin-02-quiet-hour.png` | 1000×1500 (2:3) | 핀터레스트 2번 핀 — 코지 무드 |
| `output/marketing/2026-12-07/pin-03-look-inside.png` | 1000×1500 (2:3) | 핀터레스트 3번 핀 — 속지 미리보기 |
| `output/marketing/2026-12-07/ig-01-cover.png` | 2160×2700 (4:5) | 인스타 캐러셀 1장 |
| `output/marketing/2026-12-07/ig-02-inside.png` | 2160×2700 (4:5) | 인스타 캐러셀 2장 |
| `output/marketing/2026-12-07/ig-03-gift.png` | 2160×2700 (4:5) | 인스타 캐러셀 3장 |
| `output/marketing/2026-12-07/story-01-cover.jpg` ~ `story-03-cta.jpg` | 1080×1920 (9:16) | 인스타 스토리 3장(링크 스티커용) |
| `output/marketing/2026-12-07/short-vertical-14s.mp4` | 1080×1920 · 14.2초 · H.264/AAC · 소프트 피아노 | 릴스 · 틱톡 · 쇼츠 · 핀터레스트 영상 핀 |

`output/`은 커밋 대상이 아니다. 원본 작업 폴더는 `handoffs/📣-2권-아마존-출간-홍보물-제작/`이고, 재생성 스크립트는 그 안 `scripts/render_pins.py`·`render_social.py`·`render_video.py`다.

### 영상 구성 (14.2초)
1. 0–5.4초 원목 테이블 위 표지 — `One Wish at a Time` / `forty big, bold Christmas & winter designs`
2. 5.4–10초 속지 2장 — `LOOK INSIDE` / `Thick lines.` `Big shapes.` / `one design a page, with a color test row`
3. 10–14.2초 다크 플랫레이 — `On Amazon now` / `Warm Page Press · amazon.com/dp/B0HV27C198`

자막·로고는 상단 240px·하단 450px를 비워 릴스·틱톡 UI에 가리지 않는다. **디지털 채색 시연은 넣지 않았다**(실물과 다른 오해 방지).

## 1. 핀터레스트 (1순위)

보드 4개를 먼저 만들고 하나씩 넣는다: `Bold & Easy Christmas Coloring` · `Cozy Stress Relief Coloring` · `Coloring Gift Ideas` · `Warm Page Press`

### 핀 1 — `pin-01-gift.png`
- **제목**: `One Wish at a Time: Bold & Easy Christmas and Winter Coloring Book`
- **설명**: `40 big, bold Christmas and winter designs - ornaments, wreaths, cocoa, snow globes - one to a page, single-sided, with a color test row and an easy cut line. A calm, screen-free gift for mom, grandma, or anyone who loves to color. Paperback, 8.5 x 11 in, 88 pages. https://www.amazon.com/dp/B0HV27C198`
- **보드**: `Coloring Gift Ideas` · **목적지**: `https://www.amazon.com/dp/B0HV27C198`
- **대체 텍스트**: `Paperback coloring book "One Wish at a Time" by Warm Page Press on a dark walnut table with a cranberry velvet ribbon, kraft paper, pine cones, dried orange slices, colored pencils and a brass lantern.`

### 핀 2 — `pin-02-quiet-hour.png`
- **제목**: `Bold & Easy Adult Coloring Book: A Quiet Hour, One Page at a Time`
- **설명**: `Thick lines and big shapes, nothing tiny to squint at. 40 large Christmas and winter designs for a quiet evening with a pencil - half holiday, half winter, so it still works in January. Single-sided pages, a color swatch row, and a cut line on every page. Paperback, 8.5 x 11 in. https://www.amazon.com/dp/B0HV27C198`
- **보드**: `Cozy Stress Relief Coloring` · **목적지**: 위와 같음
- **대체 텍스트**: `Bold and easy coloring book on a pale oak table beside a mug of hot cocoa with marshmallows, colored pencils, pine sprigs and dried orange slices.`

### 핀 3 — `pin-03-look-inside.png`
- **제목**: `Look Inside: Bold & Easy Christmas Coloring Book for Adults`
- **설명**: `Every page: one large design with thick outlines, a three-color swatch row, and a dashed cut line, so a finished picture becomes a small print or a gift tag. 40 designs, one to a page, printed single-sided. Paperback, 8.5 x 11 in, 88 pages. https://www.amazon.com/dp/B0HV27C198`
- **보드**: `Bold & Easy Christmas Coloring` · **목적지**: 위와 같음
- **대체 텍스트**: `Two real pages from the coloring book on cream linen: a Christmas ornament and a snowman, both with thick outlines, a title, a cut line and a color test row.`

### 영상 핀
- 같은 `short-vertical-14s.mp4`를 핀 2 설명으로 올린다(보드 `Cozy Stress Relief Coloring`).
- **게시 시간**: 미국 동부 20–22시 = **KST 다음 날 10–12시**. 첫 주는 위 3핀 + 영상 1편으로 시작한다.

## 2. 인스타그램

- 캐러셀: `ig-01-cover.png` → `ig-02-inside.png` → `ig-03-gift.png`
- **캡션**:

```
Half Christmas, half winter.

Forty large designs - ornaments and wreaths for December, snowmen, cocoa and snow globes for January - drawn with thick lines and big shapes, one to a page.

Every page has a color test row and a cut line, so a finished picture can go on the fridge or become a little gift.

One Wish at a Time · Bold & Easy Christmas and Winter Coloring Book
Paperback · 88 pages · 8.5 x 11 in

Available on Amazon — link in bio.

#coloringbook #boldandeasy #adultcoloring #christmascoloring #cozyhobby
```

- 스토리 3장(`story-01~03`)은 링크 스티커를 `https://www.amazon.com/dp/B0HV27C198`로 걸고 순서대로 올린다.

## 3. 틱톡 · 릴스 · 쇼츠 (같은 mp4 재사용)

- **틱톡/릴스 캡션**: `A quiet hour, one page at a time. 40 bold & easy Christmas & winter designs - the book is on Amazon (link in bio). #coloringbook #adultcoloring #coloringtok #cozyhobby`
- **유튜브 쇼츠 제목**: `Bold & Easy Christmas Coloring Book - 40 Large Designs (Look Inside)`
- **쇼츠 설명**: `One Wish at a Time: Bold & Easy Christmas and Winter Coloring Book - 40 large, single-sided designs with thick lines, a color test row and a cut line on every page. Paperback, 8.5 x 11 in. https://www.amazon.com/dp/B0HV27C198`
- 틱톡 프로필 링크는 1,000 팔로워 또는 인증된 비즈니스 계정부터 열리므로, 그 전까지는 바이오 `Search Warm Page Press on Amazon`을 유지한다.

## 4. 게시 전 체크

- [ ] 핀 목적지가 **2권**(`B0HV27C198`)인지 — 1권 링크 아님
- [ ] 캡션에 `PDF`·`printable`·`digital download` 표현이 없는지
- [ ] 가격 문구를 넣지 않았는지 (마켓·환율별로 달라짐)
- [ ] 인스타 캐러셀 순서: 표지 → 속지 → 선물
- [ ] 스토리 링크 스티커 3장 모두 같은 URL

## 5. 하지 않은 것 / 확인 못 한 것

- 게시·업로드는 하지 않았다(사용자 확인 필요).
- 1권 라이브 여부는 이번에 확인하지 않았다(이 문서는 2권만 다룬다).
- 틱톡 한국 계정의 미국 노출, 인스타 신규 계정 도달은 실측 전이다(`확인 필요`).
