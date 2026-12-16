'use strict';
// Diagnostic only. Never handles/resumes a fault, changes registers or game data.
const marketModule=Process.getModuleByName('WuXia_Client_dx12.exe');
Process.setExceptionHandler(details=>{
 try{
  const context={};
  for(const name of ['pc','sp','rax','rbx','rcx','rdx','rsi','rdi','r8','r9','r10','r11','r12','r13','r14','r15'])
   if(details.context[name]!==undefined)context[name]=String(details.context[name]);
  send({kind:'market_native_exception',type:details.type,address:String(details.address),
        offset:String(details.address.sub(marketModule.base)),memory:details.memory,
        context,backtrace:Thread.backtrace(details.context,Backtracer.ACCURATE).slice(0,20).map(String)});
 }catch(e){send({kind:'market_exception_capture_error',error:String(e)});}
 return false;
});
send({kind:'market_crash_watch_ready',base:String(marketModule.base)});
