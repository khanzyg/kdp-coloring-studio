// r2 독립 실측: node _work/reports/2026-12-18/p3/r2/verify-r2.mjs
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, "../../../../..");
const MINI_DIR = path.join(ROOT, "ai-office-mini");
const STAGE_DIR = path.join(ROOT, "desktop/stage");

const OfficeBubble = require(path.join(MINI_DIR, "office-bubble.js"));
const OfficeTalk = require(path.join(MINI_DIR, "talk-schema.js"));

const results = {
  adversarial: {},
  mini_1440_chef: {},
  mini_1440_3d: {},
  mini_390_25d: {},
  mini_reduced_motion: {},
  desktop_stage: {}
};

// --- Part A: Adversarial OfficeBubble.clean() cases + dump for 3-way parity ---
const s12Cases = JSON.parse(fs.readFileSync(path.join(ROOT, "_work/reports/2026-12-18/p3/s12/bubble_cases.json"), "utf8"));
const extraCases = [
  { name: "adv-inline-pid", in: "프로세스 `pid=31388` 정리 완료했어요." },
  { name: "adv-unclosed-fence", in: "```bash\nnetstat -ano\n8765 pid=31388" },
  { name: "adv-embedded-eq3", in: "결과 === 정상입니다" },
  { name: "adv-raw-pid-eq", in: "서버 pid=1234 정상 동작 중입니다." },
  { name: "adv-pure-emoji", in: "🎉🔥✅" },
  { name: "adv-pure-symbols", in: "--- === *** /// :::" },
  { name: "adv-japanese", in: "テスト完了しました。問題は見つかりませんでした。" },
  { name: "adv-en-long", in: "This is a deliberately very long English sentence designed to exceed one hundred characters so we can verify truncation works cleanly with an ellipsis at the end." },
  { name: "adv-single-ko", in: "끝" },
  { name: "adv-two-sentences", in: "첫 번째 문장입니다. 두 번째 문장입니다. 세 번째 문장은 잘려야 합니다." },
  { name: "adv-mixed-fence-and-log", in: "2026-12-18 16:00:00 INFO boot\n```js\nconsole.log('hi');\n```\n`=== A. ports ===`\n모든 검사가 정상 통과했습니다." },
  { name: "adv-undefined", in: undefined },
  { name: "adv-number", in: 12345 },
  { name: "adv-git-only", in: "git diff --stat\ncommit abc1234" },
  { name: "adv-test-only", in: "pytest -q\n=== 10 passed ===" },
  { name: "adv-backtick-only", in: "`8765` `pid=31388` `===`" },
  { name: "adv-locked-roundtrip", in: "🔒 민감 키워드 — PC 화면에서 확인" }
];

