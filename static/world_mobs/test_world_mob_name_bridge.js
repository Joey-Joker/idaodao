'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const file=__dirname+'/world_mob_name_bridge.js';
const {validContext,validCommand,createQueue}=require(file);
const actor='281475032260659',target='654650510933857';
const context={scene:'scene-a',actor,map_id:10011};
const command=(i=1,extra={})=>({token:i.toString(16).padStart(32,'0'),...context,target,template_id:20105028,generation:1,...extra});
assert(validContext(context));assert(validCommand(command()));
for(const bad of [{map_id:10940},{actor:target},{scene:''},{actor:'18446744073709551616'}])assert(!validContext({...context,...bad}));
for(const bad of [{token:'x'},{target:actor},{generation:'1'},{generation:0},{generation:-1},{template_id:0}])assert(!validCommand(command(1,bad)));

let now=0,calls=0;const q=createQueue({clock:()=>now});
q.enqueue(command());assert.equal(q.drain()[0].reason,'outside_owner_scope');
q.setContext(context);q.enqueue(command(2));q.tick(()=>{calls++;return {ok:true};});assert.equal(calls,1);assert(q.drain()[0].ok);
q.enqueue(command(2));q.tick(()=>{throw Error('duplicate must not call');});assert(q.drain()[0].duplicate);
for(let i=3;i<13;i++)q.enqueue(command(i,{target:(BigInt(target)+BigInt(i)).toString()}));
q.tick(()=>{calls++;return {ok:true};});assert.equal(calls,5);assert.equal(q.size(),6);q.drain();
q.setContext({...context,scene:'scene-b'});assert.equal(q.size(),0);assert.equal(q.drain().length,6);
q.setContext(context);q.enqueue(command(20));q.enqueue(command(21,{generation:2}));
assert.equal(q.drain()[0].reason,'target_generation_revoked');
q.enqueue(command(22));assert.equal(q.drain()[0].reason,'stale_target_generation');
q.tick(()=>({ok:false,retry:true}));assert.equal(q.size(),1);now=5000;q.tick(()=>{throw Error('expired must not call');});assert.equal(q.drain()[0].reason,'target_timeout');
q.enqueue(command(23,{generation:2}));q.setContext(null);assert.equal(q.drain()[0].reason,'context_revoked');assert.equal(q.size(),0);
const bounded=createQueue({clock:()=>0});bounded.setContext(context);
bounded.enqueue(command(30)); // Pending generation history must survive eviction.
for(let i=0;i<2100;i++){
 bounded.enqueue(command(100+i,{target:(BigInt(target)+1000n+BigInt(i)).toString()}));
 bounded.tick(c=>c.token===command(30).token?{ok:false,retry:true}:{ok:true});
 bounded.drain();assert(bounded.targetCount()<=1024);
}
assert.equal(bounded.targetCount(),1024);assert.equal(bounded.size(),1);
bounded.enqueue(command(3000,{generation:2}));assert.equal(bounded.drain()[0].reason,'target_generation_revoked');
bounded.setContext(null);assert.equal(bounded.targetCount(),0);

