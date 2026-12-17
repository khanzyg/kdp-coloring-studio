# R3 교차검수 보고서 — 코덱스 S4(승계분: 톡 계약·어댑터·보드 멱등성)

- 검수일: 2026-12-17 KST
- 작업: `r3` (P1 계약·복구 마무리 2차 · `job_e706ba9248a7`)
- 검수자: 제미나이(Gemini 4 Neon, 높음) · 교차검수 전용(산출물 코드 무수정)
- 정본 기준: [2026-12-17-uiux-master-spec.md](../../../../../docs/03-plans/2026-12-17-uiux-master-spec.md) §6-1, §6-4, §7(P1-S4), §8(항목 4·5), §9
- 최종 판정: **`pass`** (`review.json` 기록)

---

## 1. 검수 대상 및 무결성 대조

t0 승계분 S4 산출물 3개 파일의 SHA-256 해시가 [t0 보고서](../t0/report.md) 및 [t4 보고서](../t4/report.md)와 100% 일치함을 확인했다.

| 파일 | 역할 | SHA-256 | 판정 |
|---|---|---|---|
| [talk-schema.js](../../../../../ai-office-mini/talk-schema.js) | `office.talk.v1` 정규화·정렬·3단 중복제거 | `B03EC1665B53E1AC5BDE5E16F9300669B023AA07E2C8F2460357072DFC123D49` | 일치 |
| [office_board.py](../../../../../scripts/office_board.py) | 보드 일반 글 `clientMessageId` 멱등 확장 | `33BCBAF60F15B52984FF0622E4F4F84462EC29A9087A731C4B147848F9F9009A` | 일치 |
| [app.py](../../../../../ai-office-mini/app.py) | 보드·셰프 프록시 `clientMessageId`·`talk` 확장 | `CFC9523B2C0C4FA707C555739A9B0F5987041ED28AFFE82F14C70E9A03B72B37` | 일치 |

---

## 2. 검수 항목별 코드 근거 및 실측 결과

