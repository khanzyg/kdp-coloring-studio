/**
 * 피클 데스크 단톡방 — Google Apps Script 릴레이  (v1.1.0)
 * ------------------------------------------------------------------
 * 하는 일
 *  1) 앱이 보낸 메시지를 시트 'Tasks' 탭에 pending 으로 쌓는다 (뭉치가 5분마다 확인)
 *  2) 뭉치가 적어 둔 답장(status=done)을 앱에 돌려준다
 *  3) PC Office Bridge(코덱스·클로드·제미나이·그록)를 대신 호출한다
 *     → 브리지 토큰이 브라우저에 남지 않고, CORS·ngrok 경고도 여기서 해결된다
 *  4) 'MobileFeed' 탭 — 모바일 뭉치 방 (뭉치가 폰에서 남긴 말·명령어)
 *  5) 'Notes' 탭   — 폰·PC 공용 메모장
 *
 * 설치 (3분)
 *  ① 시트 열기 → 확장 프로그램 → Apps Script
 *  ② 이 파일(Code.gs) 내용을 전부 붙여넣기
 *  ③ 배포 → 새 배포 → 유형 '웹 앱'
 *     · 실행 계정: 나
 *     · 액세스: 모든 사용자
 *  ④ 나온 웹 앱 URL(.../exec)을 피클 데스크 ⚙ 설정에 붙여넣기
 *
 * 이미 배포한 적이 있으면: 배포 → 배포 관리 → 연필(수정) → 버전 '새 버전' → 배포.
 * (기존 URL 그대로 쓸 수 있습니다. 저장만 하면 반영되지 않습니다.)
 *
 * 선택: 브리지 토큰을 스크립트 속성에 보관하려면
 *  프로젝트 설정 → 스크립트 속성에 BRIDGE_URL, BRIDGE_TOKEN 추가.
 * ------------------------------------------------------------------
 */

const KEY = 'pickle-desk-0903';                 // 앱 설정의 '릴레이 키'와 같아야 합니다
const SHEET_NAME = 'Tasks';
const HEADERS = ['id', 'created_at', 'room_id', 'room_name', 'sender', 'text', 'status', 'reply', 'replied_at'];
const FEED_SHEET = 'MobileFeed';
const FEED_HEADERS = ['id', 'created_at', 'sender', 'text', 'tag'];
const NOTES_SHEET = 'Notes';
const NOTES_HEADERS = ['id', 'updated_at', 'title', 'content', 'pinned'];
const TZ = 'Asia/Seoul';

const PROP_BRIDGE_URL = 'BRIDGE_URL';
const PROP_BRIDGE_TOKEN = 'BRIDGE_TOKEN';
const DEFAULT_BRIDGE_URL = '';                   // 예: https://judo-schilling-carport.ngrok-free.dev
const DEFAULT_BRIDGE_TOKEN = '';                 // 비워 두고 스크립트 속성 사용을 권장

/* ------------------------------------------------------------------ 진입점 */
function doGet(e) {
  const p = (e && e.parameter) || {};
  return handle(p, 'GET');
}

function doPost(e) {
  let body = {};
  try {
    body = JSON.parse((e && e.postData && e.postData.contents) || '{}');
  } catch (err) {
    return json({ ok: false, error: 'bad_json', detail: '본문이 JSON이 아닙니다.' });
  }
  return handle(body, 'POST');
}

function handle(p, method) {
  try {
    if (view(p) !== KEY) {
      return json({ ok: false, error: 'bad_key', detail: '릴레이 키가 맞지 않습니다. 설정의 KEY를 확인하세요.' });
    }
    const action = String(p.action || 'ping');
    switch (action) {
      case 'ping': return ping();
      case 'task': return addTask(p);
      case 'replies': return readReplies(p);
      case 'ai': return runAI(p);
      case 'job': return jobStatus(p);
      case 'bridge': return bridgeHealth();
      case 'rooms': return listRooms();
      case 'feed': return feedList(p);
      case 'feed_post': return feedPost(p);
      case 'notes_list': return notesList(p);
      case 'notes_save': return notesSave(p);
      case 'notes_delete': return notesDelete(p);
      default:
        return json({ ok: false, error: 'unknown_action', detail: action });
    }
  } catch (err) {
    return json({ ok: false, error: 'server_error', detail: String(err && err.message || err) });
  }
}

