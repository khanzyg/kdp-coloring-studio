#!/usr/bin/env node
/**
 * Automated verification for P2-S6 Room25D (Node syntax, static audits,
 * headless Chrome 390x844 & 1440x900 render + touch error <= 8px + screenshots).
 */
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { spawnSync } from "node:child_process";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const repoRoot = path.resolve(__dirname, "..", "..", "..", "..", "..");
const miniDir = path.join(repoRoot, "ai-office-mini");
const reportDir = __dirname;

function loadPlaywright() {
  const candidates = [
    "playwright",
    path.join(process.env.APPDATA || "", "npm", "node_modules", "playwright"),
    "C:/Users/YongMin/AppData/Roaming/npm/node_modules/playwright"
  ];
  for (const c of candidates) {
    try { return require(c); } catch (_) {}
  }
  throw new Error("Playwright not found.");
}

function startServer(rootDir) {
  const mime = {
    ".html": "text/html; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".webp": "image/webp",
    ".png": "image/png"
  };
  const server = http.createServer((req, res) => {
    const cleanUrl = (req.url || "/").split("?")[0];
    const rel = cleanUrl.replace(/^\/+/, "");
    const abs = path.resolve(rootDir, rel);
    if (!abs.startsWith(rootDir) || !fs.existsSync(abs) || fs.statSync(abs).isDirectory()) {
      res.writeHead(404); res.end("Not found"); return;
    }
    const ext = path.extname(abs).toLowerCase();
    res.writeHead(200, { "Content-Type": mime[ext] || "application/octet-stream" });
    fs.createReadStream(abs).pipe(res);
  });
  return new Promise((resolve) => {
    server.listen(0, "127.0.0.1", () => resolve({ server, port: server.address().port }));
  });
}

