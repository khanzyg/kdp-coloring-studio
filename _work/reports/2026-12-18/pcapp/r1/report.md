# R1 최종 검수 보고서(제미나이) — S1 서버 API 수정 재검증

- 검수일: 2026-12-18 KST
- 검수자: 제미나이 (`gemini-4-neon`, 높음) — S1 작성자 코덱스·수정자 클로드와 분리된 독립 검수자
- 대상: **S1 서버 API 최종본** (`scripts/office_talk.py`, `scripts/office_routes.py`, `scripts/pc_office_server.py` talk 라우트·246행, `scripts/test_office_talk.py`, `scripts/test_office_routes.py`, `_work/reports/2026-12-18/pcapp/f1/report.md`)
- 이전 판정: `_work/reports/2026-12-18/pcapp/f1/r2_prev/review.json` (`fail` — 차단 2건 S1-B1·S1-B2, 비차단 4건 S1-N1~N4)
- **최종 판정: `pass` (차단 0건, 비차단 2건)**
- 범위·안전 준수: S2 PC UI 는 본인 작성물이므로 검수 제외(회귀 명령만 실행). 산출물 코드 미수정, `python -B` + `PYTHONDONTWRITEBYTECODE=1` 만 사용, 8765·8770·`data/`·dotfiles·토큰 파일 무접촉, 코덱스 미호출.

---

## 1. 이전 지적 항목 재검증 결과

| ID | 이전 등급 | 대상 위치 | 재검증 판정 | 핵심 실측 근거 |
| --- | --- | --- | --- | --- |
| **S1-B1** | 차단 | `scripts/office_talk.py:163-167` | **해소 확인** | `delivered` 수집이 `item.update` 앞으로 이동. 1·2·300·500·501건 완료 시 `outbox.json` 길이=고유 키 수 일치, 300건 후 `k0` 재전송 `status=delivered`·`queued=0` 유지, 2스레드 동시 50건 완료 `len=50/unique=50` |
| **S1-B2** | 차단 | `scripts/test_office_routes.py:45` | **해소 확인** | 기대 그룹 집합에 `"talk"` 반영. `test_office_routes.py -v` **6/6 OK (`EXIT=0`)** |
| **S1-N1** | 비차단 | `scripts/office_talk.py:81-98` | **반영 확인** | `_load_outbox` 필수 6키·`get_mailbox` `rows`/`syncedAt` 검증 추가. 임시 HTTP 브리지에서 손상 파일 8종 전 경로 **507 `storage_failed`** 반환·원본 바이트 유지 |
| **S1-N2** | 비차단 | `scripts/office_talk.py:106-107` | **반영 확인** | `id`·`source` 비어 있지 않은 `str` 검증. `None/123/[]/{}/""/"   "/True` 각 7종 모두 **400 `bad_rows`** 거절 |
| **S1-N3** | 비차단 | `scripts/pc_office_server.py:246` | **반영·실측 확인** | `JSON_ONLY_PATHS` 에 talk POST 3경로 추가(1줄 변경). 임시 HTTP 브리지에서 로컬 `X-Office-Client` + `text/plain` 3건 모두 **415 `unsupported_media_type`**, 헤더 없음 **403**, 로컬 JSON **200/200/404**, Bearer+`text/plain` **200/200/404**(외부 호환 유지) 실측 |
| **S1-N4** | 비차단 | `scripts/pc_office_server.py:344` | 유지(비차단) | 기존 `write_private_text` Windows `WinError 5` stderr(베이스라인 이슈, `test_office_hardening.py` 16/16 OK, S1 `TalkStore` 와 무관) |

---

## 2. 독립 재현·경계값 실측 결과 (`tempfile`, `python -B`)

### 2-1. S1-B1 완료 중복·보존 한도·멱등 재현

```json
{
  "after_1": {"len": 1, "unique_keys": 1, "statuses": ["delivered"]},
  "after_2": {"len": 2, "unique_keys": 2, "statuses": ["delivered"]},
  "after_300": {"len": 300, "unique_keys": 300, "statuses": ["delivered"]},
  "replay_k0_after_300": {"status": "delivered", "queued_count": 0, "outbox_len": 300},
  "after_500": {"len": 500, "unique_keys": 500, "has_k0": true},
  "after_501": {
    "len": 500,
    "unique_keys": 500,
    "has_k0": false,
    "has_k1": true,
    "has_k500": true,
    "replay_k1_status": "delivered"
  }
}
```

- 2스레드 혼합 동시성(`sync`/`get`/`enqueue`/`list`/`done`, 총 50건 완료): `errors=[]`, `files=["mailbox.json", "outbox.json"]`, `outbox_len=50`, `unique_keys=50`, `queued_remaining=0`.

