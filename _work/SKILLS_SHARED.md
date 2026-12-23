# PC 협업사무실 공용 스킬표

2026-12-11 작업 이력 복원 및 동시 작업 상태 점검 기준이다. 공용 스킬 원본은 `~/.agents/skills/`에 있다.

| 작업 | 담당 | 읽은 스킬과 기준 | 산출물 | 합격 조건 |
| --- | --- | --- | --- | --- |
| 작업 저장·복원, 목록과 라이브 API, 데스크톱 무대 표시 | 코덱스 서버 담당 · 솔 6.2 높음 | `astra-playbook/SKILL.md`, `claudex-route/SKILL.md`, `astra-playbook/references/quality.md` | `scripts/pc_office_server.py`, `desktop/stage/{stage,console,roster}.js` | 완료 결과 조회, 재시작 중단 구분, 200건 보관, 여러 작업의 좌석과 초점 작업 응답 수가 실제 상태와 일치 |
| 독립 회귀 검사 | 코덱스 검증 담당 · 솔 6.2 중간 | `astra-playbook/SKILL.md`, `claudex-route/SKILL.md` 기준으로 임시 데이터에서 검증 | `scripts/test_office_reliability.py`, `scripts/test_office_bridge.py`, `desktop/tests/stage_logic.test.js`, 검증 보고서 | 기준 커밋의 재현과 수정 후 결과를 대조하고 임시 브리지의 API와 화면을 검사 |
| 통합 판정 및 운영 반영 검토 | 코덱스 지휘자 | `astra-playbook/SKILL.md` 검증과 인계 기준 | 통합 보고 | 지정 작업장·근거·운영 반영 여부 확인 |

## 2026-12-12 회장 인계와 회의 취소

| 작업 | 단독 담당 | 스킬 원본 및 기준 | 산출물 | 검증 |
| --- | --- | --- | --- | --- |
| 발언 근거가 있는 회장 인계 | 코덱스 아스트라 6.2 · 높음 | `~/.agents/skills/astra-playbook/SKILL.md`, `~/.agents/skills/council-loop/SKILL.md`, `council-loop/references/protocol.md` | 작성자 코드와 단위 시험 | 인용 출처, 대가, 시간·횟수 제한, 실패 및 생략 표시 |
| 어댑터와 자식 프로세스 취소 | 코덱스 아스트라 6.2 · 매우 높음 | 같은 플레이북·회의 스킬 및 러너·사무실 취소 코드 | 취소 코드와 수명 시험 | 러너·어댑터·후손 종료 및 완료한 턴 보존 |
| 설치·문서·통합 회귀 | 코덱스 아스트라 6.2 · 높음 | 같은 플레이북·회의 스킬·발언 규약 | 회의 스킬 문서, 설치 해시, 독립 시험 기록 | 설치본 및 독립 복제본의 사무실 시험, 가짜 인계 재현, 보호 파일 76개 대조 |

## 2026-12-12 회장 인계 선택지 누락 검증

지휘자 · 코덱스 지피티 6.2 아스트라 높음

| 업무 | 단독 담당 | 스킬 원본 및 기준 | 산출물 | 검증 |
| --- | --- | --- | --- | --- |
| 인계 작성 결과의 선택지 누락 방지 | 코덱스 수정 담당 · 지피티 6.2 솔 중간 | 공용 `astra-playbook/SKILL.md`, `council-loop/SKILL.md`, `council-loop/references/protocol.md` | 러너 정본과 단위 시험 | 원발언의 대안 누락을 재현하고 수정된 인계에서 누락이 드러나는지 확인 |
| 실제 회의 실행과 원자료 확인 | 코덱스 실호출 담당 · 지피티 6.2 솔 중간 | 같은 플레이북·회의 스킬과 발언·실행 규약 | 실제 회의 결과와 확인 기록 | 토론과 작성 호출 수, 종료 원인, 응답 모델 관측값, 인용과 선택지 대조 |
| 공용 설치 및 두 PR 갱신 | 코덱스 배포 담당 · 지피티 6.2 솔 중간 | 같은 플레이북·회의 스킬과 발언 규약 | 설치 해시, 브리지 회귀 결과, PR 본문 | 공용 정션 4개와 보호 파일 대조, 설치 자체 시험 및 두 러너 경로 비교, PR 커밋 확인 |

## 2026-12-13 검객 무대 피날레 섬광 수정

| 업무 | 단독 담당 | 입력과 적용 스킬 | 산출물 | 합격 기준 |
| --- | --- | --- | --- | --- |
| 검객 피날레 효과 수정 | 코덱스 솔 6.2 중간 | `desktop/stage/`, 공용 `claudex-route/SKILL.md` | `world_ken.js`, `stage3d.css` | 섬광 최대 40%·0.35초, 블룸 최대 1.3·1.2초, 노출 유지 |
| 화면 판정과 브랜치 전달 | 코덱스 지휘자 | 공용 `astra-playbook/SKILL.md`, 목업 하네스 | 피날레 스크린숏과 검수 기록 | 인물·도장·해를 확인하고 원격 브랜치 커밋 대조 |

