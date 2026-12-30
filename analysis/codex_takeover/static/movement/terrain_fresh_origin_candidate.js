// Runs only from the existing main-thread tick. Position sampling uses memory
// reads only; existing terrain-height jobs retain their proven native query.
// No actors, input, UI or gameplay memory are changed.
(() => {
 function validContext(c){
  return c&&typeof c.scene==='string'&&c.scene.length>0&&c.scene.length<=128&&
   typeof c.actor==='string'&&/^[1-9][0-9]{0,19}$/.test(c.actor)&&
   (c.actor.length<20||c.actor<='18446744073709551615')&&Number.isInteger(c.map_id)&&c.map_id>0&&c.map_id<2147483648;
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
   job.points.every(p=>p&&typeof p.key==='string'&&/^entry-motion:[0-9]+:[0-9]+:[0-9]+$/.test(p.key));
 }
 if(typeof module!=='undefined'&&module.exports){module.exports={validContext,makePlayerSample,freshRollOrigin};return;}
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000);
 const expected='40534883ec50488b0513021904498bd8';
 const sampleGuards=[
  [0x1a8e7d0,'488bc1488b89600500004885c9750948'],
  [0x182d240,'488b810001000048059c000000c3cccc'],
  [0x1ab6100,'488b81e8040000c3cccccccccccccccc']
 ];
 const signature=p=>Array.from(new Uint8Array(p.readByteArray(16))).map(v=>v.toString(16).padStart(2,'0')).join('');
 let queue=[],scene=null,height=null,context=null,lastSampleTime=0,lastSampleReason=null,waterCache=null,lastWaterTime=0;
 function sampleReason(reason){
  if(reason!==lastSampleReason){lastSampleReason=reason;send({kind:'npc_player_sample_unavailable',reason,scene:context?.scene});}
 }
 function armContext(){recv('npc_scene_context',message=>{
  const incoming=message.payload;
  if(!validContext(incoming)){
   context=null;queue=[];scene=null;lastSampleTime=0;lastSampleReason=null;waterCache=null;lastWaterTime=0;
   if(incoming!==null)send({kind:'npc_scene_context_rejected'});
  }else{
   if(!context||['scene','actor','map_id'].some(k=>context[k]!==incoming[k])){queue=[];scene=incoming.scene;waterCache=null;lastWaterTime=0;}
   context={scene:incoming.scene,actor:incoming.actor,map_id:incoming.map_id};lastSampleTime=0;lastSampleReason=null;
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
 function samplePlayer(force=false){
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
     }
    }
    result.native_air={...air,policy:'original-owned-air-fields-read-only'};
   }catch(_){result.native_air={known:false,value:null,reason:'Air getter unavailable',policy:'original-owned-air-fields-read-only'};}
   const waterReader=globalThis.__offlineStatusWaterReader;
   if(waterReader){
    if(!waterCache||waterCache.root!==player.toString()||now-lastWaterTime>=500||now<lastWaterTime){
    const address=value=>ptr('0x'+value.toString(16)),pages=new Set(),pageSize=BigInt(Process.pageSize);
    const io={now:()=>Date.now(),read:(p,n)=>new Uint8Array(address(p).readByteArray(n)),
     readable:(p,n)=>{if(!Number.isInteger(n)||n<=0||n>16384)return false;
      const end=p+BigInt(n)-1n;
      for(let page=p-p%pageSize;page<=end;page+=pageSize){
       const key=page.toString();if(pages.has(key))continue;
       if(!Memory.queryProtection(address(page)).includes('r'))return false;
       pages.add(key);
      }return true;}};
    waterCache={root:player.toString(),value:waterReader.sample(io,BigInt(base.toString()),BigInt(player.toString()),actor)};lastWaterTime=now;
    }
    result.native_status={water:{...waterCache.value,age_ms:Math.max(0,Date.now()-lastWaterTime)}};
   }
   lastSampleReason=null;send(result);
  }catch(e){sampleReason(String(e));}
 }
 globalThis.__offlineNpcTerrainTick=()=>{
  samplePlayer();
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
