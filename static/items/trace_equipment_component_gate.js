// Gate-only lookup observer. Return-address filter avoids unrelated lookups.
(() => {
const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000);
const watched=new Map([[String(at(0x2574e38)),6],[String(at(0x2574e73)),10],[String(at(0x2574ea8)),1]]),counts=new Map();
Interceptor.attach(at(0x19d58f0),{onEnter(a){const key=String(this.returnAddress);this.kind=watched.get(key);this.yes=this.kind!==undefined&&(counts.get(key)||0)<2;if(this.yes){counts.set(key,(counts.get(key)||0)+1);this.rid=String(a[1]);}},onLeave(r){if(this.yes)send({kind:'equipment_component_gate',timeMs:Date.now(),component:this.kind,actorRID:this.rid,result:String(r)});}});
send({kind:'equipment_component_gate_ready'});
})();
