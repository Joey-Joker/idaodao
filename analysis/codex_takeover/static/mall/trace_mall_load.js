// Three bounded read-only hooks. Use instead of trace_open_mall.js, not alongside it.
(() => {
const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000),type=at(0x690a0a0),safe=f=>{try{return f();}catch(e){return {error:String(e)};}};
function sso(p){const tag=p.add(15).readU8(),n=tag&128?p.add(8).readU32():15-tag;if(n<0||n>4096)return null;return n?(tag&128?p.readPointer():p).readUtf8String(n):'';}
let n=0;
Interceptor.attach(at(0x3319e40),{onEnter(a){this.yes=a[1].equals(type)&&++n<=20;if(this.yes)send({kind:'mall_ui_ensure_enter',manager:String(a[0]),mode:a[2].toInt32(),caller:String(this.returnAddress)});},onLeave(r){if(this.yes)send({kind:'mall_ui_ensure_return',result:r.toInt32()&255});}});
Interceptor.attach(at(0x331aa10),{onEnter(a){this.yes=a[1].equals(type)&&n<=20;},onLeave(r){if(this.yes)send({kind:'mall_ui_load_pending_return',result:r.toInt32()&255});}});
Interceptor.attach(at(0x18c1390),{onEnter(a){this.yes=this.returnAddress.equals(at(0x331a08e))&&safe(()=>a[0].readPointer().equals(at(0x574ff80)))===true&&n<=20;if(this.yes)send({kind:'mall_ui_panel_load_enter',panel:String(a[0]),path:safe(()=>sso(a[1])),extra:String(a[2]),flag:a[3].toInt32()});},onLeave(r){if(this.yes)send({kind:'mall_ui_panel_load_return',result:r.toInt32()&255});}});
send({kind:'mall_ui_load_trace_ready'});
})();
