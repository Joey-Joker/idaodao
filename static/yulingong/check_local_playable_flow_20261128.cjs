'use strict';
const {chromium}=require('C:/Users/ADMIN/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const [url,output,guid,fireEnabled]=process.argv.slice(2);
(async()=>{
 const browser=await chromium.launch({channel:'msedge',headless:true});
 const page=await browser.newPage({viewport:{width:1360,height:1100}}),errors=[],commands=[];
 await page.context().tracing.start({screenshots:true,snapshots:true});
 page.on('pageerror',error=>errors.push(error.message));
 try{
  await page.goto(url);
  await page.waitForFunction(()=>state?.selected?.online&&state.selected.yulingong_smelter);
  await page.locator('[data-tab="tools"]').click();
  await page.locator('#yulingong-smelter-item').selectOption(guid);
  const panel=()=>page.evaluate(()=>state.selected.yulingong_smelter);
  const item=async()=>((await panel()).items.find(item=>item.guid===guid));
  async function click(selector){
   const [response]=await Promise.all([
    page.waitForResponse(r=>r.url().endsWith('/api/command')&&r.request().method()==='POST'),
    page.locator(selector).click()]);
   assert.equal(response.status(),200,await response.text());
   const submitted=response.request().postDataJSON();
   commands.push(submitted);
   const receipt=await page.waitForFunction(id=>{const row=state?.history.find(row=>row.id===id);return row&&row.state!=='pending'&&(row.state==='error'||state.selected.updated_at>=row.finished)?JSON.stringify(row):false},submitted.request_id,{polling:100,timeout:20000});
   const row=JSON.parse(await receipt.jsonValue());
   await receipt.dispose();
   assert.equal(row.state,'applied',JSON.stringify(row));
   await page.waitForFunction(()=>!document.querySelector('[data-busy]'));
   console.log(JSON.stringify({request_id:submitted.request_id,command:submitted.command,state:row.state}));
   return submitted;
  }
  for(const attr of ['21011','21211']){
   await page.locator('#yulingong-smelter-mode').selectOption('4');
   await page.locator('#yulingong-smelter-attr').selectOption(attr);
   const before=await item();
   const submitted=await click('#yulingong-smelter-smelt');
   assert.equal(submitted.command.target_attr,Number(attr));
   const pending=(await panel()).pending;
   assert.equal(pending.guid,guid);assert.equal(pending.target_attr,Number(attr));
   assert.deepEqual((await item()).attributes,before.attributes);
   const name=before.options.find(option=>option.AttrID===Number(attr)).AttrName;
   assert.ok((await page.locator('#yulingong-smelter-pending').innerText()).includes(name));
   if(attr==='21011')await page.locator('#yulingong-smelter-controls').screenshot({path:path.join(output,'smelter_pending.png')});
   await click('#yulingong-smelter-keep');
   assert.equal((await panel()).pending,null);
   assert.equal((await item()).attributes[attr],pending.value);
   assert.ok((await page.locator('#yulingong-smelter-saved').innerText()).includes(name));
   assert.equal(await page.locator('#yulingong-smelter-pending').innerText(),'待选：无');
  }
  await page.locator('#yulingong-smelter-mode').selectOption('3');
  const saved=await item();
  await click('#yulingong-smelter-smelt');
  const pending=(await panel()).pending;
  assert.equal(pending.forge_type,3);
  assert.deepEqual(Object.keys(pending.attributes).sort(),Object.keys(saved.attributes).sort());
  assert.equal(Object.values(pending.attributes).reduce((a,b)=>a+b,0),Object.values(saved.attributes).reduce((a,b)=>a+b,0));
  assert.deepEqual((await item()).attributes,saved.attributes);
  assert.match(await page.locator('#yulingong-smelter-pending').innerText(),/金灵石/);
  await click('#yulingong-smelter-keep');
  assert.deepEqual((await item()).attributes,pending.attributes);
  assert.equal((await panel()).pending,null);assert.equal((await panel()).currency,4400);
  await page.locator('#yulingong-smelter-controls').screenshot({path:path.join(output,'smelter_saved.png')});
  if(Number(fireEnabled)>=3){
   const fire=()=>page.evaluate(()=>state.selected.yulingong_fire);
   assert.equal((await fire()).iron,Number(fireEnabled));
   for(const operation of ['start','heat','cool'])await click('[data-fire-operation="'+operation+'"]');
   for(let round=0;round<5;round++){
    for(let heat=0;heat<3&&(await fire()).temp<830;heat++)await click('[data-fire-operation="heat"]');
    assert.ok((await fire()).temp>=830);
    await click('[data-fire-operation="forge"]');
    assert.equal((await fire()).quality,(round+1)*20);
   }
   assert.equal((await fire()).phase,'complete');
   assert.equal((await fire()).instance_phase,'complete');
   assert.match(await page.locator('#yulingong-fire-status').innerText(),/品质 100\/100/);
   await page.locator('#yulingong-fire-controls').screenshot({path:path.join(output,'fire_complete.png')});
  }
  assert.deepEqual(errors,[]);
  fs.writeFileSync(path.join(output,'browser_result.json'),JSON.stringify({commands,errors,smelter:await panel(),fireCompleted:Number(fireEnabled)>=3},null,2));
  console.log('Real webpage → HTTP → applied LiveGM → saved state verified.');
 }catch(error){
  await page.screenshot({path:path.join(output,'failure.png'),fullPage:true});
  throw error;
 }finally{await page.context().tracing.stop({path:path.join(output,'browser_trace.zip')});await browser.close()}
})().catch(error=>{console.error(error);process.exitCode=1});
