// Pure read-only mirror of original StatusWater getter. No native calls/hooks.
// actorRoot is the COMPLETE world+130 MainPlayer, never its +20 interface.
// Caller must attach its existing scene/map scope to this result.
(function (g) {
 'use strict';
 const GUARDS=[
  [0x1a44360,'4883ec38488b81a81500004885c07467'],
  [0x1a44384,'4c8bc94c8bd03951207c06488b4908eb'],
  [0x1b204a4,'ba18000000488bcbe8af3ef2ffeb1583'],
  [0x265da19,'4084ff0f85fffeffff488bbb30010000'],
  [0x265da2e,'488b4720488d4f20ff90b0000000483b'],
  [0x265da41,'4438bf910e0000488bf7490f45f7e9cd']
 ];
 const hex=b=>Array.from(b,v=>v.toString(16).padStart(2,'0')).join('');
 const ptrOK=p=>p>=0x10000n&&p<=0x7fffffffffffn&&(p&7n)===0n;
 function sample(io,base,actorRoot,expectedActor){
  let bytes=0,nodes=0;const start=io.now(),seen=new Set(),snapshots=[];
  const out=(known,value,reason)=>({known,value:known?value:null,status_enum:24,reason,nodes,bytes});
  try{
   base=BigInt(base);actorRoot=BigInt(actorRoot);
   if(!/^[1-9][0-9]{0,19}$/.test(String(expectedActor)))throw Error('actor scope');
   const at=va=>base+BigInt(va-0x400000);
   function read(p,n,stable=true){
    if(io.now()-start>20)throw Error('time budget');
    if(bytes+n>16384)throw Error('byte budget');
    if(!ptrOK(p&~7n)||!io.readable(p,n))throw Error('unreadable range');
    const b=Uint8Array.from(io.read(p,n));bytes+=n;
    if(io.now()-start>20)throw Error('time budget');
    if(b.length!==n)throw Error('short read');
    if(stable)snapshots.push([p,b]);return b;
   }
   const u64=(p)=>new DataView(read(p,8).buffer).getBigUint64(0,true);
   const i32=(b,o)=>new DataView(b.buffer,b.byteOffset,b.byteLength).getInt32(o,true);
   for(const [va,want]of GUARDS)if(hex(read(at(va),16,false))!==want)throw Error('code guard');
   const world=u64(at(0x6ee5058));if(!ptrOK(world))throw Error('world unavailable');
   if(u64(world+0x130n)!==actorRoot)throw Error('actor root changed');
   if(u64(actorRoot)!==at(0x54aee18))throw Error('MainPlayer root vtable');
   if(read(actorRoot+0xe91n,1)[0]!==0)throw Error('actor unavailable');
   if(String(u64(actorRoot+0x508n))!==String(expectedActor))throw Error('actor RID changed');
   const tree=u64(actorRoot+0x15a8n);
   if(tree===0n){
    for(const [p,b]of snapshots)if(hex(read(p,b.length,false))!==hex(b))throw Error('sample changed');
    return out(true,false,'original null status tree returns false');
   }
   if(!ptrOK(tree))throw Error('status tree unavailable');
   const sentinel=tree+8n;let cur=u64(tree+0x18n),candidate=null;
   let low=-2147483649,high=2147483647;
   while(cur!==0n){
    if(++nodes>64)throw Error('node budget');
    if(!ptrOK(cur)||cur===sentinel||seen.has(String(cur)))throw Error('invalid/cyclic node');
    seen.add(String(cur));const b=read(cur,0x28),key=i32(b,0x20);
    if(key<=low||key>high)throw Error('tree ordering');
    const v=new DataView(b.buffer,b.byteOffset,b.byteLength);
    // Native cmp [node+20],edx; jl -> child+0, otherwise child+8.
    if(key>=24){candidate={key,count:i32(b,0x24)};high=key;cur=v.getBigUint64(8,true);}
    else{low=key;cur=v.getBigUint64(0,true);}
   }
   for(const [p,b]of snapshots)if(hex(read(p,b.length,false))!==hex(b))throw Error('sample changed');
   return out(true,candidate!==null&&candidate.key===24&&candidate.count>0,'stable native status tree');
  }catch(e){return out(false,null,String(e.message||e));}
 }
 const api={GUARDS,sample};
 if(typeof module!=='undefined'&&module.exports)module.exports=api;
 else g.__offlineStatusWaterReader=api;
})(globalThis);

// Read-only original IsInStatus(StatusBattle): complete Actor+EB0 equals2.
(function(g){
 'use strict';
 const GUARDS=[
  [0x1b1da85,'488d153c659a03e80f72bffe488d5510'],
  [0x1b1da99,'488bcbe87ffcbffec7000e000000e854'],
  [0x1b20454,'83f90e745a83f918744683f92d743080'],
  [0x1b204b3,'83bbb00e000002400f94c7eb0b488bcb'],
  [0x265da19,'4084ff0f85fffeffff488bbb30010000'],
  [0x265da2e,'488b4720488d4f20ff90b0000000483b'],
  [0x265da41,'4438bf910e0000488bf7490f45f7e9cd']
 ];
 const hex=b=>Array.from(b,v=>v.toString(16).padStart(2,'0')).join('');
 const ptrOK=p=>p>=0x10000n&&p<=0x7fffffffffffn&&(p&7n)===0n;
 function sample(io,base,actorRoot,expectedActor){
  let bytes=0;const snapshots=[];
  const out=(known,state,reason)=>({known,value:known?state===2:null,actor_state:known?state:null,reason,bytes});
  try{
   const start=io.now();base=BigInt(base);actorRoot=BigInt(actorRoot);
   if(!ptrOK(base)||!ptrOK(actorRoot))throw Error('actor root/base unavailable');
   if(!/^[1-9][0-9]{0,19}$/.test(String(expectedActor))||BigInt(expectedActor)>0xffffffffffffffffn)throw Error('actor scope');
   const at=va=>base+BigInt(va-0x400000);
   function read(p,n,stable=true){
    if(io.now()-start>20)throw Error('time budget');
    if(bytes+n>2048)throw Error('byte budget');
    if(!ptrOK(p&~7n)||!io.readable(p,n))throw Error('unreadable range');
    const b=Uint8Array.from(io.read(p,n));bytes+=n;
    if(b.length!==n)throw Error('short read');
    if(io.now()-start>20)throw Error('time budget');
    if(stable)snapshots.push([p,b]);return b;
   }
   const u64=p=>new DataView(read(p,8).buffer).getBigUint64(0,true);
   for(const[va,want]of GUARDS)if(hex(read(at(va),16))!==want)throw Error('code guard');
   const world=u64(at(0x6ee5058));if(!ptrOK(world))throw Error('world unavailable');
   if(u64(world+0x130n)!==actorRoot)throw Error('actor root changed');
   if(u64(actorRoot)!==at(0x54aee18))throw Error('MainPlayer root vtable');
   if(read(actorRoot+0xe91n,1)[0]!==0)throw Error('actor unavailable');
   if(String(u64(actorRoot+0x508n))!==String(expectedActor))throw Error('actor RID changed');
   const state=new DataView(read(actorRoot+0xeb0n,4).buffer).getInt32(0,true);
   for(const[p,b]of snapshots)if(hex(read(p,b.length,false))!==hex(b))throw Error('sample changed');
   return out(true,state,'stable original battle state');
  }catch(e){return out(false,null,String(e.message||e));}
 }
 const api={GUARDS,sample};
 if(typeof module!=='undefined'&&module.exports)module.exports=api;
 else g.__offlineStatusBattleReader=api;
})(globalThis);

// Read-only original gender disguise guard: category-1 RID value; verify a populated cache.
// Evidence expansion SHA-256: fe0dd2860b7ce8bbdbe9279dd1ef6df6b8368fdb6bc815e6c6debff0e6e73039
// Evidence owner SHA-256: 391b9315010c057a3724f84d3b795e805e7f43c771a76aa3a3af31bfbb6801a2
// Saved dump SHA-256: f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061
(function(g){
 'use strict';
 const GUARDS=[
  [0x19d58f0,"48895c2408574883ec20488bfa8bd9e86c86320033d2488b40084c8b04d8488bc7418b48184d8b481048f7f18bc2498b04c14885c0740e483b38740d488b40104885c075f2498b04c9493b04c9740f488b4008488b5c24304883c4205fc3488b5c243033c04883c4205fc3"],
  [0x1cfdf70,"4883ec3848c7442420feffffffba3c00000065488b042558000000488b088b040a390575168f057f0c488d0500b773044883c438c3488d0d60168f05e8af043b02833d54168f05ff75dfe8d1cfa60190488d0dd9601903e864023b0290488d0d38168f05e827043b02488d05c0b673044883c438c3"],
  [0x1b94ee1,"488b1d48abc5044885db7544488b05640135054885c0741c488b88300100004885c974104883c120488b01ff90b00000004c8bf0498bd6b901000000e8ce09e4ff488bd848890504abc5044885c07485"],
  [0x1b951b4,"0fb683c401000004257475488d0dca999403e895dcac0033c948894da848894db0c645b70f4c8bc03808740849ffc041380875f8488bd0488d4da8e87c6bb0fe90ba05000000448d4215488d4da8e8a950ad00900fbe45b7c1e8072401741a488b55a84885d27411488b0d8d7fc504488b014533c0ff501890b001e955faffff"]
 ];
 const MAX_MS=20,MAX_BYTES=4096,MAX_NODES=64;
 const MAX_PTR=0x7fffffffffffn;
 const hex=b=>Array.from(b,v=>v.toString(16).padStart(2,'0')).join('');
 const ptrOK=p=>p>=0x10000n&&p<=MAX_PTR&&(p&7n)===0n;
 function sample(io,base,actorRoot,expectedActor){
  let bytes=0;const snapshots=[];
  const out=(known,encoded,reason)=>({known,value:known?encoded!==0xdb:null,encoded_byte:known?encoded:null,reason,bytes});
  try{
   const start=io.now();base=BigInt(base);actorRoot=BigInt(actorRoot);
   if(!ptrOK(base)||!ptrOK(actorRoot))throw Error('actor root/base unavailable');
   const actor=String(expectedActor);
   if(!/^[1-9][0-9]{0,19}$/.test(actor)||BigInt(actor)>0xffffffffffffffffn)throw Error('actor scope');
   const rid=BigInt(actor),at=va=>base+BigInt(va-0x400000);
   function read(p,n,stable=true){
    if(io.now()-start>MAX_MS)throw Error('time budget');
    if(bytes+n>MAX_BYTES)throw Error('byte budget');
    if(!ptrOK(p&~7n)||p+BigInt(n-1)>MAX_PTR||!io.readable(p,n))throw Error('unreadable range');
    const b=Uint8Array.from(io.read(p,n));bytes+=n;
    if(b.length!==n)throw Error('short read');
    if(io.now()-start>MAX_MS)throw Error('time budget');
    if(stable)snapshots.push([p,b]);return b;
   }
   const u64=p=>new DataView(read(p,8).buffer).getBigUint64(0,true);
   for(const[va,want]of GUARDS)if(hex(read(at(va),want.length/2))!==want)throw Error('code guard');
   const world=u64(at(0x6ee5058));if(!ptrOK(world))throw Error('world unavailable');
   if(u64(world+0x130n)!==actorRoot)throw Error('actor root changed');
   if(u64(actorRoot)!==at(0x54aee18))throw Error('MainPlayer root vtable');
   if(read(actorRoot+0xe91n,1)[0]!==0)throw Error('actor unavailable');
   if(u64(actorRoot+0x508n)!==rid)throw Error('actor RID changed');
   const cache=u64(at(0x67efa30));if(cache!==0n&&!ptrOK(cache))throw Error('disguise cache unavailable');
   const tables=u64(at(0x64396a0)+8n);if(!ptrOK(tables))throw Error('registry uninitialized');
   const table=u64(tables+8n);if(!ptrOK(table))throw Error('category 1 unavailable');
   const data=new DataView(read(table+0x10n,12).buffer);
   const buckets=data.getBigUint64(0,true),count=data.getUint32(8,true);
   if(count===0)throw Error('dictionary uninitialized');
   if(!ptrOK(buckets))throw Error('dictionary buckets unavailable');
   const sentinel=u64(buckets+BigInt(count)*8n);
   let node=u64(buckets+(rid%BigInt(count))*8n),nodes=0;
   while(node!==0n&&node!==sentinel){
    if(++nodes>MAX_NODES)throw Error('node budget');
    if(!ptrOK(node))throw Error('dictionary node unavailable');
    const entry=new DataView(read(node,24).buffer);
    if(entry.getBigUint64(0,true)===rid){
     const value=entry.getBigUint64(8,true);
     if(value===0n)throw Error('actor entry empty');
     if(!ptrOK(value))throw Error('actor entry unavailable');
     if(cache!==0n&&value!==cache)throw Error('disguise cache actor mismatch');
     const encoded=read(value+0x1c4n,1)[0];
     for(const[p,b]of snapshots)if(hex(read(p,b.length,false))!==hex(b))throw Error('sample changed');
     return out(true,encoded,cache===0n?'stable original disguise guard via registry':'stable original disguise guard');
    }
    node=entry.getBigUint64(16,true);
   }
   throw Error('actor RID not found');
  }catch(e){return out(false,null,String(e.message||e));}
 }
 const api={GUARDS,sample};
 if(typeof module!=='undefined'&&module.exports)module.exports=api;
 else g.__offlineStatusDisguiseReader=api;
})(globalThis);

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

