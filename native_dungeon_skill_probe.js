// Observe the original client skill path; never call natives or alter state.
(() => {
 'use strict';
 const LIMIT_MS=900000,INSTALL_MS=90000,MAX_EVENTS=320;
 // Saved original client_text_nr2.bin and original PE, verified before attach.
 const SPECS=Object.freeze([
  {name:'request',va:0x1a77a00,signature:'488bc44488482044884018555657415441554156'},
  {name:'expression',va:0x1a7de30,signature:'48895c240848896c2410488974241848897c2420'},
  {name:'send',va:0x1a75d30,signature:'488bc45556574154415541564157488d68b84881'},
  {name:'logger',va:0x708910,signature:'4c894c2420448944241855535657415441554156'},
  {name:'state',va:0x1a708e0,signature:'48895c2408574883ec20418bd8488bf9e88b28fb'}
 ]);
 const REASONS=Object.freeze([
  {va:0x54bb3d8,caller:0x1a79234,reason:'not_learned'},
  {va:0x54bb748,caller:0x1a7df47,reason:'expression_function'},
  {va:0x54baee8,caller:0x1a74c6c,reason:'cooldown_send'}
 ]);
 function createProbe(env){
  const born=env.now(),handles=[],calls={},requests=new Map();let installTimer=null,sampleTimer=null;
  let stopped=false,ready=null,events=0,serial=0,lastState=null,waiting=false;
  function emit(record){
   if(stopped)return;
   if(events>=MAX_EVENTS){stop('event_limit');return;}
   events++;env.send({...record,kind:'dungeon_skill_probe_'+record.kind,time_ms:env.now()});
  }
  function stop(reason){
   if(stopped)return;stopped=true;
   if(installTimer!==null)env.clearTimeout(installTimer);
   if(sampleTimer!==null)env.clearInterval(sampleTimer);
   for(const handle of handles)handle.detach();
   env.send({kind:'dungeon_skill_probe_stopped',reason,events,calls,elapsed_ms:env.now()-born});
  }
  function alive(){
   if(stopped)return false;
   if(ready!==null&&env.now()-ready>=LIMIT_MS){stop('duration_limit');return false;}
   return true;
  }
  function safe(where,fn){
   if(!alive())return;
   try{return fn();}catch(e){emit({kind:'read_error',where,error:String(e)});stop('read_error');}
  }
  function observer(spec){
   if(spec.name==='logger')return {onEnter(args){safe('logger',()=>{
    const reason=env.reason(args[3],this.returnAddress);if(!reason)return;
    calls.logger=(calls.logger||0)+1;
    emit({kind:'blocked',reason:reason.reason,value_raw:String(args[4]),snapshot:env.snapshot()});
   });}};
   if(spec.name==='state')return {
    onEnter(args){this.skillProbeState=safe('state_enter',()=>{
     const before=env.snapshot(args[0]);
     return before?{before,branch:args[1].toInt32(),requested_state:args[2].toInt32()}:null;
    });},
    onLeave(){safe('state_leave',()=>{
     const ticket=this.skillProbeState;if(!ticket)return;
     const after=env.snapshot();if(!after)return;
     if(JSON.stringify(ticket.before)===JSON.stringify(after))return;
     calls.state=(calls.state||0)+1;emit({kind:'state_transition',...ticket,after});
    });}
   };
   return {
    onEnter(args){this.skillProbeCall=safe(spec.name+'_enter',()=>{
     const thread=env.thread(),stack=requests.get(thread);
     // Hotbar refreshes call this expression without a user cast. Only the
     // original same-thread request stack authorizes expression diagnostics.
     if(spec.name==='expression'&&(!stack||!stack.length)){
      calls.passive_expression=(calls.passive_expression||0)+1;return null;
     }
     const before=env.snapshot(args[0]);if(!before)return null;
     const spell=spec.name==='send'?before.pending_skill:args[1].toInt32();
     if(spell<=0)return null;
     const ticket={id:++serial,stage:spec.name,spell,before,thread};
     if(spec.name==='request'){
      if(stack)stack.push(ticket);else requests.set(thread,[ticket]);
     }else if(spec.name==='expression')ticket.request_id=stack[stack.length-1].id;
     calls[spec.name]=(calls[spec.name]||0)+1;emit({kind:'enter',...ticket});return ticket;
    });},
    onLeave(result){
     const ticket=this.skillProbeCall;
     try{safe(spec.name+'_leave',()=>{
      if(!ticket)return;
      emit({kind:'leave',id:ticket.id,stage:spec.name,spell:ticket.spell,
       request_id:ticket.request_id,result_raw:String(result),snapshot:env.snapshot()});
     });}finally{
      if(ticket&&spec.name==='request'){
       const stack=requests.get(ticket.thread);stack.pop();if(!stack.length)requests.delete(ticket.thread);
      }
     }
    }
   };
  }
  function sample(){safe('sample',()=>{
   const snapshot=env.snapshot(),key=JSON.stringify(snapshot);
   if(key!==lastState){lastState=key;emit({kind:'snapshot',snapshot});}
  });}
  function install(){
   installTimer=null;if(stopped)return;
   // Talk repair must check its original setter guard before we attach it.
   if(!env.talkInstalled()){
    if(!waiting){waiting=true;emit({kind:'waiting',reason:'npc_talk_repair_not_installed'});}
   }else{
    let missing=[];
    try{missing=SPECS.filter(s=>env.codeBytes(s.va,s.signature.length/2)!==s.signature).map(s=>s.name);}
    catch(e){missing=['unreadable_code'];}
    if(!missing.length){
     try{
      for(const spec of SPECS)handles.push(env.attach(spec.va,observer(spec)));
      ready=env.now();emit({kind:'ready',limit_seconds:LIMIT_MS/1000,max_events:MAX_EVENTS,
       stages:SPECS.map(s=>s.name),read_only:true});
      sample();if(!stopped)sampleTimer=env.setInterval(sample,500);return;
     }catch(e){emit({kind:'install_failed',error:String(e)});stop('install_failed');return;}
    }
    if(env.now()-born>=INSTALL_MS){emit({kind:'unavailable',reason:'original_signature_timeout',missing});stop('install_timeout');return;}
   }
   if(env.now()-born>=INSTALL_MS){emit({kind:'unavailable',reason:'npc_talk_repair_timeout'});stop('install_timeout');return;}
   installTimer=env.setTimeout(install,250);
  }
  return {start(){install();return {stop};},stop};
 }
 if(typeof module!=='undefined'&&module.exports){module.exports={createProbe,SPECS,REASONS,LIMIT_MS,INSTALL_MS,MAX_EVENTS};return;}
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=va=>base.add(va-0x400000);
 const hex=p=>Array.from(new Uint8Array(p),x=>x.toString(16).padStart(2,'0')).join('');
 function snapshot(expected){
  const world=at(0x6ee5058).readPointer();if(world.isNull())return null;
  const player=world.add(0x130).readPointer();if(player.isNull()||(expected&&!player.equals(expected)))return null;
  if(!player.readPointer().equals(at(0x54aee18))||player.add(0xe91).readU8()!==0)return null;
  const state=player.add(0xe48).readPointer(),cache=at(0x67efa30).readPointer();
  const out={world:String(world),player:String(player),actor:String(player.add(0x508).readU64()),
   map_id:at(0x67ef9e4).readS32(),cache_map:cache.isNull()?null:(cache.add(0x898).readU32()^0xa59cf5b6)>>>0,
   state_branch:player.add(0xe38).readS32(),main_state:player.add(0xe3c).readS32(),
   state_vtable:state.isNull()?null:String(state.readPointer()),
   interaction_forbid:player.add(0x35b4).readS32(),cast_hold_ecc:player.add(0xecc).readS32(),
   pending_skill:player.add(0x3b78).readS32(),pending_kind:player.add(0x3b7c).readU8(),
   pending_block_3b95:player.add(0x3b95).readU8()};
  if(!world.equals(at(0x6ee5058).readPointer())||!player.equals(world.add(0x130).readPointer()))return null;
  return out;
 }
 const reasons=new Map(REASONS.map(r=>[String(at(r.va)),r]));
 try{
  createProbe({now:()=>Date.now(),thread:()=>Process.getCurrentThreadId(),send,snapshot,
   talkInstalled:()=>globalThis.__offlineNpcTalkExitInstalled===true,
   codeBytes:(va,length)=>hex(at(va).readByteArray(length)),
   attach:(va,callbacks)=>Interceptor.attach(at(va),callbacks),
   reason:(format,caller)=>{const r=reasons.get(String(format));return r&&caller.equals(at(r.caller))?r:null;},
   setTimeout,clearTimeout,setInterval,clearInterval}).start();
 }catch(e){send({kind:'dungeon_skill_probe_unavailable',reason:'initialization_failed',error:String(e)});}
})();
