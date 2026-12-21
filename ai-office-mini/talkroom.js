/* P2-S9. One mounted room, independent read schedules, one durable write queue. */
(function () {
  "use strict";
  const tabs = {all:"전체", crew:"4대장", muse:"말랑이", user:"내 지시", approval:"승인대기"};
  const places = {board:"4대장 보드", mailbox:"말랑이 우체통", chef:"셰프", both:"보드 + 우체통"};
  const delays = [5, 15, 45, 120, 300];
  let room, tab = "all", job = "";

  function element(tag, cls, text) {
    const node = document.createElement(tag);
    node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  }

  function retryDelay(n, response) {
    const value = response?.headers.get("Retry-After");
    if (value) {
      const ms = /^\d+$/.test(value) ? Number(value) * 1000 : Date.parse(value) - Date.now();
      if (Number.isFinite(ms)) return Math.max(100, ms);
    }
    return delays[Math.min(n, 4)] * (800 + Math.random() * 400);
  }

  function openQueue() {
    return new Promise((resolve, reject) => {
      const req = indexedDB.open("office.talk.v1", 1);
      req.onupgradeneeded = () => req.result.createObjectStore("pending", {keyPath:"id"});
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error);
    });
  }

  function transaction(db, action, value) {
    return new Promise((resolve, reject) => {
      const tx = db.transaction("pending", action === "getAll" ? "readonly" : "readwrite");
      const store = tx.objectStore("pending");
      const req = action === "getAll" ? store.getAll() : store[action](value);
      tx.oncomplete = () => resolve(req.result);
      tx.onabort = () => reject(tx.error);
    });
  }

  function mount(el) {
    const schema = window.OfficeTalk;
    if (room || !el || !schema) return false;
    const host = element("section", "tr-room");
    host.setAttribute("aria-label", "통합 톡방");
    host.innerHTML = '<div class="tr-head"><strong>통합 톡방</strong><select aria-label="보드 안건"></select></div>' +
      '<div class="tr-tabs" role="tablist" aria-label="대화 필터"></div>' +
      '<div class="tr-notice" role="status" hidden></div>' +
      '<div class="tr-feed" role="tabpanel" tabindex="0" aria-label="대화"></div>' +
      '<div class="tr-compose"><div class="tr-target"><button type="button" aria-expanded="false"></button>' +
      '<button type="button" class="tr-cancel" hidden>답장 취소</button></div>' +
      '<div class="tr-choices" hidden></div><div class="tr-line">' +
      '<textarea rows="1" maxlength="8000" aria-label="메시지" placeholder="메시지 입력 · @로 대상 지정"></textarea>' +
      '<button type="button" class="tr-send" aria-label="전송"><svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">' +
      '<path d="M12 20V4M5 11l7-7 7 7" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg></button></div></div>';
    el.replaceChildren(host);
    const get = s => host.querySelector(s);
    const feed = get(".tr-feed"), input = get("textarea"), select = get("select");
    const target = get(".tr-target button"), choices = get(".tr-choices"), send = get(".tr-send");
    const channels = new Map(), controllers = new Set(), errors = new Map();
    let topic = "", self = "", reply, choice, composing = false, busy = false;
    let alive = true, active = false, epoch = 0, clock, db, queue = [], draining = false;
    let retryTimer, retryAt = 0, attempts = 0, mailTime = 0, issue = "";
    let parts = {board:[], talk:[], events:[], jobs:[], live:[], mail:[], queued:[], sent:[]};
    // P3-S12: 새 talk id 진입 하이라이트용(첫 그리기 전에는 전부 기존 것으로 본다) · live 행 첫 관측 시각.
    let known = null;
    const liveSeen = new Map();
    let counts = {}, rows = [], filtered = [], start = 0, signature = "", previousLength = 0;
    const visible = () => !document.hidden && el.offsetParent !== null &&
      el.getBoundingClientRect().width > 0 && el.getBoundingClientRect().height > 0;

    async function request(path, body) {
      const ctrl = new AbortController();
      controllers.add(ctrl);
      const timeout = setTimeout(() => ctrl.abort(), 10000);
      try {
        const res = await fetch("api/" + path, {cache:"no-store", signal:ctrl.signal,
          ...(body && {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body)})});
        const data = await res.json().catch(() => null);
        if (!res.ok || !data || data.ok === false || data.online === false) {
          const code = data?.reason || data?.code || "";
          const permanent = (res.status >= 400 && res.status < 500 && ![408,429].includes(res.status)) ||
            /^(auth|topic_closed|topic_not_found|bad_reply_to|forbidden_role|idempotency_conflict)$/.test(code);
          throw Object.assign(new Error(code || "연결 지연"), {res, data, permanent});
        }
        return data;
      } finally {
        clearTimeout(timeout);
        controllers.delete(ctrl);
      }
    }

    function notice() {
      const bar = get(".tr-notice");
      const age = mailTime ? "마지막 동기화 " + Math.max(0, Math.floor((Date.now()-mailTime)/1000)) + "초 전" : "동기화 대기";
      const lines = [];
      if (errors.has("mail")) lines.push("우체통 지연 중 · " + age);
      if ([...errors.keys()].some(k => k !== "mail")) lines.push("일부 대화 연결 지연");
      if (issue) lines.push(issue);
      bar.textContent = lines.join("\n");
      bar.hidden = !lines.length;
    }

    function channel(name, interval, read) {
      const c = {due:0, failures:0};
      channels.set(name, c);
      c.poll = async function () {
        clearTimeout(c.timer);
        if (!active || c.loading || !visible()) return;
        const remaining = c.due - Date.now();
        if (remaining > 0) {
          c.timer = setTimeout(c.poll, remaining);
          return;
        }
        const version = epoch;
        c.loading = true;
        try {
          const apply = await read();
          if (version !== epoch) return;
          apply();
          errors.delete(name);
          c.failures = 0;
          c.due = Date.now() + interval;
        } catch (e) {
          if (version !== epoch) return;
          if (name === "mail" && e.data?.syncedAt) setMail(e.data);
          errors.set(name, e.message);
          c.due = Date.now() + retryDelay(c.failures++, e.res);
        } finally {
          c.loading = false;
          if (active) {
            render();
            c.timer = setTimeout(c.poll, Math.max(0, c.due - Date.now()));
          }
        }
      };
    }

    function normalize(source, items, context) {
      const result = [];
      for (const raw of items) {
        try { result.push(schema.normalize(source, raw, context)); }
        catch { /* Ignore only malformed rows, not a whole source. */ }
      }
      return result;
    }

    function setMail(data) {
      parts.mail = normalize("mailbox", data.rows || []);
      mailTime = data.syncedAt * 1000 || Date.now();
    }
    function queued(item) {
      return schema.normalize("mailbox", {...item, author:{id:"user", role:"user"},
        syncState:"queued_retry"});
    }
    channel("mail", 90000, async () => {
      const data = await request("talk/mailbox");
      return () => setMail(data);
    });
    channel("outbox", 15000, async () => {
      const data = await request("talk/outbox");
      return () => { parts.queued = data.items.map(queued); };
    });
    channel("board", 15000, async () => {
      const ext = await request("pc/ext");
      const topics = ext.board?.topics || [];
      const open = topics.filter(t => t.status !== "closed");
      const id = topic || (open.length === 1 ? open[0].id : "");
      const board = id ? await request("pc/board?id=" + encodeURIComponent(id)) : {};
      return () => {
        self = ext.whoami?.id || "";
        topic = id;
        select.replaceChildren(new Option("안건 선택", ""));
        for (const t of topics) select.add(new Option(t.title, t.id));
        select.value = id;
        parts.board = normalize("board", (board.messages || []).map(m =>
          self && m.author?.id === self ? {...m, role:"user"} : m), {topicId:id});
      };
    });
    channel("jobs", 20000, async () => {
      const data = await request("chef/jobs");
      return () => {
        parts.jobs = normalize("exec", data.jobs.map(j => ({
          ...j, author:"chef", kind:j.status === "approval_pending" ? "approval" : "status",
          status:j.status === "approval_pending" ? "pending" : j.status
        })));
      };
    });
    channel("talk", 8000, async () => {
      if (!job) return () => {};
      const data = await request("chef/talk?job_id=" + encodeURIComponent(job));
      return () => { parts.talk = normalize("chef", data.talk || data.messages || [], {jobId:job}); };
    });
    channel("events", 12000, async () => {
      if (!job) return () => {};
      const data = await request("chef/events?job_id=" + encodeURIComponent(job));
      return () => {
        const events = (data.events || []).map(e => ({...e, kind:e.kind || "status",
          text:e.text || e.payload?.message || e.payload?.summary || e.type}));
        for (const a of data.approvals || []) {
          events.push({...a, event_id:"approval-" + a.approval_id, kind:"approval",
            author:"chef", text:a.summary || "작업 승인 요청"});
        }
        parts.events = normalize("chef", events, {jobId:job});
      };
    });

    // P3-S12: PC 라이브 말풍선을 말풍선과 같은 id(exec:<job_id>)로 싣는다. 한 작업 = 한 행.
    channel("live", 10000, async () => {
      const data = await request("pc/live");
      return () => {
        const clean = window.OfficeBubble?.clean || (s => s);
        const byJob = new Map();
        for (const a of data.agents || []) {
          const id = String(a.talk_id || (a.job_id ? "exec:" + a.job_id : ""));
          const text = a.bubble ? String(clean(a.bubble) || "") : "";
          if (!/^exec:.+/.test(id) || !text) continue;
          if (!byJob.has(id)) byJob.set(id, []);
          byJob.get(id).push({key:a.key, name:a.name || a.key, text});
        }
        const live = [];
        for (const [id, said] of byJob) {
          // 같은 id 는 첫 관측 시각을 유지해 폴링마다 순서가 흔들리지 않게 한다.
          if (!liveSeen.has(id)) liveSeen.set(id, Date.now());
          live.push({sourceId:id, author:said.length === 1 ? said[0].key : "system", kind:"chat",
            createdAt:liveSeen.get(id),
            text:said.length === 1 ? said[0].text : said.map(s => s.name + ": " + s.text).join("\n")});
        }
        parts.live = normalize("exec", live);
      };
    });

    function destination() {
      const route = schema.route(input.value, reply, choice);
      const id = reply ? reply.threadKey.slice(reply.threadKey.indexOf(":")+1) :
        route === "chef" ? job : topic;
      if (!route || (route !== "mailbox" && !id)) return null;
      return {route, id};
    }
    function updateTarget() {
      const dest = destination();
      target.textContent = "받는 곳: " + (dest ? places[dest.route] : "대상 선택") +
        (reply ? " · " + reply.author.name + "에게 답장" : " ▾");
      get(".tr-cancel").hidden = !reply;
      send.disabled = busy || !input.value.trim();
      if (!dest && input.value.trim()) toggleChoices(true);
    }
    function toggleChoices(show) {
      choices.hidden = !show;
      target.setAttribute("aria-expanded", String(show));
      for (const button of choices.children) {
        const key = button.dataset.place;
        button.disabled = key === "chef" ? !job : key !== "mailbox" && !topic;
      }
    }
    for (const [key, name] of Object.entries(places)) {
      const button = element("button", "", name);
      button.type = "button";
      button.dataset.place = key;
      button.onclick = () => {
        choice = key;
        toggleChoices(false);
        updateTarget();
        input.focus();
      };
      choices.append(button);
    }
    target.onclick = () => { if (!reply) toggleChoices(choices.hidden); };
    get(".tr-cancel").onclick = () => { reply = null; updateTarget(); };
    select.onchange = () => {
      topic = select.value;
      parts.board = [];
      restart();
    };
    const buttons = new Map();
    const badge = element("span", "tr-badge", "0");
    for (const [key, name] of Object.entries(tabs)) {
      const b = element("button", "", name);
      b.type = "button";
      b.setAttribute("role","tab");
      if (key === "approval") b.append(badge);
      b.onclick = () => setTab(key);
      b.onkeydown = e => {
        if (!["ArrowLeft","ArrowRight"].includes(e.key)) return;
        e.preventDefault();
        const keys = Object.keys(tabs);
        setTab(keys[(keys.indexOf(key) + (e.key === "ArrowLeft" ? 4 : 1)) % 5]);
        buttons.get(tab).focus();
      };
      buttons.set(key,b);
      get(".tr-tabs").append(b);
    }

    function bubble(row) {
      const mine = row.author.role === "user";
      const node = element("article", "tr-bubble" + (mine ? " tr-own" : ""));
      node.dataset.id = row.id;
      node.dataset.talkId = row.id;   // 말풍선·셰프 피드의 data-talk-id 와 같은 값
      if (known && !known.has(row.id)) {
        const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
        node.animate?.(calm ? [{opacity:.4}, {opacity:1}] :
          [{opacity:0, transform:"translateY(6px)"}, {opacity:1, transform:"none"}],
          {duration:calm ? 120 : 160, easing:"ease-out"});
      }
      const meta = element("div", "tr-meta");
      const author = element("b", "", row.author.name);
      author.style.color = "var(" + row.author.colorToken + ", var(--fg-primary))";
      const label = {board:"보드", chef:"셰프", exec:"작업", mailbox:"우체통"}[row.source];
      const date = new Date(row.createdAt);
      meta.append(author);
      if (row.author.name !== label) meta.append(element("span", "", label));
      meta.append(element("time", "",
        date.toLocaleTimeString("ko-KR",{hour12:false, hour:"2-digit", minute:"2-digit"})));
      node.append(meta);
      if (row.kind === "approval" && row.status === "pending") {
        const current = row.threadKey === "chef:" + job || row.id === "exec:" + job;
        node.classList.add("tr-pending");
        node.append(element("strong", "", current ? "현재 작업 · 승인 대기" : "승인 대기"));
      }
      if (row.replyTo) node.append(element("small", "", "답장 · " +
        (rows.find(x => x.id === row.replyTo)?.text.slice(0,40) || "이전 대화")));
      node.append(element("div","tr-body",row.text || (row.media.length ? "첨부 파일" : label)));
      const foot = element("div","tr-foot");
      if (row.clockSkew) foot.append(element("span","","시각 불일치"));
      const state = {queued_retry:"전송 대기", sending:"보내는 중", failed:"전송 실패"}[row.syncState];
      if (state) foot.append(element("span","",state));
      if (row.syncState === "synced") {
        const button = element("button","","답장");
        button.type = "button";
        button.onclick = () => {
          reply = row;
          choice = null;
          toggleChoices(false);
          updateTarget();
          input.focus();
        };
        foot.append(button);
      }
      node.append(foot);
      return node;
    }

    // Recycle a variable-height window. Keep the first visible row anchored when shifting.
    let approvalPanel;
    function paint(tail) {
      if (tab === "approval" && window.OfficeApprovals) {
        if (!approvalPanel) {
          approvalPanel = element("section", "tr-approvals");
          feed.replaceChildren(approvalPanel);
          window.OfficeApprovals.mount(approvalPanel);
        }
        return;
      }
      if (approvalPanel) {
        window.OfficeApprovals.unmount(approvalPanel);
        approvalPanel = null;
      }
      const anchor = !tail && [...feed.children].find(n => n.offsetTop + n.offsetHeight > feed.scrollTop);
      const delta = anchor && anchor.offsetTop - feed.scrollTop;
      feed.replaceChildren(...filtered.slice(start,start+200).map(bubble));
      if (!filtered.length) feed.append(element("div","tr-empty",
        tab === "approval" ? "대기 중인 승인이 없습니다." : "표시할 대화가 없습니다."));
      if (known || rows.length) known = new Set(rows.map(r => r.id));
      const match = anchor && [...feed.children].find(n => n.dataset.id === anchor.dataset.id);
      if (tail) feed.scrollTop = feed.scrollHeight;
      else if (match) feed.scrollTop = match.offsetTop - delta;
    }
    feed.onscroll = () => {
      if (tab === "approval" && window.OfficeApprovals) return;
      if (feed.scrollTop < 60 && start > 0) {
        start = Math.max(0, start-80);
        paint(false);
      } else if (feed.scrollHeight-feed.clientHeight-feed.scrollTop < 60 && start+200 < filtered.length) {
        start = Math.min(filtered.length-200,start+80);
        paint(false);
      }
    };
    function updateApprovalBadge() {
      if (window.OfficeApprovals) {
        const pending = window.OfficeApprovals.pendingRows();
        counts.approval = pending === null ? null : pending.length;
      }
      badge.textContent = counts.approval ?? "—";
    }
    document.addEventListener("office-approvals-updated", updateApprovalBadge);
    function render(force = false) {
      if (!alive) return;
      const pending = queue.map(q => schema.normalize(q.route === "both" ? "board" : q.route,
        {sourceId:q.origin_uid?.slice(6) || "local-" + q.id, clientMessageId:q.id,
          author:{id:"user", role:"user"}, text:q.text, createdAt:q.at, replyTo:q.reply,
          syncState:q.failed ? "failed" : draining && queue[0] === q ? "sending" : "queued_retry"}));
      const detailed = [...parts.talk, ...parts.events];
      const ids = new Set();
      const unique = detailed.filter(r => {
        const key = r.approval_id || r.id;
        if (ids.has(key)) return false;
        ids.add(key);
        return true;
      });
      const jobs = parts.jobs.filter(r => !(r.approval_id && ids.has(r.approval_id)) &&
        !(r.sourceId === job && r.kind === "approval" && unique.some(x => schema.inTab(x,"approval"))));
      const sent = parts.sent.filter(r => r.threadKey === "board:" + topic || r.threadKey === "chef:" + job);
      rows = schema.merge([...parts.board,...jobs,...parts.live,...unique,...parts.mail,...parts.queued,...sent,...pending]);
      for (const [key,b] of buttons) {
        counts[key] = rows.filter(r => schema.inTab(r,key)).length;
        b.setAttribute("aria-selected", String(key === tab));
        b.tabIndex = key === tab ? 0 : -1;
      }
      updateApprovalBadge();
      filtered = rows.filter(r => schema.inTab(r,tab));
      const next = JSON.stringify(filtered);
      if (force || signature !== next) {
        const tail = force || start+200 >= previousLength &&
          feed.scrollHeight-feed.clientHeight-feed.scrollTop < 60;
        signature = next;
        previousLength = filtered.length;
        if (tail) start = Math.max(0,filtered.length-200);
        else start = Math.min(start,Math.max(0,filtered.length-200));
        paint(tail);
      }
      updateTarget();
      notice();
    }

    async function deliver(q) {
      if (q.route === "chef") {
        const result = await request("chef/talk", {job_id:q.to, text:q.text, idempotency_key:q.id});
        return result.event_id;
      }
      if (q.route !== "mailbox" && !q.origin_uid) {
        const result = await request("pc/board/message", {id:q.to, text:q.text,
          clientMessageId:q.id, reply_to:q.reply?.slice(6)});
        if (q.route === "board") return result.id;
        if (!result.id) throw new Error("보드 원본 확인 대기");
        q.origin_uid = "board:" + result.id;
        await transaction(db,"put",q);
      }
      const data = await request("talk/outbox", {target:"mailbox", text:q.text,
        idempotency_key:q.id, reply_to:q.reply, origin_uid:q.origin_uid});
      parts.queued.push(queued(data.item));
      return q.origin_uid?.slice(6);
    }

    async function drain() {
      if (!active || draining || !db || !visible()) return;
      clearTimeout(retryTimer);
      if (Date.now() < retryAt) {
        retryTimer = setTimeout(drain,retryAt-Date.now());
        return;
      }
      draining = true;
      try {
        while (active && visible()) {
          const q = queue.find(item => !item.failed);
          if (!q) break;
          render();
          try {
            const id = await deliver(q);
            if (id) {
              const source = q.route === "chef" ? "chef" : "board";
              parts.sent.push(schema.normalize(source, {sourceId:id, threadKey:source+":"+q.to,
                createdAt:q.at, author:{id:"user",role:"user"}, text:q.text,
                clientMessageId:q.id, replyTo:q.reply}));
              parts.sent = parts.sent.slice(-40);
            }
            await transaction(db,"delete",q.id);
            queue = queue.filter(m => m.id !== q.id);
            attempts = retryAt = 0;
            issue = "";
            refresh();
          } catch (e) {
            if (e.permanent) {
              q.failed = true;
              await transaction(db,"put",q);
              issue = "전송 실패 · 수신 대상과 권한을 확인하세요.";
              continue;
            }
            retryAt = Date.now() + retryDelay(attempts++, e.res);
            issue = "전송 대기 · 연결 후 자동 재시도";
            if (active) retryTimer = setTimeout(drain,retryAt-Date.now());
            break;
          }
        }
      } catch {
        issue = "기기 저장소를 확인하세요.";
      } finally {
        draining = false;
        render();
      }
    }

    async function submit() {
      if (busy || composing || !input.value.trim()) return;
      const dest = destination();
      if (!dest) {
        toggleChoices(true);
        return;
      }
      if (!db) { issue = "기기 저장소가 준비되지 않았습니다."; notice(); return; }
      if (dest.route === "chef" && input.value.trim().length > 3800) {
        issue = "셰프 지시는 3,800자까지 입력하세요.";
        notice();
        return;
      }
      busy = true;
      const text = input.value.trim();
      input.readOnly = true;
      try {
        const id = Array.from(crypto.getRandomValues(new Uint8Array(16)), v => v.toString(16).padStart(2,"0")).join("");
        const q = {id, route:dest.route, to:dest.id, at:Date.now(), text, reply:reply?.id};
        await transaction(db,"put",q);
        queue.push(q);
        input.value = "";
        input.style.height = "";
        choice = reply = null;
        toggleChoices(false);
        issue = "";
        drain();
      } catch {
        issue = "저장 실패 · 입력을 유지했습니다.";
      } finally {
        input.readOnly = busy = false;
        render(true);
      }
    }
    input.oncompositionstart = () => { composing = true; };
    input.oncompositionend = () => { composing = false; };
    input.onkeydown = e => {
      if (e.key !== "Enter" || e.shiftKey || composing || e.isComposing || e.keyCode === 229) return;
      e.preventDefault();
      submit();
    };
    input.oninput = () => {
      input.style.height = "auto";
      input.style.height = Math.min(132,input.scrollHeight+2) + "px";
      if (!input.value) {
        choice = null;
        toggleChoices(false);
      }
      updateTarget();
    };
    send.onclick = submit;

    function refresh() {
      if (!active) return;
      for (const [key,c] of channels) {
        if (!c.failures && key !== "mail") c.due = 0;
        c.poll();
      }
      drain();
    }
    function stop() {
      active = false;
      epoch++;
      clearInterval(clock);
      clearTimeout(retryTimer);
      for (const c of channels.values()) clearTimeout(c.timer);
      for (const ctrl of controllers) ctrl.abort();
    }
    function check() {
      if (!alive || active === visible()) return;
      if (active) return stop();
      active = true;
      clock = setInterval(notice,1000);
      refresh();
    }
    function restart() {
      stop();
      render(true);
      check();
    }
    const observer = new ResizeObserver(check);
    observer.observe(el);
    document.addEventListener("visibilitychange",check);
    window.addEventListener("online",refresh);
    room = {
      destroy() {
        alive = false;
        document.removeEventListener("office-approvals-updated", updateApprovalBadge);
        if (approvalPanel) window.OfficeApprovals?.unmount(approvalPanel);
        stop();
        observer.disconnect();
        document.removeEventListener("visibilitychange",check);
        window.removeEventListener("online",refresh);
        db?.close();
        host.remove();
      },
      refresh,
      jobChanged() {
        parts.talk = parts.events = [];
        reply = choice = null;
        restart();
      },
      tabChanged() {
        render(true);
        buttons.get(tab).scrollIntoView({block:"nearest",inline:"nearest"});
      },
      diagnostics: () => ({tab, counts:{...counts}, outbox:queue.length, serverQueued:parts.queued.length,
        lastError:issue || [...errors.values()][0] || null, active, job, topic, total:rows.length})
    };
    openQueue().then(async connection => {
      if (!alive) { connection.close(); return; }
      db = connection;
      queue = (await transaction(db,"getAll")).sort((a,b) => a.at-b.at);
      render();
      drain();
    }).catch(() => { issue = "기기 저장소를 열 수 없습니다."; notice(); });
    render(true);
    check();
    return true;
  }

  function setTab(name) {
    if (!Object.hasOwn(tabs,name)) return;
    tab = name;
    room?.tabChanged();
  }
  window.TalkRoom = {
    version:"p2-s9-1", mount,
    unmount() { room?.destroy(); room = null; },
    refresh() { room?.refresh(); },
    setJob(id) {
      if (job === (id || "")) return;
      job = id || "";
      room?.jobChanged();
    },
    setTab, getTab:() => tab,
    diagnostics:() => room?.diagnostics() || {tab, counts:{}, outbox:0, lastError:null, active:false}
  };
})();
