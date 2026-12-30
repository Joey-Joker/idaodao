'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const file=path.resolve(__dirname,'../../identity_context_bridge.js'),code=fs.readFileSync(file,'utf8');
// Enumerate broad literals first. A32-only regex silently omits a broken15B
// guard and can seed the fake image from the very mistake under test.
const retainedGuards=JSON.parse(fs.readFileSync(path.resolve(__dirname,'identity_context_native_guards.json'),'utf8'));
const expectedGuards=[...retainedGuards.guards,...retainedGuards.area_guards];
const actualGuards=Array.from(code.matchAll(/\[(0x[0-9a-f]+),'([0-9a-f]+)'\]/g),m=>({va:m[1],bytes:m[2]}));
assert.equal(actualGuards.length,12,'all guard literals must be discovered');
assert.equal(new Set(actualGuards.map(g=>g.va)).size,12,'guard VAs unique');
assert.deepEqual(actualGuards,expectedGuards,'every exact16-byte guard must equal independently retained native prefix');
for(const guard of actualGuards)assert.equal(guard.bytes.length,32,`${guard.va} must guard16 bytes`);
const {createQueue,validContext,validCommand}=require(file),actor='281474976985616',scope={scene:'owned-scene',actor,map_id:10011};
const command=(i=1,extra={})=>({...scope,token:i.toString(16).padStart(32,'0'),...extra});
assert(validContext(scope));assert(validCommand(command()));
assert(validCommand(command(1,{achievement_areas:[80173,80218,80220]})));
for(const areas of [[],[0],[80173,80173],[true],Array(65).fill(80173)])assert(!validCommand(command(1,{achievement_areas:areas})));
assert(!validCommand(command(1,{address:'0x1234'})));assert(!validContext({...scope,actor:'562949953421313'}));
let now=0,calls=0;const q=createQueue({clock:()=>now});q.setContext(scope);
for(let i=1;i<=16;i++)assert(q.enqueue(command(i)));q.enqueue(command(17));assert.equal(q.drain()[0].reason,'queue_full');
q.tick(()=>{calls++;return {ok:true};});assert.equal(calls,2);assert.equal(q.size(),14);q.drain();
now=1500;q.tick(()=>{throw Error('expired must not execute');});assert.equal(q.size(),0);assert.equal(q.drain().length,14);
q.enqueue(command(18));q.setContext(null);assert.equal(q.drain()[0].reason,'context_revoked');
q.setContext(scope);q.enqueue(command(19));q.tick(()=>({ok:true}));q.drain();q.enqueue(command(19));q.tick(()=>{throw Error('duplicate must not execute');});assert(q.drain()[0].duplicate);

