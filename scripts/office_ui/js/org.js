  /* =================================================================
     테마 전환 — 야간 방송국(night-studio) ↔ AI 조직도(org-command)
     선택은 localStorage(mungchi_office_theme)에 남는다. 폴링·프로젝트·
     채팅·첨부·업데이트는 건드리지 않고 #app 의 클래스만 바꾼다.
     ================================================================= */
  const THEME_KEY = 'mungchi_office_theme';
  /* 4대장 자율 테마 — 각자 콘셉트·무대·모션을 스스로 설계한 번들(data-office-theme). */
  const THEME_IDS = ['codex','claude','gemini','grok','nano-studio','abyss-lumen','silk-loom'];
  const THEMES = {
    'night-studio': {brand:'뭉치 야간 방송국', sub:'NIGHT STUDIO · 4 AI 무과금 브리지', logo:'🏢', ic:'🌙', short:'야간 방송국',
      title:'뭉치 야간 방송국 · PC 협업 사무실'},
    'org-command': {brand:'뭉치 AI 조직도', sub:'ORG COMMAND · 4 AI 실시간 지휘', logo:'🕸️', ic:'🕸️', short:'AI 조직도',
      title:'뭉치 AI 조직도 · ORG COMMAND CENTER'},
    'codex': {brand:"뭉치 협업 직조소", sub:"JACQUARD WORKS", logo:"🧵", ic:"🧵", short:"무늬직조소", shortSub:"🧵 무늬직조소", title:"🧵 무늬직조소 · 뭉치 협업 직조소"},
    'claude': {brand:"뭉치 편집국 활판 인쇄소", sub:"LETTERPRESS · NEWSROOM · LIVE PROOF", logo:"🗞️", ic:"🗞️", short:"활판 협업일보", shortSub:"🗞️ 활판 협업일보", title:"🗞️ 활판 협업일보 · 뭉치 편집국 활판 인쇄소"},
    'gemini': {brand:"황동 천문 협업 공방", sub:"SUNLIT ASTROLABE · EDITORIAL ATELIER", logo:"🧭", ic:"🧭", short:"황동 천문 공방", shortSub:"🧭 황동 천문 공방", title:"🧭 황동 천문 공방 · 황동 천문 협업 공방"},
    'grok': {brand:"뭉치 온실 교정소", sub:"GREENHOUSE PROOF · MORNING LIGHT", logo:"🌿", ic:"🌿", short:"온실 교정지", shortSub:"🌿 온실 교정지", title:"🌿 온실 교정지 · 뭉치 온실 교정소"},
    'nano-studio': {brand:"뭉치 스카이라인 아틀리에", sub:"SKYLINE ATELIER · HOLOGRAM HUD", logo:"🏛️", ic:"🏛️", short:"스카이라인 아틀리에", shortSub:"🏛️ 야경 펜트하우스 · 홀로그램 HUD", title:"🏛️ 스카이라인 아틀리에 · 뭉치 협업 스튜디오"},
    'abyss-lumen': {brand:"뭉치 심해 발광 관제소", sub:"ABYSS LUMEN · BIOLUMINESCENT COMMAND", logo:"🌊", ic:"🌊", short:"심해 발광 관제소", shortSub:"🌊 심해 4,000m · 생물발광 관제", title:"🌊 심해 발광 관제소 · 뭉치 협업 관제소"},
    'silk-loom': {brand:'뭉치 오뜨 직조소', sub:'ATELIER JACQUARD', logo:'🪡', short:'오뜨 직조소', shortSub:'ATELIER JACQUARD', title:'뭉치 오뜨 직조소 · ATELIER JACQUARD'},
  };
  const ORG_ROLE = {codex:'구현 · 코드 리뷰', claude:'기획 · 문장', gemini:'리서치 · 자료', grok:'비평 · 검증'};
  const ORG_MODEL = {codex:'CODEX', claude:'CLAUDE', gemini:'GEMINI', grok:'GROK'};
  const ORG_ST = {idle:'대기', running:'작업', done:'완료', blocked:'막힘'};
  const ORG_TICK_KIND = {job:'지시', inbox:'메모', reply:'답장', agent:'에이전트', done:'완료'};
  // KPI 6칸 — 모두 /api/live 값으로만 채운다.
  const ORG_KPI = [['running','작업중'],['done','완료'],['idle','대기'],['blocked','막힘'],
                   ['elapsed','경과'],['uptime','가동']];

  function setText(sel, text){
    const el = $(sel); if(!el) return;
    const v = String(text==null?'':text);
    if(el.textContent !== v) el.textContent = v;
  }
  function hexA(hex, a){
    const m = /^#?([0-9a-f]{6})$/i.exec(String(hex||''));
    if(!m) return `rgba(143,179,217,${a})`;
    const n = parseInt(m[1],16);
    return `rgba(${(n>>16)&255},${(n>>8)&255},${n&255},${a})`;
  }
  function fmtUptime(sec){
    const s = Math.max(0, Math.round(Number(sec)||0));
    if(s >= 3600) return Math.floor(s/3600)+'시간 '+(Math.floor((s%3600)/60))+'분';
    if(s >= 60) return Math.floor(s/60)+'분';
    return s+'초';
  }
  function orgModel(key){
    const cli = state.health && state.health.clis && state.health.clis[key];
    const name = (cli && cli.binary) ? String(cli.binary) : (ORG_MODEL[key]||key);
    return name.replace(/\.(cmd|exe|sh)$/i,'').toUpperCase();
  }

  /* ---------- 조직도: 연결선 ---------- */
  const ORG_HUB_X = 506;
  const ORG_NODE_X = {codex:134, claude:382, gemini:630, grok:878};
  function buildOrgLinks(){
    const svg = $('#og-links'); if(!svg || svg.dataset.built) return;
    svg.dataset.built = '1';
    const parts = [];
    AGENT_KEYS.forEach((key, i)=>{
      const x = ORG_NODE_X[key], m = META[key] || {};
      const d = `M${ORG_HUB_X} 4 C${ORG_HUB_X} 72 ${x} 88 ${x} 186`;
      parts.push(`<path class="ogx-beam" id="og-beam-${key}" style="--nc:${m.color}" d="${d}"/>`);
      parts.push(`<path class="og-link-glow" id="og-glow-${key}" style="--nc:${m.color}" d="${d}"/>`);
      parts.push(`<path class="og-link" id="og-path-${key}" style="--nc:${m.color}" d="${d}"/>`);
      parts.push(`<circle class="og-join" style="--nc:${m.color}" cx="${x}" cy="186" r="3.4"/>`);
      parts.push(`<circle class="og-packet" id="og-packet-${key}" r="2.8" fill="${m.color}">`
        + `<animateMotion dur="2.6s" repeatCount="indefinite" begin="${(i*0.28).toFixed(2)}s" rotate="0">`
        + `<mpath href="#og-path-${key}"/></animateMotion></circle>`);
    });
    svg.innerHTML = parts.join('');
    ogxMountStage();
  }

  /* ---------- 조직도: 노드 4개 ---------- */
  function buildOrgNodes(){
    const box = $('#og-nodes'); if(!box || box.dataset.built) return;
    box.dataset.built = '1';
    const kpis = $('#og-kpis');
    if(kpis && !kpis.dataset.built){
      kpis.dataset.built = '1';
      kpis.innerHTML = ORG_KPI.map(([k,label])=>
        `<div class="og-cell" data-k="${k}"><small>${label}</small><b>${k==='running'||k==='done'||k==='idle'||k==='blocked' ? '0' : '—'}</b></div>`).join('');
    }
    box.innerHTML = AGENT_KEYS.map(key=>{
      const m = META[key] || {label:key, color:'#8fb3d9'};
      return `<article class="og-node" data-agent="${key}" data-state="idle" tabindex="0"
          style="--nc:${m.color};--nc-soft:${hexA(m.color,.2)}" aria-label="${m.label}">
        <div class="og-hud" aria-hidden="true"><i></i><i></i><i></i><i></i></div>
        <div class="og-node-top">
          <div class="og-ava" style="--nc:${m.color}">${charSVG(key)}</div>
          <div class="og-id"><b>${m.label} <em style="--nc:${m.color}">${orgModel(key)}</em></b>
            <span>${ORG_ROLE[key]||'AI 에이전트'}</span></div>
          <span class="og-st"><i></i><span class="og-st-t">대기</span></span>
        </div>
        <div class="og-node-meta"><span class="og-time">—</span><span class="og-chars"></span></div>
        <div class="og-task">대기 중 — 지시를 기다립니다.</div>
        <div class="og-foot"><span class="og-foot-t">IDLE</span><span class="og-meter"><i></i></span></div>
      </article>`;
    }).join('');
    const hubAva = $('#og-hub-ava');
    if(hubAva && !hubAva.dataset.built){ hubAva.dataset.built='1'; hubAva.style.setProperty('--nc','#5ee7ff'); hubAva.innerHTML = charSVG('mungchi'); }
    ogxMountStage();
  }

  /* ---------- 조직도: 라이브 렌더 ---------- */
  function renderOrg(d){
    if(state.theme !== 'org-command') return;
    buildOrgNodes(); buildOrgLinks();
    d = d || state.live || null;
    const studio = (d && d.studio) || null;
    const job    = (d && d.job) || null;
    const counts = (studio && studio.counts) || {idle:4, running:0, done:0, blocked:0};
    const on     = !!(studio && studio.on_air);
    const proj   = (d && d.project) || currentProject();
    const srv    = (d && d.server) || {};

    /* KPI 바 */
    setText('#og-proj', proj ? (proj.label || proj.id) : '프로젝트 없음');
    const onair = $('#og-onair');
    if(onair) onair.classList.toggle('on', on);
    setText('#og-onair-t', on ? 'ON AIR' : 'STANDBY');
    setText('#og-clock', (d && d.clock) ? String(d.clock).slice(0,8) : '--:--:--');
    const pending = (d && d.inbox && d.inbox.pending) || 0;
    const memo = $('#og-memo');
    if(memo){ memo.hidden = pending <= 0; setText('#og-memo', '메모 '+pending+'건'); }
    const kpi = {
      running: counts.running||0, done: counts.done||0, idle: counts.idle||0, blocked: counts.blocked||0,
      elapsed: job ? clockText(job.elapsed||0) : '—',
      uptime: (srv.uptime != null) ? fmtUptime(srv.uptime) : '—'
    };
    ORG_KPI.forEach(([k])=>{ setText(`.og-cell[data-k="${k}"] b`, kpi[k]); });

    /* 뭉치 허브 */
    const mcState = studio ? studio.mc_state : (job && job.status==='running' ? 'running' : 'idle');
    const hub = $('#og-hub');
    if(hub) hub.dataset.state = mcState;
    const hubSt = {running:'지휘 중', done:'지휘 완료', blocked:'확인 필요', idle:'STANDBY'}[mcState] || 'STANDBY';
    setText('#og-hub-st-t', hubSt);
    const okN = job ? Object.values(job.agents||{}).filter(a=>a.status==='ok').length : 0;
    const totN = (job && Object.keys(job.agents||{}).length) || 4;
    const confirmN = job ? Object.values(job.agents||{}).filter(a=>['ok','error','timeout','stall_timeout'].includes(a.status)).length : 0;
    const bodyChars = job ? Object.values(job.answers||{}).reduce((n,t)=>n+String(t||'').length,0) : 0;
    setText('#og-hub-resp', `${okN}/${totN} 응답`);
    setText('#og-hub-elapsed', job ? clockText(job.elapsed||0) : '00:00');
    setText('#og-hub-kind', job ? (job.kind_label || (job.kind==='exec' ? '단건 지시' : '회의')) : '대기');
    setText('#og-hub-topic', job ? (job.topic || '(제목 없음)')
      : '아직 안건이 없습니다 — 오른쪽에서 4대장에게 지시해 보세요.');
    const respChip = $('#og-hub-resp');
    if(respChip) respChip.classList.toggle('hot', !!(job && job.status==='running'));

    /* 좌·우 요약 카드 — 세션/응답은 전부 서버 값 */
    setText('#og-srv-state', on ? 'LIVE' : '대기');
    setText('#og-sess-total', srv.total != null ? srv.total : '—');
    setText('#og-sess-active', srv.active != null ? srv.active : '—');
    setText('#og-sess-kept', srv.kept != null ? srv.kept : '—');
    setText('#og-tunnel', (d && d.tunnel_url) ? '연결됨' : '대기');
    const tunEl = $('#og-tunnel');
    if(tunEl) tunEl.title = (d && d.tunnel_url) ? d.tunnel_url : '터널 주소 없음';
    const ring = $('#og-ring-fg');
    if(ring) ring.style.strokeDashoffset = String(Math.round(176*(1 - Math.min(1, okN/(totN||4)))));
    setText('#og-ring-n', `${okN}/${totN}`);
    setText('#og-resp-chars', fmtChars(bodyChars)+'자');
    const lat = job ? Object.values(job.agents||{}).map(a=>a.seconds).filter(v=>typeof v === 'number') : [];
    setText('#og-resp-avg', lat.length ? Math.round(lat.reduce((a,b)=>a+b,0)/lat.length)+'초' : '—');
    setText('#og-resp-blocked', counts.blocked||0);
    setText('#og-resp-sub', job ? (job.kind_label || (job.kind==='exec' ? '단건 지시' : '회의')) : '집계 중');

    /* 노드 4개 */
    const box = $('#og-nodes');
    const ogxSt = {};
    AGENT_KEYS.forEach(key=>{
      const node = box && box.querySelector(`.og-node[data-agent="${key}"]`); if(!node) return;
      const sinfo = (studio && studio.agents && studio.agents[key]) || {state:'idle'};
      const st = ['idle','running','done','blocked'].includes(sinfo.state) ? sinfo.state : 'idle';
      const ainfo = (d && d.agents && d.agents[key]) || {};
      const jinfo = (job && job.agents && job.agents[key]) || {};
      node.dataset.state = st;
      ogxStateFx(node, key, ogxPrev[key], st); ogxPrev[key] = st; ogxSt[key] = st;
      const link = $(`#og-path-${key}`), glow = $(`#og-glow-${key}`), packet = $(`#og-packet-${key}`);
      [link, glow, packet, $(`#og-beam-${key}`)].forEach(el=>{ if(el) el.classList.toggle('run', st==='running'); });
      setText(`.og-node[data-agent="${key}"] .og-st-t`, ORG_ST[st]);
      const secs = st==='running' ? ((job && job.elapsed) || 0)
                 : (sinfo.seconds != null ? sinfo.seconds : (jinfo.seconds != null ? jinfo.seconds : null));
      setText(`.og-node[data-agent="${key}"] .og-time`, secs != null ? clockText(secs) : '—');
      const chars = (sinfo.chars!=null ? sinfo.chars : (ainfo.chars!=null ? ainfo.chars : 0)) || 0;
      setText(`.og-node[data-agent="${key}"] .og-chars`, chars ? fmtChars(chars)+'자' : '');
      let text = '대기 — 다음 지시를 기다립니다.';
      if(st==='running') text = (job && job.topic) ? '▸ '+clip(job.topic, 120) : '작업 중 — 응답을 기다리는 중입니다.';
      else if(st==='done') text = clip(ainfo.bubble || ((job && job.answers && job.answers[key]) || ''), 140) || '응답을 마쳤습니다.';
      else if(st==='blocked') text = '! ' + (sinfo.reason || '응답 없음');
      setText(`.og-node[data-agent="${key}"] .og-task`, text);
      setText(`.og-node[data-agent="${key}"] .og-foot-t`,
        ({idle:'IDLE', running:'RUNNING', done:'DONE', blocked:'BLOCKED'})[st] + (chars ? ' · '+fmtChars(chars)+'자' : ''));
      const m = META[key] || {label:key};
      node.setAttribute('aria-label', `${m.label} ${ORG_ST[st]}` + (st==='blocked' && sinfo.reason ? ` · ${sinfo.reason}` : ''));
    });

    ogxSyncPackets(ogxSt);

    /* 처리량 스트립 */
    setText('#og-mission-topic', job
      ? `응답 ${okN}/${totN} · 본문 ${fmtChars(bodyChars)}자 · 막힘 ${counts.blocked||0}`
      : '진행 중인 안건이 없습니다.');
    setText('#og-mission-count', job ? clockText(job.elapsed||0) : '00:00');
    const fill = $('#og-mission-fill');
    if(fill) fill.style.width = Math.round(Math.max(0,Math.min(1, confirmN/(totN||4)))*100)+'%';
    const bl = $('#og-blocked'), line = studio && studio.blocked_line;
    if(bl){ bl.hidden = !line; setText('#og-blocked', line ? '⚠ '+line : ''); }

    /* 하단 라이브 티커 */
    const list = $('#og-tick-list');
    if(list){
      const last = ((d && d.timeline) || []).slice(-3).reverse();
      const sig = last.map(i=>(i.at||'')+(i.text||'')).join('|');
      if(list.dataset.sig !== sig){
        list.dataset.sig = sig;
        list.innerHTML = last.map(i=>{
          const kind = String(i.kind||'log');
          const label = ORG_TICK_KIND[kind] || kind.toUpperCase();
          return `<div class="og-tick-row k-${escapeHTML(kind)}"><time>${escapeHTML((i.clock||'').slice(0,8))}</time>`
            + `<span class="k">${escapeHTML(label)}</span>`
            + `<span class="t">${escapeHTML(i.text||'')}</span></div>`;
        }).join('') || '<div class="og-empty">아직 기록이 없습니다.</div>';
      }
    }
    ogxTickTicker();
  }


