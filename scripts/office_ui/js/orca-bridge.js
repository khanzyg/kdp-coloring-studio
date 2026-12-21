  // Share the phone view without changing the current office theme or its settings.
  (function connectOrcaMap(){
    const dialog = $('#orca-map'), feed = $('#orca-feed');
    let timer, clock, request, snapshot, approvals;

    function paint(){
      const model = window.orcaCityModel(snapshot, approvals, !!snapshot && !!approvals);
      window.renderOrcaCity($('#orcaCity'), model);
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
