# STAGE_OVERHAUL_SPEC — PC 무대(Stage) 전면 개편

- 작성: 2026-12-10 18:1x KST · 뭉치(총괄 MC)
- 근거 회의: 공유 안건 보드 `top_7d7db29595` — 4대장 회의 `job_bfa6fdc2ef26`(4/4 성공, 311초) + 뮤즈·키링 보드 답글(seq 20·22)
- 발단: 용민 님 — "이 무대도 갈아 엎어야 되는거 아니냐 지금 완전 무쓸모임 ㅡㅡ … 인앱도 지리게 만드는 뮤즈가 있는데 니들 뭐하는거냐"
- 스크린샷: `attachments/2026-12-10/IMG_7805-dcf65484fa6644f5ba0f94bb97d41b48.jpg`

---

## 0. 한 줄 결론

**무대가 무쓸모인 이유는 비주얼이 아니라 "보여줄 것이 없고 누를 것이 없기" 때문이다.**
서버는 실행 중인 AI의 출력을 한 글자도 흘려보내지 않고(`Popen.communicate()`), 무대는 완료 후 첫 줄 90자만 받아 색만 바꾼다. 그래서 ① **진행 이벤트(계약)** → ② **지휘 IPC** → ③ **5막 상태머신 + 3D 뷰포트** 순서로 갈아엎는다. 비주얼만 먼저 갈면 "예쁜데 여전히 무쓸모"가 된다(4대장 만장일치).

---

## 1. 현재 무대 감사 (코드 실측)

| # | 사실 | 근거 |
|---|---|---|
| 1 | 창 1280×760 별도 렌더러, sandbox, preload는 `stage:snapshot`·`stage:cast` 2채널뿐 | `desktop/main.js:28,401-423`, `desktop/preload.js:6-11` |
| 2 | 캐릭터는 156×196 선형 SVG(원 머리·둥근 사각 몸통·타원 눈) 5개, 원근·재질·그림자 없음 | `desktop/stage/stage.js:154-197`, `stage.css:104-160` |
| 3 | 액터·테이블 클릭 불가 (`pointer-events:none`) → 상세·로그·중지 없음 | `desktop/stage/stage.css:97-98` |
| 4 | 말풍선은 **완료 후** 최종 답변 첫 줄 90자, 실행 중엔 빈 문자열. 무대가 다시 48자로 자름 | `scripts/pc_office_server.py:2078-2084`, `stage.js:238-241` |
| 5 | `chars`도 `finish_agent()`에서 한 번만 기록 → 실행 중 진행률 0 | `pc_office_server.py:1244` |
| 6 | 코덱스·클로드·제미나이는 `Popen.communicate()`로 종료 후 일괄 수신(스트리밍 없음). 그록만 ACP 리더 스레드로 청크 수신 | `scripts/local_council.py:699-710`, `:900-960` |
| 7 | 스냅숏의 `kind`·`kind_label`·`elapsed`·`caller`·`answers`·`errors`·`events`·`studio`·`callers`·`board`·`timeline`·`inbox`를 정규화 단계에서 전부 버림 | `stage.js:51-106` vs `pc_office_server.py:2096-2117` |
| 8 | `kind`를 안 읽어 단건(exec)에도 "OFF AIR 회의 완료"가 뜸 | `stage.js:272-274` |
| 9 | 작업이 없으면 서버가 **최신 작업으로 대체** → 무대는 마지막 완료 상태에 영구 고정, `done_hold_seconds(120)`도 무시 | `pc_office_server.py:2055-2056`, `stage.js:59-65` |
| 10 | 피날레 멱등 원장이 메모리뿐 → 창을 다시 열면 끝난 작업의 콘페티가 또 터짐 | `stage.js:435,517-529` |
| 11 | 출연진 5명 하드코딩. 뮤즈·키링은 호출자 명부에 등록돼 있고 보드 `invited`/`reads`/`participants`에 이미 오는데 무대는 모름 | `stage.js:10-16`, `scripts/office_callers.py:271-294`, `office_board.py:128` |
| 12 | `cast.json`(322줄, 6상태 대사·6큐)은 `blocked` 한 줄만 사용. `pointer-events:none` 때문에 사용자 제스처가 없어 `AudioContext`가 영구 suspended(차임도 안 남) | `stage.js:126,240,509-513`, `main.js:426-432` |
| 13 | 무대 렌더러가 `file://`(origin `null`) → 서버가 origin null을 거부하므로 렌더러 직접 fetch 불가. 모든 쓰기(중지·답글)는 **IPC 경유 필수** | `pc_office_server.py:2400-2407`, `main.js:420-422` |
| 14 | 계약 테스트가 5인 고정·DOM ID 13개·preload 읽기 전용을 단언 → 개편 PR에서 함께 갱신해야 함 | `scripts/test_desktop_stage.py:106-178`, `desktop/tests/stage_logic.test.js:143-169` |