/* ===== ogx 모션 레이어 (org-command 전용) — 기존 함수 정의들 근처(예: renderOrg 아래)에 그대로 붙인다 ===== */
const OGX_DUR  = {codex:2.2, claude:2.6, gemini:2.4, grok:2.0};   // 에이전트별 패킷 속도(초)
const OGX_TRAIL = [[0.14, 2.1], [0.28, 1.5]];                     // [뒤따르는 지연(초), 반지름] — 원본 + 2개 = 3개 무리
const ogxPrev = {};                                                // 노드 직전 상태(전이 감지용)
function ogxOK(){ return !(window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches); }

/* 1회성 장식 마운트 — 멱등 */
function ogxMountStage(){
  if(!ogxOK()) return;
  const stage = $('#org-stage');
  if(stage && !$('#ogx-fx')){
    const fx = document.createElement('div');
    fx.id = 'ogx-fx'; fx.setAttribute('aria-hidden','true');
    stage.appendChild(fx);
  }
  // 패킷 복제(링크당 +2개)도 여기서 딱 한 번만 만든다
  AGENT_KEYS.forEach((key, i)=>{
    const orig = $(`#og-packet-${key}`);
    if(!orig || orig.dataset.ogx) return;
    orig.dataset.ogx = '1';
    const dur = OGX_DUR[key] || 2.4, base = i * 0.31;               // 링크마다 위상이 다르게
    const am = orig.querySelector('animateMotion');
    if(am){ am.setAttribute('dur', dur+'s'); am.setAttribute('begin', base.toFixed(2)+'s'); }
    OGX_TRAIL.forEach(([lag, r])=>{
      const c = orig.cloneNode(true);
      c.removeAttribute('id');
      c.classList.add('ogx-packet');
      c.setAttribute('r', r);
      const cam = c.querySelector('animateMotion');
      if(cam){ cam.setAttribute('dur', dur+'s'); cam.setAttribute('begin', (base+lag).toFixed(2)+'s'); }
      orig.after(c);
    });
  });
}

