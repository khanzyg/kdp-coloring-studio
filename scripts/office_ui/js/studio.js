  /* ---------- string lights ---------- */
  (function(){
    const box = $('#lights'); if(!box) return;
    for(let i=0;i<16;i++){
      const b=document.createElement('span'); b.className='bulb';
      b.style.left=(i*62)+'px'; b.style.top=(12+Math.sin(i*0.9)*10)+'px';
      b.style.animationDelay=(i*0.17)+'s'; box.appendChild(b);
    }
  })();

  /* ---------- characters ---------- */
  function charSVG(key){
    // V2 2단계 — 실루엣만으로 구분되는 5종(비버·토끼·아기새·사막여우·카피바라 MC).
    // 형태 요소: 비버=평평한 꼬리·앞니 / 토끼=긴 귀 / 아기새=동그란 몸·머리깃·부리 /
    //            사막여우=큰 삼각 귀·큰 꼬리 / 카피바라=사각 주둥이·헤드셋·붐마이크.
    const parts = {
      codex: `
        <path class="sil tail" d="M88 122C111 118 126 126 125 138C124 148 106 150 86 140Z"/>
        <path class="sil" d="M38 96C34 114 36 144 48 150H84C96 144 98 114 94 96C88 86 44 86 38 96Z"/>
        <path class="sil arm-l" d="M38 102C26 106 24 122 32 130C37 132 42 126 42 118Z"/>
        <path class="sil arm-r" d="M94 102C106 106 108 122 100 130C95 132 90 126 90 118Z"/>
        <g class="head">
          <circle class="sil" cx="43" cy="52" r="7"/><circle class="sil" cx="89" cy="52" r="7"/>
          <path class="sil" d="M38 66C38 46 94 46 94 66C96 80 86 90 66 90C46 90 36 80 38 66Z"/>
          <path class="accent" d="M60 84h5v11h-5zM67 84h5v11h-5z"/>
        </g>`,
      claude: `
        <circle class="sil tail" cx="96" cy="136" r="8"/>
        <path class="sil" d="M42 94C38 112 40 144 50 150H82C92 144 94 112 90 94C84 86 48 86 42 94Z"/>
        <path class="sil arm-l" d="M42 100C31 106 30 124 37 130C42 132 45 124 46 116Z"/>
        <path class="sil arm-r" d="M90 100C101 106 102 124 95 130C90 132 87 124 86 116Z"/>
        <g class="head">
          <path class="sil" d="M48 55C40 30 42 10 51 10C59 10 60 32 58 55Z"/>
          <path class="sil" d="M74 55C73 32 76 10 85 11C93 12 93 32 84 55Z"/>
          <path class="sil" d="M42 69C42 52 90 52 90 69C90 84 79 90 66 90C53 90 42 84 42 69Z"/>
        </g>`,
      gemini: `
        <path class="sil-line" d="M55 140v12m-6 0h12M77 140v12m-6 0h12"/>
        <path class="sil" d="M32 109C32 82 100 82 100 109C100 136 86 144 66 144C46 144 32 136 32 109Z"/>
        <path class="sil arm-l" d="M34 98C16 102 14 122 28 128C34 126 36 114 36 106Z"/>
        <path class="sil arm-r" d="M98 98C116 102 118 122 104 128C98 126 96 114 96 106Z"/>
        <g class="head">
          <path class="sil" d="M59 50C54 34 62 24 66 38C70 22 80 28 73 46C79 38 86 44 76 52Z"/>
          <path class="sil" d="M40 72C40 48 92 48 92 72C92 90 80 94 66 94C52 94 40 90 40 72Z"/>
          <path class="sil accent" d="M89 67L102 72L89 77Z"/>
        </g>`,
      grok: `
        <path class="sil tail" d="M86 134C112 134 128 112 122 92C116 80 102 88 96 106C92 116 88 122 84 126Z"/>
        <path class="sil" d="M44 96C40 116 42 144 50 150H82C90 144 92 116 88 96C82 88 50 88 44 96Z"/>
        <path class="sil arm-l" d="M44 102C33 108 32 124 39 130C44 131 46 123 47 116Z"/>
        <path class="sil arm-r" d="M88 102C99 108 100 124 93 130C88 131 86 123 85 116Z"/>
        <g class="head">
          <path class="sil" d="M46 62L12 22C24 18 46 30 56 50Z"/>
          <path class="sil" d="M86 62L120 22C108 18 86 30 76 50Z"/>
          <path class="sil" d="M42 64C44 48 88 48 90 64L78 86L66 91L54 86Z"/>
        </g>`,
      mungchi: `
        <path class="sil" d="M32 94C28 116 32 146 46 151H86C100 146 104 116 100 94C92 84 40 84 32 94Z"/>
        <path class="sil arm-l" d="M32 100C20 106 20 124 28 131C34 132 37 124 37 116Z"/>
        <path class="sil arm-r" d="M100 100C112 106 112 124 104 131C98 132 95 124 95 116Z"/>
        <g class="head">
          <path class="sil" d="M38 54C34 45 43 42 48 49Z"/><path class="sil" d="M94 54C98 45 89 42 84 49Z"/>
          <path class="sil" d="M36 62C36 46 96 46 96 62L98 78C98 90 84 93 66 93C48 93 34 90 34 78Z"/>
          <path class="sil-line" d="M30 62C30 28 102 28 102 62"/>
          <rect class="sil" x="24" y="54" width="11" height="22" rx="5"/>
          <rect class="sil" x="97" y="54" width="11" height="22" rx="5"/>
          <path class="sil-line" d="M102 74Q102 90 82 88"/>
          <circle class="accent" cx="77" cy="88" r="4.5"/>
        </g>`
    };
    return `
    <svg viewBox="0 0 132 166" aria-hidden="true" focusable="false">
      <ellipse class="shadow" cx="66" cy="156" rx="34" ry="7" fill="rgba(0,0,0,.48)"/>
      <g class="pose">
        <ellipse class="rim-aura" cx="66" cy="100" rx="44" ry="52"/>
        ${parts[key] || parts.mungchi}
        <g class="beacon"><circle cx="66" cy="8" r="5.5"/><circle class="beacon-ring" cx="66" cy="8" r="10"/></g>
      </g>
    </svg>`;
  }

  const BOOTH_POS = {
    codex:  {x:172, y:352},
    mungchi:{x:508, y:300},
    gemini: {x:846, y:352},
    claude: {x:150, y:540},
    grok:   {x:862, y:540}
  };
  const DESK_OFFSET = {x:-46, y:118};
  const MEET_POS = {
    mungchi:{x:508, y:470},
    codex:  {x:322, y:600},
    gemini: {x:700, y:600},
    claude: {x:430, y:690},
    grok:   {x:588, y:690}
  };

  function buildBooths(){
    const box = $('#booths');
    Object.entries(BOOTH_POS).forEach(([key,pos])=>{
      const m = META[key];
      const el = document.createElement('div');
      el.className = 'booth' + (key==='mungchi'?' mc':'');
      el.dataset.agent = key; el.dataset.state = 'idle';
      el.style.left = pos.x+'px'; el.style.top = pos.y+'px';
      el.innerHTML = `
        <div class="desk-shadow"></div>
        <div class="desk">
          <div class="lamp"></div>
          <div class="monitor"><div class="screen"><div class="glow"></div></div><div class="stand"></div></div>
          <div class="desk-top"></div>
          <div class="desk-front"></div>
          <div class="nameplate" style="${key==='mungchi'?'':`color:${m.color};`}">${m.label}</div>
          <div class="mug"></div><div class="steam"></div>
        </div>
        <div class="chair"><div class="back"></div><div class="seat"></div><div class="leg"></div></div>
        <div class="cover" aria-hidden="true">응답 없음</div>`;
      box.appendChild(el);
    });
  }

  function buildChars(){
    const box = $('#chars');
    ['mungchi',...AGENT_KEYS].forEach(key=>{
      const m = META[key];
      const el = document.createElement('div');
      el.className='char'; el.id='char-'+key; el.dataset.agent=key;
      el.dataset.state='idle';
      el.innerHTML = `<div class="bubble"><b>${m.label}</b><span class="bubble-text"></span>`+
        `<span class="bubble-dots"><i></i><i></i><i></i></span></div>${charSVG(key)}<div class="fx"></div>`;
      box.appendChild(el);
      placeChar(key,false);
    });
  }

  function placeChar(key, meeting){
    const el = $('#char-'+key); if(!el) return;
    const pos = meeting ? MEET_POS[key] : {x:BOOTH_POS[key].x+DESK_OFFSET.x, y:BOOTH_POS[key].y+DESK_OFFSET.y};
    const cur = el.dataset.pos;
    if(cur === (meeting?'m':'d')) return;
    el.dataset.pos = meeting?'m':'d';
    const dx = parseFloat(el.style.left||'-9999') , dy = parseFloat(el.style.top||'-9999');
    el.style.left = pos.x+'px'; el.style.top = pos.y+'px';
    el.style.zIndex = (meeting && key==='mungchi') ? 12 : 20;
    if(Number.isFinite(dx) && Math.abs(dx-pos.x)+Math.abs(dy-pos.y) > 6){
      el.classList.add('walking');
      clearTimeout(state.timers['walk-'+key]);
      state.timers['walk-'+key]=setTimeout(()=>el.classList.remove('walking'),950);
    }
  }

  /* ---------- sound ---------- */
  let actx=null;
  function audio(){
    if(!state.sound) return null;
    if(!actx){ try{ actx = new (window.AudioContext||window.webkitAudioContext)(); }catch(e){ return null; } }
    if(actx.state==='suspended') actx.resume();
    return actx;
  }
  // 110ms 반복 타건음은 폐기 — 대신 '답변 도착'과 '회의 끝' 두 소리만 낸다.
  function paperSound(){
    const a=audio(); if(!a) return;
    const o=a.createOscillator(), g=a.createGain();
    o.type='triangle'; o.frequency.setValueAtTime(1180,a.currentTime);
    o.frequency.exponentialRampToValueAtTime(620,a.currentTime+.08);
    g.gain.setValueAtTime(.0001,a.currentTime);
    g.gain.linearRampToValueAtTime(.05,a.currentTime+.012);
    g.gain.exponentialRampToValueAtTime(.0001,a.currentTime+.1);
    o.connect(g).connect(a.destination); o.start(); o.stop(a.currentTime+.12);
  }
  function chime(){
    const a=audio(); if(!a) return;
    [659.25,987.77].forEach((f,i)=>{
      const o=a.createOscillator(), g=a.createGain();
      o.type='sine'; o.frequency.value=f;
      const t0=a.currentTime+i*0.12;
      g.gain.setValueAtTime(0,t0); g.gain.linearRampToValueAtTime(.085,t0+.02);
      g.gain.exponentialRampToValueAtTime(.0001,t0+.45);
      o.connect(g).connect(a.destination); o.start(t0); o.stop(t0+.5);
    });
  }
  function errorTone(){
    const a=audio(); if(!a) return;
    [392,294].forEach((f,i)=>{
      const o=a.createOscillator(), g=a.createGain();
      o.type='sine'; o.frequency.value=f;
      const t0=a.currentTime+i*0.14;
      g.gain.setValueAtTime(0,t0); g.gain.linearRampToValueAtTime(.07,t0+.02);
      g.gain.exponentialRampToValueAtTime(.0001,t0+.3);
      o.connect(g).connect(a.destination); o.start(t0); o.stop(t0+.35);
    });
  }
  function unlockAudio(){
    const a=audio();
    if(a && a.state==='suspended') a.resume();
  }
  // 답변이 도착한 순간(진행 중에도) 1음, 회의가 끝난 순간 완료 2음 — 같은 회의에서 한 번씩만.
  function syncAudio(job){
    if(!job) return;
    const jid=job.job_id;
    Object.entries(job.agents||{}).forEach(([k,a])=>{
      const key=jid+':'+k;
      if(a.status==='ok' && (job.answers||{})[k] && !state.seenAnswers.has(key)){
        state.seenAnswers.add(key);
        // 이미 끝난 회의를 열어 본 경우엔 과거 답변에 소리를 내지 않는다
        if(job.status==='running') paperSound();
      }
    });
    if(job.status==='done' && state.lastDoneJob!==jid){
      state.lastDoneJob=jid;
      const ok=Object.values(job.agents||{}).filter(a=>a.status==='ok').length;
      if(ok>0) chime(); else errorTone();
    }
  }

  /* ---------- confetti ---------- */
  function confetti(key){
    const el=$('#char-'+key); if(!el) return;
    const fx=$('.fx',el); if(!fx) return;
    const colors=['#5ee7ff','#ffe066','#ff7ad9','#c6ff5e','#b28bff','#fff'];
    fx.innerHTML='<div class="ring"></div>';
    for(let i=0;i<18;i++){
      const star = i%3===0;
      const s=document.createElement('span'); s.className='confetti'+(star?' star':'');
      if(star){ s.textContent='★'; s.style.color=colors[i%colors.length]; }
      else s.style.background=colors[i%colors.length];
      s.style.left='0px'; s.style.top='0px';
      s.style.setProperty('--dx',(Math.random()*180-90)+'px');
      s.style.setProperty('--dy',(-40-Math.random()*90)+'px');
      s.style.setProperty('--rot',(Math.random()*720-360)+'deg');
      s.style.animationDelay=(Math.random()*.15)+'s';
      fx.appendChild(s);
    }
    setTimeout(()=>{ if(fx) fx.innerHTML=''; },1500);
  }
  /* 회의 전체 완료 — 라운지 테이블 주변 축하 스파클 */
  function celebrateLounge(job){
    const lounge=document.querySelector('.lounge');
    const night=document.querySelector('#party');
    const host=(lounge && lounge.offsetParent) ? lounge : night;
    if(!host) return;
    if(host!==lounge){
      const okN=Object.values((job&&job.agents)||{}).filter(a=>a.status==='ok').length;
      const glyphs=['⭐','✨','🎉','💫'];
      for(let i=0;i<22;i++){
        const sp=document.createElement('span'); sp.className='spark';
        sp.textContent=glyphs[i%glyphs.length];
        sp.style.left=(320+Math.random()*420)+'px';
        sp.style.top=(300+Math.random()*160)+'px';
        sp.style.setProperty('--sx',(Math.random()*220-110)+'px');
        sp.style.setProperty('--sy',(-70-Math.random()*120)+'px');
        sp.style.setProperty('--d',(Math.random()*.5)+'s');
        host.appendChild(sp);
        setTimeout(()=>sp.remove(),2400);
      }
      if(okN) toast(`🎉 방송 종료 · ${okN}명 응답`);
      return;
    }
    lounge.classList.remove('celebrate'); void lounge.offsetWidth;
    lounge.classList.add('celebrate');
    const okN=Object.values((job&&job.agents)||{}).filter(a=>a.status==='ok').length;
    const glyphs=['⭐','✨','🎉','💫'];
    for(let i=0;i<20;i++){
      const s=document.createElement('span'); s.className='spark';
      s.textContent=glyphs[i%glyphs.length];
      s.style.left=(Math.random()*320-160)+'px';
      s.style.top=(Math.random()*90-50)+'px';
      s.style.setProperty('--sx',(Math.random()*190-95)+'px');
      s.style.setProperty('--sy',(-60-Math.random()*100)+'px');
      s.style.animationDelay=(Math.random()*.55)+'s';
      lounge.appendChild(s);
      setTimeout(()=>s.remove(),3000);
    }
    clearTimeout(state.timers.celebrate);
    state.timers.celebrate=setTimeout(()=>lounge.classList.remove('celebrate'),2900);
    if(okN) toast(`🎉 회의 완료 · ${okN}명 응답`);
  }

  /* ---------- 살아 있는 작업 말풍선 (V3) ---------- */
  const TOPIC_CLIP = 22;
  function clipTopic(s){
    s=String(s||'').replace(/\s+/g,' ').trim();
    if(!s) return '';
    return s.length>TOPIC_CLIP ? s.slice(0,TOPIC_CLIP-1)+'…' : s;
  }
  const WORK_LINES = {
    codex: ['안건 스캔 중 📖','자료 뜯어보는 중 🔍','코드·구조 짜는 중 ⌨️','디테일 다듬는 중 ⚡','깊게 고민 중 🤔'],
    claude:['안건 스캔 중 📖','자료 뜯어보는 중 🔍','문장·논리 다듬는 중 ✍️','디테일 다듬는 중 ⚡','깊게 고민 중 🤔'],
    gemini:['안건 스캔 중 📖','자료 뜯어보는 중 🔍','아이디어 폭발 중 ✨','디테일 다듬는 중 ⚡','깊게 고민 중 🤔'],
    grok:  ['안건 스캔 중 📖','팩트 뜯어보는 중 🔥','독설 장전 중 😎','디테일 다듬는 중 ⚡','깊게 고민 중 🤔']
  };
  const PENDING_LINES = ['출근 중! 🏃','안건 받는 중 🎒','달려가는 중 🏃‍♂️'];
  function workPhase(secs){
    if(secs<10) return 0;
    if(secs<28) return 1;
    if(secs<58) return 2;
    if(secs<95) return 3;
    return 4;
  }
  // 안건 요약 + 경과 시간에 따라 말이 바뀐다. 같은 단계에서도 몇 초마다 살짝씩 순환.
  function workBubble(key, job, info, tick){
    const secs = Math.max(0, Number(job && job.elapsed) || 0);
    if(info && info.status==='pending') return PENDING_LINES[tick % PENDING_LINES.length];
    const lines = WORK_LINES[key] || WORK_LINES.codex;
    let i = workPhase(secs);
    if(i>=2 && i<4 && Math.floor(tick/5)%2) i = Math.min(4, i+1);
    const base = lines[Math.min(lines.length-1, i)];
    const topic = clipTopic(job && job.topic);
    if(secs<10 && topic) return `${base} · ${topic}`;
    return base;
  }
  function doneBubble(info){
    const st = info && info.status;
    if(st==='ok') return '✅ ' + (clip(info.bubble || '', 40) || '답변 도착!');
    if(st==='timeout') return '⏰ 시간 초과 — 다음에 다시!';
    if(st==='stall_timeout') return '⏸️ 멈춤 감지 — 응답 없음';
    if(st==='error') return '😵 오류 — 로그 확인!';
    return '완료!';
  }

