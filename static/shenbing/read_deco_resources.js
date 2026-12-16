// Pure original stSkillDecoTable resource reads. No hooks/calls/UI/writes.
function readShenbingDecoResources(base) {
 const wanted=new Set([251021110,251021111,251021120,251021121,251021123,251021124,251021137,251021138,251021139,251021140,251021141,251021142,251021143,251021144,251021145,251021146,251021147,251021148,251023017,251023018]);
 const world=base.add(0x6ae5058).readPointer();if(world.isNull())throw Error('world null');
 // World+198 exact reflection1CB4445; row stride158 from9C69DB/9C6A4D.
 const table=world.add(0x198).readPointer();if(table.isNull())throw Error('SkillDeco table null');
 const begin=table.add(0x78).readPointer(),end=table.add(0x80).readPointer(),bytes=end.sub(begin).toInt32();
 if(bytes<0||bytes>0x158*200000||bytes%0x158)throw Error('SkillDeco table bounds');
 const vector=(at,stride,max)=>{
  const b=at.readPointer(),e=at.add(8).readPointer(),n=e.sub(b).toInt32();
  if(n<0||n>stride*max||n%stride||b.isNull()&&n!==0)throw Error('deco vector bounds');
  return Array.from({length:n/stride},(_,i)=>b.add(i*stride));
 };
 const ints=at=>vector(at,4,4096).map(p=>p.readS32());
 const floats=at=>vector(at,4,4096).map(p=>p.readFloat());
 const string16=p=>{
  const flag=p.add(15).readU8();let at=p,length;
  if(flag&128){at=p.readPointer();length=p.add(8).readU32();}else length=15-flag;
  if(length<0||length>4096||at.isNull()&&length)throw Error('deco source string bounds');
  return length?at.readUtf8String(length):'';
 };
 const rows=[];
 for(let i=0;i<bytes/0x158;i++){
  const p=begin.add(i*0x158),id=p.readS32();if(!wanted.has(id))continue;
  const r={id,pointer:String(p),raw:Array.from(new Uint8Array(p.readByteArray(0x158))).map(x=>x.toString(16).padStart(2,'0')).join('')};rows.push(r);
  try{
   Object.assign(r,{group_id:p.add(4).readS32(),categories:ints(p.add(8)),priority:p.add(0x20).readS32(),fields:ints(p.add(0x28)),type:p.add(0x40).readS32(),scope:p.add(0x44).readS32(),
     level_group_ids:vector(p.add(0x48),16,1024).map(string16),level_group_tip_ids:vector(p.add(0x60),16,1024).map(string16),skill_categories:ints(p.add(0x78)),
     cast_length:p.add(0x90).readFloat(),life_damage_value:p.add(0x94).readFloat(),life_damage_value_raw:p.add(0x94).readU32(),life_damage_factor:p.add(0x98).readFloat(),life_damage_param:p.add(0x9c).readFloat(),cast_group_param:p.add(0xa0).readFloat(),
     select_method:p.add(0xa4).readS32(),select_range:p.add(0xa8).readFloat(),needs_distance_min:p.add(0xb8).readS32(),needs_distance_max:p.add(0xbc).readS32(),cooperator_distance_max:p.add(0xc0).readS32(),
     cd_length:p.add(0xd0).readFloat(),sing_length:p.add(0xd4).readFloat(),gcd_groups:ints(p.add(0xd8)),gcd_lengths:floats(p.add(0xf0)),gcd_factors:floats(p.add(0x108)),tips:string16(p.add(0x130))});
  }catch(e){r.error=String(e);}
 }
 return {world:String(world),table:String(table),count:bytes/0x158,stride:0x158,rows,missing:Array.from(wanted).filter(id=>!rows.some(r=>r.id===id)),scope:'Original decorator definitions, not skill-learning or appearance data'};
}
try{send({kind:'shenbing_deco_resources',snapshot:readShenbingDecoResources(Process.getModuleByName('WuXia_Client_dx12.exe').base)});}
catch(e){send({kind:'shenbing_deco_resources',error:String(e)});}
