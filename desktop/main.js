'use strict';
/**
 * AI 협업 사무실 — PC 설치형 셸 (Electron)
 *
 * 역할
 *  1) scripts/pc_office_server.py 를 자식 프로세스로 띄운다(파이썬은 PC 에 있는 것 사용, 번들 없음).
 *  2) 계속 쓰던 서버가 이미 떠 있으면 그것에 붙기만 한다(터널 파일이 살아 있으면 그 터널도 그대로 쓴다).
 *  3) 외부 터널을 함께 연다 — scripts/launch_office.py --tunnel-only 자식이 원클릭 런처와 **같은**
 *     코드로 ngrok 고정 도메인(.office_ngrok.json)·cloudflared·ssh 폴백을 처리하고
 *     `.office_bridge.tunnel` 을 남긴다(뭉치·피클 데스크가 읽는 파일).
 *  4) 창(대시보드) + 무대 창(stage, 별도 렌더러) + 트레이 상주.
 *  5) 종료 시 stdin EOF → 터널·서버 자식 트리 정리(taskkill /T /F, 10초 뒤 강제)로 좀비 방지.
 *
 * 실행: npm start   /   패키징: npm run dist (portable exe)
 */
const { app, BrowserWindow, Tray, Menu, dialog, shell, ipcMain, clipboard } = require('electron');
const { spawn, execFile } = require('child_process');
const http = require('http');
const https = require('https');
const net = require('net');
const path = require('path');
const fs = require('fs');
const tunnelHelper = require('./tunnel');

const SERVICE = 'mungchi-pc-office-bridge';
const PORTS = [8765, 8766, 8767, 8768];        // 8765 우선: 기존 터널·피클 데스크가 이 포트를 본다
const CLIENT_HEADER = { 'X-Office-Client': 'mungchi-office' };
const IDLE_STAGE_WINDOW = { width: 1280, height: 760 };

let tray = null;
let mainWindow = null;
let stageWindow = null;
let child = null;
let port = 0;
let quitting = false;
let serverLog = null;
let tunnelChild = null;
let tunnelUrl = '';
let tunnelState = 'off';        // off | starting | ok | failed | lost
let tunnelRetried = false;
let tunnelTimer = null;

if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on('second-instance', () => showMain());
}

/* ------------------------------------------------------------------ 유틸 */

function repoRoot() {
  if (!app.isPackaged) return path.resolve(__dirname, '..');
  const cfg = path.join(app.getPath('userData'), 'config.json');
  try {
    const saved = JSON.parse(fs.readFileSync(cfg, 'utf8'));
    if (saved && saved.repo && fs.existsSync(path.join(saved.repo, 'scripts', 'pc_office_server.py'))) {
      return saved.repo;
    }
  } catch (_) { /* 아래에서 고른다 */ }
  const picked = dialog.showOpenDialogSync({
    title: 'kdp-coloring-studio 폴더를 고르세요 (scripts/pc_office_server.py 가 있는 곳)',
    properties: ['openDirectory']
  });
  if (!picked || !picked[0]) return null;
  fs.mkdirSync(path.dirname(cfg), { recursive: true });
  fs.writeFileSync(cfg, JSON.stringify({ repo: picked[0] }, null, 2));
  return picked[0];
}

function httpJson(p, urlPath, timeout = 1500) {
  return new Promise((resolve) => {
    const req = http.get({ host: '127.0.0.1', port: p, path: urlPath, timeout,
      headers: { Accept: 'application/json', ...CLIENT_HEADER } }, (res) => {
      let raw = '';
      res.on('data', (chunk) => { raw += chunk; });
      res.on('end', () => {
        try { resolve(JSON.parse(raw)); } catch (_) { resolve(null); }
      });
    });
    req.on('error', () => resolve(null));
    req.on('timeout', () => { req.destroy(); resolve(null); });
  });
}

