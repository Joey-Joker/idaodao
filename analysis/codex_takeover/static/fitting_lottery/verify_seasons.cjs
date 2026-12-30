// 原入口、原销毁调用顺序、七期配置选择和写入范围；不访问游戏进程。
const fs=require('fs'),vm=require('vm'),assert=require('assert'),path=require('path'),cp=require('child_process'),os=require('os');
const root=path.resolve(__dirname,'../..');
// 生成配置只取自 native_fitting_seasons.py；经临时文件交接，不依赖子进程管道。
let pythonRuns=0;
function pythonJson(expression){
 const file=path.join(os.tmpdir(),'verify_seasons_'+process.pid+'_'+(++pythonRuns)+'.json');
 cp.execFileSync('E:\\Python315\\python.exe',['-c',
  'import json,sys,native_fitting_seasons as m;open(sys.argv[1],"w",encoding="utf8").write(json.dumps('+expression+'))',file],
  {cwd:root,stdio:['ignore','inherit','inherit']});
 const value=JSON.parse(fs.readFileSync(file,'utf8'));fs.unlinkSync(file);return value;
}
const config=pythonJson('m.configuration()');
assert.deepEqual(config.seasons.map(s=>s.pair),[[16,19],[22,23],[26,27],[28,29],[32,33],[34,35],[36,37]]);
assert.deepEqual(config.seasons.map(s=>s.task),[379,508,526,586,629,748,751]);
const source=fs.readFileSync(path.join(root,'native_fitting_seasons.js'),'utf8').replace('__FITTING_SEASONS_CONFIG__',JSON.stringify(config));
const guards=new Map([[0x2dbfda5,'e81604ffff'],[0x2daf53e,'483bc77e05483bc67c5a0fbe44243f'],
 [0x2daeda0,'488bc4554154415541564157488d68a14881ec0001'],[0x331a820,'4055565741544155415641574883ec60'],
 [0x331ace0,'4889542410574883ec20488d05ef5e58'],[0x2db0940,'488bc448894808555356574154415541'],
 [0x2db01c0,'40574883ec70488bf9488b0d080ca403'],[0x2db08f0,'488d05897bb303c3'],
 [0x2dbfd2a,'488d8b10010000e87a1899fd488bd0'],[0x2befef0,'40574883ec4048c7442420feffffff'],
 [0x2db74fc,'e8ef89e3ff'],[0x2db558f,'e85ca9e3ff'],[0x2dbe7d0,'488d05299fb203c3']]);
