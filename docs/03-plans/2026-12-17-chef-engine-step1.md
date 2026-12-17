# 총괄셰프 STEP 1 · 브리지 연동과 운영

2026-12-17 KST · [확인] 엔진과 HTTP 계약을 다룬다. 화면 연결, 실제 AI의 작업 품질, 외부 공개와 운영 서버 반영은 별도 검증 대상이다.

## 구조

```text
PC·폰 클라이언트 → 브리지 인증·등급 검사 → /api/chef → api
                       ├─ 조회·구독 → events → talkroom
                       ├─ 작업 → engine → dag · approvals · store
                       │             └─ watchdog ↔ executor → worktree에서 CLI 실행
                       └─ 프로젝트 목록 → projects
```

| 모듈 | 책임 |
| --- | --- |
| `scripts/office_routes.py` | 셰프 경로를 인증이 필요한 GET·POST로 등록한다. |
| `scripts/pc_office_server.py` | 시작 시 앱을 만들고 본문을 검사하며 서버 종료 때 앱을 닫는다. |
| `scripts/chef/__init__.py` | 공통 오류와 시도 식별자를 정의한다. |
| `api.py` | HTTP 입력을 검사하고 JSON 응답과 SSE 재접속을 처리한다. |
| `config.py` | 기본값과 저장소별 설정을 병합하고 유효성을 확인한다. |
| `dag.py` | 선행 과제, 순환, 산출물과 쓰기 범위 충돌을 검사하고 명세 해시를 만든다. |
| `approvals.py` | 최초 결정, 만료, 재전송 및 승인 정책을 관리한다. |
| `engine.py` | 실행 순서, 대기열, 초대 기한, 재시도와 부팅 복원을 조율한다. |
| `events.py` | 순번이 있는 기록을 파일에 덧붙이고 구독자에게 전달한다. |
| `store.py` | 작업·계획·시도·체크포인트를 저장하고 복원한다. |
| `executor.py` | 지정한 CLI를 실행하고 취소 신호, 출력 및 종료 결과를 처리한다. |
| `watchdog.py` | 무진척 시간과 시도 상한을 판정하고 인계 자료를 만든다. |
| `worktree.py` | 작업별 공유 Git 트리와 `chef/{job_id}` 브랜치를 재사용하고 시도 전후의 변경 파일을 비교한다. |
| `projects.py` | 허용한 루트 아래 프로젝트를 조회하고 설명을 캐시한다. |
| `talkroom.py` | 이벤트를 대화로 구성하고 지시와 미디어 정보를 등록한다. |
| `redact.py` | 기록·응답에 포함되는 민감한 값을 가린다. |

## HTTP 계약 17개

모든 경로 앞에 `/api/chef`를 붙인다. 로컬에서도 `Authorization: Bearer <token>`이 필요하다. 기존 외부 호출자 등급 검사를 유지한다.
GET에는 본문을 보내지 않는다. POST는 `Content-Type: application/json`, 단일 `Content-Length`와 1~65,536바이트 UTF-8 JSON 객체를 보낸다. 청크 전송은 지원하지 않는다.
표에서 `?`는 선택 항목이고 `{id}`는 작업 ID다. 성공 JSON은 HTTP 200과 `ok=true`를 포함한다. 조회 한도는 1~1,000이다.

