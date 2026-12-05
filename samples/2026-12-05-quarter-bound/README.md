# 2026-12-05 — D안(쿼터바운드) 3권 표지

`scripts/build_cover.py --arch quarter-bound` 로만 만든 결과물이다. 생성 삽화 3장은
ChatGPT 웹(유료 API 0원)에서 다시 뽑아 `normalize_paper.py` 로 종이색을 `#F8F5EE`에
맞춘 뒤 넣었다. 확정 규격은 `docs/04-decisions/2026-12-05-warm-page-press-family-look-v4-quarter-bound.md`.

## art/ — 표지 삽화(정규화본)

| 파일 | 내용 | 크기 |
| --- | --- | --- |
| `art-lv1.png` | 서랍 속 미니어처 방 — 1차 생성 → 위 30% 크림·좌 10% 조용한 구도로 재생성 3차 | 1254² |
| `art-lv2.png` | 세이지 그린 공구함 — 공구 6종 졸업 세트·펜치·드라이버 3·장도리·줄자·소켓·육각키 정밀 선화, 뚜껑 안쪽과 트레이가 한 덩어리 크림 | 1024×1536 |
| `art-lv3.png` | 워디언 케이스(유리 테라리움) — 고사리·필로덴드론 잎맥까지 선화 | 1024×1536 |

## 산출물 (`output/2026-12-05-quarter-bound/`, 커밋 제외)

- `cover-lv{1,2,3}-wrap.pdf` — KDP 4면 랩(뒷표지+책등+앞표지), 300dpi
  - Lv.1 5234×2625px = 17.447×8.75in · Lv.2·3 5248×3375px = 17.493×11.25in
- `cover-lv{n}-front.png` · `-spine.png` · `-back.png` · `-titlepage.png` — 300dpi 개별 면
- `metrics-lv{n}.json` — 계측값과 게이트
- `family-look-3books-quarter-bound.png` — 3권 나란히(아래 맞춤) + 120px 썸네일
- `quarter-bound-thumbs-120.png` — 120px 썸네일 4배 확대
- `quarter-bound-luv2-artzoom.png` — Lv.2 공구함 2배 확대(선화 디테일)
- `quarter-bound-spines-1to1.png` — 책등 1:1 세로 전장
- `quarter-bound-wraps.png` — 3권 4면 랩 축소

## 삽화 검수 (D안 모드)

| 권 | 미채색 | 5%↑ 성분 | 짧은 변 | 120px 코어 | 채도 | 판정 |
| --- | --- | --- | --- | --- | --- | --- |
| Lv.1 | 16.0% | 1 | 2.94in | 41.5px | 0.355 | ✅ |
| Lv.2 | 27.5% | 1 | 3.89in | 54.9px | 0.362 | ✅ |
| Lv.3 | 22.2% | 1 | 6.63in | 93.7px | 0.365 | ✅ |

```bash
python3 scripts/inspect_cover_art.py --level 2 --art samples/2026-12-05-quarter-bound/art/art-lv2.png --arch quarter-bound
```
