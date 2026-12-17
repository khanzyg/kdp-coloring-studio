# 총괄셰프 P0 하드닝 — 말랑이(폰 AI)·외부 호출자용 API 계약 요약

- 날짜: 2026-12-17
- 브랜치: `fix/chef-p0-hardening` (기준 `71ed676`, 운영 `main` 병합 전)
- 목적: 말랑이(뮤즈·키링)와 외부 AI가 붙을 때 달라진 **계약**만 간추린 것. 화면 코드는 몰라도 된다.

## 1. 인증 — "사람"과 "실행 권한"이 분리됐다

| 종류 | 무엇을 할 수 있나 |
|---|---|
| PC 화면(브라우저/일렉트론, `127.0.0.1`) | 전부. 승인·거절·자동승인 위임 같은 **사람 결정** 가능 |
| 뭉치(마스터 토큰, 터널 경유) | 전부. 승인·거절 가능(예전과 같음) |
| 외부 AI 명부 토큰(exec 등급) | 회의·실행·대화. **승인·거절·단독진행 결정은 403 `human_required`** |
| 토큰만 가진 같은 PC의 CLI | 조회·실행은 되지만 **승인은 403** (브라우저 신호가 없으므로 사람이 아니다) |

- 원격 화면은 `https://<터널>/?t=<토큰>`으로 한 번 열면 그 기기에 기억된다(이후 주소는 `?t=` 없이).
- 토큰이 없거나 틀리면 화면이 **더 이상 호출하지 않고** 입력창을 띄운다(60초 20회 실패 → 429 폭주 방지).

## 2. `POST /api/chef/dispatch` — 위험 문장은 원클릭 승인되지 않는다

- 문장에서 행위를 분류한다: `payment` > `delete` > `account_change` > `publish` > `send` > `external_share` > `paid_ai` > (없으면) `local_write`.
- `local_write`만 종전처럼 바로 승인·실행된다.
- 위험 행위는 응답이 `status: "approval_pending"`, `needs_action_approval: true`이며 **사람이 명세 승인 → 행위 승인** 두 번을 눌러야 실행된다.
- 폰 AI 옵션이 걸린 작업(`mungchi`/`molkang`/`both`)은 같은 `idempotency_key`로 다시 보내도 **대신 승인하지 않는다**(합류 전·후·단독 진행 모두). 재전송은 현재 상태만 돌려준다. 옵션이 `none`인 작업의 재전송은 큐 포화 같은 일시 실패 뒤 한 번 더 승인을 시도한다.
- 응답 필드 추가: `action_type`, `needs_action_approval`.

## 3. `POST /api/chef/jobs/<id>/phone-ai` — 화면에서 실제로 조작된다

허용 본문(그 외 키는 400):

```json
{"joined": true, "who": "mungchi"}          // 입장 (who 생략 시 작업 옵션의 한 명)
{"decision": "wait"}                         // 시간이 지난 뒤 더 기다리기
{"decision": "start_without"}                // 시간이 지난 뒤 단독 진행 — 사람만
{"joined": true, "who": "molkang", "idempotency_key": "..."}
```

- `option: "both"`는 **뭉치·몰캉이 둘 다** 입장해야 `approval_pending`으로 넘어간다(한 명은 `phone_ai_wait` 유지).
- 이미 대기가 끝난 작업에 다시 보내면 **409 `already_decided`** + `current: {status, phone_ai, ...}`.
- 응답: `{phone_ai, status}`.

## 4. 승인 — 409에 "누가 먼저 결정했는지"가 실린다

- `approve`/`reject`가 이미 처리된 승인이면 409 `already_decided` + `current: {approval_id, status, decided_by, channel, decided_at, summary}`.
- 행위 승인을 처리한 뒤 **같은 승인 번호로 다시 눌러도 404가 아니라 409 + current**.
- 다른 작업의 승인 번호를 보내면 그대로 404 `not_found`(교차 승인 차단).

## 5. `talk` — 외부 호출자의 글은 "사용자 지시"가 아니다

