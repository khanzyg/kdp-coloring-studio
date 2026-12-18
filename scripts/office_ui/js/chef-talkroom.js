  /* ---------- 작업별 톡방 ---------- */
  const tp = {
    view:null, drafts:new Map(), busy:false, wired:false, agent:'all',
    clock:new Intl.DateTimeFormat('ko-KR',{timeZone:'Asia/Seoul',month:'numeric',day:'numeric',
      hour:'2-digit',minute:'2-digit',hourCycle:'h23'})
  };
  const tpLabels = {
    draft:'초안', approval_pending:'승인 대기', phone_ai_wait:'폰 AI 대기', queued:'대기 중',
    ready:'준비', running:'진행 중', assembling:'합치는 중', reviewing:'검토 중', done:'완료',
    stopped:'중단', failed:'실패', needs_human:'확인 필요', resuming:'재개 중',
    pending:'대기', granted:'승인', rejected:'거절', expired:'만료', timeout:'시간 초과',
    created:'생성', started:'시작', progress:'진행', registered:'등록', user:'사용자',
    system:'시스템', chef:'총괄셰프', worker:'담당자', agent:'담당자', 'phone-ai':'폰 AI',
    pc:'PC', phone:'휴대폰', read:'읽음', received:'명세 접수', assigned:'배정', work:'실행',
    assembly:'조립', review:'검수', notice:'알림', stalled:'정체', retry:'재시도', position:'대기 순서',
    checkpoint:'중간 저장', stale:'이전 응답', handed_off:'승계', invited:'초대', joined:'입장',
    delegation:'승인 위임', auto_granted:'자동 승인', unverified:'검증 보류', resumed:'재개',
    completed_with_unread:'미확인 지시 있음', decision:'결정', error:'오류',
    instruct:'지시', edit:'수정', approve:'승인', stop:'중단', reject:'거절'
  };
  function tpLabel(key){
    return Object.hasOwn(tpLabels,key) ? tpLabels[key] : META[key]?.label || key || '대기';
  }
  function tpNode(tag, cls, text){
    const el=document.createElement(tag);
    if(cls) el.className=cls;
    if(text!=null) el.textContent=text;
    return el;
  }
  function tpTime(at){
    const date=new Date(at), time=tpNode('time', '', '—');
    if(at && Number.isFinite(date.getTime())){
      time.textContent=tp.clock.format(date);
      time.dateTime=date.toISOString(); time.title=at;
    }
    return time;
  }
  function tpChip(status){
    const chip=tpNode('span','tp-chip',tpLabel(status));
    chip.dataset.status=status || '';
    return chip;
  }
  function tpError(error){
    return error?.message || error?.code || '요청을 처리하지 못했습니다.';
  }
  function tpLine(text){
    return String(text || '').replace(/\s+/g,' ').trim();
  }
  function tpReadKey(id){ return 'mungchi.chefRead:'+id; }
  function tpLastRead(id){
    try{ return localStorage.getItem(tpReadKey(id)); }catch{ return null; }
  }
  function tpNewer(id, prev){
    return !prev || id.localeCompare(prev,'en',{numeric:true})>0;
  }
  function tpJob(id){
    return state.chef.jobs?.find(job=>job.job_id===id);
  }

  function tpCard(thread){
    const id=thread.job_id, job=tpJob(id);
    const card=tpNode('button','tp-card'), head=tpNode('span','tp-meta');
    const title=tpLine(thread.title || job?.title) || id;
    card.type='button'; card.dataset.jobId=id; card.title=title;
    head.append(tpNode('strong','',title),tpChip(job?.status || thread.status),tpTime(thread.last_activity_at));
    card.append(head,tpNode('span','tp-preview',tpLine(thread.text) || '첫 대화를 기다립니다.'));
    const unread=Number(thread.unread);
    if(unread>0 && (!thread.last_event_id || tpNewer(thread.last_event_id,tpLastRead(id)))){
      const badge=tpNode('span','tp-unread',unread.toLocaleString('ko-KR'));
      badge.setAttribute('aria-label','안 읽은 메시지 '+badge.textContent+'개');
      card.append(badge);
    }
    card.addEventListener('click',()=>openThread(id));
    return card;
  }
  // 셰프 미디어는 로컬에서도 Bearer 전용이다. 원본 경로에 토큰을 붙이지 않는다.
  function tpReleaseMedia(view){
    if(!view?.media) return;
    const {observer,ctrl,urls}=view.media;
    observer?.disconnect();
    ctrl.abort();
    urls.forEach(url=>URL.revokeObjectURL(url));
    view.media=null;
  }
  async function tpLoadMedia(view,player){
    const {ctrl,urls}=view.media;
    async function load(url){
      const response=await fetch(url,{headers:authHeaders(),signal:ctrl.signal,redirect:'error'});
      if(!response.ok) throw new Error('media_missing');
      return response.blob();
    }
    function useBlob(blob){
      const url=URL.createObjectURL(blob);
      urls.add(url);
      return url;
    }
    try{
      if(player.dataset.poster && player.dataset.hasThumb!=='false'){
        // 썸네일이 없는 서버는 thumb에도 영상 원본을 반환할 수 있다.
        const poster=await load(player.dataset.poster).catch(()=>null);
        if(!tpCurrent(view)) return;
        if(poster?.type.startsWith('image/')) player.poster=useBlob(poster);
        else if(poster?.type.startsWith('video/')){ player.src=useBlob(poster); return; }
      }
      const blob=await load(player.dataset.src);
      if(tpCurrent(view)) player.src=useBlob(blob);
    }catch{
      if(tpCurrent(view)) player.onerror();
    }
  }
  function tpObserveMedia(view,player){
    if(!view.media){
      const observer=typeof IntersectionObserver==='function' ? new IntersectionObserver(entries=>{
        for(const entry of entries){
          if(!entry.isIntersecting || !tpCurrent(view)) continue;
          observer.unobserve(entry.target);
          tpLoadMedia(view,entry.target);
        }
      },{root:$('#tp-timeline'),rootMargin:'120px'}) : null;
      view.media={observer,ctrl:new AbortController(),urls:new Set()};
    }
    if(view.media.observer) view.media.observer.observe(player);
    else tpLoadMedia(view,player);
  }
  function tpMedia(media){
    const name=media.name || media.path?.split(/[\\/]/).pop()?.replace(/^[0-9a-f]{16}-/,'') || '첨부 파일';
    const sha=media.sha256 || media.sha || media.id;
    const box=tpNode('div','tp-media');
    const missing=()=>box.replaceChildren(tpNode('span','tp-media-missing',
      'PC가 꺼져 있거나 링크가 만료됐습니다 · '+name));
    if(!sha){ missing(); return box; }
    const video=media.mime?.startsWith('video/') || media.kind==='video';
    const player=tpNode(video?'video':'img');
    const url='/api/chef/media/file?id='+encodeURIComponent(sha)+'&variant=';
    player.onerror=missing;
    if(video){
      player.controls=true; player.preload='metadata'; player.dataset.poster=url+'thumb';
      if(media.thumb==='') player.dataset.hasThumb='false';
      player.setAttribute('aria-label',name);
    }else{ player.alt=name; player.loading='lazy'; }
    player.dataset.src=url+'view';
    box.append(player);
    tpObserveMedia(tp.view,player);
    return box;
  }
  function tpMessage(msg){
    const row=tpNode('div','tp-msg'), head=tpNode('div','tp-meta');
    const author=msg.author || msg.agent || msg.actor || 'system';
    row.dataset.kind=msg.kind || 'system'; row.dataset.agent=msg.agent || author;
    row.dataset.eventId=msg.event_id;
    head.append(tpNode('strong','',tpLabel(author)),tpTime(msg.at),tpChip(msg.status));
    row.append(head,tpNode('p','tp-summary',tpLine(msg.text) || '—'));
    if(msg.media) row.append(tpMedia(msg.media));
    const raw=tpNode('details','tp-raw');
    raw.append(tpNode('summary','','원문'),tpNode('pre','',clip(JSON.stringify(msg,null,2),2000)));
    row.append(raw);
    return row;
  }

  // 목록·스레드·필터를 바꿀 때마다 새 보기로 교체해 늦게 온 응답을 버린다.
  function tpResetView(id, boundary=tpLastRead(id), markRead=false){
    tp.view?.ctrl?.abort();
    tpReleaseMedia(tp.view);
    state.chef.threadId=id;
    tp.view={id,boundary,markRead,seen:new Set(),after:'',divider:false,boot:state.chef.health?.boot_id,ctrl:null};
    $('#tp-back').hidden=$('#tp-thread').hidden=!id;
    $('#tp-threads').hidden=true;
    $('#tp-empty').hidden=$('#tp-more').hidden=true;
    $('#tp-task-filter').hidden=true;
    $('#tp-timeline').replaceChildren();
    $('#tp-threads').replaceChildren();
    $('#tp-sub').textContent=id?'작업 대화':'작업 스레드';
    $('#tp-status').textContent='조회 중';
    if(typeof utSyncPane==='function') utSyncPane();
  }
  function tpChangeThread(id){
    if(tp.view){
      const draft=tp.view.draft;
      draft.text=$('#tp-input').value;
      if(draft.text || draft.files.length) tp.drafts.set(tp.view.id,draft);
      else tp.drafts.delete(tp.view.id);
    }
    tpResetView(id,id?tpLastRead(id):null,!!id);
    tp.view.draft=tp.drafts.get(id) || {text:'',files:[]};
    $('#tp-input').value=tp.view.draft.text;
    $('#tp-kind').value=''; $('#tp-errors').setAttribute('aria-pressed','false');
    tpSelectAgent('all'); tpCloseMentions(); tpPreview(); tpRenderFiles();
  }
  async function openThread(jobId){
    if(tp.busy || !tpCurrent(tp.view)) return;
    tpChangeThread(jobId);
    const view=tp.view;
    await selectChefJob(jobId);
    if(tpCurrent(view) && !view.queried) renderTalkroom(state.chef.lastState);
  }
  function tpFilter(){
    const prev=tp.view;
    tpResetView(prev.id,prev.boundary,prev.markRead);
    tp.view.draft=prev.draft;
    tp.view.taskId=prev.taskId;
    renderTalkroom(state.chef.lastState);
  }
  function tpSelectAgent(agent){
    tp.agent=agent;
    $$('#tp-agents [data-agent]').forEach(btn=>btn.setAttribute('aria-pressed',String(btn.dataset.agent===agent)));
  }
  function tpEmpty(message){
    $('#tp-empty').textContent=message;
    $('#tp-empty').hidden=false; $('#tp-threads').hidden=true;
  }
  function tpThreadHeader(view, snapshot){
    const job=snapshot?.job?.job_id===view.id ? snapshot.job : tpJob(view.id);
    const title=$('#tp-thread-title');
    title.textContent=title.title=tpLine(job?.title || view.title) || view.id;
    $('#tp-thread-step').textContent=job?.phase?tpLabel(job.phase):'';
    const filter=$('#tp-task-filter');
    filter.hidden=!view.taskId;
    if(view.taskId) filter.textContent='#'+view.taskId+' · 필터 해제';
    const superseded=typeof utIsSuperseded==='function' && utIsSuperseded(view.id);
    $('#tp-status').textContent=superseded?'승계 완료':tpLabel(job?.status);
    // 중단·재개 — 톡방에서 바로 engine.stop/resume 으로 이어지게 한다.
    const state=job?.status || '';
    const stopBtn=$('#tp-stop'), resumeBtn=$('#tp-resume');
    if(stopBtn) stopBtn.hidden=!['draft','approval_pending','phone_ai_wait','ready','queued','running','assembling','reviewing'].includes(state);
    if(resumeBtn) resumeBtn.hidden=!['stopped','failed','needs_human','paused'].includes(state);
  }
  function tpTimelineUrl(view){
    const params=new URLSearchParams({job_id:view.id,limit:'200'});
    if(view.after) params.set('after',view.after);
    if(tp.agent!=='all') params.set('agent',tp.agent);
    if($('#tp-kind').value) params.set('kind',$('#tp-kind').value);
    if($('#tp-errors').getAttribute('aria-pressed')==='true'){
      params.set('errors_only','1');
      params.set('errors','1'); // 1단계 서버의 필드명
    }
    view.filtered=!!view.taskId || params.has('agent') || params.has('kind') || params.has('errors');
    return '/api/chef/talk?'+params;
  }
  function tpPanelVisible(){
    if(document.hidden || state.chef.mode!=='chef') return false;
    const app=$('#app');
    if(app?.dataset.chefView && app.dataset.chefView!=='talk') return false;
    if(state.chef.view && state.chef.view!=='talk') return false;
    const panel=$('#chef-panel');
    if(!panel || panel.hidden) return false;
    const rect=panel.getBoundingClientRect();
    return rect.width>0 && rect.height>0;
  }
  function tpSyncVisibility(){
    if(state.chef.mode!=='chef') return;
    if(!tpPanelVisible()){
      if(tp.view?.ctrl){ tp.view.ctrl.abort(); tp.view.ctrl=null; tp.view.loading=false; }
      tp.stale=true;
      return;
    }
    if(tp.stale && tp.view && tpCurrent(tp.view)){
      tp.stale=false;
      renderTalkroom(state.chef.lastState);
    }
  }
  function tpCurrent(view){
    return tp.view===view && !view.suspended && state.chef.mode==='chef' &&
      state.chef.health?.enabled && view.boot===state.chef.health.boot_id;
  }
  function tpAtEnd(box){
    return box.scrollHeight-box.clientHeight-box.scrollTop<2;
  }
  function tpMarkRead(){
    const view=tp.view;
    if(!view?.id || !tpCurrent(view) || !view.after || view.filtered || document.hidden ||
       $('#chef-panel').hidden || $('#tp-thread').hidden || !tpAtEnd($('#tp-timeline'))) return;
    if(tpNewer(view.after,tpLastRead(view.id))){
      try{ localStorage.setItem(tpReadKey(view.id),view.after); }catch{ /* 이 기기의 저장소가 차단됨 */ }
    }
    if(view.markRead){
      view.markRead=false;
      chefPost('/api/chef/talk/read',{job_id:view.id,last_event_id:view.after}).then(result=>{
        if(!result.ok && tpCurrent(view)) toast('읽음 동기화 실패 · '+tpError(result));
      });
    }
  }
  function tpAppend(view,messages){
    const box=$('#tp-timeline');
    const follow=tpAtEnd(box);
    $('.tp-notice',box)?.remove();
    const fragment=document.createDocumentFragment();
    for(const msg of messages){
      const id=msg.event_id;
      if(!id || view.seen.has(id) || (msg.job_id && msg.job_id!==view.id)) continue;
      // 서버가 과제 필터를 지원하지 않으므로 숨긴 메시지도 다음 조회 커서에 반영한다.
      view.after=id;
      if(msg.status==='read' || (view.taskId && msg.task_id!==view.taskId)) continue;
      if(view.boundary && !view.divider && tpNewer(id,view.boundary)){
        fragment.append(tpNode('div','tp-read','— 여기까지 읽음 —'));
        view.divider=true;
      }
      fragment.append(tpMessage(msg));
      view.seen.add(id);
    }
    if(!view.seen.size) fragment.append(tpNode('p','tp-notice',view.taskId?'해당 과제의 기록이 없습니다.':
      view.filtered?'조건에 맞는 메시지가 없습니다.':'첫 대화를 기다립니다.'));
    box.append(fragment);
    if(follow) box.scrollTop=box.scrollHeight;
    $('#tp-more').hidden=messages.length<200;
    tpMarkRead();
  }
  async function tpLoad(view){
    if(!tpCurrent(view)) return;
    if(!tpPanelVisible()){ tp.stale=true; return; }
    if(view.loading){ view.again=true; return; }
    view.queried=view.loading=true;
    const ctrl=view.ctrl=new AbortController();
    try{
      const data=await chefGet(view.id?tpTimelineUrl(view):'/api/chef/talk/threads',ctrl.signal);
      if(!tpCurrent(view) || view.ctrl!==ctrl || !tpPanelVisible()) return;
      if(!data.ok){
        $('#tp-status').textContent='조회 실패';
        if(!view.id) tpEmpty(tpError(data));
        else{
          const box=$('#tp-timeline');
          $('.tp-notice',box)?.remove();
          box.append(tpNode('p','tp-notice',tpError(data)));
        }
        return;
      }
      if(view.id){
        const before=view.after;
        tpAppend(view,data.messages || []);
        if(view.taskId && data.messages?.length===200 && view.after!==before) view.again=true;
      }
      else{
        const threads=data.threads || [];
        // 승계 완료 회차는 세지 않는다. 목록은 왼쪽 단(#ut-threads)이 그린다.
        $('#tp-status').textContent=utSetThreads(threads)+'개';
        if(!threads.length) tpEmpty('아직 작업이 없습니다. 아래에 첫 지시를 입력해 주세요.');
        else{
          $('#tp-empty').hidden=true;
        }
      }
    }finally{
      if(view.ctrl===ctrl){
        view.ctrl=null;
        view.loading=false;
        if(view.again && tpCurrent(view) && tpPanelVisible()){ view.again=false; tpLoad(view); }
      }
    }
  }
  function suspendTalkroom(){
    if(!tp.view) return;
    tp.view.ctrl?.abort();
    tp.view.ctrl=null;
    tp.view.loading=false;
    tp.view.suspended=true;
    tp.stale=false;
    tpReleaseMedia(tp.view);
    tpCloseMentions();
    $('#tp-thread').hidden=$('#tp-back').hidden=true;
    $('#tp-task-filter').hidden=true;
    $('#tp-timeline').replaceChildren();
    $('#tp-status').textContent='대기';
    tpEmpty('총괄셰프 연결을 확인하고 있습니다.');
    if(typeof utSyncPane==='function') utSyncPane();
    tpLock(tp.busy);
  }
  function renderTalkroom(snapshot){
    if(state.chef.mode!=='chef') return;
    if(!tp.wired){ tpWire(); tpChangeThread(null); }
    const chef=state.chef;
    if(!chef.health?.enabled){
      if(tp.view.id || !tp.view.offline) tpChangeThread(null);
      tp.view.offline=true;
      tpLock(tp.busy);
      $('#tp-status').textContent='꺼짐';
      tpEmpty(chef.health?.message || '총괄셰프가 꺼져 있습니다. PC에서 엔진을 켜 주세요.');
      return;
    }
    if(!tpCurrent(tp.view) || tp.view.offline) tpChangeThread(tp.view.id && chef.jobId || null);
    tpLock(tp.busy);
    if(tp.view.id && chef.jobId && chef.jobId!==tp.view.id && !tp.busy) tpChangeThread(chef.jobId);
    if(tp.view.id) tpThreadHeader(tp.view,snapshot);
    if(!tpPanelVisible()){ tp.stale=true; return; }
    tp.stale=false;
    return tpLoad(tp.view);
  }

  /* ---------- 입력·멘션·첨부 ---------- */
  function tpResult(text,error=false){
    const line=$('#tp-intent');
    line.textContent=text; line.dataset.error=String(error);
  }
  async function tpJobAction(action){
    const id=state.chef.jobId;
    if(!id || tp.busy) return;
    tpLock(true);
    try{
      const body=action==='stop'?{reason:'톡방에서 중단'}:{};
      const data=await chefPost('/api/chef/jobs/'+encodeURIComponent(id)+'/'+action,body);
      if(!data.ok) tpResult(tpError(data),true);
      else tpResult(action==='stop'?'작업을 중단했습니다.':'작업을 다시 배정했습니다.');
      await refreshChefState();
    }catch(error){
      tpResult(tpError(error),true);
    }finally{
      tpLock(false);
      renderTalkroom(state.chef.lastState);
    }
  }
  function tpPreview(){
    if(state.chef.tpMode==='quick') return tpResult('빠른 전략 · 제안 요청');
    const text=$('#tp-input').value.replace(/@[\w가-힣-]+/g,'')
      .replace(/(?:안|못|절대|금지|do\s+not|don't|never|not|no)\s*(?:중단|중지|멈춰|멈추|정지|stop)|(?:중단|중지|멈춰|멈추|정지|stop)\s*(?:은|는|을|를)?\s*(?:하?지|하면)?\s*(?:마|말|않|안|금지|아니|아님|없이)/gi,'');
    const intent=/중단|중지|멈춰|멈추|정지|\bstop\b/i.test(text) ? '중단' :
      /거절|반려|거부|승인하지\s*마|\breject\b/i.test(text) ? '거절' :
      /승인|\bapprove\b/i.test(text) ? '승인' : '지시';
    tpResult('로컬 추정 · '+intent+(tp.view.id?'':' · 새 작업'));
  }
  function tpCloseMentions(){
    tp.choices=[];
    $('#tp-mentions').replaceChildren();
    $('#tp-input').removeAttribute('aria-activedescendant');
  }
  function tpHighlight(index){
    tp.choice=(index+tp.choices.length)%tp.choices.length;
    $$('#tp-mentions button').forEach((btn,i)=>btn.setAttribute('aria-selected',String(tp.choice===i)));
    $('#tp-input').setAttribute('aria-activedescendant','tp-option-'+tp.choice);
  }
  function tpPick(index){
    const input=$('#tp-input');
    input.setRangeText('@'+tp.choices[index]+' ',tp.start,input.selectionStart,'end');
    tpCloseMentions(); tpPreview(); input.focus();
  }
  function tpSuggest(){
    tpCloseMentions();
    const input=$('#tp-input');
    const match=input.value.slice(0,input.selectionStart).match(/(?:^|[^\p{L}\p{N}_])@([\w가-힣]*)$/u);
    if(!match || input.selectionStart!==input.selectionEnd || state.chef.tpMode==='quick') return;
    const query=match[1].toLowerCase();
    tp.start=input.selectionStart-query.length-1;
    tp.choices=AGENT_KEYS.filter(key=>key.startsWith(query) || META[key].label.startsWith(query));
    tp.choices.forEach((key,i)=>{
      const btn=tpNode('button','','@'+META[key].label);
      btn.type='button'; btn.id='tp-option-'+i; btn.tabIndex=-1;
      btn.setAttribute('role','option'); btn.dataset.agent=key;
      btn.addEventListener('pointerdown',event=>event.preventDefault());
      btn.addEventListener('click',()=>tpPick(i));
      $('#tp-mentions').append(btn);
    });
    if(tp.choices.length) tpHighlight(0);
  }
  function tpKey(event){
    if(event.isComposing || event.keyCode===229) return;
    if(tp.choices.length && ['ArrowDown','ArrowUp','Enter','Escape'].includes(event.key)){
      event.preventDefault(); event.stopPropagation();
      if(event.key==='Escape') tpCloseMentions();
      else if(event.key==='Enter') tpPick(tp.choice);
      else tpHighlight(tp.choice+(event.key==='ArrowDown'?1:-1));
    }else if(event.key==='Enter' && (event.ctrlKey || event.metaKey)){
      event.preventDefault(); tpSend();
    }else if(['ArrowLeft','ArrowRight','Home','End'].includes(event.key)) tpCloseMentions();
  }
  function tpRenderFiles(){
    const strip=$('#tp-attach-strip'), files=tp.view.draft.files;
    strip.replaceChildren();
    for(const item of files){
      const slot=tpNode('div','tp-attachment'), name=item.file.name;
      slot.title=name;
      if(item.url){
        const preview=tpNode(item.file.type.startsWith('video/')?'video':'img');
        preview.src=item.url; preview.setAttribute('aria-label',name);
        slot.append(preview);
      }
      const remove=tpNode('button','','×');
      remove.type='button'; remove.disabled=tp.busy;
      remove.setAttribute('aria-label',name+' 삭제');
      remove.addEventListener('click',()=>{
        files.splice(files.indexOf(item),1); tpRenderFiles(); tpPreview();
      });
      slot.append(tpNode('span','',name),remove);
      strip.append(slot);
    }
  }
  function tpAttach(files){
    if(tp.busy || state.chef.tpMode==='quick') return;
    const items=tp.view.draft.files;
    const errors=[];
    for(const file of files){
      const video=file.type.startsWith('video/'), limit=video?24:8;
      if(items.length>=4){ errors.push('첨부는 최대 4개입니다.'); break; }
      if(!/^(image\/(png|jpeg|webp|gif)|video\/(mp4|webm))$/.test(file.type)){
        errors.push(file.name+' · PNG, JPG, WebP, GIF, MP4, WebM만 가능합니다.'); continue;
      }
      if(!file.size || file.size>limit*1024*1024){
        errors.push(file.name+(file.size?' · '+limit+'MB를 초과했습니다.':' · 빈 파일입니다.')); continue;
      }
      const item={file}, reader=new FileReader();
      items.push(item);
      reader.onload=()=>{
        item.url=reader.result;
        if(tp.view.draft.files===items && items.includes(item)) tpRenderFiles();
      };
      reader.onerror=reader.onabort=()=>{
        if(!items.includes(item)) return;
        items.splice(items.indexOf(item),1);
        if(tp.view.draft.files===items){ tpRenderFiles(); tpResult(file.name+' · 파일을 읽을 수 없습니다.',true); }
      };
      reader.readAsDataURL(file);
    }
    tpRenderFiles();
    if(errors.length) tpResult(errors.join(' '),true);
    else tpPreview();
  }
  function tpLock(busy){
    tp.busy=busy;
    const disabled=busy || !tpCurrent(tp.view);
    $('#tp-busy').hidden=!busy;
    $('#tp-send').disabled=disabled;
    $('#tp-back').disabled=$('#tp-input').readOnly=busy;
    $('#tp-attach-btn').disabled=disabled || state.chef.tpMode==='quick';
    $$('#tp-attach-strip button,[data-tp-mode]').forEach(btn=>btn.disabled=busy);
  }
  function tpUuid(){
    if(crypto.randomUUID) return crypto.randomUUID();
    const bytes=crypto.getRandomValues(new Uint8Array(16));
    bytes[6]=(bytes[6]&15)|64; bytes[8]=(bytes[8]&63)|128;
    return Array.from(bytes,(b,i)=>([4,6,8,10].includes(i)?'-':'')+b.toString(16).padStart(2,'0')).join('');
  }
  async function tpSubmit(path,body){
    const data=await chefPost('/api/chef/'+path,body);
    if(!data.ok) throw new Error(tpError(data));
    return data;
  }
  async function tpSend(){
    if(tp.busy || !tpCurrent(tp.view)) return;
    const input=$('#tp-input'), draft=tp.view.draft, files=draft.files;
    const prompt=input.value.trim();
    const quick=state.chef.tpMode==='quick';
    let id=tp.view.id;
    if(!prompt && (quick || !id || !files.length)) return tpResult('내용을 입력해 주세요.',true);
    if(!quick && files.some(item=>!item.url)) return tpResult('첨부 파일을 읽고 있습니다. 잠시 후 보내 주세요.',true);
    tpCloseMentions(); tpLock(true);
    let result='';
    try{
      if(quick) return await sendChefQuick(prompt);
      const mentions=[];
      const text=prompt.replace(/(^|[^\p{L}\p{N}_])@([\p{L}\p{N}_-]+)/gu,(whole,prefix,name)=>{
        const key=AGENT_KEYS.find(k=>k===name.toLowerCase() || META[k].label===name) || name;
        if(!mentions.includes(key)) mentions.push(key);
        return prefix+'@'+key;
      });
      if(Array.from(text).length>4000) return tpResult('지시는 4,000자까지 입력하세요.',true);
      // 응답 유실 뒤 같은 입력으로 재시도하면 이전 키를 사용한다.
      if(!id){
        const phone=state.chef.phoneAi || 'none';
        if(draft.job?.goal!==text || draft.job.phone_ai!==phone){
          draft.job={title:clip(tpLine(text),80),goal:text,phone_ai:phone,idempotency_key:tpUuid()};
        }
        const created=await tpSubmit('jobs',draft.job);
        id=created.job?.job_id;
        if(!id) throw new Error('생성한 작업의 번호를 확인할 수 없습니다.');
        tp.drafts.delete(null);
        tpResetView(id,null,true); tp.view.draft=draft; tp.view.title=created.job.title;
        await selectChefJob(id);
      }
      if(text){
        if(draft.talk?.text!==text) draft.talk={job_id:id,text,mentions,idempotency_key:tpUuid()};
        const sent=await tpSubmit('talk',draft.talk);
        result='전송 · '+tpLabel(sent.intent)+' · '+(sent.target?'@'+sent.target:'전체');
        draft.talk=null; draft.text='';
        if(tp.view.draft===draft) input.value='';
        tpResult(result);
      }
      let count=0;
      while(files.length){
        const {file,url}=files[0];
        files[0].caption ??= Array.from(text).slice(0,1000).join('');
        await tpSubmit('media/upload',{job_id:id,name:file.name,mime:file.type,
          data:url.slice(url.indexOf(',')+1),caption:files[0].caption});
        files.shift(); count++; tpRenderFiles();
      }
      if(count) tpResult((result?result+' · ':'')+'첨부 '+count+'개 전송');
    }catch(error){
      tpResult((result?result+' · 첨부 실패 · ':'')+tpError(error),true);
    }finally{
      tpLock(false);
      if(!quick) renderTalkroom(state.chef.lastState);
    }
  }
  function tpWire(){
    tp.wired=true;
    const input=$('#tp-input'), menu=tpNode('div','tp-mentions');
    menu.id='tp-mentions'; menu.setAttribute('role','listbox'); menu.setAttribute('aria-label','멘션할 담당자');
    input.parentElement.append(menu);
    input.setAttribute('aria-autocomplete','list'); input.setAttribute('aria-controls',menu.id);
    $('#tp-intent').setAttribute('role','status');
    const taskFilter=tpNode('button');
    taskFilter.type='button'; taskFilter.id='tp-task-filter'; taskFilter.hidden=true;
    $('#tp-thread .tp-threadbar').append(taskFilter);
    taskFilter.addEventListener('click',()=>{ tp.view.taskId=null; tpFilter(); });
    window.addEventListener('chef:filter',({detail})=>{
      const taskId=detail?.taskId, jobId=state.chef.jobId;
      if(!jobId || !taskId || tp.busy || !tpCurrent(tp.view)) return;
      tpChangeThread(jobId);
      tp.view.taskId=taskId;
      renderTalkroom(state.chef.lastState);
      taskFilter.focus({preventScroll:true});
      taskFilter.scrollIntoView({block:'nearest'});
    });
    $('#tp-back').addEventListener('click',()=>{ tpChangeThread(null); renderTalkroom(null); });
    $$('#tp-agents [data-agent]').forEach(btn=>btn.addEventListener('click',()=>{
      tpSelectAgent(btn.dataset.agent); tpFilter();
    }));
    $('#tp-errors').addEventListener('click',({currentTarget:btn})=>{
      btn.setAttribute('aria-pressed',String(btn.getAttribute('aria-pressed')!=='true')); tpFilter();
    });
    const stopBtn=tpNode('button');
    stopBtn.type='button'; stopBtn.id='tp-stop'; stopBtn.className='tp-act';
    stopBtn.textContent='중단'; stopBtn.hidden=true; stopBtn.title='이 작업을 지금 중단합니다';
    const resumeBtn=tpNode('button');
    resumeBtn.type='button'; resumeBtn.id='tp-resume'; resumeBtn.className='tp-act';
    resumeBtn.textContent='재개'; resumeBtn.hidden=true; resumeBtn.title='멈춘 작업을 이어서 다시 배정합니다';
    $('#tp-thread .tp-threadbar').append(stopBtn,resumeBtn);
    stopBtn.addEventListener('click',()=>tpJobAction('stop'));
    resumeBtn.addEventListener('click',()=>tpJobAction('resume'));
    $('#tp-kind').addEventListener('change',tpFilter);
    $('#tp-more').addEventListener('click',()=>tpLoad(tp.view));
    $('#tp-timeline').addEventListener('scroll',tpMarkRead);
    document.addEventListener('visibilitychange',()=>{ tpMarkRead(); tpSyncVisibility(); });
    window.addEventListener('chef:view',()=>setTimeout(tpSyncVisibility));
    input.addEventListener('input',()=>{ tpSuggest(); tpPreview(); });
    input.addEventListener('click',tpSuggest);
    input.addEventListener('keydown',tpKey);
    input.addEventListener('blur',tpCloseMentions);
    $('#tp-send').addEventListener('click',tpSend);
    const fileInput=$('#tp-attach-input');
    $('#tp-attach-btn').addEventListener('click',()=>fileInput.click());
    fileInput.addEventListener('change',()=>{ tpAttach(fileInput.files); fileInput.value=''; });
    wireChefQuick();
  }
