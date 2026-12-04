---
date: 2026-12-05
agent: mungchi
topic: V2 3단계 'AI 조직도' — 테마 전환과 org-command 레이어
status: accepted
sources:
  - scripts/pc_office_ui.html
  - scripts/pc_office_server.py
  - scripts/preview_office_states.py
  - scripts/test_office_bridge.py
---

# V2 3단계 'AI 조직도' — 테마 전환과 org-command 레이어

- 날짜: 2026-12-05 (KST)
- 상태: **승인(accepted)** — PR `mungchi/org-command-theme` 병합.
- 작성: 뭉치

## 맥락

V2 2단계 '야간 방송국'은 부스·실루엣·콘솔로 "일하는 모습"을 보여 줬다. 다만 회의가 없을 때 화면이
비어 보이고, 네 명이 지금 무엇을 하는지가 한눈에 들어오지 않는다. 회장 요청은 ①야간 방송국을
그대로 둔 채 ②헤더에서 테마를 고르고 ③뭉치를 정점으로 한 사이버 네온 조직도(ORG COMMAND)를
같은 데이터로 그리는 것이었다.

## 결정

- **테마는 `#app` 클래스 하나로 갈린다.** `#app.dataset.theme`(`night-studio`|`org-command`) +
  `#app.theme-org`. 야간 방송국의 DOM·CSS·좌표는 손대지 않고, `theme-org`일 때만 `.wall`·`.floor`·
  `.booths`·`.chars`·`.night-set`·`#onair`·`#status-console`을 숨긴다. 되돌리기는 클래스 하나 제거.
- **선택은 `localStorage['mungchi_office_theme']`에 남는다.** 헤더 필(`🌙 야간 방송국`/`🕸️ AI 조직도`)로
  바꾸고, 새로고침·테마 재방문에도 유지된다. 실패(사생활 보호 모드 등)해도 야간이 기본값.
- **폴링은 하나, 그리기는 두 벌.** `poll()` → `applyLive(d)` 한 번에 `renderStudio(d.studio)`(야간)와
  `renderOrg(d)`(조직도)가 같은 스냅숏을 읽는다. 조직도가 꺼져 있으면 `renderOrg`는 즉시 빠져나온다.
  프로젝트 선택·자료·이미지 첨부·🔄 업데이트·채팅·답장은 `#panel` 그대로라 테마와 무관하게 산다.
- **숫자는 전부 `/api/live`에서 온다.** KPI 6칸(작업중·완료·대기·막힘·경과·가동)은 `studio.counts`·
  `job.elapsed`·`server.uptime`, 세션 카드는 `server.total/active/kept`·`tunnel_url`, 응답 링은
  `job.agents[*].status`, 노드의 경과·글자수·한 줄 본문은 `studio.agents[key].seconds/chars`와
  `agents[key].bubble`, 하단 티커는 `timeline` 마지막 3줄이다. 하드코딩한 수치는 없다.
- **모델 배지는 추측하지 않는다.** `/health.clis[key].binary`(codex·claude·agy/gemini·grok)가 있으면
  그 이름을, 없으면 슬롯 이름(CODEX/CLAUDE/GEMINI/GROK)을 쓴다. 역할 문구는 `ORG_ROLE`의 고정 라벨.
- **상태 4종은 야간 방송국과 같은 스키마**를 그대로 쓴다(idle·running·done·blocked). 색은
  `--st`로 카드 테두리·상태 필·타임·미터·HUD 브래킷에 함께 퍼지고, 실행 중일 때만 연결선이
  `stroke-dasharray`로 흐르고 패킷이 돈다.
- **레이아웃 좌표(1440×900, `#stage` y=52 기준).** KPI `18,10,984×86` · 세션 카드 `18,104,312×146` ·
  허브 `346,104,320×146` · 응답 카드 `682,104,312×146` · 연결선 SVG `0,246,1012×190` ·
  노드 4개 `18,436,976×246`(232+16 gap) · 처리량 `18,692,984×58` · 티커 `18,756,984×84`.
  우측 `#panel`(x 1034~1422)과 절대 겹치지 않도록 무대 폭을 1012로 묶었다.
- **노드를 누르면 오른쪽 답변 카드가 열린다.** 조직도는 그림이 아니라 지휘 화면이라는 원칙.

## 대안과 기각 이유

- **테마별 HTML을 따로 서빙** — 폴링·프로젝트·채팅 배선을 두 벌로 복제해야 하고, 한쪽만 고치는
  드리프트가 생긴다. 기각.
- **야간 방송국 CSS를 변수화해 한 벌로 합치기** — "야간 방송국 100% 유지" 요구와 충돌하고 회귀
  위험이 크다. 기각. `theme-org` 선택자로 덧씌우는 쪽을 택했다.
- **허브에서 노드까지 직선/엘보 연결** — 조직도 느낌은 나지만 화면이 각져 보인다. 곡선 + 글로우
  + 흐르는 점선이 요청(사이버 네온)에 맞아 기각.
- **KPI를 스크린숏용 고정 숫자로** — 실제 서버가 0/0/4/0을 보내는데 47초·132.9% 같은 값을 그리면
  거짓말이 된다. 기각. 미리보기 서버는 `build_studio()`를 그대로 써서 값이 화면 규칙과 일치한다.

## 영향 범위

- `scripts/pc_office_ui.html` — `#theme-switch`, `#org-stage`(KPI·세션/응답 카드·허브·연결선·노드·
  처리량·티커), `.og-*` CSS, `setTheme/readTheme/renderOrg/buildOrgNodes/buildOrgLinks`, 패널 서브타이틀
  (`LINK · 뭉치 ↔ 용민`). 기존 야간 슬롯·id는 그대로.
- `scripts/preview_office_states.py` — 티커 검수용 타임라인 4줄(장면 공통).
- `scripts/test_office_bridge.py` — `test_theme_switcher_and_org_command` 추가.
- 이 문서.

## 검증

- `python3 -m unittest discover -s scripts -p "test_*.py"` — 131건 통과.
- 1440×900 스크린숏(`work/office-theme-shots/`): `org-command-idle/running/done/blocked.png`,
  `night-studio-idle/running/done.png`.
- 실측 검사(`verify.py`): 8조합(2테마×4장면)에서 카드 간 겹침 0, 부모 밖 넘침 0, `#panel`
  `scrollHeight == clientHeight`(816), 무대 넘침 0.
- 상호작용 검사(`interact.py`): 전환·저장·새로고침 유지·폴링 지속·프로젝트 메뉴·노드→답변 탭·
  채팅 입력·첨부 버튼·ON AIR 복귀 — 24항목 통과.

## 되돌리기

`#theme-switch`와 `#org-stage` 블록을 지우고 `setTheme(...)` 호출을 빼면 야간 방송국 단일 화면으로
돌아간다. 서버·API는 바뀌지 않았으므로 데이터 계약에는 영향이 없다.
