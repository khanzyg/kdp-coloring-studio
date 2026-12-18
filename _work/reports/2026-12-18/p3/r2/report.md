# P3 교차검수 2 보고서 (r2 — 제미나이 · gemini-4-neon)

- **판정**: **PASS** (차단 결함 0건, 비차단 권고·미확인 6건)
- **검수 대상**: t12(P3-S12 실시간 연동·말풍선 정제, 클로드) · t13(P3-S13 번들 분리·고아 ngrok 정리, 클로드)
- **정본 기준**: `docs/03-plans/2026-12-17-uiux-master-spec.md` (§2-3, §3-3, §5, §6-1~6-5, §7)
- **코드 수정**: 0건 (산출물 읽기·실측·판정만 수행, `write_scope` 준수, `__pycache__`·`*.pyc` 0건)

---

## 1. 검수 항목별 판정 요약

| 영역 | 판정 | 핵심 근거 |
| --- | --- | --- |
| (a) 말풍선 정제 | **PASS** | JS·`office_talk.py`·`app.py` 3벌 39케이스 100% 일치, 위반 0건, `_safe`/`PC_LOCKED` 선행 검사 확인, `_first_line` 비파괴 |
| (b) id 공유 (§6-1) | **PASS** | Headless Chromium 3화면(3D/2.5D 말풍선·셰프 피드·통합 톡방) `data-talk-id` 일치 실측, 중복 0·역전 0, 5탭·라우팅·하이라이트·reduced-motion 통과 |
| (c) 테스트·구문·위생 | **PASS** | Python 204건(106+48+29+13+8) + Node 52건(7+36+9) + bubble 3벌 + `node --check` 7파일 + `ast.parse` 통과, `__pycache__` 0 |
| (d) 번들 분리 (r128) | **PASS** | `BUNDLE.md` 8파일 sha256 일치, `three.min.js`(r128/r160)·`world3d.js` 무수정, headless Chromium `StageWorld.ready=true`·`debugCenter()` 실측 |
| (e) 고아 ngrok 정리 | **PASS** | `bridge_watchdog.ps1` AST 오류 0·정규식 13/13 통과, `launch_office.py` 14/14 통과·실패 비차단·페일오버 보호, 관련 4개 unittest 전부 통과 |

---

## 2. 세부 검증 근거 (파일:줄 · 실측값)

