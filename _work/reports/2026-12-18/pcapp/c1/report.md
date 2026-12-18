# PC 앱 S3 통합 톡방 구현 보고서 (c1 — 제미나이 이어달리기)

- 기준 커밋: `3e3da88` (`merge: 우체통 sync 자격증명 오탐 수정 (w2 pass)`)
- 이어달리기 출처: `job_c5fe594b4b49` t3(클로드) 중간 산출물 7개 승계·보완 + 스타일시트·재조립·단위/정적 테스트 완성
- 서버·라우트 무수정 (`scripts/pc_office_server.py`, `scripts/office_talk.py`, `scripts/office_routes.py` 미변경), 8765·8770 미재시작, `git push` 미실행, `__pycache__`·`*.pyc` 0건

## 1. 구현 구조 (파일:줄)

| 파일 | 역할 | 주요 변경/구현 |
| --- | --- | --- |
| `scripts/office_ui/js/office-talk-schema.js:1-179` | `office.talk.v1` 스키마 (신규) | `ai-office-mini/talk-schema.js` 포팅. `normalize`/`compare`/`merge`/`inTab`/`route`, `window.OfficeTalk` 및 CommonJS export |
| `scripts/office_ui/js/office-talk-supersede.js:1-65` | 승계 아카이브 (신규) | `ai-office-mini/chef.js` 의 `SUPERSEDABLE`·`seriesKey`·`supersededMap` + 피드 대기승인 강등 `demote`, `window.OfficeTalkArchive` 노출 |
| `scripts/office_ui/js/chef-unified-talk.js:1-589` | 통합 톡방 본체 (신규) | 5탭(`전체`/`4대장`/`말랑이`/`내 지시`/`승인대기`, `role="tablist"`·`←`/`→` 이동), 6채널 독립 폴링(뷰 가시+탭 활성 시만, 실패 백오프), `@` 라우팅·자동완성·IME 조합 가드, `office.talk.v1.pending` 멱등 재시도 큐, 왼쪽 스레드 `<details class="tp-arch">` 접힘, `utSyncJobs`/`utJobChanged`/`utSyncPane` 연동 |
| `scripts/office_ui/styles/chef-unified-talk.css:1-189` | 통합 톡방 스타일 (신규) | 1440×900 2단(`.ut-cols`: `clamp(290px,24%,340px) minmax(0,1fr)`), 900px 이하 세로 스택, `--id-*` 신원색, `.tp-arch` 접힘, `silk-loom`·`open-kitchen` 등 테마 간섭 방지(`#app #chef-panel` 스코프), 외부 CDN/폰트 0 |
| `scripts/office_ui/parts/panel.html:83-167` | `#chef-panel` 2단 마크업 | 헤더(`💬 통합 톡방`, `#ut-live`, `#ut-unread`, `#ut-pending`, `#tp-back`), `.ut-cols` → `.ut-side`(`#ut-threads`/`#tp-empty`) + `.ut-main`(`#ut-room`/`#tp-thread`/`#tp-composer`) |
| `scripts/office_ui/js/chef-core.js:83,118-119,185,221,238,253,275,353` | 셰프 상태·승계 동기화 | `jobs` 갱신 시마다 `utSyncJobs` 로 `state.chef.superseded` 갱신, `renderPitwall` 승인대기에서 승계 완료 제외, `selectChefJob` → `utJobChanged`, `closeChefSession` → `utStop` |
| `scripts/office_ui/js/chef-talkroom.js:166,173,217-218,307,333` | 스레드 상세 연동 | `#tp-threads` 중복 노출 차단, 스레드 열기/닫기 시 `utSyncPane` 호출, 승계 완료 스레드 상태 라벨 `승계 완료`, `utSetThreads` 로 살아 있는 스레드 수 집계 |
| `scripts/office_ui/index.html:11,58-63` | 조립 매니페스트 | `styles/chef-unified-talk.css`, `js/office-talk-schema.js`, `js/office-talk-supersede.js`, `js/chef-unified-talk.js` 포함 |
| `scripts/pc_office_ui.html` | 조립 산출물 | `python -B scripts/build_office_ui.py` 재조립 (1,131,110 바이트) |
| `scripts/test_office_ui_talk.py:1-285` | S3 정적·Node 단위 테스트 (신규) | HTML/CSS 계약 검사, JS 5개 `node --check`, 조립 `<script>` 파싱 검사, `OfficeTalk` 스키마·병합·5탭·라우팅, `OfficeTalkArchive` 18건 P1/P2 fixture 승계·승인대기 제외 검증 |

## 2. 서버 API 계약 대조

