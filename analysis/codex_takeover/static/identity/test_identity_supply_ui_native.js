'use strict';
// Executable memory/allocator MODEL. No Frida, process read or native execution.
const assert=require('node:assert/strict'),path=require('node:path'),fs=require('node:fs');
const U=require(path.resolve(__dirname,'../../identity_supply_ui_hooks.js')),
 C=require(path.resolve(__dirname,'../../identity_supply_ui_cache.js')),
 N=require(path.resolve(__dirname,'../../identity_supply_ui_native.js'));
let tests=0;const test=(name,fn)=>{fn();tests++;process.stdout.write('ok '+name+'\n');};
function fixture(change={}){
 const region=[],sparse=new Map(),freed=[],calls=[],sent=[],allAllocations=[];let allocNext=0x40000000n,now=10000,tid=1,appends=0,destroyed=0;
 const base=0x140000000n,w=0x20000000n,m=0x21000000n,shopTable=0x22000000n,itemTable=0x23000000n,templateTable=0x23500000n,toolTable=0x23800000n,toolBegin=0x33000000n,
  sourceBegin=0x30000000n,ord=0x24000000n,buckets=0x25000000n,node=0x26000000n,player=0x28000000n;
 const at=v=>base+BigInt(v-0x400000);
 function add(a,n){const b=Buffer.alloc(n);region.push({a,b});return a;}
 function write(a,b){const r=region.find(r=>a>=r.a&&a+BigInt(b.length)<=r.a+BigInt(r.b.length));
  if(r)b.copy(r.b,Number(a-r.a));else for(let i=0;i<b.length;i++)sparse.set(a+BigInt(i),b[i]);}
 function read(a,n){if(freed.some(r=>a>=r.a&&a+BigInt(n)<=r.end))throw Error('model freed buffer read');
  const r=region.find(r=>a>=r.a&&a+BigInt(n)<=r.a+BigInt(r.b.length));return r?Buffer.from(r.b.subarray(Number(a-r.a),Number(a-r.a)+n)):Buffer.from(Array.from({length:n},(_,i)=>{const q=a+BigInt(i),part=region.find(r=>q>=r.a&&q<r.a+BigInt(r.b.length));return part?part.b[Number(q-part.a)]:(sparse.get(q)||0);}));}
 const wp=(a,v)=>{const b=Buffer.alloc(8);b.writeBigUInt64LE(v);write(a,b);},w32=(a,v)=>{const b=Buffer.alloc(4);b.writeUInt32LE(v);write(a,b);},w8=(a,v)=>write(a,Buffer.from([v]));
 const p=a=>read(a,8).readBigUInt64LE(),u32=a=>read(a,4).readUInt32LE(),u8=a=>read(a,1)[0];
 const alloc=n=>{const a=allocNext;allocNext+=BigInt((n+31)&~31);add(a,n);allAllocations.push(a);return a;};
 const vec=(a,b,n,stride,cap=n)=>{wp(a,b);wp(a+8n,b+BigInt(n*stride));wp(a+16n,b+BigInt(cap*stride));};
 const empty=alloc(16),originalRows=new Map(),templates=new Map(),ownedNameHeaps=new Set();
 function string(a,text){const b=Buffer.from(text,'utf8');if(b.length<=15){write(a,Buffer.alloc(16));write(a,b);w8(a+15n,15-b.length);}
  else{const data=alloc(b.length+1);write(data,b);wp(a,data);w32(a+8n,b.length);w8(a+15n,128);}}
 function cstr(text){const b=Buffer.from(text+'\0','utf8'),a=alloc(b.length);write(a,b);return a;}
 wp(at(0x6ee5058),w);wp(at(0x67f0db8),m);w32(at(0x67ef9e4),10011);wp(w+0x130n,player);wp(player,at(0x54aee18));
 wp(player+0x508n,281475032260659n);w8(player+0xe91n,0);wp(w+0x550n,shopTable);wp(w+0x558n,itemTable);wp(w+0x230n,templateTable);w32(m+0x127a8n,3023);
 wp(w+0x2b0n,toolTable);add(toolBegin,39*0x6e8);vec(toolTable+0x78n,toolBegin,39,0x6e8);
 const toolDoc=JSON.parse(fs.readFileSync(path.join(__dirname,'activity_resources_20261101_081925.json'),'utf8')).snapshot.fishing_equipment.rows.filter(r=>r.source_table===0x2b0),toolRows=new Map();
 assert.equal(toolDoc.length,39);toolDoc.forEach((r,i)=>{const row=toolBegin+BigInt(i*0x6e8);write(row,Buffer.from(r.raw,'hex'));wp(row+8n,cstr(r.name));toolRows.set(r.id,row);});
 add(sourceBegin,14343*672);vec(itemTable+0x78n,sourceBegin,14343,672);add(ord,24);vec(m+0x12928n,ord,3,8);
 [3013,3014,3023].forEach((v,i)=>{w32(ord+BigInt(i*8),i);w32(ord+BigInt(i*8+4),v);});
 add(buckets,64);wp(m+0x10n,buckets);w32(m+0x18n,7);w32(m+0x1cn,1);wp(buckets+16n,node);w32(node,3023);wp(node+0x50n,0n);
 const old=JSON.parse(fs.readFileSync(path.join(__dirname,'activity_resources_20261101_101219.json'),'utf8')).snapshot.identity_supplies.rows;
 const escort=JSON.parse(fs.readFileSync(path.join(__dirname,'activity_resources_20261101_175115.json'),'utf8')).snapshot.escort_supplies.shelves.rows;
 U.RULES.forEach((r,i)=>{const capture=(r.shelf_id===2225?escort:old).find(x=>x.source.shelf_id===r.shelf_id),a=sourceBegin+BigInt(i*672);write(a,Buffer.from(capture.raw,'hex'));
  for(const o of[0x18,0x38,0x58,0x78,0x98,0xb8,0x1d8,0x208])vec(a+BigInt(o),0n,0,4);
  if(r.item_cost_ids.length){const v=alloc(r.item_cost_ids.length*4);r.item_cost_ids.forEach((id,j)=>w32(v+BigInt(j*4),id));vec(a+0x38n,v,r.item_cost_ids.length,4);}
  if(r.shop_ids.length){const v=alloc(r.shop_ids.length*4);r.shop_ids.forEach((id,j)=>w32(v+BigInt(j*4),id));vec(a+0x208n,v,r.shop_ids.length,4);}
  for(const o of[0xd8,0xe0,0x108])wp(a+BigInt(o),empty);string(a+0x250n,capture.source.name);
  if(r.template_source_table===0x230){const template=alloc(32);w32(template,r.template_id);wp(template+8n,cstr(capture.source.name));templates.set(r.template_id,template);}
  else{assert.equal(r.template_source_table,0x2b0);assert(toolRows.has(r.template_id));}
  originalRows.set(r.shelf_id,{pointer:a,raw:read(a,672)});
 });
 const originalIDs=[5244,5243,3135,4085,4044,3706,3002,3001,3003,3005,3004,8603,8613],firstEntries=alloc(16*32);
 originalIDs.forEach((id,i)=>{const a=sourceBegin+BigInt((i+4)*672);w32(a,id);w32(a+4n,100000+i);const entry=firstEntries+BigInt(i*32);string(entry,'item'+i);wp(entry+16n,a);w32(entry+28n,3023);});
 vec(node+0x20n,firstEntries,13,32,16);
 for(const spec of Object.values(U.ABI))if(spec?.va)write(at(spec.va),Buffer.from(spec.guard,'hex'));
 function nativeCall(name,args){if(tid!==1)throw Error('model native call off main thread');calls.push({name,args});
  if(name==='itemTemplate'){assert.equal(args[0],templateTable);assert(![4022002,4024004].includes(args[1]));return templates.get(args[1])||0n;}
  if(name==='append'){
   appends++;if(change.failAppend===appends)throw Error('model append fault');const [header,input]=args,begin=p(header),end=p(header+8n),n=Number((end-begin)/32n),next=alloc((n+1)*64);
   write(next,read(begin,n*32));const dest=next+BigInt(n*32);write(dest,read(input,32));
   // Existing entries are transferred by the model, while original native code
   // deep-copies every string. New entry heap is independent of borrowed source.
   if(u8(input+15n)&128){const len=u32(input+8n),heap=alloc(len+1);write(heap,read(p(input),len));wp(dest,heap);ownedNameHeaps.add(heap);}
   freed.push({a:begin,end});wp(header,next);wp(header+8n,next+BigInt((n+1)*32));wp(header+16n,next+BigInt((n+1)*64));return;
  }
  if(name==='entryDestroy'){destroyed++;const entry=args[0];if(u8(entry+15n)&128){const heap=p(entry);assert(ownedNameHeaps.has(heap));ownedNameHeaps.delete(heap);}wp(entry+16n,0n);wp(entry+24n,0n);return;}
  if(name==='refreshFilter'||name==='refreshSort')return;
  throw Error('unknown model native function '+name);
 }
 const env={base,p,u32,u8,s32:a=>read(a,4).readInt32LE(),hex:(a,n)=>read(a,n).toString('hex'),buffer:(a,n)=>Uint8Array.from(read(a,n)).buffer,
  utf8:(a,n)=>read(a,n).toString('utf8'),cstring:(a,max)=>{const b=read(a,max),end=b.indexOf(0);if(end<0)throw Error('cstring');return b.subarray(0,end).toString('utf8');},
  alloc,copy:(a,b,n)=>write(a,read(b,n)),wp,w32,w8,call:nativeCall,threadID:()=>tid,now:()=>now,send:v=>sent.push(v)};
 const context={actor:'281475032260659',scene:'a'.repeat(32),map_id:10011,npc:'900100001',shop_id:3023,revision:'b'.repeat(64),issued_at_ms:now,expires_at_ms:now+2000,notice_queued_verified:true,caption_verified:false};
 const instance=N.makeAdapter(env,U,C);
 const originals=()=>{for(const r of originalRows.values())assert.deepEqual(read(r.pointer,672),r.raw);};
 return {instance,context,env,originalIDs,originalRows,sent,calls,node,sourceBegin,m,player,toolTable,toolRows,at,read,write,wp,w32,w8,p,u32,
  originals,main:n=>{tid=n;},advance:n=>{now+=n;},counts:()=>({appends,destroyed,pinned:instance.status().pinned_bytes,heaps:ownedNameHeaps.size})};
}
test('real source semantics including bound0, append realloc and shadow silver',()=>{const f=fixture();f.instance.receive(f.context);const first=f.instance.tick();assert.equal(first.ready,true,JSON.stringify(first));f.originals();
 const s=C.readCache(f.env,f.env.base,{allowedShadows:U.RULES.map(r=>({pointer:BigInt(f.instance.lookup(r.shelf_id,'0x'+f.originalRows.get(r.shelf_id).pointer.toString(16),0x191b754).shadow_id),shelf_id:r.shelf_id}))});
 assert.deepEqual(s.members.slice(0,13).map(r=>r.shelf_id),f.originalIDs);assert.equal(s.members.length,17);
 for(const rule of U.RULES){const source=f.originalRows.get(rule.shelf_id).pointer,shadow=f.instance.lookup(rule.shelf_id,'0x'+source.toString(16),0x191b754);assert(shadow);
  assert.equal(f.u32(shadow.pointer+0x10n),1);assert.equal(f.u32(shadow.pointer+0x14n),rule.price);assert.equal(f.u32(shadow.pointer+0x30n),0);
  assert.equal(f.env.u8(shadow.pointer+0x120n),rule.source_bound);assert.equal(f.p(shadow.pointer+0x38n),0n);}
 assert.equal(f.sent.at(-1).notice_queued_verified,true);assert.equal(f.sent.at(-1).caption_verified,false);assert.equal(f.sent.at(-1).live_screen_verified,false);
 assert.equal(f.instance.tick().already_ready,true);assert.equal(f.counts().appends,4);
});
test('main-thread revoke destructs actual own tail using current buffer; allocations remain pinned',()=>{const f=fixture();f.instance.receive(f.context);assert(f.instance.tick().ready);const currentBegin=f.p(f.node+0x20n),pinned=f.counts().pinned;
 assert.equal(f.counts().heaps,1);f.instance.receive(null);assert.equal(f.instance.tick().ready,false);
 assert.equal(f.counts().destroyed,4);assert.equal(f.counts().heaps,0);assert.equal(f.counts().pinned,pinned);
 assert.equal(f.p(f.node+0x28n),currentBegin+13n*32n);assert.equal(f.p(f.node+0x20n),currentBegin);f.originals();
});
test('partial native append error restores 13 and never publishes success',()=>{const f=fixture({failAppend:3});f.instance.receive(f.context);assert.equal(f.instance.tick().ready,false);
 assert.equal(Number((f.p(f.node+0x28n)-f.p(f.node+0x20n))/32n),13);assert.equal(f.counts().destroyed,2);assert(!f.sent.some(v=>v.ok));f.originals();});