| 방식 | 경로 | 쿼리 또는 본문 | 성공 결과 |
| --- | --- | --- | --- |
| GET | `/health` | 없음 | `enabled, boot_id, restored.{jobs,queue}, subscribers, queue`. 상태 폴더 잠금 경합 시 `enabled=false, reason=instance_locked` |
| GET | `/state` | `job_id` | `job, tasks, approvals, queue, phone_ai, media, unreviewed` |
| GET | `/jobs` | `limit?` 기본 50 | `jobs` |
| GET | `/events` | `job_id?, after?, limit?` 기본 1,000 | `events, last_event_id` |
| GET | `/stream` | `job_id?, last_event_id?` 또는 `Last-Event-ID` 헤더 우선 | SSE 스냅샷과 후속 이벤트 |
| GET | `/talk` | `job_id, after?, agent?, kind?, status?, errors?, limit?` 기본 200 | `messages` |
| GET | `/talk/threads` | `limit?` 기본 50 | `threads` 최근 활동순 |
| GET | `/media` | `job_id` | `items` 등록순 |
| GET | `/projects` | `refresh?` | `projects` 최근 커밋순 |
| POST | `/jobs` | `title, goal, phone_ai, project_id?, idempotency_key?, auto_approve?, auto_approve_steps?` | `job`에 실제 위임 여부와 단계 목록을 포함한다. |
| POST | `/jobs/{id}/plan` | 버전 1 명세 객체 | `plan.{tasks,order}, approval`은 명세 승인 결과다. 후속 행동의 승인 대기는 `/state`에서 확인한다. |
| POST | `/jobs/{id}/approve` | `approval_id?, idempotency_key?` (과제 행동 승인은 `approval_id` 필수) | `approval_id, status, replayed` 등 |
| POST | `/jobs/{id}/reject` | 승인과 같은 필드 및 `reason?` | `approval_id, status, replayed` 등 |
| POST | `/jobs/{id}/stop` | `reason?` | `job` |
| POST | `/jobs/{id}/resume` | 빈 객체 | `job`, 재개할 수 없는 상태는 HTTP 400 `bad_state` |
| POST | `/jobs/{id}/phone-ai` | `{"joined":true}` 또는 `decision`에 `wait`나 `start_without` | `phone_ai` |
| POST | `/talk` | `job_id, text, mentions?, idempotency_key?` | `intent, target, event_id` 등 |
| POST | `/media` | `job_id, path, kind, caption?` | `media` |

- `title`과 `goal` 중 하나를 생략하면 다른 값을 쓴다. `phone_ai` 기본값은 `none`이다. `project_id`를 생략하면 현재 실행 저장소를 쓴다. 명시하는 경우 현재 저장소 폴더 이름만 허용하며 다른 값에는 HTTP 400 `unsupported_project`를 반환한다.
- 명세에 `version=1, goal, chef.{primary,backups}, acceptance, tasks`를 담는다. 과제별로 `task_id, title, assignee.{agent,model}, input.{spec,refs}, depends_on, write_scope, outputs, done_criteria, timeout_s, max_attempts, phone_ai`가 필요하다. 선택 항목 `phase`는 `work`가 기본이며 `assemble`, `review`도 허용한다. 선택 항목 `action_type`은 `local_write`가 기본이며 `read`, `draft`, `publish`, `send`, `payment`, `delete`, `account_change`, `external_share`, `paid_ai`도 허용한다. 미지원 값에는 HTTP 400 `bad_action_type`을 반환한다.
- 승인·거절과 작업 생성 시 위임은 아래 승인 기준을 따른다. 서버는 인증한 호출자를 기준으로 결정자와 채널을 기록한다. 본문의 `caller_kind, caller_id, actor, channel`은 무시한다. 최초 결정이 유효하며 같은 결정과 같은 키를 재전송하면 `replayed=true`다. 거절의 `reason`은 승인 기록에 저장하지 않는다.
- 오류 형식은 `{"ok":false,"code":"bad_request","message":"…"}`다. 입력 400, 인증 401, 권한 403, 대상 없음 404, 결정 충돌·만료 409, 대기열 포화 429, 내부 오류 500, 비활성·초기화 실패 503(`chef_disabled`)을 구분한다.

## 이벤트와 상태 전이

기록은 `event_id, sequence, boot_id, job_id, task_id, attempt_id, actor, model, event_type, server_time, payload`로 구성된다. `payload`는 가림 처리 뒤 4,096바이트까지 허용한다.

