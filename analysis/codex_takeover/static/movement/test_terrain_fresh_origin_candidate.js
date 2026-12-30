// Exercise the production bridge under isolated pointer/native mocks;no Frida.
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const path=require('node:path');
const file=path.join(__dirname,'..','npc','terrain_bridge.js');
const code=fs.readFileSync(file,'utf8'),api=require(file);
const actor='281475032260659',context={scene:'a'.repeat(32),actor,map_id:10034};
const job=(points=[{key:'entry-motion:1:2:0',x:1000,y:1000,layer:0}])=>({...context,request_id:'q',seed_z:500,points});
assert.equal(api.freshRollOrigin(job(),context),true);
assert.equal(api.freshRollOrigin(job([{key:'air-entry-land:1',x:1000,y:1000,layer:0}]),context),true);
for(const bad of [{...job(),actor:'1'},{...job(),scene:'foreign'},job([{key:'npc:1'}]),job([]),job([{key:'entry-motion:1:2:0'}, {key:'npc:2'}])])
 assert.equal(Boolean(api.freshRollOrigin(bad,context)),false);

const pointers=new Map(),ints=new Map(),floats=new Map(),bytes=new Map(),byteReadSequences=new Map(),messages=[],receivers={};
class P{
 constructor(v){this.v=BigInt(v)} add(n){return new P(this.v+BigInt(n))} isNull(){return this.v===0n}
 equals(p){return this.v===p.v} toString(){return '0x'+this.v.toString(16)}
 readPointer(){return new P(pointers.get(this.v)||0n)}
 readByteArray(n){const b=Buffer.from(bytes.get(this.v)||'00'.repeat(n),'hex');return b.buffer.slice(b.byteOffset,b.byteOffset+n)}
 readU8(){
  const sequence=byteReadSequences.get(this.v);
  if(sequence){assert(sequence.length>0,'unexpected extra readU8 at '+this);return sequence.shift();}
  return Number(ints.get(this.v)||0);
 }
 readU32(){return Number(ints.get(this.v)||0)} readS32(){return Number(ints.get(this.v)||0)}
 readU64(){return BigInt(ints.get(this.v)||0n)}
 readFloat(){return floats.get(this.v)||0} writeFloat(v){floats.set(this.v,v)}
 writeByteArray(v){bytes.set(this.v,Buffer.from(v).toString('hex'))}
 writeU8(v){ints.set(this.v,v)}
}
const ptr=v=>new P(v),put=(a,v)=>pointers.set(BigInt(a),BigInt(v)),setFloat=(a,v)=>floats.set(BigInt(a),v);
for(const [a,b]of [
 [0x1a8e7d0,'488bc1488b89600500004885c9750948'],[0x182d240,'488b810001000048059c000000c3cccc'],
 [0x1ab6100,'488b81e8040000c3cccccccccccccccc'],[0x265f130,'40534883ec50488b0513021904498bd8'],
 [0x1ab5e10,'8b81bc050000c3'.padEnd(32,'c')],[0x1ab5f40,'488d81bc050000c3'.padEnd(32,'c')]])bytes.set(BigInt(a),b);
