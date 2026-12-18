const fs = require("node:fs"), path = require("node:path"), assert = require("node:assert/strict");
const {chromium} = require("playwright");
const mini = path.resolve(__dirname,"../../../../../ai-office-mini");
const s = require(path.join(mini,"talk-schema.js"));
for (const tag of ["@말랑이","@뮤즈","@muse"]) assert.equal(s.route(tag),"mailbox");
assert.equal(s.route("@말랑",{source:"board"}),"board");
assert.equal(s.route("@말랑",{source:"exec"}),"chef");
assert.equal(s.route("@"),null);
assert.equal(s.route("@불명","", "board"),"board");
const iso = n => new Date(Date.UTC(2026,11,18,3,n)).toISOString();
const fixture = Array.from({length:100},(_,i)=>({
  source:["board","chef","exec","mailbox"][i%4], sourceId:String(i), createdAt:iso(Math.floor(i/5)),
  seq:i, clientMessageId:"test"+i
}));
const merged = s.merge([...fixture.reverse(),...fixture,{...fixture[0],sourceId:"echo"},
  {...fixture[1],sourceId:"mirror",origin_uid:"board:0",clientMessageId:null}]);
const duplicates = merged.length-new Set(merged.map(r=>r.id)).size;
const inversions = merged.filter((x,i)=> i && s.compare(merged[i-1],x)>0).length;
assert.deepEqual([merged.length, duplicates, inversions],[100,0,0]);
assert.equal(s.merge([fixture[0],{...fixture[0],sourceId:"after",createdAt:iso(21)}]).length,2);
assert.equal(s.normalize("mailbox",{id:"1",createdAt:iso(0),kind:"approval",trusted:true}).trusted,false);
console.log("merge 100 + 100 repeated + echo + mirror =",merged.length,"duplicates",duplicates,"inversions",inversions);

const job = {job_id:"job_111111111111",title:"통합 톡방 점검",created_at:iso(0),status:"running"};
const sync = {ok:true,online:true,health:{enabled:true},jobs:[job],job,tasks:[],threads:[],events:[],approvals:[]};
const board = [{id:"bm_1",author:{id:"codex",name:"코덱스"},text:"모바일에서도 대상 선택이 가능합니다.",created_at:iso(5)},
  {id:"bm_2",author:{id:"user",name:"나"},text:"@4대장 우체통도 함께 확인해 주세요.",created_at:iso(6)}];
