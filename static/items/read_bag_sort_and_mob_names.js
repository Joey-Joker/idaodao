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

// Pure memory reads only. No native calls/hooks/writes/observer lifecycle.
// Parent supplies NPC_HEAD_RIDS (decimal strings) and optional TEMPLATE_IDS.
(() => {
const base=Process.getModuleByName('WuXia_Client_dx12.exe').base;
const at=va=>base.add(va-0x400000),safe=f=>{try{return f();}catch(e){return null;}};
const ids=new Set(globalThis.NPC_HEAD_TEMPLATE_IDS||[20105028]);
const rids=globalThis.NPC_HEAD_RIDS||[];
function sso(p){const t=p.add(15).readU8(),n=t&128?p.add(8).readU32():15-t;if(n<0||n>4096)return null;return n?(t&128?p.readPointer():p).readUtf8String(n):'';}
function qs(p){const q=p.readPointer();if(q.isNull())return null;for(let n=0;n<256;n++)if(q.add(n).readU8()===0)return q.readUtf8String(n);return null;}
function unit(m,rid){const n=m.add(0xa0).readU32(),b=m.add(0x98).readPointer();if(n<1||n>100000)return null;const end=b.add(n*8).readPointer();let q=b.add(Number(BigInt(rid)%BigInt(n))*8).readPointer();const seen=new Set();while(!q.isNull()&&!q.equals(end)&&!seen.has(String(q))&&seen.size<1000){seen.add(String(q));if(q.readU64().toString()===rid)return q.add(8).readPointer();q=q.add(0x10).readPointer();}return null;}
try{
 const world=at(0x6ee5058).readPointer(),manager=world.add(0x78).readPointer(),npcTable=world.add(0x2f8).readPointer(),b=npcTable.add(0x78).readPointer(),e=npcTable.add(0x80).readPointer(),n=e.sub(b).toInt32()/0x288;
 if(!Number.isInteger(n)||n<0||n>200000)throw Error('NpcTable bounds');
 const resources=[];
 for(let i=0;i<n;i++){const row=b.add(i*0x288),id=row.readU32();if(ids.has(id))resources.push({id,row:String(row),name:safe(()=>qs(row.add(0x10))),type:row.add(0x30).readS32(),npcShowType:row.add(0x34).readS32(),showNamePanel:row.add(0x1a4).readU8()});}
 const rows=[];
 for(const rid of rids){const u=unit(manager,rid);if(u===null){rows.push({rid,absent:true});continue;}
  const label=u.add(0x600),state=u.add(0xe48).readPointer();
  rows.push({rid,unit:String(u),template3798:safe(()=>u.add(0x3798).readS32()),npcShowType3838:safe(()=>u.add(0x3838).readS32()),
   counter1_B88:u.add(0xb88).readS32(),counter2_B8C:u.add(0xb8c).readS32(),mode3_B90:u.add(0xb90).readU8(),resourceMode0_B91:u.add(0xb91).readU8(),flagsBC4:u.add(0xbc4).readU32(),modeBEC:u.add(0xbec).readS32(),
   stateE48:String(state),stateGetterBytes:safe(()=>Array.from(new Uint8Array(state.readPointer().add(0x10).readPointer().readByteArray(8)),x=>x.toString(16).padStart(2,'0')).join('')),
   labelEnable9:label.add(9).readU8(),labelNameFlag58:label.add(0x58).readU8(),labelText60:safe(()=>sso(label.add(0x60))),labelRequestedAC:label.add(0xac).readU8(),labelHPFlag120:label.add(0x120).readU8(),modelReadyC28:safe(()=>u.add(0x578).readPointer().add(0xc28).readU8()),viewVisible2C:safe(()=>u.add(0x578).readPointer().add(0x2c).readU8())});
 }
 const settings=at(0x67f0fd0).readPointer();
 send({kind:'world_mob_name_gate',resources,rows,globalNameSettings:{object:String(settings),talkableNPC_1A6:safe(()=>settings.add(0x1a6).readU8()),attackNPC_1A7:safe(()=>settings.add(0x1a7).readU8()),specialNPC_1AB:safe(()=>settings.add(0x1ab).readU8()),globalHideName180:safe(()=>at(0x67ed180).readU8()),globalDebugForceName4AC:safe(()=>at(0x67ed3e0).readPointer().add(0x4ac).readU8())}});
}catch(e){send({kind:'world_mob_name_gate_error',error:String(e)});}
})();