| 이벤트 타입 | 의미와 확인할 값 |
| --- | --- |
| `snapshot` | SSE 첫 프레임. 전체 작업 목록 또는 선택한 작업의 현재 상태다. |
| `job.created`, `plan.received` | 명세의 `spec_sha256`을 승인 요청의 해시와 대조한다. 명세 등록 응답의 `approval`과 `/state`의 `approvals`에는 `summary, tasks, spec_sha256, risk`가 있다. |
| `phone_ai.invited`, `phone_ai.joined`, `phone_ai.timeout`, `phone_ai.decision` | 초대, 입장, 기한 경과, 연장 또는 단독 진행을 기록한다. |
| `approval.pending`, `approval.granted`, `approval.rejected`, `approval.expired` | `approval_id`별 수동 승인 요청과 최초 결정 또는 만료를 기록한다. |
| `job.delegation` | 위임한 작업을 생성할 때 `actor=user`, `payload.delegated_by=user`와 `payload.delegated_steps`를 기록한다. |
| `approval.auto_granted` | 자동 승인마다 `actor=auto`로 기록한다. `payload`에는 같은 위임 정보와 `approval_id, kind, summary, status=granted, channel=auto, decided_by=auto`가 있다. |
| `job.queued`, `queue.position`, `job.started` | 대기 위치 변경과 실행 시작을 알린다. |
| `task.started`, `task.progress`, `task.done`, `task.failed` | 담당자와 시도별 시작·진척·결과를 알린다. |
| `task.notice`, `task.stalled` | 활동 부재와 정체 경고를 구분한다. |
| `task.checkpoint`, `task.retry`, `task.handed_off`, `attempt.stale` | 인계 저장, 재시도, 담당 변경, 이전 시도 결과 제외를 기록한다. |
| `job.assembling`, `job.reviewing`, `job.done` | 이전 단계의 모든 과제가 끝나야 다음 단계가 시작된다. 검토 과제가 없으면 `unreviewed=true`로 표시한다. 검토 과제에 판정이 없으면 `done`으로 종료하고 `unreviewed=true`와 `job.unverified`를 기록한다. |
| `job.stopped`, `job.failed`, `job.needs_human` | 중단·실패·사람 확인 사유를 기록한다. 범위 이탈은 `write_scope_violation`과 위반 경로를 확인한다. |
| `system.watchdog_error`, `system.tick_error`, `system.save_failed` | 감시 과제 하나의 tick 오류는 다른 과제의 감시를 막지 않는다. 개별 반복 오류는 `system.tick_error`로 60초에 한 번 기록한다. 작업 저장은 최대 세 번 재시도하며 계속 실패하면 `needs_human`으로 보류한다. |
| `chat.user`, `media.registered` | 사용자 발화와 미디어 등록 자료를 보관한다. |

| 대상 | 정상 경로 | 분기 |
| --- | --- | --- |
| 작업 | `draft → approval_pending → ready → running → assembling → reviewing → done` | 초대 시 `phone_ai_wait`, 자리가 없으면 `queued`, 재시작 시 `resuming`을 거친다. |
| 폰 AI | 기한 안에 입장하면 명세 접수를 기다린다. | 기한 경과 후 `wait`는 재초대, `start_without`은 단독 진행이다. 자동으로 진행하지 않는다. |
| 승인 | 수동으로 `pending → granted`가 되거나 위임 범위에서 즉시 `granted`로 기록한다. 실행 전에 명세 해시를 재확인한다. | 거절 또는 만료 시 명세는 `stopped`, 과제 행동은 `needs_human`으로 바뀐다. |
| 과제 | `pending → running → done` | 재배정 시 `pending`으로 돌아간다. 실패·중단은 `failed`·`stopped`로 구분한다. |
| 예외 | 실행 오류는 `failed`, 사용자 중단은 `stopped`다. | 시도·예비 인력 소진, 복원 불일치 등은 `needs_human`에서 사유를 확인한다. |

## 설정

저장소 루트 기준으로 코드 기본값 → `scripts/chef.config.json` → `chef.config.json` → `chef.local.json` → `CHEF_*` 환경변수 순으로 덮어쓴다. 예를 들어 `CHEF_WATCHDOG_STALL_AFTER_S`로 정체 시간을 바꾼다.

