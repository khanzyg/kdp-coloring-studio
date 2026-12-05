/**
 * 피클 데스크 단톡방 — Google Apps Script 릴레이  (v1.2.0)
 * ------------------------------------------------------------------
 * 하는 일
 *  1) 앱이 보낸 메시지를 시트 'Tasks' 탭에 pending 으로 쌓는다 (뭉치가 5분마다 확인)
 *  2) 뭉치가 적어 둔 답장(status=done)을 앱에 돌려준다
 *  3) PC Office Bridge(코덱스·클로드·제미나이·그록)를 대신 호출한다
 *     → 브리지 토큰이 브라우저에 남지 않고, CORS·ngrok 경고도 여기서 해결된다
 *  4) 'MobileFeed' 탭 — 모바일 뭉치 방 (뭉치가 폰에서 남긴 말·명령어)
 *  5) 'Notes' 탭   — 폰·PC 공용 메모장
 *  6) 대리 초안 레인 (v1.2.0) — PC 대리 워커(desk_proxy_worker.py)가
 *     proxy_poll / proxy_claim / proxy_reply 로 Tasks J~M 열을 쓴다.
 *     진짜 뭉치의 확정(H reply + G done)은 언제나 대리 초안을 덮어쓴다.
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

const VERSION = '1.2.0';
const KEY = 'pickle-desk-0903';                 // 앱 설정의 '릴레이 키'와 같아야 합니다
const SHEET_NAME = 'Tasks';
const HEADERS = ['id', 'created_at', 'room_id', 'room_name', 'sender', 'text', 'status', 'reply', 'replied_at',
                 'proxy_reply', 'proxy_by', 'proxy_lock_at', 'final_by'];
// 대리 초안 열(J~M)이 비어 있는 옛 시트를 만나면 머리글만 채운다(A~I 는 건드리지 않음).
const PROXY_HEADERS_START = 10;                  // J 열
const KST_PROXY_LOCK_STALE_SEC = 180;            // 선점 후 3분이 지나면 죽은 선점으로 본다
const PROXY_MAX_TEXT = 2000;                     // 대리 초안 최대 길이(시트 셀 보호)
const PROXY_DIGEST_SHEET = 'MungchiDigest';
const PROXY_DIGEST_HEADERS = ['updated_at', 'line'];
const PROXY_DIGEST_SEED = [
  '말투: 짧고 결과 중심. 반말 섞인 빠른 확인("ㅇㅇ", "했으", "됐는디"). 변명 없이 사실대로. 목록은 3개 이내.',
  '호칭: 용민 님. 인사·자기소개 없이 바로 답. 2~5문장.',
  '진행: KDP 힐링 컬러링북 1·2권 In review(아마존), 시범 3권 기획·도안 검수 중.',
  '진행: 《100억 건물주 만들기》 앱인토스 머지 게임 기획·프로토타입.',
  '진행: 뭉치 비서실 웹앱·미니앱, AI 협업 사무실(PC 브리지) 운영.',
  'PC 브리지: kdp-coloring-studio main · start_office.bat → 브리지+터널 자동. 코덱스·클로드·제미나이 실전 확인, 그록 4.7 high 점검 중.',
  '피클 데스크: 단톡방(PC) + 모바일 뭉치 방 + 공유 메모장. 뭉치는 시트를 5분마다 확인.',
  '대리 규칙: 대리는 초안만 쓴다. 결제·예약·전송·삭제·로그인 같은 외부 실행은 본체가 확인한다.',
  '대리 금지: 확정 약속·금액·일정 변경을 단정하지 않는다. 모르면 "본체가 확인할게요".',
  '최근 결정: 「뭉치 대리·초안」 배지를 먼저 띄우고, 본체가 「뭉치 확정」으로 교체한다.',
  '최근 결정: PC 오피스 자동 업데이트·고정 토큰·ngrok 고정 도메인.',
  '주의: 마운자로·체중 같은 건강 정보는 아내 하랑 님 외에 발설 금지.',
  '주의: 새 유료 API 결제 금지 — PC 구독 CLI 를 먼저 쓴다.',
  '앱 규칙: 네이버 쇼핑 리뷰는 텍스트만.',
  '사실: 파일·링크는 실제로 확인한 것만 말한다. 확인 전이면 "확인 전"이라고 밝힌다.',
  '프로젝트: kdp-coloring-studio(PC 오피스), building-merge-toss(피클 데스크).',
  '마지막 갱신: 2026-12-05 KST · 뭉치'
];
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
      case 'proxy_poll': return proxyPoll(p);
      case 'proxy_claim': return proxyClaim(p);
      case 'proxy_reply': return proxyReply(p);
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
    version: VERSION,
    sheet: sh.getParent().getName(),
    sheet_id: sh.getParent().getId(),
    time: Utilities.formatDate(new Date(), TZ, 'yyyy-MM-dd HH:mm:ss'),
    bridge: !!bridgeUrl_(),
    feed: true,
    notes: true,
    proxy: true,
    digest_lines: digestLines_().length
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

/**
 * 앱이 받을 답장을 돌려준다.
 *  - 기본(after_row): 그 줄 이후의 확정 답장만. 대리 초안은 last_row 를 밀지 않아
 *    본체 확정이 나중에 같은 줄로 다시 내려온다.
 *  - snapshot=1: 방의 최근 N줄을 커서 없이 그대로 준다. 앱이 row 를 키로
 *    「대리 초안 → 뭉치 확정」을 제자리에서 교체한다.
 */
