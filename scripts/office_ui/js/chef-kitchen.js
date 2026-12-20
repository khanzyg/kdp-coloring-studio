  /* 오픈 키친 · 코어의 스냅샷만 읽는다. 활동 시간과 연결 생존 신호는 구별한다. */
  ;(()=>{
    const byId=id=>document.getElementById(id);
    const app=byId('app'), stage=document.querySelector('[data-chef-stage]');
    const teams={codex:'코덱스',claude:'클로드',gemini:'제미나이',grok:'그록'};
    const names={codex:'덱스',claude:'로두',gemini:'나이',grok:'록'};
    const agents=Object.keys(teams);
    const states={
      idle:'대기',draft:'명세 작성',approval_pending:'승인 대기',phone_ai_wait:'폰 AI 대기',
      ready:'배정 준비',queued:'순서 대기',pending:'대기',assigned:'배정',running:'조리 중',
      assembling:'조립 중',reviewing:'검수 중',done:'완료',stopped:'중단',failed:'실패',
      needs_human:'사람 확인 필요',stalled:'정체',rejected:'거절됨',expired:'만료',
      granted:'승인됨',approved:'승인됨',paused:'일시 정지',resuming:'재개 중',handed_off:'승계'
    };
    const reasons={
      slots_full:'실행 자리 부족',agent_busy:'담당자 작업 중',quota:'사용 한도 도달',
      timeout:'시간 초과',stall:'정체',stalled:'정체',task_action:'행위 승인 대기',
      review_rejected:'검수 반려',assembly_missing:'조립 결과 누락',outputs_missing:'산출물 누락',
      queue_full:'대기열 가득 참',rejected:'승인 거절',expired:'승인 만료',commit_failed:'커밋 실패'
    };
    const stopped=['failed','stopped','needs_human','stalled','paused','rejected'];
    const lookup=(table,key,fallback='—')=>Object.hasOwn(table,key)?table[key]:key || fallback;
    const status=key=>lookup(states,key);
    const taskStatus=key=>key==='rejected'?'반려':status(key);
    const team=key=>lookup(teams,key,'담당 미정');
    const array=value=>Array.isArray(value)?value:[];
    const join=(...parts)=>parts.filter(Boolean).join(' · ');
    const node=(tag,cls,text)=>{
      const el=document.createElement(tag);
      if(cls) el.className=cls;
      if(text!=null) el.textContent=text;
      return el;
    };
    function put(el,value){
      const str=String(value ?? '—');
      if(el.textContent!==str) el.textContent=str;
    }
    const set=(id,value)=>put(byId(id),value);
    const clock=new Intl.DateTimeFormat('ko-KR',{timeZone:'Asia/Seoul',hourCycle:'h23',
      hour:'2-digit',minute:'2-digit',second:'2-digit'});
    function stamp(value){
      if(!value) return null;
      const n=Number(value);
      const date=Number.isFinite(n)?new Date(n<1e11?n*1000:n):new Date(value);
      return Number.isFinite(+date)?+date:null;
    }
    function age(at){ return at?Math.max(0,Math.floor((Date.now()-at)/1000)):null; }
    function ago(sec){
      return sec<60?sec+'초':sec<3600?Math.floor(sec/60)+'분':Math.floor(sec/3600)+'시간';
    }
    function duration(record,start,end,ticking){
      const value=record?.elapsed ?? record?.elapsed_s;
      if(typeof value==='string' && value.includes(':')) return value;
      const seconds=value ?? (start && end?(end-start)/1000:ticking?age(start):null);
      if(seconds==null || !Number.isFinite(+seconds)) return '—';
      const n=Math.max(0,Math.floor(seconds)), pad=x=>String(x).padStart(2,'0');
      return (n>=3600?pad(Math.floor(n/3600))+':':'')+pad(Math.floor(n/60)%60)+':'+pad(n%60);
    }
    function execSummary(topic,max=120){
      const line=String(topic||'').replace(/\r/g,'').split('\n').map(s=>s.trim()).find(Boolean)||'';
      return line.length>max?line.slice(0,max-1)+'…':line;
    }
    function execElapsed(job){
      const started=stamp(job && job.startedAt);
      if(started) return Math.max(0,Math.floor((Date.now()-started)/1000));
      return Math.max(0,Math.floor(Number(job && job.elapsed)||0));
    }
    function execStale(){
      const at=typeof chef!=='undefined' && chef.live?Number(chef.live.at)||0:0;
      return !at || Date.now()-at>=15000;
    }
    function execMeta(job,stale){
      if(!job) return '';
      const base=job.status==='queued'
        ? join('단건 지시',job.queuePosition?'대기열 '+job.queuePosition+'번째':'순서 대기')
        : join('단건 지시','경과 '+duration({elapsed:execElapsed(job)}));
      return stale?base+' · 갱신 지연':base;
    }

    let view, decision, timer;
    const stations=new Map(), orders=new Map(), motions=new Set();
    const reduced=window.matchMedia?.('(prefers-reduced-motion: reduce)');
    function motionMode(){
      if(app.dataset.motion==='off') return 'off';
      if(reduced?.matches || app.dataset.motion==='low') return 'low';
      return app.dataset.motion==='full'?'full':'off';
    }
    const full=()=>motionMode()==='full' && !document.hidden && !stage.hidden;
    // 일회성 배정·승계 이동 220ms, 고용 8px·완료 페이드 180ms, 반려 ±3도.
    // 조리 중 빛은 CSS가 맡고 저감·꺼짐에서는 이동하지 않는다.
    function animate(el,frames,ms=180,cleanup){
      if(!full() || !el?.animate){ cleanup?.(); return; }
      const motion=el.animate(frames,{duration:ms,easing:'cubic-bezier(0.23,1,0.32,1)'});
      motions.add(motion);
      motion.onfinish=motion.oncancel=()=>{ motions.delete(motion); cleanup?.(); };
    }
    function cancelMotion(){ for(const motion of motions) motion.cancel(); }
    function fly(from,to,label){
      if(full() && from && to) view.flights.push({from,to,label});
    }
    function flushLayout(){
      // 좌표와 스크롤 높이를 모두 읽은 뒤 쓰기 시작한다.
      const scroll=view.scroll.map(el=>[el,el.scrollHeight]);
      const flights=view.flights.map(({from,to,label})=>({
        a:from.getBoundingClientRect(),b:to.getBoundingClientRect(),label
      }));
      const s=flights.length?stage.getBoundingClientRect():null;
      const x=s && stage.offsetWidth/s.width, y=s && stage.offsetHeight/s.height;
      const left=s && stage.scrollLeft, top=s && stage.scrollTop;
      for(const [el,height] of scroll) el.scrollTop=height;
      if(!s?.width || !s.height) return;
      for(const {a,b,label} of flights){
        if(!a.width || !b.width) continue;
        const chip=node('span','ck-flight',label);
        chip.setAttribute('aria-hidden','true');
        chip.style.left=((a.left-s.left)*x+left)+'px';
        chip.style.top=((a.top-s.top)*y+top)+'px';
        stage.append(chip);
        animate(chip,[{transform:'translate(0,0)',opacity:1},
          {transform:'translate('+((b.left-a.left)*x)+'px,'+((b.top-a.top)*y)+'px)',opacity:0}],220,()=>chip.remove());
      }
    }

    function renderSteps(job,tasks,spec){
      const phase=job?.phase, state=job?.status, count=tasks.length;
      const complete=tasks.filter(t=>t.status==='done').length;
      const last=['assemble','review','done'].includes(phase) || ['assembling','reviewing','done'].includes(state)
        || tasks.some(t=>['assemble','review'].includes(t.phase) && t.status==='running');
      const cooking=phase==='work' || state==='running' || tasks.some(t=>t.attempt_no || t.status==='running');
      const step=!job?0:last?4:cooking?3:count && !['draft','phone_ai_wait','approval_pending'].includes(state)?2:1;
      const phaseState=key=>{
        if(key==='review' && (job?.unreviewed || view.snapshot?.unreviewed)) return '미실시';
        const rows=tasks.filter(t=>t.phase===key);
        if(!rows.length) return '없음';
        if(rows.every(t=>t.status==='done')) return '완료';
        if(rows.some(t=>t.status==='failed')) return '실패';
        if(rows.some(t=>t.status==='running')) return '진행';
        if(rows.some(t=>t.status==='stopped')) return '중단';
        return '대기';
      };
      const labels=[
        spec?status(spec.status):step===1?status(state):'—',
        '계획 '+count+'건','완료 '+complete+' / 전체 '+count,
        '조립 '+phaseState('assemble')+' · 검수 '+phaseState('review')
      ];
      for(const el of byId('ck-steps').children){
        const i=Number(el.dataset.step);
        const selected=i===step && state!=='done';
        el.dataset.state=i<step || state==='done'?'done':selected?stopped.includes(state)?'stopped':'active':'idle';
        if(selected) el.setAttribute('aria-current','step');
        else el.removeAttribute('aria-current');
        put(el.querySelector('small'),job?labels[i-1]:'—');
      }
      set('ck-job-title',job?.title || job?.job_id || '작업을 기다리는 중');
      set('ck-job-status',state==='done' && (job.unreviewed || view.snapshot.unreviewed)?'완료 · 미검수':status(state || 'idle'));
      byId('ck-job-status').dataset.status=state || 'idle';
      stage.dataset.job=state || 'idle';
      set('ck-dag-count',count);
    }

    function createOrder(taskId){
      const item=node('article','ck-order'), button=node('button','ck-order-open');
      item.dataset.taskId=taskId;
      button.type='button';
      const title=node('strong','ck-title'), chip=node('span','ck-chip');
      button.append(node('span','ck-task-id','#'+taskId),title,chip);
      const meta=node('p','ck-meta'), scope=node('p','ck-scope'), details=node('details'), criteria=node('p');
      details.append(node('summary','','완료 기준'),criteria);
      item.append(button,meta,scope,details);
      item.addEventListener('click',e=>{
        if(!e.target.closest('details')) window.dispatchEvent(new CustomEvent('chef:filter',{detail:{taskId}}));
      });
      return {item,button,title,chip,meta,scope,criteria};
    }
    function renderOrders(tasks){
      const list=byId('ck-dag-list');
      for(const [id,row] of orders){
        if(!view.tasks.has(id)){ row.item.remove(); orders.delete(id); }
      }
      if(!tasks.length){
        if(!list.childElementCount) list.append(node('p','ck-empty',view.id?'아직 분배된 파트가 없습니다':'배정된 파트 없음'));
        return;
      }
      list.querySelector('.ck-empty')?.remove();
      tasks.forEach((task,i)=>{
        const id=task.task_id, row=orders.get(id) || createOrder(id);
        orders.set(id,row);
        if(list.children[i]!==row.item) list.insertBefore(row.item,list.children[i] || null);
        row.item.dataset.status=task.status;
        row.button.setAttribute('aria-label','#'+id+' '+task.title+' · 톡방에서 보기');
        put(row.title,task.title);
        put(row.chip,taskStatus(task.status));
        const previous=view.previous?.get(id);
        const rejected=(task.status==='rejected' && previous?.status!=='rejected') ||
          (task.status==='failed' && task.reason==='review_rejected' &&
            (previous?.status!=='failed' || previous.reason!==task.reason));
        if(view.previous && (rejected || view.rejected.has(id))) shake(row.item);
        put(row.meta,join('담당 '+team(task.agent),task.model || '모델 미제공'));
        const deps=task.depends_on, paths=task.write_scope;
        put(row.scope,join(Array.isArray(deps)?deps.length?'← '+deps.join(', '):'의존 없음':'의존 미제공',
          Array.isArray(paths)?'쓰기 '+paths.length+'곳':'쓰기 범위 미제공'));
        const criteria=task.done_criteria;
        const rule=(Array.isArray(criteria)?criteria.join(' · '):criteria) ||
          (criteria==null?'완료 기준 미제공':'지정된 기준 없음');
        const seconds=task.timeout_s;
        const limits=join(seconds>0 && '제한 시간 '+(seconds%60?seconds+'초':seconds/60+'분'),
          task.max_attempts>0 && '최대 '+task.max_attempts+'회 시도');
        put(row.criteria,limits?rule+'\n'+limits:rule);
      });
    }

    const captions={
      'job.created':'작업 접수','job.delegation':'승인 위임','plan.received':'명세 접수',
      'job.started':'조리 시작','job.queued':'대기열 등록','queue.position':'대기 순서 변경',
      'job.assembling':'플레이팅 · 조립 시작','job.reviewing':'검수 시작','job.done':'작업 완료',
      'job.resumed':'작업 재개','job.stopped':'작업 중단','job.failed':'작업 실패',
      'job.needs_human':'사람 확인 필요','job.unverified':'검증 보류',
      'job.completed_with_unread':'읽지 않은 지시가 남은 채 완료',
      'task.assigned':'배정','task.hired':'고용','worker.hired':'고용','task.started':'조리 시작',
      'task.progress':'진행','task.notice':'진척 확인 필요','task.stalled':'정체 감지',
      'task.checkpoint':'이어갈 위치 저장','task.retry':'다시 시도','task.failed':'조리 실패',
      'task.done':'완료 · 결과 전달','task.delivered':'결과 전달','task.model':'부하 모델 관측','task.rejected':'반려',
      'task.handed_off':'승계','review.rejected':'검수 반려','review.passed':'검수 통과',
      'attempt.stale':'이전 시도 응답 제외','approval.pending':'승인 요청','approval.granted':'승인됨',
      'approval.auto_granted':'자동 승인됨','approval.rejected':'거절됨','approval.expired':'승인 만료',
      'phone_ai.invited':'폰 AI 초대','phone_ai.joined':'폰 AI 입장','phone_ai.timeout':'폰 AI 대기 만료',
      'chat.user':'사용자 지시','chat.external':'외부 호출자 메시지','chat.agent':'담당자 답변',
      'chat.instruction.queued':'다음 시도에 전달할 지시 접수','media.registered':'미디어 등록'
    };
    function eventRow(raw){
      const p=raw.payload || {}, type=raw.event_type || raw.type;
      const id=raw.task_id || p.task_id, task=view.tasks.get(id);
      const agent=p.agent || raw.agent || p.to_agent || task?.agent;
      const previous=p.previous_agent || raw.previous_agent;
      const at=stamp(raw.server_time ?? raw.ts ?? raw.created_at ?? raw.timestamp);
      const key=String(raw.event_id ?? raw.sequence ?? JSON.stringify([at,type,id,raw.attempt_id,p.signal || raw.signal]));
      const reason=lookup(reasons,p.reason || raw.reason,'');
      const who=type==='task.handed_off' && previous?team(previous)+' → '+team(agent):agent?team(agent):'';
      const signal=lookup({file:'파일 변경',stdout:'출력 수신'},p.signal || raw.signal,'');
      const detail=type==='task.progress'?p.message || p.text || signal:p.summary || p.message;
      const caption=lookup(captions,type,'');
      const label=join(who,id?'#'+id+' '+(task?.title || ''):'',caption,detail,reason);
      return {key,type,id,agent,at,label,attempt:raw.attempt_id,reason:p.reason || raw.reason};
    }
    function syncList(list,rows,empty){
      const before=new Map([...list.children].map(li=>[li.dataset.key,li]));
      const bottom=view.bottom.has(list);
      const fresh=new Set(rows.map(row=>row.key));
      for(const [key,li] of before) if(!fresh.has(key) && (key || rows.length || !empty)) li.remove();
      let added=false;
      for(const row of rows){
        let li=before.get(row.key);
        if(!li){
          li=node('li');
          li.dataset.key=row.key;
          li.dataset.type=row.type;
          li.append(node('time'),node('span'));
          list.append(li);
          added=true;
        }
        put(li.firstChild,row.summary?'최근 상태':row.at?clock.format(row.at):'—');
        put(li.lastChild,row.count>1?row.label+' ×'+row.count:row.label);
      }
      if(!rows.length && empty){
        if(!list.firstChild) list.append(node('li','ck-empty',empty));
        else put(list.firstChild,empty);
      }
      if(added && bottom) view.scroll.push(list);
    }
    function renderEvents(snapshot,tasks){
      const rows=array(snapshot?.events).slice(-300)
        .filter(e=>e && view.id && (!e.job_id || e.job_id===view.id) && (e.event_type || e.type)!=='chat.read').map(eventRow);
      const unique=new Map(), handoffs=[];
      view.lastByTask=new Map();
      view.latest=rows.at(-1);
      view.start=new Map();
      for(const row of rows){
        if(unique.has(row.key)) continue;
        if(row.type==='task.handed_off') handoffs.push(row);
        if(row.type==='task.started') view.start.set(row.id,row);
        if(row.id) view.lastByTask.set(row.id,row);
        unique.set(row.key,row);
      }
      const events=[...unique.values()];
      const recent=events.slice(-40);
      view.newEvents=new Set(recent.filter(e=>view.eventKeys && !view.eventKeys.has(e.key)).map(e=>e.key));
      view.rejected=new Set(recent.filter(e=>view.newEvents.has(e.key) && (e.type==='task.rejected' ||
        (e.type==='task.failed' && e.reason==='review_rejected'))).map(e=>e.id));
      view.eventKeys=new Set(unique.keys());
      const grouped=[];
      for(const row of events){
        const previous=grouped.at(-1);
        if(previous?.label===row.label && previous.at!=null && row.at!=null &&
           row.at>=previous.at && row.at-previous.at<=3000){
          previous.count++;
          previous.at=row.at;
        }else{
          grouped.push({...row,count:1});
        }
      }
      let feed=grouped.slice(-40);
      // STEP 1 /state에는 이벤트 배열이 없다. 과제별 상태는 시각 없는 요약으로만 표시한다.
      if(!rows.length){
        feed=tasks.filter(t=>typeof t.last_event==='string' && t.last_event).slice(-40).map(t=>{
          const row=eventRow({task_id:t.task_id,event_type:t.last_event});
          return {...row,key:'summary-'+t.task_id,summary:true};
        });
      }
      syncList(byId('ck-feed-list'),feed,view.id?'수신한 이벤트 없음':'이벤트 대기');
      syncList(byId('ck-textfeed'),feed.slice(-3),view.id?'수신한 이벤트 없음':'아직 기록이 없습니다');
      syncList(byId('ck-handoffs'),handoffs.slice(-3));
      view.handoff=handoffs.at(-1);
      set('ck-tick',view.latest?.at?'마지막 이벤트 '+clock.format(view.latest.at):view.id?'이벤트 시각 미수신':'—');
      const note=stage.querySelector('.ck-feed summary small');
      if(note) put(note,!rows.length && view.id?'이벤트 미수신':'실제 이벤트만');
    }

    function createStation(agent){
      const item=node('article','ck-station'), header=node('header'), chip=node('span','ck-chip');
      const model=node('p','ck-model'), current=node('strong','ck-current'), meta=node('p','ck-meta');
      const idle=node('p','ck-idle','다음 배정을 기다리는 중');
      const crew=node('ul','ck-crew'), plate=node('span','ck-plate','✓');
      item.dataset.agent=agent;
      header.append(node('strong','ck-name',team(agent)),chip);
      plate.setAttribute('aria-label','완료');
      item.append(header,model,current,meta,idle,crew,plate);
      byId('ck-stations').append(item);
      return {item,chip,model,current,meta,idle,crew,plate};
    }
    function renderCrew(station,tasks){
      const target=station.crew;
      const live=new Set();
      for(const task of tasks){
        const id=task.task_id, key=JSON.stringify([id,task.agent,task.attempt_id || task.attempt_no]);
        const finished=['done','failed'].includes(task.status);
        if(!finished && task.status!=='running') continue;
        let li=view.employees.get(key);
        // 최초 화면의 과거 완료 내역을 재고용하지 않는다.
        if(finished && !li) continue;
        live.add(key);
        if(!li){
          li=node('li','ck-emp');
          li.dataset.taskId=id;
          view.employees.set(key,li);
          target.append(li);
          if(!finished) animate(li,[{transform:'translateY(8px)',opacity:0},{transform:'translateY(0)',opacity:1}]);
        }
        const prev=li.dataset.state;
        li.dataset.state=task.status;
        // 대장이 고용한 부하가 쓴 모델(실행 로그에서 관측)을 함께 적는다.
        const seen=array(task.observed_models);
        put(li,join(task.model || '모델 미제공',seen.length?'관측 '+seen.join(' · '):'',task.title,taskStatus(task.status)));
        if(finished && prev!==task.status){
          const owner=view;
          clearTimeout(li.retireTimer);
          li.retireTimer=setTimeout(()=>{
            if(owner!==view || view.employees.get(key)!==li || li.dataset.state!==task.status) return;
            li.remove();
            view.employees.delete(key);
          },6000);
        }
      }
      for(const [key,li] of view.employees){
        if(li.parentNode===target && !live.has(key)){
          clearTimeout(li.retireTimer);
          li.remove();
          view.employees.delete(key);
        }
      }
    }
    function renderStations(tasks,prev){
      const execMap=typeof chefExecForAgent==='function'?chefExecForAgent(typeof chefExecJobs==='function'?chefExecJobs():[]):{};
      for(const agent of agents){
        const station=stations.get(agent) || createStation(agent);
        stations.set(agent,station);
        const rows=tasks.filter(t=>t.agent===agent);
        const current=rows.find(t=>t.status==='running') || rows.find(t=>t.status==='failed') ||
          rows.find(t=>t.status==='pending') || rows.at(-1);
        const state=current?.status || 'idle';
        const exec=execMap[agent];
        if(exec && !(current && current.status==='running')){
          const running=exec.status==='running';
          station.task=current;
          station.exec=exec;
          station.item.dataset.state=running?'running':'queued';
          station.item.dataset.exec=running?'running':'queued';
          put(station.chip,(running?'▶ 단건 조리 중 · ':'○ 단건 대기 · ')+exec.callerName);
          station.model.hidden=true; put(station.model,'');
          station.current.hidden=false; put(station.current,execSummary(exec.topic)||'단건 지시');
          const execOld=execStale();
          station.meta.hidden=false; put(station.meta,execMeta(exec,execOld)); station.meta.dataset.stale=String(execOld);
          station.idle.hidden=true;
          station.crew.hidden=true;
          station.plate.hidden=true;
          station.start=stamp(exec.startedAt); station.activity=null;
          continue;
        }
        station.exec=null;
        if(station.item.dataset.exec) delete station.item.dataset.exec;
        station.crew.hidden=false;
        station.task=current;
        station.item.dataset.state=state;
        put(station.chip,taskStatus(state));
        station.model.hidden=station.current.hidden=station.meta.hidden=!current;
        station.idle.hidden=!!current;
        const observed=array(current?.observed_models);
        put(station.model,current?(observed.length?observed.join(' · '):current.model || '모델 미제공'):'');
        put(station.current,current?.title || '');
        renderCrew(station,rows);
        const event=view.lastByTask.get(current?.task_id);
        const started=view.start.get(current?.task_id);
        const sameAttempt=row=>row && (!row.attempt || !current?.attempt_id || row.attempt===current.attempt_id);
        station.start=stamp(current?.started_at) || (sameAttempt(started)?started.at:null);
        station.activity=stamp(current?.last_activity_at) || (sameAttempt(event)?event.at:null);
        station.plate.hidden=state!=='done';
        if(!prev || !current) continue;
        const was=prev.get(current.task_id);
        if(((state==='running' || state==='assigned') && (was?.status!==state || was?.agent!==agent)) ||
           (event?.type==='task.assigned' && view.newEvents.has(event.key))){
          fly(orders.get(current.task_id)?.item,station.item,'#'+current.task_id+' '+current.title);
        }
        if(state==='done' && was?.status!==state) animate(station.plate,[{opacity:0},{opacity:1}]);
        if(state==='failed' && was?.status!==state) shake(station.item);
      }
    }
    function shake(item){
      animate(item,[0,-3,3,-3,0].map(deg=>({transform:'rotate('+deg+'deg)'})),220);
    }
    function renderChef(job,prevHandoff){
      const lead=job?.chef, primary=lead?.primary || job?.chef_name || (typeof lead==='string' && lead) || 'codex';
      const current=lead?.current || lead?.agent || primary;
      set('ck-chef-name',lookup(names,current));
      const observed=array(lead?.observed);
      set('ck-chef-model',observed.length?observed.join(' · '):(lead?.model || job?.chef_model || '모델 미제공'));
      byId('ck-chef').title=lead || job?.chef_name?'작업 총괄셰프':'총괄셰프 기본 설정';
      const list=byId('ck-reserve'), handoff=view.handoff;
      const backups=[...new Set([...array(lead?.backups),...agents])].filter(a=>a!==primary).slice(0,3);
      const active=handoff?.agent || current;
      for(const [i,agent] of backups.entries()){
        const badge=list.children[i] || node('span');
        badge.dataset.agent=agent;
        badge.dataset.state=active===agent?'active':'idle';
        put(badge,lookup(names,agent));
        if(!badge.parentNode) list.append(badge);
        if(agent===handoff?.agent && prevHandoff!==undefined && prevHandoff!==handoff.key)
          fly(stage.querySelector('.ck-badge'),badge,'승계 · '+lookup(names,agent));
      }
    }

    function tick(){
      const {job,latest}=view;
      if(!byId('ck-phone-panel')?.hidden) renderPhone();
      const sse=view.snapshot?.sse || (typeof chef!=='undefined' && chef.sse);
      const seconds=age(latest?.at);
      const ended=job && (job.status==='done' || stopped.includes(job.status));
      const stale=['running','assembling','reviewing'].includes(job?.status) && seconds>=120;
      const life=byId('ck-chef-life');
      life.dataset.stale=String(stale);
      byId('ck-chef').dataset.stale=String(stale);
      put(life,seconds==null?job?'활동 시각 미수신':'대기':ago(seconds)+(stale?' 무응답':' 전 활동'));
      const end=stamp(job?.ended_at || job?.finished_at) || (ended?latest?.at:null);
      set('ck-job-elapsed',duration(job,stamp(job?.started_at || job?.created_at),end,!ended));
      const live=byId('ck-live');
      live.dataset.state=sse?.ok?'on':sse?.poll?'poll':'off';
      put(live,sse?.ok?'실시간 연결':sse?.poll?'주기 조회':sse?.failed?'연결 끊김':job?'이벤트 대기':'작업 대기');
      for(const station of stations.values()){
        if(station.exec){
          const execOld=execStale();
          put(station.meta,execMeta(station.exec,execOld));
          station.meta.dataset.stale=String(execOld);
          continue;
        }
        const task=station.task;
        if(!task){ put(station.meta,''); continue; }
        const running=task.status==='running', last=age(station.activity);
        const elapsed=duration(task,station.start,stamp(task.finished_at) || (!running?station.activity:null),running);
        const waiting=!task.attempt_no && !station.start && last==null && task.status==='pending';
        put(station.meta,waiting?'시작 전':join('시도 '+(task.attempt_no ?? '—')+'회','경과 '+elapsed,
          last==null?'활동 시각 미수신':ago(last)+' 전 활동'));
        station.meta.dataset.stale=String(running && last>=120);
      }
    }
    function renderBottom(snapshot,job,tasks){
      const queue=snapshot?.queue, position=queue?.queue_position ?? job?.queue_position;
      const base=queue?.length ?? snapshot?.health?.queue ?? (typeof chef!=='undefined'?chef.health?.queue:null);
      const counts=typeof chefExecCounts==='function'?chefExecCounts():{running:0,queued:0};
      const count=base==null?(counts.queued||null):(base||0)+counts.queued;
      const reason=lookup(reasons,queue?.reason || job?.reason,'');
      set('ck-queue',join(counts.running?'단건 실행 '+counts.running+'건':'',
        position>0?'대기열 '+position+'번째'+(count!=null?' / '+count+'건':''):
        count==null?'대기열 —':count?'대기열 '+count+'건':'대기열 없음',reason));
      const warnings=[];
      if(job?.status==='needs_human' || view.latest?.type==='job.needs_human') warnings.push('사람 확인 필요');
      if(job?.status==='stalled' || view.latest?.type==='task.stalled' || tasks.some(t=>{
        const type=view.lastByTask.get(t.task_id)?.type || t.last_event;
        return t.status==='stalled' || t.status==='running' && ['task.notice','task.stalled'].includes(type);
      })) warnings.push('정체 확인');
      if(view.handoff) warnings.push('승계 · '+team(view.handoff.agent));
      else if(tasks.some(t=>t.last_event==='task.handed_off')) warnings.push('담당 승계');
      if(job?.status==='failed') warnings.push('작업 실패');
      set('ck-warn',warnings.join(' · '));
    }

    const panel=byId('ck-approve'), grant=byId('ap-grant'), reject=byId('ap-reject');
    function showDecision(){
      const d=decision;
      panel.hidden=!d;
      grant.disabled=reject.disabled=!d || d.busy || d.closed;
      if(!d){ set('ap-state',''); return; }
      const a=d.request;
      const kind=lookup({step1_spec:'작업 명세',task_action:'과제 행위'},a.kind,'작업');
      const action=a.payload?.action_type;
      set('ap-title',join(kind+' 승인 요청',action));
      byId('ap-risk').dataset.risk=a.risk || '';
      set('ap-risk','위험도 '+lookup({normal:'보통',high:'높음',low:'낮음',critical:'매우 높음'},a.risk,'미제공'));
      set('ap-summary',a.summary || '요약 미제공');
      const detail=typeof a.detail==='object'?JSON.stringify(a.detail,null,2):a.detail;
      const scope=array(a.payload?.write_scope);
      set('ap-detail',[detail,scope.length?'쓰기 범위\n'+scope.join('\n'):'',
        ...array(a.tasks).map(t=>join('#'+t.task_id,t.title,team(t.assignee?.agent),t.assignee?.model,
          array(t.write_scope).join(', ')))].filter(Boolean).join('\n') || '상세 미제공');
      set('ap-state',d.busy?'처리 중…':d.message || '결정 대기');
    }
    function outcome(a,conflict){
      const channel=lookup({pc:'PC',phone:'폰',auto:'자동'},a?.channel,'');
      const value=a?.status && a.status!=='pending'?status(a.status):'현재 상태 확인 중';
      if(a?.status==='expired') return '승인 기한 만료';
      return conflict?join(channel==='PC'?'PC에서 이미 결정됨':'폰에서 이미 결정됨',value):join(value,channel);
    }
    function renderApproval(job,approvals){
      const selected=job?.approval_id;
      const request=approvals.find(a=>a.status==='pending' && a.approval_id && (!selected || a.approval_id===selected));
      if(request && request.approval_id!==decision?.id){
        panel.querySelector('details').open=false;
        decision={id:request.approval_id,request,busy:false,closed:false,keys:{}};
      }
      if(decision){
        const current=approvals.find(a=>a.approval_id===decision.id);
        if(current && current.status!=='pending'){
          decision.closed=true;
          decision.message=outcome(current,decision.conflict || current.channel==='phone');
          decision.result=current;
        }else if(request){
          decision.request=request;
        }else{
          decision=null;
        }
      }
      showDecision();
    }
    async function decide(action){
      const d=decision, owner=view;
      if(!owner.id || !d || d.busy || d.closed || stage.hidden) return;
      d.busy=true;
      showDecision();
      try{
        // 재시도는 같은 승인·같은 결정의 키를 재사용한다. 전환된 작업에 결과를 쓰지 않는다.
        d.keys[action] ??= crypto.randomUUID?.() || crypto.getRandomValues(new Uint32Array(4)).join('-');
        const result=await chefApi('/api/chef/jobs/'+encodeURIComponent(owner.id)+'/'+action,{
          method:'POST',body:JSON.stringify({approval_id:d.id,idempotency_key:d.keys[action]}),
          signal:AbortSignal.timeout?.(15000)
        });
        if(view!==owner || decision!==d) return;
        if(!result?.ok) throw result || new Error('승인 응답을 확인하지 못했습니다.');
        const record=result.approval || result;
        d.closed=true;
        d.message=outcome({status:record.status || (action==='approve'?'granted':'rejected'),channel:record.channel || 'pc'});
        if(action==='reject') shake(panel);
      }catch(error){
        if(view!==owner || decision!==d) return;
        if(error.code==='already_decided'){
          d.closed=d.conflict=true;
          d.message=outcome(error.current || error.approval || d.result,true);
        }else if(!d.closed) d.message=error.message || '전송 실패 · 다시 시도하세요';
      }finally{
        if(view===owner && decision===d){ d.busy=false; showDecision(); }
      }
    }
    grant.addEventListener('click',()=>decide('approve'));
    reject.addEventListener('click',()=>decide('reject'));

    /* 폰 AI 입장 대기 — 예전에는 라벨만 있고 조작이 없어 90초 뒤 작업이 멈춰 있었다. */
    const phonePanel=byId('ck-phone-panel');
    const phoneNames={mungchi:'뭉치',molkang:'몰캉이',both:'뭉치·몰캉이'};
    function phoneInfo(){
      const job=view?.job;
      return {job, phone:job?.phone_ai || view?.snapshot?.phone_ai || {}};
    }
    function phoneAct(body){
      const job=view?.job;
      const note=byId('ck-phone-msg');
      if(!job?.job_id) return;
      note.textContent='전송 중…';
      chefPost('/api/chef/jobs/'+encodeURIComponent(job.job_id)+'/phone-ai',body).then(res=>{
        if(!res.ok){
          note.textContent=res.code==='already_decided'
            ? join('이미 폰 AI 대기가 끝났습니다',status(res.current?.status || job.status))
            : (res.message || '전송하지 못했습니다.');
          if(res.code==='already_decided') refreshChefState();
          return;
        }
        note.textContent='반영됨';
        refreshChefState();
      });
    }
    function renderPhone(){
      if(!phonePanel) return;
      const {job,phone}=phoneInfo();
      const waiting=job?.status==='phone_ai_wait';
      phonePanel.hidden=!waiting;
      if(!waiting) return;
      const option=phone.option || 'none';
      // 폰·PC 시계 차이를 피하려고 서버가 준 남은 초로 기준을 잡고 1초씩 줄인다.
      const deadline=stamp(phone.deadline);
      const skew=Number.isFinite(view.snapshot?.server_now)?view.snapshot.server_now*1000-Date.now():0;
      let left=null;
      if(Number.isFinite(phone.remaining_s)){
        if(view.phoneBase!==phone.remaining_s || view.phoneJob!==job?.job_id){
          view.phoneBase=phone.remaining_s;
          view.phoneAt=Date.now();
          view.phoneJob=job?.job_id;
        }
        left=Math.max(0,Math.ceil(view.phoneBase-(Date.now()-view.phoneAt)/1000));
      }else if(deadline){
        left=Math.max(0,Math.ceil((deadline-(Date.now()+skew))/1000));
      }
      const timedOut=Boolean(phone.timed_out) || left===0;
      const joinedBy=array(phone.joined_by);
      put(byId('ck-phone-clock'),left==null?'—':timedOut?'시간 지남':left+'초');
      put(byId('ck-phone-state'),timedOut
        ? '입장 시간이 지났습니다 — 계속 기다리거나 단독으로 진행하세요.'
        : join((phoneNames[option]||'폰 AI')+' 입장을 기다립니다', joinedBy.length?'입장 '+joinedBy.map(n=>phoneNames[n]||n).join(', '):''));
      const joinBtn=byId('ck-phone-join'), join2=byId('ck-phone-join2');
      const canJoin=!timedOut && option!=='none';
      joinBtn.hidden=!canJoin || joinedBy.includes('mungchi');
      join2.hidden=!canJoin || option!=='both' || joinedBy.includes('molkang');
      put(joinBtn, option==='molkang'?'몰캉이 입장':'뭉치 입장');
      byId('ck-phone-wait').hidden=!timedOut;
      byId('ck-phone-alone').hidden=!timedOut;
    }
    byId('ck-phone-join')?.addEventListener('click',()=>{
      const {phone}=phoneInfo();
      phoneAct({joined:true, who:phone.option==='molkang'?'molkang':'mungchi'});
    });
    byId('ck-phone-join2')?.addEventListener('click',()=>phoneAct({joined:true, who:'molkang'}));
    byId('ck-phone-wait')?.addEventListener('click',()=>phoneAct(
      {decision:'wait', idempotency_key:'pw-'+tpUuidSafe()}));
    byId('ck-phone-alone')?.addEventListener('click',()=>phoneAct(
      {decision:'start_without', idempotency_key:'pa-'+tpUuidSafe()}));
    function tpUuidSafe(){
      try{ return crypto.randomUUID?.() || String(Date.now())+Math.random().toString(16).slice(2); }
      catch(e){ return String(Date.now()); }
    }

    /* 인라인 마크다운 — **굵게**, `코드`, [이름](주소) 만 안전한 DOM 노드로 바꾼다.
       http(s) 주소는 새 탭 링크로, file://·상대 주소는 파일 배지로 보여 준다. */
    function inlineMd(text, root){
      const src=String(text || '');
      const pattern=/\*\*([^*]+)\*\*|`([^`]+)`|\[([^\]]+)\]\(((?:[^()\s]|\([^()\s]*\))*)\)?/g;
      let last=0, m;
      const push=s=>{ if(s) root.append(document.createTextNode(s)); };
      while((m=pattern.exec(src))){
        push(src.slice(last,m.index));
        if(m[1]!=null) root.append(node('strong','',m[1]));
        else if(m[2]!=null) root.append(node('code','',m[2]));
        else{
          const label=m[3], url=m[4] || '';
          // 700자에서 잘린 주소는 링크로 만들지 않는다 — 괄호까지 온 http(s) 주소만 새 탭 링크.
          const closed=src[m.index+m[0].length-1]===')';
          if(/^https?:\/\//i.test(url)){
            if(closed){
              const a=node('a','ck-link',label);
              a.href=url; a.target='_blank'; a.rel='noopener noreferrer';
              root.append(a);
            }else{
              push(m[0]);
            }
          }else{
            const badge=node('span','ck-file','📎 '+label);
            badge.title=url || label;
            root.append(badge);
          }
        }
        last=pattern.lastIndex;
      }
      push(src.slice(last));
      return root;
    }
    /* 출동 결과의 700자 요약을 제목·번호 목록·굵게·코드·링크로 나눠 읽기 쉽게 그린다. */
    function renderMarkdown(text){
      const frag=document.createDocumentFragment();
      let list=null, listTag='';
      const flush=()=>{ if(list){ frag.append(list); list=null; listTag=''; } };
      for(const raw of String(text || '').replace(/\r\n?/g,'\n').split('\n')){
        const line=raw.trim();
        if(!line){ flush(); continue; }
        let m;
        if((m=/^#+\s+(.*)$/.exec(line))){
          flush();
          const h=node('h4','ck-md-h');
          inlineMd(m[1],h);
          frag.append(h);
          continue;
        }
        if((m=/^\*\*([^*]+?)\*\*\s*(.*)$/.exec(line))){
          flush();
          const h=node('h4','ck-md-h');
          h.append(node('span','ck-md-h-t',m[1]));
          if(m[2]) inlineMd(' '+m[2],h);
          frag.append(h);
          continue;
        }
        if((m=/^(\d+)[.)]\s+(.+)$/.exec(line))){
          if(!list || listTag!=='ol'){ flush(); list=document.createElement('ol'); listTag='ol'; list.className='ck-md-list'; }
          const li=document.createElement('li');
          li.append(node('span','ck-md-n',m[1]));
          const body=node('span','ck-md-t');
          inlineMd(m[2],body);
          li.append(body);
          list.append(li);
          continue;
        }
        if((m=/^[-*•]\s+(.+)$/.exec(line))){
          if(!list || listTag!=='ul'){ flush(); list=document.createElement('ul'); listTag='ul'; list.className='ck-md-list ck-md-ul'; }
          const li=document.createElement('li');
          inlineMd(m[1],li);
          list.append(li);
          continue;
        }
        flush();
        const p=node('p','ck-md-p');
        inlineMd(line,p);
        frag.append(p);
      }
      flush();
      return frag;
    }
    /* 출동 결과 — 시도 폴더에만 있는 답변 요약을 화면에 보여 준다. */
    function renderResults(tasks){
      const box=byId('ck-results'), list=byId('ck-results-list');
      if(!box || !list) return;
      const rows=tasks.filter(t=>t.output_summary);
      box.hidden=!rows.length;
      if(!rows.length){ list.replaceChildren(); return; }
      const note=byId('ck-results-note');
      if(note) put(note,rows.some(t=>String(t.output_summary).length>=700)
        ? '시도 로그의 앞 700자 요약 · 전문은 시도 로그' : '시도 로그의 요약');
      list.replaceChildren(...rows.map(t=>{
        const li=node('li','ck-result');
        const head=node('div','ck-result-head');
        head.append(node('span','ck-result-id','#'+t.task_id),node('strong','ck-result-title',t.title || ''));
        const meta=join(team(t.agent),t.model || array(t.observed_models).join(' · '));
        if(meta) head.append(node('span','ck-result-meta',meta));
        const body=node('div','ck-result-body');
        body.append(renderMarkdown(t.output_summary));
        li.append(head,body);
        return li;
      }));
    }

    function startTimer(){
      if(timer) return;
      if((view && view.id) || (typeof chef!=='undefined' && chef.mode==='chef')) timer=setInterval(tick,1000);
    }
    function reset(id){
      clearInterval(timer);
      timer=null;
      cancelMotion();
      if(view) for(const li of view.employees.values()) clearTimeout(li.retireTimer);
      for(const station of stations.values()) station.crew.replaceChildren();
      orders.clear();
      for(const key of ['ck-dag-list','ck-feed-list','ck-textfeed','ck-handoffs']) byId(key).replaceChildren();
      view={id,employees:new Map()};
      decision=null;
      startTimer();
    }
    function render(snapshot){
      const job=snapshot?.job, id=job?.job_id || null;
      if(!view || id!==view.id) reset(id);
      startTimer();
      const prev=view.tasks, prevHandoff=prev?view.handoff?.key || null:undefined;
      view.previous=prev;
      view.flights=[];
      view.scroll=[];
      view.bottom=new Set(['ck-feed-list','ck-textfeed','ck-handoffs'].map(byId)
        .filter(el=>el.scrollHeight-el.scrollTop-el.clientHeight<=4));
      view.job=job;
      view.snapshot=snapshot;
      const approvals=id?array(snapshot.approvals).filter(a=>a && (!a.job_id || a.job_id===id)):[];
      const spec=approvals.find(a=>a.kind==='step1_spec');
      const metadata=new Map(array(spec?.tasks).map(t=>[t.task_id,t]));
      const raw=id?snapshot.tasks:null;
      const records=raw?Object.values(raw):array(spec?.tasks);
      const tasks=records.filter(t=>t?.task_id).map(t=>{
        const merged={...metadata.get(t.task_id),...t};
        return {...merged,agent:merged.agent || merged.assignee?.agent,
          model:merged.model ?? merged.assignee?.model,title:merged.title || merged.task_id,status:t.status || 'pending'};
      });
      view.tasks=new Map(tasks.map(t=>[t.task_id,t]));
      renderSteps(job,tasks,spec);
      renderEvents(snapshot,tasks);
      renderOrders(tasks);
      renderChef(job,prevHandoff);
      renderStations(tasks,prev);
      renderBottom(snapshot,job,tasks);
      renderApproval(job,approvals);
      renderPhone();
      renderResults(tasks);
      tick();
      flushLayout();
    }
    new MutationObserver(()=>{
      if(!full()) cancelMotion();
      if(app.dataset.chef==='off'){
        if(timer){ clearInterval(timer); timer=null; }
        render(null);
      }
    }).observe(app,{attributes:true,attributeFilter:['data-motion','data-chef']});
    reduced?.addEventListener?.('change',cancelMotion);
    window.__chefKitchenRender=render;
    render(null);
  })();
