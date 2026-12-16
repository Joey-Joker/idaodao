const {chromium}=require('C:/Users/ADMIN/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const assert=require('node:assert/strict'),path=require('node:path');
(async()=>{
 const browser=await chromium.launch({channel:'msedge',headless:true});
 try{
  const page=await browser.newPage({viewport:{width:1280,height:960}}),errors=[];
  page.on('pageerror',error=>errors.push(error.message));
  await page.goto(process.argv[2]);
  await page.waitForFunction(()=>document.querySelector('#character-title').textContent==='离火本地控件验收');
  await page.locator('[data-tab="tools"]').click();
  const controls=page.locator('#yulingong-fire-controls');
  await controls.scrollIntoViewIfNeeded();
  assert.equal(await controls.locator('button').count(),4);
  assert.match(await controls.innerText(),/本地离线规则/);
  assert.ok(await controls.locator('[data-fire-operation="heat"]').isDisabled());
  for(const operation of ['start','heat','cool','forge']){
   const button=controls.locator('[data-fire-operation="'+operation+'"]');
   const [response]=await Promise.all([page.waitForResponse(r=>r.url().endsWith('/api/command')&&r.request().method()==='POST'),button.click()]);
   assert.equal(response.status(),200,await response.text());
   const submitted=response.request().postDataJSON();
   assert.deepEqual(submitted.command,{action:'yulingong_fire',operation,instance_id:'9007199254740993'});
   assert.match(submitted.request_id,/^[0-9a-f]{32}$/);
   await page.waitForFunction(()=>!document.querySelector('[data-fire-operation="start"]').dataset.busy);
  }
  await controls.screenshot({path:path.join(__dirname,'local_fire_controls_20261128.png')});
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
  await page.setViewportSize({width:760,height:960});
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
  assert.deepEqual(errors,[]);
  console.log('Real GM page: four operations, payloads, pending state, responsive layout and JS checks passed.');
 }finally{await browser.close()}
})().catch(error=>{console.error(error);process.exitCode=1});