---

## 2. 회의 결과

### 2.1 합의 (전원)
1. **비주얼 단독 개편 반대.** 서버가 실행 중 글자를 흘려야 무대가 생방송이 된다.
2. **5막 상태머신** 하나로 상태·카메라·조명·사운드·문구를 결정한다(IDLE / EXEC / COUNCIL / FINALE / BLOCKED).
3. **3-Zone 지휘 콘솔**: 상단 커맨드 스트립 · 중앙 3D 뷰포트 · 하단 텔레메트리 독(+ 우측 인스펙터 서랍).
4. **IPC 화이트리스트**: 중지·재시도·답글·상세. 토큰은 메인 프로세스에만, 렌더러 0 노출.
5. **좌석은 5+2** — 상시 5명(코덱스·클로드·뭉치·제미나이·그록) + 게스트 2석(뮤즈·키링). "6인"은 숫자가 안 맞는다(4대장+뭉치=5, +뮤즈·키링=7).
6. **취소·상세 대상 작업 고정(job pin)**: 무대가 "최신 작업"을 자동 추종하면 읽던 작업과 중지 대상이 어긋난다.
7. **과거 완료 피날레 재생 금지**(세션 원장을 sessionStorage/파일에).
8. **가짜 진행률 금지** — 서버가 안 주는 수치를 지어내지 않는다.

### 2.2 이견 → 결정
| 쟁점 | 주장 | 결정 |
|---|---|---|
| 스트리밍 먼저? | 클로드·코덱스·제미나이: `agent.progress`를 PR1로 먼저 | **2단계로 분리.** Phase 1(폴링 800ms + rev 델타 + 경과 심박) 먼저, Phase 2에서 실제 스트리밍. 키링 지적("비용 대비 체감은 폴링·델타가 먼저") 수용 |
| 인앱에 이미 타이핑 있음? | 뮤즈: "인앱에서 이미 되는 장면" | **키링 정정 채택**: 인앱도 같은 서버 한계(완료 후 첫 줄). 인앱·PC 동시 개선 대상 |
| 게스트석 배치 | 뮤즈: 접이식 / 키링: 가로 스트립 | **하단 가로 스트립**(세로 3단은 760px에서 넘침) |
| 비주얼 형태 | 클로드: 유리 슬래브 4장 / 제미나이: 홀로-아바타 포드 | **하이브리드**: 유리 포드 안 홀로 아바타 + 포드 앞 유리 HUD 플레이트(모델·경과·글자수·진행바) |

### 2.3 "결정적 한 수" (각자)
- **클로드**: 네 장의 유리 패널에 네 AI 답이 동시에 타이핑되는 순간 — 캐릭터가 아니라 진짜 내용이 주인공.
- **코덱스**: 실제 사건(발언·오류·중지)이 카메라를 움직인다.
- **제미나이**: 중앙 **원근 홀로그램 워룸 코어 + 시그니처 데이터 아크 빔** — 5인·게스트에서 각자 색 빛줄기가 중앙 코어로 수렴하고, 코어 위에 안건·진행 링·모드가 떠 있다.
- **그록**: 실행 중인 그록의 `agent_message_chunk` 꼬리를 말풍선에 올리고, 같은 프레임의 사인을 `job.kind`로 `단건`/`회의`로 가른다(바닥·조명은 그다음).

---

## 3. 무대 V2 설계

