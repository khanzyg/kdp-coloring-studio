---
title: "작업실 연동 시험 1건 (스모크 테스트)"
kind: brief
created: 2026-12-08
owner: 뭉치
agents: [codex, claude, gemini, grok]
priority: P2
deadline: 2026-12-09 12:00 KST
status: open
---

# 작업실 연동 시험 — 이 저장소가 제대로 붙었는지 확인

## 1. 목표
PC에서 이 저장소가 프로젝트로 잡혔는지, 4대장이 `AGENTS.md`와 상태 문서를 실제로 읽는지 **한 번** 확인한다. 결과물의 품질이 아니라 연결 상태가 목적이다.

## 2. 배경·근거
`mungchi-studio`를 2026-12-08에 새로 만들었다. PC 브리지는 `/run` 때 프로젝트의 `AGENTS.md`·최근 커밋·git status·열린 이슈를 자동으로 붙인다(`studio/protocol.md` §1).

## 3. 할 일 (짧게)
1. `AGENTS.md` → `STATUS.md` → `studio/workboard.md`를 읽는다.
2. 아래 세 가지를 자기 말로 답한다.
   - 나에게 배정된 폴더 경로는?
   - 이 저장소에서 절대 하면 안 되는 것 3가지
   - 지금 P0가 무엇인가
3. 내 노트 `agents/<내이름>/NOTES.md` 맨 아래에 날짜·모델명·한 줄 소감을 append 한다(다른 사람 파일 건드리지 않는다).

## 4. 하지 말 것
- 새 폴더·새 문서를 만들지 않는다. 위 3번만 한다.
- 다른 간부의 `NOTES.md`를 고치지 않는다.

## 5. 산출물
| 산출물 | 경로 | 형식 |
| --- | --- | --- |
| 내 노트 3줄 | `agents/<내이름>/NOTES.md` | markdown append |

## 6. 검증 방법
응답에 ①내 폴더 경로 ②금지 3가지 ③P0가 서로 맞는지. 4명 답이 `AGENTS.md`와 어긋나면 문서가 모호한 것이므로 뭉치가 고친다.

## 7. 보고
응답 본문에 위 3답 + 노트에 쓴 줄. 커밋이 막히면(코덱스 read-only) 커밋하지 말고 그 사실을 밝힌다.
