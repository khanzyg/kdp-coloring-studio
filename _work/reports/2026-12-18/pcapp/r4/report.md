읽은 스킬은 아스트라 플레이북(astra-playbook, 검증과 복구 포함)과 코드 검수(code-review-and-quality)다. 요청 모델은 지피티 6.3 아스트라다. 실제 세부 모델·추론 강도는 미확인이다.

# PC 통합 톡방 S3 재검수 · 2026-12-18

**판정은 pass다.** 기존 차단 6건 모두 재현 조건에서 해소됐다. 추가 차단 회귀는 발견하지 못했다. 아래 두 권고는 비차단이다.

검수자는 코덱스다. 제미나이의 f2 수정본을 읽기 전용으로 대조했다. 화면 진입 경로는 뭉치 오뜨 직조소의 총괄셰프 모드에서 통합 톡방 탭이다. 이번 판정은 코드와 모의 동작에 한정한다.

HEAD 3e3da88. 이전 job_4aa8eb4e511a의 r3/review.json과 현재 f2/report.md 대조. 이전 작업트리 대비 UI 조각 변경은 chef-core.js, chef-talkroom.js, chef-unified-talk.js, office-talk-schema.js, office-talk-supersede.js 5개.

- 기준 판정은 `../../../job_4aa8eb4e511a/worktrees/shared/_work/reports/2026-12-18/pcapp/r3/review.json`에서 읽었다.
- 수정 보고는 `_work/reports/2026-12-18/pcapp/f2/report.md`에서 확인했다.
- 결과 파일은 `_work/reports/2026-12-18/pcapp/r4/review.json`과 같은 폴더의 `report.md`다. 기계 판정 파일에 대상 해시와 코드 위치를 기록했다.

## 직접 재현

Node v24.19.0 vm. 기존 시험의 makeEl 모의 DOM 요소를 재사용하고 별도 입력과 단언으로 실제 JS 조각을 실행. 통신, 저장소, 파일 읽기, 작업 선택 연결부를 모의 처리. 15초 주기는 실제 session.list 콜백을 직접 호출. 실서버 요청 없음.

| 항목 | 판정 | 입력과 관측값 |
| --- | --- | --- |
| R3-1 | 통과 | 같은 승인 ID의 pending·granted 이력과 중복 이벤트, pending 이력의 expired·rejected 최종 상태, 이력 없는 실제 pending을 혼합했다. 상태는 granted, expired, rejected, pending이다. 승인대기 1건, 최종 상태 3건만 남기면 0건. |
| R3-2 | 통과 | 9번의 talk, events, state를 보류하고 이전 답장을 선택한 채 8번을 열었다. 3개 요청 신호 모두 중단되고 답장이 해제됐다. 목록 복귀 후 중단을 무시한 9번 응답을 풀어도 8번 상세만 남았다. @셰프 POST /api/chef/talk의 job_id도 job_000000000008이다. |
| R3-3 | 통과 | 전송 캐시와 보드 행을 비우고 author.id=pc 글을 다시 조회했다. role=user, 내 지시 1건, 본문 @4대장 PC확인. 별도 회귀 시험의 caller_trusted=false 위장은 agent. |
| R3-4 | 통과 | r3 원본 9개 작업에 1번과 7번의 대기 승인 각 1건을 넣었다. 1·3·5번이 승계 완료로 접히고 탭 순서대로 7,7,0,0,1건. 스레드별 미독 1건 입력 시 작업 스레드 6개, 안읽음 6. 회귀 시험의 9개 작업과 보드 글 1건도 전체 7, 4대장 7. |
| R3-5 | 통과 | both 전송 후 보드 m2 성공, 우체통 503. clientMessageId 없는 보드 재조회 후에도 우체통 전송 실패 표시와 다시 보내기 버튼 1개 유지. 클릭 후 보드 POST 총 1회, outbox POST 총 2회. 두 outbox 요청 본문 동일, 최초 보드 키 유지, origin_uid=board:m2. 큐와 버튼 모두 0. |
| R3-6 | 통과 | chef:view로 kitchen 전환 후 통합 채널 비활성. SSE 정상 조건에서 15초 목록 콜백 및 renderTalkroom 호출 시 threads 0회. jobs와 checkChefBoot 호출 유지. talk 복귀 즉시 threads 2회. 재전환에서도 동일. |
| 단독 라우팅과 기존 기능 | 통과 | @말랑 단독은 /api/talk/outbox와 target=mailbox. @4대장 단독은 /api/board/topic/messages. 응답 유실 후 같은 clientMessageId 및 본문 재전송, 성공 후 큐 0. 8번 상세 타임라인과 목록 복귀, 새 작업 작성기, 모의 PNG 첨부 1개, 빠른 전략 전환과 지시 복귀 시 첨부 버튼 비활성 및 활성 확인. |

## 회귀 검사

- `python -B scripts/build_office_ui.py --check` 결과는 [같음]이다. 자바스크립트 19개 모두 `node --check`를 통과했다. 조립된 메인 스크립트 파싱도 통과했다.
- 아래 파일을 각각 `python -B`로 실행했다. 총 40개 시험이 통과했고 5개 프로세스 모두 종료 코드 0이었다. 하위 스레드 예외는 아래에 따로 기록했다.

| 파일 | 시험 수 |
| --- | ---: |
| `scripts/test_office_ui_talk.py` | 9 |
| `scripts/test_office_ui_build.py` | 4 |
| `scripts/test_office_panel_layout.py` | 5 |
| `scripts/test_office_hardening.py` | 16 |
| `scripts/test_office_routes.py` | 6 |

서버 3개 파일의 HEAD 대비 차이는 없다. 작업트리에서 `__pycache__`와 `*.pyc`는 각각 0건이다. 산출물 코드를 수정하지 않았다.

## 비차단 권고

- **R4-N1 · 톡방 복귀 시 스레드 목록 중복 조회** — 목록 상태에서 복귀할 때 limit=50과 기본값 50인 요청이 각 1회 발생한다. 주방 조회는 0회다. 복귀 시 동일한 목록 조회를 한 곳에서 처리하거나 진행 중인 요청을 공유한다.
- **R4-N2 · 기존 동시 쓰기 시험의 하위 스레드 예외가 unittest 결과에 반영되지 않음** — 첫 실행 WinError 5 출력 6건. threading.excepthook으로 재확인한 실행에서 os.replace의 PermissionError 4건, 시험 16건 OK. 두 파일 모두 HEAD와 동일하고 r3에도 기록된 현상이다. 서버 별도 검토 시 하위 스레드 예외를 수집해 단언하고 Windows 동시 교체 동작을 확인한다.

## 확인 범위

실제 브라우저 화면·스크린샷, 한글 IME, 인증, 영속 저장, 첨부 업로드, 전략 실행, 실서버 송수신은 이번 재검수에서 확인하지 않았다. 8765·8770 재시작 또는 종료, git push, 추가 AI 호출 없음. f2의 브라우저 관측값은 이번 직접 검증 결과에 포함하지 않았다.