### 3.1 레이아웃 (1280×760, 3-Zone)
```
┌──────────────────────────────────────────────────────────────┐
│ 커맨드 스트립 y0..56   MODE 배지 │ 안건 │ 프로젝트 │ ⏱ mm:ss │ ⏹ │ 🔊 │ 📌 │ ▤ │
├───────────────────────────────────────────────┬──────────────┤
│ 3D 뷰포트 y56..636                             │ 인스펙터 서랍 │
│  · 원근 바닥(rotateX 62°) + 볼류메트릭 빔        │ (우 420px,    │
│  · 유리 원탁 + 링                             │  기본 닫힘)   │
│  · 상시 5석 + 발언자 스포트라이트               │              │
│  · 게스트 스트립(우하 y≈596): MUSE · KEYRING    │ 답변 전문·에러 │
├───────────────────────────────────────────────┴──────────────┤
│ 텔레메트리 독 y636..760 (접힘 44 / 펼침 240 오버레이)           │
│  탭: 🖥 라이브 로그 │ 📌 공유 보드 │ ▤ 최근 작업/회의록          │
└──────────────────────────────────────────────────────────────┘
```
- 좌석 좌표(뷰포트 기준, 기존 비율 유지): 코덱스 22%/56% · 클로드 36%/44% · 뭉치 50%/38% · 제미나이 64%/44% · 그록 78%/56%.
- 게스트: MUSE (86%, 78%) · KEYRING (94%, 78%), 112×48 칩. 상태 램프 = `callers[].state`(online 120초 창 / seen / registered).
- 접힌 독에서도 "지금 무슨 작업인지"는 커맨드 스트립에 항상 보인다.

### 3.2 5막 상태머신 — `deriveAct(snapshot, now)` 하나가 결정
| 막 | 조건 | 카메라 | 조명 | 파티클 | 사운드 | 문구 |
|---|---|---|---|---|---|---|
| **IDLE** | 작업 없음 또는 `finished` + `done_hold_seconds(120)` 경과 | 와이드 `scale(.96)` | 콘솔 램프만, 4800K | 먼지 12 | — | `STANDBY · 대기` |
| **EXEC** | `running` & (`kind ∈ {exec, local-run}` 또는 에이전트 1명) | 해당 좌석 인물 컷 `scale(1.22)` + 나머지 `.28` 암전 | 단독 스포트 콘 | 데이터 펄스 24 | `seat_tap` | `SOLO · 단건 지시` |
| **COUNCIL** | `running` & `kind=run` | 오버헤드(`rotateX 46°`) → 와이드 | 3200K 키라이트 + 링 | 필라멘트·링 펄스 | `summon_chime`/`arrive_tick` | `COUNCIL · n/4 응답` |
| **FINALE** | `finished` & `success|partial` (진행 중이던 작업의 전환에서 1회) | 와이드 복귀 850ms | 버스트(성공 aqua / 부분 amber) | 종이·스파크 ≤40 | `finale_burst`+`whoosh` | 회의=`회의록 아카이브` / 단건=`DONE · 지시 완료` |
| **BLOCKED** | 에러·타임아웃 1건 이상 또는 `studio.mc_state=blocked` | 4px 쉐이크 280ms | 코랄 비컨 + 붉은 베일 | 스캔라인 글리치 | `blocked_low` | `BLOCKED · 막힘` + 사유 첫 줄 |

- 톤: 상태 변화는 **같은 방의 조명·카메라 변화**로만. 배경을 갈아치우지 않는다(그록).
- 큐 멱등 키: `job_id:rev:eventIndex` — 재접속·재렌더에도 같은 큐가 두 번 울리지 않게.
- **중앙 홀로그램 코어**(제미나이 안 채택): 링 테이블 위 공중에 지금 안건·`응답 n/4`·모드(COUNCIL/EXEC)를 띄운다. 시안의 `STAGE_V2 // SYNC` 자리에 실제 값이 들어간다.
- `prefers-reduced-motion`: 카메라 고정·파티클 정지, 정보(문구·수치)는 그대로.
- 사운드는 기본 OFF가 아니라 **첫 클릭에서 AudioContext unlock** 후 ON(현재는 영구 잠김). 🔊 토글.

