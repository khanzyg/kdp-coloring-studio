  /* ---------- 야간 방송국: ON AIR 램프 · 상태 콘솔 ---------- */
  const SC_ICON = {
    idle: '<svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true"><circle cx="6" cy="6" r="4.2" fill="none" stroke="currentColor" stroke-width="1.6"/></svg>',
    running: '<svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true"><path d="M3 1.6 10.4 6 3 10.4Z" fill="currentColor"/></svg>',
    done: '<svg width="13" height="13" viewBox="0 0 13 13" aria-hidden="true"><path d="M2 7.2 5.2 10.2 11 3.4" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    blocked: '<svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true"><path d="M6 1 11 6 6 11 1 6Z" fill="none" stroke="currentColor" stroke-width="1.5"/><path d="M6 3.4v3.2" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/><circle cx="6" cy="8.5" r=".9" fill="currentColor"/></svg>'
  };
  const SC_LABEL = {idle:'○대기', running:'▶작업', done:'✓완료', blocked:'!막힘'};
  function clockText(secs){
    secs = Math.max(0, Math.round(Number(secs)||0));
    const m = Math.floor(secs/60), ss = secs%60;
    return String(m).padStart(2,'0')+':'+String(ss).padStart(2,'0');
  }
  function buildConsoleRows(){
    const list = $('#sc-list'); if(!list) return;
    list.innerHTML = '';
    AGENT_KEYS.forEach(key=>{
      const m = META[key] || {label:key, color:'#93a5bd'};
      const li = document.createElement('li');
      li.className = 'sc-row'; li.dataset.agent = key; li.dataset.state = 'idle'; li.tabIndex = 0;
      li.innerHTML = `<span class="sc-ic" aria-hidden="true">${SC_ICON.idle}</span>`
        + `<span class="sc-name"><i class="sw" style="--sw:${m.color}"></i>${m.label}</span>`
        + `<span class="sc-state">${SC_LABEL.idle}</span>`
        + `<span class="sc-elapsed">—</span><span class="sc-reason"></span>`;
      list.appendChild(li);
    });
  }
  function renderStudio(studio){
    const on = !!(studio && studio.on_air);
    const box = $('#onair');
    if(box){
      box.classList.toggle('on', on);
      box.classList.toggle('off', !on);
      $('#onair-text').textContent = on ? 'ON AIR' : 'OFF AIR';
      const c = (studio && studio.counts) || {running:0,done:0,blocked:0};
      $('#onair-sub').textContent = on ? '송출 중 · 실시간 중계'
        : (c.done === 4 ? '방송 종료 · 4/4' : '대기 중 · 실시간 중계');
      box.setAttribute('aria-label', on ? 'ON AIR · 송출 중' : 'OFF AIR · 대기 중');
    }
    if(!studio) return;
    const c = studio.counts || {idle:0,running:0,done:0,blocked:0};
    const sum = $('#sc-sum');
    if(sum) sum.textContent = on
      ? `▶작업 ${c.running} · ✓완료 ${c.done} · !막힘 ${c.blocked}`
      : `대기 ${c.idle} · ✓완료 ${c.done} · !막힘 ${c.blocked}`;
    const jobElapsed = (state.live && state.live.job) ? state.live.job.elapsed : 0;
    const changed = [];
    const seen = state.scSeen || {};
    AGENT_KEYS.forEach(key=>{
      const info = (studio.agents || {})[key] || {state:'idle'};
      const st = ['idle','running','done','blocked'].includes(info.state) ? info.state : 'idle';
      const li = document.querySelector(`.sc-row[data-agent="${key}"]`); if(!li) return;
      li.dataset.state = st;
      const ic = $('.sc-ic', li); if(ic) ic.innerHTML = SC_ICON[st];
      const lab = $('.sc-state', li); if(lab) lab.textContent = SC_LABEL[st];
      const el = $('.sc-elapsed', li);
      if(el) el.textContent = st === 'running' ? clockText(jobElapsed)
                            : (info.seconds != null ? Math.round(info.seconds)+'s' : '—');
      const reason = st === 'blocked' ? (info.reason || '응답 없음') : '';
      const rs = $('.sc-reason', li);
      if(rs){ rs.textContent = reason; rs.title = reason; }
      const name = (META[key] || {}).label || key;
      li.setAttribute('aria-label', `${name} ${SC_LABEL[st]}` + (reason ? ` · ${reason}` : ''));
      if(seen[key] !== st) changed.push(`${name} ${SC_LABEL[st]}` + (reason ? ` ${reason}` : ''));
    });
    state.scSeen = {};
    AGENT_KEYS.forEach(k=>{ state.scSeen[k] = ((studio.agents||{})[k]||{}).state || 'idle'; });
    const live = $('#sc-live');
    if(live && changed.length) live.textContent = changed.join(' · ');
  }
  function tickClock(clock){
    const el = $('#studio-clock');
    if(!el) return;
    const t = (clock && /^\d{2}:\d{2}/.test(clock)) ? clock.slice(0,5)
      : new Date().toLocaleTimeString('ko-KR',{hour12:false,hour:'2-digit',minute:'2-digit'});
    el.childNodes[0].nodeValue = t;
  }

