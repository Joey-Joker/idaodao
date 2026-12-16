// 隔离QA：当前原dispatcher生成连续墙门动作；协议桥提交后再执行下一步。
(() => {
'use strict';
const module=Process.getModuleByName('WuXia_Client_dx12.exe'),at=va=>module.base.add(va-0x400000);
const hex=(p,n)=>Array.from(new Uint8Array(p.readByteArray(n)),b=>b.toString(16).padStart(2,'0')).join('');
const config=VILLA_NATIVE_DOOR_COMMIT_CONFIG,slots=Memory.alloc(24);
const specs=[['fuse_walls',1],['add_door',0],['move_door_out',1],['move_door_back',1],['delete_door',2],['recycle_walls',2]];
let armed=false,started=false,ready=false,waiting=false,index=0,current=null,door=null,manager,lookup,rootCache,allocate,destroy,controller;
let walls=[],knownIds=[],lastResult=null,dispatch;
function snapshot(){
 const p=Memory.alloc(0x70);
 return knownIds.map(rid=>{const found=lookup(manager.add(0x18).readPointer(),uint64(rid),p)!==0;
  return found?{rid,found,template:p.add(8).readS32(),parent:p.add(0x20).readU64().toString(),
   position:[0x2c,0x30,0x34].map(o=>p.add(o).readFloat()),merged:p.add(0x4c).readS32(),
   relative_quaternion:[0x50,0x54,0x58,0x5c].map(o=>p.add(o).readFloat())}:{rid,found};});
}
function fail(stage,error){
 ready=false;waiting=false;index=specs.length+1;
 if(current!==null){destroy(current.vector);current=null;}
 send({kind:'villa_native_door_commit_failure',stage,reason:String(error)});
}
function prepareCase(){
 if(!ready||waiting||index>=specs.length)return 0;
 try{
  if(rootCache.add(0x20).readU32()!==0)throw Error('native root cache not empty');
  const [name,kind]=specs[index],ids=index===0||index===5?walls:[index===1?walls[0]:door];
  const vector=Memory.alloc(24),data=allocate(slots.add(16).readPointer(),32*0xa8,8);
  if(data.isNull())throw Error('native action allocation failed');
  data.writeByteArray(new Uint8Array(32*0xa8));vector.writePointer(data);vector.add(8).writePointer(data);vector.add(16).writePointer(data.add(32*0xa8));
  current={vector,result:{kind:'villa_native_door_commit_actions',step:index,name,action_kind:kind,
   thread:Process.getCurrentThreadId(),before:snapshot(),inputs:[],actions:[]}};
  ids.forEach((rid,i)=>{const row=data.add(i*0xa8),info=row.add(8);vector.add(8).writePointer(row.add(0xa8));
   if(!lookup(manager.add(0x18).readPointer(),uint64(rid),info))throw Error('native source missing: '+rid);
   row.writeU64(uint64(rid));row.add(0x78).writeS32(kind);
   if(index===1){const synthetic='8430738502437568608';row.writeU64(uint64(synthetic));info.writeU64(uint64(synthetic));
    info.add(8).writeS32(815);info.add(0x2c).writeFloat(info.add(0x2c).readFloat()-1150);
    info.add(0x4c).writeS32(0);[0,0,0,1].forEach((v,j)=>info.add(0x50+4*j).writeFloat(v));}
   if(index===2||index===3)info.add(0x2c).writeFloat(info.add(0x2c).readFloat()+(index===2?3000:-3000));
   current.result.inputs.push(hex(row,0xa8));});
  slots.writePointer(controller);slots.add(8).writePointer(vector);return 1;
 }catch(error){fail('prepare',error);return 0;}
}
function finishCase(){
 try{
  const {vector,result}=current,begin=vector.readPointer(),bytes=vector.add(8).readPointer().sub(begin).toInt32();
  if(bytes<0xa8||bytes%0xa8||bytes>32*0xa8)throw Error('native output vector size invalid');
  for(let i=0;i<bytes/0xa8;i++){const row=begin.add(i*0xa8),info=row.add(8);
   result.actions.push({rid:row.readU64().toString(),kind:row.add(0x78).readS32(),template:info.add(8).readS32(),
    parent:info.add(0x20).readU64().toString(),position:[0x2c,0x30,0x34].map(o=>info.add(o).readFloat()),
    merged:info.add(0x4c).readS32(),relative_quaternion:[0x50,0x54,0x58,0x5c].map(o=>info.add(o).readFloat()),
    changed:row.add(0xa0).readU8()!==0,bytes:hex(row,0xa8)});}
  result.controller_empty=[0x30,0x58].every(o=>{const h=controller.add(o);return h.readPointer().equals(h)&&h.add(8).readPointer().equals(h)&&h.add(0x10).readPointer().isNull()&&h.add(0x20).readU32()===0;});
  result.root_cache_empty=rootCache.add(0x20).readU32()===0;
  result.live_sources_unchanged=JSON.stringify(snapshot())===JSON.stringify(result.before);
  if(!result.controller_empty||!result.root_cache_empty||!result.live_sources_unchanged)throw Error('scratch dispatcher changed scene or retained native cache');
  destroy(vector);result.vector_destroyed=true;current=null;waiting=true;lastResult=result;send(result);
 }catch(error){fail('finish',error);}
}
function advance(){
 if(prepareCase()){dispatch(slots.readPointer(),slots.add(8).readPointer());finishCase();}
}
globalThis.observeVillaMergedEntities=(mid,known)=>{
 if(!armed)return;
 try{
  knownIds=Array.from(new Set([...knownIds,...known]));
  if(!started){if(mid===0x7213){started=true;ready=true;advance();}return;}
  if(!waiting)return;
  const expected={0:0x7211,1:0x7213,2:0x7212}[specs[index][1]];
  if(mid!==expected)throw Error('unexpected handler while waiting for commit');
  const rows=snapshot();
  if(index===1){const doors=rows.filter(r=>r.found&&r.template===815);if(doors.length!==1)throw Error('created door identity not unique');door=doors[0].rid;}
  send({kind:'villa_native_door_commit_consumed',step:index,name:specs[index][0],mid,rows,
   source_action_step:lastResult.step,thread:Process.getCurrentThreadId()});
  waiting=false;index++;
  if(index===specs.length){ready=false;send({kind:'villa_native_door_commit_complete',completed:true,steps:index,rows:snapshot()});}
  else advance();
 }catch(error){fail('consume',error);}
};
globalThis.runVillaNativeMergeBatch=known=>{
 if(armed||known.length!==3)return;
 try{
  for(const row of config.guards)if(hex(at(row.address),row.hex.length/2)!==row.hex)throw Error('native code guard differs: '+row.address.toString(16));
  globalThis.runVillaNativeEditorLifecycle(known);
  if(at(0x71e3240).readS32()!==1)throw Error('original editor cache not initialized');
  manager=new NativeFunction(at(0x1ab6a10),'pointer',[])();lookup=new NativeFunction(at(0x36d5290),'uchar',['pointer','uint64','pointer']);
  rootCache=new NativeFunction(at(0x2e21bf0),'pointer',[])();
  const allocator=at(0x67ed1b0).readPointer();slots.add(16).writePointer(allocator);
  allocate=new NativeFunction(allocator.readPointer().add(8).readPointer(),'pointer',['pointer','uint64','uint32']);
  destroy=new NativeFunction(at(0x2e4caf0),'void',['pointer']);walls=known.slice();knownIds=known.slice();
  controller=Memory.alloc(0x80);controller.writeByteArray(new Uint8Array(0x80));
  for(const [offset,table] of [[0,0x56b8b70],[8,0x56b8900],[0x10,0x56b8c38],[0x20,0x56b8b30]])controller.add(offset).writePointer(at(table));
  controller.add(0x18).writePointer(controller);controller.add(0x28).writePointer(controller.add(8));
  for(const o of [0x30,0x58]){const h=controller.add(o);h.writePointer(h);h.add(8).writePointer(h);}
  dispatch=new NativeFunction(at(0x2e26110),'void',['pointer','pointer'],{traps:'all'});
  globalThis.VILLA_DOOR_COMMIT_KEEPALIVE={dispatch,slots,controller};armed=true;
  send({kind:'villa_native_door_commit_armed',walls,execution_mode:'current_native_dispatch_in_handler_onleave',root_branch:hex(at(0x2e21d63),2)});
 }catch(error){fail('arm',error);}
};
})();
