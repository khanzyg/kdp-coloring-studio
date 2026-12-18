읽은 스킬 — astra-playbook, threejs-scene-setup, gsap-core, pixelfx, game-feel, design-taste-frontend, verification-before-completion. threejs·gsap 단일 이름은 없어 해당 세부 스킬을 참조했다. 지정 모델은 코덱스 지피티 6.3 아스트라, 실제 세부 모델·추론 강도는 미확인.

# P2-S9 통합 톡방 · 2026-12-18 KST

코덱스가 t9 범위만 구현·자체 시험했다. 기준은 docs/03-plans/2026-12-17-uiux-master-spec.md:201–243이다. 셰프 컴포넌트의 입력·포커스·저동작 설정을 유지했고 3D 및 별도 효과 의존성은 추가하지 않았다.

**판정** 모듈과 격리 시험 통과. 저장된 메인 화면에는 아직 미연결이다. t7에서 ai-office-mini/index.html의 chef.css 다음에 talkroom.css를, chef.js 앞에 talk-schema.js와 talkroom.js를 순서대로 연결해야 한다. 이후 총괄셰프의 오른쪽 열 또는 모바일 하단 톡방에서 진입한다. chef.js:605–606,1027–1049,3012가 마운트와 작업 선택을 담당한다. 기존 승인 카드만 결정 권한을 갖는다.

## 구현 근거

- ai-office-mini/talkroom.js:16–137,480–570. p2-s9-1의 mount/unmount/refresh/setJob/setTab/getTab/diagnostics, 중복 마운트 거부, 숨김 감지와 요청 중단, 소스별 재개. 10초 제한, Retry-After 우선, 대체 간격 5·15·45·120·300초에 ±20% 지터.
- ai-office-mini/talk-schema.js:57–178 및 talkroom.js:139–218,312–368. 기존 office.talk.v1 정규화·정렬·병합을 재사용했다. 보드·셰프 대화/이벤트·작업·우체통을 합치며 200개까지 DOM에 유지한다. 승인대기는 pending만 표시한다. 진행 중인 보드가 하나면 자동 선택하고 여러 개면 상단에서 안건을 고른다.
- talkroom.js:25–43,370–485. 답장이 최우선이다. 불명 멘션은 칩 선택까지 보류하고 일반 글은 현재 보드로 보낸다. exec 답장은 해당 작업의 셰프 큐로 보낸다. 명시적 양쪽 지정은 보드 저장 후 원본 ID를 IndexedDB에 남겨 우체통만 재시도할 수 있다. 셰프 지시에는 현행 프록시가 받는 작업·본문·멱등 키를 쓴다. 셰프 원문 답장 연결의 서버 영속화는 미확인이다.
- ai-office-mini/talkroom.css:19–36,50,71–92. 헤더 52px, 가로 스크롤 탭 44px, 말풍선 최대 82%, 대상 칩 28px, 입력 16px·1~5줄, 전송 44×44px, 하단 safe-area.
- ai-office-mini/app.py:3975–4050은 읽기 전용 gog 시트 조회, 프로세스 내 90초 캐시, 429 쿨다운과 이전 행 반환을 담당한다. 외부 행은 trusted=false, kind=chat이다. 헤더에서 시각·발신·본문·origin_uid를 찾으며 미인식 시 시각 A·발신 B·본문 D를 가정했다. 참고용 /workspace/mailbox-mini/app.py가 이 환경에 없고 운영 시트의 실제 열 배치는 미확인이다.
- app.py:4100–4122. 기존 sync 내부에서만 호출하던 jobs·events를 별도 GET으로 노출했다. 기존 허용 목록과 변환기, 작업 8건·이벤트 60건·승인 6건·대화 40건 한도를 유지한다. 보드 프록시 app.py:3110–3133과 scripts/office_board.py:275–325의 작성자별 멱등 처리는 변경하지 않았다.

## 우체통 소비자 인계

app.py:4052–4098이 DATA_DIR/talk-outbox.sqlite3의 outbox 테이블을 관리한다. POST /api/talk/outbox는 같은 키와 같은 내용에 기존 행을 반환하고 내용이 다르면 409를 반환한다. GET은 대기 중인 최근 100건 이내, 직렬화 약 170KB 이내의 화면용 목록이다.

```json
{"id":"행 고유 ID","idempotency_key":"발신 클라이언트 키","target":"mailbox","text":"본문","reply_to":null,"origin_uid":null,"created_at":"ISO 8601","status":"queued"}
```

뭉치 또는 스케줄러는 파일에서 target='mailbox' AND status='queued'인 행을 rowid 오름차순으로 읽는다. 단일 소비자가 idempotency_key로 기존 배달을 확인하고 우체통에 한 줄만 추가한다. 답장은 reply_to, 양쪽 지정은 origin_uid 값 board:bm_…를 함께 보존한다. 실제 배달을 확인한 뒤에만 status를 sent로 바꾼다. 응답 유실 시 동일 키의 배달 여부를 먼저 대조한다. 미니앱은 시트에 쓰지 않는다. 실제 소비자와 시트 배달은 이번 범위 밖이며 적재는 배달 완료를 뜻하지 않는다.

## 실측과 재현

같은 폴더의 [원문](measurements.txt), [390×844](talk-390.png), [1440×900](talk-1440.png)을 참조한다. 작업 트리 루트에서 다음 명령으로 검증한다.

```powershell
python -B -X utf8 _work/reports/2026-12-18/p2/s9/verify.py
node _work/reports/2026-12-18/p2/s9/verify.cjs
```

| 항목 | 관측값 | 판정 |
|---|---|---|
| 구문 | python -B -m py_compile ai-office-mini/app.py 종료 0, 두 JS node --check 통과 | 통과 |
| 저장 | 동일 키 10회씩, SQLite 1건·BoardStore 1건. 아웃박스 내용 변경 409 | 통과 |
| 읽기 | 모의 시트 2회 조회에 gog 호출 1회, 429 재시도 17초 및 이전 행 유지 | 통과 |
| 병합 | 원본 100건과 반복 100건, 에코·미러 각 1건에서 결과 100건, 중복 0·역전 0 | 통과 |
| 화면 | 크롬 159.0.8154.59, 두 해상도에서 탭별 6·5·1·1·1건, 높이 전부 44px, 전송 44×44px, 입력 16px, 최대 말풍선 비율 각각 66.7%·73.1% | 통과 |
| 라우팅 | 말랑은 아웃박스, 덱스·4대장은 보드, 셰프 승인 문구는 talk만 호출, 우체통 답장은 멘션 무시, 양쪽은 보드 후 미러. 불명·IME 전송 0건 | 통과 |
| 장애 | 503 후 같은 ID로 두 글 순차 전송, 429 2초 지정 시 250ms에 1회·2350ms에 2회. 숨김 중 비활성 및 복귀, 260건 이상에서 DOM 200건과 첫 글 스크롤 확인 | 통과 |

브라우저에서는 실제 index.html 응답에만 로딩 태그를 삽입해 t8 chef.js와 연결했다. 네트워크 응답은 픽스처다. 첫 시험에서 검증기의 정적 파일 규칙이 three.min.js를 누락해 수정한 뒤 두 화면 모두 페이지 오류 0건이었다. 기본 파이썬에 Flask가 없어 요청·응답을 대역으로 두고 실제 라우트 함수와 메모리 SQLite, BoardStore를 실행했다. 운영 Flask HTTP·PC 브리지·실제 시트·휴대폰·교차검수는 미확인이다. 8765·8770과 기존 데이터에 접근하지 않았다. t7 연결 후 r1·r2에서 실화면과 전송 경계를 검토해야 한다.
