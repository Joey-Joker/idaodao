// Passive reads only: no NativeFunction, hooks, writes, or game calls.
// Static VAs use preferred base400000. Defaults export all loaded control/drop
// rows and only their referenced CommonRewardPtt rows, in bounded batches.
// Optional prepend: globalThis.GIFT_TABLE_READ_OPTIONS={all:false,ids:[1010,...]};
(() => {
 'use strict';
 const options=globalThis.GIFT_TABLE_READ_OPTIONS||{};
 const all=options.all!==false;
 const requested=new Set(options.ids||[1010,30257,30288,10104]);
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base;
 const world=base.add(0x6ee5058-0x400000).readPointer();
 let errors=0;
 function bounds(p,stride,max,label){
  const b=p.readPointer(),e=p.add(8).readPointer(),cap=p.add(16).readPointer();
  if(e.compare(b)<0||cap.compare(e)<0)throw Error(label+' reversed vector');
  const bytes=Number(e.sub(b).toString()),capacity=Number(cap.sub(b).toString());
  if(!Number.isSafeInteger(bytes)||bytes<0||bytes%stride||bytes/stride>max||capacity>max*stride*8)
   throw Error(label+' invalid vector bounds '+bytes+'/'+capacity);
  if(bytes&&b.isNull())throw Error(label+' null data');
  return {begin:b,count:bytes/stride};
 }
 function ints(p,off,label){
  const v=bounds(p.add(off),4,4096,label);
  return Array.from({length:v.count},(_,i)=>v.begin.add(i*4).readS32());
 }
 function words(p,bytes){return Array.from({length:bytes/4},(_,i)=>p.add(i*4).readU32());}
 function table(offset,vector,stride,label){
  const p=world.add(offset).readPointer();if(p.isNull())throw Error(label+' null table');
  const v=bounds(p.add(vector),stride,100000,label);
  send({kind:'loaded_gift_table',table:label,address:String(p),world_offset:offset,vector_offset:vector,stride,count:v.count});
  return v;
 }
 function batches(kind,rows){for(let i=0;i<rows.length;i+=100)send({kind,rows:rows.slice(i,i+100)});}
 try{
  // Actual getters4BFD490/4BFBF40 pass table+20 to stride28/60 helpers.
  const controls=table(0x1be0,0x20,0x28,'GiftDropControlCfgTable');
  const dropIds=new Set(requested),controlRows=[];
  for(let i=0;i<controls.count;i++){
   const p=controls.begin.add(i*0x28),id=p.readS32();if(!all&&!requested.has(id))continue;
   const row={id,type:p.add(4).readS32(),drop_ids:ints(p,8,'control.drop_ids'),put_back_refresh:p.add(0x20).readU8(),raw_words:words(p,0x28)};
   controlRows.push(row);row.drop_ids.forEach(x=>dropIds.add(x));
  }
  batches('loaded_gift_control_rows',controlRows);
  const drops=table(0x1be8,0x20,0x60,'GiftDropCfgTable'),dropRows=[],rewardIds=new Set(requested);
  for(let i=0;i<drops.count;i++){
   const p=drops.begin.add(i*0x60),id=p.readS32();if(!all&&!dropIds.has(id))continue;
   const row={id,type:p.add(4).readS32(),reward_id:p.add(8).readS32(),prob:p.add(0xc).readS32(),
    guarantee_num:p.add(0x10).readS32(),guarantee_cycle:p.add(0x14).readU8(),show_tips:p.add(0x15).readU8(),
    step_left:p.add(0x18).readS32(),step_right:p.add(0x1c).readS32(),step_length:p.add(0x20).readS32(),step_inc_prob:p.add(0x24).readS32(),
    expired:p.add(0x28).readU8(),generic_not_put_back:p.add(0x29).readU8(),limit_type:p.add(0x2c).readS32(),
    limit_level_intervals:ints(p,0x30,'drop.limit_intervals'),limit_reward_ids:ints(p,0x48,'drop.limit_rewards'),raw_words:words(p,0x60)};
   dropRows.push(row);rewardIds.add(row.reward_id);row.limit_reward_ids.forEach(x=>rewardIds.add(x));
  }
  batches('loaded_gift_drop_rows',dropRows);
  //196CC8E..196CC96 joins GiftDrop+8 to world+FD8 using4AD25A0.
  //4AD25D3 vector78;86F450/BC1C30 establish stride140.
  const rewards=table(0xfd8,0x78,0x140,'CommonRewardPttTable'),rewardRows=[];
  for(let i=0;i<rewards.count;i++){
   const p=rewards.begin.add(i*0x140),id=p.readS32();if(!rewardIds.has(id))continue;
   const row={id,friendly_value:p.add(4).readS32(),friendly_op_type:p.add(8).readS32(),friendly_op_id:p.add(0xc).readS32(),
    item_ids:ints(p,0x10,'reward.items'),item_counts:ints(p,0x28,'reward.counts'),item_bind:ints(p,0x40,'reward.bind'),
    money_types:ints(p,0x58,'reward.money_types'),money_counts:ints(p,0x70,'reward.money_counts'),xiuwei:p.add(0x88).readS32(),
    title_ids:ints(p,0x90,'reward.titles'),achievement_ids:ints(p,0xa8,'reward.achievements'),
    force_ids:ints(p,0xc0,'reward.force_ids'),force_points:ints(p,0xd8,'reward.force_points'),
    score_types:ints(p,0xf0,'reward.score_types'),score_counts:ints(p,0x108,'reward.score_counts'),
    tongxin_exp:p.add(0x120).readS32(),mentor_points:p.add(0x124).readS32(),need_notify:p.add(0x138).readU8(),raw_words:words(p,0x140)};
   rewardRows.push(row);
  }
  batches('loaded_gift_reward_rows',rewardRows);
  const wantedItems=new Set(globalThis.GIFT_ITEM_IDS||[]),itemRows=[];
  for(const [offset,kind] of [[0x230,'normal'],[0x298,'equipment']]){
   const v=table(offset,0x78,0x6e8,'GiftItemPolicy.'+kind);
   for(let i=0;i<v.count;i++){
    const p=v.begin.add(i*0x6e8),id=p.readS32();if(!wantedItems.has(id))continue;
    const vectorBytes=off=>{
     const begin=p.add(off).readPointer(),end=p.add(off+8).readPointer(),n=Number(end.sub(begin).toString());
     if(n<0||n>65536)throw Error('invalid expiration vector');return n;
    };
    itemRows.push({id,kind,binding:p.add(0x98).readS32(),expire_type:p.add(0x1bc).readS32(),
     expire_duration:p.add(0x1c0).readS32(),expire_cron_bytes:vectorBytes(0x1c8),
     expire_type2:p.add(0x1ec).readS32(),expire_duration2:p.add(0x1f0).readS32(),expire_cron2_bytes:vectorBytes(0x1f8)});
   }
  }
  batches('loaded_gift_item_policy_rows',itemRows);
  send({kind:'loaded_gift_tables_done',all,requested:Array.from(requested),controls:controlRows.length,drops:dropRows.length,rewards:rewardRows.length,errors});
 }catch(error){errors++;send({kind:'loaded_gift_tables_error',error:String(error)});send({kind:'loaded_gift_tables_done',failed:true,errors});}
})();
