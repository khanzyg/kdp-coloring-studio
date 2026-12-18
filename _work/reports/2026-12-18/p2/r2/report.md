# P2 교차검수 2차(r2 · 제미나이) 보고서 — S8 셰프 컴포넌트 6종·지적 수정 + S9 통합 톡방

- 검수자: 제미나이 (`Gemini 4 Neon`, 추론 강도 높음 / 관측 추론 강도 미확인)
- 검수 일시: 2026-12-18 KST
- 기준 명세: `docs/03-plans/2026-12-17-uiux-master-spec.md` (§5, §6)
- 검수 대상: t8 산출물(`ai-office-mini/chef.js`, `chef.css`, `s8/report.md`) · t9 산출물(`ai-office-mini/talkroom.js`, `talkroom.css`, `talk-schema.js`, `app.py`, `scripts/office_board.py`, `s9/report.md`) · `ai-office-mini/index.html` 연동 상태
- 산출물 코드 수정: **0건** (읽기·실측·판정만 수행, `__pycache__`·`*.pyc` 생성 0건)
- 최종 판정: **`pass`** (차단 결함 0건, 비차단 6건, 미확인 4건)

---

## 1. 재현 명령 및 산출물

```powershell
$env:PYTHONDONTWRITEBYTECODE="1"; python -B -X utf8 _work/reports/2026-12-18/p2/r2/verify_py.py
node _work/reports/2026-12-18/p2/r2/verify_ui.mjs
```

- 원자료: `verify-ui-results.json`, `verify_py.py`, `verify_ui.mjs`
- 스크린숏(육안 검증 완료): `integrated-1440.png`, `integrated-390-stage.png`, `integrated-390-talk.png`, `fallback-archive-390.png`, `fallback-badges-390.png`

---

## 2. 초점별 검증 결과

### (a) §5-4 컴포넌트 6종 · §5-3 6톤 · §5-5 390 반응형 · §5-6 reduced-motion · 토큰·접근성

| 항목 | 정본 기준 | 코드 위치 | 실측값 (1440 / 768 / 390) | 판정 |
|---|---|---|---|---|
| 셰프 배지 | 높이 48–64 · 아바타 32–44 · 이름 18 / 모델 12–13 · 생존점 8px · 예비 순번 칩 | `chef.js:585-593,1476-1503`, `chef.css:835-887,1485-1499` | 높이 48px · 아바타 44×44 · 이름 18px / 모델 12px · 생존점 8px · 예비칩 3개(`1 로두`·`2 나이`·`3 록`) | 통과 |
| 주문 티켓 | 최소 높이 96–128 · 좌측 3px · `task_id` 모노 · 2줄 클램프 · `tabular-nums` · 산출물 칩 | `chef.js:1320-1365`, `chef.css:1006-1041,1501` | rail 3px · `JetBrains Mono` · clamp 2 · `tabular-nums` · 2줄 제목 시 129.6px (비차단 참고) | 통과(비차단) |
| 파트 분배표(DAG) | 위상정렬 계층 · 노드 144–176×56–68 · 간선 1.5px(막힘 점선) · 220ms 전이 · 12 초과 `외 N` | `chef.js:1368-1432`, `chef.css:1503-1539` | 3층 · 12노드(144×56) · 간선 11(점선 9) · 1.5px · 0.22s · `"외 2"` | 통과 |
| 직원 트리 | 들여쓰기 16 · 행 36(터치 44) · L자 1px 연결선 · 등급 칩 · 3 초과 `+N` | `chef.js:1435-1466`, `chef.css:1542-1575` | 들여쓰기 16px · 행 36px(1440/768) / 44px(390 터치) · L선 1px · `"최상위"`×4 · `"+1"`×2 | 통과 |
| 티키타카 피드 | 아바타 28–32 · 최근 5건 · `task.progress` 최신 1건 치환 · 승계·반려 구분선 | `chef.js:1603-1649`, `chef.css:949-980,1577-1593` | 아바타 28×28 · 5건 · progress 3건→1건(`진행 3 (최신)`) · 구분선 `승계`·`반려` 2건 | 통과 |
| 진행 바 | 4단계(명세→분배→병렬→조립·검수) · 3px 트랙 · `scaleX` · `완료 N/M`(추정 % 금지) | `chef.js:570-576,1218-1283`, `chef.css:758-812` | 4단계 · 트랙 3px · `scaleX(0.5)` · `"완료 3/14"` (`%` 0건) | 통과 |
| §5-3 6톤 | 색+SVG+텍스트 · `stopped` 비실패색 | `chef.js:39-105`, `chef.css:179-184`, `tokens.css:172-179,310-315` | `stopped`→`idle`(`#8fa3a6`) ≠ `failed`(`#f87171`), 6톤 색+SVG+라이브 라벨 유지 | 통과 |
| §5-5 반응형·넘침 | 1440 3열 / 768 2열 / 390 단일 · 넘침 0 · 엄지존 ≥48×44 · 입력 16px | `chef.css:640-747,1044-1121` | 1440 `302.4/729.6/360`, 768 `392/340`, 390 넘침 0 · `#apOk`/`#apNo` 170×44(390) · `viewport-fit=cover` | 통과 |
| §5-6 저동작 | `prefers-reduced-motion` 애니메이션 0 | `chef.css:1422-1451`, `talkroom.css:91-93` | `getAnimations({subtree:true})` 실행 중 0건 (1440·768·390) | 통과 |
| 토큰 3계층 | raw hex 0 · `--p-*` 직접 참조 0 | `chef.css`, `talkroom.css`, `tokens.css:183-284` | 세 파일 모두 raw hex 0, `--p-*` 직접 참조 0 | 통과 |
| 접근성(critical) | axe critical 0 | `#chefRoot` + `#talkRoomMount` | 동등 7규칙(button-name·image-alt·label·list·duplicate-id·aria-hidden-focus·tablist) 위반 0건 (`axe-core` 자체 미설치는 미확인) | 통과(미확인 병기) |

