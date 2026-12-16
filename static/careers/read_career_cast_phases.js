// One-shot bounded pure table reads; no hooks, timers, native calls or writes.
(() => {
const targets=[{"career":0,"skill":18101101,"behavior":181011},{"career":0,"skill":18102001,"behavior":181020},{"career":0,"skill":18105001,"behavior":181050},{"career":0,"skill":18106001,"behavior":181060},{"career":0,"skill":18108001,"behavior":181080},{"career":0,"skill":18109001,"behavior":181020},{"career":0,"skill":18109501,"behavior":181095},{"career":0,"skill":18110001,"behavior":181101},{"career":1,"skill":16101001,"behavior":161011},{"career":1,"skill":16102001,"behavior":161020},{"career":1,"skill":16103001,"behavior":161030},{"career":1,"skill":16105001,"behavior":161051},{"career":1,"skill":16106001,"behavior":161060},{"career":1,"skill":16107001,"behavior":161070},{"career":1,"skill":16108001,"behavior":161080},{"career":1,"skill":16109001,"behavior":161090},{"career":1,"skill":16111001,"behavior":161110},{"career":1,"skill":16112001,"behavior":161120},{"career":1,"skill":16113001,"behavior":161131},{"career":2,"skill":15301001,"behavior":153026},{"career":2,"skill":15303101,"behavior":153041},{"career":2,"skill":15304001,"behavior":153031},{"career":2,"skill":15305001,"behavior":153060},{"career":2,"skill":15306101,"behavior":153070},{"career":2,"skill":15307001,"behavior":153080},{"career":2,"skill":15308001,"behavior":153093},{"career":2,"skill":15309001,"behavior":153100},{"career":2,"skill":15310001,"behavior":153110},{"career":2,"skill":15311001,"behavior":153120},{"career":2,"skill":15314001,"behavior":153141},{"career":3,"skill":13106001,"behavior":131060},{"career":3,"skill":13112001,"behavior":131120},{"career":3,"skill":13118101,"behavior":131181},{"career":4,"skill":14103001,"behavior":141030},{"career":4,"skill":14108001,"behavior":141160},{"career":4,"skill":14109001,"behavior":141090},{"career":4,"skill":14110001,"behavior":141100},{"career":4,"skill":14111001,"behavior":141110},{"career":4,"skill":14112001,"behavior":141120},{"career":4,"skill":14113001,"behavior":141130},{"career":4,"skill":14114001,"behavior":141071},{"career":4,"skill":14119001,"behavior":141195},{"career":4,"skill":14122001,"behavior":141043},{"career":5,"skill":17100101,"behavior":171001},{"career":5,"skill":17103001,"behavior":171030},{"career":5,"skill":17105001,"behavior":171051},{"career":5,"skill":17106001,"behavior":171060},{"career":5,"skill":17107001,"behavior":171078},{"career":5,"skill":17111001,"behavior":171110},{"career":5,"skill":17121901,"behavior":171301},{"career":6,"skill":11001800,"behavior":11002001},{"career":6,"skill":11003101,"behavior":11003101},{"career":6,"skill":11005000,"behavior":11005000},{"career":6,"skill":11007001,"behavior":11007001},{"career":6,"skill":11010000,"behavior":11010000},{"career":6,"skill":11013002,"behavior":11004201},{"career":6,"skill":11015001,"behavior":11015001},{"career":7,"skill":12101001,"behavior":121010},{"career":7,"skill":12109001,"behavior":121091},{"career":7,"skill":12110001,"behavior":121100},{"career":7,"skill":12113001,"behavior":121130},{"career":7,"skill":12115001,"behavior":121150},{"career":7,"skill":12116001,"behavior":121160},{"career":7,"skill":12118001,"behavior":121180},{"career":7,"skill":12120001,"behavior":121200},{"career":7,"skill":12121001,"behavior":121211},{"career":8,"skill":19030001,"behavior":19030503},{"career":8,"skill":19104001,"behavior":19104001},{"career":8,"skill":19106001,"behavior":19106101},{"career":8,"skill":19120001,"behavior":19120001},{"career":8,"skill":19170201,"behavior":19160301},{"career":8,"skill":19190001,"behavior":19111011},{"career":8,"skill":19191001,"behavior":19111012},{"career":8,"skill":19200001,"behavior":19200001},{"career":9,"skill":20002001,"behavior":20010001},{"career":9,"skill":20003001,"behavior":20003001},{"career":9,"skill":20006001,"behavior":20006001},{"career":9,"skill":20007001,"behavior":20007001},{"career":9,"skill":20012001,"behavior":20012001},{"career":9,"skill":20013001,"behavior":20013001},{"career":9,"skill":20014001,"behavior":20012101},{"career":9,"skill":20015003,"behavior":20015004},{"career":10,"skill":11114000,"behavior":11104000},{"career":10,"skill":11119001,"behavior":11119001},{"career":10,"skill":11121001,"behavior":11121501},{"career":10,"skill":11123101,"behavior":11123101},{"career":10,"skill":11124001,"behavior":11124001},{"career":10,"skill":11126001,"behavior":11126001},{"career":10,"skill":11127001,"behavior":11127001},{"career":10,"skill":11128001,"behavior":11128001},{"career":10,"skill":11131001,"behavior":11131001},{"career":11,"skill":11141007,"behavior":20182874},{"career":11,"skill":11141022,"behavior":11141022},{"career":11,"skill":11141032,"behavior":11141032},{"career":11,"skill":11141037,"behavior":11141037},{"career":11,"skill":11141045,"behavior":11141045},{"career":11,"skill":11141047,"behavior":11141047},{"career":11,"skill":11141068,"behavior":11141068},{"career":11,"skill":11141076,"behavior":11141076},{"career":12,"skill":11150301,"behavior":11150301},{"career":12,"skill":11150702,"behavior":11150702},{"career":12,"skill":11150901,"behavior":11150901},{"career":12,"skill":11151101,"behavior":11151101},{"career":12,"skill":11151301,"behavior":11151301},{"career":12,"skill":11151601,"behavior":11151601},{"career":13,"skill":11160101,"behavior":11161301},{"career":13,"skill":11160201,"behavior":11160201},{"career":13,"skill":11160801,"behavior":11161001},{"career":13,"skill":11161101,"behavior":11160601},{"career":13,"skill":11161301,"behavior":11170009},{"career":13,"skill":11161601,"behavior":11170003},{"career":13,"skill":11161801,"behavior":11170014},{"career":13,"skill":11161901,"behavior":11170041},{"career":13,"skill":11163501,"behavior":11170047}];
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
