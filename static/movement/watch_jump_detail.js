// Read-only state transitions: caller addresses locate premature landing.
(() => {
const b=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>b.add(v-0x400000);
let count=0;
function state(p){
 const floats=[0x18c,0x190,0x194,0x198,0x19c,0x1a0,0x264,0x270,0x288,0x28c];
 const out={pointer:String(p),state:p.add(0x18).readU32(),mode:p.add(0x20).readS32(),free:p.add(0x49f).readU8(),values:Object.fromEntries(floats.map(o=>[o.toString(16),p.add(o).readFloat()]))};
 const start=p.add(0x3d0).readPointer(),end=p.add(0x3d8).readPointer(),size=end.sub(start).toInt32();
 out.path={bytes:size,head:size>=0&&size<=2400&&!start.isNull()?Array.from({length:Math.min(18,size/4)},(_,i)=>start.add(i*4).readFloat()):[]};
 return out;
}
for(const va of [0x2f5c920,0x2f5b1bc,0x2f57bf0,0x2f583f0,0x2f5b2d0,0x2f61590])Interceptor.attach(at(va),{
 onEnter(args){
  this.active=false;if(count>=150)return;
  try{if(!args[0].readPointer().equals(at(0x56c8e80)))return;this.p=ptr(args[0].toString());this.active=true;
   send({kind:'jump_transition',hook:va,returnVA:String(this.returnAddress.sub(b).add(0x400000)),argument:args[1].toUInt32(),stack:Array.from({length:8},(_,i)=>this.context.rsp.add(0x20+i*8).readPointer().toString()),phase:'enter',...state(this.p)});count++;
  }catch(e){send({kind:'jump_transition_error',hook:va,error:String(e)});}
 },onLeave(){if(this.active)try{send({kind:'jump_transition',hook:va,phase:'leave',...state(this.p)})}catch(_){}
 }});
send({kind:'jump_detail_ready'});
})();
