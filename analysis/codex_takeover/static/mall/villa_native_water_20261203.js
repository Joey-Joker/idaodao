// 隔离QA指定格子；原笔刷生成预览、动作、包边并经原发送器提交。
(() => {
'use strict';
const module=Process.getModuleByName('WuXia_Client_dx12.exe'),at=va=>module.base.add(va-0x400000);
const config=VILLA_NATIVE_WATER_CONFIG;
const hex=(p,n)=>Array.from(new Uint8Array(p.readByteArray(n)),b=>b.toString(16).padStart(2,'0')).join('');
const specs=[['paint_style1',1,0,1],['erase_style1',0,1,0],['paint_style2',1,0,2],['erase_style2',0,1,0]];
let armed=false,started=false,waiting=false,failed=false,index=0,brush=null,voxel,manager,pending;
let lookup,voxelLookup,voxelManager,getCache,getBorderInfo,construct,destruct,getVersion;
let readyToAdvance=false,driver=null,callbacks=null,lastIdleState='',frames=0,readyFrame=0,notBefore=0;
let allowedStep=config.visual_gate_file?-1:specs.length;
const originalUpdate=Memory.alloc(8),brushSlot=Memory.alloc(8),xy=Memory.alloc(8);
let borderRows=[];
function editorState(){
 const control=manager.add(0x48).readPointer(),context=manager.add(0x28).readPointer();
 return {control:control.toString(),context:context.toString(),busy:control.add(4).readS32(),
  sequence:control.readS32(),elapsed:control.add(0x10).readFloat()};
}
function snapshot(){
 const grid=voxel.add(0x68).readPointer(),cells=[],info=Memory.alloc(0x70);
 for(let y=0;y<47;y++)for(let x=0;x<47;x++){const style=grid.add(y*47+x).readU8();if(style)cells.push([x,y,style]);}
 const count=voxel.add(0x140).readU32(),nodes=[voxel.add(0x130).readPointer()],seen=new Set(),borders=[];
 const borderInfo=Memory.alloc(0x18);
 if(count>47*47)throw Error('native water border RID count invalid: '+count);
 while(nodes.length){
  const node=nodes.pop();if(node.isNull())continue;
  const address=node.toString();
  if(seen.has(address)||seen.size>=47*47)throw Error('native water border RID tree is cyclic or too large');
  seen.add(address);
  const cellIndex=node.add(0x20).readS32();
  if(cellIndex<0||cellIndex>=47*47)throw Error('native water border index invalid: '+cellIndex);
  borderInfo.writeByteArray(new Uint8Array(0x18));
  getBorderInfo(voxel,borderInfo,cellIndex);
  borders.push({index:cellIndex,rid: borderInfo.add(8).readU64().toString(),
   rid_map:node.add(0x28).readU64().toString(),template:borderInfo.readS32(),
   native_shape_code:borderInfo.add(0x10).readS32()});
  nodes.push(node.readPointer(),node.add(8).readPointer());
 }
 if(borders.length!==count)throw Error('native water border RID tree count differs');
 borders.sort((a,b)=>a.index-b.index);
 return {cells,voxel_dimensions:[voxel.add(0xf8).readS32(),voxel.add(0xfc).readS32()],
  voxel_origin:[0xc0,0xc4,0xc8].map(o=>voxel.add(o).readFloat()),
  cached_version:getVersion(manager.add(0x18).readPointer(),uint64(config.land)),
  pending_cells:getCache().add(0x30).readU32(),pending_edges:getCache().add(0x58).readU32(),
  border_cache:{source:'original_voxel_getter_0x2e30790',rid_count:count,borders},
  message_borders:borderRows.map(row=>{const found=lookup(manager.add(0x18).readPointer(),uint64(row.rid),info)!==0;
   return {...row,found,...(found?{actual_template:info.add(8).readS32(),
    actual_position:[0x2c,0x30,0x34].map(o=>info.add(o).readFloat())}:{})};})};
}
function fail(stage,error){failed=true;waiting=false;send({kind:'villa_native_water_failure',step:index,stage,reason:String(error)});}
function prepareAdvance(system){
 frames++;
 if(!armed||!started||!readyToAdvance||failed||waiting||index>allowedStep||frames<=readyFrame||Date.now()<notBefore||!system.equals(manager))return 0;
 try{
  if(index===specs.length){
   readyToAdvance=false;destruct(brush);brush=null;
   send({kind:'villa_native_water_complete',completed:true,steps:index,after:snapshot()});return 0;
  }
  const editor=editorState(),state=JSON.stringify([editor.busy,editor.context]);
  if(state!==lastIdleState){lastIdleState=state;send({kind:'villa_native_water_idle_check',step:index,frame:frames,editor});}
  if(editor.busy!==0||manager.add(0x28).readPointer().isNull())return 0;
  const [name,desired,previous,style]=specs[index];
  if(brush!==null){destruct(brush);brush=null;}
  const before=snapshot();
  if(before.pending_cells||before.pending_edges)throw Error('native water preview cache not empty');
  brush=Memory.alloc(0x100);brush.writeByteArray(new Uint8Array(0x100));
  construct(brush,desired,previous);
  brush.writePointer(at(desired?0x56b8630:0x56b8768));
  brush.add(0xa8).writeS32(3);brush.add(0xb8).writeU64(uint64(config.land));
  brush.add(0xd0).writePointer(voxel);brush.add(0xf8).writeU8(style);
  xy.writeS32(23);xy.add(4).writeS32(23);brushSlot.writePointer(brush);
  pending={step:index,name,before,editor,reply:null,sync:null};
  readyToAdvance=false;waiting=true;
  return 1;
 }catch(error){fail('prepare',error);return 0;}
}
function collectActions(){
 try{
  const vector=brush.add(0xd8),begin=vector.readPointer(),bytes=vector.add(8).readPointer().sub(begin).toInt32();
  if(bytes!==9*0xa8)throw Error('native brush did not generate nine actions: '+bytes);
  const actions=[];
  for(let n=0;n<9;n++){const row=begin.add(n*0xa8);actions.push({rid:row.readU64().toString(),
   kind:row.add(0x78).readS32(),action:row.add(0x80).readS32(),land:row.add(0x90).readU64().toString(),
   xyz:[0x84,0x88,0x8c].map(o=>row.add(o).readS32()),style:row.add(0x98).readU8(),bytes:hex(row,0xa8)});}
  Object.assign(pending,{preview:snapshot(),actions});
  send({kind:'villa_native_water_actions',...pending});return 1;
 }catch(error){fail('paint',error);return 0;}
}
function finishAdvance(){
 try{
  const vector=brush.add(0xd8);
  send({kind:'villa_native_water_submitted',step:index,name:specs[index][0],thread:Process.getCurrentThreadId(),
   brush_vector_empty:vector.add(8).readPointer().equals(vector.readPointer()),editor:editorState(),after:snapshot()});
 }catch(error){fail('commit',error);}
}
function installFrameDriver(){
 callbacks={prepare:new NativeCallback(prepareAdvance,'int',['pointer']),
  collect:new NativeCallback(collectActions,'int',[]),finish:new NativeCallback(finishAdvance,'void',[])};
 driver=new CModule(`
  extern void *original_update[];
  extern void *brush_slot[];
  extern unsigned char brush_xy[];
  extern unsigned int get_last_error(void);
  extern void set_last_error(unsigned int value);
  extern int prepare_advance(void *system);
  extern int collect_actions(void);
  extern void finish_advance(void);
  extern void original_paint(void *brush,void *xy);
  extern unsigned char original_commit(void *brush);
  void update_wrapper(void *system,float dt) {
   unsigned int error=get_last_error();
   set_last_error(error);
   ((void (*)(void *,float))original_update[0])(system,dt);
   error=get_last_error();
   if(prepare_advance(system)) {
    set_last_error(error);
    original_paint(brush_slot[0],brush_xy);
    if(collect_actions()) {
     set_last_error(error);
     original_commit(brush_slot[0]);
     finish_advance();
    }
   }
   set_last_error(error);
  }
 `,{original_update:originalUpdate,brush_slot:brushSlot,brush_xy:xy,
  get_last_error:Process.getModuleByName('kernel32.dll').getExportByName('GetLastError'),
  set_last_error:Process.getModuleByName('kernel32.dll').getExportByName('SetLastError'),
  prepare_advance:callbacks.prepare,collect_actions:callbacks.collect,finish_advance:callbacks.finish,
  original_paint:at(0x2e2d6b0),original_commit:at(0x2e2cff0)});
 originalUpdate.writePointer(Interceptor.replaceFast(at(0x36dd530),driver.update_wrapper));Interceptor.flush();
}
globalThis.runVillaNativeMergeBatch=known=>{
 if(armed||failed||known.length===0)return;
 try{
  for(const row of config.guards)if(hex(at(row.address),row.hex.length/2)!==row.hex)throw Error('native water code differs: '+row.address.toString(16));
  globalThis.runVillaNativeEditorLifecycle(known);
  if(at(0x71e3240).readS32()!==1)return;
  const fn=(va,result,args)=>new NativeFunction(at(va),result,args,{traps:'all'});
  manager=fn(0x1ab6a10,'pointer',[])();
  voxelManager=fn(0x2e26a80,'pointer',[])();voxelLookup=fn(0x2e252f0,'pointer',['pointer','uint64']);
  voxel=voxelLookup(voxelManager,uint64(config.land));
  if(voxel.isNull())throw Error('current land voxel unavailable');
  lookup=fn(0x36d5290,'uchar',['pointer','uint64','pointer']);getVersion=fn(0x36d7e10,'int',['pointer','uint64']);
  getBorderInfo=fn(0x2e30790,'pointer',['pointer','pointer','int']);
  getCache=fn(0x2e26b30,'pointer',[]);construct=fn(0x2e2cce0,'pointer',['pointer','int','int']);
  destruct=fn(0x2e2ce00,'void',['pointer']);
  for(const [site,event] of [[0x36cc610,'action_manager'],[0x36dbce0,'automatic_command'],[0x36dae10,'command_execute']]){
   Interceptor.attach(at(site),{onEnter(args){this.selected=waiting;if(!this.selected)return;
    send({kind:'villa_native_water_chain',step:index,event,phase:'enter',thread:Process.getCurrentThreadId(),
     caller:this.returnAddress.sub(module.base).add(0x400000).toString()});},
    onLeave(result){if(this.selected)send({kind:'villa_native_water_chain',step:index,event,phase:'leave',result_al:result.toInt32()&255});}});
  }
  Interceptor.attach(at(0x1d4f150),{onEnter(args){if(!waiting||args[1].toInt32()!==0x71b9)return;
   const p=args[2],n=p.readS32(),lands=[];
   for(let i=0;i<n;i++){const row=p.add(4+i*0x2faf),count=row.add(0x15).readS32(),cubes=[];
    for(let j=0;j<count;j++)cubes.push(Array.from(new Uint8Array(row.add(0x19+j*4).readByteArray(4))));
    lands.push({land:row.readU64().toString(),fix_dirty:row.add(8).readS32(),operation:row.add(0xc).readS32(),
     version:row.add(0x10).readS32(),cube_type:row.add(0x14).readU8(),cubes,
     pool_count:row.add(0x119).readU16(),border_count:row.add(0x2ab).readS32()});}
   send({kind:'villa_native_water_sender',step:index,lands,thread:Process.getCurrentThreadId(),
    caller:this.returnAddress.sub(module.base).add(0x400000).toString()});
  }});
  Interceptor.attach(at(0x2e28130),{
   onEnter(args){if(!waiting)return;this.selected=true;pending.reply={error:args[0].add(4).readS32(),lands:args[0].add(8).readS32()};},
   onLeave(){if(!this.selected)return;send({kind:'villa_native_water_reply_consumed',step:index,...pending.reply,after:snapshot()});
    if(pending.reply.error!==0)fail('reply','native water request rejected');}
  });
  Interceptor.attach(at(0x2e2a8b0),{
   onEnter(args){this.selected=waiting&&args[0].add(4).readU64().toString()===config.land;if(!this.selected)return;
    const p=args[0].add(4),n=p.add(0x13a6).readS32();if(n<0||n>256)throw Error('water border count invalid');
    borderRows=[];for(let i=0;i<n;i++){const row=p.add(0x13aa+i*40);borderRows.push({rid:row.readU64().toString(),
     template:row.add(8).readS32(),position:[12,16,20].map(o=>row.add(o).readFloat()),
     rotation:[24,28,32,36].map(o=>row.add(o).readFloat())});}
   },
   onLeave(){if(this.selected){pending.sync=snapshot();send({kind:'villa_native_water_sync_consumed',step:index,after:pending.sync});}}
  });
  Interceptor.attach(at(0x2e2b020),{
   onEnter(args){const p=args[0];this.version=null;const n=p.add(4).readS32();for(let i=0;i<n;i++){
    const row=p.add(8+12*i);if(row.readU64().toString()===config.land)this.version=row.add(8).readS32();}},
   onLeave(){if(failed||this.version===null)return;
    try{
     if(!started){if(this.version<2)return;started=true;readyToAdvance=true;readyFrame=frames+1;notBefore=Date.now()+config.step_hold_ms;return;}
     if(!waiting)return;
     if(pending.reply===null||pending.sync===null)throw Error('version preceded water reply or sync');
     const after=snapshot(),expected=specs[index][1]?specs[index][3]:0;
     if(after.cells.length!==(expected?9:0)||after.cells.some(r=>r[2]!==expected)||after.pending_cells||after.pending_edges)
      throw Error('native water state after consumption differs');
     send({kind:'villa_native_water_step_complete',step:index,name:specs[index][0],version:this.version,editor:editorState(),after});
     waiting=false;index++;
     readyToAdvance=true;readyFrame=frames+1;notBefore=Date.now()+config.step_hold_ms;
    }catch(error){fail('version',error);}
   }
  });
  installFrameDriver();
  if(config.visual_gate_file){
   const gateTimer=setInterval(()=>{
    if(failed||index===specs.length&&!readyToAdvance){clearInterval(gateTimer);return;}
    try{
     const text=File.readAllText(config.visual_gate_file).trim(),value=Number(text);
     if(!Number.isInteger(value)||String(value)!==text||value<allowedStep||value>specs.length||value< -1)
      throw Error('QA visual step gate invalid: '+text);
     allowedStep=value;
    }catch(error){clearInterval(gateTimer);fail('visual_gate',error);}
   },250);
  }
  armed=true;send({kind:'villa_native_water_armed',land:config.land,initial:snapshot(),editor:editorState(),
   execution_mode:'native_trampoline_after_original_manager_update',frame_entry:'0x36dd530',
   scope:'QA cell coordinates and brush setup; original validation, paint, action manager, sender, network and handlers'});
 }catch(error){fail('arm',error);}
};
})();
