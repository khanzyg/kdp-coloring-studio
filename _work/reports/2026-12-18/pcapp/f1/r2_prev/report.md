# 교차검수 2(제미나이) — S1 서버 API 독립 재검증 보고서

2026-12-18 KST · 검수자: 제미나이(Gemini 4 Neon, 높음) · 대상: S1 서버 API(작성자 코덱스) · **최종 판정: `fail` (차단 2건, 비차단 4건)**

- **검수 범위 고지**: S2(PC UI)는 제미나이 본인 작성물이므로 코드 검수 대상에서 제외하고 S2 소스 파일·CSS 를 열지 않았다. 지시된 회귀·안전 검증 명령(`build_office_ui.py --check`, `test_office_ui_build.py`, `test_office_panel_layout.py`, `node --check scripts/office_ui/js/chef-view.js`)만 실행해 결과를 기록했다.
- **산출물 미수정 및 제약 준수**: 작업 트리 내 산출물 코드는 수정하지 않았으며, 모든 파이썬 실행에 `python -B` 와 `PYTHONDONTWRITEBYTECODE=1` 을 적용했다. 운영 8765·8770 포트, `data/`, dotfiles, 토큰 파일에는 일절 접근하지 않았다.

---

## 1. 판정 요약

| ID | 등급 | 위치 | 요약 |
| --- | --- | --- | --- |
| S1-B1 | **차단** | `scripts/office_talk.py:143-150` | `mark_outbox_done` 가 완료 항목을 `outbox.json` 에 **2벌씩 중복 저장** → 500건 멱등 보존 한도가 **250건으로 반감**되고 300건 완료 후 기존 키 재전송 시 중복 적재됨 |
| S1-B2 | **차단** | `scripts/test_office_routes.py:43-45` | 기존 회귀 테스트 `test_office_routes.py` 6개 중 1개 **실패(`EXIT=1`)** — `office_routes.py:90-94` 의 새 그룹 `"talk"` 미반영 |
| S1-N1 | 비차단 | `scripts/office_talk.py:59-61,84,117,132,143` | 깨진 JSON 문법은 507 처리되나, 외형 타입만 맞는 손상 파일(`{}`, `[{}]`)은 `KeyError` 로 HTTP 500 반환 (응답 본문 비밀/경로 노출은 없음) |
| S1-N2 | 비차단 | `scripts/office_talk.py:91-92` | `sync_mailbox` 가 `row["id"]`·`row["source"]` 의 `None`·비문자열(`123`, `[]`)을 허용 |
| S1-N3 | 비차단 | `scripts/pc_office_server.py:243-247` | `JSON_ONLY_PATHS` 에 신규 talk POST 3개 경로 미포함(기본 `X-Office-Client` + Origin 으로 로컬 CSRF 는 차단되나 심층 방어 권고) |
| S1-N4 | 비차단 | `scripts/pc_office_server.py:344` | `test_office_hardening.py` 는 `EXIT=0` 이나 기존 `write_private_text` Windows `WinError 5` stderr 트레이스백 존재(S1 `TalkStore` 와 무관) |

---

## 2. 차단 결함 상세 및 재현 근거

### [S1-B1] `mark_outbox_done` 완료 항목 2중 저장 버그 (`scripts/office_talk.py:143-150`)

`scripts/office_talk.py:143-150`:
```python
143:         queued = [item for item in items if item["status"] == "queued"]
144:         for index, item in enumerate(queued):
145:             if item[field] == body[field]:
146:                 queued.pop(index)
147:                 item.update(status="delivered", delivered_at=datetime.now(KST).isoformat())
148:                 # 완료 순서로 보관해야 늦게 전송된 오래된 요청도 재전송을 막을 수 있다.
149:                 delivered = [row for row in items if row["status"] == "delivered"]
150:                 store.write("outbox.json", queued + delivered[-499:] + [item])
```

