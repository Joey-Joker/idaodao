const {chromium}=require('C:/Users/ADMIN/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const assert=require('node:assert/strict'),path=require('node:path');
(async()=>{
 const browser=await chromium.launch({channel:'msedge',headless:true});
 try{
  const page=await browser.newPage({viewport:{width:1440,height:1080}}),errors=[];
  page.on('pageerror',error=>errors.push(error.message));
  await page.goto(process.argv[2]);
  await page.waitForFunction(()=>document.querySelector('#character-title').textContent==='GM更新验收');
  async function post(selector){const [response]=await Promise.all([page.waitForResponse(r=>r.url().endsWith('/api/command')&&r.request().method()==='POST'),page.locator(selector).click()]);assert.equal(response.status(),200);return response.request().postDataJSON()}
  await page.locator('[data-tab="tools"]').click();
  assert.equal(await page.locator('#progression .resource').count(),33);
  for(const name of ['神兵','琅纹','词缀','衣柜','染色','神池问影','角色阅历','角色活跃','势力任务分配','势力日轮','成就','师妹培养','伙伴培养','东陵羽林宫'])assert.match(await page.locator('#progression').innerText(),new RegExp(name));
  for(const detail of ['已收养 1 名','已解锁 1/11 名','已通关 2 节点'])assert.ok((await page.locator('#progression').innerText()).includes(detail));
  for(const detail of ['已加入 青龙会','卦象 青龙会','尚未加入','已保存 1 份申请 · 等待审核'])assert.ok((await page.locator('#progression').innerText()).includes(detail));
  for(const detail of ['已保存 233/','当日累计 89/','已保存分配 1 项 · Lv.150','已保存 2/3 轮 · 保留完成任务 1 项'])assert.ok((await page.locator('#progression').innerText()).includes(detail));
  assert.equal(await page.locator('#preset-growth button').count(),13);
  assert.equal(await page.locator('#currency option').count(),10);
  for(const [currency,cap] of [['qingmei_tokens','1,000,000'],['langwen_smelt_points','10,000,000']]){
   await page.locator('#currency').selectOption(currency);
   assert.match(await page.locator('#wallet-limit').innerText(),new RegExp(cap));
   await page.locator('#amount').fill('17');assert.equal((await post('#send-wallet')).command.currency,currency);
  }
  await page.screenshot({path:path.join(__dirname,'gm_v4_tools_preview.png'),fullPage:true});
  for(const [key,tid] of [['equipment_growth',180931],['affix',150241],['dye',2490091],['fitting',3000774],['encore',3000779],['social',2002063]]){
   await page.locator('[data-tab="tools"]').click();await page.locator(`[data-preset="${key}"]`).click();
   const command=(await post('#send-batch')).command;
   assert.equal(command.action,'grant_batch');assert.ok(command.items.some(row=>row.template_id===tid));
   await page.locator('#support').selectOption(key);await page.locator('#query').fill(String(tid));await page.locator('#search').click();
   await page.waitForFunction(tid=>document.querySelector('#catalog').textContent.includes(tid),String(tid));
   assert.ok(await page.locator('#catalog .badge.good').count());
  }
  await page.locator('#support').selectOption('supported');await page.locator('#query').fill('150241');await page.locator('#search').click();
  await page.waitForFunction(()=>document.querySelector('#catalog').textContent.includes('150241'));
  await page.locator('#support').selectOption('consumable');await page.locator('#query').fill('18023000');await page.locator('#search').click();
  await page.waitForFunction(()=>document.querySelector('#catalog').textContent.includes('18023000')&&document.querySelector('#catalog').textContent.includes('消耗品可使用'));
  await page.screenshot({path:path.join(__dirname,'gm_v4_grant_preview.png'),fullPage:true});
  await page.route('**/api/state?*',async route=>{const response=await route.fetch(),data=await response.json();data.live_gm_version=3;await route.fulfill({response,json:data})});
  await page.waitForFunction(()=>document.querySelector('#notice').textContent.includes('下次正常启动'));
  await page.locator('[data-tab="tools"]').click();await page.locator('#currency').selectOption('qingmei_tokens');
  assert.ok(await page.locator('#send-wallet').isDisabled());
  await page.locator('#currency').selectOption('silver');assert.ok(await page.locator('#send-wallet').isEnabled());
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
  await page.setViewportSize({width:760,height:1080});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
  assert.deepEqual(errors,[]);
  console.log('GM v4 browser passed: 33 save summaries, including achievements, companions, Yulingong, social, activity and force state; 13 presets, ten wallets, original caps and v3 gates, wide/narrow layout.');
 }finally{await browser.close()}
})().catch(error=>{console.error(error);process.exitCode=1});
