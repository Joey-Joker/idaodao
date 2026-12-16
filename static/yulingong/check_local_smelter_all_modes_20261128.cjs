'use strict';
const {chromium}=require('C:/Users/ADMIN/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const [url,output,guid,position]=process.argv.slice(2);
const modes={1:'火灵石 · 普通',5:'木灵石 · 普通',2:'土灵石 · 淬炼',4:'水灵石 · 定向',3:'金灵石 · 配平'};
const costs={1:100,5:100,2:300,4:200,3:200};

(async()=>{
 const base=new URL(url);
 assert.equal(base.hostname,'127.0.0.1');assert.equal(base.protocol,'http:');
 assert.ok(/^\d+$/.test(guid)&&BigInt(guid)>BigInt(Number.MAX_SAFE_INTEGER));
 assert.ok(output);assert.ok(Number.isInteger(Number(position)));
 const result={passed:false,commands:[],steps:[],screenshots:[],errors:[]};
 const save=()=>fs.writeFileSync(path.join(output,'browser_result.json'),JSON.stringify(result,null,2));
 let browser,context,page;
 save();
 try{
  browser=await chromium.launch({channel:'msedge',headless:true});
  context=await browser.newContext({viewport:{width:1360,height:1100},recordHar:{path:path.join(output,'http.har'),content:'embed'}});
  await context.tracing.start({screenshots:true,snapshots:true});
  page=await context.newPage();page.setDefaultTimeout(15000);
  page.on('pageerror',error=>result.errors.push(error.message));
  page.on('console',message=>{if(message.type()==='error')result.errors.push(message.text())});
  await page.route('**/*',route=>{
   const requested=new URL(route.request().url());
   if(requested.origin!==base.origin){result.errors.push('external request: '+requested.href);return route.abort()}
   if(requested.pathname==='/favicon.ico')return route.fulfill({status:204,body:''});
   return route.continue();
  });
  await page.goto(url);
  await page.waitForFunction(()=>state?.selected?.online&&state.selected.yulingong_smelter);
  await page.locator('[data-tab="tools"]').click();
  const card=page.locator('#yulingong-smelter-controls');
  const panel=()=>page.evaluate(()=>state.selected.yulingong_smelter);
  const item=async()=>{const value=(await panel()).items.find(row=>row.guid===guid);assert.ok(value);return value};
  const button=operation=>card.locator('[data-smelter-operation="'+operation+'"]');
  await card.locator('#yulingong-smelter-item').selectOption(guid);
  const initial=await panel();
  assert.equal(initial.currency,20000);assert.equal(initial.pending,null);
  assert.deepEqual((await item()).attributes,{});assert.equal((await item()).template_id,4030111);
  assert.equal((await item()).bag_pos,Number(position));
  assert.deepEqual(await card.locator('#yulingong-smelter-mode option').allTextContents(),[1,5,2,4,3].map(mode=>modes[mode]));
  assert.ok(!/wire|普通1[/]5|1[/]5各/.test(await card.innerText()));

  async function capture(label,width=1360){
   await page.setViewportSize({width,height:1100});await card.scrollIntoViewIfNeeded();
   const target=path.join(output,label+'.png');await card.screenshot({path:target});
   result.screenshots.push(target);save();
  }

  async function click(operation){
   const before=await panel(),beforeItem=await item();
   const selectedMode=Number(await card.locator('#yulingong-smelter-mode').inputValue());
   const attr=Number(await card.locator('#yulingong-smelter-attr').inputValue());
   const expected={action:'yulingong_smelter',operation,item_guid:guid,bag_pos:Number(position)};
   if(operation==='smelt')Object.assign(expected,{forge_type:selectedMode,target_attr:selectedMode===4?attr:0});
   assert.ok(await button(operation).isEnabled(),operation+' should be available');
   const [response]=await Promise.all([
    page.waitForResponse(response=>new URL(response.url()).pathname==='/api/command'&&response.request().method()==='POST'),
    button(operation).click()]);
   const submitted=response.request().postDataJSON();result.commands.push(submitted);save();
   assert.equal(response.status(),200,await response.text());
   assert.deepEqual(submitted.command,expected);assert.equal(typeof submitted.command.item_guid,'string');
   assert.match(submitted.request_id,/^[0-9a-f]{32}$/);
   assert.equal((await response.json()).id,submitted.request_id);
   const receipt=await page.waitForFunction(id=>{
    const row=state?.history.find(row=>row.id===id);
    return row&&row.state!=='pending'&&(row.state==='error'||state.selected.updated_at>=row.finished)?row:false;
   },submitted.request_id,{polling:100,timeout:20000});
   const row=await receipt.jsonValue();await receipt.dispose();
   assert.equal(row.state,'applied',JSON.stringify(row));
   await page.waitForFunction(()=>!document.querySelector('[data-busy]'));
   const after=await panel(),afterItem=await item();
   assert.equal(after.currency,before.currency-(operation==='smelt'?costs[selectedMode]:0));
   if(operation==='smelt'){
    assert.deepEqual(afterItem.attributes,beforeItem.attributes,'candidate must not activate before keep');
    if(after.pending){
     assert.equal(after.pending.guid,guid);assert.equal(after.pending.bag_pos,Number(position));
     assert.equal(after.pending.forge_type,selectedMode);
     if(selectedMode===3){
      assert.ok(Object.keys(beforeItem.attributes).length>=2);
      assert.deepEqual(Object.keys(after.pending.attributes).sort(),Object.keys(beforeItem.attributes).sort());
      assert.equal(Object.values(after.pending.attributes).reduce((a,b)=>a+b,0),Object.values(beforeItem.attributes).reduce((a,b)=>a+b,0));
      assert.ok(Object.values(after.pending.attributes).every(value=>Number.isInteger(value)&&value>=1&&value<=7));
     }else if(selectedMode===4){
      assert.equal(after.pending.target_attr,attr);
      const label=beforeItem.options.find(option=>option.AttrID===attr).AttrName;
      assert.ok((await card.locator('#yulingong-smelter-pending').innerText()).includes(label));
     }else if(selectedMode===2){
      const target=Object.entries(beforeItem.attributes).filter(([,value])=>value<7).sort((a,b)=>a[1]-b[1]||Number(a[0])-Number(b[0]))[0];
      assert.equal(after.pending.target_attr,Number(target[0]));
      assert.equal(after.pending.value,target[1]+1,'fresh local furnace adds one tier on successful quench');
     }else{
      assert.ok(beforeItem.options.some(option=>option.AttrID===after.pending.target_attr));
      assert.ok(Number.isInteger(after.pending.value)&&after.pending.value>=1&&after.pending.value<=2);
     }
     assert.ok((await card.locator('#yulingong-smelter-pending').innerText()).includes(modes[selectedMode]));
    }else{assert.equal(selectedMode,2);assert.match(row.result.message,/淬炼未成功/)}
   }else{
    assert.equal(after.pending,null);assert.equal(await card.locator('#yulingong-smelter-pending').innerText(),'待选：无');
    const pending=before.pending;assert.ok(pending);
    const expectedAttrs=operation==='discard'?beforeItem.attributes:pending.forge_type===3?pending.attributes:{...beforeItem.attributes,[pending.target_attr]:pending.value};
    assert.deepEqual(afterItem.attributes,expectedAttrs);
   }
   result.steps.push({request_id:submitted.request_id,operation,mode:operation==='smelt'?selectedMode:before.pending.forge_type,
    currency_before:before.currency,currency_after:after.currency,saved_before:beforeItem.attributes,saved_after:afterItem.attributes,pending:after.pending,receipt:row});
   save();console.log('Applied '+operation+' '+(operation==='smelt'?selectedMode:before.pending.forge_type)+'; balance='+after.currency);
   return {before,after};
  }

  async function select(mode,attr){
   await card.locator('#yulingong-smelter-mode').selectOption(String(mode));
   if(mode===4)await card.locator('#yulingong-smelter-attr').selectOption(String(attr));
   assert.equal(await card.locator('#yulingong-smelter-attr').isEnabled(),mode===4);
   assert.ok((await card.locator('#yulingong-smelter-price').innerText()).startsWith('本地本次费用：'+costs[mode]+'飞羽币'));
  }

  await capture('01_initial_empty_forge');
  for(const mode of [1,5]){
   await select(mode);await click('smelt');await capture('02_mode_'+mode+'_candidate');await click('keep');
  }
  // 配平所需属性也经真实网页定向生成并保留，不注入旁表。
  for(const attr of [21011,21211]){
   await select(4,attr);await click('smelt');await capture('03_directed_'+attr);await click('keep');
  }
  await select(2);
  let quenched=false;
  for(let attempt=1;attempt<=12;attempt++){
   const transition=await click('smelt');
   if(transition.after.pending){await capture('04_quench_success');await click('keep');quenched=true;break}
   await capture('04_quench_paid_failure_'+attempt);
  }
  assert.ok(quenched,'no successful quench in 12 real paid attempts; preserved actual results');
  await select(3);await click('smelt');await capture('05_balance_full_candidate');
  // 刷新网页，候选必须来自HTTP快照而不是页面内存。
  const candidate=(await panel()).pending;
  await page.reload();await page.waitForFunction(()=>state?.selected?.online&&state.selected.yulingong_smelter?.pending);
  await page.locator('[data-tab="tools"]').click();
  assert.deepEqual((await panel()).pending,candidate);
  await capture('06_balance_after_page_reload');await click('keep');
  await capture('07_balance_saved');
  for(const mode of [5,3]){
   await select(mode);await click('smelt');const before=await item();
   await capture('08_discard_mode_'+mode+'_candidate');await click('discard');
   assert.deepEqual((await item()).attributes,before.attributes);
  }
  await capture('09_final_wide');await capture('10_final_narrow',760);
  assert.equal((await panel()).pending,null);
  for(const mode of [1,5,2,4,3]){
   assert.ok(result.steps.some(step=>step.operation==='smelt'&&step.mode===mode&&step.pending));
   assert.ok(result.steps.some(step=>step.operation==='keep'&&step.mode===mode));
  }
  assert.equal(new Set(result.commands.map(command=>command.request_id)).size,result.commands.length);
  assert.deepEqual(result.errors,[]);
  result.passed=true;result.final_panel=await panel();save();
  console.log('All five modes verified through webpage / HTTP / LiveGM / Store; no mock command executor.');
 }catch(error){
  result.error=error.stack||String(error);save();
  if(page)await page.screenshot({path:path.join(output,'failure.png'),fullPage:true}).catch(screenshotError=>console.error(screenshotError));
  throw error;
 }finally{
  if(context){await context.tracing.stop({path:path.join(output,'browser_trace.zip')});await context.close()}
  if(browser)await browser.close();
 }
})().catch(error=>{console.error(error);process.exitCode=1});
