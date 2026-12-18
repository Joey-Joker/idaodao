// 原入口、原销毁调用顺序、七期配置选择和写入范围；不访问游戏进程。
const fs=require('fs'),vm=require('vm'),assert=require('assert'),path=require('path'),cp=require('child_process');
const root=path.resolve(__dirname,'../..');
const config=JSON.parse(cp.execFileSync('E:\\Python315\\python.exe',['-c',
 'import json,native_fitting_seasons as m;print(json.dumps(m.configuration()))'],{cwd:root,encoding:'utf8'}));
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
const context={Process:{getModuleByName:()=>({base:new Pointer(0x400000)})},NativeFunction,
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
for(const season of config.seasons){
 // 旧期任务已过期时原字段合法为-1，选择仍必须跟随真实入参索引。
 memory.set(0x1130,-1);registeredPanel=0x2000;nativeCalls.length=0;click(season.season-1);
 callbacks.get(0x2dbfda5).onEnter.call({context:{rbx:new Pointer(0x1000),rcx:new Pointer(0x3000)}});
 assert.deepEqual(nativeCalls,['remove','lookup']);assert.equal(registeredPanel,0);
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
// 真实 ButtonGroup 同一期只发一次事件；六个历史期必须单击即能进入。
for(const season of config.seasons.slice(0,6)){
 memory.set(0x1130,-1);registeredBook=0x1000;nativeCalls.length=0;now+=1000;
 click(season.season-1);assert.deepEqual(nativeCalls,[]);
 context.__offlineNpcTerrainTick();assert.deepEqual(nativeCalls,['lookup_book','remove_book','remove','lookup','open']);
 assert.equal(memory.get(0x3010),season.shop);assert.equal(memory.get(0x3014),season.pair[0]);assert.deepEqual(selectedIndices(),[season.lua_index]);
}
// S7 初始化事件不自动关闭神明册；排队后切回 S7 会取消历史期入口。
nativeCalls.length=0;registeredBook=0x1000;click(6);context.__offlineNpcTerrainTick();assert.deepEqual(nativeCalls,[]);
click(0);click(6);context.__offlineNpcTerrainTick();assert.deepEqual(nativeCalls,[]);
// 同一 tick 内切换历史期，最终入口必须与最新所选期一致。
click(0);click(1);context.__offlineNpcTerrainTick();
assert.deepEqual(nativeCalls,['lookup_book','remove_book','remove','lookup','open']);
assert.equal(memory.get(0x3014),22);
assert.throws(()=>click(7),/array\/index mismatch/);
assert.throws(()=>thumb.call({context:{rbx:new Pointer(0x1000),rdx:new Pointer(0),rdi:new Pointer(6)}}),/array\/index mismatch/);
assert.throws(()=>callbacks.get(0x2dbfda5).onEnter.call({context:{rbx:new Pointer(0x2000)}}),/before original selected index/);
assert(writes.every(([address])=>address===0x3010||address===0x3014),'no date, clock, card or draw-ID patching');
assert.equal(reports.filter(r=>r.kind==='fitting_season_panel_built').length,7);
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
const spec=JSON.parse(cp.execFileSync('E:\\Python315\\python.exe',['-c',
 'import json,native_fitting_seasons as m;print(json.dumps(m.processor_configuration()))'],{cwd:root,encoding:'utf8'}));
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
console.log('seven seasons: default S7, historical single-clicks with all task fields=-1, S7 initialization/cancellation, destroy-before-open, selected cfg/shops/pairs and install rollback passed');
