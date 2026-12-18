# W1 — 우체통 sync 자격증명 오탐 수정 (클로드 · claude-fable-5-2)

읽은 스킬: 없음(2파일 국소 수정, 작업 지시서의 절차만 따름 — RED→GREEN).

## 원인

- `scripts/office_talk.py` 의 `CREDENTIAL` 정규식이 키 구조·비밀값 형태와 함께 **문장 패턴**(`\bbearer\s+\S+`, `token = ...`)까지 한 덩어리였다.
- `sync_mailbox` 가 `_encode(rows, "bad_rows")` 로 배치 전체 직렬화본에 이 정규식을 돌리므로, 본문에 `Bearer fetch→blob` 이 든 행 하나만 있어도 배치 전체가 `400 bad_rows`.
- 같은 정규식이 `TalkStore.write` 안에서도 돌아, sync 검사만 풀면 저장 단계에서 `storage_failed` 로 다시 막힌다(두 곳을 함께 풀어야 함).

수정 전 재현(신규 테스트, 수정 전 실행):

```
File "scripts/office_talk.py", line 110, in sync_mailbox
    if len(_encode(rows, "bad_rows")) > 400 * 1024:
File "scripts/office_talk.py", line 40, in _encode
    raise TalkError(error)
office_talk.TalkError: bad_rows
Ran 26 tests in 13.783s
FAILED (errors=1)
```

## 수정 (`scripts/office_talk.py`, +13 −8)

- 정규식을 둘로 분리:
  - `MAILBOX_CREDENTIAL` = 자격증명 **키 이름**(`"apiKey":`, `"refresh_token":`, `"Authorization":` … 대소문자 무시, 기존 키 패턴 그대로) + `sk-` 16자 이상 비밀값 형태.
  - `CREDENTIAL` = 위 + 문장 패턴(`bearer X`, `token = X`) — **기존과 동일한 매칭 집합**, 아웃박스 기본값.
- `_encode(value, error, pattern=CREDENTIAL)`, `TalkStore.write(name, value, pattern=CREDENTIAL)` 에 선택 인자 추가. 기본값이 기존 정규식이라 아웃박스 경로(`enqueue_outbox`, `mark_outbox_done`)는 동작이 그대로다.
- `sync_mailbox` 만 크기 검사와 저장에 `MAILBOX_CREDENTIAL` 을 넘긴다. 400KB 상한·행 검증은 그대로.
- 키 검사를 재귀 함수로 새로 만들지 않은 이유: `json.dumps` 결과에서 이스케이프되지 않은 `"...":` 는 실제 dict 키뿐이다(문자열 값 속 따옴표는 `\"` 가 됨). 그래서 직렬화본에 키 패턴을 돌리는 것만으로 중첩 깊이와 무관하게 키 이름만 잡는다.
- `scripts/pc_office_server.py` 는 건드리지 않음.

```diff
-CREDENTIAL = re.compile(
+_KEY_OR_SECRET = (
     r'(?i)"(?:(?:access|refresh|auth|api|bridge|office|id|client|private)[_-]?)?'
     r'(?:token|secret|password|api[_-]?key|authorization|cookie)"\s*:'
-    r'|\bbearer\s+\S+|\b(?:token|secret|password|api[_-]?key)\s*=\s*\S+|\bsk-[\w.-]{16,}'
+    r'|\bsk-[\w.-]{16,}'
 )
+MAILBOX_CREDENTIAL = re.compile(_KEY_OR_SECRET)
+CREDENTIAL = re.compile(
+    _KEY_OR_SECRET + r'|\bbearer\s+\S+|\b(?:token|secret|password|api[_-]?key)\s*=\s*\S+')

-def _encode(value, error: str) -> bytes:
+def _encode(value, error: str, pattern: re.Pattern = CREDENTIAL) -> bytes:
-        if CREDENTIAL.search(text):
+        if pattern.search(text):

-    def write(self, name, value):
-        raw = _encode(value, "storage_failed")
+    def write(self, name, value, pattern: re.Pattern = CREDENTIAL):
+        raw = _encode(value, "storage_failed", pattern)

-    if len(_encode(rows, "bad_rows")) > 400 * 1024:
+    if len(_encode(rows, "bad_rows", MAILBOX_CREDENTIAL)) > 400 * 1024:
-        store.write("mailbox.json", {"rows": rows, "syncedAt": now})
+        store.write("mailbox.json", {"rows": rows, "syncedAt": now}, MAILBOX_CREDENTIAL)
```

## 테스트 (`scripts/test_office_talk.py`, +15)

- `test_mailbox_prose_mentioning_credentials_words_is_stored` — 실패하던 문장(`…Bearer fetch→blob 경로로 가야 한다`)과 `Token = …, password=없음` 행이 sync 되고 `get_mailbox` 로 그대로 읽힘.
- `test_mailbox_still_rejects_credential_keys_and_secret_values` — `author.apiKey`, `Authorization`, 리스트 안 `refresh_token` 키, 본문 `sk-`+24자 → 전부 `bad_rows`, 파일 미생성. 아웃박스 `text="Bearer fetch 경로"` 는 여전히 `bad_message`.
- 기존 `test_no_credentials_in_files_responses_or_logs` 무수정 통과.

## 실행 출력

```
$ python -B -m unittest discover -s scripts -p "test_office_talk.py" -v
... (26개 전부 ok)
test_mailbox_prose_mentioning_credentials_words_is_stored ... ok
test_mailbox_still_rejects_credential_keys_and_secret_values ... ok
test_no_credentials_in_files_responses_or_logs ... ok
Ran 26 tests in 11.300s
OK

$ python -B scripts/test_office_routes.py      → Ran 6 tests  OK
$ python -B scripts/test_office_hardening.py   → Ran 16 tests OK
$ python -B scripts/test_office_ui_build.py    → Ran 4 tests  OK

$ git status --short
 M scripts/office_talk.py
 M scripts/test_office_talk.py
(pycache 0건)
```

## 미확인 · 남은 것

- **실서버 미검증**: 8765 재시작 금지라 실행 중인 서버는 옛 코드다. 실제 75행 재전송 `200` 확인은 서버가 새 코드로 다시 뜬 뒤 해야 한다. 실제 75행 원본도 이 작업 트리에 없어 지시서에 인용된 문장으로만 재현했다(mailbox:157·214 의 실제 본문은 못 봄).
- **남는 오탐 가능성**: 우체통 본문에 `sk-` + 16자 이상 문자열이 들어오면(예: 누가 키 예시를 붙여넣음) 여전히 배치 전체가 `bad_rows`. 지시서가 비밀값 형태 거절 유지를 허용해 의도적으로 남겼다. 한 행 때문에 전체가 막히는 구조 자체(행 단위 건너뛰기)는 범위 밖이라 손대지 않았다.
- `_work/COLLAB_LOG.md` 한 줄 추가는 write_scope 밖이라 하지 않았다 — 코디네이터가 추가 필요.
- 커밋하지 않았다(지시 없음). push 없음.