### (b) [지적 a] `needs_human` 승계 아카이브

- 코드: `chef.js:1055-1090` (`SUPERSEDABLE`, `seriesKey`, `supersededMap`), `chef.js:1163` (`#f1Status`), `chef.js:1200-1214` (`#ckJobSel`), `chef.js:1764-1806` (`#tabTalkN`, `#tpStatus`, `.tp-arch`).
- 폴백 톡방 390×844 · 1440×900 실측 전/후 비교(P1 `needs_human` 5건 + 무관한 `needs_human` 1건 + 현재 P2 + 6차 `done`):

| 지표 | 6차 `done` 전 | 6차 `done` 후 |
|---|---|---|
| 톡방 헤더 칩 (`#tpStatus`) | `7개` | **`3개`** |
| 하단 탭 안 읽음 합계 (`#tabTalkN`) | `20` | **`8`** |
| 최상위 톡방 카드 (`#tpThreads > .tp-card`) | `7` | **`3`** + 접힘 행 `승계 완료 5건`(닫힘) |
| 보이는 `'사람 확인 필요'` 배지 | `6` | **`1`** (무관한 표지 시안만) |
| 작업 선택기 항목 (`#ckJobSel`) | `7` | **`3`** |

- TalkRoom 마운트 상태(실제 `index.html`)에서도 `#tabTalkN`=`8`, `#ckJobSel`=`3개`로 승계 완료 5건이 동일하게 제외됨을 실측.
- 결정성 경계 시험: `goal` 없이 `title`만 있는 경우 5건 판정(실제 `_chef_job()` 형태 대응), 후속이 `running`인 경우 0건(미아카이브), `goal` 내 `job_id` 참조만 있는 경우 1건 판정 확인.

### (c) [지적 b] 톡방 목록 카드 `.ck-chip` 390px 잘림 검증

- 코드: `chef.css:1458-1462` (`.tp-card .tp-meta { flex-wrap: wrap }`, `.ck-chip { flex: 0 0 auto }`).
- 390×844 · 1440×900 직접 렌더 및 Range 텍스트 폭 실측(`fallback-badges-390.png` 육안 확인):
  - `사람 확인 필요`: 칩 112px / 글자 73px (`clipped: false`)
  - `조리 중`·`검수 중`: 칩 75.5px / 글자 36.5px (`clipped: false`)
  - `완료`·`실패`: 칩 61.1px / 글자 22.1px (`clipped: false`)
  - `승인 대기`: 칩 86.5px / 글자 47.5px (`clipped: false`)

