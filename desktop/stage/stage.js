(function () {
  'use strict';

  const MAX_PARTICLES = 40;
  const FPS_THRESHOLD = 45;
  const FPS_HOLD_MS = 2000;
  const POLL_ACTIVE_MS = 2000;
  const POLL_IDLE_MS = 20000;

  const CAST = [
    { id: 'codex',   label: '코덱스',   color: '#2dd4a7' },
    { id: 'claude',  label: '클로드',   color: '#fb923c' },
    { id: 'mungchi', label: '뭉치',     color: '#38bdf8' },
    { id: 'gemini',  label: '제미나이', color: '#7c9dff' },
    { id: 'grok',    label: '그록',     color: '#c084fc' }
  ];

  const CFG = Object.assign({
    apiBase: '',
    endpoint: '/api/live',
    jobId: null,
    clientHeader: 'mungchi-office',   // 서버 LOCAL_CLIENT_VALUE 와 같아야 한다
    token: (window.OFFICE_CONFIG && window.OFFICE_CONFIG.token) || ''
  }, window.STAGE_CONFIG || {});

  /* ---- 대본(그록 cast.json)에서 상태별 한 마디를 고른다 ---- */
  function castLine(script, state, agentId) {
    if (!script || !script.lines) return '';
    const table = script.lines[state];
    if (!table) return '';
    const lines = table[agentId];
    if (!lines || !lines.length) return '';
    return lines[Math.floor(Math.random() * lines.length)];
  }

  /* ---- 멱등 큐 원장 (중복 재생 방지) ---- */
  class CueLedger {
    constructor(limit = 256) { this.limit = limit; this.set = new Set(); }
    claim(key) {
      if (!key || this.set.has(key)) return false;
      this.set.add(key);
      if (this.set.size > this.limit) {
        const oldest = this.set.values().next().value;
        this.set.delete(oldest);
      }
      return true;
    }
  }

  /* ---- 백엔드 스냅숏 정규화 (/api/live & /jobs/<id> 양쪽 호환) ---- */
  function normalizeSnapshot(raw) {
    if (!raw || typeof raw !== 'object') return null;
    const job = raw.job || raw;
    const jobId = job.job_id || (raw.studio && raw.studio.job_id) || null;
    if (!jobId) {
      return { jobId: null, rev: 0, phase: 'idle', outcome: null, topic: '', agents: [] };
    }

    let phase = job.phase;
    if (!phase) {
      if (job.status === 'running' || (raw.studio && raw.studio.on_air)) phase = 'running';
      else if (job.status === 'queued') phase = 'queued';
      else if (job.status === 'done' || job.status === 'canceled') phase = 'finished';
      else phase = 'idle';
    }

    const rawAgents = job.agents;
    const agents = Array.isArray(rawAgents)
      ? rawAgents.map(a => ({
          id: a.id,
          status: mapAgentStatus(a.status),
          reason: a.reason || '',
          bubble: a.bubble || ''
        }))
      : Object.keys(rawAgents || {}).map(id => {
          const info = rawAgents[id] || {};
          const liveAgent = (raw.agents && raw.agents[id]) || {};
          return {
            id,
            status: mapAgentStatus(info.status),
            reason: info.error || '',
            bubble: liveAgent.bubble || ''
          };
        });

    let outcome = (job.outcome === undefined) ? null : job.outcome;
    if (phase === 'finished' && !outcome) {
      if (job.canceled || job.status === 'canceled') outcome = 'canceled';
      else {
        const okCount = agents.filter(a => a.status === 'ok').length;
        const errCount = agents.filter(a => a.status === 'error').length;
        if (okCount > 0 && errCount === 0) outcome = 'success';
        else if (okCount > 0) outcome = 'partial';
        else outcome = 'failed';
      }
    }

    return {
      jobId,
      rev: Number(job.rev || 0),
      phase,
      outcome,
      topic: String(job.topic || ''),
      agents
    };
  }

  function mapAgentStatus(status) {
    if (status === 'running') return 'running';
    if (status === 'ok' || status === 'done') return 'ok';
    if (status === 'canceled') return 'canceled';
    if (status === 'error' || status === 'timeout' || status === 'blocked') return 'error';
    return 'pending';
  }

  /* ---- 0KB 절차적 차임 (그록 JSON 큐로 대체 가능) ---- */
  function playChimeCue(ctx) {
    if (ctx.castScript && typeof ctx.onCue === 'function') {
      ctx.onCue('summon_chime');
      return;
    }
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtx) return;
    try {
      const ac = ctx.audio || (ctx.audio = new AudioCtx());
      if (ac.state === 'suspended') return; // 사용자 제스처 전 무음 통과
      const now = ac.currentTime;
      [523.25, 659.25].forEach((freq, idx) => {
        const osc = ac.createOscillator();
        const gain = ac.createGain();
        osc.type = 'sine';
        osc.frequency.setValueAtTime(freq, now + idx * 0.11);
        gain.gain.setValueAtTime(0.001, now + idx * 0.11);
        gain.gain.exponentialRampToValueAtTime(0.06, now + idx * 0.11 + 0.02);
        gain.gain.exponentialRampToValueAtTime(0.0001, now + idx * 0.11 + 0.34);
        osc.connect(gain).connect(ac.destination);
        osc.start(now + idx * 0.11);
        osc.stop(now + idx * 0.11 + 0.36);
      });
    } catch (_) {}
  }

  /* ---- DOM 생성: 5인 계층 SVG ---- */
  function buildActors(container) {
    const map = new Map();
    const frag = document.createDocumentFragment();
    for (const c of CAST) {
      const wrap = document.createElement('div');
      wrap.className = 'actor';
      wrap.dataset.agent = c.id;
      wrap.dataset.state = 'pending';
      wrap.innerHTML = `
        <div class="actor-bubble" data-show="0"></div>
        <svg class="actor-svg" viewBox="0 0 140 170" aria-hidden="true" focusable="false">
          <g class="actor-torso">
            <circle class="rim-halo" cx="70" cy="68" r="42"></circle>
            <rect class="sil-body" x="38" y="96" width="64" height="54" rx="22"></rect>
            <circle class="sil-body" cx="70" cy="64" r="30"></circle>
            <g class="eyes">
              <ellipse class="eye-l" cx="59" cy="62" rx="4.5" ry="5.5" fill="#e5eef8"></ellipse>
              <ellipse class="eye-r" cx="81" cy="62" rx="4.5" ry="5.5" fill="#e5eef8"></ellipse>
              <g class="pupils">
                <circle cx="59" cy="62" r="2.2" fill="#0b111b"></circle>
                <circle cx="81" cy="62" r="2.2" fill="#0b111b"></circle>
              </g>
            </g>
            <rect class="arm-l sil-body" x="28" y="106" width="14" height="34" rx="7"></rect>
            <rect class="arm-r sil-body" x="98" y="106" width="14" height="34" rx="7"></rect>
          </g>
        </svg>
        <span class="actor-name">${c.label}</span>
      `;
      frag.appendChild(wrap);
      map.set(c.id, wrap);
    }
    container.appendChild(frag);
    return map;
  }

  /* ---- WAAPI: ① 소집 막 ---- */
  function playSummonAct(root, ctx) {
    const anims = [];
    const cam = root.querySelector('#stage-camera');
    const cool = root.querySelector('.temp-cool');
    const warm = root.querySelector('.temp-warm');
    const glow = root.querySelector('.onair-glow');
    const sign = root.querySelector('#onair-sign');
    sign.dataset.live = '1';
    root.querySelector('#onair-label').textContent = 'ON AIR';
    root.querySelector('#onair-sub').textContent = '회의 소집 완료';
    playChimeCue(ctx);

    if (ctx.reducedMotion) {
      cam.style.transform = 'translate3d(0, 0, 0) scale(1)';
      cool.style.opacity = '0';
      warm.style.opacity = '1';
      glow.style.opacity = '1';
      return anims;
    }

    anims.push(
      glow.animate(
        [
          { opacity: 0, transform: 'scale(0.88)' },
          { opacity: 1, transform: 'scale(1.04)', offset: 0.65 },
          { opacity: 0.9, transform: 'scale(1)' }
        ],
        { duration: 260, easing: 'cubic-bezier(0.22, 1, 0.36, 1)', fill: 'forwards' }
      ),
      cool.animate([{ opacity: 1 }, { opacity: 0 }], {
        duration: 900, delay: 80, easing: 'cubic-bezier(0.4, 0, 0.2, 1)', fill: 'forwards'
      }),
      warm.animate([{ opacity: 0 }, { opacity: 1 }], {
        duration: 900, delay: 80, easing: 'cubic-bezier(0.4, 0, 0.2, 1)', fill: 'forwards'
      }),
      cam.animate(
        [
          { transform: 'translate3d(0, 0, 0) scale(1)' },
          { transform: 'translate3d(0, -18px, 0) scale(1.15)' }
        ],
        { duration: 900, delay: 120, easing: 'cubic-bezier(0.22, 1, 0.36, 1)', fill: 'forwards' }
      )
    );
    ctx.trackAnimations(anims);
    return anims;
  }

  /* ---- WAAPI: ② 발언 막 최소판 + 도착 순간 컷 ---- */
  function playSpeakFocus(actorEl, agentState, bps) {
    actorEl.dataset.state = agentState;
    if (bps && bps > 0) {
      const dur = Math.max(180, Math.min(700, Math.round(2000 / bps)));
      actorEl.style.setProperty('--type-dur', `${dur}ms`);
    }
  }

  function playArriveCut(actorEl, line, ctx) {
    const bubble = actorEl.querySelector('.actor-bubble');
    if (line) {
      bubble.textContent = line.slice(0, 48);
      bubble.dataset.show = '1';
    }
    if (ctx.reducedMotion) return [];
    const anims = [
      actorEl.animate(
        [
          { transform: 'translate3d(-50%, -50%, 0) scale(1)' },
          { transform: 'translate3d(-50%, -50%, 0) scale(1.06)' },
          { transform: 'translate3d(-50%, -50%, 0) scale(1)' }
        ],
        { duration: 220, easing: 'cubic-bezier(0.2, 1.3, 0.4, 1)' }
      ),
      bubble.animate(
        [
          { opacity: 0, transform: 'translate3d(-50%, 8px, 0) scale(0.9)' },
          { opacity: 1, transform: 'translate3d(-50%, 0, 0) scale(1)' }
        ],
        { duration: 200, easing: 'cubic-bezier(0.22, 1, 0.36, 1)', fill: 'forwards' }
      )
    ];
    ctx.trackAnimations(anims);
    return anims;
  }

  /* ---- WAAPI: ③ 피날레 막 (와이드 복귀 + 콘페티≤40 + 회의록 플라이) ---- */
  async function playFinaleAct(root, outcome, ctx) {
    const cam = root.querySelector('#stage-camera');
    const warm = root.querySelector('.temp-warm');
    const glow = root.querySelector('.onair-glow');
    const sign = root.querySelector('#onair-sign');
    sign.dataset.live = '0';
    root.querySelector('#onair-label').textContent = 'OFF AIR';
    root.querySelector('#onair-sub').textContent =
      outcome === 'canceled' ? '중단됨' : outcome === 'failed' ? '오류 종료' : '회의 완료';

    const card = root.querySelector('#minutes-card');
    const dock = root.querySelector('#archive-dock');
    const countEl = root.querySelector('#archive-count');

    if (ctx.reducedMotion) {
      cam.style.transform = 'translate3d(0, 0, 0) scale(1)';
      glow.style.opacity = '0';
      countEl.textContent = String(Number(countEl.textContent || 0) + 1);
      return;
    }

    const anims = [
      cam.animate(
        [
          { transform: 'translate3d(0, -18px, 0) scale(1.15)' },
          { transform: 'translate3d(0, 0, 0) scale(1)' }
        ],
        { duration: 850, easing: 'cubic-bezier(0.22, 1, 0.36, 1)', fill: 'forwards' }
      ),
      warm.animate([{ opacity: 1 }, { opacity: 0.35 }], {
        duration: 850, easing: 'ease-out', fill: 'forwards'
      }),
      glow.animate([{ opacity: 0.9 }, { opacity: 0 }], {
        duration: 300, easing: 'ease-out', fill: 'forwards'
      })
    ];

    // 콘페티: 성공/부분성공 + 라이트 모드 아닐 때만, 상한 MAX_PARTICLES=40
    if ((outcome === 'success' || outcome === 'partial') && !ctx.liteMode) {
      const fx = root.querySelector('#fx-layer');
      const palette = CAST.map(c => c.color);
      const existing = fx.childElementCount;
      const count = Math.max(0, Math.min(MAX_PARTICLES - existing, outcome === 'success' ? 36 : 18));
      for (let i = 0; i < count; i++) {
        const bit = document.createElement('span');
        bit.className = 'confetti-bit';
        bit.style.background = palette[i % palette.length];
        fx.appendChild(bit);
        const angle = (Math.PI * 2 * i) / Math.max(1, count) + (Math.random() - 0.5) * 0.3;
        const dist = 110 + Math.random() * 210;
        const dx = Math.cos(angle) * dist;
        const dy = Math.sin(angle) * dist - 90;
        const rot = (Math.random() > 0.5 ? 1 : -1) * (180 + Math.random() * 260);
        const a = bit.animate(
          [
            { opacity: 1, transform: 'translate3d(0, 0, 0) rotate(0deg) scale(0.7)' },
            { opacity: 1, transform: `translate3d(${dx * 0.65}px, ${dy * 0.65}px, 0) rotate(${rot * 0.6}deg) scale(1)`, offset: 0.65 },
            { opacity: 0, transform: `translate3d(${dx}px, ${dy + 130}px, 0) rotate(${rot}deg) scale(0.8)` }
          ],
          { duration: 1100 + Math.random() * 400, delay: 120 + (i % 6) * 28, easing: 'cubic-bezier(0.16, 0.84, 0.44, 1)' }
        );
        a.finished.finally(() => bit.remove());
        anims.push(a);
      }
    }

    // 회의록 아카이브로 플라이
    const cRect = card.getBoundingClientRect();
    const dRect = dock.getBoundingClientRect();
    const dx = (dRect.left + dRect.width / 2) - (cRect.left + cRect.width / 2);
    const dy = (dRect.top + dRect.height / 2) - (cRect.top + cRect.height / 2);
    const fly = card.animate(
      [
        { opacity: 0, transform: 'translate3d(-50%, -50%, 0) scale(0.85)' },
        { opacity: 1, transform: 'translate3d(-50%, -50%, 0) scale(1)', offset: 0.22 },
        { opacity: 0, transform: `translate3d(calc(-50% + ${dx}px), calc(-50% + ${dy}px), 0) scale(0.24) rotate(8deg)` }
      ],
      { duration: 750, delay: 300, easing: 'cubic-bezier(0.32, 0, 0.18, 1)', fill: 'forwards' }
    );
    anims.push(fly);
    ctx.trackAnimations(anims);

    await fly.finished.catch(() => {});
    countEl.textContent = String(Number(countEl.textContent || 0) + 1);
    dock.animate(
      [{ transform: 'scale(1)' }, { transform: 'scale(1.18)' }, { transform: 'scale(1)' }],
      { duration: 240, easing: 'ease-out' }
    );
  }

  /* ---- ④ 캐릭터 생명감: 눈깜빡임(2.5~6s) + 시선추적 ---- */
  function scheduleBlink(actorEl, ctx) {
    const nextMs = 2500 + Math.random() * 3500;
    const id = setTimeout(() => {
      ctx.blinkTimers.delete(id);
      if (!ctx.paused && !ctx.reducedMotion) {
        const eyes = actorEl.querySelectorAll('.eye-l, .eye-r');
        eyes.forEach(el => {
          const a = el.animate(
            [{ transform: 'scaleY(1)' }, { transform: 'scaleY(0.08)' }, { transform: 'scaleY(1)' }],
            { duration: 150, easing: 'ease-in-out' }
          );
          ctx.trackAnimations([a]);
        });
      }
      scheduleBlink(actorEl, ctx);
    }, nextMs);
    ctx.blinkTimers.add(id);
  }

  function updateGaze(actors, targetPt) {
    for (const actorEl of actors.values()) {
      const pupils = actorEl.querySelector('.pupils');
      if (!pupils) continue;
      if (!targetPt) {
        pupils.style.transform = 'translate3d(0, 0, 0)';
        continue;
      }
      const r = actorEl.getBoundingClientRect();
      const cx = r.left + r.width / 2;
      const cy = r.top + r.height * 0.36;
      const dx = Math.max(-3.2, Math.min(3.2, (targetPt.x - cx) / 70));
      const dy = Math.max(-2.0, Math.min(2.0, (targetPt.y - cy) / 70));
      pupils.style.transform = `translate3d(${dx.toFixed(2)}px, ${dy.toFixed(2)}px, 0)`;
    }
  }

  /* ---- 45fps 미만 2초 -> 라이트 모드 가드 ---- */
  function createFpsGuard(onLite, thresholdFps = FPS_THRESHOLD, holdMs = FPS_HOLD_MS) {
    let rafId = 0, frames = 0, windowStart = 0, lowSince = 0, running = false;
    function tick(ts) {
      if (!running) return;
      if (!windowStart) windowStart = ts;
      frames++;
      const dt = ts - windowStart;
      if (dt >= 500) {
        const fps = (frames * 1000) / dt;
        if (fps < thresholdFps) {
          if (!lowSince) lowSince = ts;
          else if (ts - lowSince >= holdMs) {
            stop();
            onLite(Math.round(fps));
            return;
          }
        } else {
          lowSince = 0;
        }
        frames = 0;
        windowStart = ts;
      }
      rafId = requestAnimationFrame(tick);
    }
    function start() {
      if (running) return;
      running = true; frames = 0; windowStart = 0; lowSince = 0;
      rafId = requestAnimationFrame(tick);
    }
    function stop() {
      running = false;
      if (rafId) cancelAnimationFrame(rafId);
      rafId = 0;
    }
    return { start, stop };
  }

  /* ---- 메인 부트스트랩 ---- */
  function bootStage() {
    const root = document.getElementById('stage');
    const actors = buildActors(document.getElementById('actors-layer'));
    const ledger = new CueLedger(256);
    const prevAgents = new Map();
    const activeAnims = new Set();

    const mql = window.matchMedia('(prefers-reduced-motion: reduce)');
    const ctx = {
      paused: document.hidden,
      reducedMotion: mql.matches,
      liteMode: false,
      castScript: null,
      onCue: null,
      audio: null,
      blinkTimers: new Set(),
      trackAnimations(list) {
        for (const a of list) {
          activeAnims.add(a);
          a.finished.finally(() => activeAnims.delete(a));
        }
      }
    };

    const fpsGuard = createFpsGuard(() => setPerfMode('lite'));
    function setPerfMode(mode) {
      ctx.liteMode = mode === 'lite';
      root.dataset.perf = ctx.liteMode ? 'lite' : 'normal';
      document.getElementById('hud-perf').textContent = `PERF: ${root.dataset.perf.toUpperCase()}`;
    }

    mql.addEventListener('change', e => {
      ctx.reducedMotion = e.matches;
      if (ctx.reducedMotion) fpsGuard.stop();
    });

    // 포인터 시선추적 (활성 발언자 없을 때만, 라이트/축소모션 제외)
    let activeSpeakerId = null;
    let gazeRaf = 0;
    window.addEventListener('pointermove', e => {
      if (ctx.paused || ctx.reducedMotion || ctx.liteMode || activeSpeakerId || gazeRaf) return;
      const pt = { x: e.clientX, y: e.clientY };
      gazeRaf = requestAnimationFrame(() => { gazeRaf = 0; updateGaze(actors, pt); });
    }, { passive: true });

    // 상태 반영 핵심
    function applySnapshot(raw) {
      const snap = normalizeSnapshot(raw);
      if (!snap) return;

      if (snap.phase === 'running' || snap.phase === 'queued') {
        if (ledger.claim(`${snap.jobId}:summon`)) {
          root.dataset.act = 'summon';
          document.getElementById('hud-act').textContent = 'ACT: SUMMON';
          playSummonAct(root, ctx);
        } else if (root.dataset.act !== 'speak') {
          root.dataset.act = 'speak';
          document.getElementById('hud-act').textContent = 'ACT: SPEAK';
        }
      }

      let speakerEl = null;
      for (const a of snap.agents) {
        const el = actors.get(a.id);
        if (!el) continue;
        const bps = ctx.castScript && ctx.castScript.typing && ctx.castScript.typing[a.id]
          ? ctx.castScript.typing[a.id].bps : undefined;
        playSpeakFocus(el, a.status, bps);

        if (a.status === 'running' && !speakerEl) {
          speakerEl = el;
          activeSpeakerId = a.id;
        }
        const prev = prevAgents.get(`${snap.jobId}:${a.id}`);
        if (prev === 'running' && a.status === 'ok' && ledger.claim(`${snap.jobId}:arrive:${a.id}`)) {
          playArriveCut(el, a.bubble || '응답 도착', ctx);
        }
        if (a.status === 'error' && !a.bubble) {
          // 막힌 캐릭터는 대본의 '죽은 공기' 대사로 말을 건다(그록 cast.json).
          const blockedLine = castLine(ctx.castScript, 'blocked', a.id);
          if (blockedLine) playArriveCut(el, blockedLine, ctx);
        }
        prevAgents.set(`${snap.jobId}:${a.id}`, a.status);
      }

      if (speakerEl && !ctx.reducedMotion && !ctx.liteMode) {
        const r = speakerEl.getBoundingClientRect();
        updateGaze(actors, { x: r.left + r.width / 2, y: r.top + r.height * 0.4 });
      } else if (!speakerEl) {
        activeSpeakerId = null;
      }

      if (snap.phase === 'finished' && ledger.claim(`${snap.jobId}:finale:${snap.outcome}`)) {
        root.dataset.act = 'finale';
        document.getElementById('hud-act').textContent = `ACT: FINALE (${snap.outcome})`;
        document.getElementById('minutes-title').textContent = (snap.topic || '회의록 아카이브').slice(0, 32);
        playFinaleAct(root, snap.outcome, ctx);
      }
    }

    // 폴링 루프 (PR-A 헤더 포함) — Electron 셸에서는 preload 브리지(IPC)로 토큰 없이 받는다.
    let pollTimer = 0;
    async function fetchSnapshot() {
      if (window.officeStage && typeof window.officeStage.snapshot === 'function') {
        return window.officeStage.snapshot();
      }
      const url = CFG.jobId
        ? `${CFG.apiBase}/jobs/${encodeURIComponent(CFG.jobId)}`
        : `${CFG.apiBase}${CFG.endpoint}`;
      const headers = { 'Accept': 'application/json', 'X-Office-Client': CFG.clientHeader };
      if (CFG.token) headers['Authorization'] = `Bearer ${CFG.token}`;
      const res = await fetch(url, { headers, cache: 'no-store' });
      if (!res.ok) return null;
      return res.json();
    }

    async function pollOnce() {
      if (ctx.paused) return;
      let nextDelay = POLL_IDLE_MS;
      try {
        const data = await fetchSnapshot();
        if (data) {
          const snap = normalizeSnapshot(data);
          applySnapshot(data);
          if (snap && (snap.phase === 'running' || snap.phase === 'queued')) nextDelay = POLL_ACTIVE_MS;
        }
      } catch (_) {}
      if (!ctx.paused) pollTimer = setTimeout(pollOnce, nextDelay);
    }

    // document.hidden 정지·재개
    document.addEventListener('visibilitychange', () => {
      ctx.paused = document.hidden;
      root.dataset.paused = ctx.paused ? '1' : '0';
      if (ctx.paused) {
        clearTimeout(pollTimer);
        fpsGuard.stop();
        activeAnims.forEach(a => { try { a.pause(); } catch (_) {} });
      } else {
        activeAnims.forEach(a => { try { a.play(); } catch (_) {} });
        if (!ctx.reducedMotion && !ctx.liteMode) fpsGuard.start();
        pollOnce();
      }
    });

    // 생명감 시작 + 폴링 시작
    actors.forEach(el => scheduleBlink(el, ctx));
    if (!ctx.paused && !ctx.reducedMotion) fpsGuard.start();
    pollOnce();

    // 테스트·외부 연동(그록 JSON) 훅
    window.MungchiStage = {
      applySnapshot,
      setPerfMode,
      setCastScript(json, onCue) { ctx.castScript = json; ctx.onCue = onCue || null; },
      playCrossReviewLaser() { return Promise.resolve(); } // 2단계 활성화 예정
    };

    // Electron 셸이 대본(그록 JSON)을 보내면 바로 물린다.
    if (window.officeStage && typeof window.officeStage.onCast === 'function') {
      window.officeStage.onCast(function (payload) {
        if (payload && payload.lines) window.MungchiStage.setCastScript(payload, payload.onCue || null);
      });
    }
  }

  document.addEventListener('DOMContentLoaded', bootStage);

  // 단위 검증용(브라우저에서는 읽기 전용 훅) — tests/stage_logic.test.js 가 쓴다.
  window.MungchiStageDebug = { normalizeSnapshot, mapAgentStatus, CueLedger, CAST, castLine };
})();
