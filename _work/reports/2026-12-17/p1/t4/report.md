읽은 스킬 — astra-playbook, threejs-scene-setup, gsap-core, pixelfx, game-feel, design-taste-frontend, verification-before-completion. 코덱스 지피티 6.3 아스트라 지정, 실제 세부 모델·추론 강도 미확인.

# P1-S4 톡 계약과 재전송 복구

2026-12-17 KST · job_41c91d524952 · t4 · 담당 코덱스 단독 구현 및 자체 시험. 독립 교차검수 대기.

[정본 명세](../../../../../docs/03-plans/2026-12-17-uiux-master-spec.md) §6-1·§6-4·§8 항목 4·5 및 §9 적용. 명칭이 정확히 threejs, gsap인 폴더는 없어 설치된 세부 스킬의 적용 범위를 확인했다. 이 단계는 데이터 계약만 다룬다. 3D·모션·화면 효과와 three 버전은 변경하지 않았다.

**엔진 자체 시험 통과 / 화면 미연결.** 8765·8770을 재시작하거나 종료하지 않았다. 8765 보드 변경은 이 버전을 배포한 다음 재기동 때 적용된다. 미니앱 프록시도 별도 배포·재기동이 필요하다. 운영 API, 휴대폰 화면, 스크린샷은 미확인이다.

## 연결 지점

- [talk-schema.js](../../../../../ai-office-mini/talk-schema.js)에서 브라우저 전역 `OfficeTalk`과 CommonJS를 제공한다. `OfficeTalk.normalize("board", message, {topicId})` 또는 `OfficeTalk.normalize(row)`로 한 건을 변환한다. `OfficeTalk.merge({board, chef, exec, mailbox})`에는 각각 배열을 넣는다. 소스가 표시된 혼합 배열도 받는다. 입력에는 원본 ID와 작성 또는 수집 시각이 필요하다.
- 보드 원본 ID, 셰프 event_id, 실행 job_id, 우체통 행 번호를 보존한다. 소스별 순번을 쓴다. 동일 ID, 원본과 origin_uid 사본, 60초 이내 clientMessageId 에코를 합친다. 전송 중인 글을 서버 확정본으로 교체한다. 정렬은 유효시각, board·chef·exec·mailbox 순, seq, id 순이다.
- 5분을 초과한 차이만 수집 시각으로 정렬하며 `clockSkew`와 `timeLabel`에 시각 불일치를 표시한다. §8의 우체통 타임스탬프 기준은 미확인이다. 수집 시각이 없으면 작성 시각을 대용해 차이를 검출할 수 없다. 우체통 어댑터는 첫 수집 시각을 보존해야 한다. 우체통과 말랑이 글은 trusted가 false이며 지시·승인으로 승격하지 않는다.
- [office_board.py](../../../../../scripts/office_board.py)에서 일반 글 POST의 같은 안건·작성자·clientMessageId를 기존 잠금 안에서 확인한다. 같은 요청은 최초 201 응답과 메시지를 돌려준다. 본문·답장 대상 변경은 409다. 키가 없으면 종전 동작을 유지한다. 멱등성은 보드에 보관된 글에 한한다. 기존 한도는 안건당 최근 400건이다.
- [app.py](../../../../../ai-office-mini/app.py)의 `/api/pc/board/message` 및 `/api/pc/board`에서 키와 메시지 ID를 전달한다. `/api/chef/dispatch`는 phone_ai에 both를 허용한다. 담당자 목록 CHEF_AGENTS는 기존 네 명을 유지한다.
- `GET /api/chef/talk?job_id=...`는 기존 messages·last_event_id를 유지하고 정규화된 talk 배열과 schemaVersion을 추가한다. 서버는 기존 필터를 거친 본문·미디어로 파이썬에서 변환한다. 잘못된 이벤트 ID·시각은 정규화 배열에서 제외한다. 셰프 POST는 clientMessageId를 idempotency_key로 넘겨 응답에 되돌린다. 현재 talkroom.py의 조회 행에는 키가 없어 이때 clientMessageId는 null이다. 전송 응답의 event_id로 연결할 수 있다.

## 재현과 결과

저장소 루트에서 Node 24.19.0, 파이썬 3.12.10으로 실행했다. 각 명령 종료 코드 0.

```powershell
node --check ai-office-mini/talk-schema.js
node _work/reports/2026-12-17/p1/t4/verify_talk.cjs
python -B -X utf8 _work/reports/2026-12-17/p1/t4/verify_proxy.py
```

| 검사 | 기대값과 관측값 | 판정 |
| --- | --- | --- |
| [4소스 합성 입력](verify_talk.cjs) 100건 | ID 중복 3·에코 3·미러 2 제거 후 예상 92개 ID 전부 일치. **중복 0·정렬 역전 0** | 통과 |
| 경계와 신뢰 | 시각 불일치 2건, trusted false 24건. 5분 경계, 60초 및 60.001초, 역순 입력, 재병합 확인 | 통과 |
| [보드 POST](verify_proxy.py) 같은 키 10회 동시 처리 | handle_board 201 응답 10회 동일, 디스크 저장 1건, 타임라인 1건. 재로드 후 재시도도 1건 유지 | 통과 |
| 보드 회귀 | 키 충돌 409, 작성자 분리, 키 없는 글 2건, 기존 답변 멱등성 유지 | 통과 |
| 프록시 함수 | phone_ai=both 전달, agent=both 거부, 보드 키 왕복, 셰프 키 전달, 셰프 7건 JS·파이썬 결과 일치 | 통과 |
| 문법 검사 | node --check 및 python -m py_compile 두 파일 성공. 임시 캐시·시험용 저장소 자동 정리 | 통과 |

로컬에 Flask가 없어 라우트 등록·요청·JSON 응답과 PC 브리지 통신을 시험 대역으로 교체했다. 실제 함수 및 저장 코드를 실행했다. 네트워크 전송과 운영 반영은 검증하지 않았다.

## 검증본 SHA-256

```text
talk-schema.js   B03EC1665B53E1AC5BDE5E16F9300669B023AA07E2C8F2460357072DFC123D49
office_board.py  33BCBAF60F15B52984FF0622E4F4F84462EC29A9087A731C4B147848F9F9009A
app.py           CFC9523B2C0C4FA707C555739A9B0F5987041ED28AFFE82F14C70E9A03B72B37
```

다음 단계는 타 담당자의 독립 교차검수, 화면 연동 시 timeLabel 표시와 우체통 시각 출처 확인, 배포 후 실제 응답 대조다. 기록은 t4 쓰기 범위 안에만 남겼다.
