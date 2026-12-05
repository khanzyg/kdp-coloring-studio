---
date: 2026-12-05
agent: mungchi
topic: "회장 결정 요청 — 시범 3권 주제 교체(2건)와 Warm Page Press 페이지 규격 v1(Scene Walk) 채택"
status: decided
kind: decision-request
decides:
  - Lv.1 《Cozy Little Corners》 → 《Rooms in Little Things》(미니어처 방) 교체 여부 — **승인**
  - Lv.2 《Secret Terrariums》 → 《The Weekend Workshop》(차고·공구·낚시·캠핑) 교체 여부 — **승인**
  - Lv.3 《Fine Line Sanctuary》 주제 유지 + 부제를 온실 장면으로 보강 — **승인(제목/부제 분리형으로 확정)**
  - Warm Page Press 페이지 규격 v1(Scene Walk: 색인·번호·이면 카드·0.75in 거터) 채택 — 보류(패밀리룩 v2만 확정)
sources:
  - docs/02-market-research/2026-12-05-mungchi-kdp-blue-ocean-market-research.md
  - docs/01-meeting-notes/2026-12-05-mungchi-blue-ocean-council.md
  - docs/04-decisions/2026-12-04-pilot-3books-lv1-2-3-spec.md (현행 사양 — 이 문서가 이기려면 아래 승인 필요)
---

# 회장 결정 요청 — 블루오션 3권 · Scene Walk 규격

## 0-1. 결정 결과 (2026-12-05 14:17 KST)

회장이 "패밀리룩 v2 확정(Lv.3 제목/부제 분리)"를 선택했다.

| 요청 | 결과 | 확정 문자열 |
| --- | --- | --- |
| 1 — Lv.1 교체 | **승인** | 《Rooms in Little Things》 / 부제 `Bold & Easy Miniature Rooms & Dollhouse Corners` |
| 2 — Lv.2 교체 | **승인** | 《The Weekend Workshop》 / 부제 `Classic Cars, Tool Sheds, Fishing & Cabin Scenes for Men` |
| 3 — Lv.3 보강 | **승인, 단 제목과 부제를 나눔** | 제목 《Fine Line Sanctuary》 / 부제 `Sunlit Greenhouse` (§3의 `: Sunlit Greenhouse` 한 덩어리 안은 채택하지 않았다 — 붙여 두면 지배어가 66pt에서 막힌다) |
| 4 — Scene Walk | **보류** | 이번에 확정한 것은 표지 규격(패밀리룩 v2)뿐이다 |

근거·실행: `docs/04-decisions/2026-12-05-warm-page-press-family-look-v2.md`(decided) · `docs/04-decisions/2026-12-04-pilot-3books-lv1-2-3-spec.md` §2(3판).

## 0. 왜 회장 결정이 필요한가

AGENTS.md §1: **주제·구성 변경은 회장 결정 사항**이고, 충돌 시 `docs/04-decisions/`가 이긴다.
그래서 2026-12-04 확정 사양(`pilot-3books-lv1-2-3-spec.md`)의 Lv.1·Lv.2 주제를 우리가 임의로 바꾸지 않고, 근거를 붙여 이 표로 올린다.

## 1. 요청 1 — Lv.1 주제 교체 (권장)

| 항목 | 현행 | 요청안 |
| --- | --- | --- |
| 제목 | 《Cozy Little Corners》 | **《Rooms in Little Things》** |
| 부제 | Cafés & Reading Nooks | Miniature Rooms, Drawers & Dollhouse Corners · Bold & Easy |
| 규격 | 8.5×8.5in · 40장 · 88p · 무도련 · 흑백 단면 | **동일**(판형·쪽수·선 굵기 그대로) |
| 타겟 | 카페·독서 공간을 좋아하는 입문자 | 작은 방·돌하우스를 큰 선으로 칠하고 싶은 입문자·선물 구매자 |

**근거**
- 《Little Corner》(Coco Wyo) BSR **#482**, 리뷰 **12,543**, 88쪽, $9.99 — 이름과 주제가 정면 충돌. 같은 칸에 신간을 넣으면 아류로 소비된다.
- 미니어처 칸: `dollhouse` 검색 1,000+건(볼드&이지 60,000+의 1/60), 2026년 신간 다수 리뷰 0.
- 수요 검증: 《Pocket World》(물건 속 미니어처 세계) BSR **#15,433**, 90쪽, $9.99, 리뷰 1,274 — **우리 시범가와 같은 가격대에서 이미 팔린 개념**.
- 1등의 약점이 수치로 확인됨: 《Pocket World》 리뷰에서 `Thin pages` 부정 27건, `Bleed resistance` 부정 18건 → 단면·이면 카드로 정면 대응 가능.

**비용·영향**: 표지·내지 장면표만 새로 씀. 판형·쪽수·검수 임계값은 현행 그대로라 `inspect_samples.py` 수정 불필요.

## 2. 요청 2 — Lv.2 주제 교체 (권장)

