  /* ---------- 빠른 전략 모듈 연결 자리 ---------- */
  function wireChefQuick(){
    const tabs=$$('[data-tp-mode]');
    function switchMode(mode){
      state.chef.tpMode=mode;
      tabs.forEach(tab=>tab.setAttribute('aria-pressed',String(tab.dataset.tpMode===mode)));
      $('#tp-proposal').hidden=mode!=='quick' || !$('#tp-proposal').hasChildNodes();
      $('#tp-attach-strip').hidden=mode==='quick';
      if(tp.view){ tpCloseMentions(); tpPreview(); tpLock(tp.busy); }
    }
    tabs.forEach(tab=>tab.addEventListener('click',()=>switchMode(tab.dataset.tpMode)));
    switchMode(state.chef.tpMode || 'chat');
  }
  async function sendChefQuick(prompt){
    if(typeof window.__chefQuick!=='function') return toast('전략 제안 모듈 준비 중');
    await window.__chefQuick(prompt);
    $('#tp-proposal').hidden=false;
  }
