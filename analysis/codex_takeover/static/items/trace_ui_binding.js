// Read-only C++ slot -> Flash binding diagnostics; no native calls or writes.
(() => {
const base=Process.getModuleByName('WuXia_Client_dx12.exe').base;
const at=v=>base.add(v-0x400000), safe=f=>{try{return f();}catch(e){return String(e);}};
const counts={}, methods={}, tracked=new Set();
function binding(p){return safe(()=>{const q=p.add(0x10).readPointer().isNull()?p.readPointer():p.add(0x10).readPointer();return {wrapper:String(p),value:String(q),type:q.isNull()?null:q.add(0x18).readU32(),interface:q.isNull()?null:String(q.add(0x10).readPointer())};});}
function slot(p){return safe(()=>({pointer:String(p),type:p.add(0x10).readU32(),kind:p.add(0x14).readU32(),guid:p.add(0x60).readU64().toString(),id:p.add(0x70).readU32(),dirty68:p.add(0x68).readU8(),dirty74:p.add(0x74).readU8(),count:p.add(0x78).readU32(),binding:binding(p.add(0x20)),update:String(p.readPointer().add(0x1d0).readPointer())}));}
function snap(){send({kind:'ui_binding_snapshot',slots:safe(()=>{let mgr=at(0x67ef868).readPointer(),beg=mgr.add(0x48).readPointer(),end=mgr.add(0x50).readPointer();let n=end.sub(beg).toInt32()/8;return {manager:String(mgr),n,first:Array.from({length:Math.min(n,4)},(_,i)=>{let p=beg.add(i*8).readPointer();tracked.add(String(p));return slot(p);})};}),gates:safe(()=>({uiGlobalFreeze:at(0x67ed1a3).readU8(),stateManager:String(at(0x67ef690).readPointer()),stateFreeze:at(0x67ef690).readPointer().add(0x50).readU8()})),counts,methods});}
Interceptor.attach(at(0x191d980),{onEnter(a){counts.slotTick=(counts.slotTick||0)+1;const p=a[0];if(tracked.has(String(p))){counts.trackedTick=(counts.trackedTick||0)+1;if(counts.trackedTick<=8)send({kind:'ui_slot_tick',slot:slot(p)});}}});
Interceptor.attach(at(0x191d920),{onEnter(a){this.p=a[0];this.yes=(counts.setItem=(counts.setItem||0)+1)<=12;},onLeave(){if(this.yes)send({kind:'ui_set_item_return',slot:slot(this.p)});}});
Interceptor.attach(at(0x18a29e0),{onEnter(a){counts.bridgeCalls=(counts.bridgeCalls||0)+1;this.method=safe(()=>a[1].readUtf8String());let m=methods[this.method]||(methods[this.method]={calls:0,ok:0,fail:0});m.calls++;this.yes=m.calls<=2&&Object.keys(methods).length<=100;this.bound=this.yes?binding(a[0]):null;},onLeave(r){let m=methods[this.method];r.toInt32()?m.ok++:m.fail++;if(this.yes)send({kind:'ui_bridge_return',method:this.method,result:r.toInt32(),binding:this.bound});}});
for(const [v,n] of [[0x1af56e0,'managerTick'],[0x1cec947,'tickGateReached'],[0x1cec95f,'tickGatePassed']])Interceptor.attach(at(v),{onEnter(){counts[n]=(counts[n]||0)+1;}});
snap();setTimeout(snap,5000);setTimeout(snap,18000);send({kind:'ui_binding_observers_ready'});
})();

