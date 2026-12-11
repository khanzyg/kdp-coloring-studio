/* ============================================================================
   bubbles.js — 무대 V3 대형 말풍선 HUD
   · 3D 좌표(world3d.js)를 화면에 투영한 앵커 위에 HTML 글라스 카드를 띄운다.
   · 폭 260~340px, 본문 14~15px / 줄간격 1.45 — 5줄까지 선명하게 읽힌다.
   · 좌/우/중앙 3레인 + 높이 충돌 회피로 5개가 겹치지 않는다.
   · 클릭하면 우측 콘솔의 해당 좌석 상세로 포커스한다.
   ========================================================================== */
(function (root) {
  'use strict';

  const LANE = {
    codex: 'L', claude: 'L', mungchi: 'C', gemini: 'R', grok: 'R',
    muse: 'L', 'ai-a30f': 'R'
  };
  const ORDER = ['codex', 'claude', 'mungchi', 'gemini', 'grok', 'muse', 'ai-a30f'];
  const NAME = {
    codex: 'CODEX · 코덱스', claude: 'CLAUDE · 클로드', mungchi: 'MUNGHI · 뭉치',
    gemini: 'GEMINI · 제미나이', grok: 'GROK · 그록', muse: 'MUSE · 뮤즈',
    'ai-a30f': 'KEYRING · 키링'
  };
  const COLOR = {
    codex: '#2dd4a7', claude: '#fb923c', mungchi: '#38bdf8',
    gemini: '#7c9dff', grok: '#c084fc', muse: '#ff7ac8', 'ai-a30f': '#ffd166'
  };
  const STATE_LABEL = {
    idle: '대기', pending: '대기', running: '작업 중', ok: '완료',
    error: '오류', canceled: '중단', blocked: '막힘'
  };
  const FALLBACK_IDLE = {
    codex: ['조항과 범위를 한 줄씩 맞춰 두겠습니다.', '검수 기준을 먼저 고정해 둡니다.'],
    claude: ['순서를 잡고 전체를 고르게 잇겠습니다.', '안건 순서를 하나씩 세고 있습니다.'],
    mungchi: ['다음 지시를 기다립니다. 준비되어 있습니다.', '흐름이 끊기지 않게 박자를 재고 있습니다.'],
    gemini: ['색과 여백의 비율을 먼저 읽습니다.', '가장자리 여백부터 확인하겠습니다.'],
    grok: ['익숙한 선택 옆의 빈칸을 집어 보겠습니다.', '각도를 조금 비틀어 보겠습니다.']
  };
  const CAST_LABEL = {
    codex: 'CODEX · 코덱스', claude: 'CLAUDE · 클로드', mungchi: 'MUNGHI · 뭉치',
    gemini: 'GEMINI · 제미나이', grok: 'GROK · 그록'
  };
  const MAX_CHARS = 210;

  const state = {
    layer: null, opts: {},
    nodes: new Map(), anchors: new Map(), cast: null,
    act: 'idle', agents: [], ambientAt: {},
    lastLayout: 0, lastW: 0, lastH: 0, raf: 0, dirty: true
  };

  function isGuest(id) { return id === 'muse' || id === 'ai-a30f'; }

  function ensureNode(id) {
    let node = state.nodes.get(id);
    if (node) return node;
    const layer = state.layer;
    if (!layer) return null;
    const el = layer.ownerDocument.createElement('div');
    el.className = 'ab-bubble';
    el.setAttribute('data-agent', id);
    el.setAttribute('data-show', '0');
    el.setAttribute('data-status', 'idle');
    el.style.setProperty('--ac', COLOR[id] || '#38bdf8');
    el.innerHTML = '<div class="ab-head"><span class="ab-name"></span><span class="ab-state"></span>'
      + '<span class="ab-model"></span></div><p class="ab-text"></p><i class="ab-tail"></i>';
    const nameEl = el.querySelector('.ab-name');
    nameEl.textContent = NAME[id] || id;
    const anchor = layer.ownerDocument.createElement('i');
    anchor.className = 'ab-anchor';
    anchor.style.setProperty('--ac', COLOR[id] || '#38bdf8');
    anchor.setAttribute('data-agent', id);
    anchor.style.opacity = '0';
    layer.appendChild(anchor);
    layer.appendChild(el);
    el.addEventListener('click', () => {
      if (state.opts.onFocus) state.opts.onFocus(id);
    });
    el.addEventListener('keydown', (event) => {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        if (state.opts.onFocus) state.opts.onFocus(id);
      }
    });
    el.tabIndex = 0;
    el.setAttribute('role', 'button');
    node = { el, anchor, lastText: '', lastState: '', lastModel: '', lastShow: false, x: -9999, y: -9999, w: 300, h: 80 };
    state.nodes.set(id, node);
    return node;
  }

  function setCast(cast) {
    state.cast = cast && cast.lines ? cast : null;
    state.dirty = true;
  }

  function castIdleLine(id, now) {
    const lines = state.cast && state.cast.lines && state.cast.lines.idle && state.cast.lines.idle[id];
    const pool = Array.isArray(lines) && lines.length ? lines : (FALLBACK_IDLE[id] || []);
    if (!pool.length) return '';
    const tick = Math.floor(now / 7000);
    return pool[tick % pool.length];
  }

  function clip(text) {
    let out = String(text || '').replace(/\s+/g, ' ').trim();
    if (out.length <= MAX_CHARS) return out;
    return '…' + out.slice(-MAX_CHARS);
  }

  function textFor(agent, act, now) {
    if (!agent) return '';
    if (agent.status === 'running') {
      const tail = clip(agent.streamTail || agent.bubble || '');
      return tail || '작업 중 — 응답을 기다리는 중입니다.';
    }
    if (agent.status === 'error' || agent.status === 'canceled') {
      const err = String(agent.error || agent.bubble || '').split('\n')[0].trim();
      return clip(err || '응답이 막혔습니다. 우측 콘솔에서 사유를 확인하세요.');
    }
    if (agent.status === 'ok') {
      return clip(agent.bubble || agent.answer || '완료했습니다.');
    }
    // IDLE·EXEC 에서 말이 없는 좌석은 대본의 짧은 대기 대사로 무대를 살린다.
    if (act === 'idle') return clip(castIdleLine(agent.id, now));
    return '';
  }

  function setAnchors(map) {
    if (!map) return;
    let moved = false;
    for (const id of Object.keys(map)) {
      const next = map[id];
      const prev = state.anchors.get(id);
      state.anchors.set(id, next);
      if (!prev || Math.abs(prev.x - next.x) > 1.5 || Math.abs(prev.y - next.y) > 1.5
          || prev.visible !== next.visible) moved = true;
    }
    if (moved) state.dirty = true;
  }

  function update(payload) {
    const p = payload || {};
    state.act = p.act || 'idle';
    state.agents = Array.isArray(p.agents) ? p.agents : [];
    state.dirty = true;
    if (!state.layer) return;
    const now = Date.now();
    const byId = new Map(state.agents.map((a) => [a.id, a]));
    for (const id of ORDER) {
      const node = ensureNode(id);
      if (!node) continue;
      const guest = isGuest(id);
      const agent = byId.get(id) || (guest ? { id, status: 'idle' } : null);
      if (!agent) { hide(node); continue; }
      let text = textFor(agent, state.act, now);
      // 게스트는 실제 발언이 있을 때만 띄운다(지어낸 대사 금지).
      if (guest && !agent.bubble && !agent.streamTail && agent.status === 'idle') text = '';
      const status = agent.status || 'idle';
      const model = agent.model || '';
      if (node.lastText !== text) { node.el.querySelector('.ab-text').textContent = text; node.lastText = text; }
      if (node.lastState !== status) {
        node.el.setAttribute('data-status', status);
        node.el.querySelector('.ab-state').textContent = STATE_LABEL[status] || status;
        node.lastState = status;
      }
      if (node.lastModel !== model) {
        node.el.querySelector('.ab-model').textContent = model;
        node.lastModel = model;
      }
      if (!text) { hide(node); continue; }
      node.el.setAttribute('data-show', '1');
      node.el.setAttribute('data-lines', text.length < 46 ? 'short' : 'long');
      node.el.setAttribute('aria-label', `${NAME[id]} 말풍선 — ${text}`);
      node.lastShow = true;
    }
    state.dirty = true;
    schedule();
  }

  function hide(node) {
    if (!node) return;
    node.el.setAttribute('data-show', '0');
    node.anchor.style.opacity = '0';
    node.lastShow = false;
    node.lastText = '';
  }

  function laneOf(id) { return LANE[id] || 'C'; }

  function layout() {
    const layer = state.layer;
    if (!layer) return;
    const W = layer.clientWidth || 0;
    const H = layer.clientHeight || 0;
    if (W < 40 || H < 40) return;
    const margin = 10;
    const topMargin = 56;      // 우상단 카메라 프리셋과 겹치지 않게
    const gap = 9;
    const bottomReserve = 104;     // 하단 안건 바(≈64px)를 가리지 않는다
    const items = [];
    const bw = W < 900 ? 264 : (W < 1100 ? 288 : 322);
    for (const id of ORDER) {
      const node = state.nodes.get(id);
      if (!node || node.el.getAttribute('data-show') !== '1') continue;
      const a = state.anchors.get(id);
      if (!a || !a.visible) { node.el.setAttribute('data-show', '0'); node.anchor.style.opacity = '0'; continue; }
      if (Number(node.el.style.width.replace('px', '')) !== bw) node.el.style.width = `${bw}px`;
      const w = node.el.offsetWidth || bw;
      const h = node.el.offsetHeight || 90;
      node.w = w; node.h = h;
      items.push({ id, node, a, w, h, lane: laneOf(id) });
    }
    if (!items.length) return;

    const laneL = items.filter((i) => i.lane === 'L');
    const laneR = items.filter((i) => i.lane === 'R');
    const laneC = items.filter((i) => i.lane === 'C');
    const LEFT_X = margin + 6;
    const RIGHT_X = W - margin - 6;

    function place(item, x) {
      const node = item.node;
      const a = item.a;
      let top = a.y - item.h - 30;
      let flip = 0;
      if (top < topMargin) {
        const below = a.y + 34;
        if (below + item.h <= H - bottomReserve) { top = Math.max(topMargin, below); flip = 1; }
      }
      top = Math.max(topMargin, Math.min(top, H - item.h - bottomReserve));
      node._x = x; node._y = top; node._flip = flip;
    }

    for (const item of laneL) place(item, LEFT_X + (item.id === 'claude' ? 12 : 0));
    for (const item of laneR) place(item, RIGHT_X - item.w - (item.id === 'gemini' ? 12 : 0));
    for (const item of laneC) place(item, W / 2 - item.w / 2);

    // 같은 레인 안에서 위→아래로 겹침을 밀어낸다.
    function resolveLane(list) {
      list.sort((a, b) => (a.node._y - b.node._y) || (a.a.x - b.a.x));
      for (let i = 0; i < list.length; i += 1) {
        for (let j = 0; j < i; j += 1) {
          const prev = list[j];
          if (list[i].node._x + list[i].w <= prev.node._x || list[i].node._x >= prev.node._x + prev.w) continue;
          if (list[i].node._y < prev.node._y + prev.h + gap) {
            list[i].node._y = prev.node._y + prev.h + gap;
          }
        }
      }
      // 바닥을 넘으면 레인 전체를 위로 밀어 올린다(같은 y로 겹쳐 쌓지 않는다).
      if (!list.length) return;
      const last = list[list.length - 1];
      const overflow = (last.node._y + last.h) - (H - bottomReserve);
      if (overflow > 0) {
        for (const it of list) it.node._y = Math.max(topMargin, it.node._y - overflow);
      }
    }
    resolveLane(laneL);
    resolveLane(laneR);
    resolveLane(laneC);

    // 중앙 레인은 좌/우 레인이 차지한 폭 사이로 밀어 넣는다.
    if (laneC.length) {
      const leftRight = laneL.reduce((max, i) => Math.max(max, i.node._x + i.w), 0);
      const rightLeft = laneR.reduce((min, i) => Math.min(min, i.node._x), W);
      const minX = leftRight ? leftRight + gap : margin;
      const maxX = rightLeft < W ? rightLeft - gap - laneC[0].w : W - margin - laneC[0].w;
      if (maxX >= minX) {
        for (const item of laneC) item.node._x = Math.max(minX, Math.min(item.node._x, maxX));
      } else {
        // 좌우 레인 사이에 폭이 없으면 중앙 말풍선은 '아래 줄'로 내린다(겹침 방지).
        const sideBottom = laneL.concat(laneR).reduce((m, i) => Math.max(m, i.node._y + i.h), 0);
        for (const item of laneC) {
          item.node._x = Math.max(margin, Math.min(W - item.w - margin, W / 2 - item.w / 2));
          item.node._y = Math.max(sideBottom + gap, H - item.h - bottomReserve);
          item.node._y = Math.min(item.node._y, H - item.h - bottomReserve);
        }
      }
    }

    // 최종 겹침 정리 — 공간이 모자라면 우선순위(작업 중/오류 > 완료 > 대기)가 낮은 카드를 접는다.
    function rectOverlap(a, b) {
      const ox = Math.min(a.node._x + a.w, b.node._x + b.w) - Math.max(a.node._x, b.node._x);
      const oy = Math.min(a.node._y + a.h, b.node._y + b.h) - Math.max(a.node._y, b.node._y);
      return ox > 2 && oy > 2;
    }
    const byId = new Map(state.agents.map((a) => [a.id, a]));
    function priority(item) {
      const a = byId.get(item.id);
      const s = a ? a.status : 'idle';
      if (s === 'running' || s === 'error') return 0;
      if (s === 'ok') return 1;
      return 2;
    }
    items.sort((a, b) => priority(a) - priority(b));
    const kept = [];
    for (const item of items) {
      if (kept.some((k) => rectOverlap(k, item))) {
        item.node.el.setAttribute('data-show', '0');
        item.node.anchor.style.opacity = '0';
        item.hidden = true;
      } else {
        kept.push(item);
      }
    }
    const visible = kept.filter((i) => !i.hidden);

    // 최종 적용 + 꼬리/앵커 점
    for (const item of visible) {
      const node = item.node;
      const x = Math.round(node._x);
      const y = Math.round(node._y);
      if (x !== node.x || y !== node.y) {
        node.el.style.transform = `translate3d(${x}px, ${y}px, 0)`;
        node.x = x; node.y = y;
      }
      node.el.setAttribute('data-flip', node._flip ? '1' : '0');
      const tail = node.el.querySelector('.ab-tail');
      if (tail) {
        const tx = Math.max(20, Math.min(item.w - 20, item.a.x - x));
        tail.style.left = `${tx}px`;
      }
      node.anchor.style.transform = `translate3d(${Math.round(item.a.x)}px, ${Math.round(item.a.y)}px, 0)`;
      node.anchor.style.opacity = '0.9';
    }
  }

  function tick() {
    state.raf = 0;
    if (!state.layer) return;
    const now = performance.now();
    const W = state.layer.clientWidth;
    const H = state.layer.clientHeight;
    if (state.dirty || W !== state.lastW || H !== state.lastH || now - state.lastLayout > 400) {
      state.lastW = W; state.lastH = H; state.lastLayout = now; state.dirty = false;
      layout();
    }
    state.raf = root.requestAnimationFrame(tick);
  }

  function schedule() {
    if (!state.raf) state.raf = root.requestAnimationFrame(tick);
  }

  function init(layer, opts) {
    state.layer = layer;
    state.opts = opts || {};
    for (const id of ORDER) ensureNode(id);
    schedule();
    return true;
  }

  function setVisible(on) {
    if (!state.layer) return;
    state.layer.style.display = on ? '' : 'none';
  }

  root.StageBubbles = {
    init, update, setCast, setAnchors, setVisible, layout,
    get _state() { return state; }
  };

  // 대본(cast.json)은 file:// 에서 fetch 가 막힐 수 있으므로 조용히 시도한다.
  try {
    if (root.fetch) {
      root.fetch('./cast.json', { cache: 'no-store' })
        .then((r) => (r.ok ? r.json() : null))
        .then((json) => { if (json) setCast(json); })
        .catch(() => {});
    }
  } catch (_) { /* 대본 없이도 기본 대사로 돈다 */ }
})(typeof window !== 'undefined' ? window : globalThis);
