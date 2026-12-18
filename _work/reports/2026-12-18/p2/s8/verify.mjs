#!/usr/bin/env node
/* P2-S8 실측: headless Chromium 1440·390 — 승계 아카이브 전/후, 배지 잘림, 6종 컴포넌트 치수, TalkRoom 계약, 접근성 동등 검사.
   실행: node _work/reports/2026-12-18/p2/s8/verify.mjs  (playwright 전역 설치본 사용, 네트워크·브리지 불필요) */
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const here = path.dirname(fileURLToPath(import.meta.url));
const mini = path.resolve(here, "../../../../../ai-office-mini");
const { chromium } = require("C:/Users/YongMin/AppData/Roaming/npm/node_modules/playwright");

const mime = { ".html": "text/html; charset=utf-8", ".js": "application/javascript", ".css": "text/css", ".json": "application/json", ".jpg": "image/jpeg", ".png": "image/png", ".webp": "image/webp" };
const server = http.createServer((req, res) => {
  const rel = decodeURIComponent((req.url || "/").split("?")[0]).replace(/^\/+/, "") || "index.html";
  const abs = path.resolve(mini, rel);
  if (!abs.startsWith(mini) || !fs.existsSync(abs) || fs.statSync(abs).isDirectory()) {
    res.writeHead(404, { "Content-Type": "application/json" }); res.end("{}"); return;
  }
  res.writeHead(200, { "Content-Type": mime[path.extname(abs)] || "application/octet-stream" });
  fs.createReadStream(abs).pipe(res);
});
await new Promise((r) => server.listen(0, "127.0.0.1", r));
const base = "http://127.0.0.1:" + server.address().port + "/index.html";

/* ---- 픽스처: P1 옛 needs_human 5회차 + 6차 done (제목은 가정, job_id 는 실제) ---- */
const iso = (m) => new Date(Date.UTC(2026, 11, 17, 3, m)).toISOString();
const P1 = ["job_41c91d524952", "job_e706ba9248a7", "job_3c4ca3c44cba", "job_2ecbd5b048b4", "job_00eb53b270b9"];
const jobs = [
  { job_id: "job_df07a1b649cf", title: "UI/UX P2 2.5D 입체방·셰프 컴포넌트·통합 톡방", goal: "P2 완주", status: "running", created_at: iso(90) },
  { job_id: "job_aaaaaaaaaaaa", title: "표지 시안 3종 비교", goal: "표지", status: "needs_human", created_at: iso(80) },
  { job_id: "job_14808cb3ca18", title: "UI/UX P1 계약·복구 마무리 6차", goal: "이어달리기: job_00eb53b270b9 의 남은 검수 마감", status: "done", created_at: iso(70) },
  ...P1.slice().reverse().map((id, i) => ({
    job_id: id, title: i === 4 ? "UI/UX P1 계약·복구" : "UI/UX P1 계약·복구 마무리 " + (5 - i) + "차",
    goal: i === 4 ? "P1 계약·복구" : "이어달리기: " + P1[3 - i] + " 후속", status: "needs_human", created_at: iso(60 - i * 10)
  }))
];
const threads = jobs.map((j, i) => ({ job_id: j.job_id, unread: i === 0 ? 2 : 3, text: "마지막 메시지 " + j.job_id, status: j.status, at: j.created_at }));
const tasks = Array.from({ length: 14 }, (_, i) => ({
  task_id: "t" + (i + 1), title: ["2.5D 파이프라인", "폴백 상태머신", "셰프 컴포넌트 6종 정리와 승계 아카이브 그리고 배지 잘림 수정까지", "통합 톡방 5탭"][i % 4] + " " + (i + 1),
  status: ["done", "running", "reviewing", "pending", "failed", "stopped"][i % 6], agent: ["gemini", "codex", "claude", "grok"][i % 4],
  model: ["gemini-4-neon", "gpt-6.3-astra", "claude-fable-5-2", "grok-4.7"][i % 4], phase: "work",
  depends_on: i < 4 ? [] : i < 9 ? ["t" + (i - 3)] : ["t" + (i - 4), "t" + (i - 5)], write_scope: ["a"], done_criteria: ["기준"], timeout_s: 900, max_attempts: 2
}));
let n = 0;
const ev = (type, task_id, payload) => ({ event_id: "e" + String(++n).padStart(4, "0"), type, task_id, at: iso(91 + n), payload: payload || {} });
const events = [
  ev("job.started"), ev("task.started", "t2", { agent: "codex" }), ev("task.progress", "t2", { agent: "codex", message: "진행 1" }),
  ev("task.progress", "t2", { agent: "codex", message: "진행 2" }), ev("task.progress", "t2", { agent: "codex", message: "진행 3 (최신)" }),
  ev("task.handed_off", "t3", { previous_agent: "claude", agent: "codex" }), ev("task.rejected", "t4", { agent: "grok" }), ev("task.done", "t1", { agent: "gemini" })
];
const syncOf = (list) => ({ agents: {}, health: { enabled: true }, jobs: list, threads: threads.filter((t) => list.some((j) => j.job_id === t.job_id)),
  job: list[0], tasks, approvals: [], events, last_event_id: "e0008" });
