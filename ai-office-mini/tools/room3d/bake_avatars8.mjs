#!/usr/bin/env node
/**
 * Reproducible offline 8-pose avatar baker for Room3D & Room25D (P3-S11).
 * Renders 6 characters x 8 poses = 48 transparent 512x768 RGBA PNGs into
 *   ai-office-mini/assets/room3d/orig/<key>-<pose>.png
 * Packs 6 RGBA WebP atlases (1024x768, 4x2 grid of 256x384 frames) into
 *   ai-office-mini/assets/room3d/atlas/<key>.webp
 * Audits 1px outer-border alpha == 0 integrity across all 48 PNGs & 6 atlases,
 * and writes ai-office-mini/assets/room3d/manifest.json.
 * Zero external CDN or network access. Always invokes python -B (no __pycache__).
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
const miniRoot = path.resolve(__dirname, "..", "..");
const outRoot = path.join(miniRoot, "assets", "room3d");
const origDir = path.join(outRoot, "orig");
const atlasDir = path.join(outRoot, "atlas");
const pyEncoder = path.join(__dirname, "encode_webp.py");

const POSES = ["idle_a", "idle_b", "typing_a", "typing_b", "think", "talk", "done", "trouble"];
const CHARACTERS = [
  { key: "codex",   hex: "#2dd4a7" },
  { key: "claude",  hex: "#fb923c" },
  { key: "gemini",  hex: "#7c9dff" },
  { key: "grok",    hex: "#c084fc" },
  { key: "mungchi", hex: "#38bdf8" },
  { key: "muse",    hex: "#ff7ac8" }
];

function loadPlaywright() {
  const candidates = [
    "playwright",
    path.join(process.env.APPDATA || "", "npm", "node_modules", "playwright"),
    "C:/Users/YongMin/AppData/Roaming/npm/node_modules/playwright"
  ];
  for (const c of candidates) {
    try { return require(c); } catch (_) {}
  }
  throw new Error("Playwright not found in local or global npm modules.");
}

function startStaticServer(rootDir) {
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
    server.listen(0, "127.0.0.1", () => {
      resolve({ server, port: server.address().port });
    });
  });
}

function runPy(args, inputBuf) {
  const env = { ...process.env, PYTHONDONTWRITEBYTECODE: "1" };
  const r = spawnSync("python", ["-B", pyEncoder, ...args], {
    input: inputBuf,
    encoding: "utf8",
    env
  });
  if (r.status !== 0) {
    throw new Error(`encode_webp.py failed (${r.status}): ${r.stderr}`);
  }
  return JSON.parse(r.stdout.trim());
}

async function main() {
  fs.mkdirSync(origDir, { recursive: true });
  fs.mkdirSync(atlasDir, { recursive: true });

  const pw = loadPlaywright();
  const { server, port } = await startStaticServer(miniRoot);
  const browser = await pw.chromium.launch({
    channel: "chrome",
    headless: true,
    args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist"]
  });

  try {
    const page = await browser.newPage({ viewport: { width: 512, height: 768 } });
    const pageErrors = [];
    page.on("pageerror", (e) => pageErrors.push(String(e)));

    await page.goto(`http://127.0.0.1:${port}/tools/room3d/bake_avatars8.html`, { waitUntil: "load" });
    await page.waitForFunction(() => window.AVATAR8_BAKER_READY === true);

    const framesMap = {};
    POSES.forEach((pose, idx) => {
      const col = idx % 4;
      const row = Math.floor(idx / 4);
      framesMap[pose] = { x: col * 256, y: row * 384, w: 256, h: 384 };
    });

    const charactersManifest = {};
    const auditSummary = {
      totalOrigPngs: 0,
      totalOrigBorderViolations: 0,
      totalAtlasCellBorderViolations: 0,
      totalOrigBytes: 0,
      totalAtlasBytes: 0,
      characters: {}
    };

    for (const ch of CHARACTERS) {
      const posePaths = [];
      const origAudits = [];
      for (const pose of POSES) {
        const dataUrl = await page.evaluate(({ k, p }) => window.renderAvatarPose(k, p), { k: ch.key, p: pose });
        const base64 = dataUrl.replace(/^data:image\/png;base64,/, "");
        const buf = Buffer.from(base64, "base64");
        const outPng = path.join(origDir, `${ch.key}-${pose}.png`);
        const info = runPy(["save-orig", outPng], buf);
        posePaths.push(outPng);
        origAudits.push({ pose, ...info });
        auditSummary.totalOrigPngs += 1;
        auditSummary.totalOrigBorderViolations += info.borderViolations;
        auditSummary.totalOrigBytes += info.bytes;
      }

      const atlasOut = path.join(atlasDir, `${ch.key}.webp`);
      const atlasInfo = runPy(["pack-atlas", atlasOut, "90", ...posePaths]);
      auditSummary.totalAtlasCellBorderViolations += atlasInfo.decodedCellBorderViolations;
      auditSummary.totalAtlasBytes += atlasInfo.bytes;

      charactersManifest[ch.key] = {
        atlas: `atlas/${ch.key}.webp`,
        orig: "orig/",
        hex: ch.hex,
        bytes: atlasInfo.bytes
      };

      const footYs = origAudits.map((a) => a.footBottomY).filter((v) => typeof v === "number");
      auditSummary.characters[ch.key] = {
        atlasBytes: atlasInfo.bytes,
        atlasW: atlasInfo.width,
        atlasH: atlasInfo.height,
        decodedCellBorderViolations: atlasInfo.decodedCellBorderViolations,
        minPairwiseDiff: atlasInfo.minPairwiseDiff,
        minPairPoses: atlasInfo.minPairIndices ? [POSES[atlasInfo.minPairIndices[0]], POSES[atlasInfo.minPairIndices[1]]] : null,
        footBottomYMin: Math.min(...footYs),
        footBottomYMax: Math.max(...footYs),
        origBorderViolations: origAudits.reduce((s, a) => s + a.borderViolations, 0),
        origs: origAudits
      };
    }

    if (pageErrors.length) {
      throw new Error(`Bake page errors: ${JSON.stringify(pageErrors)}`);
    }

    const manifest = {
      version: "p3-s11-1",
      poses: POSES,
      frame: { w: 256, h: 384, cols: 4, rows: 2 },
      atlas: { w: 1024, h: 768 },
      frames: framesMap,
      characters: charactersManifest
    };

    const manifestPath = path.join(outRoot, "manifest.json");
    fs.writeFileSync(manifestPath, JSON.stringify(manifest, null, 2) + "\n", "utf8");

    console.log(JSON.stringify({
      ok: auditSummary.totalOrigBorderViolations === 0 && auditSummary.totalAtlasCellBorderViolations === 0,
      manifestPath,
      totalOrigPngs: auditSummary.totalOrigPngs,
      totalOrigBorderViolations: auditSummary.totalOrigBorderViolations,
      totalAtlasCellBorderViolations: auditSummary.totalAtlasCellBorderViolations,
      totalOrigBytes: auditSummary.totalOrigBytes,
      totalAtlasBytes: auditSummary.totalAtlasBytes,
      perCharacter: Object.fromEntries(
        Object.entries(auditSummary.characters).map(([k, v]) => [k, {
          atlasBytes: v.atlasBytes,
          atlasSize: `${v.atlasW}x${v.atlasH}`,
          origBorderViolations: v.origBorderViolations,
          decodedCellBorderViolations: v.decodedCellBorderViolations,
          footBottomYRange: [v.footBottomYMin, v.footBottomYMax],
          minPairwiseDiff: v.minPairwiseDiff,
          minPairPoses: v.minPairPoses
        }])
      )
    }, null, 2));

    if (auditSummary.totalOrigBorderViolations > 0 || auditSummary.totalAtlasCellBorderViolations > 0) {
      process.exitCode = 1;
    }
  } finally {
    await browser.close();
    server.close();
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
