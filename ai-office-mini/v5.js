/* ============================================================
   AI 협업 사무실 v5 — 3D 자비스 홀로그램 작전실
   - Three.js(로컬 vendor) 3D 무대 + Room25D 입체방
   - 6인 홀로그램 데스크: 🐶 뭉치 · 🤖 말랑이 · ⚙️ 코덱스 · 🧠 클로드 · ✨ 제미나이 · ⚡ 그록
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
    { key: "mungchi", name: "뭉치", en: "MUNCHI", emoji: "🐶", role: "총괄 MC", color: 0x38bdf8, hex: "#38bdf8" },
    { key: "muse",    name: "말랑이",  en: "MUSE",    emoji: "🤖", role: "방송국 연출", color: 0xff7ac8, hex: "#ff7ac8" },
    { key: "codex",   name: "코덱스", en: "CODEX",  emoji: "⚙️", role: "코드·제작", color: 0x2dd4a7, hex: "#2dd4a7" },
    { key: "claude",  name: "클로드", en: "CLAUDE", emoji: "🧠", role: "문서·기획", color: 0xfb923c, hex: "#fb923c" },
    { key: "gemini",  name: "제미나이", en: "GEMINI", emoji: "✨", role: "이미지·영상", color: 0x7c9dff, hex: "#7c9dff" },
    { key: "grok",    name: "그록",  en: "GROK",    emoji: "⚡", role: "리서치·팩폭", color: 0xc084fc, hex: "#c084fc" }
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
    ready: false, fallback: false, phase: "probe", settingsAt: ""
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
    requestStage();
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
    if (state.ready && !state.fallback && window.Room3D && window.Room3D.setAction) {
      window.Room3D.setAction(state.action);
    }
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
      if (key === "muse" && /말랑이|뮤즈|muse/i.test(nm)) return r;
    }
    return null;
  }

  function cleanBubble(text) {
    var s = text == null ? "" : String(text);
    if (!s) return "";
    if (window.OfficeBubble && typeof window.OfficeBubble.clean === "function") {
      try { return String(window.OfficeBubble.clean(s) || ""); } catch (e) {}
    }
    return s;
  }
  function makeTalkId(rawTalkId, jobId) {
    var tid = rawTalkId == null ? "" : String(rawTalkId).trim();
    if (/^(board|chef|exec|mailbox):.+/.test(tid)) return tid;
    var jid = jobId == null ? "" : String(jobId).trim();
    if (!jid) return "";
    return /^exec:/.test(jid) ? jid : "exec:" + jid;
  }

  function compose() {
    var d = state.live;
    var views = ROSTER.map(function (a) {
      var v = { key: a.key, name: a.name, en: a.en, emoji: a.emoji, role: a.role,
                hex: a.hex, cls: "idle", label: "대기", line: "STANDBY", now: "",
                model: "", seconds: 0, bubble: "", talkId: "" };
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
                    : "총괄 MC · 4대장과 말랑이를 지휘합니다.";
        v.model = "MUNCHI · MC";
        v.seconds = run ? (Number(jb.elapsed) || 0) : 0;
        v.line = run ? "CONDUCTING" : "ON WATCH";
        if (jb.bubble) v.bubble = cleanBubble(jb.bubble);
        v.talkId = makeTalkId(jb.talk_id || jb.talkId, run ? (jb.job_id || jb.id) : jb.job_id);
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
          if (c.bubble) v.bubble = cleanBubble(c.bubble);
          v.talkId = makeTalkId(c.talk_id || c.talkId, c.job_id || c.jobId);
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
      var cleanedBubble = ag.bubble ? cleanBubble(ag.bubble) : "";
      if (st === "running" || st === "work" || st === "pending") {
        v.cls = "run"; v.label = "작업"; v.line = "WORKING";
        v.now = (cleanedBubble || "작업 중") + (sec ? " · " + dur(sec) : "");
      } else if (st === "done" || st === "complete" || st === "ok") {
        v.cls = "done"; v.label = "완료"; v.line = "DONE";
        v.now = cleanedBubble || "답변이 도착했어요.";
      } else if (st === "blocked" || st === "error" || st === "timeout") {
        v.cls = "block"; v.label = "막힘"; v.line = "BLOCKED";
        v.now = ag.reason ? cleanBubble(ag.reason) : "응답이 막혔어요.";
      } else {
        v.cls = "idle"; v.label = "대기"; v.line = "IDLE";
        v.now = "다음 지시를 기다려요.";
      }
      v.bubble = cleanedBubble;
      v.talkId = makeTalkId(ag.talk_id || ag.talkId, ag.job_id || ag.jobId);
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
        if (nowS) nowS.textContent = d && d.online ? "4대장 · 말랑이 · 뭉치 홀로그램 데스크" : "PC를 켜면 실시간으로 붙습니다";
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
    muse: "AI 협업 사무실 작전실에서 말랑이에게 방송국 컨페티 연출 다음 순서를 맡겨줘",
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
          return t.agent === v.name || (v.key === "muse" && t.agent === "뮤즈") || (v.key === "mungchi" && /뭉치/.test(t.agent || ""));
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
    if (state.ready && !state.fallback && window.Room3D) {
      window.Room3D.setSelected(key);
      if (key) focusSeat(key); else resetView(false);
    }
    renderRoom();
    void focusCam;
  }

  /* ============================================================
     3D 무대 (P3-S10 Warm Midnight Atelier — window.Room3D 위임)
     ============================================================ */
  var THREE = window.THREE;
  var renderer = null;
  var cheerTimer = 0, confettiTimer = 0;
  var raf = 0, tPrev = 0, tAcc = 0;
  var cam = { theta: 0.785, phi: 0.955, radius: 12.9, tx: 0, ty: 0.85, tz: 0 };
  var camGoal = { theta: 0.785, phi: 0.955, radius: 12.9, tx: 0, ty: 0.85, tz: 0 };
  var ROOM_SEATS = {
    codex:   { x: -2.2, z: -1.4 },
    claude:  { x:  2.2, z: -1.4 },
    gemini:  { x: -2.2, z:  1.4 },
    grok:    { x:  2.2, z:  1.4 },
    muse:    { x:  0.0, z:  2.6 },
    mungchi: { x:  0.0, z: -2.6 }
  };

  /* P1-S2 · webgl-diag.js가 THREE 생성자와 내부 canvas의 getContext를 감싼다.
     생성 실패 시에도 원래 webglcontextcreationerror.statusMessage가 시도별로 남는다. */
  var diag = { attempts: [], backoff: [], reason: "", statusMessage: "", losses: 0, restored: 0, ua: "" };
  try { diag.ua = String(navigator.userAgent || ""); } catch (e) {}

  var suspended = false, pageHidden = false, stageFrame = 0;
  var retryTimer = 0, retryAt = 0, retryStep = 0;
  var exhausted = false, releaseFrame = 0;
  var retryDelays = [5000, 15000, 45000, 120000];
  // index.html의 3D 무대만 허용한다. kenshi-dojo와 미등록 테마는 컨텍스트를 만들지 않는다.
  var holoThemes = ["night-studio", "org-command", "codex", "claude", "gemini", "grok",
                    "nano-studio", "abyss-lumen"];

  function stageEnabled() {
    if (suspended || pageHidden || document.hidden || chefPaused() || state.tab !== "ops") return false;
    if (window.KEN && window.KEN.active) return false;
    var theme = document.documentElement.getAttribute("data-theme") || "night-studio";
    return holoThemes.indexOf(theme) !== -1;
  }

  function visibleHost() {
    var host = $("holo");
    if (!host || !stageEnabled()) return null;
    var rect = host.getBoundingClientRect();
    if (!(rect.width >= 2 && rect.height >= 2)) return null;
    for (var el = host; el; el = el.parentElement) {
      var style = getComputedStyle(el);
      if (style.display === "none" || style.visibility === "hidden") return null;
    }
    return host;
  }

  function setStagePhase(phase) {
    var host = $("holo");
    if (host && host.dataset.phase === phase && host.dataset.fallback === String(state.fallback)) return;
    state.phase = phase;
    if (host) { host.dataset.phase = phase; host.dataset.fallback = String(state.fallback); }
    if (host) host.dispatchEvent(new CustomEvent("holo:state", {
      bubbles: true,
      detail: { phase: phase, fallback: state.fallback, reason: diag.reason,
                statusMessage: diag.statusMessage, retryAt: retryAt, retryStep: retryStep }
    }));
  }

  function suspend() {
    suspended = true;
    parkStage();
  }

  function resume() {
    suspended = false;
    requestStage();
  }

  function parkStage() {
    if (stageFrame) cancelAnimationFrame(stageFrame);
    stageFrame = 0;
    clearTimeout(retryTimer);
    retryTimer = 0;  // 숨긴 동안 예약만 해제한다. 탭 왕복으로 백오프를 건너뛰지 않는다.
    teardown3D();
    closeRoom();
    setStagePhase(exhausted ? "giveup" : "probe");
  }

  function retry3D() {
    if (!exhausted || !visibleHost()) return;
    exhausted = false;
    retryStep = 0;
    setStagePhase("probe");
    requestStage();
  }

  function requestStage() {
    if (!stageEnabled()) return parkStage();
    if (!stageFrame) stageFrame = requestAnimationFrame(syncStage);
  }

  function syncStage() {
    stageFrame = 0;
    var host = visibleHost();
    if (!host) return parkStage();
    if (state.ready) {
      try { resize(); } catch (error) { degrade("resize — " + String(error)); }
      return;
    }
    if (exhausted || retryAt > Date.now()) return showRoom();
    if (releaseFrame) teardown3D();
    setStagePhase("probe");
    clearTimeout(retryTimer);
    retryTimer = 0;
    retryAt = 0;
    diag.statusMessage = "";
    setStagePhase("boot");
    if (visibleHost() !== host) return parkStage();
    buildScene(host);
  }

  function tuneRenderer(r) {
    var gl = r.getContext();
    if (!gl || (gl.isContextLost && gl.isContextLost())) throw new Error("no live gl context");
    var phone = (window.innerWidth || 1024) <= 640;
    r.setPixelRatio(Math.min(window.devicePixelRatio || 1, phone ? 1.25 : 2));
    if (THREE.SRGBColorSpace && "outputColorSpace" in r) r.outputColorSpace = THREE.SRGBColorSpace;
    if (THREE.ACESFilmicToneMapping !== undefined && "toneMapping" in r) {
      r.toneMapping = THREE.ACESFilmicToneMapping;
      r.toneMappingExposure = 1.0;
    }
  }

  function releaseRenderer(r) {
    if (!r) return;
    r.domElement.removeEventListener("webglcontextlost", onContextLost);
    try { r.forceContextLoss(); } catch (e) {}
    try { r.dispose(); } catch (e) {}
    r.domElement.remove();
  }

  function makeRenderer() {
    diag.attempts = [];
    THREE = window.THREE;
    if (!THREE) throw new Error("three 없음");
    var options = [{ antialias: true, alpha: false }, { antialias: false, alpha: false }];
    for (var i = 0; i < options.length; i++) {
      var r = null;
      try {
        r = new THREE.WebGLRenderer(options[i]);
        tuneRenderer(r);
        diag.attempts.push("ok#" + (i + 1));
        return r;
      } catch (error) {
        releaseRenderer(r);
        diag.attempts.push("#" + (i + 1) + " " + String(error));
        if (error && error.statusMessage != null) diag.statusMessage = error.statusMessage;
      }
    }
    throw new Error(diag.attempts.join(" / "));
  }

  function buildScene(host) {
    try {
      renderer = makeRenderer();
      renderer.domElement.id = "holoCanvas";
      renderer.domElement.setAttribute("aria-label", "3D 협업 사무실 아틀리에");
      renderer.domElement.addEventListener("webglcontextlost", onContextLost);
      host.appendChild(renderer.domElement);
      if (!window.Room3D || !window.Room3D.build(renderer, host, {
        env: state.env, action: state.action, onSelect: select
      })) {
        throw new Error("Room3D unavailable");
      }
      state.ready = true;
      window.Room3D.setSelected(state.sel);
      renderFrame();
      var gl = renderer.getContext();
      if (gl.isContextLost && gl.isContextLost()) throw new Error("context lost during first frame");
    } catch (error) {
      return degrade((renderer ? "world" : "renderer") + " — " + String(error));
    }
    if (state.fallback) diag.restored++;
    closeRoom();
    retryStep = 0;
    diag.reason = "";
    if (!raf) raf = requestAnimationFrame(loop);
    setStagePhase("live");
  }

  function onContextLost(ev) {
    if (!renderer || ev.currentTarget !== renderer.domElement) return;
    diag.losses++;
    diag.statusMessage = ev.statusMessage == null ? "" : ev.statusMessage;
    degrade("context lost — " + diag.statusMessage);
  }

  function degrade(reason) {
    // A driver can block forceContextLoss while a live GPU queue drains.
    // Stop drawing immediately and let the room paint before releasing that queue.
    var pending = false;
    try { pending = renderer && !renderer.getContext().isContextLost(); } catch (e) {}
    if (pending) {
      stopLoop();
      renderer.domElement.removeEventListener("webglcontextlost", onContextLost);
      renderer.domElement.style.display = "none";
      releaseFrame = requestAnimationFrame(function () {
        releaseFrame = requestAnimationFrame(teardown3D);
      });
    } else teardown3D();
    diag.reason = reason;
    var now = Date.now();
    exhausted = retryStep >= retryDelays.length;
    retryAt = exhausted ? 0 : now + retryDelays[retryStep++];
    diag.backoff.push({ time: new Date(now).toISOString(), step: retryStep,
      delayMs: exhausted ? null : retryAt - now, reason: reason, statusMessage: diag.statusMessage });
    if (diag.backoff.length > 20) diag.backoff.shift();
    if (!visibleHost()) return parkStage();
    showRoom(true);
  }

  function showRoom(failed) {
    if (!state.fallback) {
      var host = $("room25dHost");
      host.hidden = false;
      $("holo").classList.add("in-room");
      state.fallback = window.Room25D.mount(host, { onSelect: select });
      renderRoom();
    }
    if (failed) setStagePhase("degraded");
    if (!state.fallback) return; // A state listener may already have suspended the stage.
    clearTimeout(retryTimer);
    if (!exhausted) retryTimer = setTimeout(requestStage, Math.max(0, retryAt - Date.now()));
    setStagePhase(exhausted ? "giveup" : "cooldown");
  }

  function renderRoom() {
    if (state.fallback) window.Room25D.render({ agents: state.views, sel: state.sel });
  }

  function closeRoom() {
    if (!state.fallback) return;
    window.Room25D.destroy();
    $("room25dHost").hidden = true;
    $("holo").classList.remove("in-room");
    state.fallback = false;
  }

  function stopLoop() {
    state.ready = false;
    try { if (raf) cancelAnimationFrame(raf); } catch (e) {}
    raf = 0;
  }

  function teardown3D() {
    if (releaseFrame) cancelAnimationFrame(releaseFrame);
    releaseFrame = 0;
    stopLoop();
    frameFence = null;
    if (window.Room3D && window.Room3D.dispose) {
      try { window.Room3D.dispose(); } catch (e) {}
    }
    releaseRenderer(renderer);
    renderer = null;
    tPrev = tAcc = 0;
  }

  /* ---------- 회의 종료 컨페티 (DOM) ---------- */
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
    if (state.fallback) return;
    confettiDOM();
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
    if (state.ready && !state.fallback && window.Room3D && window.Room3D.setEnv) {
      window.Room3D.setEnv(state.env);
    }
  }
  function hexRgb(hex) {
    var h = String(hex || "#5FE7FF").replace("#", "");
    var n = parseInt(h, 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255].join(",");
  }

  function resize() {
    if (!state.ready || !renderer || !window.Room3D) return;
    window.Room3D.resize();
  }

  function resetView(animate) {
    camGoal.theta = 0.785; camGoal.phi = 0.955; camGoal.radius = 12.9;
    camGoal.tx = 0; camGoal.ty = 0.85; camGoal.tz = 0;
    if (!animate) { cam.theta = camGoal.theta; cam.phi = camGoal.phi; cam.radius = camGoal.radius; cam.tx = 0; cam.ty = 0.85; cam.tz = 0; }
    if (state.ready && !state.fallback && window.Room3D && window.Room3D.resetView) {
      window.Room3D.resetView(!!animate);
    }
  }
  function focusSeat(key) {
    if (state.ready && !state.fallback && window.Room3D && window.Room3D.focusSeat) {
      window.Room3D.focusSeat(key);
    }
  }
  function zoom(f) {
    camGoal.radius = clamp(camGoal.radius * f, 5.2, 17);
    if (state.ready && !state.fallback && window.Room3D && window.Room3D.zoom) {
      window.Room3D.zoom(f);
    }
  }

  function pickAt(clientX, clientY) {
    if (!state.ready || state.fallback || !window.Room3D) return null;
    return window.Room3D.hitTest(clientX, clientY);
  }

  /* ---- 입력 (iOS WKWebView 터치/핀치 + 데스크톱 마우스 분리) ---- */
  var drag = null, pinch0 = 0, lastTouch = null;
  function isHudCtrl(target) {
    return state.fallback || target && target.closest && !!target.closest("button,a,.holo-sheet");
  }
  function setRoomInteracting(on) {
    if (window.Room3D && window.Room3D.setInteraction) window.Room3D.setInteraction(on);
  }
  function bindInput() {
    var el = $("holo");
    if (!el) return;

    function tDist(t0, t1) {
      return Math.hypot(t0.clientX - t1.clientX, t0.clientY - t1.clientY);
    }

    el.addEventListener("touchstart", function (e) {
      if (isHudCtrl(e.target)) return;
      e.preventDefault();
      setRoomInteracting(true);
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
        if (pinch0 > 0) zoom(pinch0 / Math.max(20, d));
        pinch0 = d;
        return;
      }
      if (ts.length === 1 && drag) {
        var cx = ts[0].clientX, cy = ts[0].clientY;
        var dx = cx - drag.x, dy = cy - drag.y;
        drag.moved += Math.abs(dx) + Math.abs(dy);
        if (window.Room3D && window.Room3D.panBy) window.Room3D.panBy(dx, dy);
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
        setRoomInteracting(false);
        if (drag && drag.moved < 12 && Date.now() - drag.t < 350 && lastTouch) {
          select(pickAt(lastTouch.x, lastTouch.y));
        }
        if (drag && drag.moved >= 12) queueCamSave();
        drag = null;
      }
    }, { passive: false });

    el.addEventListener("touchcancel", function () {
      pinch0 = 0; drag = null;
      setRoomInteracting(false);
    }, { passive: false });

    /* 데스크톱/마우스 전용 */
    var mDrag = null;
    el.addEventListener("mousedown", function (e) {
      if (e.button !== 0 || isHudCtrl(e.target)) return;
      setRoomInteracting(true);
      mDrag = { x: e.clientX, y: e.clientY, t: Date.now(), moved: 0 };
    });
    window.addEventListener("mousemove", function (e) {
      if (!mDrag) return;
      var dx = e.clientX - mDrag.x, dy = e.clientY - mDrag.y;
      mDrag.moved += Math.abs(dx) + Math.abs(dy);
      if (window.Room3D && window.Room3D.panBy) window.Room3D.panBy(dx, dy);
      mDrag.x = e.clientX; mDrag.y = e.clientY;
    });
    window.addEventListener("mouseup", function (e) {
      if (!mDrag) return;
      var was = mDrag; mDrag = null;
      setRoomInteracting(false);
      if (was.moved < 12 && Date.now() - was.t < 320) select(pickAt(e.clientX, e.clientY));
      else queueCamSave();
    });

    el.addEventListener("wheel", function (e) {
      if (isHudCtrl(e.target)) return;
      e.preventDefault();
      zoom(1 + (e.deltaY > 0 ? 0.08 : -0.08));
      queueCamSave();
    }, { passive: false });
  }

  /* ---- 매 프레임 ---- */
  var tickSig = 0, frameFence = null;
  function chefPaused() { return !!(document.body && document.body.classList.contains("chef-on")); }
  function loop() {
    raf = 0;
    /* 총괄셰프 화면이 떠 있는 동안은 3D 무대를 아예 멈춘다 — 숨은 캔버스가 GPU를 쓰지 않게 */
    /* 검객 작업실 테마가 켜져 있으면 3D 루프를 쉰다 — 캔버스 2D 무대만 돈다(발열·프레임 예산) */
    if (!stageEnabled()) return parkStage();
    if (state.ready) {
      try { renderFrame(); }
      catch (error) { return degrade("render — " + String(error)); }
    } else return;
    if (state.ready) raf = requestAnimationFrame(loop);
  }

  function renderFrame() {
    // Leave the compositor room to switch surfaces on slow WebGL2 devices.
    // Poll once per frame without waiting. WebGL1 keeps its normal render path.
    var gl = renderer.getContext();
    if (frameFence) {
      if (gl.clientWaitSync(frameFence, 0, 0) === gl.TIMEOUT_EXPIRED) return;
      gl.deleteSync(frameFence);
      frameFence = null;
    }
    var now = performance.now();
    var dt = tPrev ? Math.min(0.05, (now - tPrev) / 1000) : 0.016;
    tPrev = now;
    tAcc += dt;

    var second = Math.floor(now / 1000);
    if (second !== tickSig) { tickSig = second; paintHud(); }

    window.Room3D.update({ agents: state.views, sel: state.sel }, dt);
    if (gl.fenceSync) frameFence = gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0);
  }

  /* ============================================================
     데이터 수신
     ============================================================ */
  function applyLive() {
    compose();
    renderRoom();
    if (state.ready && !state.fallback && window.Room3D && window.Room3D.syncView) {
      window.Room3D.syncView({ agents: state.views, sel: state.sel });
    }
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
    var host = $("holo");
    if (host && "ResizeObserver" in window) {
      new ResizeObserver(requestStage).observe(host);
    }
    if ("MutationObserver" in window) {
      new MutationObserver(requestStage).observe(document.documentElement, {
        attributes: true, attributeFilter: ["data-theme"]
      });
    }
    window.addEventListener("resize", requestStage);
    document.addEventListener("visibilitychange", requestStage);
    window.addEventListener("pagehide", function () { pageHidden = true; parkStage(); });
    window.addEventListener("pageshow", function () { pageHidden = false; requestStage(); });
    bindInput();
    resetView(false);
    compose(); paintHud(); applyEnv(state.env);
    setStagePhase("probe");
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
    build: "v5-2026-12-18-p3-s10",
    live: HOLO_live,
    ext: HOLO_ext,
    setTab: setTab,
    select: select,
    cheer: cheer,
    /* 총괄셰프 모드 ↔ 일반 모드에서 3D 루프와 컨텍스트를 함께 관리한다. */
    suspend: suspend,
    resume: resume,
    retry: retry3D,
    action: function () { return state.action; },
    cam: function () { return { theta: camGoal.theta, phi: camGoal.phi, radius: camGoal.radius }; },
    env: function () { return state.env; },
    envs: function () { return Object.keys(ENVS); },
    walkers: function () {
      var d = window.Room3D && window.Room3D.diagnostics ? window.Room3D.diagnostics() : null;
      return ROSTER.map(function (a) {
        var s = ROOM_SEATS[a.key] || { x: 0, z: 0 };
        return { key: a.key, x: s.x, z: s.z, y: 0, pose: d && d.poses ? d.poses[a.key] : "idle_a" };
      });
    },
    screenOf: function (key) {
      if (!state.ready || state.fallback || !window.Room3D) return null;
      var s = ROOM_SEATS[key];
      if (!s) return null;
      var p = window.Room3D.project(s.x, 1.2, s.z);
      return { x: p.clientX, y: p.clientY };
    },
    room3d: function () {
      return window.Room3D && window.Room3D.diagnostics ? window.Room3D.diagnostics() : null;
    },
    get state() { return state; },
    diag: function () {
      return { fallback: state.fallback, ready: state.ready, phase: state.phase, retryAt: retryAt,
               retryStep: retryStep, backoff: diag.backoff.slice(),
               attempts: diag.attempts.slice(), reason: diag.reason, statusMessage: diag.statusMessage,
               losses: diag.losses, restored: diag.restored, ua: diag.ua };
    }
  };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
