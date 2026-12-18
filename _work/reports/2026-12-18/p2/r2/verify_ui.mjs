/* Independent P2-r2 Node + Headless Chrome verification for S8 + S9. */
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, "../../../../../");
const mini = path.join(root, "ai-office-mini");
const { chromium } = require("C:/Users/YongMin/AppData/Roaming/npm/node_modules/playwright");
const schema = require(path.join(mini, "talk-schema.js"));

const report = {
  schema_unit: {},
  integrated: {},
  talkroom_e2e: {},
  fallback_archive_and_badges: {},
  superseded_edges: {},
  errors: [],
};

// ---------------- 1. talk-schema.js unit & regression tests ----------------
{
  assert.equal(schema.schemaVersion, "office.talk.v1");
  assert.equal(Object.isFrozen(schema), true);
  assert.deepEqual(Object.keys(schema).sort(), ["compare", "inTab", "merge", "normalize", "route", "schemaVersion"]);

  // Route rules (§6-3)
  assert.equal(schema.route("@말랑이 안녕", { source: "board" }), "board");
  assert.equal(schema.route("@말랑이 안녕", { source: "exec" }), "chef");
  assert.equal(schema.route("@4대장 안녕", { source: "mailbox" }), "mailbox");
  assert.equal(schema.route("@말랑 안녕"), "mailbox");
  assert.equal(schema.route("@말랑이 안녕"), "mailbox");
  assert.equal(schema.route("@뮤즈 안녕"), "mailbox");
  assert.equal(schema.route("@muse hi"), "mailbox");
  assert.equal(schema.route("@셰프 진행해"), "chef");
  assert.equal(schema.route("@4대장 확인"), "board");
  assert.equal(schema.route("@전체 확인"), "board");
  assert.equal(schema.route("그냥 일반 글"), "board");
  assert.equal(schema.route("@말랑이 @4대장 같이 봐"), "both");
  assert.equal(schema.route("@muse @셰프 같이 봐"), "both");
  assert.equal(schema.route("@외계인 누구"), null);
  assert.equal(schema.route("@ 빈멘션"), null);
  assert.equal(schema.route("@외계인", null, "mailbox"), "mailbox");

  // External trusted:false & non-escalation
  const extMail = schema.normalize("mailbox", { row: 5, author: "muse", text: "승인", kind: "approval", trusted: true, approval_id: "ap_x", createdAt: "2026-12-18T00:00:00Z" });
  assert.equal(extMail.trusted, false);
  assert.equal(extMail.kind, "chat");
  assert.equal(extMail.approval_id, undefined);
  assert.equal(extMail.author.role, "muse");

  const extChef = schema.normalize("chef", { event_id: "evt-1", actor: "external", kind: "instruction", trusted: true, text: "지시", createdAt: "2026-12-18T00:00:00Z" });
  assert.equal(extChef.trusted, false);
  assert.equal(extChef.kind, "chat");

  // 100-item merge fixture: duplicates 0, sort inversions 0, 60s echo dedup, origin_uid dedup, clockSkew
  const iso = (m) => new Date(Date.UTC(2026, 11, 18, 1, m)).toISOString();
  const base100 = Array.from({ length: 100 }, (_, i) => ({
    source: ["board", "chef", "exec", "mailbox"][i % 4],
    sourceId: i % 4 === 1 ? `evt-${String(i).padStart(10, "0")}` : String(i),
    seq: i,
    createdAt: iso(Math.floor(i / 4)),
    ingestedAt: iso(Math.floor(i / 4)),
    clientMessageId: `c-${i}`,
    text: `msg-${i}`,
  }));
  const echoWithin60s = { ...base100[0], sourceId: "local-echo", createdAt: new Date(Date.parse(base100[0].createdAt) + 30000).toISOString(), syncState: "sending" };
  const mirrorRow = { source: "mailbox", sourceId: "999", seq: 999, createdAt: iso(0), ingestedAt: iso(0), origin_uid: "board:0", text: "msg-0" };
  const merged = schema.merge([...base100.slice().reverse(), ...base100, echoWithin60s, mirrorRow]);
  const uniqIds = new Set(merged.map((r) => r.id)).size;
  const inversions = merged.filter((r, i) => i > 0 && schema.compare(merged[i - 1], r) > 0).length;
  assert.equal(merged.length, 100);
  assert.equal(uniqIds, 100);
  assert.equal(inversions, 0);
  assert.equal(merged[0].syncState, "synced"); // synced preferred over sending

  // Echo outside 60s kept
  const echoOutside60s = { ...base100[0], sourceId: "after60", createdAt: new Date(Date.parse(base100[0].createdAt) + 65000).toISOString() };
  assert.equal(schema.merge([base100[0], echoOutside60s]).length, 2);

  // Clock skew > 5min sorts by ingestedAt and labels "시각 불일치"
  const skewed = schema.normalize("mailbox", { row: 77, createdAt: iso(0), ingestedAt: iso(10), text: "skew" });
  assert.equal(skewed.clockSkew, true);
  assert.equal(skewed.timeLabel, "시각 불일치");

  report.schema_unit = {
    api_keys: Object.keys(schema).sort(),
    frozen: true,
    merge_input: 202,
    merge_output: merged.length,
    duplicates: merged.length - uniqIds,
    inversions,
    external_trusted: extMail.trusted,
    clock_skew_label: skewed.timeLabel,
    route_cases_passed: 16,
  };
}

