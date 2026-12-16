'use strict';
/**
 * stage_logic.test.js — 무대 V2 로직 단위 시험 (브라우저 없이 Node 만으로).
 *
 * 실행:  node desktop/tests/stage_logic.test.js
 *
 * 검사하는 것
 *  · normalizeSnapshot: kind/elapsed/timeout/answers/errors/events/studio/stream_tail/model 을 버리지 않는다
 *  · deriveAct 진리표: 5막(IDLE·EXEC·COUNCIL·FINALE·BLOCKED) × kind × outcome × 에러 × hold 경과
 *  · CueLedger: 같은 큐는 한 번만(피날레 중복 재생 방지)
 *  · 게스트(뮤즈·키링) 상태·경과 문구 매핑
 *  · 금지 문자열(지어낸 수치) 0
 *  · cast.json 대본 계약
 */
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const STAGE_DIR = path.join(__dirname, '..', 'stage');

function stubElement() {
  return {
    style: { setProperty() {} },
    dataset: {},
    textContent: '',
    hidden: false,
    disabled: false,
    setAttribute() {},
    getAttribute() { return null; },
    appendChild() {},
    addEventListener() {},
    querySelector() { return null; },
    querySelectorAll() { return []; },
    getBoundingClientRect() { return { width: 1280, height: 660, top: 0, left: 0 }; },
    animate() { return { finished: Promise.resolve(), cancel() {} }; }
  };
}

function loadStage({ boot = false } = {}) {
  const code = fs.readFileSync(path.join(STAGE_DIR, 'stage.js'), 'utf8');
  const sandbox = {
    console,
    setTimeout,
    clearTimeout,
    setInterval() { return 0; },
    clearInterval() {},
    requestAnimationFrame() { return 0; },
    cancelAnimationFrame() {},
    matchMedia() { return { matches: false, addEventListener() {} }; },
    fetch() { return Promise.resolve({ ok: true, json: () => Promise.resolve({ ok: true, job: null }) }); },
    FetchError: Error,
    Promise, Math, Number, Object, Array, String, JSON, Set, Map, Date, Error
  };
  if (boot) {
    sandbox.document = {
      hidden: false,
      readyState: 'complete',
      addEventListener() {},
      getElementById() { return stubElement(); },
      querySelector() { return null; },
      querySelectorAll() { return []; },
      createElement() { return stubElement(); }
    };
    sandbox.sessionStorage = { getItem() { return null; }, setItem() {} };
  }
  const ctx = vm.createContext(sandbox);
  ctx.window = ctx;
  vm.runInContext(code, ctx, { filename: 'stage.js' });
  assert.ok(ctx.MungchiStageDebug, 'stage.js 가 디버그 훅을 노출하지 않았습니다');
  return ctx;
}

function loadRoster() {
  const code = fs.readFileSync(path.join(STAGE_DIR, 'roster.js'), 'utf8');
  const sandbox = { console, Math, Number, Object, Array, String, JSON, Set, Map, Date, Error };
  const ctx = vm.createContext(sandbox);
  ctx.window = ctx;
  vm.runInContext(code, ctx, { filename: 'roster.js' });
  assert.ok(ctx.StageRoster, 'roster.js 가 StageRoster 를 노출하지 않았습니다');
  return ctx.StageRoster;
}

const stageCtx = loadStage();
const stage = stageCtx.MungchiStageDebug;
const { normalizeSnapshot, mapAgentStatus, CueLedger, CAST, deriveAct, computeLiveRev } = stage;
const roster = loadRoster();
assert.strictEqual(stage.revisionToken('boot', 0), 'boot:0');
assert.strictEqual(stage.revisionToken('', 8), undefined);
assert.strictEqual(stage.revisionToken('boot', undefined), undefined);
const queuedFixture = normalizeSnapshot({
  job: {job_id:'fixture', status:'queued', agents:{codex:{status:'pending'}}, elapsed:0,
        created_at:'2020-01-01T00:00:00Z'},
  agents: {codex:{job_id:'fixture', display_state:'queued'}}
});
assert.strictEqual(queuedFixture.elapsed, 0);
const expiredFixture = normalizeSnapshot({
  job: {job_id:'fixture', status:'done', agents:{codex:{status:'ok'}}},
  agents: {codex:{job_id:'fixture', display_state:'idle'}}
});
assert.strictEqual(expiredFixture.agents.find(a=>a.id==='codex').status, 'idle');

function loadConsole(doc, extra = {}) {
  const code = fs.readFileSync(path.join(STAGE_DIR, 'console.js'), 'utf8');
  const sandbox = Object.assign({
    console,
    document: doc,
    setTimeout, clearTimeout,
    Promise, Math, Number, Object, Array, String, JSON, Set, Map, Date, Error,
    encodeURIComponent
  }, extra);
  const ctx = vm.createContext(sandbox);
  ctx.window = ctx;
  vm.runInContext(code, ctx, { filename: 'console.js' });
  assert.ok(ctx.StageConsole, 'console.js 가 StageConsole 를 노출하지 않았습니다');
  return ctx.StageConsole;
}

