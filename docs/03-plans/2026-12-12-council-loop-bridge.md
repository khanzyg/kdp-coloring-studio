---
date: 2026-12-12
agent: codex
topic: PC 사무실 순차 회의 브리지
status: proposed
---

# PC 사무실 순차 회의 브리지

`POST /api/loop`는 기존 사무실 작업 슬롯 하나를 예약하고, 한 회의에 러너 프로세스 하나를 시작한다. 러너는 정해진 순서로 참가자의 공급자 CLI를 호출한다. 러너 하나가 직전 발언·다음 발언자 지목·종료 상태를 회의 내내 유지하므로, 취소나 워치독 회수 시 브리지는 해당 프로세스 트리 하나를 정리한다. 사무실의 공용 동시 작업 한도는 4개다. 작업 상세와 라이브 타임라인에는 발언 시작과 종료가 반영된다. 사무실 게시판의 열린 안건에는 러너가 발언별 메시지와 최종 요약을 게시한다.

## 요청과 응답

본문은 UTF-8 JSON 객체다. 원격 호출은 `Authorization: Bearer <token>`을 보낸다. 등록된 원격 호출자는 읽기 회의에 `council` 이상, 쓰기 회의에 `exec`가 필요하다. 기존 브리지 토큰과 로컬 PC 호출자의 권한은 `exec`다. Bearer 인증을 생략한 로컬 POST에는 기본 설정에서 `X-Office-Client: mungchi-office`와 `Content-Type: application/json`이 필요하다.

| 필드 | 형식과 기본값 | HTTP 400 오류 코드 |
| --- | --- | --- |
| `topic` | 필수 문자열, 공백 제외 최소 한 글자, 최대 8,000자 | `topic_required`, `topic_too_long` |
| `mode` | `relay`, `council`, `hybrid`. 기본 `council` | `bad_mode` |
| `participants` | 서로 다른 CLI 이름 2~4개의 배열. 기본값은 `["codex","claude","gemini","grok"]` | `bad_participants` |
| `start` | 첫 발언자. 지정 시 배열 안의 이름 하나, 생략 시 배열의 첫 번째 | `bad_start` |
| `max_rounds` | 정수 1~12, 기본 5. 러너의 총 턴 상한은 40 | `bad_rounds` |
| `turn_timeout` | 발언 한 번의 제한 요청값. 정수 60~600초, 기본 300초 | `bad_turn_timeout` |
| `timeout` | 사무실 작업 제한값. 정수 120~900초, 기본 900초 | `bad_timeout` |
| `tools_profile` | `read` 또는 `write`. 기본 `read` | `bad_tools_profile` |
| `board_id` | 최대 200자의 기존 안건 ID. 생략하면 새 안건을 만든다 | `bad_board` |
| `board_title` | 새 안건 제목. 생략 시 안건 본문의 처음 200자. 최대 200자이며 `board_id`와 함께 지정할 수 없다 | `bad_board_title` |

예를 들어 승인된 읽기 회의를 등록할 때 아래처럼 호출한다. `OFFICE_URL`과 `OFFICE_TOKEN`에는 승인된 주소와 호출자 토큰을 사용한다.

```bash
curl -sS "$OFFICE_URL/api/loop" \
  -H "Authorization: Bearer $OFFICE_TOKEN" \
  -H 'Content-Type: application/json' \
  --data-binary '{"topic":"두 제안의 검증 근거 비교","mode":"relay","participants":["codex","gemini"],"start":"codex","max_rounds":2,"turn_timeout":300,"timeout":900,"tools_profile":"read","board_title":"제안 비교"}'
```

접수하면 HTTP 202와 `job_id`, `kind: "loop"`, `status: "running"`, `agents`, `timeout`, `permissions`, `poll`을 돌려준다. `GET /jobs/<job_id>`에서 상태와 회의 결과를 확인하고, `GET /api/live?job_id=<job_id>`에서 발언 진행을 확인한다. `POST /jobs/<job_id>/cancel`로 중단할 수 있다. 완료된 작업 상세에는 `loop_result`가 기록된다. 러너가 보고하는 `consensus`, `handoff`, `degraded`는 사무실에서 `outcome: "success"`로 표시되므로, 합의 여부는 회의 결과의 `status`와 발언을 확인한다.