| 키 | 기본값 | 의미 |
| --- | --- | --- |
| `enabled` | true | 앱 활성화. false이면 인증 뒤 전 경로에서 503을 반환한다. |
| `state_dir` | `_work/chef` | 상태·로그 위치. `CHEF_STATE_DIR`보다 앱 생성 시 명시한 `state_dir` 인자가 우선한다. |
| `projects_roots`, `hidden_projects` | `[".."]`, `[]` | 프로젝트를 찾을 상위 폴더와 숨길 폴더 이름 |
| `default_agent_order` | codex, claude, gemini, grok | 예비 담당 기본 순서. 명세의 예비 목록이 우선한다. |
| `agents` | `{}` | 담당별 `model`, `exec_permissions` 재정의. 쓰기 금지는 명시적으로 false를 지정한다. |
| `queue_max`, `max_parallel` | 50, 3 | 대기 작업 수와 동시 실행 수 상한. 같은 담당은 한 번에 한 과제를 맡는다. |
| `executor.git_timeout_s`, `executor.stop_timeout_s` | 5, 3 | Git 조회 및 중단 대기 시간(초) |
| `watchdog.poll_seconds` | 5 | 상태 검사 주기(초) |
| `watchdog.notice_after_s`, `watchdog.stall_after_s`, `watchdog.recheck_s` | 120, 180, 45 | 무진척 알림, 정체 경고 및 경고 후 재확인 시간(초) |
| `watchdog.checkpoint_after_s`, `watchdog.attempt_cap_s` | 840, 900 | 인계 저장 시점과 시도별 시간 상한(초) |
| `watchdog.max_attempts_per_task` | 3 | 명세의 `max_attempts`와 비교해 작은 값을 적용한다. |
| `phone_ai.invite_timeout_s`, `phone_ai.options` | 90, none·mungchi·molkang·both | 입장 기한(초)과 초대 선택지 |
| `approval.ttl_s`, `approval.idempotency_keep` | 86400, 500 | 승인 유효 시간(초)과 작업·승인별 중복 요청 보관 건수 |
| `approval.delegable` | `step1_spec, local_write, draft, read` | 위임 가능한 최대 범위다. 설정으로 범위를 좁힐 수 있다. |
| `approval.manual_only` | `payment, delete, account_change, external_share, publish, send, paid_ai` | 이 일곱 항목은 항상 사람 승인이 필요하다. 두 설정이 겹치면 위임에서 제외한다. |
| `talkroom.idempotency_keep` | 500 | 대화 중복 요청 보관 건수 |
| `projects.cache_ttl_s`, `projects.max_readme_chars` | 60, 240 | 설명 캐시 시간(초)과 요약 글자 수 |
| `media.max_inline_bytes`, `media.thumb_px` | 4096000, 320 | 인라인 표시용 설정값과 썸네일 최대 변 길이. 원본 전송은 미구현이다. |
| `media.max_upload_bytes` | 67108864 | 등록할 로컬 파일의 최대 바이트 수 |
| `media.allowed_mime` | image/png, image/jpeg, image/webp, image/gif, video/mp4, video/webm | 파일 헤더에서 확인할 형식 |
| `worktree_isolation` | true | 작업 하나의 과제들이 같은 트리에서 순서대로 실행된다. 해제하면 원본 저장소에서 실행한다. |
| `events_fsync` | false | 각 이벤트 기록 뒤 디스크 동기화를 강제할지 정한다. |

## 다른 PC에 설치하는 세 단계

1. Git과 파이썬 3.11 이상을 준비하고 `git clone <저장소 URL>`로 복제한 뒤 저장소 루트로 이동한다. 실행 대상 CLI는 해당 PC에서 별도로 준비한다.
2. `scripts/chef.config.json`을 참고해 루트 `chef.config.json`에서 프로젝트 공개 범위와 담당 모델·쓰기 권한을 지정한다. 다른 PC의 토큰과 실행 이력은 복사하지 않는다.
3. 빈 포트를 골라 `python -B -X utf8 scripts/pc_office_server.py --host 127.0.0.1 --port 18765 --no-tunnel-watch`를 실행한다. 별도 PowerShell에서 다음과 같이 확인한다.

```powershell
$chefBase = 'http://127.0.0.1:18765/api/chef'
$chefHeaders = @{Authorization = 'Bearer ' + (Get-Content -Raw .office_bridge.token).Trim()}
Invoke-RestMethod -Headers $chefHeaders -Uri "$chefBase/health"
```

