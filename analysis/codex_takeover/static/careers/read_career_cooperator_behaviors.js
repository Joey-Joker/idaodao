// Bounded one-shot resource reads. No hooks, timers, native calls or writes.
// Four behavior groups follow read_zhenwu_shadow_behaviors.js.
(() => {
const targets=__TARGETS__;
try {
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base;
 const world=base.add(0x6ae5058).readPointer();
 const table=(mgr,off,wanted)=>{
  const h=mgr.add(off),b=h.add(8).readPointer(),n=h.add(16).readU32();
  if(n<1||n>1000000)throw Error('hash bounds');
  const found=new Map(),seen=new Set();let total=0;
  for(let i=0;i<n;i++){
   let p=b.add(i*8).readPointer();
   for(let j=0;j<10000&&!p.isNull();j++){
    if(seen.has(String(p)))break;seen.add(String(p));
    if(++total>500000)throw Error('hash scan bounds');
    const id=p.readU32();if(wanted.has(id))found.set(id,p.add(8).readPointer());
    p=p.add(16).readPointer();
   }
  }
  return found;
 };
 const vector=(a,stride,max)=>{
  const b=a.readPointer(),e=a.add(8).readPointer(),n=e.sub(b).toInt32();
  if(n<0||n>max*stride||n%stride)throw Error('vector bounds');
  return Array.from({length:n/stride},(_,i)=>b.add(i*stride));
 };
 const defs=table(world.add(0x190).readPointer(),0x90,new Set(targets.map(t=>t.skill)));
 const behaviors=table(world.add(0x1a0).readPointer(),0x98,new Set(targets.map(t=>t.behavior)));
 let total=0,failed=0,eventCount=0;const missing=[];
 for(const t of targets){
  const d=defs.get(t.skill),p=behaviors.get(t.behavior);
  if(!d||!p||d.isNull()||p.isNull()){missing.push({...t,definitionFound:!!d,behaviorFound:!!p});continue;}
  const out={kind:'career_cooperator_behavior',...t,events:[]};
  try{
   out.loadedBehavior=d.add(0x1a0).readU32();out.loadedCooperatorType=d.add(0xb0).readS32();
   if(out.loadedBehavior!==t.behavior||out.loadedCooperatorType!==t.cooperatorType)throw Error('saved/live skill resource mismatch');
   out.direction=d.add(0xc8).readU32();out.directionOffset=d.add(0xcc).readFloat();
   for(const el of vector(p.add(0x60),0x68,64)){
    for(const [group,off] of [['attacker',8],['defender',0x20],['puppet',0x38],['affected',0x50]]){
     for(const st of vector(el.add(off),0x60,64))for(const cs of vector(st.add(0x48),0x58,32)){
      const a=cs.add(8),ptrs=vector(a.add(8),8,1024),types=vector(a.add(0x20),4,128);let ix=0;
      for(const q of types){
       const type=q.readU8(),n=q.add(2).readU16();if(ix+n>ptrs.length)throw Error('compact bounds');
       for(let z=0;z<n;z++){
        const ev=ptrs[ix++].readPointer();
        if(out.events.length>=4096||++eventCount>100000)throw Error('event bounds');
        const x={group,usage:el.readU32(),strikeTime:st.readFloat(),strikeType:st.add(4).readU32(),caseType:cs.readU32(),
         type,signature:ev.add(8).readU16(),enabled:ev.add(10).readU8(),leftTime:ev.add(12).readFloat(),duration:ev.add(16).readFloat(),
         vtableVA:String(ev.readPointer().sub(base).add(0x400000)),rawWords:Array.from({length:16},(_,i)=>ev.add(i*4).readU32())};
        if(type===80)x.adjustLength=ev.add(20).readFloat();
        if(type===6)Object.assign(x,{dashType:ev.add(20).readU32(),target:ev.add(24).readU32(),distance:ev.add(28).readFloat()});
        out.events.push(x);
       }
      }
     }
    }
   }
  }catch(e){out.error=String(e);failed++;}
  send(out);total++;
 }
 send({kind:'career_cooperator_scan_done',targetCount:targets.length,total,failed,eventCount,missing});
}catch(e){send({kind:'career_cooperator_scan_done',error:String(e)});}
})();
