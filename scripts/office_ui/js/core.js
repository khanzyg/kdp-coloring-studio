  const CFG = window.OFFICE_CONFIG || {local:false, agents:['codex','claude','gemini','grok']};
  // 원격(터널) 화면은 ?t=토큰으로 한 번 열면 기기에 기억된다 — 주소창에서는 지운다.
  // (서버는 로컬에서 연 화면에만 토큰을 넣어 준다. 원격 HTML 에는 비밀이 없다.)
  (function officeToken(){
    try{
      const url=new URL(location.href);
      const given=(url.searchParams.get('t')||'').trim();
      if(given){ localStorage.setItem('mungchi.officeToken',given); url.searchParams.delete('t');
        history.replaceState(null,'',url.pathname+(url.searchParams.toString()?'?'+url.searchParams:'')+url.hash); }
      if(!CFG.token){ const saved=localStorage.getItem('mungchi.officeToken'); if(saved) CFG.token=saved.trim(); }
    }catch(e){}
  })();
  const AGENT_KEYS = ['codex','claude','gemini','grok'];
  const META = {
    codex:  {label:'코덱스',  color:'#2dd4a7', fur:'#d8b184', furDark:'#c39a6c', shirt:'#2dd4a7'},
    claude: {label:'클로드',  color:'#fb923c', fur:'#e2c39a', furDark:'#cba777', shirt:'#fb923c'},
    gemini: {label:'제미나이',color:'#7c9dff', fur:'#d9b58d', furDark:'#c39a6c', shirt:'#7c9dff'},
    grok:   {label:'그록',    color:'#c084fc', fur:'#d3ab7f', furDark:'#bb9164', shirt:'#c084fc'},
    mungchi:{label:'뭉치',    color:'#38bdf8', fur:'#e6c79f', furDark:'#cfab7c', shirt:'#38bdf8'}
  };
  const PRESETS = {
    1:{topic:'KDP 컬러링북 시범 도안 9장을 점검해 주세요. 선 굵기·구도·인쇄 여백 기준으로 장면별 통과/보류를 판정하고, 고칠 점 3개와 다음 행동을 적어 주세요.'},
    2:{topic:'다음 컬러링북 2권 주제 후보 5개를 브레인스토밍해 주세요. 각 후보의 수요·경쟁·차별점을 비교하고 가장 유력한 하나를 추천해 주세요.'},
    3:{topic:'이 저장소의 scripts/ 와 docs/ 최근 변경분을 리뷰해 주세요. 위험한 부분, 빠진 검증, 다음에 보완할 1~3개를 짚어 주세요.'}
  };
  const IDLE_LINES = {
    mungchi:['오늘도 출근!','4대장 모을 준비 됐어요','뭐든 물어보세요'],
    codex:['코드 정리 중…','커피 한 모금 ☕','플랜 짜는 중'],
    claude:['문장 다듬는 중','차 한 잔의 여유','카피 고민 중'],
    gemini:['새 아이디어 탐색','검색 중…','별핀 반짝'],
    grok:['번개 충전 완료','솔직하게 말해줄게','트렌드 체크']
  };

  const $ = (s, r) => (r||document).querySelector(s);
  const $$ = (s, r) => Array.from((r||document).querySelectorAll(s));
  const state = {
    live:null, lastJobId:null, doneAt:0, tab:'answers',
    mode:'run', selected:new Set(AGENT_KEYS), minAcked:null,
    timers:{}, sound:true, lastTunnel:'', jobCache:{}, minutesCache:{},
    seenReplies:new Set(), seenMemos:new Set(), localMemos:[], animating:false,
    // V2 — 프로젝트·자료·이미지·답변 증분 갱신
    projectId: CFG.default_project_id || null,
    projects: Array.isArray(CFG.projects) ? CFG.projects.slice() : [],
    drafts: {}, ctx:null, ctxAttach:true, ctxAt:0,
    attachments: [], attachmentsByProject:new Map(), pendingReads:new WeakMap(), viewJobId:null, jobs:[], openJobCard:null, jobSummaries:{}, cancelingJobs:{}, confirmStopJob:null,
    seenAnswers:new Set(), prevStatus:{}, lastDoneJob:null,
    sending:false, health:null, healthAt:0, doneHoldMs:120000,
    answerJob:null, liveFailures:0, tick:0, celebrated:null,
    studioJob:null, scSeen:{}, theme:'night-studio', cancelPending:false
  };

  /* ---------- layout scale ---------- */
  function fit(){
    const s = Math.min(window.innerWidth/1440, window.innerHeight/900);
    const app = $('#app');
    app.style.transform = `translate(${(window.innerWidth-1440*s)/2}px, ${(window.innerHeight-900*s)/2}px) scale(${s})`;
  }
  window.addEventListener('resize', fit); fit();