### (a) 말풍선 정제
- **구현 위치**: `ai-office-mini/office-bubble.js:1-66`, `scripts/office_talk.py:176-247`, `ai-office-mini/app.py:2436-2506`, `ai-office-mini/index.html:5237`(`<script src="office-bubble.js?v=1"></script>` 로드 확인).
- **3벌 동등성·적대적 단위 검증** (`verify-r2.mjs`, `verify-r2-py.py` → `verify-r2-results.json`, `verify-r2-py-results.json`):
  - s12 기본 22케이스 + r2 추가 적대적 17케이스 = **총 39케이스**에서 JS·`office_talk.py`·`app.py` 출력 **불일치 0건**.
  - 전 케이스 출력 위반 0건: 백틱(`` ` ``) 0, `===` 0, `pid=` 0, 길이 ≤100자, 줄 수 ≤2줄.
  - 대표 실측:
    - `` `=== A. ports ===` `8765 pid=31388` `8770... `` → `포트 상태를 확인했어요`
    - `` 프로세스 `pid=31388` 정리 완료했어요. `` → `프로세스 정리 완료했어요.`
    - 미닫힘 코드펜스(`` ```bash\nnetstat -ano\n8765 pid=31388 ``) → `작업 결과를 정리했어요`
    - `🔒 민감 키워드 — PC 화면에서 확인` → 그대로 유지
    - 빈값·`null`·`undefined`·공백 → `""`, 순수 이모지(`🎉🔥✅`)·일본어·영어·장문(>100자 `…` 절단)·커스텀 `{max:30}` 안전.
- **서버 적용·보안·비파괴**:
  - `scripts/pc_office_server.py:138,3110,3136`: `bubble_summary` import 및 `status == "ok"` 말풍선만 교체. `_first_line` 본체(`:3219`)와 기존 오류 호출처(`:2103`, `:3242`) 무변경.
  - `ai-office-mini/app.py:2521-2525`: `raw_bubble`에 `_safe(raw_bubble)`를 **정제 전** 먼저 검사. 코드펜스 내부에 `BLOCK_WORDS`를 숨긴 입력에서도 `_pc_agents`가 `PC_LOCKED`를 반환함을 실측 확인(`blocked_in_fence_returns_PC_LOCKED: true`). 기존 `_first_line`(`:2428`, 호출처 `:2572`, `:2597`) 무변경.

### (b) `office.talk.v1` id 공유 및 실시간 연동 (§6-1)
- **코드 근거**:
  - `scripts/pc_office_server.py:3110`: `talk_id: "exec:%s" % source["job_id"]`.
  - `ai-office-mini/app.py:2525,2539-2540`: `job_id` 정규화(`[^0-9A-Za-z_-]` 제거, ≤64자) 및 `talk_id: "exec:" + job_id`.
  - `ai-office-mini/talkroom.js:67-70,212-234,300-307,353,384`: `live` 채널(10초 폴링)에서 `normalize("exec", ...)` 생성(동일 `exec:<job_id>` 에이전트들을 1행으로 병합해 중복 0 보장), `events` 채널 `normalize("chef", ...)`, `.tr-bubble`에 `dataset.talkId = row.id` 부여, 새 id 진입 시 Web Animations API 하이라이트(일반 160ms `translateY(6px)`+opacity / `prefers-reduced-motion: reduce` 120ms opacity 전용).
  - `ai-office-mini/chef.js:1604-1607,1645`: `talkIdOf(g.id)`가 `OfficeTalk.normalize("chef", {event_id})`로 `chef:<event_id>`를 생성해 `#ckFeedList li[data-talk-id]`에 부착.
  - `ai-office-mini/talk-schema.js:56-57`: 주석 2줄만 추가, `office.talk.v1` 공개 필드·이름 100% 보존.
- **Headless Chromium 실측 (Playwright SwiftShader, `pageerror` 0건, 외부 요청 0건)**:
  - **1440×900 셰프 + 통합 톡방** (`r2-mini-1440-chef-talk.png`):
    - `#ckFeedList li[data-talk-id]`: `chef:evt-r2-001`, `chef:evt-r2-002`
    - `.tr-bubble[data-talk-id]`: `chef:evt-r2-001`, `chef:evt-r2-002`, `exec:job_r2_sync`(정제문 `"포트 상태를 확인했어요"`), `exec:job_r2_dual`(클로드+제미나이 1행 병합), `board:msg_r2_1`, `board:msg_r2_2`, `mailbox:42`, `chef:approval-ap_r2_1`, `exec:job_chef_01`, `exec:job_chef_02`, `exec:job_r2_arrival`
    - 중복 0(`roomDupCount: 0`), `dataset.id === data-talk-id` 전건 일치(`idEqTalkId: true`).
  - **1440×900 일반 사무실 3D 방** (`r2-mini-1440-3d-bubbles.png`):
    - `.r3d-bubble[data-talk-id]`: `codex` = `exec:job_r2_sync`(`포트 상태를 확인했어요`, 폭 240px), `claude` = `exec:job_r2_dual`(`두 포트 모두 정상입니다. 재시작은 하지 않았습니다.`, 폭 240px) → 톡방과 동일 id·정제 문구 대조 일치.
  - **390×844 WebGL 차단 → 2.5D 폴백** (`r2-mini-390-25d-bubbles.png`):
    - `#room25dHost [data-talk-id]`: `exec:job_r2_sync`, `exec:job_r2_dual`, `overflowX: 0`.
  - **5탭·라우팅 회귀 0**:
    - 5탭 필터 실측: `전체`(11) / `4대장`(10, 우체통 제외) / `말랑이`(`mailbox:42`) / `내 지시`(`board:msg_r2_2`) / `승인대기`(배지 `2`: `chef:approval-ap_r2_1`, `exec:job_chef_02`).
    - 쓰기 라우팅 실측: `@말랑이`→`말랑이 우체통`, `@4대장`→`4대장 보드`, `@셰프`→`셰프`, `@말랑이 @4대장`→`보드 + 우체통`, `@누구세요`→`대상 선택`(수신 칩 표시).
  - **실시간 하이라이트·reduced-motion 실측**:
    - 일반 모드 `exec:job_r2_arrival` 진입: `[{opacity:0, transform:"translateY(6px)"}, {opacity:1, transform:"none"}]`, `duration: 160`.
    - `reducedMotion: "reduce"` 진입: `[{opacity:0.4}, {opacity:1}]`, `duration: 120` (이동 없음).
  - **병합 픽스처** (`test_bubble.js`): 입력 100건 → 60행, 중복 0, 정렬 역전 0.

### (c) 테스트·구문·pycache 검증
| 실행 명령 | 결과 |
| --- | --- |
| `node --check` (7개 JS 파일) | 0 오류 |
| `node _work/reports/2026-12-18/p3/s12/test_bubble.js` | 22 cases OK · id 대조 일치 · 병합 100→60 중복 0 역전 0 |
| `python -B _work/reports/2026-12-18/p3/s12/test_bubble.py` | `office_talk` 22 + `app.py` 22 + `ast.parse` OK |
| `python -B -m unittest scripts/test_office_talk.py scripts/test_office_ui_talk.py scripts/test_chef_talkroom.py scripts/test_office_exec_queue.py scripts/test_desk_proxy_worker.py` | **106 OK** |
| `node desktop/tests/world3d_regression.test.js` | **7 passed** |
| `node desktop/tests/stage_logic.test.js` | **36 passed** |
| `node desktop/tests/tunnel_logic.test.js` | **9 passed** |
| `python -B -m unittest discover -s scripts -p "test_ngrok_tunnel.py"` | **48 OK (skipped=4)** |
| `python -B -m unittest discover -s scripts -p "test_office_tunnel.py"` | **29 OK** |
| `python -B -m unittest discover -s scripts -p "test_office_tunnel_failover.py"` | **13 OK** |
| `python -B -m unittest discover -s scripts -p "test_tunnel_state.py"` | **8 OK** |
| 작업 트리 전체 `__pycache__` · `*.pyc` 탐색 | **0건** |

### (d) 번들 분리 (`desktop/stage/vendor`)
- `desktop/stage/vendor/BUNDLE.md`: r128 8개 파일 sha256·로드 순서·미니앱 r160(`ai-office-mini/vendor/three.min.js`)과 분리 경계·0.187 선행조건 6항목 명기.
- `git status --short -- desktop/stage/world3d.js desktop/stage/vendor/three.min.js ai-office-mini/vendor/three.min.js`: **전부 무수정** (`three.min.js` r128 603,451 B 바이트 보존).
- `desktop/stage/index.html:290-302`: 번들 경계 주석만 추가. 8개 `<script defer>` 순서(`three` → `shaders` 2 → `postprocessing` 4 → `utils` 1) → `bubbles.js` → `world3d.js` → `world_ken.js` → `scene/roster/console/stage.js` 유지, 외부 CDN 0건.
- **Headless Chromium `desktop/stage/index.html` 1440×900 실측** (`r2-desktop-stage-1440.png`):
  - `THREE.REVISION === "128"`, 애드온 7종 + `mergeBufferGeometries` 로드 확인.
  - `StageWorld.ready === true`, `act === "idle"`, `StageWorld.debugCenter()` = `{"w":1440,"h":800,"px":720,"py":400,"cx":720,"cy":400,"calls":420,"tris":186439,"webgl":true}`.
  - `pageErrors: []`, `externalReqs: []`.

### (e) 고아 ngrok 정리
- `scripts/bridge_watchdog.ps1:132-161,583`:
  - `Parser::ParseFile` 구문 오류 **0건**.
  - `$ngrok8765` 정규식 PowerShell 13개 벡터 실측 **13/13 통과** (`127.0.0.1:8765`, `localhost:8765`, `[::1]:8765`, `http 8765`, URL/따옴표 형태 일치; `8770`·`18765`·`87650`·`10.0.0.1:8765`·`--url=...8765...`·`--inspect-addr=127.0.0.1:8765`·`$null` 전부 불일치).
  - `Clear-OrphanNgrok`: 8770 수신 PID·직계 자식 보호, 살아 있는 `launch_office|office_tunnel_failover|pc_office_server` 파이썬 부모(`CreationDate` 비교 포함) 제외, `.office_bridge.failover.json` 존재 시 건너뜀, 예외 포획 후 재시작 비차단.
- `scripts/launch_office.py:419-520,786-788`:
  - `_ngrok_targets_port` 14개 벡터 실측 **14/14 통과**.
  - `cleanup_orphan_ngrok` 조회 실패(`RuntimeError`)·종료 실패(`PermissionError`) 시 예외 전파 없이 로그만 남기고 계속 진행 확인(`list_error_nonblocking: true`, `kill_error_continues: true`).
  - `open_tunnel:787-788`: `.office_bridge.failover.json` 없을 때만 호출.
  - `scripts/test_ngrok_tunnel.py:59-63,647-705`: 테스트 중 실제 프로세스 조회 차단 패치 + `OrphanNgrokTests` 5건 포함 48 OK(skipped=4).

---

## 3. 비차단 이슈 및 미확인 항목

1. **[비차단] 짧은 CLI 명령 한 줄(`R2-1`)**: `git diff --stat\ncommit abc1234`, `pytest -q` 등 영문자 비율 ≥50%이고 기계 구분자(`===`/`pid=`/경로)가 없는 줄은 `natural()`을 통과해 `HINTS`가 아닌 원문 그대로 반환된다. 백틱/`===`/`pid=` 0 및 길이·줄 수 규격은 충족.
2. **[비차단] PC 브리지 오류 말풍선(`R2-2`)**: `scripts/pc_office_server.py:3138` 오류 분기는 `bubble_summary` 미경유(`[:80]`). `app.py:2523` 및 JS `OfficeBubble.clean`이 하류에서 정제하므로 미니앱 화면은 안전.
3. **[비차단] `live` 채널 관측 시각 고정(`R2-3`)**: `ai-office-mini/talkroom.js:227`은 서버 타임스탬프 부재로 첫 관측 시각(`liveSeen`)을 사용하며 새로고침 시 재기록된다. `api/pc/live`를 10초마다 별도 호출.
4. **[비차단] `launch_office.py:463` `ppid not in keep` 및 `protected_pids` 미전달(`R2-4`)**: `keep_pids`에 부모 런처 PID를 넣으면 해당 자식이 보호되지 않는 미세 조건이 확인됨(`keep_parent_quirk_selected: [11]`). 현재는 ngrok PID 전용이며 `open_tunnel:788`은 기본값 `()` 호출이라 영향 없음. `open_tunnel:788`에서 `protected_pids`를 넘기지 않으나 8765 포트 매칭이 8770을 이미 제외함.
5. **[비차단] `bridge_watchdog.ps1:149,358`(`R2-5`)**: `Clear-OrphanNgrok`의 8770 보호는 직계 자식까지이며 손자 이하 트리는 미확장. `Get-CleanupPlan:358`은 기존 `127.0.0.1:8765` 정규식을 유지.
6. **[미확인] 실기 8765/프로세스(`R2-6`)**: 8765·8770 무접촉 규칙에 따라 ① 8765 서버 재시작 후 실응답, ② `Clear-OrphanNgrok`·`_kill_pid`의 실프로세스 종료, ③ 오프라인 IndexedDB 아웃박스 실왕복은 미확인.

---

## 4. 산출물 목록 (`_work/reports/2026-12-18/p3/r2/`)
- `review.json` · `report.md`
- `verify-r2.mjs` · `verify-r2-py.py` · `verify-r2-results.json` · `verify-r2-py-results.json` · `bubble-parity-js.json`
- `r2-mini-1440-chef-talk.png` · `r2-mini-1440-3d-bubbles.png` · `r2-mini-390-25d-bubbles.png` · `r2-desktop-stage-1440.png`
