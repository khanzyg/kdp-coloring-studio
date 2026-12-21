  // Share the phone view without changing the current office theme or its settings.
  (function connectOrcaMap(){
    const dialog = $('#orca-map'), feed = $('#orca-feed');
    let timer, clock, request, snapshot, approvals;
    const companies = new Map([['codex','코덱스'],['claude','클로드'],['gemini','제미나이'],['grok','그록']]);
    const finalStates = new Map([['completed','완료'],['failed','실패'],['cancelled','취소']]);
    const leaseStates = new Map([['active','사용 중'],['released','해제 확인'],['unknown','미확인']]);

    function paintRecords(fresh){
      const unknown = '미확인';
      const state = {
        installed: unknown, sessions: unknown, commander: unknown, lease: unknown,
        'latest-company': unknown, 'latest-state': unknown, 'latest-result': unknown, 'latest-release': unknown
      };
      if(fresh){
        const agents = snapshot.agents;
        const knownAgents = Array.isArray(agents) && agents.length === companies.size &&
          [...companies.keys()].every(id => agents.filter(row => row?.id === id).length === 1);
        if(knownAgents && agents.every(row => typeof row.installed === 'boolean')){
          state.installed = agents.filter(row => row.installed).length + '/4사 확인';
        }
        if(knownAgents && agents.every(row => Array.isArray(row.sessions) &&
            row.sessions.every(status => typeof status === 'string' && status.trim()))){
          state.sessions = [...companies].map(([id,name]) =>
            name + ' ' + agents.find(row => row.id === id).sessions.length + '개').join(' · ');
        }
        const coord = snapshot.coordination;
        const validCommander = ['말랑이','뭉치'].includes(coord?.commander) &&
          ['말랑이','뭉치'].includes(coord?.watcher) && coord.commander !== coord.watcher;
        if(coord?.status === 'active' && validCommander) state.commander = coord.commander;
        else if(coord?.status === 'absent' && validCommander) state.commander = '부재';
        else if(coord?.status === 'unassigned' && coord.commander === null && coord.watcher === null) state.commander = '미지정';
        const leases = coord?.leases;
        const validLeases = Array.isArray(leases) && leases.every(row => row &&
          ['orca','office'].includes(row.engine) && leaseStates.has(row.state) &&
          typeof row.task_id === 'string' && !!row.task_id && typeof row.execution_id === 'string' && !!row.execution_id);
        if(validLeases && !leases.some(row => row.state === 'unknown')){
          state.lease = leases.some(row => row.state === 'active') ? '사용 중' : '활성 실행권 없음';
        }
        const latest = snapshot.executions[0];
        if(snapshot.executions.length === 0) state['latest-company'] = '기록 없음';
        if(latest && companies.has(latest.agent) && typeof latest.task_id === 'string' &&
            latest.task_id && typeof latest.dispatch_id === 'string' && latest.dispatch_id){
          state['latest-company'] = companies.get(latest.agent);
          const terminal = finalStates.get(latest.state);
          if(terminal) state['latest-state'] = terminal;
          else if(latest.state === 'running' || latest.state === 'stopping') state['latest-state'] = '진행 중';
          if(latest.result === 'ORCA_READ_OK'){
            state['latest-result'] = 'ORCA_READ_OK';
          }else if(terminal && latest.result === null){
            state['latest-result'] = '공개된 응답 없음';
          }
          if(validLeases && typeof latest.run_id === 'string' && latest.run_id){
            const matching = leases.filter(row => row.engine === 'orca' && row.task_id === latest.task_id &&
              row.execution_id === latest.run_id);
            if(matching.length === 1){
              state['latest-release'] = matching[0].state === 'released' &&
                !['released','closed','stopped'].includes(latest.terminal_state)
                ? unknown : leaseStates.get(matching[0].state);
            }
          }
        }
      }
      Object.entries(state).forEach(([id,value]) => {
        const field = $('#orca-' + id);
        if(field.textContent !== value) field.textContent = value;
      });
    }

    const decision = window.makeOrcaDecision({
      send: (id,choice,idem,key) => fetch("/api/approvals/" + encodeURIComponent(id) + "/decide", {
        method:"POST", headers:{...authHeaders(),"Content-Type":"application/json","X-Office-Approval-Key":key},
        body:JSON.stringify({channel:"phone",decision:choice,idempotency_key:idem})
      }),
      read: () => api("/api/approvals",{cache:"no-store"}),
      update: (next,id) => {if(next) approvals=next; else if(approvals) approvals={...approvals,items:approvals.items.filter(row=>row.id!==id)};},
      repaint: paint
    });
    let decisionRenderKey = "";
    function paintDecision(fresh) {
      const panel = $('#orcaDecisionPanel');
      const rows = fresh ? approvals.items.filter(decision.pending) : [];
      const key = JSON.stringify([fresh,rows,decision.status(),snapshot?.executions]);
      if(key === decisionRenderKey) return;
      decisionRenderKey = key;
      panel.replaceChildren();
      const heading = document.createElement("h3");
      heading.textContent = fresh ? "승인 대기 " + rows.length + "건" : "승인 대기 미확인";
      const status = document.createElement("p"); status.setAttribute("role","status"); status.textContent = decision.status();
      panel.append(heading,status);
      for(const row of rows){
        const card = document.createElement("article");
        const title = document.createElement("strong"); title.textContent = row.summary || row.id;
        const info = document.createElement("p"); info.textContent = row.id + " · " + (row.expires_at || "");
        const scope=document.createElement("p"); scope.textContent="신청자 "+(row.caller||"미제공")+" · 대상 "+(row.target||"미제공")+" · 범위 "+(row.scope||"미제공");
        card.append(title,info,scope,decision.controls(row)); panel.append(card);
      }
      const results = $('#orcaCompanyResults');
      results.replaceChildren();
      for(const [name,result] of window.orcaCompanyResults(fresh ? snapshot : null)){
        const dt=document.createElement("dt"),dd=document.createElement("dd");
        dt.textContent=name; dd.textContent=fresh ? result : "미확인"; results.append(dt,dd);
      }
    }
    const submitted = new Map();
    let checkingRead = false;
    let readCheckKey = "";
    function paintReadChecks(fresh) {
      const panel = $('#orcaReadChecks');
      const outstanding = task => {
        const fixed = row => row?.task_id===task || row?.bridge_id===task || row?.dispatch_id==="orca:"+task;
        const execution = snapshot?.executions?.find(fixed);
        const approval = approvals?.items?.find(fixed);
        return (!execution && !approval);
      };
      const activeFixed = snapshot?.executions?.some(row=>row.task_id?.startsWith("task_phase6_bm_0c40c3bda5_") && !["completed","failed","cancelled"].includes(row.state));
      const pendingAny = approvals?.items?.some(decision.pending);
      const enabled = fresh && snapshot.dispatch?.enabled === true && !checkingRead && !pendingAny && !activeFixed &&
        ![...submitted.keys()].some(outstanding);
      const records = [...companies].map(([agent,label])=>{
        const task_id="task_phase6_bm_0c40c3bda5_"+agent;
        const execution=snapshot?.executions?.find(row=>row.task_id===task_id);
        const approval=approvals?.items?.find(row=>row.task_id===task_id || row.bridge_id===task_id || row.dispatch_id==="orca:"+task_id);
        const status=execution ? (execution.state==="completed" && execution.result==="ORCA_READ_OK" ? "완료 · ORCA_READ_OK" : "실행 상태 "+execution.state)
          : approval ? (decision.pending(approval) ? "승인 대기" : "승인 상태 "+approval.status)
          : submitted.get(task_id) || "미접수";
        return {agent,label,task_id,status,disabled:!enabled || !!execution || !!approval || submitted.has(task_id)};
      });
      const key=JSON.stringify(records);
      if(key===readCheckKey) return;
      readCheckKey=key;
      panel.replaceChildren();
      const heading=document.createElement("h3"); heading.textContent="4사 읽기 확인 출동"; panel.append(heading);
      if(!enabled){const note=document.createElement("p");note.textContent="현재 지휘자 출동 권한 미확인";panel.append(note);}
      for(const row of records){
        const button=document.createElement("button");button.type="button";button.textContent=row.label+" 출동";
        button.disabled=row.disabled;
        const result=document.createElement("span");result.textContent=row.status;
        const line=document.createElement("div");line.append(button,result);panel.append(line);
        button.onclick=async()=>{
          if(row.disabled || checkingRead || submitted.has(row.task_id))return;
          checkingRead=true;paint();
          const submit = async ()=>{
          const [currentSnapshot,currentApprovals]=await Promise.all([api("/api/orca",{cache:"no-store"}),api("/api/approvals",{cache:"no-store"})]);
          snapshot=currentSnapshot; approvals=decision.filter(currentApprovals);
          const freshNow=window.orcaCityModel(snapshot, approvals,true).fresh;
          if(!freshNow || snapshot.dispatch?.enabled!==true || approvals.items.some(decision.pending) ||
            approvals.items.some(a=>a.task_id===row.task_id || a.bridge_id===row.task_id || a.dispatch_id==="orca:"+row.task_id) ||
            snapshot.executions.some(a=>a.task_id===row.task_id || (a.task_id?.startsWith("task_phase6_bm_0c40c3bda5_") && !["completed","failed","cancelled"].includes(a.state)))) {paint();return;}
          submitted.set(row.task_id,"접수 확인 중");paint();
          try{
            const response=await api("/api/orca/dispatch",{method:"POST",body:JSON.stringify({task_id:row.task_id,agent:row.agent,title:"Orca read check",instruction:"Perform this read check without reading or modifying files or running project tools. From your own assigned worker session, run only the worker_done command in your Orca dispatch brief with outcome succeeded and body ORCA_READ_OK. Reply exactly ORCA_READ_OK.",scope:"project"})});
            submitted.set(row.task_id,response.task_id===row.task_id && response.state==="approval_required" ? "승인 대기" : "접수 결과 재조회 중");
          }catch(_){submitted.set(row.task_id,"접수 미확인 · 같은 ID 재조회 필요");}
          finally{paint();refresh();}
          };
          try {
            if (navigator.locks) await navigator.locks.request("office-orca-read-check",submit);
            else await submit();
          } catch (_) {refresh();}
          finally{checkingRead=false;paint();}
        };
      }
    }
    function paint(){
      const model = window.orcaCityModel(snapshot, decision.filter(approvals), !!snapshot && !!approvals);
      window.renderOrcaCity($('#orcaCity'), model);
      paintRecords(model.fresh && !authBlocked);
      paintDecision(model.fresh && !authBlocked);
      paintReadChecks(model.fresh && !authBlocked);
      const text = model.fresh
        ? '동기화 ' + new Date(snapshot.synced_at).toLocaleTimeString('ko-KR')
        : authBlocked ? '닫고 사무실에 연결해 주세요' :
          request && !snapshot ? '상태 확인 중' : '실시간 상태 미확인';
      feed.dataset.fresh = String(model.fresh);
      if(feed.textContent !== text) feed.textContent = text;
    }
    async function refresh(){
      if(!dialog.open || document.hidden || request || authBlocked) return;
      clearTimeout(timer);
      const current = request = new AbortController();
      const deadline = setTimeout(()=>current.abort(), 25000);
      const options = {signal:current.signal,cache:'no-store'};
      try{
        const pair = await Promise.all([api('/api/orca', options), api('/api/approvals', options)]);
        if(request === current){ snapshot = pair[0]; approvals = decision.filter(pair[1]); }
      }catch(_){
        current.abort();
        if(request === current) snapshot = approvals = null;
      }finally{
        clearTimeout(deadline);
        if(request === current){
          request = null;
          paint();
          timer = setTimeout(refresh, 12000);
        }
      }
    }
    function open(){
      $('#theme-menu').hidden = true;
      $('#theme-btn').setAttribute('aria-expanded','false');
      if(dialog.open) return;
      if(!CFG.token || authBlocked){
        showTokenGate();
        return;
      }
      dialog.showModal();
      dialog.scrollTop = 0;
      refresh();
      paint();
      clock = setInterval(paint, 1000);
    }
    function pause(){
      clearInterval(clock);
      clearTimeout(timer);
      request?.abort();
      request = snapshot = approvals = null;
    }
    $('#orca-open').addEventListener('click',open);
    $('#orca-dismiss').addEventListener('click',()=>dialog.close());
    dialog.addEventListener('close',()=>{
      pause();
      paint();
      if(location.hash === '#orca-city') history.replaceState(null,'',location.pathname + location.search);
      $('#theme-btn').focus({preventScroll:true});
    });
    document.addEventListener('visibilitychange',()=>{
      if(!dialog.open) return;
      if(document.hidden) pause();
      else { refresh(); clock = setInterval(paint, 1000); }
      paint();
    });
    function checkLink(){ if(location.hash === '#orca-city') open(); }
    window.addEventListener('hashchange',checkLink);
    checkLink();
  })();
