  /* ---------- 총괄셰프 · 기존 사무실과 분리한 선택·구독 상태 ---------- */
  state.chef={
    mode:'normal', motion:'full', jobId:null, threadId:null, project:null, projects:[],
    jobs:[], health:null, sse:{ok:false,lastEventId:'',boot:''}, phoneAi:'none', lastState:null
  };
  const chef=state.chef;
  let chefSession=null, chefFeed=null;

  function chefApi(path,opts){ return api(path,opts); }
  async function chefRequest(path,opts){
    try{
      if(opts.method==='POST') opts.body=JSON.stringify(opts.body);
      return await chefApi(path,opts) || {ok:false,code:'invalid_response',message:'셰프 응답을 읽지 못했습니다.'};
    }catch(e){
      // 409 already_decided 의 current(누가·어디서 결정했는지)까지 화면에 전달한다.
      return {ok:false,code:e.code || 'network_error',message:e.message || '셰프에 연결하지 못했습니다.',
        current:e.current};
    }
  }
  function chefGet(path,signal){
    if(AbortSignal.timeout && AbortSignal.any){
      const timeout=AbortSignal.timeout(path.startsWith('/api/chef/projects')?60000:15000);
      signal=signal?AbortSignal.any([signal,timeout]):timeout;
    }
    return chefRequest(path,{signal,cache:'no-store'});
  }
  function chefPost(path,body){ return chefRequest(path,{method:'POST',body:body || {}}); }

  function readChefOption(key,values,fallback){
    try{
      const value=localStorage.getItem(key);
      if(values.includes(value)) return value;
    }catch(e){}
    return fallback;
  }
  function saveChefOption(key,value){
    try{ localStorage.setItem(key,value); }catch(e){}
  }
  function markChefOption(field,value){
    $$('#pw-'+field+' [data-'+field+']').forEach(b=>{
      const selected=b.dataset[field]===value;
      b.setAttribute('aria-pressed',String(selected));
      b.classList.toggle('active',selected);
    });
  }
  function setMotion(value,save=true){
    if(!['full','low','off'].includes(value)) return;
    chef.motion=value;
    $('#app').dataset.motion=value;
    markChefOption('motion',value);
    if(save) saveChefOption('mungchi.chefMotion',value);
  }
  function setChefMode(mode,save=true){
    const on=mode==='chef';
    chef.mode=on?'chef':'normal';
    $('#app').dataset.chef=on?'on':'off';
    $$('#pitwall, #chef-panel, [data-chef-stage]').forEach(el=>{ el.hidden=!on; });
    const btn=$('#chef-mode-btn');
    btn.setAttribute('aria-pressed',String(on));
    btn.title=on?'일반 사무실로 돌아가기':'총괄셰프 모드 — 작업 분배·티키타카 관제';
    setText('#chef-mode-btn .cm-ic',on?'↩':'🍳');
    setText('#chef-mode-btn .cm-lb',on?'일반':'총괄셰프');
    markChefOption('mode',chef.mode);
    if(save) saveChefOption('mungchi.chefMode',chef.mode);
    if(on && !chefSession) chefBoot();
    if(!on){ closeChefSession(); poll(); }
  }

  function renderKitchen(snapshot){
    if(typeof window.__chefKitchenRender==='function') window.__chefKitchenRender(snapshot);
  }
  function applyChefState(snapshot){
    if(chef.mode!=='chef') return;
    const job=snapshot?.job;
    if(job && job.job_id!==chef.jobId) return;
    if(job && chefFeed) snapshot={...snapshot,events:chefFeed.events.slice()};
    chef.lastState=snapshot;
    if(job){
      const idx=chef.jobs.findIndex(item=>item.job_id===job.job_id);
      if(idx<0) chef.jobs.unshift(job);
      else chef.jobs[idx]=job;
    }
    if(typeof utSyncJobs==='function') utSyncJobs(chef.jobs);
    renderPitwall();
    renderTalkroom(snapshot);
    renderKitchen(snapshot);
  }
  function renderChefSignal(){
    const s=chef.sse;
    const disabled=chef.health && !chef.health.enabled;
    const status=disabled?'disabled':s.ok?'on':s.poll?'poll':'off';
    $('#pw-sse').dataset.status=status;
    $('#pw-life').dataset.status=status;
    const time=s.received ? new Date(s.received).toTimeString().slice(0,8) : '—';
    let label=s.ok?'SSE 연결 · '+time:'SSE 끊김 · 마지막 '+time;
    if(!s.received && !s.failed) label='SSE 연결 대기';
    if(s.poll) label+=' · 5초 폴링';
    if(disabled) label='총괄셰프 엔진 꺼짐';
    setText('#pw-sse-text',label);
    const age=s.received ? Math.max(0,Math.floor((Date.now()-s.received)/1000)) : null;
    setText('#pw-life-text',age==null?'대기':age+'초 전');
  }
  function renderChefQueue(queue){
    setText('#pw-queue',queue==null?'대기열 —':'대기열 '+queue+'건');
  }
  function renderPitwall(){
    const snap=chef.lastState, job=snap?.job;
    const names={codex:'덱스',claude:'로두',gemini:'나이',grok:'록'};
    const lead=job?.chef;
    const primary=lead?.primary || job?.chef_name || (typeof lead==='string' && lead);
    const current=lead?.current || primary;
    setText('#pw-chef-name',names[current] || current || '덱스');
    const model=lead?.model || job?.chef_model || '';
    setText('#pw-chef-model',model || '모델 미제공');
    $('#pw-chef').title=primary?'작업 총괄셰프':'총괄셰프 기본 설정';
    const backups=(Array.isArray(lead?.backups)&&lead.backups.length?lead.backups:[]).filter(a=>a!==primary);
    setText('#pw-reserve',backups.length?'예비 '+backups.map(a=>names[a]||a).join(' → '):'예비 —');
    // 승계 완료 회차에 남은 옛 승인은 대기로 세지 않는다.
    const pending=utIsSuperseded(job?.job_id)?0:snap?.approvals?.filter(a=>a.status==='pending').length;
    renderChefQueue(snap?.queue?.length ?? chef.health?.queue);
    setText('#pw-approvals',pending==null?'승인 —':'승인 대기 '+pending+'건');
    renderChefSignal();
  }

  /* 프로젝트 칩은 정보 조회만 한다. 일반 사무실의 프로젝트 선택은 그대로 둔다. */
  function hideChefProject(){
    $('#pw-proj-pop').hidden=true;
    $('#pw-ticker-track [aria-describedby]')?.removeAttribute('aria-describedby');
    chef.project=null;
  }
  function showChefProject(chip){
    const project=chef.projects[Number(chip.dataset.index)];
    if(!project) return;
    hideChefProject();
    chef.project=project;
    const pop=$('#pw-proj-pop');
    const minutes=Math.floor((Date.now()-Date.parse(project.last_commit_at))/60000);
    const ago=Number.isFinite(minutes)?' · '+Math.max(0,minutes)+'분 전':'';
    const descr=project.description_source==='commit'?'README 설명 없음':project.description;
    pop.innerHTML='<strong>'+esc(project.name)+'</strong><p>'+esc(descr || '설명 없음')+
      '</p><small>최근 커밋: '+esc(project.commit_subject || '—')+ago+'</small>';
    pop.hidden=false;
    chip.setAttribute('aria-describedby',pop.id);
    const rect=chip.getBoundingClientRect();
    pop.style.left=Math.max(8,Math.min(rect.left,window.innerWidth-pop.offsetWidth-8))+'px';
    pop.style.top=Math.max(8,Math.min(rect.bottom+6,window.innerHeight-pop.offsetHeight-8))+'px';
  }
  async function loadChefProjects(refresh=false){
    const session=chefSession;
    if(!session || !chef.health?.enabled) return;
    const request=++session.projects;
    const track=$('#pw-ticker-track');
    track.setAttribute('aria-busy','true');
    const result=await chefGet('/api/chef/projects'+(refresh?'?refresh=1':''),session.ctrl.signal);
    if(session!==chefSession || request!==session.projects) return;
    track.removeAttribute('aria-busy');
    hideChefProject();
    const ok=result.ok && Array.isArray(result.projects);
    chef.projects=ok?result.projects:[];
    track.innerHTML=chef.projects.map((p,i)=>
      '<div class="pw-item" role="listitem"><button type="button" class="pw-chip pw-proj-chip" data-index="'+i+
      '" aria-label="'+esc(p.name)+(p.dirty?', 변경 있음':'')+'">'+esc(p.name)+
      (p.dirty?'<span class="pw-dirty" aria-hidden="true">●</span>':'')+'</button></div>'
    ).join('') || '<div class="pw-empty" role="listitem">'+(ok?
      '이 PC에서 Git 프로젝트를 찾지 못했습니다 · chef.config.json 의 projects_roots 확인':'프로젝트 조회 실패')+'</div>';
    if(!ok) toast(result.message || '프로젝트 목록을 읽지 못했습니다.');
  }

  /* 모드 수명과 작업별 구독 수명을 따로 둔다. 늦게 끝난 이전 요청은 적용하지 않는다. */
  function closeChefFeed(){
    if(!chefFeed) return;
    const feed=chefFeed;
    chefFeed=null;
    feed.ctrl.abort();
    feed.stream?.abort();
    clearTimeout(feed.retry);
    clearInterval(feed.pollTimer);
    clearTimeout(feed.refresh);
    chef.sse.ok=false;
    chef.sse.poll=false;
  }
  function closeChefSession(){
    if(!chefSession) return;
    chef.health=null;
    suspendTalkroom();
    if(typeof utStop==='function') utStop();
    if(typeof abortChefQuick==='function') abortChefQuick('session');
    closeChefFeed();
    chefSession.ctrl.abort();
    clearInterval(chefSession.clock);
    clearInterval(chefSession.list);
    chefSession=null;
    hideChefProject();
  }
  async function chefBoot(){
    const session=chefSession={ctrl:new AbortController(),projects:0};
    $('#tp-send').disabled=true;
    setText('#tp-status','조회 중');
    chef.health=null;
    chef.jobs=[];
    chef.projects=[];
    chef.lastState=null;
    chef.sse={ok:false,lastEventId:'',boot:''};
    const track=$('#pw-ticker-track');
    track.removeAttribute('aria-busy');
    track.textContent='프로젝트 조회 중…';
    renderPitwall();
    const health=await chefGet('/api/chef/health',session.ctrl.signal);
    if(session!==chefSession) return;
    if(!health.ok || !health.enabled){
      chef.health={...health,enabled:false};
      track.textContent='프로젝트 조회 불가';
      applyChefState(null);
      return;
    }
    const result=await chefGet('/api/chef/jobs',session.ctrl.signal);
    if(session!==chefSession) return;
    chef.health=health;
    chef.sse.boot=health.boot_id;
    session.clock=setInterval(renderChefSignal,1000);
    loadChefProjects();
    if(result.ok){ chef.jobs=result.jobs; if(typeof utSyncJobs==='function') utSyncJobs(chef.jobs); }
    else toast(result.message);
    if(!chefFeed){
      const previous=chef.jobs.find(job=>job.job_id===chef.jobId);
      selectChefJob(previous?.job_id || chef.jobs[0]?.job_id || null);
    }
    // 개별 작업 구독에는 다른 작업의 생성·상태 변경이 오지 않는다.
    session.list=setInterval(async()=>{
      if(session.listBusy || !chefFeed || !(chef.sse.ok || chef.sse.poll)) return;
      session.listBusy=true;
      const [list,current]=await Promise.all([
        chefGet('/api/chef/jobs',session.ctrl.signal),
        chef.sse.poll || checkChefBoot(chefFeed)
      ]);
      session.listBusy=false;
      if(session!==chefSession || !current || !list.ok) return;
      chef.jobs=list.jobs;
      if(typeof utSyncJobs==='function') utSyncJobs(chef.jobs);
      if(!chef.jobId && chef.jobs.length) selectChefJob(chef.jobs[0].job_id);
      // 대화만 오면 jobs는 같아도 목록의 미리보기와 안 읽은 수가 달라진다.
      // 주방 뷰 등 패널이 숨겨진 상태에서는 기존 스레드 목록 요청을 중단하고 jobs·health 만 유지한다.
      else if(!chef.threadId && (typeof tpPanelVisible!=='function' || tpPanelVisible())) renderTalkroom(chef.lastState);
    },15000);
  }
  function restartChef(){
    closeChefSession();
    if(chef.mode==='chef') chefBoot();
  }
  async function selectChefJob(jobId){
    if(!chefSession || !chef.health?.enabled) return;
    if(chefFeed && chef.jobId===jobId) return refreshChefState();
    closeChefFeed();
    chef.jobId=jobId;
    if(typeof utJobChanged==='function') utJobChanged(jobId);
    chef.sse={ok:false,lastEventId:'',boot:chef.health.boot_id};
    const feed=chefFeed={ctrl:new AbortController(),failures:0,version:0,jobId,events:[]};
    // 첫 조회와 구독 사이에 생긴 이벤트는 같은 커서부터 SSE가 이어 받는다.
    if(jobId) feed.history=loadChefEvents(feed);
    applyChefState(null);
    if(jobId) await refreshChefState();
    if(chefFeed===feed) connectChefStream(feed);
  }
  async function refreshChefState(){
    const feed=chefFeed;
    if(!feed) return;
    const version=++feed.version;
    const path=chef.jobId?'/api/chef/state?job_id='+encodeURIComponent(chef.jobId):'/api/chef/jobs';
    const [snapshot]=await Promise.all([chefGet(path,feed.ctrl.signal),feed.history]);
    if(feed!==chefFeed || version!==feed.version) return;
    if(!snapshot.ok){
      if(snapshot.code==='chef_disabled') restartChef();
      else toast(snapshot.message);
      return;
    }
    if(snapshot.jobs){
      chef.jobs=snapshot.jobs;
      if(typeof utSyncJobs==='function') utSyncJobs(chef.jobs);
      if(chef.jobs.length) return selectChefJob(chef.jobs[0].job_id);
    }
    applyChefState(snapshot.job?snapshot:null);
    return snapshot;
  }

  /* 스냅샷에는 boot_id가 없다. 재접속과 폴링 전에 현재 서버를 확인한다. */
  async function checkChefBoot(feed){
    const before=chef.lastState;
    const health=await chefGet('/api/chef/health',feed.ctrl.signal);
    if(feed!==chefFeed) return false;
    if(health.code==='chef_disabled' || (health.ok && (!health.enabled || health.boot_id!==chef.sse.boot))){
      restartChef();
      return false;
    }
    if(!health.ok) return false;
    chef.health=health;
    // 조회 도중 더 새 스냅샷이 들어오지 않았을 때만 전체 대기 수를 갱신한다.
    if(before===chef.lastState) renderChefQueue(health.queue);
    return true;
  }
  function acceptChefEvent(id){
    const last=chef.sse.lastEventId;
    if(!id || (last && (id.length<last.length || (id.length===last.length && id<=last)))) return false;
    chef.sse.lastEventId=id;
    return true;
  }
  function appendChefEvent(feed,row,id=row?.event_id){
    if(!row || (feed.jobId && row.job_id!==feed.jobId) || !acceptChefEvent(id)) return false;
    if(feed.jobId){
      feed.events.push(row);
      if(feed.events.length>300) feed.events.shift();
    }
    return true;
  }
  async function loadChefEvents(feed,pollTimer){
    // /events와 SSE는 모두 event_id 오름차순이다. 같은 커서로 중복을 제거한다.
    const limit=1000;
    while(feed===chefFeed){
      const after=chef.sse.lastEventId || 'evt-0000000000';
      const path='/api/chef/events?'+(feed.jobId?'job_id='+encodeURIComponent(feed.jobId)+'&':'')+
        'after='+encodeURIComponent(after)+'&limit='+limit;
      const result=await chefGet(path,feed.ctrl.signal);
      if(feed!==chefFeed || !result.ok || !Array.isArray(result.events)) return false;
      if(pollTimer!=null && feed.pollTimer!==pollTimer) return false;
      for(const row of result.events) appendChefEvent(feed,row);
      if(result.events.length<limit || chef.sse.lastEventId===after) return true;
    }
    return false;
  }
  function readChefFrame(feed,raw){
    let id='',event='message';
    const data=[];
    for(const line of raw.split(/\r?\n/)){
      const value=line.slice(line.indexOf(':')+1).replace(/^ /,'');
      if(line.startsWith('id:')) id=value;
      if(line.startsWith('event:')) event=value;
      if(line.startsWith('data:')) data.push(value);
    }
    const row=data.length?JSON.parse(data.join('\n')):null;
    if(!row && !raw.startsWith(':')) return;
    const s=chef.sse;
    if(row?.boot_id && row.boot_id!==s.boot){ restartChef(); return; }
    // HTTP 응답만으로는 복구로 판단하지 않는다. 첫 정상 프레임에서 폴링을 끝낸다.
    clearInterval(feed.pollTimer);
    feed.pollTimer=null;
    feed.failures=0;
    s.ok=true;
    s.failed=false;
    s.received=Date.now();
    s.poll=false;
    renderChefSignal();
    if(event==='snapshot'){
      ++feed.version;
      acceptChefEvent(id);
      if(row.jobs){
        chef.jobs=row.jobs;
        if(typeof utSyncJobs==='function') utSyncJobs(chef.jobs);
        if(row.jobs.length) selectChefJob(row.jobs[0].job_id);
        else applyChefState(null);
      }else applyChefState(row);
      return;
    }
    if(!row || !appendChefEvent(feed,row,id || row.event_id)) return;
    if(feed.refresh) return;
    feed.refresh=setTimeout(()=>{
      feed.refresh=null;
      if(feed===chefFeed) refreshChefState();
    },80);
  }
  async function connectChefStream(feed){
    if(feed!==chefFeed) return;
    if(feed.failures && !await checkChefBoot(feed)) return retryChefStream(feed);
    const stream=feed.stream=new AbortController();
    const headers=authHeaders();
    if(feed.jobId || chef.sse.lastEventId) headers['Last-Event-ID']=chef.sse.lastEventId || 'evt-0000000000';
    const url='/api/chef/stream'+(chef.jobId?'?job_id='+encodeURIComponent(chef.jobId):'');
    // 15초 생존 신호가 두 번 이상 없으면 버퍼링되거나 멎은 연결을 끊는다.
    let deadline;
    function arm(){
      clearTimeout(deadline);
      deadline=setTimeout(()=>stream.abort(),35000);
    }
    arm();
    try{
      const response=await fetch(url,{headers,signal:stream.signal});
      if(!response.ok || !response.body) throw new Error('SSE HTTP '+response.status);
      const reader=response.body.getReader(), decoder=new TextDecoder();
      let buffer='';
      while(feed===chefFeed){
        const chunk=await reader.read();
        if(feed!==chefFeed || chunk.done) break;
        buffer+=decoder.decode(chunk.value,{stream:true});
        let end;
        while(feed===chefFeed && (end=/\r?\n\r?\n/.exec(buffer))){
          arm();
          readChefFrame(feed,buffer.slice(0,end.index));
          buffer=buffer.slice(end.index+end[0].length);
        }
      }
    }catch(e){
      // HTTP 오류, 중간 단절, 잘못된 프레임은 모두 마지막 정상 커서부터 다시 받는다.
    }finally{
      clearTimeout(deadline);
      stream.abort();
    }
    retryChefStream(feed);
  }
  function retryChefStream(feed){
    if(feed!==chefFeed) return;
    const fallback=++feed.failures>=3;
    Object.assign(chef.sse,{ok:false,failed:true,poll:fallback});
    renderChefSignal();
    // 재연결이 오래 걸려도 폴링은 독립적으로 계속한다.
    if(fallback && feed.pollTimer==null){
      feed.pollTimer=setInterval(()=>pollChefEvents(feed),5000);
    }
    const delay=Math.min(30000,5000*2**(feed.failures-1));
    feed.retry=setTimeout(()=>connectChefStream(feed),delay);
  }
  async function pollChefEvents(feed){
    const timer=feed.pollTimer;
    if(feed!==chefFeed || timer==null || feed.pollBusy) return;
    feed.pollBusy=true;
    try{
      if(!await checkChefBoot(feed) || feed.pollTimer!==timer) return;
      if(await loadChefEvents(feed,timer) && feed===chefFeed && feed.pollTimer===timer){
        await refreshChefState();
      }
    }finally{
      feed.pollBusy=false;
    }
  }

  function wireChef(){
    $('#chef-mode-btn').addEventListener('click',()=>setChefMode(chef.mode==='chef'?'normal':'chef'));
    $$('#pw-mode [data-mode]').forEach(b=>b.addEventListener('click',()=>setChefMode(b.dataset.mode)));
    $$('#pw-motion [data-motion]').forEach(b=>b.addEventListener('click',()=>setMotion(b.dataset.motion)));
    $$('#pw-phone [data-phone]').forEach(b=>b.addEventListener('click',()=>{
      chef.phoneAi=b.dataset.phone;
      markChefOption('phone',chef.phoneAi);
      saveChefOption('mungchi.chefPhone',chef.phoneAi);
    }));
    const track=$('#pw-ticker-track');
    for(const event of ['mouseover','focusin','click']){
      track.addEventListener(event,e=>{
        const chip=e.target.closest('.pw-proj-chip');
        if(chip) showChefProject(chip);
      });
    }
    track.addEventListener('mouseleave',()=>{ if(!track.contains(document.activeElement)) hideChefProject(); });
    track.addEventListener('focusout',hideChefProject);
    document.addEventListener('click',e=>{
      if(chef.project && !e.target.closest('.pw-proj-chip, #pw-proj-pop')) hideChefProject();
    });
    document.addEventListener('keydown',e=>{ if(chef.project && e.key==='Escape') hideChefProject(); });
    window.addEventListener('resize',()=>{ if(chef.project) hideChefProject(); });
    for(const [key,dir] of [['prev',-1],['next',1]]){
      $('#pw-proj-'+key).addEventListener('click',()=>{
        hideChefProject();
        track.scrollBy({left:dir*Math.max(120,track.clientWidth*0.8),behavior:chef.motion==='full'?'smooth':'instant'});
      });
    }
    $('#pw-proj-refresh').addEventListener('click',()=>loadChefProjects(true));
    const reduced=window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    setMotion(readChefOption('mungchi.chefMotion',['full','low','off'],reduced?'low':'full'),false);
    chef.phoneAi=readChefOption('mungchi.chefPhone',['none','mungchi','molkang','both'],'none');
    markChefOption('phone',chef.phoneAi);
    setChefMode(readChefOption('mungchi.chefMode',['normal','chef'],'normal'),false);
  }
  // 스크립트 조각과 일반 사무실 초기화가 모두 끝난 뒤 저장된 모드를 복원한다.
  queueMicrotask(wireChef);