const callbacks=new Map(),memory=new Map(),writes=[],nativeCalls=[],reports=[];
const heldKeys=new Set(),VK_SHIFT=0x10,VK_CONTROL=0x11,GET_ASYNC_KEY_STATE=0x70000001;
let guardReady=false,registeredPanel=0x2000,registeredBook=0x1000,previousCalls=0,now=10000;
class Pointer{
 constructor(n){this.n=n;}
 add(n){return new Pointer(this.n+n);}
 isNull(){return this.n===0;}
 equals(other){return this.n===other.n;}
 toUInt32(){return this.n>>>0;}
 toString(){return '0x'+this.n.toString(16);}
 readPointer(){assert([0x67f0dd8,0x67f0b38].includes(this.n));return new Pointer(this.n===0x67f0dd8?0x9000:0x3000);}
 readS32(){assert(memory.has(this.n),'missing memory '+this);return memory.get(this.n);}
 writeS32(n){writes.push([this.n,n]);memory.set(this.n,n);}
 readByteArray(n){const want=guards.get(this.n);assert(want,'unexpected code read '+this);assert.equal(want.length/2,n);
  return Uint8Array.from((guardReady?want:'00'.repeat(n)).match(/../g).map(x=>parseInt(x,16))).buffer;}
}
function NativeFunction(address,result,types){
 if(address.n===GET_ASYNC_KEY_STATE){
  assert.equal(result,'int');assert.deepEqual(Array.from(types),['int']);
  // 原 Win32 GetAsyncKeyState：最高位表示当前按下，最低位表示期间有过按键。
  return code=>{assert([VK_CONTROL,VK_SHIFT].includes(code),'unexpected key code '+code);return heldKeys.has(code)?0x8001:0;};
 }
 if(address.n===0x2db01c0){assert.equal(result,'void');assert.deepEqual(Array.from(types),['pointer']);return manager=>{
  assert.equal(manager.n,0x3000);nativeCalls.push('open');
 };}
 assert.deepEqual(Array.from(types),['pointer','pointer']);
 if(address.n===0x331a820){assert.equal(result,'void');return (ui,klass)=>{
  assert.equal(ui.n,0x9000);assert([0x68e8480,0x68e8700].includes(klass.n));
  if(klass.n===0x68e8480){nativeCalls.push('remove');registeredPanel=0;}else{nativeCalls.push('remove_book');registeredBook=0;}
 };}
 assert.equal(address.n,0x331ace0);assert.equal(result,'pointer');return (ui,klass)=>{
  assert.equal(ui.n,0x9000);assert([0x68e8480,0x68e8700].includes(klass.n));
  nativeCalls.push(klass.n===0x68e8480?'lookup':'lookup_book');return new Pointer(klass.n===0x68e8480?registeredPanel:registeredBook);
 };
}
const context={Process:{getModuleByName:name=>{
  if(name==='WuXia_Client_dx12.exe')return{base:new Pointer(0x400000)};
  assert.equal(name,'user32.dll');
  return{getExportByName:fn=>{assert.equal(fn,'GetAsyncKeyState');return new Pointer(GET_ASYNC_KEY_STATE);}};
 }},NativeFunction,
 Interceptor:{attach:(at,cb)=>{assert(!callbacks.has(at.n));callbacks.set(at.n,cb);return{detach:()=>callbacks.delete(at.n)};}},
 Date:{now:()=>now},ptr:n=>new Pointer(n),send:r=>reports.push(r),Uint8Array,__offlineNpcTerrainTick:()=>previousCalls++};
