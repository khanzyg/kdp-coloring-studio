# W2 — 우체통 sync 수정 검수 보고서 (제미나이 · Gemini 4 Neon)

## 판정: **PASS**

차단 결함·회귀 없음. 우체통 자연어 본문(`Bearer fetch→blob` 등) 오탐이 해소되었고, 자격증명 키 구조·실제 비밀값·아웃박스 엄격 검사 및 응답/파일/로그 무노출 보안 의도가 유지됨을 확인했다.

---

## 1. 변경 범위 및 제약 준수 확인

- 기준 커밋: `653b9d6`
- 수정 파일(`git status --short`):
  - `M scripts/office_talk.py` (+13 / -8)
  - `M scripts/test_office_talk.py` (+15)
- `scripts/pc_office_server.py`: `git diff -- scripts/pc_office_server.py` 출력 없음(무수정).
- `__pycache__` / `*.pyc` 전수 스캔: **0건**.
- 8765·8770 서버 무조작, `git push` 없음, 코덱스 호출 없음, 산출물 코드 무수정.

---

## 2. 코드 정적 검수 근거

1. **정규식 분리 (`scripts/office_talk.py:18-27`)**
   - `_KEY_OR_SECRET`: 기존 자격증명 키 패턴(`(?i)"(?:(?:access|refresh|auth|api|bridge|office|id|client|private)[_-]?)?(?:token|secret|password|api[_-]?key|authorization|cookie)"\s*:`) + 비밀값 형태(`\bsk-[\w.-]{16,}`).
   - `MAILBOX_CREDENTIAL = re.compile(_KEY_OR_SECRET)`: `json.dumps` 직렬화본에서 문자열 값 내부 따옴표는 `\"`로 이스케이프되고 값 뒤에는 `:`이 오지 않으므로, 중첩 객체·배열 내 실제 자격증명 키 이름과 `sk-` 비밀값만 정확히 차단한다. `(?i)`가 패턴 선두에 위치해 `SK-...` 대문자 변형에도 적용된다.
   - `CREDENTIAL`: `_KEY_OR_SECRET` + `\bbearer\s+\S+` + `\b(?:token|secret|password|api[_-]?key)\s*=\s*\S+`. 기존 정규식과 동일한 매칭 집합을 유지한다.
2. **적용 경로 분리 (`scripts/office_talk.py:41-48, 68-69, 115-119, 134, 146, 172`)**
   - `_encode(..., pattern=CREDENTIAL)`과 `TalkStore.write(..., pattern=CREDENTIAL)`의 기본값이 `CREDENTIAL`이다.
   - `sync_mailbox`만 크기 검사(`115줄`)와 `mailbox.json` 저장(`119줄`)에 `MAILBOX_CREDENTIAL`을 전달한다.
   - `enqueue_outbox`(`134, 146줄`)와 `mark_outbox_done`(`172줄`)은 기본값 `CREDENTIAL`을 그대로 사용한다.
3. **서버 계층 토큰 차단 유지 (`scripts/pc_office_server.py:3580-3588`)**
   - `_handle_talk`가 `sync_mailbox`와 `outbox` 양쪽에서 `self.server.token`과 요청 `Authorization` 헤더 토큰이 payload 직렬화본에 포함되면 `400 bad_rows` / `bad_message`로 거절하는 로직이 그대로 유지된다.

---

## 3. 실행 및 직접 검증 근거

### 3-1. 기존·신규 테스트 스위트 (`PYTHONDONTWRITEBYTECODE=1`, `python -B`)

| 테스트 | 결과 |
| --- | --- |
| `python -B -m unittest discover -s scripts -p "test_office_talk.py" -v` | `Ran 26 tests in 11.214s — OK` (신규 2건 및 `test_no_credentials_in_files_responses_or_logs` 통과) |
| `python -B scripts/test_office_routes.py -v` | `Ran 6 tests in 0.001s — OK` |
| `python -B scripts/test_office_hardening.py -v` | `Ran 16 tests in 0.154s — OK` |
| `python -B scripts/test_office_ui_build.py -v` | `Ran 4 tests in 0.343s — OK` |

### 3-2. 임시 폴더 + 임시 포트(`OfficeBridgeServer`) 직접 시도 결과 (`python -B`)

```text
PASS: 75-row batch with Bearer fetch->blob, Token=, escaped JSON prose -> 200 & roundtrip exact
PASS: 8 mailbox credential key structures -> 400 bad_rows
PASS: 4 mailbox secret value patterns & server auth -> 400 bad_rows
PASS: 6 outbox credential cases -> 400 bad_message
PASS: zero marker/auth leakage in talk_dir files, HTTP responses, or stderr logs
PASS: CREDENTIAL matches batch (old failure confirmed), MAILBOX_CREDENTIAL allows batch
PASS: direct TalkStore & sync_mailbox verified
```

검증 항목 상세:
- **자연어 75행 배치 허용**: `...Bearer fetch→blob 경로...`, `Token = 헤더로 전달, password=없음, 예시: {"token": "not-a-key"}` 포함 75행을 `POST /api/talk/mailbox/sync`로 전송 → `200 {"ok": true, "count": 75}` 저장, `GET /api/talk/mailbox`로 원문 일치 확인. 동일 직렬화본이 구 `CREDENTIAL`에 걸렸던 것도 재확인.
- **메일박스 보안 유지**: 자격증명 키 8종(`author.apiKey`, `Authorization`, 중첩 `refresh_token`, `access_token`, `bridge-token`, `cookie`, `PASSWORD`, `private_secret`) 및 비밀값 4종(`sk-` 16자, `SK-` 24자, `sk-proj...`, 서버 실제 `auth` 토큰) → 전부 `400 bad_rows`.
- **아웃박스 보안 유지**: `Bearer <marker>`, 서버 `auth`, `Bearer fetch→blob`, `token = <marker>`, `api_key=<marker>`, `sk-...` → 전부 `400 bad_message`.
- **무노출 확인**: `talk_dir` 파일, HTTP 응답 본문, `stderr` 로그 전체에 `marker`·`auth` 미포함 확인.

---

## 4. 미확인 · 비차단 권고

1. **[미확인 · 비차단] 실서버 75행 원본 재전송**: 8765 재시작 금지 및 실제 폰 우체통 75행 원본 부재로 라이브 서버 재측정은 미수행. 배포·재기동 후 실제 75행 동기화 `200` 확인 필요.
2. **[권고 · 비차단] 우체통 본문 제3자 토큰 패턴 범위**: 현재 `MAILBOX_CREDENTIAL`은 자격증명 키 구조·`sk-` 비밀값을, `_handle_talk`은 브리지 자체 토큰을 차단한다. 우체통 자연어 본문에 제3자 JWT(`eyJ...`) 등이 직접 붙여넣어지는 경우까지 막아야 한다면 후속 작업에서 고정밀 접두사 패턴만 선별 추가 검토 가능.
3. **[권고 · 비차단] HTTP 회귀 테스트 보강**: `scripts/test_office_talk.py:83-97`의 신규 회귀 테스트는 `StoreTests`에 추가되었고 `BridgeTests`에는 HTTP 자연어 허용 케이스가 없다(이번 검수에서 임시 서버로 직접 검증 완료).
