const {chromium}=require('C:/Users/ADMIN/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const assert=require('node:assert/strict'),path=require('node:path');
(async()=>{
 const browser=await chromium.launch({channel:'msedge',headless:true});
 try{
  const page=await browser.newPage({viewport:{width:1440,height:1080}}),errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.goto(process.argv[2]);await page.waitForFunction(()=>document.querySelector('#character-title').textContent==='GM验收角色');
  async function post(selector){const [r]=await Promise.all([page.waitForResponse(r=>r.url().endsWith('/api/command')&&r.request().method()==='POST'),page.locator(selector).click()]);assert.equal(r.status(),200);return r.request().postDataJSON()}
  await page.locator('[data-tab="tools"]').click();
  assert.equal(await page.locator('#attributes .resource').count(),5);
  assert.match(await page.locator('#ratings').innerText(),/功力 1234.*战力 2345.*1234 \/ 64000/);
  assert.equal(await page.locator('#progression .resource').count(),7);
  assert.match(await page.locator('#level-mode').innerText(),/在线立即同步/);
  assert.equal((await post('#restore-kill-intent')).command.scope,'kill_intent');
  await page.locator('#level-input').fill('201');await page.locator('#set-level').click();
  assert.match(await page.locator('#toast').innerText(),/1至200/);
  await page.locator('#level-input').fill('151');assert.equal((await post('#set-level')).command.level,151);
  await page.waitForFunction(()=>document.querySelector('#level-pending').textContent.includes('151'));
  assert.doesNotMatch(await page.locator('#level-pending').innerText(),/退出/);
  assert.ok(await page.locator('#set-level').isDisabled());
  await page.screenshot({path:path.join(__dirname,'gm_v3_tools_preview.png'),fullPage:true});
  await page.locator('#preset-growth [data-preset="jingmai"]').click();
  assert.match(await page.locator('#cart-count').innerText(),/2\/20/);
  const batch=await post('#send-batch');assert.equal(batch.command.action,'grant_batch');
  assert.deepEqual(batch.command.items.map(r=>r.template_id),[110101,140101]);
  for(const [key,tid] of [['xinfa','6304'],['jingmai','110101'],['lingshi','3333001'],['jingwei','45000101'],['longzhu','180901'],['bag','9554009'],['identity','4022002']]){
   await page.locator('#query').fill(tid);await page.locator('#support').selectOption(key);await page.locator('#search').click();
   await page.waitForFunction(tid=>document.querySelector('#catalog').textContent.includes(tid),tid);
  }
  assert.match(await page.locator('#catalog').innerText(),/中级矢袋王屋/);
  await page.locator('[data-tab="tools"]').click();await page.locator('#preset-growth [data-preset="identity"]').click();
  assert.match(await page.locator('#cart-count').innerText(),/3\/20/);
  await page.locator('#roles [data-actor="9000002"]').click();await page.waitForFunction(()=>document.querySelector('#character-title').textContent==='另一个角色');
  assert.match(await page.locator('#cart-count').innerText(),/0\/20/);
  await page.locator('[data-tab="tools"]').click();assert.match(await page.locator('#level-mode').innerText(),/等待角色进入/);
  assert.equal(await page.locator('#level-input').inputValue(),'110');
  await page.route('**/api/state?*',async route=>{const r=await route.fetch(),d=await r.json();d.live_gm_version=2;await route.fulfill({response:r,json:d})});
  await page.waitForFunction(()=>document.querySelector('#notice').textContent.includes('尚未载入v3'));
  assert.ok(await page.locator('#restore-kill-intent').isDisabled());
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
  await page.setViewportSize({width:760,height:1080});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
  assert.deepEqual(errors,[]);console.log('GM v3 browser: five attributes, progression, 7 material groups, original identity tools, isolated carts, online-level queue, XP and v2 gates passed.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