const allCases = [...s12Cases, ...extraCases];
const jsOutputs = [];
const violations = [];
for (const c of allCases) {
  const out = OfficeBubble.clean(c.in);
  jsOutputs.push({ name: c.name, in: c.in === undefined ? null : c.in, out });
  if (out.length > 100) violations.push(`${c.name}: len=${out.length}`);
  if (out.split("\n").length > 2) violations.push(`${c.name}: lines>2`);
  if (/`|===|pid=/.test(out)) violations.push(`${c.name}: leaked=${out}`);
}
const customMax = OfficeBubble.clean("가나다라마바사아자차카타파하가나다라마바사아자차카타파하가나다라마바사아자차카타파하", { max: 30 });
if (customMax.length > 30 || !customMax.endsWith("…")) violations.push(`customMax: ${customMax}`);

results.adversarial = {
  total: allCases.length,
  violations,
  customMax,
  sampleExtra: jsOutputs.slice(s12Cases.length)
};
fs.writeFileSync(path.join(HERE, "bubble-parity-js.json"), JSON.stringify(jsOutputs, null, 2));

// --- Helper: static + mock API server ---
const MIME = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".webp": "image/webp",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".m4a": "audio/mp4",
  ".svg": "image/svg+xml"
};

let livePollCount = 0;

function createMiniServer() {
  const nowSec = Math.floor(Date.now() / 1000);
  const nowIso = new Date().toISOString();
  return http.createServer((req, res) => {
    const urlObj = new URL(req.url, "http://127.0.0.1");
    const pathname = decodeURIComponent(urlObj.pathname);

    if (pathname.startsWith("/api/")) {
      res.writeHead(200, { "content-type": "application/json; charset=utf-8" });
      if (pathname === "/api/pc/live") {
        livePollCount++;
        const agents = [
          {
            key: "codex", name: "코덱스", model: "gpt-6.3-astra", state: "done", status: "ok",
            seconds: 12, chars: 140,
            bubble: "`=== A. ports ===` `8765 pid=31388` `8770...",
            job_id: "job_r2_sync", talk_id: "exec:job_r2_sync"
          },
          {
            key: "claude", name: "클로드", model: "claude-fable-5-2", state: "done", status: "ok",
            seconds: 9, chars: 120,
            bubble: "=== A. ports ===\n8765 pid=31388\n두 포트 모두 정상입니다. 재시작은 하지 않았습니다.",
            job_id: "job_r2_dual", talk_id: "exec:job_r2_dual"
          },
          {
            key: "gemini", name: "제미나이", model: "gemini-4-neon", state: "done", status: "ok",
            seconds: 8, chars: 90,
            bubble: "`clean` 함수 검증 끝났어요.",
            job_id: "job_r2_dual", talk_id: "exec:job_r2_dual"
          },
          {
            key: "grok", name: "그록", model: "grok-4.7", state: "idle", status: "idle",
            seconds: 0, chars: 0, bubble: "", job_id: "", talk_id: ""
          }
        ];
        if (livePollCount >= 3) {
          agents[3] = {
            key: "grok", name: "그록", model: "grok-4.7", state: "done", status: "ok",
            seconds: 5, chars: 50,
            bubble: "새 실시간 메시지가 도착했어요!",
            job_id: "job_r2_arrival", talk_id: "exec:job_r2_arrival"
          };
        }
        return res.end(JSON.stringify({
          ok: true, online: true, clock: "16:20", inbox: 0,
          bridge: { version: "2.7.0", state: "ok" },
          job: { job_id: "job_r2_sync", status: "ok", kind: "검수", topic: "P3 교차검수", elapsed: 12, ok_count: 3, agent_count: 4 },
          agents,
          jobs: [], timeline: [], callers: []
        }));
      }
      if (pathname === "/api/chef/sync") {
        return res.end(JSON.stringify({
          ok: true, now: nowIso,
          health: { enabled: true },
          agents: [
            { id: "codex", name: "코덱스", model: "gpt-6.3-astra", alive: true },
            { id: "claude", name: "클로드", model: "claude-fable-5-2", alive: true },
            { id: "gemini", name: "제미나이", model: "gemini-4-neon", alive: true },
            { id: "grok", name: "그록", model: "grok-4.7", alive: true }
          ],
          jobs: [
            { job_id: "job_chef_01", title: "P3-S12 검증", status: "running", created_at: nowIso },
            { job_id: "job_chef_02", title: "배포 승인 대기", status: "approval_pending", created_at: nowIso }
          ],
          job: { job_id: "job_chef_01", title: "P3-S12 검증", status: "running", chief: "codex", created_at: nowIso },
          tasks: [
            { task_id: "t12", title: "말풍선 정제", status: "done", agent: "claude", deps: [] },
            { task_id: "r2", title: "교차검수 2", status: "running", agent: "gemini", deps: ["t12"] }
          ],
          approvals: [
            { approval_id: "ap_r2_1", status: "pending", kind: "deploy", summary: "운영 반영 승인 요청", created_at: nowIso }
          ],
          events: [
            { event_id: "evt-r2-001", type: "task.done", task_id: "t12", at: nowIso, payload: { agent: "claude", summary: "말풍선 정제 완료" } },
            { event_id: "evt-r2-002", type: "task.started", task_id: "r2", at: new Date(Date.now() + 1000).toISOString(), payload: { agent: "gemini", summary: "교차검수 시작" } }
          ],
          last_event_id: "evt-r2-002"
        }));
      }
      if (pathname === "/api/chef/jobs") {
        return res.end(JSON.stringify({
          ok: true,
          jobs: [
            { job_id: "job_chef_01", title: "P3-S12 검증", status: "running", created_at: nowIso },
            { job_id: "job_chef_02", title: "배포 승인 대기", status: "approval_pending", created_at: nowIso }
          ]
        }));
      }
      if (pathname === "/api/chef/events") {
        return res.end(JSON.stringify({
          ok: true,
          events: [
            { event_id: "evt-r2-001", type: "task.done", task_id: "t12", at: nowIso, payload: { agent: "claude", summary: "말풍선 정제 완료" } },
            { event_id: "evt-r2-002", type: "task.started", task_id: "r2", at: new Date(Date.now() + 1000).toISOString(), payload: { agent: "gemini", summary: "교차검수 시작" } }
          ],
          approvals: [
            { approval_id: "ap_r2_1", status: "pending", kind: "deploy", summary: "운영 반영 승인 요청", created_at: nowIso }
          ]
        }));
      }
      if (pathname === "/api/chef/talk") {
        return res.end(JSON.stringify({ ok: true, talk: [] }));
      }
      if (pathname === "/api/pc/ext") {
        return res.end(JSON.stringify({
          ok: true, online: true,
          whoami: { id: "user" },
          board: { topics: [{ id: "top_r2_1", title: "P3 교차검수 안건", status: "open" }] }
        }));
      }
      if (pathname === "/api/pc/board") {
        return res.end(JSON.stringify({
          ok: true, online: true,
          messages: [
            { id: "msg_r2_1", topic_id: "top_r2_1", seq: 1, author: { id: "codex", name: "코덱스" }, text: "보드 안건 테스트", created_at: nowIso },
            { id: "msg_r2_2", topic_id: "top_r2_1", seq: 2, author: { id: "user", name: "나" }, text: "내 지시 테스트", created_at: new Date(Date.now() + 500).toISOString() }
          ]
        }));
      }
      if (pathname === "/api/talk/mailbox") {
        return res.end(JSON.stringify({
          ok: true, syncedAt: nowSec,
          rows: [
            { row: 42, sender: "말랑이", role: "muse", text: "우체통 메시지 테스트", created_at: nowIso }
          ]
        }));
      }
      if (pathname === "/api/talk/outbox") {
        return res.end(JSON.stringify({ ok: true, items: [] }));
      }
      return res.end(JSON.stringify({ ok: true }));
    }

    const p = path.join(MINI_DIR, pathname === "/" ? "index.html" : pathname.replace(/^\/+/, ""));
    if (!p.startsWith(MINI_DIR) || !fs.existsSync(p) || fs.statSync(p).isDirectory()) {
      res.writeHead(404);
      return res.end();
    }
    res.writeHead(200, { "content-type": MIME[path.extname(p)] || "application/octet-stream" });
    fs.createReadStream(p).pipe(res);
  });
}