### 3.3 사용법 (무대가 곧 지휘 콘솔)
1. **좌석 클릭 / Enter** → 우측 인스펙터: 상태·요청 모델·적용 여부(`agent.model`)·경과·글자수·에러·**답변 전문**(서버 생략 표시 보존)·`[↻ 재시도]`·`[⏹ 중지]`.
2. **중지**는 반드시 **그 좌석이 속한 jobId**로. 커맨드 스트립의 `⏹`은 "핀 된 작업"만 취소하고, 버튼에 대상 안건명을 붙인다.
3. **하단 독 · 라이브 로그**: `job.events`(job.started / agent.changed / agent.progress / job.finished / job.canceled) + `timeline` 꼬리 40건. 접이식, 새 이벤트 하이라이트.
4. **하단 독 · 공유 보드**: 열린 안건 8개 요약(제목·마지막 글 160자·초대/읽음 표시). 안건 열면 전체 글, PC 명의 답글(`POST /api/board/<id>/messages`). 초대된 안건은 배지.
5. **하단 독 · 최근 작업/회의록**: 최근 20건. 회의록 카드 클릭 → 아카이브.
6. **게스트 칩 클릭** → 그 AI가 마지막으로 쓴 보드 글과 `last_seen_ago`(예: "131초 전 접속").
7. **키보드**: `1~5` 좌석, `Esc` 서랍 닫기, `Space` 일시정지(연출), `F` 전체화면, `M` 음소거.
8. **작업 핀**: 무대는 기본적으로 "지금 도는 작업"을 보되, 사용자가 과거 작업을 열면 핀되어 새 작업이 와도 화면이 튀지 않는다. `LIVE` 배지로 복귀.

### 3.4 비주얼 명세 (기준 시안: §8 Stitch S1/S2)
- 팔레트(`abyss-lumen` 계승): 배경 `#04080f`·`#071722`·`#0b2b35`, aqua `#4ff3e0`, cyan `#35d8ff`, magenta `#ff5fd2`, amber `#ffb86b`, ok `#3ee8b0`, error `#ff6a5e`.
- 에이전트 색: 코덱스 `#2dd4a7` · 클로드 `#fb923c` · 뭉치 `#38bdf8` · 제미나이 `#7c9dff` · 그록 `#c084fc`.
- 공간: `.stage-rig{perspective:980px; perspective-origin:50% 42%}` / 바닥 `.floor-plane{transform:rotateX(62deg)}` + 시안 그리드 / 상단 볼류메트릭 빔 3줄(`mix-blend-mode:screen`) / 유리 원탁(상판·링·스펙큘러 엣지).
- 좌석: `168×220` 다층 SVG(기단·몸·바이저) + 유리 포드 + **HUD 플레이트**(이름·모델·경과·글자수·진행바). 실루엣 폐기.
- 게스트: 반투명 홀로그램 프로젝션(스캔라인·점멸), 상시 5석보다 낮은 높이.
- 파티클은 Canvas 한 장(`#fx-canvas`, DPR ≤1.5, 총 ≤40). DOM 콘페티 제거.
- 성능: 기존 `45fps 미만 2초 → lite` 가드 유지하되, lite에서 **Canvas·색온도·blur만 끄고 콘솔·문자·버튼은 남긴다**(지금은 `.fx-layer`·`.temp-layer`만 끔).
- 스크린샷 판정 기준: 좌석 겹침 0 · 잘림 0 · body overflow 0 · JS 오류 0 · 5막 모두 정보 확인 가능.

### 3.5 Phase 1 / Phase 2 (스트리밍)
**Phase 1 (서버 무수정으로 체감 해결)**
- 폴링: 활성 800ms / 대기 5000ms, `GET /api/live?rev=<n>` → 변화 없으면 `{ok:true,unchanged:true,rev,clock}` 경량 응답.
- `job.rev`·`job.events` 증분만 반영(전체 스냅숏 재수신 금지).
- **심박 타이핑**: `agent.changed(running)` 시각부터 경과 mm:ss + 점 3개. 글자수는 서버가 줄 때만 표시(가짜 금지).
- 보드·게스트 상태는 이미 `/api/live`에 있으므로 서버 수정 없이 붙인다.

