// r1 독립 실측: node verify-r1.mjs <ai-office-mini 경로> <출력 폴더>
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const { chromium } = require(process.env.PW || "playwright");
const root = path.resolve(process.argv[2]);
const out = path.resolve(process.argv[3]);
const MIME = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json",
  ".webp": "image/webp", ".png": "image/png", ".jpg": "image/jpeg", ".m4a": "audio/mp4" };
const srv = http.createServer((q, s) => {
  const p = path.join(root, decodeURIComponent(q.url.split("?")[0]).replace(/^\/$/, "/index.html"));
  if (!p.startsWith(root) || !fs.existsSync(p) || fs.statSync(p).isDirectory()) { s.writeHead(404); return s.end(); }
  s.writeHead(200, { "content-type": MIME[path.extname(p)] || "application/octet-stream" });
  fs.createReadStream(p).pipe(s);
});
await new Promise(r => srv.listen(0, "127.0.0.1", r));
const base = "http://127.0.0.1:" + srv.address().port;
const res = {};
const browser = await chromium.launch({ args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
const save = () => fs.writeFileSync(path.join(out, "verify-r1-results.json"), JSON.stringify(res, null, 1));
const step = async (name, fn) => { try { await fn(); } catch (e) { res[name + "_ERROR"] = String(e).slice(0, 400); } save(); };

async function open(w, h, q) {
  const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 2 });
  const page = await ctx.newPage();
  const errs = [], ext = [];
  page.on("pageerror", e => errs.push(String(e)));
  page.on("request", r => { if (!r.url().startsWith(base) && !r.url().startsWith("data:") && !r.url().startsWith("blob:")) ext.push(r.url()); });
  await page.goto(base + "/index.html" + q);
  await page.waitForTimeout(1200);
  return { ctx, page, errs, ext };
}
const toNormal = async page => {
  await page.evaluate(() => { const b = document.querySelector('#chefModeSw button[data-mode="normal"]'); if (b) b.click(); });
  await page.waitForFunction(() => window.HOLO && window.HOLO.state.ready, null, { timeout: 15000 }).catch(() => {});
  await page.waitForTimeout(2500);
};
const snap = page => page.evaluate(() => {
  const d = window.HOLO.room3d(), g = window.HOLO.diag();
  const top = document.querySelector(".top"), cs = getComputedStyle(top);
  const title = top.querySelector("h1,.brand,.title") || top.firstElementChild;
  return {
    inapp: document.documentElement.getAttribute("data-inapp"), chefOn: document.body.classList.contains("chef-on"),
    phase: g.phase, ready: g.ready, fallback: g.fallback, attempts: g.attempts,
    d3: d && { ready: d.ready, isPhone: d.isPhone, tri: d.triangles, calls: d.calls, dpr: d.dpr, shadow: d.shadowMapSize,
      vramMB: d.vramMB, fps: d.fps, atlasLoaded: d.atlasLoaded, manifestLoaded: d.manifestLoaded, fallbackAvatars: d.fallbackAvatars, camera: d.camera, poses: d.poses },
    canvases: document.querySelectorAll("#holo canvas").length,
    hits: [...document.querySelectorAll(".r3d-hit")].map(e => { const r = e.getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height)]; }),
    topPad: cs.paddingTop, topH: Math.round(top.getBoundingClientRect().height),
    titleTag: title ? title.tagName + "." + title.className : null,
    titleTop: title ? Math.round(title.getBoundingClientRect().top) : null,
    modeswTop: (() => { const m = document.getElementById("chefModeSw"); return m ? Math.round(m.getBoundingClientRect().top) : null; })(),
    overflowX: document.documentElement.scrollWidth - innerWidth,
    ckCols: (() => { const s = document.querySelector(".ck-shell"); return s ? getComputedStyle(s).gridTemplateColumns : null; })(),
    rev: window.THREE && window.THREE.REVISION
  };
});