### 2-2. 경계값 및 S1-N2 실측

| 항목 | 입력 | 결과 |
| --- | --- | --- |
| `enqueue_outbox.text` | `""` / `"  \t\n "` / 8000자 / 8001자 | `400:bad_message` / `400:bad_message` / `OK` / `400:bad_message` |
| `enqueue_outbox.idempotency_key` | 120자 / 121자 | `OK` / `400:bad_message` |
| `sync_mailbox.rows` 건수 | 200행 / 201행 | `OK` / `400:bad_rows` |
| `sync_mailbox.row.text` | 4000자 / 4001자 | `OK` / `400:bad_rows` |
| `sync_mailbox` UTF-8 크기 | `409600`B / `409601`B | `OK` / `400:bad_rows` |
| `sync_mailbox` `id`·`source` (S1-N2) | `None`, `123`, `[]`, `{}`, `""`, `"   "`, `True` | 14건 전부 `400:bad_rows` |

### 2-3. 임시 HTTP 브리지(`127.0.0.1:0`) S1-N1(507)·S1-N3(415)·비밀값 미노출 실측

- **S1-N3 (f1 에서 미실측이었던 415 응답 직접 확인)**:
  - `/api/talk/mailbox/sync`: `local+text/plain`=`415 unsupported_media_type`, `local_no_header`=`403`, `local+json`=`200`, `bearer+text/plain`=`200`
  - `/api/talk/outbox`: `local+text/plain`=`415 unsupported_media_type`, `local_no_header`=`403`, `local+json`=`200`, `bearer+text/plain`=`200`
  - `/api/talk/outbox/done`: `local+text/plain`=`415 unsupported_media_type`, `local_no_header`=`403`, `local+json`=`404`, `bearer+text/plain`=`404`
- **S1-N1**:
  - `mailbox.json` (`{}`, `{"rows":1,"syncedAt":0}`, `{"rows":[]}`, `{broken`) → `GET /api/talk/mailbox` 4건 모두 `507 {"ok": false, "error": "storage_failed"}` (원본 바이트 유지)
  - `outbox.json` (`[{}]`, `[1]`, `[{"status":"queued"}]`, `[broken`) → `GET /api/talk/outbox`, `POST /api/talk/outbox`, `POST /api/talk/outbox/done` 12건 모두 `507 {"ok": false, "error": "storage_failed"}` (원본 바이트 유지)
- **비밀값 노출**: 응답 본문·stderr 로그 모두 인증 토큰 0건 노출(`logs_secret_leak=false`).
- **`scripts/pc_office_server.py` 변경 범위**: `git diff` 기준 `+40 -1` (import 1줄, `JSON_ONLY_PATHS` 246행 1줄, `self.talk` 1줄, `_handle_talk`·`route_talk_*` 37줄). talk 외 변경 없음. `MAX_BODY_BYTES=1_000_000`(148행)으로 400KB `sync_mailbox` 본문과 충돌 없음.

---

## 3. 회귀 및 안전 점검

| 명령 | 결과 | 종료 코드 |
| --- | --- | --- |
| `python -B -m unittest discover -s scripts -p "test_office_talk.py" -v` | `Ran 24 tests in 14.279s · OK` | `0` |
| `python -B scripts/test_office_routes.py -v` | `Ran 6 tests in 0.001s · OK` | `0` |
| `python -B scripts/test_office_hardening.py -v` | `Ran 16 tests in 0.193s · OK` (기존 S1-N4 WinError 5 stderr 포함) | `0` |
| `python -B scripts/test_office_ui_build.py -v` | `Ran 4 tests in 0.714s · OK` | `0` |
| `python -B scripts/test_office_panel_layout.py -v` | `Ran 5 tests in 0.010s · OK` | `0` |
| `python -B scripts/build_office_ui.py --check` | `[같음] 조각 조립 결과가 pc_office_ui.html 과 같습니다.` | `0` |
| `node --check scripts/office_ui/js/chef-view.js` | 구문 오류 없음 | `0` |

- `__pycache__`: **0건**, `*.pyc`: **0건**
- `_work/office_talk` 존재 여부: **`False`**
- 산출물 코드 변경: **없음** (`_work/reports/2026-12-18/pcapp/r1/` 외 무접촉)

## 4. 미확인 항목 (비차단)

- 운영 8765·8770 실서버 기동 후 연동·뭉치 실동기화·Google Sheets 전송은 재시작 금지 제약으로 미확인. 배포·재시작 시점에 실서버 스모크 점검을 권고한다.
- S2 PC UI 코드 검수는 본인 작성물이라 제외(별도 r2 클로드 검수 대상).
