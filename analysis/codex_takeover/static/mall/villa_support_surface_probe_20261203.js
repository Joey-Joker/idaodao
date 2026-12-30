// 隔离QA：原更新线程对两件真实家具测射线，再以真实命中点调用原附着帧。
(() => {
'use strict';
const module=Process.getModuleByName('WuXia_Client_dx12.exe'),at=va=>module.base.add(va-0x400000);
const config=VILLA_SUPPORT_SURFACE_CONFIG;
const hex=(p,n)=>Array.from(new Uint8Array(p.readByteArray(n)),b=>b.toString(16).padStart(2,'0')).join('');
let armed=false,report,sources,lookup,manager,destroy,sourceVector,active=null,index=0,readyAt=0,physicsWrapped=false;
const slots=Memory.alloc(32),originalSlot=Memory.alloc(8),originalPhysics=Memory.alloc(8),ray=Memory.alloc(24),output=Memory.alloc(64),root=Memory.alloc(8);
const frameInput=Memory.alloc(0x70),listeners=[],tasks=[];
function finishReport(error){
 if(report.completed||report.finished)return;
 report.finished=true;report.error=error===undefined?null:String(error);
 report.source_readback=sources.map(s=>{const found=lookup(manager.add(0x18).readPointer(),uint64(s.rid),s.info)!==0;
  return {rid:s.rid,found,unchanged:found&&hex(s.info,0x70)===s.bytes};});
 report.live_sources_unchanged=report.source_readback.every(s=>s.found&&s.unchanged);
 destroy(sourceVector);report.source_vector_destroyed=true;
 for(const listener of listeners)listener.detach();
 if(physicsWrapped){Interceptor.revert(at(0x36dcea0));Interceptor.flush();
  const guard=config.guards.find(g=>g.address===0x36dcea0);
  report.physics_wrapper_restored=hex(at(guard.address),guard.hex.length/2)===guard.hex;}
 report.completed=report.error===null&&report.live_sources_unchanged&&report.frames.length===2&&
  report.physics_wrapper_restored&&report.frames.every(f=>f.success&&f.physics.length===1&&f.physics[0].hit?.root===f.root);
 send(report);
}
function prepare(){
 if(report.finished||Date.now()<readyAt)return 0;
 try {
  if(index===tasks.length){
   if(report.frames.length===0){
    report.support_hits=sources.map(s=>({root:s.rid,hits:report.rays.filter(r=>r.success&&r.hit.root===s.rid)}));
    if(report.support_hits.some(s=>s.hits.length===0)){finishReport('a real support surface was not hit');return 0;}
    for(const s of report.support_hits)tasks.push({kind:2,source:sources.find(x=>x.rid===s.root),sample:s.hits[0]});
   }else{finishReport();return 0;}
  }
  active=tasks[index];output.writeByteArray(new Uint8Array(64));
  if(active.kind===1){
   const p=active.source.info;const xyz=[p.add(0x2c).readFloat()+active.dx,p.add(0x30).readFloat()+active.dy,p.add(0x34).readFloat()+2000];
   [...xyz,0,0,-1].forEach((v,i)=>ray.add(i*4).writeFloat(v));
   active.result={root:active.source.rid,origin:xyz,direction:[0,0,-1],query_flag:0};
   slots.writePointer(manager);slots.add(8).writePointer(ray);
  }else{
   frameInput.writeByteArray(new Uint8Array(0x70));
   frameInput.writeU64(uint64('0x7500000000000090'));frameInput.add(8).writeS32(3021);
   frameInput.add(0x20).writeU64(uint64(active.source.rid));
   const info=active.source.info;
   if(info.add(0x38).readU8()!==10||[0x3c,0x40,0x44,0x48].some((o,i)=>info.add(o).readFloat()!==[0,0,0,1][i]))
    throw Error('support height reconstruction requires the created identity rotation and unit scale');
   const point=[...active.sample.origin.slice(0,2),info.add(0x34).readFloat()+active.sample.hit.position[2]];
   point.forEach((v,i)=>frameInput.add(0x2c+i*4).writeFloat(v));
   frameInput.add(0x48).writeFloat(1);
   root.writeU64(uint64(active.source.rid));
   active.result={root:active.source.rid,position:point,local_surface_frame:active.sample.hit,physics:[]};
   slots.add(8).writePointer(frameInput);
  }
  slots.add(16).writePointer(output);slots.add(24).writePointer(root);return active.kind;
 }catch(error){finishReport(error);return 0;}
}
function finish(kind,success){
 try{
  const row=active.result;row.success=success!==0;
  if(kind===1){
   if(row.success)row.hit={root:output.readU64().toString(),plane:output.add(0x10).readS32(),
    position:[0x14,0x18,0x1c].map(x=>output.add(x).readFloat()),quaternion:[0x20,0x24,0x28,0x2c].map(x=>output.add(x).readFloat())};
   report.rays.push(row);
  }else{
   if(row.success)row.frame={plane:output.readS32(),position:[4,8,12].map(x=>output.add(x).readFloat()),
    quaternion:[16,20,24,28].map(x=>output.add(x).readFloat())};
   report.frames.push(row);
  }
  active=null;index++;
 }catch(error){finishReport(error);}
}
globalThis.runVillaNativeMergeBatch=known=>{
 if(armed||known.length<2)return;armed=true;
 report={kind:'villa_support_surface_probe',completed:false,finished:false,rays:[],frames:[],
  sources:known.slice(0,2),actions_submitted:false,execution_mode:'native_trampoline_after_original_update'};
 try{
  for(const g of config.guards)if(hex(at(g.address),g.hex.length/2)!==g.hex)throw Error('support probe guard differs '+g.address.toString(16));
  globalThis.runVillaNativeEditorLifecycle(known);
  manager=new NativeFunction(at(0x1ab6a10),'pointer',[])();lookup=new NativeFunction(at(0x36d5290),'uchar',['pointer','uint64','pointer']);
  const allocator=at(0x67ed1b0).readPointer();
  const allocate=new NativeFunction(allocator.readPointer().add(8).readPointer(),'pointer',['pointer','uint64','uint32']);
  destroy=new NativeFunction(at(0x2e4caf0),'void',['pointer']);
  const data=allocate(allocator,2*0xa8,8);if(data.isNull())throw Error('support source allocation failed');
  data.writeByteArray(new Uint8Array(2*0xa8));sourceVector=Memory.alloc(24);sourceVector.writePointer(data);
  sourceVector.add(8).writePointer(data);sourceVector.add(16).writePointer(data.add(2*0xa8));
  sources=report.sources.map((rid,i)=>{const info=data.add(i*0xa8+8);sourceVector.add(8).writePointer(data.add((i+1)*0xa8));
   if(!lookup(manager.add(0x18).readPointer(),uint64(rid),info)||info.add(8).readS32()!==config.template)throw Error('support source identity differs');
   return {rid,info,bytes:hex(info,0x70)};});
  report.source_info=sources.map(s=>({rid:s.rid,bytes:s.bytes}));
  for(const source of sources)for(const dx of [-80,-40,0,40,80])for(const dy of [-80,-40,0,40,80])tasks.push({kind:1,source,dx,dy});
  const callbacks={prepare:new NativeCallback(prepare,'int',[]),finish:new NativeCallback(finish,'void',['int','int']),
   observed:new NativeCallback((input,flag,out,success)=>{if(active?.kind!==2)return;
    const row={query_flag:flag,ray:[0,4,8,12,16,20].map(x=>input.add(x).readFloat()),success:success!==0};
    if(row.success)row.hit={root:out.readU64().toString(),plane:out.add(0x10).readS32(),
     position:[0x14,0x18,0x1c].map(x=>out.add(x).readFloat()),quaternion:[0x20,0x24,0x28,0x2c].map(x=>out.add(x).readFloat())};
    active.result.physics.push(row);},'void',['pointer','int','pointer','int'])};
  const kernel=Process.getModuleByName('kernel32.dll');
  const core=new CModule([
   'typedef unsigned long long u64;', 'extern void *original_slot[];', 'extern void *original_physics[];', 'extern void *args[];',
   'extern int prepare(void);', 'extern void finish(int,int);',
   'extern unsigned char physics(void *,void *,int,void *,float);',
   'extern unsigned char frame(void *,u64,void *);',
   'extern unsigned int get_last_error(void);', 'extern void set_last_error(unsigned int);',
   'extern void observed(void *,int,void *,int);',
   'unsigned char spy(void *manager,void *ray,int flag,void *out,float len){unsigned char result;unsigned int error;',
   'result=((unsigned char(*)(void *,void *,int,void *,float))original_physics[0])(manager,ray,flag,out,len);',
   'error=get_last_error();observed(ray,flag,out,result);set_last_error(error);return result;}',
   'void wrapper(void *tool){int kind,result;unsigned int error;((void(*)(void *))original_slot[0])(tool);',
   'error=get_last_error();while((kind=prepare())!=0){if(kind==1)result=physics(args[0],args[1],0,args[2],100000.0f);',
   'else result=frame(args[1],*((u64*)args[3]),args[2]);finish(kind,result);}set_last_error(error);}'
  ].join(String.fromCharCode(10)),{original_slot:originalSlot,original_physics:originalPhysics,args:slots,prepare:callbacks.prepare,finish:callbacks.finish,observed:callbacks.observed,
   physics:at(0x36dcea0),frame:at(0x2e220c0),get_last_error:kernel.getExportByName('GetLastError'),set_last_error:kernel.getExportByName('SetLastError')});
  globalThis.VILLA_SUPPORT_SURFACE_KEEPALIVE={core,callbacks,slots,originalSlot,originalPhysics,ray,output,root,frameInput,listeners,sources,sourceVector};
  originalPhysics.writePointer(Interceptor.replaceFast(at(0x36dcea0),core.spy));physicsWrapped=true;
  readyAt=Date.now()+2500;originalSlot.writePointer(Interceptor.replaceFast(at(0x36e6220),core.wrapper));Interceptor.flush();
  send({kind:'villa_support_surface_armed',sources:report.sources});
 }catch(error){report.error=String(error);report.finished=true;send(report);}
};
})();