const before = jobs.filter((j) => j.job_id !== "job_14808cb3ca18"); /* 6차가 아직 없을 때 */

const LABELS = ["needs_human", "running", "reviewing", "done", "failed", "approval_pending"];
const labelJobs = LABELS.map((s, i) => ({ job_id: "job_" + String(i).repeat(12), title: "긴 제목이 붙은 작업 — 톡방 카드에서 배지가 눌리는지 확인하는 회차 " + i, goal: "", status: s, created_at: iso(i) }));

const out = { viewports: {} };
const browser = await chromium.launch();
for (const [name, w, h] of [["1440", 1440, 900], ["390", 390, 844]]) {
  const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 2, hasTouch: w < 500 });
  const page = await ctx.newPage();
  const errs = [];
  page.on("console", (m) => { if (m.type() === "error" && !/Failed to load resource|ERR_FAILED/.test(m.text())) errs.push(m.text()); });
  page.on("pageerror", (e) => errs.push("pageerror: " + e.message));
  await page.route("**/*", (route) => { /* 폴링이 픽스처를 덮지 못하게 브리지 호출은 끊는다(정적 파일만 통과) */
    const u = new URL(route.request().url());
    return /\.(html|js|css|jpg|png|webp|json|m4a)$/.test(u.pathname) ? route.continue() : route.abort();
  });
  await page.goto(base);
  await page.waitForFunction(() => window.__CHEF_UI);
  const apply = (d) => page.evaluate((d) => { window.__CHEF_UI.setMode("chef"); window.__CHEF_UI.applySync(d, true); }, d);
  const counts = () => page.evaluate(() => {
    const r = document.getElementById("chefRoot"), q = (s) => r.querySelector(s);
    const arch = q(".tp-arch");
    return {
      header_chip: q("#tpStatus .ck-chip-txt").textContent,
      tab_unread: q("#tabTalkN").hidden ? "0" : q("#tabTalkN").textContent,
      top_level_cards: r.querySelectorAll("#tpThreads > .tp-card").length,
      needs_human_badges_visible: [...r.querySelectorAll("#tpThreads > .tp-card .ck-chip-txt")].filter((e) => e.textContent === "사람 확인 필요").length,
      archived_row: arch ? arch.querySelector("summary span").textContent : "없음",
      archived_open: arch ? arch.open : false,
      selector_options: [...q("#ckJobSel").options].map((o) => o.value)
    };
  });
  const v = (out.viewports[name] = {});

  await apply(syncOf(before)); if (w < 500) await page.evaluate(() => window.__CHEF_UI.setTab("talk"));
  await page.waitForTimeout(250);
  v.before = await counts();
  await page.screenshot({ path: path.join(here, `archive-before-${name}.png`) });

  await apply(syncOf(jobs)); await page.waitForTimeout(250);
  v.after = await counts();
  v.supersededMap = await page.evaluate((j) => window.__CHEF_UI.supersededMap(j), jobs);
  await page.screenshot({ path: path.join(here, `archive-after-${name}.png`) });
  await page.evaluate(() => { document.querySelector("#chefRoot .tp-arch").open = true; });
  await page.screenshot({ path: path.join(here, `archive-open-${name}.png`) });

  /* 컴포넌트 6종 */
  if (w < 500) await page.evaluate(() => window.__CHEF_UI.setTab("stage"));
  await page.waitForTimeout(300);
  await page.screenshot({ path: path.join(here, `components-stage-${name}.png`), fullPage: false });
  const dims = (tab) => page.evaluate((tab) => {
    const r = document.getElementById("chefRoot"), box = (s) => { const e = r.querySelector(s); if (!e) return null; const b = e.getBoundingClientRect(); return { w: Math.round(b.width * 10) / 10, h: Math.round(b.height * 10) / 10 }; };
    const cs = (s, p) => { const e = r.querySelector(s); return e ? getComputedStyle(e)[p] : null; };
    const o = { overflow_x: document.documentElement.scrollWidth - window.innerWidth };
    if (tab === "stage") Object.assign(o, {
      badge: box(".pod-main"), badge_avatar: box(".pod-av"), badge_name_px: cs(".pod-id b", "fontSize"), badge_model_px: cs(".pod-id small", "fontSize"),
      badge_life_dot: getComputedStyle(r.querySelector(".pod-life"), "::before").width, reserve_chips: r.querySelectorAll(".pod-res span").length,
      tree_row: box(".ck-tree .tr-row"), tree_indent: cs(".ck-tree ul", "paddingLeft"), tree_more: [...r.querySelectorAll(".tr-more")].map((e) => e.textContent),
      tree_tier_chips: [...r.querySelectorAll(".ck-tree .ck-chip")].map((e) => e.textContent),
      feed_items: r.querySelectorAll("#ckFeedList li:not(.feed-sep)").length, feed_seps: [...r.querySelectorAll(".feed-sep")].map((e) => e.textContent),
      feed_avatar: box(".feed-av"), feed_progress_rows: [...r.querySelectorAll('#ckFeedList li[data-type="task.progress"]')].map((e) => e.textContent),
      steps: [...r.querySelectorAll("#ckSteps li")].map((e) => e.textContent.trim()), prog_track_h: cs(".ck-prog", "height"), prog_transform: r.querySelector("#ckProgFill").style.transform
    });
    else Object.assign(o, {
      ticket: box(".ord"), ticket_rail: cs(".ord", "borderLeftWidth"), ticket_id_font: cs(".ord-open i", "fontFamily"), ticket_title_clamp: cs(".ord-open b", "webkitLineClamp"),
      dag_layers: r.querySelectorAll(".dag-layer").length, dag_nodes: r.querySelectorAll(".dag-node").length, dag_node: box(".dag-node"), dag_more: (r.querySelector(".dag-more") || {}).textContent,
      dag_edges: r.querySelectorAll(".dag-edges path").length, dag_edges_dashed: r.querySelectorAll(".dag-edges path.blocked").length,
      dag_edge_w: cs(".dag-edges path", "strokeWidth"), dag_transition: cs(".dag-node", "transitionDuration")
    });
    return o;
  }, tab);
  v.stage = await dims("stage");
  if (w < 500) { await page.evaluate(() => window.__CHEF_UI.setTab("dag")); await page.waitForTimeout(300); await page.screenshot({ path: path.join(here, `components-dag-${name}.png`) }); }
  v.dag = await dims("dag");

  /* 배지 잘림: 6개 상태 라벨 */
  await apply({ ...syncOf(labelJobs), threads: labelJobs.map((j) => ({ job_id: j.job_id, unread: 1, text: "미리보기", status: j.status, at: j.created_at })) });
  if (w < 500) await page.evaluate(() => window.__CHEF_UI.setTab("talk"));
  await page.waitForTimeout(250);
  v.badges = await page.evaluate(() => [...document.querySelectorAll("#chefRoot #tpThreads .tp-card")].map((card) => {
    const chip = card.querySelector(".ck-chip"), txt = chip.querySelector(".ck-chip-txt"), c = card.getBoundingClientRect(), t = txt.getBoundingClientRect(), k = chip.getBoundingClientRect();
    const range = document.createRange(); range.selectNodeContents(txt); const need = range.getBoundingClientRect().width;
    return { label: txt.textContent, chip_w: Math.round(k.width), text_w: Math.round(need), clipped: need > t.width + 0.5 || t.right > k.right + 0.5 || k.right > c.right + 0.5 || k.left < c.left - 0.5 };
  }));
  await page.screenshot({ path: path.join(here, `badges-${name}.png`) });

  /* 접근성 동등 검사 (axe-core 미설치 → axe critical 규칙 중 해당되는 것만 직접 구현) */
  v.a11y = await page.evaluate(() => {
    const r = document.getElementById("chefRoot"), bad = [];
    const vis = (e) => !!(e.offsetWidth || e.offsetHeight);
    const name = (e) => (e.getAttribute("aria-label") || (e.getAttribute("aria-labelledby") && document.getElementById(e.getAttribute("aria-labelledby")) || {}).textContent || e.textContent || e.title || "").trim();
    r.querySelectorAll("button,[role=tab],summary").forEach((e) => { if (vis(e) && !name(e)) bad.push("button-name:" + e.outerHTML.slice(0, 80)); });
    r.querySelectorAll("img").forEach((e) => { if (!e.hasAttribute("alt")) bad.push("image-alt"); });
    r.querySelectorAll("select,textarea,input:not([type=hidden]):not([type=file])").forEach((e) => { if (vis(e) && !name(e) && !e.placeholder && !(e.id && r.querySelector('label[for="' + e.id + '"]'))) bad.push("label:" + e.id); });
    r.querySelectorAll("ul,ol").forEach((e) => { [...e.children].forEach((c) => { if (c.tagName !== "LI") bad.push("list:" + e.id); }); });
    const ids = {}; r.querySelectorAll("[id]").forEach((e) => { ids[e.id] = (ids[e.id] || 0) + 1; });
    Object.keys(ids).forEach((k) => { if (ids[k] > 1) bad.push("duplicate-id:" + k); });
    r.querySelectorAll("[aria-hidden=true]").forEach((e) => { if (e.querySelector("button,a[href],select,textarea,input")) bad.push("aria-hidden-focus"); });
    return bad;
  });
  v.console_errors = errs.slice();

  /* reduced-motion: 애니메이션 0 */
  await page.emulateMedia({ reducedMotion: "reduce" });
  v.reduced_motion_running_animations = await page.evaluate(() => document.getAnimations().filter((a) => a.playState === "running" && a.effect && a.effect.target && a.effect.target.closest && a.effect.target.closest("#chefRoot")).length);
  await ctx.close();
}

