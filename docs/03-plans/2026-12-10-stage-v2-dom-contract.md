# STAGE V2 — DOM·JS 계약 (C·D 병렬용 동결 문서)

- 2026-12-10 18:20 KST · 뭉치. 이 문서는 PR C(제미나이: `index.html`·`stage.css`)와 PR D(그록: `scene.js`·`console.js`·`roster.js`·`stage.js`)가 **서로의 코드를 보지 않고** 붙을 수 있게 고정한 계약이다.
- 바꾸지 말 것: HTML의 `id`·`class` 이름, `data-*` 속성 이름·값, 스크립트 로드 순서, `window.MungchiStage`/`window.MungchiStageDebug` 공개 함수.
- 바꿔도 되는 것: C는 CSS 값·SVG 내부 도형·레이아웃 수치, D는 JS 내부 구현·함수 분해.

## 1. 레이아웃 (1280×760)
```
#stage
├─ #cmd-strip        y 0..56
├─ #viewport         56..636  (좌: 3D 무대, 우: #inspector 420px 오버레이, 기본 닫힘)
│   └─ #stage-rig > .haze-layer + .beam×3 + .floor-plane + #fx-canvas + #stage-camera
│        └─ #core, .council-table, #light-lines, #seats(5), #guest-strip(2), #minutes-card
└─ #dock             636..760 (접힘 44 / 펼침 240, 오버레이)
```

## 2. 정적 마크업 — C가 만들고 D가 값만 바꾼다

### 2.1 커맨드 스트립
```html
<header id="cmd-strip" class="cmd-strip">
  <span id="mode-badge" class="mode-badge" data-mode="idle">STANDBY</span>
  <div class="cmd-topic"><span class="cmd-kicker">안건</span><strong id="cmd-topic">대기 중</strong></div>
  <span id="cmd-project" class="cmd-project">kdp-coloring-studio</span>
  <span id="cmd-pin" class="cmd-pin" data-pin="live">● LIVE</span>
  <span id="cmd-clock" class="cmd-clock">00:00</span>
  <div class="cmd-actions">
    <button id="btn-stop" class="cmd-btn cmd-stop" type="button" data-state="disabled" title="핀 된 작업 중지">⏹ <span id="btn-stop-label">STOP</span></button>
    <button id="btn-sound" class="cmd-btn" type="button" data-on="0" aria-pressed="false" title="사운드">🔊</button>
    <button id="btn-pin" class="cmd-btn" type="button" data-pin="live" title="LIVE 로 복귀">📌</button>
    <button id="btn-dock" class="cmd-btn" type="button" data-open="0" aria-pressed="false" title="텔레메트리">▤</button>
    <button id="btn-full" class="cmd-btn" type="button" title="전체화면">⛶</button>
  </div>
</header>
```
D가 쓰는 값: `#mode-badge[data-mode] ∈ {idle,exec,council,finale,blocked}` + `textContent`(STANDBY / SOLO / COUNCIL / FINALE / BLOCKED), `#cmd-topic`(안건 40자), `#cmd-project`, `#cmd-clock`(`mm:ss`), `#cmd-pin[data-pin] ∈ {live,pinned}` + text(`● LIVE` / `📌 고정`), `#btn-stop[data-state] ∈ {disabled,ready,armed}`, `#btn-stop-label`(대상 안건 짧은 이름).

### 2.2 뷰포트·코어
```html
<section id="viewport" class="viewport">
  <div id="stage-rig" class="stage-rig" data-act="idle">
    <div class="haze-layer" aria-hidden="true"></div>
    <div class="beam beam-a" aria-hidden="true"></div><div class="beam beam-b" aria-hidden="true"></div><div class="beam beam-c" aria-hidden="true"></div>
    <div class="floor-plane" aria-hidden="true"></div>
    <canvas id="fx-canvas" aria-hidden="true"></canvas>
    <div id="stage-camera" class="stage-camera">
      <div class="temp-layer temp-cool" aria-hidden="true"></div>
      <div class="temp-layer temp-warm" aria-hidden="true"></div>
      <div id="core" class="hologram-core" aria-hidden="true">
        <span id="core-mode" class="core-mode">IDLE</span>
        <strong id="core-topic" class="core-topic">안건 없음</strong>
        <span id="core-progress" class="core-progress">—</span>
        <div class="core-ring" aria-hidden="true"></div>
      </div>
      <div class="council-table" aria-hidden="true">
        <div class="table-top"></div><div class="table-ring ring-outer"></div><div class="table-ring ring-inner"></div>
      </div>
      <div id="light-lines" class="light-lines" aria-hidden="true"></div>
      <section id="seats" class="seats" aria-label="상시 5석">…5개…</section>
      <div id="guest-strip" class="guest-strip" aria-label="게스트 AI">
        <button class="guest-chip" type="button" data-guest="muse" data-state="offline" data-slotted="1">
          <span class="guest-ramp" aria-hidden="true"></span><span class="guest-name">MUSE · 뮤즈</span><span class="guest-ago">—</span>
        </button>
        <button class="guest-chip" type="button" data-guest="ai-a30f" data-state="offline" data-slotted="1">
          <span class="guest-ramp" aria-hidden="true"></span><span class="guest-name">KEYRING · 키링</span><span class="guest-ago">—</span>
        </button>
      </div>
      <article id="minutes-card" class="minutes-card" aria-hidden="true">
        <span class="mc-tag">MINUTES</span><strong id="minutes-title">회의록</strong>
      </article>
    </div>
  </div>
</section>
```
D가 쓰는 값: `#stage-rig[data-act]`(5막), `#core-mode`·`#core-topic`·`#core-progress`(예: `2/4 응답`, `경과 03:12`, 없으면 `—`), `#minutes-title`.

