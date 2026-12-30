// Pure current EquipmentTable snapshot. No hooks/calls/writes/allocations native.
// world+298, row6E8, vector78/80; reflection item_fields.json4B4D1D8..4B5AE66.
(() => {
const base=Process.getModuleByName('WuXia_Client_dx12.exe').base;
const world=base.add(0x6ae5058).readPointer();
function text(p){const q=p.readPointer();if(q.isNull())return '';const raw=new Uint8Array(q.readByteArray(4096));const n=raw.indexOf(0);if(n<0)throw Error('string bound');return q.readUtf8String(n);}
function vec(p){const b=p.readPointer(),e=p.add(8).readPointer(),bytes=e.sub(b).toInt32();if(bytes<0||bytes>4096||bytes%4)throw Error('vector bounds');return Array.from({length:bytes/4},(_,i)=>b.add(i*4).readS32());}
function hex(p,n){return Array.from(new Uint8Array(p.readByteArray(n)),v=>v.toString(16).padStart(2,'0')).join('');}
const safe=f=>{try{return f();}catch(e){return {error:String(e)};}};
try{
 const table=world.add(0x298).readPointer(),b=table.add(0x78).readPointer(),e=table.add(0x80).readPointer(),bytes=e.sub(b).toInt32(),stride=0x6e8;
 if(bytes<0||bytes>stride*200000||bytes%stride)throw Error('EquipmentTable bounds');
 const count=bytes/stride;let total=0,rows=[],failed=0;
 send({kind:'equipment_catalog_table',world:String(world),table:String(table),count,stride});
 for(let i=0;i<count;i++){
  const p=b.add(i*stride),positions=safe(()=>vec(p.add(0x2a8)));
  if(!Array.isArray(positions)){failed++;continue;}
  if(!positions.some(v=>v>=0&&v<16))continue;
  const s32=o=>p.add(o).readS32(),u8=o=>p.add(o).readU8();
  const row={id:p.readU32(),address:String(p),name:safe(()=>text(p.add(8))),positions,
   level_min:s32(0x18),level_max:s32(0x1c),martial_art_demand:safe(()=>vec(p.add(0x20))),job_demand:safe(()=>vec(p.add(0x38))),sex_demand:safe(()=>vec(p.add(0x50))),
   binding:s32(0x98),trade_bound:u8(0x9c),use_condition:safe(()=>text(p.add(0xc0))),use_condition_fail_tip:safe(()=>text(p.add(0xc8))),preprocess_type:s32(0xd0),
   extra_effect_type:s32(0xf8),expire_type:s32(0x1bc),expire_duration:s32(0x1c0),count_limit_id:p.add(0x1e0).readU32(),expire_type2:s32(0x1ec),expire_duration2:s32(0x1f0),
   stack_limit:s32(0x280),ext_param_type:s32(0x284),type_param:s32(0x288),position_places:safe(()=>vec(p.add(0x290))),equip_career:s32(0x2cc),equip_careers:safe(()=>vec(p.add(0x2d0))),
   outside_avatar:u8(0x2c8),durable_type:s32(0x2e8),durability:s32(0x2ec),property1:s32(0x3c8),attr_cond2:s32(0x3cc),attr_cond_param2:s32(0x3d0),property2:s32(0x3d4),attr_cond3:s32(0x3d8),attr_cond_param3:s32(0x3dc),property3:s32(0x3e0),
   set_id:p.add(0x4f4).readU32(),condition_types:safe(()=>vec(p.add(0x618))),equip_ext_type:s32(0x678),raw_hex:hex(p,stride)};
  rows.push(row);total++;
  if(rows.length>=100){send({kind:'equipment_catalog_batch',rows});rows=[];}
 }
 if(rows.length)send({kind:'equipment_catalog_batch',rows});
 send({kind:'equipment_catalog_done',total,scanned:count,position_read_failures:failed});
}catch(e){send({kind:'equipment_catalog_failed',error:String(e)});}
})();
