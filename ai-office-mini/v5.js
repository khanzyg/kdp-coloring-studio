/* ============================================================
   AI 협업 사무실 v5 — 3D 자비스 홀로그램 작전실
   - Three.js(로컬 vendor) 3D 무대 + 2D 캔버스 폴백
   - 6인 홀로그램 데스크: 🐶 뭉치 · 🤖 뮤즈 · ⚙️ 코덱스 · 🧠 클로드 · ✨ 제미나이 · ⚡ 그록
   - api/pc/live · api/pc/ext 결과를 그대로 받아 상태·데이터 스트림·배지를 갱신
   - 하단 탭 셸(작전실 / 회의·지시 / 공유 안건 / 수익 관제)
   ============================================================ */
(function () {
  "use strict";

  var body = document.body;
  if (!body) return;
  body.classList.add("v5");

  var ENV_KEY = "office.env.v1";

  var ROSTER = [
    { key: "mungchi", name: "뭉치", en: "MUNCHI", emoji: "🐶", role: "총괄 MC", color: 0xffb347, hex: "#FFB347" },
    { key: "muse",    name: "뮤즈",  en: "MUSE",    emoji: "🤖", role: "방송국 연출", color: 0x8b9dff, hex: "#8B9DFF" },
    { key: "codex",   name: "코덱스", en: "CODEX",  emoji: "⚙️", role: "코드·제작", color: 0x7bd88f, hex: "#7BD88F" },
    { key: "claude",  name: "클로드", en: "CLAUDE", emoji: "🧠", role: "문서·기획", color: 0xff8f70, hex: "#FF8F70" },
    { key: "gemini",  name: "제미나이", en: "GEMINI", emoji: "✨", role: "이미지·영상", color: 0xa78bfa, hex: "#A78BFA" },
    { key: "grok",    name: "그록",  en: "GROK",    emoji: "⚡", role: "리서치·팩폭", color: 0x38bdf8, hex: "#38BDF8" }
  ];
  var ENVS = {
    solar:  { name: "낮", en: "SOLAR", bg: 0x140e06, grid: 0x8a5a1f, core: 0xffc46b,
              gold: 0xffe0a8, fog: 0.018, star: 0xffcf8a, beam: 0.18, css: "#FFC46B" },
    dusk:   { name: "황혼", en: "DUSK", bg: 0x120a16, grid: 0x7a3f6b, core: 0xff8fbf,
              gold: 0xffb37a, fog: 0.024, star: 0xffb0d0, beam: 0.16, css: "#FF8FBF" },
    jarvis: { name: "밤", en: "JARVIS", bg: 0x04070d, grid: 0x2a6b86, core: 0x5fe7ff,
              gold: 0xffc46b, fog: 0.021, star: 0x7fc9e6, beam: 0.14, css: "#5FE7FF" },
    abyss:  { name: "심해", en: "ABYSS", bg: 0x02100f, grid: 0x0f6b63, core: 0x5cf2c8,
              gold: 0x9ff2dc, fog: 0.030, star: 0x5fe0c8, beam: 0.16, css: "#5CF2C8" },
    nebula: { name: "우주", en: "NEBULA", bg: 0x080514, grid: 0x4a2a8a, core: 0xb388ff,
              gold: 0xff9ad5, fog: 0.026, star: 0xc9a8ff, beam: 0.20, css: "#B388FF" }
  };
  var ACTION_KEY = "office.action.v1";
  var ACTIONS = { roam: "돌아다니기", dance: "춤추기", rest: "쉬기" };

  var state = {
    live: null, ext: null, liveAt: 0, pollAt: 0,
    env: "jarvis", envPinned: false, action: "roam",
    sel: null, views: [], job: null,
    tab: body.getAttribute("data-tab") || "ops",
    vcAgent: "codex",
    ready: false, fallback: false, settingsAt: ""
  };
  var LAST_JOB = null;
  var camSaveTimer = 0;

  function $(id) { return document.getElementById(id); }
  function clamp(v, a, b) { return v < a ? a : v > b ? b : v; }
  function esc(s) {
    return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }
  function dur(sec) {
    var s = Math.max(0, Math.round(Number(sec) || 0));
    if (s < 60) return s + "초";
    var m = Math.floor(s / 60), r = s % 60;
    if (m < 60) return r ? m + "분 " + r + "초" : m + "분";
    return Math.floor(m / 60) + "시간 " + (m % 60) + "분";
  }
  function shortModel(m) {
    var t = String(m || "").split("/").pop();
    return t.length > 22 ? t.slice(0, 20) + "…" : t;
  }
  function hhmm() {
    var d = new Date(), p = function (n) { return (n < 10 ? "0" : "") + n; };
    return p(d.getHours()) + ":" + p(d.getMinutes());
  }

  /* ============================================================
     탭 셸
     ============================================================ */
  function setTab(name, noScroll) {
    name = name || "ops";
    state.tab = name;
    body.setAttribute("data-tab", name);
    var btns = document.querySelectorAll(".dock5 button");
    Array.prototype.forEach.call(btns, function (b) {
      var on = b.getAttribute("data-tab") === name;
      b.classList.toggle("on", on);
      b.setAttribute("aria-selected", on ? "true" : "false");
    });
    if (name === "board") {
      var et = document.querySelector('.ext-tabs [data-tab="board"]');
      if (et) et.click();
    }
    if (name === "inbox") {
      var it = document.querySelector('.ext-tabs [data-tab="inbox"]');
      if (it) it.click();
    }
    if (!noScroll) {
      try { window.scrollTo({ top: 0, behavior: "smooth" }); } catch (e) { window.scrollTo(0, 0); }
    }
    if (name === "ops") resize();
  }

  function clickTab(name) {
    if (name === "ops") { setTab("ops"); return; }
    if (name === "board" && !(state.ext && state.ext.ok)) {
      /* 보드가 잠겨 있어도 탭은 연다 — 상태 안내가 그 안에 있다 */
    }
    /* 확인함은 공유 안건 화면 안의 세 번째 칸으로 들어간다 */
    setTab(name === "inbox" ? "board" : name);
    if (name === "inbox") {
      var it = document.querySelector('.ext-tabs [data-tab="inbox"]');
      if (it) it.click();
    }
  }

  function buildDock() {
    if ($("dock5")) return;
    var nav = document.createElement("nav");
    nav.className = "dock5";
    nav.id = "dock5";
    nav.setAttribute("aria-label", "사무실 탭");
    nav.innerHTML =
      '<button type="button" data-tab="ops" class="on" aria-selected="true"><span class="ic">🌌</span><b>작전실</b></button>' +
      '<button type="button" data-tab="meet" aria-selected="false"><span class="ic">🎼</span><b>회의/지시</b></button>' +
      '<button type="button" data-tab="board" aria-selected="false"><span class="ic">📌</span><b>공유 안건</b><em id="dockBoardN" hidden>0</em></button>' +
      '<button type="button" data-tab="inbox" aria-selected="false"><span class="ic">📥</span><b>확인함</b><em id="dockInboxN" hidden>0</em></button>' +
      '<button type="button" data-tab="rev" aria-selected="false"><span class="ic">💰</span><b>수익 관제</b></button>';
    body.appendChild(nav);
    nav.addEventListener("click", function (e) {
      var b = e.target.closest ? e.target.closest("button[data-tab]") : null;
      if (!b) return;
      clickTab(b.getAttribute("data-tab"));
    });
  }

  /* ============================================================
     무대 HUD DOM
     ============================================================ */
  function buildStage() {
    var stage = $("stage");
    if (!stage || !$("holo")) return;
    var env = $("holoEnv");
    if (env) env.addEventListener("click", function (e) {
      var b = e.target.closest ? e.target.closest("button[data-env]") : null;
      if (!b) return;
      state.envPinned = true;
      try { localStorage.setItem(ENV_KEY, b.getAttribute("data-env")); } catch (err) {}
      applyEnv(b.getAttribute("data-env"));
      saveSetting({ env: state.env });   /* 노하우 #10 — 테마는 서버에 */
      if (window.HOLO && state.fallback) draw2D();
    });
    var act = $("holoAct");
    if (act) act.addEventListener("click", function (e) {
      var b = e.target.closest ? e.target.closest("button[data-act]") : null;
      if (!b) return;
      setAction(b.getAttribute("data-act"));
    });
    var r = $("holoReset"); if (r) r.addEventListener("click", function () { resetView(true); queueCamSave(); });
    var zi = $("holoZoomIn"); if (zi) zi.addEventListener("click", function () { zoom(0.82); queueCamSave(); });
    var zo = $("holoZoomOut"); if (zo) zo.addEventListener("click", function () { zoom(1.22); queueCamSave(); });
    var x = $("hsClose"); if (x) x.addEventListener("click", function () { select(null); });
    var m = $("hsMeet"); if (m) m.addEventListener("click", function () { clickTab("meet"); });
  }

  /* ============================================================
     서버 저장 설정 (말랑이 노하우 #10)
     테마·카메라 앵글·캐릭터 행동·음소거를 office.db 에 남겨
     다시 열어도, 다른 기기에서 열어도 그대로 이어진다.
     ============================================================ */
  function saveSetting(patch) {
    try {
      return fetch("api/settings", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(patch)
      }).then(function (r) { return r.json(); }).then(function (d) {
        if (d && d.ok) state.settingsAt = d.at || "";
        return d;
      }).catch(function () { return null; });
    } catch (e) { return null; }
  }
  function applyCam(c) {
    if (!c) return;
    camGoal.theta = clamp(Number(c.theta) || 0, -6.3, 6.3);
    camGoal.phi = clamp(Number(c.phi) || 1.02, 0.52, 1.40);
    camGoal.radius = clamp(Number(c.radius) || 12.9, 5.2, 17);
    if (!state.ready || state.fallback) {
      cam.theta = camGoal.theta; cam.phi = camGoal.phi; cam.radius = camGoal.radius;
    }
  }
  function queueCamSave() {
    clearTimeout(camSaveTimer);
    camSaveTimer = setTimeout(function () {
      saveSetting({ cam: { theta: camGoal.theta, phi: camGoal.phi, radius: camGoal.radius } });
    }, 700);
  }
  function setAction(name, persist) {
    state.action = ACTIONS[name] ? name : "roam";
    try { localStorage.setItem(ACTION_KEY, state.action); } catch (e) {}
    var box = $("holoAct");
    if (box) Array.prototype.forEach.call(box.querySelectorAll("button[data-act]"), function (b) {
      var on = b.getAttribute("data-act") === state.action;
      b.classList.toggle("on", on);
      b.setAttribute("aria-pressed", on ? "true" : "false");
    });
    if (persist !== false) saveSetting({ action: state.action });
  }
  function loadSettings() {
    return fetch("api/settings", { cache: "no-store" })
      .then(function (r) { return r.json(); })
      .then(function (d) {
        if (!d || !d.ok) return;
        var s = d.settings || {};
        state.settingsAt = s.at || "";
        if (s.env && ENVS[s.env]) { state.env = s.env; state.envPinned = true; applyEnv(s.env); }
        if (s.action && ACTIONS[s.action]) setAction(s.action, false);
        if (s.cam && isFinite(s.cam.theta)) applyCam(s.cam);
        if (typeof s.muted === "boolean" && window.OFFICE_SET_SOUND) window.OFFICE_SET_SOUND(s.muted);
      })
      .catch(function () {});
  }

  /* ============================================================
     상태 → 뷰 모델
     ============================================================ */
  function findCaller(key) {
    var ext = state.ext;
    if (!ext || !ext.ok) return null;
    var rows = ext.callers || [];
    for (var i = 0; i < rows.length; i++) {
      var r = rows[i] || {};
      var id = String(r.id || "").toLowerCase();
      var nm = String(r.name || "");
      if (id.indexOf(key) >= 0) return r;
      if (key === "muse" && /뮤즈|muse/i.test(nm)) return r;
    }
    return null;
  }

  function compose() {
    var d = state.live;
    var views = ROSTER.map(function (a) {
      var v = { key: a.key, name: a.name, en: a.en, emoji: a.emoji, role: a.role,
                hex: a.hex, cls: "idle", label: "대기", line: "STANDBY", now: "",
                model: "", seconds: 0, bubble: "" };
      if (!d || !d.online) {
        v.cls = "off"; v.label = "단독"; v.line = "PHONE ONLY";
        v.now = "PC가 꺼져 있어요 — 폰 단독 모드로 작전실을 돌립니다.";
        return v;
      }
      if (a.key === "mungchi") {
        var jb = d.job || {};
        var run = /running|queued/.test(jb.status || "");
        v.cls = run ? "run" : "idle";
        v.label = run ? "지휘" : "대기";
        v.now = run ? ((jb.kind || "작업") + " · " + (jb.topic || "작전 지휘 중"))
                    : "총괄 MC · 4대장과 뮤즈를 지휘합니다.";
        v.model = "MUNCHI · MC";
        v.seconds = run ? (Number(jb.elapsed) || 0) : 0;
        v.line = run ? "CONDUCTING" : "ON WATCH";
        return v;
      }
      if (a.key === "muse") {
        var c = findCaller("muse");
        if (c) {
          var act = String(c.last_action || "");
          if (/^(GET|POST)\s/i.test(act)) act = "";
          v.cls = c.online ? "done" : "idle";
          v.label = c.online ? "연결" : "대기";
          v.now = act || (c.online ? "PC 방송국에 붙어 있어요." : "MUSE · 다음 컨페티를 기다려요.");
          v.model = "MUSE" + (c.role_label ? " · " + c.role_label : "");
          v.line = c.online ? "STUDIO LINK" : "STANDBY";
        } else {
          v.cls = "idle"; v.label = "대기"; v.line = "CONFETTI";
          v.now = "방송국 연출 · 다음 컨페티를 기다려요.";
          v.model = "MUSE STUDIO";
        }
        return v;
      }
      var ag = null, list = d.agents || [];
      for (var i = 0; i < list.length; i++) if (list[i] && list[i].key === a.key) { ag = list[i]; break; }
      if (!ag) {
        v.cls = "idle"; v.label = "대기"; v.line = "OFFLINE";
        v.now = "PC 명부에 아직 없어요.";
        return v;
      }
      var st = String(ag.state || ag.status || "idle").toLowerCase();
      v.model = shortModel(ag.model) || "";
      var jb2 = d.job || {};
      var jobRun = /running|queued/.test(jb2.status || "");
      var sec = Number(ag.seconds) || (jobRun ? Number(jb2.elapsed) || 0 : 0);
      v.seconds = sec;
      if (st === "running" || st === "work" || st === "pending") {
        v.cls = "run"; v.label = "작업"; v.line = "WORKING";
        v.now = (ag.bubble ? String(ag.bubble) : "작업 중") + (sec ? " · " + dur(sec) : "");
      } else if (st === "done" || st === "complete" || st === "ok") {
        v.cls = "done"; v.label = "완료"; v.line = "DONE";
        v.now = ag.bubble ? String(ag.bubble) : "답변이 도착했어요.";
      } else if (st === "blocked" || st === "error" || st === "timeout") {
        v.cls = "block"; v.label = "막힘"; v.line = "BLOCKED";
        v.now = ag.reason ? String(ag.reason) : "응답이 막혔어요.";
      } else {
        v.cls = "idle"; v.label = "대기"; v.line = "IDLE";
        v.now = "다음 지시를 기다려요.";
      }
      v.bubble = ag.bubble ? String(ag.bubble) : "";
      return v;
    });
    state.views = views;
    var job = null;
    if (d && d.online) {
      var j = d.job || {};
      job = {
        running: /running|queued/.test(j.status || ""),
        status: j.status || "",
        kind: j.kind || "",
        topic: j.topic || "",
        elapsed: Number(j.elapsed) || 0,
        ok: Number(j.ok_count) || 0,
        n: Number(j.agent_count) || 0,
        counts: d.counts || {},
        clock: d.clock || "",
        version: (d.bridge || {}).version || "",
        inbox: Number(d.inbox) || 0
      };
    }
    state.job = job;
    return views;
  }

  function elapsedOf(v) {
    if (!v || v.cls !== "run") return Number(v && v.seconds) || 0;
    var base = Number(v.seconds) || 0;
    if (!state.pollAt) return base;
    return base + Math.max(0, (Date.now() - state.pollAt) / 1000);
  }

  /* ---- HUD 텍스트 ---- */
  function paintHud() {
    var d = state.live;
    var link = $("holoLink"), linkTxt = $("holoLinkTxt");
    if (link) {
      if (!d) { link.setAttribute("data-st", "off"); if (linkTxt) linkTxt.textContent = "PC 오프라인 · 단독"; }
      else if (d.online) { link.setAttribute("data-st", "on"); if (linkTxt) linkTxt.textContent = "PC ONLINE" + (state.job && state.job.version ? " v" + state.job.version : ""); }
      else { link.setAttribute("data-st", "off"); if (linkTxt) linkTxt.textContent = "PC 오프라인 · 단독"; }
    }
    var cl = $("holoClock"); if (cl) cl.textContent = hhmm();
    var jobPill = $("holoJob");
    var now = $("holoNow"), nowB = $("holoNowTopic"), nowS = $("holoNowSub"), nowT = $("holoNowTm");
    var j = state.job;
    if (jobPill) {
      if (j && j.running) {
        jobPill.setAttribute("data-st", "run");
        jobPill.textContent = (j.kind || "작업") + " · " + dur(j.elapsed + Math.max(0, (Date.now() - state.pollAt) / 1000));
      } else if (j && j.topic) {
        jobPill.setAttribute("data-st", "idle");
        jobPill.textContent = "최근 · " + (j.kind || "작업");
      } else {
        jobPill.setAttribute("data-st", "idle");
        jobPill.textContent = d && d.online ? "대기 중" : "폰 단독";
      }
    }
    if (now) {
      now.classList.toggle("run", !!(j && j.running));
      if (j && j.running) {
        if (nowB) nowB.textContent = j.topic || "작업 중";
        if (nowS) nowS.textContent = (j.kind || "작업") + " · " + (j.counts.running || 0) + "명 작업 · " + (j.ok ? j.ok + "/" + j.n + " 응답" : "PC 실시간");
        if (nowT) nowT.textContent = dur(elapsedJob());
      } else if (j && j.topic) {
        if (nowB) nowB.textContent = j.topic;
        if (nowS) nowS.textContent = "마지막 작업 · " + (j.kind || "") + (j.ok && j.n ? " · " + j.ok + "/" + j.n + " 응답" : "");
        if (nowT) nowT.textContent = dur(j.elapsed);
      } else {
        if (nowB) nowB.textContent = d && d.online ? "PC 대기 중 — 다음 지시를 기다려요" : "PC 오프라인 · 폰 단독 모드";
        if (nowS) nowS.textContent = d && d.online ? "4대장 · 뮤즈 · 뭉치 홀로그램 데스크" : "PC를 켜면 실시간으로 붙습니다";
        if (nowT) nowT.textContent = "";
      }
    }
    var liveBox = $("holoLive"), liveTxt = $("holoLiveTxt");
    if (liveBox) {
      var running = state.views.filter(function (v) { return v.cls === "run"; });
      if (running.length) {
        liveBox.hidden = false;
        if (liveTxt) liveTxt.textContent = running.length === 1
          ? running[0].name + " 작업 · " + dur(elapsedOf(running[0]))
          : running.map(function (v) { return v.name; }).join("·") + " " + running.length + "명 작업";
      } else {
        liveBox.hidden = true;
      }
    }
  }
  function elapsedJob() {
    var j = state.job;
    if (!j) return 0;
    return j.elapsed + (j.running && state.pollAt ? Math.max(0, (Date.now() - state.pollAt) / 1000) : 0);
  }

  /* ============================================================
     선택 카드
     ============================================================ */
  var PROMPT_OF = {
    mungchi: "AI 협업 사무실 작전실에서 뭉치에게 지금 맡은 일 다음 순서를 진행해줘",
    muse: "AI 협업 사무실 작전실에서 뮤즈에게 방송국 컨페티 연출 다음 순서를 맡겨줘",
    codex: "AI 협업 사무실 작전실에서 코덱스에게 다음 코드 작업을 맡겨줘",
    claude: "AI 협업 사무실 작전실에서 클로드에게 문서 검토와 정리를 맡겨줘",
    gemini: "AI 협업 사무실 작전실에서 제미나이에게 다음 이미지·영상 시안을 맡겨줘",
    grok: "AI 협업 사무실 작전실에서 그록에게 시장 리서치를 맡겨줘"
  };

  function paintSheet() {
    var box = $("holoSheet");
    if (!box) return;
    var key = state.sel;
    if (!key) {
      box.classList.remove("on");
      setTimeout(function () { if (!state.sel) box.hidden = true; }, 240);
      return;
    }
    var v = null;
    for (var i = 0; i < state.views.length; i++) if (state.views[i].key === key) { v = state.views[i]; break; }
    if (!v) return;
    box.hidden = false;
    void box.offsetWidth;
    box.classList.add("on");
    var sec = elapsedOf(v);
    var tagCls = v.cls === "run" ? "run" : v.cls === "done" ? "done" : v.cls === "block" ? "block" : "";
    var av = $("hsAv"); if (av) { av.textContent = v.emoji; av.style.setProperty("--c", v.hex); }
    var nm = $("hsName"); if (nm) nm.textContent = v.name;
    var en = $("hsEn"); if (en) en.textContent = v.en + " · " + v.role;
    var st = $("hsSt");
    if (st) {
      var tags = '<span class="hs-tag ' + tagCls + '">' + esc(v.label) +
        (v.cls === "run" && sec ? " · " + dur(sec) : "") + '</span>';
      if (v.model) tags += '<span class="hs-tag">' + esc(v.model) + '</span>';
      if (state.job && state.job.running && v.cls === "run") tags += '<span class="hs-tag run">' + esc(state.job.kind || "작업") + '</span>';
      st.innerHTML = tags;
    }
    var now = $("hsNow"); if (now) now.textContent = v.now || "";
    var log = $("hsLog");
    if (log) {
      var rows = [];
      var d = state.live;
      if (d && d.timeline) {
        rows = d.timeline.filter(function (t) {
          if (!t) return false;
          return t.agent === v.name || (v.key === "mungchi" && /뭉치/.test(t.agent || ""));
        }).slice(-4).reverse();
      }
      log.innerHTML = rows.map(function (t) {
        return '<li><time>' + esc(t.clock || "") + '</time><span>' + esc(t.text || "") + '</span></li>';
      }).join("");
    }
    var gos = document.querySelectorAll("#holoSheet .hs-go");
    Array.prototype.forEach.call(gos, function (a) {
      a.hidden = a.getAttribute("data-k") !== key;
    });
  }

  function select(key, focusCam) {
    state.sel = key;
    paintSheet();
    if (state.ready && !state.fallback) {
      if (key) focusSeat(key); else resetView(false);
    }
    if (state.fallback) draw2D();
    void focusCam;
  }

  /* ============================================================
     3D 무대
     ============================================================ */
  var THREE = window.THREE;
  var renderer, scene, camera, world, clock;
  var coreGroup, coreWire, coreInner, coreShell, coreGlow, orbitRings = [], coreDust;
  var floorGrid, stars, selRing;
  var seats = [], streams = [], walkers = [], bursts = [];
  var cheerTimer = 0, confettiTimer = 0;
  var raf = 0, tPrev = 0, tAcc = 0;
  var cam = { theta: 0.12, phi: 1.02, radius: 13.2, tx: 0, ty: 1.55, tz: 0 };
  var camGoal = { theta: 0.12, phi: 1.02, radius: 13.2, tx: 0, ty: 1.55, tz: 0 };
  var RAD = 3.05;
  var FALLBACK = false;

  function glowTexture() {
    var c = document.createElement("canvas");
    c.width = c.height = 128;
    var g = c.getContext("2d");
    var rg = g.createRadialGradient(64, 64, 0, 64, 64, 64);
    rg.addColorStop(0, "rgba(255,255,255,1)");
    rg.addColorStop(0.22, "rgba(255,255,255,.62)");
    rg.addColorStop(0.55, "rgba(255,255,255,.16)");
    rg.addColorStop(1, "rgba(255,255,255,0)");
    g.fillStyle = rg;
    g.fillRect(0, 0, 128, 128);
    var t = new THREE.CanvasTexture(c);
    t.colorSpace = THREE.SRGBColorSpace;
    return t;
  }

  function makeBadge(a) {
    var c = document.createElement("canvas");
    c.width = 512; c.height = 208;
    var g = c.getContext("2d");
    var tex = new THREE.CanvasTexture(c);
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.anisotropy = 2;
    var mat = new THREE.SpriteMaterial({ map: tex, transparent: true, depthWrite: false });
    var sp = new THREE.Sprite(mat);
    sp.scale.set(1.48, 0.60, 1);
    var api = { sprite: sp, sig: "" };
    api.draw = function (line1, line2, tone, glow) {
      var sig = line1 + "|" + line2 + "|" + tone + "|" + glow;
      if (sig === api.sig) return;
      api.sig = sig;
      g.clearRect(0, 0, 512, 208);
      /* 판 */
      g.beginPath();
      var x = 30, y = 26, w = 452, h = 156, r = 30;
      g.moveTo(x + r, y);
      g.lineTo(x + w - r, y); g.quadraticCurveTo(x + w, y, x + w, y + r);
      g.lineTo(x + w, y + h - r); g.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
      g.lineTo(x + r, y + h); g.quadraticCurveTo(x, y + h, x, y + h - r);
      g.lineTo(x, y + r); g.quadraticCurveTo(x, y, x + r, y);
      g.closePath();
      var bg = g.createLinearGradient(0, y, 0, y + h);
      bg.addColorStop(0, "rgba(6,16,26,.90)");
      bg.addColorStop(1, "rgba(3,9,14,.86)");
      g.fillStyle = bg; g.fill();
      g.lineWidth = 2; g.strokeStyle = tone; g.globalAlpha = glow ? 0.95 : 0.55; g.stroke(); g.globalAlpha = 1;
      g.fillStyle = tone; g.fillRect(x, y + 34, 5, h - 68);
      g.textAlign = "center";
      g.fillStyle = "#F2FBFF";
      g.font = '800 52px Pretendard,"Noto Sans CJK KR","Noto Color Emoji",sans-serif';
      g.fillText(line1, 262, 102);
      g.fillStyle = tone;
      g.font = '700 30px "JetBrains Mono","Noto Sans CJK KR",monospace';
      g.fillText(line2, 262, 150);
      tex.needsUpdate = true;
    };
    return api;
  }

  /* ============================================================
     3D 초기화 — iOS WKWebView 방어
     ------------------------------------------------------------
     예전에는 <canvas>에 시험용 WebGL을 하나 만들었다가 WEBGL_lose_context로
     버린 뒤 같은 캔버스로 렌더러를 또 만들었다. iOS는 WebGL 컨텍스트 수·메모리에
     민감하고, 한 번 실패한 캔버스는 그 뒤로 계속 null을 돌려주기 때문에 그대로
     2D 폴백으로 굳어 버렸다. 그래서 지금은
       ① 시험용 컨텍스트를 만들지 않고 바로 렌더러를 만든다
       ② 실패하면 '새 캔버스' + 더 가벼운 옵션으로 단계적으로 다시 시도한다
          (1) antialias+high-performance → (2) antialias 끄기+default → (3) 기본값
              → (4) WebGL1 강제(WebGL2를 막는 웹뷰용)
       ③ 그래도 안 될 때만 2D 폴백으로 내려간다
       ④ 컨텍스트가 죽으면 1회 복구(재구축)를 시도하고, 그 뒤에만 폴백.
     ============================================================ */
  var diag = { attempts: [], reason: "", losses: 0, restored: 0, ua: "" };
  try { diag.ua = String(navigator.userAgent || ""); } catch (e) {}

  /* 실패한 캔버스는 다시 못 쓰므로, 시도마다 깨끗한 캔버스로 바꿔 끼운다 */
  function freshHoloCanvas() {
    var old = $("holoCanvas");
    if (!old || !old.parentNode) return old || null;
    var c = document.createElement("canvas");
    for (var i = 0; i < old.attributes.length; i++) {
      var a = old.attributes[i];
      if (a.name === "hidden") continue;
      try { c.setAttribute(a.name, a.value); } catch (e) {}
    }
    c.id = "holoCanvas";
    old.parentNode.replaceChild(c, old);
    return c;
  }

  function tuneRenderer(r) {
    if (!r) throw new Error("no renderer");
    if (r.getContext && !r.getContext()) throw new Error("no gl context");
    r.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    if (THREE.SRGBColorSpace && "outputColorSpace" in r) r.outputColorSpace = THREE.SRGBColorSpace;
    return r;
  }

  function makeRenderer() {
    var tries = [
      { antialias: true, alpha: false, powerPreference: "high-performance" },
      { antialias: false, alpha: false, powerPreference: "default" },
      { antialias: false, alpha: false }
    ];
    var r = null;
    for (var i = 0; i < tries.length; i++) {
      var cvs = freshHoloCanvas();
      if (!cvs) break;
      try {
        var o = { canvas: cvs };
        for (var k in tries[i]) o[k] = tries[i][k];
        r = tuneRenderer(new THREE.WebGLRenderer(o));
        diag.attempts.push("ok#" + (i + 1));
        break;
      } catch (e) {
        diag.attempts.push("#" + (i + 1) + " " + ((e && e.message) || e));
      }
    }
    /* 마지막 수단 — 일부 웹뷰는 WebGL2 생성만 막는다 */
    if (!r && THREE.WebGL1Renderer) {
      var c1 = freshHoloCanvas();
      try {
        r = tuneRenderer(new THREE.WebGL1Renderer({ canvas: c1, antialias: false, alpha: false }));
        diag.attempts.push("ok#webgl1");
      } catch (e1) {
        diag.attempts.push("#webgl1 " + ((e1 && e1.message) || e1));
      }
    }
    return r;
  }

  /* 컨텍스트 생성 실패는 three가 console.error로 알린다. 실패 시도마다 찍혀
     사용자 콘솔이 오류 범벅이 되므로, 초기화 동안에만 THREE.WebGLRenderer 메시지를
     diag로 돌리고 3초 뒤(또는 첫 프레임 뒤) 원래대로 돌린다. */
  var threeMute = 0, threeOrigErr = null;
  function muteThreeInitErrors() {
    if (threeMute) return;
    var orig = console.error;
    threeOrigErr = orig;
    var wrap = function () {
      var m = arguments.length ? String(arguments[0] == null ? "" : arguments[0]) : "";
      if (m.indexOf("THREE.WebGLRenderer") === 0) {
        try { diag.attempts.push("three " + m + (arguments[1] ? " " + String(arguments[1]) : "")); } catch (e) {}
        return;
      }
      return orig.apply(console, arguments);
    };
    wrap.__threeMute = 1;
    try { console.error = wrap; } catch (e) {}
    threeMute = setTimeout(unmuteThree, 3000);
  }
  function unmuteThree() {
    if (!threeMute) return;
    try { clearTimeout(threeMute); } catch (e) {}
    threeMute = 0;
    try { if (threeOrigErr) console.error = threeOrigErr; } catch (e) {}
    threeOrigErr = null;
  }

  function buildScene() {
    muteThreeInitErrors();
    var r = null;
    try { r = makeRenderer(); } catch (e) { diag.attempts.push("make " + ((e && e.message) || e)); }
    if (!r) {
      diag.reason = "renderer — " + diag.attempts.join(" / ");
      startFallback();
      return;
    }
    renderer = r;
    try {
      buildWorld();
      diag.reason = "";
    } catch (e) {
      diag.reason = "world — " + ((e && e.message) || e);
      try { if (renderer) renderer.dispose(); } catch (e2) {}
      renderer = null;
      startFallback();
    }
  }

  /* 컨텍스트 유실 → 1회 재구축, 그래도 안 되면 2D 폴백 */
  var lostTimer = 0, rebuilds = 0, rebuilding = false;
  function onContextLost(ev) {
    if (ev && ev.preventDefault) ev.preventDefault();
    diag.losses++;
    if (state.fallback || rebuilding || lostTimer) return;
    lostTimer = setTimeout(function () {
      lostTimer = 0;
      if (state.fallback || rebuilding) return;
      var gl = renderer && renderer.getContext ? renderer.getContext() : null;
      if (gl && gl.isContextLost && !gl.isContextLost()) { if (!raf) loop(); return; }
      rebuild3D("context lost");
    }, 900);
  }
  function onContextRestored() {
    diag.restored++;
    if (lostTimer) { clearTimeout(lostTimer); lostTimer = 0; }
    if (state.fallback || rebuilding) return;
    rebuild3D("context restored");
  }
  function teardown3D() {
    state.ready = false;
    try { if (raf) cancelAnimationFrame(raf); } catch (e) {}
    raf = 0;
    try {
      if (scene) scene.traverse(function (o) {
        if (o.geometry && o.geometry.dispose) { try { o.geometry.dispose(); } catch (e) {} }
        var m = o.material;
        if (!m) return;
        var list = m.length ? m : [m];
        for (var i = 0; i < list.length; i++) {
          var mm = list[i];
          if (!mm) continue;
          if (mm.map && mm.map.dispose) { try { mm.map.dispose(); } catch (e) {} }
          if (mm.dispose) { try { mm.dispose(); } catch (e) {} }
        }
      });
    } catch (e) {}
    try { if (renderer) renderer.dispose(); } catch (e) {}
    var cvs = $("holoCanvas");
    if (cvs) {
      try {
        cvs.removeEventListener("webglcontextlost", onContextLost);
        cvs.removeEventListener("webglcontextrestored", onContextRestored);
      } catch (e) {}
    }
    renderer = null; scene = null; camera = null; world = null; clock = null;
    coreGroup = coreWire = coreInner = coreShell = coreGlow = coreDust = null;
    floorGrid = null; stars = null; selRing = null;
    orbitRings = [];
    seats = []; streams = []; walkers = []; bursts = [];
    cheerTimer = 0; confettiTimer = 0;
    tAcc = 0;
  }
  function rebuild3D(why) {
    if (state.fallback || rebuilding) return;
    if (rebuilds >= 1) { diag.reason = why + " — 재구축 한도 초과"; startFallback(); return; }
    rebuilds++;
    rebuilding = true;
    diag.attempts.push("rebuild: " + why);
    try { teardown3D(); } catch (e) {}
    try { buildScene(); } catch (e) { try { startFallback(); } catch (e2) {} }
    rebuilding = false;
  }
  function attachLostHandlers() {
    var cvs = $("holoCanvas");
    if (!cvs) return;
    cvs.addEventListener("webglcontextlost", onContextLost, false);
    cvs.addEventListener("webglcontextrestored", onContextRestored, false);
  }

  function buildWorld() {
    scene = new THREE.Scene();
    scene.background = new THREE.Color(ENVS[state.env].bg);
    scene.fog = new THREE.FogExp2(ENVS[state.env].bg, ENVS[state.env].fog);
    camera = new THREE.PerspectiveCamera(48, 1, 0.1, 140);
    camera.position.set(0, 5, 12);
    world = new THREE.Group();
    scene.add(world);
    clock = new THREE.Clock();

    /* 조명 */
    scene.add(new THREE.AmbientLight(0xbcd7ff, 0.55));
    var hemi = new THREE.HemisphereLight(0x7fd8ff, 0x0a1220, 0.55);
    scene.add(hemi);
    var coreLight = new THREE.PointLight(ENVS[state.env].core, 2.2, 18, 2);
    coreLight.position.set(0, 2.2, 0);
    world.add(coreLight);
    scene.userData.coreLight = coreLight;
    scene.userData.hemi = hemi;

    /* 바닥 그리드 */
    var pts = [];
    var spokes = 30, rings = 7, seg = 96;
    for (var r = 1; r <= rings; r++) {
      var rad = r * 0.86;
      for (var i = 0; i < seg; i++) {
        var a1 = (i / seg) * Math.PI * 2, a2 = ((i + 1) / seg) * Math.PI * 2;
        pts.push(new THREE.Vector3(Math.cos(a1) * rad, 0, Math.sin(a1) * rad));
        pts.push(new THREE.Vector3(Math.cos(a2) * rad, 0, Math.sin(a2) * rad));
      }
    }
    for (var s = 0; s < spokes; s++) {
      var ang = (s / spokes) * Math.PI * 2;
      pts.push(new THREE.Vector3(Math.cos(ang) * 0.86, 0, Math.sin(ang) * 0.86));
      pts.push(new THREE.Vector3(Math.cos(ang) * rings * 0.86, 0, Math.sin(ang) * rings * 0.86));
    }
    floorGrid = new THREE.LineSegments(
      new THREE.BufferGeometry().setFromPoints(pts),
      new THREE.LineBasicMaterial({ color: ENVS[state.env].grid, transparent: true, opacity: 0.42, blending: THREE.AdditiveBlending, depthWrite: false })
    );
    floorGrid.position.y = 0.005;
    world.add(floorGrid);

    /* 별가루 */
    (function () {
      var n = 620, arr = new Float32Array(n * 3);
      for (var i = 0; i < n; i++) {
        var rr = 16 + Math.random() * 34;
        var th = Math.random() * Math.PI * 2;
        var ph = Math.acos(2 * Math.random() - 1);
        arr[i * 3] = rr * Math.sin(ph) * Math.cos(th);
        arr[i * 3 + 1] = Math.abs(rr * Math.cos(ph)) * 0.55 + 0.4;
        arr[i * 3 + 2] = rr * Math.sin(ph) * Math.sin(th);
      }
      var g = new THREE.BufferGeometry();
      g.setAttribute("position", new THREE.BufferAttribute(arr, 3));
      stars = new THREE.Points(g, new THREE.PointsMaterial({
        color: ENVS[state.env].star, size: 0.16, transparent: true, opacity: 0.55,
        blending: THREE.AdditiveBlending, depthWrite: false, sizeAttenuation: true
      }));
      world.add(stars);
    })();

    /* 코어 */
    coreGroup = new THREE.Group();
    coreGroup.position.set(0, 1.95, 0);
    world.add(coreGroup);
    var e = ENVS[state.env];
    coreWire = new THREE.Mesh(
      new THREE.IcosahedronGeometry(1.02, 1),
      new THREE.MeshBasicMaterial({ color: e.core, wireframe: true, transparent: true, opacity: 0.52, blending: THREE.AdditiveBlending, depthWrite: false })
    );
    coreGroup.add(coreWire);
    coreInner = new THREE.Mesh(
      new THREE.IcosahedronGeometry(0.66, 0),
      new THREE.MeshBasicMaterial({ color: e.core, wireframe: true, transparent: true, opacity: 0.85, blending: THREE.AdditiveBlending, depthWrite: false })
    );
    coreInner.rotation.set(0.5, 0.3, 0.1);
    coreGroup.add(coreInner);
    coreShell = new THREE.Mesh(
      new THREE.SphereGeometry(1.34, 22, 14),
      new THREE.MeshBasicMaterial({ color: e.core, wireframe: true, transparent: true, opacity: 0.10, blending: THREE.AdditiveBlending, depthWrite: false })
    );
    coreGroup.add(coreShell);
    coreGlow = new THREE.Sprite(new THREE.SpriteMaterial({
      map: glowTexture(), color: e.core, transparent: true, opacity: 0.55,
      blending: THREE.AdditiveBlending, depthWrite: false
    }));
    coreGlow.scale.set(4.6, 4.6, 1);
    coreGroup.add(coreGlow);
    coreGroup.userData.mat = coreGlow.material;

    for (var k = 0; k < 3; k++) {
      var ring = new THREE.Mesh(
        new THREE.TorusGeometry(1.46 + k * 0.16, 0.006, 3, 140),
        new THREE.MeshBasicMaterial({ color: e.core, transparent: true, opacity: 0.42 - k * 0.09, blending: THREE.AdditiveBlending, depthWrite: false })
      );
      ring.rotation.set(Math.PI / 2 + k * 0.5, k * 0.8, k * 0.3);
      coreGroup.add(ring);
      orbitRings.push(ring);
    }
    (function () {
      var n = 340, arr = new Float32Array(n * 3);
      for (var i = 0; i < n; i++) {
        var rr = 1.15 + Math.random() * 0.85;
        var th = Math.random() * Math.PI * 2;
        var ph = Math.acos(2 * Math.random() - 1);
        arr[i * 3] = rr * Math.sin(ph) * Math.cos(th);
        arr[i * 3 + 1] = rr * Math.cos(ph);
        arr[i * 3 + 2] = rr * Math.sin(ph) * Math.sin(th);
      }
      var g = new THREE.BufferGeometry();
      g.setAttribute("position", new THREE.BufferAttribute(arr, 3));
      coreDust = new THREE.Points(g, new THREE.PointsMaterial({
        color: e.core, size: 0.045, transparent: true, opacity: 0.75,
        blending: THREE.AdditiveBlending, depthWrite: false
      }));
      coreGroup.add(coreDust);
    })();

    /* 선택 링 */
    selRing = new THREE.Mesh(
      new THREE.TorusGeometry(0.92, 0.014, 4, 64),
      new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false })
    );
    selRing.rotation.x = Math.PI / 2;
    selRing.position.y = 0.03;
    world.add(selRing);

    buildSeats();
    buildStreams();
    buildWalkers();
    var cvs = $("holoCanvas");
    if (cvs) cvs.hidden = false;
    state.ready = true;
    attachLostHandlers();
    resize();
    applyEnv(state.env);
    resetView(false);
    if (!raf) loop();
  }

  function buildSeats() {
    ROSTER.forEach(function (a, i) {
      var ang = i * (Math.PI / 3) - Math.PI / 6;
      var g = new THREE.Group();
      g.position.set(Math.sin(ang) * RAD, 0, Math.cos(ang) * RAD);
      world.add(g);

      var base = new THREE.Mesh(
        new THREE.CylinderGeometry(0.64, 0.74, 0.10, 6),
        new THREE.MeshStandardMaterial({
          color: 0x08131d, emissive: new THREE.Color(a.color), emissiveIntensity: 0.16,
          metalness: 0.7, roughness: 0.34, transparent: true, opacity: 0.94
        })
      );
      base.position.y = 0.05;
      g.add(base);

      var rim = new THREE.Mesh(
        new THREE.TorusGeometry(0.72, 0.012, 4, 6),
        new THREE.MeshBasicMaterial({ color: a.color, transparent: true, opacity: 0.72, blending: THREE.AdditiveBlending, depthWrite: false })
      );
      rim.rotation.x = Math.PI / 2;
      rim.position.y = 0.115;
      g.add(rim);

      var halo = new THREE.Mesh(
        new THREE.RingGeometry(0.76, 0.98, 40),
        new THREE.MeshBasicMaterial({ color: a.color, transparent: true, opacity: 0.16, side: THREE.DoubleSide, blending: THREE.AdditiveBlending, depthWrite: false })
      );
      halo.rotation.x = -Math.PI / 2;
      halo.position.y = 0.012;
      g.add(halo);

      var beam = new THREE.Mesh(
        new THREE.CylinderGeometry(0.26, 0.52, 1.55, 18, 1, true),
        new THREE.MeshBasicMaterial({ color: a.color, transparent: true, opacity: 0.10, side: THREE.DoubleSide, blending: THREE.AdditiveBlending, depthWrite: false })
      );
      beam.position.y = 0.92;
      g.add(beam);

      var totem = new THREE.Mesh(
        new THREE.OctahedronGeometry(0.24, 0),
        new THREE.MeshBasicMaterial({ color: a.color, transparent: true, opacity: 0.92 })
      );
      totem.position.y = 1.18;
      g.add(totem);

      var crown = new THREE.Mesh(
        new THREE.TorusGeometry(0.34, 0.008, 3, 40),
        new THREE.MeshBasicMaterial({ color: a.color, transparent: true, opacity: 0.5, blending: THREE.AdditiveBlending, depthWrite: false })
      );
      crown.rotation.x = Math.PI / 2;
      crown.position.y = 1.18;
      g.add(crown);

      var badge = makeBadge(a);
      badge.sprite.position.set(0, 2.28, 0);
      g.add(badge.sprite);

      var pick = new THREE.Mesh(
        new THREE.CylinderGeometry(0.86, 0.86, 2.5, 8),
        new THREE.MeshBasicMaterial({ transparent: true, opacity: 0, depthWrite: false })
      );
      pick.position.y = 1.25;
      pick.userData.seat = i;
      g.add(pick);

      var seat = {
        i: i, key: a.key, def: a, group: g, base: base, rim: rim, halo: halo,
        beam: beam, totem: totem, crown: crown, badge: badge, pick: pick,
        ang: ang, sig: "", phase: Math.random() * Math.PI * 2
      };

      /* 뮤즈 데스크만의 표식 — 방송국 컨페티 */
      if (a.key === "muse") {
        var cn = 56, carr = new Float32Array(cn * 3), ccol = new Float32Array(cn * 3);
        var palette = [0xff7aa8, 0x5fe7ff, 0xffc46b, 0xa78bfa, 0x7bf2c0];
        for (var ci = 0; ci < cn; ci++) {
          var cr = 0.32 + Math.random() * 0.52;
          var ca = Math.random() * Math.PI * 2;
          carr[ci * 3] = Math.cos(ca) * cr;
          carr[ci * 3 + 1] = -0.55 + Math.random() * 1.5;
          carr[ci * 3 + 2] = Math.sin(ca) * cr;
          var col = new THREE.Color(palette[ci % palette.length]);
          ccol[ci * 3] = col.r; ccol[ci * 3 + 1] = col.g; ccol[ci * 3 + 2] = col.b;
        }
        var cgeo = new THREE.BufferGeometry();
        cgeo.setAttribute("position", new THREE.BufferAttribute(carr, 3));
        cgeo.setAttribute("color", new THREE.BufferAttribute(ccol, 3));
        var cpts = new THREE.Points(cgeo, new THREE.PointsMaterial({
          size: 0.07, vertexColors: true, transparent: true, opacity: 0.9,
          blending: THREE.AdditiveBlending, depthWrite: false, sizeAttenuation: true
        }));
        cpts.position.y = 1.9;
        g.add(cpts);
        seat.confetti = cpts;
      }
      g.userData.seat = seat;
      seats.push(seat);
    });
  }

  function buildStreams() {
    ROSTER.forEach(function (a, i) {
      var n = 44;
      var arr = new Float32Array(n * 3);
      var g = new THREE.BufferGeometry();
      g.setAttribute("position", new THREE.BufferAttribute(arr, 3));
      var mat = new THREE.PointsMaterial({
        color: a.color, size: 0.075, transparent: true, opacity: 0,
        blending: THREE.AdditiveBlending, depthWrite: false, sizeAttenuation: true
      });
      var pts = new THREE.Points(g, mat);
      world.add(pts);
      var lgeo = new THREE.BufferGeometry();
      lgeo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(30 * 3), 3));
      var line = new THREE.Line(lgeo, new THREE.LineBasicMaterial({
        color: a.color, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false
      }));
      world.add(line);
      streams.push({ pts: pts, geo: g, mat: mat, arr: arr, n: n, line: line, lgeo: lgeo, phase: i * 0.37 });
    });
  }

  function seatPos(i) {
    var s = seats[i];
    return new THREE.Vector3(s.group.position.x, 0, s.group.position.z);
  }

  /* ============================================================
     홀로그램 캐릭터 6명 (말랑이 노하우 #9)
     - idle   → 무대를 돌아다닌다
     - running → 책상으로 가서 노트북을 두드린다
     - done   → 폴짝 뛴다
     - blocked → 흔들리며 곤란해한다
     돌아다니기/춤추기/쉬기(행동)는 사용자가 고르고 서버에 저장된다.
     ============================================================ */
  function buildWalkers() {
    seats.forEach(function (s, i) {
      var a = s.def;
      var g = new THREE.Group();
      var bodyMat = new THREE.MeshStandardMaterial({
        color: 0x08131d, emissive: new THREE.Color(a.color), emissiveIntensity: 0.55,
        metalness: 0.25, roughness: 0.5, transparent: true, opacity: 0.92
      });
      var torso = new THREE.Mesh(new THREE.CapsuleGeometry(0.105, 0.24, 4, 10), bodyMat);
      torso.position.y = 0.44;
      g.add(torso);
      var head = new THREE.Mesh(new THREE.SphereGeometry(0.10, 14, 10),
        new THREE.MeshBasicMaterial({ color: a.color, transparent: true, opacity: 0.95 }));
      head.position.y = 0.74;
      g.add(head);
      var visor = new THREE.Mesh(new THREE.BoxGeometry(0.10, 0.022, 0.014),
        new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.8 }));
      visor.position.set(0, 0.745, 0.088);
      g.add(visor);
      var foot = new THREE.Mesh(new THREE.TorusGeometry(0.15, 0.010, 3, 24),
        new THREE.MeshBasicMaterial({ color: a.color, transparent: true, opacity: 0.55,
          blending: THREE.AdditiveBlending, depthWrite: false }));
      foot.rotation.x = Math.PI / 2;
      foot.position.y = 0.02;
      g.add(foot);
      var halo = new THREE.Sprite(new THREE.SpriteMaterial({
        map: glowTexture(), color: a.color, transparent: true, opacity: 0.32,
        blending: THREE.AdditiveBlending, depthWrite: false
      }));
      halo.scale.set(0.85, 0.85, 1);
      halo.position.y = 0.5;
      g.add(halo);
      /* 노트북 — running 일 때만 켜진다 */
      var laptop = new THREE.Mesh(new THREE.BoxGeometry(0.20, 0.012, 0.14),
        new THREE.MeshBasicMaterial({ color: a.color, transparent: true, opacity: 0.55,
          blending: THREE.AdditiveBlending, depthWrite: false }));
      laptop.position.set(0, 0.30, 0.17);
      laptop.rotation.x = -0.55;
      laptop.visible = false;
      g.add(laptop);

      var home = new THREE.Vector3(s.group.position.x * 0.80, 0, s.group.position.z * 0.80);
      g.position.copy(home);
      world.add(g);
      walkers.push({
        key: a.key, def: a, group: g, torso: torso, head: head, visor: visor, halo: halo,
        laptop: laptop, home: home, pos: home.clone(), target: home.clone(),
        nextAt: 0, jumpAt: 0, spinAt: 0, phase: Math.random() * Math.PI * 2,
        stateCls: "idle", walking: false
      });
    });
  }

  function walkerOf(key) {
    for (var i = 0; i < walkers.length; i++) if (walkers[i].key === key) return walkers[i];
    return null;
  }

  function pickRoamTarget(w, t) {
    var ang = Math.random() * Math.PI * 2;
    var rad = 1.15 + Math.random() * 1.55;
    w.target.set(Math.cos(ang) * rad, 0, Math.sin(ang) * rad);
    w.nextAt = t + 3.2 + Math.random() * 3.4;
  }

  function stepWalkers(dt, t) {
    var mode = state.action;   /* roam | dance | rest */
    walkers.forEach(function (w, idx) {
      var v = state.views[idx] || { cls: "idle" };
      var cls = v.cls || "idle";
      if (cls === "off") cls = "idle";
      var bob = 0, lean = 0, shake = 0, extraY = 0;

      /* 목표 정하기 */
      if (cls === "run" || mode === "rest") {
        w.target.copy(w.home);
        w.walking = false;
      } else if (mode === "dance" || cls === "block") {
        if (w.target.distanceTo(w.home) > 0.05) w.target.copy(w.home);
        w.walking = false;
      } else {
        if (w.walking && w.pos.distanceTo(w.target) < 0.12) w.walking = false;
        if (!w.walking && t > w.nextAt) { pickRoamTarget(w, t); w.walking = true; }
      }

      /* 이동 */
      var dx = w.target.x - w.pos.x, dz = w.target.z - w.pos.z;
      var dist = Math.hypot(dx, dz);
      var speed = cls === "run" ? 3.4 : 0.62;
      if (dist > 0.015) {
        var step = Math.min(dist, speed * dt);
        w.pos.x += (dx / dist) * step;
        w.pos.z += (dz / dist) * step;
        w.group.rotation.y = Math.atan2(dx, dz);
        w.walking = w.walking || dist > 0.25;
        bob = Math.sin(t * 9 + w.phase) * 0.035;
      }

      /* 상태별 동작 — 움직임이 곷 장식이 아니라 상태 표시다 */
      if (cls === "run") {
        /* 책상 앞에서 타이핑: 앞으로 숙이고 빠른 잔떨림 */
        lean = 0.16;
        extraY = Math.sin(t * 22 + w.phase) * 0.012;
        bob = 0;
      } else if (cls === "done") {
        /* 폴짝 점프 — 1.1초짜리 회전 점프를 되풀이 */
        if (!w.jumpAt || t - w.jumpAt > 1.1) w.jumpAt = t;
        var k = (t - w.jumpAt) / 1.1;
        extraY = Math.max(0, Math.sin(k * Math.PI * 2)) * 0.30 * (1 - k * 0.55);
        w.group.rotation.y += dt * 5;
      } else if (cls === "block") {
        shake = Math.sin(t * 19 + w.phase) * 0.09;
        extraY = -0.02 + Math.sin(t * 4 + w.phase) * 0.01;
      } else if (mode === "dance") {
        extraY = Math.abs(Math.sin(t * 5.2 + w.phase)) * 0.16;
        w.group.rotation.y += dt * 2.4;
      } else if (mode === "rest") {
        extraY = -0.05 + Math.sin(t * 1.2 + w.phase) * 0.012;
      } else {
        /* idle — 무대 산책(돌아다니기) */
        extraY = Math.sin(t * 2.2 + w.phase) * 0.012;
      }

      w.group.position.set(w.pos.x, extraY, w.pos.z);
      w.torso.rotation.x = lean + (shake ? shake * 0.4 : 0);
      w.head.position.y = 0.74 + (cls === "run" ? Math.sin(t * 11 + w.phase) * 0.006 : 0);
      w.group.rotation.z = shake;
      w.halo.material.opacity = 0.20 + (cls === "run" ? 0.26 : 0) + Math.sin(t * 2.4 + w.phase) * 0.05;
      w.laptop.visible = cls === "run";
      if (w.laptop.visible) w.laptop.material.opacity = 0.38 + Math.abs(Math.sin(t * 9)) * 0.4;
      var clsSig = cls + "|" + mode + "|" + (Math.round(t * 10) % 4);
      void clsSig;
    });
  }

  /* ---------- 회의 종료 컨페티 (무대 + 화면) ---------- */
  function confetti3D() {
    if (!state.ready || state.fallback) return;
    var pal = [0xFFC46B, 0x5FE7FF, 0xFF8FBF, 0xA78BFA, 0x7BF2C0, 0xFF8F70];
    var n = 150;
    var arr = new Float32Array(n * 3), col = new Float32Array(n * 3), vel = [];
    for (var i = 0; i < n; i++) {
      arr[i * 3] = (Math.random() - 0.5) * 4.4;
      arr[i * 3 + 1] = 2.6 + Math.random() * 1.6;
      arr[i * 3 + 2] = (Math.random() - 0.5) * 4.4;
      var c = new THREE.Color(pal[i % pal.length]);
      col[i * 3] = c.r; col[i * 3 + 1] = c.g; col[i * 3 + 2] = c.b;
      vel.push([(Math.random() - 0.5) * 2.6, 1.2 + Math.random() * 2.4, (Math.random() - 0.5) * 2.6]);
    }
    var g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(arr, 3));
    g.setAttribute("color", new THREE.BufferAttribute(col, 3));
    var pts = new THREE.Points(g, new THREE.PointsMaterial({
      size: 0.11, vertexColors: true, transparent: true, opacity: 1,
      blending: THREE.AdditiveBlending, depthWrite: false, sizeAttenuation: true
    }));
    world.add(pts);
    bursts.push({ pts: pts, geo: g, arr: arr, vel: vel, life: 2.6, n: n });
  }
  function stepBursts(dt) {
    for (var i = bursts.length - 1; i >= 0; i--) {
      var b = bursts[i];
      b.life -= dt;
      for (var k = 0; k < b.n; k++) {
        b.vel[k][1] -= 6.2 * dt;
        if (b.vel[k][1] < -2.2) b.vel[k][1] = -2.2;
        b.arr[k * 3] += b.vel[k][0] * dt;
        b.arr[k * 3 + 1] += b.vel[k][1] * dt;
        b.arr[k * 3 + 2] += b.vel[k][2] * dt;
      }
      b.geo.attributes.position.needsUpdate = true;
      b.pts.material.opacity = Math.max(0, Math.min(1, b.life / 2.2));
      if (b.life <= 0) {
        world.remove(b.pts);
        b.geo.dispose(); b.pts.material.dispose();
        bursts.splice(i, 1);
      }
    }
  }
  function confettiDOM() {
    var box = $("confetti");
    if (!box) return;
    try {
      if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    } catch (e) {}
    var colors = ["#FFC46B", "#5FE7FF", "#FF8FBF", "#A78BFA", "#7BF2C0", "#FF8F70"];
    box.innerHTML = "";
    box.hidden = false;
    for (var i = 0; i < 44; i++) {
      var s = document.createElement("i");
      s.style.left = (Math.random() * 100).toFixed(2) + "vw";
      s.style.background = colors[i % colors.length];
      s.style.setProperty("--dx", ((Math.random() - 0.5) * 32).toFixed(1) + "vw");
      s.style.setProperty("--rot", Math.round(360 + Math.random() * 720) + "deg");
      s.style.animationDuration = (1.7 + Math.random() * 1.3).toFixed(2) + "s";
      s.style.animationDelay = (Math.random() * 0.35).toFixed(2) + "s";
      box.appendChild(s);
    }
    clearTimeout(confettiTimer);
    confettiTimer = setTimeout(function () {
      box.hidden = true;
      box.innerHTML = "";
    }, 3300);
  }
  function cheer() {
    confettiDOM();
    confetti3D();
    var st = $("stage");
    if (st) {
      st.classList.add("cheer");
      clearTimeout(cheerTimer);
      cheerTimer = setTimeout(function () { st.classList.remove("cheer"); }, 1400);
    }
  }
  function checkJobEnd() {
    var j = state.job;
    var now = { running: !!(j && j.running), ok: Number(j && j.ok) || 0 };
    if (LAST_JOB && LAST_JOB.running && !now.running && (now.ok > 0 || LAST_JOB.ok > 0)) cheer();
    LAST_JOB = now;
  }

  function applyEnv(id) {
    var e = ENVS[id] || ENVS.jarvis;
    state.env = id in ENVS ? id : "jarvis";
    var st = $("stage");
    if (st) st.setAttribute("data-env", state.env);
    var btns = document.querySelectorAll("#holoEnv button");
    Array.prototype.forEach.call(btns, function (b) {
      b.classList.toggle("on", b.getAttribute("data-env") === state.env);
    });
    body.style.setProperty("--holo", e.css);
    body.style.setProperty("--holo-rgb", hexRgb(e.css));
    var nodes = $("holoNodeHint");
    void nodes;
    if (!state.ready || !scene) return;
    scene.background = new THREE.Color(e.bg);
    if (scene.fog) { scene.fog.color.setHex(e.bg); scene.fog.density = e.fog; }
    if (floorGrid) floorGrid.material.color.setHex(e.grid);
    if (stars) stars.material.color.setHex(e.star);
    [coreWire, coreInner, coreShell, coreDust].forEach(function (m) {
      if (m && m.material && m.material.color) m.material.color.setHex(e.core);
    });
    orbitRings.forEach(function (r) { if (r.material) r.material.color.setHex(e.core); });
    if (coreGlow) coreGlow.material.color.setHex(e.core);
    if (scene.userData.coreLight) scene.userData.coreLight.color.setHex(e.core);
    coreGroup.userData.base = e.beam;
    seats.forEach(function (s) { s.beam.material.opacity = e.beam * 0.7; });
  }
  function hexRgb(hex) {
    var h = String(hex || "#5FE7FF").replace("#", "");
    var n = parseInt(h, 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255].join(",");
  }

  function resize() {
    if (state.fallback) return draw2DResize();
    if (!state.ready || !renderer) return;
    var el = $("holo");
    if (!el) return;
    var w = el.clientWidth || 360, h = el.clientHeight || 420;
    if (w < 2 || h < 2) return;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    /* 넓은 창에서는 방이 작아 보이지 않게 시야를 좁힌다 */
    if (camera.fov !== (camera.aspect > 1.2 ? 32 : 48)) {
      camera.fov = camera.aspect > 1.2 ? 32 : 48;
    }
    camera.updateProjectionMatrix();
  }

  function resetView(animate) {
    camGoal.theta = 0.12; camGoal.phi = 1.02; camGoal.radius = 12.9;
    camGoal.tx = 0; camGoal.ty = 1.55; camGoal.tz = 0;
    if (!animate) { cam.theta = camGoal.theta; cam.phi = camGoal.phi; cam.radius = camGoal.radius; cam.tx = 0; cam.ty = 1.55; cam.tz = 0; }
    if (state.fallback) draw2D();
  }
  function focusSeat(key) {
    var s = null;
    for (var i = 0; i < seats.length; i++) if (seats[i].key === key) { s = seats[i]; break; }
    if (!s) return;
    camGoal.theta = s.ang;
    camGoal.phi = 1.0;
    camGoal.radius = 7.9;
    camGoal.tx = s.group.position.x * 0.95;
    camGoal.ty = 0.85;
    camGoal.tz = s.group.position.z * 0.95;
  }
  function zoom(f) {
    camGoal.radius = clamp(camGoal.radius * f, 5.2, 17);
    if (!state.ready) return;
  }

  function pickAt(clientX, clientY) {
    if (!state.ready || state.fallback) return null;
    var rect = $("holoCanvas").getBoundingClientRect();
    var nx = ((clientX - rect.left) / rect.width) * 2 - 1;
    var ny = -((clientY - rect.top) / rect.height) * 2 + 1;
    var ray = new THREE.Raycaster();
    ray.setFromCamera(new THREE.Vector2(nx, ny), camera);
    var objs = seats.map(function (s) { return s.pick; });
    var hits = ray.intersectObjects(objs, false);
    if (hits.length) return seats[hits[0].object.userData.seat].key;
    return null;
  }

  /* ---- 입력 (iOS WKWebView 터치/핀치 + 데스크톱 마우스 분리) ---- */
  var drag = null, pinch0 = 0, lastTouch = null;
  function isHudCtrl(target) {
    return target && target.closest && !!target.closest("button,a,.holo-sheet");
  }
  function bindInput() {
    var el = $("holo"), cvs = $("holoCanvas");
    if (!el) return;

    function tDist(t0, t1) {
      return Math.hypot(t0.clientX - t1.clientX, t0.clientY - t1.clientY);
    }

    el.addEventListener("touchstart", function (e) {
      if (isHudCtrl(e.target)) return;
      e.preventDefault();
      var ts = e.touches;
      if (ts.length === 1) {
        pinch0 = 0;
        lastTouch = { x: ts[0].clientX, y: ts[0].clientY };
        drag = { x: ts[0].clientX, y: ts[0].clientY, t: Date.now(), moved: 0 };
      } else if (ts.length >= 2) {
        drag = null;
        pinch0 = tDist(ts[0], ts[1]);
      }
    }, { passive: false });

    el.addEventListener("touchmove", function (e) {
      if (!drag && !pinch0) return;
      e.preventDefault();
      var ts = e.touches;
      if (ts.length >= 2) {
        var d = tDist(ts[0], ts[1]);
        if (pinch0 > 0) camGoal.radius = clamp(camGoal.radius * (pinch0 / Math.max(20, d)), 5.2, 17);
        pinch0 = d;
        return;
      }
      if (ts.length === 1 && drag) {
        var cx = ts[0].clientX, cy = ts[0].clientY;
        var dx = cx - drag.x, dy = cy - drag.y;
        drag.moved += Math.abs(dx) + Math.abs(dy);
        camGoal.theta -= dx * 0.0068;
        camGoal.phi = clamp(camGoal.phi - dy * 0.0046, 0.52, 1.40);
        drag.x = cx; drag.y = cy;
        lastTouch = { x: cx, y: cy };
      }
    }, { passive: false });

    el.addEventListener("touchend", function (e) {
      var ts = e.touches;
      if (ts.length === 1) {
        pinch0 = 0;
        drag = { x: ts[0].clientX, y: ts[0].clientY, t: Date.now(), moved: 99 };
        return;
      }
      if (ts.length === 0) {
        pinch0 = 0;
        if (drag && drag.moved < 12 && Date.now() - drag.t < 350 && lastTouch) {
          select(pickAt(lastTouch.x, lastTouch.y));
        }
        if (drag && drag.moved >= 12) queueCamSave();
        drag = null;
        queueCamSave();
      }
    }, { passive: false });

    el.addEventListener("touchcancel", function () {
      pinch0 = 0; drag = null;
    }, { passive: false });

    /* 데스크톱/마우스 전용 */
    var mDrag = null;
    el.addEventListener("mousedown", function (e) {
      if (e.button !== 0 || isHudCtrl(e.target)) return;
      mDrag = { x: e.clientX, y: e.clientY, t: Date.now(), moved: 0 };
    });
    window.addEventListener("mousemove", function (e) {
      if (!mDrag) return;
      var dx = e.clientX - mDrag.x, dy = e.clientY - mDrag.y;
      mDrag.moved += Math.abs(dx) + Math.abs(dy);
      camGoal.theta -= dx * 0.0062;
      camGoal.phi = clamp(camGoal.phi - dy * 0.0042, 0.52, 1.40);
      mDrag.x = e.clientX; mDrag.y = e.clientY;
    });
    window.addEventListener("mouseup", function (e) {
      if (!mDrag) return;
      var was = mDrag; mDrag = null;
      if (was.moved < 12 && Date.now() - was.t < 320) select(pickAt(e.clientX, e.clientY));
      else queueCamSave();
    });

    el.addEventListener("wheel", function (e) {
      if (isHudCtrl(e.target)) return;
      e.preventDefault();
      camGoal.radius = clamp(camGoal.radius * (1 + (e.deltaY > 0 ? 0.08 : -0.08)), 5.2, 17);
      queueCamSave();
    }, { passive: false });
  }

  /* ---- 매 프레임 ---- */
  var tickSig = 0;
  function chefPaused() { return !!(document.body && document.body.classList.contains("chef-on")); }
  function loop() {
    /* 총괄셰프 화면이 떠 있는 동안은 3D 무대를 아예 멈춘다 — 숨은 캔버스가 GPU를 쓰지 않게 */
    if (chefPaused()) { raf = 0; return; }
    raf = requestAnimationFrame(loop);
    var now = performance.now();
    var dt = Math.min(0.05, (now - tPrev) / 1000 || 0.016);
    tPrev = now;
    if (document.hidden || state.tab !== "ops" || !state.ready || state.fallback) return;
    /* 검객 작업실 테마가 켜져 있으면 3D 루프를 쉰다 — 캔버스 2D 무대만 돈다(발열·프레임 예산) */
    if (window.KEN && window.KEN.active) return;
    tAcc += dt;

    cam.theta += (camGoal.theta - cam.theta) * 0.10;
    cam.phi += (camGoal.phi - cam.phi) * 0.10;
    cam.radius += (camGoal.radius - cam.radius) * 0.10;
    cam.tx += (camGoal.tx - cam.tx) * 0.10;
    cam.ty += (camGoal.ty - cam.ty) * 0.10;
    cam.tz += (camGoal.tz - cam.tz) * 0.10;
    camera.position.set(
      cam.tx + cam.radius * Math.sin(cam.phi) * Math.sin(cam.theta),
      cam.ty + cam.radius * Math.cos(cam.phi),
      cam.tz + cam.radius * Math.sin(cam.phi) * Math.cos(cam.theta)
    );
    camera.lookAt(cam.tx, cam.ty, cam.tz);

    var running = 0;
    for (var i = 0; i < state.views.length; i++) if (state.views[i].cls === "run") running++;
    var rush = running ? 1 : 0;

    coreWire.rotation.y += dt * (0.26 + rush * 0.24);
    coreWire.rotation.x += dt * 0.06;
    coreInner.rotation.y -= dt * (0.42 + rush * 0.3);
    coreInner.rotation.z += dt * 0.12;
    coreShell.rotation.y += dt * 0.05;
    coreDust.rotation.y -= dt * 0.08;
    orbitRings.forEach(function (r, k) {
      r.rotation.z += dt * (0.18 + k * 0.10) * (k % 2 ? -1 : 1);
    });
    var pulse = 1 + Math.sin(tAcc * 1.7) * 0.018 + rush * Math.sin(tAcc * 5.2) * 0.012;
    coreGroup.scale.setScalar(pulse);
    coreGlow.material.opacity = 0.42 + Math.sin(tAcc * 2.1) * 0.08 + rush * 0.10;

    /* 좌석 */
    var second = Math.floor(now / 1000);
    if (second !== tickSig) { tickSig = second; paintHud(); }

    seats.forEach(function (s, idx) {
      var v = state.views[idx] || { cls: "idle", label: "대기", line: "IDLE" };
      var isRun = v.cls === "run";
      var breathe = Math.sin(tAcc * 1.5 + s.phase);
      s.totem.position.y = 1.18 + breathe * (isRun ? 0.075 : 0.035);
      s.totem.rotation.y += dt * (isRun ? 1.5 : 0.45);
      s.totem.material.opacity = isRun ? 0.95 : 0.6 + (v.cls === "idle" ? 0.08 * breathe : 0);
      s.crown.position.y = s.totem.position.y;
      s.crown.rotation.z += dt * (isRun ? 1.1 : 0.3);
      if (s.confetti) {
        s.confetti.rotation.y += dt * (isRun ? 1.6 : 0.7);
        s.confetti.position.y = 1.9 + Math.sin(tAcc * 1.15 + s.phase) * 0.10;
      }
      s.beam.material.opacity = (isRun ? 0.24 : 0.085) + (isRun ? Math.sin(tAcc * 3 + s.phase) * 0.05 : 0);
      s.halo.material.opacity = isRun ? 0.34 + Math.sin(tAcc * 3.2 + s.phase) * 0.10 : (v.cls === "off" ? 0.05 : 0.13);
      s.rim.material.opacity = v.cls === "off" ? 0.22 : isRun ? 0.95 : 0.6;
      s.base.material.emissiveIntensity = isRun ? 0.34 : 0.12;
      var kind = (state.job && state.job.kind) ? state.job.kind : "작업";
      var line2;
      if (isRun) line2 = (v.key === "mungchi" ? "지휘" : kind) + " " + Math.round(elapsedOf(v)) + "초";
      else if (v.cls === "done") line2 = v.key === "muse" ? "연결됨" : "완료";
      else if (v.cls === "block") line2 = "막힘";
      else if (v.cls === "off") line2 = "폰 단독";
      else line2 = "대기";
      s.badge.draw(v.emoji + " " + v.name, line2, v.hex, isRun);
    });

    /* 데이터 스트림 */
    var core = new THREE.Vector3(0, 1.95, 0);
    seats.forEach(function (s, idx) {
      var st = streams[idx];
      var v = state.views[idx] || {};
      var isRun = v.cls === "run";
      var target = isRun ? 0.95 : (v.cls === "done" ? 0.22 : 0);
      st.mat.opacity += (target - st.mat.opacity) * Math.min(1, dt * 4);
      st.line.material.opacity = st.mat.opacity * 0.22;
      var p0 = new THREE.Vector3(s.group.position.x, 1.55, s.group.position.z);
      var mid = new THREE.Vector3().addVectors(p0, core).multiplyScalar(0.5);
      mid.y += 1.35;
      mid.x *= 1.05; mid.z *= 1.05;
      for (var k = 0; k < st.n; k++) {
        var u = ((k / st.n) + (tAcc * (0.38 + idx * 0.012)) + st.phase) % 1;
        var a1 = (1 - u) * (1 - u), b1 = 2 * (1 - u) * u, c1 = u * u;
        st.arr[k * 3] = a1 * p0.x + b1 * mid.x + c1 * core.x;
        st.arr[k * 3 + 1] = a1 * p0.y + b1 * mid.y + c1 * core.y;
        st.arr[k * 3 + 2] = a1 * p0.z + b1 * mid.z + c1 * core.z;
      }
      st.geo.attributes.position.needsUpdate = true;
      if (st.mat.opacity > 0.02) {
        var lp = st.lgeo.attributes.position.array;
        for (var m = 0; m < 30; m++) {
          var uu = m / 29;
          var aa = (1 - uu) * (1 - uu), bb = 2 * (1 - uu) * uu, cc = uu * uu;
          lp[m * 3] = aa * p0.x + bb * mid.x + cc * core.x;
          lp[m * 3 + 1] = aa * p0.y + bb * mid.y + cc * core.y;
          lp[m * 3 + 2] = aa * p0.z + bb * mid.z + cc * core.z;
        }
        st.lgeo.attributes.position.needsUpdate = true;
      }
      st.pts.visible = st.mat.opacity > 0.02;
      st.line.visible = st.mat.opacity > 0.02;
    });

    /* 선택 링 */
    if (state.sel) {
      var si = -1;
      for (var q = 0; q < seats.length; q++) if (seats[q].key === state.sel) si = q;
      if (si >= 0) {
        var sp = seats[si].group.position;
        selRing.position.set(sp.x, 0.03, sp.z);
        selRing.material.opacity = 0.5 + Math.sin(tAcc * 3) * 0.22;
        selRing.rotation.z += dt * 0.6;
      }
    } else {
      selRing.material.opacity *= 0.9;
    }

    /* 캐릭터 6명 · 컨페티 */
    stepWalkers(dt, tAcc);
    stepBursts(dt);

    if (stars) stars.rotation.y += dt * 0.006;
    renderer.render(scene, camera);
  }

  /* ============================================================
     2D 폴백
     ============================================================ */
  var fbCtx = null, fbW = 0, fbH = 0, fbSel = null, fbDpr = 1;

  /* 2D 폴백 사유 한 줄 — diag.reason(초기화 실패 이유)을 짧게 줄인다. */
  function fallbackWhy() {
    var r = (diag && diag.reason) || "";
    if (!r && diag && diag.attempts && diag.attempts.length) {
      r = String(diag.attempts[diag.attempts.length - 1] || "");
    }
    return String(r || "").replace(/\s+/g, " ").trim();
  }

  /* 2D 폴백에서 3D로 한 번 다시 올라가 본다 — 모드를 오가거나 화면을 다시 열었을 때
     iOS가 WebGL을 돌려주는 경우가 있다. 무한 루프 방지: 60초 쿨다운, 성공하면 초기화. */
  var retry3DAt = 0;
  function retry3D() {
    var now = Date.now();
    if (!state.fallback) return;
    if (now - retry3DAt < 60000) return;
    retry3DAt = now;
    try { if (!THREE) THREE = window.THREE; } catch (e) {}
    if (!THREE || !$("holoCanvas")) return;   /* three·캔버스가 없으면 2D 유지 */
    diag.attempts.push("retry#mode");
    state.fallback = false;                    /* startFallback이 다시 내려올 수 있게 먼저 푼다 */
    try {
      buildScene();
    } catch (e) {
      diag.reason = "retry — " + ((e && e.message) || e);
      try { startFallback(); } catch (e2) {}
    }
    if (state.ready && !state.fallback) {
      retry3DAt = 0;                           /* 살아났으면 다음 실패에 바로 다시 시도 */
      var c = $("holoCanvas"), f = $("holoFallback");
      if (c) c.hidden = false;
      if (f) f.hidden = true;
      if (!raf) { tPrev = 0; raf = requestAnimationFrame(loop); }
    }
  }
  function startFallback() {
    if (state.fallback) return;
    state.fallback = true;
    try { if (raf) { cancelAnimationFrame(raf); raf = 0; } } catch (e) {}
    /* 3D 쪽 GPU 자원은 놓아준다 (iOS 메모리·컨텍스트 예산에 도움) */
    if (renderer || scene) { try { teardown3D(); } catch (e) {} }
    var c = $("holoCanvas"), f = $("holoFallback");
    if (c) c.hidden = true;
    if (f) f.hidden = false;
    fbCtx = f ? f.getContext("2d") : null;
    draw2DResize();
    if (f && !f.__fbTap) {
      f.__fbTap = 1;
      f.addEventListener("pointerup", function (e) {
        var r = f.getBoundingClientRect();
        fbTap(e.clientX - r.left, e.clientY - r.top);
      });
    }
    draw2D();
  }
  function draw2DResize() {
    var f = $("holoFallback");
    if (!f) return;
    var el = $("holo");
    var dpr = Math.min(window.devicePixelRatio || 1, 2);
    fbDpr = dpr;
    fbW = (el && el.clientWidth) || 360; fbH = (el && el.clientHeight) || 420;
    if (fbW < 2) fbW = 360;
    if (fbH < 2) fbH = 420;
    f.width = Math.round(fbW * dpr); f.height = Math.round(fbH * dpr);
    f.style.width = fbW + "px"; f.style.height = fbH + "px";
    if (fcCtx(f)) fbCtx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }
  function fcCtx(f) { fbCtx = f.getContext("2d"); return !!fbCtx; }
  function fbLayout() {
    var cx = fbW / 2, cy = fbH * 0.545;
    var rx = Math.min(fbW * 0.355, 155), ry = rx * 0.60;
    return { cx: cx, cy: cy, rx: rx, ry: ry, u: Math.min(fbW / 13.5, fbH / 10.5) };
  }
  /* 좌석 배치 — 그리기와 탭 판정이 같은 좌표를 쓰도록 한 곳에서 계산 */
  function fbSeats(L) {
    return state.views.map(function (v, i) {
      var ang = i * (Math.PI / 3) - Math.PI / 6 + 0.4;
      return { v: v, i: i, ang: ang,
               px: L.cx + Math.sin(ang) * L.rx,
               py: L.cy + Math.cos(ang) * L.ry };
    });
  }
  function fbTap(x, y) {
    var L = fbLayout(), list = fbSeats(L);
    var best = null, bd = 1e9;
    list.forEach(function (s) {
      var d = Math.hypot(x - s.px, y - (s.py + 10));
      if (d < bd) { bd = d; best = s.v.key; }
    });
    if (bd < 54) { fbSel = best; select(best); }
  }

  /* 아이소메트릭 바닥 격자 — 3D 바닥을 옆에서 본 느낌 */
  function isoPt(cx, cy, i, j, u) {
    return { x: cx + (i - j) * u * 0.74, y: cy + (i + j) * u * 0.40 };
  }
  function drawIsoFloor(g, L, rgb) {
    var u = L.u, N = 7, baseY = L.cy + u * 0.55;
    for (var j = -N; j <= N; j++) {
      for (var i = -N; i <= N; i++) {
        var d = (Math.abs(i) + Math.abs(j)) / (2 * N);
        if (d > 1) continue;
        var a = 0.34 * Math.pow(1 - d, 1.5);
        if (a < 0.006) continue;
        g.strokeStyle = "rgba(" + rgb + "," + a.toFixed(3) + ")";
        g.lineWidth = 1;
        var p0 = isoPt(L.cx, baseY, i, j, u);
        var p1 = isoPt(L.cx, baseY, i + 1, j, u);
        var p2 = isoPt(L.cx, baseY, i, j + 1, u);
        g.beginPath(); g.moveTo(p0.x, p0.y); g.lineTo(p1.x, p1.y); g.stroke();
        g.beginPath(); g.moveTo(p0.x, p0.y); g.lineTo(p2.x, p2.y); g.stroke();
      }
    }
    /* 중앙 원형 패드 */
    g.strokeStyle = "rgba(" + rgb + ",.42)"; g.lineWidth = 1.4;
    g.beginPath(); g.ellipse(L.cx, L.cy + u * 0.2, u * 2.1, u * 0.86, 0, 0, Math.PI * 2); g.stroke();
    g.globalAlpha = 0.5;
    g.beginPath(); g.ellipse(L.cx, L.cy + u * 0.2, u * 1.4, u * 0.58, 0, 0, Math.PI * 2); g.stroke();
    g.globalAlpha = 1;
  }

  function drawCore2D(g, L, rgb, t) {
    var pr = Math.max(16, Math.min(fbW, fbH) * 0.055);
    var cy = L.cy - pr * 0.35;

    /* 바닥에 떨어지는 빛 — 타원 발광 */
    var pad = g.createRadialGradient(L.cx, L.cy + pr * 0.7, 2, L.cx, L.cy + pr * 0.7, pr * 3.4);
    pad.addColorStop(0, "rgba(" + rgb + ",.40)");
    pad.addColorStop(0.5, "rgba(" + rgb + ",.13)");
    pad.addColorStop(1, "rgba(" + rgb + ",0)");
    g.fillStyle = pad;
    g.beginPath(); g.ellipse(L.cx, L.cy + pr * 0.7, pr * 3.1, pr * 1.1, 0, 0, Math.PI * 2); g.fill();

    /* 회전 궤도 링 3겹 */
    for (var k = 0; k < 3; k++) {
      var ph = t * (0.42 + k * 0.2) + k * 1.2;
      var rr = pr * (1.45 + k * 0.40);
      g.save();
      g.translate(L.cx, cy);
      g.rotate(Math.sin(ph * 0.6) * 0.35 + k * 0.6);
      g.strokeStyle = "rgba(" + rgb + "," + (0.46 - k * 0.11).toFixed(3) + ")";
      g.lineWidth = k === 0 ? 1.6 : 1;
      g.beginPath();
      g.ellipse(0, 0, rr, rr * (0.28 + k * 0.13), 0, 0, Math.PI * 2);
      g.stroke();
      g.restore();
    }

    /* 회전하는 다각형 외곽선 (홀로그램 구체) */
    g.save();
    g.translate(L.cx, cy);
    g.rotate(t * 0.34);
    g.strokeStyle = "rgba(" + rgb + ",.55)";
    g.lineWidth = 1.1;
    g.beginPath();
    for (var n = 0; n <= 6; n++) {
      var a = (n / 6) * Math.PI * 2;
      var px = Math.cos(a) * pr * 0.92, py = Math.sin(a) * pr * 0.92;
      if (n === 0) g.moveTo(px, py); else g.lineTo(px, py);
    }
    g.stroke();
    g.globalAlpha = 0.45;
    g.beginPath();
    for (var n2 = 0; n2 <= 6; n2++) {
      var a2 = (n2 / 6) * Math.PI * 2 + 0.52;
      var qx = Math.cos(a2) * pr * 0.6, qy = Math.sin(a2) * pr * 0.6;
      if (n2 === 0) g.moveTo(qx, qy); else g.lineTo(qx, qy);
    }
    g.stroke();
    g.restore();
    g.globalAlpha = 1;

    /* 별가루 */
    for (var s = 0; s < 16; s++) {
      var sa = t * (0.5 + (s % 5) * 0.14) + s * 0.7;
      var sr = pr * (0.75 + ((s * 37) % 100) / 100 * 1.15);
      var sx = L.cx + Math.cos(sa) * sr;
      var sy = cy + Math.sin(sa * 1.4) * sr * 0.42;
      g.fillStyle = "rgba(" + rgb + "," + (0.35 + 0.4 * Math.abs(Math.sin(sa * 2))).toFixed(2) + ")";
      g.beginPath(); g.arc(sx, sy, 1.1, 0, Math.PI * 2); g.fill();
    }

    /* 코어 글로우 */
    var pulse = 1 + Math.sin(t * 2.05) * 0.07;
    var halo = g.createRadialGradient(L.cx, cy, 1, L.cx, cy, pr * 2.5 * pulse);
    halo.addColorStop(0, "rgba(255,255,255,.97)");
    halo.addColorStop(0.18, "rgba(" + rgb + ",.92)");
    halo.addColorStop(0.48, "rgba(" + rgb + ",.30)");
    halo.addColorStop(1, "rgba(" + rgb + ",0)");
    g.fillStyle = halo;
    g.beginPath(); g.arc(L.cx, cy, pr * 2.5 * pulse, 0, Math.PI * 2); g.fill();

    /* 유리 구체 + 하이라이트 */
    g.fillStyle = "rgba(7,13,21,.62)";
    g.beginPath(); g.arc(L.cx, cy, pr, 0, Math.PI * 2); g.fill();
    g.strokeStyle = "rgba(" + rgb + ",.9)"; g.lineWidth = 1.5;
    g.beginPath(); g.arc(L.cx, cy, pr, 0, Math.PI * 2); g.stroke();
    var hi = g.createRadialGradient(L.cx - pr * 0.35, cy - pr * 0.4, 1, L.cx - pr * 0.3, cy - pr * 0.35, pr * 0.9);
    hi.addColorStop(0, "rgba(255,255,255,.55)");
    hi.addColorStop(1, "rgba(255,255,255,0)");
    g.fillStyle = hi;
    g.beginPath(); g.arc(L.cx, cy, pr, 0, Math.PI * 2); g.fill();
  }

  /* 좌석 하나 — 데스크 슬래브 + 유리 스크린 + 캐릭터 */
  function drawDesk2D(g, s, L, t) {
    var v = s.v, px = s.px, py = s.py;
    var off = v.cls === "off";
    var run = v.cls === "run";
    var hex = hexRgb(v.hex);
    var w = Math.max(34, Math.min(48, L.rx * 0.31)), h = w * 0.30;
    var back = py + h * 0.6;
    var rr = run ? 13 + Math.sin(t * 6) * 1.6 : 11.5;
    var cy = back - h * 0.85 - rr * 1.15;

    /* 바닥 그림자 */
    var sh = g.createRadialGradient(px, back + 3, 2, px, back + 3, w * 0.62);
    sh.addColorStop(0, "rgba(0,0,0,.55)");
    sh.addColorStop(1, "rgba(0,0,0,0)");
    g.fillStyle = sh;
    g.beginPath(); g.ellipse(px, back + 3, w * 0.62, h * 0.80, 0, 0, Math.PI * 2); g.fill();

    /* 데스크에서 캐릭터로 올라가는 홀로그램 콘 */
    var cone = g.createLinearGradient(0, back, 0, cy - rr);
    cone.addColorStop(0, "rgba(" + hex + "," + (off ? 0.05 : run ? 0.30 : 0.17) + ")");
    cone.addColorStop(1, "rgba(" + hex + ",0)");
    g.fillStyle = cone;
    g.beginPath();
    g.moveTo(px - w * 0.26, back - h * 0.1);
    g.lineTo(px + w * 0.26, back - h * 0.1);
    g.lineTo(px + rr * 0.92, cy + rr * 0.4);
    g.lineTo(px - rr * 0.92, cy + rr * 0.4);
    g.closePath(); g.fill();
    if (run) {
      var sy = back - ((t * 26) % Math.max(12, back - cy));
      g.fillStyle = "rgba(" + hex + ",.30)";
      g.fillRect(px - w * 0.26, sy, w * 0.52, 1.2);
    }

    /* 아이소 데스크 상판 */
    g.beginPath();
    g.moveTo(px, back - h); g.lineTo(px + w / 2, back); g.lineTo(px, back + h); g.lineTo(px - w / 2, back);
    g.closePath();
    var grd = g.createLinearGradient(px - w / 2, back - h, px + w / 2, back + h);
    grd.addColorStop(0, "rgba(32,46,62,.96)");
    grd.addColorStop(0.55, "rgba(14,22,33,.96)");
    grd.addColorStop(1, "rgba(6,11,18,.96)");
    g.fillStyle = grd; g.fill();
    g.globalAlpha = off ? 0.30 : 0.85;
    g.strokeStyle = v.hex; g.lineWidth = 1.3; g.stroke();
    g.globalAlpha = 1;

    /* 상판 안쪽 테두리 (표면감) */
    g.globalAlpha = off ? 0.10 : 0.30;
    g.lineWidth = 1;
    g.beginPath();
    g.moveTo(px, back - h * 0.66); g.lineTo(px + w * 0.32, back);
    g.lineTo(px, back + h * 0.66); g.lineTo(px - w * 0.32, back);
    g.closePath(); g.stroke();
    g.globalAlpha = 1;

    /* 코어로 이어지는 데이터 빔 */
    if (run) {
      g.strokeStyle = v.hex; g.globalAlpha = 0.30 + Math.sin(t * 5) * 0.12; g.lineWidth = 1.4;
      g.beginPath(); g.moveTo(px, cy - rr);
      g.quadraticCurveTo((px + L.cx) / 2, Math.min(py, L.cy) - 34, L.cx, L.cy - h * 0.6);
      g.stroke(); g.globalAlpha = 1;
    }

    /* 캐릭터 */
    var glow = g.createRadialGradient(px, cy, 2, px, cy, rr * 2.2);
    glow.addColorStop(0, "rgba(" + hex + "," + (off ? 0.16 : 0.46) + ")");
    glow.addColorStop(1, "rgba(" + hex + ",0)");
    g.fillStyle = glow;
    g.beginPath(); g.arc(px, cy, rr * 2.2, 0, Math.PI * 2); g.fill();

    var body = g.createRadialGradient(px - rr * 0.3, cy - rr * 0.35, 1, px, cy, rr);
    body.addColorStop(0, "rgba(46,64,84,.98)");
    body.addColorStop(1, "rgba(6,11,18,.98)");
    g.fillStyle = body;
    g.beginPath(); g.arc(px, cy, rr, 0, Math.PI * 2); g.fill();
    g.strokeStyle = v.hex; g.lineWidth = run ? 2.2 : 1.4;
    g.globalAlpha = off ? 0.35 : 0.95;
    g.beginPath(); g.arc(px, cy, rr, 0, Math.PI * 2); g.stroke();
    g.globalAlpha = 1;

    /* 상태 점 */
    g.fillStyle = off ? "rgba(150,165,180,.5)" : run ? "#FFE9A8" : v.hex;
    g.beginPath(); g.arc(px + rr * 0.72, cy - rr * 0.72, 2.6, 0, Math.PI * 2); g.fill();

    g.textAlign = "center";
    g.font = '800 ' + Math.round(rr * 1.12) + 'px Pretendard,"Noto Sans CJK KR","Noto Color Emoji",sans-serif';
    g.fillStyle = "#F2FBFF";
    g.fillText(v.emoji, px, cy + rr * 0.42);

    /* 이름 · 상태 */
    var label = v.name;
    g.font = '800 10px Pretendard,"Noto Sans CJK KR",sans-serif';
    var tw = g.measureText(label).width;
    var pillY = back + h + 5;
    g.fillStyle = "rgba(4,9,15,.72)";
    roundRect(g, px - tw / 2 - 6, pillY, tw + 12, 14, 7); g.fill();
    g.fillStyle = off ? "rgba(200,214,228,.6)" : "#EAF7FE";
    g.fillText(label, px, pillY + 10.5);
    if (run) {
      var secs = Math.round(elapsedOf(v));
      g.font = '700 9px "JetBrains Mono",monospace';
      g.fillStyle = v.hex;
      g.fillText(secs + "S", px, pillY + 25);
    }
  }

  function roundRect(g, x, y, w, h, r) {
    var rr = Math.min(r, h / 2, w / 2);
    g.beginPath();
    g.moveTo(x + rr, y);
    g.lineTo(x + w - rr, y);
    g.quadraticCurveTo(x + w, y, x + w, y + rr);
    g.lineTo(x + w, y + h - rr);
    g.quadraticCurveTo(x + w, y + h, x + w - rr, y + h);
    g.lineTo(x + rr, y + h);
    g.quadraticCurveTo(x, y + h, x, y + h - rr);
    g.lineTo(x, y + rr);
    g.quadraticCurveTo(x, y, x + rr, y);
    g.closePath();
  }

  function draw2D() {
    if (!state.fallback || !fbCtx) return;
    if (!fbW || !fbH) draw2DResize();
    var g = fbCtx, L = fbLayout(), t = performance.now() / 1000;
    var e = ENVS[state.env] || ENVS.jarvis;
    var rgb = hexRgb(e.css);
    g.clearRect(0, 0, fbW, fbH);

    /* 1) 바닥 발광 + 비네트 */
    var bg = g.createRadialGradient(L.cx, L.cy - fbH * 0.05, 6, L.cx, L.cy, Math.max(fbW, fbH) * 0.8);
    bg.addColorStop(0, "rgba(" + rgb + ",.20)");
    bg.addColorStop(0.42, "rgba(10,17,26,.44)");
    bg.addColorStop(1, "rgba(3,6,11,.92)");
    g.fillStyle = bg; g.fillRect(0, 0, fbW, fbH);

    /* 2) 아이소메트릭 홀로그램 바닥 */
    drawIsoFloor(g, L, rgb);

    /* 3) 위쪽 별가루 */
    for (var s = 0; s < 26; s++) {
      var sx = ((s * 137.5) % fbW);
      var sy = (s * 89.7) % (fbH * 0.52);
      var al = 0.10 + 0.22 * Math.abs(Math.sin(t * 0.7 + s));
      g.fillStyle = "rgba(226,240,255," + al.toFixed(2) + ")";
      g.beginPath(); g.arc(sx, sy, 0.9, 0, Math.PI * 2); g.fill();
    }

    /* 4) 코어에서 올라오는 빛기둥 */
    var beamTop = L.cy - fbH * 0.46;
    var beam = g.createLinearGradient(0, L.cy, 0, beamTop);
    beam.addColorStop(0, "rgba(" + rgb + ",.26)");
    beam.addColorStop(1, "rgba(" + rgb + ",0)");
    g.fillStyle = beam;
    g.beginPath();
    g.moveTo(L.cx - 12, L.cy);
    g.lineTo(L.cx + 12, L.cy);
    g.lineTo(L.cx + 44, beamTop);
    g.lineTo(L.cx - 44, beamTop);
    g.closePath(); g.fill();

    /* 5) 코어 */
    drawCore2D(g, L, rgb, t);

    /* 6) 데스크 6 — 뒤에서 앞으로 그려 겹침을 자연스럽게 */
    var list = fbSeats(L);
    list.slice().sort(function (a, b) { return a.py - b.py; }).forEach(function (s) {
      drawDesk2D(g, s, L, t);
    });

    /* 7) 모드 라벨 */
    g.textAlign = "left";
    var tag = "2D 모드";
    g.font = '800 9px "JetBrains Mono",Pretendard,sans-serif';
    var tw = g.measureText(tag).width;
    var chipY = fbH - 46;
    g.fillStyle = "rgba(4,9,15,.72)";
    roundRect(g, 10, chipY, tw + 22, 16, 8); g.fill();
    g.fillStyle = "rgba(" + rgb + ",.9)";
    g.beginPath(); g.arc(18, chipY + 8, 2.4, 0, Math.PI * 2); g.fill();
    g.fillStyle = "rgba(214,230,244,.85)";
    g.fillText(tag, 24, chipY + 11.5);

    /* 2D 폴백 사유 — 아이폰 실기기에서 왜 3D가 안 떴는지 배지 옆에 한 줄로 보여 준다 */
    var why = fallbackWhy();
    if (why && fbW > 160) {
      g.font = '600 8px "JetBrains Mono",Pretendard,sans-serif';
      var wtxt = why.length > 44 ? why.slice(0, 43) + "…" : why;
      var ww = g.measureText(wtxt).width;
      var wx = 10 + tw + 22 + 6;
      if (wx + ww + 14 <= fbW - 6) {
        g.fillStyle = "rgba(4,9,15,.72)";
        roundRect(g, wx, chipY, ww + 14, 16, 8); g.fill();
        g.fillStyle = "rgba(255,196,120,.92)";
        g.fillText(wtxt, wx + 7, chipY + 11.5);
      }
    }

    requestAnimationFrame(function () { if (state.fallback && state.tab === "ops") draw2D(); });
  }

  /* ============================================================
     데이터 수신
     ============================================================ */
  function applyLive() {
    compose();
    paintHud();
    if (state.sel) paintSheet();
  }

  function HOLO_live(d) {
    if (d && d.ok && d.online) {
      state.live = d;
      state.pollAt = Date.now();
    } else {
      state.live = null;
      if (d && d.last && d.last.online) {
        state.live = d.last;
        state.pollAt = Date.now();
      }
    }
    applyLive();
    checkJobEnd();
    if (state.fallback) draw2D();
  }

  function HOLO_ext(d) {
    state.ext = d || null;
    var n = (d && d.ok && d.board && d.board.count) ? d.board.count : 0;
    var badge = $("dockBoardN");
    if (badge) { badge.textContent = n; badge.hidden = !n; }
    applyLive();
  }

  /* ============================================================
     지시 콘솔
     ============================================================ */
  function buildCmd() {
    var host = $("v5Cmd");
    if (!host) return;
    var chips = ["codex", "claude", "gemini", "grok"].map(function (k) {
      var a = null;
      for (var i = 0; i < ROSTER.length; i++) if (ROSTER[i].key === k) a = ROSTER[i];
      return '<button type="button" data-k="' + k + '"' + (k === state.vcAgent ? ' class="on" style="--c:' + a.hex + '"' : ' style="--c:' + a.hex + '"') + '>' +
        a.emoji + " " + a.name + '</button>';
    }).join("");
    host.innerHTML =
      '<div class="v5cmd-h"><b>지시 콘솔</b><span>SINGLE TURN · COUNCIL</span></div>' +
      '<div class="v5cmd-acts">' +
      '  <button type="button" class="pri" id="vcMeet">🎪 4대장 회의</button>' +
      '  <button type="button" id="vcBoard">📌 새 안건 올리기</button>' +
      '</div>' +
      '<div class="vc-chips" id="vcChips">' + chips + '</div>' +
      '<div class="vc-box">' +
      '  <textarea id="vcText" rows="2" placeholder="한 줄 지시 — 예) 표지 A안 간판 정렬만 2mm 올려서 다시 뽑아 줘"></textarea>' +
      '  <button type="button" id="vcSend">보내기</button>' +
      '</div>' +
      '<div class="vc-reply" id="vcReply"></div>' +
      '<div class="vc-foot"><span class="vc-note" id="vcNote">키가 연결된 AI에게 1턴만 보냅니다. 회의는 4대장 전체 소집(PC·키 필요).</span>' +
      '<button type="button" id="vcKeys">⚙️ 키 설정</button></div>';

    $("vcChips").addEventListener("click", function (e) {
      var b = e.target.closest ? e.target.closest("button[data-k]") : null;
      if (!b) return;
      state.vcAgent = b.getAttribute("data-k");
      Array.prototype.forEach.call(document.querySelectorAll("#vcChips button"), function (x) {
        x.classList.toggle("on", x === b);
      });
      if (state.live && !state.live.online) note("PC가 꺼져 있어도 키가 있으면 이 AI는 폰에서 직접 답합니다.");
    });
    $("vcSend").addEventListener("click", sendTurn);
    $("vcText").addEventListener("keydown", function (e) {
      if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); sendTurn(); }
    });
    $("vcMeet").addEventListener("click", function () {
      var b = $("meetBtn");
      if (b && !b.disabled) { b.click(); note("4대장 전체 소집을 시작했어요 — 무대는 작전실에서 보세요."); }
      else note("지금은 회의를 시작할 수 없어요(진행 중이거나 키가 없음).");
    });
    $("vcBoard").addEventListener("click", function () {
      clickTab("board");
      setTimeout(function () {
        var back = $("boardBack");
        var det = $("boardDetail");
        if (det && !det.hidden && back) back.click();
        var t = $("boardTitle");
        if (t && t.parentNode && !t.parentNode.hidden) { try { t.focus(); } catch (e) {} }
        else note("공유 보드는 PC 사무실이 켜져 있을 때 열립니다.");
      }, 420);
    });
    var keys = $("vcKeys");
    if (keys) keys.addEventListener("click", function () {
      var d = $("dSettings");
      if (d) {
        d.open = true;
        try { d.scrollIntoView({ block: "center", behavior: "smooth" }); } catch (e) { d.scrollIntoView(); }
      }
    });
    note("");
  }
  function note(txt) {
    var n = $("vcNote");
    if (n) n.textContent = txt || "키가 연결된 AI에게 1턴만 보냅니다. 회의는 4대장 전체 소집(PC·키 필요).";
  }
  function replyLine(who, text, model, err) {
    var box = $("vcReply");
    if (!box) return;
    var div = document.createElement("div");
    div.className = "rr" + (err ? " err" : "");
    div.innerHTML = "<b>" + esc(who) + "</b>" + esc(text || "") +
      (model ? "<small>" + esc(model) + "</small>" : "");
    box.insertBefore(div, box.firstChild);
    while (box.children.length > 6) box.removeChild(box.lastChild);
  }
  function sendTurn() {
    var t = $("vcText");
    var prompt = (t && t.value || "").trim();
    if (!prompt) { note("지시할 내용을 한 줄 적어 주세요."); return; }
    var a = null;
    for (var i = 0; i < ROSTER.length; i++) if (ROSTER[i].key === state.vcAgent) a = ROSTER[i];
    var modeBtn = document.querySelector("#modeSw .on");
    var mode = modeBtn ? modeBtn.getAttribute("data-mode") : "fast";
    var btn = $("vcSend");
    if (btn) { btn.disabled = true; btn.textContent = "…"; }
    note(a.name + "에게 보내는 중…");
    fetch("api/turn", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ agent: state.vcAgent, prompt: prompt, mode: mode })
    })
      .then(function (r) { return r.json(); })
      .then(function (d) {
        if (d && d.reply) {
          replyLine(a.emoji + " " + a.name, d.reply, [d.model, d.mode].filter(Boolean).join(" · "));
          if (t) t.value = "";
          note("답변 도착 · " + (d.mode === "flagship" ? "최상위" : "가성비"));
        } else {
          replyLine(a.emoji + " " + a.name, (d && d.error) || "응답이 없어요.", "", true);
          note("응답을 받지 못했어요 — 키·한도를 확인해 주세요.");
        }
      })
      .catch(function () {
        replyLine(a.emoji + " " + a.name, "연결이 끊겼어요. 잠시 뒤 다시 보내 주세요.", "", true);
        note("네트워크 오류");
      })
      .then(function () {
        if (btn) { btn.disabled = false; btn.textContent = "보내기"; }
      });
  }

  /* ============================================================
     시작
     ============================================================ */
  function initEnv() {
    var saved = "";
    try { saved = localStorage.getItem(ENV_KEY) || ""; } catch (e) {}
    if (saved && ENVS[saved]) { state.env = saved; state.envPinned = true; return; }
    /* 시간에 따라 낮·황혼·밤으로 자동 */
    var h = new Date().getHours();
    state.env = (h >= 6 && h < 16) ? "solar" : (h >= 16 && h < 20) ? "dusk" : "jarvis";
  }
  function initAction() {
    var saved = "";
    try { saved = localStorage.getItem(ACTION_KEY) || ""; } catch (e) {}
    setAction(ACTIONS[saved] ? saved : "roam", false);
  }

  function boot() {
    buildDock();
    buildStage();
    buildCmd();
    initEnv();
    initAction();
    var st = $("stage");
    if (st && "ResizeObserver" in window) {
      try { new ResizeObserver(function () { resize(); }).observe(st); } catch (e) {}
    }
    window.addEventListener("resize", function () { resize(); });
    try {
      if (!THREE) THREE = window.THREE;   /* three.js가 늦게 실렸어도 한 번 더 잡는다 */
      if (THREE && $("holoCanvas")) buildScene();
      else { diag.reason = diag.reason || "three 없음"; startFallback(); }
    } catch (e) {
      diag.reason = "boot — " + ((e && e.message) || e);
      startFallback();
    }
    bindInput();
    if (state.fallback) startFallback();
    compose(); paintHud(); applyEnv(state.env);
    setTab(state.tab, true);
    /* 서버에 저장된 설정(테마·카메라·행동·음소거)을 덮어 적용 — 노하우 #10 */
    loadSettings();
    /* 1초마다 HUD 시간·경과 갱신 */
    setInterval(function () {
      if (document.hidden || chefPaused()) return;
      paintHud();
      if (state.sel) {
        var secs = $("hsSt");
        if (secs) {
          var v = null, vs = state.views;
          for (var i = 0; i < vs.length; i++) if (vs[i].key === state.sel) v = vs[i];
          if (v && v.cls === "run" && secs.firstChild) {
            var base = v.label + " · " + dur(elapsedOf(v));
            if (secs.firstChild.textContent !== base) secs.firstChild.textContent = base;
          }
        }
      }
    }, 1000);
  }
  /* 외부(기존 v4 코드)에서 부르는 훅 */
  window.HOLO = {
    build: "v5-2026-12-10c",
    live: HOLO_live,
    ext: HOLO_ext,
    setTab: setTab,
    select: select,
    cheer: cheer,
    /* 총괄셰프 모드 ↔ 일반 모드에서 3D 루프를 재우고 깨운다 */
    suspend: function () { try { if (raf) { cancelAnimationFrame(raf); raf = 0; } } catch (e) {} },
    resume: function () {
      if (raf || chefPaused() || document.hidden) return;
      if (state.fallback) { retry3D(); return; }   /* 폴백이어도 모드 복귀 때 3D를 한 번 다시 시도 */
      if (!state.ready) return;
      tPrev = 0;
      raf = requestAnimationFrame(loop);
    },
    action: function () { return state.action; },
    cam: function () { return { theta: camGoal.theta, phi: camGoal.phi, radius: camGoal.radius }; },
    env: function () { return state.env; },
    envs: function () { return Object.keys(ENVS); },
    walkers: function () {
      return walkers.map(function (w) {
        return { key: w.key, x: w.pos.x, z: w.pos.z, y: w.group.position.y,
                 laptop: w.laptop.visible, rotY: w.group.rotation.y, rotZ: w.group.rotation.z };
      });
    },
    screenOf: function (key) {
      if (!state.ready || state.fallback) return null;
      var s = null;
      for (var i = 0; i < seats.length; i++) if (seats[i].key === key) s = seats[i];
      if (!s) return null;
      var v = new THREE.Vector3(s.group.position.x, 1.2, s.group.position.z).project(camera);
      var r = $("holoCanvas").getBoundingClientRect();
      return { x: r.left + (v.x * 0.5 + 0.5) * r.width, y: r.top + (-v.y * 0.5 + 0.5) * r.height };
    },
    get state() { return state; },
    diag: function () { return { fallback: state.fallback, ready: state.ready, attempts: diag.attempts.slice(), reason: diag.reason, losses: diag.losses, restored: diag.restored, ua: diag.ua }; }
  };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