function makeMiniDom() {
  const byId = new Map();
  function makeNode(tag = 'div', attrs = {}) {
    const attrMap = new Map(Object.entries(attrs));
    const listeners = new Map();
    const children = [];
    const node = {
      tagName: tag.toUpperCase(),
      className: attrs.class || '',
      type: '',
      value: '',
      textContent: '',
      scrollTop: 0,
      style: { cssText: '', setProperty() {} },
      disabled: false,
      hidden: false,
      parentNode: null,
      children,
      set id(v) { this._id = v; if (v) byId.set(v, this); },
      get id() { return this._id || ''; },
      set innerHTML(html) {
        children.length = 0;
        const s = String(html || '');
        if (s.includes('guest-ramp')) {
          const ramp = makeNode('span', { class: 'guest-ramp' });
          const name = makeNode('span', { class: 'guest-name' });
          const ago = makeNode('span', { class: 'guest-ago' });
          node.appendChild(ramp); node.appendChild(name); node.appendChild(ago);
        } else if (s.includes('board-topic-meta')) {
          const st = makeNode('strong');
          const sp = makeNode('span'); sp.id = 'board-topic-meta';
          node.appendChild(st); node.appendChild(sp);
        } else if (s.includes('<strong>') && s.includes('<span>')) {
          node.appendChild(makeNode('strong'));
          node.appendChild(makeNode('span'));
        }
      },
      setAttribute(k, v) {
        attrMap.set(k, String(v));
        if (k === 'id') byId.set(String(v), node);
      },
      getAttribute(k) { return attrMap.has(k) ? attrMap.get(k) : null; },
      appendChild(child) { child.parentNode = node; children.push(child); return child; },
      addEventListener(ev, fn) {
        if (!listeners.has(ev)) listeners.set(ev, []);
        listeners.get(ev).push(fn);
      },
      dispatch(ev, eventObj = {}) {
        const list = listeners.get(ev) || [];
        const payload = Object.assign({ target: node, preventDefault() {} }, eventObj);
        for (const fn of list) fn(payload);
      },
      querySelectorAll(sel) {
        const out = [];
        const walk = (n) => {
          for (const c of n.children) {
            if (matches(c, sel)) out.push(c);
            walk(c);
          }
        };
        walk(node);
        return out;
      },
      querySelector(sel) { return node.querySelectorAll(sel)[0] || null; }
    };
    if (attrs.id) { node._id = attrs.id; byId.set(attrs.id, node); }
    return node;
  }
  function matches(node, sel) {
    if (sel.startsWith('#')) return node.id === sel.slice(1);
    const mAttr = sel.match(/^\.([a-z0-9_-]+)\[([a-z0-9_-]+)="([^"]+)"\]$/i);
    if (mAttr) {
      return node.className.split(/\s+/).includes(mAttr[1]) && node.getAttribute(mAttr[2]) === mAttr[3];
    }
    if (sel.startsWith('.')) return node.className.split(/\s+/).includes(sel.slice(1));
    return node.tagName.toLowerCase() === sel.toLowerCase();
  }
  const root = makeNode('div');
  const doc = {
    activeElement: null,
    getElementById(id) { return byId.get(id) || null; },
    createElement(tag) { return makeNode(tag); },
    querySelectorAll(sel) {
      if (sel.includes(' ')) {
        const parts = sel.trim().split(/\s+/);
        let scope = root;
        if (parts[0].startsWith('#')) scope = byId.get(parts[0].slice(1));
        return scope ? scope.querySelectorAll(parts[1]) : [];
      }
      return root.querySelectorAll(sel);
    },
    querySelector(sel) { return doc.querySelectorAll(sel)[0] || null; },
    _root: root,
    _make: makeNode
  };
  return doc;
}

let passed = 0;
function test(name, fn) {
  try {
    fn();
    passed += 1;
    console.log(`  ok  ${name}`);
  } catch (err) {
    console.error(`  FAIL ${name}\n       ${err.message}`);
    process.exitCode = 1;
  }
}

function runningJob(overrides = {}) {
  return Object.assign({
    job_id: 'job_run1', rev: 42, phase: 'running', kind: 'run', kind_label: '회의',
    status: 'running', outcome: null, topic: '무대 V2 PR A~E 구현', project_id: 'kdp-coloring-studio',
    elapsed: 96.4, timeout: 900, created_at: new Date(Date.now() - 96000).toISOString(),
    finished_at: null, canceled: false,
    agents: {
      codex: { status: 'ok', seconds: 41.2, chars: 1200, model: { requested: 'gpt-6.2-astra', applied: true } },
      claude: { status: 'running', chars: 640, model: { requested: 'claude-fable-5.2', applied: true } },
      mungchi: { status: 'ok', seconds: 9.1, chars: 320 },
      gemini: { status: 'pending', chars: 0 },
      grok: { status: 'running', chars: 2100 }
    },
    answers: { codex: 'PR A 완료…' }, errors: {}, events: []
  }, overrides);
}

function liveEnvelope(job, extra = {}) {
  return Object.assign({
    ok: true, now: new Date().toISOString(), clock: '18:40:00', done_hold_seconds: 120,
    job, project: { id: 'kdp-coloring-studio', label: 'kdp-coloring-studio' },
    agents: {
      claude: { label: '클로드', status: 'running', chars: 640, model: 'claude-fable-5.2',
                stream_tail: 'preload 는 invoke 만 노출합니다…', step: 'write', bps: 12.4 }
    },
    studio: { mc_state: 'running', on_air: true, blocked_line: null, progress: {} },
    callers: [
      { id: 'muse', name: 'MUSE', state: 'online', last_seen_ago: 3, role: 'exec' },
      { id: 'ai-a30f', name: 'KEYRING', state: 'seen', last_seen_ago: 131, role: 'council' }
    ],
    board: { topics: [] }, jobs: [], timeline: []
  }, extra);
}