/* ------------------------------------------------------------------ 액션 */
function ping() {
  const sh = sheet_();
  ensureHeaders_(sh);
  return json({
    ok: true,
    service: 'pickle-desk-relay',
    version: '1.1.0',
    sheet: sh.getParent().getName(),
    sheet_id: sh.getParent().getId(),
    time: Utilities.formatDate(new Date(), TZ, 'yyyy-MM-dd HH:mm:ss'),
    bridge: !!bridgeUrl_(),
    feed: true,
    notes: true
  });
}

function addTask(p) {
  const lock = LockService.getScriptLock();
  lock.waitLock(15000);
  try {
    const sh = sheet_();
    ensureHeaders_(sh);
    const id = 'T' + Date.now().toString(36) + Math.floor(Math.random() * 1000);
    const row = [
      id,
      Utilities.formatDate(new Date(), TZ, 'yyyy-MM-dd HH:mm:ss'),
      String(p.room_id || ''),
      String(p.room_name || ''),
      String(p.sender || '용민'),
      String(p.text || ''),
      'pending',
      '',
      ''
    ];
    sh.appendRow(row);
    return json({ ok: true, id: id, row: sh.getLastRow() });
  } finally {
    lock.releaseLock();
  }
}

/** 앱이 마지막으로 받은 row 이후의 답장만 돌려준다 */
function readReplies(p) {
  const sh = sheet_();
  ensureHeaders_(sh);
  const last = sh.getLastRow();
  const after = Number(p.after_row || 0) || 0;
  const roomId = String(p.room_id || '');
  if (last < 2) return json({ ok: true, rows: [], last_row: last });

  const start = Math.max(2, after + 1);
  const count = last - start + 1;
  if (count <= 0) return json({ ok: true, rows: [], last_row: last });

  const values = sh.getRange(start, 1, count, HEADERS.length).getValues();
  const rows = [];
  let maxRow = after;
  values.forEach(function (r, i) {
    const status = String(r[6] || '');
    const reply = String(r[7] || '');
    if (!reply) return;
    if (status && status !== 'done') return;
    if (roomId && String(r[2]) !== roomId) return;
    if (start + i > maxRow) maxRow = start + i;
    rows.push({
      row: start + i,
      id: String(r[0]),
      created_at: String(r[1]),
      room_id: String(r[2]),
      text: String(r[5]),
      status: status || 'done',
      reply: reply,
      replied_at: String(r[8] || '')
    });
  });
  // 방별 커서가 서로를 건드리지 않도록, 이 방에서 실제로 돌려준 마지막 줄을 알려 준다.
  return json({ ok: true, rows: rows, last_row: maxRow, sheet_last_row: last });
}

function listRooms() {
  const sh = sheet_();
  ensureHeaders_(sh);
  const last = sh.getLastRow();
  if (last < 2) return json({ ok: true, rooms: [] });
  const values = sh.getRange(2, 1, last - 1, HEADERS.length).getValues();
  const map = {};
  values.forEach(function (r) {
    const id = String(r[2] || '');
    if (!id) return;
    map[id] = { id: id, name: String(r[3] || ''), last: String(r[1] || '') };
  });
  return json({ ok: true, rooms: Object.keys(map).map(function (k) { return map[k]; }) });
}

/* ------------------------------------------------------------------ 📱 모바일 피드 */
/**
 * MobileFeed 탭을 돌려준다.
 *  - since_id : 이 id 다음 줄부터 (앱이 마지막으로 본 id)
 *  - after_row: 이 행 번호 다음부터 (호환용)
 *  - 둘 다 없으면 최근 50줄
 */
