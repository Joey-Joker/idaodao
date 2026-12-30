'use strict';
const {chromium}=require('C:/Users/ADMIN/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const [url,output]=process.argv.slice(2),origin=new URL(url).origin;
assert.equal(new URL(url).hostname,'127.0.0.1');
let token,actor,heldState=null,dropClaim=true;
const posts=[],failures=[],errors=[],dropped=[];
const stage=message=>console.log('[season-browser] '+message);

(async()=>{
 const context=await chromium.launchPersistentContext(path.join(output,'profile'),{
  channel:'msedge',headless:true,viewport:{width:1300,height:1000},timeout:20000});
 try{
  const page=context.pages()[0]||await context.newPage();
  page.setDefaultTimeout(15000);page.setDefaultNavigationTimeout(15000);
  page.on('pageerror',error=>errors.push(error.stack||error.message));
  page.on('requestfailed',request=>failures.push({url:request.url(),method:request.method(),error:request.failure()?.errorText}));
  async function serverState(){
   const response=await page.request.get(url+'api/state?actor='+actor,{headers:{'X-GM-Token':token},timeout:5000});
   assert.equal(response.status(),200);return response.json();
  }
  async function applied(requestId){
   const end=Date.now()+15000;
   while(Date.now()<end){
    const data=await serverState(),row=data.history.find(row=>row.id===requestId);
    if(row?.state==='error')throw Error(JSON.stringify(row));
    if(row?.state==='applied'&&data.selected.updated_at>=row.finished)return data;
    await new Promise(resolve=>setTimeout(resolve,40));
   }
   throw Error('Server did not apply request '+requestId);
  }
  await page.route('**/*',async route=>{
   const request=route.request(),target=new URL(request.url());
   if(target.origin!==origin){errors.push('External HTTP request '+target.origin);return route.abort()}
   if(target.pathname==='/favicon.ico')return route.fulfill({status:204,body:''});
   if(target.pathname==='/api/state'&&heldState)return route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(heldState)});
   if(target.pathname!=='/api/command'||request.method()!=='POST')return route.continue();
   const body=request.postDataJSON();posts.push(body);
   assert.equal(body.command.action,'yulingong_season');
   stage('POST '+body.command.operation+' '+body.request_id);
   if(body.command.operation==='claim'&&dropClaim){
    dropClaim=false;
    try{
     const response=await route.fetch({timeout:15000});
     assert.equal(response.status(),200,await response.text());
     const saved=await applied(body.request_id);
     dropped.push({request_id:body.request_id,claimed:saved.selected.yulingong_season.claim.claimed});
    }catch(error){errors.push(error.stack||error.message)}
    return route.abort('failed');
   }
   if(body.command.operation==='claim')heldState=null;
   return route.continue();
  });
  await page.goto(url);
  await page.waitForFunction(()=>state?.selected?.online&&state.live_gm_version===7&&state.selected.yulingong_season?.settle_enabled);
  token=await page.evaluate(()=>GM_TOKEN);actor=await page.evaluate(()=>state.selected.actor_id);
  await page.locator('[data-tab="tools"]').click();
  const button=operation=>page.locator('[data-season-operation="'+operation+'"]');
  const panel=()=>page.evaluate(()=>state.selected.yulingong_season);
  async function waitUI(id){
   await page.waitForFunction(id=>{const row=state?.history.find(row=>row.id===id);return row&&row.state!=='pending'&&(row.state==='error'||state.selected.updated_at>=row.finished)},id);
   assert.equal(await page.evaluate(id=>state.history.find(row=>row.id===id).state,id),'applied');
   await page.waitForFunction(()=>!document.querySelector('[data-busy]'));
  }
  async function click(operation,expected){
   const [response]=await Promise.all([page.waitForResponse(response=>new URL(response.url()).pathname==='/api/command'&&response.request().method()==='POST'),button(operation).click()]);
   assert.equal(response.status(),200,await response.text());
   const body=response.request().postDataJSON();if(expected)assert.deepEqual(body,expected);
   await waitUI(body.request_id);return body;
  }
  const initial=await panel();
  assert.equal(initial.qualification_source,'observed');assert.ok(initial.claim.eligible&&initial.inherit.eligible);
  const rating=await page.evaluate(()=>state.selected.yulingong_plans.rating);
  assert.equal(rating.zhanli,initial.highest_zhanli);assert.equal(rating.basis,'composed-primary-fight');
  assert.ok((await page.locator('#yulingong-season-qualification').innerText()).includes('当前战力 '+BigInt(rating.zhanli).toLocaleString('zh-CN')));
  await click('settle');const frozen=await panel();
  assert.ok(frozen.settled&&frozen.claim_enabled&&frozen.inherit_enabled);
  assert.equal(frozen.highest_level,initial.highest_level);assert.equal(frozen.highest_zhanli,initial.highest_zhanli);
  heldState=await page.evaluate(()=>JSON.parse(JSON.stringify(state)));
  const failed=page.waitForEvent('requestfailed',request=>new URL(request.url()).pathname==='/api/command');
  await button('claim').click();await failed;
  await page.waitForFunction(()=>failedRequest&&!document.querySelector('[data-busy]'));
  assert.equal(dropped.length,1);assert.equal(dropped[0].claimed,true);
  const first=posts[1];assert.equal(await page.evaluate(()=>failedRequest.id),first.request_id);
  assert.ok(await button('claim').isEnabled());
  await click('claim',first);
  assert.equal(await page.evaluate(()=>failedRequest),null);
  assert.ok((await panel()).claim.claimed);assert.ok(await button('claim').isDisabled());
  await click('inherit');const saved=await panel();
  assert.ok(saved.claim.claimed&&saved.inherit.claimed);
  for(const operation of ['settle','claim','inherit'])assert.ok(await button(operation).isDisabled());
  await page.reload();
  await page.waitForFunction(()=>state?.selected?.yulingong_season?.claim.claimed&&state.selected.yulingong_season.inherit.claimed);
  await page.locator('[data-tab="tools"]').click();
  assert.deepEqual(await panel(),saved);
  assert.equal(posts.length,4);assert.equal(new Set(posts.map(row=>row.request_id)).size,3);
  assert.deepEqual(posts[1],posts[2]);assert.deepEqual(errors,[]);
  const commandFailures=failures.filter(row=>new URL(row.url).pathname==='/api/command');
  assert.equal(commandFailures.length,1);
  assert.ok(failures.every(row=>row===commandFailures[0]||row.error==='net::ERR_ABORTED'),JSON.stringify(failures));
  await page.locator('#yulingong-season-controls').screenshot({path:path.join(output,'season_final.png')});
  fs.writeFileSync(path.join(output,'browser_result.json'),JSON.stringify({status:'passed',posts,dropped,failures,errors,
   initial,frozen,final:saved,reload_restored_state:true,network_faults:['claim ACK aborted after actual server apply','state responses held at pre-claim snapshot until identical retry']},null,2));
  stage('freeze, claim, inherit, retry and reload passed');
 }finally{await context.close()}
})().catch(error=>{console.error(error);process.exitCode=1});
