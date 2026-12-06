'use strict';
/**
 * tunnel.js — Electron 셸의 외부 터널 보조 로직(순수 함수만, Electron 의존 없음).
 *
 * 터널 프로세스 자체는 `scripts/launch_office.py --tunnel-only` 가 띄운다.
 * 원클릭 런처(start_office.bat)와 **같은 코드**로 ngrok 고정 도메인(`.office_ngrok.json`)·
 * authtoken 등록·cloudflared/ssh 폴백·`.office_bridge.tunnel` 기록을 처리하기 위해서다.
 * 이 파일은 그 자식이 뱉는 결과 줄을 읽고, 트레이에 보여 줄 상태 문구를 만든다.
 *
 * 시험: node desktop/tests/tunnel_logic.test.js
 */

/** ngrok/호스트 이름만 허용(스킴·경로·포트는 떼어 낸다) — launch_office.NGROK_DOMAIN_RE 와 같은 규칙. */
const DOMAIN_RE = /^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+$/;

function normalizeNgrokDomain(raw) {
  let text = String(raw == null ? '' : raw).trim().toLowerCase();
  if (!text) return '';
  if (text.includes('://')) text = text.split('://')[1];
  text = text.split('/')[0].split('?')[0];
  if (text.includes('@')) text = text.split('@').pop();
  if (text.includes(':')) text = text.split(':')[0];
  if (text.length > 253 || !DOMAIN_RE.test(text)) return '';
  return text;
}

/**
 * 자식 런처의 표준출력을 줄 단위로 읽어 결과 이벤트로 바꾼다.
 *
 * @param {string} chunk  이번에 도착한 출력 조각
 * @param {string} carry  지난 호출에서 남은(줄이 덜 끝난) 조각
 * @returns {{events: Array<{type: 'ok'|'failed', url?: string, method?: string, reason?: string}>, carry: string}}
 */
function parseTunnelOutput(chunk, carry = '') {
  const text = `${carry || ''}${chunk || ''}`.replace(/\r/g, '');
  const parts = text.split('\n');
  const rest = parts.pop();                      // 마지막 조각은 아직 줄이 끝나지 않았을 수 있다
  const events = [];
  for (const line of parts) {
    const match = /^TUNNEL_(OK|FAILED)\b(?:\s+(\S+))?(?:\s+(\S+))?/.exec(line.trim());
    if (!match) continue;
    if (match[1] === 'OK') {
      events.push({ type: 'ok', url: (match[2] || '').replace(/\/+$/, ''), method: match[3] || '' });
    } else {
      events.push({ type: 'failed', reason: match[2] || 'unknown' });
    }
  }
  return { events, carry: rest };
}

/** `.office_bridge.tunnel` 내용에서 실제 공개 주소 한 줄만 고른다(빈 파일·주석 방어). */
function tunnelUrlFromFile(text) {
  const lines = String(text || '').split(/\r?\n/).map((line) => line.trim()).filter(Boolean);
  for (let i = lines.length - 1; i >= 0; i -= 1) {
    if (/^https:\/\/\S+$/.test(lines[i])) return lines[i].replace(/\/+$/, '');
  }
  return '';
}

/**
 * 트레이에 보여 줄 터널 상태 문구.
 * state: off | starting | ok | failed | lost
 */
function tunnelStatusLabel(state, url = '') {
  const host = String(url || '').replace(/^https:\/\//, '').replace(/\/+$/, '');
  switch (state) {
    case 'ok':
      return host ? `외부 주소 복사 — ${host}` : '외부 주소 복사';
    case 'starting':
      return '터널 여는 중… (10~30초)';
    case 'failed':
      return '터널 실패 — 외부 접속 불가 (다시 시도)';
    case 'lost':
      return '터널 끊김 — 외부 접속 불가 (다시 시도)';
    default:
      return '터널 꺼짐 — 외부 접속 불가';
  }
}

/** 앱이 켜질 때 터널을 새로 열어야 하는지 — 이미 살아 있는 터널이 있으면 그대로 쓴다. */
function shouldOpenTunnel({ liveUrl = '', disabled = false } = {}) {
  if (disabled) return false;
  return !liveUrl;
}

module.exports = {
  normalizeNgrokDomain,
  parseTunnelOutput,
  tunnelUrlFromFile,
  tunnelStatusLabel,
  shouldOpenTunnel
};