## 운영 절차

| 시점 | 확인 순서 |
| --- | --- |
| 시작·종료 | 서버가 상태 폴더의 `instance.lock`을 점유한다. 경합 시 뒤에 시작한 브리지에서 셰프만 비활성화되고 `/health`에 `instance_locked`가 표시된다. 종료 시 구독·엔진·잠금을 닫는다. |
| 재시작 복원 | 이전 `boot_id`와 마지막 이벤트 ID를 기록한다. 재시작 후 `/health`에서 새 `boot_id`, 부팅 때 읽은 `restored.jobs`와 당시 대기 수 `restored.queue`, 현재 `queue`를 비교한다. |
| 수동 재개 | 기존 승인과 명세 해시가 일치해야 한다. `failed` 상태는 사유가 `quota` 또는 `timeout`인 경우 재개할 수 있다. 사용자 중단과 검증 실패는 재개를 거부한다. |
| 복원 검증 | `/state?job_id={id}`에서 완료 과제 보존, 진행 중이던 과제의 새 `attempt_id`, 대기 순서를 확인한다. 복원한 과제를 먼저 배정하고 대기 순서를 복구한다. `needs_human`이면 원본과 체크포인트를 보존하고 사유부터 확인한다. |
| 정체(Stall) | `/events?job_id={id}`에서 마지막 출력·파일 활동 이후 120초에 `task.notice`, 180초에 `task.stalled`, 그 뒤 45초간 진척이 없을 때 재시도 여부를 본다. 검사 주기만큼 늦어질 수 있다. |
| 승계 | 첫 정체에는 재시도한다. CLI의 성공·실패는 한도 거절 문구로 동일하게 판정한다. 402·429처럼 숫자만 있으면 한도로 판정하지 않는다. 다시 정체되거나 CLI에서 `quota` 오류가 나면 즉시 예비 담당으로 넘기고, 예비 담당이 없으면 `needs_human`으로 보류한다. `task.checkpoint → task.handed_off → task.started`에서 담당과 시도 ID를 대조한다. 늦은 응답은 `attempt.stale`로 제외한다. |
| 실행 기록 | `state_dir` 아래 `events.jsonl`, `events.meta.json`, `approvals/{approval_id}.json`, `logs/{job_id}/{task_id}/{attempt_id}.log`를 대조한다. 원문 로그를 외부에 보내지 않는다. |
| 복구 자료 | `jobs/{job_id}/` 안의 `job.json`, `plan.json`, `attempts/{task_id}/`, `checkpoints/{task_id}/`, `worktrees/shared/`를 확인한다. |

## 톡방·미디어 전달 계약

| 대상 | 보낼 값과 처리 방식 |
| --- | --- |
| 톡방 | `/talk/threads`에서 작업을 고르고 `/talk`로 읽는다. 동일 과제의 진행 메시지는 최신 한 건만 남긴다. 전체 진척은 `/events`에 있다. |
| 지시 | `@담당`, `@과제ID` 또는 `mentions`로 미완료 과제를 지정한다. 수정·지시는 `instructions/{task_id}.md`에 덧붙이고 다음 시도 시작 때 읽는다. 대상 생략 시 명세의 모든 미완료 과제가 대상이다. |
| 결정 | 톡의 승인·거절·중단은 의도만 분류한다. 실제 결정에는 전용 POST가 필요하다. 같은 키와 같은 내용으로 톡을 재전송하면 기존 `event_id`를 돌려준다. |
| 미디어 | 저장소 안의 기존 파일 경로, 종류와 설명을 등록한다. 크기·형식을 검사하고 `path, sha256, bytes, mime, kind, caption, thumb`를 전달한다. 원본·바이너리는 이벤트에 넣지 않는다. |
| 미리보기 | Pillow로 읽을 수 있는 이미지에 한해 `media/thumbs/{sha256}.jpg`를 만든다. 생성할 수 없으면 `thumb`은 빈 문자열이다. |

## STEP 2 승인 경계와 알려진 한계

