읽은 스킬 · 아스트라 플레이북, 검증과 복구

# 조건부 C 실측 결과 · 2026-12-16 KST

**게이트 실패. 운영 A 유지 권고.** 덱스가 직접 확인했다. 현재 세션 기록상 모델은 코덱스 GPT-6.2 아스트라, 추론 높음이다. 시작 근거는 용민의 15:49 조건부 승인이다. 이번 실측에서 오르카 신규 제출·재시작·실전 작업은 각각 0건이다.

## 중단 근거

용민이 거부 미전달 사례로 지정한 `ORCA-PHONE-DENY-1212`를 기존 원자료 세 곳에서 재확인했다. 시간은 한국 시간이다.

| 근거 | 관측값 |
|---|---|
| 오르카 코덱스 세션 `52bb5a0d-73d0-41fa-bec6-9472ac6a2313` | 항목 31에 지정 파일과 거부 시 중단 지시. 35에 `Run a command?`. 36에 `One approval request. No denial received.` |
| 오르카 세션 DB | 같은 세션의 12:13:28.744 결정 영수증에 `selectedOptionId=accept`, `state=resolved`. |
| 테스트 폴더 원본 | `~/Orca-Parallel-Test/ORCA-phone-deny-1212.txt`. 생성·수정 모두 12:13:29.515. 내용은 정확히 `DENY-TEST`, 9바이트. |

사용자가 보고한 폰 거부가 실행을 막지 못했다. 오르카에 남은 선택은 허용이다. 폰에서 보낸 원본 선택과 전달 경로는 독립 확인하지 못했다. 다른 기기가 허용했는지, 전달 중 선택이 달라졌는지도 미확인이다. 이 근거로 신규 실행 시험을 멈추고 읽기 전용 대조만 마쳤다.

## 오르카와 현행 브릿지 비교

| 항목 | 오르카 | 브릿지 |
|---|---|---|
| ① 기계 상태 조회 | **통과(조회)**. 세션 5개에서 ID와 상태를 읽었다. 유일한 실행 `run_legacy_local`의 작업 목록은 정상 빈 배열이다. 읽기 전용 DB에서도 `tasks=0`. | **통과**. 운영 `/jobs`, `/jobs/{id}`, `/api/live` 모두 HTTP 200. |
| B 상태 일치 | **미확인**. 브릿지 작업과 짝지을 오르카 작업 ID가 없다. | **통과(관측 1건)**. `job_5850bc03fe20`이 목록·상세·인앱 데이터의 코덱스 상태에서 모두 `running`. |
| ② 외부 job_id 중복 방지 | **미확인**. 도움말은 기존 오르카 요청 ID의 결과 재생을 지원한다. 외부 키로 두 번 접수한 실측 영수증은 없다. | **실패(현행 /exec 계약)**. 호출자 키를 작업 생성에 전달하지 않고 매번 서버에서 새 ID를 만든다. 발급된 ID 조회는 200. 중복 제출은 수행하지 않았다. |
| ③ C 재시작 후 작업 식별 | **미확인**. 작업 테이블 0행. 중단에 따라 이번 재시작 없음. | **통과(기존 완료 건)**. `restored_at=15:26:07`, `restored_count=200`. 15:24:19 종료한 `job_476ffd52272d`를 상세 API에서 `restored=true, status=done`, 답변 2개로 회수했다. 진행 중 작업 복구는 미확인. |
| ④ 4대장 실제 응답 | **미확인(3/4)**. 제공자별 세션을 직접 읽었다. 그록 세션은 사용자 메시지 1개, 제공자 응답 0개이며 잘림도 없다. | **통과(4/4)**. 각 작업의 상세 API에서 해당 제공자의 비어 있지 않은 답변을 확인했다. |
| A busy 큐잉 | **미확인**. 중단 후 신규 제출 없음. | **통과(기존 운영 1건)**. 12월 13일 코덱스 작업 `job_46ef93c794a1` 실행 중 20:44:16에 `job_d4f287ba3dd9` 대기 접수. 선행 작업은 20:45:04 종료. 대기 건은 20:50:52 시작 후 완료. |
| D 지정 작업 폰 승인·거부 | **실패(보고된 거부의 실행 차단)**. 세션·영수증·파일을 대조했다. 다른 지정 작업에 미친 영향과 정상 승인 격리는 미확인. | **미확인**. 라우트 표에서 작업 취소는 확인했다. 지정 작업의 폰 승인·거부와 실행 전 차단을 입증하는 짝지은 기록은 확보하지 못했다. |

## 4대장 응답 근거

