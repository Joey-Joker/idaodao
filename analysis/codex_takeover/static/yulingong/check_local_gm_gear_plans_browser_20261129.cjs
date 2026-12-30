'use strict';
const {chromium}=require('C:/Users/ADMIN/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const [url,output]=process.argv.slice(2),origin=new URL(url).origin;
assert.equal(new URL(url).hostname,'127.0.0.1');
let token,actor,heldState=null,dropExchange=true;
const posts=[],failures=[],errors=[],dropped=[];
const stage=message=>console.log('[gear-plans-browser] '+message);

(async()=>{
 const context=await chromium.launchPersistentContext(path.join(output,'profile'),{
  channel:'msedge',headless:true,viewport:{width:1400,height:1100},timeout:20000});
 try{
  const page=context.pages()[0]||await context.newPage();
  page.setDefaultTimeout(15000);page.setDefaultNavigationTimeout(15000);
  page.on('pageerror',error=>errors.push(error.stack||error.message));
  page.on('requestfailed',request=>failures.push({url:request.url(),method:request.method(),error:request.failure()?.errorText}));
  async function serverState(){
   const response=await page.request.get(url+'api/state?actor='+actor,{headers:{'X-GM-Token':token},timeout:5000});
   assert.equal(response.status(),200);return response.json();
  }
  async function terminal(requestId){
   const end=Date.now()+15000;
   while(Date.now()<end){
    const data=await serverState(),row=data.history.find(row=>row.id===requestId);
    if(row&&row.state!=='pending'&&data.selected.updated_at>=row.finished)return {data,row};
    await new Promise(resolve=>setTimeout(resolve,40));
   }
   throw Error('Server did not finish request '+requestId);
  }
  await page.route('**/*',async route=>{
   const request=route.request(),target=new URL(request.url());
   if(target.origin!==origin){errors.push('External HTTP request '+target.origin);return route.abort()}
   if(target.pathname==='/favicon.ico')return route.fulfill({status:204,body:''});
   if(target.pathname==='/api/state'&&heldState)return route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(heldState)});
   if(target.pathname!=='/api/command'||request.method()!=='POST')return route.continue();
   const body=request.postDataJSON();posts.push(body);
   assert.ok(['yulingong_gear','yulingong_plans'].includes(body.command.action));
   stage('POST '+body.command.operation+' '+body.request_id);
   if(body.command.action==='yulingong_gear'&&body.command.operation==='exchange'&&body.command.kind==='card'){
    if(dropExchange){
     dropExchange=false;
     try{
      const response=await route.fetch({timeout:15000});assert.equal(response.status(),200,await response.text());
      const saved=await terminal(body.request_id);assert.equal(saved.row.state,'applied');
      dropped.push({request_id:body.request_id,currency:saved.data.selected.yulingong_gear.currency});
     }catch(error){errors.push(error.stack||error.message)}
     return route.abort('failed');
    }
    heldState=null;
   }
   return route.continue();
  });
  await page.goto(url);
  await page.waitForFunction(()=>state?.selected?.online&&state.live_gm_version===7&&state.selected.yulingong_gear&&state.selected.yulingong_plans);
  token=await page.evaluate(()=>GM_TOKEN);actor=await page.evaluate(()=>state.selected.actor_id);
  await page.locator('[data-tab="tools"]').click();
  const gearButton=operation=>page.locator('[data-gear-operation="'+operation+'"]');
  const planButton=operation=>page.locator('[data-plans-operation="'+operation+'"]');
  const selected=()=>page.evaluate(()=>JSON.parse(JSON.stringify(state.selected)));
  async function waitUI(id){
   await page.waitForFunction(id=>{const row=state?.history.find(row=>row.id===id);return row&&row.state!=='pending'&&state.selected.updated_at>=row.finished},id);
   assert.equal(await page.evaluate(id=>state.history.find(row=>row.id===id).state,id),'applied');
   await page.waitForFunction(()=>!document.querySelector('[data-busy]'));
  }
  async function click(button,expected){
   const [response]=await Promise.all([page.waitForResponse(response=>new URL(response.url()).pathname==='/api/command'&&response.request().method()==='POST'),button.click()]);
   assert.equal(response.status(),200,await response.text());const body=response.request().postDataJSON();
   if(expected)assert.deepEqual(body,expected);await waitUI(body.request_id);return body;
  }
  async function exchange(kind,count){
   await page.locator('#yulingong-gear-kind').selectOption(kind);
   await page.locator('#yulingong-gear-count').fill(String(count));
   await page.locator('#yulingong-gear-count').dispatchEvent('change');
   return click(gearButton('exchange'));
  }
  async function plan(number){await page.locator('#yulingong-plan-number').selectOption(String(number))}
  const initial=await selected();
  await page.locator('#yulingong-gear-kind').selectOption('card');
  heldState=await page.evaluate(()=>JSON.parse(JSON.stringify(state)));
  const failed=page.waitForEvent('requestfailed',request=>new URL(request.url()).pathname==='/api/command');
  await gearButton('exchange').click();await failed;
  await page.waitForFunction(()=>failedRequest&&!document.querySelector('[data-busy]'));
  assert.equal(dropped.length,1);assert.equal(dropped[0].currency,initial.yulingong_gear.currency-500);
  const first=posts[0];assert.equal(await page.evaluate(()=>failedRequest.id),first.request_id);
  await click(gearButton('exchange'),first);
  let current=await selected();
  const oldGuids=new Set(initial.yulingong_gear.items.map(item=>item.item_guid));
  const acquired=current.yulingong_gear.items.filter(item=>item.kind==='cards'&&!oldGuids.has(item.item_guid));
  assert.equal(acquired.length,1);const card=acquired[0],guid=card.item_guid;
  assert.equal(typeof guid,'string');assert.ok(BigInt(guid)>BigInt(Number.MAX_SAFE_INTEGER));
  assert.equal(current.yulingong_gear.currency,initial.yulingong_gear.currency-500);
  await page.locator('#yulingong-gear-item').selectOption(guid);
  const polishCount=card.actions.polish.materials_to_max;
  assert.ok(Number.isInteger(polishCount)&&polishCount>0&&polishCount<=9999);
  await exchange('19000',polishCount);
  await page.locator('#yulingong-gear-item').selectOption(guid);
  await page.locator('#yulingong-gear-material').fill(String(polishCount));
  await page.locator('#yulingong-gear-material').dispatchEvent('change');
  const polished=await click(gearButton('polish'));
  assert.deepEqual(polished.command,{action:'yulingong_gear',operation:'polish',item_guid:guid,bag_pos:card.bag_pos,material_count:polishCount});
  current=await selected();let row=current.yulingong_gear.items.find(item=>item.item_guid===guid);
  assert.equal(row.record.level,6);const quenchCount=row.actions.quench.material_count;
  assert.ok(quenchCount>0);await exchange('19699',quenchCount);
  await page.locator('#yulingong-gear-item').selectOption(guid);
  await click(gearButton('quench'));
  current=await selected();row=current.yulingong_gear.items.find(item=>item.item_guid===guid);
  assert.equal(row.record.level,6);assert.equal(row.record.spent_materials['19000'],polishCount);
  assert.equal(row.record.spent_materials['19699'],quenchCount);assert.ok([0,1].includes(row.record.quench));
  await plan(1);await page.locator('#yulingong-plan-mode').selectOption('custom');
  await page.locator('#yulingong-plan-name').fill('网页方案');
  await page.locator('[data-plan-slot="card:'+row.slot+'"]').selectOption(guid);
  const saved=await click(planButton('save'));
  assert.deepEqual(saved.command,{action:'yulingong_plans',operation:'save',plan_slot:1,slots:{['card:'+row.slot]:guid},name:'网页方案'});
  await plan(2);await page.locator('#yulingong-plan-mode').selectOption('custom');
  await page.locator('#yulingong-plan-name').fill('网页空装');
  const empty=await click(planButton('save'));assert.deepEqual(empty.command.slots,{});
  await click(planButton('load'));const emptyPanel=await selected();assert.equal(emptyPanel.yulingong_plans.selected,2);
  await plan(1);await click(planButton('load'));const loaded=await selected();assert.equal(loaded.yulingong_plans.selected,1);
  assert.ok(loaded.yulingong_plans.rating.zhanli>emptyPanel.yulingong_plans.rating.zhanli);
  await page.locator('#yulingong-gear-item').selectOption(guid);assert.ok(await gearButton('decompose').isDisabled());
  const rejectedId=await page.evaluate(()=>crypto.randomUUID().replaceAll('-',''));
  const probe={actor_id:actor,request_id:rejectedId,command:{action:'yulingong_gear',operation:'decompose',item_guid:guid,bag_pos:card.bag_pos}};
  const rejection=await page.request.post(url+'api/command',{headers:{'X-GM-Token':token,'Origin':origin},data:probe});
  assert.equal(rejection.status(),200);const rejected=await terminal(rejectedId);assert.equal(rejected.row.state,'error');
  assert.equal(rejected.data.selected.yulingong_gear.currency,loaded.yulingong_gear.currency);
  await page.locator('#yulingong-plan-name').fill('网页常用');await click(planButton('rename'));
  await click(planButton('share'));assert.match(await page.locator('#yulingong-plans-share').innerText(),/只读分享/);
  await plan(2);await click(planButton('delete'));await plan(1);
  const final=await selected();assert.equal(final.yulingong_plans.entries['1'].name,'网页常用');
  assert.equal(final.yulingong_plans.entries['2'].saved,false);assert.ok(final.yulingong_plans.shared_snapshot.read_only);
  assert.equal(final.yulingong_gear.currency,initial.yulingong_gear.currency-500-20*polishCount-10*quenchCount);
  await page.reload();await page.waitForFunction(()=>state?.selected?.yulingong_plans?.selected===1);
  await page.locator('[data-tab="tools"]').click();const reloaded=await selected();
  assert.deepEqual(reloaded.yulingong_gear,final.yulingong_gear);assert.deepEqual(reloaded.yulingong_plans,final.yulingong_plans);
  assert.equal(posts.length,13);assert.equal(new Set(posts.map(post=>post.request_id)).size,12);assert.deepEqual(posts[0],posts[1]);
  assert.deepEqual(errors,[]);const commandFailures=failures.filter(row=>new URL(row.url).pathname==='/api/command');
  assert.equal(commandFailures.length,1);assert.ok(failures.every(row=>row===commandFailures[0]||row.error==='net::ERR_ABORTED'),JSON.stringify(failures));
  await page.locator('#yulingong-plans-controls').screenshot({path:path.join(output,'gear_plans_final.png')});
  fs.writeFileSync(path.join(output,'browser_result.json'),JSON.stringify({status:'passed',item_guid:guid,bag_pos:card.bag_pos,
   posts,dropped,failures,errors,rejected_request_id:rejectedId,polish_count:polishCount,quench_count:quenchCount,
   initial_currency:initial.yulingong_gear.currency,final_currency:final.yulingong_gear.currency,
   empty_rating:emptyPanel.yulingong_plans.rating,loaded_rating:loaded.yulingong_plans.rating,
   final_gear:final.yulingong_gear,final_plans:final.yulingong_plans,reload_restored_state:true},null,2));
  stage('exchange/polish/quench/plans/protection/retry/reload passed');
 }finally{await context.close()}
})().catch(error=>{console.error(error);process.exitCode=1});