put(0x6ee5058,0x10000);put(0x10130,0x20000);put(0x20000,0x54aee18);put(0x20020,0x30000);
put(0x300e8,0x1a8e7d0);put(0x300b0,0x1ab6100);put(0x20578,0x40000);put(0x40000,0x50000);
put(0x300f0,0x1ab5e10);put(0x300f8,0x1ab5f40);ints.set(0x205dcn,0);
put(0x501e8,0x182d240);put(0x40100,0x60000);put(0x67ef350,0x70000);
ints.set(0x20508n,BigInt(actor));setFloat(0x6009c,1000);setFloat(0x600a0,1000);setFloat(0x600a4,1000);
let heightCalls=0,landingCalls=0,now=1000,bossPointer=0xa0000;
const voiceCalls=[],damageCalls=[];
const flightCalls=[],leaderId=281475032260660n;
const buffContainers=new Map([[BigInt(actor),0xe0000],[leaderId,0xf0000]]);
let leaderPointer=0x100000;
const sandbox={Process:{getModuleByName:()=>({base:ptr(0x400000)})},Uint8Array,Date:{now:()=>now},
 ptr,uint64:BigInt,Memory:{alloc:()=>ptr(0x80000),allocUtf8String:value=>value},
 send:p=>messages.push(p),recv:(type,callback)=>{receivers[type]=callback},
 NativeFunction:function(address){
 if(address.v===0x265d780n)return rid=>ptr(rid===leaderId?leaderPointer:bossPointer);
 if(address.v===0x19d58f0n)return (kind,rid)=>{
   assert.equal(kind,1);return ptr(buffContainers.get(rid)||0);
 };
 if(address.v===0x1a4ac50n)return (player,state,rid)=>{
   assert.equal(player.v,0x20000n);assert.equal(state,46);assert.equal(rid,leaderId);
   assert.equal(player.add(0x3600).readPointer().isNull(),true);
   flightCalls.push(['attach']);put(0x23600,0x130000);put(0x130000,0x56b83c8);
   ints.set(0x130008n,BigInt(actor));ints.set(0x130010n,leaderId);
 };
 if(address.v===0x1a4b6c0n)return (player,state,rid)=>{
   assert.equal(player.v,0x20000n);assert.equal(state,46);assert.equal(rid,leaderId);
   assert.equal(player.add(0x3600).readPointer().v,0x130000n);
   flightCalls.push(['detach']);put(0x23600,0);
 };
 if(address.v===0x2e3a080n)return (link,seconds)=>{
   assert.equal(link.v,0x130000n);flightCalls.push(['move',seconds]);
 };
 if(address.v===0x19e5d80n)return(manager,source,target,style,amount,text,optional)=>{
   assert.equal(manager.v,0xc0000n);
   assert.equal(text.add(15).readU8(),15);
   assert(optional.isNull());
   damageCalls.push([source,target,style,amount]);
 };
 if(address.v===0x1a2e8a0n)return(actor,chat)=>voiceCalls.push([actor.v,chat]);
 if(address.v===0x288ae90n)return(event)=>{voiceCalls.push(event);return 1;};
 if(address.v===0x2f5d2b0n)return control=>{
   assert.equal(control.v,0x90000n);landingCalls++;ints.set(0x90018n,0x20001);
 };
 assert.equal(address.v,0x265f130n);return()=>{
   heightCalls++;if(heightCalls===4)setFloat(0x6009c,1100);return 1;
 }}};
vm.createContext(sandbox);vm.runInContext(code,sandbox);
receivers.npc_scene_context({payload:context});
assert.equal(api.makePlayerSample(context,actor,[1000,1000,1000],2),null);
for(const layer of [null,-1,256,.5,NaN,Infinity,'1',true])
 assert.equal(api.makePlayerSample(context,actor,[1000,1000,1000],2,layer),null);
