  /* ---------- 통합 톡방(S3) — 5탭 · office.talk.v1 · 쓰기 라우팅 · 승계 아카이브 ----------
     읽기: 소스별 독립 폴링(패널이 보일 때만). 쓰기: 전송 대기 큐 하나(localStorage)에 넣고 같은 멱등 키로 재시도. */
  const UT_TABS={all:'전체',crew:'4대장',muse:'말랑이',user:'내 지시',approval:'승인대기'};
  const UT_PLACES={board:'4대장 보드',mailbox:'말랑이 우체통',chef:'셰프',both:'보드+우체통'};
  const UT_SENT={board:'4대장 보드에 보냈습니다',mailbox:'말랑이 우체통 전송 대기에 넣었습니다',
    chef:'셰프에게 보냈습니다',both:'4대장 보드에 보내고 말랑이 우체통 전송 대기에 넣었습니다'};
  const UT_SOURCE={board:'보드',chef:'셰프',exec:'작업',mailbox:'우체통'};
  const UT_MENTIONS=[
    {tag:'말랑이',alias:['말랑','말랑이','뮤즈','muse']},
    {tag:'4대장',alias:['4대장','전체']},
    {tag:'셰프',alias:['셰프','chef']},
    {tag:'코덱스',alias:['코덱스','덱스','codex']},
    {tag:'클로드',alias:['클로드','로두','claude']},
    {tag:'제미나이',alias:['제미나이','나이','gemini']},
    {tag:'그록',alias:['그록','록','grok']}
  ];
  const UT_QUEUE_KEY='office.talk.v1.pending';
  const UT_PERMANENT=/^(auth|topic_closed|topic_not_found|bad_reply_to|forbidden_role|idempotency_conflict|bad_message|bad_target)$/;
  const UT_DELAYS=[5,15,45,120,300];
  const ut={tab:'all',topic:'',job:'',selfIds:new Set(['mungchi','pc']),reply:null,choice:null,composing:false,active:false,epoch:0,
    channels:new Map(),errors:new Map(),issue:'',queue:[],draining:false,retryAt:0,attempts:0,
    parts:{board:[],detail:[],mail:[],queued:[],sent:[]},jobsRaw:[],threads:[],rows:[],counts:{},
    signature:'',threadSig:'',archOpen:false,buttons:new Map()};
  state.chef.superseded={};
  tpLabels.superseded='승계 완료';

  function utIsSuperseded(jobId){ return !!(jobId && state.chef.superseded?.[jobId]); }
  function utSyncJobs(jobs){
    const list=Array.isArray(jobs)?jobs:[];
    if(list.length) ut.jobsRaw=list;
    const source=ut.jobsRaw.length ? ut.jobsRaw : list;
    state.chef.superseded=window.OfficeTalkArchive.supersededMap(source);
    if(ut.active) utRender();
  }
  function utJobChanged(jobId){
    const next=jobId || '';
    if(ut.job===next) return;
    ut.job=next;
    ut.parts.detail=[];
    if(ut.reply && (ut.reply.source==='chef' || ut.reply.source==='exec')) ut.reply=null;
    const detail=ut.channels.get('detail');
    if(detail){
      detail.abort();
      detail.due=0;
      if(ut.active) detail.poll(true);
    }
    if(ut.active) utRender(true);
  }
  function utSyncPane(){
    const panel=$('#chef-panel');
    if(!panel) return;
    panel.dataset.pane=$('#tp-thread')?.hidden ? 'unified' : 'thread';
  }
  function utVisible(){
    const app=$('#app'), panel=$('#chef-panel');
    if(document.hidden || state.chef.mode!=='chef' || !panel || panel.hidden) return false;
    if(app?.dataset.chefView && app.dataset.chefView!=='talk') return false;
    if(state.chef.view && state.chef.view!=='talk') return false;
    const rect=panel.getBoundingClientRect();
    return rect.width>0 && rect.height>0;
  }
  function utBackoff(n,res){
    const value=res?.headers.get('Retry-After');
    if(value){
      const ms=/^\d+$/.test(value)?Number(value)*1000:Date.parse(value)-Date.now();
      if(Number.isFinite(ms)) return Math.max(100,ms);
    }
    return UT_DELAYS[Math.min(n,4)]*(800+Math.random()*400);
  }
  // api() 는 HTTP 상태를 버리므로 영구 오류(4xx) 판정을 위해 직접 부른다. 인증 헤더는 같은 것을 쓴다.
  async function utRequest(path,body,signal){
    if(authBlocked) throw Object.assign(new Error('토큰이 필요합니다'),{permanent:false});
    const timeout=AbortSignal.timeout?.(15000);
    const reqSignal=signal && timeout && AbortSignal.any ? AbortSignal.any([signal,timeout]) : (signal || timeout);
    const res=await fetch(path,{cache:'no-store',signal:reqSignal,
      headers:{...(body?{'Content-Type':'application/json'}:{}),...authHeaders()},
      ...(body && {method:'POST',body:JSON.stringify(body)})});
    const data=await res.json().catch(()=>null);
    if(res.status===401){
      showTokenGate(CFG.local?undefined:'이 화면은 원격입니다. PC 사무실의 토큰(또는 ?t=토큰 주소)이 필요합니다.');
    }
    if(res.status===429 && data?.code==='too_many_auth_failures'){
      showTokenGate('토큰 오류가 반복되었습니다. 올바른 토큰을 넣으면 바로 풀립니다.');
    }
    if(!res.ok || !data || data.ok===false){
      const code=String(data?.error || data?.code || data?.reason || '');
      const reason=data?.message || data?.detail || code || 'HTTP '+res.status;
      throw Object.assign(new Error(String(reason)),{res,data,
        permanent:(res.status>=400 && res.status<500 && ![401,408,429].includes(res.status)) ||
          UT_PERMANENT.test(code)});
    }
    return data;
  }
  function utNormalize(source,items,context){
    const result=[];
    for(const raw of items){
      try{ result.push(window.OfficeTalk.normalize(source,raw,context)); }
      catch{ /* 깨진 행 하나만 버리고 소스 전체는 살린다 */ }
    }
    return result;
  }
  function utQueued(item){
    return window.OfficeTalk.normalize('mailbox',{...item,author:{id:'user',role:'user'},syncState:'queued_retry'});
  }

  /* ---------- 읽기 채널 ---------- */
  function utPreferApproval(a,b){
    const ta=Date.parse(a.createdAt) || 0, tb=Date.parse(b.createdAt) || 0;
    if(tb!==ta) return tb>ta ? b : a;
    if(b.seq!==a.seq) return b.seq>a.seq ? b : a;
    if(a.status==='pending' && b.status!=='pending') return b;
    if(b.status==='pending' && a.status!=='pending') return a;
    return b;
  }
  function utBuildDetail(talk,events,snap,job){
    const rows=[], talkIds=new Set();
    for(const m of talk?.messages || []){
      if(m?.event_id) talkIds.add(String(m.event_id));
      rows.push(m);
    }
    for(const e of events?.events || []){
      if(!e || (e.event_id && talkIds.has(String(e.event_id)))) continue;
      const evType=String(e.event_type || e.type || '');
      const isAp=e.kind==='approval' || evType.startsWith('approval.');
      const apId=e.approval_id || e.payload?.approval_id || '';
      const status=e.status || e.payload?.status || (evType.includes('.') ? evType.split('.').pop() : undefined);
      rows.push({...e,kind:isAp?'approval':(e.kind || 'status'),
        ...(apId && {approval_id:apId}),...(status && {status}),
        text:e.text || e.payload?.message || e.payload?.summary || evType || e.type});
    }
    const normalized=utNormalize('chef',rows,{jobId:job});
    const plain=[], byApproval=new Map();
    for(const row of normalized){
      if(row.approval_id){
        const prev=byApproval.get(row.approval_id);
        if(!prev || utPreferApproval(prev,row)===row) byApproval.set(row.approval_id,row);
      }else{
        plain.push(row);
      }
    }
    // /api/chef/state.approvals 의 최종 상태를 최우선으로 반영해 이미 처리된 승인이 pending 으로 남지 않게 한다.
    for(const a of snap?.approvals || []){
      if(!a || !a.approval_id) continue;
      const apId=String(a.approval_id);
      const authStatus=String(a.status || 'pending');
      const existing=byApproval.get(apId);
      if(existing){
        byApproval.set(apId,{...existing,kind:'approval',approval_id:apId,status:authStatus,
          text:existing.text || a.summary || a.title || '작업 승인 요청'});
      }else{
        const at=a.decided_at || a.at || a.created_at || a.requested_at ||
          snap.job?.updated_at || snap.job?.created_at || Date.now();
        const made=utNormalize('chef',[{...a,event_id:'approval-'+apId,approval_id:apId,
          kind:'approval',status:authStatus,author:a.decided_by || 'chef',
          text:a.summary || a.title || '작업 승인 요청',at}],{jobId:job});
        if(made[0]) byApproval.set(apId,made[0]);
      }
    }
    return [...plain,...byApproval.values()];
  }
  function utChannel(name,interval,read){
    const c={due:0,failures:0,seq:0,ctrl:null,loading:false,timer:null};
    ut.channels.set(name,c);
    c.abort=()=>{
      clearTimeout(c.timer);
      c.seq++;
      c.ctrl?.abort();
      c.ctrl=null;
      c.loading=false;
    };
    c.poll=async(force=false)=>{
      clearTimeout(c.timer);
      if(!ut.active) return;
      if(c.loading){
        if(!force) return;
        c.abort();
      }
      const wait=c.due-Date.now();
      if(!force && wait>0){ c.timer=setTimeout(()=>c.poll(false),wait); return; }
      const epoch=ut.epoch, seq=++c.seq;
      const ctrl=c.ctrl=new AbortController();
      c.loading=true;
      try{
        const apply=await read(ctrl.signal);
        if(epoch!==ut.epoch || seq!==c.seq || !ut.active) return;
        apply();
        ut.errors.delete(name); c.failures=0; c.due=Date.now()+interval;
      }catch(error){
        if(epoch!==ut.epoch || seq!==c.seq || ctrl.signal.aborted) return;
        ut.errors.set(name,error.message);
        c.due=Date.now()+utBackoff(c.failures++,error.res);
      }finally{
        if(seq===c.seq){
          c.loading=false;
          c.ctrl=null;
          if(ut.active){ utRender(); c.timer=setTimeout(()=>c.poll(false),Math.max(0,c.due-Date.now())); }
        }
      }
    };
  }
  utChannel('jobs',20000,async(signal)=>{
    const data=await utRequest('/api/chef/jobs?limit=50',null,signal);
    return ()=>{ ut.jobsRaw=data.jobs || []; };
  });
  utChannel('threads',15000,async(signal)=>{
    const data=await utRequest('/api/chef/talk/threads?limit=50',null,signal);
    return ()=>{ ut.threads=data.threads || []; };
  });
  utChannel('detail',10000,async(signal)=>{
    const job=state.chef.jobId || '';
    if(!job) return ()=>{ if(!(state.chef.jobId || '')){ ut.job=''; ut.parts.detail=[]; } };
    const query='job_id='+encodeURIComponent(job);
    const [talk,events,snap]=await Promise.all([utRequest('/api/chef/talk?'+query+'&limit=200',null,signal),
      utRequest('/api/chef/events?'+query,null,signal),utRequest('/api/chef/state?'+query,null,signal)]);
    return ()=>{
      if((state.chef.jobId || '')!==job) return;
      if(snap?.job?.job_id===job){
        const idx=ut.jobsRaw.findIndex(j=>j.job_id===job);
        if(idx>=0) ut.jobsRaw[idx]={...ut.jobsRaw[idx],...snap.job};
      }
      ut.job=job;
      ut.parts.detail=utBuildDetail(talk,events,snap,job);
    };
  });
  utChannel('board',15000,async(signal)=>{
    const requestedTopic=ut.topic;
    const list=await utRequest('/api/board?status=open',null,signal);
    const topics=(list.topics || []).filter(t=>t.status!=='closed');
    // 고른 안건이 없으면 가장 최근에 움직인 열린 안건을 본다.
    const pick=topics.some(t=>t.id===requestedTopic) ? requestedTopic :
      topics.slice().sort((a,b)=>String(b.updated_at || '').localeCompare(String(a.updated_at || '')))[0]?.id || '';
    const board=pick ? await utRequest('/api/board/'+encodeURIComponent(pick),null,signal) : {};
    return ()=>{
      if(ut.topic!==requestedTopic) return;
      ut.topic=pick;
      const select=$('#ut-topic');
      select.replaceChildren();
      if(!topics.length) select.add(new Option('열린 안건 없음',''));
      for(const t of topics) select.add(new Option(clip(tpLine(t.title) || t.id,40),t.id));
      select.value=pick;
      ut.parts.board=utNormalize('board',(board.topic?.messages || []).map(m=>
        ut.selfIds.has(m.author?.id) ? {...m,role:'user'} : m),{topicId:pick});
    };
  });
  utChannel('mail',20000,async(signal)=>{
    const data=await utRequest('/api/talk/mailbox',null,signal);
    return ()=>{ ut.parts.mail=utNormalize('mailbox',data.rows || []); };
  });
  utChannel('outbox',15000,async(signal)=>{
    const data=await utRequest('/api/talk/outbox',null,signal);
    return ()=>{ ut.parts.queued=(data.items || []).map(utQueued); };
  });

  /* ---------- 왼쪽: 작업 스레드 목록(승계 완료는 접는다) ---------- */
  function utUnread(thread){
    const unread=Number(thread.unread);
    return unread>0 && (!thread.last_event_id || tpNewer(thread.last_event_id,tpLastRead(thread.job_id))) ? unread : 0;
  }
  function utCard(thread){
    const card=tpCard(thread);
    if(thread.job_id===state.chef.threadId) card.setAttribute('aria-current','true');
    card.addEventListener('click',()=>setTimeout(utRenderThreads));
    return card;
  }
  function utRenderThreads(){
    const map=state.chef.superseded || {};
    const live=ut.threads.filter(t=>!map[t.job_id]), arch=ut.threads.filter(t=>map[t.job_id]);
    const sig=JSON.stringify([ut.threads.map(t=>[t,tpJob(t.job_id)?.title,tpJob(t.job_id)?.status,
      map[t.job_id],utUnread(t)]),state.chef.threadId]);
    if(sig!==ut.threadSig){
      ut.threadSig=sig;
      const nodes=live.map(utCard);
      if(!ut.threads.length){
        if($('#tp-empty').hidden && state.chef.health?.enabled){
          $('#tp-empty').textContent='아직 작업이 없습니다. 아래 ⚡ 빠른 전략으로 시작해 보세요.';
          $('#tp-empty').hidden=false;
        }
      }else{
        $('#tp-empty').hidden=true;
        if(!live.length) nodes.push(tpNode('p','tp-notice','살아 있는 작업 스레드가 없습니다.'));
      }
      if(arch.length){
        const fold=tpNode('details','tp-arch');
        fold.open=ut.archOpen;
        fold.addEventListener('toggle',()=>{ ut.archOpen=fold.open; });
        fold.append(tpNode('summary','','승계 완료 '+arch.length+'건 · 후속 회차가 마감 · 펼쳐 보기'));
        for(const thread of arch){
          const card=utCard(thread), chip=$('.tp-chip',card);
          chip.textContent='승계 완료'; chip.dataset.status='superseded';
          $('.tp-unread',card)?.remove();
          card.append(tpNode('span','tp-arch-note','후속 회차 '+map[thread.job_id]+' 가 완료로 마감했습니다.'));
          fold.append(card);
        }
        nodes.push(fold);
      }
      $('#ut-threads').replaceChildren(...nodes);
    }
    const unread=live.reduce((sum,t)=>sum+utUnread(t),0);
    $('#ut-live').textContent='작업 스레드 '+live.length+'개';
    $('#ut-unread').textContent='안읽음 '+unread;
    $('#ut-unread').hidden=!unread;
    if(!state.chef.threadId && state.chef.health?.enabled && ut.threads.length) $('#tp-status').textContent=live.length+'개';
    return live.length;
  }
  // chef-talkroom.js 의 스레드 조회 결과도 같은 목록으로 그린다. 반환값 = 살아 있는 스레드 수.
  function utSetThreads(threads){
    ut.threads=threads;
    return utRenderThreads();
  }

  /* ---------- 오른쪽: 피드 ---------- */
  function utBubble(row){
    const mine=row.author.role==='user';
    const node=tpNode('article','ut-bubble'+(mine?' ut-own':''));
    node.dataset.id=row.id; node.dataset.source=row.source;
    const meta=tpNode('div','ut-meta'), author=tpNode('b','',row.author.name);
    author.style.color='var('+row.author.colorToken+', var(--chef-paper))';
    meta.append(author,tpNode('span','ut-src',UT_SOURCE[row.source]));
    if(!row.trusted) meta.append(tpNode('span','ut-ext','외부 · 미검증'));
    const date=new Date(row.createdAt), time=tpNode('time','',
      date.toLocaleTimeString('ko-KR',{hour12:false,hour:'2-digit',minute:'2-digit',timeZone:'Asia/Seoul'}));
    time.dateTime=row.createdAt; time.title=date.toLocaleString('ko-KR',{timeZone:'Asia/Seoul'});
    meta.append(time);
    node.append(meta);
    const job=state.chef.jobId || '';
    if(row.status==='superseded'){
      node.classList.add('ut-arch');
      node.append(tpNode('strong','ut-flag','승계 완료'));
    }else if(row.kind==='approval' && row.status==='pending'){
      node.classList.add('ut-pending');
      node.append(tpNode('strong','ut-flag',
        row.threadKey==='chef:'+job || row.id==='exec:'+job ? '현재 작업 · 승인 대기' : '승인 대기'));
    }else if((row.source==='exec' || row.kind==='approval') && row.status) node.append(tpChip(row.status));
    if(row.replyTo) node.append(tpNode('small','ut-quote','답장 · '+
      (clip(tpLine(ut.rows.find(x=>x.id===row.replyTo)?.text),40) || '이전 대화')));
    node.append(tpNode('div','ut-body',row.text || (row.media.length?'첨부 파일':UT_SOURCE[row.source])));
    const foot=tpNode('div','ut-foot');
    if(row.supersededBy) foot.append(tpNode('span','','후속 회차 '+row.supersededBy+' 가 완료로 마감했습니다.'));
    if(row.clockSkew) foot.append(tpNode('span','ut-warn','시각 불일치'));
    const sync={queued_retry:'전송 대기',sending:'보내는 중',failed:'전송 실패'}[row.syncState];
    if(sync) foot.append(tpNode('span','ut-warn',sync));
    const queued=ut.queue.find(q=>(row.clientMessageId && q.id===row.clientMessageId) ||
      (q.origin_uid && q.origin_uid===row.id));
    const queuedSending=!!(queued && ut.draining && ut.sending===queued.id);
    if(row.syncState==='synced'){
      // 보드+우체통 전송 중 보드만 성공하고 우체통이 큐에 남은 경우, 큐 기준으로 상태와 재시도 버튼을 노출한다.
      if(queued){
        foot.append(tpNode('span','ut-warn',
          queuedSending?'우체통 보내는 중':queued.tries?'우체통 전송 실패':'우체통 전송 대기'));
        if(!queuedSending){
          const retry=tpNode('button','','다시 보내기');
          retry.type='button';
          retry.addEventListener('click',()=>{ ut.retryAt=0; ut.attempts=0; utDrain(); });
          foot.append(retry);
        }
      }
      const button=tpNode('button','','답장');
      button.type='button';
      button.addEventListener('click',()=>{
        ut.reply=row; ut.choice=null; utToggleChoices(false); utUpdateTarget(); $('#ut-input').focus();
      });
      foot.append(button);
    }else if(!queuedSending && queued){
      const button=tpNode('button','','다시 보내기');
      button.type='button';
      button.addEventListener('click',()=>{ ut.retryAt=0; ut.attempts=0; utDrain(); });
      foot.append(button);
    }
    node.append(foot);
    return node;
  }
  function utNotice(){
    const lines=[];
    if(ut.errors.has('mail') || ut.errors.has('outbox')) lines.push('말랑이 우체통 연결 지연 · 자동으로 다시 시도합니다');
    if(ut.errors.has('board')) lines.push('4대장 보드 연결 지연 · 자동으로 다시 시도합니다');
    if(['jobs','threads','detail'].some(key=>ut.errors.has(key))) lines.push('셰프 대화 연결 지연 · 자동으로 다시 시도합니다');
    if(ut.issue) lines.push(ut.issue);
    const bar=$('#ut-notice');
    bar.textContent=lines.join('\n');
    bar.hidden=!lines.length;
  }
  function utRender(force=false){
    const schema=window.OfficeTalk, archive=window.OfficeTalkArchive;
    const jobsRaw=ut.jobsRaw.length ? ut.jobsRaw : state.chef.jobs || [];
    const map=state.chef.superseded=archive.supersededMap(jobsRaw);
    const job=state.chef.jobId || '';
    const jobs=utNormalize('exec',jobsRaw.map(j=>({...j,author:'chef',
      kind:j.status==='approval_pending'?'approval':'status',
      status:j.status==='approval_pending'?'pending':j.status})));
    const detail=[], byApproval=new Map(), seenApprovals=new Set();
    for(const row of ut.parts.detail){
      if(row.approval_id){
        seenApprovals.add(row.approval_id);
        const prev=byApproval.get(row.approval_id);
        if(!prev || utPreferApproval(prev,row)===row) byApproval.set(row.approval_id,row);
      }else{
        detail.push(row);
      }
    }
    detail.push(...byApproval.values());
    // 현재 작업의 승인은 상세 행 하나만 남긴다(작업 요약 행과 이중 집계 금지).
    const exec=jobs.filter(r=>!(r.approval_id && seenApprovals.has(r.approval_id)) &&
      !(r.sourceId===job && r.kind==='approval' && detail.some(x=>schema.inTab(x,'approval'))));
    const pending=ut.queue.map(q=>schema.normalize(q.route==='both'?'board':q.route,
      {sourceId:q.origin_uid?.slice(6) || 'local-'+q.id,clientMessageId:q.id,author:{id:'user',role:'user'},
        text:q.text,createdAt:q.at,replyTo:q.reply,
        syncState:ut.draining && ut.sending===q.id ? 'sending' : q.tries ? 'failed' : 'queued_retry'}));
    const sent=ut.parts.sent.filter(r=>r.threadKey==='board:'+ut.topic || r.threadKey==='chef:'+job);
    // 승계 완료 회차(exec.sourceId / chef.threadKey)는 탭 개수·배지·피드에서 제외한다(왼쪽 접힘 목록은 유지).
    ut.rows=archive.demote(schema.merge([...ut.parts.board,...exec,...detail,...ut.parts.mail,
      ...ut.parts.queued,...sent,...pending]),map);
    const liveRows=ut.rows.filter(r=>!archive.isSupersededRow(r,map));
    for(const [key,button] of ut.buttons){
      ut.counts[key]=liveRows.filter(r=>schema.inTab(r,key)).length;
      button.setAttribute('aria-selected',String(key===ut.tab));
      button.tabIndex=key===ut.tab?0:-1;
      $('.ut-count',button).textContent=ut.counts[key];
    }
    const badge=$('#ut-pending');
    badge.textContent='승인대기 '+ut.counts.approval;
    badge.dataset.count=ut.counts.approval;
    const filtered=liveRows.filter(r=>schema.inTab(r,ut.tab));
    const queueSig=ut.queue.map(q=>[q.id,q.tries || 0,q.origin_uid || '',ut.draining && ut.sending===q.id]);
    const next=ut.tab+JSON.stringify(filtered)+JSON.stringify(queueSig);
    if(force || next!==ut.signature){
      ut.signature=next;
      const feed=$('#ut-feed');
      const tail=force || feed.scrollHeight-feed.clientHeight-feed.scrollTop<60;
      // shortcut: 최근 200행만 그린다(가상 스크롤 없음), 더 긴 기록 탐색이 필요해지면 창 이동을 붙인다.
      const nodes=filtered.slice(-200).map(utBubble);
      if(filtered.length>200) nodes.unshift(tpNode('p','tp-notice','최근 200건만 표시합니다 · 이전 '+(filtered.length-200)+'건'));
      if(!filtered.length) nodes.push(tpNode('p','tp-notice',ut.tab==='approval'?'대기 중인 승인이 없습니다.':
        ut.tab==='muse'?'말랑이와 나눈 대화가 아직 없습니다.':ut.tab==='user'?'내가 보낸 지시가 아직 없습니다.':
        '표시할 대화가 없습니다. 아래에서 첫 메시지를 보내 보세요.'));
      feed.replaceChildren(...nodes);
      if(tail) feed.scrollTop=feed.scrollHeight;
    }
    utRenderThreads();
    utUpdateTarget();
    utNotice();
    if(typeof renderPitwall==='function' && state.chef.mode==='chef') renderPitwall();
  }

  /* ---------- 작성기 · 라우팅 ---------- */
  function utDestination(){
    const route=window.OfficeTalk.route($('#ut-input').value,ut.reply,ut.choice);
    const key=ut.reply?.threadKey;
    const id=key ? key.slice(key.indexOf(':')+1) : route==='chef' ? state.chef.jobId || '' : ut.topic;
    if(!route || (route!=='mailbox' && !id)) return null;
    return {route,id};
  }
  function utToggleChoices(show){
    $('#ut-choices').hidden=!show;
    $('#ut-target').setAttribute('aria-expanded',String(show));
    for(const button of $('#ut-choices').children){
      const key=button.dataset.place;
      button.disabled=key==='chef' ? !state.chef.jobId : key!=='mailbox' && !ut.topic;
      button.title=button.disabled ? (key==='chef'?'선택된 작업이 없습니다':'열린 보드 안건이 없습니다') : '';
    }
  }
  function utUpdateTarget(){
    const dest=utDestination(), text=$('#ut-input').value.trim();
    $('#ut-target').textContent='받는 곳: '+(dest?UT_PLACES[dest.route]:'대상 선택')+
      (ut.reply?' · '+ut.reply.author.name+'에게 답장':' ▾');
    $('#ut-cancel').hidden=!ut.reply;
    $('#ut-send').disabled=!text;
  }
  function utSuggest(){
    const input=$('#ut-input'), menu=$('#ut-mentions');
    menu.replaceChildren();
    const match=input.value.slice(0,input.selectionStart).match(/(?:^|[^\p{L}\p{N}_.])@([\p{L}\p{N}_-]*)$/u);
    if(!match || input.selectionStart!==input.selectionEnd) return;
    const start=input.selectionStart-match[1].length-1;
    const query=match[1].toLowerCase();
    for(const item of UT_MENTIONS.filter(m=>!query || m.alias.some(a=>a.startsWith(query)))){
      const button=tpNode('button','','@'+item.tag);
      button.type='button'; button.setAttribute('role','option');
      button.addEventListener('pointerdown',event=>event.preventDefault());
      button.addEventListener('click',()=>{
        input.setRangeText('@'+item.tag+' ',start,input.selectionStart,'end');
        menu.replaceChildren(); utUpdateTarget(); input.focus();
      });
      menu.append(button);
    }
  }
  function utSaveQueue(){
    try{ localStorage.setItem(UT_QUEUE_KEY,JSON.stringify(ut.queue)); }
    catch{ ut.issue='기기 저장소에 전송 대기를 저장하지 못했습니다 · 이 화면을 닫으면 대기 중인 글이 사라집니다.'; }
  }
  function utLoadQueue(){
    try{
      const saved=JSON.parse(localStorage.getItem(UT_QUEUE_KEY) || '[]');
      ut.queue=(Array.isArray(saved)?saved:[]).filter(q=>q && typeof q.id==='string' &&
        typeof q.text==='string' && Object.hasOwn(UT_PLACES,q.route));
    }catch{ ut.queue=[]; }
  }
  async function utDeliver(q){
    if(q.route==='chef'){
      const result=await utRequest('/api/chef/talk',{job_id:q.to,text:q.text,idempotency_key:q.id});
      return result.event_id || result.message?.event_id || '';
    }
    if(q.route!=='mailbox' && !q.origin_uid){
      const result=await utRequest('/api/board/'+encodeURIComponent(q.to)+'/messages',
        {text:q.text,clientMessageId:q.id,...(q.reply?.startsWith('board:') && {reply_to:q.reply.slice(6)})});
      const id=result.message?.id;
      if(q.route==='board') return id;
      if(!id) throw new Error('보드 원본 확인 대기');
      q.origin_uid='board:'+id; // 재시도 때 보드에 다시 쓰지 않는다
      utSaveQueue();
    }
    const data=await utRequest('/api/talk/outbox',{target:'mailbox',text:q.text,idempotency_key:q.id,
      ...(q.reply && {reply_to:q.reply}),...(q.origin_uid && {origin_uid:q.origin_uid})});
    if(data.item) ut.parts.queued.push(utQueued(data.item));
    return q.origin_uid?.slice(6);
  }
  async function utDrain(){
    if(!ut.active || ut.draining) return;
    clearTimeout(ut.retryTimer);
    if(Date.now()<ut.retryAt){ ut.retryTimer=setTimeout(utDrain,ut.retryAt-Date.now()); return; }
    ut.draining=true;
    try{
      while(ut.active && ut.queue.length){
        const q=ut.queue[0];
        ut.sending=q.id;
        utRender();
        try{
          const id=await utDeliver(q);
          if(id){
            const source=q.route==='chef'?'chef':'board';
            ut.parts.sent.push(window.OfficeTalk.normalize(source,{sourceId:id,threadKey:source+':'+q.to,
              createdAt:q.at,author:{id:'user',role:'user'},text:q.text,clientMessageId:q.id,replyTo:q.reply}));
            ut.parts.sent=ut.parts.sent.slice(-40);
          }
          ut.queue=ut.queue.filter(item=>item.id!==q.id);
          utSaveQueue();
          ut.attempts=ut.retryAt=0; ut.issue='';
          toast(UT_SENT[q.route]);
          const targets=q.route==='chef'?['detail']:q.route==='board'?['board']:
            q.route==='mailbox'?['outbox']:['board','outbox'];
          for(const key of targets){
            const c=ut.channels.get(key);
            if(c){ c.due=0; c.poll(); }
          }
          utRefresh(false);
        }catch(error){
          if(error.permanent){
            // 닫힌 안건·권한 없음 같은 영구 오류는 재시도해도 같으므로 큐에서 빼고 글은 입력창에 돌려준다.
            ut.queue=ut.queue.filter(item=>item.id!==q.id);
            utSaveQueue();
            ut.issue='전송 실패 · '+UT_PLACES[q.route]+' · '+error.message+' · 대기열에서 뺐습니다.';
            toast(ut.issue);
            const input=$('#ut-input');
            if(!input.value) input.value=q.text;
            continue;
          }
          q.tries=(q.tries || 0)+1; // 같은 q.id(멱등 키)로 다시 보낸다
          utSaveQueue();
          ut.retryAt=Date.now()+utBackoff(ut.attempts++,error.res);
          ut.issue='전송 대기 '+ut.queue.length+'건 · 연결되면 자동으로 다시 보냅니다 · “다시 보내기”로 바로 재시도';
          ut.retryTimer=setTimeout(utDrain,ut.retryAt-Date.now());
          break;
        }
      }
    }finally{
      ut.draining=false; ut.sending='';
      utRender();
    }
  }
  function utSubmit(){
    const input=$('#ut-input'), text=input.value.trim();
    if(ut.composing || !text) return;
    const dest=utDestination();
    if(!dest){
      const route=window.OfficeTalk.route(text,ut.reply,ut.choice);
      ut.issue=!route ? '전송 보류 · 알 수 없는 @ 대상입니다. 받는 곳을 골라 주세요.' :
        route==='chef' ? '전송 보류 · 선택된 작업이 없어 셰프에게 보낼 수 없습니다. 왼쪽에서 작업을 고르거나 새 작업을 만드세요.' :
        '전송 보류 · 열린 보드 안건이 없습니다. 말랑이 우체통을 고르거나 보드 안건을 먼저 여세요.';
      utToggleChoices(true); utNotice();
      return;
    }
    if(dest.route==='chef' && Array.from(text).length>3800){
      ut.issue='셰프 지시는 3,800자까지 입력하세요.'; utNotice();
      return;
    }
    // 멱등 키는 전송 전에 한 번만 만든다 — 재시도해도 보드·우체통·셰프에 1건만 남는다.
    ut.queue.push({id:tpUuid(),route:dest.route,to:dest.id,at:Date.now(),text,reply:ut.reply?.id});
    ut.issue='';
    utSaveQueue();
    input.value='';
    ut.choice=ut.reply=null;
    $('#ut-mentions').replaceChildren();
    utToggleChoices(false);
    utRender(true);
    utDrain();
  }

  /* ---------- 켜고 끄기 ---------- */
  function utRefresh(drain=true){
    if(!ut.active) return;
    for(const c of ut.channels.values()){
      if(!c.failures) c.due=0;
      c.poll();
    }
    if(drain) utDrain();
  }
  function utStop(){
    ut.active=false; ut.epoch++;
    clearTimeout(ut.retryTimer);
    for(const c of ut.channels.values()) c.abort();
  }
  function utCheck(){
    if(ut.active===utVisible()) return;
    if(ut.active) return utStop();
    ut.active=true;
    const currentJob=state.chef.jobId || '';
    if(ut.job!==currentJob){
      ut.job=currentJob;
      ut.parts.detail=[];
    }
    utRender(true);
    utRefresh();
  }
  function utSetTab(key){
    ut.tab=key;
    utRender(true);
  }
  (function utWire(){
    const keys=Object.keys(UT_TABS);
    for(const key of keys){
      const button=tpNode('button','',UT_TABS[key]+' ');
      button.type='button'; button.id='ut-tab-'+key;
      button.setAttribute('role','tab'); button.setAttribute('aria-controls','ut-feed');
      button.append(tpNode('span','ut-count'+(key==='approval'?' ut-badge':''),'0'));
      button.addEventListener('click',()=>utSetTab(key));
      button.addEventListener('keydown',event=>{
        if(!['ArrowLeft','ArrowRight'].includes(event.key)) return;
        event.preventDefault();
        utSetTab(keys[(keys.indexOf(key)+(event.key==='ArrowLeft'?keys.length-1:1))%keys.length]);
        ut.buttons.get(ut.tab).focus();
      });
      ut.buttons.set(key,button);
      $('#ut-tabs').append(button);
    }
    for(const [key,name] of Object.entries(UT_PLACES)){
      const button=tpNode('button','',name);
      button.type='button'; button.dataset.place=key;
      button.addEventListener('click',()=>{
        ut.choice=key; ut.issue=''; utToggleChoices(false); utUpdateTarget(); utNotice(); $('#ut-input').focus();
      });
      $('#ut-choices').append(button);
    }
    const input=$('#ut-input'), panel=$('#chef-panel');
    $('#ut-target').addEventListener('click',()=>{ if(!ut.reply) utToggleChoices($('#ut-choices').hidden); });
    $('#ut-cancel').addEventListener('click',()=>{ ut.reply=null; utUpdateTarget(); });
    $('#ut-topic').addEventListener('change',event=>{
      ut.topic=event.target.value; ut.parts.board=[];
      utStop(); utCheck();
    });
    input.addEventListener('compositionstart',()=>{ ut.composing=true; });
    input.addEventListener('compositionend',()=>{ ut.composing=false; });
    input.addEventListener('keydown',event=>{
      // 한글 조합 중 Enter 는 글자 확정이다 — 전송하지 않는다.
      if(ut.composing || event.isComposing || event.keyCode===229) return;
      const first=$('#ut-mentions').firstElementChild;
      if(event.key==='Tab' && first){ event.preventDefault(); first.click(); }
      else if(event.key==='Escape') $('#ut-mentions').replaceChildren();
      else if(event.key==='Enter' && !event.shiftKey){ event.preventDefault(); utSubmit(); }
    });
    input.addEventListener('input',()=>{
      if(!input.value){ ut.choice=null; utToggleChoices(false); }
      utSuggest(); utUpdateTarget();
    });
    input.addEventListener('click',utSuggest);
    input.addEventListener('blur',()=>$('#ut-mentions').replaceChildren());
    $('#ut-send').addEventListener('click',utSubmit);
    // 새 작업 지시·첨부·⚡ 빠른 전략은 기존 작성기(#tp-composer)가 그대로 맡는다.
    $('#ut-newjob').addEventListener('click',()=>{ panel.dataset.compose='job'; $('#tp-input').focus(); });
    $('#ut-unified').addEventListener('click',()=>{
      if(state.chef.threadId) $('#tp-back').click();
      panel.dataset.compose='unified';
      input.focus();
    });
    $('#tp-back').addEventListener('click',()=>setTimeout(()=>{ utSyncPane(); utRenderThreads(); }));
    utLoadQueue();
    utSyncPane();
    new ResizeObserver(utCheck).observe(panel);
    document.addEventListener('visibilitychange',utCheck);
    window.addEventListener('chef:view',()=>setTimeout(utCheck));
    window.addEventListener('online',()=>utRefresh());
    utUpdateTarget();
  })();