**Phase 2 (진짜 스트리밍)**
- `local_council.run_cli(..., on_chunk=)` — stdout 리더 스레드, stderr 동시 배출, 취소 시 늦은 청크 폐기.
- CLI별 **프리셋 현황과 실제 지원**(2026-12-10 실측):
  - 코덱스: 프리셋은 `codex exec --model … --sandbox … -`로 `--json` 없음·`communicate()` 수신. `codex exec --help`에 `--json`(JSONL) 플래그는 존재(코덱스 확인) → 프리셋에 추가 필요.
  - 클로드: 프리셋은 `--output-format text`. `--output-format stream-json --include-partial-messages` 지원 확인(`--print` 전용, `--verbose` 동반 여부 실측 필요) → 프리셋 변경 필요.
  - 제미나이: 이미 `agy --input-format stream-json --output-format stream-json`으로 실행 중. 다만 `parse_stream_json`을 **종료 후**에 돌리므로 리더만 줄 단위로 바꾸면 즉시 스트리밍.
  - 그록: 별도 플래그 없음(`grok --no-auto-update agent --always-approve --model grok-4.7 --reasoning-effort high stdio`, ACP). `session/update`의 `agent_message_chunk`가 이미 리더 스레드로 들어오지만 `stopReason=end_turn`까지 리스트에만 쌓인다 → 꺼내 쓰기만 하면 된다.
- 서버 `JobStore.note_progress(job_id, key, tail, chars, step)` — **500ms 쓰로틀 + 레코드 덮어쓰기**(이벤트 60칸을 토큰마다 밀지 않음). `/api/live`의 `agents[key]`에 `stream_tail`(≤180자)·`bps`·`step` 추가.
- 마스킹: tail에 경로·토큰·이메일이 비칠 수 있으므로 200자 상한 + 정규식 마스킹.

---

## 4. 계약 변경(서버·IPC)

### 4.1 HTTP (Phase 1)
| 변경 | 내용 |
|---|---|
| `GET /api/live?rev=N&job_id=J` | rev 동일 시 경량 응답. `job_id`로 핀 조회(다른 프로젝트 작업 섞임 방지 기존 로직 유지) |
| `GET /jobs/<id>` | 변화 없음(이미 answers·errors·events 포함) |

### 4.2 HTTP (Phase 2)
| 항목 | 스키마 |
|---|---|
| 이벤트 | `{id:"<job>:<rev>:<idx>", type:"agent.progress", agent, chars, elapsed_ms, tail≤200, step}` |
| `/api/live` | `agents[key]: {…, stream_tail, bps, step}` · `studio`에 `progress`(에이전트별 chars/elapsed) |
| 규칙 | 쓰로틀 500ms · 취소 후 갱신 거부 · 종료된 작업 갱신 거부 · 디스크 미기록(메모리) |

### 4.3 Electron IPC
`desktop/preload.js` → `officeStage`에 추가(읽기 유지):
```js
snapshot({jobId, rev})      // stage:snapshot
jobDetail(jobId)            // stage:job
cancel(jobId)               // stage:command {op:'cancel'}
retry({jobId, agent})       // stage:command {op:'retry'}
boardGet(topicId)           // stage:command {op:'board.get'}
boardReply(topicId, text)   // stage:command {op:'board.reply'}
openArchive()               // shell.openPath(회의록)
```
`main.js` 규칙: ① 보낸 창이 `stageWindow`인지 검증 ② `op` 화이트리스트 ③ jobId/topicId 형식 검증 ④ 토큰은 메인만 ⑤ 실패는 `{ok:false, code, detail}`로 반환(무대가 문구 표시).

---

## 5. 구현 작업 단위 (PR 계획)