// Fixed original FollowLink dispatcher selector. GUARDS are original VAs (IB400000).
(function(g){
 'use strict';
 const POLICY='original-follow-link-dispatcher-read-only';
 const GUARDS=[
  [0x2e3d879,'488b0df8770a044885c9743b488b4110488b4918483bc17424833801750f817804bb00000075068378081174064883c029ebe1b0018805e4523a04eb1132c08805da523a04eb070fb605d1523a0484c00f84e7010000'],
  [0x2e3db07,'488b0d6a750a04884424640f114424400f114c24504885c97440488b4110488b4918483bc1741f6690833801750f817804bb00000075068378081174134883c029483bc175e332c0880544503a04eb11b00188053a503a04eb070fb60531503a0484c00f849d000000']
 ];
 const hex=b=>Array.from(b,v=>v.toString(16).padStart(2,'0')).join('');
 const ptrOK=p=>p>=0x10000n&&p<=0x7fffffffffffn&&(p&7n)===0n;
 const address=p=>'0x'+p.toString(16);
 function sample(io,base){
  let bytes=0,acl=null,begin=null,end=null,cap=null,rows=null,cache=null,matched=null;
  const snapshots=[];
  const out=(known,mode,reason)=>({policy:POLICY,known,mode:known?mode:null,reason:String(reason).slice(0,160),bytes,
   acl:acl===null?null:address(acl),begin:begin===null?null:address(begin),
   end:end===null?null:address(end),cap:cap===null?null:address(cap),rows,
   raw_cache:cache,selector:[1,187,17],match_row:known?matched:null});
  try{
   const start=io.now();base=BigInt(base);
   if(!ptrOK(base))throw Error('module base unavailable');
   const at=va=>base+BigInt(va-0x400000);
   function read(p,n,stable=true){
    if(io.now()-start>20)throw Error('time budget');
    if(bytes+n>100000)throw Error('byte budget');
    if(p<0x10000n||p+BigInt(n)>0x800000000000n||!io.readable(p,n))throw Error('unreadable range');
    bytes+=n;const b=Uint8Array.from(io.read(p,n));
    if(b.length!==n)throw Error('short read');
    if(io.now()-start>20)throw Error('time budget');
    if(stable)snapshots.push([p,b]);return b;
   }
   const u64=p=>new DataView(read(p,8).buffer).getBigUint64(0,true);
   for(const[va,want]of GUARDS)if(hex(read(at(va),want.length/2))!==want)throw Error('code guard');
   acl=u64(at(0x6ee5078));cache=read(at(0x71e2b98),1)[0];
   let mode;
   if(acl===0n){rows=0;mode=cache===0?'old':'new';}
   else{
    if(!ptrOK(acl))throw Error('ACL pointer');
    if(u64(acl)!==at(0x560c368))throw Error('ACL vtable');
    const header=new DataView(read(acl+0x10n,24).buffer);
    begin=header.getBigUint64(0,true);end=header.getBigUint64(8,true);cap=header.getBigUint64(16,true);
    if(end<begin||cap<end||(end-begin)%41n!==0n||(cap-begin)%41n!==0n)throw Error('ACL vector bounds');
    if(begin===0n){
     if(end!==0n||cap!==0n)throw Error('ACL vector bounds');
    }else if(begin<0x10000n||cap>0x7fffffffffffn)throw Error('ACL vector address');
    const count=(end-begin)/41n;
    if(count>4096n)throw Error('ACL row budget');
    rows=Number(count);
    for(let i=0;i<rows;i++){
     const row=new DataView(read(begin+BigInt(i)*41n,12).buffer);
     if(row.getInt32(0,true)===1&&row.getInt32(4,true)===187&&row.getInt32(8,true)===17&&matched===null)matched=i;
    }
    mode=matched===null?'old':'new';
   }
   for(const[p,b]of snapshots)if(hex(read(p,b.length,false))!==hex(b))throw Error('sample changed');
   return out(true,mode,'stable original dispatcher selector');
  }catch(e){return out(false,null,String(e.message||e));}
 }
 const api={POLICY,GUARDS,sample};
 g.__offlineYouyuFollowModeReader=api;
 if(typeof module!=='undefined'&&module.exports)module.exports=api;
})(globalThis);

// Scoped local name-display policy through the original unit method.
// Runs exclusively from the parent's existing main-thread tick. No hook here.
// No resource/type/label/global setting writes; mode3 user preference retained.
(() => {
 const NPC_KIND=2n,PLAYER_KIND=1n;
 // Exact map IDs in the retained original-fixed-auto world-mob catalog.
 const WORLD_MAPS=new Set([10001,10010,10011,10002,10013,10012,10009,10004,10005,10006,10003,10007,10031,10032,10020,10021,10022,10023,10053,10054,10055,10056,10057,10058,10059,10060,10061,10062,10064,10065,10069,10070,10072,10074,20027,10015,10332,10333,10334,10029,10019,10034,10038,10039,10198,10080,10091,10096,10097,10098,10099]);
 function rid(v,kind){try{return typeof v==='string'&&/^[1-9][0-9]{0,19}$/.test(v)&&BigInt(v)<2n**64n&&((BigInt(v)>>48n)&15n)===kind;}catch(_){return false;}}
 const text=v=>typeof v==='string'&&v.length>0&&v.length<=128;
 const generation=v=>Number.isSafeInteger(v)&&v>=1;
 function validTarget(t){return t&&rid(t.target,NPC_KIND)&&Number.isInteger(t.template_id)&&t.template_id>0&&t.template_id<2147483648&&generation(t.generation);}
 function validContext(c){return c&&text(c.scene)&&rid(c.actor,PLAYER_KIND)&&WORLD_MAPS.has(c.map_id);}
 function validCommand(c){return validContext(c)&&typeof c.token==='string'&&/^[a-fA-F0-9]{32}$/.test(c.token)&&validTarget(c);}
 const sameScope=(a,b)=>a&&b&&['scene','actor','map_id'].every(k=>a[k]===b[k]);
 function createQueue({clock=Date.now,timeoutMs=5000,retryMs=100,maxAttempts=32}={}){
  let context=null,queue=[],results=[],seen=new Map(),latest=new Map();
  function result(c,extra){const r={kind:'world_mob_name_result',token:c.token,scene:c.scene,actor:c.actor,map_id:c.map_id,target:c.target,template_id:c.template_id,generation:c.generation,ok:false,B91:null,B90:null,AC:null,before:null,after:null,...extra};results.push(r);seen.set(c.token,r);while(seen.size>512)seen.delete(seen.keys().next().value);return r;}
  function allowed(c){const t=latest.get(c.target);return sameScope(context,c)&&t&&t.template_id===c.template_id&&t.generation===c.generation;}
  function drain(){const r=results;results=[];return r;}
  return {
   setContext(c){
    if(c===null||!validContext(c)){context=null;for(const j of queue)result(j.command,{reason:'context_revoked'});queue=[];latest.clear();return;}
    const changed=!sameScope(context,c);context={scene:c.scene,actor:c.actor,map_id:c.map_id};
    const keep=[];for(const j of queue){if(changed||!allowed(j.command))result(j.command,{reason:'context_revoked'});else keep.push(j);}queue=keep;
    if(changed){seen.clear();latest.clear();}
   },
   enqueue(c){
    if(!validCommand(c))return false;
    if(!sameScope(context,c)){result(c,{reason:'outside_owner_scope'});return true;}
    const prior=latest.get(c.target);
    if(prior&&(c.generation<prior.generation||c.generation===prior.generation&&c.template_id!==prior.template_id)){result(c,{reason:'stale_target_generation'});return true;}
    if(seen.has(c.token)){results.push({...seen.get(c.token),duplicate:true});return true;}
    if(queue.some(j=>j.command.token===c.token))return true;
    if(prior&&c.generation>prior.generation){const keep=[];for(const j of queue){if(j.command.target===c.target)result(j.command,{reason:'target_generation_revoked'});else keep.push(j);}queue=keep;}
    latest.delete(c.target);latest.set(c.target,{template_id:c.template_id,generation:c.generation});
    // Keep pending-target generation guards, evict oldest inactive RID history.
    // Queue<=128, hence a nonpending candidate always exists above1024.
    if(latest.size>1024){const pending=new Set(queue.map(j=>j.command.target));for(const target of latest.keys()){if(!pending.has(target)&&target!==c.target){latest.delete(target);if(latest.size<=1024)break;}}}
    if(queue.length>=128){result(c,{reason:'queue_full'});return true;}
    const now=clock();queue.push({command:{...c},created:now,deadline:now+timeoutMs,next:now,attempts:0});return true;
   },
   tick(execute){
    const now=clock(),limit=queue.length;let budget=4;
    for(let n=0;n<limit&&budget>0&&queue.length;n++){
     const j=queue.shift(),c=j.command;
     if(!allowed(c)){result(c,{reason:'context_revoked'});continue;}
     if(now>=j.deadline||j.attempts>=maxAttempts){result(c,{reason:'target_timeout'});continue;}
     if(now<j.next){queue.push(j);continue;}
     budget--;j.attempts++;
     let out;try{out=execute(c);}catch(e){out={ok:false,reason:String(e)};}
     if(!out||typeof out.ok!=='boolean')out={ok:false,reason:'invalid_executor_result'};
     if(out.retry===true&&!out.ok){j.next=now+retryMs;queue.push(j);}
     else result(c,out);
    }
   },
   revoke(reason='native_owner_changed'){context=null;for(const j of queue)result(j.command,{reason});queue=[];latest.clear();},
   context:()=>context,drain,size:()=>queue.length,targetCount:()=>latest.size
  };
 }
 if(typeof module!=='undefined'&&module.exports){module.exports={rid,validTarget,validContext,validCommand,createQueue};return;}

 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=va=>base.add(va-0x400000);
 const queue=createQueue(),expected='48895c2418554883ec2048897c243848',getter='488b81e8040000c3cccccccccccccccc';
 const signature=p=>Array.from(new Uint8Array(p.readByteArray(16)),x=>x.toString(16).padStart(2,'0')).join('');
 let enable=null,worldAtContext=null,playerAtContext=null;
 function flush(){for(const r of queue.drain())send(r);}
 function lookup(m,rid,countOffset,bucketOffset){
  const n=m.add(countOffset).readU32(),b=m.add(bucketOffset).readPointer();
  if(n<1||n>100000||b.isNull())throw Error('actor hash bounds');
  const sentinel=b.add(n*8).readPointer(),seen=new Set();let p=b.add(Number(BigInt(rid)%BigInt(n))*8).readPointer();
  while(!p.isNull()&&!p.equals(sentinel)&&!seen.has(String(p))&&seen.size<1000){seen.add(String(p));if(p.readU64().toString()===rid)return p.add(8).readPointer();p=p.add(0x10).readPointer();}
  return null;
 }
 function component(category,rid){const types=at(0x64396a0).add(8).readPointer();if(types.isNull())return null;const m=types.add(category*8).readPointer();return m.isNull()?null:lookup(m,rid,0x18,0x10);}
 function actualOwner(c){
  const world=at(0x6ee5058).readPointer();if(world.isNull())return null;
  const player=world.add(0x130).readPointer();if(player.isNull())return null;
  if(!player.readPointer().equals(at(0x54aee18))||player.add(0xe91).readU8()!==0)throw Error('local player type/availability');
  const secondary=player.add(0x20).readPointer();
  if(!secondary.add(0xb0).readPointer().equals(at(0x1ab6100))||signature(at(0x1ab6100))!==getter)throw Error('local player RID ABI guard');
  if(player.add(0x508).readU64().toString()!==c.actor)throw Error('local player identity changed');
  return {world,player};
 }
 function run(c){
  if(signature(at(0x1a32a60))!==expected)return {ok:false,reason:'name_method_signature'};
  let owner;try{owner=actualOwner(c);}catch(e){queue.revoke('native_owner_changed');worldAtContext=null;playerAtContext=null;return {ok:false,reason:String(e)};}
  if(!owner)return {ok:false,retry:true,reason:'local_player_not_ready'};
  const {world,player}=owner;
  if(worldAtContext!==null&&(!world.equals(worldAtContext)||!player.equals(playerAtContext))){queue.revoke('native_scene_object_changed');worldAtContext=null;playerAtContext=null;return {ok:false,reason:'native_scene_object_changed'};}
  if(worldAtContext===null){worldAtContext=world;playerAtContext=player;}
  const m=world.add(0x78).readPointer();if(m.isNull())return {ok:false,retry:true,reason:'unit_manager_not_ready'};
  const unit=lookup(m,c.target,0xa0,0x98);if(unit===null||unit.isNull())return {ok:false,retry:true,reason:'target_not_ready'};
  if(!unit.readPointer().equals(at(0x54b03c0)))return {ok:false,reason:'target_not_ordinary_npc'};
  const secondary=unit.add(0x20).readPointer();
  if(!secondary.equals(at(0x54b0b28))||!secondary.add(0xb0).readPointer().equals(at(0x1ab6100)))return {ok:false,reason:'target_RID_ABI_guard'};
  if(unit.add(0x508).readU64().toString()!==c.target||unit.add(0x3798).readS32()!==c.template_id)return {ok:false,reason:'target_identity_or_template_changed'};
  if(unit.add(0xe91).readU8()!==0)return {ok:false,retry:true,reason:'target_unavailable'};
  const basic=component(1,c.target),npc=component(4,c.target);
  if(basic===null||npc===null||basic.isNull()||npc.isNull())return {ok:false,retry:true,reason:'target_component_not_ready'};
  if(npc.add(0x118).readS32()!==c.template_id)return {ok:false,reason:'target_component_template_changed'};
  if(((basic.add(0x114).readU32()^0xa59cf5b6)|0)<=0||((basic.add(0x11c).readU32()^0xa59cf5b6)|0)<=0)return {ok:false,reason:'target_not_living'};
  if(!unit.readPointer().add(0x270).readPointer().equals(at(0x1a32a60)))return {ok:false,reason:'target_name_method_vtable'};
  const still=actualOwner(c);
  if(!still||!still.world.equals(world)||!still.player.equals(player)||!at(0x6ee5058).readPointer().equals(world)||lookup(m,c.target,0xa0,0x98)?.equals(unit)!==true)return {ok:false,reason:'identity_changed_before_call'};
  if(enable===null)enable=new NativeFunction(at(0x1a32a60),'void',['pointer','int','uint8'],'win64');
  const label=unit.add(0x600);
  const before={B91:unit.add(0xb91).readU8(),B90:unit.add(0xb90).readU8(),AC:label.add(0xac).readU8()};
  enable(unit,0,1); // Original mode0 only. It retains per-frame user mode3.
  const after={B91:unit.add(0xb91).readU8(),B90:unit.add(0xb90).readU8(),AC:label.add(0xac).readU8()};
  return {ok:after.B91===1,reason:after.B91===1?'original_mode0_applied':'original_mode0_not_applied',...after,before,after};
 }
 function armContext(){recv('world_mob_name_context',message=>{
  const incoming=message.payload,previous=queue.context();
  queue.setContext(incoming);
  if(!sameScope(previous,queue.context())){worldAtContext=null;playerAtContext=null;}
  if(incoming!==null&&!validContext(incoming))send({kind:'world_mob_name_context_rejected'});
  flush();armContext();
 });}
 function armCommand(){recv('world_mob_name_command',message=>{if(!queue.enqueue(message.payload))send({kind:'world_mob_name_command_rejected'});flush();armCommand();});}
 armContext();armCommand();
 globalThis.__offlineWorldMobNamesTick=()=>{queue.tick(run);flush();};
 send({kind:'world_mob_name_bridge_ready',policy:'npc-scoped-original-mode0',tick_budget:4});
})();

