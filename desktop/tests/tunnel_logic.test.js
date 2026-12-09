'use strict';
/**
 * tunnel_logic.test.js — Electron 셸의 외부 터널 보조 로직 시험 (Node 만으로, Electron 없이).
 *
 * 실행:  node desktop/tests/tunnel_logic.test.js
 *
 * 검사하는 것
 *  · normalizeNgrokDomain: `https://.../` 처럼 통째로 붙여도 호스트만, 호스트가 아니면 빈 값
 *  · parseTunnelOutput: 자식 런처의 `TUNNEL_OK <주소> <방식>` / `TUNNEL_FAILED <사유>` 줄을 이벤트로,
 *    줄이 중간에 끊겨 도착해도 다음 조각과 이어 붙인다(파이프 청크 경계)
 *  · tunnelUrlFromFile: `.office_bridge.tunnel` 에서 https 주소 줄만 고른다
 *  · shouldOpenTunnel: 이미 살아 있는 터널이면 새로 열지 않는다(고정 도메인 중복 실행 방지)
 *  · tunnelStatusLabel: 트레이 문구
 */
const assert = require('assert');
const path = require('path');

const tunnel = require(path.join(__dirname, '..', 'tunnel.js'));
const {
  normalizeNgrokDomain, parseTunnelOutput, tunnelUrlFromFile, tunnelStatusLabel, shouldOpenTunnel
} = tunnel;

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

console.log('tunnel_logic.test.js');

test('도메인은 호스트만 남긴다', () => {
  assert.strictEqual(normalizeNgrokDomain('  https://Judo-Schilling-Carport.ngrok-free.dev/  '),
    'judo-schilling-carport.ngrok-free.dev');
  assert.strictEqual(normalizeNgrokDomain('https://x.ngrok-free.app:443/path?q=1'), 'x.ngrok-free.app');
});

test('호스트가 아닌 값은 빈 문자열', () => {
  for (const raw of ['', '   ', 'not a domain', 'https://', 'localhost', 'a/b', undefined, null]) {
    assert.strictEqual(normalizeNgrokDomain(raw), '', String(raw));
  }
});

test('TUNNEL_OK 줄을 주소·방식으로 읽는다', () => {
  const { events, carry } = parseTunnelOutput(
    '터널을 엽니다\nTUNNEL_OK https://judo-schilling-carport.ngrok-free.dev ngrok\n', '');
  assert.strictEqual(carry, '');
  assert.strictEqual(events.length, 1);
  assert.strictEqual(events[0].type, 'ok');
  assert.strictEqual(events[0].url, 'https://judo-schilling-carport.ngrok-free.dev');
  assert.strictEqual(events[0].method, 'ngrok');
});

test('TUNNEL_FAILED 줄은 사유를 담는다', () => {
  const { events } = parseTunnelOutput('TUNNEL_FAILED timeout\n', '');
  assert.strictEqual(events.length, 1);
  assert.strictEqual(events[0].type, 'failed');
  assert.strictEqual(events[0].reason, 'timeout');
});

test('줄이 끊겨 도착해도 다음 조각과 이어 붙인다', () => {
  const first = parseTunnelOutput('TUNNEL_OK https://a.ngrok-fr', '');
  assert.strictEqual(first.events.length, 0, '끊긴 줄을 결과로 오해하면 안 된다');
  assert.strictEqual(first.carry, 'TUNNEL_OK https://a.ngrok-fr');
  const second = parseTunnelOutput('ee.dev ngrok\n', first.carry);
  assert.strictEqual(second.events.length, 1);
  assert.strictEqual(second.events[0].url, 'https://a.ngrok-free.dev');
});

test('엉뚱한 로그 줄은 결과가 아니다(TUNNEL_ 접두사 오탐 방지)', () => {
  const { events } = parseTunnelOutput('TUNNEL_OKAY was here\nlvl=info msg="started tunnel"\n', '');
  assert.strictEqual(events.length, 0);
});

test('터널 파일에서 https 주소 줄만 고른다', () => {
  assert.strictEqual(tunnelUrlFromFile('https://a.ngrok-free.app\n'), 'https://a.ngrok-free.app');
  assert.strictEqual(tunnelUrlFromFile('\n  https://a.ngrok-free.app/  \n\n'), 'https://a.ngrok-free.app');
  assert.strictEqual(tunnelUrlFromFile('터널 없음\n'), '');
  assert.strictEqual(tunnelUrlFromFile(''), '');
});

test('이미 살아 있는 터널이면 새로 열지 않는다', () => {
  assert.strictEqual(shouldOpenTunnel({ liveUrl: 'https://a.ngrok-free.app' }), false);
  assert.strictEqual(shouldOpenTunnel({ liveUrl: '' }), true);
  assert.strictEqual(shouldOpenTunnel({ liveUrl: '', disabled: true }), false);
});

test('트레이 문구', () => {
  assert.ok(tunnelStatusLabel('ok', 'https://judo-schilling-carport.ngrok-free.dev').includes('judo-schilling-carport'));
  assert.ok(tunnelStatusLabel('starting').includes('여는 중'));
  assert.ok(tunnelStatusLabel('failed').includes('실패'));
  assert.ok(tunnelStatusLabel('lost').includes('끊김'));
  assert.ok(tunnelStatusLabel('off').includes('꺼짐'));
  assert.ok(!tunnelStatusLabel('ok', '').includes('https://'), '주소는 스킴 없이 짧게 보여 준다');
});

console.log(`\n${passed} passed${process.exitCode ? ' (일부 실패)' : ''}`);
