// Candidate only: no auto-install, Interceptor, NativeFunction or native write.
// The reviewed owned main-UI adapter must implement the fixed ABI contract.
(() => {
 'use strict';
 const SHOP=3023,LABEL='本地银两补给',POLICY='offline-original-silver-supplies3023-ui-v1';
 const RULES=Object.freeze([
  {shelf_id:2225,template_id:10301022,template_source_table:0x230,price:5000,daily:10,source_bound:1,source_money:7,source_price:40,source_range:0,item_cost_ids:[2100103],shop_ids:[],raw_source_sha:'2a942ca6a88937da2a84a9b77ee9bd64ad563f27b937e0ace392239dc1eb950c'},
  {shelf_id:3623,template_id:4022002,template_source_table:0x2b0,price:1455,daily:8,source_bound:1,source_money:1,source_price:1455,source_range:162,item_cost_ids:[],shop_ids:[],raw_source_sha:'fdd70cd0e9f2bbf9f25eba109c3ad85aadb0702f09680a7aa4397e288ae57433'},
  {shelf_id:3654,template_id:2100123,template_source_table:0x230,price:5819,daily:20,source_bound:1,source_money:1,source_price:5819,source_range:647,item_cost_ids:[],shop_ids:[],raw_source_sha:'ce5e46424dff13c3aeb587544fab83a6c29ed2075315e2d651f4dc8375dfdb52'},
  {shelf_id:4022,template_id:4024004,template_source_table:0x2b0,price:5000,daily:1,source_bound:0,source_money:1,source_price:5000,source_range:0,item_cost_ids:[],shop_ids:[4042,4309],raw_source_sha:'16491ecf95fa50fe3754b80ae6bd76b61e9d690a3e5fa32bc5b04d582041a1fc'},
 ].map(r=>Object.freeze({...r,item_cost_ids:Object.freeze(r.item_cost_ids),shop_ids:Object.freeze(r.shop_ids)})));
 const ABI=Object.freeze({
  lookup:{va:0x4c5b420,guard:'8954241048894c24084883ec38488b44',args:['pointer','int'],returns:'pointer'},
  append:{va:0x32f3000,guard:'405741544155415641574883ec3048c7',args:['pointer','pointer'],returns:'void'},
  entryCopy:{va:0x32d86b0,guard:'48895c2408574883ec2033c0488bf948',args:['pointer','pointer'],returns:'pointer'},
  entryDestroy:{va:0x32d76e0,guard:'40534883ec3048c7442420feffffff48',args:['pointer'],returns:'void'},
  itemTemplate:{va:0x4b4bec0,guard:'8954241048894c24084883ec38488b44',args:['pointer','int'],returns:'pointer'},
  refreshFilter:{va:0x32d7860,guard:'8954241048894c240855535657415441',args:['pointer','int'],returns:'void'},
  refreshSort:{va:0x32d8c20,guard:'488bc45741544155415641574883ec50',args:['pointer'],returns:'void'},
  source_table:0x558,source_stride:0x2a0,members_offset:0x18,entry_stride:0x20,
  member_source_offset:0x10,member_uid_offset:0x18,member_shop_offset:0x1c,
  caption_consumer:null, // Actual visible caption ABI remains unverified.
  notice:{opcode:0x1343,type:28,channel:26,consumer:0x2754370},
 });
 const CALLERS=Object.freeze([0x191b754,0x196ffb7,0x196ffef,0x1e3d78e,0x32d7531]);
 const sameArray=(a,b)=>Array.isArray(a)&&Array.isArray(b)&&a.length===b.length&&a.every((v,i)=>v===b[i]);
 const decimal=v=>typeof v==='string'&&/^[1-9][0-9]{0,19}$/.test(v)&&BigInt(v)<2n**64n;
 const copy=v=>JSON.parse(JSON.stringify(v));
 function validContext(v,current,now){
  try{const preparing=Object.prototype.hasOwnProperty.call(v||{},'prepare_open');return !!(v&&current&&Object.keys(v).sort().join(',')===('actor,caption_verified,expires_at_ms,issued_at_ms,map_id,notice_queued_verified,npc,'+(preparing?'prepare_open,':'')+'revision,scene,shop_id')&&
   (!preparing||typeof v.prepare_open==='boolean')&&
   v.notice_queued_verified===true&&v.caption_verified===false&&
   decimal(v.actor)&&decimal(v.npc)&&typeof v.scene==='string'&&/^[a-f0-9]{32}$/.test(v.scene)&&
   Number.isSafeInteger(v.map_id)&&v.map_id>0&&v.map_id<2**32&&v.shop_id===SHOP&&
   typeof v.revision==='string'&&/^[a-f0-9]{64}$/.test(v.revision)&&
   Number.isSafeInteger(v.issued_at_ms)&&Number.isSafeInteger(v.expires_at_ms)&&v.expires_at_ms===v.issued_at_ms+2000&&now>=v.issued_at_ms-250&&now<v.expires_at_ms&&
   current.alive===true&&current.ready===true&&typeof current.cohort==='string'&&current.cohort.length>0&&current.cohort.length<=512&&
   ['actor','scene','map_id','npc','shop_id'].every(k=>v[k]===current[k]));}catch(_){return false;}
 }
 function validSource(s,r){return !!(s&&s.shelf_id===r.shelf_id&&s.template_id===r.template_id&&
  s.raw_source_sha===r.raw_source_sha&&s.money_type===r.source_money&&s.cost_param1===r.source_price&&s.cost_range===r.source_range&&
  sameArray(s.item_cost_ids,r.item_cost_ids)&&sameArray(s.shop_ids,r.shop_ids)&&
  s.bound===r.source_bound&&s.pack_num===1&&s.other_costs_empty===true&&s.conditions_empty===true&&
  typeof s.source_id==='string'&&s.source_id.length>0&&s.source_id.length<=128);}
 const signature=m=>JSON.stringify(m.map(v=>[v.shelf_id,v.source_id,v.shop_id]));

 function createCandidate({adapter,clock=Date.now,emit=()=>{}}){
  const required=['current','mainThread','guardABI','readSource','inspectCache','prepareShadow','append','refresh','label',
   'restoreOwnedTail','referencesAny','release'];
  if(!adapter||required.some(k=>typeof adapter[k]!=='function'))throw Error('complete reviewed supply UI adapter required');
  let context=null,active=null,phase='idle',pendingCleanup=false;const pinned=[];
  const event=(reason,extra={})=>{try{emit({kind:'identity_supply_ui_candidate',reason,phase,policy:POLICY,...extra});}catch(_){}};
  const current=()=>{try{return adapter.current();}catch(_){return null;}};
  const authorized=()=>validContext(context,current(),clock());
  function revoke(){context=null;pendingCleanup=!!active;phase=active?'revoked':'idle';}
  function setContext(v){
   if(v===null){revoke();return true;}
   if(!validContext(v,current(),clock())){revoke();event('context_rejected');return false;}
   if(active&&['actor','scene','map_id','npc','shop_id'].some(k=>v[k]!==active.owner[k]))pendingCleanup=true;
   context=copy(v);return true;
  }
  function cleanup(){
   if(!active)return true;
   // The adapter must refuse changed cohorts/tails. Never free a still-referenced
   // shadow. No controller path invokes a whole-shop clear or arbitrary erase.
   try{
    if(adapter.restoreOwnedTail(active.cache,active.before,active.shadows)!==true){phase='poisoned';event('restore_fence_rejected');return false;}
    if(adapter.referencesAny(active.shadows)!==false){phase='poisoned';event('shadow_still_referenced');return false;}
    adapter.release(active.shadows);const index=pinned.indexOf(active);if(index>=0)pinned.splice(index,1);
    active=null;pendingCleanup=false;phase='idle';return true;
   }catch(e){phase='poisoned';event('restore_failed',{error:String(e)});return false;}
  }
  function tick(){
   try{if(adapter.mainThread()!==true)return {ready:false,reason:'owned_main_ui_thread_required'};}
   catch(e){event('main_thread_probe_failed',{error:String(e)});return {ready:false,reason:'owned_main_ui_thread_required'};}
   if(!authorized())pendingCleanup=!!active;
   if(pendingCleanup&&!cleanup())return {ready:false,reason:'cleanup_required'};
   if(!authorized())return {ready:false,reason:'scope_unavailable'};
   const scope=current();
   if(!validContext(context,scope,clock())){pendingCleanup=!!active;phase=active?'revoked':'idle';return {ready:false,reason:'scope_changed_during_probe'};}
   if(active&&active.cohort!==scope.cohort){pendingCleanup=true;phase='revoked';return {ready:false,reason:'cohort_changed'};}
   if(active&&phase==='ready'){
    try{if(adapter.guardABI(ABI)!==true||RULES.some((r,i)=>{const source=adapter.readSource(r.shelf_id);return !validSource(source,r)||source.source_id!==active.shadows[i].source_id;}))throw Error('source_changed');}
    catch(e){phase='revoked';pendingCleanup=true;event('ready_source_fence_lost',{error:String(e)});cleanup();return {ready:false,reason:'source_changed'};}
    return {ready:true,already_ready:true,label:LABEL,notice_queued_verified:true,caption_verified:false,live_screen_verified:false};
   }
   if(phase==='poisoned'||pinned.length>=16)return {ready:false,reason:'unresolved_pinned_cohort'};
   let transaction=null;
   try{
    if(adapter.guardABI(ABI)!==true)throw Error('native_byte_guard');
    const sources=RULES.map(r=>adapter.readSource(r.shelf_id));
    if(sources.some((s,i)=>!validSource(s,RULES[i])))throw Error('original_source_mismatch');
    const cache=adapter.inspectCache(SHOP);
    if(!cache||cache.cohort!==scope.cohort||!Array.isArray(cache.members)||cache.members.length>1796||
       cache.members.some(m=>RULES.some(r=>r.shelf_id===m.shelf_id)))throw Error('original_membership_fence');
    const before=copy(cache.members),shadows=[];
    transaction={owner:copy(context),cohort:scope.cohort,cache,before,shadows};active=transaction;phase='preparing';
    for(let i=0;i<RULES.length;i++){
     const shadow=adapter.prepareShadow(sources[i],copy(RULES[i]),LABEL);
     if(!shadow||shadow.shelf_id!==RULES[i].shelf_id||shadow.source_id!==sources[i].source_id||
        shadow.money_type!==1||shadow.price!==RULES[i].price||shadow.cost_range!==0||!sameArray(shadow.item_cost_ids,[])||
        typeof shadow.shadow_id!=='string'||shadow.shadow_id===shadow.source_id)throw Error('invalid_borrowed_shadow');
     shadows.push(shadow);
    }
    for(let i=0;i<shadows.length;i++){
     if(!authorized()||current().cohort!==transaction.cohort)throw Error('scope_lost_before_append');
     if(adapter.append(cache,shadows[i],copy(RULES[i]))!==true)throw Error('native_append_failed');
     const check=adapter.inspectCache(SHOP);
     if(!check||check.cohort!==transaction.cohort||check.members.length!==before.length+i+1||
        signature(check.members.slice(0,before.length))!==signature(before)||
        !check.members.slice(before.length).every((m,j)=>m.shelf_id===RULES[j].shelf_id&&m.source_id===shadows[j].shadow_id&&m.shop_id===SHOP))throw Error('append_readback_failed');
    }
    phase='refreshing';
    if(adapter.refresh(cache,SHOP)!==true)throw Error('native_refresh_failed');
    // Label is the parent's same-scope/revision ACK after the original system
    // notice was queued. No visible caption or owning string is changed.
    if(adapter.label(cache,LABEL)!==true)throw Error('visible_local_label_unverified');
    if(!authorized()||current().cohort!==transaction.cohort)throw Error('scope_lost_after_refresh');
    phase='ready';event('candidate_ready',{label:LABEL,shelves:RULES.map(r=>r.shelf_id),notice_queued_verified:true,caption_verified:false,live_screen_verified:false});
    return {ready:true,label:LABEL,notice_queued_verified:true,caption_verified:false,live_screen_verified:false};
   }catch(e){
    phase='revoked';event('candidate_rejected',{error:String(e)});
    if(transaction){pendingCleanup=true;if(!cleanup()&&!pinned.includes(transaction))pinned.push(transaction);}
    return {ready:false,reason:String(e)};
   }
  }
  function lookup(shelfId,originalSourceId,returnVA){
   try{
   if(adapter.mainThread()!==true||!active||!['refreshing','ready'].includes(phase)||pendingCleanup||!authorized()||
      current().cohort!==active.cohort||!CALLERS.includes(returnVA))return null;
   const index=RULES.findIndex(r=>r.shelf_id===shelfId);if(index<0)return null;
   const shadow=active.shadows[index];
   if(!shadow||shadow.source_id!==originalSourceId)return null;
   if(!validSource(adapter.readSource(shelfId),RULES[index])){phase='revoked';pendingCleanup=true;event('lookup_source_fence_lost');return null;}
   return shadow;
   }catch(e){phase='revoked';pendingCleanup=!!active;event('lookup_failed',{error:String(e)});return null;}
  }
  return {setContext,revoke,tick,lookup,status:()=>({phase,active:!!active,pending_cleanup:pendingCleanup,pinned_cohorts:pinned.length,
   label:LABEL,policy:POLICY,notice_queued_verified:!!(active&&phase==='ready'&&context?.notice_queued_verified),caption_verified:false,live_screen_verified:false})};
 }
 const api={SHOP,LABEL,POLICY,RULES,ABI,CALLERS,validContext,validSource,createCandidate};
 if(typeof module!=='undefined'&&module.exports)module.exports=api;
 else globalThis.__offlineSupplyUiCandidate=api;
})();

