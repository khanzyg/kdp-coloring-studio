읽은 스킬은 astra-playbook, verification-before-completion, debugging-and-error-recovery, fp-check입니다. 요청 모델은 코덱스 지피티 6.3 아스트라입니다. 실제 세부 모델과 추론 강도는 미확인입니다.

# PC 통합 톡방 S1 서버 검증 보고서

2026-12-18 KST · 기준 `adebbc2` · 코덱스 단독 작업 · **서버 구현 및 임시 HTTP 검증 통과, 기존 회귀 검사 1건 실패, 화면 미연결**

## 판정과 인계

- [확인] 새 테스트 19개 통과. 임시 브리지에서 같은 키로 12회 요청한 결과 대기 항목이 1건이었다. 응답·로그·파일 2개에서 시험 인증값과 별도 표식이 검출되지 않았다.
- [실패] `scripts/test_office_routes.py:43-45`는 기존 7개 그룹만 허용한다. 새 그룹 `talk`를 더한 실제 집합과 달라 6개 중 1개 실패했다. 허용된 쓰기 범위 밖이어서 기존 테스트를 수정하지 않았다. 승인 후 45행 기대 집합에 `"talk"`를 추가하고 재검사해야 한다. 새 테스트는 8개 그룹과 5개 경로를 모두 확인했다.
- [주의] 하드닝 16개는 종료 코드 0이다. 최종 실행 중 기존 `write_private_text`의 `os.replace`에서 `WinError 5` 5건이 발생했다. `scripts/test_office_hardening.py:66-82`는 작업 스레드를 기다린 뒤 마지막 JSON만 확인한다. 스레드 예외는 unittest 실패로 집계되지 않는다.
- [대조] `git show adebbc2:<경로>`로 원본 경로표·서버·하드닝 테스트를 메모리에서 로드하고 같은 동시 쓰기 시험만 실행했다. `threading.excepthook` 집계가 `{('PermissionError', 5): 5}`였다. 기존 함수(`scripts/pc_office_server.py:326-351`)는 수정하지 않았다. S1은 별도 잠금과 파일 쓰기를 사용한다.
- [미확인] 운영 8765·8770, Electron 화면과 스크린샷, 뭉치의 실제 동기화와 Google Sheets 전달은 검증하지 않았다. 운영 서버 조작, 커밋, 병합, 푸시, 패키지 설치는 하지 않았다. 쓰기 범위에 따라 별도 공용 장부와 기억 저장소는 변경하지 않았다.

## 변경 파일과 검증 근거

| 파일 및 줄 | 내용 |
| --- | --- |
| `scripts/office_talk.py:25-79` | 표준 라이브러리 저장소. 요청별 읽기·수정·저장을 한 인스턴스의 잠금으로 보호한다. 같은 디렉터리에 고유 임시 파일을 쓰고 fsync 및 닫기 후 os.replace로 교체한다. |
| `scripts/office_talk.py:81-152` | 캐시 전체 교체, 메시지 검증, 키 중복 방지, 대기순 조회, 완료순 보존 |
| `scripts/office_routes.py:90-94` | 기존 순서 뒤에 비공개 exact 경로 5개를 추가했다. 쿼리 인자는 없다. |
| `scripts/pc_office_server.py:131,2498,3574-3609` | 서버마다 저장소 한 개를 만들고 5개 핸들러에서 공유한다. POST는 기존 JSON 읽기를 사용한다. |
| `scripts/test_office_talk.py:36-169,171-251` | 임시 폴더 단위 시험 및 127.0.0.1 임의 포트 HTTP 통합 시험. 기존 보드 확장 경로도 HTTP로 확인했다. |
| `_work/reports/2026-12-18/pcapp/t1/report.md` | 이 인계 보고서와 실행 결과 |

## API

모든 성공은 HTTP 200과 `ok:true`, TalkError는 `{"ok":false,"error":"코드"}`를 반환한다. 디스크 오류는 507 `storage_failed`로 처리한다. 인증·권한·잘못된 JSON 등 공통 오류는 기존 브리지 규칙을 따른다.

