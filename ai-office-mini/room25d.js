/* ============================================================================
   ai-office-mini/room25d.js — High-Quality 2.5D Atelier Renderer (P3-S11)
   Master spec: docs/03-plans/2026-12-17-uiux-master-spec.md (§1, §3-1, §3-2, §3-3, §4)
   Contract:
     window.Room25D = {
       version: "p3-s11-1",
       mount(hostEl, opts) -> boolean,
       render(view) -> void,
       setSelected(key) -> void,
       project(x, y, z) -> { u, v },
       hitTest(clientX, clientY) -> string|null,
       resize() -> void,
       destroy() -> void,
       ready() -> boolean
     }
   Strict rules:
   - ZERO canvas 2D drawing (WebP + DOM/CSS only)
   - ZERO backdrop-filter / blur / particles
   - 7 DOM layers + unified zIndex = Math.round((x + z) * 100)
   - 44x44px transparent touch targets using exact projection coordinates
   - 8-pose WebP atlas (1024x768 4x2, 256x384 frame) with P2 fallback
   - §3-3 motions: idle breath 2400ms, typing 160msx2, move 480ms/m<=1200ms,
     seat 240ms/return 300ms, bubble enter 160ms/exit 120ms, ring pulse 1600ms,
     prefers-reduced-motion & document.hidden pause, talkId -> data-talk-id hook
   ========================================================================== */