### (d) §6-2 5탭 · §6-3 쓰기 라우팅 · 10회 멱등 · 병합 100건 · 외부 `trusted:false` · 429/오프라인

- **5탭·치수 (`talkroom.js:4,250-267`, `talkroom.css:19-89`)**: `전체`·`4대장`·`말랑이`·`내 지시`·`승인대기`(+숫자 배지 `1`), 5개 탭 높이 전부 44px, 헤더 52px, 전송 44×44px, 입력 16px, 대상 칩 28px, 말풍선 최대 비율 0.781(1440)/0.780(768)/0.784(390) ≤ 0.82, 3개 해상도 모두 넘침 0.
- **쓰기 라우팅 (`talk-schema.js:160-174`, `talkroom.js:208-243,370-486`)**:
  - 단위 시험 16케이스 + 브라우저 E2E 실측: `@말랑이` → `talk/outbox`, `@4대장`·일반 글 → `pc/board/message`, `@셰프` → `chef/talk`, 우체통 행(`mailbox:12`) 답장 + `@4대장` 입력 → 원본 `talk/outbox` (`reply_to: "mailbox:12"`), 양쪽(`@말랑이 @4대장`) → `pc/board/message` 원본 저장 후 `talk/outbox`에 `origin_uid: "board:bm_7"` 사본 전송, `@알수없음` → 전송 0건 + `.tr-choices` 표시, IME(`isComposing`/`keyCode:229`) → 전송 0건.
  - `"승인"` 및 `"@셰프 승인"` 입력 시 `/api/chef/approve` 호출 **0건** 확인(승인 카드 버튼 전용 유지).
- **동일 키 10회 멱등 재현 (`app.py:4063-4083,3109-3134`, `scripts/office_board.py:276-324`)**:
  - `POST /api/talk/outbox` 동일 `idempotency_key` 10회 → SQLite 저장 **1건**(고유 id 1개), 본문 변경 시 `409 idempotency_conflict`, 잘못된 target `400`.
  - `POST /api/pc/board/message` → `BoardStore.add_message` 동일 `clientMessageId` 10회 → 저장 **1건**(고유 id 1개), 본문 변경 시 `409 idempotency_conflict`.
- **병합 100건 (`talk-schema.js:117-146`)**: 202건 입력(100건 역순 + 100건 반복 + 60초 이내 에코 + `origin_uid` 미러) → 결과 100건, 중복 **0**, 정렬 역전 **0**, 60초 초과 에코 보존(2건), 5분 초과 시각 차 `clockSkew: true` + `"시각 불일치"` 표시(브라우저 렌더링도 확인).
- **외부 글 `trusted:false` (`talk-schema.js:23-53`, `app.py:4006-4016`)**: `mailbox`·`muse`·`external`은 `trusted: true`/`kind: "approval"`/`approval_id`를 주입해도 `trusted: false`, `kind: "chat"`, `approval_id` 제거 확인.
- **429 백오프 · 오프라인 아웃박스 · 가상화 (`app.py:4026-4050`, `talkroom.js:16-43,104-137,312-330,389-435`)**:
  - 서버: `gog --readonly sheets get` 2회 호출 → 1회 실행(90초 캐시), 429 `Retry-After: 23` 우선 및 미지정 시 지수 백오프+지터(`13s`), 이전 행 2건 유지.
  - 클라이언트: 429 `Retry-After: 2` → `"우체통 지연 중 · 마지막 동기화 0초 전"`, 호출 250ms 1회 / 2350ms 2회. 503 오프라인 2건 → IndexedDB(`office.talk.v1`) 보관 → 복구 시 동일 `clientMessageId`로 FIFO 순차 전송. 260건 초과 시 DOM 200건 유지·상단 스크롤 복원 확인.

### (e) `app.py` · `scripts/office_board.py` · `talk-schema.js` 회귀