function portFree(p) {
  return new Promise((resolve) => {
    const srv = net.createServer()
      .once('error', () => resolve(false))
      .once('listening', () => srv.close(() => resolve(true)))
      .listen(p, '127.0.0.1');
  });
}

function token() {
  const repo = repoRoot();
  if (!repo) return '';
  try {
    return fs.readFileSync(path.join(repo, '.office_bridge.secret'), 'utf8').trim();
  } catch (_) {
    return '';
  }
}

/* ------------------------------------------------------------- 서버 기동 */

function pythonCandidates() {
  const list = [];
  if (process.env.OFFICE_PYTHON) list.push({ cmd: process.env.OFFICE_PYTHON, args: [] });
  list.push({ cmd: 'py', args: ['-3'] });
  list.push({ cmd: 'python', args: [] });
  return list;
}

function spawnServer(repo, p) {
  const script = path.join(repo, 'scripts', 'pc_office_server.py');
  const logPath = path.join(app.getPath('userData'), 'server.log');
  fs.mkdirSync(path.dirname(logPath), { recursive: true });
  serverLog = fs.createWriteStream(logPath, { flags: 'a' });
  serverLog.write(`\n=== ${new Date().toISOString()} start :${p} ===\n`);

  const attempt = pythonCandidates();
  return new Promise((resolve) => {
    const tryNext = (index) => {
      if (index >= attempt.length) return resolve(false);
      const { cmd, args } = attempt[index];
      let proc;
      try {
        proc = spawn(cmd, [...args, '-X', 'utf8', script, '--host', '127.0.0.1',
          '--port', String(p), '--exit-on-stdin-close'],
          { cwd: repo, windowsHide: true, stdio: ['pipe', 'pipe', 'pipe'] });
      } catch (_) {
        return tryNext(index + 1);
      }
      let failed = false;
      proc.once('error', () => { failed = true; tryNext(index + 1); });
      proc.stdout.pipe(serverLog, { end: false });
      proc.stderr.pipe(serverLog, { end: false });
      proc.once('exit', (code) => {
        serverLog.write(`=== exit ${code} ===\n`);
        if (child === proc) child = null;
        if (!quitting && mainWindow) tray && tray.setToolTip('AI 협업 사무실 — 서버 내려감');
      });
      if (failed) return;
      child = proc;
      resolve(true);
    };
    tryNext(0);
  });
}

async function startServer() {
  const repo = repoRoot();
  if (!repo) throw new Error('레포 폴더가 필요합니다.');
  for (const p of PORTS) {
    const health = await httpJson(p, '/health', 900);
    if (health && health.service === SERVICE) { port = p; return 'attached'; }
    if (!(await portFree(p))) continue;
    const started = await spawnServer(repo, p);
    if (!started) continue;
    for (let i = 0; i < 80; i += 1) {            // 최대 20초
      if (!child) break;
      const info = await httpJson(p, '/health', 900);
      if (info && info.service === SERVICE) { port = p; return 'spawned'; }
      await new Promise((r) => setTimeout(r, 250));
    }
    await stopServer();
  }
  throw new Error(`서버를 띄우지 못했습니다. 로그: ${path.join(app.getPath('userData'), 'server.log')}`);
}

function stopServer() {
  return new Promise((resolve) => {
    if (!child) return resolve();               // 붙기만 한 서버는 우리가 죽이지 않는다
    const proc = child;
    const timer = setTimeout(() => {
      execFile('taskkill', ['/PID', String(proc.pid), '/T', '/F'], () => resolve());
    }, 10000);
    proc.once('exit', () => { clearTimeout(timer); resolve(); });
    try { proc.stdin.end(); } catch (_) { clearTimeout(timer); resolve(); }
  });
}

/* -------------------------------------------------------------- 외부 터널 */