| 메서드 | 경로 | 요청 | 성공 응답 필드 | 업무 오류 |
| --- | --- | --- | --- | --- |
| GET | /api/talk/mailbox | 없음 | rows, syncedAt, source=cache | 없음 |
| POST | /api/talk/mailbox/sync | {rows} | count, syncedAt | 400 bad_rows |
| GET | /api/talk/outbox | 없음 | items, 대기순 최대 100개 | 없음 |
| POST | /api/talk/outbox | target=mailbox, text, idempotency_key, 선택 reply_to·origin_uid | item | 400 bad_target·bad_message, 409 idempotency_conflict |
| POST | /api/talk/outbox/done | id 또는 idempotency_key 중 하나 | item, status=delivered 및 delivered_at 포함 | 400 bad_message, 404 not_found 및 완료 재호출 |

- `scripts/pc_office_server.py:3392-3438,3797,3850,3908`의 공통 인증과 역할 검사를 사용한다. 원격 무인증 요청은 5개 경로 모두 401이었다. 기존 로컬 화면의 인증 예외는 유지한다. 보드 확장 라우팅과 셰프 경로는 변경하지 않았다.
- 기본 저장 위치는 `_work/office_talk/`이다. 명시적 data_dir, MUNCHI_TALK_DIR, 기본 위치 순으로 선택한다. 첫 저장 전에는 파일을 만들지 않는다. 한 서버 프로세스에서 공유하는 잠금이다.
- `mailbox.json`은 최초 빈 배열과 시각 0을 반환한다. 동기화 시 id·source를 포함한 최대 200행, text 최대 4,000자, 공백 없는 UTF-8 JSON 배열 기준 409,600바이트로 제한한다. 시각은 epoch 초다. 폰 행의 colorToken 등 일반 필드는 유지한다.
- `outbox.json`은 양끝 공백 제거 후 1~8,000자, 키는 `[A-Za-z0-9_.:-]{1,120}`, 선택 필드는 null 또는 최대 160자다. 클라이언트는 clientMessageId 값을 idempotency_key로 보낸다. 폰 참조 위치는 `ai-office-mini/talkroom.js:383-384`와 `ai-office-mini/app.py:4026-4100`이다.
- 같은 키의 text·reply_to·origin_uid가 일치하면 보관 중인 항목을 그대로 반환한다. 완료 시각과 생성 시각은 한국 표준시 ISO 형식이다. 완료 이력은 최근 500개만 보관해 더 오래된 키의 중복 방지는 보장하지 않는다.
- 시험용 인증값 및 알려진 인증 필드·표현을 검사한다. 임의의 자유 문장 속 모든 비밀을 식별하는 기능은 검증하지 않았다. 실인증 자료는 사용하지 않았다.

## 작업 트리 검사

`git diff --check` 진단 0건. `git status --short`에서 `__pycache__` 및 `*.pyc` 0건. `Test-Path _work/office_talk` 결과는 False였다.

```text
 M scripts/office_routes.py
 M scripts/pc_office_server.py
?? _work/reports/2026-12-18/pcapp/
?? scripts/office_talk.py
?? scripts/test_office_talk.py
```

## 실행 출력

자식 프로세스에도 `PYTHONDONTWRITEBYTECODE=1`을 적용했다. 아래는 마지막 실행의 표준 출력과 오류 출력이다. 스레드 출력 순서는 실행마다 달라질 수 있다.

### `python -B -m unittest discover -s scripts -p "test_office_talk.py" -v` · 종료 코드 0