function readReplies(p) {
  const sh = sheet_();
  ensureHeaders_(sh);
  const last = sh.getLastRow();
  const roomId = String(p.room_id || '');
  if (last < 2) return json({ ok: true, rows: [], last_row: last, sheet_last_row: last });

  const snapshot = isTrue_(p.snapshot);
  const after = Number(p.after_row || 0) || 0;
  const limit = Math.min(200, Math.max(1, Number(p.limit || 30) || 30));

  let start = Math.max(2, after + 1);
  if (snapshot) start = Math.max(2, last - limit + 1);
  const count = last - start + 1;
  if (count <= 0) return json({ ok: true, rows: [], last_row: after, sheet_last_row: last, snapshot: snapshot });
  if (snapshot && count > limit) start = last - limit + 1;

  const values = sh.getRange(start, 1, last - start + 1, HEADERS.length).getValues();
  const rows = [];
  let maxRow = after;
  values.forEach(function (r, i) {
    const rowNo = start + i;
    const status = String(r[6] || '');
    const reply = String(r[7] || '');
    const proxyReply = String(r[9] || '');
    const isDraft = !!proxyReply && !reply && status === 'proxy_done';
    const isFinal = !!reply && (status === '' || status === 'done');
    if (!isDraft && !isFinal) return;
    if (roomId && String(r[2]) !== roomId) return;
    if (isFinal && rowNo > maxRow) maxRow = rowNo;
    rows.push({
      row: rowNo,
      id: String(r[0]),
      created_at: String(r[1]),
      room_id: String(r[2]),
      text: String(r[5]),
      status: status || (isFinal ? 'done' : 'proxy_done'),
      reply: reply,
      replied_at: String(r[8] || ''),
      proxy_reply: proxyReply,
      proxy_by: String(r[10] || ''),
      final_by: String(r[12] || '')
    });
  });
  // 방별 커서가 서로를 건드리지 않도록, 이 방에서 실제로 돌려준 마지막 줄을 알려 준다.
  return json({ ok: true, rows: rows, last_row: maxRow, sheet_last_row: last, snapshot: snapshot });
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

/* ------------------------------------------------------------------ 대리 초안 레인 (v1.2.0) */
/**
 * proxy_poll — PC 대리 워커가 집어 갈 pending 줄을 준다.
 *   조건: G=status 가 pending · H reply 비어 있음 · J proxy_reply 비어 있음 ·
 *         L proxy_lock_at 이 비었거나 3분 넘게 오래된 선점
 *   MungchiDigest 줄도 같이 준다(워커가 프롬프트에 넣는다).
 */
function proxyPoll(p) {
  const sh = sheet_();
  ensureHeaders_(sh);
  const last = sh.getLastRow();
  const limit = Math.min(10, Math.max(1, Number(p.limit || 5) || 5));
  const out = [];
  if (last >= 2) {
    const values = sh.getRange(2, 1, last - 1, HEADERS.length).getValues();
    const now = Date.now();
    values.forEach(function (r, i) {
      if (out.length >= limit) return;
      const status = String(r[6] || '');
      if (status !== 'pending') return;
      if (String(r[7] || '')) return;                       // 본체 답장이 이미 있음
      if (String(r[9] || '')) return;                       // 대리 초안이 이미 있음
      const lockAt = String(r[11] || '');
      if (lockAt && !lockStale_(lockAt, now)) return;       // 다른 워커가 선점 중
      out.push({
        row: i + 2,
        id: String(r[0]),
        created_at: String(r[1]),
        room_id: String(r[2]),
        room_name: String(r[3]),
        sender: String(r[4]),
        text: String(r[5]),
        status: status,
        locked_by: String(r[10] || '')
      });
    });
  }
  return json({
    ok: true, version: VERSION, rows: out, digest: digestLines_(),
    now: Utilities.formatDate(new Date(), TZ, 'yyyy-MM-dd HH:mm:ss')
  });
}

/** proxy_claim — 한 줄을 선점한다(같은 줄을 두 워커가 동시에 잡지 않게). */
function proxyClaim(p) {
  const lock = LockService.getScriptLock();
  lock.waitLock(15000);
  try {
    const found = findTaskRow_(p);
    if (found.error) return json(found.error);
    const sh = found.sh;
    const rowNo = found.row;
    const r = found.values;
    const status = String(r[6] || '');
    const reply = String(r[7] || '');
    const proxyReply = String(r[9] || '');
    if (status === 'done' || reply) return json({ ok: false, error: 'already_final', status: status });
    if (status !== 'pending') return json({ ok: false, error: 'not_pending', status: status });
    if (proxyReply) return json({ ok: false, error: 'already_drafted', proxy_by: String(r[10] || '') });
    const lockAt = String(r[11] || '');
    const now = Date.now();
    if (lockAt && !lockStale_(lockAt, now)) {
      return json({ ok: false, error: 'locked', proxy_by: String(r[10] || ''), proxy_lock_at: lockAt });
    }
    const by = cleanBy_(p.by);
    const stamp = Utilities.formatDate(new Date(), TZ, 'yyyy-MM-dd HH:mm:ss');
    sh.getRange(rowNo, 11, 1, 2).setValues([[by, stamp]]);
    return json({ ok: true, row: rowNo, id: String(r[0]), claimed: true, proxy_by: by, proxy_lock_at: stamp });
  } finally {
    lock.releaseLock();
  }
}

/**
 * proxy_reply — 대리 초안을 J 에 쓴다. M final_by 는 쓰지 않는다.
 *   최종 권위는 언제나 진짜 뭉치다 — final_by 는 본체가 적는다.
 *   그 사이 본체가 먼저 확정(done)했으면 초안을 버린다.
 */
function proxyReply(p) {
  const lock = LockService.getScriptLock();
  lock.waitLock(15000);
  try {
    const found = findTaskRow_(p);
    if (found.error) return json(found.error);
    const sh = found.sh;
    const rowNo = found.row;
    const r = found.values;
    const status = String(r[6] || '');
    const reply = String(r[7] || '');
    const proxyReply = String(r[9] || '');
    if (status === 'done' || reply) return json({ ok: false, error: 'already_final', status: status });
    if (status !== 'pending' && status !== 'proxy_done') return json({ ok: false, error: 'not_pending', status: status });
    if (proxyReply) return json({ ok: false, error: 'already_drafted', status: status });
    const lockAt = String(r[11] || '');
    const lockBy = String(r[10] || '');
    const by = cleanBy_(p.by);
    if (lockAt && lockBy && lockBy !== by) {
      return json({ ok: false, error: 'locked_by_other', proxy_by: lockBy });
    }
    const text = String(p.reply || '').trim().slice(0, PROXY_MAX_TEXT);
    if (!text) return json({ ok: false, error: 'empty_reply' });
    // J proxy_reply · K proxy_by · G status 를 한 번에 쓴다.
    sh.getRange(rowNo, 10, 1, 2).setValues([[text, by]]);
    sh.getRange(rowNo, 7).setValue('proxy_done');
    return json({ ok: true, row: rowNo, id: String(r[0]), status: 'proxy_done', proxy_by: by });
  } finally {
    lock.releaseLock();
  }
}

/** row(또는 id)로 Tasks 한 줄을 찾아 값과 시트를 돌려준다 */
function findTaskRow_(p) {
  const sh = sheet_();
  ensureHeaders_(sh);
  const last = sh.getLastRow();
  const rowNo = Number(p.row || 0);
  const id = String(p.id || '');
  if (rowNo < 2 && !id) return { error: { ok: false, error: 'no_row' } };
  if (rowNo >= 2 && rowNo <= last) {
    const values = sh.getRange(rowNo, 1, 1, HEADERS.length).getValues()[0];
    if (!id || String(values[0]) === id) return { sh: sh, row: rowNo, values: values };
  }
  if (id && last >= 2) {
    const ids = sh.getRange(2, 1, last - 1, 1).getValues();
    for (let i = 0; i < ids.length; i++) {
      if (String(ids[i][0]) === id) {
        return { sh: sh, row: i + 2, values: sh.getRange(i + 2, 1, 1, HEADERS.length).getValues()[0] };
      }
    }
  }
  return { error: { ok: false, error: 'no_row', row: rowNo || null, id: id } };
}

function cleanBy_(by) {
  const s = String(by || '').replace(/[\r\n\t]/g, ' ').trim().slice(0, 40);
  return s || 'codex-proxy';
}

function parseSheetTime_(s) {
  const t = String(s || '').trim();
  if (!t) return 0;
  const n = Date.parse(t.replace(' ', 'T') + (t.indexOf('+') >= 0 ? '' : '+09:00'));
  return isNaN(n) ? 0 : n;
}

function lockStale_(stamp, nowMs) {
  const t = parseSheetTime_(stamp);
  if (!t) return true;
  return (nowMs - t) > KST_PROXY_LOCK_STALE_SEC * 1000;
}

/** MungchiDigest — 뭉치 최근 맥락 줄. 없으면 기본 줄로 만들어 둔다. */
function digestLines_() {
  const sh = sheetOf_(PROXY_DIGEST_SHEET, PROXY_DIGEST_HEADERS);
  const last = sh.getLastRow();
  if (last < 2) {
    const stamp = Utilities.formatDate(new Date(), TZ, 'yyyy-MM-dd HH:mm:ss');
    const rows = PROXY_DIGEST_SEED.map(function (line) { return [stamp, line]; });
    sh.getRange(2, 1, rows.length, 2).setValues(rows);
    sh.setColumnWidth(1, 150);
    sh.setColumnWidth(2, 720);
    return PROXY_DIGEST_SEED.slice();
  }
  const values = sh.getRange(2, 2, last - 1, 1).getValues();
  const out = [];
  values.forEach(function (r) {
    const line = String(r[0] || '').trim();
    if (line) out.push(line);
  });
  return out.slice(-40);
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
    sh.setColumnWidth(10, 420);
    return;
  }
  // v1.1.0 시트(A~I 까지만 있음) → J~M 머리글만 채운다. A~I 는 그대로 둔다.
  const proxy = sh.getRange(1, PROXY_HEADERS_START, 1, 4).getValues()[0];
  const proxyEmpty = proxy.every(function (v) { return v === '' || v === null; });
  if (proxyEmpty) {
    const names = HEADERS.slice(PROXY_HEADERS_START - 1);
    sh.getRange(1, PROXY_HEADERS_START, 1, names.length).setValues([names]);
    sh.getRange(1, PROXY_HEADERS_START, 1, names.length)
      .setFontWeight('bold')
      .setBackground('#FFF3C4')
      .setHorizontalAlignment('center');
    sh.setColumnWidth(10, 420);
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
