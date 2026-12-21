(function () {
  "use strict";
  const cityCompanies = [["codex","코덱스"],["claude","클로드"],["gemini","제미나이"],["grok","그록"]];
  const cityTerminal = new Set(["completed","done","succeeded","cancelled","canceled","failed","stopped","released","closed"]);
  const cityWorking = new Set(["running","working","active"]);
  const cityMoving = new Set([...cityWorking,"dispatched","starting"]);
  const cityPending = new Set(["pending","approval_pending","approval_required"]);
  const cityBlocked = new Set([...cityPending,"waiting","blocked","queued"]);
  const cityUncertain = new Set(["unknown","stop_requested","stop_unconfirmed","stopping"]);
  const cityKnown = new Set([...cityTerminal,...cityMoving,...cityBlocked,...cityUncertain,"reserved","run_created","task_created","idle","ready","retained","reclaimable"]);
  const cityIds = new Set(cityCompanies.map(([id]) => id));
  const identifier = value => typeof value === "string" && !!value.trim();
  function timely(value) {
    const elapsed = Date.now() - Date.parse(value);
    return Number.isFinite(elapsed) && elapsed >= 0 && elapsed < 30000;
  }
  window.orcaCityModel = function(snapshot, approval, cityConnected) {
    const fresh = cityConnected === true && snapshot?.ok === true && !snapshot.error &&
      approval?.ok === true && Array.isArray(snapshot.executions) && Array.isArray(approval.items) &&
      timely(snapshot.synced_at) && timely(approval.synced_at);
    const rows = fresh && Array.isArray(snapshot.executions) ? snapshot.executions : null;
    const approvals = fresh ? approval.items.filter(row => row && typeof row === "object") : [];
    const closedApprovals = new Set(approvals.filter(row => ["approved","denied","rejected","expired","cancelled","canceled"].includes(row.status)).map(row => row.id));
    const pending = fresh ? approvals.filter(row => cityPending.has(row.status) && !closedApprovals.has(row.id) &&
      (!row.expires_at || (Number.isFinite(Date.parse(row.expires_at)) && Date.parse(row.expires_at) > Date.now()))) : null;
    const invalidExpiry = approvals.filter(row => cityPending.has(row.status) && row.expires_at && !Number.isFinite(Date.parse(row.expires_at)));
    const remoteUnconfirmed = fresh ? approvals.filter(row =>
      row.mode === "orca" && ["approved","denied"].includes(row.status) && row.execution_status !== "completed") : [];
    const states = row => [row.state,row.task_status,row.worker_status,row.dispatch_status];
    const terminal = row => states(row).some(state => cityTerminal.has(state));
    const matches = (row, request) => (request.id && request.id === row.request_id) ||
      (request.bridge_id && request.bridge_id === row.task_id) ||
      (request.dispatch_id && [row.dispatch_id, `orca:${row.task_id}`].includes(request.dispatch_id)) ||
      (request.task_id && [row.orca_task_id,row.task_id].includes(request.task_id));
    const blocked = row => [...(pending || []),...remoteUnconfirmed,...invalidExpiry].some(request => matches(row, request));
    const validRows = (rows || []).filter(row => row && typeof row === "object");
    const sameExecution = (a,b) => ["task_id","orca_task_id","dispatch_id"].some(field => identifier(a[field]) && a[field] === b[field]);
    const ended = validRows.filter(terminal);
    const current = validRows.filter(row => !terminal(row) && !ended.some(other => sameExecution(row,other)));
    const companyFor = request => {
      const matched = new Set(validRows.filter(row => matches(row,request) && cityIds.has(row.agent)).map(row => row.agent));
      if (cityIds.has(request.target)) matched.add(request.target);
      return matched.size === 1 ? [...matched][0] : null;
    };
    const relevantPending = (pending || []).filter(request => !ended.some(row => matches(row,request)));
    const relevantInvalidExpiry = invalidExpiry.filter(request => !ended.some(row => matches(row,request)));
    const unknownApproval = request => !identifier(request.id) || !companyFor(request);
    const unknownOwner = rows && (validRows.length !== rows.length || current.some(row => !cityIds.has(row.agent)));
    const unknownPending = fresh && (approvals.length !== approval.items.length || relevantPending.some(request =>
      unknownApproval(request) || relevantPending.some(other => other.id === request.id && companyFor(other) !== companyFor(request))));
    const companies = cityCompanies.map(([id,name]) => {
      const owned = rows ? current.filter(row => row.agent === id) : null;
      const live = owned?.filter(row => !blocked(row) && !states(row).some(state => cityBlocked.has(state)));
      const uncertain = !owned || unknownOwner || owned.some(row => !row.state || states(row).some(state => state && (cityUncertain.has(state) || !cityKnown.has(state))) ||
        current.some(other => sameExecution(row,other) && row.agent !== other.agent));
      const counted = (field, predicate, unknown) => live && !live.some(unknown) ?
        (uncertain || live.some(row => predicate(row) && !identifier(row[field])) ? null :
          new Set(live.filter(predicate).map(row => row[field])).size) : null;
      const unclear = row => !identifier(row.task_id) || !row.state ||
        (cityWorking.has(row.state) && !row.task_status && !row.worker_status);
      const active = counted("task_id", row => cityWorking.has(row.task_status) || cityWorking.has(row.worker_status), unclear);
      const staff = counted("dispatch_id", row => cityWorking.has(row.worker_status),
        row => !!row.dispatch_id && (!row.worker_status || row.worker_status === "unknown"));
      const moving = unknownPending || relevantInvalidExpiry.some(request => !companyFor(request) || companyFor(request) === id) ? null : counted("dispatch_id", row =>
        (cityMoving.has(row.dispatch_status) || cityMoving.has(row.worker_status) || cityMoving.has(row.task_status)),
        row => !!row.dispatch_id && ![row.dispatch_status,row.worker_status,row.task_status].some(state => state && state !== "unknown"));
      const waiting = !pending || unknownPending || relevantInvalidExpiry.some(request => !companyFor(request) || companyFor(request) === id) ? null :
        new Set(relevantPending.filter(request => companyFor(request) === id).map(row => row.id)).size;
      return {id,name,active,staff,waiting,moving};
    });
    const coord = fresh ? snapshot.coordination : null;
    const commanders = [["mallang","말랑이"],["mungchi","뭉치"]].map(([id,name]) => ({id,name,
      active: coord?.status === "active" && ["말랑이","뭉치"].includes(coord.commander) ? coord.commander === name :
        ["absent","unassigned"].includes(coord?.status) ? false : null}));
    return {fresh,companies,commanders};
  };
})();
(function () {
  "use strict";
  window.makeOrcaDecision = function ({send, read, update, repaint}) {
    const settled = new Map(), keys = new Map();
    let busy = false, message = "";
    const pending = row => row && ["pending","approval_pending"].includes(row.status) &&
      !settled.has(row.id) && (!row.expires_at || Date.parse(row.expires_at) > Date.now());
    const filter = data => {
      if (!data || !Array.isArray(data.items)) return data;
      for (const row of data.items) {
        if (["approved","denied","rejected","cancelled","canceled","expired"].includes(row.status) &&
            !(settled.has(row.id) && settled.get(row.id) === null)) settled.set(row.id,row);
      }
      const items = data.items.flatMap(row => {
        if (!settled.has(row.id)) return [row];
        const known = settled.get(row.id);
        if (known === null) return [];
        return ["pending","approval_pending"].includes(row.status) ? [known] : [row];
      });
      return {...data,items};
    };
    async function decideApproval(row, decision, key) {
      if (busy || !pending(row)) return;
      busy = true; message = "결정 확인 중"; repaint();
      const fingerprint = row.id + ":" + decision;
      if (!keys.has(fingerprint)) keys.set(fingerprint, Array.from(crypto.getRandomValues(new Uint8Array(16)), n => n.toString(16).padStart(2,"0")).join(""));
      try {
        const response = await send(row.id, decision, keys.get(fingerprint), key);
        const result = await response.json();
        if (response.status === 410 && [result.code,result.error].includes("approval_expired")) {
          settled.set(row.id,null);
          update(null, row.id);
          message = "승인 요청 만료";
        } else {
          const data = await read();
          const expected = decision === "approve" ? "approved" : "denied";
          if (data?.ok === true && Array.isArray(data.items)) {
            const verified = data.items.some(item => item.id === row.id && item.status === expected) &&
                !data.items.some(item => item.id === row.id && ["pending","approval_pending"].includes(item.status));
            update(filter(data));
            if (verified && response.status === 200 && result.ok === true) {
              message = decision === "approve" ? "승인 확인 완료" : "거절 확인 완료";
            } else if (verified) {
              message = "대기 해소 확인 · " + (decision === "approve" ? "실행 재개 미확인" : "결정 응답 미확인");
            } else message = "결정 결과 미확인 · 목록을 확인해 주세요";
          } else message = "결정 결과 미확인 · 승인 목록 조회 실패";
        }
      } catch (_) { message = "결정 결과 미확인 · 다시 확인해 주세요"; }
      finally { busy = false; repaint(); }
    }
    function controls(row) {
      const box = document.createElement("div");
      box.className = "approval-actions orca-decision-actions";
      for (const [label, decision] of [["승인","approve"],["거절","deny"]]) {
        const button = document.createElement("button");
        button.type = "button"; button.textContent = label; button.disabled = busy;
        button.onclick = () => {
          if (busy || !pending(row)) return;
          const modal = document.createElement("dialog");
          modal.className = "orca-decision-dialog";
          const form = document.createElement("form");
          const title = document.createElement("strong");
          title.textContent = label + " 결정 · " + row.id;
          const summary = document.createElement("p");
          summary.textContent = row.summary || "";
          const field = document.createElement("label");
          field.textContent = "회장 소유자 인증 키";
          const input = document.createElement("input");
          input.type = "password"; input.required = true; input.autocomplete = "off";
          field.append(input);
          const confirm = document.createElement("button");
          confirm.type = "submit"; confirm.textContent = label + " 결정 전송";
          const cancel = document.createElement("button");
          cancel.type = "button"; cancel.textContent = "취소";
          cancel.onclick = () => modal.close();
          form.append(title,summary,field,confirm,cancel); modal.append(form); document.body.append(modal);
          modal.addEventListener("close", () => {input.value = ""; modal.remove();}, {once:true});
          form.onsubmit = event => {
            event.preventDefault();
            const key = input.value; input.value = ""; modal.close();
            if (key) decideApproval(row, decision, key);
          };
          modal.showModal();
        };
        box.append(button);
      }
      return box;
    }
    return {pending,filter,controls,status:()=>message};
  };
  window.orcaCompanyResults = function (snapshot) {
    return [["codex","코덱스"],["claude","클로드"],["gemini","제미나이"],["grok","그록"]].map(([id,name]) => {
      const row = snapshot?.executions?.find(item => item.agent === id);
      const state = ({completed:"완료",failed:"실패",cancelled:"취소",running:"진행 중"})[row?.state] || row?.state || "기록 없음";
      return [name, row ? state + " · " + (row.result || "응답 미확인") : state];
    });
  };
})();
