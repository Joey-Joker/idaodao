'use strict';
// Exact build, bounded passive height/input sampling. No native calls/writes.
const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=va=>base.add(va-0x400000);
const safe=f=>{try{return f();}catch(e){return {error:String(e)}}};
function position(view){
 if(view.isNull())return null;
 if(!view.readPointer().add(0x1e8).readPointer().equals(at(0x182d240)))return {error:'position getter guard'};
 const p=view.add(0x100).readPointer().add(0x9c);
 return [p.readFloat(),p.add(4).readFloat(),p.add(8).readFloat()];
}
let last=null,heartbeat=0,samples=0;
const timer=setInterval(()=>{
 const value=safe(()=>{
  const world=at(0x6ee5058).readPointer(),p=world.add(0x130).readPointer();
  if(p.isNull())return {waiting:true};
  if(!p.readPointer().equals(at(0x54aee18)))throw Error('ManPlayer guard mismatch');
  const controller=p.add(0xda0).readPointer();
  return {rid:p.add(0x508).readU64().toString(),physical:position(p.add(0x580).readPointer()),render:position(p.add(0x578).readPointer()),
   mode:controller.isNull()?null:controller.add(0x20).readS32(),state:controller.isNull()?null:controller.add(0x18).readS32()};
 });
 const encoded=JSON.stringify(value),now=Date.now();
 if(encoded!==last||now-heartbeat>=1000){send({kind:'jump_position',...value});last=encoded;heartbeat=now;samples++}
},40);
for(const va of [0x2560160,0x25620d0,0x2562680])Interceptor.attach(at(va),{onEnter(args){
 try{if(args[1].add(12).readU32()===0x20)send({kind:'jump_space_key',state:args[1].add(8).readU32(),handler:va})}catch(_){}
}});
setTimeout(()=>{clearInterval(timer);send({kind:'jump_watch_done',samples})},600000);
send({kind:'jump_watch_ready',pid:Process.id,duration:600});