/* TalkRoom 마운트 계약: 있으면 mount 1회 + setJob, 톡 폴링 0 / 없으면 폴백 */
{
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await ctx.newPage();
  const talkCalls = [];
  await page.route("**/*", (route) => {
    const u = new URL(route.request().url());
    if (/talk/.test(u.pathname) && !/\.js$|\.css$/.test(u.pathname)) talkCalls.push(u.pathname);
    return /\.(html|js|css|jpg|png|webp|json|m4a)$/.test(u.pathname) ? route.continue() : route.abort();
  });
  await page.addInitScript(() => { window.__tr = { mount: 0, setJob: [] }; window.TalkRoom = { mount(el) { window.__tr.mount++; el.textContent = "TALKROOM"; }, setJob(id) { window.__tr.setJob.push(id); } }; });
  await page.goto(base);
  await page.waitForFunction(() => window.__CHEF_UI);
  const d = syncOf(jobs);
  await page.evaluate((d) => { const u = window.__CHEF_UI; u.setMode("chef"); u.applySync(d, true); u.applySync(d, true); u.applySync({ ...d, job: d.jobs[1], jobs: d.jobs.slice(1) }, true); }, d);
  await page.waitForTimeout(400);
  out.talkroom = await page.evaluate(() => {
    const r = document.getElementById("chefRoot"), m = r.querySelector('section.ck-col-right[data-pane="talk"] > #talkRoomMount.talkroom-mount');
    return { mount_in_talk_pane: !!m, mount_calls: window.__tr.mount, setJob_calls: window.__tr.setJob, mount_visible: !!m.offsetHeight,
      legacy_ui_visible: ["#tpThreads", ".tp-wrap", ".tp-head"].map((s) => !!r.querySelector(s).offsetHeight), legacy_cards_rendered: r.querySelectorAll(".tp-card").length };
  });
  out.talkroom.talk_poll_requests = talkCalls;
  await ctx.close();
}
await browser.close(); server.close();

/* 정적 감사: 이번 변경에서 새로 들어온 raw hex · primitive 직접 참조 */
const { execSync } = await import("node:child_process");
const diff = execSync("git diff -U0 -- ai-office-mini/chef.css ai-office-mini/chef.js", { cwd: path.resolve(mini, ".."), encoding: "utf8" });
const added = diff.split("\n").filter((l) => /^\+[^+]/.test(l));
out.new_raw_hex = added.filter((l) => /#[0-9a-fA-F]{3,8}\b/.test(l.replace(/#[a-zA-Z][\w-]*/g, (m) => (/^#[0-9a-fA-F]+$/.test(m) ? m : ""))));
out.primitive_refs_added = added.filter((l) => /var\(--p-/.test(l));
fs.writeFileSync(path.join(here, "verify-results.json"), JSON.stringify(out, null, 2));
console.log(JSON.stringify(out, null, 1));
