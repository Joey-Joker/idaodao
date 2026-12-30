// One original SkillDeco resource; parent-owned observer only.
// Pure reads: no hooks, calls, writes, attach, UI actions or progress grants.
function readOneLongzhuDeco(base) {
 const wanted=16200357,world=base.add(0x6ae5058).readPointer();
 if(world.isNull())throw Error('world null');
 const table=world.add(0x198).readPointer();if(table.isNull())throw Error('SkillDeco table null');
 const begin=table.add(0x78).readPointer(),end=table.add(0x80).readPointer(),bytes=end.sub(begin).toInt32();
 if(bytes<0||bytes>0x158*200000||bytes%0x158||begin.isNull()&&bytes)throw Error('SkillDeco table bounds');
 const vector=(at,stride,max)=>{
  const b=at.readPointer(),e=at.add(8).readPointer(),n=e.sub(b).toInt32();
  if(n<0||n>stride*max||n%stride||b.isNull()&&n)throw Error('SkillDeco vector bounds');
  return Array.from({length:n/stride},(_,i)=>b.add(i*stride));
 };
 const ints=at=>vector(at,4,4096).map(p=>p.readS32());
 const floats=at=>vector(at,4,4096).map(p=>p.readFloat());
 const string16=p=>{
  const flag=p.add(15).readU8();let at=p,length;
  if(flag&128){at=p.readPointer();length=p.add(8).readU32();}else length=15-flag;
  if(length<0||length>4096||at.isNull()&&length)throw Error('SkillDeco string bounds');
  return length?at.readUtf8String(length):'';
 };
 const rows=[];
 for(let i=0;i<bytes/0x158;i++){
  const p=begin.add(i*0x158);if(p.readS32()!==wanted)continue;
  const row={id:wanted,pointer:String(p),raw:Array.from(new Uint8Array(p.readByteArray(0x158))).map(x=>x.toString(16).padStart(2,'0')).join('')};
  try{
   Object.assign(row,{group_id:p.add(4).readS32(),categories:ints(p.add(8)),priority:p.add(0x20).readS32(),
    fields:ints(p.add(0x28)),type:p.add(0x40).readS32(),scope:p.add(0x44).readS32(),
    level_group_ids:vector(p.add(0x48),16,1024).map(string16),
    level_group_tip_ids:vector(p.add(0x60),16,1024).map(string16),skill_categories:ints(p.add(0x78)),
    cast_length:p.add(0x90).readFloat(),life_damage_value:p.add(0x94).readFloat(),life_damage_value_raw:p.add(0x94).readU32(),
    life_damage_factor:p.add(0x98).readFloat(),life_damage_param:p.add(0x9c).readFloat(),cast_group_param:p.add(0xa0).readFloat(),
    select_method:p.add(0xa4).readS32(),select_range:p.add(0xa8).readFloat(),
    needs_distance_min:p.add(0xb8).readS32(),needs_distance_max:p.add(0xbc).readS32(),cooperator_distance_max:p.add(0xc0).readS32(),
    cd_length:p.add(0xd0).readFloat(),sing_length:p.add(0xd4).readFloat(),gcd_groups:ints(p.add(0xd8)),
    gcd_lengths:floats(p.add(0xf0)),gcd_factors:floats(p.add(0x108)),tips:string16(p.add(0x130)),
    statement_pointers:{needs_extra_cost:String(p.add(0xb0).readPointer()),needs_status:String(p.add(0xc8).readPointer()),
      precast:String(p.add(0x120).readPointer()),logic:String(p.add(0x128).readPointer())}});
  }catch(error){row.error=String(error);}
  rows.push(row);
 }
 return {read_only:true,world:String(world),table:String(table),count:bytes/0x158,stride:0x158,rows,
  missing:rows.length?[]:[wanted],
  scope:'Original DT_APPEND DF_PENETRATION definition; resource presence is not server penetration/damage execution'};
}
try{send({kind:'longzhu_skill_deco_resources',snapshot:readOneLongzhuDeco(Process.getModuleByName('WuXia_Client_dx12.exe').base)});}
catch(error){send({kind:'longzhu_skill_deco_resources',error:String(error)});}
