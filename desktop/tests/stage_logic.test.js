'use strict';
/**
 * stage_logic.test.js — 무대(stage) 로직 단위 시험 (브라우저 없이 Node 만으로).
 *
 * 실행:  node desktop/tests/stage_logic.test.js
 *
 * 검사하는 것
 *  · normalizeSnapshot: 계약 스냅숏(phase/outcome/rev/agents{})과 옛 스냅숏(status 만) 모두 같은 모양으로 정규화
 *  · outcome 추론: ok/error 조합 → success/partial/failed, canceled
 *  · /api/live 응답(job + agents{bubble})에서 말풍선이 말풍선으로 붙는지
 *  · CueLedger: 같은 큐는 한 번만 소비(연출 중복 재생 방지)
 *  · cast.json(그록 대본) 계약: 캐릭터 id 일치, 6상태 대사, 큐 id 유일, 타건 bps 양수
 */
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const STAGE_DIR = path.join(__dirname, '..', 'stage');

/* ---- stage.js 를 DOM 없이 적재 (bootStage 는 DOMContentLoaded 에서만 불린다) ---- */
function loadStage() {
  const code = fs.readFileSync(path.join(STAGE_DIR, 'stage.js'), 'utf8');
  const sandbox = {
    window: null,
    document: {
      addEventListener() {},
      hidden: false,
      getElementById() { return null; },
      querySelector() { return null; },
      createElement() { return { style: {}, dataset: {}, appendChild() {}, animate() {} }; },
      createDocumentFragment() { return { appendChild() {} }; }
    },
    console,
    setTimeout,
    clearTimeout,
    requestAnimationFrame() { return 0; },
    cancelAnimationFrame() {},
    matchMedia() { return { matches: false, addEventListener() {} }; },
    Promise, Math, Number, Object, Array, String, JSON, Set, Map, Date, Error
  };
  const ctx = vm.createContext(sandbox);
  ctx.window = ctx;
  vm.runInContext(code, ctx, { filename: 'stage.js' });
  assert.ok(ctx.MungchiStageDebug, 'stage.js 가 디버그 훅을 노출하지 않았습니다');
  return ctx.MungchiStageDebug;
}

const stage = loadStage();
const { normalizeSnapshot, mapAgentStatus, CueLedger, CAST, castLine } = stage;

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

console.log('stage_logic.test.js');

test('계약 스냅숏(phase/outcome/rev/events)을 그대로 읽는다', () => {
  const snap = normalizeSnapshot({
    job_id: 'job_abc', rev: 7, phase: 'running', outcome: null, topic: 'PC 앱 빌드',
    agents: { codex: { status: 'running' }, claude: { status: 'pending' } }
  });
  assert.strictEqual(snap.jobId, 'job_abc');
  assert.strictEqual(snap.rev, 7);
  assert.strictEqual(snap.phase, 'running');
  assert.strictEqual(snap.outcome, null);
  // vm 다른 렐름에서 만든 배열이라 JSON 으로 비교한다.
  assert.strictEqual(JSON.stringify(snap.agents.map((a) => [a.id, a.status])),
    JSON.stringify([['codex', 'running'], ['claude', 'pending']]));
});

test('옛 스냅숏(status 만)도 phase/outcome 으로 바꾼다 — 전원 실패는 failed', () => {
  const snap = normalizeSnapshot({
    job_id: 'job_old', status: 'done',
    agents: { codex: { status: 'error' }, claude: { status: 'timeout' } }
  });
  assert.strictEqual(snap.phase, 'finished');
  assert.strictEqual(snap.outcome, 'failed', '전원 실패인데 성공 연출이 나오면 안 된다');
});

test('일부 성공은 partial, 전원 성공은 success', () => {
  const partial = normalizeSnapshot({ job_id: 'j', status: 'done',
    agents: { codex: { status: 'ok' }, claude: { status: 'error' } } });
  const success = normalizeSnapshot({ job_id: 'j', status: 'done',
    agents: { codex: { status: 'ok' }, claude: { status: 'ok' } } });
  assert.strictEqual(partial.outcome, 'partial');
  assert.strictEqual(success.outcome, 'success');
});

test('취소된 회의는 canceled 로 끝난다', () => {
  const snap = normalizeSnapshot({ job_id: 'j', status: 'canceled', canceled: true,
    agents: { codex: { status: 'error' } } });
  assert.strictEqual(snap.phase, 'finished');
  assert.strictEqual(snap.outcome, 'canceled');
});