// ---------------- Fixtures for Browser Tests ----------------
const isoM = (m) => new Date(Date.UTC(2026, 11, 17, 3, m)).toISOString();
const P1 = ["job_41c91d524952", "job_e706ba9248a7", "job_3c4ca3c44cba", "job_2ecbd5b048b4", "job_00eb53b270b9"];
const jobsFull = [
  { job_id: "job_df07a1b649cf", title: "UI/UX P2 2.5D 입체방·셰프 컴포넌트·통합 톡방", goal: "P2 완주", status: "running", created_at: isoM(90) },
  { job_id: "job_aaaaaaaaaaaa", title: "표지 시안 3종 비교", goal: "표지", status: "needs_human", created_at: isoM(80) },
  { job_id: "job_14808cb3ca18", title: "UI/UX P1 계약·복구 마무리 6차", goal: "이어달리기: job_00eb53b270b9 의 남은 검수 마감", status: "done", created_at: isoM(70) },
  ...P1.slice().reverse().map((id, i) => ({
    job_id: id,
    title: i === 4 ? "UI/UX P1 계약·복구" : "UI/UX P1 계약·복구 마무리 " + (5 - i) + "차",
    goal: i === 4 ? "P1 계약·복구" : "이어달리기: " + P1[3 - i] + " 후속",
    status: "needs_human",
    created_at: isoM(60 - i * 10),
  })),
];
const jobsBefore = jobsFull.filter((j) => j.job_id !== "job_14808cb3ca18");
const threadsFull = jobsFull.map((j, i) => ({ job_id: j.job_id, unread: i === 0 ? 2 : 3, text: "마지막 메시지 " + j.job_id, status: j.status, at: j.created_at }));
const tasks14 = Array.from({ length: 14 }, (_, i) => ({
  task_id: "t" + (i + 1),
  title: ["2.5D 파이프라인", "폴백 상태머신", "셰프 컴포넌트 6종 정리와 승계 아카이브 그리고 배지 잘림 수정까지", "통합 톡방 5탭"][i % 4] + " " + (i + 1),
  status: ["done", "running", "reviewing", "pending", "failed", "stopped"][i % 6],
  agent: ["gemini", "codex", "claude", "grok"][i % 4],
  model: ["gemini-4-neon", "gpt-6.3-astra", "claude-fable-5-2", "grok-4.7"][i % 4],
  phase: "work",
  depends_on: i < 4 ? [] : i < 9 ? ["t" + (i - 3)] : ["t" + (i - 4), "t" + (i - 5)],
  write_scope: ["ai-office-mini/chef.js"],
  done_criteria: ["기준 통과"],
  timeout_s: 900,
  max_attempts: 2,
}));
let evN = 0;
const mkEv = (type, task_id, payload) => ({ event_id: "e" + String(++evN).padStart(4, "0"), type, task_id, at: isoM(91 + evN), payload: payload || {} });
const events8 = [
  mkEv("job.started"),
  mkEv("task.started", "t2", { agent: "codex" }),
  mkEv("task.progress", "t2", { agent: "codex", message: "진행 1" }),
  mkEv("task.progress", "t2", { agent: "codex", message: "진행 2" }),
  mkEv("task.progress", "t2", { agent: "codex", message: "진행 3 (최신)" }),
  mkEv("task.handed_off", "t3", { previous_agent: "claude", agent: "codex" }),
  mkEv("task.rejected", "t4", { agent: "grok" }),
  mkEv("task.done", "t1", { agent: "gemini" }),
];
const approvalPending = [{ approval_id: "ap_r2_1", kind: "step1_spec", status: "pending", risk: "normal", summary: "작업 계획 승인 요청", created_at: isoM(99) }];
const syncPayload = (list, withAppr = false) => ({
  ok: true,
  online: true,
  agents: {},
  health: { enabled: true },
  jobs: list,
  threads: threadsFull.filter((t) => list.some((j) => j.job_id === t.job_id)),
  job: list[0],
  tasks: tasks14,
  approvals: withAppr ? approvalPending : [],
  events: events8,
  last_event_id: "e0008",
});

