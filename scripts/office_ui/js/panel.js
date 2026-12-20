  function shorten(s,n){ if(!s) return ''; return s.length>n ? '…'+s.slice(-n) : s; }
  function clip(s,n){ s=String(s||'').trim(); return s.length>n ? s.slice(0,n-1)+'…' : s; }

  // 1초 폴링이 innerHTML 을 통째로 덮어써 펼침·스크롤이 날아가던 문제를 고친다.
  // 카드는 회의(job)당 한 번만 만들고, 이후에는 상태·본문 텍스트만 바꿔 끼운다.
  function renderAnswers(job){
    const box=$('#pane-answers');
    if(!job){
      if(box.dataset.job!==''){
        box.dataset.job='';
        box.innerHTML='<div class="ans"><div class="body empty">아직 답변이 없습니다.</div></div>';
      }
      return;
    }
    const keys = Object.keys(job.agents||{});
    if(!keys.length) return;
    if(box.dataset.job!==job.job_id){
      box.dataset.job = job.job_id;
      box.innerHTML = keys.map(k=>{
        const a=job.agents[k]||{}, m=META[k]||{color:'#94a3b8',label:k};
        const text=(job.answers||{})[k]||'';
        const err=(job.errors||{})[k]||'';
        return `<details class="ans" data-k="${escapeHTML(k)}" ${text?'open':''}>
          <summary><span class="dot" style="background:${escapeHTML(m.color)}"></span>${escapeHTML(m.label)}
            <span class="st">${escapeHTML(labelStatus(a))}</span></summary>
          <div class="body ${text?'':'empty'}">${escapeHTML(text || err || '아직 답변이 없습니다.')}</div>
        </details>`;
      }).join('');
      // 사용자가 직접 접었는지 기억해 두면, 뒤늦게 본문이 와도 다시 펼치지 않는다.
      $$('.ans', box).forEach(card=>{
        card.addEventListener('toggle', ()=>{ card.dataset.userClosed = card.open ? '' : '1'; });
      });
    }
    keys.forEach(k=>{
      const escKey = (typeof CSS!=='undefined' && CSS.escape) ? CSS.escape(k) : String(k).replace(/["\\]/g, '\\$&');
      const card=$(`.ans[data-k="${escKey}"]`, box);
      if(!card) return;
      const a=job.agents[k]||{};
      const st=$('.st', card);
      const label=labelStatus(a);
      if(st && st.textContent!==label) st.textContent=label;
      const body=$('.body', card);
      const text=(job.answers||{})[k]||'';
      const err=(job.errors||{})[k]||'';
      const want=text || err || '아직 답변이 없습니다.';
      if(body && body.dataset.text!==want){
        body.dataset.text=want;
        body.textContent=want;            // textContent — 스크롤·선택을 건드리지 않는다
        body.classList.toggle('empty', !text);
      }
      if(text && !card.dataset.seen){
        card.dataset.seen='1';
        if(!card.dataset.userClosed) card.open=true;   // 도착한 답변은 바로 펼쳐 보여 준다
      }
    });
    // 답변이 아직 하나도 없을 때 — 빈 공간 대신 상태를 설명한다
    const anyText = keys.some(k=>((job.answers||{})[k]||'').trim());
    let hint = $('.ans-hint', box);
    if(!anyText){
      if(!hint){
        hint = document.createElement('div');
        hint.className = 'ans-hint';
        box.appendChild(hint);
      }
      const label = job.status === 'running'
        ? '4대장이 답변을 쓰고 있습니다 <i></i><i></i><i></i><br>도착하는 대로 여기에 펼쳐집니다.'
        : job.status === 'queued'
        ? '대기열에서 기다리는 중입니다 — 앞 작업이 끝나면 자동으로 시작합니다.'
        : '답변이 없습니다. 오른쪽 아래에서 4대장에게 지시해 보세요.';
      if(hint.dataset.label !== label){ hint.dataset.label = label; hint.innerHTML = label; }
    } else if(hint){ hint.remove(); }
  }
  function labelStatus(a){
    if(!a) return '';
    const s=a.status;
    if(a.canceled) return '중단됨';
    if(s==='ok') return (a.seconds!=null?a.seconds+'s · ':'')+(a.chars||0).toLocaleString()+'자';
    if(s==='pending') return '대기';
    if(s==='running') return '작업 중…';
    if(s==='timeout') return '시간 초과';
    if(s==='stall_timeout') return '멈춤 감지';
    if(s==='error') return '오류';
    return s||'';
  }
  function escapeHTML(s){ return String(s).replace(/[&<>"']/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }

  function msgImages(images){
    if(!images||!images.length) return '';
    return '<div class="msg-imgs">'+images.map(im=>`<img src="${escapeHTML(im.url||'')}" alt="${escapeHTML(im.name||'첨부')}" title="${escapeHTML(im.name||'')}" loading="lazy">`).join('')+'</div>';
  }

  // 누가 부른 일인지(외부 AI 이름·아이콘) — 서버가 timeline·jobs 에 caller 를 실어 준다.
  function callerChip(c){
    if(!c||!c.id) return '';
    return `<span class="caller-chip" data-caller="${escapeHTML(c.id)}" title="${escapeHTML(c.id)}">${escapeHTML(c.icon||'🤖')} ${escapeHTML(c.name||c.id)}</span>`;
  }
  function renderTimeline(items){
    const box=$('#pane-timeline');
    const sig = items.map(i=>i.at+i.text+((i.caller&&i.caller.id)||'')).join('|');
    if(box.dataset.sig===sig) return;
    const keep = box.scrollTop;
    box.dataset.sig=sig;
    box.innerHTML = items.slice().reverse().map(i=>{
      const kind = String(i.kind||'').replace(/[^a-zA-Z0-9_-]/g,'');
      const clock = escapeHTML(String(i.clock||'').slice(0,8));
      return `<div class="tl k-${escapeHTML(kind)}">
      <time>${clock}</time><span class="txt">${callerChip(i.caller)}${escapeHTML(i.text||'')}</span></div>`;
    }).join('')
      || '<div class="ans"><div class="body empty">아직 기록이 없습니다.</div></div>';
    box.scrollTop = keep;
  }

  function renderChat(d){
    const box=$('#chat-log');
    const items=[];
    (d.inbox&&d.inbox.items||[]).forEach(m=>items.push({kind:'memo',at:m.created_at,text:m.text,id:m.id,
      read:m.read_at,images:m.images||[],drive:m.drive_url,board:m.board_id}));
    (d.replies||[]).forEach(r=>items.push({kind:'reply',at:r.created_at,text:r.text,id:r.id}));
    items.sort((a,b)=>String(a.at).localeCompare(String(b.at)));
    const html = items.map(it=> it.kind==='memo'
      ? `<div class="msg memo">${escapeHTML(it.text)}${msgImages(it.images)}${it.drive?`<a href="${escapeHTML(it.drive)}" target="_blank" rel="noopener noreferrer">원본 열기</a> · ${escapeHTML(it.board)}`:""}
           <div class="meta"><span>${escapeHTML(String(it.at||'').slice(11,16))}</span>
             <span>${it.read?'✅ 뭉치가 읽어감':'⏳ 대기 중'}</span>
             ${it.text?`<button class="mini" data-copymsg="${escapeHTML(it.text)}">복사</button>`:''}</div></div>`
      : `<div class="msg reply">${escapeHTML(it.text)}
           <div class="meta"><span>뭉치 · ${escapeHTML(String(it.at||'').slice(11,16))}</span></div></div>`
    ).join('');
    if(box.dataset.sig!==html){
      const atBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 30;
      box.dataset.sig=html;
      box.innerHTML = html || '<div class="msg sys">PC에서 뭉치에게 메모를 남기거나, 4대장에게 바로 지시할 수 있습니다.</div>';
      if(atBottom) box.scrollTop=box.scrollHeight;
    }
  }

  /* ---------- projects · 자료 · 첨부 (V2) ---------- */
  function currentProject(){
    return state.projects.find(p=>p.id===state.projectId) || state.projects.find(p=>p.is_default) || state.projects[0] || null;
  }
  function updateProjectChip(){
    const p=currentProject();
    $('#proj-name').textContent = p ? p.label : '프로젝트 없음';
    const s=p&&p.summary;
    const bits=[];
    if(s&&s.is_repo){ if(s.branch) bits.push(s.branch); if(s.head) bits.push(s.head); if(s.changed_files) bits.push('Δ'+s.changed_files); }
    $('#proj-meta').textContent = bits.join(' · ');
    $('#proj-btn').title = p ? `${p.label}${p.root?' — '+p.root:''}` : '프로젝트 없음';
  }
  function fmtChars(n){ n=Number(n)||0; return n>=1000 ? (n/1000).toFixed(1)+'k' : String(n); }
  function renderProjects(){
    updateProjectChip();
    const list=$('#proj-list');
    const sig=JSON.stringify([state.projectId, state.projects.map(p=>[p.id,p.label,p.summary||null])]);
    if(list.dataset.sig===sig) return;
    list.dataset.sig=sig;
    list.innerHTML=state.projects.map(p=>{
      const s=p.summary||{};
      const meta=[s.branch,s.head,s.changed_files?`변경 ${s.changed_files}`:''].filter(Boolean).join(' · ');
      return `<button class="proj-item${p.id===state.projectId?' on':''}" data-proj="${escapeHTML(p.id)}">`+
             `<span>${escapeHTML(p.label)}</span><small>${escapeHTML(meta||p.root||p.id)}</small></button>`;
    }).join('') || '<div class="ctx-body">등록된 프로젝트가 없습니다.</div>';
  }
  /* ---------- 작업 카드 — 회의·단건 지시를 작업마다 한 장씩, 동시에 보여 준다 ---------- */
  const JOB_CARD_DONE_MAX = 3;      // 실행 중은 전부, 끝난 작업은 최근 몇 장만
  function fmtClock(sec){
    sec=Math.max(0,Math.floor(sec));
    return String(Math.floor(sec/60)).padStart(2,'0')+':'+String(sec%60).padStart(2,'0');
  }
  function fmtSpan(sec){
    sec=Math.max(0,Math.round(sec));
    return sec<60 ? sec+'초' : Math.floor(sec/60)+'분 '+(sec%60)+'초';
  }
  function jobCardState(j){
    if(j.status==='running') return 'running';
    if(j.status==='queued') return 'queued';
    if(j.status==='canceled') return 'canceled';
    if(j.status==='error' || j.outcome==='failed') return 'failed';
    return 'done';
  }
  function jobCardHTML(j){
    const st=jobCardState(j), id=escapeHTML(j.job_id), exec=j.kind==='exec';
    const names=(j.agent_names&&j.agent_names.length) ? j.agent_names.join('·') : (j.kind_label||'작업');
    const dots=(j.agents||[]).map(a=>`<i class="jc-dot" style="background:${(META[a.key]||{}).color||'#94a3b8'}"></i>`).join('');
    const badge = st==='running' ? (exec ? '단건 지시 · 작업 중' : '회의 진행 중')
                : st==='queued' ? ('대기열'+(j.queue_position?' · '+j.queue_position+'번째':''))
                : st==='canceled' ? '중지됨'
                : st==='failed' ? '실패'
                : '완료 · '+fmtSpan(j.elapsed||0);
    const open = st!=='running' && st!=='queued' && state.openJobCard===j.job_id;
    const busy = !!state.cancelingJobs[j.job_id];
    return `<div class="job-card is-${st}" data-job="${id}">`
      + `<button type="button" class="jc-main" data-open="${id}"${st==='running'||st==='queued'?' disabled':` aria-expanded="${open}"`}>`
      +   `<span class="jc-row"><span class="jc-who">${dots}${escapeHTML(names)}</span>`
      +   `<span class="jc-badge">${st==='running'?'<i class="jc-pulse"></i>':''}${escapeHTML(badge)}</span>`
      +   (st==='running' ? `<span class="jc-time">${fmtClock(j.elapsed||0)}</span>` : '')+`</span>`
      +   `<span class="jc-topic">${escapeHTML(j.topic||'(제목 없음)')}</span>`
      +   (st==='failed' && j.error ? `<span class="jc-err">${escapeHTML(j.error)}</span>` : '')
      + `</button>`
      + (st==='running'||st==='queued' ? `<button type="button" class="jc-stop" data-stop="${id}"${busy?' disabled':''}>${busy?'중지 중…':(state.confirmStopJob===j.job_id?'한 번 더 눌러 중지':'⏹ 중지')}</button>` : '')
      + (open ? `<div class="jc-body">${escapeHTML(state.jobSummaries[j.job_id]||'결과를 불러오는 중…')}</div>` : '')
      + `</div>`;
  }
  function renderJobCards(jobs){
    const box=$('#job-cards'); if(!box) return;
    const live=j=>j.status==='running'||j.status==='queued';
    const shown=jobs.filter(live)
      .concat(jobs.filter(j=>!live(j)).slice(0,JOB_CARD_DONE_MAX));
    const sig=shown.map(j=>j.job_id+j.status+(j.outcome||'')+(j.queue_position||'')).join('|')+'#'+(state.openJobCard||'')
      +'#'+(state.jobSummaries[state.openJobCard]||'').length+'#'+Object.keys(state.cancelingJobs).join(',')+'#'+(state.confirmStopJob||'');
    if(box.dataset.sig!==sig){ box.dataset.sig=sig; box.innerHTML=shown.map(jobCardHTML).join(''); }
    const now=Date.now();
    shown.forEach(j=>{
      if(j.status!=='running') return;
      const t=box.querySelector(`.job-card[data-job="${CSS.escape(j.job_id)}"] .jc-time`);
      if(t){ t.dataset.base=j.elapsed||0; t.dataset.at=now; t.textContent=fmtClock(j.elapsed||0); }
    });
  }
  // 서버 응답이 늦어도 경과 시간은 1초마다 스스로 올라간다.
  setInterval(()=>{
    $$('#job-cards .jc-time').forEach(t=>{
      t.textContent=fmtClock(Number(t.dataset.base||0)+(Date.now()-Number(t.dataset.at||Date.now()))/1000);
    });
  }, 1000);
  async function stopJobCard(jobId){
    if(state.cancelingJobs[jobId]) return;
    // 1회 확인 — 팝업 대신 같은 버튼을 한 번 더 누르게 한다(4초 안에 안 누르면 원래대로).
    if(state.confirmStopJob!==jobId){
      state.confirmStopJob=jobId; renderJobCards(state.jobs);
      setTimeout(()=>{ if(state.confirmStopJob===jobId){ state.confirmStopJob=null; renderJobCards(state.jobs); } }, 4000);
      return;
    }
    state.confirmStopJob=null;
    state.cancelingJobs[jobId]=true; renderJobCards(state.jobs);
    try{
      const res=await api('/jobs/'+encodeURIComponent(jobId)+'/cancel',{method:'POST'});
      toast(res && res.canceled ? '⏹️ 작업을 중지했습니다' : '이미 끝난 작업입니다 · 상태 '+((res&&res.status)||'?'));
      delete state.jobCache[jobId];
    }catch(e){ toast('중지 실패: '+e.message); }
    finally{ delete state.cancelingJobs[jobId]; renderJobCards(state.jobs); poll(); }
  }
  async function toggleJobCard(jobId){
    state.openJobCard = state.openJobCard===jobId ? null : jobId;
    renderJobCards(state.jobs);
    if(!state.openJobCard || state.jobSummaries[jobId]) return;
    try{
      const job=await fetchJob(jobId);
      const lines=Object.keys(job.agents||{}).map(k=>{
        const a=job.agents[k]||{}, text=((job.answers||{})[k]||a.error||'(답변 없음)').trim();
        return (a.label||k)+': '+text.slice(0,400)+(text.length>400?'…':'');
      });
      state.jobSummaries[jobId]=lines.join('\n\n')||'(결과 없음)';
    }catch(e){ state.jobSummaries[jobId]='결과를 불러오지 못했습니다: '+e.message; }
    renderJobCards(state.jobs);
  }
  function renderJobs(jobs){
    state.jobs=jobs;
    renderJobCards(jobs);
    const sel=$('#job-select');
    if(!sel) return;
    const sig=jobs.map(j=>j.job_id+j.status+j.ok_count).join('|')+'#'+(state.viewJobId||'');
    if(sel.dataset.sig===sig) return;
    sel.dataset.sig=sig;
    const opts=jobs.map(j=>{
      const t=(j.created_at||'').slice(11,16);
      const who=(j.caller&&j.caller.id&&j.caller.id!=='pc')?((j.caller.icon||'🤖')+' '):'';
      const label=`${t} · ${who}${(j.topic||'').slice(0,20)} (${j.ok_count}/${j.agent_count})`;
      return `<option value="${escapeHTML(j.job_id)}">${escapeHTML(label)}</option>`;
    }).join('');
    sel.innerHTML='<option value="">최신 회의</option>'+opts;
    sel.value=state.viewJobId||'';
  }
  /* 프로젝트 이름·경로 → 등록 프로젝트 찾기. 전광판(chef)에서도 같은 규칙을 쓴다. */
  function officeProjectName(p){
    if(!p) return '';
    const root=String(p.canonical_root || p.root || '').replace(/[\\/]+$/,'');
    if(root) return root.split(/[\\/]/).pop() || p.label || p.id || '';
    // 원격(터널·인앱) 목록에는 root 대신 dir_name 이 있다.
    if(p.dir_name) return String(p.dir_name);
    return p.label || p.id || '';
  }
  // 전광판 이름은 폴더명이다 — 폴더명 일치만 먼저 본다(라벨만 같은 다른 폴더를 잘못 고르지 않게).
  function findOfficeProjectByFolder(name){
    const want=String(name||'').trim().toLowerCase();
    if(!want) return null;
    return state.projects.find(p=>officeProjectName(p).toLowerCase()===want) || null;
  }
  function findOfficeProjectByName(name){
    const want=String(name||'').trim().toLowerCase();
    if(!want) return null;
    return findOfficeProjectByFolder(name)
      || state.projects.find(p=>String(p.label||'').toLowerCase()===want)
      || state.projects.find(p=>String(p.id||'').toLowerCase()===want)
      || null;
  }
  function officeProjectParentDirs(){
    const dirs=[];
    state.projects.forEach(p=>{
      const root=String(p && (p.canonical_root || p.root) || '').replace(/[\\/]+$/,'');
      const cut=root.lastIndexOf(root.includes('\\')?'\\':'/');
      if(cut>0){ const dir=root.slice(0,cut); if(!dirs.includes(dir)) dirs.push(dir); }
    });
    return dirs;
  }
  function joinFsPath(dir,name){
    const sep=String(dir).includes('\\')?'\\':'/';
    return String(dir).replace(/[\\/]+$/,'')+sep+String(name);
  }
  function notifyProjectsChanged(){
    try{ window.dispatchEvent(new CustomEvent('office:projects')); }catch(e){}
  }
  /* 상단 전광판의 Git 프로젝트를 현재 프로젝트로 바꾼다.
     등록된 프로젝트면 바로 전환하고, Desktop 같은 이웃 폴더의 Git 저장소면
     PC 로컬 화면에서만 그 폴더를 프로젝트로 등록한 뒤 전환한다. */
  async function switchOfficeProjectByName(name){
    const existing=findOfficeProjectByFolder(name);
    if(existing){ switchProject(existing.id); return {ok:true,project:existing,registered:false}; }
    let lastError=null;
    if(CFG.local){
      const dirs=officeProjectParentDirs();
      for(const dir of dirs){
        try{
          const res=await api('/api/projects',{method:'POST',body:JSON.stringify({label:name,path:joinFsPath(dir,name),require_git:true})});
          if(res && res.project){
            // 등록 성공 즉시 탐색을 멈추고 그 프로젝트로 전환한다. 목록·요약 재조회 실패가 전환을 막지 않게 분리.
            const entry=Object.assign({canonical_root:res.project.root},res.project);
            if(!(state.projects||[]).some(p=>p.id===entry.id)){
              state.projects=(state.projects||[]).concat([entry]);
              renderProjects();
            }
            switchProject(res.project.id);
            try{ await refreshProjects(); }catch(e){}
            return {ok:true,project:res.project,registered:true};
          }
        }catch(e){ lastError=e; }
      }
    }
    // 폴더명 일치가 없고 등록도 안 됐을 때만 라벨·id 로 마지막 폴백.
    const fallback=findOfficeProjectByName(name);
    if(fallback){ switchProject(fallback.id); return {ok:true,project:fallback,registered:false}; }
    if(!CFG.local){
      return {ok:false,message:'다른 Git 프로젝트로 바꾸려면 PC 화면(127.0.0.1)에서 열어 주세요.'};
    }
    if(!officeProjectParentDirs().length) return {ok:false,message:'등록된 프로젝트 경로를 알 수 없어 이 프로젝트를 등록하지 못했습니다.'};
    return {ok:false,message:(lastError && lastError.message) || '이 프로젝트를 사무실에 등록하지 못했습니다.'};
  }
  function switchProject(id){
    if(id===state.projectId) return;
    state.drafts[state.projectId||'']=$('#chat-input').value;   // 프로젝트별 안건 초안
    state.attachmentsByProject.set(state.projectId||'',state.attachments);
    state.projectId=id||null;
    state.attachments=state.attachmentsByProject.get(state.projectId||'')||[];
    renderAttachments();
    state.viewJobId=null;
    applyLive({job:null,jobs:[],agents:{},timeline:[],tunnel_url:state.lastTunnel});
    state.ctx=null; state.ctxAt=0;
    state.seenAnswers.clear(); state.lastDoneJob=null; state.lastJobId=null;
    const box=$('#pane-answers');
    box.dataset.job='';
    box.innerHTML='<div class="ans"><div class="body empty">회의가 끝나면 답변이 여기에 쌓였습니다.</div></div>';
    $('#chat-input').value=state.drafts[state.projectId||'']||'';
    $('#ctx-body').textContent='자료를 모으는 중…';
    renderProjects();
    closeProjMenu();
    loadContext(true);
    poll();
    notifyProjectsChanged();
  }
  function openProjMenu(){
    $('#proj-menu').hidden=false;
    renderProjects();
    refreshProjects();          // 브랜치·커밋·변경 수는 목록 API 에서 받아 온다
  }
  function closeProjMenu(){ $('#proj-menu').hidden=true; }

  async function refreshProjects(){
    try{
      const d=await api('/api/projects');
      state.projects=d.projects||state.projects;
      if(!state.projectId) state.projectId=d.default_id||null;
      renderProjects();
      notifyProjectsChanged();
    }catch(e){ /* 목록은 라이브 폴링에서도 온다 */ }
  }
  async function registerProject(){
    const err=$('#np-error');
    const path=$('#np-path').value.trim();
    if(!path){ err.textContent='폴더 경로를 넣어 주세요.'; return; }
    err.textContent='등록 중…';
    try{
      const res=await api('/api/projects',{method:'POST',body:JSON.stringify({
        label:$('#np-label').value.trim(), path:path,
        role:$('#np-role').value.trim(), issue_repo:$('#np-issue').value.trim()})});
      const p=res.project;
      $('#proj-modal').hidden=true;
      ['np-label','np-path','np-role','np-issue'].forEach(id=>{ $('#'+id).value=''; });
      await refreshProjects();
      switchProject(p.id);
      toast(`프로젝트 등록 · ${p.label}`);
    }catch(e){ err.textContent=e.message; }
  }

  async function loadContext(force){
    const p=currentProject();
    const body=$('#ctx-body');
    if(contextRequest && contextRequest.project===p?.id && !force) return;
    if(contextRequest) contextRequest.controller.abort();
    contextRequest=null;
    if(!p){ body.textContent='등록된 프로젝트가 없습니다. 위 “프로젝트 추가”로 폴더를 등록하세요.'; return; }
    if(force) body.textContent='자료를 모으는 중…';
    const request={project:p.id,controller:new AbortController()};
    contextRequest=request;
    try{
      const data=await api(`/api/projects/${encodeURIComponent(p.id)}/context?dry=1${force?'&refresh=1':''}`,{signal:request.controller.signal});
      if(contextRequest!==request || state.projectId!==p.id) return;
      state.ctx=data; state.ctxAt=Date.now();
      const item=state.projects.find(x=>x.id===p.id);
      if(item && data.summary){ item.summary=data.summary; updateProjectChip(); }
      renderContext();
    }catch(e){ if(contextRequest===request && state.projectId===p.id && e.name!=='AbortError') body.textContent='자료 미리보기 실패: '+e.message; }
    finally{ if(contextRequest===request) contextRequest=null; }
  }
  function renderContext(){
    const box=$('#ctx-body'), d=state.ctx;
    if(!d){ return; }
    const bits=(d.sources||[]).map(s=>{
      const cls=(s.state==='ok')?'ok':((s.state==='missing'||s.state==='error')?'warn':'empty');
      let val='';
      if(s.kind==='agents') val=s.chars?fmtChars(s.chars)+'자':'없음';
      else if(s.kind==='commits') val=(s.count!=null?s.count+'개':'없음');
      else if(s.kind==='status') val=(s.count!=null?s.count+'곳 변경':'변경 없음');
      else if(s.kind==='issues') val=(s.state==='error'?'조회 실패':(s.state==='empty'?'0건':(s.count||0)+'건'));
      const label=s.kind==='issues'?'이슈':s.label;
      return `<span class="ctx-src ${cls}" title="${escapeHTML(s.note||'')}">${escapeHTML(label)} ${escapeHTML(val)}</span>`;
    }).join('');
    const off=!state.ctxAttach;
    box.innerHTML = bits
      + `<span class="ctx-total ${off?'off':''}">${off?'자료 붙이기 꺼짐 — 안건만 전송':`총 ${fmtChars(d.total_chars)}자 붙습니다`}</span>`
      + `<span class="ctx-stamp"> · ${escapeHTML(String(d.collected_at||'').slice(11,16))} 수집${d.truncated?' · 일부 잘림':''}</span>`;
  }

  const MAX_ATTACH=6, MAX_ATTACH_BYTES=10*1024*1024;
  function addImageFiles(files){
    const target=state.attachments;
    Array.from(files||[]).forEach(file=>{
      if(!file) return;
      if(target.length+(state.pendingReads.get(target)||0)>=MAX_ATTACH){ toast(`이미지는 최대 ${MAX_ATTACH}장입니다`); return; }
      if(!/^image\/(png|jpeg|webp)$/.test(file.type||'')){ toast('PNG · JPG · WEBP 만 붙일 수 있습니다'); return; }
      if(file.size>MAX_ATTACH_BYTES){ toast('이미지는 한 장 10MB 이하입니다'); return; }
      const reader=new FileReader();
      state.pendingReads.set(target,(state.pendingReads.get(target)||0)+1);
      reader.onloadend=()=>state.pendingReads.set(target,state.pendingReads.get(target)-1);
      reader.onerror=()=>toast('이미지를 읽지 못했습니다.');
      reader.onload=()=>{
        target.push({name:file.name||('clipboard-'+Date.now()+'.png'), data:String(reader.result), bytes:file.size||0});
        if(target===state.attachments) renderAttachments();
      };
      reader.readAsDataURL(file);
    });
  }
  function renderAttachments(){
    const strip=$('#attach-strip');
    strip.innerHTML=state.attachments.map((a,i)=>`<div class="thumb"><img src="${a.data}" alt="">`+
      `<button class="x" data-rm="${i}" title="빼기">×</button>`+
      `<span class="sz">${Math.max(1,Math.round((a.bytes||0)/1024))}KB</span></div>`).join('');
    const n=state.attachments.length;
    $('#send').textContent = state.mode==='run' ? (n?`지시 +${n}`:'지시') : (n?`메모 +${n}`:'메모');
  }

  /* ---------- chat actions ---------- */
  function selectedAgents(){
    return AGENT_KEYS.filter(k=>state.selected.has(k));
  }
  function syncChips(){
    $$('#agent-chips .chip').forEach(c=>{
      const a=c.dataset.agent;
      if(a==='all'){ c.classList.toggle('on', state.selected.size===AGENT_KEYS.length); }
      else c.classList.toggle('on', state.selected.has(a));
    });
  }
  async function send(){
    if(state.sending) return;              // Ctrl+Enter 와 버튼이 겹쳐 2건 가는 것을 막는다
    const input=$('#chat-input');
    const raw=input.value, text=raw.trim();
    const projectId=state.projectId, attachContext=state.ctxAttach, mode=state.mode;
    const draftFiles=state.attachments, submitted=draftFiles.slice();
    if(state.pendingReads.get(draftFiles)){ toast('이미지를 읽는 중입니다. 잠시 뒤 보내 주세요.'); return; }
    if(!text && !state.attachments.length){ toast('내용을 적어 주세요'); input.focus(); return; }
    const images=submitted.map(a=>({name:a.name, data:a.data}));
    const btn=$('#send');
    state.sending=true; btn.disabled=true;
    try{
      if(mode==='run'){
        const agents=selectedAgents();
        if(!agents.length){ toast('에이전트를 한 개 이상 골라 주세요'); return; }
        let topic=text || '첨부한 이미지를 보고 의견을 주세요.';
        if(images.length){
          // 이미지는 서버 .office_inbox_files/ 에 저장하고, CLI 에는 그 경로를 알려 준다.
          const saved=await api('/api/inbox',{method:'POST',body:JSON.stringify({text:'', images:images})});
          const paths=((saved.message||{}).images||[]).map(im=>im.path||im.stored).filter(Boolean);
          if(paths.length) topic += '\n\n[첨부 이미지]\n'+paths.map(p=>'- '+p).join('\n');
        }
        const res=await api('/api/local-run',{method:'POST',body:JSON.stringify({
          topic:topic, agents:agents, timeout:900, project_id:projectId, attach_context:attachContext})});
        const extra=(res.context_chars?` · 자료 ${fmtChars(res.context_chars)}자`:'')+(images.length?` · 이미지 ${images.length}장`:'');
        toast(res.queued ? `회의 대기 ${res.queue_position}번째` : `${agents.length}명에게 지시를 보냈습니다${extra}`);
        if(state.projectId===projectId) state.viewJobId=null;
        setTimeout(poll,300);
      }else{
        const res=await api('/api/inbox',{method:'POST',body:JSON.stringify({text:text, images:images})});
        toast('💬 뭉치에게 메모를 남겼습니다'+(images.length?` · 이미지 ${images.length}장`:''));
        state.localMemos.push(res.message);
        poll();
      }
      for(const image of submitted){
        const i=draftFiles.indexOf(image);
        if(i>=0) draftFiles.splice(i,1);
      }
      if(state.projectId===projectId){
        if(input.value===raw) input.value='';
        renderAttachments();
      }else if(state.drafts[projectId||'']===raw){
        state.drafts[projectId||'']='';
      }
    }catch(e){ toast('실패: '+e.message); }
    finally{ state.sending=false; btn.disabled=false; }
  }

  /* ---------- ⏹️ 작업 중단 ---------- */
  // 실행 중(running/on_air)일 때만 버튼을 보인다. 누르면 확인 없이 즉시 서버에 중단을 보낸다.
  function updateCancelButton(jobId){
    const btn=$('#cancel-job'); if(!btn) return;
    if(state.cancelPending){
      btn.hidden=false; btn.disabled=true; btn.textContent='⏹️ 중단 중…'; return;
    }
    btn.textContent='⏹️ 작업 중단';
    if(jobId){ btn.hidden=false; btn.disabled=false; btn.dataset.job=jobId; }
    else{ btn.hidden=true; btn.disabled=true; delete btn.dataset.job; }
  }
  async function cancelJob(){
    const btn=$('#cancel-job');
    if(!btn || state.cancelPending) return;
    const live = state.live || {};
    const jobId = btn.dataset.job
      || ((live.job && live.job.status==='running') ? live.job.job_id : null);
    if(!jobId){ toast('지금 실행 중인 작업이 없습니다'); updateCancelButton(null); return; }
    state.cancelPending=true; updateCancelButton(jobId);
    try{
      const res = await api('/jobs/'+encodeURIComponent(jobId)+'/cancel',{method:'POST'});
      if(res && res.canceled) toast('⏹️ 작업을 중단했습니다 · 이미 받은 답변은 그대로 남습니다');
      else toast('이미 끝난 작업입니다 · 상태 '+((res&&res.status)||'?'));
      delete state.jobCache[jobId];
    }catch(e){
      toast('중단 실패: '+e.message);
    }finally{
      state.cancelPending=false;
      updateCancelButton(null);
      poll();
    }
  }

  /* ---------- minutes ---------- */
  async function fetchJob(jobId){
    if(state.jobCache[jobId]) return state.jobCache[jobId];
    const data = await api('/jobs/'+jobId);
    state.jobCache[jobId]=data;
    return data;
  }
  async function copyMinutes(){
    const job = state.live && state.live.job;
    if(!job){ toast('아직 회의록이 없습니다'); return; }
    try{
      let md = state.minutesCache[job.job_id];
      if(!md){
        const full = await fetchJob(job.job_id);
        md = (full.minutes&&full.minutes.markdown) || buildLocalMarkdown(full);
      }
      await copyText(md,'📋 회의록 복사');
    }catch(e){ toast('복사 실패: '+e.message); }
  }
  function buildLocalMarkdown(job){
    const lines=['# '+(job.topic||'회의')+' — 로컬 4대장 회의록','',
      '- 일시: '+(job.created_at||''), '- 소요: '+job.elapsed+'초',''];
    Object.entries(job.agents||{}).forEach(([k,a])=>{
      lines.push(`## ${(META[k]||{}).label||k} — ${a.status}`);
      lines.push(''); lines.push((job.answers||{})[k] || (job.errors||{})[k] || '(없음)'); lines.push('');
    });
    return lines.join('\n');
  }

