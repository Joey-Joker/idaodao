// Read-only, bounded interceptor observations. No calls, writes, or argument changes.
{
const sb=Process.getModuleByName('WuXia_Client_dx12.exe').base;
const sa=v=>sb.add(v-0x400000);
for(const [v,name] of [[0x1ab5e20,'skill_group_learned'],[0x191edc0,'skill_ui_slot_set'],[0x1904000,'remote_keys_apply'],[0x1904bd0,'remote_bar_filter'],[0x376c4a0,'ui_config_initialize'],[0x1adc8e0,'bar_copy_to_ui']]){
  if(name==='bar_refresh_candidate')continue; // start address not yet established
  let count=0;
  Interceptor.attach(sa(v),{onEnter(a){
    const id=a[1].toUInt32();
    this.log=count<60 && (name!=='skill_group_learned'||(id>=15300000&&id<15500000));
    if(this.log){count++;this.id=id;this.object=a[0];send({kind:'skill_ui_enter',name,rcx:String(a[0]),id,type:a[2].toUInt32()});}
  },onLeave(r){if(this.log){let slots;
    if(name==='bar_copy_to_ui'){try{slots=[];for(let i=0;i<4;i++){const p=this.object.add(0x111+i*5);slots.push({id:p.readU32(),type:p.add(4).readU8()});}}catch(e){slots=String(e);}}
    send({kind:'skill_ui_return',name,id:this.id,result:String(r),slots});
  }}});
}
let lookups=0;Interceptor.attach(sa(0x331ace0),{onEnter(a){this.log=a[1].equals(sa(0x6894fa0))&&lookups++<30;},onLeave(r){if(this.log)send({kind:'skill_ui_panel_lookup',result:String(r)});}});
send({kind:'skill_ui_observers_ready'});
}
