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
