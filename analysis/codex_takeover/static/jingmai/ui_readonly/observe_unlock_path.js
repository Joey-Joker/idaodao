'use strict';
// Passive bounded interception only. No NativeFunction calls, replacements, writes, or argument changes.
(() => {
 const b=Process.getModuleByName('WuXia_Client_dx12.exe').base, at=va=>b.add(va-0x400000), ac=at(0x6ef0dc0), active=new Map();let n=0;
 const va=p=>p.sub(b).add(0x400000).toString();
 function emit(x){if(n++<600)send({kind:'jingmai_unlock_path',at:new Date().toISOString(),...x});}
 function vector(off,stride,max,read){const p=ac.add(off).readPointer(),e=ac.add(off+8).readPointer(),cnt=e.sub(p).toInt32()/stride;
  if(!Number.isInteger(cnt)||cnt<0||cnt>max)return {error:'bounds',cnt};return Array.from({length:cnt},(_,i)=>read(p.add(i*stride)));}
 function state(){try{const cm=at(0x67efaa8).readPointer();return {condition_manager:{pointer:cm.toString(),ready:cm.add(8).readU8(),queue_count:cm.add(0x20).readS32(),global_gate:at(0x67ec3bc).readS32()},pending:vector(0x1e718,4,500,p=>p.readS32()),eligible:vector(0x1e810,8,500,p=>[p.readS32(),p.add(4).readS32()]),current_group:ac.add(0x1e53c).readS32(),raw_selection_1e7c0:Array.from(new Uint8Array(ac.add(0x1e7c0).readByteArray(32))),basic_level:(at(0x67efa30).readPointer().add(0x100).readU8()+0x25)&255};}catch(e){return {error:String(e)};}}
 Interceptor.attach(at(0x1f097d0),{onEnter(args){emit({event:'condition_change_enter',caller:va(this.returnAddress),id:args[1].toInt32(),value:args[2].toString(),update:args[3].toInt32()&255,state:state()});},onLeave(){emit({event:'condition_change_leave',state:state()});}});
 Interceptor.attach(at(0x1f5b4f0),{
  onEnter(args){this.tid=Process.getCurrentThreadId();active.set(this.tid,(active.get(this.tid)||0)+1);this.param=args[1].toInt32();emit({event:'eligibility_enter',caller:va(this.returnAddress),object:String(args[0]),condition_filter:this.param,state:state()});},
  onLeave(ret){emit({event:'eligibility_leave',condition_filter:this.param,ret:ret.toInt32(),state:state()});const d=(active.get(this.tid)||1)-1;if(d)active.set(this.tid,d);else active.delete(this.tid);}
 });
 Interceptor.attach(at(0x1f0bd50),{
  onEnter(args){this.capture=args[1].toInt32()===1&&(active.has(Process.getCurrentThreadId())||(parseInt(va(this.returnAddress),16)>=0x1f5b4f0&&parseInt(va(this.returnAddress),16)<0x1f5bcb0));if(!this.capture)return;this.param=args[2].toInt32();this.allow=args[3];this.caller=va(this.returnAddress);try{this.value=this.context.rsp.add(0x28).readPointer();}catch(e){this.value=null;}},
  onLeave(ret){if(this.capture){let allowed=null,value=null;try{allowed=this.allow.readU8();if(this.value&&!this.value.isNull())value=this.value.readS64().toString();}catch(e){}emit({event:'condition1_result',caller:this.caller,param:this.param,ret:ret.toInt32()&255,allowed,value});}}
 });
 for(const [target,name] of [[0x1f6b160,'eligible_rebuild'],[0x225b1b0,'4589_info_handler'],[0x2f02c60,'gfx_generate_points'],[0x1f5d9fa,'reset_before_rebuild']]){
  // 1F5D9FA is an internal callsite: observe its current state only; no onLeave frame assumption.
  if(target===0x1f5d9fa){Interceptor.attach(at(target),{onEnter(){emit({event:name,state:state()});}});continue;}
  Interceptor.attach(at(target),{onEnter(args){this.arg=args[1].toInt32();emit({event:name+'_enter',caller:va(this.returnAddress),arg:this.arg,state:state()});},onLeave(){emit({event:name+'_leave',arg:this.arg,state:state()});}});
 }
 Interceptor.attach(at(0x1f1cc50),{onEnter(){emit({event:'gfx_native_unlock_callback',caller:va(this.returnAddress),state:state()});}});
 Interceptor.attach(at(0x225b350),{onEnter(args){emit({event:'458a_send',lock_id:args[0].toInt32(),state:state()});}});
 for(const [target,name] of [[0x1f60b70,'new_zoom'],[0x1f6a140,'new_point_data'],[0x2faf940,'new_channel_data'],[0x224cb10,'condition_clear_notify']]){
  // Observe entry only: the UI may query many points; the bounded counter limits output.
  Interceptor.attach(at(target),{onEnter(args){emit({event:name,caller:va(this.returnAddress),arg1:args[1].toInt32(),arg2:args[2].toInt32(),state:state()});}});
 }
 emit({event:'ready',state:state(),notes:'raw_selection_1e7c0 remains raw; no unverified readonly flag names assigned'});
})();