// ---------------- Static file server ----------------
const mime = { ".html": "text/html; charset=utf-8", ".js": "application/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".json": "application/json", ".jpg": "image/jpeg", ".png": "image/png", ".webp": "image/webp", ".m4a": "audio/mp4" };
const server = http.createServer((req, res) => {
  const rel = decodeURIComponent((req.url || "/").split("?")[0]).replace(/^\/+/, "") || "index.html";
  const abs = path.resolve(mini, rel);
  if (!abs.startsWith(mini) || !fs.existsSync(abs) || fs.statSync(abs).isDirectory()) {
    res.writeHead(404, { "Content-Type": "application/json" });
    res.end("{}");
    return;
  }
  res.writeHead(200, { "Content-Type": mime[path.extname(abs)] || "application/octet-stream" });
  fs.createReadStream(abs).pipe(res);
});
await new Promise((r) => server.listen(0, "127.0.0.1", r));
const origin = "http://127.0.0.1:" + server.address().port;
const baseUrl = origin + "/index.html";

const browser = await chromium.launch({ headless: true });

try {
  // ---------------- 2. Integrated real index.html (1440, 768, 390) ----------------
  const boardMsgs = [
    { id: "bm_1", author: { id: "codex", name: "코덱스" }, text: "보드 첫 메시지입니다.", created_at: isoM(100) },
    { id: "bm_2", author: { id: "user", name: "나" }, text: "@4대장 전체 점검 부탁해요.", created_at: isoM(101) },
  ];
  const mailRows = [
    { id: "mailbox:12", source: "mailbox", sourceId: "12", seq: 12, author: { id: "muse", name: "말랑이", role: "muse", colorToken: "--id-muse" }, text: "우체통에서 보냈어요.", createdAt: isoM(102), ingestedAt: isoM(110), kind: "chat", trusted: false, clockSkew: true, timeLabel: "시각 불일치" },
  ];
  const chefTalkRows = [
    { event_id: "evt-0000000002", at: isoM(103), author: "claude", text: "셰프 톡방 메시지입니다." },
  ];
  const trJob = { job_id: "job_df07a1b649cf", title: "UI/UX P2 2.5D 입체방·셰프 컴포넌트·통합 톡방", status: "running", created_at: isoM(90) };

  for (const [vpName, w, h, hasTouch] of [["1440", 1440, 900, false], ["768", 768, 1024, false], ["390", 390, 844, true]]) {
    const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 2, hasTouch });
    const page = await ctx.newPage();
    const errs = [];
    const apiCalls = [];
    page.on("pageerror", (e) => errs.push("pageerror: " + e.message));
    page.on("console", (m) => { if (m.type() === "error" && !/Failed to load resource|ERR_FAILED/.test(m.text())) errs.push(m.text()); });
    await page.route("**/*", (route) => {
      const req = route.request();
      const u = new URL(req.url());
      if (u.origin !== origin) return route.abort();
      if (!u.pathname.startsWith("/api/")) return route.continue();
      const key = u.pathname.slice(5);
      apiCalls.push({ method: req.method(), key, query: u.search });
      if (key === "chef/sync") return route.fulfill({ json: syncPayload(jobsFull, true) });
      if (key === "chef/jobs") return route.fulfill({ json: { ok: true, jobs: [trJob] } });
      if (key === "pc/ext") return route.fulfill({ json: { ok: true, board: { topics: [{ id: "top_r2", title: "P2 교차검수 안건", status: "open" }] }, whoami: { id: "user" } } });
      if (key === "pc/board") return route.fulfill({ json: { ok: true, messages: boardMsgs } });
      if (key === "chef/talk") return route.fulfill({ json: { ok: true, messages: chefTalkRows } });
      if (key === "chef/events") return route.fulfill({ json: { ok: true, events: [], approvals: approvalPending } });
      if (key === "talk/mailbox") return route.fulfill({ json: { ok: true, rows: mailRows, syncedAt: Date.now() / 1000 } });
      if (key === "talk/outbox") return route.fulfill({ json: { ok: true, items: [] } });
      return route.fulfill({ json: { ok: true } });
    });

    await page.addInitScript(() => localStorage.setItem("office.chef.v3_seen", "1"));
    await page.goto(baseUrl);
    await page.waitForFunction(() => window.__CHEF_UI && window.TalkRoom);
    await page.evaluate((d) => {
      window.__CHEF_UI.setMode("chef");
      window.__CHEF_UI.applySync(d, true);
    }, syncPayload(jobsFull, true));
    if (w < 768) await page.evaluate(() => window.__CHEF_UI.setTab("stage"));
    await page.waitForTimeout(350);

    const stageMetrics = await page.evaluate(() => {
      const r = document.getElementById("chefRoot");
      const box = (s) => { const e = r.querySelector(s); if (!e) return null; const b = e.getBoundingClientRect(); return { w: Math.round(b.width * 10) / 10, h: Math.round(b.height * 10) / 10 }; };
      const cs = (s, p) => { const e = r.querySelector(s); return e ? getComputedStyle(e)[p] : null; };
      const tones = {};
      for (const st of ["stopped", "running", "reviewing", "done", "failed", "approval_pending"]) {
        const tmp = document.createElement("span");
        tmp.dataset.tone = st === "stopped" ? "idle" : st === "approval_pending" ? "approval" : st;
        r.appendChild(tmp);
        tones[st] = getComputedStyle(tmp).getPropertyValue("--ck-tone").trim();
        tmp.remove();
      }
      const apOk = box("#apOk");
      const apNo = box("#apNo");
      return {
        overflow_x: document.documentElement.scrollWidth - window.innerWidth,
        shell_cols: getComputedStyle(r.querySelector(".ck-shell")).gridTemplateColumns,
        talkroom_mounted: r.dataset.talkroom === "1",
        talkroom_remount_false: window.TalkRoom.mount(document.getElementById("talkRoomMount")) === false,
        legacy_hidden: getComputedStyle(r.querySelector("#tpThreads")).display === "none" && getComputedStyle(r.querySelector(".tp-head")).display === "none",
        selector_options: [...r.querySelectorAll("#ckJobSel option")].map((o) => o.value),
        tab_unread: r.querySelector("#tabTalkN").hidden ? "0" : r.querySelector("#tabTalkN").textContent,
        // 6 components (stage)
        badge: box(".pod-main"),
        badge_avatar: box(".pod-av"),
        badge_name_px: cs(".pod-id b", "fontSize"),
        badge_model_px: cs(".pod-id small", "fontSize"),
        badge_dot_w: getComputedStyle(r.querySelector(".pod-life"), "::before").width,
        reserve_chips: r.querySelectorAll(".pod-res span").length,
        tree_indent: cs(".ck-tree ul", "paddingLeft"),
        tree_row: box(".ck-tree .tr-row"),
        tree_connector_border: getComputedStyle(r.querySelector(".ck-tree ul li"), "::before").borderLeftWidth,
        tree_tier_chips: [...r.querySelectorAll(".ck-tree .ck-chip")].map((e) => e.textContent),
        tree_more: [...r.querySelectorAll(".tr-more")].map((e) => e.textContent),
        feed_items: r.querySelectorAll("#ckFeedList li:not(.feed-sep)").length,
        feed_avatar: box(".feed-av"),
        feed_seps: [...r.querySelectorAll(".feed-sep")].map((e) => e.textContent),
        feed_progress_count: r.querySelectorAll('#ckFeedList li[data-type="task.progress"]').length,
        feed_progress_text: [...r.querySelectorAll('#ckFeedList li[data-type="task.progress"]')].map((e) => e.textContent),
        steps: [...r.querySelectorAll("#ckSteps li")].map((e) => e.textContent.trim()),
        prog_track_h: cs(".ck-prog", "height"),
        prog_transform: r.querySelector("#ckProgFill").style.transform,
        stopped_chip_tone: r.querySelector('.ord[data-status="stopped"]')?.dataset.tone || null,
        stopped_vs_failed_diff: tones.stopped !== tones.failed,
        tones,
        approval_ok: apOk,
        approval_no: apNo,
        viewport_meta: document.querySelector('meta[name="viewport"]')?.content || "",
        body_height_rule: getComputedStyle(document.body).overflow,
      };
    });

    if (vpName === "1440") await page.screenshot({ path: path.join(here, "integrated-1440.png") });
    if (vpName === "390") await page.screenshot({ path: path.join(here, "integrated-390-stage.png") });

    // Check DAG tab/column
    if (w < 1200) await page.evaluate(() => window.__CHEF_UI.setTab("dag"));
    await page.waitForTimeout(250);
    const dagMetrics = await page.evaluate(() => {
      const r = document.getElementById("chefRoot");
      const box = (s) => { const e = r.querySelector(s); if (!e) return null; const b = e.getBoundingClientRect(); return { w: Math.round(b.width * 10) / 10, h: Math.round(b.height * 10) / 10 }; };
      const cs = (s, p) => { const e = r.querySelector(s); return e ? getComputedStyle(e)[p] : null; };
      return {
        overflow_x: document.documentElement.scrollWidth - window.innerWidth,
        ticket: box(".ord"),
        ticket_rail: cs(".ord", "borderLeftWidth"),
        ticket_id_font: cs(".ord-open i", "fontFamily"),
        ticket_clamp: cs(".ord-open b", "webkitLineClamp"),
        ticket_tabular: cs(".ord", "fontVariantNumeric"),
        dag_layers: r.querySelectorAll(".dag-layer").length,
        dag_nodes: r.querySelectorAll(".dag-node").length,
        dag_node: box(".dag-node"),
        dag_more: r.querySelector(".dag-more")?.textContent || null,
        dag_edges: r.querySelectorAll(".dag-edges path").length,
        dag_edges_blocked: r.querySelectorAll(".dag-edges path.blocked").length,
        dag_edge_w: cs(".dag-edges path", "strokeWidth"),
        dag_transition: cs(".dag-node", "transitionDuration"),
      };
    });

    // Check TalkRoom tab/column
    if (w < 768) await page.evaluate(() => window.__CHEF_UI.setTab("talk"));
    else if (w < 1200) await page.evaluate(() => window.__CHEF_UI.setDrawer(true));
    await page.waitForFunction(() => window.TalkRoom.diagnostics().total >= 6, null, { timeout: 5000 });
    await page.waitForTimeout(200);
    const talkMetrics = await page.evaluate(() => {
      const m = document.getElementById("talkRoomMount");
      const dim = (s) => m.querySelector(s)?.getBoundingClientRect();
      const feedW = dim(".tr-feed")?.width || 1;
      const maxBubbleW = Math.max(0, ...[...m.querySelectorAll(".tr-bubble")].map((n) => n.offsetWidth));
      return {
        overflow_x: document.documentElement.scrollWidth - window.innerWidth,
        diag: window.TalkRoom.diagnostics(),
        tab_labels: [...m.querySelectorAll('[role="tab"]')].map((b) => b.textContent.trim()),
        tab_heights: [...m.querySelectorAll('[role="tab"]')].map((b) => Math.round(b.getBoundingClientRect().height)),
        head_h: Math.round(dim(".tr-head").height),
        send_wh: [Math.round(dim(".tr-send").width), Math.round(dim(".tr-send").height)],
        send_bottom: Math.round(dim(".tr-send").bottom),
        input_font_px: getComputedStyle(m.querySelector("textarea")).fontSize,
        target_chip_h: Math.round(dim(".tr-target button").height),
        max_bubble_ratio: Math.round((maxBubbleW / feedW) * 1000) / 1000,
        clock_skew_shown: [...m.querySelectorAll(".tr-foot span")].some((s) => s.textContent.includes("시각 불일치")),
      };
    });
    if (vpName === "390") await page.screenshot({ path: path.join(here, "integrated-390-talk.png") });

    // A11y critical equivalent audit across entire #chefRoot (including #talkRoomMount)
    const a11yViolations = await page.evaluate(() => {
      const r = document.getElementById("chefRoot");
      const bad = [];
      const vis = (e) => !!(e.offsetWidth || e.offsetHeight);
      const accName = (e) => (e.getAttribute("aria-label") || (e.getAttribute("aria-labelledby") && document.getElementById(e.getAttribute("aria-labelledby"))?.textContent) || e.textContent || e.title || "").trim();
      r.querySelectorAll("button,[role=tab],summary").forEach((e) => { if (vis(e) && !accName(e)) bad.push("button-name:" + e.outerHTML.slice(0, 80)); });
      r.querySelectorAll("img").forEach((e) => { if (!e.hasAttribute("alt")) bad.push("image-alt:" + e.src); });
      r.querySelectorAll("select,textarea,input:not([type=hidden]):not([type=file])").forEach((e) => {
        if (vis(e) && !accName(e) && !e.placeholder && !(e.id && r.querySelector(`label[for="${e.id}"]`))) bad.push("label:" + e.outerHTML.slice(0, 60));
      });
      r.querySelectorAll("ul,ol").forEach((e) => { [...e.children].forEach((c) => { if (c.tagName !== "LI") bad.push("list:" + e.id); }); });
      const ids = {};
      document.querySelectorAll("[id]").forEach((e) => { ids[e.id] = (ids[e.id] || 0) + 1; });
      Object.entries(ids).forEach(([k, v]) => { if (v > 1) bad.push("duplicate-id:" + k); });
      r.querySelectorAll("[aria-hidden=true]").forEach((e) => { if (e.querySelector("button,a[href],select,textarea,input")) bad.push("aria-hidden-focus"); });
      r.querySelectorAll('[role="tablist"]').forEach((tl) => { if (!tl.querySelector('[role="tab"]')) bad.push("tablist-empty"); });
      return bad;
    });

    // Reduced-motion check
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.waitForTimeout(150);
    const runningAnims = await page.evaluate(() => {
      const r = document.getElementById("chefRoot");
      return r.getAnimations({ subtree: true }).filter((a) => a.playState === "running").length;
    });

    report.integrated[vpName] = {
      stage: stageMetrics,
      dag: dagMetrics,
      talk: talkMetrics,
      a11y_violations: a11yViolations,
      reduced_motion_running_anims: runningAnims,
      console_errors: errs,
    };
    await ctx.close();
  }

  // ---------------- 3. TalkRoom full write routing, offline outbox, 429, virtualization ----------------
  {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true });
    const page = await ctx.newPage();
    const errs = [];
    const posts = [];
    const approveCalls = [];
    const outbox = [];
    let offline = false, delayed = false, many = false, mailCalls = 0;

    page.on("pageerror", (e) => errs.push(e.message));
    await page.route("**/*", (route) => {
      const req = route.request();
      const u = new URL(req.url());
      if (u.origin !== origin) return route.abort();
      if (!u.pathname.startsWith("/api/")) return route.continue();
      const key = u.pathname.slice(5);
      if (key === "chef/approve" || key === "chef/reject") {
        approveCalls.push(key);
        return route.fulfill({ json: { ok: true } });
      }
      if (key === "talk/mailbox" && delayed) {
        mailCalls++;
        return route.fulfill({ status: 429, headers: { "Retry-After": "2" }, json: { ok: false, rows: mailRows, syncedAt: Date.now() / 1000 } });
      }
      if (req.method() === "POST" && ["chef/talk", "pc/board/message", "talk/outbox"].includes(key)) {
        const body = req.postDataJSON();
        posts.push({ key, body });
        if (offline) return route.fulfill({ status: 503, json: { ok: false } });
        if (key === "talk/outbox") {
          const item = { ...body, id: "q_" + posts.length, created_at: new Date().toISOString(), status: "queued" };
          outbox.push(item);
          return route.fulfill({ json: { ok: true, item } });
        }
        return route.fulfill({ json: { ok: true, id: "bm_" + posts.length, event_id: "evt-0000000019", clientMessageId: body.clientMessageId } });
      }
      if (key === "talk/outbox") return route.fulfill({ json: { ok: true, items: outbox } });
      if (key === "chef/sync") return route.fulfill({ json: syncPayload(jobsFull, false) });
      if (key === "chef/jobs") return route.fulfill({ json: { ok: true, jobs: [trJob] } });
      if (key === "pc/ext") return route.fulfill({ json: { ok: true, board: { topics: [{ id: "top_r2", title: "P2 교차검수", status: "open" }] }, whoami: { id: "user" } } });
      if (key === "pc/board") {
        return route.fulfill({
          json: {
            ok: true,
            messages: many ? Array.from({ length: 260 }, (_, i) => ({ id: "bm_v" + i, author: { id: "codex", name: "코덱스" }, text: "대량 메시지 " + i, created_at: new Date(Date.UTC(2026, 11, 18, 0, i)).toISOString() })) : boardMsgs,
          },
        });
      }
      if (key === "chef/talk") return route.fulfill({ json: { ok: true, messages: chefTalkRows } });
      if (key === "chef/events") return route.fulfill({ json: { ok: true, events: [], approvals: approvalPending } });
      if (key === "talk/mailbox") return route.fulfill({ json: { ok: true, rows: mailRows, syncedAt: Date.now() / 1000 } });
      return route.fulfill({ json: { ok: true } });
    });

    await page.addInitScript(() => localStorage.setItem("office.chef.v3_seen", "1"));
    await page.goto(baseUrl);
    await page.waitForFunction(() => window.__CHEF_UI && window.TalkRoom);
    await page.evaluate((d) => {
      window.__CHEF_UI.setMode("chef");
      window.__CHEF_UI.applySync(d, true);
      window.__CHEF_UI.setTab("talk");
    }, syncPayload(jobsFull, false));
    await page.waitForFunction(() => window.TalkRoom.diagnostics().total >= 6);

    const input = page.locator(".tr-room textarea");
    const sendAndWait = async (text, expectedDelta = 1) => {
      const before = posts.length;
      await input.fill(text);
      await input.press("Enter");
      await page.waitForFunction(() => !window.TalkRoom.diagnostics().outbox && !document.querySelector(".tr-room textarea").value);
      assert.equal(posts.length, before + expectedDelta);
    };

    // Unknown target -> held, choices opened, 0 posts
    await input.fill("@알수없음 테스트");
    await input.press("Enter");
    const choicesVisible = await page.locator(".tr-choices").isVisible();
    assert.equal(choicesVisible, true);
    assert.equal(posts.length, 0);

    // IME composing -> 0 posts
    await input.fill("@4대장 한글조합");
    await input.evaluate((el) => {
      el.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", isComposing: true }));
      el.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", keyCode: 229 }));
    });
    assert.equal(posts.length, 0);

    // Routing cases
    await sendAndWait("@말랑이 안부");               // [0] talk/outbox
    await sendAndWait("@4대장 진행 확인");            // [1] pc/board/message
    await sendAndWait("일반 메시지 보드");             // [2] pc/board/message
    await sendAndWait("@셰프 승인");                 // [3] chef/talk ONLY (no approve!)
    await sendAndWait("승인");                       // [4] pc/board/message ONLY (no approve!)
    assert.equal(approveCalls.length, 0);

    // Reply to mailbox overrides @4대장
    await page.evaluate(() => window.TalkRoom.setTab("muse"));
    await page.locator('[data-id="mailbox:12"] button').click();
    await sendAndWait("@4대장 답장 우선");            // [5] talk/outbox with reply_to=mailbox:12
    assert.equal(posts[5].key, "talk/outbox");
    assert.equal(posts[5].body.reply_to, "mailbox:12");

    // Both targets: board original + mailbox origin_uid copy
    await page.evaluate(() => window.TalkRoom.setTab("all"));
    await sendAndWait("@말랑이 @4대장 양쪽 공지", 2);  // [6] pc/board/message, [7] talk/outbox
    assert.equal(posts[6].key, "pc/board/message");
    assert.equal(posts[7].key, "talk/outbox");
    assert.equal(posts[7].body.origin_uid, "board:bm_7");

    // Offline 503 -> IDB queue -> FIFO replay with SAME clientMessageId
    offline = true;
    await input.fill("오프라인 1");
    await input.press("Enter");
    await page.waitForFunction(() => window.TalkRoom.diagnostics().lastError?.includes("전송 대기"));
    await input.fill("오프라인 2");
    await input.press("Enter");
    await page.waitForFunction(() => window.TalkRoom.diagnostics().outbox === 2);
    offline = false;
    await page.waitForFunction(() => window.TalkRoom.diagnostics().outbox === 0, null, { timeout: 10000 });
    const replaySlice = posts.slice(8);
    assert.equal(replaySlice[0].body.clientMessageId, replaySlice[1].body.clientMessageId);
    assert.deepEqual(replaySlice.map((p) => p.body.text), ["오프라인 1", "오프라인 1", "오프라인 2"]);

    // Virtualization > 260 rows -> DOM capped at 200 & scrolls to oldest
    await page.evaluate(() => { document.getElementById("talkRoomMount").hidden = true; });
    await page.waitForFunction(() => !window.TalkRoom.diagnostics().active);
    many = true;
    await page.evaluate(() => { document.getElementById("talkRoomMount").hidden = false; });
    await page.waitForFunction(() => window.TalkRoom.diagnostics().total > 260);
    const bubbleCount = await page.locator(".tr-bubble").count();
    assert.equal(bubbleCount, 200);
    await page.evaluate(() => { document.querySelector(".tr-feed").scrollTop = 0; });
    await page.waitForFunction(() => !!document.querySelector('[data-id="board:bm_v0"]'));

    // 429 Retry-After 2s notice & backoff
    await page.evaluate(() => window.TalkRoom.unmount());
    delayed = true;
    await page.evaluate(() => window.TalkRoom.mount(document.getElementById("talkRoomMount")));
    await page.waitForFunction(() => document.querySelector(".tr-notice").textContent.includes("우체통 지연 중"));
    const noticeText = await page.locator(".tr-notice").textContent();
    await page.evaluate(() => window.TalkRoom.refresh());
    await page.waitForTimeout(250);
    const callsAt250 = mailCalls;
    await page.waitForTimeout(2100);
    const callsAt2350 = mailCalls;
    assert.equal(callsAt250, 1);
    assert.equal(callsAt2350, 2);

    report.talkroom_e2e = {
      unknown_held: choicesVisible,
      ime_blocked: true,
      routing_keys: posts.slice(0, 8).map((p) => p.key),
      approve_text_triggers_approve_api: approveCalls.length,
      reply_mailbox_reply_to: posts[5].body.reply_to,
      both_origin_uid: posts[7].body.origin_uid,
      offline_replay_same_cmid: replaySlice[0].body.clientMessageId === replaySlice[1].body.clientMessageId,
      offline_replay_order: replaySlice.map((p) => p.body.text),
      virtualized_dom_bubbles: bubbleCount,
      retry_429_notice: noticeText,
      retry_429_calls_250ms_2350ms: [callsAt250, callsAt2350],
      page_errors: errs,
    };
    await ctx.close();
  }

  // ---------------- 4. Fallback mode (window.TalkRoom absent): [지적 a] & [지적 b] ----------------
  for (const [vpName, w, h, hasTouch] of [["1440", 1440, 900, false], ["390", 390, 844, true]]) {
    const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 2, hasTouch });
    const page = await ctx.newPage();
    await page.route("**/*", (route) => {
      const u = new URL(route.request().url());
      if (u.origin !== origin) return route.abort();
      if (u.pathname.endsWith("/talkroom.js")) return route.fulfill({ status: 200, contentType: "application/javascript", body: "/* blocked for fallback check */" });
      if (u.pathname.startsWith("/api/")) return route.abort();
      return route.continue();
    });
    await page.addInitScript(() => localStorage.setItem("office.chef.v3_seen", "1"));
    await page.goto(baseUrl);
    await page.waitForFunction(() => window.__CHEF_UI);

    const readCounts = () => page.evaluate(() => {
      const r = document.getElementById("chefRoot");
      const arch = r.querySelector(".tp-arch");
      return {
        talkroom_flag: r.dataset.talkroom || "0",
        header_chip: r.querySelector("#tpStatus .ck-chip-txt").textContent,
        tab_unread: r.querySelector("#tabTalkN").hidden ? "0" : r.querySelector("#tabTalkN").textContent,
        top_cards: r.querySelectorAll("#tpThreads > .tp-card").length,
        visible_needs_human: [...r.querySelectorAll("#tpThreads > .tp-card .ck-chip-txt")].filter((e) => e.textContent === "사람 확인 필요").length,
        archived_summary: arch ? arch.querySelector("summary span").textContent : "없음",
        archived_open: arch ? arch.open : false,
        selector_count: r.querySelector("#ckJobSel").options.length,
        overflow_x: document.documentElement.scrollWidth - window.innerWidth,
      };
    });

    await page.evaluate((d) => { window.__CHEF_UI.setMode("chef"); window.__CHEF_UI.applySync(d, true); }, syncPayload(jobsBefore));
    if (w < 768) await page.evaluate(() => window.__CHEF_UI.setTab("talk"));
    await page.waitForTimeout(200);
    const before = await readCounts();

    await page.evaluate((d) => { window.__CHEF_UI.applySync(d, true); }, syncPayload(jobsFull));
    await page.waitForTimeout(200);
    const after = await readCounts();
    if (vpName === "390") await page.screenshot({ path: path.join(here, "fallback-archive-390.png") });

    // Edge cases of supersededMap (pure function check on 1440)
    if (vpName === "1440") {
      report.superseded_edges = await page.evaluate((P1) => {
        const iso = (m) => new Date(Date.UTC(2026, 11, 17, 3, m)).toISOString();
        const sm = window.__CHEF_UI.supersededMap;
        // (1) title-only without goal (matches real _chef_job which omits goal!)
        const titleOnly = [
          { job_id: "job_14808cb3ca18", title: "UI/UX P1 계약·복구 마무리 6차", status: "done", created_at: iso(70) },
          ...P1.slice().reverse().map((id, i) => ({
            job_id: id, title: i === 4 ? "UI/UX P1 계약·복구" : "UI/UX P1 계약·복구 마무리 " + (5 - i) + "차",
            status: "needs_human", created_at: iso(60 - i * 10),
          })),
        ];
        // (2) heir is still running (NOT done) -> must NOT archive
        const runningHeir = [
          { job_id: "job_bbbbbbbbbbbb", title: "UI/UX P1 계약·복구 마무리 2차", status: "running", created_at: iso(20) },
          { job_id: "job_aaaaaaaaaaaa", title: "UI/UX P1 계약·복구 마무리 1차", status: "needs_human", created_at: iso(10) },
        ];
        // (3) goal ref only (different title) -> archived via job_id ref
        const goalRefOnly = [
          { job_id: "job_dddddddddddd", title: "완전히 다른 제목 완료", goal: "승계 job_cccccccccccc", status: "done", created_at: iso(20) },
          { job_id: "job_cccccccccccc", title: "첫 시도 제목", goal: "원본", status: "needs_human", created_at: iso(10) },
        ];
        return {
          title_only_count: Object.keys(sm(titleOnly)).length,
          running_heir_count: Object.keys(sm(runningHeir)).length,
          goal_ref_only_count: Object.keys(sm(goalRefOnly)).length,
        };
      }, P1);
    }

    // [지적 b] 6 labels chip clipping check
    const labelStatuses = ["needs_human", "running", "reviewing", "done", "failed", "approval_pending"];
    const lJobs = labelStatuses.map((s, i) => ({
      job_id: "job_" + String(i).repeat(12),
      title: "아주 긴 제목이 들어간 작업 — 390px 톡방 목록 카드에서 배지가 잘리지 않는지 검사하는 회차 " + i,
      status: s,
      created_at: isoM(i),
    }));
    await page.evaluate((d) => { window.__CHEF_UI.applySync(d, true); }, {
      ...syncPayload(lJobs),
      threads: lJobs.map((j) => ({ job_id: j.job_id, unread: 1, text: "미리보기", status: j.status, at: j.created_at })),
    });
    await page.waitForTimeout(200);
    const badgeChecks = await page.evaluate(() => {
      return [...document.querySelectorAll("#chefRoot #tpThreads .tp-card")].map((card) => {
        const chip = card.querySelector(".ck-chip");
        const txt = chip.querySelector(".ck-chip-txt");
        const c = card.getBoundingClientRect();
        const k = chip.getBoundingClientRect();
        const t = txt.getBoundingClientRect();
        const range = document.createRange();
        range.selectNodeContents(txt);
        const need = range.getBoundingClientRect().width;
        return {
          label: txt.textContent,
          chip_w: Math.round(k.width * 10) / 10,
          text_need_w: Math.round(need * 10) / 10,
          clipped: need > t.width + 0.5 || t.right > k.right + 0.5 || k.right > c.right + 0.5 || k.left < c.left - 0.5,
        };
      });
    });
    if (vpName === "390") await page.screenshot({ path: path.join(here, "fallback-badges-390.png") });

    report.fallback_archive_and_badges[vpName] = { before, after, badges: badgeChecks };
    await ctx.close();
  }
} finally {
  await browser.close();
  server.close();
}

fs.writeFileSync(path.join(here, "verify-ui-results.json"), JSON.stringify(report, null, 2));
console.log(JSON.stringify(report, null, 2));
