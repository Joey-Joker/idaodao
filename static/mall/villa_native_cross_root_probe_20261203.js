// 隔离QA：在原生更新跳板执行临时完整动作，避免JS嵌套观察盲区。
(() => {
'use strict';
const module=Process.getModuleByName('WuXia_Client_dx12.exe'),at=va=>module.base.add(va-0x400000);
const hex=(p,n)=>Array.from(new Uint8Array(p.readByteArray(n)),b=>b.toString(16).padStart(2,'0')).join('');
const config=VILLA_NATIVE_CROSS_ROOT_CONFIG,branch=at(0x2e21d63),listeners=[];
const originalBranch=config.installed_patch?'eb12':'7412';
const slots=Memory.alloc(24),originalSlot=Memory.alloc(8);
const specs=config.installed_patch?[['installed_reparent',1,false],['delete_endpoint_oracle',2,false]]:
 [['baseline_reparent',1,false],['candidate_reparent',1,true],['delete_endpoint_oracle',2,false],['restored_baseline_reparent',1,false]];
let armed=false,current=null,sourceVector=null,destroy=null,core=null,callbacks=null,updateSeen=false;
let sources,manager,lookup,allocate,rootCache,report,index=0;
function releaseSources(){if(sourceVector!==null){destroy(sourceVector);sourceVector=null;report.source_vector_destroyed=true;}}
function failure(stage,error){
 if(!config.installed_patch&&hex(branch,2)==='eb12')Memory.patchCode(branch,1,p=>p.writeU8(0x74));
 report.completed=false;report.stage=stage;report.reason=String(error);
 if(current!==null){destroy(current.vector);current=null;}
 releaseSources();index=specs.length+1;
 for(const listener of listeners)listener.detach();
 report.original_branch_restored=hex(branch,2)===originalBranch;send(report);
}
function finishReport(){
 report.source_readback=sources.map(s=>{const found=lookup(manager.add(0x18).readPointer(),uint64(s.rid),s.info)!==0;
  const bytes=found?hex(s.info,0x70):null;return {rid:s.rid,found,before:s.bytes,after:bytes,unchanged:bytes===s.bytes};});
 report.live_sources_unchanged=report.source_readback.every(s=>s.found&&s.unchanged);
 report.original_branch_restored=hex(branch,2)===originalBranch;
 if(!report.live_sources_unchanged||!report.original_branch_restored)throw Error('live source or branch changed');
 releaseSources();for(const listener of listeners)listener.detach();report.completed=true;index++;send(report);
}
function prepareCase(tool){
 if(index>specs.length)return 0;
 if(!updateSeen){updateSeen=true;return 0;}
 try{
  if(index===specs.length){finishReport();return 0;}
  if(rootCache.add(0x20).readU32()!==0)throw Error('root cache not empty before case');
  const [name,kind,candidate]=specs[index];
  const result={name,kind,candidate,actions:[],trace:[],thread:Process.getCurrentThreadId()};
  const controller=Memory.alloc(0x80);controller.writeByteArray(new Uint8Array(0x80));
  for(const [offset,table] of [[0,0x56b8b70],[8,0x56b8900],[0x10,0x56b8c38],[0x20,0x56b8b30]])controller.add(offset).writePointer(at(table));
  controller.add(0x18).writePointer(controller);controller.add(0x28).writePointer(controller.add(8));
  for(const x of [0x30,0x58]){const h=controller.add(x);h.writePointer(h);h.add(8).writePointer(h);}
  const data=allocate(slots.add(16).readPointer(),32*0xa8,8);if(data.isNull())throw Error('action allocation failed');
  data.writeByteArray(new Uint8Array(32*0xa8));const vector=Memory.alloc(24);vector.writePointer(data);
  vector.add(8).writePointer(data.add(0xa8));vector.add(16).writePointer(data.add(32*0xa8));
  current={result,vector,controller};data.writeU64(uint64(sources[2].rid));
  if(!lookup(manager.add(0x18).readPointer(),uint64(sources[2].rid),data.add(8)))throw Error('live action lookup failed');
  data.add(0x78).writeS32(kind);
  if(kind===1){data.add(0x28).writeU64(uint64(report.new_parent));
   const p=sources[0].info;data.add(0x34).writeFloat(p.add(0x2c).readFloat());
   data.add(0x38).writeFloat(p.add(0x30).readFloat());data.add(0x3c).writeFloat(p.add(0x34).readFloat()+400);}
  result.input_hex=hex(data,0xa8);
  if(hex(branch,2)!==originalBranch)throw Error('root branch differs before case');
  if(candidate)Memory.patchCode(branch,1,p=>p.writeU8(0xeb));
  if(hex(branch,2)!==(candidate?'eb12':originalBranch))throw Error('case branch readback differs');
  slots.writePointer(controller);slots.add(8).writePointer(vector);return 1;
 }catch(error){failure('prepare-case',error);return 0;}
}
function finishCase(){
 try{
  const {result,vector,controller}=current;
  if(result.candidate)Memory.patchCode(branch,1,p=>p.writeU8(0x74));result.original_branch_restored=hex(branch,2)===originalBranch;
  const begin=vector.readPointer(),bytes=vector.add(8).readPointer().sub(begin).toInt32();
  if(bytes<0xa8||bytes%0xa8||bytes>32*0xa8)throw Error('unexpected output vector size');
  for(let i=0;i<bytes/0xa8;i++){
   const row=begin.add(i*0xa8),info=row.add(8);
   result.actions.push({rid:row.readU64().toString(),kind:row.add(0x78).readS32(),template:info.add(8).readS32(),
    parent:info.add(0x20).readU64().toString(),merged:info.add(0x4c).readS32(),
    relative_quaternion:[0x50,0x54,0x58,0x5c].map(x=>info.add(x).readFloat()),bytes:hex(row,0xa8)});
  }
  result.controller_empty=[0x30,0x58].every(x=>{const h=controller.add(x);return h.readPointer().equals(h)&&h.add(8).readPointer().equals(h)&&h.add(0x10).readPointer().isNull()&&h.add(0x20).readU32()===0;});
  result.root_cache_empty=rootCache.add(0x20).readU32()===0;
  if(!result.controller_empty||!result.root_cache_empty||!result.original_branch_restored)throw Error('native case cleanup failed');
  destroy(vector);result.vector_destroyed=true;current=null;report.cases.push(result);index++;
 }catch(error){failure('finish-case',error);}
}
globalThis.runVillaNativeMergeBatch=known=>{
 if(armed||known.length<3)return;armed=true;
 report={kind:'villa_native_cross_root_probe',completed:false,thread:Process.getCurrentThreadId(),sources:known.slice(0,3),cases:[],
  actions_submitted:false,execution_mode:'native_trampoline_after_original_update',entry_branch_bytes:originalBranch,
  installed_patch:config.installed_patch,candidate_scope:config.installed_patch?'normal offline startup hook':'single byte in synchronous scratch dispatch, restored each case'};
 try{
  for(const row of config.guards)if(hex(at(row.address),row.hex.length/2)!==row.hex)throw Error('native guard differs: '+row.address.toString(16));
  globalThis.runVillaNativeEditorLifecycle(known);if(at(0x71e3240).readS32()!==1)throw Error('original cache not initialized');
  manager=new NativeFunction(at(0x1ab6a10),'pointer',[])();lookup=new NativeFunction(at(0x36d5290),'uchar',['pointer','uint64','pointer']);
  const allocator=at(0x67ed1b0).readPointer();slots.add(16).writePointer(allocator);
  allocate=new NativeFunction(allocator.readPointer().add(8).readPointer(),'pointer',['pointer','uint64','uint32']);
  destroy=new NativeFunction(at(0x2e4caf0),'void',['pointer']);rootCache=new NativeFunction(at(0x2e21bf0),'pointer',[])();
  const data=allocate(allocator,3*0xa8,8);if(data.isNull())throw Error('source allocation failed');data.writeByteArray(new Uint8Array(3*0xa8));
  sourceVector=Memory.alloc(24);sourceVector.writePointer(data);sourceVector.add(8).writePointer(data);sourceVector.add(16).writePointer(data.add(3*0xa8));
  sources=report.sources.map((rid,i)=>{const info=data.add(i*0xa8+8);sourceVector.add(8).writePointer(data.add((i+1)*0xa8));
   if(!lookup(manager.add(0x18).readPointer(),uint64(rid),info)||info.add(8).readS32()!==801)throw Error('live source lookup failed');return {rid,info,bytes:hex(info,0x70)};});
  report.old_parent=sources[0].info.add(0x20).readU64().toString();report.new_parent=sources[0].rid;
  report.input_mode='reparent_endpoint_to_existing_wall';
  if(report.old_parent==='0'||sources.some(s=>s.info.add(0x20).readU64().toString()!==report.old_parent))throw Error('source parents differ');
  for(const [address,name] of [[0x2e21d20,'root'],[0x2e22560,'prepare'],[0x2e24b90,'modify-prepare'],[0x2e24390,'modify-execute'],[0x2e24520,'modify-new'],[0x2e249d0,'modify-old']]){
   listeners.push(Interceptor.attach(at(address),{
    onEnter(args){const last=this.lastError;try{this.row=null;if(current!==null){const info=args[1].add(['modify-prepare','modify-execute','modify-new'].includes(name)?8:0);
     this.row={name,address,rid:info.readU64().toString(),parent:info.add(0x20).readU64().toString(),flags:hex(info.add(0x60),4)};current.result.trace.push(this.row);}}finally{this.lastError=last;}},
    onLeave(value){const last=this.lastError;try{if(this.row)this.row.returned=value.toString();}finally{this.lastError=last;}}
   }));
  }
  listeners.push(Interceptor.attach(at(0x2e220c0),{
   onEnter(args){const last=this.lastError;try{this.row=null;if(current!==null){this.output=args[2];this.row={name:'frame',root:args[1].toString(),
    position:[0x2c,0x30,0x34].map(x=>args[0].add(x).readFloat())};current.result.trace.push(this.row);}}finally{this.lastError=last;}},
   onLeave(value){const last=this.lastError;try{if(this.row){this.row.returned=value.toString();if((value.toInt32()&255)!==0)
    this.row.frame={plane:this.output.readS32(),position:[4,8,12].map(x=>this.output.add(x).readFloat()),
     quaternion:[16,20,24,28].map(x=>this.output.add(x).readFloat())};}}finally{this.lastError=last;}}
  }));
  listeners.push(Interceptor.attach(at(0x36dcea0),{
   onEnter(args){const last=this.lastError;try{this.row=null;if(current!==null){this.output=args[3];this.row={name:'physics',ray:[0,4,8,12,16,20].map(x=>args[1].add(x).readFloat())};current.result.trace.push(this.row);}}finally{this.lastError=last;}},
   onLeave(value){const last=this.lastError;try{if(this.row){this.row.returned=value.toString();if((value.toInt32()&255)!==0)
    this.row.hit={root:this.output.readU64().toString(),plane:this.output.add(0x10).readS32()};}}finally{this.lastError=last;}}
  }));
  callbacks={prepare:new NativeCallback(prepareCase,'int',['pointer']),finish:new NativeCallback(finishCase,'void',[])};
  const kernel=Process.getModuleByName('kernel32.dll');
  core=new CModule([
   'extern void *original_slot[];', 'extern void *args[];', 'extern void dispatch(void *,void *);',
   'extern int prepare(void *);', 'extern void finish(void);', 'extern unsigned int get_last_error(void);',
   'extern void set_last_error(unsigned int);',
   'void wrapper(void *tool){unsigned int error;((void(*)(void *))original_slot[0])(tool);',
   'error=get_last_error();while(prepare(tool)){dispatch(args[0],args[1]);finish();}set_last_error(error);}'
  ].join(String.fromCharCode(10)),{original_slot:originalSlot,args:slots,dispatch:at(0x2e26110),prepare:callbacks.prepare,finish:callbacks.finish,
   get_last_error:kernel.getExportByName('GetLastError'),set_last_error:kernel.getExportByName('SetLastError')});
  originalSlot.writePointer(Interceptor.replaceFast(at(0x36e6220),core.wrapper));
  globalThis.VILLA_CROSS_ROOT_KEEPALIVE={core,callbacks,slots,originalSlot,listeners};Interceptor.flush();
  send({kind:'villa_native_cross_root_armed',execution_mode:report.execution_mode,sources:report.sources});
 }catch(error){failure('arm',error);}
};
})();
