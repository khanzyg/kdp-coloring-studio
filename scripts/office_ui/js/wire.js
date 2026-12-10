  /* ---------- wire ---------- */
  function wire(){
    $('#send').addEventListener('click', send);
    $('#chat-input').addEventListener('keydown', e=>{
      if(e.key==='Enter' && (e.ctrlKey||e.metaKey)){ e.preventDefault(); send(); }
    });
    $$('.modes button').forEach(b=>b.addEventListener('click',()=>{
      state.mode=b.dataset.mode;
      $$('.modes button').forEach(x=>x.classList.toggle('on',x===b));
      $('#chat-input').placeholder = state.mode==='run' ? '예) 2권 표지 카피 3안 비교해 줘' : '예) 내일 오전에 표지 시안 볼 수 있게 준비해 줘';
      renderAttachments();
    }));
    $$('#agent-chips .chip').forEach(c=>c.addEventListener('click',()=>{
      const a=c.dataset.agent;
      if(a==='all'){ state.selected = new Set(state.selected.size===AGENT_KEYS.length?[]:AGENT_KEYS); }
      else{
        if(state.selected.has(a)) state.selected.delete(a); else state.selected.add(a);
      }
      syncChips();
    }));
    $$('.presets button').forEach(b=>b.addEventListener('click',()=>{
      $('#chat-input').value = PRESETS[b.dataset.preset].topic;
      $('#chat-input').focus();
      toast('프리셋을 입력창에 채웠습니다 · 보내기를 누르세요');
    }));
    $$('.seg button').forEach(b=>b.addEventListener('click',()=>{
      state.tab=b.dataset.tab;
      $$('.seg button').forEach(x=>x.classList.toggle('on',x===b));
      $('#pane-answers').style.display = state.tab==='answers'?'':'none';
      $('#pane-timeline').style.display = state.tab==='timeline'?'':'none';
    }));
    $('#copy-minutes').addEventListener('click', copyMinutes);
    $('#cancel-job').addEventListener('click', cancelJob);
    $('#mute').addEventListener('click',()=>{
      state.sound=!state.sound;
      $('#mute').textContent = state.sound?'🔊':'🔇';
      if(state.sound) unlockAudio();
      toast(state.sound?'소리 켜짐':'소리 꺼짐');
    });
    $$('[data-copy]').forEach(b=>b.addEventListener('click',()=>{
      if(b.dataset.copy==='tunnel'){
        if(!state.live||!state.live.tunnel_url) return toast('터널 주소가 아직 없습니다');
        copyText(state.live.tunnel_url,'터널 주소');
      }else{
        if(!CFG.token) return toast('토큰은 PC 화면에서만 볼 수 있습니다');
        copyText(CFG.token,'토큰');
      }
    }));
    $('#chat-log').addEventListener('click', e=>{
      const t=e.target.closest('[data-copymsg]');
      if(t) copyText(t.dataset.copymsg,'메모');
    });
    $('#pane-answers').addEventListener('click', e=>{
      const t=e.target.closest('.ans .st');
      if(t && state.live && state.live.job){
        const k=t.closest('.ans').dataset.k;
        const text=(state.live.job.answers||{})[k];
        if(text) copyText(text,(META[k]||{}).label+' 답변');
      }
    });

    // ---- 프로젝트 선택 ----
    $('#proj-btn').addEventListener('click', e=>{
      e.stopPropagation();
      if($('#proj-menu').hidden) openProjMenu(); else closeProjMenu();
    });
    $('#proj-list').addEventListener('click', e=>{
      const b=e.target.closest('[data-proj]');
      if(b) switchProject(b.dataset.proj);
    });
    document.addEventListener('click', e=>{
      if(!e.target.closest('.projectbar')) closeProjMenu();
    });
    $('#proj-add').addEventListener('click', ()=>{
      if(!CFG.local){ toast('프로젝트 추가는 PC 화면에서만 됩니다'); return; }
      $('#proj-modal').hidden=false; $('#np-error').textContent=''; $('#np-label').focus();
    });
    $('#np-cancel').addEventListener('click', ()=>{ $('#proj-modal').hidden=true; });
    $('#np-save').addEventListener('click', registerProject);
    $('#np-path').addEventListener('keydown', e=>{ if(e.key==='Enter'){ e.preventDefault(); registerProject(); } });

    // ---- 자료 미리보기 ----
    $('#ctx-attach').addEventListener('change', e=>{ state.ctxAttach=e.target.checked; renderContext(); });
    $('#ctx-refresh').addEventListener('click', ()=>loadContext(true));
    $('.ctx-title').addEventListener('click', ()=>$('#ctx-card').classList.toggle('collapsed'));

    // ---- 자체 업데이트 ----
    $('#self-update').addEventListener('click', runSelfUpdate);
    $('#upd-close').addEventListener('click', ()=>{ $('#upd-panel').hidden=true; });

    // ---- 작업 카드: 중지 / 결과 펼침 ----
    $('#job-cards').addEventListener('click', e=>{
      const stop=e.target.closest('[data-stop]'), open=e.target.closest('[data-open]');
      if(stop) stopJobCard(stop.dataset.stop);
      else if(open) toggleJobCard(open.dataset.open);
    });

    // ---- 최근 회의 선택 ----
    $('#job-select').addEventListener('change', e=>{
      state.viewJobId=e.target.value||null;
      applyLive({job:null,jobs:state.jobs,agents:{},timeline:[],tunnel_url:state.lastTunnel});
      poll();
    });

    // ---- 연결 정보 팝오버 (터널·토큰은 상단 바에서 빼서 여기에 모은다) ----
    const connBtn = $('#conn-btn'), connPop = $('#conn-pop');
    function closeConn(){ if(connPop) connPop.hidden = true;
      if(connBtn) connBtn.setAttribute('aria-expanded','false'); }
    if(connBtn && connPop){
      connBtn.addEventListener('click', e=>{
        e.stopPropagation();
        const open = connPop.hidden;
        connPop.hidden = !open;
        connBtn.setAttribute('aria-expanded', String(open));
      });
    }
    const connClose = $('#conn-close');
    if(connClose) connClose.addEventListener('click', e=>{ e.stopPropagation(); closeConn(); });
    connPop && connPop.addEventListener('click', e=>e.stopPropagation());

    // ---- ⚡ 피클 데스크 대리 초안 릴레이 설정 (PC 로컬 전용 API) ----
    async function loadProxyCfg(){
      const st=$('#proxy-state'), msg=$('#proxy-msg'), urlEl=$('#proxy-url'), keyEl=$('#proxy-key');
      if(!st || !urlEl) return;
      try{
        const d = await api('/api/desk-relay-config');
        urlEl.value = d.relay_url || '';
        keyEl.placeholder = d.relay_key_masked
          ? ('릴레이 키 (' + d.relay_key_masked + ' 저장됨 · 바꿀 때만 입력)')
          : '릴레이 키 (기본 pickle-desk-0903)';
        keyEl.value = '';
        st.textContent = d.enabled ? '켜짐' : '설정 없음';
        st.style.color = d.enabled ? '#8affc8' : '#7d9ab9';
        msg.textContent = d.enabled
          ? 'PC를 다시 켜면 대리 워커가 10초마다 확인합니다.'
          : 'URL·키를 저장하고 PC 오피스를 다시 켜세요.';
      }catch(e){
        st.textContent='저장 불가'; st.style.color='#fca5a5';
        msg.textContent = 'PC 화면(127.0.0.1)에서만 저장됩니다.';
      }
    }
    const proxySaveBtn=$('#proxy-save');
    if(proxySaveBtn) proxySaveBtn.addEventListener('click', async (e)=>{
      e.stopPropagation();
      proxySaveBtn.disabled=true;
      try{
        await api('/api/desk-relay-config', {method:'POST', body:JSON.stringify({
          relay_url: ($('#proxy-url').value||'').trim(),
          relay_key: ($('#proxy-key').value||'').trim()
        })});
        toast('대리 초안 릴레이 저장 · PC 오피스를 다시 켜면 켜집니다');
        await loadProxyCfg();
      }catch(err){
        toast('저장 실패: ' + (err && err.message || err));
      }finally{ proxySaveBtn.disabled=false; }
    });
    if(CFG.local){ loadProxyCfg(); }
    if(connBtn) connBtn.addEventListener('click', ()=>{ if(!connPop.hidden) loadProxyCfg(); });

    // ---- 이미지 첨부 ----
    $('#attach-btn').addEventListener('click', ()=>$('#attach-input').click());
    $('#attach-input').addEventListener('change', e=>{ addImageFiles(e.target.files); e.target.value=''; });
    $('#attach-strip').addEventListener('click', e=>{
      const b=e.target.closest('[data-rm]');
      if(b){ state.attachments.splice(Number(b.dataset.rm),1); renderAttachments(); }
    });
    $('#chat-input').addEventListener('paste', e=>{
      const items=Array.from((e.clipboardData&&e.clipboardData.items)||[]);
      const files=items.filter(it=>it.kind==='file'&&/^image\//.test(it.type))
                       .map(it=>it.getAsFile()).filter(Boolean);
      if(files.length){ e.preventDefault(); addImageFiles(files); }
    });
    // ---- 테마 전환 (드롭다운: 야간 방송국 · AI 조직도 · 4대장 테마) ----
    const themeBtn = $('#theme-btn'), themeMenu = $('#theme-menu');
    const closeThemeMenu = ()=>{ if(themeMenu) themeMenu.hidden = true;
      if(themeBtn) themeBtn.setAttribute('aria-expanded','false'); };
    if(themeBtn && themeMenu){
      themeBtn.addEventListener('click', e=>{
        e.stopPropagation();
        const open = themeMenu.hidden;
        themeMenu.hidden = !open;
        themeBtn.setAttribute('aria-expanded', String(open));
      });
    }
    $$('#theme-switch button[data-theme-target]').forEach(b=>b.addEventListener('click', ()=>{
      const t = b.dataset.themeTarget;
      closeThemeMenu();
      if(t === state.theme) return;
      setTheme(t, true);
      const m = THEMES[t];
      toast((m ? m.logo+' '+m.short : '테마') + ' 테마');
    }));
    document.addEventListener('click', e=>{
      if(!e.target.closest('#theme-switch')) closeThemeMenu();
      if(!e.target.closest('#conn-pop') && !e.target.closest('#conn-btn')) closeConn();
    });
    document.addEventListener('keydown', e=>{
      if(e.key === 'Escape'){ closeThemeMenu(); closeConn(); }
    });
    // ---- 조직도 노드 → 오른쪽 해당 답변 카드로 ----
    const openAgentCard = node=>{
      const key = node && node.dataset.agent; if(!key) return;
      state.tab = 'answers';
      $$('.seg button').forEach(x=>x.classList.toggle('on', x.dataset.tab === 'answers'));
      $('#pane-answers').style.display = ''; $('#pane-timeline').style.display = 'none';
      const card = document.querySelector(`.ans[data-k="${key}"]`);
      if(card){ card.open = true; card.scrollIntoView({block:'nearest'}); }
      else toast('아직 이 에이전트의 답변이 없습니다');
    };
    const nodesBox = $('#og-nodes');
    if(nodesBox){
      nodesBox.addEventListener('click', e=>openAgentCard(e.target.closest('.og-node')));
      nodesBox.addEventListener('keydown', e=>{
        if(e.key !== 'Enter' && e.key !== ' ') return;
        const node = e.target.closest('.og-node');
        if(node){ e.preventDefault(); openAgentCard(node); }
      });
    }
    ['pointerdown','keydown','touchstart'].forEach(ev=>document.addEventListener(ev, unlockAudio, {once:true}));
  }

  /* ---------- idle chatter ---------- */
  setInterval(()=>{
    if(!state.live) return;
    const job=state.live.job;
    if(job && job.status==='running') return;
    const key=AGENT_KEYS[Math.floor(Math.random()*AGENT_KEYS.length)];
    const el=$('#char-'+key); if(!el || el.dataset.state!=='idle' || el.classList.contains('show-bubble')) return;
    const lines=IDLE_LINES[key]||['…'];
    setBubble(key, lines[Math.floor(Math.random()*lines.length)]);
    setTimeout(()=>{ if(el && el.dataset.state==='idle') setBubble(key,''); }, 3200);
  }, 7000);