(function (global) {
  "use strict";

  var VERSION = "p3-s11-1";

  // Base isometric canvas constants (448x334pt @3x = 1344x1002px)
  var PT_W = 448;
  var PT_H = 334;
  var CX_PT = 224;
  var CY_PT = 221.76;
  var KU = 32;
  var KV = 16;
  var KY = 39.2;

  var AVATAR_HEIGHT_M = 1.6;
  var AVATAR_ASPECT = 256 / 384; // 2:3
  var HIT_ANCHOR_Y_M = 0.60;     // body center anchor (covers feet y=0 through head inside 44x44)
  var BUBBLE_HEAD_GAP_PX = 72;   // spec §4: 72px above head/anchor (clamped inside viewport)
  var MAX_BUBBLES = 2;

  // §3-3 Motion timing constants (ms)
  var IDLE_BREATH_MS = 2400;
  var IDLE_HALF_MS = 1200;
  var TYPING_FRAME_MS = 160;
  var MOVE_MS_PER_M = 480;
  var MOVE_MAX_MS = 1200;
  var SEAT_MIN_MS = 240;
  var RETURN_MIN_MS = 300;
  var BUBBLE_EXIT_MS = 120;
  var THINK_LEAD_MS = 450;
  var TALK_RUN_WINDOW_MS = 1600;
  var DONE_HOLD_MS = 2000;
  var SELECT_STEP_HOLD_MS = 1200;

  var POSES = ["idle_a", "idle_b", "typing_a", "typing_b", "think", "talk", "done", "trouble"];
  var POSE_INDEX = {};
  POSES.forEach(function (p, idx) { POSE_INDEX[p] = idx; });

  var STATIC_LAYERS = [
    { layer: 1, cls: "r25d-layer-backdrop", file: "layer-backdrop.webp", alt: "창밖 야경과 헤링본 우드 바닥" },
    { layer: 2, cls: "r25d-layer-shell",    file: "layer-shell.webp",    alt: "아틀리에 벽과 창틀" },
    { layer: 3, cls: "r25d-layer-far",      file: "layer-far.webp",      alt: "사무실 뒤 가구와 작업대" },
    { layer: 6, cls: "r25d-layer-near",     file: "layer-near.webp",     alt: "코퍼 펜던트와 전경 소품" }
  ];

  // Canonical 6-agent roster matching v5.js ROSTER keys & Master Spec §1/§3-1
  // workDx/workDz = decorative step offset (meters) toward desk/workstation on run/select
  var SEATS = [
    { key: "codex",   name: "코덱스",   hex: "#2dd4a7", x: -2.2, y: 0, z: -1.4, file: "av-codex.webp",   workDx:  0.00, workDz: -0.38 },
    { key: "claude",  name: "클로드",   hex: "#fb923c", x:  2.2, y: 0, z: -1.4, file: "av-claude.webp",  workDx:  0.00, workDz: -0.38 },
    { key: "gemini",  name: "제미나이", hex: "#7c9dff", x: -2.2, y: 0, z:  1.4, file: "av-gemini.webp",  workDx:  0.00, workDz: -0.38 },
    { key: "grok",    name: "그록",     hex: "#c084fc", x:  2.2, y: 0, z:  1.4, file: "av-grok.webp",    workDx:  0.00, workDz: -0.38 },
    { key: "muse",    name: "말랑이",   hex: "#ff7ac8", x:  0.0, y: 0, z:  2.6, file: "av-muse.webp",    workDx:  0.00, workDz: -0.45 },
    { key: "mungchi", name: "뭉치",     hex: "#38bdf8", x:  0.0, y: 0, z: -2.6, file: "av-mungchi.webp", workDx:  0.00, workDz:  0.42 }
  ];

  var SEAT_BY_KEY = {};
  SEATS.forEach(function (s, idx) {
    s.idx = idx;
    s.zIndex = Math.round((s.x + s.z) * 100);
    SEAT_BY_KEY[s.key] = s;
  });

  // Sort seats front-to-back (descending zIndex) for hitTest priority
  var SEATS_FRONT_FIRST = SEATS.slice().sort(function (a, b) {
    return b.zIndex - a.zIndex;
  });

  var CLS_PRIORITY = { run: 4, block: 3, done: 2, idle: 1, off: 0 };
  var VALID_CLS = { idle: 1, run: 1, done: 1, block: 1, off: 1 };

  // Internal singleton instance state
  var mounted = false;
  var isReady = false;
  var hostEl = null;
  var rootEl = null;
  var stageEl = null;
  var shadowsLayerEl = null;
  var avatarsLayerEl = null;
  var hitLayerEl = null;
  var hudLayerEl = null;
  var hudChipsEl = null;
  var hudBubblesEl = null;

  var assetBase = "assets/room25d/";
  var atlasBase = "assets/room3d/";
  var atlasCols = 4;
  var atlasRows = 2;
  var atlasPoses = POSES.slice();
  var atlasPoseMap = Object.assign({}, POSE_INDEX);
  var mountGen = 0;

  var onSelectCb = null;
  var resizeObs = null;
  var boundOnResize = null;
  var boundOnVis = null;
  var reducedMql = null;
  var boundOnReduced = null;
  var reducedMotion = false;

  var rafId = 0;
  var lastFrameTs = 0;
  var animTimeMs = 0;

  var geom = { hostW: 0, hostH: 0, scale: 1, stageW: PT_W, stageH: PT_H, offsetX: 0, offsetY: 0 };
  var selectedKey = null;
  var lastView = null;

  // Per-agent DOM node references, runtime motion/pose states, and active bubble nodes
  var nodes = {};
  var agentStates = {};
  var activeBubbleMap = {};
  var exitTimers = [];

  function clamp(v, lo, hi) {
    if (hi < lo) return lo;
    return v < lo ? lo : v > hi ? hi : v;
  }

  function easeInOutQuad(t) {
    return t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
  }

  function detectReducedMotion() {
    try {
      if (typeof global.matchMedia === "function") {
        return !!global.matchMedia("(prefers-reduced-motion: reduce)").matches;
      }
    } catch (_) {}
    return false;
  }

  function deriveAtlasBase(base) {
    var b = base.slice(-1) === "/" ? base : base + "/";
    if (b.slice(-8) === "room25d/") {
      return b.slice(0, -8) + "room3d/";
    }
    return "assets/room3d/";
  }

  function normCls(cls) {
    var s = String(cls || "idle").toLowerCase();
    if (VALID_CLS[s]) return s;
    if (s === "running" || s === "working" || s === "work" || s === "assembling" || s === "resuming") return "run";
    if (s === "blocked" || s === "error" || s === "failed" || s === "timeout" || s === "stalled" || s === "rejected") return "block";
    if (s === "complete" || s === "ok" || s === "approved" || s === "granted") return "done";
    if (s === "offline") return "off";
    return "idle";
  }

  function isElementVisible(el) {
    if (!el || !el.isConnected) return false;
    var cur = el;
    while (cur && cur.nodeType === 1) {
      if (cur.hidden) return false;
      var st = global.getComputedStyle ? global.getComputedStyle(cur) : null;
      if (st && (st.display === "none" || st.visibility === "hidden")) return false;
      cur = cur.parentElement;
    }
    var rect = el.getBoundingClientRect();
    return rect.width >= 2 && rect.height >= 2;
  }

  function projectRaw(x, y, z, g) {
    var uPt = CX_PT + KU * (x - z);
    var vPt = CY_PT + KV * (x + z) - KY * y;
    return {
      u: g.offsetX + uPt * g.scale,
      v: g.offsetY + vPt * g.scale
    };
  }

  function computeZIndex(x, z) {
    return Math.round((x + z) * 100);
  }

  function initAgentStates() {
    agentStates = {};
    SEATS.forEach(function (seat) {
      agentStates[seat.key] = {
        key: seat.key,
        cls: "idle",
        prevCls: null,
        pose: "idle_a",
        explicitPose: "",
        thinkingFlag: false,
        hasActiveBubble: false,
        lastBubble: "",
        lastTalkId: "",
        seenFirstView: false,
        talkUntilMs: 0,
        thinkUntilMs: 0,
        doneUntilMs: 0,
        interacting: false,
        atlasReady: false,
        atlasUrl: "",
        // Decorative movement offset in world meters
        offX: 0,
        offZ: 0,
        startX: 0,
        startZ: 0,
        targetX: 0,
        targetZ: 0,
        moveElapsedMs: 0,
        moveDurMs: 0,
        selReturnAtMs: 0,
        phaseMs: seat.idx * 280
      };
    });
  }

  function startMoveOffset(st, tx, tz, isReturn) {
    if (!st) return;
    if (reducedMotion) {
      st.offX = 0;
      st.offZ = 0;
      st.targetX = 0;
      st.targetZ = 0;
      st.moveDurMs = 0;
      st.moveElapsedMs = 0;
      applyMoveOffsetDOM(st);
      return;
    }
    var dx = tx - st.offX;
    var dz = tz - st.offZ;
    var distM = Math.hypot(dx, dz);
    if (distM < 0.005) {
      st.offX = tx;
      st.offZ = tz;
      st.targetX = tx;
      st.targetZ = tz;
      st.moveDurMs = 0;
      st.moveElapsedMs = 0;
      applyMoveOffsetDOM(st);
      return;
    }
    st.startX = st.offX;
    st.startZ = st.offZ;
    st.targetX = tx;
    st.targetZ = tz;
    st.moveElapsedMs = 0;
    // §3-3: 480ms/m ease-in-out, max 1200ms; seat >= 240ms / return >= 300ms
    var minDur = isReturn ? RETURN_MIN_MS : SEAT_MIN_MS;
    st.moveDurMs = clamp(Math.max(minDur, distM * MOVE_MS_PER_M), minDur, MOVE_MAX_MS);
  }

  function applyMoveOffsetDOM(st) {
    var n = nodes[st.key];
    var seat = SEAT_BY_KEY[st.key];
    if (!n || !seat) return;
    var dxPx = 0;
    var dyPx = 0;
    if (!reducedMotion && isReady && (Math.abs(st.offX) > 0.0001 || Math.abs(st.offZ) > 0.0001)) {
      var base = projectRaw(seat.x, 0, seat.z, geom);
      var cur = projectRaw(seat.x + st.offX, 0, seat.z + st.offZ, geom);
      dxPx = cur.u - base.u;
      dyPx = cur.v - base.v;
    }
    var xStr = dxPx.toFixed(2) + "px";
    var yStr = dyPx.toFixed(2) + "px";
    n.avatar.style.setProperty("--r25d-move-x", xStr);
    n.avatar.style.setProperty("--r25d-move-y", yStr);
    n.shadow.style.setProperty("--r25d-move-x", xStr);
    n.shadow.style.setProperty("--r25d-move-y", yStr);
  }

  function applySpritePoseDOM(st, poseName) {
    var n = nodes[st.key];
    if (!n) return;
    st.pose = poseName;
    n.avatar.setAttribute("data-pose", poseName);
    n.sprite.setAttribute("data-pose", poseName);
    if (!st.atlasReady) return;
    var idx = poseName in atlasPoseMap ? atlasPoseMap[poseName] : 0;
    var cols = atlasCols > 1 ? atlasCols : 4;
    var rows = atlasRows > 1 ? atlasRows : 2;
    var col = idx % cols;
    var row = Math.floor(idx / cols);
    var posX = cols > 1 ? (col / (cols - 1)) * 100 : 0;
    var posY = rows > 1 ? (row / (rows - 1)) * 100 : 0;
    n.sprite.style.backgroundPosition = posX.toFixed(4) + "% " + posY.toFixed(4) + "%";
  }

  function computePose(st, nowMs) {
    if (st.cls === "off") return "idle_a";
    if (st.cls === "block") return "trouble";
    if (st.explicitPose && (st.explicitPose in atlasPoseMap)) return st.explicitPose;

    // Done celebration window (default 2000ms after entering done), then settles to idle/talk
    if (st.cls === "done" && nowMs < st.doneUntilMs) {
      return "done";
    }

    if (st.cls === "run") {
      // Thinking state: awaiting sealed talk / thinking flag, or brief lead-in on fresh run entry with no bubble
      if (st.thinkingFlag || (!st.lastBubble && nowMs < st.thinkUntilMs)) {
        return "think";
      }
      // Speaking while running if a new bubble just arrived within talk window
      if (st.hasActiveBubble && nowMs < st.talkUntilMs) {
        return "talk";
      }
      // Typing 160ms x 2 frames ONLY when cls === 'run' (§3-3)
      if (reducedMotion) return "typing_a";
      var tIdx = Math.floor((nowMs + st.phaseMs) / TYPING_FRAME_MS) % 2;
      return tIdx === 0 ? "typing_a" : "typing_b";
    }

    // Active visible speech bubble on idle / post-done agent -> talk pose
    if (st.hasActiveBubble) {
      return "talk";
    }

    // Idle breathing 2400ms loop (idle_a <-> idle_b every 1200ms), paused on selection/interaction/reduced-motion
    if (reducedMotion || st.key === selectedKey || st.interacting) {
      return "idle_a";
    }
    var iIdx = Math.floor(((nowMs + st.phaseMs) % IDLE_BREATH_MS) / IDLE_HALF_MS);
    return iIdx === 0 ? "idle_a" : "idle_b";
  }

  function updateAllPoses(nowMs) {
    SEATS.forEach(function (seat) {
      var st = agentStates[seat.key];
      if (!st) return;
      var nextPose = computePose(st, nowMs);
      if (nextPose !== st.pose || (nodes[seat.key] && nodes[seat.key].avatar.getAttribute("data-pose") !== nextPose)) {
        applySpritePoseDOM(st, nextPose);
      }
    });
  }

  function stepAnimation(ts) {
    rafId = 0;
    if (!mounted) return;
    if (document.hidden) return;

    if (!lastFrameTs) lastFrameTs = ts;
    var dt = clamp(ts - lastFrameTs, 0, 100);
    lastFrameTs = ts;
    animTimeMs += dt;

    SEATS.forEach(function (seat) {
      var st = agentStates[seat.key];
      if (!st) return;

      // Return from brief selection workstation step after hold window
      if (st.selReturnAtMs > 0 && animTimeMs >= st.selReturnAtMs) {
        st.selReturnAtMs = 0;
        if (st.cls !== "run") {
          startMoveOffset(st, 0, 0, true);
        }
      }

      // Locomotion interpolation (§3-3 ease-in-out)
      if (st.moveDurMs > 0) {
        st.moveElapsedMs += dt;
        var u = Math.min(1, st.moveElapsedMs / st.moveDurMs);
        var e = easeInOutQuad(u);
        st.offX = st.startX + (st.targetX - st.startX) * e;
        st.offZ = st.startZ + (st.targetZ - st.startZ) * e;
        if (u >= 1) {
          st.offX = st.targetX;
          st.offZ = st.targetZ;
          st.moveDurMs = 0;
        }
        applyMoveOffsetDOM(st);
      }

      var nextPose = computePose(st, animTimeMs);
      if (nextPose !== st.pose) {
        applySpritePoseDOM(st, nextPose);
      }
    });

    if (!reducedMotion && !document.hidden) {
      rafId = global.requestAnimationFrame(stepAnimation);
    }
  }

  function ensureLoop() {
    if (!mounted || document.hidden || reducedMotion) return;
    if (!rafId && typeof global.requestAnimationFrame === "function") {
      lastFrameTs = 0;
      rafId = global.requestAnimationFrame(stepAnimation);
    }
  }

  function stopLoop() {
    if (rafId && typeof global.cancelAnimationFrame === "function") {
      global.cancelAnimationFrame(rafId);
    }
    rafId = 0;
    lastFrameTs = 0;
  }

  function loadAtlasForSeat(seat, relPath, gen) {
    var n = nodes[seat.key];
    var st = agentStates[seat.key];
    if (!n || !st) return;
    var url = relPath.indexOf("/") === 0 || relPath.indexOf("http") === 0
      ? relPath
      : atlasBase + relPath.replace(/^\.?\//, "");
    if (st.atlasUrl === url && st.atlasReady) return;
    st.atlasUrl = url;

    var img = new global.Image();
    img.decoding = "async";
    img.onload = function () {
      if (!mounted || gen !== mountGen) return;
      var curNode = nodes[seat.key];
      var curState = agentStates[seat.key];
      if (!curNode || !curState) return;
      curState.atlasReady = true;
      curNode.sprite.setAttribute("data-atlas", "ready");
      curNode.sprite.style.backgroundImage = 'url("' + url + '")';
      curNode.sprite.style.backgroundSize = (atlasCols * 100) + "% " + (atlasRows * 100) + "%";
      applySpritePoseDOM(curState, curState.pose);
    };
    img.onerror = function () {
      if (!mounted || gen !== mountGen) return;
      var curNode = nodes[seat.key];
      var curState = agentStates[seat.key];
      if (!curNode || !curState) return;
      curState.atlasReady = false;
      curNode.sprite.setAttribute("data-atlas", "fallback");
      curNode.sprite.style.backgroundImage = 'url("' + assetBase + seat.file + '")';
      curNode.sprite.style.backgroundSize = "contain";
      curNode.sprite.style.backgroundPosition = "50% 100%";
    };
    img.src = url;
  }

  function loadAtlasesAndManifest(gen) {
    // Start loading default atlas/<key>.webp immediately for zero delay
    SEATS.forEach(function (seat) {
      loadAtlasForSeat(seat, "atlas/" + seat.key + ".webp", gen);
    });

    // Also read manifest.json to respect declared pose order/grid/character atlas paths
    if (typeof global.fetch !== "function") return;
    global.fetch(atlasBase + "manifest.json", { cache: "default" })
      .then(function (r) { return r && r.ok ? r.json() : null; })
      .then(function (mf) {
        if (!mf || !mounted || gen !== mountGen) return;
        if (mf.frame && Number(mf.frame.cols) > 0 && Number(mf.frame.rows) > 0) {
          atlasCols = Number(mf.frame.cols);
          atlasRows = Number(mf.frame.rows);
        }
        if (Array.isArray(mf.poses) && mf.poses.length) {
          atlasPoses = mf.poses.map(String);
          atlasPoseMap = {};
          atlasPoses.forEach(function (p, i) { atlasPoseMap[p] = i; });
        }
        if (mf.characters && typeof mf.characters === "object") {
          SEATS.forEach(function (seat) {
            var ch = mf.characters[seat.key];
            if (ch && ch.atlas) {
              loadAtlasForSeat(seat, String(ch.atlas), gen);
            }
          });
        }
        updateAllPoses(animTimeMs);
      })
      .catch(function () { /* default atlas paths already attempted */ });
  }

  function measureAndLayout() {
    if (!mounted || !hostEl || !stageEl) {
      isReady = false;
      return false;
    }
    if (!isElementVisible(hostEl)) {
      isReady = false;
      return false;
    }
    var rect = hostEl.getBoundingClientRect();
    var w = rect.width;
    var h = rect.height;
    if (!(w >= 2 && h >= 2)) {
      isReady = false;
      return false;
    }

    var scale = Math.min(w / PT_W, h / PT_H);
    var stageW = PT_W * scale;
    var stageH = PT_H * scale;
    var offsetX = (w - stageW) * 0.5;
    var offsetY = (h - stageH) * 0.5;

    geom.hostW = w;
    geom.hostH = h;
    geom.scale = scale;
    geom.stageW = stageW;
    geom.stageH = stageH;
    geom.offsetX = offsetX;
    geom.offsetY = offsetY;

    stageEl.style.left = offsetX.toFixed(2) + "px";
    stageEl.style.top = offsetY.toFixed(2) + "px";
    stageEl.style.width = stageW.toFixed(2) + "px";
    stageEl.style.height = stageH.toFixed(2) + "px";

    var avH = AVATAR_HEIGHT_M * KY * scale;
    var avW = avH * AVATAR_ASPECT;
    var shW = avW * 0.92;
    var shH = shW * 0.42;

    SEATS.forEach(function (seat) {
      var n = nodes[seat.key];
      if (!n) return;
      var zIdx = computeZIndex(seat.x, seat.z);
      var footHost = projectRaw(seat.x, 0, seat.z, geom);
      var footStageU = footHost.u - offsetX;
      var footStageV = footHost.v - offsetY;

      // Layer 4: Contact shadow centered on floor pivot (x, 0, z)
      n.shadow.style.left = footStageU.toFixed(2) + "px";
      n.shadow.style.top = footStageV.toFixed(2) + "px";
      n.shadow.style.width = shW.toFixed(2) + "px";
      n.shadow.style.height = shH.toFixed(2) + "px";

      // Layer 5: Avatar billboard (feet pivot y=0 at bottom center)
      n.avatar.style.left = footStageU.toFixed(2) + "px";
      n.avatar.style.top = footStageV.toFixed(2) + "px";
      n.avatar.style.width = avW.toFixed(2) + "px";
      n.avatar.style.height = avH.toFixed(2) + "px";
      n.avatar.style.zIndex = String(zIdx);

      // Transparent 44x44px touch target aligned strictly to projected body center (x, HIT_ANCHOR_Y_M, z)
      var hitHost = projectRaw(seat.x, HIT_ANCHOR_Y_M, seat.z, geom);
      n.hit.style.left = hitHost.u.toFixed(2) + "px";
      n.hit.style.top = hitHost.v.toFixed(2) + "px";
      n.hit.style.zIndex = String(zIdx);

      // Layer 7: Name/Status chip positioned cleanly at projected foot pivot
      if (n.chip) {
        var chipLeft = clamp(footHost.u, 42, geom.hostW - 42);
        var chipTop = clamp(footHost.v + 3, 8, geom.hostH - 24);
        n.chip.style.left = chipLeft.toFixed(2) + "px";
        n.chip.style.top = chipTop.toFixed(2) + "px";
      }

      if (agentStates[seat.key]) {
        applyMoveOffsetDOM(agentStates[seat.key]);
      }
    });

    isReady = true;
    renderBubbles();
    return true;
  }

  function normalizeAgentList(view) {
    var byKey = {};
    var incoming = (view && Array.isArray(view.agents)) ? view.agents : [];
    for (var i = 0; i < incoming.length; i++) {
      var item = incoming[i];
      if (item && item.key) byKey[String(item.key)] = item;
    }
    return SEATS.map(function (seat) {
      var src = byKey[seat.key] || {};
      var talkId = "";
      if (typeof src.talkId === "string" && src.talkId.trim()) {
        talkId = src.talkId.trim();
      } else if (typeof src.talk_id === "string" && src.talk_id.trim()) {
        talkId = src.talk_id.trim();
      }
      var rawCls = String(src.cls || "idle").toLowerCase();
      var thinking = !!(src.thinking || src.awaitingTalk || src.talkPending || rawCls === "think" || rawCls === "reviewing");
      var explicitPose = (typeof src.pose === "string" && src.pose.trim()) ? src.pose.trim() : "";
      return {
        key: seat.key,
        name: src.name ? String(src.name) : seat.name,
        hex: seat.hex,
        cls: normCls(src.cls),
        label: src.label ? String(src.label) : "대기",
        line: src.line ? String(src.line) : "",
        now: src.now ? String(src.now) : "",
        bubble: src.bubble ? String(src.bubble).trim() : "",
        talkId: talkId,
        thinking: thinking,
        explicitPose: explicitPose
      };
    });
  }

  function retireBubbleNode(el) {
    if (!el || !el.parentNode) return;
    if (reducedMotion || document.hidden) {
      el.parentNode.removeChild(el);
      return;
    }
    // Swap class so active .r25d-bubble count stays strictly <= MAX_BUBBLES while 120ms exit runs
    el.className = "r25d-bubble-exit";
    var tid = global.setTimeout(function () {
      if (el.parentNode) el.parentNode.removeChild(el);
    }, BUBBLE_EXIT_MS + 20);
    exitTimers.push(tid);
  }

  function renderBubbles() {
    if (!mounted || !hudBubblesEl || !isReady) return;

    var list = lastView ? normalizeAgentList(lastView).filter(function (a) {
      return a.bubble.length > 0;
    }) : [];

    // Priority: selected agent first -> run -> block -> done -> idle -> off
    list.sort(function (a, b) {
      var sa = (a.key === selectedKey) ? 1 : 0;
      var sb = (b.key === selectedKey) ? 1 : 0;
      if (sa !== sb) return sb - sa;
      var pa = CLS_PRIORITY[a.cls] || 0;
      var pb = CLS_PRIORITY[b.cls] || 0;
      if (pa !== pb) return pb - pa;
      return 0;
    });

    var active = list.slice(0, MAX_BUBBLES);
    var activeKeys = {};
    active.forEach(function (a) { activeKeys[a.key] = a; });

    // Update per-agent hasActiveBubble flag for talk pose mapping
    SEATS.forEach(function (seat) {
      if (agentStates[seat.key]) {
        agentStates[seat.key].hasActiveBubble = !!activeKeys[seat.key];
      }
    });

    // Retire bubbles no longer in active set with smooth 120ms exit transition
    Object.keys(activeBubbleMap).forEach(function (k) {
      if (!activeKeys[k]) {
        retireBubbleNode(activeBubbleMap[k].el);
        delete activeBubbleMap[k];
      }
    });

    if (!active.length) {
      updateAllPoses(animTimeMs);
      return;
    }

    var bubbleW = geom.hostW < 640 ? 180 : 240;
    if (geom.hostW - 16 < bubbleW) bubbleW = Math.max(120, geom.hostW - 16);
    var placedRects = [];

    active.forEach(function (agent) {
      var seat = SEAT_BY_KEY[agent.key];
      if (!seat) return;

      var existing = activeBubbleMap[agent.key];
      var el;
      var isNew = false;

      if (existing && existing.el && existing.el.parentNode === hudBubblesEl) {
        el = existing.el;
        el.style.width = bubbleW + "px";
        existing.whoEl.textContent = agent.name;
        existing.lblEl.textContent = agent.label;
        existing.txtEl.textContent = agent.bubble;
        // P3-S12 hook: set data-talk-id only when talkId is provided, omit otherwise
        if (agent.talkId) {
          el.setAttribute("data-talk-id", agent.talkId);
        } else {
          el.removeAttribute("data-talk-id");
        }
      } else {
        isNew = true;
        el = document.createElement("div");
        el.className = "r25d-bubble";
        el.setAttribute("data-key", agent.key);
        el.setAttribute("role", "status");
        if (agent.talkId) {
          el.setAttribute("data-talk-id", agent.talkId);
        }
        el.style.width = bubbleW + "px";

        var head = document.createElement("div");
        head.className = "r25d-bubble-head";
        var bar = document.createElement("span");
        bar.className = "r25d-bubble-bar";
        var who = document.createElement("span");
        who.className = "r25d-bubble-who";
        who.textContent = agent.name;
        var lbl = document.createElement("span");
        lbl.className = "r25d-bubble-label";
        lbl.textContent = agent.label;
        head.appendChild(bar);
        head.appendChild(who);
        head.appendChild(lbl);

        var txt = document.createElement("p");
        txt.className = "r25d-bubble-text";
        txt.textContent = agent.bubble;

        el.appendChild(head);
        el.appendChild(txt);
        hudBubblesEl.appendChild(el);

        activeBubbleMap[agent.key] = {
          el: el,
          whoEl: who,
          lblEl: lbl,
          txtEl: txt
        };
      }

      // Measure actual rendered height to place bubble bottom cleanly above head (72px offset, clamped)
      var bh = el.offsetHeight || 54;
      var headPos = projectRaw(seat.x, AVATAR_HEIGHT_M, seat.z, geom);
      var left = clamp(headPos.u - bubbleW * 0.5, 8, geom.hostW - bubbleW - 8);
      var top = clamp(headPos.v - Math.max(BUBBLE_HEAD_GAP_PX, bh + 12), 8, geom.hostH - bh - 8);

      // Avoid overlap between the two concurrent bubbles
      for (var p = 0; p < placedRects.length; p++) {
        var prev = placedRects[p];
        var overlapX = left < prev.left + prev.width + 6 && left + bubbleW + 6 > prev.left;
        var overlapY = top < prev.top + prev.height + 6 && top + bh + 6 > prev.top;
        if (overlapX && overlapY) {
          var tryUp = prev.top - bh - 8;
          if (tryUp >= 8) {
            top = tryUp;
          } else {
            var tryRight = prev.left + prev.width + 8;
            var tryLeft = prev.left - bubbleW - 8;
            if (tryRight + bubbleW <= geom.hostW - 8) {
              left = tryRight;
            } else if (tryLeft >= 8) {
              left = tryLeft;
            } else {
              top = clamp(prev.top + prev.height + 8, 8, geom.hostH - bh - 8);
            }
          }
        }
      }

      el.style.left = left.toFixed(1) + "px";
      el.style.top = top.toFixed(1) + "px";
      placedRects.push({ left: left, top: top, width: bubbleW, height: bh });

      // Trigger smooth 160ms enter transition (scale 0.97 -> 1)
      if (isNew) {
        void el.offsetWidth;
        el.classList.add("is-open");
      } else {
        el.classList.add("is-open");
      }
    });

    updateAllPoses(animTimeMs);
  }

  function applySelection(triggerStep) {
    SEATS.forEach(function (seat) {
      var n = nodes[seat.key];
      var st = agentStates[seat.key];
      if (!n) return;
      var on = seat.key === selectedKey;
      n.avatar.setAttribute("data-selected", on ? "true" : "false");
      n.shadow.setAttribute("data-selected", on ? "true" : "false");
      if (n.chip) n.chip.setAttribute("data-selected", on ? "true" : "false");
      n.hit.setAttribute("aria-pressed", on ? "true" : "false");

      if (st && triggerStep) {
        if (on && st.cls !== "run") {
          startMoveOffset(st, seat.workDx * 0.75, seat.workDz * 0.75, false);
          st.selReturnAtMs = animTimeMs + SELECT_STEP_HOLD_MS;
        } else if (!on && st.cls !== "run" && (Math.abs(st.offX) > 0.005 || Math.abs(st.offZ) > 0.005)) {
          st.selReturnAtMs = 0;
          startMoveOffset(st, 0, 0, true);
        }
      }
    });
    updateAllPoses(animTimeMs);
  }

  function applyAgentViews(view) {
    var list = normalizeAgentList(view);
    var prevSel = selectedKey;
    if (view && "sel" in view) {
      selectedKey = view.sel ? String(view.sel) : null;
    }

    list.forEach(function (a) {
      var n = nodes[a.key];
      var st = agentStates[a.key];
      var seat = SEAT_BY_KEY[a.key];
      if (!n || !st || !seat) return;

      var clsChanged = st.prevCls !== a.cls;
      var bubbleChanged = a.bubble !== st.lastBubble || a.talkId !== st.lastTalkId;

      if (clsChanged) {
        if (a.cls === "run") {
          startMoveOffset(st, seat.workDx, seat.workDz, false);
          st.selReturnAtMs = 0;
          // Brief think lead-in on fresh run transition when no bubble yet
          if (!a.bubble) {
            st.thinkUntilMs = animTimeMs + THINK_LEAD_MS;
          } else {
            st.thinkUntilMs = 0;
          }
        } else if (st.prevCls === "run") {
          startMoveOffset(st, 0, 0, true);
          st.thinkUntilMs = 0;
        }

        if (a.cls === "done") {
          st.doneUntilMs = animTimeMs + DONE_HOLD_MS;
        } else {
          st.doneUntilMs = 0;
        }
        st.prevCls = a.cls;
      }

      if (a.bubble && bubbleChanged) {
        // Trigger speaking window on newly arriving bubble (for already-running agents)
        if (st.seenFirstView || a.cls !== "run") {
          st.talkUntilMs = animTimeMs + TALK_RUN_WINDOW_MS;
        }
      } else if (!a.bubble) {
        st.talkUntilMs = 0;
      }

      st.cls = a.cls;
      st.thinkingFlag = a.thinking;
      st.explicitPose = a.explicitPose;
      st.lastBubble = a.bubble;
      st.lastTalkId = a.talkId;
      st.seenFirstView = true;

      n.avatar.setAttribute("data-cls", a.cls);
      n.shadow.setAttribute("data-cls", a.cls);
      if (n.chip) n.chip.setAttribute("data-cls", a.cls);
      n.nameEl.textContent = a.name;
      n.stateEl.textContent = a.label;
      n.hit.setAttribute("aria-label", a.name + " (" + a.label + ")");
      n.sprite.setAttribute("aria-label", a.name);
    });

    applySelection(selectedKey !== prevSel);
    renderBubbles();
    ensureLoop();
  }

  function handleSelect(key) {
    selectedKey = key || null;
    applySelection(true);
    renderBubbles();
    if (typeof onSelectCb === "function") {
      try { onSelectCb(selectedKey); } catch (_) {}
    }
  }

  function buildDOM() {
    rootEl = document.createElement("div");
    rootEl.className = "r25d-root";
    rootEl.setAttribute("data-room25d", VERSION);

    var atmo = document.createElement("div");
    atmo.className = "r25d-atmosphere";
    atmo.setAttribute("aria-hidden", "true");
    rootEl.appendChild(atmo);

    stageEl = document.createElement("div");
    stageEl.className = "r25d-stage";
    rootEl.appendChild(stageEl);

    // Static WebP layers (1, 2, 3) before shadows & avatars, and layer 6 after avatars
    var nearLayerImg = null;
    STATIC_LAYERS.forEach(function (spec) {
      var img = document.createElement("img");
      img.className = "r25d-static-layer " + spec.cls;
      img.src = assetBase + spec.file;
      img.alt = spec.alt;
      img.width = 1344;
      img.height = 1002;
      img.decoding = "async";
      img.draggable = false;
      img.setAttribute("data-layer", String(spec.layer));
      img.setAttribute("aria-hidden", "true");
      if (spec.layer === 6) {
        nearLayerImg = img;
      } else {
        stageEl.appendChild(img);
      }
    });

    // Layer 4: Contact Shadows
    shadowsLayerEl = document.createElement("div");
    shadowsLayerEl.className = "r25d-layer-shadows";
    shadowsLayerEl.setAttribute("data-layer", "4");
    shadowsLayerEl.setAttribute("aria-hidden", "true");
    stageEl.appendChild(shadowsLayerEl);

    // Layer 5: Avatars (in unified stage stacking context)
    avatarsLayerEl = document.createElement("div");
    avatarsLayerEl.className = "r25d-layer-avatars";
    avatarsLayerEl.setAttribute("data-layer", "5");
    stageEl.appendChild(avatarsLayerEl);

    // Layer 6: Near Foreground WebP
    if (nearLayerImg) stageEl.appendChild(nearLayerImg);

    // Transparent 44x44px Touch Buttons (hostEl space for exact clientX/Y alignment)
    hitLayerEl = document.createElement("div");
    hitLayerEl.className = "r25d-hit-layer";
    hitLayerEl.setAttribute("role", "group");
    hitLayerEl.setAttribute("aria-label", "사무실 에이전트 선택");
    rootEl.appendChild(hitLayerEl);

    // Layer 7: HUD (Name Chips + Speech Bubbles)
    hudLayerEl = document.createElement("div");
    hudLayerEl.className = "r25d-layer-hud";
    hudLayerEl.setAttribute("data-layer", "7");

    hudChipsEl = document.createElement("div");
    hudChipsEl.className = "r25d-hud-chips";
    hudChipsEl.setAttribute("aria-hidden", "true");
    hudLayerEl.appendChild(hudChipsEl);

    hudBubblesEl = document.createElement("div");
    hudBubblesEl.className = "r25d-hud-bubbles";
    hudLayerEl.appendChild(hudBubblesEl);

    rootEl.appendChild(hudLayerEl);

    nodes = {};
    SEATS.forEach(function (seat) {
      // Shadow decal
      var sh = document.createElement("div");
      sh.className = "r25d-shadow";
      sh.setAttribute("data-key", seat.key);
      sh.setAttribute("data-cls", "idle");
      sh.setAttribute("data-selected", "false");
      shadowsLayerEl.appendChild(sh);

      // Avatar container
      var av = document.createElement("div");
      av.className = "r25d-avatar";
      av.setAttribute("data-key", seat.key);
      av.setAttribute("data-cls", "idle");
      av.setAttribute("data-selected", "false");
      av.setAttribute("data-pose", "idle_a");
      av.setAttribute("data-interacting", "false");

      var ring = document.createElement("span");
      ring.className = "r25d-ring";
      ring.setAttribute("aria-hidden", "true");
      av.appendChild(ring);

      // Pose-switching 8-frame WebP atlas sprite (with immediate P2 single-pose fallback)
      var sprite = document.createElement("div");
      sprite.className = "r25d-sprite";
      sprite.setAttribute("role", "img");
      sprite.setAttribute("aria-label", seat.name);
      sprite.setAttribute("data-pose", "idle_a");
      sprite.setAttribute("data-atlas", "fallback");
      sprite.style.backgroundImage = 'url("' + assetBase + seat.file + '")';
      av.appendChild(sprite);
      avatarsLayerEl.appendChild(av);

      // Layer 7 Name + Status Chip (unoccluded by avatars & foreground decor)
      var chip = document.createElement("div");
      chip.className = "r25d-chip";
      chip.setAttribute("data-key", seat.key);
      chip.setAttribute("data-cls", "idle");
      chip.setAttribute("data-selected", "false");
      var dot = document.createElement("span");
      dot.className = "r25d-dot";
      dot.setAttribute("aria-hidden", "true");
      var nameEl = document.createElement("span");
      nameEl.className = "r25d-name";
      nameEl.textContent = seat.name;
      var stateEl = document.createElement("span");
      stateEl.className = "r25d-state";
      stateEl.textContent = "대기";
      chip.appendChild(dot);
      chip.appendChild(nameEl);
      chip.appendChild(stateEl);
      hudChipsEl.appendChild(chip);

      // 44x44px transparent DOM touch button
      var hit = document.createElement("button");
      hit.type = "button";
      hit.className = "r25d-hit";
      hit.setAttribute("data-key", seat.key);
      hit.setAttribute("aria-label", seat.name + " (대기)");
      hit.setAttribute("aria-pressed", "false");
      hit.addEventListener("pointerenter", function () {
        if (agentStates[seat.key]) {
          agentStates[seat.key].interacting = true;
          av.setAttribute("data-interacting", "true");
          updateAllPoses(animTimeMs);
        }
      });
      hit.addEventListener("pointerleave", function () {
        if (agentStates[seat.key]) {
          agentStates[seat.key].interacting = false;
          av.setAttribute("data-interacting", "false");
          updateAllPoses(animTimeMs);
        }
      });
      hit.addEventListener("click", function (ev) {
        ev.stopPropagation();
        handleSelect(seat.key);
      });
      hitLayerEl.appendChild(hit);

      nodes[seat.key] = {
        shadow: sh,
        avatar: av,
        sprite: sprite,
        chip: chip,
        nameEl: nameEl,
        stateEl: stateEl,
        hit: hit
      };
    });
  }

  function updateVisibilityPause() {
    if (!rootEl) return;
    var hidden = !!document.hidden;
    rootEl.classList.toggle("r25d-paused", hidden);
    if (hidden) {
      stopLoop();
    } else {
      ensureLoop();
    }
  }

  function handleReducedMotionChange() {
    reducedMotion = detectReducedMotion();
    if (reducedMotion) {
      stopLoop();
      SEATS.forEach(function (seat) {
        var st = agentStates[seat.key];
        if (st) {
          st.offX = 0;
          st.offZ = 0;
          st.moveDurMs = 0;
          applyMoveOffsetDOM(st);
        }
      });
      updateAllPoses(animTimeMs);
    } else {
      ensureLoop();
    }
  }

  // ---- Public API (exact contract preserved from P2-S6 / P2-S7) ----
  var Room25D = {
    version: VERSION,

    mount: function (el, opts) {
      if (mounted) return false;
      if (!el || el.nodeType !== 1) return false;

      opts = opts || {};
      hostEl = el;
      mountGen += 1;
      onSelectCb = typeof opts.onSelect === "function" ? opts.onSelect : null;
      assetBase = typeof opts.assetBase === "string" && opts.assetBase
        ? (opts.assetBase.slice(-1) === "/" ? opts.assetBase : opts.assetBase + "/")
        : "assets/room25d/";
      atlasBase = typeof opts.atlasBase === "string" && opts.atlasBase
        ? (opts.atlasBase.slice(-1) === "/" ? opts.atlasBase : opts.atlasBase + "/")
        : deriveAtlasBase(assetBase);

      atlasCols = 4;
      atlasRows = 2;
      atlasPoses = POSES.slice();
      atlasPoseMap = Object.assign({}, POSE_INDEX);
      reducedMotion = detectReducedMotion();
      animTimeMs = 0;
      activeBubbleMap = {};
      exitTimers = [];

      initAgentStates();
      buildDOM();
      hostEl.appendChild(rootEl);
      mounted = true;

      boundOnResize = function () { Room25D.resize(); };
      boundOnVis = function () { updateVisibilityPause(); };
      boundOnReduced = function () { handleReducedMotionChange(); };
      global.addEventListener("resize", boundOnResize);
      document.addEventListener("visibilitychange", boundOnVis);

      if (typeof global.matchMedia === "function") {
        try {
          reducedMql = global.matchMedia("(prefers-reduced-motion: reduce)");
          if (reducedMql && typeof reducedMql.addEventListener === "function") {
            reducedMql.addEventListener("change", boundOnReduced);
          } else if (reducedMql && typeof reducedMql.addListener === "function") {
            reducedMql.addListener(boundOnReduced);
          }
        } catch (_) {
          reducedMql = null;
        }
      }

      if (typeof global.ResizeObserver === "function") {
        resizeObs = new global.ResizeObserver(boundOnResize);
        resizeObs.observe(hostEl);
      }

      loadAtlasesAndManifest(mountGen);
      updateVisibilityPause();
      measureAndLayout();
      if (lastView) applyAgentViews(lastView);
      ensureLoop();
      return true;
    },

    render: function (view) {
      lastView = view || { agents: [], sel: selectedKey };
      if (!mounted) return;
      if (!isReady) measureAndLayout();
      applyAgentViews(lastView);
    },

    setSelected: function (key) {
      selectedKey = key ? String(key) : null;
      if (!mounted) return;
      applySelection(true);
      renderBubbles();
    },

    project: function (x, y, z) {
      if (mounted && !isReady) measureAndLayout();
      if (!isReady) return { u: 0, v: 0 };
      return projectRaw(Number(x) || 0, Number(y) || 0, Number(z) || 0, geom);
    },

    hitTest: function (clientX, clientY) {
      if (!mounted || !isReady || !hostEl) return null;
      var cx = Number(clientX);
      var cy = Number(clientY);
      if (!isFinite(cx) || !isFinite(cy)) return null;

      // Test 44x44 touch buttons in front-to-back zIndex order
      for (var i = 0; i < SEATS_FRONT_FIRST.length; i++) {
        var seat = SEATS_FRONT_FIRST[i];
        var n = nodes[seat.key];
        if (!n || !n.hit) continue;
        var r = n.hit.getBoundingClientRect();
        if (r.width > 0 && r.height > 0 && cx >= r.left && cx <= r.right && cy >= r.top && cy <= r.bottom) {
          return seat.key;
        }
      }
      return null;
    },

    resize: function () {
      if (!mounted) return;
      measureAndLayout();
    },

    destroy: function () {
      if (!mounted) return;
      mountGen += 1;
      stopLoop();
      for (var i = 0; i < exitTimers.length; i++) {
        global.clearTimeout(exitTimers[i]);
      }
      exitTimers = [];
      if (resizeObs) {
        try { resizeObs.disconnect(); } catch (_) {}
        resizeObs = null;
      }
      if (boundOnResize) {
        global.removeEventListener("resize", boundOnResize);
        boundOnResize = null;
      }
      if (boundOnVis) {
        document.removeEventListener("visibilitychange", boundOnVis);
        boundOnVis = null;
      }
      if (reducedMql && boundOnReduced) {
        try {
          if (typeof reducedMql.removeEventListener === "function") {
            reducedMql.removeEventListener("change", boundOnReduced);
          } else if (typeof reducedMql.removeListener === "function") {
            reducedMql.removeListener(boundOnReduced);
          }
        } catch (_) {}
        reducedMql = null;
        boundOnReduced = null;
      }
      if (rootEl && rootEl.parentNode) {
        rootEl.parentNode.removeChild(rootEl);
      }
      mounted = false;
      isReady = false;
      hostEl = null;
      rootEl = null;
      stageEl = null;
      shadowsLayerEl = null;
      avatarsLayerEl = null;
      hitLayerEl = null;
      hudLayerEl = null;
      hudChipsEl = null;
      hudBubblesEl = null;
      onSelectCb = null;
      nodes = {};
      agentStates = {};
      activeBubbleMap = {};
    },

    ready: function () {
      if (!mounted) return false;
      if (!isElementVisible(hostEl)) {
        isReady = false;
        return false;
      }
      if (!isReady) measureAndLayout();
      return isReady;
    }
  };

  global.Room25D = Room25D;
})(typeof window !== "undefined" ? window : globalThis);