// Runs only from the existing main-thread tick. Position sampling reads memory.
// Owned landing and paired flight use their respective native controllers.
(() => {
 function validRid(value){
  return typeof value==='string'&&/^[1-9][0-9]{0,19}$/.test(value)&&
   (value.length<20||value<='18446744073709551615');
 }
 function validContext(c){
  return c&&typeof c.scene==='string'&&c.scene.length>0&&c.scene.length<=128&&
   validRid(c.actor)&&Number.isInteger(c.map_id)&&c.map_id>0&&c.map_id<2147483648&&
   (c.history_nonce===undefined||(typeof c.history_nonce==='string'&&/^[0-9a-f]{32}$/.test(c.history_nonce)));
 }
 function validDamageJob(job,c){
  return validContext(c)&&job&&['scene','actor','map_id'].every(k=>job[k]===c[k])&&
   Array.isArray(job.hits)&&job.hits.length>0&&job.hits.length<=64&&job.hits.every(h=>
    h&&validRid(h.target)&&
    Number.isInteger(h.amount)&&h.amount>0&&h.amount<=2147483647&&typeof h.critical==='boolean'&&
    (h.source===undefined||(job.when_native_record_missing===true&&validRid(h.source)&&
     ((BigInt(h.source)>>48n)&15n)===2n))&&
    (job.when_native_record_missing!==true||(Number.isInteger(h.current_hp)&&h.current_hp>=0&&h.current_hp<=2147483647)));
 }
 function createDamageFallback(now){
  const committed=new Map(),native=new Map(),ready=new Map();
  const observationLifetime=500;
  // A committed hit can lead its native packet by the server's 2s send window.
  const committedLifetime=2000+observationLifetime;
  let nextExpiry=Infinity;
  const key=h=>`${h.source??''}:${h.target}:${h.amount}:${h.current_hp}:${Number(h.critical)}`;
  function expire(time){
   if(time<=nextExpiry)return;
   nextExpiry=Infinity;
   for(const pending of [committed,native]){
    for(const [id,rows] of pending){
     while(rows.length&&time>rows[0].expires)rows.shift();
     if(rows.length)nextExpiry=Math.min(nextExpiry,rows[0].expires);
     else pending.delete(id);
    }
   }
  }
  function remember(map,id,entry){
   const time=now();
   expire(time);
   // Healing can yield identical damage and remaining HP on different hits.
   entry.expires=time+(map===committed?committedLifetime:observationLifetime);
   nextExpiry=Math.min(nextExpiry,entry.expires);
   const rows=map.get(id);
   if(rows)rows.push(entry);
   else map.set(id,[entry]);
   const hits=committed.get(id),observations=native.get(id);
   if(!hits||!observations)return;
   const hit=hits.shift(),observed=observations.shift();
   if(!hits.length)committed.delete(id);
   if(!observations.length)native.delete(id);
   if(observed.hasRecord)return;
   const {target,amount,critical,source,order}=hit;
   const display=source===undefined?{target,amount,critical}:{target,amount,critical,source};
   const batch=ready.get(order);
   if(batch)batch.push(display);
   else ready.set(order,[display]);
  }
  return {
   expect:(h,order=0)=>remember(committed,key(h),{...h,order}),
   observe:(h,hasRecord)=>remember(native,key(h),{hasRecord}),
   get readyBatches(){return ready.size;},
   take:(before=Infinity)=>{
    expire(now());
    let next=before;
    for(const order of ready.keys())if(order<next)next=order;
    if(next===before)return [];
    const batch=ready.get(next);
    const hits=batch.splice(0,64);
    if(!batch.length)ready.delete(next);
    return hits;
   },
   reset:()=>{committed.clear();native.clear();ready.clear();nextExpiry=Infinity;}
  };
 }
 function makePlayerSample(context,actualActor,physical,factor,layer){
  if(!validContext(context)||context.actor!==actualActor||!Array.isArray(physical)||physical.length!==3||
   physical.some(v=>typeof v!=='number'||!Number.isFinite(v)||Math.abs(v)>2147483647)||
   (factor!==1&&factor!==2)||!Number.isInteger(layer)||layer<0||layer>255)return null;
  return {kind:'npc_player_sample',scene:context.scene,actor:context.actor,map_id:context.map_id,
   position:[Math.trunc(physical[0]),Math.trunc(physical[1]),Math.trunc(physical[2]/factor),layer],
   physical_position:physical.slice(),z_factor:factor};
 }
 function freshRollOrigin(job,c){
  return validContext(c)&&job&&['scene','actor','map_id'].every(k=>job[k]===c[k])&&
   Array.isArray(job.points)&&job.points.length>0&&job.points.length<=64&&
   job.points.every(p=>p&&typeof p.key==='string'&&/^(entry-motion:[0-9]+:[0-9]+:[0-9]+|air-entry-land:[0-9]+)$/.test(p.key));
 }
 function makeFacingSample(vector,physicalVector,mode){
  const valid=v=>Array.isArray(v)&&v.length===2&&v.every(x=>typeof x==='number'&&Number.isFinite(x));
  if(!valid(vector)||!valid(physicalVector)||!Number.isInteger(mode)||mode<0||mode>2)return null;
  const length=Math.hypot(...vector);
  if(length<.5||length>1.5)return null;
  return {known:true,vector:vector.slice(),physical_vector:physicalVector.slice(),direction_mode:mode,
   unit:[vector[0]/length,vector[1]/length],getter:0x1a91640,component_getter:0x182d6f0,
   reason:'original actor virtual+D0 -> view virtual+230 -> physics+E0/E4',
   policy:'original-owned-actor-direction-read-only'};
 }
 if(typeof module!=='undefined'&&module.exports){module.exports={validContext,validDamageJob,createDamageFallback,makePlayerSample,freshRollOrigin,makeFacingSample};return;}
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000);
 const vipObserver=globalThis.__offlineStatusVipObserver;let vipController=null;
 if(vipObserver){
  const address=value=>ptr('0x'+value.toString(16)),pageSize=BigInt(Process.pageSize);
  try{
   vipController=vipObserver.install({pid:Process.id,now:()=>Date.now(),
    read:(p,n)=>new Uint8Array(address(p).readByteArray(n)),
    readable:(p,n)=>{
     const end=p+BigInt(n)-1n;
     for(let page=p-p%pageSize;page<=end;page+=pageSize)
      if(!Memory.queryProtection(address(page)).includes('r'))return false;
     return true;
    },
    attach:(p,callbacks)=>Interceptor.attach(address(p),callbacks),
    getEndpoint:socket=>globalThis.__offlineNativeEndpointProof(socket),emit:payload=>send(payload)
   },BigInt(base.toString()));
  }catch(error){send({kind:'npc_vip_observer_unavailable',reason:String(error).slice(0,128)});}
 }
 const expected='40534883ec50488b0513021904498bd8';
 const sampleGuards=[
  [0x1a8e7d0,'488bc1488b89600500004885c9750948'],
  [0x182d240,'488b810001000048059c000000c3cccc'],
  [0x1ab6100,'488b81e8040000c3cccccccccccccccc'],
  [0x1ab5e10,'8b81bc050000c3'],
  [0x1ab5f40,'488d81bc050000c3']
 ];
 const signature=p=>Array.from(new Uint8Array(p.readByteArray(16))).map(v=>v.toString(16).padStart(2,'0')).join('');
 let queue=[],scene=null,height=null,context=null,lastSampleTime=0,lastSampleReason=null,waterCache=null,lastWaterTime=0,touchdown=null;
 let gatherEndpoint=null;
 let villaHeightRecheck=null,villaHeightRechecked=false;
 let bossVoices=[],damageNumbers=[],damageSequence=0,sourceSequence=0,placementSequence=0;
 const UI_STALL_MS=100;
 let lastUiTick=null,lastUiWork=null,lastSlowTick=null;
 let damageUiTime=0;
 function activeDamageTime(now){
  // Time between active UI frames ages pending hit pairs. A stall uses at most one interval.
  return lastUiTick===null?damageUiTime:damageUiTime+Math.min(UI_STALL_MS,Math.max(0,now-lastUiTick));
 }
 const damageFallback=createDamageFallback(()=>activeDamageTime(Date.now()));
 let damageObserverChecked=false;
 const flightLinkGuards=[
  [0x19d58f0,'48895c2408574883ec20488bfa8bd9e8'], // Actor's original Buff container lookup
  [0x2f8db76,'488b9ea0030000483b9ea80300007449'], // Buff source vector used by BigJump
  [0x2f8db8c,'80bbab00000000752a3bc57526488b4f'],
  [0x19fc303,'ff8184350000e842e90400488b471048'], // Paired-flight passenger state
  [0x1a4b3b5,'4c89a7f0350000e933020000b001ebde'], // Leader's paired passenger RID
  [0x265d780,'48895c240848896c2410488974241857'],
  [0x1a4ac50,'488bc489501055565741544155415641'],
  [0x1a4b49e,'488b8f003600004885c97412488b01ba'], // Follow_Src installs type 2
  [0x1a4b6c0,'488bc4565741564883ec7048c740d8fe'],
  [0x1a4bd42,'488b8b003600004885c90f8425020000'], // Follow_Src removes type 2
  [0x2e3a080,'40555741564157488d6c24c14881ecf8']
 ];
 let flightNative=null,flightLink=null,retiredFlightLink=null,lastFlightLinkError=null,flightSample=null;

 function flightBuff(actor,buff,source=null){
  const container=flightNative.buffs(1,uint64(actor));
  if(container.isNull())return null;
  const begin=container.add(0x3a0).readPointer(),end=container.add(0x3a8).readPointer();
  const bytes=BigInt(end.toString())-BigInt(begin.toString());
  if(bytes<0n||bytes>0xb000n||bytes%0xb0n!==0n||begin.isNull()&&bytes!==0n)
   throw Error('paired flight Buff vector unavailable');
  let found=null;
  for(let offset=0;offset<Number(bytes);offset+=0xb0){
   const row=begin.add(offset);
   if(row.readU32()!==buff||row.add(0xab).readU8()!==0)continue;
   const rid=String(row.add(4).readU64()),serial=row.add(0xc).readU32();
   if(source!==null&&rid!==source||serial===0||rid===actor||((BigInt(rid)>>48n)&15n)!==1n)continue;
   if(found!==null)return null;
   found={source:rid,serial};
  }
  return found;
 }

 function tickPairedFlight(){
  if(!context&&!flightLink)return;
  const world=at(0x6ee5058).readPointer();if(world.isNull())return;
  const player=world.add(0x130).readPointer();if(player.isNull())return;
  if(!player.readPointer().equals(at(0x54aee18))||player.add(0xe91).readU8()!==0||
     (player.add(0xbc4).readU8()&1)===0)return;
  const actor=String(player.add(0x508).readU64());
  if(flightLink&&(!player.equals(flightLink.player)||actor!==flightLink.actor))flightLink=null;
  if(retiredFlightLink&&!player.equals(retiredFlightLink.player))retiredFlightLink=null;
  const paired=actor===context?.actor&&player.add(0x3584).readS32()>0&&player.add(0x3580).readS32()===0;
  if(!paired&&!flightLink)return;
  if(!flightNative){
   if(!flightLinkGuards.every(([va,expectedBytes])=>signature(at(va))===expectedBytes)||
      !at(0x56b83c8).readPointer().equals(at(0x2e3a080)))return;
   flightNative={buffs:new NativeFunction(at(0x19d58f0),'pointer',['int','uint64']),
    actor:new NativeFunction(at(0x265d780),'pointer',['uint64']),
    enter:new NativeFunction(at(0x1a4ac50),'void',['pointer','int','uint64']),
    leave:new NativeFunction(at(0x1a4b6c0),'void',['pointer','int','uint64']),
    move:new NativeFunction(at(0x2e3a080),'void',['pointer','float'])};
  }
  const passengerBuff=paired?flightBuff(actor,18091):null;
  const scope=paired?JSON.stringify([context.scene,context.map_id,context.history_nonce]):null;
  const instance=passengerBuff&&`${actor}:${passengerBuff.source}:${passengerBuff.serial}`;
  const slot=player.add(0x3600);
  let link=slot.readPointer();
  if(flightLink){
   if(!link.equals(flightLink.component)||!link.readPointer().equals(at(0x56b83c8))||
      String(link.add(8).readU64())!==actor||String(link.add(0x10).readU64())!==flightLink.source){
    flightLink=null; // The game has already retired or replaced this component.
   }else if(scope!==flightLink.scope||instance!==flightLink.instance){
    if(scope!==flightLink.scope)retiredFlightLink={player,instance:flightLink.instance};
    flightNative.leave(player,46,uint64(flightLink.source));
    flightLink=null;
    return;
   }
  }
  if(!passengerBuff||instance===retiredFlightLink?.instance)return;
  const source=flightNative.actor(uint64(passengerBuff.source));
  if(source.isNull()||source.add(0x3580).readS32()<=0||String(source.add(0x35f0).readU64())!==actor||
     flightBuff(passengerBuff.source,18090,actor)===null){
   if(flightLink){
    flightNative.leave(player,46,uint64(flightLink.source));
    flightLink=null;
   }
   return;
  }
  const config=at(0x67ef898).readPointer();
  if(config.isNull()||!Number.isFinite(config.add(0x118).readFloat())||!Number.isFinite(config.add(0x11c).readFloat()))return;
  const now=Date.now();
  const install=!flightLink&&link.isNull();
  if(install){
   flightNative.enter(player,46,uint64(passengerBuff.source));
   link=slot.readPointer();
  }
  if(link.isNull()||!link.readPointer().equals(at(0x56b83c8))||
     String(link.add(8).readU64())!==actor||String(link.add(0x10).readU64())!==passengerBuff.source)return;
  if(install){
   flightLink={component:link,player,actor,scope,instance,source:passengerBuff.source,time:now};
  }
  // An engine-owned matching link is observable without driving its update.
  if(flightLink){
   const elapsed=Math.min(.2,Math.max(0,(now-flightLink.time)/1000));
   flightLink.time=now;
   flightNative.move(link,elapsed);
  }
  return {context,player,link,value:{policy:'original-paired-flight-component',...passengerBuff}};
 }
 function sampleReason(reason){
  if(reason!==lastSampleReason){lastSampleReason=reason;send({kind:'npc_player_sample_unavailable',reason,scene:context?.scene});}
 }
 function armContext(){recv('npc_scene_context',message=>{
  const incoming=message.payload;
  if(!validContext(incoming)){
   if(vipController)vipController.invalidate();
   context=null;queue=[];scene=null;gatherEndpoint=null;lastSampleTime=0;lastSampleReason=null;waterCache=null;lastWaterTime=0;touchdown=null;bossVoices=[];damageNumbers=[];damageSequence=0;damageFallback.reset();sourceSequence=0;
   villaHeightRecheck=null;villaHeightRechecked=false;
   lastUiTick=lastUiWork=lastSlowTick=null;
   damageUiTime=0;
   if(incoming!==null)send({kind:'npc_scene_context_rejected'});
  }else{
   if(vipController&&context&&context.actor!==incoming.actor)vipController.invalidate();
   if(!context||['scene','actor','map_id','history_nonce'].some(k=>context[k]!==incoming[k])){
    queue=[];scene=incoming.scene;gatherEndpoint=null;waterCache=null;lastWaterTime=0;touchdown=null;bossVoices=[];damageNumbers=[];damageSequence=0;damageFallback.reset();sourceSequence=0;
    villaHeightRecheck=null;villaHeightRechecked=false;
    lastUiTick=lastUiWork=lastSlowTick=null;
    damageUiTime=0;
   }
   context={scene:incoming.scene,actor:incoming.actor,map_id:incoming.map_id};
   if(incoming.history_nonce!==undefined)context.history_nonce=incoming.history_nonce;
   lastSampleTime=0;lastSampleReason=null;
   send({kind:'npc_scene_context_active',...context});
  }
  armContext();
 });}
 armContext();
 function arm(){recv('npc_height_query',message=>{
  const job=message.payload;
  if(job&&typeof job.request_id==='string'&&Array.isArray(job.points)&&job.points.length>0&&job.points.length<=64&&queue.length<128&&
   (!context||['scene','actor','map_id'].every(k=>job[k]===context[k]))){
   if(scene!==job.scene){queue=[];scene=job.scene;gatherEndpoint=null;}
   const group=job.points.length===4&&typeof job.gather_group==='string'&&/^[0-9a-f]{16}$/.test(job.gather_group)?job.gather_group:null;
   queue.push({...job,gather_group:group,index:0,results:[]});
  }
  arm();
 });}
 arm();
 function armHeightCancel(){recv('npc_height_cancel',message=>{
  const job=message.payload;
  if(validContext(job)&&Array.isArray(job.request_ids)&&job.request_ids.length>0&&job.request_ids.length<=128&&
     job.request_ids.every(id=>typeof id==='string'&&/^[0-9a-f]{32}$/.test(id))){
   const ids=new Set(job.request_ids);
   queue=queue.filter(row=>!ids.has(row.request_id)||!['scene','actor','map_id'].every(k=>row[k]===job[k]));
  }
  armHeightCancel();
 });}
 armHeightCancel();
 function armTouchdown(){recv('npc_air_touchdown',message=>{
  const job=message.payload;
  if(context&&job&&['scene','actor','map_id'].every(k=>job[k]===context[k])&&
     [job.x,job.y,job.physical_z].every(Number.isFinite)&&[1,2].includes(job.z_factor))
   touchdown={...job,expires:Date.now()+400};
  armTouchdown();
 });}
 armTouchdown();
 function armVillaHeightRecheck(){recv('npc_villa_height_recheck',message=>{
  const job=message.payload;
  if(validContext(context)&&job&&job.map_id===260007&&!villaHeightRechecked&&!villaHeightRecheck&&
     ['scene','actor','map_id'].every(k=>job[k]===context[k])&&
     [job.x,job.y,job.physical_z].every(v=>typeof v==='number'&&Number.isFinite(v)&&Math.abs(v)<=2147483647)&&
     job.physical_z>30&&Number.isInteger(job.layer)&&job.layer>=0&&job.layer<=255)
   villaHeightRecheck={...job,expires:Date.now()+3000};
  armVillaHeightRecheck();
 });}
 armVillaHeightRecheck();
 function recheckVillaHeight(){
  const job=villaHeightRecheck;
  const finish=(result,details={})=>{
   villaHeightRecheck=null;villaHeightRechecked=true;
   send({kind:'npc_villa_height_recheck_result',scene:job.scene,actor:job.actor,map_id:job.map_id,result,...details});
  };
  if(Date.now()>job.expires){finish('expired');return;}
  try{
   const sample=samplePlayer(true);
   if(!sample)return;
   const [x,y,z,layer]=sample.position;
   if((x-job.x)**2+(y-job.y)**2>100**2||layer!==job.layer){finish('moved');return;}
   if(Math.abs(sample.physical_position[2]-job.physical_z)<=30){finish('already_grounded');return;}
   if(sample.physical_position[2]!==0||sample.z_factor!==1){finish('moved');return;}
   const provider=at(0x67ef350).readPointer();
   if(provider.isNull()||provider.add(0x225).readU8()!==1||provider.add(0x227).readU8()!==1)return;
   const world=at(0x6ee5058).readPointer(),player=world.add(0x130).readPointer();
   const target=at(0x1ab5720),vt=player.readPointer();
   if(String(player.add(0x508).readU64())!==job.actor||!vt.equals(at(0x54aee18))||
      !vt.add(0x1a0).readPointer().equals(target)||signature(target)!=='8891cd050000c3cccccccccccccccccc')
    throw Error('original villa height recheck identity changed');
   if(player.add(0x514).readS32()!==0||!player.add(0x580).readPointer().isNull()){
    finish('transport_active');return;
   }
   if(player.add(0x5cd).readU8()!==0){finish('already_pending');return;}
   // 原接口只重置测高标志；原1A8E050负责查询并更新坐标。
   new NativeFunction(target,'void',['pointer','uint8'])(player,1);
   finish('rearmed',{target:0x1ab5720});
  }catch(error){finish('rejected',{reason:String(error)});}
 }
 function armBossVoice(){recv('npc_boss_voice',message=>{
  const job=message.payload;
  if(context&&job&&['scene','actor','map_id'].every(k=>job[k]===context[k])&&
     typeof job.npc_actor==='string'&&/^[1-9][0-9]{0,19}$/.test(job.npc_actor)&&
     Number.isInteger(job.template)&&job.template>0&&
     Number.isInteger(job.delay_ms)&&job.delay_ms>=0&&job.delay_ms<=15000&&
     ((Number.isInteger(job.chat)&&job.chat>0&&job.chat<2147483648&&job.event===null)||
      (job.chat===null&&typeof job.event==='string'&&/^voice_[a-z0-9_-]{1,90}$/i.test(job.event)))&&bossVoices.length<8)
   bossVoices.push({...job,due:Date.now()+job.delay_ms});
  armBossVoice();
 });}
 armBossVoice();
 function observeDamageRecords(){
  const event=at(0x2cc5230),record=at(0x2cc536f);
  if(signature(event)!=='48895424105356574154415541574883'||signature(record)!=='44896858895860896864448970684180')
   throw Error('original event37 record guards changed');
  const received=new Map();
  const write=Interceptor.attach(record,function(){
   const frame=received.get(this.threadId);
   if(frame)frame.hasRecord=true;
  });
  try{
   Interceptor.attach(event,{
    onEnter(args){
     if(!context||received.has(this.threadId))return;
     const data=args[0],actors=args[1];
     if(data.readU8()<2||data.add(1).readU8()!==1||data.add(2).readU8()!==0)return;
     const first=actors.readPointer(),end=actors.add(8).readPointer(),span=end.sub(first);
     const index=data.readU8();
     if(first.isNull()||end.compare(first)<=0||span.compare(ptr(528))>0||span.toUInt32()<8*(index+1))return;
     const source=String(first.readU64()),npcSource=source!==context.actor;
     const targetActor=first.add(index*8);
     // NPC-vs-NPC observations still need an exact committed hit from this scene.
     if(npcSource&&((first.add(6).readU8()&15)!==2||(targetActor.add(6).readU8()&15)!==2))return;
     const amount=data.add(3).readS32(),current_hp=data.add(16).readS32(),critical=data.add(15).readU8();
     if(amount<=0||current_hp<0||critical>1)return;
     const hit={target:String(targetActor.readU64()),amount,current_hp,critical:critical===1};
     if(npcSource)hit.source=source;
     this.damageFrame={context,hit,hasRecord:false};
     received.set(this.threadId,this.damageFrame);
    },
    onLeave(){
     const frame=this.damageFrame;
     if(!frame)return;
     received.delete(this.threadId);
     if(context===frame.context)damageFallback.observe(frame.hit,frame.hasRecord);
    }
   });
  }catch(error){write.detach();throw error;}
 }
 function prepareDamageObserver(){
  if(damageObserverChecked||typeof Interceptor==='undefined')return;
  damageObserverChecked=true;
  try{observeDamageRecords();send({kind:'npc_damage_number_fallback_ready'});}
  catch(error){send({kind:'npc_damage_number_fallback_unavailable',reason:String(error)});}
 }
 function armDamageNumbers(){recv('npc_damage_numbers',message=>{
  const job=message.payload;
  if(validDamageJob(job,context)){
   const order=++damageSequence;
   if(job.when_native_record_missing===true)job.hits.forEach(hit=>damageFallback.expect(hit,order));
   else damageNumbers.push({...job,order});
  }
  armDamageNumbers();
 });}
 armDamageNumbers();
 function showDamageNumbers(job){
  const rendered=[];
  let failure=null;
  try{
   // The scene queue is revoked on travel, and the target RID belongs to
   // that scene. The public-map actor cache can hold the unset sentinel.
   const world=at(0x6ee5058).readPointer();
   if(world.isNull())throw Error('native world not active');
   const player=world.add(0x130).readPointer();
   if(player.isNull()||!player.readPointer().equals(at(0x54aee18))||player.add(0xe91).readU8()!==0||
      String(player.add(0x508).readU64())!==job.actor)throw Error('native player changed');
   const root=at(0x67f0dd8).readPointer(),entry=at(0x19e5d80),lookup=at(0x265d780);
   if(root.isNull()||signature(entry)!=='488bc4448948204c8940184889501055'||
      signature(lookup)!=='48895c240848896c2410488974241857')throw Error('original number renderer unavailable');
   const manager=root.add(0x40).readPointer();
   if(manager.isNull()||manager.add(0x10).readPointer().isNull()||manager.add(0x18).readU32()===0)
    throw Error('number renderer not ready');
   const findActor=new NativeFunction(lookup,'pointer',['uint64']);
   const show=new NativeFunction(entry,'void',['pointer','uint64','uint64','int','int','pointer','pointer']);
   // Original outgoing-hit caller 2A00E95 uses styles 1/2 and a 16-byte empty inline string.
   const text=Memory.alloc(16);text.writeByteArray(new Uint8Array(16));text.add(15).writeU8(15);
   const source=uint64(job.actor);
   for(const hit of job.hits){
    const target=uint64(hit.target);
    if(findActor(target).isNull())continue;
    show(manager,hit.source===undefined?source:uint64(hit.source),target,hit.critical?2:1,hit.amount,text,ptr(0));
    rendered.push(hit);
   }
  }catch(error){failure=String(error);}
  const time_ms=Date.now();
  if(rendered.length<job.hits.length)send({kind:'npc_damage_numbers_unavailable',scene:job.scene,map_id:job.map_id,
    time_ms,requested:job.hits.length,rendered:rendered.length,reason:failure??'native damage target missing'});
  if(rendered.length)send({kind:'npc_damage_numbers_dispatched',scene:job.scene,map_id:job.map_id,time_ms,hits:rendered,
    ...(job.when_native_record_missing===true?{native_record_fallback:true}:{})});
 }
 function playBossVoices(){
  const now=Date.now();
  bossVoices=bossVoices.filter(job=>{
   if(now<job.due&&job.nativeActor)return true;
   if(now>job.due+500)return false;
   let status='unavailable';
   try{
    const cache=at(0x67efa30).readPointer(),world=at(0x6ee5058).readPointer();
    if(cache.isNull()||world.isNull()||((cache.add(0x898).readU32()^0xa59cf5b6)>>>0)!==job.map_id)
     throw Error('native map not active');
    const player=world.add(0x130).readPointer();
    if(player.isNull()||!player.readPointer().equals(at(0x54aee18))||player.add(0xe91).readU8()!==0||
       String(player.add(0x508).readU64())!==job.actor)throw Error('native player changed');
    const lookup=at(0x265d780);
    if(signature(lookup)!=='48895c240848896c2410488974241857')throw Error('original actor lookup signature');
    const actor=new NativeFunction(lookup,'pointer',['uint64'])(uint64(job.npc_actor));
    if(actor.isNull()||actor.add(0xe91).readU8()!==0||actor.add(0x3798).readU32()!==job.template)
     throw Error('native boss changed');
    if(job.nativeActor&&!actor.equals(job.nativeActor))throw Error('native boss instance changed');
    if(now<job.due){job.nativeActor=actor;return true;}
    if(job.chat!==null){
     const talk=at(0x1a2e8a0);
     if(world.add(0x748).readPointer().isNull()||signature(talk)!=='488bc45556574154415541564157488d')
      throw Error('original boss talk unavailable');
     new NativeFunction(talk,'void',['pointer','int'])(actor,job.chat);
     status='original_chat_dispatched';
    }else{
     const sound=at(0x288ae90);
     if(signature(sound)!=='40534883ec20488b15bba16504488bd9')throw Error('original audio entry signature');
     const handle=new NativeFunction(sound,'int',['pointer'])(Memory.allocUtf8String(job.event));
     status=handle>=0?'original_audio_handle':'original_audio_unavailable';
    }
   }catch(error){status=String(error);}
   send({kind:'npc_boss_voice_result',scene:job.scene,actor:job.actor,map_id:job.map_id,
         npc_actor:job.npc_actor,chat:job.chat,event:job.event,status});
   return false;
  });
 }
 function onFootTouchdownReady(player,control,air){
  const entry=at(0x2f5d2b0);
  return air.flags===0x40004&&!air.forced&&!air.extra&&player.add(0x550).readPointer().isNull()&&
     player.add(0x580).readPointer().isNull()&&control.add(0x10).readPointer().equals(player)&&
     player.add(0x1635).readU8()===0&&control.readPointer().add(0x38).readPointer().equals(entry)&&
     signature(entry)==='40534883ec30488b4110488bd980b835';
 }
 function landOnFoot(job,result,player,control,air){
  const [x,y,z]=result.physical_position,delta=z-job.physical_z,entry=at(0x2f5d2b0);
  if(result.z_factor!==job.z_factor||Math.hypot(x-job.x,y-job.y)>25||delta< -20||delta>60||
     !onFootTouchdownReady(player,control,air))return air;
  // The same virtual is used by the original local BC_MOVE_SYNC ground branch.
  new NativeFunction(entry,'void',['pointer'])(control);
  const flags=control.add(0x18).readU32(),forced=player.add(0x163e).readU8(),extra=player.add(0x3674).readS32();
  const value=Boolean((flags&0x40000)||forced||extra);
  send({kind:'npc_air_touchdown_result',scene:job.scene,actor:job.actor,map_id:job.map_id,flags,value});
  const resultAir={...air,flags,forced,extra,value};
  return {...resultAir,touchdown_ready:onFootTouchdownReady(player,control,resultAir)};
 }
 function samplePlayer(force=false,landing=null){
  if(!context)return;
  const now=Date.now();if(!force&&now>=lastSampleTime&&now-lastSampleTime<200)return;lastSampleTime=now;
  try{
   for(const [va,expectedBytes] of sampleGuards)if(!signature(at(va)).startsWith(expectedBytes))throw Error('position getter signature '+va.toString(16));
   const world=at(0x6ee5058).readPointer();if(world.isNull())throw Error('world unavailable');
   const player=world.add(0x130).readPointer();if(player.isNull())throw Error('local player unavailable');
   if(!player.readPointer().equals(at(0x54aee18))||player.add(0xe91).readU8()!==0)throw Error('local player type/availability');
   const secondary=player.add(0x20),vt=secondary.readPointer();
   if(vt.isNull()||!vt.add(0xe8).readPointer().equals(at(0x1a8e7d0))||
    !vt.add(0xb0).readPointer().equals(at(0x1ab6100))||
    !vt.add(0xf0).readPointer().equals(at(0x1ab5e10))||
    !vt.add(0xf8).readPointer().equals(at(0x1ab5f40)))throw Error('local player position/RID/layer vtable');
   //1AB6100(this=player+20) returns[this+4E8], hence player+508.
   const actor=String(player.add(0x508).readU64());
   if(actor!==context.actor)throw Error('local player identity changed');
   //1A8E7D0(this=player+20) selects alternate+560, otherwise+558.
   let view=player.add(0x580).readPointer();if(view.isNull())view=player.add(0x578).readPointer();
   if(view.isNull())throw Error('physics view unavailable');
   const viewVt=view.readPointer();
   if(viewVt.isNull()||!viewVt.add(0x1e8).readPointer().equals(at(0x182d240)))throw Error('physics view position vtable');
   //182D240 only returns[view+100]+9C. Read its result directly.
   const physics=view.add(0x100).readPointer();if(physics.isNull())throw Error('physics object unavailable');
   // Native F0/F8 expose actor+5DC; movement 2F59253 copies its low byte.
   const layer=player.add(0x5dc).readU8();
   const p=physics.add(0x9c),physical=[p.readFloat(),p.add(4).readFloat(),p.add(8).readFloat()];
   const provider=at(0x67ef350).readPointer();if(provider.isNull())throw Error('terrain provider unavailable');
   const flag=provider.add(0x225).readU8();if(flag!==0&&flag!==1)throw Error('terrain height scale flag');
   if(!at(0x6ee5058).readPointer().equals(world)||!world.add(0x130).readPointer().equals(player)||
    String(player.add(0x508).readU64())!==actor||player.add(0x5dc).readU8()!==layer)throw Error('local player/layer changed during sample');
   const result=makePlayerSample(context,actor,physical,flag===0?2:1,layer);
   if(!result)throw Error('physics coordinate bounds');
   // Original1A1C928 writes transport mode1 and1A8E7D0 selects alternate
   // physics+580. Read only for live regression evidence;never a ride grant.
   try{
    if(signature(at(0x1a1c928))==='1915000000c78614050000010000004c'){
     const mode=player.add(0x514).readS32();
     if(mode>=0&&mode<=5)result.native_transport={known:true,mode,
      alternate_physics:!player.add(0x580).readPointer().isNull(),
      pending:player.add(0x151a).readU8(),policy:'original-owned-transport-fields-read-only'};
    }
   }catch(_){}
   // Original IsAir1A2D8D0: controller flags bit18 OR actor163E/3674.
   // Observe only the proved standard on-foot getter. Linked actors and
   // other controller classes remain unknown; this is never a cast grant.
   try{
    let air={known:false,value:null,reason:'unverified on-foot Air getter'};
    if(signature(at(0x1a34500))==='40534883ec208b8124050000488bd985'&&
       signature(at(0x6e6630))==='8b4118c3cccccccccccccccccccccccc'&&
       vt.add(0x250).readPointer().equals(at(0x1a34500))&&
       [0,3].includes(player.add(0x544).readS32())&&player.add(0x514).readS32()===0){
     const control=player.add(0xda0).readPointer();
     if(!control.isNull()&&control.readPointer().equals(at(0x56c8e80))&&
        control.readPointer().add(0x360).readPointer().equals(at(0x6e6630))){
      const flags=control.add(0x18).readU32(),forced=player.add(0x163e).readU8(),extra=player.add(0x3674).readS32();
      const ownAir=Boolean((flags&0x40000)||forced||extra),linked=!player.add(0x550).readPointer().isNull();
      air={known:ownAir||!linked,value:ownAir?true:linked?null:false,flags,forced,extra,
       reason:linked&&!ownAir?'linked Air predicate not inspected':'original on-foot Air fields'};
      // The native BC_MOVE air handler writes these four fields through 2F58A30.
      // The original slide sender reads the same controller mode at 2F5928B.
      if(ownAir&&signature(at(0x2f58a30))==='f30f10442428f30f1181a0010000f30f'&&
         signature(at(0x2f5928b))==='8b4b1881f9000010000f8fac0000000f'&&
         control.readPointer().add(0x210).readPointer().equals(at(0x2f58a30))){
       const mode=control.add(0x18).readU32();
       if(mode===0x40002||mode===0x40003){
        const parameters=[0x198,0x19c,0x1a0,0x264].map(offset=>control.add(offset).readFloat());
        if(parameters.every(Number.isFinite))air.motion=[mode,...parameters];
       }
      }
      air.touchdown_ready=onFootTouchdownReady(player,control,air);
      if(landing)air=landOnFoot(landing,result,player,control,air);
     }
    }
    result.native_air={...air,policy:'original-owned-air-fields-read-only'};
   }catch(_){result.native_air={known:false,value:null,reason:'Air getter unavailable',policy:'original-owned-air-fields-read-only'};}
   // Original IsIdle compares the action component's virtual+10 result to 3.
   // The original movement-state selector installs constant-return getters.
   try{
    if(signature(at(0x1b25d83))==='488b88480e00004885c97411488b01ff'){
     const action=player.add(0xe48).readPointer();
     if(action.isNull()){
      result.native_paired_flight_idle={policy:'original-action-mode-read-only',mode:null};
     }else if(action.add(8).readPointer().equals(player)){
      const table=action.readPointer(),getter=table.add(0x10).readPointer();
      const constant=/^b8([0-9a-f]{2})000000c3/.exec(signature(getter));
      const mode=constant===null?null:parseInt(constant[1],16);
      if(mode!==null&&mode<=32&&
         (mode!==3||(table.equals(at(0x54aeca8))&&getter.equals(at(0x102d460))))&&
         player.add(0xe48).readPointer().equals(action)){
       result.native_paired_flight_idle={policy:'original-action-mode-read-only',mode};
      }
     }
    }
   }catch(_){/* An unavailable optional action component leaves the predicate unknown. */}
   // Follow_Src replaces the movement-link slot at actor+3600.
   try{
    if(signature(at(0x1a4b49e))==='488b8f003600004885c97412488b01ba'){
     const link=player.add(0x3600).readPointer();
     result.native_move_link_free=link.isNull();
     if(flightSample?.context===context&&flightSample.player.equals(player)&&flightSample.link.equals(link))
      result.native_paired_flight_link=flightSample.value;
    }
   }catch(_){/* An unavailable slot is not reported as free. */}
   // The original actor direction getter reads physics+E0/E4. D8/DC is
   // retained separately as the immediate/interpolated physical vector; it
   // is never silently substituted for the actor getter's logical heading.
   // Optional read-only provenance failures must not invalidate position.
   try{
    result.native_facing={known:false,reason:'unverified original actor direction getter',policy:'original-owned-actor-direction-read-only'};
    if(signature(at(0x1a91640))==='40534883ec20488bc1488bda488b8960'&&
       signature(at(0x182d6f0))==='488b81000100004805e0000000c3cccc'&&
       signature(at(0x182d5a0))==='488b8900010000e9440a0500cccccccc'&&
       signature(at(0x187dff0))==='48895c24084889742410574883ec20f3'&&
       vt.add(0xd0).readPointer().equals(at(0x1a91640))&&
       viewVt.add(0x230).readPointer().equals(at(0x182d6f0))&&
       viewVt.add(0x228).readPointer().equals(at(0x182d5a0))&&
       [0,1].includes(player.add(0x514).readS32())&&[0,3].includes(player.add(0x544).readS32())&&
       player.add(0x550).readPointer().isNull()){
     const vector=[physics.add(0xe0).readFloat(),physics.add(0xe4).readFloat()];
     const current=[physics.add(0xd8).readFloat(),physics.add(0xdc).readFloat()];
     const value=makeFacingSample(vector,current,physics.add(0x104).readS32());
     if(value&&view.add(0x100).readPointer().equals(physics)&&world.add(0x130).readPointer().equals(player)&&
        String(player.add(0x508).readU64())===actor)result.native_facing=value;
    }
   }catch(_){result.native_facing={known:false,reason:'direction getter unavailable',policy:'original-owned-actor-direction-read-only'};}
   const waterReader=globalThis.__offlineStatusWaterReader,battleReader=globalThis.__offlineStatusBattleReader;
   const disguiseReader=globalThis.__offlineStatusDisguiseReader,followReader=globalThis.__offlineYouyuFollowModeReader;
   if(waterReader||battleReader||disguiseReader||followReader||vipObserver){
    const address=value=>ptr('0x'+value.toString(16)),pages=new Set(),pageSize=BigInt(Process.pageSize);
    const io={now:()=>Date.now(),read:(p,n)=>new Uint8Array(address(p).readByteArray(n)),
     readable:(p,n)=>{if(!Number.isInteger(n)||n<=0||n>16384)return false;
      const end=p+BigInt(n)-1n;
      for(let page=p-p%pageSize;page<=end;page+=pageSize){
       const key=page.toString();if(pages.has(key))continue;
       if(!Memory.queryProtection(address(page)).includes('r'))return false;
       pages.add(key);
      }return true;}};
    if(waterReader){
    if(!waterCache||waterCache.root!==player.toString()||now-lastWaterTime>=500||now<lastWaterTime){
     waterCache={root:player.toString(),value:waterReader.sample(io,BigInt(base.toString()),BigInt(player.toString()),actor)};lastWaterTime=now;
    }
    result.native_status={water:{...waterCache.value,age_ms:Math.max(0,Date.now()-lastWaterTime)}};
    }
    if(battleReader)result.native_status={...result.native_status,
     battle:battleReader.sample(io,BigInt(base.toString()),BigInt(player.toString()),actor)};
    if(disguiseReader)result.native_status={...result.native_status,
     disguise:disguiseReader.sample(io,BigInt(base.toString()),BigInt(player.toString()),actor)};
    if(vipObserver)result.native_status={...result.native_status,
     vip:vipObserver.sample(io,BigInt(base.toString()),BigInt(player.toString()),actor)};
    if(followReader)result.native_follow_mode=followReader.sample(io,BigInt(base.toString()));
   }
   if(context.history_nonce!==undefined){
    if(sourceSequence>=Number.MAX_SAFE_INTEGER)throw Error('position source sequence exhausted');
    result.history_nonce=context.history_nonce;result.source_sequence=++sourceSequence;
   }
   if(placementSequence>=Number.MAX_SAFE_INTEGER)throw Error('placement position sequence exhausted');
   result.placement_sequence=++placementSequence;
   // 启动时客户端代码可能还未解包，首个有效角色样本才启用跳字观察。
   prepareDamageObserver();
   lastSampleReason=null;send(result);return result;
  }catch(e){sampleReason(String(e));}
 }
 globalThis.__offlineNpcTerrainPlacementContext=()=>context&&lastSampleTime>0&&lastSampleReason===null&&
  Date.now()-lastSampleTime<=400?{...context}:null;
 globalThis.__offlineNpcTerrainPlacementSample=()=>samplePlayer(true)??null;
 function runTerrainTick(){
  flightSample=null;
  try{
   flightSample=tickPairedFlight()??null;
   lastFlightLinkError=null;
  }catch(e){
   const error=String(e);
   if(error!==lastFlightLinkError){
    lastFlightLinkError=error;
    send({kind:'npc_paired_flight_link_error',scene:context?.scene,error});
   }
  }
  const landing=touchdown;touchdown=null;
  if(landing&&Date.now()<=landing.expires)samplePlayer(true,landing);
  else samplePlayer();
  if(villaHeightRecheck)recheckVillaHeight();
  if(bossVoices.length)playBossVoices();
  const direct=damageNumbers[0];
  const missing=damageFallback.take(direct?.order);
  if(missing.length)showDamageNumbers({...context,hits:missing,when_native_record_missing:true});
  else if(direct)showDamageNumbers(damageNumbers.shift());
  if(typeof globalThis.__offlineWorldMobNamesTick==='function')globalThis.__offlineWorldMobNamesTick();
  if(!queue.length)return;
  if(height===null){
   const signature=Array.from(new Uint8Array(at(0x265f130).readByteArray(16))).map(v=>v.toString(16).padStart(2,'0')).join('');
   if(signature!==expected)return;
   height=new NativeFunction(at(0x265f130),'uint8',['pointer','pointer','pointer','int','pointer']);
  }
  const scratch=Memory.alloc(12);
  let checks=0;
  for(let processed=0;processed<8&&queue.length;processed++){
   const job=queue[0],p=job.points[job.index],r={key:p.key,x:p.x,y:p.y,ok:false};
   // 四点聚怪路径只共用同一施法的终点，其余点按各目标单独取样。
   const endpoint=job.gather_group&&job.index===3?
    JSON.stringify([job.scene,job.actor,job.map_id,job.gather_group,p.x,p.y,p.layer??0,job.seed_z]):null;
   const previous=endpoint!==null&&gatherEndpoint?.key===endpoint?gatherEndpoint:null;
   if(checks===4&&!previous)break;
   let reused=false;
   try{
    const provider=at(0x67ef350).readPointer();
    if(provider.isNull())throw Error('terrain provider not ready');
    const flag=provider.add(0x225).readU8(),factor=flag===0?2:1;
    if(previous&&previous.provider.equals(provider)&&previous.ground.z_factor===factor){
     Object.assign(r,previous.ground);reused=true;
    }else{
     if(checks===4)break;
     scratch.writeFloat(p.x);scratch.add(4).writeFloat(p.y);scratch.add(8).writeFloat(job.seed_z*factor);
     const ok=height(scratch,scratch.add(4),scratch.add(8),p.layer??0,ptr(0));
     const z=scratch.add(8).readFloat(),x=scratch.readFloat(),y=scratch.add(4).readFloat();
     if(ok&&Number.isFinite(z)&&Math.abs(x-p.x)<=1&&Math.abs(y-p.y)<=1){
      const wireZ=Math.trunc(z/factor);
      if(wireZ>=-2147483648&&wireZ<=2147483647){
       const ground={ok:true,physical_z:z,wire_z:wireZ,z_factor:factor};
       Object.assign(r,ground);
       if(endpoint!==null)gatherEndpoint={key:endpoint,provider,ground};
      }
     }
     if(!r.ok)r.reason='height lookup failed or adjusted XY';
    }
   }catch(e){
    if(checks===4)break;
    r.reason=String(e);
   }
   if(!reused)checks++;
   job.results.push(r);job.index++;
   if(job.index===job.points.length){
    // Refresh the already guarded local sample before this owned path answer.
    if(freshRollOrigin(job,context))samplePlayer(true);
    send({kind:'npc_height_result',request_id:job.request_id,scene:job.scene,actor:job.actor,map_id:job.map_id,points:job.results});
    queue.shift();
   }
  }
 }
 globalThis.__offlineNpcTerrainTick=()=>{
  const scope=context;
  if(!scope)return runTerrainTick();
  const started=Date.now(),height_jobs=queue.length,damage_batches=damageNumbers.length+damageFallback.readyBatches;
  const interval_ms=lastUiTick===null?null:started-lastUiTick,previous_terrain_ms=lastUiWork;
  damageUiTime=activeDamageTime(started);lastUiTick=started;lastUiWork=null;
  runTerrainTick();
  if(context!==scope)return;
  const finished=Date.now(),terrain_ms=finished-started;
  lastUiWork=terrain_ms;
  if((interval_ms>=UI_STALL_MS||terrain_ms>=32)&&(lastSlowTick===null||finished-lastSlowTick>=250)){
   lastSlowTick=finished;
   send({kind:'npc_ui_tick_slow',scene:scope.scene,map_id:scope.map_id,time_ms:started,
    interval_ms,terrain_ms,previous_terrain_ms,height_jobs,damage_batches});
  }
 };
 send({kind:'npc_terrain_bridge_ready',player_sampling:true,sample_interval_ms:200});
})();