function createStageServer() {
  return http.createServer((req, res) => {
    const urlObj = new URL(req.url, "http://127.0.0.1");
    const pathname = decodeURIComponent(urlObj.pathname);
    if (pathname === "/health" || pathname.startsWith("/api/")) {
      res.writeHead(200, { "content-type": "application/json; charset=utf-8" });
      return res.end(JSON.stringify({ ok: true, agents: {}, jobs: [], timeline: [] }));
    }
    const p = path.join(STAGE_DIR, pathname === "/" ? "index.html" : pathname.replace(/^\/+/, ""));
    if (!p.startsWith(STAGE_DIR) || !fs.existsSync(p) || fs.statSync(p).isDirectory()) {
      res.writeHead(404);
      return res.end();
    }
    res.writeHead(200, { "content-type": MIME[path.extname(p)] || "application/octet-stream" });
    fs.createReadStream(p).pipe(res);
  });
}

const miniSrv = createMiniServer();
const stageSrv = createStageServer();
await new Promise(r => miniSrv.listen(0, "127.0.0.1", r));
await new Promise(r => stageSrv.listen(0, "127.0.0.1", r));
const miniBase = "http://127.0.0.1:" + miniSrv.address().port;
const stageBase = "http://127.0.0.1:" + stageSrv.address().port;

const browser = await chromium.launch({
  args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"]
});

