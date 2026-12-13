/* 검객 무대 실렌더 캡처: 목업 서버 + Playwright(1440×860). 사용: node scripts/stage_ken_shots.cjs [out] [막,막]
   shortcut: 헤드리스 GPU 가 느려 FPS 가드가 lite 로 내리면 캡처 직전 normal 로 되돌린다(블룸 확인용). */
const { spawn } = require('child_process');
const path = require('path');
const { chromium } = require(path.join(process.env.APPDATA, 'npm/node_modules/playwright'));
const REPO = path.resolve(__dirname, '..');
const out = path.resolve(process.argv[2] || path.join(REPO, 'docs/05-reviews/stage-ken'));
const acts = (process.argv[3] || 'idle,exec,council').split(',');
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
(async () => {
  require('fs').mkdirSync(out, { recursive: true });
  const browser = await chromium.launch({ args: ['--use-angle=d3d11', '--ignore-gpu-blocklist', '--enable-gpu', '--force-device-scale-factor=1'] });
  const report = {};
  for (const [i, act] of acts.entries()) {
    const port = 8791 + i;
    const mock = spawn('python', [path.join(__dirname, 'stage_mock_server.py'), '--root', REPO, '--scenario', act, '--port', String(port)], { stdio: 'ignore' });
    for (let n = 0; n < 60; n++) {                              // 목업 서버가 뜰 때까지
      try { await fetch(`http://127.0.0.1:${port}/api/live`); break; } catch (_) { await sleep(200); }
    }
    const page = await browser.newPage({ viewport: { width: 1440, height: 860 } });
    const errors = [];
    page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
    page.on('pageerror', (e) => errors.push(String(e)));
    await page.goto(`http://127.0.0.1:${port}/desktop/stage/index.html?port=${port}&theme=ken`, { waitUntil: 'load' });
    await sleep(4500);
    const liteBefore = await page.evaluate(() => window.StageKen._state.lite);
    await page.evaluate((lite) => window.StageKen.setPerfMode(lite ? 'lite' : 'normal'), !!process.env.KEN_LITE);
    await sleep(2500);
    report[act] = await page.evaluate(() => {
      const s = window.StageKen._state, f = s.focus && s.avatars.get(s.focus);
      return {
        act: s.act, focus: s.focus, bloom: s.bloom && +s.bloom.strength.toFixed(2), composer: !!s.composer,
        spot: +s.spot.intensity.toFixed(2), pool: +s.pool.material.opacity.toFixed(2),
        camPos: s.camera.position.toArray().map((v) => +v.toFixed(2)),
        camToFocus: f ? +s.camera.position.distanceTo(f.group.position).toFixed(2) : null,
        scales: [...s.avatars.values()].map((a) => +a.group.scale.x.toFixed(2)),
        feetY: [...s.avatars.values()].map((a) => +a.group.position.y.toFixed(2)),
        exposure: s.renderer.toneMappingExposure, fog: s.scene.fog.density,
        under: document.elementsFromPoint(720, 650).map((e) => (e.id ? '#' + e.id : '.' + e.className)).slice(0, 7)
      };
    });
    report[act].liteBeforeCapture = liteBefore;
    report[act].errors = errors;
    await page.screenshot({ path: path.join(out, `ken_${act}.png`) });
    await page.close();
    mock.kill();
  }
  await browser.close();
  console.log(JSON.stringify(report, null, 1));
})().catch((e) => { console.error(e); process.exit(1); });