// Async identity context. Receivers only enqueue; native queries only run from
// the owner's existing UI tick via __offlineIdentityContextTick. No attach/hook.
(() => {
 const scopeKeys=['scene','actor','map_id'];
 function validContext(c){try{return c&&typeof c.scene==='string'&&c.scene.length>0&&c.scene.length<=128&&typeof c.actor==='string'&&/^[1-9][0-9]{0,19}$/.test(c.actor)&&BigInt(c.actor)<2n**64n&&((BigInt(c.actor)>>48n)&15n)===1n&&Number.isInteger(c.map_id)&&c.map_id>0&&c.map_id<2147483648;}catch(_){return false;}}
 const same=(a,b)=>a&&b&&scopeKeys.every(k=>a[k]===b[k]);
 function validCommand(c){if(!validContext(c)||typeof c.token!=='string'||!/^[a-f0-9]{32}$/.test(c.token))return false;const keys=Object.keys(c).sort().join(',');if(keys==='actor,map_id,scene,token')return true;if(keys==='achievement_areas,actor,map_id,scene,token')return Array.isArray(c.achievement_areas)&&c.achievement_areas.length>0&&c.achievement_areas.length<=64&&new Set(c.achievement_areas).size===c.achievement_areas.length&&c.achievement_areas.every(a=>Number.isInteger(a)&&a>0&&a<2147483648);if(keys!=='actor,atlas_id,condition_pairs,map_id,scene,token'||!Number.isInteger(c.atlas_id)||c.atlas_id<1||c.atlas_id>2147483647||!Array.isArray(c.condition_pairs)||c.condition_pairs.length>4)return false;return c.condition_pairs.every(p=>Array.isArray(p)&&p.length===2&&Number.isInteger(p[0])&&p[0]>0&&p[0]<2147483648&&Number.isInteger(p[1])&&p[1]>=-2147483648&&p[1]<2147483648);}
 function createQueue({clock=Date.now,timeoutMs=1500,maxAttempts=8}={}){
  let context=null,pending=[],results=[],seen=new Map();
  function finish(c,value){const r={...value,kind:'identity_context_result',token:c.token,scene:c.scene,actor:c.actor,map_id:c.map_id};if(c.atlas_id!==undefined){r.atlas_id=c.atlas_id;r.condition_pairs=c.condition_pairs.map(p=>p.slice());}if(c.achievement_areas!==undefined)r.achievement_areas=c.achievement_areas.slice();results.push(r);seen.set(c.token,r);while(seen.size>64)seen.delete(seen.keys().next().value);}
  return {context:()=>context,size:()=>pending.length,
   setContext(c){if(!validContext(c)){this.revoke('context_revoked');return;}if(!same(c,context)){for(const j of pending)finish(j.command,{ok:false,reason:'context_revoked'});pending=[];seen.clear();}context={scene:c.scene,actor:c.actor,map_id:c.map_id};},
   enqueue(c){if(!validCommand(c))return false;if(!same(context,c)){finish(c,{ok:false,reason:'outside_owner_scope'});return true;}if(seen.has(c.token)){results.push({...seen.get(c.token),duplicate:true});return true;}if(pending.some(j=>j.command.token===c.token))return true;if(pending.length>=16){finish(c,{ok:false,reason:'queue_full'});return true;}const now=clock();pending.push({command:{...c},created:now,deadline:now+timeoutMs,next:now,attempts:0});return true;},
   revoke(reason='native_owner_changed'){context=null;for(const j of pending)finish(j.command,{ok:false,reason});pending=[];seen.clear();},
   tick(execute){const now=clock(),limit=pending.length;let budget=2;for(let n=0;n<limit&&pending.length&&budget>0;n++){const j=pending.shift(),c=j.command;if(!same(context,c)){finish(c,{ok:false,reason:'context_revoked'});continue;}if(now<j.created||now>=j.deadline||j.attempts>=maxAttempts){finish(c,{ok:false,reason:'identity_context_timeout'});continue;}if(now<j.next){pending.push(j);continue;}budget--;j.attempts++;let out;try{out=execute(c);}catch(e){out={ok:false,reason:String(e).slice(0,180)};}if(!out||typeof out.ok!=='boolean')out={ok:false,reason:'invalid_executor_result'};if(!out.ok&&out.retry===true&&same(context,c)){j.next=now+100;pending.push(j);}else finish(c,out);}},
   drain(){const out=results;results=[];return out;}
  };
 }
 if(typeof module!=='undefined'&&module.exports){module.exports={validContext,validCommand,createQueue};return;}
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000),queue=createQueue();
 const guards=[
  [0x1a8e7d0,'488bc1488b89600500004885c9750948'],[0x182d240,'488b810001000048059c000000c3cccc'],[0x1ab6100,'488b81e8040000c3cccccccccccccccc'],
  [0x1da1d00,'48895c240848896c2410488974241857'],[0x1da23f0,'48895c24084889742410574883ec5048'],[0x1da1800,'40534883ec40488b4424708bda0f2974'],[0x1fa8a40,'48895c24084889742418895424105748'],[0x25470b0,'48895c24084889742418574883ec5048'],[0x2548c30,'488bc44883ec5848895808bb0c000000']
 ];
 const signature=p=>Array.from(new Uint8Array(p.readByteArray(16)),x=>x.toString(16).padStart(2,'0')).join('');
 const areaGuards=[
  [0x19d58f0,'48895c2408574883ec20488bfa8bd9e8'],
  [0x1f76b90,'4883ec38448b514033d24c8b59384963'],
  [0x1f78e00,'48895c24084889742410574883ec2048']
 ];
 let pin=null,isLoaded=null,queryRegion=null;
 let actorCache=null,containsArea=null;
 function flush(){for(const r of queue.drain())send(r);}
 function actual(c){
  if(at(0x67ef9e4).readU32()!==c.map_id)throw Error('native_map_changed');
  const world=at(0x6ee5058).readPointer();if(world.isNull())throw Error('native_world_unavailable');
  const player=world.add(0x130).readPointer();if(player.isNull())throw Error('native_player_unavailable');
  if(!player.readPointer().equals(at(0x54aee18))||player.add(0xe91).readU8()!==0)throw Error('native_player_type_or_availability');
  const vt=player.add(0x20).readPointer();if(vt.isNull()||!vt.add(0xe8).readPointer().equals(at(0x1a8e7d0))||!vt.add(0xb0).readPointer().equals(at(0x1ab6100)))throw Error('native_player_ABI');
  if(player.add(0x508).readU64().toString()!==c.actor)throw Error('native_actor_changed');
  if(pin&&(!pin.world.equals(world)||!pin.player.equals(player)))throw Error('native_scene_objects_changed');
  return {world,player};
 }
 function position(player){
  let view=player.add(0x580).readPointer();if(view.isNull())view=player.add(0x578).readPointer();
  if(view.isNull()||!view.readPointer().add(0x1e8).readPointer().equals(at(0x182d240)))throw Error('native_position_ABI');
  const physics=view.add(0x100).readPointer();if(physics.isNull())throw Error('native_physics_unavailable');
  const p=physics.add(0x9c),physical=[p.readFloat(),p.add(4).readFloat(),p.add(8).readFloat()];
  if(physical.some(v=>!Number.isFinite(v)||Math.abs(v)>2147483647))throw Error('native_position_bounds');
  const provider=at(0x67ef350).readPointer();if(provider.isNull())throw Error('native_terrain_unavailable');
  const flag=provider.add(0x225).readU8();if(flag!==0&&flag!==1)throw Error('native_z_factor');
  const factor=flag===0?2:1;return {position:[Math.trunc(physical[0]),Math.trunc(physical[1]),Math.trunc(physical[2]/factor),0],physical_position:physical,z_factor:factor};
 }
 function clockSnapshot(world){
  const network=at(0x67efa28).readPointer(),clock=at(0x67f06a8).readPointer();if(network.isNull()||clock.isNull())throw Error('native_clock_owner_unavailable');
  const table=world.add(0x838).readPointer();if(table.isNull())throw Error('native_clock_table_unavailable');const row=table.add(0x20).readPointer();if(row.isNull())throw Error('native_clock_row_unavailable');
  const period=row.add(4).readS32(),begin=row.add(8).readPointer(),end=row.add(0x10).readPointer(),capacity=row.add(0x18).readPointer(),bytes=Number(end.sub(begin).toString());
  if(!Number.isInteger(bytes)||bytes<=0||bytes%4||bytes>1024||capacity.compare(end)<0||Number(capacity.sub(begin).toString())>4096)throw Error('native_clock_vector_bounds');
  const weights=[];for(let i=0;i<bytes/4;i++)weights.push(begin.add(i*4).readS32());
  const duration=clock.add(0x94).readFloat(),offset=Number(network.add(0xf8).readS64().toString());
  if(period<=0||period>1440||!Number.isFinite(duration)||duration<=0||!Number.isSafeInteger(offset)||Math.abs(offset)>2147483648||weights.some(w=>w<0)||weights.reduce((a,b)=>a+b,0)!==100)throw Error('native_clock_resource_bounds');
  if(!at(0x67efa28).readPointer().equals(network)||!at(0x67f06a8).readPointer().equals(clock)||!world.add(0x838).readPointer().equals(table)||!table.add(0x20).readPointer().equals(row)||clock.add(0x94).readFloat()!==duration||Number(network.add(0xf8).readS64().toString())!==offset)throw Error('native_clock_owner_changed');
  const hex=(p,n)=>Array.from(new Uint8Array(p.readByteArray(n)),x=>x.toString(16).padStart(2,'0')).join('');return {schema:'original-atlas-world-clock-rpm-v1',read_only:true,period_minutes:period,segment_weights:weights,duration_seconds:duration,server_offset_seconds:offset,source_table:0x838,clock:String(clock),network:String(network),resource_header:hex(row,0x20),duration_raw:hex(clock.add(0x94),4),offset_raw:hex(network.add(0xf8),8)};
 }
 function conditionDefinitions(world,pairs){
  if(pairs===undefined)return [];
  const table=world.add(0x7b8).readPointer();if(table.isNull())throw Error('native_condition_table_unavailable');const sentinel=table.add(0xb8),root=sentinel.add(0x10).readPointer(),out=[],nodes=new Map(),rowChecks=[];
  for(const requested of new Set(pairs.map(p=>p[0]))){let node=root,found=false,lower=-2147483649,upper=2147483648,seen=new Set();
   while(!node.isNull()){
    if(node.equals(sentinel)||seen.has(String(node))||seen.size>=128)throw Error('native_condition_tree_bounds');seen.add(String(node));
    const key=node.add(0x20).readS32();if(!(lower<key&&key<upper))throw Error('native_condition_tree_order');
    const header=Array.from(new Uint8Array(node.readByteArray(0x30)),x=>x.toString(16).padStart(2,'0')).join('');if(nodes.has(String(node))&&nodes.get(String(node))!==header)throw Error('native_condition_tree_changed');nodes.set(String(node),header);
    if(key===requested){const row=node.add(0x28).readPointer();if(row.isNull()||row.readS32()!==requested)throw Error('native_condition_row_identity');const raw=Array.from(new Uint8Array(row.readByteArray(28)),x=>x.toString(16).padStart(2,'0')).join('');rowChecks.push({pointer:row,raw});out.push({id:requested,condition_type:row.add(0xc).readS32(),parameters:[row.add(0x10).readS32(),row.add(0x14).readS32(),row.add(0x18).readS32()],raw});found=true;break;}
    if(key<requested){lower=key;node=node.readPointer();}else{upper=key;node=node.add(8).readPointer();}
   }
   if(!found)throw Error('native_condition_definition_missing');
  }
  if(!world.add(0x7b8).readPointer().equals(table)||!sentinel.add(0x10).readPointer().equals(root))throw Error('native_condition_table_changed');for(const [address,raw]of nodes){if(Array.from(new Uint8Array(ptr(address).readByteArray(0x30)),x=>x.toString(16).padStart(2,'0')).join('')!==raw)throw Error('native_condition_tree_changed');}for(const check of rowChecks){if(Array.from(new Uint8Array(check.pointer.readByteArray(28)),x=>x.toString(16).padStart(2,'0')).join('')!==check.raw)throw Error('native_condition_row_changed');}return out;
 }
 function reachedAreas(c,owner,pos){
  if(c.achievement_areas===undefined)return {};
  for(const [va,want]of areaGuards)if(signature(at(va))!==want)throw Error('native_area_signature_'+va.toString(16));
  const manager=at(0x67efab8).readPointer(),cache=at(0x67efa30).readPointer();
  if(manager.isNull()||cache.isNull())return {reached_areas:null};
  const buckets=manager.add(0x40).readU32();
  if(buckets<1||buckets>1000000||manager.add(0x38).readPointer().isNull())throw Error('native_area_hash_bounds');
  if(actorCache===null)actorCache=new NativeFunction(at(0x19d58f0),'pointer',['int','uint64'],'win64');
  if(!actorCache(1,owner.player.add(0x508).readU64()).equals(cache))throw Error('native_area_actor_cache_changed');
  if(containsArea===null)containsArea=new NativeFunction(at(0x1f76b90),'uint8',['pointer','int','int','int','int'],'win64');
  const reached=[];
  for(const area of c.achievement_areas){
   const member=containsArea(manager,0,area,Math.trunc(pos.physical_position[0]),Math.trunc(pos.physical_position[1]));
   if(member!==0&&member!==1)throw Error('native_area_result_bounds');
   if(member===1)reached.push(area);
  }
  if(!at(0x67efab8).readPointer().equals(manager)||!at(0x67efa30).readPointer().equals(cache))throw Error('native_area_owner_changed');
  return {reached_areas:reached};
 }
 function run(c){
  const sampled=Date.now();
  for(const [va,want]of guards)if(signature(at(va))!==want)return {ok:false,reason:'native_signature_'+va.toString(16)};
  let owner;try{owner=actual(c);}catch(e){queue.revoke('native_owner_changed');pin=null;return {ok:false,reason:String(e).slice(0,180)};}
  if(pin===null)pin=owner;
  const pos=position(owner.player),clock=clockSnapshot(owner.world),definitions=conditionDefinitions(owner.world,c.condition_pairs),manager=at(0x67efa50).readPointer();
  if(manager.isNull()||at(0x67f0fc0).readPointer().isNull())return {ok:false,reason:'native_region_manager_unavailable'};
  for(const [co,bo]of[[0x128,0x120],[0x150,0x148]]){const count=manager.add(co).readU32();if(count<1||count>1000000||manager.add(bo).readPointer().isNull())return {ok:false,reason:'native_region_hash_bounds'};}
  if(isLoaded===null)isLoaded=new NativeFunction(at(0x1da1d00),'uint8',['pointer','int'],'win64');
  if(queryRegion===null)queryRegion=new NativeFunction(at(0x1da23f0),'int',['pointer','int','float','float','pointer'],'win64');
  if(isLoaded(manager,c.map_id)!==1)return {ok:false,reason:'native_region_not_loaded'};
  const before=actual(c);if(!before.world.equals(owner.world)||!before.player.equals(owner.player)||!at(0x67efa50).readPointer().equals(manager))throw Error('native_region_owner_changed');
  const region=queryRegion(manager,c.map_id,Math.fround(pos.physical_position[0]/100),Math.fround(pos.physical_position[1]/100),ptr(0));
  const areas=reachedAreas(c,owner,pos);
  const after=actual(c);if(!after.world.equals(owner.world)||!after.player.equals(owner.player)||!at(0x67efa50).readPointer().equals(manager))throw Error('native_owner_changed_after_query');
  if(!Number.isInteger(region)||region<0||region>255)return {ok:false,reason:'native_region_value_bounds'};
  if(Date.now()<sampled||Date.now()-sampled>250)return {ok:false,reason:'native_context_sample_slow'};return {ok:true,...pos,...areas,region_id:region,condition_definitions:definitions,clock_snapshot:clock,sampled_at_ms:sampled,wall_epoch:Math.floor(sampled/1000)};
 }
 function armScope(){recv('identity_context_scope',message=>{const old=queue.context();queue.setContext(message.payload);if(!same(old,queue.context()))pin=null;flush();armScope();});}
 function armCommand(){recv('identity_context_command',message=>{if(!queue.enqueue(message.payload))send({kind:'identity_context_command_rejected'});flush();armCommand();});}
 armScope();armCommand();globalThis.__offlineIdentityContextTick=()=>{queue.tick(run);flush();};globalThis.__offlineIdentityContextScope=()=>{const c=queue.context();return c?{...c}:null;};
 send({kind:'identity_context_bridge_ready',tick_budget:2,pending_limit:16,region_policy:'loaded-only-native-no-lazy-load'});
})();

