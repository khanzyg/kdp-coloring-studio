/* ============================================================================
   roster.js — 상시 5석 + 게스트(뮤즈·키링) 렌더
   DOM 은 index.html 의 정적 마크업을 그대로 쓴다(계약 §2.3). 여기서는 값만 채운다.
   ========================================================================== */
(function (root) {
  'use strict';

  const GUEST_LABELS = { muse: 'MUSE · 뮤즈', 'ai-a30f': 'KEYRING · 키링' };
  const GUEST_ORDER = ['muse', 'ai-a30f'];
  const SEAT_KEYS = ['codex', 'claude', 'mungchi', 'gemini', 'grok'];

  function mmss(seconds) {
    if (seconds === null || seconds === undefined || Number.isNaN(Number(seconds))) return '—';
    const total = Math.max(0, Math.round(Number(seconds)));
    const m = Math.floor(total / 60);
    const s = total % 60;
    return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
  }

  function charsLabel(chars) {
    if (!chars || Number(chars) <= 0) return '—';
    return `${Number(chars).toLocaleString('ko-KR')}자`;
  }

  function seatElements(doc) {
    const nodes = doc.querySelectorAll('#seats .seat');
    const map = new Map();
    for (let i = 0; i < nodes.length; i += 1) {
      map.set(nodes[i].getAttribute('data-agent'), nodes[i]);
    }
    return map;
  }

  function bubbleText(agent) {
    if (!agent) return '';
    let text = '';
    if (agent.status === 'running' && agent.streamTail) text = agent.streamTail.slice(-90);
    else if (agent.status === 'error' || agent.status === 'canceled') {
      text = (agent.error || '응답이 막혔습니다').split('\n')[0];
    } else text = agent.bubble || '';
    text = String(text).trim();
    // 말줄임표·점만 있는 껍데기 말풍선은 띄우지 않는다(빈 상자를 보여 주지 않는다).
    if (text.replace(/[….…\s]/g, '').length < 2) return '';
    return text.slice(0, 90);
  }

  function renderSeats(snapshot, doc) {
    const document = doc || root.document;
    if (!document || !snapshot) return;
    const seats = seatElements(document);
    const byKey = new Map();
    for (const agent of snapshot.agents) byKey.set(agent.id, agent);

    let speaker = null;
    for (const agent of snapshot.agents) {
      if (agent.status === 'running') { speaker = agent.id; break; }
    }

    for (const key of SEAT_KEYS) {
      const el = seats.get(key);
      if (!el) continue;
      const agent = byKey.get(key) || { id: key, status: 'idle' };
      const status = agent.status || 'idle';
      const useFocusClock = agent.jobId === undefined || agent.jobId === snapshot.jobId;
      const jobElapsed = agent.jobElapsed ?? (useFocusClock ? snapshot.elapsed : null);
      const jobTimeout = agent.jobTimeout ?? (useFocusClock ? snapshot.timeout : null);
      el.setAttribute('data-state', status);
      el.setAttribute('data-speaking', status === 'running' && key === speaker ? '1' : '0');

      const modelEl = el.querySelector('[data-model]');
      if (modelEl) {
        const model = agent.model || '';
        modelEl.textContent = model || '—';
        modelEl.setAttribute('title', model || '모델 정보 없음');
      }
      const elapsedEl = el.querySelector('[data-elapsed]');
      if (elapsedEl) {
        const seconds = status === 'running' ? jobElapsed : agent.seconds;
        elapsedEl.textContent = mmss(seconds);
      }
      const charsEl = el.querySelector('[data-chars]');
      if (charsEl) charsEl.textContent = charsLabel(agent.chars);

      const bar = el.querySelector('.seat-bar i');
      if (bar) {
        const limit = Number(jobTimeout) || 0;
        const ratio = status === 'running' && limit > 0
          ? Math.max(0, Math.min(100, (Number(jobElapsed) || 0) / limit * 100))
          : (status === 'ok' ? 100 : 0);
        bar.style.setProperty('--fill', `${ratio.toFixed(1)}%`);
        bar.parentElement.setAttribute('title', '경과/제한');
      }

      const bubble = el.querySelector('.seat-bubble');
      if (bubble) {
        const text = bubbleText(agent);
        if (text) {
          bubble.textContent = text;
          bubble.setAttribute('data-show', '1');
        } else {
          bubble.textContent = '';
          bubble.setAttribute('data-show', '0');
        }
      }
    }
    return speaker;
  }

  function guestState(caller, nowMs) {
    if (!caller || caller.enabled === false) return 'offline';
    const seen = Number(caller.last_seen_ago);
    const state = String(caller.state || '');
    if (state === 'online' || (Number.isFinite(seen) && seen <= 120 && caller.online)) return 'online';
    if (state === 'seen' || (Number.isFinite(seen) && seen > 120)) return 'seen';
    return 'offline';
  }

  function agoLabel(caller) {
    const seen = Number(caller && caller.last_seen_ago);
    if (!Number.isFinite(seen)) return '기록 없음';
    if (seen < 5) return '지금 접속';
    if (seen < 120) return `${Math.round(seen)}초 전 접속`;
    const minutes = Math.round(seen / 60);
    if (minutes < 60) return `${minutes}분 전 접속`;
    return `${Math.round(minutes / 60)}시간 전 접속`;
  }

  function renderGuests(callers, doc, nowMs) {
    const document = doc || root.document;
    if (!document) return;
    const strip = document.getElementById('guest-strip');
    if (!strip) return;
    const list = Array.isArray(callers) ? callers : [];
    const byId = new Map(list.map((c) => [c.id, c]));
    const known = new Set(GUEST_ORDER);
    const existing = new Map();
    const existingNodes = strip.querySelectorAll ? strip.querySelectorAll('.guest-chip') : [];
    for (let i = 0; i < existingNodes.length; i += 1) {
      const gid = existingNodes[i].getAttribute && existingNodes[i].getAttribute('data-guest');
      if (gid && !existing.has(gid)) existing.set(gid, existingNodes[i]);
    }

    for (const id of GUEST_ORDER) {
      const chip = existing.get(id) || (strip.querySelector ? strip.querySelector(`.guest-chip[data-guest="${id}"]`) : null);
      if (!chip) continue;
      const caller = byId.get(id);
      const state = guestState(caller, nowMs);
      chip.setAttribute('data-state', state);
      const name = chip.querySelector('.guest-name');
      if (name) name.textContent = (caller && caller.name === 'MUSE') ? GUEST_LABELS.muse
        : (caller && caller.name === 'KEYRING') ? GUEST_LABELS['ai-a30f']
        : (GUEST_LABELS[id] || id);
      const ago = chip.querySelector('.guest-ago');
      if (ago) ago.textContent = caller ? agoLabel(caller) : '등록 안 됨';
      chip.setAttribute('title', caller ? `${caller.name || id} · ${caller.role_label || caller.role || ''}` : '명부에 없음');
    }

    // 명부에 새로 온 게스트도 같은 마크업으로 붙인다(같은 data-guest 칩은 재사용 — 멱등).
    for (const caller of list) {
      if (!caller || !caller.id || known.has(caller.id)) continue;
      if (caller.role === 'exec' && caller.id === 'mungchi') continue;
      known.add(caller.id);
      let chip = existing.get(caller.id);
      if (!chip) {
        chip = document.createElement('button');
        chip.type = 'button';
        chip.className = 'guest-chip';
        chip.setAttribute('data-guest', caller.id);
        chip.setAttribute('data-slotted', '0');
        chip.innerHTML = '<span class="guest-ramp"></span><span class="guest-name"></span><span class="guest-ago"></span>';
        strip.appendChild(chip);
        existing.set(caller.id, chip);
      }
      const nameEl = chip.querySelector('.guest-name');
      if (nameEl) nameEl.textContent = caller.name || caller.id;
      const agoEl = chip.querySelector('.guest-ago');
      if (agoEl) agoEl.textContent = agoLabel(caller);
      chip.setAttribute('data-state', guestState(caller, nowMs));
      chip.setAttribute('title', `${caller.name || caller.id} · ${caller.role_label || caller.role || ''}`);
    }
  }

  function findGuestChip(target, boundary) {
    if (!target) return null;
    if (typeof target.closest === 'function') {
      const found = target.closest('.guest-chip');
      if (found) return found;
    }
    let cur = target;
    while (cur && cur !== boundary) {
      if (cur.getAttribute && cur.getAttribute('data-guest')) return cur;
      cur = cur.parentNode || cur.parentElement || null;
    }
    return null;
  }

  function bindSeats(handler, doc) {
    const document = doc || root.document;
    if (!document) return;
    const seats = document.querySelectorAll('#seats .seat');
    for (let i = 0; i < seats.length; i += 1) {
      const el = seats[i];
      el.addEventListener('click', () => handler(el.getAttribute('data-agent')));
      el.addEventListener('keydown', (event) => {
        if (event.key === 'Enter' || event.key === ' ') {
          event.preventDefault();
          handler(el.getAttribute('data-agent'));
        }
      });
    }
    const strip = document.getElementById('guest-strip');
    if (strip) {
      strip.addEventListener('click', (event) => {
        const chip = findGuestChip(event && event.target, strip);
        if (!chip) return;
        const gid = chip.getAttribute('data-guest');
        if (gid) handler(`guest:${gid}`);
      });
      strip.addEventListener('keydown', (event) => {
        if (!event || (event.key !== 'Enter' && event.key !== ' ')) return;
        const chip = findGuestChip(event.target, strip);
        if (!chip) return;
        if (typeof event.preventDefault === 'function') event.preventDefault();
        const gid = chip.getAttribute('data-guest');
        if (gid) handler(`guest:${gid}`);
      });
    }
  }

  function markSelected(key, doc) {
    const document = doc || root.document;
    if (!document) return;
    const seats = document.querySelectorAll('#seats .seat');
    for (let i = 0; i < seats.length; i += 1) {
      seats[i].setAttribute('data-selected', seats[i].getAttribute('data-agent') === key ? '1' : '0');
    }
  }

  function seatKeyByIndex(index) {
    return SEAT_KEYS[index] || null;
  }

  root.StageRoster = {
    renderSeats, renderGuests, bindSeats, markSelected, guestState, agoLabel,
    mmss, charsLabel, seatKeyByIndex, SEAT_KEYS, GUEST_ORDER
  };
})(typeof window !== 'undefined' ? window : globalThis);