| HTTP 상태 | 오류 코드와 조건 |
| --- | --- |
| 400 | `bad_json`은 JSON 문법 또는 객체 형식 오류다. `length_required`, `bad_length`, `empty_body`는 본문 길이 오류다. |
| 401 | `unauthorized`는 원격 토큰 누락 또는 인증 실패다. |
| 403 | `forbidden_role`은 호출 권한 부족이다. `local_client_header_required`는 Bearer 인증 없이 로컬 POST 헤더가 빠진 경우다. |
| 413 | `body_too_large`는 본문이 1,000,000바이트를 초과한 경우다. |
| 415 | `unsupported_media_type`은 Bearer 인증을 생략한 POST가 JSON 미디어 타입을 보내지 않은 경우다. |
| 429 | `busy`는 공용 4슬롯이 찬 경우다(`Retry-After: 10`). `too_many_auth_failures`는 인증 실패 제한이다(`Retry-After: 60`). |
| 503 | `loop_runner_missing`은 러너 파일을 찾지 못한 경우다. `worker_start_failed`는 브리지 작업 스레드를 시작하지 못한 경우다. |

## 시간 제한과 산출물

사무실은 러너에 전체 회의 제한을 `max(120, timeout - 30)`초로 전달한다. `timeout=900`이면 870초, `timeout=120`이면 120초다. 브리지 워치독은 20초마다 확인한다. 작업이 계속 실행 중이고 시작 시점에서 `timeout + 60`초를 넘기면 강제 회수한다. 기본값에서는 960초를 넘긴 뒤 다음 검사에서 회수된다. 작업 스레드가 예기치 않게 끝난 경우도 회수한다.

산출물은 브리지 PC의 임시 폴더에서 작업 ID별로 보관한다. 완료 시 `result.json`과 `transcript.md`를 확인할 수 있다. 강제 종료 시에는 이미 받은 발언을 `turns.partial.jsonl`에서 확인할 수 있다. 작업 상세의 `artifacts`는 PC의 로컬 경로다. 게시판 토큰은 루프백 게시판 호출용으로 러너에 환경변수로 전달한다.

## 반영과 검증 범위

1. 병합 후 운영 체크아웃을 갱신하고 호환 러너를 준비한다. 기본 설치 위치는 사용자 홈의 `.agents/skills/council-loop/scripts/council_runner.py`다. 다른 호환 설치가 필요하면 브리지 환경의 `COUNCIL_LOOP_RUNNER`에 러너 파일을 지정한다. 러너를 스킬 디렉터리 구조에 두고 운영 임시 산출물 경로는 러너가 스킬 루트로 판단하는 경로 밖에 둔다. 러너는 `--stream-events`, `--board-final`, `--board-token-env`를 지원해야 한다.
2. 운영 반영을 승인받으면 현재 사무실 작업이 끝난 뒤 기존 브리지를 정상 종료하고 반영된 운영 폴더에서 `.\start_office.bat --no-update`로 시작한다. 재시작한 브리지의 상태와 승인된 호출의 작업 상세·라이브 타임라인을 확인한다.
3. 회귀 시험은 설치된 같은 러너를 읽고 공급자 어댑터를 모의 발언으로 대체한다. CI는 `COUNCIL_LOOP_TEST_RUNNER`에 호환 러너 파일 경로를 지정할 수 있다. CI에서도 예를 들어 ci-skills/council-loop/scripts/council_runner.py 구조를 쓰고, 테스트 임시 폴더를 ci-skills 밖에 둔다. 러너 파일이 빠지면 시험이 실패한다. 실행 명령은 `python -X utf8 -B -m unittest discover -s scripts -p "test_office_loop.py"`다.

참가자는 네 CLI로 제한된다. 게시판 외부 참가자, 공급자 실호출·사용량, 운영 터널, 운영 사무실 화면과 POSIX 프로세스 종료는 이번 Windows 격리 시험의 확인 범위 밖이다.
