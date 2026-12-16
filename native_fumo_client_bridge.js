// Restore this build's omitted Fumo consumer. Only the original1998 handler's
// onLeave may call its original setter. Timer/receiver callbacks never call it.
(() => {
 'use strict';
 const V={decoder:0x3ad7130,decoderCaller:0x3c1c694,decoderReturn:0x3c1c699,
  handler:0x29cafd0,setter:0x1c4d490,refresh:0x1c4da80,constructor:0x1c1149c,
  owner:0x67ef988,managerVtable:0x54eacd0,world:0x6ee5058,playerVtable:0x54aee18,map:0x67ef9e4};
 const GUARDS=[
  [0x3ad7130,'48895c2410574883ec20488b4210488bf9488b4a08488bda'],
  [0x3c1c694,'e897aaebff'],
  [0x29cafd0,'40534883ec3048c7442420feffffff488d59044885db0f84'],
  [0x1c4d490,'48895424105556574154415541564157488d6c24d94881eca000000048c745b7'],
  [0x1c4da80,'44884c242048894c240855574154415541564157488d6c24'],
  [0x1c1149c,'488d4b0833d241b88a030000e8a1f14902']
 ];
 const FULL_SIZE=0x38a,LEAF_SIZE=0x487,SLOT_STRIDE=0x4dc,SLOT_OFFSET=0x55;
 const TAGGED_SIZE=4+1+13*SLOT_STRIDE,ARRAY_SIZE=1+13*LEAF_SIZE;
 function bytes(value,length){
  if(!(value instanceof Uint8Array)||value.length!==length)throw Error('POD_size_'+length);
  return new Uint8Array(value);
 }
 const view=b=>new DataView(b.buffer,b.byteOffset,b.byteLength);
 const equal=(a,b)=>a.length===b.length&&a.every((value,index)=>value===b[index]);
 const hex=b=>Array.from(b,v=>v.toString(16).padStart(2,'0')).join('');
 function fullPod(value){
  const source=bytes(value,FULL_SIZE),v=view(source),count=v.getInt32(0,true),out=new Uint8Array(FULL_SIZE),seen=new Set();
  if(count<0||count>64)throw Error('learned_count');
  for(let i=0;i<count;i++){
   const p=4+i*9,slot=v.getInt32(p,true),type=source[p+4],level=v.getInt32(p+5,true),key=slot+':'+type;
   if(slot<0||slot>=13||(type!==1&&type!==2)||level<0||level>3||seen.has(key))throw Error('learned_row');
   seen.add(key);out.set(source.subarray(p,p+9),p);
  }
  const names=source[0x249];if(source[0x248]>=10||names>10)throw Error('full_plan_count');
  view(out).setInt32(0,count,true);out.set(source.subarray(0x244,0x24a),0x244);
  for(let i=0;i<names;i++){
   const p=0x24a+32*i,row=source.subarray(p,p+32),end=row.indexOf(0);if(end<0)throw Error('plan_name_not_terminated');out.set(row.subarray(0,end+1),p);
  }
  return out;
 }
 function leafPod(value){
  const source=bytes(value,LEAF_SIZE),v=view(source),out=new Uint8Array(LEAF_SIZE),o=view(out),domains=source[0];
  if(domains>2)throw Error('fumo_domain_count');out[0]=2;
  for(let domain=0;domain<2;domain++){
   const base=1+domain*0x243,subcount=domain<domains?source[base]:0;
   if(subcount>2)throw Error('fumo_sub_count');out[base]=2;
   for(let sub=0;sub<2;sub++){
    const p=base+1+sub*0x121;if(sub>=subcount)continue;
    const count=v.getInt32(p+4,true),spares=source[p+0xd0];
    if(count<0||count>10||spares>10)throw Error('fumo_set_or_spare_count');
    o.setInt32(p,v.getInt32(p,true),true);o.setInt32(p+4,count,true);
    out.set(source.subarray(p+8,p+8+20*count),p+8);out[p+0xd0]=spares;
    out.set(source.subarray(p+0xd1,p+0xd1+8*spares),p+0xd1);
   }
  }
  return out;
 }
 function slotPod(value){
  const source=bytes(value,TAGGED_SIZE);if(view(source).getUint32(0,true)!==0x1998||source[4]!==13)throw Error('not_complete_1998');
  const out=new Uint8Array(ARRAY_SIZE);out[0]=13;
  for(let slot=0;slot<13;slot++){
   const p=5+slot*SLOT_STRIDE+SLOT_OFFSET;
   out.set(leafPod(source.subarray(p,p+LEAF_SIZE)),1+slot*LEAF_SIZE);
  }
  return out;
 }
 function validScope(s){
  try{return !!s&&typeof s.scene==='string'&&s.scene.length>0&&s.scene.length<=128&&typeof s.actor==='string'&&/^[1-9][0-9]{0,19}$/.test(s.actor)&&BigInt(s.actor)<2n**64n&&((BigInt(s.actor)>>48n)&15n)===1n&&Number.isInteger(s.map_id)&&s.map_id>0&&s.map_id<2147483648&&typeof s.world==='string'&&typeof s.player==='string';}catch(_){return false;}
 }
 const same=(a,b)=>!!a&&!!b&&['scene','actor','map_id','world','player'].every(k=>a[k]===b[k]);
 function createBridge(env){
  let metadata=null,scope=null,last=null,busy=false,disabled=false;
  function event(kind,reason,extra={}){env.log({kind:'fumo_client_bridge_'+kind,reason,...extra});}
  function revoke(reason){metadata=null;scope=null;last=null;event('revoked',reason);}
  function disable(error,phase){disabled=true;metadata=null;scope=null;last=null;event('disabled',String(error).slice(0,220),{phase});}
  function owner(){
   const current=env.owner();
   if(!current.ok||!validScope(current.scope)){revoke(current.reason||'owner_scope_not_ready');return null;}
   if(scope&&!same(scope,current.scope))revoke('owner_scope_changed');
   scope={...current.scope};return {...scope};
  }
  function begin(){
   if(disabled)return null;
   try{const current=owner();return current?{scope:current,thread:env.threadId()}:null;}catch(e){disable(e,'scope');return null;}
  }
  function still(ticket){const current=owner();return !!current&&same(ticket.scope,current)&&ticket.thread===env.threadId();}
  return {
   disabled:()=>disabled,
   fail(error,phase){disable(error,phase);},
   beginFull(caller){if(caller!==V.decoderReturn){event('rejected','decoder_caller');return null;}return begin();},
   captureFull(ticket,status,pod){
    if(disabled||!ticket)return false;
    try{
     if(status!==0){revoke('decoder_failed');return false;}
     if(!still(ticket)){revoke('decoder_scope_or_thread_changed');return false;}
     metadata={scope:{...ticket.scope},bytes:fullPod(pod)};return true;
    }catch(e){disable(e,'full_info');return false;}
   },
   beginSlot(mid,count){if(mid!==0x1998||count!==13){event('rejected','not_complete_1998');return null;}return begin();},
   applySlot(ticket,tagged){
    if(disabled||!ticket)return {ok:false,reason:'not_ready'};
    if(busy){event('rejected','setter_reentry');return {ok:false,reason:'setter_reentry'};}
    let phase='scope';busy=true;
    try{
     if(!still(ticket)){revoke('handler_scope_or_thread_changed');return {ok:false,reason:'scope_changed'};}
     if(!metadata||!same(metadata.scope,ticket.scope)){event('rejected','full_info_not_ready');return {ok:false,reason:'full_info_not_ready'};}
     phase='slot_pod';const slots=slotPod(tagged),full=new Uint8Array(metadata.bytes);
     phase='native_guard';env.checkSetterGuards();
     const manager=env.manager(),key=JSON.stringify([ticket.scope,manager.key,hex(full),hex(slots)]);
     if(key===last){event('duplicate','same_scope_and_state');return {ok:true,duplicate:true};}
     if(!still(ticket)||!same(metadata.scope,ticket.scope))throw Error('owner_changed_before_write');
     phase='full_write';env.writeFull(manager,full);
     phase='native_setter';env.callSetter(manager,slots);
     phase='postcondition';if(!still(ticket))throw Error('owner_changed_after_setter');env.verify(manager,full);
     last=key;event('native_setter_returned','original_1C4D490',{actor:scope.actor,scene:scope.scene,map_id:scope.map_id,runtime_ui_verified:false});
     return {ok:true,duplicate:false};
    }catch(e){disable(e,phase);return {ok:false,reason:'disabled',phase};}finally{busy=false;}
   }
  };
 }
 function install(env){
  for(const [va,want]of GUARDS){
   let got;try{got=env.codeBytes(va,want.length/2);}catch(_){return {ok:false,reason:'original_code_not_ready',guard:va};}
   if(got!==want)return {ok:false,reason:'original_code_not_ready',guard:va};
  }
  const bridge=createBridge(env),handles=[];
  try{
   handles.push(env.attach(V.decoder,{
    onEnter(args){try{this.ticket=bridge.beginFull(env.originalVa(this.returnAddress));this.out=this.ticket?args[0]:null;}catch(e){bridge.fail(e,'decoder_enter');}},
    onLeave(ret){try{if(this.ticket){const code=env.returnCode(ret);bridge.captureFull(this.ticket,code,code===0?env.readBytes(this.out,FULL_SIZE):null);}}catch(e){bridge.fail(e,'decoder_leave');}finally{this.out=null;this.ticket=null;}}
   }));
   handles.push(env.attach(V.handler,{
    onEnter(args){try{this.input=args[0];this.ticket=bridge.beginSlot(env.readU32(this.input),env.readU8(this.input,4));}catch(e){bridge.fail(e,'handler_enter');}},
    onLeave(){try{if(this.ticket)bridge.applySlot(this.ticket,env.readBytes(this.input,TAGGED_SIZE));}catch(e){bridge.fail(e,'handler_leave');}finally{this.input=null;this.ticket=null;}}
   }));
  }catch(e){for(const handle of handles)handle.detach();env.log({kind:'fumo_client_bridge_disabled',reason:String(e).slice(0,220),phase:'attach'});return {ok:false,reason:'attach_failed'};}
  env.log({kind:'fumo_client_bridge_ready',native_call_site:'original_1998_handler_onLeave_only'});
  return {ok:true,bridge,handles};
 }
 function bootstrap(env,schedule,{maximum=900,interval=100}={}){
  let attempts=0,done=false;
  function attempt(){
   if(done)return;attempts++;const result=install(env);
   if(result.ok||result.reason==='attach_failed'){done=true;return;}
   if(attempts>=maximum){done=true;env.log({kind:'fumo_client_bridge_unavailable',reason:'original_code_guard_timeout',guard:result.guard,attempts});return;}
   schedule(attempt,interval);
  }
  attempt();return {done:()=>done,attempts:()=>attempts};
 }
 if(typeof module!=='undefined'&&module.exports){module.exports={V,GUARDS,FULL_SIZE,LEAF_SIZE,SLOT_STRIDE,SLOT_OFFSET,TAGGED_SIZE,ARRAY_SIZE,fullPod,leafPod,slotPod,validScope,createBridge,install,bootstrap};return;}
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000);
 let setter=null;
 function readBytes(pointer,length){return new Uint8Array(pointer.readByteArray(length));}
 function range(pointer,length){
  const found=Process.findRangeByAddress(pointer);
  if(!found||!found.protection.includes('r')||!found.protection.includes('w')||pointer.add(length).compare(found.base.add(found.size))>0)throw Error('legacy_manager_memory_range');
 }
 const env={
  log:send,codeBytes:(va,length)=>hex(readBytes(at(va),length)),threadId:()=>Process.getCurrentThreadId(),
  originalVa:pointer=>Number(pointer.sub(base).toString())+0x400000,returnCode:ret=>ret.toInt32(),
  readBytes,readU32:pointer=>pointer.readU32(),readU8:(pointer,offset)=>pointer.add(offset).readU8(),attach:(va,callbacks)=>Interceptor.attach(at(va),callbacks),
  owner(){
   const context=typeof globalThis.__offlineIdentityContextScope==='function'?globalThis.__offlineIdentityContextScope():null;
   if(!context)return {ok:false,reason:'identity_scope_not_ready'};
   const world=at(V.world).readPointer();if(world.isNull())return {ok:false,reason:'native_world_not_ready'};
   const player=world.add(0x130).readPointer();if(player.isNull())return {ok:false,reason:'native_player_not_ready'};
   if(!player.readPointer().equals(at(V.playerVtable))||player.add(0xe91).readU8()!==0)return {ok:false,reason:'native_player_type_or_availability'};
   if(player.add(0x508).readU64().toString()!==context.actor||at(V.map).readU32()!==context.map_id)return {ok:false,reason:'native_actor_or_map_changed'};
   return {ok:true,scope:{...context,world:String(world),player:String(player)}};
  },
  checkSetterGuards(){for(const [va,want]of GUARDS.filter(row=>row[0]===V.setter||row[0]===V.refresh||row[0]===V.constructor))if(this.codeBytes(va,want.length/2)!==want)throw Error('original_setter_guard_'+va.toString(16));},
  manager(){
   const owner=at(V.owner).readPointer();if(owner.isNull())throw Error('legacy_manager_owner_not_ready');
   const pointer=owner.add(0x30).readPointer();if(pointer.isNull()||!pointer.readPointer().equals(at(V.managerVtable)))throw Error('legacy_manager_type');
   range(pointer,0x6a8);return {pointer,key:String(pointer)};
  },
  writeFull(manager,full){manager.pointer.add(8).writeByteArray(full.buffer);},
  callSetter(manager,slots){
   // This method is reachable only through bridge.applySlot in29CAFD0.onLeave.
   const pod=Memory.alloc(ARRAY_SIZE);pod.writeByteArray(slots.buffer);
   if(setter===null)setter=new NativeFunction(at(V.setter),'void',['pointer','pointer'],'win64');
   setter(manager.pointer,pod);
  },
  verify(manager,full){
   if(this.manager().key!==manager.key)throw Error('legacy_manager_changed');
   if(!equal(readBytes(manager.pointer.add(8),FULL_SIZE),full))throw Error('legacy_metadata_changed');
   if(manager.pointer.add(0x5ec).readU32()!==13||manager.pointer.add(0x614).readU32()!==13)throw Error('legacy_fumo_cache_not_complete');
  }
 };
 bootstrap(env,(callback,delay)=>setTimeout(callback,delay));
})();
