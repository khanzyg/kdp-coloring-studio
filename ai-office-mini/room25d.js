/* ============================================================================
   ai-office-mini/room25d.js — High-Quality 2.5D Atelier Renderer (P2-S6)
   Master spec: docs/03-plans/2026-12-17-uiux-master-spec.md (§1, §3-1, §4)
   Contract:
     window.Room25D = {
       version: "p2-s6-1",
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
   ========================================================================== */
(function (global) {
  "use strict";

  var VERSION = "p2-s6-1";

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

  var STATIC_LAYERS = [
    { layer: 1, cls: "r25d-layer-backdrop", file: "layer-backdrop.webp", alt: "창밖 야경과 헤링본 우드 바닥" },
    { layer: 2, cls: "r25d-layer-shell",    file: "layer-shell.webp",    alt: "아틀리에 벽과 창틀" },
    { layer: 3, cls: "r25d-layer-far",      file: "layer-far.webp",      alt: "사무실 뒤 가구와 작업대" },
    { layer: 6, cls: "r25d-layer-near",     file: "layer-near.webp",     alt: "코퍼 펜던트와 전경 소품" }
  ];

  // Canonical 6-agent roster matching v5.js ROSTER keys & Master Spec §1/§3-1
  var SEATS = [
    { key: "codex",   name: "코덱스",   hex: "#2dd4a7", x: -2.2, y: 0, z: -1.4, file: "av-codex.webp" },
    { key: "claude",  name: "클로드",   hex: "#fb923c", x:  2.2, y: 0, z: -1.4, file: "av-claude.webp" },
    { key: "gemini",  name: "제미나이", hex: "#7c9dff", x: -2.2, y: 0, z:  1.4, file: "av-gemini.webp" },
    { key: "grok",    name: "그록",     hex: "#c084fc", x:  2.2, y: 0, z:  1.4, file: "av-grok.webp" },
    { key: "muse",    name: "말랑이",   hex: "#ff7ac8", x:  0.0, y: 0, z:  2.6, file: "av-muse.webp" },
    { key: "mungchi", name: "뭉치",     hex: "#38bdf8", x:  0.0, y: 0, z: -2.6, file: "av-mungchi.webp" }
  ];

  var SEAT_BY_KEY = {};
  SEATS.forEach(function (s) {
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
  var onSelectCb = null;
  var resizeObs = null;
  var boundOnResize = null;
  var boundOnVis = null;

  var geom = { hostW: 0, hostH: 0, scale: 1, stageW: PT_W, stageH: PT_H, offsetX: 0, offsetY: 0 };
  var selectedKey = null;
  var lastView = null;

  // Per-agent DOM node references
  var nodes = {};

  function clamp(v, lo, hi) {
    if (hi < lo) return lo;
    return v < lo ? lo : v > hi ? hi : v;
  }

  function normCls(cls) {
    var s = String(cls || "idle").toLowerCase();
    if (VALID_CLS[s]) return s;
    if (s === "running" || s === "working" || s === "work") return "run";
    if (s === "blocked" || s === "error" || s === "failed" || s === "timeout") return "block";
    if (s === "complete" || s === "ok" || s === "approved") return "done";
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

      // Transparent 44x44px touch target aligned to projected body center (x, HIT_ANCHOR_Y_M, z)
      var hitHost = projectRaw(seat.x, HIT_ANCHOR_Y_M, seat.z, geom);
      n.hit.style.left = hitHost.u.toFixed(2) + "px";
      n.hit.style.top = hitHost.v.toFixed(2) + "px";
      n.hit.style.zIndex = String(zIdx);

      // Layer 7: Name/Status chip positioned cleanly at projected foot pivot (above avatars & near decor)
      if (n.chip) {
        var chipLeft = clamp(footHost.u, 42, geom.hostW - 42);
        var chipTop = clamp(footHost.v + 3, 8, geom.hostH - 24);
        n.chip.style.left = chipLeft.toFixed(2) + "px";
        n.chip.style.top = chipTop.toFixed(2) + "px";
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
      return {
        key: seat.key,
        name: src.name ? String(src.name) : seat.name,
        hex: seat.hex,
        cls: normCls(src.cls),
        label: src.label ? String(src.label) : "대기",
        line: src.line ? String(src.line) : "",
        now: src.now ? String(src.now) : "",
        bubble: src.bubble ? String(src.bubble).trim() : ""
      };
    });
  }

  function renderBubbles() {
    if (!mounted || !hudBubblesEl || !isReady) return;
    hudBubblesEl.textContent = "";
    if (!lastView) return;

    var list = normalizeAgentList(lastView).filter(function (a) {
      return a.bubble.length > 0;
    });
    if (!list.length) return;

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
    var bubbleW = geom.hostW < 640 ? 180 : 240;
    if (geom.hostW - 16 < bubbleW) bubbleW = Math.max(120, geom.hostW - 16);
    var placedRects = [];

    active.forEach(function (agent) {
      var seat = SEAT_BY_KEY[agent.key];
      if (!seat) return;

      var el = document.createElement("div");
      el.className = "r25d-bubble";
      el.setAttribute("data-key", agent.key);
      el.setAttribute("role", "status");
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

      // Measure actual rendered height to place bubble bottom cleanly above head (72px offset, clamped)
      var bh = el.offsetHeight || 54;
      var headPos = projectRaw(seat.x, AVATAR_HEIGHT_M, seat.z, geom);
      var left = clamp(headPos.u - bubbleW * 0.5, 8, geom.hostW - bubbleW - 8);
      var top = clamp(headPos.v - Math.max(BUBBLE_HEAD_GAP_PX, bh + 12), 8, geom.hostH - bh - 8);

      // Avoid overlap between the two concurrent bubbles: shift horizontally or upward first, never over avatar heads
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

      // Trigger smooth enter transition
      el.classList.add("is-open");
    });
  }

  function applySelection() {
    SEATS.forEach(function (seat) {
      var n = nodes[seat.key];
      if (!n) return;
      var on = seat.key === selectedKey;
      n.avatar.setAttribute("data-selected", on ? "true" : "false");
      n.shadow.setAttribute("data-selected", on ? "true" : "false");
      if (n.chip) n.chip.setAttribute("data-selected", on ? "true" : "false");
      n.hit.setAttribute("aria-pressed", on ? "true" : "false");
    });
  }

  function applyAgentViews(view) {
    var list = normalizeAgentList(view);
    list.forEach(function (a) {
      var n = nodes[a.key];
      if (!n) return;
      n.avatar.setAttribute("data-cls", a.cls);
      n.shadow.setAttribute("data-cls", a.cls);
      if (n.chip) n.chip.setAttribute("data-cls", a.cls);
      n.nameEl.textContent = a.name;
      n.stateEl.textContent = a.label;
      n.hit.setAttribute("aria-label", a.name + " (" + a.label + ")");
    });
    if (view && "sel" in view) {
      selectedKey = view.sel ? String(view.sel) : null;
    }
    applySelection();
    renderBubbles();
  }

  function handleSelect(key) {
    selectedKey = key || null;
    applySelection();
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

      var ring = document.createElement("span");
      ring.className = "r25d-ring";
      ring.setAttribute("aria-hidden", "true");
      av.appendChild(ring);

      var sprite = document.createElement("img");
      sprite.className = "r25d-sprite";
      sprite.src = assetBase + seat.file;
      sprite.alt = seat.name;
      sprite.width = 256;
      sprite.height = 384;
      sprite.decoding = "async";
      sprite.draggable = false;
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
    rootEl.classList.toggle("r25d-paused", !!document.hidden);
  }

  // ---- Public API (exact contract for P2-S7 integration) ----
  var Room25D = {
    version: VERSION,

    mount: function (el, opts) {
      if (mounted) return false;
      if (!el || el.nodeType !== 1) return false;

      opts = opts || {};
      hostEl = el;
      onSelectCb = typeof opts.onSelect === "function" ? opts.onSelect : null;
      assetBase = typeof opts.assetBase === "string" && opts.assetBase
        ? (opts.assetBase.slice(-1) === "/" ? opts.assetBase : opts.assetBase + "/")
        : "assets/room25d/";

      buildDOM();
      hostEl.appendChild(rootEl);
      mounted = true;

      boundOnResize = function () { Room25D.resize(); };
      boundOnVis = function () { updateVisibilityPause(); };
      global.addEventListener("resize", boundOnResize);
      document.addEventListener("visibilitychange", boundOnVis);

      if (typeof global.ResizeObserver === "function") {
        resizeObs = new global.ResizeObserver(boundOnResize);
        resizeObs.observe(hostEl);
      }

      updateVisibilityPause();
      measureAndLayout();
      if (lastView) applyAgentViews(lastView);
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
      applySelection();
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