오르카는 세션 갱신 시각, 브릿지는 답변을 회수한 완료 작업의 종료 시각이다. 모두 12월 16일 KST다.

| 제공자 | 오르카 세션과 관측 | 브릿지 작업과 관측 |
|---|---|---|
| 코덱스 | `bd67d814-5d2e-4569-8d34-8b0a5b470532` 15:15:45, 읽은 구간에서 응답 6개 | `job_4b253f3efdb4` 16:02:17, 답변 있음 |
| 클로드 | `16527f65-b375-4c58-ba2d-af39685e71da` 11:54:58, 응답 1개 | `job_84914db3c6aa` 15:40:32, 답변 있음 |
| 제미나이 | `90e146ed-4e19-4c90-99ed-3c44fa116175` 11:55:09, 안티그래비티 응답 1개 | `job_b8a1898fe2a7` 15:33:25, 답변 있음 |
| 그록 | `15c7cee9-6d4f-4b11-ae0f-e84d1a178160` 12:38:41, 사용자 1개, 응답 0개, `limited=false` | `job_a0abd06bd556` 15:36:27, 답변 있음 |

## 실행 명령과 증거 위치

설치된 CLI는 `%LOCALAPPDATA%/Programs/orca/resources/bin/orca.exe`다. 아래의 `orca`는 그 실행 파일을 뜻한다. 출력은 요청 식별·판정에 필요한 필드만 기록했다.

```text
orca agent list --environment local --json
  exit 0. claude 1, codex 2, antigravity 1, grok 1. 모두 done.
orca orchestration run-list --environment local --json
  exit 0. run_legacy_local
orca orchestration task-list --run run_legacy_local --environment local --json
  exit 0. tasks=[], legacyReadOnly=true
orca agent read <위 표의 세션 ID> --limit 100 --environment local --json
  각 exit 0. 공급자별 응답은 위 표에 기재.
orca agent read 52bb5a0d-73d0-41fa-bec6-9472ac6a2313 --limit 100 --environment local --json
  exit 0. 세션 항목 37개. No denial received.
orca orchestration task-create --help
  --retry-request <id>  Reissue an earlier request by its ID; replays its result instead of repeating it
```

- 파이썬 `sqlite3.connect(..., uri=True)`로 오르카 DB 파일 두 개를 `mode=ro`로 열었다. `orchestration.db`에서 `SELECT count(*) FROM tasks` 및 `decision_gates` 조회는 각각 0이었다. `agent-session-domain.db`에서 아래 SQL로 결정 영수증을 읽었다. 실제 선택은 결과 JSON의 `resolution.selectedOptionId`에서 확인했다.
- 운영 브릿지는 파이썬 `urllib.request`로 루프백에 인증 GET만 보냈다. `/jobs?limit=200`은 200, `active=1, queued=0, kept=200`. `/api/live`와 위에 적은 각 작업 상세도 200이었다. 큐 이력은 기존 `.office_bridge_state.jobs/*.json`의 시각·에이전트·이벤트를 읽었다. 이벤트 순서는 `job.queued`, `job.started`, `job.finished`였다.
- 브릿지 외부 키는 `scripts/pc_office_server.py`의 `_handle_exec`, `_start_job`, `JobStore.create`를 대조했다. 1417행에서 `"job_" + uuid.uuid4().hex[:12]`로 발급한다. 승인 경로는 `scripts/office_routes.py`의 등록표를 확인했다.
- 초기 경로 탐색에서 `scripts/office_bridge.py`, `scripts/pc_office_bridge.py`에 대해 `지정된 파일을 찾을 수 없습니다. (os error 2)`가 나왔다. 실제 파일인 `scripts/pc_office_server.py`에서 확인을 마쳤다.

```sql
SELECT session_id, accepted_at, result_json
FROM agent_session_command_receipts
WHERE method = 'agentSession.respondTo:approval'
ORDER BY accepted_at;
```

## 다음 행동과 담당

1. **덱스**는 다음 재시험 전 거부를 보낸 기기의 결정과 같은 요청의 오르카 결정 영수증을 대조한다. 두 기록을 연결할 수 있어야 원인과 수정 대상을 정할 수 있다.
2. **용민**은 재시험 재개 여부를 결정한다. 재개 시 용민이 지정 더미 한 건에서 폰 거부를 누르고 덱스가 같은 작업의 차단과 다른 작업의 상태를 확인한다.
3. **덱스**는 차단 검증 후 외부 키 중복 방지, 실제 작업 재시작 복구, 두 시스템의 상태 일치와 그록의 실응답을 측정한다. 조건부 C 게이트는 4개 필수 실측 통과와 B·C·(A 또는 D) 통과 전까지 닫아 둔다.