console.log('stage_logic.test.js');

/* ── normalizeSnapshot ─────────────────────────────────────────────── */

test('스냅숏은 버리지 않는다 — kind·timeout·answers·errors·events·stream_tail·model', () => {
  const snap = normalizeSnapshot(liveEnvelope(runningJob()));
  assert.strictEqual(snap.jobId, 'job_run1');
  assert.strictEqual(snap.kind, 'run');
  assert.strictEqual(snap.timeout, 900);
  assert.strictEqual(snap.doneHold, 120);
  const claude = snap.agents.find(a => a.id === 'claude');
  assert.strictEqual(claude.status, 'running');
  assert.strictEqual(claude.streamTail, 'preload 는 invoke 만 노출합니다…');
  assert.strictEqual(claude.model, 'claude-fable-5.2');
  assert.strictEqual(claude.chars, 640);
  const codex = snap.agents.find(a => a.id === 'codex');
  assert.strictEqual(codex.answer, 'PR A 완료…');
  assert.strictEqual(codex.model, 'gpt-6.2-astra');
});

test('동시 작업 좌석을 표시해도 초점 작업의 응답 수만 센다', () => {
  const raw = liveEnvelope(runningJob({
    job_id: 'job_focus', kind: 'exec', elapsed: 10,
    agents: { claude: { status: 'running', chars: 3 } }, answers: {}
  }), {
    agents: {
      codex: { job_id: 'job_older', status: 'running', chars: 19, stream_tail: '다른 작업에서 실행 중' },
      claude: { job_id: 'job_focus', status: 'running', chars: 3 },
      gemini: { job_id: 'job_history', status: 'ok', bubble: '지난 답변' }
    },
    jobs: [{ job_id: 'job_older', elapsed: 45, timeout: 90 }]
  });
  const doc = makeMiniDom();
  const seats = doc._make('div', { id: 'seats' });
  doc._root.appendChild(seats);
  for (const key of ['codex', 'claude', 'gemini']) {
    seats.appendChild(doc._make('div', { class: 'seat', 'data-agent': key }));
  }
  const olderSeat = doc.querySelector('.seat[data-agent="codex"]');
  const olderElapsed = stubElement();
  const olderMeter = { parentElement: stubElement(), style: new Map() };
  olderMeter.style.setProperty = olderMeter.style.set.bind(olderMeter.style);
  const olderQuery = olderSeat.querySelector;
  olderSeat.querySelector = selector => {
    if (selector === '[data-elapsed]') return olderElapsed;
    if (selector === '.seat-bar i') return olderMeter;
    return olderQuery(selector);
  };
  const coreProgress = doc._make('span', { id: 'core-progress' });
  doc._root.appendChild(coreProgress);
  const snap = normalizeSnapshot(raw);
  const act = deriveAct(snap, Date.now());

  roster.renderSeats(snap, doc);
  loadConsole(doc).render(snap, raw, act);

  assert.strictEqual(olderSeat.getAttribute('data-state'), 'running');
  assert.strictEqual(olderElapsed.textContent, '00:45');
  assert.strictEqual(olderMeter.style.get('--fill'), '50.0%');
  assert.strictEqual(doc.querySelector('.seat[data-agent="claude"]').getAttribute('data-state'), 'running');
  assert.strictEqual(doc.querySelector('.seat[data-agent="gemini"]').getAttribute('data-state'), 'ok');
  assert.strictEqual(coreProgress.textContent, '0/1 응답 · 경과 00:10');
});

test('같은 좌석의 초점 작업이 완료돼도 다른 실행 작업의 상태를 칠한다', () => {
  const raw = liveEnvelope(runningJob({
    job_id: 'job_pin', status: 'done', phase: 'finished', outcome: 'success',
    finished_at: new Date().toISOString(),
    agents: { codex: { status: 'ok', chars: 8 } }, answers: { codex: '지난 답변' }
  }), {
    agents: { codex: { job_id: 'job_active', status: 'running', chars: 19, stream_tail: '현재 출력' } }
  });
  const snap = normalizeSnapshot(raw);
  const codex = snap.agents.find(agent => agent.id === 'codex');

  assert.strictEqual(snap.jobId, 'job_pin');
  assert.strictEqual(deriveAct(snap, Date.now()), 'finale');
  assert.strictEqual(codex.status, 'running');
  assert.strictEqual(codex.chars, 19);
  assert.strictEqual(codex.streamTail, '현재 출력');
});

test('옛 스냅숏(status 만)도 phase/outcome 으로 바꾼다 — 전원 실패는 failed', () => {
  const snap = normalizeSnapshot({ job_id: 'job_old', status: 'done',
    agents: { codex: { status: 'error' }, claude: { status: 'timeout' } } });
  assert.strictEqual(snap.phase, 'finished');
  assert.strictEqual(snap.outcome, 'failed');
});