function feedList(p) {
  const sh = sheetOf_(FEED_SHEET, FEED_HEADERS);
  const last = sh.getLastRow();
  if (last < 2) return json({ ok: true, rows: [], last_id: '', count: 0 });

  const values = sh.getRange(2, 1, last - 1, FEED_HEADERS.length).getValues();
  let startIdx = Math.max(0, values.length - 50);
  const sinceId = String(p.since_id || '');
  const afterRow = Number(p.after_row || 0) || 0;
  if (sinceId) {
    for (let i = values.length - 1; i >= 0; i--) {
      if (String(values[i][0]) === sinceId) { startIdx = i + 1; break; }
    }
  } else if (afterRow > 1) {
    startIdx = Math.max(0, Math.min(values.length, afterRow - 1));
  }

  const rows = [];
  for (let i = startIdx; i < values.length; i++) {
    const r = values[i];
    if (!String(r[0] || '') && !String(r[3] || '')) continue;
    rows.push({
      row: i + 2,
      id: String(r[0] || ''),
      created_at: String(r[1] || ''),
      sender: String(r[2] || ''),
      text: String(r[3] || ''),
      tag: String(r[4] || '')
    });
    if (rows.length >= 200) break;
  }
  const lastId = rows.length ? rows[rows.length - 1].id : (sinceId || '');
  return json({ ok: true, rows: rows, last_id: lastId, count: rows.length });
}

/** 앱(PC 단톡방)에서 쓴 말을 MobileFeed 에도 남긴다 → 폰에서 같이 보인다 */
function feedPost(p) {
  const lock = LockService.getScriptLock();
  lock.waitLock(15000);
  try {
    const sh = sheetOf_(FEED_SHEET, FEED_HEADERS);
    const text = String(p.text || '');
    if (!text) return json({ ok: false, error: 'empty_text' });
    const id = nextId_(sh, 'FEED-');
    const row = [
      id,
      Utilities.formatDate(new Date(), TZ, 'yyyy-MM-dd HH:mm:ss'),
      String(p.sender || '용민'),
      text,
      String(p.tag || '')
    ];
    sh.appendRow(row);
    return json({ ok: true, id: id, row: sh.getLastRow() });
  } finally {
    lock.releaseLock();
  }
}

/* ------------------------------------------------------------------ 📝 공용 메모장 */
function notesList(p) {
  const sh = sheetOf_(NOTES_SHEET, NOTES_HEADERS);
  const last = sh.getLastRow();
  if (last < 2) return json({ ok: true, notes: [] });
  const values = sh.getRange(2, 1, last - 1, NOTES_HEADERS.length).getValues();
  const notes = [];
  values.forEach(function (r, i) {
    const id = String(r[0] || '');
    if (!id) return;
    notes.push({
      row: i + 2,
      id: id,
      updated_at: String(r[1] || ''),
      title: String(r[2] || ''),
      content: String(r[3] || ''),
      pinned: isTrue_(r[4])
    });
  });
  return json({ ok: true, notes: notes, count: notes.length });
}

/** id 가 있으면 그 줄을 고치고, 없으면 새로 추가한다 */
function notesSave(p) {
  const lock = LockService.getScriptLock();
  lock.waitLock(15000);
  try {
    const sh = sheetOf_(NOTES_SHEET, NOTES_HEADERS);
    const id = String(p.id || '');
    const now = Utilities.formatDate(new Date(), TZ, 'yyyy-MM-dd HH:mm:ss');
    const title = String(p.title || '');
    const content = String(p.content || '');
    const pinned = isTrue_(p.pinned);
    if (!title && !content) return json({ ok: false, error: 'empty_note' });

    const last = sh.getLastRow();
    if (id && last >= 2) {
      const ids = sh.getRange(2, 1, last - 1, 1).getValues();
      for (let i = 0; i < ids.length; i++) {
        if (String(ids[i][0]) === id) {
          const rowNo = i + 2;
          sh.getRange(rowNo, 1, 1, NOTES_HEADERS.length)
            .setValues([[id, now, title, content, pinned]]);
          return json({ ok: true, id: id, row: rowNo, updated_at: now, created: false });
        }
      }
    }
    const nid = id || nextId_(sh, 'NOTE-');
    sh.appendRow([nid, now, title, content, pinned]);
    return json({ ok: true, id: nid, row: sh.getLastRow(), updated_at: now, created: true });
  } finally {
    lock.releaseLock();
  }
}

