  function readTheme(){
    try{ const t = localStorage.getItem(THEME_KEY); return THEMES[t] ? t : 'night-studio'; }
    catch(e){ return 'night-studio'; }
  }
  function setTheme(name, save){
    if(!THEMES[name]) name = 'night-studio';
    state.theme = name;
    const app = $('#app');
    app.dataset.theme = name;
    app.dataset.officeTheme = name;
    app.classList.toggle('theme-org', name === 'org-command');
    const m = THEMES[name];
    setText('#brand-title', m.brand);
    setText('#brand-sub', m.sub);
    setText('#brand-logo', m.logo);
    setText('#panel-title-sub', name === 'org-command' ? 'LINK · 뭉치 ↔ 용민' : 'CONTROL PANEL');
    document.title = m.title;
    setText('#theme-btn-ic', m.ic || m.logo);
    setText('#theme-btn-lb', m.short || m.brand);
    $$('#theme-switch button[data-theme-target]').forEach(b=>{
      b.setAttribute('aria-pressed', String(b.dataset.themeTarget === name));
      const tm = THEMES[b.dataset.themeTarget]; const em = b.querySelector('em');
      if(tm && em) em.textContent = tm.logo;
      if(tm){ const sb = b.querySelector('small'); if(sb && tm.shortSub) sb.textContent = tm.shortSub; }
    });
    if(save){ try{ localStorage.setItem(THEME_KEY, name); }catch(e){} }
    if(name === 'org-command') renderOrg(state.live);
    renderThemeStage(state.live);
  }

  /* ---------- 4대장 테마: 슬롯 렌더러 ----------
     무대 마크업의 data-slot / data-agent / data-count / data-meter / data-feed 만
     /api/live 값으로 채운다. 테마별 JS 훅(renderTheme_<id>)은 그 뒤에 한 번 더 불린다. */
  const THEME_AGENT_KEYS = ['codex','claude','gemini','grok','mungchi'];
  /* 에이전트 컨테이너 안에 있어도 '전역 슬롯'은 전역값을 쓴다(예: 뭉치 선반 위 ON AIR 램프). */
  const THEME_AGENT_SLOTS = ['name','model','role','state','stateline','time','chars','task'];
  function themeModel(d){
    d = d || {};
    const studio = d.studio || null, job = d.job || null;
    const counts = (studio && studio.counts) || {idle:4,running:0,done:0,blocked:0};
    const totN = 4;
    const okN = job ? Object.values(job.agents||{}).filter(a=>a.status==='ok').length : 0;
    const confirmN = job ? Object.values(job.agents||{}).filter(a=>['ok','error','timeout','stall_timeout'].includes(a.status)).length : 0;
    const mcState = studio ? studio.mc_state
      : (job && job.status==='running' ? 'running' : (job && job.status==='done' ? 'done' : 'idle'));
    const agents = {};
    AGENT_KEYS.forEach(key=>{
      const sinfo = (studio && studio.agents && studio.agents[key]) || {state:'idle'};
      const st = ['idle','running','done','blocked'].includes(sinfo.state) ? sinfo.state : 'idle';
      const jinfo = (job && job.agents && job.agents[key]) || {};
      const ainfo = (d.agents && d.agents[key]) || {};
      const secs = st==='running' ? ((job && job.elapsed) || 0)
        : (sinfo.seconds!=null ? sinfo.seconds : (jinfo.seconds!=null ? jinfo.seconds : null));
      const chars = (sinfo.chars!=null ? sinfo.chars : (ainfo.chars!=null ? ainfo.chars : 0)) || 0;
      let task = '다음 지시를 기다립니다.';
      if(st==='running') task = (job && job.topic) ? job.topic : '작업 중 — 응답을 기다리는 중입니다.';
      else if(st==='done') task = clip(ainfo.bubble || ((job && job.answers && job.answers[key]) || ''), 140) || '응답을 마쳤습니다.';
      else if(st==='blocked') task = sinfo.reason || '응답 없음';
      const meta = META[key] || {label:key, color:'#8fb3d9'};
      agents[key] = {
        name: meta.label, model: orgModel(key), role: ORG_ROLE[key] || 'AI 에이전트',
        state: st, stateLabel: ORG_ST[st],
        line: ({idle:'IDLE', running:'RUNNING', done:'DONE', blocked:'BLOCKED'})[st],
        seconds: secs, chars, task, tone: meta.color
      };
    });
    const mcMeta = META.mungchi;
    agents.mungchi = {
      name:'뭉치', model:'MC', role:'총괄 지휘 · 4 AI 오케스트레이션',
      state: mcState, stateLabel: ({running:'지휘 중', done:'지휘 완료', blocked:'확인 필요', idle:'대기'})[mcState] || '대기',
      line: ({idle:'STANDBY', running:'COMMANDING', done:'DONE', blocked:'CHECK'})[mcState] || 'STANDBY',
      seconds: job ? job.elapsed : null, chars: 0,
      task: job ? (job.topic || '') : '아직 안건이 없습니다.', tone: mcMeta.color
    };
    return {
      clock: d.clock || '--:--:--',
      project: (d.project && (d.project.label || d.project.id)) || '프로젝트 없음',
      pendingMemos: (d.inbox && d.inbox.pending) || 0,
      onAir: !!(studio && studio.on_air),
      topic: job ? (job.topic || '(제목 없음)') : '진행 중인 안건이 없습니다.',
      elapsed: job ? clockText(job.elapsed||0) : '00:00',
      okOf: okN + '/' + totN + ' 응답',
      kind: job ? (job.kind_label || '회의') : '대기',
      counts, pct: Math.round(Math.max(0,Math.min(1, confirmN/(totN||4)))*100),
      mc: {state: mcState, label: agents.mungchi.stateLabel},
      agents,
      feed: (d.timeline || []).slice(-6).reverse().map(i=>({
        clock: String(i.clock||'').slice(0,8), kind: String(i.kind||'log'),
        agent: String(i.agent||''), text: String(i.text||'')
      }))
    };
  }

  function fillThemeSlots(root, m){
    const slotVal = (el, key, agent)=>{
      if(!agent) return ({
        project:m.project, clock:m.clock, topic:m.topic, elapsed:m.elapsed, okof:m.okOf,
        pending:String(m.pendingMemos), runstate:m.onAir?'ON AIR':'STANDBY',
        mcstate:m.mc.label, kind:m.kind
      })[key];
      const a = m.agents[agent] || null; if(!a) return '';
      if(key==='time') return a.seconds!=null ? clockText(a.seconds) : '—';
      if(key==='chars') return a.chars ? fmtChars(a.chars)+'자' : '';
      return ({name:a.name, model:a.model, role:a.role, state:a.stateLabel,
               stateline:a.line, task:a.task})[key];
    };
    root.querySelectorAll('[data-slot]').forEach(el=>{
      const key = el.dataset.slot;
      const host = el.parentElement && el.parentElement.closest('[data-agent]');
      const agent = (host && THEME_AGENT_SLOTS.indexOf(key) >= 0) ? host.dataset.agent : '';
      const v = slotVal(el, key, agent);
      if(typeof v === 'string' && el.textContent !== v) el.textContent = v;
      if(el.dataset.slot === 'runstate') el.classList.toggle('on', m.onAir);
    });
    root.querySelectorAll('[data-agent]').forEach(el=>{
      const a = m.agents[el.dataset.agent]; if(a) el.dataset.state = a.state;
    });
    root.querySelectorAll('[data-count]').forEach(el=>{
      const k = el.dataset.count; const v = String((m.counts && m.counts[k]) || 0);
      if(el.textContent !== v) el.textContent = v;
    });
    root.querySelectorAll('[data-meter]').forEach(el=>{
      el.style.width = m.pct + '%';
      el.style.setProperty('--p', m.pct + '%');
    });
    root.querySelectorAll('[data-feed]').forEach(el=>{
      const rows = m.feed.map(f=>`<div class="feed-row" data-kind="${escapeHTML(f.kind)}" data-agent="${escapeHTML(f.agent)}">`
        + `<time>${escapeHTML(f.clock)}</time><b>${escapeHTML((ORG_TICK_KIND[f.kind]||f.kind).toUpperCase())}</b>`
        + `<span>${escapeHTML(f.text)}</span></div>`).join('');
      if(el.dataset.sig !== rows){ el.dataset.sig = rows; el.innerHTML = rows || '<div class="feed-row feed-empty"><span>아직 기록이 없습니다.</span></div>'; }
    });
  }

  function renderThemeStage(d){
    const id = state.theme;
    if(THEME_IDS.indexOf(id) < 0) return;
    const root = document.querySelector('.theme-stage[data-theme-stage="'+id+'"]');
    if(!root) return;
    const m = themeModel(d || state.live);
    fillThemeSlots(root, m);
    if(!root.dataset.inited){
      root.dataset.inited = '1';
      try{ const init = window['initTheme_'+id]; if(typeof init === 'function') init(); }
      catch(e){ console.warn('[theme init '+id+']', e); }
    }
    try{ const fn = window['renderTheme_'+id]; if(typeof fn === 'function') fn(d || state.live, m); }
    catch(e){ console.warn('[theme render '+id+']', e); }
  }

