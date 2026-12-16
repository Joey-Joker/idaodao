// Fixed candidate only. Explicit installer, no auto-install or background calls.
// All mutation/FFI lives in the existing owned main-UI tick. No source-row writes.
(() => {'use strict';
 const EXE_SHA='e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063';
 // Diagnostic provenance only. These are same-SHA PACKED disk bytes, never an
 // alternate allowed native guard and never valid for calling/installing FFI.
 const PACKED_DISK_GUARDS=Object.freeze({
  lookup:'29192326e346aeda74a5c372d903104b',append:'70b73b755c111f754dd7fc0abff05ef3',
  entryCopy:'50cbbf27bf1eb24818c12faca54e4b94',entryDestroy:'0012775895fcc16f58c558bd4fb7bdf1',
  itemTemplate:'59c9d714525506d0a475ae8168108841',refreshFilter:'096e2976e59f6def548f1598b4d38d9a',
  refreshSort:'e862c98cf0e21f7c3ddf0614a0b1fb6a'});
 const SOURCE_NAMES=Object.freeze({2225:'高级镖旗',3623:'中级矢袋王屋',3654:'高级洛阳铲',4022:'竹竿'});
 const h=p=>'0x'+p.toString(16),B=BigInt,copy=v=>JSON.parse(JSON.stringify(v));
 function inspectOriginalGuards(env,U){const rows=[];
  for(const [site,spec]of Object.entries(U.ABI)){if(!spec?.va||!spec.guard)continue;
   const row={site,site_va:spec.va,bytes:spec.guard.length/2,expected:spec.guard,observed:null,known_packed:false,classification:'read_failed'};
   try{row.observed=env.hex(env.base+B(spec.va-0x400000),row.bytes);
    if(typeof row.observed!=='string'||row.observed.length!==row.expected.length||!/^[0-9a-f]+$/.test(row.observed)){row.observed=String(row.observed).slice(0,32);throw Error('invalid bounded byte read');}
    row.known_packed=row.observed===PACKED_DISK_GUARDS[site];
    row.classification=row.observed===row.expected?'matches_saved_original':row.observed===PACKED_DISK_GUARDS[site]?'matches_same_executable_packed_disk':'unrecognized_code';
   }catch(error){row.error=String(error).slice(0,128);}rows.push(row);
  }return rows;
 }
 function makeAdapter(env,U,C){
  let context=null,pending=undefined,thread=null,lastSnapshot=null,sourceCohort=null,sources=new Map(),ready=false,lastResult='';
  const pinned=[],shadows=[],MAX_PINNED=16*1024*1024;let pinnedBytes=0;
  const at=v=>env.base+B(v-0x400000);
  const allocate=n=>{if(pinnedBytes+n>MAX_PINNED)throw Error('pinned scratch budget exhausted');const p=env.alloc(n);pinned.push(p);pinnedBytes+=n;return p;};
  const assertThread=()=>{if(thread===null||env.threadID()!==thread)throw Error('owned main UI thread required');};
  const call=(name,args)=>{assertThread();const spec=U.ABI[name];if(!spec?.va||env.hex(at(spec.va),spec.guard.length/2)!==spec.guard)throw Error('call byte guard '+name);return env.call(name,args);};
  function owner(scope,shop=true){try{
   if(!scope||typeof scope.actor!=='string'||typeof scope.scene!=='string'||typeof scope.npc!=='string')return null;
   const world=env.p(at(0x6ee5058));if(!world||env.u32(at(0x67ef9e4))!==scope.map_id)return null;
   const player=env.p(world+0x130n);if(!player||env.p(player)!==at(0x54aee18)||env.u8(player+0xe91n)!==0||env.p(player+0x508n).toString()!==scope.actor)return null;
   const manager=env.p(at(0x67f0db8));if(!manager||(shop&&env.u32(manager+0x127a8n)!==3023))return null;
   return {world,player,manager};
  }catch(_){return null;}}
  function sameCohort(s,scope,shop=true){try{
   // Forward access requires the current trusted owner. Cleanup only needs the
   // same process/world/table/cache cohort and exact own tail; role may change.
   const o=shop?owner(scope,scope?.prepare_open!==true):{world:env.p(at(0x6ee5058)),manager:env.p(at(0x67f0db8))};
   if(!o||!o.world||!o.manager||h(o.world)!==s.world||h(o.manager)!==s.manager||env.u32(B(s.node))!==3023)return false;
   const parts=s.cohort.split(':'); // hex pointers contain no colon.
   if(env.p(o.world+0x550n)!==B(parts[1])||env.p(o.world+0x558n)!==B(s.source_table)||env.p(o.manager+0x10n)!==B(parts[7]))return false;
   const t=B(s.source_table),table=s.source_vector,ord=s.ordinal_vector;
   if(['begin','end','cap'].some((k,i)=>env.p(t+0x78n+B(i*8))!==B(table[k])||env.p(o.manager+0x12928n+B(i*8))!==B(ord[k])))return false;
   if(env.u32(o.manager+0x18n)!==s.bucket_count)return false;
   let node=env.p(B(parts[7])+B(s.bucket_index*8)),limit=0;const seen=new Set(),sentinel=env.p(B(parts[7])+B(s.bucket_count*8));
   while(node&&node!==sentinel&&limit++<4096){if(seen.has(h(node)))return false;seen.add(h(node));if(node===B(s.node))return true;node=env.p(node+0x50n);}
   return false;
  }catch(_){return false;}}
  function ensureSources(snapshot){
   if(sourceCohort===snapshot.cohort&&sources.size===4)return;
   const begin=B(snapshot.source_vector.begin),end=B(snapshot.source_vector.end),header=env.hex(B(snapshot.source_table)+0x78n,24);
   const data=env.buffer(begin,Number(end-begin));if(!(data instanceof ArrayBuffer)||data.byteLength!==Number(end-begin))throw Error('shelf scan read');
   const view=new DataView(data),found=new Map();
   for(let offset=0;offset<data.byteLength;offset+=0x2a0){const id=view.getUint32(offset,true),rule=U.RULES.find(r=>r.shelf_id===id);if(!rule)continue;
    if(found.has(id)||view.getUint32(offset+4,true)!==rule.template_id)throw Error('source scan duplicate/template');found.set(id,begin+B(offset));}
   if(found.size!==4||env.hex(B(snapshot.source_table)+0x78n,24)!==header||!sameCohort(snapshot,context))throw Error('source scan changed');
   sources=found;sourceCohort=snapshot.cohort;
  }
  function vector(a,max=64){const raw=env.hex(a,24),p=env.p(a),end=env.p(a+8n),cap=env.p(a+16n);
   if(end<p||cap<end||(end-p)%4n||cap-p>B(max*4))throw Error('source vector bounds');const out=[];
   for(let n=p;n<end;n+=4n)out.push(env.s32(n));if(env.hex(a,24)!==raw)throw Error('source vector changed');return out;}
  function sso(a){const flag=env.u8(a+15n),n=flag&128?env.u32(a+8n):15-flag;if(n<0||n>256)throw Error('source SSO bound');return env.utf8(flag&128?env.p(a):a,n);}
  function emptyText(a){const p=env.p(a);return p!==0n&&env.u8(p)===0;}
  function templateName(rule){
   const table=env.p(B(lastSnapshot.world)+B(rule.template_source_table));if(!table)throw Error('original typed item table absent');
   if(rule.template_source_table===0x230){const row=call('itemTemplate',[table,rule.template_id]);
    if(!row||env.u32(row)!==rule.template_id)throw Error('original normal template absent');return env.cstring(env.p(row+8n),256);}
   if(rule.template_source_table!==0x2b0)throw Error('unknown template domain');
   const header=env.hex(table+0x78n,24),begin=env.p(table+0x78n),end=env.p(table+0x80n),cap=env.p(table+0x88n);
   if(begin<0x10000n||end-begin!==39n*0x6e8n||cap<end||cap-begin>128n*0x6e8n)throw Error('original identity tool table39 bounds');
   let name=null;for(let row=begin;row<end;row+=0x6e8n){if(env.u32(row)!==rule.template_id)continue;if(name!==null)throw Error('duplicate identity tool');name=env.cstring(env.p(row+8n),256);}
   if(name===null||env.hex(table+0x78n,24)!==header||env.p(B(lastSnapshot.world)+0x2b0n)!==table)throw Error('original identity tool absent/changed');return name;
  }
  const adapter={
   mainThread:()=>thread!==null&&thread===env.threadID(),
   current:()=>{const o=owner(context,context?.prepare_open!==true);if(!o||!lastSnapshot||!sameCohort(lastSnapshot,context))return null;
    return {...context,alive:true,ready:true,cohort:lastSnapshot.cohort};},
   guardABI:abi=>{for(const item of Object.values(abi)){if(!item?.va||!item.guard)continue;
    if(item.va===abi.lookup.va&&typeof env.lookupOwnedGuard==='function'){if(env.lookupOwnedGuard()!==true)return false;}
    else if(env.hex(at(item.va),item.guard.length/2)!==item.guard)return false;}return true;},
   readSource:id=>{
    if(!lastSnapshot||!sameCohort(lastSnapshot,context))throw Error('source cohort');
    const row=sources.get(id),rule=U.RULES.find(r=>r.shelf_id===id);if(!row||!rule)throw Error('unscanned source');
    const raw=env.hex(row,0x2a0),other=[0x50,0x90].every(o=>env.s32(row+B(o))===0&&env.s32(row+B(o+4))===0&&vector(row+B(o+8)).length===0&&env.s32(row+B(o+0x20))===0&&vector(row+B(o+0x28)).length===0);
    const limited=[3623,3654].includes(id)?1:0;
    if(env.u32(row+8n)!==0||env.u32(row+12n)!==0||env.s32(row+0x128n)!==0||env.u8(row+0x12cn)!==0||
       env.s32(row+0x190n)!==limited||env.u8(row+0x194n)!==0||env.u8(row+0x1b8n)!==limited||vector(row+0x1d8n).length)throw Error('source original flags/pack');
    const name=sso(row+0x250n);if(name!==SOURCE_NAMES[id])throw Error('source original name mismatch');
    const value={shelf_id:env.u32(row),template_id:env.u32(row+4n),raw_source_sha:rule.raw_source_sha,source_id:h(row),pointer:row,
     money_type:env.s32(row+0x10n),cost_param1:env.s32(row+0x14n),cost_range:env.s32(row+0x30n),item_cost_ids:vector(row+0x38n),shop_ids:vector(row+0x208n),
     bound:env.u8(row+0x120n),pack_num:env.s32(row+0x1bcn),other_costs_empty:other,
     conditions_empty:emptyText(row+0xd8n)&&emptyText(row+0xe0n)&&env.s32(row+0xe8n)===0&&emptyText(row+0x108n),source_name:name};
    if(vector(row+0x18n).length||env.hex(row,0x2a0)!==raw)throw Error('source price vector/change');return value;
   },
   inspectCache:()=>{const allowed=shadows.map(s=>({pointer:s.pointer,shelf_id:s.shelf_id})),snapshot=C.readCache(env,env.base,{allowedShadows:allowed,requireCurrentShop:context?.prepare_open!==true});
    if(!owner(context,context?.prepare_open!==true)||!sameCohort(snapshot,context))throw Error('inspect scope');lastSnapshot={...snapshot,owner:copy(context)};return lastSnapshot;},
   prepareShadow:(source,rule)=>{
    assertThread();if(!owner(context,context?.prepare_open!==true)||!U.validSource(source,rule))throw Error('shadow original definition');
    if(templateName(rule)!==source.source_name)throw Error('original typed template name mismatch');
    const row=allocate(0x2a0),entry=allocate(32);env.copy(row,source.pointer,0x2a0);
    env.w32(row+0x10n,1);env.w32(row+0x14n,rule.price);env.w32(row+0x30n,0);
    for(const off of[0x38n,0x40n,0x48n])env.wp(row+off,0n);
    // Borrow source's proven SAME name SSO for input only. append deep-copies it.
    // Never destruct this borrowed scratch entry or any shadow row.
    env.copy(entry,source.pointer+0x250n,16);env.wp(entry+0x10n,row);env.w32(entry+0x18n,0);env.w32(entry+0x1cn,3023);
    const shadow={shelf_id:rule.shelf_id,source_id:source.source_id,shadow_id:h(row),pointer:row,entry,money_type:1,price:rule.price,cost_range:0,item_cost_ids:[]};shadows.push(shadow);return shadow;
   },
   append:(cache,shadow)=>{assertThread();if(!sameCohort(cache,cache.owner)||!owner(context,context?.prepare_open!==true))return false;call('append',[B(cache.member_header),shadow.entry]);return true;},
   refresh:cache=>{assertThread();if(!sameCohort(cache,cache.owner))return false;call('refreshFilter',[B(cache.shop_data),3023]);call('refreshSort',[B(cache.shop_data)]);return sameCohort(cache,cache.owner);},
   label:()=>context?.notice_queued_verified===true&&context.caption_verified===false,
   restoreOwnedTail:(cache,before,owned)=>{
    assertThread();if(!sameCohort(cache,cache.owner,false))return false;
    const current=C.readCache(env,env.base,{allowedShadows:shadows.map(s=>({pointer:s.pointer,shelf_id:s.shelf_id})),requireCurrentShop:false});
    if(current.cohort!==cache.cohort||current.members.length<before.length||current.members.length>before.length+owned.length)return false;
    const sig=r=>JSON.stringify([r.shelf_id,r.source_id,r.shop_id]);if(before.some((r,i)=>sig(r)!==sig(current.members[i])))return false;
    const tail=current.members.slice(before.length);if(tail.some((r,i)=>r.shelf_id!==owned[i].shelf_id||r.source_id!==owned[i].shadow_id||r.shop_id!==3023))return false;
    const header=B(current.member_header),begin=B(current.member_vector.begin),end=B(current.member_vector.end),cap=B(current.member_vector.cap);
    if(env.p(header)!==begin||env.p(header+8n)!==end||env.p(header+16n)!==cap)return false;
    for(let i=0;i<tail.length;i++){const entry=begin+B((before.length+i)*32);call('entryDestroy',[entry]);
     // The original destructor leaves a dead string header; reset dead storage.
     for(let j=0;j<32;j++)env.w8(entry+B(j),0);env.w8(entry+15n,15);}
    env.wp(header+8n,begin+B(before.length*32));
    call('refreshFilter',[B(current.shop_data),3023]);call('refreshSort',[B(current.shop_data)]);
    return env.p(header)===begin&&env.p(header+8n)===begin+B(before.length*32)&&env.p(header+16n)===cap;
   },
   referencesAny:owned=>{if(!lastSnapshot||!sameCohort(lastSnapshot,lastSnapshot.owner||context,false))return true;
    const s=C.readCache(env,env.base,{allowedShadows:shadows.map(v=>({pointer:v.pointer,shelf_id:v.shelf_id})),requireCurrentShop:false});
    if(s.members.some(r=>owned.some(v=>r.source_id===v.shadow_id)))return true;
    // All allocations stay pinned regardless. Refresh readback proves removal
    // from member cache; do not claim exhaustive tooltip reference discovery.
    return false;},
   release:owned=>{for(const row of owned){const index=shadows.indexOf(row);if(index>=0)shadows.splice(index,1);}},
   // Only active lookup metadata is removed. Every actual allocation is pinned.
  };
  const engine=U.createCandidate({adapter,clock:env.now,emit:()=>{}});
  function receive(value){if(value===null){engine.revoke();pending=null;return;}
   if(context&&['actor','scene','map_id','npc','shop_id'].some(k=>value?.[k]!==context[k]))engine.revoke();pending=copy(value);}
  function result(ok,reason){if(!context)return;reason=String(reason).slice(0,512);const key=context.revision+':'+context.issued_at_ms+':'+ok+':'+reason;if(key===lastResult)return;lastResult=key;
   env.send({kind:'identity_supply_ui_result',...copy(context),ok,shelf_ids:[2225,3623,3654,4022],notice_queued_verified:context.notice_queued_verified===true,caption_verified:false,live_screen_verified:false,reason});}
  function tick(){if(thread===null)thread=env.threadID();if(env.threadID()!==thread)return {ready:false,reason:'owned main UI thread required'};try{
   if(pending!==undefined){if(pending===null){engine.revoke();pending=undefined;}else{context=pending;pending=undefined;
     if(!adapter.guardABI(U.ABI))throw Error('original native byte guard');lastSnapshot=adapter.inspectCache();lastSnapshot.owner=copy(context);ensureSources(lastSnapshot);
     if(!engine.setContext(context))throw Error('trusted scope rejected');}}
   const state=engine.tick();ready=state.ready===true;result(ready,state.reason||'ready');return state;
  }catch(e){engine.revoke();ready=false;result(false,String(e));return {ready:false,reason:String(e)};}}
  return {adapter,engine,receive,tick,lookup:(id,source,returnVA,table=null)=>!owner(context,true)||table!==null&&(!lastSnapshot||table!==B(lastSnapshot.source_table))?null:engine.lookup(id,source,returnVA),status:()=>({...engine.status(),pinned_bytes:pinnedBytes,actual_native_verified:false})};
 }
 const api={EXE_SHA,SOURCE_NAMES,PACKED_DISK_GUARDS,inspectOriginalGuards,makeAdapter};if(typeof module!=='undefined'&&module.exports){module.exports=api;return;}
 let instance=null,handle=null;
 globalThis.__offlineInstallIdentitySupplyUi=options=>{if(instance)return {ok:true,already_installed:true};
  if(!options||Object.keys(options).sort().join(',')!=='enabled,exe_sha256'||options.enabled!==true||options.exe_sha256!==EXE_SHA)return {ok:false,reason:'explicit fixed build enable required'};
  const U=globalThis.__offlineSupplyUiCandidate,C=globalThis.__offlineSupplyUiCache;if(!U||!C)return {ok:false,reason:'candidate/cache helpers required'};
  let base;try{base=Process.getModuleByName('WuXia_Client_dx12.exe').base;}catch(error){return {ok:false,reason:'module_unavailable',error:String(error).slice(0,128),guard_diagnostics:[]};}
  const big=p=>B(p.toString()),P=p=>ptr(h(p)),at=v=>base.add(v-0x400000),functions={},nativeAllocations=[];let lookupStamp=null;
  const env={base:big(base),p:a=>big(P(a).readPointer()),u32:a=>P(a).readU32(),s32:a=>P(a).readS32(),u8:a=>P(a).readU8(),
   hex:(a,n)=>Array.from(new Uint8Array(P(a).readByteArray(n)),v=>v.toString(16).padStart(2,'0')).join(''),buffer:(a,n)=>P(a).readByteArray(n),
   utf8:(a,n)=>P(a).readUtf8String(n),cstring:(a,max)=>{let n=0;for(;n<max;n++)if(P(a+B(n)).readU8()===0)break;if(n===max)throw Error('cstring bound');return P(a).readUtf8String(n);},
   alloc:n=>{const pointer=Memory.alloc(n);nativeAllocations.push(pointer);return big(pointer);},copy:(a,b,n)=>Memory.copy(P(a),P(b),n),wp:(a,v)=>P(a).writePointer(P(v)),w32:(a,v)=>P(a).writeU32(v),w8:(a,v)=>P(a).writeU8(v),
   threadID:()=>Process.getCurrentThreadId(),now:()=>Date.now(),send:v=>send(v),lookupOwnedGuard:()=>handle!==null&&lookupStamp!==null&&env.hex(big(at(U.ABI.lookup.va)),lookupStamp.length/2)===lookupStamp,
   call:(name,args)=>{const spec=U.ABI[name],out=functions[name](...args.map((v,i)=>spec.args[i]==='pointer'?P(v):v));return spec.returns==='pointer'?big(out):out;}};
  const diagnostics=inspectOriginalGuards(env,U),firstFailure=diagnostics.find(row=>row.classification!=='matches_saved_original');
  if(firstFailure)return {ok:false,reason:'original_byte_guard',site:firstFailure.site,site_va:firstFailure.site_va,
   expected:firstFailure.expected,observed:firstFailure.observed,guard_diagnostics:diagnostics,actual_native_verified:false};
  try{for(const [name,spec]of Object.entries(U.ABI)){if(!spec?.va)continue;
    functions[name]=new NativeFunction(at(spec.va),spec.returns,spec.args,'win64');}
   instance=makeAdapter(env,U,C);handle=Interceptor.attach(at(U.ABI.lookup.va),{onEnter(args){this.supplyID=args[1].toInt32();this.supplyTable=big(args[0]);this.supplyReturn=U.CALLERS.find(v=>this.returnAddress.equals(at(v)))||0;},onLeave(value){try{
    const replacement=instance.lookup(this.supplyID,h(big(value)),this.supplyReturn,this.supplyTable);if(replacement)value.replace(P(replacement.pointer));}catch(_){}}});
   // Frida defers interceptor code patches until the current JS transaction
   // exits. Flush OUR attach before pinning its bytes; otherwise this records
   // the original entry and rejects our own committed detour on the next tick.
   Interceptor.flush();
   lookupStamp=env.hex(big(at(U.ABI.lookup.va)),U.ABI.lookup.guard.length/2);
   const arm=()=>recv('identity_supply_ui_context',message=>{try{instance.receive(message.payload);}catch(_){instance.receive(null);}arm();});arm();
   globalThis.__offlineIdentitySupplyUiTick=()=>instance.tick();return {ok:true,installed:true,guard_diagnostics:diagnostics,actual_native_verified:false};
  }catch(e){try{handle?.detach();}catch(_){}handle=null;instance=null;return {ok:false,reason:String(e).slice(0,512),guard_diagnostics:inspectOriginalGuards(env,U)};}
 };
})();