## 2026-12-16 워치독 P0

| 업무 | 단독 담당 | 입력과 공용 스킬 | 산출물 | 합격 기준 |
| --- | --- | --- | --- | --- |
| 공개 점검, 작업 중 재시작 차단, 배너 수정 및 격리 시험 | 코덱스 6.2 솔 · 중간 | `scripts/bridge_watchdog.ps1`, `scripts/pc_office_server.py`, `astra-playbook/SKILL.md`, `claudex-route/SKILL.md` | 패치와 시험 보고서 | ngrok 안내문 오판 해소, 실행 중인 작업 보호, 배너의 인증값 접근·출력 제거 |
| 최종 검수 | 덱스형 | 같은 소스와 시험 결과 | 변경 파일과 검증 결과 | 실터널 헤더 유무 비교, 재시작 차단 경로 대조, 운영 반영 범위 명시 |

## 2026-12-16 오뜨 직조소

| 업무 | 담당 | 스킬 | 산출물 | 확인 기준 |
| --- | --- | --- | --- | --- |
| 브릿지 프리셋 전환, 실행 기록 대조, 보드 게시 | 기존 브릿지 세션 · 코덱스 6.2 아스트라 높음 | astra-playbook, claudex-route | council.config.json, 실행기 및 검사 결과 | 모델 거부 시 중단, 새 세션의 실제 모델·강도와 보드 본문 재확인 |
| 오뜨 직조소 테마 설계·구현·화면 검수 | 새 프리셋 세션 · 코덱스 6.3 아스트라 울트라 | astra-playbook, design-taste-frontend, verification-before-completion | scripts/office_ui, 조립된 브릿지 화면 및 검증 증거 | 테마 전환·추가 좌석·실제 작업 시간 및 상태·모션을 사용자 화면에서 확인 |

## 2026-12-16 브릿지 자동 고용과 공용 프리셋

스킬 원본은 `C:/Users/YongMin/.agents/skills/astra-playbook/SKILL.md`와 `C:/Users/YongMin/.agents/skills/claudex-route/SKILL.md`다.

| 업무 | 단독 담당 | 산출물과 범위 | 합격 기준 |
| --- | --- | --- | --- |
| 브릿지 정책 구현 | 코덱스 6.2 솔 중간 | 브릿지 요청 처리·오케스트레이션 정책과 회귀 검사 | 승인된 업무 범위 내 자동 고용, 모호할 때 상위 배정, 제미나이 이미지 모델과 추론 모델 지정 |
| 공용 모델 프리셋 | 코덱스 6.2 솔 중간 | 공용 모델 기본값·기본값 문서·모델 검사 | 새 프리셋은 6.3 아스트라 높음, 기존 명시 설정 보존 |
| 기존 작업·보드 조사 | 코덱스 6.2 솔 중간 | 기존 작업 결과·보드 원문·운영 버전 읽기 전용 대조 | 기존 작업의 실제 결과, 게시 위치, 재시작 제약 확인 |
| 설정 설계·검수 | 코덱스 6.3 아스트라 울트라 | 적용 경로와 권한 경계, 변경분 판정 | 요청 처리 경로·예외·검사 근거 대조 |
| 통합·인계 | 현재 브릿지 지휘자 | 통합 판정·보고서·지정 보드 답글 | 커밋·운영 상태·보드 수신 대조 |
| 지정 이미지 API 연결 | 코덱스 6.2 솔 중간 | 이미지 호출 도구·무과금 단위 검사 | 이미 승인된 실제 생성 요청에서 모델 버전과 이미지 응답 확인, 기존 파일 보존 |

## 2026-12-16 브리지 최종 기술 검수

| 업무 | 단독 담당 | 공용 스킬 | 산출물·확인 |
| --- | --- | --- | --- |
| 멱등·대기·상태·미디어·모델·배포 보호 수정 및 기술 검수 | 코덱스 지피티 6.3 아스트라 울트라 | astra-playbook/SKILL.md, astra-playbook/references/quality.md, claudex-route/SKILL.md | [기술 검수서](reports/2026-12-16/codex_bridge_final_review.md)와 격리 화면 5장. 운영 반영은 지휘자 담당 |

## 2026-12-16 브리지 브랜치 병합

