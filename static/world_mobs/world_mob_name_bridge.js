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
