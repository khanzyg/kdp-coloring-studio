#!/usr/bin/env node
/**
 * Reproducible offline asset baker for Room25D (P2-S6).
 * Renders 4 static room WebP layers (1344x1002 RGBA) + 6 avatar WebPs (256x384 RGBA)
 * using local Three.js (ai-office-mini/vendor/three.min.js) in headless Chrome,
 * converts via Python Pillow, and writes ai-office-mini/assets/room25d/manifest.json.
 * Zero external CDN or network access.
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
const outDir = path.join(miniRoot, "assets", "room25d");
const pyEncoder = path.join(__dirname, "encode_webp.py");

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

function encodeWebpFromDataUrl(dataUrl, outPath, w, h, quality) {
  const base64 = dataUrl.replace(/^data:image\/png;base64,/, "");
  const buf = Buffer.from(base64, "base64");
  const args = [pyEncoder, outPath, String(w || 0), String(h || 0), String(quality || 88)];
  const r = spawnSync("python", args, { input: buf, encoding: "utf8" });
  if (r.status !== 0) {
    throw new Error(`encode_webp.py failed (${r.status}): ${r.stderr}`);
  }
  return JSON.parse(r.stdout.trim());
}

const LAYER_SPECS = [
  { id: "backdrop", file: "layer-backdrop.webp", domLayer: 1, zIndex: -1000, role: "① 창밖 야경 + 헤링본 우드 바닥 타일" },
  { id: "shell",    file: "layer-shell.webp",    domLayer: 2, zIndex: -900,  role: "② 짙은 슬레이트 벽·3.2m 창틀·러그·화이트보드·벽시계" },
  { id: "far",      file: "layer-far.webp",      domLayer: 3, zIndex: -500,  role: "③ 뒤 가구(책상4·모니터4·의자4·수납장·커피바·중앙테이블·화분)" },
  { id: "near",     file: "layer-near.webp",     domLayer: 6, zIndex: 420,   role: "⑥ 앞 가구(코퍼 펜던트2·전경 몬스테라·전경 사이드스탠드)" }
];

const SEATS = [
  { key: "codex",   name: "코덱스",   hex: "#2dd4a7", x: -2.2, y: 0, z: -1.4, file: "av-codex.webp",   role: "코드·제작" },
  { key: "claude",  name: "클로드",   hex: "#fb923c", x:  2.2, y: 0, z: -1.4, file: "av-claude.webp",  role: "문서·기획" },
  { key: "gemini",  name: "제미나이", hex: "#7c9dff", x: -2.2, y: 0, z:  1.4, file: "av-gemini.webp",  role: "이미지·영상" },
  { key: "grok",    name: "그록",     hex: "#c084fc", x:  2.2, y: 0, z:  1.4, file: "av-grok.webp",    role: "리서치·팩폭" },
  { key: "muse",    name: "말랑이",   hex: "#ff7ac8", x:  0.0, y: 0, z:  2.6, file: "av-muse.webp",    role: "게스트·연출" },
  { key: "mungchi", name: "뭉치",     hex: "#38bdf8", x:  0.0, y: 0, z: -2.6, file: "av-mungchi.webp", role: "총괄 MC" }
];

async function main() {
  fs.mkdirSync(outDir, { recursive: true });
  const pw = loadPlaywright();
  const { server, port } = await startStaticServer(miniRoot);
  const browser = await pw.chromium.launch({
    channel: "chrome",
    headless: true,
    args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist"]
  });

  try {
    // 1. Bake 4 static room layers (1344x1002 RGBA WebP)
    const roomPage = await browser.newPage({ viewport: { width: 1344, height: 1002 } });
    const roomErrors = [];
    roomPage.on("pageerror", (e) => roomErrors.push(String(e)));
    await roomPage.goto(`http://127.0.0.1:${port}/tools/room25d/bake_room.html`, { waitUntil: "load" });
    await roomPage.waitForFunction(() => window.ROOM_BAKER_READY === true);

    const projCheck = await roomPage.evaluate(() => window.verifyProjection());
    const staticLayers = [];
    let totalStaticDecodeBytes = 0;
    let totalStaticDiskBytes = 0;

    for (const spec of LAYER_SPECS) {
      const dataUrl = await roomPage.evaluate((id) => window.renderLayer(id), spec.id);
      const outPath = path.join(outDir, spec.file);
      const info = encodeWebpFromDataUrl(dataUrl, outPath, 1344, 1002, 88);
      const decodeBytes = info.width * info.height * 4;
      totalStaticDecodeBytes += decodeBytes;
      totalStaticDiskBytes += info.bytes;
      staticLayers.push({
        id: spec.id,
        file: spec.file,
        domLayer: spec.domLayer,
        zIndex: spec.zIndex,
        role: spec.role,
        width: info.width,
        height: info.height,
        bytes: info.bytes,
        decodeBytes,
        hasAlpha: info.hasAlpha
      });
    }
    await roomPage.close();

    // 2. Bake 6 transparent capybara avatars (512x768 -> 256x384 RGBA WebP)
    const avPage = await browser.newPage({ viewport: { width: 512, height: 768 } });
    const avErrors = [];
    avPage.on("pageerror", (e) => avErrors.push(String(e)));
    await avPage.goto(`http://127.0.0.1:${port}/tools/room25d/bake_avatars.html`, { waitUntil: "load" });
    await avPage.waitForFunction(() => window.AVATAR_BAKER_READY === true);

    const avatars = [];
    let totalAvatarDiskBytes = 0;
    for (const seat of SEATS) {
      const dataUrl = await avPage.evaluate((k) => window.renderAvatar(k), seat.key);
      const outPath = path.join(outDir, seat.file);
      const info = encodeWebpFromDataUrl(dataUrl, outPath, 256, 384, 90);
      totalAvatarDiskBytes += info.bytes;
      avatars.push({
        key: seat.key,
        name: seat.name,
        hex: seat.hex,
        role: seat.role,
        file: seat.file,
        width: info.width,
        height: info.height,
        bytes: info.bytes,
        hasAlpha: info.hasAlpha,
        seat: { x: seat.x, y: seat.y, z: seat.z },
        zIndex: Math.round((seat.x + seat.z) * 100),
        heightM: 1.6,
        pivot: { x: 0.5, y: 1.0 }
      });
    }
    await avPage.close();

    if (roomErrors.length || avErrors.length) {
      throw new Error(`Bake page errors: room=${JSON.stringify(roomErrors)} av=${JSON.stringify(avErrors)}`);
    }

    const manifest = {
      version: "p2-s6-1",
      concept: "Warm Midnight Atelier",
      generatedBy: "ai-office-mini/tools/room25d/bake.mjs",
      room: {
        widthM: 8,
        depthM: 6,
        heightM: 2.8,
        bounds: { x: [-4, 4], z: [-3, 3], y: [0, 2.8] },
        camera: {
          type: "OrthographicCamera",
          azimuthDeg: 45,
          specElevationDeg: 35.264,
          iso2to1ElevationDeg: 30,
          note: "2:1 isometric projection u=cx+32*(x-z), v=cy+16*(x+z)-39.2*y"
        }
      },
      canvas: {
        ptWidth: 448,
        ptHeight: 334,
        scale: 3,
        pxWidth: 1344,
        pxHeight: 1002,
        originPt: { cx: 224, cy: 221.76 },
        originPx: { cx: 672, cy: 665 },
        projection: { kU: 32, kV: 16, kY: 39.2 }
      },
      domLayers: [
        { layer: 1, name: "창밖 야경 + 바닥 타일", source: "layer-backdrop.webp", zIndex: -1000 },
        { layer: 2, name: "벽·바닥·창틀", source: "layer-shell.webp", zIndex: -900 },
        { layer: 3, name: "뒤 가구", source: "layer-far.webp", zIndex: -500 },
        { layer: 4, name: "접지 그림자", source: "DOM CSS decals (.r25d-shadow)", zIndex: -450 },
        { layer: 5, name: "아바타", source: "DOM + av-*.webp (256x384 RGBA)", zIndex: "round((x+z)*100)" },
        { layer: 6, name: "앞 가구", source: "layer-near.webp", zIndex: 420 },
        { layer: 7, name: "HUD·말풍선", source: "DOM HUD chips & bubbles (.r25d-layer-hud)", zIndex: 1200 }
      ],
      budget: {
        staticLayerCount: staticLayers.length,
        staticLayerLimit: 4,
        staticDecodeBytes: totalStaticDecodeBytes,
        staticDecodeMB: +(totalStaticDecodeBytes / (1024 * 1024)).toFixed(2),
        staticDiskBytes: totalStaticDiskBytes,
        avatarDiskBytes: totalAvatarDiskBytes,
        totalDiskBytes: totalStaticDiskBytes + totalAvatarDiskBytes
      },
      projectionCheck: projCheck,
      staticLayers,
      avatars
    };

    const manifestPath = path.join(outDir, "manifest.json");
    fs.writeFileSync(manifestPath, JSON.stringify(manifest, null, 2) + "\n", "utf8");
    console.log(JSON.stringify({
      ok: true,
      staticLayerCount: staticLayers.length,
      staticDecodeMB: manifest.budget.staticDecodeMB,
      totalDiskBytes: manifest.budget.totalDiskBytes,
      maxProjErrPt: Math.max(...projCheck.map((p) => p.errPt)),
      manifestPath
    }, null, 2));
  } finally {
    await browser.close();
    server.close();
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
