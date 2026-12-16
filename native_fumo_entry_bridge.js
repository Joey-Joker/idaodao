// Restore only omitted tab5 through this build's original GFx APIs.
// Native calls occur synchronously in the original SetButtonBarFilter call.
// Keep the verified original and our actual attached bytes in this lexical
// authority. Other bundled hooks may share invoke, but an unknown detour or a
// copied global marker is never evidence that the original was verified.
const __offlineFumoEntryNativeAuthority=(()=>{
 const marker='__offlineFumoVerifiedNativeEntrypoints';
 const originals=Object.freeze({
  0x2351fd0:'48894c24085556574154415541564157488d6c24d94881ec',
  0x18a29e0:'488bc45741544155415641574883ec6048c740b8feffffff'
 });
 const issued=new WeakMap();
 function validBase(base){return typeof base==='string'&&/^0x[0-9a-f]+$/.test(base)&&BigInt(base)>0n;}
 function publish(host,base,readBytes){
  // install() has verified every original guard and flushed both own hooks.
  if(!validBase(base)||issued.has(host)||Object.getOwnPropertyDescriptor(host,marker)!==undefined)
   throw Error('fumo native proof publication conflict');
  const entries={};
  for(const [key,original]of Object.entries(originals)){
   const va=Number(key),attached=readBytes(va,original.length/2);
   if(typeof attached!=='string'||attached.length!==original.length||!/^[0-9a-f]+$/.test(attached))throw Error('fumo attached bytes unavailable');
   entries[key]=Object.freeze({address:'0x'+(BigInt(base)+BigInt(va-0x400000)).toString(16),
    original_bytes:original,attached_bytes:attached});
  }
  const proof=Object.freeze({version:1,producer:'fumo_entry_original_guard_v1',
   module:'WuXia_Client_dx12.exe',base,entries:Object.freeze(entries)});
  Object.defineProperty(host,marker,{value:proof,writable:false,configurable:false,enumerable:false});
  issued.set(host,proof);return proof;
 }
 function accepts(host,base,va,expected,current){
  const proof=issued.get(host),d=Object.getOwnPropertyDescriptor(host,marker),original=originals[va];
  return !!(proof&&d&&d.value===proof&&!d.writable&&!d.configurable&&validBase(base)&&proof.base===base&&
   original&&(expected===original||(va===0x18a29e0&&expected===original.slice(0,32)))&&
   typeof current==='string'&&current.length===expected.length&&
   proof.entries[va].address==='0x'+(BigInt(base)+BigInt(va-0x400000)).toString(16)&&
   current===proof.entries[va].attached_bytes.slice(0,expected.length));
 }
 return Object.freeze({publish,accepts});
})();
(() => {
 'use strict';
 const V={builder:0x2351fd0,invoke:0x18a29e0,callerReturn:0x23524eb,method:0x55c5b60,
  arraySize:0x18a26b0,getElement:0x18a26e0,getMember:0x18a2380,setMember:0x18a2290,
  setElement:0x18a2730,resetValue:0x18a22d0,createObject:0x3dec780,createString:0x3dec740,
  localize:0x2662e60,world:0x6ee5058,playerVtable:0x54aee18,map:0x67ef9e4};
 const GUARDS=[
  [0x2351fd0,'48894c24085556574154415541564157488d6c24d94881ec'],
  [0x23520d0,'418d45fc83f8010f86df030000'],
  [0x23524df,'488d157a362703e8f50455ff'],
  [0x18a29e0,'488bc45741544155415641574883ec6048c740b8feffffff'],
  [0x18a26b0,'488b5110488bc24885d27503488b014885c074174885d27503488b11488b4a10488b5220488b0148ff6050'],
  [0x18a26e0,'448bd2488b5110488bc24885d27503488b014885c0742b4d85c074264d8b4810'],
  [0x18a2380,'4883ec384c8bda488b5110488bc24885d27503488b014885'],
  [0x18a2290,'4883ec388b41184c8bd9488b4910258f0000003c0a4d8bc8'],
  [0x18a2730,'448bd2488b5110488bc24885d27503488b014885c074264d8b48104d85c97503'],
  [0x18a22d0,'48895c2408574883ec208b41188bfac1e806488bd9a80174'],
  [0x3dec780,'488b49184c8b1149ffa270010000'],
  [0x3dec740,'488b4918488b0148ffa060010000'],
  [0x2662e60,'40574883ec3048c7442420feffffff48895c244048896c24']
 ];
 const LABEL_KEY='ENHANCE_PANEL_TITLE5';
 function same(a,b){return !!a&&!!b&&['actor','scene','map_id','world','player'].every(k=>a[k]===b[k]);}
 function validScope(s){
  return !!s&&typeof s.actor==='string'&&/^[1-9][0-9]{0,19}$/.test(s.actor)&&
   typeof s.scene==='string'&&s.scene.length>0&&s.scene.length<=128&&
   Number.isInteger(s.map_id)&&s.map_id>0&&typeof s.world==='string'&&typeof s.player==='string';
 }
 function checkGuards(env){
  for(const [va,want]of GUARDS){
   const actual=env.codeBytes(va,want.length/2);
   if(actual!==want&&!__offlineFumoEntryNativeAuthority.accepts(env.nativeHost,env.nativeBase,va,want,actual))
    throw Error('code_guard_'+va.toString(16));
  }
 }
 function entryPlan(ids){
  if(ids.some(id=>!Number.isInteger(id))||new Set(ids).size!==ids.length)throw Error('tab_ids_invalid');
  if(ids.includes(5))return {append:false};
  if(ids.length<3||ids.length>4||ids[0]!==1||ids[1]!==6||ids[2]!==7||(ids.length===4&&ids[3]!==8))throw Error('original_tab_list_changed');
  return {append:true,index:ids.length};
 }
 function createBridge(env){
  const builders=new Map();let disabled=false,busy=false;
  function log(kind,reason,extra={}){env.log({kind:'fumo_entry_bridge_'+kind,reason,...extra});}
  function fail(error){disabled=true;builders.clear();log('disabled',String(error).slice(0,220));}
  return {
   disabled:()=>disabled,fail,
   beginBuilder(panel){
    if(disabled)return null;
    try{
     const owner=env.owner();if(!owner.ok||!validScope(owner.scope)){log('rejected',owner.reason||'owner_not_ready');return null;}
     const thread=env.threadId();if(builders.has(thread)){log('rejected','builder_reentry');return null;}
     const ticket={panel,thread,scope:{...owner.scope}};builders.set(thread,ticket);return ticket;
    }catch(e){fail(e);return null;}
   },
   endBuilder(ticket){if(ticket&&builders.get(ticket.thread)===ticket)builders.delete(ticket.thread);},
   invoke(call){
    if(disabled)return {ok:false,reason:'disabled'};
    const ticket=builders.get(env.threadId());
    if(!ticket||call.caller!==V.callerReturn)return {ok:false,reason:'unrelated_call'};
    if(busy){log('rejected','invoke_reentry');return {ok:false,reason:'invoke_reentry'};}
    busy=true;
    try{
     const owner=env.owner();if(!owner.ok||!same(ticket.scope,owner.scope)){log('rejected','scope_changed');return {ok:false,reason:'scope_changed'};}
     env.checkCall(ticket.panel,call);checkGuards(env);
     const ids=env.readIds(call.array),plan=entryPlan(ids);
     if(!plan.append)return {ok:true,duplicate:true};
     const label=env.localize(LABEL_KEY);
     if(typeof label!=='string'||label.length===0||label===LABEL_KEY)throw Error('original_label_unavailable');
     // Adapter constructs the complete object first, rechecks scope, then uses
     // the original SetElement at the previous size. It releases temporary refs.
     env.append(ticket.panel,call.array,plan.index,label,()=>{
      const current=env.owner();if(!current.ok||!same(ticket.scope,current.scope)||ticket.thread!==env.threadId())throw Error('scope_changed_before_append');
     });
     const after=env.readIds(call.array);
     if(after.length!==ids.length+1||!ids.every((id,i)=>after[i]===id)||after[ids.length]!==5)throw Error('append_postcondition');
     log('entry_appended','original_GFx_SetElement',{actor:ticket.scope.actor,scene:ticket.scope.scene,map_id:ticket.scope.map_id,title_id:5,runtime_ui_verified:false});
     return {ok:true,duplicate:false};
    }catch(e){fail(e);return {ok:false,reason:'disabled'};}finally{busy=false;}
   }
  };
 }
 function install(env){
  checkGuards(env);const bridge=createBridge(env);
  const builder=env.attach(V.builder,{
   onEnter(args){this.ticket=bridge.beginBuilder(args[0]);},
   onLeave(){bridge.endBuilder(this.ticket);}
  });
  let invocation;
  try{
   invocation=env.attach(V.invoke,{onEnter(args){try{bridge.invoke(env.callInfo(this,args));}catch(e){bridge.fail(e);}}});
   env.flush();
   __offlineFumoEntryNativeAuthority.publish(env.nativeHost,env.nativeBase,(va,n)=>env.codeBytes(va,n));
  }catch(e){if(invocation)invocation.detach();builder.detach();throw e;}
  env.log({kind:'fumo_entry_bridge_installed',runtime_ui_verified:false});return bridge;
 }
 function bootstrap(env,schedule){
  let attempts=0,done=false;
  function attempt(){
   if(done)return;attempts++;
   try{checkGuards(env);}catch(e){
    if(attempts<900){schedule(attempt,100);return;}
    done=true;env.log({kind:'fumo_entry_bridge_unavailable',reason:String(e),attempts});return;
   }
   done=true;try{install(env);}catch(e){env.log({kind:'fumo_entry_bridge_install_failed',reason:String(e)});}
  }
  attempt();return {done:()=>done,attempts:()=>attempts};
 }
 if(typeof module!=='undefined'&&module.exports){module.exports={V,GUARDS,LABEL_KEY,entryPlan,createBridge,install,bootstrap,nativeAuthority:__offlineFumoEntryNativeAuthority};return;}
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=va=>base.add(va-0x400000);
 const hex=bytes=>Array.from(new Uint8Array(bytes),n=>n.toString(16).padStart(2,'0')).join('');
 const nullp=ptr(0),functions=new Map();
 function native(va,ret,args){if(!functions.has(va))functions.set(va,new NativeFunction(at(va),ret,args,'win64'));return functions.get(va);}
 function raw(wrapper){const borrowed=wrapper.add(0x10).readPointer();return borrowed.isNull()?wrapper.readPointer():borrowed;}
 function type(value){return value.add(0x18).readU32()&0x8f;}
 function temporary(){
  // Same raw-value initialization as original18A3080, without its shared_ptr.
  const value=Memory.alloc(0x30),wrapper=Memory.alloc(0x18);
  value.writeS64(-1);value.add(8).writeS64(-1);value.add(0x10).writePointer(nullp);value.add(0x18).writeU32(0);
  wrapper.writePointer(value);wrapper.add(8).writePointer(nullp);wrapper.add(0x10).writePointer(nullp);
  return {value,wrapper};
 }
 function release(item){native(V.resetValue,'void',['pointer','int'])(item.value,0);}
 function requireValue(value,want){if(value.isNull()||type(value)!==want||value.add(0x10).readPointer().isNull())throw Error('GFx_type_'+want);}
 function ids(array){
  requireValue(raw(array),9);const count=native(V.arraySize,'uint',['pointer'])(array);
  if(count<1||count>9)throw Error('GFx_array_count');const row=temporary(),id=temporary(),out=[];
  try{
   for(let i=0;i<count;i++){
    if(!native(V.getElement,'uint8',['pointer','uint','pointer'])(array,i,row.wrapper))throw Error('GFx_get_element');
    requireValue(row.value,8);
    if(!native(V.getMember,'uint8',['pointer','pointer','pointer'])(row.wrapper,Memory.allocUtf8String('title_id'),id.wrapper)||type(id.value)!==3)throw Error('GFx_title_id');
    out.push(id.value.add(0x20).readS32());
   }
   return out;
  }finally{release(id);release(row);}
 }
 const env={
  nativeHost:globalThis,nativeBase:base.toString(),flush:()=>Interceptor.flush(),
  log:send,codeBytes:(va,n)=>hex(at(va).readByteArray(n)),threadId:()=>Process.getCurrentThreadId(),attach:(va,callbacks)=>Interceptor.attach(at(va),callbacks),
  owner(){
   const context=typeof globalThis.__offlineIdentityContextScope==='function'?globalThis.__offlineIdentityContextScope():null;
   if(!context)return {ok:false,reason:'identity_scope_not_ready'};
   const world=at(V.world).readPointer();if(world.isNull())return {ok:false,reason:'native_world_not_ready'};
   const player=world.add(0x130).readPointer();if(player.isNull())return {ok:false,reason:'native_player_not_ready'};
   if(!player.readPointer().equals(at(V.playerVtable))||player.add(0xe91).readU8()!==0)return {ok:false,reason:'native_player_type_or_availability'};
   if(player.add(0x508).readU64().toString()!==context.actor||at(V.map).readU32()!==context.map_id)return {ok:false,reason:'native_actor_or_map_changed'};
   return {ok:true,scope:{...context,world:String(world),player:String(player)}};
  },
  callInfo(invocation,args){return {caller:Number(invocation.returnAddress.sub(base).toString())+0x400000,root:args[0],method:args[1],result:args[2],array:args[3],argc:args[4].toUInt32()};},
  checkCall(panel,call){
   if(!call.root.equals(panel.add(0xa0))||!call.method.equals(at(V.method))||call.argc!==1||!call.result.isNull()||call.array.isNull())throw Error('not_original_tab_filter');
  },
  readIds:ids,
  localize(key){
   const p=native(V.localize,'pointer',['pointer'])(Memory.allocUtf8String(key));
   if(p.isNull())throw Error('original_localization_null');
   // Original label is a null-terminated narrow game-localization string.
   let n=0;while(n<4096&&p.add(n).readU8()!==0)n++;if(n===4096)throw Error('original_localization_unterminated');
   return p.readUtf8String(n);
  },
  append(panel,array,index,label,beforeWrite){
   const movie=panel.add(0x90).readPointer();if(movie.isNull())throw Error('panel_movie_owner_null');
   const proxy=movie.add(0x10).readPointer();if(proxy.isNull()||proxy.add(0x18).readPointer().isNull())throw Error('panel_movie_null');
   const object=temporary(),text=temporary(),number=temporary();
   try{
    native(V.createObject,'void',['pointer','pointer','pointer','pointer','uint'])(proxy,object.value,nullp,nullp,0);
    requireValue(object.value,8);
    if(!object.value.add(0x10).readPointer().equals(raw(array).add(0x10).readPointer()))throw Error('different_GFx_movie_interface');
    native(V.createString,'void',['pointer','pointer','pointer'])(proxy,text.value,Memory.allocUtf8String(label));
    requireValue(text.value,6);
    number.value.add(0x18).writeU32(3);number.value.add(0x20).writeS32(5);
    const set=native(V.setMember,'uint8',['pointer','pointer','pointer']);
    if(!set(object.value,Memory.allocUtf8String('label'),text.value)||!set(object.value,Memory.allocUtf8String('title_id'),number.value))throw Error('GFx_new_tab_members');
    beforeWrite();
    if(native(V.arraySize,'uint',['pointer'])(array)!==index)throw Error('tab_array_changed_before_append');
    if(!native(V.setElement,'uint8',['pointer','uint','pointer'])(array,index,object.wrapper))throw Error('GFx_append_failed');
   }finally{release(number);release(text);release(object);}
  }
 };
 bootstrap(env,(fn,delay)=>setTimeout(fn,delay));
})();