- **원인**: `queued` 의 원소 `item` 은 `items` 리스트 내 동일한 `dict` 객체 참조다. 146행 `queued.pop(index)` 는 `queued` 에서만 빼므로 `items` 에 `item` 이 남아 있다. 147행에서 `item.update(status="delivered", ...)` 로 상태를 먼저 변경한 뒤 149행에서 `items` 를 필터링하므로 `delivered` 에 `item` 이 이미 들어가고, 150행에서 `+ [item]` 을 한 번 더 붙여 **매 완료마다 동일 항목이 2벌씩 저장**된다.
- **기존 테스트가 놓친 이유**: `scripts/test_office_talk.py:136-142` (`test_retention_by_delivery_order_preserves_queue`)는 `items = [item, other] + old(500건)` 형태로 `item` 을 0번에 두고 완료시켰기 때문에 `len(delivered) == 501` 이 되어 `delivered[-499:]` 가 `[item, old[0]]` 을 동시에 잘라내 우연히 통과했다.
- **독립 실행 재현 원문**:
```text
=== 3. CRITICAL CHECK: mark_outbox_done duplication bug ===
After 1 mark_outbox_done: len(outbox.json)=2 ids=['tout_7fee888dae73', 'tout_7fee888dae73']
After 2 mark_outbox_done: len(outbox.json)=4 ids=['tout_7fee888dae73', 'tout_7fee888dae73', 'tout_ef6851f2eea5', 'tout_ef6851f2eea5']
After 300 deliveries: len(outbox.json)=500, unique_keys=250 (expected 300!)
Replay k0 after only 300 deliveries: status=queued (expected delivered, got queued!)
```
- **영향**: `t1/report.md:42` 에 명시된 "완료 이력 최근 500개 보관" 계약이 실제로는 250개만 보존되며, `outbox.json` 파일 크기가 2배로 불어나고 251~500번째 이내의 재시도 요청이 멱등 차단되지 않고 중복 전송된다.
- **수정 방향**: 149행 `delivered` 수집을 147행 `item.update(...)` 이전으로 옮기거나 `row is not item` 조건을 추가한다.

### [S1-B2] 기존 경로표 회귀 테스트 실패 (`scripts/test_office_routes.py:45`)

- **실행 원문**:
```text
=== test_office_routes ===
test_every_handler_exists (__main__.RouteTableTests.test_every_handler_exists) ... ok
test_groups_cover_all (__main__.RouteTableTests.test_groups_cover_all) ... FAIL
test_method_mismatch_is_not_found (__main__.RouteTableTests.test_method_mismatch_is_not_found) ... ok
test_overlapping_cancel_keeps_old_slice (__main__.RouteTableTests.test_overlapping_cancel_keeps_old_slice) ... ok
test_param_routes (__main__.RouteTableTests.test_param_routes) ... ok
test_public_routes_any_method (__main__.RouteTableTests.test_public_routes_any_method) ... ok

======================================================================
FAIL: test_groups_cover_all (__main__.RouteTableTests.test_groups_cover_all)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "C:\Users\YongMin\Desktop\kdp-coloring-studio\_work\chef\jobs\job_55e2c514ff79\worktrees\shared\scripts\test_office_routes.py", line 45, in test_groups_cover_all
    self.assertEqual(set(groups), {"system", "ui", "jobs", "projects", "inbox", "settings", "chef"})
AssertionError: Items in the first set but not the second:
'talk'

----------------------------------------------------------------------
Ran 6 tests in 0.001s

FAILED (failures=1)
EXIT=1
```

---

## 3. 서버 독립 검증 결과 상세

### 3-1. 라우트 5개 `office_routes.resolve` · 메서드 · 권한 매트릭스

`scripts/office_routes.py:90-94`, `scripts/pc_office_server.py:3392-3436, 3574-3610, 3797-3883`, `scripts/office_callers.py:125-142` 대조 및 임시 브리지(`127.0.0.1:0`) 실측:

```text
=== 1. office_routes.resolve & method/auth matrix ===
RESOLVE GET /api/talk/mailbox -> handler=route_talk_mailbox group=talk public=False with_query=False args=[] role=None
  WRONG_METHOD POST /api/talk/mailbox -> None
RESOLVE POST /api/talk/mailbox/sync -> handler=route_talk_mailbox_sync group=talk public=False with_query=False args=[] role=exec
  WRONG_METHOD GET /api/talk/mailbox/sync -> None
RESOLVE GET /api/talk/outbox -> handler=route_talk_outbox group=talk public=False with_query=False args=[] role=None
  WRONG_METHOD POST /api/talk/outbox -> route_talk_outbox_post
RESOLVE POST /api/talk/outbox -> handler=route_talk_outbox_post group=talk public=False with_query=False args=[] role=exec
  WRONG_METHOD GET /api/talk/outbox -> route_talk_outbox
RESOLVE POST /api/talk/outbox/done -> handler=route_talk_outbox_done group=talk public=False with_query=False args=[] role=exec
  WRONG_METHOD GET /api/talk/outbox/done -> None

AUTH remote_no_auth    : GET /mailbox=401 | POST /mailbox/sync=401 | GET /outbox=401 | POST /outbox=401 | POST /outbox/done=401
AUTH local_no_header   : GET /mailbox=200 | POST /mailbox/sync=403 | GET /outbox=200 | POST /outbox=403 | POST /outbox/done=403
AUTH local_with_header : GET /mailbox=200 | POST /mailbox/sync=200 | GET /outbox=200 | POST /outbox=200 | POST /outbox/done=404
AUTH ext_read          : GET /mailbox=200 | POST /mailbox/sync=403 | GET /outbox=200 | POST /outbox=403 | POST /outbox/done=403
AUTH ext_council       : GET /mailbox=200 | POST /mailbox/sync=403 | GET /outbox=200 | POST /outbox=403 | POST /outbox/done=403
AUTH ext_exec          : GET /mailbox=200 | POST /mailbox/sync=200 | GET /outbox=200 | POST /outbox=200 | POST /outbox/done=404
AUTH legacy_mungchi    : GET /mailbox=200 | POST /mailbox/sync=200 | GET /outbox=200 | POST /outbox=200 | POST /outbox/done=404
WRONG_METHOD POST /api/talk/mailbox: status=404 body={"ok": false, "error": "not_found", "detail": "그런 주소는 없습니다."}
WRONG_METHOD GET /api/talk/mailbox/sync: status=404 body={"ok": false, "error": "not_found", "detail": "그런 주소는 없습니다."}
WRONG_METHOD GET /api/talk/outbox/done: status=404 body={"ok": false, "error": "not_found", "detail": "그런 주소는 없습니다."}
```

- 5개 경로 모두 `public=False`, `with_query=False`, `exact` 매칭. `DELETE` 메서드는 5개 모두 `None`.
- 원격 무인증 요청은 5개 모두 `401`. 로컬 POST 에서 `X-Office-Client` 헤더 누락 시 3건 모두 `403`. 외부 AI `read`/`council` 등급은 POST 3건 모두 `403`(`office_callers.required_role` 의 POST 기본 `exec` 정책 적용).

### 3-2. `sync_mailbox` · `enqueue_outbox` · `mark_outbox_done` 경계값 실측 (`tempfile`)

