/* =====================================================================
   피클 데스크 — 연결 어댑터
   ① Google Sheet 경유(Apps Script 웹앱 릴레이)  = 시트 + PC 4대장
   ② PC Office Bridge 직접 호출                 = PC 4대장
   ===================================================================== */
(function (global) {
  'use strict';

  const CFG_KEY = 'pd.cfg.v1';
  const DEFAULTS = {
    relayUrl: '',
    relayKey: 'pickle-desk-0903',
    bridgeUrl: '',
    bridgeToken: '',
    direct: false,          // true면 릴레이 없이 브리지 직접 호출
    sheetUrl: '',
    autoAll: true,          // 멘션 없으면 방의 모든 AI가 답한다
    mungchiEveryMin: 5
  };

  function load() {
    try { return Object.assign({}, DEFAULTS, JSON.parse(localStorage.getItem(CFG_KEY) || '{}')); }
    catch (e) { return Object.assign({}, DEFAULTS); }
  }
  function save(patch) {
    const next = Object.assign(load(), patch || {});
    localStorage.setItem(CFG_KEY, JSON.stringify(next));
    return next;
  }
  function clear() { localStorage.removeItem(CFG_KEY); }

  const hasRelay = () => !!load().relayUrl;
  const hasBridge = () => !!(load().bridgeUrl && load().bridgeToken);

  /* ---------- helpers ---------- */
  function timeout(ms, label) {
    return new Promise((_, rej) => setTimeout(() => rej(new Err('timeout', (label || '응답') + '이(가) 시간 안에 오지 않았어요')), ms));
  }
  class Err extends Error {
    constructor(code, message, extra) { super(message); this.code = code; Object.assign(this, extra || {}); }
  }
  const withTimeout = (p, ms, label) => Promise.race([p, timeout(ms, label)]);

  async function readJson(res) {
    const txt = await res.text();
    let data = null;
    try { data = JSON.parse(txt); } catch (e) {
      if (/^\s*</.test(txt)) throw new Err('html', '연결 주소가 JSON이 아니라 웹페이지를 돌려줬어요. 배포 주소(…/exec)인지 확인해 주세요.');
      throw new Err('bad_json', '응답을 읽지 못했어요.');
    }
    if (!data || data.ok === false) {
      throw new Err(data && data.error || 'relay_error', (data && data.detail) || '연결 쪽에서 오류가 났어요');
    }
    return data;
  }

  /* ---------- relay (Apps Script) ---------- */
  async function relay(payload, ms) {
    const cfg = load();
    if (!cfg.relayUrl) throw new Err('no_relay', '시트 연결이 아직 없어요');
    const url = cfg.relayUrl.trim();
    const body = JSON.stringify(Object.assign({ key: cfg.relayKey }, payload));
    const res = await withTimeout(fetch(url, {
      method: 'POST',
      // Apps Script는 text/plain 본문을 사전요청 없이 받는다
      headers: { 'Content-Type': 'text/plain;charset=utf-8' },
      body,
      redirect: 'follow'
    }), ms || 25000, '시트');
    return readJson(res);
  }

  /* ---------- bridge direct ---------- */
  async function bridgeFetch(path, opts, ms) {
    const cfg = load();
    if (!cfg.bridgeUrl) throw new Err('no_bridge', 'PC 오피스 주소가 없어요');
    const base = cfg.bridgeUrl.trim().replace(/\/+$/, '');
    const res = await withTimeout(fetch(base + path, Object.assign({
      headers: {
        'Authorization': 'Bearer ' + cfg.bridgeToken,
        'ngrok-skip-browser-warning': '1',
        'Content-Type': 'application/json'
      }
    }, opts || {})), ms || 20000, 'PC');
    return readJson(res);
  }

  /* ---------- public ---------- */
  const Connector = {
    Err,
    cfg: load,
    save,
    clear,
    hasRelay,
    hasBridge,
    isLinked: () => hasRelay() || hasBridge(),

    /** 연결 상태 점검 */
    async ping() {
      const out = { relay: null, bridge: null, agents: [], at: Date.now() };
      if (hasRelay()) {
        try {
          const d = await relay({ action: 'ping' }, 20000);
          out.relay = { ok: true, sheet: d.sheet || '', version: d.version || '' };
        } catch (e) { out.relay = { ok: false, error: e.message, code: e.code }; }
      }
      if (hasBridge()) {
        try {
          const d = await bridgeFetch('/health', { method: 'GET' }, 15000);
          out.bridge = { ok: true, version: d.version, agents: d.agents || [], missing: d.missing_list || [] };
          out.agents = d.agents || [];
        } catch (e) { out.bridge = { ok: false, error: e.message, code: e.code }; }
      } else if (hasRelay()) {
        try {
          const d = await relay({ action: 'bridge' }, 20000);
          out.bridge = { ok: !!d.ok, version: d.version, agents: d.agents || [], missing: d.missing || [] };
          out.agents = d.agents || [];
        } catch (e) { out.bridge = { ok: false, error: e.message }; }
      }
      return out;
    },

    /** PC 4대장 한 명에게 지시하고 답을 기다린다 (0원: PC 구독 CLI) */
    async askAI(agent, prompt, opt) {
      const o = opt || {};
      const waitMs = o.waitMs || 240000;
      const timeoutSec = o.timeoutSec || 180;
      const started = Date.now();

      if (!load().direct && hasRelay()) {
        const d = await relay({ action: 'ai', agent, prompt, timeout: timeoutSec }, 40000);
        if (!d.job_id) throw new Err('no_job', '작업 번호를 받지 못했어요');
        let last = null;
        while (Date.now() - started < waitMs) {
          await sleep(2600);
          const j = await relay({ action: 'job', job_id: d.job_id, agent }, 30000);
          last = j;
          const st = j.status;
          if (st === 'done' || st === 'error' || st === 'timeout') break;
        }
        if (!last) throw new Err('no_job', '작업 상태를 읽지 못했어요');
        const ans = (last.answer || '').trim();
        if (ans) return ans;
        const why = last.agent_status || last.status || 'error';
        throw new Err('empty', why === 'timeout'
          ? `${agent === 'grok' ? '그록' : agent}이(가) 제한 시간 안에 답하지 못했어요`
          : `답을 받지 못했어요 (${last.error || why})`);
      }

      if (hasBridge()) {
        const d = await bridgeFetch('/exec', {
          method: 'POST',
          body: JSON.stringify({ agent, prompt, timeout: timeoutSec, topic: o.topic || '' })
        }, 40000);
        if (!d.job_id) throw new Err('no_job', '작업 번호를 받지 못했어요');
        let last = null;
        while (Date.now() - started < waitMs) {
          await sleep(2400);
          const j = await bridgeFetch('/jobs/' + encodeURIComponent(d.job_id), { method: 'GET' }, 25000);
          last = j;
          if (['done', 'error', 'timeout'].includes(j.status)) break;
        }
        if (!last) throw new Err('no_job', '작업 상태를 읽지 못했어요');
        const ans = ((last.answers || {})[agent] || '').trim();
        if (ans) return ans;
        const st = ((last.agents || {})[agent] || {}).status;
        throw new Err('empty', st === 'timeout' ? '제한 시간 안에 답하지 못했어요' : '답을 받지 못했어요');
      }

      throw new Err('not_linked', '연결이 아직 없어요');
    },

    /** 뭉치에게 작업 맡기기 → 시트 Tasks 탭에 pending 한 줄 */
    async askMungchi(task) {
      if (!hasRelay()) throw new Err('no_relay', '시트 연결이 아직 없어요');
      const d = await relay({
        action: 'task',
        room_id: task.roomId,
        room_name: task.roomName,
        sender: '용민',
        text: task.text,
        mentions: task.mentions || ''
      }, 30000);
      return { id: d.id, row: d.row };
    },

    /** 뭉치가 적어 둔 답장 가져오기 */
    async mungchiReplies(roomId, afterRow) {
      if (!hasRelay()) return { rows: [], lastRow: afterRow || 0 };
      const d = await relay({ action: 'replies', room_id: roomId, after_row: afterRow || 0 }, 25000);
      return { rows: d.rows || [], lastRow: d.last_row || afterRow || 0 };
    },

    /** 대리 초안 레인(v1.2.0) — 방의 최근 줄을 커서 없이 그대로 받는다.
     *  같은 row 가 「대리 초안(proxy_reply)」 → 「본체 확정(reply)」 로 바뀌는 걸
     *  앱이 제자리에서 교체할 수 있게 하려면 스냅샷이 필요하다. */
    async mungchiSnapshot(roomId, limit) {
      if (!hasRelay()) return { rows: [] };
      const d = await relay({ action: 'replies', room_id: roomId, snapshot: 1,
        limit: limit || 30 }, 25000);
      return { rows: d.rows || [], sheetLastRow: d.sheet_last_row || 0 };
    },

    /* ---------------- 📱 MobileFeed (모바일 뭉치 방) ---------------- */
    /** sinceId 다음의 피드 줄을 가져온다. sinceId 가 없으면 최근 50줄 */
    async feed(sinceId) {
      if (!hasRelay()) return { rows: [], lastId: sinceId || '' };
      const d = await relay({ action: 'feed', since_id: sinceId || '' }, 25000);
      return { rows: d.rows || [], lastId: d.last_id || sinceId || '' };
    },

    /** PC 단톡방에서 쓴 말을 MobileFeed 에 남긴다(폰에서도 보이게) */
    async feedPost(text, opt) {
      if (!hasRelay()) return null;
      const o = opt || {};
      const d = await relay({ action: 'feed_post', text, sender: o.sender || '용민', tag: o.tag || 'desk' }, 25000);
      return { id: d.id, row: d.row };
    },

    /* ---------------- 📝 공용 메모장 ---------------- */
    async notesList() {
      if (!hasRelay()) throw new Err('no_relay', '시트 연결이 아직 없어요');
      const d = await relay({ action: 'notes_list' }, 25000);
      return d.notes || [];
    },

    async notesSave(note) {
      if (!hasRelay()) throw new Err('no_relay', '시트 연결이 아직 없어요');
      const d = await relay({
        action: 'notes_save',
        id: note.id || '',
        title: note.title || '',
        content: note.content || '',
        pinned: !!note.pinned
      }, 30000);
      return d;
    },

    async notesDelete(id) {
      if (!hasRelay()) throw new Err('no_relay', '시트 연결이 아직 없어요');
      const d = await relay({ action: 'notes_delete', id }, 25000);
      return d;
    },

    /** 연결 테스트: 실제로 한 번 호출해 본다 */
    async testBridge() {
      if (hasRelay() && !load().direct) {
        const d = await relay({ action: 'bridge' }, 30000);
        return d;
      }
      const d = await bridgeFetch('/health', { method: 'GET' }, 15000);
      return d;
    }
  };

  function sleep(ms) { return new Promise((r) => setTimeout(r, ms)); }

  global.Connector = Connector;
})(window);
