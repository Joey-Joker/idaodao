// Read-only resources and actual avatar model lookups while a skill draws arms.
(() => {
const base=Process.getModuleByName('WuXia_Client_dx12.exe').base;
const at=v=>base.add(v-0x400000),safe=f=>{try{return f();}catch(e){return String(e);}};
const text=(p,o)=>safe(()=>p.add(o).readPointer().readUtf8String());
const vec=(p,o)=>safe(()=>{const b=p.add(o).readPointer(),e=p.add(o+8).readPointer(),n=e.sub(b).toInt32()/4;return n>=0&&n<100?Array.from({length:n},(_,i)=>b.add(4*i).readS32()):n;});
const seen=new Set();
let equipmentCalls=0;
Interceptor.attach(at(0x2574ae0),{onEnter(a){this.out=a[1];this.unit=String(a[0]);this.yes=++equipmentCalls<=16;},onLeave(r){if(this.yes)send({kind:'weapon_equipment_model_ids',unit:this.unit,result:r.toInt32(),ids:safe(()=>Array.from({length:51},(_,i)=>this.out.add(i*4).readU32()))});}});
Interceptor.attach(at(0x2577160),{onEnter(a){if(equipmentCalls<=16)send({kind:'weapon_apply_equipment_models',unit:String(a[0]),actor:String(a[1]),ids:safe(()=>Array.from({length:51},(_,i)=>a[2].add(i*4).readU32()))});}});
Interceptor.attach(at(0x4997aa0),{onEnter(a){this.id=a[1].toInt32();this.caller=String(this.returnAddress);this.yes=!seen.has(this.id);seen.add(this.id);},onLeave(r){if(this.yes)send({kind:'weapon_avatar_lookup',id:this.id,caller:this.caller,result:String(r),head:r.isNull()?null:safe(()=>Array.from(new Uint8Array(r.readByteArray(128))))});}});
Interceptor.attach(at(0x1d42e60),{onEnter(a){send({kind:'weapon_equip_notification',args:[String(a[0]),String(a[1])],head:safe(()=>Array.from(new Uint8Array(a[0].readByteArray(24))))});}});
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
   send({kind:'weapon_equipment_candidate',tableOffset,id,name:itemName,career,careerArray:safe(()=>{const b=p.add(0x2d0).readPointer(),e=p.add(0x2d8).readPointer(),n=e.sub(b).toInt32()/4;return n>=0&&n<30?Array.from({length:n},(_,i)=>b.add(4*i).readS32()):n;}),min,max:p.add(0x1c).readS32(),typeParam:p.add(0x288).readS32(),positions:vec(p,0x2a8),positionPlaces:vec(p,0x290),durability:p.add(0x2ec).readS32(),head:safe(()=>Array.from(new Uint8Array(p.readByteArray(128)))),explain:text(p,0x4d0)});total++;
  }
 }
 send({kind:'weapon_resource_scan_done',tableOffset,n,total});
}catch(e){send({kind:'weapon_resource_scan_error',error:String(e)});}
send({kind:'weapon_display_observer_ready'});
})();



