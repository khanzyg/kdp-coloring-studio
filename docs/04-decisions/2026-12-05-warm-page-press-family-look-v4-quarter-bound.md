---
date: 2026-12-05
agent: mungchi
topic: Warm Page Press 표지 아키텍처 v4 — D안(쿼터바운드) 정식 채택과 인쇄 규격
status: decided
kind: decision
decides:
  - 시범 3권 표지 아키텍처(상단 간판 v2 → 좌측 포목 띠 D안)
  - WPP 로고 락업 위치·크기(띠 하단 심볼 02 + Montserrat 600)
  - 책등·뒷표지·속표지 규격과 KDP 안전 구역
  - 삽화 검수기의 D안 모드(보이는 면적·하단 띠 게이트 면제)
supersedes:
  - "docs/04-decisions/2026-12-05-warm-page-press-family-look-v2.md 의 표지 표면(3단 간판) — 아키텍처만 대체, 서체 위계·KDP 제약은 유지"
sources:
  - work/family-look-v4/build_v4.py (render_D — D안 프로토타입)
  - work/wpp-logo/build_lockup.py · spine_meta.json · final_meta.json (4대장 회의 job_3bc6ae705a46)
  - docs/04-decisions/2026-12-04-pilot-3books-lv1-2-3-spec.md (판형·쪽수)
---

# Warm Page Press 표지 v4 — D안(쿼터바운드) 확정

## 결론 (4줄)

1. 표지는 **D안 쿼터바운드**로 확정한다 — 좌측 **0.85in 레벨색 포목 띠** + 우측 **90% 풀블리드 삽화**. 상단 잉크 간판·하단 색 띠(v2 3단)는 폐기.
2. 띠 하단에 **심볼 02(아치 창 + 잎) 0.45in + `WPP` Montserrat SemiBold 600 7.5pt**(자간 0.226em, 폭 1:1)를 크림 잉크로 앉힌다. 띠 위에는 `N°` 6pt + 권호 Cormorant 500 36pt.
3. 책등은 **레벨색 전체 + 위 `LV 0n` 9pt · 가운데 제목 Montserrat Bold 8.75pt · 아래 `WPP` 9pt** (크림 `#F8F4EC`). **88쪽 0.198in 책등은 글자를 넣지 않는다**(아래 §4).
4. `scripts/build_cover.py`에 `QuarterBoundCover`와 `--arch quarter-bound`로 정식 반영했고, 3권 앞표지·책등·뒷표지·속표지·4면 랩 PDF를 이 코드로만 만든다.

## 1. 왜 v4인가

v2 「The Shop Window System」은 상단 잉크 간판 + 아치 창 + 하단 띠의 3단 구성이라, 120px 썸네일에서 삽화가 차지하는 면적이 62%로 떨어지고 "캔바 템플릿"처럼 읽혔다(2026-12-05 회장 지적 "싼마이"). v3는 종이결·헤어라인·접촉 그림자로 표면만 다듬었지만 3단 구조가 그대로여서 같은 지적을 받았다. v4는 레이아웃 자체를 갈아엎었고, 5개 아키텍처(A~E) 중 회장이 **D안(쿼터바운드)**을 골랐다.

## 2. 앞표지 규격 (재단선 기준 in)

| 항목 | 값 |
| --- | --- |
| 판형·도련 | Lv.1 8.5×8.5 · Lv.2·3 8.5×11 · 도련 0.125in |
| 포목 띠 | 폭 **0.85in**(좌측 도련부터), 레벨색 `#AE5134 / #31536F / #53734A`, 리넨 결 |
| 띠 경계 | 안쪽 잉크 1.1pt + 바깥 크림 하이라이트 0.5pt |
| 삽화 | 띠 오른쪽 ~ 오른쪽 도련, 위·아래 도련까지 (90%) |
| 제목 여백 | 삽화가 시작하는 높이 **세로 28% · 정사각 31.5%** (파일에서 자동 감지) |
| 키커 | `ROOMS IN · LEVEL 01` Inter SemiBold 9pt · 자간 0.34em · 잉크 #3A4443 |
| 지배어 | Cormorant Garamond Light · 폭 한계까지(최대 112pt) · 잉크 #2A3D3F |
| 부제 | Inter SemiBold 8.6pt · 자간 0.15em · 잉크 #505A58 |
| 난이도 줄 | `15–30 MIN` Inter 400 7.2pt · 자간 0.26em · 잉크 #686F6C |
| 띠 위 | `N°` 6pt + 권호 Cormorant 500 36pt · 크림 |
| 띠 락업 | 심볼 02 **0.45in** + 간격 22px + `WPP` **7.5pt/0.226em** · 아래 여백 0.333in |
| 레벨 점 ●●○ | **폐기**(100권 확장 불가) — 띠 상단 `N°`·키커 `LEVEL`로 대체 |

## 3. 로고·책등·뒷표지·속표지

