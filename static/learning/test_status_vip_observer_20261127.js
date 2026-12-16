'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const api=require('./status_vip_observer_20261127.js');
const {install,sample,GUARDS,LIMITS}=api;
let cases=0;const groups={},resources=[];
function test(group,name,fn){
 try{fn();cases++;groups[group]=(groups[group]||0)+1;}
 catch(e){e.message=group+': '+name+': '+e.message;throw e;}
 finally{while(resources.length)resources.pop().stop();}
}
function fixture({base=0x400000n,rid=0x100000001n,cards=[{type:0,start:1699999900,charged:1000}],autoInstall=true}={}){
 const mem=new Map(),hooks=new Map(),reads=[],events=[],detached=[];
 const f={base,rid,mem,hooks,reads,events,detached,root:0x100000n,world:0x200000n,n:0x600000n,
  d:0x610000n,r:0x620000n,tables:0x300000n,table:0x310000n,buckets:0x320000n,sentinel:0x330000n,
  owner:0x500000n,packet:0x700000n,clockPacket:0x780003n,callback:0x790000n,wall:1700000000000,
  ds:0xa000008n,ts:0xb000008n,endpointCalls:0,currentInvocation:null,phase:'setup',nowLog:[]};
 f.s=f.n+0x50n;f.source=f.packet+15n;f.at=va=>base+BigInt(va-0x400000);
 f.w=(p,b)=>{for(let i=0;i<b.length;i++)mem.set(p+BigInt(i),b[i]);};
 f.q=(p,v)=>{const a=Buffer.alloc(8);a.writeBigUInt64LE(BigInt.asUintN(64,BigInt(v)));f.w(p,a);};
 f.u=(p,v)=>{const a=Buffer.alloc(4);a.writeUInt32LE(v>>>0);f.w(p,a);};
 f.node=i=>0x400000n+BigInt(i)*0x20n;
 f.head=f.buckets+(rid%7n)*8n;
 f.chain=keys=>{
  f.q(f.head,keys.length?f.node(0):f.sentinel);
  keys.forEach((key,i)=>{f.q(f.node(i),key);f.q(f.node(i)+8n,f.owner);
   f.q(f.node(i)+16n,i+1<keys.length?f.node(i+1):f.sentinel);});
 };
 f.setCards=(list,innerRid=f.rid)=>{
  const a=Buffer.alloc(0x130);a.writeBigUInt64LE(innerRid,4);a.writeInt32LE(list.length,12);
  list.forEach((c,i)=>{const p=16+14*i;a.writeInt16LE(c.active===undefined?0:c.active,p);
   a.writeInt32LE(c.type,p+2);a.writeUInt32LE(c.start,p+6);a.writeUInt32LE(c.charged,p+10);});
  f.w(f.source,a);f.w(f.owner+0x1278n,a);
 };
 for(const[va,h]of GUARDS)f.w(f.at(va),Buffer.from(h,'hex'));
 f.q(f.at(0x67efa28),f.n);
 for(const[p,v]of[[f.n,0x54ec188],[f.n+8n,0x54ec1e0],[f.s,0x57aee30],[f.s+8n,0x57aee20],
  [f.d,0x5828080],[f.d+0x40n,0x5828100]])f.q(p,f.at(v));
 f.u(f.s+0x40n,1);f.q(f.s+0x38n,f.d);f.q(f.d+0x48n,f.r);f.u(f.r,0x123);
 f.q(f.at(0x6ee5058),f.world);f.q(f.world+0x130n,f.root);f.q(f.root,f.at(0x54aee18));
 f.w(f.root+0xe91n,[0]);f.q(f.root+0x508n,rid);
 f.q(f.at(0x64396a0)+8n,f.tables);f.q(f.tables+8n,f.table);f.q(f.table+0x10n,f.buckets);
 f.u(f.table+0x18n,7);f.q(f.buckets+56n,f.sentinel);f.chain([rid]);
 f.u(f.packet,0xda3);f.q(f.packet+4n,rid);f.w(f.packet+12n,[1,0,36]);f.setCards(cards);
 f.u(f.callback,0xda3);f.q(f.callback+8n,f.at(0x1d15dd0));
 f.q(f.at(0x4eb2538),0x7ffb12340000n);f.q(f.s+0xa8n,0);f.u(f.clockPacket,0x1f55);
 f.endpoint={pid:1234,sequence:9,socket:'0x123',host:'127.0.0.1',port:39001,server_port:16789};
 let callsSinceRead=0;
 f.io={pid:1234,now:()=>{
  callsSinceRead++;
  let result=f.wall;
  if(f.phase==='sample'&&reads.length&&reads.at(-1)[0]===f.at(0x4eb2538)&&f.predicateTimes&&callsSinceRead>=2)
   result=f.predicateTimes[Math.min(callsSinceRead-2,f.predicateTimes.length-1)];
  if(f.nowOverride)result=f.nowOverride(result);
  f.nowLog.push({phase:f.phase,last:reads.length?String(reads.at(-1)[0]):null,callsSinceRead,result});return result;
 },readable:(p,n)=>{
  for(let i=0;i<n;i++)if(!mem.has(p+BigInt(i)))return false;return true;
 },read:(p,n)=>{
  reads.push([p,n]);callsSinceRead=0;
  const a=Array.from({length:n},(_,i)=>mem.get(p+BigInt(i)));
  if(f.onRead)f.onRead(p,n,reads.length);
  return a;
 },getEndpoint:key=>{
  f.endpointCalls++;if(f.endpointEffect)f.endpointEffect(key);
  return f.endpoint===null?null:{...f.endpoint};
 },attach:(p,callbacks)=>{
  if(f.failAttachAt===hooks.size)throw Error('attach_failed');
  hooks.set(p,callbacks);
  if(f.relocateCall)f.w(f.at(0x38e3f22),[0x90]);
  return {detach:()=>detached.push(p)};
 },emit:event=>{events.push(event);if(f.emitEffect)f.emitEffect(event);}};
 for(const forbidden of['write','nativeCall','callNative','ready'])Object.defineProperty(f.io,forbidden,{get(){throw Error('forbidden '+forbidden);}});
 f.start=()=>{f.ctrl=install(f.io,base);resources.push(f.ctrl);return f.ctrl;};
 f.enter=(va,context,extra={})=>{
  const inv={threadId:1,lastError:77,context,...extra};
  f.currentInvocation=inv;hooks.get(f.at(va)).onEnter.call(inv);f.currentInvocation=null;
  assert.equal(inv.lastError,77,'onEnter preserved Win32 lastError');return inv;
 };
 f.leave=(va,inv)=>{
  f.currentInvocation=inv;hooks.get(f.at(va)).onLeave.call(inv);f.currentInvocation=null;
  assert.equal(inv.lastError,77,'onLeave preserved Win32 lastError');
 };
 f.vip=(o={})=>{
  f.phase='vip';
  const dispatch=f.enter(0x38e3e20,{rsp:f.ds,rcx:f.s,rdx:0xda3n,r8:f.packet,...o.entry},{threadId:o.dispatchThread||1});
  if(o.afterEntry)o.afterEntry();
  f.enter(0x38e3f10,{rsp:f.ds-0x68n,rbp:f.s,r15:f.packet,rsi:0xda3n,rbx:f.callback,...o.candidate},
   {threadId:o.candidateThread||1});
  const handler=f.enter(0x1d15dd0,{rsp:f.ds-0x70n,rcx:f.packet,...o.handler},
   {threadId:o.handlerThread||1,returnAddress:o.returnAddress===undefined?f.at(0x38e3f25):o.returnAddress});
  if(o.afterHandler)o.afterHandler();
  if(!o.skipDone)f.enter(0x1d17978,{rsp:f.ds-0x70n-0x2d8n,rdi:f.source+0x100n,r15:f.owner,...o.done},
   {threadId:o.doneThread||1});
  if(!o.skipLeave){f.leave(0x1d15dd0,handler);f.leave(0x38e3e20,dispatch);}
 };
 f.clock=(o={})=>{
  f.phase='clock';const opcode=o.opcode||0x1f55;f.u(f.clockPacket,opcode);
  const tick=f.enter(0x38e2270,{rsp:f.ts,rcx:f.s,...o.entry},{threadId:o.thread||1});
  const regs={rsp:f.ts-0x1b8n,r15:f.s,r13:f.clockPacket};
  f.enter(0x38e2c37,{...regs,...o.selector},{threadId:o.selectorThread||o.thread||1});
  if(o.afterSelector)o.afterSelector();
  if(!o.skipTime)f.enter(opcode===0x1f55?0x38e3345:0x38e32d9,
   {...regs,rax:BigInt(Math.floor(f.wall/1000)),...o.time},{threadId:o.timeThread||o.thread||1});
  if(o.afterTime)o.afterTime();
  if(!o.skipWrite)f.q(f.s+0xa8n,o.offset===undefined?0:o.offset);
  if(!o.skipDone)f.enter(opcode===0x1f55?0x38e3357:0x38e32eb,
   {...regs,rax:BigInt(o.offset===undefined?0:o.offset),...o.done},{threadId:o.doneThread||o.thread||1});
  if(!o.skipLeave)f.leave(0x38e2270,tick);
 };
 f.run=(expected=String(f.rid),root=f.root)=>{f.phase='sample';return sample(f.io,base,root,expected);};
 f.prime=()=>{f.vip();f.clock();};
 if(autoInstall)f.start();return f;
}
function shape(r){
 assert.equal(typeof r.known,'boolean');assert.equal(typeof r.reason,'string');assert(r.reason.length<=128);
 assert(Number.isInteger(r.bytes)&&r.bytes>=0&&r.bytes<=LIMITS.max_bytes);
 if(!r.known)assert.equal(r.value,null);
}
function unknown(f,reason,run=()=>f.run()){
 const r=run();shape(r);assert.equal(r.known,false,JSON.stringify(r));
 if(reason)assert.equal(r.reason,reason);return r;
}
function known(f,value=true){
 const r=f.run();shape(r);assert.equal(r.known,true,r.reason);assert.equal(r.value,value);
 assert.equal(r.actor,String(f.rid));assert.deepEqual(r.endpoint,f.endpoint);return r;
}

