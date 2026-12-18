  /* ---------- 총괄셰프 화면 전환(오픈키친 ↔ 통합 톡방) · 외부 AI 도크 정상 흐름 배치 ---------- */
  ;(()=>{
    const CHEF_VIEW_KEY = 'mungchi.chefView';
    const CHEF_VIEWS = ['kitchen', 'talk'];

    function readChefView(){
      return readChefOption(CHEF_VIEW_KEY, CHEF_VIEWS, 'kitchen');
    }

    function syncGuestDock(){
      const dock = document.getElementById('guest-dock');
      if(!dock) return;
      const app = $('#app');
      const slot = document.getElementById('ck-guests');
      const on = app?.dataset.chef === 'on';
      if(on && slot){
        if(dock.parentNode !== slot) slot.appendChild(dock);
      }else if(document.body && dock.parentNode !== document.body){
        document.body.appendChild(dock);
      }
    }

    function setChefView(view, save = true){
      const next = CHEF_VIEWS.includes(view) ? view : 'kitchen';
      state.chef.view = next;
      const app = $('#app');
      if(app) app.dataset.chefView = next;
      $$('#chef-view-tabs [role="tab"][data-chef-view]').forEach(btn => {
        const selected = btn.dataset.chefView === next;
        btn.setAttribute('aria-selected', String(selected));
        btn.tabIndex = selected ? 0 : -1;
        btn.classList.toggle('active', selected);
      });
      if(save) saveChefOption(CHEF_VIEW_KEY, next);
      syncGuestDock();
      window.dispatchEvent(new CustomEvent('chef:view', { detail: { view: next } }));
    }

    function syncChefViewMode(){
      const app = $('#app');
      const tabs = $('#chef-view-tabs');
      const on = app?.dataset.chef === 'on';
      if(tabs) tabs.hidden = !on;
      if(on){
        const cur = app.dataset.chefView;
        setChefView(CHEF_VIEWS.includes(cur) ? cur : readChefView(), false);
      }else{
        syncGuestDock();
      }
    }

    function wireChefView(){
      const app = $('#app');
      const tabs = $('#chef-view-tabs');
      if(tabs){
        tabs.addEventListener('click', e => {
          const btn = e.target.closest('button[role="tab"][data-chef-view]');
          if(!btn) return;
          setChefView(btn.dataset.chefView, true);
        });
        tabs.addEventListener('keydown', e => {
          if(!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key)) return;
          const list = $$('[role="tab"][data-chef-view]', tabs);
          if(!list.length) return;
          const idx = Math.max(0, list.indexOf(e.target.closest('[role="tab"]')));
          const nextIdx = e.key === 'Home' ? 0
            : e.key === 'End' ? list.length - 1
            : (idx + (e.key === 'ArrowRight' ? 1 : -1) + list.length) % list.length;
          e.preventDefault();
          const target = list[nextIdx];
          setChefView(target.dataset.chefView, true);
          target.focus();
        });
      }

      // 오픈키친 주문서 클릭(톡방에서 보기) 시 통합 톡방 뷰로 먼저 전환한다.
      window.addEventListener('chef:filter', () => {
        if(state.chef.mode === 'chef') setChefView('talk', true);
      }, true);

      if(app){
        new MutationObserver(syncChefViewMode).observe(app, {
          attributes: true,
          attributeFilter: ['data-chef']
        });
      }

      // parts/ext-panel.html 스크립트는 메인 IIFE 이후 body 끝에 #guest-dock 을 추가한다.
      if(document.body){
        new MutationObserver(() => {
          if(document.getElementById('guest-dock')) syncGuestDock();
        }).observe(document.body, { childList: true });
      }
      if(document.readyState === 'loading'){
        document.addEventListener('DOMContentLoaded', syncGuestDock, { once: true });
      }
      window.addEventListener('office:live', syncGuestDock);

      window.setChefView = setChefView;
      setChefView(readChefView(), false);
      syncChefViewMode();
    }

    wireChefView();
  })();
