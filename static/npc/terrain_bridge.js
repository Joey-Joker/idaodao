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
 function validDamagePart(h){
  return h&&Number.isInteger(h.amount)&&h.amount>0&&h.amount<=2147483647&&typeof h.critical==='boolean'&&
   ((h.extra===undefined&&h.weather===undefined)||(Number.isInteger(h.extra)&&h.extra>=0&&
    Number.isInteger(h.weather)&&h.weather>=0&&h.extra+h.weather<=h.amount));
 }
 function validDamageJob(job,c){
  return validContext(c)&&job&&['scene','actor','map_id'].every(k=>job[k]===c[k])&&
   Array.isArray(job.hits)&&job.hits.length>0&&job.hits.length<=64&&job.hits.every(h=>
    validDamagePart(h)&&validRid(h.target)&&
    (h.other_caster===undefined||(job.when_native_record_missing!==true&&h.other_caster===true))&&
    (h.source===undefined||(job.when_native_record_missing===true&&validRid(h.source)&&
     ((BigInt(h.source)>>48n)&15n)===2n))&&
    (h.display_hits===undefined||(job.when_native_record_missing===true&&
     Array.isArray(h.display_hits)&&h.display_hits.length>0&&h.display_hits.length<=64&&
     h.display_hits.every(validDamagePart)&&
     h.display_hits.reduce((total,part)=>total+part.amount,0)===h.amount))&&
    (job.when_native_record_missing!==true||(Number.isInteger(h.current_hp)&&h.current_hp>=0&&h.current_hp<=2147483647)));
 }
 function damageNumberStyle(target,player,critical,enhanced=false){
  // 2A00C8D: R12 is the local player, R13 is the damaged actor.
  if(target===player)return critical?11:9;
  if(enhanced)return critical?32:31;
  return critical?2:1;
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
   const {target,source,order,display_hits}=hit;
   const shared=source===undefined?{target}:{target,source};
   const displays=(display_hits??[hit]).map(({amount,critical,extra,weather})=>({
    ...shared,amount,critical,...(extra||weather?{extra,weather}:{})
   }));
   const batch=ready.get(order);
   if(batch)batch.push(...displays);
   else ready.set(order,displays);
  }
  return {
   expect:(h,order=0)=>remember(committed,key(h),{...h,order}),
   observe:(h,hasRecord)=>remember(native,key(h),{hasRecord}),
   get readyBatches(){return ready.size;},
   take:(before=Infinity,limit=1)=>{
    expire(now());
    let next=before;
    for(const order of ready.keys())if(order<next)next=order;
    if(next===before)return [];
    const batch=ready.get(next);
    const hits=batch.splice(0,limit).map(hit=>({...hit,order:next}));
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
 if(typeof module!=='undefined'&&module.exports){module.exports={validContext,validDamageJob,damageNumberStyle,createDamageFallback,makePlayerSample,freshRollOrigin,makeFacingSample};return;}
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
 let damageObserverChecked=false,damageObserverFailure=null;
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
   prepareDamageObserver();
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
  try{observeDamageRecords();}
  catch(error){
   const reason=String(error).slice(0,128);
   if(reason!==damageObserverFailure)send({kind:'npc_damage_number_fallback_unavailable',reason});
   damageObserverFailure=reason;return;
  }
  damageObserverChecked=true;damageObserverFailure=null;
  send({kind:'npc_damage_number_fallback_ready'});
 }
 function armDamageNumbers(){recv('npc_damage_numbers',message=>{
  const job=message.payload;
  if(validDamageJob(job,context)){
   prepareDamageObserver();
   const order=++damageSequence;
   if(job.when_native_record_missing===true)job.hits.forEach(hit=>damageFallback.expect(hit,order));
   else job.hits.forEach(hit=>damageNumbers.push({...job,hits:[hit],order}));
  }
  armDamageNumbers();
 });}
 armDamageNumbers();
 // 原生 2A00AE0：本人有伤害加深等级且目标 NPC 开启 bSufferDmgEnhance 才切换主数字。
 function enhancedDamageTarget(world,unit,source,target){
  if(!(unit.add(0xbc4).readU8()&4))return false;
  const components=at(0x19d58f0),definition=at(0x4936dd0);
  if(signature(components)!=='48895c2408574883ec20488bfa8bd9e8'||
     signature(definition)!=='8954241048894c24084883ec38488b44')return false;
  const component=new NativeFunction(components,'pointer',['int','uint64']);
  let stats=at(0x67efa30).readPointer();
  if(stats.isNull())stats=component(1,source);
  if(stats.isNull()||stats.add(0xe6e).readS32()<=0)return false;
  const templates=world.add(0x2f8).readPointer(),npc=component(4,target);
  if(templates.isNull()||npc.isNull())return false;
  const findTemplate=new NativeFunction(definition,'pointer',['pointer','uint32']);
  const row=findTemplate(templates,npc.add(0x118).readU32());
  return !row.isNull()&&row.add(0x44).readU8()!==0;
 }
 function showDamageNumbers(job){
  const rendered=[],numbers=[];
  let failure=null;
  let retryable=false;
  try{
   // The scene queue is revoked on travel, and the target RID belongs to
   // that scene. The public-map actor cache can hold the unset sentinel.
   const world=at(0x6ee5058).readPointer();
   if(world.isNull()){retryable=true;throw Error('native world not active');}
   const player=world.add(0x130).readPointer();
   if(player.isNull()){retryable=true;throw Error('native player not ready');}
   if(!player.readPointer().equals(at(0x54aee18))||player.add(0xe91).readU8()!==0||
      String(player.add(0x508).readU64())!==job.actor)throw Error('native player changed');
   const root=at(0x67f0dd8).readPointer(),entry=at(0x19e5d80),lookup=at(0x265d780);
   if(root.isNull()){retryable=true;throw Error('native number renderer not active');}
   if(signature(entry)!=='488bc4448948204c8940184889501055'||
      signature(lookup)!=='48895c240848896c2410488974241857')throw Error('original number renderer unavailable');
   const manager=root.add(0x40).readPointer();
   if(manager.isNull()||manager.add(0x10).readPointer().isNull()||manager.add(0x18).readU32()===0){
    retryable=true;throw Error('number renderer not ready');
   }
   const findActor=new NativeFunction(lookup,'pointer',['uint64']);
   const show=new NativeFunction(entry,'void',['pointer','uint64','uint64','int','int','pointer','pointer']);
   // Original outgoing-hit caller 2A00E95 uses a 16-byte empty inline string.
   const text=Memory.alloc(16);text.writeByteArray(new Uint8Array(16));text.add(15).writeU8(15);
   const source=uint64(job.actor);
   for(const hit of job.hits){
    const target=uint64(hit.target);
    const unit=findActor(target);
    if(unit.isNull()){retryable=true;continue;}
    const caster=hit.source===undefined?source:uint64(hit.source),self=hit.target===job.actor;
    let extra=0,weather=0;
    if(hit.extra||hit.weather){
     // 原生 2A0086F 的两项分色设置。未单列的伤害仍计入主数字。
     const settings=at(0x67f0fd0).readPointer();
     if(settings.isNull()){retryable=true;continue;}
     if(settings.add(0x170).readU8())extra=hit.extra;
     if(settings.add(0x16f).readU8())weather=hit.weather;
    }
    const main=hit.amount-extra-weather;
    const draw=(style,amount)=>{
     show(manager,caster,target,style,amount,text,ptr(0));
     numbers.push({target:hit.target,style,amount});
    };
    if(main){
     const enhanced=!self&&!hit.other_caster&&hit.source===undefined&&enhancedDamageTarget(world,unit,source,target);
     draw(damageNumberStyle(hit.target,job.actor,hit.critical,enhanced),main);
    }
    if(extra)draw(self?30:29,extra);
    if(weather)draw(self?34:33,weather);
    rendered.push(hit);
   }
  }catch(error){failure=String(error);}
  const time_ms=Date.now();
  if(numbers.length)send({kind:'npc_damage_numbers_dispatched',scene:job.scene,map_id:job.map_id,time_ms,hits:rendered,numbers,
    ...(job.when_native_record_missing===true?{native_record_fallback:true}:{})});
  return {rendered:rendered.length,retryable,reason:failure??(retryable?'native damage target missing':null)};
 }
 function dispatchDamageNumber(job){
  const result=showDamageNumbers(job);
  if(result.rendered===job.hits.length)return;
  if(result.retryable){
   // Match the 2s native packet send window plus its 500ms observation window.
   const retryUntil=job.retry_until??damageUiTime+2500;
   if(damageUiTime<retryUntil){damageNumbers.push({...job,retry_until:retryUntil});return;}
  }
  send({kind:'npc_damage_numbers_unavailable',scene:job.scene,map_id:job.map_id,time_ms:Date.now(),
   requested:job.hits.length,rendered:result.rendered,reason:result.reason??'native damage target missing'});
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
   // 启动时客户端代码可能还未解包，在有效角色样本到达后重试观察。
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
  const missing=damageFallback.take(direct?.order,1);
  if(missing.length){
   const {order,...hit}=missing[0];
   dispatchDamageNumber({...context,hits:[hit],order,when_native_record_missing:true});
  }else if(direct){
   damageNumbers.shift();
   dispatchDamageNumber(direct);
  }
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
  const started=Date.now(),height_jobs=queue.length,damage_batches=new Set(damageNumbers.map(job=>job.order)).size+damageFallback.readyBatches;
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
