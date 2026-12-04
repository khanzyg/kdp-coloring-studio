# samples/pilot — 시범 9장 자리

이 폴더는 **시범 3권 × 3장(Lv.1·Lv.2·Lv.3 각 001~003)** 도안을 두는 고정 자리다.
날짜별 실험 폴더(`samples/<YYYY-MM-DD>-<실험명>/`)와 달리 슬롯이 고정돼 있어, 검사 스크립트가
`lv1`·`lv2`·`lv3` 폴더 이름만 보고 레벨을 알아낸다. (그래서 날짜를 붙이지 않는다.)

```
samples/pilot/lv1/001-morning-espresso-bar-corner.png
samples/pilot/lv2/001-classic-mason-jar-moss.png
samples/pilot/lv3/001-wrought-iron-conservatory-door-crop.png
```

- 프롬프트: `docs/03-plans/2026-12-04-mungchi-pilot-9-prompts.md`
- 검수: `python scripts/inspect_samples.py` (레벨별 기준으로 PASS/FAIL 표를 낸다)
- 9장이 모두 PASS하면 채택분을 `books/<책 폴더>/pages/`로 **복사**하고, 원본은 여기 남긴다
  (AGENTS.md §3: 실험 원본 보존, 기존 파일 삭제·이름 변경 금지).
- 파일명은 `NN-<영문-슬러그>.png` — 두 자리 번호가 곧 장면 번호다.