// Exercise samplePlayer itself: unchanged XYZ must carry each native layer byte.
for(const layer of [0,1,255]){
 ints.set(0x205dcn,layer);
 const reads=[layer,layer];byteReadSequences.set(0x205dcn,reads);
 const start=messages.length,sample=sandbox.__offlineNpcTerrainPlacementSample();
 assert(sample);assert.deepEqual([...sample.position],[1000,1000,500,layer]);
 assert.deepEqual([...sample.physical_position],[1000,1000,1000]);assert.equal(sample.z_factor,2);
 assert.equal(reads.length,0);byteReadSequences.delete(0x205dcn);
 assert.equal(messages.length,start+1);assert.equal(messages.at(-1),sample);
}
const assertLayerRejected=reason=>{
 const start=messages.length;assert.equal(sandbox.__offlineNpcTerrainPlacementSample(),null);
 const emitted=messages.slice(start);
 assert.equal(emitted.filter(p=>p.kind==='npc_player_sample').length,0);
 assert.equal(emitted.length,1);assert.equal(emitted[0].kind,'npc_player_sample_unavailable');
 assert.equal(emitted[0].reason,'Error: '+reason);
 assert.equal(sandbox.__offlineNpcTerrainPlacementContext(),null);
};
for(const [address,prefixLength]of [[0x1ab5e10n,14],[0x1ab5f40n,16]]){
 const good=bytes.get(address);
 bytes.set(address,good.slice(0,prefixLength-2)+'90'+good.slice(prefixLength));
 assertLayerRejected('position getter signature '+address.toString(16));
 bytes.set(address,good);assert(sandbox.__offlineNpcTerrainPlacementSample());
 // Bytes beyond the verified prefix do not participate in the guard.
 bytes.set(address,good.slice(0,prefixLength).padEnd(32,'0'));
 assert.equal(sandbox.__offlineNpcTerrainPlacementSample().position[3],255);
 bytes.set(address,good);
}
for(const [slot,good,bad]of [[0x300f0,0x1ab5e10,0x1ab5f40],[0x300f8,0x1ab5f40,0x1ab5e10]]){
 put(slot,bad);assertLayerRejected('local player position/RID/layer vtable');
 put(slot,good);assert(sandbox.__offlineNpcTerrainPlacementSample());
}
ints.set(0x205dcn,0);
const changingLayerReads=[0,1];byteReadSequences.set(0x205dcn,changingLayerReads);
assertLayerRejected('local player/layer changed during sample');
assert.equal(changingLayerReads.length,0);byteReadSequences.delete(0x205dcn);
assert.equal(sandbox.__offlineNpcTerrainPlacementSample().position[3],0);
// Restore the original harness's initial sampling clock before its tick tests.
receivers.npc_scene_context({payload:context});
console.log('PASS production samplePlayer layers 0/1/255, required byte bounds, getter prefixes, F0/F8 guards and layer-change rejection');
// The ordinary-map client can have a valid scene while the actor map cache is unset.
put(0x67efa30,0xb0000);ints.set(0xb0898n,(0xffffffff^0xa59cf5b6)>>>0);
put(0x67f0dd8,0xb1000);put(0xb1040,0xc0000);put(0xc0010,0xc1000);ints.set(0xc0018n,8);
bytes.set(0x19e5d80n,'488bc4448948204c8940184889501055');
bytes.set(0x265d780n,'48895c240848896c2410488974241857');
const damageJob={...context,hits:[{target:'562949953425775',amount:1967,critical:true}]};
receivers.npc_damage_numbers({payload:{...damageJob,scene:'stale'}});
receivers.npc_damage_numbers({payload:damageJob});
sandbox.__offlineNpcTerrainTick();
assert.deepEqual(damageCalls,[[BigInt(actor),562949953425775n,2,1967]]);
messages.length=0;
now+=200;
const points=Array.from({length:4},(_,i)=>({key:`entry-motion:1:2:${i}`,x:1000+i*100,y:1000,layer:0}));
receivers.npc_height_query({payload:job(points)});
sandbox.__offlineNpcTerrainTick();
const samples=messages.filter(p=>p.kind==='npc_player_sample');
assert.equal(heightCalls,4);assert.equal(samples.length,2);
assert.equal(samples[0].position[0],1000);assert.equal(samples[1].position[0],1100);
const heightIndex=messages.findIndex(p=>p.kind==='npc_height_result');
assert.equal(messages[heightIndex-1].kind,'npc_player_sample');
assert.equal(messages[heightIndex-1].position[0],1100);
// A normal NPC query inside the same200ms does not bypass ordinary sampling.
receivers.npc_height_query({payload:{...job(),request_id:'ordinary',points:[{key:'npc:1',x:1000,y:1000,layer:0}]}});
sandbox.__offlineNpcTerrainTick();
assert.equal(messages.filter(p=>p.kind==='npc_player_sample').length,2);
now+=201;sandbox.__offlineNpcTerrainTick();
assert.equal(messages.filter(p=>p.kind==='npc_player_sample').length,3);
// Optional heading observes the original logical getter's E0 vector. A bad
// signature loses only that fact, preserving the established position path.
for(const [a,b]of [[0x1a91640,'40534883ec20488bc1488bda488b8960'],
 [0x182d6f0,'488b81000100004805e0000000c3cccc'],[0x182d5a0,'488b8900010000e9440a0500cccccccc'],
 [0x187dff0,'48895c24084889742410574883ec20f3']])bytes.set(BigInt(a),b);
