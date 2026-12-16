// Bounded read-only state sampler: 12 seconds, 100ms, emit only changes.
(() => {
const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000);
let previous='',count=0,errors=0;
const safe=f=>{try{return f();}catch(e){return String(e);}};
function sample(){
 try{
  const unit=at(0x6ee5058).readPointer().add(0x130).readPointer(),actor=unit.add(0x578).readPointer();
  if(!actor.readPointer().equals(at(0x548b1f8)))throw Error('actor vtable mismatch');
  const b=actor.add(0xd0).readPointer(),e=actor.add(0xd8).readPointer(),n=e.sub(b).toInt32()/8;
  if(n<0||n>32)throw Error('child bound');
  const rows=[];for(let i=0;i<n;i++){
   const p=b.add(i*8).readPointer();if(!p.readPointer().equals(at(0x548cb68)))continue;
   rows.push({child:String(p),binding:safe(()=>p.add(0x210).readPointer().readCString()),visible:p.add(0x201).readU8(),posture:p.add(0x204).readU32(),geo148:String(p.add(0x148).readPointer()),geo150:String(p.add(0x150).readPointer())});
  }
  const out={unit:String(unit),actor:String(actor),battle:unit.add(0xeb0).readS32(),weaponState:unit.add(0x32c0).readS32(),posture:actor.add(0x161c).readU32(),children:rows},key=JSON.stringify(out);
  if(key!==previous){send({kind:'wudu_weapon_state_change',timeMs:Date.now(),...out});previous=key;}
 }catch(e){if(++errors<=3)send({kind:'wudu_weapon_state_error',error:String(e)});}
 if(++count>=120){clearInterval(timer);send({kind:'wudu_weapon_state_observe_done',samples:count,errors});}
}
const timer=setInterval(sample,100);send({kind:'wudu_weapon_state_observe_ready',durationMs:12000});sample();
})();
