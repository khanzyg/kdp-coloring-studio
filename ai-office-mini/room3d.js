/* ============================================================================
   ai-office-mini/room3d.js — Warm Midnight Atelier 3D Room Scene (P3-S10)
   Master spec: docs/03-plans/2026-12-17-uiux-master-spec.md (§1, §2-2, §3-1..§3-4)
   Contract:
     window.Room3D = {
       version: "p3-s10-1",
       build(renderer, host, opts) -> boolean,
       update(view, dt) -> void,
       syncView(view) -> void,
       setPose(key, pose) -> void,
       setSelected(key) -> void,
       setEnv(envName) -> void,
       setAction(action) -> void,
       setInteraction(active) -> void,
       zoom(factor) -> void,
       panBy(dxPx, dyPx) -> void,
       focusSeat(key) -> void,
       resetView(animate) -> void,
       hitTest(clientX, clientY) -> string|null,
       project(x, y, z) -> { x, y, u, v, clientX, clientY, visible },
       resize() -> void,
       dispose() -> void,
       diagnostics() -> object
     }
   Rules:
   - Offline only (zero external CDN/fonts/images)
   - Three.js local vendor r160 (SRGBColorSpace/ACESFilmicToneMapping guarded)
   - OrthographicCamera azimuth 45 deg, elevation 35.264 deg, auto-fit 390/1440
   - Zero Bloom / zero post-processing (emissive screen texture + additive plane)
   - Budgets (§3-4): PC <=25k tris / <=35 calls / <=24MB VRAM / DPR<=2
                     Phone <=15k tris / <=25 calls / <=12MB VRAM / DPR<=1.25
   - 8-pose atlas (assets/room3d/manifest.json + atlas/<key>.webp 1024x768 4x2)
     with automatic fallback to assets/room25d/av-<key>.webp
   ========================================================================== */