test('bad build bytes or wrong current shop prevents any native call',()=>{const f=fixture();f.w8(f.at(U.ABI.append.va),0);f.instance.receive(f.context);assert.equal(f.instance.tick().ready,false);assert.equal(f.calls.length,0);
 const g=fixture();g.w32(g.m+0x127a8n,4063);g.instance.receive(g.context);assert.equal(g.instance.tick().ready,false);assert.equal(g.calls.length,0);});
test('explicit pending-open scope prepares cache first but lookup waits for actual current shop3023',()=>{
 const f=fixture();f.w32(f.m+0x127a8n,4063);f.instance.receive({...f.context,prepare_open:true});
 const result=f.instance.tick();assert.equal(result.ready,true,JSON.stringify(result));assert.equal(f.counts().appends,4);
 const source=f.originalRows.get(2225).pointer;
 assert.equal(f.instance.lookup(2225,'0x'+source.toString(16),0x191b754),null);
 f.w32(f.m+0x127a8n,3023);
 assert(f.instance.lookup(2225,'0x'+source.toString(16),0x191b754));f.originals();
 const bad=fixture();bad.w32(bad.m+0x127a8n,4063);bad.instance.receive({...bad.context,prepare_open:'true'});
 assert.equal(bad.instance.tick().ready,false);assert.equal(bad.counts().appends,0);
});
test('unacknowledged or expired scope never appends',()=>{for(const patch of[{notice_queued_verified:false},{caption_verified:true},{actor:'1'},{expires_at_ms:12001}]){
 const f=fixture();f.instance.receive({...f.context,...patch});assert.equal(f.instance.tick().ready,false);assert.equal(f.counts().appends,0);}
 const g=fixture();g.instance.receive(g.context);g.advance(2000);assert.equal(g.instance.tick().ready,false);assert.equal(g.counts().appends,0);});