await step("A", async () => {
  const { ctx, page, errs, ext } = await open(1440, 900, "?inapp=0");
  res.d1440_chef = await snap(page);
  await toNormal(page);
  res.d1440_3d = await snap(page); save();
  res.liveHook = await page.evaluate(async () => {
    try {
      window.HOLO.live({ agents: [
        { key: "codex", status: "running", job_id: "job_r1_a", bubble: "`room3d.js` 검수 중" },
        { key: "gemini", status: "running", job_id: "job_r1_b", bubble: "아틀라스 확인" },
        { key: "grok", status: "running", job_id: "job_r1_c", bubble: "세 번째 말풍선" } ] });
    } catch (e) { return "live threw " + e; }
    await new Promise(r => setTimeout(r, 900));
    return { views: window.HOLO.state.views.map(v => [v.key, v.cls, v.talkId, v.bubble]),
      bubbles: [...document.querySelectorAll(".r3d-bubble")].map(e => [e.dataset.key, e.getAttribute("data-talk-id"), e.textContent.slice(0, 30), Math.round(e.getBoundingClientRect().width)]),
      poses: window.HOLO.room3d().poses, hasClean: !!(window.OfficeBubble && window.OfficeBubble.clean) };
  });
  await page.screenshot({ path: path.join(out, "r1-desktop-1440-3d.png") }); save();
  res.roundtrip = await page.evaluate(async () => {
    const g0 = window.HOLO.room3d();
    document.querySelector('#chefModeSw button[data-mode="chef"]').click();
    await new Promise(r => setTimeout(r, 600));
    const mid = { ready: window.HOLO.state.ready, canvas: !!document.getElementById("holoCanvas"), overlay: !!document.querySelector(".r3d-overlay") };
    document.querySelector('#chefModeSw button[data-mode="normal"]').click();
    await new Promise(r => setTimeout(r, 2500));
    const g1 = window.HOLO.room3d();
    return { mid, before: [g0.geometries, g0.textures], after: [g1.geometries, g1.textures], ready: window.HOLO.state.ready, canvases: document.querySelectorAll("#holo canvas").length };
  }); save();
  res.ctxLoss = await page.evaluate(async () => {
    const c = document.getElementById("holoCanvas"); if (!c) return "no canvas";
    const gl = c.getContext("webgl2") || c.getContext("webgl");
    const ext = gl.getExtension("WEBGL_lose_context");
    const t0 = performance.now();
    const p = new Promise(r => { const iv = setInterval(() => { const h = document.getElementById("room25dHost");
      if (h && !h.hidden && h.children.length) { clearInterval(iv); r(performance.now() - t0); } }, 4); setTimeout(() => { clearInterval(iv); r(-1); }, 3000); });
    ext.loseContext();
    const ms = await p;
    await new Promise(r => setTimeout(r, 400));
    const g = window.HOLO.diag();
    return { fallbackMs: Math.round(ms * 10) / 10, phase: g.phase, backoff: g.backoff.map(b => b.delayMs), canvas: !!document.getElementById("holoCanvas"),
      overlay: !!document.querySelector(".r3d-overlay"), r25canvas: document.querySelectorAll("#room25dHost canvas").length,
      r25hits: [...document.querySelectorAll("#room25dHost button")].slice(0, 6).map(e => { const r = e.getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height)]; }),
      r25bubbles: document.querySelectorAll("#room25dHost .r25d-bubble").length };
  });
  await page.screenshot({ path: path.join(out, "r1-fallback-25d-1440.png") });
  res.d1440_errs = errs; res.d1440_ext = ext;
  await ctx.close();
});
await step("B", async () => {
  const { ctx, page } = await open(1440, 900, "?inapp=0");
  await page.evaluate(() => document.documentElement.setAttribute("data-theme", "kenshi-dojo"));
  await toNormal(page);
  res.kenshi = await page.evaluate(() => ({ ready: window.HOLO.state.ready, canvas: !!document.getElementById("holoCanvas"), phase: window.HOLO.diag().phase }));
  await ctx.close();
});
for (const [name, q] of [["m390_normal", "?inapp=0"], ["m390_inapp", "?inapp=1"]]) {
  await step(name, async () => {
    const { ctx, page, errs } = await open(390, 844, q);
    res[name + "_chef"] = await snap(page);
    if (name === "m390_inapp") await page.screenshot({ path: path.join(out, "r1-mobile-390-chef-inapp.png") });
    await toNormal(page);
    res[name + "_3d"] = await snap(page);
    res[name + "_errs"] = errs;
    await page.screenshot({ path: path.join(out, "r1-" + name.replace("m390", "mobile-390") + "-3d.png") });
    await ctx.close();
  });
}
await step("D", async () => {
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2 });
  const page = await ctx.newPage();
  await page.addInitScript(() => { const o = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = function (t) { return /webgl/.test(t) ? null : o.apply(this, arguments); }; });
  await page.goto(base + "/index.html?inapp=0"); await page.waitForTimeout(1200);
  res.noWebgl = await page.evaluate(async () => {
    const t0 = performance.now();
    document.querySelector('#chefModeSw button[data-mode="normal"]').click();
    const ms = await new Promise(r => { const iv = setInterval(() => { const h = document.getElementById("room25dHost");
      if (h && !h.hidden && h.children.length) { clearInterval(iv); r(performance.now() - t0); } }, 4); setTimeout(() => { clearInterval(iv); r(-1); }, 3000); });
    const g = window.HOLO.diag();
    return { fallbackMs: Math.round(ms * 10) / 10, phase: g.phase, attempts: g.attempts.length, backoff: g.backoff.map(b => b.delayMs), canvas: !!document.getElementById("holoCanvas") };
  });
  await ctx.close();
});
await browser.close(); srv.close(); save();
console.log(JSON.stringify(res));
