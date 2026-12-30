// Read-only observation of item creation and native slot registration.
(() => {
const base=Process.getModuleByName('WuXia_Client_dx12.exe').base;
const at=v=>base.add(v-0x400000);
const safe=f=>{try{return f();}catch(e){return String(e);}};
function item(p){return safe(()=>({pointer:String(p),resource:String(p.add(8).readPointer()),
 id:p.add(0x20).readU32(),guid:p.add(0x18).readU64().toString(),
 container:p.add(0x44).readU8(),position:p.add(0x48).readS32(),nativeSlot:p.add(0x4c).readS32(),
 count:p.add(0x78).readU16(),resourceID:p.add(8).readPointer().isNull()?null:p.add(8).readPointer().readU32()}));}
for(const [va,name] of [[0x24767c0,'create_registered_item'],[0x1ded240,'item_special_gate'],[0x3770460,'bag_slot_lookup']]){
let count=0;
Interceptor.attach(at(va),{onEnter(a){this.yes=++count<=40;this.first=a[0];this.second=a[1];if(this.yes)send({kind:'bag_landing_enter',name,rcx:String(a[0]),rdx:String(a[1]),r8:String(a[2]),r9:String(a[3])});},
onLeave(r){if(this.yes)send({kind:'bag_landing_return',name,result:String(r),item:(name!=='item_special_gate'&&!r.isNull())?item(r):null});}});
}
Interceptor.attach(at(0x1d41692),{onEnter(){const c=this.context;const bag=c.r15;send({kind:'bag_before_insert',bag:String(bag),item:item(c.r14),slotInsertFunction:safe(()=>String(bag.readPointer().add(0x20).readPointer()))});}});
Interceptor.attach(at(0x1d4169e),{onEnter(){const c=this.context;send({kind:'bag_after_insert',item:item(c.r14),bag:safe(()=>({pointer:String(c.r15),head:Array.from(new Uint8Array(c.r15.readByteArray(0xd0))),slot51:c.r15.add(0x10).readPointer().add(51*4).readS32(),slot52:c.r15.add(0x10).readPointer().add(52*4).readS32(),validateFunction:String(c.r15.readPointer().add(0x30).readPointer())}))});}});
send({kind:'bag_landing_observers_ready'});
})();
