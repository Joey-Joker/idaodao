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
