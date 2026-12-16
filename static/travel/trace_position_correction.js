// Generated guards; definition only, no automatic hook installation.
globalThis.POSITION_CORRECTION_GUARDS=[{"va":30495968,"name":"receive_bc_sync","bytes":"48895c240848896c2410488974241857"},{"va":40228736,"name":"actor_lookup","bytes":"48895c240848896c2410488974241857"},{"va":49608032,"name":"controller_bc_sync","bytes":"4055564155488dac2400ffffff4881ec"},{"va":49608081,"name":"actor_v1a0_return","bytes":"84c00f851b09000041807d12030f8510"},{"va":49608241,"name":"controller_actor_gates","bytes":"83b9d8350000000f8f5608000083b9cc"},{"va":49609712,"name":"local_actor_branch","bytes":"488b41204883c120ff90b0000000488b"},{"va":49609746,"name":"cached_actor_kind","bytes":"04250f8562020000490fbe451383f80d"},{"va":49610214,"name":"reason13_direct_xyz","bytes":"488b4e10488d55b0660f6ec74883c120"},{"va":49610266,"name":"physical_setter_call","bytes":"ff90d8000000eb1a488b0527f5890348"},{"va":27721840,"name":"player_position_setter","bytes":"488bc4574881eca000000048c74098fe"},{"va":27372432,"name":"final_position_setter","bytes":"48895c2418564883ec208b02488bda89"}];
// Definition only. Parent explicitly invokes installPositionCorrectionTrace().
// Reads and bounded Interceptor observation only; no native calls/game writes.
globalThis.installPositionCorrectionTrace=function(options={}) {
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=va=>base.add(va-0x400000);
 const maximum=Math.min(500,Math.max(1,options.maxEvents??250));
 const seconds=Math.min(120,Math.max(1,options.seconds??60));
 let count=0,stopped=false;const listeners=[],active=new Map();
 const safe=f=>{try{return f();}catch(error){return {error:String(error)};}};
 const emit=(kind,row={})=>{if(stopped||count>=maximum)return;count++;send({kind,...row});};
 const bytes=p=>Array.from(new Uint8Array(p.readByteArray(16))).map(v=>v.toString(16).padStart(2,'0')).join('');
 const pointer=p=>p?String(p):null;
 const vec=p=>[p.readFloat(),p.add(4).readFloat(),p.add(8).readFloat()];
 function player() {
  const world=at(0x6ee5058).readPointer();return world.isNull()?ptr(0):world.add(0x130).readPointer();
 }
 function actorState(p) {
  if(!p||p.isNull())return null;
  const secondary=p.add(0x20),vt=secondary.readPointer();
  let view=p.add(0x580).readPointer();if(view.isNull())view=p.add(0x578).readPointer();
  let physical=null;
  if(!view.isNull()) {
   const physics=view.add(0x100).readPointer();
   if(!physics.isNull())physical=vec(physics.add(0x9c));
  }
  return {address:String(p),main_vt:String(p.readPointer()),secondary_vt:String(vt),
   secondary_d8:String(vt.add(0xd8).readPointer()),actor:String(p.add(0x508).readU64()),
   flags_bc4:p.add(0xbc4).readU32(),unavailable:p.add(0xe91).readU8(),
   gate_35d8:p.add(0x35d8).readS32(),gate_36cc:p.add(0x36cc).readS32(),
   gate_3674:p.add(0x3674).readS32(),physical,
   logical_raw:vec(secondary.add(0xcb4))};
 }
 function payload(p) {
  const xyz=[0,1,2].map(i=>p.add(8+i*3).readU8()*65536+p.add(9+i*3).readU16());
  return {actor:String(p.readU64()),xyz,layer:p.add(0x11).readU8(),status:p.add(0x12).readU8(),reason:p.add(0x13).readU8()};
 }
 function mark(name,context,data={}) {
  const token=active.get(Process.getCurrentThreadId());if(!token)return;
  emit('position_correction_gate',{name,token,...data});
 }
 function observe(va,handlers) {listeners.push(Interceptor.attach(at(va),handlers));}
 function stop() {
  if(stopped)return;
  for(const listener of listeners)try{listener.detach();}catch(_){}
  emit('position_correction_trace_done',{events:count});stopped=true;active.clear();
 }
 // Validate EVERY source site before installing any hook.
 const failures=[];
 for(const row of globalThis.POSITION_CORRECTION_GUARDS) {
  const actual=safe(()=>bytes(at(row.va)));
  if(actual!==row.bytes)failures.push({name:row.name,va:row.va,expected:row.bytes,actual});
 }
 if(failures.length){emit('position_correction_trace_rejected',{failures});return null;}
 observe(0x1d154e0,{
  onEnter(args){
   this.tid=Process.getCurrentThreadId();this.token=++globalThis.__positionCorrectionSequence;
   active.set(this.tid,this.token);
   emit('position_correction_receive',{token:this.token,selector:safe(()=>args[0].readU32()),
    payload:safe(()=>payload(args[0].add(4))),player:safe(()=>actorState(player()))});
  },
  onLeave(){emit('position_correction_receive_done',{token:this.token,player:safe(()=>actorState(player()))});active.delete(this.tid);}
 });
 observe(0x265d780,{
  onEnter(args){this.traced=active.has(Process.getCurrentThreadId());this.actor=this.traced?String(args[0]):null;},
  onLeave(result){if(this.traced)mark('actor_lookup',this.context,{requested:this.actor,result:String(result),state:safe(()=>actorState(result))});}
 });
 observe(0x2f4f560,{
  onEnter(args){this.traced=active.has(Process.getCurrentThreadId());if(!this.traced)return;
   mark('controller_entry',this.context,{controller:String(args[0]),vt:safe(()=>String(args[0].readPointer())),
    object:safe(()=>actorState(args[0].add(0x10).readPointer())),payload:safe(()=>payload(args[1]))});
  }
 });
 observe(0x2f4f591,{onEnter(){mark('actor_virtual1a0_return',this.context,{al:this.context.rax.toUInt32()&255});}});
 observe(0x2f4f631,{onEnter(){mark('before_controller_actor_gates',this.context,{object:safe(()=>actorState(this.context.rcx)),status:safe(()=>this.context.r13.add(0x12).readU8())});}});
 observe(0x2f4fbf0,{onEnter(){mark('local_actor_branch',this.context,{object:safe(()=>actorState(this.context.rcx))});}});
 observe(0x2f4fc12,{onEnter(){mark('cached_actor_kind',this.context,{kind:this.context.rax.toUInt32()&255,required:219});}});
 observe(0x2f4fde6,{onEnter(){mark('reason13_direct_xyz',this.context,{x:this.context.rdi.toUInt32(),y:this.context.r14.toUInt32(),z:this.context.rbx.toUInt32()});}});
 observe(0x2f4fe1a,{onEnter(){mark('before_physical_setter_call',this.context,{target:safe(()=>String(this.context.rcx.readPointer().add(0xd8).readPointer())),xyz:safe(()=>vec(this.context.rdx))});}});
 observe(0x1a70070,{
  onEnter(args){this.traced=active.has(Process.getCurrentThreadId());if(!this.traced)return;
   mark('player_position_setter_entry',this.context,{secondary:String(args[0]),xyz:safe(()=>vec(args[1])),
    provider_flag:safe(()=>at(0x67ef350).readPointer().add(0x225).readU8())});
  },
  onLeave(){if(this.traced)mark('player_position_setter_return',this.context,{player:safe(()=>actorState(player()))});}
 });
 observe(0x1a1ab90,{
  onEnter(args){this.traced=active.has(Process.getCurrentThreadId());if(!this.traced)return;
   mark('final_setter_entry',this.context,{secondary:String(args[0]),xyz:safe(()=>vec(args[1]))});
  },
  onLeave(){if(this.traced)mark('final_setter_return',this.context,{player:safe(()=>actorState(player()))});}
 });
 emit('position_correction_trace_ready',{seconds,maximum,sites:listeners.length,player:safe(()=>actorState(player()))});
 const timer=setTimeout(stop,seconds*1000);
 return {stop(){clearTimeout(timer);stop();}};
};
globalThis.__positionCorrectionSequence=0;
