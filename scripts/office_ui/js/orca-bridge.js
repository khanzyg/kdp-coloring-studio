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
          if(latest.agent === 'codex' && latest.result === 'ORCA_READ_OK'){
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

    function paint(){
      const model = window.orcaCityModel(snapshot, approvals, !!snapshot && !!approvals);
      window.renderOrcaCity($('#orcaCity'), model);
      paintRecords(model.fresh && !authBlocked);
      const text = model.fresh
        ? '동기화 ' + new Date(snapshot.synced_at).toLocaleTimeString('ko-KR')
        : authBlocked ? '닫고 사무실에 연결해 주세요' :
          request && !snapshot ? '상태 확인 중' : '실시간 상태 미확인';
      feed.dataset.fresh = String(model.fresh);
      if(feed.textContent !== text) feed.textContent = text;
    }
    async function refresh(){
      if(!dialog.open || document.hidden || request || authBlocked) return;
      const current = request = new AbortController();
      const deadline = setTimeout(()=>current.abort(), 25000);
      const options = {signal:current.signal,cache:'no-store'};
      try{
        const pair = await Promise.all([api('/api/orca', options), api('/api/approvals', options)]);
        if(request === current) [snapshot, approvals] = pair;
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
