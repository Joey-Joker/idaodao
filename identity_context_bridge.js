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
