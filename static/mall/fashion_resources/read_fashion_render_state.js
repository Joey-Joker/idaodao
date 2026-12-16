// Pure component registry traversal; no native calls/hooks/writes.
// 19D58F0 registry layout and22AFA20 exact active-set lookup are transcribed.
(() => {
const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000),safe=f=>{try{return f();}catch(e){return null;}};
try{
const world=at(0x6ee5058).readPointer(),unit=world.add(0x130).readPointer(),types=at(0x64396a0).add(8).readPointer(),manager=types.add(10*8).readPointer();
const buckets=manager.add(0x10).readPointer(),n=manager.add(0x18).readU32();if(n<1||n>100000)throw Error('component bucket bounds '+n);
const sentinel=buckets.add(n*8).readPointer(),seen=new Set(),rows=[];
const table=world.add(0x790).readPointer(),fb=table.add(0x78).readPointer(),fe=table.add(0x80).readPointer(),fn=fe.sub(fb).toInt32()/0x130,mapping=new Map();
if(!Number.isInteger(fn)||fn<0||fn>100000)throw Error('FashionTable bounds');for(let i=0;i<fn;i++){const p=fb.add(i*0x130);mapping.set(p.readS32(),p.add(4).readS32());}
for(let i=0;i<n;i++){
let q=buckets.add(i*8).readPointer();while(!q.isNull()&&!q.equals(sentinel)&&!seen.has(String(q))&&seen.size<10000){
seen.add(String(q));const p=q.add(8).readPointer();if(!p.isNull()&&rows.length<64){const active=p.add(0x1e08b2).readU8(),r={actor:q.readU64().toString(),component:String(p),active,shadowSelected:safe(()=>p.add(0x1e6038).readS32()),selected:[]};
if(active>=1&&active<=30){const s=p.add(0x1e08b3+(active-1)*0x25c);for(let slot=16;slot<=50;slot++){const id=s.add((slot-16)*4).readS32();if(id)r.selected.push({slot,set_slot:slot-16,fashion_id:id,item_id:mapping.get(id)??null});}}
rows.push(r);}q=q.add(0x10).readPointer();
}}
send({kind:'fashion_render_state',manager:String(manager),actors:rows,globalModeObject:safe(()=>String(at(0x67ef938).readPointer())),globalModeFlag21D8:safe(()=>at(0x67ef938).readPointer().add(0x21d8).readU8()),syncStateObject:safe(()=>String(at(0x67f0530).readPointer())),syncFlag08:safe(()=>at(0x67f0530).readPointer().add(8).readU8()),syncFlag0B:safe(()=>at(0x67f0530).readPointer().add(0xb).readU8()),unit:String(unit),unitEquipmentDirty:safe(()=>unit.add(0x3bd1).readU8()),unitBC4:safe(()=>unit.add(0xbc4).readU32())});
}catch(e){send({kind:'fashion_render_state_failed',error:String(e)});}
})();
