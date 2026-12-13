---
title: "단건 지시(/exec) 대기열과 화면 상태 일치"
status: implemented
date: 2026-12-13
---

# 단건 지시(/exec) 대기열과 화면 상태 일치

말랑이(뮤즈)가 공유 보드 `top_64f1af0b09`("[협업실 문제 제보] 브리지 재시작·상태 표시 불일치·busy 지시 거부")에 올린
2·3번 문제를 고친 기록이다. 10:39 재시작 건은 장애가 아니라 PR #100·#2 반영을 위한 재시작 공백을
`\\Mungchi\\BridgeWatchdog` 이 복구한 것이라 코드 변경이 없다.

## 문제 2 — agents/jobs 상태 불일치

관측(2026-12-13 10:49 KST): 클로드·제미나이·그록 작업이 실제로 running 인데 화면의 에이전트 카드가
셋 다 idle, 실행 중 카운트가 0.

원인:

1. `live_view` 의 에이전트 출처(`sources`)가 **그 화면에 보이는 작업 목록**만 훑었다. `project_id` 로
   거른 화면에서는 다른 프로젝트·소속 없는 단건 지시(`/exec`)의 running 작업이 후보에서 빠져,
   오래된(끝난) 작업의 상태가 그 에이전트의 상태로 굳었다.
2. `studio`(무대·램프·인앱 4상태)는 **focus 작업 하나**로만 계산됐다. 최신 작업이 끝난 작업이면
   다른 작업에서 도는 에이전트까지 전원 대기로 보였고, 인앱은 `studio.counts` 를 실행 중 카운트로
   쓰기 때문에 0 이 됐다.

수정:

- `sources` 는 **모든 running 작업**(project 필터 밖 포함)을 먼저 보고, 그다음 focus·목록 순으로 고른다.
  대기 중(`queued`) 작업은 '일하는 중'의 근거로 쓰지 않는다.
- `build_studio_merged()` 를 추가해 에이전트별로 **그 에이전트가 실제로 도는 작업**의 기록을 합쳐
  무대 상태(idle/running/done/blocked)와 카운트를 만든다. 기존 `build_studio(job)` 는 그대로 둔다.
- `/api/live` 의 `jobs` 목록에는 다른 프로젝트에서 도는 running 작업도 함께 실어 화면이 숨기지 않게 한다.
- rev digest 에 `busy_ids`(running·queued 작업의 rev·상태)를 넣어 대기열 순번 변화도 폴링에서 갱신된다.

## 문제 3 — busy 에이전트 지시가 대기열 없이 거부됨

관측: 에이전트에게 일이 있으면 단건 지시가 429 `busy` 로 튕겼고, 4슬롯이 차도 마찬가지였다.

수정(`JobStore`):

- `create(..., queue_if_busy=True, prompts=…, loop=…)`: `/exec` 는 슬롯이 차거나 그 에이전트가
  running 이면 거절 대신 `status="queued"` 로 접수한다. 대기 잡은 슬롯(`_active`)을 잡지 않는다.
- 응답: `202 {status:"queued", queued:true, job_id, queue_position, queue_total, detail}`.
  기존 클라이언트는 `job_id` 만 봐도 폴링할 수 있고, `status` 로 분기할 수 있다.
- `pump()`: 잡이 끝나(`finish_job`)·취소되고·워치독이 회수해 슬롯이 비면, 락 밖에서
  `_launch_queued_job()` 훅으로 대기 잡을 띄운다. 같은 에이전트의 작업은 겹쳐 돌지 않고,
  앞 잡이 붙잡은 에이전트 때문에 막히면 뒤의 다른 에이전트 잡을 먼저 올린다(FIFO 유지).
- 회의(`/run`)·PC 즉시 지시(`local-run`)는 기존 계약 그대로 — 4슬롯이 차면 429 `busy`.
- `/api/live` 노출: `queue {total, by_agent, positions, jobs[]}`, `agents[key].queue`,
  `agents[key].queue_head_job·queue_head_position`, `server.queued`. 작업 행에는
  `queued`, `queue_position`, `queued_at`, `started_at` 이 붙고 `phase` 는 `queued`.
