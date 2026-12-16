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
