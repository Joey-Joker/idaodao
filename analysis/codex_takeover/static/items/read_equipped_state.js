// Snapshot only: no hooks, native calls, or writes to game state.
(() => {
const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000);
const safe=f=>{try{return f();}catch(e){return String(e);}};
function item(p){return safe(()=>({pointer:String(p),resource:String(p.add(8).readPointer()),id:p.add(0x20).readU32(),guid:p.add(0x18).readU64().toString(),runtimeId:p.add(0x14).readU32(),container:p.add(0x44).readU8(),position:p.add(0x48).readS32(),nativeSlot:p.add(0x4c).readS32(),resourceID:p.add(8).readPointer().isNull()?null:p.add(8).readPointer().readU32(),head:safe(()=>Array.from(new Uint8Array(p.add(0x78).readByteArray(20))))}));}
try{
 const world=at(0x6ee5058).readPointer(),manager=world.add(0x128).readPointer(),unit=world.add(0x130).readPointer();
 const buckets=manager.add(0x30).readPointer(),n=manager.add(0x38).readU32();
 if(n>100000||n===0)throw Error('invalid bucket count '+n);
 const sentinel=buckets.add(n*8).readPointer(),visited=new Set(),items=[];
 for(let i=0;i<n;i++){
  let q=buckets.add(i*8).readPointer();
  while(!q.isNull()&&!q.equals(sentinel)&&!visited.has(String(q))&&visited.size<10000){
   visited.add(String(q));const p=q.add(8).readPointer();
   if(!p.isNull()&&items.length<256)items.push(item(p));
   q=q.add(0x10).readPointer();
  }
 }
 send({kind:'equipped_state_snapshot',world:String(world),manager:String(manager),unit:String(unit),unitEquipmentDirty:safe(()=>unit.add(0x3bd1).readU8()),unit1518:safe(()=>unit.add(0x1518).readU8()),unitBC4:safe(()=>unit.add(0xbc4).readU32()),buckets:n,visited:visited.size,items});
}catch(e){send({kind:'equipped_state_snapshot_error',error:String(e)});}
})();