// 앱을 켜면 브리지 서버만이 아니라 외부 터널도 함께 떠야 한다(안 그러면 밖에서 붙을 때 ERR_NGROK_3200).
// 터널 로직은 새로 쓰지 않고 start_office.bat 과 같은 scripts/launch_office.py 를 `--tunnel-only` 로
// 띄워 재사용한다: .office_ngrok.json(고정 도메인·authtoken) → cloudflared → ssh 폴백까지 동일하다.
// 이 앱은 트레이에서만 살아 있으므로 부모 stdin 이 곧 생사 신호다 — stdin 이 닫히면 런처가 터널과
// `.office_bridge.tunnel` 을 스스로 정리한다(여기에 더해 종료 시 taskkill /T 로 한 번 더 조인다).

const TUNNEL_START_RETRY_MS = 20000;
const TUNNEL_PROBE_TIMEOUT_MS = 5000;

function tunnelLogPath() {
  return path.join(app.getPath('userData'), 'tunnel.log');
}

function appendTunnelLog(line) {
  try {
    fs.mkdirSync(path.dirname(tunnelLogPath()), { recursive: true });
    fs.appendFileSync(tunnelLogPath(), `${new Date().toISOString()} ${line}\n`, 'utf8');
  } catch (_) { /* 로그를 못 써도 터널 동작은 계속 */ }
}

function readTunnelFile(repo) {
  try {
    return tunnelHelper.tunnelUrlFromFile(fs.readFileSync(path.join(repo, '.office_bridge.tunnel'), 'utf8'));
  } catch (_) {
    return '';
  }
}

