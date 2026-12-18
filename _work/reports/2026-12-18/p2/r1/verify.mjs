// r1 교차검수 실측 — node verify.mjs (headless Chrome, 로컬 파일만 응답, API는 빈 JSON)
import { createRequire } from "node:module";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
const require = createRequire(import.meta.url);
const pw = require("C:/Users/YongMin/AppData/Roaming/npm/node_modules/playwright");
const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, "../../../../../ai-office-mini");
const MIME = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json",
  ".webp": "image/webp", ".jpg": "image/jpeg", ".m4a": "audio/mp4", ".png": "image/png" };
const out = {};

async function run(name, args, vw, vh, loseContext) {
  const browser = await pw.chromium.launch({ channel: "chrome", headless: true, args });
  const page = await browser.newPage({ viewport: { width: vw, height: vh }, deviceScaleFactor: 2, hasTouch: vw < 500 });
  const errors = [];
  page.on("pageerror", e => errors.push(String(e).slice(0, 200)));
  await page.route("**/*", route => {
    const u = new URL(route.request().url());
    if (u.hostname !== "mini.local") return route.abort();
    const f = path.join(root, decodeURIComponent(u.pathname === "/" ? "/index.html" : u.pathname));
    if (fs.existsSync(f) && fs.statSync(f).isFile())
      return route.fulfill({ body: fs.readFileSync(f), contentType: MIME[path.extname(f)] || "application/octet-stream" });
    return route.fulfill({ status: 200, contentType: "application/json", body: "{}" });
  });
  await page.addInitScript(() => {
    window.__ph = [];
    document.addEventListener("holo:state", e => window.__ph.push([e.detail.phase, performance.now(), e.detail.retryStep]), true);
  });
  await page.goto("http://mini.local/index.html");
  await page.waitForTimeout(1500);
  const r = { errors };
  r.chefBoot = await page.evaluate(() => ({ chefOn: document.body.classList.contains("chef-on"),
    phase: document.getElementById("holo").dataset.phase, holoCanvas: document.querySelectorAll("#holoCanvas").length }));
  await page.click('button[data-mode="normal"]');
  await page.waitForTimeout(2500);
  r.boot = await page.evaluate(() => ({
    phase: document.getElementById("holo").dataset.phase, chefOn: document.body.classList.contains("chef-on"),
    tab: document.body.dataset.tab, phases: window.__ph.map(p => p[0]), rev: window.THREE && THREE.REVISION,
    canvases: document.querySelectorAll("canvas").length, holoCanvas: document.querySelectorAll("#holoCanvas").length }));
  if (loseContext && r.boot.phase === "live") {
    r.loss = await page.evaluate(() => new Promise(res => {
      const cv = document.getElementById("holoCanvas");
      const gl = cv.getContext("webgl2") || cv.getContext("webgl");
      const t0 = performance.now(); let tDom = 0;
      const tick = () => {
        const imgs = [...document.querySelectorAll("#room25dHost img")];
        if (!tDom && imgs.length) tDom = performance.now();
        if (imgs.length >= 10 && imgs.every(i => i.complete && i.naturalWidth > 0))
          return Promise.all(imgs.map(i => i.decode().catch(() => 0))).then(() => requestAnimationFrame(() =>
            res({ domMs: tDom - t0, shownMs: performance.now() - t0, imgs: imgs.length,
                  phase: document.getElementById("holo").dataset.phase,
                  canvasesNow: document.querySelectorAll("canvas").length })));
        if (performance.now() - t0 > 4000) return res({ timeout: true, imgs: imgs.length, phase: document.getElementById("holo").dataset.phase });
        requestAnimationFrame(tick);
      };
      gl.getExtension("WEBGL_lose_context").loseContext();
      tick();
    }));
    await page.waitForTimeout(400);
    r.afterLoss = await page.evaluate(() => ({ canvases: document.querySelectorAll("canvas").length,
      phases: window.__ph.map(p => p[0] + "@" + Math.round(p[1]) + "#" + p[2]) }));
  }
  // 2.5D 방 검사 (방이 떠 있을 때만)
  r.room = await page.evaluate(() => {
    const host = document.getElementById("room25dHost");
    if (!host || host.hidden || !window.Room25D || !Room25D.ready()) return null;
    const hr = host.getBoundingClientRect();
    const seats = { codex: [-2.2, -1.4], claude: [2.2, -1.4], gemini: [-2.2, 1.4], grok: [2.2, 1.4], muse: [0, 2.6], mungchi: [0, -2.6] };
    const st = host.querySelector(".r25d-stage").getBoundingClientRect();
    const scale = st.width / 448;
    const hits = {};
    for (const k in seats) {
      const [x, z] = seats[k];
      // 정본 식을 독립 계산: u=cx+32(x−z), v=cy+16(x+z)−39.2y (y=0.6 앵커), 스테이지 좌표 → client
      const u = st.left + (224 + 32 * (x - z)) * scale, v = st.top + (221.76 + 16 * (x + z) - 39.2 * 0.6) * scale;
      const b = host.querySelector('.r25d-hit[data-key="' + k + '"]').getBoundingClientRect();
      const top = document.elementFromPoint(u, v);
      const av = host.querySelector('.r25d-avatar[data-key="' + k + '"]');
      hits[k] = { w: b.width, h: b.height, err: Math.hypot(b.left + b.width / 2 - u, b.top + b.height / 2 - v),
        topIsHit: !!(top && top.closest('.r25d-hit[data-key="' + k + '"]')), topTag: top && (top.className || top.tagName),
        hitTest: Room25D.hitTest(u, v), z: av.style.zIndex, zExpect: Math.round((x + z) * 100) };
    }
    return { host: [hr.width, hr.height], scale, hits,
      layers: [...host.querySelectorAll("img.r25d-static-layer")].map(i => i.naturalWidth + "x" + i.naturalHeight),
      dataLayers: [...new Set([...host.querySelectorAll("[data-layer]")].map(e => e.dataset.layer))].sort().join(""),
      canvasInRoom: host.querySelectorAll("canvas,svg").length, canvasesDoc: document.querySelectorAll("canvas").length,
      ringColors: Object.keys(seats).map(k => k + ":" + getComputedStyle(host.querySelector('.r25d-avatar[data-key="' + k + '"] .r25d-ring')).borderTopColor),
      backdrop: [...document.querySelectorAll("#holo *")].filter(e => { const s = getComputedStyle(e); const b = e.getBoundingClientRect(); return b.width > 0 && b.height > 0 && s.visibility !== "hidden" && ((s.backdropFilter && s.backdropFilter !== "none") || /blur/.test(s.filter)); }).map(e => (e.id||"")+"."+e.className+":"+getComputedStyle(e).backdropFilter+"/"+getComputedStyle(e).filter).slice(0, 8) };
  });
  if (r.room) {
    // 말풍선: 6명 모두 bubble을 넣어도 동시 2개·폭·clamp·머리 위 간격
    r.bubbles = await page.evaluate(() => {
      const host = document.getElementById("room25dHost"), hr = host.getBoundingClientRect();
      Room25D.render({ sel: "codex", agents: ["codex", "claude", "gemini", "grok", "muse", "mungchi"].map(k => ({ key: k, cls: "run", label: "작업", bubble: "검수용 말풍선 문장입니다 " + k })) });
      return [...host.querySelectorAll(".r25d-bubble")].map(b => { const br = b.getBoundingClientRect();
        const k = b.dataset.key, av = host.querySelector('.r25d-avatar[data-key="' + k + '"]').getBoundingClientRect();
        return { k, w: br.width, left: br.left - hr.left, rightGap: hr.right - br.right, top: br.top - hr.top, headGap: av.top - br.bottom, headToTop: av.top - br.top }; });
    });
    const p = r.room.hits.codex && await page.evaluate(() => { const b = document.querySelector('.r25d-hit[data-key="grok"]').getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2]; });
    await page.mouse.click(p[0], p[1]);
    r.clickSel = await page.evaluate(() => document.querySelector('.r25d-avatar[data-selected="true"]')?.dataset.key || null);
    await page.evaluate(() => Room25D.render({ sel: null, agents: [] }));
  }
  await page.screenshot({ path: path.join(here, name + ".png") });
  await browser.close();
  out[name] = r;
}

await run("loss-390", ["--enable-unsafe-swiftshader"], 390, 844, true);
await run("nogl-390", ["--disable-gpu", "--disable-webgl", "--disable-webgl2", "--disable-3d-apis"], 390, 844, false);
await run("nogl-1440", ["--disable-gpu", "--disable-webgl", "--disable-webgl2", "--disable-3d-apis"], 1440, 900, false);
fs.writeFileSync(path.join(here, "verify-results.json"), JSON.stringify(out, null, 1));
console.log(JSON.stringify(out));