- 취소: `POST /jobs/<id>/cancel` 은 대기 잡도 취소한다(슬롯 계산 없이 큐에서 제거).
- 재시작: 대기 중이던 잡은 자동 실행하지 않는다. 복구 시 `canceled` + `interrupted`
  (`interrupted_reason: 서버 재시작`)로 남겨 화면에서 사라지지 않게 한다.
- 종료: `drain_jobs()` 가 대기열도 `cancel_queued()` 로 정리한다.

## PC 화면

- 작업 카드: `is-queued` 상태, 배지 `대기열 · N번째`, 중지 버튼 유지, 답변 영역 안내 문구.
- 상태 핀: `studio.on_air` 를 함께 봐서 focus 가 끝난 작업이어도 실제 작업이 돌면 `ON AIR`.

## 검수(덱스 리뷰) 반영 — 2차

코덱스가 `54c2e63`을 실제로 돌려 보고 P1 4건을 찾아 냈다. 모두 고쳤다.

| 지적 | 수정 |
|---|---|
| 대기 작업이 승격되는 순간 핸들러와 대기열 훅이 **같은 job_id 워커를 두 번** 시작 | `JobStore.launch()` 로 시작 책임을 락 안에서 한 번만 주장. 핸들러도 `spawn_job_worker()` 공용 경로를 쓰고, 진 쪽은 스레드를 띄우지 않는다. |
| 실행 중 작업을 취소하면 자식 CLI 가 죽기 전에 같은 에이전트의 다음 작업이 시작 | `cancel()` 이 실행 중 잡에서는 대기열을 깨우지 않는다(워커의 `finish_job` 이 이어받음). |
| 다른 프로젝트 작업이 `agents` 에는 있고 `jobs` 에는 없어, 그 프로젝트에 대기 건을 넣어도 이 화면 폴링이 `unchanged` | 목록 경계는 그대로 두고 `running_elsewhere`(상태만)를 따로 내려주며, 전역 running·큐 rev 를 `busy_ids` 로 digest 에 넣었다. |
| 대기 건이 많으면 방금 끝난 작업이 200건 정리에서 즉시 지워져 결과를 읽을 수 없음 | 보관 상한은 '끝난/도는 작업'만 세고, 대기열은 별도 상한(`MAX_QUEUED_JOBS=50`)으로 묶었다. |
| (P2) 슬롯 반환과 `pump()` 사이 새 요청이 대기자를 새치기 | `finish_job()` 이 슬롯 반환과 다음 대기자 선택을 한 락 구간에서 처리. 같은 에이전트 대기자가 있으면 새 지시도 뒤로 선다. |
| (P2) 대기 잡의 pending 에이전트가 `agents=working`·`studio=idle` 로 엇갈림 | 대기 잡을 출처로 쓴 에이전트는 `state="queued"` |
| (P2) 체크포인트 저장 실패 시 유령 대기 건 | 저장 실패 시 큐에서 되돌린다. |
| (P2) 안건 생략 시 프롬프트 앞부분이 전역 큐·타임라인에 노출 | 큐·타임라인 제목은 `mask_tail` |
| (P2) 대기 202 에 `exec_flags`·`project_label`·`context_*` 누락 | 공통 필드 채움 |
| (P3) 미시작 작업에 `started_at` | 대기 잡은 `started_at=None`, 승격 때 기록 |

시험은 9건 → **19건**으로 늘려 위 경계를 고정했다(이중 시작·취소 순서·대기 상한·보관 경계·다른 프로젝트 rev).

### 3차 — 재검수에서 나온 P1 3건

