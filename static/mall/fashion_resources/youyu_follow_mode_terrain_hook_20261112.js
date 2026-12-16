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

// Runs only from the existing main-thread tick. Position sampling uses memory
// reads only; an owned airborne landing may invoke the original on-foot
// controller after a scoped native terrain query.
(() => {
 function validContext(c){
  return c&&typeof c.scene==='string'&&c.scene.length>0&&c.scene.length<=128&&
   typeof c.actor==='string'&&/^[1-9][0-9]{0,19}$/.test(c.actor)&&
   (c.actor.length<20||c.actor<='18446744073709551615')&&Number.isInteger(c.map_id)&&c.map_id>0&&c.map_id<2147483648&&
   (c.history_nonce===undefined||(typeof c.history_nonce==='string'&&/^[0-9a-f]{32}$/.test(c.history_nonce)));
 }
 function validDamageJob(job,c){
  return validContext(c)&&job&&['scene','actor','map_id'].every(k=>job[k]===c[k])&&
   Array.isArray(job.hits)&&job.hits.length>0&&job.hits.length<=64&&job.hits.every(h=>
    h&&typeof h.target==='string'&&/^[1-9][0-9]{0,19}$/.test(h.target)&&
    (h.target.length<20||h.target<='18446744073709551615')&&
    Number.isInteger(h.amount)&&h.amount>0&&h.amount<=2147483647&&typeof h.critical==='boolean');
 }
 function makePlayerSample(context,actualActor,physical,factor){
  if(!validContext(context)||context.actor!==actualActor||!Array.isArray(physical)||physical.length!==3||
   physical.some(v=>typeof v!=='number'||!Number.isFinite(v)||Math.abs(v)>2147483647)||
   (factor!==1&&factor!==2))return null;
  return {kind:'npc_player_sample',scene:context.scene,actor:context.actor,map_id:context.map_id,
   position:[Math.trunc(physical[0]),Math.trunc(physical[1]),Math.trunc(physical[2]/factor),0],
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
 if(typeof module!=='undefined'&&module.exports){module.exports={validContext,validDamageJob,makePlayerSample,freshRollOrigin,makeFacingSample};return;}
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000);
 const expected='40534883ec50488b0513021904498bd8';
 const sampleGuards=[
  [0x1a8e7d0,'488bc1488b89600500004885c9750948'],
  [0x182d240,'488b810001000048059c000000c3cccc'],
  [0x1ab6100,'488b81e8040000c3cccccccccccccccc']
 ];
 const signature=p=>Array.from(new Uint8Array(p.readByteArray(16))).map(v=>v.toString(16).padStart(2,'0')).join('');
 let queue=[],scene=null,height=null,context=null,lastSampleTime=0,lastSampleReason=null,waterCache=null,lastWaterTime=0,touchdown=null;
 let bossVoices=[],damageNumbers=[],sourceSequence=0,placementSequence=0;
 function sampleReason(reason){
  if(reason!==lastSampleReason){lastSampleReason=reason;send({kind:'npc_player_sample_unavailable',reason,scene:context?.scene});}
 }
 function armContext(){recv('npc_scene_context',message=>{
  const incoming=message.payload;
  if(!validContext(incoming)){
   context=null;queue=[];scene=null;lastSampleTime=0;lastSampleReason=null;waterCache=null;lastWaterTime=0;touchdown=null;bossVoices=[];damageNumbers=[];sourceSequence=0;
   if(incoming!==null)send({kind:'npc_scene_context_rejected'});
  }else{
   if(!context||['scene','actor','map_id','history_nonce'].some(k=>context[k]!==incoming[k])){queue=[];scene=incoming.scene;waterCache=null;lastWaterTime=0;touchdown=null;bossVoices=[];damageNumbers=[];sourceSequence=0;}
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
   if(scene!==job.scene){queue=[];scene=job.scene;}
   queue.push({...job,index:0,results:[]});
  }
  arm();
 });}
 arm();
 function armTouchdown(){recv('npc_air_touchdown',message=>{
  const job=message.payload;
  if(context&&job&&['scene','actor','map_id'].every(k=>job[k]===context[k])&&
     [job.x,job.y,job.physical_z].every(Number.isFinite)&&[1,2].includes(job.z_factor))
   touchdown={...job,expires:Date.now()+400};
  armTouchdown();
 });}
 armTouchdown();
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
 function armDamageNumbers(){recv('npc_damage_numbers',message=>{
  if(validDamageJob(message.payload,context)&&damageNumbers.length<16)
   damageNumbers.push({...message.payload,expires:Date.now()+500});
  armDamageNumbers();
 });}
 armDamageNumbers();
 function showDamageNumbers(){
  const job=damageNumbers.shift();
  if(Date.now()>job.expires)return;
  let rendered=[];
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
    show(manager,source,target,hit.critical?2:1,hit.amount,text,ptr(0));
    rendered.push(hit);
   }
  }catch(error){send({kind:'npc_damage_numbers_unavailable',scene:job.scene,reason:String(error)});}
  if(rendered.length)send({kind:'npc_damage_numbers_dispatched',scene:job.scene,hits:rendered});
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
   for(const [va,expectedBytes] of sampleGuards)if(signature(at(va))!==expectedBytes)throw Error('position getter signature '+va.toString(16));
   const world=at(0x6ee5058).readPointer();if(world.isNull())throw Error('world unavailable');
   const player=world.add(0x130).readPointer();if(player.isNull())throw Error('local player unavailable');
   if(!player.readPointer().equals(at(0x54aee18))||player.add(0xe91).readU8()!==0)throw Error('local player type/availability');
   const secondary=player.add(0x20),vt=secondary.readPointer();
   if(vt.isNull()||!vt.add(0xe8).readPointer().equals(at(0x1a8e7d0))||
    !vt.add(0xb0).readPointer().equals(at(0x1ab6100)))throw Error('local player position/RID vtable');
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
   const p=physics.add(0x9c),physical=[p.readFloat(),p.add(4).readFloat(),p.add(8).readFloat()];
   const provider=at(0x67ef350).readPointer();if(provider.isNull())throw Error('terrain provider unavailable');
   const flag=provider.add(0x225).readU8();if(flag!==0&&flag!==1)throw Error('terrain height scale flag');
   if(!at(0x6ee5058).readPointer().equals(world)||!world.add(0x130).readPointer().equals(player)||
    String(player.add(0x508).readU64())!==actor)throw Error('local player changed during sample');
   const result=makePlayerSample(context,actor,physical,flag===0?2:1);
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
      air.touchdown_ready=onFootTouchdownReady(player,control,air);
      if(landing)air=landOnFoot(landing,result,player,control,air);
     }
    }
    result.native_air={...air,policy:'original-owned-air-fields-read-only'};
   }catch(_){result.native_air={known:false,value:null,reason:'Air getter unavailable',policy:'original-owned-air-fields-read-only'};}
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
   const followReader=globalThis.__offlineYouyuFollowModeReader;
   if(waterReader||battleReader||followReader){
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
    if(followReader)result.native_follow_mode=followReader.sample(io,BigInt(base.toString()));
   }
   if(context.history_nonce!==undefined){
    if(sourceSequence>=Number.MAX_SAFE_INTEGER)throw Error('position source sequence exhausted');
    result.history_nonce=context.history_nonce;result.source_sequence=++sourceSequence;
   }
   if(placementSequence>=Number.MAX_SAFE_INTEGER)throw Error('placement position sequence exhausted');
   result.placement_sequence=++placementSequence;
   lastSampleReason=null;send(result);return result;
  }catch(e){sampleReason(String(e));}
 }
 globalThis.__offlineNpcTerrainPlacementContext=()=>context&&lastSampleTime>0&&lastSampleReason===null&&
  Date.now()-lastSampleTime<=400?{...context}:null;
 globalThis.__offlineNpcTerrainPlacementSample=()=>samplePlayer(true)??null;
 globalThis.__offlineNpcTerrainTick=()=>{
  const landing=touchdown;touchdown=null;
  if(landing&&Date.now()<=landing.expires)samplePlayer(true,landing);
  else samplePlayer();
  if(bossVoices.length)playBossVoices();
  if(damageNumbers.length)showDamageNumbers();
  if(typeof globalThis.__offlineWorldMobNamesTick==='function')globalThis.__offlineWorldMobNamesTick();
  if(!queue.length)return;
  if(height===null){
   const signature=Array.from(new Uint8Array(at(0x265f130).readByteArray(16))).map(v=>v.toString(16).padStart(2,'0')).join('');
   if(signature!==expected)return;
   height=new NativeFunction(at(0x265f130),'uint8',['pointer','pointer','pointer','int','pointer']);
  }
  const scratch=Memory.alloc(12);
  for(let budget=0;budget<4&&queue.length;budget++){
   const job=queue[0],p=job.points[job.index],r={key:p.key,x:p.x,y:p.y,ok:false};
   try{
    const provider=at(0x67ef350).readPointer();
    if(provider.isNull())throw Error('terrain provider not ready');
    const flag=provider.add(0x225).readU8(),factor=flag===0?2:1;
    scratch.writeFloat(p.x);scratch.add(4).writeFloat(p.y);scratch.add(8).writeFloat(job.seed_z*factor);
    const ok=height(scratch,scratch.add(4),scratch.add(8),p.layer??0,ptr(0));
    const z=scratch.add(8).readFloat(),x=scratch.readFloat(),y=scratch.add(4).readFloat();
    if(ok&&Number.isFinite(z)&&Math.abs(x-p.x)<=1&&Math.abs(y-p.y)<=1){
     const wireZ=Math.trunc(z/factor);
     if(wireZ>=-2147483648&&wireZ<=2147483647)Object.assign(r,{ok:true,physical_z:z,wire_z:wireZ,z_factor:factor});
    }
    if(!r.ok)r.reason='height lookup failed or adjusted XY';
   }catch(e){r.reason=String(e);}
   job.results.push(r);job.index++;
   if(job.index===job.points.length){
    // Refresh the already guarded local sample before this owned path answer.
    if(freshRollOrigin(job,context))samplePlayer(true);
    send({kind:'npc_height_result',request_id:job.request_id,scene:job.scene,actor:job.actor,map_id:job.map_id,points:job.results});
    queue.shift();
   }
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
 function validCommand(c){if(!validContext(c)||typeof c.token!=='string'||!/^[a-f0-9]{32}$/.test(c.token))return false;const keys=Object.keys(c).sort().join(',');if(keys==='actor,map_id,scene,token')return true;if(keys!=='actor,atlas_id,condition_pairs,map_id,scene,token'||!Number.isInteger(c.atlas_id)||c.atlas_id<1||c.atlas_id>2147483647||!Array.isArray(c.condition_pairs)||c.condition_pairs.length>4)return false;return c.condition_pairs.every(p=>Array.isArray(p)&&p.length===2&&Number.isInteger(p[0])&&p[0]>0&&p[0]<2147483648&&Number.isInteger(p[1])&&p[1]>=-2147483648&&p[1]<2147483648);}
 function createQueue({clock=Date.now,timeoutMs=1500,maxAttempts=8}={}){
  let context=null,pending=[],results=[],seen=new Map();
  function finish(c,value){const r={...value,kind:'identity_context_result',token:c.token,scene:c.scene,actor:c.actor,map_id:c.map_id};if(c.atlas_id!==undefined){r.atlas_id=c.atlas_id;r.condition_pairs=c.condition_pairs.map(p=>p.slice());}results.push(r);seen.set(c.token,r);while(seen.size>64)seen.delete(seen.keys().next().value);}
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
 let pin=null,isLoaded=null,queryRegion=null;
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
  const after=actual(c);if(!after.world.equals(owner.world)||!after.player.equals(owner.player)||!at(0x67efa50).readPointer().equals(manager))throw Error('native_owner_changed_after_query');
  if(!Number.isInteger(region)||region<0||region>255)return {ok:false,reason:'native_region_value_bounds'};
  if(Date.now()<sampled||Date.now()-sampled>250)return {ok:false,reason:'native_context_sample_slow'};return {ok:true,...pos,region_id:region,condition_definitions:definitions,clock_snapshot:clock,sampled_at_ms:sampled,wall_epoch:Math.floor(sampled/1000)};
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
  20200709:{selector:[5,0,0],args:['300','0','0.4','0']},
  20200714:{selector:[5,0,0],args:['300','0','0.4','0']},
  20162407:{selector:[5,0,0],args:['350','1506','0.4','0']},
  20182872:{selector:[5,0,0],args:['240','500','0.2','0']},
  20200902:{selector:[5,0,0],args:['150','500','0.2','0']},
  20200914:{selector:[5,0,0],args:['150','500','0.2','0']}};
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
   for(const [va,expected]of GUARDS)if((va!==SUMMON||spec.summon)&&hex(read(at(va),16))!==expected)throw Error('Original placement callback build mismatch');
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
   if(raw.getUint32(0,true)!==skill||raw.getInt32(0xec,true)!==4||[0xb8,0xc0,0x10c].some((at,i)=>raw.getInt32(at,true)!==spec.selector[i]))
    throw Error('Original placement selector mismatch');
   const expression=raw.getBigUint64(0x120,true);
   if(!expression||q(expression)!==at(0x556fbf8))throw Error('Original SelectPosition expression mismatch');
   const [frames,nframes]=vec(expression+0x50n,0x30,8,true),cells={};
   if(nframes!==(spec.summon?2:1))throw Error('Original SelectPosition frame count mismatch');
   function argumentsOf(cell){
    const [begin,n]=vec(cell+0x10n,16,4),result=[];
    for(let j=0;j<n;j++)result.push([Number(q(begin+BigInt(j*16))),text(q(begin+BigInt(j*16+8)))]);
    return result;
   }
   for(let f=0;f<nframes;f++){
    const [begin,n]=vec(frames+BigInt(f*0x30),0x28,8,true);
    if(n!==2)throw Error('Original SelectPosition condition count mismatch');
    for(let i=0;i<n;i++){
     const cell=begin+BigInt(i*0x28),name=text(q(cell));
     if(i===1){if(name!=='Not'||argumentsOf(cell).length)throw Error('Original placement negation mismatch');continue;}
     if(name!==(f===0?'CheckBoundingCylinder':'IsSummonPosLegally'))throw Error('Unexpected original placement predicate');
     const expected=name==='CheckBoundingCylinder'?spec.args:[];
     if(JSON.stringify(argumentsOf(cell))!==JSON.stringify(expected.map(v=>[0,v])))throw Error('Original placement arguments mismatch');
     cells[name]=cell;
    }
    const [ops,count]=vec(frames+BigInt(f*0x30+0x18),0x28,4,true),actual=[];
    for(let i=0;i<count;i++){const cell=ops+BigInt(i*0x28);actual.push([text(q(cell)),argumentsOf(cell)]);}
    const expected=f===0?[['BlockEvent',[[1,'All']]]]:[['ErrorMsg',[[0,'125019']]],['BlockEvent',[[1,'All']]]];
    if(JSON.stringify(actual)!==JSON.stringify(expected))throw Error('Original SelectPosition failure operations mismatch');
   }
   if(!cells.CheckBoundingCylinder||spec.summon&&!cells.IsSummonPosLegally)throw Error('Original placement predicates incomplete');
   function unchanged(){
    for(const [p,b]of snapshots)if(hex(Uint8Array.from(io.read(p,b.length)))!==hex(b))throw Error('Original placement source changed');
   }
   const scratch=new Uint8Array(0x48),ctx=view(scratch);ctx.setUint32(0,1,true);
   point.forEach((v,i)=>ctx.setFloat32(0x28+i*4,v,true));
   unchanged();
   const cylinder=io.call(CYLINDER,scratch,cells.CheckBoundingCylinder);
   unchanged();
   const summon=spec.summon?io.call(SUMMON,scratch,cells.IsSummonPosLegally):null;
   unchanged();
   if(![0,1].includes(cylinder)||spec.summon&&![0,1].includes(summon))throw Error('Original predicate boolean result required');
   return {known:true,cylinder_ok:!!cylinder,summon_ok:spec.summon?!!summon:null};
  }
  return {query};
 }
 const api={position,create,skills:Object.keys(SPECS).map(Number)};
 if(typeof module!=='undefined'&&module.exports)module.exports=api;
 else globalThis.__offlineFashionPlacementQuery=api;
})();

