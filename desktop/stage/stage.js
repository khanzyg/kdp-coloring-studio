/* ============================================================================
   stage.js — 무대 V2 부트스트랩
   · /api/live 스냅숏을 rev 델타로 폴링(활성 800ms / 대기 5000ms)
   · deriveAct 하나가 5막(IDLE·EXEC·COUNCIL·FINALE·BLOCKED)을 정한다
   · 작업 핀: 사용자가 과거 작업을 열면 새 작업이 와도 화면이 튀지 않는다
   · 피날레는 세션당 작업 1회(과거 완료 재생 금지)
   ========================================================================== */
(function (root) {
  'use strict';

  const MAX_PARTICLES = 40;
  const FPS_THRESHOLD = 45;
  const FPS_HOLD_MS = 2000;
  const POLL_ACTIVE_MS = 800;
  const POLL_IDLE_MS = 5000;
  const CLOCK_TICK_MS = 1000;

  const CAST = [
    { id: 'codex', label: '코덱스', color: '#2dd4a7' },
    { id: 'claude', label: '클로드', color: '#fb923c' },
    { id: 'mungchi', label: '뭉치', color: '#38bdf8' },
    { id: 'gemini', label: '제미나이', color: '#7c9dff' },
    { id: 'grok', label: '그록', color: '#c084fc' }
  ];

  const CFG = Object.assign({ apiBase: '', endpoint: '/api/live' },
    (root.STAGE_CONFIG || {}));

  /* ── 순수 함수 ──────────────────────────────────────────────────────── */

  function mapAgentStatus(status) {
    if (status === 'running') return 'running';
    if (status === 'ok' || status === 'done') return 'ok';
    if (status === 'canceled') return 'canceled';
    if (status === 'error' || status === 'timeout' || status === 'blocked') return 'error';
    if (status === 'pending' || status === 'queued') return 'pending';
    return 'idle';
  }

  function toMs(value, fallback) {
    if (!value) return fallback || 0;
    const ms = Date.parse(value);
    return Number.isFinite(ms) ? ms : (fallback || 0);
  }

  function hasRev(rev) {
    if (typeof rev === 'string') return rev.length > 0;
    return Number.isFinite(rev);
  }

  function revisionToken(bootId, rev) {
    return bootId && hasRev(rev) ? bootId + ':' + String(rev) : undefined;
  }

  function computeLiveRev(raw) {
    if (!raw || typeof raw !== 'object') return '0';
    const job = raw.job && typeof raw.job === 'object' ? raw.job
      : (raw.job_id ? raw : null);
    const jobId = job ? String(job.job_id || '') : '';
    const jobRev = job ? (Number(job.rev) || 0) : 0;
    const board = raw.board && typeof raw.board === 'object' ? raw.board : {};
    const boardSeq = Number(board.seq) || 0;
    const boardOpen = Number(board.open) || 0;
    const boardTotal = Number(board.total) || (Array.isArray(board.topics) ? board.topics.length : 0);
    const callers = Array.isArray(raw.callers) ? raw.callers : [];
    const callersSig = callers
      .map((c) => `${(c && c.id) || ''}:${(c && c.name) || ''}:${(c && c.role) || ''}:${c && c.enabled === false ? 0 : 1}:${(c && c.state) || ''}:${Number(c && c.calls) || 0}:${(c && c.last_action) || ''}`)
      .join(',');
    const jobs = Array.isArray(raw.jobs) ? raw.jobs : [];
    const latest = jobs[0] || {};
    const jobsSig = `${jobs.length}:${latest.job_id || ''}:${latest.status || ''}`;
    return `${jobRev}|${jobId}|b:${boardSeq}:${boardOpen}:${boardTotal}|c:${callersSig}|j:${jobsSig}`;
  }

  function normalizeSnapshot(raw) {
    if (!raw || typeof raw !== 'object') return null;
    // /api/live 는 {job, agents, studio…} 봉투지만, 과거 호출부는 작업 스냅숏을 그대로 넘겼다.
    const job = raw.job && typeof raw.job === 'object' ? raw.job
      : (raw.job_id ? raw : null);
    const topRev = hasRev(raw.rev) ? raw.rev : null;
    const liveRev = computeLiveRev(raw);
    if (!job) {
      return {
        jobId: null, rev: topRev !== null ? topRev : 0, liveRev, phase: 'idle', kind: null, kindLabel: '', outcome: null,
        topic: '', project: (raw.project && raw.project.label) || '', elapsed: 0, timeout: 0,
        finishedAt: 0, startedAt: 0, doneHold: Number(raw.done_hold_seconds) || 120,
        focusedStatuses: [],
        agents: CAST.map(c => ({ id: c.id, label: c.label, status: 'idle', chars: 0, seconds: null,
                                 model: '', modelApplied: true, bubble: '', streamTail: '', error: '', answer: '' })),
        errors: {}, events: [], blockedLine: '', studio: raw.studio || {}
      };
    }

    let phase = job.phase;
    if (!phase) {
      if (job.status === 'running' || (raw.studio && raw.studio.on_air)) phase = 'running';
      else if (job.status === 'done' || job.status === 'canceled' || job.status === 'error') phase = 'finished';
      else phase = 'idle';
    }

    const live = raw !== job && raw.agents && typeof raw.agents === 'object' ? raw.agents : {};
    const records = job.agents && typeof job.agents === 'object' ? job.agents : {};
    const ids = Array.from(new Set([...CAST.map(c => c.id), ...Object.keys(records), ...Object.keys(live)]));
    const answers = job.answers || {};
    const errors = job.errors || {};
    const finishedAt = toMs(job.finished_at, 0);
    const startedAt = toMs(job.started_at || job.created_at, Date.now());
    const elapsed = job.status === 'queued' ? 0 : (job.elapsed != null ? Number(job.elapsed)
      : Math.max(0, (Date.now() - startedAt) / 1000));
    const timeout = Number(job.timeout) || 0;
    const focusedStatuses = Object.values(records)
      .map(record => mapAgentStatus(record && record.status)).filter(status => status !== 'idle');
    const rows = new Map((Array.isArray(raw.jobs) ? raw.jobs : []).map(row => [row.job_id, row]));

    const agents = ids.map((id) => {
      const entry = live[id] || {};
      const hasSource = Object.prototype.hasOwnProperty.call(entry, 'job_id');
      const differentSource = hasSource && entry.job_id !== job.job_id;
      const record = (!differentSource && records[id]) || {};
      const status = mapAgentStatus(entry.display_state || record.display_state || record.status || entry.status);
      const sourceId = hasSource ? entry.job_id : (status === 'idle' ? null : job.job_id);
      const source = rows.get(sourceId);
      const model = record.model && typeof record.model === 'object' ? record.model : {};
      const guessedChars = Number(record.chars || entry.chars || 0);
      return {
        id,
        label: (entry.label || record.label || id),
        status,
        jobId: sourceId,
        jobElapsed: differentSource ? source?.elapsed : elapsed,
        jobTimeout: differentSource ? source?.timeout : timeout,
        seconds: record.seconds ?? entry.seconds ?? null,
        chars: guessedChars,
        model: String(model.requested || entry.model || ''),
        modelApplied: model.applied === undefined ? (entry.model_applied !== false) : Boolean(model.applied),
        bubble: entry.bubble || '',
        streamTail: entry.stream_tail || record.stream_tail || '',
        error: record.error || entry.bubble || '',
        answer: differentSource ? '' : (answers[id] || '')
      };
    });

    let outcome = job.outcome === undefined ? null : job.outcome;
    if (phase === 'finished' && !outcome) {
      if (job.canceled || job.status === 'canceled') outcome = 'canceled';
      else {
        const okCount = focusedStatuses.filter(status => status === 'ok').length;
        const errCount = focusedStatuses.filter(status => status === 'error').length;
        if (okCount > 0 && errCount === 0) outcome = 'success';
        else if (okCount > 0) outcome = 'partial';
        else outcome = 'failed';
      }
    }

    const studio = raw.studio && typeof raw.studio === 'object' ? raw.studio : {};

    return {
      jobId: job.job_id || null,
      rev: topRev !== null ? topRev : (Number(job.rev) || 0),
      liveRev,
      phase,
      kind: job.kind || null,
      kindLabel: job.kind_label || '',
      outcome,
      topic: String(job.topic || ''),
      project: job.project_label || job.project_id || (raw.project && raw.project.label) || '',
      elapsed,
      timeout,
      finishedAt,
      startedAt,
      doneHold: Number(raw.done_hold_seconds) || 120,
      focusedStatuses,
      agents,
      errors: errors && typeof errors === 'object' ? Object.assign({}, errors) : {},
      events: Array.isArray(job.events) ? job.events : [],
      blockedLine: studio.blocked_line || '',
      studio
    };
  }

  function actFromSnapshot(snapshot, nowMs) {
    if (!snapshot) return 'idle';
    const now = Number(nowMs) || Date.now();
    const holdMs = (Number(snapshot.doneHold) || 120) * 1000;
    const withinHold = !snapshot.finishedAt || (now - snapshot.finishedAt) < holdMs;
    const focused = snapshot.focusedStatuses || snapshot.agents.map(agent => agent.status).filter(status => status !== 'idle');

    if (snapshot.phase === 'finished') {
      // 사용자가 멈춘 작업은 '막힘'이 아니다 — 지시를 내리지 않은 것과 같다.
      if (snapshot.outcome === 'canceled') return 'idle';
      // hold 가 지난 과거 작업(실패 포함)은 대기로 복귀 — 적색 글리치에 영구 고정되지 않는다.
      if (!withinHold) return 'idle';
      // 성공·부분성공 마감은 오류 흔적이 있어도 hold 안에서 finale.
      if (snapshot.outcome === 'success' || snapshot.outcome === 'partial') return 'finale';
      if (snapshot.outcome === 'failed') return 'blocked';
      const finErr = Object.keys(snapshot.errors || {}).length
        + focused.filter(status => status === 'error').length;
      if (finErr > 0 || (snapshot.studio && snapshot.studio.mc_state === 'blocked')) return 'blocked';
      return 'idle';
    }

    if (snapshot.phase === 'running') {
      const errCount = Object.keys(snapshot.errors || {}).length
        + focused.filter(status => status === 'error').length;
      if (errCount > 0 || (snapshot.studio && snapshot.studio.mc_state === 'blocked')) return 'blocked';
      if (snapshot.kind === 'run' && focused.length >= 2) return 'council';
      return 'exec';
    }

    return 'idle';
  }

  const deriveAct = actFromSnapshot;

  /* ── 멱등 원장 ──────────────────────────────────────────────────────── */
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
    has(key) { return this.set.has(key); }
  }

  function sessionFlag(key, value) {
    try {
      const store = root.sessionStorage;
      if (!store) return null;
      if (value === undefined) return store.getItem(key);
      store.setItem(key, String(value));
      return value;
    } catch (_) { return null; }
  }

  /* ── 성능 가드 ──────────────────────────────────────────────────────── */
  function createFpsGuard(onLite, thresholdFps = FPS_THRESHOLD, holdMs = FPS_HOLD_MS) {
    let rafId = 0; let frames = 0; let windowStart = 0; let lowSince = 0; let running = false;
    function tick(ts) {
      if (!running) return;
      if (!windowStart) windowStart = ts;
      frames += 1;
      const dt = ts - windowStart;
      if (dt >= 500) {
        const fps = (frames * 1000) / dt;
        if (fps < thresholdFps) {
          if (!lowSince) lowSince = ts;
          else if (ts - lowSince >= holdMs) { stop(); onLite(Math.round(fps)); return; }
        } else lowSince = 0;
        frames = 0; windowStart = ts;
      }
      rafId = root.requestAnimationFrame(tick);
    }
    function start() {
      if (running || !root.requestAnimationFrame) return;
      running = true; frames = 0; windowStart = 0; lowSince = 0;
      rafId = root.requestAnimationFrame(tick);
    }
    function stop() {
      running = false;
      if (rafId && root.cancelAnimationFrame) root.cancelAnimationFrame(rafId);
      rafId = 0;
    }
    return { start, stop };
  }

  /* ── 부트스트랩 ─────────────────────────────────────────────────────── */
  // ── 무대 세계 선택: ?theme= > 저장값 > 메카. 모르는 값은 건너뛴다.
  const WORLDS = ['mecha', 'ken'];
  const WORLD_KEY = 'stage.theme.v1';
  function resolveWorld(query, stored) {
    if (WORLDS.includes(query)) return query;
    if (WORLDS.includes(stored)) return stored;
    return 'mecha';
  }
  function queryTheme() {
    try { return new root.URLSearchParams(root.location.search).get('theme'); } catch (_) { return null; }
  }
  function storedTheme() {
    try { return root.localStorage.getItem(WORLD_KEY); } catch (_) { return null; }
  }

  function boot() {
    const doc = root.document;
    if (!doc) return;
    const stageEl = doc.getElementById('stage');
    const rigEl = doc.getElementById('stage-rig');
    const ledger = new CueLedger(256);
    const finaleLedger = new CueLedger(128);

    const state = {
      snapshot: null,
      raw: null,
      rev: null,
      pinned: null,
      act: null,
      snapshotAt: 0,
      bootId: '', lastReceived: 0, stateChanged: 0, stamp: '', stampSeen: Date.now(),
      staleAfter: 10000, serverStale: false, receiveFailed: false,
      pollTimer: 0,
      clockTimer: 0,
      paused: false,
      lite: false,
      forceAct: CFG.forceAct || '',
      world: 'mecha'
    };

    if (root.StageRoster) {
      root.StageRoster.bindSeats((key) => {
        if (key && key.startsWith('guest:')) root.StageConsole.openSeat(key);
        else root.StageConsole.openSeat(key);
      }, doc);
    }
    if (root.StageConsole) {
      root.StageConsole.init(() => state.snapshot, {
        onLive: () => setPinnedJob(null)
      });
    }

    // ── Stage V3: Three.js 3D 무대 + 대형 말풍선 HUD ──────────────────
    const bubbleLayer = doc.getElementById('bubble-layer');
    const glHost = doc.getElementById('gl-host');
    const glCanvas = doc.getElementById('gl-canvas');
    if (root.StageBubbles && bubbleLayer) {
      root.StageBubbles.init(bubbleLayer, {
        onFocus: (key) => { if (root.StageConsole) root.StageConsole.openSeat(key); }
      });
    }
    let worldOk = false;
    let worldOpts = null;
    if (root.StageWorld && glCanvas && glHost) {
      try {
        worldOpts = {
          canvas: glCanvas,
          host: glHost,
          stage: stageEl,
          viewport: doc.getElementById('viewport'),
          inspector: doc.getElementById('inspector'),
          dock: doc.getElementById('dock'),
          onFail: () => {
            stageEl.setAttribute('data-3d', '0');
            if (root.StageScene) { try { root.StageScene.init(); } catch (_) {} }
          },
          onRecover: () => {
            stageEl.setAttribute('data-3d', '1');
            if (root.StageScene) root.StageScene.stop();
            if (root.StageBubbles) root.StageBubbles.setVisible(true);
            if (root.StageWorld) root.StageWorld.resize();
          }
        };
        worldOk = root.StageWorld.init(worldOpts);
      } catch (err) { worldOk = false; }
    }
    stageEl.setAttribute('data-3d', worldOk ? '1' : '0');
    if (worldOk && root.StageBubbles) root.StageBubbles.setVisible(true);
    // WebGL 이 없을 때만 2D 폴백(기존 무대)을 켠다 — 정보·계약은 그대로 남는다.
    if (!worldOk && root.StageScene) root.StageScene.init();

    // ── 무대 세계(메카 ↔ 검객) — 한 번에 한 세계만 그리고, 스냅숏·막·말풍선 앵커도 그 세계에만 준다.
    const worlds = { mecha: root.StageWorld, ken: root.StageKen };
    function activeWorld() {
      const w = worlds[state.world];
      return w && w.ready ? w : null;
    }
    function applyWorld(name) {
      let next = resolveWorld(name, null);
      if (next === 'ken') {
        // 검객은 처음 고를 때만 만든다. WebGL 이 없거나 초기화가 실패하면 메카에 남는다.
        let ok = false;
        try { ok = !!(worldOk && root.StageKen && root.StageKen.init(worldOpts)); } catch (_) { ok = false; }
        if (!ok) next = 'mecha';
      }
      state.world = next;
      stageEl.dataset.world = next;
      for (const key of WORLDS) {
        const w = worlds[key];
        if (w && w.ready && w.setPaused) w.setPaused(key !== next);
      }
      const w = activeWorld();
      if (w) {
        w.setPerfMode(state.lite ? 'lite' : 'normal');
        w.resize();
        if (state.act) w.setAct(state.act);
        if (state.snapshot) {
          w.update(state.snapshot, state.act, { cast: state.cast, callers: (state.raw && state.raw.callers) || [] });
        } else if (state.cast) w.setCast(state.cast);
      }
      const btn = doc.getElementById('btn-world');
      if (btn) btn.textContent = next === 'ken' ? '🤖 메카' : '⚔ 검객'; // 라벨 = 누르면 갈 세계
      try { root.localStorage.setItem(WORLD_KEY, next); } catch (_) { /* 저장 불가 환경은 이번 세션만 유지 */ }
      return next;
    }
    function toggleWorld() { return applyWorld(state.world === 'ken' ? 'mecha' : 'ken'); }

    function setPerfMode(mode) {
      state.lite = mode === 'lite';
      stageEl.setAttribute('data-perf', state.lite ? 'lite' : 'normal');
      if (root.StageScene) root.StageScene.setPerfMode(mode);
      const w = activeWorld();
      if (w) w.setPerfMode(state.lite ? 'lite' : 'normal');
    }
    const fpsGuard = createFpsGuard(() => setPerfMode('lite'));

    function applyAct(act) {
      if (state.act === act) return;
      state.act = act;
      stageEl.setAttribute('data-act', act);
      rigEl.setAttribute('data-act', act);
      if (root.StageScene) root.StageScene.setAct(act);
      const w = activeWorld();
      if (w) w.setAct(act);
      if (root.StageConsole) {
        if (act === 'council') root.StageConsole.cue('summon_chime');
        else if (act === 'finale') root.StageConsole.cue('finale_burst');
        else if (act === 'blocked') root.StageConsole.cue('blocked_low');
      }
    }

    function clockText() {
      const snap = state.snapshot;
      if (!snap) return '00:00';
      let seconds = snap.elapsed || 0;
      if (snap.phase === 'running') seconds += Math.max(0, (Date.now() - state.snapshotAt) / 1000);
      const total = Math.max(0, Math.round(seconds));
      return `${String(Math.floor(total / 60)).padStart(2, '0')}:${String(total % 60).padStart(2, '0')}`;
    }

    function render(raw) {
      const snap = normalizeSnapshot(raw);
      if (!snap) return;
      state.raw = raw;
      state.snapshot = snap;
      state.snapshotAt = Date.now();
      state.rev = snap.rev;
      const act = state.forceAct || deriveAct(snap, Date.now());
      applyAct(act);
      const world = activeWorld();

      if (root.StageRoster) {
        const speaker = root.StageRoster.renderSeats(snap, doc);
        root.StageRoster.renderGuests(raw.callers || [], doc, Date.now());
        if (root.StageScene) root.StageScene.setLightLines(speaker);
        if (world) world.setSpeaker(speaker);
      }
      if (world) {
        world.update(snap, act, { cast: state.cast, callers: raw.callers || [] });
      }
      if (root.StageConsole) root.StageConsole.render(snap, raw, act);

      const clockEl = doc.getElementById('cmd-clock');
      if (clockEl) clockEl.textContent = clockText();
      const pinEl = doc.getElementById('cmd-pin');
      if (pinEl) {
        pinEl.setAttribute('data-pin', state.pinned ? 'pinned' : 'live');
        pinEl.textContent = state.pinned ? '📌 고정' : '● LIVE';
      }

      // 피날레 큐는 작업당 세션 1회 — 앱을 다시 열어도 지난 작업 콘페티가 터지지 않는다.
      if (act === 'finale' && snap.jobId) {
        const key = `${snap.jobId}:finale`;
        if (finaleLedger.claim(key) && !sessionFlag(`stage.finale.${snap.jobId}`)) {
          sessionFlag(`stage.finale.${snap.jobId}`, '1');
          showMinutesCard(snap);
          if (root.StageConsole) root.StageConsole.cue('whoosh');
        }
      }
      if (act === 'blocked' && snap.jobId && ledger.claim(`${snap.jobId}:blocked`)) {
        // 사유는 인스펙터·코어에 그대로 남는다(별도 연출 없음).
      }
    }

    function showMinutesCard(snap) {
      const card = doc.getElementById('minutes-card');
      const title = doc.getElementById('minutes-title');
      if (!card) return;
      if (title) title.textContent = (snap.topic || '회의록').slice(0, 40);
      card.setAttribute('aria-hidden', 'false');
      card.style.opacity = '1';
      card.style.transform = 'translate3d(-50%, -50%, 0) scale(1)';
      setTimeout(() => {
        card.style.opacity = '0';
        card.setAttribute('aria-hidden', 'true');
      }, 3600);
    }

    function showFreshness() {
      const node = doc.getElementById('cmd-freshness');
      if (!node) return;
      const stale = state.serverStale || Date.now() - state.stampSeen >= state.staleAfter;
      const stamp = t => t ? new Date(t).toLocaleTimeString('ko-KR', {hour12:false}) : '—';
      node.dataset.stale = stale || state.receiveFailed ? '1' : '0';
      const label = '변경 ' + stamp(state.stateChanged) + '\n수신 ' + stamp(state.lastReceived)
        + (stale ? ' · 정체' : state.receiveFailed ? ' · 오류' : '');
      if (node.textContent !== label) node.textContent = label;
    }

    function liveUrl(rev) {
      const params = [];
      if (state.pinned) params.push(`job_id=${encodeURIComponent(state.pinned)}`);
      if (hasRev(rev)) params.push(`rev=${encodeURIComponent(String(rev))}`);
      return `${CFG.apiBase}${CFG.endpoint}${params.length ? `?${params.join('&')}` : ''}`;
    }

    async function fetchSnapshot(rev) {
      if (root.officeStage && typeof root.officeStage.snapshot === 'function') {
        const args = { rev: revisionToken(state.bootId, rev) };
        if (state.pinned) args.jobId = state.pinned;
        else delete args.jobId;
        return root.officeStage.snapshot(args);
      }
      const controller = typeof AbortController === 'function' ? new AbortController() : null;
      const timer = controller && setTimeout(() => controller.abort(), 8000);
      try {
        const res = await fetch(liveUrl(revisionToken(state.bootId, rev)), {
          headers: { Accept: 'application/json' }, cache: 'no-store', signal: controller?.signal });
        if (!res.ok) return null;
        return await res.json();
      } finally { if (timer) clearTimeout(timer); }
    }

    async function poll() {
      clearTimeout(state.pollTimer);
      if (state.paused) return;
      const seq = (state.pollSeq || 0) + 1;
      state.pollSeq = seq;
      const pinnedAt = state.pinned;
      let nextDelay = POLL_IDLE_MS;
      try {
        let data = await fetchSnapshot(state.rev === null ? undefined : state.rev);
        // 핀이 바뀌었거나 더 새 폴링이 시작됐으면 이 응답은 버린다(늦게 온 이전 작업이 화면을 덮지 않게).
        if (seq !== state.pollSeq || pinnedAt !== state.pinned) return;
        if (!data || data.ok === false) throw new Error('snapshot unavailable');
        if (data.boot_id && state.bootId !== data.boot_id) {
          state.rev = null; state.stamp = '';
          if (data.unchanged) {
            data = await fetchSnapshot(undefined);
            if (seq !== state.pollSeq || pinnedAt !== state.pinned) return;
            if (!data || data.unchanged || data.ok === false) throw new Error('full snapshot required');
          }
        }
        state.bootId = data.boot_id || '';
        state.lastReceived = Date.now();
        state.stateChanged = toMs(data.state_changed_at, 0);
        state.receiveFailed = false;
        const stamp = data.snapshot_at || data.now;
        if (!stamp || stamp !== state.stamp) { state.stamp = stamp; state.stampSeen = state.lastReceived; }
        state.staleAfter = Number(data.stale_after_seconds || 10) * 1000;
        state.serverStale = Boolean(data.stale);
        showFreshness();
        if (data.unchanged) {
          state.rev = hasRev(data.rev) ? data.rev : state.rev;
          // Keep elapsed-time interpolation anchored at the last full snapshot.
          if (data.phase && state.snapshot && data.phase !== state.snapshot.phase) {
            const full = await fetchSnapshot(undefined);
            if (seq !== state.pollSeq || pinnedAt !== state.pinned) return;
            if (!full || full.unchanged) throw new Error('full snapshot required');
            render(full);
          } else if (state.snapshot) {
            const act = state.forceAct || deriveAct(state.snapshot, Date.now());
            if (act !== state.act) applyAct(act);
            const clockEl = doc.getElementById('cmd-clock');
            if (clockEl) clockEl.textContent = clockText();
          }
          nextDelay = (state.snapshot && state.snapshot.phase === 'running') ? POLL_ACTIVE_MS : POLL_IDLE_MS;
        } else if (data) {
          render(data);
          if (state.snapshot && state.snapshot.phase === 'running') nextDelay = POLL_ACTIVE_MS;
        }
      } catch (_) {
        if (seq !== state.pollSeq || pinnedAt !== state.pinned) return;
        state.receiveFailed = true;
        showFreshness();
      }
      if (!state.paused && seq === state.pollSeq) state.pollTimer = setTimeout(poll, nextDelay);
    }

    function setPinnedJob(jobId) {
      const next = jobId || null;
      if (state.pinned === next) return;
      state.pinned = next;
      state.rev = null;
      if (root.StageConsole) root.StageConsole.close();
      poll();
    }

    doc.addEventListener('visibilitychange', () => {
      state.paused = doc.hidden;
      stageEl.setAttribute('data-paused', state.paused ? '1' : '0');
      if (state.paused) {
        clearTimeout(state.pollTimer);
        fpsGuard.stop();
      } else {
        if (!state.lite) fpsGuard.start();
        poll();
      }
    });

    state.clockTimer = setInterval(() => {
      showFreshness();
      const clockEl = doc.getElementById('cmd-clock');
      if (clockEl) clockEl.textContent = clockText();
      if (!state.snapshot) return;
      const act = state.forceAct || deriveAct(state.snapshot, Date.now());
      if (act !== state.act) applyAct(act);
      if (act === 'idle' && state.snapshot.phase === 'finished') {
        // hold 가 지나 대기로 돌아온 뒤에도 핀은 유지된다(사용자가 LIVE 를 누를 때까지).
      }
    }, CLOCK_TICK_MS);

    applyWorld(resolveWorld(CFG.theme || queryTheme(), storedTheme()));
    const worldBtn = doc.getElementById('btn-world');
    if (worldBtn) worldBtn.addEventListener('click', toggleWorld);
    doc.addEventListener('keydown', (event) => {
      const tag = (event.target && event.target.tagName) || '';
      if (tag === 'TEXTAREA' || tag === 'INPUT') return;
      if (event.ctrlKey || event.metaKey || event.altKey) return; // Ctrl+W(창 닫기)는 건드리지 않는다
      if (event.key === 'w' || event.key === 'W') toggleWorld();
    });

    if (!state.lite) fpsGuard.start();
    poll();

    root.MungchiStage = {
      applySnapshot: (raw) => render(raw),
      setPerfMode,
      setCastScript(json, onCue) {
        state.cast = json; state.onCue = onCue;
        const w = activeWorld();
        if (w) w.setCast(json);
        if (root.StageBubbles) root.StageBubbles.setCast(json);
      },
      focusSeat: (key) => root.StageConsole && root.StageConsole.openSeat(key),
      setPinnedJob,
      setWorld: (name) => applyWorld(name),
      get world() { return state.world; },
      get state() { return state; }
    };

    if (root.officeStage && typeof root.officeStage.onCast === 'function') {
      root.officeStage.onCast((payload) => {
        if (payload) root.MungchiStage.setCastScript(payload);
      });
    }
  }

  root.MungchiStageDebug = {
    normalizeSnapshot, mapAgentStatus, CueLedger, CAST, deriveAct, actFromSnapshot,
    computeLiveRev, revisionToken, resolveWorld, MAX_PARTICLES, POLL_ACTIVE_MS, POLL_IDLE_MS
  };

  if (root.document) {
    if (root.document.readyState === 'loading') {
      root.document.addEventListener('DOMContentLoaded', boot);
    } else {
      boot();
    }
  }
})(typeof window !== 'undefined' ? window : globalThis);