test('interface','not installed',()=>unknown(fixture({autoInstall:false}),'vip_observer_not_installed'));
test('interface','public controller contains no mutable evidence',()=>{
 const f=fixture();assert.deepEqual(Object.keys(f.ctrl).sort(),['invalidate','stats','stop']);
 unknown(f,'VIP_and_clock_observation_required');assert.equal(f.hooks.size,10);
});
test('interface','UMD global',()=>{
 const g={};vm.runInNewContext(fs.readFileSync(__dirname+'/status_vip_observer_20261127.js','utf8'),g);
 assert.equal(typeof g.__offlineStatusVipObserver.install,'function');assert.equal(typeof g.__offlineStatusVipObserver.sample,'function');
});
test('interface','cannot install twice',()=>{const f=fixture();assert.throws(()=>install(f.io,f.base),/already_installed/);});
for(const subset of['none','vip','clock'])test('observation',subset,()=>{
 const f=fixture();if(subset==='vip')f.vip();if(subset==='clock')f.clock();
 unknown(f,subset==='none'?'VIP_and_clock_observation_required':subset==='vip'?'primary_clock_observation_required':'VIP_copy_observation_required');
});
for(const opcode of[0x1f55,0x1f5f])test('observation','consumed VIP and clock '+opcode,()=>{
 const f=fixture();f.vip();f.clock({opcode});known(f);
 assert.deepEqual(f.events.map(e=>e.kind),['native_vip36_consumed','native_vip_clock_calibrated']);
 for(const e of f.events){assert.deepEqual(e.endpoint,f.endpoint);assert.equal(e.actor,String(f.rid));assert.equal(e.thread_id,1);}
});
test('observation','clock may precede VIP',()=>{const f=fixture();f.clock();f.vip();known(f);});
test('observation','copy entry alone cannot authorize',()=>{const f=fixture();f.vip({skipDone:true});f.clock();unknown(f,'VIP_copy_observation_required');});
test('observation','actual zero offset allowed, ctor zero alone is not',()=>{const f=fixture();f.vip();unknown(f);f.clock({offset:0});known(f);});
test('observation','ASLR',()=>{const f=fixture({base:0x140000000n});f.prime();known(f);});
for(const rid of[1n,9007199254740993n,0xffffffffffffffffn])test('owner','full RID '+rid,()=>{const f=fixture({rid});f.prime();known(f);});
for(const field of['outer','inner','current'])test('owner','low32 collision '+field,()=>{
 const f=fixture(),wrong=f.rid+(7n<<32n);
 if(field==='outer')f.q(f.packet+4n,wrong);
 if(field==='inner'){f.q(f.source+4n,wrong);f.q(f.owner+0x127cn,wrong);}
 if(field==='current')f.q(f.root+0x508n,wrong);
 f.prime();unknown(f);
});
test('owner','failed handler entry never retains a candidate',()=>{
 const f=fixture();f.u(f.packet,0x1234);f.vip({afterHandler:()=>f.u(f.packet,0xda3)});f.clock();unknown(f,'VIP_copy_observation_required');
});
test('registry','full64 collision chain reaches correct owner',()=>{const f=fixture();f.chain([f.rid+(7n<<32n),f.rid]);f.prime();known(f);});
for(const mode of['miss','sentinel','null','empty_value','uninitialized','cycle'])test('registry',mode,()=>{
 const f=fixture();
 if(mode==='miss')f.chain([f.rid+(7n<<32n)]);
 if(mode==='sentinel')f.q(f.head,f.sentinel);
 if(mode==='null')f.q(f.head,0);
 if(mode==='empty_value')f.q(f.node(0)+8n,0);
 if(mode==='uninitialized')f.u(f.table+0x18n,0);
 if(mode==='cycle'){f.chain([f.rid+7n]);f.q(f.node(0)+16n,f.node(0));}
 f.prime();unknown(f,'VIP_copy_observation_required');
 assert(f.ctrl.stats().dropped>=1);
});
for(const mode of['source','target','subtype','count','component'])test('copy',mode,()=>{
 const f=fixture();
 if(mode==='source')f.w(f.source+40n,[1]);
 if(mode==='target')f.w(f.owner+0x1278n+40n,[1]);
 if(mode==='subtype')f.w(f.source-1n,[35]);
 if(mode==='count'){f.u(f.source+12n,17);f.u(f.owner+0x1284n,17);}
 if(mode==='component')f.q(f.node(0)+8n,f.owner+8n);
 f.prime();unknown(f,'VIP_copy_observation_required');
});
const scopes=[
 ['nonprimary',{entry:{rcx:0x6000a8n},candidate:{rbp:0x6000a8n}}],
 ['dispatcher_rsp',{candidate:{rsp:0xa000008n-0x60n}}],
 ['dispatcher_this',{candidate:{rbp:0x6000a8n}}],
 ['dispatcher_payload',{candidate:{r15:0x700008n}}],
 ['dispatcher_opcode',{candidate:{rsi:0x1234n}}],
 ['entry_opcode',{entry:{rdx:0x1234n}}],
 ['handler_rsp',{handler:{rsp:0xa000008n-0x78n}}],
 ['handler_packet',{handler:{rcx:0x700008n}}],
 ['handler_return',{returnAddress:0x38e3f22n}],
 ['done_rsp',{done:{rsp:0xa000008n-0x70n-0x2d0n}}],
 ['done_component',{done:{r15:0x500008n}}],
 ['done_source',{done:{rdi:0x700010n+0x100n}}],
 ['candidate_thread',{candidateThread:2}],['handler_thread',{handlerThread:2}],['done_thread',{doneThread:2}],
];
for(const[name,o]of scopes)test('scope',name,()=>{const f=fixture();f.vip(o);f.clock();unknown(f,'VIP_copy_observation_required');});
test('scope','callback target differs',()=>{const f=fixture();f.q(f.callback+8n,f.at(0x1d15dd0)+8n);f.prime();unknown(f,'VIP_copy_observation_required');});
test('scope','completed native frames leave no scope',()=>{const f=fixture();f.prime();assert.equal(f.ctrl.stats().active_scopes,0);known(f);});
test('scope','stale unwind pruned by new entry',()=>{
 const f=fixture();f.vip({skipDone:true,skipLeave:true});assert.equal(f.ctrl.stats().active_scopes,2);
 f.vip();f.clock();assert.equal(f.ctrl.stats().active_scopes,0);known(f);
});
test('scope','same thread nested dispatch has its own direct handler scope',()=>{
 const f=fixture();let nested=false;
 f.vip({afterHandler:()=>{f.ds-=0x4000n;f.vip();f.ds+=0x4000n;nested=true;}});
 assert(nested);assert.equal(f.events.filter(e=>e.kind==='native_vip36_consumed').length,2);f.clock();known(f);
});
for(const mode of['skipTime','skipDone','wrong_time_r13','wrong_done_r13','wrong_time_thread','wrong_done_thread','wrong_offset','host_mismatch','wrong_selector_this'])
 test('clock',mode,()=>{
  const f=fixture(),o={};
  if(mode==='skipTime')o.skipTime=true;
  if(mode==='skipDone')o.skipDone=true;
  if(mode==='wrong_time_r13')o.time={r13:f.clockPacket+8n};
  if(mode==='wrong_done_r13')o.done={r13:f.clockPacket+8n};
  if(mode==='wrong_time_thread')o.timeThread=2;
  if(mode==='wrong_done_thread')o.doneThread=2;
  if(mode==='wrong_offset')o.done={rax:1n};
  if(mode==='host_mismatch')o.time={rax:0n};
  if(mode==='wrong_selector_this')o.selector={r15:f.s+8n};
  f.vip();f.clock(o);unknown(f,['skipDone','wrong_done_thread'].includes(mode)?
   'primary_clock_observation_required':'VIP_and_clock_observation_required');
 });
