// Pure bounded reads. Generated from exact currently learned and branch resources.
(() => {
const targets=[{"career": 1, "skill": 16105001, "behavior": 161051, "selection": {"cooperatorType": 0, "refPoint": 0, "method": 2, "connectivity": 1, "modelType": 2, "range": 0, "identity": 0, "distanceMin": 0, "distanceMax": 0}}, {"career": 1, "skill": 16105101, "behavior": 161051, "selection": {"cooperatorType": 0, "refPoint": 0, "method": 2, "connectivity": 1, "modelType": 4, "range": 600, "identity": 0, "distanceMin": 0, "distanceMax": 0}}, {"career": 1, "skill": 16105201, "behavior": 161052, "selection": {"cooperatorType": 0, "refPoint": 0, "method": 2, "connectivity": 1, "modelType": 2, "range": 350, "identity": 0, "distanceMin": 0, "distanceMax": 0}}, {"career": 1, "skill": 16105301, "behavior": 161053, "selection": {"cooperatorType": 0, "refPoint": 0, "method": 2, "connectivity": 1, "modelType": 2, "range": 450, "identity": 0, "distanceMin": 0, "distanceMax": 0}}];
try{
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,world=base.add(0x6ae5058).readPointer();
 const table=(mgr,off,wanted)=>{const h=mgr.add(off),b=h.add(8).readPointer(),n=h.add(16).readU32();if(n<1||n>1000000)throw Error('hash bounds');const found=new Map(),seen=new Set();let total=0;for(let i=0;i<n;i++){let p=b.add(i*8).readPointer();for(let j=0;j<10000&&!p.isNull();j++){if(seen.has(String(p)))break;seen.add(String(p));if(++total>500000)throw Error('scan bounds');const id=p.readU32();if(wanted.has(id))found.set(id,p.add(8).readPointer());p=p.add(16).readPointer();}}return found;};
 const vector=(a,stride,max)=>{const b=a.readPointer(),e=a.add(8).readPointer(),n=e.sub(b).toInt32();if(n<0||n>max*stride||n%stride)throw Error('vector bounds');return Array.from({length:n/stride},(_,i)=>b.add(i*stride));};
 const defs=table(world.add(0x190).readPointer(),0x90,new Set(targets.map(t=>t.skill)));
 const behaviors=table(world.add(0x1a0).readPointer(),0x98,new Set(targets.map(t=>t.behavior)));
 let total=0;const missing=[];
 for(const t of targets){
  const d=defs.get(t.skill),p=behaviors.get(t.behavior);if(!d||!p||d.isNull()||p.isNull()){missing.push(t);continue;}
  const out={kind:'taibai_first_motion_behavior',...t,direction:d.add(0xc8).readU32(),directionOffset:d.add(0xcc).readFloat(),events:[],defaultCases:[],nonDefaultMovement:0};
  try{for(const el of vector(p.add(0x60),0x68,64))for(const [group,off] of [['attacker',8],['defender',0x20],['puppet',0x38],['affected',0x50]]){
   for(const st of vector(el.add(off),0x60,64))for(const cs of vector(st.add(0x48),0x58,32)){
    const a=cs.add(8);
    const isDefault=group==='attacker'&&el.readU32()===1&&st.add(4).readU32()===0&&cs.readU32()===0;
    if(isDefault){const gs=vector(a.add(0x38),0x20,64).map(g=>({type:g.readU32(),length:g.add(4).readFloat(),members:vector(g.add(8),8,128).map(z=>String(z.readPointer()))}));out.defaultCases.push({strikeTime:st.readFloat(),groups:gs});}
    const ptrs=vector(a.add(8),8,1024),types=vector(a.add(0x20),4,128);let ix=0;
    for(const q of types){const type=q.readU8(),n=q.add(2).readU16();if(ix+n>ptrs.length)throw Error('compact bounds');for(let z=0;z<n;z++){
     const ev=ptrs[ix++].readPointer();if(![3,5,6,80].includes(type))continue;if(!isDefault){if([3,5,6].includes(type))out.nonDefaultMovement++;continue;}if(out.events.length>=128)throw Error('event bound');
     const x={pointer:String(ev),group,usage:el.readU32(),strikeTime:st.readFloat(),strikeType:st.add(4).readU32(),caseType:cs.readU32(),type,signature:ev.add(8).readU16(),enabled:ev.add(10).readU8(),leftTime:ev.add(12).readFloat(),duration:ev.add(16).readFloat()};
     if(type===80)x.adjustLength=ev.add(20).readFloat();
     if(type===3||type===5)Object.assign(x,{vtableVA:String(ev.readPointer().sub(base).add(0x400000)),length:ev.add(0x14).readFloat(),rawWords:Array.from({length:type===3?6:10},(_,i)=>ev.add(i*4).readU32())});
     if(type===5)Object.assign(x,{height:ev.add(0x18).readFloat(),weakenScale:ev.add(0x1c).readFloat(),dynamicCurve:ev.add(0x20).readU8(),lastCurveInDynamic:ev.add(0x21).readU8(),scaleRatio:ev.add(0x24).readFloat()});
     if(type===6)Object.assign(x,{vtableVA:String(ev.readPointer().sub(base).add(0x400000)),dashType:ev.add(20).readU32(),target:ev.add(24).readU32(),distance:ev.add(28).readFloat(),distanceMax:ev.add(0x20).readFloat(),rotateAngle:ev.add(0x24).readFloat(),verticalApproach:ev.add(0x28).readU8(),verticalToTarget:ev.add(0x2c).readFloat(),refPosType:ev.add(0x30).readU32(),ignoreBlock:ev.add(0x34).readU8(),rawWords:Array.from({length:18},(_,i)=>ev.add(i*4).readU32())});
     out.events.push(x);
    }}
   }
  }}catch(e){out.error=String(e);}
  send(out);total++;
 }
 send({kind:'taibai_first_motion_done',total,missing});
}catch(e){send({kind:'taibai_first_motion_done',error:String(e)});}
})();