test('closed shop cleanup allowed; off-thread native calls forbidden',()=>{const f=fixture();f.instance.receive(f.context);assert(f.instance.tick().ready);f.w32(f.m+0x127a8n,0);f.instance.receive(null);assert.equal(f.instance.tick().ready,false);assert.equal(f.counts().destroyed,4);
 const g=fixture();g.instance.receive(g.context);assert(g.instance.tick().ready);const n=g.calls.length;g.main(2);assert.equal(g.instance.tick().ready,false);assert.equal(g.calls.length,n);});
test('source mismatch and foreign caller never permit override',()=>{const f=fixture();f.instance.receive(f.context);assert(f.instance.tick().ready);const src=f.originalRows.get(2225).pointer;
 assert.equal(f.instance.lookup(2225,'0x'+src.toString(16),0x1234),null);f.w32(src+0x14n,80);assert.equal(f.instance.lookup(2225,'0x'+src.toString(16),0x191b754),null);assert.equal(f.instance.tick().ready,false);});
test('close reopen succeeds with bounded active metadata and permanent allocation pins',()=>{const f=fixture();f.instance.receive(f.context);assert(f.instance.tick().ready);const pinned=f.counts().pinned;
 f.instance.receive(null);assert.equal(f.instance.lookup(2225,'0x'+f.originalRows.get(2225).pointer.toString(16),0x191b754),null);
 assert.equal(f.instance.tick().ready,false);f.instance.receive({...f.context,revision:'c'.repeat(64)});assert(f.instance.tick().ready);
 assert.equal(f.counts().appends,8);assert.equal(f.counts().destroyed,4);assert(f.counts().pinned>pinned);f.originals();});
