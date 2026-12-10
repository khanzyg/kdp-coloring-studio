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

