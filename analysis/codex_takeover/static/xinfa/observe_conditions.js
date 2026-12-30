'use strict';
// Passive interception only. No NativeFunction, writes, calls, or replacement.
(() => {
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base;
 const at=va=>base.add(va-0x400000),threads=new Map();
 Interceptor.attach(at(0x3017cd0),{
  onEnter(args){this.tid=Process.getCurrentThreadId();this.level=args[1];this.quest=args[2];threads.set(this.tid,true);},
  onLeave(){send({kind:'xinfa_tengxin_condition_result',level_ok:this.level.readU8(),quest_ok:this.quest.readU8()});threads.delete(this.tid);}
 });
 Interceptor.attach(at(0x19a2240),{
  onEnter(){this.capture=threads.has(Process.getCurrentThreadId());this.site=this.returnAddress.sub(base).add(0x400000).toString();},
  onLeave(ret){if(this.capture)send({kind:'xinfa_tengxin_config',return_site:this.site,value:ret.toInt32()});}
 });
 send({kind:'xinfa_conditions_observer_ready'});
})();
