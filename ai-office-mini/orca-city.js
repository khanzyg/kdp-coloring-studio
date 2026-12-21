/* The city is a read-only view of the supplied observation. */
(function () {
  "use strict";
  const places = [
    ["mallang", "말랑이", "#ed9e71", "#a35d4b", "#ffe5c6", "본부"],
    ["mungchi", "뭉치", "#efd17b", "#95743d", "#fff1c4", "본부"],
    ["codex", "코덱스", "#83bfd5", "#44778c", "#d9f0f9", "오피스"],
    ["claude", "클로드", "#dd987c", "#a86450", "#ffe5d3", "오피스"],
    ["gemini", "제미나이", "#b1a4eb", "#7064ab", "#ece7ff", "오피스"],
    ["grok", "그록", "#718e9f", "#415c70", "#d0e4ec", "오피스"]
  ];
  const escape = value => String(value).replace(/[&<>"']/g, char => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[char]));
  const count = value => Number.isSafeInteger(value) && value >= 0 ? value : null;
  const fmt = value => value === null ? "미확인" : String(value);
  const badge = value => value === null ? "—" : String(value);
  const poly = (points, fill, extra = "") => '<polygon points="' + points + '" fill="' + fill + '" ' + extra + '/>';
  const line = (points, stroke, extra = "") => '<polyline points="' + points + '" fill="none" stroke="' + stroke + '" ' + extra + '/>';
  function tree(x, y, size = 1) {
    return '<g transform="translate(' + x + ' ' + y + ') scale(' + size + ')"><ellipse cy="3" rx="11" ry="5" fill="#548d7f" opacity=".35"/><path d="M-2 1v-18h4V1" fill="#876c50"/><path d="M-13-13Q-17-23-7-29Q-4-38 5-33Q15-32 15-21Q16-11 6-9Q-6-4-13-13" fill="#388c73"/><path d="M-11-19Q-13-26-5-29Q0-35 7-27Q12-23 7-18Q0-14-11-19" fill="#82c798"/><path d="M-1-8v-15m0 9 6-6" stroke="#357b64" stroke-width="1.4" fill="none"/></g>';
  }
  function person(x, y, color, working, leader = false) {
    return '<g transform="translate('+x+' '+y+')"><ellipse cy="3" rx="8" ry="3" fill="#41595c" opacity=".25"/><path d="M-5 0v-10q0-5 5-5t5 5V0" fill="'+color+'"/>'+(leader?'<path d="M-4-12L0-5 4-12M0-5v5" fill="#f6f8ee" stroke="#274a52" stroke-width="1.2"/>':'')+'<g class="'+(working?'oc-worker':'')+'"><circle cy="-19" r="8" fill="#ffd6a2" stroke="#674e43" stroke-width="1"/><path d="M-8-20q0-10 9-8q8 1 7 10l-4-4-3 2-7-2" fill="#66564c"/><circle cx="-3" cy="-18" r="1" fill="#2b4044"/><circle cx="3" cy="-18" r="1" fill="#2b4044"/><path d="M-2-15q2 2 4 0" stroke="#845b4c" fill="none"/>'+(leader?'<path d="M-9-17v-5q0-9 9-9t9 9v5m0 0q0 4-6 4" stroke="#233f48" stroke-width="1.8" fill="none"/><rect x="-11" y="-20" width="4" height="7" rx="2" fill="#304d58"/><rect x="7" y="-20" width="4" height="7" rx="2" fill="#304d58"/>':'')+'</g></g>';
  }
  function desk(x, y, color, occupied, working, leader=false) {
    working = working && occupied;
    return '<g transform="translate('+x+' '+y+')">'+
      (occupied ? person(0,-8,color,working,leader) : '<path d="M-6-9v-9q6-3 12 0v9" fill="#9aaca7"/>')+
      poly("-13,-3 0,-10 14,-3 1,5",leader?"#c5e6dd":"#f7e2bc")+
      poly("-13,-3 1,5 1,9 -13,1","#b88b60")+
      poly("1,5 14,-3 14,1 1,9","#916b4d")+
      '<path d="M-4-8v-10l12 4v10z" fill="#365769"/><path class="'+(working?'oc-screen':'')+'" d="M-2-15l8 3v5l-8-3z" fill="'+(occupied?"#90e9cb":"#708890")+'"/><path d="M2-6v3" stroke="#50676a" stroke-width="2"/>'+(working?'<g class="oc-typing"><path d="M-6-2l5 2m2-1 5 2" stroke="#e4a77b" stroke-width="2.3" stroke-linecap="round"/></g>':'')+'</g>';
  }
  function building(data, index, fresh) {
    const [id, fallback, roof, side, light, type] = places[index];
    const isHQ = index < 2;
    const name = escape(data.name || fallback);
    const active = fresh ? (isHQ ? (typeof data.active === "boolean" ? data.active : null) : count(data.active)) : null;
    const staff = fresh && !isHQ ? count(data.staff) : null;
    const waiting = fresh && !isHQ ? count(data.waiting) : null;
    const moving = fresh && !isHQ ? count(data.moving) : null;
    const busy = isHQ ? active === true : active > 0;
    const status = active === null ? (isHQ ? "미확인" : "실행 —") : busy ? (isHQ ? "지휘 중" : "실행 " + active) : (isHQ ? "대기 중" : "실행 0");
    const accent = active === null ? "#8b9c9c" : busy ? "#137c5b" : "#57736e";
    const x = index % 2 === 0 ? 87 : 293;
    const y = 112 + Math.floor(index / 2) * 185 + (index % 2) * 22;
    const occupied = isHQ ? 0 : (staff === null ? 0 : Math.min(staff,3));
    let decoration = "";
    if (index === 0) decoration = '<path d="M-28-48v-21L-7-59v20" fill="#f8dfb7"/><path d="M-30-49l22 11 19-10-23-12z" fill="#e8785d"/><path d="M-11-59v-16m0 0 16 5-16 6" stroke="#79544b" stroke-width="2" fill="#f48c78"/>';
    if (index === 1) decoration = '<path d="M-17-45v-24l19-10 19 10v24" fill="#fff1c4"/>'+poly("-17,-69 2,-79 21,-69 2,-59","#b38a4a")+'<circle cx="2" cy="-68" r="4" fill="#fff5d5"/>';
    if (index === 2) decoration = '<path d="M-30-45v-17l50 25v12" fill="#518fa4"/><path d="M-27-59v10m8-6v10m8-6v10m8-6v10m8-6v10" stroke="#d6f4f4" stroke-width="3"/>';
    if (index === 3) decoration = '<path d="M-30-48v-18l17 8v18m5 0v-15l17 8v15" stroke="#ffe8d2" stroke-width="4" fill="#c57c63"/>';
    if (index === 4) decoration = '<path d="M-22-50l20-24 20 24-20 15z" fill="#c7bdf8" stroke="#7565b9" stroke-width="2"/><path d="M-2-71v35" stroke="#eeeaff" stroke-width="2"/>';
    if (index === 5) decoration = '<path d="M-35-46v-19l58 27v15" fill="#526d7f"/><path d="M-20-62v-13m-8 3 16 7m34 24v-12" stroke="#425a6e" stroke-width="2"/>';
    const room =
      poly("-75,13 0,-25 75,13 0,50","#a5c6b4")+
      poly("-75,13 0,50 0,56 -75,19","#6d9f90")+
      poly("0,50 75,13 75,19 0,56","#427d75")+
      poly("-60,10 0,-20 60,10 0,40","#f7efd7")+
      poly("-60,10 0,-20 0,-60 -60,-29",roof)+
      poly("0,-20 60,10 60,-29 0,-60",side)+
      poly("-57,-28 0,-57 57,-28 57,-24 0,-52 -57,-24",light)+
      '<path d="M-51-8v-17l18-9v15zm27-14v-17l16-8v15z" fill="#d9f5f5" stroke="#ffffff" stroke-width="1.8"/>'+
      '<path d="M8-34v-12l17 8v13zm28 14v-12l17 8v13z" fill="#c2e1e4" stroke="#f2f8ee" stroke-width="1.8"/>'+
      '<g transform="translate(0 -13)">'+decoration+'</g>'+
      '<path d="M-43 13l43-22 43 22-43 22z" fill="#fff9e8" stroke="#c9c7b2" stroke-width=".8"/>'+
      '<path d="M-32-3L0-19 32-3M-16 5l32-16m-32 0 32 16" stroke="#e0d5b9" stroke-width=".7" fill="none"/>'+
      '<g transform="translate(-34 1) scale(.84)">'+desk(0,0,side,occupied>=1,busy)+'</g>'+
      '<g transform="translate(4 -8) scale(.84)">'+desk(0,0,roof,occupied>=2,busy)+'</g>'+
      '<g transform="translate(-7 23) scale(.84)">'+desk(0,0,side,occupied>=3,busy)+'</g>'+
      '<g class="oc-leader" transform="translate(33 18)">'+desk(0,0,"#304e60",true,busy,true)+'</g>'+
      '<path d="M-54-2l8-4 7 3-8 4z" fill="#d1a069"/><path d="M-52-2v-8l4-2 5 2v8" fill="#78ac84"/><path d="M42 1l8-4 8 4-8 4z" fill="#b58a64"/><path d="M45 1v-10l4 2v9m2-1v-10l4 2v9" stroke="#eee0b9" stroke-width="2"/>' +
      poly("-61,12 -48,19 -48,28 -61,21",side)+poly("47,19 61,12 61,21 47,28",roof)+
      '<rect x="-7" y="39" width="14" height="7" rx="1" fill="#dbb57b"/>'+
      tree(-61,37,.72)+tree(62,34,.7);
    return '<g class="oc-building" tabindex="0" role="button" data-place="'+id+'" aria-label="'+name+' '+escape(status)+' 상세" transform="translate('+x+' '+y+')">'+
      '<title>'+name+' '+escape(status)+'</title><ellipse cy="25" rx="78" ry="32" fill="#527e75" opacity=".17"/>'+room+
      '<rect class="oc-sign" x="-69" y="-62" width="138" height="26" rx="5" fill="#fffaf0" stroke="'+side+'" stroke-width="1.5"/>'+
      '<circle cx="-57" cy="-49" r="4" fill="'+accent+'"/><text class="oc-name" x="3" y="-44" text-anchor="middle" fill="#223f45">'+name+(isHQ?" 본부":"")+'</text>'+
      '<rect x="-72" y="62" width="144" height="'+(isHQ?24:43)+'" rx="9" fill="#f9fff6" stroke="#9ebeb3" stroke-width="1"/>'+
      '<text class="oc-status" x="0" y="78" text-anchor="middle" fill="'+accent+'">'+escape(status)+(isHQ?"":'　직원 '+badge(staff))+'</text>'+
      (!isHQ ? '<text class="oc-small" x="0" y="96" text-anchor="middle" fill="#3a5756">승인 '+badge(waiting)+'　출동 '+badge(moving)+'</text>' : "")+
      '<rect x="-78" y="-81" width="156" height="188" rx="10" fill="transparent" class="oc-hit"/></g>';
  }
  function vehicle(x,y,color,active,delay,route='',endX=0,endY=0) {
    const body='<ellipse cx="0" cy="2" rx="11" ry="5" fill="#244e53" opacity=".28"/><path d="M-9-3l0-10 9-5 9 5v10L0 2z" fill="'+color+'" stroke="#36505a" stroke-width=".9"/><path d="M-7-12l7-4 7 4-7 4z" fill="#eaf8fb"/><path d="M-7-6l5 3v2l-5-3m9 1 5-3v2l-5 3" fill="#ffe29c"/><path d="M-8-4v3m16-3v3" stroke="#33434b" stroke-width="3" stroke-linecap="round"/>';
    if (!active) return '<g class="oc-car-stopped" transform="translate('+x+' '+y+')">'+body+'</g>';
    return '<g class="oc-car-moving"><animateMotion dur="12s" begin="'+delay+'s" repeatCount="indefinite" path="'+route+'" keyPoints="0;1;1" keyTimes="0;.83;1" calcMode="linear" rotate="auto"/><g transform="rotate(90)">'+body+'</g></g>'+
      '<g class="oc-car-rest" transform="translate('+endX+' '+endY+') rotate(90)">'+body+'</g>';
  }
  function street(values,fresh) {
    let out = '<rect width="380" height="650" fill="url(#oc-ground)"/>'+
      '<path d="M148-5L224-5L244 650H150Z" fill="#dce1c4" stroke="#7bad9c" stroke-width="2"/>'+
      '<path d="M160-5L213-5L231 650H162Z" fill="#526f76"/>'+
      '<path d="M186-5L197 650" stroke="#e7e8ba" stroke-width="2" stroke-dasharray="13 13"/>';
    [230,425,610].forEach((y,i)=>{
      out += '<path d="M0 '+(y-31)+'L380 '+(y+7)+'V'+(y+36)+'L0 '+(y-2)+'Z" fill="#d5dac1" stroke="#80ad9b" stroke-width="1"/>'+
        '<path d="M0 '+(y-23)+'L380 '+(y+15)+'V'+(y+28)+'L0 '+(y-9)+'Z" fill="#67858a"/>'+
        '<path d="M0 '+(y-16)+'L380 '+(y+21)+'" stroke="#eceab8" stroke-width="1.2" stroke-dasharray="13 9"/>'+
        '<g transform="translate(189 '+y+')">'+Array.from({length:5},(_,k)=>'<path d="M'+(-24+k*10)+' -16l5 0v14l-5 0z" fill="#eef4e8" transform="rotate(7)"/>').join("")+
        '</g>'+[0,1].map(col=>{
          const data=values[2*i+col];
          const red=fresh && count(data.waiting)>0;
          const green=fresh && count(data.moving)>0;
          const x=col===0?164:216;
          const sy=y+(col===0?-15:-9);
          return '<g class="oc-signal" data-place-signal="'+places[2*i+col][0]+'" transform="translate('+x+' '+sy+')"><path d="M0 12v-10" stroke="#446571" stroke-width="3"/><rect x="-5" y="-17" width="10" height="20" rx="3" fill="#354e58" stroke="#f4f5dc" stroke-width=".8"/><circle class="'+(red?'oc-signal-red':'')+'" cy="-12" r="3" fill="'+(red?'#fa6f58':'#64777b')+'"/><circle class="'+(green?'oc-signal-green':'')+'" cy="-3" r="3" fill="'+(green?'#75f5a0':'#64777b')+'"/></g>';
        }).join("");
      });
    for (let y=48;y<650;y+=60) out += tree(9,y,.58)+tree(371,y+24,.64);
    return out;
  }
  function details(data, place, fresh) {
    const isHQ = place[0] === "mallang" || place[0] === "mungchi";
    const title = data.name || place[1];
    const active = fresh ? (isHQ ? (typeof data.active==="boolean" ? data.active : null) : count(data.active)) : null;
    const fields = isHQ ? [["지휘 상태", active === null ? "미확인" : active ? "지휘 중" : "대기 중"]] :
      [["실행 건",fmt(active)],["근무 직원",fmt(fresh?count(data.staff):null)],["승인 대기",fmt(fresh?count(data.waiting):null)],["출동 중",fmt(fresh?count(data.moving):null)]];
    return '<strong>'+escape(title)+' 상세</strong><dl>'+fields.map(([label,value])=>'<dt>'+label+'</dt><dd>'+value+'</dd>').join("")+'</dl>';
  }
  window.renderOrcaCity = function(host, model) {
    if (!host) return;
    const fresh = model?.fresh === true;
    const companies = Array.isArray(model?.companies) ? model.companies : [];
    const commanders = Array.isArray(model?.commanders) ? model.commanders : [];
    const values = places.map((place,index)=>(index<2?commanders:companies).find(item=>item?.id===place[0]) || {});
    const signature = JSON.stringify([fresh,values]);
    if (host.dataset.ocSignature === signature && host.querySelector(".oc-map")) return;
    const selected = host.dataset.ocSelected;
    host.dataset.ocSignature = signature;
    const roadCars = values.map((data,index)=>{
      if(index<2 || !fresh) return "";
      const color=places[index][2];
      const left=index%2===0;
      const y=index<4?425:610;
      const lane=left?178:208;
      const crossY=left?y-2:y+8;
      const end=left?113:271;
      const route='M '+lane+' 25 L '+(lane+6)+' '+(crossY-14)+' Q '+(lane+6)+' '+crossY+' '+(lane+(left?-10:20))+' '+crossY+' L '+end+' '+(crossY+(left?-6:6));
      const moving=count(data.moving)>0?vehicle(0,0,color,true,-(index-2)*1.9,route,end,crossY+(left?-6:6)):"";
      const waiting=count(data.waiting)>0?vehicle(left?175:209,y-45,color,false,0):"";
      return moving+waiting;
    }).join("");
    host.innerHTML = '<div class="oc-wrap"><svg class="oc-map" viewBox="0 0 380 650" xmlns="http://www.w3.org/2000/svg" aria-label="오르카 업무 도시">'+
      '<defs><linearGradient id="oc-ground" x2=".2" y2="1"><stop stop-color="#bce9d5"/><stop offset="1" stop-color="#84c6b6"/></linearGradient></defs>'+
      street(values,fresh)+values.map((data,index)=>building(data,index,fresh)).join("")+roadCars+'</svg>'+
      '<div class="oc-legend" aria-label="도시 범례"><span><i class="oc-dot oc-busy"></i>실행·지휘 중</span><span><i class="oc-dot oc-idle"></i>대기·유휴</span><span><i class="oc-dot oc-unknown"></i>— 미확인</span><span><i class="oc-dot oc-green"></i>출동</span><span><i class="oc-dot oc-red"></i>승인 대기</span><span>헤드셋은 대표</span></div>'+
      '<div class="oc-detail" aria-live="polite">'+(selected ? "" : fresh ? "건물을 눌러 실제 업무 상태를 확인하세요." : "연결 상태를 확인하는 중입니다.")+'</div></div>';
    function select(id) {
      const index = places.findIndex(place=>place[0]===id);
      if (index < 0) return;
      host.dataset.ocSelected=id;
      host.querySelectorAll(".oc-building").forEach(node=>node.classList.toggle("oc-selected",node.dataset.place===id));
      host.querySelector(".oc-detail").innerHTML=details(values[index],places[index],fresh);
    }
    host.querySelectorAll(".oc-building").forEach(node=>{
      node.addEventListener("click",()=>select(node.dataset.place));
      node.addEventListener("keydown",event=>{
        if(event.key==="Enter" || event.key===" "){event.preventDefault();select(node.dataset.place);}
      });
    });
    if(selected) select(selected);
  };
}());