### 2.3 좌석 5개 (한 좌석의 정확한 구조 — 나머지 4개도 같은 클래스)
```html
<div class="seat" data-agent="codex" data-state="idle" data-speaking="0" data-selected="0" role="button" tabindex="0" aria-label="코덱스 좌석">
  <span class="seat-spot" aria-hidden="true"></span>
  <div class="seat-pod">
    <svg class="seat-figure" viewBox="0 0 120 150" aria-hidden="true">…기단·몸·바이저 다층 SVG…</svg>
    <span class="pod-glass" aria-hidden="true"></span>
  </div>
  <div class="hud-plate">
    <span class="hud-name">CODEX · 코덱스</span>
    <span class="hud-model" data-model="—">—</span>
    <span class="hud-elapsed" data-elapsed="—">—</span>
    <span class="hud-chars" data-chars="—">—</span>
    <span class="seat-bar"><i style="--fill:0%"></i></span>
  </div>
  <div class="seat-bubble" data-show="0"></div>
</div>
```
- 좌표(뷰포트 기준): codex 22%/56% · claude 36%/44% · mungchi 50%/38% · gemini 64%/44% · grok 78%/56%. 좌석 박스 `168×220`, `transform: translate3d(-50%,-50%,0)`.
- `data-state ∈ {idle, pending, running, ok, error, canceled}` (+ `blocked` = error 별칭 허용).
- D가 쓰는 값: `data-state`, `data-speaking`(0/1), `data-selected`(0/1), `[data-model]`(예: `claude-fable-5.2`, 없으면 `—`), `[data-elapsed]`(`mm:ss`), `[data-chars]`(`1,234자` / `—`), `.seat-bar i` 의 `style="--fill:NN%"`(경과/제한 비율, 없으면 0%), `.seat-bubble[data-show]` + `textContent`(한국어 2줄, ≤90자).
- 클릭·Enter 대상: `.seat`(C는 `pointer-events:auto` 필수).

### 2.4 게스트 칩
- `#guest-strip` 은 뷰포트 우하(약 86%~94%, y 78%), 칩 `112×48`, 5석보다 낮은 높이.
- `data-state ∈ {online, seen, offline, unknown}` — D가 `callers[].state`(online/seen) 로 채운다.
- D가 쓰는 값: `[data-state]`, `.guest-ago`(`12초 전`), `.guest-name`(뮤즈=`MUSE · 뮤즈`, 키링=`KEYRING · 키링`). 목록에 없는 게스트가 오면 D가 같은 마크업으로 `data-slotted="0"` 칩을 덧붙인다.

### 2.5 인스펙터 (우측 420px, 기본 닫힘)
```html
<aside id="inspector" class="inspector" data-open="0" aria-hidden="true">
  <header class="insp-head">
    <strong id="insp-name">—</strong>
    <button id="insp-close" class="insp-x" type="button" aria-label="닫기">✕</button>
  </header>
  <div class="insp-meta">
    <span>모델 <b id="insp-model">—</b></span>
    <span>상태 <b id="insp-state">—</b></span>
    <span>경과 <b id="insp-elapsed">—</b></span>
    <span>글자 <b id="insp-chars">—</b></span>
  </div>
  <div id="insp-error" class="insp-error" hidden>
    <b id="insp-error-code">ERR</b><span id="insp-error-detail"></span>
  </div>
  <div id="insp-answer" class="insp-answer"><p class="insp-empty">좌석을 선택하세요.</p></div>
  <footer class="insp-actions">
    <button id="insp-retry" type="button">↻ 재시도</button>
    <button id="insp-cancel" class="danger" type="button" data-state="disabled">⏹ 중지</button>
  </footer>
</aside>
```
D가 쓰는 값: `#inspector[data-open]`(0/1) + `aria-hidden`, `#insp-name`, `#insp-model`, `#insp-state`(`대기`·`작업 중`·`완료`·`오류`·`중단`), `#insp-elapsed`, `#insp-chars`, `#insp-error[hidden]`·`#insp-error-code`(예: `ERR_TIMEOUT`), `#insp-error-detail`(사유 첫 줄), `#insp-answer`(답변 전문, 생략 표시 보존 — `innerText`), `#insp-cancel[data-state]`.

