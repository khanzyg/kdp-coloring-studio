'use strict';

// Run from the isolated worktree with its demo server already seeded.
const assert = require('node:assert/strict');
const { createHash, randomUUID } = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const { parseArgs } = require('node:util');
const { chromium } = require('playwright');

const origin = 'http://127.0.0.1:8795';
const state = path.resolve('_work/chef-step2-media');
const { values: args } = parseArgs({ options: {
  job: { type: 'string' },
  image: { type: 'string' },
  out: { type: 'string', default: 'docs/05-reviews/2026-12-17-chef-ui-step2' },
} });
const imageSelector = '#tp-timeline img[alt="cover.png"]';
const videoSelector = '#tp-timeline video[aria-label="t.mp4"]';

async function openThread(page) {
  const card = page.locator('.tp-card[data-job-id="' + args.job + '"]')
    .filter({ hasText: '표지 시안 점검' });
  await card.click();
  await page.locator('#tp-thread-title').filter({ hasText: '표지 시안 점검' }).waitFor();
}

async function imageReady(page, digest) {
  await page.locator(imageSelector).scrollIntoViewIfNeeded();
  await page.waitForFunction(({ selector, digest }) => {
    const image = document.querySelector(selector);
    if (!image?.complete || image.naturalWidth <= 0 || !image.currentSrc.startsWith('blob:')) return false;
    return new URL(image.dataset.src, location.href).searchParams.get('id') === digest;
  }, { selector: imageSelector, digest });
  return page.locator(imageSelector).evaluate(image => [image.naturalWidth, image.naturalHeight]);
}

async function playPreview(page) {
  const camera = page.locator(videoSelector);
  await camera.scrollIntoViewIfNeeded();
  await page.waitForFunction(selector => {
    const video = document.querySelector(selector);
    return video?.currentSrc.startsWith('blob:') && video.readyState >= 2 &&
      video.videoWidth > 0 && Number.isFinite(video.duration) && video.duration >= 2;
  }, videoSelector);
  await camera.evaluate(video => video.play());
  await page.waitForFunction(selector => document.querySelector(selector)?.currentTime >= 1.25, videoSelector);
  return camera.evaluate(video => {
    video.pause();
    return { width: video.videoWidth, height: video.videoHeight, duration: video.duration,
      readyState: video.readyState, playback: video.currentTime };
  });
}

async function capture(page, name) {
  const file = name + '.png';
  const png = await page.screenshot({ path: path.join(args.out, file), animations: 'disabled' });
  console.log(file, png.length, '바이트');
}

async function checkTicker(page) {
  const chipResponse = page.waitForResponse(response =>
    response.url() === origin + '/api/chef/projects?refresh=1' && response.ok());
  await page.locator('#pw-proj-refresh').click();
  const { projects } = await (await chipResponse).json();
  const selected = page.locator('#proj-name');
  await page.waitForFunction(() => !['프로젝트…', '프로젝트 없음', '']
    .includes(document.querySelector('#proj-name').textContent.trim()));
  const before = (await selected.innerText()).trim();
  const index = projects.findIndex(project => project.name !== before &&
    project.description_source === 'readme' && project.description && project.commit_subject &&
    Number.isFinite(Date.parse(project.last_commit_at)));
  assert.ok(index >= 0, '별도 README와 최근 커밋을 가진 다른 프로젝트가 필요합니다.');
  const project = projects[index];
  const chip = page.locator('.pw-proj-chip[data-index="' + index + '"]');
  await chip.click();
  const pop = page.locator('#pw-proj-pop');
  await pop.waitFor();
  assert.equal(await pop.locator('strong').innerText(), project.name);
  assert.equal(await pop.locator('p').innerText(), project.description);
  const commit = await pop.locator('small').innerText();
  const expected = '최근 커밋: ' + project.commit_subject + ' · ';
  assert.ok(commit.startsWith(expected) && /^\d+분 전$/.test(commit.slice(expected.length)),
    '전광판의 커밋 제목 또는 시각 표기가 다릅니다.');
  assert.equal((await selected.innerText()).trim(), before);
  await capture(page, '10-desktop-ticker-pop');
  console.log('전광판', JSON.stringify({ project: project.name, before, after: (await selected.innerText()).trim(), commit }));
}

async function main() {
  assert.match(args.job || '', /^[a-zA-Z0-9_-]+$/, '--job에 격리 작업 ID가 필요합니다.');
  assert.ok(args.image, '--image에 업로드된 cover.png 경로가 필요합니다.');
  const uploads = path.join(state, 'media', 'uploads');
  assert.equal(fs.realpathSync(uploads).toLowerCase(), uploads.toLowerCase());
  const imageFile = fs.realpathSync(args.image);
  assert.equal(path.dirname(imageFile).toLowerCase(), uploads.toLowerCase());
  assert.match(path.basename(imageFile), /^[a-f0-9]{16}-cover\.png$/);
  assert.ok(fs.lstatSync(args.image).isFile());
  const digest = createHash('sha256').update(fs.readFileSync(imageFile)).digest('hex');
  assert.ok(path.basename(imageFile).startsWith(digest.slice(0, 16) + '-'));
  fs.mkdirSync(args.out, { recursive: true });

  const browser = await chromium.launch({ channel: 'chrome' });
  try {
    const page = await browser.newPage({
      viewport: { width: 1440, height: 1080 }, locale: 'ko-KR', timezoneId: 'Asia/Seoul',
    });
    page.setDefaultTimeout(20000);
    // Routing bypasses the HTTP cache while sending every media request to the server.
    await page.route(origin + '/api/chef/media/file?**', route => route.continue());
    await page.addInitScript(() => localStorage.setItem('mungchi.chefMode', 'chef'));
    await page.goto(origin, { waitUntil: 'domcontentloaded' });
    await page.evaluate(() => document.fonts.ready);
    await openThread(page);
    const imageSize = await imageReady(page, digest);
    const video = await playPreview(page);
    console.log('cover.png', imageSize, 't.mp4', video);
    await page.locator('.pw-proj-chip').first().waitFor();
    await page.mouse.move(0, 0);
    await capture(page, '08-desktop-media');

    const temporary = imageFile + '.missing-' + randomUUID();
    fs.renameSync(imageFile, temporary);
    try {
      const failedImage = page.waitForResponse(response => {
        const url = new URL(response.url());
        return url.origin === origin && url.pathname === '/api/chef/media/file' &&
          url.searchParams.get('id') === digest && url.searchParams.get('variant') === 'view';
      }).then(response => response.status(), error => error);
      await page.reload({ waitUntil: 'domcontentloaded' });
      await openThread(page);
      const missing = page.getByText('PC가 꺼져 있거나 링크가 만료됐습니다 · cover.png', { exact: true });
      await page.locator(imageSelector).or(missing).scrollIntoViewIfNeeded();
      await missing.waitFor();
      assert.equal(await failedImage, 404);
      await playPreview(page);
      await page.locator('.pw-proj-chip').first().waitFor();
      await missing.scrollIntoViewIfNeeded();
      await page.mouse.move(0, 0);
      await capture(page, '09-desktop-media-missing');
    } finally {
      fs.renameSync(temporary, imageFile);
    }
    await page.reload({ waitUntil: 'domcontentloaded' });
    await openThread(page);
    assert.deepEqual(await imageReady(page, digest), imageSize);
    console.log('cover.png 누락 응답 404와 안내 표시, 원복 후 이미지 다시 로드');
    await checkTicker(page);
  } finally {
    await browser.close();
  }
}

main().catch(error => {
  console.error(error.message);
  process.exitCode = 1;
});
