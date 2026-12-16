'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const filename=path.resolve(__dirname,'../../native_fumo_client_bridge.js'),api=require(filename),fixture=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
const U=hex=>new Uint8Array(Buffer.from(hex,'hex')),full=()=>U(fixture.full),tagged=()=>U(fixture.tagged),expected=U(fixture.expected_slots);
assert.deepEqual(api.GUARDS.map(([va,bytes])=>({va,bytes})),fixture.guards,'guards independently read from retained original code');
assert.equal(Buffer.from(api.fullPod(full())).toString('hex'),fixture.full);
assert.deepEqual(api.slotPod(tagged()),expected,'native CPU13-slot layout extracted and normalized exactly');
assert.equal(expected.length,1+13*0x487);
for(const edit of [b=>b[0]=3,b=>b[1]=3,b=>new DataView(b.buffer).setInt32(6,11,true),b=>new DataView(b.buffer).setInt32(6,-1,true),b=>b[0xd2]=11]){
 const bad=expected.slice(1,1+api.LEAF_SIZE);edit(bad);assert.throws(()=>api.leafPod(bad));
}
for(const edit of [b=>new DataView(b.buffer).setInt32(0,65,true),b=>b[0x248]=10,b=>b[0x249]=11]){const bad=full();edit(bad);assert.throws(()=>api.fullPod(bad));}
const actor='281475032260659',scope=()=>({scene:'owned-scene',actor,map_id:10011,world:'0x300000000',player:'0x310000000'});
function fake(){
 const f={scope:scope(),thread:77,logs:[],calls:[],hooks:new Map(),guards:new Map(api.GUARDS),managerKey:'0x330000000',detached:[],failAttach:0,reenter:null};
 const env={log:e=>f.logs.push(e),owner:()=>f.scope?{ok:true,scope:{...f.scope}}:{ok:false,reason:'scope_not_ready'},threadId:()=>f.thread,
  codeBytes:va=>f.guards.get(va),originalVa:x=>x,returnCode:x=>x,
  readBytes:(b,n)=>{if(f.readError)throw Error('test_read_error');return new Uint8Array(b.slice(0,n));},readU32:b=>new DataView(b.buffer,b.byteOffset,b.byteLength).getUint32(0,true),readU8:(b,p)=>b[p],
  attach(va,callbacks){if(f.failAttach===va)throw Error('test_attach_error');f.hooks.set(va,callbacks);return {detach(){f.detached.push(va);f.hooks.delete(va);}};},
  checkSetterGuards(){if(f.setterGuardError)throw Error('test_setter_guard');},manager:()=>({key:f.managerKey}),
  writeFull(m,b){f.calls.push(['write',m.key,new Uint8Array(b)]);},
  callSetter(m,b){f.calls.push(['call',m.key,new Uint8Array(b),f.thread]);if(f.reenter)f.reenter();if(f.nativeError)throw Error('test_native_error');},
  verify(m,b){f.calls.push(['verify',m.key]);if(f.verifyError)throw Error('test_verify_error');}
 };
 f.env=env;f.bridge=api.createBridge(env);return f;
}
function learn(f){const ticket=f.bridge.beginFull(api.V.decoderReturn);assert(ticket);assert(f.bridge.captureFull(ticket,0,full()));}
function apply(f,input=tagged()){const ticket=f.bridge.beginSlot(0x1998,13);return f.bridge.applySlot(ticket,input);}
{
 const f=fake();learn(f);assert(apply(f).ok);assert.deepEqual(f.calls.map(x=>x[0]),['write','call','verify']);
 assert.deepEqual(f.calls[1][2],expected);assert.equal(f.calls[1][3],77);
 assert(apply(f).duplicate);assert.equal(f.calls.filter(x=>x[0]==='call').length,1);
 f.managerKey='0x330001000';assert(apply(f).ok);assert.equal(f.calls.filter(x=>x[0]==='call').length,2);
 assert.equal(f.logs.find(x=>x.kind==='fumo_client_bridge_native_setter_returned').runtime_ui_verified,false);
}
{
 const f=fake(),input=full(),ticket=f.bridge.beginFull(api.V.decoderReturn);assert(f.bridge.captureFull(ticket,0,input));input.fill(255);
 assert(apply(f).ok);assert.equal(Buffer.from(f.calls[0][2]).toString('hex'),fixture.full,'metadata owns a copy rather than caller temporary memory');
 f.scope.scene='next-scene';assert.equal(apply(f).reason,'full_info_not_ready');assert.equal(f.calls.filter(x=>x[0]==='call').length,1);
 learn(f);assert(apply(f).ok);f.scope=null;assert.equal(f.bridge.beginSlot(0x1998,13),null);
 f.scope=scope();assert.equal(apply(f).reason,'full_info_not_ready');
}
{
 const f=fake();learn(f);f.reenter=()=>assert.equal(apply(f).reason,'setter_reentry');assert(apply(f).ok);assert.equal(f.calls.filter(x=>x[0]==='call').length,1);
 const ticket=f.bridge.beginSlot(0x1998,13);f.thread=78;assert.equal(f.bridge.applySlot(ticket,tagged()).reason,'scope_changed');
 assert.equal(f.calls.filter(x=>x[0]==='call').length,1);
}
{
 const f=fake();assert.equal(f.bridge.beginFull(api.V.decoderReturn+1),null);assert.equal(f.bridge.beginSlot(0x1998,12),null);assert.equal(f.calls.length,0);
 let ticket=f.bridge.beginFull(api.V.decoderReturn);assert(!f.bridge.captureFull(ticket,-2,full()));assert.equal(apply(f).reason,'full_info_not_ready');
 learn(f);const broken=tagged();broken[4]=12;assert.equal(apply(f,broken).phase,'slot_pod');assert(f.bridge.disabled());assert.equal(f.calls.length,0);
}
for(const fail of ['setterGuardError','nativeError','verifyError']){
 const f=fake();learn(f);f[fail]=true;assert.equal(apply(f).reason,'disabled');assert(f.bridge.disabled());
 assert(f.logs.some(x=>x.kind==='fumo_client_bridge_disabled'));assert.equal(apply(f).ok,false);
 assert.equal(f.calls.filter(x=>x[0]==='call').length,fail==='setterGuardError'?0:1);
}
{
 const f=fake();f.guards.set(api.V.decoder,'00');const result=api.install(f.env);assert.equal(result.reason,'original_code_not_ready');assert.equal(f.hooks.size,0);assert.equal(f.calls.length,0);
 f.guards=new Map(api.GUARDS);f.failAttach=api.V.handler;assert.equal(api.install(f.env).reason,'attach_failed');assert.deepEqual(f.detached,[api.V.decoder]);
}
{
 const f=fake();f.guards.clear();let scheduled=[];const install=api.bootstrap(f.env,(fn,delay)=>{assert.equal(delay,100);scheduled.push(fn);},{maximum:3});
 while(scheduled.length)scheduled.shift()();assert(install.done());assert.equal(install.attempts(),3);assert.equal(f.hooks.size,0);assert.equal(f.calls.length,0);
 assert(f.logs.some(x=>x.kind==='fumo_client_bridge_unavailable'));
}
{
 const f=fake();f.guards.clear();const scheduled=[];
 const installer=api.bootstrap(f.env,fn=>scheduled.push(fn),{maximum:3});assert.equal(f.hooks.size,0);
 f.guards=new Map(api.GUARDS);scheduled.shift()();assert(installer.done());assert.equal(installer.attempts(),2);
 assert.equal(f.hooks.size,2);assert.equal(scheduled.length,0);assert.equal(f.calls.length,0,'installer never calls native setter');
}
{
 const f=fake(),result=api.install(f.env);assert(result.ok);
 const decoder=f.hooks.get(api.V.decoder),d={returnAddress:api.V.decoderReturn};decoder.onEnter.call(d,[full()]);f.readError=true;decoder.onLeave.call(d,0);
 assert(result.bridge.disabled());assert.equal(d.out,null);assert.equal(d.ticket,null);assert.equal(f.calls.length,0);
}

