// Pure read of current world unit and its actual render actor; no calls/hooks/writes.
(() => {
const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000),safe=f=>{try{return f();}catch(e){return String(e);}};
function sso(p){return safe(()=>{const t=p.add(15).readU8(),n=t&128?p.add(8).readU32():15-t,q=t&128?p.readPointer():p;return n>=0&&n<=2048?q.readUtf8String(n):'invalid '+n;});}
function geo(p){return p.isNull()?null:safe(()=>({pointer:String(p),vtable:String(p.readPointer()),head:safe(()=>Array.from(new Uint8Array(p.add(0x28).readByteArray(64)))),flags61:safe(()=>Array.from(new Uint8Array(p.add(0x61).readByteArray(5)))),lodVector:safe(()=>{const b=p.add(0x68).readPointer(),e=p.add(0x70).readPointer(),n=e.sub(b).toInt32()/8;return {count:n,pointers:n>=0&&n<=12?Array.from({length:n},(_,i)=>String(b.add(8*i).readPointer())):[]};})}));}
try{const unit=at(0x6ee5058).readPointer().add(0x130).readPointer(),actor=unit.add(0x578).readPointer();if(!actor.readPointer().equals(at(0x548b1f8)))throw Error('Current-session actor guard mismatch');const b=actor.add(0xd0).readPointer(),e=actor.add(0xd8).readPointer(),n=e.sub(b).toInt32()/8;if(n<0||n>32)throw Error('child bound');const rows=[];for(let i=0;i<n;i++){const p=b.add(i*8).readPointer();if(!p.readPointer().equals(at(0x548cb68)))continue;rows.push({pointer:String(p),mesh:sso(p.add(0x120)),skel:sso(p.add(0x130)),binding:safe(()=>p.add(0x210).readPointer().readCString()),node140:geo(p.add(0x140).readPointer()),geo148:geo(p.add(0x148).readPointer()),geo150:geo(p.add(0x150).readPointer()),geo158:geo(p.add(0x158).readPointer()),skel160:safe(()=>String(p.add(0x160).readPointer())),skelInstance168:safe(()=>String(p.add(0x168).readPointer())),flags198:safe(()=>Array.from(new Uint8Array(p.add(0x198).readByteArray(8)))),flags1f8:safe(()=>Array.from(new Uint8Array(p.add(0x1f8).readByteArray(16)))),flags201:safe(()=>Array.from(new Uint8Array(p.add(0x201).readByteArray(7)))),flags220:safe(()=>Array.from(new Uint8Array(p.add(0x220).readByteArray(8))))});}send({kind:'wudu_weapon_children',unit:String(unit),battleState:unit.add(0xeb0).readS32(),weaponState:unit.add(0x32c0).readS32(),actor:String(actor),actorFlags:{posture161c:safe(()=>actor.add(0x161c).readU32()),a20:safe(()=>actor.add(0xa20).readU8()),a21:safe(()=>actor.add(0xa21).readU8()),e22:safe(()=>actor.add(0xe22).readU8()),virtual168:safe(()=>String(actor.readPointer().add(0x168).readPointer()))},children:n,rows});}catch(e){send({kind:'wudu_weapon_children_error',error:String(e)});}
})();


// Pure bounded reads. Generated from exact currently learned and branch resources.
(() => {
const targets=[{career:5,skill:17105001,behavior:171051}];
try{
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,world=base.add(0x6ae5058).readPointer();
 const table=(mgr,off,wanted)=>{const h=mgr.add(off),b=h.add(8).readPointer(),n=h.add(16).readU32();if(n<1||n>1000000)throw Error('hash bounds');const found=new Map(),seen=new Set();let total=0;for(let i=0;i<n;i++){let p=b.add(i*8).readPointer();for(let j=0;j<10000&&!p.isNull();j++){if(seen.has(String(p)))break;seen.add(String(p));if(++total>500000)throw Error('scan bounds');const id=p.readU32();if(wanted.has(id))found.set(id,p.add(8).readPointer());p=p.add(16).readPointer();}}return found;};
 const vector=(a,stride,max)=>{const b=a.readPointer(),e=a.add(8).readPointer(),n=e.sub(b).toInt32();if(n<0||n>max*stride||n%stride)throw Error('vector bounds');return Array.from({length:n/stride},(_,i)=>b.add(i*stride));};
 const defs=table(world.add(0x190).readPointer(),0x90,new Set(targets.map(t=>t.skill)));
 const behaviors=table(world.add(0x1a0).readPointer(),0x98,new Set(targets.map(t=>t.behavior)));
 let total=0;const missing=[];
 for(const t of targets){
  const d=defs.get(t.skill),p=behaviors.get(t.behavior);if(!d||!p||d.isNull()||p.isNull()){missing.push(t);continue;}
  const out={kind:'wudu_weapon_behavior',...t,direction:d.add(0xc8).readU32(),directionOffset:d.add(0xcc).readFloat(),events:[]};
  try{for(const el of vector(p.add(0x60),0x68,64))for(const [group,off] of [['attacker',8],['defender',0x20],['puppet',0x38],['affected',0x50]]){
   for(const st of vector(el.add(off),0x60,64))for(const cs of vector(st.add(0x48),0x58,32)){
    const a=cs.add(8),ptrs=vector(a.add(8),8,1024),types=vector(a.add(0x20),4,128);let ix=0;
    for(const q of types){const type=q.readU8(),n=q.add(2).readU16();if(ix+n>ptrs.length)throw Error('compact bounds');for(let z=0;z<n;z++){
     const ev=ptrs[ix++].readPointer();if(![1,2,0x17,0x18,0x19,0x5f].includes(type))continue;if(out.events.length>=128)throw Error('event bound');
     const x={group,usage:el.readU32(),strikeTime:st.readFloat(),strikeType:st.add(4).readU32(),caseType:cs.readU32(),type,signature:ev.add(8).readU16(),enabled:ev.add(10).readU8(),leftTime:ev.add(12).readFloat(),duration:ev.add(16).readFloat()};
     const str=off=>{const q=ev.add(off).readPointer();return q.isNull()?null:q.readCString();};
     x.vtableVA=String(ev.readPointer().sub(base).add(0x400000));
     if(type===1)x.words=Array.from({length:16},(_,i)=>ev.add(i*4).readU32());
     if(type===2||type===0x5f)x.state=ev.add(20).readU32();
     if(type===0x17)Object.assign(x,{state:ev.add(20).readU32(),weapon:str(24),entity:ev.add(32).readU32(),visible:ev.add(36).readU8(),revert:ev.add(37).readU8(),listenInterrupt:ev.add(38).readU8()});
     if(type===0x18||type===0x19)Object.assign(x,{newEntity:str(24),weapon:str(32),newMount:str(40)});
     if(type===3||type===5)Object.assign(x,{vtableVA:String(ev.readPointer().sub(base).add(0x400000)),words:Array.from({length:16},(_,i)=>ev.add(i*4).readU32())});
     if(type===6)Object.assign(x,{dashType:ev.add(20).readU32(),target:ev.add(24).readU32(),distance:ev.add(28).readFloat(),words:Array.from({length:17},(_,i)=>ev.add(20+i*4).readU32())});
     out.events.push(x);
    }}
   }
  }}catch(e){out.error=String(e);}
  send(out);total++;
 }
 send({kind:'wudu_weapon_probe_done',total,missing});
}catch(e){send({kind:'wudu_weapon_probe_done',error:String(e)});}
})();