;(() => { const previous = globalThis.__offlineNpcTerrainTick;
globalThis.__offlineNpcTerrainTick = function () {
 if (typeof previous === 'function') previous.apply(this, arguments);
 if (typeof globalThis.__offlineIdentityContextTick === 'function') globalThis.__offlineIdentityContextTick();
}; })();
// Original two predicates only. This module grants no cast/spawn authority.
(() => {
 'use strict';
 const CYLINDER=0x1b24350, SUMMON=0x1b26510;
 const SPECS={20200822:{selector:[3,2,700],args:['600','0','0.2','0'],summon:true},
  20162010:{selector:[3,2,700],args:['200','320','0.4','60'],summon:true},
  20162022:{selector:[3,2,700],args:['350','0','0.4','0'],summon:true},
  20162501:{selector:[3,2,700],args:['350','0','0.4','0'],summon:true},
  20201911:{selector:[3,2,700],summon:true},
  20201912:{selector:[3,2,700],summon:true},
  20201913:{selector:[3,2,700],summon:true},
  20182863:{selector:[3,2,700],args:['550','0','0.3','0'],summon:true},
  20201310:{selector:[3,2,700],args:['180','0','0.4','0'],summon:true},
  20182667:{selector:[3,2,700],args:['180','0','0.4','0'],summon:true},
  20182601:{selector:[3,2,700],args:['350','0','0.4','0'],summon:true},
  20162610:{selector:[3,2,700],args:['350','3000','0.4','0'],summon:true},
  20162720:{selector:[3,2,700],args:['350','0','0.4','0'],summon:true},
  20164130:{selector:[3,2,700],args:['200','0','0.1','0'],summon:true},
  20164140:{selector:[3,2,700],args:['350','0','0.3','0'],summon:true},
  20182822:{selector:[3,2,700],args:['100','0','0.4','0'],summon:true},
  20162040:{selector:[3,2,700],args:['350','0','0.4','0'],summon:true},
  20182624:{selector:[3,2,700],args:['350','18500','0.2','0']},
  20182646:{selector:[3,2,700],args:['350','500','0.2','0']},
  20182781:{selector:[5,0,0],args:['50','0','0.9','0']},
  20182790:{selector:[3,2,700],args:['350','0','0.3','0'],summon:true},
  20201287:{selector:[3,2,700],args:['350','0','0.3','0'],summon:true},
  20200803:{selector:[3,2,500],args:['120','0','0.1','0'],summon:true},
  20201284:{selector:[3,2,500],args:['120','0','0.1','0'],summon:true},
  20201281:{selector:[3,2,500],args:['120','0','0.1','0'],summon:true},
  20201466:{selector:[3,2,500],args:['120','0','0.1','0'],summon:true},
  20201481:{selector:[5,0,700],args:['120','0','0.1','0'],summon:true},
  20201577:{selector:[3,2,700],args:['350','0','0.1','0'],summon:true},
  20201797:{selector:[3,2,500],args:['120','0','0.1','0'],summon:true},
  20200961:{selector:[3,2,500],args:['120','0','0.1','0'],summon:true},
  20200918:{selector:[3,2,700],args:['150','0','1','0']},
  20201311:{selector:[3,2,700],args:['350','500','0.2','0']},
  202207143:{selector:[3,2,700],args:['200','0','0.1','0']},
  202207148:{selector:[3,2,700],args:['300','0','0.1','0']},
  20200743:{selector:[5,0,700],args:['500','0','0.4','0'],summon:true},
  20200716:{selector:[5,0,0],args:['500','3057','1','0']},
  20201205:{selector:[5,0,500],args:['180','0','0.4','0'],summon:true},
  20201206:{selector:[3,2,200],args:['90','0','0.4','0'],summon:true},
  20201208:{selector:[3,2,200],args:['90','0','0.4','0'],summon:true},
  20201209:{selector:[3,2,200],args:['90','0','0.4','0'],summon:true},
  20201210:{selector:[3,2,200],args:['90','0','0.4','0'],summon:true},
  20201211:{selector:[5,0,200],args:['180','0','0.4','0'],summon:true},
  20201212:{selector:[5,0,200],args:['90','0','0.4','0'],summon:true,ground:true},
  20201213:{selector:[5,0,200],args:['90','0','0.4','0'],summon:true,ground:true},
  20201214:{selector:[5,0,200],args:['90','0','0.4','0'],summon:true,ground:true},
  20201215:{selector:[5,0,200],args:['90','0','0.4','0'],summon:true,ground:true},
  20182876:{selector:[5,0,700],args:['500','0','0.4','0'],summon:true},
  20182877:{selector:[3,2,200],args:['90','0','0.4','0'],summon:true},
  20182878:{selector:[3,2,200],args:['120','0','0.1','0'],summon:true},
  20182885:{selector:[3,2,200],args:['90','0','0.4','0'],summon:true},
  20182886:{selector:[3,2,200],args:['90','0','0.4','0'],summon:true},
  20182887:{selector:[3,2,200],args:['180','0','0.4','0'],summon:true},
  20201592:{selector:[5,0,0],args:['50','0','0.5','0']},
  20201632:{selector:[5,0,0],args:['50','0','0.5','0']},
  20200709:{selector:[5,0,0],args:['300','0','0.4','0']},
  20200714:{selector:[5,0,0],args:['300','0','0.4','0']},
  20162407:{selector:[5,0,0],args:['350','1506','0.4','0']},
  20182846:{selector:[5,0,0],args:['350','1506','0.4','0']},
  20182662:{selector:[5,0,0],args:['240','200','0.2','0']},
  20182663:{selector:[0,1,238],identity:3,args:['240','200','0.2','0']},
  20201218:{selector:[0,1,1],identity:8,args:['90','0','0.4','0']},
  20201677:{selector:[0,1,0],identity:8,args:['240','200','0.2','0']},
  332000050:{selector:[0,1,225],identity:3,args:['240','200','0.2','0']},
  332000140:{selector:[0,1,100],identity:3,args:['150','500','0.2','0']},
  20201737:{selector:[0,1,227],identity:8,args:['350','200','0.2','0']},
  20201738:{selector:[0,1,227],identity:8,args:['350','200','0.2','0']},
  20201739:{selector:[0,1,226],identity:8,args:['350','200','0.2','0']},
  20201740:{selector:[0,1,216],identity:8,args:['350','200','0.2','0']},
  20201741:{selector:[0,1,210],identity:8,args:['350','200','0.2','0']},
  20201742:{selector:[0,1,226],identity:8,args:['350','200','0.2','0']},
  20201743:{selector:[0,1,227],identity:8,args:['350','200','0.2','0']},
  20201744:{selector:[0,1,226],identity:8,args:['350','200','0.2','0']},
  20201745:{selector:[0,1,226],identity:8,args:['350','200','0.2','0']},
  20201746:{selector:[0,1,227],identity:8,args:['350','200','0.2','0']},
  20201748:{selector:[0,1,227],identity:8,args:['400','200','0.5','0']},
  20201749:{selector:[0,1,227],identity:8,args:['400','200','0.5','0']},
  20201750:{selector:[0,1,227],identity:8,args:['400','200','0.5','0']},
  20201751:{selector:[0,1,226],identity:8,args:['400','200','0.5','0']},
  20201752:{selector:[0,1,216],identity:8,args:['400','200','0.5','0']},
  20201753:{selector:[0,1,210],identity:8,args:['400','200','0.5','0']},
  20201754:{selector:[0,1,226],identity:8,args:['400','200','0.5','0']},
  20201755:{selector:[0,1,227],identity:8,args:['400','200','0.5','0']},
  20201756:{selector:[0,1,226],identity:8,args:['400','200','0.5','0']},
  20201757:{selector:[0,1,226],identity:8,args:['400','200','0.5','0']},
  20182836:{selector:[0,1,100],identity:3,args:['100','200','0.4','0']},
  20162400:{selector:[0,1,100],identity:3,args:['370','1557','0.4','0']},
  20182872:{selector:[5,0,0],args:['240','500','0.2','0']},
  20182813:{selector:[5,0,0],args:['800','200','0.2','0']},
  20182800:{selector:[5,0,1],args:['350','0','0.3','0']},
  1109950:{selector:[5,0,0],args:['350','3000','0.4','0']},
  20200902:{selector:[5,0,0],args:['150','500','0.2','0']},
  20200914:{selector:[5,0,0],args:['150','500','0.2','0']},
  20201591:{selector:[5,0,0],args:['120','0','0.1','0']},
  20201621:{selector:[5,0,0],args:['120','0','0.1','0']},
  20201731:{selector:[5,0,0],args:['350','200','0.2','0']},
  20201736:{selector:[5,0,0],args:['350','200','0.2','0']},
  20201758:{selector:[5,0,0],args:['100','100','0.3','0']},
  20201759:{selector:[5,0,0],args:['300','200','0.2','0']},
  20201760:{selector:[5,0,0],args:['700','200','0.2','0']},
  20201761:{selector:[5,0,0],args:['500','200','0.2','0']},
  20201762:{selector:[5,0,0],args:['150','200','0.2','0']},
  20201813:{selector:[5,0,0],args:['150','150','0.3','0']},
  20201850:{selector:[5,0,0],args:['50','0','0.5','0']}};
 const GUARDS=[[CYLINDER,'488bc45556574154415541564157488d'],
               [SUMMON,'40554883ec608339010f297424400f29']];
 function position(value){
  if(!Array.isArray(value)||value.length!==3||value.some(v=>typeof v!=='number'||!Number.isFinite(v)||Math.abs(v)>2147483647))
   throw Error('Original physical XYZ required');
  return value.map(Math.fround);
 }
 function create(io,base){
  base=BigInt(base);const at=va=>base+BigInt(va)-0x400000n;
  function query(skill,point){
   if(!Number.isInteger(skill)||!Object.hasOwn(SPECS,skill))throw Error('Unsupported original placement skill');
   const spec=SPECS[skill];
   const predicates=[];
   if(spec.args)predicates.push('CheckBoundingCylinder');
   if(spec.summon)predicates.push('IsSummonPosLegally');
   point=position(point);const snapshots=[],limit=131072;let total=0;
   const hex=b=>Array.from(b,v=>v.toString(16).padStart(2,'0')).join('');
   function read(p,n){
    if(typeof p!=='bigint'||p<0x10000n||p+BigInt(n)>=0x800000000000n||!Number.isInteger(n)||n<0||n>4096||(total+=n)>limit)
     throw Error('Original placement source read bounds');
    if(!n)return new Uint8Array();
    const b=Uint8Array.from(io.read(p,n));if(b.length!==n)throw Error('Partial original placement read');
    snapshots.push([p,b]);return b;
   }
   const view=b=>new DataView(b.buffer,b.byteOffset,b.byteLength);
   const q=p=>view(read(p,8)).getBigUint64(0,true),u=p=>view(read(p,4)).getUint32(0,true);
   function vec(p,stride,max,required=false){
    const b=q(p),e=q(p+8n),c=q(p+16n);
    if(!b&&!e&&!c&&!required)return [b,0];
    if(b<0x10000n||e<b||c<e||(e-b)%BigInt(stride)||e-b>BigInt(max*stride)||c-b>BigInt(max*stride*4)||required&&e===b)
     throw Error('Original placement vector bounds');
    return [b,Number(e-b)/stride];
   }
   function text(p,max=128){
    let result='';
    for(let offset=0;offset<max;offset+=16){
     for(const v of read(p+BigInt(offset),16)){
      if(!v)return result;
      if(v<32||v>126)throw Error('Original placement ASCII literal required');
      result+=String.fromCharCode(v);
     }
    }
    throw Error('Original placement literal bounds');
   }
   for(const [va,expected]of GUARDS)if((va===SUMMON?spec.summon:spec.args)&&hex(read(at(va),16))!==expected)throw Error('Original placement callback build mismatch');
   const world=q(at(0x6ee5058));if(!world)throw Error('Original placement world unavailable');
   const provider=q(at(0x67ef350));if(!provider||![0,1].includes(read(provider+0x225n,1)[0]))
    throw Error('Original placement terrain provider unavailable');
   const flag=read(provider+0x225n,1)[0];
   if(flag===0){
    const alt=q(at(0x67ef348)),receiver=alt?q(alt+0x38n):q(provider+0x98n);
    if(!receiver)throw Error('Original placement terrain receiver unavailable');
    const vt=q(receiver);if(!vt)throw Error('Original placement terrain receiver vtable unavailable');
    read(vt,8);read(receiver+8n,16);
   }else{
    const physics=q(at(0x67ef578));if(!physics)throw Error('Original placement physics scene manager unavailable');
    const b=q(physics+0x68n),e=q(physics+0x70n);
    if(e<b||(e-b)%8n||e-b>800000n||(!b&&e))throw Error('Original placement physics scene bounds');
    if(b!==e){const first=q(b);if(first)read(first,8);}
   }
   const manager=q(world+0x190n);if(!manager)throw Error('Original placement resources unavailable');
   if(spec.summon){
    const entities=q(world+0x78n),table=q(world+0x2f8n);
    if(!entities||!table)throw Error('Original placement resources unavailable');
    vec(entities+0x40n,8,100000);vec(table+0x78n,0x288,200000,true);
   }
   const buckets=q(manager+0x98n),count=u(manager+0xa0n);
   if(!buckets||count<1||count>1000000)throw Error('Original SkillData hash bounds');
   let node=q(buckets+BigInt(skill%count)*8n),definition=0n;const seen=new Set();
   while(node){
    if(seen.has(node)||seen.size>=128)throw Error('Original SkillData chain bounds');
    seen.add(node);const b=view(read(node,24));
    if(b.getUint32(0,true)===skill){definition=b.getBigUint64(8,true);break;}
    node=b.getBigUint64(16,true);
   }
   if(!definition)throw Error('Original placement skill unavailable');
   const raw=view(read(definition,0x238));
   if(raw.getUint32(0,true)!==skill||raw.getInt32(0xec,true)!==(spec.identity??4)||[0xb8,0xc0,0x10c].some((at,i)=>raw.getInt32(at,true)!==spec.selector[i]))
    throw Error('Original placement selector mismatch');
   const expression=raw.getBigUint64(0x120,true);
   if(!expression||q(expression)!==at(0x556fbf8))throw Error('Original SelectPosition expression mismatch');
   const [frames,nframes]=vec(expression+0x50n,0x30,8,true),cells={};
   if(nframes!==predicates.length)throw Error('Original SelectPosition frame count mismatch');
   function argumentsOf(cell){
    const [begin,n]=vec(cell+0x10n,16,4),result=[];
    for(let j=0;j<n;j++)result.push([Number(q(begin+BigInt(j*16))),text(q(begin+BigInt(j*16+8)))]);
    return result;
   }
   for(let f=0;f<nframes;f++){
    const predicate=predicates[f];
    const [begin,n]=vec(frames+BigInt(f*0x30),0x28,8,true);
    if(n!==2)throw Error('Original SelectPosition condition count mismatch');
    for(let i=0;i<n;i++){
     const cell=begin+BigInt(i*0x28),name=text(q(cell));
     if(i===1){if(name!=='Not'||argumentsOf(cell).length)throw Error('Original placement negation mismatch');continue;}
     if(name!==predicate)throw Error('Unexpected original placement predicate');
     const expected=name==='CheckBoundingCylinder'?spec.args:[];
     if(JSON.stringify(argumentsOf(cell))!==JSON.stringify(expected.map(v=>[0,v])))throw Error('Original placement arguments mismatch');
     cells[name]=cell;
    }
    const [ops,count]=vec(frames+BigInt(f*0x30+0x18),0x28,4,true),actual=[];
    for(let i=0;i<count;i++){const cell=ops+BigInt(i*0x28);actual.push([text(q(cell)),argumentsOf(cell)]);}
    const expected=predicate==='CheckBoundingCylinder'?[['BlockEvent',[[1,'All']]]]:[['ErrorMsg',[[0,'125019']]],['BlockEvent',[[1,'All']]]];
    if(JSON.stringify(actual)!==JSON.stringify(expected))throw Error('Original SelectPosition failure operations mismatch');
   }
   function unchanged(){
    for(const [p,b]of snapshots)if(hex(Uint8Array.from(io.read(p,b.length)))!==hex(b))throw Error('Original placement source changed');
   }
   const scratch=new Uint8Array(0x48),ctx=view(scratch);ctx.setUint32(0,1,true);
   point.forEach((v,i)=>ctx.setFloat32(0x28+i*4,v,true));
   unchanged();
   const cylinder=spec.args?io.call(CYLINDER,scratch,cells.CheckBoundingCylinder):null;
   unchanged();
   const summon=spec.summon?io.call(SUMMON,scratch,cells.IsSummonPosLegally):null;
   unchanged();
   if(spec.args&&![0,1].includes(cylinder)||spec.summon&&![0,1].includes(summon))throw Error('Original predicate boolean result required');
   return {known:true,cylinder_ok:spec.args?!!cylinder:null,summon_ok:spec.summon?!!summon:null};
  }
  return {query};
 }
 const api={position,create,skills:Object.keys(SPECS).map(Number),
  targetSkills:Object.keys(SPECS).map(Number).filter(id=>SPECS[id].selector[0]===0),
  groundSkills:Object.keys(SPECS).map(Number).filter(id=>SPECS[id].selector[0]===3||SPECS[id].ground)};
 if(typeof module!=='undefined'&&module.exports)module.exports=api;
 else globalThis.__offlineFashionPlacementQuery=api;
})();

