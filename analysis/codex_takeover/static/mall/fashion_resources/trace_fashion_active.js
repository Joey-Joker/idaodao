// Three passive hooks only: original 48C consumer, original outfit copy,
// original native active-set mutation. No native calls or writes.
(() => {
const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000),safe=f=>{try{return f();}catch(e){return null;}};
const flag=()=>safe(()=>at(0x67ef938).readPointer().add(0x21d8).readU8());
const state=p=>({component:String(p),active:safe(()=>p.add(0x1e08b2).readU8()),shadowSelected:safe(()=>p.add(0x1e6038).readS32())});
const caller=p=>String(p.sub(base).add(0x400000));
let seq=0;
Interceptor.attach(at(0x2a2bff0),{
onEnter(args){this.seq=++seq;this.message=args[0];send({kind:'fashion_active_trace',event:'48C_enter',seq:this.seq,modeFlag21D8:flag(),decoded:String(args[0]),sourceSelected:safe(()=>args[0].add(4+0x1e1795).readU8()),caller:caller(this.returnAddress)});},
onLeave(ret){send({kind:'fashion_active_trace',event:'48C_return',seq:this.seq,modeFlag21D8:flag()});}
});
Interceptor.attach(at(0x22abd40),{
onEnter(args){this.seq=++seq;this.component=args[0];send({kind:'fashion_active_trace',event:'copy_enter',seq:this.seq,modeFlag21D8:flag(),source:String(args[1]),sourceSelected:safe(()=>args[1].readU8()),state:state(this.component),caller:caller(this.returnAddress)});},
onLeave(ret){send({kind:'fashion_active_trace',event:'copy_return',seq:this.seq,state:state(this.component)});}
});
Interceptor.attach(at(0x22af010),{
onEnter(args){this.seq=++seq;this.component=args[0];send({kind:'fashion_active_trace',event:'activate_enter',seq:this.seq,index:args[1].toUInt32()&255,modeFlag21D8:flag(),state:state(this.component),caller:caller(this.returnAddress)});},
onLeave(ret){send({kind:'fashion_active_trace',event:'activate_return',seq:this.seq,state:state(this.component)});}
});
send({kind:'fashion_active_trace_ready',hooks:3});
})();
