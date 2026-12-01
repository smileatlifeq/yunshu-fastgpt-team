/* Verify actual password login and refresh in Chromium against the fresh test site. */
const fs = require('fs');
const path = require('path');
const assert = require('node:assert/strict');
const { chromium } = require(process.env.TEAM_PLAYWRIGHT_PATH || 'playwright-core');

const root = __dirname;
const settings = Object.fromEntries(fs.readFileSync(path.join(root, '.env'), 'utf8').trim().split('\n').map(line => {
  const index = line.indexOf('=');
  return [line.slice(0, index), line.slice(index + 1)];
}));
const accounts = [{ username: 'root', password: settings.INITIAL_ROOT_PASSWORD },
  ...JSON.parse(fs.readFileSync(path.join(root, 'private/smoke-accounts.json'), 'utf8'))];

(async () => {
  const browser = await chromium.launch({ executablePath: '/usr/bin/google-chrome', headless: true, args: ['--no-sandbox'] });
  const results = [];
  fs.mkdirSync(path.join(root, 'private/browser'), { recursive: true });
  try {
    for (const account of accounts) {
      const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
      const page = await context.newPage();
      page.on('pageerror', error => console.error('Browser page error:', error.message));
      await page.goto(settings.PUBLIC_URL + '/login', { waitUntil: 'networkidle' });
      // First visits show the optional cookie notice above the login form.
      const noticeClose = page.getByRole('button', { name: 'Close', exact: true });
      if (await noticeClose.isVisible()) await noticeClose.click();
      await page.locator('input[name="username"]').fill(account.username);
      await page.locator('input[name="password"]').fill(account.password);
      await page.locator('button[type="submit"]').click();
      await page.waitForURL(url => !url.pathname.startsWith('/login'), { timeout: 60000 });
      await page.reload({ waitUntil: 'networkidle' });
      assert(!new URL(page.url()).pathname.startsWith('/login'), 'Refresh unexpectedly returned to login');
      const cookies = await context.cookies();
      assert(cookies.some(cookie => cookie.name === 'yunshu_team_session' && cookie.httpOnly), 'Expected isolated HttpOnly login cookie');
      if (account.username === 'root') {
        await page.goto(settings.PUBLIC_URL + '/yunshu', { waitUntil: 'networkidle' });
        try {
          await page.getByText('yunshu_docker_member_a', { exact: false }).first().waitFor({ timeout: 30000 });
        } catch (error) {
          await page.screenshot({ path: path.join(root, 'private/browser', 'failure.png'), fullPage: true });
          console.error('Account page URL:', page.url());
          console.error('Account page text:', (await page.locator('body').innerText()).slice(0, 4000));
          throw error;
        }
      }
      await page.screenshot({ path: path.join(root, 'private/browser', account.username + '.png'), fullPage: true });
      results.push({ account: account.username, password_login: true, refresh_preserved_login: true });
      await context.close();
    }
    fs.writeFileSync(path.join(root, 'browser-result.json'), JSON.stringify({ passed: true, accounts: results }, null, 2) + '\n');
    console.log(JSON.stringify({ browser_password_logins: results.length, refresh_checks_passed: true }));
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error.message); process.exitCode = 1; });