```text
=== 2. Boundary values in tempfile ===
ERR  outbox text 0 chars: TalkError(bad_message, status=400)
ERR  outbox text whitespace only: TalkError(bad_message, status=400)
OK   outbox text 8000 chars: {"ok": true, "item": {"id": "tout_1b52846eab07", "idempotency_key": "k8000", "target": "mailbox", "text": "aaa...
OK   outbox text 8000 + outer spaces: {"ok": true, "item": {"id": "tout_49dcad2de166", "idempotency_key": "k8000s", "target": "mailbox", "text": "aaa...
ERR  outbox text 8001 chars: TalkError(bad_message, status=400)
OK   outbox key 120 chars: {"ok": true, "item": {"id": "tout_baf6c7a372a0", "idempotency_key": "kkk...
ERR  outbox key 121 chars: TalkError(bad_message, status=400)
ERR  outbox key None: TalkError(bad_message, status=400)
ERR  outbox text None: TalkError(bad_message, status=400)
ERR  outbox body None: TalkError(bad_target, status=400)
ERR  outbox body list: TalkError(bad_target, status=400)
ERR  outbox key int(123): TalkError(bad_message, status=400)
ERR  outbox text int(123): TalkError(bad_message, status=400)
ERR  outbox text bool(True): TalkError(bad_message, status=400)
ERR  outbox reply_to int: TalkError(bad_message, status=400)
ERR  outbox origin_uid list: TalkError(bad_message, status=400)
OK   outbox unknown field: {"ok": true, "item": {"id": "tout_55e052e1cfbb", "idempotency_key": "k_unk", "target": "mailbox", "text": "hello", "reply_to": null, "origin...
OK   outbox dup same payload: {"ok": true, "item": {"id": "tout_55e052e1cfbb", "idempotency_key": "k_unk", "target": "mailbox", "text": "hello", "reply_to": null, "origin...
ERR  outbox dup diff text: TalkError(idempotency_conflict, status=409)
ERR  outbox dup diff reply_to: TalkError(idempotency_conflict, status=409)
ERR  sync None: TalkError(bad_rows, status=400)
ERR  sync non-list str: TalkError(bad_rows, status=400)
OK   sync empty list: {"ok": true, "count": 0, "syncedAt": 1797561708.4853346}
OK   sync text 0 chars: {"ok": true, "count": 1, "syncedAt": 1797561708.489141}
OK   sync text 4000 chars: {"ok": true, "count": 1, "syncedAt": 1797561708.494025}
ERR  sync text 4001 chars: TalkError(bad_rows, status=400)
OK   sync id=None source=None: {"ok": true, "count": 1, "syncedAt": 1797561708.4979029}
OK   sync id=123 source=[]: {"ok": true, "count": 1, "syncedAt": 1797561708.5011106}
OK   sync unknown field in row: {"ok": true, "count": 1, "syncedAt": 1797561708.5046034}
  exact byte lengths: 409600 vs 409601
OK   sync 409600 bytes exact: {"ok": true, "count": 102, "syncedAt": 1797561708.549637}
ERR  sync 409601 bytes over: TalkError(bad_rows, status=400)
ERR  done None: TalkError(bad_message, status=400)
ERR  done non-dict: TalkError(bad_message, status=400)
ERR  done empty dict: TalkError(bad_message, status=400)
ERR  done both id and key: TalkError(bad_message, status=400)
ERR  done key 121 chars: TalkError(bad_message, status=400)
ERR  done id None: TalkError(bad_message, status=400)
ERR  done id int: TalkError(bad_message, status=400)
OK   done unknown field + valid key: {"ok": true, "item": {"id": "tout_55e052e1cfbb", "idempotency_key": "k_unk", "target": "mailbox", "text": "hello", "reply_to": null, "origin...
```

### 3-3. 깨진 JSON · 동시 호출 · 500 오류 비밀값 미노출 확인

