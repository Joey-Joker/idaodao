// Production terrain sampling + all three real readers, using isolated read-only memory.
'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const names={water:'__offlineStatusWaterReader',battle:'__offlineStatusBattleReader',disguise:'__offlineStatusDisguiseReader'};
const files=Object.fromEntries(Object.keys(names).map(k=>[k,path.join(__dirname,'..','learning','status_'+k+'_reader.js')]));
const apis=Object.fromEntries(Object.entries(files).map(([k,p])=>[k,require(p)]));
const source=fs.readFileSync(path.join(__dirname,'terrain_bridge.js'),'utf8');
const {createDamageFallback,damageNumberStyle}=require('./terrain_bridge.js');
const actor='281475032260659';
function fixture(base=0x400000n,observeDamage=false,terrainHeight=null){
 const mem=new Map(),denied=new Set(),messages=[],receivers={},calls={water:[],battle:[],disguise:[]};
 const hooks=new Map(),numbers=[],missingActors=new Set();
 const world=0x10000n,root=0x20000n,secondary=0x30000n,view=0x40000n,viewVt=0x50000n,physics=0x60000n;
 const provider=0x70000n,tables=0x80000n,table=0x90000n,buckets=0xa0000n,node=0xb0000n,cache=0xc0000n;
 let now=1000;
 const at=va=>base+BigInt(va-0x400000);
 const write=(p,b)=>{for(let i=0;i<b.length;i++)mem.set(BigInt(p)+BigInt(i),b[i]);};
 const u64=(p,v)=>{const b=Buffer.alloc(8);b.writeBigUInt64LE(BigInt(v));write(p,b);};
 const u32=(p,v)=>{const b=Buffer.alloc(4);b.writeUInt32LE(v);write(p,b);};
 const float=(p,v)=>{const b=Buffer.alloc(4);b.writeFloatLE(v);write(p,b);};
 const read=(p,n)=>Buffer.from(Array.from({length:n},(_,i)=>mem.get(p+BigInt(i))??0));
 class P{
  constructor(v){this.v=BigInt(v);} add(n){return new P(this.v+BigInt(n));}
  equals(p){return this.v===p.v;} isNull(){return this.v===0n;} toString(){return '0x'+this.v.toString(16);}
  compare(p){return this.v<p.v?-1:this.v>p.v?1:0;} sub(p){return new P(this.v-p.v);}
  toUInt32(){return Number(this.v);}
  readPointer(){return new P(this.readU64());} readU64(){return read(this.v,8).readBigUInt64LE();}
  readU8(){return read(this.v,1)[0];} readU32(){return read(this.v,4).readUInt32LE();}
  readS32(){return read(this.v,4).readInt32LE();} readFloat(){return read(this.v,4).readFloatLE();}
  readByteArray(n){return Uint8Array.from(read(this.v,n)).buffer;}
  writeByteArray(v){write(this.v,v);} writeU8(v){write(this.v,[v]);} writeFloat(v){float(this.v,v);}
 }
 for(const api of Object.values(apis))for(const[va,hex]of api.GUARDS)write(at(va),Buffer.from(hex,'hex'));
 for(const[va,hex]of[
  [0x1a8e7d0,'488bc1488b89600500004885c9750948'],[0x182d240,'488b810001000048059c000000c3cccc'],
  [0x1ab6100,'488b81e8040000c3cccccccccccccccc'],[0x1ab5e10,'8b81bc050000c3'],[0x1ab5f40,'488d81bc050000c3']
 ])write(at(va),Buffer.from(hex,'hex'));
 u64(at(0x6ee5058),world);u64(world+0x130n,root);u64(root,at(0x54aee18));u64(root+0x508n,actor);
 u64(root+0x20n,secondary);u64(secondary+0xe8n,at(0x1a8e7d0));u64(secondary+0xb0n,at(0x1ab6100));
 u64(secondary+0xf0n,at(0x1ab5e10));u64(secondary+0xf8n,at(0x1ab5f40));
 u64(root+0x578n,view);u64(view,viewVt);u64(viewVt+0x1e8n,at(0x182d240));u64(view+0x100n,physics);
 float(physics+0x9cn,1000.5);float(physics+0xa0n,2000.5);float(physics+0xa4n,1000.5);
 u64(at(0x67ef350),provider);u64(root+0x15a8n,0);u32(root+0xeb0n,0);
 u64(at(0x67efa30),cache);u64(at(0x64396a0)+8n,tables);u64(tables+8n,table);
 u64(table+0x10n,buckets);u32(table+0x18n,1);u64(buckets,node);u64(buckets+8n,0);
 u64(node,actor);u64(node+8n,cache);u64(node+16n,0);write(cache+0x1c4n,[0xdb]);
 const sandbox={Process:{getModuleByName:()=>({base:new P(base)}),pageSize:4096},Date:{now:()=>now},
  ptr:v=>new P(v),send:p=>messages.push(p),recv:(kind,callback)=>{receivers[kind]=callback;},
  Memory:{queryProtection:p=>denied.has(p.v)?'---':'r--'},
  NativeFunction:function(){throw Error('sampling must not call a native function');}};
 if(observeDamage){
  for(const [address,guard] of [
   [0x19e5d80,'488bc4448948204c8940184889501055'],[0x265d780,'48895c240848896c2410488974241857']
  ])write(at(address),Buffer.from(guard,'hex'));
  u64(at(0x67f0dd8),0xd0000n);u64(0xd0040n,0xe0000n);u64(0xe0010n,0xe1000n);u32(0xe0018n,1);
  u64(at(0x67f0fd0),0xf1000n);write(0xf116fn,[1,1]);
  sandbox.Interceptor={attach:(p,callbacks)=>{hooks.set(p.v,callbacks);return{detach:()=>hooks.delete(p.v)};}};
  sandbox.uint64=BigInt;sandbox.Memory.alloc=()=>new P(0xf0000n);
  write(at(0x4936dd0),Buffer.from('8954241048894c24084883ec38488b44','hex'));
  u64(world+0x2f8n,0x110000n);
  sandbox.NativeFunction=function(p){
   if(p.v===at(0x19d58f0))return (kind,id)=>{
    if(kind===1){assert.equal(id,BigInt(actor));return new P(cache);}
    assert.equal(kind,4);assert.equal(id,562949953425001n);return new P(0x120000n);
   };
   if(p.v===at(0x4936dd0))return (manager,template)=>{
    assert.equal(manager.v,0x110000n);
    return new P(template===10112320?0x130000n:template===201120720?0x140000n:0n);
   };
   if(p.v===at(0x265d780))return target=>new P(missingActors.has(target)?0n:0xe1000n);
   assert.equal(p.v,at(0x19e5d80));
   return (_manager,source,target,style,amount)=>numbers.push({source,target,style,amount});
  };
 }
 if(terrainHeight){
  write(at(0x265f130),Buffer.from('40534883ec50488b0513021904498bd8','hex'));
  sandbox.Memory.alloc=()=>new P(0xf0000n);
  sandbox.NativeFunction=function(p){
   assert.equal(p.v,at(0x265f130));
   return (x,y,z,layer)=>{z.writeFloat(terrainHeight(x.readFloat(),y.readFloat(),z.readFloat(),layer));return 1;};
  };
 }
 vm.createContext(sandbox);
 for(const[k,file]of Object.entries(files)){
  vm.runInContext(fs.readFileSync(file,'utf8'),sandbox,{filename:file});
  const api=sandbox[names[k]],original=api.sample;
  api.sample=(io,b,r,a)=>{
   assert.deepEqual(Object.keys(io).sort(),['now','read','readable']);
   assert.equal(b,base);assert.equal(r,root);assert.equal(a,actor);
   calls[k].push({io,base:b,root:r,actor:a});return original(io,b,r,a);
  };
 }
 vm.runInContext(source,sandbox,{filename:'terrain_bridge.js'});
 const context={scene:'a'.repeat(32),actor,map_id:10034};
 const activate=changes=>receivers.npc_scene_context({payload:{...context,...changes}});
 activate({});
 const sample=()=>{const r=sandbox.__offlineNpcTerrainPlacementSample();return r&&JSON.parse(JSON.stringify(r));};
 return{sample,activate,calls,messages,denied,root,cache,node,at,write,u64,u32,P,hooks,numbers,missingActors,
  post:(kind,payload)=>receivers[kind]({payload}),context,
  tick:()=>sandbox.__offlineNpcTerrainTick(),removeReader:k=>{sandbox[names[k]]=undefined;},advance:ms=>{now+=ms;}};
}
let cases=0;
const test=(name,fn)=>{fn();cases++;};
test('abandoned ground queries are dropped from the matching scene before native lookup',()=>{
 const f=fixture(),id='1'.repeat(32);
 f.write(f.at(0x265f130),Buffer.from('40534883ec50488b0513021904498bd8','hex'));
 f.post('npc_height_query',{...f.context,request_id:id,points:[{key:'sample',x:1,y:2,layer:0}],seed_z:0});
 f.post('npc_height_cancel',{...f.context,map_id:f.context.map_id+1,request_ids:[id]});
 assert.throws(f.tick,/sampling must not call a native function/);
 f.post('npc_height_cancel',{...f.context,request_ids:[id]});
 assert.doesNotThrow(f.tick);
});
test('slow UI ticks report cadence and bridge time on the current scene clock',()=>{
 const f=fixture(0x400000n,false,()=>{f.advance(38);return 1000;});
 const slow=()=>f.messages.filter(m=>m.kind==='npc_ui_tick_slow');
 f.tick();f.advance(16);f.tick();
 assert.equal(slow().length,0);
 f.advance(650);f.tick();
 assert.deepEqual([slow()[0].time_ms,slow()[0].interval_ms,slow()[0].terrain_ms,slow()[0].previous_terrain_ms],[1666,650,0,0]);
 f.advance(110);f.tick();
 assert.equal(slow().length,1);
 const next={...f.context,scene:'b'.repeat(32)};
 f.activate(next);f.advance(350);f.tick();
 assert.equal(slow().length,1);
 f.post('npc_height_query',{...next,request_id:'2'.repeat(32),points:[{key:'sample',x:1,y:2,layer:0}],seed_z:0});
 f.advance(16);f.tick();
 const measured=slow()[1];
 assert.deepEqual([measured.scene,measured.time_ms,measured.interval_ms,measured.terrain_ms,measured.height_jobs],
   [next.scene,2142,16,38,1]);
 f.advance(250);f.tick();
 assert.deepEqual([slow()[2].interval_ms,slow()[2].previous_terrain_ms],[288,38]);
});
test('30 gather paths keep their results and share one valid endpoint lookup within the native frame budget',()=>{
 function run(group){
  let checks=0,frames=0;
  const f=fixture(0x400000n,false,(x,y,seed,layer)=>{checks++;return x+y+seed+layer;});
  for(let i=0;i<30;i++){
   const points=[1000+i,1100+i,1200+i,1300].map((x,j)=>({key:`target:${i}:${j}`,x,y:900,layer:0}));
   f.post('npc_height_query',{...f.context,request_id:String(i+1).padStart(32,'0'),points,seed_z:500,gather_group:group});
  }
  const replies=()=>f.messages.filter(m=>m.kind==='npc_height_result');
  while(replies().length<30&&frames<31){const before=checks;f.tick();assert(checks-before<=4);frames++;}
  assert.equal(replies().length,30);
  return {checks,frames,replies:JSON.parse(JSON.stringify(replies()))};
 }
 const individual=run(null),shared=run('a'.repeat(16));
 assert.deepEqual(shared.replies,individual.replies);
 assert.deepEqual([individual.checks,individual.frames],[120,30]);
 assert.deepEqual([shared.checks,shared.frames],[91,23]);
});
test('gather endpoints with different seeds, layers or casts are queried independently',()=>{
 let checks=0;
 const f=fixture(0x400000n,false,(_x,_y,seed,layer)=>{checks++;return seed+layer;});
 const cases=[['a',1,0],['a',2,0],['a',2,1],['b',2,1]];
 for(const [i,[group,seed_z,layer]] of cases.entries()){
  const points=[100,200,300,400].map((x,j)=>({key:`target:${i}:${j}`,x,y:50,layer}));
  f.post('npc_height_query',{...f.context,request_id:String(i+1).padStart(32,'0'),points,seed_z,gather_group:group.repeat(16)});
  f.tick();
 }
 assert.equal(checks,16);
 assert.deepEqual(f.messages.filter(m=>m.kind==='npc_height_result').map(m=>m.points[3].physical_z),[2,4,5,5]);
});
test('damage numbers supplement only matching committed hits without a native record',()=>{
 let now=1000;
 const fallback=createDamageFallback(()=>now);
 const hits=Array.from({length:30},(_,i)=>({target:String(6000000+i),amount:99,current_hp:123,critical:i%2===0}));
 for(const hit of hits.slice(0,15))fallback.expect(hit);
 hits.forEach((hit,i)=>fallback.observe(hit,i%3===0));
 for(const hit of hits.slice(15))fallback.expect(hit);
 fallback.observe({...hits[0],current_hp:124},false);
 const ready=[];for(let batch;(batch=fallback.take()).length;)ready.push(...batch);
 assert.deepEqual(ready.map(hit=>hit.target),hits.filter((_,i)=>i%3!==0).map(hit=>hit.target));
 assert.deepEqual(fallback.take(),[]);
 fallback.expect(hits[1]);now+=2501;fallback.observe(hits[1],false);assert.deepEqual(fallback.take(),[]);
 fallback.observe(hits[3],false);now+=501;fallback.expect(hits[3]);assert.deepEqual(fallback.take(),[]);
 fallback.expect(hits[2]);fallback.reset();fallback.observe(hits[2],false);assert.deepEqual(fallback.take(),[]);
});
test('damage number styles follow the native damaged-actor and critical branches',()=>{
 assert.deepEqual([
  damageNumberStyle('npc',actor,false),damageNumberStyle('npc',actor,true),
  damageNumberStyle(actor,actor,false),damageNumberStyle(actor,actor,true)
 ],[1,2,9,11]);
});
function damageObserver(f,prepare=f.tick){
 const vector=0x1000000n,list=0x1000100n,event=0x1000200n;
 f.write(f.at(0x2cc5230),Buffer.from('48895424105356574154415541574883','hex'));
 f.write(f.at(0x2cc536f),Buffer.from('44896858895860896864448970684180','hex'));
 prepare();
 assert.equal(f.messages.filter(m=>m.kind==='npc_damage_number_fallback_ready').length,1);
 f.u64(vector,list);f.u64(vector+8n,list+24n);f.u64(list,actor);
 const handle=f.hooks.get(f.at(0x2cc5230)),writeRecord=f.hooks.get(f.at(0x2cc536f));
 return (hit,hasRecord)=>{
  f.u64(list,hit.source??actor);
  f.u64(list+16n,hit.target);
  const data=Buffer.alloc(20);data[0]=2;data[1]=1;
  data.writeInt32LE(hit.extra??0,7);data.writeInt32LE(hit.weather??0,11);
  data.writeInt32LE(hit.amount,3);data[15]=Number(hit.critical);data.writeInt32LE(hit.current_hp,16);
  f.write(event,data);
  const frame={threadId:1};
  handle.onEnter.call(frame,[new f.P(event),new f.P(vector)]);
  if(hasRecord)writeRecord.call(frame);
  handle.onLeave.call(frame);
 };
}
function checkDamageReceipts(f){
 const logged=f.messages.filter(m=>m.kind==='npc_damage_numbers_dispatched').flatMap(m=>m.numbers);
 assert.deepEqual(logged.map(n=>[n.target,n.style,n.amount]),f.numbers.map(n=>[String(n.target),n.style,n.amount]));
}
test('outgoing critical and soul damage stay on the NPC, self damage uses distinct native styles',()=>{
 const f=fixture(0x400000n,true),target='562949953425001';
 const hit={target,amount:1700,critical:true,extra:350,weather:150};
 f.post('npc_damage_numbers',{...f.context,hits:[hit,{...hit,target:actor}]});
 f.tick();f.tick();
 assert.deepEqual(f.numbers.map(n=>[String(n.target),n.style,n.amount]),[
  [target,2,1200],[target,29,350],[target,33,150],
  [actor,11,1200],[actor,30,350],[actor,34,150]
 ]);
 checkDamageReceipts(f);
});
test('only eligible NPCs use the enhanced main styles, and soul and weather keep their own colors',()=>{
 const f=fixture(0x140000000n,true),target='562949953425001';
 const hit={target,amount:1700,critical:true,extra:350,weather:150};
 const draw=(level,template,flags=4,h=hit)=>{
  f.u32(f.cache+0xe6en,level);f.u32(0x120118n,template);f.u32(0xe1bc4n,flags);
  const start=f.numbers.length;
  f.post('npc_damage_numbers',{...f.context,hits:[h]});f.tick();
  return f.numbers.slice(start).map(n=>[n.style,n.amount]);
 };
 f.write(0x130044n,[1]); // 傀儡·御·初级允许伤害加深，天芒之塔·外不允许。
 const gold=[[2,1200],[29,350],[33,150]];
 assert.deepEqual(draw(0,10112320),gold);
 assert.deepEqual(draw(750,10112320),[[32,1200],[29,350],[33,150]]);
 assert.deepEqual(draw(750,10112320,4,{...hit,critical:false}),[[31,1200],[29,350],[33,150]]);
 assert.deepEqual(draw(750,201120720),gold);
 assert.deepEqual(draw(750,0),gold);
 assert.deepEqual(draw(750,10112320,1),gold);
 assert.deepEqual(draw(750,10112320,4,{...hit,target:actor}),[[11,1200],[30,350],[34,150]]);
 assert.deepEqual(draw(0,10112320),gold);
 checkDamageReceipts(f);
});
test('direct summon hits retain display ownership without inheriting player damage enhancement',()=>{
 const f=fixture(0x400000n,true),target='562949953425001';
 f.write(0xe1bc4n,[4]);f.u32(f.cache+0xe6en,750);f.u32(0x120118n,10112320);f.write(0x130044n,[1]);
 const hit={target,amount:90,critical:true,extra:20,weather:0};
 f.post('npc_damage_numbers',{...f.context,hits:[{...hit,other_caster:true},hit]});
 f.tick();f.tick();
 assert.deepEqual(f.numbers.map(n=>[String(n.source),String(n.target),n.style,n.amount]),[
  [actor,target,2,70],[actor,target,29,20],[actor,target,32,70],[actor,target,29,20]
 ]);
 checkDamageReceipts(f);
});
test('fallback checks the owned player and target, with and without an active player cache',()=>{
 const f=fixture(0x400000n,true),observe=damageObserver(f),target='562949953425001';
 f.write(0xe1bc4n,[4]);f.u32(f.cache+0xe6en,750);f.u32(0x120118n,10112320);f.write(0x130044n,[1]);
 f.u64(f.at(0x67efa30),0);
 const hit={target,amount:90,current_hp:400,critical:true,extra:20,weather:0};
 for(const h of [hit,{...hit,source:'562949953425011'}]){
  f.post('npc_damage_numbers',{...f.context,hits:[h],when_native_record_missing:true});
  observe(h,false);f.tick();
 }
 assert.deepEqual(f.numbers.map(n=>[n.style,n.amount]),[[32,70],[29,20],[2,70],[29,20]]);
 checkDamageReceipts(f);
});
test('each disabled native split stays in the main amount and an all-soul hit has no zero digit',()=>{
 const hit={target:'562949953425001',amount:100,critical:false,extra:30,weather:20};
 for(const [weather,extra,expected] of [[0,0,[[1,100]]],[1,0,[[1,80],[33,20]]],
  [0,1,[[1,70],[29,30]]],[1,1,[[1,50],[29,30],[33,20]]]]){
  const f=fixture(0x400000n,true);
  f.write(0xf116fn,[weather,extra]);
  f.post('npc_damage_numbers',{...f.context,hits:[hit]});f.tick();
  assert.deepEqual(f.numbers.map(n=>[n.style,n.amount]),expected);
  checkDamageReceipts(f);
 }
 const f=fixture(0x400000n,true);
 f.post('npc_damage_numbers',{...f.context,hits:[{...hit,extra:100,weather:0}]});f.tick();
 assert.deepEqual(f.numbers.map(n=>[n.style,n.amount]),[[29,100]]);
 checkDamageReceipts(f);
});
test('native missing-record fallback splits each component exactly once and keeps the committed target',()=>{
 const target='562949953425001',source='562949953425011';
 const hit={target,source,amount:1700,critical:true,current_hp:10,extra:350,weather:150};
 for(const hasRecord of [true,false])for(const grouped of [true,false]){
  const f=fixture(0x400000n,true),observe=damageObserver(f);
  const expected=grouped?[[1,400],[29,100],[2,800],[29,250],[33,150]]:[[2,1200],[29,350],[33,150]];
  const row=grouped?{target,source,amount:1700,critical:true,current_hp:10,display_hits:[
   {amount:500,critical:false,extra:100,weather:0,target:actor},
   {amount:1200,critical:true,extra:250,weather:150}]}:hit;
  observe(hit,hasRecord);
  f.post('npc_damage_numbers',{...f.context,hits:[row],when_native_record_missing:true});
  f.tick();f.tick();f.tick();
  assert.deepEqual(f.numbers,hasRecord?[]:expected.map(([style,amount])=>({source:BigInt(source),target:BigInt(target),style,amount})));
  checkDamageReceipts(f);
 }
});
test('invalid splits cannot enter direct or nested damage jobs',()=>{
 const f=fixture(0x400000n,true),observe=damageObserver(f);
 const hit={target:'562949953425001',amount:20,current_hp:10,critical:false};
 for(const [extra,weather] of [[9,12],[-1,0],[10,-1],[1.2,0],[1,undefined]]){
  const part={...hit,extra,weather};
  f.post('npc_damage_numbers',{...f.context,hits:[part]});
  f.post('npc_damage_numbers',{...f.context,hits:[{...hit,display_hits:[part]}],when_native_record_missing:true});
  observe(hit,false);f.tick();
 }
 assert.deepEqual(f.numbers,[]);
});
test('the actual event handler and main-thread renderer supplement one missing number',()=>{
 const f=fixture(0x400000n,true);
 assert.equal(f.hooks.size,0);
 assert.equal(f.messages.filter(m=>m.kind==='npc_damage_number_fallback_unavailable').length,1);
 const observe=damageObserver(f);
 const hits=[{target:'562949953425001',amount:172,current_hp:828,critical:true},
  {target:'562949953425002',amount:208,current_hp:0,critical:false}];
 f.post('npc_damage_numbers',{...f.context,hits,when_native_record_missing:true});
 observe(hits[0],true);observe(hits[1],false);
 f.advance(650);
 f.tick();f.tick();
 assert.deepEqual(f.numbers,[{source:BigInt(actor),target:BigInt(hits[1].target),style:1,amount:hits[1].amount}]);
 const dispatched=f.messages.filter(m=>m.kind==='npc_damage_numbers_dispatched'&&m.native_record_fallback);
 assert.equal(dispatched.length,1);
 assert.equal(dispatched[0].time_ms,1650);
});
test('fallback combo hits retain separate ordinary and critical colors',()=>{
 const f=fixture(0x400000n,true),observe=damageObserver(f);
 const hits=[{target:'562949953425001',amount:172,current_hp:828,critical:true},
  {target:'562949953425002',amount:208,current_hp:792,critical:false}];
 f.post('npc_damage_numbers',{...f.context,hits,when_native_record_missing:true});
 hits.forEach(hit=>observe(hit,false));
 f.advance(650);f.tick();f.tick();
 assert.deepEqual(f.numbers,[
  {source:BigInt(actor),target:BigInt(hits[0].target),style:2,amount:172},
  {source:BigInt(actor),target:BigInt(hits[1].target),style:1,amount:208}
 ]);
});
test('damage observer retries after the client code becomes available',()=>{
 const f=fixture(0x400000n,true);
 f.tick();
 assert.equal(f.hooks.size,0);
 assert(f.messages.some(m=>m.kind==='npc_damage_number_fallback_unavailable'));
 f.advance(401);
 damageObserver(f);
 assert.equal(f.hooks.size,2);
 assert.equal(f.messages.filter(m=>m.kind==='npc_damage_number_fallback_ready').length,1);
});
test('a native total row expands missing digits into their individual styles without duplicating recorded totals',()=>{
 const hit={target:'562949953425001',amount:1432,current_hp:8568,critical:true,
  display_hits:[{amount:420,critical:false},{amount:1012,critical:true}]};
 for(const nativeFirst of [false,true])for(const hasRecord of [false,true]){
  const f=fixture(0x400000n,true),observe=damageObserver(f);
  const post=()=>f.post('npc_damage_numbers',{...f.context,hits:[hit],when_native_record_missing:true});
  if(nativeFirst){observe(hit,hasRecord);post();}else{post();observe(hit,hasRecord);}
  f.tick();f.advance(16);f.tick();f.tick();
  assert.deepEqual(f.numbers,hasRecord?[]:hit.display_hits.map(part=>({
   source:BigInt(actor),target:BigInt(hit.target),style:part.critical?2:1,amount:part.amount})));
 }
});
test('a native total critical flag from a zero-damage hit preserves the positive hit style',()=>{
 const hit={target:'562949953425001',amount:420,current_hp:9580,critical:true,
  display_hits:[{amount:420,critical:false}]};
 for(const hasRecord of [false,true]){
  const f=fixture(0x400000n,true),observe=damageObserver(f);
  f.post('npc_damage_numbers',{...f.context,hits:[hit],when_native_record_missing:true});
  observe(hit,hasRecord);f.tick();f.tick();
  assert.deepEqual(f.numbers,hasRecord?[]:[{source:BigInt(actor),target:BigInt(hit.target),style:1,amount:420}]);
 }
});
test('invalid native total expansions cannot enter the damage queue',()=>{
 const f=fixture(0x400000n,true),observe=damageObserver(f);
 const hit={target:'562949953425001',amount:1432,current_hp:8568,critical:true};
 const invalid=[[],[{amount:1431,critical:true}],[{amount:420,critical:false},{amount:1011,critical:true}],
  [{amount:420,critical:false},{amount:1012,critical:1}]];
 for(const display_hits of invalid){
  f.post('npc_damage_numbers',{...f.context,hits:[{...hit,display_hits}],when_native_record_missing:true});
  observe(hit,false);f.tick();
 }
 assert.deepEqual(f.numbers,[]);
});
test('scene activation prepares damage observation before the first player sample',()=>{
 const f=fixture(0x400000n,true);
 const observe=damageObserver(f,()=>f.activate({}));
 const hit={target:'562949953425001',amount:172,current_hp:828,critical:true};
 observe(hit,false);
 f.post('npc_damage_numbers',{...f.context,hits:[hit],when_native_record_missing:true});
 f.tick();
 assert.deepEqual(f.numbers,[{source:BigInt(actor),target:BigInt(hit.target),style:2,amount:172}]);
});
test('a damage message retries observer installation before its native event arrives',()=>{
 const f=fixture(0x400000n,true);
 const hit={target:'562949953425001',amount:172,current_hp:828,critical:true};
 const observe=damageObserver(f,()=>f.post('npc_damage_numbers',
  {...f.context,hits:[hit],when_native_record_missing:true}));
 observe(hit,false);f.tick();
 assert.deepEqual(f.numbers,[{source:BigInt(actor),target:BigInt(hit.target),style:2,amount:172}]);
});
test('a temporarily unready number renderer retries the queued damage',()=>{
 const f=fixture(0x400000n,true);damageObserver(f);
 const hit={target:'562949953425001',amount:172,critical:true};
 f.write(0xe0018n,Buffer.from([0,0,0,0]));
 f.post('npc_damage_numbers',{...f.context,hits:[hit]});
 f.tick();
 assert.deepEqual(f.numbers,[]);
 assert(!f.messages.some(m=>m.kind==='npc_damage_numbers_unavailable'));
 f.write(0xe0018n,Buffer.from([1,0,0,0]));f.advance(16);f.tick();
 assert.deepEqual(f.numbers,[{source:BigInt(actor),target:BigInt(hit.target),style:2,amount:172}]);
});
test('each native renderer dependency recovers without losing queued damage or crossing scenes',()=>{
 for(const pointer of [0x6ee5058,0x67f0dd8]){
  const f=fixture(0x400000n,true);damageObserver(f);
  const hit={target:'562949953425001',amount:172,critical:true};
  const location=f.at(pointer),original=pointer===0x6ee5058?0x10000n:0xd0000n;
  f.u64(location,0);f.post('npc_damage_numbers',{...f.context,hits:[hit]});
  for(let i=0;i<60;i++){f.tick();f.advance(16);}
  assert.deepEqual(f.numbers,[]);
  assert(!f.messages.some(m=>m.kind==='npc_damage_numbers_unavailable'));
  f.u64(location,original);f.tick();
  assert.deepEqual(f.numbers,[{source:BigInt(actor),target:BigInt(hit.target),style:2,amount:172}]);
  f.u64(location,0);f.post('npc_damage_numbers',{...f.context,hits:[hit]});f.tick();
  f.activate({scene:'b'.repeat(32)});f.u64(location,original);f.tick();
  assert.equal(f.numbers.length,1);
 }
});
test('the actual observer pairs owned summon hits by exact source and skips existing records',()=>{
 const source='562949953425100',other='562949953425101';
 const hit={source,target:'562949953425001',amount:143,current_hp:99857,critical:true};
 const recorded={...hit,current_hp:99714};
 for(const nativeFirst of [false,true]){
  const f=fixture(0x400000n,true),observe=damageObserver(f);
  const post=()=>f.post('npc_damage_numbers',{...f.context,when_native_record_missing:true,hits:[hit,recorded]});
  const native=()=>{observe(hit,false);observe(recorded,true);};
  observe({...hit,source:other},false);
  if(nativeFirst)native();else post();
  f.advance(850);f.tick();f.advance(16);
  assert.deepEqual(f.numbers,[]);
  if(nativeFirst)post();else native();
  f.tick();
  assert.deepEqual(f.numbers,[{source:BigInt(source),target:BigInt(hit.target),style:2,amount:hit.amount}]);
 }
});
test('late native packets still match committed damage during active UI frames',()=>{
 const f=fixture(0x400000n,true),observe=damageObserver(f);
 const missing={target:'562949953425001',amount:172,current_hp:828,critical:true};
 const recorded={...missing,target:'562949953425002'};
 f.post('npc_damage_numbers',{...f.context,hits:[missing,recorded],when_native_record_missing:true});
 for(let i=0;i<54;i++){f.advance(16);f.tick();}
 assert.deepEqual(f.numbers,[]);
 observe(missing,false);observe(recorded,true);f.tick();
 assert.deepEqual(f.numbers,[{source:BigInt(actor),target:BigInt(missing.target),style:2,amount:172}]);
 f.tick();assert.equal(f.numbers.length,1);
});
test('matching damage survives a stalled UI in either arrival order and expires during active frames',()=>{
 const f=fixture(0x400000n,true),observe=damageObserver(f);
 const hit={target:'562949953425003',amount:172,current_hp:828,critical:true};
 const own={...hit,target:'562949953425004'};
 const other={...hit,current_hp:656};
 const post=(hits,scope=f.context)=>f.post('npc_damage_numbers',{...scope,hits,when_native_record_missing:true});
 post([hit,own]);
 f.advance(650);f.tick();f.advance(16);
 observe({...hit,current_hp:829},false);
 observe(own,true);f.tick();
 assert.deepEqual(f.numbers,[]);
 observe(hit,false);f.tick();
 assert.deepEqual(f.numbers.map(n=>n.target),[BigInt(hit.target)]);
 observe(other,false);
 f.advance(850);f.tick();f.advance(16);post([other]);f.tick();f.tick();
 assert.equal(f.numbers.length,2);
 const stale={...hit,current_hp:484};
 post([stale]);
 for(let i=0;i<160;i++){f.advance(16);f.tick();}
 observe(stale,false);f.tick();
 assert.equal(f.numbers.length,2);
 post([{...hit,current_hp:312}]);
 const next={...f.context,scene:'b'.repeat(32)};
 f.activate(next);observe({...hit,current_hp:312},false);f.tick();
 assert.equal(f.numbers.length,2);
});
test('committed no-action pulses survive a long frame and clear on scene changes',()=>{
 const f=fixture(0x400000n,true);
 const first={target:'562949953425001',amount:172,critical:true};
 const second={...first,amount:208,critical:false};
 for(const hit of [first,second]){
  f.post('npc_damage_numbers',{...f.context,hits:[hit]});
 }
 f.advance(650);
 f.tick();f.tick();f.tick();
 assert.deepEqual(f.numbers,[first,second].map(hit=>({
  source:BigInt(actor),target:BigInt(hit.target),style:hit.critical?2:1,amount:hit.amount
 })));
 f.post('npc_damage_numbers',{...f.context,hits:[first]});
 f.activate({scene:'b'.repeat(32)});
 f.tick();
 assert.equal(f.numbers.length,2);
});
test('damage hits are rendered one per UI frame after a frame gap',()=>{
 const f=fixture(0x400000n,true);
 const pulses=Array.from({length:20},(_,i)=>[
  {target:'562949953425001',amount:120+i,critical:i%2===0},
  {target:'562949953425002',amount:420+i,critical:i%2!==0}
 ]);
 for(const hits of pulses)f.post('npc_damage_numbers',{...f.context,hits});
 f.advance(850);
 for(let i=0;i<pulses.length*2;i++){
  const before=f.numbers.length;f.tick();f.advance(16);
  assert.equal(f.numbers.length-before,1);
 }
 assert.deepEqual(f.numbers,pulses.flat().map(({target,amount,critical})=>({
  source:BigInt(actor),target:BigInt(target),style:critical?2:1,amount
 })));
});
test('native damage matching preserves five 30-target waves in either arrival order',()=>{
 const waves=Array.from({length:5},(_,wave)=>Array.from({length:30},(_,i)=>({
  target:String(562949953425001n+BigInt(i)),amount:150+i,current_hp:10000-(wave+1)*(150+i),critical:i%2===0
 })));
 for(const nativeFirst of [true,false]){
  const f=fixture(0x400000n,true),observe=damageObserver(f);
  const post=()=>waves.forEach(hits=>f.post('npc_damage_numbers',{...f.context,hits,when_native_record_missing:true}));
  const receive=()=>waves.flat().forEach((hit,i)=>observe(hit,i%11===0));
  if(nativeFirst)receive();else post();
  f.advance(850);
  if(nativeFirst)post();else receive();
  for(let i=0;i<waves.flat().filter((_,j)=>j%11!==0).length;i++){
   const before=f.numbers.length;f.tick();f.advance(16);
   assert.equal(f.numbers.length-before,1);
  }
  assert.deepEqual(f.numbers,waves.flat().filter((_,i)=>i%11!==0).map(({target,amount,critical})=>({
   source:BigInt(actor),target:BigInt(target),style:critical?2:1,amount
  })));
 }
});
test('damage number receipts distinguish a missing target from a rendered hit',()=>{
 const f=fixture(0x400000n,true);
 const hits=[{target:'562949953425001',amount:172,critical:true},{target:'562949953425002',amount:208,critical:false}];
 f.missingActors.add(BigInt(hits[1].target));
 f.post('npc_damage_numbers',{...f.context,hits});
 f.tick();
 const dispatched=f.messages.find(m=>m.kind==='npc_damage_numbers_dispatched');
 assert.deepEqual([dispatched.map_id,dispatched.hits.length,dispatched.hits[0].target,dispatched.time_ms],
   [f.context.map_id,1,hits[0].target,1000]);
  for(let i=0;i<158;i++){f.advance(16);f.tick();}
  assert.equal(f.messages.some(m=>m.kind==='npc_damage_numbers_unavailable'),true);
  assert.equal(f.numbers.length,1);
  checkDamageReceipts(f);
});
test('a target that appears during the retry window receives its queued number',()=>{
 const f=fixture(0x400000n,true),hit={target:'562949953425002',amount:208,critical:false};
 f.missingActors.add(BigInt(hit.target));f.post('npc_damage_numbers',{...f.context,hits:[hit]});
 f.tick();assert.equal(f.numbers.length,0);
 for(let i=0;i<60;i++){f.advance(16);f.tick();}
 assert(!f.messages.some(m=>m.kind==='npc_damage_numbers_unavailable'));
 f.advance(16);f.missingActors.delete(BigInt(hit.target));f.tick();
 assert.deepEqual(f.numbers,[{source:BigInt(actor),target:BigInt(hit.target),style:1,amount:hit.amount}]);
});
test('each committed hit pairs once when healing lets three hits have identical numbers',()=>{
 const hit={target:'562949953425001',amount:172,current_hp:828,critical:true};
 for(const nativeFirst of [false,true]){
  const f=fixture(0x400000n,true),observe=damageObserver(f);
  const post=()=>{for(let i=0;i<3;i++)f.post('npc_damage_numbers',
   {...f.context,hits:[hit],when_native_record_missing:true});};
  const receive=()=>{observe(hit,false);observe(hit,true);observe(hit,false);};
  if(nativeFirst)receive();else post();
  f.advance(850);
  if(nativeFirst)post();else receive();
  f.tick();
  assert.equal(f.numbers.length,1);
  f.advance(16);f.tick();f.tick();
  assert.deepEqual(f.numbers,Array.from({length:2},()=>({
   source:BigInt(actor),target:BigInt(hit.target),style:2,amount:hit.amount})));
 }
});
test('direct and supplemented stages use their committed order in separate recovery frames',()=>{
 const f=fixture(0x400000n,true),observe=damageObserver(f);
 const first=Array.from({length:30},(_,i)=>({target:String(562949953425001n+BigInt(i)),
  amount:170+i,current_hp:900,critical:false}));
 const second=first.map(({target})=>({target,amount:208,critical:true}));
 f.post('npc_damage_numbers',{...f.context,hits:first,when_native_record_missing:true});
 f.post('npc_damage_numbers',{...f.context,hits:second});
 f.advance(850);
 first.forEach(hit=>observe(hit,false));
 for(let i=0;i<first.length;i++){f.tick();f.advance(16);}
 assert.deepEqual(f.numbers.map(n=>n.amount),first.map(h=>h.amount));
 assert.equal(f.messages.find(m=>m.kind==='npc_ui_tick_slow').damage_batches,2);
 for(let i=0;i<second.length;i++){f.tick();f.advance(16);}
 assert.deepEqual(f.numbers.map(n=>n.amount),[...first,...second].map(h=>h.amount));
});
test('an unpaired older hit does not delay a ready damage number',()=>{
 const f=fixture(0x400000n,true),observe=damageObserver(f);
 const first={target:'562949953425001',amount:172,current_hp:828,critical:true};
 const second={target:first.target,amount:208,critical:false};
 f.post('npc_damage_numbers',{...f.context,hits:[first],when_native_record_missing:true});
 f.post('npc_damage_numbers',{...f.context,hits:[second]});
 f.tick();
 assert.deepEqual(f.numbers.map(n=>n.amount),[208]);
 observe(first,false);f.advance(16);f.tick();
 assert.deepEqual(f.numbers.map(n=>n.amount),[208,172]);
});
test('all real readers share the same read-only IO and actor scope',()=>{
 const f=fixture(),r=f.sample();assert(r);
 assert.deepEqual(Object.keys(r.native_status).sort(),['battle','disguise','water']);
 assert.equal(r.native_status.water.known,true);assert.equal(r.native_status.water.value,false);
 assert.equal(r.native_status.battle.known,true);assert.equal(r.native_status.battle.value,false);
 assert.deepEqual([r.native_status.disguise.known,r.native_status.disguise.value,r.native_status.disguise.encoded_byte],[true,false,0xdb]);
 assert.equal(f.calls.water[0].io,f.calls.battle[0].io);assert.equal(f.calls.water[0].io,f.calls.disguise[0].io);
});
test('disguise resamples inside the existing water cache window',()=>{
 const f=fixture();assert.equal(f.sample().native_status.disguise.value,false);
 f.advance(1);f.write(f.cache+0x1c4n,[0]);assert.equal(f.sample().native_status.disguise.value,true);
 f.advance(1);f.write(f.cache+0x1c4n,[255]);assert.equal(f.sample().native_status.disguise.encoded_byte,255);
 f.advance(1);f.write(f.cache+0x1c4n,[0xdb]);assert.equal(f.sample().native_status.disguise.value,false);
 assert.equal(f.calls.water.length,1);assert.equal(f.calls.battle.length,4);assert.equal(f.calls.disguise.length,4);
 assert.equal(f.calls.battle[1].io,f.calls.disguise[1].io);assert.notEqual(f.calls.disguise[0].io,f.calls.disguise[1].io);
});
test('unreadable disguise becomes unknown and fresh recovery needs no cache expiry',()=>{
 const f=fixture();f.write(f.cache+0x1c4n,[0]);assert.equal(f.sample().native_status.disguise.value,true);
 f.denied.add(f.cache);const r=f.sample();assert(r);
 assert.equal(r.native_status.water.known,true);assert.equal(r.native_status.battle.known,true);
 assert.deepEqual([r.native_status.disguise.known,r.native_status.disguise.value,r.native_status.disguise.encoded_byte],[false,null,null]);
 f.denied.clear();f.write(f.cache+0x1c4n,[0xdb]);assert.equal(f.sample().native_status.disguise.value,false);
});
test('bad disguise code guard keeps position and old water/battle contract',()=>{
 const f=fixture();f.write(f.at(apis.disguise.GUARDS[0][0]),[0]);const r=f.sample();assert(r);
 assert.equal(r.native_status.water.known,true);assert.equal(r.native_status.battle.known,true);
 assert.equal(r.native_status.disguise.known,false);assert.match(r.native_status.disguise.reason,/code guard/);
});
test('empty cache resolves the category-1 RID while empty entry and owner mismatch remain unknown',()=>{
 const f=fixture();f.u64(f.at(0x67efa30),0);let r=f.sample();assert(r);
 assert.deepEqual([r.native_status.disguise.known,r.native_status.disguise.value,r.native_status.disguise.encoded_byte],[true,false,0xdb]);
 assert.equal(r.native_status.disguise.reason,'stable original disguise guard via registry');
 f.write(f.cache+0x1c4n,[0]);r=f.sample();assert(r);
 assert.deepEqual([r.native_status.disguise.known,r.native_status.disguise.value,r.native_status.disguise.encoded_byte],[true,true,0]);
 f.u64(f.node+8n,0);r=f.sample();assert(r);
 assert.deepEqual([r.native_status.disguise.known,r.native_status.disguise.value,r.native_status.disguise.encoded_byte],[false,null,null]);
 assert.match(r.native_status.disguise.reason,/actor entry empty/);
 f.u64(f.at(0x67efa30),f.cache);f.u64(f.node+8n,f.cache+0x1000n);r=f.sample();assert(r);
 assert.deepEqual([r.native_status.disguise.known,r.native_status.disguise.value,r.native_status.disguise.encoded_byte],[false,null,null]);
 assert.match(r.native_status.disguise.reason,/actor mismatch/);
});
test('foreign actor context is rejected before any status reader call',()=>{
 const f=fixture();f.activate({actor:String(BigInt(actor)+1n)});assert.equal(f.sample(),null);
 for(const rows of Object.values(f.calls))assert.equal(rows.length,0);
});
test('new scene retains its actual context in the emitted sample',()=>{
 const f=fixture();f.sample();f.activate({scene:'b'.repeat(32),map_id:10001});const r=f.sample();
 assert.equal(r.scene,'b'.repeat(32));assert.equal(r.map_id,10001);assert.equal(f.calls.disguise.length,2);
});
test('ordinary tick throttle does not turn status into a separate cache',()=>{
 const f=fixture();f.tick();assert.equal(f.calls.disguise.length,1);
 f.advance(199);f.tick();assert.equal(f.calls.disguise.length,1);
 f.advance(1);f.tick();assert.equal(f.calls.disguise.length,2);assert.equal(f.calls.water.length,1);
 f.sample();assert.equal(f.calls.disguise.length,3);
});
test('optional battle absence emits the accepted water plus disguise shape',()=>{
 const f=fixture();f.removeReader('battle');const r=f.sample();
 assert.deepEqual(Object.keys(r.native_status).sort(),['disguise','water']);assert.equal(f.calls.battle.length,0);
});
test('optional disguise absence keeps the original water plus battle shape',()=>{
 const f=fixture();f.removeReader('disguise');const r=f.sample();
 assert.deepEqual(Object.keys(r.native_status).sort(),['battle','water']);assert.equal(f.calls.disguise.length,0);
});
test('ASLR relocation flows through real readers and bridge',()=>{
 const f=fixture(0x140000000n),r=f.sample();assert(r);
 assert.equal(r.native_status.disguise.known,true);assert.equal(r.native_status.disguise.value,false);
 assert.equal(r.native_status.water.known,true);assert.equal(r.native_status.battle.known,true);
});
console.log('terrain_disguise_sampling: '+cases+' production bridge + real-reader isolated cases passed');