| 면 | 규격 |
| --- | --- |
| 심볼 | `assets/branding/wpp-symbol-02-cream.png`(크림) / `-dark.png`(#1E2428). 1200px 마스터의 알파 bbox를 높이 기준으로 축소 |
| 책등 | 레벨색 전체 · 위 `LV 0n` Montserrat Bold 9pt/0.14em (재단선 0.45in) · 가운데 제목 Montserrat Bold 8.75pt/0.10em(세로쓰기) · 아래 `WPP` 9pt/0.14em (아래 0.40in) · 크림 `#F8F4EC` · KDP 좌우 안전 0.0625in |
| 뒷표지 | 크림 `#F7F0E4` + 책등 쪽 **0.15in 포목 힌지** + 좌하 심볼 0.45in·`WPP` 7.5pt(다크) + 우하 **바코드 2.25×1.45in 흰 자리**, 재단선 0.25in 안쪽 |
| 속표지 | 재단 크기(도련 없음) · 종이 `#F8F5EE` · 제목 Cormorant Light(폭 맞춤, 최대 46pt) 30% 높이 · 부제 Inter 9pt · 아래 0.90in에 심볼 0.60in + `WPP` 10pt/0.30em + `WARM PAGE PRESS` 7.5pt/0.24em (다크) |
| 4면 랩 | 폭 = 0.125 + 8.5 + 책등 + 8.5 + 0.125, 높이 = 0.125 + 재단높이 + 0.125 · 300dpi PDF |

## 4. 88쪽 책등에 글자를 넣지 않는 이유

Lv.1은 88쪽 → 흰 종이 책등 **0.198in = 59px**. KDP 책등 안전 여백(좌우 0.0625in = 18.75px)을 빼면 가용 폭이 **21.9px**뿐이다. Montserrat Bold의 실제 잉크 높이는 0.955em이므로 21.9px에 들어가는 최대 크기는 **5.5pt** — 인쇄 하한(0.5pt 선)은 넘지만 판독이 불가능한 크기다. 그래서 Lv.1 책등은 레벨색만 두고, 글자는 108쪽(0.243in = 72px, 가용 35px, 8.75pt = 잉크 34px)인 Lv.2·Lv.3에만 넣는다. `spine_has_text()`가 이 산수를 코드로 판정한다.

## 5. Lv.1 판형은 8.5×8.5 그대로 (브리프의 8.5×11 표기 정정)

이번 작업 브리프에는 "D안 8.5×11 트림"이 세 권 공통으로 적혀 있었으나, Lv.1은 `2026-12-04-pilot-3books-lv1-2-3-spec.md` §2·§9에서 **회장 확정안(8.5×8.5 정사각 · 88쪽 · 40도안)**으로 복원된 값이고, 내지 도안 상자(7.5×7.75in)와 상품설명("8.5-inch square · 40 designs")이 그 판형에 묶여 있다. 표지만 8.5×11로 바꾸면 내지·판매 문구가 어긋나므로 **정사각을 유지**하고, 대신 삽화 구도를 D안 띠(좌 10%)·제목 여백(위 31.5%)에 맞춰 새로 뽑았다. 세로 2권과 나란히 놓으면 Lv.1만 짧은 것이 의도된 모습이다.

## 6. 삽화 검수기 D안 모드

`scripts/inspect_cover_art.py --arch quarter-bound`가 v2와 다르게 재는 것:

- 보이는 삽화 = **띠(0.85in) 오른쪽 ~ 오른쪽 끝**, **삽화 시작 높이 ~ 아래 도련**. 제목 여백과 띠에 가려지는 그림은 면적에서 뺀다.
- 제목 여백 끝에 남은 빈 종이 띠(첫 오브제 전)는 잘라내고 잰다.
- **하단 금지색 게이트 면제** — 이 게이트는 v2의 하단 레벨 띠와 삽화가 부딪히는지 보는 것이고, D안에는 하단 띠가 없다. 측정값은 그대로 보고한다.
- 나머지(미채색 15~30% · 5%↑ 성분 1개 · 짧은 변 1.0in · 120px 코어 · 채도 0.23~0.38 · 덮이는 상단 어두움 ≤5%)는 그대로 적용한다.

3권 검수 결과(2026-12-05): Lv.1 16.0% / Lv.2 27.5% / Lv.3 22.2%, 성분 1개, 채도 0.355 / 0.362 / 0.365 — **3권 모두 통과**.

## 7. 재현

```
python3 scripts/build_cover.py --arch quarter-bound --level 2 --dpi 300 \
    --art samples/2026-12-05-quarter-bound/art/art-lv2.png \
    --out output/2026-12-05-quarter-bound/cover-lv2-wrap.pdf \
    --png output/2026-12-05-quarter-bound/cover-lv2-wrap.png \
    --front-out ...-front.png --spine-out ...-spine.png \
    --back-out ...-back.png --titlepage-out ...-titlepage.png
python3 scripts/build_quarter_sheet.py
python3 scripts/inspect_cover_art.py --level 2 --art <삽화> --arch quarter-bound
```
