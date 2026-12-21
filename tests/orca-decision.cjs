const {chromium} = require('playwright');
const fs=require('fs'), path=require('path'), assert=require('assert');
const root=path.resolve(__dirname,'..'), out=path.join(root,'output/orca6finish/ui');
fs.mkdirSync(out,{recursive:true});
const stamp=()=>new Date().toISOString();
const fixture=()=>({ok:true,synced_at:stamp(),events:[],items:[{id:'approve_test',mode:'bridge',summary:'격리 승인 요청',status:'pending',expires_at:new Date(Date.now()+600000).toISOString()},{id:'deny_test',mode:'bridge',summary:'격리 거절 요청',status:'pending',expires_at:new Date(Date.now()+600000).toISOString()},{id:'expiry_test',mode:'bridge',summary:'격리 만료 요청',status:'pending',expires_at:new Date(Date.now()+600000).toISOString()}]});
(async()=>{
const browser=await chromium.launch({channel:'chrome',headless:true});
for(const phone of [false,true]){
 const data=fixture();
 for (const id of ['conflict_test','false_test','unknown_test']) data.items.push({id,mode:'bridge',summary:id,status:'pending',expires_at:new Date(Date.now()+600000).toISOString()});
 const context=await browser.newContext({viewport:phone?{width:375,height:840}:{width:1000,height:900}});
 const page=await context.newPage(); let calls=0, dispatchCalls=0, stale=false, empty=false;
 const errors=[]; page.on('pageerror',e=>errors.push(e.message));
 await context.route('**/*',async(route)=>{
  const req=route.request(), u=new URL(req.url());
  if(u.hostname!=='fixture.local') return route.abort();
  const respond=(obj,status=200)=>route.fulfill({status,contentType:'application/json',body:JSON.stringify(obj)});
  if(u.pathname==='/api/approvals') return respond({...data,items:empty ? [] : stale ? data.items.map(row=>({...row,status:'pending'})) : data.items,synced_at:stamp()});
  if(u.pathname.endsWith('/decide')){
    const id=u.pathname.split('/')[3], body=req.postDataJSON();
    assert.equal(req.headers()['x-office-approval-key'],'qa-owner');
    assert.equal(body.channel,'phone'); assert(body.idempotency_key); calls++;
    if(id==='expiry_test'){data.items.find(r=>r.id===id).status='expired';return respond({ok:false,code:'approval_expired'},410);}
    data.items.find(r=>r.id===id).status=body.decision==='approve'?'approved':'denied';
    if(id==='conflict_test') return respond({ok:false},409);
    if(id==='false_test') return respond({ok:false},200);
    if(id==='unknown_test') return respond({ok:true},202);
    return respond({ok:true});
  }
  if(u.pathname==='/api/orca/dispatch'){
    const body=req.postDataJSON(); dispatchCalls++;
    assert.equal(body.task_id,'task_phase6_bm_0c40c3bda5_claude');
    assert.equal(body.agent,'claude');assert.equal(body.title,'Orca read check');assert.equal(body.scope,'project');
    assert.equal(body.instruction,'Perform this read check without reading or modifying files or running project tools. From your own assigned worker session, run only the worker_done command in your Orca dispatch brief with outcome succeeded and body ORCA_READ_OK. Reply exactly ORCA_READ_OK.');
    data.items.push({id:'fixed_test',mode:'bridge',summary:'출동 검증',task_id:body.task_id,status:'pending',expires_at:new Date(Date.now()+600000).toISOString()});
    return respond({ok:false,state:'approval_required',task_id:body.task_id});
  }
  if(u.pathname==='/api/orca') return respond({ok:true,synced_at:stamp(),agents:['codex','claude','gemini','grok'].map(id=>({id,name:id,installed:true,sessions:[]})),dispatch:{enabled:true},runs:[],tasks:[],executions:['codex','claude','gemini','grok'].map(id=>({task_id:id,dispatch_id:id,agent:id,state:'completed',result:'ORCA_READ_OK'})),coordination:{status:'unassigned',commander:null,watcher:null,leases:[]}});
  if(u.pathname.startsWith('/api/')) return respond({ok:true,jobs:[],items:[],events:[],settings:{},agents:[]});
  if(!phone&&u.pathname==='/')return route.fulfill({contentType:'text/html',body:fs.readFileSync(path.join(root,'scripts/pc_office_ui.html'),'utf8').replace('<!--OFFICE_CONFIG-->','<script>window.OFFICE_CONFIG={local:true,token:"fixture-bridge",agents:["codex","claude","gemini","grok"]}</script>')});
  if(phone){const filename=path.join(root,'ai-office-mini',u.pathname==='/'?'index.html':u.pathname);if(fs.existsSync(filename)&&fs.statSync(filename).isFile())return route.fulfill({path:filename});}
  return route.fulfill({status:404,body:''});
 });
 await page.goto('http://fixture.local/'+(phone?'':'#orca-city'));
 if(phone){await page.locator('#orcaModeBtn').click();}
 const panel=page.locator(phone?'#orcaApprovals':'#orcaDecisionPanel');
 await panel.getByText('격리 승인 요청',{exact:true}).waitFor({timeout:15000});
 await panel.scrollIntoViewIfNeeded(); await page.screenshot({path:path.join(out,(phone?'phone':'pc')+'-pending.png')});
 for(const [id,label,summary,outcome] of [['approve_test','승인','격리 승인 요청','승인 확인 완료'],['deny_test','거절','격리 거절 요청','거절 확인 완료'],['expiry_test','승인','격리 만료 요청','승인 요청 만료'],['conflict_test','승인','conflict_test','대기 해소 확인 · 실행 재개 미확인'],['false_test','승인','false_test','대기 해소 확인 · 실행 재개 미확인'],['unknown_test','승인','unknown_test','대기 해소 확인 · 실행 재개 미확인']]){
   const card=panel.locator('article').filter({hasText:summary});
   await card.getByRole('button',{name:label,exact:true}).click();
   const modal=page.locator('.orca-decision-dialog');
   await modal.locator('input').fill('qa-owner');
   await modal.getByRole('button',{name:label+' 결정 전송'}).click();
   await panel.getByText(outcome,{exact:true}).waitFor();
 }
 assert.equal(calls,6);
 stale=true;
 if(phone) await panel.locator('.approval-refresh').click(); else {await page.locator('#orca-dismiss').click();await page.evaluate(()=>{location.hash='#orca-city'});}
 await page.waitForTimeout(1400);
 assert.equal(await panel.getByRole('button',{name:'승인',exact:true}).count(),0);
 stale=false;
 if(phone){
   empty=true;await panel.locator('.approval-refresh').click();await panel.getByText('등록된 승인 요청 없음',{exact:true}).waitFor();
   assert.equal(await panel.locator('article').count(),0);
   empty=false; await panel.locator('.approval-refresh').click();
 }
 if(!phone){const other=await context.newPage(); await other.goto('http://fixture.local/#orca-city');
 const otherButton=other.locator('#orcaReadChecks').getByRole('button',{name:'그록 출동'});await otherButton.waitFor();
 const b=page.locator('#orcaReadChecks').getByRole('button',{name:'클로드 출동'});await b.click();await page.locator('#orcaReadChecks').getByText('승인 대기',{exact:true}).waitFor();assert(await b.isDisabled());await otherButton.click();await other.locator('#orcaReadChecks').getByText('승인 대기',{exact:true}).waitFor();assert.equal(dispatchCalls,1);await other.close();for(const button of await page.locator('#orcaReadChecks button').all()) assert(await button.isDisabled());await page.locator('#orcaReadChecks').scrollIntoViewIfNeeded();await page.screenshot({path:path.join(out,'pc-dispatch.png')});}
 assert.equal(await panel.getByText('격리 만료 요청',{exact:true}).count(),0);
 assert.equal(await page.locator('#orcaCompanyResults').getByText('완료 · ORCA_READ_OK',{exact:true}).count(),4);
 await panel.scrollIntoViewIfNeeded(); await page.screenshot({path:path.join(out,(phone?'phone':'pc')+'-resolved.png')});
 console.log((phone?'PHONE':'PC')+' PASS approve deny expired and four company results; page errors='+errors.join(' | '));
 await context.close();
}
await browser.close();
})().catch(e=>{console.error(e);process.exit(1)});
