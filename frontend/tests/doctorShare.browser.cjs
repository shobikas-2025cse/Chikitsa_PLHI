const { chromium } = require('playwright-core');
const { PNG } = require('pngjs');
const decode = require('jsqr');
const assert = require('node:assert/strict');
const origin = 'http://127.0.0.1:5199';
const api = 'http://127.0.0.1:8199/api/v1';
const profiles = ['Self Test', 'Family Test'].map((full_name, i) => ({
  id: String(i + 1),
  full_name,
  relationship: i ? 'father' : 'self',
  schema_extended: true,
  is_archived: false,
}));
async function run() {
  const browser = await chromium.launch({ channel: 'chrome', headless: true });
  try {
    const context = await browser.newContext({
      viewport: { width: 375, height: 812 },
      permissions: ['clipboard-read', 'clipboard-write'],
    });
    context.setDefaultTimeout(6000);
    const page = await context.newPage();
    await page.addInitScript(() =>
      localStorage.setItem(
        'sb-synthetic-auth-token',
        JSON.stringify({
          access_token: 'synthetic',
          refresh_token: 'synthetic',
          expires_at: Math.floor(Date.now() / 1000) + 3600,
          user: {
            id: 'synthetic',
            email: 'test@example.invalid',
            user_metadata: {},
          },
        }),
      ),
    );
    let revoked = false,
      selected = '',
      count = 0;
    const token = 'A'.repeat(43);
    const timing = {
      server_time: new Date().toISOString(),
      expires_at: new Date(Date.now() + 7200000).toISOString(),
    };
    await context.route('**/*', async (route) => {
      const req = route.request(),
        url = req.url();
      if (url.startsWith(origin + '/')) return route.continue();
      if (!url.startsWith(api + '/')) return route.abort();
      const path = url.split('?')[0].slice(api.length);
      const reply = (json, status = 200) =>
        route.fulfill({
          json,
          status,
          headers: { 'Access-Control-Allow-Origin': origin },
        });
      if (path === '/profiles')
        return reply({
          profiles,
          count: 2,
          active_count: 2,
          archived_count: 0,
        });
      if (path.includes('/options/'))
        return reply({
          permissions: ['basic', 'documents'],
          documents: [{ id: 'file', name: 'Test PDF' }],
        });
      if (path === '/doctor-shares' && req.method() === 'POST') {
        selected = req.postDataJSON().profile_id;
        if (selected === '1')
          timing.expires_at = new Date(
            Date.parse(timing.server_time) + 2200,
          ).toISOString();
        return reply(
          { ...timing, token, id: 'session', permissions: ['basic'] },
          201,
        );
      }
      if (path === '/doctor-shares')
        return reply({
          ...timing,
          sessions: [
            {
              id: 'session',
              patient_name: 'Family Test',
              created_at: timing.server_time,
              expires_at: timing.expires_at,
              permissions: ['basic'],
              access_count: count,
              revoked_at: revoked ? timing.server_time : null,
            },
          ],
        });
      if (path.endsWith('/revoke')) {
        revoked = true;
        return reply({ revoked });
      }
      if (path.endsWith('/status') || path.endsWith('/resolve')) {
        if (
          revoked ||
          req.headers().authorization ||
          req.postDataJSON().token !== token
        )
          return reply({}, 403);
        if (path.endsWith('/resolve')) count++;
        return reply({
          ...timing,
          created_at: timing.server_time,
          snapshot: { basic: [{ Patient: 'Family Test' }] },
        });
      }
      return reply({});
    });
    await page.goto(origin + '/health/profiles');
    const share = page.getByRole('button', { name: 'Share with Doctor' });
    await share.nth(1).click();
    const dialog = page.getByRole('dialog');
    await dialog.getByText(/Family Test/).waitFor();
    const generate = dialog.getByText('Generate QR Code');
    assert.ok(await generate.isDisabled());
    await dialog.getByText('Basic Patient Information').click();
    await dialog.getByText(/I authorize/).click();
    await generate.click();
    const qr = dialog.locator('svg[role=img],svg:has(title)').last();
    await dialog.getByText('Copy Link').waitFor();
    assert.equal(selected, '2');
    const png = PNG.sync.read(await qr.screenshot());
    const link = origin + '/doctor-share#' + token;
    assert.equal(decode(png.data, png.width, png.height)?.data, link);
    assert.ok(await dialog.evaluate((el) => el.scrollWidth <= el.clientWidth));
    await dialog.getByText('Copy Link').click();
    await dialog.getByText('Link copied').waitFor();
    assert.equal(
      await page.evaluate(() => navigator.clipboard.readText()),
      link,
    );
    const popup = context.waitForEvent('page');
    await dialog.getByText('Open Doctor View').click();
    const doctor = await popup;
    await doctor.getByText('Family Test').waitFor();
    assert.equal(doctor.url(), origin + '/doctor-share');
    assert.equal(await doctor.locator('nav').count(), 0);
    assert.ok(
      await doctor.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    assert.equal(count, 1);
    page.once('dialog', (d) => d.accept());
    await dialog.getByText('Revoke Link Now').click();
    await dialog.getByText('Access successfully revoked').waitFor();
    assert.equal(await dialog.getByLabel('Share link').count(), 0);
    await doctor.evaluate(() => window.dispatchEvent(new Event('focus')));
    await doctor.getByText(/expired or been revoked/).waitFor();
    assert.equal(await doctor.getByText('Family Test').count(), 0);
    await doctor.goto(origin + '/doctor-share');
    await doctor.getByText(/expired or been revoked/).waitFor();
    await dialog.getByLabel('Close').click();
    await page.getByRole('button', { name: 'Manage Shared Access' }).click();
    await dialog.getByText('Revoked', { exact: true }).waitFor();
    await dialog.getByLabel('Close').click();
    await share.first().click();
    await dialog.getByText('Basic Patient Information').click();
    await dialog.getByText(/I authorize/).click();
    await generate.click();
    await dialog.getByText('Copy Link').waitFor();
    assert.equal(selected, '1');
    await page.evaluate(() =>
      Object.defineProperty(navigator, 'clipboard', { value: undefined }),
    );
    await dialog.getByText('Copy Link').click();
    await dialog.getByText(/highlighted link/).waitFor();
    await dialog.getByText('Sharing link expired').waitFor();
    assert.equal(await dialog.getByText('Copy Link').count(), 0);
    assert.equal(await dialog.getByText('Open Doctor View').count(), 0);
    console.log(
      'Owner, non-active family, mobile layout, QR decode, copy, standalone navigation and revocation passed',
    );
  } finally {
    await browser.close();
  }
}
run().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