test('일부 성공은 partial, 전원 성공은 success, 취소는 canceled', () => {
  const partial = normalizeSnapshot({ job_id: 'j', status: 'done',
    agents: { codex: { status: 'ok' }, claude: { status: 'error' } } });
  const success = normalizeSnapshot({ job_id: 'j', status: 'done',
    agents: { codex: { status: 'ok' }, claude: { status: 'ok' } } });
  const canceled = normalizeSnapshot({ job_id: 'j', status: 'canceled', canceled: true,
    agents: { codex: { status: 'error' }, claude: { status: 'ok' } } });
  assert.strictEqual(partial.outcome, 'partial');
  assert.strictEqual(success.outcome, 'success');
  assert.strictEqual(canceled.outcome, 'canceled');
});

test('잡이 없으면 idle 무대(5석은 빈 상태로 서 있다)', () => {
  const snap = normalizeSnapshot({ ok: true, job: null, studio: { on_air: false } });
  assert.strictEqual(snap.jobId, null);
  assert.strictEqual(snap.phase, 'idle');
  assert.strictEqual(snap.agents.length, 5);
  assert.ok(snap.agents.every(a => a.status === 'idle'));
});

test('에이전트 상태 매핑', () => {
  assert.strictEqual(mapAgentStatus('running'), 'running');
  assert.strictEqual(mapAgentStatus('ok'), 'ok');
  assert.strictEqual(mapAgentStatus('timeout'), 'error');
  assert.strictEqual(mapAgentStatus('canceled'), 'canceled');
  assert.strictEqual(mapAgentStatus('pending'), 'pending');
  assert.strictEqual(mapAgentStatus(undefined), 'idle');
});

/* ── deriveAct 진리표 ──────────────────────────────────────────────── */

test('deriveAct — 실행 중 회의(2인 이상)는 COUNCIL', () => {
  const snap = normalizeSnapshot(liveEnvelope(runningJob()));
  assert.strictEqual(deriveAct(snap, Date.now()), 'council');
});

test('deriveAct — 실행 중 단건/1인은 EXEC', () => {
  const exec = normalizeSnapshot(liveEnvelope(runningJob({
    kind: 'exec', agents: { grok: { status: 'running', chars: 120 } }
  })));
  assert.strictEqual(deriveAct(exec, Date.now()), 'exec');
  const oneSeat = normalizeSnapshot(liveEnvelope(runningJob({
    kind: 'run', agents: { codex: { status: 'running', chars: 10 }, claude: { status: 'idle' },
                            mungchi: { status: 'idle' }, gemini: { status: 'idle' }, grok: { status: 'idle' } }
  })));
  assert.strictEqual(deriveAct(oneSeat, Date.now()), 'exec');
});

test('deriveAct — 성공 마감(hold 안)은 FINALE, hold 가 지나면 IDLE', () => {
  const finishedAt = new Date(Date.now() - 5000).toISOString();
  const fresh = normalizeSnapshot(liveEnvelope(runningJob({
    phase: 'finished', status: 'done', outcome: 'success', finished_at: finishedAt,
    agents: { codex: { status: 'ok' }, claude: { status: 'ok' } }
  })));
  assert.strictEqual(deriveAct(fresh, Date.now()), 'finale');
  const old = Math.now ? Math.now() : Date.now();
  assert.strictEqual(deriveAct(fresh, Date.now() + 200000), 'idle');
});

test('deriveAct — canceled 는 IDLE, failed 는 hold 안 BLOCKED · hold 지난 뒤 IDLE', () => {
  const canceled = normalizeSnapshot(liveEnvelope(runningJob({
    phase: 'finished', status: 'canceled', canceled: true,
    finished_at: new Date().toISOString(),
    agents: { codex: { status: 'error', canceled: true } }
  })));
  assert.strictEqual(deriveAct(canceled, Date.now()), 'idle');
  const failed = normalizeSnapshot(liveEnvelope(runningJob({
    phase: 'finished', status: 'done', outcome: 'failed',
    finished_at: new Date().toISOString(),
    agents: { codex: { status: 'error' }, claude: { status: 'error' } }
  })));
  assert.strictEqual(deriveAct(failed, Date.now()), 'blocked');
  assert.strictEqual(deriveAct(failed, Date.now() + 200000), 'idle', '과거 실패 작업은 hold 후 idle로 돌아와야 한다');
});

test('deriveAct — finished+success/partial 은 오류 흔적이 있어도 hold 안 FINALE · hold 후 IDLE', () => {
  const finishedAt = new Date(Date.now() - 5000).toISOString();
  const partial = normalizeSnapshot(liveEnvelope(runningJob({
    phase: 'finished', status: 'done', outcome: 'partial', finished_at: finishedAt,
    agents: { codex: { status: 'ok' }, claude: { status: 'error', error: 'timeout' } },
    errors: { claude: 'timeout' }
  }), { studio: { mc_state: 'blocked' } }));
  assert.strictEqual(deriveAct(partial, Date.now()), 'finale');
  assert.strictEqual(deriveAct(partial, Date.now() + 200000), 'idle');

  const successWithNoise = normalizeSnapshot(liveEnvelope(runningJob({
    phase: 'finished', status: 'done', outcome: 'success', finished_at: finishedAt,
    agents: { codex: { status: 'ok' }, claude: { status: 'ok' } },
    errors: { stale: 'old' }
  }), { studio: { mc_state: 'blocked' } }));
  assert.strictEqual(deriveAct(successWithNoise, Date.now()), 'finale');
  assert.strictEqual(deriveAct(successWithNoise, Date.now() + 200000), 'idle');
});