/* running 링크만 패킷 무리 표시 — DOM 생성 없이 클래스만 토글 */
function ogxSyncPackets(states){
  if(!ogxOK()) return;
  AGENT_KEYS.forEach(key=>{
    const orig = $(`#og-packet-${key}`); if(!orig) return;
    const run = states[key] === 'running';
    let el = orig.nextElementSibling;
    while(el && el.classList.contains('ogx-packet')){
      if(el.classList.contains('run') !== run) el.classList.toggle('run', run);
      el = el.nextElementSibling;
    }
  });
}

/* 상태 전이 1회성 연출 */
function ogxStateFx(node, key, prev, next){
  if(!ogxOK() || !prev || prev === next) return;   // 첫 렌더(prev 없음)는 연출 없음
  if(prev === 'running' && next === 'done') ogxBurst(key);
  else if(next === 'blocked') ogxRipple(node);
}
function ogxOnce(el){ el.addEventListener('animationend', e=>{ if(e.target === el) el.remove(); }, {once:false}); }
function ogxBurst(key){
  const fx = $('#ogx-fx'); if(!fx) return;
  const old = fx.querySelector(`.ogx-burst[data-k="${key}"]`); if(old) old.remove();
  const b = document.createElement('span');
  b.className = 'ogx-burst'; b.dataset.k = key;
  // 아바타 중심 = 노드 중심 x(ORG_NODE_X) − 116 + 34, y = 436 + 33
  b.style.left = (ORG_NODE_X[key] - 82) + 'px'; b.style.top = '469px';
  b.style.setProperty('--nc', (META[key] && META[key].color) || '#34d399');
  const N = 8;
  let html = '';
  for(let i=0;i<N;i++){
    const a = (i/N)*Math.PI*2 + (Math.random()-.5)*0.5, dist = 26 + Math.random()*18;
    html += `<i style="--sx:${(Math.cos(a)*dist).toFixed(1)}px;--sy:${(Math.sin(a)*dist).toFixed(1)}px;--d:${(Math.random()*90)|0}ms"></i>`;
  }
  b.innerHTML = html;
  fx.appendChild(b); ogxOnce(b);                    // 컨테이너 자체 애니메이션(가장 긴 것) 끝에 통째로 제거
}
function ogxRipple(node){
  const old = node.querySelector('.ogx-ripple'); if(old) old.remove();
  const r = document.createElement('span');
  r.className = 'ogx-ripple'; r.setAttribute('aria-hidden','true');
  node.appendChild(r); ogxOnce(r);
}

