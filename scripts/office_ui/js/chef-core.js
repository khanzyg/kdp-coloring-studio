  /* ---------- 총괄셰프 · 기존 사무실과 분리한 선택·구독 상태 ---------- */
  state.chef={
    mode:'normal', motion:'full', jobId:null, threadId:null, project:null, projects:[],
    jobs:[], health:null, sse:{ok:false,lastEventId:'',boot:''}, phoneAi:'none', lastState:null,
    live:{ok:false,exec:[],projects:[],defaultProjectId:'',rev:null,bootId:'',at:0}
  };
  const chef=state.chef;
  let chefSession=null, chefFeed=null;
  let chefLiveBusy=false;

  /* [chef-exec-live] helpers — /api/live 단건(/exec) 추출(순수 함수 · Node 테스트가 그대로 잘라 쓴다) */
  function chefExecJobsFromLive(data){
    const out=[], seen=new Set();
    const rows=data && Array.isArray(data.jobs)?data.jobs:[];
    for(const row of rows){
      if(!row || row.kind!=='exec' || (row.status!=='running' && row.status!=='queued')) continue;
      const id=String(row.job_id||''); if(!id || seen.has(id)) continue;
      const list=Array.isArray(row.agents)?row.agents:[];
      const statusKeys=row.agent_status && typeof row.agent_status==='object'?Object.keys(row.agent_status):[];
      const agent=String((list[0] && list[0].key) || statusKeys[0] || row.agent || '').toLowerCase();
      if(!['codex','claude','gemini','grok'].includes(agent)) continue;
      const caller=row.caller && typeof row.caller==='object'?row.caller:{};
      seen.add(id);
      out.push({jobId:id, status:row.status, agent:agent,
        callerName:String(caller.name || caller.id || '외부'), callerId:String(caller.id || ''),
        topic:String(row.topic || ''), projectId:String(row.project_id || ''),
        startedAt:String(row.started_at || row.created_at || ''),
        elapsed:Number.isFinite(Number(row.elapsed))?Number(row.elapsed):0,
        queuePosition:row.queue_position!=null && Number.isFinite(Number(row.queue_position))?Number(row.queue_position):null});
    }
    return out;
  }
  function chefExecForAgent(execJobs){
    const map={};
    for(const job of (Array.isArray(execJobs)?execJobs:[])){
      if(!job || !job.agent) continue;
      const cur=map[job.agent];
      if(!cur || (cur.status!=='running' && job.status==='running')) map[job.agent]=job;
    }
    return map;
  }
  function chefExecRowState(name, execJobs, projects, defaultProjectId, defaultName){
    const target=String(name || '').toLowerCase(); if(!target) return '';
    const list=Array.isArray(projects)?projects:[];
    const defaultId=String(defaultProjectId || '').toLowerCase();
    const defaultKeys=new Set();
    if(defaultId) defaultKeys.add(defaultId);
    if(defaultName) defaultKeys.add(String(defaultName).toLowerCase());
    const addKeys=meta=>{ if(!meta) return; for(const v of [meta.id, meta.label, meta.dir_name]) if(v) defaultKeys.add(String(v).toLowerCase()); };
    addKeys(list.find(p=>p && String(p.id || '').toLowerCase()===defaultId));
    let state='';
    for(const job of (Array.isArray(execJobs)?execJobs:[])){
      if(!job) continue;
      let match=false;
      if(job.projectId){
        const id=String(job.projectId).toLowerCase();
        if(id===target) match=true;
        else {
          const meta=list.find(p=>p && String(p.id || '').toLowerCase()===id);
          if(meta) match=[meta.id, meta.label, meta.dir_name].some(v=>v && String(v).toLowerCase()===target);
        }
      } else if(defaultKeys.has(target)) match=true;
      if(!match) continue;
      if(job.status==='running') return 'run';
      state='wait';
    }
    return state;
  }
  /* [/chef-exec-live] helpers */
  function chefExecJobs(){ return (chef.live && Array.isArray(chef.live.exec))?chef.live.exec:[]; }
  function chefExecCounts(){
    let running=0, queued=0;
    for(const job of chefExecJobs()){ if(job.status==='running') running++; else if(job.status==='queued') queued++; }
    return {running,queued};
  }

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
    renderChefProjects();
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
    const counts=chefExecCounts();
    const total=queue==null && !counts.queued?null:(queue||0)+counts.queued;
    const parts=[];
    if(counts.running) parts.push('단건 실행 '+counts.running+'건');
    parts.push(total==null?'대기열 —':'대기열 '+total+'건');
    setText('#pw-queue',parts.join(' · '));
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

  /* ---------- Git 프로젝트 전광판 — 작업 중인 프로젝트를 맨 앞에, 클릭하면 전환 ---------- */
  const CHEF_JOB_CLOSED=['done','stopped','failed','needs_human','stalled','paused','rejected','expired','canceled','cancelled','error'];
  const CHEF_JOB_RUNNING=['running','assembling','reviewing','resuming'];
  function chefJobActive(job){ return !!(job && !CHEF_JOB_CLOSED.includes(job.status)); }
  // 선택한 작업만이 아니라 목록의 모든 작업을 본다(다른 작업이 돌고 있어도 작업 중 표시).
  function chefProjectRunState(){
    const jobs=[];
    if(chef.lastState && chef.lastState.job) jobs.push(chef.lastState.job);
    for(const j of (chef.jobs||[])) if(j && !jobs.some(x=>x.job_id===j.job_id)) jobs.push(j);
    const active=jobs.filter(chefJobActive);
    if(!active.length) return '';
    return active.some(j=>CHEF_JOB_RUNNING.includes(j.status))?'run':'wait';
  }
  // 릴리스·검토·작업 단계용 임시 워크트리/복사본으로 보이는 이름.
  // 일반 프로젝트명(product-review 등)을 임시로 오분류하지 않게 '배포·검토·단계 전용' 형태만 본다.
  const CHEF_TEMP_PATTERNS=[/(^|[-_])deploy[-_](exec|ui|stage|release|pr|test)\w*$/i,/(^|[-_])deploy\d+$/i,/^wt[-_]/i,/[-_]wt$/i,/(^|[-_])chef[-_](review|step\d+)([-_]|$)/i];
  function chefProjectIsTemp(name){ return CHEF_TEMP_PATTERNS.some(re=>re.test(String(name||''))); }
  function officeProjectTag(p){
    if(!p) return '';
    if(typeof officeProjectName==='function') return officeProjectName(p);
    return String(p.label || p.id || '');
  }
  function chefProjectRows(){
    const list=chef.projects || [];
    const registered=state.projects || [];
    const current=(typeof currentProject==='function' ? currentProject()
      : registered.find(p=>p.id===state.projectId) || registered.find(p=>p.is_default) || registered[0] || null);
    const currentName=officeProjectTag(current).toLowerCase();
    const def=registered.find(p=>p.is_default) || current;
    const defName=officeProjectTag(def).toLowerCase();
    const runState=chefProjectRunState();
    const execJobs=chefExecJobs();
    const liveProjects=chef.live && Array.isArray(chef.live.projects)?chef.live.projects:[];
    const liveDefault=chef.live?chef.live.defaultProjectId:'';
    const rows=list.map((p,index)=>{
      const name=String(p && p.name || '').toLowerCase();
      const mine=!!runState && !!name && name===defName;
      const execState=chefExecRowState(name,execJobs,liveProjects,liveDefault,defName);
      let state=execState, execDrives=!!execState;
      if(mine && runState==='run'){ state='run'; execDrives=false; }
      else if(!state && mine){ state=runState; execDrives=false; }
      return {project:p,index,active:!!currentName && name===currentName && !!currentName,
        running:!!state, runState:state, exec:execDrives, dirty:!!(p && p.dirty), temp:chefProjectIsTemp(p && p.name)};
    });
    // 실행·대기 중인 프로젝트를 최우선, 그다음 현재 프로젝트 → 변경 → 나머지 → 임시(맨 뒤).
    const rank=row=>row.temp && !row.active && !row.running ? 5
      : row.running ? 0 : row.active ? 1 : row.dirty ? 2 : 3;
    rows.sort((a,b)=>rank(a)-rank(b)
      || (Number(b.running)-Number(a.running)) || (Number(b.active)-Number(a.active))
      || String(b.project.last_commit_at || '').localeCompare(String(a.project.last_commit_at || '')));
    return rows;
  }
  function hideChefProject(){
    $('#pw-proj-pop').hidden=true;
    $('#pw-ticker-track [aria-describedby]')?.removeAttribute('aria-describedby');
    chef.project=null;
  }
  let chefProjectQuietUntil=0;
  function showChefProject(chip){
    if(Date.now()<chefProjectQuietUntil) return;
    const project=chef.projects[Number(chip.dataset.index)];
    if(!project) return;
    hideChefProject();
    chef.project=project;
    const row=chefProjectRows().find(r=>r.project===project) || {active:false,running:false,dirty:!!project.dirty,temp:chefProjectIsTemp(project.name)};
    const pop=$('#pw-proj-pop');
    const minutes=Math.floor((Date.now()-Date.parse(project.last_commit_at))/60000);
    const ago=Number.isFinite(minutes)?' · '+Math.max(0,minutes)+'분 전':'';
    const descr=project.description_source==='commit'?'README 설명 없음':project.description;
    const stateText=row.runState==='run'?(row.exec?'작업 중 — 단건(/exec) 지시가 이 저장소에서 실행 중입니다.':'작업 중 — 총괄셰프가 이 저장소에서 일하는 중입니다.')
      :row.runState==='wait'?(row.exec?'작업 대기 — 단건(/exec) 지시가 이 저장소 차례를 기다리는 중입니다.':'작업 대기 — 총괄셰프 작업이 이 저장소 차례를 기다리는 중입니다.')
      :row.dirty?'작업 중 — 커밋하지 않은 변경이 있습니다.'
      :row.active?'현재 프로젝트입니다.':'변경 없음';
    pop.innerHTML='<strong>'+esc(project.name)+'</strong>'
      +(project.branch?'<span class="pw-pop-branch">'+esc(project.branch)+'</span>':'')
      +'<p class="pw-pop-state" data-state="'+(row.runState==='run'?'running':row.runState==='wait'?'waiting':row.dirty?'dirty':row.active?'active':'idle')+'">'
      +'<i></i>'+esc(stateText)+'</p>'
      +'<p>'+esc(descr || '설명 없음')+'</p>'
      +'<small>최근 커밋: '+esc(project.commit_subject || '—')+ago+'</small>'
      +(row.temp?'<small class="pw-pop-note">임시 작업 트리·복사본으로 보입니다 — 전광판 뒤쪽에 모아 둡니다.</small>':'')
      +'<small class="pw-pop-hint">'+(row.active?'지금 보고 있는 프로젝트':'클릭하면 이 프로젝트로 전환합니다')+'</small>';
    pop.hidden=false;
    chip.setAttribute('aria-describedby',pop.id);
    const rect=chip.getBoundingClientRect();
    pop.style.left=Math.max(8,Math.min(rect.left,window.innerWidth-pop.offsetWidth-8))+'px';
    pop.style.top=Math.max(8,Math.min(rect.bottom+6,window.innerHeight-pop.offsetHeight-8))+'px';
  }
  function renderChefProjects(force){
    const track=$('#pw-ticker-track');
    if(!track) return;
    if(!chef.projects.length){
      if(force) track.innerHTML='<div class="pw-empty" role="listitem">이 PC에서 Git 프로젝트를 찾지 못했습니다 · chef.config.json 의 projects_roots 확인</div>';
      return;
    }
    const rows=chefProjectRows();
    const sig=rows.map(r=>r.project.name+'|'+[r.index,r.active?'a':'',r.runState,r.exec?'e':'',r.dirty?'d':'',r.temp?'t':''].join('')).join('§');
    if(!force && sig===(chef.projectsSig||'')) return;
    chef.projectsSig=sig;
    const scroll=track.scrollLeft;
    const activeRow=rows.find(r=>r.active);
    const activeName=activeRow?activeRow.project.name:'';
    track.innerHTML=rows.map(r=>{
      const p=r.project, cls=['pw-chip','pw-proj-chip'];
      // '작업 중' 맥박은 지금 일하는 한 칸(실행 중이거나 현재 프로젝트의 변경)에만. 나머지 변경은 '변경' 배지로 차분히.
      const working=r.runState==='run' || (r.active && r.dirty);
      if(r.active) cls.push('is-active');
      if(r.runState) cls.push(r.runState==='run'?'is-running':'is-waiting');
      if(r.dirty) cls.push('is-dirty');
      if(working) cls.push('is-working');
      if(r.temp) cls.push('is-temp');
      const badges=(r.runState==='run'?'<span class="pw-badge-run"><i></i>작업 중</span>'
          :r.runState==='wait'?'<span class="pw-badge-wait"><i></i>대기 중</span>'
          :(r.active && r.dirty)?'<span class="pw-badge-work"><i></i>작업 중</span>'
          :r.dirty?'<span class="pw-badge-change"><i></i>변경</span>':'')
        +(r.active?'<span class="pw-badge-cur">현재</span>':'')
        +(r.temp?'<span class="pw-badge-temp">임시</span>':'');
      const label=[p.name,r.active?'현재 프로젝트':'',
        r.runState==='run'?(r.exec?'단건 지시 실행 중':'총괄셰프 작업 중')
        :r.runState==='wait'?(r.exec?'단건 지시 대기':'총괄셰프 작업 대기')
        :(r.dirty?'변경 있음':''),r.temp?'임시 폴더로 보임':''].filter(Boolean).join(', ');
      return '<div class="pw-item" role="listitem"><button type="button" class="'+cls.join(' ')+'" data-index="'+r.index+
        '" aria-label="'+esc(label)+'"'+(r.active?' aria-current="true"':'')+'>'
        +'<span class="pw-proj-name">'+esc(p.name)+'</span>'+badges+'</button></div>';
    }).join('');
    // 전환이나 재정렬로 현재 프로젝트가 바뀌면 맨 앞으로 보이게 스크롤을 되돌린다.
    track.scrollLeft=(activeName && activeName!==chef.projectsActiveName)?0:scroll;
    chef.projectsActiveName=activeName;
    // 열린 팝오버가 있으면 새 칩 기준으로 다시 그린다(끝난 단건 작업이 실행 중으로 남지 않게).
    if(chef.project){
      const openRow=rows.find(r=>r.project===chef.project);
      const openChip=openRow && track.querySelector('.pw-proj-chip[data-index="'+openRow.index+'"]');
      if(openChip && Date.now()>=chefProjectQuietUntil) showChefProject(openChip);
      else if(!openChip) hideChefProject();
    }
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
    chef.projectsSig='';
    if(ok) renderChefProjects(true);
    else track.innerHTML='<div class="pw-empty" role="listitem">프로젝트 조회 실패</div>';
    if(!ok) toast(result.message || '프로젝트 목록을 읽지 못했습니다.');
  }
  let chefProjectBusy=false;
  async function switchChefProjectByChip(chip){
    const project=chef.projects[Number(chip.dataset.index)];
    if(!project || chefProjectBusy) return;
    const row=chefProjectRows().find(r=>r.project===project);
    if(row && row.active){ toast('이미 현재 프로젝트 · '+project.name); return; }
    if(typeof switchOfficeProjectByName!=='function'){ toast('프로젝트 전환을 지금 화면에서 할 수 없습니다'); return; }
    chefProjectBusy=true;
    chip.setAttribute('aria-busy','true');
    try{
      const result=await switchOfficeProjectByName(project.name);
      if(result && result.ok){
        // 칩 순서가 바뀌며 커서 아래 칩이 바뀌므로, 잠깐 팝오버를 닫아 둔다.
        chefProjectQuietUntil=Date.now()+700;
        hideChefProject();
        toast((result.registered?'프로젝트 등록·전환 · ':'프로젝트 전환 · ')+project.name);
        renderChefProjects(true);
      }else{
        toast((result && result.message) || '프로젝트를 바꾸지 못했습니다.');
      }
    }finally{
      chefProjectBusy=false;
      chip.removeAttribute('aria-busy');
    }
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
    clearInterval(chefSession.live);
    chefSession=null;
    chef.live={ok:false,exec:[],projects:[],defaultProjectId:'',rev:null,bootId:'',at:0};
    hideChefProject();
  }
  async function chefBoot(){
    const session=chefSession={ctrl:new AbortController(),projects:0};
    $('#tp-send').disabled=true;
    setText('#tp-status','조회 중');
    chef.health=null;
    chef.jobs=[];
    chef.projects=[];
    chef.projectsSig='';
    chef.lastState=null;
    chef.sse={ok:false,lastEventId:'',boot:''};
    chef.live={ok:false,exec:[],projects:[],defaultProjectId:'',rev:null,bootId:'',at:0};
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
    session.live=setInterval(pollChefLive,4000);
    pollChefLive();
    loadChefProjects();
    if(result.ok){ chef.jobs=result.jobs; if(typeof utSyncJobs==='function') utSyncJobs(chef.jobs); renderChefProjects(); }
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
      renderChefProjects();       // 다른 작업의 시작·종료 배지도 목록 갱신과 함께 전광판에 반영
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
      renderChefProjects();
      if(chef.jobs.length) return selectChefJob(chef.jobs[0].job_id);
    }
    applyChefState(snapshot.job?snapshot:null);
    return snapshot;
  }

  /* 스냅샷에는 boot_id가 없다. 재접속과 폴링 전에 현재 서버를 확인한다. */
  async function pollChefLive(){
    const session=chefSession;
    if(!session || !chef.health?.enabled || chef.mode!=='chef' || chefLiveBusy) return;
    chefLiveBusy=true;
    try{
      let path='/api/live';
      if(chef.live.rev!=null && chef.live.bootId)
        path+='?boot_id='+encodeURIComponent(chef.live.bootId)+'&rev='+encodeURIComponent(chef.live.rev);
      const data=await chefGet(path,session.ctrl.signal);
      if(session!==chefSession) return;
      if(!data || data.ok===false) return;
      chef.live.ok=true; chef.live.at=Date.now();
      if(data.unchanged) return;
      const exec=chefExecJobsFromLive(data);
      const projects=Array.isArray(data.projects)?data.projects.map(p=>({
        id:String(p && p.id || ''), label:String(p && p.label || ''), dir_name:String(p && p.dir_name || '')
      })).filter(p=>p.id):[];
      chef.live={ok:true, exec, projects,
        defaultProjectId:String(data.default_project_id || ''),
        rev:Number.isFinite(Number(data.rev))?Number(data.rev):null,
        bootId:String(data.boot_id || ''), at:Date.now()};
      renderPitwall();
      renderChefProjects();
      renderKitchen(chef.lastState);
    }catch(e){
      if(session===chefSession) chef.live.ok=false;
    }finally{
      chefLiveBusy=false;
    }
  }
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
    for(const event of ['mouseover','focusin']){
      track.addEventListener(event,e=>{
        const chip=e.target.closest('.pw-proj-chip');
        if(chip) showChefProject(chip);
      });
    }
    // 클릭 = 이 프로젝트로 전환(등록된 프로젝트면 바로, PC 로컬이면 등록 후 전환).
    // 이미 현재 프로젝트인 칩만 설명 팝오버를 열어 둔다(터치·키보드에서도 동작).
    track.addEventListener('click',e=>{
      const chip=e.target.closest('.pw-proj-chip');
      if(!chip || e.target.closest('[aria-busy="true"]')) return;
      const project=chef.projects[Number(chip.dataset.index)];
      const row=project && chefProjectRows().find(r=>r.project===project);
      if(row && row.active){ showChefProject(chip); return; }
      switchChefProjectByChip(chip);
    });
    window.addEventListener('office:projects',()=>{ if(chef.projects.length) renderChefProjects(); });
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