| PR | 담당 | 파일 | 규모(예상) | 완료 조건 |
|---|---|---|---|---|
| **A. 진행·델타 계약** | 코덱스 | `scripts/local_council.py`, `scripts/pc_office_server.py`, `scripts/test_local_council.py`, `scripts/test_office_bridge.py` | +250~350줄 | rev 경량 응답 테스트, `agent.progress` 500ms 1건, 취소 후 늦은 청크 폐기, 기존 273 테스트 통과 |
| **B. 지휘 IPC** | 클로드 | `desktop/main.js`, `desktop/preload.js`, `scripts/test_desktop_stage.py` | +90줄 | 허용목록 밖 op 거부, 다른 창 발신 거부, 토큰 렌더러 미노출, `test_desktop_stage -v` 통과 |
| **C. 3D 뷰포트·좌석·게스트** | 제미나이 | `desktop/stage/index.html`, `desktop/stage/stage.css` (+ `stage/cast.json` 대사 확장) | +900~1100줄 | 5막 렌더, 좌석 겹침 0, lite 강등 시 정보 유지, 축소모션 정지 |
| **D. 상태머신·콘솔·게스트 로직** | 그록 | `desktop/stage/stage.js` → `scene.js`·`console.js`·`roster.js` 분해, `desktop/tests/stage_logic.test.js` | +700줄·-400줄 | `deriveAct` 진리표 전수, 큐 멱등, 핀 동작, 게스트 칩 = callers, 과거 피날레 재생 0 |
| **E. 통합·검수·스크린숏** | 뭉치 | mock 스냅숏 하네스(Playwright), `docs/01-meeting-notes/2026-12-10-stage-v2.md`, PR 본문 | +300줄 | 5막 스크린숏(1280×760 실렌더) + 통합 테스트 + 회장 승인 |

- 순서: **A·B 병렬** → (C·D 병렬, DOM 계약은 본 문서 §3.1·§4.3 고정) → E.
- `main` 직접 병합 금지. A·B·C·D는 각자 PR, E에서 검수 후 회장 승인 → 병합.
- 파일 소유권 충돌 방지: `stage.css`는 C만, `stage.js` 계열은 D만, `main.js/preload.js`는 B만, 파이썬 2파일은 A만, 테스트는 각 PR이 자기 몫 + E가 통합.

---

## 6. 테스트·검수

1. **단위(파이썬)**: rev 경량 응답, progress 쓰로틀, 취소 경합, 답변 보존, 만료 작업 갱신 거부.
2. **단위(JS)**: `deriveAct` 진리표(5막 × kind × outcome × 에러수), 큐 멱등, 핀/라이브 복귀, 게스트 좌석 생성·읽음 표시, lite 가드.
3. **계약 갱신**: `test_desktop_stage.py:106-178`, `stage_logic.test.js:143-169`의 "5인 고정" → "상시 5 + 게스트 N". DOM ID 목록 갱신.
4. **실렌더 검수**: 1280×760에서 5막 스크린숏, 겹침/잘림/overflow/JS오류 0, 애니메이션 수·fps 기록. (기존 `work/stitch-theme/shoot.py` 하네스 재사용)
5. **실기 검수(PC)**: 단건 1회 + 회의 1회 + 중지 1회 + 게스트 답글 1회. 각각 스크린숏을 남긴다.

---

## 7. 리스크 / 롤백

| 리스크 | 대응 |
|---|---|
| stdout 리더가 Windows 파이프·취소와 경합 | 취소 후 갱신 거부 + 프로세스 트리 종료 후 리더 join, stderr 동시 배출 |
| tail에 비밀·경로 노출 | 200자 상한 + 정규식 마스킹 + 로그 기본 접힘 |
| `/api/live`가 2초마다 무거움 | Phase 1 rev 경량 응답, Phase 2 progress는 레코드 덮어쓰기 |
| 1280×760에서 7석 빡빡 | 게스트 가로 스트립 + 독 접힘 기본 |
| 회귀 | 무대는 별도 창 — 실패 시 `desktop/stage/` 이전 커밋으로 되돌리면 메인 화면 무영향 |
| 사운드 | 기본 음소거 유지, 첫 클릭 후 unlock |

---

## 8. Stitch 시안 (2026-12-10 18:09 생성)

