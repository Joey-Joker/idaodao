// Pure bounded resource reads. No hooks, native calls, allocation or writes.
// Static proofs: world+2F8 266C465; row stride288 4936A48;
// NpcProperty fields 4937284..493E448; NpcFuncList reflection30782A7..30786B1.
(() => {
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000);
 const safe=f=>{try{return f();}catch(e){return null;}};
 function pointerString(p){const q=p.readPointer();if(q.isNull())return null;for(let n=0;n<4096;n++)if(q.add(n).readU8()===0)return q.readUtf8String(n);throw Error('unterminated resource string');}
 function sso(p){const tag=p.add(15).readU8(),n=tag&128?p.add(8).readU32():15-tag,q=tag&128?p.readPointer():p;if(n<0||n>4096)throw Error('string bounds');return q.readUtf8String(n);}
 function bounds(manager,offset,stride){const b=manager.add(offset).readPointer(),e=manager.add(offset+8).readPointer(),n=e.sub(b).toInt32()/stride;if(!Number.isInteger(n)||n<0||n>200000)throw Error('table bounds '+n);return [b,n];}
 const range=globalThis.NPC_DEFINITION_RANGE,idValues=globalThis.NPC_DEFINITION_IDS;
 if(range!==undefined&&(!Array.isArray(range)||range.length!==2||!range.every(Number.isInteger)||range[0]<1||range[0]>range[1]||range[1]>0xffffffff))throw Error('NPC_DEFINITION_RANGE bounds');
 const ids=idValues===undefined?null:new Set(idValues);
 if(ids!==null&&(![...ids].every(v=>Number.isInteger(v)&&v>0&&v<=0xffffffff)))throw Error('NPC_DEFINITION_IDS bounds');
 const accepted=id=>(range===undefined||(id>=range[0]&&id<=range[1]))&&(ids===null||ids.has(id));
 const world=at(0x6ee5058).readPointer();
 try{
  const manager=world.add(0x2f8).readPointer(),[b,n]=bounds(manager,0x78,0x288);let rows=[],filtered=0;
  send({kind:'npc_definition_table',world:String(world),manager:String(manager),count:n,total_count:n,stride:0x288,range:range===undefined?null:range,id_filter_count:ids===null?null:ids.size});
  for(let i=0;i<n;i++){
   const p=b.add(i*0x288),id=p.readU32();if(!accepted(id))continue;filtered++;
   rows.push({id,symbol:safe(()=>pointerString(p.add(8))),name:safe(()=>pointerString(p.add(0x10))),title:safe(()=>pointerString(p.add(0x18))),
    gender:p.add(0x20).readS32(),level:p.add(0x24).readS32(),attribute_template_id:p.add(0x28).readS32(),type:p.add(0x30).readS32(),show_type:p.add(0x34).readS32(),
    avatar_id:p.add(0xc4).readS32(),offset_z:p.add(0xc8).readFloat(),detail_level:p.add(0xcc).readS32(),scale_xy:p.add(0xe0).readFloat(),scale_z:p.add(0xe4).readFloat(),
    default_dialog:safe(()=>pointerString(p.add(0x178))),default_subtitle:safe(()=>pointerString(p.add(0x180))),hide_condition:safe(()=>pointerString(p.add(0x190))),
    interactive_type:p.add(0x1f4).readS32(),use_position_directly:p.add(0x228).readU8(),custom_face:p.add(0x240).readU8(),custom_career:p.add(0x244).readS32(),custom_gender:p.add(0x248).readS32(),custom_fashion_set:p.add(0x24c).readS32(),selectable:p.add(0x27c).readU8()});
   if(rows.length===100){send({kind:'npc_definition_batch',rows});rows=[];}
  }
  if(rows.length)send({kind:'npc_definition_batch',rows});
  send({kind:'npc_definition_done',count:filtered,filtered_count:filtered,total_count:n});
 }catch(e){send({kind:'npc_definition_error',error:String(e)});}
 // Discover only the proved class, not heuristic row-layout matches.
 // 3078191 sets NpcFuncListTable primary vtable to56E7A10.
 const wanted=at(0x56e7a10),found=new Set();
 for(let off=0x100;off<=0x6000;off+=8){
  const manager=safe(()=>world.add(off).readPointer());
  if(manager===null||manager.isNull()||found.has(String(manager)))continue;
  const vtable=safe(()=>manager.readPointer());if(vtable===null||!vtable.equals(wanted))continue;
  found.add(String(manager));
  try{
   const [b,n]=bounds(manager,0xa0,0xd0);let rows=[];
   send({kind:'npc_function_table',world_offset:off,manager:String(manager),count:n,stride:0xd0});
   for(let i=0;i<n;i++){
    const p=b.add(i*0xd0);
    const row={id:p.readS32(),text:safe(()=>sso(p.add(8))),type:p.add(0xb8).readS32(),params:Array.from({length:4},(_,j)=>p.add(0xbc+4*j).readS32()),event_group_id:p.add(0xcc).readS32()};
    if(n<=5000)row.condition_words=Array.from({length:40},(_,j)=>p.add(0x18+j*4).readU32());
    rows.push(row);
    if(rows.length===100){send({kind:'npc_function_batch',rows});rows=[];}
   }
   if(rows.length)send({kind:'npc_function_batch',rows});
   send({kind:'npc_function_done',world_offset:off,count:n});
  }catch(e){send({kind:'npc_function_error',world_offset:off,error:String(e)});}
 }
 if(!found.size)send({kind:'npc_function_error',error:'proved NpcFuncListTable manager not found in bounded world fields'});
 send({kind:'npc_resource_read_done'});
})();
