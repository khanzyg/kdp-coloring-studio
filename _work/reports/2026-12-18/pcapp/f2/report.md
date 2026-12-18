# f2 — PC앱 S3 통합 톡방 수정 보고 (코덱스 r3 차단 결함 6건 수정)

- **작성일**: 2026-12-18 (KST)
- **담당**: 제미나이 (`gemini-4-neon`, 높음)
- **기준 커밋**: `3e3da88` (S1·S2·우체통 sync 수정 포함)
- **승계 원본**: `job_4aa8eb4e511a` 작업트리 (`scripts/office_ui/`, `scripts/pc_office_ui.html`, `scripts/test_office_ui_talk.py`, `_work/reports/2026-12-18/pcapp/c0/`, `_work/reports/2026-12-18/pcapp/c1/`) — `r3/` 는 읽기 전용 참조만 수행.
- **서버 파일 무수정 확인**: `git diff --exit-code HEAD -- scripts/pc_office_server.py scripts/office_routes.py scripts/office_talk.py` 종료 0. 8765·8770 재시작 없음, `git push` 없음, 코덱스 호출 없음.

---

## 1. 차단 결함 6건 수정 요약

| ID | 심각도 | 수정 파일 | 핵심 수정 내용 |
| --- | --- | --- | --- |
| **R3-1** | high | `scripts/office_ui/js/chef-unified-talk.js` | `utPreferApproval()`·`utBuildDetail()` 추가. `events.events` 의 중복 `event_id` 를 제거하고, `approval_id` 별로 최신/최종 결정을 선택하며, `/api/chef/state.approvals` 의 현재 상태(`granted`/`rejected`/`expired`/`pending`)를 최우선 반영해 완료 작업에 옛 `pending` 이력이 남지 않게 수정. `utRender()` 집계도 첫 항목 고정 대신 `utPreferApproval` 로 최종 상태 유지. |
| **R3-2** | high | `scripts/office_ui/js/chef-unified-talk.js` | `utRequest()` 가 `AbortSignal` 을 받도록 확장하고, `utChannel()` 에 채널별 `seq`·`AbortController`·`c.abort()`·`c.poll(force)` 도입. `utJobChanged()` 에서 진행 중 `detail` 요청을 즉시 중단·무효화하고 새 작업으로 재조회(`detail.poll(true)`), `apply()` 직전 `(state.chef.jobId || '') === job` 재검사 및 `finally` 의 `seq === c.seq` 가드 추가. 작업 전환 시 구 `chef`/`exec` 답장 대상도 정리해 `@셰프` 대상이 항상 현재 선택 작업과 일치. |
| **R3-3** | high | `scripts/office_ui/js/office-talk-schema.js`, `scripts/office_ui/js/chef-unified-talk.js` | `office-talk-schema.js` `identity()` 에서 신뢰된 로컬 작성자 `pc`(`!external && id === "pc"`)를 `role: "user"`, 표시명 `PC 사무실`, 색상 토큰 `--id-user` 로 분류(외부 미검증 위장은 기존대로 `agent` 차단). `chef-unified-talk.js` 보드 어댑터도 `ut.selfIds = new Set(['mungchi', 'pc'])` 로 확장해 새로고침·재조회 뒤에도 `내 지시` 탭 분류 유지. |
| **R3-4** | medium | `scripts/office_ui/js/office-talk-schema.js`, `scripts/office_ui/js/office-talk-supersede.js`, `scripts/office_ui/js/chef-unified-talk.js` | `office-talk-schema.js` `inTab()` 에서 `row.status === "superseded"` 행을 모든 탭에서 제외. `office-talk-supersede.js` 에 `isSupersededRow(row, map)` 추가 및 `demote()` 가 `exec.sourceId`·`chef.threadKey` 기준 승계 회차를 모두 `status: "superseded"` 로 강등. `chef-unified-talk.js` `utRender()` 에서 탭 카운트·피드 산정 전 `!archive.isSupersededRow(r, map)` 로 필터링하면서 왼쪽 `<details class="tp-arch">` 접힘 목록은 그대로 유지. |
| **R3-5** | medium | `scripts/office_ui/js/chef-unified-talk.js` | `utBubble()` 이 `row.syncState === 'synced'` 일 때도 `ut.queue` 를 `row.clientMessageId === q.id || q.origin_uid === row.id` 로 조회. `보드+우체통(both)` 전송 중 보드만 성공하고 우체통이 큐에 남은 경우 `우체통 전송 실패`/`우체통 전송 대기`/`우체통 보내는 중` 상태와 수동 `다시 보내기` 버튼을 별도 노출하고, `ut.signature` 에 큐 상태(`id`, `tries`, `origin_uid`, `sending`)를 포함해 즉시 재렌더 보장. |
| **R3-6** | medium | `scripts/office_ui/js/chef-talkroom.js`, `scripts/office_ui/js/chef-core.js`, `scripts/office_ui/js/chef-unified-talk.js` | `chef-talkroom.js` 에 `tpPanelVisible()`·`tpSyncVisibility()` 및 `view.ctrl` 중단 로직 추가. `tpLoad()`·`renderTalkroom()`·`chef-core.js` 15초 `session.list` 가 주방(`kitchen`) 뷰나 숨김 상태에서 `/api/chef/talk/threads`·`/api/chef/talk` 호출을 중단하고 `tp.stale = true` 로 표시하며, `talk` 뷰 복귀 시 즉시 재조회. 주방 뷰에 필요한 `/api/chef/jobs`·`/api/chef/health` 폴링은 유지. `utVisible()` 도 `chefView === 'talk'` 검사 추가. |