test('clock','selector opcode changed before success',()=>{
 const f=fixture();f.vip();f.clock({afterTime:()=>f.u(f.clockPacket,0x1111)});unknown(f,'VIP_and_clock_observation_required');
});
for(const change of['null','ready_only','pid','sequence','socket','host','port','server_port'])test('endpoint',change,()=>{
 const f=fixture();
 if(change==='null')f.endpoint=null;
 else if(change==='ready_only')f.endpoint={ready:true};
 else f.endpoint[change]=({pid:4321,sequence:0,socket:'0x124',host:'10.0.0.1',port:0,server_port:0})[change];
 f.prime();unknown(f);assert.equal(f.events.length,0);
});
test('endpoint','revoked mid callback',()=>{
 const f=fixture();f.endpointEffect=()=>{if(f.endpointCalls===2)f.endpoint=null;};f.prime();unknown(f);assert.equal(f.events.length,0);
});
test('endpoint','socket reuse requires two new observations',()=>{
 const f=fixture();f.prime();known(f);f.endpoint.sequence++;unknown(f,'connection_generation_changed');
 f.vip();unknown(f,'primary_clock_observation_required');f.clock();known(f);
});
test('endpoint','lastError restored after all endpoint and event callbacks',()=>{
 const f=fixture();f.endpointEffect=()=>{if(f.currentInvocation)f.currentInvocation.lastError=999;};
 f.emitEffect=()=>{f.currentInvocation.lastError=888;};f.prime();known(f);assert.equal(f.ctrl.stats().dropped,0);
});
test('endpoint','lastError restored after getter throws',()=>{
 const f=fixture();f.endpointEffect=()=>{f.currentInvocation.lastError=999;throw Error('socket_query_failed');};
 f.vip();assert(f.ctrl.stats().dropped>=1);f.endpointEffect=null;unknown(f);
});
const changes=[
 ['actor',f=>f.q(f.root+0x508n,f.rid+(1n<<32n))],
 ['root',f=>f.q(f.world+0x130n,f.root+8n)],
 ['blob',f=>f.w(f.owner+0x1278n+40n,[1])],
 ['offset',f=>f.q(f.s+0xa8n,1)],
 ['IAT',f=>f.q(f.at(0x4eb2538),0x7ffb12340008n)],
 ['component',f=>f.q(f.node(0)+8n,f.owner+8n)],
 ['disconnected',f=>f.u(f.s+0x40n,0)],
 ['closed',f=>{f.endpoint=null;}],
];
for(const[name,change]of changes)test('stability',name,()=>{const f=fixture();f.prime();change(f);unknown(f);});
test('stability','read path changes on stability recheck',()=>{
 const f=fixture();f.prime();let seen=0;f.onRead=p=>{if(p===f.root+0x508n&&++seen===1)f.q(p,f.rid+1n);};unknown(f,'path_changed');
});
for(const gap of['endpoint_null','read_failure','unknown_root'])test('stability','sample gap discards both proofs '+gap,()=>{
 const f=fixture();f.prime();known(f);
 const endpoint=f.endpoint,readable=f.io.readable;
 if(gap==='endpoint_null')f.endpoint=null;
 if(gap==='read_failure')f.io.readable=()=>false;
 if(gap==='unknown_root')f.q(f.world+0x130n,0);
 unknown(f);f.endpoint=endpoint;f.io.readable=readable;f.q(f.world+0x130n,f.root);
 unknown(f,'VIP_and_clock_observation_required');f.vip();unknown(f,'primary_clock_observation_required');
 f.clock();known(f);
});
for(const v of['01','0','-1','18446744073709551616',1,undefined])test('owner','invalid expected '+v,()=>{
 const f=fixture();f.prime();unknown(f,'expected_actor_full_RID_required',()=>sample(f.io,f.base,f.root,v));
});
const now=1700000000;
const predicates=[
 ['active0 still original predicate', [{type:0,active:0,start:now-1,charged:2}],true],
 ['active1', [{type:0,active:1,start:now-1,charged:2}],true],
 ['active negative ignored', [{type:0,active:-1,start:now-1,charged:2}],true],
 ['start strict', [{type:0,start:now,charged:2}],false],
 ['end strict', [{type:0,start:now-2,charged:2}],false],
 ['future', [{type:0,start:now+1,charged:2}],false],
 ['expired', [{type:0,start:now-4,charged:2}],false],
 ['other type', [{type:1,start:now-1,charged:2}],false],
 ['empty', [],false],
 ['wrap32', [{type:0,start:now-1,charged:0xffffffff}],false],
 ['16 cards', Array.from({length:16},(_,i)=>({type:i===15?0:1,start:now-1,charged:2})),true],
];
for(const[name,cards,value]of predicates)test('predicate',name,()=>{const f=fixture({cards});f.prime();known(f,value);});
for(const boundary of['start','end'])test('predicate','separate time calls across '+boundary,()=>{
 const cards=[{type:0,start:boundary==='start'?now:now-1,charged:boundary==='start'?10:2}];
 const f=fixture({cards});f.prime();f.wall=(now*1000)+999;
 f.predicateTimes=[now*1000+999,(now+1)*1000];known(f,true);
 const taken=f.nowLog.filter(r=>r.phase==='sample'&&r.last===String(f.at(0x4eb2538))&&[2,3].includes(r.callsSinceRead));
 assert.deepEqual(taken.map(r=>r.result),f.predicateTimes);
});
test('predicate','no second clock call when end already expired',()=>{
 const f=fixture({cards:[{type:0,start:now-2,charged:2}]});f.prime();f.predicateTimes=[now*1000,NaN];known(f,false);
});
test('predicate','offset used for both native comparisons',()=>{
 const f=fixture({cards:[{type:0,start:now+9,charged:2}]});f.vip();f.clock({offset:10});known(f,true);
});
test('predicate','true result carries calibrated host expiry',()=>{
 const f=fixture({cards:[{type:0,start:1700000000,charged:11}]});f.vip();f.clock({offset:10});
 assert.equal(known(f,true).valid_until_host,1700000001);
});
test('predicate','overlapping cards extend the VIP deadline',()=>{
 const overlap=fixture({cards:[{type:0,start:1699999999,charged:3},{type:0,start:1700000001,charged:5}]});
 overlap.prime();assert.equal(known(overlap,true).valid_until_host,1700000006);
});
test('predicate','adjacent card start does not bridge a strict expiry gap',()=>{
 const adjacent=fixture({cards:[{type:0,start:1699999999,charged:3},{type:0,start:1700000002,charged:5}]});
 adjacent.prime();assert.equal(known(adjacent,true).valid_until_host,1700000002);
});
test('budget','registry loops bounded during sample',()=>{
 const f=fixture();f.prime();f.chain([f.rid+7n]);f.q(f.node(0)+16n,f.node(0));
 unknown(f,'registry_node_budget');
});
test('budget','native scope depth bounded',()=>{
 const f=fixture();for(let i=0;i<=LIMITS.max_scope_depth;i++)f.enter(0x38e2270,{rsp:f.ts-BigInt(i)*0x1000n,rcx:f.s});
 assert.equal(f.ctrl.stats().last_reason,'scope_depth_budget');assert.equal(f.ctrl.stats().active_scopes,0);
});
test('budget','thread map bounded',()=>{
 const f=fixture();for(let i=1;i<=LIMITS.max_threads+1;i++)f.enter(0x38e2270,{rsp:f.ts,rcx:f.s},{threadId:i});
 assert.equal(f.ctrl.stats().last_reason,'thread_budget');assert.equal(f.ctrl.stats().threads,LIMITS.max_threads);
});
test('budget','wallclock time budget',()=>{
 const f=fixture();f.prime();let n=0;f.nowOverride=v=>v+26*(n++);unknown(f,'time_budget');
});
for(let i=0;i<GUARDS.length;i++)test('installation','guard '+i+' drift',()=>{
 const f=fixture({autoInstall:false});f.w(f.at(GUARDS[i][0]),[0xcc]);assert.throws(f.start,/code_guard_/);assert.equal(f.hooks.size,0);
});
test('installation','partial attach detaches',()=>{
 const f=fixture({autoInstall:false});f.failAttachAt=3;assert.throws(f.start,/attach_failed/);assert.equal(f.detached.length,3);unknown(f,'vip_observer_not_installed');
});
test('installation','call RA proof rejects relocated CALL',()=>{
 const f=fixture({autoInstall:false});f.relocateCall=true;assert.throws(f.start,/callback_call_relocated/);assert.equal(f.detached.length,10);
});
test('installation','attachment duration does not consume a memory read budget',()=>{
 const f=fixture({autoInstall:false}),attach=f.io.attach;
 f.io.attach=(p,callbacks)=>{f.wall+=100;return attach(p,callbacks);};f.start();
 assert.equal(f.hooks.size,10);f.prime();known(f);
});
test('installation','stop clears and detaches, reinstallation possible',()=>{
 const f=fixture();f.prime();const before=[...f.mem];f.ctrl.stop();f.ctrl.stop();assert.equal(f.detached.length,10);
 assert.equal(f.ctrl.stats().stopped,true);unknown(f,'vip_observer_not_installed');assert.deepEqual([...f.mem],before);
 f.start();unknown(f,'VIP_and_clock_observation_required');
});
test('isolation','sampling and callbacks never modify memory or use native calls',()=>{
 const f=fixture(),before=[...f.mem];f.prime();known(f);assert.deepEqual([...f.mem],before);
});
process.stdout.write(JSON.stringify({suite:'status_vip_observer',cases,groups,guards:GUARDS,limits:LIMITS,
 proof_scope:'synthetic callback and memory behavior only; native hook scope is verified separately from saved bytes'}));