put(0x300d0,0x1a91640);put(0x50230,0x182d6f0);put(0x50228,0x182d5a0);
setFloat(0x600e0,0);setFloat(0x600e4,1);setFloat(0x600d8,1);setFloat(0x600dc,0);
now+=201;sandbox.__offlineNpcTerrainTick();
let last=messages.filter(p=>p.kind==='npc_player_sample').at(-1);
assert.equal(last.native_facing.known,true);assert.deepEqual([...last.native_facing.vector],[0,1]);
assert.deepEqual([...last.native_facing.physical_vector],[1,0]);assert.equal(last.position[0],1100);
bytes.set(0x182d6f0n,'00'.repeat(16));now+=201;sandbox.__offlineNpcTerrainTick();
last=messages.filter(p=>p.kind==='npc_player_sample').at(-1);
assert.equal(last.native_facing.known,false);assert.equal(last.position[0],1100);
assert.equal(api.makeFacingSample([0,0],[0,1],0),null);
assert.equal(api.makeFacingSample([NaN,1],[0,1],0),null);
assert.equal(api.makeFacingSample([0,1],[0,1],3),null);
console.log('PASS scope/key guards, actual forced owned refresh ordering, normal200ms throttle and existing-height-only native call');
console.log('PASS optional original logical facing; physical vector kept separate; guard failure preserves positions');

const idleSample=()=>{
 now+=201;sandbox.__offlineNpcTerrainTick();
 return messages.filter(p=>p.kind==='npc_player_sample').at(-1).native_paired_flight_idle;
};
assert.equal(idleSample(),undefined);
bytes.set(0x1b25d83n,'488b88480e00004885c97411488b01ff');
assert.equal(idleSample().mode,null);
put(0x20e48,0xd0000);put(0xd0008,0x20000);
put(0x54aecb8,0x102d460);put(0x54aed08,0x72a7e0);
bytes.set(0x102d460n,'b803000000c3cccccccccccccccccccc');
bytes.set(0x72a7e0n,'b806000000c3cccccccccccccccccccc');
put(0xd0000,0x54aeca8);assert.equal(idleSample().mode,3);
put(0xd0000,0x54aecf8);assert.equal(idleSample().mode,6);
put(0xd0008,0x20010);assert.equal(idleSample(),undefined);
put(0xd0008,0x20000);put(0x54aed08,0x102d460);assert.equal(idleSample(),undefined);
put(0xd0000,0x54aeca8);bytes.set(0x102d460n,'00'.repeat(16));assert.equal(idleSample(),undefined);
console.log('PASS scoped action modes; null component and unavailable samples stay distinct');
const movementSlot=()=>{
 now+=201;sandbox.__offlineNpcTerrainTick();
 return messages.filter(p=>p.kind==='npc_player_sample').at(-1).native_move_link_free;
};
assert.equal(movementSlot(),undefined);
bytes.set(0x1a4b49en,'488b8f003600004885c97412488b01ba');
assert.equal(movementSlot(),true);
put(0x23600,0xd1000);assert.equal(movementSlot(),false);
put(0x23600,0);
console.log('PASS original movement-link slot reports free, occupied, or unavailable');

for(const [a,b]of [[0x1a34500,'40534883ec208b8124050000488bd985'],
 [0x6e6630,'8b4118c3cccccccccccccccccccccccc'],[0x2f5d2b0,'40534883ec30488b4110488bd980b835']])bytes.set(BigInt(a),b);
put(0x30250,0x1a34500);put(0x20da0,0x90000);put(0x90000,0x56c8e80);put(0x90010,0x20000);
put(0x56c91e0,0x6e6630);put(0x56c8eb8,0x2f5d2b0);ints.set(0x90018n,0x40004);
now+=201;sandbox.__offlineNpcTerrainTick();
assert.equal(messages.filter(p=>p.kind==='npc_player_sample').at(-1).native_air.touchdown_ready,true);
bytes.set(0x2f58a30n,'f30f10442428f30f1181a0010000f30f');
bytes.set(0x2f5928bn,'8b4b1881f9000010000f8fac0000000f');
put(0x56c9090,0x2f58a30);ints.set(0x90018n,0x40002);
for(const [offset,value] of [[0x198,900],[0x19c,600],[0x1a0,-200],[0x264,-1000]])
 setFloat(0x90000+offset,value);
now+=201;sandbox.__offlineNpcTerrainTick();
assert.deepEqual([...messages.filter(p=>p.kind==='npc_player_sample').at(-1).native_air.motion],
 [0x40002,900,600,-200,-1000]);
