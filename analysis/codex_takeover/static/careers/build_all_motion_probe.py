"""Build read-only resource probe. Does not call into or mutate the client."""
import json
from pathlib import Path
p=Path(__file__).resolve().parent
s=(p/'read_career_rush.template.js').read_text(encoding='utf-8')
s=s.replace('__TARGETS__',(p/'rush_probe_targets.json').read_text())
s=s.replace("kind:'career_rush_behavior'","kind:'career_motion_behavior'").replace("kind:'career_rush_scan_done'","kind:'career_motion_scan_done'")
s=s.replace('events:[]};','events:[],defaultCases:[],nonDefaultMovement:0};')
s=s.replace('const a=cs.add(8),ptrs=', '''const a=cs.add(8);
    const isDefault=group==='attacker'&&el.readU32()===1&&st.add(4).readU32()===0&&cs.readU32()===0;
    if(isDefault){const gs=vector(a.add(0x38),0x20,64).map(g=>({type:g.readU32(),length:g.add(4).readFloat(),members:vector(g.add(8),8,128).map(z=>String(z.readPointer()))}));out.defaultCases.push({strikeTime:st.readFloat(),groups:gs});}
    const ptrs=''')
s=s.replace("if(![3,5,6,80].includes(type))continue;", "if(![3,5,6,80].includes(type))continue;if(!isDefault){if([3,5,6].includes(type))out.nonDefaultMovement++;continue;}")
s=s.replace("const x={group,", "const x={pointer:String(ev),group,")
s=s.replace("if(type===3||type===5)Object.assign(x,{vtableVA:String(ev.readPointer().sub(base).add(0x400000)),words:Array.from({length:16},(_,i)=>ev.add(i*4).readU32())});", """if(type===3||type===5)Object.assign(x,{vtableVA:String(ev.readPointer().sub(base).add(0x400000)),length:ev.add(0x14).readFloat(),rawWords:Array.from({length:type===3?6:10},(_,i)=>ev.add(i*4).readU32())});
     if(type===5)Object.assign(x,{height:ev.add(0x18).readFloat(),weakenScale:ev.add(0x1c).readFloat(),dynamicCurve:ev.add(0x20).readU8(),lastCurveInDynamic:ev.add(0x21).readU8(),scaleRatio:ev.add(0x24).readFloat()});""")
s=s.replace("if(type===6)Object.assign(x,{dashType:ev.add(20).readU32(),target:ev.add(24).readU32(),distance:ev.add(28).readFloat(),words:Array.from({length:17},(_,i)=>ev.add(20+i*4).readU32())});", """if(type===6)Object.assign(x,{vtableVA:String(ev.readPointer().sub(base).add(0x400000)),dashType:ev.add(20).readU32(),target:ev.add(24).readU32(),distance:ev.add(28).readFloat(),distanceMax:ev.add(0x20).readFloat(),rotateAngle:ev.add(0x24).readFloat(),verticalApproach:ev.add(0x28).readU8(),verticalToTarget:ev.add(0x2c).readFloat(),refPosType:ev.add(0x30).readU32(),ignoreBlock:ev.add(0x34).readU8(),rawWords:Array.from({length:18},(_,i)=>ev.add(i*4).readU32())});""")
(p/'read_all_career_motion.js').write_text(s,encoding='utf-8')
print('targets',len(json.loads((p/'rush_probe_targets.json').read_text())))