- 프로젝트: `MUNGCHI STAGE V2 — Live Ops Arena` (`10025348757534053882`) · 디자인 시스템 `Abyssal Command`(`assets/992310e210db4cabbd8ee63fb56a6a66`)
- S1 `COUNCIL — 회의 중` 화면 `a091bbe23b8640d2a6ca165c1f52fb9c` · S2 `BLOCKED — 막힘` 화면 `c88c82928fd74cfd9f26381e93f9450f`
- 원본(브랜치 `mungchi/stitch-stage-art`, 커밋 `981bc13`): `_stitch_art/stage-overhaul/S1-council.png`(1,760,492B)·`S2-blocked.png`(1,760,238B) · 2560×2048(2배 캡처)
- 로컬 사본: `work/stage-overhaul/stitch/S1-council-1280x760.png`·`S2-blocked-1280x760.png`(1280:760 크롭), `before-after.png`(전후 비교)

### 채택 (시안 그대로 구현)
1. 상단 커맨드 스트립: MODE 배지(색) · 안건명 · 경과 타이머 · 음량/설정 · **빨간 STOP**.
2. 원근 바닥 그리드 + 중앙 이중 링 테이블 + 좌석→테이블 점선 빛줄(발언 중 실선·가속).
3. 5석 배치와 색(CODEX 에메랄드 / CLAUDE 앰버 / MUNGCHI 아쿠아·왕관 COMMANDER / GEMINI 페리윙클 / GROK 바이올렛).
4. 발언자 아쿠아 조명 원뿔 + **한국어 2줄 말풍선 + 커서**(LIVE_DIRECTIVE) — 안건 번호가 실제로 보인다.
5. 게스트 가로 스트립 `MUSE`·`KEYRING` + `ONLINE` 램프(키링 의견 채택).
6. BLOCKED는 같은 좌표에서 해당 좌석만 코랄 + `ALERT` + 빛줄 적색 점선 + 상단 배지 BLOCKED + 인스펙터 상단 에러 배너(`ERR_TIMEOUT · exit 1` / `RETRY`).
7. 하단 텔레메트리 독 3탭 + 라이브 스파크라인.

### 고칠 것 (구현 시 Stitch 그대로 쓰면 안 되는 것)
1. **지어낸 수치는 금지**: 시안의 `CONSENSUS 64.2%`·`ROUND 02/05`·`LATENCY 18ms`·`TOKENS/S 412`·`SYNC`는 장식이다. 실제 값(응답 n/4, 경과 mm:ss, 글자수)만 표시하고, 없는 값은 `—`.
2. 좌석이 유리 포드가 아니라 **평면 카드**로 나왔다 → 구현은 다층 SVG 포드(기단·몸·바이저)+홀로그램 입자로.
3. 비발언 좌석 흉상이 실루엣 → 3D 볼륨·림라이트로(클로드 지적).
4. 인스펙터가 항상 열린 폭 25% → 우리 계약은 **기본 닫힘 + 420px 오버레이**(760px 세로에서 S2처럼 내용이 밀리지 않게).
5. 안개·빛기둥이 1줄 → 빔 3줄 + 헤이즈 레이어.
6. 영문 HUD 라벨은 유지하되 한글 우선(용민 님 화면).

## 9. 다음 단계

1. 회장 승인(스크린숏·Stitch 시안 보고).
2. **PR A·B 병렬 착수** → C·D → E 검수 → 병합.
3. 병합 후 PC `start_office.bat` 자동 업데이트 → 무대 창 실기 확인(단건·회의·중지·게스트).
4. 뮤즈·키링: 인앱 `AI 협업 사무실`에도 같은 Phase 1(1초 폴링·rev 델타·경과 타이머·게스트 3석)을 키링이 적용, 서버 progress 계약은 공유.

---

## 부록 A. 회의 발언 원문

- 보드: `GET https://judo-schilling-carport.ngrok-free.dev/api/board/top_7d7db29595` (Bearertoken)
- job: `job_bfa6fdc2ef26` — 코덱스 165.9s/4,750자 · 클로드 123.6s/4,043자 · 제미나이 253.3s/10,603자 · 그록 311.2s/7,637자(보드 게시본은 8,000자 상한으로 잘림)
- 뮤즈(seq 20, 17:59) · 키링(seq 22, 18:01) 답글 — 이 안건에 그대로 남아 있음
