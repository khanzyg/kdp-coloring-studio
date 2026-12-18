# P3-S12 보고 — 말풍선 정제 + office.talk.v1 id 공유 (클로드 · claude-fable-5-2)

읽은 스킬: 없음(시간 제한 800초 안에서 스킬 본문을 열지 않고 정본 계약·기존 코드 기준으로 작업). ponytail 모드만 적용.

판정: **엔진·DOM 훅 완료 / 실기 화면 확인 미확인** (headless Chromium 스크린숏을 찍지 못했다).

## 1. 한 일 (파일:줄)

| 파일 | 줄 | 내용 |
| --- | --- | --- |
| `ai-office-mini/office-bubble.js` (신규) | 전체 | `window.OfficeBubble = {clean(text, opts), version, NEUTRAL}` · Node `require` 가능 |
| `scripts/office_talk.py` | 파일 끝 `bubble_summary` | 같은 규칙의 Python 판 |
| `scripts/pc_office_server.py` | 138, 3110, 3136 | `bubble_summary` import · agents[].`talk_id`(`exec:<job_id>`) · bubble 생성부만 교체(`_first_line` 본체와 다른 호출처 2102·3239는 그대로) |
| `ai-office-mini/app.py` | 2489 `_bubble_summary`, 2523, 2540 | `_pc_agents` bubble 정제 · `job_id`·`talk_id` 추가 |
| `ai-office-mini/talkroom.js` | 67~69, 212, 301~302, 353 | `live` 채널(10초) · 버블 `data-talk-id` · 새 id 진입 하이라이트 |
| `ai-office-mini/chef.js` | 1604 `talkIdOf`, 1645 | `#ckFeedList` 각 행 `data-talk-id="chef:<event_id>"` |
| `ai-office-mini/talk-schema.js` | normalize 위 주석 | 계약 주석만 추가(동작·필드 변화 없음) |

app.py 는 단독 배포라 `scripts/` 를 import 하지 못해 정제 블록이 두 벌이다. 어긋나지 않게 세 구현(JS 1 + Python 2)을 `bubble_cases.json` 한 벌로 같이 검사한다.

### 정제 규칙
- 코드펜스 블록은 통째로 버림. 인라인 백틱은 기계 토큰(`=`, `pid`, 경로, 숫자 3자리 이상)이면 버리고 낱말이면 알맹이만 남김.
- 줄 단위로 버리는 것: `===`·`---` 구분선, `pid=`, JSON(`{`/`[` 시작), `key=value` 한 줄, 타임스탬프·로그 머리, 트레이스백 줄, 경로가 절반 이상인 줄, 글자 비율 50% 미만인 줄.
- 남은 줄 앞 2줄에서 첫 1~2문장, 100자 이하, 넘으면 `…`.
- 자연어가 하나도 없으면 원문 낱말로 고른 짧은 요지(포트/오류/테스트/변경/파일) 또는 "작업 결과를 정리했어요". 빈 입력은 빈 문자열.
- 민감 키워드 가드: app.py 는 **정제 전 원문**으로 `_safe` 를 보고 걸리면 `PC_LOCKED` (정제가 낱말을 지워 가드를 통과시키는 일을 막음). `PC_LOCKED` 문구 자체는 정제를 지나도 그대로다.

### 정제 전/후 (test_bubble.js 실측 출력)

| 원문 | 결과 |
| --- | --- |
| `` `=== A. ports ===` `8765 pid=31388` `8770... `` (2026-12-18 02:09 캡처) | 포트 상태를 확인했어요 |
| `=== 1 gog ===` (라이브 codex) | 작업 결과를 정리했어요 |
| 세 항목 모두 읽기 전용으로 조회했고, 파일은 하나도 바꾸지 않았습니다. | (그대로) |
| `=== A. ports ===` / `8765 pid=31388` / … / 두 포트 모두 정상으로 떠 있습니다. 재시작은 하지 않았습니다. | 두 포트 모두 정상으로 떠 있습니다. 재시작은 하지 않았습니다. |
| 코드펜스(bash, netstat 2줄) + 브리지는 살아 있어요. | 브리지는 살아 있어요. |
| `## **결론**: 표지 시안 B가 더 낫습니다.` | 결론: 표지 시안 B가 더 낫습니다. |
| `- 목차 40장 확정` / `- 다음은 표지` | 목차 40장 확정 다음은 표지 |
| 표 3행(항목·값 / 구분 행 / 판형·정사각) | 항목 값 판형 정사각 |
| `{"ok": true, "pid": 31388}` | 작업 결과를 정리했어요 |
| 경로 3줄 | 파일 목록을 확인했어요 |
| Traceback 3줄 | 오류 내용을 확인하고 있어요 |
| All three checks passed. Nothing was modified. | (그대로) |
| 🎉 완료했어요! | (그대로) |
| 🔒 민감 키워드 — PC 화면에서 확인 | (그대로) |
| `` `clean` 함수를 추가했고 테스트도 붙였습니다. `` | clean 함수를 추가했고 테스트도 붙였습니다. |
| 선 굵기는 3.5pt 로 맞췄습니다. 300dpi 도 확인했어요. | (그대로 — 소수점에서 안 끊김) |
| 130자 넘는 한 문장 | 100자, `…` 로 끝남 |
| `status=ok` / `elapsed: 12.4` / `tests passed` | tests passed |
| 타임스탬프 로그 2줄 | 작업 결과를 정리했어요 |
| `timeout` | (그대로) |
| 빈 문자열 · 공백만 | 빈 문자열 |