| 업무 | 단독 담당 | 공용 스킬 | 산출물·확인 |
| --- | --- | --- | --- |
| main과 codex/bridge-dec16의 충돌 해결과 격리 시험 | 코덱스 병합 담당 | astra-playbook/SKILL.md, astra-playbook/references/quality.md, claudex-route/SKILL.md | [병합 판정](reports/2026-12-16/merge-decisions.md), 양쪽 기능, 순차 러너의 실제 자식 명령, 과거 멱등 지문 검증 |

## 2026-12-17 총괄셰프 1-B

공통 기준은 `astra-playbook/SKILL.md`, `claudex-route/SKILL.md`와 1-A의 설정·이벤트·DAG·저장소·실행기다. 회장 자동 승인 범위에서 코덱스 직원 세 명을 배정했다. 요청 모델은 지피티 6.3 아스트라 높음이다. 엔진은 모델·강도를 지정했고 나머지 두 명은 현재 대화를 상속했다.

| 작업 | 단독 담당 | 산출물 | 합격 조건 |
| --- | --- | --- | --- |
| 실행·배정 | 코덱스 엔진 담당 | engine, executor 취소 신호, test_chef_engine | 승인 후 배정, 큐 복구, 중단, 늦은 결과 무시, 초대 기한 |
| 승인·대화 기록 | 코덱스 톡방 담당 | approvals, talkroom, redact, config, events 및 관련 시험 | 선착 결정, 중복 요청, 가림, 미디어 제한 |
| 감시·저장소 격리 | 코덱스 감시 담당 | watchdog, projects, worktree 및 관련 시험 | 가상 시각 판정, 임시 Git 저장소 재사용과 경계 검사 |
| 최종 검수 | 코덱스 지휘자 | 1-B 검수 기록 | 변경 범위, 통합 시험, 기존 오피스 회귀, 원격 커밋 대조 |

## 2026-12-20 서버 이전 설치팩 2차

| 작업 | 담당 | 적용 스킬 | 확인 범위 |
| --- | --- | --- | --- |
| 설치 스크립트와 운영권 게시, 문서 | 코덱스 단독 | astra-playbook | 임시 저장소 시험, 사전 점검 모의 입력과 파서 검사. 운영 실행 제외 |
| 서버 이전 크로스체크 지적 수정 및 회귀 검사 | 코덱스 단독 | astra-playbook, debugging-and-error-recovery, fp-check, verification-before-completion | 격리된 파일·Git·모의 예약작업과 프로세스 검사. 운영 실행 제외 |

## 2026-12-21 오르카 1단계 조회 전용

공용 원본은 `C:/Users/YongMin/.agents/skills/<이름>/SKILL.md`다. 승인 범위는 보드 top_82b95a70ef 338번이다.

| 작업 | 단독 담당 · 추론 | 스킬과 입력 | 쓰기 범위 | 검증 |
|---|---|---|---|---|
| 브릿지 | 코덱스 6.2 아스트라 높음 | astra-playbook, Phase 0 | scripts/의 office_orca, office_routes, office_callers, pc_office_server 및 어댑터·경로 시험 | 명령 허용 목록, 인증과 비밀 제거, 실측 대조 |
| 인앱 | 코덱스 6.2 솔 중간 | astra-playbook, frontend-design, 스냅샷 계약 | ai-office-mini/의 app.py, index.html, orca.js, orca.css | 화면 설정 저장, 읽기 전용 모드, 장애 분리 |
| 통합 시험 | 코덱스 6.2 아스트라 높음 | astra-playbook, webapp-testing, 위 두 산출물 읽기 | scripts/test_office_orca_ui.py, output/orca-qa/ | 격리 재시작 후 복원, 모바일 캡처, 실측과 장애 구분 |
| 설계와 최종 판정 | 코덱스 지휘자 | astra-playbook, avengers, claudex-route, fable-playbook, verification-before-completion | 배정표, 통합 보고서, 장부와 보드 답글 | 실제 화면과 근거 대조, 운영 반영 범위 구분 |

### 오르카 2단계 · 2026-12-21
공용 원본 C:/Users/YongMin/.agents/skills/ 아래 astra-playbook, avengers, claudex-route, fable-playbook의 SKILL.md를 적용한다.

| 작업 | 담당 | 기준과 검증 |
| --- | --- | --- |
| DB | 코덱스 6.2 아스트라 매우 높음 | 원자적 선점과 재확인 |
| 독립 시험 | 코덱스 6.2 아스트라 매우 높음 | 경합 및 재시작 반례 |
| 화면 | 코덱스 6.2 솔 중간 | 모바일 격리 검사 |
| 유휴 배포기 | 코덱스 6.2 아스트라 매우 높음 | 기록 및 복구 검사 |
| 통합 | 코덱스 6.3 아스트라 높음 | 서버와 앱의 조회 경계 및 최종 판정 |

## 오르카 3단계 승인 기록 통합 · 2026-12-21