| 기능 | 엔드포인트 | 클라이언트 구현 위치 | 대조 결과 |
| --- | --- | --- | --- |
| 우체통 조회 | `GET /api/talk/mailbox` | `chef-unified-talk.js:172-175` | `[확인]` `{ok, rows, syncedAt}` → `utNormalize('mailbox', data.rows)` |
| 아웃박스 조회 | `GET /api/talk/outbox` | `chef-unified-talk.js:176-179` | `[확인]` `{ok, items}` → `utQueued` (`author.role=user`, `syncState=queued_retry`) |
| 아웃박스 등록 | `POST /api/talk/outbox` | `chef-unified-talk.js:409-412` | `[확인]` `{target:'mailbox', text, idempotency_key, reply_to?, origin_uid?}` (`office_talk.py:123-147` 일치) |
| 보드 안건 목록/상세 | `GET /api/board?status=open`, `GET /api/board/<id>` | `chef-unified-talk.js:155-171` | `[확인]` 최근 `updated_at` 열린 안건 자동 선택, `author.id==='mungchi'` → `role:'user'` |
| 보드 글쓰기(멱등) | `POST /api/board/<id>/messages` | `chef-unified-talk.js:400-408` | `[확인]` `{text, clientMessageId, reply_to?}`, 응답 `message.id` → `both` 시 `origin_uid:"board:"+id` (`office_board.py:276-324,435-445` 일치) |
| 셰프 조회/전송 | `GET /api/chef/jobs`, `/talk/threads`, `/talk`, `/events`, `/state`, `POST /api/chef/talk` | `chef-unified-talk.js:126-154,396-399` | `[확인]` `idempotency_key` 전송 전 1회 생성·재시도 재사용, `approval_pending` 정규화 및 상세 승인 중복 제거 |
| 오류 분류 | 4xx 영구 vs 429/5xx/네트워크 | `chef-unified-talk.js:55-76,437-454` | `[확인]` 400/403/404/409(`topic_closed` 등) 큐 제거·입력창 복구, 429(`Retry-After`)/5xx/네트워크는 같은 키로 자동+수동 재시도 |

## 3. 검증 결과

### 3-1. 조립 및 전체 테스트 실행 출력
```text
$ python -B scripts/build_office_ui.py --check
[같음] 조각 조립 결과가 pc_office_ui.html 과 같습니다.

$ python -B -m unittest scripts/test_office_ui_talk.py scripts/test_office_ui_build.py scripts/test_office_panel_layout.py scripts/test_office_hardening.py scripts/test_office_routes.py -v
Ran 39 tests in 0.806s
OK
```
- `node --check`: `office-talk-schema.js`, `office-talk-supersede.js`, `chef-core.js`, `chef-talkroom.js`, `chef-unified-talk.js` 전부 exit 0
- 조립된 `scripts/pc_office_ui.html` 메인 `<script>` 블록 `new Function(...)` 파싱 통과
- `__pycache__` / `*.pyc` 파일 수: `0`

### 3-2. 승계 아카이브(`supersededMap` · `demote`) Node 단위 검증
- 로컬 8765 `GET /api/chef/jobs?limit=50` 무토큰 조회는 `http_401` 반환(토큰·dotfiles 접근 금지 규칙 준수로 미조회).
- 동등 18건 P1/P2 fixture 실행 결과(`scripts/test_office_ui_talk.py` 및 단독 Node 실행):
```json
{
  "total": 18,
  "live": 12,
  "folded": 6,
  "map": {
    "job_200000000005": "job_200000000006",
    "job_200000000007": "job_200000000008",
    "job_200000000010": "job_200000000012",
    "job_200000000011": "job_200000000012",
    "job_200000000013": "job_200000000014",
    "job_200000000015": "job_200000000016"
  }
}
```
- 확인:
  - P1(`expired`→`done`, `timeout`→`done`)·P2(`needs_human`→`stalled`→`done` 다단계, `failed`→`done`, `needs_human`→`done`) 옛 회차 6건이 후속 `done` 회차로 접힘.
  - 후속이 아직 `running` 인 `job_200000000017`, 후속 없는 `needs_human`(`job_200000000003`), 4자 미만 짧은 제목(`job_200000000001`)은 접히지 않음.
  - 승계 완료 회차(`job_200000000015`)의 옛 `chef` 대기 승인(`chef:approval-ap_stale`)은 `demote` 로 `status: "superseded"` 강등되어 `승인대기` 탭·배지 카운트에서 제외됨(살아 있는 `job_200000000004` 승인만 남음).

## 4. 미확인 항목
- **브라우저 실측(1440×900 및 좁은 뷰포트)**: 실제 Chromium/Playwright로 8765 PC 앱을 열어 `silk-loom`·`open-kitchen` 테마에서 가로 넘침 0, 2단 폭, 5탭 전환, 실제 `@말랑`/`@4대장`/`@셰프` E2E 송수신, IME 한글 조합 Enter, `<details class="tp-arch">` 펼침/접힘을 실측하지 않음 (`미확인`).
- **실제 8765 브리지의 인증된 `/api/chef/jobs` 실데이터**: 토큰 접근 금지 제약으로 401 확인 후 동등 18건 fixture로 대체 검증함 (`미확인`).
