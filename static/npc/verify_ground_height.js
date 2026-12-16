// Read-only ground lookup at a real owned-player sample; no actors are changed.
(() => {
 const sample=NPC_GROUND_SAMPLE;
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000);
 const expected='40534883ec50488b0513021904498bd8';
 const actual=Array.from(new Uint8Array(at(0x265f130).readByteArray(16))).map(v=>v.toString(16).padStart(2,'0')).join('');
 if(actual!==expected)throw Error('Ground query signature mismatch');
 let done=false;
 Interceptor.attach(at(0x1b27b20),{onEnter(){
 if(done||!this.returnAddress.equals(at(0x1cec953)))return;
 done=true;
 const height=new NativeFunction(at(0x265f130),'uint8',['pointer','pointer','pointer','int','pointer']);
 const flag=at(0x67ef350).readPointer().add(0x225).readU8(),factor=flag===0?2:1;
 const scratch=Memory.alloc(12),points=[];
 for(const [label,x,y] of [['player',sample.position[0],sample.position[1]],['postal_55031',271638,361088],['driver_172',271980,356924]]){
  for(const seed of [sample.position[2],sample.position[2]*factor,0]){
   scratch.writeFloat(x);scratch.add(4).writeFloat(y);scratch.add(8).writeFloat(seed);
   const ok=height(scratch,scratch.add(4),scratch.add(8),sample.position[3],ptr(0));
   points.push({label,x,y,seed,ok:!!ok,out_x:scratch.readFloat(),out_y:scratch.add(4).readFloat(),physical_z:scratch.add(8).readFloat(),wire_z:Math.trunc(scratch.add(8).readFloat()/factor)});
  }
 }
 send({kind:'npc_ground_baseline',sample,flag225:flag,factor,points});
 }});
 send({kind:'npc_ground_probe_waiting'});
})();