// Executed on the already-owned main-thread terrain tick, never a new timer.
(() => {
 'use strict';
 const api=typeof module!=='undefined'&&module.exports?require('./fashion_placement_query.js'):globalThis.__offlineFashionPlacementQuery;
 function validJob(job,c){
  return !!(job&&c&&['scene','actor','map_id'].every(k=>job[k]===c[k])&&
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
       value.physical_position.some((v,i)=>!Number.isFinite(v)||Math.fround(v)!==job.position[i]))
     throw Error('self placement current physical origin changed or unavailable');
    return value;
   };
   if(job.skill_id!==20200822)before=sample();
   result=reader.query(job.skill_id,job.position);
   if(before){
    const after=sample();
    if(after.placement_sequence<=before.placement_sequence)throw Error('self placement position sequence did not advance');
    result.sample_sequence=after.placement_sequence;
   }
   if(!validJob(job,context()))throw Error('placement scene changed during native query');
  }catch(error){result={known:false,cylinder_ok:null,summon_ok:null,reason:String(error).slice(0,192)};}
  send({kind:'fashion_placement_result',request_id:job.request_id,scene:job.scene,actor:job.actor,map_id:job.map_id,
   skill_id:job.skill_id,position:job.position,...result});
 };
 send({kind:'fashion_placement_bridge_ready',skill_ids:api.skills,native_callbacks_executed:false});
})();