```text
=== 4. Broken JSON / Corrupt Disk File Handling ===
ERR  get_mailbox broken json: TalkError(storage_failed, 507)
ERR  get_mailbox wrong type list: TalkError(storage_failed, 507)
BOOM get_mailbox missing keys {}: KeyError: 'rows'
ERR  list_outbox broken json: TalkError(storage_failed, 507)
ERR  list_outbox wrong type dict: TalkError(storage_failed, 507)
BOOM list_outbox missing status key: KeyError: 'status'
BOOM enqueue_outbox missing key in existing: KeyError: 'idempotency_key'
BOOM mark_outbox_done missing status in existing: KeyError: 'status'

=== 5. Concurrency test (2 & 4 threads mixed ops) ===
2-thread mixed: errors=[] files=['mailbox.json', 'outbox.json'] mb_rows=1 ob_total=46 queued=14 delivered_entries=32 unique_delivered=16

MALFORMED broken_json: status=400 body={"ok": false, "error": "bad_json", "detail": "본문이 올바른 JSON 이 아닙니다."}
MALFORMED json_array_body: status=400 body={"ok": false, "error": "bad_json", "detail": "JSON 객체를 보내 주세요."}
MALFORMED empty_body: status=400 body={"ok": false, "error": "empty_body", "detail": "본문을 보내 주세요."}
500_GET  status=500 body={"ok": false, "error": "server_error", "detail": "서버 내부 오류가 났습니다. 콘솔 로그를 확인하세요."}
500_POST status=500 body={"ok": false, "error": "server_error", "detail": "서버 내부 오류가 났습니다. 콘솔 로그를 확인하세요."}
500_RESPONSE_LEAK_CHECK: CLEAN (no path/token/secret in HTTP 500 body)
CORRUPT_MAILBOX_EMPTY_DICT: status=500 body={"ok": false, "error": "server_error", "detail": "서버 내부 오류가 났습니다. 콘솔 로그를 확인하세요."}
CORRUPT_MAILBOX_BROKEN_JSON: status=507 body={"ok": false, "error": "storage_failed"}
```

- 동시 호출(스레드 2개 혼합 15회 반복): 예외 0건, JSON 파싱 정상, 잔여 `.tmp` 파일 0건. 단 16건 완료 결과 `delivered_entries=32, unique_delivered=16` 으로 **S1-B1 중복 저장 버그가 동시성 시험에서도 동일하게 재현**됨.
- HTTP 500 강제 예외 시 `scripts/pc_office_server.py:3431-3435` 가 고정 메시지(`server_error`)만 반환해 경로·토큰·비밀 문자열 노출 0건 확인.

---

## 4. 회귀 및 안전 검증 실행 원문

| 명령 | 결과 | 종료 코드 |
| --- | --- | --- |
| `python -B scripts/build_office_ui.py --check` | `[같음] 조각 조립 결과가 pc_office_ui.html 과 같습니다.` | `0` |
| `python -B -m unittest discover -s scripts -p "test_office_talk.py" -v` | `Ran 19 tests in 0.758s · OK` | `0` |
| `python -B scripts/test_office_routes.py -v` | `Ran 6 tests in 0.001s · FAILED (failures=1)` (**S1-B2**) | `1` |
| `python -B scripts/test_office_hardening.py -v` | `Ran 16 tests in 0.165s · OK` (기존 `write_private_text` WinError 5 stderr 출력 포함) | `0` |
| `python -B scripts/test_office_ui_build.py -v` | `Ran 4 tests in 0.106s · OK` | `0` |
| `python -B scripts/test_office_panel_layout.py -v` | `Ran 5 tests in 0.011s · OK` | `0` |
| `node --check scripts/office_ui/js/chef-view.js` | 구문 오류 없음 | `0` |

### 작업 트리 및 잔여물 점검

```text
 M scripts/office_routes.py
 M scripts/office_ui/index.html
 M scripts/office_ui/parts/stages/open-kitchen.html
 M scripts/office_ui/parts/topbar.html
 M scripts/office_ui/styles/themes/open-kitchen.css
 M scripts/pc_office_server.py
 M scripts/pc_office_ui.html
?? _work/reports/2026-12-18/pcapp/
?? scripts/office_talk.py
?? scripts/office_ui/js/chef-view.js
?? scripts/test_office_talk.py
```

- `__pycache__` · `*.pyc`: **0건**
- `Test-Path _work/office_talk`: **`False`** (실측 중 작업 트리 내부에 파일 미생성)
- **미확인 항목**: 운영 8765·8770 실기동 연동, 뭉치 실제 동기화 및 Google Sheets 전달, Electron 실렌더링, S2 코드 품질(본인 작성물이라 r1 클로드 검수 담당).
