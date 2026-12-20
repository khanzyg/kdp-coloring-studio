  /* ===== 4대장 자율 테마 JS 훅 — 번들이 window.initTheme_<id> / window.renderTheme_<id> 를 등록한다 ===== */
  /* ---- codex · 🧵 무늬직조소 ---- */
  window["renderTheme_codex"] = function (live, model) {
    const room = document.querySelector('#app[data-office-theme="codex"] .codex-room');
    if (!room) return;

    const headings = room.querySelectorAll("[data-thread]");
    const rows = room.querySelectorAll("[data-weft]");
    let running = false;

    headings.forEach((heading, column) => {
      const key = heading.dataset.thread;
      const card = room.querySelector(`.codex-card[data-agent="${key}"]`);
      const state = model?.agents?.[key]?.state ?? live?.studio?.agents?.[key]?.state ?? card?.dataset.state;
      const name = model?.agents?.[key]?.name ?? live?.agents?.[key]?.label ?? card?.querySelector('[data-slot="name"]')?.textContent ?? "";
      if (heading.textContent !== name) heading.textContent = name;
      if (state === "running") running = true;

      rows.forEach(row => {
        const cell = row.cells[column + 1];
        if (!cell) return;
        const punched = state === row.dataset.weft;
        const label = punched ? "해당" : "해당 없음";
        cell.toggleAttribute("data-punched", punched);
        if (cell.getAttribute("aria-label") !== label) cell.setAttribute("aria-label", label);
      });
    });

    const onAir = model?.onAir ?? live?.studio?.on_air ?? room.querySelector('[data-slot="runstate"]')?.classList.contains("on");
    room.toggleAttribute("data-weaving", Boolean(onAir && running));

    room.querySelectorAll('[data-slot="topic"], [data-slot="task"], [data-slot="project"], .feed-row > span').forEach(element => {
      const fullText = element.textContent.trim();
      if (element.title !== fullText) element.title = fullText;
    });
  };
  /* ---- claude · 🗞️ 활판 협업일보 ---- */
  (function(){
    var S = 'claude';
    function root(){ return document.getElementById('claude-stage'); }
    window['initTheme_' + S] = function(){
      try {
        var r = root(); if (!r) return;
        r.setAttribute('data-onair', '0');
        r.setAttribute('data-blocked', '0');
        r.setAttribute('data-phase', 'rest');
      } catch (e) {}
    };
    window['renderTheme_' + S] = function(live, model){
      try {
        var r = root(); if (!r) return;
        var m = model || {}, c = m.counts || {};
        var studio = (live && live.studio) || {};
        var blocked = +c.blocked || 0, running = +c.running || 0, done = +c.done || 0;
        var phase = blocked > 0 ? 'jam' : running > 0 ? 'print' : done > 0 ? 'dry' : 'rest';
        r.setAttribute('data-onair', m.onAir ? '1' : '0');
        r.setAttribute('data-blocked', blocked > 0 ? '1' : '0');
        r.setAttribute('data-phase', phase);
        var ed = r.querySelector('.claude-edition');
        if (!ed) return;
        var line = studio.blocked_line ? String(studio.blocked_line) : '';
        var txt = phase === 'jam' ? ('호외 · 용지 걸림 ' + blocked + '건' + (line ? ' — ' + line : ''))
          : phase === 'print' ? ('윤전기 가동 중 · 기자 ' + running + '명 조판')
          : phase === 'dry' ? '인쇄 완료 · 잉크 건조 중'
          : '윤전기 정지 · 다음 호 대기';
        if (ed.textContent !== txt) ed.textContent = txt;
      } catch (e) {}
    };
  })();
  /* ---- gemini · 🧭 황동 천문 공방 ---- */
  (function () {
    var KEYS = ['codex', 'claude', 'gemini', 'grok'];

    function init() {
      var ticks = document.getElementById('gemini-ticks');
      if (!ticks || ticks.childElementCount > 0) return;
      var ns = 'http://www.w3.org/2000/svg';
      var cx = 517;
      var cy = 398;
      for (var i = 0; i < 72; i++) {
        var deg = i * 5;
        var rad = (deg * Math.PI) / 180;
        var major = i % 6 === 0;
        var r1 = major ? 228 : 232;
        var r2 = 240;
        var line = document.createElementNS(ns, 'line');
        line.setAttribute('x1', (cx + Math.cos(rad) * r1).toFixed(1));
        line.setAttribute('y1', (cy + Math.sin(rad) * r1).toFixed(1));
        line.setAttribute('x2', (cx + Math.cos(rad) * r2).toFixed(1));
        line.setAttribute('y2', (cy + Math.sin(rad) * r2).toFixed(1));
        line.setAttribute('stroke', major ? '#9F7430' : '#CBB89A');
        line.setAttribute('stroke-width', major ? '1.4' : '0.9');
        ticks.appendChild(line);
      }
    }

    function render(live, model) {
      var root = document.getElementById('gemini-root');
      if (!root) return;

      var m = model || {};
      var studio = (live && live.studio) || {};
      var counts = m.counts || studio.counts || {};
      var onAir = Boolean(m.onAir || studio.on_air);
      var mcState = (m.mc && m.mc.state) || studio.mc_state || (onAir ? 'running' : 'idle');

      root.setAttribute('data-onair', onAir ? '1' : '0');
      root.setAttribute('data-mc-state', mcState);

      var mAgents = m.agents || {};
      var sAgents = studio.agents || {};
      for (var i = 0; i < KEYS.length; i++) {
        var k = KEYS[i];
        var st = (mAgents[k] && mAgents[k].state) || (sAgents[k] && sAgents[k].state) || 'idle';
        var conduit = document.getElementById('gemini-conduit-' + k);
        if (conduit) conduit.setAttribute('data-agent-state', st);
        var reed = document.getElementById('gemini-reed-' + k);
        if (reed) reed.setAttribute('data-reed-state', st);
      }

      var plaque = document.getElementById('gemini-plaque-line');
      if (plaque) {
        var blocked = Number(counts.blocked) || 0;
        var running = Number(counts.running) || 0;
        var done = Number(counts.done) || 0;
        if (blocked > 0) {
          plaque.textContent = studio.blocked_line || ('확인 필요 · 막힘 ' + blocked + '개 궤도');
        } else if (running > 0) {
          plaque.textContent = '가동 중 · ' + running + '개 궤도 실시간 동기화';
        } else if (done > 0) {
          plaque.textContent = '보고 완료 · ' + done + '명 회신 정리됨';
        } else {
          plaque.textContent = '정숙 대기 · 지시 수신 준비';
        }
      }
    }

    window['initTheme_gemini'] = init;
    window['renderTheme_gemini'] = render;
    window.initTheme_gemini_astrolabe = init;
    window.renderTheme_gemini_astrolabe = render;
  })();
  /* ---- grok · 🌿 온실 교정지 ---- */
  /* 그록 테마 — 뭉치 아트를 사무실 공용 캐릭터 SVG로 채운다(온실 선반 위). */
  window.initTheme_grok = function () {
    const box = document.getElementById('grok-mc-art');
    if (box && !box.childElementCount) box.innerHTML = charSVG('mungchi');
  };
  window.renderTheme_grok = function (live, model) {
    const room = document.querySelector('#app[data-office-theme="grok"] .gx-room');
    if (!room) return;
    const onAir = !!(model && model.onAir);
    const lamp = room.querySelector('.gx-lamp');
    if (lamp) lamp.classList.toggle('on', onAir);
    const side = room.querySelector('.gx-side-h span');
    if (side) side.classList.toggle('on', onAir);
    const shelf = room.querySelector('.gx-shelf');
    if (shelf) shelf.dataset.state = (model && model.mc && model.mc.state) || 'idle';
  };

  /* ---- abyss-lumen · 🌊 심해 발광 관제소 (Stitch 시안 기반 · 살아 숨 쉬는 무대) ----
     · 바탕 물·생물은 CSS/SVG 가 계속 움직이고, 입자(마린 스노·버블)는 여기서 한 번만 만든다.
     · 상태는 이미 fillThemeSlots 가 data-state 로 칠해 둔다(포드·카드·와이어 전부).
     · 여기서는 (1) 파티클 생성 (2) 무대 전체의 busy/alert 호흡 (3) 완료 순간 발광 폭발만 맡는다. */
  (function(){
    const NS = 'abyss-lumen';
    let seed = 20261210;
    function rnd(){ seed = (seed * 1103515245 + 12345) % 2147483648; return seed / 2147483648; }
    function stageRoot(){
      return document.querySelector('.theme-stage[data-theme-stage="' + NS + '"] .ab-root');
    }

    window['initTheme_' + NS] = function(){
      const r = stageRoot();
      if(!r || r.dataset.abInit) return;
      r.dataset.abInit = '1';
      seed = 20261210;
      const motes = r.querySelector('.ab-motes');
      if(motes && !motes.childElementCount){
        let html = '';
        for(let i = 0; i < 38; i++){
          const x = (rnd() * 100).toFixed(2), y = (6 + rnd() * 74).toFixed(2);
          const sz = (1 + rnd() * 2.4).toFixed(2), t = (10 + rnd() * 16).toFixed(1);
          const d = (-rnd() * 24).toFixed(1);
          html += '<i class="ab-mote" style="--x:' + x + '%;--y:' + y + '%;--s:' + sz +
                  'px;--t:' + t + 's;--d:' + d + 's"></i>';
        }
        motes.innerHTML = html;
      }
      const bubs = r.querySelector('.ab-bubbles');
      if(bubs && !bubs.childElementCount){
        const vents = [145, 397, 647, 897];
        let html = '';
        vents.forEach((cx, vi)=>{
          for(let i = 0; i < 6; i++){
            const x = (cx - 10 + rnd() * 20).toFixed(1), y = (150 + rnd() * 34).toFixed(1);
            const sz = (2.4 + rnd() * 3.4).toFixed(1), t = (6 + rnd() * 5).toFixed(1);
            const d = (-rnd() * 9 - vi * 0.7).toFixed(1);
            html += '<i class="ab-bub" style="--x:' + x + 'px;--y:' + y + 'px;--s:' + sz +
                    'px;--t:' + t + 's;--d:' + d + 's"></i>';
          }
        });
        bubs.innerHTML = html;
      }
      const cols = r.querySelectorAll('.ab-col');
      cols.forEach(col=>{
        let html = '';
        for(let i = 0; i < 9; i++){
          const x = (4 + rnd() * 26).toFixed(1), y = (400 + rnd() * 170).toFixed(1);
          const sz = (1.8 + rnd() * 3.6).toFixed(1), t = (7 + rnd() * 7).toFixed(1);
          const d = (-rnd() * 12).toFixed(1);
          html += '<i class="ab-cbub" style="--x:' + x + 'px;--y:' + y + 'px;--s:' + sz +
                  'px;--t:' + t + 's;--d:' + d + 's"></i>';
        }
        col.innerHTML = html;
      });
    };

    window['renderTheme_' + NS] = function(live, m){
      const r = stageRoot();
      if(!r || !m) return;
      const counts = m.counts || {};
      const busy = !!(m.onAir || (Number(counts.running) || 0) > 0);
      r.classList.toggle('ab-busy', busy);
      r.classList.toggle('ab-alert', (Number(counts.blocked) || 0) > 0);
      /* 완료로 넘어간 순간에만 포드가 발광 폭발을 한 번 터뜨린다(계속 반복하면 시끄럽다). */
      r.querySelectorAll('.ab-card[data-agent]').forEach(card=>{
        const st = card.dataset.state || 'idle';
        const prev = card.dataset.prevState || '';
        if(st === 'done' && prev && prev !== 'done' && prev !== 'idle'){
          card.classList.remove('ab-burst');
          void card.offsetWidth;
          card.classList.add('ab-burst');
          clearTimeout(card._abBurst);
          card._abBurst = setTimeout(()=>card.classList.remove('ab-burst'), 5200);
        }
        card.dataset.prevState = st;
      });
      /* 수심 계기는 응답률을 아주 조금 따라 움직인다 — 살아 있는 계기 느낌만 준다(장식). */
      const dep = r.querySelector('.ab-depthtag b');
      if(dep){
        const v = (4000 + Math.round((Number(m.pct) || 0) / 3)).toLocaleString('en-US') + ' m';
        if(dep.textContent !== v) dep.textContent = v;
      }
    };
  })();


  /* 오뜨 직조소 — 안건은 선택한 작업, 각 베틀은 서버가 합산한 실제 담당 작업을 따른다. */
  (function(){
    const keys = [...AGENT_KEYS, 'extra'];
    const patterns = ['ruby','blue','leaf','gold','amethyst'];
    const valid = n => Number.isFinite(n) && n >= 0;
    const time = n => valid(n) ? clockText(Math.floor(n)) : '—';
    const remaining = job => job?.status === 'running' && valid(job.elapsed) && job.timeout > 0 && valid(job.timeout)
      ? time(Math.ceil(Math.max(0, job.timeout - job.elapsed))) : '—';

    // 제한 시간이나 응답률을 완료 예정으로 바꾸지 않는다. 최근 목록의 안건은 120자에서 잘린다.
    function estimate(job, jobs){
      if(job?.status !== 'running') return ['—', ''];
      if(valid(job.eta_seconds)) return [time(Math.ceil(job.eta_seconds)), '서버가 제공한 예상 잔여 시간'];
      const unknown = ['산정 불가', '같은 프로젝트·안건·유형·참여자의 성공 기록이 3건 이상 필요합니다.'];
      if(!valid(job.elapsed) || !job.project_id || !job.kind || !job.topic || job.topic.length >= 120) return unknown;
      const team = Object.keys(job.agents || {}).sort();
      if(!team.length) return unknown;
      const samples = new Map();
      for(const row of jobs){
        const statuses = row.agent_status || {};
        if(row.job_id && row.job_id !== job.job_id && row.project_id === job.project_id &&
           row.kind === job.kind && row.topic === job.topic && row.status === 'done' &&
           !row.interrupted && !row.canceled && valid(row.elapsed) && row.elapsed > 0 &&
           Object.keys(statuses).length === team.length && team.every(k => statuses[k] === 'ok')){
          samples.set(row.job_id, row.elapsed);
        }
      }
      const times = [...samples.values()].sort((a,b) => a-b);
      if(times.length < 3) return unknown;
      const mid = Math.floor(times.length / 2);
      const median = (times[mid] + times[Math.floor((times.length-1)/2)]) / 2;
      const basis = '동일 조건 성공 ' + times.length + '건의 중앙값 ' + time(median);
      return median > job.elapsed ? ['약 ' + time(Math.ceil(median-job.elapsed)), basis]
                                 : ['산정 불가', basis + ' 경과'];
    }

    function seat(key, live, m, jobs, guest){
      const base = m.agents[key], agent = live.agents?.[key] || {};
      const studio = live.studio?.agents?.[key];
      const selected = live.job;
      const source = agent.foreign ? null : agent.job_id ? jobs.get(agent.job_id)
        : selected?.agents?.[key] ? selected : null;
      const detail = source?.agents?.[key];
      const status = agent.status || detail?.status || source?.agent_status?.[key];
      const st = studio?.state || ({running:'running', ok:'done', error:'blocked', timeout:'blocked', stall_timeout:'blocked'})[status] || 'idle';
      const queued = agent.state === 'queued' || source?.status === 'queued';
      const idle = st === 'idle';
      const task = agent.foreign ? '다른 프로젝트 작업' :
        queued ? '대기열' + (agent.queue_head_position ? ' · ' + agent.queue_head_position + '번째' : '') :
        st === 'running' ? agent.step || source?.topic || agent.topic || '응답을 기다리는 중입니다.' :
        st === 'done' ? agent.bubble || source?.answers?.[key] || '응답을 마쳤습니다.' :
        st === 'blocked' ? studio?.reason || detail?.error || '응답 없음' :
        guest ? '접속 중 · 작업 대기' : '다음 지시를 기다립니다.';
      return {
        name: base?.name || guest?.name || agent.label || studio?.label || detail?.label || key,
        role: base?.role || guest?.role_label || '외부 AI',
        tag: base?.model || 'GUEST', state: st, task,
        seconds: idle ? null : st === 'running' ? source?.elapsed ?? studio?.seconds ?? agent.seconds
                                                : studio?.seconds ?? agent.seconds ?? detail?.seconds,
        chars: idle ? null : studio?.chars ?? agent.chars ?? detail?.chars,
        limit: st === 'running' ? remaining(source) : '—'
      };
    }

    let lastLive = 0, expiry;
    window.addEventListener('office:live', () => { lastLive = Date.now(); });
    window['initTheme_silk-loom'] = function(){
      const room = $('.sl-room'), empty = $('.is-empty-slot', room);
      keys.forEach((key,i) => {
        const card = $('#sl-card-template').content.firstElementChild.cloneNode(true);
        card.dataset.agent = key;
        $('rect', card).setAttribute('fill', 'url(#sl-' + patterns[i] + ')');
        empty.before(card);
      });
      empty.addEventListener('click', () => {
        const panel = $('#ext-panel');
        if(!panel || panel.hidden) return toast('연결 후 오른쪽 참여 중인 AI에서 외부 AI를 추가하세요.');
        panel.tabIndex = -1;
        panel.focus({preventScroll:true});
        panel.scrollIntoView({block:'nearest'});
      });
    };

    window['renderTheme_silk-loom'] = function(live, m){
      const room = $('.sl-room'), job = live?.job, recent = live?.jobs || [];
      const jobs = new Map(recent.map(j => [j.job_id, j]));
      if(job) jobs.set(job.job_id, job);
      const candidates = new Set([...Object.keys(live?.studio?.agents || {}),
        ...Object.keys(live?.agents || {}), ...Object.keys(job?.agents || {})]);
      const extra = [...candidates].find(k => !THEME_AGENT_KEYS.includes(k));
      const guest = live?.callers?.find(c => !THEME_AGENT_KEYS.includes(c.id) && c.enabled !== false &&
        (c.state === 'online' || (!c.state && c.online)) && (!extra || c.id === extra));
      const seats = AGENT_KEYS.map(k => seat(k,live || {},m,jobs));
      if(extra || guest) seats.push(seat(extra || guest.id,live,m,jobs,guest));
      room.dataset.extraActive = seats.length === 5 ? '1' : '0';
      const running = seats.some(a => a.state === 'running');
      const onAir = running || m.onAir || job?.status === 'running';
      const put = (el, value) => { if(el.textContent !== value) el.textContent = value; };
      const members = Object.values(job?.agents || {});
      const answered = members.filter(a => a.status === 'ok').length;
      const finished = members.filter(a => ['ok','error','timeout','stall_timeout','canceled'].includes(a.status)).length;
      put($('.sl-replies',room), members.length ? answered + '/' + members.length + ' 응답' : '응답 대기');
      $('.sl-globaltrack i',room).style.width = (members.length ? 100*finished/members.length : 0) + '%';
      put($('.sl-phase',room), ({queued:'대기열',running:'진행 중',done:'종료',canceled:'중단',error:'오류'})[job?.status] || '대기');
      put($('.sl-elapsed',room), job?.status === 'queued' ? '—' : time(job?.elapsed));
      put($('.sl-remaining',room), remaining(job));
      const [eta,basis] = estimate(job,recent);
      const etaEl = $('.sl-eta',room);
      put(etaEl,eta);
      etaEl.title = basis;
      const cards = $$('.sl-card[data-agent]',room), rows = $$('[data-weft]',room);
      $$('thead [data-thread]',room).forEach((th,i) => {
        const a = seats[i], card = cards[i];
        put(th, a?.name || '추가');
        th.title = th.textContent;
        rows.forEach(row => {
          const cell = row.cells[i+1], punched = a?.state === row.dataset.weft;
          cell.toggleAttribute('data-punched', punched);
          cell.setAttribute('aria-label', !a ? '빈 자리' : punched ? '해당' : '해당 없음');
        });
        if(!a) return;
        card.dataset.state = a.state;
        put($('h3',card),a.name);
        put($('.sl-tag',card),a.tag);
        put($('.sl-state',card),ORG_ST[a.state] || '대기');
        put($('.sl-role',card),a.role);
        put($('.sl-task',card),a.task);
        put($('.sl-time',card),time(a.seconds));
        put($('.sl-chars',card),valid(a.chars) ? fmtChars(a.chars)+'자' : '—');
        put($('.sl-budget b',card),a.limit);
      });
      rows.forEach(row => put($('.sl-total',row),String(seats.filter(a => a.state === row.dataset.weft).length)));
      $$('h1,h3,.sl-task,.sl-tag,.sl-role,.sl-project,.feed-row > span',room).forEach(el => {
        if(el.title !== el.textContent) el.title = el.textContent;
      });
      room.toggleAttribute('data-weaving', running);
      const signal = $('.sl-signal',room);
      signal.classList.toggle('on',onAir);
      put(signal, !live ? '연결 대기' : onAir ? 'ON AIR' : 'STANDBY');
      // 폴링이 끊기면 마지막 수치는 보존하고, 작업 중 연출을 멈춘다.
      clearTimeout(expiry);
      room.removeAttribute('data-stale');
      if(live){
        expiry = setTimeout(() => {
          if(state.theme !== 'silk-loom') return;
          room.setAttribute('data-stale','');
          room.removeAttribute('data-weaving');
          signal.classList.remove('on');
          put(signal, '갱신 지연 · 마지막 수신 기준');
        }, Math.max(0, lastLive + 5000 - Date.now()));
      }
    };
  })();
