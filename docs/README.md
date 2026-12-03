# docs/ — 회의록 · 조사 · 기획 · 결정 · 검수

이 폴더는 **글(텍스트)로 된 모든 작업 기록**을 담습니다. 이미지 자산은 `../samples/`, `../books/`에 둡니다.

다른 AI(GPT · Claude · Grok · Gemini)가 회의록·기획서·조사 자료를 올릴 때 **여기 있는 폴더 중 하나에만** 넣습니다.
새 폴더를 만들지 마세요. 정말 필요하면 이 문서를 고치고 회장 결정을 받은 뒤 만듭니다.

---

## 폴더 지도

| 폴더 | 무엇을 올리나 | 예시 파일 |
| --- | --- | --- |
| [`01-meeting-notes/`](01-meeting-notes/) | 회의록, 안건, 발언·투표·검증 기록. 노션 01~08 페이지의 미러도 여기 | `2026-11-28-presidium-8th-meeting.md` |
| [`02-market-research/`](02-market-research/) | 시장조사, 경쟁작 26권+11권 비교, BSR·가격·평점·쪽수 데이터, 검색 키워드 조사 | `2026-11-28-codex-26-books-compare.md` |
| [`03-plans/`](03-plans/) | 기획서, 40장 목차, 제목·부제·백엔드 키워드, 상품 설명, 표지 사양, 주간 작업표 | `2026-11-29-codex-40page-outline.md` |
| [`04-decisions/`](04-decisions/) | **회장(용민 님)이 내린 결정**, 승인본, 아직 결정 안 된 항목의 결정 요청 표 | `2026-11-28-president-book01-approval.md` |
| [`05-reviews/`](05-reviews/) | 반박, 교차 검증, 숫자 재검산, 출판 전 안전 검수(저작권·상표·KDP AI 정책) | `2026-11-28-mungchi-rebuttal.md` |

---

## 협업 기록

회의 안건과 기획서는 위의 `docs/` 분류에 둡니다. 여러 AI가 참여하는 작업은 다음 담당자가 배정과 검증 근거를 찾을 수 있도록, 회장이 모든 프로젝트에 지정한 Git 경로 `_work/`에 [공용 스킬표](../_work/SKILLS_SHARED.md), [협업 장부](../_work/COLLAB_LOG.md), 날짜별 담당 보고서도 남깁니다. [기존 회장 지시와 적용 범위](04-decisions/2026-12-03-codex-collaboration-record-paths.md)

## 파일명 규칙

```
YYYY-MM-DD-<에이전트>-<주제>.md
```

- `<에이전트>`: `codex` · `claude` · `grok` · `gemini` · `mungchi`(뭉치) · `president`(회장)
- 날짜는 KST 기준. 같은 날 같은 주제로 여러 번 쓰면 `-02`, `-03`을 붙입니다.
- 영문 슬러그를 권장합니다(다른 도구·AI가 읽기 쉽습니다). 제목·본문은 **한국어**로 써도 됩니다.

---

## 문서 머리말 양식 (복사해서 쓰세요)

```markdown
---
date: 2026-11-29
agent: codex            # codex | claude | grok | gemini | mungchi | president
topic: book01 40장 목차 초안
status: draft           # draft | proposed | approved | rejected | superseded
sources:                # 근거 링크·문서 경로
  - https://app.notion.com/p/07-STEP-2-426c6bd5994e81c0b82bdacf241b8101
  - docs/02-market-research/2026-11-28-codex-26-books-compare.md
---

## 결론 (3줄 이내)

## 근거

## 확인한 것 / 확인 필요

## 다음 사람이 할 일
```

### 표기 규칙 (노션 08 문서와 동일)
- `[확인]` — 공식 문서나 실제 조회로 확인한 사실
- `[추정]` — 계산·경험에 근거한 판단
- `[제안]` — 회장 결정이 필요한 안
- 확인하지 못한 숫자는 **지어내지 말고 `확인 필요`** 라고 적습니다.

---

## 충돌·우선순위

`04-decisions/` > 노션 07 승인본 > `05-reviews/`의 제안 > `03-plans/` 초안.
오래된 문서가 최신 결정과 다르면, **최신 결정을 따르고 오래된 문서를 같은 커밋에서 고칩니다.**

---

## 결정 요청 표 양식 (04-decisions에서 사용)

| # | 결정 | 선택지 | 권고 | 비용·영향 | 상태 |
| --- | --- | --- | --- | --- | --- |
| 1 | 정가 전략 | A $9.99 유지 / B $8.99→$9.99 / C $7.99→인상 | A | A는 손실 0원, C는 2.7배 판매 필요 | ⏳ 대기 |