vm.createContext(context);vm.runInContext(source,context);
context.__offlineNpcTerrainTick();assert.equal(callbacks.size,0,'guard failure must not install');
guardReady=true;context.__offlineNpcTerrainTick();context.__offlineNpcTerrainTick();assert.equal(callbacks.size,6);assert.equal(previousCalls,3);
const choose=callbacks.get(0x2daf53e).onEnter;
function selectedIndices(){return config.seasons.map(s=>s.lua_index).filter(index=>{
 const c={r15:new Pointer(index),rdi:new Pointer(1000),rsi:new Pointer(2000),rax:new Pointer(999999)};
 choose.call({context:c});return c.rax.n>c.rdi.n&&c.rax.n<c.rsi.n;
});}
assert.deepEqual(selectedIndices(),[1],'initial selection is S7 even if another original date is active');
const thumb=callbacks.get(0x2dbfd2a).onEnter;
const click=index=>thumb.call({context:{rbx:new Pointer(0x1000),rdx:new Pointer(index),rdi:new Pointer(7)}});
const gotoButton=()=>callbacks.get(0x2dbfda5).onEnter.call({context:{rbx:new Pointer(0x1000),rcx:new Pointer(0x3000)}});
const tick=()=>context.__offlineNpcTerrainTick();
const BOOK_DRAW=['lookup_book','remove_book','remove','lookup','open'],BUTTON_DRAW=['remove','lookup'];
const built=()=>reports.filter(r=>r.kind==='fitting_season_panel_built');
function reset(){memory.set(0x1130,-1);registeredBook=0x1000;registeredPanel=0x2000;nativeCalls.length=0;writes.length=0;}
function assertDraw(native,season){
 // 原销毁顺序、同季 shop 与原构造 pairs、仅该期通过原日期比较、原显示/抽奖 caller 精确放行。
 assert.deepEqual(nativeCalls,native);
 assert.equal(memory.get(0x3010),season.shop);
 assert.equal(memory.get(0x3014),season.pair[0]);
 assert.deepEqual(selectedIndices(),[season.lua_index],'only selected season passes original date comparisons');
 callbacks.get(0x2daeda0).onEnter([new Pointer(0x3000)]);
 assert.equal(memory.get(0x3014),season.pair[0],'shop config uses same selected season');
 memory.set(0x4110,season.pair[0]);memory.set(0x4114,season.pair[0]);memory.set(0x4118,season.pair[1]);registeredPanel=0x4000;
 const invocation={};callbacks.get(0x2db0940).onEnter.call(invocation,[new Pointer(0x4000)]);
 callbacks.get(0x2db0940).onLeave.call(invocation);
 const gate=callbacks.get(0x2befef0).onLeave;
 for(const caller of [0x2db7501,0x2db5594]){
  let changed=false;gate.call({returnAddress:new Pointer(caller)},{replace:value=>{assert.equal(value.n,1);changed=true;}});assert(changed);
 }
 let changed=false;gate.call({returnAddress:new Pointer(0xdeadbeef)},{replace:()=>changed=true});assert.equal(changed,false);
 memory.set(0x4110,999);gate.call({returnAddress:new Pointer(0x2db7501)},{replace:()=>changed=true});assert.equal(changed,false);
 memory.set(0x4118,999);assert.throws(()=>callbacks.get(0x2db0940).onLeave.call(invocation),/constructor\/source mismatch/);
}
// 普通单击七期缩略图：只放行原拷贝+原 Refresh 浏览与升阶，不排入销毁，也不改写 manager+10/+14。
for(const season of config.seasons){
 reset();click(season.season-1);
 assert.deepEqual(reports.at(-1),{kind:'fitting_season_book_click',season:season.season,selected_index:season.season-1,
  route:'browse_original_book'});
 assert.deepEqual(nativeCalls,[]);tick();assert.deepEqual(nativeCalls,[]);
 assert.equal(registeredBook,0x1000,'神明册浏览时必须仍为原注册对象');
 assert.deepEqual(writes,[],'browse must not patch manager+10/+14');
 assert.deepEqual(selectedIndices(),[1],'browse keeps S7 as the original draw season');
}
// 按住 Ctrl 单击 S1..S6 缩略图：下一主 tick 销毁神明册再走原入口，七期映射与原销毁顺序不变。
for(const season of config.seasons.slice(0,6)){
 reset();heldKeys.add(VK_CONTROL);click(season.season-1);heldKeys.clear();
 assert.deepEqual(nativeCalls,[]);
 assert.deepEqual(reports.at(-1),{kind:'fitting_season_book_click',season:season.season,selected_index:season.season-1,
  route:'modifier_click_opens_season_lottery'});
 tick();
 assert.equal(reports.at(-1).kind,'fitting_season_selected');
 assert.equal(reports.at(-1).route,'modifier_click_book_thumb_destroy_then_original_open');
 assertDraw(BOOK_DRAW,season);
}
assert.deepEqual(built().map(r=>r.season),[1,2,3,4,5,6],'S1..S6 均由原入口进入');
// S7 原「前往神池」按钮仍按原所选期进入抽奖，S7 缩略图初始化事件本身不跳转。
reset();click(6);tick();
assert.deepEqual(nativeCalls,[]);assert.deepEqual(writes,[]);assert.equal(built().length,6);
gotoButton();
assert.equal(reports.at(-1).route,'original_book_goto_button_destroy_then_original_open');
assertDraw(BUTTON_DRAW,config.seasons[6]);
assert.deepEqual(built().map(r=>r.season),[1,2,3,4,5,6,7]);
// Shift 同样可用，入口判定发生在单击当刻；松开修饰键后同一缩略图只浏览。
reset();heldKeys.add(VK_SHIFT);click(3);heldKeys.clear();tick();
assertDraw(BOOK_DRAW,config.seasons[3]);
assert.deepEqual(built().map(r=>r.season),[1,2,3,4,5,6,7,4]);
reset();click(3);tick();assert.deepEqual(nativeCalls,[]);assert.deepEqual(writes,[]);
// 按住修饰键点 S7 缩略图也只浏览；同一 tick 内先 S1 后 S7 会取消已排入的历史期入口。
reset();heldKeys.add(VK_CONTROL);click(6);heldKeys.clear();tick();
assert.deepEqual(nativeCalls,[]);assert.deepEqual(writes,[]);
reset();heldKeys.add(VK_CONTROL);click(0);click(6);heldKeys.clear();tick();assert.deepEqual(nativeCalls,[]);
// 同一 tick 内切换历史期，最终入口必须与最新所选期一致。
reset();heldKeys.add(VK_CONTROL);click(0);click(4);heldKeys.clear();tick();
assertDraw(BOOK_DRAW,config.seasons[4]);
assert.equal(built().length,9);
assert.throws(()=>click(7),/array\/index mismatch/);
assert.throws(()=>thumb.call({context:{rbx:new Pointer(0x1000),rdx:new Pointer(0),rdi:new Pointer(6)}}),/array\/index mismatch/);
assert.throws(()=>callbacks.get(0x2dbfda5).onEnter.call({context:{rbx:new Pointer(0x2000)}}),/before original selected index/);
assert(writes.every(([address])=>address===0x3010||address===0x3014),'no date, clock, card or draw-ID patching');
// 第三个inline attach失败时前两个必须回滚，之后不重试或留下半安装。
let attachAttempts=0,detaches=0;const rollbackCallbacks=new Map(),rollbackReports=[];
const rollbackContext={...context,__offlineNpcTerrainTick:()=>{},send:r=>rollbackReports.push(r),
 Interceptor:{attach:(at,cb)=>{if(++attachAttempts===3)throw Error('forced relocator rejection');rollbackCallbacks.set(at.n,cb);
  return{detach:()=>{detaches++;rollbackCallbacks.delete(at.n);}};}}};