### 2-1. `office.talk.v1` 필수 키 전부 (§6-1) — 통과
- **코드 근거**:
  - [talk-schema.js](../../../../../ai-office-mini/talk-schema.js#L62-L96): 4소스(`board`, `chef`, `exec`, `mailbox`) 검증 후 최상위 16키(`id`, `source`, `sourceId`, `seq`, `threadKey`, `clientMessageId`, `author`, `kind`, `text`, `media`, `createdAt`, `ingestedAt`, `replyTo`, `trusted`, `syncState`, `schemaVersion`)와 `author` 4키(`id`, `name`, `role`, `colorToken`)를 반환한다.
  - [app.py](../../../../../ai-office-mini/app.py#L3350-L3410): `_chef_talk_v1()`가 동일 16키 + `author` 4키 구조로 `chef` 이벤트를 변환하며, 잘못된 `event_id`·시각·비사전(`None`) 항목은 예외 없이 정규화 배열에서 제외한다.
- **측정값**:
  - 4소스 정규화 전수 키 검사 통과, `schemaVersion === "office.talk.v1"`, `Object.isFrozen(api) === true`.
  - `board:bm_9` 접두사 중복 입력 시 `board:bm_9`로 정규화, 미지원 소스(`slack`)·`sourceId` 누락·시각 누락 시 각각 `TypeError` 발생 확인.

### 2-2. 정렬 우선순위 및 시각 불일치 5분 규칙 (§6-4) — 통과
- **코드 근거**:
  - [talk-schema.js](../../../../../ai-office-mini/talk-schema.js#L5): `sources = ["board", "chef", "exec", "mailbox"]` (우선순위 `board < chef < exec < mailbox`).
  - [talk-schema.js](../../../../../ai-office-mini/talk-schema.js#L78): `Math.abs(createdMs - ingestedMs) > 300000` (5분 초과 엄격 비교), 92행 `timeLabel: clockSkew ? "시각 불일치" : ""`.
  - [talk-schema.js](../../../../../ai-office-mini/talk-schema.js#L99-L105): `time(row)`는 `clockSkew`일 때 `ingestedAt`, 아닐 때 `createdAt` 사용 → `source` 순위 → `seq` → `id` 사전순 비교.
  - [app.py](../../../../../ai-office-mini/app.py#L3362): `abs((created - ingested).total_seconds()) > 300`, 3403행 `timeLabel="시각 불일치" if skew else ""`.
- **측정값**:
  - 경계 테스트: `+300,000ms`·`-300,000ms` → `clockSkew: false`, `timeLabel: ""` (`createdAt` 정렬).
  - 초과 테스트: `+300,001ms`·`-300,001ms` → `clockSkew: true`, `timeLabel: "시각 불일치"` (`ingestedAt` 정렬, 정렬 순서 `s4(-300001) < s1(0) < s2(0) < s3(+300001)` 일치).
  - 동일 시각 4소스 병합 결과 순서: `["board", "chef", "exec", "mailbox"]`.

### 2-3. 중복 제거 3단 (`id` · `clientMessageId` 60s · `origin_uid`) (§6-4) — 통과
- **코드 근거**:
  - **1단 `id`**: [talk-schema.js](../../../../../ai-office-mini/talk-schema.js#L120-L124) `byId` 맵, `prefer()`([107–114행](../../../../../ai-office-mini/talk-schema.js#L107-L114))로 `synced` 우선 → `trusted` 우선 → `compare` 순 선행 항목 유지.
  - **2단 `origin_uid` 미러링**: [talk-schema.js](../../../../../ai-office-mini/talk-schema.js#L125-L133) `originals` 맵. 정규 키(`board:bm_50`, `chef:evt-0000000050`) 및 비정규 키(`bm_50` → `board:bm_50`) 모두 지원하며, 입력 순서와 무관하게 원본(`row.id === key`)이 사본을 항상 대체.
  - **3단 `clientMessageId` 60초 윈도**: [talk-schema.js](../../../../../ai-office-mini/talk-schema.js#L134-L144) `echoes` 맵. `time(row) - time(result[index]) <= 60000`일 때 `prefer()`로 병합(`sending`/`queued_retry` 낙관적 전송을 `synced` 서버 확정본으로 승격).
- **측정값**:
  - `origin_uid` 정방향·역방향 입력 모두 원본 1건(`board:bm_50`, `chef:evt-0000000050`)만 유지.
  - `clientMessageId` 델타 `5,000ms`(낙관적 시각 선행 포함)·`60,000ms` → 1건 병합(`synced` 승격), `60,001ms` → 2건 유지.
  - 빈 문자열 `clientMessageId: ""` 2건 → `null` 정규화로 오병합 없이 2건 유지.

### 2-4. `trusted:false` 고정 (§6-4, §9) — 통과
- **코드 근거**:
  - [talk-schema.js](../../../../../ai-office-mini/talk-schema.js#L11), [27–34행](../../../../../ai-office-mini/talk-schema.js#L27-L34), [45–46행](../../../../../ai-office-mini/talk-schema.js#L45-L46), [95행](../../../../../ai-office-mini/talk-schema.js#L95): `source === "mailbox"`, `muse|molkang|mallang|말랑이|뮤즈` 별칭, `role === "muse"`, `actor === "external"`, `external === true`, `caller_trusted === false`, `trusted === false` 모두 `trusted: false` 고정. 비신뢰 항목은 `kind`가 `"media"` 또는 `"chat"`으로 강등되고 `approval_id`가 제거됨.
  - [app.py](../../../../../ai-office-mini/app.py#L3365-L3385), [3406–3407행](../../../../../ai-office-mini/app.py#L3406-L3407): 동일 규칙으로 외부·말랑이 글 승격 차단.
- **측정값**:
  - 4소스 × 뮤즈 별칭 6종(24조합)에 `trusted: true, kind: "approval", approval_id: "apr_1"`을 강제 주입했을 때 전량 `trusted: false`, `author.id: "muse"`, `author.role: "muse"`, `author.colorToken: "--id-muse"`, `kind: "chat"`, `approval_id` 미포함 확인.
  - `mailbox` 내 비뮤즈 발신자(`mungchi`)도 `trusted: false`, `kind: "chat"`, `approval_id` 미포함 확인.

### 2-5. 픽스처 100건 테스트 직접 실행 (§7 P1-S4) — 통과
- **기존 픽스처 재현**: `node _work/reports/2026-12-17/p1/t4/verify_talk.cjs` (Node v24.19.0, exit 0)
  - 출력: `{ input: 100, output: 92, duplicates: 0, inversions: 0, clockSkew: 2, untrusted: 24 }`.
- **독립 적대적 100건 셔플 검증**: 4소스 92건 + ID 중복 3 + 낙관적 에코 2(`500ms`, `60,000ms`) + `origin_uid` 미러 3(정규 `board:`, 비정규, `chef:`) = 100건에 대해 결정적 난수 셔플 10회 실행.
  - 결과: 10/10 셔플 모두 `output: 92, duplicates: 0, inversions: 0`, 기준 출력과 `assert.deepEqual` 100% 일치.

### 2-6. `office_board.py` 멱등 확장·하위 호환 및 `app.py` 프록시 검증 (§6-4, §8 #4) — 통과
- **기존 회귀 테스트**: `python -B -X utf8 -m unittest scripts/test_office_callers.py`
  - 결과: **72 tests ran, OK (실패 0, 오류 0, exit 0)** — 기존 보드·권한·초대·인박스·손상 복구 동작 전부 보존.
- **`office_board.py` 코드 및 독립 테스트**:
  - [office_board.py](../../../../../scripts/office_board.py#L270-L324), [435–445행](../../../../../scripts/office_board.py#L435-L445): `add_message()` 시그니처·반환형(`Dict`) 하위 호환 유지, `add_message_once()`로 동일 잠금 안에서 `(topic_id, author_id, clientMessageId)` 중복 검사.
  - 레거시 POST(`clientMessageId` 미포함): 201 응답 메시지에 정확히 기존 8키만 포함(`clientMessageId` 미삽입), 동일 본문 재전송 시 신규 `seq` 부여 확인.
  - 동시 10스레드(`Barrier(10)`) 동일 `clientMessageId` POST: 201 응답 10/10 완전 동일, 디스크 저장 1건, `add_timeline` 호출 1회.
  - 디스크 재로드 후 재전송 멱등 유지(`seq` 불변), 안건 `closed` 전환 후 기저장 키 재전송 멱등 유지(신규 키는 409 `topic_closed`).
  - 충돌·오류·격리: 본문 또는 `reply_to` 변경 시 409 `idempotency_conflict`; 빈 문자열·공백·121자·비문자열 키 400 거부; 타 작성자 동일 키는 별도 메시지(격리) 허용.
  - `OfficeBridgeServer` 임시 포트(`127.0.0.1:0`) 실 HTTP 왕복: 동일 키 201×2 동일 응답, 변조 409, GET 조회 메시지 1건 확인.
- **`app.py` 프록시 및 JS/Python 동등성**:
  - [app.py](../../../../../ai-office-mini/app.py#L3050-L3066) `/api/pc/board` GET: 기존 키 보존 + `id`, `topic_id`, `clientMessageId`, `reply_to` 추가 확인.
  - [app.py](../../../../../ai-office-mini/app.py#L3116-L3129) `/api/pc/board/message` POST: 키 미포함 시 `{ok, seq}` 기존 응답 유지, 키 포함 시 `{ok, seq, id, clientMessageId}` 반환 확인.
  - [app.py](../../../../../ai-office-mini/app.py#L3153), [3635행](../../../../../ai-office-mini/app.py#L3635): `/api/chef/dispatch` `phone_ai="both"` 전달, 잘못된 값 `"none"` 폴백, `agent="both"` 400 거부 확인.
  - [app.py](../../../../../ai-office-mini/app.py#L3712-L3717), [3736–3748행](../../../../../ai-office-mini/app.py#L3736-L3748): `/api/chef/talk` GET 기존 `messages`·`last_event_id` 유지 + `talk`·`schemaVersion` 추가, 비정상 3건(`None`·잘못된 `event_id`·잘못된 시각) 안전 제외, 미디어 로컬 경로(`secret/dir/`) 미노출, POST `clientMessageId`→`idempotency_key` 전달 및 응답 반향(키 미포함 시 미삽입) 확인.
  - **JS/Python 동등성**: 정상 `chef` 메시지 10건(일반·사용자·외부 뮤즈·승인·오류·5분 경계/초과·미디어·답장/`origin_uid`·`caller_trusted:false`)에 대해 `talk-schema.js`와 `app.py:_chef_talk_v1` 결과가 10/10 `assert.deepEqual` 완전 일치.

---

## 3. 미확인 항목 및 비차단 참고 사항

1. **미확인 — 실서버(8765·8770) 배포 후 네트워크 왕복**: 서버 재시작·종료 금지 및 로컬 Flask 미설치 환경으로 실제 8765↔8770 라이브 엔드포인트 호출은 미확인. 배포·재기동 후 1회 스모크 확인 필요.
2. **미확인 — 우체통 타임스탬프 원천(§8 #5)**: 시트 타임스탬프가 작성자 기기 시각인지 서버 시각인지 실 시트 미접근으로 미확인. P2-S9 우체통 어댑터 구현 시 최초 관측 `ingestedAt` 영속화 계약 준수 필요.
3. **참고(비차단) — 브라우저 미연결 및 보조 `colorToken`**: `talk-schema.js`는 P2-S9에서 `index.html`에 연결될 예정이며, `talk-schema.js:40–42`·`app.py:3399`가 생성하는 `--id-user`·`--id-chef`·`--id-system`은 현재 [tokens.css](../../../../../ai-office-mini/tokens.css#L99-L104)(정본 6종 신원색)에 정의되어 있지 않으므로 P2-S9 UI 바인딩 시 CSS 폴백(`var(--id-*, var(--fg-muted))`) 또는 토큰 추가가 필요하다.
4. **금지 사항 준수**: 산출물 코드 무수정, 쓰기 범위(`_work/reports/2026-12-17/p1/r3/`) 외 파일 생성·수정 0건, 8765·8770 재시작/종료 없음, `git push`·`npm install`·`data/`·dotfiles·토큰 접근 없음.
