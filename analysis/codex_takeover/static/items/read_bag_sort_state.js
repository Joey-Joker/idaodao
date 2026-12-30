// Pure bounded memory snapshot. No hooks, native calls, writes or observers.
// Optional BAG_SORT_ACTOR decimal string; otherwise returns <=8 component6 owners.
(() => {
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base;
 const at=va=>base.add(va-0x400000),safe=f=>{try{return f();}catch(e){return {error:String(e)};}};
 const want=globalThis.BAG_SORT_ACTOR===undefined?null:String(globalThis.BAG_SORT_ACTOR);
 const xor=p=>(p.readU32()^0xa59cf5b6)|0;
 const hex=(p,n)=>Array.from(new Uint8Array(p.readByteArray(n)),x=>x.toString(16).padStart(2,'0')).join('');
 function item(manager,id){
  const n=manager.add(0x38).readU32(),b=manager.add(0x30).readPointer();
  if(n<1||n>100000)throw Error('item hash bounds');
  const sentinel=b.add(n*8).readPointer(),seen=new Set();let q=b.add((id%n)*8).readPointer();
  while(!q.isNull()&&!q.equals(sentinel)&&!seen.has(String(q))&&seen.size<1000){
   seen.add(String(q));if(q.readU32()===id){const p=q.add(8).readPointer();
    if(p.isNull())return null;return {pointer:String(p),runtimeId:p.add(0x14).readU32(),guid:p.add(0x18).readU64().toString(),template:p.add(0x20).readU32(),flags38:p.add(0x38).readU8(),container44:p.add(0x44).readU8(),position48:p.add(0x48).readS32(),nativeSlot4C:p.add(0x4c).readS32(),count78:p.add(0x78).readU16(),resource:String(p.add(8).readPointer())};}
   q=q.add(0x10).readPointer();
  }return null;
 }
 function cell(ui,pos){
  const b=ui.add(0x48).readPointer(),e=ui.add(0x50).readPointer(),n=e.sub(b).toInt32()/8;
  if(!Number.isInteger(n)||n<0||n>10000)throw Error('UI grid vector bounds');
  if(pos<0||pos>=n)return {index:pos,outsideVector:true,total:n};
  const p=b.add(pos*8).readPointer();if(p.isNull())return {index:pos,null:true,total:n};
  return {index:pos,total:n,object:String(p),type10:p.add(0x10).readS32(),gridIndex18:p.add(0x18).readS32(),emptyFlag38:p.add(0x38).readU8(),head50:hex(p,0x50)};
 }
 try{
  const world=at(0x6ee5058).readPointer(),im=world.add(0x128).readPointer(),ui=at(0x67ef868).readPointer();
  const types=at(0x64396a0).add(8).readPointer(),m=types.add(6*8).readPointer(),n=m.add(0x18).readU32(),b=m.add(0x10).readPointer();
  if(n<1||n>100000)throw Error('component6 hash bounds');
  const sentinel=b.add(n*8).readPointer(),seen=new Set(),owners=[];
  for(let i=0;i<n;i++){let q=b.add(i*8).readPointer();while(!q.isNull()&&!q.equals(sentinel)&&!seen.has(String(q))&&seen.size<20000){seen.add(String(q));const actor=q.readU64().toString();if((want===null||actor===want)&&owners.length<8){
    const p=q.add(8).readPointer(),slots=p.add(0x10).readPointer(),end=p.add(0x18).readPointer(),allocationEnd=p.add(0x20).readPointer(),capacity=xor(p.add(0x28)),maximum=xor(p.add(0x2c));
    const sizeBytes=end.sub(slots).toInt32(),allocationBytes=allocationEnd.sub(slots).toInt32(),size=sizeBytes/4;
    const header={actor,component:String(p),vtable:safe(()=>String(p.readPointer())),raw60:safe(()=>hex(p,0x60)),slotBegin10:String(slots),slotEnd18:String(end),slotAllocationEnd20:String(allocationEnd),sizeBytes,allocationBytes,nativeSize:size,current28:capacity,maximum2C:maximum};
    send({kind:'bag_sort_native_component_header',...header});
    if(!Number.isInteger(size)||size<0||size>10000||allocationBytes<sizeBytes||allocationBytes>40000)throw Error('native slot vector bounds: '+JSON.stringify(header));
    const positions=[0,31,32,331,351],keys=[...new Set([0,31,32,351,...positions.map(x=>x+51)])],selected=[];
    function slot(k){if(k<0||k>=size)return {nativeIndex:k,outsideVector:true};const id=slots.add(k*4).readU32();return {nativeIndex:k,bagPosition:k>=51?k-51:null,runtimeId:id,item:safe(()=>item(im,id))};}
    for(const key of keys)selected.push(slot(key));
    const occupied=[];for(let k=51;k<Math.min(size,831)&&occupied.length<256;k++){const id=slots.add(k*4).readU32();if(id!==0&&id!==0xffffffff){const x=slot(k);if(x.item!==null)occupied.push(x);}}
    owners.push({...header,slotArray:String(slots),nativeSize:size,field30:xor(p.add(0x30)),selected,occupiedBagAndOverflow:occupied,occupiedTruncated:occupied.length===256,uiCells:positions.map(pos=>safe(()=>cell(ui,pos)))});
   }q=q.add(0x10).readPointer();}}
  send({kind:'bag_sort_native_snapshot',requestedActor:want,world:String(world),itemManager:String(im),uiManager:String(ui),componentBuckets:n,componentNodes:seen.size,owners});
 }catch(e){send({kind:'bag_sort_native_snapshot_error',error:String(e)});}
})();