function probePublicUrl(url, timeout = TUNNEL_PROBE_TIMEOUT_MS) {
  // 무료 ngrok 은 브라우저에 안내 HTML 을 먼저 준다 — 서버 CORS 허용 헤더와 같은 헤더로 건너뛴다.
  return new Promise((resolve) => {
    if (!/^https:\/\//.test(String(url || ''))) return resolve(false);
    let target;
    try { target = new URL('/health', url); } catch (_) { return resolve(false); }
    const req = https.get({
      hostname: target.hostname,
      port: target.port || 443,
      path: target.pathname,
      timeout,
      headers: { Accept: 'application/json', 'ngrok-skip-browser-warning': '1' }
    }, (res) => {
      let raw = '';
      res.on('data', (chunk) => { raw += chunk; });
      res.on('end', () => {
        try { resolve(JSON.parse(raw).service === SERVICE); } catch (_) { resolve(false); }
      });
    });
    req.on('error', () => resolve(false));
    req.on('timeout', () => { req.destroy(); resolve(false); });
  });
}

function setTunnelState(state, url = '') {
  tunnelState = state;
  tunnelUrl = state === 'ok' ? url : '';
  refreshTray();
}

function failTunnel(reason, state = 'failed') {
  appendTunnelLog(`터널 ${state === 'lost' ? '끊김' : '실패'}: ${reason}`);
  setTunnelState(state);
  if (tunnelRetried || quitting) return;
  // 일시적 네트워크·ngrok 점유일 수 있으니 한 번만 스스로 다시 시도한다.
  tunnelRetried = true;
  if (tunnelTimer) clearTimeout(tunnelTimer);
  tunnelTimer = setTimeout(() => {
    tunnelTimer = null;
    if (!quitting && (tunnelState === 'failed' || tunnelState === 'lost')) startTunnel();
  }, TUNNEL_START_RETRY_MS);
}

function tunnelChildAlive() {
  return Boolean(tunnelChild) && tunnelChild.exitCode === null && tunnelChild.signalCode === null;
}

function spawnTunnel(repo) {
  if (quitting || tunnelChildAlive()) return;
  tunnelChild = null;
  const script = path.join(repo, 'scripts', 'launch_office.py');
  if (!fs.existsSync(script)) {
    failTunnel('launch_office.py 를 찾지 못했습니다');
    return;
  }
  setTunnelState('starting');
  appendTunnelLog(`터널 여는 중 — 127.0.0.1:${port}`);

  let carry = '';
  const attempts = pythonCandidates();
  const tryNext = (index) => {
    if (quitting) return;
    if (index >= attempts.length) { failTunnel('파이썬을 실행하지 못했습니다'); return; }
    const { cmd, args } = attempts[index];
    let proc;
    try {
      proc = spawn(cmd, [...args, '-X', 'utf8', script, String(port), '--tunnel-only'],
        { cwd: repo, windowsHide: true, stdio: ['pipe', 'pipe', 'pipe'] });
    } catch (_) {
      return tryNext(index + 1);
    }
    const onData = (chunk) => {
      try { fs.appendFileSync(tunnelLogPath(), chunk); } catch (_) { /* 로그 실패는 무시 */ }
      const parsed = tunnelHelper.parseTunnelOutput(chunk.toString('utf8'), carry);
      carry = parsed.carry;
      for (const event of parsed.events) {
        if (event.type === 'ok') {
          appendTunnelLog(`터널 OK ${event.url} (${event.method || '?'})`);
          setTunnelState('ok', event.url);
        } else {
          failTunnel(event.reason || 'unknown');
        }
      }
    };
    proc.once('error', () => {
      if (tunnelChild === proc) tunnelChild = null;
      tryNext(index + 1);
    });
    proc.stdout.on('data', onData);
    proc.stderr.on('data', onData);
    proc.once('exit', (code) => {
      if (tunnelChild === proc) tunnelChild = null;
      if (quitting) return;
      if (tunnelState === 'starting') failTunnel(`런처 종료 (code ${code})`);
      else if (tunnelState === 'ok') failTunnel(`터널 프로세스가 끝났습니다 (code ${code})`, 'lost');
    });
    tunnelChild = proc;
  };
  tryNext(0);
}

async function startTunnel() {
  if (!port || quitting) return;
  if (process.env.OFFICE_NO_TUNNEL === '1') { setTunnelState('off'); return; }
  if (tunnelChildAlive()) return;                 // 우리가 띄운 터널이 이미 살아 있다
  const repo = repoRoot();
  if (!repo) return;
  // start_office.bat 이 띄워 둔 서버에 붙었을 때: 그 터널이 살아 있으면 고정 도메인을 두 번 열지 않는다.
  const live = readTunnelFile(repo);
  const liveUrl = live && (await probePublicUrl(live)) ? live : '';
  if (tunnelHelper.shouldOpenTunnel({ liveUrl })) {
    spawnTunnel(repo);
    return;
  }
  appendTunnelLog(`이미 살아 있는 터널을 그대로 씁니다: ${liveUrl}`);
  setTunnelState('ok', liveUrl);
}

function stopTunnel() {
  return new Promise((resolve) => {
    if (tunnelTimer) { clearTimeout(tunnelTimer); tunnelTimer = null; }
    const proc = tunnelChild;
    tunnelChild = null;
    tunnelState = 'off';
    tunnelUrl = '';
    if (!proc || proc.exitCode !== null || proc.signalCode !== null) return resolve();
    const killTree = () => {
      if (process.platform === 'win32') {
        execFile('taskkill', ['/PID', String(proc.pid), '/T', '/F'], () => resolve());
        return;
      }
      try { proc.kill(); } catch (_) { /* 이미 죽었으면 그만 */ }
      resolve();
    };
    const timer = setTimeout(killTree, 8000);
    proc.once('exit', () => { clearTimeout(timer); resolve(); });
    try { proc.stdin.end(); } catch (_) { clearTimeout(timer); resolve(); }
  });
}

async function restartTunnel() {
  tunnelRetried = false;
  await stopTunnel();
  refreshTray();
  await startTunnel();
}

/* ------------------------------------------------------------------ 창 */

function showMain() {
  if (!mainWindow) return;
  mainWindow.show();
  mainWindow.focus();
}

function createMainWindow({ behindStage = false } = {}) {
  mainWindow = new BrowserWindow({
    width: 1440, height: 900, minWidth: 900, minHeight: 620, show: false,
    title: 'AI 협업 사무실',
    backgroundColor: '#05070c',
    webPreferences: { nodeIntegration: false, contextIsolation: true, sandbox: true }
  });
  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    shell.openExternal(url);
    return { action: 'deny' };
  });
  mainWindow.on('close', (event) => {
    if (quitting) return;
    event.preventDefault();
    mainWindow.hide();                        // X 는 트레이로 (서버는 계속 돈다)
  });
  // 시작할 때는 무대 창이 앞에 서야 하므로, 대시보드는 포커스를 훔치지 않고 뒤에 깐다.
  mainWindow.once('ready-to-show', () => {
    if (!behindStage) { mainWindow.show(); return; }
    mainWindow.showInactive();                       // 뒤에 깔고
    if (stageWindow && !stageWindow.isDestroyed()) {  // 무대를 다시 앞으로 올린다
      stageWindow.show();
      stageWindow.focus();
    }
  });
  mainWindow.loadURL(`http://127.0.0.1:${port}/`);
}