```text
test_auth_and_existing_board (test_office_talk.BridgeTests.test_auth_and_existing_board) ... ok
test_http_concurrent_retries_share_store (test_office_talk.BridgeTests.test_http_concurrent_retries_share_store) ... ok
test_http_roundtrip_and_errors (test_office_talk.BridgeTests.test_http_roundtrip_and_errors) ... ok
test_no_credentials_in_files_responses_or_logs (test_office_talk.BridgeTests.test_no_credentials_in_files_responses_or_logs) ... ok
test_bad_target (test_office_talk.StoreTests.test_bad_target) ... ok
test_concurrent_duplicate_and_unique_keys (test_office_talk.StoreTests.test_concurrent_duplicate_and_unique_keys) ... ok
test_directory_priority_and_lazy_creation (test_office_talk.StoreTests.test_directory_priority_and_lazy_creation) ... ok
test_done_by_id_or_key_and_replay (test_office_talk.StoreTests.test_done_by_id_or_key_and_replay) ... ok
test_duplicate_and_conflict (test_office_talk.StoreTests.test_duplicate_and_conflict) ... ok
test_enqueue_fifo_and_limit (test_office_talk.StoreTests.test_enqueue_fifo_and_limit) ... ok
test_failed_replace_preserves_original_and_cleans_temp (test_office_talk.StoreTests.test_failed_replace_preserves_original_and_cleans_temp) ... ok
test_invalid_rows (test_office_talk.StoreTests.test_invalid_rows) ... ok
test_mailbox_roundtrip_and_refresh (test_office_talk.StoreTests.test_mailbox_roundtrip_and_refresh) ... ok
test_message_bounds (test_office_talk.StoreTests.test_message_bounds) ... ok
test_restart (test_office_talk.StoreTests.test_restart) ... ok
test_retention_by_delivery_order_preserves_queue (test_office_talk.StoreTests.test_retention_by_delivery_order_preserves_queue) ... ok
test_routes_and_extension (test_office_talk.StoreTests.test_routes_and_extension) ... ok
test_row_count_limit (test_office_talk.StoreTests.test_row_count_limit) ... ok
test_utf8_bytes_limit (test_office_talk.StoreTests.test_utf8_bytes_limit) ... ok

----------------------------------------------------------------------
Ran 19 tests in 0.946s

OK
```

### `python -B scripts/test_office_routes.py` · 종료 코드 1

```text
.F....
======================================================================
FAIL: test_groups_cover_all (__main__.RouteTableTests.test_groups_cover_all)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "C:\Users\YongMin\Desktop\kdp-coloring-studio\_work\chef\jobs\job_55e2c514ff79\worktrees\shared\scripts\test_office_routes.py", line 45, in test_groups_cover_all
    self.assertEqual(set(groups), {"system", "ui", "jobs", "projects", "inbox", "settings", "chef"})
AssertionError: Items in the first set but not the second:
'talk'

----------------------------------------------------------------------
Ran 6 tests in 0.002s

FAILED (failures=1)
```

### `python -B scripts/test_office_hardening.py` · 종료 코드 0

