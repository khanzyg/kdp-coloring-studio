# 오르카 4단계 복구 검수 · 2026-12-21

읽은 스킬은 astra-playbook, avengers, claudex-route, fable-playbook, debugging-and-error-recovery, fp-check, verification-before-completion, webapp-testing이다. [배정표](../../orca4/PLAN.md)의 모델과 강도는 세션 기록과 대조했다. 작업 폴더 밖에는 기록하지 않았다.

## 확인

- 지난 900초 요청이 끝나기 전에 검증 출동이 있었다. 에이전트 응답 ORCA_READ_OK 이후 이전 작업자가 정리했다. 최종 작업은 실패, 출동은 취소, 작업자는 중지, 터미널과 실행권은 해제다. 새 출동 없이 실제 오르카와 대조한 결과는 output/orca4-resume/tests/read-only-reconciliation.json의 불일치 0건이다.
- 실행 명령을 아직 기록하지 않은 예약만 중지 시 원자적으로 해제한다. 명령 의도가 이미 있으면 응답 불명 상태에서 재전송하거나 실행권을 해제하지 않는다. 인증된 지휘자 전용 출동·중지·기존 결정 전달 경로와 조회 피드를 연결했다. 인앱에서 본인 인증 전 쓰기는 차단한다.
- 시험군별 395건 통과. output/orca4-resume/tests/summary.json에 실행 권한 23건의 격리 재검을 포함했다. 첫 실행에서 작업 시간 초과 1건, 첫 격리 복사에서 chef 모듈 누락이 있었다. 셰프 195건 통과 후 임시 instance.lock 정리 경고 8건이 남았다.
- 협업 사무실 > 오르카 > 실행 현황. 승인 알림이 카드를 가려 여러 건을 한 줄로 표시했다. 실제 원장 사본의 화면은 output/orca4/bridge/mobile/preflight-local/20261221-195811-995673/executions-320.png 및 executions-375.png다. 운영 3단계의 공개 읽기 경로는 지휘자·감시자·해제 상태만 확인했다.
- 재개 기준 200건 누락·변경·미확인 0건. 이전 기준선과의 차이는 output/orca4-resume/historical.json에 그대로 있다. 최근 작업 보관 상한으로 조회되지 않는 과거 1건은 개별 GET도 404다. output/orca4-resume/ops/history.py가 보관 회의록과 원본 바이트, 응답 해시의 일치를 재검사한다. 메타데이터는 미확인이다.

## 전환 판정

1. 현재 요청이 8765의 자손이므로 요청 종료 후에만 유휴 전환이 가능하다. output/orca4/bridge/result.json의 대상 커밋·deployed·bridge_verified·trial_execution_verified와 8770 동일성, 설정 불변을 확인한다. 셰프 접수는 종료 잠금을 공유하지 않아 전후 대조한다.
2. output/orca4/records/after-comparison.json의 최근 200건과 output/orca4/ui.json의 공개 브리지 연결 격리 미니앱 증거를 확인한다. 별도 호스팅과 실물 폰은 확인하지 않았다.
3. output/orca4/board-publish.json의 verified와 보드 글 번호를 확인한다. 미확인 시 기존 게시 키를 조회하고 자동 중복 게시나 재출동을 하지 않는다. 5단계는 범위 밖이다.
