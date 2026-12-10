/* ============================================================================
   console.js — 지휘 콘솔(인스펙터·텔레메트리 독·키보드·사운드)
   · 쓰기는 IPC(window.officeStage)만. 없으면(브라우저·목업) fetch 로 대체한다.
   · 실패는 조용히 삼키지 않고 인스펙터/독에 사유를 적는다.
   ========================================================================== */
(function (root) {
  'use strict';

  const ACT_LABEL = {
    idle: 'STANDBY · 대기',
    exec: 'SOLO · 단건 지시',
    council: 'COUNCIL · 회의',
    finale: 'FINALE',
    blocked: 'BLOCKED · 막힘'
  };
  const STATE_LABEL = {
    idle: '대기', pending: '대기', running: '작업 중', ok: '완료',
    error: '오류', canceled: '중단', blocked: '막힘'
  };
  const SOUND_CUES = ['seat_tap', 'summon_chime', 'arrive_tick', 'finale_burst', 'whoosh', 'blocked_low'];

  const state = {
    snapshot: null,
    raw: null,
    selected: null,
    dockOpen: false,
    dockTab: 'log',
    muted: true,
    audio: null,
    lastLogKey: '',
    busy: false,
    activeTopicId: null,
    boardDrafts: Object.create(null),
    boardListKey: '',
    boardTopicSeq: 0,
    boardLastMsgSeq: 0,
    boardRefreshPending: false,
    boardRefreshing: false
  };

  function api() {
    return root.officeStage || null;
  }

  async function fetchJson(path, options) {
    const cfg = root.STAGE_CONFIG || {};
    const base = cfg.apiBase || '';
    const res = await fetch(`${base}${path}`, Object.assign({ cache: 'no-store' }, options || {}));
    if (!res.ok) return { ok: false, code: 'http_error', detail: `HTTP ${res.status}` };
    return res.json();
  }

  /* ── 사운드 ─────────────────────────────────────────────────────────── */
  function unlockAudio() {
    if (state.audio) {
      if (state.audio.state === 'suspended') state.audio.resume();
      return state.audio;
    }
    const AudioCtx = root.AudioContext || root.webkitAudioContext;
    if (!AudioCtx) return null;
    try {
      state.audio = new AudioCtx();
      if (state.audio.state === 'suspended') state.audio.resume();
    } catch (_) {
      state.audio = null;
    }
    return state.audio;
  }

  function cue(name) {
    if (state.muted || !SOUND_CUES.includes(name)) return;
    const ac = state.audio;
    if (!ac || ac.state !== 'running') return;
    const now = ac.currentTime;
    const tone = (freq, at, dur, type, gainMax) => {
      const osc = ac.createOscillator();
      const gain = ac.createGain();
      osc.type = type || 'sine';
      osc.frequency.setValueAtTime(freq, now + at);
      gain.gain.setValueAtTime(0.0001, now + at);
      gain.gain.exponentialRampToValueAtTime(gainMax || 0.05, now + at + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, now + at + dur);
      osc.connect(gain).connect(ac.destination);
      osc.start(now + at);
      osc.stop(now + at + dur + 0.02);
    };
    if (name === 'seat_tap') tone(540, 0, 0.12, 'triangle', 0.04);
    if (name === 'arrive_tick') { tone(660, 0, 0.1, 'sine', 0.05); tone(880, 0.08, 0.12, 'sine', 0.04); }
    if (name === 'summon_chime') { tone(523.25, 0, 0.34, 'sine', 0.06); tone(659.25, 0.11, 0.34, 'sine', 0.05); }
    if (name === 'finale_burst') { tone(392, 0, 0.5, 'triangle', 0.06); tone(587.33, 0.1, 0.5, 'sine', 0.05); }
    if (name === 'whoosh') tone(220, 0, 0.4, 'sawtooth', 0.03);
    if (name === 'blocked_low') tone(110, 0, 0.5, 'square', 0.035);
  }

  /* ── 공통 ───────────────────────────────────────────────────────────── */
  function el(id) { return root.document ? root.document.getElementById(id) : null; }
  function text(node, value) { if (node) node.textContent = value; }
  function setAttr(node, name, value) { if (node) node.setAttribute(name, value); }

  function mmss(seconds) {
    if (seconds === null || seconds === undefined || Number.isNaN(Number(seconds))) return '—';
    const total = Math.max(0, Math.round(Number(seconds)));
    return `${String(Math.floor(total / 60)).padStart(2, '0')}:${String(total % 60).padStart(2, '0')}`;
  }

  function updateCmdStrip(snapshot, act) {
    const badge = el('mode-badge');
    if (badge) {
      badge.setAttribute('data-mode', act);
      let label = ACT_LABEL[act] || 'STANDBY';
      if (act === 'council') {
        const seats = snapshot ? snapshot.agents.filter(a => a.status !== 'idle').length : 0;
        const total = snapshot && snapshot.kind !== 'run' ? 1
          : ((snapshot && snapshot.studio && snapshot.studio.total) || seats || 4);
        const done = snapshot ? snapshot.agents.filter(a => a.status === 'ok').length : 0;
        label = `COUNCIL · ${done}/${total} 응답`;
      }
      if (act === 'finale') label = snapshot && snapshot.kind === 'run' ? 'FINALE · 회의록 아카이브' : 'DONE · 지시 완료';
      if (act === 'blocked') label = 'BLOCKED · 막힘';
      text(badge, label);
    }
    text(el('cmd-topic'), (snapshot && snapshot.topic) || '대기 중 — 다음 지시를 기다립니다');
    text(el('cmd-project'), (snapshot && snapshot.project) || 'kdp-coloring-studio');
    text(el('cmd-clock'), snapshot ? mmss(snapshot.elapsed) : '00:00');

    const stop = el('btn-stop');
    const cancellable = Boolean(snapshot && snapshot.phase === 'running' && snapshot.jobId);
    if (stop) stop.setAttribute('data-state', cancellable ? 'armed' : 'disabled');
    text(el('btn-stop-label'), cancellable ? String(snapshot.topic || 'STOP').slice(0, 14) : 'STOP');

    const coreMode = el('core-mode');
    if (coreMode) coreMode.textContent = act === 'council' ? 'COUNCIL' : act === 'exec' ? 'SOLO' : act.toUpperCase();
    text(el('core-topic'), (snapshot && snapshot.topic) || '안건 없음');
    let progress = '—';
    if (snapshot && snapshot.phase === 'running') {
      const total = snapshot.kind !== 'run' ? 1
        : ((snapshot.studio && snapshot.studio.total) || Math.max(1, snapshot.agents.filter(a => a.status !== 'idle').length || 1));
      const done = snapshot.agents.filter(a => a.status === 'ok').length;
      progress = `${done}/${total} 응답 · 경과 ${mmss(snapshot.elapsed)}`;
    } else if (snapshot && snapshot.phase === 'finished') {
      progress = snapshot.outcome === 'canceled' ? '중단됨' : `완료 · ${mmss(snapshot.elapsed)}`;
    } else if (act === 'blocked' && snapshot && snapshot.blockedLine) {
      progress = snapshot.blockedLine;
    }
    text(el('core-progress'), progress);
  }

  /* ── 인스펙터 ───────────────────────────────────────────────────────── */
  function openSeat(key) {
    state.selected = key;
    if (root.StageRoster) root.StageRoster.markSelected(key, root.document);
    setAttr(el('inspector'), 'data-open', '1');
    setAttr(el('inspector'), 'aria-hidden', 'false');
    setAttr(el('stage'), 'data-inspector', 'open');
    renderInspector();
    cue('seat_tap');
    if (key && key.startsWith('guest:')) renderGuest(key.slice(6));
    else loadDetail();
  }

  function close() {
    state.selected = null;
    setAttr(el('inspector'), 'data-open', '0');
    setAttr(el('inspector'), 'aria-hidden', 'true');
    setAttr(el('stage'), 'data-inspector', 'closed');
    if (root.StageRoster) root.StageRoster.markSelected('', root.document);
  }

  function selectedAgent() {
    if (!state.snapshot || !state.selected) return null;
    return state.snapshot.agents.find((a) => a.id === state.selected) || null;
  }

  function renderInspector() {
    const agent = selectedAgent();
    const snapshot = state.snapshot;
    if (!agent) {
      text(el('insp-name'), state.selected && state.selected.startsWith('guest:') ? '게스트' : '—');
      text(el('insp-model'), '—'); text(el('insp-state'), '—');
      text(el('insp-elapsed'), '—'); text(el('insp-chars'), '—');
      const answer = el('insp-answer');
      if (answer) answer.innerHTML = '<p class="insp-empty">좌석을 선택하세요.</p>';
      return;
    }
    const nameNode = el('insp-name');
    if (nameNode) nameNode.textContent = `${agent.label || agent.id} · ${agent.id}`;
    text(el('insp-model'), (agent.model || '—') + (agent.modelApplied === false ? ' (기본값)' : ''));
    text(el('insp-state'), STATE_LABEL[agent.status] || agent.status || '—');
    const seconds = agent.status === 'running' ? snapshot.elapsed : (agent.seconds !== undefined ? agent.seconds : null);
    text(el('insp-elapsed'), mmss(seconds));
    text(el('insp-chars'), agent.chars ? `${Number(agent.chars).toLocaleString('ko-KR')}자` : '—');

    const banner = el('insp-error');
    if (banner) {
      const hasError = agent.status === 'error' || agent.status === 'canceled';
      banner.hidden = !hasError;
      if (hasError) {
        text(el('insp-error-code'), agent.status === 'canceled' ? 'CANCELED' : 'ERR');
        text(el('insp-error-detail'), (agent.error || '사유 없음').split('\n')[0].slice(0, 160));
      }
    }

    const answer = el('insp-answer');
    if (answer) {
      const body = agent.answer || agent.streamTail || '';
      if (body) {
        answer.textContent = body;
      } else {
        answer.innerHTML = `<p class="insp-empty">${agent.status === 'running' ? '실행 중 — 아직 받은 본문이 없습니다.' : '본문이 없습니다.'}</p>`;
      }
    }

    const cancelBtn = el('insp-cancel');
    if (cancelBtn) cancelBtn.setAttribute('data-state', snapshot.phase === 'running' ? 'ready' : 'disabled');
    const retryBtn = el('insp-retry');
    if (retryBtn) retryBtn.disabled = !snapshot.jobId || state.busy;
  }

  async function loadDetail() {
    const snapshot = state.snapshot;
    if (!snapshot || !snapshot.jobId || !state.selected) return;
    const agent = selectedAgent();
    if (agent && agent.answer) return;            // 이미 전문이 있다
    try {
      let detail = null;
      if (api() && api().jobDetail) detail = await api().jobDetail(snapshot.jobId);
      else detail = await fetchJson(`/jobs/${encodeURIComponent(snapshot.jobId)}`);
      const job = (detail && (detail.job || detail)) || null;
      if (!job) return;
      const answers = job.answers || {};
      const errors = job.errors || {};
      for (const a of state.snapshot.agents) {
        if (answers[a.id]) a.answer = answers[a.id];
        if (!a.error && errors[a.id]) a.error = errors[a.id];
      }
      renderInspector();
    } catch (_) { /* 상세를 못 받아도 좌석 상태는 보인다 */ }
  }

  function renderGuest(guestId) {
    const raw = state.raw || {};
    const callers = Array.isArray(raw.callers) ? raw.callers : [];
    const caller = callers.find((c) => c.id === guestId);
    if (!caller) return;
    text(el('insp-name'), `${caller.name || guestId} · 게스트`);
    text(el('insp-model'), caller.role_label || caller.role || '—');
    text(el('insp-state'), { online: '접속 중', seen: '최근 접속', offline: '오프라인' }[root.StageRoster.guestState(caller)] || '—');
    text(el('insp-elapsed'), root.StageRoster.agoLabel(caller));
    text(el('insp-chars'), '—');
    const banner = el('insp-error');
    if (banner) banner.hidden = true;
    const answer = el('insp-answer');
    if (answer) answer.textContent = `${caller.name || guestId} — 게스트 AI\n마지막 동작: ${caller.last_action || '기록 없음'}\n접속: ${root.StageRoster.agoLabel(caller)}\n\n이 게스트가 마지막으로 쓴 보드 글은 [공유 보드] 탭에서 안건을 열어 확인할 수 있습니다.`;
    const cancelBtn = el('insp-cancel');
    if (cancelBtn) cancelBtn.setAttribute('data-state', 'disabled');
    const retryBtn = el('insp-retry');
    if (retryBtn) retryBtn.disabled = true;
  }

  /* ── 명령 ───────────────────────────────────────────────────────────── */
  async function cancelCurrent() {
    const snapshot = state.snapshot;
    if (!snapshot || !snapshot.jobId) return;
    state.busy = true;
    try {
      if (api() && api().cancel) await api().cancel(snapshot.jobId);
      else await fetchJson(`/jobs/${encodeURIComponent(snapshot.jobId)}/cancel`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
    } catch (_) { /* 실패는 다음 폴링에서 상태로 드러난다 */ }
    state.busy = false;
  }

  async function retrySelected() {
    const snapshot = state.snapshot;
    const agent = selectedAgent();
    if (!snapshot || !snapshot.jobId || !agent || state.busy) return;
    state.busy = true;
    try {
      let result = null;
      if (api() && api().retry) result = await api().retry({ jobId: snapshot.jobId, agent: agent.id });
      else result = { ok: false, code: 'no_bridge', detail: 'PC 앱에서만 재시도할 수 있습니다.' };
      if (result && result.ok === false) {
        const answer = el('insp-answer');
        if (answer) answer.textContent = `재시도 실패: ${result.detail || result.code}`;
      } else if (result && result.job_id) {
        const answer = el('insp-answer');
        if (answer) answer.textContent = `재시도 접수 — 새 작업 ${result.job_id}\n${result.note || ''}`;
      }
    } finally {
      state.busy = false;
      renderInspector();
    }
  }

  async function openArchive() {
    const snapshot = state.snapshot;
    if (api() && api().openArchive) return api().openArchive({ jobId: snapshot ? snapshot.jobId : '' });
    return { ok: false, code: 'no_bridge', detail: 'PC 앱에서 회의록 폴더를 열 수 있습니다.' };
  }

  /* ── 독 ─────────────────────────────────────────────────────────────── */
  function setDock(open, tab) {
    state.dockOpen = typeof open === 'boolean' ? open : !state.dockOpen;
    if (tab) state.dockTab = tab;
    setAttr(el('dock'), 'data-open', state.dockOpen ? '1' : '0');
    setAttr(el('dock'), 'data-tab', state.dockTab);
    setAttr(el('stage'), 'data-dock', state.dockOpen ? 'open' : 'closed');
    setAttr(el('btn-dock'), 'data-open', state.dockOpen ? '1' : '0');
    const tabs = root.document ? root.document.querySelectorAll('.dock-tab') : [];
    for (let i = 0; i < tabs.length; i += 1) {
      const isActive = tabs[i].getAttribute('data-tab') === state.dockTab;
      tabs[i].setAttribute('aria-selected', isActive ? 'true' : 'false');
    }
    ['log', 'board', 'jobs'].forEach((name) => {
      const panel = el(`panel-${name}`);
      if (panel) panel.hidden = name !== state.dockTab;
    });
    renderDock();
  }

  function eventLabel(event) {
    const agent = event.agent ? (state.snapshot ? (state.snapshot.agents.find(a => a.id === event.agent) || {}).label : '') || event.agent : '';
    switch (event.type) {
      case 'job.started': return ['작업 시작', '시작'];
      case 'agent.changed': return [agent, event.status === 'running' ? '작업 시작' : event.status === 'ok' ? '완료' : event.status];
      case 'agent.progress': return [agent, (event.tail || '').slice(-70)];
      case 'job.finished': return ['작업 완료', ''];
      case 'job.canceled': return ['작업 중단', ''];
      default: return [agent || '이벤트', event.type];
    }
  }

  function renderLog() {
    const list = el('log-list');
    if (!list || !state.raw) return;
    const snapshot = state.snapshot;
    const events = (snapshot && snapshot.events) || [];
    const timeline = (state.raw.timeline || []).slice(-40);
    const rows = [];
    for (const event of events.slice(-30)) {
      const [who, what] = eventLabel(event);
      rows.push({ type: event.type, at: event.at, who, what, status: event.status });
    }
    for (const entry of timeline) {
      rows.push({ type: `timeline.${entry.kind || 'system'}`, at: entry.at, who: entry.agent || 'system', what: entry.text || '' });
    }
    rows.sort((a, b) => String(a.at || '').localeCompare(String(b.at || '')));
    const tail = rows.slice(-40);
    const key = tail.map(r => `${r.at}|${r.type}|${r.what}`).join('~');
    if (key === state.lastLogKey) return;
    const fresh = state.lastLogKey && key.startsWith(state.lastLogKey) ? key.slice(state.lastLogKey.length) : '';
    state.lastLogKey = key;
    list.innerHTML = '';
    tail.forEach((row, index) => {
      const li = root.document.createElement('li');
      li.className = 'log-row';
      li.setAttribute('data-type', row.type);
      if (row.status) li.setAttribute('data-status', row.status);
      if (fresh && tail.length - 1 - index < 2) li.setAttribute('data-fresh', '1');
      const time = String(row.at || '').slice(11, 19) || '--:--';
      li.innerHTML = `<time>${time}</time><b></b><span></span>`;
      li.querySelector('b').textContent = row.who || '—';
      li.querySelector('span').textContent = row.what || '';
      list.appendChild(li);
    });
    if (list.lastElementChild) list.scrollTop = list.scrollHeight;
  }

  function formatLastMessage(last, maxLen = 80) {
    let raw = '';
    if (typeof last === 'string') {
      raw = last;
    } else if (last && typeof last === 'object') {
      raw = last.text || (last.author && (last.author.name || last.author.id)) || '';
    }
    const clean = String(raw || '').replace(/\s+/g, ' ').trim();
    if (!clean) return '—';
    return clean.length > maxLen ? `${clean.slice(0, maxLen - 1)}…` : clean;
  }

  function isBoardComposing() {
    if (!state.activeTopicId) return false;
    const doc = root.document;
    const area = el('board-reply-input');
    const focused = Boolean(doc && area && doc.activeElement === area);
    const hasDraft = Boolean((area && area.value.trim()) || (state.boardDrafts[state.activeTopicId] || '').trim());
    return focused || hasDraft;
  }

  function createBoardMessageRow(message) {
    const row = root.document.createElement('div');
    row.className = 'board-item';
    if (message && message.seq !== undefined) row.setAttribute('data-seq', String(message.seq));
    row.innerHTML = '<strong></strong><span></span>';
    row.querySelector('strong').textContent = `${(message.author && message.author.name) || '—'} · #${message.seq}`;
    row.querySelector('span').textContent = String(message.text || '').replace(/\n/g, ' ').slice(0, 240);
    return row;
  }

  async function syncActiveTopicMessages(topicId) {
    const host = el('board-list');
    if (!host || !topicId || state.activeTopicId !== topicId || state.boardRefreshing) return;
    state.boardRefreshing = true;
    let detail = null;
    try {
      if (api() && api().boardGet) detail = await api().boardGet(topicId);
      else detail = await fetchJson(`/api/board/${encodeURIComponent(topicId)}`);
    } catch (_) {
      detail = null;
    } finally {
      state.boardRefreshing = false;
    }
    if (state.activeTopicId !== topicId) return;
    const topic = detail && (detail.topic || detail);
    if (!topic) {
      state.boardRefreshPending = true;
      return;
    }
    const messagesBox = host.querySelector('.board-messages');
    if (!messagesBox) return;
    const prevScroll = host.scrollTop;
    const allMessages = Array.isArray(topic.messages) ? topic.messages : [];
    const fresh = allMessages.filter((m) => Number(m && m.seq) > state.boardLastMsgSeq);
    for (const message of fresh) {
      messagesBox.appendChild(createBoardMessageRow(message));
      const seq = Number(message.seq || 0);
      if (seq > state.boardLastMsgSeq) state.boardLastMsgSeq = seq;
    }
    const topicSeq = Number(topic.seq || 0);
    if (topicSeq > state.boardTopicSeq) state.boardTopicSeq = topicSeq;
    if (state.boardLastMsgSeq > state.boardTopicSeq) state.boardTopicSeq = state.boardLastMsgSeq;
    const meta = el('board-topic-meta');
    if (meta) meta.textContent = `${topic.id} · 글 ${allMessages.length}건`;
    state.boardRefreshPending = false;
    host.scrollTop = prevScroll;
  }

  function renderBoard() {
    const host = el('board-list');
    if (!host || !state.raw) return;
    const topics = ((state.raw.board || {}).topics || []).slice(0, 8);
    if (state.activeTopicId) {
      const summary = topics.find((t) => t.id === state.activeTopicId);
      const summarySeq = summary ? Number(summary.seq || 0) : 0;
      if (summarySeq > state.boardTopicSeq) {
        if (isBoardComposing()) {
          state.boardRefreshPending = true;
          syncActiveTopicMessages(state.activeTopicId);
        } else {
          syncActiveTopicMessages(state.activeTopicId);
        }
      }
      return;
    }
    if (!topics.length) {
      if (state.boardListKey !== '__empty__') {
        state.boardListKey = '__empty__';
        host.innerHTML = '<p class="board-empty">열린 안건이 없습니다.</p>';
      }
      return;
    }
    const listKey = topics
      .map((t) => `${t.id}|${t.title || ''}|${t.seq || 0}|${t.message_count || 0}|${formatLastMessage(t.last_message)}|${(t.invited || []).length}`)
      .join('~');
    if (listKey === state.boardListKey && host.children && host.children.length > 0) return;
    const prevScroll = host.scrollTop;
    state.boardListKey = listKey;
    host.innerHTML = '';
    for (const topic of topics) {
      const invited = (topic.invited || []).length ? `<span class="badge">초대 ${topic.invited.length}</span>` : '';
      const item = root.document.createElement('button');
      item.type = 'button';
      item.className = 'board-item';
      item.setAttribute('data-topic', topic.id);
      item.innerHTML = `<strong></strong><span></span>${invited}`;
      item.querySelector('strong').textContent = topic.title || topic.id;
      item.querySelector('span').textContent = `${formatLastMessage(topic.last_message)} · 글 ${topic.message_count || 0}`;
      item.addEventListener('click', () => openTopic(topic.id));
      host.appendChild(item);
    }
    host.scrollTop = prevScroll;
  }

  async function openTopic(topicId) {
    const host = el('board-list');
    if (!host || !topicId) return;
    state.activeTopicId = topicId;
    state.boardListKey = '';
    state.boardRefreshPending = false;
    let detail = null;
    try {
      if (api() && api().boardGet) detail = await api().boardGet(topicId);
      else detail = await fetchJson(`/api/board/${encodeURIComponent(topicId)}`);
    } catch (_) { detail = null; }
    if (state.activeTopicId !== topicId) return;
    const topic = detail && (detail.topic || detail);
    if (!topic) {
      state.activeTopicId = null;
      renderBoard();
      return;
    }
    host.innerHTML = '';
    const back = root.document.createElement('button');
    back.type = 'button';
    back.className = 'job-item';
    back.innerHTML = '<strong>← 목록으로</strong><span>안건 목록</span>';
    back.addEventListener('click', () => {
      state.activeTopicId = null;
      state.boardListKey = '';
      state.boardTopicSeq = 0;
      state.boardLastMsgSeq = 0;
      state.boardRefreshPending = false;
      renderBoard();
    });
    host.appendChild(back);

    const head = root.document.createElement('div');
    head.className = 'board-item';
    head.innerHTML = '<strong></strong><span id="board-topic-meta"></span>';
    head.querySelector('strong').textContent = topic.title || topicId;
    const allMessages = Array.isArray(topic.messages) ? topic.messages : [];
    head.querySelector('#board-topic-meta').textContent = `${topic.id} · 글 ${allMessages.length}건`;
    host.appendChild(head);

    const messagesBox = root.document.createElement('div');
    messagesBox.className = 'board-messages';
    let lastMsgSeq = 0;
    for (const message of allMessages.slice(-8)) {
      messagesBox.appendChild(createBoardMessageRow(message));
      const seq = Number(message && message.seq) || 0;
      if (seq > lastMsgSeq) lastMsgSeq = seq;
    }
    state.boardLastMsgSeq = lastMsgSeq;
    state.boardTopicSeq = Math.max(Number(topic.seq || 0), lastMsgSeq);
    host.appendChild(messagesBox);

    const form = root.document.createElement('div');
    form.className = 'job-item board-reply-form';
    form.innerHTML = '<strong>답글</strong>';
    const area = root.document.createElement('textarea');
    area.id = 'board-reply-input';
    area.rows = 2;
    area.placeholder = 'PC 명의로 답글…';
    area.value = state.boardDrafts[topicId] || '';
    area.style.cssText = 'width:100%;margin-top:4px;background:rgba(4,14,20,.9);color:#e6f2f4;border:1px solid rgba(79,243,224,.3);border-radius:6px;padding:6px;font:inherit;';
    area.addEventListener('input', () => {
      state.boardDrafts[topicId] = area.value;
    });
    area.addEventListener('blur', () => {
      if (!isBoardComposing() && state.boardRefreshPending) {
        syncActiveTopicMessages(topicId);
      }
    });
    const statusEl = root.document.createElement('span');
    statusEl.id = 'board-reply-status';
    statusEl.className = 'board-reply-status';
    const send = root.document.createElement('button');
    send.type = 'button';
    send.className = 'insp-btn';
    send.textContent = '보내기';
    send.style.marginTop = '6px';
    send.addEventListener('click', async () => {
      const body = area.value.trim();
      if (!body) return;
      send.disabled = true;
      statusEl.textContent = '';
      let result = null;
      try {
        if (api() && api().boardReply) result = await api().boardReply({ topicId, text: body });
        else result = { ok: false, code: 'no_bridge', detail: 'PC 앱에서만 답글을 달 수 있습니다.' };
      } catch (err) {
        result = { ok: false, code: 'error', detail: (err && err.message) || '전송 실패' };
      } finally {
        send.disabled = false;
      }
      if (!result || result.ok === false) {
        statusEl.textContent = `실패: ${(result && (result.detail || result.code)) || '알 수 없는 오류'}`;
        return;
      }
      delete state.boardDrafts[topicId];
      area.value = '';
      statusEl.textContent = '';
      await syncActiveTopicMessages(topicId);
    });
    form.appendChild(area);
    form.appendChild(statusEl);
    form.appendChild(send);
    host.appendChild(form);
  }

  function renderJobs() {
    const host = el('jobs-list');
    if (!host || !state.raw) return;
    const jobs = (state.raw.jobs || []).slice(0, 20);
    if (!jobs.length) {
      host.innerHTML = '<p class="jobs-empty">최근 작업이 없습니다.</p>';
      return;
    }
    host.innerHTML = '';
    for (const job of jobs) {
      const item = root.document.createElement('button');
      item.type = 'button';
      item.className = 'job-item';
      item.innerHTML = '<strong></strong><span></span>';
      item.querySelector('strong').textContent = `${job.kind_label || job.kind} · ${job.topic || job.job_id}`;
      const ok = job.ok_count !== undefined ? `${job.ok_count}/${job.agent_count || 0} 성공` : '';
      item.querySelector('span').textContent = `${job.job_id} · ${job.status} ${ok} · ${mmss(job.elapsed)}`;
      item.addEventListener('click', () => {
        if (root.MungchiStage) root.MungchiStage.setPinnedJob(job.job_id);
        setDock(false);
      });
      host.appendChild(item);
    }
  }

  function renderDock() {
    if (!state.dockOpen) return;
    if (state.dockTab === 'log') renderLog();
    else if (state.dockTab === 'board') renderBoard();
    else renderJobs();
    const snapshot = state.snapshot;
    let hint = '대기 중';
    if (snapshot && snapshot.phase === 'running') hint = `${snapshot.topic || ''} · ${mmss(snapshot.elapsed)}`;
    else if (snapshot && snapshot.phase === 'finished') hint = `마지막 작업 · ${snapshot.jobId}`;
    text(el('dock-hint'), hint);
  }

  /* ── 키보드·버튼 배선 ───────────────────────────────────────────────── */
  function bind(getSnapshot, handlers) {
    const doc = root.document;
    if (!doc) return;
    if (doc.getElementById('insp-close')) doc.getElementById('insp-close').addEventListener('click', close);
    if (doc.getElementById('insp-cancel')) doc.getElementById('insp-cancel').addEventListener('click', cancelCurrent);
    if (doc.getElementById('insp-retry')) doc.getElementById('insp-retry').addEventListener('click', retrySelected);
    if (doc.getElementById('btn-stop')) doc.getElementById('btn-stop').addEventListener('click', cancelCurrent);
    if (doc.getElementById('btn-dock')) doc.getElementById('btn-dock').addEventListener('click', () => setDock());
    if (doc.getElementById('btn-pin')) doc.getElementById('btn-pin').addEventListener('click', () => handlers && handlers.onLive && handlers.onLive());
    if (doc.getElementById('btn-full')) doc.getElementById('btn-full').addEventListener('click', () => {
      const rootEl = doc.documentElement;
      if (!doc.fullscreenElement) rootEl.requestFullscreen && rootEl.requestFullscreen();
      else doc.exitFullscreen && doc.exitFullscreen();
    });
    if (doc.getElementById('btn-sound')) doc.getElementById('btn-sound').addEventListener('click', toggleSound);
    const tabs = doc.querySelectorAll('.dock-tab');
    for (let i = 0; i < tabs.length; i += 1) {
      tabs[i].addEventListener('click', () => setDock(true, tabs[i].getAttribute('data-tab')));
    }

    doc.addEventListener('pointerdown', () => {
      unlockAudio();
      if (state.muted) return;
      cue('seat_tap');
    }, { passive: true });

    doc.addEventListener('keydown', (event) => {
      const tag = (event.target && event.target.tagName) || '';
      if (tag === 'TEXTAREA' || tag === 'INPUT') return;
      if (event.key === 'Escape') { close(); setDock(false); return; }
      if (event.key >= '1' && event.key <= '5' && root.StageRoster) {
        const key = root.StageRoster.seatKeyByIndex(Number(event.key) - 1);
        if (key) openSeat(key);
        return;
      }
      if (event.key === 'm' || event.key === 'M') { toggleSound(); return; }
      if (event.key === 'f' || event.key === 'F') {
        const rootEl = doc.documentElement;
        if (!doc.fullscreenElement) rootEl.requestFullscreen && rootEl.requestFullscreen();
        else doc.exitFullscreen && doc.exitFullscreen();
        return;
      }
      if (event.key === ' ') {
        event.preventDefault();
        const stage = el('stage');
        const paused = stage.getAttribute('data-paused') === '1' ? '0' : '1';
        stage.setAttribute('data-paused', paused);
      }
    });
  }

  function toggleSound() {
    state.muted = !state.muted;
    const btn = el('btn-sound');
    if (btn) {
      btn.setAttribute('data-on', state.muted ? '0' : '1');
      btn.setAttribute('aria-pressed', state.muted ? 'false' : 'true');
      btn.textContent = state.muted ? '🔇' : '🔊';
    }
    if (!state.muted) { unlockAudio(); cue('arrive_tick'); }
    setAttr(el('stage'), 'data-muted', state.muted ? '1' : '0');
  }

  function render(snapshot, raw, act) {
    state.snapshot = snapshot;
    state.raw = raw;
    updateCmdStrip(snapshot, act);
    if (state.selected && !state.selected.startsWith('guest:')) renderInspector();
    renderDock();
  }

  root.StageConsole = {
    init: bind, render, openSeat, close, setDock, cue, toggleSound,
    openTopic, openArchive, renderInspector, renderBoard, formatLastMessage,
    get selected() { return state.selected; },
    get dockTab() { return state.dockTab; },
    _state: state
  };
})(typeof window !== 'undefined' ? window : globalThis);
