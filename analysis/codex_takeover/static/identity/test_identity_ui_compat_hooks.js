'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const file=path.resolve(__dirname,'../../identity_ui_compat_hooks.js'),source=fs.readFileSync(file,'utf8');
const {medicineMatch,allowAtlasLeaf,samePairs,validPetPredicate}=require(file);
const config={medicines:{9554016:'return ActorCanAddVitality(300) '},atlas:{1:{map_id:10011,pairs:[[9,18100],[10001,0],[0,0],[0,0]]}},guards:JSON.parse(fs.readFileSync(path.join(__dirname,'identity_ui_compat_audit.json'),'utf8')).guards};
assert.deepEqual(medicineMatch(config,0x21080cd,'return ActorCanAddVitality(300) '),[9554016]);
assert.deepEqual(medicineMatch(config,0x379d18a,'return ActorCanAddVitality(300) '),[]);assert.deepEqual(medicineMatch(config,0x21080cd,'return ActorCanAddVitality(300)'),[]);
const owned={scene:'owned',actor:'281474976985616',map_id:10011},frame={active:true,owner:owned,pairs:[[9,18100],[10001,0]]};
const capability={...owned,can_add_pet:true,capacity:16,owned_count:0,cage_guids:['123'],revision:'a'.repeat(64),issued_at_ms:1000,expires_at_ms:3000};
assert(validPetPredicate(capability,owned,1000));
assert(validPetPredicate({...capability,cage_guids:Array.from({length:464},(_,i)=>String(i+1))},owned,1000));
assert(!validPetPredicate({...capability,cage_guids:Array.from({length:465},(_,i)=>String(i+1))},owned,1000));
for(const change of[{scene:'old'},{actor:'2'},{map_id:10002},{can_add_pet:false},{owned_count:16},{expires_at_ms:9000},{cage_guids:['0']},{cage_guids:['123','123']},{revision:'x'}])assert(!validPetPredicate({...capability,...change},owned,1000));
assert(!validPetPredicate(capability,owned,3000));assert(!validPetPredicate(capability,owned,700));
assert(allowAtlasLeaf(frame,{id:9,param:18100},{id:9,condition_type:14,parameters:[0,0,0]},0x1e167da,owned));
assert(!allowAtlasLeaf(frame,{id:10001,param:0},{id:10001,condition_type:57,parameters:[5,7,0]},0x1e167da,owned));
assert(!allowAtlasLeaf(frame,{id:9,param:1},{id:9,condition_type:14,parameters:[0,0,0]},0x1e167da,owned));
assert(samePairs([[9,1]],[[9,1]]));assert(!samePairs([[9,1]],[[9,2]]));
function runtime(change={}){
 const mem=new Map(),signatures=new Map(),buffers=new Map(),hooks=new Map(),events=[],receivers={};let clock=1793539200000,context={...owned};
 function P(v){this.v=BigInt(v);}P.prototype.add=function(n){return new P(this.v+BigInt(n));};P.prototype.sub=function(p){return new P(this.v-p.v);};P.prototype.toInt32=function(){return Number(BigInt.asIntN(32,this.v));};P.prototype.toUInt32=function(){return Number(BigInt.asUintN(32,this.v));};P.prototype.equals=function(p){return p instanceof P&&p.v===this.v;};P.prototype.isNull=function(){return this.v===0n;};P.prototype.toString=function(){return '0x'+this.v.toString(16);};
 P.prototype.readPointer=function(){return new P(mem.get(this.v.toString())||0);};P.prototype.readS32=function(){return Number(mem.get(this.v.toString())||0)|0;};P.prototype.readU32=function(){return this.readS32()>>>0;};P.prototype.readU8=function(){return this.readU32()&255;};P.prototype.readU64=function(){return BigInt(mem.get(this.v.toString())||0);};
 P.prototype.readByteArray=function(n){return signatures.get(this.v.toString())||buffers.get(this.v.toString())||Buffer.alloc(n);};
 const put=(p,v)=>mem.set(BigInt(p).toString(),BigInt(v));const world=0x10000000n,player=0x10010000n,atlas=0x10020000n,table=0x10030000n,node=0x10040000n,timeNode=0x10050000n,def=0x10060000n,timeDef=0x10070000n;
 put(0x6ee5058,world);put(0x67ef9e4,10011);put(world+0x130n,player);put(player,0x54aee18);put(player+0x508n,owned.actor);put(atlas,1);put(atlas+0x18n,10011);
 for(let i=0;i<4;i++){const o=[0x68,0x90,0xb8,0xe0][i];put(atlas+BigInt(o),config.atlas[1].pairs[i][0]);put(atlas+BigInt(o+4),config.atlas[1].pairs[i][1]);}
 put(world+0x7b8n,table);put(table+0xc8n,node);put(node+0x20n,9);put(node+0x28n,def);put(def,9);put(def+0xcn,14);put(node,timeNode);put(timeNode+0x20n,10001);put(timeNode+0x28n,timeDef);put(timeDef,10001);put(timeDef+0xcn,57);
 for(const g of config.guards)signatures.set(BigInt(g.va).toString(),Buffer.from(g.expected,'hex'));
 if(change.badGuard)signatures.set(BigInt(config.guards[0].va).toString(),Buffer.alloc(config.guards[0].bytes));
 class Clock extends Date{static now(){return clock;}}
 const sandbox={Process:{getModuleByName:()=>({base:new P(0x400000)})},Interceptor:{attach:(p,callbacks)=>{hooks.set(p.v.toString(),callbacks);return {detach(){hooks.delete(p.v.toString());}};}},Memory:{allocUtf8String:text=>{const p=new P(0x14000000);buffers.set(p.v.toString(),Buffer.from(text));return p;}},ptr:v=>new P(v),recv:(kind,cb)=>receivers[kind]=cb,Date:Clock,Uint8Array,Map,Set,BigInt,Number,Array,Object,Math,Error,send:e=>events.push(e),__offlineIdentityContextScope:()=>context};
 vm.runInNewContext(source.replace('__OFFLINE_UI_COMPAT_CONFIG__',JSON.stringify(config)),sandbox);
 const disabled=sandbox.__offlineInstallIdentityUiCompatibility({medicine_observe:false,atlas_leaves:false});assert.equal(disabled.installed,false);assert.equal(hooks.size,0);
 const installed=sandbox.__offlineInstallIdentityUiCompatibility({medicine_observe:true,atlas_leaves:true,medicine_arity:!!change.arity,pet_capacity:!!change.pet});if(change.badGuard){assert(!installed.ok);assert.equal(hooks.size,0);return;}
 assert(installed.ok);assert.equal(hooks.size,3);
 const compiler=hooks.get(BigInt(0x37919a0).toString()),address=0x13000000n,script=change.pet?'return ActorCanAddPet()':config.medicines[9554016];buffers.set(address.toString(),Buffer.from(script));
 if(change.pet)receivers.identity_ui_predicates({payload:{...capability,issued_at_ms:clock,expires_at_ms:clock+2000}});
 const args=[new P(1),new P(address),new P(Buffer.byteLength(script)),new P(2)],call={returnAddress:new P(0x21080cd)};compiler.onEnter.call(call,args);
 if(change.pet){assert.equal(buffers.get(args[1].v.toString()).toString(),'return true');assert(events.some(e=>e.kind==='identity_pet_capacity_repaired'&&e.modified));compiler.onLeave.call(call);
  clock+=2000;const unchanged=[new P(1),new P(address),new P(script.length),new P(2)];compiler.onEnter.call({returnAddress:new P(0x21080cd)},unchanged);assert.equal(unchanged[1].v,address,'expired capacity cannot override stub');clock-=2000;
  receivers.identity_ui_predicates({payload:null});compiler.onEnter.call({returnAddress:new P(0x21080cd)},unchanged);assert.equal(unchanged[1].v,address,'revoked capacity cannot override stub');
 }else if(change.arity){assert.equal(buffers.get(args[1].v.toString()).toString(),'return ActorCanAddVitality() ');assert.equal(args[2].v,BigInt('return ActorCanAddVitality() '.length));assert(events.some(e=>e.kind==='identity_medicine_arity_repaired'&&e.modified));assert(call.identityReplacement);compiler.onLeave.call(call);assert.equal(call.identityReplacement,null);
  const previous=context;context=null;const unchanged=[new P(1),new P(address),new P(script.length),new P(2)];compiler.onEnter.call({returnAddress:new P(0x21080cd)},unchanged);assert.equal(unchanged[1].v,address);context=previous;
 }else{assert.equal(args[1].v,address);assert.equal(args[2].v,BigInt(script.length));assert(events.some(e=>e.kind==='identity_medicine_compile_observed'&&!e.modified));}
 const atlasHook=hooks.get(BigInt(0x1e16050).toString()),leafHook=hooks.get(BigInt(0x1f0bd50).toString());
 const outer={threadId:7,returnAddress:new P(change.wrongAtlasCaller?0x2f0739e:0x2f08488)};atlasHook.onEnter.call(outer,[new P(0),new P(atlas),new P(0),new P(0)]);
 function leaf(id,param,ret=0x1e167da){const call={threadId:7,returnAddress:new P(ret)};leafHook.onEnter.call(call,[new P(0),new P(id),new P(param),new P(0)]);const result={value:0,toUInt32(){return this.value;},replace(n){this.value=n;}};leafHook.onLeave.call(call,result);return result.value;}
 assert.equal(leaf(10001,0),0,'time condition must remain native');assert.equal(leaf(9,18100,0x123456),0);assert.equal(leaf(9,12),0);
 if(change.mapChanged)put(0x67ef9e4,10002);if(change.stale)clock+=1001;if(change.sceneChanged)context={...context,scene:'different'};
 assert.equal(leaf(9,18100),change.wrongAtlasCaller||change.mapChanged||change.stale||change.sceneChanged?0:1);
 // An unscoped nested call shadows the active frame and cannot inherit it.
 const inner={threadId:7,returnAddress:new P(0x2f0739e)};atlasHook.onEnter.call(inner,[new P(0),new P(atlas)]);assert.equal(leaf(9,18100),0);atlasHook.onLeave.call(inner);
 atlasHook.onLeave.call(outer);assert.equal(leaf(9,18100),0);sandbox.__offlineRemoveIdentityUiCompatibility();assert.equal(hooks.size,0);
}
for(const change of[{}, {arity:true},{pet:true},{badGuard:true},{wrongAtlasCaller:true},{mapChanged:true},{stale:true},{sceneChanged:true}])runtime(change);
console.log('optional UI hooks: disabled default, guard rollback, observe-only medicine, exact nested Atlas leaf scope/time preservation passed');