## 2. id 대조

| 화면 | id 를 만드는 곳 | 픽스처 결과 |
| --- | --- | --- |
| 말풍선 | `v5.js:246 makeTalkId(talk_id, job_id)` (t10 소유, 수정 안 함) | `exec:job_abc123` |
| 통합 톡방 live 행 | `talkroom.js:212` → `OfficeTalk.normalize("exec", {sourceId: talk_id …})` | `exec:job_abc123` |
| 셰프 피드 행 | `chef.js:1604 talkIdOf` → `normalize("chef", {event_id})` | `chef:evt-001` |
| 통합 톡방 events 행 | 기존 events 채널 `normalize("chef", …)` + `data-talk-id` | `chef:evt-001` |

- 한 작업의 에이전트 말풍선은 모두 같은 id(`exec:<job_id>`)라, 톡방에서는 **작업당 한 행**으로 묶는다(1명이면 그 에이전트 이름, 여러 명이면 "이름: 문장" 줄로). id 중복 0 계약을 지키기 위한 선택이다.
- live 행 시각은 서버가 주지 않아 **톡방이 그 id 를 처음 본 시각**을 세션 동안 고정해 쓴다. 폴링마다 순서가 흔들리지 않지만, 화면을 새로 열면 그 시점으로 다시 찍힌다.
- 새 id 하이라이트: 160ms(이동+투명도), `prefers-reduced-motion` 이면 투명도만 120ms. `talkroom.css` 가 write_scope 밖이라 Web Animations API 로 넣었다.

## 3. 테스트 결과

| 명령 | 결과 |
| --- | --- |
| `node _work/reports/2026-12-18/p3/s12/test_bubble.js` | 22케이스 통과 · 출력에 백틱/`===`/`pid=` 0 · 길이 ≤100 · id 대조 일치 · 병합 입력 100 → 60행, 중복 0, 정렬 역전 0 |
| `python -B _work/reports/2026-12-18/p3/s12/test_bubble.py` | `office_talk` 22 + `app.py` 22 통과 · `ast.parse` 통과(app.py, pc_office_server.py) |
| `python -B -m unittest scripts/test_office_talk.py scripts/test_office_ui_talk.py scripts/test_chef_talkroom.py` | 46건 OK |
| `python -B -m unittest scripts/test_office_exec_queue.py scripts/test_desk_proxy_worker.py` | 60건 OK |
| `node --check` talkroom.js · chef.js · talk-schema.js · office-bubble.js | 통과 |

새 `__pycache__` 0 (작업 뒤 `find` 로 확인). scripts 전체 테스트 묶음은 돌리지 않았다(위 5개 파일만).

## 4. 미확인 · 남은 것

- **headless Chromium 390/1440 DOM 대조·스크린숏: 미확인.** `data-talk-id` 3곳은 코드와 node 픽스처로만 확인했다. 톡방 5탭·라우팅·아웃박스 회귀는 기존 파이썬 테스트 46건으로만 봤고 브라우저에서 눌러 보지 않았다.
- **`index.html` 에 `<script src="office-bubble.js">` 가 들어갔는지 확인하지 않았다**(t10 소유). 없으면 v5·room3d·톡방 live 는 원문 폴백이지만, 서버 두 곳(PC·app.py)에서 이미 정제하므로 raw 로그는 내려가지 않는다.
- 8765 PC 서버는 재시작 금지라 **실행 중인 서버에는 이번 수정이 아직 반영되지 않았다.** 재시작 전까지 라이브 bubble 은 app.py 쪽 정제(app.py 배포 뒤)와 JS 정제로만 걸러진다.
- 톡방 live 채널은 `api/pc/live` 를 10초마다 한 번 더 부른다(v5 폴링과 별개 요청). PC 가 꺼져 있으면 기존 board 채널과 같이 "일부 대화 연결 지연" 안내가 뜬다.
- 실패한 에이전트의 bubble(`pc_office_server.py:3138`, 오류 문구 80자)은 PC 쪽에서 손대지 않았고 app.py·JS 정제만 지난다.
- `_work/COLLAB_LOG.md` 는 write_scope 밖이라 한 줄을 추가하지 못했다 — 코디네이터가 적어야 한다.
