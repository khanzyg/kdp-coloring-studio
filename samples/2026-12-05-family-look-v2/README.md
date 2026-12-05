# 2026-12-05 · 패밀리룩 v2 목업 (`The Shop Window System`)

규격 문서: [`docs/04-decisions/2026-12-05-warm-page-press-family-look-v2.md`](../../docs/04-decisions/2026-12-05-warm-page-press-family-look-v2.md) (status: **decided**)
실행 코드: [`scripts/build_cover.py`](../../scripts/build_cover.py) · [`scripts/build_mockup_sheet.py`](../../scripts/build_mockup_sheet.py)

| 파일 | 무엇 | 어떻게 만들었나 |
| --- | --- | --- |
| `family-look-3books-v2-final.png` | **확정 목업** — 3권(책등+앞표지) · 120px/88px 스트립 · 팔레트 · 규격 한 줄 | `python3 scripts/build_mockup_sheet.py --art-dir <art 폴더>` |
| `family-look-3books-v2.png` | 이전(v2a) 목업 — 비교용으로 남긴다 | `build_mockup_v2.py` (레포 밖 Pillow 렌더러 사본) |
| `lv1.png`·`lv2.png`·`lv3.png` | 이전 목업의 표지 단품 | 위와 같음 |
| `covers-sheet.png`·`paragons-grid.png`·`amazon-cover-metrics.json` | 아마존 US 상위 28권 120px 실측 근거 | 표지 원본은 저작물이라 레포에 넣지 않고 계측값만 둔다 |

- 확정 목업의 삽화는 **v1 자산(`art-lv1~3.png`)을 그대로 쓴 임시 그림**이다. 실제 표지 삽화는 `docs/03-plans/2026-12-05-mungchi-cover-illustration-prompts.md` 로 새로 뽑아 `--art` 로 갈아 끼운다.
- 새 표지 한 장: `python3 scripts/build_cover.py --level 3 --art art-lv3.png --out output/cover-lv3.pdf --png output/cover-lv3.png`

> **2026-12-05 15:30 개정** — 회장 지적("두번째 제목란 사이즈 안맞고 제목·부제목 너무 작아보임")으로 간판을 **2.70in 하나로 통일**하고 지배어를 **98/104/104pt(120px 19.2/20.4/20.4px)**, 부제를 **16pt SemiBold**로 키웠다. 원인·수치는 규격 문서 **§12**.
