const {chromium}=require('C:/Users/ADMIN/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const assert=require('node:assert/strict');
const path=require('node:path');

(async()=>{
 const started=Date.now();
 const stage=message=>console.error('[smelter +'+(Date.now()-started)+'ms] '+message);
 const base=new URL(process.argv[2]);
 assert.equal(base.hostname,'127.0.0.1');
 assert.equal(base.protocol,'http:');
 const artifactDir=process.argv[3];
 assert.ok(artifactDir,'Python harness must supply a temporary screenshot directory');
 const guid='9007199254740993',errors=[],submissions=[],screenshots=[],layouts=[];
 const modes={1:'火灵石 · 普通',5:'木灵石 · 普通',2:'土灵石 · 淬炼',4:'水灵石 · 定向',3:'金灵石 · 配平'};
 const costs={1:100,5:100,2:300,4:200,3:200};
 stage('browser.launch begin');
 const browser=await chromium.launch({channel:'msedge',headless:true});
 stage('browser.launch complete');
 try{
  const page=await browser.newPage({viewport:{width:1280,height:960}});
  page.setDefaultTimeout(12000);
  page.on('pageerror',error=>errors.push('pageerror: '+error.message));
  page.on('console',message=>{if(message.type()==='error')errors.push('console: '+message.text())});
  await page.route('**/*',route=>{
   const url=new URL(route.request().url());
   if(url.origin!==base.origin){errors.push('Unexpected external request: '+url.origin);return route.abort()}
   if(url.pathname==='/favicon.ico')return route.fulfill({status:204,body:''});
   return route.continue();
  });
  stage('page.goto begin');
  await page.goto(base.href);
  await page.waitForFunction(()=>document.querySelector('#character-title').textContent==='冶炼本地控件验收');
  await page.locator('[data-tab="tools"]').click();
  const card=page.locator('#yulingong-smelter-controls');
  const item=card.locator('#yulingong-smelter-item');
  const mode=card.locator('#yulingong-smelter-mode');
  const attr=card.locator('#yulingong-smelter-attr');
  const saved=card.locator('#yulingong-smelter-saved');
  const pending=card.locator('#yulingong-smelter-pending');
  const button=operation=>card.locator('[data-smelter-operation="'+operation+'"]');
  const savedText='已保存 · GUID '+guid+'：本地属性：2档 · 属性21211：3档';
  await card.scrollIntoViewIfNeeded();
  assert.match(await card.innerText(),/【本地规则】/);
  assert.equal(await card.locator('button').count(),3);
  assert.equal(await item.inputValue(),guid);
  assert.match(await item.locator('option:checked').innerText(),/测试战牌 · 格4/);
  assert.deepEqual(await mode.locator('option').evaluateAll(nodes=>nodes.map(node=>Number(node.value))),[1,5,2,4,3]);
  assert.equal(await attr.inputValue(),'21011');
  assert.match(await attr.locator('option:checked').innerText(),/本地属性 · 已保存2档/);
  assert.equal(await saved.innerText(),savedText);
  assert.equal(await pending.innerText(),'待选：无');
  assert.ok(await button('keep').isDisabled());
  assert.ok(await button('discard').isDisabled());
  const status=(await card.locator('#yulingong-smelter-status').innerText()).replace(/[,，\s]/g,'');
  assert.match(status,/炉等级4·积分1890·飞羽币10000/);
  stage('initial controls checked');

  async function submit(operation,forgeType){
   stage('submit '+operation+' mode '+forgeType+' begin');
   const expected={action:'yulingong_smelter',operation,item_guid:guid,bag_pos:3};
   if(operation==='smelt'){expected.forge_type=forgeType;expected.target_attr=forgeType===4?21011:0}
   assert.ok(await button(operation).isEnabled());
   const [response]=await Promise.all([
    page.waitForResponse(r=>new URL(r.url()).pathname==='/api/command'&&r.request().method()==='POST'),
    button(operation).click()
   ]);
   assert.equal(response.status(),200,await response.text());
   const submitted=response.request().postDataJSON();
   assert.deepEqual(Object.keys(submitted).sort(),['actor_id','command','request_id']);
   assert.equal(submitted.actor_id,'9000001');
   assert.deepEqual(submitted.command,expected);
   assert.equal(typeof submitted.command.item_guid,'string');
   assert.match(submitted.request_id,/^[0-9a-f]{32}$/);
   assert.ok(!submissions.some(row=>row.request_id===submitted.request_id));
   assert.equal((await response.json()).id,submitted.request_id);
   submissions.push(submitted);
   stage('submit '+operation+' response accepted; waiting for UI');
   await page.waitForFunction(()=>!Array.from(document.querySelectorAll('[data-smelter-operation]')).some(node=>node.dataset.busy));
   const candidate=forgeType===3?'本地属性：1档 · 属性21211：4档':'本地属性：'+({1:5,5:6,2:4,4:7}[forgeType])+'档';
   const text=operation==='smelt'?'待选 · GUID '+guid+' · 格4 · '+modes[forgeType]+'：'+candidate:'待选：无';
   await page.waitForFunction(expected=>document.querySelector('#yulingong-smelter-pending').textContent===expected,text);
   assert.equal(await saved.innerText(),savedText);
   assert.equal(await pending.innerText(),text);
   assert.equal(await button('keep').isDisabled(),operation!=='smelt');
   assert.equal(await button('discard').isDisabled(),operation!=='smelt');
   stage('submit '+operation+' UI checked');
  }

  async function capture(label,width){
   stage('capture '+label+' begin');
   await page.setViewportSize({width,height:960});
   await card.scrollIntoViewIfNeeded();
   const layout=await card.evaluate(node=>{
    const box=node.getBoundingClientRect();
    return {viewport:innerWidth,documentWidth:document.documentElement.scrollWidth,
     cardLeft:box.left,cardRight:box.right,cardClient:node.clientWidth,cardScroll:node.scrollWidth,
     controls:Array.from(node.querySelectorAll('select,button')).map(child=>{
      const rect=child.getBoundingClientRect();
      return {id:child.id,left:rect.left,right:rect.right};
     })};
   });
   const screenshot=path.join(artifactDir,'smelter_'+label+'.png');
   await card.screenshot({path:screenshot});
   screenshots.push(screenshot);
   layouts.push(layout);
   assert.ok(layout.documentWidth<=width,'document overflows at '+width);
   assert.ok(layout.cardLeft>=0&&layout.cardRight<=width,'card outside viewport at '+width);
   assert.ok(layout.cardScroll<=layout.cardClient+1,'card clips content at '+width);
   assert.ok(layout.controls.every(child=>child.left>=layout.cardLeft&&child.right<=layout.cardRight),'control outside card at '+width);
   stage('capture '+label+' checked');
  }

  await capture('wide_initial',1280);
  for(const forgeType of [1,5,2,4,3]){
   stage('select mode '+forgeType);
   await mode.selectOption(String(forgeType));
   assert.equal(await attr.isDisabled(),forgeType!==4);
   if(forgeType===4)await attr.selectOption('21011');
   const price=await card.locator('#yulingong-smelter-price').innerText();
   assert.match(price,new RegExp('本地本次费用：'+costs[forgeType]+'飞羽币'));
   assert.match(price,/火\/木普通100\/100，土淬炼300，水定向200，金配平200/);
   await submit('smelt',forgeType);
  }
  await capture('wide_pending',1280);
  await capture('narrow_pending',760);
  await submit('keep');
  stage('select final directed mode');
  await mode.selectOption('4');
  await attr.selectOption('21011');
  await submit('smelt',4);
  await submit('discard');
  assert.equal(submissions.length,8);
  assert.deepEqual(errors,[]);
  stage('all UI checks passed');
  console.log(JSON.stringify({passed:true,submissions,layouts,screenshots,js_errors:errors,
   checks:['five mode prices and payloads','GUID string beyond Number.MAX_SAFE_INTEGER',
    'zero-based bag_pos and directed AttrID','keep/discard omit forge fields',
    'saved and mock pending shown separately','wide/narrow layout','no JS errors']}));
 }finally{
  stage('browser.close begin');
  await browser.close();
  stage('browser.close complete');
 }
})().catch(error=>{console.error(error);process.exitCode=1});
