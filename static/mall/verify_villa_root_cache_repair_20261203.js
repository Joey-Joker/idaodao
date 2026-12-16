// 验证版本保护、延迟解包、重载幂等与写后回读；不运行游戏。
'use strict';
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const path=require('node:path'),crypto=require('node:crypto');
const source=path.resolve(__dirname,'../npc/villa_root_cache_repair.js');
const code=fs.readFileSync(source,'utf8');
const guards=JSON.parse(code.match(/const guards = (\[[^;]+\]);/)[1]);
const cases=[];
function run(name,{damage=-1,already=false,delayed=false,failedWrite=false,base=0x400000}={}){
 const segments=guards.map(g=>({address:base+g.address-0x400000,data:Buffer.from(g.hex,'hex')}));
 let now=0,tick,cleared=false,writes=0;const events=[];
 const segmentAt=address=>{const s=segments.find(s=>address>=s.address&&address<s.address+s.data.length);
  if(!s)throw Error('unmapped fixture read');return {s,offset:address-s.address};};
 class Pointer{
  constructor(value){this.value=value;}
  add(n){return new Pointer(this.value+n);}
  readByteArray(n){const {s,offset}=segmentAt(this.value);assert.ok(offset+n<=s.data.length);
   return Uint8Array.from(s.data.subarray(offset,offset+n)).buffer;}
  writeU8(n){const {s,offset}=segmentAt(this.value);s.data[offset]=n;}
 }
 const root=segments.find(s=>s.address===base+0x2e21d20-0x400000);
 if(already)root.data[0x43]=0xeb;
 if(damage>=0)segments[damage].data[segments[damage].data.length-1]^=1;
 if(delayed)segments[0].data[0]^=1;
 const context={Process:{getModuleByName:name=>{assert.equal(name,'WuXia_Client_dx12.exe');return {base:new Pointer(base)};}},
  Memory:{patchCode:(pointer,n,callback)=>{assert.equal(n,1);assert.equal(pointer.value,base+0x2e21d63-0x400000);
   writes++;if(!failedWrite)callback(pointer);}},Date:{now:()=>now},
  setInterval:callback=>{tick=callback;return 1;},clearInterval:id=>{assert.equal(id,1);cleared=true;},
  send:value=>events.push(JSON.parse(JSON.stringify(value)))};
 vm.runInNewContext(code,context,{filename:source});tick();
 if(delayed){assert.equal(writes,0);assert.equal(context.offlineVillaRootCacheRepair.status,'waiting');
  segments[0].data[0]^=1;now=500;tick();}
 if(damage>=0){assert.equal(writes,0);assert.equal(context.offlineVillaRootCacheRepair.status,'waiting');
  now=120001;tick();assert.equal(context.offlineVillaRootCacheRepair.status,'unsupported');
  assert.deepEqual(events[0].mismatched,['0x'+guards[damage].address.toString(16)]);
 }else if(failedWrite){assert.equal(writes,1);assert.equal(context.offlineVillaRootCacheRepair.status,'failed');
  assert.equal(root.data[0x43],0x74);
 }else{assert.equal(context.offlineVillaRootCacheRepair.status,'applied');assert.equal(root.data[0x43],0xeb);
  assert.equal(writes,already?0:1);assert.equal(events[0].already_applied,already);assert.equal(events[0].full_function_guards,6);}
 assert.ok(cleared);assert.equal(events.length,1);
 cases.push({name,passed:true,writes,status:events[0].status});
}
run('original');run('already_applied',{already:true});run('delayed_unpack',{delayed:true});
run('relocated_module',{base:0x140000000});run('write_readback_failure',{failedWrite:true});
guards.forEach((_,damage)=>run('changed_function_'+damage,{damage}));
const report={schema:'villa-root-cache-repair-loader-check-v1',as_of:'2026-12-03',passed:true,
 source:{path:source,sha256:crypto.createHash('sha256').update(fs.readFileSync(source)).digest('hex')},
 producer_sha256:crypto.createHash('sha256').update(fs.readFileSync(__filename)).digest('hex'),
 cases,game_started:false,scope:'Node memory fixture executes production loader; not native game evidence'};
const output=path.join(__dirname,'villa_root_cache_repair_loader_check_20261203.json');
fs.writeFileSync(output,JSON.stringify(report,null,2)+'\n');
assert.deepEqual(JSON.parse(fs.readFileSync(output)),report);
console.log(JSON.stringify({path:output,passed:true,cases:cases.length}));