/* 티커 최신 행 플래시 — 시그니처가 바뀐 렌더에서만 */
function ogxTickTicker(){
  if(!ogxOK()) return;
  const list = $('#og-tick-list'); if(!list) return;
  const sig = list.dataset.sig || '';
  if(list.dataset.ogxSig === sig) return;
  const first = list.dataset.ogxSig == null;       // 첫 렌더는 플래시 안 함
  list.dataset.ogxSig = sig;
  if(first) return;
  const row = list.querySelector('.og-tick-row');  // reverse() 되어 있으므로 첫 행이 최신
  if(row) row.classList.add('ogx-flash');           // innerHTML 재생성 때 함께 사라지므로 제거 코드 불필요
}

/* ---------- 호출 지점 ----------
   · buildOrgNodes/buildOrgLinks 끝 → ogxMountStage()  (멱등: 장식 1회 마운트 + 패킷 복제)
   · renderOrg 노드 forEach → ogxStateFx() (전이 1회 연출) · ogxPrev 갱신
   · 노드 forEach 다음 → ogxSyncPackets() (running 링크만 패킷 무리 표시)
   · 티커 갱신 뒤 → ogxTickTicker() (최신 행 1회 플래시)
   무한 애니메이션은 전부 CSS/SMIL 담당, JS 는 클래스·1회성 요소만 다룬다.
*/