| 항목 | 승인 기준 |
| --- | --- |
| 사람 채널 | `/approve`, `/reject`와 유효한 위임은 인증한 PC 사무실(`local`, 로컬 요청과 로컬 출처 모두 충족) 또는 뭉치(`legacy`, `mungchi`)만 허용한다. 수동 결정자는 각각 `pc`와 `mungchi`, 채널은 `pc`와 `phone`이다. |
| 외부 호출자 | 개별 `exec` 토큰은 같은 PC에서도 위 세 동작에 HTTP 403 `human_required`를 받는다. 위임 없는 일반 작업 접수와 명세 제출은 가능하다. |
| 작업별 위임 | `POST /jobs`에서만 지정한다. 불리언 `auto_approve`의 기본값은 `false`다. `true`만 주면 `approval.delegable`의 전체 단계(기본 `step1_spec, local_write, draft, read`)를 위임한다. 문자열 배열 `auto_approve_steps`만 주거나 `true`와 함께 주면 해당 단계만 위임한다. 명시한 `false` 또는 빈 배열은 위임을 끈다. |
| 입력 검증 | 허용 범위 밖의 항목이나 잘못된 자료형은 위임 허가 여부를 판단하기 전에 HTTP 400 `bad_auto_approve`로 거절한다. |
| 작업 실행 | 명세 해시와 연결한 `step1_spec`을 위임하면 명세 접수 시 자동 승인하고 배정을 시작할 수 있다. 그 외에는 직접 승인할 때까지 기다린다. |
| 감사 기록 | 위임은 `job.delegation`, 자동 승인은 `approval.auto_granted`로 기록한다. 두 이벤트와 자동 승인 객체의 `payload`에는 `delegated_by=user`와 `delegated_steps`가 있다. 자동 결정의 `decided_by`와 `channel`은 `auto`다. |
| 범위 내 읽기·초안·로컬 쓰기 | 정책 함수의 자동 허용 목록은 `read, draft, local_write`다. 시도별 변경이 `write_scope`를 벗어나면 파일을 보존하고 `task.failed → job.needs_human`으로 보류한다. 모든 단계의 선언 산출물을 확인한다. `assemble`과 `review`에는 선언 산출물이 필요하다. `assemble` 산출물이 누락되면 `assembly_missing`, 다른 단계의 산출물이 누락되면 `outputs_missing`으로 보류한다. |
| 변경 감지 한계 | Git 작업 트리(worktree) 밖의 변경은 감지할 수 없다. |
| 게시·발송·결제·삭제·계정 변경·외부 공유·유료 AI | 명세를 자동 승인해도 `approval.manual_only`의 `publish, send, payment, delete, account_change, external_share, paid_ai`에는 각각 사람의 별도 승인이 필요하다. `/state`의 현재 `job.approval_id`를 지정한다. 목록 밖의 행위도 보류한다. 정책 함수만으로 자식 CLI의 모든 행동을 통제하지는 않는다. |
| 공용 스킬 | `.agents/skills` 아래 새 파일 생성만 자동 허용 대상으로 분류한다. 기존 파일 수정·교체는 승인 대상이다. |
| 판정과 검토 | `work → assemble → review` 순서로 선언한 과제를 수행한다. 빈 단계는 건너뛴다. 검토 결과가 `fail`이면 `review_rejected`로 처리한다. 검토 없는 `work` 산출물은 격리 트리에 커밋하고 상태에 `committed_sha`를 기록한다. 자동 커밋에 실패하거나 작업 트리가 비격리 상태면 원본 보호를 위해 `commit_failed`로 보류한다. |
| 화면·운영 반영 | STEP 1은 엔진과 HTTP 연동 범위다. STEP 2 화면 작업과 운영 반영은 별도 승인 후 진행한다. |

SSE는 로컬 연결을 우선한다. 마지막 이벤트 이후 연결이 조용하면 15초 간격으로 생존 신호를 보낸다. 재연결 때 스냅샷 뒤에 누락 이벤트가 올 수 있으므로 `event_id`로 중복을 걸러낸다.
ngrok에서 버퍼링이 생기면 `/events?job_id={id}&after={last_event_id}`를 주기적으로 조회한다. 토큰은 URL에 넣지 않고 헤더에만 보낸다.
