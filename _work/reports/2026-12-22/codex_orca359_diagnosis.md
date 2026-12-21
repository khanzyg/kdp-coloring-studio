# 오르카 Phase 6 출동 거부 진단 · 2026-12-22 KST

읽은 스킬: astra-playbook, verification-before-completion. 공용 기준은 _work/SKILLS_SHARED.md의 오르카 359번 배정표를 따른다. 이 기록 담당자의 배정값 코덱스 6.2 솔 중간이며 실제 모델·추론 강도는 미확인이다. 지휘자의 최종 판정은 별도다.

## 확인 근거 및 판정

- 359번의 멱등키 orca-phase6-codex-read-20261222-v1은 읽기 원장에 없다. 기존 Phase4 run_55b87154aece / task_85fd445d9233 및 Phase6 run_4be92fd33dd4 / task_07fcff39f226은 각각 cancelled·failed, lease released, 응답 ORCA_READ_OK 상태다. 완료 게이트는 미충족이다. 원본 CLI의 run-list에도 두 실행과 run_legacy_local만 확인됐다.
- .office_bridge_server.log 73428행 05:22:50 POST /api/orca/dispatch 400에는 요청 본문이 없었다. scripts/office_orca_dispatch.py의 validate는 정확한 다섯 키 task_id, agent, title, instruction, scope와 문자열 및 task_ 형식을 요구한다. 격리 재현에서 보고된 키 그대로 task_id에 전달하거나 별도 idempotency_key를 추가하거나 액션의 세 키 agent, idempotencyKey, prompt를 그대로 전달하면 오류 원문 invalid_request가 재현된다. task_ 접두사가 있는 동일 키의 정형 요청은 검증 통과다. 짧게 바꾼 지시문은 형식 검증은 통과하고 정형 허용 목록과 불일치한다. 증거 output/orca359/validation/repro.log 7/7.
- **실제 400 원인은 미확정.** 360번 답글에서 당시 실제 JSON의 필드명·task_id 값·scope·agent, 정형 제목·지시 일치, 응답 detail 유무를 요청했다. 요청 본문 부재로 위 재현 사례 중 실제 분기를 선택할 증거가 없다.
- GET /api/orca는 HTTP 200이어도 논리 오류 orca_unavailable을 반환할 수 있다. 이는 입력 검증과 별도 조회 경로다. CLI 실패·명령당 5초 시간 제한·JSON 오류·reachable false·동시 조회 수용량 부족을 합쳐 오류로 표시하므로 05:50 실제 원인은 미확정이다.
- 06:40:02~04 로컬 status 3회 exit 0, reachable true, 0.875/0.750/0.672초. 같은 시점 run-list 및 task-list 성공. 06:40:23~32 GET 2회 ok=true, error=null, 5.172/3.953초이며 뭉치 인증으로 조회해 commander_required였다. 증거 output/orca359/runtime/cli-observations.json, get-observations.json, REPORT.md. 간헐 장애는 정상 복귀가 관측됐고, 당시 구체 오류 분기는 미확정이다.
- 격리 회귀는 총 79건(73+6) 통과다. output/orca359/validation/regression.log에 73건, 10.143초, OK, exit=0가 기록됐고 durability.log에 6건, 48.149초, OK, exit=0가 기록됐다. 기록 담당자는 산출물을 대조했으며 지휘자가 명령 및 결과를 최종 검수한다.

## 실제 검사 명령 기록

격리 담당자의 output/orca359/validation/REPORT.md를 대조했다.

- python -B -X utf8 output/orca359/validation/repro.py — 7/7 PASS. 원본 validate를 AST로 읽어 실행. 오류 원문 invalid_request. 실제 서버·원장·CLI 연결 없음.
- Python 3.14 (uv python find 3.14), TEMP·TMP 및 PYTHONPATH를 격리 시험 경로로 구성.
- python -B -X utf8 -m unittest test_office_orca test_office_orca_cli test_office_orca_dispatch test_office_orca_http test_office_orca_lease test_office_orca_roundtrip test_office_approval_decide — 73건 OK.
- 필요한 원본을 validation/scripts에 복사한 격리 경로를 PYTHONPATH 선두에 두고 python -B -X utf8 -m unittest test_office_orca_durability — 6건 OK. 임시 루프백 HTTP와 모의 원장·CLI·승인 흐름 사용.

## 발신 액션과 HTTP 경계 대조

- 승인 원장에서 만료된 진단 요청의 pending_exec에 발신 측 액션 dispatchorca(agent, idempotencyKey, prompt) 설명이 확인됐다. 이 세 인자를 그대로 HTTP 본문으로 전달했다면 scripts/office_orca_dispatch.py:56의 키 검증에서 유효하지 않은 입력으로 거부된다. 이 저장소에서 해당 발신 액션 구현을 찾지 못했으며 변환 후 실제 HTTP 요청 본문도 미확인이다.
- _dispatch:255–256의 validate가 선행한다. 이후 지휘자 검사, 같은 ID에 다른 내용·호출자 충돌 409, 승인 접수 202, 런타임 장애 503 경로와 400 입력 검증을 구분한다. 당시 HTTP 400의 정확한 거부 분기는 확인 필요로 남는다.
- 브리지 로그 73431–32행에서 GET /api/orca/approvals 404, GET /api/approvals 200도 관측됐다. 같은 조회로 간주하거나 출동 400의 원인으로 합치지 않는다.

## 운영 반영 및 남은 항목

이번 문서 업무는 진단 기록만 수행했다. 당시 거부 분기 확정 전 운영 코드 변경·운영 전환·출동은 보류한다. 원 요청이 확정되기 전에는 task_ 접두사를 추가하여 전송하지 않는다. 현재 job_b17daf03b796 running이므로 유휴 전환 조건도 현재 충족되지 않는다. 전환 전후 누락 0건 대조, 신규 코덱스 실제 completed, 다른 3사 완료, 본인 승인·재개 및 실물 폰 본인 탭과 원본 오르카 피드는 확인 필요다. 신규 기능 또는 화면 적용 완료를 보고하지 않는다.