### 2.6 텔레메트리 독
```html
<footer id="dock" class="dock" data-open="0" data-tab="log">
  <div class="dock-tabs" role="tablist">
    <button id="tab-log" class="dock-tab" type="button" role="tab" data-tab="log" aria-selected="true">🖥 라이브 로그</button>
    <button id="tab-board" class="dock-tab" type="button" role="tab" data-tab="board" aria-selected="false">📌 공유 보드</button>
    <button id="tab-jobs" class="dock-tab" type="button" role="tab" data-tab="jobs" aria-selected="false">▤ 최근 작업</button>
    <span id="dock-hint" class="dock-hint">—</span>
  </div>
  <div id="panel-log" class="dock-panel" role="tabpanel"><ol id="log-list" class="log-list"></ol></div>
  <div id="panel-board" class="dock-panel" role="tabpanel" hidden><div id="board-list" class="board-list"></div></div>
  <div id="panel-jobs" class="dock-panel" role="tabpanel" hidden><div id="jobs-list" class="jobs-list"></div></div>
</footer>
```
D가 쓰는 값: `#dock[data-open]`(0/1), `#dock[data-tab]`, 탭 `aria-selected`, 패널 `hidden`. 로그 행은 D가 만든다: `<li class="log-row" data-type="agent.progress"><time>mm:ss</time><b>클로드</b><span>…</span></li>`.

### 2.7 캔버스·기타
- `#fx-canvas` 는 C가 CSS로 크기를 채우고, D가 `width/height = clientWidth/Height × min(devicePixelRatio,1.5)` 로 맞춘다. 총 파티클 ≤40.
- `#stage-camera` 는 카메라 transform 전용 래퍼(기존 유지).
- `#light-lines` 는 좌석→테이블 빛줄 SVG(또는 DIV) 컨테이너. D가 발언 중인 좌석 줄에 `data-active="1"` 을 준다.

## 3. 스크립트 로드 순서 (C가 index.html에 이 순서로)
```html
<script defer src="./scene.js"></script>   <!-- D -->
<script defer src="./roster.js"></script>  <!-- D -->
<script defer src="./console.js"></script> <!-- D -->
<script defer src="./stage.js"></script>   <!-- D: 부트스트랩·폴링 -->
```

## 4. 상태 진리표 — `deriveAct(snapshot, now)` (D)
입력 `snapshot` = `/api/live` 정규화 객체. 위에서부터 먼저 맞는 것을 고른다.
1. `errors.length > 0` 또는 `snapshot.studio.mc_state === 'blocked'` → **blocked**
2. `phase === 'running'`:
   - `kind === 'run'` 이고 `agentCount >= 2` → **council**
   - 그 외(exec·local-run·에이전트 1명) → **exec**
3. `phase === 'finished'`:
   - `outcome ∈ {success, partial}` 이고 `now - finishedAt < done_hold_seconds` → **finale**
   - `outcome === 'canceled'` → **idle** (문구 `중단됨`)
   - `outcome === 'failed'` → **blocked**
   - 그 외(hold 경과) → **idle**
4. 그 외 → **idle**
- `blocked` 가 있으면 `#core-progress`·인스펙터에 사유 첫 줄을 그대로.
- FINALE 큐는 `job_id:rev:finale` 멱등 + `sessionStorage['stage.finale.'+job_id]` 로 세션 1회. 과거 작업을 열어도 재생 금지.

## 5. D가 만드는 공개 API (깨지 말 것)
```js
window.MungchiStage = {
  applySnapshot(raw),      // 기존 유지 — 정규화 후 렌더
  setPerfMode(mode),       // 'normal' | 'lite'
  setCastScript(json,onCue),
  focusSeat(key),          // 인스펙터 열기
  setPinnedJob(jobId|null) // LIVE 복귀 = null
};
window.MungchiStageDebug = {
  normalizeSnapshot, mapAgentStatus, CueLedger, CAST,
  deriveAct,               // 진리표 함수(테스트용, 순수)
  actFromSnapshot          // = deriveAct 별칭
};
```
- `deriveAct` 는 **순수 함수**(DOM 접근 없음)여야 node 테스트가 부른다. `now` 는 ms 숫자.
- IPC: `window.officeStage` 가 있으면 `snapshot({jobId,rev})` 사용, 없으면(브라우저·목업 하네스) `fetch(apiBase+'/api/live')`.

## 6. 검수 기준 (E가 본다)
- 1280×760: 좌석 겹침 0 · 잘림 0 · body overflow 0 · 콘솔 오류 0
- 5막 모두 `#mode-badge`·`#cmd-topic`·`#cmd-clock`·`#core-progress` 에 **정보**가 보인다(빈 값 금지, 없으면 `—`)
- 지어낸 수치 0: `CONSENSUS`·`LATENCY`·`TOKENS/S`·`ROUND 0x/05` 문자열이 DOM에 없어야 한다
- 인스펙터 기본 닫힘(420px 오버레이), 열어도 좌석이 밀리지 않는다
- `lite` 강등 시 캔버스·색온도·blur만 꺼지고 콘솔·문자·버튼은 남는다
- `prefers-reduced-motion`: 카메라 고정·파티클 정지, 정보 유지