function createStageWindow({ focus = true } = {}) {
  if (stageWindow && !stageWindow.isDestroyed()) {
    if (focus) { stageWindow.show(); stageWindow.focus(); }
    return stageWindow;
  }
  stageWindow = new BrowserWindow({
    ...IDLE_STAGE_WINDOW,
    title: '무대 — AI 협업 사무실',
    backgroundColor: '#05070c',
    show: false,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      nodeIntegration: false, contextIsolation: true, sandbox: true,
      backgroundThrottling: true
    }
  });
  // BrowserWindow 에는 setWindowOpenHandler 가 없다 — webContents 를 거쳐야 한다.
  stageWindow.webContents.setWindowOpenHandler(() => ({ action: 'deny' }));
  stageWindow.once('ready-to-show', () => {
    stageWindow.show();
    if (focus) stageWindow.focus();
  });
  stageWindow.webContents.once('did-finish-load', () => sendCast());
  stageWindow.on('closed', () => { stageWindow = null; });
  stageWindow.loadFile(path.join(__dirname, 'stage', 'index.html'), {
    query: { port: String(port) }
  });
  return stageWindow;
}

function sendCast() {
  if (!stageWindow || stageWindow.isDestroyed()) return;
  try {
    const cast = JSON.parse(fs.readFileSync(path.join(__dirname, 'stage', 'cast.json'), 'utf8'));
    stageWindow.webContents.send('stage:cast', cast);
  } catch (_) { /* 대본이 없으면 무대는 기본값으로 돈다 */ }
}

/* ---------------------------------------------------------------- 트레이 */

function trayTooltip() {
  const base = `AI 협업 사무실 :${port}`;
  if (tunnelState === 'ok') return `${base} · 터널 OK`;
  if (tunnelState === 'starting') return `${base} · 터널 여는 중`;
  if (tunnelState === 'failed' || tunnelState === 'lost') return `${base} · 터널 없음`;
  return base;
}

function buildTrayMenu() {
  const exe = process.env.PORTABLE_EXECUTABLE_FILE || process.execPath;
  return [
    { label: '사무실 열기', click: showMain },
    { label: '무대 열기', click: () => { createStageWindow(); sendCast(); } },
    { label: '브라우저로 열기', click: () => shell.openExternal(`http://127.0.0.1:${port}/`) },
    { type: 'separator' },
    {
      // 고정 도메인이라 값이 바뀌지 않는다 — 한 번 복사해 두면 계속 쓴다.
      label: tunnelHelper.tunnelStatusLabel(tunnelState, tunnelUrl),
      enabled: tunnelState === 'ok' && Boolean(tunnelUrl),
      click: () => { if (tunnelUrl) clipboard.writeText(tunnelUrl); }
    },
    { label: '터널 다시 시작', click: () => { restartTunnel(); } },
    { type: 'separator' },
    {
      label: '서버 다시 시작',
      click: async () => {
        await Promise.all([stopTunnel(), stopServer()]);
        refreshTray();
        try {
          await startServer();
          if (mainWindow) mainWindow.loadURL(`http://127.0.0.1:${port}/`);
          refreshTray();
          startTunnel();
        } catch (err) {
          dialog.showErrorBox('AI 협업 사무실', err.message);
        }
      }
    },
    { label: '로그 폴더 열기', click: () => shell.openPath(app.getPath('userData')) },
    {
      label: 'Windows 시작 시 실행',
      type: 'checkbox',
      checked: app.getLoginItemSettings({ path: exe }).openAtLogin,
      click: (item) => app.setLoginItemSettings({ openAtLogin: item.checked, path: exe })
    },
    { type: 'separator' },
    { label: '종료', click: () => app.quit() }
  ];
}