ints.set(0x90018n,0x40004);
const contactStart=messages.length;
receivers.npc_height_query({payload:job([{key:'air-entry-land:1',x:1100,y:1000,layer:0}])});
sandbox.__offlineNpcTerrainTick();
const contactMessages=messages.slice(contactStart),contactSample=contactMessages.findIndex(p=>p.kind==='npc_player_sample');
assert(contactSample>=0&&contactSample<contactMessages.findIndex(p=>p.kind==='npc_height_result'));
assert.equal(contactMessages[contactSample].native_air.touchdown_ready,true);
for(const [address,bad]of [[0x20550,0x1],[0x20580,0x40000],[0x90010,0x1]]){
 put(address,bad);now+=201;sandbox.__offlineNpcTerrainTick();
 assert.equal(messages.filter(p=>p.kind==='npc_player_sample').at(-1).native_air.touchdown_ready,false);
 put(address,address===0x90010?0x20000:0);
}
for(const address of [0x2163e,0x23674,0x21635]){
 ints.set(BigInt(address),1);now+=201;sandbox.__offlineNpcTerrainTick();
 assert.equal(messages.filter(p=>p.kind==='npc_player_sample').at(-1).native_air.touchdown_ready,false);
 ints.set(BigInt(address),0);
}
const landing={...context,x:1100,y:1000,physical_z:976,z_factor:2};
for(const job of [{...landing,actor:'1'},{...landing,x:1200},{...landing,physical_z:850}]){
 receivers.npc_air_touchdown({payload:job});sandbox.__offlineNpcTerrainTick();
 assert.equal(landingCalls,0);
}
receivers.npc_air_touchdown({payload:landing});now+=401;sandbox.__offlineNpcTerrainTick();
assert.equal(landingCalls,0);
receivers.npc_air_touchdown({payload:landing});sandbox.__offlineNpcTerrainTick();
assert.equal(landingCalls,1);
assert.equal(messages.filter(p=>p.kind==='npc_player_sample').at(-1).native_air.value,false);
assert.equal(messages.filter(p=>p.kind==='npc_player_sample').at(-1).native_air.touchdown_ready,false);
sandbox.__offlineNpcTerrainTick();assert.equal(landingCalls,1);
console.log('PASS exact scoped on-foot landing, guarded original transition, observed Air clear, no repeat');

for(const [a,b]of [[0x265d780,'48895c240848896c2410488974241857'],
 [0x1a2e8a0,'488bc45556574154415541564157488d'],
 [0x288ae90,'40534883ec20488b15bba16504488bd9']])bytes.set(BigInt(a),b);
put(0x67efa30,0xb0000);put(0x10748,0xb8000);
ints.set(0xb0898n,(10034^0xa59cf5b6)>>>0);
ints.set(0xa3798n,10105649);ints.set(0xc3798n,10105649);
const voice={...context,npc_actor:'562949953421313',template:10105649,chat:6128,event:null,delay_ms:100};
receivers.npc_boss_voice({payload:{...voice,scene:'wrong'}});
sandbox.__offlineNpcTerrainTick();assert.equal(voiceCalls.length,0);
receivers.npc_boss_voice({payload:voice});
sandbox.__offlineNpcTerrainTick();assert.equal(voiceCalls.length,0);
now+=100;sandbox.__offlineNpcTerrainTick();assert.deepEqual(voiceCalls,[[0xa0000n,6128]]);
receivers.npc_boss_voice({payload:voice});
sandbox.__offlineNpcTerrainTick();bossPointer=0xc0000;
now+=100;sandbox.__offlineNpcTerrainTick();assert.equal(voiceCalls.length,1);
receivers.npc_boss_voice({payload:{...voice,chat:null,event:'voice_longshoushan_b-09',delay_ms:0}});
sandbox.__offlineNpcTerrainTick();assert.equal(voiceCalls.at(-1),'voice_longshoushan_b-09');
console.log('PASS original chat/audio dispatch, native speaker identity, expiry and scene checks');