async function runViewportCheck(browser, port, vpName, width, height) {
  const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: 2 });
  const consoleErrors = [];
  const pageErrors = [];
  const failedReqs = [];

  page.on("console", (msg) => {
    if (msg.type() === "error") consoleErrors.push(msg.text());
  });
  page.on("pageerror", (err) => pageErrors.push(String(err)));
  page.on("requestfailed", (req) => failedReqs.push(`${req.url()} (${req.failure()?.errorText})`));

  const url = `http://127.0.0.1:${port}/_work/reports/2026-12-18/p2/s6/test-room25d.html`;
  await page.goto(url, { waitUntil: "networkidle" });
  await page.waitForFunction(() => {
    const imgs = Array.from(document.querySelectorAll(".r25d-root img"));
    return imgs.length === 10 && imgs.every((i) => i.complete && i.naturalWidth > 0);
  });
  await page.waitForTimeout(240);

  // Measure DOM structure, layers, zIndex, bubbles, and hidden-host ready() behavior
  const domAudit = await page.evaluate(() => {
    const host = document.getElementById("holo");
    const hostRect = host.getBoundingClientRect();
    const layers = Array.from(document.querySelectorAll("[data-layer]")).map((el) => Number(el.getAttribute("data-layer")));
    const imgs = Array.from(document.querySelectorAll(".r25d-root img")).map((i) => ({
      src: i.getAttribute("src"),
      natW: i.naturalWidth,
      natH: i.naturalHeight
    }));
    const canvasCount = document.querySelectorAll(".r25d-root canvas").length;
    const bubbles = Array.from(document.querySelectorAll(".r25d-bubble")).map((b) => {
      const r = b.getBoundingClientRect();
      return {
        key: b.getAttribute("data-key"),
        width: +r.width.toFixed(1),
        leftInHost: +(r.left - hostRect.left).toFixed(1),
        rightGap: +(hostRect.right - r.right).toFixed(1),
        topInHost: +(r.top - hostRect.top).toFixed(1),
        bottomGap: +(hostRect.bottom - r.bottom).toFixed(1)
      };
    });
    const seats = [
      { key: "codex",   x: -2.2, z: -1.4 },
      { key: "claude",  x:  2.2, z: -1.4 },
      { key: "gemini",  x: -2.2, z:  1.4 },
      { key: "grok",    x:  2.2, z:  1.4 },
      { key: "muse",    x:  0.0, z:  2.6 },
      { key: "mungchi", x:  0.0, z: -2.6 }
    ];
    const zAudit = seats.map((s) => {
      const av = document.querySelector(`.r25d-avatar[data-key="${s.key}"]`);
      const hit = document.querySelector(`.r25d-hit[data-key="${s.key}"]`);
      const expected = Math.round((s.x + s.z) * 100);
      return {
        key: s.key,
        expected,
        avatarZ: Number(av.style.zIndex),
        hitZ: Number(hit.style.zIndex),
        hitW: +hit.getBoundingClientRect().width.toFixed(1),
        hitH: +hit.getBoundingClientRect().height.toFixed(1)
      };
    });

    return {
      version: window.Room25D.version,
      firstMount: window.__FIRST_MOUNT,
      dupMount: window.__DUP_MOUNT,
      readyVisible: window.Room25D.ready(),
      hostW: +hostRect.width.toFixed(1),
      hostH: +hostRect.height.toFixed(1),
      layersSorted: [...new Set(layers)].sort((a, b) => a - b),
      imgCount: imgs.length,
      allImgsLoaded: imgs.every((i) => i.natW > 0 && i.natH > 0),
      canvasCount,
      bubbleCount: bubbles.length,
      bubbles,
      zAudit
    };
  });

  // Save screenshot with initial live view (2 bubbles visible, codex selected)
  const shotPath = path.join(reportDir, `shot-${vpName}.png`);
  await page.screenshot({ path: shotPath, fullPage: false });

  // Touch accuracy measurement for all 6 agents (projected center vs DOM button center + real mouse click + hitTest)
  const seats = [
    { key: "codex",   x: -2.2, z: -1.4 },
    { key: "claude",  x:  2.2, z: -1.4 },
    { key: "gemini",  x: -2.2, z:  1.4 },
    { key: "grok",    x:  2.2, z:  1.4 },
    { key: "muse",    x:  0.0, z:  2.6 },
    { key: "mungchi", x:  0.0, z: -2.6 }
  ];

  const touchResults = [];
  for (const s of seats) {
    const m = await page.evaluate((seat) => {
      const host = document.getElementById("holo");
      const hr = host.getBoundingClientRect();
      const projCenter = window.Room25D.project(seat.x, 0.60, seat.z);
      const projFoot = window.Room25D.project(seat.x, 0, seat.z);
      const targetX = hr.left + projCenter.u;
      const targetY = hr.top + projCenter.v;
      const footX = hr.left + projFoot.u;
      const footY = hr.top + projFoot.v;
      const btn = document.querySelector(`.r25d-hit[data-key="${seat.key}"]`);
      const br = btn.getBoundingClientRect();
      const btnCx = br.left + br.width / 2;
      const btnCy = br.top + br.height / 2;
      const errPx = Math.hypot(btnCx - targetX, btnCy - targetY);
      const hitCenter = window.Room25D.hitTest(targetX, targetY);
      const hitFoot = window.Room25D.hitTest(footX, footY);
      window.__EVENTS.length = 0;
      return {
        targetX: +targetX.toFixed(2),
        targetY: +targetY.toFixed(2),
        projU: +projCenter.u.toFixed(2),
        projV: +projCenter.v.toFixed(2),
        btnCx: +btnCx.toFixed(2),
        btnCy: +btnCy.toFixed(2),
        btnW: +br.width.toFixed(1),
        btnH: +br.height.toFixed(1),
        errPx: +errPx.toFixed(3),
        hitCenter,
        hitFoot
      };
    }, s);

    await page.mouse.click(m.targetX, m.targetY);
    const clickedKey = await page.evaluate(() => window.__EVENTS[window.__EVENTS.length - 1] || null);
    touchResults.push({
      key: s.key,
      ...m,
      clickedKey,
      pass: m.errPx <= 8 && m.hitCenter === s.key && clickedKey === s.key
    });
  }

  // Test destroy() + hidden-host mount (ready() must be false when display:none) + remount
  const lifecycleAudit = await page.evaluate(() => {
    window.Room25D.destroy();
    const afterDestroyReady = window.Room25D.ready();
    const rootAfterDestroy = document.querySelectorAll(".r25d-root").length;
    const hiddenHost = document.getElementById("hiddenHost");
    const hiddenMounted = window.Room25D.mount(hiddenHost, { assetBase: "/ai-office-mini/assets/room25d/" });
    const hiddenReady = window.Room25D.ready();
    window.Room25D.destroy();
    const holo = document.getElementById("holo");
    const remountOk = window.Room25D.mount(holo, { assetBase: "/ai-office-mini/assets/room25d/" });
    const remountReady = window.Room25D.ready();
    return {
      afterDestroyReady,
      rootAfterDestroy,
      hiddenMounted,
      hiddenReady,
      remountOk,
      remountReady
    };
  });

  await page.close();
  return {
    viewport: `${width}x${height}`,
    consoleErrors,
    pageErrors,
    failedReqs,
    domAudit,
    touchResults,
    maxTouchErrPx: Math.max(...touchResults.map((t) => t.errPx)),
    allTouchPass: touchResults.every((t) => t.pass),
    lifecycleAudit,
    shotPath
  };
}

