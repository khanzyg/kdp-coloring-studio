---
date: 2026-12-04
agent: mungchi
topic: V2 2단계 '야간 방송국' — 4상태·ON AIR·레이어 계약
status: proposed
sources:
  - scripts/pc_office_ui.html
  - scripts/pc_office_server.py
  - handoffs/🎬-pc-사무실-v2-2단계-야간-방송국-4대장-분업-착수/4way/
---

# V2 2단계 '야간 방송국' — 상태·레이어 계약

- 날짜: 2026-12-04 (KST)
- 상태: **제안(proposed)** — PR `mungchi/v2-night-studio` 병합이 회장 승인이다.
- 작성: 뭉치(4대장 분업: 제미나이=비주얼, 코덱스=상태·테스트, 클로드=레이아웃·접근성, 그록=레이어 계약·엣지케이스)

## 맥락

PC 사무실은 `#app` 1440×900, `#stage` y=52·1440×848, 우측 `#panel` 폭 388·z=70 이다.
V1·V2.1 화면은 `pending`/`running`을 모두 `working`으로 섞었고, `ok`·`error`·`timeout`을 같은 `done` 연출로 그려 **실패가 완료처럼 보였다**.
야간 방송국은 심야 정적 배경 위에 공용 ON AIR 램프, 역할별 실루엣 5종, 상태 콘솔만 올리고 `/api/live`의 `studio` 블록만 읽는다.

## 결정

- **상태 4종 단일 스키마**: `idle`(○대기 · `#93a5bd`) / `running`(▶작업 · `#22d3ee`) / `done`(✓완료 · `#34d399`) / `blocked`(!막힘 · `#ff7a6b`). 색·아이콘·한글 라벨을 항상 셋 다 붙이고, 모르는 값은 `idle`로 처리한다.
- **매핑**: 작업 없음·미참여·`pending`·종료 120초 경과는 `idle`, `running`은 `running`, `ok`는 `done`, `error`·`timeout`·빈 참여 레코드는 `blocked`. 사유는 `error` 첫 줄 60자 → `시간 초과 · Ns` → `응답 없음` 순서. 뭉치 `mc_state`는 집계 밖이며 `running → blocked → done → idle`.
- **ON AIR**: `counts.running > 0`일 때만 점등. 막힘이 함께 있어도 켜고, 작업자가 0명이면 완료·막힘이 있어도 끈다.
- **막힘 사유**: 각자 `reason` 한 줄, 콘솔의 `blocked_line`은 코덱스→클로드→제미나이→그록 순 첫 사유 + ` · 외 N명`.
- **레이어 분리**: `#stage` 직계 absolute. 배경 z1~4 / 부스 z8 / 실루엣 z20 / ON AIR z30 / 콘솔 z60. `#panel` 70·`#topbar` 80보다 아래, 배경·실루엣·램프는 `pointer-events:none`, 장식 SVG는 `aria-hidden`.
- **배경 교체 경계**: 배경 슬롯(`.wall`·`.floor`·`.night-set`)만 갈아도 램프·실루엣·콘솔은 id·좌표·`studio` 바인딩이 그대로라 깨지지 않는다.
- **하위 호환**: 기존 `agents[key].state`(idle/working/done)는 그대로 두고 `studio`를 추가한다. `studio`가 없는 구형 응답은 기존 경로로 그린다.

## 대안과 기각 이유

- **기존 `working`/`done` 재사용** — `error`와 `ok`가 같은 완료 그림이 되어 막힘을 잃는다. 기각.
- **배경 SVG 안에 램프·실루엣·콘솔을 합치기** — 배경만 교체할 수 없고, 패널 클릭면과 z가 섞인다. 기각.
- **회의 때 라운지로 몰려가기(V2.1)** — 야간 방송국은 각자 부스에서 작업하는 컨트롤룸이라 회의석 이동을 끄고 부스에 고정했다.

## 영향 범위

- `scripts/pc_office_server.py` — `build_studio()` 순수 함수와 `live_payload()`의 `studio` 블록. 기존 `agents`·`job`·`done_hold_seconds` 유지.
- `scripts/pc_office_ui.html` — `.studio-night` 테마, `#onair`, `#status-console`/`.sc-row`, `charSVG()` 실루엣 5종, `renderStudio()`. `#panel`의 프로젝트 선택·참고자료·이미지 6장·🔄 업데이트·토큰·회의록/답장·채팅은 그대로.
- `scripts/test_office_bridge.py` — `StudioStateTests` 10건 + UI 계약 테스트.
- `scripts/preview_office_states.py` — 4상태 미리보기 서버(스크린숏·눈검수용). 운영 코드의 `build_studio()`를 그대로 써서 화면과 서버 규칙이 어긋나지 않는다.
- 이 문서.

## 검증

- `python -m unittest discover -s scripts -p 'test_*.py'` 전체 통과.
- `StudioStateTests`: 작업 없음 / pending→running 점등 / 혼합 스냅숏 / error·timeout 사유 / 참여 누락 덮개 / 막힘 2명 `외 N명` / 119.999초 유지와 120초 대기 복귀 / 새 job_id가 이전 사유를 지움 / 입력 불변 / 모르는 상태.
- 스크린숏 4장 1440×900 (`work/v2_night_shots/`): `01_idle`(소등) · `02_running`(점등, 4명 작업) · `03_done`(4/4 완료, 소등) · `04_blocked`(점등, 사유 1줄+응답 없음 덮개).

## 되돌리기

`studio`를 읽지 않는 이전 `applyLive()` 경로로 되돌리고 `#onair`·`#status-console`·`.studio-night` 테마만 빼면 V2.1 낮 사무실이 그대로 살아난다(서버의 `studio` 필드는 읽는 쪽이 없으면 무해).