```text
Exception in thread Thread-6 (writer):
Traceback (most recent call last):
  File "C:\Users\YongMin\AppData\Local\Programs\Python\Python312\Lib\threading.py", line 1075, in _bootstrap_inner
Exception in thread Thread-8 (writer):
Exception in thread Thread-2 (writer)Traceback (most recent call last):
:
Traceback (most recent call last):
  File "C:\Users\YongMin\AppData\Local\Programs\Python\Python312\Lib\threading.py", line 1075, in _bootstrap_inner
  File "C:\Users\YongMin\AppData\Local\Programs\Python\Python312\Lib\threading.py", line 1075, in _bootstrap_inner
Exception in thread Thread-7 (writer):
Traceback (most recent call last):
  File "C:\Users\YongMin\AppData\Local\Programs\Python\Python312\Lib\threading.py", line 1075, in _bootstrap_inner
    self.run()Exception in thread Thread-1 (writer):
Traceback (most recent call last):
  File "C:\Users\YongMin\AppData\Local\Programs\Python\Python312\Lib\threading.py", line 1075, in _bootstrap_inner

  File "C:\Users\YongMin\AppData\Local\Programs\Python\Python312\Lib\threading.py", line 1012, in run
    self.run()    
self.run()  File "C:\Users\YongMin\AppData\Local\Programs\Python\Python312\Lib\threading.py", line 1012, in run

  File "C:\Users\YongMin\AppData\Local\Programs\Python\Python312\Lib\threading.py", line 1012, in run
            self._target(*self._args, **self._kwargs)self.run()self.run()


  File "C:\Users\YongMin\AppData\Local\Programs\Python\Python312\Lib\threading.py", line 1012, in run
      File "C:\Users\YongMin\Desktop\kdp-coloring-studio\_work\chef\jobs\job_55e2c514ff79\worktrees\shared\scripts\test_office_hardening.py", line 72, in writer
self._target(*self._args, **self._kwargs)
  File "C:\Users\YongMin\Desktop\kdp-coloring-studio\_work\chef\jobs\job_55e2c514ff79\worktrees\shared\scripts\test_office_hardening.py", line 72, in writer
  File "C:\Users\YongMin\AppData\Local\Programs\Python\Python312\Lib\threading.py", line 1012, in run
        pc_office_server.write_private_text(target, text)
  File "C:\Users\YongMin\Desktop\kdp-coloring-studio\_work\chef\jobs\job_55e2c514ff79\worktrees\shared\scripts\pc_office_server.py", line 344, in write_private_text
    pc_office_server.write_private_text(target, text)self._target(*self._args, **self._kwargs)
  File "C:\Users\YongMin\Desktop\kdp-coloring-studio\_work\chef\jobs\job_55e2c514ff79\worktrees\shared\scripts\test_office_hardening.py", line 72, in writer

      File "C:\Users\YongMin\Desktop\kdp-coloring-studio\_work\chef\jobs\job_55e2c514ff79\worktrees\shared\scripts\pc_office_server.py", line 344, in write_private_text
self._target(*self._args, **self._kwargs)
  File "C:\Users\YongMin\Desktop\kdp-coloring-studio\_work\chef\jobs\job_55e2c514ff79\worktrees\shared\scripts\test_office_hardening.py", line 72, in writer
    self._target(*self._args, **self._kwargs)
  File "C:\Users\YongMin\Desktop\kdp-coloring-studio\_work\chef\jobs\job_55e2c514ff79\worktrees\shared\scripts\test_office_hardening.py", line 72, in writer
    os.replace(tmp, path)
PermissionError: [WinError 5] 액세스가 거부되었습니다: 'C:\\Users\\YongMin\\AppData\\Local\\Temp\\mungchi-atomic-tsx3x48n\\state.json.j0wa70lz.tmp' -> 'C:\\Users\\YongMin\\AppData\\Local\\Temp\\mungchi-atomic-tsx3x48n\\state.json'
    os.replace(tmp, path)    
pc_office_server.write_private_text(target, text)PermissionError
  File "C:\Users\YongMin\Desktop\kdp-coloring-studio\_work\chef\jobs\job_55e2c514ff79\worktrees\shared\scripts\pc_office_server.py", line 344, in write_private_text
: [WinError 5] 액세스가 거부되었습니다: 'C:\\Users\\YongMin\\AppData\\Local\\Temp\\mungchi-atomic-tsx3x48n\\state.json.zkubbbre.tmp' -> 'C:\\Users\\YongMin\\AppData\\Local\\Temp\\mungchi-atomic-tsx3x48n\\state.json'
    pc_office_server.write_private_text(target, text)    pc_office_server.write_private_text(target, text)

  File "C:\Users\YongMin\Desktop\kdp-coloring-studio\_work\chef\jobs\job_55e2c514ff79\worktrees\shared\scripts\pc_office_server.py", line 344, in write_private_text
      File "C:\Users\YongMin\Desktop\kdp-coloring-studio\_work\chef\jobs\job_55e2c514ff79\worktrees\shared\scripts\pc_office_server.py", line 344, in write_private_text
os.replace(tmp, path)
PermissionError: [WinError 5] 액세스가 거부되었습니다: 'C:\\Users\\YongMin\\AppData\\Local\\Temp\\mungchi-atomic-tsx3x48n\\state.json.u8hzh4i1.tmp' -> 'C:\\Users\\YongMin\\AppData\\Local\\Temp\\mungchi-atomic-tsx3x48n\\state.json'
    os.replace(tmp, path)
PermissionError: [WinError 5] 액세스가 거부되었습니다: 'C:\\Users\\YongMin\\AppData\\Local\\Temp\\mungchi-atomic-tsx3x48n\\state.json.s_jgc7nd.tmp' -> 'C:\\Users\\YongMin\\AppData\\Local\\Temp\\mungchi-atomic-tsx3x48n\\state.json'
    os.replace(tmp, path)
PermissionError: [WinError 5] 액세스가 거부되었습니다: 'C:\\Users\\YongMin\\AppData\\Local\\Temp\\mungchi-atomic-tsx3x48n\\state.json.50ohsmda.tmp' -> 'C:\\Users\\YongMin\\AppData\\Local\\Temp\\mungchi-atomic-tsx3x48n\\state.json'
....[11:30:25] job_0d28f9cb5f92 중단 · 0.0s
[stop] 실행 중이던 작업 1건 취소 · 자식 CLI 정리 완료
.[11:30:25] job_9a1094f679c0 중단 · 0.0s
...........
----------------------------------------------------------------------
Ran 16 tests in 0.255s

OK
```
