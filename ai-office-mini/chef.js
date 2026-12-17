/* ============================================================================
   총괄셰프 모드 · Step 3 (PC Step 2 무대 71ed6768 / 8765 를 폰에서)
   - 일반 사무실 ↔ 총괄셰프: 같은 페이지 안에서 갈아 끼운다 (별도 팝업 없음)
   - F1 피트월 · 미슐랭 오픈 키친(STEP·분배표·포디움·조리대·직원 트리·티키타카·승인 바)
   - AI 톡방(목록·필터·@멘션·첨부·읽음) · ⚡빠른 전략 → 🚀 바로 시키기
   - 데이터는 전부 이 미니앱 백엔드(api/chef/*)를 거친다. 토큰은 화면에 없다.
   - 미니앱 백엔드는 요청당 10초·192KB 라서 SSE 대신 짧은 폴링을 쓴다.
   ========================================================================== */
(function () {
  "use strict";
  if (window.__CHEF_UI_LOADED) return;
  window.__CHEF_UI_LOADED = true;

  var AGENTS = ["codex", "claude", "gemini", "grok"];
  var ANAME = { codex: "코덱스", claude: "클로드", gemini: "제미나이", grok: "그록" };
  var ASHORT = { codex: "덱스", claude: "로두", gemini: "나이", grok: "록" };
  var AMODEL = { codex: "gpt-6.3-astra", claude: "claude-fable-5-2", gemini: "gemini-4-neon", grok: "grok-4.7" };
  var STATE_LABEL = {
    idle: "대기", draft: "명세 작성", approval_pending: "승인 대기", phone_ai_wait: "폰 AI 대기",
    ready: "배정 준비", queued: "순서 대기", pending: "대기", assigned: "배정", running: "조리 중",
    assembling: "조립 중", reviewing: "검수 중", done: "완료", stopped: "중단", failed: "실패",
    needs_human: "사람 확인", stalled: "정체", rejected: "반려", expired: "만료", granted: "승인됨",
    approved: "승인됨", paused: "일시 정지", resuming: "재개 중", handed_off: "승계",
    timeout: "시간 초과", created: "생성", started: "시작", progress: "진행", registered: "등록",
    user: "사용자", system: "시스템", chef: "총괄셰프", worker: "담당자", agent: "담당자",
    "phone-ai": "폰 AI", pc: "PC", phone: "폰", read: "읽음", received: "명세 접수",
    work: "실행", assembly: "조립", review: "검수", notice: "알림", retry: "재시도",
    position: "대기 순서", checkpoint: "중간 저장", stale: "이전 응답", invited: "초대",
    joined: "입장", delegation: "승인 위임", auto_granted: "자동 승인", unverified: "검증 보류",
    resumed: "재개", completed_with_unread: "미확인 지시 있음", decision: "결정", error: "오류",
    instruct: "지시", edit: "수정", approve: "승인", stop: "중단", reject: "거절", media: "첨부"
  };
  var CAPTION = {
    "job.created": "작업 접수", "job.delegation": "승인 위임", "plan.received": "명세 접수",
    "job.started": "조리 시작", "job.queued": "대기열 등록", "queue.position": "대기 순서 변경",
    "job.assembling": "조립 시작", "job.reviewing": "검수 시작", "job.done": "작업 완료",
    "job.resumed": "작업 재개", "job.stopped": "작업 중단", "job.failed": "작업 실패",
    "job.needs_human": "사람 확인 필요", "job.unverified": "검증 보류",
    "job.completed_with_unread": "읽지 않은 지시가 남은 채 완료",
    "task.assigned": "배정", "task.hired": "고용", "worker.hired": "고용", "task.started": "조리 시작",
    "task.progress": "진행", "task.notice": "진척 확인 필요", "task.stalled": "정체 감지",
    "task.checkpoint": "이어갈 위치 저장", "task.retry": "다시 시도", "task.failed": "조리 실패",
    "task.done": "완료 · 결과 전달", "task.delivered": "결과 전달", "task.rejected": "반려",
    "task.handed_off": "승계", "review.rejected": "검수 반려", "review.passed": "검수 통과",
    "attempt.stale": "이전 시도 응답 제외", "approval.pending": "승인 요청",
    "approval.granted": "승인됨", "approval.auto_granted": "자동 승인됨",
    "approval.rejected": "거절됨", "approval.expired": "승인 만료",
    "phone_ai.invited": "폰 AI 초대", "phone_ai.joined": "폰 AI 입장",
    "phone_ai.timeout": "폰 AI 대기 만료", "chat.user": "사용자 지시", "chat.agent": "담당자 답변",
    "chat.instruction.queued": "다음 시도에 전달할 지시 접수", "media.registered": "사진 등록",
    "chat.read": "읽음"
  };
  var REASON = {
    slots_full: "실행 자리 부족", agent_busy: "담당자 작업 중", quota: "사용 한도 도달",
    timeout: "시간 초과", stall: "정체", stalled: "정체", task_action: "행위 승인 대기",
    review_rejected: "검수 반려", assembly_missing: "조립 결과 누락", outputs_missing: "산출물 누락",
    queue_full: "대기열 가득 참", rejected: "승인 거절", expired: "승인 만료", commit_failed: "커밋 실패"
  };
  var RISK_LABEL = { normal: "보통", high: "높음", low: "낮음", critical: "매우 높음" };
  var KIND_LABEL = { step1_spec: "작업 명세", task_action: "과제 행위" };
  var STOPPED = ["failed", "stopped", "needs_human", "stalled", "paused", "rejected"];

  function $(sel, root) { return (root || document).querySelector(sel); }
  function $$(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }
  function esc(v) {
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function mk(tag, cls, text) {
    var el = document.createElement(tag);
    if (cls) el.className = cls;
    if (text != null) el.textContent = text;
    return el;
  }
  function put(el, value) {
    if (!el) return;
    var s = String(value == null ? "—" : value);
    if (el.textContent !== s) el.textContent = s;
  }
  function label(table, key, fallback) {
    return Object.prototype.hasOwnProperty.call(table, key) ? table[key] : (key || fallback || "—");
  }
  function oneLine(s) { return String(s == null ? "" : s).replace(/\s+/g, " ").trim(); }
  function clip(s, n) {
    var t = oneLine(s);
    return t.length > n ? t.slice(0, Math.max(1, n - 1)) + "…" : t;
  }
  function arr(v) { return Array.isArray(v) ? v : []; }
  function join() {
    var out = [];
    for (var i = 0; i < arguments.length; i++) if (arguments[i]) out.push(arguments[i]);
    return out.join(" · ");
  }
  function stamp(v) {
    if (!v) return null;
    var n = Number(v);
    var d = isFinite(n) && n > 1e11 ? new Date(n) : new Date(String(v));
    return isFinite(+d) ? +d : null;
  }
  function age(at) { return at ? Math.max(0, Math.floor((serverNow() - at) / 1000)) : null; }
  function ago(sec) {
    if (sec == null) return "—";
    if (sec < 60) return sec + "초 전";
    if (sec < 3600) return Math.floor(sec / 60) + "분 전";
    return Math.floor(sec / 3600) + "시간 전";
  }
  function clock(at, withSec) {
    if (!at) return "—";
    var d = new Date(at);
    if (!isFinite(+d)) return "—";
    var p = function (x) { return String(x).padStart(2, "0"); };
    return p(d.getHours()) + ":" + p(d.getMinutes()) + (withSec ? ":" + p(d.getSeconds()) : "");
  }
  function duration(sec) {
    if (sec == null || !isFinite(sec)) return "—";
    var n = Math.max(0, Math.floor(sec));
    var p = function (x) { return String(x).padStart(2, "0"); };
    return (n >= 3600 ? p(Math.floor(n / 3600)) + ":" : "") + p(Math.floor(n / 60) % 60) + ":" + p(n % 60);
  }
  function uuid() {
    try {
      if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
      var b = crypto.getRandomValues(new Uint8Array(16));
      b[6] = (b[6] & 15) | 64; b[8] = (b[8] & 63) | 128;
      return Array.prototype.map.call(b, function (x, i) {
        return ([4, 6, 8, 10].indexOf(i) >= 0 ? "-" : "") + x.toString(16).padStart(2, "0");
      }).join("");
    } catch (e) { return "k" + Date.now().toString(36) + Math.random().toString(36).slice(2, 10); }
  }

  /* ---------------------------------------------------------------- 상태 */
  var S = {
    mode: "normal", motion: "full", phone: "none", tab: "stage",
    jobId: null, jobs: [], job: null, tasks: [], approvals: [], events: [], lastId: "",
    threads: [], agents: {}, health: {}, queue: null, unreviewed: false,
    fails: 0, lastOk: 0, gen: 0, busy: false, pollTimer: null, tickTimer: null, threadsSig: "",
    skew: 0, f1h: 0,
    talk: { id: null, msgs: [], after: "", agent: "all", kind: "", errors: false, task: null,
            files: [], draft: "", open: false, sig: "" },
    qp: { proposal: null, idem: null, sig: "", ctrl: null, timer: null, tick: null,
          reqId: 0, ticket: null, pollTimer: null, pollAt: 0, elapsed: null, raw: "", source: "",
          busy: false, dispatching: false },
    ap: { id: null, busy: false, closed: false, key: null, msg: "", error: false, open: false }
  };
  /* 사진은 blob: URL 로 한 번만 받아 두고 화면을 다시 그려도 같은 주소를 쓴다 (재다운로드·누수 방지) */
  var MEDIA = { urls: {}, loading: {}, epoch: 0 };

  function store(key, value) {
    try {
      if (value === undefined) return localStorage.getItem("office.chef." + key);
      if (value === null) localStorage.removeItem("office.chef." + key);
      else localStorage.setItem("office.chef." + key, value);
    } catch (e) { /* 저장소가 막힌 화면 */ }
    return null;
  }
  function sstore(key, value) {
    try {
      if (value === undefined) return sessionStorage.getItem("office.chef." + key);
      if (value === null) sessionStorage.removeItem("office.chef." + key);
      else sessionStorage.setItem("office.chef." + key, value);
    } catch (e) { }
    return null;
  }

  /* ---------------------------------------------------------------- 통신 */
  function api(path, opts) {
    opts = opts || {};
    path = String(path).replace(/^\/+/, "").replace(/^chef\//, "");
    var ctrl = new AbortController();
    var timer = setTimeout(function () { ctrl.abort(); }, opts.timeout || 9500);
    var init = { method: opts.method || "GET", cache: "no-store", signal: ctrl.signal, headers: {} };
    if (opts.body !== undefined) {
      init.headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(opts.body);
    }
    return fetch("api/chef/" + path, init).then(function (res) {
      return res.json().catch(function () { return { ok: false, code: "bad_response", message: "응답을 읽지 못했어요 (" + res.status + ")" }; })
        .then(function (data) {
          if (!res.ok || !data || data.ok === false) {
            var err = new Error((data && data.message) || ("요청 실패 (" + res.status + ")"));
            err.code = (data && data.code) || ("http_" + res.status);
            err.status = res.status;
            if (data && data.current !== undefined) err.current = data.current;
            if (data && data.retry_after !== undefined) err.retryAfter = data.retry_after;
            throw err;
          }
          return data;
        });
    }).catch(function (e) {
      if (e && e.name === "AbortError") {
        var t = new Error("응답이 늦어 요청을 접었어요 — 잠시 뒤 다시 시도해 주세요.");
        t.code = "timeout";
        throw t;
      }
      throw e;
    }).finally(function () { clearTimeout(timer); });
  }

  /* ---------------------------------------------------------------- DOM */
  var ROOT = null;
  var HTML = [
    '<div class="f1" role="region" aria-label="F1 피트월 관제바">',
    '  <div class="f1-row f1-a">',
    '    <span class="f1-chef" id="f1Chef" title="작업 총괄셰프"><i aria-hidden="true">👨‍🍳</i>',
    '      <b id="f1ChefName">덱스</b><small id="f1ChefModel">gpt-6.3-astra</small></span>',
    '    <span class="f1-res" id="f1Reserve">예비 —</span>',
    '    <span class="f1-life" id="f1Life" data-st="wait"><i class="dot"></i><span id="f1LifeTxt">대기</span></span>',
    '  </div>',
    '  <div class="f1-row f1-b">',
    '    <span class="f1-lb">폰 AI</span>',
    '    <div class="cseg" id="f1Phone" role="group" aria-label="폰 AI 투입">',
    '      <button type="button" data-phone="none">없음</button>',
    '      <button type="button" data-phone="mungchi">뭉치</button>',
    '      <button type="button" data-phone="molkang">몰캉이</button>',
    '    </div>',
    '    <div class="cseg sm" id="f1Motion" role="group" aria-label="모션 강도">',
    '      <button type="button" data-motion="full">Full</button>',
    '      <button type="button" data-motion="low">Low</button>',
    '      <button type="button" data-motion="off">Off</button>',
    '    </div>',
    '  </div>',
    '  <div class="f1-row f1-c">',
    '    <button class="f1-nav" data-nav="-1" type="button" aria-label="이전 프로젝트">‹</button>',
    '    <div class="f1-track" id="f1Track" role="list" aria-label="Git 프로젝트 전광판"></div>',
    '    <button class="f1-nav" data-nav="1" type="button" aria-label="다음 프로젝트">›</button>',
    '    <button class="f1-refresh" id="f1ProjRefresh" type="button" aria-label="프로젝트 새로고침">↻</button>',
    '  </div>',
    '  <div class="f1-row f1-d">',
    '    <span class="f1-conn" id="f1Conn" data-st="wait"><i class="dot"></i><span id="f1ConnTxt">연결 확인 중</span></span>',
    '    <span class="f1-chip" id="f1Queue">대기열 —</span>',
    '    <button class="f1-chip" id="f1Appr" type="button">승인 —</button>',
    '    <button class="f1-chip" id="f1Back" type="button" aria-label="일반 사무실로 돌아가기">↩ 일반</button>',
    '  </div>',
    '  <div class="f1-pop" id="f1Pop" hidden></div>',
    '</div>',

    '<div class="ck-top">',
    '  <ol class="ck-steps" id="ckSteps" aria-label="4단계 진행">',
    '    <li data-step="1"><i>1</i><b>명세</b><small>—</small></li>',
    '    <li data-step="2"><i>2</i><b>분배</b><small>—</small></li>',
    '    <li data-step="3"><i>3</i><b>병렬 조리</b><small>—</small></li>',
    '    <li data-step="4"><i>4</i><b>조립·검수</b><small>—</small></li>',
    '  </ol>',
    '  <div class="ck-job">',
    '    <select id="ckJobSel" aria-label="작업 고르기"></select>',
    '    <b id="ckJobTitle">작업을 기다리는 중</b>',
    '    <span class="ck-chip" id="ckJobStatus" data-status="idle">대기</span>',
    '    <span class="ck-chip mono" id="ckElapsed">00:00</span>',
    '    <span class="ck-live" id="ckLive" data-state="off">이벤트 대기</span>',
    '  </div>',
    '</div>',

    '<div class="ctabs" role="tablist" aria-label="총괄셰프 화면">',
    '  <button type="button" data-tab="stage" role="tab" aria-selected="true">🍳 무대</button>',
    '  <button type="button" data-tab="dag" role="tab" aria-selected="false">🗂 분배표</button>',
    '  <button type="button" data-tab="talk" role="tab" aria-selected="false">💬 톡방<em id="tabTalkN" hidden></em></button>',
    '  <button type="button" data-tab="quick" role="tab" aria-selected="false">⚡ 전략</button>',
    '</div>',

    '<div class="ckbody" id="ckBody">',
    '  <section class="pane" data-pane="dag" hidden>',
    '    <div class="dag-h">파트 분배표 <small id="ckDagN">0</small></div>',
    '    <ol class="dag" id="ckDag"></ol>',
    '    <p class="emptymsg" id="ckDagEmpty" hidden>아직 분배된 파트가 없습니다 — ⚡ 전략으로 첫 작업을 시키면 여기에 뜹니다.</p>',
    '  </section>',
    '  <section class="pane" data-pane="stage">',
    '    <div class="podium" id="ckChef">',
    '      <div class="pod-main"><span class="pod-ic" aria-hidden="true">👨‍🍳</span>',
    '        <b id="ckChefName">덱스</b><small id="ckChefModel">gpt-6.3-astra</small>',
    '        <span class="pod-life" id="ckChefLife">대기</span></div>',
    '      <div class="pod-res" id="ckReserve"></div>',
    '      <ol class="pod-hand" id="ckHandoffs" aria-label="승계 이력"></ol>',
    '    </div>',
    '    <div class="stations" id="ckStations"></div>',
    '    <div class="ckwarn" id="ckWarn" role="status" hidden></div>',
    '    <details class="feed" id="ckFeed" open>',
    '      <summary>티키타카 <small id="ckFeedNote">실제 이벤트만</small></summary>',
    '      <ol id="ckFeedList" aria-label="티키타카 이벤트"></ol>',
    '      <p class="feedempty" id="ckFeedEmpty" hidden>아직 이벤트가 없습니다.</p>',
    '    </details>',
    '  </section>',
    '  <section class="pane" data-pane="talk" hidden>',
    '    <div class="tp-head">',
    '      <button id="tpBack" type="button" hidden>← 목록</button>',
    '      <b id="tpTitle">AI 톡방</b>',
    '      <span class="ck-chip" id="tpStatus">대기</span>',
    '    </div>',
    '    <div class="tp-threads" id="tpThreads"></div>',
    '    <div id="tpThread" hidden>',
    '      <div class="tp-filters">',
    '        <div class="cseg sm" id="tpAgents" role="group" aria-label="담당 필터">',
    '          <button type="button" data-agent="all" aria-pressed="true">전체</button>',
    '          <button type="button" data-agent="codex" aria-pressed="false">덱스</button>',
    '          <button type="button" data-agent="claude" aria-pressed="false">로두</button>',
    '          <button type="button" data-agent="gemini" aria-pressed="false">나이</button>',
    '          <button type="button" data-agent="grok" aria-pressed="false">록</button>',
    '        </div>',
    '        <select id="tpKind" aria-label="종류 필터">',
    '          <option value="">전체</option><option value="user">지시</option>',
    '          <option value="agent">담당자</option><option value="system">시스템</option>',
    '          <option value="approval">승인</option><option value="media">사진</option>',
    '        </select>',
    '        <button type="button" id="tpErr" aria-pressed="false">⚠️ 오류</button>',
    '        <button type="button" id="tpTaskFilter" hidden></button>',
    '      </div>',
    '      <ol class="tp-tl" id="tpTL" aria-live="polite"></ol>',
    '    </div>',
    '    <p class="tp-empty" id="tpEmpty">작업이 없습니다 — ⚡ 전략에서 첫 작업을 시키면 여기에 대화가 생깁니다.</p>',
    '    <div class="tp-wrap">',
    '      <div class="tp-ment" id="tpMent" role="listbox" aria-label="멘션할 담당자" hidden></div>',
    '      <div class="tp-compose">',
    '        <div class="tp-strip" id="tpStrip"></div>',
    '        <div class="tp-row">',
    '          <button class="ic" id="tpAttach" type="button" aria-label="사진 첨부">📎</button>',
    '          <input type="file" id="tpFile" accept="image/png,image/jpeg,image/webp,image/gif" multiple hidden>',
    '          <textarea id="tpInput" rows="2" enterkeyhint="enter" autocomplete="off" spellcheck="false"',
    '            placeholder="@덱스 처럼 멘션으로 지시 (사진은 📎)"></textarea>',
    '          <button class="send" id="tpSend" type="button">보내기</button>',
    '        </div>',
    '        <div class="tp-foot"><span id="tpIntent">지시로 판정됩니다</span><span id="tpBusy" hidden>전송 중…</span></div>',
    '      </div>',
    '    </div>',
    '  </section>',
    '  <section class="pane" data-pane="quick" hidden>',
    '    <div class="qp">',
    '      <label for="qpText">무엇을 시킬까요? — 전략을 먼저 받고, 고쳐서 바로 시킵니다</label>',
    '      <textarea id="qpText" rows="4" placeholder="예) 출판 관제실에 2권 표지 3안 비교표 만들어서 노션에 올려 줘"></textarea>',
    '      <div class="qp-row">',
    '        <button id="qpAsk" type="button" class="pri">⚡ 전략 받기</button>',
    '        <span class="qp-hint" id="qpHint">읽기 전용 · AI 1회</span>',
    '      </div>',
    '      <div class="qp-sec" id="qpSec" hidden>분석 중… <b id="qpSecN">0초</b>',
    '        <button id="qpCancel" type="button">취소</button></div>',
    '      <div class="qp-card" id="qpCard" hidden></div>',
    '    </div>',
    '  </section>',
    '</div>',

    '<div class="appr" id="apBar" hidden role="region" aria-labelledby="apTitle">',
    '  <div class="ap-main">',
    '    <b id="apTitle">승인 요청</b>',
    '    <span class="ck-chip" id="apRisk">보통</span>',
    '    <p id="apSum"></p>',
    '    <button id="apDetailBtn" type="button" class="lnk">상세</button>',
    '    <pre id="apDetail" hidden></pre>',
    '  </div>',
    '  <div class="ap-acts">',
    '    <button id="apOk" type="button" class="ok">✅ 승인</button>',
    '    <button id="apNo" type="button" class="no">⛔ 거절</button>',
    '  </div>',
    '  <p class="ap-state" id="apState" role="status"></p>',
    '</div>',
    '<div class="toast" id="chefToast" hidden role="status" aria-live="polite"></div>'
  ].join("\n");

  var toastTimer = null;
  function toast(msg) {
    var box = $("#chefToast", ROOT);
    if (!box) return;
    box.textContent = msg;
    box.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { box.hidden = true; }, 4200);
  }

  function build() {
    var main = document.querySelector("main") || document.body;
    var wrap = mk("div");
    wrap.id = "chefRoot";
    wrap.hidden = true;
    wrap.innerHTML = HTML;
    main.appendChild(wrap);
    ROOT = wrap;

    // 모드 스위치는 헤더 안 두 번째 줄 전체 폭 — 처음 연 사람도 새 화면을 바로 찾는다.
    var head = document.querySelector("header.top") || document.querySelector(".top");
    if (head && !document.getElementById("chefModeSw")) {
      var sw = mk("div", "modesw");
      sw.id = "chefModeSw";
      sw.setAttribute("role", "group");
      sw.setAttribute("aria-label", "화면 모드 전환");
      sw.innerHTML =
        '<button type="button" data-mode="normal" aria-pressed="false"><i aria-hidden="true">🏢</i>일반 사무실</button>' +
        '<button type="button" data-mode="chef" aria-pressed="true"><i aria-hidden="true">🍳</i>총괄셰프</button>';
      head.appendChild(sw);
      head.classList.add("has-modesw");
      $$("button", sw).forEach(function (b) {
        b.addEventListener("click", function () {
          if (b.dataset.mode === S.mode) return;
          setMode(b.dataset.mode);
        });
      });
    }
  }

  function syncModeUI() {
    var sw = document.getElementById("chefModeSw");
    if (sw) {
      $$("button", sw).forEach(function (b) {
        b.setAttribute("aria-pressed", String(b.dataset.mode === S.mode));
      });
    }
  }

  /* 일반 사무실 화면(폴링·무대)은 총괄셰프에서 쉰다 — 둘이 동시에 돌면 발열·요청이 두 배다. */
  function pauseNormal() {
    try { if (window.OFFICE_LIFE && window.OFFICE_LIFE.pause) window.OFFICE_LIFE.pause(); } catch (e) { }
    try { if (window.HOLO && window.HOLO.suspend) window.HOLO.suspend(); } catch (e) { }
  }
  function resumeNormal() {
    try { if (window.OFFICE_LIFE && window.OFFICE_LIFE.resume) window.OFFICE_LIFE.resume(); } catch (e) { }
    try { if (window.HOLO && window.HOLO.resume) window.HOLO.resume(); } catch (e) { }
  }

  /* ---------------------------------------------------------------- 모드 */
  function setMode(mode, save) {
    S.mode = mode === "chef" ? "chef" : "normal";
    document.body.classList.toggle("chef-on", S.mode === "chef");
    if (ROOT) ROOT.hidden = S.mode !== "chef";
    syncModeUI();
    if (save !== false) store("mode", S.mode);
    if (S.mode === "chef") {
      pauseNormal();
      if (!S.jobId) S.jobId = sstore("job") || null;
      watchF1();
      sync(true);
      startTick();
      if (!projects.length) loadProjects();
    } else {
      stopPoll();
      clearInterval(S.tickTimer);
      S.tickTimer = null;
      // 일반 모드로 나가면 전략 티켓 폴링도 같이 접는다 — 안 보이는 화면이 150초씩 요청을 계속 보내지 않게.
      qpReset();
      qpBusy(false);
      resumeNormal();
    }
  }

  function setMotion(value) {
    if (["full", "low", "off"].indexOf(value) < 0) return;
    S.motion = value;
    if (ROOT) ROOT.dataset.motion = value;
    $$("#f1Motion [data-motion]").forEach(function (b) {
      b.setAttribute("aria-pressed", String(b.dataset.motion === value));
    });
    store("motion", value);
  }

  function setPhone(value) {
    S.phone = ["none", "mungchi", "molkang"].indexOf(value) >= 0 ? value : "none";
    $$("#f1Phone [data-phone]").forEach(function (b) {
      b.setAttribute("aria-pressed", String(b.dataset.phone === S.phone));
    });
    store("phone", S.phone);
  }

  function setTab(tab) {
    S.tab = tab;
    $$(".ctabs [data-tab]").forEach(function (b) {
      b.setAttribute("aria-selected", String(b.dataset.tab === tab));
    });
    if (ROOT) ROOT.dataset.compact = (tab === "talk" || tab === "quick") ? "1" : "0";
    applyPanes();
    sstore("tab", tab);
    if (S.mode === "chef") renderApproval();
    if (tab === "talk") renderTalk(true);
    if (tab === "quick") setTimeout(function () { var t = $("#qpText"); if (t && !t.value) t.focus({ preventScroll: true }); }, 60);
  }

  function applyPanes() {
    var wide = window.matchMedia("(min-width:980px)").matches;
    var both = wide && (S.tab === "stage" || S.tab === "dag");
    $$(".pane", ROOT).forEach(function (p) {
      var name = p.dataset.pane;
      var show = name === S.tab || (both && (name === "stage" || name === "dag"));
      p.hidden = !show;
    });
    $("#ckBody", ROOT).classList.toggle("two", both);
  }

  /* ---------------------------------------------------------------- 폴링 */
  function stopPoll() {
    clearTimeout(S.pollTimer);
    S.pollTimer = null;
  }
  function schedule(ms) {
    stopPoll();
    if (S.mode !== "chef") return;
    S.pollTimer = setTimeout(sync, ms);
  }
  /* F1이 화면 위에 붙었는지 — 붙은 때만 노치 자리를 같은 배경으로 덮는다 */
  var f1ScrollQueued = false;
  function measureF1() {
    if (!ROOT) return;
    var f1 = $(".f1", ROOT);
    if (!f1) return;
    var h = f1.offsetHeight || 0;
    if (h && h !== S.f1h) {
      S.f1h = h;
      ROOT.style.setProperty("--f1h", h + "px");
    }
  }
  function stuckF1() {
    if (!ROOT) return;
    var f1 = $(".f1", ROOT);
    if (!f1) return;
    var stuck = S.mode === "chef" && f1.getBoundingClientRect().top <= 0.5;
    if (stuck !== (ROOT.className.indexOf("f1-stuck") >= 0)) ROOT.classList.toggle("f1-stuck", stuck);
    measureF1();
  }
  function watchF1() {
    if (watchF1.done) return;
    watchF1.done = true;
    document.addEventListener("scroll", function () {
      if (f1ScrollQueued) return;
      f1ScrollQueued = true;
      requestAnimationFrame(function () { f1ScrollQueued = false; stuckF1(); });
    }, { passive: true });
    window.addEventListener("resize", function () { measureF1(); stuckF1(); });
    stuckF1();
  }
  function pollDelay() {
    if (S.fails) return Math.min(20000, 3500 * S.fails);
    if (S.job && ["running", "assembling", "reviewing"].indexOf(S.job.status) >= 0) return 2500;
    if (S.job && (S.job.status === "approval_pending" || S.job.status === "phone_ai_wait" || S.job.status === "queued")) return 3500;
    if (S.tab === "talk" && S.talk.open) return 4000;
    return 7000;
  }

  function sync(force) {
    stopPoll();
    if (S.mode !== "chef") return;
    if (document.hidden && !force) { schedule(9000); return; }
    // 작업을 바꾼 뒤 늦게 도착한 이전 응답이 새 화면을 덮지 않게 세대를 센다.
    var gen = ++S.gen, want = S.jobId || "";
    var q = [];
    if (S.jobId) {
      q.push("job_id=" + encodeURIComponent(S.jobId));
      if (S.lastId) q.push("after=" + encodeURIComponent(S.lastId));
    }
    api("sync" + (q.length ? "?" + q.join("&") : "")).then(function (d) {
      if (gen !== S.gen || (S.jobId || "") !== want) return;
      S.fails = 0;
      S.lastOk = Date.now();
      noteSkew(d.now);
      applySync(d, force);
      schedule(pollDelay());
    }).catch(function (e) {
      if (gen !== S.gen) return;
      S.fails += 1;
      renderConn("off", connLabel(e));
      schedule(pollDelay());
    });
  }

  /* 폰과 PC 시계가 다르면 '경과 3분 전' 같은 표시가 틀어진다 — 서버가 준 지금 시각으로 보정한다. */
  function noteSkew(serverIso) {
    var t = serverIso ? Date.parse(serverIso) : NaN;
    if (!isFinite(t)) return;
    var delta = Date.now() - t;
    S.skew = Math.abs(delta) > 2000 && Math.abs(delta) < 30 * 60 * 1000 ? delta : 0;
  }
  function serverNow() { return Date.now() - S.skew; }

  function connLabel(e) {
    var code = (e && e.code) || "";
    if (code === "timeout" || code === "slow") return "응답 지연 — 잠시 뒤 재시도";
    if (code === "tunnel_down") return "터널 끊김 — PC 연결 다시 확인";
    if (code === "bridge_down") return "사무실(8765) 꺼짐 — PC에서 start_office 실행";
    if (code === "auth" || code === "forbidden_role") return "PC가 토큰을 거부함";
    if (code === "tunnel_suspect") return "터널 응답 이상";
    if (code === "bad_path") return "PC 주소 형식이 잘못됨 — 설정 확인";
    if (code === "not_configured") return "PC 주소 미설정";
    return clip((e && e.message) || "PC 응답 없음", 30);
  }

  function applySync(d, force) {
    S.agents = d.agents || S.agents;
    S.health = d.health || {};
    if (!Array.isArray(d.jobs) || !d.jobs.length) {
      // 작업이 하나도 없으면 이전 화면을 비운다.
      S.jobs = [];
    } else {
      S.jobs = d.jobs;
    }
    S.threads = d.threads || [];
    if (S.jobId && !d.job) {
      // 사라진 작업(정리·다른 PC) — 목록 첫 작업으로 물러난다.
      S.jobId = null;
      S.job = null; S.tasks = []; S.approvals = []; S.events = []; S.lastId = "";
      sstore("job", null);
    }
    if (!S.jobId && S.jobs.length) {
      var pick = S.jobs[0].job_id;
      S.jobId = pick;
      sstore("job", pick);
      // PC가 작업 목록은 주는데 상태는 안 주는 경우 — 한 번만 자동 선택하고 다시 묻는다.
      if (!force) { sync(true); return; }
    }
    if (d.job && d.job.job_id === S.jobId) {
      S.job = d.job;
      S.tasks = d.tasks || [];
      S.approvals = d.approvals || [];
      S.queue = d.queue || null;
      S.unreviewed = !!d.unreviewed;
      mergeEvents(d.events || []);
      S.lastId = d.last_event_id || S.lastId;
    } else if (!S.jobId) {
      S.job = null; S.tasks = []; S.approvals = []; S.events = []; S.lastId = "";
    }
    if (d.chef_error) {
      renderConn("off", "셰프 꺼짐");
    } else {
      renderConn(d.health && d.health.enabled ? "on" : "off",
        d.health && d.health.enabled ? ("폴링 " + Math.round(pollDelay() / 1000) + "초") : "셰프 꺼짐");
    }
    renderAll();
    if (S.tab === "talk" && S.talk.open) syncTalk();
  }

  function mergeEvents(rows) {
    if (!rows.length) return;
    var seen = {};
    S.events.forEach(function (e) { seen[e.event_id] = 1; });
    rows.forEach(function (e) {
      if (!e || !e.event_id || seen[e.event_id]) return;
      seen[e.event_id] = 1;
      S.events.push(e);
    });
    S.events.sort(function (a, b) { return a.event_id < b.event_id ? -1 : 1; });
    if (S.events.length > 160) S.events = S.events.slice(-160);
  }

  /* ---------------------------------------------------------------- 렌더 */
  function primaryAgent() {
    if (S.job && S.job.dispatch_agent) return S.job.dispatch_agent;
    var running = S.tasks.filter(function (t) { return t.status === "running" && t.agent; })[0];
    if (running) return running.agent;
    var withAgent = S.tasks.filter(function (t) { return t.agent; })[0];
    return (withAgent && withAgent.agent) || "codex";
  }
  function modelOf(agent) {
    var info = S.agents[agent];
    return (info && info.model) || AMODEL[agent] || "모델 미제공";
  }

  function renderAll() {
    renderF1();
    renderSteps();
    renderJobLine();
    renderDag();
    renderStage();
    renderFeed();
    renderApproval();
    renderTalk(false);
    measureF1();
    stuckF1();
  }

  function renderConn(st, text) {
    var box = $("#f1Conn", ROOT);
    if (!box) return;
    box.dataset.st = st;
    put($("#f1ConnTxt", ROOT), text || "—");
  }

  function renderF1() {
    var primary = primaryAgent();
    // 셰프 이름과 모델은 같은 담당자 기준 — 다른 사람 작업 모델을 붙이면 '로두 gpt-6.3'처럼 엉킨다
    var cur = S.tasks.filter(function (t) { return t.agent === primary && t.status === "running"; })[0] ||
      S.tasks.filter(function (t) { return t.agent === primary; })[0];
    put($("#f1ChefName", ROOT), ASHORT[primary] || primary);
    put($("#f1ChefModel", ROOT), (cur && cur.model) || modelOf(primary));
    var backups = AGENTS.filter(function (a) { return a !== primary; });
    put($("#f1Reserve", ROOT), "예비 " + backups.map(function (a) { return ASHORT[a]; }).join(" → "));
    var last = S.events[S.events.length - 1];
    var at = last ? stamp(last.at) : (S.job ? stamp(S.job.created_at) : null);
    var stopped = S.job && STOPPED.indexOf(S.job.status) >= 0;
    var life = $("#f1Life", ROOT);
    var sec = age(at);
    var stale = S.job && ["running", "assembling", "reviewing"].indexOf(S.job.status) >= 0 && sec != null && sec >= 120;
    life.dataset.st = S.job ? (stale ? "bad" : "on") : "wait";
    put($("#f1LifeTxt", ROOT), sec == null ? "대기" : (ago(sec) + (stale ? " 무응답" : " 활동")));
    $("#f1Chef", ROOT).dataset.stale = String(!!stale || !!stopped);

    var pending = S.approvals.filter(function (a) { return a.status === "pending"; }).length;
    var queueLen = S.queue ? S.queue.length : (S.health.queue || 0);
    var queuePos = (S.queue && S.queue.queue_position) || (S.job && S.job.queue_position) || 0;
    put($("#f1Queue", ROOT), queuePos > 0 ? ("대기 " + queuePos + "번째") : (queueLen ? ("대기열 " + queueLen + "건") : "대기열 없음"));
    put($("#f1Appr", ROOT), pending ? ("승인 대기 " + pending + "건") : "승인 없음");
    $("#f1Appr", ROOT).dataset.hot = pending ? "1" : "0";

    var sel = $("#ckJobSel", ROOT);
    if (sel) {
      var sig = S.jobs.map(function (j) { return j.job_id + ":" + j.status + ":" + j.title; }).join("|");
      if (sel.dataset.sig !== sig) {
        sel.dataset.sig = sig;
        sel.innerHTML = S.jobs.length
          ? S.jobs.map(function (j) {
            return '<option value="' + esc(j.job_id) + '">' + esc(clip(j.title, 36) || j.job_id) + "</option>";
          }).join("")
          : '<option value="">작업 없음</option>';
      }
      if (S.jobId) sel.value = S.jobId;
      // 작업이 하나뿐이면 고를 것이 없다 — 제목 줄만 남긴다.
      sel.hidden = S.jobs.length < 2;
      sel.style.display = S.jobs.length < 2 ? "none" : "";
      sel.disabled = !S.jobs.length;
    }
  }

  function renderSteps() {
    var job = S.job, tasks = S.tasks || [];
    var count = tasks.length;
    var complete = tasks.filter(function (t) { return t.status === "done"; }).length;
    var phase = job && job.phase, state = job && job.status;
    var last = job && (["assemble", "review", "done"].indexOf(phase) >= 0 ||
      ["assembling", "reviewing", "done"].indexOf(state) >= 0 ||
      tasks.some(function (t) { return ["assemble", "review"].indexOf(t.phase) >= 0 && t.status === "running"; }));
    var cooking = job && (phase === "work" || state === "running" ||
      tasks.some(function (t) { return t.attempt_no || t.status === "running"; }));
    var step = !job ? 0 : last ? 4 : cooking ? 3 :
      (count && ["draft", "phone_ai_wait", "approval_pending"].indexOf(state) < 0 ? 2 : 1);
    function phaseState(key) {
      if (key === "review" && (S.unreviewed || (job && job.unreviewed))) return "미실시";
      var rows = tasks.filter(function (t) { return t.phase === key; });
      if (!rows.length) return "없음";
      if (rows.every(function (t) { return t.status === "done"; })) return "완료";
      if (rows.some(function (t) { return t.status === "failed"; })) return "실패";
      if (rows.some(function (t) { return t.status === "running"; })) return "진행";
      if (rows.some(function (t) { return t.status === "stopped"; })) return "중단";
      return "대기";
    }
    function shortPhase(v) { return v === "없음" ? "—" : v; }
    var labels = [
      job ? label(STATE_LABEL, state) : "—",
      "계획 " + count + "건",
      "완료 " + complete + "/" + count,
      "조립 " + shortPhase(phaseState("assemble")) + " ·검수 " + shortPhase(phaseState("review"))
    ];
    $$("#ckSteps li", ROOT).forEach(function (li) {
      var i = Number(li.dataset.step);
      var selected = i === step && state !== "done";
      li.dataset.state = (i < step || state === "done") ? "done" : selected ? (STOPPED.indexOf(state) >= 0 ? "stopped" : "active") : "idle";
      if (selected) li.setAttribute("aria-current", "step"); else li.removeAttribute("aria-current");
      put($("small", li), job ? labels[i - 1] : "—");
    });
    put($("#ckDagN", ROOT), count);
  }

  function renderJobLine() {
    var job = S.job;
    put($("#ckJobTitle", ROOT), (job && job.title) || "작업을 기다리는 중");
    var chip = $("#ckJobStatus", ROOT);
    var st = job ? job.status : "idle";
    chip.dataset.status = st;
    put(chip, st === "done" && S.unreviewed ? "완료 · 미검수" : label(STATE_LABEL, st));
    var live = $("#ckLive", ROOT);
    live.dataset.state = S.fails ? "off" : (S.health && S.health.enabled ? "poll" : "off");
    put(live, S.fails ? "연결 끊김" : S.health && S.health.enabled ? "폴링 연결" : "셰프 꺼짐");
    tickDuration();
  }

  function tickDuration() {
    var job = S.job;
    var el = $("#ckElapsed", ROOT);
    if (!el) return;
    if (!job) { put(el, "00:00"); return; }
    var started = stamp(job.created_at);
    var running = ["running", "assembling", "reviewing"].indexOf(job.status) >= 0;
    var ended = running ? null : stamp(job.status === "done" ? job.updated_at || job.created_at : job.created_at);
    var sec = started ? ((ended || serverNow()) - started) / 1000 : null;
    put(el, duration(sec));
  }

  function renderDag() {
      var tasks = S.tasks || [];
    var sig = tasks.map(function (t) {
      return [t.task_id, t.status, t.agent, t.title, arr(t.depends_on).length, arr(t.write_scope).length,
        t.model, t.timeout_s, t.max_attempts].join("~");
    }).join("|");
    var box = $("#ckDag", ROOT);
    if (box.dataset.sig !== sig) {
      box.dataset.sig = sig;
      box.innerHTML = tasks.map(function (t) {
      var deps = arr(t.depends_on), scope = arr(t.write_scope), criteria = arr(t.done_criteria);
      var limits = join(t.timeout_s > 0 && "제한 " + (t.timeout_s % 60 ? t.timeout_s + "초" : t.timeout_s / 60 + "분"),
        t.max_attempts > 0 && "최대 " + t.max_attempts + "회");
      return '<li class="ord" data-status="' + esc(t.status) + '" data-task="' + esc(t.task_id) + '">' +
        '<button class="ord-open" type="button" aria-label="#' + esc(t.task_id) + " " + esc(t.title) + ' — 톡방에서 보기">' +
        "<i>#" + esc(t.task_id) + "</i><b>" + esc(t.title || "—") + "</b>" +
        '<span class="ck-chip" data-status="' + esc(t.status) + '">' + esc(label(STATE_LABEL, t.status)) + "</span></button>" +
        '<p class="ord-meta">담당 ' + esc(ASHORT[t.agent] || t.agent || "미정") + " · " + esc(t.model || modelOf(t.agent)) + "</p>" +
        '<p class="ord-scope">' + esc(join(deps.length ? "← " + deps.join(", ") : "의존 없음", "쓰기 " + scope.length + "곳")) + "</p>" +
        "<details><summary>완료 기준</summary><p>" +
        esc((criteria.length ? criteria.join("\n") : "지정된 기준 없음") + (limits ? "\n" + limits : "")) + "</p></details></li>";
      }).join("");
      $$(".ord-open", box).forEach(function (btn) {
        btn.addEventListener("click", onOrdOpen);
      });
    }
    $("#ckDagEmpty", ROOT).hidden = tasks.length > 0;
  }

  function onOrdOpen(e) {
    var btn = e.currentTarget;
    var li = btn.closest(".ord");
    S.talk.task = li.dataset.task;
    setTab("talk");
    if (S.jobId) openThread(S.jobId, S.talk.task);
  }

  function renderStage() {
    var primary = primaryAgent();
    put($("#ckChefName", ROOT), ASHORT[primary] || primary);
    put($("#ckChefModel", ROOT), modelOf(primary));
    var backs = AGENTS.filter(function (a) { return a !== primary; });
    var handoff = S.events.filter(function (e) { return e.type === "task.handed_off"; }).slice(-1)[0];
    var activeAgent = (handoff && handoff.payload && handoff.payload.agent) || primary;
    var res = $("#ckReserve", ROOT);
    if (res.dataset.sig !== backs.join(",")) {
      res.dataset.sig = backs.join(",");
      res.innerHTML = backs.map(function (a) { return "<span></span>"; }).join("");
    }
    $$("span", res).forEach(function (sp, i) {
      var a = backs[i];
      sp.dataset.state = a === activeAgent ? "active" : "idle";
      put(sp, ASHORT[a]);
    });
    var hand = $("#ckHandoffs", ROOT);
    var rows = S.events.filter(function (e) { return e.type === "task.handed_off"; }).slice(-3);
    hand.innerHTML = rows.map(function (e) {
      var p = e.payload || {};
      return "<li>" + esc(ASHORT[p.previous_agent] || p.previous_agent || "?") + " → " +
        esc(ASHORT[p.agent] || p.agent || "?") + (e.task_id ? " #" + esc(e.task_id) : "") + "</li>";
    }).join("");

    var grid = $("#ckStations", ROOT);
    if (!grid.dataset.built) {
      grid.dataset.built = "1";
      grid.innerHTML = AGENTS.map(function (a) {
        return '<article class="stn" data-agent="' + a + '" data-state="idle">' +
          "<header><b>" + esc(ANAME[a]) + '</b><span class="ck-chip" data-status="idle">대기</span></header>' +
          '<p class="stn-model"></p><p class="stn-task"></p><p class="stn-meta"></p>' +
          '<ul class="stn-crew"></ul><span class="stn-plate" hidden aria-label="완료">✓</span></article>';
      }).join("");
    }
    var lastByTask = {};
    S.events.forEach(function (e) { if (e.task_id) lastByTask[e.task_id] = e; });
    AGENTS.forEach(function (a) {
      var card = $('.stn[data-agent="' + a + '"]', grid);
      var rows = S.tasks.filter(function (t) { return t.agent === a; });
      var current = rows.filter(function (t) { return t.status === "running"; })[0] ||
        rows.filter(function (t) { return t.status === "failed"; })[0] ||
        rows.filter(function (t) { return t.status === "pending" || t.status === "assigned"; })[0] ||
        rows[rows.length - 1];
      var state = current ? current.status : "idle";
      card.dataset.state = state;
      var chip = $(".ck-chip", card);
      chip.dataset.status = state;
      put(chip, label(STATE_LABEL, state));
      var model = $(".stn-model", card), task = $(".stn-task", card), meta = $(".stn-meta", card);
      var plate = $(".stn-plate", card);
      model.hidden = task.hidden = meta.hidden = !current;
      put(model, current ? (current.model || modelOf(a)) : "");
      put(task, current ? (current.title || current.task_id) : "");
      plate.hidden = state !== "done";
      var crew = $(".stn-crew", card);
      var workers = rows.filter(function (t) {
        return ["running", "assigned", "pending", "failed", "rejected"].indexOf(t.status) >= 0 || t.status === "done";
      }).slice(-3);
      var crewSig = workers.map(function (t) { return [t.task_id, t.status, t.model, t.title].join("~"); }).join("|");
      if (crew.dataset.sig !== crewSig) {
        crew.dataset.sig = crewSig;
        crew.innerHTML = workers.map(function (t) {
          return '<li data-state="' + esc(t.status) + '">' + esc(clip(t.model || "모델 미제공", 16)) + " · " +
            esc(clip(t.title, 18)) + " · " + esc(label(STATE_LABEL, t.status)) + "</li>";
        }).join("");
      }
      if (!current) { put(meta, ""); return; }
      var started = stamp(current.started_at) || (lastByTask[current.task_id] && stamp(lastByTask[current.task_id].at));
      var activity = stamp(current.last_activity_at) || (lastByTask[current.task_id] && stamp(lastByTask[current.task_id].at));
      var running = current.status === "running";
      var elapsed = current.elapsed;
      if (typeof elapsed === "string" && elapsed.indexOf(":") >= 0) { /* 서버 표기 그대로 */ }
      else if (elapsed == null) elapsed = started ? ((stamp(current.finished_at) || (running ? serverNow() : activity) || serverNow()) - started) / 1000 : null;
      var lastSec = age(activity);
      var waiting = !current.attempt_no && !started && lastSec == null && ["pending", "assigned"].indexOf(current.status) >= 0;
      put(meta, waiting ? "시작 전" : join(
        "시도 " + (current.attempt_no == null ? "—" : current.attempt_no) + "회",
        "경과 " + duration(elapsed),
        lastSec == null ? "활동 시각 미수신" : ago(lastSec).replace(" 전", " 전 활동")
      ));
      meta.dataset.stale = String(running && lastSec != null && lastSec >= 120);
    });

    var warn = $("#ckWarn", ROOT);
    var notes = [];
    if (S.job && S.job.status === "needs_human") notes.push("사람 확인 필요");
    if (S.job && S.job.status === "stalled") notes.push("정체 확인");
    if (S.tasks.some(function (t) { return t.status === "stalled"; })) notes.push("정체 과제 있음");
    if (handoff) notes.push("승계 · " + (ASHORT[handoff.payload && handoff.payload.agent] || "담당 교체"));
    if (S.job && S.job.status === "failed") notes.push("작업 실패");
    if (S.tasks.some(function (t) { return t.reason === "quota"; })) notes.push("모델 한도");
    warn.textContent = notes.join(" · ");
    warn.hidden = !notes.length;
  }

  function renderFeed() {
    var list = $("#ckFeedList", ROOT);
    var rows = S.events.filter(function (e) { return e.type !== "chat.read" && e.type !== "task.progress"; });    var grouped = [];
    rows.forEach(function (e) {
      var p = e.payload || {};
      var who = e.type === "task.handed_off" && p.previous_agent
        ? (ASHORT[p.previous_agent] || p.previous_agent) + " → " + (ASHORT[p.agent] || p.agent || "?")
        : (p.agent ? (ASHORT[p.agent] || p.agent) : "");
      var reason = p.reason ? label(REASON, p.reason, "") : "";
      var detail = p.message || p.summary || p.caption || "";
      var text = join(who, e.task_id ? "#" + e.task_id : "", label(CAPTION, e.type, e.type), clip(detail, 70), reason);
      var at = stamp(e.at);
      var prev = grouped[grouped.length - 1];
      if (prev && prev.text === text && at && prev.at && at >= prev.at && at - prev.at <= 3000) {
        prev.count++; prev.at = at;
      } else {
        grouped.push({ id: e.event_id, type: e.type, text: text, at: at, count: 1 });
      }
    });
    var feed = grouped.slice(-40);
    var sig = feed.map(function (g) { return g.id + ":" + g.count; }).join("|");
    if (list.dataset.sig !== sig) {
      list.dataset.sig = sig;
      list.innerHTML = feed.map(function (g) {
        return '<li data-type="' + esc(g.type) + '"><time>' + esc(clock(g.at, true)) + "</time><span>" +
          esc(g.text) + (g.count > 1 ? " ×" + g.count : "") + "</span></li>";
      }).join("");
      if (feed.length) list.scrollTop = list.scrollHeight;
    }
    $("#ckFeedEmpty", ROOT).hidden = feed.length > 0;
    var note = $("#ckFeedNote", ROOT);
    put(note, S.jobId ? "실제 이벤트 · " + feed.length + "건" : "실제 이벤트만");
  }

  function renderApproval() {
    var bar = $("#apBar", ROOT);
    var pending = S.approvals.filter(function (a) { return a.status === "pending"; });
    var target = null;
    if (S.job && S.job.approval_id) {
      target = pending.filter(function (a) { return a.approval_id === S.job.approval_id; })[0] || null;
    }
    if (!target) target = pending[0] || null;
    if (target && S.tab !== "stage") target = null;
    if (!target) {
      bar.hidden = true;
      if (S.ap.id) S.ap = { id: null, busy: false, closed: false, key: null, msg: "", error: false, open: false };
      return;
    }
    if (S.ap.id !== target.approval_id) {
      S.ap = { id: target.approval_id, busy: false, closed: false, key: null, msg: "", error: false, open: false };
    }
    S.ap.req = target;
    bar.hidden = false;
    var kind = label(KIND_LABEL, target.kind, "작업");
    var action = target.payload && target.payload.action_type;
    put($("#apTitle", ROOT), join(kind + " 승인 요청", action || ""));
    var risk = $("#apRisk", ROOT);
    risk.dataset.status = target.risk === "high" || target.risk === "critical" ? "needs_human" : "pending";
    put(risk, "위험도 " + label(RISK_LABEL, target.risk, "미제공"));
    put($("#apSum", ROOT), target.summary || "요약 미제공");
    var detail = [target.detail, (target.payload && arr(target.payload.write_scope).length)
      ? "쓰기 범위\n" + arr(target.payload.write_scope).join("\n") : "",
      arr(target.tasks).map(function (t) {
        return join("#" + t.task_id, t.title, ASHORT[t.agent] || t.agent, t.model, arr(t.write_scope).join(", "));
      }).join("\n")].filter(Boolean).join("\n") || "상세 미제공";
    put($("#apDetail", ROOT), detail);
    $("#apDetail", ROOT).hidden = !S.ap.open;
    put($("#apDetailBtn", ROOT), S.ap.open ? "상세 접기" : "상세");
    var st = $("#apState", ROOT);
    st.dataset.error = String(!!S.ap.error);
    put(st, S.ap.busy ? "처리 중…" : (S.ap.msg || ""));
    $("#apOk", ROOT).disabled = $("#apNo", ROOT).disabled = !!(S.ap.busy || S.ap.closed);
  }

  function decide(action) {
    var d = S.ap;
    if (!d || !d.id || !S.jobId || d.busy || d.closed) return;
    d.busy = true; d.error = false; d.msg = "";
    renderApproval();
    if (!d.key) d.key = uuid();
    api(action, { method: "POST", body: { job_id: S.jobId, approval_id: d.id, idempotency_key: d.key } })
      .then(function (out) {
        var ap = out.approval || {};
        var channel = { pc: "PC", phone: "폰", auto: "자동" }[ap.channel] || "폰";
        d.closed = true;
        d.msg = join(label(STATE_LABEL, ap.status || (action === "approve" ? "granted" : "rejected")), channel + "에서 결정");
        toast(d.msg);
      })
      .catch(function (e) {
        if (e && e.code === "already_decided") {
          d.closed = true;
          var cur = e.current && typeof e.current === "object" ? e.current : null;
          var done = cur ? label(STATE_LABEL, cur.status || (cur.granted ? "granted" : "rejected")) : "";
          d.msg = "이미 결정된 승인이에요" + (done ? " — " + done + "로 확정" : " — 새 상태를 불러옵니다");
        } else {
          d.error = true;
          d.msg = (e && e.message) || "결정을 보내지 못했어요";
        }
      })
      .finally(function () {
        d.busy = false;
        if (S.ap === d) renderApproval();
        sync(true);
      });
  }

  /* ---------------------------------------------------------------- 톡방 */
  function threadOf(jobId) {
    return S.threads.filter(function (t) { return t.job_id === jobId; })[0] || null;
  }
  function jobOf(jobId) {
    return S.jobs.filter(function (j) { return j.job_id === jobId; })[0] || (S.job && S.job.job_id === jobId ? S.job : null);
  }

  function renderTalk(force) {
    var box = $("#tpThreads", ROOT);
    var thread = $("#tpThread", ROOT);
    var back = $("#tpBack", ROOT);
    var empty = $("#tpEmpty", ROOT);
    var status = $("#tpStatus", ROOT);
    var composer = $(".tp-compose", ROOT);
    if (!S.talk.open) {
      box.hidden = false;
      thread.hidden = true;
      back.hidden = true;
      composer.hidden = !S.jobs.length;
      empty.hidden = S.threads.length > 0;
      put($("#tpTitle", ROOT), "AI 톡방");
      put(status, S.threads.length ? S.threads.length + "개" : "비어 있음");
      var sig = S.threads.map(function (t) { return [t.job_id, t.unread, t.text, t.status].join(":"); }).join("|");
      if (force || sig !== S.threadsSig) {
        S.threadsSig = sig;
        box.innerHTML = S.threads.map(function (t) {
          var job = jobOf(t.job_id);
          var title = clip((job && job.title) || t.text || t.job_id, 60);
          return '<button class="tp-card" type="button" data-job="' + esc(t.job_id) + '"' +
            (t.job_id === S.jobId ? ' aria-current="true"' : "") + ">" +
            '<span class="tp-meta"><strong>' + esc(title) + "</strong>" +
            '<span class="ck-chip" data-status="' + esc((job && job.status) || t.status) + '">' +
            esc(label(STATE_LABEL, (job && job.status) || t.status)) + "</span>" +
            "<time>" + esc(clock(stamp(t.at))) + "</time></span>" +
            '<span class="tp-preview">' + esc(oneLine(t.text) || "첫 대화를 기다립니다.") + "</span>" +
            (t.unread > 0 ? '<span class="tp-unread" aria-label="안 읽은 메시지 ' + t.unread + '개">' + t.unread + "</span>" : "") +
            "</button>";
        }).join("");
        $$(".tp-card", box).forEach(function (btn) {
          btn.addEventListener("click", function () { openThread(btn.dataset.job, null); });
        });
      }
      var unreadTotal = S.threads.reduce(function (n, t) { return n + (Number(t.unread) || 0); }, 0);
      var badge = $("#tabTalkN", ROOT);
      badge.hidden = unreadTotal <= 0;
      put(badge, unreadTotal > 99 ? "99" : String(unreadTotal));
      return;
    }
    // 스레드 보기
    box.hidden = true;
    thread.hidden = false;
    back.hidden = false;
    empty.hidden = true;
    composer.hidden = false;
    var job = jobOf(S.talk.id);
    put($("#tpTitle", ROOT), clip((job && job.title) || S.talk.id, 40));
    put(status, label(STATE_LABEL, (job && job.status) || "—"));
    $("#tpTaskFilter", ROOT).hidden = !S.talk.task;
    if (S.talk.task) put($("#tpTaskFilter", ROOT), "#" + S.talk.task + " · 필터 해제");
    renderTimeline(!!force);
  }

  function renderTimeline(force) {
    var list = $("#tpTL", ROOT);
    var msgs = S.talk.msgs.filter(function (m) {
      if (S.talk.task && m.task_id && m.task_id !== S.talk.task) return false;
      if (S.talk.kind && m.kind !== S.talk.kind) return false;
      if (S.talk.errors && !isErr(m)) return false;
      return m.status !== "read";
    });
    if (!msgs.length) {
      var note = S.talk.task ? "이 과제의 대화가 아직 없습니다." :
        S.talk.kind || S.talk.errors ? "조건에 맞는 메시지가 없습니다." : "첫 대화를 기다립니다 — 아래에 지시를 적어 보세요.";
      if (force || list.dataset.sig !== "empty:" + note) {
        list.dataset.sig = "empty:" + note;
        list.innerHTML = '<li class="tp-notice">' + esc(note) + "</li>";
      }
      return;
    }
    // 같은 내용이면 DOM을 다시 그리지 않는다 — 2~4초마다 전체 재생성은 발열·깜박임·열린 <details> 닫힘의 원인.
    var sig = msgs.map(function (m) {
      return [m.event_id, m.status, m.kind, (m.media && m.media.sha256) || "", (m.text || "").length].join(":");
    }).join("|");
    if (!force && list.dataset.sig === sig) { markRead(); return; }
    list.dataset.sig = sig;
    var nearBottom = list.scrollHeight - list.scrollTop - list.clientHeight < 80;
    var keep = {};
    list.innerHTML = msgs.map(function (m) {
      var author = m.kind === "user" ? "나" : (ASHORT[m.author] || m.author || label(STATE_LABEL, m.author || m.kind));
      var media = m.media;
      var mediaHtml = "";
      if (media && media.sha256) {
        var name = clip(media.caption || media.name || "사진", 40);
        if (media.mime && media.mime.indexOf("video/") === 0) {
          mediaHtml = '<div class="tp-media"><span class="tp-media-missing">🎬 ' + esc(name) +
            " · 영상은 인앱에서 미리 볼 수 없어요 (PC에서 확인)</span></div>";
        } else {
          var variant = media.thumb ? "thumb" : "view";
          var key = media.sha256 + "|" + variant;
          keep[key] = 1;
          mediaHtml = '<div class="tp-media"><img loading="lazy" alt="' + esc(name) + '" data-mkey="' + esc(key) +
            '" data-sha="' + esc(media.sha256) + '" data-thumb="' + (media.thumb ? "1" : "0") + '"></div>';
        }
      }
      return '<li class="tp-msg" data-kind="' + esc(m.kind) + '">' +
        '<div class="tp-meta"><strong>' + esc(author) + "</strong>" +
        '<span class="ck-chip" data-status="' + esc(m.status) + '">' + esc(label(STATE_LABEL, m.status)) + "</span>" +
        "<time>" + esc(clock(stamp(m.at))) + "</time></div>" +
        '<p class="tp-summary">' + esc(m.text || "—") + "</p>" + mediaHtml +
        "<details><summary>원문</summary><pre>" +
        esc(clip(JSON.stringify({ event_id: m.event_id, kind: m.kind, author: m.author, status: m.status, at: m.at, task_id: m.task_id }, null, 1), 1200)) +
        "</pre></details></li>";
    }).join("");
    $$("img[data-mkey]", list).forEach(function (img) {
      // 사진은 늦게 도착해 높이가 커진다 — 그때 한 번 더 바닥으로 맞춘다.
      img.addEventListener("load", function () { if (nearBottom) list.scrollTop = list.scrollHeight; });
      // 썸네일이 없거나(404) 터널이 끊겨 바이트가 깨져도 깨진 아이콘 대신 자리표시를 남긴다.
      img.addEventListener("error", function () {
        var k = img.dataset.mkey;
        if (MEDIA.urls[k] && MEDIA.urls[k].url) {
          try { URL.revokeObjectURL(MEDIA.urls[k].url); } catch (e) { }
          delete MEDIA.urls[k];
        }
        mediaMissing(img);
      });
      applyMedia(img);
    });
    pruneMedia(keep);
    if (nearBottom) list.scrollTop = list.scrollHeight;
    markRead();
  }

  /* ---------- 사진: blob: URL 한 번 받고 재사용 · 안 쓰면 즉시 반납 ---------- */
  function fetchMedia(key, sha, variant) {
    if (!sha || MEDIA.urls[key]) return;
    var ep = MEDIA.epoch;
    if (!MEDIA.loading[key]) MEDIA.loading[key] = [];
    var url = "api/chef/media?id=" + encodeURIComponent(sha) + "&variant=" + variant;
    fetch(url, { cache: "force-cache" }).then(function (res) {
      if (!res.ok) throw new Error("media " + res.status);
      var type = res.headers.get("Content-Type") || "";
      if (type.indexOf("image/") !== 0) throw new Error("not_image");
      return res.blob();
    }).then(function (blob) {
      if (ep !== MEDIA.epoch) return;
      if (blob.size > 4 * 1024 * 1024) throw new Error("too_big");
      MEDIA.urls[key] = { url: URL.createObjectURL(blob) };
    }).catch(function () {
      if (ep !== MEDIA.epoch) return;
      MEDIA.urls[key] = { url: "", error: true };
    }).finally(function () {
      var wait = MEDIA.loading[key] || [];
      delete MEDIA.loading[key];
      if (ep !== MEDIA.epoch) return;
      wait.forEach(function (img) { applyMedia(img); });
    });
  }

  function applyMedia(img) {
    if (!img || !img.dataset) return;
    var key = img.dataset.mkey;
    var rec = MEDIA.urls[key];
    if (rec) {
      if (rec.url) { img.src = rec.url; return; }
      mediaMissing(img);
      return;
    }
    (MEDIA.loading[key] || (MEDIA.loading[key] = [])).push(img);
    fetchMedia(key, img.dataset.sha, img.dataset.thumb === "1" ? "thumb" : "view");
  }

  function mediaMissing(img) {
    var box = img.parentNode;
    if (!box || box.dataset.missing) return;
    box.dataset.missing = "1";
    box.innerHTML = '<span class="tp-media-missing">사진을 인앱에서 불러오지 못했어요 — PC 톡방에서 확인</span>';
  }

  function pruneMedia(keep) {
    Object.keys(MEDIA.urls).forEach(function (k) {
      if (keep[k]) return;
      var rec = MEDIA.urls[k];
      if (rec && rec.url) { try { URL.revokeObjectURL(rec.url); } catch (e) { } }
      delete MEDIA.urls[k];
    });
  }

  function clearMedia() {
    MEDIA.epoch += 1;
    pruneMedia({});
    MEDIA.loading = {};
  }

  function isErr(m) {
    return ["error", "failed", "stalled", "timeout", "needs_human", "expired"].indexOf(m.status) >= 0;
  }

  function markRead() {
    var id = S.talk.id, after = S.talk.after;
    if (!id || !after || S.talk.task || S.talk.kind || S.talk.errors || document.hidden) return;
    var key = "read:" + id;
    if (sstore(key) === after) return;
    sstore(key, after);
    api("talk/read", { method: "POST", body: { job_id: id, last_event_id: after } }).catch(function () { });
  }

  function openThread(jobId, taskId) {
    if (!jobId) return;
    var switched = S.jobId !== jobId;
    S.talk.open = true;
    S.talk.id = jobId;
    S.talk.task = taskId || null;
    S.talk.msgs = [];
    S.talk.after = "";
    // 다른 작업으로 옮기면 이전 작업의 임시첨부·사진캐시를 비운다 (엉뚱한 사진 전송·메모리 누수 방지)
    S.talk.files = [];
    renderFiles();
    clearMedia();
    S.jobId = jobId;
    sstore("job", jobId);
    // 다른 작업으로 옮겨 가면 이벤트 커시도 그 작업 기준으로 새로 센다.
    if (switched) { S.events = []; S.lastId = ""; S.tasks = []; S.approvals = []; S.queue = null; }
    setTab("talk");
    $("#tpTL", ROOT).innerHTML = '<li class="tp-notice">불러오는 중…</li>';
    $("#tpTL", ROOT).dataset.sig = "";
    renderTalk(true);
    sync(true);
    syncTalk(true);
  }

  function closeThread() {
    S.talk.open = false;
    S.talk.id = null;
    S.talk.task = null;
    S.talk.msgs = [];
    S.talk.after = "";
    S.talk.files = [];
    clearMedia();
    renderFiles();
    renderTalk(true);
  }

  function talkParams(full) {
    var q = ["job_id=" + encodeURIComponent(S.talk.id), "limit=40"];
    if (!full && S.talk.after) q.push("after=" + encodeURIComponent(S.talk.after));
    if (S.talk.agent && S.talk.agent !== "all") q.push("agent=" + S.talk.agent);
    if (S.talk.kind) q.push("kind=" + S.talk.kind);
    if (S.talk.errors) q.push("errors=1");
    return q.join("&");
  }

  function syncTalk(full) {
    if (!S.talk.open || !S.talk.id) return;
    var id = S.talk.id;
    api("talk?" + talkParams(full)).then(function (d) {
      if (S.talk.id !== id) return;
      var msgs = d.messages || [];
      if (full) { S.talk.msgs = []; S.talk.after = ""; }
      var seen = {};
      S.talk.msgs.forEach(function (m) { seen[m.event_id] = 1; });
      msgs.forEach(function (m) {
        if (!m || !m.event_id || seen[m.event_id]) return;
        seen[m.event_id] = 1;
        S.talk.msgs.push(m);
      });
      S.talk.msgs.sort(function (a, b) { return a.event_id < b.event_id ? -1 : 1; });
      if (S.talk.msgs.length) S.talk.after = S.talk.msgs[S.talk.msgs.length - 1].event_id;
      if (S.talk.msgs.length > 120) S.talk.msgs = S.talk.msgs.slice(-120);
      renderTimeline(!!full);
    }).catch(function (e) {
      var list = $("#tpTL", ROOT);
      if (list && !S.talk.msgs.length) {
        list.dataset.sig = "";
        list.innerHTML = '<li class="tp-notice">' + esc((e && e.message) || "대화를 읽지 못했어요") + "</li>";
      }
    });
  }

  /* ---------- 멘션 ---------- */
  var mentChoices = [], mentIndex = 0, mentStart = 0;
  function closeMentions() {
    mentChoices = [];
    var box = $("#tpMent", ROOT);
    if (box) { box.hidden = true; box.innerHTML = ""; }
    var input = $("#tpInput", ROOT);
    if (input) input.removeAttribute("aria-activedescendant");
  }
  function pickMention(i) {
    var input = $("#tpInput", ROOT);
    if (!input) return;
    var name = mentChoices[i];
    if (!name) return;
    var value = input.value;
    var end = input.selectionStart;
    input.value = value.slice(0, mentStart) + "@" + name + " " + value.slice(end);
    var caret = mentStart + name.length + 2;
    input.setSelectionRange(caret, caret);
    closeMentions();
    updateIntent();
    input.focus();
  }
  function suggestMentions() {
    var input = $("#tpInput", ROOT);
    if (!input) return;
    closeMentions();
    var upto = input.value.slice(0, input.selectionStart);
    var m = /(?:^|[^\w가-힣])@([\w가-힣]*)$/.exec(upto);
    if (!m) return;
    var q = m[1].toLowerCase();
    mentStart = input.selectionStart - q.length - 1;
    mentChoices = AGENTS.filter(function (k) {
      return k.indexOf(q) === 0 || ASHORT[k].indexOf(q) === 0 || ANAME[k].indexOf(m[1]) === 0;
    });
    if (!mentChoices.length) return;
    var box = $("#tpMent", ROOT);
    box.innerHTML = mentChoices.map(function (k, i) {
      return '<button type="button" role="option" data-i="' + i + '">@' + esc(ASHORT[k]) + " · " + esc(ANAME[k]) + "</button>";
    }).join("");
    box.hidden = false;
    mentIndex = 0;
    highlightMention(0);
    $$("button", box).forEach(function (b) {
      b.addEventListener("pointerdown", function (e) { e.preventDefault(); });
      b.addEventListener("click", function () { pickMention(Number(b.dataset.i)); });
    });
  }
  function highlightMention(i) {
    if (!mentChoices.length) return;
    mentIndex = (i + mentChoices.length) % mentChoices.length;
    $$("#tpMent button", ROOT).forEach(function (b, idx) {
      b.setAttribute("aria-selected", String(idx === mentIndex));
    });
    var input = $("#tpInput", ROOT);
    if (input) input.setAttribute("aria-activedescendant", "tp-opt-" + mentIndex);
  }

  function updateIntent() {
    var input = $("#tpInput", ROOT);
    if (!input) return;
    var text = input.value.replace(/@[\w가-힣-]+/g, "")
      .replace(/(?:안|못|절대|금지)\s*(?:중단|중지|멈춰|멈추|정지)/g, "");
    var intent = /중단|중지|멈춰|멈추|정지/.test(text) ? "중단" :
      /거절|반려|거부|승인하지\s*마/.test(text) ? "거절" :
        /승인/.test(text) ? "승인" : "지시";
    put($("#tpIntent", ROOT), "로컬 추정 · " + intent);
  }

  /* ---------- 첨부 (인앱 192KB 한도에 맞춰 화면에서 줄인다) ---------- */
  function shrinkImage(file) {
    return new Promise(function (resolve, reject) {
      var url = URL.createObjectURL(file);
      var img = new Image();
      var done = function () { try { URL.revokeObjectURL(url); } catch (e) { } };
      img.onload = function () {
        try {
          var scale = Math.min(1, 1280 / Math.max(img.width, img.height));
          var quality = 0.82, tries = 0;
          var c = document.createElement("canvas");
          var ctx = c.getContext("2d");
          if (!ctx) throw new Error("사진을 줄이지 못했어요");
          while (true) {
            var w = Math.max(1, Math.round(img.width * scale));
            var h = Math.max(1, Math.round(img.height * scale));
            c.width = w; c.height = h;
            ctx.fillStyle = "#fff";
            ctx.fillRect(0, 0, w, h);
            ctx.drawImage(img, 0, 0, w, h);
            var data = c.toDataURL("image/jpeg", quality);
            if (data.length <= 140000 || tries >= 7) {
              done();
              c.width = c.height = 0;   // 캔버스 메모리 반납
              resolve({ data: data, mime: "image/jpeg", name: (file.name || "photo").replace(/\.[^.]+$/, "") + ".jpg",
                        url: data, bytes: Math.round(data.length * 0.75) });
              return;
            }
            tries += 1;
            quality = Math.max(0.42, quality - 0.1);
            scale = scale * 0.86;
          }
        } catch (e) {
          done();
          reject(e);
        }
      };
      img.onerror = function () { done(); reject(new Error(file.name + " · 사진을 읽을 수 없어요")); };
      img.src = url;
    });
  }

  function renderFiles() {
    var strip = $("#tpStrip", ROOT);
    if (!strip) return;
    strip.innerHTML = S.talk.files.map(function (f, i) {
      return '<div class="tp-att"><img alt="' + esc(f.name) + '" src="' + f.url + '">' +
        '<button type="button" data-i="' + i + '" aria-label="' + esc(f.name) + ' 빼기">×</button></div>';
    }).join("");
    strip.hidden = !S.talk.files.length;
    $$("button", strip).forEach(function (b) {
      b.addEventListener("click", function () {
        S.talk.files.splice(Number(b.dataset.i), 1);
        renderFiles();
      });
    });
  }

  function addFiles(files) {
    var list = Array.prototype.slice.call(files || []);
    if (!list.length) return;
    if (!S.talk.open || !S.talk.id) { toast("먼저 작업을 골라 주세요"); return; }
    if (S.talk.files.length + list.length > 4) { toast("첨부는 4장까지예요"); list = list.slice(0, Math.max(0, 4 - S.talk.files.length)); }
    var bad = [];
    list.forEach(function (file) {
      if (!/^image\/(png|jpeg|webp|gif)$/.test(file.type)) { bad.push(file.name + " · 사진만 (영상은 PC에서)"); return; }
      shrinkImage(file).then(function (item) {
        S.talk.files.push(item);
        renderFiles();
      }).catch(function (e) { toast(e.message); });
    });
    if (bad.length) toast(bad.join(", "));
  }

  function sendTalk() {
    var input = $("#tpInput", ROOT);
    if (!input || !S.talk.open || !S.talk.id || S.busy) return;
    var text = input.value.trim();
    var files = S.talk.files.slice();
    if (!text && !files.length) { toast("보낼 내용을 적어 주세요"); return; }
    if (text.length > 3800) { toast("지시는 3,800자까지예요"); return; }
    closeMentions();
    S.busy = true;
    $("#tpBusy", ROOT).hidden = false;
    $("#tpSend", ROOT).disabled = true;
    input.readOnly = true;
    var mentions = [];
    text.replace(/(^|[^\w가-힣])@([\w가-힣-]+)/g, function (whole, pre, name) {
      var hit = AGENTS.filter(function (k) { return k === name.toLowerCase() || ASHORT[k] === name || ANAME[k] === name; })[0];
      if (hit && mentions.indexOf(hit) < 0) mentions.push(hit);
      return whole;
    });
    var done = function (msg) {
      S.busy = false;
      $("#tpBusy", ROOT).hidden = true;
      $("#tpSend", ROOT).disabled = false;
      input.readOnly = false;
      if (msg) toast(msg);
    };
    var jobId = S.talk.id;
    var chain = Promise.resolve();
    if (text) {
      chain = api("talk", { method: "POST", body: { job_id: jobId, text: text, mentions: mentions, idempotency_key: uuid() } })
        .then(function (out) {
          input.value = "";
          S.talk.draft = "";
          put($("#tpIntent", ROOT), "보냄 · " + label(STATE_LABEL, out.intent) + (out.target ? " · @" + (ASHORT[out.target] || out.target) : ""));
        });
    }
    chain.then(function () {
      var sent = 0;
      var step = function () {
        if (!files.length) return Promise.resolve();
        var f = files.shift();
        return api("media/upload", { method: "POST",
          body: { job_id: jobId, name: f.name, mime: f.mime, data: String(f.data).split(",")[1] || "", caption: text.slice(0, 1000) } })
          .then(function () { sent += 1; return step(); });
      };
      return step().then(function () {
        S.talk.files = [];
        renderFiles();
        syncTalk(true);
        if (sent) toast("첨부 " + sent + "장 전송");
      });
    }).catch(function (e) {
      toast((e && e.message) || "전송에 실패했어요");
      syncTalk(true);
    }).finally(function () { done(); });
  }

  /* ---------------------------------------------------------------- 빠른 전략 */
  function qpReset() {
    clearTimeout(S.qp.timer);
    clearTimeout(S.qp.pollTimer);
    clearInterval(S.qp.tick);
    if (S.qp.ctrl) { try { S.qp.ctrl.abort(); } catch (e) { } }
    S.qp.reqId += 1;        // 아직 날아가는 중인 응답도 여기서 무효 — 취소 뒤에 제안이 튀어나오지 않게
    S.qp.proposal = null; S.qp.source = ""; S.qp.elapsed = null;
    S.qp.ctrl = null; S.qp.timer = null; S.qp.tick = null;
    S.qp.ticket = null; S.qp.pollTimer = null; S.qp.busy = false;
    var sec = $("#qpSec", ROOT); if (sec) sec.hidden = true;
  }
  function qpBusy(on) {
    var btn = $("#qpAsk", ROOT); if (btn) btn.disabled = !!on;
    var sec = $("#qpSec", ROOT); if (sec) sec.hidden = !on;
    if (!on) { clearInterval(S.qp.tick); S.qp.tick = null; }
  }

  /* ⚡ 전략 — PC가 async 티켓을 주면 3초마다 물어보고, 안 주면 지금처럼 한 번에 받는다. */
  function askStrategy() {
    var ta = $("#qpText", ROOT);
    var text = (ta && ta.value || "").trim();
    if (!text) { toast("무엇을 시킬지 먼저 적어 주세요"); return; }
    if (text.length > 4000) { toast("전략 요청은 4,000자까지예요"); return; }
    if (S.qp.busy) { toast("이미 전략을 받는 중이에요"); return; }
    qpReset();
    var reqId = ++S.qp.reqId;      // 늦게 온 이전 응답이 새 제안을 덮지 않게 세대를 센다
    S.qp.ctrl = new AbortController();
    S.qp.busy = true;
    S.qp.raw = text;
    var started = Date.now();
    $("#qpCard", ROOT).hidden = true;
    qpBusy(true);
    put($("#qpSecN", ROOT), "0초");
    S.qp.tick = setInterval(function () {
      if (reqId !== S.qp.reqId) return;
      put($("#qpSecN", ROOT), Math.floor((Date.now() - started) / 1000) + "초");
    }, 1000);
    api("quick-plan", { method: "POST", body: { text: text, async: true }, timeout: 9500 })
      .then(function (out) {
        if (reqId !== S.qp.reqId) return;
        if (out && out.pending && out.ticket) {
          S.qp.ticket = String(out.ticket);
          pollPlan(reqId, S.qp.ticket, started);
          return;
        }
        S.qp.busy = false;
        qpBusy(false);
        acceptProposal(out, text, started);
      })
      .catch(function (e) {
        if (reqId !== S.qp.reqId) return;
        S.qp.busy = false;
        qpBusy(false);
        S.qp.ctrl = null;
        showProposalError(e, text);
      });
  }

  /* 다시 물어도 같은 답이 나오는 실패 — 150초 폴링을 계속 돌리지 않고 바로 접는다. */
  function qpFatal(code, status) {
    if (["not_found", "no_async", "http_404", "plan_failed", "auth", "forbidden_role",
      "bad_request", "bad_response", "http_400", "http_401", "http_403", "http_405",
      "http_422"].indexOf(code) >= 0) return true;
    if (status === 400 || status === 401 || status === 403 || status === 405 || status === 422) return true;
    if (status === 502 || code === "http_502") return true;   // 확정 오류로 본다 — 제안 없이 진행 안내
    return false;
  }

  function pollPlan(reqId, ticket, started) {
    var wait = 3000, tries = 0;
    var step = function () {
      if (reqId !== S.qp.reqId) return;
      tries += 1;
      var waited = Math.floor((Date.now() - started) / 1000);
      put($("#qpSecN", ROOT), waited + "초");
      if (tries > 50 || waited > 150) {
        S.qp.busy = false;
        qpBusy(false);
        S.qp.ticket = null;
        showProposalError({ code: "slow", message: "전략 분석이 너무 오래 걸려요 — PC는 계속 분석 중일 수 있어요." }, S.qp.raw);
        return;
      }
      S.qp.pollTimer = setTimeout(function () {
        if (reqId !== S.qp.reqId) return;
        api("quick-plan/" + encodeURIComponent(ticket), { timeout: 9000 }).then(function (out) {
          if (reqId !== S.qp.reqId) return;
          if (out && out.pending) { step(); return; }
          S.qp.busy = false;
          qpBusy(false);
          S.qp.ticket = null;
          acceptProposal(out, S.qp.raw, started);
        }).catch(function (e) {
          if (reqId !== S.qp.reqId) return;
          var code = (e && e.code) || "";
          // PC가 티켓 조회를 아직 모를 때(404)·중계 실패 → 제안 없이 진행할 수 있게 넘긴다.
          if (code === "not_found" || code === "no_async" || code === "http_404") {
            S.qp.busy = false;
            qpBusy(false);
            S.qp.ticket = null;
            showProposalError({ code: "no_async", message: "전략 진행을 확인하지 못했어요 — 제안 없이 바로 시킬 수 있어요." }, S.qp.raw);
            return;
          }
          // 400·403·502 처럼 확정된 오류(분석이 실패로 끝난 plan_failed 포함)는 즉시 중단.
          if (qpFatal(code, e && e.status)) {
            S.qp.busy = false;
            qpBusy(false);
            S.qp.ticket = null;
            showProposalError({
              code: code || ("http_" + (e && e.status)),
              message: (e && e.message) || "전략 진행을 확인하지 못했어요 — 제안 없이 바로 시킬 수 있어요."
            }, S.qp.raw);
            return;
          }
          step();
        });
      }, wait);
    };
    step();
  }

  function acceptProposal(out, text, started) {
    S.qp.proposal = (out && out.proposal) || null;
    S.qp.source = (out && out.source) || "";
    S.qp.elapsed = (out && out.elapsed_s != null) ? out.elapsed_s
      : (started ? Math.max(1, Math.round((Date.now() - started) / 1000)) : null);
    S.qp.raw = text;
    if (!S.qp.proposal) { showProposalError({ code: "empty", message: "전략 제안이 비어 있어요." }, text); return; }
    renderProposal();
  }

  function showProposalError(e, text) {
    var card = $("#qpCard", ROOT);
    card.hidden = false;
    S.qp.proposal = null;
    var code = (e && e.code) || "오류";
    var hint = code === "slow" || code === "timeout" ? "PC는 계속 분석 중일 수 있어요" :
      code === "no_async" ? "전략 티켓을 읽지 못했어요" : "";
    card.innerHTML =
      '<div class="qp-head"><b>⚡ 전략 제안</b><small>' + esc(code) + "</small></div>" +
      '<div class="qp-degraded">' + esc((e && e.message) || "전략을 받지 못했어요") +
      (hint ? "<br><small>" + esc(hint) + "</small>" : "") + "</div>" +
      '<div class="qp-acts">' +
      '<button type="button" class="go" data-x="raw">🚀 제안 없이 바로 시키기</button>' +
      '<button type="button" data-x="retry">↻ 다시</button>' +
      '<button type="button" data-x="close">닫기</button></div>';
    $$("button[data-x]", card).forEach(function (b) {
      b.addEventListener("click", function () {
        var x = b.dataset.x;
        if (x === "raw") { dispatch({ prompt: text, agent: "codex", title: clip(text, 60) }); }
        else if (x === "retry") { askStrategy(); }
        else { card.hidden = true; }
      });
    });
  }

  function renderProposal() {
    var p = S.qp.proposal;
    var card = $("#qpCard", ROOT);
    if (!p) { card.hidden = true; return; }
    card.hidden = false;
    var src = String(S.qp.source || "").replace(/^agent:/, "");
    var head = join(src ? (ASHORT[src] || src) : "", S.qp.elapsed != null ? S.qp.elapsed + "초" : "");
    var rows = [["이유", p.reason], ["대안", p.alternative], ["리스크", p.risk], ["비용", p.cost],
                ["시간", p.time], ["추천 AI", (ASHORT[p.agent] ? ASHORT[p.agent] + " · " : "") + (AMODEL[p.agent] || p.agent || "")],
                ["스킬", p.skill]];
    card.innerHTML =
      '<div class="qp-head"><b>⚡ 전략 제안</b><small>' + esc(head || "—") + "</small></div>" +
      (p.degraded ? '<div class="qp-degraded">모델 응답을 해석하지 못해 원문만 정리했어요</div>' : "") +
      '<p class="qp-method">' + esc(p.method || "—") + "</p>" +
      '<ul class="qp-rows">' + rows.map(function (r) {
        return "<li><span>" + r[0] + "</span><b>" + esc(oneLine(r[1]) || "—") + "</b></li>";
      }).join("") + "</ul>" +
      '<label class="qp-plabel" for="qpPrompt">완성 프롬프트 <small>· 고쳐서 보낼 수 있어요</small></label>' +
      '<textarea id="qpPrompt" rows="5"></textarea>' +
      '<div class="qp-acts">' +
      '<button type="button" class="go" id="qpGo">🚀 바로 시키기</button>' +
      '<button type="button" id="qpCopy">📋 복사</button>' +
      '<button type="button" id="qpClose">닫기</button>' +
      '<div class="qp-foot" id="qpFoot"></div></div>';
    $("#qpPrompt", ROOT).value = p.prompt || "";
    $("#qpGo", ROOT).addEventListener("click", function () {
      var prompt = $("#qpPrompt", ROOT).value.trim();
      if (!prompt) { put($("#qpFoot", ROOT), "프롬프트를 적어 주세요"); $("#qpFoot", ROOT).dataset.error = "true"; return; }
      var agent = AGENTS.indexOf(p.agent) >= 0 ? p.agent : "codex";
      dispatch({ prompt: prompt, agent: agent, title: clip(p.method || prompt, 60) });
    });
    $("#qpCopy", ROOT).addEventListener("click", function () {
      // 이 화면에는 클립보드 API가 없다 — 글자를 골라 주고 직접 복사하게 안내한다.
      var ta = $("#qpPrompt", ROOT), foot = $("#qpFoot", ROOT);
      if (!ta) return;
      ta.focus();
      ta.setSelectionRange(0, ta.value.length);
      var copied = false;
      try { copied = document.execCommand && document.execCommand("copy"); } catch (e) { copied = false; }
      foot.dataset.error = "false";
      foot.textContent = copied ? "프롬프트를 복사했어요" : "프롬프트를 골랐어요 — 길게 눌러 복사해 주세요";
    });
    $("#qpClose", ROOT).addEventListener("click", function () { card.hidden = true; });
  }

  function dispatch(payload) {
    var card = $("#qpCard", ROOT);
    var foot = $("#qpFoot", ROOT);
    if (S.qp.dispatching) return;        // 더블탭으로 작업이 두 번 접수되지 않게 한다
    var sig = JSON.stringify([payload.prompt, payload.agent, S.phone]);
    // 같은 의도면 같은 멱등키 — 버튼을 다시 눌러도 PC에서 한 번만 처리된다.
    if (sig !== S.qp.sig || !S.qp.idem) { S.qp.sig = sig; S.qp.idem = "prop-" + uuid(); }
    S.qp.dispatching = true;
    var body = { prompt: payload.prompt, agent: payload.agent, phone_ai: S.phone,
                 idempotency_key: S.qp.idem, title: payload.title || clip(payload.prompt, 60) };
    if (foot) { foot.dataset.error = "false"; foot.textContent = "출동 요청 보내는 중…"; }
    var go = $("#qpGo", ROOT);
    if (go) { go.disabled = true; go.textContent = "전송 중…"; }
    api("dispatch", { method: "POST", body: body }).then(function (out) {
      var receipt = out.replayed ? "이미 접수된 작업" : "작업 접수";
      var detail = "";
      if (out.awaiting_phone) detail = "폰 AI 입장을 기다립니다";
      else if (out.status === "approval_pending") detail = "승인 대기 — 승인하면 시작해요";
      else if (out.queued) detail = out.queue_position ? "대기열 " + out.queue_position + "번" : "대기열 등록";
      toast(join(receipt, out.job_id, detail));
      if (card) card.hidden = true;
      S.qp.sig = ""; S.qp.idem = null;
      S.jobId = out.job_id;
      sstore("job", out.job_id);
      openThread(out.job_id, null);
    }).catch(function (e) {
      if (foot) { foot.dataset.error = "true"; foot.textContent = (e && e.message) || "출동에 실패했어요"; }
      if (go) { go.disabled = false; go.textContent = "🚀 바로 시키기"; }
    }).finally(function () {
      S.qp.dispatching = false;
    });
  }

  /* ---------------------------------------------------------------- 프로젝트 전광판 */
  var projects = [];
  function loadProjects() {
    var track = $("#f1Track", ROOT);
    if (track && !projects.length) track.innerHTML = '<span class="f1-empty">프로젝트 조회 중…</span>';
    api("projects", { timeout: 9000 }).then(function (d) {
      projects = d.projects || [];
      renderProjects();
    }).catch(function () {
      if (track && !projects.length) track.innerHTML = '<span class="f1-empty">프로젝트 조회 실패</span>';
    });
  }
  function renderProjects() {
    var track = $("#f1Track", ROOT);
    if (!projects.length) {
      track.innerHTML = '<span class="f1-empty">Git 프로젝트를 찾지 못했어요</span>';
      return;
    }
    track.innerHTML = projects.map(function (p, i) {
      return '<button class="f1-proj" type="button" role="listitem" data-i="' + i + '" aria-label="' +
        esc(p.name) + (p.dirty ? ", 변경 있음" : "") + '">' + esc(p.name) +
        (p.dirty ? " <b>●</b>" : "") + "</button>";
    }).join("");
    $$(".f1-proj", track).forEach(function (b) {
      var show = function () { showProject(b); };
      b.addEventListener("click", show);
      b.addEventListener("focus", show);
    });
  }
  function showProject(btn) {
    var p = projects[Number(btn.dataset.i)];
    var pop = $("#f1Pop", ROOT);
    if (!p) { pop.hidden = true; return; }
    var mins = p.last_commit_at ? Math.floor((Date.now() - Date.parse(p.last_commit_at)) / 60000) : null;
    pop.innerHTML = "<strong>" + esc(p.name) + (p.branch ? " · " + esc(p.branch) : "") + "</strong>" +
      "<p>" + esc(clip(p.description || "설명 없음", 160)) + "</p>" +
      "<small>최근 커밋: " + esc(clip(p.commit_subject || "—", 60)) +
      (isFinite(mins) ? " · " + Math.max(0, mins) + "분 전" : "") + "</small>";
    pop.hidden = false;
    var r = btn.getBoundingClientRect();
    pop.style.left = Math.max(8, Math.min(r.left, window.innerWidth - pop.offsetWidth - 8)) + "px";
    pop.style.top = Math.min(r.bottom + 6, window.innerHeight - pop.offsetHeight - 8) + "px";
  }

  /* ---------------------------------------------------------------- 이벤트 배선 */
  var lastByTaskRefresh = 0;
  function startTick() {
    if (S.tickTimer) return;
    S.tickTimer = setInterval(function () {
      if (S.mode !== "chef" || document.hidden) return;
      tickDuration();
      var now = Date.now();
      if (now - lastByTaskRefresh > 1000) {
        lastByTaskRefresh = now;
        renderStationMeta();
        renderLife();
      }
    }, 1000);
  }
  function renderLife() {
    var last = S.events[S.events.length - 1];
    var at = last ? stamp(last.at) : (S.job ? stamp(S.job.created_at) : null);
    var sec = age(at);
    var stale = S.job && ["running", "assembling", "reviewing"].indexOf(S.job.status) >= 0 && sec != null && sec >= 120;
    var life = $("#f1Life", ROOT);
    if (!life) return;
    life.dataset.st = S.job ? (stale ? "bad" : "on") : "wait";
    put($("#f1LifeTxt", ROOT), sec == null ? "대기" : (ago(sec) + (stale ? " 무응답" : " 활동")));
    var podLife = $("#ckChefLife", ROOT);
    if (podLife) {
      podLife.dataset.stale = String(!!stale);
      put(podLife, sec == null ? (S.job ? "활동 시각 미수신" : "대기") : ago(sec) + (stale ? " 무응답" : " 활동"));
    }
  }
  function renderStationMeta() {
    var lastByTask = {};
    S.events.forEach(function (e) { if (e.task_id) lastByTask[e.task_id] = e; });
    AGENTS.forEach(function (a) {
      var card = $('.stn[data-agent="' + a + '"]', ROOT);
      if (!card) return;
      var rows = S.tasks.filter(function (t) { return t.agent === a; });
      var cur = rows.filter(function (t) { return t.status === "running"; })[0] ||
        rows.filter(function (t) { return t.status === "failed"; })[0] ||
        rows.filter(function (t) { return ["pending", "assigned"].indexOf(t.status) >= 0; })[0] || rows[rows.length - 1];
      var meta = $(".stn-meta", card);
      if (!cur || !meta) return;
      var started = stamp(cur.started_at) || (lastByTask[cur.task_id] && stamp(lastByTask[cur.task_id].at));
      var activity = stamp(cur.last_activity_at) || (lastByTask[cur.task_id] && stamp(lastByTask[cur.task_id].at));
      var running = cur.status === "running";
      var elapsed = cur.elapsed;
      if (elapsed == null) elapsed = started ? ((stamp(cur.finished_at) || (running ? serverNow() : activity) || serverNow()) - started) / 1000 : null;
      else if (typeof elapsed === "string" && elapsed.indexOf(":") >= 0) { }
      var lastSec = age(activity);
      put(meta, join("시도 " + (cur.attempt_no == null ? "—" : cur.attempt_no) + "회",
        "경과 " + duration(elapsed), lastSec == null ? "활동 시각 미수신" : ago(lastSec).replace(" 전", " 전 활동")));
      meta.dataset.stale = String(running && lastSec != null && lastSec >= 120);
    });
  }

  function wire() {
    var back = $("#f1Back", ROOT);
    if (back) back.addEventListener("click", function () { setMode("normal"); });

    var apprChip = $("#f1Appr", ROOT);
    if (apprChip) apprChip.addEventListener("click", function () {
      setTab("stage");
      var bar = $("#apBar", ROOT);
      if (bar && !bar.hidden) bar.scrollIntoView({ block: "nearest", behavior: "smooth" });
    });
    $$("#f1Phone [data-phone]", ROOT).forEach(function (b) {
      b.addEventListener("click", function () { setPhone(b.dataset.phone); });
    });
    $$("#f1Motion [data-motion]", ROOT).forEach(function (b) {
      b.addEventListener("click", function () { setMotion(b.dataset.motion); });
    });
    $$(".ctabs [data-tab]", ROOT).forEach(function (b) {
      b.addEventListener("click", function () { setTab(b.dataset.tab); });
    });
    $("#ckJobSel", ROOT).addEventListener("change", function (e) {
      var id = e.target.value;
      if (!id) return;
      S.jobId = id;
      sstore("job", id);
      S.events = []; S.lastId = ""; S.tasks = []; S.approvals = [];
      if (S.talk.open) { S.talk.id = id; S.talk.msgs = []; S.talk.after = ""; }
      sync(true);
    });
    $$(".f1-nav", ROOT).forEach(function (b) {
      b.addEventListener("click", function () {
        var track = $("#f1Track", ROOT);
        track.scrollBy({ left: Number(b.dataset.nav) * Math.max(120, track.clientWidth * 0.8), behavior: "smooth" });
      });
    });
    $("#f1ProjRefresh", ROOT).addEventListener("click", loadProjects);
    $("#f1Track", ROOT).addEventListener("scroll", function () { $("#f1Pop", ROOT).hidden = true; });
    document.addEventListener("click", function (e) {
      var pop = $("#f1Pop", ROOT);
      if (pop && !pop.hidden && !e.target.closest(".f1-proj, .f1-pop")) pop.hidden = true;
    });

    $("#apDetailBtn", ROOT).addEventListener("click", function () {
      S.ap.open = !S.ap.open;
      renderApproval();
    });
    $("#apOk", ROOT).addEventListener("click", function () { decide("approve"); });
    $("#apNo", ROOT).addEventListener("click", function () { decide("reject"); });

    $("#tpBack", ROOT).addEventListener("click", closeThread);
    $$("#tpAgents [data-agent]", ROOT).forEach(function (b) {
      b.addEventListener("click", function () {
        S.talk.agent = b.dataset.agent;
        $$("#tpAgents [data-agent]", ROOT).forEach(function (x) {
          x.setAttribute("aria-pressed", String(x.dataset.agent === S.talk.agent));
        });
        syncTalk(true);
      });
    });
    $("#tpKind", ROOT).addEventListener("change", function (e) {
      S.talk.kind = e.target.value;
      syncTalk(true);
    });
    $("#tpErr", ROOT).addEventListener("click", function (e) {
      var on = e.currentTarget.getAttribute("aria-pressed") !== "true";
      e.currentTarget.setAttribute("aria-pressed", String(on));
      S.talk.errors = on;
      syncTalk(true);
    });
    $("#tpTaskFilter", ROOT).addEventListener("click", function () {
      S.talk.task = null;
      renderTalk(true);
      syncTalk(true);
    });
    var input = $("#tpInput", ROOT);
    input.addEventListener("input", function () { suggestMentions(); updateIntent(); });
    input.addEventListener("click", suggestMentions);
    input.addEventListener("blur", closeMentions);
    input.addEventListener("keydown", function (e) {
      if (e.isComposing || e.keyCode === 229) return;
      if (mentChoices.length && ["ArrowDown", "ArrowUp", "Enter", "Escape"].indexOf(e.key) >= 0) {
        e.preventDefault();
        if (e.key === "Escape") closeMentions();
        else if (e.key === "Enter") pickMention(mentIndex);
        else highlightMention(mentIndex + (e.key === "ArrowDown" ? 1 : -1));
        return;
      }
      if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); sendTalk(); }
    });
    $("#tpSend", ROOT).addEventListener("click", sendTalk);
    $("#tpAttach", ROOT).addEventListener("click", function () { $("#tpFile", ROOT).click(); });
    $("#tpFile", ROOT).addEventListener("change", function (e) {
      addFiles(e.target.files);
      e.target.value = "";
    });

    $("#qpAsk", ROOT).addEventListener("click", askStrategy);
    $("#qpCancel", ROOT).addEventListener("click", function () {
      qpReset();
      toast("전략 분석을 접었어요");
    });

    document.addEventListener("visibilitychange", function () {
      if (!document.hidden && S.mode === "chef") {
        sync(true);
        if (S.tab === "talk" && S.talk.open) syncTalk(true);
      }
    });
    window.addEventListener("pagehide", clearMedia);
    document.addEventListener("visibilitychange", function () { if (document.hidden && S.mode === "chef") stopPoll(); });
    window.addEventListener("resize", applyPanes);
    window.addEventListener("online", function () { if (S.mode === "chef") sync(true); });
  }

  /* ---------------------------------------------------------------- 시작 */
  function boot() {
    build();
    wire();
    var reduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    setMotion(store("motion") || (reduced ? "low" : "full"));
    setPhone(store("phone") || "none");
    var tab = sstore("tab") || "stage";
    setTab(["stage", "dag", "talk", "quick"].indexOf(tab) >= 0 ? tab : "stage");

    // 시작 모드는 저장값 그대로다. 저장값이 없으면(처음 여는 사람) 총괄셰프가 기본 —
    // 명시적으로 일반을 고른 사람만 일반으로 열린다.
    var saved = store("mode");
    var seen = store("v3_seen");
    setMode(saved ? saved : "chef", false);
    // v3_seen 은 첫 안내 토스트 전용 — 이 화면을 처음 보는 사람에게만 한 번 띄운다.
    if (!seen) {
      store("v3_seen", "1");
      setTimeout(function () {
        toast("🍳 총괄셰프 모드로 열었어요 — 위쪽 🏢 일반 사무실 로 옛 화면을 볼 수 있어요");
      }, 1200);
    }
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
