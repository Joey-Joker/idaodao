'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'terrain_bridge.js'),'utf8');
function fixture(){
 const memory=new Map(),receivers={},messages=[],calls=[];
 const root=0x20000,world=0x10000,view=0x40000,physics=0x60000,provider=0x70000,secondary=0x30000;
 let now=1000;
 const write=(address,data)=>{for(let i=0;i<data.length;i++)memory.set(address+i,data[i]);};
 const read=(address,length)=>Buffer.from(Array.from({length},(_,i)=>memory.get(address+i)??0));
 const u64=(address,value)=>{const b=Buffer.alloc(8);b.writeBigUInt64LE(BigInt(value));write(address,b);};
 const float=(address,value)=>{const b=Buffer.alloc(4);b.writeFloatLE(value);write(address,b);};
 class P{
  constructor(value){this.value=Number(value);} add(n){return new P(this.value+Number(n));}
  isNull(){return this.value===0;} equals(p){return this.value===p.value;}
  toString(){return '0x'+this.value.toString(16);} readPointer(){return new P(this.readU64());}
  readU64(){return read(this.value,8).readBigUInt64LE();} readU8(){return read(this.value,1)[0];}
  readU32(){return read(this.value,4).readUInt32LE();} readS32(){return read(this.value,4).readInt32LE();}
  readFloat(){return read(this.value,4).readFloatLE();} readByteArray(n){return Uint8Array.from(read(this.value,n)).buffer;}
 }
 for(const[address,bytes]of[
  [0x1a8e7d0,'488bc1488b89600500004885c9750948'],[0x182d240,'488b810001000048059c000000c3cccc'],
  [0x1ab6100,'488b81e8040000c3cccccccccccccccc'],[0x1ab5e10,'8b81bc050000c3'],
  [0x1ab5f40,'488d81bc050000c3'],[0x1ab5720,'8891cd050000c3cccccccccccccccccc']
 ])write(address,Buffer.from(bytes,'hex'));
 const context={scene:'villa',actor:'281475032260657',map_id:260007};
 u64(0x6ee5058,world);u64(world+0x130,root);u64(root,0x54aee18);u64(root+0x508,context.actor);
 u64(0x54aee18+0x1a0,0x1ab5720);u64(root+0x20,secondary);
 for(const[slot,target]of[[0xe8,0x1a8e7d0],[0xb0,0x1ab6100],[0xf0,0x1ab5e10],[0xf8,0x1ab5f40]])u64(secondary+slot,target);
 u64(root+0x578,view);u64(view,0x50000);u64(0x50000+0x1e8,0x182d240);u64(view+0x100,physics);
 float(physics+0x9c,96900);float(physics+0xa0,316944);float(physics+0xa4,0);
 u64(0x67ef350,provider);write(provider+0x225,[1]);write(provider+0x227,[1]);
 const sandbox={Process:{getModuleByName:()=>({base:new P(0x400000)})},ptr:value=>new P(value),
  Date:{now:()=>now},send:payload=>messages.push(payload),recv:(kind,callback)=>{receivers[kind]=callback;},
  NativeFunction:function(target,result,parameters){
   assert.equal(target.value,0x1ab5720);assert.equal(result,'void');
   assert.deepEqual(Array.from(parameters),['pointer','uint8']);
   return(player,value)=>{assert.equal(player.value,root);assert.equal(value,1);calls.push(value);write(root+0x5cd,[value]);};
  }};
 vm.createContext(sandbox);vm.runInContext(source,sandbox,{filename:'terrain_bridge.js'});
 const activate=updates=>receivers.npc_scene_context({payload:{...context,...updates}});
 activate({});
 return{messages,calls,write,float,u64,root,physics,provider,activate,
  job:updates=>receivers.npc_villa_height_recheck({payload:{...context,x:96900,y:316944,physical_z:50117.375,layer:0,...updates}}),
  tick:()=>sandbox.__offlineNpcTerrainTick(),advance:ms=>{now+=ms;},
  flag:()=>read(root+0x5cd,1)[0],z:()=>read(physics+0xa4,4).readFloatLE()};
}
let cases=0;
function test(name,run){run();cases++;}
test('validated original flag setter runs once without writing coordinates',()=>{
 const f=fixture();f.job({});f.tick();assert.equal(f.calls.length,1);assert.equal(f.flag(),1);assert.equal(f.z(),0);
 assert.equal(f.messages.find(r=>r.kind==='npc_villa_height_recheck_result').result,'rearmed');
 f.job({});f.tick();assert.equal(f.calls.length,1);
});
test('stale scopes and invalid boundary values never call native code',()=>{
 for(const updates of[{scene:'old'},{actor:'281475032260659'},{map_id:10001},{x:NaN},{physical_z:Infinity},{physical_z:0},{layer:256}]){
  const f=fixture();f.job(updates);f.tick();assert.equal(f.calls.length,0);
 }
});
test('scene changes drop queued work',()=>{const f=fixture();f.job({});f.activate({scene:'next'});f.tick();assert.equal(f.calls.length,0);});
test('terrain readiness waits within the bounded scene lifetime',()=>{
 const f=fixture();f.write(f.provider+0x227,[0]);f.job({});f.tick();assert.equal(f.calls.length,0);
 f.write(f.provider+0x227,[1]);f.tick();assert.equal(f.calls.length,1);
});
test('expired requests cannot invoke the original setter',()=>{
 const f=fixture();f.job({});f.advance(3001);f.tick();assert.equal(f.calls.length,0);
 assert.equal(f.messages.find(r=>r.kind==='npc_villa_height_recheck_result').result,'expired');
});
test('grounded actors, pending queries and movement remain with the original controller',()=>{
 for(const change of[f=>f.float(f.physics+0xa4,50117.375),f=>f.write(f.root+0x5cd,[1]),f=>f.float(f.physics+0x9c,97100),f=>f.write(f.root+0x514,[1])]){
  const f=fixture();change(f);f.job({});f.tick();assert.equal(f.calls.length,0);
 }
});
test('modified setter bytes or vtable slot are rejected before invocation',()=>{
 for(const change of[f=>f.write(0x1ab5720,[0x90]),f=>f.u64(0x54aee18+0x1a0,0x1ab5730)]){
  const f=fixture();change(f);f.job({});f.tick();assert.equal(f.calls.length,0);
  assert.equal(f.messages.find(r=>r.kind==='npc_villa_height_recheck_result').result,'rejected');
 }
});
console.log(JSON.stringify({suite:'production-villa-height-recheck-vm',cases,passed:cases,
 scope:'actual terrain_bridge.js in synthetic memory; original flag call is a spy; no game physics simulation'}));
