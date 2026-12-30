// Pure passive table reads: no game calls, hooks or writes. Default IDs are
// exactly the48 nonzero original ShenbingLevelPtt.m_nRewardId values.
// Optional prepend: globalThis.SHENBING_REWARD_IDS=[...];
(() => {
 'use strict';
 const defaults=[41013,41014,41015,41016,41017,41018,41019,41020,41021,41022,41023,41024,41025,41026,41028,41029,41030,41031,41032,41033,41034,41035,41036,41037,41038,41039,41040,41041,41042,41043,41044,41045,41046,41047,41048,1803277,1803278,1902126,1902127,1902567,1902831,1902832,1903301,1903302,1904802,1904803,1904804,1904805];
 const requested=globalThis.SHENBING_REWARD_IDS||defaults;
 if(!Array.isArray(requested)||requested.length>500||requested.some(x=>!Number.isInteger(x)||x<=0||x>0x7fffffff))throw Error('invalid requested reward IDs');
 const wanted=new Set(requested),base=Process.getModuleByName('WuXia_Client_dx12.exe').base;
 const world=base.add(0x6ee5058-0x400000).readPointer();
 function bounds(p,stride,max,label){
  const begin=p.readPointer(),end=p.add(8).readPointer(),cap=p.add(16).readPointer();
  if(end.compare(begin)<0||cap.compare(end)<0)throw Error(label+' reversed vector');
  const n=Number(end.sub(begin).toString()),capacity=Number(cap.sub(begin).toString());
  if(!Number.isSafeInteger(n)||n<0||n%stride||n/stride>max||capacity>max*stride*8||(n&&begin.isNull()))throw Error(label+' bad bounds '+n+'/'+capacity);
  return {begin,count:n/stride};
 }
 function ints(p,offset,label){const v=bounds(p.add(offset),4,4096,label);return Array.from({length:v.count},(_,i)=>v.begin.add(4*i).readS32());}
 function table(offset,stride,label){
  const p=world.add(offset).readPointer();if(p.isNull())throw Error(label+' null table');
  const v=bounds(p.add(0x78),stride,100000,label);
  send({kind:'shenbing_reward_table',name:label,world_offset:offset,vector_offset:0x78,stride,count:v.count,address:String(p)});
  return v;
 }
 function batch(kind,rows){for(let i=0;i<rows.length;i+=50)send({kind,rows:rows.slice(i,i+50)});}
 try{
  // CommonReward getter4AD25A0: table+78;86F450/BC1C30: stride140.
  const v=table(0xfd8,0x140,'CommonRewardPttTable'),rows=[],seen=new Set(),itemIDs=new Set();
  for(let i=0;i<v.count;i++){
   const p=v.begin.add(i*0x140),id=p.readS32();if(!wanted.has(id))continue;
   if(seen.has(id))throw Error('duplicate reward ID '+id);seen.add(id);
   const row={id,friendly_value:p.add(4).readS32(),friendly_op_type:p.add(8).readS32(),friendly_op_id:p.add(0xc).readS32(),
    item_ids:ints(p,0x10,'reward.items'),item_counts:ints(p,0x28,'reward.counts'),item_bind:ints(p,0x40,'reward.bind'),
    money_types:ints(p,0x58,'reward.money_types'),money_counts:ints(p,0x70,'reward.money_counts'),xiuwei:p.add(0x88).readS32(),
    title_ids:ints(p,0x90,'reward.titles'),achievement_ids:ints(p,0xa8,'reward.achievements'),
    force_ids:ints(p,0xc0,'reward.force_ids'),force_points:ints(p,0xd8,'reward.force_points'),
    score_types:ints(p,0xf0,'reward.score_types'),score_counts:ints(p,0x108,'reward.score_counts'),
    tongxin_exp:p.add(0x120).readS32(),mentor_points:p.add(0x124).readS32(),need_notify:p.add(0x138).readU8()};
   row.item_ids.forEach(x=>itemIDs.add(x));rows.push(row);
  }
  batch('shenbing_reward_rows',rows);
  const policies=[],foundItems=new Set();
  for(const [offset,kind] of [[0x230,'normal'],[0x298,'equipment']]){
   const items=table(offset,0x6e8,'RewardItemPolicy.'+kind);
   for(let i=0;i<items.count;i++){
    const p=items.begin.add(i*0x6e8),id=p.readS32();if(!itemIDs.has(id))continue;
    if(foundItems.has(id))throw Error('duplicate item ID '+id);foundItems.add(id);
    const vectorBytes=off=>{const v=bounds(p.add(off),1,65536,'expiry cron');return v.count;};
    policies.push({id,kind,binding:p.add(0x98).readS32(),ext_param_type:p.add(0x284).readS32(),type_param:p.add(0x288).readS32(),
     expire_type:p.add(0x1bc).readS32(),expire_duration:p.add(0x1c0).readS32(),expire_cron_bytes:vectorBytes(0x1c8),
     expire_type2:p.add(0x1ec).readS32(),expire_duration2:p.add(0x1f0).readS32(),expire_cron2_bytes:vectorBytes(0x1f8)});
   }
  }
  batch('shenbing_reward_item_policy_rows',policies);
  send({kind:'shenbing_reward_done',requested:Array.from(wanted).sort((a,b)=>a-b),unfiltered_total:v.count,
   rewards:rows.length,policies:policies.length,missing_rewards:Array.from(wanted).filter(x=>!seen.has(x)),
   missing_items:Array.from(itemIDs).filter(x=>!foundItems.has(x)),errors:0});
 }catch(error){send({kind:'shenbing_reward_error',error:String(error)});send({kind:'shenbing_reward_done',failed:true,errors:1});}
})();