vm.createContext(rollbackContext);vm.runInContext(source,rollbackContext);
assert.throws(()=>rollbackContext.__offlineNpcTerrainTick(),/install rolled back/);
assert.equal(detaches,2);assert.equal(rollbackCallbacks.size,0);assert.equal(rollbackReports.at(-1).kind,'fitting_seasons_install_error');
rollbackContext.__offlineNpcTerrainTick();assert.equal(attachAttempts,3);
// 实际共享源处理器的注册/匹配/替换契约，完整原模块字节不改变。
const spec=pythonJson('m.processor_configuration()');
const registry=require(path.join(root,'native_lua_source_processors.js')).create({
 readCode:(va,n)=>Uint8Array.from((va===0x37919a0?'4c8bdc49895b0849897310574881ec90000000488bd94989':
  spec.calls.find(c=>c.call_va===va).expected).match(/../g).map(x=>parseInt(x,16))),
 readSource:source=>source,lengthEquals:(n,want)=>n===want,allocate:bytes=>bytes,notify:()=>{}
});
assert.equal(registry.register(spec).ok,true);
const lease=registry.bind('identity-ui-compat-v1');assert.equal(lease.enabled_count,1);
assert.equal(lease.rewrite(0x1234,spec.original,spec.original.length),null);
assert.equal(lease.rewrite(spec.calls[0].return_va,spec.original,spec.original.length-1),null);
const prepared=lease.rewrite(spec.calls[0].return_va,spec.original,spec.original.length);
assert.deepEqual(prepared.buffer.slice(0,spec.original.length),spec.original);
assert.deepEqual(prepared.buffer.slice(0,-1),spec.replacement);assert.equal(prepared.buffer.at(-1),0);
console.log('seven seasons: default S7, plain thumb clicks browse the original book for all S1..S7, Ctrl/Shift click S1..S6 and the original S7 goto button destroy-then-open with per-season shop/pairs, install rollback passed');
