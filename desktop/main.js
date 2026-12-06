'use strict';
/**
 * AI 협업 사무실 — PC 설치형 셸 (Electron)
 *
 * 역할
 *  1) scripts/pc_office_server.py 를 자식 프로세스로 띄운다(파이썬은 PC 에 있는 것 사용, 번들 없음).
 *  2) 계속 쓰던 서버가 이미 떠 있으면 그것에 붙기만 한다(launch_office.py 터널을 건드리지 않는다).
 *  3) 창(대시보드) + 무대 창(stage, 별도 렌더러) + 트레이 상주.
 *  4) 종료 시 stdin EOF → 10초 뒤 taskkill /T /F 로 자식 트리 정리(좀비 방지).
 *
 * 실행: npm start   /   패키징: npm run dist (portable exe)
 */
const { app, BrowserWindow, Tray, Menu, dialog, shell, ipcMain } = require('electron');
const { spawn, execFile } = require('child_process');
const http = require('http');
const net = require('net');
const path = require('path');
const fs = require('fs');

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

function createTray() {
  const iconPath = path.join(__dirname, 'assets', 'icon.png');
  const exe = process.env.PORTABLE_EXECUTABLE_FILE || process.execPath;
  tray = new Tray(iconPath);
  tray.setToolTip(`AI 협업 사무실 :${port}`);
  tray.on('click', showMain);
  tray.setContextMenu(Menu.buildFromTemplate([
    { label: '사무실 열기', click: showMain },
    { label: '무대 열기', click: () => { createStageWindow(); sendCast(); } },
    { label: '브라우저로 열기', click: () => shell.openExternal(`http://127.0.0.1:${port}/`) },
    { type: 'separator' },
    {
      label: '서버 다시 시작',
      click: async () => {
        await stopServer();
        try {
          await startServer();
          if (mainWindow) mainWindow.loadURL(`http://127.0.0.1:${port}/`);
          tray.setToolTip(`AI 협업 사무실 :${port}`);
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
  ]));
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
  stopServer().then(() => app.quit());
});

for (const sig of ['SIGINT', 'SIGTERM', 'SIGBREAK']) {
  try { process.on(sig, () => app.quit()); } catch (_) { /* 플랫폼에 따라 없음 */ }
}