(function (global) {
  "use strict";

  var VERSION = "p3-s10-1";
  var AZIMUTH_RAD = Math.PI / 4;                  // 45 deg
  var ELEVATION_RAD = Math.atan(1 / Math.SQRT2);  // 35.2643897 deg (true isometric)
  var CAM_DIST = 26;

  var AVATAR_GEO_W = 0.95;
  var AVATAR_GEO_H = 1.35;
  var AVATAR_HEIGHT_M = 1.60;                     // §3-2: pivot y=0, height 1.6m
  var AVATAR_ASPECT = 256 / 384;                  // 2:3
  var AVATAR_SCALE_Y = AVATAR_HEIGHT_M / AVATAR_GEO_H;
  var AVATAR_SCALE_X = (AVATAR_HEIGHT_M * AVATAR_ASPECT) / AVATAR_GEO_W;
  var HIT_ANCHOR_Y = 0.76;
  var BUBBLE_HEAD_GAP_PX = 72;
  var MAX_BUBBLES = 2;

  var DEFAULT_POSES = ["idle_a", "idle_b", "typing_a", "typing_b", "think", "talk", "done", "trouble"];
  var CLS_PRIORITY = { run: 4, block: 3, done: 2, idle: 1, off: 0 };

  // §3-1 & §1 Canonical 6-agent seats & identity colors
  var SEATS = [
    { key: "codex",   name: "코덱스",   hex: "#2dd4a7", color: 0x2dd4a7, x: -2.2, z: -1.4, workDx: -0.05, workDz: -0.26, fallback: "assets/room25d/av-codex.webp" },
    { key: "claude",  name: "클로드",   hex: "#fb923c", color: 0xfb923c, x:  2.2, z: -1.4, workDx:  0.04, workDz: -0.26, fallback: "assets/room25d/av-claude.webp" },
    { key: "gemini",  name: "제미나이", hex: "#7c9dff", color: 0x7c9dff, x: -2.2, z:  1.4, workDx: -0.34, workDz: -0.06, fallback: "assets/room25d/av-gemini.webp" },
    { key: "grok",    name: "그록",     hex: "#c084fc", color: 0xc084fc, x:  2.2, z:  1.4, workDx:  0.30, workDz: -0.24, fallback: "assets/room25d/av-grok.webp" },
    { key: "muse",    name: "말랑이",   hex: "#ff7ac8", color: 0xff7ac8, x:  0.0, z:  2.6, workDx: -0.18, workDz: -0.14, fallback: "assets/room25d/av-muse.webp" },
    { key: "mungchi", name: "뭉치",     hex: "#38bdf8", color: 0x38bdf8, x:  0.0, z: -2.6, workDx:  0.00, workDz:  0.22, fallback: "assets/room25d/av-mungchi.webp" }
  ];

  var ENV_MOODS = {
    jarvis: { bg: 0x091619, hemiSky: 0xcfe3ff, hemiGnd: 0x3a2a1f, hemiInt: 1.0,  dirCol: 0xffe9cc, dirInt: 2.4, exposure: 1.00 },
    solar:  { bg: 0x16242a, hemiSky: 0xfff4e0, hemiGnd: 0x5c4432, hemiInt: 1.18, dirCol: 0xfff2dc, dirInt: 2.6, exposure: 1.08 },
    dusk:   { bg: 0x13111c, hemiSky: 0xffd2e0, hemiGnd: 0x452b25, hemiInt: 0.98, dirCol: 0xffcfa6, dirInt: 2.3, exposure: 1.00 },
    abyss:  { bg: 0x06161c, hemiSky: 0x9de8f5, hemiGnd: 0x1c2b2e, hemiInt: 0.95, dirCol: 0xd9f2ff, dirInt: 2.2, exposure: 0.98 },
    nebula: { bg: 0x0d0b1a, hemiSky: 0xd0c2ff, hemiGnd: 0x322238, hemiInt: 0.96, dirCol: 0xffe0f0, dirInt: 2.25, exposure: 1.00 }
  };

  // Module instance state
  var THREE = null;
  var renderer = null;
  var hostEl = null;
  var scene = null;
  var camera = null;
  var hemiLight = null;
  var dirLight = null;
  var blobInst = null;
  var buildGen = 0;
  var built = false;
  var isPhone = false;
  var currentShadowSize = 2048;
  var activeDpr = 1;
  var lowFpsCount = 0;
  var dprClampedLow = false;
  var envName = "jarvis";
  var actionMode = "roam";
  var selectedKey = null;
  var interacting = false;
  var onSelectCb = null;
  var timeAcc = 0;
  var fpsAvg = 60;
  var reducedMotion = false;

  // Owned GPU resources for 0-leak dispose
  var ownedGeos = [];
  var ownedMats = [];
  var ownedTexs = [];
  var texBytesMap = new Map();

  // Camera orthographic state (fit + smooth zoom/pan)
  var frustumBase = { left: -6, right: 6, top: 4.5, bottom: -4.5 };
  var camState = { tx: 0, ty: 0.85, tz: 0, zoom: 1.0 };
  var camGoal = { tx: 0, ty: 0.85, tz: 0, zoom: 1.0 };
  var hostGeom = { w: 0, h: 0 };

  // Agent runtime records & overlay DOM
  var agents = [];
  var agentByKey = {};
  var overlayEl = null;
  var hitLayerEl = null;
  var chipsLayerEl = null;
  var bubblesLayerEl = null;
  var lastView = null;
  var lastBubbleSig = "";
  var manifestInfo = null;
  var reducedMql = null;
  var onReducedChange = null;
  var dummyObj = null;

  // ---- Utilities ----
  function clamp(v, lo, hi) {
    if (hi < lo) return lo;
    return v < lo ? lo : v > hi ? hi : v;
  }

  function easeInOutQuad(t) {
    return t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
  }

  function seededRand(seed) {
    var s = seed >>> 0;
    return function () {
      s = (s * 1664525 + 1013904223) >>> 0;
      return s / 4294967296;
    };
  }

  function detectPhone() {
    var w = hostEl ? (hostEl.clientWidth || hostEl.getBoundingClientRect().width) : 0;
    if (!w) w = global.innerWidth || 1024;
    if (w <= 640) return true;
    try {
      if (global.matchMedia && global.matchMedia("(max-width: 640px)").matches) return true;
    } catch (e) {}
    return false;
  }

  function detectReducedMotion() {
    try {
      return !!(global.matchMedia && global.matchMedia("(prefers-reduced-motion: reduce)").matches);
    } catch (e) { return false; }
  }

  function applyColorSpace(tex) {
    if (!tex || !THREE) return;
    if ("colorSpace" in tex && THREE.SRGBColorSpace !== undefined) {
      tex.colorSpace = THREE.SRGBColorSpace;
    } else if ("encoding" in tex && THREE.sRGBEncoding !== undefined) {
      tex.encoding = THREE.sRGBEncoding;
    }
  }

  function registerTex(tex, w, h, hasMipmaps) {
    ownedTexs.push(tex);
    var bytes = Math.round(w * h * 4 * (hasMipmaps ? 1.333 : 1.0));
    texBytesMap.set(tex, bytes);
    return tex;
  }

  function unregisterAndDisposeTex(tex) {
    if (!tex) return;
    texBytesMap.delete(tex);
    var idx = ownedTexs.indexOf(tex);
    if (idx >= 0) ownedTexs.splice(idx, 1);
    try { tex.dispose(); } catch (e) {}
  }

  function totalVramBytes() {
    var sum = 0;
    texBytesMap.forEach(function (b) { sum += b; });
    return sum;
  }

  function cleanText(text) {
    var s = text == null ? "" : String(text);
    if (!s) return "";
    if (global.OfficeBubble && typeof global.OfficeBubble.clean === "function") {
      try { return String(global.OfficeBubble.clean(s) || ""); } catch (e) {}
    }
    return s;
  }

  function normCls(cls) {
    var s = String(cls || "idle").toLowerCase();
    if (s === "run" || s === "running" || s === "work" || s === "working") return "run";
    if (s === "block" || s === "blocked" || s === "error" || s === "failed" || s === "timeout") return "block";
    if (s === "done" || s === "complete" || s === "ok") return "done";
    if (s === "off" || s === "offline") return "off";
    return "idle";
  }

  // ---- Geometry Merger (no BufferGeometryUtils needed in r160 bundle) ----
  function mergeParts(parts, useVertexColor) {
    var prepared = [];
    var totalVerts = 0;
    var tmpColor = new THREE.Color();

    for (var i = 0; i < parts.length; i++) {
      var p = parts[i];
      var src = p.geo;
      var g = src.index ? src.toNonIndexed() : src.clone();
      if (p.matrix) g.applyMatrix4(p.matrix);
      if (!g.attributes.normal) g.computeVertexNormals();
      var count = g.attributes.position.count;
      var uvAttr = g.attributes.uv;
      var uvs = new Float32Array(count * 2);
      if (uvAttr) {
        for (var u = 0; u < count; u++) {
          var ux = uvAttr.getX(u);
          var uy = uvAttr.getY(u);
          if (p.uvRect) {
            uvs[u * 2]     = p.uvRect[0] + ux * (p.uvRect[2] - p.uvRect[0]);
            uvs[u * 2 + 1] = p.uvRect[1] + uy * (p.uvRect[3] - p.uvRect[1]);
          } else {
            uvs[u * 2] = ux;
            uvs[u * 2 + 1] = uy;
          }
        }
      } else if (p.uvRect) {
        var mu = (p.uvRect[0] + p.uvRect[2]) * 0.5;
        var mv = (p.uvRect[1] + p.uvRect[3]) * 0.5;
        for (var u2 = 0; u2 < count; u2++) {
          uvs[u2 * 2] = mu;
          uvs[u2 * 2 + 1] = mv;
        }
      }
      var colArr = null;
      if (useVertexColor) {
        colArr = new Float32Array(count * 3);
        tmpColor.setHex(p.color != null ? p.color : 0xffffff);
        for (var c = 0; c < count; c++) {
          colArr[c * 3] = tmpColor.r;
          colArr[c * 3 + 1] = tmpColor.g;
          colArr[c * 3 + 2] = tmpColor.b;
        }
      }
      prepared.push({
        pos: g.attributes.position.array,
        norm: g.attributes.normal.array,
        uv: uvs,
        col: colArr,
        count: count
      });
      totalVerts += count;
      g.dispose();
      if (p.disposeSrc !== false) src.dispose();
    }

    var outPos = new Float32Array(totalVerts * 3);
    var outNorm = new Float32Array(totalVerts * 3);
    var outUv = new Float32Array(totalVerts * 2);
    var outCol = useVertexColor ? new Float32Array(totalVerts * 3) : null;

    var off3 = 0, off2 = 0;
    for (var k = 0; k < prepared.length; k++) {
      var item = prepared[k];
      outPos.set(item.pos, off3);
      outNorm.set(item.norm, off3);
      outUv.set(item.uv, off2);
      if (outCol && item.col) outCol.set(item.col, off3);
      off3 += item.count * 3;
      off2 += item.count * 2;
    }

    var merged = new THREE.BufferGeometry();
    merged.setAttribute("position", new THREE.BufferAttribute(outPos, 3));
    merged.setAttribute("normal", new THREE.BufferAttribute(outNorm, 3));
    merged.setAttribute("uv", new THREE.BufferAttribute(outUv, 2));
    if (outCol) merged.setAttribute("color", new THREE.BufferAttribute(outCol, 3));
    merged.computeBoundingSphere();
    ownedGeos.push(merged);
    return merged;
  }

  function mat4Of(x, y, z, rx, ry, rz, sx, sy, sz) {
    var m = new THREE.Matrix4();
    var q = new THREE.Quaternion().setFromEuler(new THREE.Euler(rx || 0, ry || 0, rz || 0, "XYZ"));
    var v = new THREE.Vector3(x || 0, y || 0, z || 0);
    var s = new THREE.Vector3(sx != null ? sx : 1, sy != null ? sy : 1, sz != null ? sz : 1);
    m.compose(v, q, s);
    return m;
  }

  function boxPart(w, h, d, x, y, z, colorOrUv, rotY, rotX, rotZ) {
    var part = {
      geo: new THREE.BoxGeometry(w, h, d),
      matrix: mat4Of(x, y, z, rotX || 0, rotY || 0, rotZ || 0)
    };
    if (Array.isArray(colorOrUv)) part.uvRect = colorOrUv;
    else part.color = colorOrUv;
    return part;
  }

  function uvFromPx(x0, y0, x1, y1, W, H, pad) {
    var p = pad == null ? 2 : pad;
    return [
      (x0 + p) / W,
      1 - (y1 - p) / H,
      (x1 - p) / W,
      1 - (y0 + p) / H
    ];
  }

  // ---- Procedural Textures (ported from bake_room.html, 0 external requests) ----
  function drawHerringbone(ctx, ox, oy, w, h) {
    ctx.save();
    ctx.beginPath();
    ctx.rect(ox, oy, w, h);
    ctx.clip();
    ctx.translate(ox, oy);
    var rnd = seededRand(4207);
    ctx.fillStyle = "#3a271b";
    ctx.fillRect(0, 0, w, h);
    var u = Math.max(8, Math.round(w / 32));
    var len = u * 3;
    var palette = ["#63422b", "#6f4b32", "#573924", "#765136", "#4e3320", "#68462e", "#5d3e28"];
    for (var gy = -4; gy < h / u + 6; gy++) {
      for (var gx = -4; gx < w / u + 6; gx++) {
        var diag = ((gx + gy) % 2 + 2) % 2;
        if (diag === 0 && ((gx - gy) % 4 + 4) % 4 === 0) {
          var px = gx * u, py = gy * u;
          var c1 = palette[Math.floor(rnd() * palette.length)];
          var g1 = ctx.createLinearGradient(px, py, px + len, py + u);
          g1.addColorStop(0, c1);
          g1.addColorStop(0.55, "#744f35");
          g1.addColorStop(1, "#4c311f");
          ctx.fillStyle = g1;
          ctx.fillRect(px + 0.5, py + 0.5, len - 1, u - 1);

          var vx = px, vy = py + u;
          var c2 = palette[Math.floor(rnd() * palette.length)];
          var g2 = ctx.createLinearGradient(vx, vy, vx + u, vy + len);
          g2.addColorStop(0, "#503522");
          g2.addColorStop(0.5, c2);
          g2.addColorStop(1, "#6d4930");
          ctx.fillStyle = g2;
          ctx.fillRect(vx + 0.5, vy + 0.5, u - 1, len - 1);
        }
      }
    }
    var rad = ctx.createRadialGradient(w * 0.5, h * 0.5, w * 0.08, w * 0.5, h * 0.5, w * 0.7);
    rad.addColorStop(0, "rgba(255,210,160,0.11)");
    rad.addColorStop(1, "rgba(9,22,25,0.24)");
    ctx.fillStyle = rad;
    ctx.fillRect(0, 0, w, h);
    ctx.restore();
  }

  function drawSlateWall(ctx, ox, oy, w, h) {
    ctx.save();
    ctx.beginPath();
    ctx.rect(ox, oy, w, h);
    ctx.clip();
    ctx.translate(ox, oy);
    var rnd = seededRand(9001);
    var grad = ctx.createLinearGradient(0, 0, 0, h);
    grad.addColorStop(0, "#1d4049");
    grad.addColorStop(0.55, "#19363f");
    grad.addColorStop(1, "#122930");
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, w, h);
    var speckles = Math.round((w * h) / 45);
    for (var i = 0; i < speckles; i++) {
      var x = rnd() * w, y = rnd() * h;
      var a = rnd() * 0.04;
      ctx.fillStyle = rnd() > 0.5 ? "rgba(244,239,230," + a + ")" : "rgba(5,12,15," + a + ")";
      ctx.fillRect(x, y, 2, 2);
    }
    var step = Math.max(32, Math.round(w / 6));
    ctx.strokeStyle = "rgba(244,239,230,0.09)";
    ctx.lineWidth = 1.5;
    for (var px = step; px < w; px += step) {
      ctx.beginPath(); ctx.moveTo(px, 0); ctx.lineTo(px, h); ctx.stroke();
    }
    ctx.strokeStyle = "rgba(4,10,12,0.38)";
    for (var px2 = step + 2; px2 < w; px2 += step) {
      ctx.beginPath(); ctx.moveTo(px2, 0); ctx.lineTo(px2, h); ctx.stroke();
    }
    ctx.restore();
  }

  function drawCitySkyline(ctx, ox, oy, w, h, simplified) {
    ctx.save();
    ctx.beginPath();
    ctx.rect(ox, oy, w, h);
    ctx.clip();
    ctx.translate(ox, oy);
    var rnd = seededRand(1218);
    var sky = ctx.createLinearGradient(0, 0, 0, h);
    sky.addColorStop(0, "#06111c");
    sky.addColorStop(0.42, "#0d2236");
    sky.addColorStop(0.76, "#1b374b");
    sky.addColorStop(1, "#2c3e4c");
    ctx.fillStyle = sky;
    ctx.fillRect(0, 0, w, h);

    var moon = ctx.createRadialGradient(w * 0.78, h * 0.22, 3, w * 0.78, h * 0.22, w * 0.25);
    moon.addColorStop(0, "rgba(235,245,255,0.68)");
    moon.addColorStop(0.22, "rgba(155,198,245,0.24)");
    moon.addColorStop(1, "rgba(15,34,54,0)");
    ctx.fillStyle = moon;
    ctx.fillRect(0, 0, w, h);

    var stars = simplified ? 24 : 55;
    for (var s = 0; s < stars; s++) {
      ctx.fillStyle = "rgba(244,248,255," + (0.3 + rnd() * 0.65) + ")";
      ctx.fillRect(rnd() * w, rnd() * h * 0.48, 1.5, 1.5);
    }

    var haze = ctx.createLinearGradient(0, h * 0.55, 0, h);
    haze.addColorStop(0, "rgba(212,125,66,0)");
    haze.addColorStop(0.6, "rgba(212,125,66,0.22)");
    haze.addColorStop(1, "rgba(9,22,25,0.75)");
    ctx.fillStyle = haze;
    ctx.fillRect(0, h * 0.55, w, h * 0.45);

    var layers = simplified ? 2 : 3;
    var bColors = ["#0c1b29", "#0f2232", "#091622"];
    for (var layer = 0; layer < layers; layer++) {
      var bx = -6;
      while (bx < w + 8) {
        var bw = (w / 14) * (0.65 + rnd() * 0.9);
        var bh = h * (layer === 0 ? 0.30 : layer === 1 ? 0.22 : 0.16) + rnd() * h * 0.28;
        var by = h - bh;
        ctx.fillStyle = bColors[layer];
        ctx.fillRect(bx, by, bw, bh);
        var cols = Math.max(2, Math.floor((bw - 4) / 5));
        var rows = Math.max(3, Math.floor((bh - 8) / 7));
        for (var wr = 0; wr < rows; wr++) {
          for (var wc = 0; wc < cols; wc++) {
            if (rnd() < 0.52) continue;
            var tone = rnd();
            ctx.fillStyle = tone < 0.55 ? "rgba(255,214,148,0.88)"
              : tone < 0.80 ? "rgba(212,125,66,0.82)"
              : "rgba(124,157,255,0.78)";
            ctx.fillRect(bx + 3 + wc * 5, by + 4 + wr * 7, 2.5, 3.5);
          }
        }
        bx += bw + (layer === 2 ? 2 : rnd() * 5);
      }
    }
    ctx.restore();
  }

  function buildShellTextures(phone) {
    var W = phone ? 512 : 1024;
    var H = phone ? 256 : 512;
    var c = document.createElement("canvas");
    c.width = W; c.height = H;
    var ctx = c.getContext("2d");

    // Left half: Herringbone floor
    drawHerringbone(ctx, 0, 0, W * 0.5, H);
    // Top-right: Slate wall
    drawSlateWall(ctx, W * 0.5, 0, W * 0.5, H * 0.5);
    // Bottom-right-left: Night city skyline
    drawCitySkyline(ctx, W * 0.5, H * 0.5, W * 0.35, H * 0.5, phone);
    // Bottom-right-right: Solid architectural swatches (6 stacked strips)
    var sx = W * 0.85, sw = W * 0.15, sh = (H * 0.5) / 6;
    var swatches = ["#0a181c", "#0b1c20", "#5c3c26", "#d47d42", "#132b32", "#ffd29e"];
    for (var i = 0; i < swatches.length; i++) {
      ctx.fillStyle = swatches[i];
      ctx.fillRect(sx, H * 0.5 + i * sh, sw, sh + 1);
    }

    var colorTex = new THREE.CanvasTexture(c);
    applyColorSpace(colorTex);
    colorTex.anisotropy = phone ? 2 : 4;
    colorTex.needsUpdate = true;
    registerTex(colorTex, W, H, true);

    // Emissive map (only window skyline + wall sconce glow)
    var ew = phone ? 256 : 512;
    var eh = phone ? 128 : 256;
    var ec = document.createElement("canvas");
    ec.width = ew; ec.height = eh;
    var ectx = ec.getContext("2d");
    ectx.fillStyle = "#000000";
    ectx.fillRect(0, 0, ew, eh);
    // Copy window skyline into emissive slot
    ectx.drawImage(c, W * 0.5, H * 0.5, W * 0.35, H * 0.5, ew * 0.5, eh * 0.5, ew * 0.35, eh * 0.5);
    // Sconce glow swatch (strip index 5)
    var esh = (eh * 0.5) / 6;
    ectx.fillStyle = "#ffb86c";
    ectx.fillRect(ew * 0.85, eh * 0.5 + 5 * esh, ew * 0.15, esh + 1);

    var emissiveTex = new THREE.CanvasTexture(ec);
    applyColorSpace(emissiveTex);
    emissiveTex.generateMipmaps = false;
    emissiveTex.minFilter = THREE.LinearFilter;
    emissiveTex.needsUpdate = true;
    registerTex(emissiveTex, ew, eh, false);

    return {
      colorTex: colorTex,
      emissiveTex: emissiveTex,
      uvFloor:    uvFromPx(0, 0, W * 0.5, H, W, H, 3),
      uvWall:     uvFromPx(W * 0.5, 0, W, H * 0.5, W, H, 3),
      uvSky:      uvFromPx(W * 0.5, H * 0.5, W * 0.85, H, W, H, 3),
      uvTrim:     uvFromPx(sx, H * 0.5 + 0 * sh, W, H * 0.5 + 1 * sh, W, H, 3),
      uvSlab:     uvFromPx(sx, H * 0.5 + 1 * sh, W, H * 0.5 + 2 * sh, W, H, 3),
      uvWalnut:   uvFromPx(sx, H * 0.5 + 2 * sh, W, H * 0.5 + 3 * sh, W, H, 3),
      uvCopper:   uvFromPx(sx, H * 0.5 + 3 * sh, W, H * 0.5 + 4 * sh, W, H, 3),
      uvCeiling:  uvFromPx(sx, H * 0.5 + 4 * sh, W, H * 0.5 + 5 * sh, W, H, 3),
      uvSconce:   uvFromPx(sx, H * 0.5 + 5 * sh, W, H * 0.5 + 6 * sh, W, H, 3)
    };
  }

  function buildMonitorAtlasTexture(phone) {
    var W = phone ? 256 : 512;
    var H = phone ? 128 : 256;
    var c = document.createElement("canvas");
    c.width = W; c.height = H;
    var ctx = c.getContext("2d");
    var cw = W / 2, ch = H / 2;

    var specs = [
      { ox: 0,  oy: 0,  accent: "#2dd4a7", style: "code" },
      { ox: cw, oy: 0,  accent: "#fb923c", style: "doc" },
      { ox: 0,  oy: ch, accent: "#7c9dff", style: "art" },
      { ox: cw, oy: ch, accent: "#c084fc", style: "chart" }
    ];

    specs.forEach(function (sp) {
      ctx.save();
      ctx.translate(sp.ox, sp.oy);
      var sx = cw / 256, sy = ch / 144;
      ctx.scale(sx, sy);
      ctx.fillStyle = "#081418";
      ctx.fillRect(0, 0, 256, 144);
      ctx.fillStyle = "#10252c";
      ctx.fillRect(0, 0, 256, 18);
      ctx.fillStyle = sp.accent;
      ctx.fillRect(8, 6, 38, 6);
      if (sp.style === "code") {
        for (var i = 0; i < 8; i++) {
          ctx.fillStyle = i % 3 === 0 ? sp.accent : "rgba(244,239,230,0.48)";
          ctx.fillRect(14 + (i % 4) * 12, 28 + i * 12, 42 + ((i * 37) % 100), 4);
        }
        ctx.fillStyle = "rgba(45,212,167,0.20)";
        ctx.fillRect(172, 26, 70, 96);
        ctx.fillStyle = sp.accent;
        ctx.fillRect(180, 36, 46, 5);
      } else if (sp.style === "doc") {
        ctx.fillStyle = "rgba(251,146,60,0.22)";
        ctx.fillRect(14, 26, 80, 100);
        ctx.fillStyle = sp.accent;
        ctx.fillRect(108, 28, 96, 8);
        for (var j = 0; j < 7; j++) {
          ctx.fillStyle = "rgba(244,239,230,0.45)";
          ctx.fillRect(108, 44 + j * 11, 120 - (j % 3) * 20, 4);
        }
      } else if (sp.style === "art") {
        var gr = ctx.createLinearGradient(16, 26, 180, 124);
        gr.addColorStop(0, "#7c9dff");
        gr.addColorStop(0.5, "#d47d42");
        gr.addColorStop(1, "#ff7ac8");
        ctx.fillStyle = gr;
        ctx.fillRect(16, 28, 152, 96);
        ctx.fillStyle = "rgba(16,36,41,0.86)";
        ctx.fillRect(178, 28, 64, 96);
        ctx.fillStyle = sp.accent;
        ctx.fillRect(186, 38, 48, 8);
      } else {
        ctx.strokeStyle = sp.accent;
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.moveTo(16, 106); ctx.lineTo(54, 78); ctx.lineTo(94, 88);
        ctx.lineTo(138, 46); ctx.lineTo(182, 62); ctx.lineTo(234, 34);
        ctx.stroke();
        for (var b = 0; b < 6; b++) {
          ctx.fillStyle = b === 4 ? sp.accent : "rgba(192,132,252,0.38)";
          var bh = 18 + ((b * 19) % 44);
          ctx.fillRect(22 + b * 36, 128 - bh, 18, bh);
        }
      }
      ctx.restore();
    });

    var tex = new THREE.CanvasTexture(c);
    applyColorSpace(tex);
    tex.generateMipmaps = false;
    tex.minFilter = THREE.LinearFilter;
    tex.needsUpdate = true;
    registerTex(tex, W, H, false);
    return {
      tex: tex,
      rects: [
        uvFromPx(0,  0,  cw, ch, W, H, 2),
        uvFromPx(cw, 0,  W,  ch, W, H, 2),
        uvFromPx(0,  ch, cw, H,  W, H, 2),
        uvFromPx(cw, ch, W,  H,  W, H, 2)
      ]
    };
  }

  function buildPropsAtlasTexture(phone) {
    var W = phone ? 256 : 512;
    var H = phone ? 128 : 256;
    var c = document.createElement("canvas");
    c.width = W; c.height = H;
    var ctx = c.getContext("2d");

    // Left half (0..W/2, 0..H): Woven Atelier Rug
    ctx.save();
    ctx.beginPath(); ctx.rect(0, 0, W * 0.5, H); ctx.clip();
    var rw = W * 0.5, rh = H;
    ctx.fillStyle = "#20343a";
    ctx.fillRect(0, 0, rw, rh);
    for (var y = 0; y < rh; y += 4) {
      ctx.fillStyle = (y % 8 === 0) ? "rgba(244,239,230,0.05)" : "rgba(9,22,25,0.12)";
      ctx.fillRect(0, y, rw, 2);
    }
    ctx.strokeStyle = "rgba(212,125,66,0.48)";
    ctx.lineWidth = Math.max(3, rw * 0.025);
    ctx.strokeRect(rw * 0.05, rh * 0.06, rw * 0.90, rh * 0.88);
    ctx.strokeStyle = "rgba(244,239,230,0.22)";
    ctx.lineWidth = 1.5;
    ctx.strokeRect(rw * 0.09, rh * 0.11, rw * 0.82, rh * 0.78);
    ctx.strokeStyle = "rgba(244,239,230,0.10)";
    ctx.beginPath();
    ctx.moveTo(rw * 0.5, rh * 0.16); ctx.lineTo(rw * 0.86, rh * 0.5);
    ctx.lineTo(rw * 0.5, rh * 0.84); ctx.lineTo(rw * 0.14, rh * 0.5);
    ctx.closePath(); ctx.stroke();
    ctx.restore();

    // Top-right (W/2..W, 0..H/2): Whiteboard DAG
    ctx.save();
    ctx.translate(W * 0.5, 0);
    ctx.scale((W * 0.5) / 512, (H * 0.5) / 256);
    ctx.fillStyle = "#162d34";
    ctx.fillRect(0, 0, 512, 256);
    ctx.fillStyle = "rgba(212,125,66,0.78)";
    ctx.fillRect(28, 24, 110, 7);
    var wnodes = [
      { x: 52,  y: 78,  w: 86, h: 34, c: "#2dd4a7" },
      { x: 185, y: 58,  w: 94, h: 34, c: "#fb923c" },
      { x: 185, y: 112, w: 94, h: 34, c: "#7c9dff" },
      { x: 325, y: 84,  w: 96, h: 36, c: "#c084fc" },
      { x: 325, y: 156, w: 96, h: 34, c: "#38bdf8" }
    ];
    ctx.strokeStyle = "rgba(244,239,230,0.38)";
    ctx.lineWidth = 3;
    function link(a, b) {
      ctx.beginPath();
      ctx.moveTo(a.x + a.w, a.y + a.h / 2);
      ctx.lineTo(b.x, b.y + b.h / 2);
      ctx.stroke();
    }
    link(wnodes[0], wnodes[1]); link(wnodes[0], wnodes[2]);
    link(wnodes[1], wnodes[3]); link(wnodes[2], wnodes[3]); link(wnodes[2], wnodes[4]);
    wnodes.forEach(function (n) {
      ctx.fillStyle = "rgba(9,22,25,0.76)";
      ctx.fillRect(n.x, n.y, n.w, n.h);
      ctx.fillStyle = n.c;
      ctx.fillRect(n.x, n.y, 6, n.h);
      ctx.fillStyle = "rgba(244,239,230,0.58)";
      ctx.fillRect(n.x + 14, n.y + 10, n.w * 0.56, 5);
    });
    ["#d47d42", "#2dd4a7", "#fbbf24", "#ff7ac8"].forEach(function (sc, idx) {
      ctx.fillStyle = sc;
      ctx.fillRect(42 + idx * 36, 178, 26, 26);
    });
    ctx.restore();

    // Bottom-right (W/2..W*0.75, H/2..H): Wall Clock face
    ctx.save();
    var cSize = H * 0.5;
    ctx.translate(W * 0.5, H * 0.5);
    ctx.scale(cSize / 256, cSize / 256);
    ctx.fillStyle = "#102429";
    ctx.beginPath(); ctx.arc(128, 128, 124, 0, Math.PI * 2); ctx.fill();
    ctx.strokeStyle = "#d47d42";
    ctx.lineWidth = 12;
    ctx.beginPath(); ctx.arc(128, 128, 116, 0, Math.PI * 2); ctx.stroke();
    for (var ti = 0; ti < 12; ti++) {
      ctx.save();
      ctx.translate(128, 128);
      ctx.rotate((ti / 12) * Math.PI * 2);
      ctx.fillStyle = ti % 3 === 0 ? "#d47d42" : "#f4efe6";
      ctx.fillRect(-3, -102, 6, ti % 3 === 0 ? 18 : 10);
      ctx.restore();
    }
    ctx.strokeStyle = "#f4efe6"; ctx.lineWidth = 8; ctx.lineCap = "round";
    ctx.beginPath(); ctx.moveTo(128, 128); ctx.lineTo(86, 98); ctx.stroke();
    ctx.lineWidth = 6;
    ctx.beginPath(); ctx.moveTo(128, 128); ctx.lineTo(176, 88); ctx.stroke();
    ctx.fillStyle = "#d47d42";
    ctx.beginPath(); ctx.arc(128, 128, 9, 0, Math.PI * 2); ctx.fill();
    ctx.restore();

    var tex = new THREE.CanvasTexture(c);
    applyColorSpace(tex);
    tex.generateMipmaps = false;
    tex.minFilter = THREE.LinearFilter;
    tex.needsUpdate = true;
    registerTex(tex, W, H, false);
    return {
      tex: tex,
      uvRug: uvFromPx(0, 0, W * 0.5, H, W, H, 2),
      uvWhiteboard: uvFromPx(W * 0.5, 0, W, H * 0.5, W, H, 2),
      uvClock: uvFromPx(W * 0.5, H * 0.5, W * 0.5 + cSize, H, W, H, 2)
    };
  }

  function buildBlobShadowTexture() {
    // §3-1: Avatar/Blob = 256x256 contact shadow decal
    var size = 256;
    var c = document.createElement("canvas");
    c.width = size; c.height = size;
    var ctx = c.getContext("2d");
    var rg = ctx.createRadialGradient(128, 128, 10, 128, 128, 122);
    rg.addColorStop(0, "rgba(4,10,12,0.72)");
    rg.addColorStop(0.45, "rgba(4,10,12,0.42)");
    rg.addColorStop(0.78, "rgba(4,10,12,0.12)");
    rg.addColorStop(1, "rgba(4,10,12,0)");
    ctx.fillStyle = rg;
    ctx.fillRect(0, 0, size, size);
    var tex = new THREE.CanvasTexture(c);
    tex.generateMipmaps = false;
    tex.minFilter = THREE.LinearFilter;
    tex.needsUpdate = true;
    registerTex(tex, size, size, false);
    return tex;
  }

  function buildMonitorGlowTexture() {
    var size = 128;
    var c = document.createElement("canvas");
    c.width = size; c.height = size;
    var ctx = c.getContext("2d");
    var rg = ctx.createRadialGradient(64, 64, 4, 64, 64, 64);
    rg.addColorStop(0, "rgba(255,255,255,0.65)");
    rg.addColorStop(0.45, "rgba(255,255,255,0.22)");
    rg.addColorStop(1, "rgba(255,255,255,0)");
    ctx.fillStyle = rg;
    ctx.fillRect(0, 0, size, size);
    var tex = new THREE.CanvasTexture(c);
    tex.generateMipmaps = false;
    tex.minFilter = THREE.LinearFilter;
    tex.needsUpdate = true;
    registerTex(tex, size, size, false);
    return tex;
  }

  function buildPlaceholderAvatarTexture(hex) {
    var c = document.createElement("canvas");
    c.width = 64; c.height = 96;
    var ctx = c.getContext("2d");
    ctx.clearRect(0, 0, 64, 96);
    ctx.fillStyle = hex;
    ctx.beginPath(); ctx.arc(32, 28, 14, 0, Math.PI * 2); ctx.fill();
    ctx.beginPath(); ctx.roundRect ? ctx.roundRect(16, 44, 32, 44, 12) : ctx.fillRect(16, 44, 32, 44); ctx.fill();
    var tex = new THREE.CanvasTexture(c);
    applyColorSpace(tex);
    tex.generateMipmaps = false;
    tex.minFilter = THREE.LinearFilter;
    tex.needsUpdate = true;
    registerTex(tex, 64, 96, false);
    return tex;
  }

  // ---- Scene Construction (§3-1) ----
  function buildRoomShell(phone) {
    var atlas = buildShellTextures(phone);
    var parts = [];
    var wallThick = 0.16;

    // 1. Floor (8x6m, y=0)
    parts.push({
      geo: new THREE.PlaneGeometry(8, 6),
      matrix: mat4Of(0, 0, 0, -Math.PI / 2, 0, 0),
      uvRect: atlas.uvFloor
    });
    // Floor architectural cutaway slab & copper front trim
    parts.push(boxPart(8.04, 0.20, 6.04, 0, -0.105, 0, atlas.uvSlab));
    parts.push(boxPart(8.06, 0.025, 0.03, 0, -0.015, 3.01, atlas.uvCopper));
    parts.push(boxPart(0.03, 0.025, 6.06, 4.01, -0.015, 0, atlas.uvCopper));

    // 2. Left Wall (x = -4) around 3.2m panoramic window (z in [-1.6, 1.6], y in [0.55, 2.45])
    parts.push(boxPart(wallThick, 0.55, 6.0, -4 - wallThick / 2, 0.275, 0, atlas.uvWall));
    parts.push(boxPart(wallThick, 0.35, 6.0, -4 - wallThick / 2, 2.625, 0, atlas.uvWall));
    parts.push(boxPart(wallThick, 1.90, 1.40, -4 - wallThick / 2, 1.50, -2.30, atlas.uvWall));
    parts.push(boxPart(wallThick, 1.90, 1.40, -4 - wallThick / 2, 1.50,  2.30, atlas.uvWall));

    // 3. Panoramic Window (3.2m night city skyline + mullions + walnut sill)
    parts.push({
      geo: new THREE.PlaneGeometry(3.26, 1.94),
      matrix: mat4Of(-4.05, 1.50, 0, 0, Math.PI / 2, 0),
      uvRect: atlas.uvSky
    });
    parts.push(boxPart(0.22, 0.06, 3.30, -3.98, 0.55, 0, atlas.uvWalnut));
    parts.push(boxPart(0.18, 0.05, 3.28, -4.02, 2.45, 0, atlas.uvTrim));
    parts.push(boxPart(0.18, 1.92, 0.06, -4.02, 1.50, -1.60, atlas.uvTrim));
    parts.push(boxPart(0.18, 1.92, 0.06, -4.02, 1.50,  1.60, atlas.uvTrim));
    parts.push(boxPart(0.06, 1.90, 0.045, -4.00, 1.50, -0.53, atlas.uvTrim));
    parts.push(boxPart(0.06, 1.90, 0.045, -4.00, 1.50,  0.53, atlas.uvTrim));
    parts.push(boxPart(0.05, 0.04, 3.22, -4.00, 1.98, 0, atlas.uvTrim));
    parts.push(boxPart(0.02, 0.02, 3.30, -3.87, 0.56, 0, atlas.uvCopper));

    // 4. Back Wall (z = -3, width 8m, height 2.8m)
    parts.push(boxPart(8.16, 2.80, wallThick, -0.08, 1.40, -3 - wallThick / 2, atlas.uvWall));

    // 5. Right Wall cutaway return + Ceiling architectural header beams (y = 2.8m)
    // Cutaway right curb keeps isometric camera (+X,+Z) view completely unobstructed
    parts.push(boxPart(wallThick, 0.24, 6.0, 4 + wallThick / 2, 0.12, 0, atlas.uvWall));
    parts.push(boxPart(wallThick + 0.02, 0.05, 6.16, -4 - wallThick / 2, 2.825, -0.08, atlas.uvCeiling));
    parts.push(boxPart(8.18, 0.05, wallThick + 0.02, -0.08, 2.825, -3 - wallThick / 2, atlas.uvCeiling));
    // Architectural soffit beam along back/left ceiling edge (y = 2.78m)
    parts.push(boxPart(8.0, 0.08, 0.28, 0, 2.76, -2.86, atlas.uvCeiling));
    parts.push(boxPart(0.28, 0.08, 6.0, -3.86, 2.76, 0, atlas.uvCeiling));

    // 6. Baseboards + Copper inlay
    parts.push(boxPart(0.04, 0.12, 6.0, -3.98, 0.06, 0, atlas.uvTrim));
    parts.push(boxPart(8.0, 0.12, 0.04, 0, 0.06, -2.98, atlas.uvTrim));
    parts.push(boxPart(0.015, 0.015, 6.0, -3.96, 0.125, 0, atlas.uvCopper));
    parts.push(boxPart(8.0, 0.015, 0.015, 0, 0.125, -2.96, atlas.uvCopper));

    // 7. Acoustic walnut wood slats on back wall + warm sconce bar
    var slatLeft = phone ? 6 : 9;
    var slatRight = phone ? 5 : 7;
    for (var si = 0; si < slatLeft; si++) {
      parts.push(boxPart(0.055, 2.38, 0.045, -3.65 + si * (phone ? 0.17 : 0.12), 1.34, -2.97, atlas.uvWalnut));
    }
    for (var sj = 0; sj < slatRight; sj++) {
      parts.push(boxPart(0.055, 2.38, 0.045, 3.05 + sj * (phone ? 0.16 : 0.12), 1.34, -2.97, atlas.uvWalnut));
    }
    parts.push(boxPart(1.4, 0.04, 0.06, -0.15, 2.32, -2.96, atlas.uvCopper));
    parts.push(boxPart(1.32, 0.02, 0.02, -0.15, 2.295, -2.945, atlas.uvSconce));

    var geo = mergeParts(parts, false);
    var mat = new THREE.MeshStandardMaterial({
      map: atlas.colorTex,
      emissive: new THREE.Color(0xffffff),
      emissiveMap: atlas.emissiveTex,
      emissiveIntensity: 0.92,
      roughness: 0.80,
      metalness: 0.08
    });
    ownedMats.push(mat);

    var shellMesh = new THREE.Mesh(geo, mat);
    shellMesh.name = "Room/Shell";
    shellMesh.castShadow = true;
    shellMesh.receiveShadow = true;
    return shellMesh;
  }

  function buildFurnitureAndProps(phone) {
    var root = new THREE.Group();
    root.name = "Room/Furniture";

    // §3-1 shared material: roughness 0.72-0.88, metalness 0.05-0.15
    var matShared = new THREE.MeshStandardMaterial({
      vertexColors: true,
      roughness: 0.78,
      metalness: 0.10
    });
    ownedMats.push(matShared);

    var WALNUT = 0x624129;
    var WALNUT_DARK = 0x3f2819;
    var METAL_DARK = 0x1c2a30;
    var TRIM_DARK = 0x0e1c21;
    var COPPER = 0xd47d42;
    var COPPER_GLOW = 0xffcf94;
    var FABRIC = 0x1e3c45;
    var CERAMIC = 0xf0e9dc;
    var TERRACOTTA = 0xb6623a;
    var LEAF_A = 0x2d6e56;
    var LEAF_B = 0x3b8768;

    // 1. Desk x4 (InstancedMesh)
    var deskParts = [
      boxPart(1.42, 0.055, 0.68, 0, 0.74, 0, WALNUT),
      boxPart(1.40, 0.015, 0.02, 0, 0.71, 0.33, COPPER),
      boxPart(0.05, 0.72, 0.05, -0.62, 0.36, -0.26, METAL_DARK),
      boxPart(0.05, 0.72, 0.05, -0.62, 0.36,  0.26, METAL_DARK),
      boxPart(0.04, 0.04, 0.56, -0.62, 0.14,  0.00, METAL_DARK),
      boxPart(0.05, 0.72, 0.05,  0.62, 0.36, -0.26, METAL_DARK),
      boxPart(0.05, 0.72, 0.05,  0.62, 0.36,  0.26, METAL_DARK),
      boxPart(0.04, 0.04, 0.56,  0.62, 0.14,  0.00, METAL_DARK),
      boxPart(1.18, 0.12, 0.04,  0, 0.62, -0.22, METAL_DARK),
      boxPart(0.64, 0.008, 0.28, 0, 0.772, 0.10, FABRIC),
      boxPart(0.34, 0.022, 0.12, -0.06, 0.786, 0.11, TRIM_DARK),
      boxPart(0.07, 0.022, 0.10,  0.22, 0.786, 0.12, TRIM_DARK),
      { geo: new THREE.CylinderGeometry(0.042, 0.036, 0.095, 10), matrix: mat4Of(0.50, 0.815, 0.12), color: CERAMIC },
      { geo: new THREE.CylinderGeometry(0.055, 0.07, 0.04, 10), matrix: mat4Of(-0.52, 0.79, -0.14), color: COPPER },
      boxPart(0.025, 0.32, 0.025, -0.52, 0.96, -0.14, COPPER),
      { geo: new THREE.ConeGeometry(0.09, 0.11, 10), matrix: mat4Of(-0.46, 1.12, -0.10, 0, 0, -0.35), color: COPPER }
    ];
    var deskGeo = mergeParts(deskParts, true);
    var deskSpecs = [
      { x: -2.30, z: -2.18, ry: 0,           hex: 0x2dd4a7 },
      { x:  2.25, z: -2.18, ry: 0,           hex: 0xfb923c },
      { x: -3.18, z:  1.25, ry: Math.PI / 2, hex: 0x7c9dff },
      { x:  3.12, z:  0.72, ry: -Math.PI / 2, hex: 0xc084fc }
    ];
    var deskInst = new THREE.InstancedMesh(deskGeo, matShared, deskSpecs.length);
    deskInst.name = "Furniture/Desks";
    deskInst.castShadow = true;
    deskInst.receiveShadow = true;
    deskSpecs.forEach(function (ds, idx) {
      deskInst.setMatrixAt(idx, mat4Of(ds.x, 0, ds.z, 0, ds.ry, 0));
    });
    deskInst.instanceMatrix.needsUpdate = true;
    root.add(deskInst);

    // 2. Chair x4 (InstancedMesh)
    var chairParts = [
      { geo: new THREE.CylinderGeometry(0.045, 0.045, 0.36, 8), matrix: mat4Of(0, 0.26, 0), color: METAL_DARK },
      boxPart(0.48, 0.08, 0.46, 0, 0.46, 0, FABRIC),
      boxPart(0.44, 0.52, 0.07, 0, 0.76, -0.21, FABRIC),
      boxPart(0.05, 0.18, 0.26, -0.25, 0.58, -0.02, METAL_DARK),
      boxPart(0.05, 0.18, 0.26,  0.25, 0.58, -0.02, METAL_DARK)
    ];
    for (var cl = 0; cl < 5; cl++) {
      var ca = (cl / 5) * Math.PI * 2;
      chairParts.push(boxPart(0.28, 0.03, 0.04, Math.cos(ca) * 0.13, 0.07, Math.sin(ca) * 0.13, METAL_DARK, -ca));
    }
    var chairGeo = mergeParts(chairParts, true);
    var chairSpecs = [
      { x: -2.20, z: -1.52, ry: Math.PI },
      { x:  2.20, z: -1.52, ry: Math.PI },
      { x: -2.42, z:  1.35, ry: -Math.PI / 2 },
      { x:  2.40, z:  1.15, ry: Math.PI / 2 }
    ];
    var chairInst = new THREE.InstancedMesh(chairGeo, matShared, chairSpecs.length);
    chairInst.name = "Furniture/Chairs";
    chairInst.castShadow = true;
    chairInst.receiveShadow = true;
    chairSpecs.forEach(function (cs, idx) {
      chairInst.setMatrixAt(idx, mat4Of(cs.x, 0, cs.z, 0, cs.ry, 0));
    });
    chairInst.instanceMatrix.needsUpdate = true;
    root.add(chairInst);

    // 3. Monitor x4 (InstancedMesh)
    var monParts = [
      boxPart(0.08, 0.24, 0.06, 0, 0.88, -0.18, METAL_DARK),
      boxPart(0.28, 0.02, 0.18, 0, 0.775, -0.18, METAL_DARK),
      boxPart(0.78, 0.42, 0.035, 0, 1.08, -0.15, TRIM_DARK)
    ];
    var monGeo = mergeParts(monParts, true);
    var monInst = new THREE.InstancedMesh(monGeo, matShared, deskSpecs.length);
    monInst.name = "Furniture/Monitors";
    monInst.castShadow = true;
    monInst.receiveShadow = false;
    deskSpecs.forEach(function (ds, idx) {
      monInst.setMatrixAt(idx, mat4Of(ds.x, 0, ds.z, 0, ds.ry, 0));
    });
    monInst.instanceMatrix.needsUpdate = true;
    root.add(monInst);

    // 4. Monitor Emissive Screens (1 merged Mesh) + Additive Glow Planes (1 merged Mesh, no Bloom!)
    var monAtlas = buildMonitorAtlasTexture(phone);
    var screenParts = [];
    var glowParts = [];
    deskSpecs.forEach(function (ds, idx) {
      var deskMat = mat4Of(ds.x, 0, ds.z, 0, ds.ry, 0);
      var localScr = mat4Of(0, 1.08, -0.128, 0, 0, 0);
      var mScr = new THREE.Matrix4().multiplyMatrices(deskMat, localScr);
      screenParts.push({
        geo: new THREE.PlaneGeometry(0.73, 0.37),
        matrix: mScr,
        uvRect: monAtlas.rects[idx]
      });
      var localGlow = mat4Of(0, 1.08, -0.10, 0, 0, 0);
      var mGlow = new THREE.Matrix4().multiplyMatrices(deskMat, localGlow);
      glowParts.push({
        geo: new THREE.PlaneGeometry(1.05, 0.62),
        matrix: mGlow,
        color: ds.hex
      });
    });
    var scrMat = new THREE.MeshBasicMaterial({ map: monAtlas.tex });
    ownedMats.push(scrMat);
    var scrMesh = new THREE.Mesh(mergeParts(screenParts, false), scrMat);
    scrMesh.name = "Furniture/MonitorScreens";
    root.add(scrMesh);

    var glowTex = buildMonitorGlowTexture();
    var glowMat = new THREE.MeshBasicMaterial({
      map: glowTex,
      vertexColors: true,
      transparent: true,
      opacity: 0.24,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      side: THREE.DoubleSide
    });
    ownedMats.push(glowMat);
    var glowMesh = new THREE.Mesh(mergeParts(glowParts, true), glowMat);
    glowMesh.name = "Furniture/MonitorGlow";
    root.add(glowMesh);

    // 5. Copper Pendants x2 (InstancedMesh)
    var yShade = 2.28;
    var cordH = 2.80 - yShade;
    var domePts = [
      new THREE.Vector2(0.04, 0.14),
      new THREE.Vector2(0.14, 0.11),
      new THREE.Vector2(0.24, 0.03),
      new THREE.Vector2(0.28, -0.05),
      new THREE.Vector2(0.26, -0.055),
      new THREE.Vector2(0.22, 0.02)
    ];
    var pendParts = [
      { geo: new THREE.CylinderGeometry(0.010, 0.010, cordH, 6), matrix: mat4Of(0, yShade + cordH / 2, 0), color: METAL_DARK },
      { geo: new THREE.CylinderGeometry(0.04, 0.06, 0.09, 10), matrix: mat4Of(0, yShade + 0.14, 0), color: COPPER },
      { geo: new THREE.LatheGeometry(domePts, phone ? 12 : 16), matrix: mat4Of(0, yShade, 0), color: COPPER },
      { geo: new THREE.SphereGeometry(0.085, 8, 6), matrix: mat4Of(0, yShade - 0.02, 0), color: COPPER_GLOW }
    ];
    var pendGeo = mergeParts(pendParts, true);
    var pendInst = new THREE.InstancedMesh(pendGeo, matShared, 2);
    pendInst.name = "Furniture/Pendants";
    pendInst.setMatrixAt(0, mat4Of(-0.95, 0, 1.05));
    pendInst.setMatrixAt(1, mat4Of( 0.96, 0, 0.12));
    pendInst.instanceMatrix.needsUpdate = true;
    root.add(pendInst);

    // 6. Potted Plants x3 (InstancedMesh)
    var plantParts = [
      { geo: new THREE.CylinderGeometry(0.22, 0.16, 0.36, phone ? 10 : 12), matrix: mat4Of(0, 0.18, 0), color: TERRACOTTA },
      { geo: new THREE.CylinderGeometry(0.19, 0.19, 0.04, 10), matrix: mat4Of(0, 0.35, 0), color: WALNUT_DARK }
    ];
    var leafCount = phone ? 6 : 9;
    var rnd = seededRand(7701);
    for (var li = 0; li < leafCount; li++) {
      var ang = (li / leafCount) * Math.PI * 2 + rnd() * 0.25;
      var tilt = 0.28 + rnd() * 0.42;
      var stemH = 0.38 + rnd() * 0.44;
      var baseM = mat4Of(0, 0.36, 0, 0, ang, tilt);
      var stemM = new THREE.Matrix4().multiplyMatrices(baseM, mat4Of(0, stemH / 2, 0));
      plantParts.push({ geo: new THREE.CylinderGeometry(0.012, 0.018, stemH, 5), matrix: stemM, color: LEAF_A });
      var leafR = 0.13 + rnd() * 0.05;
      var leafM = new THREE.Matrix4().multiplyMatrices(baseM, mat4Of(0.04, stemH, 0, 0, 0, 0, 1.22, 0.22, 0.85));
      plantParts.push({
        geo: new THREE.SphereGeometry(leafR, phone ? 6 : 8, phone ? 5 : 6),
        matrix: leafM,
        color: li % 2 === 0 ? LEAF_A : LEAF_B
      });
    }
    var plantGeo = mergeParts(plantParts, true);
    var plantInst = new THREE.InstancedMesh(plantGeo, matShared, 3);
    plantInst.name = "Furniture/Plants";
    plantInst.castShadow = true;
    plantInst.receiveShadow = true;
    plantInst.setMatrixAt(0, mat4Of( 3.50, 0, -2.42, 0, 0.3, 0, 1.15, 1.15, 1.15));
    plantInst.setMatrixAt(1, mat4Of(-3.72, 0, -0.85, 0, 1.1, 0, 0.52, 0.52, 0.52));
    plantInst.setMatrixAt(2, mat4Of( 3.65, 0,  1.15, 0, 2.2, 0, 0.76, 0.76, 0.76));
    plantInst.instanceMatrix.needsUpdate = true;
    root.add(plantInst);

    // 7. Props & Furniture static merged (Credenza, Coffee station, Center table, Lounge chair, Side stand, Whiteboard frame, Clock rim)
    var propParts = [
      // Credenza behind Mungchi (0, -2.78)
      boxPart(1.65, 0.62, 0.36, 0, 0.31, -2.78, WALNUT_DARK),
      boxPart(1.68, 0.04, 0.40, 0, 0.64, -2.78, WALNUT),
      boxPart(0.32, 0.02, 0.02, -0.45, 0.48, -2.59, COPPER),
      boxPart(0.32, 0.02, 0.02,  0.45, 0.48, -2.59, COPPER),
      // Espresso & Coffee Station (-3.52, -2.58)
      boxPart(0.68, 0.80, 0.52, -3.52, 0.40, -2.58, WALNUT_DARK),
      boxPart(0.70, 0.04, 0.54, -3.52, 0.82, -2.58, WALNUT),
      boxPart(0.30, 0.32, 0.26, -3.56, 1.00, -2.62, METAL_DARK),
      boxPart(0.28, 0.05, 0.06, -3.56, 1.12, -2.48, COPPER),
      { geo: new THREE.CylinderGeometry(0.035, 0.03, 0.07, 8), matrix: mat4Of(-3.36, 0.875, -2.46), color: CERAMIC },
      // Center Low Collaboration Table (0, 0.18)
      boxPart(1.38, 0.05, 0.82, 0, 0.40, 0.18, WALNUT),
      boxPart(0.045, 0.38, 0.045, -0.58, 0.19, -0.14, METAL_DARK),
      boxPart(0.045, 0.38, 0.045,  0.58, 0.19, -0.14, METAL_DARK),
      boxPart(0.045, 0.38, 0.045, -0.58, 0.19,  0.50, METAL_DARK),
      boxPart(0.045, 0.38, 0.045,  0.58, 0.19,  0.50, METAL_DARK),
      boxPart(0.56, 0.008, 0.40, -0.14, 0.43, 0.18, CERAMIC, 0.08),
      { geo: new THREE.CylinderGeometry(0.038, 0.033, 0.08, 8), matrix: mat4Of(0.38, 0.465, 0.06), color: CERAMIC },
      { geo: new THREE.CylinderGeometry(0.038, 0.033, 0.08, 8), matrix: mat4Of(0.42, 0.465, 0.32), color: TERRACOTTA },
      // Front-left magazine stand (-2.95, 2.52)
      boxPart(0.56, 0.04, 0.36, -2.95, 0.36, 2.52, WALNUT),
      boxPart(0.03, 0.35, 0.03, -3.17, 0.175, 2.40, METAL_DARK),
      boxPart(0.03, 0.35, 0.03, -2.73, 0.175, 2.40, METAL_DARK),
      boxPart(0.03, 0.35, 0.03, -3.17, 0.175, 2.64, METAL_DARK),
      boxPart(0.03, 0.35, 0.03, -2.73, 0.175, 2.64, METAL_DARK),
      boxPart(0.30, 0.03, 0.22, -3.00, 0.395, 2.52, CERAMIC, 0.12),
      boxPart(0.26, 0.025, 0.19, -2.98, 0.422, 2.53, COPPER, -0.08),
      // Whiteboard frame & copper tray (-0.15, 1.58, -2.97)
      boxPart(2.28, 1.18, 0.05, -0.15, 1.58, -2.97, TRIM_DARK),
      boxPart(2.32, 0.03, 0.08, -0.15, 0.99, -2.95, COPPER),
      // Wall clock copper bezel (2.05, 1.92, -2.96)
      { geo: new THREE.CylinderGeometry(0.28, 0.28, 0.05, 18), matrix: mat4Of(2.05, 1.92, -2.96, Math.PI / 2, 0, 0), color: COPPER }
    ];
    // Muse Guest Lounge Chair (-0.98, 2.32, rotY 0.65)
    var loungeM = mat4Of(-0.98, 0, 2.32, 0, 0.65, 0);
    [
      boxPart(0.68, 0.24, 0.64, 0, 0.28, 0, 0x223c44),
      boxPart(0.68, 0.42, 0.14, 0, 0.52, -0.25, 0x223c44),
      boxPart(0.12, 0.26, 0.64, -0.34, 0.42, 0, 0x223c44),
      boxPart(0.12, 0.26, 0.64,  0.34, 0.42, 0, 0x223c44),
      boxPart(0.28, 0.24, 0.10,  0.08, 0.50, -0.10, 0xd968a8, -0.22),
      boxPart(0.045, 0.16, 0.045, -0.28, 0.08, -0.24, WALNUT),
      boxPart(0.045, 0.16, 0.045,  0.28, 0.08, -0.24, WALNUT),
      boxPart(0.045, 0.16, 0.045, -0.28, 0.08,  0.24, WALNUT),
      boxPart(0.045, 0.16, 0.045,  0.28, 0.08,  0.24, WALNUT)
    ].forEach(function (lp) {
      lp.matrix = new THREE.Matrix4().multiplyMatrices(loungeM, lp.matrix);
      propParts.push(lp);
    });

    var propMesh = new THREE.Mesh(mergeParts(propParts, true), matShared);
    propMesh.name = "Props/Static";
    propMesh.castShadow = true;
    propMesh.receiveShadow = true;
    root.add(propMesh);

    // 8. Textured Decor Props (1 merged Mesh: Rug + Whiteboard face + Clock face)
    var pAtlas = buildPropsAtlasTexture(phone);
    var decorParts = [
      { geo: new THREE.PlaneGeometry(3.10, 2.15), matrix: mat4Of(0.0, 0.012, 0.25, -Math.PI / 2, 0, 0), uvRect: pAtlas.uvRug },
      { geo: new THREE.PlaneGeometry(2.16, 1.06), matrix: mat4Of(-0.15, 1.58, -2.938), uvRect: pAtlas.uvWhiteboard },
      { geo: new THREE.CircleGeometry(0.245, 18), matrix: mat4Of(2.05, 1.92, -2.932), uvRect: pAtlas.uvClock }
    ];
    var decorMat = new THREE.MeshStandardMaterial({
      map: pAtlas.tex,
      roughness: 0.84,
      metalness: 0.05
    });
    ownedMats.push(decorMat);
    var decorMesh = new THREE.Mesh(mergeParts(decorParts, false), decorMat);
    decorMesh.name = "Props/Decor";
    decorMesh.receiveShadow = true;
    root.add(decorMesh);

    return root;
  }

  function buildAgents(phone) {
    var group = new THREE.Group();
    group.name = "Room/Agents";

    // Shared avatar billboard geometry: PlaneGeometry(0.95, 1.35) translated so pivot y=0 at feet center (§3-1, §3-2)
    var bodyGeo = new THREE.PlaneGeometry(AVATAR_GEO_W, AVATAR_GEO_H);
    bodyGeo.translate(0, AVATAR_GEO_H * 0.5, 0);
    ownedGeos.push(bodyGeo);

    // Shared identity ring geometry
    var ringGeo = new THREE.TorusGeometry(0.44, 0.025, phone ? 6 : 8, phone ? 20 : 28);
    ringGeo.rotateX(Math.PI / 2);
    ownedGeos.push(ringGeo);

    // Shared contact shadow blob InstancedMesh (256x256 decal, 1 draw call for all 6 agents)
    var blobGeo = new THREE.PlaneGeometry(0.94, 0.94);
    blobGeo.rotateX(-Math.PI / 2);
    ownedGeos.push(blobGeo);
    var blobTex = buildBlobShadowTexture();
    var blobMat = new THREE.MeshBasicMaterial({
      map: blobTex,
      transparent: true,
      opacity: 0.82,
      depthWrite: false
    });
    ownedMats.push(blobMat);
    blobInst = new THREE.InstancedMesh(blobGeo, blobMat, SEATS.length);
    blobInst.name = "Avatar/Blob";
    blobInst.renderOrder = 1;
    group.add(blobInst);

    agents = [];
    agentByKey = {};
    dummyObj = new THREE.Object3D();

    SEATS.forEach(function (seat, idx) {
      var agGroup = new THREE.Group();
      agGroup.name = "Agent/" + seat.key;
      agGroup.position.set(seat.x, 0, seat.z);

      var placeholderTex = buildPlaceholderAvatarTexture(seat.hex);
      var bodyMat = new THREE.MeshBasicMaterial({
        map: placeholderTex,
        alphaTest: 0.45,
        depthWrite: true,
        transparent: false,
        side: THREE.DoubleSide
      });
      ownedMats.push(bodyMat);

      var bodyMesh = new THREE.Mesh(bodyGeo, bodyMat);
      bodyMesh.name = "Avatar/Body";
      bodyMesh.scale.set(AVATAR_SCALE_X, AVATAR_SCALE_Y, 1);
      bodyMesh.rotation.y = AZIMUTH_RAD;
      bodyMesh.userData.agentKey = seat.key;
      agGroup.add(bodyMesh);

      var ringMat = new THREE.MeshBasicMaterial({
        color: seat.color,
        transparent: true,
        opacity: 0.55,
        depthWrite: false
      });
      ownedMats.push(ringMat);
      var ringMesh = new THREE.Mesh(ringGeo, ringMat);
      ringMesh.name = "Avatar/Ring";
      ringMesh.position.y = 0.025;
      ringMesh.renderOrder = 2;
      agGroup.add(ringMesh);

      group.add(agGroup);

      // Initialize blob matrix
      dummyObj.position.set(seat.x, 0.016, seat.z);
      dummyObj.scale.set(1, 1, 1);
      dummyObj.updateMatrix();
      blobInst.setMatrixAt(idx, dummyObj.matrix);

      var rec = {
        idx: idx,
        key: seat.key,
        name: seat.name,
        hex: seat.hex,
        seat: seat,
        group: agGroup,
        body: bodyMesh,
        bodyMat: bodyMat,
        ring: ringMesh,
        ringMat: ringMat,
        tex: placeholderTex,
        isAtlas: false,
        atlasCols: 4,
        atlasRows: 2,
        atlasPoses: DEFAULT_POSES.slice(),
        fallbackLoaded: false,
        atlasLoaded: false,
        // Runtime state & §3-3 motion
        cls: "idle",
        label: "대기",
        bubble: "",
        talkId: "",
        lastBubbleSig: "",
        talkUntil: 0,
        doneHopT: 0,
        manualPose: null,
        pose: "idle_a",
        phase: idx * 1.07,
        // Smooth locomotion (480ms/m, max 1200ms; seat/return 240/300ms)
        posX: seat.x,
        posZ: seat.z,
        startX: seat.x,
        startZ: seat.z,
        targetX: seat.x,
        targetZ: seat.z,
        moveElapsed: 0,
        moveDuration: 0,
        settleTimer: 0,
        nextRoamAt: 4 + idx * 1.9,
        prevCls: "idle",
        // Overlay DOM
        hitEl: null,
        chipEl: null,
        nameEl: null,
        stateEl: null
      };
      agents.push(rec);
      agentByKey[seat.key] = rec;
    });
    blobInst.instanceMatrix.needsUpdate = true;

    return group;
  }

  // ---- Avatar Texture Pipeline (8-pose Atlas + single-pose fallback) ----
  function loadImageTexture(url, gen, downsamplePhone, onDone) {
    var img = new Image();
    img.decoding = "async";
    img.onload = function () {
      if (gen !== buildGen || !built || !THREE) return;
      var src = img;
      var tw = img.naturalWidth || img.width || 256;
      var th = img.naturalHeight || img.height || 384;
      if (downsamplePhone && isPhone && tw > 512) {
        var scale = 512 / tw;
        var dw = Math.round(tw * scale);
        var dh = Math.round(th * scale);
        var c = document.createElement("canvas");
        c.width = dw; c.height = dh;
        var ctx = c.getContext("2d");
        ctx.drawImage(img, 0, 0, dw, dh);
        src = c;
        tw = dw;
        th = dh;
      }
      var tex = new THREE.Texture(src);
      applyColorSpace(tex);
      tex.generateMipmaps = false;
      tex.minFilter = THREE.LinearFilter;
      tex.magFilter = THREE.LinearFilter;
      tex.wrapS = THREE.ClampToEdgeWrapping;
      tex.wrapT = THREE.ClampToEdgeWrapping;
      tex.needsUpdate = true;
      registerTex(tex, tw, th, false);
      onDone(tex);
    };
    img.onerror = function () { /* graceful no-op */ };
    img.src = url;
  }

  function applyPoseUV(rec, poseName) {
    rec.pose = poseName;
    if (!rec.isAtlas || !rec.tex) return;
    var poses = rec.atlasPoses || DEFAULT_POSES;
    var idx = poses.indexOf(poseName);
    if (idx < 0) idx = 0;
    var cols = rec.atlasCols || 4;
    var rows = rec.atlasRows || 2;
    var col = idx % cols;
    var row = Math.floor(idx / cols);
    rec.tex.repeat.set(1 / cols, 1 / rows);
    // flipY=true: row 0 is top row (v = 1 - 1/rows), row 1 is bottom (v = 0)
    rec.tex.offset.set(col / cols, 1 - (row + 1) / rows);
  }

  function applyAtlasManifest(mf, gen, fromManifest) {
    if (gen !== buildGen || !built) return;
    var cfg = (mf && typeof mf === "object") ? mf : { poses: DEFAULT_POSES, cols: 4, rows: 2 };
    manifestInfo = fromManifest ? cfg : null;
    var cols = Number(cfg.cols || (cfg.grid && cfg.grid.cols) || (cfg.frame && cfg.frame.cols) || 4);
    var rows = Number(cfg.rows || (cfg.grid && cfg.grid.rows) || (cfg.frame && cfg.frame.rows) || 2);
    if (!(cols > 0)) cols = 4;
    if (!(rows > 0)) rows = 2;
    var rawPoses = Array.isArray(cfg.poses) && cfg.poses.length ? cfg.poses : DEFAULT_POSES;
    var poses = rawPoses.map(function (p) {
      return typeof p === "string" ? p : String((p && (p.name || p.pose || p.id)) || "");
    }).filter(Boolean);
    if (!poses.length) poses = DEFAULT_POSES.slice();
    agents.forEach(function (rec) {
      var rel = "assets/room3d/atlas/" + rec.key + ".webp";
      if (cfg.atlases && cfg.atlases[rec.key]) {
        var entry = cfg.atlases[rec.key];
        rel = typeof entry === "string" ? entry : (entry.file || entry.path || entry.atlas || rel);
        if (rel.indexOf("/") === -1) rel = "assets/room3d/atlas/" + rel;
        else if (rel.indexOf("assets/") !== 0) rel = "assets/room3d/" + rel.replace(/^\.?\//, "");
      } else if (cfg.characters && typeof cfg.characters === "object" && cfg.characters[rec.key]) {
        var chEntry = cfg.characters[rec.key];
        var chPath = typeof chEntry === "string" ? chEntry : String(chEntry.atlas || chEntry.file || chEntry.path || "");
        if (chPath) {
          if (chPath.indexOf("/") === -1) rel = "assets/room3d/atlas/" + chPath;
          else rel = chPath.indexOf("assets/") === 0 ? chPath : "assets/room3d/" + chPath.replace(/^\.?\//, "");
        }
      } else if (Array.isArray(cfg.agents)) {
        for (var i = 0; i < cfg.agents.length; i++) {
          if (cfg.agents[i] && cfg.agents[i].key === rec.key && (cfg.agents[i].atlas || cfg.agents[i].file)) {
            var aPath = String(cfg.agents[i].atlas || cfg.agents[i].file);
            rel = aPath.indexOf("assets/") === 0 ? aPath : "assets/room3d/" + aPath.replace(/^\.?\//, "");
            break;
          }
        }
      } else if (cfg.agents && typeof cfg.agents === "object" && cfg.agents[rec.key]) {
        var agEntry = cfg.agents[rec.key];
        var aPath2 = typeof agEntry === "string" ? agEntry : String(agEntry.atlas || agEntry.file || agEntry.path || "");
        if (aPath2) {
          if (aPath2.indexOf("/") === -1) rel = "assets/room3d/atlas/" + aPath2;
          else rel = aPath2.indexOf("assets/") === 0 ? aPath2 : "assets/room3d/" + aPath2.replace(/^\.?\//, "");
        }
      }
      loadImageTexture(rel, gen, true, function (tex) {
        var old = rec.tex;
        rec.tex = tex;
        rec.isAtlas = true;
        rec.atlasCols = cols;
        rec.atlasRows = rows;
        rec.atlasPoses = poses;
        rec.atlasLoaded = true;
        rec.bodyMat.map = tex;
        applyPoseUV(rec, rec.pose);
        rec.bodyMat.needsUpdate = true;
        unregisterAndDisposeTex(old);
      });
    });
  }

  function loadAvatarsAndAtlas(gen) {
    manifestInfo = null;
    // 1. Load immediate single-pose WebP fallbacks (zero blank frame)
    agents.forEach(function (rec) {
      loadImageTexture(rec.seat.fallback, gen, false, function (tex) {
        if (rec.atlasLoaded) {
          unregisterAndDisposeTex(tex);
          return;
        }
        var old = rec.tex;
        rec.tex = tex;
        rec.isAtlas = false;
        rec.fallbackLoaded = true;
        rec.bodyMat.map = tex;
        rec.bodyMat.needsUpdate = true;
        unregisterAndDisposeTex(old);
      });
    });

    // 2. Load 8-pose atlas manifest, falling back to default 4x2 atlas layout when manifest.json is absent
    var defaultManifest = { poses: DEFAULT_POSES, cols: 4, rows: 2 };
    if (typeof global.fetch !== "function") {
      applyAtlasManifest(defaultManifest, gen, false);
      return;
    }
    global.fetch("assets/room3d/manifest.json", { cache: "default" })
      .then(function (r) { return r && r.ok ? r.json() : null; })
      .catch(function () { return null; })
      .then(function (mf) {
        if (mf && typeof mf === "object") {
          applyAtlasManifest(mf, gen, true);
        } else {
          applyAtlasManifest(defaultManifest, gen, false);
        }
      });
  }

  // ---- HTML Overlay (outside WebGL canvas, inside #holo) ----
  function buildOverlay() {
    if (!hostEl) return;
    overlayEl = document.createElement("div");
    overlayEl.className = "r3d-overlay";
    overlayEl.setAttribute("data-room3d", VERSION);

    hitLayerEl = document.createElement("div");
    hitLayerEl.className = "r3d-hit-layer";
    hitLayerEl.setAttribute("role", "group");
    hitLayerEl.setAttribute("aria-label", "3D 사무실 에이전트 선택");

    chipsLayerEl = document.createElement("div");
    chipsLayerEl.className = "r3d-chips-layer";
    chipsLayerEl.setAttribute("aria-hidden", "true");

    bubblesLayerEl = document.createElement("div");
    bubblesLayerEl.className = "r3d-bubbles-layer";

    overlayEl.appendChild(hitLayerEl);
    overlayEl.appendChild(chipsLayerEl);
    overlayEl.appendChild(bubblesLayerEl);

    agents.forEach(function (rec) {
      var hit = document.createElement("button");
      hit.type = "button";
      hit.className = "r3d-hit";
      hit.setAttribute("data-key", rec.key);
      hit.setAttribute("aria-label", rec.name + " (대기)");
      hit.setAttribute("aria-pressed", "false");
      hit.addEventListener("click", function (ev) {
        ev.stopPropagation();
        if (typeof onSelectCb === "function") {
          try { onSelectCb(rec.key); } catch (e) {}
        }
      });
      hitLayerEl.appendChild(hit);

      var chip = document.createElement("div");
      chip.className = "r3d-chip";
      chip.setAttribute("data-key", rec.key);
      chip.setAttribute("data-cls", "idle");
      chip.setAttribute("data-selected", "false");
      var dot = document.createElement("span");
      dot.className = "r3d-dot";
      var nm = document.createElement("span");
      nm.className = "r3d-name";
      nm.textContent = rec.name;
      var st = document.createElement("span");
      st.className = "r3d-state";
      st.textContent = "대기";
      chip.appendChild(dot);
      chip.appendChild(nm);
      chip.appendChild(st);
      chipsLayerEl.appendChild(chip);

      rec.hitEl = hit;
      rec.chipEl = chip;
      rec.nameEl = nm;
      rec.stateEl = st;
    });

    // Insert right after canvas (before .hud) so HUD buttons stay on top
    var hud = hostEl.querySelector(".hud");
    if (hud) hostEl.insertBefore(overlayEl, hud);
    else hostEl.appendChild(overlayEl);
  }

  function updateOverlayPositions() {
    if (!built || !overlayEl || !hostGeom.w || !hostGeom.h) return;
    var W = hostGeom.w;
    var H = hostGeom.h;
    agents.forEach(function (rec) {
      var zIdx = Math.round((rec.posX + rec.posZ) * 100);
      var hitP = projectPoint(rec.posX, HIT_ANCHOR_Y, rec.posZ);
      if (rec.hitEl) {
        rec.hitEl.style.left = hitP.x.toFixed(1) + "px";
        rec.hitEl.style.top = hitP.y.toFixed(1) + "px";
        rec.hitEl.style.zIndex = String(100 + zIdx);
      }
      var footP = projectPoint(rec.posX, 0, rec.posZ);
      if (rec.chipEl) {
        var cx = clamp(footP.x, 44, W - 44);
        var cy = clamp(footP.y + 4, 48, H - 56);
        rec.chipEl.style.left = cx.toFixed(1) + "px";
        rec.chipEl.style.top = cy.toFixed(1) + "px";
      }
    });
    positionBubbles();
  }

  function renderBubblesDOM(force) {
    if (!built || !bubblesLayerEl) return;
    var candidates = agents.filter(function (a) { return a.bubble && a.bubble.length > 0; });
    candidates.sort(function (a, b) {
      var sa = a.key === selectedKey ? 1 : 0;
      var sb = b.key === selectedKey ? 1 : 0;
      if (sa !== sb) return sb - sa;
      var ta = a.talkUntil > timeAcc ? 1 : 0;
      var tb = b.talkUntil > timeAcc ? 1 : 0;
      if (ta !== tb) return tb - ta;
      var pa = CLS_PRIORITY[a.cls] || 0;
      var pb = CLS_PRIORITY[b.cls] || 0;
      if (pa !== pb) return pb - pa;
      return 0;
    });

    var active = candidates.slice(0, MAX_BUBBLES);
    var sig = active.map(function (a) {
      return a.key + "|" + a.talkId + "|" + a.label + "|" + a.bubble;
    }).join(";;");

    if (!force && sig === lastBubbleSig) {
      positionBubbles();
      return;
    }
    lastBubbleSig = sig;
    bubblesLayerEl.textContent = "";
    if (!active.length) return;

    var W = hostGeom.w || 390;
    var bubbleW = W < 640 ? 180 : 240;
    if (W - 16 < bubbleW) bubbleW = Math.max(120, W - 16);

    active.forEach(function (rec) {
      var el = document.createElement("div");
      el.className = "r3d-bubble";
      el.setAttribute("data-key", rec.key);
      el.setAttribute("data-talk-id", rec.talkId || "");
      el.setAttribute("role", "status");
      el.style.width = bubbleW + "px";

      var head = document.createElement("div");
      head.className = "r3d-bubble-head";
      var bar = document.createElement("span");
      bar.className = "r3d-bubble-bar";
      var who = document.createElement("span");
      who.className = "r3d-bubble-who";
      who.textContent = rec.name;
      var lbl = document.createElement("span");
      lbl.className = "r3d-bubble-label";
      lbl.textContent = rec.label;
      head.appendChild(bar);
      head.appendChild(who);
      head.appendChild(lbl);

      var txt = document.createElement("p");
      txt.className = "r3d-bubble-text";
      txt.textContent = rec.bubble;

      el.appendChild(head);
      el.appendChild(txt);
      bubblesLayerEl.appendChild(el);
      el.classList.add("is-open");
    });

    positionBubbles();
  }

  function measureHudTopInset() {
    if (!hostEl) return 48;
    var hud = hostEl.querySelector(".hud");
    if (!hud || !hud.firstElementChild) return 48;
    var hostRect = hostEl.getBoundingClientRect();
    var topBlockRect = hud.firstElementChild.getBoundingClientRect();
    var inset = Math.round(topBlockRect.bottom - hostRect.top) + 6;
    return clamp(inset, 44, Math.max(48, Math.round(hostGeom.h * 0.34)));
  }

  function positionBubbles() {
    if (!bubblesLayerEl || !bubblesLayerEl.children.length || !hostGeom.w || !hostGeom.h) return;
    var W = hostGeom.w;
    var H = hostGeom.h;
    var topMin = measureHudTopInset();
    var botMax = H - 40;
    var bubbleW = W < 640 ? 180 : 240;
    if (W - 16 < bubbleW) bubbleW = Math.max(120, W - 16);
    var placed = [];

    for (var i = 0; i < bubblesLayerEl.children.length; i++) {
      var el = bubblesLayerEl.children[i];
      var key = el.getAttribute("data-key");
      var rec = agentByKey[key];
      if (!rec) continue;
      el.style.width = bubbleW + "px";
      var bh = el.offsetHeight || 54;
      var headP = projectPoint(rec.posX, AVATAR_HEIGHT_M, rec.posZ);
      var left = clamp(headP.x - bubbleW * 0.5, 8, W - bubbleW - 8);
      var top = clamp(headP.y - Math.max(BUBBLE_HEAD_GAP_PX, bh + 10), topMin, botMax - bh);

      for (var p = 0; p < placed.length; p++) {
        var prev = placed[p];
        var ox = left < prev.left + prev.w + 6 && left + bubbleW + 6 > prev.left;
        var oy = top < prev.top + prev.h + 6 && top + bh + 6 > prev.top;
        if (ox && oy) {
          var tryRight = prev.left + prev.w + 8;
          var tryLeft = prev.left - bubbleW - 8;
          var tryUp = prev.top - bh - 8;
          var tryDown = prev.top + prev.h + 8;
          if (tryRight + bubbleW <= W - 8) left = tryRight;
          else if (tryLeft >= 8) left = tryLeft;
          else if (tryUp >= topMin) top = tryUp;
          else top = clamp(tryDown, topMin, botMax - bh);
        }
      }
      el.style.left = left.toFixed(1) + "px";
      el.style.top = top.toFixed(1) + "px";
      placed.push({ left: left, top: top, w: bubbleW, h: bh });
    }
  }

  // ---- Camera & Projection (45 deg / 35.264 deg Orthographic Auto-Fit) ----
  function updateCameraTransform() {
    if (!camera) return;
    var horiz = CAM_DIST * Math.cos(ELEVATION_RAD);
    camera.position.set(
      camState.tx + horiz * Math.sin(AZIMUTH_RAD),
      camState.ty + CAM_DIST * Math.sin(ELEVATION_RAD),
      camState.tz + horiz * Math.cos(AZIMUTH_RAD)
    );
    camera.lookAt(camState.tx, camState.ty, camState.tz);
    camera.zoom = camState.zoom;
    camera.updateMatrixWorld(true);
    camera.updateProjectionMatrix();
  }

  function computeAutoFitFrustum(w, h) {
    if (!camera || w < 2 || h < 2) return;
    // Project 8 corners of the 8x6x2.8m room bounds into orthographic view space
    var savedTx = camState.tx, savedTy = camState.ty, savedTz = camState.tz, savedZ = camState.zoom;
    camState.tx = 0; camState.ty = 0.85; camState.tz = 0; camState.zoom = 1.0;
    updateCameraTransform();

    var invMat = camera.matrixWorldInverse;
    var xs = [-4.25, 4.25];
    var ys = [-0.22, 2.95];
    var zs = [-3.25, 3.25];
    var minU = Infinity, maxU = -Infinity, minV = Infinity, maxV = -Infinity;
    var v = new THREE.Vector3();
    for (var ix = 0; ix < 2; ix++) {
      for (var iy = 0; iy < 2; iy++) {
        for (var iz = 0; iz < 2; iz++) {
          v.set(xs[ix], ys[iy], zs[iz]).applyMatrix4(invMat);
          if (v.x < minU) minU = v.x;
          if (v.x > maxU) maxU = v.x;
          if (v.y < minV) minV = v.y;
          if (v.y > maxV) maxV = v.y;
        }
      }
    }

    var padX = w < 640 ? 1.04 : 1.06;
    var padY = w < 640 ? 1.28 : 1.18; // headroom for HUD top pills & bottom bar
    var spanW = (maxU - minU) * padX;
    var spanH = (maxV - minV) * padY;
    var midU = (minU + maxU) * 0.5;
    var midV = (minV + maxV) * 0.5 + (w < 640 ? 0.55 : 0.28);
    var aspect = w / h;

    var halfW, halfH;
    if (aspect >= spanW / spanH) {
      halfH = spanH * 0.5;
      halfW = halfH * aspect;
    } else {
      halfW = spanW * 0.5;
      halfH = halfW / aspect;
    }

    frustumBase.left = midU - halfW;
    frustumBase.right = midU + halfW;
    frustumBase.top = midV + halfH;
    frustumBase.bottom = midV - halfH;

    camera.left = frustumBase.left;
    camera.right = frustumBase.right;
    camera.top = frustumBase.top;
    camera.bottom = frustumBase.bottom;

    camState.tx = savedTx; camState.ty = savedTy; camState.tz = savedTz; camState.zoom = savedZ;
    updateCameraTransform();
  }

  function projectPoint(x, y, z) {
    if (!camera || !hostEl) return { x: 0, y: 0, u: 0, v: 0, clientX: 0, clientY: 0, visible: false };
    var p = new THREE.Vector3(Number(x) || 0, Number(y) || 0, Number(z) || 0).project(camera);
    var rect = hostEl.getBoundingClientRect();
    var w = hostGeom.w || rect.width || 1;
    var h = hostGeom.h || rect.height || 1;
    var lx = (p.x * 0.5 + 0.5) * w;
    var ly = (-p.y * 0.5 + 0.5) * h;
    return {
      x: lx,
      y: ly,
      u: lx,
      v: ly,
      clientX: rect.left + lx,
      clientY: rect.top + ly,
      visible: p.z >= -1 && p.z <= 1
    };
  }

  // ---- Motion & Agent Updates (§3-3) ----
  function startMove(rec, tx, tz, isReturn) {
    var dx = tx - rec.posX;
    var dz = tz - rec.posZ;
    var dist = Math.hypot(dx, dz);
    if (dist < 0.01 || reducedMotion) {
      rec.posX = tx;
      rec.posZ = tz;
      rec.targetX = tx;
      rec.targetZ = tz;
      rec.moveDuration = 0;
      rec.moveElapsed = 0;
      return;
    }
    rec.startX = rec.posX;
    rec.startZ = rec.posZ;
    rec.targetX = tx;
    rec.targetZ = tz;
    rec.moveElapsed = 0;
    // §3-3: 480ms/m ease-in-out, max 1200ms; seat 240ms / return 300ms
    var baseMs = isReturn ? Math.max(300, dist * 480) : Math.max(240, dist * 480);
    rec.moveDuration = Math.min(1200, baseMs) / 1000;
  }

  function ingestView(view) {
    if (!view) return;
    lastView = view;
    if ("sel" in view) {
      selectedKey = view.sel ? String(view.sel) : null;
    }
    var list = Array.isArray(view.agents) ? view.agents : (Array.isArray(view) ? view : []);
    var byKey = {};
    for (var i = 0; i < list.length; i++) {
      if (list[i] && list[i].key) byKey[String(list[i].key)] = list[i];
    }

    var bubbleChanged = false;
    agents.forEach(function (rec) {
      var src = byKey[rec.key] || {};
      var nextCls = normCls(src.cls);
      var nextLabel = src.label ? String(src.label) : "대기";
      var nextName = src.name ? String(src.name) : rec.seat.name;
      var nextBubble = cleanText(src.bubble || "").trim();
      var nextTalkId = src.talkId ? String(src.talkId) : (src.talk_id ? String(src.talk_id) : "");

      // Detect new bubble or talkId arrival -> trigger talk pose
      var bSig = nextTalkId + "|" + nextBubble;
      if (nextBubble && bSig !== rec.lastBubbleSig) {
        rec.talkUntil = timeAcc + 4.5;
        bubbleChanged = true;
      } else if (nextBubble !== rec.bubble || nextTalkId !== rec.talkId) {
        bubbleChanged = true;
      }
      rec.lastBubbleSig = bSig;

      // Detect state transition for movement & done hop
      if (nextCls !== rec.prevCls) {
        if (nextCls === "run") {
          startMove(rec, rec.seat.x + rec.seat.workDx, rec.seat.z + rec.seat.workDz, false);
          rec.settleTimer = 0.24; // §3-3 seat 240ms
        } else if (rec.prevCls === "run") {
          startMove(rec, rec.seat.x, rec.seat.z, true);
          rec.settleTimer = 0.30; // §3-3 return 300ms
        }
        if (nextCls === "done") {
          rec.doneHopT = 0.65;
        }
        rec.prevCls = nextCls;
      }

      rec.cls = nextCls;
      rec.label = nextLabel;
      rec.name = nextName;
      rec.bubble = nextBubble;
      rec.talkId = nextTalkId;

      if (rec.chipEl) {
        var sel = rec.key === selectedKey;
        rec.chipEl.setAttribute("data-cls", rec.cls);
        rec.chipEl.setAttribute("data-selected", sel ? "true" : "false");
        if (rec.nameEl && rec.nameEl.textContent !== rec.name) rec.nameEl.textContent = rec.name;
        if (rec.stateEl && rec.stateEl.textContent !== rec.label) rec.stateEl.textContent = rec.label;
      }
      if (rec.hitEl) {
        var sel2 = rec.key === selectedKey;
        rec.hitEl.setAttribute("aria-pressed", sel2 ? "true" : "false");
        rec.hitEl.setAttribute("aria-label", rec.name + " (" + rec.label + ")");
      }
    });

    if (bubbleChanged) renderBubblesDOM(false);
  }

  function stepAgents(dt) {
    var blobDirty = false;
    var activeTalkingChanged = false;

    agents.forEach(function (rec) {
      // Optional idle roam within tight personal radius when actionMode === "roam"
      if (!reducedMotion && rec.cls === "idle" && actionMode === "roam" && rec.moveDuration === 0 && timeAcc > rec.nextRoamAt) {
        var rAng = (timeAcc * 1.7 + rec.phase) % (Math.PI * 2);
        var rad = 0.22 + (rec.idx % 3) * 0.06;
        var nx = clamp(rec.seat.x + Math.cos(rAng) * rad, -3.4, 3.4);
        var nz = clamp(rec.seat.z + Math.sin(rAng) * rad, -2.6, 2.65);
        startMove(rec, nx, nz, false);
        rec.nextRoamAt = timeAcc + 5.5 + (rec.idx % 3) * 1.4;
      } else if (actionMode === "rest" && rec.cls === "idle" && rec.moveDuration === 0) {
        if (Math.hypot(rec.posX - rec.seat.x, rec.posZ - rec.seat.z) > 0.02) {
          startMove(rec, rec.seat.x, rec.seat.z, true);
        }
      }

      // Locomotion interpolation (§3-3 ease-in-out)
      if (rec.moveDuration > 0) {
        rec.moveElapsed += dt;
        var u = Math.min(1, rec.moveElapsed / rec.moveDuration);
        var e = easeInOutQuad(u);
        rec.posX = rec.startX + (rec.targetX - rec.startX) * e;
        rec.posZ = rec.startZ + (rec.targetZ - rec.startZ) * e;
        if (u >= 1) {
          rec.moveDuration = 0;
          rec.posX = rec.targetX;
          rec.posZ = rec.targetZ;
        }
        blobDirty = true;
      }
      if (rec.settleTimer > 0) rec.settleTimer = Math.max(0, rec.settleTimer - dt);
      if (rec.doneHopT > 0) rec.doneHopT = Math.max(0, rec.doneHopT - dt);

      // Pose determination (§3-3)
      var pose = "idle_a";
      if (rec.manualPose) {
        pose = rec.manualPose;
      } else if (rec.cls === "block") {
        pose = "trouble";
      } else if (rec.talkUntil > timeAcc && rec.bubble) {
        pose = "talk";
      } else if (rec.cls === "run") {
        // §3-3: typing 160ms x 2 frames ONLY when actual work event (cls === 'run')
        var frameIdx = Math.floor((timeAcc * 1000) / 160) % 2;
        pose = frameIdx === 0 ? "typing_a" : "typing_b";
      } else if (rec.cls === "done") {
        pose = "done";
      } else if (actionMode === "rest") {
        pose = "think";
      } else {
        // Gentle idle_a / idle_b alternation every 1200ms (2400ms full cycle)
        pose = (Math.floor((timeAcc * 1000 + rec.idx * 300) / 1200) % 2 === 0) ? "idle_a" : "idle_b";
      }
      if (pose !== rec.pose) {
        var wasTalk = rec.pose === "talk";
        applyPoseUV(rec, pose);
        if (wasTalk && pose !== "talk") activeTalkingChanged = true;
      }

      // Scale & subtle Y offset (§3-3)
      var sy = AVATAR_SCALE_Y;
      var sx = AVATAR_SCALE_X;
      var offY = 0;
      var offX = 0;
      var isSel = rec.key === selectedKey;

      if (!reducedMotion) {
        if (rec.cls === "run") {
          // Crisp 160ms typing cadence micro-pulse
          var tPulse = Math.sin((timeAcc * Math.PI) / 0.16);
          sy = AVATAR_SCALE_Y * (1 + 0.008 * Math.abs(tPulse));
          offY = Math.abs(tPulse) * 0.012;
        } else if (rec.cls === "block") {
          offX = Math.sin(timeAcc * 16 + rec.phase) * 0.025;
        } else if (rec.doneHopT > 0) {
          var k = 1 - rec.doneHopT / 0.65;
          offY = Math.sin(k * Math.PI) * 0.14;
        } else if (actionMode === "dance" && rec.cls === "idle") {
          offY = Math.abs(Math.sin(timeAcc * 5.2 + rec.phase)) * 0.08;
        } else if (!interacting && !isSel && rec.cls !== "off") {
          // §3-3 idle breathing: 2400ms loop, scaleY 1 -> 1.015, ease-in-out, paused during interaction
          var bCycle = (timeAcc % 2.4) / 2.4;
          var bWave = 0.5 - 0.5 * Math.cos(bCycle * Math.PI * 2);
          sy = AVATAR_SCALE_Y * (1 + 0.015 * bWave);
        }
      }
      if (isSel) {
        sx *= 1.05;
        sy *= 1.05;
      }

      rec.group.position.set(rec.posX + offX, offY, rec.posZ);
      rec.body.scale.set(sx, sy, 1);
      rec.body.rotation.y = AZIMUTH_RAD; // Camera-facing billboard along orthographic azimuth
      rec.bodyMat.opacity = rec.cls === "off" ? 0.6 : 1.0;

      // Status Ring Pulse (§3-3: 1600ms opacity 0.45 <-> 0.9, fixed when prefers-reduced-motion)
      var ringOp = 0.55;
      if (rec.cls === "off") {
        ringOp = 0.25;
      } else if (rec.cls === "block") {
        ringOp = 0.90;
        rec.ringMat.color.setHex(0xf87171);
      } else {
        rec.ringMat.color.setHex(rec.seat.color);
        if (rec.cls === "run" || isSel) {
          if (reducedMotion) {
            ringOp = isSel ? 0.90 : 0.78;
          } else {
            var rWave = 0.5 - 0.5 * Math.cos(((timeAcc % 1.6) / 1.6) * Math.PI * 2);
            ringOp = 0.45 + 0.45 * rWave;
          }
        }
      }
      rec.ringMat.opacity = ringOp;
      var ringScale = isSel ? 1.14 : 1.0;
      rec.ring.scale.set(ringScale, 1, ringScale);

      if (blobDirty && blobInst) {
        dummyObj.position.set(rec.posX, 0.016, rec.posZ);
        dummyObj.scale.set(isSel ? 1.12 : 1.0, 1, isSel ? 1.12 : 1.0);
        dummyObj.updateMatrix();
        blobInst.setMatrixAt(rec.idx, dummyObj.matrix);
      }
    });

    if (blobDirty && blobInst) blobInst.instanceMatrix.needsUpdate = true;
    if (activeTalkingChanged) renderBubblesDOM(false);
  }

  function applyMood(name) {
    var m = ENV_MOODS[name] || ENV_MOODS.jarvis;
    envName = (name in ENV_MOODS) ? name : "jarvis";
    if (!built || !scene) return;
    scene.background = new THREE.Color(m.bg);
    if (hemiLight) {
      hemiLight.color.setHex(m.hemiSky);
      hemiLight.groundColor.setHex(m.hemiGnd);
      hemiLight.intensity = m.hemiInt;
    }
    if (dirLight) {
      dirLight.color.setHex(m.dirCol);
      dirLight.intensity = m.dirInt;
    }
    if (renderer && "toneMappingExposure" in renderer) {
      renderer.toneMappingExposure = m.exposure;
    }
  }

  function configureRenderer(r, phone) {
    // §3-4 DPR budget: PC min(dpr, 2), Phone min(dpr, 1.25) -> 1.0 if < 30fps
    var rawDpr = global.devicePixelRatio || 1;
    var cap = phone ? (dprClampedLow ? 1.0 : 1.25) : 2.0;
    activeDpr = Math.min(rawDpr, cap);
    r.setPixelRatio(activeDpr);

    // §3-1 Tone mapping & Color space (with constant guards for cross-revision safety)
    if ("toneMapping" in r && THREE.ACESFilmicToneMapping !== undefined) {
      r.toneMapping = THREE.ACESFilmicToneMapping;
      r.toneMappingExposure = 1.0;
    }
    if ("outputColorSpace" in r && THREE.SRGBColorSpace !== undefined) {
      r.outputColorSpace = THREE.SRGBColorSpace;
    } else if ("outputEncoding" in r && THREE.sRGBEncoding !== undefined) {
      r.outputEncoding = THREE.sRGBEncoding;
    }

    // §3-1 PCFShadowMap (single DirectionalLight caster, 1024 phone / 2048 PC)
    r.shadowMap.enabled = true;
    if (THREE.PCFShadowMap !== undefined) {
      r.shadowMap.type = THREE.PCFShadowMap;
    }
  }

  // ---- Public API ----
  var Room3D = {
    version: VERSION,

    build: function (webGLRenderer, host, opts) {
      Room3D.dispose();
      THREE = global.THREE;
      if (!THREE || !webGLRenderer || !host) return false;

      opts = opts || {};
      renderer = webGLRenderer;
      hostEl = host;
      onSelectCb = typeof opts.onSelect === "function" ? opts.onSelect : null;
      if (opts.env && opts.env in ENV_MOODS) envName = opts.env;
      if (opts.action) actionMode = opts.action;

      buildGen++;
      var gen = buildGen;
      isPhone = detectPhone();
      reducedMotion = detectReducedMotion();
      dprClampedLow = false;
      lowFpsCount = 0;
      timeAcc = 0;
      fpsAvg = 60;
      lastBubbleSig = "";

      if (global.matchMedia) {
        try {
          reducedMql = global.matchMedia("(prefers-reduced-motion: reduce)");
          onReducedChange = function (e) { reducedMotion = !!e.matches; };
          if (reducedMql.addEventListener) reducedMql.addEventListener("change", onReducedChange);
        } catch (e) {}
      }

      configureRenderer(renderer, isPhone);

      scene = new THREE.Scene();
      scene.background = new THREE.Color(ENV_MOODS[envName].bg);

      // §3-1 OrthographicCamera, azimuth 45 deg, elevation 35.264 deg
      camera = new THREE.OrthographicCamera(-6, 6, 4.5, -4.5, 0.1, 100);
      camState = { tx: 0, ty: 0.85, tz: 0, zoom: 1.0 };
      camGoal  = { tx: 0, ty: 0.85, tz: 0, zoom: 1.0 };

      // §3-1 Lights: Hemisphere(#cfe3ff / #3a2a1f, 1.0) + Directional(#ffe9cc, 2.4, castShadow)
      hemiLight = new THREE.HemisphereLight(0xcfe3ff, 0x3a2a1f, 1.0);
      hemiLight.name = "Lights/Hemisphere";
      scene.add(hemiLight);

      dirLight = new THREE.DirectionalLight(0xffe9cc, 2.4);
      dirLight.name = "Lights/Directional";
      dirLight.position.set(6.5, 11.5, 5.5);
      dirLight.castShadow = true;
      currentShadowSize = isPhone ? 1024 : 2048;
      dirLight.shadow.mapSize.set(currentShadowSize, currentShadowSize);
      dirLight.shadow.camera.near = 1;
      dirLight.shadow.camera.far = 30;
      dirLight.shadow.camera.left = -6.5;
      dirLight.shadow.camera.right = 6.5;
      dirLight.shadow.camera.top = 6.0;
      dirLight.shadow.camera.bottom = -6.0;
      dirLight.shadow.bias = -0.0005;
      dirLight.shadow.normalBias = 0.025;
      scene.add(dirLight);

      // Build 8x6x2.8m Room/Shell (1 merged mesh), Room/Furniture (InstancedMesh), Room/Agents (6 seats)
      scene.add(buildRoomShell(isPhone));
      scene.add(buildFurnitureAndProps(isPhone));
      scene.add(buildAgents(isPhone));

      buildOverlay();
      hostEl.classList.add("in-room3d");
      built = true;

      applyMood(envName);
      Room3D.resize();
      loadAvatarsAndAtlas(gen);
      return true;
    },

    update: function (view, dt) {
      if (!built || !renderer || !scene || !camera) return;
      var delta = (typeof dt === "number" && isFinite(dt) && dt > 0) ? Math.min(0.05, dt) : 0.016;
      timeAcc += delta;

      // Rolling FPS tracking & §3-4 phone DPR fallback (1.25 -> 1.0 if < 30fps)
      var instFps = 1 / Math.max(0.004, delta);
      fpsAvg = fpsAvg * 0.92 + instFps * 0.08;
      if (isPhone && !dprClampedLow && timeAcc > 2.0) {
        if (fpsAvg < 30) {
          lowFpsCount++;
          if (lowFpsCount > 30) {
            dprClampedLow = true;
            activeDpr = Math.min(global.devicePixelRatio || 1, 1.0);
            renderer.setPixelRatio(activeDpr);
          }
        } else {
          lowFpsCount = Math.max(0, lowFpsCount - 1);
        }
      }

      if (view) ingestView(view);

      // Smooth orthographic camera pan/zoom damping
      var k = reducedMotion ? 1.0 : Math.min(1, delta * 9);
      camState.tx += (camGoal.tx - camState.tx) * k;
      camState.ty += (camGoal.ty - camState.ty) * k;
      camState.tz += (camGoal.tz - camState.tz) * k;
      camState.zoom += (camGoal.zoom - camState.zoom) * k;
      updateCameraTransform();

      stepAgents(delta);
      renderer.render(scene, camera);
      updateOverlayPositions();
    },

    syncView: function (view) {
      if (!built || !view) return;
      ingestView(view);
      updateOverlayPositions();
    },

    setPose: function (key, pose) {
      var rec = agentByKey[key];
      if (!rec) return;
      if (!pose) {
        rec.manualPose = null;
        return;
      }
      rec.manualPose = String(pose);
      applyPoseUV(rec, rec.manualPose);
    },

    setSelected: function (key) {
      selectedKey = key ? String(key) : null;
      if (!built) return;
      agents.forEach(function (rec) {
        var on = rec.key === selectedKey;
        if (rec.chipEl) rec.chipEl.setAttribute("data-selected", on ? "true" : "false");
        if (rec.hitEl) rec.hitEl.setAttribute("aria-pressed", on ? "true" : "false");
      });
      renderBubblesDOM(true);
    },

    setEnv: function (name) {
      applyMood(name);
    },

    setAction: function (action) {
      actionMode = String(action || "roam");
    },

    setInteraction: function (active) {
      interacting = !!active;
    },

    zoom: function (factor) {
      if (!built) return;
      var f = Number(factor) || 1;
      // factor < 1 means zoom in (same convention as v5 zoom(0.82)/zoom(1.22))
      var mult = f > 0 ? (1 / f) : 1;
      camGoal.zoom = clamp(camGoal.zoom * mult, 0.78, 2.20);
    },

    panBy: function (dxPx, dyPx) {
      if (!built || !hostGeom.w || !hostGeom.h) return;
      var viewW = (camera.right - camera.left) / camState.zoom;
      var viewH = (camera.top - camera.bottom) / camState.zoom;
      var worldDx = -(dxPx / hostGeom.w) * viewW;
      var worldDy = (dyPx / hostGeom.h) * viewH;
      // Map screen right/up into floor XZ plane along 45 deg isometric axes
      var cos45 = Math.SQRT1_2;
      camGoal.tx = clamp(camGoal.tx + (worldDx * cos45 - worldDy * cos45), -2.8, 2.8);
      camGoal.tz = clamp(camGoal.tz + (-worldDx * cos45 - worldDy * cos45), -2.4, 2.4);
    },

    focusSeat: function (key) {
      var rec = agentByKey[key];
      if (!rec) return;
      camGoal.tx = clamp(rec.posX * 0.65, -2.5, 2.5);
      camGoal.ty = 0.85;
      camGoal.tz = clamp(rec.posZ * 0.65, -2.2, 2.2);
      camGoal.zoom = 1.28;
    },

    resetView: function (animate) {
      camGoal.tx = 0; camGoal.ty = 0.85; camGoal.tz = 0; camGoal.zoom = 1.0;
      if (!animate) {
        camState.tx = 0; camState.ty = 0.85; camState.tz = 0; camState.zoom = 1.0;
        if (built) updateCameraTransform();
      }
    },

    hitTest: function (clientX, clientY) {
      if (!built || !hostEl || !camera) return null;
      var cx = Number(clientX);
      var cy = Number(clientY);
      if (!isFinite(cx) || !isFinite(cy)) return null;

      // 1. Check 44x44px DOM touch targets front-to-back
      var sorted = agents.slice().sort(function (a, b) {
        return (b.posX + b.posZ) - (a.posX + a.posZ);
      });
      for (var i = 0; i < sorted.length; i++) {
        var hit = sorted[i].hitEl;
        if (!hit) continue;
        var r = hit.getBoundingClientRect();
        if (r.width > 0 && r.height > 0 && cx >= r.left && cx <= r.right && cy >= r.top && cy <= r.bottom) {
          return sorted[i].key;
        }
      }

      // 2. Fallback Three.js raycast against avatar billboard meshes
      var rect = hostEl.getBoundingClientRect();
      if (rect.width < 2 || rect.height < 2) return null;
      var nx = ((cx - rect.left) / rect.width) * 2 - 1;
      var ny = -((cy - rect.top) / rect.height) * 2 + 1;
      var ray = new THREE.Raycaster();
      ray.setFromCamera(new THREE.Vector2(nx, ny), camera);
      var bodies = agents.map(function (a) { return a.body; });
      var hits = ray.intersectObjects(bodies, false);
      if (hits.length && hits[0].object && hits[0].object.userData.agentKey) {
        return hits[0].object.userData.agentKey;
      }
      return null;
    },

    project: function (x, y, z) {
      return projectPoint(x, y, z);
    },

    resize: function () {
      if (!built || !renderer || !hostEl || !camera) return;
      var w = hostEl.clientWidth || Math.round(hostEl.getBoundingClientRect().width);
      var h = hostEl.clientHeight || Math.round(hostEl.getBoundingClientRect().height);
      if (w < 2 || h < 2) return;
      hostGeom.w = w;
      hostGeom.h = h;

      var nowPhone = detectPhone();
      if (nowPhone !== isPhone) {
        isPhone = nowPhone;
        dprClampedLow = false;
        var cap = isPhone ? 1.25 : 2.0;
        activeDpr = Math.min(global.devicePixelRatio || 1, cap);
        renderer.setPixelRatio(activeDpr);
        var targetShadow = isPhone ? 1024 : 2048;
        if (dirLight && dirLight.shadow && currentShadowSize !== targetShadow) {
          currentShadowSize = targetShadow;
          if (dirLight.shadow.map) {
            try { dirLight.shadow.map.dispose(); } catch (e) {}
            dirLight.shadow.map = null;
          }
          dirLight.shadow.mapSize.set(currentShadowSize, currentShadowSize);
        }
      } else {
        var cap2 = isPhone ? (dprClampedLow ? 1.0 : 1.25) : 2.0;
        activeDpr = Math.min(global.devicePixelRatio || 1, cap2);
        renderer.setPixelRatio(activeDpr);
      }

      renderer.setSize(w, h, false);
      computeAutoFitFrustum(w, h);
      renderBubblesDOM(true);
      updateOverlayPositions();
    },

    dispose: function () {
      buildGen++;
      built = false;

      if (reducedMql && onReducedChange) {
        try {
          if (reducedMql.removeEventListener) reducedMql.removeEventListener("change", onReducedChange);
        } catch (e) {}
      }
      reducedMql = null;
      onReducedChange = null;

      if (dirLight && dirLight.shadow && dirLight.shadow.map) {
        try { dirLight.shadow.map.dispose(); } catch (e) {}
      }

      // Dispose scene graph traversal + owned resource registries (0 leaks)
      if (scene) {
        try {
          scene.traverse(function (o) {
            if (o.geometry && o.geometry.dispose) { try { o.geometry.dispose(); } catch (e) {} }
            if (o.material) {
              var ms = Array.isArray(o.material) ? o.material : [o.material];
              for (var i = 0; i < ms.length; i++) {
                var m = ms[i];
                if (!m) continue;
                if (m.map && m.map.dispose) { try { m.map.dispose(); } catch (e) {} }
                if (m.emissiveMap && m.emissiveMap.dispose) { try { m.emissiveMap.dispose(); } catch (e) {} }
                if (m.dispose) { try { m.dispose(); } catch (e) {} }
              }
            }
          });
        } catch (e) {}
      }
      ownedGeos.forEach(function (g) { try { g.dispose(); } catch (e) {} });
      ownedMats.forEach(function (m) { try { m.dispose(); } catch (e) {} });
      ownedTexs.forEach(function (t) { try { t.dispose(); } catch (e) {} });
      ownedGeos = [];
      ownedMats = [];
      ownedTexs = [];
      texBytesMap.clear();

      if (overlayEl && overlayEl.parentNode) {
        overlayEl.parentNode.removeChild(overlayEl);
      }
      if (hostEl) {
        hostEl.classList.remove("in-room3d");
      }

      overlayEl = null;
      hitLayerEl = null;
      chipsLayerEl = null;
      bubblesLayerEl = null;
      scene = null;
      camera = null;
      hemiLight = null;
      dirLight = null;
      blobInst = null;
      renderer = null;
      hostEl = null;
      agents = [];
      agentByKey = {};
      lastBubbleSig = "";
      onSelectCb = null;
      dummyObj = null;
    },

    diagnostics: function () {
      var info = renderer && renderer.info ? renderer.info : null;
      var renderInfo = info && info.render ? info.render : { triangles: 0, calls: 0 };
      var memInfo = info && info.memory ? info.memory : { geometries: 0, textures: 0 };
      var poses = {};
      var atlasCount = 0;
      var fallbackCount = 0;
      agents.forEach(function (rec) {
        poses[rec.key] = rec.pose;
        if (rec.atlasLoaded) atlasCount++;
        if (rec.fallbackLoaded) fallbackCount++;
      });
      var vBytes = totalVramBytes();
      return {
        version: VERSION,
        ready: built,
        isPhone: isPhone,
        triangles: renderInfo.triangles || 0,
        calls: renderInfo.calls || 0,
        geometries: memInfo.geometries || 0,
        textures: memInfo.textures || 0,
        dpr: Number(activeDpr.toFixed(2)),
        shadowMapSize: currentShadowSize,
        vramBytes: vBytes,
        vramMB: Number((vBytes / (1024 * 1024)).toFixed(2)),
        fps: Number(fpsAvg.toFixed(1)),
        reducedMotion: reducedMotion,
        poses: poses,
        atlasLoaded: atlasCount,
        fallbackAvatars: fallbackCount,
        manifestLoaded: !!manifestInfo,
        host: { width: hostGeom.w, height: hostGeom.h },
        camera: {
          type: camera ? camera.type : "none",
          azimuthDeg: 45,
          elevationDeg: Number((ELEVATION_RAD * 180 / Math.PI).toFixed(3)),
          zoom: Number(camState.zoom.toFixed(2)),
          target: { x: Number(camState.tx.toFixed(2)), y: Number(camState.ty.toFixed(2)), z: Number(camState.tz.toFixed(2)) }
        }
      };
    }
  };

  global.Room3D = Room3D;
})(typeof window !== "undefined" ? window : globalThis);
