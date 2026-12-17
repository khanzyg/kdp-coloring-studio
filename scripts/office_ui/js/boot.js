
  buildBooths(); buildChars(); buildConsoleRows(); buildOrgNodes(); wire(); syncChips(); renderAttachments();
  setTheme(readTheme(), true);   // 첫 진입에도 현재 테마를 남긴다(새로고침 유지)
  if(!CFG.local) $('#token-val').textContent='원격 · 숨김';
  else $('#token-val').textContent = (CFG.token||'').slice(0,10)+'…';
  if(CFG.local) $('#self-update').hidden=false;
  // 원격 화면의 토큰 입력(한 번 넣으면 기기에 남는다).
  $('#token-gate-save')?.addEventListener('click', saveTokenGate);
  $('#token-gate-input')?.addEventListener('keydown',e=>{
    if(e.key!=='Enter' || e.isComposing) return;
    e.preventDefault(); saveTokenGate();
  });
  fetchHealth(true);
  setInterval(()=>fetchHealth(false), 30000);
  refreshProjects();
  poll(); setInterval(poll, 1000);
  setTimeout(()=>loadContext(false), 600);
