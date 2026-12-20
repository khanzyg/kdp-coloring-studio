/* ============================================================================
   총괄셰프 모드 · 오픈키친 + F1 피트월 (P1-S5)
   - 정본 명세: docs/03-plans/2026-12-17-uiux-master-spec.md (§5-1, §5-3, §5-5, §5-6)
   - 일반 사무실 ↔ 총괄셰프: 같은 페이지 안에서 갈아 끼운다 (#holo·3D 초기화 코드는 건드리지 않음)
   - 1440 3열(302/736/360) · 768–1199 2열(1fr+340px 드로어) · 390 단일컬럼+하단 3탭
   - 23(+2) 세부 상태 → 6톤(대기/조리중/검수/완료/실패/승인요청) + SVG 아이콘 + 라이브 라벨 유지
   - stopped 는 실패색 금지(idle 톤) · document.hidden 루프 정지 · prefers-reduced-motion 대응
   ========================================================================== */
(function () {
  "use strict";
  if (window.__CHEF_UI_LOADED) return;
  window.__CHEF_UI_LOADED = true;

  var AGENTS = ["codex", "claude", "gemini", "grok"];
  var ANAME = { codex: "코덱스", claude: "클로드", gemini: "제미나이", grok: "그록" };
  var ASHORT = { codex: "덱스", claude: "로두", gemini: "나이", grok: "록" };
  var AMODEL = { codex: "gpt-6.3-astra", claude: "claude-fable-5-2", gemini: "gemini-4-neon", grok: "grok-4.7" };

  /* 라이브 상태 문자열 정본 (chef-kitchen.js:8-14 + §5-3 + 이벤트/승인 상태 — 라벨 그대로 유지) */
  var STATE_LABEL = {
    idle: "대기", draft: "명세 작성", approval_pending: "승인 대기", phone_ai_wait: "폰 AI 대기",
    ready: "배정 준비", queued: "순서 대기", pending: "대기", assigned: "배정", running: "조리 중",
    assembling: "조립 중", reviewing: "검수 중", done: "완료", stopped: "중단", failed: "실패",
    needs_human: "사람 확인 필요", stalled: "정체", rejected: "거절됨", expired: "만료",
    granted: "승인됨", approved: "승인됨", paused: "일시 정지", resuming: "재개 중", handed_off: "승계",
    timeout: "시간 초과", task_action: "행위 승인 대기", canceled: "취소됨", cancelled: "취소됨",
    created: "생성", started: "시작", progress: "진행", registered: "등록",
    user: "사용자", system: "시스템", chef: "총괄셰프", worker: "담당자", agent: "담당자",
    "phone-ai": "폰 AI", pc: "PC", phone: "폰", read: "읽음", received: "명세 접수",
    work: "실행", assembly: "조립", review: "검수", notice: "알림", retry: "재시도",
    position: "대기 순서", checkpoint: "중간 저장", stale: "이전 응답", invited: "초대",
    joined: "입장", delegation: "승인 위임", auto_granted: "자동 승인", unverified: "검증 보류",
    resumed: "재개", completed_with_unread: "미확인 지시 있음", decision: "결정", error: "오류",
    instruct: "지시", edit: "수정", approve: "승인", stop: "중단", reject: "거절", media: "첨부"
  };

  /* 6톤 매핑 정본 (§5-3 · chef-kitchen.js 23개 + §5-3 추가 2개 + 라이브 보조 키)
     - stopped / paused / canceled 는 실패색 금지 → idle 톤 고정 */
  var TONE_MAP = {
    /* 1. 대기 (idle) — 점선 원 · 모션 없음 */
    idle: "idle",
    draft: "idle",
    ready: "idle",
    queued: "idle",
    pending: "idle",
    assigned: "idle",
    paused: "idle",
    stopped: "idle",
    canceled: "idle",
    cancelled: "idle",

    /* 2. 조리중 (running) — 회전 불꽃 · 3px 하단 바 1400ms 쉬머 */
    running: "running",
    assembling: "running",
    resuming: "running",
    resumed: "running",
    handed_off: "running",

    /* 3. 검수 (reviewing) — 돋보기 체크 · 테두리 240ms 1회 */
    reviewing: "reviewing",
    unverified: "reviewing",

    /* 4. 완료 (done) — 체크 · 260ms draw-on + 600ms 파티클 1회 */
    done: "done",
    approved: "done",
    granted: "done",
    auto_granted: "done",
    completed_with_unread: "done",

    /* 5. 실패 (failed) — 삼각 경고 · ±4px 3회 셰이크 300ms */
    failed: "failed",
    stalled: "failed",
    rejected: "failed",
    timeout: "failed",
    expired: "failed",
    error: "failed",

    /* 6. 승인요청 (approval) — 방패 손 · 상단 2px 펄스 1800ms */
    approval_pending: "approval",
    task_action: "approval",
    phone_ai_wait: "approval",
    needs_human: "approval"
  };

  /* 색 단독 금지(§5-3): 6톤별 고유 인라인 SVG 아이콘 */
  var TONE_SVG = {
    idle: '<svg class="ck-ico" viewBox="0 0 16 16" aria-hidden="true">' +
      '<circle cx="8" cy="8" r="5.5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-dasharray="2.6 2.2"/></svg>',
    running: '<svg class="ck-ico" viewBox="0 0 16 16" aria-hidden="true">' +
      '<path d="M8.6 1.8c.5 2.2-1.2 3.4-1.2 5.1 0 .9.6 1.6 1.4 1.6 1 0 1.7-.8 1.7-2 1.6 1.1 2.4 2.7 2.4 4.3a4.9 4.9 0 0 1-9.8 0c0-2.5 1.7-4.5 3.1-6.2.8-.9 1.6-1.8 2.4-2.8Z" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/></svg>',
    reviewing: '<svg class="ck-ico" viewBox="0 0 16 16" aria-hidden="true">' +
      '<circle cx="7" cy="7" r="4.8" fill="none" stroke="currentColor" stroke-width="1.5"/>' +
      '<path d="m10.7 10.7 3.3 3.3" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>' +
      '<path d="m5 7.1 1.4 1.4 2.6-2.7" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    done: '<svg class="ck-ico" viewBox="0 0 16 16" aria-hidden="true">' +
      '<path class="ck-ico-chk" pathLength="1" d="M3 8.4 6.5 11.9 13.2 4.6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    failed: '<svg class="ck-ico" viewBox="0 0 16 16" aria-hidden="true">' +
      '<path d="M8 2.2 14.2 13.2H1.8L8 2.2Z" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/>' +
      '<path d="M8 6.3v3.3" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/>' +
      '<circle cx="8" cy="11.4" r=".9" fill="currentColor"/></svg>',
    approval: '<svg class="ck-ico" viewBox="0 0 16 16" aria-hidden="true">' +
      '<path d="M8 1.8 13.3 4v4c0 3.1-2.2 5.2-5.3 6.2C4.9 13.2 2.7 11.1 2.7 8V4L8 1.8Z" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/>' +
      '<path d="M6.4 9.2V6.7m1.6 2.5V5.8m1.6 3.4V6.9" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/>' +
      '<path d="M6.4 9.2c0 1 .7 1.7 1.6 1.7s1.6-.7 1.6-1.7" fill="none" stroke="currentColor" stroke-width="1.4"/></svg>'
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
    "task.done": "완료 · 결과 전달", "task.delivered": "결과 전달", "task.model": "부하 모델 관측", "task.rejected": "반려",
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

  /* 실패 상태와 중단/일시정지 상태를 분리한다 — stopped 는 실패색 금지 */
  var FAILED_STATES = ["failed", "stalled", "rejected", "timeout", "expired", "error"];
  var PAUSED_STATES = ["stopped", "paused", "canceled", "cancelled"];
  var ACTIVE_STATES = ["running", "assembling", "reviewing", "resuming"];

  function toneOf(status) {
    if (!status) return "idle";
    var key = String(status).trim();
    return Object.prototype.hasOwnProperty.call(TONE_MAP, key) ? TONE_MAP[key] : "idle";
  }
  function eventTone(type) {
    if (!type) return "idle";
    if (type === "task.done" || type === "job.done" || type === "review.passed" || type === "approval.granted" || type === "approval.auto_granted") return "done";
    if (type === "task.failed" || type === "job.failed" || type === "task.stalled" || type === "review.rejected" || type === "task.rejected" || type === "approval.rejected" || type === "approval.expired" || type === "phone_ai.timeout") return "failed";
    if (type === "approval.pending" || type === "job.needs_human" || type === "phone_ai.invited") return "approval";
    if (type === "job.reviewing" || type === "job.unverified") return "reviewing";
    if (type === "task.started" || type === "job.started" || type === "job.assembling" || type === "job.resumed" || type === "task.handed_off") return "running";
    return "idle";
  }
  function taskLabel(status) {
    return status === "rejected" ? "반려" : label(STATE_LABEL, status);
  }
  function chipHtml(status, customText) {
    var st = status || "idle";
    var tone = toneOf(st);
    var txt = customText != null ? customText : label(STATE_LABEL, st);
    return '<span class="ck-chip" data-status="' + esc(st) + '" data-tone="' + tone + '">' +
      (TONE_SVG[tone] || TONE_SVG.idle) +
      '<span class="ck-chip-txt">' + esc(txt) + "</span></span>";
  }
  function setChip(el, status, customText) {
    if (!el) return;
    var st = status || "idle";
    var tone = toneOf(st);
    var txt = customText != null ? String(customText) : String(label(STATE_LABEL, st));
    var sig = st + "|" + tone + "|" + txt;
    if (el.dataset.csig === sig) return;
    el.dataset.csig = sig;
    el.dataset.status = st;
    el.dataset.tone = tone;
    el.innerHTML = (TONE_SVG[tone] || TONE_SVG.idle) + '<span class="ck-chip-txt">' + esc(txt) + "</span>";
  }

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

  /* ---------------------------------------------------------------- 모션 유틸 (§5-6) */
  var REDUCED_MQ = window.matchMedia ? window.matchMedia("(prefers-reduced-motion: reduce)") : null;
  var ACTIVE_ANIMS = [];
  var ACTIVE_TIMERS = [];

  function prefersReduced() {
    return !!(REDUCED_MQ && REDUCED_MQ.matches);
  }
  function canAnimateFull() {
    return S.motion === "full" && !prefersReduced() && !document.hidden && S.mode === "chef";
  }
  function canAnimateSubtle() {
    return S.motion !== "off" && !prefersReduced() && !document.hidden && S.mode === "chef";
  }
  function cancelChefAnimations() {
    while (ACTIVE_ANIMS.length) {
      var a = ACTIVE_ANIMS.pop();
      try { a.cancel(); } catch (e) { }
    }
    while (ACTIVE_TIMERS.length) {
      clearTimeout(ACTIVE_TIMERS.pop());
    }
    if (ROOT) {
      $$(".ck-burst, .ck-flight", ROOT).forEach(function (n) { n.remove(); });
    }
  }
  function triggerOneShot(el, cls, ms) {
    if (!el || !canAnimateSubtle()) return;
    el.classList.remove(cls);
    void el.offsetWidth;
    el.classList.add(cls);
    var t = setTimeout(function () {
      var idx = ACTIVE_TIMERS.indexOf(t);
      if (idx >= 0) ACTIVE_TIMERS.splice(idx, 1);
      el.classList.remove(cls);
    }, ms + 40);
    ACTIVE_TIMERS.push(t);
  }
  /* 완료 폭죽 1회 (600ms, 16 파티클, transform+opacity 전용) */
  function burstDone(anchor) {
    if (!ROOT || !anchor || !canAnimateFull()) return;
    var r = anchor.getBoundingClientRect();
    if (!r.width || !r.height) return;
    var box = mk("div", "ck-burst");
    box.setAttribute("aria-hidden", "true");
    box.style.left = Math.round(r.left + r.width * 0.5) + "px";
    box.style.top = Math.round(r.top + r.height * 0.45) + "px";
    var palette = ["var(--tone-done)", "var(--accent-copper)", "var(--tone-approval)", "var(--id-codex)"];
    var count = 16;
    for (var i = 0; i < count; i++) {
      var pt = mk("span", "ck-pt");
      var ang = (Math.PI * 2 * i) / count + (i % 2 ? 0.14 : -0.14);
      var dist = 24 + (i % 4) * 10;
      pt.style.setProperty("--dx", Math.round(Math.cos(ang) * dist) + "px");
      pt.style.setProperty("--dy", Math.round(Math.sin(ang) * dist - 10) + "px");
      pt.style.setProperty("--pt-c", palette[i % palette.length]);
      box.appendChild(pt);
    }
    ROOT.appendChild(box);
    var t = setTimeout(function () {
      var idx = ACTIVE_TIMERS.indexOf(t);
      if (idx >= 0) ACTIVE_TIMERS.splice(idx, 1);
      box.remove();
    }, 640);
    ACTIVE_TIMERS.push(t);
  }
  /* 배정·승계 이동 칩 (220ms, --ease-out) */
  function flyAssign(fromEl, toEl, labelText) {
    if (!ROOT || !fromEl || !toEl || !canAnimateFull() || !fromEl.animate) return;
    var a = fromEl.getBoundingClientRect();
    var b = toEl.getBoundingClientRect();
    if (!a.width || !b.width) return;
    var chip = mk("span", "ck-flight", labelText);
    chip.setAttribute("aria-hidden", "true");
    chip.style.left = Math.round(a.left + 8) + "px";
    chip.style.top = Math.round(a.top + 8) + "px";
    ROOT.appendChild(chip);
    var dx = Math.round(b.left - a.left);
    var dy = Math.round(b.top - a.top);
    var anim = chip.animate(
      [
        { transform: "translate3d(0,0,0) scale(1)", opacity: 1 },
        { transform: "translate3d(" + dx + "px," + dy + "px,0) scale(.94)", opacity: 0 }
      ],
      { duration: 220, easing: "cubic-bezier(.23,1,.32,1)" }
    );
    ACTIVE_ANIMS.push(anim);
    var clean = function () {
      var idx = ACTIVE_ANIMS.indexOf(anim);
      if (idx >= 0) ACTIVE_ANIMS.splice(idx, 1);
      chip.remove();
    };
    anim.onfinish = clean;
    anim.oncancel = clean;
  }

  /* ---------------------------------------------------------------- 상태 */
  var S = {
    mode: "normal", motion: "full", phone: "none", tab: "stage",
    drawerOpen: true, sheetOpen: false, sheetSnap: "half", quickOpen: false,
    jobId: null, jobs: [], job: null, tasks: [], approvals: [], events: [], lastId: "",
    liveExec: [], liveProjects: [], liveDefaultProjectId: "", liveRev: "", liveBoot: "", liveAt: 0,
    threads: [], agents: {}, health: {}, queue: null, unreviewed: false,
    fails: 0, lastOk: 0, gen: 0, busy: false, pollTimer: null, tickTimer: null, threadsSig: "",
    syncCtrl: null, syncInFlight: false, syncJobId: "", wasHidden: false, syncPaused: false,
    skew: 0,
    prevTaskState: {}, prevTaskAgent: {}, prevJobStatus: null, hasSyncedOnce: false,
    talk: { id: null, msgs: [], after: "", agent: "all", kind: "", errors: false, task: null,
            files: [], draft: "", open: false, sig: "",
            reqId: 0, ctrl: null, inFlight: false, inFlightId: 0, inFlightFull: false, inFlightParams: "",
            lastOkAt: 0, lastOkId: null },
    qp: { proposal: null, proposalReqId: 0, idem: null, sig: "", ctrl: null, timer: null, tick: null,
          reqId: 0, flightSeq: 0, inFlightId: 0, settledReqId: 0,
          ticket: null, pollTimer: null, pollAt: 0, started: 0, tries: 0,
          inFlight: false, paused: false, elapsed: null, raw: "", source: "",
          promptDirty: false, promptDraft: "",
          busy: false, dispatching: false },
    ap: { id: null, busy: false, closed: false, key: null, lastAction: null, msg: "", error: false, open: false, forceBar: false }
  };
  /* 사진은 blob: URL 로 한 번만 받아 두고 화면을 다시 그려도 같은 주소를 쓴다 */
  var MEDIA = { urls: {}, loading: {}, epoch: 0 };

  function store(key, value) {
    try {
      if (value === undefined) return localStorage.getItem("office.chef." + key);
      if (value === null) localStorage.removeItem("office.chef." + key);
      else localStorage.setItem("office.chef." + key, value);
    } catch (e) { }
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
    var extSignal = opts.signal || null;
    if (extSignal && extSignal.aborted) {
      var pre = new Error("요청이 취소되었어요.");
      pre.code = "aborted";
      pre.aborted = true;
      return Promise.reject(pre);
    }
    var ctrl = new AbortController();
    var timedOut = false;
    var extAborted = false;
    var onExtAbort = null;
    if (extSignal && extSignal.addEventListener) {
      onExtAbort = function () {
        extAborted = true;
        clearTimeout(timer);
        try { ctrl.abort(); } catch (e) { }
      };
      extSignal.addEventListener("abort", onExtAbort, { once: true });
    }
    var timer = setTimeout(function () {
      timedOut = true;
      try { ctrl.abort(); } catch (e) { }
    }, opts.timeout || 9500);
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
        if (extAborted && !timedOut) {
          var ab = new Error("요청이 취소되었어요.");
          ab.code = "aborted";
          ab.aborted = true;
          throw ab;
        }
        var t = new Error("응답이 늦어 요청을 접었어요 — 잠시 뒤 다시 시도해 주세요.");
        t.code = "timeout";
        throw t;
      }
      throw e;
    }).finally(function () {
      clearTimeout(timer);
      if (extSignal && onExtAbort && extSignal.removeEventListener) {
        extSignal.removeEventListener("abort", onExtAbort);
      }
    });
  }

  /* ---------------------------------------------------------------- DOM */
  var ROOT = null;
  var TAB_ICO = {
    stage: '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M10.8 2.5c.6 2.6-1.4 4-1.4 6 0 1.1.8 1.9 1.7 1.9 1.2 0 2-1 2-2.4 1.9 1.3 2.9 3.2 2.9 5.2a6 6 0 0 1-12 0c0-3 2-5.4 3.7-7.4 1-1.1 2-2.2 3.1-3.3Z" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/></svg>',
    dag: '<svg viewBox="0 0 20 20" aria-hidden="true"><rect x="3" y="3.5" width="5.5" height="4.5" rx="1.2" fill="none" stroke="currentColor" stroke-width="1.5"/><rect x="11.5" y="3.5" width="5.5" height="4.5" rx="1.2" fill="none" stroke="currentColor" stroke-width="1.5"/><rect x="7.2" y="12" width="5.6" height="4.5" rx="1.2" fill="none" stroke="currentColor" stroke-width="1.5"/><path d="M5.7 8v2h8.6V8M10 10v2" fill="none" stroke="currentColor" stroke-width="1.5"/></svg>',
    talk: '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M4 5.5A2.5 2.5 0 0 1 6.5 3h7A2.5 2.5 0 0 1 16 5.5v6A2.5 2.5 0 0 1 13.5 14H8.6L5 16.8V14h-.5A2.5 2.5 0 0 1 2 11.5v-4" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/></svg>',
    chevron: '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="m4 6 4 4 4-4" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>'
  };

  var HTML = [
    /* 1. 승인요청 배너 (sticky, 있을 때만 · §5-1) */
    '<div class="ap-banner" id="apBanner" hidden role="region" aria-label="승인 요청 알림" data-tone="approval">',
    '  <span class="ap-ban-ic" aria-hidden="true">' + TONE_SVG.approval + '</span>',
    '  <span class="ap-ban-txt"><strong id="apBannerTitle">승인 대기</strong><span id="apBannerSub"></span></span>',
    '  <button class="ap-ban-btn" id="apBannerGo" type="button">확인</button>',
    '</div>',

    /* 2. 1줄 피트월 요약 바 (모바일 48px / 데스크톱 44px · §5-1) */
    '<div class="f1" id="f1Bar" role="region" aria-label="F1 피트월 관제바">',
    '  <button class="f1-chef" id="f1Chef" type="button" title="작업 총괄셰프 · 피트월 상세 열기" data-agent="codex">',
    '    <span class="f1-id-dot" aria-hidden="true"></span>',
    '    <b id="f1ChefName">덱스</b><small id="f1ChefModel">gpt-6.3-astra</small>',
    '  </button>',
    '  <span class="ck-chip" id="f1Status" data-status="idle" data-tone="idle">' + TONE_SVG.idle + '<span class="ck-chip-txt">대기</span></span>',
    '  <span class="f1-sep" aria-hidden="true"></span>',
    '  <span class="f1-res f1-desk" id="f1Reserve">예비 —</span>',
    '  <span class="f1-life f1-desk" id="f1Life" data-st="wait"><i class="dot"></i><span id="f1LifeTxt">대기</span></span>',
    '  <span class="f1-chip f1-desk" id="f1Queue">대기열 —</span>',
    '  <button class="f1-chip" id="f1Appr" type="button" data-hot="0">승인 —</button>',
    '  <span class="f1-conn f1-desk" id="f1Conn" data-st="wait"><i class="dot"></i><span id="f1ConnTxt">연결 확인 중</span></span>',
    '  <button class="f1-chip f1-tab-drawer" id="f1DrawerBtn" type="button" aria-pressed="true">톡방</button>',
    '  <button class="f1-more" id="f1SheetBtn" type="button" aria-expanded="false" aria-controls="f1Sheet" aria-label="피트월 상세 열기">',
    '    <span>관제</span>' + TAB_ICO.chevron + '</button>',
    '</div>',

    /* 3. 피트월 상세 바텀시트 (88px / 55dvh / 92dvh) */
    '<div class="f1-backdrop" id="f1Backdrop" hidden></div>',
    '<section class="f1-sheet" id="f1Sheet" hidden role="dialog" aria-label="피트월 상세 관제" data-snap="half">',
    '  <div class="f1-sheet-head" id="f1SheetHandle">',
    '    <div class="f1-grab" aria-hidden="true"></div>',
    '    <div class="f1-sheet-bar">',
    '      <b>피트월 상세</b>',
    '      <div class="f1-snaps" role="group" aria-label="시트 높이">',
    '        <button type="button" data-snap="peek" aria-pressed="false">88</button>',
    '        <button type="button" data-snap="half" aria-pressed="true">중간</button>',
    '        <button type="button" data-snap="full" aria-pressed="false">전체</button>',
    '        <button type="button" id="f1SheetClose" aria-label="시트 닫기">✕</button>',
    '      </div>',
    '    </div>',
    '  </div>',
    '  <div class="f1-sheet-body">',
    '    <div class="f1-srow">',
    '      <span class="f1-res" id="f1ReserveSheet">예비 —</span>',
    '      <span class="f1-life" id="f1LifeSheet" data-st="wait"><i class="dot"></i><span id="f1LifeTxtSheet">대기</span></span>',
    '    </div>',
    '    <div class="f1-srow">',
    '      <span class="f1-lb">폰 AI</span>',
    '      <div class="cseg" id="f1Phone" role="group" aria-label="폰 AI 투입">',
    '        <button type="button" data-phone="none">없음</button>',
    '        <button type="button" data-phone="mungchi">뭉치</button>',
    '        <button type="button" data-phone="molkang">몰캉이</button>',
    '      </div>',
    '    </div>',
    '    <div class="f1-srow">',
    '      <span class="f1-lb">모션</span>',
    '      <div class="cseg sm" id="f1Motion" role="group" aria-label="모션 강도">',
    '        <button type="button" data-motion="full">Full</button>',
    '        <button type="button" data-motion="low">Low</button>',
    '        <button type="button" data-motion="off">Off</button>',
    '      </div>',
    '    </div>',
    '    <div class="f1-srow f1-c">',
    '      <button class="f1-nav" data-nav="-1" type="button" aria-label="이전 프로젝트">‹</button>',
    '      <div class="f1-track" id="f1Track" role="list" aria-label="Git 프로젝트 전광판"></div>',
    '      <button class="f1-nav" data-nav="1" type="button" aria-label="다음 프로젝트">›</button>',
    '      <button class="f1-refresh" id="f1ProjRefresh" type="button" aria-label="프로젝트 새로고침">↻</button>',
    '    </div>',
    '    <div class="f1-srow">',
    '      <span class="f1-conn" id="f1ConnSheet" data-st="wait"><i class="dot"></i><span id="f1ConnTxtSheet">연결 확인 중</span></span>',
    '      <span class="f1-chip" id="f1QueueSheet">대기열 —</span>',
    '      <button class="f1-chip" id="f1Back" type="button" aria-label="일반 사무실로 돌아가기">↩ 일반 사무실</button>',
    '    </div>',
    '  </div>',
    '  <div class="f1-pop" id="f1Pop" hidden></div>',
    '</section>',

    /* 4. 메인 반응형 셸 (1440: 3열 302/736/360 | 768–1199: 1fr+340px | 390: 단일 컬럼) */
    '<div class="ck-shell" id="ckBody">',
    '  <div class="ck-tabbar-tablet" role="tablist" aria-label="작업 뷰 전환">',
    '    <button type="button" data-tab="stage" role="tab" aria-selected="true">키친</button>',
    '    <button type="button" data-tab="dag" role="tab" aria-selected="false">DAG·주문 <em id="tabDagNT" hidden></em></button>',
    '  </div>',

    '  <section class="pane ck-col-left" data-pane="dag" aria-label="DAG·주문">',
    '    <div class="dag-bar">',
    '      <div class="dag-h">파트 분배표 <small id="ckDagN">0</small></div>',
    '      <button type="button" class="dag-qp-btn" id="dagQuickToggle" aria-expanded="false" aria-controls="qpPanel">⚡ 전략</button>',
    '    </div>',
    '    <div class="qp-panel" id="qpPanel" hidden>',
    '      <div class="qp">',
    '        <label for="qpText">무엇을 시킬까요? — 전략을 먼저 받고, 고쳐서 바로 시킵니다</label>',
    '        <textarea id="qpText" rows="3" placeholder="예) 출판 관제실에 2권 표지 3안 비교표 만들어서 노션에 올려 줘"></textarea>',
    '        <div class="qp-row">',
    '          <button id="qpAsk" type="button" class="pri">⚡ 전략 받기</button>',
    '          <span class="qp-hint" id="qpHint">읽기 전용 · AI 1회</span>',
    '        </div>',
    '        <div class="qp-sec" id="qpSec" hidden>분석 중… <b id="qpSecN">0초</b>',
    '          <button id="qpCancel" type="button">취소</button></div>',
    '        <div class="qp-card" id="qpCard" hidden></div>',
    '      </div>',
    '    </div>',
    '    <div class="dagmap" id="ckDagMap" role="group" aria-label="파트 분배표 (의존 순서 계층)" hidden></div>',
    '    <ol class="dag" id="ckDag"></ol>',
    '    <p class="emptymsg" id="ckDagEmpty" hidden>아직 분배된 파트가 없습니다 — ⚡ 전략으로 첫 작업을 시키면 여기에 뜹니다.</p>',
    '  </section>',

    '  <section class="pane ck-col-center" data-pane="stage" aria-label="키친 무대">',
    '    <div class="ck-top">',
    '      <ol class="ck-steps" id="ckSteps" aria-label="4단계 진행">',
    '        <li data-step="1" data-state="idle" data-tone="idle"><i>1</i><b>명세</b><small>—</small></li>',
    '        <li data-step="2" data-state="idle" data-tone="idle"><i>2</i><b>분배</b><small>—</small></li>',
    '        <li data-step="3" data-state="idle" data-tone="idle"><i>3</i><b>병렬 조리</b><small>—</small></li>',
    '        <li data-step="4" data-state="idle" data-tone="idle"><i>4</i><b>조립·검수</b><small>—</small></li>',
    '      </ol>',
    '      <div class="ck-prog" aria-hidden="true"><div class="ck-prog-fill" id="ckProgFill"></div></div>',
    '      <div class="ck-job">',
    '        <select id="ckJobSel" aria-label="작업 고르기"></select>',
    '        <b id="ckJobTitle">작업을 기다리는 중</b>',
    '        <span class="ck-chip" id="ckJobStatus" data-status="idle" data-tone="idle">' + TONE_SVG.idle + '<span class="ck-chip-txt">대기</span></span>',
    '        <span class="ck-chip mono" id="ckElapsed">00:00</span>',
    '        <span class="ck-live" id="ckLive" data-state="off">이벤트 대기</span>',
    '      </div>',
    '    </div>',
    '    <div class="podium" id="ckChef" data-agent="codex">',
    '      <div class="pod-main">',
    '        <span class="pod-av" id="ckChefAv" aria-hidden="true">덱</span>',
    '        <div class="pod-id"><b id="ckChefName">덱스</b><small id="ckChefModel">gpt-6.3-astra</small></div>',
    '        <span class="pod-life" id="ckChefLife">대기</span>',
    '      </div>',
    '      <div class="pod-res" id="ckReserve"></div>',
    '      <ol class="pod-hand" id="ckHandoffs" aria-label="승계 이력"></ol>',
    '    </div>',
    '    <ul class="ck-tree" id="ckTree" aria-label="직원 트리" hidden></ul>',
    '    <div class="stations" id="ckStations"></div>',
    '    <div class="ckwarn" id="ckWarn" role="status" hidden></div>',
    '    <details class="feed" id="ckFeed" open>',
    '      <summary>티키타카 <small id="ckFeedNote">실제 이벤트만</small></summary>',
    '      <ol id="ckFeedList" aria-label="티키타카 이벤트"></ol>',
    '      <p class="feedempty" id="ckFeedEmpty" hidden>아직 이벤트가 없습니다.</p>',
    '    </details>',
    '  </section>',

    '  <section class="pane ck-col-right" data-pane="talk" aria-label="AI 톡방">',
    /* P2-S8 ④ 통합 톡방(talkroom.js · t9) 마운트 자리 — window.TalkRoom 이 있으면 아래 기존 UI 는 숨는다 */
    '    <div id="talkRoomMount" class="talkroom-mount" hidden></div>',
    '    <div class="tp-head">',
    '      <button id="tpBack" type="button" hidden>← 목록</button>',
    '      <b id="tpTitle">AI 톡방</b>',
    '      <span class="ck-chip" id="tpStatus" data-status="idle" data-tone="idle">' + TONE_SVG.idle + '<span class="ck-chip-txt">대기</span></span>',
    '    </div>',
    '    <div class="tp-scroll">',
    '      <div class="tp-threads" id="tpThreads"></div>',
    '      <div id="tpThread" hidden>',
    '        <div class="tp-filters">',
    '          <div class="cseg sm" id="tpAgents" role="group" aria-label="담당 필터">',
    '            <button type="button" data-agent="all" aria-pressed="true">전체</button>',
    '            <button type="button" data-agent="codex" aria-pressed="false">덱스</button>',
    '            <button type="button" data-agent="claude" aria-pressed="false">로두</button>',
    '            <button type="button" data-agent="gemini" aria-pressed="false">나이</button>',
    '            <button type="button" data-agent="grok" aria-pressed="false">록</button>',
    '          </div>',
    '          <select id="tpKind" aria-label="종류 필터">',
    '            <option value="">전체</option><option value="user">지시</option>',
    '            <option value="agent">담당자</option><option value="system">시스템</option>',
    '            <option value="approval">승인</option><option value="media">사진</option>',
    '          </select>',
    '          <button type="button" id="tpErr" aria-pressed="false">오류</button>',
    '          <button type="button" id="tpTaskFilter" hidden></button>',
    '        </div>',
    '        <ol class="tp-tl" id="tpTL" aria-live="polite"></ol>',
    '      </div>',
    '      <p class="tp-empty" id="tpEmpty">작업이 없습니다 — ⚡ 전략에서 첫 작업을 시키면 여기에 대화가 생깁니다.</p>',
    '    </div>',
    '    <div class="tp-wrap">',
    '      <div class="tp-ment" id="tpMent" role="listbox" aria-label="멘션할 담당자" hidden></div>',
    '      <div class="tp-compose">',
    '        <div class="tp-strip" id="tpStrip" hidden></div>',
    '        <div class="tp-row">',
    '          <button class="ic" id="tpAttach" type="button" aria-label="사진 첨부">📎</button>',
    '          <input type="file" id="tpFile" accept="image/png,image/jpeg,image/webp,image/gif" multiple hidden>',
    '          <textarea id="tpInput" rows="1" enterkeyhint="enter" autocomplete="off" spellcheck="false"',
    '            placeholder="@덱스 처럼 멘션으로 지시"></textarea>',
    '          <button class="send" id="tpSend" type="button">보내기</button>',
    '        </div>',
    '        <div class="tp-foot"><span id="tpIntent">지시로 판정됩니다</span><span id="tpBusy" hidden>전송 중…</span></div>',
    '      </div>',
    '    </div>',
    '  </section>',
    '</div>',

    /* 5. 승인·거절·재시도 엄지 존 (하단 96px 존 · 버튼 >= 48×44 · §5-5) */
    '<div class="appr" id="apBar" hidden role="region" aria-labelledby="apTitle" data-tone="approval">',
    '  <div class="ap-main">',
    '    <b id="apTitle">승인 요청</b>',
    '    <span class="ck-chip" id="apRisk" data-status="pending" data-tone="idle">' + TONE_SVG.idle + '<span class="ck-chip-txt">보통</span></span>',
    '    <p id="apSum"></p>',
    '    <button id="apDetailBtn" type="button" class="lnk">상세</button>',
    '    <pre id="apDetail" hidden></pre>',
    '  </div>',
    '  <p class="ap-state" id="apState" role="status"></p>',
    '  <div class="ap-acts">',
    '    <button id="apOk" type="button" class="ok">' + TONE_SVG.done + '<span>승인</span></button>',
    '    <button id="apNo" type="button" class="no">' + TONE_SVG.failed + '<span>거절</span></button>',
    '    <button id="apRetry" type="button" class="retry" hidden>↻ 재시도</button>',
    '  </div>',
    '</div>',

    /* 6. 모바일 하단 3탭 바 (56px + safe-area-bottom · §5-1) */
    '<nav class="ctabs" role="tablist" aria-label="총괄셰프 하단 탭">',
    '  <button type="button" data-tab="stage" role="tab" aria-selected="true">' + TAB_ICO.stage + '<span>키친</span></button>',
    '  <button type="button" data-tab="dag" role="tab" aria-selected="false">' + TAB_ICO.dag + '<span>DAG·주문</span><em id="tabDagN" hidden></em></button>',
    '  <button type="button" data-tab="talk" role="tab" aria-selected="false">' + TAB_ICO.talk + '<span>톡방</span><em id="tabTalkN" hidden></em></button>',
    '</nav>',

    '<div class="toast" id="chefToast" hidden role="status" aria-live="polite"></div>'
  ].join("\n");

  var toastTimer = null;
  function toast(msg) {
    if (document.hidden) return;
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
    wrap.dataset.hidden = document.hidden ? "1" : "0";
    wrap.dataset.drawer = "open";
    wrap.innerHTML = HTML;
    main.appendChild(wrap);
    ROOT = wrap;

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

  /* 일반 사무실 생명주기 연결 (t2 #holo 규약 그대로 유지) */
  function pauseNormal() {
    try { if (window.OFFICE_LIFE && window.OFFICE_LIFE.pause) window.OFFICE_LIFE.pause(); } catch (e) { }
    try { if (window.HOLO && window.HOLO.suspend) window.HOLO.suspend(); } catch (e) { }
  }
  function resumeNormal() {
    try { if (window.OFFICE_LIFE && window.OFFICE_LIFE.resume) window.OFFICE_LIFE.resume(); } catch (e) { }
    try { if (window.HOLO && window.HOLO.resume) window.HOLO.resume(); } catch (e) { }
  }

  /* ---------------------------------------------------------------- 모드·시트·탭 */
  function setMode(mode, save) {
    S.mode = mode === "chef" ? "chef" : "normal";
    document.body.classList.toggle("chef-on", S.mode === "chef");
    if (ROOT) {
      ROOT.hidden = S.mode !== "chef";
      ROOT.dataset.hidden = document.hidden ? "1" : "0";
    }
    syncModeUI();
    if (save !== false) store("mode", S.mode);
    if (S.mode === "chef") {
      pauseNormal();
      S.wasHidden = S.syncPaused = document.hidden;
      if (!S.jobId) S.jobId = sstore("job") || null;
      applyPanes();
      if (!document.hidden) {
        sync("refresh");
        startTick();
        if (!projectsLoaded) loadProjects();
      }
    } else {
      abortSync();
      abortTalk();
      abortProjects();
      stopTick();
      cancelChefAnimations();
      closeSheet();
      qpReset();
      qpBusy(false);
      resumeNormal();
    }
  }

  function setMotion(value) {
    if (["full", "low", "off"].indexOf(value) < 0) return;
    S.motion = value;
    if (ROOT) ROOT.dataset.motion = value;
    $$("#f1Motion [data-motion]", ROOT).forEach(function (b) {
      b.setAttribute("aria-pressed", String(b.dataset.motion === value));
    });
    if (value !== "full") cancelChefAnimations();
    store("motion", value);
  }

  function setPhone(value) {
    S.phone = ["none", "mungchi", "molkang"].indexOf(value) >= 0 ? value : "none";
    $$("#f1Phone [data-phone]", ROOT).forEach(function (b) {
      b.setAttribute("aria-pressed", String(b.dataset.phone === S.phone));
    });
    store("phone", S.phone);
  }

  function setQuickOpen(open) {
    S.quickOpen = !!open;
    var panel = $("#qpPanel", ROOT);
    var btn = $("#dagQuickToggle", ROOT);
    if (panel) panel.hidden = !S.quickOpen;
    if (btn) btn.setAttribute("aria-expanded", String(S.quickOpen));
    if (S.quickOpen && !document.hidden) {
      setTimeout(function () {
        if (!S.quickOpen || S.mode !== "chef" || document.hidden) return;
        var t = $("#qpText", ROOT);
        if (t && !t.value) t.focus({ preventScroll: true });
      }, 60);
    }
  }

  function setSheetSnap(snap) {
    if (["peek", "half", "full"].indexOf(snap) < 0) snap = "half";
    S.sheetSnap = snap;
    var sheet = $("#f1Sheet", ROOT);
    if (sheet) sheet.dataset.snap = snap;
    $$(".f1-snaps [data-snap]", ROOT).forEach(function (b) {
      b.setAttribute("aria-pressed", String(b.dataset.snap === snap));
    });
  }
  function openSheet(snap) {
    S.sheetOpen = true;
    setSheetSnap(snap || S.sheetSnap || "half");
    var sheet = $("#f1Sheet", ROOT);
    var back = $("#f1Backdrop", ROOT);
    var btn = $("#f1SheetBtn", ROOT);
    if (sheet) sheet.hidden = false;
    if (back) back.hidden = false;
    if (btn) btn.setAttribute("aria-expanded", "true");
    if (ROOT) ROOT.dataset.sheet = "open";
    if (!projectsLoaded || projectsInterrupted) loadProjects();
  }
  function closeSheet() {
    S.sheetOpen = false;
    var sheet = $("#f1Sheet", ROOT);
    var back = $("#f1Backdrop", ROOT);
    var btn = $("#f1SheetBtn", ROOT);
    var pop = $("#f1Pop", ROOT);
    if (sheet) sheet.hidden = true;
    if (back) back.hidden = true;
    if (pop) pop.hidden = true;
    if (btn) btn.setAttribute("aria-expanded", "false");
    if (ROOT) ROOT.dataset.sheet = "closed";
  }

  function setDrawer(open) {
    S.drawerOpen = !!open;
    if (ROOT) ROOT.dataset.drawer = S.drawerOpen ? "open" : "closed";
    var btn = $("#f1DrawerBtn", ROOT);
    if (btn) btn.setAttribute("aria-pressed", String(S.drawerOpen));
    applyPanes();
  }

  function viewportBand() {
    var w = window.innerWidth || 390;
    if (w >= 1200) return "desktop";
    if (w >= 768) return "tablet";
    return "mobile";
  }

  function setTab(tab) {
    if (tab === "quick") {
      tab = "dag";
      setQuickOpen(true);
    }
    if (["stage", "dag", "talk"].indexOf(tab) < 0) tab = "stage";
    S.tab = tab;
    if (ROOT) ROOT.dataset.tab = tab;
    $$(".ctabs [data-tab], .ck-tabbar-tablet [data-tab]", ROOT).forEach(function (b) {
      b.setAttribute("aria-selected", String(b.dataset.tab === tab));
    });
    if (viewportBand() === "tablet" && tab === "talk") {
      S.drawerOpen = true;
      if (ROOT) ROOT.dataset.drawer = "open";
    }
    applyPanes();
    sstore("tab", tab);
    if (S.mode === "chef") renderApproval();
    if (tab === "talk") renderTalk(true);
  }

  function applyPanes() {
    if (!ROOT) return;
    var band = viewportBand();
    var leftTab = S.tab === "dag" ? "dag" : "stage";
    $$(".pane", ROOT).forEach(function (p) {
      var name = p.dataset.pane;
      var show = false;
      if (band === "desktop") {
        show = true;
      } else if (band === "tablet") {
        show = (name === leftTab) || (name === "talk" && S.drawerOpen);
      } else {
        show = (name === S.tab);
      }
      p.hidden = !show;
    });
    $$(".ck-tabbar-tablet [data-tab]", ROOT).forEach(function (b) {
      b.setAttribute("aria-selected", String(b.dataset.tab === leftTab));
    });
  }

  /* ---------------------------------------------------------------- 폴링·타이머 */
  function stopPoll() {
    clearTimeout(S.pollTimer);
    S.pollTimer = null;
  }
  function abortSync() {
    stopPoll();
    var prev = S.syncCtrl;
    S.gen += 1;
    S.syncCtrl = null;
    S.syncInFlight = false;
    S.syncJobId = "";
    if (prev && !S.lastOk) renderConn("wait", "연결 확인 중단됨");
    if (prev) { try { prev.abort(); } catch (e) { } }
  }
  function stopTick() {
    clearInterval(S.tickTimer);
    S.tickTimer = null;
  }
  function schedule(ms) {
    stopPoll();
    if (S.mode !== "chef" || document.hidden) return;
    S.pollTimer = setTimeout(sync, ms);
  }
  function pollDelay() {
    if (S.fails) return Math.min(20000, 3500 * S.fails);
    if (S.job && ACTIVE_STATES.indexOf(S.job.status) >= 0) return 2500;
    if (S.job && ["approval_pending", "phone_ai_wait", "queued"].indexOf(S.job.status) >= 0) return 3500;
    if ((S.tab === "talk" || viewportBand() !== "mobile") && S.talk.open) return 4000;
    return 7000;
  }

  function sync(force) {
    stopPoll();
    if (S.mode !== "chef" || document.hidden) return;
    var want = S.jobId || "";
    if (S.syncInFlight && S.syncJobId === want && force !== "refresh") return;
    var prev = S.syncCtrl;
    var gen = ++S.gen;
    var ctrl = new AbortController();
    S.syncCtrl = ctrl;
    S.syncInFlight = true;
    S.syncJobId = want;
    if (prev) { try { prev.abort(); } catch (e) { } }
    var q = [];
    if (S.jobId) {
      q.push("job_id=" + encodeURIComponent(S.jobId));
      if (S.lastId) q.push("after=" + encodeURIComponent(S.lastId));
    }
    if (S.liveRev && S.liveBoot) {
      q.push("live_rev=" + encodeURIComponent(S.liveRev));
      q.push("live_boot=" + encodeURIComponent(S.liveBoot));
    }
    api("sync" + (q.length ? "?" + q.join("&") : ""), { signal: ctrl.signal }).then(function (d) {
      if (gen !== S.gen || S.mode !== "chef" || (S.jobId || "") !== want) return;
      S.syncInFlight = false;
      S.syncCtrl = null;
      S.fails = 0;
      S.lastOk = Date.now();
      noteSkew(d.now);
      applySync(d, force);
      schedule(pollDelay());
    }).catch(function (e) {
      if (gen !== S.gen || S.mode !== "chef") return;
      S.syncInFlight = false;
      S.syncCtrl = null;
      if (e && e.code === "aborted") {
        if (!S.lastOk) renderConn("wait", "조회 취소됨");
        schedule(pollDelay());
        return;
      }
      S.fails += 1;
      renderConn("off", connLabel(e));
      schedule(pollDelay());
    });
  }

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
    S.jobs = Array.isArray(d.jobs) && d.jobs.length ? d.jobs : [];
    S.threads = d.threads || [];
    var liveChanged = false;
    if (d.live_unchanged) { S.liveAt = Date.now(); /* 변경 없음 — 이전 liveExec 유지 */ }
    else if (Array.isArray(d.live_exec)) {
      S.liveExec = d.live_exec;
      S.liveProjects = arr(d.live_projects);
      S.liveDefaultProjectId = d.live_default_project_id || "";
      S.liveAt = Date.now();
      liveChanged = true;
    }
    if (d.live_rev) S.liveRev = String(d.live_rev);
    if (d.live_boot) S.liveBoot = String(d.live_boot);
    /* 작업을 자동 선택해 아래에서 조기 반환하기 전에라도, 바뀐 단건 상태는 칩에 바로 반영한다. */
    if (liveChanged && projectsLoaded) renderProjects();
    S.superseded = supersededMap(S.jobs);
    if (S.jobId && (!d.job || (d.job.job_id !== S.jobId && !S.jobs.some(function (j) { return j.job_id === S.jobId; })))) {
      S.jobId = null;
      S.job = null; S.tasks = []; S.approvals = []; S.events = []; S.lastId = "";
      sstore("job", null);
    }
    if (!S.jobId && S.jobs.length) {
      var pick = S.jobs[0].job_id;
      S.jobId = pick;
      sstore("job", pick);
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
    S.hasSyncedOnce = true;
    mountTalkRoom();
    if (S.trMounted) {
      if (S.trJob !== S.jobId) {
        S.trJob = S.jobId;
        try { window.TalkRoom && window.TalkRoom.setJob && window.TalkRoom.setJob(S.jobId); } catch (e) { /* 톡방 오류가 키친 동기화를 막지 않게 */ }
      }
      return;
    }
    if (!document.hidden && (S.tab === "talk" || viewportBand() !== "mobile") && S.talk.open) syncTalk();
  }

  /* P2-S8 ④ 통합 톡방 마운트 계약: mount 1회(멱등) · 있으면 기존 톡 UI·폴링 정지 · 없으면 기존 UI 폴백 */
  function mountTalkRoom() {
    if (S.trMounted || !ROOT) return;
    var tr = window.TalkRoom, el = $("#talkRoomMount", ROOT);
    if (!tr || typeof tr.mount !== "function" || !el) return;
    S.trMounted = true;
    try { tr.mount(el); } catch (e) { S.trMounted = false; return; }
    abortTalk();
    S.talk.open = false;
    el.hidden = false;
    ROOT.dataset.talkroom = "1";
  }

  /* P2-S8 ② 승계 아카이브 — 결정적 판정(서버 무수정).
     후속 간선 old→new: new 가 더 최신이고 (1) new.goal/title 이 old job_id 를 언급하거나
     (2) 'N차'·'마무리 N차' 접미를 뗀 시리즈 접두가 같다(4자 이상).
     실패·반려류 회차에서 후속 간선을 따라가 done 회차에 닿으면 그 회차는 승계 완료. */
  var SUPERSEDABLE = ["needs_human", "failed", "rejected", "stalled", "timeout", "expired", "unverified"];
  function seriesKey(title) {
    var t = oneLine(title).toLowerCase(), prev;
    do {
      prev = t;
      t = t.replace(/[\s·\-—:(\[]*(마무리|재시도|이어달리기|재개)?\s*\d+\s*(차|회차)\s*[)\]]?\s*$/, "")
        .replace(/[\s·\-—:(\[]*(마무리|재시도|이어달리기|재개)\s*[)\]]?\s*$/, "").trim();
    } while (t !== prev);
    return t.length >= 4 ? t : "";
  }
  function supersededMap(jobs) {
    /* 서버는 최신순으로 준다 → 뒤집어 오래된 순. created_at 이 있으면 그걸로 안정 정렬 */
    var rows = arr(jobs).map(function (j, i) { return { j: j, i: i, at: stamp(j.created_at) || 0 }; })
      .sort(function (a, b) { return (a.at && b.at && a.at !== b.at) ? a.at - b.at : b.i - a.i; })
      .map(function (r) { return r.j; });
    var keys = rows.map(function (j) { return seriesKey(j.title); });
    var refs = rows.map(function (j) { return (String(j.goal || "") + " " + String(j.title || "")).match(/job_[0-9a-f]{12}/g) || []; });
    var memo = {}, out = {};
    function doneHeir(k) {
      if (k in memo) return memo[k];
      memo[k] = null;
      for (var n = k + 1; n < rows.length; n++) {
        if (!(refs[n].indexOf(rows[k].job_id) >= 0 || (keys[k] && keys[k] === keys[n]))) continue;
        var heir = rows[n].status === "done" ? rows[n].job_id : doneHeir(n);
        if (heir) { memo[k] = heir; break; }
      }
      return memo[k];
    }
    rows.forEach(function (j, k) {
      if (SUPERSEDABLE.indexOf(j.status) < 0) return;
      var heir = doneHeir(k);
      if (heir) out[j.job_id] = heir;
    });
    return out;
  }
  function isSuperseded(jobId) { return !!(S.superseded && S.superseded[jobId]); }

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
    renderDagMap();
    renderTree();
    renderStage();
    renderFeed();
    renderApproval();
    renderTalk(false);
    recordPrevStates();
  }

  function recordPrevStates() {
    var nextS = {}, nextA = {};
    (S.tasks || []).forEach(function (t) {
      nextS[t.task_id] = t.status;
      nextA[t.task_id] = t.agent;
    });
    S.prevTaskState = nextS;
    S.prevTaskAgent = nextA;
    S.prevJobStatus = S.job ? S.job.status : null;
  }

  function renderConn(st, text) {
    ["#f1Conn", "#f1ConnSheet"].forEach(function (sel) {
      var box = $(sel, ROOT);
      if (box) box.dataset.st = st;
    });
    put($("#f1ConnTxt", ROOT), text || "—");
    put($("#f1ConnTxtSheet", ROOT), text || "—");
  }

  function renderF1() {
    var primary = primaryAgent();
    var cur = S.tasks.filter(function (t) { return t.agent === primary && t.status === "running"; })[0] ||
      S.tasks.filter(function (t) { return t.agent === primary; })[0];
    var chefBtn = $("#f1Chef", ROOT);
    if (chefBtn) chefBtn.dataset.agent = primary;
    put($("#f1ChefName", ROOT), ASHORT[primary] || primary);
    put($("#f1ChefModel", ROOT), (cur && cur.model) || modelOf(primary));

    var st = S.job ? S.job.status : "idle";
    var stLabel = st === "done" && S.unreviewed ? "완료 · 미검수" : label(STATE_LABEL, st);
    if (S.job && isSuperseded(S.job.job_id)) setChip($("#f1Status", ROOT), "done", "승계 완료");
    else setChip($("#f1Status", ROOT), st, stLabel);

    var backups = AGENTS.filter(function (a) { return a !== primary; });
    var resTxt = "예비 " + backups.map(function (a) { return ASHORT[a]; }).join(" → ");
    put($("#f1Reserve", ROOT), resTxt);
    put($("#f1ReserveSheet", ROOT), resTxt);

    var last = S.events[S.events.length - 1];
    var at = last ? stamp(last.at) : (S.job ? stamp(S.job.created_at) : null);
    /* stopped 는 실패가 아니다 — failed 상태이거나 실제 무응답(>=120s)일 때만 경고 표시 */
    var failed = S.job && FAILED_STATES.indexOf(S.job.status) >= 0;
    var sec = age(at);
    var stale = S.job && ACTIVE_STATES.indexOf(S.job.status) >= 0 && sec != null && sec >= 120;
    var lifeSt = S.job ? (stale || failed ? "bad" : (PAUSED_STATES.indexOf(S.job.status) >= 0 ? "wait" : "on")) : "wait";
    var lifeTxt = sec == null ? "대기" : (ago(sec) + (stale ? " 무응답" : " 활동"));
    ["#f1Life", "#f1LifeSheet"].forEach(function (sel) {
      var el = $(sel, ROOT);
      if (el) el.dataset.st = lifeSt;
    });
    put($("#f1LifeTxt", ROOT), lifeTxt);
    put($("#f1LifeTxtSheet", ROOT), lifeTxt);
    if (chefBtn) chefBtn.dataset.stale = String(!!stale || !!failed);

    var pending = S.approvals.filter(function (a) { return a.status === "pending"; }).length;
    var queueLen = S.queue ? S.queue.length : (S.health.queue || 0);
    var queuePos = (S.queue && S.queue.queue_position) || (S.job && S.job.queue_position) || 0;
    var execRun = 0, execWait = 0;
    liveExecJobs().forEach(function (j) { if (j.status === "running") execRun++; else if (j.status === "queued") execWait++; });
    var queueTotal = queueLen + execWait;
    var qTxt = join(execRun ? "단건 실행 " + execRun + "건" : "",
      queuePos > 0 ? ("대기 " + queuePos + "번째") : (queueTotal ? ("대기열 " + queueTotal + "건") : "대기열 없음"));
    put($("#f1Queue", ROOT), qTxt);
    put($("#f1QueueSheet", ROOT), qTxt);
    put($("#f1Appr", ROOT), pending ? ("승인 " + pending + "건") : "승인 없음");
    var apprBtn = $("#f1Appr", ROOT);
    if (apprBtn) apprBtn.dataset.hot = pending ? "1" : "0";

    var sel = $("#ckJobSel", ROOT);
    if (sel) {
      /* 승계 완료 회차는 선택기에서 뺀다 (지금 보고 있는 회차만 예외로 남김 · 톡방 접힘 행에서 다시 열 수 있다) */
      var pickable = S.jobs.filter(function (j) { return !isSuperseded(j.job_id) || j.job_id === S.jobId; });
      var sig = pickable.map(function (j) { return j.job_id + ":" + j.status + ":" + j.title; }).join("|");
      if (sel.dataset.sig !== sig) {
        sel.dataset.sig = sig;
        sel.innerHTML = pickable.length
          ? pickable.map(function (j) {
            return '<option value="' + esc(j.job_id) + '">' + esc(clip(j.title, 36) || j.job_id) +
              (isSuperseded(j.job_id) ? " (승계 완료)" : "") + "</option>";
          }).join("")
          : '<option value="">작업 없음</option>';
      }
      if (S.jobId) sel.value = S.jobId;
      sel.hidden = pickable.length < 2;
      sel.style.display = pickable.length < 2 ? "none" : "";
      sel.disabled = !pickable.length;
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
    var jobTone = toneOf(state);
    var isFailed = FAILED_STATES.indexOf(state) >= 0;
    var isPausedStop = PAUSED_STATES.indexOf(state) >= 0;

    $$("#ckSteps li", ROOT).forEach(function (li) {
      var i = Number(li.dataset.step);
      var selected = i === step && state !== "done";
      if (i < step || state === "done") {
        li.dataset.state = "done";
        li.dataset.tone = "done";
      } else if (selected) {
        li.dataset.state = isFailed ? "failed" : (isPausedStop ? "paused_stop" : "active");
        li.dataset.tone = jobTone;
      } else {
        li.dataset.state = "idle";
        li.dataset.tone = "idle";
      }
      if (selected) li.setAttribute("aria-current", "step"); else li.removeAttribute("aria-current");
      put($("small", li), job ? labels[i - 1] : "—");
    });

    /* 진행 바 scaleX 전용 (추정 % 표기 금지 · 완료 3/7 병기 유지) */
    var fill = $("#ckProgFill", ROOT);
    if (fill) {
      var ratio = !job ? 0 : (state === "done" ? 1 : (count > 0 ? Math.max((step - 1) / 4, complete / count) : step / 4));
      fill.style.transform = "scaleX(" + Math.max(0, Math.min(1, ratio)).toFixed(3) + ")";
    }

    put($("#ckDagN", ROOT), count);
    ["#tabDagN", "#tabDagNT"].forEach(function (sel) {
      var em = $(sel, ROOT);
      if (!em) return;
      em.hidden = count <= 0;
      put(em, count > 99 ? "99" : String(count));
    });
  }

  function renderJobLine() {
    var job = S.job;
    put($("#ckJobTitle", ROOT), (job && job.title) || "작업을 기다리는 중");
    var chip = $("#ckJobStatus", ROOT);
    var st = job ? job.status : "idle";
    var txt = st === "done" && S.unreviewed ? "완료 · 미검수" : label(STATE_LABEL, st);
    setChip(chip, st, txt);

    if (S.hasSyncedOnce && S.prevJobStatus && S.prevJobStatus !== st) {
      var t = toneOf(st);
      if (t === "done") { triggerOneShot(chip, "ck-anim-done", 260); burstDone(chip); }
      else if (t === "failed") triggerOneShot(chip, "ck-anim-shake", 300);
      else if (t === "reviewing") triggerOneShot(chip, "ck-anim-review", 240);
    }

    var live = $("#ckLive", ROOT);
    if (live) {
      live.dataset.state = S.fails ? "off" : (S.health && S.health.enabled ? "poll" : "off");
      put(live, S.fails ? "연결 끊김" : S.health && S.health.enabled ? "폴링 연결" : "셰프 꺼짐");
    }
    tickDuration();
  }

  function tickDuration() {
    var job = S.job;
    var el = $("#ckElapsed", ROOT);
    if (!el) return;
    if (!job) { put(el, "00:00"); return; }
    var started = stamp(job.created_at);
    var running = ACTIVE_STATES.indexOf(job.status) >= 0;
    var ended = running ? null : stamp(job.status === "done" ? job.updated_at || job.created_at : job.created_at);
    var sec = started ? ((ended || serverNow()) - started) / 1000 : null;
    put(el, duration(sec));
  }

  function renderDag() {
    var tasks = S.tasks || [];
    var sig = tasks.map(function (t) {
      return [t.task_id, t.status, t.agent, t.title, arr(t.depends_on).length, arr(t.write_scope).length,
        t.model, arr(t.observed_models).join(","), t.timeout_s, t.max_attempts].join("~");
    }).join("|");
    var box = $("#ckDag", ROOT);
    if (box.dataset.sig !== sig) {
      var existed = {};
      $$(".ord", box).forEach(function (li) { existed[li.dataset.task] = 1; });
      box.dataset.sig = sig;
      box.innerHTML = tasks.map(function (t, idx) {
        var deps = arr(t.depends_on), scope = arr(t.write_scope), criteria = arr(t.done_criteria);
        var seen = arr(t.observed_models);
        var seenText = seen.length ? " · 관측 " + seen.join(" · ") : "";
        var limits = join(t.timeout_s > 0 && "제한 " + (t.timeout_s % 60 ? t.timeout_s + "초" : t.timeout_s / 60 + "분"),
          t.max_attempts > 0 && "최대 " + t.max_attempts + "회");
        var tone = toneOf(t.status);
        var isNew = S.hasSyncedOnce && !existed[t.task_id];
        var enterCls = isNew && canAnimateSubtle() ? " ck-enter" : "";
        var staggerStyle = isNew ? ' style="--ck-stagger:' + Math.min(idx, 8) * 40 + 'ms"' : "";
        return '<li class="ord' + enterCls + '" data-status="' + esc(t.status) + '" data-tone="' + tone + '" data-task="' + esc(t.task_id) + '"' + staggerStyle + '>' +
          '<button class="ord-open" type="button" aria-label="#' + esc(t.task_id) + " " + esc(t.title) + ' — 톡방에서 보기">' +
          "<i>#" + esc(t.task_id) + "</i><b>" + esc(t.title || "—") + "</b>" +
          chipHtml(t.status, taskLabel(t.status)) + "</button>" +
          '<p class="ord-meta">담당 ' + esc(ASHORT[t.agent] || t.agent || "미정") + " · " + esc(t.model || modelOf(t.agent)) + esc(seenText) + "</p>" +
          '<p class="ord-scope">' + esc(join(deps.length ? "← " + deps.join(", ") : "의존 없음", "쓰기 " + scope.length + "곳")) + "</p>" +
          "<details><summary>완료 기준</summary><p>" +
          esc((criteria.length ? criteria.join("\n") : "지정된 기준 없음") + (limits ? "\n" + limits : "")) + "</p></details></li>";
      }).join("");
      $$(".ord-open", box).forEach(function (btn) {
        btn.addEventListener("click", onOrdOpen);
      });
      if (S.hasSyncedOnce) {
        tasks.forEach(function (t) {
          var prev = S.prevTaskState[t.task_id];
          if (!prev || prev === t.status) return;
          var li = $('.ord[data-task="' + CSS.escape(String(t.task_id)) + '"]', box);
          if (!li) return;
          var nt = toneOf(t.status);
          if (nt === "failed") triggerOneShot(li, "ck-anim-shake", 300);
          else if (nt === "reviewing") triggerOneShot(li, "ck-anim-review", 240);
          else if (nt === "done") triggerOneShot(li, "ck-anim-done", 260);
        });
      }
    }
    $("#ckDagEmpty", ROOT).hidden = tasks.length > 0;
  }

  /* §5-4 파트 분배표 — depends_on 위상정렬 계층(열 = 깊이), 12개 초과는 '외 N' */
  var DAG_MAX = 12;
  function dagLevels(tasks) {
    var byId = {}, lv = {};
    tasks.forEach(function (t) { byId[t.task_id] = t; });
    function depth(id, seen) {
      if (lv[id] != null) return lv[id];
      if (seen[id] || !byId[id]) return 0; /* 순환·모르는 의존은 0층으로 */
      seen[id] = 1;
      var d = 0;
      arr(byId[id].depends_on).forEach(function (dep) { if (byId[dep]) d = Math.max(d, depth(dep, seen) + 1); });
      return (lv[id] = d);
    }
    tasks.forEach(function (t) { depth(t.task_id, {}); });
    return lv;
  }
  function renderDagMap() {
    var map = $("#ckDagMap", ROOT);
    if (!map) return;
    var tasks = S.tasks || [];
    map.hidden = !tasks.length;
    var sig = tasks.map(function (t) { return [t.task_id, t.status, t.title, arr(t.depends_on).join(",")].join("~"); }).join("|");
    if (map.dataset.sig === sig) return;
    map.dataset.sig = sig;
    var lv = dagLevels(tasks), stOf = {};
    tasks.forEach(function (t) { stOf[t.task_id] = t.status; });
    var ordered = tasks.slice().sort(function (a, b) { return lv[a.task_id] - lv[b.task_id]; });
    var shown = ordered.slice(0, DAG_MAX), layers = [];
    shown.forEach(function (t) { (layers[lv[t.task_id]] = layers[lv[t.task_id]] || []).push(t); });
    map.innerHTML = '<svg class="dag-edges" aria-hidden="true"></svg>' + layers.filter(Boolean).map(function (col) {
      return '<div class="dag-layer">' + col.map(function (t) {
        var deps = arr(t.depends_on).filter(function (d) { return d in stOf; });
        return '<div class="dag-node" data-task="' + esc(t.task_id) + '" data-tone="' + toneOf(t.status) +
          '" data-deps="' + esc(deps.join(" ")) + '" title="' + esc(taskLabel(t.status)) + '">' +
          "<i>#" + esc(t.task_id) + " · " + esc(taskLabel(t.status)) + "</i><b>" + esc(t.title || "—") + "</b></div>";
      }).join("") + "</div>";
    }).join("") + (ordered.length > DAG_MAX ? '<div class="dag-more">외 ' + (ordered.length - DAG_MAX) + "</div>" : "");
    S.dagBlocked = {};
    tasks.forEach(function (t) {
      arr(t.depends_on).forEach(function (d) { if (d in stOf && stOf[d] !== "done") S.dagBlocked[d + ">" + t.task_id] = 1; });
    });
    drawDagEdges();
  }
  /* 간선 1.5px (선행이 아직 done 이 아니면 점선) — 보이는 동안만 좌표를 잰다 */
  function drawDagEdges() {
    var map = ROOT && $("#ckDagMap", ROOT);
    var svg = map && $(".dag-edges", map);
    if (!svg || !map.offsetWidth) return;
    var base = map.getBoundingClientRect(), paths = "";
    svg.setAttribute("width", map.scrollWidth);
    svg.setAttribute("height", map.scrollHeight);
    $$(".dag-node", map).forEach(function (node) {
      var b = node.getBoundingClientRect();
      String(node.dataset.deps || "").split(" ").filter(Boolean).forEach(function (dep) {
        var from = $('.dag-node[data-task="' + CSS.escape(dep) + '"]', map);
        if (!from) return;
        var a = from.getBoundingClientRect();
        var x1 = a.right - base.left + map.scrollLeft, y1 = a.top + a.height / 2 - base.top + map.scrollTop;
        var x2 = b.left - base.left + map.scrollLeft, y2 = b.top + b.height / 2 - base.top + map.scrollTop;
        var mx = (x1 + x2) / 2;
        paths += '<path d="M' + x1 + " " + y1 + " C" + mx + " " + y1 + " " + mx + " " + y2 + " " + x2 + " " + y2 + '"' +
          (S.dagBlocked[dep + ">" + node.dataset.task] ? ' class="blocked"' : "") + "/>";
      });
    });
    svg.innerHTML = paths;
  }

  /* §5-4 직원 트리 — 대장(모델 등급 칩) 아래 맡은 파트, 3개 초과는 '+N' */
  var TREE_MAX = 3;
  function modelTier(model) {
    var m = String(model || "").toLowerCase();
    if (/haiku|flash|[-_ ]mini|lite/.test(m)) return "경량";
    if (/sonnet|sol\b|pro\b/.test(m)) return "표준";
    return m && m !== "모델 미제공" ? "최상위" : "미제공";
  }
  function renderTree() {
    var box = $("#ckTree", ROOT);
    if (!box) return;
    var tasks = (S.tasks || []).filter(function (t) { return t.agent; });
    box.hidden = !tasks.length;
    var sig = tasks.map(function (t) {
      return [t.task_id, t.agent, t.model, arr(t.observed_models).join(","), t.status, t.title].join("~");
    }).join("|");
    if (box.dataset.sig === sig) return;
    box.dataset.sig = sig;
    var groups = {}, order = [];
    tasks.forEach(function (t) {
      if (!groups[t.agent]) { groups[t.agent] = []; order.push(t.agent); }
      groups[t.agent].push(t);
    });
    box.innerHTML = order.map(function (a) {
      var rows = groups[a], model = rows[0].model || modelOf(a);
      var obs = [], obsSeen = {};
      rows.forEach(function (t) {
        arr(t.observed_models).forEach(function (m) {
          if (m && !obsSeen[m]) { obsSeen[m] = 1; obs.push(m); }
        });
      });
      var modelLabel = model + (obs.length ? " · 관측 " + obs.join(" · ") : "");
      return '<li data-agent="' + esc(a) + '"><div class="tr-row"><span class="tr-dot" aria-hidden="true"></span><b>' +
        esc(ASHORT[a] || a) + '</b><small>' + esc(modelLabel) + '</small><span class="ck-chip mono">' + modelTier(model) + "</span></div><ul>" +
        rows.slice(0, TREE_MAX).map(function (t) {
          return '<li><div class="tr-row" data-tone="' + toneOf(t.status) + '"><i>#' + esc(t.task_id) + "</i><span>" +
            esc(t.title || "—") + "</span><small>" + esc(taskLabel(t.status)) + "</small></div></li>";
        }).join("") +
        (rows.length > TREE_MAX ? '<li><div class="tr-row tr-more">+' + (rows.length - TREE_MAX) + "</div></li>" : "") +
        "</ul></li>";
    }).join("");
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
    var pod = $("#ckChef", ROOT);
    if (pod) pod.dataset.agent = primary;
    put($("#ckChefName", ROOT), ASHORT[primary] || primary);
    put($("#ckChefAv", ROOT), (ASHORT[primary] || primary).slice(0, 1));
    put($("#ckChefModel", ROOT), modelOf(primary));

    var backs = AGENTS.filter(function (a) { return a !== primary; });
    var handoff = S.events.filter(function (e) { return e.type === "task.handed_off"; }).slice(-1)[0];
    var activeAgent = (handoff && handoff.payload && handoff.payload.agent) || primary;
    var res = $("#ckReserve", ROOT);
    if (res.dataset.sig !== backs.join(",")) {
      res.dataset.sig = backs.join(",");
      res.innerHTML = backs.map(function () { return "<span></span>"; }).join("");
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
        return '<article class="stn" data-agent="' + a + '" data-state="idle" data-tone="idle">' +
          "<header><b>" + esc(ANAME[a]) + "</b>" + chipHtml("idle", "대기") + "</header>" +
          '<p class="stn-model"></p><p class="stn-task"></p><p class="stn-meta"></p>' +
          '<ul class="stn-crew"></ul><span class="stn-plate" hidden aria-label="완료">' + TONE_SVG.done + "</span></article>";
      }).join("");
    }
    var lastByTask = {};
    S.events.forEach(function (e) { if (e.task_id) lastByTask[e.task_id] = e; });

    var exMap = liveExecForAgent();
    AGENTS.forEach(function (a) {
      var card = $('.stn[data-agent="' + a + '"]', grid);
      var aRows = S.tasks.filter(function (t) { return t.agent === a; });
      var current = aRows.filter(function (t) { return t.status === "running"; })[0] ||
        aRows.filter(function (t) { return FAILED_STATES.indexOf(t.status) >= 0; })[0] ||
        aRows.filter(function (t) { return t.status === "reviewing"; })[0] ||
        aRows.filter(function (t) { return t.status === "pending" || t.status === "assigned"; })[0] ||
        aRows[aRows.length - 1];
      var state = current ? current.status : "idle";
      var exec = exMap[a];
      if (exec && !(current && current.status === "running")) {
        var runningEx = exec.status === "running";
        var callerName = (exec.caller && exec.caller.name) || "외부";
        var chipE = $(".ck-chip", card);
        var modelE = $(".stn-model", card), taskE = $(".stn-task", card), metaE = $(".stn-meta", card);
        var plateE = $(".stn-plate", card), crewE = $(".stn-crew", card);
        card.dataset.state = runningEx ? "running" : "queued";
        card.dataset.tone = runningEx ? "running" : "idle";
        card.dataset.exec = runningEx ? "running" : "queued";
        setChip(chipE, runningEx ? "running" : "queued",
          (runningEx ? "단건 조리 중 · " : "○ 단건 대기 · ") + callerName);
        modelE.hidden = true; put(modelE, "");
        taskE.hidden = false; put(taskE, execSummary(exec.topic, 120) || "단건 지시");
        var exOld = liveExecStale();
        metaE.hidden = false; put(metaE, execMetaMini(exec, exOld)); metaE.dataset.stale = String(exOld);
        plateE.hidden = true; crewE.hidden = true;
        return;
      }
      if (card.dataset.exec) delete card.dataset.exec;
      var crewFix = $(".stn-crew", card);
      if (crewFix) crewFix.hidden = false;
      var tone = toneOf(state);
      var prevState = card.dataset.state;
      card.dataset.state = state;
      card.dataset.tone = tone;
      var chip = $(".ck-chip", card);
      setChip(chip, state, taskLabel(state));

      if (S.hasSyncedOnce && current) {
        var wasStatus = S.prevTaskState[current.task_id];
        var wasAgent = S.prevTaskAgent[current.task_id];
        if ((state === "running" || state === "assigned") && (wasStatus !== state || wasAgent !== a)) {
          var ord = $('.ord[data-task="' + CSS.escape(String(current.task_id)) + '"]', ROOT);
          if (ord) flyAssign(ord, card, "#" + current.task_id + " " + (current.title || ""));
          triggerOneShot(card, "ck-anim-move", 220);
        }
        if (tone === "done" && wasStatus && toneOf(wasStatus) !== "done") {
          triggerOneShot(card, "ck-anim-done", 260);
          burstDone($(".stn-plate", card) || chip);
        } else if (tone === "failed" && wasStatus && toneOf(wasStatus) !== "failed") {
          triggerOneShot(card, "ck-anim-shake", 300);
        } else if (tone === "reviewing" && prevState !== "reviewing") {
          triggerOneShot(card, "ck-anim-review", 240);
        }
      }

      var model = $(".stn-model", card), task = $(".stn-task", card), meta = $(".stn-meta", card);
      var plate = $(".stn-plate", card);
      model.hidden = task.hidden = meta.hidden = !current;
      var seen = arr(current && current.observed_models);
      put(model, current ? ((current.model || modelOf(a)) + (seen.length ? " · 관측 " + seen.join(" · ") : "")) : "");
      put(task, current ? (current.title || current.task_id) : "");
      plate.hidden = tone !== "done";

      var crew = $(".stn-crew", card);
      var workers = aRows.filter(function (t) {
        return ["running", "assigned", "pending", "reviewing", "failed", "rejected", "done", "stopped"].indexOf(t.status) >= 0;
      }).slice(-3);
      var crewSig = workers.map(function (t) {
        return [t.task_id, t.status, t.model, arr(t.observed_models).join(","), t.title].join("~");
      }).join("|");
      if (crew.dataset.sig !== crewSig) {
        crew.dataset.sig = crewSig;
        crew.innerHTML = workers.map(function (t) {
          var tSeen = arr(t.observed_models);
          var seenPart = tSeen.length ? " · 관측 " + clip(tSeen.join(" · "), 28) : "";
          return '<li data-state="' + esc(t.status) + '" data-tone="' + toneOf(t.status) + '">' +
            esc(clip(t.model || "모델 미제공", 16)) + esc(seenPart) + " · " +
            esc(clip(t.title, 18)) + " · " + esc(taskLabel(t.status)) + "</li>";
        }).join("");
      }
      if (!current) { put(meta, ""); return; }
      var started = stamp(current.started_at) || (lastByTask[current.task_id] && stamp(lastByTask[current.task_id].at));
      var activity = stamp(current.last_activity_at) || (lastByTask[current.task_id] && stamp(lastByTask[current.task_id].at));
      var running = current.status === "running";
      var elapsed = current.elapsed;
      if (typeof elapsed === "string" && elapsed.indexOf(":") >= 0) { /* 서버 표기 유지 */ }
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
    if (S.job && S.job.status === "needs_human") {
      notes.push(isSuperseded(S.job.job_id) ? "승계 완료 — 후속 회차 " + S.superseded[S.job.job_id] + " 가 마감" : "사람 확인 필요");
    }
    if (S.job && S.job.status === "stalled") notes.push("정체 확인");
    if (S.tasks.some(function (t) { return t.status === "stalled"; })) notes.push("정체 과제 있음");
    if (handoff) notes.push("승계 · " + (ASHORT[handoff.payload && handoff.payload.agent] || "담당 교체"));
    if (S.job && S.job.status === "failed") notes.push("작업 실패");
    if (S.tasks.some(function (t) { return t.reason === "quota"; })) notes.push("모델 한도");
    warn.textContent = notes.join(" · ");
    warn.hidden = !notes.length;
  }

  /* P3-S12: 피드 행 talk id — 톡방 events 채널과 같은 normalize("chef") 결과(chef:<event_id>) */
  function talkIdOf(eventId) {
    try { return window.OfficeTalk.normalize("chef", { event_id: eventId }, { ingestedAt: Date.now() }).id; }
    catch (e) { return eventId ? "chef:" + eventId : ""; }
  }

  function renderFeed() {
    var list = $("#ckFeedList", ROOT);
    /* §5-4: task.progress 는 태스크별 최신 1건만 남긴다(치환) */
    var lastProg = {};
    S.events.forEach(function (e) { if (e.type === "task.progress") lastProg[e.task_id || ""] = e.event_id; });
    var rows = S.events.filter(function (e) {
      return e.type !== "chat.read" && (e.type !== "task.progress" || lastProg[e.task_id || ""] === e.event_id);
    });
    var agentOfTask = {};
    (S.tasks || []).forEach(function (t) { agentOfTask[t.task_id] = t.agent; });
    var grouped = [];
    rows.forEach(function (e) {
      var p = e.payload || {};
      var who = e.type === "task.handed_off" && p.previous_agent
        ? (ASHORT[p.previous_agent] || p.previous_agent) + " → " + (ASHORT[p.agent] || p.agent || "?")
        : (p.agent ? (ASHORT[p.agent] || p.agent) : "");
      var reason = p.reason ? label(REASON, p.reason, "") : "";
      var detail = p.message || p.summary || p.caption || p.observed_model || "";
      var text = join(who, e.task_id ? "#" + e.task_id : "", label(CAPTION, e.type, e.type), clip(detail, 70), reason);
      var at = stamp(e.at);
      var prev = grouped[grouped.length - 1];
      if (prev && prev.text === text && at && prev.at && at >= prev.at && at - prev.at <= 3000) {
        prev.count++; prev.at = at;
      } else {
        grouped.push({ id: e.event_id, type: e.type, tone: eventTone(e.type), text: text, at: at, count: 1,
          agent: p.agent || agentOfTask[e.task_id] || "" });
      }
    });
    var feed = grouped.slice(-5); /* 최근 5건 */
    var sig = feed.map(function (g) { return g.id + ":" + g.count; }).join("|");
    if (list.dataset.sig !== sig) {
      list.dataset.sig = sig;
      list.innerHTML = feed.map(function (g) {
        var known = AGENTS.indexOf(g.agent) >= 0;
        var sep = g.type === "task.handed_off" ? "승계" : (/rejected$/.test(g.type) ? "반려" : "");
        return (sep ? '<li class="feed-sep" role="separator"><span>' + sep + "</span></li>" : "") +
          '<li data-talk-id="' + esc(talkIdOf(g.id)) + '" data-type="' + esc(g.type) + '" data-tone="' + g.tone + '"' + (known ? ' data-agent="' + g.agent + '"' : "") + ">" +
          (known ? '<img class="feed-av" src="av-' + g.agent + '.jpg" alt="" width="28" height="28" loading="lazy">'
            : '<span class="feed-av" aria-hidden="true">시</span>') +
          "<time>" + esc(clock(g.at, true)) + "</time><span>" +
          esc(g.text) + (g.count > 1 ? " ×" + g.count : "") + "</span></li>";
      }).join("");
      if (feed.length) list.scrollTop = list.scrollHeight;
    }
    $("#ckFeedEmpty", ROOT).hidden = feed.length > 0;
    put($("#ckFeedNote", ROOT), S.jobId ? "최근 " + feed.length + "건 / 전체 " + grouped.length + "건" : "실제 이벤트만");
  }

  function renderApproval() {
    var bar = $("#apBar", ROOT);
    var banner = $("#apBanner", ROOT);
    var pending = S.approvals.filter(function (a) { return a.status === "pending"; });
    var target = null;
    if (S.job && S.job.approval_id) {
      target = pending.filter(function (a) { return a.approval_id === S.job.approval_id; })[0] || null;
    }
    if (!target) target = pending[0] || null;

    /* 1. 상단 sticky 승인요청 배너: 승인 대기가 있으면 어느 탭에서나 표시 */
    if (banner) {
      banner.hidden = !target;
      if (target) {
        var bKind = label(KIND_LABEL, target.kind, "작업");
        put($("#apBannerTitle", ROOT), "승인 대기 " + pending.length + "건");
        put($("#apBannerSub", ROOT), join(bKind, clip(target.summary || "", 42)));
      }
    }

    if (!target) {
      bar.hidden = true;
      if (ROOT) ROOT.dataset.hasAppr = "0";
      if (S.ap.id) S.ap = { id: null, busy: false, closed: false, key: null, lastAction: null, msg: "", error: false, open: false, forceBar: false };
      return;
    }

    if (S.ap.id !== target.approval_id) {
      S.ap = { id: target.approval_id, busy: false, closed: false, key: null, lastAction: null, msg: "", error: false, open: false, forceBar: false };
    }
    S.ap.req = target;

    var showBar = viewportBand() !== "mobile" || S.tab === "stage" || S.ap.forceBar;
    bar.hidden = !showBar;
    if (ROOT) ROOT.dataset.hasAppr = showBar ? "1" : "0";

    var kind = label(KIND_LABEL, target.kind, "작업");
    var action = target.payload && target.payload.action_type;
    put($("#apTitle", ROOT), join(kind + " 승인 요청", action || ""));
    var riskStatus = target.risk === "high" || target.risk === "critical" ? "needs_human" : "pending";
    setChip($("#apRisk", ROOT), riskStatus, "위험도 " + label(RISK_LABEL, target.risk, "미제공"));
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
    var retryBtn = $("#apRetry", ROOT);
    if (retryBtn) {
      retryBtn.hidden = !(S.ap.error && S.ap.lastAction && !S.ap.closed);
      retryBtn.disabled = !!S.ap.busy;
    }
  }

  function decide(action) {
    var d = S.ap;
    if (document.hidden || !d || !d.id || !S.jobId || d.busy || d.closed) return;
    d.busy = true; d.error = false; d.msg = ""; d.lastAction = action;
    renderApproval();
    if (!d.key) d.key = uuid();
    api(action, { method: "POST", body: { job_id: S.jobId, approval_id: d.id, idempotency_key: d.key } })
      .then(function (out) {
        var ap = out.approval || {};
        var channel = { pc: "PC", phone: "폰", auto: "자동" }[ap.channel] || "폰";
        d.closed = true;
        d.msg = join(label(STATE_LABEL, ap.status || (action === "approve" ? "granted" : "rejected")), channel + "에서 결정");
        if (S.ap === d && S.mode === "chef") {
          toast(d.msg);
          if (action === "approve") burstDone($("#apOk", ROOT));
          else triggerOneShot($("#apBar", ROOT), "ck-anim-shake", 300);
        }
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
          if (S.ap === d && S.mode === "chef") triggerOneShot($("#apBar", ROOT), "ck-anim-shake", 300);
        }
      })
      .finally(function () {
        d.busy = false;
        if (S.ap === d) renderApproval();
        if (S.mode === "chef" && !document.hidden) sync("refresh");
      });
  }

  /* ---------------------------------------------------------------- 톡방 */
  function jobOf(jobId) {
    return S.jobs.filter(function (j) { return j.job_id === jobId; })[0] || (S.job && S.job.job_id === jobId ? S.job : null);
  }

  function renderTalk(force) {
    var box = $("#tpThreads", ROOT);
    var thread = $("#tpThread", ROOT);
    var back = $("#tpBack", ROOT);
    var empty = $("#tpEmpty", ROOT);
    var status = $("#tpStatus", ROOT);
    var composer = $(".tp-wrap", ROOT);
    /* 승계 완료 회차는 헤더 'N개'·안 읽음 합계에서 빼고 접힘 행 1줄로 묶는다 */
    var live = S.threads.filter(function (t) { return !isSuperseded(t.job_id); });
    var gone = S.threads.filter(function (t) { return isSuperseded(t.job_id); });
    var unreadTotal = live.reduce(function (n, t) { return n + (Number(t.unread) || 0); }, 0);
    var badge = $("#tabTalkN", ROOT);
    if (badge) {
      badge.hidden = unreadTotal <= 0;
      put(badge, unreadTotal > 99 ? "99" : String(unreadTotal));
    }
    if (S.trMounted) return; /* 통합 톡방이 패널을 맡는다 — 기존 목록·타임라인은 그리지 않는다 */
    if (!S.talk.open) {
      box.hidden = false;
      thread.hidden = true;
      back.hidden = true;
      composer.hidden = !S.jobs.length;
      empty.hidden = S.threads.length > 0;
      put($("#tpTitle", ROOT), "AI 톡방");
      setChip(status, live.length ? "running" : "idle", live.length ? live.length + "개" : "비어 있음");
      var sig = S.threads.map(function (t) { return [t.job_id, t.unread, t.text, t.status, S.superseded[t.job_id] || ""].join(":"); }).join("|");
      if (force || sig !== S.threadsSig) {
        S.threadsSig = sig;
        var card = function (t) {
          var job = jobOf(t.job_id);
          var title = clip((job && job.title) || t.text || t.job_id, 60);
          var jst = (job && job.status) || t.status || "idle";
          var old = isSuperseded(t.job_id);
          return '<button class="tp-card" type="button" data-job="' + esc(t.job_id) + '"' +
            (t.job_id === S.jobId ? ' aria-current="true"' : "") + ">" +
            '<span class="tp-meta"><strong>' + esc(title) + "</strong>" +
            (old ? chipHtml("done", "승계 완료") : chipHtml(jst)) +
            "<time>" + esc(clock(stamp(t.at))) + "</time></span>" +
            '<span class="tp-preview">' + esc(old ? "후속 회차 " + S.superseded[t.job_id] + " 가 완료로 마감했습니다." : (oneLine(t.text) || "첫 대화를 기다립니다.")) + "</span>" +
            (!old && t.unread > 0 ? '<span class="tp-unread" aria-label="안 읽은 메시지 ' + t.unread + '개">' + t.unread + "</span>" : "") +
            "</button>";
        };
        var wasOpen = !!(box.querySelector(".tp-arch") || {}).open;
        box.innerHTML = live.map(card).join("") + (gone.length
          ? '<details class="tp-arch"' + (wasOpen ? " open" : "") + '><summary>' + TONE_SVG.done +
            "<span>승계 완료 " + gone.length + "건</span><small>후속 회차가 마감 · 펼쳐 보기</small></summary>" +
            gone.map(card).join("") + "</details>"
          : "");
        $$(".tp-card", box).forEach(function (btn) {
          btn.addEventListener("click", function () { openThread(btn.dataset.job, null); });
        });
      }
      return;
    }
    box.hidden = true;
    thread.hidden = false;
    back.hidden = false;
    empty.hidden = true;
    composer.hidden = false;
    var job = jobOf(S.talk.id);
    put($("#tpTitle", ROOT), clip((job && job.title) || S.talk.id, 40));
    setChip(status, (job && job.status) || "idle");
    $("#tpTaskFilter", ROOT).hidden = !S.talk.task;
    if (S.talk.task) put($("#tpTaskFilter", ROOT), "#" + S.talk.task + " · 필터 해제");
    renderTimeline(!!force);
  }

  function renderTimeline(force) {
    var list = $("#tpTL", ROOT);
    var scroller = $(".tp-scroll", ROOT) || list;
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
    var sig = msgs.map(function (m) {
      return [m.event_id, m.status, m.kind, (m.media && m.media.sha256) || "", (m.text || "").length].join(":");
    }).join("|");
    if (!force && list.dataset.sig === sig) { markRead(); return; }
    list.dataset.sig = sig;
    var nearBottom = scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight < 80;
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
        chipHtml(m.status || "idle") +
        "<time>" + esc(clock(stamp(m.at))) + "</time></div>" +
        '<p class="tp-summary">' + esc(m.text || "—") + "</p>" + mediaHtml +
        "<details><summary>원문</summary><pre>" +
        esc(clip(JSON.stringify({ event_id: m.event_id, kind: m.kind, author: m.author, status: m.status, at: m.at, task_id: m.task_id }, null, 1), 1200)) +
        "</pre></details></li>";
    }).join("");
    $$("img[data-mkey]", list).forEach(function (img) {
      img.addEventListener("load", function () { if (nearBottom) scroller.scrollTop = scroller.scrollHeight; });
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
    if (nearBottom) scroller.scrollTop = scroller.scrollHeight;
    markRead();
  }

  /* ---------- 사진 ---------- */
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
    return FAILED_STATES.indexOf(m.status) >= 0 || m.status === "needs_human";
  }
  function markRead() {
    var id = S.talk.id, after = S.talk.after;
    if (!id || !after || S.talk.task || S.talk.kind || S.talk.errors || document.hidden) return;
    var key = "read:" + id;
    if (sstore(key) === after) return;
    sstore(key, after);
    api("talk/read", { method: "POST", body: { job_id: id, last_event_id: after } }).catch(function () { });
  }
  function abortTalk() {
    var prev = S.talk.ctrl;
    S.talk.reqId += 1;
    S.talk.ctrl = null;
    S.talk.inFlight = false;
    S.talk.inFlightId = 0;
    S.talk.inFlightFull = false;
    S.talk.inFlightParams = "";
    if (prev) { try { prev.abort(); } catch (e) { } }
  }
  function openThread(jobId, taskId) {
    if (!jobId) return;
    if (S.trMounted) { /* 통합 톡방이 있으면 작업만 바꿔 주고 기존 톡 폴링은 돌리지 않는다 */
      if (S.jobId !== jobId) {
        S.jobId = jobId; sstore("job", jobId);
        S.events = []; S.lastId = ""; S.tasks = []; S.approvals = []; S.queue = null;
        sync("refresh");
      }
      if (viewportBand() === "mobile") setTab("talk");
      else if (viewportBand() === "tablet") setDrawer(true);
      return;
    }
    abortTalk();
    var switched = S.jobId !== jobId;
    S.talk.open = true;
    S.talk.id = jobId;
    S.talk.task = taskId || null;
    S.talk.msgs = [];
    S.talk.after = "";
    S.talk.files = [];
    renderFiles();
    clearMedia();
    S.jobId = jobId;
    sstore("job", jobId);
    if (switched) { S.events = []; S.lastId = ""; S.tasks = []; S.approvals = []; S.queue = null; }
    if (viewportBand() === "mobile") setTab("talk");
    else if (viewportBand() === "tablet") setDrawer(true);
    $("#tpTL", ROOT).innerHTML = '<li class="tp-notice">불러오는 중…</li>';
    $("#tpTL", ROOT).dataset.sig = "";
    renderTalk(true);
    sync("refresh");
    syncTalk(true);
  }
  function closeThread() {
    abortTalk();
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
    if (S.trMounted) return;
    if (S.mode !== "chef" || document.hidden || !S.talk.open || !S.talk.id) return;
    var id = S.talk.id;
    var params = talkParams(full);
    if (!full && S.talk.lastOkId === id && S.talk.lastOkAt && (Date.now() - S.talk.lastOkAt) < 800) {
      return;
    }
    if (S.talk.inFlight) {
      if ((!full && (S.talk.inFlightFull || S.talk.inFlightParams === params)) ||
          (full && S.talk.inFlightFull && S.talk.inFlightParams === params)) {
        return;
      }
      abortTalk();
    }
    var reqId = ++S.talk.reqId;
    var ctrl = new AbortController();
    S.talk.ctrl = ctrl;
    S.talk.inFlight = true;
    S.talk.inFlightId = reqId;
    S.talk.inFlightFull = !!full;
    S.talk.inFlightParams = params;
    api("talk?" + params, { signal: ctrl.signal }).then(function (d) {
      if (reqId !== S.talk.reqId || S.talk.inFlightId !== reqId || S.mode !== "chef" || !S.talk.open || S.talk.id !== id) return;
      S.talk.inFlight = false;
      S.talk.inFlightId = 0;
      S.talk.inFlightFull = false;
      S.talk.inFlightParams = "";
      S.talk.ctrl = null;
      S.talk.lastOkAt = Date.now();
      S.talk.lastOkId = id;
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
      if (reqId !== S.talk.reqId || S.talk.inFlightId !== reqId || S.mode !== "chef" || !S.talk.open || S.talk.id !== id) return;
      S.talk.inFlight = false;
      S.talk.inFlightId = 0;
      S.talk.inFlightFull = false;
      S.talk.inFlightParams = "";
      S.talk.ctrl = null;
      if (e && e.code === "aborted") return;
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
      return '<button type="button" role="option" id="tp-opt-' + i + '" data-i="' + i + '">@' + esc(ASHORT[k]) + " · " + esc(ANAME[k]) + "</button>";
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
        /승인/.test(text) ? "승인(버튼으로만 확정)" : "지시";
    put($("#tpIntent", ROOT), "로컬 추정 · " + intent);
  }

  /* ---------- 첨부 ---------- */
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
            ctx.fillStyle = "white";
            ctx.fillRect(0, 0, w, h);
            ctx.drawImage(img, 0, 0, w, h);
            var data = c.toDataURL("image/jpeg", quality);
            if (data.length <= 140000 || tries >= 7) {
              done();
              c.width = c.height = 0;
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
  function isEditingProposalPrompt() {
    var card = $("#qpCard", ROOT);
    var ta = $("#qpPrompt", ROOT);
    if (!card || card.hidden || !ta) return false;
    if (S.qp.promptDirty) return true;
    var base = (S.qp.proposal && S.qp.proposal.prompt) || "";
    return ta.value !== base;
  }
  function isCurrentQpFlight(reqId, ticket, flightId) {
    if (!S.qp.busy) return false;
    if (reqId !== S.qp.reqId) return false;
    if (S.qp.settledReqId === reqId) return false;
    if (flightId != null && (!S.qp.inFlight || S.qp.inFlightId !== flightId)) return false;
    if (ticket !== undefined && S.qp.ticket !== ticket) return false;
    return true;
  }
  function qpStopTimers() {
    clearTimeout(S.qp.timer);
    S.qp.timer = null;
    clearTimeout(S.qp.pollTimer);
    S.qp.pollTimer = null;
    clearInterval(S.qp.tick);
    S.qp.tick = null;
  }
  function qpStartTick(reqId) {
    clearInterval(S.qp.tick);
    S.qp.tick = null;
    if (!S.qp.busy || reqId !== S.qp.reqId || S.qp.settledReqId === reqId || S.mode !== "chef" || document.hidden) return;
    put($("#qpSecN", ROOT), Math.max(0, Math.floor((Date.now() - S.qp.started) / 1000)) + "초");
    S.qp.tick = setInterval(function () {
      if (!S.qp.busy || reqId !== S.qp.reqId || S.qp.settledReqId === reqId || S.mode !== "chef" || document.hidden) {
        clearInterval(S.qp.tick);
        S.qp.tick = null;
        return;
      }
      put($("#qpSecN", ROOT), Math.max(0, Math.floor((Date.now() - S.qp.started) / 1000)) + "초");
    }, 1000);
  }
  function pauseQuickPlan() {
    if (!S.qp.busy) return;
    S.qp.paused = true;
    qpBusy(false);
    // 티켓을 발급하는 POST는 재전송하지 않는다. GET만 무효화한 뒤 취소한다.
    if (S.qp.ticket && S.qp.inFlight) {
      var prev = S.qp.ctrl;
      S.qp.inFlight = false;
      S.qp.inFlightId = 0;
      S.qp.ctrl = null;
      if (prev) prev.abort();
    }
  }
  function resumeQuickPlan() {
    if (S.mode !== "chef" || document.hidden || !S.qp.busy) return;
    if (S.qp.settledReqId === S.qp.reqId) return;
    if (isEditingProposalPrompt()) {
      S.qp.paused = true;
      qpStopTimers();
      return;
    }
    S.qp.paused = false;
    qpBusy(true);
    qpStartTick(S.qp.reqId);
    if (S.qp.ticket && !S.qp.inFlight && !S.qp.pollTimer) {
      fetchPlanOnce(S.qp.reqId);
    }
  }
  function qpReset() {
    qpStopTimers();
    var prevCtrl = S.qp.ctrl;
    S.qp.reqId += 1;
    S.qp.flightSeq += 1;
    S.qp.proposal = null; S.qp.proposalReqId = 0; S.qp.source = ""; S.qp.elapsed = null;
    S.qp.promptDirty = false; S.qp.promptDraft = "";
    S.qp.ctrl = null; S.qp.ticket = null; S.qp.started = 0; S.qp.tries = 0;
    S.qp.inFlight = false; S.qp.inFlightId = 0; S.qp.paused = false; S.qp.busy = false;
    var btn = $("#qpAsk", ROOT); if (btn) btn.disabled = false;
    var sec = $("#qpSec", ROOT); if (sec) sec.hidden = true;
    if (prevCtrl) { try { prevCtrl.abort(); } catch (e) { } }
  }
  function qpBusy(on) {
    var btn = $("#qpAsk", ROOT); if (btn) btn.disabled = !!on;
    var sec = $("#qpSec", ROOT); if (sec) sec.hidden = !on;
    if (!on) qpStopTimers();
  }
  function askStrategy() {
    if (document.hidden || S.mode !== "chef") return;
    var ta = $("#qpText", ROOT);
    var text = (ta && ta.value || "").trim();
    if (!text) { toast("무엇을 시킬지 먼저 적어 주세요"); return; }
    if (text.length > 4000) { toast("전략 요청은 4,000자까지예요"); return; }
    if (S.qp.busy) { toast("이미 전략을 받는 중이에요"); return; }
    qpReset();
    var reqId = ++S.qp.reqId;
    var ctrl = new AbortController();
    var postFlightId = ++S.qp.flightSeq;
    S.qp.ctrl = ctrl;
    S.qp.busy = true;
    S.qp.raw = text;
    S.qp.started = Date.now();
    S.qp.tries = 0;
    S.qp.inFlight = true;
    S.qp.inFlightId = postFlightId;
    S.qp.paused = !!document.hidden;
    $("#qpCard", ROOT).hidden = true;
    qpBusy(true);
    put($("#qpSecN", ROOT), "0초");
    qpStartTick(reqId);
    api("quick-plan", { method: "POST", body: { text: text, async: true }, timeout: 9500, signal: ctrl.signal })
      .then(function (out) {
        if (!isCurrentQpFlight(reqId, null, postFlightId)) return;
        S.qp.inFlight = false;
        S.qp.inFlightId = 0;
        if (out && out.pending && out.ticket) {
          S.qp.ticket = String(out.ticket);
          pollPlan(reqId, S.qp.ticket, S.qp.started);
          return;
        }
        S.qp.settledReqId = reqId;
        S.qp.busy = false;
        S.qp.paused = false;
        S.qp.ctrl = null;
        qpBusy(false);
        acceptProposal(reqId, out, text, S.qp.started);
      })
      .catch(function (e) {
        if (!isCurrentQpFlight(reqId, null, postFlightId)) return;
        S.qp.inFlight = false;
        S.qp.inFlightId = 0;
        if (e && e.code === "aborted") { qpReset(); return; }
        S.qp.settledReqId = reqId;
        S.qp.busy = false;
        S.qp.paused = false;
        S.qp.ctrl = null;
        qpBusy(false);
        showProposalError(e, text);
      });
  }
  function qpFatal(code, status) {
    if (["not_found", "no_async", "http_404", "plan_failed", "auth", "forbidden_role",
      "bad_request", "bad_response", "http_400", "http_401", "http_403", "http_405",
      "http_422"].indexOf(code) >= 0) return true;
    if (status === 400 || status === 401 || status === 403 || status === 405 || status === 422) return true;
    if (status === 502 || code === "http_502") return true;
    return false;
  }
  function schedulePlanPoll(reqId, wait) {
    clearTimeout(S.qp.pollTimer);
    S.qp.pollTimer = null;
    if (!S.qp.busy || reqId !== S.qp.reqId || S.qp.settledReqId === reqId || !S.qp.ticket) return;
    if (S.mode !== "chef" || document.hidden || isEditingProposalPrompt()) {
      S.qp.paused = true;
      qpStopTimers();
      return;
    }
    S.qp.pollTimer = setTimeout(function () {
      S.qp.pollTimer = null;
      fetchPlanOnce(reqId);
    }, wait);
  }
  function fetchPlanOnce(reqId) {
    if (!S.qp.busy || reqId !== S.qp.reqId || S.qp.settledReqId === reqId || !S.qp.ticket || S.qp.inFlight) return;
    if (S.mode !== "chef" || document.hidden || isEditingProposalPrompt()) {
      S.qp.paused = true;
      qpStopTimers();
      return;
    }
    S.qp.tries += 1;
    var waited = Math.max(0, Math.floor((Date.now() - S.qp.started) / 1000));
    put($("#qpSecN", ROOT), waited + "초");
    if (S.qp.tries > 50 || waited > 150) {
      S.qp.settledReqId = reqId;
      S.qp.busy = false;
      S.qp.paused = false;
      S.qp.inFlight = false;
      S.qp.inFlightId = 0;
      S.qp.ctrl = null;
      qpBusy(false);
      S.qp.ticket = null;
      showProposalError({ code: "slow", message: "전략 분석이 너무 오래 걸려요 — PC는 계속 분석 중일 수 있어요." }, S.qp.raw);
      return;
    }
    var flightId = ++S.qp.flightSeq;
    var ticket = S.qp.ticket;
    S.qp.ctrl = new AbortController();
    S.qp.inFlight = true;
    S.qp.inFlightId = flightId;
    api("quick-plan/" + encodeURIComponent(ticket), { timeout: 9000, signal: S.qp.ctrl.signal }).then(function (out) {
      if (!isCurrentQpFlight(reqId, ticket, flightId)) return;
      S.qp.inFlight = false;
      S.qp.inFlightId = 0;
      if (out && out.pending) {
        schedulePlanPoll(reqId, 3000);
        return;
      }
      S.qp.settledReqId = reqId;
      S.qp.busy = false;
      S.qp.paused = false;
      S.qp.ctrl = null;
      qpBusy(false);
      S.qp.ticket = null;
      acceptProposal(reqId, out, S.qp.raw, S.qp.started);
    }).catch(function (e) {
      if (!isCurrentQpFlight(reqId, ticket, flightId)) return;
      S.qp.inFlight = false;
      S.qp.inFlightId = 0;
      var code = (e && e.code) || "";
      if (code === "aborted") { qpReset(); return; }
      if (code === "not_found" || code === "no_async" || code === "http_404") {
        S.qp.settledReqId = reqId;
        S.qp.busy = false;
        S.qp.paused = false;
        S.qp.ctrl = null;
        qpBusy(false);
        S.qp.ticket = null;
        showProposalError({ code: "no_async", message: "전략 진행을 확인하지 못했어요 — 제안 없이 바로 시킬 수 있어요." }, S.qp.raw);
        return;
      }
      if (qpFatal(code, e && e.status)) {
        S.qp.settledReqId = reqId;
        S.qp.busy = false;
        S.qp.paused = false;
        S.qp.ctrl = null;
        qpBusy(false);
        S.qp.ticket = null;
        showProposalError({
          code: code || ("http_" + (e && e.status)),
          message: (e && e.message) || "전략 진행을 확인하지 못했어요 — 제안 없이 바로 시킬 수 있어요."
        }, S.qp.raw);
        return;
      }
      schedulePlanPoll(reqId, 3000);
    });
  }
  function pollPlan(reqId, ticket, started) {
    if (!S.qp.busy || reqId !== S.qp.reqId || S.qp.settledReqId === reqId) return;
    S.qp.ticket = String(ticket);
    if (started) S.qp.started = started;
    if (S.mode !== "chef" || document.hidden || isEditingProposalPrompt()) {
      S.qp.paused = true;
      qpStopTimers();
      return;
    }
    schedulePlanPoll(reqId, 3000);
  }
  function acceptProposal(reqId, out, text, started) {
    if (reqId != null && S.qp.proposalReqId === reqId && S.qp.proposal) return;
    if (isEditingProposalPrompt()) return;
    S.qp.proposal = (out && out.proposal) || null;
    S.qp.proposalReqId = reqId || S.qp.reqId;
    S.qp.promptDirty = false;
    S.qp.promptDraft = "";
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
    S.qp.proposalReqId = 0;
    S.qp.promptDirty = false;
    S.qp.promptDraft = "";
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
    var keepDraft = isEditingProposalPrompt();
    var existingTa = keepDraft ? $("#qpPrompt", ROOT) : null;
    var preservedVal = existingTa ? existingTa.value : (S.qp.promptDirty ? S.qp.promptDraft : null);
    card.hidden = false;
    var src = String(S.qp.source || "").replace(/^agent:/, "");
    var head = join(src ? (ASHORT[src] || src) : "", S.qp.elapsed != null ? S.qp.elapsed + "초" : "");
    var rows = [["이유", p.reason], ["대안", p.alternative], ["리스크", p.risk], ["비용", p.cost],
                ["시간", p.time], ["추천 AI", (ASHORT[p.agent] ? ASHORT[p.agent] + " · " : "") + (AMODEL[p.agent] || p.agent || "")],
                ["스킬", p.skill]];
    var pTasks = arr(p.tasks);
    var tasksHtml = pTasks.length
      ? '<div class="qp-plabel" style="margin-top:8px">팀별 분배 <small>· ' + pTasks.length + '개 파트</small></div>' +
        '<ul class="qp-rows qp-tasks">' + pTasks.map(function (t, i) {
          var tid = (t && t.task_id) ? String(t.task_id) : ("t" + (i + 1));
          var teamKey = t && t.team ? String(t.team) : "";
          var teamLabel = ASHORT[teamKey] ? (ASHORT[teamKey] + "(" + (ANAME[teamKey] || teamKey) + ")") : (teamKey || "미정");
          var scope = arr(t && t.write_scope);
          var scopeText = "쓰기 " + scope.length + "곳" + (scope.length ? "(" + clip(scope.join(", "), 60) + ")" : "");
          var deps = arr(t && t.depends_on);
          var depText = deps.length ? "← " + deps.join(", ") : "";
          var titleText = t && t.title ? clip(t.title, 40) : "";
          return "<li><span>#" + esc(tid) + "</span><b>" +
            esc(join(teamLabel, titleText, scopeText, depText)) + "</b></li>";
        }).join("") + "</ul>"
      : "";
    card.innerHTML =
      '<div class="qp-head"><b>⚡ 전략 제안</b><small>' + esc(head || "—") + "</small></div>" +
      (p.degraded ? '<div class="qp-degraded">모델 응답을 해석하지 못해 원문만 정리했어요</div>' : "") +
      '<p class="qp-method">' + esc(p.method || "—") + "</p>" +
      '<ul class="qp-rows">' + rows.map(function (r) {
        return "<li><span>" + r[0] + "</span><b>" + esc(oneLine(r[1]) || "—") + "</b></li>";
      }).join("") + "</ul>" + tasksHtml +
      '<label class="qp-plabel" for="qpPrompt">완성 프롬프트 <small>· 고쳐서 보낼 수 있어요</small></label>' +
      '<textarea id="qpPrompt" rows="5"></textarea>' +
      '<div class="qp-acts">' +
      '<button type="button" class="go" id="qpGo">🚀 바로 시키기</button>' +
      '<button type="button" id="qpCopy">📋 복사</button>' +
      '<button type="button" id="qpClose">닫기</button>' +
      '<div class="qp-foot" id="qpFoot"></div></div>';
    var promptEl = $("#qpPrompt", ROOT);
    promptEl.value = preservedVal != null ? preservedVal : (p.prompt || "");
    promptEl.addEventListener("input", function () {
      S.qp.promptDirty = true;
      S.qp.promptDraft = promptEl.value;
    });
    $("#qpGo", ROOT).addEventListener("click", function () {
      var prompt = $("#qpPrompt", ROOT).value.trim();
      if (!prompt) { put($("#qpFoot", ROOT), "프롬프트를 적어 주세요"); $("#qpFoot", ROOT).dataset.error = "true"; return; }
      var agent = AGENTS.indexOf(p.agent) >= 0 ? p.agent : "codex";
      dispatch({ prompt: prompt, agent: agent, title: clip(p.method || prompt, 60), tasks: p.tasks });
    });
    $("#qpCopy", ROOT).addEventListener("click", function () {
      var ta = $("#qpPrompt", ROOT), foot = $("#qpFoot", ROOT);
      if (!ta) return;
      ta.focus();
      ta.setSelectionRange(0, ta.value.length);
      var copied = false;
      try { copied = document.execCommand && document.execCommand("copy"); } catch (e) { copied = false; }
      foot.dataset.error = "false";
      foot.textContent = copied ? "프롬프트를 복사했어요" : "프롬프트를 골랐어요 — 길게 눌러 복사해 주세요";
    });
    $("#qpClose", ROOT).addEventListener("click", function () {
      card.hidden = true;
      S.qp.promptDirty = false;
      S.qp.promptDraft = "";
    });
  }
  function dispatch(payload) {
    var card = $("#qpCard", ROOT);
    var foot = $("#qpFoot", ROOT);
    if (S.qp.dispatching) return;
    var tasks = Array.isArray(payload.tasks) && payload.tasks.length ? payload.tasks : null;
    var sig = JSON.stringify([payload.prompt, payload.agent, S.phone, tasks || []]);
    if (sig !== S.qp.sig || !S.qp.idem) { S.qp.sig = sig; S.qp.idem = "prop-" + uuid(); }
    S.qp.dispatching = true;
    var body = { prompt: payload.prompt, agent: payload.agent, phone_ai: S.phone,
                 idempotency_key: S.qp.idem, title: payload.title || clip(payload.prompt, 60) };
    if (Array.isArray(payload.tasks) && payload.tasks.length) body.tasks = payload.tasks;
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
      setQuickOpen(false);
      S.qp.sig = ""; S.qp.idem = null;
      S.qp.proposal = null; S.qp.proposalReqId = 0;
      S.qp.promptDirty = false; S.qp.promptDraft = "";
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
  var projectsLoaded = false;
  var projectsInterrupted = false;
  var projectsReqId = 0;
  var projectsInFlight = false;
  var projectsCtrl = null;
  function setProjectsBusy(busy, message) {
    projectsInFlight = busy;
    var track = $("#f1Track", ROOT);
    if (!track) return;
    track.setAttribute("aria-busy", String(busy));
    if (!projects.length && message) track.innerHTML = '<span class="f1-empty">' + esc(message) + '</span>';
  }
  function abortProjects(interrupted) {
    projectsInterrupted = !!interrupted && projectsInFlight;
    if (!projectsInFlight) return;
    var prev = projectsCtrl;
    projectsReqId += 1;
    projectsCtrl = null;
    setProjectsBusy(false, projectsInterrupted ? "화면 복귀 시 다시 조회합니다" : "프로젝트 조회 취소됨");
    if (prev) { try { prev.abort(); } catch (e) { } }
  }
  function loadProjects() {
    if (S.mode !== "chef" || document.hidden || projectsInFlight) return;
    projectsInterrupted = false;
    var reqId = ++projectsReqId;
    var ctrl = new AbortController();
    projectsCtrl = ctrl;
    setProjectsBusy(true, "프로젝트 조회 중…");
    api("projects", { timeout: 9000, signal: ctrl.signal }).then(function (d) {
      if (reqId !== projectsReqId || S.mode !== "chef") return;
      setProjectsBusy(false);
      projectsCtrl = null;
      projects = arr(d.projects);
      projectsLoaded = true;
      renderProjects();
    }).catch(function (e) {
      if (reqId !== projectsReqId || S.mode !== "chef") return;
      projectsCtrl = null;
      setProjectsBusy(false, e && e.code === "aborted" ? "프로젝트 조회 취소됨" : "프로젝트 조회 실패");
    });
  }
  /* 전광판 정렬 — 작업 중(커밋 안 한 변경)을 맨 앞으로, 임시 워크트리·복사본은 뒤로. PC 오피스와 같은 규칙. */
  // 일반 프로젝트명(product-review 등)을 임시로 오분류하지 않게 '배포·검토·단계 전용' 형태만 본다.
  var TEMP_PROJECT_RE = [/(^|[-_])deploy[-_](exec|ui|stage|release|pr|test)\w*$/i, /(^|[-_])deploy\d+$/i, /^wt[-_]/i, /[-_]wt$/i, /(^|[-_])chef[-_](review|step\d+)([-_]|$)/i];
  function isTempProject(name) {
    return TEMP_PROJECT_RE.some(function (re) { return re.test(String(name || "")); });
  }
  function liveExecJobs() { return Array.isArray(S.liveExec) ? S.liveExec : []; }
  function liveExecForAgent() {
    var map = {};
    liveExecJobs().forEach(function (j) {
      if (!j || !j.agent) return;
      var cur = map[j.agent];
      if (!cur || (cur.status !== "running" && j.status === "running")) map[j.agent] = j;
    });
    return map;
  }
  function liveExecProjectState(name) {
    var target = String(name || "").toLowerCase();
    if (!target) return "";
    var list = arr(S.liveProjects);
    var defaultId = String(S.liveDefaultProjectId || "").toLowerCase();
    var defaultKeys = {};
    if (defaultId) defaultKeys[defaultId] = 1;
    list.forEach(function (p) {
      if (p && String(p.id || "").toLowerCase() === defaultId) {
        [p.id, p.label, p.dir_name].forEach(function (v) { if (v) defaultKeys[String(v).toLowerCase()] = 1; });
      }
    });
    var state = "";
    liveExecJobs().forEach(function (j) {
      if (!j) return;
      var match = false;
      if (j.project_id) {
        var id = String(j.project_id).toLowerCase();
        if (id === target) match = true;
        else list.forEach(function (p) {
          if (p && String(p.id || "").toLowerCase() === id &&
              [p.id, p.label, p.dir_name].some(function (v) { return v && String(v).toLowerCase() === target; })) match = true;
        });
      } else if (defaultKeys[target]) match = true;
      if (!match) return;
      if (j.status === "running") state = "run";
      else if (!state) state = "wait";
    });
    return state;
  }
  function execSummary(topic, max) {
    var line = String(topic || "").replace(/\r/g, "").split("\n").map(function (s) { return s.trim(); }).filter(Boolean)[0] || "";
    var n = max || 120;
    return line.length > n ? line.slice(0, n - 1) + "…" : line;
  }
  function execElapsedSec(exec) {
    var started = stamp(exec && exec.started_at);
    if (started) return Math.max(0, Math.floor((serverNow() - started) / 1000));
    return Math.max(0, Math.floor(Number(exec && exec.elapsed) || 0));
  }
  function liveExecStale() {
    return !S.liveAt || Date.now() - S.liveAt >= 15000;
  }
  function execMetaMini(exec, stale) {
    if (!exec) return "";
    var base = exec.status === "queued"
      ? join("단건 지시", exec.queue_position ? "대기열 " + exec.queue_position + "번째" : "순서 대기")
      : join("단건 지시", "경과 " + duration(execElapsedSec(exec)));
    return stale ? base + " · 갱신 지연" : base;
  }
  function projectRows() {
    return projects.map(function (p, i) {
      var name = String((p && p.name) || "");
      var runState = liveExecProjectState(name);
      return { p: p, i: i, dirty: !!(p && p.dirty), temp: isTempProject(name), runState: runState, running: !!runState };
    }).sort(function (a, b) {
      var ra = a.running ? 0 : (a.temp ? 3 : (a.dirty ? 1 : 2));
      var rb = b.running ? 0 : (b.temp ? 3 : (b.dirty ? 1 : 2));
      if (ra !== rb) return ra - rb;
      return String((b.p && b.p.last_commit_at) || "").localeCompare(String((a.p && a.p.last_commit_at) || ""));
    });
  }
  function renderProjects() {
    var track = $("#f1Track", ROOT);
    if (!track) return;
    if (!projects.length) {
      track.innerHTML = '<span class="f1-empty">Git 프로젝트를 찾지 못했어요</span>';
      return;
    }
    var scroll = track.scrollLeft;
    track.innerHTML = projectRows().map(function (r) {
      var p = r.p;
      var cls = "f1-proj" + (r.dirty ? " is-dirty" : "") +
        (r.runState === "run" ? " is-running" : r.runState === "wait" ? " is-waiting" : "") +
        (r.temp ? " is-temp" : "");
      var badges = (r.runState === "run" ? '<span class="f1-badge f1-badge-run"><i></i>작업 중</span>'
          : r.runState === "wait" ? '<span class="f1-badge f1-badge-wait"><i></i>대기 중</span>'
          : (r.dirty ? '<span class="f1-badge f1-badge-work"><i></i>작업 중</span>' : "")) +
        (r.temp ? '<span class="f1-badge f1-badge-temp">임시</span>' : "");
      var aria = [p.name, r.dirty ? "변경 있음" : "",
        r.runState === "run" ? "단건 지시 실행 중" : r.runState === "wait" ? "단건 지시 대기" : "",
        r.temp ? "임시 폴더로 보임" : ""].filter(Boolean).join(", ");
      return '<button class="' + cls + '" type="button" role="listitem" data-i="' + r.i + '" aria-label="' +
        esc(aria) + '">' +
        '<span class="f1-proj-name">' + esc(p.name) + "</span>" + badges + "</button>";
    }).join("");
    track.scrollLeft = scroll;
    $$(".f1-proj", track).forEach(function (b) {
      var show = function () { showProject(b); };
      b.addEventListener("click", show);
      b.addEventListener("focus", show);
    });
    /* 열린 팝오버가 있으면 새 칩 기준으로 다시 그린다(끝난 단건 작업이 실행 중으로 남지 않게). */
    var pop = $("#f1Pop", ROOT);
    if (pop && !pop.hidden && pop.dataset.proj != null) {
      var openBtn = track.querySelector('.f1-proj[data-i="' + pop.dataset.proj + '"]');
      if (openBtn) showProject(openBtn); else pop.hidden = true;
    }
  }
  function showProject(btn) {
    var p = projects[Number(btn.dataset.i)];
    var pop = $("#f1Pop", ROOT);
    if (!p || !pop) { if (pop) pop.hidden = true; return; }
    var mins = p.last_commit_at ? Math.floor((Date.now() - Date.parse(p.last_commit_at)) / 60000) : null;
    var rs = liveExecProjectState(p.name);
    var state = rs === "run"
      ? '<p class="f1-pop-state" data-state="running"><i></i>작업 중 — 단건(/exec) 지시가 이 저장소에서 실행 중입니다.</p>'
      : rs === "wait"
      ? '<p class="f1-pop-state" data-state="waiting"><i></i>작업 대기 — 단건(/exec) 지시가 이 저장소 차례를 기다리는 중입니다.</p>'
      : p.dirty
      ? '<p class="f1-pop-state" data-state="dirty"><i></i>작업 중 — 커밋하지 않은 변경이 있습니다.</p>'
      : '<p class="f1-pop-state" data-state="idle"><i></i>변경 없음</p>';
    pop.innerHTML = "<strong>" + esc(p.name) + (p.branch ? " · " + esc(p.branch) : "") + "</strong>" + state +
      "<p>" + esc(clip(p.description || "설명 없음", 160)) + "</p>" +
      "<small>최근 커밋: " + esc(clip(p.commit_subject || "—", 60)) +
      (isFinite(mins) ? " · " + Math.max(0, mins) + "분 전" : "") + "</small>" +
      (isTempProject(p.name) ? '<small class="f1-pop-note">임시 작업 트리·복사본으로 보입니다 — 전광판 뒤쪽에 모아 둡니다.</small>' : "") +
      '<small class="f1-pop-hint">프로젝트 전환은 PC 오피스 화면에서 클릭해 하세요.</small>';
    pop.hidden = false;
    pop.dataset.proj = btn.dataset.i;
    var r = btn.getBoundingClientRect();
    pop.style.left = Math.max(8, Math.min(r.left, window.innerWidth - pop.offsetWidth - 8)) + "px";
    pop.style.top = Math.max(8, Math.min(r.bottom + 6, window.innerHeight - pop.offsetHeight - 8)) + "px";
  }

  /* ---------------------------------------------------------------- 주기 틱 */
  var lastByTaskRefresh = 0;
  function startTick() {
    if (S.tickTimer || document.hidden || S.mode !== "chef") return;
    S.tickTimer = setInterval(function () {
      if (S.mode !== "chef" || document.hidden) { stopTick(); return; }
      tickDuration();
      var now = Date.now();
      if (now - lastByTaskRefresh >= 900) {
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
    var failed = S.job && FAILED_STATES.indexOf(S.job.status) >= 0;
    var stale = S.job && ACTIVE_STATES.indexOf(S.job.status) >= 0 && sec != null && sec >= 120;
    var st = S.job ? (stale || failed ? "bad" : (PAUSED_STATES.indexOf(S.job.status) >= 0 ? "wait" : "on")) : "wait";
    var txt = sec == null ? "대기" : (ago(sec) + (stale ? " 무응답" : " 활동"));
    ["#f1Life", "#f1LifeSheet"].forEach(function (sel) {
      var el = $(sel, ROOT);
      if (el) el.dataset.st = st;
    });
    put($("#f1LifeTxt", ROOT), txt);
    put($("#f1LifeTxtSheet", ROOT), txt);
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
      var aRows = S.tasks.filter(function (t) { return t.agent === a; });
      var cur = aRows.filter(function (t) { return t.status === "running"; })[0] ||
        aRows.filter(function (t) { return FAILED_STATES.indexOf(t.status) >= 0; })[0] ||
        aRows.filter(function (t) { return ["pending", "assigned"].indexOf(t.status) >= 0; })[0] || aRows[aRows.length - 1];
      var meta = $(".stn-meta", card);
      var ex = liveExecForAgent()[a];
      if (ex && !(cur && cur.status === "running")) {
        var exOld = liveExecStale();
        if (meta) { put(meta, execMetaMini(ex, exOld)); meta.dataset.stale = String(exOld); }
        return;
      }
      if (!cur || !meta) return;
      var started = stamp(cur.started_at) || (lastByTask[cur.task_id] && stamp(lastByTask[cur.task_id].at));
      var activity = stamp(cur.last_activity_at) || (lastByTask[cur.task_id] && stamp(lastByTask[cur.task_id].at));
      var running = cur.status === "running";
      var elapsed = cur.elapsed;
      if (elapsed == null) elapsed = started ? ((stamp(cur.finished_at) || (running ? serverNow() : activity) || serverNow()) - started) / 1000 : null;
      var lastSec = age(activity);
      put(meta, join("시도 " + (cur.attempt_no == null ? "—" : cur.attempt_no) + "회",
        "경과 " + duration(elapsed), lastSec == null ? "활동 시각 미수신" : ago(lastSec).replace(" 전", " 전 활동")));
      meta.dataset.stale = String(running && lastSec != null && lastSec >= 120);
    });
  }

  /* ---------------------------------------------------------------- 이벤트 배선 */
  function wireSheetDrag() {
    var handle = $("#f1SheetHandle", ROOT);
    if (!handle) return;
    var startY = 0, tracking = false;
    handle.addEventListener("pointerdown", function (e) {
      if (e.target.closest("button")) return;
      startY = e.clientY;
      tracking = true;
      try { handle.setPointerCapture(e.pointerId); } catch (err) { }
    });
    handle.addEventListener("pointerup", function (e) {
      if (!tracking) return;
      tracking = false;
      var dy = e.clientY - startY;
      if (Math.abs(dy) < 24) return;
      if (dy < 0) {
        setSheetSnap(S.sheetSnap === "peek" ? "half" : "full");
      } else {
        if (S.sheetSnap === "full") setSheetSnap("half");
        else if (S.sheetSnap === "half") setSheetSnap("peek");
        else closeSheet();
      }
    });
    handle.addEventListener("pointercancel", function () { tracking = false; });
  }

  // 피트월 상세와 승인 상태는 sync 한 건을 공유한다. 예약된 폴링도 중단 대상으로 본다.
  function setQueriesPaused(hidden) {
    if (ROOT) ROOT.dataset.hidden = hidden ? "1" : "0";
    if (S.wasHidden === hidden) return;
    S.wasHidden = hidden;
    if (hidden) {
      S.syncPaused = S.syncInFlight || S.pollTimer != null;
      abortSync();
      abortTalk();
      if (projectsInFlight) abortProjects(true);
      pauseQuickPlan();
      stopTick();
      cancelChefAnimations();
      return;
    }
    if (S.mode !== "chef") return;
    startTick();
    if (S.syncPaused) {
      S.syncPaused = false;
      sync(true);
    }
    if (projectsInterrupted && S.sheetOpen) loadProjects();
    if (S.qp.paused) resumeQuickPlan();
    if ((S.tab === "talk" || viewportBand() !== "mobile") && S.talk.open) syncTalk(true);
  }

  function wire() {
    var back = $("#f1Back", ROOT);
    if (back) back.addEventListener("click", function () { closeSheet(); setMode("normal"); });

    var sheetBtn = $("#f1SheetBtn", ROOT);
    if (sheetBtn) sheetBtn.addEventListener("click", function () {
      if (S.sheetOpen) closeSheet(); else openSheet("half");
    });
    var chefBtn = $("#f1Chef", ROOT);
    if (chefBtn) chefBtn.addEventListener("click", function () {
      if (S.sheetOpen) closeSheet(); else openSheet("peek");
    });
    var sheetClose = $("#f1SheetClose", ROOT);
    if (sheetClose) sheetClose.addEventListener("click", closeSheet);
    var backdrop = $("#f1Backdrop", ROOT);
    if (backdrop) backdrop.addEventListener("click", closeSheet);
    $$(".f1-snaps [data-snap]", ROOT).forEach(function (b) {
      b.addEventListener("click", function () { setSheetSnap(b.dataset.snap); });
    });
    wireSheetDrag();

    var drawerBtn = $("#f1DrawerBtn", ROOT);
    if (drawerBtn) drawerBtn.addEventListener("click", function () { setDrawer(!S.drawerOpen); });

    var openApproval = function () {
      S.ap.forceBar = true;
      if (viewportBand() === "mobile" && S.tab !== "stage") setTab("stage");
      renderApproval();
      var bar = $("#apBar", ROOT);
      if (bar && !bar.hidden) bar.scrollIntoView({ block: "nearest", behavior: prefersReduced() ? "auto" : "smooth" });
    };
    var apprChip = $("#f1Appr", ROOT);
    if (apprChip) apprChip.addEventListener("click", openApproval);
    var apBannerGo = $("#apBannerGo", ROOT);
    if (apBannerGo) apBannerGo.addEventListener("click", openApproval);

    var quickToggle = $("#dagQuickToggle", ROOT);
    if (quickToggle) quickToggle.addEventListener("click", function () { setQuickOpen(!S.quickOpen); });

    $$("#f1Phone [data-phone]", ROOT).forEach(function (b) {
      b.addEventListener("click", function () { setPhone(b.dataset.phone); });
    });
    $$("#f1Motion [data-motion]", ROOT).forEach(function (b) {
      b.addEventListener("click", function () { setMotion(b.dataset.motion); });
    });
    $$(".ctabs [data-tab], .ck-tabbar-tablet [data-tab]", ROOT).forEach(function (b) {
      b.addEventListener("click", function () { setTab(b.dataset.tab); });
    });

    $("#ckJobSel", ROOT).addEventListener("change", function (e) {
      var id = e.target.value;
      if (!id) return;
      S.jobId = id;
      sstore("job", id);
      S.events = []; S.lastId = ""; S.tasks = []; S.approvals = [];
      S.prevTaskState = {}; S.prevTaskAgent = {}; S.hasSyncedOnce = false;
      if (S.talk.open) { abortTalk(); S.talk.id = id; S.talk.msgs = []; S.talk.after = ""; }
      sync("refresh");
    });
    $$(".f1-nav", ROOT).forEach(function (b) {
      b.addEventListener("click", function () {
        var track = $("#f1Track", ROOT);
        track.scrollBy({ left: Number(b.dataset.nav) * Math.max(120, track.clientWidth * 0.8),
                         behavior: prefersReduced() ? "auto" : "smooth" });
      });
    });
    $("#f1ProjRefresh", ROOT).addEventListener("click", loadProjects);
    $("#f1Track", ROOT).addEventListener("scroll", function () { $("#f1Pop", ROOT).hidden = true; });
    document.addEventListener("click", function (e) {
      var pop = $("#f1Pop", ROOT);
      if (pop && !pop.hidden && !e.target.closest(".f1-proj, .f1-pop")) pop.hidden = true;
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && S.sheetOpen) closeSheet();
    });

    $("#apDetailBtn", ROOT).addEventListener("click", function () {
      S.ap.open = !S.ap.open;
      renderApproval();
    });
    $("#apOk", ROOT).addEventListener("click", function () { decide("approve"); });
    $("#apNo", ROOT).addEventListener("click", function () { decide("reject"); });
    $("#apRetry", ROOT).addEventListener("click", function () {
      if (S.ap.lastAction) decide(S.ap.lastAction);
    });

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

    /* document.hidden 시 모든 루프·타이머·애니메이션 즉시 정지 (§5-6) */
    document.addEventListener("visibilitychange", function () {
      setQueriesPaused(document.hidden);
    });
    if (REDUCED_MQ && REDUCED_MQ.addEventListener) {
      REDUCED_MQ.addEventListener("change", function () {
        if (prefersReduced()) cancelChefAnimations();
      });
    }
    window.addEventListener("pagehide", function () {
      setQueriesPaused(true);
      clearMedia();
    });
    window.addEventListener("pageshow", function () {
      setQueriesPaused(document.hidden);
    });
    window.addEventListener("resize", function () {
      applyPanes();
      if (S.mode === "chef") renderApproval();
    });
    window.addEventListener("online", function () {
      if (S.mode === "chef" && !document.hidden) {
        sync(true);
        resumeQuickPlan();
      }
    });
  }

  /* ---------------------------------------------------------------- 시작 */
  function boot() {
    S.superseded = {};
    build();
    wire();
    mountTalkRoom();
    if (window.ResizeObserver) new ResizeObserver(drawDagEdges).observe($("#ckDagMap", ROOT)); /* 탭 전환·리사이즈 때 간선 다시 긋기 */
    setMotion(store("motion") || (prefersReduced() ? "low" : "full"));
    setPhone(store("phone") || "none");
    var tab = sstore("tab") || "stage";
    setTab(["stage", "dag", "talk", "quick"].indexOf(tab) >= 0 ? tab : "stage");

    /* 읽기 전용 진단·검증 계약 (P1-S5 교차검수용) */
    window.__CHEF_UI = {
      toneOf: toneOf,
      TONE_MAP: TONE_MAP,
      STATE_LABEL: STATE_LABEL,
      setMode: setMode,
      setTab: setTab,
      openSheet: openSheet,
      closeSheet: closeSheet,
      setSheetSnap: setSheetSnap,
      setDrawer: setDrawer,
      applySync: applySync,
      supersededMap: supersededMap,
      seriesKey: seriesKey
    };

    var saved = store("mode");
    var seen = store("v3_seen");
    setMode(saved ? saved : "chef", false);
    if (!seen && !document.hidden) {
      store("v3_seen", "1");
      setTimeout(function () {
        if (S.mode === "chef" && !document.hidden) {
          toast("🍳 총괄셰프 모드로 열었어요 — 위쪽 🏢 일반 사무실 로 옛 화면을 볼 수 있어요");
        }
      }, 1200);
    }
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
