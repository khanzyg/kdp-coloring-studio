/* ============================================================
   ken.js — 「검객 작업실」 무대 (검객 테마 전용 경량 캔버스)
   ------------------------------------------------------------
   · Three.js 에 기대지 않는 순수 Canvas 2D — 아이폰 WebView 발열·프레임 예산 안에서 돈다.
   · 배경(하늘·산·도리이·도장·대나무·바닥)은 리사이즈 때 한 장 캐시하고, 매 프레임은 인물·연출만 그린다.
   · 데이터는 v5 의 window.HOLO.state( api/pc/live 결과 )만 읽는다 — 지어낸 수치는 만들지 않는다.
       views[i].cls   run / done / block / idle / off
       views[i].seconds · state.live.agents[i].chars · state.live.timeline[]
   · 주인공 컷인: 지금 일하는(view.cls==='run') 한 명만 전경으로 튀어나오고 나머지는 실루엣 관전자.
   · 티키타카 = 검격전: 타임라인에 새 발언이 들어오면 그 사람이 검을 휘두르고, 연달아 들어오면 패링 불꽃.
   · 테마가 'kenshi-dojo' 일 때만 돈다(테마를 바꾸면 즉시 정지). 30fps 상한·화면 가림 시 정지.
   ============================================================ */
(function (root) {
  'use strict';

  var doc = root.document;
  if (!doc) return;

  var THEME = 'kenshi-dojo';
  var FPS = 30;

  /* 캐릭터 자리 — 지정석 없음. 장면(주인공 유무)에 따라 target 자리가 바뀐다. */
  var CAST = {
    mungchi: { weapon: 'brush',  place: [0.795, 0.865], depth: 1.00, phase: 0.0, tilt: 2.2 },
    claude:  { weapon: 'odachi', place: [0.500, 0.895], depth: 1.05, phase: 1.7, tilt: -1.6 },
    codex:   { weapon: 'twin',   place: [0.205, 0.872], depth: 1.01, phase: 3.1, tilt: 1.2 },
    gemini:  { weapon: 'fan',    place: [0.505, 0.625], depth: 0.78, phase: 4.4, tilt: -2.4 },
    muse:    { weapon: 'mallet', place: [0.245, 0.650], depth: 0.82, phase: 5.3, tilt: 2.8 },
    grok:    { weapon: 'sickle', place: [0.775, 0.650], depth: 0.82, phase: 2.4, tilt: -2.0 }
  };
  var ORDER = ['muse', 'gemini', 'grok', 'codex', 'claude', 'mungchi'];   /* 뒤 → 앞 */
  /* 주인공이 나올 때 나머지 5명이 물러나는 자리 */
  var SIDE = [[0.050, 0.700], [0.175, 0.620], [0.825, 0.620], [0.950, 0.700], [0.50, 0.575]];
  var FALLBACK = {
    mungchi: { name: '뭉치', en: 'MUNCHI', role: '총괄 MC', hex: '#FFB347' },
    muse:    { name: '뮤즈', en: 'MUSE', role: '방송국 연출', hex: '#8B9DFF' },
    codex:   { name: '코덱스', en: 'CODEX', role: '코드·제작', hex: '#7BD88F' },
    claude:  { name: '클로드', en: 'CLAUDE', role: '문서·기획', hex: '#FF8F70' },
    gemini:  { name: '제미나이', en: 'GEMINI', role: '이미지·영상', hex: '#A78BFA' },
    grok:    { name: '그록', en: 'GROK', role: '리서치·팩폭', hex: '#38BDF8' }
  };

  var S = {
    active: false, raf: 0, last: 0, acc: 0, t: 0,
    W: 1, H: 1, dpr: 1,
    cast: {}, order: ORDER.slice(),
    prot: '', sideAge: 0,
    slashes: [], sparks: [], bubbles: [], petals: [], embers: [], motes: [],
    seen: {}, booted: false, titleKey: '', cutT: -1, flash: 0,
    lastCls: {}, doneBurst: {}, reduced: false,
    bg: null, bgW: 0, bgH: 0
  };

  function $(id) { return doc.getElementById(id); }
  function clamp(v, a, b) { return v < a ? a : v > b ? b : v; }
  function lerp(a, b, t) { return a + (b - a) * t; }
  function damp(a, b, l, dt) { return lerp(a, b, 1 - Math.exp(-l * dt)); }
  function rand(a, b) { return a + Math.random() * (b - a); }
  function esc(s) {
    return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }
  function fmt(n) { return String(Math.round(Number(n) || 0)).replace(/\B(?=(\d{3})+(?!\d))/g, ','); }
  function dur(sec) {
    var s = Math.max(0, Math.round(Number(sec) || 0));
    if (s < 60) return s + '초';
    var m = Math.floor(s / 60), r = s % 60;
    if (m < 60) return r ? m + '분 ' + r + '초' : m + '분';
    return Math.floor(m / 60) + '시간 ' + (m % 60) + '분';
  }
  function clip(s, n) {
    s = String(s == null ? '' : s).replace(/\s+/g, ' ').trim();
    return s.length > n ? s.slice(0, n - 1) + '…' : s;
  }

  /* ---------- 캐릭터 상태 ---------- */
  function makeCast() {
    var out = {};
    ORDER.forEach(function (k) {
      var c = CAST[k];
      out[k] = {
        key: k, weapon: c.weapon, phase: c.phase, tilt: c.tilt || 0,
        x: c.place[0], y: c.place[1], s: 1, depth: c.depth, a: 1,
        tx: c.place[0], ty: c.place[1], ts: 1, td: c.depth, ta: 1,
        cls: 'idle', swing: 0, sheathe: 0, kneel: 0, bump: 0,
        hex: FALLBACK[k].hex, name: FALLBACK[k].name, en: FALLBACK[k].en,
        role: FALLBACK[k].role, model: '', secs: 0, chars: 0, now: ''
      };
    });
    return out;
  }

  function viewOf(views, key) {
    if (!views) return null;
    for (var i = 0; i < views.length; i++) if (views[i] && views[i].key === key) return views[i];
    return null;
  }

  function liveState() {
    var h = root.HOLO;
    if (!h) return null;
    try { return h.state || null; } catch (e) { return null; }
  }

  function elapsedOf(v, pollAt) {
    if (!v) return 0;
    var base = Number(v.seconds) || 0;
    if (v.cls !== 'run' || !pollAt) return base;
    return base + Math.max(0, (Date.now() - pollAt) / 1000);
  }

  function charsOf(live, key) {
    var list = (live && live.agents) || [];
    for (var i = 0; i < list.length; i++) {
      if (list[i] && list[i].key === key) return Number(list[i].chars) || 0;
    }
    return 0;
  }

  /* 타임라인의 사람 이름(한글) → 키 */
  function keyOfName(name) {
    var n = String(name || '');
    for (var k in FALLBACK) if (FALLBACK[k].name === n || FALLBACK[k].en === n.toUpperCase()) return k;
    if (/뮤즈|muse/i.test(n)) return 'muse';
    return '';
  }

  /* ============================================================
     배경 — 리사이즈 때 한 장만 그린다
     ============================================================ */
  function paintBg(w, h) {
    var cv = doc.createElement('canvas');
    cv.width = Math.max(1, Math.round(w * S.dpr));
    cv.height = Math.max(1, Math.round(h * S.dpr));
    var g = cv.getContext('2d');
    if (!g) return null;
    g.setTransform(S.dpr, 0, 0, S.dpr, 0, 0);

    var hor = h * 0.60;          /* 지평선 */
    var sky = g.createLinearGradient(0, 0, 0, hor);
    sky.addColorStop(0, '#080510');
    sky.addColorStop(0.30, '#1B0A1E');
    sky.addColorStop(0.56, '#431424');
    sky.addColorStop(0.78, '#8B2A26');
    sky.addColorStop(0.93, '#C9572F');
    sky.addColorStop(1, '#EE9A5A');
    g.fillStyle = sky;
    g.fillRect(0, 0, w, hor + 1);

    /* 해 — 낮게 진 붉은 해 */
    var sx = w * 0.745, sy = h * 0.495, sr = h * 0.100;
    var halo = g.createRadialGradient(sx, sy, sr * 0.2, sx, sy, sr * 4.2);
    halo.addColorStop(0, 'rgba(255,196,120,.55)');
    halo.addColorStop(0.28, 'rgba(255,140,86,.26)');
    halo.addColorStop(0.62, 'rgba(200,70,60,.10)');
    halo.addColorStop(1, 'rgba(120,20,40,0)');
    g.fillStyle = halo;
    g.beginPath(); g.arc(sx, sy, sr * 4.2, 0, Math.PI * 2); g.fill();
    var disc = g.createRadialGradient(sx, sy - sr * 0.3, sr * 0.1, sx, sy, sr);
    disc.addColorStop(0, '#FFF0CE');
    disc.addColorStop(0.55, '#FFC478');
    disc.addColorStop(1, '#F2793F');
    g.fillStyle = disc;
    g.beginPath(); g.arc(sx, sy, sr, 0, Math.PI * 2); g.fill();

    /* 구름 띠 — 해를 가로지르는 얇은 층운 */
    function cloud(y, hh, a, col) {
      g.fillStyle = col;
      g.globalAlpha = a;
      g.beginPath();
      g.moveTo(-w * 0.1, y);
      g.bezierCurveTo(w * 0.28, y - hh, w * 0.62, y + hh * 0.7, w * 1.1, y - hh * 0.5);
      g.lineTo(w * 1.1, y + hh * 0.5);
      g.bezierCurveTo(w * 0.6, y + hh * 1.5, w * 0.24, y + hh * 0.4, -w * 0.1, y + hh);
      g.closePath(); g.fill();
      g.globalAlpha = 1;
    }
    cloud(h * 0.30, h * 0.012, 0.42, '#1D0B1C');
    cloud(h * 0.385, h * 0.016, 0.5, '#2A0E1E');
    cloud(h * 0.455, h * 0.009, 0.36, '#4A1420');

    /* 먼 산 — 두 겹 */
    function ridge(baseY, amp, col, a) {
      g.globalAlpha = a;
      g.fillStyle = col;
      g.beginPath();
      g.moveTo(-4, baseY);
      var n = 9;
      for (var i = 0; i <= n; i++) {
        var u = i / n;
        var x = u * w;
        var y = baseY - Math.sin(u * Math.PI * 1.7 + 0.5) * amp * (1 - u * 0.25) - Math.sin(u * 22) * amp * 0.10;
        g.lineTo(x, y);
      }
      g.lineTo(w + 4, baseY + 40);
      g.lineTo(-4, baseY + 40);
      g.closePath(); g.fill();
      g.globalAlpha = 1;
    }
    ridge(hor - h * 0.055, h * 0.075, '#2A0E1B', 0.85);
    ridge(hor - h * 0.012, h * 0.045, '#170812', 0.95);

    /* 새 — 세 마리 갈매기 */
    g.strokeStyle = 'rgba(30,10,18,.75)';
    g.lineWidth = 1.4;
    [[0.30, 0.255, 1], [0.36, 0.29, 0.78], [0.24, 0.315, 0.62]].forEach(function (b) {
      var bx = w * b[0], by = h * b[1], bs = 7 * b[2];
      g.beginPath();
      g.moveTo(bx - bs, by); g.quadraticCurveTo(bx - bs * 0.4, by - bs * 0.55, bx, by - bs * 0.1);
      g.quadraticCurveTo(bx + bs * 0.4, by - bs * 0.55, bx + bs, by);
      g.stroke();
    });

    /* 땅 */
    var ground = g.createLinearGradient(0, hor, 0, h);
    ground.addColorStop(0, '#3A1620');
    ground.addColorStop(0.22, '#22101A');
    ground.addColorStop(0.7, '#100710');
    ground.addColorStop(1, '#070309');
    g.fillStyle = ground;
    g.fillRect(0, hor, w, h - hor);
    /* 지평선 빛 */
    var rim = g.createLinearGradient(0, hor - h * 0.012, 0, hor + h * 0.055);
    rim.addColorStop(0, 'rgba(255,150,90,0)');
    rim.addColorStop(0.45, 'rgba(255,168,110,.24)');
    rim.addColorStop(1, 'rgba(255,120,70,0)');
    g.fillStyle = rim;
    g.fillRect(0, hor - h * 0.012, w, h * 0.067);

    /* 해 반사 — 바닥의 붉은 기둥 */
    var refl = g.createLinearGradient(sx, hor, sx, h * 0.94);
    refl.addColorStop(0, 'rgba(255,150,92,.20)');
    refl.addColorStop(0.55, 'rgba(255,110,70,.07)');
    refl.addColorStop(1, 'rgba(255,90,60,0)');
    g.fillStyle = refl;
    g.beginPath();
    g.moveTo(sx - w * 0.062, hor);
    g.lineTo(sx + w * 0.062, hor);
    g.lineTo(sx + w * 0.15, h * 0.94);
    g.lineTo(sx - w * 0.15, h * 0.94);
    g.closePath(); g.fill();

    /* 도리이 — 왼쪽 언덕 */
    drawTorii(g, w, h, hor);
    /* 도장 — 오른쪽 */
    drawDojo(g, w, h, hor);
    /* 대나무 — 양 끝 */
    drawBamboo(g, w, h);
    /* 석등 */
    drawLantern(g, w, h, w * 0.105, h * 0.815);

    /* 바닥 돌·자갈 — 아주 옅게 */
    g.globalAlpha = 0.30;
    for (var i = 0; i < 60; i++) {
      var px = Math.random() * w, py = hor + Math.random() * (h - hor);
      var rw = rand(1, 3.4);
      g.fillStyle = Math.random() > 0.5 ? '#3A2430' : '#1C101A';
      g.beginPath(); g.ellipse(px, py, rw, rw * 0.45, 0, 0, Math.PI * 2); g.fill();
    }
    g.globalAlpha = 1;

    /* 종이 질감 — 미세 노이즈 */
    for (var n2 = 0; n2 < 220; n2++) {
      var nx = Math.random() * w, ny = Math.random() * h;
      g.fillStyle = Math.random() > 0.5 ? 'rgba(255,235,220,.045)' : 'rgba(0,0,0,.05)';
      g.fillRect(nx, ny, 1, 1);
    }

    /* 비네트 */
    var vig = g.createRadialGradient(w * 0.5, h * 0.46, Math.min(w, h) * 0.28, w * 0.5, h * 0.5, Math.max(w, h) * 0.78);
    vig.addColorStop(0, 'rgba(0,0,0,0)');
    vig.addColorStop(0.68, 'rgba(0,0,0,.22)');
    vig.addColorStop(1, 'rgba(0,0,0,.72)');
    g.fillStyle = vig;
    g.fillRect(0, 0, w, h);

    return cv;
  }

  function drawTorii(g, w, h, hor) {
    var cx = w * 0.195, span = w * 0.235;
    var top = h * 0.268, base = hor + h * 0.014;
    var pw = Math.max(4, w * 0.020);
    var INK = '#120811';

    /* 기둥 — 아래로 살짝 벌어지는 다리 */
    [cx - span / 2, cx + span / 2].forEach(function (px, i) {
      g.fillStyle = INK;
      g.beginPath();
      g.moveTo(px - pw * 0.55, base);
      g.quadraticCurveTo(px - pw * 0.44, (top + base) / 2, px - pw * 0.34, top + h * 0.075);
      g.lineTo(px + pw * 0.34, top + h * 0.075);
      g.quadraticCurveTo(px + pw * 0.44, (top + base) / 2, px + pw * 0.55, base);
      g.closePath();
      g.fill();
      /* 오른쪽(해 쪽) 림라이트 */
      g.strokeStyle = 'rgba(255,160,110,.30)';
      g.lineWidth = 1.1;
      g.beginPath();
      g.moveTo(px + pw * 0.5, base - 2);
      g.quadraticCurveTo(px + pw * 0.40, (top + base) / 2, px + pw * 0.32, top + h * 0.08);
      g.stroke();
      /* 받침 */
      g.fillStyle = '#0D060C';
      g.fillRect(px - pw * 0.75, base - h * 0.008, pw * 1.5, h * 0.012);
    });

    /* 가사기(맨 위 지붕) — 양 끝이 살짝 들린다 */
    var half = span * 0.78;
    g.fillStyle = INK;
    g.beginPath();
    g.moveTo(cx - half, top + h * 0.012);
    g.quadraticCurveTo(cx, top - h * 0.020, cx + half, top + h * 0.012);
    g.lineTo(cx + half * 0.96, top + h * 0.030);
    g.quadraticCurveTo(cx, top + h * 0.002, cx - half * 0.96, top + h * 0.030);
    g.closePath();
    g.fill();
    /* 들린 끝 */
    g.beginPath();
    g.moveTo(cx - half, top + h * 0.012);
    g.lineTo(cx - half * 1.06, top - h * 0.004);
    g.lineTo(cx - half * 1.02, top + h * 0.032);
    g.closePath(); g.fill();
    g.beginPath();
    g.moveTo(cx + half, top + h * 0.012);
    g.lineTo(cx + half * 1.06, top - h * 0.004);
    g.lineTo(cx + half * 1.02, top + h * 0.032);
    g.closePath(); g.fill();

    /* 둘째 들보(누키) */
    g.beginPath();
    g.moveTo(cx - span * 0.56, top + h * 0.052);
    g.lineTo(cx + span * 0.56, top + h * 0.052);
    g.lineTo(cx + span * 0.56, top + h * 0.064);
    g.lineTo(cx - span * 0.56, top + h * 0.064);
    g.closePath(); g.fill();

    /* 가운데 기둥 + 현판 */
    g.fillRect(cx - 1.4, top + h * 0.022, 2.8, h * 0.034);
    g.fillStyle = 'rgba(20,8,14,.92)';
    g.fillRect(cx - span * 0.055, top + h * 0.058, span * 0.11, h * 0.036);
    g.strokeStyle = 'rgba(255,150,100,.28)';
    g.lineWidth = 0.9;
    g.strokeRect(cx - span * 0.055, top + h * 0.058, span * 0.11, h * 0.036);
  }

  function drawDojo(g, w, h, hor) {
    var x0 = w * 0.615, x1 = w * 1.04;
    var eave = h * 0.455;              /* 처마선 */
    var ridge = h * 0.378;             /* 용마루 */
    var base = hor + h * 0.012;

    /* 지붕 — 왼쪽이 높고 오른쪽으로 흐르는 곡선 */
    g.fillStyle = '#100810';
    g.beginPath();
    g.moveTo(x0 - w * 0.045, eave);
    g.quadraticCurveTo(x0 + (x1 - x0) * 0.30, ridge - h * 0.012, x1, ridge + h * 0.030);
    g.lineTo(x1, eave + h * 0.020);
    g.quadraticCurveTo(x0 + (x1 - x0) * 0.45, ridge + h * 0.052, x0 - w * 0.045, eave + h * 0.026);
    g.closePath();
    g.fill();
    /* 용마루 하이라이트 */
    g.strokeStyle = 'rgba(255,168,110,.22)';
    g.lineWidth = 1.2;
    g.beginPath();
    g.moveTo(x0 - w * 0.040, eave + 1);
    g.quadraticCurveTo(x0 + (x1 - x0) * 0.32, ridge - h * 0.010, x1, ridge + h * 0.032);
    g.stroke();
    /* 기와 골 */
    g.strokeStyle = 'rgba(255,180,130,.07)';
    g.lineWidth = 0.8;
    for (var i = 0; i < 9; i++) {
      var u = i / 8;
      var tx = x0 - w * 0.03 + (x1 - x0 + w * 0.03) * u;
      g.beginPath();
      g.moveTo(tx, eave + h * 0.004);
      g.lineTo(tx + w * 0.012, ridge + h * 0.034 + (1 - u) * h * 0.006);
      g.stroke();
    }
    /* 처마 그림자 */
    g.fillStyle = 'rgba(8,4,8,.85)';
    g.fillRect(x0 - w * 0.02, eave + h * 0.018, x1 - x0 + w * 0.02, h * 0.020);

    /* 벽 */
    var wall = g.createLinearGradient(0, eave, 0, base);
    wall.addColorStop(0, '#1D0F18');
    wall.addColorStop(0.45, '#150A12');
    wall.addColorStop(1, '#0A0509');
    g.fillStyle = wall;
    g.fillRect(x0, eave + h * 0.036, x1 - x0, base - eave - h * 0.036);

    /* 쇼지 창 3개 — 따뜻한 불빛 */
    var winY = eave + h * 0.062, winH = h * 0.056;
    for (var k = 0; k < 3; k++) {
      var wx = x0 + w * 0.030 + k * w * 0.115;
      var ww = w * 0.090;
      var lg = g.createLinearGradient(0, winY, 0, winY + winH);
      lg.addColorStop(0, 'rgba(255,214,160,.78)');
      lg.addColorStop(0.6, 'rgba(255,176,120,.52)');
      lg.addColorStop(1, 'rgba(220,120,80,.22)');
      g.fillStyle = lg;
      g.fillRect(wx, winY, ww, winH);
      g.strokeStyle = 'rgba(52,22,18,.62)';
      g.lineWidth = 1;
      for (var m = 1; m < 2; m++) {
        g.beginPath(); g.moveTo(wx + (ww / 2) * m, winY); g.lineTo(wx + (ww / 2) * m, winY + winH); g.stroke();
      }
      g.beginPath(); g.moveTo(wx, winY + winH / 2); g.lineTo(wx + ww, winY + winH / 2); g.stroke();
      g.strokeRect(wx, winY, ww, winH);
      /* 창빛 번짐 */
      var gl = g.createRadialGradient(wx + ww / 2, winY + winH / 2, 1, wx + ww / 2, winY + winH / 2, w * 0.11);
      gl.addColorStop(0, 'rgba(255,196,130,.20)');
      gl.addColorStop(1, 'rgba(255,150,90,0)');
      g.fillStyle = gl;
      g.fillRect(wx - w * 0.09, winY - h * 0.07, ww + w * 0.18, winH + h * 0.14);
    }

    /* 기둥 */
    g.fillStyle = 'rgba(9,4,9,.9)';
    [x0, x0 + (x1 - x0) * 0.36, x0 + (x1 - x0) * 0.72].forEach(function (px) {
      g.fillRect(px - w * 0.006, eave + h * 0.030, w * 0.012, base - eave - h * 0.030);
    });

    /* 마루 — 처마 아래 어두운 띠 */
    g.fillStyle = 'rgba(14,7,12,.95)';
    g.fillRect(x0 - w * 0.01, base - h * 0.020, x1 - x0 + w * 0.01, h * 0.020);

    /* 노렌 — 출입구 천 */
    var nx = x0 + (x1 - x0) * 0.60, ny = eave + h * 0.034, nw = w * 0.085, nh = h * 0.052;
    g.fillStyle = 'rgba(22,16,34,.94)';
    g.fillRect(nx, ny, nw, nh);
    g.strokeStyle = 'rgba(240,232,220,.45)';
    g.lineWidth = 1.1;
    g.beginPath(); g.arc(nx + nw / 2, ny + nh * 0.42, nw * 0.14, 0, Math.PI * 2); g.stroke();
    g.strokeStyle = 'rgba(10,6,12,.6)';
    g.lineWidth = 0.9;
    g.beginPath(); g.moveTo(nx + nw / 3, ny); g.lineTo(nx + nw / 3, ny + nh); g.stroke();
    g.beginPath(); g.moveTo(nx + nw * 2 / 3, ny); g.lineTo(nx + nw * 2 / 3, ny + nh); g.stroke();

    /* 붉은 등롱 — 처마 끝 */
    var lx = x1 - w * 0.030, ly = eave + h * 0.058;
    g.strokeStyle = 'rgba(20,12,16,.9)';
    g.lineWidth = 0.9;
    g.beginPath(); g.moveTo(lx, eave + h * 0.026); g.lineTo(lx, ly - h * 0.012); g.stroke();
    var lgr = g.createRadialGradient(lx, ly, 1, lx, ly, w * 0.075);
    lgr.addColorStop(0, 'rgba(255,132,86,.42)');
    lgr.addColorStop(1, 'rgba(255,120,80,0)');
    g.fillStyle = lgr;
    g.beginPath(); g.arc(lx, ly, w * 0.075, 0, Math.PI * 2); g.fill();
    g.fillStyle = 'rgba(210,64,44,.92)';
    g.beginPath(); g.ellipse(lx, ly, w * 0.014, h * 0.016, 0, 0, Math.PI * 2); g.fill();
    g.strokeStyle = 'rgba(255,206,160,.55)';
    g.lineWidth = 0.8;
    g.beginPath(); g.ellipse(lx, ly, w * 0.014, h * 0.016, 0, 0, Math.PI * 2); g.stroke();
    g.beginPath(); g.moveTo(lx - w * 0.014, ly); g.lineTo(lx + w * 0.014, ly); g.stroke();

    /* 창빛이 바닥에 떨어지는 자리 */
    var spill = g.createLinearGradient(0, base, 0, base + h * 0.075);
    spill.addColorStop(0, 'rgba(255,178,116,.16)');
    spill.addColorStop(1, 'rgba(255,150,90,0)');
    g.fillStyle = spill;
    g.beginPath();
    g.moveTo(x0 + w * 0.03, base);
    g.lineTo(x0 + w * 0.36, base);
    g.lineTo(x0 + w * 0.40, base + h * 0.075);
    g.lineTo(x0 + w * 0.01, base + h * 0.075);
    g.closePath();
    g.fill();
  }

  function drawBamboo(g, w, h) {
    var spots = [
      [0.028, 1.00, 0.70], [0.068, 0.95, 0.86], [0.962, 0.97, 0.80]
    ];
    spots.forEach(function (sp, idx) {
      var x = w * sp[0], sc = sp[1], a = sp[2];
      var topY = h * (0.075 + (idx % 3) * 0.045);
      var baseY = h * 1.03;
      var lw = Math.max(2.2, w * 0.010 * sc);
      g.globalAlpha = a * 0.9;
      /* 줄기 */
      g.strokeStyle = '#0B060D';
      g.lineWidth = lw;
      g.lineCap = 'round';
      var bend = Math.sin(idx * 1.7) * w * 0.014;
      g.beginPath();
      g.moveTo(x, baseY);
      g.bezierCurveTo(x + bend, (topY + baseY) * 0.62, x + bend * 0.5, (topY + baseY) * 0.3, x + bend, topY);
      g.stroke();
      /* 마디 — 빛 받는 쪽만 */
      g.strokeStyle = 'rgba(255,160,110,.16)';
      g.lineWidth = 1.2;
      for (var y = baseY - h * 0.05; y > topY; y -= h * 0.085) {
        var bx = x + bend * ((baseY - y) / (baseY - topY));
        g.beginPath(); g.moveTo(bx - lw * 0.62, y); g.lineTo(bx + lw * 0.62, y - 0.6); g.stroke();
      }
      /* 잎 — 위쪽에 뭉치 3개 */
      g.fillStyle = '#0A050C';
      for (var l = 0; l < 4; l++) {
        var ly = topY + h * 0.042 * l + h * 0.03;
        var dir = (idx % 2 ? -1 : 1) * (l === 1 ? -1 : 1);
        var lx = x + bend + dir * w * 0.018;
        for (var n = 0; n < 4; n++) {
          g.save();
          g.translate(lx, ly);
          g.rotate(dir * (0.18 + n * 0.24));
          g.beginPath();
          g.ellipse(w * 0.040, 0, w * 0.040, h * 0.0085, 0, 0, Math.PI * 2);
          g.fill();
          g.restore();
        }
      }
      g.globalAlpha = 1;
    });
  }
  function drawLantern(g, w, h, x, y) {
    var s = Math.max(0.7, w / 380);
    g.save();
    g.translate(x, y);
    g.scale(s, s);
    g.fillStyle = '#100912';
    /* 받침 */
    g.fillRect(-13, -4, 26, 6);
    /* 기둥 */
    g.fillRect(-4.5, -26, 9, 22);
    /* 불을 담는 몸통 */
    g.beginPath(); g.moveTo(-11, -26); g.lineTo(11, -26); g.lineTo(8, -40); g.lineTo(-8, -40); g.closePath(); g.fill();
    /* 지붕 */
    g.beginPath(); g.moveTo(-16, -40); g.lineTo(16, -40); g.lineTo(9, -47); g.lineTo(-9, -47); g.closePath(); g.fill();
    g.fillRect(-1.5, -53, 3, 6);
    /* 불빛 */
    var gl = g.createRadialGradient(0, -33, 1, 0, -33, 26);
    gl.addColorStop(0, 'rgba(255,196,120,.55)');
    gl.addColorStop(0.5, 'rgba(255,150,90,.18)');
    gl.addColorStop(1, 'rgba(255,130,80,0)');
    g.fillStyle = gl;
    g.beginPath(); g.arc(0, -33, 26, 0, Math.PI * 2); g.fill();
    g.fillStyle = 'rgba(255,214,150,.85)';
    g.fillRect(-6, -37, 12, 9);
    g.restore();
  }

  /* ============================================================
     인물 — 잉크 실루엣 + 액센트 라이트
     로컬 좌표: 발이 (0,0), 키 100
     ============================================================ */
  var INK_A = '#241521', INK_B = '#3A2233', INK_C = '#4A2C3C';
  var SKIN = '#83503F', SKIN_D = '#503029', SKIN_L = '#B4745A';
  var SIL_FILL = 'rgba(9,5,11,.97)';

  function drawRonin(g, c, t) {
    var hex = c.hex || '#FFB347';
    var sil = !!c.sil;
    var active = c.cls === 'run' && !sil && S.prot === c.key;
    var alpha = c.a;
    if (alpha <= 0.02) return;

    var cx = c.x * S.W, cy = c.y * S.H;
    var scale = (S.H * 0.345 / 100) * c.depth * c.s;

    /* 발밑 그림자 */
    g.save();
    g.globalAlpha = alpha;
    g.translate(cx, cy);
    g.scale(scale, scale);
    var sh = g.createRadialGradient(0, 0, 1, 0, 0, 24);
    sh.addColorStop(0, 'rgba(0,0,0,.60)');
    sh.addColorStop(0.6, 'rgba(0,0,0,.22)');
    sh.addColorStop(1, 'rgba(0,0,0,0)');
    g.fillStyle = sh;
    g.beginPath(); g.ellipse(0, 0, 24, 7, 0, 0, Math.PI * 2); g.fill();
    g.restore();

    /* 각성 발밑 링 */
    if (active) {
      g.save();
      g.globalAlpha = alpha * 0.85;
      g.translate(cx, cy);
      g.scale(scale, scale);
      g.strokeStyle = 'rgba(' + hexRgb(hex) + ',.55)';
      g.lineWidth = 1.6;
      g.setLineDash([5, 5]);
      g.lineDashOffset = -t * 22;
      g.beginPath(); g.ellipse(0, 0, 22, 6.6, 0, 0, Math.PI * 2); g.stroke();
      g.setLineDash([]);
      g.restore();
    }

    g.save();
    g.globalAlpha = alpha;
    g.translate(cx, cy);
    g.scale(scale, scale);

    /* 숨쉬기 · 흔들림 */
    var breathe = Math.sin(t * 1.45 + c.phase) * 0.7;
    var sway = Math.sin(t * 0.85 + c.phase) * (sil ? 0.4 : 0.8);
    var lean = (active ? -1.8 : 0) + c.swing * 4;
    if (c.kneel > 0) {
      g.translate(0, c.kneel * 7);
      g.rotate(c.kneel * 0.13);
    }
    g.translate(sway, breathe + (c.bump ? -1.2 * c.bump : 0));
    g.rotate(((lean + (c.tilt || 0)) * Math.PI) / 180);

    function FILL(col) { return sil ? SIL_FILL : col; }
    function RIM(a) {
      if (sil) return null;
      g.strokeStyle = 'rgba(255,196,148,' + a.toFixed(2) + ')';
      g.lineWidth = 1.15;
      g.lineCap = 'round';
      return true;
    }

    /* ── 하카마(바지) ───────────────────────────────────────── */
    g.beginPath();
    g.moveTo(-9, -47);
    g.quadraticCurveTo(-12.4, -26, -15.4, -2.6);
    g.quadraticCurveTo(-8.4, 0.4, -3.2, -1.6);
    g.quadraticCurveTo(-1.1, -9.5, 0, -15.5);
    g.quadraticCurveTo(1.1, -9.5, 3.2, -1.6);
    g.quadraticCurveTo(8.4, 0.4, 15.4, -2.6);
    g.quadraticCurveTo(12.4, -26, 9, -47);
    g.closePath();
    var hak = g.createLinearGradient(-15, -46, 15, -2);
    hak.addColorStop(0, sil ? SIL_FILL : INK_C);
    hak.addColorStop(0.42, FILL(INK_B));
    hak.addColorStop(1, FILL('#06030A'));
    g.fillStyle = hak;
    g.fill();
    if (!sil) {
      g.strokeStyle = 'rgba(255,220,200,.07)';
      g.lineWidth = 0.8;
      [-6, 0, 6].forEach(function (px) {
        g.beginPath();
        g.moveTo(px * 0.55, -45);
        g.quadraticCurveTo(px * 1.15, -24, px * 1.5, -3.4);
        g.stroke();
      });
      /* 발 — 흙먼지에 가려진 검은 발 */
      g.fillStyle = '#080409';
      g.beginPath(); g.ellipse(-6.4, -1.4, 4.4, 1.8, -0.08, 0, Math.PI * 2); g.fill();
      g.beginPath(); g.ellipse(6.4, -1.4, 4.4, 1.8, 0.08, 0, Math.PI * 2); g.fill();
      /* 가운데 갈라짐 */
      g.strokeStyle = 'rgba(6,3,8,.85)';
      g.lineWidth = 1.2;
      g.beginPath(); g.moveTo(0, -45); g.lineTo(0, -16.4); g.stroke();
      /* 밑단 빛 */
      g.strokeStyle = 'rgba(255,196,150,.16)';
      g.lineWidth = 1;
      g.beginPath();
      g.moveTo(-15.4, -2.6); g.quadraticCurveTo(-8.4, 0.4, -3.2, -1.6);
      g.moveTo(3.2, -1.6); g.quadraticCurveTo(8.4, 0.4, 15.4, -2.6);
      g.stroke();
      /* 오른쪽(해) 쪽 하카마 림 — 아주 옅게 */
      if (RIM(0.13)) {
        g.beginPath();
        g.moveTo(9.3, -46);
        g.quadraticCurveTo(12.6, -26, 15.6, -3.2);
        g.stroke();
      }
    }

    /* ── 뒤 소매 ────────────────────────────────────────────── */
    g.beginPath();
    g.moveTo(-8.6, -85);
    g.quadraticCurveTo(-16.8, -79, -18.6, -60.5);
    g.quadraticCurveTo(-13.6, -57.2, -7.6, -61.4);
    g.quadraticCurveTo(-7.4, -72, -8.6, -85);
    g.closePath();
    g.fillStyle = FILL(INK_B);
    g.fill();

    /* ── 기모노 상의 ────────────────────────────────────────── */
    g.beginPath();
    g.moveTo(-9, -47);
    g.quadraticCurveTo(-10.6, -66, -10.8, -76);
    g.quadraticCurveTo(-9.6, -84.4, -5.4, -86.4);
    g.quadraticCurveTo(0, -88, 5.4, -86.4);
    g.quadraticCurveTo(9.6, -84.4, 10.8, -76);
    g.quadraticCurveTo(10.6, -66, 9, -47);
    g.closePath();
    var kim = g.createLinearGradient(-10, -86, 10, -47);
    kim.addColorStop(0, sil ? SIL_FILL : INK_B);
    kim.addColorStop(0.55, FILL(INK_A));
    kim.addColorStop(1, FILL('#07030A'));
    g.fillStyle = kim;
    g.fill();

    if (!sil) {
      /* 깃 — V자 */
      g.strokeStyle = 'rgba(246,235,220,.55)';
      g.lineWidth = 1.5;
      g.lineCap = 'round';
      g.beginPath();
      g.moveTo(-6.2, -85.6); g.lineTo(-0.8, -68.4);
      g.moveTo(6.2, -85.6); g.lineTo(-2.0, -66.6);
      g.stroke();
      g.strokeStyle = 'rgba(255,196,150,.18)';
      g.lineWidth = 0.8;
      g.beginPath(); g.moveTo(-6.6, -84.6); g.lineTo(-1.2, -67.6); g.stroke();
      /* 어깨 솔기 — 소매와 몸판 경계 */
      g.strokeStyle = 'rgba(6,3,8,.55)';
      g.lineWidth = 0.8;
      g.beginPath(); g.moveTo(-8.4, -84.2); g.quadraticCurveTo(-9.2, -78, -9.4, -72); g.stroke();
      g.beginPath(); g.moveTo(8.4, -84.2); g.quadraticCurveTo(9.2, -78, 9.4, -72); g.stroke();
      /* 옷자락 결 · 해 쪽 밝은 면 */
      g.strokeStyle = 'rgba(255,220,200,.05)';
      g.lineWidth = 0.7;
      g.beginPath(); g.moveTo(-8.6, -60); g.lineTo(-7.6, -49); g.stroke();
      g.beginPath(); g.moveTo(8.6, -60); g.lineTo(7.6, -49); g.stroke();
      g.fillStyle = 'rgba(255,180,140,.06)';
      g.beginPath();
      g.moveTo(10.6, -76);
      g.quadraticCurveTo(9.6, -63, 9, -47);
      g.lineTo(4, -47);
      g.quadraticCurveTo(6.4, -64, 6.6, -78);
      g.closePath();
      g.fill();
    }

    /* ── 오비(허리띠) ───────────────────────────────────────── */
    g.fillStyle = sil ? SIL_FILL : hex;
    g.globalAlpha = alpha * (sil ? 1 : 0.88);
    g.beginPath();
    g.moveTo(-9.8, -54.6); g.lineTo(9.8, -54.6); g.lineTo(9.2, -45.6); g.lineTo(-9.2, -45.6);
    g.closePath(); g.fill();
    g.globalAlpha = alpha;
    if (!sil) {
      /* 매듭 */
      g.fillStyle = hex;
      g.beginPath(); g.ellipse(-6.4, -50, 3.2, 2.2, 0.24, 0, Math.PI * 2); g.fill();
      g.strokeStyle = 'rgba(0,0,0,.35)'; g.lineWidth = 0.7;
      g.beginPath(); g.moveTo(-9, -49.6); g.lineTo(9, -49.6); g.stroke();
    }

    /* ── 앞 소매 (오른팔 쪽) ────────────────────────────────── */
    g.beginPath();
    g.moveTo(8.4, -85);
    g.quadraticCurveTo(15.2, -79, 16.2, -62.0);
    g.quadraticCurveTo(11.6, -59.2, 7.2, -63.0);
    g.quadraticCurveTo(7.4, -73, 8.4, -85);
    g.closePath();
    g.fillStyle = FILL(INK_B);
    g.fill();
    if (RIM(active ? 0.55 : 0.30)) {
      g.beginPath();
      g.moveTo(8.4, -85);
      g.quadraticCurveTo(15.2, -79, 16.2, -62.0);
      g.stroke();
    }

    /* ── 칼집 · 허리에 얹은 왼손 ──────────────────────────── */
    if (!sil) {
      /* 등 뒤로 비스듬히 뻗은 칼집 */
      g.save();
      g.rotate(-0.62);
      g.fillStyle = '#1A1018';
      g.beginPath();
      g.moveTo(-7, -50);
      g.lineTo(-30, -50.6);
      g.lineTo(-30, -47.4);
      g.lineTo(-7, -47.2);
      g.closePath();
      g.fill();
      g.strokeStyle = 'rgba(255,196,150,.20)';
      g.lineWidth = 0.7;
      g.beginPath(); g.moveTo(-8, -49.8); g.lineTo(-29, -50.2); g.stroke();
      g.restore();
    }
    g.fillStyle = FILL(SKIN_D);
    g.beginPath(); g.ellipse(-7.6, -52.0, 2.4, 2.0, 0.3, 0, Math.PI * 2); g.fill();
    if (!sil) {
      g.strokeStyle = 'rgba(255,206,170,.28)';
      g.lineWidth = 0.7;
      g.beginPath(); g.arc(-7.6, -52.0, 1.6, -0.6, 1.6); g.stroke();
    }

    /* ── 목 · 머리 ──────────────────────────────────────────── */
    g.fillStyle = FILL(SKIN_D);
    g.fillRect(-2.2, -95.0, 4.4, 7.4);

    /* 머리 실루엣(머리카락) — 얼굴보다 먼저 깔아 테두리를 만든다 */
    g.fillStyle = FILL('#0B050E');
    g.beginPath();
    g.moveTo(-7.6, -104.2);
    g.quadraticCurveTo(-9.2, -113.6, 0, -114.2);
    g.quadraticCurveTo(9.2, -113.6, 7.6, -104.2);
    g.quadraticCurveTo(8.2, -96.4, 5.6, -93.0);
    g.quadraticCurveTo(2.2, -90.8, -1.8, -91.6);
    g.quadraticCurveTo(-6.4, -93.0, -7.6, -98.4);
    g.closePath();
    g.fill();

    /* 얼굴 — 왼쪽 그늘 · 오른쪽(해) 빛 */
    g.beginPath();
    g.moveTo(-5.0, -102.4);
    g.quadraticCurveTo(-5.6, -96.6, -1.8, -93.2);
    g.quadraticCurveTo(1.6, -91.8, 4.2, -94.4);
    g.quadraticCurveTo(5.6, -97.2, 5.6, -102.4);
    g.quadraticCurveTo(0, -104.4, -5.0, -102.4);
    g.closePath();
    var face = g.createLinearGradient(-6, -104, 7, -92);
    face.addColorStop(0, FILL(SKIN_D));
    face.addColorStop(0.45, FILL(SKIN));
    face.addColorStop(1, FILL(SKIN_L));
    g.fillStyle = face;
    g.fill();

    /* 이마 그림자 — 앞머리가 드리운 자리 */
    if (!sil) {
      var sh2 = g.createLinearGradient(0, -104, 0, -98);
      sh2.addColorStop(0, 'rgba(20,8,12,.55)');
      sh2.addColorStop(1, 'rgba(20,8,12,0)');
      g.fillStyle = sh2;
      g.beginPath();
      g.moveTo(-5.0, -102.6);
      g.quadraticCurveTo(0, -104.6, 5.6, -102.6);
      g.lineTo(5.6, -99.4);
      g.quadraticCurveTo(0, -101.4, -5.0, -99.4);
      g.closePath();
      g.fill();
    }

    /* 앞머리 — 비스듬히 내려오는 한 줌 */
    g.fillStyle = FILL('#0B050E');
    g.beginPath();
    g.moveTo(-7.2, -104.4);
    g.quadraticCurveTo(-8.4, -112.6, 0, -113.2);
    g.quadraticCurveTo(8.4, -112.6, 7.4, -104.6);
    g.quadraticCurveTo(5.4, -107.6, 2.0, -108.4);
    g.quadraticCurveTo(-1.4, -105.6, -3.4, -101.8);
    g.quadraticCurveTo(-5.6, -102.6, -7.2, -104.4);
    g.closePath();
    g.fill();
    /* 옆머리 — 귀를 덮는 두 갈래 */
    g.beginPath();
    g.moveTo(-7.2, -103.4);
    g.quadraticCurveTo(-8.0, -97.4, -5.6, -93.6);
    g.lineTo(-3.4, -95.2);
    g.quadraticCurveTo(-5.4, -99.0, -4.6, -103.0);
    g.closePath(); g.fill();
    g.beginPath();
    g.moveTo(7.2, -103.4);
    g.quadraticCurveTo(8.0, -97.4, 5.6, -93.6);
    g.lineTo(3.4, -95.2);
    g.quadraticCurveTo(5.4, -99.0, 4.6, -103.0);
    g.closePath(); g.fill();

    /* 눈썹 · 눈 · 입 */
    if (!sil) {
      g.lineCap = 'round';
      g.strokeStyle = 'rgba(30,14,18,.65)';
      g.lineWidth = 0.8;
      g.beginPath(); g.moveTo(-4.6, -101.2); g.lineTo(-2.0, -101.1); g.stroke();
      g.beginPath(); g.moveTo(2.0, -101.1); g.lineTo(4.6, -101.2); g.stroke();

      /* 눈 — 위꼬리가 살짝 올라간 검객의 눈 */
      g.strokeStyle = 'rgba(18,7,11,.95)';
      g.lineWidth = 1.05;
      g.beginPath(); g.moveTo(-4.6, -99.1); g.lineTo(-2.0, -98.5); g.stroke();
      g.beginPath(); g.moveTo(2.0, -98.5); g.lineTo(4.6, -99.1); g.stroke();
      if (active) {
        g.fillStyle = 'rgba(' + hexRgb(hex) + ',.95)';
        g.beginPath(); g.arc(-3.1, -98.7, 0.85, 0, Math.PI * 2); g.fill();
        g.beginPath(); g.arc(3.1, -98.7, 0.85, 0, Math.PI * 2); g.fill();
      } else {
        g.fillStyle = 'rgba(255,255,255,.55)';
        g.beginPath(); g.arc(-3.3, -98.7, 0.42, 0, Math.PI * 2); g.fill();
        g.beginPath(); g.arc(3.3, -98.7, 0.42, 0, Math.PI * 2); g.fill();
      }
      /* 입 */
      g.strokeStyle = 'rgba(90,40,42,.75)';
      g.lineWidth = 0.9;
      g.beginPath(); g.moveTo(-1.4, -95.4); g.quadraticCurveTo(0, -94.8, 1.6, -95.4); g.stroke();
      /* 코 */
      g.strokeStyle = 'rgba(70,32,30,.55)';
      g.lineWidth = 0.8;
      g.beginPath(); g.moveTo(0.4, -97.8); g.lineTo(0.1, -96.4); g.stroke();
      /* 볼의 빛 */
      g.strokeStyle = 'rgba(255,206,170,.32)';
      g.lineWidth = 0.9;
      g.beginPath(); g.moveTo(4.2, -100.6); g.quadraticCurveTo(5.2, -97.4, 3.6, -95.4); g.stroke();
      /* 턱선 그림자 */
      g.strokeStyle = 'rgba(40,16,18,.35)';
      g.lineWidth = 0.8;
      g.beginPath(); g.moveTo(-3.6, -94.4); g.quadraticCurveTo(0, -92.2, 3.4, -94.2); g.stroke();
    }

    /* 상투 */
    g.fillStyle = FILL('#0B050E');
    g.beginPath(); g.ellipse(-1.4, -115.0, 3.0, 2.3, -0.28, 0, Math.PI * 2); g.fill();
    if (!sil) {
      g.strokeStyle = 'rgba(' + hexRgb(hex) + ',.8)';
      g.lineWidth = 0.9;
      g.beginPath(); g.moveTo(-3.8, -113.4); g.lineTo(1.4, -112.8); g.stroke();
      g.strokeStyle = 'rgba(255,206,170,.22)';
      g.lineWidth = 0.8;
      g.beginPath();
      g.moveTo(2.8, -113.2);
      g.quadraticCurveTo(7.0, -111.8, 6.8, -105.6);
      g.stroke();
    }
    /* 하치마키 — 이마 띠 + 휘날리는 끝 */
    if (!sil) {
      g.fillStyle = hex;
      g.globalAlpha = alpha * 0.82;
      g.beginPath();
      g.moveTo(-6.7, -106.2); g.lineTo(6.7, -106.2); g.lineTo(6.5, -103.4); g.lineTo(-6.5, -103.4);
      g.closePath(); g.fill();
      g.globalAlpha = alpha * 0.55;
      var flap = Math.sin(t * 2.6 + c.phase) * 2.6;
      g.beginPath();
      g.moveTo(-6.4, -105.6);
      g.quadraticCurveTo(-13.4, -104.4 + flap, -16.4, -98.4 + flap);
      g.lineTo(-13.6, -99.6 + flap);
      g.quadraticCurveTo(-11.4, -102.6 + flap * 0.4, -6.2, -103.6);
      g.closePath(); g.fill();
      g.globalAlpha = alpha;
    }

    /* ── 무기 든 팔 ─────────────────────────────────────────── */
    var swing = c.swing;
    g.save();
    g.translate(9.4, -84.4);
    g.rotate(-0.30 + swing * 1.35 + (active ? -0.10 : 0));
    /* 소매 끝(팔꿈치)에서 드러나는 팔뚝 */
    g.strokeStyle = FILL(SKIN_D);
    g.lineWidth = 4.2;
    g.lineCap = 'round';
    g.beginPath();
    g.moveTo(0.6, 0.6);
    g.quadraticCurveTo(4.4, 8.6, 6.0, 15.6);
    g.stroke();
    if (!sil) {
      g.strokeStyle = 'rgba(255,206,170,.22)';
      g.lineWidth = 1.1;
      g.beginPath(); g.moveTo(1.9, 2.2); g.quadraticCurveTo(5.4, 9.2, 6.6, 14.8); g.stroke();
      /* 손목 싸개 — 액센트 */
      g.strokeStyle = hex;
      g.globalAlpha = alpha * 0.8;
      g.lineWidth = 3.2;
      g.beginPath(); g.moveTo(4.9, 12.2); g.lineTo(6.2, 14.4); g.stroke();
      g.globalAlpha = alpha;
    }
    /* 손 */
    g.fillStyle = FILL(SKIN);
    g.beginPath(); g.arc(6.3, 16.6, 2.0, 0, Math.PI * 2); g.fill();
    g.translate(6.3, 16.6);
    drawWeapon(g, c, t, swing, hex, sil, alpha, active);
    g.restore();

    /* ── 역광 림 — 오른쪽(해 쪽) 실루엣에 빛을 세운다 ──────── */
    if (!sil) {
      var rA = active ? 0.34 : 0.13;
      g.save();
      g.strokeStyle = 'rgba(255,214,172,' + rA + ')';
      g.lineWidth = active ? 1.3 : 0.9;
      g.lineCap = 'round';
      if (active) { g.shadowColor = 'rgba(255,170,110,.35)'; g.shadowBlur = 2; }
      g.beginPath();
      g.moveTo(6.6, -104.2);
      g.quadraticCurveTo(7.0, -97.6, 5.0, -93.6);
      g.stroke();
      g.beginPath();
      g.moveTo(7.4, -86.4);
      g.quadraticCurveTo(15.2, -79, 16.2, -62.0);
      g.stroke();
      g.restore();
    }

    g.restore();

  }

  /* 이름 — 인물을 다 그린 뒤 한 번에 (뒷줄 이름이 앞줄에 가리지 않게) */
  function drawNames(g) {
    var fs = clamp(S.W / 42, 8, 10.5);
    g.font = '700 ' + fs.toFixed(1) + 'px Pretendard,-apple-system,sans-serif';
    g.textAlign = 'center';
    ORDER.forEach(function (k) {
      var c = S.cast[k];
      if (!c || c.sil || c.a <= 0.05) return;
      if (S.prot && S.prot === k) return;   /* 주인공은 명패가 알려 준다 */
      var cx = c.x * S.W, cy = c.y * S.H;
      g.globalAlpha = 0.62 * c.a;
      g.fillStyle = '#D9C9C4';
      g.fillText(c.name, cx, cy + fs + 3);
    });
    g.globalAlpha = 1;
    g.textAlign = 'start';
  }

  /* 무기 — 손 좌표(0,0)에서 그린다 */
  function drawWeapon(g, c, t, swing, hex, sil, alpha, active) {
    var kind = c.weapon;
    g.save();
    g.globalAlpha = alpha * (sil ? 0.5 : 1);

    function blade(len, wid, ang, glow) {
      g.save();
      g.rotate(ang);
      /* 손잡이(츠카) */
      g.fillStyle = sil ? SIL_FILL : '#241119';
      g.fillRect(-8.4, -1.5, 8.4, 3.0);
      if (!sil) {
        g.strokeStyle = 'rgba(255,230,210,.28)';
        g.lineWidth = 0.6;
        for (var k = 0; k < 3; k++) {
          g.beginPath(); g.moveTo(-7 + k * 2.4, -1.4); g.lineTo(-6.2 + k * 2.4, 1.4); g.stroke();
        }
      }
      /* 코등(츠바) */
      g.fillStyle = sil ? SIL_FILL : '#3A2230';
      g.globalAlpha = alpha * (sil ? 0.5 : 0.95);
      g.beginPath(); g.ellipse(0.4, 0, 1.4, 3.2, 0, 0, Math.PI * 2); g.fill();
      if (!sil) { g.strokeStyle = 'rgba(' + hexRgb(hex) + ',.7)'; g.lineWidth = 0.7; g.stroke(); }
      g.globalAlpha = alpha * (sil ? 0.5 : 1);

      /* 날 — 살짝 휘고 끝이 뾰족하다 */
      var lg = g.createLinearGradient(0, 0, len, 0);
      lg.addColorStop(0, 'rgba(226,238,250,.95)');
      lg.addColorStop(0.35, 'rgba(255,255,255,.92)');
      lg.addColorStop(0.85, 'rgba(206,224,240,.70)');
      lg.addColorStop(1, 'rgba(255,255,255,.28)');
      g.beginPath();
      g.moveTo(2, -wid * 0.5);
      g.quadraticCurveTo(len * 0.55, -wid * 0.72, len, -0.4);
      g.quadraticCurveTo(len * 0.55, wid * 0.44, 2, wid * 0.5);
      g.closePath();
      g.fillStyle = sil ? SIL_FILL : lg;
      g.fill();
      if (!sil) {
        /* 날의 심 — 하이라이트 한 줄 */
        g.strokeStyle = 'rgba(255,255,255,.9)';
        g.lineWidth = 0.7;
        g.beginPath();
        g.moveTo(3, 0.2);
        g.quadraticCurveTo(len * 0.6, -wid * 0.1, len * 0.96, -0.4);
        g.stroke();
        if (glow && active) {
          g.save();
          g.shadowColor = 'rgba(' + hexRgb(hex) + ',.9)';
          g.shadowBlur = 7;
          g.strokeStyle = 'rgba(255,255,255,.95)';
          g.lineWidth = 1.1;
          g.beginPath();
          g.moveTo(4, 0.2);
          g.quadraticCurveTo(len * 0.6, -wid * 0.18, len * 0.98, -0.4);
          g.stroke();
          g.shadowBlur = 0;
          g.restore();
        }
      }
      g.restore();
    }

    if (kind === 'twin') {                     /* 코덱스 — 쌍검 */
      blade(30, 3.0, -0.55 + swing * 1.9, true);
      blade(26, 2.6, 0.86 - swing * 0.5, false);
    } else if (kind === 'odachi') {            /* 클로드 — 대검 */
      g.rotate(0.12);
      blade(46, 4.0, -0.26 + swing * 1.7, true);
    } else if (kind === 'fan') {               /* 제미나이 — 부채검 */
      g.save();
      g.rotate(-0.50 + swing * 1.25);
      var R = 24;
      var fg = g.createLinearGradient(0, 0, R, -R * 0.6);
      fg.addColorStop(0, 'rgba(167,139,250,.88)');
      fg.addColorStop(0.5, 'rgba(126,182,255,.70)');
      fg.addColorStop(1, 'rgba(255,214,150,.55)');
      g.beginPath();
      g.moveTo(0, 0);
      g.arc(0, 0, R, -1.12, -0.14);
      g.closePath();
      g.fillStyle = sil ? SIL_FILL : fg;
      g.fill();
      if (!sil) {
        g.strokeStyle = 'rgba(255,255,255,.45)';
        g.lineWidth = 0.7;
        for (var i = 0; i <= 5; i++) {
          var a = -1.12 + (0.98 / 5) * i;
          g.beginPath(); g.moveTo(0, 0); g.lineTo(Math.cos(a) * R, Math.sin(a) * R); g.stroke();
        }
        g.strokeStyle = 'rgba(255,255,255,.80)';
        g.lineWidth = 1.3;
        g.beginPath(); g.arc(0, 0, R, -1.12, -0.14); g.stroke();
        /* 부채 끝 칼날 */
        g.strokeStyle = 'rgba(235,246,255,.92)';
        g.lineWidth = 1.5;
        g.beginPath();
        g.moveTo(Math.cos(-1.10) * R, Math.sin(-1.10) * R);
        g.lineTo(Math.cos(-1.10) * (R + 11), Math.sin(-1.10) * (R + 11));
        g.stroke();
      }
      g.restore();
    } else if (kind === 'sickle') {            /* 그록 — 사슬낫 */
      g.rotate(-0.30 + swing * 1.5);
      g.strokeStyle = sil ? SIL_FILL : '#241119';
      g.lineWidth = 2.8;
      g.beginPath(); g.moveTo(0, 0); g.lineTo(-1.2, 20); g.stroke();
      g.strokeStyle = sil ? SIL_FILL : 'rgba(232,244,255,.94)';
      g.lineWidth = 2.2;
      g.beginPath();
      g.moveTo(0, 0);
      g.quadraticCurveTo(12.6, -3.4, 15.4, -12.6);
      g.stroke();
      if (!sil) {
        g.strokeStyle = 'rgba(200,220,240,.42)';
        g.lineWidth = 1;
        g.beginPath();
        g.moveTo(-1.2, 20);
        g.quadraticCurveTo(-9 + Math.sin(t * 1.5) * 3, 32, -5 + Math.sin(t * 1.5 + 1) * 4, 45);
        g.stroke();
      }
    } else if (kind === 'brush') {             /* 뭉치 — 붓 대장 */
      g.rotate(-0.16 - swing * 0.6);
      g.strokeStyle = sil ? SIL_FILL : '#2A1620';
      g.lineWidth = 2.4;
      g.beginPath(); g.moveTo(0, 4); g.lineTo(2.4, -44); g.stroke();
      if (!sil) {
        g.strokeStyle = 'rgba(255,220,190,.25)';
        g.lineWidth = 0.7;
        g.beginPath(); g.moveTo(1.2, 2); g.lineTo(3.4, -42); g.stroke();
      }
      var bg2 = g.createLinearGradient(0, -44, 0, -60);
      bg2.addColorStop(0, 'rgba(255,196,107,.95)');
      bg2.addColorStop(1, 'rgba(255,120,70,.25)');
      g.fillStyle = sil ? SIL_FILL : bg2;
      g.beginPath();
      g.moveTo(-3.4, -44); g.quadraticCurveTo(0, -60, 3.6, -44); g.closePath(); g.fill();
      if (active && !sil) {
        g.globalAlpha = alpha * (0.35 + Math.sin(t * 2.4) * 0.12);
        var hg = g.createRadialGradient(1, -52, 1, 1, -52, 15);
        hg.addColorStop(0, 'rgba(255,214,150,.75)');
        hg.addColorStop(1, 'rgba(255,180,120,0)');
        g.fillStyle = hg;
        g.beginPath(); g.arc(1, -52, 15, 0, Math.PI * 2); g.fill();
        g.globalAlpha = alpha;
      }
    } else if (kind === 'mallet') {            /* 뮤즈 — 떡메 + 방패 */
      /* 방패 */
      g.beginPath(); g.arc(-14, 6, 9.6, 0, Math.PI * 2);
      var sg = g.createRadialGradient(-16.6, 3, 1, -14, 6, 9.6);
      sg.addColorStop(0, 'rgba(206,220,255,.42)');
      sg.addColorStop(1, 'rgba(52,62,110,.62)');
      g.fillStyle = sil ? SIL_FILL : sg;
      g.fill();
      if (!sil) {
        g.strokeStyle = hex; g.lineWidth = 1.2; g.globalAlpha = alpha * 0.85; g.stroke();
        g.globalAlpha = alpha * 0.5;
        g.beginPath(); g.arc(-14, 6, 4.4, 0, Math.PI * 2); g.stroke();
        g.globalAlpha = alpha;
      }
      /* 떡메 */
      g.rotate(-0.85 + swing * 1.9);
      g.strokeStyle = sil ? SIL_FILL : '#2A1620';
      g.lineWidth = 2.6;
      g.beginPath(); g.moveTo(0, 0); g.lineTo(0, -21); g.stroke();
      g.fillStyle = sil ? SIL_FILL : '#3A2028';
      g.fillRect(-6, -30, 12, 9.6);
      if (!sil) {
        g.strokeStyle = hex; g.globalAlpha = alpha * 0.8; g.lineWidth = 0.9;
        g.strokeRect(-6, -30, 12, 9.6);
        g.globalAlpha = alpha;
      }
    } else {
      blade(24, 2.6, -0.5, false);
    }
    g.restore();
  }
  function drawSpotlight(g, x, y, s, strength) {
    /* 부드러운 빛 — 가장자리·이음선이 남지 않게 방사형 두 겹으로만 그린다 */
    var r1 = Math.max(60, 150 * s) * strength;
    var gr = g.createRadialGradient(x, -y * 0.10, 4, x, -y * 0.10, y * 1.35);
    gr.addColorStop(0, 'rgba(255,236,204,' + (0.16 * strength).toFixed(3) + ')');
    gr.addColorStop(0.28, 'rgba(255,214,168,' + (0.10 * strength).toFixed(3) + ')');
    gr.addColorStop(0.62, 'rgba(255,190,140,' + (0.045 * strength).toFixed(3) + ')');
    gr.addColorStop(1, 'rgba(255,170,120,0)');
    g.save();
    g.fillStyle = gr;
    g.beginPath();
    g.ellipse(x, y * 0.62, r1 * 0.95, y * 0.72, 0, 0, Math.PI * 2);
    g.fill();
    /* 인물 뒤 코어 글로우 */
    var g2 = g.createRadialGradient(x, y - Math.max(40, y * 0.42), 2, x, y - Math.max(40, y * 0.42), r1 * 0.72);
    g2.addColorStop(0, 'rgba(255,226,186,' + (0.13 * strength).toFixed(3) + ')');
    g2.addColorStop(0.6, 'rgba(255,196,150,' + (0.05 * strength).toFixed(3) + ')');
    g2.addColorStop(1, 'rgba(255,180,130,0)');
    g.fillStyle = g2;
    g.beginPath(); g.arc(x, y - Math.max(40, y * 0.42), r1 * 0.72, 0, Math.PI * 2); g.fill();
    g.restore();
  }

  function drawSpeedLines(g, x, y, t, strength) {
    /* 인물 몸을 가로지르지 않게 — 바깥 고리에서만 뻗는다 */
    g.save();
    g.globalCompositeOperation = 'lighter';
    var n = 16;
    for (var i = 0; i < n; i++) {
      var r1 = Math.abs(Math.sin(i * 91.7 + Math.floor(t * 5) * 0.7));
      var ang = (i / n) * Math.PI * 2 + r1 * 0.18;
      var near = S.H * (0.19 + r1 * 0.05);
      var far = near + S.H * (0.06 + r1 * 0.07);
      var x1 = x + Math.cos(ang) * near * 1.25, y1 = y + Math.sin(ang) * near * 0.95;
      var x2 = x + Math.cos(ang) * far * 1.25, y2 = y + Math.sin(ang) * far * 0.95;
      var a = 0.045 + r1 * 0.075;
      g.strokeStyle = 'rgba(255,248,236,' + (a * strength).toFixed(3) + ')';
      g.lineWidth = 1.2 + r1 * 1.3;
      g.beginPath(); g.moveTo(x1, y1); g.lineTo(x2, y2); g.stroke();
    }
    g.restore();
  }

  function drawSlashArc(g, ev) {
    var p = ev.age / ev.life;
    if (p >= 1) return;
    var fade = 1 - p;
    var x1 = ev.x1, y1 = ev.y1, x2 = ev.x2, y2 = ev.y2;
    var bow = 0.34 + ev.heavy * 0.08;
    var mx = (x1 + x2) / 2 + (y2 - y1) * bow;
    var my = (y1 + y2) / 2 - (x2 - x1) * bow;
    var head = Math.min(1, 0.25 + p * 2.2);
    var seg = 14;
    g.save();
    g.globalCompositeOperation = 'lighter';
    g.lineCap = 'round';
    /* 궤적을 잘게 나눠 머리에서 꼬리로 갈수록 얇고 옅게 */
    for (var i = 1; i <= seg; i++) {
      var t0 = (i - 1) / seg * head, t1 = i / seg * head;
      var ax = qp(x1, mx, x2, t0), ay = qp(y1, my, y2, t0);
      var bx = qp(x1, mx, x2, t1), by = qp(y1, my, y2, t1);
      var u = i / seg;
      var wid = (1.1 + ev.heavy * 1.4) * (1 - u * 0.55) * (1 + Math.sin(u * Math.PI) * 0.9);
      g.strokeStyle = 'rgba(255,255,255,' + ((0.22 + 0.72 * u) * fade).toFixed(3) + ')';
      g.lineWidth = wid;
      g.beginPath(); g.moveTo(ax, ay); g.lineTo(bx, by); g.stroke();
      g.strokeStyle = 'rgba(' + ev.rgb + ',' + ((0.10 + 0.30 * u) * fade).toFixed(3) + ')';
      g.lineWidth = wid * 2.4;
      g.beginPath(); g.moveTo(ax, ay); g.lineTo(bx, by); g.stroke();
    }
    /* 칼끝의 빛 */
    var hxp = qp(x1, mx, x2, head), hyp = qp(y1, my, y2, head);
    var tip = g.createRadialGradient(hxp, hyp, 0, hxp, hyp, 16 + ev.heavy * 12);
    tip.addColorStop(0, 'rgba(255,255,255,' + (0.85 * fade).toFixed(3) + ')');
    tip.addColorStop(1, 'rgba(255,255,255,0)');
    g.fillStyle = tip;
    g.beginPath(); g.arc(hxp, hyp, 16 + ev.heavy * 12, 0, Math.PI * 2); g.fill();
    g.restore();
  }

  function qp(a, b, c, t) {
    var u = 1 - t;
    return u * u * a + 2 * u * t * b + t * t * c;
  }

  function spawnSlash(key, heavy) {
    var c = S.cast[key];
    if (!c) return;
    var hips = { x: c.x * S.W + 10 * c.depth, y: c.y * S.H - S.H * 0.30 * c.depth * c.s * 0.55 };
    var tx = S.W * (0.5 + (c.x < 0.5 ? 0.14 : -0.14));
    var ty = S.H * 0.27;
    var rgb = hexRgb(c.hex);
    S.slashes.push({ x1: hips.x, y1: hips.y, x2: tx, y2: ty, age: 0, life: heavy ? 0.62 : 0.46, heavy: heavy ? 1 : 0, rgb: rgb });
    c.swing = 1;
  }

  function spawnSparks(x, y, n, rgb) {
    for (var i = 0; i < n; i++) {
      var a = rand(0, Math.PI * 2), sp = rand(40, 170);
      S.sparks.push({ x: x, y: y, vx: Math.cos(a) * sp, vy: Math.sin(a) * sp - 30, life: rand(0.3, 0.75), age: 0, rgb: rgb });
    }
  }

  function hexRgb(hex) {
    var h = String(hex || '#FFB347').replace('#', '');
    if (h.length === 3) h = h[0] + h[0] + h[1] + h[1] + h[2] + h[2];
    var n = parseInt(h, 16);
    if (isNaN(n)) return '255,179,71';
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255].join(',');
  }

  function initParticles() {
    S.petals = [];
    for (var i = 0; i < 26; i++) {
      S.petals.push({
        x: Math.random(), y: Math.random() * 1.1,
        vx: rand(0.010, 0.032), vy: rand(0.020, 0.050),
        s: rand(0.7, 1.5), r: rand(0, 6.28), vr: rand(-1.8, 1.8), a: rand(0.35, 0.8)
      });
    }
    S.embers = [];
    for (var j = 0; j < 9; j++) {
      S.embers.push({ x: rand(0.04, 0.22), y: rand(0.55, 0.95), vy: rand(0.012, 0.030), s: rand(0.6, 1.6), a: rand(0.2, 0.6), ph: rand(0, 6.28) });
    }
    /* 빛줄기 속 먼지 — 주인공 스포트라이트 안에서만 보인다 */
    S.motes = [];
    for (var m = 0; m < 18; m++) {
      S.motes.push({ x: rand(0.30, 0.62), y: rand(0.10, 0.92), vy: rand(-0.020, -0.006), vx: rand(-0.006, 0.006), s: rand(0.5, 1.5), a: rand(0.12, 0.42), ph: rand(0, 6.28) });
    }
  }

  function stepParticles(dt) {
    var wind = 0.6 + Math.sin(S.t * 0.4) * 0.4;
    S.petals.forEach(function (p) {
      p.x += p.vx * wind * dt * 2.2;
      p.y += p.vy * dt * 2.2;
      p.r += p.vr * dt;
      if (p.y > 1.08) { p.y = -0.06; p.x = Math.random(); }
      if (p.x > 1.08) p.x = -0.05;
    });
    S.embers.forEach(function (e) {
      e.y -= e.vy * dt * 2.0;
      e.x += Math.sin(S.t * 0.9 + e.ph) * 0.0006;
      if (e.y < 0.45) { e.y = rand(0.86, 1.0); e.x = rand(0.04, 0.24); }
    });
    S.motes.forEach(function (m) {
      m.y += m.vy * dt * 2.0;
      m.x += (m.vx + Math.sin(S.t * 0.6 + m.ph) * 0.004) * dt * 2.0;
      if (m.y < 0.04) { m.y = rand(0.86, 0.98); m.x = rand(0.30, 0.62); }
    });
    for (var i = S.slashes.length - 1; i >= 0; i--) {
      S.slashes[i].age += dt;
      if (S.slashes[i].age > S.slashes[i].life) S.slashes.splice(i, 1);
    }
    for (var j = S.sparks.length - 1; j >= 0; j--) {
      var s = S.sparks[j];
      s.age += dt;
      s.x += s.vx * dt; s.y += s.vy * dt;
      s.vy += 260 * dt;
      if (s.age > s.life) S.sparks.splice(j, 1);
    }
    for (var k = S.bubbles.length - 1; k >= 0; k--) {
      S.bubbles[k].age += dt;
      if (S.bubbles[k].age > S.bubbles[k].life) S.bubbles.splice(k, 1);
    }
  }

  function drawPetals(g, front) {
    S.petals.forEach(function (p, i) {
      if ((i % 2 === 0) !== front) return;
      var x = p.x * S.W, y = p.y * S.H;
      var sz = p.s * Math.max(2.4, S.W * 0.011);
      g.save();
      g.translate(x, y);
      g.rotate(p.r);
      g.globalAlpha = p.a * (front ? 0.9 : 0.55);
      g.fillStyle = front ? 'rgba(255,164,196,.96)' : 'rgba(255,132,170,.66)';
      g.beginPath();
      g.ellipse(0, 0, sz, sz * 0.52, 0, 0, Math.PI * 2);
      g.fill();
      g.globalAlpha = p.a * 0.5;
      g.fillStyle = 'rgba(255,240,246,.9)';
      g.beginPath(); g.ellipse(-sz * 0.25, -sz * 0.1, sz * 0.35, sz * 0.2, 0, 0, Math.PI * 2); g.fill();
      g.restore();
    });
  }

  function drawEmbers(g) {
    g.save();
    g.globalCompositeOperation = 'lighter';
    S.embers.forEach(function (e) {
      var x = e.x * S.W + Math.sin(S.t * 1.4 + e.ph) * 4;
      var y = e.y * S.H;
      var r = e.s * (1.2 + Math.sin(S.t * 3 + e.ph) * 0.3);
      var gr = g.createRadialGradient(x, y, 0, x, y, r * 6);
      gr.addColorStop(0, 'rgba(255,196,120,' + (e.a * 0.85).toFixed(3) + ')');
      gr.addColorStop(1, 'rgba(255,120,70,0)');
      g.fillStyle = gr;
      g.beginPath(); g.arc(x, y, r * 6, 0, Math.PI * 2); g.fill();
    });
    g.restore();
  }

  function drawMotes(g, cx) {
    if (!S.motes.length) return;
    g.save();
    g.globalCompositeOperation = 'lighter';
    S.motes.forEach(function (m) {
      var x = m.x * S.W, y = m.y * S.H;
      var r = m.s * 1.5;
      var tw = 0.55 + Math.sin(S.t * 1.8 + m.ph) * 0.45;
      g.fillStyle = 'rgba(255,226,186,' + (m.a * tw).toFixed(3) + ')';
      g.beginPath(); g.arc(x, y, r, 0, Math.PI * 2); g.fill();
    });
    g.restore();
  }

  function drawWind(g) {
    g.save();
    g.globalCompositeOperation = 'lighter';
    for (var i = 0; i < 4; i++) {
      var u = ((S.t * (0.06 + i * 0.012) + i * 0.37) % 1);
      var y = S.H * (0.30 + i * 0.14);
      var x = -S.W * 0.2 + u * S.W * 1.5;
      g.strokeStyle = 'rgba(255,232,210,' + (0.045 - i * 0.007).toFixed(3) + ')';
      g.lineWidth = 0.9 + (3 - i) * 0.35;
      g.beginPath();
      g.moveTo(x, y);
      g.quadraticCurveTo(x + S.W * 0.16, y - S.H * 0.022, x + S.W * 0.34, y + S.H * 0.004);
      g.stroke();
    }
    g.restore();
  }

  function drawPool(g, x, y, s, accent) {
    g.save();
    g.globalCompositeOperation = 'lighter';
    var r = S.H * 0.20 * s;
    var gr = g.createRadialGradient(x, y, 1, x, y, r);
    gr.addColorStop(0, 'rgba(' + accent + ',.22)');
    gr.addColorStop(0.5, 'rgba(' + accent + ',.07)');
    gr.addColorStop(1, 'rgba(' + accent + ',0)');
    g.fillStyle = gr;
    g.beginPath(); g.ellipse(x, y, r, r * 0.32, 0, 0, Math.PI * 2); g.fill();
    g.restore();
  }

  function drawMist(g) {
    g.save();
    for (var i = 0; i < 3; i++) {
      var y = S.H * (0.60 + i * 0.07);
      var off = Math.sin(S.t * 0.18 + i * 1.7) * S.W * 0.06;
      var gw = g.createRadialGradient(S.W * 0.5 + off, y, 4, S.W * 0.5 + off, y, S.W * 0.62);
      gw.addColorStop(0, 'rgba(255,170,140,' + (0.055 - i * 0.012).toFixed(3) + ')');
      gw.addColorStop(1, 'rgba(255,150,120,0)');
      g.fillStyle = gw;
      g.beginPath();
      g.ellipse(S.W * 0.5 + off, y, S.W * 0.7, S.H * 0.045, 0, 0, Math.PI * 2);
      g.fill();
    }
    g.restore();
  }

  /* 말풍선 — 검기 자국처럼 비스듬한 꼬리. 서로 겹치지 않게 아래로 밀어 쌓는다. */
  function drawForeground(g) {
    g.save();
    g.fillStyle = 'rgba(6,3,8,.92)';
    var baseY = S.H + 2;
    for (var i = 0; i < 11; i++) {
      var u = i / 10;
      var x = -S.W * 0.04 + u * S.W * 1.08 + Math.sin(i * 3.1) * S.W * 0.02;
      var hh = S.H * (0.045 + Math.abs(Math.sin(i * 1.7)) * 0.055);
      var w = S.W * 0.012 + Math.abs(Math.cos(i * 2.3)) * S.W * 0.008;
      g.beginPath();
      g.moveTo(x - w, baseY);
      g.quadraticCurveTo(x - w * 0.4, baseY - hh * 0.7, x + Math.sin(S.t * 0.8 + i) * S.W * 0.012, baseY - hh);
      g.quadraticCurveTo(x + w * 0.5, baseY - hh * 0.55, x + w, baseY);
      g.closePath();
      g.fill();
    }
    g.restore();
  }

  function drawBubbles(g) {
    if (!S.bubbles.length) return;
    var placed = [];
    var fs = clamp(S.W * 0.029, 10, 12.5);
    var maxW = Math.min(S.W * 0.62, 210);
    S.bubbles.forEach(function (b) {
      var c = S.cast[b.key];
      if (!c) return;
      var p = b.age / b.life;
      var inA = p < 0.10 ? p / 0.10 : p > 0.84 ? (1 - p) / 0.16 : 1;
      g.font = '600 ' + fs.toFixed(1) + 'px Pretendard,-apple-system,sans-serif';
      var lines = wrap(g, b.text, maxW - 18, 3);
      var lh = fs * 1.36;
      var bw = 0;
      lines.forEach(function (l) { bw = Math.max(bw, g.measureText(l).width); });
      bw = Math.min(maxW, bw + 18);
      var bh = lines.length * lh + 11;
      var hx = c.x * S.W;
      var hy = c.y * S.H - S.H * 0.345 * c.depth * c.s - 14;
      var bx = clamp(hx - bw / 2, 6, S.W - bw - 6);
      var by = clamp(hy - bh, S.H * 0.235, S.H - bh - 48);
      /* 겹침 회피 — 이미 놓인 말풍선과 부딪히면 아래로 */
      for (var guard = 0; guard < 4; guard++) {
        var hit = null;
        for (var q = 0; q < placed.length; q++) {
          var r = placed[q];
          if (bx < r.x + r.w + 4 && bx + bw + 4 > r.x && by < r.y + r.h + 4 && by + bh + 4 > r.y) { hit = r; break; }
        }
        if (!hit) break;
        by = Math.min(S.H - bh - 48, hit.y + hit.h + 7);
      }
      placed.push({ x: bx, y: by, w: bw, h: bh });

      g.save();
      g.globalAlpha = inA * 0.96;
      g.beginPath();
      g.moveTo(bx + 3, by);
      g.lineTo(bx + bw - 1, by + 1.5);
      g.lineTo(bx + bw, by + bh - 2);
      g.lineTo(bx + 2, by + bh);
      g.closePath();
      g.fillStyle = 'rgba(12,6,12,.90)';
      g.fill();
      g.strokeStyle = 'rgba(' + hexRgb(c.hex) + ',.72)';
      g.lineWidth = 1;
      g.stroke();
      /* 꼬리 */
      var tx = clamp(hx, bx + 10, bx + bw - 10);
      g.beginPath();
      g.moveTo(tx - 5, by + bh - 1);
      g.lineTo(hx, Math.min(hy + 4, by + bh + 18));
      g.lineTo(tx + 6, by + bh - 1);
      g.closePath();
      g.fillStyle = 'rgba(12,6,12,.90)';
      g.fill();
      g.globalAlpha = inA;
      g.fillStyle = '#F6EFE6';
      lines.forEach(function (l, i) {
        g.fillText(l, bx + 9, by + 10 + fs * 0.84 + i * lh);
      });
      g.restore();
    });
  }

  function wrap(g, text, maxW, maxLines) {
    var s = String(text || '').replace(/\s+/g, ' ').trim();
    if (!s) return [''];
    var out = [], line = '';
    for (var i = 0; i < s.length; i++) {
      var ch = s[i];
      if (g.measureText(line + ch).width > maxW && line) {
        out.push(line);
        line = '';
        if (out.length === maxLines) break;
      }
      line += ch;
    }
    if (out.length < maxLines && line) out.push(line);
    if (out.length === maxLines) {
      var last = out[maxLines - 1];
      if (i < s.length && last.length > 1) out[maxLines - 1] = last.slice(0, -1) + '…';
    }
    return out;
  }

  /* ============================================================
     상태 반영 — 자리·표정·검격 이벤트
     ============================================================ */
  function syncTargets(views, st) {
    var prot = '';
    var best = -1;
    (views || []).forEach(function (v) {
      if (!v || v.cls !== 'run') return;
      var e = Number(v.seconds) || 0;
      if (e >= best) { best = e; prot = v.key; }
    });
    S.prot = prot;

    var sideIdx = 0;
    ORDER.forEach(function (k) {
      var c = S.cast[k];
      var v = viewOf(views, k);
      if (v) {
        c.hex = v.hex || c.hex;
        c.name = v.name || c.name;
        c.en = v.en || c.en;
        c.role = v.role || c.role;
        c.model = v.model || '';
        c.cls = v.cls || 'idle';
        c.now = v.now || '';
      }
      c.secs = elapsedOf(v, st && st.pollAt);
      c.chars = charsOf(st && st.live, k);

      if (prot && k === prot) {
        c.tx = 0.455; c.ty = 0.905; c.ts = 1.42; c.td = 1.0; c.ta = 1; c.sil = false;
      } else if (prot) {
        var slot = SIDE[Math.min(sideIdx, SIDE.length - 1)];
        sideIdx++;
        c.tx = slot[0]; c.ty = slot[1]; c.ts = 1.06; c.td = 0.72; c.ta = 0.55; c.sil = true;
      } else {
        var pl = CAST[k].place;
        c.tx = pl[0]; c.ty = pl[1]; c.ts = 1; c.td = CAST[k].depth; c.ta = c.cls === 'off' ? 0.55 : 1; c.sil = false;
      }
    });
  }

  function reactToViews(views) {
    (views || []).forEach(function (v) {
      if (!v || !v.key || !S.cast[v.key]) return;
      var prev = S.lastCls[v.key] || '';
      var cls = v.cls || 'idle';
      if (prev !== cls) {
        if (cls === 'done' && prev === 'run') {
          var c = S.cast[v.key];
          c.sheathe = 1;
          c.bump = 1;
          spawnSparks(c.x * S.W, c.y * S.H - S.H * 0.16, 16, '255,200,120');
          S.flash = Math.max(S.flash, 0.45);
        } else if (cls === 'block' && (prev === 'run' || prev === 'done')) {
          S.cast[v.key].kneel = 1;
        } else if (cls === 'run' && prev !== 'run') {
          S.cast[v.key].bump = 1;
        }
        S.lastCls[v.key] = cls;
      }
    });
  }

  function reactToTimeline(timeline, booted) {
    if (!timeline || !timeline.length) return;
    var fresh = [];
    timeline.forEach(function (it) {
      if (!it) return;
      var key = String(it.clock || '') + '|' + String(it.agent || '') + '|' + String(it.text || '');
      if (S.seen[key]) return;
      S.seen[key] = 1;
      if (Object.keys(S.seen).length > 60) {
        /* 오래된 키 정리 */
        var keys = Object.keys(S.seen);
        for (var i = 0; i < 20; i++) delete S.seen[keys[i]];
      }
      var k = keyOfName(it.agent);
      if (k) fresh.push({ key: k, text: String(it.text || ''), t: Date.now() });
    });
    if (!booted) return;                 /* 첫 로드에서는 지난 기록을 휘두르지 않는다 */
    var n = Math.min(fresh.length, 3);
    for (var i = 0; i < n; i++) {
      var ev = fresh[i];
      var heavy = i === n - 1 && n > 1;
      spawnSlash(ev.key, heavy);
      S.bubbles.push({ key: ev.key, text: clip(ev.text, 60), age: 0, life: 3.2 });
      if (S.bubbles.length > 3) S.bubbles.shift();
      /* 연달아 들어온 서로 다른 사람 = 패링 */
      if (i > 0 && fresh[i - 1].key !== ev.key) {
        var a = S.cast[fresh[i - 1].key], b = S.cast[ev.key];
        if (a && b) {
          var mx = ((a.x + b.x) / 2) * S.W, my = ((a.y + b.y) / 2) * S.H - S.H * 0.19;
          spawnSparks(mx, my, 20, '255,226,170');
          S.slashes.push({
            x1: a.x * S.W, y1: a.y * S.H - S.H * 0.17,
            x2: b.x * S.W, y2: b.y * S.H - S.H * 0.17,
            age: 0, life: 0.34, heavy: 2, rgb: '255,236,190'
          });
          S.flash = Math.max(S.flash, 0.30);
        }
      }
    }
  }

  function paintPlate(views, st) {
    var plate = $('kenPlate'), name = $('kenPlateName'), meta = $('kenPlateMeta'), role = $('kenPlateRole');
    if (!plate) return;
    var prot = S.prot;
    if (!prot) {
      plate.hidden = true;
      return;
    }
    var v = viewOf(views, prot);
    if (!v) { plate.hidden = true; return; }
    plate.hidden = false;
    plate.style.setProperty('--c', v.hex || '#FFB347');
    if (name) name.textContent = v.name || '';
    if (role) role.textContent = (v.role || '') + (v.model ? ' · ' + v.model : '');
    if (meta) {
      var bits = [];
      var secs = Math.round(elapsedOf(v, st && st.pollAt));
      if (secs > 0) bits.push('경과 ' + dur(secs));
      var ch = charsOf(st && st.live, prot);
      if (ch > 0) bits.push('누적 ' + fmt(ch) + '자');
      bits.push('지금 일하는 한 명');
      meta.textContent = bits.join(' · ');
    }
  }

  function paintTitle(st) {
    var box = $('kenTitle'), kEl = $('kenTitleK'), tEl = $('kenTitleT');
    if (!box) return;
    var job = st && st.job;
    if (!job || !job.topic) {
      box.classList.remove('on');
      S.titleKey = '';
      return;
    }
    var key = (job.kind || '') + '|' + job.topic + '|' + (job.running ? 'r' : 'd');
    if (key !== S.titleKey) {
      S.titleKey = key;
      if (kEl) kEl.textContent = (job.kind || '작업') + (job.running ? ' · 진행 중' : ' · 마지막 장면');
      if (tEl) tEl.textContent = clip(job.topic, 42);
      box.classList.remove('on');
      void box.offsetWidth;
      box.classList.add('on');
    }
  }

  /* ============================================================
     메인 루프
     ============================================================ */
  function resize() {
    var cv = $('kenCanvas');
    if (!cv) return;
    var host = cv.parentElement;
    var r = (host || cv).getBoundingClientRect();
    var w = Math.max(1, Math.round(r.width || 1));
    var h = Math.max(1, Math.round(r.height || 1));
    var dpr = Math.min(2, root.devicePixelRatio || 1);
    S.W = w; S.H = h; S.dpr = dpr;
    cv.width = Math.round(w * dpr);
    cv.height = Math.round(h * dpr);
    cv.style.width = w + 'px';
    cv.style.height = h + 'px';
    S.ctx = cv.getContext('2d');
    if (S.ctx) S.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    S.bg = paintBg(w, h);
    S.bgW = w; S.bgH = h;
  }

  function draw(dt) {
    var g = S.ctx;
    if (!g) return;
    var st = liveState();
    var views = (st && st.views) || null;
    var W = S.W, H = S.H;

    syncTargets(views, st);
    reactToViews(views);
    reactToTimeline(st && st.live && st.live.timeline, S.booted);
    S.booted = true;
    paintPlate(views, st);
    paintTitle(st);

    /* 보간 */
    var lam = 2.6;
    ORDER.forEach(function (k) {
      var c = S.cast[k];
      c.x = damp(c.x, c.tx, lam + 1.4, dt);
      c.y = damp(c.y, c.ty, lam + 1.4, dt);
      c.s = damp(c.s, c.ts, lam, dt);
      c.depth = damp(c.depth, c.td, lam, dt);
      c.a = damp(c.a, c.ta, lam, dt);
      c.swing = Math.max(0, c.swing - dt * 2.4);
      c.sheathe = Math.max(0, c.sheathe - dt * 1.4);
      c.kneel = Math.max(0, c.kneel - dt * 0.5);
      c.bump = Math.max(0, c.bump - dt * 1.6);
    });
    stepParticles(dt);

    /* 무대 */
    g.clearRect(0, 0, W, H);
    if (S.bg) g.drawImage(S.bg, 0, 0, W, H);
    else { g.fillStyle = '#0A0611'; g.fillRect(0, 0, W, H); }

    drawEmbers(g);
    drawMist(g);
    drawWind(g);
    drawPetals(g, false);

    /* 주인공 무대 연출 */
    if (S.prot) {
      drawPool(g, S.cast[S.prot].x * W, S.cast[S.prot].y * H - 2, S.cast[S.prot].s, hexRgb(S.cast[S.prot].hex));
      drawMotes(g);
      var p = S.cast[S.prot];
      drawSpotlight(g, p.x * W, p.y * H, S.H * 0.30 * p.depth * p.s / 100, 1, p.hex);
      drawSpeedLines(g, p.x * W, p.y * H - S.H * 0.18, S.t, 1);
    }

    /* 인물 (뒤 → 앞) */
    var sorted = ORDER.map(function (k) { return S.cast[k]; })
      .sort(function (a, b) { return a.y - b.y; });
    sorted.forEach(function (c) { drawRonin(g, c, S.t, c.depth); });

    drawNames(g);

    /* 검기·불티 */
    S.slashes.forEach(function (ev) { drawSlashArc(g, ev); });
    g.save();
    g.globalCompositeOperation = 'lighter';
    S.sparks.forEach(function (s) {
      var a = 1 - s.age / s.life;
      g.fillStyle = 'rgba(' + s.rgb + ',' + (a * 0.9).toFixed(3) + ')';
      g.beginPath(); g.arc(s.x, s.y, 1.6 * a + 0.4, 0, Math.PI * 2); g.fill();
    });
    g.restore();

    drawPetals(g, true);

    /* 말풍선 */
    /* 앞쪽 풀잎 실루엣 — 화면 맨 앞을 어둡게 눌러 깊이를 만든다 */
    drawForeground(g);
    drawBubbles(g);

    /* 화면 플래시(피니시) */
    if (S.flash > 0.01) {
      g.save();
      g.globalCompositeOperation = 'lighter';
      g.fillStyle = 'rgba(255,236,206,' + (S.flash * 0.22).toFixed(3) + ')';
      g.fillRect(0, 0, W, H);
      g.restore();
      S.flash = Math.max(0, S.flash - dt * 2.2);
    }

    /* 닫기 버튼은 없다 — HUD·탭이 그대로 정보를 보여 준다 */
    S.t += dt;
  }

  function loop(ts) {
    if (!S.active) return;
    S.raf = root.requestAnimationFrame(loop);
    if (doc.hidden) return;
    var body = doc.body;
    if (body && body.getAttribute('data-tab') !== 'ops') return;
    var now = ts || 0;
    var dt = Math.min(0.06, (now - S.last) / 1000 || 0.033);
    S.last = now;
    S.acc += dt;
    if (S.acc < 1 / FPS) return;
    dt = S.acc; S.acc = 0;
    try { draw(dt); } catch (e) {
      /* 한 프레임 실패가 테마 전체를 죽이지 않게 — 무대를 끄고 조용히 남긴다 */
      S.err = String((e && e.message) || e);
      stop();
    }
  }

  function start() {
    if (S.active) return;
    var cv = $('kenCanvas');
    if (!cv) return;
    S.active = true;
    if (root.KEN) root.KEN.active = true;
    resize();
    initParticles();
    if (S.cvObs) { try { S.cvObs.disconnect(); } catch (e) {} }
    if (root.ResizeObserver) {
      try {
        S.cvObs = new root.ResizeObserver(function () { resize(); });
        S.cvObs.observe(cv.parentElement || cv);
      } catch (e) {}
    }
    root.addEventListener('resize', onWinResize);
    S.last = 0; S.acc = 0;
    S.raf = root.requestAnimationFrame(loop);
    /* 첫 프레임은 즉시 (테마를 고른 순간 빈 화면이 보이지 않게) */
    try { draw(0.016); } catch (e) { S.err = String((e && e.message) || e); }
    setHint(true);
  }

  function stop() {
    if (!S.active) return;
    S.active = false;
    if (root.KEN) root.KEN.active = false;
    if (S.raf) { try { root.cancelAnimationFrame(S.raf); } catch (e) {} S.raf = 0; }
    if (S.cvObs) { try { S.cvObs.disconnect(); } catch (e) {} S.cvObs = null; }
    root.removeEventListener('resize', onWinResize);
    setHint(false);
  }

  function onWinResize() { resize(); }

  function setHint(on) {
    var hint = $('holoHint');
    if (!hint) return;
    if (on) {
      if (!hint.getAttribute('data-ken-saved')) hint.setAttribute('data-ken-saved', hint.textContent || '');
      hint.textContent = '캐릭터 탭 → 실제 기록';
    } else {
      var saved = hint.getAttribute('data-ken-saved');
      if (saved) { hint.textContent = saved; hint.removeAttribute('data-ken-saved'); }
    }
  }

  /* ============================================================
     입력 — 탭한 캐릭터를 v5 카드로 넘긴다
     ============================================================ */
  function hit(clientX, clientY) {
    var cv = $('kenCanvas');
    if (!cv) return '';
    var r = cv.getBoundingClientRect();
    var x = clientX - r.left, y = clientY - r.top;
    var best = '', bd = 1e9;
    ORDER.forEach(function (k) {
      var c = S.cast[k];
      var cx = c.x * S.W, cy = c.y * S.H;
      var hgt = S.H * 0.30 * c.depth * c.s;
      var dx = Math.abs(x - cx) / (hgt * 0.34);
      var dy = (y - (cy - hgt * 0.5)) / (hgt * 0.62);
      var d = dx * dx + dy * dy;
      if (d < 1 && d < bd) { bd = d; best = k; }
    });
    return best;
  }

  function bindCanvas(cv) {
    function pickAtEvent(e) {
      var t0 = e.changedTouches && e.changedTouches[0];
      var px = t0 ? t0.clientX : e.clientX;
      var py = t0 ? t0.clientY : e.clientY;
      var k = hit(px, py);
      if (k && root.HOLO && root.HOLO.select) {
        if (root.HOLO.select.length !== undefined) root.HOLO.select(k);
      }
    }
    cv.addEventListener('touchstart', function (e) {
      e.stopPropagation();
      S.touch = { x: e.touches[0].clientX, y: e.touches[0].clientY, t: Date.now(), moved: 0 };
    }, { passive: true });
    cv.addEventListener('touchmove', function (e) {
      e.stopPropagation();
      if (!S.touch) return;
      S.touch.moved += Math.abs(e.touches[0].clientX - S.touch.x) + Math.abs(e.touches[0].clientY - S.touch.y);
      S.touch.x = e.touches[0].clientX; S.touch.y = e.touches[0].clientY;
    }, { passive: true });
    cv.addEventListener('touchend', function (e) {
      e.stopPropagation();
      if (S.touch && S.touch.moved < 14 && Date.now() - S.touch.t < 420) pickAtEvent(e);
      S.touch = null;
    }, { passive: true });
    cv.addEventListener('mousedown', function (e) { e.stopPropagation(); });
    cv.addEventListener('mouseup', function (e) {
      e.stopPropagation();
      if (e.button === 0) pickAtEvent(e);
    });
    cv.addEventListener('wheel', function (e) { e.stopPropagation(); }, { passive: true });
  }

  /* ============================================================
     테마 훅
     ============================================================ */
  function onTheme(id) {
    if (id === THEME) start();
    else stop();
  }

  function boot() {
    S.cast = makeCast();
    S.reduced = !!(root.matchMedia && root.matchMedia('(prefers-reduced-motion: reduce)').matches);
    var cv = $('kenCanvas');
    if (cv) bindCanvas(cv);
    var th = doc.documentElement.getAttribute('data-theme');
    if (th === THEME) start();
  }

  root.KEN = {
    build: 'ken-2026-12-13a',
    theme: THEME,
    active: false,
    onTheme: onTheme,
    start: start,
    stop: stop,
    resize: resize,
    debug: function () {
      return {
        active: S.active, w: S.W, h: S.H, dpr: S.dpr, prot: S.prot,
        err: S.err || '', slashes: S.slashes.length, bubbles: S.bubbles.length,
        cast: ORDER.map(function (k) {
          var c = S.cast[k];
          return { key: k, x: +c.x.toFixed(3), y: +c.y.toFixed(3), s: +c.s.toFixed(2), a: +c.a.toFixed(2), cls: c.cls };
        })
      };
    }
  };

  if (doc.readyState === 'loading') doc.addEventListener('DOMContentLoaded', boot);
  else boot();
})(typeof window !== 'undefined' ? window : globalThis);
