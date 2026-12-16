'use strict';
// Passive entry/exit records only. No target calls, writes, replacements, or UI actions.
(() => {
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base;
 const at=va=>base.add(va-0x400000);let budget=500;
 const emit=data=>{if(budget-->0)send(Object.assign({kind:'xinfa_update_semantics'},data));};
 function cached(){
  const manager=at(0x67f0c30).readPointer();if(manager.isNull())return null;
  const count=manager.add(0x8a0).readS32();if(count<0||count>100)throw Error('old heart cache bounds '+count);
  const rows=[];
  for(let i=0;i<count;i++){
   const p=manager.add(0x8a4+i*0x437);
   rows.push({position:p.readU16(),id:p.add(2).readS32(),exp:p.add(6).readS32(),level:p.add(10).readU8(),cycle:p.add(11).readU8(),active_count:p.add(0x3d4).readU8()});
  }
  return {manager:String(manager),count,rows,selection:{flag:manager.add(0x19c).readU8(),position:manager.add(0x1a0).readS32(),mode:manager.add(0x80).readU8(),mode_position:manager.add(0x84).readS32()}};
 }
 function attach(va,spec){Interceptor.attach(at(va),spec);}
 attach(0x225c5f0,{
  onEnter(args){try{const p=args[0].add(4);this.position=p.readU16();emit({event:'459A_enter',position:this.position,update_type:p.add(0x437).readS32(),incoming_cycle:p.add(11).readU8(),incoming_active_count:p.add(0x3d4).readU8(),before:cached()});}catch(e){emit({event:'459A_error',error:String(e)});}},
  onLeave(){try{emit({event:'459A_leave',after:cached()});}catch(e){emit({event:'459A_error',error:String(e)});}}
 });
 attach(0x225d8e0,{
  onEnter(args){try{const p=args[0].add(4);emit({event:'45AC_enter',error:p.readS32(),count:p.add(0x2a6).readS32(),before:cached()});}catch(e){emit({event:'45AC_error',error:String(e)});}},
  onLeave(){try{emit({event:'45AC_leave',after:cached()});}catch(e){emit({event:'45AC_error',error:String(e)});}}
 });
 attach(0x1c8fa00,{onEnter(args){if(args[0].readU32()===0x45a2)emit({event:'45A2_ack',error:args[0].add(4).readS32()});}});
 attach(0x301d130,{onEnter(){emit({event:'WithTupo_dispatch',cache:cached()});}});
 attach(0x3030900,{onEnter(args){emit({event:'current_gfx_tupo_click',position:args[1].toInt32(),cache:cached()});}});
 const methods=/Xinfa|XinFa|XFPY|Shouji|SwitchToBag|Tupo|Tuopo|OpenAcu|UpdateAddExp/;
 for(const va of [0x18a29e0,0x19bd6e0])attach(va,{
  onEnter(args){try{const name=args[1].readUtf8String();if(name&&name.length<128&&methods.test(name)){this.capture=name;emit({event:'gfx_invoke_enter',invoke:va,method:name,return_site:String(this.returnAddress.sub(base).add(0x400000))});}}catch(e){}},
  onLeave(ret){if(this.capture)emit({event:'gfx_invoke_leave',method:this.capture,result:ret.toString()});}
 });
 for(const name of ['OutputDebugStringA','OutputDebugStringW']){
  const address=typeof Module.findGlobalExportByName==='function'?Module.findGlobalExportByName(name):Module.findExportByName(null,name);if(!address)continue;
  Interceptor.attach(address,{onEnter(args){try{const message=name.endsWith('W')?args[0].readUtf16String():args[0].readUtf8String();if(message&&/lua|xinfa|actionscript|gfx|exception|error/i.test(message))emit({event:'debug_output',api:name,message:message.slice(0,4000)});}catch(e){}}});
 }
 emit({event:'ready',cache:cached(),policy:'passive handlers/cache/invoke only; no calls or memory writes'});
})();
