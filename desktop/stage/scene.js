/* ============================================================================
   scene.js — 무대 연출(카메라·조명·파티클·빛줄)
   상태 판단은 stage.js 의 deriveAct 하나가 하고, 여기서는 그 결과를 화면 연출로만 옮긴다.
   · 파티클은 Canvas 한 장(#fx-canvas), DPR ≤ 1.5, 총 ≤ 40
   · lite 모드·축소 모션에서는 캔버스를 끄고 정보(문자·버튼)는 그대로 둔다
   ========================================================================== */
(function (root) {
  'use strict';

  const MAX_PARTICLES = 40;
  const ACT_PARTICLES = { idle: 12, exec: 24, council: 34, finale: 40, blocked: 0 };
  const AGENT_COLORS = {
    codex: '#2dd4a7', claude: '#fb923c', mungchi: '#38bdf8', gemini: '#7c9dff', grok: '#c084fc'
  };

  const state = {
    canvas: null, ctx: null, w: 0, h: 0, dpr: 1,
    particles: [], act: 'idle', mode: 'normal', reduced: false,
    raf: 0, lastTs: 0, burst: 0
  };

  function reducedMotion() {
    return state.reduced || (root.matchMedia && root.matchMedia('(prefers-reduced-motion: reduce)').matches);
  }

  function setupCanvas() {
    const canvas = root.document && root.document.getElementById('fx-canvas');
    if (!canvas) return null;
    state.canvas = canvas;
    state.ctx = canvas.getContext && canvas.getContext('2d');
    resize();
    return canvas;
  }

  function resize() {
    const canvas = state.canvas;
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect ? canvas.getBoundingClientRect() : { width: 1280, height: 660 };
    state.dpr = Math.min(1.5, root.devicePixelRatio || 1);
    state.w = Math.max(1, rect.width);
    state.h = Math.max(1, rect.height);
    canvas.width = Math.round(state.w * state.dpr);
    canvas.height = Math.round(state.h * state.dpr);
    if (state.ctx) state.ctx.setTransform(state.dpr, 0, 0, state.dpr, 0, 0);
  }

  function spawn(count, kind) {
    const palette = Object.values(AGENT_COLORS);
    const particles = [];
    for (let i = 0; i < count; i += 1) {
      const fromBottom = kind === 'finale';
      particles.push({
        x: Math.random() * state.w,
        y: fromBottom ? state.h * (0.5 + Math.random() * 0.2) : Math.random() * state.h,
        vx: (Math.random() - 0.5) * (kind === 'exec' ? 26 : 12),
        vy: fromBottom ? -(60 + Math.random() * 120) : -(6 + Math.random() * 14),
        r: kind === 'exec' ? 1.4 + Math.random() * 1.6 : 1 + Math.random() * 1.6,
        color: palette[i % palette.length],
        life: fromBottom ? 1.2 + Math.random() * 1.2 : 0,
        maxLife: fromBottom ? 2.4 : 0,
        twinkle: Math.random() * Math.PI * 2
      });
    }
    return particles;
  }

  function draw(ts) {
    const ctx = state.ctx;
    if (!ctx || !state.canvas) return;
    const dt = Math.min(0.05, (ts - (state.lastTs || ts)) / 1000);
    state.lastTs = ts;
    ctx.clearRect(0, 0, state.w, state.h);
    if (state.mode === 'lite' || reducedMotion() || state.act === 'blocked') {
      state.raf = root.requestAnimationFrame(draw);
      return;
    }
    const alphaBase = state.act === 'idle' ? 0.35 : 0.75;
    for (const p of state.particles) {
      p.x += p.vx * dt;
      p.y += p.vy * dt;
      p.twinkle += dt * 2.2;
      if (p.maxLife) p.life += dt;
      if (p.y < -12 || p.life > p.maxLife) {
        p.y = state.act === 'finale' ? state.h * 0.7 : state.h + 8;
        p.x = Math.random() * state.w;
        p.life = 0;
      }
      const fade = p.maxLife ? Math.max(0, 1 - p.life / p.maxLife) : 1;
      const alpha = alphaBase * fade * (0.55 + 0.45 * Math.sin(p.twinkle));
      ctx.globalAlpha = Math.max(0, Math.min(1, alpha));
      ctx.fillStyle = p.color;
      ctx.beginPath();
      ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.globalAlpha = 1;
    state.raf = root.requestAnimationFrame(draw);
  }

  function start() {
    if (state.raf || !state.canvas) return;
    state.lastTs = 0;
    state.raf = root.requestAnimationFrame(draw);
  }

  function stop() {
    if (state.raf && root.cancelAnimationFrame) root.cancelAnimationFrame(state.raf);
    state.raf = 0;
  }

  function setAct(act) {
    if (state.act === act) return;
    state.act = act;
    state.particles = spawn(ACT_PARTICLES[act] || 0, act);
    if (act === 'finale') state.burst = 1;
    if (state.mode !== 'lite' && !reducedMotion()) start();
  }

  function setPerfMode(mode) {
    state.mode = mode === 'lite' ? 'lite' : 'normal';
    if (state.mode === 'lite') {
      stop();
      if (state.ctx) state.ctx.clearRect(0, 0, state.w, state.h);
    } else if (!reducedMotion()) {
      start();
    }
  }

  function setLightLines(speakingKey) {
    const doc = root.document;
    if (!doc) return;
    const lines = doc.querySelectorAll('#light-lines .light-line');
    for (let i = 0; i < lines.length; i += 1) {
      lines[i].setAttribute('data-active', lines[i].getAttribute('data-agent') === speakingKey ? '1' : '0');
    }
  }

  function init() {
    setupCanvas();
    if (root.addEventListener) {
      root.addEventListener('resize', resize, { passive: true });
      const mq = root.matchMedia && root.matchMedia('(prefers-reduced-motion: reduce)');
      if (mq && mq.addEventListener) {
        mq.addEventListener('change', (event) => {
          state.reduced = event.matches;
          if (state.reduced) { stop(); if (state.ctx) state.ctx.clearRect(0, 0, state.w, state.h); }
          else if (state.mode !== 'lite') start();
        });
      }
    }
    state.particles = spawn(ACT_PARTICLES.idle, 'idle');
    start();
  }

  root.StageScene = {
    init, setAct, setPerfMode, setLightLines, resize, stop, start,
    get act() { return state.act; },
    get mode() { return state.mode; },
    _state: state
  };
})(typeof window !== 'undefined' ? window : globalThis);
