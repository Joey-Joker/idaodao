// Root-controlled diagnostic only: observe callbacks; never call/replace game
// functions or write target state. Not loaded by any production route.
'use strict';
(() => {
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base;
 const at=(va)=>base.add(va-0x400000);
 const descriptors=new Map([[at(0x68cdfd0).toString(),'lingshi'],[at(0x6900020).toString(),'jingwei']]);
 const emit=(row)=>send(Object.assign({kind:'cultivation_ui_open_probe'},row));
 for(const [name,consumer,offset] of [['lingshi',0x2907650,0xb1],['jingwei',0x335ac40,0x238]]){
  Interceptor.attach(at(consumer),{
   onEnter(args){
    this.manager=args[0];this.name=name;
    try{emit({event:'data_consumer_enter',system:name,manager:String(args[0]),open_flag:args[0].add(offset).readU8(),ret:name==='lingshi'?args[1].readS32():null});}catch(e){emit({event:'error',error:String(e)});}
   },
   onLeave(){try{emit({event:'data_consumer_leave',system:name,open_flag:this.manager.add(offset).readU8()});}catch(e){}}
  });
 }
 Interceptor.attach(at(0x3319e40),{
  onEnter(args){this.name=descriptors.get(args[1].toString());if(this.name)emit({event:'create_enter',system:this.name});},
  onLeave(result){if(this.name)emit({event:'create_leave',system:this.name,result:String(result)});}
 });
 Interceptor.attach(at(0x331ace0),{
  onEnter(args){this.name=descriptors.get(args[1].toString());},
  onLeave(result){if(this.name)emit({event:'find_leave',system:this.name,result:String(result)});}
 });
 emit({event:'ready'});
})();