// Executed on the already-owned main-thread terrain tick, never a new timer.
(() => {
 'use strict';
 const api=typeof module!=='undefined'&&module.exports?require('./fashion_placement_query.js'):globalThis.__offlineFashionPlacementQuery;
 function validJob(job,c){
  const targetValid=job&&api.targetSkills.includes(job.skill_id)
   ? typeof job.target_actor==='string'&&/^[1-9][0-9]{0,19}$/.test(job.target_actor)&&
     ((BigInt(job.target_actor)>>48n)&15n)===1n&&BigInt(job.target_actor)<(1n<<64n)&&job.target_actor!==job.actor
   : job?.target_actor===undefined;
  return !!(job&&c&&['scene','actor','map_id'].every(k=>job[k]===c[k])&&
   targetValid&&
   typeof job.request_id==='string'&&/^[0-9a-f]{32}$/.test(job.request_id)&&api.skills.includes(job.skill_id)&&
   Array.isArray(job.position)&&job.position.length===3&&job.position.every(v=>
    typeof v==='number'&&Number.isFinite(v)&&Math.abs(v)<=2147483647&&Math.fround(v)===v));
 }
 if(typeof module!=='undefined'&&module.exports){module.exports={validJob};return;}
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base;
 const callbacks=new Map(),pointer=value=>ptr('0x'+value.toString(16));
 const reader=api.create({
  read:(address,size)=>new Uint8Array(pointer(address).readByteArray(size)),
  call:(va,bytes,cell)=>{
   if(![0x1b24350,0x1b26510].includes(va))throw Error('Unknown placement callback');
   if(!callbacks.has(va))callbacks.set(va,new NativeFunction(base.add(va-0x400000),'uint8',['pointer','pointer']));
   const scratch=Memory.alloc(0x48);scratch.writeByteArray(Array.from(bytes));
   return callbacks.get(va)(scratch,pointer(cell));
  }
 },BigInt(base.toString()));
 let queue=[];
 function context(){return globalThis.__offlineNpcTerrainPlacementContext?.()??null;}
 function arm(){recv('fashion_placement_query',message=>{
  const job=message.payload,c=context();
  if(validJob(job,c)&&queue.length<16)queue.push({...job,position:job.position.slice(),expires:Date.now()+2500});
  arm();
 });}
 arm();
 const previous=globalThis.__offlineNpcTerrainTick;
 globalThis.__offlineNpcTerrainTick=function(){
  if(typeof previous==='function')previous.apply(this,arguments);
  if(!queue.length)return;
  const job=queue.shift();if(!validJob(job,context())||Date.now()>=job.expires)return;
  let result;
  try{
   let before=null;
   const sample=()=>{
    const value=globalThis.__offlineNpcTerrainPlacementSample?.();
    if(!value||!validJob(job,value)||!Number.isSafeInteger(value.placement_sequence)||value.placement_sequence<1||
       !Array.isArray(value.physical_position)||value.physical_position.length!==3||
       value.physical_position.some((v,i)=>!Number.isFinite(v)||
        !api.targetSkills.includes(job.skill_id)&&Math.fround(v)!==job.position[i]))
     throw Error('self placement current physical origin changed or unavailable');
    return value;
   };
   if(!api.groundSkills.includes(job.skill_id))before=sample();
   result=reader.query(job.skill_id,job.position);
   if(before){
    const after=sample();
    if(after.placement_sequence<=before.placement_sequence)throw Error('self placement position sequence did not advance');
    result.sample_sequence=after.placement_sequence;
   }
   if(!validJob(job,context()))throw Error('placement scene changed during native query');
  }catch(error){result={known:false,cylinder_ok:null,summon_ok:null,reason:String(error).slice(0,192)};}
  send({kind:'fashion_placement_result',request_id:job.request_id,scene:job.scene,actor:job.actor,map_id:job.map_id,
   skill_id:job.skill_id,position:job.position,
   ...(job.target_actor===undefined?{}:{target_actor:job.target_actor}),...result});
 };
 send({kind:'fashion_placement_bridge_ready',skill_ids:api.skills,native_callbacks_executed:false});
})();