try {
  // === Part B1: 1440×900 Chef + TalkRoom + 3D room cross-screen data-talk-id ===
  {
    livePollCount = 0;
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 });
    const page = await ctx.newPage();
    const pageErrors = [], externalReqs = [];
    page.on("pageerror", e => pageErrors.push(String(e)));
    page.on("request", r => {
      const u = r.url();
      if (!u.startsWith(miniBase) && !u.startsWith("data:") && !u.startsWith("blob:")) externalReqs.push(u);
    });

    // Spy on Element.prototype.animate to verify highlight keyframes + durations!
    await page.addInitScript(() => {
      window.__animCalls = [];
      const orig = Element.prototype.animate;
      Element.prototype.animate = function (keyframes, options) {
        if (this.classList && this.classList.contains("tr-bubble")) {
          window.__animCalls.push({
            talkId: this.getAttribute("data-talk-id"),
            keyframes,
            options
          });
        }
        return orig ? orig.call(this, keyframes, options) : { cancel() {} };
      };
    });

    await page.goto(miniBase + "/index.html?inapp=0");
    await page.waitForFunction(() => {
      const feed = document.querySelectorAll("#ckFeedList li[data-talk-id]").length;
      const room = document.querySelectorAll(".tr-bubble[data-talk-id]").length;
      return feed >= 2 && room >= 5;
    }, null, { timeout: 15000 });
    await page.waitForTimeout(500);

    await page.screenshot({ path: path.join(HERE, "r2-mini-1440-chef-talk.png") });

    const chefCheck = await page.evaluate(() => {
      const feedItems = [...document.querySelectorAll("#ckFeedList li[data-talk-id]")].map(li => ({
        talkId: li.getAttribute("data-talk-id"),
        type: li.getAttribute("data-type"),
        text: li.textContent.trim()
      }));
      const roomItems = [...document.querySelectorAll(".tr-bubble")].map(el => ({
        id: el.dataset.id,
        talkId: el.getAttribute("data-talk-id"),
        body: el.querySelector(".tr-body")?.textContent || ""
      }));
      const roomIds = roomItems.map(r => r.talkId);
      const uniqueRoomIds = new Set(roomIds);
      const tabButtons = [...document.querySelectorAll('.tr-tabs [role="tab"]')].map(b => ({
        text: b.textContent.trim(),
        selected: b.getAttribute("aria-selected")
      }));
      const badge = document.querySelector(".tr-badge")?.textContent?.trim();
      return {
        hasOfficeBubble: !!(window.OfficeBubble && typeof window.OfficeBubble.clean === "function"),
        feedItems,
        roomItems,
        roomDupCount: roomIds.length - uniqueRoomIds.size,
        idEqTalkId: roomItems.every(r => r.id === r.talkId),
        tabButtons,
        badge
      };
    });

    // Test 5 tabs click filtering
    const tabResults = {};
    const tabs = await page.locator('.tr-tabs [role="tab"]').all();
    for (let i = 0; i < tabs.length; i++) {
      const label = (await tabs[i].textContent()).trim();
      await tabs[i].click();
      await page.waitForTimeout(150);
      const ids = await page.evaluate(() => [...document.querySelectorAll(".tr-bubble")].map(e => e.getAttribute("data-talk-id")));
      tabResults[label] = ids;
    }
    // Back to 전체 tab
    await tabs[0].click();
    await page.waitForTimeout(150);

    // Test write routing target indicator
    const routingCheck = {};
    const ta = page.locator(".tr-compose textarea");
    for (const [label, txt] of [
      ["muse", "@말랑이 테스트 메시지"],
      ["board", "@4대장 테스트 메시지"],
      ["chef", "@셰프 테스트 메시지"],
      ["both", "@말랑이 @4대장 같이 보내기"],
      ["unknown", "@누구세요 테스트"]
    ]) {
      await ta.fill(txt);
      await page.waitForTimeout(100);
      const targetText = await page.locator(".tr-target button").first().textContent();
      const choicesHidden = await page.locator(".tr-choices").evaluate(el => el.hidden);
      routingCheck[label] = { targetText: targetText.trim(), choicesVisible: !choicesHidden };
    }
    await ta.fill("");

    // Trigger a live refresh so livePollCount>=3 adds exec:job_r2_arrival and verify highlight animation!
    livePollCount = 3;
    await page.evaluate(() => {
      // Force live channel re-poll via visibilitychange or waiting? Better: call TalkRoom.setJob or dispatch visibilitychange
      if (window.TalkRoom && window.TalkRoom.resume) window.TalkRoom.resume();
    });
    // Wait up to 11.5s for live channel (10s interval) to pick up exec:job_r2_arrival
    const arrivalOk = await page.waitForFunction(() =>
      !!document.querySelector('.tr-bubble[data-talk-id="exec:job_r2_arrival"]'),
      null, { timeout: 12000 }
    ).then(() => true).catch(() => false);
    const normalAnimCalls = await page.evaluate(() => window.__animCalls);

    results.mini_1440_chef = {
      ...chefCheck,
      tabResults,
      routingCheck,
      arrivalOk,
      normalAnimCalls: normalAnimCalls.filter(a => a.talkId === "exec:job_r2_arrival"),
      pageErrors,
      externalReqs
    };

    // Switch to Normal (3D room) mode and verify 3D bubbles match TalkRoom data-talk-id!
    await page.evaluate(() => {
      const b = document.querySelector('#chefModeSw button[data-mode="normal"]');
      if (b) b.click();
    });
    await page.waitForFunction(() => window.HOLO && window.HOLO.state.ready, null, { timeout: 15000 }).catch(() => {});
    await page.waitForTimeout(2000);

    // Push live payload directly to HOLO if not already polled, or wait for poll
    await page.evaluate(() => {
      if (window.HOLO && window.HOLO.live) {
        window.HOLO.live({
          ok: true, online: true,
          job: { job_id: "job_r2_sync", status: "ok", kind: "검수", topic: "P3 교차검수", elapsed: 12 },
          agents: [
            { key: "codex", name: "코덱스", state: "done", status: "ok", bubble: "`=== A. ports ===` `8765 pid=31388` `8770...", job_id: "job_r2_sync", talk_id: "exec:job_r2_sync" },
            { key: "claude", name: "클로드", state: "done", status: "ok", bubble: "=== A. ports ===\n8765 pid=31388\n두 포트 모두 정상입니다. 재시작은 하지 않았습니다.", job_id: "job_r2_dual", talk_id: "exec:job_r2_dual" }
          ]
        });
      }
    });
    await page.waitForTimeout(800);
    await page.screenshot({ path: path.join(HERE, "r2-mini-1440-3d-bubbles.png") });

    const room3dCheck = await page.evaluate(() => {
      const bubbles = [...document.querySelectorAll(".r3d-bubble")].map(el => ({
        key: el.dataset.key,
        talkId: el.getAttribute("data-talk-id"),
        text: el.textContent.trim(),
        width: Math.round(el.getBoundingClientRect().width)
      }));
      const views = (window.HOLO?.state?.views || []).map(v => ({
        key: v.key, cls: v.cls, talkId: v.talkId, bubble: v.bubble
      }));
      return { bubbles, views, ready: window.HOLO?.state?.ready };
    });

    results.mini_1440_3d = { ...room3dCheck, pageErrors, externalReqs };
    await ctx.close();
  }

  // === Part B2: Reduced Motion highlight check ===
  {
    livePollCount = 0;
    const ctx = await browser.newContext({
      viewport: { width: 1440, height: 900 },
      reducedMotion: "reduce"
    });
    const page = await ctx.newPage();
    await page.addInitScript(() => {
      window.__animCalls = [];
      const orig = Element.prototype.animate;
      Element.prototype.animate = function (keyframes, options) {
        if (this.classList && this.classList.contains("tr-bubble")) {
          window.__animCalls.push({ talkId: this.getAttribute("data-talk-id"), keyframes, options });
        }
        return orig ? orig.call(this, keyframes, options) : { cancel() {} };
      };
    });
    await page.goto(miniBase + "/index.html?inapp=0");
    await page.waitForFunction(() => document.querySelectorAll(".tr-bubble[data-talk-id]").length >= 5, null, { timeout: 15000 });
    livePollCount = 3;
    const arrivalOk = await page.waitForFunction(() =>
      !!document.querySelector('.tr-bubble[data-talk-id="exec:job_r2_arrival"]'),
      null, { timeout: 12000 }
    ).then(() => true).catch(() => false);
    const animCalls = await page.evaluate(() => window.__animCalls.filter(a => a.talkId === "exec:job_r2_arrival"));
    results.mini_reduced_motion = { arrivalOk, animCalls };
    await ctx.close();
  }

  // === Part B3: 390×844 WebGL blocked → 2.5D fallback bubble data-talk-id ===
  {
    livePollCount = 0;
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2 });
    const page = await ctx.newPage();
    const pageErrors = [], externalReqs = [];
    page.on("pageerror", e => pageErrors.push(String(e)));
    page.on("request", r => {
      const u = r.url();
      if (!u.startsWith(miniBase) && !u.startsWith("data:") && !u.startsWith("blob:")) externalReqs.push(u);
    });
    await page.addInitScript(() => {
      const origGetContext = HTMLCanvasElement.prototype.getContext;
      HTMLCanvasElement.prototype.getContext = function (type, attrs) {
        if (/webgl/i.test(type)) return null;
        return origGetContext.call(this, type, attrs);
      };
    });
    await page.goto(miniBase + "/index.html?inapp=0");
    await page.waitForTimeout(1000);
    await page.evaluate(() => {
      const b = document.querySelector('#chefModeSw button[data-mode="normal"]');
      if (b) b.click();
    });
    await page.waitForFunction(() => {
      const h = document.getElementById("room25dHost");
      return h && !h.hidden && h.children.length > 0;
    }, null, { timeout: 10000 }).catch(() => {});
    await page.evaluate(() => {
      if (window.HOLO && window.HOLO.live) {
        window.HOLO.live({
          ok: true, online: true,
          job: { job_id: "job_r2_sync", status: "ok", kind: "검수", topic: "P3 교차검수", elapsed: 12 },
          agents: [
            { key: "codex", name: "코덱스", state: "done", status: "ok", bubble: "`=== A. ports ===` `8765 pid=31388` `8770...", job_id: "job_r2_sync", talk_id: "exec:job_r2_sync" },
            { key: "claude", name: "클로드", state: "done", status: "ok", bubble: "두 포트 모두 정상입니다.", job_id: "job_r2_dual", talk_id: "exec:job_r2_dual" }
          ]
        });
      }
    });
    await page.waitForTimeout(700);
    await page.screenshot({ path: path.join(HERE, "r2-mini-390-25d-bubbles.png") });
    const fallbackCheck = await page.evaluate(() => {
      const host = document.getElementById("room25dHost");
      const bubbles = [...document.querySelectorAll("#room25dHost [data-talk-id]")].map(el => ({
        cls: el.className,
        talkId: el.getAttribute("data-talk-id"),
        text: el.textContent.trim()
      }));
      return { hostVisible: !!(host && !host.hidden), bubbles, overflowX: document.documentElement.scrollWidth - innerWidth };
    });
    results.mini_390_25d = { ...fallbackCheck, pageErrors, externalReqs };
    await ctx.close();
  }

  // === Part C: Desktop stage (desktop/stage/index.html) r128 live WebGL check ===
  {
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 });
    const page = await ctx.newPage();
    const pageErrors = [], externalReqs = [];
    page.on("pageerror", e => pageErrors.push(String(e)));
    page.on("request", r => {
      const u = r.url();
      if (!u.startsWith(stageBase) && !u.startsWith("data:") && !u.startsWith("blob:")) externalReqs.push(u);
    });
    await page.goto(stageBase + "/index.html");
    await page.waitForFunction(() => window.StageWorld && window.StageWorld.ready, null, { timeout: 15000 }).catch(() => {});
    await page.waitForTimeout(1000);
    await page.screenshot({ path: path.join(HERE, "r2-desktop-stage-1440.png") });
    const stageCheck = await page.evaluate(() => {
      const sw = window.StageWorld;
      let center = null;
      try { center = sw && typeof sw.debugCenter === "function" ? sw.debugCenter() : null; } catch (e) { center = { error: String(e) }; }
      const scripts = [...document.querySelectorAll("script[src]")].map(s => s.getAttribute("src"));
      return {
        threeRevision: window.THREE ? String(window.THREE.REVISION) : null,
        hasAddons: !!(window.THREE && window.THREE.EffectComposer && window.THREE.RenderPass &&
          window.THREE.ShaderPass && window.THREE.UnrealBloomPass && window.THREE.CopyShader &&
          window.THREE.LuminosityHighPassShader && window.THREE.BufferGeometryUtils &&
          typeof window.THREE.BufferGeometryUtils.mergeBufferGeometries === "function"),
        stageWorldReady: !!(sw && sw.ready),
        act: sw && sw._state ? sw._state.act : null,
        debugCenter: center,
        scripts
      };
    });
    results.desktop_stage = { ...stageCheck, pageErrors, externalReqs };
    await ctx.close();
  }
} finally {
  await browser.close();
  miniSrv.close();
  stageSrv.close();
}

fs.writeFileSync(path.join(HERE, "verify-r2-results.json"), JSON.stringify(results, null, 2));
console.log("verify-r2.mjs DONE");
