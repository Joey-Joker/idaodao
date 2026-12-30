// One-shot bounded pure table reads; no hooks, timers, native calls or writes.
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
    if(++total>500000)throw Error('hash scan limit');
    const id=p.readU32();if(wanted.has(id))found.set(id,p.add(8).readPointer());
    p=p.add(16).readPointer();
   }
  }
  return found;
 };
 const vector=(a,stride,max)=>{
  const b=a.readPointer(),e=a.add(8).readPointer(),bytes=e.sub(b).toInt32();
  if(bytes<0||bytes>stride*max||bytes%stride)throw Error('vector bounds');
  return Array.from({length:bytes/stride},(_,i)=>b.add(i*stride));
 };
 const defs=table(world.add(0x190).readPointer(),0x90,new Set(targets.map(x=>x.skill)));
 const behaviors=table(world.add(0x1a0).readPointer(),0x98,new Set(targets.map(x=>x.behavior)));
 let total=0,failed=0,caseCount=0;const missing=[];
 for(const t of targets){
  const d=defs.get(t.skill),p=behaviors.get(t.behavior);
  if(!d||!p||d.isNull()||p.isNull()){missing.push({career:t.career,skill:t.skill,behavior:t.behavior});continue;}
  const out={kind:'career_cast_phase',career:t.career,skill:t.skill,behavior:t.behavior,
   castType:d.add(0x54).readU32(),castLengthMs:d.add(0x5c).readFloat(),phases:[]};
  try {
   for(const el of vector(p.add(0x60),0x68,64)){
    const phase={usage:el.readU32(),animationCount:0,enabledAnimationCount:0,cases:[]};out.phases.push(phase);
    // Attacker phases determine caster animation. Do not include defender effects.
    for(const st of vector(el.add(8),0x60,64))for(const cs of vector(st.add(0x48),0x58,32)){
     if(++caseCount>100000)throw Error('global case limit');
     const a=cs.add(8),ptrs=vector(a.add(8),8,1024),types=vector(a.add(0x20),4,128);
     let ix=0;const row={strikeTime:st.readFloat(),strikeType:st.add(4).readU32(),caseType:cs.readU32(),animationCount:0,enabledAnimationCount:0,animations:[]};
     for(const q of types){
      const type=q.readU8(),n=q.add(2).readU16();if(ix+n>ptrs.length)throw Error('compact bounds');
      if(type===0){for(let j=0;j<n;j++){
       const ev=ptrs[ix+j].readPointer(),enabled=ev.add(10).readU8();
       row.animationCount++;if(enabled)row.enabledAnimationCount++;
       row.animations.push({enabled,leftTime:ev.add(12).readFloat(),duration:ev.add(16).readFloat()});
      }}
      ix+=n;
     }
     phase.animationCount+=row.animationCount;phase.enabledAnimationCount+=row.enabledAnimationCount;
     phase.cases.push(row);
    }
   }
  }catch(e){out.error=String(e);failed++;}
  send(out);total++;
 }
 send({kind:'career_cast_phase_scan_done',targetCount:targets.length,total,failed,caseCount,missing});
}catch(e){send({kind:'career_cast_phase_scan_done',error:String(e)});}
})();
