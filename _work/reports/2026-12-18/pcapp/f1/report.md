# F1 보고서 — 앞 job 승계 + S1 차단 결함 수정

- 담당: 클로드 (`claude-fable-5-2`), 2026-12-18 KST
- 읽은 스킬: 없음(별도 스킬 본문을 열지 않고 지시서 절차대로 진행). 세션 기본 규칙 ponytail(최소 변경)만 적용.
- 판정: **S1-B1·S1-B2 수정 완료, S1-N1·N2·N3 반영 완료, 전 테스트 통과.** 최종 검수(S1 제미나이·S2 클로드)는 이 작업 범위 밖이라 아직 받지 않음.
- 화면 연결: 이번 작업은 서버·테스트만 바꿨다. 화면(S2)은 앞 job 산출물을 바이트 그대로 승계했고 새로 바꾼 화면은 없다. 스크린샷 없음.

## 1. 승계 대조

- 원본: `_work/chef/jobs/job_55e2c514ff79/worktrees/shared` (HEAD `adebbc2`, 이 작업 트리와 같은 커밋)
- 앞 job `git status --short --untracked-files=all` 의 14개 파일 전부 복사, **SHA-256 14/14 일치**.
- `r2/` 2개는 `f1/r2_prev/` 로만 복사했다. 이 트리의 `r2/`·`r1/` 은 만들지 않았다.
- 복사 직후 `python -B scripts/build_office_ui.py --check` → `[같음] 조각 조립 결과가 pc_office_ui.html 과 같습니다.` (조립 명령은 돌리지 않음)

| SHA-256 (복사 직후, 원본과 일치) | 파일 |
| --- | --- |
| `5d8db66b67cc6460cf430a6065d7317cf8fe2d0fb664fa10a588e7fe01563acf` | `scripts/office_routes.py` |
| `3737d7453e83deba3b8983022edb337e2d41497e440978e778dcf1530bfeff8d` | `scripts/office_ui/index.html` |
| `941ff076c607cf07e3bf2b6bf73b66ccb31ab08098a6dafdf027cd33b7bc8062` | `scripts/office_ui/parts/stages/open-kitchen.html` |
| `8b1aae47c88a250050e5361acf1904a1389815ffb8e2858692aff27d32df9cec` | `scripts/office_ui/parts/topbar.html` |
| `edb53fd2446ee721ac1d1469fe0281fab8e8c489de86006fc004c4f250e1440e` | `scripts/office_ui/styles/themes/open-kitchen.css` |
| `1668960ce306fcb1585ab7a2970e337680d7ab3395863b61fc543d8a68597860` | `scripts/pc_office_server.py` (이후 S1-N3 로 1줄 수정) |
| `47dcb60c6df3ddf75e4fe5fb5666e5688014e142e3066286915642e07b8209e6` | `scripts/pc_office_ui.html` |
| `3c48bb91d524ae860193dcc0ae7c5f659da2033f13c9dc1bc6ada7e7a0afa44a` | `scripts/office_talk.py` (이후 수정) |
| `f64e8f30acab82e0f2714f2aa74fb5b184900a87b2132ceeccd8e1834c9b1e70` | `scripts/office_ui/js/chef-view.js` |
| `698e7ba329ee55473760e0ea4498410e9a9904af8d36132758abdcfed7220ad2` | `scripts/test_office_talk.py` (이후 테스트 추가) |
| `916c194981c91b40a7ee27215b61002042969236442e5f21e70426d2f8f2cd1d` | `_work/reports/2026-12-18/pcapp/t1/report.md` |
| `f7a2520c8bbe95c66d947ca6d7167e621064af4a1ced7b948db5e2855d0aa822` | `_work/reports/2026-12-18/pcapp/t2/report.md` |
| `86a5f1276617ceda784cba24b2656f350264594f1c154b6b47ab340a4f3d5721` | `f1/r2_prev/report.md` (원본 `r2/report.md`) |
| `85931b321f62ebe2c49445019675b6b2fd7c31c79ef212e57703eaa286501b15` | `f1/r2_prev/review.json` (원본 `r2/review.json`) |

## 2. 수정 내용

수정 전에 새 테스트를 먼저 넣어 실패를 확인했다(수정 전 24개 중 실패 3·오류 1, 보존 한도 테스트는 단독 실행으로 실패 확인).

### S1-B1 (차단) — 완료 항목 2벌 저장 · `scripts/office_talk.py` `mark_outbox_done`

원인: `queued` 가 `items` 와 같은 dict 를 가리켜서, 상태를 `delivered` 로 바꾼 뒤 모은 `delivered` 목록에 그 항목이 이미 들어 있었고 `+ [item]` 으로 한 번 더 붙었다.
수정: `delivered` 수집을 `item.update(...)` **앞**으로 옮겼다(2줄 순서 교체).

