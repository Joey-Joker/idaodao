'use strict';
const {chromium}=require('C:/Users/ADMIN/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const [url,output]=process.argv.slice(2),origin=new URL(url).origin;
assert.equal(new URL(url).hostname,'127.0.0.1');
const report={status:'started',stage:'launch',posts:[],replays:[],errors:[],consoleErrors:[],failures:[],layouts:[]};
let token,actor,heldState=null,dropClaim=true;
const stage=value=>{report.stage=value;console.log('[hunyuan-browser] '+value)};
const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));

(async()=>{
 const context=await chromium.launchPersistentContext(path.join(output,'profile'),{
  channel:'msedge',headless:true,viewport:{width:1300,height:1000},timeout:20000,
  recordHar:{path:path.join(output,'network.har'),content:'omit'}});
 const page=context.pages()[0]||await context.newPage();
 page.setDefaultTimeout(20000);page.setDefaultNavigationTimeout(15000);
 page.on('pageerror',error=>report.errors.push(error.stack||error.message));
 page.on('console',msg=>{if(msg.type()==='error')report.consoleErrors.push(msg.text())});
 page.on('requestfailed',req=>report.failures.push({url:req.url(),method:req.method(),error:req.failure()?.errorText}));
 const panel=()=>page.evaluate(()=>state.selected.yulingong_hunyuan);
 const button=operation=>page.locator('[data-hunyuan-operation="'+operation+'"]');
 async function serverState(){
  const response=await page.request.get(url+'api/state?actor='+actor,{headers:{'X-GM-Token':token},timeout:5000});
  assert.equal(response.status(),200);return response.json();
 }
 async function waitUI(id){
  await page.waitForFunction(id=>{const row=state?.history.find(row=>row.id===id);return row&&row.state!=='pending'&&(row.state==='error'||state.selected.updated_at>=row.finished)},id);
  assert.equal(await page.evaluate(id=>state.history.find(row=>row.id===id).state,id),'applied');
  await page.waitForFunction(()=>!document.querySelector('[data-busy]'));
 }
 async function click(operation,expected){
  const [response]=await Promise.all([page.waitForResponse(res=>new URL(res.url()).pathname==='/api/command'&&res.request().method()==='POST'),button(operation).click()]);
  assert.equal(response.status(),200,await response.text());
  const body=response.request().postDataJSON();
  if(expected)assert.deepEqual(body,expected);
  await waitUI(body.request_id);return body;
 }
 async function layout(name,width,height){
  await page.setViewportSize({width,height});
  const card=page.locator('#yulingong-hunyuan-controls');
  await card.scrollIntoViewIfNeeded();
  const measurement=await page.evaluate(()=>{
   const card=document.querySelector('#yulingong-hunyuan-controls'),bounds=card.getBoundingClientRect();
   return {viewport:innerWidth,document:document.documentElement.scrollWidth,cardWidth:card.clientWidth,cardScroll:card.scrollWidth,
    left:bounds.left,right:bounds.right,controls:[...card.querySelectorAll('select,button')].map(node=>{const r=node.getBoundingClientRect();return {id:node.id||node.dataset.hunyuanOperation,left:r.left,right:r.right}})};
  });
  report.layouts.push({name,width,height,...measurement});
  await card.screenshot({path:path.join(output,name+'.png')});
  await page.screenshot({path:path.join(output,name+'_viewport.png')});
  assert.ok(measurement.document<=width+1,'页面横向溢出: '+JSON.stringify(measurement));
  assert.ok(measurement.cardScroll<=measurement.cardWidth+1,'魂渊卡片内容溢出');
  assert.ok(measurement.left>=-1&&measurement.right<=width+1,'魂渊卡片越出视口');
  assert.ok(measurement.controls.every(row=>row.left>=-1&&row.right<=width+1),'魂渊控件越出视口');
 }
 try{
  await context.tracing.start({screenshots:true,snapshots:true});
  await page.route('**/*',async route=>{
   const req=route.request(),target=new URL(req.url());
   if(target.origin!==origin){report.errors.push('External HTTP '+target.origin);return route.abort()}
   if(target.pathname==='/favicon.ico')return route.fulfill({status:204,body:''});
   if(target.pathname==='/api/state'&&heldState)return route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(heldState)});
   if(target.pathname!=='/api/command'||req.method()!=='POST')return route.continue();
   const body=req.postDataJSON();report.posts.push(body);
   assert.equal(body.command.action,'yulingong_hunyuan');
   stage('POST '+body.command.operation+' '+body.request_id);
   if(body.command.operation==='claim'&&dropClaim){
    dropClaim=false;
    try{
     const response=await route.fetch({timeout:15000});assert.equal(response.status(),200);
     const end=Date.now()+15000;
     while(Date.now()<end){
      const state=await serverState(),row=state.history.find(row=>row.id===body.request_id);
      if(state.selected.yulingong_hunyuan.claimed_layers.includes(1)){
       assert.equal(row.state,'pending');
       report.dropped={request_id:body.request_id,server_claimed:true,sqlite_state:row.state};break;
      }
      await delay(40);
     }
     assert.ok(report.dropped,'未观察到领奖已提交但SQLite ACK尚未提交');
    }catch(error){report.errors.push(error.stack||error.message)}
    return route.abort('failed');
   }
   if(body.command.operation==='claim')heldState=null;
   return route.continue();
  });
  await page.goto(url);
  await page.waitForFunction(()=>state?.selected?.online&&state.live_gm_version>=7&&state.selected.yulingong_hunyuan?.challenge_enabled);
  token=await page.evaluate(()=>GM_TOKEN);actor=await page.evaluate(()=>state.selected.actor_id);
  await page.locator('[data-tab="tools"]').click();
  report.initial=await panel();
  assert.equal(report.initial.highest_layer,0);assert.deepEqual(report.initial.claimed_layers,[]);
  await click('query');
  await page.locator('#yulingong-hunyuan-drop').selectOption('1');
  assert.match(await page.locator('#yulingong-hunyuan-cost').innerText(),/本次体力 15/);
  const challenge=await click('challenge');
  assert.deepEqual(challenge.command,{action:'yulingong_hunyuan',operation:'challenge',layer:1,drop_index:1});
  await page.waitForFunction(()=>state.selected.yulingong_hunyuan.battle?.phase==='active');
  report.loaded=await panel();assert.equal(report.loaded.battle.cleared_waves,0);
  await page.locator('#yulingong-hunyuan-controls').screenshot({path:path.join(output,'active.png')});
  fs.writeFileSync(path.join(output,'battle.request'),'real skills');stage('waiting for ten actual skill kills');
  await page.waitForFunction(()=>state.selected.yulingong_hunyuan.battle?.result==='win',{},{timeout:90000});
  report.victory=await panel();assert.equal(report.victory.battle.cleared_waves,10);
  assert.deepEqual(report.victory.pending_layers,[1]);
  heldState=await page.evaluate(()=>JSON.parse(JSON.stringify(state)));
  const failed=page.waitForEvent('requestfailed',req=>new URL(req.url()).pathname==='/api/command');
  await button('claim').click();await failed;
  await page.waitForFunction(()=>failedRequest&&!document.querySelector('[data-busy]'));
  const first=report.posts.find(row=>row.command.operation==='claim');
  assert.equal(await page.evaluate(()=>failedRequest.id),first.request_id);
  await click('claim',first);
  assert.equal(await page.evaluate(()=>failedRequest),null);
  assert.deepEqual((await panel()).claimed_layers,[1]);
  assert.deepEqual((await panel()).pending_layers,[]);assert.ok(await button('claim').isDisabled());
  const quit=await click('quit');
  await page.waitForFunction(()=>state.selected.yulingong_hunyuan.battle===null&&state.selected.yulingong_hunyuan.challenge_enabled);
  assert.ok(await button('quit').isDisabled());
  fs.writeFileSync(path.join(output,'cold.request'),'reconnect');stage('waiting for cold Coordinator and Store');
  const end=Date.now()+30000;while(!fs.existsSync(path.join(output,'cold.ready'))){assert.ok(Date.now()<end,'cold reconnect timed out');await delay(50)}
  await page.reload();
  await page.waitForFunction(()=>state?.selected?.online&&state.selected.yulingong_hunyuan?.claimed_layers.includes(1)&&state.history.length===0);
  await page.locator('[data-tab="tools"]').click();
  for(const body of [challenge,first,quit]){
   const response=await page.request.post(url+'api/command',{headers:{'X-GM-Token':token,'Content-Type':'application/json'},data:body});
   assert.equal(response.status(),200,await response.text());
   await waitUI(body.request_id);report.replays.push(body);
  }
  report.final=await panel();
  assert.deepEqual(report.final.claimed_layers,[1]);assert.deepEqual(report.final.pending_layers,[]);
  assert.equal(report.final.battle,null);
  assert.ok(await button('claim').isDisabled());assert.ok(await button('quit').isDisabled());
  await layout('wide_1300',1300,1000);await layout('narrow_390',390,844);
  assert.equal(report.posts.length,5);assert.equal(new Set(report.posts.map(row=>row.request_id)).size,4);
  assert.deepEqual(report.posts[2],report.posts[3]);assert.deepEqual(report.errors,[]);
  const commandFailures=report.failures.filter(row=>new URL(row.url).pathname==='/api/command');
  assert.equal(commandFailures.length,1);
  assert.ok(report.failures.every(row=>row===commandFailures[0]||row.error==='net::ERR_ABORTED'),JSON.stringify(report.failures));
  assert.ok(report.consoleErrors.every(text=>text.includes('net::ERR_FAILED')),JSON.stringify(report.consoleErrors));
  report.status='passed';stage('done');
 }catch(error){report.status='failed';report.error=error.stack||error.message;await page.screenshot({path:path.join(output,'failure.png')}).catch(()=>{});throw error}
 finally{
  fs.writeFileSync(path.join(output,'browser_result.json'),JSON.stringify(report,null,2));
  await context.tracing.stop({path:path.join(output,'trace.zip')});await context.close();
 }
})().catch(error=>{console.error(error);process.exitCode=1});