- `ai-office-mini/app.py`: `git diff` `+160 / -0`(삭제 0줄). 기존 29개 + 신규 5개 = 34개 라우트 중복 0. 터널 자동 스위칭(`_pc_http`·`PC_CAUSES`), `CHEF_*` 허용 목록(`_chef_allow_get`/`_chef_allow_post`)·한도(8/60/40/12) 무훼손. `GET /api/chef/events` 잘못된 `job_id` 400 및 상한 절단(60/6), `GET /api/chef/jobs` 상한 절단(8) 확인. Python AST 파싱 통과(4121줄).
- `scripts/office_board.py`: 변경 0줄, AST 파싱 통과(495줄).
- `ai-office-mini/talk-schema.js`: `Object.isFrozen(OfficeTalk) === true`, 기존 4개 API(`schemaVersion`, `normalize`, `compare`, `merge`) 무회귀 + `inTab`, `route` 추가.

### (f) `chef.js` ↔ `talkroom.js` 마운트 계약

- `index.html:1803-1805,5201-5207`에 `talkroom.css`·`talk-schema.js`·`talkroom.js`가 `chef.js`보다 먼저 로드되어 부팅 시 자동 마운트.
- 스파이 실측: `TalkRoom.mount(#talkRoomMount)` 1회(`spy.mounts === 1`), 재마운트 `false`, `TalkRoom.setJob()`은 작업 ID가 바뀔 때만 호출(`[null, "job_111111111111", "job_222222222222"]`), 기존 `.tp-head`·`.tp-scroll`·`.tp-wrap` 숨김(`display: none`, `.tp-card` 0건).
- `talkroom.js` 차단 시 `chef.js` 기존 톡방 UI(`#tpThreads`)로 정상 폴백 확인.

---

## 3. 비차단 권고 및 미확인 항목

### 비차단 (후속 P3/운영 다듬기 권고)
1. **주문 티켓(`.ord`) 세부 표시**: 2줄 제목 높이 129.6px(스펙 96–128 대비 +1.6px), 개별 과제 경과 시간 및 산출물 칩은 현재 `.stn-meta`/텍스트(`쓰기 N곳`)로 대체됨(`chef.js:1339-1346`, `app.py:3251-3277`).
2. **1440px 승인 카드 ↔ 톡방 컴포저 겹침**: 승인 대기 `#apBar`(`chef.css:1058-1066`, `right:12px; bottom:12px`)가 표시 중일 때 우측 통합 톡방 입력창을 가림(`integrated-1440.png`). P3에서 중앙 열 하단 정렬 등 검토 권고.
3. **승계 아카이브 서버 데이터 제약**: `app.py:3230-3248` `_chef_job()`은 `goal` 미포함·`title` 120자 절단·`CHEF_JOBS_MAX=8`이라 실서버 P1 5회차 제목 패턴이 다르거나 8건 밖이면 접히지 않을 수 있음.
4. **DAG `외 N` 서버 절단**: `app.py:3517`이 `tasks[:12]`로 잘라 실서버에서 13건 이상 과제 시 `"외 N"`이 보이지 않을 수 있음.
5. **직원 트리 데이터원**: 서버 서브에이전트 목록 부재로 대장→과제 표시 + 모델명 휴리스틱 등급(`chef.js:1436-1441`).
6. **폴백 전용 UX 노출 범위**: 기본 `index.html`에서 `TalkRoom`이 마운트되면 `.tp-arch`·`.tp-card .ck-chip`은 폴백 경로에만 남고, 마운트 경로에서는 `#tabTalkN`·`#ckJobSel`·`#f1Status`에 승계 아카이브가 적용됨.

### 미확인
1. **`axe-core` 전체 규칙**: 미설치(npm install 금지)로 색 대비 등 나머지 규칙 미실측(critical 7규칙 동등 스크립트 0건으로 대체).
2. **실서버·실시트 데이터**: 8765·8770·`data/` 접근 금지로 실제 P1 5회차 제목/상태, Google Sheets 우체통 실제 열 배치, 외부 소비자 시트 배달 미확인.
3. **운영 Flask HTTP 프로세스**: 기본 Python에 Flask 미설치로 대역 + 실제 SQLite/BoardStore로 검증.
4. **아이폰 실기기(WKWebView/피클 웹뷰)**: headless Chromium(1440·768·390)만 실측.