지휘자는 코덱스 6.3 아스트라 높음. 승인 근거 14:36 KST, 안건 top_82b95a70ef. 기존 브리지 작업의 종료 후에만 유휴 배포한다. 8770은 보호하며 오르카 실행과 설정 변경은 금지한다. 공용 원본 C:/Users/YongMin/.agents/skills/의 astra-playbook, avengers, claudex-route, fable-playbook, verification-before-completion 기준을 적용한다.

| 담당 | 단독 쓰기 범위 | 입력과 검증 |
| --- | --- | --- |
| 원장 · 코덱스 6.2 아스트라 높음 | scripts/office_approvals.py, scripts/chef/api.py, scripts/chef/approvals.py 및 관련 단위 시험 | 동시 결정, 일회 소비, 신원 차단, 만료, 모의 영수증과 재시작 |
| 화면 · 코덱스 6.2 솔 중간 | ai-office-mini, scripts/test_office_orca_ui.py, scripts/test_office_approvals_ui.py, output/orca3-ui | webapp-testing 기준. 320·375px 대기·빈 상태·장애·알림 중복 |
| 전환 · 코덱스 6.2 아스트라 높음 | output/orca3 | 2단계 안전 배포기, 기준선 대조와 실패 복구, 인증·터널·보드 재조회 |
| 지휘자 | 서버·경로·권한 통합, 통합 검사, 기록과 커밋 | 인증 없는 결정 차단과 125건 회귀, 운영 증거 최종 검수 |
| 서버 경계 검증 · 코덱스 6.2 아스트라 높음 | scripts/test_office_approval_http.py, scripts/test_office_bridge.py | 별도 격리 HTTP에서 승인 전 생성 0회, 승인 후 1회와 재접수 대조 |

운영 8765 자식인 현재 요청과 대기 작업을 중단하지 않는다. 유휴 후 output/orca3/bridge/result.json과 보드 재조회로 확인한다. 본인 인증, 실물 폰, 실제 오르카 영수증은 독립 확인 전까지 미확인이다.

## 오르카 4단계 재개 · 2026-12-21

공통 원본 C:/Users/YongMin/.agents/skills/ 아래 astra-playbook, avengers, claudex-route, fable-playbook과 verification-before-completion을 적용했다. 단건 자동 위임의 [배정과 검사](orca4/PLAN.md)를 따른다.

| 작업 | 코덱스 담당 | 전문 스킬 |
| --- | --- | --- |
| 중지·실행권·원장 회귀 | 6.2 아스트라 높음 | debugging-and-error-recovery, fp-check |
| 폰 인앱과 승인 알림 | 6.2 솔 중간 | webapp-testing |
| 운영 전환과 전후 원장 검증 | 6.2 아스트라 높음 | debugging-and-error-recovery, fp-check |
| 서버 통합과 최종 판정 | 6.3 아스트라 높음 | verification-before-completion |

## 오르카 5단계 · 2026-12-21

[배정표](orca5/PLAN.md). 코덱스 6.2 솔 중간 세 명이 도시와 상태 연결에 frontend-design, 독립 모바일 검증에 webapp-testing을 사용했다. 지휘자는 astra-playbook, avengers, claudex-route, fable-playbook, verification-before-completion 기준으로 통합과 운영 검수를 맡았다.

## 오르카 6단계 · 2026-12-21

[배정표](orca6/PLAN.md). 공용 astra-playbook, avengers, claudex-route, fable-playbook을 따랐다. 재시작 결함은 debugging-and-error-recovery와 fp-check, 화면은 webapp-testing, 최종 대조는 verification-before-completion을 적용했다.

## 오르카 6단계 마무리 · 2026-12-22

[배정표](orca6finish/PLAN.md). 지휘는 astra-playbook, avengers, claudex-route, fable-playbook, 결정·출동·전환은 debugging-and-error-recovery, fp-check, verification-before-completion, 화면·독립 검증은 webapp-testing을 사용했다.

## 오르카 359번 출동 거부 진단 · 2026-12-22

[배정표](orca359/PLAN.md). 공용 스킬 원본 astra-playbook, avengers, claudex-route, fable-playbook, debugging-and-error-recovery, fp-check, verification-before-completion 기준으로 운영 한다.

| 담당 | 지정 모델·강도 | 전담 업무 및 산출물 |
| --- | --- | --- |
| 지휘자 | 현재 대화 | 근거 통합·판정·보드 보고 |
| reject | 코덱스 6.2 솔 중간 | 출동 검증·격리 회귀, output/orca359/validation/ |
| records | 코덱스 6.2 솔 중간 | 원장과 런타임 대조, output/orca359/runtime/ |
| report | 코덱스 6.2 솔 중간 | 계획·진단·검토 및 협업 장부 |

모델과 강도는 배정값이다. 실제 요청 본문이 확인되기 전 수정·배포·재출동 보류.