```diff
                 queued.pop(index)
-                item.update(status="delivered", delivered_at=datetime.now(KST).isoformat())
-                # 완료 순서로 보관해야 늦게 전송된 오래된 요청도 재전송을 막을 수 있다.
+                # item 은 items 와 같은 dict 라서 상태를 바꾸기 전에 모아야 2벌 저장되지 않는다.
                 delivered = [row for row in items if row["status"] == "delivered"]
+                # 완료 순서로 보관해야 늦게 전송된 오래된 요청도 재전송을 막을 수 있다.
+                item.update(status="delivered", delivered_at=datetime.now(KST).isoformat())
                 store.write("outbox.json", queued + delivered[-499:] + [item])
```

회귀 테스트(`scripts/test_office_talk.py`):
- `test_done_stores_each_item_once` — 완료 1·2·300건 뒤 `outbox.json` 길이와 고유 키 수가 각각 1·2·300 인지, 300건 뒤 `k1` 을 다시 넣으면 기존 delivered 항목이 그대로 돌아오고 대기열은 비어 있으며 파일 길이가 300 그대로인지 확인. 수정 전 `AssertionError: 2 != 1`.
- `test_retention_keeps_500_unique_delivered` — delivered 499건 뒤에 완료하면 중복 없이 정확히 500건. 수정 전 실패.
- 기존 `test_retention_by_delivery_order_preserves_queue` — 저장 결과의 `id` 고유 수 = 길이 단언 추가.

### S1-B2 (차단) — `scripts/test_office_routes.py:45`

기대 그룹 집합에 `"talk"` 추가. 단언은 그대로 두었다.

```diff
-        self.assertEqual(set(groups), {"system", "ui", "jobs", "projects", "inbox", "settings", "chef"})
+        self.assertEqual(set(groups), {"system", "ui", "jobs", "projects", "inbox", "settings", "chef", "talk"})
```

### S1-N1 — 타입만 맞는 손상 파일 → 507 `storage_failed`

- `_load_outbox()` 추가: 항목이 dict 가 아니거나 `id·idempotency_key·status·text·reply_to·origin_uid` 중 하나라도 없으면 `storage_failed`. `enqueue_outbox`·`list_outbox`·`mark_outbox_done` 세 곳이 이 함수로 읽는다.
- `get_mailbox`: `rows` 가 list 가 아니거나 `syncedAt` 이 없으면 `storage_failed`.
- 테스트 `test_shape_corrupt_files_are_storage_failed`: `mailbox.json` = `{}` / `{"rows": 1, ...}` / `{"rows": []}`, `outbox.json` = `[{}]` / `[1]` / `[{"status":"queued"}]` 에서 네 함수 모두 507, 그리고 손상 파일을 덮어쓰지 않음을 확인. 수정 전 `KeyError: 'rows'`.

### S1-N2 — `sync_mailbox` 의 `id`·`source` 검증

존재 여부 검사 → 비어 있지 않은 str 검사(공백만 있는 값도 거절). 테스트 `test_row_id_and_source_must_be_nonempty_str`: `None`, `123`, `[]`, `""`, `"  "` 모두 `bad_rows`. 수정 전 `TalkError not raised`.

### S1-N3 — `scripts/pc_office_server.py` `JSON_ONLY_PATHS` (246행, 1줄)

```diff
-    "/api/callers",
+    "/api/callers", "/api/talk/mailbox/sync", "/api/talk/outbox", "/api/talk/outbox/done",
```

이 파일은 이 1줄 외에 건드리지 않았다(앞 job diff 와 비교해 차이가 이 1줄뿐임을 확인). 테스트 `test_talk_posts_are_json_only`.
PC 화면 쪽 JS 에는 `/api/talk` 를 부르는 코드가 아직 없어(`scripts/office_ui/js` 검색 0건) 이 변경으로 막히는 기존 호출은 없다.

## 3. 검증 출력 (모두 `python -B`)