for(const [va,sig]of [[0x19d58f0,'48895c2408574883ec20488bfa8bd9e8'],
 [0x2f8db76,'488b9ea0030000483b9ea80300007449'],[0x2f8db8c,'80bbab00000000752a3bc57526488b4f'],
 [0x19fc303,'ff8184350000e842e90400488b471048'],[0x1a4b3b5,'4c89a7f0350000e933020000b001ebde'],
 [0x1a4ac50,'488bc489501055565741544155415641'],[0x1a4b49e,'488b8f003600004885c97412488b01ba'],
 [0x1a4b6c0,'488bc4565741564883ec7048c740d8fe'],[0x1a4bd42,'488b8b003600004885c90f8425020000'],
 [0x2e3a080,'40555741564157488d6c24c14881ecf8']])bytes.set(BigInt(va),sig);
put(0x56b83c8,0x2e3a080);put(0x67ef898,0x110000);setFloat(0x11011c,100);
ints.set(0x20bc4n,1);ints.set(0x23584n,1);ints.set(0x103580n,1);ints.set(0x1035f0n,BigInt(actor));
put(0xe03a0,0x120000);put(0xe03a8,0x1200b0);ints.set(0x120000n,18091);ints.set(0x120004n,leaderId);
ints.set(0x12000cn,101);
put(0xf03a0,0x121000);put(0xf03a8,0x1210b0);ints.set(0x121000n,18090);ints.set(0x121004n,BigInt(actor));
ints.set(0x12100cn,201);
const tickFlight=(ms=16)=>{now+=ms;sandbox.__offlineNpcTerrainTick();};
bytes.set(0x2e3a080n,'00'.repeat(16));tickFlight();assert.deepEqual(flightCalls,[]);
bytes.set(0x2e3a080n,'40555741564157488d6c24c14881ecf8');
for(const [address,bad,good]of [[0x23584n,0,1],[0x1200abn,1,0],[0x1035f0n,1n,BigInt(actor)],
 [0x121004n,281475032260661n,BigInt(actor)]]){
 ints.set(address,bad);tickFlight();assert.deepEqual(flightCalls,[]);ints.set(address,good);
}
put(0x23600,0x140000);tickFlight();assert.deepEqual(flightCalls,[]);
put(0x23600,0);tickFlight();tickFlight(40);
assert.deepEqual(flightCalls,[['attach'],['move',0],['move',.04]]);
const sampledFlight=()=>sandbox.__offlineNpcTerrainPlacementSample()?.native_paired_flight_link;
assert.deepEqual({...sampledFlight()},{policy:'original-paired-flight-component',source:String(leaderId),serial:101});
put(0xe03a8,0x120001);tickFlight(201);tickFlight(201);
assert.equal(messages.filter(p=>p.kind==='npc_paired_flight_link_error').length,1);
assert.equal(messages.at(-1).kind,'npc_player_sample');
assert.equal(flightCalls.length,3);
put(0xe03a8,0x1200b0);
leaderPointer=0;tickFlight();assert.deepEqual(flightCalls.at(-1),['detach']);
assert.equal(sampledFlight(),undefined);
leaderPointer=0x100000;tickFlight();assert.deepEqual(flightCalls.slice(-2),[['attach'],['move',0]]);
put(0xe03a8,0x120000);tickFlight();assert.deepEqual(flightCalls.at(-1),['detach']);
put(0xe03a8,0x1200b0);ints.set(0x12000cn,102);tickFlight();
assert.deepEqual(flightCalls.slice(-2),[['attach'],['move',0]]);
const movedScene={...context,scene:'b'.repeat(32)};
receivers.npc_scene_context({payload:movedScene});tickFlight();assert.deepEqual(flightCalls.at(-1),['detach']);
const detached=flightCalls.length;tickFlight();assert.equal(flightCalls.length,detached);
ints.set(0x12000cn,103);tickFlight();assert.deepEqual(flightCalls.slice(-2),[['attach'],['move',0]]);
put(0x23600,0x140000);tickFlight();assert.equal(flightCalls.length,detached+2);
assert.equal(sampledFlight(),undefined);
put(0x23600,0x130000);tickFlight();
assert.equal(sampledFlight()?.serial,103);assert.equal(flightCalls.length,detached+2);
put(0x23600,0x140000);
receivers.npc_scene_context({payload:null});tickFlight();assert.equal(ptr(0x23600).readPointer().v,0x140000n);
console.log('PASS paired-flight original install, attributed per-tick update and instance-scoped removal');