function runtime(change={}){
 const mem=new Map(),received={},events=[],native=[],constructed=[];let wall=1793539200000;
 const address=v=>typeof v==='string'?BigInt(v):BigInt(v);
 function bytes(p,b){for(let i=0;i<b.length;i++)mem.set((address(p)+BigInt(i)).toString(),b[i]);}
 function u64(p,v){let b=Buffer.alloc(8);b.writeBigUInt64LE(BigInt(v));bytes(p,b);}
 function i32(p,v){let b=Buffer.alloc(4);b.writeInt32LE(v);bytes(p,b);}
 function f32(p,v){let b=Buffer.alloc(4);b.writeFloatLE(v);bytes(p,b);}
 function P(v){this.v=address(v);}
 P.prototype.add=function(n){return new P(this.v+BigInt(n));};P.prototype.sub=function(v){return new P(this.v-(v instanceof P?v.v:BigInt(v)));};
 P.prototype.isNull=function(){return this.v===0n;};P.prototype.equals=function(p){return p instanceof P&&p.v===this.v;};P.prototype.compare=function(p){return this.v<p.v?-1:this.v>p.v?1:0;};P.prototype.toString=function(){return '0x'+this.v.toString(16);};
 P.prototype.readByteArray=function(n){return Uint8Array.from({length:n},(_,i)=>mem.get((this.v+BigInt(i)).toString())||0).buffer;};
 const buffer=p=>Buffer.from(p.readByteArray(8));
 P.prototype.readPointer=function(){return new P(buffer(this).readBigUInt64LE());};P.prototype.readU64=function(){return buffer(this).readBigUInt64LE();};P.prototype.readS64=function(){return buffer(this).readBigInt64LE();};
 P.prototype.readU32=function(){return buffer(this).readUInt32LE();};P.prototype.readS32=function(){return buffer(this).readInt32LE();};P.prototype.readU8=function(){return buffer(this)[0];};P.prototype.readFloat=function(){return buffer(this).readFloatLE();};
 const world=0x10000000n,player=0x10010000n,pvt=0x10020000n,view=0x10030000n,vvt=0x10040000n,physics=0x10050000n,provider=0x10060000n;
 const manager=0x10070000n,network=0x10080000n,clock=0x10090000n,clocktable=0x100a0000n,row=0x100b0000n,weights=0x100c0000n;
 u64(0x6ee5058,world);u64(world+0x130n,player);u64(player,0x54aee18);u64(player+0x20n,pvt);u64(pvt+0xe8n,0x1a8e7d0);u64(pvt+0xb0n,0x1ab6100);u64(player+0x508n,actor);
 i32(0x67ef9e4,10011);u64(player+0x578n,view);u64(view,vvt);u64(vvt+0x1e8n,0x182d240);u64(view+0x100n,physics);
 f32(physics+0x9cn,12345.5);f32(physics+0xa0n,67890.75);f32(physics+0xa4n,112.3);u64(0x67ef350,provider);
 u64(0x67efa50,manager);u64(0x67f0fc0,0x11000000);i32(manager+0x128n,7);u64(manager+0x120n,0x11010000);i32(manager+0x150n,7);u64(manager+0x148n,0x11020000);
 u64(0x67efa28,network);u64(0x67f06a8,clock);u64(world+0x838n,clocktable);u64(clocktable+0x20n,row);i32(row+4n,20);u64(row+8n,weights);u64(row+0x10n,weights+96n);u64(row+0x18n,weights+96n);f32(clock+0x94n,change.badClock?0:1200);
 for(let i=0;i<24;i++)i32(weights+BigInt(i*4),i<20?4:5);
 for(const guard of expectedGuards)bytes(BigInt(guard.va),Buffer.from(guard.bytes,'hex'));
 if(change.areas){u64(0x67efab8,0x13000000);u64(0x13000038,0x13010000);i32(0x13000040,7);u64(0x67efa30,0x13020000);}
 if(change.badSignature)bytes(0x1da23f0,Buffer.alloc(16));
 if(change.badSignatureVA)bytes(BigInt(change.badSignatureVA),Buffer.alloc(16));
 if(change.badActor)u64(player+0x508n,BigInt(actor)+1n);if(change.badMap)i32(0x67ef9e4,10002);
 if(change.atlas){const table=0x12000000n,node=0x12010000n,second=0x12020000n,def=0x12030000n,def2=0x12040000n;u64(world+0x7b8n,table);u64(table+0xc8n,node);i32(node+0x20n,10058);u64(node+0x28n,def);u64(node,second);i32(second+0x20n,11203);u64(second+0x28n,def2);for(const [p,id]of[[def,10058],[def2,11203]]){i32(p,id);i32(p+0xcn,57);i32(p+0x10n,17);i32(p+0x14n,19);}}
 function NativeFunction(p,ret,args,abi){constructed.push(p.v);assert.equal(abi,'win64');if(p.v===0x1da1d00n){assert.equal(ret,'uint8');assert.deepEqual(Array.from(args),['pointer','int']);return(m,map)=>{native.push(['loaded',m.v,map]);assert.equal(m.v,manager);assert.equal(map,10011);if(change.changeAfterLoaded)i32(0x67ef9e4,10002);return change.notLoaded?0:1;};}if(p.v===0x1da23f0n){assert.equal(ret,'int');assert.deepEqual(Array.from(args),['pointer','int','float','float','pointer']);return(m,map,x,y,data)=>{native.push(['region',m.v,map,x,y,data.v]);assert.equal(m.v,manager);assert.equal(map,10011);assert.equal(x,Math.fround(12345.5/100));assert.equal(y,Math.fround(67890.75/100));assert.equal(data.v,0n);return 7;};}
  if(p.v===0x19d58f0n){assert.equal(ret,'pointer');assert.deepEqual(Array.from(args),['int','uint64']);return(kind,rid)=>{native.push(['cache',kind,rid]);assert.equal(kind,1);assert.equal(String(rid),actor);return new P(change.wrongCache?0x13030000:0x13020000);};}
  if(p.v===0x1f76b90n){assert.equal(ret,'uint8');assert.deepEqual(Array.from(args),['pointer','int','int','int','int']);return(m,unused,area,x,y)=>{native.push(['area',area]);assert.equal(m.v,0x13000000n);assert.equal(unused,0);assert.equal(x,12345);assert.equal(y,67890);if(change.changeAfterArea)i32(0x67ef9e4,10002);return area===80173?1:0;};}
  throw Error('arbitrary native function forbidden');}
 class TestDate extends Date{static now(){return wall;}}
 const sandbox={Process:{getModuleByName:()=>({base:new P(0x400000)})},NativeFunction,ptr:v=>new P(v),recv:(kind,cb)=>received[kind]=cb,send:e=>events.push(e),Date:TestDate,Uint8Array,Map,Set,BigInt,Math,Number,Array,Object,Error};
 vm.runInNewContext(code,sandbox);received.identity_context_scope({payload:scope});
 received.identity_context_command({payload:command(50,change.atlas?{atlas_id:151,condition_pairs:[[10058,0],[11203,0]]}:change.areas?{achievement_areas:[80173,80218,80220]}:{})});
 assert.equal(native.length,0,'receiver must never execute native code');assert.equal(constructed.length,0);
 if(change.revoked)received.identity_context_scope({payload:null});
 sandbox.__offlineIdentityContextTick();
 return {events,native,constructed};
}
let r=runtime();assert.equal(r.native.length,2);let result=r.events.find(e=>e.kind==='identity_context_result');assert(result.ok);assert.equal(result.region_id,7);assert.deepEqual(Array.from(result.position),[12345,67890,56,0]);
r=runtime({notLoaded:true});assert.equal(r.native.length,1);assert.equal(r.events.at(-1).reason,'native_region_not_loaded');
for(const bad of['badSignature','badActor','badMap','badClock','revoked']){r=runtime({[bad]:true});assert.equal(r.native.length,0,bad);assert(!r.events.some(e=>e.kind==='identity_context_result'&&e.ok),bad);}
for(const guard of retainedGuards.guards){r=runtime({badSignatureVA:guard.va});assert.equal(r.native.length,0,guard.va);assert.equal(r.constructed.length,0,guard.va);assert.equal(r.events.at(-1).reason,'native_signature_'+BigInt(guard.va).toString(16));}
r=runtime({changeAfterLoaded:true});assert.equal(r.native.length,1);assert(!r.events.at(-1).ok);
r=runtime({atlas:true});result=r.events.find(e=>e.kind==='identity_context_result');assert(result.ok);assert.equal(result.condition_definitions.length,2);assert.equal(result.condition_definitions[1].id,11203);assert.equal(result.condition_definitions[0].raw.length,56);
r=runtime({areas:true});result=r.events.find(e=>e.kind==='identity_context_result');assert(result.ok);assert.deepEqual(Array.from(result.reached_areas),[80173]);assert.deepEqual(Array.from(result.achievement_areas),[80173,80218,80220]);assert.equal(r.native.filter(v=>v[0]==='area').length,3);
for(const bad of ['wrongCache','changeAfterArea']){r=runtime({areas:true,[bad]:true});assert(!r.events.at(-1).ok,bad);}
for(const guard of retainedGuards.area_guards){r=runtime({areas:true,badSignatureVA:guard.va});assert(!r.events.at(-1).ok);assert.equal(r.native.filter(v=>v[0]==='area').length,0);}
console.log('identity context queue, native ABI/loaded-only, actor/map/clock guards, original RB prefix read passed');