```
$ python -B -m unittest discover -s scripts -p "test_office_talk.py" -v
test_auth_and_existing_board (test_office_talk.BridgeTests.test_auth_and_existing_board) ... ok
test_http_concurrent_retries_share_store (test_office_talk.BridgeTests.test_http_concurrent_retries_share_store) ... ok
test_http_roundtrip_and_errors (test_office_talk.BridgeTests.test_http_roundtrip_and_errors) ... ok
test_no_credentials_in_files_responses_or_logs (test_office_talk.BridgeTests.test_no_credentials_in_files_responses_or_logs) ... ok
test_bad_target (test_office_talk.StoreTests.test_bad_target) ... ok
test_concurrent_duplicate_and_unique_keys (test_office_talk.StoreTests.test_concurrent_duplicate_and_unique_keys) ... ok
test_directory_priority_and_lazy_creation (test_office_talk.StoreTests.test_directory_priority_and_lazy_creation) ... ok
test_done_by_id_or_key_and_replay (test_office_talk.StoreTests.test_done_by_id_or_key_and_replay) ... ok
test_done_stores_each_item_once (test_office_talk.StoreTests.test_done_stores_each_item_once) ... ok
test_duplicate_and_conflict (test_office_talk.StoreTests.test_duplicate_and_conflict) ... ok
test_enqueue_fifo_and_limit (test_office_talk.StoreTests.test_enqueue_fifo_and_limit) ... ok
test_failed_replace_preserves_original_and_cleans_temp (test_office_talk.StoreTests.test_failed_replace_preserves_original_and_cleans_temp) ... ok
test_invalid_rows (test_office_talk.StoreTests.test_invalid_rows) ... ok
test_mailbox_roundtrip_and_refresh (test_office_talk.StoreTests.test_mailbox_roundtrip_and_refresh) ... ok
test_message_bounds (test_office_talk.StoreTests.test_message_bounds) ... ok
test_restart (test_office_talk.StoreTests.test_restart) ... ok
test_retention_by_delivery_order_preserves_queue (test_office_talk.StoreTests.test_retention_by_delivery_order_preserves_queue) ... ok
test_retention_keeps_500_unique_delivered (test_office_talk.StoreTests.test_retention_keeps_500_unique_delivered) ... ok
test_routes_and_extension (test_office_talk.StoreTests.test_routes_and_extension) ... ok
test_row_count_limit (test_office_talk.StoreTests.test_row_count_limit) ... ok
test_row_id_and_source_must_be_nonempty_str (test_office_talk.StoreTests.test_row_id_and_source_must_be_nonempty_str) ... ok
test_shape_corrupt_files_are_storage_failed (test_office_talk.StoreTests.test_shape_corrupt_files_are_storage_failed) ... ok
test_talk_posts_are_json_only (test_office_talk.StoreTests.test_talk_posts_are_json_only) ... ok
test_utf8_bytes_limit (test_office_talk.StoreTests.test_utf8_bytes_limit) ... ok
Ran 24 tests in 11.083s
OK

$ python -B scripts/test_office_routes.py -v
test_every_handler_exists ... ok
test_groups_cover_all ... ok
test_method_mismatch_is_not_found ... ok
test_overlapping_cancel_keeps_old_slice ... ok
test_param_routes ... ok
test_public_routes_any_method ... ok
Ran 6 tests in 0.000s
OK

$ python -B scripts/test_office_hardening.py      → Ran 16 tests in 0.168s / OK
$ python -B scripts/test_office_ui_build.py       → Ran 4 tests in 0.129s / OK
$ python -B scripts/test_office_panel_layout.py   → Ran 5 tests in 0.011s / OK
$ python -B scripts/build_office_ui.py --check    → [같음] 조각 조립 결과가 pc_office_ui.html 과 같습니다.
$ node --check scripts/office_ui/js/chef-view.js  → 종료 코드 0
$ git status --short --untracked-files=all --ignored | grep -ci "pycache\|\.pyc"  → 0
```

수정 전 실패 확인(새 테스트만 넣은 상태):

```
ERROR: test_shape_corrupt_files_are_storage_failed   KeyError: 'rows'
FAIL: test_done_stores_each_item_once                 AssertionError: 2 != 1
FAIL: test_row_id_and_source_must_be_nonempty_str     AssertionError: TalkError not raised
FAIL: test_talk_posts_are_json_only
Ran 24 tests / FAILED (failures=3, errors=1)
FAIL: test_retention_keeps_500_unique_delivered (단독 실행)
```

## 4. 미확인·남은 것

- **실서버 미확인**: 8765·8770 은 재시작 금지라 건드리지 않았다. 지금 돌고 있는 서버에는 이 수정이 반영되지 않았다.
- **415 응답 미실측**: `Content-Type` 이 JSON 이 아닌 talk POST 가 실제로 415 로 막히는지 요청을 보내 확인하지 않았다. 세 경로가 `JSON_ONLY_PATHS` 집합에 들어 있는지만 단언했다.
- **이미 2벌로 저장된 파일 정리 없음**: 고치기 전 코드로 만들어진 `outbox.json` 이 어딘가 있다면 중복이 남는다. 이 기능은 아직 배포 전이고 이 트리에 `_work/office_talk` 가 없어서 정리 코드는 넣지 않았다.
- **S1-N4**(기존 `write_private_text` 동시 쓰기의 WinError 5 stderr)는 지시 범위 밖이라 손대지 않았다.
- 커밋·푸시 하지 않음. 코덱스 호출 없음. 임시 파일·백업 없음.
- `_work/COLLAB_LOG.md` 한 줄 추가는 쓰기 범위 밖이라 하지 못했다 — 코디네이터가 추가해야 한다.

## 5. 다음 행동

1. S1 최종 검수(제미나이): `scripts/office_talk.py`, `scripts/test_office_talk.py`, `scripts/test_office_routes.py`, `scripts/pc_office_server.py` 246행.
2. S2 최종 검수(클로드): 승계한 화면 파일(변경 없음, 위 SHA-256 기준) — 결과는 새 `r2/` 에.
3. 검수 통과 후 서버 재시작 시점에 실서버에서 talk POST 3종의 415·507 응답 확인.
