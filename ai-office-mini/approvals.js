(function () {
  "use strict";
  const labels = {
    pending: "승인 대기", approved: "승인됨", granted: "승인됨",
    rejected: "거절됨", denied: "거절됨", expired: "만료", cancelled: "취소됨", claimed: "실행권 선점", receipt: "실행 결과",
    requested: "승인 요청", created: "승인 요청", decided: "승인 결정",
    "approval.pending": "승인 요청", "approval.requested": "승인 요청",
    "approval.approved": "승인됨", "approval.granted": "승인됨",
    "approval.rejected": "거절됨", "approval.expired": "만료"
  };
  const failures = {auth:"브리지 인증 실패", not_configured:"브리지 연결 설정 필요",
    bridge_down:"PC 브리지 중단", tunnel_down:"터널 연결 실패", http_404:"승인 API 경로 없음"};
  const reason = "결정할 때 회장 소유자 인증 키를 직접 입력하세요.";
  const panels = new Set();
  const seen = new Set();
  try {
    for (const id of JSON.parse(localStorage.getItem("office.approval.events") || "[]")) seen.add(id);
  } catch (_) {}
  let data = null, state = "조회 중", busy = null, toastTimer;
  const notice = document.createElement("aside");
  notice.id = "approvalNotice";
  notice.hidden = true;
  notice.setAttribute("role", "status");
  notice.setAttribute("aria-live", "polite");
  document.body.append(notice);
  function node(tag, text, cls) {
    const el = document.createElement(tag);
    if (text != null) el.textContent = text;
    if (cls) el.className = cls;
    return el;
  }
  function show(value) {
    return Array.isArray(value) ? value.join(", ") : value || "미제공";
  }
  function time(value) {
    return Number.isFinite(Date.parse(value)) ? new Date(value).toLocaleString("ko-KR") : "미제공";
  }
  function eventLabel(event) {
    return labels[event.kind] || labels[event.status] || event.kind || "승인 상태 변경";
  }
  function notify(events) {
    try { for (const id of JSON.parse(localStorage.getItem("office.approval.events") || "[]")) seen.add(id); } catch (_) {}
    const fresh = [];
    for (const event of events) {
      if (!event.id || seen.has(event.id)) continue;
      seen.add(event.id);
      fresh.push(event);
    }
    if (!fresh.length) return;
    try { localStorage.setItem("office.approval.events", JSON.stringify([...seen])); } catch (_) {}
    notice.textContent = fresh.length === 1 ? eventLabel(fresh[0]) : `승인 알림 ${fresh.length}건`;
    notice.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { notice.hidden = true; }, 5000);
  }
  let controller;
  function decision() {
    if (!controller && window.makeOrcaDecision) controller = window.makeOrcaDecision({
      send: (id,choice,idem,key) => fetch("api/approvals/" + encodeURIComponent(id) + "/decide", {
        method:"POST", headers:{"Content-Type":"application/json","X-Office-Approval-Key":key},
        body:JSON.stringify({channel:"phone",decision:choice,idempotency_key:idem})
      }),
      read: async () => (await fetch("api/approvals",{cache:"no-store"})).json(),
      update: (next,id) => {if(next) data=next; else if(data) data={...data,items:data.items.filter(row=>row.id!==id)};},
      repaint: render
    });
    return controller;
  }
  function paint(panel) {
    panel.replaceChildren();
    panel.classList.add("approval-panel");
    panel.append(node("h2", "승인 현황"));
    const status = node("p", state, "approval-state");
    status.setAttribute("role", "status");
    panel.append(status, node("p", "마지막 동기화 " + (data ? time(data.synced_at) : "확인 전"), "approval-stamp"));
    const refresh = node("button", "승인 새로고침", "approval-refresh");
    refresh.type = "button";
    refresh.onclick = () => request();
    panel.append(refresh);
    if (!data) return;
    const control = decision();
    const visible = control ? control.filter(data).items : data.items;
    const pending = visible.filter(row => control?.pending(row)).length;
    panel.append(node("h3", "승인 대기 " + pending + "건"), node("p", reason, "approval-reason"));
    if (!data.items.length) panel.append(node("p", "등록된 승인 요청 없음", "approval-empty"));
    else if (!pending) panel.append(node("p", "대기 중인 승인 없음", "approval-empty"));
    const list = node("div", null, "approval-list");
    if (control?.status()) panel.append(node("p",control.status(),"approval-state"));
    for (const row of visible) {
      if (["pending","approval_pending"].includes(row.status) && !control?.pending(row)) continue;
      const card = node("article", null, "approval-card");
      card.append(node("strong", labels[row.status] || row.status || "상태 미제공"),
        node("p", show(row.summary)));
      const detail = node("dl");
      for (const [label, value] of [["요청 ID", row.id], ["요청 모드", row.mode], ["요청자", row.caller],
        ["범위", row.scope], ["대상", row.target], ["요청 시각", time(row.created_at)], ["만료 시각", time(row.expires_at)], ["결정 시각", time(row.decided_at)]]) {
        detail.append(node("dt", label), node("dd", show(value)));
      }
      card.append(detail);
      if (control?.pending(row) && state === "승인 동기화 완료") card.append(control.controls(row));
      list.append(card);
    }
    panel.append(list);
  }
  function pendingRows() {
    return state === "승인 동기화 완료" && data ? data.items.filter(row => decision()?.pending(row)) : null;
  }
  function render() {
    for (const panel of panels) {
      if (panel.isConnected) paint(panel);
      else panels.delete(panel);
    }
    document.dispatchEvent(new Event("office-approvals-updated"));
  }
  async function request() {
    if (document.hidden) return;
    if (busy) return busy;
    busy = (async () => {
      const ctrl = new AbortController();
      const timeout = setTimeout(() => ctrl.abort(), 20000);
      try {
        const response = await fetch("api/approvals", {cache:"no-store", signal:ctrl.signal});
        const next = await response.json();
        if (!response.ok || next.ok !== true || !Array.isArray(next.items) || !Array.isArray(next.events))
          throw new Error(next.reason || "unknown");
        data = decision()?.filter(next) || next;
        state = "승인 동기화 완료";
        notify(next.events);
      } catch (err) {
        state = (err.message in failures ? failures[err.message] : "승인 조회 실패") +
          (data ? " · 이전 결과 표시" : " · 데이터를 확인할 수 없어요");
      } finally {
        clearTimeout(timeout);
        busy = null;
        render();
      }
    })();
    return busy;
  }
  window.OfficeApprovals = {
    mount(panel) {
      for (const old of panels) if (!old.isConnected) panels.delete(old);
      panels.add(panel);
      paint(panel);
      if (!data) request();
    },
    unmount(panel) { panels.delete(panel); },
    pendingRows,
    snapshot() { return state === "승인 동기화 완료" ? (decision()?.filter(data) || data) : null; },
    refresh: request
  };
  document.addEventListener("visibilitychange", () => { if (!document.hidden) request(); });
  setInterval(request, 12000);
  setInterval(() => {if (data?.items.some(row => ["pending","approval_pending"].includes(row.status) && row.expires_at && Date.parse(row.expires_at)<=Date.now())) render();},1000);
})();