test('/api/live 봉투(job + agents.bubble)에서 말풍선을 붙인다', () => {
  const snap = normalizeSnapshot({
    ok: true,
    job: { job_id: 'job_live', status: 'running',
      agents: { codex: { status: 'running' }, claude: { status: 'ok' } } },
    agents: { codex: { bubble: '' }, claude: { bubble: '정리했습니다.' } },
    studio: { on_air: true }
  });
  assert.strictEqual(snap.jobId, 'job_live');
  assert.strictEqual(snap.phase, 'running');
  const claude = snap.agents.find((a) => a.id === 'claude');
  assert.strictEqual(claude.bubble, '정리했습니다.');
});

test('잡이 없으면 idle 무대', () => {
  const snap = normalizeSnapshot({ ok: true, job: null, studio: { on_air: false } });
  assert.strictEqual(snap.jobId, null);
  assert.strictEqual(snap.phase, 'idle');
  assert.strictEqual(snap.agents.length, 0);
});

test('에이전트 상태 매핑', () => {
  assert.strictEqual(mapAgentStatus('running'), 'running');
  assert.strictEqual(mapAgentStatus('ok'), 'ok');
  assert.strictEqual(mapAgentStatus('timeout'), 'error');
  assert.strictEqual(mapAgentStatus('canceled'), 'canceled');
  assert.strictEqual(mapAgentStatus('pending'), 'pending');
  assert.strictEqual(mapAgentStatus(undefined), 'pending');
});

test('CueLedger — 같은 큐는 한 번만', () => {
  const ledger = new CueLedger(3);
  assert.strictEqual(ledger.claim('job:summon'), true);
  assert.strictEqual(ledger.claim('job:summon'), false);
  assert.strictEqual(ledger.claim('job:finale:success'), true);
  assert.strictEqual(ledger.claim(''), false, '빈 키는 소비하지 않는다');
});

test('무대 캐스트는 4대장 + 진행자 5인', () => {
  assert.strictEqual(JSON.stringify(CAST.map((c) => c.id)),
    JSON.stringify(['codex', 'claude', 'mungchi', 'gemini', 'grok']));
});

test('cast.json(그록 대본) 계약', () => {
  const cast = JSON.parse(fs.readFileSync(path.join(STAGE_DIR, 'cast.json'), 'utf8'));
  const ids = cast.characters.map((c) => c.id).sort();
  assert.strictEqual(JSON.stringify(ids), JSON.stringify(['claude', 'codex', 'gemini', 'grok', 'mungchi']));
  const states = ['idle', 'thinking', 'speaking', 'reviewing', 'blocked', 'done'];
  for (const state of states) {
    assert.ok(cast.lines[state], `상태 ${state} 대사가 없습니다`);
    for (const id of ids) {
      const lines = cast.lines[state][id];
      assert.ok(Array.isArray(lines) && lines.length >= 1, `${state}/${id} 대사 없음`);
      for (const line of lines) {
        assert.ok(line.length >= 2 && line.length <= 40, `${state}/${id} 대사 길이: ${line}`);
      }
    }
  }
  const cueIds = cast.cues.map((c) => c.id);
  assert.strictEqual(new Set(cueIds).size, cueIds.length, '큐 id 가 중복됩니다');
  assert.ok(cueIds.includes('summon_chime'), '소집 차임 큐가 없습니다');
  for (const id of ids) {
    assert.ok(cast.typing[id] && cast.typing[id].bps > 0, `${id} 타건 bps 없음`);
  }
});

test('대본에서 상태별 대사를 고른다(막힘 = 죽은 공기)', () => {
  const cast = JSON.parse(fs.readFileSync(path.join(STAGE_DIR, 'cast.json'), 'utf8'));
  for (const id of ['codex', 'claude', 'gemini', 'grok', 'mungchi']) {
    const line = castLine(cast, 'blocked', id);
    assert.ok(line && line.length >= 2, `${id} blocked 대사 없음`);
  }
  assert.strictEqual(castLine(null, 'blocked', 'codex'), '');
  assert.strictEqual(castLine(cast, 'no-such-state', 'codex'), '');
});

console.log(`\n${passed} passed${process.exitCode ? ' (일부 실패)' : ''}`);
