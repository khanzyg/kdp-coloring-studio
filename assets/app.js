/* =====================================================================
   피클 데스크 단톡방 — 앱
   ===================================================================== */
(function () {
  'use strict';

  /* ---------------------------------------------------------------- 상수 */
  const AI = {
    mungchi: { id: 'mungchi', name: '뭉치', role: '비서', emoji: '🥒', kind: 'sheet',
      status: '오늘 할 일 정리 끝. 부르면 바로 뜹니다' },
    codex: { id: 'codex', name: '코덱스', role: '개발', emoji: '⚙️', kind: 'pc',
      status: '빌드 초록불. 버그 로그 던져주세요' },
    claude: { id: 'claude', name: '클로드', role: '기획', emoji: '🪶', kind: 'pc',
      status: '문장 다듬는 중. 구조부터 깔끔하게' },
    gemini: { id: 'gemini', name: '제미나이', role: '리서치', emoji: '✨', kind: 'pc',
      status: '레퍼런스 스캔 완료. 비교표 바로 꺼내드림' },
    grok: { id: 'grok', name: '그록', role: '팩트체크', emoji: '⚡', kind: 'pc',
      status: '돌려 말하지 않습니다. 팩트부터' }
  };
  const AI_ORDER = ['mungchi', 'codex', 'claude', 'gemini', 'grok'];
  const ALIAS = {
    '뭉치': 'mungchi', '멍치': 'mungchi', '피클': 'mungchi', 'mungchi': 'mungchi', 'pickle': 'mungchi',
    '코덱스': 'codex', '코덱': 'codex', 'codex': 'codex',
    '클로드': 'claude', '클로': 'claude', 'claude': 'claude',
    '제미나이': 'gemini', '제미나': 'gemini', '제미나이야': 'gemini', 'gemini': 'gemini', '네온': 'gemini',
    '그록': 'grok', 'grok': 'grok'
  };
  const ME = { name: '김용민', initial: '김' };

  const LS = {
    rooms: 'pd.rooms.v1', msgs: 'pd.msgs.v1', ui: 'pd.ui.v1', recent: 'pd.recent.v1', pin: 'pd.pin.v1',
    feed: 'pd.feed.v1', notes: 'pd.notes.v1'
  };
  const FEED_ROOM = 'mobile-feed';
  const FEED_EVERY = 15000;

  /* ---------------------------------------------------------------- 유틸 */
  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
  const uid = (p) => (p || 'id') + '_' + Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
  const esc = (t) => String(t == null ? '' : t)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const clamp = (n, a, b) => Math.max(a, Math.min(b, n));
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const isMobile = () => window.matchMedia('(max-width: 900px)').matches;

  function timeStr(ts) {
    const d = new Date(ts);
    let h = d.getHours();
    const m = String(d.getMinutes()).padStart(2, '0');
    const ap = h < 12 ? '오전' : '오후';
    h = h % 12 || 12;
    return ap + ' ' + h + ':' + m;
  }
  function dayStr(ts) {
    const d = new Date(ts);
    const days = ['일', '월', '화', '수', '목', '금', '토'];
    return d.getFullYear() + '년 ' + (d.getMonth() + 1) + '월 ' + d.getDate() + '일 ' + days[d.getDay()] + '요일';
  }
  function listTime(ts) {
    const d = new Date(ts), now = new Date();
    const same = d.toDateString() === now.toDateString();
    if (same) return timeStr(ts);
    const y = new Date(now); y.setDate(now.getDate() - 1);
    if (d.toDateString() === y.toDateString()) return '어제';
    if (d.getFullYear() === now.getFullYear()) return (d.getMonth() + 1) + '월 ' + d.getDate() + '일';
    return d.getFullYear() + '. ' + (d.getMonth() + 1) + '. ' + d.getDate() + '.';
  }
  function dayKey(ts) { const d = new Date(ts); return d.getFullYear() + '-' + (d.getMonth() + 1) + '-' + d.getDate(); }

  /* ---------------------------------------------------------------- 저장 */
  const Store = {
    rooms: [],
    msgs: {},        // roomId -> [msg]
    ui: { activeRoomId: null, panel: 'friends', theme: null, search: '' },
    recent: [],
    load() {
      try { this.rooms = JSON.parse(localStorage.getItem(LS.rooms) || '[]'); } catch (e) { this.rooms = []; }
      try { this.msgs = JSON.parse(localStorage.getItem(LS.msgs) || '{}'); } catch (e) { this.msgs = {}; }
      try { this.ui = Object.assign(this.ui, JSON.parse(localStorage.getItem(LS.ui) || '{}')); } catch (e) {}
      try { this.recent = JSON.parse(localStorage.getItem(LS.recent) || '[]'); } catch (e) { this.recent = []; }
      // 📱 모바일 뭉치 방 — 항상 맨 위에 고정
      let feed = this.rooms.find((r) => r.id === FEED_ROOM);
      if (!feed) {
        feed = { id: FEED_ROOM, kind: 'feed', members: ['mungchi'], createdAt: Date.now(), readAt: Date.now(), name: '모바일 뭉치', pinned: true };
        this.rooms.unshift(feed);
        this.msgs[FEED_ROOM] = [{
          id: uid('m'), from: 'system', ts: Date.now(),
          text: '📱 모바일 뭉치 방 — 폰에서 뭉치와 나는 말과 명령어가 여기 쌓입니다. 말풍선 옆 📋를 누르면 바로 복사됩니다.'
        }];
        this.save();
      } else {
        feed.kind = 'feed';
        feed.pinned = true;
        if (!feed.name) feed.name = '모바일 뭉치';
        if (!feed.members || !feed.members.length) feed.members = ['mungchi'];
        this.rooms = [feed].concat(this.rooms.filter((r) => r.id !== FEED_ROOM));
      }
      if (!this.msgs[FEED_ROOM]) this.msgs[FEED_ROOM] = [];
      // 처음 쓴 기기: 뭉치와 1:1 방도 하나 만들어 둔다 (모바일 방은 고정으로 따로)
      if (!this.rooms.some((r) => r.id !== FEED_ROOM)) {
        const r = { id: uid('room'), kind: 'dm', members: ['mungchi'], createdAt: Date.now(), readAt: Date.now(), name: null };
        this.rooms.push(r);
        this.msgs[r.id] = [{ id: uid('m'), from: 'system', text: '뭉치 님과 1:1 채팅을 시작했어요.', ts: Date.now() }];
        if (!this.ui.activeRoomId || this.ui.activeRoomId === FEED_ROOM) this.ui.activeRoomId = r.id;
        this.save();
      }
      if (!this.ui.activeRoomId || !this.rooms.find((r) => r.id === this.ui.activeRoomId)) {
        this.ui.activeRoomId = this.rooms[0].id;
      }
      // 오래된 pending 은 중단 처리
      const now = Date.now();
      Object.keys(this.msgs).forEach((rid) => {
        (this.msgs[rid] || []).forEach((m) => {
          if (m.pending && now - m.ts > 12 * 60 * 1000) { m.pending = false; m.failed = '응답이 끊겼어요'; }
        });
      });
    },
    save() {
      try {
        localStorage.setItem(LS.rooms, JSON.stringify(this.rooms));
        localStorage.setItem(LS.ui, JSON.stringify(this.ui));
      } catch (e) { toast('저장 공간이 가득 찼어요', 'err'); }
    },
    saveMsgs(roomId) {
      const list = this.msgs[roomId] || [];
      if (list.length > 400) this.msgs[roomId] = list.slice(-400);
      try { localStorage.setItem(LS.msgs, JSON.stringify(this.msgs)); } catch (e) {}
    },
    saveRecent() {
      try { localStorage.setItem(LS.recent, JSON.stringify(this.recent.slice(0, 24))); } catch (e) {}
    },
    room(id) { return this.rooms.find((r) => r.id === id); },
    addRoom(members, opts) {
      const r = Object.assign({ id: uid('room'), kind: members.length > 1 ? 'group' : 'dm',
        members: members.slice(), createdAt: Date.now(), readAt: Date.now(), name: null }, opts || {});
      this.rooms.unshift(r);
      this.msgs[r.id] = [];
      this.save();
      return r;
    },
    removeRoom(id) {
      if (id === FEED_ROOM) return false;
      this.rooms = this.rooms.filter((r) => r.id !== id);
      delete this.msgs[id];
      if (this.ui.activeRoomId === id) this.ui.activeRoomId = this.rooms[0] ? this.rooms[0].id : null;
      this.save();
      try { localStorage.setItem(LS.msgs, JSON.stringify(this.msgs)); } catch (e) {}
      return true;
    },
    push(roomId, msg) {
      const m = Object.assign({ id: uid('m'), ts: Date.now() }, msg);
      (this.msgs[roomId] = this.msgs[roomId] || []).push(m);
      this.saveMsgs(roomId);
      return m;
    },
    last(roomId) {
      const list = this.msgs[roomId] || [];
      for (let i = list.length - 1; i >= 0; i--) if (list[i].from !== 'system') return list[i];
      return list[list.length - 1] || null;
    },
    unread(roomId) {
      const r = this.room(roomId); if (!r) return 0;
      return (this.msgs[roomId] || []).filter((m) => m.from !== 'me' && m.from !== 'system' && m.ts > (r.readAt || 0)).length;
    }
  };

  /* ---------------------------------------------------------------- 상태 */
  const S = {
    typing: new Map(),     // agentId -> {since}
    busyRoom: null,
    pollTimer: null,
    pollBusy: false,
    lastPollAt: 0,
    fastPollUntil: 0,      // 메시지를 보낸 직후엔 4초 간격으로 확인
    waitHint: new Map(),   // agentId -> true (20초 지나도 대리 선점이 없을 때)
    conn: { relay: null, bridge: null },
    mentionIndex: 0,
    mentionItems: []
  };

  /* ---------------------------------------------------------------- 아바타 */
  function avatarHTML(aiId, size) {
    const a = AI[aiId];
    const sz = size || 38;
    if (!a) return `<span class="avatar avatar--me" data-size="${sz}">${ME.initial}</span>`;
    return `<span class="avatar avatar--${a.id}" data-size="${sz}" title="${esc(a.name)}">
      <span class="avatar__glyph">${a.emoji}</span>
      <span class="dot-online" data-dot="${a.id}"></span>
    </span>`;
  }
  function myAvatarHTML(size) {
    return `<span class="avatar avatar--me" data-size="${size || 38}">${ME.initial}</span>`;
  }

  /* ---------------------------------------------------------------- 방 이름 */
  function roomTitle(room) {
    if (!room) return '';
    if (room.kind === 'feed') return room.name || '모바일 뭉치';
    if (room.name) return room.name;
    if (room.members.length === 1) return AI[room.members[0]].name;
    const names = room.members.map((m) => AI[m].name);
    if (names.length <= 3) return names.join(', ');
    return names.slice(0, 2).join(', ') + ' 외 ' + (names.length - 2);
  }
  function roomKindLabel(room) {
    if (!room) return '';
    if (room.kind === 'feed') return '모바일 연동 · ' + (FEED_EVERY / 1000) + '초 자동 확인';
    if (room.members.length === 1) return '1:1 채팅';
    return '단톡방 · ' + (room.members.length + 1) + '명';
  }

  /* ---------------------------------------------------------------- 토스트 */
  function toast(text, kind) {
    const root = $('#toastRoot');
    const el = document.createElement('div');
    el.className = 'toast' + (kind ? ' toast--' + kind : '');
    el.innerHTML = kind ? `<b>${kind === 'err' ? '!' : 'i'}</b><span>${esc(text)}</span>` : `<span>${esc(text)}</span>`;
    root.appendChild(el);
    setTimeout(() => { el.classList.add('is-out'); setTimeout(() => el.remove(), 260); }, 3200);
  }

  /* ---------------------------------------------------------------- 렌더: 목록 */
  function renderPanel() {
    const view = Store.ui.panel;
    $('#friendsView').hidden = view !== 'friends';
    $('#chatsView').hidden = view !== 'chats';
    $('#searchView').hidden = view !== 'search';
    $('#notesView').hidden = view !== 'notes';
    $('#panelTitle').textContent = view === 'friends' ? '친구' : view === 'chats' ? '채팅' : view === 'notes' ? '메모장' : '검색';
    $('#panelSearch').hidden = view !== 'search';
    const notesBtn = $('#newNoteBtn'), chatBtn = $('#newChatBtn');
    if (notesBtn) notesBtn.hidden = view !== 'notes';
    if (chatBtn) chatBtn.hidden = view === 'notes';
    $$('.rail__btn[data-panel]').forEach((b) => b.classList.toggle('is-active', b.dataset.panel === view));
    if (view === 'friends') renderFriends();
    if (view === 'chats') renderChats();
    if (view === 'search') renderSearch();
    if (view === 'notes') { renderNotes(); Notes.sync(); }
    renderRailBadge();
  }

  function renderRailBadge() {
    const total = Store.rooms.reduce((n, r) => n + Store.unread(r.id), 0);
    const b = $('#railBadge');
    b.hidden = total === 0;
    b.textContent = total > 99 ? '99+' : String(total);
  }

  function renderFriends() {
    const list = $('#friendList');
    const q = (Store.ui.search || '').trim();
    const items = AI_ORDER.filter((id) => !q || AI[id].name.includes(q) || AI[id].role.includes(q));
    const feedRoom = Store.room(FEED_ROOM);
    const showFeed = feedRoom && (!q || '모바일 뭉치 모바일 연동'.includes(q));
    const feedUn = feedRoom ? Store.unread(FEED_ROOM) : 0;
    const feedLast = feedRoom ? Store.last(FEED_ROOM) : null;
    $('#friendCount').textContent = String(items.length + (showFeed ? 1 : 0));
    const feedRow = showFeed ? `<li>
        <button class="friend friend--pinned" data-open-room="${FEED_ROOM}" type="button">
          <span class="avatar avatar--feed" data-size="44" title="모바일 뭉치">📱</span>
          <span class="friend__body">
            <span class="friend__name">모바일 뭉치 <i class="badge-live">모바일 연동</i></span>
            <span class="friend__status">폰에서 나는 대화·명령어가 여기로 · 📋 원클릭 복사</span>
          </span>
          <span class="friend__side">
            ${feedLast ? `<span class="friend__time">${listTime(feedLast.ts)}</span>` : ''}
            ${feedUn ? `<span class="unread">${feedUn}</span>` : ''}
          </span>
        </button>
      </li>` : '';
    list.innerHTML = feedRow + (items.map((id) => {
      const a = AI[id];
      const dm = Store.rooms.find((r) => r.kind === 'dm' && r.members.length === 1 && r.members[0] === id);
      const last = dm ? Store.last(dm.id) : null;
      const un = dm ? Store.unread(dm.id) : 0;
      return `<li>
        <button class="friend" data-open-friend="${id}" type="button">
          ${avatarHTML(id, 44)}
          <span class="friend__body">
            <span class="friend__name">${esc(a.name)} <i class="badge-role" data-ai="${id}">${esc(a.role)}</i></span>
            <span class="friend__status">${esc(a.status)}</span>
          </span>
          <span class="friend__side">
            ${last ? `<span class="friend__time">${listTime(last.ts)}</span>` : ''}
            ${un ? `<span class="unread">${un}</span>` : ''}
          </span>
        </button>
      </li>`;
    }).join('') || (showFeed ? '' : `<li class="empty">찾는 친구가 없어요.</li>`));
  }

  function previewHTML(room) {
    const typing = room.members.filter((m) => S.typing.has(m) && AI[m]);
    if (typing.length) {
      const nm = typing.map((t) => AI[t].name).join(', ');
      return `<span class="typing-preview">${esc(nm)}님이 입력 중…</span>`;
    }
    const m = Store.last(room.id);
    if (!m) return '대화를 시작해 보세요';
    if (m.from === 'system') return esc(m.text);
    if (m.from === 'me') return `<span class="who">나:</span> ${m.sticker ? '이모티콘' : esc(short(m.text, 40))}`;
    const a = AI[m.from];
    return `<span class="who">${esc(a ? a.name : m.from)}:</span> ${m.sticker ? '이모티콘' : esc(short(m.text, 40))}`;
  }
  function shortUrl(u) { return u.replace('https://docs.google.com/spreadsheets/d/', '…/d/').slice(0, 48); }
  function short(t, n) { t = String(t || '').replace(/\n+/g, ' '); return t.length > n ? t.slice(0, n) + '…' : t; }

  function renderChats() {
    const list = $('#chatList');
    const q = (Store.ui.search || '').trim();
    const rooms = Store.rooms
      .filter((r) => !q || roomTitle(r).includes(q))
      .sort((a, b) => (b.pinned ? 1 : 0) - (a.pinned ? 1 : 0));
    $('#roomCount').textContent = String(Store.rooms.length);
    $('#chatsEmpty').hidden = Store.rooms.length > 0;
    list.innerHTML = rooms.map((r) => {
      const isFeed = r.kind === 'feed';
      const av = isFeed
        ? `<span class="avatar avatar--feed" data-size="44" title="모바일 뭉치">📱</span>`
        : r.members.slice(0, 2).map((m) => avatarHTML(m, r.members.length > 1 ? 30 : 44)).join('');
      const un = Store.unread(r.id);
      const last = Store.last(r.id);
      return `<li>
        <button class="chatrow${r.id === Store.ui.activeRoomId ? ' is-active' : ''}${r.pinned ? ' is-pinned' : ''}" data-open-room="${r.id}" type="button">
          <span class="chatrow__av" style="${r.members.length > 1 || isFeed ? '' : 'display:grid;place-items:center'}">${av}</span>
          <span class="chatrow__body">
            <span class="chatrow__top">
              <span class="chatrow__name">${esc(roomTitle(r))}</span>
              ${isFeed ? '<i class="badge-live">모바일 연동</i>' : `<span class="chatrow__count">${r.members.length + 1}</span>`}
            </span>
            <span class="chatrow__preview">${previewHTML(r)}</span>
          </span>
          <span class="chatrow__side">
            <span class="chatrow__time">${last ? listTime(last.ts) : ''}</span>
            ${un ? `<span class="unread">${un}</span>` : ''}
          </span>
        </button>
      </li>`;
    }).join('');
  }

  function renderSearch() {
    const q = (Store.ui.search || '').trim();
    const ul = $('#searchResults');
    $('#searchEmpty').hidden = true;
    if (!q) { ul.innerHTML = ''; $('#searchCount').textContent = '친구·대화 검색'; return; }
    const hits = [];
    Store.rooms.forEach((r) => {
      (Store.msgs[r.id] || []).forEach((m) => {
        if ((m.text || '').includes(q)) hits.push({ room: r, msg: m });
      });
    });
    hits.sort((a, b) => b.msg.ts - a.msg.ts);
    $('#searchCount').textContent = hits.length + '건';
    $('#searchEmpty').hidden = hits.length > 0;
    ul.innerHTML = hits.slice(0, 60).map((h) => {
      const who = h.msg.from === 'me' ? '나' : (AI[h.msg.from] ? AI[h.msg.from].name : h.msg.from);
      return `<li>
        <button class="chatrow" data-open-room="${h.room.id}" type="button">
          <span class="chatrow__av" style="display:grid;place-items:center">${avatarHTML(h.msg.from === 'me' ? null : h.msg.from, 40)}</span>
          <span class="chatrow__body">
            <span class="chatrow__top"><span class="chatrow__name">${esc(roomTitle(h.room))}</span></span>
            <span class="chatrow__preview">${esc(who)}: ${esc(short(h.msg.text, 44))}</span>
          </span>
          <span class="chatrow__side"><span class="chatrow__time">${listTime(h.msg.ts)}</span></span>
        </button>
      </li>`;
    }).join('');
  }

  /* ---------------------------------------------------------------- 렌더: 채팅 */
  function renderChat(options) {
    const room = Store.room(Store.ui.activeRoomId);
    const scroller = $('#chatScroller');
    const chatEl = $('#chat');
    if (!room) {
      $('#chatEmpty').hidden = false;
      $('#composer').style.display = 'none';
      $('#chatTitle').textContent = '피클 데스크';
      scroller.innerHTML = '';
      return;
    }
    $('#chatEmpty').hidden = true;
    $('#composer').style.display = '';
    $('#chatTitle').innerHTML = esc(roomTitle(room)) + (room.kind === 'feed' ? ' <i class="badge-live">모바일 연동</i>' : '');
    $('#chatSub').textContent = roomKindLabel(room);
    // 모바일 방은 뭉치 전용 — 초대/멤버 관리 감추기(방 이름·메모 기능은 그대로)
    const feedRoom = room.kind === 'feed';
    const inviteBtn = $('#inviteBtn'), membersBtn = $('#membersBtn');
    if (inviteBtn) inviteBtn.hidden = feedRoom;
    if (membersBtn) membersBtn.hidden = feedRoom;
    $('#composerInput').placeholder = room.kind === 'feed'
      ? '모바일 방에 남길 말 (뭉치가 5분마다 확인)'
      : '메시지를 입력하세요';
    $('#membersMini').innerHTML = room.members.length > 1
      ? room.members.slice(0, 3).map((m) => avatarHTML(m, 22)).join('')
      : '';
    chatEl.classList.toggle('is-group', room.members.length > 1);

    const list = Store.msgs[room.id] || [];
    let html = '';
    let lastDay = '';
    let prevFrom = null;
    let prevTs = 0;
    list.forEach((m, i) => {
      const dk = dayKey(m.ts);
      if (dk !== lastDay) {
        html += `<div class="date-div"><span>${dayStr(m.ts)}</span></div>`;
        lastDay = dk; prevFrom = null;
      }
      html += msgHTML(m, room, prevFrom, prevTs);
      if (m.from !== 'system') { prevFrom = m.from; prevTs = m.ts; }
    });
    // 타이핑 중인 AI
    S.typing.forEach((v, agent) => {
      if (room.members.includes(agent)) html += typingHTML(agent);
    });
    scroller.innerHTML = html;
    if (options && options.keepScroll) {
      // 유지
    } else {
      scrollBottom(false);
    }
  }

  function msgHTML(m, room, prevFrom, prevTs) {
    if (m.from === 'system') {
      return `<div class="sysmsg" data-msg="${m.id}"><span>${esc(m.text)}</span></div>`;
    }
    if (m.from === 'me') {
      const same = prevFrom === 'me' && (m.ts - prevTs) < 60000;
      return `<div class="msg msg--mine${room.kind === 'feed' ? ' msg--feed' : ''}" data-msg="${m.id}">
        <div class="msg__col">
          <div class="msg__line">
            ${m.pending ? `<span class="msg__time">전송 중</span>` : ''}
            ${!m.pending ? `<span class="msg__read">${m.read ? '읽음' : ''}</span>` : ''}
            ${!m.pending ? `<span class="msg__time">${timeStr(m.ts)}</span>` : ''}
            <div class="bubble-wrap">
              ${proxyBadgeHTML(m)}
              ${m.sticker ? stickerBubble(m) : `<div class="bubble${same ? '' : ' bubble--first'}${bubbleExtra(m)}">${linkify(m.text)}</div>`}
              ${copyBtnHTML(m)}
            </div>
          </div>
        </div>
      </div>`;
    }
    const a = AI[m.from] || { name: m.from, emoji: '🤖' };
    const same = prevFrom === m.from && (m.ts - prevTs) < 60000;
    if (m.pending) {
      return `<div class="msg msg--typing" data-msg="${m.id}" data-agent="${m.from}">
        ${same ? '<span style="width:38px;flex:none"></span>' : `<span class="msg__av">${avatarHTML(m.from, 38)}</span>`}
        <div class="msg__col">
          ${same ? '' : `<div class="msg__who"><span class="msg__name" data-ai="${m.from}">${esc(a.name)}</span><i class="badge-role" data-ai="${m.from}">${esc(a.role)}</i></div>`}
          <div class="msg__line"><div class="bubble bubble--first"><span class="typing-dots"><i></i><i></i><i></i></span></div></div>
        </div>
      </div>`;
    }
    const badge = proxyBadgeHTML(m);
    const bubble = m.sticker ? stickerBubble(m)
      : `<div class="bubble${same ? '' : ' bubble--first'}${m.failed ? ' is-fail' : ''}${bubbleExtra(m)}">${m.failed ? `<span class="fail">${esc(m.failed)}</span>` : linkify(m.text)}</div>`;
    const copy = copyBtnHTML(m);
    const wrap = badge
      ? `<div class="bubble-wrap has-badge">${badge}<div class="bubble-row">${bubble}${copy}</div></div>`
      : `<div class="bubble-wrap">${bubble}${copy}</div>`;
    return `<div class="msg${room.kind === 'feed' ? ' msg--feed' : ''}" data-msg="${m.id}" data-agent="${m.from}">
      ${same ? '<span style="width:38px;flex:none"></span>' : `<span class="msg__av">${avatarHTML(m.from, 38)}</span>`}
      <div class="msg__col">
        ${same ? '' : `<div class="msg__who"><span class="msg__name" data-ai="${m.from}">${esc(a.name)}</span><i class="badge-role" data-ai="${m.from}">${esc(a.role)}</i></div>`}
        <div class="msg__line">
          <span class="msg__time">${timeStr(m.ts)}</span>
          ${wrap}
        </div>
      </div>
    </div>`;
  }

  function typingHTML(agent) {
    const a = AI[agent];
    const hint = S.waitHint.get(agent)
      ? `<div class="msg__hint">대리 초안 대기 중 · 본체가 곧 확인해요</div>` : '';
    return `<div class="msg msg--typing" data-typing="${agent}">
      <span class="msg__av">${avatarHTML(agent, 38)}</span>
      <div class="msg__col">
        <div class="msg__who"><span class="msg__name" data-ai="${agent}">${esc(a.name)}</span><i class="badge-role" data-ai="${agent}">${esc(a.role)}</i></div>
        <div class="msg__line"><div class="bubble bubble--first"><span class="typing-dots"><i></i><i></i><i></i></span></div></div>
        ${hint}
      </div>
    </div>`;
  }

  /* 대리 초안 레인(v1.2.0) — 말풍선 위 작은 배지 */
  function proxyBadgeHTML(m) {
    if (!m) return '';
    if (m.proxy) {
      return `<span class="proxy-badge" title="PC가 먼저 쓴 대리 초안 — 진짜 뭉치가 곧 확정해요">뭉치 대리·초안</span>`;
    }
    if (m.wasProxy) {
      return `<span class="proxy-badge proxy-badge--final" title="진짜 뭉치가 확정한 답">뭉치 확정</span>`;
    }
    return '';
  }

  function stickerBubble(m) {
    const st = window.Stickers.get(m.sticker);
    if (!st) return `<div class="bubble">이모티콘</div>`;
    return `<div class="msg__sticker">${window.Stickers.render(st)}</div>`;
  }

  /* 원클릭 복사 — 말풍선 오른쪽 아래 📋 */
  const ICON_COPY = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 2.6h6A1.4 1.4 0 0 1 16.4 4v.6H18a2 2 0 0 1 2 2v12.8a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6.6a2 2 0 0 1 2-2h1.6V4A1.4 1.4 0 0 1 9 2.6Zm.4 2h5.2V4.4H9.4v.2ZM7 7v12h10V7h-1.6v.6A1.4 1.4 0 0 1 14 9h-4a1.4 1.4 0 0 1-1.4-1.4V7H7Z"/></svg>';
  const ICON_CHECK = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9.5 17.3 4.3 12l1.7-1.7 3.5 3.5 8.5-8.5L19.7 7z"/></svg>';

  function copyBtnHTML(m) {
    const t = String((m && m.text) || '').trim();
    if (!t || m.sticker || m.failed) return '';
    return `<button class="copybtn" data-copy-msg="${esc(m.id)}" type="button" aria-label="복사" title="📋 복사">${ICON_COPY}</button>`;
  }

  const CMD_RE = /^\s*(cd |git |npm |npx |pnpm |yarn |python |pip |powershell|curl |docker |node |set |export |\$ )/i;
  function looksLikeCmd(t) {
    const s = String(t || '').trim();
    if (!s || s.length > 600) return false;
    if (CMD_RE.test(s)) return true;
    return s.split('\n').length <= 3 && /[\\/][\w.-]+|\.(bat|ps1|sh|py|json|md)\b/.test(s) && s.length < 200;
  }
  function bubbleExtra(m) {
    if (m.sticker || m.failed) return '';
    const t = String(m.text || '');
    if (m.proxy) return ' bubble--proxy';
    if (m.tag === 'cmd' || m.tag === 'command' || (m.feedId && looksLikeCmd(t)) || (!m.feedId && false)) return ' bubble--cmd';
    if (m.from === 'me' && looksLikeCmd(t)) return ' bubble--cmd';
    return '';
  }

  function linkify(t) {
    return esc(t)
      .replace(/(https?:\/\/[^\s<]+)/g, '<a href="$1" target="_blank" rel="noopener noreferrer">$1</a>')
      .replace(/`([^`\n]+)`/g, '<code>$1</code>');
  }

  function scrollBottom(smooth) {
    const body = $('#chatBody');
    if (!body) return;
    requestAnimationFrame(() => {
      body.scrollTo({ top: body.scrollHeight, behavior: smooth === false ? 'auto' : 'smooth' });
      $('#scrollBtn').classList.remove('is-visible');
      $('#scrollBadge').hidden = true;
    });
  }

  /* ---------------------------------------------------------------- 방 열기 */
  function openRoom(id, opts) {
    Store.ui.activeRoomId = id;
    const r = Store.room(id);
    if (r) r.readAt = Date.now();
    Store.save();
    Store.saveMsgs(id);
    renderChat();
    renderChats();
    renderRailBadge();
    if (isMobile()) document.getElementById('app').classList.add('is-chat-open');
    if (!(opts && opts.silent)) $('#composerInput').focus();
    startMungchiPoll();
    if (r && r.kind === 'feed') pollFeed(true);
  }

  function openFriend(aiId) {
    let room = Store.rooms.find((r) => r.kind === 'dm' && r.members.length === 1 && r.members[0] === aiId);
    if (!room) {
      room = Store.addRoom([aiId]);
      Store.push(room.id, { from: 'system', text: `${AI[aiId].name} 님과 1:1 채팅을 시작했어요.` });
    }
    Store.ui.panel = 'chats';
    renderPanel();
    openRoom(room.id);
  }

  /* ---------------------------------------------------------------- 전송 */
  function sendText(text) {
    const room = Store.room(Store.ui.activeRoomId);
    if (!room) return;
    const t = String(text || '').trim();
    if (!t) return;
    const msg = Store.push(room.id, { from: 'me', text: t, tag: looksLikeCmd(t) ? 'cmd' : '' });
    room.readAt = Date.now();
    Store.save();
    appendMsg(msg);
    $('#composerInput').value = '';
    autoGrow();
    updateSendBtn();
    scrollBottom();
    renderChats();
    if (room.members.includes('mungchi')) S.fastPollUntil = Date.now() + 120000;
    if (room.kind === 'feed') sendFeed(room, msg, t);
    else respond(room, msg, t);
  }

  /* ---------------------------------------------------------------- 📱 모바일 방 전송 */
  async function sendFeed(room, msg, text) {
    if (!Connector.hasRelay()) {
      const s = Store.push(room.id, { from: 'system', text: '시트 연결이 없어서 이 기기에만 남아요. ⚙ 설정 → 시트 연결을 해 주세요.' });
      appendMsg(s); scrollBottom();
      return;
    }
    // ① MobileFeed 에도 한 줄 — 폰에서 같이 봄
    try {
      const r = await Connector.feedPost(text, { tag: msg.tag || '' });
      if (r && r.id) {
        msg.feedId = r.id;
        Store.saveMsgs(room.id);
        if (!feedState.lastId || String(r.id) > String(feedState.lastId)) {
          feedState.lastId = r.id;
          saveFeedState();
        }
      }
    } catch (e) { toast('피드에 못 올렸어요 · 이 기기에만 남아요', 'warn'); }
    // ② 뭉치 답장은 기존 Tasks 경로로 (5분 확인)
    try {
      await Connector.askMungchi({ roomId: room.id, roomName: roomTitle(room), text: text });
      S.fastPollUntil = Date.now() + 120000;
      S.typing.set('mungchi', Date.now());
      if (Store.ui.activeRoomId === room.id) { renderChat(); renderTypingBar(); }
    } catch (e) {
      toast('뭉치에게 전달하지 못했어요 · ' + errText(e), 'warn');
    }
  }

  function sendSticker(stickerId) {
    const room = Store.room(Store.ui.activeRoomId);
    const st = window.Stickers.get(stickerId);
    if (!room || !st) return;
    Store.recent = [stickerId].concat(Store.recent.filter((x) => x !== stickerId)).slice(0, 24);
    Store.saveRecent();
    const msg = Store.push(room.id, { from: 'me', sticker: stickerId, text: '이모티콘: ' + st.name });
    room.readAt = Date.now();
    Store.save();
    appendMsg(msg);
    closeEmoji();
    scrollBottom();
    renderChats();
    if (room.kind === 'feed') sendFeed(room, msg, '[이모티콘 ' + st.name + ']');
    else respond(room, msg, '[' + st.name + ' 이모티콘을 보냈어요]', true);
  }

  function appendMsg(m) {
    const scroller = $('#chatScroller');
    const room = Store.room(Store.ui.activeRoomId);
    const list = Store.msgs[room.id] || [];
    const idx = list.findIndex((x) => x.id === m.id);
    const prev = idx > 0 ? list[idx - 1] : null;
    const wrap = document.createElement('div');
    wrap.innerHTML = msgHTML(m, room, prev ? prev.from : null, prev ? prev.ts : 0);
    const node = wrap.firstElementChild;
    // 날짜 구분선이 필요하면
    const needDate = !scroller.querySelector('.date-div') || (prev && dayKey(prev.ts) !== dayKey(m.ts));
    if (needDate) {
      const d = document.createElement('div');
      d.className = 'date-div';
      d.innerHTML = `<span>${dayStr(m.ts)}</span>`;
      scroller.appendChild(d);
    }
    scroller.appendChild(node);
  }

  /* ---------------------------------------------------------------- AI 응답 */
  function parseMentions(text) {
    const out = [];
    const re = /@([가-힣A-Za-z]+)/g;
    let m;
    while ((m = re.exec(text))) {
      const w = m[1];
      if (w === '전체' || w === 'all') { out.push('__all__'); continue; }
      const id = ALIAS[w] || ALIAS[w.toLowerCase()];
      if (id && !out.includes(id)) out.push(id);
    }
    return out;
  }

  async function respond(room, myMsg, text, isSticker) {
    const cfg = Connector.cfg();
    let mentioned = parseMentions(text);
    const all = mentioned.includes('__all__');
    mentioned = mentioned.filter((x) => x !== '__all__');

    let targets;
    if (all) targets = room.members.slice();
    else if (mentioned.length) targets = mentioned.filter((id) => room.members.includes(id));
    else targets = cfg.autoAll ? room.members.slice() : room.members.filter((id) => AI[id].kind === 'sheet');

    // 방에 없는 멘션 안내
    const missing = mentioned.filter((id) => !room.members.includes(id));
    if (missing.length) {
      toast(missing.map((id) => AI[id].name).join(', ') + ' 님은 이 방에 없어요. 초대해 주세요', 'warn');
    }
    if (!targets.length) return;

    if (!Connector.isLinked()) {
      const m = Store.push(room.id, { from: 'system', text: '아직 아무 연결도 없어요. 오른쪽 아래 ⚙ 설정에서 시트·PC를 이어 주세요.' });
      appendMsg(m); scrollBottom();
      return;
    }

    myMsg.read = false;
    updateReadMarks(room.id, false);

    const context = buildContext(room, text, isSticker);
    await Promise.all(targets.map((id, i) => runAgent(room, id, context, i * 700)));
  }

  function buildContext(room, text, isSticker) {
    const lines = (Store.msgs[room.id] || []).filter((m) => !m.pending && m.from !== 'system').slice(-14).map((m) => {
      const who = m.from === 'me' ? '용민' : (AI[m.from] ? AI[m.from].name : m.from);
      return `${who}: ${m.sticker ? '[이모티콘 ' + (window.Stickers.get(m.sticker) || {}).name + ']' : m.text}`;
    });
    lines.pop(); // 방금 보낸 메시지는 따로
    return lines.join('\n');
  }

  async function runAgent(room, agentId, context, delay) {
    const a = AI[agentId];
    await sleep(delay || 0);
    if (!Store.room(room.id)) return;

    S.typing.set(agentId, Date.now());
    renderTypingBar();
    // 임시 타이핑 말풍선
    const holders = $$(`[data-typing="${agentId}"]`, $('#chatScroller'));
    if (!holders.length || Store.ui.activeRoomId === room.id) {
      if (Store.ui.activeRoomId === room.id) {
        const tmp = document.createElement('div');
        tmp.innerHTML = typingHTML(agentId);
        $('#chatScroller').appendChild(tmp.firstElementChild);
        scrollBottom();
      }
    }
    renderChats();

    const roomName = roomTitle(room);
    const memberNames = room.members.map((m) => (m === agentId ? AI[m].name + '(너)' : AI[m].name)).join(', ');
    const prompt = [
      `[피클 데스크 단톡방] 너는 '${a.name}'(${a.role})야. 카카오톡 단톡방에서 김용민 님과 대화 중이다.`,
      `방: "${roomName}" · 멤버: 김용민, ${memberNames}`,
      context ? `\n최근 대화:\n${context}` : '',
      `\n용민: ${contextNote(room)}`,
      `\n답장 규칙: 한국어. 2~5문장. 인사말·자기소개·메타설명 없이 바로 답만. 필요하면 목록은 3개 이내.`,
      `너는 이 방의 다른 AI들과 함께 있지만, 지금은 네 차례다. 다른 AI 이름을 부르며 말하지 마라.`
    ].filter(Boolean).join('\n');

    let body = null;
    let pushed = false;
    try {
      if (a.kind === 'sheet') {
        const sent = await Connector.askMungchi({ roomId: room.id, roomName, text: `${context ? '[' + context.slice(-1200) + ']\n' : ''}${contextNote(room)}`, mentions: '' });
        S.fastPollUntil = Date.now() + 120000;
        // 20초 안에 대리 선점이 없으면 조용히 안내 — PC가 꺼져 있어도 본체가 5분 안에 봐요.
        const hintTimer = setTimeout(() => {
          S.waitHint.set('mungchi', true);
          S.typing.set('mungchi', Date.now());
          if (Store.ui.activeRoomId === room.id) renderChat({ keepScroll: true });
          renderTypingBar();
        }, 20000);
        let out;
        try {
          out = await waitMungchiReply(room.id, agentId, sent && sent.row);
        } finally {
          clearTimeout(hintTimer);
          S.waitHint.delete('mungchi');
        }
        pushed = !!(out && out.done);
        if (!pushed) body = { failed: '아직 답장이 시트에 없어요. 뭉치는 5분마다 확인해요.' };
      } else {
        const ans = await Connector.askAI(agentId, prompt, { waitMs: 240000, timeoutSec: 180, topic: short(contextNote(room), 120) });
        body = { text: ans };
      }
    } catch (e) {
      body = { failed: errText(e) };
    }

    S.typing.delete(agentId);
    renderTypingBar();
    $$(`[data-typing="${agentId}"]`, $('#chatScroller')).forEach((n) => n.remove());
    if (!Store.room(room.id)) return;

    if (body && !pushed) {
      const m = Store.push(room.id, Object.assign({ from: agentId }, body));
      if (Store.ui.activeRoomId === room.id) {
        room.readAt = Date.now();
        Store.save();
        appendMsg(m);
        scrollBottom();
      }
    } else if (pushed) {
      if (Store.ui.activeRoomId === room.id) { room.readAt = Date.now(); Store.save(); renderChat(); }
    }
    markMyRead(room.id);
    renderChats();
    renderRailBadge();
    if (Store.ui.panel === 'chats') renderChats();
  }

  function contextNote(room) {
    const list = (Store.msgs[room.id] || []).filter((m) => m.from === 'me');
    const last = list[list.length - 1];
    if (!last) return '';
    return last.sticker ? `[이모티콘 ${(window.Stickers.get(last.sticker) || {}).name}]` : last.text;
  }

  function errText(e) {
    if (!e) return '답을 받지 못했어요';
    if (e.code === 'no_relay' || e.code === 'not_linked') return '연결이 없어 답할 수 없어요 · ⚙ 설정에서 이어 주세요';
    if (e.code === 'timeout') return '시간이 너무 오래 걸려 멈췄어요';
    if (e.code === 'html') return 'PC 오피스가 웹 경고 페이지를 돌려줬어요 (ngrok) · 잠시 후 다시';
    return e.message || '답을 받지 못했어요';
  }

  /* 뭉치: 시트의 같은 줄이 「대리 초안 → 뭉치 확정」으로 바뀌는 걸 제자리에서 맞춘다 */
  const mungchiState = new Map(); // roomId -> lastRow (예약 액션 호환용, 이제 커서는 쓰지 않음)

  function findMungchiMsg(roomId, row) {
    return (Store.msgs[roomId] || []).find((m) => Number(m.mungchiRow) === Number(row));
  }

  /**
   * snapshot rows 를 로컬 메시지에 반영한다.
   *  · reply 가 있으면 확정 — 기존 대리 초안 말풍선을 그 자리에서 갈아 끼운다.
   *  · proxy_reply 만 있으면 초안 — 아직 없을 때만 새 말풍선을 만든다.
   * 돌려주는 값: 바뀐 개수
   */
  function applyMungchiRows(roomId, rows) {
    const room = Store.room(roomId);
    if (!room || !room.members.includes('mungchi')) return 0;
    let changed = 0;
    (rows || []).forEach((r) => {
      if (!r || !r.row) return;
      const finalText = String(r.reply || '').trim();
      const draftText = String(r.proxy_reply || '').trim();
      const row = Number(r.row);
      const existing = findMungchiMsg(roomId, row);

      if (finalText) {
        if (existing) {
          if (existing.text !== finalText || existing.proxy) {
            existing.wasProxy = !!(existing.proxy || draftText);
            existing.text = finalText;
            existing.proxy = false;
            existing.finalBy = r.final_by || 'mungchi';
            existing.mungchiStatus = 'done';
            changed++;
          }
        } else {
          const m = Store.push(roomId, {
            from: 'mungchi', text: finalText, mungchiRow: row, mungchiStatus: 'done',
            finalBy: r.final_by || 'mungchi'
          });
          if (draftText) m.wasProxy = true;
          changed++;
        }
        return;
      }

      if (draftText && r.status === 'proxy_done') {
        if (existing) {
          // 이미 확정된 줄을 초안으로 되돌리지 않는다
          if (existing.proxy && existing.text !== draftText) { existing.text = draftText; changed++; }
          return;
        }
        Store.push(roomId, {
          from: 'mungchi', text: draftText, mungchiRow: row, mungchiStatus: 'proxy_done',
          proxy: true, proxyBy: r.proxy_by || 'codex-proxy'
        });
        changed++;
      }
    });
    if (changed) {
      S.typing.delete('mungchi');
      S.waitHint.delete('mungchi');
    }
    return changed;
  }

  async function waitMungchiReply(roomId, agentId, sentRow, maxMs) {
    const limit = maxMs || 6 * 60 * 1000;
    const start = Date.now();
    while (Date.now() - start < limit) {
      await sleep(3000);
      if (!Store.room(roomId)) return { done: false };
      let rows = [];
      try {
        rows = (await Connector.mungchiSnapshot(roomId)).rows || [];
      } catch (e) { continue; }
      const changed = applyMungchiRows(roomId, rows);
      if (changed) {
        if (Store.ui.activeRoomId === roomId) { renderChat({ keepScroll: true }); renderTypingBar(); }
        markMyRead(roomId);
      }
      const mine = sentRow ? rows.find((r) => Number(r.row) === Number(sentRow)) : null;
      if (mine && (String(mine.reply || '').trim() || String(mine.proxy_reply || '').trim())) {
        return { done: true, row: Number(sentRow), proxy: !String(mine.reply || '').trim() };
      }
    }
    return { done: false };
  }

  function startMungchiPoll() {
    if (S.pollTimer) return;
    S.pollTimer = setInterval(async () => {
      if (!Connector.hasRelay() || S.pollBusy) return;
      const gap = Date.now() < S.fastPollUntil ? 4000 : 15000;
      if (Date.now() - S.lastPollAt < gap) return;
      S.pollBusy = true;
      S.lastPollAt = Date.now();
      try {
        const rooms = Store.rooms.filter((r) => r.members.includes('mungchi'));
        for (const room of rooms) {
          try {
            const rows = (await Connector.mungchiSnapshot(room.id)).rows || [];
            const changed = applyMungchiRows(room.id, rows);
            if (!changed) continue;
            if (Store.ui.activeRoomId === room.id) {
              room.readAt = Date.now();
              Store.save();
              renderChat({ keepScroll: true });
            }
            markMyRead(room.id);
            renderChats();
            renderTypingBar();
          } catch (e) { /* 조용히 */ }
        }
      } finally {
        S.pollBusy = false;
      }
    }, 1000);
  }

  /* ---------------------------------------------------------------- 📱 MobileFeed 폴링 */
  const feedState = { lastId: '', timer: null, busy: false, at: 0 };

  function loadFeedState() {
    try {
      const d = JSON.parse(localStorage.getItem(LS.feed) || '{}');
      feedState.lastId = d.lastId || '';
      feedState.at = d.at || 0;
    } catch (e) { feedState.lastId = ''; }
  }
  function saveFeedState() {
    try { localStorage.setItem(LS.feed, JSON.stringify({ lastId: feedState.lastId, at: Date.now() })); } catch (e) {}
  }

  function parseSheetTime(s) {
    const t = String(s || '').trim();
    if (!t) return Date.now();
    const m = t.match(/^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})(?::(\d{2}))?/);
    if (m) return new Date(m[1] + '-' + m[2] + '-' + m[3] + 'T' + m[4] + ':' + m[5] + ':' + (m[6] || '00') + '+09:00').getTime();
    const n = Date.parse(t);
    return isNaN(n) ? Date.now() : n;
  }

  function senderToFrom(sender) {
    const s = String(sender || '').trim();
    if (/^(용민|나|me|user|kim|김용민)$/i.test(s)) return 'me';
    return 'mungchi';
  }

  /** 시트 한 줄을 모바일 방 말풍선으로 (이미 있으면 건너뜀) */
  function applyFeedRow(row) {
    const room = Store.room(FEED_ROOM);
    const text = String(row.text || '').trim();
    if (!room || !text) return false;
    const fid = String(row.id || ('row-' + row.row));
    if ((Store.msgs[FEED_ROOM] || []).some((m) => m.feedId === fid)) return false;
    const from = senderToFrom(row.sender);
    const msg = Store.push(FEED_ROOM, {
      from, text, tag: row.tag || '', feedId: fid, senderName: row.sender || '',
      ts: parseSheetTime(row.created_at)
    });
    if (from === 'mungchi') S.typing.delete('mungchi');
    if (Store.ui.activeRoomId === FEED_ROOM) {
      room.readAt = Date.now(); Store.save();
      renderChat(); scrollBottom();
    }
    return !!msg;
  }

  async function pollFeed(force) {
    if (!Connector.hasRelay() || feedState.busy) return;
    feedState.busy = true;
    try {
      const r = await Connector.feed(feedState.lastId || '');
      let added = 0;
      (r.rows || []).forEach((row) => { if (applyFeedRow(row)) added++; });
      if (r.lastId && r.lastId !== feedState.lastId) { feedState.lastId = r.lastId; saveFeedState(); }
      feedState.at = Date.now();
      if (added) {
        if (Store.ui.panel === 'friends') renderFriends();
        renderChats(); renderRailBadge();
      }
    } catch (e) { /* 조용히 — 다음 주기에 다시 */ }
    finally { feedState.busy = false; }
  }

  function startFeedPoll() {
    if (feedState.timer) return;
    feedState.timer = setInterval(() => {
      if (document.hidden) return;
      pollFeed();
    }, FEED_EVERY);
    // 다른 탭에 있다 돌아오면 바로 한 번 맞춘다
    document.addEventListener('visibilitychange', () => {
      if (!document.hidden) pollFeed();
    });
    window.addEventListener('focus', () => pollFeed());
  }

  /* ---------------------------------------------------------------- 📋 복사 */
  async function copyToClipboard(text) {
    const t = String(text == null ? '' : text);
    if (!t) return false;
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(t);
        return true;
      }
    } catch (e) { /* fallback */ }
    try {
      const ta = document.createElement('textarea');
      ta.value = t;
      ta.setAttribute('readonly', '');
      ta.style.cssText = 'position:fixed;top:-1000px;left:-1000px;opacity:0';
      document.body.appendChild(ta);
      ta.select();
      ta.setSelectionRange(0, t.length);
      const ok = document.execCommand('copy');
      ta.remove();
      return ok;
    } catch (e) { return false; }
  }

  async function copyMessage(id, btn) {
    let found = null;
    Object.keys(Store.msgs).some((rid) => {
      const m = (Store.msgs[rid] || []).find((x) => x.id === id);
      if (m) { found = m; return true; }
      return false;
    });
    if (!found) return;
    const ok = await copyToClipboard(found.text);
    if (btn) {
      btn.classList.toggle('is-copied', ok);
      btn.innerHTML = ok ? ICON_CHECK : ICON_COPY;
      setTimeout(() => { btn.classList.remove('is-copied'); btn.innerHTML = ICON_COPY; }, 1500);
    }
    toast(ok ? '📋 복사했어요 — 파워쉘·코덱스에 붙여넣으세요' : '복사에 실패했어요 · 길게 눌러 선택해 주세요', ok ? '' : 'warn');
  }

  function markMyRead(roomId) {
    let changed = false;
    (Store.msgs[roomId] || []).forEach((m) => { if (m.from === 'me' && !m.read) { m.read = true; changed = true; } });
    if (changed) {
      Store.saveMsgs(roomId);
      $$('.msg--mine .msg__read', $('#chatScroller')).forEach((n) => { n.textContent = '읽음'; });
    }
  }
  function updateReadMarks(roomId, read) {
    $$('.msg--mine .msg__read', $('#chatScroller')).forEach((n) => { n.textContent = read ? '읽음' : ''; });
  }

  function renderTypingBar() {
    const room = Store.room(Store.ui.activeRoomId);
    const bar = $('#typingBar');
    if (!room) { bar.hidden = true; return; }
    const list = room.members.filter((m) => S.typing.has(m));
    if (!list.length) { bar.hidden = true; document.title = '피클 데스크 단톡방'; return; }
    bar.hidden = false;
    $('#typingBarText').textContent = (S.waitHint.get('mungchi') && list.includes('mungchi'))
      ? '뭉치 대리 초안 대기 중 · 본체가 곧 확인해요'
      : list.map((m) => AI[m].name).join(', ') + '님이 입력 중…';
    document.title = list.map((m) => AI[m].name).join(',') + ' 입력 중… · 피클 데스크';
    // 아바타 글로우
    $$('.members-mini .avatar').forEach((el, i) => {
      const id = room.members[i];
      el.classList.toggle('is-thinking', !!id && S.typing.has(id));
    });
  }

  /* ---------------------------------------------------------------- 초대 / 내보내기 */
  function openInviteModal(roomId) {
    const room = Store.room(roomId);
    if (!room) return;
    const candidates = AI_ORDER.filter((id) => !room.members.includes(id));
    const body = candidates.length ? `<div class="pick-list">${candidates.map((id) => `
      <button class="pick" data-pick="${id}" type="button">
        ${avatarHTML(id, 40)}
        <span class="pick__body">
          <span class="pick__name">${esc(AI[id].name)} <i class="badge-role" data-ai="${id}">${esc(AI[id].role)}</i></span>
          <span class="pick__status">${esc(AI[id].status)}</span>
        </span>
        <span class="pick__check"><svg viewBox="0 0 24 24"><path d="M9.6 16.8 5 12.2l1.5-1.5 3.1 3.1 8-8L19.1 7z"/></svg></span>
      </button>`).join('')}</div>`
      : `<div class="empty" style="padding:28px 0">이미 다 모였어요. 🎉</div>`;
    openModal({
      title: '친구 초대',
      sub: `${esc(roomTitle(room))} 방에 초대할 AI를 골라 주세요`,
      body,
      footer: `<button class="btn btn--ghost" data-close type="button">취소</button>
               <button class="btn btn--kakao" id="inviteConfirm" type="button" ${candidates.length ? '' : 'disabled'}>초대</button>`,
      onMount(root) {
        const selected = new Set();
        const btn = $('#inviteConfirm', root);
        const upd = () => { btn.textContent = selected.size ? selected.size + '명 초대' : '초대'; };
        $$('.pick', root).forEach((b) => b.addEventListener('click', () => {
          const id = b.dataset.pick;
          if (selected.has(id)) { selected.delete(id); b.classList.remove('is-checked'); }
          else { selected.add(id); b.classList.add('is-checked', 'pick--pop'); }
          upd();
        }));
        btn.addEventListener('click', () => {
          if (!selected.size) return;
          closeModal();
          inviteMembers(roomId, Array.from(selected));
        });
      }
    });
  }

  function inviteMembers(roomId, ids) {
    const room = Store.room(roomId);
    if (!room) return;
    const before = room.members.length;
    ids.forEach((id) => { if (!room.members.includes(id)) room.members.push(id); });
    if (room.kind !== 'feed' && before === 1 && room.members.length > 1) room.kind = 'group';
    Store.save();
    ids.forEach((id) => {
      Store.push(room.id, { from: 'system', text: `${AI[id].name} 님이 들어왔습니다.`, joined: id });
    });
    renderChat(); renderChats();
    scrollBottom();
    toast(ids.map((id) => AI[id].name).join(', ') + ' 님을 초대했어요');
  }

  function openMembersDrawer() {
    const room = Store.room(Store.ui.activeRoomId);
    if (!room) return;
    const rows = room.members.map((id) => `
      <div class="member-row">
        ${avatarHTML(id, 40)}
        <div class="member-row__body">
          <div class="member-row__name">${esc(AI[id].name)} <i class="badge-role" data-ai="${id}">${esc(AI[id].role)}</i></div>
          <div class="member-row__status">${esc(AI[id].status)}</div>
        </div>
        <button class="kick" data-kick="${id}" type="button">내보내기</button>
      </div>`).join('');
    openDrawer({
      title: '멤버 관리',
      body: `
        <div class="room-hero">
          <div class="room-hero__stack">${room.members.map((m) => avatarHTML(m, 52)).join('')}</div>
          <div class="room-hero__name">${esc(roomTitle(room))}</div>
          <div class="room-hero__meta">${room.members.length + 1}명 · ${esc(roomKindLabel(room))}</div>
        </div>
        <div class="member-row">
          ${myAvatarHTML(40)}
          <div class="member-row__body">
            <div class="member-row__name">김용민 <i class="badge-role" style="background:var(--active);color:var(--text-2)">나</i></div>
            <div class="member-row__status">방장</div>
          </div>
          <span class="kick is-me">나</span>
        </div>
        ${rows || '<div class="empty" style="padding:22px 0">혼자 있는 방이에요. 친구를 초대해 보세요.</div>'}
        <div style="padding:14px 10px 4px">
          <button class="btn btn--kakao" id="drawerInvite" type="button" style="width:100%">＋ 친구 초대</button>
        </div>`,
      onMount(root) {
        $('#drawerInvite', root).addEventListener('click', () => { closeDrawer(); setTimeout(() => openInviteModal(room.id), 180); });
        $$('[data-kick]', root).forEach((b) => b.addEventListener('click', () => confirmKick(room.id, b.dataset.kick)));
      }
    });
  }

  function confirmKick(roomId, aiId) {
    const a = AI[aiId];
    openModal({
      title: a.name + ' 님을 내보낼까요?',
      sub: '대화 기록은 그대로 남고, 다시 초대할 수 있어요.',
      body: `<div class="pick-list"><div class="member-row" style="background:var(--panel-2)">${avatarHTML(aiId, 44)}
        <div class="member-row__body"><div class="member-row__name">${esc(a.name)} <i class="badge-role" data-ai="${aiId}">${esc(a.role)}</i></div>
        <div class="member-row__status">${esc(a.status)}</div></div></div></div>`,
      footer: `<button class="btn btn--ghost" data-close type="button">취소</button>
               <button class="btn btn--danger" id="kickOk" type="button">내보내기</button>`,
      onMount(root) {
        $('#kickOk', root).addEventListener('click', () => { closeModal(); kickMember(roomId, aiId); });
      }
    });
  }

  function kickMember(roomId, aiId) {
    const room = Store.room(roomId);
    if (!room) return;
    room.members = room.members.filter((m) => m !== aiId);
    if (room.kind !== 'feed' && room.members.length === 1) room.kind = 'dm';
    Store.save();
    Store.push(room.id, { from: 'system', text: `${AI[aiId].name} 님이 나갔습니다.`, left: aiId });
    closeDrawer();
    renderChat(); renderChats(); scrollBottom();
    toast(AI[aiId].name + ' 님을 내보냈어요');
  }

  /* ---------------------------------------------------------------- 방 메뉴 */
  function openRoomMenu(anchor) {
    const room = Store.room(Store.ui.activeRoomId);
    if (!room) return;
    const menu = $('#ctxMenu');
    menu.innerHTML = `
      <button class="ctx__item" data-act="invite" type="button"><svg viewBox="0 0 24 24"><path d="M15 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8Zm-6 .4a3.4 3.4 0 1 0 0-6.8 3.4 3.4 0 0 0 0 6.8ZM15 13c-2.8 0-5.6 1.3-5.6 3.2v1.6c0 .5.4.9.9.9h9.4c.5 0 .9-.4.9-.9v-1.6c0-1.9-2.8-3.2-5.6-3.2ZM9 14.6c-2.3 0-4.9 1.1-4.9 2.8v1.4c0 .5.4.9.9.9h3.6v-1.7c0-1.2.7-2.3 1.8-3.1-.4-.2-1-.3-1.4-.3Z"/></svg>친구 초대</button>
      <button class="ctx__item" data-act="members" type="button"><svg viewBox="0 0 24 24"><path d="M4 7h16v2H4zm0 5h16v2H4zm0 5h16v2H4z"/></svg>멤버 관리</button>
      <button class="ctx__item" data-act="rename" type="button"><svg viewBox="0 0 24 24"><path d="M4 20h4l10-10a2.1 2.1 0 0 0-3-3L5 17l-1 3Zm14.7-14.7 1-1a2.1 2.1 0 0 0-3-3l-1 1 3 3Z"/></svg>방 이름 바꾸기</button>
      <div class="ctx__sep"></div>
      <button class="ctx__item is-danger" data-act="leave" type="button"><svg viewBox="0 0 24 24"><path d="M10 4H5a1 1 0 0 0-1 1v14a1 1 0 0 0 1 1h5v-2H6V6h4V4Zm5.3 3.3-1.4 1.4 2.3 2.3H9v2h6.2l-2.3 2.3 1.4 1.4L19 12l-3.7-4.7Z"/></svg>채팅방 나가기</button>`;
    const r = anchor.getBoundingClientRect();
    menu.hidden = false;
    const w = 200, h = menu.offsetHeight;
    menu.style.left = clamp(r.right - w, 8, window.innerWidth - w - 8) + 'px';
    menu.style.top = clamp(r.bottom + 6, 8, window.innerHeight - h - 8) + 'px';
    menu.dataset.room = room.id;
    $$('.ctx__item', menu).forEach((b) => b.addEventListener('click', () => {
      const act = b.dataset.act;
      menu.hidden = true;
      if (act === 'invite') openInviteModal(room.id);
      if (act === 'members') openMembersDrawer();
      if (act === 'rename') openRenameModal(room.id);
      if (act === 'leave') confirmLeave(room.id);
    }));
  }

  function openRenameModal(roomId) {
    const room = Store.room(roomId);
    openModal({
      title: '방 이름 바꾸기',
      body: `<input class="field" id="roomNameInput" value="${esc(room.name || roomTitle(room))}" maxlength="30" placeholder="방 이름">`,
      footer: `<button class="btn btn--ghost" data-close type="button">취소</button><button class="btn btn--kakao" id="renameOk" type="button">저장</button>`,
      onMount(root) {
        const input = $('#roomNameInput', root);
        setTimeout(() => { input.focus(); input.select(); }, 80);
        $('#renameOk', root).addEventListener('click', () => {
          const v = input.value.trim();
          room.name = v && v !== roomTitle(room) ? v : null;
          Store.save(); closeModal(); renderChat(); renderChats();
        });
        input.addEventListener('keydown', (e) => { if (e.key === 'Enter') $('#renameOk', root).click(); });
      }
    });
  }

  function confirmLeave(roomId) {
    const room = Store.room(roomId);
    if (roomId === FEED_ROOM) {
      toast('모바일 뭉치 방은 항상 위에 고정돼 있어요', 'warn');
      return;
    }
    openModal({
      title: '채팅방을 나갈까요?',
      sub: `${esc(roomTitle(room))} · 이 기기에서 대화가 사라져요`,
      body: `<div class="empty" style="padding:10px 0 18px"><div class="empty__art">🚪</div>시트에 쌓인 작업 기록은 지워지지 않아요.</div>`,
      footer: `<button class="btn btn--ghost" data-close type="button">취소</button><button class="btn btn--danger" id="leaveOk" type="button">나가기</button>`,
      onMount(root) {
        $('#leaveOk', root).addEventListener('click', () => {
          closeModal();
          Store.removeRoom(roomId);
          if (!Store.rooms.length) {
            const r = Store.addRoom(['mungchi']);
            Store.push(r.id, { from: 'system', text: '뭉치 님과 1:1 채팅을 시작했어요.' });
            Store.ui.activeRoomId = r.id; Store.save();
          }
          renderPanel(); renderChat(); renderRailBadge();
          toast('채팅방을 나왔어요');
        });
      }
    });
  }

  /* ---------------------------------------------------------------- 새 채팅 */
  function openNewChatModal() {
    const body = `<div class="pick-list">${AI_ORDER.map((id) => `
      <button class="pick" data-pick="${id}" type="button">
        ${avatarHTML(id, 40)}
        <span class="pick__body">
          <span class="pick__name">${esc(AI[id].name)} <i class="badge-role" data-ai="${id}">${esc(AI[id].role)}</i></span>
          <span class="pick__status">${esc(AI[id].status)}</span>
        </span>
        <span class="pick__check"><svg viewBox="0 0 24 24"><path d="M9.6 16.8 5 12.2l1.5-1.5 3.1 3.1 8-8L19.1 7z"/></svg></span>
      </button>`).join('')}</div>
      <p style="padding:8px 12px 2px;font-size:11.5px;color:var(--text-3)">한 명만 고르면 1:1, 여러 명을 고르면 단톡방이 열려요.</p>`;
    openModal({
      title: '새 채팅',
      sub: '대화할 AI를 골라 주세요',
      body,
      footer: `<button class="btn btn--ghost" data-close type="button">취소</button>
               <button class="btn btn--kakao" id="newOk" type="button" disabled>시작</button>`,
      onMount(root) {
        const sel = new Set();
        const btn = $('#newOk', root);
        $$('.pick', root).forEach((b) => b.addEventListener('click', () => {
          const id = b.dataset.pick;
          if (sel.has(id)) { sel.delete(id); b.classList.remove('is-checked'); }
          else { sel.add(id); b.classList.add('is-checked'); }
          btn.disabled = sel.size === 0;
          btn.textContent = sel.size > 1 ? sel.size + '명과 단톡방' : '시작';
        }));
        btn.addEventListener('click', () => {
          if (!sel.size) return;
          const ids = AI_ORDER.filter((x) => sel.has(x));
          closeModal();
          if (ids.length === 1) { openFriend(ids[0]); return; }
          const room = Store.addRoom(ids);
          ids.forEach((id) => Store.push(room.id, { from: 'system', text: `${AI[id].name} 님이 들어왔습니다.`, joined: id }));
          Store.ui.panel = 'chats';
          renderPanel();
          openRoom(room.id);
          toast(roomTitle(room) + ' 단톡방을 열었어요');
        });
      }
    });
  }

  /* ---------------------------------------------------------------- 모달 / 드로어 */
  let modalEsc = null;
  function openModal(opts) {
    const root = $('#modalRoot');
    root.innerHTML = `<div class="modal-backdrop" data-close></div>
      <div class="modal ${opts.wide ? 'modal--wide' : ''}" role="dialog" aria-modal="true">
        <div class="modal__head">
          <h3 class="modal__title">${opts.title || ''}</h3>
          <button class="iconbtn iconbtn--sm" data-close type="button" aria-label="닫기">
            <svg viewBox="0 0 24 24"><path d="M6.2 6.2a1 1 0 0 1 1.4 0L12 10.6l4.4-4.4a1 1 0 1 1 1.4 1.4L13.4 12l4.4 4.4a1 1 0 0 1-1.4 1.4L12 13.4l-4.4 4.4a1 1 0 0 1-1.4-1.4L10.6 12 6.2 7.6a1 1 0 0 1 0-1.4Z"/></svg>
          </button>
        </div>
        ${opts.sub ? `<p class="modal__sub">${opts.sub}</p>` : ''}
        <div class="modal__body">${opts.body || ''}</div>
        ${opts.footer ? `<div class="modal__foot">${opts.footer}</div>` : ''}
      </div>`;
    root.style.pointerEvents = 'auto';
    $$('[data-close]', root).forEach((b) => b.addEventListener('click', () => closeModal()));
    if (opts.onMount) opts.onMount(root);
    modalEsc = (e) => { if (e.key === 'Escape') closeModal(); };
    document.addEventListener('keydown', modalEsc);
  }
  function closeModal() {
    const root = $('#modalRoot');
    const m = $('.modal', root);
    if (!m) return;
    const bd = $('.modal-backdrop', root);
    m.style.animation = 'modalOut 180ms var(--ease-out) forwards';
    if (bd) bd.style.animation = 'fadeOut 180ms forwards';
    setTimeout(() => { root.innerHTML = ''; root.style.pointerEvents = 'none'; }, 180);
    if (modalEsc) { document.removeEventListener('keydown', modalEsc); modalEsc = null; }
  }

  let drawerEsc = null;
  function openDrawer(opts) {
    const root = $('#drawerRoot');
    root.innerHTML = `<div class="drawer-backdrop" data-close></div>
      <aside class="drawer" role="dialog" aria-modal="true">
        <div class="drawer__head">
          <h3 class="drawer__title">${opts.title}</h3>
          <button class="iconbtn iconbtn--sm" data-close type="button" aria-label="닫기">
            <svg viewBox="0 0 24 24"><path d="M6.2 6.2a1 1 0 0 1 1.4 0L12 10.6l4.4-4.4a1 1 0 1 1 1.4 1.4L13.4 12l4.4 4.4a1 1 0 0 1-1.4 1.4L12 13.4l-4.4 4.4a1 1 0 0 1-1.4-1.4L10.6 12 6.2 7.6a1 1 0 0 1 0-1.4Z"/></svg>
          </button>
        </div>
        <div class="drawer__body">${opts.body}</div>
        ${opts.footer ? `<div class="drawer__foot">${opts.footer}</div>` : ''}
      </aside>`;
    root.style.pointerEvents = 'auto';
    $$('[data-close]', root).forEach((b) => b.addEventListener('click', () => closeDrawer()));
    if (opts.onMount) opts.onMount(root);
    drawerEsc = (e) => { if (e.key === 'Escape') closeDrawer(); };
    document.addEventListener('keydown', drawerEsc);
  }
  function closeDrawer() {
    const root = $('#drawerRoot');
    const d = $('.drawer', root);
    if (!d) return;
    d.style.animation = 'drawerOut 220ms var(--ease-out) forwards';
    const bd = $('.drawer-backdrop', root);
    if (bd) bd.style.animation = 'fadeOut 220ms forwards';
    setTimeout(() => { root.innerHTML = ''; root.style.pointerEvents = 'none'; }, 220);
    if (drawerEsc) { document.removeEventListener('keydown', drawerEsc); drawerEsc = null; }
  }

  /* ---------------------------------------------------------------- 이모티콘 피커 */
  let emojiFamily = 'mungchi';
  function openEmoji() {
    const pop = $('#emojiPop');
    if (!pop.hidden) { closeEmoji(); return; }
    pop.hidden = false;
    renderEmojiTabs();
    renderEmojiGrid();
    $('#emojiSearch').value = '';
    setTimeout(() => $('#emojiSearch').focus(), 60);
  }
  function closeEmoji() { $('#emojiPop').hidden = true; }

  function renderEmojiTabs() {
    const tabs = [{ id: 'recent', label: '최근', short: '최', n: Store.recent.length }].concat(window.Stickers.tabs);
    $('#emojiTabs').innerHTML = tabs.map((t) => `
      <button class="emoji-tab${t.id === emojiFamily ? ' is-active' : ''}" data-tab="${t.id}" type="button">
        ${esc(t.label)} <span class="emoji-tab__n">${t.n}</span>
      </button>`).join('');
    $$('.emoji-tab', $('#emojiTabs')).forEach((b) => b.addEventListener('click', () => {
      emojiFamily = b.dataset.tab;
      $('#emojiSearch').value = '';
      renderEmojiTabs(); renderEmojiGrid();
    }));
  }

  function renderEmojiGrid() {
    const grid = $('#emojiGrid');
    const q = $('#emojiSearch').value.trim();
    let items;
    if (q) items = window.Stickers.search(q);
    else if (emojiFamily === 'recent') items = Store.recent.map((id) => window.Stickers.get(id)).filter(Boolean);
    else items = window.Stickers.list(emojiFamily);
    $('#emojiCount').textContent = items.length;
    if (!items.length) {
      grid.innerHTML = `<div class="empty" style="grid-column:1/-1;padding:40px 10px">${emojiFamily === 'recent' ? '최근 보낸 이모티콘이 없어요.' : '찾는 이모티콘이 없어요.'}</div>`;
      return;
    }
    grid.innerHTML = items.map((s) => `
      <button class="sticker-cell" data-sticker="${s.id}" type="button" title="${esc(s.name)}">
        ${window.Stickers.render(s)}
        <span class="sticker-cell__name">${esc(s.name)}</span>
      </button>`).join('');
    $$('.sticker-cell', grid).forEach((b) => b.addEventListener('click', () => sendSticker(b.dataset.sticker)));
  }

  /* ---------------------------------------------------------------- 📝 공용 메모장 */
  const Notes = {
    items: [],
    pendingDeletes: [],
    lastSync: 0,
    state: 'local',       // local | busy | ok | error
    err: '',
    syncing: false,

    load() {
      try {
        const d = JSON.parse(localStorage.getItem(LS.notes) || '{}');
        this.items = Array.isArray(d.items) ? d.items : [];
        this.pendingDeletes = Array.isArray(d.deletes) ? d.deletes : [];
        this.lastSync = d.at || 0;
      } catch (e) { this.items = []; this.pendingDeletes = []; }
    },
    persist() {
      try {
        localStorage.setItem(LS.notes, JSON.stringify({
          items: this.items, deletes: this.pendingDeletes, at: this.lastSync
        }));
      } catch (e) { toast('메모를 저장하지 못했어요 (저장 공간 부족)', 'warn'); }
    },
    sorted() {
      return this.items.slice().sort((a, b) => {
        const p = (b.pinned ? 1 : 0) - (a.pinned ? 1 : 0);
        if (p) return p;
        return String(b.updated_at || '').localeCompare(String(a.updated_at || ''));
      });
    },
    async save(note) {
      const now = new Date();
      const stamp = now.getFullYear() + '-' + String(now.getMonth() + 1).padStart(2, '0') + '-' + String(now.getDate()).padStart(2, '0')
        + ' ' + String(now.getHours()).padStart(2, '0') + ':' + String(now.getMinutes()).padStart(2, '0') + ':' + String(now.getSeconds()).padStart(2, '0');
      let item = note.id ? this.items.find((x) => x.id === note.id) : null;
      if (item) {
        item.title = note.title; item.content = note.content; item.pinned = !!note.pinned;
        item.updated_at = stamp; item.dirty = true;
      } else {
        item = {
          id: 'local_' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6),
          title: note.title, content: note.content, pinned: !!note.pinned,
          updated_at: stamp, dirty: true
        };
        this.items.push(item);
      }
      this.persist(); renderNotes();
      await this.sync();
      return item;
    },
    async remove(id) {
      const item = this.items.find((x) => x.id === id);
      this.items = this.items.filter((x) => x.id !== id);
      if (id && id.indexOf('local_') !== 0) this.pendingDeletes.push(id);
      this.persist(); renderNotes();
      await this.sync();
      return !!item;
    },
    async togglePin(id) {
      const item = this.items.find((x) => x.id === id);
      if (!item) return;
      item.pinned = !item.pinned;
      item.dirty = true;
      this.persist(); renderNotes();
      await this.sync();
    },
    async sync() {
      if (this.syncing) return;
      if (!Connector.hasRelay()) { this.state = 'local'; renderNotes(); return; }
      this.syncing = true;
      this.state = 'busy'; renderNotes();
      let failed = false;
      try {
        // 1) 이 기기에서 쓴·고친 메모 올리기
        for (const n of this.items.filter((x) => x.dirty)) {
          try {
            const d = await Connector.notesSave({
              id : n.id.indexOf('local_') === 0 ? '' : n.id,
              title: n.title, content: n.content, pinned: n.pinned
            });
            if (d && d.ok !== false) {
              n.id = d.id || n.id;
              n.updated_at = d.updated_at || n.updated_at;
              n.dirty = false;
            }
          } catch (e) { failed = true; }
        }
        // 2) 지운 메모 시트에서도 지우기
        for (const id of this.pendingDeletes.slice()) {
          try {
            await Connector.notesDelete(id);
            this.pendingDeletes = this.pendingDeletes.filter((x) => x !== id);
          } catch (e) { failed = true; }
        }
        // 3) 시트에서 최신 목록
        const remote = await Connector.notesList();
        const merged = [];
        (remote || []).forEach((r) => {
          const local = this.items.find((x) => x.id === r.id);
          if (local && local.dirty) merged.push(local);
          else merged.push({ id: r.id, title: r.title, content: r.content, pinned: !!r.pinned, updated_at: r.updated_at, dirty: false });
        });
        this.items.filter((x) => x.dirty && x.id.indexOf('local_') === 0).forEach((x) => {
          if (!merged.some((m) => m.id === x.id)) merged.push(x);
        });
        this.items = merged;
        this.lastSync = Date.now();
        this.persist();
        this.state = failed ? 'error' : 'ok';
        if (failed) this.err = '일부 메모가 아직 안 올라갔어요';
      } catch (e) {
        this.state = 'error';
        this.err = errText(e);
      } finally {
        this.syncing = false;
        renderNotes();
      }
    }
  };

  function noteIsCode(n) {
    const c = String(n.content || '');
    if (!c) return false;
    return c.indexOf('\n') < 0 && looksLikeCmd(c);
  }

  function noteHTML(n) {
    const body = String(n.content || '');
    return `<li class="note${n.pinned ? ' is-pinned' : ''}" data-note="${esc(n.id)}">
      <div class="note__head">
        <span class="note__pin">${n.pinned ? '★' : '☆'}</span>
        <span class="note__title">${esc(n.title || '')}</span>
        <span class="note__time">${n.updated_at ? listTime(parseSheetTime(n.updated_at)) : ''}</span>
      </div>
      ${body ? `<div class="note__body${noteIsCode(n) ? ' is-code' : ''}">${esc(body)}</div>` : ''}
      <div class="note__acts">
        <button class="note__act note__act--copy" data-note-copy="${esc(n.id)}" type="button">복사</button>
        <button class="note__act" data-note-pin="${esc(n.id)}" type="button">${n.pinned ? '고정 해제' : '★ 고정'}</button>
        <button class="note__act" data-note-edit="${esc(n.id)}" type="button">수정</button>
        <button class="note__act note__act--del" data-note-del="${esc(n.id)}" type="button">삭제</button>
      </div>
    </li>`;
  }

  function renderNotes() {
    const ul = $('#noteList');
    if (!ul) return;
    const list = Notes.sorted();
    ul.innerHTML = list.map(noteHTML).join('');
    const empty = $('#notesEmpty');
    if (empty) empty.hidden = list.length > 0;
    const st = $('#notesState');
    if (!st) return;
    st.className = 'notes-bar__state';
    if (!Connector.hasRelay()) {
      st.textContent = '이 기기에만 저장됨 · 시트를 연결하면 폰과 같이 써요';
      st.classList.add('is-off');
    } else if (Notes.state === 'busy') {
      st.textContent = '시트와 맞추는 중…';
      st.classList.add('is-busy');
    } else if (Notes.state === 'error') {
      st.textContent = '시트 연결 실패 — 이 기기에 저장돼 있어요';
      st.classList.add('is-off');
    } else if (Notes.lastSync) {
      st.textContent = '폰·PC 동기화 · ' + listTime(Notes.lastSync);
      st.classList.add('is-ok');
    } else {
      st.textContent = '↻ 동기화를 눌러 시트와 맞춰 주세요';
    }
  }

  function openNoteEditor(id) {
    const note = id ? Notes.items.find((x) => x.id === id) : null;
    openModal({
      title: note ? '메모 수정' : '새 메모',
      sub: '폰·PC에서 같이 보여요. 명령어·주소·할 일을 적어 두세요.',
      wide: true,
      body: `<div class="note-editor">
        <input class="field" id="noteTitle" maxlength="80" placeholder="제목 (예: KDP 업데이트 명령)" value="${esc(note ? note.title : '')}">
        <textarea class="field" id="noteBody" placeholder="내용을 붙여넣거나 적으세요" style="margin-top:8px">${esc(note ? note.content : '')}</textarea>
        <label class="note-editor__row" style="cursor:pointer">
          <span class="switch ${note && note.pinned ? 'is-on' : ''}" id="notePinned"></span>
          <span style="font-size:12.5px;color:var(--text-2)">위에 고정하기</span>
        </label>
      </div>`,
      footer: `${note ? '<button class="btn btn--danger" id="noteDelete" type="button">삭제</button>' : ''}
               <button class="btn btn--ghost" data-close type="button">취소</button>
               <button class="btn btn--kakao" id="noteSave" type="button">저장</button>`,
      onMount(root) {
        const sw = $('#notePinned', root);
        sw.addEventListener('click', () => sw.classList.toggle('is-on'));
        setTimeout(() => { const t = $('#noteTitle', root); if (t && !note) t.focus(); }, 90);
        $('#noteSave', root).addEventListener('click', async () => {
          const title = $('#noteTitle', root).value.trim();
          const content = $('#noteBody', root).value;
          if (!title && !content.trim()) return toast('제목이나 내용을 적어 주세요', 'warn');
          closeModal();
          await Notes.save({ id: note ? note.id : '', title, content, pinned: sw.classList.contains('is-on') });
          toast(Connector.hasRelay() ? '메모를 저장했어요' : '메모를 이 기기에 저장했어요');
        });
        const del = $('#noteDelete', root);
        if (del) del.addEventListener('click', () => { closeModal(); setTimeout(() => confirmNoteDelete(note.id), 180); });
      }
    });
  }

  function confirmNoteDelete(id) {
    const n = Notes.items.find((x) => x.id === id);
    if (!n) return;
    openModal({
      title: '메모를 지울까요?',
      sub: (n.title || short(n.content, 40) || '메모'),
      body: `<div class="empty" style="padding:8px 0 14px"><div class="empty__art">🗑</div>폰·PC 시트에서도 같이 지워져요.</div>`,
      footer: `<button class="btn btn--ghost" data-close type="button">취소</button>
               <button class="btn btn--danger" id="noteDelOk" type="button">지우기</button>`,
      onMount(root) {
        $('#noteDelOk', root).addEventListener('click', async () => {
          closeModal();
          await Notes.remove(id);
          toast('메모를 지웠어요');
        });
      }
    });
  }

  /* ---------------------------------------------------------------- 설정 */
  // 시트 주소는 저장소에 남기지 않는다. #sheet=... 로 한 번 열면 localStorage에 저장되고 주소창에서 지운다.
  function sheetUrlFromHash() {
    const m = location.hash.match(/[#&]sheet=([^&]+)/);
    if (!m) return '';
    const url = decodeURIComponent(m[1]);
    Connector.save({ sheetUrl: url });
    history.replaceState(null, '', location.pathname + location.search);
    return url;
  }

  function openSettings(tab) {
    const cfg = Connector.cfg();
    const sheetUrl = cfg.sheetUrl || '';
    const body = `
      <div class="set-row">
        <div class="set-row__body">
          <div class="set-row__t">뭉치 · Google Sheet</div>
          <div class="set-row__d">내 드라이브의 <b>Pickle Desk 작업함</b>에 메시지를 쌓고, 뭉치가 5분마다 확인해 답해요.</div>
        </div>
        <span class="connpill__dot ${cfg.relayUrl ? 'is-ok' : 'is-off'}" style="flex:none"></span>
      </div>
      <div style="padding:0 10px 10px">
        <div class="copybox">
          <code>${sheetUrl ? esc(shortUrl(sheetUrl)) : '시트 URL을 붙여넣어 주세요'}</code>
          <button class="btn btn--ghost btn--sm" data-open-sheet type="button" ${sheetUrl ? '' : 'disabled'}>열기</button>
        </div>
        <input class="field" id="cfgSheet" style="margin-top:8px" placeholder="Pickle Desk 작업함 URL (https://docs.google.com/spreadsheets/d/…)" value="${esc(sheetUrl)}">
        <input class="field" id="cfgRelay" style="margin-top:8px" placeholder="Apps Script 웹앱 URL (https://script.google.com/macros/s/…/exec)" value="${esc(cfg.relayUrl)}">
        <input class="field" id="cfgKey" placeholder="릴레이 키 (Code.gs 의 KEY)" value="${esc(cfg.relayKey)}">
      </div>

      <div class="set-row">
        <div class="set-row__body">
          <div class="set-row__t">PC 오피스 · 4대장</div>
          <div class="set-row__d">용민 님 PC의 코덱스·클로드·제미나이·그록 CLI가 <b>0원</b>으로 답해요.</div>
        </div>
        <span class="connpill__dot ${cfg.bridgeUrl ? 'is-ok' : 'is-off'}" style="flex:none"></span>
      </div>
      <div style="padding:0 10px 10px">
        <input class="field" id="cfgBridge" placeholder="PC 오피스 주소 (https://…ngrok-free.dev)" value="${esc(cfg.bridgeUrl)}">
        <input class="field" id="cfgToken" placeholder="브리지 토큰 (Authorization: Bearer …)" value="${esc(cfg.bridgeToken)}">
        <label class="set-row" style="padding:10px 2px 2px;cursor:pointer">
          <div class="set-row__body">
            <div class="set-row__t">브리지 직접 호출</div>
            <div class="set-row__d">시트를 거치지 않고 PC에 바로 물어요. (PC 브리지가 CORS를 허용해야 동작)</div>
          </div>
          <span class="switch ${cfg.direct ? 'is-on' : ''}" id="swDirect"></span>
        </label>
      </div>

      <div class="set-row">
        <div class="set-row__body">
          <div class="set-row__t">말 걸면 방 전체가 답하기</div>
          <div class="set-row__d">끄면 @멘션한 AI만 답해요.</div>
        </div>
        <span class="switch ${cfg.autoAll ? 'is-on' : ''}" id="swAuto"></span>
      </div>

      <div style="padding:10px">
        <button class="btn btn--kakao" id="testConn" type="button" style="width:100%">연결 테스트</button>
        <div id="testResult" style="font-size:11.5px;color:var(--text-3);padding:10px 2px 0;line-height:1.6"></div>
      </div>

      <details style="padding:6px 10px 10px">
        <summary style="font-size:12.5px;font-weight:700;cursor:pointer;padding:8px 2px">시트 연결 3분 설정 (Apps Script)</summary>
        <div class="step"><span class="step__n">1</span><div class="step__body">시트를 열고 <b>확장 프로그램 → Apps Script</b>를 누르세요.</div></div>
        <div class="step"><span class="step__n">2</span><div class="step__body"><b>Code.gs</b> 내용을 싹 지우고 아래 코드를 붙여넣으세요.
          <div class="copybox"><code>apps-script/Code.gs · v1.2.0 (모바일 피드·메모장·대리 초안)</code><button class="btn btn--ghost btn--sm" id="copyCode" type="button">코드 복사</button></div>
        </div></div>
        <div class="step"><span class="step__n">3</span><div class="step__body"><b>배포 → 새 배포</b> · 유형 <b>웹 앱</b> · 실행 계정 <b>나</b> · 액세스 <b>모든 사용자</b> → <b>배포</b>.<br><span style="color:var(--warn);font-weight:700">이미 배포했던 경우:</span> 배포 → <b>배포 관리</b> → 연필(수정) → 버전 <b>새 버전</b> → <b>배포</b>. 저장만 하면 반영되지 않아요.</div></div>
        <div class="step"><span class="step__n">4</span><div class="step__body">나온 <b>웹 앱 URL</b>(/exec)을 위 칸에 붙여넣고 <b>연결 테스트</b>.</div></div>
        <div class="step"><span class="step__n">5</span><div class="step__body"><b>⚡ 뭉치 대리·초안</b>을 쓰려면 같은 URL·키를 PC 오피스 <b>⚙ 연결 정보</b>에도 저장하세요. PC가 켜져 있을 때 10초마다 확인해 20~40초 안에 대리 초안을 달아 줘요.</div></div>
        <p style="font-size:11px;color:var(--text-3);line-height:1.55;padding:2px 4px">시트는 비공개로 두고, 이 앱만 릴레이 키로 접근해요. 브리지 토큰은 Code.gs의 스크립트 속성에 넣으면 브라우저에 남지 않아요.</p>
      </details>

      <div class="set-row">
        <div class="set-row__body"><div class="set-row__t">다크 모드</div><div class="set-row__d">카카오 나이트 팔레트로 전환</div></div>
        <span class="switch ${document.documentElement.dataset.theme === 'dark' ? 'is-on' : ''}" id="swTheme"></span>
      </div>
      <div class="set-row">
        <div class="set-row__body"><div class="set-row__t">PIN 잠금</div><div class="set-row__d">지금 PIN을 새 4자리로 바꿔요.</div></div>
        <button class="btn btn--ghost btn--sm" id="pinChange" type="button">변경</button>
      </div>
      <div class="set-row">
        <div class="set-row__body"><div class="set-row__t">대화 내보내기</div><div class="set-row__d">모든 방을 JSON 파일로 저장해요.</div></div>
        <button class="btn btn--ghost btn--sm" id="exportChats" type="button">저장</button>
      </div>
      <div class="set-row">
        <div class="set-row__body"><div class="set-row__t" style="color:var(--danger)">이 기기 데이터 지우기</div><div class="set-row__d">대화·설정·PIN을 모두 지워요. 되돌릴 수 없어요.</div></div>
        <button class="btn btn--danger btn--sm" id="wipe" type="button">지우기</button>
      </div>`;
    openModal({
      title: '설정',
      wide: true,
      body,
      footer: `<button class="btn btn--kakao" id="saveCfg" type="button">저장</button>`,
      onMount(root) {
        const get = (s) => $(s, root);
        const cfgNow = Connector.cfg();
        const swDirect = get('#swDirect'), swAuto = get('#swAuto'), swTheme = get('#swTheme');
        swDirect.addEventListener('click', () => swDirect.classList.toggle('is-on'));
        swAuto.addEventListener('click', () => swAuto.classList.toggle('is-on'));
        swTheme.addEventListener('click', () => { toggleTheme(); swTheme.classList.toggle('is-on'); });
        get('[data-open-sheet]').addEventListener('click', () => window.open(sheetUrl, '_blank', 'noopener'));
        get('#saveCfg').addEventListener('click', () => {
          Connector.save({
            relayUrl: get('#cfgRelay').value.trim(),
            relayKey: get('#cfgKey').value.trim() || 'pickle-desk-0903',
            bridgeUrl: get('#cfgBridge').value.trim(),
            bridgeToken: get('#cfgToken').value.trim(),
            sheetUrl: get('#cfgSheet').value.trim(),
            direct: swDirect.classList.contains('is-on'),
            autoAll: swAuto.classList.contains('is-on')
          });
          closeModal(); updateConnPill(); toast('설정을 저장했어요');
        });
        get('#testConn').addEventListener('click', async () => {
          const box = get('#testResult');
          Connector.save({
            relayUrl: get('#cfgRelay').value.trim(),
            relayKey: get('#cfgKey').value.trim() || 'pickle-desk-0903',
            bridgeUrl: get('#cfgBridge').value.trim(),
            bridgeToken: get('#cfgToken').value.trim(),
            sheetUrl: get('#cfgSheet').value.trim(),
            direct: swDirect.classList.contains('is-on')
          });
          box.innerHTML = '확인 중…';
          const st = await Connector.ping();
          const lines = [];
          if (st.relay) lines.push(st.relay.ok ? `✅ 시트 연결됨 ${esc(st.relay.sheet || '')}` : `❌ 시트: ${esc(st.relay.error)}`);
          if (st.bridge) lines.push(st.bridge.ok ? `✅ PC 오피스 연결됨 · ${esc((st.bridge.agents || []).join(', '))}` : `❌ PC: ${esc(st.bridge.error)}`);
          if (!lines.length) lines.push('연결 정보가 비어 있어요.');
          box.innerHTML = lines.join('<br>');
          S.conn = st; updateConnPill();
        });
        get('#copyCode').addEventListener('click', async () => {
          try {
            // 캐시된 옛 버전이 아니라 지금 배포된 Code.gs(v1.1.0 — feed/notes 포함)를 가져온다
            const res = await fetch('apps-script/Code.gs?t=' + Date.now(), { cache: 'no-store' });
            if (!res.ok) throw new Error('fetch ' + res.status);
            const txt = await res.text();
            if (txt.indexOf('notes_save') < 0 || txt.indexOf('proxy_poll') < 0) throw new Error('old version');
            const ok = await copyToClipboard(txt);
            if (!ok) throw new Error('clipboard');
            toast('최신 Code.gs(v1.2.0)를 복사했어요 · 붙여넣고 새 버전으로 배포하세요');
          } catch (e) {
            toast('복사에 실패했어요 · apps-script/Code.gs 파일을 열어 주세요', 'warn');
          }
        });
        get('#pinChange').addEventListener('click', () => { closeModal(); setTimeout(openPinChange, 150); });
        get('#exportChats').addEventListener('click', () => {
          const blob = new Blob([JSON.stringify({ rooms: Store.rooms, msgs: Store.msgs, exportedAt: new Date().toISOString() }, null, 2)], { type: 'application/json' });
          const a = document.createElement('a');
          a.href = URL.createObjectURL(blob);
          a.download = 'pickle-desk-chats-' + new Date().toISOString().slice(0, 10) + '.json';
          a.click();
          toast('대화를 내려받았어요');
        });
        get('#wipe').addEventListener('click', () => {
          openModal({
            title: '정말 모두 지울까요?',
            sub: '이 기기의 대화·설정·PIN이 사라져요. 시트 기록은 그대로예요.',
            body: '',
            footer: `<button class="btn btn--ghost" data-close type="button">취소</button><button class="btn btn--danger" id="wipeOk" type="button">지우기</button>`,
            onMount(r2) {
              $('#wipeOk', r2).addEventListener('click', () => {
                localStorage.removeItem(LS.rooms); localStorage.removeItem(LS.msgs);
                localStorage.removeItem(LS.ui); localStorage.removeItem(LS.recent);
                localStorage.removeItem(LS.pin); Connector.clear();
                location.reload();
              });
            }
          });
        });
      }
    });
  }

  /* ---------------------------------------------------------------- PIN */
  async function sha(text) {
    try {
      const buf = await crypto.subtle.digest('SHA-256', new TextEncoder().encode('pd:' + text));
      return Array.from(new Uint8Array(buf)).map((b) => b.toString(16).padStart(2, '0')).join('');
    } catch (e) { return 'plain:' + text; }
  }
  function getPinHash() { return localStorage.getItem(LS.pin) || ''; }
  async function setPin(pin) { localStorage.setItem(LS.pin, await sha(pin)); }
  async function checkPin(pin) {
    const h = getPinHash();
    if (!h) return pin === '0903';
    return h === (await sha(pin));
  }

  function buildPad() {
    const pad = $('#lockPad');
    const keys = ['1', '2', '3', '4', '5', '6', '7', '8', '9', 'fn', '0', 'del'];
    pad.innerHTML = keys.map((k) => {
      if (k === 'fn') return `<button class="key key--fn" data-key="reset" type="button">지움</button>`;
      if (k === 'del') return `<button class="key key--fn" data-key="del" type="button">⌫</button>`;
      return `<button class="key" data-key="${k}" type="button">${k}</button>`;
    }).join('');
    $$('.key', pad).forEach((b) => b.addEventListener('click', () => onKey(b.dataset.key)));
  }

  let pinBuf = '';
  async function onKey(k) {
    if (k === 'del') { pinBuf = pinBuf.slice(0, -1); paintDots(); return; }
    if (k === 'reset') { pinBuf = ''; paintDots(); $('#lockHint').textContent = '4자리 PIN을 눌러 주세요'; return; }
    if (!/^\d$/.test(k)) return;
    if (pinBuf.length >= 4) return;
    pinBuf += k;
    paintDots();
    if (pinBuf.length === 4) {
      const pin = pinBuf;
      const ok = await checkPin(pin);
      if (ok) {
        sessionStorage.setItem('pd.unlocked', '1');
        unlockApp();
      } else {
        const lock = $('#lockScreen');
        lock.classList.add('is-shake');
        $('#lockHint').textContent = 'PIN이 맞지 않아요';
        setTimeout(() => { lock.classList.remove('is-shake'); pinBuf = ''; paintDots(); $('#lockHint').textContent = '다시 눌러 주세요'; }, 520);
      }
    }
  }
  function paintDots() {
    $$('#lockDots i').forEach((d, i) => d.classList.toggle('is-on', i < pinBuf.length));
  }

  function openPinChange() {
    openModal({
      title: 'PIN 변경',
      sub: '새 4자리 PIN을 입력하세요',
      body: `<input class="field" id="pinNew" inputmode="numeric" maxlength="4" placeholder="새 PIN 4자리" style="text-align:center;letter-spacing:.4em;font-size:18px">
             <input class="field" id="pinNew2" inputmode="numeric" maxlength="4" placeholder="한 번 더" style="text-align:center;letter-spacing:.4em;font-size:18px">`,
      footer: `<button class="btn btn--ghost" data-close type="button">취소</button><button class="btn btn--kakao" id="pinOk" type="button">저장</button>`,
      onMount(root) {
        $('#pinOk', root).addEventListener('click', async () => {
          const a = $('#pinNew', root).value, b = $('#pinNew2', root).value;
          if (!/^\d{4}$/.test(a)) return toast('숫자 4자리로 정해 주세요', 'warn');
          if (a !== b) return toast('두 번 입력한 PIN이 달라요', 'warn');
          await setPin(a);
          closeModal(); toast('PIN을 바꿨어요');
        });
      }
    });
  }

  $('#lockForgot')?.addEventListener('click', () => {
    openModal({
      title: 'PIN을 잊으셨나요?',
      sub: '이 잠금은 이 브라우저에만 있는 화면 잠금이에요.',
      body: `<p style="font-size:12.5px;color:var(--text-2);line-height:1.65;padding:6px 6px 2px">
        대화 기록과 시트는 그대로 두고, PIN만 새로 정할 수 있어요. PIN을 아는 사람이 이 기기를 쓰는 경우가 아니라면 아래 버튼으로 재설정하세요.</p>`,
      footer: `<button class="btn btn--ghost" data-close type="button">취소</button><button class="btn btn--kakao" id="forgotOk" type="button">PIN 새로 정하기</button>`,
      onMount(root) {
        $('#forgotOk', root).addEventListener('click', () => {
          localStorage.removeItem(LS.pin);
          closeModal();
          sessionStorage.setItem('pd.unlocked', '1');
          unlockApp();
          setTimeout(openPinChange, 400);
        });
      }
    });
  });

  function unlockApp() {
    const lock = $('#lockScreen');
    lock.style.transition = 'opacity 320ms ease, transform 320ms cubic-bezier(.22,1.24,.36,1)';
    lock.style.opacity = '0';
    lock.style.transform = 'scale(1.02)';
    setTimeout(() => {
      lock.style.display = 'none';
      $('#app').hidden = false;
      boot();
    }, 300);
  }

  /* ---------------------------------------------------------------- 연결 상태 */
  async function updateConnPill() {
    const cfg = Connector.cfg();
    const dot = $('#connDot'), txt = $('#connText');
    dot.className = 'connpill__dot';
    if (!cfg.relayUrl && !cfg.bridgeUrl) {
      txt.textContent = '연결 필요 · 눌러서 설정';
      dot.classList.add('is-warn');
      return;
    }
    txt.textContent = '연결 확인 중…';
    const st = await Connector.ping();
    S.conn = st;
    const okR = st.relay && st.relay.ok;
    const okB = st.bridge && st.bridge.ok;
    if (okR && okB) { txt.textContent = '시트 · PC 연결됨'; dot.classList.add('is-ok'); }
    else if (okR) { txt.textContent = '시트 연결됨 · PC 대기'; dot.classList.add('is-ok'); }
    else if (okB) { txt.textContent = 'PC 연결됨 · 시트 대기'; dot.classList.add('is-ok'); }
    else { txt.textContent = '연결 안 됨 · 눌러서 설정'; dot.classList.add('is-warn'); }
    $$('.dot-online[data-dot]').forEach((d) => d.classList.toggle('is-off', !okB));
  }

  /* ---------------------------------------------------------------- 테마 */
  function applyTheme(t) {
    document.documentElement.dataset.theme = t;
    Store.ui.theme = t;
    Store.save();
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute('content', t === 'dark' ? '#0E1117' : '#FEE500');
  }
  function toggleTheme(e) {
    const next = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
    const x = e && e.clientX ? e.clientX : window.innerWidth / 2;
    const y = e && e.clientY ? e.clientY : 40;
    if (document.startViewTransition) {
      const t = document.startViewTransition(() => applyTheme(next));
      t.ready.then(() => {
        document.documentElement.animate(
          { clipPath: [`circle(0% at ${x}px ${y}px)`, `circle(150% at ${x}px ${y}px)`] },
          { duration: 460, easing: 'cubic-bezier(.65,0,.35,1)', pseudoElement: '::view-transition-new(root)' }
        );
      }).catch(() => {});
    } else {
      applyTheme(next);
    }
  }

  /* ---------------------------------------------------------------- 작성기 */
  function autoGrow() {
    const t = $('#composerInput');
    t.style.height = 'auto';
    t.style.height = Math.min(t.scrollHeight, 132) + 'px';
  }
  function updateSendBtn() {
    const v = $('#composerInput').value.trim();
    $('#sendBtn').classList.toggle('is-ready', !!v);
  }

  const MENTION_HELP = { mungchi: '뭉치 부르기', codex: '개발', claude: '기획', gemini: '리서치', grok: '팩트체크' };

  function detectMention() {
    const t = $('#composerInput');
    const val = t.value;
    const pos = t.selectionStart;
    const before = val.slice(0, pos);
    const m = before.match(/@([가-힣A-Za-z]*)$/);
    if (!m) { hideMention(); return; }
    const q = m[1];
    const room = Store.room(Store.ui.activeRoomId);
    const items = [];
    if ('전체'.includes(q) || !q) items.push({ id: '__all__', name: '전체', role: '방의 모든 AI', all: true });
    AI_ORDER.forEach((id) => {
      const a = AI[id];
      if (!q || a.name.includes(q) || a.role.includes(q) || id.includes(q.toLowerCase())) {
        items.push({ id, name: a.name, role: MENTION_HELP[id] || a.role, inRoom: room && room.members.includes(id) });
      }
    });
    S.mentionItems = items;
    S.mentionIndex = 0;
    renderMentionPop();
  }
  function renderMentionPop() {
    const pop = $('#mentionPop');
    const items = S.mentionItems;
    if (!items || !items.length) { hideMention(); return; }
    pop.hidden = false;
    pop.innerHTML = items.map((it, i) => `
      <button class="mention-item${i === S.mentionIndex ? ' is-active' : ''}${it.all ? ' is-all' : ''}" data-mention="${it.id}" type="button">
        ${it.all ? `<span class="avatar" data-size="30" style="background:linear-gradient(135deg,#FFD86B,#8FBBDD);color:#25303f;font-size:12px">@</span>` : avatarHTML(it.id, 30)}
        <span class="mention-item__txt">
          <b>${esc(it.name)}${it.inRoom === false ? ' <i style="font-style:normal;font-size:9.5px;color:var(--text-3)">초대 필요</i>' : ''}</b>
          <span>${esc(it.role)}</span>
        </span>
      </button>`).join('');
    $$('.mention-item', $('#mentionPop')).forEach((b) => b.addEventListener('click', () => insertMention(b.dataset.mention)));
  }
  function hideMention() { $('#mentionPop').hidden = true; S.mentionItems = []; }
  function insertMention(id) {
    const t = $('#composerInput');
    const val = t.value, pos = t.selectionStart;
    const before = val.slice(0, pos).replace(/@([가-힣A-Za-z]*)$/, '');
    const after = val.slice(pos);
    const name = id === '__all__' ? '전체' : AI[id].name;
    t.value = before + '@' + name + ' ' + after;
    const np = before.length + name.length + 2;
    t.setSelectionRange(np, np);
    hideMention(); updateSendBtn(); autoGrow(); t.focus();
  }

  /* ---------------------------------------------------------------- 부트 */
  let booted = false;
  function boot() {
    if (booted) { renderAll(); return; }
    booted = true;
    sheetUrlFromHash();
    Store.load();
    Notes.load();
    loadFeedState();
    startMungchiPoll();
    startFeedPoll();
    pollFeed();
    renderAll();
    updateConnPill();
    // 첫 실행: 연결이 없으면 부드럽게 안내
    if (!Connector.isLinked() && !localStorage.getItem('pd.seenSetup')) {
      localStorage.setItem('pd.seenSetup', '1');
      setTimeout(() => openFirstRun(), 900);
    }
  }

  function renderAll() {
    renderPanel();
    renderChat();
    renderRailBadge();
    if (Store.ui.panel === 'chats') renderChats();
  }

  function openFirstRun() {
    openModal({
      title: '피클 데스크에 오셨네요 👋',
      sub: '뭉치와 4대장을 이어 주면 바로 대화할 수 있어요.',
      body: `
        <div class="step"><span class="step__n">1</span><div class="step__body"><b>뭉치</b> — 구글 시트 <b>Pickle Desk 작업함</b>에 메시지가 쌓이고, 뭉치가 5분마다 확인해 답해요.</div></div>
        <div class="step"><span class="step__n">2</span><div class="step__body"><b>코덱스·클로드·제미나이·그록</b> — 용민 님 PC 오피스에 물어봐요. <b>0원</b>(PC 구독)으로 답해요.</div></div>
        <p style="font-size:11.5px;color:var(--text-3);line-height:1.6;padding:4px 4px 0">지금은 대화만 써 볼 수 있어요. 연결은 언제든 ⚙ 설정에서 해요.</p>`,
      footer: `<button class="btn btn--ghost" data-close type="button">나중에</button><button class="btn btn--kakao" id="firstSetup" type="button">연결하기</button>`,
      onMount(root) {
        $('#firstSetup', root).addEventListener('click', () => { closeModal(); setTimeout(() => openSettings(), 150); });
      }
    });
  }

  /* ---------------------------------------------------------------- 이벤트 */
  function bind() {
    // rail
    $$('.rail__btn[data-panel]').forEach((b) => b.addEventListener('click', () => {
      Store.ui.panel = b.dataset.panel;
      renderPanel();
    }));
    $('#themeBtn').addEventListener('click', (e) => toggleTheme(e));
    $('#settingsBtn').addEventListener('click', () => openSettings());
    $('#railMe').addEventListener('click', () => openSettings());
    $('#meEditBtn')?.addEventListener('click', () => openSettings());
    $('#panelSearchBtn').addEventListener('click', () => {
      Store.ui.panel = 'search'; renderPanel();
      $('#panelSearchInput').focus();
    });
    $('#newChatBtn').addEventListener('click', openNewChatModal);
    $('#newNoteBtn')?.addEventListener('click', () => openNoteEditor());
    $('#chatsNewBtn')?.addEventListener('click', openNewChatModal);
    $('#chatsEmptyBtn')?.addEventListener('click', openNewChatModal);
    $('#notesEmptyBtn')?.addEventListener('click', () => openNoteEditor());
    $('#notesSyncBtn')?.addEventListener('click', async () => {
      if (!Connector.hasRelay()) return toast('시트 연결이 없어요 · ⚙ 설정에서 이어 주세요', 'warn');
      await Notes.sync();
      toast(Notes.state === 'ok' ? '메모장을 시트와 맞췄어요' : '아직 맞추는 중이에요', Notes.state === 'ok' ? '' : 'warn');
    });

    // 📝 메모장 카드 버튼
    $('#noteList')?.addEventListener('click', async (e) => {
      const copyBtn = e.target.closest('[data-note-copy]');
      const pinBtn = e.target.closest('[data-note-pin]');
      const editBtn = e.target.closest('[data-note-edit]');
      const delBtn = e.target.closest('[data-note-del]');
      if (copyBtn) {
        const n = Notes.items.find((x) => x.id === copyBtn.dataset.noteCopy);
        if (!n) return;
        const payload = n.title && n.content ? (n.title + '\n' + n.content) : (n.title || n.content);
        const ok = await copyToClipboard(payload);
        copyBtn.classList.toggle('is-copied', ok);
        copyBtn.textContent = ok ? '복사됨' : '복사 실패';
        setTimeout(() => { copyBtn.classList.remove('is-copied'); copyBtn.textContent = '복사'; }, 1500);
        if (ok) toast('📋 복사했어요 — 파워쉘·코덱스에 붙여넣으세요');
        return;
      }
      if (pinBtn) { await Notes.togglePin(pinBtn.dataset.notePin); return; }
      if (editBtn) { openNoteEditor(editBtn.dataset.noteEdit); return; }
      if (delBtn) { confirmNoteDelete(delBtn.dataset.noteDel); return; }
    });

    // 📋 말풍선 복사
    $('#chatScroller').addEventListener('click', (e) => {
      const b = e.target.closest('[data-copy-msg]');
      if (b) { e.preventDefault(); copyMessage(b.dataset.copyMsg, b); }
    });
    $('#panelSearchInput').addEventListener('input', (e) => {
      Store.ui.search = e.target.value; renderSearch(); renderFriends(); renderChats();
    });
    $('#panelSearchClose').addEventListener('click', () => {
      Store.ui.search = ''; $('#panelSearchInput').value = '';
      Store.ui.panel = 'friends'; renderPanel();
    });

    // lists (delegation)
    $('#friendList').addEventListener('click', (e) => {
      const room = e.target.closest('[data-open-room]');
      if (room) {
        Store.ui.panel = 'chats'; renderPanel(); openRoom(room.dataset.openRoom); return;
      }
      const b = e.target.closest('[data-open-friend]');
      if (b) openFriend(b.dataset.openFriend);
    });
    $('#panelScroll').addEventListener('click', (e) => {
      const b = e.target.closest('[data-open-room]');
      if (b) { openRoom(b.dataset.openRoom); if (Store.ui.panel === 'search') { Store.ui.panel = 'chats'; renderPanel(); } }
    });

    // chat header
    $('#inviteBtn').addEventListener('click', () => openInviteModal(Store.ui.activeRoomId));
    $('#membersBtn').addEventListener('click', openMembersDrawer);
    $('#roomMenuBtn').addEventListener('click', (e) => openRoomMenu(e.currentTarget));
    $('#chatBack').addEventListener('click', () => {
      document.getElementById('app').classList.remove('is-chat-open');
      renderPanel();
    });

    // composer
    const input = $('#composerInput');
    input.addEventListener('input', () => { updateSendBtn(); autoGrow(); detectMention(); });
    input.addEventListener('keydown', (e) => {
      if (! $('#mentionPop').hidden) {
        if (e.key === 'ArrowDown') { e.preventDefault(); S.mentionIndex = (S.mentionIndex + 1) % S.mentionItems.length; renderMentionPop(); return; }
        if (e.key === 'ArrowUp') { e.preventDefault(); S.mentionIndex = (S.mentionIndex - 1 + S.mentionItems.length) % S.mentionItems.length; renderMentionPop(); return; }
        if (e.key === 'Enter' || e.key === 'Tab') { e.preventDefault(); insertMention(S.mentionItems[S.mentionIndex].id); return; }
        if (e.key === 'Escape') { hideMention(); return; }
      }
      if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
        e.preventDefault();
        sendText(input.value);
      }
    });
    $('#sendBtn').addEventListener('click', () => sendText(input.value));
    $('#emojiBtn').addEventListener('click', (e) => { e.stopPropagation(); openEmoji(); });
    $('#emojiClose').addEventListener('click', closeEmoji);
    $('#mentionBtn').addEventListener('click', () => { input.value += '@'; input.focus(); detectMention(); });
    $('#plusBtn').addEventListener('click', () => {
      openModal({
        title: '더보기',
        body: `<div class="pick-list">
          <button class="pick" id="plusInvite" type="button"><span class="avatar" data-size="40" style="background:var(--active);color:var(--text-2);font-size:17px">＋</span><span class="pick__body"><span class="pick__name">친구 초대</span><span class="pick__status">이 방에 AI를 부릅니다</span></span></button>
          <button class="pick" id="plusNew" type="button"><span class="avatar" data-size="40" style="background:var(--active);color:var(--text-2);font-size:17px">💬</span><span class="pick__body"><span class="pick__name">새 단톡방</span><span class="pick__status">여러 AI를 한 번에</span></span></button>
          <button class="pick" id="plusEmoji" type="button"><span class="avatar" data-size="40" style="background:var(--active);color:var(--text-2);font-size:17px">😊</span><span class="pick__body"><span class="pick__name">이모티콘 300</span><span class="pick__status">뭉치 · 카피바라 · 4대장 · 리액션</span></span></button>
        </div>`,
        onMount(root) {
          $('#plusInvite', root).addEventListener('click', () => { closeModal(); openInviteModal(Store.ui.activeRoomId); });
          $('#plusNew', root).addEventListener('click', () => { closeModal(); openNewChatModal(); });
          $('#plusEmoji', root).addEventListener('click', () => { closeModal(); openEmoji(); });
        }
      });
    });

    $('#emojiSearch').addEventListener('input', renderEmojiGrid);
    $('#connPill').addEventListener('click', () => openSettings());
    $('#scrollBtn').addEventListener('click', () => scrollBottom());

    // scroll button visibility
    $('#chatBody').addEventListener('scroll', () => {
      const b = $('#chatBody');
      const far = b.scrollHeight - b.scrollTop - b.clientHeight > 240;
      $('#scrollBtn').classList.toggle('is-visible', far);
      if (!far) $('#scrollBadge').hidden = true;
    });

    // outside clicks (composedPath: 클릭 중 다시 그려져도 원래 경로로 판단)
    document.addEventListener('click', (e) => {
      const path = e.composedPath ? e.composedPath() : [];
      const inEl = (sel) => path.some((n) => n.nodeType === 1 && n.matches && n.matches(sel));
      if (!inEl('#emojiPop') && !inEl('#emojiBtn') && !inEl('#plusBtn')) closeEmoji();
      if (!inEl('#ctxMenu') && !inEl('#roomMenuBtn')) $('#ctxMenu').hidden = true;
      if (!inEl('#mentionPop') && !inEl('#composerInput') && !inEl('#mentionBtn')) hideMention();
    });

    window.addEventListener('resize', () => {
      $('#ctxMenu').hidden = true;
    });
  }

  /* ---------------------------------------------------------------- 시작 */
  document.addEventListener('DOMContentLoaded', () => {
    // theme before paint
    let saved = null;
    try { saved = JSON.parse(localStorage.getItem(LS.ui) || '{}').theme; } catch (e) {}
    const prefersDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
    applyTheme(saved || (prefersDark ? 'dark' : 'light'));
    buildPad();
    bind();

    const unlocked = sessionStorage.getItem('pd.unlocked') === '1';
    if (unlocked) {
      $('#lockScreen').style.display = 'none';
      $('#app').hidden = false;
      boot();
    } else {
      $('#lockScreen').style.display = '';
      const hint = $('#lockHint');
      if (hint) hint.textContent = getPinHash() ? '4자리 PIN을 눌러 주세요' : '처음이에요 · 기본 PIN 0903';
    }
  });

  // 테스트/디버그용
  window.__pd = {
    Store, S, Notes, feedState,
    openRoom, openFriend, sendText, inviteMembers, kickMember, openEmoji, renderEmojiGrid,
    Connector, toggleTheme, setPin, checkPin,
    renderPanel, renderNotes, openNoteEditor, pollFeed, applyFeedRow, copyToClipboard, copyMessage, roomTitle
  };
})();
