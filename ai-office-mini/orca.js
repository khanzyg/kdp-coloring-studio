(function () {
  "use strict";
  const el = id => document.getElementById(id);
  const launcher = el("orcaModeBtn");
  const pane = document.createElement("section");
  pane.id = "orcaView";
  pane.hidden = true;
  pane.setAttribute("aria-label", "오르카 작업실");
  pane.innerHTML = `
    <div class="orca-shell">
      <header class="orca-header">
        <button id="orcaBack" type="button">‹ 브리지 모드</button>
        <div class="orca-view-switch" aria-label="오르카 화면 선택">
          <button id="orcaCityBtn" type="button" aria-pressed="true">3D 시티</button>
          <button id="orcaListBtn" type="button" aria-pressed="false">목록</button>
        </div>
      </header>
      <h1>오르카</h1>
      <div class="orca-summary">
        <div><span>연결 상태</span><strong id="orcaConnection" role="status">확인 중</strong></div>
        <button id="orcaRefresh" type="button">새로고침</button>
        <dl><dt>마지막 동기화</dt><dd id="orcaSynced">확인 전</dd>
        <dt>경과</dt><dd id="orcaAge">—</dd></dl>
        <p id="orcaNotice" role="status"></p>
      </div>
      <div id="orcaCity" aria-label="오르카 3D 시티"></div>
      <section class="orca-section"><h2>작업 지시</h2>
        <form id="orcaOrder">
          <label>담당<select name="agent"><option value="codex">코덱스</option><option value="claude">클로드</option><option value="gemini">제미나이</option><option value="grok">그록</option></select></label>
          <label>제목<input name="title" required maxlength="120"></label>
          <label>지시 내용<textarea name="instruction" required rows="3" maxlength="2000"></textarea></label>
          <button type="submit" id="orcaSend" disabled>작업 요청</button>
          <button type="button" id="orcaNewOrder" hidden>새 작업 작성</button>
        </form>
        <p id="orcaPermission" role="status">실행 권한 확인 중</p>
        <p id="orcaOrderMessage" role="status"></p>
      </section>
      <section class="orca-section"><h2>4사 최근 실행 결과</h2><ul id="orcaCompanyResults"></ul><h2>실행 현황</h2><ul id="orcaExecutions"></ul></section>
      <section class="orca-section" id="orcaApprovals"></section>
      <section class="orca-section orca-coordination"><h2>지휘·감시 및 실행권</h2>
        <ul id="orcaCoordination"></ul>
        <h3>작업 실행권 (Lease)</h3><ul id="orcaLeases"></ul>
      </section>
      <section class="orca-section"><h2>4대장 설치·세션</h2><ul id="orcaAgents"></ul></section>
      <section class="orca-section"><h2>Run 목록</h2><ul id="orcaRuns"></ul></section>
      <section class="orca-section"><h2>Task 목록</h2><ul id="orcaTasks"></ul></section>
      <section class="orca-section orca-preference"><h2>화면 설정</h2>
        <div>현재 화면 <span id="orcaThemeName">3D 시티</span></div>
        <p id="orcaSetting" role="status"></p>
      </section>
    </div>`;
  document.body.appendChild(pane);
  window.OfficeApprovals.mount(el("orcaApprovals"));
  let active = false, busy = false, writing = false, settingTouched = false;
  let snapshot = null, stamp = null, generation = 0, timer = null, ageTimer = null;
  let requestAt = null, delayed = false, controller = null, previousChef = false;
  const inerted = new Map();
  const failures = {
    auth: "브리지 인증 실패", not_configured: "브리지 연결 설정 필요",
    bridge_down: "PC 브리지 중단", tunnel_down: "터널 연결 실패",
    tunnel_suspect: "터널 응답 이상", http_404: "오르카 API 경로 없음 (브리지 버전 확인)",
    server_error: "브리지 응답 오류", unknown: "연결 실패 · 원인 미확인"
  };
  const refreshMs = 12000;
  let cityView = true, cityConnected = false, cityKey = "";
  function renderCity() {
    if (!active || !cityView || typeof window.renderOrcaCity !== "function" || typeof window.orcaCityModel !== "function") return;
    const model = window.orcaCityModel(snapshot, window.OfficeApprovals.snapshot?.(), cityConnected);
    const key = JSON.stringify(model);
    if (key === cityKey) return;
    cityKey = key;
    window.renderOrcaCity(el("orcaCity"), model);
  }
  function selectCity(next) {
    cityView = next;
    el("orcaCity").hidden = !next;
    pane.classList.toggle("orca-city-on", next);
    el("orcaCityBtn").setAttribute("aria-pressed", String(next));
    el("orcaListBtn").setAttribute("aria-pressed", String(!next));
    el("orcaThemeName").textContent = next ? "3D 시티" : "목록";
    renderCity();
  }
  el("orcaCityBtn").onclick = () => selectCity(true);
  el("orcaListBtn").onclick = () => selectCity(false);
  document.addEventListener("office-approvals-updated", renderCity);
  let dispatchEnabled = false, sending = false, draft = null, acknowledged = false;
  const stopping = new Set();
  const order = el("orcaOrder");
  const executionLabel = state => ({
    approval_required:"승인 대기", approval_pending:"승인 대기", stop_requested:"중지 요청 · 취소 미확인",
    stop_unconfirmed:"중지 요청 · 취소 미확인", stopping:"중지 요청 · 취소 미확인",
    reserved:"예약됨", run_created:"Run 생성됨", task_created:"작업 생성됨", unknown:"미확인"
  })[state] || statusLabel(state);
  function updateOrder() {
    el("orcaSend").disabled = !dispatchEnabled || sending || acknowledged;
    el("orcaSend").textContent = draft && !acknowledged ? "같은 작업 ID로 재확인" : "작업 요청";
    el("orcaNewOrder").hidden = !acknowledged;
    for (const input of order.querySelectorAll("input,textarea,select")) input.disabled = sending || !!draft;
  }
  const post = async (path, body) => {
    const response = await fetch(path, {method:"POST", headers:{"Content-Type":"application/json"},
      body:JSON.stringify(body), signal:AbortSignal.timeout(30000)});
    return [response, await response.json()];
  };
  order.addEventListener("submit", async event => {
    event.preventDefault();
    if (!dispatchEnabled || sending || acknowledged) return;
    if (!draft) {
      const fields = new FormData(order);
      draft = {task_id:"task_" + crypto.randomUUID(), agent:fields.get("agent"),
        title:fields.get("title").trim(), instruction:fields.get("instruction").trim(), scope:"project"};
      if (!draft.title || !draft.instruction) {
        draft = null;
        el("orcaOrderMessage").textContent = "제목과 지시 내용을 입력해 주세요.";
        return;
      }
    }
    sending = true;
    updateOrder();
    try {
      const [response, data] = await post("api/orca/dispatch", draft);
      acknowledged = response.ok && data.task_id === draft.task_id &&
        (data.ok === true || data.state === "approval_required");
      el("orcaOrderMessage").textContent = acknowledged ?
        draft.task_id + " · " + executionLabel(data.state) :
        "접수 미확인 · 작업 ID " + draft.task_id;
    } catch (_) {
      el("orcaOrderMessage").textContent = "접수 미확인 · 작업 ID " + draft.task_id;
    } finally { sending = false; updateOrder(); refresh(); }
  });
  el("orcaNewOrder").onclick = () => {
    if (!acknowledged) return;
    draft = null; acknowledged = false; order.reset(); updateOrder();
    el("orcaOrderMessage").textContent = "";
    order.elements.title.focus();
  };
  async function stop(row, button) {
    if (!dispatchEnabled || stopping.has(row.task_id)) return;
    stopping.add(row.task_id);
    button.disabled = true;
    let message = "중지 결과 미확인";
    try {
      const [response, data] = await post("api/orca/stop", {task_id:row.task_id});
      if (response.ok && data.ok === true && data.task_id === row.task_id) {
        message = executionLabel(data.state) + (data.residual_possible === false ? "" : " · 취소 미확인");
      }
    } catch (_) {} finally {
      el("orcaOrderMessage").textContent = row.task_id + " · " + message;
      stopping.delete(row.task_id);
      refresh();
    }
  }
  function paintExecutions(data) {
    dispatchEnabled = data?.ok === true && !data.error && data.dispatch?.enabled === true;
    el("orcaPermission").textContent = dispatchEnabled ? "프로젝트 범위에서 요청할 수 있어요." :
      data?.dispatch?.reason === "human_required" ? "회장 본인 인증이 연결되지 않아 이 화면에서 실행하거나 중지할 수 없어요." :
      "현재 실행 권한을 확인할 수 없어요.";
    updateOrder();
    const results = el("orcaCompanyResults");
    results.replaceChildren();
    for (const [name,value] of window.orcaCompanyResults(data?.ok === true && !data.error ? data : null)) item(results,name,data?.ok === true && !data.error ? value : "미확인");
    const list = el("orcaExecutions");
    list.replaceChildren();
    if (!Array.isArray(data?.executions)) {item(list, "실행 기록 미확인", "—"); return;}
    if (!data.executions.length) item(list, "등록된 실행 없음", "—");
    for (const row of data.executions) {
      const li = document.createElement("li"), title = document.createElement("b");
      title.textContent = row.task_id;
      li.append(title);
      const details = document.createElement("dl");
      const fields = [["상태",executionLabel(row.state)],["담당",row.agent],["Run ID",row.run_id],
        ["오르카 작업 ID",row.orca_task_id],["출동 ID",row.dispatch_id],["승인 요청 ID",row.request_id],
        ["작업 상태",row.task_status && statusLabel(row.task_status)],
        ["직원 상태",row.worker_status && statusLabel(row.worker_status)],
        ["출동 상태",row.dispatch_status && statusLabel(row.dispatch_status)],
        ["터미널 상태",row.terminal_state && statusLabel(row.terminal_state)],["결과",row.result]];
      if (row.residual_possible === true) fields.push(["종료 확인","미확인 · 작업이 남아 있을 수 있어요."]);
      for (const [label,value] of fields) {
        if (!value) continue;
        const dt = document.createElement("dt"), dd = document.createElement("dd");
        dt.textContent = label; dd.textContent = value; details.append(dt,dd);
      }
      li.append(details);
      if (row.run_id && !["completed","done","cancelled","canceled","failed","stopped"].includes(row.state)) {
        const button = document.createElement("button");
        button.type = "button"; button.textContent = "중지 요청";
        button.disabled = !dispatchEnabled || stopping.has(row.task_id);
        button.onclick = () => stop(row, button);
        li.append(button);
      }
      list.append(li);
    }
  }
  function item(list, title, value, tone) {
    const li = document.createElement("li"), name = document.createElement("b"), meta = document.createElement("span");
    name.textContent = title;
    meta.textContent = value;
    if (tone) meta.dataset.tone = tone;
    li.append(name, meta);
    list.append(li);
  }
  const statusLabel = status => ({done:"완료", completed:"완료", running:"실행 중", pending:"대기",
    queued:"대기", failed:"실패", error:"오류", cancelled:"취소", canceled:"취소",
    idle:"대기", unknown:"상태 미제공", active:"활성", stopped:"중지", dispatched:"출동됨",
    ready:"준비됨", released:"해제", reclaimable:"회수 가능", retained:"유지됨", closed:"닫힘",
    release_unknown:"해제 미확인", release_pending:"해제 대기"})[status] || status || "상태 미제공";
  function sessionSummary(sessions) {
    if (!Array.isArray(sessions)) return "세션 확인 불가";
    if (!sessions.length) return "세션 없음";
    const counts = new Map();
    sessions.forEach(status => {
      const label = statusLabel(status);
      counts.set(label, (counts.get(label) || 0) + 1);
    });
    return Array.from(counts, ([label, count]) => label + " " + count + "건").join(", ");
  }
  function paintCoordination(coordination) {
    const roles = el("orcaCoordination"), leases = el("orcaLeases");
    roles.replaceChildren();
    leases.replaceChildren();
    const value = (input, empty = "미지정") => input === null ? empty :
      typeof input === "string" && input.trim() ? input : "미확인";
    const coordinationLabel = status => ({unassigned:"미지정", active:"활성", absent:"부재"})[status] || value(status, "미확인");
    const leaseLabel = state => ({active:"활성", unknown:"미확인", released:"해제"})[state] || value(state, "미확인");
    item(roles, "현재 지휘자", value(coordination?.commander));
    item(roles, "감시자 (Watcher)", value(coordination?.watcher));
    item(roles, "조정 상태", coordinationLabel(coordination?.status));
    if (!Array.isArray(coordination?.leases)) {
      item(leases, "실행권 미확인", "—");
      return;
    }
    if (!coordination.leases.length) item(leases, "등록된 실행권 없음", "—");
    coordination.leases.forEach(lease => {
      const row = document.createElement("li");
      const name = document.createElement("b");
      const detail = document.createElement("dl");
      name.textContent = "Task " + value(lease?.task_id);
      for (const [label, field] of [["엔진", "engine"], ["실행 ID", "execution_id"], ["상태", "state"]]) {
        const term = document.createElement("dt"), description = document.createElement("dd");
        term.textContent = label;
        description.textContent = field === "state" ? leaseLabel(lease?.[field]) : value(lease?.[field]);
        detail.append(term, description);
      }
      row.append(name, detail);
      leases.append(row);
    });
  }
  function paint(data) {
    const agents = el("orcaAgents"), runs = el("orcaRuns"), tasks = el("orcaTasks");
    [agents, runs, tasks].forEach(list => list.replaceChildren());
    if (!data) {
      [agents, runs, tasks].forEach(list => item(list,"데이터 미확인","—"));
      return;
    }
    (data.agents || []).forEach(a => {
      const install = a.installed === true ? "설치 감지" : a.installed === false ? "미설치" : "설치 확인 불가";
      const sessions = sessionSummary(a.sessions);
      item(agents, a.name || a.id, install + " · " + sessions,
        a.installed === true ? "good" : a.installed === false ? "bad" : "");
    });
    (data.runs || []).forEach(r => item(runs, r.id, (r.legacy === true ? "구형 · " : "") + statusLabel(r.status)));
    (data.tasks || []).forEach(t => item(tasks, t.id, statusLabel(t.status) + (t.run_id ? " · Run " + t.run_id : "")));
    [agents, runs, tasks].forEach(list => {
      if (!list.children.length) item(list, data.ok ? "조회된 항목 없음" : "데이터 미확인", "—");
    });
  }
  function age() {
    const valid = Number.isFinite(stamp) && stamp !== null && Date.now() >= stamp;
    const synced = el("orcaSynced");
    if (valid) {
      const date = new Date(stamp);
      const label = date.toLocaleDateString("ko-KR"), time = date.toLocaleTimeString("ko-KR");
      const datePart = document.createElement("span"), timePart = document.createElement("span");
      datePart.textContent = label;
      timePart.textContent = time;
      synced.replaceChildren(datePart, document.createTextNode(" "), timePart);
    } else {
      synced.textContent = "확인 전";
    }
    const elapsed = valid ? Math.floor((Date.now() - stamp) / 1000) : null;
    const overdue = delayed || (requestAt !== null && Date.now() - requestAt >= 30000) || (elapsed !== null && elapsed >= 30);
    el("orcaAge").textContent = (elapsed === null ? "—" : elapsed + "초 전") + (overdue ? " · 갱신 지연" : "");
    el("orcaAge").classList.toggle("orca-late", overdue);
    if (overdue) {
      dispatchEnabled = false;
      updateOrder();
      el("orcaExecutions").querySelectorAll("button").forEach(button => {button.disabled = true;});
    }
    renderCity();
  }
  async function refresh() {
    if (!active || busy || document.hidden) return;
    window.OfficeApprovals.refresh();
    busy = true;
    delayed = false;
    requestAt = Date.now();
    const version = generation;
    controller = new AbortController();
    const requestController = controller;
    const deadline = setTimeout(() => {
      delayed = true;
      age();
      requestController.abort();
    }, 30000);
    el("orcaRefresh").disabled = true;
    el("orcaRefresh").textContent = "조회 중…";
    try {
      const response = await fetch("api/orca", {cache:"no-store", signal:requestController.signal});
      if (!response.ok) throw Error("HTTP");
      const data = await response.json();
      if (!active || version !== generation) return;
      paintCoordination(data.coordination);
      paintExecutions(data);
      if (data.ok === true || data.error === "orca_partial") {
        snapshot = data;
        if (data.ok === true && !data.error && Number.isFinite(Date.parse(data.synced_at))) {
          stamp = Date.parse(data.synced_at);
        }
        paint(snapshot);
      }
      const connected = data.ok === true && !data.error;
      cityConnected = connected;
      el("orcaConnection").textContent = connected ? "오르카 연결됨" :
        data.error === "orca_partial" ? "오르카 일부 조회 실패" :
        data.error === "orca_unavailable" ? "오르카 미응답" : failures[data.reason] || failures.unknown;
      el("orcaConnection").dataset.tone = connected ? "good" : "bad";
      el("orcaNotice").textContent = connected ? "" : (snapshot && data.error !== "orca_partial" ? "이전 조회 결과를 표시하고 있어요." : "확인된 데이터만 표시합니다.");
    } catch (_) {
      if (active && version === generation) {
        cityConnected = false;
        paintCoordination(null);
        paintExecutions(null);
        el("orcaConnection").textContent = failures.unknown;
        el("orcaConnection").dataset.tone = "bad";
        el("orcaNotice").textContent = snapshot ? "이전 조회 결과를 표시하고 있어요." : "연결 상태를 다시 확인해 주세요.";
      }
    } finally {
      clearTimeout(deadline);
      controller = null;
      requestAt = null;
      busy = false;
      el("orcaRefresh").disabled = false;
      el("orcaRefresh").textContent = "새로고침";
      age();
      if (active && version !== generation) refresh();
    }
  }
  async function save(mode) {
    if (writing) return;
    writing = true;
    launcher.disabled = true;
    el("orcaBack").disabled = true;
    try {
      const response = await fetch("api/settings", {method:"POST", headers:{"Content-Type":"application/json"},
        body:JSON.stringify({office_mode:mode, orca_theme:"default"})});
      const data = await response.json();
      if (!response.ok || !data.ok || data.settings?.office_mode !== mode) throw Error("save");
      el("orcaSetting").textContent = "";
    } catch (_) {
      el("orcaSetting").textContent = "화면 설정 저장 실패 · 다시 열면 이전 설정을 사용할 수 있어요.";
      launcher.title = "화면 설정 저장 실패";
    } finally {
      writing = false;
      launcher.disabled = false;
      el("orcaBack").disabled = false;
    }
  }
  function mode(next, persist) {
    if (next === active) return;
    active = next;
    generation++;
    document.body.classList.toggle("orca-on", active);
    pane.hidden = !active;
    if (active) {
      previousChef = document.body.classList.contains("chef-on");
      if (previousChef) window.__CHEF_UI?.setMode("normal", false);
      window.OFFICE_LIFE?.pause();
      window.HOLO?.suspend();
      for (const child of document.body.children) {
        if (child === pane || child.id === "approvalNotice" || child.tagName === "SCRIPT") continue;
        inerted.set(child, child.inert);
        child.inert = true;
      }
      paint(snapshot);
      cityConnected = false;
      selectCity(true);
      paintExecutions(null);
      paintCoordination(null);
      age();
      refresh();
      timer = setInterval(refresh, refreshMs);
      ageTimer = setInterval(age, 1000);
      el("orcaBack").focus();
    } else {
      clearInterval(timer);
      clearInterval(ageTimer);
      if (controller) controller.abort();
      for (const [child, previous] of inerted) child.inert = previous;
      inerted.clear();
      if (previousChef) window.__CHEF_UI?.setMode("chef", false);
      else {
        window.OFFICE_LIFE?.resume();
        window.HOLO?.resume();
      }
      launcher.focus();
    }
    if (persist) save(active ? "orca" : "bridge");
  }
  function placeLauncher() {
    const modes = el("chefModeSw");
    if (modes) {
      launcher.classList.remove("tool");
      modes.classList.add("orca-modes");
      modes.append(launcher);
    }
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", placeLauncher);
  else placeLauncher();
  launcher.addEventListener("click", () => {settingTouched = true; mode(true,true);});
  window.openOrcaCity = () => { settingTouched = true; mode(true,true); selectCity(true); };
  el("orcaBack").addEventListener("click", () => {settingTouched = true; mode(false,true);});
  el("orcaRefresh").addEventListener("click", refresh);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });
  fetch("api/settings", {cache:"no-store"}).then(r => r.json()).then(data => {
    if (!settingTouched && data.ok && data.settings?.office_mode === "orca") mode(true,false);
  }).catch(() => {});
})();
