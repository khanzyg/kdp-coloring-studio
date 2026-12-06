# 2026-12-06-marketing-assets — SNS 소재 생성기 첫 출력

**무엇**: 4대장 KDP 마케팅 회의(2026-12-06) 결정에 따라 만든 야간 소재 생성기 `scripts/make_social_assets.py`의 첫 출력이다.
책에 들어가는 자산이 아니라 **게시용 소재 실험**이므로 `samples/`에 둔다.

| 파일 | 내용 |
| --- | --- |
| `pin-01-01-tulip.png` · `pin-02-02-poppy.png` · `pin-03-03-violet.png` | 핀터레스트 1000×1500. 훅 + 도안(선화) + 채색 디테일 카드 + 3색 원 |
| `short-01-01-tulip.mp4` | 틱톡·릴스 1080×1920, 15.0초, 30fps, **무음**. 큰 면부터 칠해지는 채색 과정 |

**만든 방법** (과금 0):
```bash
python3 scripts/make_social_assets.py --book book01-one-bloom \
  --out output/marketing/2026-12-06 --pins 5 --videos 1
```
선화를 줄여 선 안쪽 면을 찾고(flood fill), 큰 면부터 팔레트 3색을 배정해 칠한 뒤 원본 해상도로 키워 곱한다. 이미지·영상 생성 API를 쓰지 않는다.

**판정**: 핀·영상 규격(1000×1500 / 1080×1920 / 15.000s) 통과. 채색이 선 밖으로 새지 않음. 5핀+1영상 21초.
**남은 것**: 훅 문구 A/B(게시 반응으로 교체), 실물 촬영 컷(저자용 책 도착 후), 2권 크리스마스 도안 소재.

자세한 규격·시각표는 [야간 파이프라인 문서](../../docs/03-plans/2026-12-06-mungchi-kdp-nightly-pipeline.md).