async function main() {
  // 1. Node syntax check
  const chk = spawnSync("node", ["--check", path.join(miniDir, "room25d.js")], { encoding: "utf8" });
  const syntaxOk = chk.status === 0;

  // 2. Static source audit (zero canvas 2D fallback, zero backdrop-filter, zero blur, zero raw hex in room25d.css)
  const jsSrc = fs.readFileSync(path.join(miniDir, "room25d.js"), "utf8");
  const cssSrc = fs.readFileSync(path.join(miniDir, "room25d.css"), "utf8");
  const manifest = JSON.parse(fs.readFileSync(path.join(miniDir, "assets", "room25d", "manifest.json"), "utf8"));

  const staticAudit = {
    syntaxOk,
    canvasRefsInJs: (jsSrc.match(/createElement\s*\(\s*["']canvas["']\s*\)|getContext\s*\(\s*["']2d["']\s*\)|\.arc\s*\(|\.lineTo\s*\(/g) || []).length,
    backdropFilterInCss: (cssSrc.match(/backdrop-filter/gi) || []).length,
    blurFilterInCss: (cssSrc.match(/\bblur\s*\(/gi) || []).length,
    rawHexInCss: (cssSrc.match(/#[0-9a-fA-F]{3,8}\b/g) || []).length,
    staticWebpCount: manifest.staticLayers.length,
    avatarWebpCount: manifest.avatars.length,
    staticDecodeMB: manifest.budget.staticDecodeMB,
    totalDiskBytes: manifest.budget.totalDiskBytes
  };

  // 3. Headless Chrome tests at 390x844 and 1440x900
  const pw = loadPlaywright();
  const { server, port } = await startServer(repoRoot);
  const browser = await pw.chromium.launch({ channel: "chrome", headless: true });

  try {
    const mobile = await runViewportCheck(browser, port, "390x844", 390, 844);
    const desktop = await runViewportCheck(browser, port, "1440x900", 1440, 900);

    const summary = {
      staticAudit,
      mobile,
      desktop
    };
    fs.writeFileSync(path.join(reportDir, "verify-results.json"), JSON.stringify(summary, null, 2) + "\n", "utf8");
    console.log(JSON.stringify(summary, null, 2));

    const allOk =
      staticAudit.syntaxOk &&
      staticAudit.canvasRefsInJs === 0 &&
      staticAudit.backdropFilterInCss === 0 &&
      staticAudit.blurFilterInCss === 0 &&
      staticAudit.rawHexInCss === 0 &&
      staticAudit.staticWebpCount <= 4 &&
      staticAudit.avatarWebpCount === 6 &&
      mobile.consoleErrors.length === 0 &&
      mobile.pageErrors.length === 0 &&
      mobile.failedReqs.length === 0 &&
      mobile.allTouchPass &&
      mobile.maxTouchErrPx <= 8 &&
      desktop.consoleErrors.length === 0 &&
      desktop.pageErrors.length === 0 &&
      desktop.failedReqs.length === 0 &&
      desktop.allTouchPass &&
      desktop.maxTouchErrPx <= 8 &&
      mobile.lifecycleAudit.hiddenReady === false &&
      mobile.lifecycleAudit.remountReady === true;

    if (!allOk) {
      console.error("VERIFICATION FAILED");
      process.exit(1);
    }
  } finally {
    await browser.close();
    server.close();
  }
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