function notesDelete(p) {
  const lock = LockService.getScriptLock();
  lock.waitLock(15000);
  try {
    const sh = sheetOf_(NOTES_SHEET, NOTES_HEADERS);
    const id = String(p.id || '');
    if (!id) return json({ ok: false, error: 'no_id' });
    const last = sh.getLastRow();
    if (last < 2) return json({ ok: false, error: 'not_found', detail: id });
    const ids = sh.getRange(2, 1, last - 1, 1).getValues();
    for (let i = 0; i < ids.length; i++) {
      if (String(ids[i][0]) === id) {
        sh.deleteRow(i + 2);
        return json({ ok: true, id: id, deleted: true });
      }
    }
    return json({ ok: false, error: 'not_found', detail: id });
  } finally {
    lock.releaseLock();
  }
}

/* ------------------------------------------------------------------ PC 브리지 */
function runAI(p) {
  const url = bridgeUrl_();
  if (!url) return json({ ok: false, error: 'no_bridge', detail: 'BRIDGE_URL 스크립트 속성이 없습니다.' });
  const agent = String(p.agent || '');
  if (['codex', 'claude', 'gemini', 'grok'].indexOf(agent) < 0) {
    return json({ ok: false, error: 'bad_agent', detail: agent });
  }
  const prompt = String(p.prompt || '');
  if (!prompt) return json({ ok: false, error: 'empty_prompt' });
  const payload = {
    agent: agent,
    prompt: prompt,
    timeout: Number(p.timeout || 180),
    topic: String(p.topic || '').slice(0, 120)
  };
  const res = fetchBridge_('/exec', 'post', payload);
  const out = formatBridgeResult_(res, 'job');
  if (!out.ok) return json(out);
  const d = out.data || {};
  if (!d.job_id) return json({ ok: false, error: 'no_job', detail: 'PC가 작업 번호를 주지 않았습니다.' });
  return json({ ok: true, job_id: d.job_id, status: d.status || 'running' });
}

function jobStatus(p) {
  const url = bridgeUrl_();
  if (!url) return json({ ok: false, error: 'no_bridge' });
  const id = String(p.job_id || '');
  if (!id) return json({ ok: false, error: 'no_job_id' });
  const agent = String(p.agent || '');
  const res = fetchBridge_('/jobs/' + encodeURIComponent(id), 'get', null);
  const out = formatBridgeResult_(res, 'job');
  if (!out.ok) return json(out);

  const data = out.data || {};
  const agents = data.agents || {};
  const answers = data.answers || {};
  const target = agent && agents[agent] ? agents[agent] : null;
  const answer = agent ? String(answers[agent] || '') : String(Object.keys(answers).map(function (k) { return answers[k]; })[0] || '');
  const status = data.status || 'running';
  const mapped = status === 'done' ? (answer ? 'done' : 'error') : status;
  return json({
    ok: true,
    status: mapped,
    bridge_status: status,
    job_id: id,
    answer: answer,
    agent_status: target ? target.status : '',
    error: target && target.error ? target.error : '',
    elapsed: data.elapsed || 0
  });
}

function bridgeHealth() {
  const url = bridgeUrl_();
  if (!url) return json({ ok: false, error: 'no_bridge', detail: 'BRIDGE_URL 스크립트 속성이 없습니다.' });
  const res = fetchBridge_('/health', 'get', null);
  const out = formatBridgeResult_(res, 'health');
  if (!out.ok) return json(out);
  const d = out.data || {};
  return json({
    ok: true,
    version: d.version || '',
    agents: d.agents || [],
    missing: d.missing_list || [],
    uptime: d.uptime_seconds || 0
  });
}

function fetchBridge_(path, method, payload) {
  const url = bridgeUrl_();
  const token = bridgeToken_();
  const opts = {
    method: method,
    muteHttpExceptions: true,
    headers: {
      'Authorization': 'Bearer ' + token,
      'ngrok-skip-browser-warning': '1',
      'Content-Type': 'application/json',
      'User-Agent': 'PickleDeskRelay/1.1'
    }
  };
  if (payload) opts.payload = JSON.stringify(payload);
  const res = UrlFetchApp.fetch(url + path, opts);
  return { code: res.getResponseCode(), body: res.getContentText() };
}

