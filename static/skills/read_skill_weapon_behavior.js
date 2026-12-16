// One-shot bounded read-only table inspection. No hooks, calls, timers or writes.
(() => {
const base=Process.getModuleByName('WuXia_Client_dx12.exe').base;
const at=v=>base.add(v-0x400000);
try {
 const world=at(0x6ee5058).readPointer(),manager=world.add(0x1a0).readPointer();
 const actor=world.add(0x130).readPointer();
 const actorState=actor.isNull()?null:{pointer:String(actor),weaponState:actor.add(0x32c0).readS32(),weaponStateDirty:actor.add(0x32bc).readU8()};
 const stateManager=world.add(0x13e8).readPointer(),stateMappings=[];
 const sb=stateManager.add(0x28).readPointer(),se=stateManager.add(0x30).readPointer(),sn=se.sub(sb).toInt32();
 if(sn<0||sn>0x38000||sn%0x38)throw Error('weapon mapping vector bound '+sn);
 const ints=p=>{const b=p.readPointer(),e=p.add(8).readPointer(),n=e.sub(b).toInt32();if(n<0||n>4096||n%4)throw Error('integer vector bound');return Array.from({length:n/4},(_,i)=>b.add(i*4).readS32());};
 for(let i=0;i<sn;i+=0x38){const p=sb.add(i);stateMappings.push({weaponEntity:p.readS32(),defaultBehavior:p.add(4).readS32(),states:ints(p.add(8)),behaviors:ints(p.add(0x20))});}
 send({kind:'skill_weapon_state_mapping_snapshot',actorState,stateManager:String(stateManager),stateMappings});
 const buckets=manager.add(0xa0).readPointer(),count=manager.add(0xa8).readU32();
 if(count<1||count>1000000)throw Error('behavior bucket bound '+count);
 const wanted=new Set([153026,153031,153041,153070]),seen=new Set(),rows=[];
 let scanned=0;
 for(let i=0;i<count&&scanned<200000;i++){
  let node=buckets.add(i*8).readPointer();
  for(let j=0;j<1000&&!node.isNull();j++){
   if(seen.has(String(node)))break;seen.add(String(node));scanned++;
   const id=node.readU32();
   if(wanted.has(id)){
    const p=node.add(8).readPointer(),row={id,definition:String(p),head:Array.from({length:32},(_,z)=>p.add(z*4).readU32()),elements:[]};
    rows.push(row);
    try{
     const vector=(a,stride,max)=>{const b=a.readPointer(),e=a.add(8).readPointer(),bytes=e.sub(b).toInt32();if(bytes<0||bytes>stride*max||bytes%stride)throw Error('vector bound at '+a+' bytes '+bytes+' stride '+stride);return Array.from({length:bytes/stride},(_,z)=>b.add(z*stride));};
     for(const el of vector(p.add(0x60),0x68,64)){
      const element={usage:el.readU32(),signature:el.add(4).readU32(),groups:[]};row.elements.push(element);
      for(const [name,offset] of [['attacker',8],['defender',0x20],['puppet',0x38],['affected',0x50]]){
       const group={name,strikes:[]};element.groups.push(group);
       for(const st of vector(el.add(offset),0x60,64)){
        const strike={pointer:String(st),head:Array.from({length:24},(_,z)=>st.add(z*4).readU32()),time:st.readFloat(),strikeType:st.add(4).readU32(),cases:[]};group.strikes.push(strike);
        strike.compactCases=vector(st.add(0x48),0x58,32).map(q=>{
         const r={pointer:String(q),caseType:q.readU32(),small:q.add(4).readU8(),medium:q.add(5).readU8(),large:q.add(6).readU8(),events:[]},atom=q.add(8),ptrs=vector(atom.add(8),8,1024),types=vector(atom.add(0x20),4,128);let ix=0;
         for(const t of types){const type=t.readU8(),num=t.add(2).readU16();if(ix+num>ptrs.length)throw Error('compact count bound');for(let z=0;z<num;z++){
          const ev=ptrs[ix++].readPointer(),x={type,pointer:String(ev),signature:ev.add(8).readU16(),enabled:ev.add(10).readU8(),leftTime:ev.add(12).readFloat(),time:ev.add(16).readFloat()};r.events.push(x);
          const str=off=>{try{const ptr=ev.add(off).readPointer();return ptr.isNull()?null:ptr.readUtf8String(128).split('\0')[0];}catch(e){return String(ev.add(off).readPointer());}};
          if(type===2)x.unitState=ev.add(20).readU32();
          if(type===0x5f)x.weaponState=ev.add(20).readU32();
          if(type===0x17)Object.assign(x,{state:ev.add(20).readU32(),weapon:str(24),entity:ev.add(32).readU32(),visible:ev.add(36).readU8(),revert:ev.add(37).readU8(),listenInterrupt:ev.add(38).readU8()});
          if(type===0x18||type===0x19)Object.assign(x,{newEntity:str(24),weapon:str(32),newMount:str(40)});
         }}return r;
        });
        for(const cs of vector(st.add(0x30),0xdc0,32)){
         const atom=cs.add(8),item={caseType:cs.readU32(),small:cs.add(4).readU8(),medium:cs.add(5).readU8(),large:cs.add(6).readU8(),events:[],otherVectors:[]};strike.cases.push(item);
         for(const q of vector(atom.add(0x8f0),24,128))item.events.push({signature:q.add(8).readU16(),enabled:q.add(10).readU8(),leftTime:q.add(12).readFloat(),time:q.add(16).readFloat(),state:q.add(20).readS32(),rawWords:Array.from({length:6},(_,z)=>q.add(z*4).readU32())});
         for(const [kind,off] of [['weapon',0x2f0],['switchMount',0x308],['equipmentMount',0x848],['equipmentAnim',0x830]]){
          const vv=atom.add(off),b=vv.readPointer(),e=vv.add(8).readPointer(),n=e.sub(b).toInt32();
          const out={kind,bytes:n,raw:n>=0&&n<=4096?Array.from(new Uint8Array(b.readByteArray(n))):null};item.otherVectors.push(out);
          const stride=kind==='weapon'?0x30:kind==='switchMount'?0x48:kind==='equipmentMount'?0x38:0;
          const str=q=>{try{const x=q.readPointer();return x.isNull()?null:x.readUtf8String(128).split('\0')[0];}catch(e){return String(q.readPointer());}};
          if(stride&&n>=0&&n<=4096&&n%stride===0)out.events=Array.from({length:n/stride},(_,z)=>{const q=b.add(z*stride),r={signature:q.add(8).readU16(),enabled:q.add(10).readU8(),leftTime:q.add(12).readFloat(),time:q.add(16).readFloat()};if(kind==='weapon')Object.assign(r,{state:q.add(20).readU32(),weapon:str(q.add(24)),entity:q.add(32).readU32(),visible:q.add(36).readU8(),revert:q.add(37).readU8(),listenInterrupt:q.add(38).readU8()});else Object.assign(r,{newEntity:str(q.add(24)),weapon:str(q.add(32)),newMount:str(q.add(40))});return r;});
         }
        }
       }
      }
     }
    }catch(e){row.error=String(e);}

   }
   node=node.add(16).readPointer();
  }
 }
 send({kind:'skill_weapon_behavior_snapshot',actorState,manager:String(manager),stateManager:String(stateManager),stateMappings,count,scanned,rows});
}catch(e){send({kind:'skill_weapon_behavior_snapshot_error',error:String(e)});}
})();
