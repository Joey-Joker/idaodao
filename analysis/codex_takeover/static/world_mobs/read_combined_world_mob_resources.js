// Pure combined MapConfig and exact NPC resource read. Never hooks or nativecalls.
(() => {
let ok=true;
try {
// Pure resource read only: no hooks, native calls, allocation, or memory writes.
// Retained native reader proves cached MapConfig global78d2c70, vector20/28,
// stride1a0, ID+0 and SSO name/root/sub+8/18/28. Reads all rows, no wanted IDs.
(() => {
  const base=Process.getModuleByName('WuXia_Client_dx12.exe').base;
  const at=va=>base.add(va-0x400000);
  const table=at(0x78d2c70).readPointer();
  if(table.isNull())throw Error('Original MapConfig cache not initialized');
  const begin=table.add(0x20).readPointer(),end=table.add(0x28).readPointer();
  const count=end.sub(begin).toInt32()/0x1a0;
  if(!Number.isInteger(count)||count<1||count>100000)throw Error('MapConfig bounds');
  const sso=p=>{const tag=p.add(15).readU8(),n=tag&128?p.add(8).readU32():15-tag,q=tag&128?p.readPointer():p;
    if(n<0||n>4096)throw Error('MapConfig string size');return n?q.readUtf8String(n):'';};
  const hex=p=>Array.from(new Uint8Array(p.readByteArray(0x1a0)),v=>v.toString(16).padStart(2,'0')).join('');
  send({kind:'world_mob_mapconfig_header',table:String(table),count,stride:0x1a0,read_only:true});
  let rows=[];
  for(let i=0;i<count;i++){
    const p=begin.add(i*0x1a0);
    rows.push({map_id:p.readU32(),name:sso(p.add(8)),root_dir:sso(p.add(0x18)),config_subdir:sso(p.add(0x28)),prmt_id:p.add(0x38).readU32(),raw_hex:hex(p)});
    if(rows.length>=100){send({kind:'world_mob_mapconfig_batch',rows});rows=[];}
  }
  if(rows.length)send({kind:'world_mob_mapconfig_batch',rows});
  send({kind:'world_mob_mapconfig_done',count,read_only:true});
})();

} catch(e) {ok=false;send({kind:"world_mob_combined_error",stage:"mapconfig",error:String(e)});}
try {

(() => {
  const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=va=>base.add(va-0x400000);
  const safe=f=>{try{return f();}catch(e){return null;}};
  const text=p=>{const q=p.readPointer();if(q.isNull())return null;for(let n=0;n<4096;n++)if(q.add(n).readU8()===0)return q.readUtf8String(n);throw Error('NPC string bounds');};
  const hex=p=>Array.from(new Uint8Array(p.readByteArray(0x288)),v=>v.toString(16).padStart(2,'0')).join('');
  const wanted=new Set([10108065, 10108067, 10108069, 10108180, 20101034, 20105028, 20105056, 20105058, 20105059, 20105073, 20105082, 20105083, 20105087, 20105090, 20105092, 20105096, 20105104, 20105106, 20105117, 20105118, 20105121, 20106007, 20106008, 20106013, 20106018, 20106100, 20106158, 20106232, 20106235, 20106236, 20106237, 20106246, 20106247, 20106248, 20106253, 20106254, 20106313, 20106373, 20108011, 20108057, 20108058, 20108065, 20108079, 20108080, 20108081]),found=new Set();
  const world=at(0x6ee5058).readPointer();
  if(world.isNull())throw Error('No original world');
  const table=world.add(0x2f8).readPointer();
  if(table.isNull())throw Error('No original NpcTable');
  const begin=table.add(0x78).readPointer(),end=table.add(0x80).readPointer(),count=end.sub(begin).toInt32()/0x288;
  if(!Number.isInteger(count)||count<1||count>200000)throw Error('NpcTable bounds');
  send({kind:'world_mob_npc_header',read_only:true,world:String(world),table:String(table),begin:String(begin),count,stride:0x288,requested_ids:[...wanted]});
  let rows=[];
  for(let i=0;i<count;i++){
    const p=begin.add(i*0x288),id=p.readU32();if(!wanted.has(id))continue;
    if(found.has(id))throw Error('Duplicate current native NPC ID');found.add(id);
    rows.push({id,source_index:i,source_address:String(p),raw_hex:hex(p),
      symbol:safe(()=>text(p.add(8))),name:safe(()=>text(p.add(0x10))),title:safe(()=>text(p.add(0x18))),
      gender:p.add(0x20).readS32(),level:p.add(0x24).readS32(),attribute_template_id:p.add(0x28).readS32(),
      type:p.add(0x30).readS32(),show_type:p.add(0x34).readS32(),avatar_id:p.add(0xc4).readS32(),
      offset_z:p.add(0xc8).readFloat(),scale_xy:p.add(0xe0).readFloat(),scale_z:p.add(0xe4).readFloat(),
      hide_condition:safe(()=>text(p.add(0x190))),interactive_type:p.add(0x1f4).readS32(),
      use_position_directly:p.add(0x228).readU8(),custom_face:p.add(0x240).readU8(),
      custom_career:p.add(0x244).readS32(),custom_gender:p.add(0x248).readS32(),custom_fashion_set:p.add(0x24c).readS32(),
      selectable:p.add(0x27c).readU8()});
  }
  send({kind:'world_mob_npc_batch',rows});
  send({kind:'world_mob_npc_done',read_only:true,requested_count:wanted.size,count:found.size,missing:[...wanted].filter(id=>!found.has(id)),
    unavailable_original_server_fields:['max_hp','camp','nature'],
    field_evidence:'Existing native reflection4937284..493e448/read_npc_definitions.js. No proved HP/camp/nature offsets in client NpcProperty, so none are guessed.'});
})();

} catch(e) {ok=false;send({kind:"world_mob_combined_error",stage:"npc",error:String(e)});}
send({kind:"world_mob_combined_done",read_only:true,ok});
})();
