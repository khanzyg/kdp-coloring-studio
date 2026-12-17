'use strict';

// Run against the isolated local demo only. A normal run submits ONE live
// strategy request. Use --skip-quick for retakes without another model call.
const fs = require('node:fs');
const path = require('node:path');
const { parseArgs } = require('node:util');
const { chromium } = require('playwright');

const { values: args } = parseArgs({ options: {
  url: { type: 'string', default: 'http://127.0.0.1:8795' },
  out: { type: 'string', default: 'docs/05-reviews/2026-12-17-chef-ui-step2' },
  'skip-quick': { type: 'boolean' },
} });
if (new URL(args.url).href !== 'http://127.0.0.1:8795/') {
  throw new Error('격리 데모 서버 127.0.0.1:8795만 허용합니다.');
}
const reportPath = process.env.CHEF_SHOTS_REPORT ||
  '_work/reports/2026-12-17/chef-step2-shots.json';
const report = {
  started: new Date().toISOString(), pages: [], shots: [], errors: [],
  quick: { status: args['skip-quick'] ? 'skipped' : 'not-started' },
};
const running = '#ck-job-status[data-status="running"]';
const message = '#tp-timeline .tp-msg';
const safe = text => String(text).replace(/Bearer\s+\S+/gi, 'Bearer [redacted]').slice(0, 700);
function fail(reason) {
  report.errors.push(safe(reason));
  console.error(safe(reason));
  process.exitCode = 1;
}

async function openPage(browser, mobile) {
  const viewport = mobile ? { width: 390, height: 844 } : { width: 1440, height: 900 };
  const info = { mobile, viewport, deviceScaleFactor: mobile ? 2 : 1, console: [], pageerror: [] };
  report.pages.push(info);
  const page = await browser.newPage({ viewport, deviceScaleFactor: info.deviceScaleFactor, isMobile: mobile,
    hasTouch: mobile, locale: 'ko-KR', timezoneId: 'Asia/Seoul' });
  page.setDefaultTimeout(8000);
  page.on('console', msg => {
    info.console.push({ type: msg.type(), text: safe(msg.text()) });
    if (msg.type() === 'error') fail(msg.text());
  });
  page.on('pageerror', err => { info.pageerror.push(safe(err)); fail(err); });
  await page.addInitScript(() => localStorage.setItem('mungchi.chefMode', 'chef'));
  await page.goto(args.url, { waitUntil: 'domcontentloaded', timeout: 20000 });
  await page.locator('#app[data-chef="on"] .tp-card').first().waitFor();
  await page.evaluate(() => document.fonts.ready);
  return page;
}

async function capture(page, name, selector) {
  const target = page.locator(selector).first();
  await target.waitFor();
  await target.scrollIntoViewIfNeeded();
  await page.mouse.move(0, 0);
  const state = await page.evaluate(() => ({
    scrollWidth: document.scrollingElement.scrollWidth, innerWidth: window.innerWidth,
    jobStatus: document.querySelector('#ck-job-status').dataset.status,
    motion: document.querySelector('#app').dataset.motion,
    columns: [...document.querySelector('.ck-grid').children].map(el => el.getBoundingClientRect().width),
    tasks: [...document.querySelectorAll('.ck-order')].map(el => el.dataset.status),
  }));
  const file = name + '.png';
  const png = await page.screenshot({ path: path.join(args.out, file) });
  const noOverflow = state.scrollWidth <= state.innerWidth;
  report.shots.push({ file, ...state, noOverflow, bytes: png.length });
  console.log(file, state.jobStatus, png.length, state.scrollWidth, state.innerWidth);
  if (!noOverflow || state.innerWidth !== page.viewportSize().width) fail(file + ' 화면 너비 오류');
  if (png.length < 100 * 1024) fail(file + ' 100 KiB 미만');
}

async function selectThread(page, status) {
  if (await page.locator('#tp-back').isVisible()) await page.click('#tp-back');
  const card = page.locator('.tp-card:has(.tp-chip[data-status="' + status + '"])').first();
  await card.click();
  await page.locator('#ck-job-status[data-status="' + status + '"]').waitFor();
}

async function kitchen(browser, mobile) {
  const page = await openPage(browser, mobile);
  // The first job shown by the server may be the approval request.
  const opened = !(await page.locator(running).isVisible());
  if (opened) await selectThread(page, 'running');
  await page.locator('.ck-order').first().waitFor();
  if (opened) {
    await page.click('#tp-back');
    await page.locator('.tp-card').first().waitFor();
  }
  if (mobile) await page.locator('.ck-kitchen').evaluate(el =>
    el.scrollIntoView({ block: 'start', behavior: 'instant' }));
  await capture(page, mobile ? '06-mobile-kitchen' : '01-desktop-kitchen',
    mobile ? '.ck-kitchen' : running);
  await selectThread(page, 'running');
  await page.locator(message).first().waitFor();
  if (mobile) await page.locator('#panel').evaluate(el =>
    el.scrollIntoView({ block: 'start', behavior: 'instant' }));
  await capture(page, mobile ? '07-mobile-talkroom' : '02-desktop-talkroom', '#tp-thread');
  if (mobile) await page.close();
  return page;
}

async function quick(page) {
  await page.fill('#tp-input', '쿠팡 상품 영상 15초 3편 만들기');
  await page.click('[data-tp-mode="quick"]');
  const result = report.quick;
  page.on('response', response => {
    if (new URL(response.url()).pathname === '/api/chef/quick-plan') result.http = response.status();
  });
  const start = Date.now();
  result.status = 'requesting';
  console.log('빠른 전략 요청', new Date(start).toISOString());
  await page.click('#chef-panel:has([data-tp-mode="quick"][aria-pressed="true"]) #tp-send');
  const error = page.locator('#tp-proposal .qp-foot[data-error="true"]');
  await page.locator('#tp-proposal :is(.qp-method, .qp-foot[data-error="true"])')
    .waitFor({ timeout: 90000 });
  result.elapsedMs = Date.now() - start;
  if (await error.isVisible()) {
    result.status = 'error';
    result.error = safe(await error.innerText());
    fail('빠른 전략 실패 ' + result.error);
    return;
  }
  result.status = 'proposal';
  result.degraded = await page.locator('#tp-proposal .qp-degraded').isVisible();
  await page.locator('#tp-proposal').evaluate(async card => {
    await new Promise(resolve => requestAnimationFrame(resolve));
    await Promise.allSettled(card.getAnimations().map(animation => animation.finished));
  });
  await capture(page, '05-desktop-quickplan', '#tp-proposal');
}

async function main() {
  fs.mkdirSync(args.out, { recursive: true });
  fs.mkdirSync(path.dirname(reportPath), { recursive: true });
  const browser = await chromium.launch();
  try {
    const [desk, phone] = await Promise.allSettled([kitchen(browser, false), kitchen(browser, true)]);
    if (phone.status === 'rejected') fail(phone.reason);
    if (desk.status === 'rejected') throw desk.reason;
    const page = desk.value;
    await page.click('#pw-motion [data-motion="off"]');
    await capture(page, '04-desktop-motion-off', '#app[data-motion="off"] #ck-textfeed li:not(.ck-empty)');
    await page.click('#pw-motion [data-motion="full"]');
    await selectThread(page, 'approval_pending');
    await capture(page, '03-desktop-approval', '#ck-approve #ap-grant');
    if (!args['skip-quick']) await quick(page);
  } finally {
    await browser.close();
  }
}

main().catch(fail).finally(() => {
  report.finished = new Date().toISOString();
  fs.writeFileSync(reportPath, JSON.stringify(report, null, 2) + '\n');
});