| 항목 | 현행 | 요청안 |
| --- | --- | --- |
| 제목 | 《Secret Terrariums》 | **《The Weekend Workshop》** |
| 부제 | Secret Terrariums | Classic Cars, Tool Sheds, Fishing & Cabin Scenes for Men |
| 규격 | 8.5×11in · 50장 · 108p · 무도련 · 흑백 단면 | **동일** |
| 타겟 | 테라리움을 좋아하는 중급자 | 차고·공구·클래식카·낚시·캠핑 취향 성인 남성(+아버지·남편 선물 구매자) |

**근거**
- 테라리움 병 단독은 실패 사례가 이미 있다: 《Joy Jar》 BSR **#401,317**(리뷰 58), 《Mindful Succulents》 **#2,624,561**.
- 같은 계열에서 **장면**이 들어간 책은 판다: 《Tiny Gardens》 **#3,439**(리뷰 1,602), 《Cottagecore》 #28,285.
- 남성 작업실 칸: `tool shed` **81건**, `tool box` **301건**, `vintage workshop` **630건**(볼드&이지 60,000+). 성인 남성 전용 상위작 리뷰 0~56.
- 수요: 《100 Vintage Cars》 **#16,967**(리뷰 252), 《Freshwater Fish of North America》 **#28,632**(리뷰 40) — 리뷰가 적어도 팔린다.
- 단, **공구 단독은 죽는다**: 《Carpenter's Tools》 #784,177. 반드시 차고·자동차·낚시·캠핑 결합형.

**비용·영향**: 50장 장면표를 새로 씀(기존 CSV 폐기 아님 — Lv.3 자산으로 흡수). 프롬프트 9장 재작성.

## 3. 요청 3 — Lv.3 주제 유지·보강 (권장)

| 항목 | 현행 | 요청안 |
| --- | --- | --- |
| 제목 | 《Fine Line Sanctuary》 | **《Fine Line Sanctuary: Sunlit Greenhouse》** |
| 부제 | Botanical Conservatory | Lived-in Greenhouse & Conservatory Scenes |
| 규격 | 8.5×11in · 50장 · 108p | **동일** |

**근거**: `greenhouse` 2,000+건이지만 2026년 신간 12권이 **전부 리뷰 0~1** — 주인이 없는 칸. 《Tiny Gardens》 #3,439가 수요를 뒷받침. 다만 정적 도감형은 죽는다(《Gorgeous Gardens》 #893,515). **사람이 사는 장면**(물 주기·분갈이·겨울 월동)으로 고정.
**비용·영향**: 기존 보태니컬 온실 프롬프트 자산 재사용(3권 중 유일). 장면 지시만 추가.

## 4. 요청 4 — 페이지 규격 v1 `Scene Walk` 채택 (권장)

| 요소 | 내용 | 추가 원가 |
| --- | --- | --- |
| ① 색 시험면 | `Try your colors` 3색 원 + 전 도안 색인표(번호·장면 이름·난이도 ●○○) + 마커 테스트 안내 | 0원(기존 4쪽) |
| ② 도안 여백 번호 | 모든 도안 바깥 여백에 번호·장면 이름 작게 | 0원 |
| ③ 이면 장면 카드 | 지금 비어 있는 이면에 번호·이름·난이도·한 줄 설명·작은 3색 원 | 0원(쪽수 그대로) |
| ④ 거터 0.75in | 제본 안쪽에 선 금지(현행 유지) | 0원 |
| ⑤ (선택) 실물 크기 발췌 | 색 시험면에 최밀집 장면 1/3쪽을 실물 크기로 | 0원 |

**하지 않기로 한 것**: 이면 전체 검은 인쇄(블랙백) — 얇은 종이에서 앞면에 회색으로 비칠 위험. **KDP 실물 교정본에서 확인한 뒤** 별도 결정.

**근거**: 상위 판매작의 1~3점 불만 1위가 종이·비침(Coco Wyo 《Stress Relief》 부정 54건, 《Little Corner》 145건, 《Pocket World》 27+18건). 4.7+ 책들은 이미 "단면·큰 선·화풍 고정·사용법"을 팔고 있다. 우리는 그 위에 **대량 생성본이 못 하는 편집 노동**(장면별 고유 이름·난이도·색인)을 얹어 "규격이 있는 출판사"로 인식시킨다.

## 5. 승인 시 다음 단계 (뭉치 실행 계획)

1. `docs/03-plans/kdp-healing-pilot-scenes-2026-12-04.csv` → 3권 장면표 v2 작성(미니어처 40 · 작업실 50 · 온실 50).
2. `scripts/build_kdp_pdf.py`에 Scene Walk 레이아웃(색인표·여백 번호·이면 카드) 옵션 추가 + 25항목 preflight에 "번호 누락 0" 검사 추가.
3. PC 4대장 무과금 루트로 9장 시범 생성 → `inspect_samples.py` 검수.
4. 실물 교정본 1부로 ①이면 카드 비침 ②거터 ③선 굵기 확인.
5. 승인 전에는 **기존 1·2권(이미 병합된 PDF)은 건드리지 않는다.**

## 6. 승인 없이 진행해도 되는 것 (이미 실행 중)

- 시장조사·회의록 문서화(이 문서 포함) — 읽기·기록이라 되돌릴 것이 없음.
- 실물 교정본 주문 준비(비용 발생 시 회장 승인).
- 키워드 검색량 재측정(무료 범위).