// Execute the actual Frida adapter against synthetic memory, including ASLR,
// native prototype, legacy owner scope, copied arguments and invocation order.
function fridaRuntime(change={}){
 const mem=new Map(),hooks=new Map(),events=[],native=[],writes=[],timers=[];
 const base=0x140000000n,at=v=>base+BigInt(v-0x400000),world=0x300000000n,player=0x310000000n,owner=0x320000000n,manager=0x330000000n;
 const addr=x=>x instanceof P?x.value:BigInt(x);
 function put(address,b){for(let i=0;i<b.length;i++)mem.set(addr(address)+BigInt(i),b[i]);}
 function u64(address,value){const b=Buffer.alloc(8);b.writeBigUInt64LE(BigInt(value));put(address,b);}
 function u32(address,value){const b=Buffer.alloc(4);b.writeUInt32LE(value);put(address,b);}
 function P(value){this.value=BigInt(value);}
 P.prototype.add=function(n){return new P(this.value+BigInt(n));};P.prototype.sub=function(n){return new P(this.value-addr(n));};
 P.prototype.isNull=function(){return this.value===0n;};P.prototype.equals=function(p){return this.value===addr(p);};P.prototype.compare=function(p){return this.value<addr(p)?-1:this.value>addr(p)?1:0;};P.prototype.toString=function(){return '0x'+this.value.toString(16);};
 P.prototype.readByteArray=function(n){return Uint8Array.from({length:n},(_,i)=>mem.get(this.value+BigInt(i))||0).buffer;};
 P.prototype.writeByteArray=function(bytes){const b=new Uint8Array(bytes);put(this.value,b);writes.push(this.value);};
 P.prototype.readPointer=function(){return new P(Buffer.from(this.readByteArray(8)).readBigUInt64LE());};P.prototype.readU64=function(){return Buffer.from(this.readByteArray(8)).readBigUInt64LE();};P.prototype.readU32=function(){return Buffer.from(this.readByteArray(4)).readUInt32LE();};P.prototype.readU8=function(){return Number(mem.get(this.value)||0);};
 for(const guard of fixture.guards)put(at(guard.va),Buffer.from(guard.bytes,'hex'));
 u64(at(api.V.world),world);u64(world+0x130n,player);u64(player,at(api.V.playerVtable));u64(player+0x508n,BigInt(actor));u32(at(api.V.map),10011);
 u64(at(api.V.owner),owner);u64(owner+0x30n,manager);u64(manager,at(api.V.managerVtable));u32(manager+0x5ecn,13);u32(manager+0x614n,13);
 if(change.unavailable)put(player+0xe91n,[1]);if(change.wrongPlayer)u64(player,at(api.V.managerVtable));
 if(change.wrongActor)u64(player+0x508n,BigInt(actor)+1n);if(change.wrongManager)u64(manager,at(api.V.playerVtable));
 let allocation=0x340000000n;
 const environment={
  Process:{getModuleByName(name){assert.equal(name,'WuXia_Client_dx12.exe');return {base:new P(base)};},getCurrentThreadId:()=>77,findRangeByAddress(p){assert.equal(p.value,manager);return {base:new P(manager),size:0x6a8,protection:'rw-'};}},
  Memory:{alloc(n){assert.equal(n,api.ARRAY_SIZE);const result=new P(allocation);allocation+=BigInt(n+64);return result;}},
  NativeFunction:function(pointer,ret,args,abi){assert.equal(pointer.value,at(api.V.setter));assert.equal(ret,'void');assert.deepEqual(Array.from(args),['pointer','pointer']);assert.equal(abi,'win64');return (m,pod)=>{
   assert.equal(m.value,manager);assert.equal(Buffer.from(new P(manager+8n).readByteArray(api.FULL_SIZE)).toString('hex'),fixture.full);
   assert.equal(Buffer.from(pod.readByteArray(api.ARRAY_SIZE)).toString('hex'),fixture.expected_slots);
   assert.equal(writes[0],manager+8n,'metadata written before original setter invocation');native.push({manager:m.value,pod:pod.value});
  };},
  Interceptor:{attach(pointer,callbacks){hooks.set(pointer.value,callbacks);return {detach(){hooks.delete(pointer.value);}};}},
  send:e=>events.push(e),setTimeout:(fn,delay)=>timers.push({fn,delay}),__offlineIdentityContextScope:()=>({scene:'owned-scene',actor,map_id:10011})
 };
 vm.runInNewContext(fs.readFileSync(filename,'utf8'),environment,{filename});
 assert.equal(hooks.size,2);assert.equal(timers.length,0);assert.equal(native.length,0);
 const fullAddress=new P(0x350000000n),tagAddress=new P(0x360000000n);put(fullAddress,full());put(tagAddress,tagged());
 const d={returnAddress:new P(at(api.V.decoderReturn))};hooks.get(at(api.V.decoder)).onEnter.call(d,[fullAddress]);hooks.get(at(api.V.decoder)).onLeave.call(d,{toInt32:()=>0});
 assert.equal(native.length,0);put(fullAddress,new Uint8Array(api.FULL_SIZE).fill(255));
 const h={returnAddress:new P(0)};hooks.get(at(api.V.handler)).onEnter.call(h,[tagAddress]);hooks.get(at(api.V.handler)).onLeave.call(h);
 if(change.unavailable||change.wrongPlayer||change.wrongActor||change.wrongManager){
  assert.equal(native.length,0);assert.equal(writes.length,0);
  assert(events.some(e=>e.kind==='fumo_client_bridge_revoked'||e.kind==='fumo_client_bridge_disabled'));return;
 }
 assert.equal(native.length,1);assert.equal(h.input,null);assert(events.some(e=>e.kind==='fumo_client_bridge_native_setter_returned'));
 hooks.get(at(api.V.handler)).onEnter.call(h,[tagAddress]);hooks.get(at(api.V.handler)).onLeave.call(h);assert.equal(native.length,1,'actual adapter deduplicates');
 u32(at(api.V.map),10002);hooks.get(at(api.V.handler)).onEnter.call(h,[tagAddress]);hooks.get(at(api.V.handler)).onLeave.call(h);assert.equal(native.length,1,'map mismatch denies native setter');
 assert(events.some(e=>e.reason==='native_actor_or_map_changed'));
}
fridaRuntime();for(const key of ['unavailable','wrongPlayer','wrongActor','wrongManager'])fridaRuntime({[key]:true});
console.log('Fumo bridge: pure state, original CPU POD, guard installer, and ASLR Fake Frida adapter passed');