---

## 2. 검증 결과

### 2-1. 빌드 · 구문 검사 · 위생
- **승계 직후 조립 일치**: `python -B scripts/build_office_ui.py --check` → `[같음]`
- **수정 후 재조립 및 확인**: `python -B scripts/build_office_ui.py` (`1,138,184` 바이트) → `--check` → `[같음]`
- **JS 구문 검사**: `scripts/office_ui/js/*.js` 19개 전부 `node --check` 통과 (실패 0). 조립된 `scripts/pc_office_ui.html` 메인 스크립트 `new Function(...)` 파싱 통과.
- **`__pycache__` / `*.pyc`**: 전체 저장소 재귀 검색 결과 **0건**.
- **서버 파일 무수정**: `scripts/pc_office_server.py`, `scripts/office_routes.py`, `scripts/office_talk.py` `git diff` 0건.

### 2-2. 단위·회귀 시험 5종 (`python -B -m unittest`)
실행 대상:
- `scripts/test_office_ui_talk.py` (신규 `test_r3_1_to_r3_6_regressions` 포함 9건)
- `scripts/test_office_ui_build.py` (4건)
- `scripts/test_office_panel_layout.py` (5건)
- `scripts/test_office_hardening.py` (16건 — 기존 Windows 동시 쓰기 하위 스레드 WinError 5 로그는 기존 테스트 동작과 동일, 단언 통과)
- `scripts/test_office_routes.py` (6건)

결과: **총 40건 OK (`1.008s`)**.

### 2-3. R3-1 ~ R3-6 회귀 검증 상세 (Node `vm` + Chromium 1440×900 격리 API 모의)

| 결함 | Node 회귀 (`test_office_ui_talk.py`) | Chromium 1440×900 (`pc_office_ui.html` 모의 API) | 판정 |
| --- | --- | --- | --- |
| **R3-1** | `ap1(pending→granted)` + `ap2(이력 pending, state granted)` → 완료 작업 `counts.approval=0`, `#ut-pending="승인대기 0"`; 활성 `ap3(pending)` → `counts.approval=1` | `job_9(done)` + `ap1(pending→granted)` + `state.approvals=[granted]` → `#ut-pending="승인대기 0"`, `#ut-tab-approval .ut-count="0"`, `.ut-pending` 0개 | **[확인]** |
| **R3-2** | `job_9` 상세 지연 중 `job_8` 전환 → `job_9` `AbortSignal` 중단 확인, 지연 응답 뒤에도 `parts.detail=["상세 job_000000000008"]`, `@셰프` 대상 `job_000000000008` | `job_9` 700ms 지연 중 `job_8` 클릭·복귀·900ms 대기 → 피드 `상세 job_000000000008` 표시(`job_9` 미표시), `@셰프` POST `job_id="job_000000000008"` | **[확인]** |
| **R3-3** | `author:{id:"pc"}` → `role="user"`, `inTab(user)=true`; 미검증 위장(`caller_trusted:false`) → `role="agent"`; 보드 재조회 후 `counts.user=1` | 서버 로컬 `author:{id:"pc", name:"PC 사무실"}` 보드 글 로드 후 `#ut-tab-user .ut-count="1"`, `내 지시` 탭에 `@4대장 PC확인` 표시 | **[확인]** |
| **R3-4** | `r3/review.json` 9작업+승인 2건 fixture: `supersededMap+demote+inTab` = `[7, 7, 0, 0, 1]`(기대 일치); `utRender` 9작업+보드 1건 = `all:7, crew:7`, `details.tp-arch` 카드 3건 유지 | 9작업(승계 3)+보드 1+선택작업 상세 2 → `작업 스레드 6개`, `승계 완료 3건` 접힘 카드 3건, 승계 3건(`회차 검증 1차` 등) 제외 확인(`all=9, crew=9`, 미제외 시 12) | **[확인]** |
| **R3-5** | `both` 전송에서 보드 `m2` 성공 + outbox 503 + 보드 재조회(`synced` 병합) 뒤 `다시 보내기` 버튼 1개·`우체통 전송 실패` 표시 → 클릭 시 보드 재전송 없이(`boardPosts=1`) outbox만 재시도(`outboxPosts=2`), 큐 0·버튼 0 | `@말랑 @4대장` 전송 후 보드 1회·outbox 503 → `다시 보내기` 버튼 1개 표시 → 클릭 시 동일 `idempotency_key`·`origin_uid="board:m2"` 로 outbox만 재전송(`boardPosts=1, outboxPosts=2`) 후 버튼 0 | **[확인]** |
| **R3-6** | `kitchen` 뷰(`rect 0x0`)에서 `renderTalkroom`·`tpLoad` 호출 시 `/api/chef/talk/threads` 0건 → `talk` 복귀(`tpSyncVisibility`) 시 즉시 1건 갱신 | `kitchen` 뷰 전환 후 16초 대기: `/api/chef/talk/threads` 0건, `/api/chef/health` 3건 유지 → `talk` 탭 복귀 시 `/api/chef/talk/threads` 즉시 재개(+2건) | **[확인]** |

---

## 3. 미확인 항목
- 실제 8765 서버 프로세스 대상 인증·실제 파일 저장·실제 송수신 및 실제 한글 IME 입력(규칙상 8765·8770 무재시작 및 격리 환경 검증만 수행).

## 4. 다음 단계
- 코덱스 재검수(r4) 진행.
