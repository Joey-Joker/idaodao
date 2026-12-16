// Three bounded, read-only hooks. Keep the successful side visible after init.
(() => {
const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000);
const safe=f=>{try{return f();}catch(e){return String(e);}};
const ids=p=>safe(()=>Array.from({length:51},(_,i)=>p.add(i*4).readU32()));
const state=u=>({unit:String(u),unit1518:safe(()=>u.add(0x1518).readU8()),unitBC4:safe(()=>u.add(0xbc4).readU32()),equipmentDirty:safe(()=>u.add(0x3bd1).readU8())});
const emit=x=>send(Object.assign({timeMs:Date.now()},x));
const counters={refresh:[0,0],build:[0,0]};
function permit(kind,u){const ready=safe(()=>u.add(0x1518).readU8())===1;return ++counters[kind][ready?1:0]<=(ready?8:1);}
let applies=0; const buildOutcomes=new Map();
Interceptor.attach(at(0x2576fe0),{onEnter(a){this.yes=permit('refresh',a[0]);if(this.yes)emit(Object.assign({kind:'equipment_refresh_enter',actor:String(a[1]),actorVtable:safe(()=>String(a[1].readPointer())),caller:String(this.returnAddress),flags:[a[2].toInt32(),a[3].toInt32()]},state(a[0])));},onLeave(r){if(this.yes)emit({kind:'equipment_refresh_return',result:r.toInt32()&255});}});
Interceptor.attach(at(0x2574ae0),{onEnter(a){this.out=a[1];this.unit=a[0];},onLeave(r){const result=r.toInt32()&255,gate=safe(()=>this.unit.add(0x1518).readU8()),key=String(gate)+':'+result,n=(buildOutcomes.get(key)||0)+1;buildOutcomes.set(key,n);if(n<=(result?8:1))emit(Object.assign({kind:'equipment_51ids_return',result,ids:ids(this.out)},state(this.unit)));}});
Interceptor.attach(at(0x2577160),{onEnter(a){this.yes=++applies<=8;if(this.yes)emit({kind:'equipment_apply_enter',unit:String(a[0]),actor:String(a[1]),ids:ids(a[2])});},onLeave(r){if(this.yes)emit({kind:'equipment_apply_return',result:r.toInt32()&255});}});
emit({kind:'equipment_refresh_minimal_ready'});
})();