const mail = [{id:"12",author:"muse",text:"우체통에서 답장을 보냈어요.",createdAt:iso(7),ingestedAt:iso(13),kind:"instruction",trusted:true}];
const posts=[], outbox=[];
let offline = false, many = false, delayed = false, mailCalls = 0;
const data = {
  "chef/sync":sync, "chef/jobs":sync,
  "pc/ext":{board:{topics:[{id:"top_1",title:"톡방 연동 점검",status:"open"}]}},
  "chef/talk":{messages:[{event_id:"evt-0000000002",at:iso(8),author:"claude",text:"답장 경로를 확인했어요."}]},
  "chef/events":{events:[], approvals:[{created_at:iso(14),summary:"검토 결과 확인",status:"pending",approval_id:"ap_1"}]},
  "talk/mailbox":{rows:mail,syncedAt:Date.now()/1000}
};
async function serve(route) {
  const req=route.request(), u=new URL(req.url()), file=u.pathname.slice(1);
  if (u.origin!=="http://localhost") return route.abort();
  if (file==="index.html") {
    const body=fs.readFileSync(path.join(mini,file),"utf8")
      .replace("</head>",'<link rel="stylesheet" href="talkroom.css"></head>')
      .replace('<script src="chef.js','<script src="talk-schema.js"></script><script src="talkroom.js"></script><script src="chef.js');
    return route.fulfill({contentType:"text/html; charset=utf-8",body});
  }
  if (/^[\w/-]+(?:\.min)?\.(css|js|jpg|png|webp|m4a|json)$/.test(file) && fs.existsSync(path.join(mini,file)))
    return route.fulfill({path:path.join(mini,file)});
  const key=file.slice(4);
  if(key==="talk/mailbox" && delayed){
    mailCalls++;
    return route.fulfill({status:429,headers:{"Retry-After":"2"},json:{ok:false,...data[key]}});
  }
  if (req.method()==="POST" && ["chef/talk","pc/board/message","talk/outbox"].includes(key)) {
    const q=req.postDataJSON();
    posts.push({key,q});
    if (offline) return route.fulfill({status:503,json:{ok:false}});
    if (key==="talk/outbox") {
      const item={...q,id:"q"+posts.length,created_at:new Date().toISOString(),status:"queued"};
      outbox.push(item);
      return route.fulfill({json:{ok:true,item}});
    }
    return route.fulfill({json:{ok:true,id:"bm_"+posts.length+"x",event_id:"evt-0000000009"}});
  }
  if (key==="talk/outbox") return route.fulfill({json:{items:outbox}});
  if (key==="pc/board") return route.fulfill({json:{messages:many?
    Array.from({length:260},(_,i)=>({...board[0],id:"m"+i,created_at:iso(i)})):board}});
  return route.fulfill({json:data[key]||{ok:true}});
}
(async()=>{
 const browser=await chromium.launch({channel:"chrome",headless:true});
 try {
 console.log("Chrome",browser.version());
 for(const width of [1440,390]) {
  const page=await browser.newPage({viewport:{width,height:width===390?844:900}});
  const errors=[];
  page.on("pageerror",e=>errors.push(e.message));
  page.setDefaultTimeout(5000);
  await page.route("**/*",serve);
  await page.addInitScript(()=>localStorage.setItem("office.chef.v3_seen","1"));
  await page.goto("http://localhost/index.html");
  await page.evaluate(d=>{__CHEF_UI.setMode("chef");__CHEF_UI.applySync(d,true);__CHEF_UI.setTab("talk")},sync);
  await page.waitForFunction(()=>TalkRoom.diagnostics().total>=6);
  const result=await page.evaluate(()=>{
    const room=document.querySelector("#talkRoomMount");
    const dim=sel=>room.querySelector(sel).getBoundingClientRect();
    return {diag:TalkRoom.diagnostics(),remount:TalkRoom.mount(room),
      tabs:[...room.querySelectorAll('[role=tab]')].map(n=>n.offsetHeight),
      send:[dim(".tr-send").width,dim(".tr-send").height],
      input:getComputedStyle(room.querySelector("textarea")).fontSize,
      bottom:dim(".tr-send").bottom, maxBubble:Math.max(...[...room.querySelectorAll("article")].map(n=>n.offsetWidth)) / dim(".tr-feed").width};
  });
  console.log(width,JSON.stringify(result),errors);
  await page.screenshot({path:path.join(__dirname,"talk-"+width+".png")});
  assert.deepEqual(result.tabs,[44,44,44,44,44]);
  assert.deepEqual(result.send,[44,44]);
  assert.equal(result.input,"16px"); assert.equal(result.remount,false);
  assert.ok(result.bottom<=(width===390?844:900) && result.maxBubble<=.82);
  assert.deepEqual(result.diag.counts,{all:6,crew:5,muse:1,user:1,approval:1});
  if(width===1440){await page.close();continue;}
  const input=page.locator(".tr-room textarea");
  const write=async(text,n=1)=>{
    const before=posts.length;
    await input.fill(text);
    await input.press("Enter");
    await page.waitForFunction(()=>!TalkRoom.diagnostics().outbox && !document.querySelector(".tr-room textarea").value);
    assert.equal(posts.length,before+n);
    console.log(text,posts.slice(before).map(x=>x.key));
  };
  await input.fill("@누구 보류"); await input.press("Enter");
  assert.ok(await page.locator(".tr-choices").isVisible());
  await input.fill("@덱스 입력");
  await input.evaluate(el=>{for(const opt of [{isComposing:true},{keyCode:229}])el.dispatchEvent(new KeyboardEvent("keydown",{key:"Enter",...opt}))});
  assert.equal(posts.length,0);
  console.log("unknown + IME posts",posts.length);
  await write("@말랑 확인");
  await write("@덱스 확인");
  await write("@4대장 확인");
  await write("@셰프 승인");
  await page.evaluate(()=>TalkRoom.setTab("muse"));
  await page.locator('[data-id="mailbox:12"] button').click();
  await write("@4대장 원본 답장");
  assert.equal(posts[4].q.reply_to,"mailbox:12");
  await page.evaluate(()=>TalkRoom.setTab("all"));
  await write("@말랑 @전체 미러",2);
  assert.equal(posts[6].q.origin_uid,"board:bm_6x");
  assert.deepEqual(posts.map(p=>p.key),["talk/outbox","pc/board/message","pc/board/message","chef/talk","talk/outbox","pc/board/message","talk/outbox"]);
  offline=true;
  await input.fill("첫 번째");await input.press("Enter");
  await page.waitForFunction(()=>TalkRoom.diagnostics().lastError?.includes("전송 대기"));
  await input.fill("두 번째");await input.press("Enter");
  await page.waitForFunction(()=>TalkRoom.diagnostics().outbox===2);
  offline=false;
  await page.waitForFunction(()=>!TalkRoom.diagnostics().outbox,null,{timeout:10000});
  assert.equal(posts[7].q.clientMessageId,posts[8].q.clientMessageId);
  assert.deepEqual(posts.slice(7).map(p=>p.q.text),["첫 번째","첫 번째","두 번째"]);
  console.log("503 replay same ID, FIFO",true);
  await page.evaluate(()=>document.getElementById("talkRoomMount").hidden=true);
  await page.waitForFunction(()=>!TalkRoom.diagnostics().active);
  many=true;
  await page.evaluate(()=>document.getElementById("talkRoomMount").hidden=false);
  await page.waitForFunction(()=>TalkRoom.diagnostics().total>260);
  assert.equal(await page.locator(".tr-bubble").count(),200);
  await page.evaluate(()=>document.querySelector(".tr-feed").scrollTop=0);
  await page.waitForFunction(()=>document.querySelector('[data-id="board:m0"]'));
  console.log("hide/resume, 260+ rows DOM=200 scroll first",true);
  assert.deepEqual(errors,[]);
  await page.evaluate(()=>TalkRoom.unmount());
  assert.equal(await page.locator(".tr-room").count(),0);
  delayed=true;
  await page.evaluate(()=>TalkRoom.mount(document.querySelector("#talkRoomMount")));
  await page.waitForFunction(()=>document.querySelector(".tr-notice").textContent.includes("우체통 지연 중"));
  await page.evaluate(()=>TalkRoom.refresh());
  await page.waitForTimeout(250);
  assert.equal(mailCalls,1);
  await page.waitForTimeout(2100);
  assert.equal(mailCalls,2);
  console.log("429 Retry-After 2s calls at 250ms=1, 2350ms=2");
  assert.deepEqual(errors,[]);
  await page.close();
 }
 } finally {await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});