test('computeLiveRev·normalizeSnapshot — 작업 rev·신규 동일 rev 작업·보드 seq·게스트·작업 목록 변화 반영', () => {
  const baseEnv = liveEnvelope(runningJob({ job_id: 'job_a', rev: 1 }), {
    rev: '1-abcdef0123456789',
    board: { seq: 3, open: 1, total: 1, topics: [] },
    jobs: [{ job_id: 'job_a', status: 'running' }]
  });
  const snap = normalizeSnapshot(baseEnv);
  assert.strictEqual(snap.rev, '1-abcdef0123456789', '서버 합성 rev 문자열을 그대로 보존해야 한다');

  const r0 = computeLiveRev(baseEnv);
  const rSameRevNewJob = computeLiveRev(liveEnvelope(runningJob({ job_id: 'job_b', rev: 1 }), {
    board: { seq: 3, open: 1, total: 1, topics: [] },
    jobs: [{ job_id: 'job_a', status: 'running' }]
  }));
  const rBoardChanged = computeLiveRev(liveEnvelope(runningJob({ job_id: 'job_a', rev: 1 }), {
    board: { seq: 4, open: 1, total: 1, topics: [] },
    jobs: [{ job_id: 'job_a', status: 'running' }]
  }));
  const rCallerChanged = computeLiveRev(liveEnvelope(runningJob({ job_id: 'job_a', rev: 1 }), {
    board: { seq: 3, open: 1, total: 1, topics: [] },
    callers: [
      { id: 'muse', name: 'MUSE', state: 'online', last_seen_ago: 3, role: 'exec' },
      { id: 'ai-a30f', name: 'KEYRING', state: 'online', last_seen_ago: 1, role: 'council' }
    ],
    jobs: [{ job_id: 'job_a', status: 'running' }]
  }));
  const rJobsChanged = computeLiveRev(liveEnvelope(runningJob({ job_id: 'job_a', rev: 1 }), {
    board: { seq: 3, open: 1, total: 1, topics: [] },
    jobs: [{ job_id: 'job_c', status: 'running' }, { job_id: 'job_a', status: 'done' }]
  }));
  assert.notStrictEqual(r0, rSameRevNewJob, '동일 rev 신규 작업을 구분해야 한다');
  assert.notStrictEqual(r0, rBoardChanged, '보드 seq 변화를 반영해야 한다');
  assert.notStrictEqual(r0, rCallerChanged, '게스트/명부 상태 변화를 반영해야 한다');
  assert.notStrictEqual(r0, rJobsChanged, '작업 목록 길이/최신 id 변화를 반영해야 한다');
});

test('deriveAct — 타임아웃 1건이면 실행 중에도 BLOCKED', () => {
  const snap = normalizeSnapshot(liveEnvelope(runningJob({
    agents: { codex: { status: 'ok' }, claude: { status: 'ok' },
              mungchi: { status: 'ok' }, gemini: { status: 'timeout', error: '시간 초과 · 900s' },
              grok: { status: 'running' } },
    errors: { gemini: '시간 초과 · 900s' }
  })));
  assert.strictEqual(deriveAct(snap, Date.now()), 'blocked');
});

test('deriveAct — mc_state=blocked 도 BLOCKED, 5막 밖의 값은 나오지 않는다', () => {
  const allowed = ['idle', 'exec', 'council', 'finale', 'blocked'];
  const snap = normalizeSnapshot(liveEnvelope(runningJob(), { studio: { mc_state: 'blocked' } }));
  const act = deriveAct(snap, Date.now());
  assert.strictEqual(act, 'blocked');
  assert.ok(allowed.includes(act));
});

test('deriveAct 진리표 20케이스 — 전부 5막 안', () => {
  const allowed = new Set(['idle', 'exec', 'council', 'finale', 'blocked']);
  const kinds = ['run', 'exec'];
  const outcomes = [null, 'success', 'partial', 'failed', 'canceled'];
  const errorCounts = [0, 1];
  let cases = 0;
  for (const kind of kinds) {
    for (const phase of ['running', 'finished']) {
      for (const outcome of outcomes) {
        for (const errs of errorCounts) {
          const finishedAt = new Date(Date.now() - 1000).toISOString();
          const agents = { codex: { status: 'ok' }, claude: { status: errs ? 'error' : 'ok' },
                           gemini: { status: 'ok' }, grok: { status: 'ok' } };
          const snap = normalizeSignal({
            job_id: 'j', phase, kind, outcome, status: phase === 'running' ? 'running' : 'done',
            finished_at: phase === 'running' ? null : finishedAt,
            agents, errors: errs ? { claude: 'exit 1' } : {}
          });
          const act = deriveAct(snap, Date.now());
          assert.ok(allowed.has(act), `${kind}/${phase}/${outcome}/${errs} → ${act}`);
          cases += 1;
        }
      }
    }
  }
  assert.ok(cases >= 20, `케이스가 ${cases}개뿐입니다`);
  // idle(작업 없음)도 확인
  assert.strictEqual(deriveAct(normalizeSnapshot({ ok: true, job: null }), Date.now()), 'idle');
});

function normalizeSignal(job) {
  return normalizeSnapshot({ ok: true, done_hold_seconds: 120, job, agents: {}, studio: {} });
}

/* ── 큐·핀·게스트 ─────────────────────────────────────────────────── */