test('new role revokes only previous exact tail then can initialize its own scope',()=>{const f=fixture();f.instance.receive(f.context);assert(f.instance.tick().ready);
 f.wp(f.player+0x508n,281475032260660n);f.instance.receive({...f.context,actor:'281475032260660',revision:'d'.repeat(64)});assert(f.instance.tick().ready);
 assert.equal(f.counts().destroyed,4);assert.equal(f.counts().appends,8);f.originals();});
test('identity tool domain requires actual2B0; normal getter never supplies tool fallback',()=>{const f=fixture();f.w32(f.toolRows.get(4022002),123);f.instance.receive(f.context);
 assert.equal(f.instance.tick().ready,false);assert.equal(f.counts().appends,0);assert(!f.calls.some(c=>c.name==='itemTemplate'&&c.args[1]===4022002));
 const g=fixture();g.wp(g.toolRows.get(4024004)+8n,0n);g.instance.receive(g.context);assert.equal(g.instance.tick().ready,false);assert.equal(g.counts().appends,0);});
test('changed destructor bytes pins own tail rather than calling untrusted FFI',()=>{const f=fixture();f.instance.receive(f.context);assert(f.instance.tick().ready);f.w8(f.at(U.ABI.entryDestroy.va),0);
 f.instance.receive(null);assert.equal(f.instance.tick().ready,false);assert.equal(f.counts().destroyed,0);assert.equal(f.instance.status().phase,'poisoned');});
