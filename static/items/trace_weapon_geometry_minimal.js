// Three bounded, read-only hooks below the proven bag/Fashion initialization.
(() => {
const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000);
const safe=f=>{try{return f();}catch(e){return String(e);}};
const emit=x=>send(Object.assign({timeMs:Date.now()},x));
const str=p=>safe(()=>({pointer:String(p),text:p.isNull()?null:(p.readCString(192).match(/^[\x20-\x7e]*/)||[''])[0]}));
const ids=p=>safe(()=>Array.from({length:51},(_,i)=>p.add(i*4).readS32()));
const states=new Set(),rows=new Set();let submissions=0;
function actor(p){return {pointer:String(p),e24:safe(()=>p.add(0xe24).readU8()),e25:safe(()=>p.add(0xe25).readU8()),bodyType:safe(()=>p.add(0xce8).readS32()),show9d:safe(()=>Array.from(new Uint8Array(p.add(0x9d0).readByteArray(8)))),showA20:safe(()=>Array.from(new Uint8Array(p.add(0xa20).readByteArray(4)))),weaponZ:safe(()=>p.add(0x474).readU32()),weaponF:safe(()=>p.add(0x478).readU32())};}
function equip(p){return safe(()=>({id:p.readU32(),name:str(p.add(8).readPointer()),models:Object.fromEntries([0x480,0x488,0x490,0x498,0x4a0].map(o=>[o.toString(16),str(p.add(o).readPointer())]))}));}
// Pure read of the two selected EquipmentTable rows before any native lookup.
try{const w=at(0x6ee5058).readPointer(),m=w.add(0x298).readPointer(),b=m.add(0x78).readPointer(),e=m.add(0x80).readPointer(),n=e.sub(b).toInt32()/0x6e8;if(n>0&&n<50000&&Number.isInteger(n))for(let i=0;i<n;i++){const p=b.add(i*0x6e8),id=p.readU32();if(id===6201001||id===6202001)emit({kind:'weapon_geometry_resource',resource:equip(p)});}}catch(e){emit({kind:'weapon_geometry_resource_error',error:String(e)});}
Interceptor.attach(at(0x2577aa0),{onEnter(a){this.actor=a[0];this.ids=a[3];const state={kind:'weapon_compose_enter',actor:actor(a[0]),demographics:safe(()=>Array.from(new Uint8Array(a[1].readByteArray(14)))),ids:ids(a[3]),mode:safe(()=>this.context.rsp.add(40).readU32())};const key=JSON.stringify(state);this.yes=states.size<12&&!states.has(key);if(this.yes){states.add(key);state.stack=safe(()=>Thread.backtrace(this.context,Backtracer.ACCURATE).slice(0,12).map(String));state.localUnit=safe(()=>String(at(0x6ee5058).readPointer().add(0x130).readPointer()));emit(state);}},onLeave(r){if(this.yes)emit({kind:'weapon_compose_return',result:r.toInt32()&255,actor:actor(this.actor),finalIds:ids(this.ids)});}});
Interceptor.attach(at(0x2574560),{onEnter(a){this.id=a[0].toUInt32();this.caller=String(this.returnAddress);this.yes=(this.id===6201001||this.id===6202001)&&!rows.has(this.id);},onLeave(r){if(this.yes){rows.add(this.id);emit({kind:'weapon_geometry_lookup',id:this.id,caller:this.caller,result:String(r),resource:r.isNull()?null:equip(r)});}}});
Interceptor.attach(at(0x188dc20),{onEnter(a){this.actor=a[0];this.yes=++submissions<=12;if(this.yes){const n=a[2].toInt32();emit({kind:'weapon_avatar_submit',actor:actor(a[0]),count:n,caller:String(this.returnAddress),part:safe(()=>this.context.rsp.add(48).readS32()),pairs:safe(()=>n>=0&&n<=64?Array.from({length:n},(_,i)=>({first:str(a[1].add(i*16).readPointer()),second:str(a[1].add(i*16+8).readPointer())})):[])});}},onLeave(r){if(this.yes)emit({kind:'weapon_avatar_submit_return',result:r.toInt32()&255,actor:actor(this.actor)});}});
emit({kind:'weapon_geometry_trace_ready'});
})();
