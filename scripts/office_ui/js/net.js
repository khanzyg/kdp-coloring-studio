  /* ---------- helpers ---------- */
  function toast(text){
    const t=$('#toast'); t.textContent=text; t.classList.add('show');
    clearTimeout(state.timers.toast); state.timers.toast=setTimeout(()=>t.classList.remove('show'),2400);
  }
  async function copyText(text,label){
    try{ await navigator.clipboard.writeText(text); toast((label||'복사')+' 완료!'); }
    catch(e){
      const ta=document.createElement('textarea'); ta.value=text; document.body.appendChild(ta); ta.select();
      try{ document.execCommand('copy'); toast((label||'복사')+' 완료!'); }catch(err){ toast('복사 실패 — 직접 선택해 주세요'); }
      ta.remove();
    }
  }
  // 로컬 POST 에 붙는 클라이언트 헤더 — 브라우저 드라이브바이 호출을 막는 표식(서버가 검사).
  function authHeaders(){
    const h = {'X-Office-Client':'mungchi-office'};
    if (CFG.token) h['Authorization'] = 'Bearer '+CFG.token;
    return h;
  }
  // 토큰이 없거나 틀린 화면은 더 부르지 않는다 — 60초에 20회 실패하면 서버가 429 로 막는다.
  let authBlocked=false;
  function showTokenGate(message){
    authBlocked=true;
    const gate=$('#token-gate');
    if(!gate){ return; }
    gate.hidden=false;
    const note=$('#token-gate-note');
    if(note && message) note.textContent=message;
    const input=$('#token-gate-input');
    if(input && document.activeElement!==input) input.focus({preventScroll:true});
  }
  function saveTokenGate(){
    const input=$('#token-gate-input');
    const value=(input&&input.value||'').trim();
    if(!value){ toast('토큰을 입력해 주세요'); return; }
    try{ localStorage.setItem('mungchi.officeToken', value); }catch(e){}
    CFG.token=value;
    authBlocked=false;
    location.reload();
  }
  async function api(path, opts){
    if(authBlocked) throw Object.assign(new Error('토큰이 필요합니다'),{code:'unauthorized'});
    const o = Object.assign({}, opts||{});
    // 호출 측이 headers 를 줘도 인증·클라이언트 헤더를 덮어쓰지 않게 병합한다.
    o.headers = Object.assign({'Content-Type':'application/json'}, authHeaders(), (opts&&opts.headers)||{});
    const r = await fetch(path,o);
    let data=null; try{ data=await r.json(); }catch(e){}
    if(r.status===401){
      showTokenGate(CFG.local?undefined:'이 화면은 원격입니다. PC 사무실의 토큰(또는 ?t=토큰 주소)이 필요합니다.');
    }
    // 토큰 실패가 쌓여 429 로 막힌 경우도 입력창을 띄우고 호출을 멈춘다.
    if(r.status===429 && data && data.code==='too_many_auth_failures'){
      showTokenGate('토큰 오류가 반복되었습니다. 올바른 토큰을 넣으면 바로 풀립니다.');
    }
    if(!r.ok){
      const fallback=(data&&(data.detail||data.error))||('HTTP '+r.status);
      if(typeof path==='string' && path.startsWith('/api/chef/')){
        const error=new Error(data?.message || fallback);
        error.code=data?.code || 'http_'+r.status;
        // 이미 결정된 승인은 누가·어디서 결정했는지 함께 온다.
        if(data&&data.current) error.current=data.current;
        throw error;
      }
      throw new Error(fallback);
    }
    return data;
  }

  /* ---------- 자체 업데이트 ---------- */
  // 서버는 최대 60초(SELF_UPDATE_HTTP_DEADLINE) 안에 반드시 답한다. 화면은 그보다 조금 더
  // 기다린 뒤 스스로 끊는다 — 서버가 죽었거나 응답이 오지 않아도 버튼이 '확인 중' 에서 멈추지 않게.
  const SELF_UPDATE_WAIT_MS=75000;
  const UPD_STATES={updated:['업데이트됨','ok'],up_to_date:['최신','ok'],dirty:['건너뜀','bad'],
    failed:['실패','bad'],not_repo:['git 아님','bad'],error:['오류','bad'],busy:['진행 중','bad'],
    timeout:['시간 초과','bad']};
  function esc(s){ return String(s).replace(/[&<>"]/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c])); }
  function openUpd(stateKey, lines, files, actions, note){
    const panel=$('#upd-panel'); panel.hidden=false;
    const st=$('#upd-state'); const meta=UPD_STATES[stateKey]||[stateKey||'—',''];
    st.textContent=meta[0]; st.className='upd-state '+(meta[1]||'');
    const body=$('#upd-body'); body.innerHTML='';
    (lines||[]).forEach(([k,v])=>{
      if(!v) return;
      const row=document.createElement('div'); row.className='upd-line';
      const kk=document.createElement('span'); kk.className='upd-k'; kk.textContent=k;
      const vv=document.createElement('span'); vv.className='upd-v'; vv.innerHTML=v;
      row.append(kk,vv); body.appendChild(row);
    });
    if(files && files.length){
      const box=document.createElement('div'); box.className='upd-files';
      files.forEach(f=>{ const d=document.createElement('div'); d.textContent=f; box.appendChild(d); });
      body.appendChild(box);
    }
    if(note){ const n=document.createElement('div'); n.className='upd-note'; n.id='upd-note'; n.textContent=note; body.appendChild(n); }
    const acts=$('#upd-actions'); acts.innerHTML='';
    (actions||[]).forEach(([label,fn])=>{
      const b=document.createElement('button'); b.textContent=label; b.addEventListener('click',fn); acts.appendChild(b);
    });
  }
  async function runSelfUpdate(){
    const btn=$('#self-update');
    if(btn.classList.contains('busy')) return;
    btn.classList.add('busy'); btn.textContent='⏳ 확인 중…';
    const startedAt=Date.now();
    openUpd('busy', [['상태','git status → git pull --ff-only …']], [], [], '몇 초 걸립니다. 보통 1~5초.');
    // 경과 초를 계속 보여 준다 — 화면이 멈춘 것처럼 보이지 않게.
    const tick=setInterval(()=>{
      const n=Math.round((Date.now()-startedAt)/1000);
      const note=$('#upd-note');
      if(note) note.textContent=`확인 중… ${n}초 (git 이 응답하지 않으면 ${Math.round(SELF_UPDATE_WAIT_MS/1000)}초에 스스로 멈춥니다)`;
    },1000);
    // 서버는 최대 60초 안에 반드시 답한다. 그래도 안 오면(서버 사망 등) 화면이 먼저 끊는다.
    const ctrl=new AbortController();
    const abortTimer=setTimeout(()=>ctrl.abort(), SELF_UPDATE_WAIT_MS);
    try{
      const d = await api('/api/self-update', {method:'POST', signal:ctrl.signal});
      const lines=[];
      if(d.before||d.after) lines.push(['커밋', `<code>${esc(d.before||'?')}</code> → <code>${esc(d.after||'?')}</code>`]);
      lines.push(['결과', esc(d.message||'')]);
      if(d.changed_count) lines.push(['바뀐 파일', `${d.changed_count}개`]);
      if(d.detail) lines.push(['상세', esc(d.detail).replace(/\n/g,'<br>')]);
      const actions=[];
      if(d.needs_reload) actions.push(['새로고침', ()=>location.reload()]);
      if(!d.ok || d.state==='failed' || d.state==='error' || d.state==='busy' || d.state==='timeout') actions.push(['다시 시도', runSelfUpdate]);
      let note='';
      if(d.state==='updated'){
        note = d.needs_restart
          ? '파이썬 파일이 바뀌었습니다. 이 런처 창을 닫고 다시 실행해야 새 코드로 뜹니다.'
          : (d.needs_reload ? '화면 파일만 바뀌었습니다. 새로고침하면 바로 반영됩니다.' : '');
      } else if(d.state==='up_to_date'){ note='받을 것이 없습니다.'; }
      else if(d.state==='dirty'){ note='로컬 수정을 지키기 위해 아무것도 건드리지 않았습니다.'; }
      else if(d.state==='timeout'){ note='git 이 응답하지 않아 확인을 멈췄습니다. 지금 버전 그대로 쓸 수 있습니다.'; }
      openUpd(d.state||(d.ok?'up_to_date':'error'), lines, d.changed_files||[], actions, note);
      if(d.state==='updated') toast('업데이트 완료'+(d.after?' · '+d.after:''));
      else if(d.state==='up_to_date') toast('이미 최신입니다');
    }catch(e){
      // AbortError = 위 타이머가 끊은 경우(서버가 제때 답하지 못함).
      const aborted = !!(e && e.name==='AbortError');
      if(aborted){
        openUpd('timeout', [['결과', `서버가 ${Math.round(SELF_UPDATE_WAIT_MS/1000)}초 안에 답하지 않았습니다.`]],
                [], [['다시 시도', runSelfUpdate]],
                'PC 화면(127.0.0.1/localhost)이 맞는지 확인하고, 계속 안 되면 런처 창을 닫았다 다시 실행해 주세요.');
        toast('업데이트 확인 시간 초과');
      } else {
        openUpd('error', [['결과', esc(e.message||'알 수 없는 오류')]], [], [['다시 시도', runSelfUpdate]],
                'PC 화면(127.0.0.1/localhost)에서 연 경우에만 동작합니다.');
      }
    }finally{
      clearInterval(tick); clearTimeout(abortTimer);
      btn.classList.remove('busy'); btn.textContent='🔄 업데이트';
    }
  }

  /* ---------- live ---------- */
  function liveUrl(){
    const q=[];
    if(state.projectId) q.push('project_id='+encodeURIComponent(state.projectId));
    if(state.viewJobId) q.push('job_id='+encodeURIComponent(state.viewJobId));
    return '/api/live'+(q.length?'?'+q.join('&'):'');
  }
  let liveRequest=null, contextRequest=null;
  let snapshotStamp='', stampSeen=performance.now(), snapshotLimit=10000, serverStale=false;
  let lastReceived=0, stateChanged='', liveBoot='';
  const stampText=value=>value ? new Date(value).toLocaleTimeString('ko-KR',{hour12:false}) : '—';
  function renderSnapshotStatus(){
    const node=$('#snapshot-status');
    if(!node) return;
    const stale=serverStale || performance.now()-stampSeen>=snapshotLimit;
    const label='상태 변경 '+stampText(stateChanged)+' · 수신 '+stampText(lastReceived)
      +(stale?' · 정체':state.liveFailures?' · 갱신 오류':'');
    if(node.textContent!==label) node.textContent=label;
  }
  async function poll(){
    // 총괄셰프 모드에서는 일반 무대가 보이지 않으므로 1초 폴링을 멈춘다.
    if(typeof state.chef!=='undefined' && state.chef.mode==='chef') return;
    if(authBlocked) return;
    renderSnapshotStatus();
    const url=liveUrl();
    if(liveRequest && liveRequest.url===url) return;
    if(liveRequest) liveRequest.controller.abort();
    const request={url,controller:new AbortController()};
    liveRequest=request;
    const deadline=setTimeout(()=>request.controller.abort(), 10000);
    try{
      const data=await api(url,{signal:request.controller.signal});
      if(liveRequest!==request || liveUrl()!==url) return;
      state.liveFailures=0;
      if(data.boot_id && data.boot_id!==liveBoot){
        liveBoot=data.boot_id; snapshotStamp=''; state.live=null;
        state.studioJob=null; state.celebrated=null;
      }
      lastReceived=Date.now(); stateChanged=data.state_changed_at || '';
      const stamp=data.snapshot_at || data.now;
      if(stamp && snapshotStamp!==stamp){ snapshotStamp=stamp; stampSeen=performance.now(); }
      snapshotLimit=(data.stale_after_seconds || 10)*1000;
      serverStale=Boolean(data.stale);
      renderSnapshotStatus();
      applyLive(data);
      setBridge(true);
    }catch(e){
      if(liveRequest!==request || liveUrl()!==url) return;
      state.liveFailures=(state.liveFailures||0)+1;
      renderSnapshotStatus();
      if(state.liveFailures>=2) setBridge(false);
    }finally{
      clearTimeout(deadline);
      if(liveRequest===request) liveRequest=null;
    }
  }
  // 배지는 /health 의 실제 설치 결과를 쓴다(예전에는 '4대장 연결됨' 하드코딩).
  async function fetchHealth(force){
    const now=Date.now();
    if(!force && state.healthAt && now-state.healthAt<30000) return;
    state.healthAt=now;
    try{
      const r=await fetch('/health',{cache:'no-store'});
      state.health=await r.json();
      setBridge(true);
    }catch(e){ setBridge(false); }
  }
  function setBridge(ok){
    const h=$('#health'), t=$('#health-text');
    h.classList.toggle('bad', !ok);
    if(!ok){ h.classList.remove('ok','warn'); t.textContent='서버 응답 없음'; return; }
    const data=state.health;
    if(!data){ h.classList.remove('ok','warn'); t.textContent='브리지 연결됨'; return; }
    const total=(data.agents||AGENT_KEYS).length;
    const installed=data.installed||0;
    const missing=(data.missing_list||[]).map(k=>(META[k]&&META[k].label)||k);
    const all=installed>=total;
    h.classList.toggle('ok', all);
    h.classList.toggle('warn', !all);
    t.textContent = all ? `4대장 ${installed}/${total} 온라인`
                        : `온라인 ${installed}/${total}` + (missing.length?` · ${missing.join('·')} 없음`:'');
    h.title = all ? '네 CLI 모두 설치되어 있습니다' : '미연결: '+missing.join(', ');
    // 조직도 노드의 모델 배지 — /health 가 알려 준 실제 바이너리명으로 맞춘다.
    AGENT_KEYS.forEach(key=>{
      const em = $(`.og-node[data-agent="${key}"] .og-id em`);
      if(em){ const want = orgModel(key); if(em.textContent !== want) em.textContent = want; }
    });
  }