function refreshTray() {
  if (!tray) return;
  tray.setToolTip(trayTooltip());
  tray.setContextMenu(Menu.buildFromTemplate(buildTrayMenu()));
}

function createTray() {
  const iconPath = path.join(__dirname, 'assets', 'icon.png');
  tray = new Tray(iconPath);
  tray.on('click', showMain);
  refreshTray();
}

/* ------------------------------------------------------------------ IPC */

ipcMain.handle('stage:snapshot', async () => {
  if (!port) return null;
  const headers = { ...CLIENT_HEADER };
  const secret = token();
  if (secret) headers.Authorization = `Bearer ${secret}`;
  return new Promise((resolve) => {
    const req = http.get({ host: '127.0.0.1', port, path: '/api/live', timeout: 2500, headers },
      (res) => {
        let raw = '';
        res.on('data', (chunk) => { raw += chunk; });
        res.on('end', () => {
          try { resolve(JSON.parse(raw)); } catch (_) { resolve(null); }
        });
      });
    req.on('error', () => resolve(null));
    req.on('timeout', () => { req.destroy(); resolve(null); });
  });
});

/* ------------------------------------------------------------- 생애주기 */

app.whenReady().then(async () => {
  try {
    await startServer();
  } catch (err) {
    dialog.showErrorBox('AI 협업 사무실', err.message);
    app.quit();
    return;
  }
  // 앱을 켜면 대시보드(웹 화면)만이 아니라 무대가 함께 열리고, 무대가 앞에 선다.
  createMainWindow({ behindStage: true });
  createStageWindow();
  createTray();
  // 외부 터널(ngrok 고정 도메인)도 자동으로 연다 — 창은 먼저 뜨고, 터널 상태는 트레이에 표시된다.
  startTunnel().catch((err) => appendTunnelLog(`터널 시작 예외: ${err && err.message}`));

  const menu = Menu.getApplicationMenu();
  if (!menu) {
    Menu.setApplicationMenu(Menu.buildFromTemplate([
      { label: '사무실', submenu: [
        { label: '무대 열기', accelerator: 'CmdOrCtrl+Shift+S', click: () => { createStageWindow(); sendCast(); } },
        { label: '새로 고침', accelerator: 'CmdOrCtrl+R', click: () => mainWindow && mainWindow.webContents.reload() },
        { type: 'separator' },
        { role: 'quit', label: '종료' }
      ] },
      { label: '보기', submenu: [{ role: 'toggleDevTools', label: '개발자 도구' }, { role: 'togglefullscreen' }] }
    ]));
  }
});

app.on('window-all-closed', () => {
  // 창을 다 닫아도 트레이에 남는다(서버가 회의를 돌리는 중일 수 있다). 종료는 트레이 메뉴.
});

app.on('before-quit', (event) => {
  if (quitting) return;
  event.preventDefault();
  quitting = true;
  // 터널(ngrok)과 서버를 함께 정리한다 — 한쪽만 남으면 다음 실행이 고정 도메인·포트에서 막힌다.
  Promise.all([stopTunnel(), stopServer()]).then(() => app.quit());
});

for (const sig of ['SIGINT', 'SIGTERM', 'SIGBREAK']) {
  try { process.on(sig, () => app.quit()); } catch (_) { /* 플랫폼에 따라 없음 */ }
}
