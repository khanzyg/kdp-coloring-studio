  function applyLive(d){
    state.live = d;
    try{ window.dispatchEvent(new CustomEvent('office:live',{detail:d})); }catch(e){}
    state.tick = (state.tick||0) + 1;
    if(Array.isArray(d.projects) && d.projects.length){
      // 라이브 목록(id·label)에는 경로·브랜치 요약이 없다 — 이미 받아 둔 값은 지우지 않고 합친다.
      const known = new Map(state.projects.map(p=>[p.id,p]));
      state.projects = d.projects.map(p=>Object.assign({}, known.get(p.id)||{}, p));
    }
    if(d.default_project_id && !state.projectId) state.projectId = d.default_project_id;
    if(typeof d.done_hold_seconds==='number') state.doneHoldMs = d.done_hold_seconds*1000;
    renderProjects();
    renderJobs(d.jobs||[]);
    const job = d.job;
    if(d.tunnel_url && d.tunnel_url!==state.lastTunnel){
      state.lastTunnel=d.tunnel_url;
      $('#tunnel-url').textContent=d.tunnel_url;
    }
    if(!d.tunnel_url){ state.lastTunnel=''; $('#tunnel-url').textContent='터널 대기 중…'; }

    // characters — V2 2단계: 서버가 계산한 studio 4상태(idle/running/done/blocked)를 우선 읽는다.
    const studio = d.studio || null;
    if(studio && studio.job_id && studio.job_id !== state.studioJob){
      state.studioJob = studio.job_id;   // 재실행 — 이전 완료 연출·사유를 먼저 비운다
      state.celebrated = null;
      $$('.char').forEach(el=>{ delete el.dataset.confetti; });
    }
    const isFresh = job && job.status==='done' && job.finished_at &&
      (Date.now() - new Date(job.finished_at).getTime() < state.doneHoldMs);
    AGENT_KEYS.forEach(key=>{
      const info = (d.agents||{})[key] || {};
      const jinfo = (job && job.agents && (!info.job_id || info.job_id===job.job_id)) ? job.agents[key] : null;
      const sinfo = (studio && studio.agents) ? studio.agents[key] : null;
      const el = $('#char-'+key); if(!el) return;
      let st = sinfo ? sinfo.state : (info.state || 'idle');
      if(!sinfo && jinfo){
        // 구형 서버(studio 없음) 하위 호환
        const s = jinfo.status;
        if(s==='pending' || s==='running') st='running';
        else if(s==='ok') st = (job.status==='running' || isFresh) ? 'done' : 'idle';
        else if(s==='error' || s==='timeout' || s==='stall_timeout') st = (job.status==='running' || isFresh) ? 'blocked' : 'idle';
        else st='idle';
      }
      if(!['idle','running','done','blocked'].includes(st)) st='idle';
      el.dataset.state = st;
      // 야간 방송국: 각자 자기 부스에서 작업한다(회의석으로 몰려가지 않음)
      placeChar(key, false);
      if(st==='done' && job && el.dataset.confetti!==job.job_id){
        el.dataset.confetti=job.job_id; confetti(key);
      }
      const jsecs = (sinfo && sinfo.seconds!=null) ? sinfo.seconds
                  : (jinfo && jinfo.seconds!=null) ? jinfo.seconds
                  : (job && job.status==='running' ? Math.round(job.elapsed||0) : null);
      const reason = (sinfo && sinfo.state==='blocked') ? (sinfo.reason || '응답 없음') : '';
      const text = st==='running' ? workBubble(key, job, jinfo || info, state.tick)
                 : st==='done' ? doneBubble(Object.assign({}, info, jinfo||{}))
                 : st==='blocked' ? ('! ' + reason)
                 : '';
      setBubble(key, text, (st==='done' || st==='running') && jsecs!=null ? jsecs+'s' : '');
      el.classList.toggle('missing', st==='blocked' && reason==='응답 없음');
      const booth = document.querySelector(`.booth[data-agent="${key}"]`);
      if(booth){
        booth.dataset.state = st;
        booth.classList.toggle('working', st==='running');
        booth.classList.toggle('noresp', st==='blocked' && reason==='응답 없음');
      }
    });
    // 뭉치 MC — studio.mc_state 를 따르고, 몇 명이 응답했는지 중계한다.
    const mc = $('#char-mungchi');
    const mcState = studio ? studio.mc_state
      : (job && job.status==='running' ? 'running' : (isFresh ? 'done' : 'idle'));
    if(mc && job){
      const okN = Object.values(job.agents||{}).filter(a=>a.status==='ok').length;
      const totN = Object.keys(job.agents||{}).length || 4;
      mc.dataset.state = mcState;
      placeChar('mungchi', false);
      setBubble('mungchi', job.status==='running' ? `🎙️ 현재 ${okN}/${totN}명 응답!`
                              : (isFresh ? `🎉 ${okN}/${totN} 응답 · 방송 종료!` : ''),
                job.status==='running' ? `${Math.round(job.elapsed||0)}s` : '');
    } else if(mc){
      mc.dataset.state='idle'; placeChar('mungchi',false); setBubble('mungchi','');
    }
    const lounge = document.querySelector('.lounge');
    if(lounge) lounge.classList.toggle('hot', !!(job && job.status==='running'));

    // V2 3단계 — 같은 스냅숏으로 조직도도 갱신한다(테마가 야간이면 즉시 빠져나간다).
    renderStudio(studio);
    renderOrg(d);
    renderThemeStage(d);
    tickClock(d.clock);
    renderJob(job, isFresh);
    renderTimeline(d.timeline||[]);
    renderChat(d);
    renderAnswers(job);
    const onAir = !!(job && job.status==='running') || !!(studio && studio.on_air);
    $('#status-pill').className = 'pill ' + (onAir ? 'live'
      : (job && job.status==='canceled' ? 'stop' : (isFresh?'done':'')));
    $('#status-pill').textContent = onAir ? 'ON AIR'
      : (job && job.status==='canceled' ? 'STOPPED' : (isFresh?'DONE':'IDLE'));
    // ⏹️ 작업 중단 버튼 — 보던 회의가 아니어도 지금 돌고 있는 작업을 중단할 수 있게 한다.
    const runningJobId = (job && job.status==='running') ? job.job_id
      : (((d.jobs||[]).find(j=>j.status==='running')||{}).job_id || null);
    updateCancelButton(runningJobId);
    // 전체 완료 순간 — 라운지에 축하 스파클
    if(job && job.status==='done' && (job.outcome || 'success')==='success' && state.celebrated!==job.job_id){
      state.celebrated=job.job_id; celebrateLounge(job);
    }
    syncAudio(job);
    state.lastJobId = job ? job.job_id : null;
  }

  function setBubble(key, text, sub){
    const el=$('#char-'+key); if(!el) return;
    const span=$('.bubble-text',el);
    const head=$('.bubble b',el);
    if(head) head.textContent=((META[key]||{}).label||key)+(sub?` · ${sub}`:'');
    if(text){ span.textContent=text; el.classList.add('show-bubble'); }
    else el.classList.remove('show-bubble');
  }

  function renderJob(job, fresh){
    if(!job){
      $('#meet-topic').textContent='아직 회의가 없습니다.';
      $('#meet-elapsed').textContent='0초'; $('#meet-count').textContent='0 응답';
      $('#meet-kind').textContent='대기'; $('#meet-progress').classList.add('idle');
      $('#meet-progress-fill').style.width='0%'; $('#copy-minutes').disabled=true;
      const badge=$('#minutes-save');
      badge.className='save-badge'; badge.textContent='저장 전'; badge.title='';
      return;
    }
    $('#meet-topic').textContent = job.topic || '(제목 없음)';
    $('#meet-elapsed').textContent = (job.elapsed||0).toFixed(1)+'초';
    const okCount = Object.values(job.agents||{}).filter(a=>a.status==='ok').length;
    const totCount = Object.keys(job.agents||{}).length || 4;
    $('#meet-count').textContent = okCount+'/'+totCount+' 응답';
    const bar=$('#meet-progress'), fill=$('#meet-progress-fill');
    if(bar && fill){
      const doneN = Object.values(job.agents||{}).filter(a=>['ok','error','timeout','stall_timeout'].includes(a.status)).length;
      bar.classList.toggle('idle', job.status!=='running');
      fill.style.width = Math.round(Math.max(doneN,0)/totCount*100)+'%';
    }
    const project = job.project_label ? ' · '+job.project_label : '';
    const kindName = job.kind_label || (job.kind==='exec' ? '단건 지시' : '회의');
    $('#meet-kind').textContent = (job.interrupted ? '서버 재시작으로 중단 · ' : (job.status==='canceled' ? '⏹️ 중단 · ' : ''))+kindName+project;
    const save = $('#minutes-save'), btn=$('#copy-minutes');
    const minutes = job.minutes || {};
    save.title='';
    if(job.status==='running'){ save.className='save-badge'; save.textContent=job.kind==='exec'?'단건 지시 · 작업 중…':'회의 진행 중…'; btn.disabled=true; }
    else if(job.interrupted && minutes.status!=='saved'){
      save.className='save-badge err'; save.textContent='재시작 전 답변 복구 · 복사 가능'; btn.disabled=false; }
    else if(minutes.status==='canceled' || (job.status==='canceled' && !job.interrupted)){
      save.className='save-badge'; save.textContent='⏹️ 중단됨 · 복사로 보관'; save.title=''; btn.disabled=false; }
    else if(minutes.status==='saved'){ save.className='save-badge ok'; save.textContent='📁 저장됨'; save.title=minutes.path||''; btn.disabled=false; }
    else if(minutes.status==='failed'){ save.className='save-badge err'; save.textContent='저장 실패 · 복사로 보관'; save.title=minutes.path||''; btn.disabled=false; }
    else if(minutes.status==='skipped'){ save.className='save-badge'; save.textContent='자동 저장 꺼짐'; btn.disabled=false; }
    else { save.className='save-badge'; save.textContent='저장 준비 중…'; btn.disabled=false; }
  }