// Pure bounded read helper. No Frida import, hook, allocation or native call.
// rd.p(addressBigInt)->BigInt; rd.u32(addressBigInt)->Number;
// rd.hex(addressBigInt,byteCount)->lowercase hex. Live wrappers belong to root.
(() => {'use strict';
 const FIXED=Object.freeze({image:0x400000,world:0x6ee5058,manager:0x67f0db8,shop:3023,
  shopTable:0x550,itemTable:0x558,itemVector:0x78,itemStride:0x2a0,
  currentShop:0x127a8,ordinalVector:0x12928,buckets:0x10,bucketCount:0x18,nodeCount:0x1c,
  nodeNext:0x50,nodeData:8,members:0x20,entryStride:0x20,memberSource:0x10,
  maxOrdinals:4096,maxBuckets:8192,maxNodes:4096,maxMembers:1800,maxBytes:1048576});
 const h=p=>'0x'+p.toString(16),addr=p=>typeof p==='bigint'&&p>=0x10000n&&p<0x800000000000n;
 function readCache(rd,moduleBase,{allowedShadows=[],requireCurrentShop=true}={}){
  if(!rd||!['p','u32','hex'].every(k=>typeof rd[k]==='function')||!addr(moduleBase))throw Error('typed cache reader required');
  if(!Array.isArray(allowedShadows)||allowedShadows.length>4||allowedShadows.some(s=>!s||![2225,3623,3654,4022].includes(s.shelf_id)||!addr(s.pointer)))throw Error('fixed shadow allowance');
  let bytes=0;const stable=[];
  const charge=n=>{bytes+=n;if(bytes>FIXED.maxBytes)throw Error('cache read budget');};
  const p=a=>{charge(8);const v=rd.p(a);if(typeof v!=='bigint'||v<0n||v>=2n**64n)throw Error('pointer shape');return v;};
  const u=a=>{charge(4);const v=rd.u32(a);if(!Number.isInteger(v)||v<0||v>0xffffffff)throw Error('u32 shape');return v;};
  const raw=(a,n)=>{charge(n);const v=rd.hex(a,n);if(typeof v!=='string'||v.length!==n*2||!/^[0-9a-f]*$/.test(v))throw Error('raw shape');return v;};
  const sp=a=>{const v=p(a);stable.push(()=>{if(p(a)!==v)throw Error('pointer changed');});return v;};
  const su=a=>{const v=u(a);stable.push(()=>{if(u(a)!==v)throw Error('scalar changed');});return v;};
  const sr=(a,n)=>{const v=raw(a,n);stable.push(()=>{if(raw(a,n)!==v)throw Error('record changed');});return v;};
  const at=va=>moduleBase+BigInt(va-FIXED.image);
  const world=sp(at(FIXED.world)),manager=sp(at(FIXED.manager));if(!addr(world)||!addr(manager))throw Error('world/manager unavailable');
  const shopTable=sp(world+0x550n),itemTable=sp(world+0x558n);if(!addr(shopTable)||!addr(itemTable))throw Error('source tables unavailable');
  if(typeof requireCurrentShop!=='boolean')throw Error('current-shop policy');
  const currentShop=su(manager+0x127a8n);if(requireCurrentShop&&currentShop!==3023)throw Error('current shop mismatch');
  const vector=(a,stride,max)=>{const begin=sp(a),end=sp(a+8n),cap=sp(a+16n);
   if(!addr(begin)||end<begin||cap<end||(end-begin)%BigInt(stride)!==0n||(cap-begin)%BigInt(stride)!==0n||cap-begin>BigInt(max*stride))throw Error('vector bounds');
   return {begin,end,cap,count:Number((end-begin)/BigInt(stride))};};
  const table=vector(itemTable+0x78n,0x2a0,20000);if(table.count!==14343)throw Error('original shelf table count');
  const ordinals=vector(manager+0x12928n,8,FIXED.maxOrdinals);if(!ordinals.count)throw Error('ordinal table empty');
  let ordinal=-1;const seenShopIDs=new Set();
  for(let i=0;i<ordinals.count;i++){const r=ordinals.begin+BigInt(i*8);sr(r,8);const id=u(r+4n);
   if(!id||seenShopIDs.has(id))throw Error('ordinal IDs');seenShopIDs.add(id);if(id===3023)ordinal=i;}
  if(ordinal<0)throw Error('original shop ordinal absent');
  const buckets=sp(manager+0x10n),bucketCount=su(manager+0x18n),nodeCount=su(manager+0x1cn);
  if(!addr(buckets)||!bucketCount||bucketCount>FIXED.maxBuckets||!nodeCount||nodeCount>FIXED.maxNodes)throw Error('hash metadata bounds');
  const sentinel=sp(buckets+BigInt(bucketCount*8));let node=sp(buckets+BigInt((ordinal%bucketCount)*8));const seenNodes=new Set();
  while(node&&node!==sentinel){if(!addr(node)||seenNodes.has(h(node))||seenNodes.size>=nodeCount)throw Error('hash chain bounds');
   seenNodes.add(h(node));if(su(node)===3023)break;node=sp(node+0x50n);}
  if(!node||node===sentinel||su(node)!==3023)throw Error('shop cache absent');
  const members=vector(node+0x20n,32,FIXED.maxMembers),rows=[];
  for(let i=0;i<members.count;i++){const entry=members.begin+BigInt(i*32),bytes32=sr(entry,32),source=sp(entry+0x10n);
   if(!addr(source))throw Error('null member source');
   const shelf=su(source),template=su(source+4n),shop=su(entry+0x1cn);
   const original=source>=table.begin&&source<table.end&&(source-table.begin)%0x2a0n===0n;
   if(!original&&!allowedShadows.some(s=>s.pointer===source&&s.shelf_id===shelf))throw Error('foreign member source');
   if(!shelf||!template||shop!==3023)throw Error('member identity');
   rows.push({shelf_id:shelf,template_id:template,source_id:h(source),shop_id:shop,uid:u(entry+0x18n),entry:h(entry),raw:bytes32});}
  for(const check of stable)check();
  const cohort=[world,shopTable,itemTable,table.begin,table.end,table.cap,manager,buckets,node,ordinals.begin,ordinals.end,ordinals.cap].map(h).join(':');
  return {cohort,world:h(world),manager:h(manager),node:h(node),shop_data:h(node+8n),current_shop:currentShop,
   source_table:h(itemTable),source_vector:{begin:h(table.begin),end:h(table.end),cap:h(table.cap)},
   member_header:h(node+0x20n),member_vector:{begin:h(members.begin),end:h(members.end),cap:h(members.cap)},
   members:rows,ordinal,bucket_index:ordinal%bucketCount,bucket_count:bucketCount,ordinal_vector:{begin:h(ordinals.begin),end:h(ordinals.end),cap:h(ordinals.cap)},bytes_read:bytes};
 }
 const api={FIXED,readCache};if(typeof module!=='undefined'&&module.exports)module.exports=api;else globalThis.__offlineSupplyUiCache=api;
})();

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

;(() => {
 const previous=globalThis.__offlineNpcTerrainTick;
 const options={enabled:true,exe_sha256:"e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063"};
 let installed=false,lastAttempt=null,lastReport=null,lastState='',attempts=0;
 function report(result,now){
  const state=JSON.stringify(result);
  if(state!==lastState||lastReport===null||now<lastReport||now-lastReport>=60000){
   lastState=state;lastReport=now;send({kind:'identity_supply_ui_startup',...result,attempts});
  }
 }
 globalThis.__offlineNpcTerrainTick=function(){
  if(typeof previous==='function')previous.apply(this,arguments);
  const now=Date.now();
  try{
   if(!installed&&(lastAttempt===null||now<lastAttempt||now-lastAttempt>=1000)){
    lastAttempt=now;attempts++;
    const result=globalThis.__offlineInstallIdentitySupplyUi(options);
    installed=result?.ok===true;report(result,now);
   }
   if(installed&&typeof globalThis.__offlineIdentitySupplyUiTick==='function')globalThis.__offlineIdentitySupplyUiTick();
  }catch(error){report({ok:false,reason:String(error)},now);}
 };
})();
