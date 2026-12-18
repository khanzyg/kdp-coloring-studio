'use strict';
/**
 * world3d_regression.test.js — 레거시 무대 three r128 번들 경계 + world3d.js 회귀 0 (P3-S13).
 *
 * 실행:  node desktop/tests/world3d_regression.test.js
 *
 * 검사하는 것
 *  · vendor 8개 파일 sha256 이 BUNDLE.md 와 같다(r128 원본 바이트 보존) · 미니앱 r160 과 다른 파일
 *  · index.html 이 번들을 정해진 순서로, world3d.js 보다 먼저 올린다
 *  · vendor 스택을 그 순서로 VM 에 올리면 THREE.REVISION === '128' 이고 애드온이 붙는다
 *  · world3d.js 가 StageWorld 공개 API 12개를 노출한다 · 5인 캐스트 + 게스트 2 상수
 *  · THREE 가 없으면 안전 폴백(init() === false)
 */
const assert = require('assert');
const crypto = require('crypto');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const STAGE_DIR = path.join(__dirname, '..', 'stage');
const VENDOR_DIR = path.join(STAGE_DIR, 'vendor');
const MINI_THREE = path.join(__dirname, '..', '..', 'ai-office-mini', 'vendor', 'three.min.js');

// 로드 순서 = 의존 순서. BUNDLE.md 표와 같아야 한다.
const BUNDLE = [
  ['three.min.js', '7ae04663bb431808bc025280122162029ea3a354efc5fcca8bd8f95d1a1933e9'],
  ['shaders/CopyShader.js', '8cf05bda35383ea2502decc388d91a4adcf6ab3d9fa1d35a600fee4e49ec796b'],
  ['shaders/LuminosityHighPassShader.js', '1b6eaa1f4f1c6d240001cd310e604551274968c7aaa55f7cc9c6c1a8aae45526'],
  ['postprocessing/EffectComposer.js', '72dcd55f4626f1533a9f98dd03021a5de415ffc15f1ad688ef84997612b04de0'],
  ['postprocessing/RenderPass.js', '3a08e1adbe3a5d915d75323ecc9d6b836057ae06afd3d39704dea180795823cd'],
  ['postprocessing/ShaderPass.js', '9ed292e0b177cab987d00000070a779202a7c86b6d738ee24f3864ccfa0c79ed'],
  ['postprocessing/UnrealBloomPass.js', '0030802645409fc2c35ad87d4f794619b379a1a208edf6a1a9c5d0002f9831f7'],
  ['utils/BufferGeometryUtils.js', '7f581bb9ad33e07bcea3c0994077b0eaa10181b775a374d5c08341be93de8772']
];
const API = ['init', 'update', 'setCamera', 'setPerfMode', 'setSpeaker', 'setCast', 'resize',
  'setAct', 'setPaused', 'debugAdvance', 'debugCenter'];

const sha256 = (file) => crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex');
const read = (file) => fs.readFileSync(file, 'utf8');

let passed = 0;
function test(name, fn) {
  fn();
  passed += 1;
  process.stdout.write('  ok  ' + name + '\n');
}

function loadWorld({ withThree }) {
  const ctx = vm.createContext({ console, setTimeout, clearTimeout, Math, Date });
  ctx.window = ctx;
  ctx.self = ctx;
  if (withThree) {
    for (const [rel] of BUNDLE) {
      vm.runInContext(read(path.join(VENDOR_DIR, rel)), ctx, { filename: 'vendor/' + rel });
    }
  }
  vm.runInContext(read(path.join(STAGE_DIR, 'world3d.js')), ctx, { filename: 'world3d.js' });
  return ctx;
}

test('vendor 번들 8개 sha256 = BUNDLE.md (r128 원본 바이트 보존)', () => {
  const doc = read(path.join(VENDOR_DIR, 'BUNDLE.md'));
  for (const [rel, hash] of BUNDLE) {
    assert.strictEqual(sha256(path.join(VENDOR_DIR, rel)), hash, rel + ' 내용이 바뀌었습니다');
    assert.ok(doc.includes(hash), 'BUNDLE.md 에 ' + rel + ' 해시가 없습니다');
  }
});

test('미니앱 three(r160)와 다른 파일 — 번들이 섞이지 않았다', () => {
  assert.notStrictEqual(sha256(MINI_THREE), BUNDLE[0][1]);
  assert.ok(/REVISION\s*[:=]\s*["']160["']|="160"/.test(read(MINI_THREE)), '미니앱 three 가 r160 이 아닙니다');
});

test('index.html 로드 순서: 번들 8개(표 순서) → world3d.js', () => {
  const html = read(path.join(STAGE_DIR, 'index.html'));
  const srcs = [...html.matchAll(/<script defer src="\.\/([^"]+)"><\/script>/g)].map((m) => m[1]);
  assert.deepStrictEqual(srcs.slice(0, BUNDLE.length), BUNDLE.map(([rel]) => 'vendor/' + rel));
  assert.ok(srcs.indexOf('world3d.js') >= BUNDLE.length, 'world3d.js 가 번들보다 먼저 올라갑니다');
  assert.strictEqual(srcs.filter((s) => /three/i.test(s)).length, 1, 'three 가 두 번 올라갑니다');
  assert.ok(!/https?:\/\/[^"']*three/i.test(html), '외부 CDN three 참조');
});

test('vendor 스택 → THREE.REVISION 128 + 애드온 + r128 전용 API', () => {
  const { THREE } = loadWorld({ withThree: true });
  assert.strictEqual(String(THREE.REVISION), '128');
  for (const name of ['EffectComposer', 'RenderPass', 'ShaderPass', 'UnrealBloomPass', 'CopyShader',
    'LuminosityHighPassShader', 'BufferGeometryUtils', 'Clock']) {
    assert.ok(THREE[name], 'THREE.' + name + ' 없음');
  }
  assert.strictEqual(typeof THREE.BufferGeometryUtils.mergeBufferGeometries, 'function');
  assert.ok('sRGBEncoding' in THREE, 'r128 outputEncoding 상수 없음');
});

test('world3d.js → StageWorld 공개 API · 초기 상태', () => {
  const { StageWorld } = loadWorld({ withThree: true });
  assert.ok(StageWorld, 'root.StageWorld 없음');
  for (const name of API) assert.strictEqual(typeof StageWorld[name], 'function', 'StageWorld.' + name);
  assert.strictEqual(StageWorld.ready, false, 'init 전에는 ready=false');
  assert.strictEqual(StageWorld._state.act, 'idle');
});

test('핵심 상수: 5인 캐스트 + 게스트 2', () => {
  const src = read(path.join(STAGE_DIR, 'world3d.js'));
  const block = (name) => src.match(new RegExp('const ' + name + ' = \\[([\\s\\S]*?)\\n  \\];'))[1];
  const ids = (text) => [...text.matchAll(/id: '([^']+)'/g)].map((m) => m[1]);
  assert.deepStrictEqual(ids(block('CAST')), ['codex', 'claude', 'mungchi', 'gemini', 'grok']);
  assert.deepStrictEqual(ids(block('GUESTS')), ['muse', 'ai-a30f']);
});

test('THREE 없으면 안전 폴백', () => {
  const { StageWorld } = loadWorld({ withThree: false });
  assert.strictEqual(StageWorld.init(), false);
  assert.strictEqual(StageWorld.ready, false);
});

process.stdout.write('world3d_regression: ' + passed + ' passed\n');
