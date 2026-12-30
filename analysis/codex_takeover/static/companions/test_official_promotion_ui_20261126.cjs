const { chromium } = require('C:/Users/ADMIN/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

(async () => {
  const root = path.resolve(__dirname, '../..');
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 1080 } });
    const errors = [], commands = [];
    page.on('pageerror', error => errors.push(error.message));
    const role = { actor_id: '9000001', name: '离线晋升验收', career: '太白', level: 107,
      online: true, wallets: {}, powers: {}, bag_slots: 32, special_bag_slots: 300,
      installed_bag_slots: 8, items: [], installed_bags: [], equipment: [],
      skills: [], cooldowns: {}, presets: {} };
    const state = { roles: [role], selected: role, game_running: true,
      gm_version: 5, live_gm_version: 5, active_actor: role.actor_id,
      history: [], currencies: {}, wallet_limits: {}, effect_filters: {} };
    await page.route('http://127.0.0.1:19555/**', async route => {
      const url = new URL(route.request().url());
      if (url.pathname === '/') return route.fulfill({ contentType: 'text/html',
        body: fs.readFileSync(path.join(root, 'gm_panel.html'), 'utf8').replace('__GM_TOKEN__', 'isolated') });
      if (url.pathname === '/gm_ui.js') return route.fulfill({ contentType: 'text/javascript',
        body: fs.readFileSync(path.join(root, 'gm_ui.js'), 'utf8') });
      if (url.pathname === '/api/state') return route.fulfill({ json: state });
      if (url.pathname === '/api/items') return route.fulfill({ json: { items: [], total: 0 } });
      if (url.pathname === '/api/command') {
        commands.push(route.request().postDataJSON());
        return route.fulfill({ json: { id: 'queued', message: '已提交' } });
      }
      return route.abort();
    });
    await page.goto('http://127.0.0.1:19555/');
    await page.waitForFunction(() => document.querySelector('#character-title').textContent === '离线晋升验收');
    await page.locator('[data-tab=tools]').click();
    const button = page.locator('#complete-partner-story');
    assert.equal(await page.locator('#promotion-partner option').count(), 6);
    assert.ok(await button.isEnabled());
    await page.locator('#promotion-partner').selectOption('8');
    await button.click();
    await page.waitForFunction(() => document.querySelector('#toast').textContent.includes('已提交给'));
    await page.waitForFunction(() => !document.querySelector('#complete-partner-story').dataset.busy);
    assert.equal(commands.length, 1);
    assert.deepEqual(commands[0].command, { action: 'complete_partner_story', partner_id: 8 });
    assert.equal(commands[0].actor_id, role.actor_id);
    assert.match(commands[0].request_id, /^[0-9a-f]{32}$/);
    state.live_gm_version = 4;
    await page.evaluate(() => draw({ ...state, live_gm_version: 4 }));
    assert.ok(await button.isDisabled());
    await page.evaluate(() => draw({ ...state, live_gm_version: 5 }));
    assert.ok(await button.isEnabled());
    await button.locator('..').screenshot({ path: path.join(__dirname, 'official_promotion_ui_20261126.png') });
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
    await page.setViewportSize({ width: 760, height: 1080 });
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
    assert.deepEqual(errors, []);
    console.log('PASS: six PC partners, explicit offline action, current actor, unique request, v5 gate, wide/narrow layout, no script errors');
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