// Execute the live Frida branch against a bounded fake native memory image.
// Tests real method gating/order without starting/attaching/calling the game.
function runtime(changes={}){
 const mem=new Map(),sig=new Map(),received={},events=[],native=[];
 const addr=v=>BigInt(v),key=v=>addr(v).toString();
 function put(a,v){mem.set(key(a),BigInt(v));}
 function P(v){this.v=addr(v);}
 P.prototype.add=function(n){return new P(this.v+BigInt(n));};
 P.prototype.isNull=function(){return this.v===0n;};
 P.prototype.equals=function(p){return p instanceof P&&this.v===p.v;};
 P.prototype.toString=function(){return '0x'+this.v.toString(16);};
 P.prototype.readPointer=function(){return new P(mem.get(key(this.v))||0n);};
 P.prototype.readU64=function(){return mem.get(key(this.v))||0n;};
 P.prototype.readU32=function(){return Number(this.readU64()&0xffffffffn);};
 P.prototype.readS32=function(){return this.readU32()|0;};
 P.prototype.readU8=function(){return Number(this.readU64()&255n);};
 P.prototype.readByteArray=function(n){return sig.get(key(this.v))||Buffer.alloc(n);};
 const world=0x10000000n,player=0x10010000n,unit=0x10020000n,manager=0x10030000n,types=0x10040000n,basic=0x10050000n,npc=0x10060000n,psec=0x10070000n;
 put(0x6ee5058,world);put(world+0x130n,player);put(world+0x78n,manager);
 put(player,0x54aee18);put(player+0x20n,psec);put(psec+0xb0n,0x1ab6100);put(player+0x508n,actor);
 put(unit,changes.badVtable?0x54aee18:0x54b03c0);put(unit+0x20n,0x54b0b28);put(0x54b0bd8,0x1ab6100);put(0x54b0630,0x1a32a60);
 put(unit+0x508n,changes.badTargetRID?actor:target);put(unit+0x3798n,changes.badTemplate?80037:20105028);
 put(unit+0xb90n,changes.userOff?0:1);put(unit+0xb91n,0);put(unit+0x6acn,0);
 put(basic+0x114n,((changes.dead?0:112)^0xa59cf5b6)>>>0);put(basic+0x11cn,(112^0xa59cf5b6)>>>0);put(npc+0x118n,20105028);
 put(0x64396a8,types);
 function hash(m,co,bo,k,value,buckets,node){put(m+BigInt(co),7);put(m+BigInt(bo),buckets);put(buckets+(BigInt(k)%7n)*8n,node);put(node,k);put(node+8n,value);}
 hash(manager,0xa0,0x98,target,unit,0x11000000n,0x11010000n);
 put(types+8n,0x12000000);hash(0x12000000n,0x18,0x10,target,basic,0x12010000n,0x12020000n);
 put(types+32n,0x13000000);hash(0x13000000n,0x18,0x10,target,npc,0x13010000n,0x13020000n);
 sig.set(key(0x1ab6100),Buffer.from('488b81e8040000c3cccccccccccccccc','hex'));
 sig.set(key(0x1a32a60),Buffer.from(changes.badSignature?'00'.repeat(16):'48895c2418554883ec2048897c243848','hex'));
 function NativeFunction(p,ret,args,abi){assert.equal(p.v,0x1a32a60n);assert.equal(ret,'void');assert.deepEqual(Array.from(args),['pointer','int','uint8']);assert.equal(abi,'win64');return function(u,mode,on){native.push([u.v,mode,on]);assert.equal(u.v,unit);assert.equal(mode,0);assert.equal(on,1);put(unit+0xb91n,1);put(unit+0x6acn,changes.userOff?0:1);};}
 const sandbox={Process:{getModuleByName:()=>({base:new P(0x400000)})},NativeFunction,
  recv:(name,callback)=>{received[name]=callback;},send:e=>events.push(e),Date,Uint8Array,BigInt,Set,Map,Number,Array,Error,Buffer};
 vm.runInNewContext(fs.readFileSync(file,'utf8'),sandbox);
 received.world_mob_name_context({payload:context});received.world_mob_name_command({payload:command(50)});
 if(changes.ownerChanged)put(player+0x508n,BigInt(actor)+1n);
 if(changes.revoked)received.world_mob_name_context({payload:null});
 sandbox.__offlineWorldMobNamesTick();
 return {events,native};
}
let r=runtime();assert.equal(r.native.length,1);let done=r.events.find(e=>e.kind==='world_mob_name_result');assert(done.ok);assert.equal(done.before.B91,0);assert.equal(done.after.B91,1);assert.equal(done.after.B90,1);assert.equal(done.AC,1);
r=runtime({userOff:true});done=r.events.find(e=>e.kind==='world_mob_name_result');assert.equal(r.native.length,1);assert.equal(done.after.B90,0);assert.equal(done.AC,0);
for(const bad of ['badVtable','badTargetRID','badTemplate','dead','badSignature','ownerChanged','revoked']){r=runtime({[bad]:true});assert.equal(r.native.length,0,bad);assert(r.events.some(e=>e.kind==='world_mob_name_result'&&!e.ok),bad);}
assert(!fs.readFileSync(file,'utf8').includes('Interceptor.attach'));
console.log('World mob name bridge: scope/generation/revoke/dedup/timeout/budget + live ABI guards and user mode preservation passed.');