test('CueLedger — 같은 큐는 한 번만', () => {
  const ledger = new CueLedger(3);
  assert.strictEqual(ledger.claim('job:summon'), true);
  assert.strictEqual(ledger.claim('job:summon'), false);
  assert.strictEqual(ledger.claim('job:finale:success'), true);
  assert.strictEqual(ledger.claim(''), false, '빈 키는 소비하지 않는다');
});

test('피날레는 작업당 1회 — 같은 작업을 다시 렌더해도 두 번 울리지 않는다', () => {
  const ledger = new CueLedger(32);
  assert.strictEqual(ledger.claim('job_a:finale'), true);
  assert.strictEqual(ledger.claim('job_a:finale'), false);
  assert.strictEqual(ledger.claim('job_b:finale'), true);
});

test('작업 핀 — setPinnedJob 이 상태를 바꾸고 LIVE 복귀(null)가 된다', () => {
  const ctx = loadStage({ boot: true });
  const api = ctx.MungchiStage;
  assert.ok(api && typeof api.setPinnedJob === 'function', 'setPinnedJob 이 없습니다');
  assert.strictEqual(api.state.pinned, null);
  api.setPinnedJob('job_5c1a90be02d4');
  assert.strictEqual(api.state.pinned, 'job_5c1a90be02d4');
  api.setPinnedJob(null);
  assert.strictEqual(api.state.pinned, null, 'LIVE 복귀가 되지 않습니다');
});

test('게스트 상태·경과 문구 — online/seen/offline', () => {
  assert.strictEqual(roster.guestState({ state: 'online', online: true, last_seen_ago: 2 }), 'online');
  assert.strictEqual(roster.guestState({ state: 'seen', last_seen_ago: 131 }), 'seen');
  assert.strictEqual(roster.guestState({ enabled: false }), 'offline');
  assert.strictEqual(roster.guestState(null), 'offline');
  assert.strictEqual(roster.agoLabel({ last_seen_ago: 131 }), '2분 전 접속');
  assert.strictEqual(roster.agoLabel({ last_seen_ago: 3 }), '지금 접속');
  assert.strictEqual(roster.agoLabel({}), '기록 없음');
});

test('좌석 elapsed·chars 표기 — 없으면 —', () => {
  assert.strictEqual(roster.mmss(null), '—');
  assert.strictEqual(roster.mmss(0), '00:00');
  assert.strictEqual(roster.mmss(96), '01:36');
  assert.strictEqual(roster.charsLabel(0), '—');
  assert.strictEqual(roster.charsLabel(1240), '1,240자');
});

test('게스트 순서는 뮤즈 → 키링, 상시 좌석 순서는 4대장+뭉치', () => {
  assert.strictEqual(JSON.stringify(roster.GUEST_ORDER), JSON.stringify(['muse', 'ai-a30f']));
  assert.strictEqual(JSON.stringify(CAST.map(c => c.id)),
    JSON.stringify(['codex', 'claude', 'mungchi', 'gemini', 'grok']));
  assert.strictEqual(roster.seatKeyByIndex(0), 'codex');
  assert.strictEqual(roster.seatKeyByIndex(4), 'grok');
  assert.strictEqual(roster.seatKeyByIndex(9), null);
});

test('게스트 칩 3회 렌더 멱등 + 새 칩 클릭·키보드 위임 동작', () => {
  const doc = makeMiniDom();
  const strip = doc._make('div', { id: 'guest-strip', class: 'guest-strip' });
  doc._root.appendChild(strip);
  for (const id of ['muse', 'ai-a30f']) {
    const chip = doc._make('button', { class: 'guest-chip', 'data-guest': id, 'data-slotted': '1' });
    chip.innerHTML = '<span class="guest-ramp"></span><span class="guest-name"></span><span class="guest-ago"></span>';
    strip.appendChild(chip);
  }
  const clicked = [];
  roster.bindSeats((key) => clicked.push(key), doc);

  const callers = [
    { id: 'muse', name: 'MUSE', state: 'online', last_seen_ago: 2, role: 'exec' },
    { id: 'ai-a30f', name: 'KEYRING', state: 'seen', last_seen_ago: 140, role: 'council' },
    { id: 'aria', name: 'ARIA', state: 'online', last_seen_ago: 5, role: 'council' }
  ];
  roster.renderGuests(callers, doc, Date.now());
  roster.renderGuests(callers, doc, Date.now());
  roster.renderGuests(callers, doc, Date.now());

  const chips = strip.querySelectorAll('.guest-chip');
  assert.strictEqual(chips.length, 3, `3회 렌더 후 칩 수가 3이어야 함 (실제 ${chips.length})`);
  const ariaChips = chips.filter(c => c.getAttribute('data-guest') === 'aria');
  assert.strictEqual(ariaChips.length, 1, '신규 게스트 칩은 1개만 존재해야 한다');

  const ariaNameSpan = ariaChips[0].querySelector('.guest-name');
  strip.dispatch('click', { target: ariaNameSpan });
  strip.dispatch('keydown', { key: 'Enter', target: ariaChips[0], preventDefault() {} });
  assert.deepStrictEqual(clicked, ['guest:aria', 'guest:aria'], '새 게스트 칩 클릭·키보드가 위임으로 동작해야 한다');
});

