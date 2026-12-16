// Read-only resources and actual avatar model lookups while a skill draws arms.
(() => {
const base=Process.getModuleByName('WuXia_Client_dx12.exe').base;
const at=v=>base.add(v-0x400000),safe=f=>{try{return f();}catch(e){return String(e);}};
const text=(p,o)=>safe(()=>p.add(o).readPointer().readUtf8String());
const vec=(p,o)=>safe(()=>{const b=p.add(o).readPointer(),e=p.add(o+8).readPointer(),n=e.sub(b).toInt32()/4;return n>=0&&n<100?Array.from({length:n},(_,i)=>b.add(4*i).readS32()):n;});
for(const tableOffset of [0x298,0x2b0])try{
 const world=at(0x6ee5058).readPointer(),mgr=world.add(tableOffset).readPointer();
 const beg=mgr.add(0x78).readPointer(),end=mgr.add(0x80).readPointer(),n=end.sub(beg).toInt32()/0x6e8;
 if(n<=0||n>500000||!Number.isInteger(n))throw Error('invalid item table size '+n);
 let total=0;
 for(let i=0;i<n;i++){
  const p=beg.add(i*0x6e8),career=p.add(0x2cc).readS32(),min=p.add(0x18).readS32(),id=p.readU32();
  const itemName=text(p,8);
  const careers=vec(p,0x2d0),positions=vec(p,0x2a8);
  const careerWeapon=Array.isArray(careers)&&careers.includes(2)&&Array.isArray(positions)&&positions.some(x=>x===0||x===1);
  if((min<=30&&((typeof itemName==='string'&&/[枪弓]/.test(itemName))||careerWeapon)&&total<80)||[6201256,6202256,6202001,6202002].includes(id)){
   send({kind:'weapon_equipment_candidate',tableOffset,id,name:itemName,career,careerArray:safe(()=>{const b=p.add(0x2d0).readPointer(),e=p.add(0x2d8).readPointer(),n=e.sub(b).toInt32()/4;return n>=0&&n<30?Array.from({length:n},(_,i)=>b.add(4*i).readS32()):n;}),min,max:p.add(0x1c).readS32(),typeParam:p.add(0x288).readS32(),martialArtDemand:vec(p,0x20),positions:vec(p,0x2a8),positionPlaces:vec(p,0x290),durability:p.add(0x2ec).readS32(),head:safe(()=>Array.from(new Uint8Array(p.readByteArray(128)))),explain:text(p,0x4d0)});total++;
  }
 }
 send({kind:'weapon_resource_scan_done',tableOffset,n,total});
}catch(e){send({kind:'weapon_resource_scan_error',error:String(e)});}

})();