- 사람이 보낸 글: 이벤트 `chat.user`, 작성자 `사용자`, 다음 시도 `instructions`에 반영.
- 외부 AI(명부 토큰)가 보낸 글: 이벤트 **`chat.external`**, `actor: "external"`, `author: <호출자 id>`, **지시 파일 미기록**(프롬프트 주입 차단).
- 클라이언트는 `chat.external`을 "외부 호출자 메시지"로 표시하면 된다.

## 6. 전략 제안 — 긴 대기 없이 티켓으로

- `POST /api/chef/quick-plan {"text": "...", "agent": "grok", "async": true}` → 즉시 `{ticket: "qpt_…", state: "running"}`
- `GET /api/chef/quick-plan/<ticket>` → `{"state": "running"}` | `{"state": "proposal", proposal, source, elapsed_s, note}` | `{"state": "error", code, message}` | `{"state": "canceled"}`
- `POST /api/chef/quick-plan/<ticket>/cancel` → 실행 중인 CLI까지 중단.
- 동기 호출(`async` 없음)도 그대로 동작한다.
- 응답의 `note`가 있으면 **다른 대장이 대신 분석했다**는 뜻이다(예: 읽기 전용을 못 하는 대장 → 다음 대장).
- 그록은 이제 `-p --permission-mode plan`(읽기 전용)로 실제 응답한다. 첫 호출은 훅 스캔으로 60초 안팎 걸릴 수 있어 서버 예산이 150초다.
- **한계(알고 쓸 것)**: 그록의 계획 모드는 CLI 자체의 권한 규칙이라 OS 차원의 격리가 아니다. 문서상 `mkdir`·`touch` 같은 일부 도구는 자동 허용되고, `-p` 경로에는 격리 홈이 적용되지 않아 사용자 MCP 설정을 물려받는다. 전략 제안처럼 '파일을 만들지 말라'는 지시가 분명한 용도로만 쓰고, 실제 파일 작업은 쓰기 승인 과제로 보낼 것.
- 응답은 전송 전에 시크릿 마스킹을 거친다.

## 7. 상태(`GET /api/chef/state`)에 늘어난 칸

- `job.chef = {primary, current, model, observed: [...], backups: [...]}` — 전광판이 실제 지휘자·모델·예비 순번을 그린다.
- `tasks[].observed_models` — 대장이 고용한 부하(서브에이전트)가 CLI 로그에서 쓴 모델(최대 5개).
- `tasks[].output_summary` — 완료된 출동의 답변 요약(가림 처리, 최대 700자). **원문은 이벤트·상태 파일에 없다**(시도 폴더 비공개 파일 + 로그).

## 8. 중단·재개

- `POST /api/chef/jobs/<id>/stop` → 중단. `POST /api/chef/jobs/<id>/resume` → 다시 배정.
- **명시적으로 누른 재개**는 사용자가 방금 중단한 작업도 살린다. 부팅 자동 복구는 하지 않는다.
- 거절·만료로 끝난 작업, 명세가 바뀐 작업은 재개 대신 400.

## 9. 그 밖에 알아 둘 것

- `POST /api/chef/jobs/<id>/resume`은 사람이 중단한 작업에 대해 사람(PC 화면·뭉치)만 허용한다. 쓰기 범위 위반·산출물 누락으로 막힌 작업은 중단했다가 재개해도 다시 거부된다.

- `EventLog.since()`는 순번→바이트 색인으로 필요한 줄만 읽는다(긴 작업에서도 폴링 비용 일정).
- `GET /api/chef/projects`는 저장소별 git 호출을 병렬로 돌린다(직렬 1.5~2.6초 → 단축).
- 작업 정렬은 `created_at` 동률일 때 `created_seq`(제출 순번)로 갈린다(`test_restore` 간헐 실패 원인 제거).
- 시크릿 마스킹이 `NGROK_AUTHTOKEN=`, `GITHUB_TOKEN=gho_…`, `AIza…`, `password: …`까지 덮는다. 단 **저장소 상대 경로**는 해시가 길어도 가리지 않는다(미디어 404 방지).
