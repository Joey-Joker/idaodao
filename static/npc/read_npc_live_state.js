// Exact-build, read-only lookup of the two original nearby service NPCs.
(() => {
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000);
 const expected='448b89a00000004c8bc24c8b91980000';
 const actual=Array.from(new Uint8Array(at(0x1a52550).readByteArray(16))).map(v=>v.toString(16).padStart(2,'0')).join('');
 if(actual!==expected)throw Error('NPC lookup signature mismatch');
 const lookup=new NativeFunction(at(0x1a52550),'pointer',['pointer','uint64']);
 let done=false;
 Interceptor.attach(at(0x1b27b20),{onEnter(){
  if(done||!this.returnAddress.equals(at(0x1cec953)))return;done=true;
  const safe=f=>{try{return f();}catch(e){return {error:String(e)};}};
  const world=at(0x6ee5058).readPointer(),player=world.add(0x130).readPointer();
  const state={kind:'npc_live_state',world:String(world),player:String(player),npcs:[]};
  if(!player.isNull())Object.assign(state,{player_vtable:String(player.readPointer()),player_v388:safe(()=>String(player.readPointer().add(0x388).readPointer())),player_v388_sub20:safe(()=>String(player.add(0x20).readPointer().add(0x388).readPointer())),player_35b4:safe(()=>player.add(0x35b4).readS32()),player_bc4:safe(()=>player.add(0xbc4).readU32())});
  if(!player.isNull())Object.assign(state,{player_actor_id:safe(()=>String(player.add(0x508).readU64())),player_e38:safe(()=>player.add(0xe38).readS32()),player_e3c:safe(()=>player.add(0xe3c).readS32()),player_e40:safe(()=>player.add(0xe40).readS32()),player_e48:safe(()=>String(player.add(0xe48).readPointer())),player_state_vtable:safe(()=>String(player.add(0xe48).readPointer().readPointer()))});
  if(!player.isNull())state.player_physical_position=safe(()=>{
   let view=player.add(0x580).readPointer();if(view.isNull())view=player.add(0x578).readPointer();
   if(view.isNull()||!view.readPointer().add(0x1e8).readPointer().equals(at(0x182d240)))return null;
   const pos=view.add(0x100).readPointer().add(0x9c);
   return [pos.readFloat(),pos.add(4).readFloat(),pos.add(8).readFloat()];
  });
  for(const rid of ['726611441560162','829136233986616']){
   const row={rid,matches:[]};
   for(const offset of [0x78,0x88,0x90,0x98]){
    const manager=world.add(offset).readPointer();if(manager.isNull()||manager.add(0xa0).readU32()===0)continue;
    const object=lookup(manager,uint64(rid));
    if(!object.isNull())row.matches.push({manager_offset:offset,object:String(object),vtable:String(object.readPointer()),unavailable:object.add(0xe91).readU8(),flags_bc4:object.add(0xbc4).readU32()});
   }
   state.npcs.push(row);
  }
  send(state);
 }});
 send({kind:'npc_live_state_waiting'});
})();