test('보드 요약 formatLastMessage — 객체 [object Object] 방지·폴백·말줄임', () => {
  const doc = makeMiniDom();
  const stageConsole = loadConsole(doc);
  assert.strictEqual(stageConsole.formatLastMessage({ text: '안녕 보드', author: { name: '뭉치' } }), '안녕 보드');
  assert.strictEqual(stageConsole.formatLastMessage({ text: '', author: { name: '뭉치' } }), '뭉치');
  assert.strictEqual(stageConsole.formatLastMessage(null), '—');
  const longText = '가'.repeat(120);
  const clipped = stageConsole.formatLastMessage({ text: longText }, 40);
  assert.strictEqual(clipped.length, 40);
  assert.ok(clipped.endsWith('…'));
  assert.ok(!stageConsole.formatLastMessage({ text: 'x' }).includes('[object Object]'));
});

test('보드 답글 입력 중 폴링이 상세·초안을 덮어쓰지 않는다', () => {
  const doc = makeMiniDom();
  const host = doc._make('div', { id: 'board-list', class: 'board-list' });
  doc._root.appendChild(host);
  const stageConsole = loadConsole(doc);
  stageConsole._state.dockOpen = true;
  stageConsole._state.dockTab = 'board';
  stageConsole._state.raw = {
    board: {
      seq: 1,
      topics: [{ id: 'top_abc123', title: '안건 1', seq: 1, message_count: 1, last_message: { text: '첫 글', author: { name: '뭉치' } } }]
    }
  };
  stageConsole.renderBoard();
  assert.strictEqual(host.children.length, 1);
  assert.ok(!host.children[0].querySelector('span').textContent.includes('[object Object]'));
  assert.ok(host.children[0].querySelector('span').textContent.includes('첫 글'));

  // 상세 + 입력 초안 상태에서 폴링(renderBoard)이 목록으로 되돌리거나 입력을 지우지 않는다
  stageConsole._state.activeTopicId = 'top_abc123';
  stageConsole._state.boardTopicSeq = 1;
  stageConsole._state.boardDrafts.top_abc123 = '작성 중인 답글';
  host.innerHTML = '';
  const area = doc._make('textarea', { id: 'board-reply-input' });
  area.value = '작성 중인 답글';
  host.appendChild(area);
  host.scrollTop = 48;
  doc.activeElement = area;

  stageConsole.renderBoard();
  assert.strictEqual(stageConsole._state.activeTopicId, 'top_abc123');
  assert.strictEqual(doc.getElementById('board-reply-input').value, '작성 중인 답글');
  assert.strictEqual(host.scrollTop, 48);
});