function formatBridgeResult_(res, kind) {
  if (!res) return { ok: false, error: 'no_response' };
  if (res.code === 401 || res.code === 403) {
    return { ok: false, error: 'bridge_unauthorized', detail: 'BRIDGE_TOKEN 이 맞지 않습니다.' };
  }
  if (res.code < 200 || res.code >= 300) {
    return { ok: false, error: 'bridge_http_' + res.code, detail: String(res.body || '').slice(0, 300) };
  }
  let data;
  try { data = JSON.parse(res.body); } catch (e) {
    return { ok: false, error: 'bridge_html', detail: 'PC 오피스가 JSON 대신 웹페이지를 돌려줬습니다(ngrok 경고 등).' };
  }
  if (data.ok === false) {
    return { ok: false, error: data.error || 'bridge_error', detail: data.detail || '' };
  }
  return { ok: true, data: data };
}

/* ------------------------------------------------------------------ 도우미 */
function view(p) { return String(p.key || ''); }

function sheet_() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  let sh = ss.getSheetByName(SHEET_NAME);
  if (!sh) {
    sh = ss.insertSheet(SHEET_NAME);
  }
  return sh;
}

function ensureHeaders_(sh) {
  const first = sh.getRange(1, 1, 1, HEADERS.length).getValues()[0];
  const empty = first.every(function (v) { return v === '' || v === null; });
  if (empty) {
    sh.getRange(1, 1, 1, HEADERS.length).setValues([HEADERS]);
    sh.getRange(1, 1, 1, HEADERS.length)
      .setFontWeight('bold')
      .setBackground('#FEE500')
      .setHorizontalAlignment('center');
    sh.setFrozenRows(1);
    sh.setColumnWidth(1, 110);
    sh.setColumnWidth(6, 420);
    sh.setColumnWidth(8, 420);
  }
}

/** 이름으로 탭을 찾고, 없으면 만들고, 머리글이 비었으면 채운다 */
function sheetOf_(name, headers) {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  let sh = ss.getSheetByName(name);
  if (!sh) sh = ss.insertSheet(name);
  const first = sh.getRange(1, 1, 1, headers.length).getValues()[0];
  const empty = first.every(function (v) { return v === '' || v === null; });
  if (empty) {
    sh.getRange(1, 1, 1, headers.length).setValues([headers]);
    sh.getRange(1, 1, 1, headers.length)
      .setFontWeight('bold')
      .setBackground('#FEE500')
      .setHorizontalAlignment('center');
    sh.setFrozenRows(1);
    sh.setColumnWidth(1, 110);
    if (name === FEED_SHEET) sh.setColumnWidth(4, 620);
    if (name === NOTES_SHEET) { sh.setColumnWidth(3, 220); sh.setColumnWidth(4, 560); }
  }
  return sh;
}

/** FEED-7 → FEED-8 처럼 다음 번호를 만든다 */
function nextId_(sh, prefix) {
  const last = sh.getLastRow();
  let max = 0;
  if (last >= 2) {
    const ids = sh.getRange(2, 1, last - 1, 1).getValues();
    ids.forEach(function (r) {
      const s = String(r[0] || '');
      if (s.indexOf(prefix) === 0) {
        const n = Number(s.slice(prefix.length));
        if (!isNaN(n) && n > max) max = n;
      }
    });
  }
  return prefix + (max + 1);
}

function isTrue_(v) {
  return v === true || v === 'TRUE' || v === 'true' || v === 1 || v === '1';
}

function bridgeUrl_() {
  const v = PropertiesService.getScriptProperties().getProperty(PROP_BRIDGE_URL);
  return String(v || DEFAULT_BRIDGE_URL || '').replace(/\/+$/, '');
}

function bridgeToken_() {
  const v = PropertiesService.getScriptProperties().getProperty(PROP_BRIDGE_TOKEN);
  return String(v || DEFAULT_BRIDGE_TOKEN || '');
}

function json(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}