function makeFridaModel(f,{deferredPatch=false}={}){
 const vm=require('node:vm'),receivers=new Map();let hook=null,nativeFunctionConstructed=0,pendingPatch=null,flushes=0;
 class Pointer{constructor(v){this.v=v instanceof Pointer?v.v:BigInt(v);}add(v){return new Pointer(this.v+BigInt(v));}sub(v){return new Pointer(this.v-new Pointer(v).v);}equals(p){return this.v===new Pointer(p).v;}
  toString(){return '0x'+this.v.toString(16);}toInt32(){return Number(BigInt.asIntN(32,this.v));}toUInt32(){return Number(BigInt.asUintN(32,this.v));}
  readPointer(){return new Pointer(f.env.p(this.v));}readU32(){return f.env.u32(this.v);}readS32(){return f.env.s32(this.v);}readU8(){return f.env.u8(this.v);}
  readByteArray(n){return f.env.buffer(this.v,n);}readUtf8String(n){return f.env.utf8(this.v,n);}writePointer(v){f.env.wp(this.v,new Pointer(v).v);}writeU32(v){f.env.w32(this.v,v);}writeU8(v){f.env.w8(this.v,v);}replace(v){this.v=new Pointer(v).v;}}
 const functions=new Map(Object.entries(U.ABI).filter(([,s])=>s?.va).map(([name,s])=>[f.at(s.va).toString(),{name,s}]));
 const sandbox={ArrayBuffer,DataView,Uint8Array,BigInt,Map,Set,JSON,Date:{now:f.env.now},__offlineSupplyUiCandidate:U,__offlineSupplyUiCache:C,
  Process:{getModuleByName:()=>({base:new Pointer(f.env.base)}),getCurrentThreadId:f.env.threadID},ptr:v=>new Pointer(v),
  NativeFunction:function(address){nativeFunctionConstructed++;const item=functions.get(address.v.toString());assert(item);return (...args)=>{const result=f.env.call(item.name,args.map(v=>v instanceof Pointer?v.v:v));return item.s.returns==='pointer'?new Pointer(result):result;};},
  Memory:{alloc:n=>new Pointer(f.env.alloc(n)),copy:(a,b,n)=>f.env.copy(a.v,b.v,n)},
  Interceptor:{attach:(address,callbacks)=>{const old=f.read(address.v,16),apply=()=>f.write(address.v,Buffer.alloc(16,0xcc));if(deferredPatch)pendingPatch=apply;else apply();hook=callbacks;return{detach:()=>{pendingPatch=null;f.write(address.v,old);}};},flush:()=>{flushes++;if(pendingPatch){pendingPatch();pendingPatch=null;}}},
  recv:(kind,handler)=>{receivers.set(kind,handler);},send:v=>f.sent.push(v)};
 sandbox.globalThis=sandbox;vm.createContext(sandbox);vm.runInContext(fs.readFileSync(path.resolve(__dirname,'../../identity_supply_ui_native.js'),'utf8'),sandbox);
 return {sandbox,receivers,Pointer,get hook(){return hook;},get nativeFunctionConstructed(){return nativeFunctionConstructed;},get flushes(){return flushes;}};
}
test('installer commits deferred interceptor patch before retaining its owned byte stamp',()=>{
 const f=fixture(),model=makeFridaModel(f,{deferredPatch:true}),{sandbox,receivers}=model;
 assert.equal(sandbox.__offlineInstallIdentitySupplyUi({enabled:true,exe_sha256:N.EXE_SHA}).ok,true);
 assert.equal(model.flushes,1);assert.equal(f.env.hex(f.at(U.ABI.lookup.va),16),'cc'.repeat(16));
 receivers.get('identity_supply_ui_context')({payload:f.context});
 const ready=sandbox.__offlineIdentitySupplyUiTick();assert.equal(ready.ready,true,JSON.stringify(ready));
 f.w8(f.at(U.ABI.lookup.va),0x90);assert.equal(sandbox.__offlineIdentitySupplyUiTick().ready,false);
});
test('explicit Frida installer owns detour stamp and narrow hook survives patched entry',()=>{
 const f=fixture(),model=makeFridaModel(f),{sandbox,receivers,Pointer}=model;
 const install=sandbox.__offlineInstallIdentitySupplyUi({enabled:true,exe_sha256:N.EXE_SHA});assert.equal(install.ok,true);const hook=model.hook;assert(hook);
 assert.equal(f.env.hex(f.at(U.ABI.lookup.va),16),'cc'.repeat(16));receivers.get('identity_supply_ui_context')({payload:f.context});
 const ready=sandbox.__offlineIdentitySupplyUiTick();assert.equal(ready.ready,true,JSON.stringify(ready));
 const source=f.originalRows.get(2225).pointer,value=new Pointer(source),frame={returnAddress:new Pointer(f.at(0x191b754))};
 hook.onEnter.call(frame,[new Pointer(0x23000000n),new Pointer(2225)]);hook.onLeave.call(frame,value);assert.notEqual(value.v,source);assert.equal(f.u32(value.v+0x10n),1);
 const wrong=new Pointer(source),otherFrame={returnAddress:new Pointer(f.at(0x1234))};hook.onEnter.call(otherFrame,[new Pointer(0x23000000n),new Pointer(2225)]);hook.onLeave.call(otherFrame,wrong);assert.equal(wrong.v,source);
 f.w8(f.at(U.ABI.lookup.va),0x90);assert.equal(sandbox.__offlineIdentitySupplyUiTick().ready,false);assert.equal(f.counts().destroyed,4);f.originals();
});
test('packed same-build startup reports all seven guards and installs/calls nothing',()=>{
 const f=fixture();for(const [name,packed]of Object.entries(N.PACKED_DISK_GUARDS))f.write(f.at(U.ABI[name].va),Buffer.from(packed,'hex'));
 const model=makeFridaModel(f),result=model.sandbox.__offlineInstallIdentitySupplyUi({enabled:true,exe_sha256:N.EXE_SHA});
 assert.equal(result.ok,false);assert.equal(result.reason,'original_byte_guard');assert.equal(result.site,'lookup');assert.equal(result.guard_diagnostics.length,7);
 assert(result.guard_diagnostics.every(row=>row.classification==='matches_same_executable_packed_disk'&&row.known_packed===true&&row.expected===U.ABI[row.site].guard&&row.observed===N.PACKED_DISK_GUARDS[row.site]&&row.bytes===16));
 assert.equal(model.hook,null);assert.equal(model.nativeFunctionConstructed,0);assert.equal(f.calls.length,0);
 // Retry never accepts packed bytes. Only replacement by the exact retained
 // original bytes allows construction/attach on a later owner-controlled tick.
 for(const spec of Object.values(U.ABI))if(spec?.va)f.write(f.at(spec.va),Buffer.from(spec.guard,'hex'));
 const retry=model.sandbox.__offlineInstallIdentitySupplyUi({enabled:true,exe_sha256:N.EXE_SHA});assert.equal(retry.ok,true);
 assert.equal(model.nativeFunctionConstructed,7);assert(model.hook);assert.equal(f.calls.length,0);
});
test('unknown JMP is reported verbatim and never becomes alternate allowed guard',()=>{
 const f=fixture(),unknown='e900000000'+'90'.repeat(11);f.write(f.at(U.ABI.lookup.va),Buffer.from(unknown,'hex'));
 const model=makeFridaModel(f),result=model.sandbox.__offlineInstallIdentitySupplyUi({enabled:true,exe_sha256:N.EXE_SHA});
 assert.equal(result.ok,false);assert.equal(result.observed,unknown);assert.equal(result.guard_diagnostics[0].classification,'unrecognized_code');assert.equal(result.guard_diagnostics[0].known_packed,false);
 assert.equal(result.expected,U.ABI.lookup.guard);assert.equal(model.hook,null);assert.equal(model.nativeFunctionConstructed,0);
});
process.stdout.write(tests+' native adapter memory-model tests passed; no Frida/live verification\n');
