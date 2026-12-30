// Headless UI checks: read real role/catalog data; intercept mutation requests.
const {chromium}=require('C:/Users/ADMIN/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const assert=require('node:assert/strict');
const path=require('node:path');
(async()=>{
  const browser=await chromium.launch({channel:'msedge',headless:true});
  try{
    const page=await browser.newPage({viewport:{width:1440,height:1080}});
    const errors=[];page.on('pageerror',e=>errors.push(e.message));
    const response=await page.goto('http://127.0.0.1:19490/');assert.equal(response.status(),200);
    await page.locator('#roles .role').first().waitFor();
    await page.waitForFunction(()=>document.querySelector('#character-title').textContent!=='角色管理');
    assert.ok(await page.locator('#roles .role').count());
    await page.locator('#query').fill('2220250');await page.locator('#search').click();
    await page.waitForFunction(()=>document.querySelector('#catalog-total').textContent.startsWith('1 '));
    assert.match(await page.locator('#catalog').innerText(),/特制山药粥/);
    await page.locator('#catalog tr').first().click();
    await page.locator('#count').fill('12');await page.locator('#bound').selectOption('1');
    let sent=null;
    await page.route('**/api/command',async route=>{
      sent=route.request().postDataJSON();
      await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({id:sent.request_id})});
    });
    await page.locator('#send-grant').click();
    await page.waitForFunction(()=>document.querySelector('#toast').textContent.includes('已提交给'));
    assert.deepEqual(sent.command,{action:'grant',template_id:2220250,count:12,bound:1});
    assert.match(sent.actor_id,/^\d+$/);assert.match(sent.request_id,/^[a-f0-9]{32}$/);
    for(const tab of ['bag','tools','logs']){
      await page.locator(`[data-tab="${tab}"]`).click();
      assert.ok(await page.locator(`#${tab}`).isVisible());
    }
    await page.locator('[data-tab="bag"]').click();assert.equal(await page.locator('#bag-grid .slot').count(),32);
    await page.locator('[data-tab="grant"]').click();
    await page.screenshot({path:path.join(__dirname,'gm_panel_preview.png'),fullPage:true});
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
    await page.locator('#query').fill('1410008');await page.locator('#search').click();
    await page.waitForFunction(()=>document.querySelector('#catalog').textContent.includes('1410008')&&document.querySelector('#catalog').textContent.includes('固定礼包可开'));
    assert.match(await page.locator('#catalog').innerText(),/陨焰之盒/);
    await page.setViewportSize({width:760,height:1080});
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
    assert.deepEqual(errors,[]);
    console.log('UI passed: real roles/catalog search, fixed-gift support badge, grant payload (intercepted; no save changes), 32 slots, all tabs, desktop/mobile layout, no JS errors.');
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