| 지적 | 수정 |
|---|---|
| 취소된 작업의 자식 CLI 가 살아 있는 동안 같은 에이전트의 새 지시가 실행권을 얻음 | 에이전트 점유를 `status` 가 아니라 **슬롯을 놓기 전까지**로 판정(`slot_released` 가 아닌 잡의 키). |
| 접수 직후 `launch()` 전에 취소되면 `202 running` 응답 + 슬롯 1개 미반환 | 워커가 없는 실행 중 잡을 취소하면 `cancel()` 이 슬롯을 바로 반환하고 `launched` 를 세워 재시작을 막는다. 핸들러는 스냅숏 상태가 running 이 아니면 있는 상태(canceled)로 응답. |
| 보관 상한 200에서 대기자가 승격되면 방금 끝난 결과가 즉시 삭제 | 승격 시점에 정리(`_prune_locked`)하고, `DONE_HOLD_SECONDS` 안에 끝난 결과는 후순위로 미룬다. |
| (P2) 승격 워커 `start()` 실패 시 다음 대기자가 다음 `pump()`까지 대기 | 실패로 슬롯이 돌아오면 바로 한 번 더 `pump()`. |
| (P2) `agents[key].topic/bubble`, `queue.jobs[].topic` 으로 다른 프로젝트 안건·답변이 샘 | 화면 밖 작업은 상태만 싣고 `topic/bubble/stream_tail/step` 을 비운다. 큐 행도 다른 프로젝트 제목은 빈 값 + `foreign`. |
| (P2) 대기 접수 때 가린 제목이 승격 타임라인에 원문으로 | 승격 타임라인도 `mask_tail`. |
| (P3) 429 안내가 4슬롯만 설명 | 대기열 상한도 함께 안내. |

### 4차 — 3차 확인에서 나온 P1 2건

| 지적 | 수정 |
|---|---|
| `launch()` 성공 직후 취소되면 응답은 canceled 인데 워커가 없어 슬롯이 잠김 | 시작 책임을 가져간 요청은 취소됐어도 워커를 띄운다. 취소된 작업의 워커는 CLI 를 띄우지 않고 바로 끝나며 슬롯을 돌려준다. |
| 200건이 모두 최근 120초 안에 끝나면 방금 끝난 결과가 사라짐 | 정리 순서를 **시작 시각이 아니라 끝난 시각**으로 바꿨다 — 오래 돌다 방금 끝난 작업은 시작이 빨라도 마지막에 지운다. |
| (P2) 승격 워커 `start()` 실패 후 다음 작업이 대기 | 훅이 False 를 돌려주면 실패로 보고 즉시 재-pump. 스레드 생성자 실패도 `try` 안으로. |
| (P2) 다른 프로젝트의 오류·진행 문구가 `studio` 에 남음 | 화면 밖 작업은 무대에는 `status/seconds/chars` 만 넣는다. |
| (P2) 즉시 실행 타임라인의 제목이 원문 | 즉시 실행 타임라인도 `mask_tail`. |
| (P2) 응답 전에 끝난 작업에 '취소' 안내 | 상태에 따라 안내 문구 분리(canceled / 이미 끝남). |

### 5차 — 4차 확인에서 나온 P1 1건

| 지적 | 수정 |
|---|---|
| 대기 건을 취소하면 `kept` 가 250 처럼 상한을 넘어선다(취소된 대기 건이 끝난 작업으로 넘어오는데 정리를 안 함) | `cancel()`·`cancel_queued()` 가 끝에 `_prune_locked()` 를 부른다. |
| (P2) 공통 워커 시작 타임라인(`회의 시작 …`)이 원제목 80자 | `mask_tail` |
| (P2) 실행 후 취소인데 '시작 전에 취소' 안내 | 문구를 «작업이 취소되었습니다.» 로 사실만. |
| (P2) 워커가 없던 작업을 취소하면 슬롯만 돌려주고 대기자는 다음 펌프까지 대기 | 슬롯을 바로 돌려준 경우에는 그 자리에서 `pump()`. |

## 시험

`python scripts/test_office_exec_queue.py -v` (22건)

- busy 에이전트 → 202 queued, jobId·순번, `/jobs`·`/api/live` 노출
- 앞 작업 종료 뒤 자동 시작, 같은 에이전트 동시 실행 없음
- 5번째 `/exec` 는 queued(429 아님), `/run` 은 429 유지
- 대기 잡 취소, 재시작 뒤 canceled 복구
- focus 가 끝난 작업이어도 running 에이전트가 `working`/`running` 으로 보임(제보 재현 회귀)
- 같은 job_id 워커 이중 시작 금지, 실행 중 취소 뒤 다음 작업 지연, 대기 상한, 보관 상한에서 대기 건 제외
- 다른 프로젝트에서 도는 작업은 `running_elsewhere` 로만 알리고 그 프로젝트에 대기 건이 생기면 rev 가 오른다