test('main.js openExternal 프로토콜 검증 — http/https 만 허용, file/javascript 차단', () => {
  const mainSrc = fs.readFileSync(path.join(__dirname, '..', 'main.js'), 'utf8');
  assert.ok(mainSrc.includes('function isSafeExternalUrl'), 'isSafeExternalUrl 헬퍼가 없습니다');
  assert.ok(!/setWindowOpenHandler\([^)]*\)\s*=>\s*\{\s*shell\.openExternal\(/.test(mainSrc),
    'setWindowOpenHandler 가 검증 없이 shell.openExternal 을 직접 부릅니다');
  const m = mainSrc.match(/function isSafeExternalUrl\(raw\) \{[\s\S]*?\n\}/);
  assert.ok(m, 'isSafeExternalUrl 본문을 찾지 못했습니다');
  const fn = vm.runInNewContext(`(${m[0]})`, { URL });
  assert.strictEqual(fn('https://example.com/a'), true);
  assert.strictEqual(fn('http://127.0.0.1:8765/'), true);
  assert.strictEqual(fn('file:///C:/Windows/System32/cmd.exe'), false);
  assert.strictEqual(fn('javascript:alert(1)'), false);
  assert.strictEqual(fn('ms-msdt:/id'), false);
  assert.strictEqual(fn(''), false);
});

/* ── 금지 문자열·대본 ─────────────────────────────────────────────── */

test('지어낸 수치 금지 — CONSENSUS·LATENCY·TOKENS/S·ROUND 0x 가 소스·마크업에 없다', () => {
  const files = ['stage.js', 'scene.js', 'console.js', 'roster.js', 'stage.css', 'index.html'];
  const forbidden = ['CONSENSUS', 'LATENCY', 'TOKENS/S', 'ROUND 0'];
  for (const name of files) {
    const body = fs.readFileSync(path.join(STAGE_DIR, name), 'utf8');
    for (const word of forbidden) {
      assert.ok(!body.includes(word), `${name} 에 지어낸 수치 "${word}" 가 있습니다`);
    }
  }
});

test('파티클 상한 40 — DOM 콘페티 대신 Canvas 한 장', () => {
  assert.ok(stage.MAX_PARTICLES <= 40, `상한이 ${stage.MAX_PARTICLES}`);
  const html = fs.readFileSync(path.join(STAGE_DIR, 'index.html'), 'utf8');
  const css = fs.readFileSync(path.join(STAGE_DIR, 'stage.css'), 'utf8');
  const js = fs.readFileSync(path.join(STAGE_DIR, 'scene.js'), 'utf8');
  assert.ok(html.includes('id="fx-canvas"'), '캔버스가 없습니다');
  assert.ok(!html.includes('fx-layer'), 'DOM 콘페티 레이어가 남아 있습니다');
  assert.ok(!css.includes('confetti-bit'), 'DOM 콘페티 스타일이 남아 있습니다');
  assert.ok(js.includes('MAX_PARTICLES = 40'), '씬 파티클 상한이 40 이 아닙니다');
});

test('HTML 계약 id — 좌석 5 + 게스트 2 + 인스펙터 + 독', () => {
  const html = fs.readFileSync(path.join(STAGE_DIR, 'index.html'), 'utf8');
  const required = [
    'id="stage"', 'id="cmd-strip"', 'id="mode-badge"', 'id="cmd-topic"', 'id="cmd-clock"',
    'id="cmd-pin"', 'id="btn-stop"', 'id="btn-sound"', 'id="btn-dock"', 'id="viewport"',
    'id="stage-rig"', 'id="stage-camera"', 'id="fx-canvas"', 'id="core"', 'id="core-topic"',
    'id="core-progress"', 'id="seats"', 'id="guest-strip"', 'id="inspector"', 'id="insp-name"',
    'id="insp-answer"', 'id="insp-retry"', 'id="insp-cancel"', 'id="dock"', 'id="log-list"',
    'id="board-list"', 'id="jobs-list"', 'scene.js', 'roster.js', 'console.js', 'stage.js'
  ];
  for (const token of required) assert.ok(html.includes(token), `${token} 없음`);
  for (const key of ['codex', 'claude', 'mungchi', 'gemini', 'grok']) {
    assert.ok(html.includes(`data-agent="${key}"`), `${key} 좌석 없음`);
  }
  for (const guest of ['muse', 'ai-a30f']) {
    assert.ok(html.includes(`data-guest="${guest}"`), `${guest} 게스트 칩 없음`);
  }
  assert.ok(html.indexOf('scene.js') < html.indexOf('stage.js'), '스크립트 순서가 다릅니다');
});

test('접근성·성능 — reduced-motion·lite 가 정보를 남긴다', () => {
  const css = fs.readFileSync(path.join(STAGE_DIR, 'stage.css'), 'utf8');
  assert.ok(css.includes('prefers-reduced-motion: reduce'), '축소 모션 블록이 없습니다');
  assert.ok(css.includes('data-perf="lite"'), 'lite 블록이 없습니다');
  const liteBlock = css.slice(css.indexOf('data-perf="lite"'));
  assert.ok(liteBlock.includes('#fx-canvas'), 'lite 에서 캔버스를 끄지 않습니다');
  assert.ok(!/data-perf="lite"[^}]*\.cmd-strip\s*\{\s*display:\s*none/s.test(css), 'lite 가 콘솔을 숨깁니다');
});

test('cast.json(대본) 계약 — 대사·큐 유지', () => {
  const cast = JSON.parse(fs.readFileSync(path.join(STAGE_DIR, 'cast.json'), 'utf8'));
  const ids = cast.characters.map(c => c.id).sort();
  assert.strictEqual(JSON.stringify(ids), JSON.stringify(['claude', 'codex', 'gemini', 'grok', 'mungchi']));
  for (const state of ['idle', 'thinking', 'speaking', 'reviewing', 'blocked', 'done']) {
    assert.ok(cast.lines[state], `상태 ${state} 대사가 없습니다`);
    for (const id of ids) {
      const lines = cast.lines[state][id];
      assert.ok(Array.isArray(lines) && lines.length >= 1, `${state}/${id} 대사 없음`);
      for (const line of lines) {
        assert.ok(line.length >= 2 && line.length <= 40, `${state}/${id} 대사 길이: ${line}`);
      }
    }
  }
  const cueIds = cast.cues.map(c => c.id);
  assert.strictEqual(new Set(cueIds).size, cueIds.length, '큐 id 가 중복됩니다');
  assert.ok(cueIds.includes('summon_chime'));
});

test('무대 세계: 저장값도 주소도 없으면 메카', () => {
  assert.strictEqual(stage.resolveWorld(null, null), 'mecha');
  assert.strictEqual(stage.resolveWorld(undefined, undefined), 'mecha');
});

test('무대 세계: ?theme=ken 이 저장값보다 먼저다', () => {
  assert.strictEqual(stage.resolveWorld('ken', null), 'ken');
  assert.strictEqual(stage.resolveWorld('ken', 'mecha'), 'ken');
  assert.strictEqual(stage.resolveWorld('mecha', 'ken'), 'mecha');
});

test('무대 세계: 주소에 없으면 저장값을 유지한다', () => {
  assert.strictEqual(stage.resolveWorld(null, 'ken'), 'ken');
  assert.strictEqual(stage.resolveWorld('', 'ken'), 'ken');
});

test('무대 세계: 모르는 값은 메카로, 주소만 틀리면 저장값으로', () => {
  assert.strictEqual(stage.resolveWorld('ninja', null), 'mecha');
  assert.strictEqual(stage.resolveWorld(null, '<script>'), 'mecha');
  assert.strictEqual(stage.resolveWorld('ninja', 'ken'), 'ken');
});

test('무대 세계: boot 뒤 기본은 메카이고, 검객 세계가 없으면 전환해도 메카에 남는다', () => {
  const ctx = loadStage({ boot: true });
  assert.strictEqual(ctx.MungchiStage.world, 'mecha');
  assert.strictEqual(ctx.MungchiStage.setWorld('ken'), 'mecha');
  assert.strictEqual(ctx.MungchiStage.world, 'mecha');
});

console.log(`\n${passed} passed${process.exitCode ? ' (일부 실패)' : ''}`);
// boot 시험이 폴링 타이머를 남기므로 프로세스를 정리하고 끝낸다.
process.exit(process.exitCode || 0);
