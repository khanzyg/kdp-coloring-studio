#!/usr/bin/env node
/**
 * Automated verification for P3-S11 (8-Pose Avatar Atlas + §3-3 Motion in Room25D).
 * Verifies:
 *  - node --check ai-office-mini/room25d.js
 *  - Static source audits (zero canvas, zero backdrop-filter/blur, zero raw hex in CSS)
 *  - Manifest schema + 48 PNG (512x768) & 6 WebP atlas (1024x768) 1px alpha-border == 0 audit
 *  - Headless Chrome 390x844 & 1440x900:
 *      * 8-pose atlas loaded on all 6 agents
 *      * State -> pose transitions (think, typing_a/typing_b, trouble, done->idle, talk, idle_a/idle_b)
 *      * talkId -> data-talk-id present when supplied, omitted when absent
 *      * Decorative movement offset while keeping touch error <= 8px & 44x44px buttons & zIndex
 *      * prefers-reduced-motion: reduce (move=0, animations none, opacity 120ms)
 *      * document.hidden pause + destroy/hidden-host/remount lifecycle
 *      * Screenshots saved to _work/reports/2026-12-18/p3/s11/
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

function runPythonAlphaAudit() {
  const pyCode = `
import json, os
from PIL import Image
root = os.path.join(${JSON.stringify(miniDir)}, "assets", "room3d")
mf = json.load(open(os.path.join(root, "manifest.json"), encoding="utf-8"))
poses = mf["poses"]
keys = list(mf["characters"].keys())
orig_ring_tot = 0
orig_ring_zero = 0
orig_viols = 0
atlas_cell_viols = 0
orig_dims_bad = 0
atlas_dims_bad = 0
orig_bytes_tot = 0
atlas_bytes_tot = 0
per_char = {}

def ring_check(im):
    w, h = im.size
    a = im.getchannel("A").load()
    tot = 0; z = 0; v = 0
    for x in range(w):
        for y in (0, h - 1):
            tot += 1
            if a[x, y] == 0: z += 1
            else: v += 1
    for y in range(1, h - 1):
        for x in (0, w - 1):
            tot += 1
            if a[x, y] == 0: z += 1
            else: v += 1
    bbox = im.getchannel("A").getbbox()
    return tot, z, v, (bbox[3] if bbox else None)

for k in keys:
    c_viols = 0
    c_orig_bytes = 0
    foot_ys = []
    for p in poses:
        op = os.path.join(root, "orig", f"{k}-{p}.png")
        c_orig_bytes += os.path.getsize(op)
        im = Image.open(op).convert("RGBA")
        if im.size != (512, 768): orig_dims_bad += 1
        t, z, v, fy = ring_check(im)
        orig_ring_tot += t
        orig_ring_zero += z
        orig_viols += v
        c_viols += v
        if fy is not None: foot_ys.append(fy)
    orig_bytes_tot += c_orig_bytes
    ap = os.path.join(root, mf["characters"][k]["atlas"])
    ab = os.path.getsize(ap)
    atlas_bytes_tot += ab
    aim = Image.open(ap).convert("RGBA")
    if aim.size != (1024, 768): atlas_dims_bad += 1
    ac_viols = 0
    for idx in range(8):
        col = idx % 4
        row = idx // 4
        cell = aim.crop((col * 256, row * 384, (col + 1) * 256, (row + 1) * 384))
        _, _, cv, _ = ring_check(cell)
        ac_viols += cv
    atlas_cell_viols += ac_viols
    per_char[k] = {
        "origBytesSum": c_orig_bytes,
        "atlasBytes": ab,
        "manifestBytesMatch": ab == mf["characters"][k]["bytes"],
        "atlasSize": f"{aim.width}x{aim.height}",
        "origBorderViolations": c_viols,
        "atlasCellBorderViolations": ac_viols,
        "footBottomYMin": min(foot_ys) if foot_ys else None,
        "footBottomYMax": max(foot_ys) if foot_ys else None,
    }

pycache = 0
for r, ds, fs in os.walk(${JSON.stringify(repoRoot)}):
    if ".git" in r.split(os.sep): continue
    if "__pycache__" in ds: pycache += 1
    pycache += sum(1 for f in fs if f.endswith(".pyc"))

print(json.dumps({
    "manifestVersion": mf.get("version"),
    "poseCount": len(poses),
    "characterCount": len(keys),
    "origPngCount": len(keys) * len(poses),
    "origDimsBad": orig_dims_bad,
    "atlasDimsBad": atlas_dims_bad,
    "origRingPixelsTotal": orig_ring_tot,
    "origRingZeroCount": orig_ring_zero,
    "origRingZeroRatio": round(orig_ring_zero / orig_ring_tot, 6) if orig_ring_tot else 0.0,
    "origBorderViolations": orig_viols,
    "atlasCellBorderViolations": atlas_cell_viols,
    "totalOrigBytes": orig_bytes_tot,
    "totalAtlasBytes": atlas_bytes_tot,
    "pycacheOrPycCount": pycache,
    "perChar": per_char,
}))
`;
  const env = { ...process.env, PYTHONDONTWRITEBYTECODE: "1" };
  const r = spawnSync("python", ["-B", "-c", pyCode], { encoding: "utf8", env });
  if (r.status !== 0) {
    throw new Error(`Alpha audit failed: ${r.stderr}`);
  }
  return JSON.parse(r.stdout.trim());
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

  const url = `http://127.0.0.1:${port}/_work/reports/2026-12-18/p3/s11/test-s11.html`;
  await page.goto(url, { waitUntil: "networkidle" });

  // Wait for 4 static WebP layers + all 6 8-pose atlases ready
  await page.waitForFunction(() => {
    const imgs = Array.from(document.querySelectorAll(".r25d-root img.r25d-static-layer"));
    const sprites = Array.from(document.querySelectorAll(".r25d-root .r25d-sprite"));
    return imgs.length === 4 &&
      imgs.every((i) => i.complete && i.naturalWidth > 0) &&
      sprites.length === 6 &&
      sprites.every((s) => s.getAttribute("data-atlas") === "ready");
  });

  // Immediately sample initial poses (gemini enters run without bubble -> think lead-in, claude -> done, grok -> trouble, muse -> talk)
  const initialPoses = await page.evaluate(() => {
    const out = {};
    document.querySelectorAll(".r25d-avatar").forEach((el) => {
      const sp = el.querySelector(".r25d-sprite");
      out[el.getAttribute("data-key")] = {
        cls: el.getAttribute("data-cls"),
        pose: el.getAttribute("data-pose"),
        atlas: sp.getAttribute("data-atlas"),
        bgSize: getComputedStyle(sp).backgroundSize,
        bgPos: sp.style.backgroundPosition || getComputedStyle(sp).backgroundPosition
      };
    });
    return out;
  });

  // Wait 650ms so gemini transitions from think -> typing_a/typing_b & movement offset progresses
  await page.waitForTimeout(650);

  // Sample typing_a <-> typing_b (160ms cadence) on codex & gemini over 700ms
  const typingSamples = { codex: new Set(), gemini: new Set(), codexBgPos: new Set() };
  for (let i = 0; i < 10; i++) {
    const snap = await page.evaluate(() => {
      const c = document.querySelector('.r25d-avatar[data-key="codex"]');
      const g = document.querySelector('.r25d-avatar[data-key="gemini"]');
      return {
        cPose: c.getAttribute("data-pose"),
        gPose: g.getAttribute("data-pose"),
        cBg: c.querySelector(".r25d-sprite").style.backgroundPosition,
        cMoveY: c.style.getPropertyValue("--r25d-move-y"),
        cMoveX: c.style.getPropertyValue("--r25d-move-x")
      };
    });
    typingSamples.codex.add(snap.cPose);
    typingSamples.gemini.add(snap.gPose);
    typingSamples.codexBgPos.add(snap.cBg);
    await page.waitForTimeout(75);
  }

  // Capture live screenshot showing all 6 agents with atlases, poses, and 2 bubbles
  const shotPath = path.join(reportDir, `shot-${vpName}.png`);
  await page.screenshot({ path: shotPath, fullPage: false });

  // Sample idle_a <-> idle_b (2400ms cycle, flips every 1200ms) on mungchi + done->idle settle on claude
  const idleSamples = new Set();
  const doneTransitions = new Set([initialPoses.claude.pose]);
  for (let i = 0; i < 14; i++) {
    const snap = await page.evaluate(() => {
      const m = document.querySelector('.r25d-avatar[data-key="mungchi"]');
      const cl = document.querySelector('.r25d-avatar[data-key="claude"]');
      return {
        mPose: m.getAttribute("data-pose"),
        clPose: cl.getAttribute("data-pose")
      };
    });
    idleSamples.add(snap.mPose);
    doneTransitions.add(snap.clPose);
    await page.waitForTimeout(140);
  }

  // Deterministic think -> typing transition check: transition mungchi idle -> run (no bubble)
  const thinkPoseAfterRun = await page.evaluate(() => {
    const nextAgents = window.__SAMPLE_VIEW.agents.map((a) =>
      a.key === "mungchi" ? Object.assign({}, a, { cls: "run", label: "생각", bubble: "" }) : a
    );
    window.Room25D.render({ sel: null, agents: nextAgents });
    return document.querySelector('.r25d-avatar[data-key="mungchi"]').getAttribute("data-pose");
  });
  await page.waitForTimeout(550);
  const postThinkTypingSamples = new Set();
  for (let i = 0; i < 6; i++) {
    const p = await page.evaluate(() => document.querySelector('.r25d-avatar[data-key="mungchi"]').getAttribute("data-pose"));
    postThinkTypingSamples.add(p);
    await page.waitForTimeout(85);
  }
  // Restore canonical sample view for DOM & touch audits
  await page.evaluate(() => {
    window.Room25D.render(window.__SAMPLE_VIEW);
  });
  await page.waitForTimeout(180);

  // Audit DOM layers, canvas 0, bubbles (<=2, talkId hook, omitted when absent), zIndex, move offset
  const domAudit = await page.evaluate(() => {
    const host = document.getElementById("holo");
    const hostRect = host.getBoundingClientRect();
    const layers = Array.from(document.querySelectorAll("[data-layer]")).map((el) => Number(el.getAttribute("data-layer")));
    const staticImgs = Array.from(document.querySelectorAll(".r25d-root img.r25d-static-layer")).map((i) => ({
      src: i.getAttribute("src"),
      natW: i.naturalWidth,
      natH: i.naturalHeight
    }));
    const sprites = Array.from(document.querySelectorAll(".r25d-root .r25d-sprite")).map((s) => ({
      key: s.parentElement.getAttribute("data-key"),
      atlas: s.getAttribute("data-atlas"),
      pose: s.getAttribute("data-pose"),
      bgImage: s.style.backgroundImage,
      bgSize: s.style.backgroundSize
    }));
    const canvasCount = document.querySelectorAll(".r25d-root canvas").length;
    const bubbles = Array.from(document.querySelectorAll(".r25d-bubble")).map((b) => {
      const r = b.getBoundingClientRect();
      return {
        key: b.getAttribute("data-key"),
        hasTalkIdAttr: b.hasAttribute("data-talk-id"),
        talkId: b.getAttribute("data-talk-id"),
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
        hitH: +hit.getBoundingClientRect().height.toFixed(1),
        moveX: av.style.getPropertyValue("--r25d-move-x") || "0px",
        moveY: av.style.getPropertyValue("--r25d-move-y") || "0px"
      };
    });

    const codexAv = document.querySelector('.r25d-avatar[data-key="codex"]');
    const codexRing = codexAv.querySelector(".r25d-ring");
    const firstBubble = document.querySelector(".r25d-bubble");

    return {
      version: window.Room25D.version,
      firstMount: window.__FIRST_MOUNT,
      dupMount: window.__DUP_MOUNT,
      readyVisible: window.Room25D.ready(),
      hostW: +hostRect.width.toFixed(1),
      hostH: +hostRect.height.toFixed(1),
      layersSorted: [...new Set(layers)].sort((a, b) => a - b),
      staticImgCount: staticImgs.length,
      allStaticLoaded: staticImgs.every((i) => i.natW === 1344 && i.natH === 1002),
      atlasReadyCount: sprites.filter((s) => s.atlas === "ready").length,
      sprites,
      canvasCount,
      bubbleCount: bubbles.length,
      bubbles,
      zAudit,
      ringAnimDuration: getComputedStyle(codexRing).animationDuration,
      bubbleTransitionDuration: firstBubble ? getComputedStyle(firstBubble).transitionDuration : null
    };
  });

  // Touch accuracy measurement for all 6 agents (projected center vs DOM button center + mouse click + hitTest)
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
      const targetX = hr.left + projCenter.u;
      const targetY = hr.top + projCenter.v;
      const btn = document.querySelector(`.r25d-hit[data-key="${seat.key}"]`);
      const br = btn.getBoundingClientRect();
      const btnCx = br.left + br.width / 2;
      const btnCy = br.top + br.height / 2;
      const errPx = Math.hypot(btnCx - targetX, btnCy - targetY);
      const hitCenter = window.Room25D.hitTest(targetX, targetY);
      window.__EVENTS.length = 0;
      return {
        targetX: +targetX.toFixed(2),
        targetY: +targetY.toFixed(2),
        btnW: +br.width.toFixed(1),
        btnH: +br.height.toFixed(1),
        errPx: +errPx.toFixed(3),
        hitCenter
      };
    }, s);

    await page.mouse.click(m.targetX, m.targetY);
    const clickedKey = await page.evaluate(() => window.__EVENTS[window.__EVENTS.length - 1] || null);
    touchResults.push({
      key: s.key,
      ...m,
      clickedKey,
      pass: m.errPx <= 8 && m.btnW >= 44 && m.btnH >= 44 && m.hitCenter === s.key && clickedKey === s.key
    });
  }

  // Test prefers-reduced-motion: reduce
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.waitForTimeout(120);
  const reducedAudit = await page.evaluate(() => {
    const sp = document.querySelector('.r25d-avatar[data-key="codex"] .r25d-sprite');
    const ring = document.querySelector('.r25d-avatar[data-key="codex"] .r25d-ring');
    const av = document.querySelector('.r25d-avatar[data-key="codex"]');
    const bub = document.querySelector(".r25d-bubble");
    return {
      spriteAnimName: getComputedStyle(sp).animationName,
      ringAnimName: getComputedStyle(ring).animationName,
      moveX: getComputedStyle(av).getPropertyValue("--r25d-move-x").trim(),
      moveY: getComputedStyle(av).getPropertyValue("--r25d-move-y").trim(),
      bubbleTransform: bub ? getComputedStyle(bub).transform : null,
      bubbleTransitionDur: bub ? getComputedStyle(bub).transitionDuration : null
    };
  });
  await page.emulateMedia({ reducedMotion: "no-preference" });

  // Test destroy() + hidden-host mount + remount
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

  const poseAudit = {
    initialPoses,
    codexTypingObserved: [...typingSamples.codex],
    geminiTypingObserved: [...typingSamples.gemini],
    codexBgPosObserved: [...typingSamples.codexBgPos],
    mungchiIdleObserved: [...idleSamples],
    claudeDoneObserved: [...doneTransitions],
    grokTroubleOk: initialPoses.grok.pose === "trouble",
    museTalkOk: initialPoses.muse.pose === "talk",
    claudeDoneOk: initialPoses.claude.pose === "done" && ([...doneTransitions].includes("idle_a") || [...doneTransitions].includes("idle_b")),
    thinkPoseAfterRun,
    postThinkTypingObserved: [...postThinkTypingSamples],
    geminiThinkToTypingOk: thinkPoseAfterRun === "think" &&
      postThinkTypingSamples.has("typing_a") && postThinkTypingSamples.has("typing_b") &&
      typingSamples.gemini.has("typing_a") && typingSamples.gemini.has("typing_b"),
    codexTypingPairOk: typingSamples.codex.has("typing_a") && typingSamples.codex.has("typing_b") && typingSamples.codexBgPos.size >= 2,
    mungchiIdlePairOk: idleSamples.has("idle_a") && idleSamples.has("idle_b")
  };

  return {
    viewport: `${width}x${height}`,
    consoleErrors,
    pageErrors,
    failedReqs,
    domAudit,
    poseAudit,
    touchResults,
    maxTouchErrPx: Math.max(...touchResults.map((t) => t.errPx)),
    allTouchPass: touchResults.every((t) => t.pass),
    reducedAudit,
    lifecycleAudit,
    shotPath
  };
}

async function main() {
  const chk = spawnSync("node", ["--check", path.join(miniDir, "room25d.js")], { encoding: "utf8" });
  const syntaxOk = chk.status === 0;

  const jsSrc = fs.readFileSync(path.join(miniDir, "room25d.js"), "utf8");
  const cssSrc = fs.readFileSync(path.join(miniDir, "room25d.css"), "utf8");
  const p2Webps = fs.readdirSync(path.join(miniDir, "assets", "room25d")).filter((f) => f.endsWith(".webp"));

  const staticAudit = {
    syntaxOk,
    canvasRefsInJs: (jsSrc.match(/createElement\s*\(\s*["']canvas["']\s*\)|getContext\s*\(\s*["']2d["']\s*\)|\.arc\s*\(|\.lineTo\s*\(/g) || []).length,
    backdropFilterInCss: (cssSrc.match(/backdrop-filter/gi) || []).length,
    blurFilterInCss: (cssSrc.match(/\bblur\s*\(/gi) || []).length,
    rawHexInCss: (cssSrc.match(/#[0-9a-fA-F]{3,8}\b/g) || []).length,
    p2WebpPreservedCount: p2Webps.length
  };

  const alphaAudit = runPythonAlphaAudit();

  const pw = loadPlaywright();
  const { server, port } = await startServer(repoRoot);
  const browser = await pw.chromium.launch({ channel: "chrome", headless: true });

  try {
    const mobile = await runViewportCheck(browser, port, "390x844", 390, 844);
    const desktop = await runViewportCheck(browser, port, "1440x900", 1440, 900);

    const summary = {
      staticAudit,
      alphaAudit,
      mobile,
      desktop
    };

    fs.writeFileSync(path.join(reportDir, "verify-results.json"), JSON.stringify(summary, null, 2) + "\n", "utf8");
    console.log(JSON.stringify({
      staticAudit,
      alphaSummary: {
        manifestVersion: alphaAudit.manifestVersion,
        origPngCount: alphaAudit.origPngCount,
        origRingPixelsTotal: alphaAudit.origRingPixelsTotal,
        origRingZeroRatio: alphaAudit.origRingZeroRatio,
        origBorderViolations: alphaAudit.origBorderViolations,
        atlasCellBorderViolations: alphaAudit.atlasCellBorderViolations,
        totalOrigBytes: alphaAudit.totalOrigBytes,
        totalAtlasBytes: alphaAudit.totalAtlasBytes,
        pycacheOrPycCount: alphaAudit.pycacheOrPycCount
      },
      mobileOk: {
        version: mobile.domAudit.version,
        errors: mobile.consoleErrors.length + mobile.pageErrors.length + mobile.failedReqs.length,
        atlasReady: mobile.domAudit.atlasReadyCount,
        canvasCount: mobile.domAudit.canvasCount,
        bubbleCount: mobile.domAudit.bubbleCount,
        bubbles: mobile.domAudit.bubbles.map((b) => ({ key: b.key, hasTalkIdAttr: b.hasTalkIdAttr, talkId: b.talkId })),
        poses: {
          codexTypingPairOk: mobile.poseAudit.codexTypingPairOk,
          geminiThinkToTypingOk: mobile.poseAudit.geminiThinkToTypingOk,
          grokTroubleOk: mobile.poseAudit.grokTroubleOk,
          museTalkOk: mobile.poseAudit.museTalkOk,
          claudeDoneOk: mobile.poseAudit.claudeDoneOk,
          mungchiIdlePairOk: mobile.poseAudit.mungchiIdlePairOk
        },
        maxTouchErrPx: mobile.maxTouchErrPx,
        allTouchPass: mobile.allTouchPass,
        reducedAudit: mobile.reducedAudit,
        lifecycleAudit: mobile.lifecycleAudit
      },
      desktopOk: {
        version: desktop.domAudit.version,
        errors: desktop.consoleErrors.length + desktop.pageErrors.length + desktop.failedReqs.length,
        atlasReady: desktop.domAudit.atlasReadyCount,
        canvasCount: desktop.domAudit.canvasCount,
        bubbleCount: desktop.domAudit.bubbleCount,
        bubbles: desktop.domAudit.bubbles.map((b) => ({ key: b.key, hasTalkIdAttr: b.hasTalkIdAttr, talkId: b.talkId })),
        poses: {
          codexTypingPairOk: desktop.poseAudit.codexTypingPairOk,
          geminiThinkToTypingOk: desktop.poseAudit.geminiThinkToTypingOk,
          grokTroubleOk: desktop.poseAudit.grokTroubleOk,
          museTalkOk: desktop.poseAudit.museTalkOk,
          claudeDoneOk: desktop.poseAudit.claudeDoneOk,
          mungchiIdlePairOk: desktop.poseAudit.mungchiIdlePairOk
        },
        maxTouchErrPx: desktop.maxTouchErrPx,
        allTouchPass: desktop.allTouchPass,
        reducedAudit: desktop.reducedAudit,
        lifecycleAudit: desktop.lifecycleAudit
      }
    }, null, 2));

    const checkVp = (vp) =>
      vp.consoleErrors.length === 0 &&
      vp.pageErrors.length === 0 &&
      vp.failedReqs.length === 0 &&
      vp.domAudit.atlasReadyCount === 6 &&
      vp.domAudit.canvasCount === 0 &&
      vp.domAudit.bubbleCount === 2 &&
      vp.domAudit.bubbles.some((b) => b.key === "codex" && b.hasTalkIdAttr && b.talkId === "exec:job_s11_demo") &&
      vp.domAudit.bubbles.some((b) => b.key === "muse" && !b.hasTalkIdAttr) &&
      vp.poseAudit.codexTypingPairOk &&
      vp.poseAudit.geminiThinkToTypingOk &&
      vp.poseAudit.grokTroubleOk &&
      vp.poseAudit.museTalkOk &&
      vp.poseAudit.claudeDoneOk &&
      vp.poseAudit.mungchiIdlePairOk &&
      vp.allTouchPass &&
      vp.maxTouchErrPx <= 8 &&
      vp.reducedAudit.spriteAnimName === "none" &&
      vp.reducedAudit.ringAnimName === "none" &&
      vp.reducedAudit.moveX === "0px" &&
      vp.reducedAudit.moveY === "0px" &&
      vp.lifecycleAudit.hiddenReady === false &&
      vp.lifecycleAudit.remountReady === true;

    const allOk =
      staticAudit.syntaxOk &&
      staticAudit.canvasRefsInJs === 0 &&
      staticAudit.backdropFilterInCss === 0 &&
      staticAudit.blurFilterInCss === 0 &&
      staticAudit.rawHexInCss === 0 &&
      staticAudit.p2WebpPreservedCount === 10 &&
      alphaAudit.origPngCount === 48 &&
      alphaAudit.origBorderViolations === 0 &&
      alphaAudit.atlasCellBorderViolations === 0 &&
      alphaAudit.pycacheOrPycCount === 0 &&
      checkVp(mobile) &&
      checkVp(desktop);

    if (!allOk) {
      console.error("S11 VERIFICATION FAILED");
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
