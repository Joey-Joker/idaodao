'use strict';
const {chromium}=require('C:/Users/ADMIN/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const [url,output,guid]=process.argv.slice(2);
const started=Date.now();
const stage=message=>console.log('[gm-retry +'+(Date.now()-started)+'ms] '+message);

(async()=>{
 const origin=new URL(url).origin;
 assert.equal(new URL(url).hostname,'127.0.0.1');
 const posts=[],dropped=[],requestFailures=[],pageErrors=[],consoleErrors=[],routeErrors=[];
 const dropOnce=new Set(['yulingong_smelter:smelt','yulingong_fire:forge']);
 let token,actor;
 stage('browser.launch begin');
 const browser=await chromium.launch({channel:'msedge',headless:true,timeout:20000});
 try{
  const page=await browser.newPage({viewport:{width:1280,height:1000}});
  page.setDefaultTimeout(12000);
  page.setDefaultNavigationTimeout(12000);
  page.on('pageerror',error=>pageErrors.push(error.stack||error.message));
  page.on('console',message=>{if(message.type()==='error')consoleErrors.push(message.text())});
  page.on('requestfailed',request=>requestFailures.push({url:request.url(),method:request.method(),
   body:request.method()==='POST'?request.postDataJSON():null,error:request.failure()?.errorText}));

  async function appliedOnServer(requestId){
   const deadline=Date.now()+12000;
   while(Date.now()<deadline){
    const response=await page.request.get(url+'api/state?actor='+actor,{
     headers:{'X-GM-Token':token},timeout:4000});
    assert.equal(response.status(),200);
    const data=await response.json();
    const row=data.history.find(row=>row.id===requestId);
    if(row?.state==='error')throw Error(JSON.stringify(row));
    if(row?.state==='applied'&&data.selected.updated_at>=row.finished)return data;
    await new Promise(resolve=>setTimeout(resolve,50));
   }
   throw Error('Request not applied before ACK loss deadline: '+requestId);
  }

  await page.route('**/*',async route=>{
   const request=route.request(),target=new URL(request.url());
   if(target.origin!==origin){routeErrors.push('External request: '+target.origin);return route.abort()}
   if(target.pathname==='/favicon.ico')return route.fulfill({status:204,body:''});
   if(target.pathname!=='/api/command'||request.method()!=='POST')return route.continue();
   const body=request.postDataJSON();
   posts.push(body);
   const key=body.command.action+':'+body.command.operation;
   stage('POST '+key+' '+body.request_id);
   if(!dropOnce.has(key))return route.continue();
   dropOnce.delete(key);
   try{
    const response=await route.fetch({timeout:12000});
    assert.equal(response.status(),200,await response.text());
    assert.equal((await response.json()).id,body.request_id);
    const committed=await appliedOnServer(body.request_id);
    dropped.push({request_id:body.request_id,command:body.command,
     row:committed.history.find(row=>row.id===body.request_id),
     smelter:committed.selected.yulingong_smelter,fire:committed.selected.yulingong_fire});
    stage('applied and saved; abort ACK '+body.request_id);
   }catch(error){routeErrors.push(error.stack||error.message)}
   await route.abort('failed');
  });

  await page.goto(url);
  await page.waitForFunction(()=>state?.selected?.online&&state.selected.yulingong_smelter);
  token=await page.evaluate(()=>GM_TOKEN);
  actor=await page.evaluate(()=>state.selected.actor_id);
  await page.locator('[data-tab="tools"]').click();
  await page.locator('#yulingong-smelter-item').selectOption(guid);
  const panel=()=>page.evaluate(()=>state.selected.yulingong_smelter);
  const fire=()=>page.evaluate(()=>state.selected.yulingong_fire);

  async function waitUI(requestId){
   await page.waitForFunction(id=>{
    const row=state?.history.find(row=>row.id===id);
    return row&&row.state!=='pending'&&(row.state==='error'||state.selected.updated_at>=row.finished);
   },requestId);
   const row=await page.evaluate(id=>state.history.find(row=>row.id===id),requestId);
   assert.equal(row.state,'applied',JSON.stringify(row));
   await page.waitForFunction(()=>!document.querySelector('[data-busy]'));
  }

  async function clickAcknowledged(selector,expected){
   const [response]=await Promise.all([
    page.waitForResponse(response=>new URL(response.url()).pathname==='/api/command'&&response.request().method()==='POST'),
    page.locator(selector).click()
   ]);
   assert.equal(response.status(),200,await response.text());
   const body=response.request().postDataJSON();
   if(expected)assert.deepEqual(body,expected);
   await waitUI(body.request_id);
   assert.equal(await page.evaluate(()=>failedRequest),null);
   return body;
  }

  async function loseAndRetry(selector,key){
   const begin=posts.length;
   const failure=page.waitForEvent('requestfailed',request=>
    new URL(request.url()).pathname==='/api/command'&&request.method()==='POST');
   await page.locator(selector).click();
   await failure;
   await page.waitForFunction(()=>!document.querySelector('[data-busy]')&&
    document.querySelector('#toast').textContent.includes('重试将复用请求编号'));
   assert.deepEqual(routeErrors,[]);
   assert.equal(posts.length,begin+1);
   const first=posts[begin];
   assert.equal(first.command.action+':'+first.command.operation,key);
   assert.match(first.request_id,/^[0-9a-f]{32}$/);
   assert.equal(await page.evaluate(()=>failedRequest.id),first.request_id);
   await waitUI(first.request_id);
   const before={smelter:await panel(),fire:await fire()};
   assert.ok(await page.locator(selector).isEnabled());
   await clickAcknowledged(selector,first);
   assert.equal(posts.length,begin+2);
   assert.deepEqual(posts[begin+1],first);
   assert.deepEqual({smelter:await panel(),fire:await fire()},before);
   stage('same request_id retried once; UI unchanged '+first.request_id);
   return before;
  }

  const initial=await panel();
  assert.equal(initial.currency,5000);
  assert.equal(initial.pending,null);
  await page.locator('#yulingong-smelter-mode').selectOption('4');
  await page.locator('#yulingong-smelter-attr').selectOption('21011');
  const once=await loseAndRetry('#yulingong-smelter-smelt','yulingong_smelter:smelt');
  assert.equal(once.smelter.currency,4800);
  assert.equal(once.smelter.pending.guid,guid);
  assert.equal(once.smelter.pending.target_attr,21011);
  assert.deepEqual(once.smelter.items.find(item=>item.guid===guid).attributes,{});
  await page.locator('#yulingong-smelter-controls').screenshot({path:path.join(output,'smelter_retry_pending.png')});
  await clickAcknowledged('#yulingong-smelter-keep');
  assert.equal((await panel()).pending,null);
  assert.equal((await panel()).items.find(item=>item.guid===guid).attributes['21011'],once.smelter.pending.value);
  await page.locator('#yulingong-smelter-controls').screenshot({path:path.join(output,'smelter_saved.png')});

  for(const operation of ['start','heat','heat'])await clickAcknowledged('[data-fire-operation="'+operation+'"]');
  const beforeForge=await fire();
  assert.equal(beforeForge.temp,860);
  assert.equal(beforeForge.iron,2);
  assert.equal(beforeForge.quality,0);
  const forged=await loseAndRetry('[data-fire-operation="forge"]','yulingong_fire:forge');
  assert.equal(forged.fire.temp,710);
  assert.equal(forged.fire.iron,1);
  assert.equal(forged.fire.quality,20);
  assert.match(await page.locator('#yulingong-fire-status').innerText(),/品质 20\/100 · 铁料 1/);
  await page.locator('#yulingong-fire-controls').screenshot({path:path.join(output,'fire_retry_saved.png')});

  const saved={smelter:await panel(),fire:await fire()};
  await page.reload();
  await page.waitForFunction(()=>state?.selected?.online&&state.selected.yulingong_fire?.quality===20);
  await page.locator('[data-tab="tools"]').click();
  assert.deepEqual({smelter:await panel(),fire:await fire()},saved);
  assert.equal(posts.length,8);
  assert.equal(new Set(posts.map(row=>row.request_id)).size,6);
  assert.equal(dropped.length,2);
  const commandFailures=requestFailures.filter(row=>new URL(row.url).pathname==='/api/command');
  assert.equal(commandFailures.length,2);
  assert.ok(commandFailures.every(row=>dropped.some(drop=>drop.request_id===row.body?.request_id)));
  assert.ok(requestFailures.every(row=>commandFailures.includes(row)||row.error==='net::ERR_ABORTED'),JSON.stringify(requestFailures));
  assert.deepEqual(routeErrors,[]);
  assert.deepEqual(pageErrors,[]);
  assert.ok(consoleErrors.every(message=>message.includes('net::ERR_FAILED')),JSON.stringify(consoleErrors));
  fs.writeFileSync(path.join(output,'browser_result.json'),JSON.stringify({
   posts,dropped,requestFailures,pageErrors,consoleErrors,routeErrors,selected:saved,
   reload_restored_saved_state:true,retries_per_dropped_request:1},null,2));
  stage('all checks passed');
 }finally{
  stage('browser.close begin');
  await browser.close();
  stage('browser.close complete');
 }
})().catch(error=>{console.error(error);process.exitCode=1});
