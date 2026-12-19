  /* ---------- 빠른 전략 모듈 ---------- */
  const qp={
    ctrl:null, timer:null, tick:null, reqId:0, abortReason:'', ticket:'',
    open:false, dispatching:false, proposal:null, idemKey:null
  };
  let qpLocked=false;
  const QP_AGENTS={
    codex:{ name:'덱스', model:'gpt-6.3-astra' },
    claude:{ name:'로두', model:'claude-fable-5-2' },
    gemini:{ name:'나이', model:'gemini-4-neon' },
    grok:{ name:'록', model:'grok-4.7' }
  };

  function qpVal(v){
    const s=v==null ? '' : String(v).trim();
    return s ? esc(s) : '—';
  }
  function qpAgentText(agent){
    const info=QP_AGENTS[agent];
    return info ? info.name+' · '+info.model : (agent==null ? '' : String(agent).trim());
  }
  function openQuickCard(){
    const box=$('#tp-proposal .qp-card');
    if(!box) return null;
    qp.open=true;
    box.hidden=false;
    return box;
  }
  function closeQuickCard(returnFocus=false){
    const box=$('#tp-proposal .qp-card');
    if(box){
      box.hidden=true;
      box.replaceChildren();
    }
    qp.open=false;
    qp.proposal=null;
    qp.idemKey=null;
    qp.dispatching=false;
    if(returnFocus) $('#tp-input')?.focus({preventScroll:true});
  }
  function abortChefQuick(reason='user'){
    clearInterval(qp.tick); qp.tick=null;
    clearTimeout(qp.timer); qp.timer=null;
    if(reason==='user' && qp.ticket){
      // 화면을 닫으면 서버 티켓도 취소해 제안 슬롯과 실행을 함께 비운다.
      chefPost('/api/chef/quick-plan/'+encodeURIComponent(qp.ticket)+'/cancel',{}).catch(()=>{});
    }
    qp.ticket='';
    if(qp.ctrl){
      qp.abortReason=reason;
      qp.ctrl.abort();
    }
    if(reason==='user') closeQuickCard();
    if(reason==='session'){
      qp.reqId++;
      qp.ctrl=null;
      if(qpLocked){
        qpLocked=false;
        if(tp.view) tpLock(false);
      }
      closeQuickCard(false);
    }
  }
  function renderQuickError(box, code, message){
    if(!box) return;
    qp.open=true;
    qp.proposal=null;
    qp.idemKey=null;
    qp.dispatching=false;
    box.hidden=false;
    const text=(code ? esc(code)+' · ' : '')+esc(message);
    box.innerHTML=
      '<div class="qp-head"><b>⚡ 전략 제안 오류</b><button class="qp-x" type="button" aria-label="닫기">✕</button></div>'+
      '<div class="qp-scroll"><div class="qp-foot" data-error="true" role="alert">'+text+'</div></div>'+
      '<div class="qp-actions"><button class="qp-cancel" type="button">닫기</button></div>';
    const onClose=()=>closeQuickCard(true);
    $('.qp-x', box)?.addEventListener('click', onClose);
    $('.qp-cancel', box)?.addEventListener('click', onClose);
  }
  function wireChefQuick(){
    const tabs=$$('[data-tp-mode]');
    const box=$('#tp-proposal .qp-card');
    function switchMode(mode){
      state.chef.tpMode=mode;
      tabs.forEach(tab=>tab.setAttribute('aria-pressed',String(tab.dataset.tpMode===mode)));
      if(box) box.hidden=mode!=='quick' || !qp.open;
      $('#tp-attach-strip').hidden=mode==='quick';
      if(tp.view){ tpCloseMentions(); tpPreview(); tpLock(tp.busy); }
    }
    tabs.forEach(tab=>tab.addEventListener('click',()=>switchMode(tab.dataset.tpMode)));
    if(box){
      box.addEventListener('keydown',e=>{
        if(e.key!=='Escape' || e.isComposing || e.keyCode===229) return;
        e.preventDefault();
        e.stopPropagation();
        if(qp.ctrl) abortChefQuick('user');
        else if(qp.open && !qp.dispatching) closeQuickCard(true);
      });
    }
    switchMode(state.chef.tpMode || 'chat');
  }
  async function sendChefQuick(prompt){
    if(typeof window.__chefQuick!=='function') return toast('전략 제안 모듈 준비 중');
    return await window.__chefQuick(prompt);
  }
  window.__chefQuick=async function(text, opts){
    const trimmed=String(text ?? '').trim();
    if(!trimmed){ tpResult('내용을 입력해 주세요.', true); return; }
    if(Array.from(trimmed).length>4000){ tpResult('전략 요청은 4,000자까지 입력하세요.', true); return; }
    if(qp.dispatching) return;
    if(qp.ctrl) abortChefQuick('superseded');
    const reqId=++qp.reqId;
    const ctrl=new AbortController();
    qp.ctrl=ctrl;
    qp.abortReason='';
    qp.proposal=null;
    qp.idemKey=null;
    qp.dispatching=false;
    const lockedHere=!tp.busy;
    if(lockedHere){
      qpLocked=true;
      if(tp.view) tpLock(true);
    }
    const box=openQuickCard();
    if(box){
      box.innerHTML=
        '<div class="qp-head"><span class="qp-loading">전략 분석 중… <b class="qp-sec">0초</b></span>'+
        '<button class="qp-x" type="button" aria-label="취소">✕</button></div>'+
        '<div class="qp-actions"><button class="qp-abort" type="button">취소</button></div>';
      const onAbort=()=>abortChefQuick('user');
      $('.qp-abort', box)?.addEventListener('click', onAbort);
      $('.qp-x', box)?.addEventListener('click', onAbort);
    }
    const startedAt=Date.now();
    qp.ticket='';
    const tick=setInterval(()=>{
      if(reqId!==qp.reqId || !box) return;
      const secEl=$('.qp-sec', box);
      if(secEl) secEl.textContent=Math.floor((Date.now()-startedAt)/1000)+'초';
    }, 1000);
    qp.tick=tick;
    const timer=setTimeout(()=>{
      if(qp.ctrl===ctrl){
        qp.abortReason='timeout';
        ctrl.abort();
      }
    }, 192000);
    qp.timer=timer;
    const body={ text: trimmed, async: true };
    const picked=opts?.agent || state.chef.quickAgent;
    if(AGENT_KEYS.includes(picked)) body.agent=picked;
    let res=null;
    try{
      res=await chefRequest('/api/chef/quick-plan', { method:'POST', body, signal: ctrl.signal });
      // 비동기 티켓이면 3초마다 진행 상황을 물어 20~60초 뒤 제안을 받는다.
      // (동기 호출만 하는 서버는 proposal 을 바로 돌려준다 — 그때는 그대로 쓴다.)
      if(res && res.ok && res.ticket){
        qp.ticket=res.ticket;
        const deadline=Date.now()+180000;
        res={ok:false, code:'timeout', message:'전략 제안 시간이 초과되었습니다.'};
        while(Date.now()<deadline && !ctrl.signal.aborted && reqId===qp.reqId){
          await new Promise(done=>setTimeout(done, 3000));
          if(ctrl.signal.aborted || reqId!==qp.reqId) break;
          const state=await chefRequest('/api/chef/quick-plan/'+encodeURIComponent(qp.ticket),{signal:ctrl.signal});
          if(!state || !state.ok){ res=state || res; break; }
          if(state.state==='proposal'){
            res={ok:true, proposal:state.proposal, source:state.source, elapsed_s:state.elapsed_s, note:state.note};
            break;
          }
          if(state.state==='error'){
            res={ok:false, code:state.code || 'agent_failed', message:state.message || '전략 제안에 실패했습니다.'};
            break;
          }
          if(state.state==='canceled'){
            res={ok:false, code:'canceled', message:'취소된 전략 제안입니다.'};
            break;
          }
        }
        if(Date.now()>=deadline && qp.ticket){
          chefPost('/api/chef/quick-plan/'+encodeURIComponent(qp.ticket)+'/cancel',{}).catch(()=>{});
          qp.ticket='';
        }
      }
    }finally{
      clearInterval(tick);
      clearTimeout(timer);
      if(qp.tick===tick) qp.tick=null;
      if(qp.timer===timer) qp.timer=null;
      if(qp.ctrl===ctrl) qp.ctrl=null;
      if(reqId===qp.reqId && qpLocked){
        qpLocked=false;
        if(tp.view) tpLock(false);
      }
    }
    if(reqId!==qp.reqId) return;
    if(ctrl.signal.aborted){
      if(qp.abortReason==='timeout'){
        // 화면이 먼저 포기해도 서버 티켓과 실행을 함께 정리한다(비우기 전에 보낸다).
        if(qp.ticket) chefPost('/api/chef/quick-plan/'+encodeURIComponent(qp.ticket)+'/cancel',{}).catch(()=>{});
        qp.ticket='';
        renderQuickError(box, '', '응답이 없습니다');
        tpResult('응답이 없습니다', true);
      }else if(qp.abortReason==='user'){
        closeQuickCard(true);
        tpResult('전략 분석을 취소했습니다.');
      }else{
        closeQuickCard(false);
      }
      return;
    }
    qp.ticket='';
    if(!res || !res.ok || !res.proposal){
      const code=res?.code ? String(res.code) : '';
      const message=res?.message ? String(res.message) : '전략 제안에 실패했습니다.';
      renderQuickError(box, code, message);
      tpResult((code ? code+' · ' : '')+message, true);
      return;
    }
    const proposal=res.proposal;
    qp.proposal=proposal;
    if(!box) return;
    box.hidden=false;
    const srcText=res.source!=null && String(res.source).trim()
      ? String(res.source).trim().replace(/^agent:/, '')
      : (proposal.agent ? String(proposal.agent).trim() : '');
    const secText=res.elapsed_s!=null && String(res.elapsed_s).trim()!=='' ? String(res.elapsed_s)+'초' : '';
    const headMeta=[srcText, secText].filter(Boolean).join(' · ') || '—';
    const noteText=res.note!=null ? String(res.note).trim() : '';
    const degradedHtml=(noteText?'<div class="qp-degraded" role="status">'+esc(noteText)+'</div>':'')+
      (proposal.degraded===true
        ? '<div class="qp-degraded" role="status">모델 응답을 해석하지 못해 원문만 정리했습니다</div>'
        : '');
    const tasks=Array.isArray(proposal.tasks) ? proposal.tasks : [];
    const tasksHtml=tasks.length
      ? '<div class="qp-plabel">팀별 분배 <small>'+tasks.length+'개 파트</small></div>'+
        '<ul class="qp-rows qp-tasks">'+tasks.map((t, i)=>{
          const tid=t && t.task_id ? String(t.task_id) : 't'+(i+1);
          const teamKey=t && t.team ? String(t.team) : '';
          const teamName=QP_AGENTS[teamKey]?.name || teamKey || '미정';
          const titleText=t && t.title ? String(t.title).trim() : '';
          const scope=Array.isArray(t?.write_scope) ? t.write_scope.filter(x=>typeof x==='string' && x.trim()) : [];
          const scopeText='쓰기 '+scope.length+'곳'+(scope.length ? '('+scope.join(', ')+')' : '');
          const deps=Array.isArray(t?.depends_on) ? t.depends_on.filter(x=>typeof x==='string' && x.trim()) : [];
          const depText=deps.length ? '← '+deps.join(', ') : '';
          const detail=[teamName, titleText, scopeText, depText].filter(Boolean).join(' · ');
          return '<li><span>#'+esc(tid)+'</span><b>'+esc(detail)+'</b></li>';
        }).join('')+'</ul>'
      : '';
    box.innerHTML=
      '<div class="qp-head"><b>⚡ 전략 제안</b><small>'+esc(headMeta)+'</small>'+
      '<button class="qp-x" type="button" aria-label="닫기">✕</button></div>'+
      '<div class="qp-scroll">'+degradedHtml+
      '<p class="qp-method">'+qpVal(proposal.method)+'</p>'+
      '<ul class="qp-rows">'+
        '<li><span>이유</span><b>'+qpVal(proposal.reason)+'</b></li>'+
        '<li><span>대안</span><b>'+qpVal(proposal.alternative)+'</b></li>'+
        '<li><span>리스크</span><b>'+qpVal(proposal.risk)+'</b></li>'+
        '<li><span>비용</span><b>'+qpVal(proposal.cost)+'</b></li>'+
        '<li><span>시간</span><b>'+qpVal(proposal.time)+'</b></li>'+
        '<li><span>추천 AI</span><b>'+qpVal(qpAgentText(proposal.agent))+'</b></li>'+
        '<li><span>추천 스킬</span><b>'+qpVal(proposal.skill)+'</b></li>'+
      '</ul>'+tasksHtml+
      '<label class="qp-plabel" for="qp-prompt-input">완성 프롬프트 <small>고쳐서 보낼 수 있어요</small></label>'+
      '<textarea id="qp-prompt-input" class="qp-prompt" rows="4"></textarea></div>'+
      '<div class="qp-actions">'+
        '<button class="qp-go" type="button">🚀 바로 시키기</button>'+
        '<button class="qp-copy" type="button">📋 복사</button>'+
        '<button class="qp-cancel" type="button">닫기</button>'+
        '<div class="qp-foot" aria-live="polite"></div>'+
      '</div>';
    const ta=$('#qp-prompt-input', box);
    const goBtn=$('.qp-go', box);
    const copyBtn=$('.qp-copy', box);
    const cancelBtn=$('.qp-cancel', box);
    const xBtn=$('.qp-x', box);
    const foot=$('.qp-foot', box);
    ta.value=proposal.prompt==null ? '' : String(proposal.prompt);
    // 실제로 전송할 값이 같으면 응답 유실 뒤에도 같은 요청을 재시도한다.
    let previousPayload;
    function dispatchPayload(){
      const prompt=ta.value.trim();
      const agent=AGENT_KEYS.includes(proposal.agent) ? proposal.agent : 'codex';
      const phone_ai=state.chef.phoneAi || 'none';
      const tasks=Array.isArray(proposal.tasks) ? proposal.tasks : [];
      const signature=JSON.stringify([prompt,agent,phone_ai,tasks]);
      if(signature!==previousPayload){
        qp.idemKey='prop-'+tpUuid();
        previousPayload=signature;
      }
      const out={prompt,agent,phone_ai,idempotency_key:qp.idemKey};
      if(tasks.length) out.tasks=tasks;
      return out;
    }
    dispatchPayload();
    tpResult('빠른 전략 · 제안 도착');
    const closeIfIdle=()=>{ if(!qp.dispatching) closeQuickCard(true); };
    xBtn.addEventListener('click', closeIfIdle);
    cancelBtn.addEventListener('click', closeIfIdle);
    copyBtn.addEventListener('click', ()=>{
      copyText(ta.value, '프롬프트 복사');
      foot.dataset.error='false';
      foot.textContent='프롬프트를 복사했습니다.';
    });
    goBtn.addEventListener('click', async ()=>{
      if(qp.dispatching || reqId!==qp.reqId || qp.proposal!==proposal) return;
      const promptVal=ta.value.trim();
      if(!promptVal){
        foot.dataset.error='true';
        foot.textContent='프롬프트를 입력해 주세요.';
        return;
      }
      if(Array.from(promptVal).length>8000){
        foot.dataset.error='true';
        foot.textContent='프롬프트는 8,000자까지 입력하세요.';
        return;
      }
      qp.dispatching=true;
      goBtn.disabled=true;
      goBtn.textContent='전송 중…';
      ta.readOnly=true;
      cancelBtn.disabled=true;
      xBtn.disabled=true;
      foot.dataset.error='false';
      foot.textContent='';
      const payload=dispatchPayload();
      const title=Array.from(tpLine(proposal.method || promptVal)).slice(0, 60).join('');
      let dRes=null;
      try{
        dRes=await chefRequest('/api/chef/dispatch', {
          method:'POST',
          body:{...payload,title}
        });
      }catch(err){
        dRes={ ok:false, code:err?.code || 'network_error', message:err?.message || '출동 요청에 실패했습니다.' };
      }finally{
        if(reqId===qp.reqId) qp.dispatching=false;
        goBtn.disabled=false;
        goBtn.textContent='🚀 바로 시키기';
        ta.readOnly=false;
        cancelBtn.disabled=false;
        xBtn.disabled=false;
      }
      if(reqId!==qp.reqId) return;
      if(!dRes || !dRes.ok || !dRes.job_id){
        const dCode=dRes?.code ? String(dRes.code) : '';
        const dMsg=dRes?.message ? String(dRes.message) : '출동 요청에 실패했습니다.';
        foot.dataset.error='true';
        foot.innerHTML=(dCode ? esc(dCode)+' · ' : '')+esc(dMsg);
        tpResult((dCode ? dCode+' · ' : '')+dMsg, true);
        return;
      }
      closeQuickCard(false);
      const [jobsRes]=await Promise.all([
        chefGet('/api/chef/jobs'),
        chefGet('/api/chef/talk/threads')
      ]);
      if(reqId!==qp.reqId) return;
      if(jobsRes.ok && Array.isArray(jobsRes.jobs)) state.chef.jobs=jobsRes.jobs;
      if(!tp.view || !tpCurrent(tp.view)) renderTalkroom(state.chef.lastState);
      await openThread(dRes.job_id);
      if(reqId!==qp.reqId) return;
      const receipt=dRes.replayed ? '이미 접수된 작업' : '작업 접수 완료';
      let detail='';
      if(dRes.awaiting_phone || dRes.status==='phone_ai_wait'){
        detail='폰 AI 입장 후 승인하면 시작합니다';
      }else if(dRes.status==='approval_pending' || dRes.approval_pending){
        detail='승인 대기 중 — 승인하면 시작합니다';
      }else if(dRes.queued){
        detail=dRes.queue_position ? '대기열 '+dRes.queue_position+'번' : '대기열 등록';
      }
      const message=[receipt,dRes.job_id,detail].filter(Boolean).join(' · ');
      toast(message);
      tpResult(message);
    });
  };