// 离线别业：同RID换根后重算根，避免新根缓存遮蔽旧根邻墙更新。
// 当前六函数完整字节身份与原Modify/Delete对照见2026-12-03验收记录。
(() => {
  'use strict';
  const module = Process.getModuleByName('WuXia_Client_dx12.exe');
  const at = address => module.base.add(address - 0x400000);
  const guards = [{"address":48373024,"hex":"40555356574156488d6c24c94881eca000000048c745b7feffffff488bf24c8bf14c8bc2488d556fe84319c3fd488d5577498bcee8b7869afd4c8bc0488b456f493b007412488b40284881c4a0000000415e5f5e5b5dc3488b46204885c00f8461010000807e63000f845701000033db48895dc7895dcf488d4dd7e8503d45ff48895de7b8ffff0000668945ef48895df3895dfbc645ff0ae8933918fe0f10000f114503895d13e8843918fe0f10000f29451748895d27c7452fffffffff488b5e20e8294cc9fe4c8bd0488b4828448b414033d2488bc349f7f04c8b49388bca498b14c94885d274180f1f8000000000483b1a7410488b92b00000004885d275ef4b8b14c14b3b14c174114883c210740b488d4dc7e8b6380000eb194885db74594c8d45c7488bd3498b4a18e83f348b0084c07445488b45e748894567488b4ddf4885c97432bfffffffff8bc7f00fc1410883f8017521488b5ddf488b03488bcbff10f00fc17b0c83ff01750b488b4ddf488b01ff500890eb4f488b4ddf4885c97432bfffffffff8bc7f00fc1410883f8017521488b5ddf488b03488bcbff10f00fc17b0c83ff01750b488b4ddf488b01ff50089033c04881c4a0000000415e5f5e5b5dc348894567488d5567e82e000000488bd8488bd6498bcee8f07b06fe488918488bc34881c4a0000000415e5f5e5b5dc3"},{"address":48373536,"hex":"488bc44889480855488d68a14881eca000000048c745d7feffffff488958104889701848897820488bfa33db48895de7895def488d4df7e8943b45ff48895d07b8ffff00006689450f48895d13895d1bc6451f0ae8d73718fe0f10000f114523895d33e8c83718fe0f10000f29453748895d47c7454fffffffff488b1fe86e4ac9fe4c8bd0488b4828448b414033d2488bc349f7f04c8b49388bca498b14c94885d27411483b1a7410488b92b00000004885d275ef4b8b14c14b3b14c174114883c210740b488d4de7e802370000eb194885db74684c8d45e7488bd3498b4a18e88b328b0084c074548b45ef894567488b0d3aeb9c034883c130488d5567e82de695fd84c074360fb64d4a488b45074885c0741b84c974094885c0741284c9740eb101488b7de784c9480f45f8eb1132c9488b7de784c9480f45f8eb03488b3f488b4dff4885c97432beffffffff8bc6f00fc1410883f8017521488b5dff488b13488bcbff12f00fc1730c83fe01750b488b4dff488b11ff520890488bc74c8d9c24a0000000498b5b18498b7320498b7b28498be35dc3"},{"address":10827408,"hex":"4c89442418488954241048894c24084883ec48488b442450488b40104889442428488b442450488944243048837c2428007458488b4424284883c020488bd0488d4c2420e8c7ced4ff4c8b442460488bd0488b4c2450e895e301000fb6c085c0751a488b4424284889442430488b442428488b40084889442428eb0d488b442428488b004889442428eba0488b44245048394424307445488b4424304883c020488bd0488d4c2420e863ced4ff4c8bc0488b542460488b4c2450e831e301000fb6c085c07516488b542430488b4c2458e8cbcfd2ff488b442458eb17488b442450488bd0488b4c2458e8b2cfd2ff488b4424584883c448c3"},{"address":15244016,"hex":"488954241048894c24084883ec684c8b442478488d542438488b4c2470e81e08f6ff488d542448488b4c2470e8ef0894ff488bd0488d4c2438e8d2fe95ff0fb6c085c07523488d4c2438e8110a94ff4c8bc0488b542478488b4c2470e82f7fbeff0fb6c085c07443488d4424504889442440488d542438488b4c2440e8df6e92ff488b4c247848894c24204c8b08440fb6442430488d542458488b4c2470e87d7b0100488b004889442438488d4c2438e8ab0994ff4883c0084883c468c3"},{"address":48384912,"hex":"488bc455488d68a14881eca000000048c745d7feffffff4889580848897010488978184c897020488bda4c8bf14883c208e89ad9ffff33ff48897de7897def488d4df7e8180f45ff48897d07b8ffff00006689450f48897d13897d1bc6451f0ae85b0b18fe0f10000f114523897d33e84c0b18fe0f10000f29453748897d47c7454fffffffff488b3be8f21dc9fe488b58204885db7408f0ff4308488b58204885ff75054032f6eb134c8d45e7488bd7488b4818e847068b000fb6f0bfffffffff4885db742a8bd7f00fc1530883fa01751e488b03488bcbff108bc7f00fc1430c83f801750a488b03488bcbff5008904084f6740d488d55e7498bcee8cfd8ffff90488b5dff4885db74288bc7f00fc1430883f801751c488b03488bcbff10f00fc17b0c83ff01750a488b03488bcbff5008904c8d9c24a0000000498b5b10498b7318498b7b204d8b7328498be35dc3"},{"address":48382864,"hex":"488bc4554154415541564157488d68a14881ecc000000048c74527feffffff4889580848897010488978184d8be14d8be8488bf24c8bf933db48895db7895dbf488d4dc7e8171745ff48895dd7b8ffff0000668945df48895de3895debc645ef0ae85a1318fe0f10000f1145f3895d03e84b1318fe0f10000f29450748895d17c7451fffffffff488b3ee8f125c9fe488b58204885db7408f0ff4308488b58204885ff75054532f6eb144c8d45b7488bd7488b4818e8460e8b00440fb6f0bfffffffff4885db742a8bd7f00fc1530883fa01751e488b03488bcbff108bc7f00fc1430c83e801750a488b03488bcbff5008904584f675054032f6eb3d837e540074150f1046440f1145a7488d5658488d4da7e8b9ce5cfe4c896424204d8bcd488bd6498bcfe866000000488d55b7498bcfe80a05000040b601488b5dcf4885db74288bc7f00fc1430883e801751c488b13488bcbff12f00fc17b0c83ff01750a488b13488bcbff520890400fb6c64c8d9c24c0000000498b5b30498b7338498b7b40498be3415f415e415d415c5dc3"}];
  const branch = at(0x2e21d63), started = Date.now();
  const hex = (p, n) => Array.from(new Uint8Array(p.readByteArray(n)),
    b => b.toString(16).padStart(2, '0')).join('');
  const state = {status: 'waiting', address: '0x2e21d63', original: '7412', repaired: 'eb12'};
  globalThis.offlineVillaRootCacheRepair = state;
  function apply() {
    const mismatched = [];
    for (const guard of guards) {
      let actual = hex(at(guard.address), guard.hex.length / 2);
      if (guard.address === 0x2e21d20 && actual.slice(0x43 * 2, 0x45 * 2) === 'eb12')
        actual = actual.slice(0, 0x43 * 2) + '74' + actual.slice(0x44 * 2);
      if (actual !== guard.hex) mismatched.push('0x' + guard.address.toString(16));
    }
    if (mismatched.length) {
      if (Date.now() - started < 120000) return;
      clearInterval(timer);
      Object.assign(state, {status: 'unsupported', mismatched});
      send({kind: 'villa_root_cache_repair', ...state});
      return;
    }
    clearInterval(timer);
    const alreadyApplied = hex(branch, 2) === 'eb12';
    if (!alreadyApplied) Memory.patchCode(branch, 1, p => p.writeU8(0xeb));
    if (hex(branch, 2) !== 'eb12') throw Error('villa root-cache patch readback differs');
    Object.assign(state, {status: 'applied', already_applied: alreadyApplied, full_function_guards: guards.length});
    send({kind: 'villa_root_cache_repair', ...state});
  }
  const timer = setInterval(() => {
    try { apply(); }
    catch (error) {
      clearInterval(timer);
      Object.assign(state, {status: 'failed', reason: String(error)});
      send({kind: 'villa_root_cache_repair', ...state});
    }
  }, 250);
})();
