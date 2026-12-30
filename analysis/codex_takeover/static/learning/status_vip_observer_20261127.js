// Original successful-consume observer. No game calls, memory writes, or ready input.
// Source dump SHA256: f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061
// install IO: pid, read(BigInt,n), readable(BigInt,n), now()=Date.now(),
// attach(BigInt,callbacks), getEndpoint(socketKey), emit(event).
// attach passes Frida invocation context unchanged, including lastError.
(function(g){
 'use strict';
 const GUARDS=[
  [0x38e2270,"488bc4555356574154415541564157488d6c24884881ec7801000048c745b8feffffff0f2970a80f297898440f294088440f298878ffffff440f299068ffffff440f299858ffffff0f28f14c8bf9"],
  [0x38e2c37,"418b4d008bd181ea551f00000f84f206000083fa0a0f84c7050000"],
  [0x38e32cf,"488d4dc0ff155ff25c018b0d3db55e042bc84863c1498987a8000000ff155fd35c01"],
  [0x38e333b,"488d4dc8ff15f3f15c018b0dd1b45e042bc84863c1498987a8000000ff15f3d25c01"],
  [0x38e3e20,"40555657415641574883ec4048c7442438feffffff48899c2480000000458bf14d8bf84863f2488be9"],
  [0x38e3f10,"488b44247048394424307509418bd6498bcfff5308"],
  [0x1d15dd0,"405556574154415541564157488dac2460feffff4881eca002000048c78590010000feffffff48899c24e80200004c8d71044c89742468498b16b901000000e8dcfacbff4c8bf8488985e0000000498b16488b0d38f21c05e8232e7200488bf0488985f00000004d85ff0f84fc1c0000"],
  [0x1d15eb0,"4969c0854d0000498d7e0b4803f8420fbe44300affc883f8350f873c1c00004898418b8c81587b91014903c9ffe1"],
  [0x1d178fd,"498d8778120000b9020000000f1f80000000000f10070f11000f104f100f1148100f1047200f1140200f104f300f1148300f1047400f1140400f104f500f1148500f1047600f114060488d80800000000f104f700f1148f0488dbf800000004883e90175ae0f10070f11000f104f100f1148100f1047200f114020488d1509157f03"],
  [0x1d17be4,"fd789101"],
  [0x19d58f0,"48895c2408574883ec20488bfa8bd9e86c86320033d2488b40084c8b04d8488bc7418b48184d8b481048f7f18bc2498b04c14885c0740e483b38740d488b40104885c075f2498b04c9493b04c9740f488b4008488b5c24304883c4205fc3488b5c243033c04883c4205fc3cccccccc"],
  [0x20cb230,"48895c240848896c2410565741564883ec20448bf2488bd1b901000000e89ea690ff488be84885c0747033f639b0841200007e66488d988e1200000f1f440000443973fc7546488b3dab477204488d4c2450ff15b072de028b53040313480387f8000000483bd07e23488b3d88477204488d4c2458ff158d72de02488b97f80000004803d08b03483bc27c23ffc64883c30e3bb5841200007ca632c0488b5c2440488b6c24484883c420415e5f5ec3b001ebe9"]
 ];
 const LIMITS={max_bytes:16384,max_reads:512,max_nodes:64,max_scope_depth:16,max_threads:32,max_ms:25};
 const FIELDS=['pid','sequence','socket','host','port','server_port'];
 const MAX_PTR=0x7fffffffffffn;
 const ptr=x=>BigInt(String(x)),hx=x=>'0x'+x.toString(16);
 const hex=a=>Array.from(a,b=>b.toString(16).padStart(2,'0')).join('');
 const equalBytes=(a,b)=>a.length===b.length&&a.every((v,i)=>v===b[i]);
 const address=p=>{if(p<0x10000n||p>MAX_PTR)throw Error('invalid_address');return p;};
 const pointer=p=>{address(p);if((p&7n)!==0n)throw Error('invalid_pointer');return p;};
 const sameEndpoint=(a,b)=>a!==null&&b!==null&&FIELDS.every(k=>a[k]===b[k]);
 let active=null;

 function budget(io){
  let bytes=0,reads=0;const started=io.now(),saved=[];
  function read(p,n,stable=true){
   if(io.now()-started>LIMITS.max_ms)throw Error('time_budget');
   if(bytes+n>LIMITS.max_bytes||++reads>LIMITS.max_reads)throw Error('read_budget');
   if(!Number.isInteger(n)||n<1||n>512||p<0x10000n||p+BigInt(n-1)>MAX_PTR||!io.readable(p,n))throw Error('unreadable_range');
   bytes+=n;const a=Uint8Array.from(io.read(p,n));
   if(a.length!==n)throw Error('short_read');
   if(stable)saved.push([p,a]);
   if(io.now()-started>LIMITS.max_ms)throw Error('time_budget');
   return a;
  }
  return {read,get bytes(){return bytes;},
   q:p=>new DataView(read(p,8).buffer).getBigUint64(0,true),
   u:p=>new DataView(read(p,4).buffer).getUint32(0,true),
   i:p=>new DataView(read(p,4).buffer).getInt32(0,true),
   finish(){for(const[p,a]of saved)if(!equalBytes(a,read(p,a.length,false)))throw Error('path_changed');}
  };
 }

 function install(io,base){
  if(active!==null)throw Error('vip_observer_already_installed');
  base=pointer(ptr(base));
  for(const method of ['read','readable','now','attach','getEndpoint','emit'])
   if(typeof io[method]!=='function')throw Error('missing_io_'+method);
  if(!Number.isSafeInteger(io.pid)||io.pid<1)throw Error('invalid_process_id');
  const at=va=>base+BigInt(va-0x400000),handles=[],threads=new Map();
  const counts={emitted:0,dropped:0,last_reason:null};
  let enabled=false,stopped=false,nextScope=0,generation=null;
  const drop=e=>{counts.dropped++;counts.last_reason=String(e.message||e).slice(0,128);};
  function endpoint(socket){
   const e=io.getEndpoint(socket);
   if(e===null)throw Error('confirmed_endpoint_required');
   if(e.pid!==io.pid||!Number.isSafeInteger(e.sequence)||e.sequence<1||e.socket!==socket||e.host!=='127.0.0.1'||
      !Number.isInteger(e.port)||e.port<1||e.port>65535||!Number.isInteger(e.server_port)||e.server_port<1||e.server_port>65535)
    throw Error('endpoint_tuple_invalid');
   return Object.fromEntries(FIELDS.map(k=>[k,e[k]]));
  }
  function identity(b,connection){
   const n=pointer(b.q(at(0x67efa28))),s=n+0x50n;
   if(connection!==s)throw Error('not_primary_connection');
   for(const[p,v]of [[n,0x54ec188],[n+8n,0x54ec1e0],[s,0x57aee30],[s+8n,0x57aee20]])
    if(b.q(p)!==at(v))throw Error('network_vtable_guard');
   if(b.i(s+0x40n)!==1)throw Error('connection_not_connected');
   const d=pointer(b.q(s+0x38n));
   if(b.q(d)!==at(0x5828080)||b.q(d+0x40n)!==at(0x5828100))throw Error('raw_driver_guard');
   const r=pointer(b.q(d+0x48n)),fd=b.i(r);
   if(fd<0)throw Error('socket_width_or_invalid');
   const e=endpoint(hx(BigInt(fd)));
   const world=pointer(b.q(at(0x6ee5058))),root=pointer(b.q(world+0x130n));
   if(b.q(root)!==at(0x54aee18))throw Error('MainPlayer_vtable_guard');
   if(b.read(root+0xe91n,1)[0]!==0)throw Error('actor_unavailable');
   const rid=b.q(root+0x508n);
   if(rid===0n)throw Error('actor_RID_required');
   return {n,s,d,r,root,actor:String(rid),endpoint:e};
  }
  const sameIdentity=(a,b)=>a!==null&&b!==null&&['n','s','d','r','root','actor'].every(k=>a[k]===b[k])&&sameEndpoint(a.endpoint,b.endpoint);
  function finish(b,id){
   b.finish();
   if(!sameEndpoint(id.endpoint,endpoint(id.endpoint.socket)))throw Error('endpoint_changed');
  }
  function component(b,actor){
   const tables=pointer(b.q(at(0x64396a0)+8n)),table=pointer(b.q(tables+8n));
   const buckets=pointer(b.q(table+0x10n)),count=b.u(table+0x18n);
   if(count===0)throw Error('registry_uninitialized');
   const sentinel=b.q(buckets+BigInt(count)*8n),rid=BigInt(actor);
   let node=b.q(buckets+(rid%BigInt(count))*8n),visited=0;
   while(node!==0n&&node!==sentinel){
    if(++visited>LIMITS.max_nodes)throw Error('registry_node_budget');
    pointer(node);const a=new DataView(b.read(node,24).buffer);
    if(a.getBigUint64(0,true)===rid)return pointer(a.getBigUint64(8,true));
    node=a.getBigUint64(16,true);
   }
   throw Error('actor_registry_miss');
  }
  function frames(inv){
   if(!Number.isSafeInteger(inv.threadId)||inv.threadId<1)throw Error('thread_id_required');
   let f=threads.get(inv.threadId);
   if(f===undefined){
    if(threads.size>=LIMITS.max_threads)throw Error('thread_budget');
    f=[];threads.set(inv.threadId,f);
   }
   return f;
  }
  function push(inv,kind){
   const f=frames(inv),rsp=pointer(ptr(inv.context.rsp));
   while(f.length&&rsp>=f[f.length-1].rsp)f.pop(); // stale native unwind, never reuse its proof
   if(f.length>=LIMITS.max_scope_depth){f.length=0;throw Error('scope_depth_budget');}
   const frame={kind,rsp,id:++nextScope,connection:ptr(inv.context.rcx),candidate:null};
   f.push(frame);return frame;
  }
  function top(inv,kind,delta){
   const f=threads.get(inv.threadId),frame=f&&f[f.length-1];
   if(!frame||frame.kind!==kind||ptr(inv.context.rsp)!==frame.rsp-delta)throw Error('consume_scope_missing');
   return frame;
  }
  function leave(inv){
   const f=threads.get(inv.threadId),frame=inv.__vipObserverFrame;
   if(!f||!frame)return;
   const index=f.indexOf(frame);if(index>=0)f.length=index;
   if(f.length===0)threads.delete(inv.threadId);
  }
  function invalidate(){
   generation=null;
   for(const f of threads.values())for(const frame of f)frame.candidate=null;
  }
  function guarded(fn){return function(...args){
   if(!enabled)return;
   const lastError=this.lastError;
   try{fn.apply(this,args);}catch(e){
    const f=threads.get(this.threadId);
    if(f)for(let i=f.length-1;i>=0;i--){
     const frame=f[i];if(frame.kind==='handler')continue;
     if(generation!==null&&frame.connection===generation.identity.s&&!frame.foreignActor)invalidate();
     break;
    }
    drop(e);
   }finally{this.lastError=lastError;}
  };}
  function entry(kind,init){return {
   onEnter:guarded(function(){this.__vipObserverFrame=push(this,kind);if(init)init.call(this,this.__vipObserverFrame);}),
   onLeave:guarded(function(){leave(this);})
  };}
  function commit(kind,id,data){
   if(generation===null||!sameIdentity(generation.identity,id))generation={identity:id,vip:null,clock:null};
   generation[kind]=data;
   const event={kind:kind==='vip'?'native_vip36_consumed':'native_vip_clock_calibrated',...id.endpoint,
    endpoint:{...id.endpoint},actor:id.actor,actor_root:hx(id.root),network:hx(id.n),connection:hx(id.s),
    driver:hx(id.d),raw_socket:hx(id.r),scope_id:data.scope,thread_id:data.thread};
   if(kind==='vip'){event.component=hx(data.component);event.vip_blob_hex=data.hex;event.subtype=36;}
   else {event.offset_i64=String(data.offset);event.time64_i64=String(data.time64);event.opcode=data.opcode;}
   counts.emitted++;io.emit(event);
  }
  function selector(){
   const t=top(this,'tick',0x1b8n);t.candidate=null;
   if(ptr(this.context.r15)!==t.connection)throw Error('tick_this_changed');
   const b=budget(io),packet=address(ptr(this.context.r13)),opcode=b.u(packet);
   if(opcode!==0x1f55&&opcode!==0x1f5f)return;
   const id=identity(b,t.connection),target=pointer(b.q(at(0x4eb2538)));
   finish(b,id);
    if(generation!==null&&!sameIdentity(generation.identity,id))invalidate();
    t.candidate={identity:id,packet,opcode,target,hostBefore:io.now(),time64:null};
  }
  function clockTime(opcode){return function(){
   const t=top(this,'tick',0x1b8n),c=t.candidate;
   if(c===null||c.opcode!==opcode||ptr(this.context.r15)!==t.connection||ptr(this.context.r13)!==c.packet)
    throw Error('clock_selector_scope_missing');
   c.time64=BigInt.asIntN(64,ptr(this.context.rax));c.hostAfter=io.now();
  };}
  function clockDone(opcode){return function(){
   const t=top(this,'tick',0x1b8n),c=t.candidate;t.candidate=null;
   if(c===null||c.opcode!==opcode||c.time64===null||ptr(this.context.r15)!==t.connection||ptr(this.context.r13)!==c.packet)
    throw Error('clock_consume_scope_missing');
   const b=budget(io),id=identity(b,t.connection);
   if(!sameIdentity(id,c.identity)||b.u(c.packet)!==opcode||b.q(at(0x4eb2538))!==c.target)throw Error('clock_source_changed');
   const offset=BigInt.asIntN(64,b.q(id.s+0xa8n));
   if(offset!==BigInt.asIntN(64,ptr(this.context.rax)))throw Error('clock_store_mismatch');
   const before=BigInt(Math.floor(c.hostBefore/1000)),after=BigInt(Math.floor(c.hostAfter/1000));
   if(after<before||after-before>1n||c.time64<before||c.time64>after)throw Error('time64_host_clock_mismatch');
   finish(b,id);commit('clock',id,{offset,time64:c.time64,target:c.target,opcode,scope:t.id,thread:this.threadId});
  };}
  function callbackCandidate(){
   const d=top(this,'dispatch',0x68n);d.candidate=null;d.foreignActor=false;
   if(d.opcode!==0xda3)return;
   if(ptr(this.context.rbp)!==d.connection||ptr(this.context.r15)!==d.payload||Number(BigInt.asUintN(32,ptr(this.context.rsi)))!==d.opcode)
    throw Error('dispatcher_register_scope');
   const b=budget(io),node=pointer(ptr(this.context.rbx));
   if(b.u(node)!==0xda3||b.q(node+8n)!==at(0x1d15dd0))throw Error('DA3_callback_target');
   const id=identity(b,d.connection);finish(b,id);
   if(generation!==null&&!sameIdentity(generation.identity,id))invalidate();
   d.candidate={identity:id,handlerStarted:false};
  }
  function handlerEnter(h){
   const f=frames(this),d=f[f.length-2],c=d&&d.candidate;
   if(!d||d.kind!=='dispatch'||c===null||c===undefined||c.handlerStarted||d.opcode!==0xda3||
      ptr(this.returnAddress)!==at(0x38e3f25)||h.rsp!==d.rsp-0x70n||ptr(this.context.rcx)!==d.payload)
    throw Error('DA3_direct_call_scope_required');
   c.handlerStarted=true;
   const b=budget(io);
   if(b.u(d.payload)!==0xda3)throw Error('DA3_outer_RID_mismatch');
   if(String(b.q(d.payload+4n))!==c.identity.actor){d.foreignActor=true;throw Error('DA3_outer_RID_mismatch');}
   b.finish();h.dispatch=d;h.candidate=c;h.packet=d.payload;
  }
  function copyDone(){
   const h=top(this,'handler',0x2d8n),d=h.dispatch,c=h.candidate;
   if(!d||c===null||c===undefined)throw Error('VIP_copy_scope_required');
   const f=frames(this);if(f[f.length-2]!==d||d.candidate!==c)throw Error('VIP_reentry_scope_changed');
   const b=budget(io),id=identity(b,d.connection);
   if(!sameIdentity(id,c.identity)||String(b.q(h.packet+4n))!==id.actor)throw Error('VIP_owner_changed');
   const source=address(ptr(this.context.rdi)-0x100n),first=h.packet+15n,relative=source-first;
   if(relative<0n||relative%0x4d85n!==0n||relative/0x4d85n>=BigInt(b.read(h.packet+12n,1)[0])||b.read(source-1n,1)[0]!==36)
    throw Error('VIP_subtype_scope_mismatch');
   const owner=component(b,id.actor);
   if(ptr(this.context.r15)!==owner)throw Error('VIP_component_owner_mismatch');
   const copied=b.read(owner+0x1278n,0x130),original=b.read(source,0x130),view=new DataView(copied.buffer);
   if(!equalBytes(copied,original))throw Error('VIP_copy_not_complete');
   if(String(view.getBigUint64(4,true))!==id.actor)throw Error('VIP_inner_RID_mismatch');
   const count=view.getInt32(12,true);if(count<0||count>16)throw Error('VIP_card_count_invalid');
   finish(b,id);commit('vip',id,{component:owner,hex:hex(copied),count,scope:h.id,thread:this.threadId});
  }
  function stop(){
   if(stopped)return;stopped=true;enabled=false;generation=null;threads.clear();
   for(const handle of handles)handle.detach();
   if(active===controller)active=null;
  }
  const controller={base,io,identity,component,finish,sameIdentity,
   get generation(){return generation;},invalidate,stop,
   stats(){return {...counts,active_scopes:Array.from(threads.values()).reduce((n,f)=>n+f.length,0),threads:threads.size,stopped};}
  };
  try{
   const b=budget(io);
   for(const[va,want]of GUARDS)if(hex(b.read(at(va),want.length/2))!==want)throw Error('code_guard_'+va.toString(16));
   const specs=[
    [0x38e2270,entry('tick')],
    [0x38e3e20,entry('dispatch',function(d){d.opcode=Number(BigInt.asUintN(32,ptr(this.context.rdx)));d.payload=ptr(this.context.r8);})],
    [0x38e3f10,{onEnter:guarded(callbackCandidate)}],
    [0x1d15dd0,entry('handler',handlerEnter)],
    [0x1d17978,{onEnter:guarded(copyDone)}],
    [0x38e2c37,{onEnter:guarded(selector)}],
    [0x38e32d9,{onEnter:guarded(clockTime(0x1f5f))}],
    [0x38e3345,{onEnter:guarded(clockTime(0x1f55))}],
    [0x38e32eb,{onEnter:guarded(clockDone(0x1f5f))}],
    [0x38e3357,{onEnter:guarded(clockDone(0x1f55))}]
   ];
   for(const[va,callbacks]of specs)handles.push(io.attach(at(va),callbacks));
   // An adapter relocating the original indirect CALL would destroy its RA proof.
   if(hex(budget(io).read(at(0x38e3f22),3,false))!=='ff5308')throw Error('callback_call_relocated');
   active=controller;enabled=true;
   return {stop,invalidate:controller.invalidate,stats:controller.stats};
  }catch(e){stop();throw e;}
 }

 function sample(io,base,actorRoot,expectedActor){
  let b=null,actor=null,e=null;
  const result=(known,value,reason,validUntilHost)=>{
   const row={known,value:known?value:null,reason:String(reason).slice(0,128),bytes:b===null?0:b.bytes,actor,endpoint:e};
   if(known&&value)row.valid_until_host=validUntilHost;
   return row;
  };
  try{
   if(active===null)throw Error('vip_observer_not_installed');
   if(ptr(base)!==active.base)throw Error('observer_base_mismatch');
   if(typeof expectedActor!=='string'||!(/^[1-9][0-9]{0,19}$/).test(expectedActor)||BigInt(expectedActor)>0xffffffffffffffffn)
    throw Error('expected_actor_full_RID_required');
   b=budget(io);const at=va=>active.base+BigInt(va-0x400000),n=pointer(b.q(at(0x67efa28))),id=active.identity(b,n+0x50n);
   actor=id.actor;e={...id.endpoint};
   if(id.root!==ptr(actorRoot)||actor!==expectedActor){active.invalidate();throw Error('actor_RID_changed');}
   const gen=active.generation;
   if(gen===null)return result(false,null,'VIP_and_clock_observation_required');
   if(!active.sameIdentity(gen.identity,id)){active.invalidate();throw Error('connection_generation_changed');}
   if(gen.vip===null)return result(false,null,'VIP_copy_observation_required');
   if(gen.clock===null)return result(false,null,'primary_clock_observation_required');
   const owner=active.component(b,actor);
   if(owner!==gen.vip.component){active.invalidate();throw Error('VIP_component_changed');}
   const blob=b.read(owner+0x1278n,0x130),view=new DataView(blob.buffer);
   if(hex(blob)!==gen.vip.hex||String(view.getBigUint64(4,true))!==actor){active.invalidate();throw Error('VIP_blob_changed_without_observation');}
   const offset=BigInt.asIntN(64,b.q(id.s+0xa8n));
   if(offset!==gen.clock.offset||b.q(at(0x4eb2538))!==gen.clock.target){active.invalidate();throw Error('clock_changed_without_observation');}
   const currentTime=()=>{
    const hostMillis=active.io.now();
    if(!Number.isSafeInteger(hostMillis)||hostMillis<0)throw Error('host_wall_clock_required');
    return BigInt.asIntN(64,BigInt(Math.floor(hostMillis/1000))+offset);
   };
   const count=view.getInt32(12,true);
   if(count<0||count>16)throw Error('VIP_card_count_invalid');
   let value=false,coverageEnd=null;
   const intervals=[];
   for(let i=0;i<count;i++){
    const p=16+14*i;
    if(view.getInt32(p+2,true)!==0)continue;
    const start=BigInt(view.getUint32(p+6,true));
    const expiry=BigInt((view.getUint32(p+6,true)+view.getUint32(p+10,true))>>>0);
    if(start<expiry)intervals.push({start,expiry});
    // Original 20cb297/2ba: end > time64()+offset, then start < time64()+offset.
    if(expiry>currentTime()&&start<currentTime()){
     value=true;
     if(coverageEnd===null||expiry>coverageEnd)coverageEnd=expiry;
    }
   }
   let validUntilHost=null;
   if(value){
    let end=coverageEnd;
    while(true){
     let next=end;
     for(const interval of intervals)if(interval.start<end&&interval.expiry>next)next=interval.expiry;
     if(next===end)break;
     end=next;
    }
    validUntilHost=Number(end-offset);
    if(!Number.isSafeInteger(validUntilHost))throw Error('VIP_deadline_out_of_safe_range');
   }
   active.finish(b,id);return result(true,value,'observed_original_VIP0',validUntilHost);
  }catch(error){
   if(active!==null)active.invalidate();
   return result(false,null,error.message||error);
  }
 }
 const api={GUARDS,LIMITS,install,sample};
 if(typeof module!=='undefined'&&module.exports)module.exports=api;
 else g.__offlineStatusVipObserver=api;
})(globalThis);
